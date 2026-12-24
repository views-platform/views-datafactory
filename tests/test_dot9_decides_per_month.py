"""The newest .9 release covering a month decides that month (#870).

UCDP's .9 release ``YY.9.MM`` holds the events that start in the 13
months ending in month MM of 20YY. Within a month it covers, it is
UCDP's current word: a candidate event it does not hold has been
withdrawn or re-issued under a new id. Before #870 the stale-version
filter kept only the newest .9 release and never compared candidate
rows with it, so withdrawn candidate events stayed in the newest months
(1,395 events, 3,485 deaths in January–October 2026).

The rule, per start month: the newest .9 release whose window covers
the month decides. A candidate row there survives only if its event id
is in that release, or if its candidate release is newer than that
release. A .9 row there survives only if it comes from that release.
Coverage is read from the release name and the event's start date,
never from the dates found in the file.

Each test builds the viewpoint end to end on a small store and reads
which event ids reach the output.
"""

from __future__ import annotations

from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from datafactory_viewpoint.builders.ucdp_v1 import build_ucdp_v1
from datafactory_viewpoint.viewpoint_config import ViewpointConfig

#: The newest .9 release in most tests. Its window is the 13 start
#: months November 2025 to November 2026.
NEWEST_DOT9 = "26.9.11"

#: Events every test carries in both a candidate release and the newest
#: .9 release, in a covered month. They are never removed, so the share
#: of covered candidate rows a test removes stays far below the guard.
FILLER_IDS = range(900, 920)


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
        rows.append(_event(event_id, "dot9", NEWEST_DOT9, "2026-03-01"))
    return rows


def _build(tmp_path: Path, events: list[dict]) -> pa.Table:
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
    return pq.read_table(config.output_path)


def _ids(table: pa.Table) -> set[int]:
    return set(table.column("id").to_pylist()) - set(FILLER_IDS)


def test_candidate_event_the_covering_dot9_withdrew_is_dropped(
    tmp_path: Path,
) -> None:
    """Event 1 is in candidate 26.0.3, starts in March 2026, which
    26.9.11 covers, and is not in 26.9.11: UCDP withdrew it."""
    events = [
        *_filler(),
        _event(1, "candidate", "26.0.3", "2026-03-10"),
        _event(2, "candidate", "26.0.3", "2026-03-11"),
        _event(2, "dot9", NEWEST_DOT9, "2026-03-11"),
    ]
    assert _ids(_build(tmp_path, events)) == {2}


def test_candidate_reissued_under_a_new_id_leaves_only_the_dot9_row(
    tmp_path: Path,
) -> None:
    """UCDP re-issued candidate event 3 as event 4 in 26.9.11. Counting
    both would count the deaths twice."""
    events = [
        *_filler(),
        _event(3, "candidate", "26.0.5", "2026-05-02", best=7),
        _event(4, "dot9", NEWEST_DOT9, "2026-05-02", best=7),
    ]
    out = _build(tmp_path, events)
    assert _ids(out) == {4}


def test_candidate_release_newer_than_the_newest_dot9_keeps_its_events(
    tmp_path: Path,
) -> None:
    """Candidate 26.0.12 came out after 26.9.11, so 26.9.11 cannot have
    withdrawn anything it holds: neither the event in November, which
    26.9.11 covers, nor the one in December, which it does not."""
    events = [
        *_filler(),
        _event(5, "candidate", "26.0.12", "2026-11-28"),
        _event(6, "candidate", "26.0.12", "2026-12-03"),
    ]
    assert _ids(_build(tmp_path, events)) == {5, 6}


def test_event_starting_before_the_window_is_not_covered_by_it(
    tmp_path: Path,
) -> None:
    """Event 7 starts in October 2025 and ends in November 2025. 26.9.11
    covers start months from November 2025, so it says nothing about
    event 7, and no older .9 release is in the store. A rule reading
    coverage from end dates would drop it."""
    events = [
        *_filler(),
        _event(7, "candidate", "25.0.10", "2025-10-20", "2025-11-05"),
    ]
    assert _ids(_build(tmp_path, events)) == {7}


def test_month_left_the_newest_window_is_decided_by_the_older_dot9(
    tmp_path: Path,
) -> None:
    """October 2025 has left the window of 26.9.11 but is in the window
    of 26.9.10 (October 2025 to October 2026), which therefore decides
    it. March 2026 is in both windows, so 26.9.11 decides it."""
    events = [
        *_filler(),
        # .9-only event of 26.9.10 in October 2025: survives.
        _event(10, "dot9", "26.9.10", "2025-10-15"),
        # Candidate event 26.9.10 withdrew in October 2025: dropped.
        _event(11, "candidate", "25.0.10", "2025-10-05"),
        # Candidate event 26.9.10 holds in October 2025: survives.
        _event(12, "candidate", "25.0.10", "2025-10-06"),
        _event(12, "dot9", "26.9.10", "2025-10-06"),
        # A 26.9.10 event in March 2026 that 26.9.11 withdrew: dropped.
        _event(13, "dot9", "26.9.10", "2026-03-15"),
    ]
    assert _ids(_build(tmp_path, events)) == {10, 12}


def test_missing_end_date_does_not_crash(tmp_path: Path) -> None:
    """Coverage reads the start date only; a row without an end date is
    decided like any other."""
    withdrawn = _event(14, "candidate", "26.0.4", "2026-04-01")
    withdrawn["date_end"] = None
    held = _event(15, "candidate", "26.0.4", "2026-04-02")
    held["date_end"] = None
    events = [
        *_filler(),
        withdrawn,
        held,
        _event(15, "dot9", NEWEST_DOT9, "2026-04-02"),
    ]
    assert _ids(_build(tmp_path, events)) == {15}


def test_refuses_when_the_rule_would_remove_most_covered_candidates(
    tmp_path: Path,
) -> None:
    """A .9 download that lost most of its events, or ids renumbered by
    UCDP, would make the rule delete real events. Here 30 of the 50
    covered candidate rows are missing from the .9 release."""
    events = _filler()
    events += [
        _event(event_id, "candidate", "26.0.6", "2026-06-01")
        for event_id in range(100, 130)
    ]
    with pytest.raises(ValueError, match="#870"):
        _build(tmp_path, events)


@pytest.mark.parametrize("name", ["26.9.13", "26.9", "26.9.x1"])
def test_refuses_a_dot9_name_whose_window_cannot_be_read(
    tmp_path: Path, name: str,
) -> None:
    events = [*_filler(), _event(16, "dot9", name, "2026-03-01")]
    with pytest.raises(ValueError, match="window"):
        _build(tmp_path, events)
