"""UCDP's last complete month is read from the update names (#757, #748).

ADR-052, amendment of 2026-12-13: candidate ``YY.0.M`` and .9 ``YY.9.M``
complete month M of 20YY; annual ``YY.1`` completes December of 20(YY-1).
Assembly takes the newest such month as ``last_valid_month_id``, zeroes
UCDP values after it, and the export publishes that value without
searching the grid again.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from datafactory_provenance import ucdp_bound_digest

_REPO = Path(__file__).resolve().parent.parent


def _load(name: str, path: Path):
    # Registered before it is executed: the scripts define dataclasses,
    # which look their module up in sys.modules while the class body runs.
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    sys.modules[name] = module
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


_assemble = _load(
    "_assemble_grid_for_bound_tests", _REPO / "scripts" / "assemble_grid.py",
)
_synthetic = _load(
    "_synthetic_data_for_bound_tests", _REPO / "scripts" / "generate_synthetic_data.py",
)
rule = _assemble.ucdp_last_complete_month_id


class TestTheNamingRule:
    def test_the_store_of_2026_12_02_ends_in_october(self) -> None:
        # The versions the served store recorded (#748): 562, not the 563
        # the old search published.
        versions = {
            "annual": ["26.1"],
            "candidate": [f"26.0.{m}" for m in range(1, 10)],
            "dot9": ["26.9.10"],
        }
        assert rule(versions) == 562

    def test_an_annual_update_completes_december_of_the_year_before(self) -> None:
        assert rule({"annual": ["25.1"]}) == (2024 - 1980) * 12 + 12

    def test_a_two_digit_month_and_a_zero_padded_month_are_read(self) -> None:
        assert rule({"candidate": ["26.0.10"]}) == 562
        assert rule({"candidate": ["26.0.01"]}) == (2026 - 1980) * 12 + 1

    def test_the_newest_month_named_wins_whatever_the_kind(self) -> None:
        assert rule({"dot9": ["26.9.2"], "candidate": ["26.0.3"]}) == 555

    @pytest.mark.parametrize("versions", [
        {"candidate": ["26.0"]},
        {"candidate": ["26.9.2"]},       # a .9 name under candidate
        {"dot9": ["26.0.2"]},            # a candidate name under dot9
        {"annual": ["26.1.1"]},
        {"candidate": ["26.0.13"]},
        {"candidate": ["26.0.0"]},
        {"candidate": ["v26.0.1"]},
        {"annual": ["25.1\n"]},         # $ alone would accept this
        {"dot9": ["26.9.2\n"]},
        {"candidate": [" 26.0.1"]},
    ])
    def test_a_name_the_rule_cannot_read_stops_the_run(self, versions) -> None:
        with pytest.raises(ValueError):
            rule(versions)

    def test_an_unknown_kind_stops_the_run(self) -> None:
        with pytest.raises(ValueError, match="no naming rule"):
            rule({"monthly": ["26.0.1"]})

    @pytest.mark.parametrize("versions", [{}, {"dot9": []}])
    def test_no_update_recorded_stops_the_run(self, versions) -> None:
        with pytest.raises(ValueError, match="no contributing update"):
            rule(versions)


def _run(script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, f"scripts/{script}", *args],
        capture_output=True, text=True, timeout=180, cwd=_REPO,
    )


def _assemble_args(root: Path) -> list[str]:
    return [
        "--ucdp-grid", str(root / "compiled"),
        "--acled-grid", str(root / "compiled" / "acled"),
        "--static-dir", str(root / "raw" / "priogrid_static"),
        "--admin-dir", str(root / "raw" / "gaul_admin"),
        "--output-dir", str(root / "assembled"),
    ]


@pytest.mark.synthetic
class TestThePipeline:
    """The synthetic UCDP versions name July 2020 (month 487), the last
    planted month. A stray UCDP value is planted in August, as an event
    ending after its update's month would be, and an ACLED value in the
    same month to show only UCDP is cut. ACLED is declared delivered far
    enough for August to be its own complete month (its rule is tested in
    test_acled_delivered_through.py)."""

    STRAY_IDX = 7      # August 2020 on the UCDP axis
    ACLED_AUG = 4      # August 2020 on the ACLED axis (starts April)

    @pytest.fixture
    def root(self, tmp_path: Path) -> Path:
        _synthetic.generate(tmp_path)
        ucdp_dir = tmp_path / "compiled"
        grid = np.load(ucdp_dir / "grid.npy")
        grid[self.STRAY_IDX, _synthetic.ROW_A, _synthetic.COL_A, 0] = 3.0
        np.save(ucdp_dir / "grid.npy", grid)
        _synthetic.write_compiled_provenance(ucdp_dir, _synthetic.UCDP_VIEWPOINT)
        acled_dir = ucdp_dir / "acled"
        acled = np.load(acled_dir / "grid.npy")
        acled[self.ACLED_AUG, _synthetic.ROW_A, _synthetic.COL_A, 0] = 5.0
        np.save(acled_dir / "grid.npy", acled)
        _synthetic.write_compiled_provenance(acled_dir, {
            **_synthetic.ACLED_VIEWPOINT,
            "acled_newest_event_per_year": {"2020": "2020-09-30"},
        })
        r = _run("assemble_grid.py", *_assemble_args(tmp_path))
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        return tmp_path

    def test_assembly_declares_the_month_the_names_give(self, root: Path) -> None:
        prov = json.loads((root / "assembled" / "provenance.json").read_text())
        assert prov["last_valid_month_id"] == 487
        assert prov["sources"]["ucdp_bound_digest"]

    def test_ucdp_values_after_it_are_zero_and_nothing_else_is(
        self, root: Path,
    ) -> None:
        grid = np.load(root / "assembled" / "grid.npy", mmap_mode="r")
        names = json.loads((root / "assembled" / "feature_names.json").read_text())
        ucdp = [i for i, n in enumerate(names) if n.startswith("ged_")]
        acled_count = names.index("acled_count")
        r, c = _synthetic.ROW_A, _synthetic.COL_A
        assert not np.any(grid[self.STRAY_IDX:, :, :, ucdp])
        assert grid[6, r, c, ucdp[0]] == 11.0       # July, kept
        assert grid[self.STRAY_IDX, r, c, acled_count] == 5.0

    def test_the_export_publishes_it_without_searching(self, root: Path) -> None:
        r = _run("export_zarr.py", "--input", str(root / "assembled"))
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        store = root / "assembled" / "grid.zarr"
        zmeta = json.loads((store / ".zmetadata").read_text())
        attrs = zmeta["metadata"][".zattrs"]
        assert attrs["last_valid_month_id"] == 487
        assert attrs["last_valid_date"] == "2020-07"

    def test_an_assembly_from_before_the_rule_is_rebuilt_not_skipped(
        self, root: Path,
    ) -> None:
        # Inputs unchanged, but the previous output records no bound: it was
        # assembled under the old search, so its grid was never cut.
        prov_path = root / "assembled" / "provenance.json"
        prov = json.loads(prov_path.read_text())
        del prov["sources"]["ucdp_bound_digest"]
        prov_path.write_text(json.dumps(prov))
        r = _run("assemble_grid.py", *_assemble_args(root), "--skip-if-unchanged")
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        assert "SKIP:" not in r.stdout
        assert "ucdp_bound_digest" in r.stdout

    def test_the_export_refuses_a_bound_off_its_time_axis(
        self, root: Path,
    ) -> None:
        # Provenance that vouches for a month the store does not hold: a
        # consumer cutting history there would cut at a month that is not
        # in the store. Refused before the grid is scanned; no store left.
        prov_path = root / "assembled" / "provenance.json"
        prov = json.loads(prov_path.read_text())
        prov["last_valid_month_id"] = 600
        prov["sources"]["ucdp_bound_digest"] = ucdp_bound_digest(600)
        prov_path.write_text(json.dumps(prov))
        r = _run("export_zarr.py", "--input", str(root / "assembled"))
        assert r.returncode == 1, f"{r.stdout}\n{r.stderr}"
        assert "not on the store's time axis" in r.stdout
        assert not (root / "assembled" / "grid.zarr").exists()

    def test_a_bound_off_the_time_axis_stops_assembly(self, tmp_path: Path) -> None:
        _synthetic.generate(tmp_path)
        ucdp_dir = tmp_path / "compiled"
        beyond = {**_synthetic.UCDP_VIEWPOINT, "ucdp_versions": {"dot9": ["26.9.2"]}}
        _synthetic.write_compiled_provenance(ucdp_dir, beyond)
        r = _run("assemble_grid.py", *_assemble_args(tmp_path))
        assert r.returncode == 1
        assert "not on the UCDP grid's time axis" in r.stdout
        assert not (tmp_path / "assembled" / "grid.npy").exists()
