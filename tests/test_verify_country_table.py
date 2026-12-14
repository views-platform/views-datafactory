"""``scripts/verify_country_table.py``: the served country table compared
with the event files by a route that shares nothing with the compiler or
the reference export (ADR-058 clause 7).

Every case here has an event whose country is not the one a cell label
would give, so a table made from labels cannot pass by accident.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import verify_country_table as check  # noqa: E402

sys.path.remove(str(REPO / "scripts"))

JAN, FEB = 481, 482  # January and February 2020

#: (date, type of violence, deaths, country)
UCDP_ROWS = [
    ("2020-01-03", 1, 7, 1), ("2020-01-20", 1, 5, 2), ("2020-01-21", 3, 2, 2),
    ("2020-02-02", 1, 11, 1), ("2020-02-09", 2, 4, -1),
]
#: What those rows give, per (month, country): sb count, sb best, os best.
SERVED = {
    (JAN, 1): (1, 7, 0), (JAN, 2): (1, 5, 2),
    (FEB, 1): (1, 11, 0), (FEB, 2): (0, 0, 0),
}


def _ucdp(path: Path, rows: list[tuple] = UCDP_ROWS) -> Path:
    pq.write_table(pa.table({
        "date_month": [r[0] for r in rows],
        "type_of_violence": [r[1] for r in rows],
        "best": [r[2] for r in rows],
        "unit_gaul0_code": pa.array([r[3] for r in rows], type=pa.int32()),
    }), path)
    return path


def _served(path: Path, values: dict = SERVED, columns: tuple[str, ...] = (
    "ged_sb_count", "ged_sb_best", "ged_os_best",
)) -> Path:
    lines = [",".join(["month_id", "country_id", *columns])]
    lines += [
        ",".join(str(v) for v in (*key, *row)) for key, row in values.items()
    ]
    path.write_text("\n".join(lines) + "\n")
    return path


COLUMNS = ["ged_sb_count", "ged_sb_best", "ged_os_best"]


class TestUcdp:
    def test_a_table_that_follows_the_events_passes(self, tmp_path: Path) -> None:
        problems = check.check(
            _served(tmp_path / "c.csv"), _ucdp(tmp_path / "v.parquet"),
            None, None, COLUMNS,
        )
        assert problems == []

    def test_a_table_that_follows_the_labels_fails(self, tmp_path: Path) -> None:
        # the 5 deaths of country 2 counted for country 1, as a label would
        by_label = {**SERVED, (JAN, 1): (2, 12, 0), (JAN, 2): (0, 0, 2)}
        problems = check.check(
            _served(tmp_path / "c.csv", by_label), _ucdp(tmp_path / "v.parquet"),
            None, None, COLUMNS,
        )
        assert len(problems) == 2
        assert "ged_sb_best: 2 of 4 served values differ" in problems[1]
        assert "month 481, country_id 1: served 12.0, events 7.0" in problems[1]

    @pytest.mark.parametrize(("key", "row", "column"), [
        ((JAN, 2), (1, 5, 0), "ged_os_best"),   # a type of violence dropped
        ((JAN, 1), (2, 7, 0), "ged_sb_count"),  # a count off by one
        ((FEB, 2), (0, 4, 0), "ged_sb_best"),   # the event without a country
    ])
    def test_one_wrong_value_fails(
        self, tmp_path: Path, key: tuple, row: tuple, column: str,
    ) -> None:
        problems = check.check(
            _served(tmp_path / "c.csv", {**SERVED, key: row}),
            _ucdp(tmp_path / "v.parquet"), None, None, COLUMNS,
        )
        assert len(problems) == 1
        assert f"UCDP {column}: 1 of 4" in problems[0]

    def test_events_after_the_last_complete_month_are_zero(
        self, tmp_path: Path,
    ) -> None:
        bounded = {**SERVED, (FEB, 1): (0, 0, 0)}
        vp = _ucdp(tmp_path / "v.parquet")
        assert check.check(_served(tmp_path / "c.csv", bounded), vp, None, JAN,
                           COLUMNS) == []
        assert check.check(_served(tmp_path / "d.csv", SERVED), vp, None, JAN,
                           COLUMNS) != []
        assert check.check(_served(tmp_path / "e.csv", bounded), vp, None, None,
                           COLUMNS) != []

    def test_a_country_with_events_and_no_row_fails(self, tmp_path: Path) -> None:
        without = {k: v for k, v in SERVED.items() if k[1] != 2}
        problems = check.check(
            _served(tmp_path / "c.csv", without), _ucdp(tmp_path / "v.parquet"),
            None, None, COLUMNS,
        )
        assert any("have no served row (first: [(481, 2)]" in p for p in problems)

    def test_a_month_the_table_does_not_have_is_left_out(self, tmp_path: Path) -> None:
        rows = [*UCDP_ROWS, ("2031-05-01", 1, 50, 1)]
        assert check.check(
            _served(tmp_path / "c.csv"), _ucdp(tmp_path / "v.parquet", rows),
            None, None, COLUMNS,
        ) == []

    def test_a_served_event_column_it_cannot_add_up_is_a_problem(
        self, tmp_path: Path,
    ) -> None:
        problems = check.check(
            _served(tmp_path / "c.csv"), _ucdp(tmp_path / "v.parquet"),
            None, None, [*COLUMNS, "ged_new_thing"],
        )
        assert len(problems) == 1
        assert "['ged_new_thing'] have no second definition" in problems[0]

    def test_without_the_columns_every_defined_feature_must_be_served(
        self, tmp_path: Path,
    ) -> None:
        problems = check.check(
            _served(tmp_path / "c.csv"), _ucdp(tmp_path / "v.parquet"), None, None,
        )
        assert sorted(p.split(" has no column ")[1] for p in problems) == [
            "ged_ns_best", "ged_ns_count", "ged_os_count",
        ]

    def test_a_repeated_row_fails(self, tmp_path: Path) -> None:
        served = _served(tmp_path / "c.csv")
        served.write_text(served.read_text() + "481,1,1,7,0\n")
        problems = check.check(
            served, _ucdp(tmp_path / "v.parquet"), None, None, COLUMNS)
        assert "repeats a (month, country_id) row" in problems[0]

    def test_dates_as_dates_give_the_same_months(self, tmp_path: Path) -> None:
        import datetime

        table = pq.read_table(_ucdp(tmp_path / "v.parquet"))
        dates = pa.array(
            [datetime.date.fromisoformat(d) for d in table["date_month"].to_pylist()],
            type=pa.date32(),
        )
        pq.write_table(
            table.set_column(0, "date_month", dates), tmp_path / "v.parquet")
        assert check.check(
            _served(tmp_path / "c.csv"), tmp_path / "v.parquet", None, None,
            COLUMNS,
        ) == []


class TestAcled:
    def _files(self, tmp_path: Path, served: dict) -> tuple[Path, Path]:
        vp = tmp_path / "a.parquet"
        pq.write_table(pa.table({
            "event_date": ["2020-01-05", "2020-01-06", "2020-01-07", "2020-02-01"],
            "event_type": ["Battles", "Riots", "Battles", "Protests"],
            "fatalities": [3, 0, None, 1],
            "unit_gaul0_code": pa.array([1, 1, 2, 2], type=pa.int32()),
        }), vp)
        return vp, _served(tmp_path / "c.csv", served, (
            "acled_count", "acled_battles", "acled_riots", "acled_fatalities"))

    GOOD = {(JAN, 1): (2, 1, 1, 3), (JAN, 2): (1, 1, 0, 0),
            (FEB, 1): (0, 0, 0, 0), (FEB, 2): (1, 0, 0, 1)}
    COLUMNS = ("acled_count", "acled_battles", "acled_riots", "acled_fatalities")

    def test_counts_by_type_and_deaths(self, tmp_path: Path) -> None:
        vp, served = self._files(tmp_path, self.GOOD)
        assert check.check(served, None, vp, None, list(self.COLUMNS)) == []

    def test_a_battle_counted_for_the_other_country_fails(
        self, tmp_path: Path,
    ) -> None:
        bad = {**self.GOOD, (JAN, 1): (3, 2, 1, 3), (JAN, 2): (0, 0, 0, 0)}
        vp, served = self._files(tmp_path, bad)
        problems = check.check(served, None, vp, None, list(self.COLUMNS))
        assert [p.split(":")[0] for p in problems] == [
            "ACLED acled_count", "ACLED acled_battles"]

    def test_the_ucdp_bound_does_not_apply_to_acled(self, tmp_path: Path) -> None:
        vp, served = self._files(tmp_path, self.GOOD)
        assert check.check(served, None, vp, JAN, list(self.COLUMNS)) == []


class TestTheScript:
    def test_it_passes_and_fails_with_its_exit_code(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str],
    ) -> None:
        vp = _ucdp(tmp_path / "v.parquet")
        every = ("ged_sb_count", "ged_sb_best", "ged_ns_count", "ged_ns_best",
                 "ged_os_count", "ged_os_best")
        good = {(JAN, 1): (1, 7, 0, 0, 0, 0), (JAN, 2): (1, 5, 0, 0, 1, 2),
                (FEB, 1): (1, 11, 0, 0, 0, 0)}
        served = _served(tmp_path / "c.csv", good, every)
        assert check.main(["--served", str(served), "--ucdp-viewpoint", str(vp)]) == 0
        assert "PASS" in capsys.readouterr().out

        bad = _served(tmp_path / "d.csv", {**good, (JAN, 2): (1, 5, 0, 0, 1, 3)}, every)
        assert check.main(["--served", str(bad), "--ucdp-viewpoint", str(vp)]) == 1
        assert "FAIL: UCDP ged_os_best" in capsys.readouterr().err

    def test_without_an_event_file_it_does_not_pass(self, tmp_path: Path) -> None:
        assert check.main(["--served", str(_served(tmp_path / "c.csv"))]) == 2
