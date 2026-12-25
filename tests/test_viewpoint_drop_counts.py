"""Every row the UCDP viewpoint's output filters drop is counted, by reason (#872).

The three output filters (``min_priogrid_gid``, ``max_type_of_violence``,
``exclude_where_prec``) run after survivorship and spreading, on output
rows. Before #872 the ledger kept one lump, ``n_filtered``. UCDP's .9
release 26.9.11 holds 36 events of ``type_of_violence`` 4 with 1,707
deaths, and every run dropped them without saying so.

Now every build writes ``filtered_by_reason`` to its ledger entry: for
each filter, the rows it dropped and the sum of their ``best``. The rows
are counted at the level of ``n_filtered`` and ``n_events_output``: one
per output row, so an event spread over three months counts three times.
A row that fails two filters is counted once, under the first one
checked, in the order of ``FILTER_REASONS``. Death sums are rounded to
six decimals, and a NaN ``best`` counts as no deaths. The filters still
drop the same rows; only the counting is new.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from conftest import make_ucdp_event, write_test_parquet

from datafactory_viewpoint.builders.ucdp_v1 import FILTER_REASONS, build_ucdp_v1
from datafactory_viewpoint.viewpoint_config import ViewpointConfig

#: A cell id every row has unless the test gives it another.
CELL = 100


def _store(tmp_path: Path) -> Path:
    """One store with a row for every way the filters can drop it."""
    events = [
        # Kept.
        make_ucdp_event(1, priogrid_gid=CELL, best=10),
        make_ucdp_event(9, priogrid_gid=CELL, best=10, where_prec=5),
        # Type 4: dropped by max_type_of_violence.
        make_ucdp_event(2, priogrid_gid=CELL, best=7, type_of_violence=4),
        make_ucdp_event(3, priogrid_gid=CELL, best=1700, type_of_violence=4),
        # Type 4 spread evenly over three months: three rows of 10/3
        # deaths, whose float sum with the other type 4 rows is
        # 1729.9999999999998 before rounding.
        make_ucdp_event(
            8, priogrid_gid=CELL, best=10, type_of_violence=4,
            date_start="2023-01-15", date_end="2023-03-20", date_prec=5,
        ),
        # Below min_priogrid_gid.
        make_ucdp_event(4, priogrid_gid=0, best=5),
        # where_prec 6: dropped by exclude_where_prec.
        make_ucdp_event(5, priogrid_gid=CELL, best=3, where_prec=6),
        # Fails min_priogrid_gid and max_type_of_violence: counted under
        # min_priogrid_gid, the first checked.
        make_ucdp_event(6, priogrid_gid=0, best=11, type_of_violence=4),
        # Fails max_type_of_violence and exclude_where_prec: counted under
        # max_type_of_violence, the first checked.
        make_ucdp_event(
            7, priogrid_gid=CELL, best=13, type_of_violence=4, where_prec=4,
        ),
    ]
    return write_test_parquet(tmp_path / "store.parquet", events)


def _build(
    tmp_path: Path, *, filters: bool = True, store: Path | None = None,
) -> tuple[list[tuple[int, float]], dict]:
    """Build; return the output's (id, best) rows and the ledger entry."""
    config = ViewpointConfig(
        consolidated_path=store if store is not None else _store(tmp_path),
        output_path=tmp_path / "vp" / "out.parquet",
        ledger_path=tmp_path / "prov" / "ledger.jsonl",
        spatial_distribution_strategy="passthrough",
        min_priogrid_gid=1 if filters else None,
        max_type_of_violence=3 if filters else None,
        exclude_where_prec=(4, 6) if filters else (),
    )
    build_ucdp_v1(config)
    out = pq.read_table(config.output_path).to_pydict()
    rows = sorted(zip(out["id"], out["best"], strict=True))
    entry = json.loads(config.ledger_path.read_text().strip().splitlines()[-1])
    return rows, entry


def test_the_ledger_counts_each_filters_rows_and_deaths(tmp_path: Path) -> None:
    _, entry = _build(tmp_path)

    assert entry["filtered_by_reason"] == {
        "min_priogrid_gid": {"rows": 2, "best": 5 + 11},
        # 7 + 1700 + 13 + 3 * (10 / 3), rounded to six decimals.
        "max_type_of_violence": {"rows": 1 + 1 + 3 + 1, "best": 1730.0},
        "exclude_where_prec": {"rows": 1, "best": 3},
    }


def test_the_filters_still_drop_the_same_rows(tmp_path: Path) -> None:
    """Counting changes nothing emitted: only events 1 and 9 reach the output."""
    rows, entry = _build(tmp_path)

    assert rows == [(1, 10), (9, 10)]
    assert entry["n_events_output"] == 2


def test_the_reasons_add_up_to_n_filtered(tmp_path: Path) -> None:
    _, entry = _build(tmp_path)

    by_reason = entry["filtered_by_reason"]
    assert sum(c["rows"] for c in by_reason.values()) == entry["n_filtered"] == 9


def test_a_row_failing_two_filters_counts_once_under_the_first_checked(
    tmp_path: Path,
) -> None:
    """Event 6 fails the cell id and the type; event 7 the type and where_prec.

    Each is counted once: under min_priogrid_gid and max_type_of_violence,
    the earlier of its two in ``FILTER_REASONS``.
    """
    assert FILTER_REASONS == (
        "min_priogrid_gid", "max_type_of_violence", "exclude_where_prec",
    )
    _, entry = _build(tmp_path)

    by_reason = entry["filtered_by_reason"]
    # Event 6's 11 deaths sit with the cell id, not with the type.
    assert by_reason["min_priogrid_gid"]["best"] == 5 + 11
    # Event 7's 13 deaths sit with the type, not with where_prec.
    assert by_reason["exclude_where_prec"]["best"] == 3


def test_existing_ledger_fields_keep_their_meaning(tmp_path: Path) -> None:
    """``n_excluded_where_prec`` still counts every dropped row with an
    excluded where_prec, whichever filter dropped it first: event 5, and
    event 7, which the type filter drops first. It may therefore exceed
    ``filtered_by_reason["exclude_where_prec"]["rows"]``.
    """
    _, entry = _build(tmp_path)

    assert entry["n_filtered"] == 9
    assert entry["n_excluded_where_prec"] == 2
    assert entry["ledger_version"] == 1


def test_a_build_without_filters_records_zero_for_every_reason(
    tmp_path: Path,
) -> None:
    rows, entry = _build(tmp_path, filters=False)

    assert entry["filtered_by_reason"] == {
        reason: {"rows": 0, "best": 0} for reason in FILTER_REASONS
    }
    assert entry["n_filtered"] == 0
    assert len(rows) == entry["n_events_output"] == 11


def test_one_log_line_names_every_reason(
    tmp_path: Path, caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO):
        _build(tmp_path)

    lines = [r.getMessage() for r in caplog.records if "by reason" in r.getMessage()]
    assert lines == [
        "Output filters dropped 9 rows by reason: "
        "min_priogrid_gid 2 rows (16.0 deaths), "
        "max_type_of_violence 6 rows (1730.0 deaths), "
        "exclude_where_prec 1 rows (3.0 deaths)",
    ]


def test_a_nan_best_counts_as_a_dropped_row_with_no_deaths(
    tmp_path: Path,
) -> None:
    """A NaN must not turn the death sum into NaN."""
    events = [
        make_ucdp_event(1, priogrid_gid=CELL),
        make_ucdp_event(2, priogrid_gid=CELL, type_of_violence=4),
        make_ucdp_event(3, priogrid_gid=CELL, type_of_violence=4),
    ]
    path = write_test_parquet(tmp_path / "store.parquet", events)
    table = pq.read_table(path)
    # Written as a float column, so the NaN stays a NaN, not a null.
    nan_best = pa.array([10.0, float("nan"), 5.0], type=pa.float64())
    table = table.set_column(
        table.column_names.index("best"), "best", nan_best,
    )
    pq.write_table(table, path)

    rows, entry = _build(tmp_path, store=path)

    assert entry["filtered_by_reason"]["max_type_of_violence"] == {
        "rows": 2, "best": 5.0,
    }
    assert rows == [(1, 10.0)]
