"""ACLED viewpoint v1 — daily events aggregated to monthly.

Reads the ACLED consolidated event store, assigns each daily event
to its calendar month (date_month), optionally filters by event type,
and writes a Parquet with one row per event.

No survivorship needed (single source type, no overlapping vintages).
No temporal distribution needed (daily events map 1:1 to months).

Implements ADR-014 (viewpoints as derived views).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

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
    attach_event_units,
    load_event_units,
)
from datafactory_viewpoint.viewpoint_result import ViewpointResult

logger = logging.getLogger(__name__)

DATASET_ID = "acled_viewpoint"

REQUIRED_CONSOLIDATED_FIELDS: set[str] = {
    "event_id_cnty",
    "event_date",
    "event_type",
    "latitude",
    "longitude",
    "fatalities",
}

PRODUCED_FIELDS: tuple[str, ...] = ("date_month",)

STRIPPED_FIELDS: set[str] = {
    "_source_type",
    "_source_version",
    "_ingested_at",
    "_harvest_digest",
    "_harvest_timestamp",
}


@dataclass(frozen=True)
class AcledViewpointConfig:
    """Configuration for building an ACLED viewpoint.

    Simpler than the UCDP ViewpointConfig — no survivorship or
    distribution strategies needed.
    """

    consolidated_path: Path

    output_path: Path = Path(
        "data/viewpoint/acled_v1.parquet"
    )
    ledger_path: Path = Path(
        "provenance/viewpoint/acled_v1_ledger.jsonl"
    )

    event_type_filter: tuple[str, ...] | None = None

    # The table of each coordinate's own GAUL country and admin-1 unit,
    # written by scripts/generate_event_units.py (ADR-058). When set,
    # every output row carries unit_gaul0_code and unit_gaul1_code.
    event_units_path: Path | None = None

    version: str = "acled_v1"

    def __post_init__(self) -> None:
        if not self.version:
            err_msg = "version must be non-empty"
            logger.error(err_msg)
            raise ValueError(err_msg)

    @classmethod
    def from_shortcuts(
        cls, *, consolidated_path: Path,
    ) -> AcledViewpointConfig:
        """Construct config from minimal shortcut arguments."""
        return cls(consolidated_path=consolidated_path)


def _assign_date_month(event_date: str) -> str:
    """Extract YYYY-MM from a daily event_date string."""
    return event_date[:7]


def _fetch_time_per_batch(table: pa.Table, store: Path) -> dict[str, str]:
    """The latest fetch of each harvested batch among ``table``'s rows.

    Keyed by the batch label consolidation records (``_source_version``,
    for example ``2020_2025``), each value an ISO-8601 instant in UTC.
    Compared as instants, not as text, so a change of offset notation
    cannot reorder them.

    Raises:
        ValueError: A batch has no fetch time, or one with no time zone.
            Neither can be declared honestly: a blank reads as "not
            fetched", and a time with no zone names no instant.
    """
    latest: dict[str, datetime] = {}
    for batch, fetched in zip(
        table.column("_source_version").to_pylist(),
        table.column("_harvest_timestamp").to_pylist(),
        strict=True,
    ):
        if not batch or fetched is None or fetched == "":
            err_msg = (
                f"A row in {store} has no batch label or no fetch time, so "
                f"when its data was fetched cannot be declared; re-run ACLED "
                f"consolidation"
            )
            logger.error(err_msg)
            raise ValueError(err_msg)
        instant = (
            fetched if isinstance(fetched, datetime)
            else datetime.fromisoformat(fetched)
        )
        if instant.tzinfo is None:
            err_msg = (
                f"Batch {batch!r} in {store} carries a fetch time with no "
                f"time zone ({fetched!r}), which names no instant; re-run "
                f"ACLED consolidation"
            )
            logger.error(err_msg)
            raise ValueError(err_msg)
        if batch not in latest or instant > latest[batch]:
            latest[batch] = instant
    return {
        batch: latest[batch].astimezone(UTC).isoformat()
        for batch in sorted(latest)
    }


def _newest_event_per_year(event_dates: list, store: Path) -> dict[str, str]:
    """The newest event date of each calendar year among ``event_dates``.

    Keyed by the year as text, each value an ISO date. This is how far
    ACLED's data reaches in each year the store holds, which is what
    assembly needs to say through which day ACLED is delivered (ADR-052,
    amendment of 2026-12-15, #825). ACLED delivers in weeks and never
    says a period is complete; the newest event date is the one thing a
    fetch shows about it.

    Per calendar year of the event, not per fetched batch: a batch label
    can cover several years, and after consolidation a batch's rows need
    not reach its last year.

    Raises:
        ValueError: A row's date cannot be read as a date. A year's newest
            date must never be guessed around a row that names no day.
    """
    newest: dict[int, date] = {}
    for raw in event_dates:
        try:
            day = date.fromisoformat(str(raw)[:10])
        except ValueError:
            err_msg = (
                f"A row in {store} has the event date {raw!r}, which is not "
                f"a date, so how far ACLED's data reaches cannot be "
                f"declared; check ACLED consolidation"
            )
            logger.error(err_msg)
            raise ValueError(err_msg) from None
        if day.year not in newest or day > newest[day.year]:
            newest[day.year] = day
    return {str(year): newest[year].isoformat() for year in sorted(newest)}


def build_acled_v1(
    config: AcledViewpointConfig,
) -> ViewpointResult:
    """Build ACLED viewpoint v1 from a consolidated event store.

    Returns:
        ViewpointResult with record counts and output digest.
    """
    if not config.consolidated_path.exists():
        err_msg = (
            f"Consolidated store not found: "
            f"{config.consolidated_path}"
        )
        logger.error(err_msg)
        raise FileNotFoundError(err_msg)

    schema = pq.read_schema(config.consolidated_path)
    missing = REQUIRED_CONSOLIDATED_FIELDS - set(schema.names)
    if missing:
        err_msg = (
            f"Consolidated store missing required fields: "
            f"{sorted(missing)}"
        )
        logger.error(err_msg)
        raise ValueError(err_msg)

    # A blank is never declared: a fetch time that is absent would reach
    # the published store as "not fetched", which is false (#676).
    if "_harvest_timestamp" not in schema.names:
        err_msg = (
            f"Consolidated store {config.consolidated_path} has no "
            f"_harvest_timestamp column, so when its data was fetched "
            f"cannot be declared; re-run ACLED consolidation"
        )
        logger.error(err_msg)
        raise ValueError(err_msg)

    skip_cols = STRIPPED_FIELDS - REQUIRED_CONSOLIDATED_FIELDS
    # The fetch time is read with the rows, so it can be taken over the
    # rows the build keeps, and dropped before the output is written.
    keep_cols = [
        c for c in schema.names
        if c not in skip_cols
        or c in ("_harvest_timestamp", "_source_version")
    ]
    table = pq.read_table(
        config.consolidated_path, columns=keep_cols,
    )
    n_input = table.num_rows
    if n_input == 0:
        err_msg = "Consolidated store is empty"
        logger.error(err_msg)
        raise ValueError(err_msg)

    logger.info(
        "Read ACLED consolidated store: %d events from %s",
        n_input,
        config.consolidated_path,
    )

    # How far ACLED's data reaches, taken over every event read and before
    # the event-type filter: it is a fact about the source, not about the
    # selection this profile makes (#825).
    newest_event_per_year = _newest_event_per_year(
        table.column("event_date").to_pylist(), config.consolidated_path,
    )

    # Each row's own GAUL country and admin-1 unit, by its coordinates
    # (ADR-058).
    n_rows_without_unit: int | None = None
    if config.event_units_path is not None:
        table, n_rows_without_unit = attach_event_units(
            table, load_event_units(config.event_units_path),
        )
        logger.info(
            "Event units attached from %s (%d of %d rows without a unit)",
            config.event_units_path, n_rows_without_unit, table.num_rows,
        )

    n_filtered = 0

    if config.event_type_filter is not None:
        filter_set = pa.array(config.event_type_filter)
        mask = pc.is_in(
            table.column("event_type"), filter_set
        )
        n_before = table.num_rows
        table = table.filter(mask)
        n_filtered = n_before - table.num_rows
        logger.info(
            "Event type filter: %d → %d events (%d filtered)",
            n_before,
            table.num_rows,
            n_filtered,
        )

    event_dates = table.column("event_date").to_pylist()
    date_months = [_assign_date_month(d) for d in event_dates]
    table = table.append_column(
        "date_month",
        pa.array(date_months, type=pa.string()),
    )

    n_output = table.num_rows

    if n_input != n_output + n_filtered:
        raise RuntimeError(
            f"Count conservation violation: "
            f"input ({n_input}) != "
            f"output ({n_output}) + filtered ({n_filtered})"
        )

    # When this data was fetched, carried inside the file (#676). ACLED
    # does not version its back catalogue, so there is no release to name.
    # It is harvested one batch of years at a time, and a past year, once
    # cached, is not fetched again: a single "fetched at" would be true of
    # the current batch only and false of every older one. So the fetch
    # time is declared per batch, over the rows kept, each value exact.
    if "_source_version" not in table.column_names:
        err_msg = (
            f"Consolidated store {config.consolidated_path} has no "
            f"_source_version column, so its rows cannot be attributed to a "
            f"fetch; re-run ACLED consolidation"
        )
        logger.error(err_msg)
        raise ValueError(err_msg)
    fetched_per_batch = _fetch_time_per_batch(table, config.consolidated_path)
    table = table.drop(["_harvest_timestamp", "_source_version"])
    table = with_declaration(table, {
        "profile": config.version,
        "event_type_filter": (
            sorted(config.event_type_filter)
            if config.event_type_filter is not None else None
        ),
        "acled_fetched_per_batch": fetched_per_batch,
        "acled_newest_event_per_year": newest_event_per_year,
    })

    config.output_path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, config.output_path)

    output_digest = compute_file_digest(config.output_path)

    append_ledger_entry(config.ledger_path, {
        "dataset": DATASET_ID,
        "version": config.version,
        "event_type_filter": config.event_type_filter,
        "n_events_input": n_input,
        "n_events_output": n_output,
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
        "ACLED viewpoint %s built: %d → %d rows (digest: %s)",
        config.version,
        n_input,
        n_output,
        output_digest,
    )

    return ViewpointResult(
        output_path=config.output_path,
        n_events_input=n_input,
        n_events_output=n_output,
        n_summary_expanded=0,
        n_spatially_distributed=0,
        n_filtered=n_filtered,
        output_digest=output_digest,
        version=config.version,
    )


register_builder("acled_v1", build_acled_v1)
