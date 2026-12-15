"""ACLED is delivered through a date read from the fetch (#823).

ADR-052, amendment of 2026-12-15: the delivered-through date is the newest
ACLED event date held, minus 7 days; where the years held do not all reach
their own 31 December, the newest event date is taken from the oldest year
that does not. ``last_valid_acled_month_id`` is the last month that ended on
or before that date, and the monthly store holds zero for ACLED after it.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from datafactory_provenance import acled_bound_digest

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
    "_assemble_grid_for_acled_tests", _REPO / "scripts" / "assemble_grid.py",
)
_synthetic = _load(
    "_synthetic_data_for_acled_tests",
    _REPO / "scripts" / "generate_synthetic_data.py",
)
held = _assemble.acled_newest_event_held
through = _assemble.acled_delivered_through
month_of = _assemble.acled_last_complete_month_id

#: A fetch later than every event date used below.
FETCHED = {"2026_2026": "2027-02-01T00:00:00+00:00"}


def _month(year: int, month: int) -> int:
    return (year - 1980) * 12 + month


class TestTheDate:
    def test_seven_days_before_the_newest_event(self) -> None:
        assert through(date(2026, 7, 17)) == date(2026, 7, 10)

    def test_it_crosses_a_month_and_a_year(self) -> None:
        assert through(date(2026, 3, 4)) == date(2026, 2, 25)
        assert through(date(2027, 1, 3)) == date(2026, 12, 27)


class TestTheMonth:
    """The last month that ended on or before the date."""

    @pytest.mark.parametrize(
        ("newest_event", "year", "month"),
        [
            # The fetch of 21 July 2026: June, with or without the 7 days.
            (date(2026, 7, 17), 2026, 6),
            # The fetch of 11 November 2026: 30 October, one day short of
            # October's end. September, not October: this is the case the
            # 7 days decide.
            (date(2026, 11, 6), 2026, 9),
            # A month ending exactly on the date is named...
            (date(2026, 8, 7), 2026, 7),
            # ...and one ending the day after is not.
            (date(2026, 8, 6), 2026, 6),
            # February of a leap year ends on the 29th.
            (date(2028, 3, 7), 2028, 2),
            (date(2028, 3, 6), 2028, 1),
            # Across the year end, both ways.
            (date(2027, 1, 7), 2026, 12),
            (date(2027, 1, 6), 2026, 11),
            (date(2027, 2, 5), 2026, 12),
        ],
    )
    def test_the_month_a_newest_event_gives(
        self, newest_event: date, year: int, month: int,
    ) -> None:
        assert month_of(through(newest_event)) == _month(year, month)


class TestTheNewestEventHeld:
    def test_one_year_gives_its_newest_event(self) -> None:
        assert held({"2026": "2026-12-04"}, FETCHED) == date(2026, 12, 4)

    def test_whole_years_before_it_do_not_change_that(self) -> None:
        per_year = {
            "2026": "2026-12-04", "2024": "2024-12-31", "2025": "2025-12-31",
        }
        assert held(per_year, FETCHED) == date(2026, 12, 4)

    def test_at_a_year_change_the_old_year_decides_until_it_is_whole(
        self,
    ) -> None:
        # In January the new year holds events while the old year was last
        # fetched in December. We do not hold December whole, so the newest
        # January event says nothing about it.
        per_year = {"2026": "2026-12-11", "2027": "2027-01-08"}
        assert held(per_year, FETCHED) == date(2026, 12, 11)
        assert month_of(through(held(per_year, FETCHED))) == _month(2026, 11)
        # Once the old year has been fetched again and reaches its end:
        per_year = {"2026": "2026-12-31", "2027": "2027-01-08"}
        assert held(per_year, FETCHED) == date(2027, 1, 8)
        assert month_of(through(held(per_year, FETCHED))) == _month(2026, 12)

    def test_a_year_is_whole_only_when_it_reaches_31_december(self) -> None:
        # One day short is short: the old year decides.
        per_year = {"2026": "2026-12-30", "2027": "2027-01-08"}
        assert held(per_year, FETCHED) == date(2026, 12, 30)

    def test_the_oldest_year_that_falls_short_decides(self) -> None:
        per_year = {
            "2024": "2024-12-31", "2025": "2025-11-28", "2026": "2026-12-20",
            "2027": "2027-01-08",
        }
        assert held(per_year, FETCHED) == date(2025, 11, 28)

    def test_a_year_with_no_event_is_a_gap(self) -> None:
        per_year = {"2024": "2024-12-31", "2026": "2026-06-05"}
        assert held(per_year, FETCHED) == date(2024, 12, 31)

    @pytest.mark.parametrize(
        ("per_year", "message"),
        [
            ({}, "does not say how far ACLED's data reaches"),
            ({"2026": "04/12/2026"}, "cannot be read as a year and a date"),
            ({"this year": "2026-12-04"}, "cannot be read as a year and a date"),
            ({"2025": "2026-12-04"}, "which is another year"),
        ],
    )
    def test_a_declaration_the_rule_cannot_read_stops_the_run(
        self, per_year: dict, message: str,
    ) -> None:
        with pytest.raises(ValueError, match=message):
            held(per_year, FETCHED)

    @pytest.mark.parametrize(
        "fetched",
        [{}, {"2026_2026": "2026-12-14T04:55:00"}, {"2026_2026": "yesterday"}],
    )
    def test_without_a_readable_fetch_time_the_date_is_not_given(
        self, fetched: dict,
    ) -> None:
        with pytest.raises(ValueError, match="no readable fetch time"):
            held({"2026": "2026-12-04"}, fetched)

    def test_an_event_dated_after_the_newest_fetch_is_refused(self) -> None:
        # No event can be dated after it was fetched: one carries a wrong
        # date, and it would push the delivered-through date forward.
        fetched = {
            "2020_2025": "2026-06-29T06:53:00+00:00",
            "2026_2026": "2026-12-14T04:55:00+00:00",
        }
        assert held({"2026": "2026-12-14"}, fetched) == date(2026, 12, 14)
        with pytest.raises(ValueError, match="later than its newest fetch"):
            held({"2026": "2026-12-15"}, fetched)

    def test_the_newest_fetch_is_the_one_compared_with(self) -> None:
        # Compared as instants: the older batch's fetch does not refuse an
        # event the newer batch delivered.
        fetched = {
            "2026_2026": "2026-12-14T04:55:00+00:00",
            "2020_2025": "2026-06-29T06:53:00+00:00",
        }
        assert held({"2026": "2026-12-04"}, fetched) == date(2026, 12, 4)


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


def _declare(root: Path, **overrides: object) -> None:
    _synthetic.write_compiled_provenance(
        root / "compiled" / "acled", {**_synthetic.ACLED_VIEWPOINT, **overrides},
    )


@pytest.mark.synthetic
class TestThePipeline:
    """The synthetic ACLED viewpoint declares its newest event on Friday
    7 August 2020, so ACLED is delivered through 31 July and its last
    complete month is July 2020 (month 487). ACLED values are planted in
    August and September, as the weeks of a month delivered in part would
    be."""

    JULY, AUGUST = 6, 7          # on the assembled time axis
    ACLED_AUG, ACLED_SEP = 4, 5  # on the ACLED axis, which starts in April

    @pytest.fixture
    def root(self, tmp_path: Path) -> Path:
        _synthetic.generate(tmp_path)
        acled_dir = tmp_path / "compiled" / "acled"
        acled = np.load(acled_dir / "grid.npy")
        r, c = _synthetic.ROW_A, _synthetic.COL_A
        acled[self.ACLED_AUG, r, c, 0] = 5.0
        acled[self.ACLED_SEP, r, c, 1] = 2.0
        np.save(acled_dir / "grid.npy", acled)
        _declare(tmp_path)
        result = _run("assemble_grid.py", *_assemble_args(tmp_path))
        assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
        return tmp_path

    def test_assembly_declares_the_date_and_the_month(self, root: Path) -> None:
        prov = json.loads((root / "assembled" / "provenance.json").read_text())
        assert prov["acled_delivered_through"] == "2020-07-31"
        assert prov["last_valid_acled_month_id"] == 487
        assert prov["sources"]["acled_bound_digest"] == acled_bound_digest(
            "2020-07-31", 487,
        )

    def test_acled_values_after_it_are_zero_and_nothing_else_is(
        self, root: Path,
    ) -> None:
        grid = np.load(root / "assembled" / "grid.npy", mmap_mode="r")
        names = json.loads((root / "assembled" / "feature_names.json").read_text())
        acled = [i for i, n in enumerate(names) if n.startswith("acled_")]
        ucdp = [i for i, n in enumerate(names) if n.startswith("ged_")]
        r, c = _synthetic.ROW_A, _synthetic.COL_A
        assert not np.any(grid[self.AUGUST:, :, :, acled])
        assert grid[self.JULY, r, c, acled[0]] == 6.0      # July, kept
        assert grid[self.JULY, r, c, ucdp[0]] == 11.0      # UCDP untouched

    def test_one_more_week_of_delivery_keeps_august(self, tmp_path: Path) -> None:
        # Newest event 7 September: delivered through 31 August. August is
        # kept and September is still cut.
        _synthetic.generate(tmp_path)
        acled_dir = tmp_path / "compiled" / "acled"
        acled = np.load(acled_dir / "grid.npy")
        r, c = _synthetic.ROW_A, _synthetic.COL_A
        acled[self.ACLED_AUG, r, c, 0] = 5.0
        acled[self.ACLED_SEP, r, c, 1] = 2.0
        np.save(acled_dir / "grid.npy", acled)
        _declare(tmp_path, acled_newest_event_per_year={"2020": "2020-09-07"})
        result = _run("assemble_grid.py", *_assemble_args(tmp_path))
        assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
        grid = np.load(tmp_path / "assembled" / "grid.npy", mmap_mode="r")
        names = json.loads(
            (tmp_path / "assembled" / "feature_names.json").read_text(),
        )
        acled_idx = [i for i, n in enumerate(names) if n.startswith("acled_")]
        assert grid[self.AUGUST, r, c, acled_idx[0]] == 5.0
        assert not np.any(grid[self.AUGUST + 1:, :, :, acled_idx])
        prov = json.loads((tmp_path / "assembled" / "provenance.json").read_text())
        assert prov["last_valid_acled_month_id"] == 488

    def test_the_export_publishes_the_date_and_the_month(self, root: Path) -> None:
        result = _run("export_zarr.py", "--input", str(root / "assembled"))
        assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
        zmeta = json.loads(
            (root / "assembled" / "grid.zarr" / ".zmetadata").read_text(),
        )
        attrs = zmeta["metadata"][".zattrs"]
        assert attrs["acled_delivered_through"] == "2020-07-31"
        assert attrs["last_valid_month_ids"]["last_valid_acled_month_id"] == 487
        assert attrs["acled_viewpoint"]["acled_newest_event_per_year"] == {
            "2020": "2020-08-07",
        }

    def test_an_assembly_from_before_the_rule_is_rebuilt_not_skipped(
        self, root: Path,
    ) -> None:
        # Inputs unchanged, but the previous output records no ACLED bound:
        # it was assembled under the old search, so its grid was never cut.
        prov_path = root / "assembled" / "provenance.json"
        prov = json.loads(prov_path.read_text())
        del prov["sources"]["acled_bound_digest"]
        prov_path.write_text(json.dumps(prov))
        result = _run(
            "assemble_grid.py", *_assemble_args(root), "--skip-if-unchanged",
        )
        assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
        assert "SKIP:" not in result.stdout
        assert "acled_bound_digest" in result.stdout

    @pytest.mark.parametrize(
        "damage", ["no_digest", "other_month", "month_as_text", "no_date"],
    )
    def test_the_export_refuses_a_record_from_before_the_rule(
        self, root: Path, damage: str,
    ) -> None:
        prov_path = root / "assembled" / "provenance.json"
        prov = json.loads(prov_path.read_text())
        if damage == "no_digest":
            del prov["sources"]["acled_bound_digest"]
        elif damage == "other_month":
            prov["last_valid_acled_month_id"] = 488
        elif damage == "month_as_text":
            # The digest is of the value's text, so "487" would match it.
            prov["last_valid_acled_month_id"] = "487"
        else:
            del prov["acled_delivered_through"]
        prov_path.write_text(json.dumps(prov))
        result = _run("export_zarr.py", "--input", str(root / "assembled"))
        assert result.returncode == 1, f"{result.stdout}\n{result.stderr}"
        assert "no delivered-through date declared" in result.stdout
        assert not (root / "assembled" / "grid.zarr").exists()

    def test_a_viewpoint_from_before_the_rule_stops_assembly(
        self, tmp_path: Path,
    ) -> None:
        _synthetic.generate(tmp_path)
        declaration = {
            k: v for k, v in _synthetic.ACLED_VIEWPOINT.items()
            if k != "acled_newest_event_per_year"
        }
        _synthetic.write_compiled_provenance(
            tmp_path / "compiled" / "acled", declaration,
        )
        result = _run("assemble_grid.py", *_assemble_args(tmp_path))
        assert result.returncode == 1
        assert "does not say how far ACLED's data reaches" in result.stdout
        assert not (tmp_path / "assembled" / "grid.npy").exists()

    def test_a_month_before_acleds_first_stops_assembly(
        self, tmp_path: Path,
    ) -> None:
        # Delivered through 13 April: the last complete month is March,
        # and the ACLED grid starts in April. No complete month to publish.
        _synthetic.generate(tmp_path)
        _declare(tmp_path, acled_newest_event_per_year={"2020": "2020-04-20"})
        result = _run("assemble_grid.py", *_assemble_args(tmp_path))
        assert result.returncode == 1
        assert "is not among the months the ACLED grid covers" in result.stdout
        assert not (tmp_path / "assembled" / "grid.npy").exists()

    def test_a_month_after_the_acled_grids_last_stops_assembly(
        self, tmp_path: Path,
    ) -> None:
        # The ACLED grid ends in September. Delivered through 1 December
        # would name November: two months the grid does not hold would be
        # published as valid zeros.
        _synthetic.generate(tmp_path)
        _declare(tmp_path, acled_newest_event_per_year={"2020": "2020-12-08"})
        result = _run("assemble_grid.py", *_assemble_args(tmp_path))
        assert result.returncode == 1
        assert "is not among the months the ACLED grid covers" in result.stdout
        assert "2020-04 to 2020-09" in result.stdout
        assert not (tmp_path / "assembled" / "grid.npy").exists()

    @pytest.mark.parametrize(
        ("newest_event", "month", "kept"),
        [
            # ACLED's first month, April, is the last complete one: kept,
            # and everything after it cut, the planted July value too.
            ("2020-05-07", 484, 3),
            # ACLED's last month, September: nothing is cut.
            ("2020-10-07", 489, 8),
        ],
    )
    def test_the_first_and_the_last_month_of_the_acled_grid_are_accepted(
        self, tmp_path: Path, newest_event: str, month: int, kept: int,
    ) -> None:
        _synthetic.generate(tmp_path)
        acled_dir = tmp_path / "compiled" / "acled"
        acled = np.load(acled_dir / "grid.npy")
        r, c = _synthetic.ROW_A, _synthetic.COL_A
        acled[self.ACLED_SEP, r, c, 1] = 2.0
        np.save(acled_dir / "grid.npy", acled)
        _declare(tmp_path, acled_newest_event_per_year={"2020": newest_event})
        result = _run("assemble_grid.py", *_assemble_args(tmp_path))
        assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
        prov = json.loads((tmp_path / "assembled" / "provenance.json").read_text())
        assert prov["last_valid_acled_month_id"] == month
        grid = np.load(tmp_path / "assembled" / "grid.npy", mmap_mode="r")
        names = json.loads(
            (tmp_path / "assembled" / "feature_names.json").read_text(),
        )
        acled_idx = [i for i, n in enumerate(names) if n.startswith("acled_")]
        assert grid[3, r, c, acled_idx[0]] == 4.0          # April, kept
        assert not np.any(grid[kept + 1:, :, :, acled_idx])
        september = grid[8, r, c, acled_idx[1]]
        assert september == (2.0 if kept == 8 else 0.0)

    def test_the_year_that_decides_is_named_when_it_is_not_the_newest(
        self, tmp_path: Path,
    ) -> None:
        _synthetic.generate(tmp_path)
        _declare(tmp_path, acled_newest_event_per_year={
            "2020": "2020-08-07", "2021": "2021-01-08",
        })
        result = _run("assemble_grid.py", *_assemble_args(tmp_path))
        assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
        assert "but 2020 decides the delivered-through date" in result.stdout
        _declare(tmp_path)
        result = _run("assemble_grid.py", *_assemble_args(tmp_path))
        assert "decides the delivered-through date" not in result.stdout

    def test_a_newest_event_that_is_not_a_friday_is_reported(
        self, tmp_path: Path, root: Path,
    ) -> None:
        assert "not a Friday" not in _run(
            "assemble_grid.py", *_assemble_args(root),
        ).stdout
        # Thursday 6 August 2020.
        _declare(root, acled_newest_event_per_year={"2020": "2020-08-06"})
        result = _run("assemble_grid.py", *_assemble_args(root))
        assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
        assert "2020-08-06 is a Thursday, not a Friday" in result.stdout
