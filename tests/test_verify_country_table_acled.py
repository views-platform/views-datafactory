"""``scripts/verify_country_table.py``: the ACLED event types one by one, and
the script's own bound option. Each test fails when the definition or the
option it names is dropped.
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

JAN, FEB = 481, 482
TYPES = {
    "acled_battles": "Battles",
    "acled_explosions": "Explosions/Remote violence",
    "acled_vac": "Violence against civilians",
    "acled_protests": "Protests",
    "acled_riots": "Riots",
    "acled_strategic": "Strategic developments",
}
COLUMNS = ["acled_count", *TYPES, "acled_fatalities"]


def _served(path: Path, values: dict, columns: list[str]) -> Path:
    lines = [",".join(["month_id", "country_id", *columns])]
    lines += [",".join(str(v) for v in (*key, *row)) for key, row in values.items()]
    path.write_text("\n".join(lines) + "\n")
    return path


def _acled(path: Path) -> Path:
    # one event of each type, each in its own country (1..6), 10 + country deaths
    pq.write_table(
        pa.table(
            {
                "event_date": ["2020-01-05"] * 6,
                "event_type": list(TYPES.values()),
                "fatalities": [11, 12, 13, 14, 15, 16],
                "unit_gaul0_code": pa.array([1, 2, 3, 4, 5, 6], type=pa.int32()),
            }
        ),
        path,
    )
    return path


def _good() -> dict:
    out = {}
    for position, name in enumerate(TYPES):
        country = position + 1
        out[(JAN, country)] = (1, *(1 if n == name else 0 for n in TYPES), 10 + country)
    return out


# V14, V14b, V14c: each ACLED type is its own column.
def test_every_acled_event_type_has_its_own_column(tmp_path: Path) -> None:
    vp = _acled(tmp_path / "a.parquet")
    assert (
        check.check(
            _served(tmp_path / "c.csv", _good(), COLUMNS), None, vp, None, COLUMNS
        )
        == []
    )


@pytest.mark.parametrize("column", list(TYPES))
def test_an_acled_type_counted_in_another_column_fails(
    tmp_path: Path, column: str
) -> None:
    vp = _acled(tmp_path / "a.parquet")
    bad = _good()
    position = list(TYPES).index(column)
    other = (position + 1) % len(TYPES)
    row = list(bad[(JAN, position + 1)])
    row[1 + position], row[1 + other] = 0, 1  # the event counted as the next type
    bad[(JAN, position + 1)] = tuple(row)
    problems = check.check(
        _served(tmp_path / "c.csv", bad, COLUMNS), None, vp, None, COLUMNS
    )
    assert sorted(p.split(":")[0] for p in problems) == sorted(
        [f"ACLED {column}", f"ACLED {list(TYPES)[other]}"]
    )


def _acled_two_months(path: Path) -> Path:
    # Country 1: a battle in January with 3 deaths, one in February with 5.
    pq.write_table(
        pa.table(
            {
                "event_date": ["2020-01-05", "2020-02-07"],
                "event_type": ["Battles", "Battles"],
                "fatalities": [3, 5],
                "unit_gaul0_code": pa.array([1, 1], type=pa.int32()),
            }
        ),
        path,
    )
    return path


def _battles(count: int, deaths: int) -> tuple:
    return (count, count, 0, 0, 0, 0, 0, deaths)


# ACLED's own last valid month reaches the comparison (ADR-052, amendment of
# 2026-12-15): the tables hold zero for ACLED after it, and the event file
# does not. Without the month the same table is a difference; and UCDP's
# month is not ACLED's.
def test_acled_events_after_acleds_last_valid_month_are_left_out(
    tmp_path: Path,
) -> None:
    vp = _acled_two_months(tmp_path / "a.parquet")
    cut = _served(
        tmp_path / "c.csv",
        {(JAN, 1): _battles(1, 3), (FEB, 1): _battles(0, 0)},
        COLUMNS,
    )
    assert check.check(cut, None, vp, None, COLUMNS, acled_last_month=JAN) == []
    assert check.check(cut, None, vp, None, COLUMNS) != []
    assert check.check(cut, None, vp, JAN, COLUMNS) != []


def test_a_table_cut_too_early_for_acled_is_a_difference(tmp_path: Path) -> None:
    vp = _acled_two_months(tmp_path / "a.parquet")
    cut = _served(
        tmp_path / "c.csv",
        {(JAN, 1): _battles(1, 3), (FEB, 1): _battles(0, 0)},
        COLUMNS,
    )
    problems = check.check(cut, None, vp, None, COLUMNS, acled_last_month=FEB)
    assert problems and all(p.startswith("ACLED ") for p in problems)


def test_the_script_takes_acleds_last_valid_month(tmp_path: Path) -> None:
    vp = _acled_two_months(tmp_path / "a.parquet")
    cut = _served(
        tmp_path / "c.csv",
        {(JAN, 1): _battles(1, 3), (FEB, 1): _battles(0, 0)},
        COLUMNS,
    )
    args = ["--served", str(cut), "--acled-viewpoint", str(vp)]
    assert check.main([*args, "--acled-last-month", str(JAN)]) == 0
    assert check.main(args) == 1


# V28: the script's own --ucdp-last-month reaches the comparison.
def test_the_script_takes_the_last_complete_month(tmp_path: Path) -> None:
    vp = tmp_path / "v.parquet"
    pq.write_table(
        pa.table(
            {
                "date_month": ["2020-01-03", "2020-02-02"],
                "type_of_violence": [1, 1],
                "best": [7, 11],
                "unit_gaul0_code": pa.array([1, 1], type=pa.int32()),
            }
        ),
        vp,
    )
    every = [
        "ged_sb_count",
        "ged_sb_best",
        "ged_ns_count",
        "ged_ns_best",
        "ged_os_count",
        "ged_os_best",
    ]
    bounded = _served(
        tmp_path / "c.csv",
        {(JAN, 1): (1, 7, 0, 0, 0, 0), (FEB, 1): (0, 0, 0, 0, 0, 0)},
        every,
    )
    args = ["--served", str(bounded), "--ucdp-viewpoint", str(vp)]
    assert check.main([*args, "--ucdp-last-month", str(JAN)]) == 0
    assert check.main(args) == 1
