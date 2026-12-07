#!/usr/bin/env python3
"""Export the reference tables a consumer needs to interpret the served grid.

The grid publishes ``gaul0_code``, ``gaul1_code`` and ``gaul2_code`` as bare
integers. Nothing served explains them, so a consumer who installs nothing
cannot turn 223 into "Afghanistan". This script writes the keys as files, to
be served beside the grid.

These are *reference data* in Helland's sense: created and managed by one
service and published for others to use. This repository is their custodian,
so it publishes versions rather than shipping a reader (ADR-054, #655).

Format is CSV deliberately, not parquet. These tables are small and their job
is to be readable by anything — a shell script, R, Stata, a spreadsheet — not
to be efficient. The largest, the country-month table, is about 7 MB.

It also writes the country-month table (#679): the store's extensive features
summed per country and month over the cells of the region the table declares
in ``region_definitions/regions.toml`` — today ``gaul_coded``, every cell GAUL
gives a country (ADR-057). Which cells each served region and table holds is
read from that file, never written here. The sums are the producer's own
(``sum_by_unit``), not the installed reader's, which ADR-054 §5 deletes
(#722).

It reads the region definitions from ``region_definitions/``, not from the
Python package, so nothing served depends on anything a consumer installs
(ADR-054 §3). It reads the layout version and build commit from the store the
same run exported, so the index cannot disagree with the store it describes
(#678). The monthly run executes it after the zarr export.

Usage:
    uv run python scripts/export_reference_data.py \
        --store data/assembled/grid.zarr \
        --output-dir /srv/views-data/reference
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from typing import NamedTuple

import pandas as pd

# NO_UNIT_CODE, -1: the code the grid gives a cell with no administrative
# unit (ocean, or land GAUL does not cover; ADR-025; written by assemble_grid's
# admin_fill_value). A consumer meeting it in the data needs to find it in the
# key rather than guess, so it is exported, not filtered. The unit sums use the
# same constant (#722).
from datafactory_compilation.unit_aggregation import NO_UNIT_CODE
from datafactory_priogrid.grid_config import DEFAULT_GRID_CONFIG

# Where the harvested GAUL per-cell attribute tables live. Each is one row
# per PRIO-GRID cell: (gid, value). Written by scripts/harvest_gaul.py.
DEFAULT_GAUL_DIR = Path("data/raw/gaul_admin")

# The tracked inputs: regions.toml (which cells each region and table holds,
# ADR-057), the cell lists it names, and the macro-region country lists.
DEFAULT_DEFINITIONS_DIR = Path("region_definitions")

# Every PRIO-GRID cell; "global" is the range 1..N_CELLS.
N_CELLS = DEFAULT_GRID_CONFIG.n_cells

# What the index takes from the store it describes. Read from the store's
# combined metadata, the copy readers open, never recomputed here.
FROM_THE_STORE = ("contract_version", "build_commit")

# The served regions are declared in region_definitions/regions.toml
# (ADR-057). "global" is not served: it is every cell, 1..259200, and the
# index says so.

# The country-month table (#679), over the cells of its declared region
# (ADR-057): the feature that names each cell's country, and how many months
# are read at once — the store's time chunk of every extensive feature.
COUNTRY_MONTH_FILE = "country_month.csv"
COUNTRY_FEATURE = "gaul0_code"
# The key column of the country table. It holds GAUL codes; the name is kept
# for consumers (#585, views-models#798).
COUNTRY_KEY = "country_id"
MONTHS_PER_READ = 12


def build_country_table(gaul_dir: Path) -> pd.DataFrame:
    """Country code -> name -> ISO3, one row per distinct country.

    ISO3 exists only at country level, which is why this is not folded into
    build_admin_table below. Keeping them apart is clearer than a level
    parameter plus a conditional join.
    """
    code = pd.read_parquet(gaul_dir / "gaul0_code.parquet").rename(
        columns={"value": "gaul0_code"},
    )
    name = pd.read_parquet(gaul_dir / "gaul0_name.parquet").rename(
        columns={"value": "gaul0_name"},
    )
    iso3 = pd.read_parquet(gaul_dir / "iso3_code.parquet").rename(
        columns={"value": "iso3"},
    )
    merged = code.merge(name, on="gid").merge(iso3, on="gid")
    table = merged[["gaul0_code", "gaul0_name", "iso3"]].drop_duplicates()
    return table.sort_values("gaul0_code").reset_index(drop=True)


def build_admin_table(gaul_dir: Path, level: int) -> pd.DataFrame:
    """Admin-level code -> name, one row per distinct unit."""
    code = pd.read_parquet(gaul_dir / f"gaul{level}_code.parquet").rename(
        columns={"value": f"gaul{level}_code"},
    )
    name = pd.read_parquet(gaul_dir / f"gaul{level}_name.parquet").rename(
        columns={"value": f"gaul{level}_name"},
    )
    merged = code.merge(name, on="gid")
    table = merged[
        [f"gaul{level}_code", f"gaul{level}_name"]
    ].drop_duplicates()
    return table.sort_values(f"gaul{level}_code").reset_index(drop=True)


# The declared cell sets (ADR-057): base sets, regions and tables.
REGIONS_FILE = "regions.toml"
# The tables the file must declare a region for, and the only ones it may.
DECLARED_TABLES = ("country_month",)
# Regions the index's prose describes by name, so the file must declare them.
REQUIRED_REGIONS = (
    "land", "land_gaul", "gaul_coded", "africa_me_legacy", "africa_me_gaul",
)
# Of those, the ones the index tells consumers to filter on gaul0_code, so
# they must be written from base sets and carry that column.
REGIONS_WITH_CODES = ("land", "land_gaul", "gaul_coded")
# The store features a base set may be read from. Only the country code is
# needed today; another coding is added here and in ADR-057 together.
BASE_SET_FEATURES = ("gaul0_code",)
_OPERATORS = ("and", "or")


class Definitions(NamedTuple):
    """``regions.toml``, checked: what each served region and table contains."""

    base_sets: dict[str, dict[str, str]]
    #: In file order. A str is an expression over base sets; a dict names a
    #: tracked cell list.
    regions: dict[str, str | dict[str, str]]
    tables: dict[str, str]


def read_definitions(definitions_dir: Path) -> Definitions:
    """Read and check ``regions.toml`` (ADR-057).

    Raises:
        ValueError: The file is missing or unreadable, or declares something
            other than base sets, regions and tables; a base set names no
            source, two sources, or an unsupported feature; a region's
            expression is malformed, mixes ``and`` with ``or``, or names
            something that is not a base set; or a table is missing or names
            something that is not a region.
    """
    import tomllib

    path = definitions_dir / REGIONS_FILE
    try:
        raw = tomllib.loads(path.read_text())
    except (OSError, tomllib.TOMLDecodeError) as exc:
        msg = f"cannot read the declared cell sets at {path}: {exc}"
        raise ValueError(msg) from exc
    if set(raw) != {"base_sets", "regions", "tables"} or not all(
        isinstance(raw[k], dict) for k in raw
    ):
        raise ValueError(
            f"{path} must declare exactly the tables base_sets, regions and "
            f"tables; it declares {sorted(raw)}"
        )
    base_sets, regions, tables = raw["base_sets"], raw["regions"], raw["tables"]

    for name, base in base_sets.items():
        if not isinstance(base, dict):
            raise ValueError(f"base set {name!r} must be a table, not {base!r}")
        sources = {"cells", "store_feature"} & set(base)
        if (
            len(sources) != 1
            or "describes" not in base
            or set(base) - {"cells", "store_feature", "describes"}
            or not all(isinstance(v, str) for v in base.values())
        ):
            raise ValueError(
                f"base set {name!r} must name exactly one of cells or "
                f"store_feature, plus describes, each a string; it has {base!r}"
            )
        if base.get("store_feature", BASE_SET_FEATURES[0]) not in BASE_SET_FEATURES:
            raise ValueError(
                f"base set {name!r} reads {base['store_feature']!r}; only "
                f"{list(BASE_SET_FEATURES)} are supported (ADR-057)"
            )

    for name, definition in regions.items():
        if not isinstance(definition, (str, dict)):
            raise ValueError(
                f"region {name!r} must be an expression or {{ cells = ... }}, "
                f"not {definition!r}"
            )
        if name in base_sets and definition != name:
            raise ValueError(
                f"region {name!r} shares a base set's name, so it must be "
                f"exactly that base set, not {definition!r} (ADR-057)"
            )
        if isinstance(definition, dict):
            if set(definition) != {"cells"} or not isinstance(
                definition["cells"], str,
            ):
                raise ValueError(
                    f"region {name!r} must be an expression or {{ cells = ... }}; "
                    f"it has {sorted(definition)}"
                )
            continue
        tokens = str(definition).split()
        names, operators = tokens[0::2], tokens[1::2]
        if (
            not tokens
            or len(tokens) % 2 == 0
            or set(operators) - set(_OPERATORS)
            or len(set(operators)) > 1
        ):
            raise ValueError(
                f"region {name!r} = {definition!r}: write base sets joined by "
                f"one operator, 'and' or 'or', never both"
            )
        unknown = [n for n in names if n not in base_sets]
        if unknown:
            raise ValueError(
                f"region {name!r} names {unknown}, which are not base sets "
                f"({sorted(base_sets)})"
            )

    missing = [t for t in DECLARED_TABLES if t not in tables]
    if missing:
        raise ValueError(f"{path} declares no region for the table(s) {missing}")
    unknown_tables = sorted(set(tables) - set(DECLARED_TABLES))
    if unknown_tables:
        raise ValueError(
            f"{path} declares {unknown_tables}, which this exporter does not "
            f"write; the tables it writes are {list(DECLARED_TABLES)}"
        )
    absent = [r for r in REQUIRED_REGIONS if r not in regions]
    if absent:
        raise ValueError(
            f"{path} does not declare the region(s) {absent}, which the "
            "served index describes by name"
        )
    listed = [r for r in REGIONS_WITH_CODES if not isinstance(regions[r], str)]
    if listed:
        raise ValueError(
            f"region(s) {listed} must be written from base sets, so their "
            "served files carry gaul0_code; the index tells consumers to "
            "filter them on it"
        )
    for table, region in tables.items():
        if not isinstance(region, str) or region not in regions:
            raise ValueError(
                f"table {table!r} names {region!r}, which is not a declared "
                f"region ({sorted(regions)}); a table names a region, never a "
                "base set"
            )
    return Definitions(base_sets, regions, tables)


def carries_country(definitions: Definitions, region: str) -> bool:
    """A region written from base sets carries each cell's gaul0_code (#669)."""
    return isinstance(definitions.regions[region], str)


def describe_region(definitions: Definitions, region: str) -> str:
    """The region's definition, as written in ``regions.toml``."""
    definition = definitions.regions[region]
    if isinstance(definition, dict):
        return f"the tracked cell list {definition['cells']}"
    return definition


def resolve_regions(
    definitions: Definitions,
    definitions_dir: Path,
    codes_by_feature: dict[str, dict[int, int]],
) -> dict[str, list[int]]:
    """Each declared region's sorted cell ids.

    Base sets are read once: a tracked list from ``definitions_dir``, or the
    cells whose code, in the store feature the base set names, is not the
    no-unit code. ``codes_by_feature`` holds each such feature's codes.
    """
    def read_cells(filename: str) -> set[int]:
        return set(json.loads((definitions_dir / filename).read_text()))

    bases = {
        name: (
            read_cells(base["cells"]) if "cells" in base
            else {
                g for g, c in codes_by_feature[base["store_feature"]].items()
                if c != NO_UNIT_CODE
            }
        )
        for name, base in definitions.base_sets.items()
    }
    resolved: dict[str, list[int]] = {}
    for region, definition in definitions.regions.items():
        if isinstance(definition, dict):
            resolved[region] = sorted(read_cells(definition["cells"]))
            continue
        tokens = definition.split()
        cells = set(bases[tokens[0]])
        for operator, name in zip(tokens[1::2], tokens[2::2], strict=True):
            # Both operators named explicitly: an unknown one must never fall
            # through to a union (read_definitions refuses it first).
            if operator == "and":
                cells = cells & bases[name]
            elif operator == "or":
                cells = cells | bases[name]
            else:
                raise ValueError(f"region {region!r}: unknown operator {operator!r}")
        resolved[region] = sorted(cells)
    return resolved


def country_codes_from_store(store: Path) -> dict[int, int]:
    """Each cell's gaul0_code, as the store publishes it.

    Read from the exported store, not from GAUL, so the code a region file
    gives a cell, and every count in the index, is by construction the code
    the grid gives it. The feature is static: the first time step is read.

    Raises:
        ValueError: The store lacks either array, lays them out other than
            as ``gaul0_code (time, lat, lon)`` and ``pgid (lat, lon)``, or
            holds a code that is not a whole number.
    """
    import numpy as np
    import zarr

    try:
        group = zarr.open_consolidated(str(store), mode="r")
        pgid, code = group["pgid"], group["gaul0_code"]
        dims = (
            pgid.attrs.get("_ARRAY_DIMENSIONS"),
            code.attrs.get("_ARRAY_DIMENSIONS"),
        )
    except (KeyError, OSError, ValueError) as exc:
        msg = f"cannot read pgid and gaul0_code from {store}: {exc}"
        raise ValueError(msg) from exc
    if dims != (["lat", "lon"], ["time", "lat", "lon"]) or code.shape[1:] != pgid.shape:
        raise ValueError(
            f"the store at {store} lays out pgid {dims[0]} {pgid.shape} and "
            f"gaul0_code {dims[1]} {code.shape}; expected (lat, lon) and "
            "(time, lat, lon) over the same cells"
        )
    codes = code[0].ravel()
    if not np.isfinite(codes).all() or (codes != np.round(codes)).any():
        raise ValueError(
            f"the store at {store} has gaul0_code values that are not whole "
            "numbers"
        )
    return dict(zip(pgid[:].ravel().tolist(), codes.astype(int).tolist(), strict=True))


def check_tracked_land_gaul(
    definitions: Definitions,
    cells_of_region: dict[str, list[int]],
    tracked_land_gaul: set[int],
) -> None:
    """The tracked ``land_gaul_pgids.json`` must equal the declared land_gaul.

    The frozen package mirrors the tracked list, so installed readers get it;
    the served file is computed from ``regions.toml``. The two must not drift.

    Raises:
        ValueError: They differ.
    """
    differ = sorted(tracked_land_gaul ^ set(cells_of_region["land_gaul"]))
    if differ:
        raise ValueError(
            f"{len(differ)} cell(s) differ between the tracked "
            f"land_gaul_pgids.json and the declared land_gaul "
            f"({describe_region(definitions, 'land_gaul')}; first: "
            f"{differ[:5]}). If the grid's country codes changed, regenerate "
            "the tracked list with scripts/generate_land_gaul_region.py; if "
            "regions.toml's land_gaul changed, that is a contract change "
            "(ADR-057)."
        )


def write_region_files(
    output_dir: Path,
    definitions: Definitions,
    cells_of_region: dict[str, list[int]],
    code_of: dict[int, int],
) -> dict[str, int]:
    """Write one cell-id list per declared region.

    A region written from base sets also carries each cell's ``gaul0_code``
    (#669).

    Raises:
        ValueError: A served cell is not in the store's grid.
    """
    served = set().union(*cells_of_region.values())
    absent = sorted(served - set(code_of))
    if absent:
        raise ValueError(
            f"{len(absent)} served cell(s) are not in the store's pgid "
            f"(first: {absent[:5]}); the definitions describe another grid"
        )
    written: dict[str, int] = {}
    for region, pgids in cells_of_region.items():
        filename = f"region_{region}.csv"
        path = output_dir / filename
        with path.open("w") as handle:
            if carries_country(definitions, region):
                handle.write("priogrid_id,gaul0_code\n")
                for pgid in pgids:
                    handle.write(f"{pgid},{code_of[pgid]}\n")
            else:
                handle.write("priogrid_id\n")
                for pgid in pgids:
                    handle.write(f"{pgid}\n")
        written[filename] = len(pgids)
        print(f"  {filename:<24} {len(pgids):>6} rows  {path.stat().st_size:>8} bytes")
    return written


def write_macro_regions(
    output_dir: Path,
    countries: pd.DataFrame,
    definitions_dir: Path,
) -> int:
    """Write which countries belong to each macro-region.

    A row whose gaul0_code is empty is a country the macro-region claims and
    the grid does not have — The Gambia in africa, Luxembourg in europe. Those
    rows are written rather than dropped, because the reader package drops them
    silently and that is the behaviour this file exists to expose (#659, #660).
    The country lists are read from ``macro_regions.json``.
    """
    regions: dict[str, list[str]] = json.loads(
        (definitions_dir / "macro_regions.json").read_text(),
    )
    code_for = dict(
        zip(countries["gaul0_name"], countries["gaul0_code"], strict=True),
    )
    rows = []
    for region, names in regions.items():
        for country_name in names:
            rows.append(
                {
                    "region": region,
                    "gaul0_name": country_name,
                    "gaul0_code": code_for.get(country_name, ""),
                },
            )
    table = pd.DataFrame(rows)
    path = output_dir / "macro_regions.csv"
    table.to_csv(path, index=False)
    absent = int((table["gaul0_code"] == "").sum())
    print(
        f"  {'macro_regions.csv':<24} {len(table):>6} rows  "
        f"{path.stat().st_size:>8} bytes  ({absent} with no cells)",
    )
    return len(table)


def read_from_store(store: Path) -> dict:
    """``contract_version`` and ``build_commit``, as the store publishes them.

    Raises:
        ValueError: The store's combined metadata is missing, unreadable, or
            lacks either field — the index would then describe a store it
            cannot be matched against.
    """
    path = store / ".zmetadata"
    try:
        attrs = json.loads(path.read_text())["metadata"][".zattrs"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError(f"cannot read the store's metadata at {path}: {exc}") from exc
    # A null is refused like an absence: the store may publish a null build
    # identity when git could not answer, and an index naming a null commit
    # cannot be matched against anything.
    missing = [k for k in FROM_THE_STORE if attrs.get(k) is None]
    if missing:
        raise ValueError(f"the store at {store} does not publish {missing}")
    return {k: attrs[k] for k in FROM_THE_STORE}


def check_month_ids_on_views_scale(times, month_ids) -> None:
    """Refuse a store whose ``month_id`` is not its time axis on the VIEWS scale.

    The served tables number months by the store's own ``month_id``. If that
    coordinate were on another scale, every row would be too (#680).

    Raises:
        ValueError: Any month's id differs from ``(year - 1980) * 12 + month``.
    """
    import numpy as np

    from datafactory_provenance.constants import VIEWS_EPOCH_YEAR

    months = np.asarray(times).astype("datetime64[M]")
    on_scale = months.astype(np.int64) - (VIEWS_EPOCH_YEAR - 1970) * 12 + 1
    stored = np.asarray(month_ids)
    wrong = np.flatnonzero(on_scale != stored)
    if wrong.size:
        first = [
            f"{months[i]}: stored {int(stored[i])}, expected {int(on_scale[i])}"
            for i in wrong[:3]
        ]
        raise ValueError(
            f"the store's month_id values are not its time axis on the VIEWS "
            f"scale at {wrong.size} of the {len(stored)} month(s) checked; "
            f"first: {'; '.join(first)}"
        )


def write_country_month(
    output_dir: Path, store: Path, cells: set[int],
) -> tuple[int, list[str]]:
    """Write the country-month table over ``cells``; return rows and columns.

    Every extensive feature, summed per (month_id, country_id) by
    ``sum_by_unit``, on the store's own ``month_id`` values. Intensive
    features are not summable and static ones are not per-month (ADR-048), so
    neither is in the table. Read a year at a time: each month's sums depend
    only on that month.

    Raises:
        ValueError: The store does not declare its features or their
            aggregation types, or lacks the country feature or the month_id
            coordinate, or its month_id values are not its time axis on the
            VIEWS scale, or it declares no extensive feature. A table without
            the declaration could not tell a count from an index. Also every
            refusal of ``sum_by_unit``: a declared cell coded -1 or not in the
            grid, a missing count, or a code that is not a whole number.
    """
    import numpy as np
    import xarray as xr

    from datafactory_compilation.unit_aggregation import sum_by_unit

    with xr.open_zarr(str(store), consolidated=True) as ds:
        names = list(ds.attrs.get("feature_order") or [])
        declared = ds.attrs.get("feature_agg_types")
        needed = COUNTRY_FEATURE in names and "month_id" in ds.variables
        if declared is None or not needed:
            raise ValueError(
                f"the store at {store} does not declare feature_order and "
                f"feature_agg_types, or lacks {COUNTRY_FEATURE} or month_id; "
                "the country-month table needs all four"
            )
        agg_types = dict(zip(names, declared, strict=True))
        features = [f for f in names if agg_types[f] == "extensive"]
        if not features:
            raise ValueError(
                f"the store at {store} declares no extensive feature, so the "
                "country-month table would have no values"
            )
        pgids = ds["pgid"].values
        parts = []
        for start in range(0, ds.sizes["time"], MONTHS_PER_READ):
            part = ds.isel(time=slice(start, start + MONTHS_PER_READ))
            check_month_ids_on_views_scale(
                part["time"].values, part["month_id"].values,
            )
            # float32, one feature at a time, fill values decoded to NaN.
            values = np.stack([part[f].values for f in features], axis=-1)
            parts.append(sum_by_unit(
                values.astype(np.float32, copy=False),
                part[COUNTRY_FEATURE].values,
                pgids,
                part["month_id"].values,
                features,
                agg_types,
                cells,
                key=COUNTRY_KEY,
                unit_feature=COUNTRY_FEATURE,
            ))
    table = pd.concat(parts).reset_index()
    table.to_csv(output_dir / COUNTRY_MONTH_FILE, index=False)
    return len(table), list(table.columns)


def cells_per_country(code_of: dict[int, int], cells: set[int]) -> dict[int, int]:
    """How many of ``cells`` carry each gaul0_code, as the store gives it.

    Counted over a served region, not over the whole grid: a consumer who
    filters ``land_gaul`` for a code finds this many cells. Over the whole
    grid the counts include cells outside every served region, which is
    how the index came to publish 102 cells for Western Sahara (101 in
    land_gaul) and 16 for the Kuril Islands (none) — #667. Taken from the
    store's codes, the same ones the region files carry, so the count and
    a filter of the file always agree.
    """
    counts: dict[int, int] = {}
    for cell in cells:
        counts[code_of[cell]] = counts.get(code_of[cell], 0) + 1
    return counts


def check_codes_are_named(cells_of: dict[int, int], countries: pd.DataFrame) -> None:
    """Refuse a code the store gives a served cell that the country table lacks.

    The region files take codes from the store and the country table takes
    names from GAUL. A code in one and not the other means the store was
    exported from a different GAUL than the one read here.

    Raises:
        ValueError: The store gives a cell of a served region file an unnamed
            code.
    """
    named = set(countries["gaul0_code"].astype(int))
    unnamed = sorted(c for c in cells_of if c != NO_UNIT_CODE and c not in named)
    if unnamed:
        raise ValueError(
            f"the store gives served cells gaul0_code(s) {unnamed[:5]} that "
            "gaul0_countries.csv does not name; the store and the GAUL "
            "tables come from different GAUL data"
        )


def check_disputed_units(countries: pd.DataFrame) -> None:
    """Refuse a named disputed unit whose code GAUL does not give that name.

    The codes in ``DISPUTED_UNITS`` are typed; a GAUL release that
    renumbers one would otherwise publish a count for some other unit.

    Raises:
        ValueError: A code is absent from GAUL, or names a different unit.
    """
    names = {int(c): str(n) for c, n in
             zip(countries["gaul0_code"], countries["gaul0_name"], strict=True)}
    for name, code, _ in DISPUTED_UNITS:
        found = names.get(code)
        if found is None or found.casefold() != name.casefold():
            raise ValueError(
                f"DISPUTED_UNITS names code {code} {name!r}, but GAUL gives "
                f"that code {found!r}; update the list for this GAUL release"
            )


# Disputed territories with their own country code, named for the index.
# The names are prose; the cell counts are computed (#678).
DISPUTED_UNITS: tuple[tuple[str, int, str], ...] = (
    ("Western Sahara", 167, "not in Morocco"),
    ("Jammu and Kashmir", 245, "not in India"),
    ("Arunachal Pradesh", 226, "not in India"),
    ("Kuril Islands", 249, "not in Russia"),
    ("Aksai Chin", 224, "not in China or India"),
    ("Hala'ib Triangle", 133, ""),
    ("Ilemi Triangle", 135, ""),
    ("Abyei", 100, ""),
    ("Senkaku Islands", 268, ""),
    ("Scarborough Reef", 267, ""),
    ("Palestine", 261, ""),
)


def build_index(
    written: dict[str, int],
    from_store: dict,
    n_cells_of_country: dict[int, int],
    n_units: int,
    country_month_columns: list[str],
    definitions: Definitions,
    no_country: int,
) -> dict:
    """Describe what was published, so a consumer can discover it.

    A served file nobody can find is not an interface. This index is the
    entry point: fetch it first, and it names everything else.

    SEAM — second factory. A feature factory serving its own artifacts will
    need either its own index beside this one, or a merged index. Merging
    means agreeing a schema now that neither factory owns alone; a separate
    index means consumers fetch two. Neither is decided. Do not assume this
    file is the only one a consumer will ever read.
    """
    land = written["region_land.csv"]
    land_gaul = written["region_land_gaul.csv"]
    legacy = written["region_africa_me_legacy.csv"]
    legacy_gaul = written["region_africa_me_gaul.csv"]
    table_region = definitions.tables["country_month"]
    table_cells = written[f"region_{table_region}.csv"]
    n_units_served = len([c for c in n_cells_of_country if c != NO_UNIT_CODE])
    return {
        # The store this set was generated with (#678). A consumer checks
        # these against the store's own attributes before using both.
        **from_store,
        "description": (
            "Reference tables for interpreting the VIEWS data factory grid. "
            "Every file here is CSV with a header row. Nothing needs to be "
            "installed to read them."
        ),
        "no_unit_code": NO_UNIT_CODE,
        "no_unit_meaning": (
            f"A code of {NO_UNIT_CODE} means the cell has no administrative "
            "unit — ocean, or outside GAUL coverage."
        ),
        # ADR-057: every served region and table's cell set is declared in
        # one file; its definitions are published so the rule travels with
        # the data.
        "declared_cell_sets": {
            "rule": (
                "Each region is a base set; base sets joined by one "
                "operator, 'and' or 'or', never both; or a tracked cell list. "
                "Each table names the region whose cells it adds up. Declared "
                "in region_definitions/regions.toml of the views-datafactory "
                "repository (ADR-057)."
            ),
            "base_sets": {
                name: base["describes"]
                for name, base in definitions.base_sets.items()
            },
            "regions": {
                region: describe_region(definitions, region)
                for region in definitions.regions
            },
            "tables": dict(definitions.tables),
        },
        "choosing_a_region": {
            "land": (
                f"all {land:,} land cells. {no_country} of them have no "
                "country (empty gaul0_name): no GAUL 2024 polygon overlaps "
                "the cell. A few are remote islands; most are coastal cells "
                "where GAUL's coastline stops short of land PRIO-GRID counts."
            ),
            "land_gaul": (
                f"the {land_gaul:,} land cells that do have a country. A "
                f"strict subset of land: the same cells minus those {no_country}."
            ),
            "which_to_use": (
                f"region_{table_region}.csv if your totals must match "
                "country_month.csv, which adds up its cells. land_gaul if "
                "every cell must carry a country and only PRIO-GRID land "
                "should count. land if you want all PRIO-GRID land and can "
                f"tolerate {no_country} cells with no country."
            ),
            "one_country": (
                f"the cells of one country: filter region_{table_region}.csv "
                "on gaul0_code, with the code from gaul0_countries.csv; "
                "these are the cells its country-month rows add up. Filter "
                "region_land_gaul.csv instead for its PRIO-GRID land cells "
                "only. The code in either file is the grid's own gaul0_code "
                "for the cell."
            ),
            "one_macro_region": (
                f"filter region_{table_region}.csv on the gaul0_codes that "
                "macro_regions.csv lists for that region; its total is then "
                "the sum of those countries' country_month.csv rows. A "
                "country it lists with an empty code has no cells."
            ),
            "gaul_coded": (
                f"the {written['region_gaul_coded.csv']:,} cells GAUL gives "
                "a country, land or not. It adds to land_gaul the cells "
                "PRIO-GRID's land leaves out: Antarctica, Greenland, "
                "territories that are not states, and island cells."
            ),
            "africa_me_legacy_and_africa_me_gaul": (
                f"Africa and the Middle East, {legacy:,} and {legacy_gaul:,} "
                "cells. The same distinction: _gaul excludes cells with no "
                "country."
            ),
        },
        "derivable_without_a_file": {
            "global": (
                f"every cell, priogrid_id 1 to {N_CELLS} inclusive. Not "
                "served because it is a range."
            ),
        },
        "country_coding": {
            "summary": (
                "Country codes come from GAUL, which follows UN practice. "
                "Three consequences surprise people, so they are stated "
                "here rather than discovered. See issues 659, 660 and 341."
            ),
            "small_states_absent": {
                "meaning": (
                    "A country too small to hold the largest share of any "
                    "0.5-degree cell gets no cells, and no code. Filtering "
                    "for it returns nothing, with no error. Its events are "
                    "published under a neighbour."
                ),
                "known_cases": [
                    "The Gambia (published as Senegal)",
                    "Luxembourg (published as Germany)",
                    "Singapore (published as Malaysia)",
                    "Andorra, Liechtenstein, Monaco, San Marino, Holy See",
                    "Macao SAR (Hong Kong SAR does have cells)",
                ],
            },
            "contested_places_folded_in": {
                "meaning": (
                    "Places under contested control are published under the "
                    "state the UN recognises, not as themselves."
                ),
                "known_cases": [
                    "Kosovo -> Serbia",
                    "Somaliland -> Somalia",
                    "Crimea -> Ukraine",
                    "Abkhazia -> Georgia",
                    "South Ossetia -> Georgia",
                    "Nagorno-Karabakh -> Azerbaijan",
                    "Northern Cyprus -> Cyprus",
                    "Transnistria -> Republic of Moldova",
                ],
            },
            "disputed_units_kept_separate": {
                "meaning": (
                    "Some disputed territories have their own country code "
                    "and are therefore NOT included in the country that "
                    "claims them. A total for India excludes Jammu and "
                    "Kashmir; a total for Morocco excludes Western Sahara."
                ),
                "known_cases": [
                    *(
                        f"{name} (code {code}, {n_cells_of_country[code]} cells "
                        f"in {table_region}){' ' + where if where else ''}"
                        if n_cells_of_country.get(code)
                        else f"{name} (code {code}){' ' + where if where else ''}"
                        "; no cells in any served region"
                        for name, code, where in DISPUTED_UNITS
                    ),
                ],
            },
        },
        "files": {
            "gaul0_countries.csv": {
                "columns": ["gaul0_code", "gaul0_name", "iso3"],
                "rows": written["gaul0_countries.csv"],
                "describes": (
                    "the gaul0_code feature in the grid. Of its "
                    f"{n_units} units, {n_units_served} have cells in "
                    f"region_{table_region}.csv and so rows in the "
                    "country-month table; filtering that region for any of "
                    "the others returns nothing, with no error."
                ),
            },
            "gaul1_admin1.csv": {
                "columns": ["gaul1_code", "gaul1_name"],
                "rows": written["gaul1_admin1.csv"],
                "describes": "the gaul1_code feature in the grid",
            },
            "gaul2_admin2.csv": {
                "columns": ["gaul2_code", "gaul2_name"],
                "rows": written["gaul2_admin2.csv"],
                "describes": "the gaul2_code feature in the grid",
            },
            "macro_regions.csv": {
                "columns": ["region", "gaul0_name", "gaul0_code"],
                "rows": written["macro_regions.csv"],
                "describes": (
                    "which countries belong to each macro-region. An empty "
                    "gaul0_code means the macro-region claims that country "
                    "and the grid has no cells for it."
                ),
            },
            COUNTRY_MONTH_FILE: {
                "columns": country_month_columns,
                "rows": written[COUNTRY_MONTH_FILE],
                "region": table_region,
                "describes": (
                    "each extensive feature summed per country and month over "
                    f"the {table_cells:,} cells of region_{table_region}.csv "
                    f"({describe_region(definitions, table_region)}; ADR-057). "
                    "month_id is on the grid's month_id scale; country_id is "
                    "the grid's gaul0_code. "
                    + "Intensive features (indices) cannot be summed and "
                    "static ones do not vary by month, so neither is in this "
                    "table; read them from the grid. Counts of events and "
                    "deaths (ged_*, acled_*) hold zeros that were not observed "
                    "after a source's last_valid_month_ids and before its "
                    "first_valid_month_ids. Population and built-up area are "
                    "stocks: they add up over cells, never over months, and "
                    "their recent months are interpolated toward the "
                    "provider's projected 2025 and 2030 epochs (ADR-052 §6)."
                ),
            },
            **{
                f"region_{region}.csv": {
                    "columns": (
                        ["priogrid_id", "gaul0_code"]
                        if carries_country(definitions, region)
                        else ["priogrid_id"]
                    ),
                    "rows": written[f"region_{region}.csv"],
                    "describes": f"the cells of region '{region}'",
                    "definition": describe_region(definitions, region),
                    "added_up_by": sorted(
                        f"{table}.csv" for table, named in definitions.tables.items()
                        if named == region
                    ),
                }
                for region in definitions.regions
            },
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--gaul-dir",
        type=Path,
        default=DEFAULT_GAUL_DIR,
        help=f"harvested GAUL tables (default: {DEFAULT_GAUL_DIR})",
    )
    parser.add_argument(
        "--definitions-dir",
        type=Path,
        default=DEFAULT_DEFINITIONS_DIR,
        help=f"tracked region definitions (default: {DEFAULT_DEFINITIONS_DIR})",
    )
    parser.add_argument(
        "--store",
        type=Path,
        required=True,
        help="the zarr store this run exported; the index takes its "
             "contract_version and build_commit from it",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/reference"),
        help="where to write the CSVs (default: data/reference)",
    )
    args = parser.parse_args()

    if not args.gaul_dir.is_dir():
        print(
            f"ERROR: GAUL directory not found: {args.gaul_dir}\n"
            f"Run scripts/harvest_gaul.py first.",
            file=sys.stderr,
        )
        return 1

    try:
        from_store = read_from_store(args.store)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    from datafactory_provenance.pipeline_lock import hold_pipeline_lock

    # Inside the monthly run this is a no-op (the run holds the lock); run
    # by hand it refuses to write while the run is writing the same files.
    hold_pipeline_lock()

    # Everything is written to a staging directory first and published by
    # rename, index.json last. A failure part-way leaves the served set as
    # it was, and a consumer never reads a half-written file (C-144, as in
    # export_zarr.py).
    args.output_dir.mkdir(parents=True, exist_ok=True)
    staging = args.output_dir / ".staging"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir()

    try:
        tables = {
            "gaul0_countries.csv": build_country_table(args.gaul_dir),
            "gaul1_admin1.csv": build_admin_table(args.gaul_dir, 1),
            "gaul2_admin2.csv": build_admin_table(args.gaul_dir, 2),
        }
        check_disputed_units(tables["gaul0_countries.csv"])

        written: dict[str, int] = {}
        for filename, table in tables.items():
            path = staging / filename
            table.to_csv(path, index=False)
            written[filename] = len(table)
            print(f"  {filename:<24} {len(table):>6} rows  "
                  f"{path.stat().st_size:>8} bytes")

        definitions = read_definitions(args.definitions_dir)
        code_of = country_codes_from_store(args.store)
        cells_of_region = resolve_regions(
            definitions, args.definitions_dir, {"gaul0_code": code_of},
        )
        tracked_land_gaul = set(json.loads(
            (args.definitions_dir / "land_gaul_pgids.json").read_text()))
        tracked_africa_gaul = set(cells_of_region["africa_me_gaul"])
        expected_africa_gaul = (
            set(cells_of_region["africa_me_legacy"])
            & set(cells_of_region["gaul_coded"])
        )
        # A store of another grid is named as that before any comparison.
        written.update(write_region_files(
            staging, definitions, cells_of_region, code_of,
        ))
        check_tracked_land_gaul(definitions, cells_of_region, tracked_land_gaul)
        if tracked_africa_gaul != expected_africa_gaul:
            differ = sorted(tracked_africa_gaul ^ expected_africa_gaul)
            raise ValueError(
                f"{len(differ)} cell(s) differ between the tracked "
                "africa_me_gaul_pgids.json and africa_me_legacy cells with a "
                f"country in this store (first: {differ[:5]}); regenerate it "
                "with scripts/generate_africa_me_gaul_region.py"
            )
        written["macro_regions.csv"] = write_macro_regions(
            staging, tables["gaul0_countries.csv"], args.definitions_dir,
        )

        countries = tables["gaul0_countries.csv"]
        table_region = definitions.tables["country_month"]
        table_cells = set(cells_of_region[table_region])
        # Cells per country over the table's region: the counts the index
        # states are then the cells the country table adds up.
        n_cells_of_country = cells_per_country(code_of, table_cells)
        # Every code a served file publishes must be named, not only the
        # table's: a region file carries codes too.
        served_with_codes = set().union(*(
            cells_of_region[r] for r in definitions.regions
            if carries_country(definitions, r)
        ))
        check_codes_are_named(cells_per_country(code_of, served_with_codes), countries)
        # Units in the country table, not counting the -1 "no unit" row.
        n_units = int((countries["gaul0_code"] != NO_UNIT_CODE).sum())
        # ADR-057: the table adds up the cells of its declared region.
        written[COUNTRY_MONTH_FILE], country_month_columns = write_country_month(
            staging, args.store, table_cells,
        )
        index = build_index(
            written, from_store, n_cells_of_country, n_units,
            country_month_columns, definitions,
            no_country=sum(
                code_of[g] == NO_UNIT_CODE for g in cells_of_region["land"]
            ),
        )
        (staging / "index.json").write_text(json.dumps(index, indent=2) + "\n")
    except (ValueError, KeyError, OSError, RuntimeError, TypeError) as exc:
        # Nothing was published; the staging directory goes too. ValueError
        # includes every refusal of the unit sums (sum_by_unit), which is how
        # the table conserves the grid (ADR-040): a cell it cannot place in
        # exactly one row stops the run instead of being dropped.
        shutil.rmtree(staging, ignore_errors=True)
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    for filename in [*sorted(written), "index.json"]:
        os.replace(staging / filename, args.output_dir / filename)
    staging.rmdir()
    # A region removed from regions.toml must not stay served, stale and
    # absent from the index.
    for stale in sorted(args.output_dir.glob("region_*.csv")):
        if stale.name not in written:
            stale.unlink()
            print(f"  removed {stale.name}: no longer a declared region")

    print(f"\nPublished {len(written) + 1} files to {args.output_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
