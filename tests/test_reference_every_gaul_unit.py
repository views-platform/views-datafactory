"""Every GAUL country and admin-1 unit has rows in the two tables (#844).

ADR-058, amendment of 2026-12-21: ``country_month.csv`` and
``admin1_month.parquet`` have a row for every month and every unit of GAUL's
own list, with zeros in the event columns where no event lies and empty
cell-derived columns where no cell is. An absent unit would read as zero,
unknown or not a unit. The fixture's GAUL list has two admin-1 units with no
cell and no event, 99990 (country 9999) and -9990 (country 999).
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
from reference_support import (
    ADMIN1_WITHOUT_CELLS,
    CELL_FEATURE,
    generator,
    run,
    write_store,
)

ATTRS = {"contract_version": "9.9.9", "build_commit": "abc"}
EVENT_COLUMNS = ["ged_sb_count"]


@pytest.fixture(scope="module")
def out(tmp_path_factory: pytest.TempPathFactory) -> Path:
    tmp = tmp_path_factory.mktemp("every_unit")
    store = tmp / "grid.zarr"
    write_store(store, ATTRS, cell_feature=True)
    r = run(tmp, store)
    assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
    return tmp


def _gaul(tmp: Path) -> pd.DataFrame:
    return generator().read_gaul_admin1_units(tmp / "gaul")


def test_a_unit_with_no_cell_and_no_event_has_a_zero_row_every_month(
    out: Path,
) -> None:
    table = pd.read_parquet(out / "out" / "admin1_month.parquet")
    months = set(table["month_id"])
    for unit in ADMIN1_WITHOUT_CELLS:
        rows = table[table["gaul1_code"] == unit]
        assert set(rows["month_id"]) == months, unit
        assert len(rows) == len(months), unit
        assert (rows[EVENT_COLUMNS] == 0).all().all(), unit
        assert rows[CELL_FEATURE].isna().all(), unit
    names = pd.read_csv(out / "out" / "gaul1_admin1.csv").set_index("gaul1_code")
    for unit in ADMIN1_WITHOUT_CELLS:
        assert names.loc[unit, "gaul1_name"] == f"unit {unit}"


def test_a_country_with_no_cell_and_no_event_has_a_zero_row_every_month(
    out: Path,
) -> None:
    table = pd.read_csv(out / "out" / "country_month.csv")
    months = set(table["month_id"])
    for country in (999, 9999):
        rows = table[table["country_id"] == country]
        assert set(rows["month_id"]) == months, country
        assert len(rows) == len(months), country
        assert (rows[EVENT_COLUMNS] == 0).all().all(), country
        assert rows[CELL_FEATURE].isna().all(), country
    names = pd.read_csv(out / "out" / "gaul0_countries.csv").set_index("gaul0_code")
    assert names.loc[999, "gaul0_name"] == "country 999"
    assert names.loc[9999, "gaul0_name"] == "country 9999"


def test_the_tables_have_exactly_gauls_units_and_the_supplements(out: Path) -> None:
    gaul = _gaul(out)
    admin1 = set(pd.read_parquet(out / "out" / "admin1_month.parquet")["gaul1_code"])
    countries = set(pd.read_csv(out / "out" / "country_month.csv")["country_id"])
    listed_units = set(gaul["gaul1_code"])
    assert listed_units <= admin1
    # Beside GAUL's list only the Azores supplement's negative codes.
    assert all(u < 0 for u in admin1 - listed_units)
    assert countries == set(gaul["gaul0_code"])


def test_the_admin1_units_still_add_up_to_their_country(out: Path) -> None:
    admin1 = pd.read_parquet(out / "out" / "admin1_month.parquet")
    country = pd.read_csv(out / "out" / "country_month.csv")
    summed = admin1.groupby(["month_id", "gaul0_code"])[EVENT_COLUMNS].sum()
    summed.index.names = ["month_id", "country_id"]
    served = country.set_index(["month_id", "country_id"])[EVENT_COLUMNS]
    pd.testing.assert_frame_equal(
        summed.sort_index().astype(float),
        served.loc[summed.index].sort_index().astype(float),
        rtol=1e-6,
    )
    assert set(served.index) == set(summed.index)


class TestTheBuildRefusesATableWithoutAGaulUnit:
    """The nesting check (ADR-057) is given every GAUL unit, so it refuses a
    table without one: its row check for an admin-1 unit, its comparison
    with the country table for a country."""

    UNITS = {10, 20, 99990}

    def _tables(self) -> tuple[pd.DataFrame, pd.DataFrame]:
        country = pd.DataFrame({
            "month_id": [481] * 3, "country_id": [1, 2, 9999],
            "ged_sb_count": [1.0, 2.0, 0.0],
        })
        admin1 = pd.DataFrame({
            "month_id": [481] * 3, "gaul1_code": [10, 20, 99990],
            "gaul0_code": [1, 2, 9999], "ged_sb_count": [1.0, 2.0, 0.0],
        })
        return admin1, country

    def test_complete_tables_pass(self) -> None:
        generator().check_admin1_nests(*self._tables(), self.UNITS)

    def test_a_missing_admin1_unit_is_refused(self) -> None:
        admin1, country = self._tables()
        with pytest.raises(ValueError, match="every admin-1 unit it must have"):
            generator().check_admin1_nests(
                admin1[admin1["gaul1_code"] != 99990], country, self.UNITS)

    def test_a_missing_country_is_refused(self) -> None:
        admin1, country = self._tables()
        with pytest.raises(ValueError, match="in only one of the admin-1 and country"):
            generator().check_admin1_nests(
                admin1, country[country["country_id"] != 9999], self.UNITS)


def test_a_gaul_unit_gets_a_row_in_every_month_not_only_the_first() -> None:
    # The fixture store has one month; this has two, and events in only one.
    mod = generator()
    months = [481, 482]
    country = pd.DataFrame({
        "month_id": months * 2, "country_id": [1, 1, 2, 2], "f": [1.0] * 4})
    admin1 = pd.DataFrame({
        "month_id": months * 2, "gaul1_code": [10, 10, 20, 20],
        "gaul0_code": [1, 1, 2, 2], "f": [1.0] * 4})
    events = mod.EventTables(
        pd.DataFrame({"month_id": [481], "gaul0_code": [1], "gaul1_code": [10],
                      "f": [5.0]}),
        ["f"], pd.DataFrame(), {"f": 0.0}, {},
    )
    gaul = pd.DataFrame({"gaul1_code": [10, 20, 99990],
                         "gaul0_code": [1, 2, 9999]})
    got_country, got_admin1 = mod.with_event_columns(country, admin1, events, gaul)
    unit = got_admin1[got_admin1["gaul1_code"] == 99990]
    assert unit["month_id"].tolist() == months
    assert unit["f"].tolist() == [0.0, 0.0]
    assert (unit["gaul0_code"] == 9999).all()
    nation = got_country[got_country["country_id"] == 9999]
    assert nation["month_id"].tolist() == months
    assert nation["f"].tolist() == [0.0, 0.0]
    assert got_admin1["gaul1_code"].dtype == admin1["gaul1_code"].dtype


def test_the_index_says_every_gaul_unit_has_rows(out: Path) -> None:
    index = json.loads((out / "out" / "index.json").read_text())
    meaning = index["files"]["admin1_month.parquet"]["units_without_cells"]["meaning"]
    assert "every unit of GAUL's own list has rows" in meaning
    assert "the others have neither" not in meaning
