"""The spreading weights come from the rows the viewpoint emits (#863, #688).

``build_ucdp_v1`` spreads an imprecise event over months and cells in
proportion to observed activity. That activity is counted from events.
Each event id must count once, through the one row that survivorship
keeps (annual > .9 > candidate under ``dot9_wins``): the row the
viewpoint will emit. A row that loses survivorship never reaches the
output, so it must not move where any other event's deaths land.

Before #863 the weights were counted from every row left after the
stale-version filter. An event carried by the annual release and by
three candidate releases counted four times, and a candidate row with
another month or cell than the annual one pulled deaths toward a month
or a cell the output never shows.

The tests run the builder end to end on the synthetic geography of
``scripts/generate_synthetic_data.py`` with the production profile's
strategies, and compare the output files byte for byte.
"""

from __future__ import annotations

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pytest
from conftest import load_synthetic_generator

from datafactory_viewpoint.builders.ucdp_v1 import build_ucdp_v1
from datafactory_viewpoint.viewpoint_config import ViewpointConfig

synthetic = load_synthetic_generator()

#: The precise event whose extra rows the tests add. It lies in admin-1
#: polygon A, which the admin-1 event (where_prec 4) and the summary
#: event (where_prec 5) are spread over, and it is dated in a month the
#: summary event's span covers.
CARRIED_ID = synthetic.PRECISE_EVENT_ID_BASE + 1

#: A month inside the summary event's 2021 span in which no synthetic
#: precise event is dated, so activity counted there can only come from
#: a row added by a test.
EMPTY_MONTH_START = "2021-10-05"

#: A cell of polygon A that no precise event lies in.
EMPTY_CELL_OF_A = synthetic.GAUL1_POLYGON_A[6]


def _base_events(tmp_path: Path) -> list[dict]:
    return synthetic.write_synthetic_ucdp_events(tmp_path / "base.parquet")


def _copy_of(event: dict, **changes: object) -> dict:
    row = dict(event)
    if "priogrid_gid" in changes:
        lat, lon = synthetic._centroid(int(changes["priogrid_gid"]))  # type: ignore[arg-type]
        row["latitude"], row["longitude"] = lat, lon
    row.update(changes)
    return row


def _build(
    tmp_path: Path, name: str, events: list[dict],
    units_events: list[dict] | None = None,
    filter_stale_versions: bool = False,
) -> tuple[bytes, dict]:
    """Build the viewpoint from ``events`` with the production strategies.

    The units table is written from ``units_events`` (default ``events``):
    two runs a test compares pass the same list, so that they differ only
    in their events. Returns the output file's bytes and the ledger entry.
    """
    work = tmp_path / name
    store = work / "store.parquet"
    store.parent.mkdir(parents=True, exist_ok=True)
    # pyarrow, not pandas: a null priogrid_gid stays an integer null, so
    # two stores that differ by such a row have the same column types.
    pq.write_table(pa.Table.from_pylist(events), store)
    gaul = synthetic.write_synthetic_gaul(work / "gaul_admin")
    units = synthetic.write_synthetic_event_units(
        work / "units.parquet", units_events or events,
    )
    config = ViewpointConfig(
        consolidated_path=store,
        output_path=work / "viewpoint.parquet",
        ledger_path=work / "ledger.jsonl",
        event_units_path=units,
        gaul0_crosswalk_path=gaul["gaul0_code"],
        gaul1_crosswalk_path=gaul["gaul1_code"],
        survivorship_strategy="dot9_wins",
        distribution_strategy="activity_weighted",
        spatial_distribution_strategy="proportional",
        # Off by default, so the losing rows reach survivorship, which is
        # what these tests are about. With it on (the production path),
        # step (c) drops them earlier as older versions of their event
        # (#870); TestTheProductionPath checks that path too.
        filter_stale_versions=filter_stale_versions,
        min_priogrid_gid=1,
        max_type_of_violence=3,
        version="kgi_kti_activity",
    )
    build_ucdp_v1(config)
    entry = json.loads(config.ledger_path.read_text().splitlines()[-1])
    return config.output_path.read_bytes(), entry


def _carried(events: list[dict]) -> dict:
    return next(ev for ev in events if ev["id"] == CARRIED_ID)


class TestAnEventCountsOnce:
    """#688's minimal case: one event, carried by the annual release and
    by several candidate releases, lends its ``best`` to the weights once."""

    @pytest.mark.parametrize("losers_first", [False, True])
    def test_candidate_copies_of_an_annual_event_change_nothing(
        self, tmp_path: Path, losers_first: bool,
    ) -> None:
        # losers_first: the copies come before the annual row in the store,
        # so "the first row of each event" is a loser, not the winner.
        events = _base_events(tmp_path)
        carried = _carried(events)
        copies = [
            _copy_of(carried, _source_type="candidate", _source_version=v)
            for v in ("23.0.6", "24.0.3", "25.0.11")
        ]

        alone, alone_entry = _build(tmp_path, "annual_only", events)
        with_copies, copies_entry = _build(
            tmp_path, "with_copies",
            copies + events if losers_first else events + copies,
        )

        assert copies_entry["n_events_read"] == alone_entry["n_events_read"] + 3
        assert copies_entry["n_survivorship_discarded"] == 3, (
            "premise: the three candidate rows reach survivorship and lose"
        )
        assert copies_entry["temporal_activity_pool_events"] == (
            alone_entry["temporal_activity_pool_events"]
        ), "the event's best entered the temporal activity more than once"
        assert with_copies == alone

    def test_the_pool_holds_one_row_per_event(self, tmp_path: Path) -> None:
        events = _base_events(tmp_path)
        carried = _carried(events)
        copies = [
            _copy_of(carried, _source_type="candidate", _source_version=v)
            for v in ("23.0.6", "24.0.3")
        ]
        precise = sum(
            1 for ev in events if ev["where_prec"] <= 2 and ev["date_prec"] <= 2
        )

        _, entry = _build(tmp_path, "pool", events + copies)

        assert entry["temporal_activity_pool_events"] == precise


class TestALosingRowMovesNothing:
    """A row that loses survivorship has no effect on any number."""

    @pytest.mark.parametrize(
        ("source_type", "version"),
        [("candidate", "25.0.11"), ("dot9", "25.9.9")],
    )
    @pytest.mark.parametrize(
        "differs_in", ["month", "cell", "month_and_cell"],
    )
    @pytest.mark.parametrize("loser_first", [False, True])
    def test_adding_a_losing_row_leaves_the_output_byte_identical(
        self, tmp_path: Path, source_type: str, version: str, differs_in: str,
        loser_first: bool,
    ) -> None:
        # The annual release dates and places the event one way; the
        # losing row another. "month" alone tests the temporal weights,
        # "cell" alone the spatial ones. loser_first puts the losing row
        # before the annual one in the store, so a builder that took the
        # first row of each event would take the loser.
        events = _base_events(tmp_path)
        carried = _carried(events)
        changes: dict[str, object] = {
            "_source_type": source_type, "_source_version": version,
        }
        if "month" in differs_in:
            changes["date_start"] = EMPTY_MONTH_START
            changes["date_end"] = EMPTY_MONTH_START
        if "cell" in differs_in:
            changes["priogrid_gid"] = EMPTY_CELL_OF_A
        loser = _copy_of(carried, **changes)
        # Both runs see the loser's coordinate in the units table.
        units_events = events + [loser]

        without, _ = _build(tmp_path, "without", events, units_events)
        with_loser, entry = _build(
            tmp_path, "with",
            [loser] + events if loser_first else events + [loser],
            units_events,
        )

        assert entry["n_survivorship_discarded"] == 1, (
            "premise: the added row reaches survivorship and loses"
        )
        assert with_loser == without

    @pytest.mark.parametrize("carried_moved", [False, True])
    def test_the_spread_follows_the_winning_rows(
        self, tmp_path: Path, carried_moved: bool,
    ) -> None:
        # Guards the byte-identical tests above against a builder that
        # ignores the weights: the summary event (whole of 2021, admin-1
        # polygon A) must be split over months in proportion to the
        # winners' monthly activity, and over cells in proportion to the
        # winners' located deaths in polygon A. A uniform split, over all
        # twelve months or over all eight cells of A, fails both.
        # carried_moved moves one winning row to an empty month and cell:
        # the split must follow it there.
        events = _base_events(tmp_path)
        if carried_moved:
            events = [
                _copy_of(
                    ev, date_start=EMPTY_MONTH_START,
                    date_end=EMPTY_MONTH_START, priogrid_gid=EMPTY_CELL_OF_A,
                ) if ev["id"] == CARRIED_ID else ev
                for ev in events
            ]
        _build(tmp_path, "run", events)
        out = pq.read_table(tmp_path / "run" / "viewpoint.parquet")
        summary = out.filter(
            pc.equal(out.column("id"), synthetic.SUMMARY_EVENT_ID),
        ).to_pylist()

        activity: dict[str, float] = {}
        located: dict[int, float] = {}
        for ev in events:
            if ev["where_prec"] <= 2 and ev["date_prec"] <= 2:
                month = f"{ev['date_start'][:7]}-01"
                activity[month] = activity.get(month, 0) + ev["best"]
            cell = ev["priogrid_gid"]
            if ev["where_prec"] <= 3 and cell in synthetic.GAUL1_POLYGON_A:
                located[cell] = located.get(cell, 0) + ev["best"]
        by_month: dict[str, int] = {}
        by_cell: dict[int, int] = {}
        for row in summary:
            month = str(row["date_month"])
            by_month[month] = by_month.get(month, 0) + row["best"]
            by_cell[row["priogrid_gid"]] = (
                by_cell.get(row["priogrid_gid"], 0) + row["best"]
            )
        best = synthetic.SUMMARY_EVENT_BEST

        assert set(by_month) == set(activity), (
            "the summary event reached months without the winners' activity"
        )
        total = sum(activity.values())
        for month, value in activity.items():
            assert abs(by_month[month] - best * value / total) <= 1, month
        assert set(by_cell) == set(located), (
            "the summary event reached cells without the winners' located deaths"
        )
        total = sum(located.values())
        for cell, value in located.items():
            # one rounding per month the event was split into
            assert abs(by_cell[cell] - best * value / total) <= len(by_month), cell
        assert len(by_month) < 12 and len(by_cell) < len(synthetic.GAUL1_POLYGON_A), (
            "premise: a uniform split would reach other months and cells"
        )
        if carried_moved:
            assert EMPTY_MONTH_START[:8] + "01" in by_month
            assert EMPTY_CELL_OF_A in by_cell


class TestARowTheOutputFiltersOutMovesNothing:
    """A winning row that the output filters drop is not emitted either,
    so it must not move other events' spreading (#863)."""

    @pytest.mark.parametrize(
        "why_dropped", ["priogrid_gid_null", "priogrid_gid_0", "type_of_violence_4"],
    )
    def test_a_winning_row_the_output_drops_leaves_the_output_byte_identical(
        self, tmp_path: Path, why_dropped: str,
    ) -> None:
        # A new, precise, annual event in polygon A, in a month with no
        # other activity. Its coordinates give it a unit. Either its cell
        # fails min_priogrid_gid, or it lies in an empty cell of A with a
        # type of violence above max_type_of_violence; either way the
        # output drops it.
        events = _base_events(tmp_path)
        dropped = _copy_of(
            _carried(events), id=CARRIED_ID + 500,
            date_start=EMPTY_MONTH_START, date_end=EMPTY_MONTH_START,
        )
        if why_dropped == "type_of_violence_4":
            dropped = _copy_of(
                dropped, priogrid_gid=EMPTY_CELL_OF_A, type_of_violence=4,
            )
        else:
            dropped["priogrid_gid"] = None if why_dropped.endswith("null") else 0
        units_events = events + [dropped]

        without, without_entry = _build(tmp_path, "without", events, units_events)
        with_dropped, entry = _build(
            tmp_path, "with", events + [dropped], units_events,
        )

        assert entry["n_groups"] == without_entry["n_groups"] + 1, (
            "premise: the added row is its own event and wins survivorship"
        )
        assert entry["n_filtered"] == without_entry["n_filtered"] + 1, (
            "premise: the output filters drop the added row"
        )
        assert with_dropped == without


class TestTheProductionPath:
    """The same property with stale filtering on, as production builds:
    a losing row leaves the output byte-identical. There step (c) drops it
    as an older version of its event before survivorship (#870)."""

    @pytest.mark.parametrize(
        ("source_type", "version"),
        [("candidate", "25.0.11"), ("dot9", "25.9.9")],
    )
    @pytest.mark.parametrize("differs_in", ["month", "cell"])
    def test_adding_a_losing_row_leaves_the_output_byte_identical(
        self, tmp_path: Path, source_type: str, version: str, differs_in: str,
    ) -> None:
        events = _base_events(tmp_path)
        carried = _carried(events)
        changes: dict[str, object] = {
            "_source_type": source_type, "_source_version": version,
        }
        if differs_in == "month":
            changes["date_start"] = EMPTY_MONTH_START
            changes["date_end"] = EMPTY_MONTH_START
        else:
            changes["priogrid_gid"] = EMPTY_CELL_OF_A
        loser = _copy_of(carried, **changes)
        units_events = events + [loser]

        without, _ = _build(
            tmp_path, "without", events, units_events,
            filter_stale_versions=True,
        )
        with_loser, entry = _build(
            tmp_path, "with", events + [loser], units_events,
            filter_stale_versions=True,
        )

        assert entry["n_older_versions_dropped"] == 1, (
            "premise: step (c) drops the added row as an older version"
        )
        assert with_loser == without
