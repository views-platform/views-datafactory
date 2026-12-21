"""The served reference set (#678, ADR-054 §3).

Generated from the tracked region definitions, not from the reader package;
versioned by the store it describes; every count in its index computed.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import ClassVar

import numpy as np
import pandas as pd
import pytest
from reference_support import (
    CELL_VALUE,
    DEFINITIONS,
    PACKAGE,
    REGION_FILES,
    ROOT,
    generator,
    label_sums,
    run,
    write_event_table,
    write_gaul,
    write_store,
)


class TestTheDefinitionsLiveOutsideThePackage:

    @pytest.mark.parametrize("name", REGION_FILES)
    def test_the_package_copy_equals_the_tracked_file(self, name: str) -> None:
        # Two copies until ADR-054 part 3 deletes the package; they may not
        # drift while both exist.
        assert (PACKAGE / name).read_bytes() == (DEFINITIONS / name).read_bytes()

    def test_the_macro_regions_equal_the_package_lists(self) -> None:
        from datafactory_query.regions import REGIONS

        assert json.loads((DEFINITIONS / "macro_regions.json").read_text()) == REGIONS

    def test_the_generator_runs_without_the_reader_package(
        self, tmp_path: Path,
    ) -> None:
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        r = run(tmp_path, store)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        for name in REGION_FILES:
            region = name.removesuffix("_pgids.json")
            served = pd.read_csv(tmp_path / "out" / f"region_{region}.csv")
            tracked = sorted(json.loads((DEFINITIONS / name).read_text()))
            assert served["priogrid_id"].tolist() == tracked


class TestTheIndex:

    def test_it_carries_the_stores_version_fields(self, tmp_path: Path) -> None:
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        assert run(tmp_path, store).returncode == 0
        index = json.loads((tmp_path / "out" / "index.json").read_text())
        assert index["contract_version"] == "9.9.9"
        assert index["build_commit"] == "abc"

    @pytest.mark.parametrize("missing", ["contract_version", "build_commit"])
    def test_a_store_that_does_not_publish_them_is_refused(
        self, tmp_path: Path, missing: str,
    ) -> None:
        store = tmp_path / "grid.zarr"
        attrs = {"contract_version": "9.9.9", "build_commit": "abc"}
        del attrs[missing]
        write_store(store, attrs)
        r = run(tmp_path, store)
        assert r.returncode == 1
        # The script's own refusal, not a crash that happens to name the key.
        assert f"does not publish ['{missing}']" in r.stderr
        assert "Traceback" not in r.stderr
        assert not (tmp_path / "out" / "index.json").exists()

    def test_every_count_follows_the_inputs(self, tmp_path: Path) -> None:
        # Sabotage the inputs, not the code: drop cells from two regions and
        # change how many cells the disputed unit holds. The published counts
        # must move with them, so none can be a literal.
        definitions = tmp_path / "definitions"
        shutil.copytree(DEFINITIONS, definitions)
        land = json.loads((definitions / "land_pgids.json").read_text())
        land_gaul = json.loads((definitions / "land_gaul_pgids.json").read_text())
        legacy_path = definitions / "africa_me_legacy_pgids.json"
        legacy = json.loads(legacy_path.read_text())
        # Drop 3 land_gaul cells from both lists, and 4 more land cells
        # that have no country: land_gaul stays a subset of land.
        no_country = sorted(set(land) - set(land_gaul))[:4]
        dropped = set(land_gaul[-3:]) | set(no_country)
        (definitions / "land_pgids.json").write_text(
            json.dumps([g for g in land if g not in dropped]))
        (definitions / "land_gaul_pgids.json").write_text(json.dumps(land_gaul[:-3]))
        legacy_path.write_text(json.dumps(legacy[:-2]))
        # africa_me_gaul is africa_me_legacy with a country, and the run now
        # checks it (#723), so derive it from the shortened list.
        gaul_path = definitions / "africa_me_gaul_pgids.json"
        kept = set(legacy[:-2])
        gaul_path.write_text(json.dumps(
            [g for g in json.loads(gaul_path.read_text()) if g in kept]))
        gaul = tmp_path / "gaul"
        write_gaul(gaul, disputed_cells=9)
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"},
                    definitions=definitions, disputed_cells=9)

        r = run(tmp_path, store, definitions=definitions, gaul=gaul)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        index = json.loads((tmp_path / "out" / "index.json").read_text())
        text = json.dumps(index)
        n_land, n_land_gaul = len(land) - 7, len(land_gaul) - 3
        assert f"all {n_land:,} land cells. {n_land - n_land_gaul} of them" in text
        assert f"the {n_land_gaul:,} land cells that do have a country" in text
        assert f"Africa and the Middle East, {len(legacy) - 2:,} and" in text
        assert "Western Sahara (code 167, 9 cells in gaul_coded)" in text
        files = index["files"]
        assert files["region_land.csv"]["rows"] == n_land
        assert files["region_land_gaul.csv"]["rows"] == n_land_gaul


class TestTheIndexStatesOnlyWhatIsTrue:

    @pytest.fixture
    def index(self, tmp_path: Path) -> dict:
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        r = run(tmp_path, store)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        return json.loads((tmp_path / "out" / "index.json").read_text())

    def test_a_unit_with_no_cells_in_a_served_region_says_so(
        self, index: dict,
    ) -> None:
        # #667: the Kuril Islands carry a code, on cells outside every
        # served region. A count over the whole grid published 16.
        cases = index["country_coding"]["disputed_units_kept_separate"]["known_cases"]
        kuril = next(c for c in cases if c.startswith("Kuril Islands"))
        assert "no cells in any served region" in kuril
        assert "cells in land_gaul" not in kuril

    def test_it_says_how_many_units_the_served_regions_hold(
        self, index: dict,
    ) -> None:
        # #667: the country table lists units the served regions never
        # contain. Fixture: 2 countries + 11 disputed units, of which the
        # Kuril Islands are outside every served region, + the 2 countries
        # GAUL lists with no cell and no event (999, 9999), which have rows
        # too (ADR-058, amendment of 2026-12-21).
        n_named = len(__import__("reference_support").generator().DISPUTED_UNITS)
        describes = index["files"]["gaul0_countries.csv"]["describes"]
        n_units, with_cells = 2 + n_named + 2, 2 + n_named - 1
        assert f"Of its {n_units} units, {with_cells} have cells" in describes

    def test_a_disputed_code_that_names_another_unit_is_refused(
        self, tmp_path: Path,
    ) -> None:
        # A GAUL release that renumbers a unit must not publish a count for
        # whatever now has its code.
        gaul = tmp_path / "gaul"
        write_gaul(gaul, rename={245: "Somewhere Else"})
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        r = run(tmp_path, store, gaul=gaul)
        assert r.returncode == 1
        assert "code 245" in r.stderr and "Traceback" not in r.stderr

    def test_a_null_build_commit_is_refused(self, tmp_path: Path) -> None:
        # The store may publish a null build identity when git did not
        # answer; an index naming a null commit matches nothing.
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": None})
        r = run(tmp_path, store)
        assert r.returncode == 1
        assert "does not publish ['build_commit']" in r.stderr


class TestPublishing:

    def test_a_failed_run_leaves_the_served_set_as_it_was(
        self, tmp_path: Path,
    ) -> None:
        # The set is written aside and published by rename, index last. A
        # run that fails part-way changes nothing a consumer can read.
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        out = tmp_path / "served"
        assert run(tmp_path, store, out=out).returncode == 0
        before = {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()}

        definitions = tmp_path / "definitions"
        shutil.copytree(DEFINITIONS, definitions)
        (definitions / "macro_regions.json").write_text("not json")
        write_store(store, {"contract_version": "9.9.9", "build_commit": "def"})
        r = run(tmp_path, store, definitions=definitions, out=out)
        assert r.returncode != 0
        after = {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()}
        assert after == before

    def test_a_successful_run_leaves_nothing_but_the_set(
        self, tmp_path: Path,
    ) -> None:
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        out = tmp_path / "served"
        assert run(tmp_path, store, out=out).returncode == 0
        assert not (out / ".staging").exists()
        # 3 code tables, 5 region files, macro-regions, country-month,
        # admin1-month, index.
        assert len(list(out.iterdir())) == 12


class TestTheCountryColumn:
    """#669: land and land_gaul carry each cell's gaul0_code."""

    @pytest.fixture
    def out(self, tmp_path: Path) -> Path:
        store = tmp_path / "grid.zarr"
        # The first land_gaul cell is country 1 in the GAUL fixture; the
        # store gives it 2, to show the file's code is read from the store.
        first = json.loads((DEFINITIONS / "land_gaul_pgids.json").read_text())[0]
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"},
                    codes={first: 2})
        r = run(tmp_path, store)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        return tmp_path / "out"

    def test_both_files_have_exactly_the_two_columns(self, out: Path) -> None:
        for region, name in (("land", "land_pgids.json"),
                             ("land_gaul", "land_gaul_pgids.json")):
            served = pd.read_csv(out / f"region_{region}.csv")
            assert list(served.columns) == ["priogrid_id", "gaul0_code"]
            assert len(served) == len(json.loads((DEFINITIONS / name).read_text()))

    def test_the_cells_with_no_country_are_the_land_cells_outside_land_gaul(
        self, out: Path,
    ) -> None:
        land = set(json.loads((DEFINITIONS / "land_pgids.json").read_text()))
        land_gaul = set(json.loads((DEFINITIONS / "land_gaul_pgids.json").read_text()))
        served_land = pd.read_csv(out / "region_land.csv")
        served_land_gaul = pd.read_csv(out / "region_land_gaul.csv")
        # Computed from the inputs, not typed.
        assert (served_land["gaul0_code"] == -1).sum() == len(land - land_gaul)
        assert (served_land_gaul["gaul0_code"] == -1).sum() == 0

    def test_the_code_is_the_stores(self, out: Path) -> None:
        first = json.loads((DEFINITIONS / "land_gaul_pgids.json").read_text())[0]
        served = pd.read_csv(out / "region_land_gaul.csv").set_index("priogrid_id")
        assert served.loc[first, "gaul0_code"] == 2

    def test_the_other_regions_are_unchanged(self, out: Path) -> None:
        for region in ("africa_me_legacy", "africa_me_gaul"):
            assert list(pd.read_csv(out / f"region_{region}.csv").columns) == [
                "priogrid_id",
            ]

    def test_country_is_no_longer_listed_as_derivable(self, out: Path) -> None:
        index = json.loads((out / "index.json").read_text())
        assert "country" not in index["derivable_without_a_file"]
        assert "one_country" in index["choosing_a_region"]

    @pytest.mark.parametrize("which", ["land_gaul cell without a code",
                                       "outside cell with a code"])
    def test_definitions_that_disagree_with_the_store_are_refused(
        self, tmp_path: Path, which: str,
    ) -> None:
        land = json.loads((DEFINITIONS / "land_pgids.json").read_text())
        land_gaul = json.loads((DEFINITIONS / "land_gaul_pgids.json").read_text())
        outside = sorted(set(land) - set(land_gaul))[0]
        cell, code = ((land_gaul[0], -1) if which.startswith("land_gaul")
                      else (outside, 5))
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"},
                    codes={cell: code})
        r = run(tmp_path, store)
        # land_gaul is declared as priogrid_land and gaul_coded, read from the
        # store; the tracked list the frozen package mirrors must agree.
        assert r.returncode == 1
        assert "differ between the tracked land_gaul_pgids.json" in r.stderr
        assert "Traceback" not in r.stderr


class TestAStoreThatCannotBeTrustedIsRefused:
    """Each refusal ends in the script's own message, with nothing published."""

    ATTRS = {"contract_version": "9.9.9", "build_commit": "abc"}

    def _refused(self, tmp_path: Path, store: Path, says: str,
                 definitions: Path = DEFINITIONS) -> None:
        r = run(tmp_path, store, definitions=definitions)
        assert r.returncode == 1, r.stdout
        assert says in r.stderr, r.stderr
        assert "Traceback" not in r.stderr
        out = tmp_path / "out"
        assert not (out / "index.json").exists()
        assert not (out / ".staging").exists()

    def test_a_code_that_is_not_a_whole_number(self, tmp_path: Path) -> None:
        store = tmp_path / "grid.zarr"
        write_store(store, self.ATTRS, codes={5: float("nan")})
        self._refused(tmp_path, store, "not whole numbers")

    def test_a_store_without_the_country_feature(self, tmp_path: Path) -> None:
        import zarr

        store = tmp_path / "grid.zarr"
        write_store(store, self.ATTRS)
        del zarr.open_group(str(store), mode="r+")["gaul0_code"]
        zarr.consolidate_metadata(str(store))
        self._refused(tmp_path, store, "cannot read pgid and gaul0_code")

    def test_an_unlabelled_layout(self, tmp_path: Path) -> None:
        import zarr

        store = tmp_path / "grid.zarr"
        write_store(store, self.ATTRS)
        del zarr.open_group(str(store), mode="r+")["gaul0_code"].attrs[
            "_ARRAY_DIMENSIONS"]
        zarr.consolidate_metadata(str(store))
        self._refused(tmp_path, store, "lays out")

    def test_a_store_of_another_grid(self, tmp_path: Path) -> None:
        import zarr

        store = tmp_path / "grid.zarr"
        write_store(store, self.ATTRS)
        group = zarr.open_group(str(store), mode="r+")
        group["pgid"][:] = group["pgid"][:] + 300000
        self._refused(tmp_path, store, "not in the store's pgid")

    def test_land_gaul_outside_land(self, tmp_path: Path) -> None:
        definitions = tmp_path / "definitions"
        shutil.copytree(DEFINITIONS, definitions)
        land = json.loads((definitions / "land_pgids.json").read_text())
        land_gaul = json.loads((definitions / "land_gaul_pgids.json").read_text())
        (definitions / "land_pgids.json").write_text(
            json.dumps([g for g in land if g != land_gaul[0]]))
        store = tmp_path / "grid.zarr"
        write_store(store, self.ATTRS, definitions=definitions)
        # Declared land_gaul is land and gaul_coded, so a tracked land_gaul
        # cell outside land makes the tracked list disagree with it.
        self._refused(tmp_path, store, "differ between the tracked", definitions)

    def test_a_code_the_country_table_does_not_name(self, tmp_path: Path) -> None:
        first = json.loads((DEFINITIONS / "land_gaul_pgids.json").read_text())[0]
        store = tmp_path / "grid.zarr"
        write_store(store, self.ATTRS, codes={first: 777})
        self._refused(tmp_path, store, "gaul0_countries.csv does not name")

    def test_the_index_counts_the_stores_codes(self, tmp_path: Path) -> None:
        # The count a consumer reads and the count a filter of the file
        # gives come from the same codes: give one more cell code 167.
        land_gaul = json.loads((DEFINITIONS / "land_gaul_pgids.json").read_text())
        store = tmp_path / "grid.zarr"
        write_store(store, self.ATTRS, codes={land_gaul[-1]: 167})
        assert run(tmp_path, store).returncode == 0
        index = json.loads((tmp_path / "out" / "index.json").read_text())
        # The count is over the country table's region (gaul_coded, ADR-057).
        served = pd.read_csv(tmp_path / "out" / "region_gaul_coded.csv")
        n = int((served["gaul0_code"] == 167).sum())
        assert n == 5
        text = json.dumps(index)
        assert f"Western Sahara (code 167, {n} cells in gaul_coded)" in text


class TestTheCountryMonthTable:
    """#679, ADR-057: extensive features summed per country and month over
    the cells of the table's declared region, today gaul_coded. The fixture's
    ged_sb_count is CELL_VALUE on every cell, so a country's sum is that times
    the number of its cells the table counted. The Kuril Islands' cell is
    coded and off land, the kind of cell PRIO-GRID's land leaves out and
    gaul_coded counts."""

    @pytest.fixture
    def out(self, tmp_path: Path) -> Path:
        from reference_support import fixture_codes

        store = tmp_path / "grid.zarr"
        kuril = {c: v for c, v in fixture_codes().items() if v == 249}
        assert kuril
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"},
                    codes=kuril)
        r = run(tmp_path, store)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        return tmp_path / "out"

    def test_it_adds_up_exactly_the_cells_of_its_declared_region(
        self, out: Path,
    ) -> None:
        index = json.loads((out / "index.json").read_text())
        region_name = index["files"]["country_month.csv"]["region"]
        assert region_name == "gaul_coded"
        table = pd.read_csv(out / "country_month.csv")
        region = pd.read_csv(out / f"region_{region_name}.csv")
        cells = region.groupby("gaul0_code").size().astype(float)
        counted = table.set_index("country_id")["ged_sb_count"] / CELL_VALUE
        # A GAUL country with no cell has a row of zeros (ADR-058,
        # amendment of 2026-12-21).
        assert counted.sort_index().to_dict() == cells.reindex(
            counted.index, fill_value=0.0).sort_index().to_dict()
        assert set(counted.index) - set(cells.index) == {999, 9999}

    def test_a_coded_cell_outside_land_is_counted(self, out: Path) -> None:
        # The Kuril Islands' cell is coded and off land in the fixture. Under
        # ADR-055 it was not counted; under ADR-057's gaul_coded it is.
        table = pd.read_csv(out / "country_month.csv")
        assert 249 in set(table["country_id"])
        assert (table["country_id"] != -1).all()

    def test_declaring_land_gaul_gives_the_old_table(
        self, out: Path, tmp_path: Path,
    ) -> None:
        # The setting, not the code, decides the cells a column is summed
        # over: pointing the table at land_gaul leaves the Kuril cell out of
        # the cell sums. The event column does not follow the setting: an
        # event counts for its own country wherever its cell is (ADR-058),
        # so the Kuril Islands keep a row, with an empty cell column.
        from reference_support import CELL_FEATURE, fixture_codes

        definitions = tmp_path / "definitions_land_gaul"
        shutil.copytree(DEFINITIONS, definitions)
        toml = definitions / "regions.toml"
        toml.write_text(toml.read_text().replace(
            'country_month = "gaul_coded"\nadmin1_month = "gaul_coded"',
            'country_month = "land_gaul"\nadmin1_month = "land_gaul"'))
        store = tmp_path / "grid_lg.zarr"
        kuril = {c: v for c, v in fixture_codes().items() if v == 249}
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"},
                    codes=kuril, cell_feature=True)
        result = run(tmp_path, store, definitions=definitions,
                     out=tmp_path / "out_lg")
        assert result.returncode == 0, result.stderr
        table = pd.read_csv(tmp_path / "out_lg" / "country_month.csv")
        region = pd.read_csv(tmp_path / "out_lg" / "region_land_gaul.csv")
        summed = table.set_index("country_id")[CELL_FEATURE] / CELL_VALUE
        cells = region.groupby("gaul0_code").size().astype(float)
        assert summed.dropna().sort_index().to_dict() == cells.to_dict()
        # The Kuril Islands, and the two GAUL countries with no cell at all.
        assert summed[summed.isna()].index.tolist() == [249, 999, 9999]
        assert table.set_index("country_id").loc[249, "ged_sb_count"] == CELL_VALUE
        # The index follows the setting too.
        entry = json.loads((tmp_path / "out_lg" / "index.json").read_text())[
            "files"]["country_month.csv"]
        assert entry["region"] == "land_gaul"
        expected = f"the {len(region):,} cells of region_land_gaul.csv"
        assert expected in entry["describes"]

    def test_its_months_are_on_the_views_scale(self, out: Path) -> None:
        # The fixture's one month is January 2020: (2020 - 1980) * 12 + 1.
        table = pd.read_csv(out / "country_month.csv")
        assert set(table["month_id"]) == {481}

    def test_it_holds_only_the_extensive_features(self, out: Path) -> None:
        table = pd.read_csv(out / "country_month.csv")
        # landarea is static: per month it is not a count.
        assert list(table.columns) == ["month_id", "country_id", "ged_sb_count"]

    def test_the_index_lists_it(self, out: Path) -> None:
        index = json.loads((out / "index.json").read_text())
        entry = index["files"]["country_month.csv"]
        table = pd.read_csv(out / "country_month.csv")
        assert entry["rows"] == len(table)
        assert entry["columns"] == list(table.columns)

    def test_a_store_that_does_not_declare_aggregation_types_is_refused(
        self, tmp_path: Path,
    ) -> None:
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc",
                            "feature_agg_types": None})
        r = run(tmp_path, store)
        assert r.returncode == 1, r.stdout
        assert "does not declare feature_order and feature_agg_types" in r.stderr
        assert not (tmp_path / "out" / "index.json").exists()

    def test_a_store_whose_features_lack_the_country_code_is_refused(
        self, tmp_path: Path,
    ) -> None:
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc",
                            "feature_order": ["ged_sb_count", "landarea"],
                            "feature_agg_types": ["extensive", "static"]})
        r = run(tmp_path, store)
        assert r.returncode == 1, r.stdout
        assert "lacks gaul0_code, gaul1_code or month_id" in r.stderr

    def test_a_failed_sum_publishes_nothing_and_leaves_no_staging(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # Any failure of the table, here an unexpected RuntimeError, must
        # refuse like the declared refusals, with nothing left half-written.
        import sys

        from reference_support import generator

        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        gaul = tmp_path / "gaul"
        write_gaul(gaul)
        out = tmp_path / "out"
        mod = generator()

        def fails(*_a: object, **_k: object) -> None:
            raise RuntimeError("the table could not be written")

        monkeypatch.setattr(mod, "sum_unit_tables", fails)
        monkeypatch.setenv("VIEWS_PIPELINE_LOCK_HELD", "1")
        monkeypatch.setattr(sys, "argv", [
            "export_reference_data.py", "--store", str(store), "--gaul-dir",
            str(gaul), "--definitions-dir", str(DEFINITIONS),
            "--output-dir", str(out)])
        assert mod.main() == 1
        assert not (out / "index.json").exists()
        assert not (out / ".staging").exists()

    def test_a_store_whose_month_ids_are_on_another_scale_is_refused(
        self, tmp_path: Path,
    ) -> None:
        # #680's error: months numbered year * 12 + month. The table's month
        # numbers must be the store's own month_id values.
        import zarr

        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        zarr.open_group(str(store), mode="r+")["month_id"][:] = [2020 * 12 + 1]
        zarr.consolidate_metadata(str(store))
        r = run(tmp_path, store)
        assert r.returncode == 1, r.stdout
        assert "are not its time axis on the VIEWS scale" in r.stderr
        assert not (tmp_path / "out" / "index.json").exists()


def _assert_refused(r, out: Path, says: str) -> None:
    """A refusal: exit 1 with the message, no traceback, nothing published
    and no staging directory left behind."""
    assert r.returncode == 1, r.stdout
    assert says in r.stderr, r.stderr
    assert "Traceback" not in r.stderr, r.stderr
    assert not (out / "index.json").exists()
    assert not (out / ".staging").exists()


class TestTheAdmin1MonthTable:
    """#725: extensive features summed per GAUL admin-1 unit and month over
    the country table's cells, nesting into it (ADR-040, Invariant 2). In the
    fixtures every unit is its country's code times ten, except one cell of
    country 2, which carries a negative code as the Azores do (ADR-043)."""

    @pytest.fixture
    def out(self, tmp_path: Path) -> Path:
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        r = run(tmp_path, store)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        return tmp_path / "out"

    def test_each_unit_adds_up_exactly_its_cells(self, out: Path) -> None:
        from reference_support import admin1_of, azores_cell

        table = pd.read_parquet(out / "admin1_month.parquet")
        region = pd.read_csv(out / "region_gaul_coded.csv")
        azores = azores_cell()
        units = [admin1_of(g, c, azores) for g, c in
                 zip(region["priogrid_id"], region["gaul0_code"], strict=True)]
        cells = pd.Series(units).value_counts().astype(float).sort_index()
        counted = table.set_index("gaul1_code")["ged_sb_count"] / CELL_VALUE
        # A GAUL unit with no cell has a row of zeros (ADR-058, amendment of
        # 2026-12-21).
        assert counted.sort_index().to_dict() == cells.reindex(
            counted.index, fill_value=0.0).sort_index().to_dict()

    def test_its_columns_are_the_keys_then_the_extensive_features(
        self, out: Path,
    ) -> None:
        table = pd.read_parquet(out / "admin1_month.parquet")
        assert list(table.columns) == [
            "month_id", "gaul1_code", "gaul0_code", "ged_sb_count"]
        for key in ("month_id", "gaul1_code", "gaul0_code"):
            assert table[key].dtype == "int64", key
        assert set(table["month_id"]) == {481}

    def test_the_negative_codes_of_the_azores_are_kept(self, out: Path) -> None:
        from reference_support import AZORES_ADMIN1

        table = pd.read_parquet(out / "admin1_month.parquet")
        row = table[table["gaul1_code"] == AZORES_ADMIN1]
        assert len(row) == 1
        assert row["gaul0_code"].item() == 2
        assert row["ged_sb_count"].item() == CELL_VALUE

    def test_it_sums_to_the_country_table(self, out: Path) -> None:
        admin1 = pd.read_parquet(out / "admin1_month.parquet")
        country = pd.read_csv(out / "country_month.csv")
        summed = admin1.groupby(["month_id", "gaul0_code"])["ged_sb_count"].sum()
        expected = country.set_index(["month_id", "country_id"])["ged_sb_count"]
        assert summed.to_dict() == expected.to_dict()
        # Not vacuous: country 2 has two admin-1 units.
        assert (admin1["gaul0_code"] == 2).sum() == 2

    def test_the_index_describes_it(self, out: Path) -> None:
        from reference_support import ADMIN1_WITHOUT_CELLS

        index = json.loads((out / "index.json").read_text())
        entry = index["files"]["admin1_month.parquet"]
        table = pd.read_parquet(out / "admin1_month.parquet")
        assert entry["rows"] == len(table)
        assert entry["columns"] == list(table.columns)
        assert entry["region"] == index["files"]["country_month.csv"]["region"]
        assert "Parquet" in entry["format"]
        # GAUL's unit list holds every unit with a cell plus two that win no
        # cell anywhere, one of them negative. Both have rows (ADR-058,
        # amendment of 2026-12-21).
        assert entry["units_without_cells"]["count"] == 2
        assert set(ADMIN1_WITHOUT_CELLS) <= set(table["gaul1_code"])
        assert index["files"]["region_gaul_coded.csv"]["added_up_by"] == [
            "admin1_month.parquet", "country_month.csv"]

    def test_a_unit_in_two_countries_is_refused(self, tmp_path: Path) -> None:
        # Give one admin-1 unit cells in two countries: its total would
        # belong to no single country row.
        import zarr

        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        group = zarr.open_group(str(store), mode="r+")
        admin1 = group["gaul1_code"][:]
        admin1[admin1 == 20] = 10
        group["gaul1_code"][:] = admin1
        zarr.consolidate_metadata(str(store))
        r = run(tmp_path, store)
        _assert_refused(r, tmp_path / "out", "have cells in more than one country")

    def test_an_unnamed_negative_admin1_code_is_refused(
        self, tmp_path: Path,
    ) -> None:
        # Negative codes are units, so they are checked like any other.
        import zarr
        from reference_support import AZORES_ADMIN1

        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        group = zarr.open_group(str(store), mode="r+")
        admin1 = group["gaul1_code"][:]
        admin1[admin1 == AZORES_ADMIN1] = AZORES_ADMIN1 - 1
        group["gaul1_code"][:] = admin1
        zarr.consolidate_metadata(str(store))
        r = run(tmp_path, store)
        _assert_refused(r, tmp_path / "out", "gaul1_admin1.csv does not name")

    def test_each_feature_is_summed_on_its_own_and_zero_units_are_kept(
        self, tmp_path: Path,
    ) -> None:
        # Two extensive features that differ cell by cell, and one unit
        # (country 1's, code 10) that is zero in both: each feature's sum
        # per unit must be its own, and the zero unit must keep its row.
        import numpy as np
        import zarr

        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        group = zarr.open_group(str(store), mode="r+")
        admin1 = group["gaul1_code"][:]
        pgid = group["pgid"][:]
        ged = np.where(admin1 == 10, 0.0, 0.25).astype(np.float32)
        acled = np.where(admin1 == 10, 0.0, (pgid % 7)[None]).astype(np.float32)
        group["ged_sb_count"][:] = ged
        array = group.array("acled_count", acled, fill_value=np.nan)
        array.attrs["_ARRAY_DIMENSIONS"] = ["time", "lat", "lon"]
        group.attrs.update({
            "feature_order": ["ged_sb_count", "acled_count", "landarea",
                              "gaul0_code", "gaul1_code"],
            "feature_agg_types": ["extensive", "extensive", "static",
                                  "static", "static"]})
        zarr.consolidate_metadata(str(store))
        r = run(tmp_path, store)
        assert r.returncode == 0, r.stderr
        table = pd.read_parquet(tmp_path / "out" / "admin1_month.parquet")
        region = pd.read_csv(tmp_path / "out" / "region_gaul_coded.csv")
        cells = region["priogrid_id"].to_numpy() - 1
        expected = pd.DataFrame({
            "gaul1_code": admin1.ravel()[cells].astype(int),
            "ged_sb_count": ged.ravel()[cells].astype(np.float64),
            "acled_count": acled.ravel()[cells].astype(np.float64),
        }).groupby("gaul1_code").sum()
        got = table.set_index("gaul1_code")[["ged_sb_count", "acled_count"]]
        pd.testing.assert_frame_equal(
            got.loc[expected.index].sort_index().astype(np.float64), expected,
            check_names=False)
        assert (got.loc[10] == 0).all()
        # The GAUL units with no cell are kept too, with zeros.
        assert (got.drop(index=expected.index) == 0).all().all()

    def test_an_unnamed_admin1_code_is_refused(self, tmp_path: Path) -> None:
        import zarr

        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        group = zarr.open_group(str(store), mode="r+")
        admin1 = group["gaul1_code"][:]
        admin1[admin1 == 20] = 21
        group["gaul1_code"][:] = admin1
        zarr.consolidate_metadata(str(store))
        r = run(tmp_path, store)
        _assert_refused(r, tmp_path / "out", "gaul1_admin1.csv does not name")

    def test_a_missing_gaul_unit_list_is_refused(self, tmp_path: Path) -> None:
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        gaul = tmp_path / "gaul"
        write_gaul(gaul)
        shutil.rmtree(gaul / "shapefiles")
        r = run(tmp_path, store, gaul=gaul)
        _assert_refused(r, tmp_path / "out", "expected one GAUL_2024_L1.dbf")
        assert "--force" in r.stderr

    def test_the_gaul_unit_list_is_found_wherever_the_zip_put_it(
        self, tmp_path: Path,
    ) -> None:
        # The harvester unpacks FAO's zip as it comes; the list is found by
        # name, as the harvester finds its shapefiles.
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        gaul = tmp_path / "gaul"
        write_gaul(gaul)
        shapefiles = gaul / "shapefiles"
        (shapefiles / "deeper").mkdir()
        (shapefiles / "GAUL_2024_L1").rename(shapefiles / "deeper" / "other_layout")
        r = run(tmp_path, store, gaul=gaul)
        assert r.returncode == 0, r.stderr

    def test_an_unreadable_gaul_unit_list_is_refused(self, tmp_path: Path) -> None:
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        gaul = tmp_path / "gaul"
        write_gaul(gaul)
        (gaul / "shapefiles" / "GAUL_2024_L1" / "GAUL_2024_L1.dbf").write_bytes(b"x")
        r = run(tmp_path, store, gaul=gaul)
        _assert_refused(r, tmp_path / "out", "cannot read GAUL's admin-1 units")

    @pytest.mark.parametrize("value", ["", "inf"])
    def test_a_unit_list_with_a_code_that_is_not_a_number_is_refused(
        self, tmp_path: Path, value: str,
    ) -> None:
        import shapefile

        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        gaul = tmp_path / "gaul"
        write_gaul(gaul)
        dbf = gaul / "shapefiles" / "GAUL_2024_L1" / "GAUL_2024_L1.dbf"
        with shapefile.Writer(dbf=str(dbf)) as w:
            w.field("gaul1_code", "C", 10)
            w.record("10")
            w.record(value)
        r = run(tmp_path, store, gaul=gaul)
        _assert_refused(r, tmp_path / "out", "cannot read GAUL's admin-1 units")

    def test_a_store_that_does_not_declare_gaul1_code_is_refused(
        self, tmp_path: Path,
    ) -> None:
        # The array is there; the declaration is not.
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc",
                            "feature_order": ["ged_sb_count", "landarea", "gaul0_code"],
                            "feature_agg_types": ["extensive", "static", "static"]})
        r = run(tmp_path, store)
        _assert_refused(r, tmp_path / "out", "lacks gaul0_code, gaul1_code or month_id")

    def test_the_file_carries_the_stores_identity(self, out: Path) -> None:
        import pyarrow.parquet as pq

        meta = pq.read_schema(out / "admin1_month.parquet").metadata
        assert meta[b"build_commit"] == b"abc"
        assert meta[b"contract_version"] == b"9.9.9"

    def test_the_export_runs_the_nesting_check(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        # Tables that do not nest, handed to main(): it must refuse them,
        # not only the check when called directly.
        import sys

        from reference_support import generator

        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        gaul = tmp_path / "gaul"
        write_gaul(gaul)
        out = tmp_path / "out"
        mod = generator()
        real = mod.sum_unit_tables

        def off_by_one(*a: object, **k: object) -> object:
            tables = real(*a, **k)
            tables.admin1.loc[0, "ged_sb_count"] += 1
            return tables

        monkeypatch.setattr(mod, "sum_unit_tables", off_by_one)
        monkeypatch.setenv("VIEWS_PIPELINE_LOCK_HELD", "1")
        events = tmp_path / "unit_month.parquet"
        write_event_table(events, *label_sums(store))
        monkeypatch.setattr(sys, "argv", [
            "export_reference_data.py", "--store", str(store), "--gaul-dir",
            str(gaul), "--definitions-dir", str(DEFINITIONS),
            "--ucdp-units", str(events), "--output-dir", str(out)])
        assert mod.main() == 1
        assert "beyond float32 rounding" in capsys.readouterr().err
        assert not (out / "index.json").exists()
        assert not (out / ".staging").exists()

    def test_tables_on_different_regions_are_refused(self, tmp_path: Path) -> None:
        definitions = tmp_path / "definitions"
        shutil.copytree(DEFINITIONS, definitions)
        toml = definitions / "regions.toml"
        toml.write_text(toml.read_text().replace(
            'admin1_month = "gaul_coded"', 'admin1_month = "land_gaul"'))
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        r = run(tmp_path, store, definitions=definitions)
        _assert_refused(r, tmp_path / "out", "they must name the same region")


class TestCountryValues:
    """#727: V-Dem and SHDI beside the sums in the country table. V-Dem is
    the value a country's cells share on the grid (the fixtures broadcast
    code / 100); SHDI is GDL's national row, joined through ISO3."""

    ATTRS = {"contract_version": "9.9.9", "build_commit": "abc"}

    @pytest.fixture
    def out(self, tmp_path: Path) -> Path:
        store = tmp_path / "grid.zarr"
        write_store(store, self.ATTRS, country_values=True)
        r = run(tmp_path, store)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        return tmp_path / "out"

    def test_vdem_is_the_value_every_cell_of_the_country_holds(
        self, out: Path,
    ) -> None:
        table = pd.read_csv(out / "country_month.csv")
        got = table.set_index("country_id")["vdem_v2x_polyarchy"]
        # A GAUL country with no cell has a row and no V-Dem value, which is
        # read from cells (ADR-058, amendment of 2026-12-21).
        with_cells = set(pd.read_csv(out / "region_gaul_coded.csv")["gaul0_code"])
        assert got[~got.index.isin(with_cells)].isna().all()
        for code, value in got[got.index.isin(with_cells)].items():
            assert value == pytest.approx(code / 100, rel=1e-6), code

    def test_shdi_is_gdls_national_value(self, out: Path) -> None:
        from reference_support import NATIONAL_SHDI

        table = pd.read_csv(out / "country_month.csv").set_index("country_id")
        assert table.loc[1, "shdi_shdi"] == pytest.approx(NATIONAL_SHDI)
        # Country 2 has no national row: empty, not the grid's value.
        assert pd.isna(table.loc[2, "shdi_shdi"])

    def test_the_sums_are_unchanged(self, out: Path) -> None:
        # The new columns sit beside the sums and do not disturb them.
        table = pd.read_csv(out / "country_month.csv")
        assert list(table.columns[:3]) == ["month_id", "country_id", "ged_sb_count"]
        admin1 = pd.read_parquet(out / "admin1_month.parquet")
        assert "vdem_v2x_polyarchy" not in admin1.columns

    def test_the_index_discloses_what_cannot_be_held(self, out: Path) -> None:
        index = json.loads((out / "index.json").read_text())
        values = index["country_values"]
        # The Gambia has no cells; East Germany has none either, but ends
        # before the store's first month, so it is not a loss.
        assert values["vdem"]["units_without_cells"]["units"] == ["GMB"]
        assert "Beta" in values["shdi"]["countries_without_values"]
        assert "Alpha" not in values["shdi"]["countries_without_values"]
        types = index["files"]["country_month.csv"]["agg_types"]
        assert types == {"ged_sb_count": "extensive",
                         "vdem_v2x_polyarchy": "intensive",
                         "shdi_shdi": "intensive"}

    def test_the_index_discloses_the_vdem_hold(self, out: Path) -> None:
        # #740: the held months and the error of holding, as the store
        # declares them, with how to refuse them.
        from reference_support import VDEM_HOLD

        held = json.loads((out / "index.json").read_text())[
            "country_values"]["vdem"]["held"]
        assert held["backtest"] == VDEM_HOLD["backtest"]
        assert held["max_months"] == 12
        assert "vdem_age_months" in held["meaning"]

    def test_a_store_that_does_not_say_how_vdem_was_held_is_refused(
        self, tmp_path: Path,
    ) -> None:
        store = tmp_path / "grid.zarr"
        write_store(store, self.ATTRS | {"vdem_viewpoint": {}},
                    country_values=True)
        r = run(tmp_path, store)
        assert r.returncode != 0
        assert "vdem_viewpoint.hold" in r.stdout + r.stderr

    def test_a_country_whose_cells_disagree_on_vdem_is_refused(
        self, tmp_path: Path,
    ) -> None:
        import zarr

        store = tmp_path / "grid.zarr"
        write_store(store, self.ATTRS, country_values=True)
        group = zarr.open_group(str(store), mode="r+")
        vdem = group["vdem_v2x_polyarchy"][:]
        codes = group["gaul0_code"][:]
        first = tuple(np.argwhere(codes == 1)[0])
        vdem[first] = 0.99
        group["vdem_v2x_polyarchy"][:] = vdem
        zarr.consolidate_metadata(str(store))
        r = run(tmp_path, store)
        _assert_refused(r, tmp_path / "out", "differ between a country's cells")

    def test_a_country_with_vdem_in_only_some_cells_is_refused(
        self, tmp_path: Path,
    ) -> None:
        import zarr

        store = tmp_path / "grid.zarr"
        write_store(store, self.ATTRS, country_values=True)
        group = zarr.open_group(str(store), mode="r+")
        vdem = group["vdem_v2x_polyarchy"][:]
        codes = group["gaul0_code"][:]
        vdem[tuple(np.argwhere(codes == 1)[0])] = np.nan
        group["vdem_v2x_polyarchy"][:] = vdem
        zarr.consolidate_metadata(str(store))
        r = run(tmp_path, store)
        _assert_refused(r, tmp_path / "out", "differ between a country's cells")

    def test_an_shdi_harvest_from_another_release_is_refused(
        self, tmp_path: Path,
    ) -> None:
        # The store's SHDI ends in 2019; the harvest on disk ends in 2020:
        # it is not the one the grid was built from.
        store = tmp_path / "grid.zarr"
        write_store(store, {**self.ATTRS, "last_valid_month_ids": {
            "last_valid_vdem_month_id": 481, "last_valid_shdi_month_id": 480}},
            country_values=True)
        r = run(tmp_path, store)
        _assert_refused(r, tmp_path / "out", "not the one the grid was built from")

    def test_the_gap_lists_follow_the_last_valid_month(self, tmp_path: Path) -> None:
        # Months 481-484; V-Dem valid to 483. Country 1 has every month,
        # country 2 only 483, country 3 none; month 484 is past V-Dem's end
        # and counts as no gap.
        from reference_support import generator

        table = pd.DataFrame({
            "month_id": [481, 482, 483, 484] * 3,
            "country_id": [1] * 4 + [2] * 4 + [3] * 4,
            "v": [1, 1, 1, np.nan, np.nan, np.nan, 2, np.nan] + [np.nan] * 4,
        })
        countries = pd.DataFrame({"gaul0_code": [1, 2, 3],
                                  "gaul0_name": ["Alpha", "Beta", "Gamma"],
                                  "iso3": ["X01", "X02", "X03"]})
        vdem = tmp_path / "vdem.parquet"
        pd.DataFrame({"country_text_id": ["X01"], "year": [2020]}).to_parquet(vdem)
        from reference_support import VDEM_HOLD

        out = generator().describe_country_values(
            table, countries, ["v"], [], {"last_valid_month_ids": {
                "last_valid_vdem_month_id": 483},
                "vdem_viewpoint": {"hold": VDEM_HOLD}}, vdem)["vdem"]
        assert out["countries_without_values"] == ["Gamma"]
        assert out["countries_with_gaps"] == {"Beta": 2}

    def test_the_age_does_not_count_as_a_vdem_value(
        self, tmp_path: Path,
    ) -> None:
        # #740: the age is 0 on every observed row, values or not. A month
        # whose indices are all missing is still a gap.
        from reference_support import VDEM_HOLD, generator

        table = pd.DataFrame({
            "month_id": [481, 482], "country_id": [1, 1],
            "v": [1.0, np.nan], "vdem_age_months": [0.0, 0.0],
        })
        countries = pd.DataFrame({"gaul0_code": [1], "gaul0_name": ["Alpha"],
                                  "iso3": ["X01"]})
        vdem = tmp_path / "vdem.parquet"
        pd.DataFrame({"country_text_id": ["X01"], "year": [2020]}).to_parquet(vdem)
        out = generator().describe_country_values(
            table, countries, ["v", "vdem_age_months"], [], {
                "last_valid_month_ids": {"last_valid_vdem_month_id": 482},
                "vdem_viewpoint": {"hold": VDEM_HOLD}}, vdem)["vdem"]
        assert out["countries_with_gaps"] == {"Alpha": 1}

    def test_an_shdi_harvest_without_national_rows_is_refused(
        self, tmp_path: Path,
    ) -> None:
        from reference_support import write_harvests

        store = tmp_path / "grid.zarr"
        write_store(store, self.ATTRS, country_values=True)
        write_harvests(tmp_path, national=False)
        r = run(tmp_path, store)
        _assert_refused(r, tmp_path / "out", "has no National rows")


class TestTheNestingCheck:
    """The guard itself, on tables built by hand: it must go red when the
    table is incomplete or one value is wrong by more than the tolerance,
    and stay green on one float32 rounding step."""

    UNITS = {-3730, 20, 10}

    @staticmethod
    def _tables() -> tuple[pd.DataFrame, pd.DataFrame]:
        import numpy as np

        admin1 = pd.DataFrame({
            "month_id": [481, 481, 481], "gaul1_code": [-3730, 10, 20],
            "gaul0_code": [2, 1, 2],
            "x": np.array([0.1, 3.0, 1e8], dtype=np.float32)})
        country = pd.DataFrame({
            "month_id": [481, 481], "country_id": [1, 2],
            "x": np.array([3.0, np.float32(0.1) + np.float32(1e8)],
                          dtype=np.float32)})
        return admin1, country

    @staticmethod
    def _check(admin1: pd.DataFrame, country: pd.DataFrame,
               units: set[int] | None = None) -> None:
        from reference_support import generator

        generator().check_admin1_nests(
            admin1, country, TestTheNestingCheck.UNITS if units is None else units)

    @staticmethod
    def _step(value: float, steps: int) -> object:
        # ``value`` moved by ``steps`` float32 steps.
        import numpy as np

        out = np.float32(value)
        for _ in range(abs(steps)):
            out = np.nextafter(out, np.float32(np.inf if steps > 0 else -np.inf))
        return out

    def test_tables_that_nest_pass(self) -> None:
        self._check(*self._tables())

    def test_one_float32_step_of_rounding_passes(self) -> None:
        # Real sums regrouped round differently by about one float32 step
        # (1.1e-7 relative). The tolerance must accept it: with none, the
        # monthly export would publish nothing.
        admin1, country = self._tables()
        country.loc[1, "x"] = self._step(country.loc[1, "x"], 1)
        self._check(admin1, country)

    def test_an_error_of_two_in_a_million_is_refused(self) -> None:
        # Twenty float32 steps of 1e8 is 1.2e-6 relative: above the
        # tolerance, so a loosened tolerance goes red here.
        admin1, country = self._tables()
        country.loc[1, "x"] = self._step(country.loc[1, "x"], 20)
        with pytest.raises(ValueError, match="month 481, country 2, x"):
            self._check(admin1, country)

    def test_one_wrong_value_is_refused(self) -> None:
        admin1, country = self._tables()
        admin1.loc[1, "x"] = 4.0
        with pytest.raises(ValueError, match="month 481, country 1, x"):
            self._check(admin1, country)

    def test_a_missing_country_row_is_refused(self) -> None:
        admin1, country = self._tables()
        admin1 = admin1[admin1["gaul0_code"] == 2]
        with pytest.raises(ValueError, match="has 2 rows"):
            self._check(admin1, country)
        with pytest.raises(ValueError, match="in only one of"):
            self._check(admin1, country, units={-3730, 20})

    def test_a_dropped_zero_unit_is_refused(self) -> None:
        # A unit whose values are all zero changes no sum; only the row
        # count catches its loss.
        admin1, country = self._tables()
        admin1.loc[0, "x"] = 0.0
        country.loc[1, "x"] = 1e8
        self._check(admin1, country)
        with pytest.raises(ValueError, match="has 2 rows"):
            self._check(admin1.drop(index=0), country)

    def test_a_repeated_row_is_refused(self) -> None:
        admin1, country = self._tables()
        with pytest.raises(ValueError, match="has 4 rows"):
            self._check(pd.concat([admin1, admin1.iloc[[1]]]), country)

    def test_a_wrong_value_in_a_second_feature_is_refused(self) -> None:
        admin1, country = self._tables()
        admin1["y"] = admin1["x"]
        country["y"] = country["x"]
        admin1.loc[1, "y"] = 4.0
        with pytest.raises(ValueError, match="month 481, country 1, y"):
            self._check(admin1, country)

    def test_a_different_feature_list_is_refused(self) -> None:
        admin1, country = self._tables()
        with pytest.raises(ValueError, match="has features"):
            self._check(admin1.rename(columns={"x": "y"}), country)


class TestTheMonthScaleCheck:
    """The tables number months by the store's month_id, so it must be on scale."""

    def test_every_month_is_checked_not_only_the_first(self) -> None:
        import numpy as np
        from reference_support import generator

        check = generator().check_month_ids_on_views_scale
        times = np.array(["2020-01", "2020-02"], dtype="datetime64[M]")
        check(times, [481, 482])
        with pytest.raises(ValueError, match="2020-02: stored 24242, expected 482"):
            check(times, [481, 2020 * 12 + 2])


class TestTheMonthlyRun:

    def test_it_generates_the_set_from_the_store_it_just_exported(self) -> None:
        pipeline = (ROOT / "scripts" / "refresh_pipeline.sh").read_text()
        export = pipeline.index("scripts/export_zarr.py")
        reference = pipeline.index("scripts/export_reference_data.py")
        health = pipeline.index("scripts/check_health.py")
        assert export < reference < health
        call = pipeline[reference:pipeline.index("\necho", reference)]
        assert "--store data/assembled/grid.zarr" in call
        assert "--output-dir" in call


class TestTheDeclaredCellSets:
    """ADR-057: every served region and table cell set comes from regions.toml."""

    @pytest.fixture
    def run_out(self, tmp_path: Path) -> tuple[Path, Path]:
        """The store and the published set made from it."""
        from reference_support import fixture_codes

        store = tmp_path / "grid.zarr"
        kuril = {c: v for c, v in fixture_codes().items() if v == 249}
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"},
                    codes=kuril)
        r = run(tmp_path, store)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        return store, tmp_path / "out"

    @pytest.fixture
    def out(self, run_out: tuple[Path, Path]) -> Path:
        return run_out[1]

    def test_every_served_region_equals_its_declared_definition(
        self, run_out: tuple[Path, Path],
    ) -> None:
        import numpy as np
        import zarr

        store, out = run_out
        group = zarr.open_consolidated(str(store), mode="r")
        codes = dict(zip(group["pgid"][:].ravel().tolist(),
                         group["gaul0_code"][0].ravel().astype(int).tolist(),
                         strict=True))
        priogrid_land = set(json.loads((DEFINITIONS / "land_pgids.json").read_text()))
        gaul_coded = {g for g, c in codes.items() if c != -1}
        expected = {
            "land": priogrid_land,
            "land_gaul": priogrid_land & gaul_coded,
            "gaul_coded": gaul_coded,
            "africa_me_legacy": set(json.loads(
                (DEFINITIONS / "africa_me_legacy_pgids.json").read_text())),
            "africa_me_gaul": set(json.loads(
                (DEFINITIONS / "africa_me_gaul_pgids.json").read_text())),
        }
        for region, cells in expected.items():
            served = pd.read_csv(out / f"region_{region}.csv")["priogrid_id"]
            assert set(served) == cells, region
            assert np.array_equal(served.to_numpy(), np.sort(served.to_numpy()))

    def test_gaul_coded_carries_the_country_code(self, out: Path) -> None:
        served = pd.read_csv(out / "region_gaul_coded.csv")
        assert list(served.columns) == ["priogrid_id", "gaul0_code"]
        assert (served["gaul0_code"] != -1).all()

    def test_the_index_publishes_every_definition(self, out: Path) -> None:
        index = json.loads((out / "index.json").read_text())
        declared = index["declared_cell_sets"]
        assert declared["regions"] == {
            "land": "priogrid_land",
            "land_gaul": "priogrid_land and gaul_coded",
            "gaul_coded": "gaul_coded",
            "africa_me_legacy": "the tracked cell list africa_me_legacy_pgids.json",
            "africa_me_gaul": "the tracked cell list africa_me_gaul_pgids.json",
        }
        assert declared["tables"] == {
            "country_month": "gaul_coded", "admin1_month": "gaul_coded"}
        assert set(declared["base_sets"]) == {"priogrid_land", "gaul_coded"}
        files = index["files"]
        for region, definition in declared["regions"].items():
            assert files[f"region_{region}.csv"]["definition"] == definition
        assert files["region_gaul_coded.csv"]["added_up_by"] == [
            "admin1_month.parquet", "country_month.csv"]
        assert files["region_land_gaul.csv"]["added_up_by"] == []
        # The base-set texts are the file's own; list regions carry no code.
        import tomllib

        toml = tomllib.loads((DEFINITIONS / "regions.toml").read_text())
        assert declared["base_sets"] == {
            name: base["describes"] for name, base in toml["base_sets"].items()
        }
        for region in ("africa_me_legacy", "africa_me_gaul"):
            assert files[f"region_{region}.csv"]["columns"] == ["priogrid_id"]
        for region in ("land", "land_gaul", "gaul_coded"):
            assert files[f"region_{region}.csv"]["columns"] == [
                "priogrid_id", "gaul0_code"]

    def test_the_prose_follows_the_declared_table_region(self, out: Path) -> None:
        index = json.loads((out / "index.json").read_text())
        guide = index["choosing_a_region"]
        assert "region_gaul_coded.csv" in guide["one_country"]
        assert "region_gaul_coded.csv" in guide["one_macro_region"]
        table = index["files"]["country_month.csv"]
        assert table["region"] == "gaul_coded"
        assert "region_gaul_coded.csv" in table["describes"]


class TestTheDeclarationIsChecked:
    """A malformed regions.toml is refused before anything is written."""

    @staticmethod
    def _read(tmp_path: Path, text: str):
        from reference_support import generator

        definitions = tmp_path / "defs"
        shutil.copytree(DEFINITIONS, definitions)
        (definitions / "regions.toml").write_text(text)
        return generator().read_definitions(definitions)

    @staticmethod
    def _today() -> str:
        return (DEFINITIONS / "regions.toml").read_text()

    def test_todays_file_is_accepted(self, tmp_path: Path) -> None:
        defs = self._read(tmp_path, self._today())
        assert defs.tables["country_month"] == "gaul_coded"
        assert list(defs.regions)[:3] == ["land", "land_gaul", "gaul_coded"]

    @pytest.mark.parametrize(("old", "new", "message"), [
        ('country_month = "gaul_coded"', 'country_month = "atlantis"',
         "not a declared region"),
        ('country_month = "gaul_coded"', 'country_month = "priogrid_land"',
         "never a base set"),
        ('land_gaul = "priogrid_land and gaul_coded"',
         'land_gaul = "priogrid_land and gaul_coded or priogrid_land"',
         "never both"),
        ('land_gaul = "priogrid_land and gaul_coded"',
         'land_gaul = "priogrid_land and"', "never both"),
        ('land_gaul = "priogrid_land and gaul_coded"',
         'land_gaul = "priogrid_land and cshapes"', "not base sets"),
        ('store_feature = "gaul0_code"', 'store_feature = "gaul1_code"',
         "only ['gaul0_code'] are supported"),
        ('[tables]\ncountry_month = "gaul_coded"', '[tables]', "declares no region"),
        ('[tables]', '[colours]\nred = 1\n\n[tables]',
         "exactly the tables base_sets, regions and tables"),
        ('gaul_coded = "gaul_coded"', 'gaul_coded = "priogrid_land"',
         "shares a base set's name"),
        ('country_month = "gaul_coded"',
         'country_month = "gaul_coded"\nadmin9_month = "land"',
         "which this exporter does not write"),
        ('land = "priogrid_land"\n', '', "does not declare the region(s) ['land']"),
        ('describes = "every cell whose gaul0_code',
         'about = "every cell whose gaul0_code', "plus describes"),
        ('land = "priogrid_land"', 'land = 3', "must be an expression"),
        ('land_gaul = "priogrid_land and gaul_coded"',
         'land_gaul = "priogrid_land AND gaul_coded"', "land_gaul"),
        ('land_gaul = "priogrid_land and gaul_coded"',
         'land_gaul = "priogrid_land xor gaul_coded"', "never both"),
        ('cells = "land_pgids.json"',
         'cells = "land_pgids.json"\nstore_feature = "gaul0_code"', "exactly one of"),
        ('cells = "land_pgids.json"\n', '', "exactly one of"),
        ('{ cells = "africa_me_gaul_pgids.json" }',
         '{ cells = "africa_me_gaul_pgids.json", mask = "x" }',
         "must be an expression or"),
        ('land_gaul = "priogrid_land and gaul_coded"',
         'land_gaul = { cells = "land_gaul_pgids.json" }',
         "must be written from base sets"),
        ('country_month = "gaul_coded"', 'country_month = ["gaul_coded"]',
         "not a declared region"),
        ('cells = "land_pgids.json"', 'cells = ["land_pgids.json"]', "each a string"),
        ('describes = "every cell whose gaul0_code',
         'describes = 2026-12-07\nabout = "every cell whose gaul0_code',
         "each a string"),
    ])
    def test_a_malformed_declaration_is_refused(
        self, tmp_path: Path, old: str, new: str, message: str,
    ) -> None:
        text = self._today()
        assert old in text
        import re

        with pytest.raises(ValueError, match=re.escape(message)):
            self._read(tmp_path, text.replace(old, new))

    def test_a_missing_file_is_refused_with_its_path(self, tmp_path: Path) -> None:
        from reference_support import generator

        with pytest.raises(ValueError, match="cannot read the declared cell sets"):
            generator().read_definitions(tmp_path)


class TestResolvingRegions:
    """resolve_regions on its own: the set algebra and the no-unit rule."""

    @staticmethod
    def _definitions(regions: dict):
        from reference_support import generator

        mod = generator()
        bases = {
            "a": {"cells": "a.json", "describes": "a"},
            "b": {"cells": "b.json", "describes": "b"},
            "coded": {"store_feature": "gaul0_code", "describes": "coded"},
        }
        return mod, mod.Definitions(bases, regions, {"country_month": "x"})

    def test_three_sets_joined_by_one_operator_use_every_set(
        self, tmp_path: Path,
    ) -> None:
        (tmp_path / "a.json").write_text("[1, 2]")
        (tmp_path / "b.json").write_text("[3]")
        mod, defs = self._definitions({"x": "a or b or coded"})
        cells = mod.resolve_regions(
            defs, tmp_path, {"gaul0_code": {1: -1, 2: -1, 3: -1, 4: 7}})
        assert cells["x"] == [1, 2, 3, 4]

    def test_every_code_but_minus_one_is_coded(self, tmp_path: Path) -> None:
        # 0 and other negative codes are units (the Azores, ADR-043).
        (tmp_path / "a.json").write_text("[]")
        (tmp_path / "b.json").write_text("[]")
        mod, defs = self._definitions({"x": "coded"})
        cells = mod.resolve_regions(
            defs, tmp_path, {"gaul0_code": {1: -1, 2: 0, 3: -3727, 4: 5}})
        assert cells["x"] == [2, 3, 4]

    def test_a_base_set_reads_the_feature_it_names(self, tmp_path: Path) -> None:
        from reference_support import generator

        mod = generator()
        bases = {"g1": {"store_feature": "gaul1_code", "describes": "x"}}
        defs = mod.Definitions(bases, {"x": "g1"}, {"country_month": "x"})
        cells = mod.resolve_regions(defs, tmp_path, {
            "gaul0_code": {1: 5, 2: 5, 3: -1},
            "gaul1_code": {1: -1, 2: 9, 3: 9},
        })
        assert cells["x"] == [2, 3]

    def test_an_unknown_operator_is_never_a_union(self, tmp_path: Path) -> None:
        (tmp_path / "a.json").write_text("[1]")
        (tmp_path / "b.json").write_text("[2]")
        mod, defs = self._definitions({"x": "a AND b"})
        with pytest.raises(ValueError, match="unknown operator 'AND'"):
            mod.resolve_regions(defs, tmp_path, {"gaul0_code": {1: 5, 2: 5}})


class TestEveryCountedCodeIsNamed:
    def test_an_unnamed_code_outside_land_is_refused(self, tmp_path: Path) -> None:
        # A cell outside land with a code GAUL's table does not name: the
        # country table would count it, so the check covers it (#723).
        land = set(json.loads((DEFINITIONS / "land_pgids.json").read_text()))
        outside = next(g for g in range(1, 259_201) if g not in land)
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"},
                    codes={outside: 777})
        r = run(tmp_path, store)
        assert r.returncode == 1, r.stdout
        assert "gaul0_countries.csv does not name" in r.stderr


class TestServedFilesFollowTheDeclaration:
    """Runs of the exporter under declarations other than today's."""

    @staticmethod
    def _definitions(tmp_path: Path, edit) -> Path:
        definitions = tmp_path / "defs"
        shutil.copytree(DEFINITIONS, definitions)
        toml = definitions / "regions.toml"
        toml.write_text(edit(toml.read_text()))
        return definitions

    def test_a_region_no_longer_declared_is_no_longer_served(
        self, tmp_path: Path,
    ) -> None:
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        out = tmp_path / "served"
        with_extra = self._definitions(tmp_path, lambda t: t.replace(
            "[tables]", 'extra = "priogrid_land"\n\n[tables]'))
        assert run(tmp_path, store, definitions=with_extra, out=out).returncode == 0
        assert (out / "region_extra.csv").exists()
        assert run(tmp_path, store, out=out).returncode == 0
        assert not (out / "region_extra.csv").exists()

    def test_an_unnamed_code_in_any_served_file_is_refused(
        self, tmp_path: Path,
    ) -> None:
        # The table on land_gaul; the unnamed code sits on a cell only
        # region_gaul_coded.csv serves. It must still be refused.
        land = set(json.loads((DEFINITIONS / "land_pgids.json").read_text()))
        outside = next(g for g in range(1, 259_201) if g not in land)
        definitions = self._definitions(tmp_path, lambda t: t.replace(
            'country_month = "gaul_coded"\nadmin1_month = "gaul_coded"',
            'country_month = "land_gaul"\nadmin1_month = "land_gaul"'))
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"},
                    codes={outside: 777})
        r = run(tmp_path, store, definitions=definitions)
        assert r.returncode == 1, r.stdout
        assert "does not name" in r.stderr

    def test_the_count_of_land_cells_with_no_country_is_counted(
        self, tmp_path: Path,
    ) -> None:
        # Redefine land as the union: the index must count land cells coded
        # -1, not land minus land_gaul.
        definitions = self._definitions(tmp_path, lambda t: t.replace(
            'land = "priogrid_land"', 'land = "priogrid_land or gaul_coded"'))
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        r = run(tmp_path, store, definitions=definitions)
        assert r.returncode == 0, r.stderr
        land = pd.read_csv(tmp_path / "out" / "region_land.csv")
        no_country = int((land["gaul0_code"] == -1).sum())
        index = json.loads((tmp_path / "out" / "index.json").read_text())
        assert f"{no_country} of them have no country" in index[
            "choosing_a_region"]["land"]

    def test_a_stale_africa_me_gaul_list_is_refused(self, tmp_path: Path) -> None:
        definitions = tmp_path / "defs"
        shutil.copytree(DEFINITIONS, definitions)
        legacy = json.loads((definitions / "africa_me_legacy_pgids.json").read_text())
        gaul = set(json.loads((definitions / "africa_me_gaul_pgids.json").read_text()))
        uncoded = next(g for g in legacy if g not in gaul)
        (definitions / "africa_me_gaul_pgids.json").write_text(
            json.dumps(sorted(gaul | {uncoded})))
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        r = run(tmp_path, store, definitions=definitions)
        assert r.returncode == 1, r.stdout
        assert "africa_me_gaul_pgids.json" in r.stderr


class TestTheEventColumns:
    """ADR-058 clause 4: the tables' event columns are counted from the
    events' own units (the compiler's unit tables), not summed over cells.

    The fixture store holds ``CELL_VALUE`` of ``ged_sb_count`` on every
    cell. ``label_sums`` is the unit table of events that all lie in the
    unit labelling their cell; the tests move some of them elsewhere.
    """

    MONTH = 481
    ATTRS: ClassVar[dict] = {"contract_version": "9.9.9", "build_commit": "abc"}

    def _store(self, tmp_path: Path, **kwargs: object) -> Path:
        store = tmp_path / "grid.zarr"
        write_store(store, self.ATTRS, **kwargs)
        return store

    @staticmethod
    def _moved(rows: list[tuple], amount: float, src: tuple, dst: tuple) -> list[tuple]:
        """``rows`` with ``amount`` taken from unit ``src`` and given to ``dst``."""
        out = {(c, a, m): v for c, a, m, v in rows}
        month = rows[0][2]
        out[(*src, month)] -= amount
        out[(*dst, month)] = out.get((*dst, month), 0.0) + amount
        return [(*key, value) for key, value in out.items()]

    def _run_with(
        self, tmp_path: Path, store: Path, rows: list[tuple],
        features: tuple[str, ...] = ("ged_sb_count",),
    ) -> subprocess.CompletedProcess:
        events = tmp_path / "events" / "unit_month.parquet"
        write_event_table(events, rows, list(features))
        return run(tmp_path, store, events=events)

    def test_an_event_column_is_the_tables_and_a_cell_column_the_cells(
        self, tmp_path: Path,
    ) -> None:
        from reference_support import CELL_FEATURE

        store = self._store(tmp_path, cell_feature=True)
        rows, _ = label_sums(store)
        r = self._run_with(tmp_path, store, self._moved(rows, 2.0, (1, 10), (2, 20)))
        assert r.returncode == 0, r.stderr

        by_label = {(c, a): v for c, a, _, v in rows}
        table = pd.read_csv(tmp_path / "out" / "country_month.csv").set_index(
            "country_id")
        assert table.loc[1, "ged_sb_count"] == by_label[(1, 10)] - 2.0
        assert table.loc[2, "ged_sb_count"] == (
            by_label[(2, 20)] + by_label[(2, -3730)] + 2.0
        )
        # The cell column is still the sum over the cells labelled with
        # the country: the number the event column had before.
        assert table.loc[1, CELL_FEATURE] == by_label[(1, 10)]
        assert table.loc[2, CELL_FEATURE] == by_label[(2, 20)] + by_label[(2, -3730)]
        admin1 = pd.read_parquet(tmp_path / "out" / "admin1_month.parquet").set_index(
            "gaul1_code")
        assert admin1.loc[10, "ged_sb_count"] == by_label[(1, 10)] - 2.0
        assert admin1.loc[20, "ged_sb_count"] == by_label[(2, 20)] + 2.0
        assert admin1.loc[10, CELL_FEATURE] == by_label[(1, 10)]
        assert "pop_count: " not in r.stdout
        assert "Alpha" in r.stdout and "Beta" in r.stdout

    def test_a_unit_with_events_and_no_cell_gets_a_row_and_a_name(
        self, tmp_path: Path,
    ) -> None:
        from reference_support import CELL_FEATURE

        store = self._store(tmp_path, cell_feature=True)
        rows, _ = label_sums(store)
        plain = run(tmp_path / "plain", store)
        assert plain.returncode == 0, plain.stderr
        # 3.0 of what lay in no unit lies in unit 99990 of country 9999: a
        # unit GAUL lists and no cell is labelled with.
        r = self._run_with(
            tmp_path, store, self._moved(rows, 3.0, (-1, -1), (9999, 99990)))
        assert r.returncode == 0, r.stderr
        out = tmp_path / "out"

        table = pd.read_csv(out / "country_month.csv").set_index("country_id")
        assert table.loc[9999, "ged_sb_count"] == 3.0
        assert pd.isna(table.loc[9999, CELL_FEATURE])
        # The GAUL countries with no cell, events or not, have rows with an
        # empty cell column (ADR-058, amendment of 2026-12-21).
        assert set(table.index[table[CELL_FEATURE].isna()]) == {249, 999, 9999}
        admin1 = pd.read_parquet(out / "admin1_month.parquet").set_index("gaul1_code")
        assert admin1.loc[99990, "gaul0_code"] == 9999
        assert admin1.loc[99990, "ged_sb_count"] == 3.0
        assert pd.isna(admin1.loc[99990, CELL_FEATURE])

        countries = pd.read_csv(out / "gaul0_countries.csv").set_index("gaul0_code")
        assert countries.loc[9999].tolist() == ["country 9999", "X99"]
        units = pd.read_csv(out / "gaul1_admin1.csv").set_index("gaul1_code")
        assert units.loc[99990, "gaul1_name"] == "unit 99990"
        # Named with or without events: every GAUL unit has rows.
        before = pd.read_csv(tmp_path / "plain" / "out" / "gaul1_admin1.csv")
        assert len(units) == len(before)
        assert 99990 in set(before["gaul1_code"])
        entry = json.loads((out / "index.json").read_text())["event_columns"]
        assert entry["units_without_cells"]["countries"] == {"9999": "country 9999"}
        assert entry["units_without_cells"]["admin1_units"] == 1

    def test_the_countries_without_a_cell_are_listed_from_the_data(
        self, tmp_path: Path,
    ) -> None:
        # GAUL's own list against the grid's codes, not a typed list. The
        # fixture's list has three countries no cell of this store is
        # labelled with; coding a cell as the Kuril Islands takes that one
        # off the list.
        def absent(name: str, **kwargs: object) -> list[str]:
            store = tmp_path / f"{name}.zarr"
            write_store(store, self.ATTRS, **kwargs)
            r = run(tmp_path / name, store)
            assert r.returncode == 0, r.stderr
            index = json.loads((tmp_path / name / "out" / "index.json").read_text())
            return index["country_coding"]["small_states_absent"]["known_cases"]

        from reference_support import fixture_codes

        assert absent("plain") == ["Kuril Islands", "country 999", "country 9999"]
        kuril = {c: v for c, v in fixture_codes().items() if v == 249}
        assert absent("coded", codes=kuril) == ["country 999", "country 9999"]

    def test_a_country_without_a_cell_is_listed_once_whatever_its_units(
        self, tmp_path: Path,
    ) -> None:
        # GAUL lists three admin-1 units for country 999 here (Andorra has
        # seven parishes in the real list): one entry, not three.
        store = self._store(tmp_path)
        gaul = tmp_path / "gaul"
        write_gaul(gaul, more_units=((999, 99991), (999, 99992)))
        r = run(tmp_path, store, gaul=gaul)
        assert r.returncode == 0, r.stderr
        index = json.loads((tmp_path / "out" / "index.json").read_text())
        absent = index["country_coding"]["small_states_absent"]["known_cases"]
        assert absent.count("country 999") == 1
        assert len(absent) == len(set(absent))

    def test_a_macro_region_gives_the_code_of_a_country_with_events_and_no_cell(
        self, tmp_path: Path,
    ) -> None:
        # A region's total is the sum of its countries' rows. A country with
        # rows needs its code there, or its events drop out of the region.
        definitions = tmp_path / "definitions"
        shutil.copytree(DEFINITIONS, definitions)
        (definitions / "macro_regions.json").write_text(json.dumps(
            {"made_up": ["Alpha", "country 9999", "Nowhere"]}))
        store = self._store(tmp_path)
        rows, _ = label_sums(store)
        events = tmp_path / "events.parquet"

        def codes(moved_rows: list[tuple], out: str) -> dict:
            write_event_table(events, moved_rows, ["ged_sb_count"])
            r = run(tmp_path, store, definitions=definitions, events=events,
                    out=tmp_path / out)
            assert r.returncode == 0, r.stderr
            lines = (tmp_path / out / "macro_regions.csv").read_text().splitlines()
            return dict(line.split(",")[1:] for line in lines[1:])

        # Every GAUL country has rows, events or not (ADR-058, amendment of
        # 2026-12-21); only a name GAUL does not list has no code.
        assert codes(rows, "plain") == {
            "Alpha": "1", "country 9999": "9999", "Nowhere": ""}
        assert codes(
            self._moved(rows, 3.0, (-1, -1), (9999, 99990)), "with_events",
        ) == {"Alpha": "1", "country 9999": "9999", "Nowhere": ""}

    def test_the_name_tables_keep_whole_number_codes(self, tmp_path: Path) -> None:
        # Read as text: pandas reads 1.0 and 1 alike, a consumer's grep does
        # not. With no unit added, with a unit added, with a country added.
        store = self._store(tmp_path)
        rows, _ = label_sums(store)
        events = tmp_path / "events.parquet"
        for name, moved in (
            ("none", rows),
            ("a_unit", self._moved(rows, 1.0, (1, 10), (1, 99991))),
            ("a_country", self._moved(rows, 1.0, (-1, -1), (9999, 99990))),
        ):
            write_event_table(events, moved, ["ged_sb_count"])
            gaul = tmp_path / f"gaul_{name}"
            write_gaul(gaul, more_units=((1, 99991),))
            r = run(tmp_path, store, events=events, gaul=gaul, out=tmp_path / name)
            assert r.returncode == 0, r.stderr
            for filename in ("gaul0_countries.csv", "gaul1_admin1.csv"):
                lines = (tmp_path / name / filename).read_text().splitlines()[1:]
                codes = [line.split(",")[0] for line in lines]
                assert codes, (name, filename)
                assert all(c.lstrip("-").isdigit() for c in codes), (
                    name, filename, [c for c in codes if not c.lstrip("-").isdigit()])
            macro = (tmp_path / name / "macro_regions.csv").read_text()
            assert ".0" not in macro

    def test_what_lies_in_no_unit_is_in_no_row_and_is_reported(
        self, tmp_path: Path,
    ) -> None:
        store = self._store(tmp_path)
        rows, _ = label_sums(store)
        without_unit = next(v for c, a, _, v in rows if c == -1)
        assert without_unit > 0
        r = run(tmp_path, store)
        assert r.returncode == 0, r.stderr

        table = pd.read_csv(tmp_path / "out" / "country_month.csv")
        assert (table["country_id"] != -1).all()
        assert table["ged_sb_count"].sum() == sum(v for *_, v in rows) - without_unit
        entry = json.loads((tmp_path / "out" / "index.json").read_text())[
            "event_columns"]
        assert entry["events_without_unit"]["totals"] == {
            "ged_sb_count": without_unit}
        assert entry["columns"] == ["ged_sb_count"]
        assert entry["checked_against_event_files"] == []
        assert "not compared with the event files" in r.stdout

    @pytest.mark.parametrize(("change", "message"), [
        (lambda rows: [*rows[:-1], (*rows[-1][:3], rows[-1][3] + 1.0)],
         "monthly total(s) of the event tables differ"),
        (lambda rows: [*rows, (1, 10, 482, 0.0)],
         "month(s) the store's time axis lacks"),
        (lambda rows: TestTheEventColumns._moved(rows, 1.0, (1, 10), (2, 10)),
         "lie in another country than GAUL's own list says"),
        (lambda rows: TestTheEventColumns._moved(rows, 1.0, (1, 10), (5, 55)),
         "named neither by a cell nor in GAUL's own list"),
    ])
    def test_a_table_that_does_not_fit_the_store_or_gaul_is_refused(
        self, tmp_path: Path, change: object, message: str,
    ) -> None:
        store = self._store(tmp_path)
        rows, _ = label_sums(store)
        r = self._run_with(tmp_path, store, change(rows))  # type: ignore[operator]
        assert r.returncode == 1, r.stdout
        assert message in r.stderr
        assert not (tmp_path / "out" / "index.json").exists()

    def test_a_missing_table_is_refused_with_what_to_do(self, tmp_path: Path) -> None:
        store = self._store(tmp_path)
        r = run(tmp_path, store, events=tmp_path / "nowhere.parquet")
        assert r.returncode == 1, r.stdout
        assert "nowhere.parquet is missing" in r.stderr
        assert "--unit-table" in r.stderr

    def test_a_table_of_other_features_is_refused(self, tmp_path: Path) -> None:
        store = self._store(tmp_path)
        rows, _ = label_sums(store)
        r = self._run_with(tmp_path, store, rows, features=("ged_ns_count",))
        assert r.returncode == 1, r.stdout
        assert "holds ['ged_ns_count'] where" in r.stderr

    def test_a_file_that_is_not_a_unit_table_is_refused(self, tmp_path: Path) -> None:
        import pyarrow as pa
        import pyarrow.parquet as pq

        store = self._store(tmp_path)
        events = tmp_path / "events.parquet"
        write_event_table(events, label_sums(store)[0], ["ged_sb_count"])
        pq.write_table(
            pq.read_table(events).replace_schema_metadata({}), events)
        r = run(tmp_path, store, events=events)
        assert r.returncode == 1, r.stdout
        assert "not a unit table of the compiler" in r.stderr
        pq.write_table(pa.table({"a": [1]}), events)
        assert "not a unit table of the compiler" in run(
            tmp_path, store, events=events).stderr

    def test_values_after_the_sources_last_complete_month_are_zero(
        self, tmp_path: Path,
    ) -> None:
        mod = generator()
        events = tmp_path / "unit_month.parquet"
        write_event_table(
            events, [(1, 10, 480, 5.0), (1, 10, 481, 7.0), (-1, -1, 481, 2.0)],
            ["ged_sb_count"])
        frame, stamps = mod.read_event_table(
            events, "ucdp", ["ged_sb_count"], {480, 481}, 480)
        assert frame["ged_sb_count"].tolist() == [0.0, 5.0, 0.0]
        assert frame["month_id"].tolist() == [481, 480, 481]
        assert set(stamps) == {"grid_digest", "source_digest", "unit_table_digest"}
        unbounded, _ = mod.read_event_table(
            events, "ucdp", ["ged_sb_count"], {480, 481}, None)
        assert unbounded["ged_sb_count"].tolist() == [2.0, 5.0, 7.0]

    def test_which_features_count_events(self) -> None:
        mod = generator()
        attrs = {
            "feature_order": ["ged_sb_best", "acled_count", "pop", "landarea",
                              "shdi", "ged_os_count"],
            "feature_agg_types": ["extensive", "extensive", "extensive", "static",
                                  "intensive", "extensive"],
            "source_features": {"acled_features": ["acled_count"],
                                "ghspop_features": ["pop"],
                                "shdi_features": ["shdi"]},
        }
        assert mod.event_features(attrs) == (
            ["ged_sb_best", "ged_os_count"], ["acled_count"])

    def test_a_unit_in_one_country_by_cells_and_another_by_events(self) -> None:
        mod = generator()
        country = pd.DataFrame({"month_id": [481], "country_id": [1], "f": [1.0]})
        admin1 = pd.DataFrame({
            "month_id": [481], "gaul1_code": [10], "gaul0_code": [1], "f": [1.0]})
        events = mod.EventTables(
            pd.DataFrame({"month_id": [481], "gaul0_code": [2],
                          "gaul1_code": [10], "f": [1.0]}),
            ["f"], pd.DataFrame(), {"f": 0.0}, {},
        )
        no_more_units = pd.DataFrame({"gaul1_code": [10], "gaul0_code": [1]})
        with pytest.raises(ValueError, match="in another by another of them"):
            mod.with_event_columns(country, admin1, events, no_more_units)

    def test_the_monthly_run_gives_the_export_the_tables_and_the_event_files(
        self,
    ) -> None:
        # Without the two event files the comparison by another route is
        # not run; without the tables' paths a default would be read.
        text = (ROOT / "scripts" / "refresh_pipeline.sh").read_text()
        commands = [" ".join(c.split()) for c in text.replace("\\\n", " ").splitlines()]
        assert (
            "uv run python scripts/export_reference_data.py "
            "--store data/assembled/grid.zarr "
            "--ucdp-units data/compiled/unit_month.parquet "
            "--acled-units data/compiled/acled/unit_month.parquet "
            '--ucdp-viewpoint "$VIEWPOINT_PARQUET" '
            "--acled-viewpoint data/viewpoint/acled_v1.parquet "
            '--output-dir "${REFERENCE_DIR:-/srv/views-data/reference}"'
        ) in commands
        # the same files the two compiles read and write
        assert (
            'uv run python scripts/compile_grid.py --source "$VIEWPOINT_PARQUET" '
            "--unit-table"
        ) in commands
        acled = (ROOT / "scripts" / "run_acled_pipeline.py").read_text()
        assert 'viewpoint_path = Path("data/viewpoint/acled_v1.parquet")' in acled
        assert 'output_dir = Path("data/compiled/acled")' in acled
        mod = generator()
        assert str(mod.DEFAULT_UCDP_UNITS) == "data/compiled/unit_month.parquet"
        assert str(mod.DEFAULT_ACLED_UNITS) == "data/compiled/acled/unit_month.parquet"
