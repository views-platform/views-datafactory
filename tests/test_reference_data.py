"""The served reference set (#678, ADR-054 §3).

Generated from the tracked region definitions, not from the reader package;
versioned by the store it describes; every count in its index computed.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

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

# Runs the generator with the reader package made unimportable, so any
# import of it — direct or through a helper — fails the run.
_WITHOUT_THE_READER = (
    "import runpy, sys; sys.modules['datafactory_query'] = None; "
    "sys.argv = [sys.argv[1]] + sys.argv[2:]; "
    "runpy.run_path(sys.argv[0], run_name='__main__')"
)


def write_gaul(gaul_dir: Path, disputed_cells: int = 4) -> None:
    """A tiny GAUL table set: two countries, and one disputed unit (167)."""
    gaul_dir.mkdir(parents=True, exist_ok=True)
    gids = list(range(1, 12 + disputed_cells))
    code0 = [1] * 5 + [2] * 5 + [-1] + [167] * disputed_cells
    tables = {
        "gaul0_code": code0,
        "gaul0_name": [{1: "Alpha", 2: "Beta", -1: "", 167: "Western Sahara"}[c]
                       for c in code0],
        "iso3_code": [{1: "ALP", 2: "BET", -1: "", 167: "ESH"}[c] for c in code0],
        "gaul1_code": [c * 10 for c in code0],
        "gaul1_name": [f"unit {c * 10}" for c in code0],
        "gaul2_code": [c * 100 for c in code0],
        "gaul2_name": [f"unit {c * 100}" for c in code0],
    }
    for name, values in tables.items():
        pd.DataFrame({"gid": gids, "value": values}).to_parquet(
            gaul_dir / f"{name}.parquet", index=False,
        )


def write_store(store: Path, attrs: dict) -> None:
    store.mkdir(parents=True, exist_ok=True)
    (store / ".zmetadata").write_text(json.dumps(
        {"metadata": {".zattrs": attrs}, "zarr_consolidated_format": 1},
    ))


def run(tmp: Path, store: Path, definitions: Path = DEFINITIONS,
        gaul: Path | None = None) -> subprocess.CompletedProcess:
    if gaul is None:
        gaul = tmp / "gaul"
        write_gaul(gaul)
    return subprocess.run(
        [sys.executable, "-c", _WITHOUT_THE_READER, str(SCRIPT),
         "--store", str(store), "--gaul-dir", str(gaul),
         "--definitions-dir", str(definitions),
         "--output-dir", str(tmp / "out")],
        capture_output=True, text=True, cwd=ROOT, timeout=120,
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
        assert "Western Sahara (code 167, 9 cells)" in text
        files = index["files"]
        assert files["region_land.csv"]["rows"] == n_land
        assert files["region_land_gaul.csv"]["rows"] == n_land_gaul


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
