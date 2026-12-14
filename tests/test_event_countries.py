"""The check of the events' own countries against the source's own
country field (ADR-058 clause 7, story 1b of #775), and its place in the
monthly run.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import verify_event_countries as ver  # noqa: E402


def _world(share_abroad: float, n_countries: int = 40) -> dict:
    """Each source country has 1,000 events, a share of them next door."""
    counts: dict[tuple[str, int], int] = {}
    for c in range(n_countries):
        abroad = round(1000 * share_abroad)
        counts[(f"country {c}", 100 + c)] = 1000 - abroad
        if abroad:
            counts[(f"country {c}", 100 + (c + 1) % n_countries)] = abroad
    return counts


class TestTheJudgement:
    def test_three_percent_abroad_passes_a_six_percent_bound(self) -> None:
        failures, stats = ver.judge(_world(0.03), max_disagreement=0.06)
        assert failures == []
        assert stats["disagreement"] == pytest.approx(0.03)

    def test_the_label_of_the_cell_fails_the_same_bound(self) -> None:
        # 9% abroad is what the cell-label rule measured on UCDP.
        failures, _ = ver.judge(_world(0.09), max_disagreement=0.06)
        assert len(failures) == 1
        assert "another GAUL country" in failures[0]

    def test_everything_in_one_country_fails_although_it_agrees_with_itself(
        self,
    ) -> None:
        counts = {(f"country {c}", 100): 1000 for c in range(40)}
        failures, stats = ver.judge(counts, max_disagreement=0.06)
        assert stats["disagreement"] == 0.0
        assert any("GAUL countries between them" in f for f in failures)

    def test_no_units_at_all_fails_although_it_agrees_with_itself(self) -> None:
        counts = {(f"country {c}", ver.NO_UNIT): 1000 for c in range(40)}
        failures, stats = ver.judge(counts, max_disagreement=0.06)
        assert stats["disagreement"] == 0.0
        assert any("have no unit; the bound" in f for f in failures)
        assert any("no unit at all" in f for f in failures)

    def test_one_source_country_wholly_without_units_fails(self) -> None:
        counts = _world(0.0)
        del counts[("country 7", 107)]
        counts[("country 7", ver.NO_UNIT)] = 25
        failures, _ = ver.judge(counts, max_disagreement=0.06,
                                max_without_unit=0.5)
        assert failures == ["most events of ['country 7'] have no unit at all"]

    def test_a_source_country_with_a_handful_of_events_is_not_judged(self) -> None:
        counts = _world(0.0)
        counts[("an island", ver.NO_UNIT)] = ver.MIN_EVENTS_TO_JUDGE - 1
        failures, stats = ver.judge(counts, max_disagreement=0.06)
        assert failures == []
        assert stats["judged_source_countries"] == 40

    def test_no_events_fails(self) -> None:
        failures, _ = ver.judge({}, max_disagreement=0.06)
        assert failures == ["there are no events"]

    def test_a_tie_for_home_goes_to_the_lower_code(self) -> None:
        counts = {("a", 7): 50, ("a", 3): 50}
        _, stats = ver.judge(counts, max_disagreement=1.0)
        assert stats["disagreement"] == 0.5
        assert stats["distinct_homes"] == 1


def _write_viewpoint(path: Path, rows: list[tuple[int, str | None, int]]) -> Path:
    pq.write_table(pa.table({
        "id": [r[0] for r in rows],
        "country": [r[1] for r in rows],
        "unit_gaul0_code": pa.array([r[2] for r in rows], type=pa.int32()),
        "best": [1] * len(rows),
    }), path)
    return path


def _events(share_abroad: float, n_countries: int = 30) -> list[tuple]:
    rows, event = [], 0
    for c in range(n_countries):
        for k in range(100):
            abroad = k < round(100 * share_abroad)
            unit = 100 + ((c + 1) % n_countries if abroad else c)
            rows.append((event, f"country {c}", unit))
            event += 1
    return rows


class TestOnAViewpoint:
    def test_it_passes_events_that_lie_where_the_source_says(
        self, tmp_path: Path,
    ) -> None:
        path = _write_viewpoint(tmp_path / "vp.parquet", _events(0.03))
        assert ver.main(["--viewpoint", str(path), "--max-disagreement", "0.06"]) == 0

    def test_it_fails_when_the_bound_is_exceeded(self, tmp_path: Path) -> None:
        path = _write_viewpoint(tmp_path / "vp.parquet", _events(0.09))
        assert ver.main(["--viewpoint", str(path), "--max-disagreement", "0.06"]) == 1

    def test_an_event_counts_once_however_many_rows_it_has(
        self, tmp_path: Path,
    ) -> None:
        rows = _events(0.03)
        # the events that lie abroad are spread over 50 rows each; counted
        # by row they would be most of the file
        spread = [r for r in rows if r[2] != 100 + int(r[1].split()[1])]
        rows += [r for r in spread for _ in range(49)]
        path = _write_viewpoint(tmp_path / "vp.parquet", rows)
        assert ver.main(["--viewpoint", str(path), "--max-disagreement", "0.06"]) == 0

    def test_it_fails_an_event_with_rows_in_two_countries(
        self, tmp_path: Path,
    ) -> None:
        rows = _events(0.0)
        rows.append((rows[0][0], rows[0][1], 999))
        path = _write_viewpoint(tmp_path / "vp.parquet", rows)
        assert ver.main(["--viewpoint", str(path), "--max-disagreement", "0.06"]) == 1

    def test_it_fails_events_without_a_source_country(self, tmp_path: Path) -> None:
        rows = _events(0.0)
        rows.append((10**6, None, 100))
        path = _write_viewpoint(tmp_path / "vp.parquet", rows)
        assert ver.main(["--viewpoint", str(path), "--max-disagreement", "0.06"]) == 1

    def test_the_id_column_can_be_named(self, tmp_path: Path) -> None:
        table = pq.read_table(_write_viewpoint(tmp_path / "vp.parquet", _events(0.0)))
        table = table.rename_columns(
            ["event_id_cnty" if n == "id" else n for n in table.column_names],
        )
        pq.write_table(table, tmp_path / "acled.parquet")
        assert ver.main(["--viewpoint", str(tmp_path / "acled.parquet"),
                         "--id-field", "event_id_cnty",
                         "--max-disagreement", "0.06"]) == 0

    def test_a_failed_drill_stops_a_real_check(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        path = _write_viewpoint(tmp_path / "vp.parquet", _events(0.0))
        monkeypatch.setattr(ver, "_self_test", lambda: 1)
        assert ver.main(["--viewpoint", str(path), "--max-disagreement", "0.06"]) == 1

    def test_the_drill_passes(self) -> None:
        assert ver.main(["--self-test"]) == 0


class TestTheMonthlyRun:
    """Where the three scripts sit in the run. A check that is not run
    protects nothing."""

    def _positions(self, text: str, *needles: str) -> list[int]:
        positions = []
        for needle in needles:
            found = text.find(needle)
            assert found != -1, f"{needle} is not in the script"
            positions.append(found)
        return positions

    def test_ucdp_units_are_made_checked_used_and_compared_in_that_order(
        self,
    ) -> None:
        text = (REPO / "scripts" / "refresh_pipeline.sh").read_text()
        positions = self._positions(
            text,
            "consolidate_ucdp.py",
            "generate_event_units.py",
            "verify_event_units.py",
            "build_viewpoint.py --profile",
            "verify_event_countries.py",
            "compile_grid.py --source",
        )
        assert positions == sorted(positions)
        assert re.search(
            r'build_viewpoint\.py --profile "\$VIEWPOINT_PROFILE" \\\n'
            r'\s+--event-units "\$UCDP_EVENT_UNITS"', text,
        )
        # the same supplement the cell labels are generated with
        supplement = re.search(
            r"generate_area_majority_gaul\.py.*?--supplement (\S+)", text, re.S,
        )
        assert supplement is not None
        assert f'GAUL_SUPPLEMENT="{supplement.group(1)}"' in text

    def test_acled_units_are_made_checked_used_and_compared_in_that_order(
        self,
    ) -> None:
        text = (REPO / "scripts" / "run_acled_pipeline.py").read_text()
        positions = self._positions(
            text,
            "generate_event_units.main(",
            "verify_event_units.main(",
            "event_units_path=event_units_path",
            "build_acled_v1(vp_config)",
            "verify_event_countries.main(",
        )
        assert positions == sorted(positions)
