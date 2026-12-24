"""UCDP viewpoint v1 — production-parity materialized view.

Reads the consolidated event store, applies configurable
survivorship rules, temporal and spatial distribution, then
writes a single Parquet with one row per event-month-cell.

Processing order:
1. Stale-version filtering (configurable via filter_stale_versions)
2. Survivorship — one winner per event id (strategy via config).
   The temporal and spatial weights are built from the winners that
   pass the filters of step 5: one row per event, the row the
   viewpoint emits (#863, #688)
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
from itertools import chain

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

#: How many start months a .9 release covers. UCDP's .9 release
#: ``YY.9.MM`` holds the events that start in the 13 months ending in
#: month MM of 20YY: ``26.9.11`` starts November 2025 and ends November
#: 2026 (checked on UCDP's API for 26.9.1, 26.9.3, 26.9.10 and 26.9.11,
#: 2026-12-24; 92 of the 98 local releases from 18.9.1 to 26.9.2 begin
#: exactly there, the rest hold a few older stray events). Read from the
#: name, never from the dates in the file: 26.9.11 holds events ending
#: in December 2026, a month it does not cover (#870).
DOT9_WINDOW_MONTHS = 13

#: The largest share of the candidate rows it judges that the per-month
#: .9 rule may remove before the build refuses (#870). It judges a
#: candidate row whose start month a .9 release decides, from a candidate
#: release not newer than that .9 release, and whose event id is in no
#: annual release. Measured shares of such rows that the deciding .9
#: release does not hold: 7.8% on UCDP's releases of 2026-12-24 (1,406
#: of 18,034 rows in 26.0.1 to 26.0.10, decided by 26.9.11); 20% over all
#: local releases from 2018 to 26.9.2, and up to 29% for a single
#: deciding release after 2023. A .9 download that lost most of its
#: events, or event ids renumbered by UCDP, removes most rows; half is
#: above everything measured since 2022 and well below that.
MAX_WITHDRAWN_CANDIDATE_SHARE = 0.5


def _passes_filters(
    row: dict, config: ViewpointConfig,
) -> bool:
    """Check if an event row passes all configured filters."""
    if (
        config.min_priogrid_gid is not None
        and (row.get("priogrid_gid") or 0) < config.min_priogrid_gid
    ):
        return False
    if (
        config.max_type_of_violence is not None
        and (row.get("type_of_violence") or 0)
        > config.max_type_of_violence
    ):
        return False
    return not (
        config.exclude_where_prec
        and not row.get("_spatial_distributed")
        and row.get("where_prec") in config.exclude_where_prec
    )


def _ordered_versions(versions: list[str]) -> list[str]:
    """Versions in version order, then by their text.

    The text is the tie-break: two spellings that parse to the same
    version (``26.0.1``, ``26.0.01``) would otherwise keep whatever order
    they arrived in, which follows a set's iteration order and so can
    differ between two runs of the same build — and move the digest of a
    file that declares them.
    """
    return sorted(versions, key=lambda v: (_parse_version(v), v))


def _release_month(version: str, kind_digit: int) -> int | None:
    """The month a ``YY.<kind_digit>.MM`` release completes, or None.

    Counted as ``year * 12 + month - 1``, the same count as
    :func:`_start_months`. Candidate releases are ``YY.0.MM`` and .9
    releases ``YY.9.MM``; the version is read with ``_parse_version``,
    as everywhere else in the viewpoint.
    """
    if not all(p.isdigit() for p in version.split(".")):
        return None
    parts = _parse_version(version)
    if len(parts) != 3 or parts[1] != kind_digit or not 1 <= parts[2] <= 12:
        return None
    return (2000 + parts[0]) * 12 + parts[2] - 1


def _start_months(date_start: pa.ChunkedArray) -> pa.ChunkedArray:
    """Each row's start month as ``year * 12 + month - 1``; null stays null."""
    text = pc.cast(date_start, pa.string())
    year = pc.cast(pc.utf8_slice_codeunits(text, 0, 4), pa.int64())
    month = pc.cast(pc.utf8_slice_codeunits(text, 5, 7), pa.int64())
    return pc.add(pc.multiply(year, 12), pc.subtract(month, 1))


def _keep_what_the_covering_dot9_holds(table: pa.Table) -> pa.Table:
    """For each start month, the newest .9 release covering it decides (#870).

    A .9 release ``YY.9.MM`` covers the ``DOT9_WINDOW_MONTHS`` start
    months ending in month MM of 20YY. Within a month it decides:

    - a .9 row survives only if it comes from that release;
    - a candidate row survives if its event id is in that release, if
      its candidate release is newer than that release (which cannot
      have withdrawn what was published after it), or if its id is in an
      annual release (the annual release wins its own period, steps a0
      and b);
    - every other candidate row is an event UCDP withdrew or re-issued
      under a new id, and is dropped.

    A row whose start month no .9 release covers, or with no start date,
    is not touched. Coverage comes from the release name and the start
    date only: an event that starts before a window and ends inside it is
    not covered by that window.

    Raises:
        ValueError: A .9 name does not give a window (not ``YY.9.MM``),
            two .9 names give the same window, a candidate row in a
            decided month has a name that is not ``YY.0.MM``, or the rule
            would remove more than ``MAX_WITHDRAWN_CANDIDATE_SHARE`` of
            the candidate rows it judges.
    """
    types = table.column("_source_type")
    versions = table.column("_source_version")
    is_dot9 = pc.equal(types, "dot9")
    dot9_names = sorted(pc.filter(versions, is_dot9).unique().to_pylist())
    if not dot9_names:
        return table

    release: dict[str, int] = {}
    for name in dot9_names:
        month = _release_month(name, 9)
        if month is None:
            raise ValueError(
                f"UCDP .9 release {name!r} is not named YY.9.MM, so the "
                f"window of start months it covers cannot be read (#870). "
                f"Check docs/sources/ucdp.md (Delivery facts) and whether "
                f"UCDP changed its naming."
            )
        release[name] = month
    by_month: dict[int, list[str]] = {}
    for name, month in release.items():
        by_month.setdefault(month, []).append(name)
    same_window = sorted(n for ns in by_month.values() if len(ns) > 1 for n in ns)
    if same_window:
        raise ValueError(
            f"UCDP .9 releases {same_window} name the same month, so which "
            f"one decides its window cannot be told (#870)."
        )

    # Oldest first, so a newer release overwrites the months it shares.
    decider: dict[int, str] = {}
    for name in sorted(release, key=release.__getitem__):
        end = release[name]
        for month in range(end - DOT9_WINDOW_MONTHS + 1, end + 1):
            decider[month] = name
    months = sorted(decider)
    row_decider = pc.take(
        pa.array([decider[m] for m in months], pa.string()),
        pc.index_in(
            _start_months(table.column("date_start")),
            value_set=pa.array(months, pa.int64()),
        ),
    )
    covered = pc.is_valid(row_decider)

    # .9 rows: only the deciding release's rows survive in a covered month.
    keep_dot9 = pc.or_kleene(
        pc.invert(covered), pc.equal(versions, row_decider),
    )

    # Candidate rows in a covered month.
    is_candidate = pc.equal(types, "candidate")
    judged_mask = pc.and_(is_candidate, covered)
    candidate_names = pc.filter(versions, judged_mask).unique().to_pylist()
    candidate_release = {n: _release_month(n, 0) for n in candidate_names}
    unreadable = sorted(n for n, m in candidate_release.items() if m is None)
    if unreadable:
        raise ValueError(
            f"UCDP candidate releases {unreadable} are not named YY.0.MM, so "
            f"whether they are newer than the .9 release deciding their "
            f"months cannot be told (#870)."
        )
    names = sorted(candidate_release)
    row_candidate_month = pc.take(
        pa.array([candidate_release[n] for n in names], pa.int64()),
        pc.index_in(versions, value_set=pa.array(names, pa.string())),
    )
    deciders = sorted(release)
    row_decider_month = pc.take(
        pa.array([release[n] for n in deciders], pa.int64()),
        pc.index_in(row_decider, value_set=pa.array(deciders, pa.string())),
    )
    newer = pc.fill_null(
        pc.greater(row_candidate_month, row_decider_month), False,
    )
    ids = table.column("id")
    annual_ids = pc.filter(ids, pc.equal(types, "annual")).unique()
    in_annual = pc.is_in(ids, value_set=annual_ids)
    in_decider = pa.repeat(pa.scalar(False), table.num_rows)
    for name in sorted(set(pc.filter(row_decider, judged_mask).to_pylist())):
        release_ids = pc.filter(
            ids, pc.and_(is_dot9, pc.equal(versions, name)),
        ).unique()
        in_decider = pc.or_(
            in_decider,
            pc.and_(
                pc.fill_null(pc.equal(row_decider, name), False),
                pc.is_in(ids, value_set=release_ids),
            ),
        )
    judged = pc.and_(
        judged_mask, pc.invert(pc.or_(newer, in_annual)),
    )
    withdrawn = pc.and_(judged, pc.invert(in_decider))

    n_judged = pc.sum(pc.cast(judged, pa.int64())).as_py() or 0
    n_withdrawn = pc.sum(pc.cast(withdrawn, pa.int64())).as_py() or 0
    n_withdrawn_events = len(pc.filter(ids, withdrawn).unique())
    if n_judged and n_withdrawn > MAX_WITHDRAWN_CANDIDATE_SHARE * n_judged:
        err_msg = (
            f"The .9 rule would remove {n_withdrawn} of the {n_judged} "
            f"candidate rows it judges ({n_withdrawn / n_judged:.0%}), above "
            f"the bound of {MAX_WITHDRAWN_CANDIDATE_SHARE:.0%} (#870). A .9 "
            f"download that lost events, or event ids renumbered by UCDP, "
            f"would look like this. Check the .9 releases deciding these "
            f"months (newest: {max(release, key=release.__getitem__)}) "
            f"before building."
        )
        logger.error(err_msg)
        raise ValueError(err_msg)

    keep = pc.and_(
        pc.or_(pc.invert(is_dot9), keep_dot9),
        pc.invert(withdrawn),
    )
    n_before = table.num_rows
    table = table.filter(keep)
    logger.info(
        "The newest .9 release covering each start month decides it "
        "(%d .9 releases, newest %s): removed %d candidate rows (%d events) "
        "of the %d judged, and %d .9 rows of a release that does not "
        "decide their month",
        len(release),
        max(release, key=release.__getitem__),
        n_withdrawn,
        n_withdrawn_events,
        n_judged,
        n_before - table.num_rows - n_withdrawn,
    )
    return table


def build_ucdp_v1(
    config: ViewpointConfig,
) -> ViewpointResult:
    """Build UCDP viewpoint v1 from a consolidated event store.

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
        #      appear in the annual
        #   c) Letting the newest .9 release that covers a start
        #      month decide it: older .9 rows and candidate rows it
        #      does not hold are dropped (#870)
        source_types = table.column("_source_type")
        source_versions = table.column("_source_version")
        n_before = table.num_rows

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
        unorderable = sorted(
            v
            for v in distinct_annual
            if not all(p.isdigit() for p in v.split("."))
        )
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

        # (c) For each start month, the newest .9 release covering it
        # decides: older .9 rows and withdrawn candidate rows go (#870).
        table = _keep_what_the_covering_dot9_holds(table)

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
    n_filtered = 0
    n_spatially_distributed = 0
    n_spatial_cells_created = 0
    n_excluded_where_prec = 0
    n_passthrough_where_prec = 0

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
            if not _passes_filters(row, config):
                n_filtered += 1
                if (
                    config.exclude_where_prec
                    and not row.get("_spatial_distributed")
                    and row.get("where_prec")
                    in config.exclude_where_prec
                ):
                    n_excluded_where_prec += 1
                continue
            for col in output_col_names:
                output_columns[col].append(row.get(col))
            contributed.add((row["_source_type"], row["_source_version"]))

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
