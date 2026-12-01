"""The served reference set (#678, ADR-054 §3).

Generated from the tracked region definitions, not from the reader package;
versioned by the store it describes; every count in its index computed.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from reference_support import (
    DEFINITIONS,
    PACKAGE,
    REGION_FILES,
    ROOT,
    run,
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
            served = (tmp_path / "out" / f"region_{region}.csv").read_text().split()
            tracked = sorted(json.loads((DEFINITIONS / name).read_text()))
            assert served == ["priogrid_id", *map(str, tracked)]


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
        (definitions / "land_pgids.json").write_text(json.dumps(land[:-7]))
        (definitions / "land_gaul_pgids.json").write_text(json.dumps(land_gaul[:-3]))
        legacy_path.write_text(json.dumps(legacy[:-2]))
        gaul = tmp_path / "gaul"
        write_gaul(gaul, disputed_cells=9)
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})

        r = run(tmp_path, store, definitions=definitions, gaul=gaul)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        index = json.loads((tmp_path / "out" / "index.json").read_text())
        text = json.dumps(index)
        n_land, n_land_gaul = len(land) - 7, len(land_gaul) - 3
        assert f"all {n_land:,} land cells. {n_land - n_land_gaul} of them" in text
        assert f"the {n_land_gaul:,} land cells that do have a country" in text
        assert f"Africa and the Middle East, {len(legacy) - 2:,} and" in text
        assert "Western Sahara (code 167, 9 cells in land_gaul)" in text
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
        # Kuril Islands are outside every served region.
        n_named = len(__import__("reference_support").generator().DISPUTED_UNITS)
        describes = index["files"]["gaul0_countries.csv"]["describes"]
        assert f"Of its {2 + n_named} units, {2 + n_named - 1} have cells" in describes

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
        assert len(list(out.iterdir())) == 9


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
