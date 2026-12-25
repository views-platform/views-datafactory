"""A row goes when a newer .9 release covering it withdrew the event (#870).

UCDP's .9 release ``YY.9.MM`` holds the events that start in the 13
months ending in month MM of 20YY. Before #870 the stale-version filter
kept only the newest .9 release and never compared candidate rows with
it, so candidate events UCDP had withdrawn, or re-issued under a new id,
stayed in the newest months (1,395 events, 3,485 deaths in January to
October 2026).

The rule, judged by event id. For a row from release X (candidate
``YY.0.m`` or .9 ``YY.9.M``), its judge is the newest .9 release at least
as new as X whose window covers the row's start month; a .9 release is
newer than the candidate release of the same month. The row is dropped
if and only if it has a judge, the judge holds no row with that id at
any start month, and the id is in no annual release. Survivorship
(``dot9_wins``) then picks one version per id.

Most tests build the viewpoint end to end on a small store and read
which event ids, and which values, reach the output.
"""

from __future__ import annotations

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pytest

from datafactory_viewpoint.builders.ucdp_v1 import (
    _START_MONTH,
    _START_UNREADABLE,
    MAX_WITHDRAWN_SHARE,
    MIN_JUDGED_EVENTS,
    SMALL_JUDGE_MAX_SHARE,
    SMALL_JUDGE_MIN_EVENTS,
    _dot9_release_months,
    _release_months,
    _start_months,
    _versions_before_annual,
    _withdrawn_and_older_versions,
    build_ucdp_v1,
)
from datafactory_viewpoint.viewpoint_config import ViewpointConfig

#: The newest .9 release in most tests. Its window is the 13 start
#: months November 2025 to November 2026.
NEWEST = "26.9.11"

#: Events every test carries in candidate 26.0.3 and in the newest .9
#: release, in March 2026. 26.9.11 judges and holds them, so they are
#: never dropped and keep each test's dropped share low.
FILLER_IDS = range(9000, 9020)


def _event(
    event_id: int,
    source_type: str,
    source_version: str,
    date_start: str,
    date_end: str | None = None,
    best: int = 10,
) -> dict:
    return {
        "id": event_id,
        "country_id": 475,
        "country": "Nigeria",
        "latitude": 9.0,
        "longitude": 8.0,
        "priogrid_gid": 140000,
        "date_start": date_start,
        "date_end": date_end if date_end is not None else date_start,
        "date_prec": 1,
        "best": best,
        "low": best,
        "high": best,
        "type_of_violence": 1,
        "where_prec": 1,
        "_source_type": source_type,
        "_source_version": source_version,
        "_ingested_at": "2026-12-21T00:00:00Z",
    }


def _filler() -> list[dict]:
    rows = []
    for event_id in FILLER_IDS:
        rows.append(_event(event_id, "candidate", "26.0.3", "2026-03-01"))
        rows.append(_event(event_id, "dot9", NEWEST, "2026-03-01"))
    return rows


def _build(tmp_path: Path, events: list[dict]) -> tuple[pa.Table, dict]:
    """Build the viewpoint; return the output and the ledger entry."""
    store = tmp_path / "store.parquet"
    pq.write_table(pa.Table.from_pylist(events), store)
    config = ViewpointConfig(
        consolidated_path=store,
        output_path=tmp_path / "viewpoint.parquet",
        ledger_path=tmp_path / "ledger.jsonl",
        survivorship_strategy="dot9_wins",
        spatial_distribution_strategy="passthrough",
    )
    build_ucdp_v1(config)
    entry = json.loads(config.ledger_path.read_text().strip().splitlines()[-1])
    return pq.read_table(config.output_path), entry


def _ids(tmp_path: Path, events: list[dict]) -> set[int]:
    out, _ = _build(tmp_path, events)
    return set(out.column("id").to_pylist()) - set(FILLER_IDS)


def _row_of(out: pa.Table, event_id: int) -> dict:
    rows = [r for r in out.to_pylist() if r["id"] == event_id]
    assert len(rows) == 1, rows
    return rows[0]


def _step_c(table: pa.Table):  # type: ignore[no-untyped-def]
    """Step (c) on a table no annual step has touched, given its own .9
    holdings and release months, as the builder does."""
    starts, unreadable = _start_months(table.column("date_start"))
    table = table.append_column(_START_MONTH, starts).append_column(
        _START_UNREADABLE, unreadable,
    )
    before = _versions_before_annual(table, starts)
    kinds = before.column("_source_type")
    names = before.column("_source_version")
    months, _ = _dot9_release_months(
        pc.filter(names, pc.equal(kinds, "dot9")).unique().to_pylist(),
    )
    candidate_months = _release_months(
        pc.filter(names, pc.equal(kinds, "candidate")).unique().to_pylist(), 0,
    )
    annual_ids = pc.filter(
        table.column("id"), pc.equal(table.column("_source_type"), "annual"),
    ).unique()
    return _withdrawn_and_older_versions(
        table, before, annual_ids, None, months, candidate_months,
    )


def _withdrawn(table: pa.Table) -> pa.ChunkedArray:
    return _step_c(table).withdrawn


# ---- What the rule drops ----


def test_candidate_event_the_judge_withdrew_is_dropped(tmp_path: Path) -> None:
    """Event 1 starts in March 2026, which 26.9.11 covers; 26.9.11 does
    not hold it. Event 2 it holds."""
    events = [
        *_filler(),
        _event(1, "candidate", "26.0.3", "2026-03-10"),
        _event(2, "candidate", "26.0.3", "2026-03-11"),
        _event(2, "dot9", NEWEST, "2026-03-11"),
    ]
    assert _ids(tmp_path, events) == {2}


def test_candidate_reissued_under_a_new_id_leaves_only_the_dot9_row(
    tmp_path: Path,
) -> None:
    """UCDP re-issued candidate event 3 as event 4 in 26.9.11. Counting
    both would count the deaths twice."""
    events = [
        *_filler(),
        _event(3, "candidate", "26.0.5", "2026-05-02", best=7),
        _event(4, "dot9", NEWEST, "2026-05-02", best=7),
    ]
    assert _ids(tmp_path, events) == {4}


def test_withdrawn_by_the_newest_but_held_by_an_older_dot9_is_dropped(
    tmp_path: Path,
) -> None:
    """26.9.10 still held event 5; 26.9.11, which covers its month and is
    newer, does not. The judge is 26.9.11 for both rows, so the candidate
    row and the 26.9.10 row go. A rule that counted an id as held when any
    .9 release holds it would keep the event."""
    events = [
        *_filler(),
        _event(5, "candidate", "26.0.3", "2026-03-20"),
        _event(5, "dot9", "26.9.10", "2026-03-20"),
    ]
    assert _ids(tmp_path, events) == set()


def test_same_month_candidate_is_judged_by_the_dot9_of_that_month(
    tmp_path: Path,
) -> None:
    """A .9 release is newer than the candidate release of its month:
    26.9.11 judges candidate 26.0.11, and does not hold event 6."""
    events = [
        *_filler(),
        _event(6, "candidate", "26.0.11", "2026-11-05"),
    ]
    assert _ids(tmp_path, events) == set()


def test_month_left_the_newest_window_is_judged_by_the_older_dot9(
    tmp_path: Path,
) -> None:
    """October 2025 has left the window of 26.9.11 but is in the window of
    26.9.10 (October 2025 to October 2026), which judges it."""
    events = [
        *_filler(),
        # .9-only event of 26.9.10 in October 2025: its own release
        # judges it, so it stays.
        _event(10, "dot9", "26.9.10", "2025-10-15"),
        # Candidate event 26.9.10 does not hold: dropped.
        _event(11, "candidate", "25.0.10", "2025-10-05"),
        # Candidate event 26.9.10 holds: stays.
        _event(12, "candidate", "25.0.10", "2025-10-06"),
        _event(12, "dot9", "26.9.10", "2025-10-06"),
    ]
    assert _ids(tmp_path, events) == {10, 12}


def test_missing_end_date_does_not_crash(tmp_path: Path) -> None:
    """The judge is found from the start date; no end date is needed."""
    withdrawn = _event(14, "candidate", "26.0.4", "2026-04-01")
    withdrawn["date_end"] = None
    held = _event(15, "candidate", "26.0.4", "2026-04-02")
    held["date_end"] = None
    events = [
        *_filler(),
        withdrawn,
        held,
        _event(15, "dot9", NEWEST, "2026-04-02"),
    ]
    assert _ids(tmp_path, events) == {15}


# ---- What the rule keeps ----


def test_event_redated_across_a_window_boundary_keeps_the_newer_values(
    tmp_path: Path,
) -> None:
    """26.9.10 had event 20 starting 3 November 2025; 26.9.11 re-dated it
    to 30 October 2025, a month before its own window. The 26.9.10 row is
    judged by 26.9.11, which holds the id (in another month), so it stays;
    the 26.9.11 row has no judge. Survivorship gives 26.9.11's values."""
    events = [
        *_filler(),
        _event(20, "dot9", "26.9.10", "2025-11-03", best=5),
        _event(20, "dot9", NEWEST, "2025-10-30", best=9),
    ]
    out, _ = _build(tmp_path, events)
    row = _row_of(out, 20)
    assert (row["date_start"], row["best"]) == ("2025-10-30", 9)


def test_stray_of_the_newest_dot9_before_its_window_is_kept(
    tmp_path: Path,
) -> None:
    """26.9.11 holds event 21 starting September 2025, before its window.
    No release newer than 26.9.11 covers that month, so nothing judges the
    row, though older 26.9.9 covers September 2025 and holds event 21 with
    other values. 26.9.9's .9-only event 22 is judged by 26.9.9 itself."""
    events = [
        *_filler(),
        _event(21, "dot9", NEWEST, "2025-09-15", best=8),
        _event(21, "dot9", "26.9.9", "2025-09-15", best=4),
        _event(22, "dot9", "26.9.9", "2025-09-20"),
    ]
    out, _ = _build(tmp_path, events)
    assert set(out.column("id").to_pylist()) == set(FILLER_IDS) | {21, 22}
    assert _row_of(out, 21)["best"] == 8


def test_one_id_held_by_two_dot9_releases_gives_the_newest_values(
    tmp_path: Path,
) -> None:
    events = [
        *_filler(),
        _event(23, "dot9", "26.9.10", "2026-03-05", best=3),
        _event(23, "dot9", NEWEST, "2026-03-05", best=6),
    ]
    out, _ = _build(tmp_path, events)
    assert _row_of(out, 23)["best"] == 6


def test_annual_held_candidate_inside_a_window_is_kept(tmp_path: Path) -> None:
    """Event 24 is in annual 26.1 and in candidate 26.0.1, in December 2025,
    which 26.9.11 covers and does not hold it in. The annual release wins
    its own period, so the event is not withdrawn: the ledger counts no
    withdrawn row (the candidate row goes as an older version)."""
    events = [
        *_filler(),
        _event(24, "annual", "26.1", "2025-12-10"),
        _event(24, "candidate", "26.0.1", "2025-12-10"),
    ]
    out, entry = _build(tmp_path, events)
    assert set(out.column("id").to_pylist()) - set(FILLER_IDS) == {24}
    assert entry["n_withdrawn_by_newer_dot9"] == 0


def test_candidate_release_newer_than_every_covering_dot9_keeps_its_events(
    tmp_path: Path,
) -> None:
    """Candidate 26.0.12 came out after 26.9.11, so 26.9.11 cannot have
    withdrawn what it holds: neither the November event, which 26.9.11
    covers, nor the December one."""
    events = [
        *_filler(),
        _event(25, "candidate", "26.0.12", "2026-11-28"),
        _event(26, "candidate", "26.0.12", "2026-12-03"),
    ]
    assert _ids(tmp_path, events) == {25, 26}


def test_candidate_newer_than_the_only_covering_dot9_is_not_judged(
    tmp_path: Path,
) -> None:
    """October 2025 is covered by 26.9.9 but not by 26.9.11. Candidate
    26.0.10 is newer than 26.9.9, so no release at least as new covers
    its October 2025 event: it stays, although the newest .9 release is
    newer than the candidate."""
    events = [
        *_filler(),
        _event(9100, "dot9", "26.9.9", "2025-10-01"),
        _event(27, "candidate", "26.0.10", "2025-10-12"),
    ]
    assert _ids(tmp_path, events) == {9100, 27}


def test_event_starting_before_every_window_is_not_judged(
    tmp_path: Path,
) -> None:
    """Event 28 starts in October 2025 and ends in November 2025. 26.9.11
    covers start months from November 2025 and no older .9 release is in
    the store. A rule reading coverage from end dates would drop it."""
    events = [
        *_filler(),
        _event(28, "candidate", "25.0.10", "2025-10-20", "2025-11-05"),
    ]
    assert _ids(tmp_path, events) == {28}


# ---- The guard ----


def _judged(first_id: int, n_held: int, n_withdrawn: int,
            version: str = "26.0.6", month: str = "2026-06-01",
            judge: str = NEWEST) -> list[dict]:
    """Candidate rows that ``judge`` judges: ``n_held`` it holds and
    ``n_withdrawn`` it does not."""
    rows = []
    for k in range(n_held):
        rows.append(_event(first_id + k, "candidate", version, month))
        rows.append(_event(first_id + k, "dot9", judge, month))
    for k in range(n_held, n_held + n_withdrawn):
        rows.append(_event(first_id + k, "candidate", version, month))
    return rows


def _unjudged(first_id: int, n: int) -> list[dict]:
    """``n`` candidate rows of each kind no .9 release judges or drops:
    from a release newer than 26.9.11, annual-held, and before every
    window. The annual rows are dated March 2025, so the annual period
    ends before the other rows and step (b) keeps them all."""
    rows = []
    for k in range(n):
        rows.append(_event(first_id + k, "candidate", "26.0.12", "2026-11-20"))
        rows.append(_event(first_id + n + k, "annual", "26.1", "2025-03-01"))
        rows.append(
            _event(first_id + n + k, "candidate", "26.0.1", "2025-12-01"),
        )
        rows.append(
            _event(first_id + 2 * n + k, "candidate", "25.0.5", "2025-05-01"),
        )
    return rows


def test_bounds_are_where_the_measurements_put_them() -> None:
    assert MAX_WITHDRAWN_SHARE == 0.30
    assert MIN_JUDGED_EVENTS == 100
    assert (SMALL_JUDGE_MIN_EVENTS, SMALL_JUDGE_MAX_SHARE) == (10, 0.9)


def test_a_share_above_every_complete_download_does_not_refuse(
    tmp_path: Path,
) -> None:
    """Complete downloads dropped at most 16.7%; 35 of 140 (25%) builds."""
    events = _judged(1000, 105, 35)
    out, _ = _build(tmp_path, events)
    assert out.num_rows == 105


def test_exactly_the_bound_does_not_refuse(tmp_path: Path) -> None:
    events = _judged(1000, 70, 30)
    out, _ = _build(tmp_path, events)
    assert out.num_rows == 70


def test_refuses_just_above_the_bound_at_exactly_100_judged_rows(
    tmp_path: Path,
) -> None:
    events = _judged(1000, 69, 31)
    with pytest.raises(ValueError, match=r"26\.9\.11 would withdraw 31 of the 100"):
        _build(tmp_path, events)


def test_refuses_a_one_page_short_judge(tmp_path: Path) -> None:
    """The laptop's copy of 26.9.1, one page short, dropped 41.8%."""
    events = _judged(1000, 58, 42)
    with pytest.raises(ValueError, match=r"would withdraw 42 of the 100"):
        _build(tmp_path, events)


def test_refuses_above_the_bound_beside_unjudged_rows(tmp_path: Path) -> None:
    """40 of the 120 rows 26.9.11 judges are missing from it (33%). 600
    rows nothing judges stand beside them; dividing by all candidate rows
    would give 6% and let a truncated download through."""
    events = _judged(1000, 80, 40) + _unjudged(5000, 200)
    with pytest.raises(ValueError, match=r"26\.9\.11 would withdraw 40 of the 120"):
        _build(tmp_path, events)


def test_refuses_for_an_older_judge_hidden_by_the_newest(
    tmp_path: Path,
) -> None:
    """26.9.10 judges 120 rows of October 2025 and drops 40 (33%); 26.9.11
    judges 1,000 rows and drops none. One share over all judged rows would
    be 4%; the share per judge refuses."""
    events = (
        _judged(1000, 80, 40, version="25.0.10", month="2025-10-03",
                judge="26.9.10")
        + _judged(3000, 1000, 0)
    )
    with pytest.raises(ValueError, match=r"26\.9\.10 would withdraw 40 of the 120"):
        _build(tmp_path, events)


def _one_dot9_row() -> list[dict]:
    return [_event(9100, "dot9", NEWEST, "2026-01-01")]


def test_a_small_judge_refuses_when_it_drops_nearly_everything(
    tmp_path: Path,
) -> None:
    """10 judged rows, all dropped: above 90%."""
    events = _judged(1000, 0, SMALL_JUDGE_MIN_EVENTS) + _one_dot9_row()
    with pytest.raises(ValueError, match=r"would withdraw 10 of the 10 .*90%"):
        _build(tmp_path, events)


def test_a_small_judge_at_90_percent_builds(tmp_path: Path) -> None:
    events = _judged(1000, 1, 9) + _one_dot9_row()
    out, _ = _build(tmp_path, events)
    assert sorted(out.column("id").to_pylist()) == [1000, 9100]


def test_fewer_than_ten_judged_rows_are_held_to_no_bound(
    tmp_path: Path,
) -> None:
    """Below ``SMALL_JUDGE_MIN_EVENTS`` a share says nothing: 9 of 9 build."""
    events = _judged(1000, 0, SMALL_JUDGE_MIN_EVENTS - 1) + _one_dot9_row()
    out, _ = _build(tmp_path, events)
    assert out.column("id").to_pylist() == [9100]


# ---- Names and dates the rule cannot read ----


@pytest.mark.parametrize(
    "name", ["26.9.13", "26.9", "26.9.x1", "26.9.1.1", "26.9.12 "],
)
def test_refuses_a_dot9_name_whose_window_cannot_be_read(
    tmp_path: Path, name: str,
) -> None:
    events = [*_filler(), _event(30, "dot9", name, "2026-03-01")]
    with pytest.raises(ValueError, match=r"not named YY\.9\.MM"):
        _build(tmp_path, events)


def test_refuses_two_dot9_names_for_one_month(tmp_path: Path) -> None:
    events = [*_filler(), _event(31, "dot9", "26.09.11", "2026-03-01")]
    with pytest.raises(ValueError, match="name the same month"):
        _build(tmp_path, events)


@pytest.mark.parametrize("name", ["26.0.x3", "260301", "26.9.3"])
def test_refuses_a_candidate_name_inside_a_window(
    tmp_path: Path, name: str,
) -> None:
    events = [*_filler(), _event(32, "candidate", name, "2026-03-01")]
    with pytest.raises(ValueError, match=r"not named YY\.0\.MM"):
        _build(tmp_path, events)


def test_refuses_an_odd_candidate_name_outside_every_window(
    tmp_path: Path,
) -> None:
    """Ranks decide which version an event keeps, so an unreadable
    candidate name refuses wherever its rows lie. Changed in the sixth
    gate: it used to be read only inside the windows."""
    events = [*_filler(), _event(33, "candidate", "250301", "2025-03-01")]
    with pytest.raises(ValueError, match=r"\['250301'\] are not named YY\.0\.MM"):
        _build(tmp_path, events)


def test_refuses_a_start_date_that_is_not_zero_padded(tmp_path: Path) -> None:
    events = [*_filler(), _event(34, "candidate", "26.0.3", "2026-3-01")]
    with pytest.raises(ValueError, match="zero-padded YYYY-MM-DD"):
        _build(tmp_path, events)


def test_start_months_from_text_dates_and_timestamps_agree() -> None:
    text = pa.chunked_array([["2026-03-31", "2025-11-01", None]])
    days = pa.chunked_array([pa.array(
        [20543, 20393, None], pa.date32(),
    )])
    stamps = pa.chunked_array([pa.array(
        [1774915200, 1761955200, None], pa.timestamp("s", tz="UTC"),
    )])
    want = [2026 * 12 + 2, 2025 * 12 + 10, None]
    assert _start_months(text)[0].to_pylist() == want
    assert _start_months(days)[0].to_pylist() == want
    assert _start_months(stamps)[0].to_pylist() == want


def test_start_month_of_a_zoned_timestamp_is_its_local_date() -> None:
    """23:30 on 31 March in New York is already April in UTC."""
    stamps = pa.chunked_array([pa.array(
        [1775014200], pa.timestamp("s", tz="America/New_York"),
    )])
    assert _start_months(stamps)[0].to_pylist() == [2026 * 12 + 2]


def test_a_store_read_in_several_chunks_gives_the_same_result() -> None:
    """A parquet file read back can come in several chunks per column.
    The rule must not depend on that: pyarrow 19.0.1's ``if_else`` over a
    multi-chunk text column returned a corrupt array and changed which
    rows were dropped on a real store."""
    events = _filler() + [
        _event(40, "candidate", "26.0.3", "2026-03-10"),
        _event(41, "annual", "26.1", "2025-03-01"),
        _event(42, "candidate", "26.0.12", "2026-11-20"),
    ] + _judged(1000, 30, 10)
    rows = [
        {k: e[k] for k in ("id", "_source_type", "_source_version",
                           "date_start", "date_end")}
        for e in events
    ]
    whole = pa.Table.from_pylist(rows)
    halves = pa.concat_tables([
        whole.slice(0, len(rows) // 2), whole.slice(len(rows) // 2),
    ])
    thirds = pa.concat_tables([
        pa.Table.from_pylist(rows[k::3]) for k in range(3)
    ])
    assert halves.column("id").num_chunks == 2
    def kept(table: pa.Table) -> list[int]:
        gone = _withdrawn(table)
        return sorted(table.filter(pc.invert(gone)).column("id").to_pylist())

    want = kept(whole)
    assert kept(halves) == want
    assert kept(thirds) == want


# ---- A store mixing every kind of case ----


def _mixed_store() -> list[dict]:
    """Ids re-dated across a boundary, strays, ids held by several .9
    releases, candidates, an annual-held id and a withdrawn event."""
    events = _filler()
    events += [
        # Re-dated across the window boundary by 26.9.11.
        _event(50, "dot9", "26.9.9", "2025-11-03", best=5),
        _event(50, "dot9", "26.9.10", "2025-11-03", best=6),
        _event(50, "dot9", NEWEST, "2025-10-30", best=9),
        _event(50, "candidate", "26.0.1", "2025-11-03", best=4),
        # A stray of the newest release, also held by older ones.
        _event(51, "dot9", "26.9.9", "2025-09-15", best=4),
        _event(51, "dot9", NEWEST, "2025-09-15", best=8),
        # Held by three .9 releases with changing values.
        _event(52, "dot9", "26.9.9", "2026-02-05", best=1),
        _event(52, "dot9", "26.9.10", "2026-02-05", "2026-04-20", best=30),
        _event(52, "dot9", NEWEST, "2026-02-05", "2026-03-10", best=12),
        _event(52, "candidate", "26.0.2", "2026-02-05", best=2),
        # Only an older .9 release holds it, in a month it judges itself.
        _event(53, "dot9", "26.9.9", "2025-09-20"),
        # Annual-held, with .9 copies.
        _event(54, "annual", "26.1", "2025-03-01", best=3),
        _event(54, "dot9", "26.9.9", "2025-12-01", best=7),
        _event(54, "dot9", NEWEST, "2025-12-01", best=8),
        # Withdrawn by 26.9.11.
        _event(55, "candidate", "26.0.4", "2026-04-04"),
        _event(55, "dot9", "26.9.10", "2026-04-04"),
        # Only a candidate release newer than every .9 release holds it.
        _event(56, "candidate", "26.0.12", "2026-12-02"),
        # 26.9.10 re-dated it into March 2026, where 26.9.11 withdrew it;
        # the 26.9.9 row in September 2025 is judged by 26.9.9 and stays.
        # The withdrawn newer row must not outrank the surviving older one.
        _event(57, "dot9", "26.9.9", "2025-09-25"),
        _event(57, "dot9", "26.9.10", "2026-03-25"),
    ]
    return events


# ---- Second review (2026-12-25) ----


def test_judges_are_ordered_by_month_not_by_the_text_of_their_names(
    tmp_path: Path,
) -> None:
    """As text "26.9.9" sorts after "26.9.11". 26.9.11 is the newer judge of
    March 2026; it withdrew event 71, which older 26.9.9 still holds."""
    events = [
        *_filler(),
        _event(71, "candidate", "26.0.3", "2026-03-03"),
        _event(71, "dot9", "26.9.9", "2026-03-03"),
    ]
    out, _ = _build(tmp_path, events)
    assert set(out.column("id").to_pylist()) == set(FILLER_IDS)


def test_a_healthy_newest_judge_beside_an_older_release_does_not_refuse(
    tmp_path: Path,
) -> None:
    """26.9.11 judges 151 rows, holds 150, and withdraws the one 26.9.9-only
    event: under 1%. Read as text, 26.9.9 would judge them and drop all."""
    events = _judged(1000, 150, 0, month="2026-03-01")
    events.append(_event(9300, "dot9", "26.9.9", "2026-03-02"))
    out, _ = _build(tmp_path, events)
    assert sorted(out.column("id").to_pylist()) == list(range(1000, 1150))


def test_an_event_withdrawn_after_being_redated_is_withdrawn_whole(
    tmp_path: Path,
) -> None:
    """Candidate 25.0.10 has event 60 in October 2025; 26.9.10 re-dated it
    to December 2025; 26.9.11, which covers December 2025, does not hold
    it. The latest version is 26.9.10's December row, its judge 26.9.11
    withdrew it, so every row goes, the October candidate row too.

    Changed with the event rule (fourth gate): the row rule kept the
    candidate row, because 26.9.10 judged October 2025 and held the id."""
    events = [
        *_filler(),
        _event(60, "candidate", "25.0.10", "2025-10-05", best=3),
        _event(60, "dot9", "26.9.10", "2025-12-05", best=4),
        _event(9200, "dot9", "26.9.10", "2025-10-01"),
    ]
    assert _ids(tmp_path, events) == {9200}


def test_a_row_without_a_start_date_is_not_judged() -> None:
    rows = [
        {"id": 1, "_source_type": "candidate", "_source_version": "26.0.11",
         "date_start": None, "date_end": None},
        {"id": 2, "_source_type": "dot9", "_source_version": NEWEST,
         "date_start": "2026-03-01", "date_end": "2026-03-01"},
    ]
    table = pa.Table.from_pylist(rows)
    assert _withdrawn(table).to_pylist() == [False, False]


def test_an_event_redated_into_the_annual_period_the_annual_lacks_goes(
    tmp_path: Path,
) -> None:
    """26.9.11 re-dated event 61 to October 2025, inside the annual period
    of 26.1 (through December 2025), and 26.1 lacks it. The latest version,
    chosen among the rows as read, is that 26.9.11 row; step (b) drops it,
    so the event goes, the January 2026 candidate row too.

    Changed in the sixth gate: before, the latest version was chosen after
    step (b), so the stale candidate row survived."""
    events = [
        *_filler(),
        _event(9400, "annual", "26.1", "2025-12-31"),
        _event(61, "dot9", NEWEST, "2025-10-20", best=6),
        _event(61, "candidate", "26.0.1", "2026-01-15", best=5),
    ]
    out, entry = _build(tmp_path, events)
    assert set(out.column("id").to_pylist()) - set(FILLER_IDS) == {9400}
    # The candidate row goes as a row of a withdrawn event, not as an
    # older version beside a version that step (b) removed.
    assert entry["n_withdrawn_by_newer_dot9"] == 1


@pytest.mark.parametrize("start", ["2026-00-10", "2026-13-01", "2026-99-01"])
def test_refuses_a_start_date_with_no_calendar_month(
    tmp_path: Path, start: str,
) -> None:
    events = [*_filler(), _event(62, "candidate", "26.0.3", start)]
    with pytest.raises(ValueError, match="month from 01 to 12"):
        _build(tmp_path, events)


def test_refuses_rows_without_an_event_id() -> None:
    rows = [
        {"id": None, "_source_type": "candidate", "_source_version": "26.0.3",
         "date_start": "2026-03-01", "date_end": "2026-03-01"},
        {"id": 2, "_source_type": "dot9", "_source_version": NEWEST,
         "date_start": "2026-03-01", "date_end": "2026-03-01"},
    ]
    with pytest.raises(ValueError, match="1 candidate or .9 row.* no event id"):
        _withdrawn(pa.Table.from_pylist(rows))


def test_refuses_a_store_whose_ids_are_all_missing() -> None:
    table = pa.table({
        "id": pa.array([None, None], pa.int64()),
        "_source_type": ["candidate", "dot9"],
        "_source_version": ["26.0.3", NEWEST],
        "date_start": ["2026-03-01", "2026-03-01"],
        "date_end": ["2026-03-01", "2026-03-01"],
    })
    with pytest.raises(ValueError, match="no event id"):
        _withdrawn(table)


def test_the_ledger_counts_withdrawn_rows_and_older_versions_apart(
    tmp_path: Path,
) -> None:
    out, entry = _build(tmp_path, _mixed_store())
    # Withdrawn events 55 (candidate and 26.9.10 rows) and 57 (26.9.9 and
    # 26.9.10 rows): four rows. Older versions: the 20 filler candidate
    # rows, three rows each of 50 and 52, one of 51, and the two .9 rows
    # of the annual-held event 54 (not withdrawn).
    assert entry["n_withdrawn_by_newer_dot9"] == 4
    assert entry["n_older_versions_dropped"] == 29
    assert entry["n_stale_filtered"] == 33
    assert "n_outranked_by_newer_dot9" not in entry


# ---- Third review (2026-12-25) ----


def test_odd_dates_and_ids_outside_what_can_be_judged_do_not_stop_the_build(
) -> None:
    """Only candidate and .9 rows in the span the windows cover are
    checked. An annual row with an odd date inside the span, and a
    candidate row from 2019 with an odd date or no id, are not."""
    odd_annual = _event(80, "annual", "26.1", "2026-3-05")
    odd_old_candidate = _event(81, "candidate", "19.0.3", "2019-3-01")
    no_id_old_candidate = _event(0, "candidate", "19.0.3", "2019-03-02")
    no_id_old_candidate["id"] = None
    events = [*_filler(), odd_annual, odd_old_candidate, no_id_old_candidate]
    assert not any(_withdrawn(pa.Table.from_pylist(events)).to_pylist())


def test_a_null_id_in_the_dot9_download_inside_the_annual_period_refuses(
    tmp_path: Path,
) -> None:
    """Step (b) removes the row (its id is in no annual release), but the
    download it came from is what the judge holds: a missing id there
    cannot be judged."""
    no_id = _event(0, "dot9", NEWEST, "2025-12-05")
    no_id["id"] = None
    events = [*_filler(), _event(9400, "annual", "26.1", "2025-12-31"), no_id]
    with pytest.raises(ValueError, match="no event id"):
        _build(tmp_path, events)


def _same_month(n_held: int, n_missing: int) -> list[dict]:
    rows = []
    for k in range(n_held):
        rows.append(_event(2000 + k, "candidate", "26.0.11", "2026-11-02"))
        rows.append(_event(2000 + k, "dot9", NEWEST, "2026-11-02"))
    for k in range(n_held, n_held + n_missing):
        rows.append(_event(2000 + k, "candidate", "26.0.11", "2026-11-02"))
    return rows


def test_refuses_a_same_month_candidate_that_is_not_a_subset(
    tmp_path: Path,
) -> None:
    """20 of 300 events of 26.0.11 (6.7%) are missing from 26.9.11. Within
    the 30% bound, but every same-month pair seen so far was a subset."""
    with pytest.raises(ValueError, match="20 of the 300 events of candidate"):
        _build(tmp_path, _same_month(280, 20))


@pytest.mark.parametrize(("held", "missing"), [(81, 19), (480, 20), (380, 20)])
def test_a_same_month_candidate_with_few_missing_events_builds(
    tmp_path: Path, held: int, missing: int,
) -> None:
    """19 missing is under 20 events; 20 of 500 is 4% and 20 of 400 is
    exactly 5%, neither above 5%."""
    out, _ = _build(tmp_path, _same_month(held, missing))
    assert out.num_rows == held


def test_an_older_dot9_event_that_nothing_judges_is_kept(
    tmp_path: Path,
) -> None:
    """26.9.9 holds a stray from June 2025, before its own window
    (September 2025 on); no .9 release covers June 2025, so no release
    newer than 26.9.9 has spoken about it, and 26.9.9 is the best evidence
    there is.

    Changed with the event rule (fourth gate): the third gate dropped such
    a row as an unjudged older .9 row, as the rule before #870 did."""
    events = [
        *_filler(),
        _event(82, "dot9", "26.9.9", "2025-06-15"),
        _event(83, "dot9", NEWEST, "2025-06-16"),
        _event(9500, "dot9", "26.9.9", "2025-09-15"),
    ]
    out, entry = _build(tmp_path, events)
    assert set(out.column("id").to_pylist()) == set(FILLER_IDS) | {82, 83, 9500}
    assert "n_unjudged_older_dot9" not in entry


def test_the_share_counts_events_not_rows(tmp_path: Path) -> None:
    """25 of 100 judged events are withdrawn (25%), but each withdrawn
    event sits in three candidate releases: 75 of 150 rows (50%). The
    share in events builds."""
    events = _judged(1000, 75, 25, version="26.0.6", month="2026-06-01")
    for k in range(75, 100):
        events.append(_event(1000 + k, "candidate", "26.0.7", "2026-06-01"))
        events.append(_event(1000 + k, "candidate", "26.0.8", "2026-06-01"))
    out, _ = _build(tmp_path, events)
    assert out.num_rows == 75


def test_each_judge_is_charged_with_its_own_withdrawals(tmp_path: Path) -> None:
    """26.9.10 withdraws 50 of the 200 events it judges (25%) and 26.9.11
    0 of 100: it builds. Charging 26.9.10's withdrawals to 26.9.11 would
    give 50%."""
    events = (
        _judged(1000, 150, 50, version="25.0.10", month="2025-10-03",
                judge="26.9.10")
        + _judged(3000, 100, 0)
    )
    out, _ = _build(tmp_path, events)
    assert out.num_rows == 250


def test_each_judge_is_charged_with_its_own_withdrawals_mirror(
    tmp_path: Path,
) -> None:
    """26.9.10 withdraws 50 of 100 (50%) and 26.9.11 0 of 200: it refuses,
    and charging the withdrawals to 26.9.11 would give 25% and build."""
    events = (
        _judged(1000, 50, 50, version="25.0.10", month="2025-10-03",
                judge="26.9.10")
        + _judged(3000, 200, 0)
    )
    with pytest.raises(ValueError, match=r"26\.9\.10 would withdraw 50 of the 100"):
        _build(tmp_path, events)


# ---- Fourth review (2026-12-25): the rule decides per event ----


def test_a_newer_dot9_stray_saves_an_event_an_older_dot9_lacks(
    tmp_path: Path,
) -> None:
    """Case (a). 26.9.10 covers October 2025 and lacks event 90; 26.9.11
    holds it as a stray in October 2025, before its own window. The latest
    version is 26.9.11's row; nothing newer judges it, so the event stays
    with 26.9.11's values. Judged row by row, the candidate row went to
    26.9.10 and the stray was dropped: the event vanished."""
    events = [
        *_filler(),
        _event(90, "candidate", "25.0.10", "2025-10-08", best=2),
        _event(90, "dot9", NEWEST, "2025-10-08", best=7),
        _event(9600, "dot9", "26.9.10", "2025-10-01"),
    ]
    out, _ = _build(tmp_path, events)
    assert _row_of(out, 90)["best"] == 7


def test_a_chain_of_redated_rows_is_judged_by_its_latest_version(
    tmp_path: Path,
) -> None:
    """Case (b). 26.9.9 had event 91 in September 2025; 26.9.10 re-dated
    it to March 2026; 26.9.11 covers March 2026 and does not hold it. The
    latest version is 26.9.10's March row, so the event is withdrawn, the
    26.9.9 row too. Judged row by row, the 26.9.9 row survived: its judge
    26.9.9 held the id."""
    events = [
        *_filler(),
        _event(91, "dot9", "26.9.9", "2025-09-25", best=3),
        _event(91, "dot9", "26.9.10", "2026-03-25", best=4),
    ]
    assert _ids(tmp_path, events) == set()


def test_refuses_an_odd_date_in_the_first_covered_year(tmp_path: Path) -> None:
    """26.9.11's window starts November 2025; "2025-11-5" lies in 2025."""
    events = [*_filler(), _event(92, "candidate", "26.0.1", "2025-11-5")]
    with pytest.raises(ValueError, match="2025 to 2026"):
        _build(tmp_path, events)


@pytest.mark.parametrize("bad_id", [-1, 2**40])
def test_refuses_ids_it_cannot_pack(tmp_path: Path, bad_id: int) -> None:
    events = [*_filler(), _event(bad_id, "candidate", "26.0.3", "2026-03-04")]
    with pytest.raises(ValueError, match="cannot pack"):
        _build(tmp_path, events)


def test_refuses_a_same_month_candidate_just_above_five_percent(
    tmp_path: Path,
) -> None:
    """21 of 400 events (5.25%) are missing."""
    with pytest.raises(ValueError, match="21 of the 400 events of candidate"):
        _build(tmp_path, _same_month(379, 21))


def test_the_same_month_check_counts_distinct_events(tmp_path: Path) -> None:
    """19 missing events, each in two rows of 26.0.11, are 19 events, under
    the minimum of 20; counted as rows they would be 38 and refuse."""
    events = _same_month(281, 19)
    events += [
        _event(2000 + k, "candidate", "26.0.11", "2026-11-03")
        for k in range(281, 300)
    ]
    out, _ = _build(tmp_path, events)
    assert out.num_rows == 281


def test_a_judges_own_dot9_only_events_do_not_dilute_its_share(
    tmp_path: Path,
) -> None:
    """26.9.11 lacks 40 of the 100 events older releases place in its
    window (40%). It also holds 5,000 events of its own that no older
    release has; counted in, the share would be 0.8%."""
    events = _judged(1000, 60, 40)
    events += [
        _event(20000 + k, "dot9", NEWEST, "2026-07-01") for k in range(5000)
    ]
    with pytest.raises(ValueError, match=r"26\.9\.11 would withdraw 40 of the 100"):
        _build(tmp_path, events)


def test_the_newest_judge_decides_not_an_older_one_that_held_the_event(
    tmp_path: Path,
) -> None:
    """Event 93's latest row is candidate 26.0.1 in January 2026. 26.9.10
    and 26.9.11 both cover January 2026 and are newer. 26.9.10 held the
    event (re-dated to October 2025, a row the annual steps removed);
    26.9.11 does not. The newest judge, 26.9.11, decides: withdrawn."""
    events = [
        *_filler(),
        _event(9400, "annual", "26.1", "2025-12-31"),
        _event(93, "candidate", "26.0.1", "2026-01-15"),
        _event(93, "dot9", "26.9.10", "2025-10-20"),
    ]
    assert _ids(tmp_path, events) - {9400} == set()


def test_a_newer_candidate_release_outside_the_span_is_the_latest_version(
    tmp_path: Path,
) -> None:
    """Event 94 is in candidate 26.0.11 (November 2026, inside the span)
    and in candidate 26.0.12 (December 2026, after every window). 26.0.12
    is the latest version, newer than every .9 release: no judge, kept,
    although 26.9.11 lacks the event."""
    events = [
        *_filler(),
        _event(94, "candidate", "26.0.11", "2026-11-25", best=2),
        _event(94, "candidate", "26.0.12", "2026-12-02", best=3),
    ]
    out, _ = _build(tmp_path, events)
    assert _row_of(out, 94)["best"] == 3


# ---- Fifth review (2026-12-25): a kept event keeps its latest version ----


def test_a_kept_event_emits_its_latest_version_not_a_stale_dot9_row(
    tmp_path: Path,
) -> None:
    """Event 100 is in 26.9.9 (September 2025) and in candidate 26.0.12,
    newer by month than every .9 release. The latest version is the
    candidate row; only its rows are kept, so the viewpoint emits it.
    dot9_wins alone would have picked the older .9 row."""
    events = [
        *_filler(),
        _event(100, "dot9", "26.9.9", "2025-09-10", best=4),
        _event(100, "candidate", "26.0.12", "2026-12-01", best=6),
    ]
    out, _ = _build(tmp_path, events)
    assert _row_of(out, 100)["best"] == 6


def test_within_one_release_the_later_start_is_the_latest_version(
    tmp_path: Path,
) -> None:
    """26.9.11 holds event 101 twice, starting February and April 2026."""
    events = [
        *_filler(),
        _event(101, "dot9", NEWEST, "2026-02-03", best=1),
        _event(101, "dot9", NEWEST, "2026-04-03", best=2),
    ]
    out, _ = _build(tmp_path, events)
    assert _row_of(out, 101)["best"] == 2


def test_a_truncated_newest_dot9_against_an_older_dot9_refuses(
    tmp_path: Path,
) -> None:
    """No candidates: 26.9.10 holds 150 events in March 2026, 26.9.11 only
    90 of them (60 lacking, 40%)."""
    events = []
    for k in range(150):
        events.append(_event(3000 + k, "dot9", "26.9.10", "2026-03-05"))
        if k < 90:
            events.append(_event(3000 + k, "dot9", NEWEST, "2026-03-05"))
    with pytest.raises(ValueError, match=r"26\.9\.11 would withdraw 60 of the 150"):
        _build(tmp_path, events)


@pytest.mark.parametrize(
    ("where", "bad_id"),
    [("late_candidate", -5), ("late_candidate", 2**41), ("dot9_download", -5)],
)
def test_refuses_unpackable_ids_anywhere_they_are_packed(
    tmp_path: Path, where: str, bad_id: int,
) -> None:
    """A candidate row after every window, or a .9 row the annual steps
    remove: both are packed, so both are checked."""
    events = [*_filler(), _event(9400, "annual", "26.1", "2025-12-31")]
    if where == "late_candidate":
        events.append(_event(bad_id, "candidate", "26.0.12", "2026-12-05"))
    else:
        events.append(_event(bad_id, "dot9", NEWEST, "2025-12-05"))
    with pytest.raises(ValueError, match="cannot pack"):
        _build(tmp_path, events)


def test_refuses_an_older_same_month_pair_that_is_not_a_subset(
    tmp_path: Path,
) -> None:
    """26.0.10 has 300 events in October 2026; 26.9.10 lacks 30 of them,
    which 26.9.11 holds. The candidate release of 26.9.10's month must be
    a subset of it."""
    events = []
    for k in range(300):
        events.append(_event(4000 + k, "candidate", "26.0.10", "2026-10-05"))
        events.append(_event(4000 + k, "dot9", NEWEST, "2026-10-05"))
        if k >= 30:
            events.append(_event(4000 + k, "dot9", "26.9.10", "2026-10-05"))
    with pytest.raises(
        ValueError, match="30 of the 300 events of candidate release 26.0.10",
    ):
        _build(tmp_path, events)


def test_dot9_rows_of_an_annual_held_event_are_not_counted_as_withdrawn(
    tmp_path: Path,
) -> None:
    """26.9.11 does not hold event 102, which 26.9.10 and the annual release
    hold; the annual release wins, nothing is withdrawn."""
    events = [
        *_filler(),
        _event(102, "annual", "26.1", "2025-12-20"),
        _event(102, "dot9", "26.9.10", "2026-01-04"),
    ]
    out, entry = _build(tmp_path, events)
    assert 102 in set(out.column("id").to_pylist())
    assert entry["n_withdrawn_by_newer_dot9"] == 0


def test_start_months_of_a_chunked_text_column_match_one_chunk() -> None:
    values = ["2026-03-31", "2026-3-01", None, "2025-11-01", "x", "2026-13-01"]
    whole = pa.chunked_array([values])
    chunked = pa.chunked_array([values[:2], values[2:4], values[4:]])
    assert chunked.num_chunks == 3
    for got, want in zip(_start_months(chunked), _start_months(whole), strict=True):
        assert got.to_pylist() == want.to_pylist()
    assert _start_months(chunked)[1].to_pylist() == [
        False, True, False, False, True, True,
    ]


def test_an_odd_date_on_an_annual_held_event_does_not_stop_the_build(
    tmp_path: Path,
) -> None:
    events = [
        *_filler(),
        _event(103, "annual", "26.1", "2025-12-20"),
        _event(103, "candidate", "26.0.1", "2025-12-2"),
    ]
    out, _ = _build(tmp_path, events)
    assert 103 in set(out.column("id").to_pylist())


def test_an_odd_dot9_name_wholly_in_the_annual_period_only_warns(
    tmp_path: Path, caplog: pytest.LogCaptureFixture,
) -> None:
    """Release "26.9.x" holds only event 104, which annual 26.1 holds: it
    decides nothing, so the build warns and goes on."""
    events = [
        *_filler(),
        _event(104, "annual", "26.1", "2025-12-20"),
        _event(104, "dot9", "26.9.x", "2025-06-01"),
    ]
    with caplog.at_level("WARNING"):
        out, _ = _build(tmp_path, events)
    assert 104 in set(out.column("id").to_pylist())
    assert "not named YY.9.MM" in caplog.text


def test_an_odd_dot9_name_with_rows_to_decide_refuses_naming_its_file(
    tmp_path: Path,
) -> None:
    events = [*_filler(), _event(105, "dot9", "26.9.x", "2026-03-01")]
    with pytest.raises(ValueError, match=r"ucdp_ged_dot9_26\.9\.x\.parquet"):
        _build(tmp_path, events)


@pytest.mark.parametrize(
    ("start", "withdrawn"),
    [("2025-10-31", False), ("2025-11-01", True),
     ("2026-11-30", True), ("2026-12-01", False)],
)
def test_the_window_edges(tmp_path: Path, start: str, withdrawn: bool) -> None:
    """26.9.11 covers start months November 2025 to November 2026: one
    month outside each edge is not judged, the edge month is."""
    events = [*_filler(), _event(106, "candidate", "26.0.11", start)]
    out, _ = _build(tmp_path, events)
    assert (106 not in set(out.column("id").to_pylist())) is withdrawn


@pytest.mark.parametrize(("start", "refuses"), [
    ("2025-10-31", False), ("2025-11-01", True),
    ("2026-11-30", True), ("2026-12-01", False),
])
def test_a_missing_id_is_checked_inside_the_span_only(
    tmp_path: Path, start: str, refuses: bool,
) -> None:
    no_id = _event(0, "candidate", "26.0.11", start)
    no_id["id"] = None
    events = [*_filler(), no_id]
    if refuses:
        with pytest.raises(ValueError, match="no event id"):
            _withdrawn(pa.Table.from_pylist(events))
    else:
        assert not any(_withdrawn(pa.Table.from_pylist(events)).to_pylist())


# ---- Sixth review (2026-12-25) ----


def test_an_odd_candidate_name_of_annual_held_rows_only_warns(
    tmp_path: Path, caplog: pytest.LogCaptureFixture,
) -> None:
    events = [
        *_filler(),
        _event(110, "annual", "26.1", "2025-12-20"),
        _event(110, "candidate", "250301", "2025-12-20"),
    ]
    with caplog.at_level("WARNING"):
        out, _ = _build(tmp_path, events)
    assert 110 in set(out.column("id").to_pylist())
    assert "rank nothing" in caplog.text


def test_refuses_an_odd_candidate_name_in_a_store_with_no_dot9(
    tmp_path: Path,
) -> None:
    events = [
        _event(111, "candidate", "26.0.3", "2026-03-01", best=1),
        _event(111, "candidate", "2603", "2026-03-02", best=2),
    ]
    with pytest.raises(ValueError, match="not named YY.0.MM"):
        _build(tmp_path, events)


@pytest.mark.parametrize(("kind", "name"), [("dot9", "2026.9.11"),
                                            ("candidate", "2026.0.3")])
def test_refuses_a_release_name_whose_year_is_not_two_digits(
    tmp_path: Path, kind: str, name: str,
) -> None:
    events = [*_filler(), _event(112, kind, name, "2026-03-01")]
    with pytest.raises(ValueError, match="two-digit year"):
        _build(tmp_path, events)


@pytest.mark.parametrize("readded_by", ["candidate", "dot9_stray"])
def test_a_newer_release_readding_an_event_does_not_count_as_lacking(
    tmp_path: Path, readded_by: str,
) -> None:
    """26.9.11 lacks 60 of the 150 events candidate 25.0.11 placed in
    November 2025, but a newer release re-adds them: candidate 26.0.12, or
    26.9.12 as strays before its window (December 2025 on). Their latest
    version is newer than 26.9.11, so they are not 26.9.11's to lack, and
    nothing is withdrawn. Counted row by row, 40% would refuse a healthy
    build."""
    events = _judged(1000, 90, 60, version="25.0.11", month="2025-11-05")
    for k in range(90, 150):
        if readded_by == "candidate":
            events.append(_event(1000 + k, "candidate", "26.0.12", "2025-11-05"))
        else:
            events.append(_event(1000 + k, "dot9", "26.9.12", "2025-11-05"))
    out, entry = _build(tmp_path, events)
    assert out.num_rows == 150
    assert entry["n_withdrawn_by_newer_dot9"] == 0


def test_an_undated_latest_version_is_judged_by_its_latest_dated_row(
    tmp_path: Path,
) -> None:
    """Event 113's newest row (candidate 26.0.12) has no start date; its
    latest dated row is in 26.9.10, March 2026, which 26.9.11 covers and
    does not hold: withdrawn. Event 114 has no dated row at all: kept."""
    undated_113 = _event(113, "candidate", "26.0.12", "2026-03-01")
    undated_113["date_start"] = None
    undated_114 = _event(114, "candidate", "26.0.5", "2026-05-01")
    undated_114["date_start"] = None
    events = [
        *_filler(),
        _event(113, "dot9", "26.9.10", "2026-03-10"),
        undated_113,
        undated_114,
    ]
    assert _ids(tmp_path, events) == {114}


def test_a_same_month_candidate_and_its_dot9_redating_emit_the_dot9_row(
    tmp_path: Path,
) -> None:
    """26.0.11 dates event 115 in November 2026 (best 3); 26.9.11 dates it
    October 2026 (best 7). The .9 release outranks the candidate of its
    month: 7 is emitted."""
    events = [
        *_filler(),
        _event(115, "candidate", "26.0.11", "2026-11-04", best=3),
        _event(115, "dot9", NEWEST, "2026-10-30", best=7),
    ]
    out, _ = _build(tmp_path, events)
    assert _row_of(out, 115)["best"] == 7


def test_refuses_a_date_that_does_not_start_with_its_year(
    tmp_path: Path,
) -> None:
    events = [*_filler(), _event(116, "candidate", "26.0.3", "x2026-03-01")]
    with pytest.raises(ValueError, match="zero-padded YYYY-MM-DD"):
        _build(tmp_path, events)


def test_annual_held_and_out_of_span_candidates_skip_the_same_month_check(
    tmp_path: Path,
) -> None:
    """30 events of 26.0.11 from March 2025 that annual 26.1 holds, and
    that 26.9.11 does not: they are not judged, so they do not count."""
    events = _filler()
    for k in range(30):
        events.append(_event(5000 + k, "annual", "26.1", "2025-03-01"))
        events.append(_event(5000 + k, "candidate", "26.0.11", "2025-03-01"))
    out, _ = _build(tmp_path, events)
    assert set(range(5000, 5030)) <= set(out.column("id").to_pylist())


def test_the_newest_judge_decides_when_an_older_judge_holds_an_undated_row(
    tmp_path: Path,
) -> None:
    """Event 117: candidate 26.0.1 dates it January 2026; 26.9.10 holds it
    without a start date; 26.9.11 does not hold it. The latest dated
    version is the candidate's; of the .9 releases newer than it covering
    January 2026, the newest, 26.9.11, judges: withdrawn."""
    undated = _event(117, "dot9", "26.9.10", "2026-01-01")
    undated["date_start"] = None
    events = [
        *_filler(),
        _event(117, "candidate", "26.0.1", "2026-01-15"),
        undated,
    ]
    assert _ids(tmp_path, events) == set()


def test_warns_that_another_strategy_chooses_nothing_with_stale_filtering(
    tmp_path: Path, caplog: pytest.LogCaptureFixture,
) -> None:
    store = tmp_path / "store.parquet"
    pq.write_table(pa.Table.from_pylist(_filler()), store)
    config = ViewpointConfig(
        consolidated_path=store,
        output_path=tmp_path / "viewpoint.parquet",
        ledger_path=tmp_path / "ledger.jsonl",
        survivorship_strategy="annual_wins",
        spatial_distribution_strategy="passthrough",
    )
    with caplog.at_level("WARNING"):
        build_ucdp_v1(config)
    assert "'annual_wins' chooses almost nothing" in caplog.text


def test_a_latest_version_step_b_drops_for_its_missing_end_date_ends_the_event(
    tmp_path: Path,
) -> None:
    """Event 118's latest version (26.9.11, March 2026) has no end date.
    With an annual release present, step (b) drops such a row (#603), so
    the event goes as a whole and its candidate row counts as withdrawn."""
    no_end = _event(118, "dot9", NEWEST, "2026-03-07")
    no_end["date_end"] = None
    events = [
        *_filler(),
        _event(9400, "annual", "26.1", "2025-12-31"),
        _event(118, "candidate", "26.0.3", "2026-03-07"),
        no_end,
    ]
    out, entry = _build(tmp_path, events)
    assert 118 not in set(out.column("id").to_pylist())
    assert entry["n_withdrawn_by_newer_dot9"] == 1


# ---- Seventh review (2026-12-25) ----


def test_a_null_id_is_not_annual_held_when_an_annual_row_has_a_null_id() -> None:
    """`is_in` matches a null against a null in the value set. A candidate
    row with no id, from 2019 (outside every window), must not be taken
    as held by an annual release because an annual row also lacks an id:
    it is left alone, not dropped as an older version."""
    events = [*_filler(), _event(0, "annual", "26.1", "2019-05-01"),
              _event(0, "candidate", "19.0.6", "2019-06-01")]
    events[-2]["id"] = None
    events[-1]["id"] = None
    versions = _step_c(pa.Table.from_pylist(events))
    assert versions.older.to_pylist()[-1] is False
    assert versions.withdrawn.to_pylist()[-1] is False


def test_a_latest_version_ending_on_the_annual_cutoff_day_ends_the_event(
    tmp_path: Path,
) -> None:
    """The annual period runs through 2025-12-31. Event 119's latest
    version (26.9.11) ends exactly that day and the annual release lacks
    it: step (b) drops it, so the event goes and its January candidate row
    counts as withdrawn. Event 120's latest version ends one day later: it
    is kept, and its candidate row counts as an older version."""
    events = [
        *_filler(),
        _event(9400, "annual", "26.1", "2025-12-31"),
        _event(119, "candidate", "26.0.1", "2026-01-10"),
        _event(119, "dot9", NEWEST, "2025-12-31", "2025-12-31"),
        _event(120, "candidate", "26.0.1", "2026-01-11"),
        _event(120, "dot9", NEWEST, "2025-12-31", "2026-01-01"),
    ]
    out, entry = _build(tmp_path, events)
    kept = set(out.column("id").to_pylist())
    assert 119 not in kept
    assert 120 in kept
    assert entry["n_withdrawn_by_newer_dot9"] == 1
    # The 20 filler candidate rows and event 120's candidate row.
    assert entry["n_older_versions_dropped"] == 21
