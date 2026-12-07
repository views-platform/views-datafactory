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
summed per country and month over the cells of ``land_gaul`` (ADR-055), so a
consumer reading the file gets the numbers a ``land`` or ``land_gaul`` request
returns today. The sums are the producer's own (``sum_by_unit``), not the
installed reader's, which ADR-054 §5 deletes (#722).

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

# The tracked inputs: four cell lists and the macro-region country lists.
DEFAULT_DEFINITIONS_DIR = Path("region_definitions")

# Every PRIO-GRID cell; "global" is the range 1..N_CELLS.
N_CELLS = DEFAULT_GRID_CONFIG.n_cells

# What the index takes from the store it describes. Read from the store's
# combined metadata, the copy readers open, never recomputed here.
FROM_THE_STORE = ("contract_version", "build_commit")

# Regions whose cell membership cannot be derived from anything else we
# serve, so they have to be published. "global" is omitted on purpose: it
# is every cell, 1..259200, and the index says so. Country membership is
# omitted too — a consumer derives it from the gaul0_code feature in the
# grid plus gaul0_countries.csv.
SERVED_REGIONS = (
    "land",
    "land_gaul",
    "africa_me_legacy",
    "africa_me_gaul",
)

# The country-month table (#679), over the land_gaul cells (ADR-055): the feature
# that names each cell's country, and how many months are read at once — the
# store's time chunk, about 200 MB of the 15 extensive features.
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


def read_region(definitions_dir: Path, region: str) -> list[int]:
    """The sorted cell ids of one served region, from its tracked file."""
    return sorted(json.loads((definitions_dir / f"{region}_pgids.json").read_text()))


#: Served regions whose file carries each cell's country code (#669), so one
#: country's cells, or one macro-region's, are a filter on a small file.
REGIONS_WITH_COUNTRY = ("land", "land_gaul")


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


def write_region_files(
    output_dir: Path,
    definitions_dir: Path,
    code_of: dict[int, int],
) -> dict[str, int]:
    """Write one cell-id list per served region, from its tracked file.

    ``land`` and ``land_gaul`` also carry each cell's ``gaul0_code`` (#669).

    Raises:
        ValueError: The definitions and the store disagree: a land_gaul cell
            with no country in the store, or a land cell outside land_gaul
            with one. The definitions are then stale against the grid, and
            the file would describe cells the grid does not.
    """
    land = set(read_region(definitions_dir, "land"))
    land_gaul = set(read_region(definitions_dir, "land_gaul"))
    served = set().union(*(read_region(definitions_dir, r) for r in SERVED_REGIONS))
    absent = sorted(served - set(code_of))
    if absent:
        raise ValueError(
            f"{len(absent)} served cell(s) are not in the store's pgid "
            f"(first: {absent[:5]}); the definitions describe another grid"
        )
    if not land_gaul <= land:
        raise ValueError(
            f"{len(land_gaul - land)} land_gaul cell(s) are not in land; "
            "land_gaul must be a subset of land"
        )
    disagree = sorted(
        g for g in land if (code_of[g] == NO_UNIT_CODE) == (g in land_gaul)
    )
    if disagree:
        raise ValueError(
            f"{len(disagree)} land cell(s) disagree between region_definitions "
            f"and the store's gaul0_code (first: {disagree[:5]}): land_gaul "
            "must be exactly the land cells with a country. Regenerate the "
            "definitions with scripts/generate_land_gaul_region.py."
        )

    written: dict[str, int] = {}
    for region in SERVED_REGIONS:
        pgids = read_region(definitions_dir, region)
        filename = f"region_{region}.csv"
        path = output_dir / filename
        with path.open("w") as handle:
            if region in REGIONS_WITH_COUNTRY:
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
    """Refuse a code the store gives land cells that the country table lacks.

    The region files take codes from the store and the country table takes
    names from GAUL. A code in one and not the other means the store was
    exported from a different GAUL than the one read here.

    Raises:
        ValueError: The store gives a land_gaul cell an unnamed code.
    """
    named = set(countries["gaul0_code"].astype(int))
    unnamed = sorted(c for c in cells_of if c != NO_UNIT_CODE and c not in named)
    if unnamed:
        raise ValueError(
            f"the store gives land cells gaul0_code(s) {unnamed[:5]} that "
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
    cells_of: dict[int, int],
    n_units: int,
    country_month_columns: list[str],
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
    no_country = land - land_gaul
    legacy = written["region_africa_me_legacy.csv"]
    legacy_gaul = written["region_africa_me_gaul.csv"]
    n_units_served = len([c for c in cells_of if c != NO_UNIT_CODE])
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
                "land_gaul if every cell must carry a country, which is "
                "what country-level aggregation needs. land if you want all "
                f"land and can tolerate {no_country} cells with no country."
            ),
            "one_country": (
                "the land cells of one country: filter region_land_gaul.csv "
                "on gaul0_code, with the code from gaul0_countries.csv. The "
                "code in that file is the grid's own gaul0_code for the cell. "
                "Only land cells are listed; cells of a country's code at "
                "sea are in the grid's gaul0_code feature only."
            ),
            "one_macro_region": (
                "filter region_land_gaul.csv on the gaul0_codes that "
                "macro_regions.csv lists for that region. A country it lists "
                "with an empty code has no cells."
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
                        f"{name} (code {code}, {cells_of[code]} cells in "
                        f"land_gaul){' ' + where if where else ''}"
                        if cells_of.get(code)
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
                    f"{n_units} units, {n_units_served} have cells in land "
                    "or land_gaul; filtering those regions for any of the "
                    "others returns nothing, with no error."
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
                "describes": (
                    "each extensive feature summed per country and month over "
                    f"the {land_gaul:,} cells of region_land_gaul.csv: the "
                    "number a land or land_gaul request returns. month_id is "
                    "on the grid's month_id scale; country_id is the grid's "
                    "gaul0_code. Cells outside land_gaul are not counted, "
                    "including sea cells that carry a country's code "
                    "(ADR-055). Country codes with no land_gaul cell, mostly "
                    "overseas territories and small islands, have no rows. "
                    "For some countries most of a feature lies outside "
                    "land_gaul, so a row can be far below the country's full "
                    "total; for UCDP features the gap was at most about 3% "
                    "when measured. Which cells to count is an open question "
                    "(issue #699). Intensive features (indices) cannot be "
                    "summed and static ones do not vary by month, so neither "
                    "is in this table; read them from the grid. Months after "
                    "the grid's last_valid_month_id, and before a source's "
                    "first_valid_month_ids, hold zeros that were not observed."
                ),
            },
            **{
                f"region_{region}.csv": {
                    "columns": (
                        ["priogrid_id", "gaul0_code"]
                        if region in REGIONS_WITH_COUNTRY else ["priogrid_id"]
                    ),
                    "rows": written[f"region_{region}.csv"],
                    "describes": f"the cells of region '{region}'",
                }
                for region in SERVED_REGIONS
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

        code_of = country_codes_from_store(args.store)
        written.update(write_region_files(staging, args.definitions_dir, code_of))
        written["macro_regions.csv"] = write_macro_regions(
            staging, tables["gaul0_countries.csv"], args.definitions_dir,
        )

        countries = tables["gaul0_countries.csv"]
        land_gaul = set(read_region(args.definitions_dir, "land_gaul"))
        cells_of = cells_per_country(code_of, land_gaul)
        check_codes_are_named(cells_of, countries)
        # Units in the country table, not counting the -1 "no unit" row.
        n_units = int((countries["gaul0_code"] != NO_UNIT_CODE).sum())
        # ADR-055: the table adds up exactly the land_gaul cells.
        written[COUNTRY_MONTH_FILE], country_month_columns = write_country_month(
            staging, args.store, land_gaul,
        )
        index = build_index(
            written, from_store, cells_of, n_units, country_month_columns,
        )
        (staging / "index.json").write_text(json.dumps(index, indent=2) + "\n")
    except (ValueError, KeyError, OSError, RuntimeError) as exc:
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

    print(f"\nPublished {len(written) + 1} files to {args.output_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
