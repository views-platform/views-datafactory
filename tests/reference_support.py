"""Helpers for running the reference-set generator in tests (#678).

Shared by tests/test_reference_data.py and the synthetic pipeline test.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "export_reference_data.py"
DEFINITIONS = ROOT / "region_definitions"
PACKAGE = ROOT / "src" / "datafactory_query"
REGION_FILES = (
    "land_pgids.json",
    "land_gaul_pgids.json",
    "africa_me_legacy_pgids.json",
    "africa_me_gaul_pgids.json",
)

# Runs the generator with the consumer packages (the reader and its adapters)
# made unimportable, so any import of either on the path a run executes —
# direct or through a helper — fails it. The reference tables must not depend
# on what ADR-054 §5 deletes (#722). Other pipeline scripts still do (#735).
_WITHOUT_THE_READER = (
    "import runpy, sys; sys.modules['datafactory_query'] = None; "
    "sys.modules['datafactory_adapters'] = None; "
    "sys.argv = [sys.argv[1]] + sys.argv[2:]; "
    "runpy.run_path(sys.argv[0], run_name='__main__')"
)


def generator():
    """The generator as a module, for its declared constants."""
    spec = importlib.util.spec_from_file_location("_export_reference_data", SCRIPT)
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def fixture_codes(disputed_cells: int = 4) -> dict[int, int]:
    """The cells the tiny fixtures give a code, and the code.

    On real land_gaul cells: two ordinary countries, Western Sahara (167) on
    ``disputed_cells`` cells, and one cell for every other named disputed
    unit except the Kuril Islands. Off land: one cell with no unit, and the
    Kuril Islands (249), which write_store codes only when passed in
    ``codes``; coded, they are in region_gaul_coded. Both the GAUL tables and
    the store use this, so they agree as the real ones do.
    """
    land_gaul = sorted(json.loads((DEFINITIONS / "land_gaul_pgids.json").read_text()))
    land = set(json.loads((DEFINITIONS / "land_pgids.json").read_text()))
    on_land = [1] * 5 + [2] * 5 + [167] * disputed_cells
    on_land += [c for _, c, _ in generator().DISPUTED_UNITS if c not in (167, 249)]
    off_land = [g for g in range(1, 259201) if g not in land][:2]
    codes = dict(zip(land_gaul, on_land, strict=False))
    codes.update({off_land[0]: NO_UNIT, off_land[1]: 249})
    return codes


# A negative GAUL admin-1 code, as the Azores' are (ADR-043). The fixtures
# give it to one cell of country 2, so country 2 has two admin-1 units.
AZORES_ADMIN1 = -3730
# GAUL admin-1 units that win no cell, in GAUL's unit list only: one
# positive, one negative.
ADMIN1_WITHOUT_CELLS = (99990, -9990)


def admin1_of(cell: int, country: int, azores_cell: int) -> int:
    """The fixtures' admin-1 code: the country's code times ten, -1 for none.

    ``azores_cell`` gets ``AZORES_ADMIN1`` instead, when its country is 2.
    """
    if country == NO_UNIT:
        return NO_UNIT
    if cell == azores_cell and country == 2:
        return AZORES_ADMIN1
    return country * 10


def azores_cell() -> int:
    """The first fixture cell of country 2."""
    return min(g for g, c in fixture_codes().items() if c == 2)


def write_gaul(gaul_dir: Path, disputed_cells: int = 4,
               rename: dict[int, str] | None = None) -> None:
    """A tiny GAUL table set over ``fixture_codes``.

    ``rename`` gives a code a different name, to test the name check.
    """
    gaul_dir.mkdir(parents=True, exist_ok=True)
    codes = fixture_codes(disputed_cells)
    names = {1: "Alpha", 2: "Beta", NO_UNIT: ""}
    names.update({code: name for name, code, _ in generator().DISPUTED_UNITS})
    names.update(rename or {})
    gids, code0 = list(codes), list(codes.values())
    azores = azores_cell()
    code1 = [admin1_of(g, c, azores) for g, c in codes.items()]
    tables = {
        "gaul0_code": code0,
        "gaul0_name": [names[c] for c in code0],
        "iso3_code": [f"X{abs(c):02d}"[:3] for c in code0],
        "gaul1_code": code1,
        "gaul1_name": [f"unit {c}" for c in code1],
        "gaul2_code": [c * 100 for c in code0],
        "gaul2_name": [f"unit {c * 100}" for c in code0],
    }
    for name, values in tables.items():
        pd.DataFrame({"gid": gids, "value": values}).to_parquet(
            gaul_dir / f"{name}.parquet", index=False,
        )
    # GAUL's own list of admin-1 units, the L1 attribute table: every unit
    # with a cell, plus one that wins none.
    import shapefile

    l1 = gaul_dir / "shapefiles" / "GAUL_2024_L1"
    l1.mkdir(parents=True, exist_ok=True)
    with shapefile.Writer(dbf=str(l1 / "GAUL_2024_L1.dbf")) as w:
        # Another field first, as the real table has (iso3_code, map_code,
        # gaul0_code, gaul1_code, ...): the code is read by name.
        w.field("gaul0_code", "N", 10, 0)
        w.field("gaul1_code", "N", 10, 0)
        for code in sorted({c for c in code1 if c != NO_UNIT}
                           | set(ADMIN1_WITHOUT_CELLS)):
            w.record(7, code)


NO_UNIT = -1

# Not a whole number, so a table that rounds its sums is caught.
CELL_VALUE = 0.25


def write_store(
    store: Path,
    attrs: dict,
    definitions: Path = DEFINITIONS,
    codes: dict[int, int] | None = None,
    disputed_cells: int = 4,
    country_values: bool = False,
) -> None:
    """A small zarr store with the arrays the generator reads.

    ``pgid`` over the full grid, and a one-step ``gaul0_code`` consistent
    with ``definitions``: code 1 on every land_gaul cell, -1 elsewhere, then
    the fixture codes the tiny GAUL tables use (``fixture_codes``), then
    ``codes``; and a ``gaul1_code`` derived from it by ``admin1_of``. One
    month, January 2020; one extensive feature,
    ``ged_sb_count``, equal to ``CELL_VALUE`` on every cell, so a country's
    sum in the country-month table is that times its number of cells; and
    one static feature, ``landarea``, which the table must leave out. Laid
    out and labelled as the export writes them; ``attrs`` overrides the
    declared feature list.
    """
    import numpy as np
    import zarr

    land_gaul = json.loads((definitions / "land_gaul_pgids.json").read_text())
    pgid = np.arange(1, 360 * 720 + 1, dtype=np.int32).reshape(360, 720)
    code = np.full(360 * 720, -1, dtype=np.float32)
    code[np.asarray(land_gaul) - 1] = 1
    in_land_gaul = set(land_gaul)
    for cell, value in fixture_codes(disputed_cells).items():
        # Only where it keeps land_gaul exactly the land cells with a code.
        if (cell in in_land_gaul) == (value != NO_UNIT):
            code[cell - 1] = value
    for cell, value in (codes or {}).items():
        code[cell - 1] = value
    # admin1_of, over the whole grid; a code that is not a whole number
    # stays one, so the generator's refusal of it is still tested.
    admin1 = np.where(code == NO_UNIT, NO_UNIT, code * 10).astype(np.float32)
    azores = azores_cell()
    if code[azores - 1] == 2:
        admin1[azores - 1] = AZORES_ADMIN1
    group = zarr.open_group(str(store), mode="w")
    group.array("pgid", pgid).attrs["_ARRAY_DIMENSIONS"] = ["lat", "lon"]
    for name, values in (("gaul0_code", code), ("gaul1_code", admin1)):
        group.array(name, values.reshape(1, 360, 720)).attrs[
            "_ARRAY_DIMENSIONS"] = ["time", "lat", "lon"]
    time = group.array("time", np.array([18262], dtype=np.int64))  # 2020-01-01
    time.attrs.update({"_ARRAY_DIMENSIONS": ["time"],
                       "units": "days since 1970-01-01",
                       "calendar": "proleptic_gregorian"})
    group.array("month_id", np.array([481], dtype=np.int64)).attrs[
        "_ARRAY_DIMENSIONS"] = ["time"]
    for name, value in (("ged_sb_count", CELL_VALUE), ("landarea", 1.0)):
        array = group.array(name, np.full((1, 360, 720), value, dtype=np.float32),
                            fill_value=np.nan)
        array.attrs["_ARRAY_DIMENSIONS"] = ["time", "lat", "lon"]
    group.attrs.update({"feature_order": ["ged_sb_count", "landarea", "gaul0_code",
                                          "gaul1_code"],
                        "feature_agg_types": ["extensive", "static", "static",
                                              "static"]})
    if country_values:
        # #727: one V-Dem feature, broadcast per country as the grid does
        # (the country's code / 100, missing where there is no country),
        # and one SHDI feature, declared as sources.
        vdem = np.where(code == NO_UNIT, np.nan, code / 100).astype(np.float32)
        for name, values in (("vdem_v2x_polyarchy", vdem),
                             ("shdi_shdi", np.full_like(vdem, 0.5))):
            array = group.array(name, values.reshape(1, 360, 720), fill_value=np.nan)
            array.attrs["_ARRAY_DIMENSIONS"] = ["time", "lat", "lon"]
        group.attrs.update({
            "feature_order": [*group.attrs["feature_order"],
                              "vdem_v2x_polyarchy", "shdi_shdi"],
            "feature_agg_types": [*group.attrs["feature_agg_types"],
                                  "intensive", "intensive"],
            "source_features": {"vdem_features": ["vdem_v2x_polyarchy"],
                                "shdi_features": ["shdi_shdi"]},
            # V-Dem valid to the store's one month; SHDI to the end of 2020,
            # the last year of the fixture harvest (write_harvests).
            "last_valid_month_ids": {"last_valid_vdem_month_id": 481,
                                     "last_valid_shdi_month_id": 492},
            # How V-Dem was held past its last year (#740).
            "vdem_viewpoint": {"hold": VDEM_HOLD},
        })
    group.attrs.update(attrs)
    zarr.consolidate_metadata(str(store))


# What a V-Dem viewpoint declares about its hold, as the store carries it
# (#740).
VDEM_HOLD = {
    "last_observed_year": 2020, "max_months": 12,
    "strategy": "constant: the last observed year's value",
    "age_feature": "vdem_age_months",
    "features_held": ["vdem_v2x_polyarchy"], "features_not_held": [],
    "backtest": {"method": "hold 2019 forward over 2020",
                 "errors": {"vdem_v2x_polyarchy": {
                     "n_countries": 3, "mae": 0.02, "p90_abs_error": 0.04}}},
}


# The national SHDI the fixtures give country 1 for 2020 (#727).
NATIONAL_SHDI = 0.731


def write_harvests(tmp: Path, national: bool = True) -> tuple[Path, Path]:
    """Tiny SHDI and V-Dem harvests beside the fixture store (#727).

    SHDI: a national row for country 1 (ISO3 "X01", as write_gaul names it)
    in 2020, and a subnational row; country 2 has none. ``national=False``
    gives a harvest from before #726. V-Dem: countries 1 and 2; The Gambia,
    which has no cells, in 2020; and the German Democratic Republic, which
    has none either but ends in 1990, before the fixture store's months.
    """
    shdi = tmp / "harvest" / "shdi.parquet"
    vdem = tmp / "harvest" / "vdem.parquet"
    shdi.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({
        "GDLCODE": ["X01t", "X01r101"],
        "Level": ["National" if national else "Subnat", "Subnat"],
        "Year": [2020, 2020],
        "shdi": [NATIONAL_SHDI, 0.6],
    }).to_parquet(shdi, index=False)
    pd.DataFrame({
        "country_text_id": ["X01", "X02", "GMB", "DDR"],
        "year": [2020, 2020, 2020, 1990],
    }).to_parquet(vdem, index=False)
    return shdi, vdem


def run(tmp: Path, store: Path, definitions: Path = DEFINITIONS,
        gaul: Path | None = None, out: Path | None = None,
        ) -> subprocess.CompletedProcess:
    if gaul is None:
        gaul = tmp / "gaul"
        write_gaul(gaul)
    shdi, vdem = tmp / "harvest" / "shdi.parquet", tmp / "harvest" / "vdem.parquet"
    if not shdi.exists():
        write_harvests(tmp)
    return subprocess.run(
        [sys.executable, "-c", _WITHOUT_THE_READER, str(SCRIPT),
         "--store", str(store), "--gaul-dir", str(gaul),
         "--definitions-dir", str(definitions),
         "--shdi-source", str(shdi), "--vdem-source", str(vdem),
         "--output-dir", str(out or tmp / "out")],
        capture_output=True, text=True, cwd=ROOT, timeout=120,
    )
