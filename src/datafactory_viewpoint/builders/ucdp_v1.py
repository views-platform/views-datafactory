"""UCDP viewpoint v1 — production-parity materialized view.

Reads the consolidated event store, applies configurable
survivorship rules, temporal and spatial distribution, then
writes a single Parquet with one row per event-month-cell.

Processing order:
1. Stale-version filtering (configurable via filter_stale_versions):
   the latest annual release supersedes older ones (a0); candidate and
   .9 rows of events no annual release holds are dropped inside the
   annual period (a, b); then, per event id (c, #870): the latest version
   is chosen among the rows as read, the event is withdrawn when step (b)
   drops that version or the newest .9 release strictly newer than its
   latest dated version, covering that version's start month, does not
   hold it, and a kept event keeps only the rows of its latest version
   (an annual-held event its annual rows)
2. Survivorship — one winner per event id (strategy via config). After
   step 1 it chooses only where an event still has several rows. The
   temporal and spatial weights are built from the winners that pass the
   filters of step 5: one row per event, the row the viewpoint emits
   (#863, #688)
3. Temporal distribution — expand summary events (strategy via
   config, with optional per-source-type overrides)
4. Spatial distribution — expand imprecise events across polygon
   cells (ADR-049, strategy via config)
5. Filtering — priogrid_gid, type_of_violence, where_prec
6. Output — Parquet with date_month column, metadata stripped

Non-configurable invariants documented in ADR-023.
Implements ADR-014 (viewpoints as derived views),
ADR-015 (UCDP-specific rules), and
ADR-049 (spatial distribution of imprecise events).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable
from itertools import chain
from typing import NamedTuple

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from datafactory_provenance import (
    DIGEST_SCHEME,
    LEDGER_VERSION,
    append_ledger_entry,
    compute_file_digest,
)
from datafactory_viewpoint.builders import register_builder
from datafactory_viewpoint.declaration import with_declaration
from datafactory_viewpoint.event_units import (
    UNIT_COLUMNS,
    attach_event_units,
    load_event_units,
)
from datafactory_viewpoint.spatial_distribution import (
    get_spatial_distribution,
)
from datafactory_viewpoint.spatial_weights import (
    build_spatial_weight_map,
)
from datafactory_viewpoint.survivorship import _parse_version, get_survivorship
from datafactory_viewpoint.temporal_distribution import (
    TemporalStrategy,
    get_distribution,
)
from datafactory_viewpoint.temporal_weights import (
    build_temporal_weight_map,
)
from datafactory_viewpoint.viewpoint_config import ViewpointConfig
from datafactory_viewpoint.viewpoint_result import ViewpointResult

logger = logging.getLogger(__name__)

DATASET_ID = "ucdp_viewpoint"

# ---- Boundary declarations (ADR-009) ----
# What this layer REQUIRES from the consolidated store
REQUIRED_CONSOLIDATED_FIELDS: set[str] = {
    "id", "_source_type", "_source_version",
    "date_start", "date_end", "date_prec",
    "best", "low", "high",
    "priogrid_gid", "where_prec",
}

# What this layer PRODUCES (columns added to output)
PRODUCED_FIELDS: tuple[str, ...] = ("date_month",)

# What this layer STRIPS (consolidation metadata not in output)
STRIPPED_FIELDS: set[str] = {
    "_source_type", "_source_version", "_ingested_at",
    "_harvest_digest", "_harvest_timestamp",
}


def _fails_min_priogrid_gid(row: dict, config: ViewpointConfig) -> bool:
    return (
        config.min_priogrid_gid is not None
        and (row.get("priogrid_gid") or 0) < config.min_priogrid_gid
    )


def _fails_max_type_of_violence(row: dict, config: ViewpointConfig) -> bool:
    return (
        config.max_type_of_violence is not None
        and (row.get("type_of_violence") or 0) > config.max_type_of_violence
    )


def _fails_exclude_where_prec(row: dict, config: ViewpointConfig) -> bool:
    """A well-located row with an excluded where_prec.

    Rows spread over cells are exempt: spreading gave them their cells.
    """
    return bool(
        config.exclude_where_prec
        and not row.get("_spatial_distributed")
        and row.get("where_prec") in config.exclude_where_prec
    )


#: The output filters, in the order ``_drop_reason`` checks them. Each is
#: named after the ``ViewpointConfig`` field that sets it, and each name is
#: a key of the ledger's ``filtered_by_reason``. A row that fails two is
#: counted once, under the first in this order (#872).
_OUTPUT_FILTERS: tuple[
    tuple[str, Callable[[dict, ViewpointConfig], bool]], ...
] = (
    ("min_priogrid_gid", _fails_min_priogrid_gid),
    ("max_type_of_violence", _fails_max_type_of_violence),
    ("exclude_where_prec", _fails_exclude_where_prec),
)

#: The filter names, in the order they are checked.
FILTER_REASONS: tuple[str, ...] = tuple(name for name, _ in _OUTPUT_FILTERS)


def _drop_reason(row: dict, config: ViewpointConfig) -> str | None:
    """The first output filter the row fails, or None if it passes all.

    Checked in ``_OUTPUT_FILTERS`` order, so a row failing two filters is
    reported under the first.
    """
    return next(
        (name for name, fails in _OUTPUT_FILTERS if fails(row, config)),
        None,
    )


def _passes_filters(
    row: dict, config: ViewpointConfig,
) -> bool:
    """Check if an event row passes all configured filters."""
    return _drop_reason(row, config) is None


def _ordered_versions(versions: list[str]) -> list[str]:
    """Versions in version order, then by their text.

    The text is the tie-break: two spellings that parse to the same
    version (``26.0.1``, ``26.0.01``) would otherwise keep whatever order
    they arrived in, which follows a set's iteration order and so can
    differ between two runs of the same build — and move the digest of a
    file that declares them.
    """
    return sorted(versions, key=lambda v: (_parse_version(v), v))


#: How many start months a .9 release covers. UCDP's .9 release
#: ``YY.9.MM`` holds the events that start in the 13 months ending in
#: month MM of 20YY: ``26.9.11`` starts November 2025 and ends November
#: 2026 (checked on UCDP's API for 26.9.1, 26.9.3, 26.9.10 and 26.9.11,
#: 2026-12-24; 92 of the 98 local releases from 18.9.1 to 26.9.2 begin
#: exactly there, the rest hold a few older stray events). Read from the
#: name, never from the dates in the file: 26.9.11 holds events ending
#: in December 2026, a month it does not cover (#870).
DOT9_WINDOW_MONTHS = 13

#: The largest share of the events one .9 release judges that it may
#: withdraw before the build refuses (#870). Counted in distinct event
#: ids, so an event repeated in many candidate releases counts once.
#: Checked for every judging release with at least ``MIN_JUDGED_EVENTS``
#: judged events, the newest included, so events another release judges
#: cannot hide a truncated newest download. Measured in events on
#: complete downloads from UCDP's API (2026-12-24, with annual 25.1 or
#: 26.1 before them): 26.9.11 withdraws 6.7% today; replaying February to
#: June 2026, newest judges 11.7% to 15.9% and older judges, each judging
#: its one oldest month, 9.1% to 21.5%. The laptop's copies of 26.9.1 and
#: 26.9.2, each one page of 1,000 events short, withdraw 43.5% and 58.0%
#: as older judges: 30% refuses both, 8.5 points above the highest
#: complete share. As the newest judge the short 26.9.2 withdraws only
#: 19.1% and passes; there the exact-count check of the download
#: (``fetch_paginated``) is the guard.
MAX_WITHDRAWN_SHARE = 0.30

#: A judging release is held to ``MAX_WITHDRAWN_SHARE`` only when it
#: judges at least this many events. Below that a share is noise: 2 of
#: 3 is 67%. The newest .9 release judged 17,898 events on 2026-12-24.
MIN_JUDGED_EVENTS = 100

#: A judge with fewer than ``MIN_JUDGED_EVENTS`` but at least
#: ``SMALL_JUDGE_MIN_EVENTS`` judged events refuses above
#: ``SMALL_JUDGE_MAX_SHARE``. A release that withdraws nearly all it
#: judges is broken (ids renumbered, the wrong file); a healthy one
#: withdraws far less (above), and all 10 of 10 events at the highest
#: complete share (21.5%) happens by chance about once in five million.
SMALL_JUDGE_MIN_EVENTS = 10
SMALL_JUDGE_MAX_SHARE = 0.9

#: A .9 release judges the candidate release of its own month. That
#: rests on the candidate release being a subset of it: on all 72 local
#: and downloaded pairs (``YY.0.M`` and ``YY.9.M``, 2020 to 26.0.11) no
#: candidate event was missing from its .9 release (checked 2026-12-25).
#: The build refuses when a same-month candidate release has more than
#: this share of its events missing from its .9 release, and at least
#: ``SAME_MONTH_MIN_EVENTS`` of them.
SAME_MONTH_MAX_SHARE = 0.05
SAME_MONTH_MIN_EVENTS = 20


def _non_numeric(versions: list[str]) -> list[str]:
    """The versions that are not dot-separated integers, sorted.

    ``_parse_version`` maps such a version to ``(0,)``, so no ordering by
    version can be trusted while one is present.
    """
    return sorted(
        v for v in versions if not all(p.isdigit() for p in v.split("."))
    )


def _release_months(versions: list[str], kind_digit: int) -> dict[str, int]:
    """The month each readable ``YY.<kind_digit>.MM`` release completes.

    Counted as ``year * 12 + month - 1``, the same count as
    :func:`_start_months`. Candidate releases are ``YY.0.MM`` and .9
    releases ``YY.9.MM``, with a two-digit year. A version that is not
    numeric (:func:`_non_numeric`), has another shape, a year that is not
    two digits ("2026.9.11") or names no calendar month is left out; the
    caller decides whether to refuse it.
    """
    # Not redundant with `_parse_version`: `int(" 12")` accepts spaces, so
    # it alone would read "26.9.12 " as 26.9.12.
    non_numeric = set(_non_numeric(versions))
    months: dict[str, int] = {}
    for version in versions:
        if version in non_numeric or len(version.split(".")[0]) != 2:
            continue
        parts = _parse_version(version)
        if len(parts) == 3 and parts[1] == kind_digit and 1 <= parts[2] <= 12:
            months[version] = (2000 + parts[0]) * 12 + parts[2] - 1
    return months


def _dot9_release_months(
    dot9_names: list[str],
) -> tuple[dict[str, int], list[str]]:
    """The month each readable .9 release completes, and the names that
    are not ``YY.9.MM`` (#870).

    Raises:
        ValueError: Two readable names name the same month.
    """
    dot9_month = _release_months(dot9_names, 9)
    unreadable = sorted(set(dot9_names) - set(dot9_month))
    by_month: dict[int, list[str]] = {}
    for name, month in dot9_month.items():
        by_month.setdefault(month, []).append(name)
    same_month = sorted(n for ns in by_month.values() if len(ns) > 1 for n in ns)
    if same_month:
        raise ValueError(
            f"UCDP .9 releases {same_month} name the same month, so which "
            f"one is newer cannot be told (#870)."
        )
    return dot9_month, unreadable


def _refuse_unreadable_names(
    table: pa.Table,
    annual_ids: pa.Array,
    unreadable: dict[str, list[str]],
) -> None:
    """Refuse a release name that cannot be read when the release has rows
    the rule must rank: rows left after the annual steps, of events no
    annual release holds. Otherwise warn; such a release's rows all lose
    to the annual release (#870).

    Args:
        table: The rows after the annual steps.
        annual_ids: The event ids the annual releases hold.
        unreadable: Unreadable names by kind, ``"dot9"`` or
            ``"candidate"``.

    Raises:
        ValueError: Naming the releases, and for .9 releases their
            harvested files.
    """
    types = table.column("_source_type")
    ids = table.column("id")
    not_annual = pc.invert(pc.is_in(ids, value_set=annual_ids, skip_nulls=True))
    for kind, names in unreadable.items():
        if not names:
            continue
        mine = pc.and_(
            pc.equal(types, kind),
            pc.is_in(table.column("_source_version"), value_set=pa.array(names)),
        )
        with_rows = sorted(set(pc.filter(
            table.column("_source_version"),
            pc.fill_null(pc.and_(mine, not_annual), False),
        ).to_pylist()))
        pattern = "YY.9.MM" if kind == "dot9" else "YY.0.MM"
        if with_rows:
            where = ""
            if kind == "dot9":
                files = ", ".join(f"ucdp_ged_dot9_{n}.parquet" for n in with_rows)
                where = (
                    f" They come from the harvested file(s) {files} in the .9 "
                    f"data folder (data/raw/ucdp_dot9 by default)."
                )
            raise ValueError(
                f"UCDP {kind} releases {with_rows} are not named {pattern} with "
                f"a two-digit year, so how new they are cannot be read, and "
                f"they hold rows outside the annual period (#870).{where} "
                f"Check docs/sources/ucdp.md (Delivery facts) and whether UCDP "
                f"changed its naming."
            )
        logger.warning(
            "UCDP %s releases %s are not named %s; every row of theirs left "
            "after the annual steps is of an event an annual release holds, "
            "so they rank nothing",
            kind, names, pattern,
        )


#: A start date given as text is read when it begins with a zero-padded
#: ISO date whose month is 01 to 12.
_ISO_DATE = r"^(?P<year>\d{4})-(?P<month>0[1-9]|1[0-2])-\d{2}"


def _start_months(
    date_start: pa.ChunkedArray,
) -> tuple[pa.ChunkedArray, pa.ChunkedArray]:
    """Each row's start month as ``year * 12 + month - 1``, and which text
    start dates could not be read.

    Takes text that begins ``YYYY-MM-DD`` (the store's form), dates, or
    timestamps. A timestamp with a time zone is read in that zone, which
    is the calendar date UCDP wrote. A missing date gives a null month; a
    text date that does not begin with a zero-padded ``YYYY-MM-DD`` with
    a month from 01 to 12 gives a null month and is marked unreadable.
    The caller decides whether an unreadable date matters. No ``if_else``
    over text: in pyarrow 19.0.1 it can return a corrupt array for a
    multi-chunk column.
    """
    kind = date_start.type
    if pa.types.is_date(kind) or pa.types.is_timestamp(kind):
        year = pc.cast(pc.year(date_start), pa.int64())
        month = pc.cast(pc.month(date_start), pa.int64())
        months = pc.add(pc.multiply(year, 12), pc.subtract(month, 1))
        return months, pc.and_(pc.is_valid(date_start), pc.is_null(date_start))
    text = pc.cast(date_start, pa.string())
    parts = pc.extract_regex(text, _ISO_DATE)
    year = pc.cast(pc.struct_field(parts, "year"), pa.int64())
    month = pc.cast(pc.struct_field(parts, "month"), pa.int64())
    months = pc.add(pc.multiply(year, 12), pc.subtract(month, 1))
    return months, pc.and_(pc.is_valid(text), pc.is_null(parts))


def _versions_before_annual(table: pa.Table, starts: pa.ChunkedArray) -> pa.Table:
    """Every candidate and .9 row as read, before the annual steps: what
    each .9 release holds, and every version an event's latest version is
    chosen from (#870). Five columns: kind, release, id, start month and
    end date."""
    keep = pc.or_(
        pc.equal(table.column("_source_type"), "dot9"),
        pc.equal(table.column("_source_type"), "candidate"),
    )
    return pa.table({
        "_source_type": pc.filter(table.column("_source_type"), keep),
        "_source_version": pc.filter(table.column("_source_version"), keep),
        "id": pc.filter(table.column("id"), keep),
        "start": pc.filter(starts, keep),
        "date_end": pc.filter(table.column("date_end"), keep),
    })


def _events_per_judge(
    judge: pa.ChunkedArray, ids: pa.ChunkedArray, mask: pa.ChunkedArray,
    id_space: int,
) -> dict[int, int]:
    """The number of distinct event ids per judge among the masked rows."""
    keys = pc.add(
        pc.multiply(pc.filter(judge, mask), id_space), pc.filter(ids, mask),
    ).unique()
    return {
        d["values"]: d["counts"]
        for d in pc.value_counts(pc.divide(keys, id_space)).to_pylist()
    }


#: Two working columns: each row's start month and whether its text start
#: date was unreadable, added before the annual steps and dropped after
#: step (c) (#870).
_START_MONTH = "_start_month"
_START_UNREADABLE = "_start_unreadable"

#: Event ids are packed with a release index as ``index * ID_SPACE + id``.
ID_SPACE = 2**40

#: Start months are packed below a release rank as ``rank * START_SPACE
#: + code``; a month count (``year * 12 + month - 1``) is below 2**20.
START_SPACE = 2**20


def _ranks(
    types: pa.ChunkedArray,
    versions: pa.ChunkedArray,
    dot9_month: dict[str, int],
    candidate_month: dict[str, int],
) -> pa.ChunkedArray:
    """Each row's release rank: twice the month a release completes, plus
    one for a .9 release, so a .9 release outranks the candidate release of
    its own month. 0 for a candidate or .9 name that cannot be read (such
    names are refused unless they rank nothing); null for annual rows."""
    dot9_names = sorted(dot9_month)
    candidate_names = sorted(candidate_month)
    dot9_rank = pc.take(
        pa.array([2 * dot9_month[n] + 1 for n in dot9_names], pa.int64()),
        pc.index_in(versions, value_set=pa.array(dot9_names, pa.string())),
    )
    candidate_rank = pc.take(
        pa.array([2 * candidate_month[n] for n in candidate_names], pa.int64()),
        pc.index_in(versions, value_set=pa.array(candidate_names, pa.string())),
    )
    # Integers only in `if_else`: over a multi-chunk text column with a
    # null scalar it returns a corrupt array in pyarrow 19.0.1.
    return pc.if_else(
        pc.equal(types, "dot9"),
        pc.fill_null(dot9_rank, 0),
        pc.if_else(
            pc.equal(types, "candidate"),
            pc.fill_null(candidate_rank, 0),
            pa.scalar(None, pa.int64()),
        ),
    )


class Versions(NamedTuple):
    """Step (c)'s two masks over the table, true for a row to drop."""

    #: Every candidate and .9 row of an event a newer .9 release withdrew,
    #: or whose latest version step (b) drops.
    withdrawn: pa.ChunkedArray
    #: Every candidate and .9 row of a kept event that is not its latest
    #: version, including those of events an annual release holds.
    older: pa.ChunkedArray


def _withdrawn_and_older_versions(
    table: pa.Table,
    before_annual: pa.Table,
    annual_ids: pa.Array,
    annual_cutoff: str | None,
    dot9_month: dict[str, int],
    candidate_month: dict[str, int],
) -> Versions:
    """Which rows go: events a newer .9 release withdrew, and every row of
    a kept event that is not its latest version (#870).

    Decided per event id:

    1. An event an annual release holds keeps its annual rows only; the
       annual release wins its own period (steps a0 and b).
    2. Otherwise its latest version is its row, among the rows as read
       before the annual steps, from the newest release holding it, by the
       month a release completes; a .9 release outranks the candidate
       release of its own month. Within one release, the row with the
       later start month is the latest.
    3. If step (b) drops that latest version (it lies in the annual
       period, ``annual_cutoff``, and no annual release holds the id), the
       event goes: a newer release placed it where the annual release
       says it is not.
    4. Otherwise it is judged by its latest dated version: the judge is
       the newest .9 release strictly newer than that version's release
       whose window (``DOT9_WINDOW_MONTHS`` start months ending in the
       month its name gives) covers its start month. The event is
       withdrawn, every row, if and only if a judge exists and holds the
       id at no start month in its own download. No dated version, or no
       judge: kept.
    5. A kept event keeps only the rows of its latest version, so the row
       the decision read is the row the viewpoint emits, whatever the
       survivorship strategy.

    The download's health is checked per judge, in distinct events: of the
    events older releases place in a judge's window whose latest version
    is no newer than the judge, the share it does not hold; its own rows
    are not counted. A same-month candidate release is checked against its
    .9 release.

    Args:
        table: The rows after the annual steps, with the working columns
            ``_START_MONTH`` and ``_START_UNREADABLE``.
        before_annual: :func:`_versions_before_annual` of the store as read.
        annual_ids: The event ids the annual releases hold.
        annual_cutoff: The last ``date_end`` of the annual period; None
            without an annual release.
        dot9_month, candidate_month: The month of each readable release.

    Raises:
        ValueError: An event id outside 0 to ``ID_SPACE`` on a candidate or
            .9 row, as read or after the annual steps; and, about rows that
            can be judged or held only (candidate and .9 rows of events no
            annual release holds, starting in the span the windows cover,
            or with an odd date in the covered years): an unreadable start
            date, a missing event id; or a download health check failing
            (``MAX_WITHDRAWN_SHARE``, ``SMALL_JUDGE_MAX_SHARE``,
            ``SAME_MONTH_MAX_SHARE``).
    """
    ids = table.column("id")
    types = table.column("_source_type")
    versions = table.column("_source_version")
    starts = table.column(_START_MONTH)
    is_dot9 = pc.equal(types, "dot9")
    is_candidate = pc.equal(types, "candidate")
    could_be_judged = pc.or_(is_dot9, is_candidate)
    # `skip_nulls`: a null id is held by no annual release, even when an
    # annual row has a null id too.
    in_annual = pc.is_in(ids, value_set=annual_ids, skip_nulls=True)
    annual_held = pc.and_(could_be_judged, in_annual)
    decidable = pc.and_(could_be_judged, pc.invert(in_annual))
    pre_ids = before_annual.column("id")

    # Every id that is packed below must fit the packing.
    for column in (pc.drop_null(pc.filter(ids, could_be_judged)),
                   pc.drop_null(pre_ids)):
        if len(column) and (
            pc.min(column).as_py() < 0 or pc.max(column).as_py() >= ID_SPACE
        ):
            raise ValueError(
                f"Event ids outside 0 to {ID_SPACE} on candidate or .9 rows; "
                f"the .9 rule cannot pack them (#870). Check the harvested "
                f"files."
            )

    dot9_list = sorted(dot9_month, key=dot9_month.__getitem__)
    dot9_values = pa.array(dot9_list, pa.string())
    rank = _ranks(types, versions, dot9_month, candidate_month)
    pre_rank = _ranks(
        before_annual.column("_source_type"),
        before_annual.column("_source_version"), dot9_month, candidate_month,
    )
    pre_is_dot9 = pc.equal(before_annual.column("_source_type"), "dot9")
    held_keys = pc.add(
        pc.multiply(
            pc.cast(pc.index_in(
                pc.filter(before_annual.column("_source_version"), pre_is_dot9),
                value_set=dot9_values,
            ), pa.int64()),
            ID_SPACE,
        ),
        pc.filter(pre_ids, pre_is_dot9),
    ).unique()

    def windows_covering(start: int, newer_than_rank: int) -> list[int]:
        """Indexes of .9 releases ranked above ``newer_than_rank`` whose
        window covers ``start``; a .9 release's rank is 2 * month + 1."""
        return [
            j for j, n in enumerate(dot9_list)
            if 2 * dot9_month[n] + 1 > newer_than_rank
            and dot9_month[n] - DOT9_WINDOW_MONTHS + 1 <= start <= dot9_month[n]
        ]

    # ---- Each event's latest version, from the rows as read ----
    # Packed as (rank * START_SPACE + start code) * 2 + survives (b); the
    # start code is 0 without a start date, else start + 1. The largest per
    # event is its latest version, and the largest with a start date its
    # latest dated version.
    pre_contender = pc.fill_null(pc.and_(
        pc.is_valid(pre_ids),
        pc.invert(pc.is_in(pre_ids, value_set=annual_ids, skip_nulls=True)),
    ), False)
    pre_code = pc.fill_null(pc.add(before_annual.column("start"), 1), 0)
    pre_version_key = pc.add(pc.multiply(pre_rank, START_SPACE), pre_code)
    if annual_cutoff is None:
        pre_survives = pc.is_valid(pre_ids)
    else:
        # As step (b): a row of an event no annual release holds survives
        # only after the annual period; a missing end date does not (#603).
        pre_survives = pc.fill_null(pc.greater(
            before_annual.column("date_end"), pa.scalar(annual_cutoff),
        ), False)
    pre_key = pc.add(
        pc.multiply(pre_version_key, 2), pc.cast(pre_survives, pa.int64()),
    )
    pre_dated_key = pc.if_else(
        pc.greater(pre_code, 0), pre_version_key, pa.scalar(None, pa.int64()),
    )
    latest = pa.table({
        "id": pc.filter(pre_ids, pre_contender),
        "key": pc.filter(pre_key, pre_contender),
        "dated": pc.filter(pre_dated_key, pre_contender),
    }).group_by("id").aggregate([("key", "max"), ("dated", "max")])
    event_ids = latest.column("id").combine_chunks()
    event_key = latest.column("key_max")
    event_version = pc.divide(event_key, 2)
    dropped_by_b = pc.equal(pc.subtract(event_key, pc.multiply(event_version, 2)), 0)
    dated = latest.column("dated_max")

    # ---- Readability, for rows that can be judged or held only ----
    if dot9_month:
        first_covered = min(dot9_month.values()) - DOT9_WINDOW_MONTHS + 1
        last_covered = max(dot9_month.values())
        first_year, last_year = first_covered // 12, last_covered // 12
        newest = dot9_list[-1]
        bad_dates = pc.filter(
            table.column("date_start"),
            pc.fill_null(pc.and_(table.column(_START_UNREADABLE), decidable),
                         False),
        ).to_pylist()
        in_span_bad = [
            d for d in bad_dates
            if not str(d)[:4].isdigit()
            or first_year <= int(str(d)[:4]) <= last_year
        ]
        if in_span_bad:
            raise ValueError(
                f"{len(in_span_bad)} candidate or .9 start date(s) in the "
                f"years the .9 windows cover ({first_year} to {last_year}) do "
                f"not begin with a zero-padded YYYY-MM-DD with a month from 01 "
                f"to 12 (first: {in_span_bad[0]!r}), so which window covers "
                f"them cannot be read (#870)."
            )
        in_span = pc.fill_null(pc.and_(
            decidable,
            pc.and_(pc.greater_equal(starts, first_covered),
                    pc.less_equal(starts, last_covered)),
        ), False)
        held_in_span = pc.fill_null(pc.and_(
            pre_is_dot9,
            pc.and_(pc.greater_equal(before_annual.column("start"), first_covered),
                    pc.less_equal(before_annual.column("start"), last_covered)),
        ), False)
        n_null_ids = (
            pc.sum(pc.cast(pc.and_(in_span, pc.is_null(ids)), pa.int64())).as_py()
            or 0
        ) + (
            pc.sum(pc.cast(pc.and_(held_in_span, pc.is_null(pre_ids)),
                           pa.int64())).as_py() or 0
        )
        if n_null_ids:
            raise ValueError(
                f"{n_null_ids} candidate or .9 row(s) starting in the span "
                f"the .9 windows cover have no event id, so whether a .9 "
                f"release holds them cannot be told (#870). Re-run "
                f"consolidation, or check the harvested files."
            )

        # ---- Download health: per judge, in distinct events ----
        # A row in the span is counted under the newest .9 release at
        # least as new as its own release that covers its start month,
        # when its event's latest version is no newer than that release (an
        # event a newer release re-added is not the judge's to lack). A .9
        # release's own rows are held by definition and not counted.
        pair = pc.if_else(
            in_span,
            pc.add(pc.multiply(rank, START_SPACE), starts),
            pa.scalar(None, pa.int64()),
        )
        guard_judge_of: dict[int, int] = {}
        for p in pc.unique(pair).to_pylist():
            if p is None:
                continue
            p_rank, p_start = divmod(p, START_SPACE)
            judges = windows_covering(p_start, p_rank - 1)
            if judges:
                guard_judge_of[p] = max(judges)
        guard_pairs = sorted(guard_judge_of)
        guard_judge = pc.take(
            pa.array([guard_judge_of[p] for p in guard_pairs], pa.int64()),
            pc.index_in(pair, value_set=pa.array(guard_pairs, pa.int64())),
        )
        guard_judge_rank = pc.take(
            pa.array([2 * dot9_month[n] + 1 for n in dot9_list], pa.int64()),
            guard_judge,
        )
        event_rank = pc.divide(
            pc.take(event_version, pc.index_in(ids, value_set=event_ids)),
            START_SPACE,
        )
        own = pc.if_else(
            is_dot9,
            pc.cast(pc.index_in(versions, value_set=dot9_values), pa.int64()),
            pa.scalar(None, pa.int64()),
        )
        counted = pc.fill_null(pc.and_(
            pc.fill_null(pc.not_equal(guard_judge, own), pc.is_valid(guard_judge)),
            pc.less_equal(event_rank, guard_judge_rank),
        ), False)
        lacking = pc.and_(counted, pc.invert(pc.fill_null(pc.is_in(
            pc.add(pc.multiply(guard_judge, ID_SPACE), ids), value_set=held_keys,
        ), False)))
        n_counted = _events_per_judge(guard_judge, ids, counted, ID_SPACE)
        n_lacking = _events_per_judge(guard_judge, ids, lacking, ID_SPACE)
        for j in sorted(n_counted):
            name = dot9_list[j]
            counted_events, lacking_events = n_counted[j], n_lacking.get(j, 0)
            share = lacking_events / counted_events
            logger.info(
                "%s .9 release %s: of the %d events older releases place in "
                "its window, it lacks %d (%.1f%%)",
                "Newest" if name == newest else "Older",
                name, counted_events, lacking_events, 100 * share,
            )
            if counted_events >= MIN_JUDGED_EVENTS:
                bound = MAX_WITHDRAWN_SHARE
            elif counted_events >= SMALL_JUDGE_MIN_EVENTS:
                bound = SMALL_JUDGE_MAX_SHARE
            else:
                continue
            if share > bound:
                err_msg = (
                    f".9 release {name} would withdraw {lacking_events} of the "
                    f"{counted_events} events it judges ({share:.0%}), above "
                    f"the bound of {bound:.0%} (#870). A .9 download that lost "
                    f"events, or event ids renumbered by UCDP, would look like "
                    f"this. Check {name} before building."
                )
                logger.error(err_msg)
                raise ValueError(err_msg)

        # ---- A same-month candidate release must be a subset of its .9 ----
        month_to_dot9 = {dot9_month[n]: j for j, n in enumerate(dot9_list)}
        same_month = [n for n in sorted(candidate_month)
                      if candidate_month[n] in month_to_dot9]
        if same_month:
            own_release = pc.index_in(
                versions, value_set=pa.array(same_month, pa.string()),
            )
            selected = pc.fill_null(pc.and_(
                pc.and_(is_candidate, in_span), pc.is_valid(own_release),
            ), False)
            packed = pc.add(
                pc.multiply(pc.cast(pc.filter(own_release, selected), pa.int64()),
                            ID_SPACE),
                pc.filter(ids, selected),
            ).unique()
            release_index = pc.divide(packed, ID_SPACE)
            to_dot9 = pc.take(
                pa.array([month_to_dot9[candidate_month[n]] for n in same_month],
                         pa.int64()),
                release_index,
            )
            in_its_dot9 = pc.is_in(
                pc.add(pc.multiply(to_dot9, ID_SPACE),
                       pc.subtract(packed, pc.multiply(release_index, ID_SPACE))),
                value_set=held_keys,
            )
            events = {d["values"]: d["counts"]
                      for d in pc.value_counts(release_index).to_pylist()}
            missing = {d["values"]: d["counts"] for d in pc.value_counts(
                pc.filter(release_index, pc.invert(in_its_dot9))).to_pylist()}
            for k, name in enumerate(same_month):
                if k not in events:
                    continue
                n_events, n_missing = events[k], missing.get(k, 0)
                dot9_name = dot9_list[month_to_dot9[candidate_month[name]]]
                logger.info(
                    "Candidate %s: %d of its %d events are missing from .9 "
                    "release %s of the same month",
                    name, n_missing, n_events, dot9_name,
                )
                if n_missing >= SAME_MONTH_MIN_EVENTS and (
                    n_missing > SAME_MONTH_MAX_SHARE * n_events
                ):
                    err_msg = (
                        f"{n_missing} of the {n_events} events of candidate "
                        f"release {name} are missing from .9 release "
                        f"{dot9_name} of the same month, which judges it "
                        f"(#870). Until now every same-month candidate "
                        f"release was a subset of its .9 release; check both "
                        f"downloads before building."
                    )
                    logger.error(err_msg)
                    raise ValueError(err_msg)

    # ---- The decision, per event ----
    judge_of_key: dict[int, int] = {}
    for key in pc.unique(dated).to_pylist():
        if key is None:
            continue
        key_rank, code_value = divmod(key, START_SPACE)
        if key_rank == 0:
            continue
        judges = windows_covering(code_value - 1, key_rank)
        if judges:
            judge_of_key[key] = max(judges)
    judged_keys = sorted(judge_of_key)
    event_judge = pc.take(
        pa.array([judge_of_key[k] for k in judged_keys], pa.int64()),
        pc.index_in(dated, value_set=pa.array(judged_keys, pa.int64())),
    )
    event_held = pc.is_in(
        pc.add(pc.multiply(event_judge, ID_SPACE), event_ids),
        value_set=held_keys,
    )
    goes = pc.or_kleene(
        dropped_by_b,
        pc.and_kleene(pc.is_valid(event_judge), pc.invert(event_held)),
    )
    withdrawn_events = pc.filter(event_ids, pc.fill_null(goes, False))
    contenders = pc.fill_null(pc.and_(decidable, pc.is_valid(ids)), False)
    withdrawn = pc.fill_null(pc.and_(
        contenders, pc.is_in(ids, value_set=withdrawn_events),
    ), False)
    row_version = pc.add(
        pc.multiply(rank, START_SPACE), pc.fill_null(pc.add(starts, 1), 0),
    )
    latest_version = pc.take(event_version, pc.index_in(ids, value_set=event_ids))
    # Kleene logic: `latest_version` is null outside `contenders`, and plain
    # `or_` would let that null overrule a true `annual_held`.
    older = pc.fill_null(pc.or_kleene(
        annual_held,
        pc.and_kleene(
            pc.and_(contenders, pc.invert(withdrawn)),
            pc.not_equal(row_version, latest_version),
        ),
    ), False)
    logger.info(
        "Events withdrawn by a newer .9 release, or whose latest version lies "
        "in the annual period the annual release does not hold: %d (%d rows)",
        len(withdrawn_events),
        pc.sum(pc.cast(withdrawn, pa.int64())).as_py() or 0,
    )
    return Versions(withdrawn, older)


def build_ucdp_v1(
    config: ViewpointConfig,
) -> ViewpointResult:
    """Build UCDP viewpoint v1 from a consolidated event store.

    The steps are listed in the module docstring; stale-version
    filtering, step (c) included, is described in ADR-023 and its
    amendment of 2026-12-24 (#870).

    Uses sorted-group processing to avoid materializing all events
    as Python dicts simultaneously: rows become dicts one event group,
    or one batch of winners, at a time. The output is still accumulated
    as Python lists before it is written.

    Returns:
        ViewpointResult with record counts and output digest.

    Raises:
        FileNotFoundError: If the consolidated store doesn't exist.
        ValueError: If the store is empty or has invalid data.
    """
    # Validate source exists
    if not config.consolidated_path.exists():
        err_msg = (
            f"Consolidated store not found: "
            f"{config.consolidated_path}"
        )
        logger.error(err_msg)
        raise FileNotFoundError(err_msg)

    # Read consolidated store, skipping metadata columns not
    # needed for processing (keep _source_type/_source_version
    # for survivorship, skip _ingested_at/_harvest_* metadata).
    schema = pq.read_schema(config.consolidated_path)
    skip_cols = STRIPPED_FIELDS - REQUIRED_CONSOLIDATED_FIELDS
    read_cols = [
        c for c in schema.names if c not in skip_cols
    ]
    table = pq.read_table(
        config.consolidated_path, columns=read_cols,
    )
    n_read = table.num_rows
    if n_read == 0:
        err_msg = "Consolidated store is empty"
        logger.error(err_msg)
        raise ValueError(err_msg)

    # Every row the consolidated store holds was tagged with its source
    # type and version when it was ingested (ADR-013). Checked here, before
    # anything reads them: stale-version filtering would otherwise drop such
    # a row as stale or fail on it obscurely, and the declaration written
    # with the output names releases by these two columns (#676).
    _untagged_types = table.column("_source_type").null_count
    _untagged_versions = table.column("_source_version").null_count
    if _untagged_types or _untagged_versions:
        err_msg = (
            f"{_untagged_types} row(s) lack _source_type and "
            f"{_untagged_versions} lack _source_version; the consolidated "
            f"store at {config.consolidated_path} is malformed — re-run "
            f"consolidation before building the viewpoint"
        )
        logger.error(err_msg)
        raise ValueError(err_msg)

    logger.info(
        "Read consolidated store: %d events from %s",
        n_read, config.consolidated_path,
    )
    n_stale = 0
    n_withdrawn_by_newer_dot9 = 0
    n_older_versions_dropped = 0

    # Filter stale non-annual versions (ADR-023).
    # Controlled by config.filter_stale_versions.
    if config.filter_stale_versions:
        # VIEWSER's GedLoader processes sources in a specific order:
        # 1. Annual is loaded first (authoritative, curated).
        # 2. .9 monthly release overwrites the trailing 12 months.
        # 3. Candidate updates individual months.
        #
        # For months covered by the annual, ONLY annual events
        # exist in VIEWSER — candidate and .9 events for those
        # months are replaced. We replicate this by:
        #   a0) Letting the latest annual release supersede older
        #       ones for the span it covers (#595)
        #   a) Determining the annual's temporal coverage
        #   b) Dropping candidate/.9 rows whose event id doesn't
        #      appear in the annual, inside the annual period
        #   c) Deciding per event id (#870): its latest version is
        #      chosen among the rows as read, before a0 and b; the
        #      event is withdrawn, every row, when step (b) drops that
        #      version, or when the newest .9 release strictly newer
        #      than its latest dated version and covering that
        #      version's start month does not hold it; a kept event
        #      keeps only its latest version's rows, an annual-held
        #      event its annual rows
        source_types = table.column("_source_type")
        source_versions = table.column("_source_version")
        n_before = table.num_rows

        # What each .9 release holds, read before the annual steps: a
        # judge in step (c) holds an event even when the annual steps
        # removed its own row of it (#870). The names are checked here.
        # Start months, parsed once and carried through the annual steps
        # as two columns dropped again after step (c).
        starts, unreadable_starts = _start_months(table.column("date_start"))
        table = table.append_column(_START_MONTH, starts).append_column(
            _START_UNREADABLE, unreadable_starts,
        )
        del unreadable_starts
        before_annual = _versions_before_annual(table, starts)
        del starts
        kinds_before = before_annual.column("_source_type")
        dot9_month, unreadable_dot9 = _dot9_release_months(
            pc.filter(before_annual.column("_source_version"),
                      pc.equal(kinds_before, "dot9")).unique().to_pylist(),
        )
        candidate_names = pc.filter(
            before_annual.column("_source_version"),
            pc.equal(kinds_before, "candidate"),
        ).unique().to_pylist()
        candidate_month = _release_months(candidate_names, 0)
        unreadable_candidates = sorted(set(candidate_names) - set(candidate_month))
        del kinds_before
        annual_cutoff_for_c: str | None = None

        # (a0) The latest annual release supersedes older ones
        # for the span it covers (#595).
        #
        # UCDP does not only revise events between annual
        # releases — it deletes and merges them. The store is
        # append-only by design (ADR-013), so an event dropped in
        # v26.1 still carries its v25.1 row here. Without this
        # step that row is annual, so (b) keeps it
        # unconditionally, (c) never looks at annual, and
        # survivorship cannot help because the id has no
        # competing row. The deleted event gets republished.
        #
        # This runs BEFORE (a) deliberately: a .9 or candidate
        # row for a deleted event is then dropped with it,
        # because its id is no longer among annual_ids.
        #
        # Supersession is bounded by the latest release's own
        # coverage, and that bound is UPPER-ONLY: an older row
        # whose event ends after the latest release's last event
        # survives, because the latest release says nothing about
        # that period and cannot be read as having withdrawn
        # anything there. Today it selects nothing (v26.1 spans
        # 1989-2025, v25.1 spans 1989-2024), but a release ending
        # earlier than its predecessor must not silently delete
        # the trailing years.
        #
        # There is deliberately NO lower bound, and a release
        # whose coverage STARTS later than its predecessor's would
        # therefore delete the earlier history (#598). The bound
        # cannot be fixed here: max(date_end) is a sound proxy for
        # where coverage ends because a release is dense up to its
        # cutoff, but min(date_start) is not a proxy for where
        # coverage begins — in a sparse store it is just the
        # earliest event that happens to be present. The declared
        # span is in the snapshot filename and is discarded by
        # _ANNUAL_PATTERN during consolidation, so closing the gap
        # means carrying it into the store. Every UCDP annual
        # release so far starts at 1989.
        #
        # When the upper clause does select rows, (a)'s
        # annual_cutoff and annual_ids then span two releases.
        # That is correct, because the two releases legitimately
        # cover different periods.
        annual_mask = pc.equal(source_types, "annual")
        annual_versions = pc.filter(source_versions, annual_mask)
        distinct_annual = annual_versions.unique().to_pylist()

        # Refuse to supersede unless the annual versions are
        # totally ordered by _parse_version. Two ways they are not:
        #
        #  - a non-numeric string, which _parse_version maps to
        #    (0,). In (c) that only loses a preference; here it
        #    would elect the wrong release as latest and delete
        #    the real one.
        #  - two distinct strings that parse to the SAME tuple,
        #    e.g. "26.1" and "26.01" both give (26, 1), because
        #    _ANNUAL_PATTERN captures [\d.]+ from the filename.
        #    max() would then keep whichever unique() happened to
        #    return first, making the outcome depend on row order
        #    in the store.
        #
        # Either way the ordering is not trustworthy, so overcount
        # visibly rather than delete silently.
        unorderable = _non_numeric(distinct_annual)
        # A null date_end among annual rows must not reach the
        # span comparison. pc.max skips nulls, pc.greater against
        # a null scalar yields null, and filter() drops null — so
        # an all-null newest release would delete every annual row
        # in silence, this step included. Step (a) raises TypeError
        # on such a list, which is the behaviour ADR-011 wants, so
        # standing aside restores it rather than inventing a second
        # error path.
        annual_ends = pc.filter(table.column("date_end"), annual_mask)
        n_null_ends = (
            pc.sum(pc.cast(pc.is_null(annual_ends), "int64")).as_py() or 0
        )
        parsed: dict[tuple[int, ...], list[str]] = {}
        for v in distinct_annual:
            parsed.setdefault(_parse_version(v), []).append(v)
        ambiguous = sorted(
            v
            for versions in parsed.values()
            if len(versions) > 1
            for v in versions
        )
        if unorderable or ambiguous or n_null_ends:
            logger.warning(
                "Not superseding any annual release: versions not "
                "totally ordered (non-numeric: %s; ambiguous: %s) "
                "or %d annual rows have a null date_end. "
                "Superseded events may remain in the output.",
                unorderable,
                ambiguous,
                n_null_ends,
            )
        elif len(distinct_annual) > 1:
            latest_annual = max(distinct_annual, key=_parse_version)
            latest_mask = pc.and_(
                annual_mask,
                pc.equal(source_versions, latest_annual),
            )
            latest_end = pc.max(
                pc.filter(table.column("date_end"), latest_mask)
            )
            # `or_kleene`, not `or_`: `pc.or_` propagates nulls,
            # so `or_(True, null)` is null and `filter` drops the
            # row. A non-annual row with a null `date_end` would
            # therefore be deleted here even though the first term
            # says to keep every non-annual row. The guard above
            # counts nulls among annual rows only, by design --
            # it defers to step (a)'s TypeError -- so this term
            # has to survive a null on its own.
            keep = pc.or_kleene(
                pc.not_equal(source_types, "annual"),
                pc.or_(
                    pc.equal(source_versions, latest_annual),
                    pc.greater(
                        table.column("date_end"), latest_end,
                    ),
                ),
            )
            n_annual_before = table.num_rows
            table = table.filter(keep)
            superseded = sorted(
                set(distinct_annual) - {latest_annual}
            )
            logger.info(
                "Annual %s supersedes %s through %s: "
                "dropped %d rows",
                latest_annual,
                superseded,
                latest_end.as_py(),
                n_annual_before - table.num_rows,
            )
            source_types = table.column("_source_type")
            source_versions = table.column("_source_version")

        # (a) Find annual coverage boundary
        annual_mask = pc.equal(source_types, "annual")
        annual_dates = pc.filter(
            table.column("date_end"), annual_mask,
        )
        if len(annual_dates) > 0:
            annual_cutoff = max(annual_dates.to_pylist())
            annual_ids = set(
                pc.filter(
                    table.column("id"), annual_mask,
                ).to_pylist()
            )
            logger.info(
                "Annual covers through %s (%d events)",
                annual_cutoff, len(annual_ids),
            )
            annual_cutoff_for_c = annual_cutoff

            # (b) Drop non-annual rows for events NOT in
            # annual within the annual coverage period
            ids_col = table.column("id")
            dates_col = table.column("date_end")
            is_annual = annual_mask
            in_annual_ids = pc.is_in(
                ids_col, pa.array(sorted(annual_ids)),
            )
            in_annual_period = pc.less_equal(
                dates_col, pa.scalar(annual_cutoff),
            )
            # `or_kleene` for the same reason as step (a0):
            # `in_annual_period` is null when `date_end` is null,
            # and plain `or_` would propagate that null through
            # both positive terms, so a row the first two terms
            # say to keep unconditionally would be dropped.
            # A non-annual row with a null `date_end` whose id is
            # in no annual release is still dropped, because its
            # position relative to the coverage boundary is
            # unknown; that residue is #603.
            keep = pc.or_kleene(
                is_annual,
                pc.or_kleene(
                    in_annual_ids,
                    pc.invert(in_annual_period),
                ),
            )
            table = table.filter(keep)

        # (c) An event goes, every row of it, when the newest .9 release
        # strictly newer than its latest version and covering that
        # version's start month no longer holds it; a kept event keeps
        # only its latest version, so the row the rule read is the row
        # the viewpoint emits (#870).
        annual_id_array = pc.drop_null(pc.filter(
            table.column("id"), pc.equal(table.column("_source_type"), "annual"),
        ).unique())
        _refuse_unreadable_names(table, annual_id_array, {
            "dot9": unreadable_dot9, "candidate": unreadable_candidates,
        })
        versions_found = _withdrawn_and_older_versions(
            table, before_annual, annual_id_array, annual_cutoff_for_c,
            dot9_month, candidate_month,
        )
        del before_annual
        n_withdrawn_by_newer_dot9 = (
            pc.sum(pc.cast(versions_found.withdrawn, pa.int64())).as_py() or 0
        )
        n_older_versions_dropped = (
            pc.sum(pc.cast(versions_found.older, pa.int64())).as_py() or 0
        )
        logger.info(
            "Dropped %d rows of withdrawn events and %d rows of older "
            "versions of kept events",
            n_withdrawn_by_newer_dot9, n_older_versions_dropped,
        )
        table = table.filter(pc.invert(
            pc.or_(versions_found.withdrawn, versions_found.older),
        )).drop_columns([_START_MONTH, _START_UNREADABLE])
        del versions_found

        n_stale = n_before - table.num_rows
        if n_stale > 0:
            logger.info(
                "Filtered %d stale rows (%d remain)",
                n_stale, table.num_rows,
            )
    else:
        logger.info(
            "Stale-version filtering disabled by config"
        )

    # Update count after optional stale filtering
    n_input = table.num_rows

    if n_read != n_input + n_stale:
        raise RuntimeError(
            f"Count conservation violation at stale filtering: "
            f"read ({n_read}) != "
            f"input ({n_input}) + stale ({n_stale})"
        )

    # Each row's own GAUL country and admin-1 unit, by its coordinates
    # (ADR-058). Attached before any per-event work, so every output row
    # carries the two columns, spread rows included.
    n_rows_without_unit: int | None = None
    if config.event_units_path is not None:
        table, n_rows_without_unit = attach_event_units(
            table, load_event_units(config.event_units_path),
        )
        logger.info(
            "Event units attached from %s (%d of %d rows without a unit)",
            config.event_units_path, n_rows_without_unit, table.num_rows,
        )

    # Look up strategies
    survivorship_fn = get_survivorship(config.survivorship_strategy)
    if config.filter_stale_versions and config.survivorship_strategy != "dot9_wins":
        # Step (c) has already chosen each event's version (#870), so the
        # strategy chooses only between rows step (c) leaves side by side;
        # say so rather than let a profile imply that its choice matters.
        logger.warning(
            "Survivorship strategy %r chooses almost nothing while stale "
            "filtering is on: step (c) keeps only each event's latest version "
            "(ADR-023, amendment of 2026-12-24). It still picks between rows "
            "left side by side: two rows of one release with the same start "
            "month, or annual rows of releases whose names cannot be ordered",
            config.survivorship_strategy,
        )
    distribution_fn = get_distribution(config.distribution_strategy)
    spatial_dist_fn = get_spatial_distribution(
        config.spatial_distribution_strategy,
    )

    # Pre-resolve source-distribution overrides
    source_dist_fns: dict[str, TemporalStrategy] | None = None
    if config.source_distribution_map is not None:
        source_dist_fns = {
            src: get_distribution(strat)
            for src, strat in config.source_distribution_map.items()
        }

    # Survivorship first, over the whole table: one row per event id. The
    # weights below are built from the winners that also pass the output
    # filters -- the rows the viewpoint emits (#863, #688). A strategy
    # returns one of its input dicts unchanged (see survivorship.py); only
    # its position is kept. Built from every row left after stale
    # filtering, they counted an event once per release carrying it, and a
    # row that loses survivorship -- which never reaches the output -- moved
    # where other events' deaths were spread.
    table = table.sort_by("id")
    col_names = table.column_names
    ids = table.column("id").to_pylist()
    winner_rows: list[int] = []
    winner_emitted: list[bool] = []
    i = 0
    while i < n_input:
        # Find end of current group (same event id)
        current_id = ids[i]
        j = i + 1
        while j < n_input and ids[j] == current_id:
            j += 1

        # Extract group as list of dicts (small: typically 1-5)
        group_dict = table.slice(i, j - i).to_pydict()
        group_events = [
            {col: group_dict[col][k] for col in col_names}
            for k in range(j - i)
        ]
        winner = survivorship_fn(group_events)
        position = next(
            (k for k, row in enumerate(group_events) if row is winner), None,
        )
        if position is None:
            err_msg = (
                f"Survivorship strategy {config.survivorship_strategy!r} "
                f"returned a row that is not one of event {current_id}'s "
                f"rows; the weights could not be built from the winners"
            )
            logger.error(err_msg)
            raise RuntimeError(err_msg)
        winner_rows.append(i + position)
        # Before spreading, the filters see what the output will: spreading
        # changes neither type_of_violence nor a well-located row's cell,
        # and only well-located rows feed the weights.
        winner_emitted.append(_passes_filters(winner, config))
        i = j
    winners = table.take(pa.array(winner_rows, type=pa.int64()))
    n_groups = winners.num_rows
    # Only `winners` is read from here on.
    del table, ids, winner_rows
    emitted_winners = winners.filter(pa.array(winner_emitted, type=pa.bool_()))
    del winner_emitted

    # Build spatial weight map (if distributing)
    weight_map = None
    if config.spatial_distribution_strategy != "passthrough":
        weight_map = build_spatial_weight_map(
            emitted_winners,
            config.gaul1_crosswalk_path,
            config.gaul0_crosswalk_path,
        )

    # Build the monthly activity indicator only if some temporal strategy
    # actually wants one. Scanning the table to build an indicator nothing
    # reads would be pure cost, and a strategy that silently got None
    # would fall back to uniform without saying so.
    temporal_strategies = {config.distribution_strategy}
    if config.source_distribution_map is not None:
        temporal_strategies |= set(config.source_distribution_map.values())
    temporal_weight_map = None
    if "activity_weighted" in temporal_strategies:
        temporal_weight_map = build_temporal_weight_map(emitted_winners)
    del emitted_winners

    # Prepare output columns (streaming accumulation)
    output_col_names = [
        c for c in col_names if c not in STRIPPED_FIELDS
    ]
    output_col_names.append("date_month")
    # The UCDP releases that contributed a row to the output, recorded as
    # rows are written. Not the releases that were read: survivorship and
    # the filters after it can discard every row of a release, and a
    # release that contributed no number must not be named as a source of
    # the numbers (#676).
    contributed: set[tuple[str, str]] = set()
    output_columns: dict[str, list] = {
        col: [] for col in output_col_names
    }

    n_summary = 0
    n_spatially_distributed = 0
    n_spatial_cells_created = 0
    n_excluded_where_prec = 0
    n_passthrough_where_prec = 0
    # The rows each output filter dropped and the sum of their ``best``
    # (#872). Counted per output row, like ``n_events_output``: an event
    # spread over three months that a filter drops counts three rows, and
    # its deaths once in all. A row failing two filters is counted under
    # the first in ``FILTER_REASONS``. ``n_filtered`` is their sum.
    filtered_rows: dict[str, int] = dict.fromkeys(FILTER_REASONS, 0)
    filtered_best: dict[str, float] = dict.fromkeys(FILTER_REASONS, 0.0)

    # ADR-053 Validation & Monitoring asks for these on every build: how
    # many events the temporal stage allocated, which cascade level
    # supplied each one's weights, and how many fell through to uniform.
    # The fallback count is the one worth watching -- activity weighting's
    # whole claim is that a conflict's own observed monthly pattern is a
    # better prior than a flat one, and an event that falls back got no
    # such pattern. If that share climbs, the claim is weakening on data
    # nobody re-examined.
    n_temporally_distributed = 0
    temporal_weight_key_counts: dict[str, int] = {}

    # Distribute each winner, in event-id order, converting a batch of
    # rows to dicts at a time rather than the whole table at once.
    for winner in chain.from_iterable(
        batch.to_pylist() for batch in winners.to_batches(max_chunksize=10_000)
    ):
        # Distribution: expand summary events
        # Use per-source override if configured, else default
        if source_dist_fns is not None:
            src_type = winner.get("_source_type", "")
            fn = source_dist_fns.get(src_type, distribution_fn)
        else:
            fn = distribution_fn
        distributed = fn(winner, temporal_weight_map)
        if len(distributed) > 1:
            n_summary += 1

        # Every row from one event carries the same temporal annotations,
        # so the first row answers for the event. ``activity_weighted``
        # sets ``_temporal_weight_key`` to the cascade level it used, and
        # leaves it absent when it fell back to ``uniform_span`` -- which
        # is why absence is bucketed explicitly rather than ignored.
        if distributed and distributed[0].get("_temporal_distributed"):
            n_temporally_distributed += 1
            bucket = (
                distributed[0].get("_temporal_weight_key")
                or "uniform_fallback"
            )
            temporal_weight_key_counts[bucket] = (
                temporal_weight_key_counts.get(bucket, 0) + 1
            )

        # Spatial distribution: expand imprecise events
        if weight_map is not None:
            spatially_expanded: list[dict] = []
            event_was_distributed = False
            for row in distributed:
                expanded = spatial_dist_fn(row, weight_map)
                if len(expanded) > 1:
                    event_was_distributed = True
                    n_spatial_cells_created += len(expanded)
                spatially_expanded.extend(expanded)
            if event_was_distributed:
                n_spatially_distributed += 1
            distributed = spatially_expanded

        # Count passthrough events (where_prec >= 4 but not distributed)
        for row in distributed:
            if (
                row.get("where_prec", 1) >= 4
                and not row.get("_spatial_distributed")
            ):
                n_passthrough_where_prec += 1

        # Filter + append to output columns
        for row in distributed:
            reason = _drop_reason(row, config)
            if reason is not None:
                filtered_rows[reason] += 1
                # A missing or NaN best counts as no deaths; the row still
                # counts as dropped. A NaN would make the whole sum NaN.
                best = row.get("best")
                if best is not None and not math.isnan(best):
                    filtered_best[reason] += best
                # Not the same as filtered_rows["exclude_where_prec"]: this
                # also counts rows an earlier filter dropped first.
                if _fails_exclude_where_prec(row, config):
                    n_excluded_where_prec += 1
                continue
            for col in output_col_names:
                output_columns[col].append(row.get(col))
            contributed.add((row["_source_type"], row["_source_version"]))

    n_filtered = sum(filtered_rows.values())
    # Spread rows carry fractional deaths, so a sum can read
    # 1706.9999999999998; six decimals keep the ledger and log readable.
    filtered_by_reason = {
        reason: {
            "rows": filtered_rows[reason],
            "best": round(filtered_best[reason], 6),
        }
        for reason in FILTER_REASONS
    }

    logger.info(
        "Processed %d groups: %d summary expanded, "
        "%d temporally distributed (weights: %s), "
        "%d spatially distributed (%d cells), "
        "%d passthrough where_prec, %d excluded where_prec, "
        "%d filtered, %d output rows",
        n_groups, n_summary,
        n_temporally_distributed,
        ", ".join(
            f"{k}={v}"
            for k, v in sorted(temporal_weight_key_counts.items())
        ) or "none",
        n_spatially_distributed, n_spatial_cells_created,
        n_passthrough_where_prec, n_excluded_where_prec,
        n_filtered, len(output_columns["date_month"]),
    )

    logger.info(
        "Output filters dropped %d rows by reason: %s",
        n_filtered,
        ", ".join(
            f"{reason} {counts['rows']} rows ({counts['best']} deaths)"
            for reason, counts in filtered_by_reason.items()
        ),
    )

    # Build output table from accumulated columns
    # The unit codes keep the type they were attached with; every other
    # column's type is inferred from its values, as before.
    pa_columns = {
        col: (
            pa.array(vals, type=pa.int32()) if col in UNIT_COLUMNS
            else pa.array(vals, from_pandas=True)
        )
        for col, vals in output_columns.items()
    }
    output_table = pa.table(pa_columns)

    # What shaped this output, carried inside the file (#676). The values
    # of the choices, not only the profile name: a name is registered in
    # code and means whatever that code says on the day (ADR-054 §2).
    # Every setting that changes which rows reach the output or what they
    # hold is declared, so two builds whose numbers differ cannot declare
    # the same thing. Profiles differ in exactly these fields.
    ucdp_versions: dict[str, list[str]] = {}
    for source_type, version in contributed:
        ucdp_versions.setdefault(source_type, []).append(version)
    output_table = with_declaration(output_table, {
        "profile": config.version,
        "survivorship_strategy": config.survivorship_strategy,
        "distribution_strategy": config.distribution_strategy,
        "source_distribution_map": config.source_distribution_map,
        "spatial_distribution_strategy": (
            config.spatial_distribution_strategy
        ),
        "filter_stale_versions": config.filter_stale_versions,
        "min_priogrid_gid": config.min_priogrid_gid,
        "max_type_of_violence": config.max_type_of_violence,
        "exclude_where_prec": list(config.exclude_where_prec),
        "seed": config.seed,
        "ucdp_versions": {
            source_type: _ordered_versions(versions)
            for source_type, versions in sorted(ucdp_versions.items())
        },
    })

    # Write output
    config.output_path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(output_table, config.output_path)

    output_digest = compute_file_digest(config.output_path)

    n_output = len(output_columns["date_month"])
    n_survivorship_discarded = n_input - n_groups

    # Record provenance
    append_ledger_entry(config.ledger_path, {
        "dataset": DATASET_ID,
        "version": config.version,
        "survivorship_strategy": config.survivorship_strategy,
        "distribution_strategy": config.distribution_strategy,
        "spatial_distribution_strategy": (
            config.spatial_distribution_strategy
        ),
        # None while every strategy is deterministic. Recorded regardless
        # so the reproducibility contract of ADR-014 Principle 3 is in the
        # ledger before the first stochastic strategy needs it.
        "seed": config.seed,
        "temporal_activity_pool_events": (
            temporal_weight_map.n_pool_events
            if temporal_weight_map is not None
            else None
        ),
        "filter_stale_versions": config.filter_stale_versions,
        "source_distribution_map": config.source_distribution_map,
        "n_events_read": n_read,
        "n_stale_filtered": n_stale,
        # The part of n_stale_filtered that step (c) removed: rows of
        # events a newer .9 release withdrew, and rows of kept events that
        # are not their latest version (#870).
        "n_withdrawn_by_newer_dot9": n_withdrawn_by_newer_dot9,
        "n_older_versions_dropped": n_older_versions_dropped,
        "n_events_input": n_input,
        "n_groups": n_groups,
        "n_survivorship_discarded": n_survivorship_discarded,
        "n_events_output": n_output,
        "n_summary_expanded": n_summary,
        "n_temporally_distributed": n_temporally_distributed,
        "temporal_weight_key_counts": temporal_weight_key_counts,
        "n_temporal_uniform_fallback": temporal_weight_key_counts.get(
            "uniform_fallback", 0,
        ),
        "n_spatially_distributed": n_spatially_distributed,
        "n_spatial_cells_created": n_spatial_cells_created,
        "n_excluded_where_prec": n_excluded_where_prec,
        "n_passthrough_where_prec": n_passthrough_where_prec,
        "n_filtered": n_filtered,
        # n_filtered by the filter that dropped each row, with deaths
        # (#872); see FILTER_REASONS for a row that fails two.
        "filtered_by_reason": filtered_by_reason,
        "event_units_digest": (
            compute_file_digest(config.event_units_path)
            if config.event_units_path is not None else None
        ),
        "n_input_rows_without_unit": n_rows_without_unit,
        "output_path": str(config.output_path),
        "output_digest": output_digest,
        "ledger_version": LEDGER_VERSION,
        "digest_algorithm": DIGEST_SCHEME,
    })

    logger.info(
        "Viewpoint %s built: %d → %d rows (digest: %s)",
        config.version, n_input, n_output, output_digest,
    )

    return ViewpointResult(
        output_path=config.output_path,
        n_events_input=n_input,
        n_events_output=n_output,
        n_summary_expanded=n_summary,
        n_spatially_distributed=n_spatially_distributed,
        n_filtered=n_filtered,
        output_digest=output_digest,
        version=config.version,
    )


# Auto-register
register_builder("ucdp_v1", build_ucdp_v1)
