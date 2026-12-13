"""Content-addressed skip: prove that unchanged inputs skip assembly + export.

Uses synthetic data to demonstrate:
1. First run: full pipeline, all values correct
2. Second run (unchanged): both assembly and export skip, values still correct
3. Third run (ACLED modified): assembly + export run, new values correct

This is the correctness proof for the pipeline speedup. If the skip
logic has a bug (stale data served, changed data not rebuilt), these
tests catch it with known-answer values.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest

_spec = importlib.util.spec_from_file_location(
    "generate_synthetic_data",
    Path(__file__).resolve().parent.parent / "scripts" / "generate_synthetic_data.py",
)
_mod = importlib.util.module_from_spec(_spec)  # type: ignore[arg-type]
_spec.loader.exec_module(_mod)  # type: ignore[union-attr]

generate = _mod.generate
ROW_A, COL_A = _mod.ROW_A, _mod.COL_A
ROW_B, COL_B = _mod.ROW_B, _mod.COL_B

pytestmark = pytest.mark.synthetic


def _run_assembly(
    root: Path, *, skip: bool = False, vdem: bool = False,
) -> subprocess.CompletedProcess:
    cmd = [
        sys.executable,
        "scripts/assemble_grid.py",
        "--ucdp-grid", str(root / "compiled"),
        "--acled-grid", str(root / "compiled" / "acled"),
        "--static-dir", str(root / "raw" / "priogrid_static"),
        "--admin-dir", str(root / "raw" / "gaul_admin"),
        "--output-dir", str(root / "assembled"),
    ]
    if vdem:
        cmd += ["--vdem-grid", str(root / "compiled" / "vdem")]
    if skip:
        cmd.append("--skip-if-unchanged")
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120)


def _run_export(root: Path, *, skip: bool = False) -> subprocess.CompletedProcess:
    cmd = [
        sys.executable,
        "scripts/export_zarr.py",
        "--input", str(root / "assembled"),
    ]
    if skip:
        cmd.append("--skip-if-unchanged")
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120)


class TestDeclarationsAndTheSkip:
    """#676. What the viewpoints declared is an input to assembly too."""

    def test_a_changed_declaration_over_an_unchanged_grid_is_rebuilt(
        self, tmp_path: Path,
    ) -> None:
        # The case a re-fetch produces: same events, so the same compiled
        # grid bytes, but a new fetch time. Skipping would leave the
        # assembled provenance recording the previous build's declaration.
        root = tmp_path
        generate(root)
        (root / "assembled").mkdir()
        assert _run_assembly(root).returncode == 0

        changed = {**_mod.ACLED_VIEWPOINT, "profile": "re-fetched"}
        _mod.write_compiled_provenance(root / "compiled" / "acled", changed)
        r = _run_assembly(root, skip=True)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        assert "SKIP:" not in r.stdout
        provenance = root / "assembled" / "provenance.json"
        sources = json.loads(provenance.read_text())["sources"]
        assert sources["acled_viewpoint"] == changed

    def test_a_feature_re_declared_in_the_registry_is_rebuilt(
        self, tmp_path: Path,
    ) -> None:
        # #724: the registry re-declared a feature's aggregation type over
        # byte-identical grids. The previous build recorded a different
        # declaration digest; the skip must not keep its sidecar.
        root = tmp_path
        generate(root)
        (root / "assembled").mkdir()
        assert _run_assembly(root).returncode == 0
        provenance = root / "assembled" / "provenance.json"
        record = json.loads(provenance.read_text())
        # Recorded, and taken from the registry's declarations themselves.
        from datafactory_provenance import compute_content_digest
        from datafactory_provenance.source_registry import (
            get_feature_agg_type_map,
            get_feature_unit_map,
        )

        # The units are part of the declaration (#728): a corrected unit
        # over byte-identical grids must rebuild the units sidecar too.
        expected = compute_content_digest(json.dumps(
            {"agg_types": get_feature_agg_type_map(),
             "units": get_feature_unit_map()},
            sort_keys=True,
        ).encode())
        assert record["sources"]["feature_declarations_digest"] == expected
        record["sources"]["feature_declarations_digest"] = "declared-otherwise"
        provenance.write_text(json.dumps(record))
        r = _run_assembly(root, skip=True)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        assert "SKIP:" not in r.stdout

    def test_an_unchanged_declaration_still_skips(self, tmp_path: Path) -> None:
        # The declaration digest must not defeat the skip it is part of.
        root = tmp_path
        generate(root)
        (root / "assembled").mkdir()
        assert _run_assembly(root).returncode == 0
        r = _run_assembly(root, skip=True)
        assert r.returncode == 0
        assert "SKIP:" in r.stdout

    def test_a_declaration_for_another_grid_stops_assembly_before_any_work(
        self, tmp_path: Path,
    ) -> None:
        # Refused before the assembled directory is touched, so a previous
        # good assembly is left as it was rather than half-replaced.
        root = tmp_path
        generate(root)
        (root / "assembled").mkdir()
        assert _run_assembly(root).returncode == 0
        before = (root / "assembled" / "grid.npy").read_bytes()

        prov = root / "compiled" / "acled" / "provenance.json"
        record = json.loads(prov.read_text())
        record["output_digest"] = "0" * 16
        prov.write_text(json.dumps(record))

        r = _run_assembly(root)
        assert r.returncode == 1
        assert "FAIL:" in r.stdout and "different build" in r.stdout
        assert (root / "assembled" / "grid.npy").read_bytes() == before


def _mod_contract_version() -> str:
    from datafactory_provenance import CONTRACT_VERSION

    return CONTRACT_VERSION


class TestExportSkipSeesStaleMetadata:
    """C-377, the export's half. The grid is not all a store publishes."""

    @staticmethod
    def _published(root: Path) -> dict:
        meta = json.loads((root / "assembled" / "grid.zarr" / ".zmetadata").read_text())
        return meta["metadata"][".zattrs"]

    @staticmethod
    def _built(root: Path) -> None:
        generate(root)
        (root / "assembled").mkdir()
        assert _run_assembly(root).returncode == 0
        assert _run_export(root).returncode == 0

    def test_a_store_missing_a_required_attribute_is_rewritten(
        self, tmp_path: Path,
    ) -> None:
        # What the served store looked like on 2026-12-01: the build
        # identity stamped into .zattrs but absent from the combined copy
        # readers open. Build identity is not compared by value, so only the
        # check for required names can see this.
        root = tmp_path
        self._built(root)
        zmeta = root / "assembled" / "grid.zarr" / ".zmetadata"
        meta = json.loads(zmeta.read_text())
        del meta["metadata"][".zattrs"]["build_tag"]
        zmeta.write_text(json.dumps(meta))

        r = _run_export(root, skip=True)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        assert "SKIP:" not in r.stdout
        assert "build_tag" in r.stdout
        assert "build_tag" in self._published(root)

    @pytest.mark.parametrize(
        "damage",
        ["old_contract_version", "retired_field", "truncated", "no_metadata_key",
         "missing_coordinate"],
    )
    def test_a_store_whose_metadata_is_out_of_date_is_rewritten(
        self, tmp_path: Path, damage: str,
    ) -> None:
        # Each is a store the digest skip would keep: an old layout version
        # (a field re-meant without one added), a field this release no
        # longer publishes, and a combined-metadata file that is damaged.
        root = tmp_path
        self._built(root)
        zmeta = root / "assembled" / "grid.zarr" / ".zmetadata"
        meta = json.loads(zmeta.read_text())
        if damage == "old_contract_version":
            meta["metadata"][".zattrs"]["contract_version"] = "0.9.0"
            zmeta.write_text(json.dumps(meta))
        elif damage == "retired_field":
            meta["metadata"][".zattrs"]["retired_field"] = 1
            zmeta.write_text(json.dumps(meta))
        elif damage == "missing_coordinate":
            # A store written before month_id existed (#677).
            for key in [k for k in meta["metadata"] if k.startswith("month_id/")]:
                del meta["metadata"][key]
            zmeta.write_text(json.dumps(meta))
        elif damage == "truncated":
            zmeta.write_text(zmeta.read_text()[:40])
        else:
            zmeta.write_text(json.dumps({"zarr_consolidated_format": 1}))

        r = _run_export(root, skip=True)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        assert "SKIP:" not in r.stdout
        published = self._published(root)
        assert published["contract_version"] == _mod_contract_version()
        assert "retired_field" not in published
        combined = json.loads(zmeta.read_text())["metadata"]
        assert "month_id/.zarray" in combined
        if damage == "missing_coordinate":
            assert "month_id" in r.stdout

    def test_a_store_whose_month_ids_are_wrong_is_rewritten(
        self, tmp_path: Path,
    ) -> None:
        # A coordinate present but holding other values than this release
        # writes — a fixed month-id bug, say — over an unchanged grid.
        import xarray as xr

        root = tmp_path
        self._built(root)
        store = root / "assembled" / "grid.zarr"
        with xr.open_zarr(str(store), consolidated=True) as ds:
            right = ds["month_id"].values.copy()
        import zarr

        z = zarr.open_group(str(store), mode="r+")
        z["month_id"][:] = right + 1

        r = _run_export(root, skip=True)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        assert "SKIP:" not in r.stdout and "month_id" in r.stdout
        with xr.open_zarr(str(store), consolidated=True) as ds:
            assert (ds["month_id"].values == right).all()

    @pytest.mark.parametrize("change", ["changed", "removed"])
    def test_a_changed_aggregation_type_over_an_unchanged_grid_is_published(
        self, tmp_path: Path, change: str,
    ) -> None:
        # "removed": the store publishes a field this release would no
        # longer write. Only the comparison over published names sees it.
        root = tmp_path
        self._built(root)
        agg_path = root / "assembled" / "feature_agg_types.json"
        agg = json.loads(agg_path.read_text())
        if change == "changed":
            agg[0] = "intensive" if agg[0] != "intensive" else "extensive"
            agg_path.write_text(json.dumps(agg))
        else:
            agg_path.unlink()

        r = _run_export(root, skip=True)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        assert "SKIP:" not in r.stdout
        published = self._published(root)
        if change == "changed":
            assert published["feature_agg_types"] == agg
        else:
            assert "feature_agg_types" not in published

    def test_a_changed_unit_over_an_unchanged_grid_is_published(
        self, tmp_path: Path,
    ) -> None:
        # #728: the units are compared like every attribute known before
        # the grid, so a corrected unit is not kept out by the skip.
        root = tmp_path
        self._built(root)
        units_path = root / "assembled" / "feature_units.json"
        units = json.loads(units_path.read_text())
        # Assembly wrote the registry's unit for each feature, in order.
        from datafactory_provenance.source_registry import get_feature_unit_map

        names = json.loads((root / "assembled" / "feature_names.json").read_text())
        registry = get_feature_unit_map()
        assert units == [registry[f] for f in names]
        assert self._published(root)["feature_units"] == units
        units[0] = "a corrected unit"
        units_path.write_text(json.dumps(units))

        r = _run_export(root, skip=True)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        assert "SKIP:" not in r.stdout
        assert self._published(root)["feature_units"] == units

    def test_a_changed_declaration_over_an_unchanged_grid_is_published(
        self, tmp_path: Path,
    ) -> None:
        # A re-fetch with no new events: assembly carries the new
        # declaration (#676), the grid digest is unchanged, and a skip
        # would keep publishing the old one.
        root = tmp_path
        self._built(root)
        changed = {**_mod.ACLED_VIEWPOINT, "event_type_filter": ["Battles"]}
        _mod.write_compiled_provenance(root / "compiled" / "acled", changed)
        assert _run_assembly(root, skip=True).returncode == 0

        r = _run_export(root, skip=True)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        assert "SKIP:" not in r.stdout
        published = self._published(root)["acled_viewpoint"]
        assert published["event_type_filter"] == ["Battles"]

    def test_an_assembly_without_a_ucdp_declaration_is_not_published(
        self, tmp_path: Path,
    ) -> None:
        # #671. Compiled without a declaration: assembly stops before any
        # work, because UCDP's last complete month is read from the update
        # names the declaration records (ADR-052, amendment of 2026-12-13).
        # Nothing is assembled, so nothing can be exported. The export's own
        # refusal of an assembly without the declaration is tested on
        # ``_attrs_from_provenance`` in test_export_zarr_logic.py.
        root = tmp_path
        generate(root)
        # The generator puts UCDP's compiled grid at compiled/ itself.
        (root / "compiled" / "provenance.json").unlink()
        (root / "assembled").mkdir()
        r = _run_assembly(root)
        assert r.returncode == 1, f"{r.stdout}\n{r.stderr}"
        assert "FAIL:" in r.stdout and "no contributing update" in r.stdout
        assert not (root / "assembled" / "grid.npy").exists()

    def test_an_unchanged_store_is_still_skipped(self, tmp_path: Path) -> None:
        # The new check must not defeat the skip it is part of.
        root = tmp_path
        self._built(root)
        r = _run_export(root, skip=True)
        assert r.returncode == 0
        assert "SKIP:" in r.stdout


class TestFullPipelineThenSkip:
    """Run full pipeline, then run again with skip — values preserved."""

    @pytest.fixture(scope="class")
    def root(self, tmp_path_factory: pytest.TempPathFactory) -> Path:
        return tmp_path_factory.mktemp("skip_test")

    @pytest.fixture(scope="class")
    def first_run(self, root: Path) -> dict:
        generate(root)
        (root / "assembled").mkdir(exist_ok=True)

        t0 = time.monotonic()
        r = _run_assembly(root)
        assert r.returncode == 0, f"Assembly failed:\n{r.stdout}\n{r.stderr}"

        r = _run_export(root)
        assert r.returncode == 0, f"Export failed:\n{r.stdout}\n{r.stderr}"
        elapsed = time.monotonic() - t0

        return {"elapsed": elapsed, "root": root}

    @pytest.fixture(scope="class")
    def second_run(self, first_run: dict) -> dict:
        root = first_run["root"]

        t0 = time.monotonic()
        r = _run_assembly(root, skip=True)
        assert r.returncode == 0, f"Assembly skip failed:\n{r.stdout}\n{r.stderr}"
        assembly_skipped = "SKIP:" in r.stdout

        r = _run_export(root, skip=True)
        assert r.returncode == 0, f"Export skip failed:\n{r.stdout}\n{r.stderr}"
        export_skipped = "SKIP:" in r.stdout
        elapsed = time.monotonic() - t0

        return {
            "elapsed": elapsed,
            "assembly_skipped": assembly_skipped,
            "export_skipped": export_skipped,
            "root": root,
        }

    def test_first_run_values_correct(self, first_run: dict) -> None:
        grid = np.load(first_run["root"] / "assembled" / "grid.npy", mmap_mode="r")
        assert grid[0, ROW_A, COL_A, 0] == 7.0
        assert grid[3, ROW_A, COL_A, 3] == 4.0
        assert grid[0, ROW_B, COL_B, 0] == 99.0

    def test_assembly_skipped(self, second_run: dict) -> None:
        assert second_run["assembly_skipped"], (
            "Assembly should skip when inputs unchanged"
        )

    def test_export_skipped(self, second_run: dict) -> None:
        assert second_run["export_skipped"], (
            "Export should skip when assembly unchanged"
        )

    def test_skip_is_faster(self, first_run: dict, second_run: dict) -> None:
        assert second_run["elapsed"] < first_run["elapsed"] * 0.5, (
            f"Skip run ({second_run['elapsed']:.1f}s) should be "
            f"much faster than full run ({first_run['elapsed']:.1f}s)"
        )

    def test_values_preserved_after_skip(self, second_run: dict) -> None:
        grid = np.load(second_run["root"] / "assembled" / "grid.npy", mmap_mode="r")
        assert grid[0, ROW_A, COL_A, 0] == 7.0
        assert grid[3, ROW_A, COL_A, 3] == 4.0
        assert grid[0, ROW_B, COL_B, 0] == 99.0

    def test_zarr_preserved_after_skip(self, second_run: dict) -> None:
        import zarr

        z = zarr.open(str(second_run["root"] / "assembled" / "grid.zarr"), "r")
        assert float(z["ged_sb_best"][0, ROW_A, COL_A]) == 7.0
        assert float(z["acled_count"][3, ROW_A, COL_A]) == 4.0


class TestModifiedInputRebuilds:
    """Modify ACLED source, run with skip — should rebuild with new values."""

    @pytest.fixture(scope="class")
    def root(self, tmp_path_factory: pytest.TempPathFactory) -> Path:
        return tmp_path_factory.mktemp("rebuild_test")

    @pytest.fixture(scope="class")
    def after_modify(self, root: Path) -> dict:
        generate(root)
        (root / "assembled").mkdir(exist_ok=True)

        # First run: full pipeline
        r = _run_assembly(root)
        assert r.returncode == 0, f"Assembly 1 failed:\n{r.stdout}\n{r.stderr}"
        r = _run_export(root)
        assert r.returncode == 0, f"Export 1 failed:\n{r.stdout}\n{r.stderr}"

        # Verify original ACLED value
        grid = np.load(root / "assembled" / "grid.npy", mmap_mode="r")
        assert grid[3, ROW_A, COL_A, 3] == 4.0

        # Modify ACLED source: change acled_count from 4.0 to 99.0
        acled_grid = np.load(root / "compiled" / "acled" / "grid.npy")
        acled_grid[0, ROW_A, COL_A, 0] = 99.0
        np.save(root / "compiled" / "acled" / "grid.npy", acled_grid)
        # A changed input reaches assembly through compilation, which
        # rewrites the provenance beside the grid. Editing grid.npy alone
        # leaves a provenance that describes another build, and assembly
        # refuses to carry a viewpoint declaration across that (#676).
        _mod.write_compiled_provenance(
            root / "compiled" / "acled", _mod.ACLED_VIEWPOINT,
        )

        # Second run with skip: should detect change and rebuild
        r = _run_assembly(root, skip=True)
        assert r.returncode == 0, f"Assembly 2 failed:\n{r.stdout}\n{r.stderr}"
        assembly_skipped = "SKIP:" in r.stdout
        assembly_rebuilt = "Input changed" in r.stdout

        r = _run_export(root, skip=True)
        assert r.returncode == 0, f"Export 2 failed:\n{r.stdout}\n{r.stderr}"
        export_skipped = "SKIP:" in r.stdout

        return {
            "root": root,
            "assembly_skipped": assembly_skipped,
            "assembly_rebuilt": assembly_rebuilt,
            "export_skipped": export_skipped,
        }

    def test_assembly_not_skipped(self, after_modify: dict) -> None:
        assert not after_modify["assembly_skipped"], (
            "Assembly should NOT skip when ACLED input changed"
        )

    def test_assembly_detected_change(self, after_modify: dict) -> None:
        assert after_modify["assembly_rebuilt"], (
            "Assembly should report which input changed"
        )

    def test_export_not_skipped(self, after_modify: dict) -> None:
        assert not after_modify["export_skipped"], (
            "Export should NOT skip when assembly produced new grid"
        )

    def test_new_acled_value_in_grid(self, after_modify: dict) -> None:
        grid = np.load(
            after_modify["root"] / "assembled" / "grid.npy", mmap_mode="r",
        )
        assert grid[3, ROW_A, COL_A, 3] == 99.0, (
            "Modified ACLED value should appear in rebuilt grid"
        )

    def test_ucdp_value_unchanged(self, after_modify: dict) -> None:
        grid = np.load(
            after_modify["root"] / "assembled" / "grid.npy", mmap_mode="r",
        )
        assert grid[0, ROW_A, COL_A, 0] == 7.0, (
            "UCDP value should be unchanged after ACLED modification"
        )

    def test_zarr_has_new_value(self, after_modify: dict) -> None:
        import zarr

        z = zarr.open(
            str(after_modify["root"] / "assembled" / "grid.zarr"), "r",
        )
        assert float(z["acled_count"][3, ROW_A, COL_A]) == 99.0
        assert float(z["ged_sb_best"][0, ROW_A, COL_A]) == 7.0


class TestSkipCorrectness:
    """Verify skip logic handles C-259, C-260, C-261, C-262 correctly."""

    @pytest.fixture(scope="class")
    def root(self, tmp_path_factory: pytest.TempPathFactory) -> Path:
        return tmp_path_factory.mktemp("correctness_test")

    @pytest.fixture(scope="class")
    def baseline(self, root: Path) -> dict:
        """Run full pipeline once to establish provenance baseline."""
        generate(root)
        (root / "assembled").mkdir(exist_ok=True)
        r = _run_assembly(root)
        assert r.returncode == 0, f"Baseline assembly failed:\n{r.stdout}\n{r.stderr}"
        r = _run_export(root)
        assert r.returncode == 0, f"Baseline export failed:\n{r.stdout}\n{r.stderr}"
        return {"root": root}

    def test_static_change_triggers_rebuild(self, baseline: dict) -> None:
        """C-259: changing a static Parquet file must prevent skip."""
        root = baseline["root"]
        import pandas as pd

        static_path = root / "raw" / "priogrid_static" / "landarea.parquet"
        df = pd.read_parquet(static_path)
        df["value"] = df["value"] + 1.0
        df.to_parquet(static_path, index=False)

        r = _run_assembly(root, skip=True)
        assert r.returncode == 0, f"Assembly failed:\n{r.stdout}\n{r.stderr}"
        assert "SKIP:" not in r.stdout, (
            "Assembly should NOT skip when static input changed"
        )

    def test_admin_change_triggers_rebuild(self, baseline: dict) -> None:
        """C-259: changing an admin Parquet file must prevent skip."""
        root = baseline["root"]
        import pandas as pd

        admin_path = root / "raw" / "gaul_admin" / "gaul0_code.parquet"
        df = pd.read_parquet(admin_path)
        df["value"] = df["value"] + 1
        df.to_parquet(admin_path, index=False)

        r = _run_assembly(root, skip=True)
        assert r.returncode == 0, f"Assembly failed:\n{r.stdout}\n{r.stderr}"
        assert "SKIP:" not in r.stdout, (
            "Assembly should NOT skip when admin input changed"
        )

    def test_admin_digest_in_provenance(self, baseline: dict) -> None:
        """Provenance must record admin_digest when admin dir is provided."""
        import json

        prov_path = baseline["root"] / "assembled" / "provenance.json"
        prov = json.loads(prov_path.read_text())
        admin_digest = prov["sources"].get("admin_digest")
        assert admin_digest is not None, (
            "provenance.json must contain a non-None admin_digest "
            "when admin parquets are provided"
        )

    def test_force_flag_bypasses_skip(self, baseline: dict) -> None:
        """C-261: --force must prevent skip even when inputs unchanged."""
        root = baseline["root"]
        cmd = [
            sys.executable,
            "scripts/assemble_grid.py",
            "--ucdp-grid", str(root / "compiled"),
            "--acled-grid", str(root / "compiled" / "acled"),
            "--static-dir", str(root / "raw" / "priogrid_static"),
            "--admin-dir", str(root / "raw" / "gaul_admin"),
            "--output-dir", str(root / "assembled"),
            "--skip-if-unchanged",
            "--force",
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        assert r.returncode == 0, f"Assembly failed:\n{r.stdout}\n{r.stderr}"
        assert "SKIP:" not in r.stdout, (
            "Assembly should NOT skip when --force is set"
        )

    def test_skip_records_ledger_entry(self, baseline: dict) -> None:
        """C-261: a skip must write an 'unchanged' ledger entry."""
        root = baseline["root"]

        r = _run_assembly(root, skip=True)
        assert r.returncode == 0, f"Assembly failed:\n{r.stdout}\n{r.stderr}"
        assert "SKIP:" in r.stdout, "Expected skip on unchanged inputs"

        import json as _json

        ledger_path = root / "assembled" / "ledger.jsonl"
        assert ledger_path.exists(), "Ledger file should exist after skip"
        entries = [
            _json.loads(line)
            for line in ledger_path.read_text().strip().split("\n")
        ]
        unchanged = [e for e in entries if e.get("outcome") == "unchanged"]
        assert len(unchanged) >= 1, (
            "Ledger should contain at least one 'unchanged' entry"
        )

    def test_corrupt_output_triggers_rebuild(self, baseline: dict) -> None:
        """C-262: truncated grid.npy must prevent skip."""
        root = baseline["root"]
        grid_path = root / "assembled" / "grid.npy"
        grid_path.write_bytes(b"CORRUPT")

        r = _run_assembly(root, skip=True)
        assert r.returncode == 0, f"Assembly failed:\n{r.stdout}\n{r.stderr}"
        assert "SKIP:" not in r.stdout, (
            "Assembly should NOT skip when output is corrupt"
        )

    def test_export_force_bypasses_skip(self, baseline: dict) -> None:
        """C-261: --force on export must prevent skip."""
        root = baseline["root"]
        cmd = [
            sys.executable,
            "scripts/export_zarr.py",
            "--input", str(root / "assembled"),
            "--skip-if-unchanged",
            "--force",
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        assert r.returncode == 0, f"Export failed:\n{r.stdout}\n{r.stderr}"
        assert "SKIP:" not in r.stdout, (
            "Export should NOT skip when --force is set"
        )

    def test_export_skip_records_ledger_entry(self, baseline: dict) -> None:
        """C-261: export skip must write an 'unchanged' ledger entry."""
        root = baseline["root"]

        r = _run_export(root, skip=True)
        assert r.returncode == 0, f"Export failed:\n{r.stdout}\n{r.stderr}"
        assert "SKIP:" in r.stdout, "Expected export skip on unchanged grid"

        import json as _json

        ledger_path = root / "assembled" / "export_ledger.jsonl"
        assert ledger_path.exists(), "Export ledger file should exist after skip"
        entries = [
            _json.loads(line)
            for line in ledger_path.read_text().strip().split("\n")
        ]
        unchanged = [e for e in entries if e.get("outcome") == "unchanged"]
        assert len(unchanged) >= 1, (
            "Export ledger should contain at least one 'unchanged' entry"
        )


VDEM_DECLARED = {"hold": {"max_months": 12, "last_observed_year": 2020}}


def _write_vdem(root: Path, ages: list[float], declared: dict = VDEM_DECLARED) -> None:
    """A compiled V-Dem grid over the first ``len(ages)`` UCDP months: one
    index and its age (#740), the same in a 2 × 2 block of cells."""
    grid_dir = root / "compiled" / "vdem"
    grid_dir.mkdir(parents=True, exist_ok=True)
    grid = np.full((len(ages), 360, 720, 2), np.nan, dtype=np.float32)
    for t, age in enumerate(ages):
        grid[t, 10:12, 10:12] = (0.5, age)
    np.save(grid_dir / "grid.npy", grid)
    np.save(grid_dir / "time_steps.npy", _mod.UCDP_MONTHS[: len(ages)])
    (grid_dir / "feature_names.json").write_text(
        json.dumps(["vdem_v2x_libdem", "vdem_age_months"]))
    _mod.write_compiled_provenance(grid_dir, declared)


# Four observed months (Jan-Apr 2020), then eight held.
HELD_AFTER_APRIL = [0.0] * 4 + [float(a) for a in range(1, 9)]


class TestVdemHeldMonthsInAssembly:
    """#740: assembly itself uses the age. Its bound is the last observed
    month, a hold past 12 months stops it before anything is written, and
    the declaration is carried and is an input to the skip."""

    def test_the_bound_is_the_last_observed_month(self, tmp_path: Path) -> None:
        generate(tmp_path)
        (tmp_path / "assembled").mkdir()
        _write_vdem(tmp_path, HELD_AFTER_APRIL)
        r = _run_assembly(tmp_path, vdem=True)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        record = json.loads((tmp_path / "assembled" / "provenance.json").read_text())
        # April 2020; the eight held months after it do not move the bound.
        assert record["last_valid_vdem_month_id"] == (2020 - 1980) * 12 + 4
        assert record["sources"]["vdem_viewpoint"] == VDEM_DECLARED

    def test_a_hold_past_twelve_months_writes_nothing(self, tmp_path: Path) -> None:
        from datafactory_provenance import compute_file_digest

        generate(tmp_path)
        (tmp_path / "assembled").mkdir()
        _write_vdem(tmp_path, HELD_AFTER_APRIL)
        assert _run_assembly(tmp_path, vdem=True).returncode == 0
        output = tmp_path / "assembled" / "grid.npy"
        before = compute_file_digest(output)
        _write_vdem(tmp_path, [0.0] * 11 + [13.0])
        r = _run_assembly(tmp_path, vdem=True)
        assert r.returncode == 1
        assert "13 months" in r.stdout
        assert compute_file_digest(output) == before

    def test_a_grid_without_an_age_is_refused(self, tmp_path: Path) -> None:
        generate(tmp_path)
        (tmp_path / "assembled").mkdir()
        _write_vdem(tmp_path, HELD_AFTER_APRIL)
        grid_dir = tmp_path / "compiled" / "vdem"
        (grid_dir / "feature_names.json").write_text(
            json.dumps(["vdem_v2x_libdem", "vdem_v2x_polyarchy"]))
        r = _run_assembly(tmp_path, vdem=True)
        assert r.returncode == 1
        assert "no vdem_age_months" in r.stdout

    def test_a_changed_hold_over_an_unchanged_grid_is_rebuilt(
        self, tmp_path: Path,
    ) -> None:
        generate(tmp_path)
        (tmp_path / "assembled").mkdir()
        _write_vdem(tmp_path, HELD_AFTER_APRIL)
        assert _run_assembly(tmp_path, vdem=True).returncode == 0
        changed = {"hold": {"max_months": 12, "last_observed_year": 2021}}
        _mod.write_compiled_provenance(tmp_path / "compiled" / "vdem", changed)
        r = _run_assembly(tmp_path, vdem=True, skip=True)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        assert "SKIP:" not in r.stdout
        record = json.loads((tmp_path / "assembled" / "provenance.json").read_text())
        assert record["sources"]["vdem_viewpoint"] == changed
