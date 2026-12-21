#!/usr/bin/env python3
"""Export the reference tables a consumer needs to interpret the served grid.

The grid publishes ``gaul0_code``, ``gaul1_code`` and ``gaul2_code`` as bare
integers. Nothing served explains them, so a consumer who installs nothing
cannot turn 223 into "Afghanistan". This script writes the keys as files, to
be served beside the grid.

These are *reference data* in Helland's sense: created and managed by one
service and published for others to use. This repository is their custodian,
so it publishes versions rather than shipping a reader (ADR-054, #655).

Every file is CSV deliberately, except one. These tables are small and their
job is to be readable by anything — a shell script, R, Stata, a spreadsheet —
not to be efficient. The country-month table is about 7 MB. The exception is
the admin-1-month table: as CSV it would be about 85 MB, so it is Parquet
(zstd), about 11 MB, which pandas, R's arrow and DuckDB read directly (#725).

It also writes those two unit tables: the store's extensive features per
month and per country (#679) or per GAUL admin-1 unit (#725). Features of a
cell source (population, built-up area) are summed over the cells of the
region each table declares in ``region_definitions/regions.toml`` — today
``gaul_coded``, every cell GAUL gives a country (ADR-057). Which cells each
served region and table holds is read from that file, never written here.
The UCDP and ACLED features are not summed over cells: they are taken from
the compiler's unit tables (``--ucdp-units``, ``--acled-units``), where each
event counts for the country and admin-1 unit its own coordinates lie in
(ADR-058), and both tables are compared with the event files
(``--ucdp-viewpoint``, ``--acled-viewpoint``) before anything is published.
The admin-1 totals are checked to sum to the country totals (ADR-040,
Invariant 2). The sums are the producer's own (``sum_by_unit``), not the installed
reader's, which ADR-054 §5 deletes (#722).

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
from typing import TYPE_CHECKING, NamedTuple

import pandas as pd

if TYPE_CHECKING:
    import numpy as np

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

# The admin-1-month table (#725): the same sums per GAUL admin-1 unit, keyed
# by gaul1_code with each unit's gaul0_code beside it. Its declared region
# must be the country table's, so that it nests into it (ADR-040, Invariant 2).
ADMIN1_MONTH_FILE = "admin1_month.parquet"
ADMIN1_FEATURE = "gaul1_code"
# How far an admin-1 sum added up to its country may differ from the country
# table's own sum. Both are float32, and adding in a different order rounds
# differently: by about one float32 step, 1.1e-7 relative (measured on 200,000
# random values, 2026-12-11). Any real discrepancy is far larger.
NESTING_RTOL = 1e-6
# The event tables (ADR-058 clause 4): the compiler's unit_month.parquet for
# each event source, the same features summed by each event's own country and
# admin-1 unit. The served tables take their event columns from these, not
# from the label sums over cells. Their key columns, as the compiler writes
# them, and the store's name for the ACLED feature list. UCDP is the store's
# base source and has no such list.
EVENT_TABLE_KEYS = ("unit_gaul0_code", "unit_gaul1_code", "month_id")
ACLED_SOURCE = "acled_features"
DEFAULT_UCDP_UNITS = Path("data/compiled/unit_month.parquet")
DEFAULT_ACLED_UNITS = Path("data/compiled/acled/unit_month.parquet")
# How many of the largest per-country changes the run log lists per feature.
CHANGES_LISTED = 5
# Country values that are not sums (#727). V-Dem is broadcast per country
# on the grid (build_vdem_v1, matched through GAUL's ISO3), so a country's
# cells share one value, which is taken and checked. SHDI is GDL's own
# national value, read from the harvest, because the grid holds subnational
# values. Each is added only when the store declares the source, under these
# keys of its source_features.
VDEM_SOURCE = "vdem_features"
SHDI_SOURCE = "shdi_features"
SHDI_PREFIX = "shdi_"

# GAUL's own list of admin-1 units: the attribute table of the L1 shapefile
# the monthly run's harvest unpacks under shapefiles/ (harvest_gaul.py). It
# is found as the harvester finds its files, by name anywhere under that
# directory, because the layout is whatever FAO's zip holds. The per-cell
# tables name only units that win a cell, so the units that win none are
# counted from this one.
GAUL_SHAPEFILES = "shapefiles"
GAUL_L1_ATTRIBUTES = "GAUL_2024_L1.dbf"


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
# The tables the file must declare a region for, and the only ones it may,
# with the file each is served as.
TABLE_FILES = {
    "country_month": COUNTRY_MONTH_FILE,
    "admin1_month": ADMIN1_MONTH_FILE,
}
DECLARED_TABLES = tuple(TABLE_FILES)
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
    if tables["admin1_month"] != tables["country_month"]:
        raise ValueError(
            f"admin1_month adds up region {tables['admin1_month']!r} and "
            f"country_month region {tables['country_month']!r}; they must "
            "name the same region, or admin-1 totals cannot sum to country "
            "totals (ADR-040, Invariant 2)"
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


def codes_from_store(store: Path, feature: str = COUNTRY_FEATURE) -> dict[int, int]:
    """Each cell's code in ``feature`` (gaul0_code by default), as the store
    publishes it.

    Read from the exported store, not from GAUL, so the code a region file
    gives a cell, and every count in the index, is by construction the code
    the grid gives it. The feature is static: the first time step is read.

    Raises:
        ValueError: The store lacks either array, lays them out other than
            as ``feature (time, lat, lon)`` and ``pgid (lat, lon)``, or
            holds a code that is not a whole number.
    """
    import numpy as np
    import zarr

    try:
        group = zarr.open_consolidated(str(store), mode="r")
        pgid, code = group["pgid"], group[feature]
        dims = (
            pgid.attrs.get("_ARRAY_DIMENSIONS"),
            code.attrs.get("_ARRAY_DIMENSIONS"),
        )
    except (KeyError, OSError, ValueError) as exc:
        msg = f"cannot read pgid and {feature} from {store}: {exc}"
        raise ValueError(msg) from exc
    if dims != (["lat", "lon"], ["time", "lat", "lon"]) or code.shape[1:] != pgid.shape:
        raise ValueError(
            f"the store at {store} lays out pgid {dims[0]} {pgid.shape} and "
            f"{feature} {dims[1]} {code.shape}; expected (lat, lon) and "
            "(time, lat, lon) over the same cells"
        )
    codes = code[0].ravel()
    if not np.isfinite(codes).all() or (codes != np.round(codes)).any():
        raise ValueError(
            f"the store at {store} has {feature} values that are not whole "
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
    ``countries`` does not name: one GAUL does not list, so no row in the
    country table, which has every country of GAUL's own list (ADR-058,
    amendment of 2026-12-21). Those rows are written rather than dropped,
    because the reader package drops them silently and that is the
    behaviour this file exists to expose (#659, #660). A country with no
    cell is named and has its code: its rows belong in its region's sum.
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
        f"{path.stat().st_size:>8} bytes  ({absent} with no code)",
    )
    return len(table)


def read_from_store(store: Path) -> dict:
    """``contract_version`` and ``build_commit``, as the store publishes them.

    Raises:
        ValueError: The store's combined metadata is missing, unreadable, or
            lacks either field — the index would then describe a store it
            cannot be matched against.
    """
    attrs = store_attrs(store)
    # A null is refused like an absence: the store may publish a null build
    # identity when git could not answer, and an index naming a null commit
    # cannot be matched against anything.
    missing = [k for k in FROM_THE_STORE if attrs.get(k) is None]
    if missing:
        raise ValueError(f"the store at {store} does not publish {missing}")
    return {k: attrs[k] for k in FROM_THE_STORE}


def store_attrs(store: Path) -> dict:
    """The store's root attributes, from its combined metadata.

    Raises:
        ValueError: The combined metadata is missing or unreadable.
    """
    path = store / ".zmetadata"
    try:
        return dict(json.loads(path.read_text())["metadata"][".zattrs"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError(f"cannot read the store's metadata at {path}: {exc}") from exc


def harvest_path(given: Path | None, source: str) -> Path:
    """``given``, or the harvester's own output path for ``source``.

    The harvesters own their paths. They are imported only when a path is
    needed, because they bring their download dependencies with them.

    Raises:
        ValueError: The harvester cannot be imported.
    """
    if given is not None:
        return given
    try:
        if source == SHDI_SOURCE:
            from datafactory_harvester.sources.shdi import ShdiConfig

            return ShdiConfig().output_path
        from datafactory_harvester.sources.vdem import VdemConfig

        return VdemConfig().output_path
    except ImportError as exc:
        msg = f"cannot find the {source} harvest: {exc}; pass its path"
        raise ValueError(msg) from exc


def add_country_values(
    country_table: pd.DataFrame, vdem: pd.DataFrame, attrs: dict,
    countries: pd.DataFrame, shdi_source: Path | None,
) -> tuple[pd.DataFrame, list[str], list[str]]:
    """The country table with V-Dem and SHDI beside the sums (#727).

    V-Dem is the value the country's cells share on the grid; SHDI is GDL's
    national value. Both are added only when the store declares the source;
    the table keeps one row per (month_id, country_id).

    Returns:
        The table, and the V-Dem and SHDI columns added.

    Raises:
        ValueError: A join would add or drop a row, or the SHDI harvest
            cannot give the national values (``shdi_national_values``).
    """
    keys = ["month_id", COUNTRY_KEY]
    vdem_features = [c for c in vdem.columns if c not in keys]
    shdi_features = list(
        (attrs.get("source_features") or {}).get(SHDI_SOURCE) or [])
    table = country_table.merge(vdem, on=keys, how="left", validate="one_to_one")
    if shdi_features:
        shdi = shdi_national_values(
            harvest_path(shdi_source, SHDI_SOURCE), countries, shdi_features,
            sorted(table["month_id"].unique().tolist()), attrs,
        )
        table = table.merge(shdi, on=keys, how="left", validate="one_to_one")
    if len(table) != len(country_table):
        raise ValueError(
            f"adding country values changed the country table from "
            f"{len(country_table)} to {len(table)} rows"
        )
    return table, vdem_features, shdi_features


def describe_country_values(
    table: pd.DataFrame, countries: pd.DataFrame, vdem_features: list[str],
    shdi_features: list[str], attrs: dict, vdem_source: Path | None,
) -> dict:
    """What the country values cannot hold, computed for index.json.

    Raises:
        ValueError: The V-Dem harvest is unreadable while the store declares
            V-Dem.
    """
    from datafactory_provenance.constants import VIEWS_EPOCH_YEAR

    name_of = dict(zip(countries["gaul0_code"].astype(int),
                       countries["gaul0_name"], strict=True))
    served = sorted(set(table[COUNTRY_KEY].astype(int)))
    out: dict = {}
    if vdem_features:
        last = (attrs.get("last_valid_month_ids") or {}).get(
            "last_valid_vdem_month_id")
        if last is None:
            raise ValueError(
                "the store declares V-Dem but no last_valid_vdem_month_id, so "
                "its gaps cannot be told from its end"
            )
        hold = (attrs.get("vdem_viewpoint") or {}).get("hold")
        if not hold:
            raise ValueError(
                "the store declares V-Dem but not how it was held past its "
                "last year (vdem_viewpoint.hold), so the held months and "
                "their error could not be disclosed (ADR-052 §5, #740)"
            )
        observed = table[table["month_id"] <= last]
        # The age is 0 on every observed row, values or not: it says nothing
        # about whether the country has a V-Dem value.
        indices = [f for f in vdem_features if f != hold["age_feature"]]
        has_value = observed[indices].notna().any(axis=1)
        months_with = has_value.groupby(observed[COUNTRY_KEY]).sum()
        n_months = observed["month_id"].nunique()
        try:
            units = pd.read_parquet(
                harvest_path(vdem_source, VDEM_SOURCE),
                columns=["country_text_id", "year"])
        except (OSError, KeyError, ValueError) as exc:
            msg = f"cannot read V-Dem's units from {vdem_source}: {exc}"
            raise ValueError(msg) from exc
        first_year = (int(table["month_id"].min()) - 1) // 12 + VIEWS_EPOCH_YEAR
        recent = units[units["year"] >= first_year]["country_text_id"]
        served_iso3 = set(countries.loc[
            countries["gaul0_code"].isin(served), "iso3"].dropna())
        out["vdem"] = {
            "source": "the grid: the one value every cell of the country holds",
            "units_without_cells": {
                "units": sorted(set(recent) - served_iso3),
                "meaning": (
                    f"V-Dem country codes with a year from {first_year} on "
                    "that no served country carries as ISO3: no country row "
                    "holds them. Most are states that ceased to exist (DDR, "
                    "YMD). Every country in GAUL's own list has a row, so a "
                    "small state with no cell is listed under "
                    "countries_without_values instead."
                ),
            },
            # With no V-Dem month in the table, no country lacks a value it
            # could have had.
            "countries_without_values": sorted(
                name_of.get(c, str(c)) for c in served
                if n_months and months_with.get(c, 0) == 0),
            "countries_with_gaps": {
                name_of.get(c, str(c)): int(n_months - months_with.get(c, 0))
                for c in served
                if 0 < months_with.get(c, 0) < n_months
            },
            "gaps_meaning": (
                f"months up to {last} (V-Dem's last valid month) in which "
                "the country has no V-Dem value, such as successor states "
                "before they existed"
            ),
            "held": {
                **hold,
                "meaning": (
                    f"after month {last}, V-Dem's last observed month, each "
                    f"country observed in {hold['last_observed_year']} keeps "
                    f"that year's values for at most {hold['max_months']} "
                    f"months. {hold['age_feature']} says how many months a "
                    f"value has been held (0 when observed); keep rows where "
                    f"it is 0 to refuse held values. backtest.errors is the "
                    f"error a one-year hold made the last time it could be "
                    f"checked."
                ),
            },
        }
    if shdi_features:
        has_shdi = table[shdi_features].notna().any(axis=1).groupby(
            table[COUNTRY_KEY]).any()
        out["shdi"] = {
            "source": (
                "GDL's own national rows, joined through ISO3; not the grid, "
                "which holds subnational values"
            ),
            "countries_without_values": sorted(
                name_of.get(c, str(c)) for c in served
                if not has_shdi.get(c, False)),
            "last_year": int(
                table.loc[table[shdi_features].notna().any(axis=1), "month_id"]
                .max() - 1) // 12 + VIEWS_EPOCH_YEAR
            if table[shdi_features].notna().any().any() else None,
            "after_last_year": "empty: SHDI is not carried forward",
        }
    return out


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


class UnitTables(NamedTuple):
    """What one read of the store gives the reference set."""

    #: Extensive features summed per (month_id, country_id).
    country: pd.DataFrame
    #: The same per (month_id, gaul1_code), with each unit's gaul0_code.
    admin1: pd.DataFrame
    #: V-Dem per (month_id, country_id): the one value the country's cells
    #: share. Keys only when the store declares no V-Dem.
    vdem: pd.DataFrame
    #: Every extensive feature summed per month_id over the whole grid, the
    #: cells outside ``cells`` included. What the event tables must add up to.
    world: pd.DataFrame


def sum_unit_tables(store: Path, cells: set[int]) -> UnitTables:
    """The country-month and admin-1-month tables over ``cells``, and the
    country's V-Dem values.

    Every extensive feature, summed per month and unit by ``sum_by_unit``,
    on the store's own ``month_id`` values: per ``(month_id, country_id)``,
    and per ``(month_id, gaul1_code)`` with each admin-1 unit's
    ``gaul0_code`` beside it. Intensive features are not summable and static
    ones are not per-month (ADR-048), so neither is in the tables. Both come
    from one read of the store, a year at a time: each month's sums depend
    only on that month, and the store is read once rather than twice.

    Raises:
        ValueError: The store does not declare its features or their
            aggregation types, or lacks a unit code feature or the month_id
            coordinate, or its month_id values are not its time axis on the
            VIEWS scale, or it declares no extensive feature. A table without
            the declaration could not tell a count from an index. An admin-1
            unit has cells in more than one country, so its total belongs to
            no single country row. Also every refusal of ``sum_by_unit``: a
            declared cell coded -1 or not in the grid, a missing count, or a
            code that is not a whole number. A country whose cells disagree
            on a V-Dem value (``country_constant_values``).
    """
    import numpy as np
    import xarray as xr

    from datafactory_compilation.unit_aggregation import sum_by_unit

    with xr.open_zarr(str(store), consolidated=True) as ds:
        names = list(ds.attrs.get("feature_order") or [])
        declared = ds.attrs.get("feature_agg_types")
        needed = (
            COUNTRY_FEATURE in names and ADMIN1_FEATURE in names
            and "month_id" in ds.variables
        )
        if declared is None or not needed:
            raise ValueError(
                f"the store at {store} does not declare feature_order and "
                f"feature_agg_types, or lacks {COUNTRY_FEATURE}, "
                f"{ADMIN1_FEATURE} or month_id; the unit tables need all five"
            )
        agg_types = dict(zip(names, declared, strict=True))
        features = [f for f in names if agg_types[f] == "extensive"]
        if not features:
            raise ValueError(
                f"the store at {store} declares no extensive feature, so the "
                "unit tables would have no values"
            )
        vdem = list((ds.attrs.get("source_features") or {}).get(VDEM_SOURCE) or [])
        pgids = ds["pgid"].values
        in_cells = np.isin(pgids, np.fromiter(cells, dtype=np.int64))
        country_parts, admin1_parts, vdem_parts, world_parts = [], [], [], []
        parents = None
        for start in range(0, ds.sizes["time"], MONTHS_PER_READ):
            part = ds.isel(time=slice(start, start + MONTHS_PER_READ))
            check_month_ids_on_views_scale(
                part["time"].values, part["month_id"].values,
            )
            # float32, one feature at a time, fill values decoded to NaN.
            values = np.stack(
                [part[f].values for f in features], axis=-1,
            ).astype(np.float32, copy=False)
            month_ids = part["month_id"].values
            world_parts.append(pd.DataFrame(
                np.nansum(values, axis=(1, 2), dtype=np.float64),
                index=pd.Index(month_ids, name="month_id"), columns=features,
            ))
            country = part[COUNTRY_FEATURE].values
            admin1 = part[ADMIN1_FEATURE].values
            for parts, codes, key, feature in (
                (country_parts, country, COUNTRY_KEY, COUNTRY_FEATURE),
                (admin1_parts, admin1, ADMIN1_FEATURE, ADMIN1_FEATURE),
            ):
                parts.append(sum_by_unit(
                    values, codes, pgids, month_ids, features, agg_types,
                    cells, key=key, unit_feature=feature,
                ))
            vdem_parts.append(country_constant_values(
                np.stack([part[f].values[:, in_cells] for f in vdem], axis=-1)
                if vdem else np.empty((len(month_ids), int(in_cells.sum()), 0)),
                country[:, in_cells], month_ids, vdem,
            ))
            if parents is None:
                # Each admin-1 unit's country, from the first month: the
                # codes are static, one array written into every month
                # (assemble_grid). If a later month differed, its units
                # would lack a country and check_admin1_nests refuses the
                # table. Both codes are whole numbers here: sum_by_unit
                # refused otherwise.
                parents = _parents(admin1[0][in_cells], country[0][in_cells])

    country_table = pd.concat(country_parts).reset_index()
    admin1_table = pd.concat(admin1_parts).reset_index()
    admin1_table = admin1_table.merge(
        parents, on=ADMIN1_FEATURE, how="left", validate="many_to_one",
    )
    keys = ["month_id", ADMIN1_FEATURE, COUNTRY_FEATURE]
    admin1_table = admin1_table[keys + features]
    return UnitTables(
        country_table, admin1_table, pd.concat(vdem_parts).reset_index(),
        pd.concat(world_parts),
    )


class EventTables(NamedTuple):
    """The event sources' own sums, as the reference tables use them."""

    #: One row per (month_id, gaul0_code, gaul1_code) with an event, and one
    #: column per event feature of either source. Rows for no unit left out.
    rows: pd.DataFrame
    #: The event features, in the order given.
    features: list[str]
    #: Per month_id and feature, everything the tables hold, the rows for no
    #: unit included: what must equal the store's own totals.
    totals: pd.DataFrame
    #: Per feature, the total in rows for no unit.
    without_unit: dict[str, float]
    #: Per source, the table's own stamps and digest, for the index.
    made_from: dict[str, dict[str, str]]


def event_features(attrs: dict) -> tuple[list[str], list[str]]:
    """The store's extensive features that count events: UCDP's and ACLED's.

    An extensive feature is either listed under a cell source in the store's
    ``source_features`` (population, built-up area) or it counts events. The
    ACLED ones are those the store lists as such; the rest are UCDP's, the
    store's base source.
    """
    names = list(attrs.get("feature_order") or [])
    types = dict(zip(names, attrs.get("feature_agg_types") or [], strict=False))
    listed = attrs.get("source_features") or {}
    of_cells = {f for k, v in listed.items() if k != ACLED_SOURCE for f in v}
    acled = set(listed.get(ACLED_SOURCE) or [])
    events = [f for f in names if types.get(f) == "extensive" and f not in of_cells]
    return (
        [f for f in events if f not in acled], [f for f in events if f in acled],
    )


#: The store's statements of the months each source is valid for, published
#: in index.json under the names the store uses (#729).
VALID_MONTH_FIELDS = (
    "last_valid_month_id", "last_valid_month_ids", "first_valid_month_ids",
    # The day behind ACLED's last valid month (ADR-052, amendment of
    # 2026-12-15, #823): a reader working in another period than months
    # reads its own last complete period off this date.
    "acled_delivered_through",
)
UCDP_SOURCE = "ucdp"

#: What a source's last valid month is. The field has one name for every
#: source and one meaning for each: UCDP's is a complete month declared from
#: its update names (ADR-052, amendment of 2026-12-13); ACLED's is derived
#: from its delivered-through date (amendment of 2026-12-15). A reader that
#: cuts a column at its source's month must know which kind of month it is
#: cutting at, so each source's entry carries its sentence.
LAST_VALID_MONTH_IS = {
    UCDP_SOURCE: (
        "the last complete month, declared from UCDP's own update names. "
        "The table's UCDP columns are zero after it."
    ),
    "acled": (
        "the last month that ended on or before acled_delivered_through, "
        "which is the newest ACLED event date held without a gap before "
        "it, minus 7 days. ACLED "
        "never declares a month complete: this month has had its weekly "
        "deliveries, and ACLED still revises it. The table's ACLED columns "
        "are zero after it."
    ),
    "vdem": (
        "the last month V-Dem observed. After it the table holds each "
        "country's last values for as long as country_values.vdem.held "
        "says, with their age in vdem_age_months."
    ),
    "shdi": (
        "the last month of the last year GDL published. The table's SHDI "
        "columns are empty after it."
    ),
    "ghspop": (
        "the last month of the grid. Values after the provider's last "
        "observed epoch are interpolated toward its projected epochs, "
        "not observed."
    ),
    "ghsbuilts": (
        "the last month of the grid. Values after the provider's last "
        "observed epoch are interpolated toward its projected epochs, "
        "not observed."
    ),
}
#: Published for a source this exporter has no sentence for, so that a bound
#: is never read as a complete month by default.
LAST_VALID_MONTH_NOT_DESCRIBED = (
    "not described by this exporter: do not read it as a complete month."
)


def valid_months(attrs: dict) -> dict:
    """The store's valid-month fields, copied as they are.

    ``last_valid_month_id`` is the base source's (UCDP's) last complete
    month; the two dicts hold one entry per other source. A field the store
    does not publish is left out, not invented; a month of 0 and an empty
    dict are what the store says and are kept.
    """
    return {k: attrs[k] for k in VALID_MONTH_FIELDS if attrs.get(k) is not None}


def table_sources(columns: list[str], attrs: dict) -> dict[str, dict]:
    """For each source with a column in a table: its columns and its months.

    A reader that cuts a table at a source's last valid month needs to know
    which columns are that source's without reading it out of a key such as
    ``last_valid_acled_month_id``. The columns come from the store:
    ``source_features`` lists every source but the base one, and the base
    source's are the event features that are not ACLED's (``event_features``).
    The months are the store's; a month the store does not state is left out.
    A last valid month comes with what it is for that source
    (``LAST_VALID_MONTH_IS``): the kind of month differs by source.
    """
    ucdp, _acled = event_features(attrs)
    features = {UCDP_SOURCE: ucdp}
    for key, listed in (attrs.get("source_features") or {}).items():
        features[key.removesuffix("_features")] = list(listed)
    firsts = attrs.get("first_valid_month_ids") or {}
    lasts = attrs.get("last_valid_month_ids") or {}
    sources: dict[str, dict] = {}
    for source, of_source in features.items():
        mine = [c for c in columns if c in set(of_source)]
        if not mine:
            continue
        entry: dict = {"columns": mine}
        first = firsts.get(f"first_valid_{source}_month_id")
        last = (
            attrs.get("last_valid_month_id") if source == UCDP_SOURCE
            else lasts.get(f"last_valid_{source}_month_id")
        )
        if first is not None:
            entry["first_valid_month_id"] = first
        if last is not None:
            entry["last_valid_month_id"] = last
            entry["last_valid_month_is"] = LAST_VALID_MONTH_IS.get(
                source, LAST_VALID_MONTH_NOT_DESCRIBED,
            )
        sources[source] = entry
    return sources


def read_event_table(
    path: Path, source: str, features: list[str], months: set[int],
    last_month: int | None,
) -> tuple[pd.DataFrame, dict[str, str]]:
    """One source's unit table, on the store's months and under its bound.

    ``last_month`` is the source's last complete month as the store publishes
    it: the grid holds zeros after it, so the table's later values are set
    to zero too.

    Raises:
        ValueError: The file is missing or not a unit table of the compiler;
            it does not hold exactly ``features``; it repeats a key; or it
            has a month the store's time axis does not.
    """
    import pyarrow.parquet as pq

    from datafactory_provenance import compute_file_digest

    if not path.is_file():
        raise ValueError(
            f"the {source} event table {path} is missing. The country and "
            "admin-1 tables count events from it (ADR-058); compile "
            f"{source} with its unit table (compile_grid.py --unit-table, "
            "run_acled_pipeline.py). A compile without it removes the file."
        )
    table = pq.read_table(path)
    stamps = {
        k.decode(): v.decode() for k, v in (table.schema.metadata or {}).items()
        if k in (b"grid_digest", b"source_digest")
    }
    if tuple(table.column_names[:3]) != EVENT_TABLE_KEYS or "grid_digest" not in stamps:
        raise ValueError(
            f"{path} is not a unit table of the compiler: its first columns "
            f"are {table.column_names[:3]}, not {list(EVENT_TABLE_KEYS)}, or "
            "it carries no grid_digest"
        )
    found = table.column_names[3:]
    if sorted(found) != sorted(features):
        raise ValueError(
            f"the {source} event table {path} holds {sorted(found)} where the "
            f"store's {source} event features are {sorted(features)}; the "
            "table and the store come from different compiles"
        )
    frame = table.to_pandas().rename(columns={
        EVENT_TABLE_KEYS[0]: COUNTRY_FEATURE, EVENT_TABLE_KEYS[1]: ADMIN1_FEATURE,
    })
    keys = ["month_id", COUNTRY_FEATURE, ADMIN1_FEATURE]
    if frame.duplicated(keys).any():
        raise ValueError(f"{path} repeats a (month, country, admin-1) row")
    off_axis = sorted(set(frame["month_id"].tolist()) - months)
    if off_axis:
        raise ValueError(
            f"the {source} event table {path} has {len(off_axis)} month(s) "
            f"the store's time axis lacks (first: {off_axis[:3]}); the table "
            "and the store come from different compiles"
        )
    if last_month is not None:
        frame.loc[frame["month_id"] > last_month, features] = 0.0
    stamps["unit_table_digest"] = compute_file_digest(path)
    return frame[keys + features], stamps


def read_event_tables(
    attrs: dict, months: list[int], ucdp: Path, acled: Path,
) -> EventTables:
    """Both sources' unit tables as one frame, with what they add up to.

    Raises:
        ValueError: Every refusal of ``read_event_table``.
    """
    ucdp_features, acled_features = event_features(attrs)
    keys = ["month_id", COUNTRY_FEATURE, ADMIN1_FEATURE]
    frames, made_from = [], {}
    for source, path, features, last_month in (
        ("ucdp", ucdp, ucdp_features, attrs.get("last_valid_month_id")),
        (
            "acled", acled, acled_features,
            (attrs.get("last_valid_month_ids") or {}).get(
                "last_valid_acled_month_id"),
        ),
    ):
        if not features:
            continue
        frame, made_from[source] = read_event_table(
            path, source, features, set(months), last_month,
        )
        frames.append(frame.set_index(keys))
    features = ucdp_features + acled_features
    if not frames:
        empty = pd.DataFrame(columns=keys).astype(int)
        return EventTables(
            empty, [], pd.DataFrame(index=pd.Index(months, name="month_id")),
            {}, {},
        )
    both = pd.concat(frames, axis=1).fillna(0.0).reset_index()[keys + features]
    # A row of zeros says nothing: a unit and month whose rows failed every
    # feature's filter, or whose values lie after the source's bound. Kept,
    # it would give a unit with no counted event a row and a name.
    both = both[(both[features] != 0).any(axis=1)].reset_index(drop=True)
    totals = both.groupby("month_id")[features].sum().reindex(
        pd.Index(months, name="month_id"), fill_value=0.0,
    )
    no_unit = both[COUNTRY_FEATURE] == NO_UNIT_CODE
    return EventTables(
        both[~no_unit].reset_index(drop=True), features, totals,
        {f: float(both.loc[no_unit, f].sum()) for f in features}, made_from,
    )


def check_event_totals(events: EventTables, world: pd.DataFrame) -> None:
    """Refuse event tables that do not add up to the store.

    For every month and event feature, everything the tables hold, the rows
    for no unit included, must equal the store's own total over the whole
    grid. A table from another compile, a month shifted, or a bound applied
    to one and not the other does not.

    Raises:
        ValueError: Any month and feature differs beyond float32 rounding.
    """
    import numpy as np

    if not events.features:
        return
    got = events.totals[events.features].to_numpy(np.float64)
    want = world.loc[events.totals.index, events.features].to_numpy(np.float64)
    off = ~np.isclose(got, want, rtol=NESTING_RTOL, atol=1e-9)
    if off.any():
        row, col = np.argwhere(off)[0]
        raise ValueError(
            f"{int(off.sum())} monthly total(s) of the event tables differ "
            f"from the store's (first: month {events.totals.index[row]}, "
            f"{events.features[col]}: tables {got[row, col]}, store "
            f"{want[row, col]}); the tables and the store come from "
            "different compiles, or a source's bound was applied to one only"
        )


def with_event_columns(
    country: pd.DataFrame, admin1: pd.DataFrame, events: EventTables,
    gaul_units: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The two tables with their event columns counted from events.

    The label sums of the event features are replaced by the event tables'
    values: each event counts for the country and admin-1 unit its own
    coordinates lie in (ADR-058). Every country and admin-1 unit in GAUL's
    own list (``gaul_units``) has a row for every month, as do the units of
    the cells and the events (ADR-058, amendment of 2026-12-21). A unit
    without a cell has empty columns where the others are summed over
    cells, because nothing was summed for it. A unit without an event has
    zeros in the event columns: no event lies in it.

    Raises:
        ValueError: An admin-1 unit lies in one country by its cells, its
            events or GAUL's list, and in another by another of them.
    """
    if not events.features:
        return country, admin1
    months = sorted(country["month_id"].unique().tolist())
    rows = events.rows
    # In the cell table's types: it always has rows, an event table may not.
    listed = gaul_units[[ADMIN1_FEATURE, COUNTRY_FEATURE]].astype(
        admin1[[ADMIN1_FEATURE, COUNTRY_FEATURE]].dtypes.to_dict(),
    )
    parents = pd.concat([
        admin1[[ADMIN1_FEATURE, COUNTRY_FEATURE]],
        rows[[ADMIN1_FEATURE, COUNTRY_FEATURE]],
        listed,
    ]).drop_duplicates()
    split = sorted(
        parents.loc[parents[ADMIN1_FEATURE].duplicated(keep=False), ADMIN1_FEATURE]
        .unique().tolist(),
    )
    if split:
        raise ValueError(
            f"{len(split)} admin-1 unit(s) lie in one country by their cells, "
            f"one source's events or GAUL's own list, and in another by "
            f"another of them (first: {split[:5]}); their rows would belong "
            "to no single country"
        )
    out = []
    for table, key, code in (
        (country, COUNTRY_KEY, COUNTRY_FEATURE),
        (admin1, ADMIN1_FEATURE, ADMIN1_FEATURE),
    ):
        counted = rows.groupby(["month_id", code])[events.features].sum()
        counted.index.names = ["month_id", key]
        units = sorted(
            set(table[key].tolist()) | set(rows[code].tolist())
            | set(listed[code].tolist()),
        )
        index = pd.MultiIndex.from_product([months, units], names=["month_id", key])
        new = table.set_index(["month_id", key]).reindex(index)
        # In the type the columns had as sums over cells (the store's
        # float32), so the served files keep their schema. Counts and deaths
        # per unit and month are whole numbers far below 2**24.
        new[events.features] = counted.reindex(index, fill_value=0.0).astype(
            table[events.features].dtypes.to_dict(),
        )
        new = new.reset_index()
        if key == ADMIN1_FEATURE:
            new = new.drop(columns=[COUNTRY_FEATURE]).merge(
                parents, on=ADMIN1_FEATURE, how="left", validate="many_to_one",
            )
        out.append(new[list(table.columns)])
    return out[0], out[1]


def describe_changes(
    label: pd.DataFrame, counted: pd.DataFrame, events: EventTables,
    name_of: dict[int, str],
) -> list[str]:
    """Label sums against event counts per country, for the run log.

    For each event feature over all months: the two world totals, what the
    tables hold for no unit, and the countries that change most.
    """
    if not events.features:
        return []
    old = label.groupby(COUNTRY_KEY)[events.features].sum()
    new = counted.groupby(COUNTRY_KEY)[events.features].sum()
    old = old.reindex(new.index, fill_value=0.0)
    lines = ["  Event columns: label sums over cells -> the events' own units"]
    for feature in events.features:
        change = (new[feature] - old[feature])
        lines.append(
            f"    {feature}: {old[feature].sum():,.0f} -> {new[feature].sum():,.0f}"
            f" (for no unit: {events.without_unit[feature]:,.0f}); "
            f"{int((change != 0).sum())} of {len(change)} countries change"
        )
        largest = change.abs().sort_values(ascending=False).head(CHANGES_LISTED)
        for code in largest[largest > 0].index:
            lines.append(
                f"      {name_of.get(int(code), str(code))}: "
                f"{old.loc[code, feature]:,.0f} -> {new.loc[code, feature]:,.0f}"
            )
    return lines


def country_constant_values(
    values: np.ndarray, country: np.ndarray, month_ids: np.ndarray,
    features: list[str],
) -> pd.DataFrame:
    """The one value per (month_id, country_id) that a country's cells share.

    ``values`` is ``[T, N, F]`` over the declared cells, ``country`` their
    ``[T, N]`` gaul0_code. A country-month is either missing in every cell
    or has one value in every cell.

    Raises:
        ValueError: A country's cells hold different values, or some hold a
            value and others none, in any month and feature: a stale or
            mismatched viewpoint, which a country value would hide (#727).
    """
    import numpy as np

    n_t, n_cells, n_f = values.shape
    frame = pd.DataFrame(values.reshape(n_t * n_cells, n_f), columns=features)
    frame["month_id"] = np.repeat(np.asarray(month_ids, dtype=np.int64), n_cells)
    frame[COUNTRY_KEY] = country.reshape(-1).astype(np.int64)
    grouped = frame.groupby(["month_id", COUNTRY_KEY], sort=True)
    low = grouped[features].min()
    if not features:
        return low
    high = grouped[features].max()
    n_values = grouped[features].count()
    n_cells_of = grouped.size()
    different = (low != high) & low.notna()
    partial = (n_values > 0) & n_values.lt(n_cells_of, axis=0)
    bad = different | partial
    if bad.to_numpy().any():
        rows, cols = np.nonzero(bad.to_numpy())
        month, code = bad.index[rows[0]]
        raise ValueError(
            f"{len(rows)} (month, country, feature) value(s) differ between "
            f"a country's cells (first: month {month}, country {code}, "
            f"{features[cols[0]]}: {low.iat[rows[0], cols[0]]} to "
            f"{high.iat[rows[0], cols[0]]}, {n_values.iat[rows[0], cols[0]]} "
            f"of {n_cells_of.iat[rows[0]]} cells with a value); the grid "
            "broadcasts these per country, so the viewpoint is stale or "
            "mismatched"
        )
    return low


def shdi_national_values(
    path: Path, countries: pd.DataFrame, features: list[str],
    month_ids: list[int], attrs: dict,
) -> pd.DataFrame:
    """GDL's national SHDI per (month_id, country_id), from the harvest.

    A national row's GDL code starts with the country's ISO3 ("OMNt"); it
    is joined to every gaul0_code GAUL gives that ISO3, and its yearly
    value repeated over the year's months, as on the grid. ``features`` are
    the store's SHDI names, ``shdi_`` plus GDL's column.

    Raises:
        ValueError: The harvest is missing or unreadable, has no National
            rows (written before #726), lacks a feature's column, gives one
            country and year two values, or ends in another year than the
            store's SHDI (``last_valid_shdi_month_id``): it was harvested
            after, or before, the grid it would sit beside.
    """
    from datafactory_provenance.constants import VIEWS_EPOCH_YEAR

    columns = [f.removeprefix(SHDI_PREFIX) for f in features]
    try:
        table = pd.read_parquet(path, columns=["GDLCODE", "Level", "Year", *columns])
    except (OSError, KeyError, ValueError) as exc:
        msg = (
            f"cannot read SHDI's national rows {columns} from {path}: {exc}; "
            "run scripts/harvest_shdi.py"
        )
        raise ValueError(msg) from exc
    national = table[table["Level"] == "National"]
    if national.empty:
        raise ValueError(
            f"{path} has no National rows (harvested before #726); run "
            "scripts/harvest_shdi.py"
        )
    last = (attrs.get("last_valid_month_ids") or {}).get("last_valid_shdi_month_id")
    harvest_last = int(national["Year"].max())
    if last is None or (int(last) - 1) // 12 + VIEWS_EPOCH_YEAR != harvest_last:
        raise ValueError(
            f"the SHDI harvest at {path} ends in {harvest_last}, and the "
            f"store's SHDI at month {last}; the harvest is not the one the "
            "grid was built from"
        )
    national = national.assign(iso3=national["GDLCODE"].str[:3]).merge(
        countries[["gaul0_code", "iso3"]], on="iso3",
    )
    doubled = national.duplicated(["gaul0_code", "Year"])
    if doubled.any():
        first = national.loc[doubled, ["gaul0_code", "Year"]].iloc[0].tolist()
        raise ValueError(
            f"SHDI's national rows give {int(doubled.sum())} country-year(s) "
            f"two values (first: gaul0_code and year {first})"
        )
    months = pd.DataFrame({"month_id": month_ids})
    months["Year"] = (months["month_id"] - 1) // 12 + VIEWS_EPOCH_YEAR
    out = national.merge(months, on="Year")
    out = out.rename(columns={"gaul0_code": COUNTRY_KEY,
                              **dict(zip(columns, features, strict=True))})
    return out[["month_id", COUNTRY_KEY, *features]]


def _parents(admin1: np.ndarray, country: np.ndarray) -> pd.DataFrame:
    """Each admin-1 unit's one country, from paired cell codes.

    Raises:
        ValueError: A unit has cells in more than one country, so its total
            would belong to no single country row.
    """
    import numpy as np

    pairs = np.unique(np.stack([admin1, country], axis=1).astype(np.int64), axis=0)
    parents = pd.DataFrame(pairs, columns=[ADMIN1_FEATURE, COUNTRY_FEATURE])
    split = parents[parents[ADMIN1_FEATURE].duplicated(keep=False)]
    if not split.empty:
        units = sorted(split[ADMIN1_FEATURE].unique().tolist())
        raise ValueError(
            f"{len(units)} admin-1 unit(s) have cells in more than one "
            f"country (first: {units[:5]}); their totals would belong to no "
            "single country row (ADR-039: a cell's admin-1 unit is chosen "
            "within its country)"
        )
    return parents


def check_admin1_nests(
    admin1: pd.DataFrame, country: pd.DataFrame, units: set[int],
) -> None:
    """Refuse an admin-1 table that is incomplete or does not sum to the
    country table.

    ADR-040, Invariant 2: an aggregate at a coarser level equals the sum of
    the finer one. The admin-1 table must have one row per month of the
    country table and per unit in ``units``: the units of the declared cells
    read from the store and, when the tables have event columns, those of
    the events and every unit of GAUL's own list (ADR-058, amendment of
    2026-12-21). Without this row check, a dropped row whose values are
    near zero would pass the sums. Summing its rows per month and
    ``gaul0_code`` must give exactly the country table's rows, and each value to within
    float32 rounding (``NESTING_RTOL``). The values are non-negative counts,
    so a relative tolerance is enough. Every GAUL country has a GAUL
    admin-1 unit, so a country without rows is refused too, by that
    comparison.

    Raises:
        ValueError: A (month, unit) row is missing, repeated or unexpected;
            the two tables have different (month, country) rows or features;
            or any value differs beyond rounding.
    """
    import numpy as np

    keys = ["month_id", COUNTRY_KEY]
    features = [c for c in country.columns if c not in keys]
    admin1_features = [
        c for c in admin1.columns
        if c not in ("month_id", ADMIN1_FEATURE, COUNTRY_FEATURE)
    ]
    if admin1_features != features:
        raise ValueError(
            f"the admin-1 table has features {admin1_features} and the "
            f"country table {features}"
        )
    expected_rows = pd.MultiIndex.from_product(
        [sorted(country["month_id"].unique().tolist()), sorted(units)],
        names=["month_id", ADMIN1_FEATURE],
    )
    rows = pd.MultiIndex.from_frame(admin1[["month_id", ADMIN1_FEATURE]]).sort_values()
    if len(rows) != len(expected_rows) or not rows.equals(expected_rows):
        differ = rows.symmetric_difference(expected_rows)
        raise ValueError(
            f"the admin-1 table has {len(rows)} rows where every month times "
            f"every admin-1 unit it must have gives {len(expected_rows)} (first "
            f"missing or unexpected: {list(differ[:3])}); a dropped unit would "
            "be lost from its country's breakdown"
        )
    # A unit with no cell has empty cell-derived columns. It adds
    # nothing to its country's sum; a country whose units are all empty is
    # empty itself.
    summed = admin1.groupby(["month_id", COUNTRY_FEATURE], sort=True)[features].sum(
        min_count=1,
    )
    summed.index.names = keys
    expected = country.set_index(keys).sort_index()[features]
    if not summed.index.equals(expected.index):
        differ = summed.index.symmetric_difference(expected.index)
        raise ValueError(
            f"{len(differ)} (month_id, country) row(s) are in only one of the "
            f"admin-1 and country tables (first: {list(differ[:3])}); admin-1 "
            "totals must sum to country totals (ADR-040, Invariant 2)"
        )
    got = summed.to_numpy(np.float64)
    want = expected.to_numpy(np.float64)
    off = ~np.isclose(got, want, rtol=NESTING_RTOL, atol=0.0, equal_nan=True)
    if off.any():
        row, col = np.argwhere(off)[0]
        month, code = expected.index[row]
        raise ValueError(
            f"{int(off.sum())} admin-1 total(s) summed to a country differ "
            f"from the country table beyond float32 rounding (first: month "
            f"{month}, country {code}, {features[col]}: {got[row, col]} "
            f"against {want[row, col]}); admin-1 totals must sum to country "
            "totals (ADR-040, Invariant 2)"
        )


def check_admin1_codes_are_named(
    admin1: pd.DataFrame, admin1_units: pd.DataFrame,
) -> None:
    """Refuse an admin-1 code in the table that ``gaul1_admin1.csv`` lacks.

    The index tells consumers that file names the table's codes; a code it
    lacks means the store and the GAUL tables come from different GAUL data.

    Raises:
        ValueError: A code in the admin-1 table is not in ``admin1_units``.
    """
    named = set(admin1_units[ADMIN1_FEATURE].astype(int))
    unnamed = sorted(set(admin1[ADMIN1_FEATURE].astype(int)) - named)
    if unnamed:
        raise ValueError(
            f"the admin-1 table has gaul1_code(s) {unnamed[:5]} that "
            "gaul1_admin1.csv does not name; the store and the GAUL tables "
            "come from different GAUL data"
        )


def write_parquet(table: pd.DataFrame, path: Path, from_store: dict) -> None:
    """Write ``table`` as zstd Parquet, stamped with the store's identity.

    The file metadata carries ``from_store`` (contract_version, build_commit
    and, when the store publishes one, source_digest), as index.json does,
    so a copy left behind by an older exporter can be told from a current
    one and the file alone can be matched to its store.
    """
    import pyarrow as pa
    import pyarrow.parquet as pq

    arrow = pa.Table.from_pandas(table, preserve_index=False)
    stamp = {k.encode(): str(v).encode() for k, v in from_store.items()}
    arrow = arrow.replace_schema_metadata({**(arrow.schema.metadata or {}), **stamp})
    pq.write_table(arrow, path, compression="zstd")


GAUL_UNIT_FIELDS = ("gaul1_code", "gaul1_name", "gaul0_code", "gaul0_name", "iso3_code")


def read_gaul_admin1_units(gaul_dir: Path) -> pd.DataFrame:
    """GAUL's own list of admin-1 units: code, name, country and its ISO3.

    The L1 attribute table. The per-cell tables name only the units that win
    a cell; this one names every unit, so it says which win none, and it
    names a unit that has events and no cell.

    Raises:
        ValueError: The attribute table is missing, found more than once,
            unreadable, lacks one of ``GAUL_UNIT_FIELDS``, or lists a unit
            twice.
    """
    import struct

    import shapefile

    found = sorted((gaul_dir / GAUL_SHAPEFILES).glob(f"**/{GAUL_L1_ATTRIBUTES}"))
    if len(found) != 1:
        raise ValueError(
            f"expected one {GAUL_L1_ATTRIBUTES} under "
            f"{gaul_dir / GAUL_SHAPEFILES}, found {len(found)}: GAUL's list of "
            "admin-1 units; run scripts/harvest_gaul.py --force (without "
            "--force it downloads nothing while its per-cell tables are cached)"
        )
    path = found[0]
    try:
        with path.open("rb") as dbf, shapefile.Reader(dbf=dbf) as reader:
            units = pd.DataFrame(
                [
                    # By name: the records keep the file's field order.
                    (int(r["gaul1_code"]), str(r["gaul1_name"]),
                     int(r["gaul0_code"]), str(r["gaul0_name"]),
                     str(r["iso3_code"]))
                    for r in reader.records(fields=list(GAUL_UNIT_FIELDS))
                ],
                columns=[*GAUL_UNIT_FIELDS[:4], "iso3"],
            )
    # A truncated or damaged table raises struct.error from pyshp's header
    # parsing, not a ShapefileException; an empty or non-numeric code gives
    # None (TypeError) and "inf" an OverflowError.
    except (
        OSError, shapefile.ShapefileException, ValueError, struct.error,
        TypeError, OverflowError,
    ) as exc:
        msg = (
            f"cannot read GAUL's admin-1 units from {path}: {exc}; run "
            "scripts/harvest_gaul.py --force"
        )
        raise ValueError(msg) from exc
    if units.empty:
        raise ValueError(f"{path} lists no admin-1 unit")
    if units[ADMIN1_FEATURE].duplicated().any():
        raise ValueError(f"{path} lists an admin-1 unit twice")
    return units


def name_event_units(
    countries: pd.DataFrame, admin1_units: pd.DataFrame, events: EventTables,
    gaul_units: pd.DataFrame, with_cells: set[int],
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """The two name tables with every unit that has no cell.

    The units with events and no cell, and with the event columns every
    other unit of GAUL's own list, have rows in the served tables
    (``with_event_columns``), so a consumer must find their codes. Their
    names come from GAUL's own unit list. Also checks every event
    unit against that list: the unit must lie in the country the events say.
    ``with_cells`` are the admin-1 units of the tables' cells; naming those
    is the per-cell tables' job (``check_admin1_codes_are_named``).

    Returns:
        The country table, the admin-1 table, and the units with events and
        no cell, for the index.

    Raises:
        ValueError: An event's admin-1 unit lies in another country in
            GAUL's list, or is in neither GAUL's list nor the name table.
    """
    pairs = events.rows[[ADMIN1_FEATURE, COUNTRY_FEATURE]].drop_duplicates()
    listed = gaul_units.set_index(ADMIN1_FEATURE)
    known = pairs.merge(
        gaul_units[[ADMIN1_FEATURE, COUNTRY_FEATURE]], on=ADMIN1_FEATURE,
        how="left", suffixes=("", "_gaul"),
    )
    wrong = known[
        known[f"{COUNTRY_FEATURE}_gaul"].notna()
        & (known[f"{COUNTRY_FEATURE}_gaul"] != known[COUNTRY_FEATURE])
    ]
    if not wrong.empty:
        first = wrong.iloc[0]
        raise ValueError(
            f"{len(wrong)} admin-1 unit(s) with events lie in another country "
            f"than GAUL's own list says (first: unit {int(first[ADMIN1_FEATURE])} "
            f"under {int(first[COUNTRY_FEATURE])}, GAUL has "
            f"{int(first[f'{COUNTRY_FEATURE}_gaul'])}); the event units and "
            "the GAUL tables come from different GAUL data"
        )
    named = set(admin1_units[ADMIN1_FEATURE].astype(int))
    event_units = sorted(set(pairs[ADMIN1_FEATURE].tolist()) - named - with_cells)
    unnamed = [u for u in event_units if u not in listed.index]
    if unnamed:
        raise ValueError(
            f"{len(unnamed)} admin-1 unit(s) with events are named neither "
            f"by a cell nor in GAUL's own list (first: {unnamed[:5]})"
        )
    have = set(countries[COUNTRY_FEATURE].astype(int))
    event_countries = sorted(set(pairs[COUNTRY_FEATURE].tolist()) - have)
    of_country = listed.drop_duplicates(COUNTRY_FEATURE).set_index(COUNTRY_FEATURE)
    unnamed = [c for c in event_countries if c not in of_country.index]
    if unnamed:
        raise ValueError(
            f"{len(unnamed)} countr(ies) with events are named neither by a "
            f"cell nor in GAUL's own list (first: {unnamed[:5]})"
        )
    # Every unit of GAUL's list has rows when the tables have event columns,
    # so every one is named, not only those with events.
    if events.features:
        new_units = sorted(set(listed.index) - named - with_cells)
        new_countries = sorted(set(of_country.index) - have)
    else:
        new_units, new_countries = event_units, event_countries
    more_units = pd.DataFrame({
        ADMIN1_FEATURE: new_units,
        "gaul1_name": [listed.loc[u, "gaul1_name"] for u in new_units],
    })
    more_countries = pd.DataFrame({
        COUNTRY_FEATURE: new_countries,
        "gaul0_name": [of_country.loc[c, "gaul0_name"] for c in new_countries],
        "iso3": [of_country.loc[c, "iso3"] for c in new_countries],
    })
    added = {
        "countries": {
            int(c): str(of_country.loc[c, "gaul0_name"]) for c in event_countries
        },
        "admin1_units": len(event_units),
    }
    def with_rows(table: pd.DataFrame, more: pd.DataFrame, code: str) -> pd.DataFrame:
        # An empty frame has no types: joining it on would turn the whole
        # numbers of the code column into decimals in the served file.
        if more.empty:
            return table
        out = pd.concat([table, more]).sort_values(code).reset_index(drop=True)
        return out.astype({code: table[code].dtype})

    return (
        with_rows(countries, more_countries, COUNTRY_FEATURE),
        with_rows(admin1_units, more_units, ADMIN1_FEATURE),
        added,
    )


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
    columns: dict[str, list[str]],
    definitions: Definitions,
    no_country: int,
    admin1_without_cells: int,
    country_values: dict,
    agg_types: dict[str, str],
    events: dict,
    countries_without_cells: list[str],
    months: dict,
    sources: dict[str, dict],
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
    admin1_region = definitions.tables["admin1_month"]
    table_cells = written[f"region_{table_region}.csv"]
    n_units_served = len([c for c in n_cells_of_country if c != NO_UNIT_CODE])
    return {
        # The store this set was generated with (#678). A consumer checks
        # these against the store's own attributes before using both.
        **from_store,
        # The months each source is valid for, as the store states them
        # (#729). Published here so that a table and its bound travel in one
        # file: a reader of the tables alone must not serve the zeros after
        # a source's last valid month as observations.
        **months,
        **({"valid_months_meaning": (
            "Copied from the store this set was made with. "
            "last_valid_month_id is UCDP's; last_valid_month_ids and "
            "first_valid_month_ids hold one entry per other source; "
            "acled_delivered_through is the day ACLED's month is derived "
            "from. A last valid month is not the same kind of month for "
            "every source. Each table's entry "
            "under files lists, per source, its columns, these months and "
            "what the last one is (sources, last_valid_month_is). In "
            f"{COUNTRY_MONTH_FILE} and {ADMIN1_MONTH_FILE} a UCDP or ACLED "
            "column holds zeros after its source's last valid month and "
            "before its first: those zeros were not observed."
        )} if months else {}),
        "description": (
            "Reference tables for interpreting the VIEWS data factory grid. "
            f"Every file here is CSV with a header row, except "
            f"{ADMIN1_MONTH_FILE}, which is Parquet. Nothing from this "
            "repository needs to be installed to read them."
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
                "Each table names the region whose cells its cell columns add "
                "up (its event columns do not add up cells; see "
                "event_columns). Declared "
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
                f"region_{table_region}.csv if your totals must match the "
                "cell columns of country_month.csv (population, built-up "
                "area), which add up its cells. No set of cells gives the "
                "table's event columns (see event_columns). land_gaul if "
                "every cell must carry a country and only PRIO-GRID land "
                "should count. land if you want all PRIO-GRID land and can "
                f"tolerate {no_country} cells with no country."
            ),
            "one_country": (
                f"the cells of one country: filter region_{table_region}.csv "
                "on gaul0_code, with the code from gaul0_countries.csv; "
                "these are the cells the cell columns of its country-month "
                "rows add up. Filter "
                "region_land_gaul.csv instead for its PRIO-GRID land cells "
                "only. The code in either file is the grid's own gaul0_code "
                "for the cell."
            ),
            "one_macro_region": (
                f"filter region_{table_region}.csv on the gaul0_codes that "
                "macro_regions.csv lists for that region; its total is then "
                "the sum of those countries' country_month.csv rows, in the "
                "columns agg_types marks extensive. V-Dem and SHDI are not "
                "sums and cannot be added up. A country it lists with a code "
                "and no cell in the region file has no cell: its rows count. "
                "A country it lists with an empty code is not in GAUL's own "
                "list, and has no rows."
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
                    "A country that covers the largest share of no "
                    "0.5-degree cell gets no cells, and no code on the grid. "
                    "Filtering the grid for it returns nothing, with no "
                    "error, and on the grid its events lie in cells labelled "
                    f"with a neighbour. In {COUNTRY_MONTH_FILE} its events "
                    "are in its own row (see event_columns)."
                ),
                # From GAUL's own list of units against the grid's codes,
                # not typed: which countries have no cell follows from the
                # labels, and the labels can change.
                "known_cases": countries_without_cells,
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
        # What the country table's V-Dem and SHDI columns cannot hold (#727).
        "country_values": country_values,
        # How the two tables' event columns are made (ADR-058).
        "event_columns": {
            "columns": events["features"],
            "meaning": (
                f"In {COUNTRY_MONTH_FILE} and {ADMIN1_MONTH_FILE} these "
                "columns are not sums over cells. Each event counts for the "
                "GAUL 2024 country and admin-1 unit its own coordinates lie "
                "in, whatever the label of its grid cell: a cell on a border "
                "lies in two countries and carries one label. Adding up the "
                "grid's cells by gaul0_code therefore gives other numbers "
                "than these columns, and these are the ones to use for a "
                "country or an admin-1 unit. An event that UCDP locates only "
                "to a province or a country is spread over cells; each share "
                "counts for the event's own country. A _count column is not "
                "a count of distinct events: as on the grid, an event counts "
                "once for each cell and month it reaches, so a spread event "
                "counts many times in its country."
            ),
            "units_without_cells": {
                **events["units_without_cells"],
                "meaning": (
                    "countries (code and name) and the number of admin-1 "
                    "units that have events and win no cell. Like every unit "
                    "of GAUL's own list, they have a row for every month in "
                    "the tables and an entry in the name tables. Their "
                    "columns summed over cells are empty, and "
                    "so is V-Dem, which is read from a country's cells; SHDI "
                    "is GDL's national value and is filled where GDL has one."
                ),
            },
            "events_without_unit": {
                "totals": events["without_unit"],
                "meaning": (
                    "per column, what lies in no GAUL unit within 0.25 "
                    "degrees (at sea, or on land GAUL does not cover). It is "
                    "on the grid and in no row of the two tables."
                ),
            },
            "made_from": events["made_from"],
            "checked_against_event_files": events["checked_against_event_files"],
            "checks": (
                "Before publishing, the export requires that for every month "
                "and column the two tables' source totals equal the grid's, "
                "and, for the sources named in checked_against_event_files, "
                "that every value of both tables equals a plain sum over the "
                "event file by the country, or the admin-1 unit, each row "
                "carries."
            ),
        },
        "files": {
            "gaul0_countries.csv": {
                "columns": ["gaul0_code", "gaul0_name", "iso3"],
                "rows": written["gaul0_countries.csv"],
                "describes": (
                    "the gaul0_code feature in the grid, and country_id in "
                    f"{COUNTRY_MONTH_FILE}. Of its {n_units} units, "
                    f"{n_units_served} have cells in "
                    f"region_{table_region}.csv; filtering that region for "
                    "any of the others returns nothing, with no error. Every "
                    "country of GAUL's own list is listed, with or without "
                    "cells and events (see event_columns)."
                ),
            },
            "gaul1_admin1.csv": {
                "columns": ["gaul1_code", "gaul1_name"],
                "rows": written["gaul1_admin1.csv"],
                "describes": (
                    f"the gaul1_code feature in the grid and in "
                    f"{ADMIN1_MONTH_FILE}: every unit of GAUL's own list, "
                    "with or without cells and events"
                ),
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
                    "and GAUL's own list does not have it, so no row in "
                    f"{COUNTRY_MONTH_FILE}."
                ),
            },
            COUNTRY_MONTH_FILE: {
                "columns": columns[COUNTRY_MONTH_FILE],
                "sources": sources[COUNTRY_MONTH_FILE],
                "country_id_is": (
                    "GAUL 2024's country code, the same number as gaul0_code "
                    f"on the grid and in {ADMIN1_MONTH_FILE}. It is not the "
                    "VIEWS country_id of other VIEWS data, although the "
                    "column has that name: a join of the two on country_id "
                    "matches rows of different countries and raises no error."
                ),
                "agg_types": agg_types,
                "rows": written[COUNTRY_MONTH_FILE],
                "region": table_region,
                "describes": (
                    "each extensive feature per country and month. The event "
                    "columns are counted from the events (see event_columns). "
                    "The others are summed over "
                    f"the {table_cells:,} cells of region_{table_region}.csv "
                    f"({describe_region(definitions, table_region)}; ADR-057), "
                    "and are empty for a country with no cell. "
                    "Beside them are each country's V-Dem and SHDI values, "
                    "which are not sums (see country_values). agg_types gives "
                    "each column's declared aggregation type. month_id is on "
                    "the grid's month_id scale; country_id is GAUL's country "
                    "code, the grid's gaul0_code where the country has cells. "
                    + "Other intensive features cannot be summed and static "
                    "ones do not vary by month, so neither is in this table; "
                    "read them from the grid. Counts of events and "
                    "deaths (ged_*, acled_*) hold zeros that were not observed "
                    "after a source's last_valid_month_ids and before its "
                    "first_valid_month_ids. Population and built-up area are "
                    "stocks: they add up over cells, never over months, and "
                    "their recent months are interpolated toward the "
                    "provider's projected 2025 and 2030 epochs (ADR-052 §6)."
                ),
            },
            ADMIN1_MONTH_FILE: {
                "columns": columns[ADMIN1_MONTH_FILE],
                "sources": sources[ADMIN1_MONTH_FILE],
                "rows": written[ADMIN1_MONTH_FILE],
                "format": (
                    "Parquet, zstd-compressed. It needs a Parquet reader: "
                    "pandas with pyarrow installed, R's arrow package, or "
                    "DuckDB. Its file metadata carries the contract_version, "
                    "build_commit and source_digest of the store it was "
                    "built from; check them against this index."
                ),
                "region": admin1_region,
                "describes": (
                    "each extensive feature per GAUL admin-1 unit and month, "
                    f"made as in {COUNTRY_MONTH_FILE}: the event columns "
                    "from the events, the others summed over the same cells. "
                    "gaul1_code is the grid's gaul1_code, named in "
                    "gaul1_admin1.csv; gaul0_code is the unit's country. "
                    "Adding up the rows of one month_id and gaul0_code gives "
                    f"that country's sums in {COUNTRY_MONTH_FILE}, to within "
                    f"float32 rounding (relative tolerance {NESTING_RTOL:g}); "
                    "the export checks this, and that every unit has a row "
                    "for every month, before publishing (ADR-040, Invariant "
                    "2). The negative gaul1_code values -3727 to -3730 are "
                    "not missing values: they are synthetic codes for parts "
                    "of the Azores that GAUL 2024 leaves out, with polygons "
                    "from Natural Earth, not FAO (ADR-043). FAO's own Azores "
                    "units have positive codes. What "
                    f"{COUNTRY_MONTH_FILE} says about unobserved zeros and "
                    "about stocks holds here too."
                ),
                "units_without_cells": {
                    "count": admin1_without_cells,
                    "meaning": (
                        f"{admin1_without_cells} of GAUL 2024's admin-1 units "
                        "win no cell. A cell goes to the country covering "
                        "most of it, and within that country to the admin-1 "
                        "unit covering most of it; these units cover the "
                        "most of no cell. Each has rows here with only the "
                        "event columns filled (zeros where no event lies in "
                        "it) and an entry in gaul1_admin1.csv: every unit "
                        "of GAUL's own list has rows (see event_columns)."
                    ),
                },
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
                        TABLE_FILES[table]
                        for table, named in definitions.tables.items()
                        if named == region
                    ),
                }
                for region in definitions.regions
            },
        },
    }


def store_month_ids(store: Path) -> list[int]:
    """The store's time axis as VIEWS month ids.

    Raises:
        ValueError: The store has no ``month_id`` coordinate.
    """
    import xarray as xr

    with xr.open_zarr(str(store), consolidated=True) as ds:
        if "month_id" not in ds.variables:
            raise ValueError(f"the store at {store} has no month_id coordinate")
        return [int(m) for m in ds["month_id"].values]


def check_against_event_files(
    served: Path, admin1: Path, ucdp_viewpoint: Path | None,
    acled_viewpoint: Path | None, ucdp_last_month: int | None,
    made_from: dict, columns: list[str],
    acled_last_month: int | None = None,
) -> list[str]:
    """Compare both tables with the event files, before publishing.

    The check is ``verify_country_table.py``, which adds up the event rows
    by the country and by the admin-1 unit each carries and uses none of
    the compile or this export (ADR-058 clause 7). ``made_from`` names the
    sources the tables hold: an event file given for a source the store
    does not have is not read.

    Returns:
        The sources compared. Empty when no event file was given.

    Raises:
        ValueError: Any served value differs from the events' own sum.
    """
    if "ucdp" not in made_from:
        ucdp_viewpoint = None
    if "acled" not in made_from:
        acled_viewpoint = None
    given = [
        name for name, path in (("ucdp", ucdp_viewpoint), ("acled", acled_viewpoint))
        if path is not None
    ]
    if not given:
        print("  The tables were not compared with the event files: none was "
              "given for a source they hold (--ucdp-viewpoint, "
              "--acled-viewpoint)")
        return []
    # Loaded by its own path, beside this script: the export is also run
    # with another working directory and through runpy.
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "verify_country_table",
        Path(__file__).resolve().parent / "verify_country_table.py",
    )
    verify_country_table = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(verify_country_table)  # type: ignore[union-attr]

    problems = verify_country_table.check(
        served, ucdp_viewpoint, acled_viewpoint, ucdp_last_month, columns,
        admin1_path=admin1, acled_last_month=acled_last_month,
    )
    if problems:
        raise ValueError(
            "the tables differ from the event files' own sums: "
            + "; ".join(problems)
        )
    print(f"  Both tables equal the event files' own sums ({', '.join(given)})")
    return given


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
        help="where to write the reference set (default: data/reference)",
    )
    parser.add_argument(
        "--shdi-source",
        type=Path,
        default=None,
        help="the SHDI harvest, for GDL's national values (default: the "
             "harvester's output path)",
    )
    parser.add_argument(
        "--vdem-source",
        type=Path,
        default=None,
        help="the V-Dem harvest, for the units with no cells (default: the "
             "harvester's output path)",
    )
    parser.add_argument(
        "--ucdp-units", type=Path, default=DEFAULT_UCDP_UNITS,
        help="UCDP's compiled unit table; the UCDP columns of the country and "
             f"admin-1 tables are counted from it (default: {DEFAULT_UCDP_UNITS})",
    )
    parser.add_argument(
        "--acled-units", type=Path, default=DEFAULT_ACLED_UNITS,
        help="ACLED's compiled unit table, read when the store declares "
             f"ACLED (default: {DEFAULT_ACLED_UNITS})",
    )
    parser.add_argument(
        "--ucdp-viewpoint", type=Path, default=None,
        help="the UCDP event file the store was compiled from; given, the "
             "country table is compared with it before anything is published",
    )
    parser.add_argument(
        "--acled-viewpoint", type=Path, default=None,
        help="the same for ACLED",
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
        # The units with a cell, as the per-cell tables name them. The
        # count of units without cells is about these; the two served name
        # tables then also get every other unit of GAUL's own list.
        admin1_with_cells = set(
            tables["gaul1_admin1.csv"][ADMIN1_FEATURE].astype(int))
        # Read before the unit sums, which take minutes on the full store,
        # so a missing unit list or event table fails at once.
        gaul_units = read_gaul_admin1_units(args.gaul_dir)
        admin1_without_cells = len(
            set(gaul_units[ADMIN1_FEATURE].tolist()) - admin1_with_cells)
        attrs = store_attrs(args.store)

        written: dict[str, int] = {}

        definitions = read_definitions(args.definitions_dir)
        code_of = codes_from_store(args.store)
        events = read_event_tables(
            attrs, store_month_ids(args.store), args.ucdp_units, args.acled_units,
        )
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
        # ADR-057: each table adds up the cells of its declared region, the
        # same region for both (read_definitions refuses otherwise).
        unit_of = codes_from_store(args.store, ADMIN1_FEATURE)
        admin1_units = {unit_of[g] for g in table_cells} - {NO_UNIT_CODE}
        unit_tables = sum_unit_tables(args.store, table_cells)
        check_admin1_nests(unit_tables.admin1, unit_tables.country, admin1_units)
        # The cells' codes are checked. Now the units with events and no
        # cell get their entries, and the three name tables are written.
        (
            tables["gaul0_countries.csv"], tables["gaul1_admin1.csv"],
            units_without_cells,
        ) = name_event_units(
            countries, tables["gaul1_admin1.csv"], events, gaul_units,
            admin1_units,
        )
        countries = tables["gaul0_countries.csv"]
        for filename, table in tables.items():
            path = staging / filename
            table.to_csv(path, index=False)
            written[filename] = len(table)
            print(f"  {filename:<24} {len(table):>6} rows  "
                  f"{path.stat().st_size:>8} bytes")
        # After the naming: a country with no cell has rows in
        # the country table, so a macro-region that claims it must give its
        # code, or the region's sum of country rows would leave it out.
        written["macro_regions.csv"] = write_macro_regions(
            staging, countries, args.definitions_dir,
        )
        # Units in the country table, not counting the -1 "no unit" row.
        n_units = int((countries["gaul0_code"] != NO_UNIT_CODE).sum())
        # ADR-058: the event columns are counted from the events, not from
        # the cells. The label sums stay in hand for the run log.
        check_event_totals(events, unit_tables.world)
        country_table, admin1_table = with_event_columns(
            unit_tables.country, unit_tables.admin1, events, gaul_units,
        )
        check_admin1_nests(
            admin1_table, country_table,
            admin1_units | set(events.rows[ADMIN1_FEATURE].tolist())
            | (set(gaul_units[ADMIN1_FEATURE].tolist()) if events.features
               else set()),
        )
        for line in describe_changes(
            unit_tables.country, country_table, events,
            dict(zip(countries[COUNTRY_FEATURE].astype(int),
                     countries["gaul0_name"], strict=True)),
        ):
            print(line)
        country_table, vdem_features, shdi_features = add_country_values(
            country_table, unit_tables.vdem, attrs, countries, args.shdi_source,
        )
        country_values = describe_country_values(
            country_table, countries, vdem_features, shdi_features, attrs,
            args.vdem_source,
        )
        declared_types = dict(zip(attrs.get("feature_order") or [],
                                  attrs.get("feature_agg_types") or [],
                                  strict=False))
        check_admin1_codes_are_named(admin1_table, tables["gaul1_admin1.csv"])
        country_table.to_csv(staging / COUNTRY_MONTH_FILE, index=False)
        # With the digest of the store's data, when it publishes one: the
        # commit names the code, and the same code writes a new store every
        # month. A reader matching a table to a store compares all three
        # (ADR-058, third amendment).
        identity = {**from_store, "source_digest": attrs.get("source_digest")}
        write_parquet(
            admin1_table, staging / ADMIN1_MONTH_FILE,
            {k: v for k, v in identity.items() if v is not None},
        )
        checked_against = check_against_event_files(
            staging / COUNTRY_MONTH_FILE, staging / ADMIN1_MONTH_FILE,
            args.ucdp_viewpoint, args.acled_viewpoint,
            attrs.get("last_valid_month_id"), events.made_from, events.features,
            acled_last_month=(attrs.get("last_valid_month_ids") or {}).get(
                "last_valid_acled_month_id"),
        )
        for filename, table in ((COUNTRY_MONTH_FILE, country_table),
                                (ADMIN1_MONTH_FILE, admin1_table)):
            written[filename] = len(table)
            print(f"  {filename:<24} {len(table):>6} rows  "
                  f"{(staging / filename).stat().st_size:>8} bytes")
        columns = {COUNTRY_MONTH_FILE: list(country_table.columns),
                   ADMIN1_MONTH_FILE: list(admin1_table.columns)}
        index = build_index(
            written, identity, n_cells_of_country, n_units, columns,
            definitions,
            months=valid_months(attrs),
            sources={name: table_sources(of_table, attrs)
                     for name, of_table in columns.items()},
            no_country=sum(
                code_of[g] == NO_UNIT_CODE for g in cells_of_region["land"]
            ),
            admin1_without_cells=admin1_without_cells,
            country_values=country_values,
            agg_types={c: declared_types[c] for c in country_table.columns
                       if c in declared_types},
            countries_without_cells=sorted(
                gaul_units.drop_duplicates(COUNTRY_FEATURE)
                .loc[lambda units: ~units[COUNTRY_FEATURE].isin(
                    set(code_of.values())), "gaul0_name"]
                .tolist(),
            ),
            events={
                "features": events.features,
                "made_from": events.made_from,
                "without_unit": events.without_unit,
                "units_without_cells": units_without_cells,
                "checked_against_event_files": checked_against,
            },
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
