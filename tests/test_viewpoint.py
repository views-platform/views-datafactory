"""Tests for datafactory_viewpoint — survivorship, distribution, builder.

Uses synthetic consolidated events with metadata columns.
No network access needed.
"""

from __future__ import annotations

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from datafactory_viewpoint.builders.ucdp_v1 import build_ucdp_v1
from datafactory_viewpoint.survivorship import (
    _parse_version,
    annual_wins,
    dot9_wins,
    get_survivorship,
)
from datafactory_viewpoint.temporal_distribution import (
    _validate_date_str,
    ceil_split,
    date_end_only,
    even_split,
    floor_split,
    get_distribution,
    source_aware,
)
from datafactory_viewpoint.viewpoint_config import ViewpointConfig

# ---- Helpers ----


def _make_consolidated_event(
    event_id: int = 1,
    *,
    source_type: str = "annual",
    source_version: str = "25.1",
    date_start: str = "2023-06-15",
    date_end: str | None = None,
    date_prec: int = 1,
    best: int = 10,
    low: int = 5,
    high: int = 15,
    latitude: float = 4.0,
    longitude: float = 31.5,
    priogrid_gid: int | None = None,
) -> dict:
    """Create a single consolidated event dict with metadata."""
    ev: dict = {
        "id": event_id,
        "country_id": 200,
        "country": "Sudan",
        "latitude": latitude,
        "longitude": longitude,
        "date_start": date_start,
        "date_end": date_end or date_start,
        "date_prec": date_prec,
        "best": best,
        "low": low,
        "high": high,
        "type_of_violence": 1,
        "where_prec": 1,
        "_source_type": source_type,
        "_source_version": source_version,
        "_ingested_at": "2026-03-21T10:00:00Z",
    }
    if priogrid_gid is not None:
        ev["priogrid_gid"] = priogrid_gid
    return ev


def _write_consolidated(path: Path, events: list[dict]) -> Path:
    """Write a consolidated store Parquet from event dicts."""
    all_fields = sorted({k for ev in events for k in ev})
    columns = {f: [ev.get(f) for ev in events] for f in all_fields}
    pa_columns = {
        n: pa.array(v, from_pandas=True) for n, v in columns.items()
    }
    table = pa.table(pa_columns)
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, path)
    return path


def _config(
    tmp_path: Path, consolidated_path: Path
) -> ViewpointConfig:
    """Build a test config.

    Defaults to spatial_distribution_strategy="passthrough" because
    these tests don't provide GAUL crosswalk data. Spatial
    distribution is tested in test_spatial_distribution.py.
    """
    return ViewpointConfig(
        consolidated_path=consolidated_path,
        output_path=tmp_path / "viewpoint" / "output.parquet",
        ledger_path=tmp_path / "provenance" / "ledger.jsonl",
        spatial_distribution_strategy="passthrough",
    )


# ---- Survivorship: Green ----


class TestSurvivorshipGreen:

    def test_annual_wins_picks_annual(self) -> None:
        versions = [
            _make_consolidated_event(
                source_type="candidate", source_version="25.0.3"
            ),
            _make_consolidated_event(
                source_type="annual", source_version="25.1"
            ),
        ]
        winner = annual_wins(versions)
        assert winner["_source_type"] == "annual"

    def test_annual_wins_picks_latest_candidate(self) -> None:
        versions = [
            _make_consolidated_event(
                source_type="candidate", source_version="25.0.1"
            ),
            _make_consolidated_event(
                source_type="candidate", source_version="25.0.12"
            ),
            _make_consolidated_event(
                source_type="candidate", source_version="25.0.3"
            ),
        ]
        winner = annual_wins(versions)
        assert winner["_source_version"] == "25.0.12"

    def test_single_version_returns_it(self) -> None:
        versions = [
            _make_consolidated_event(
                source_type="annual", source_version="25.1"
            ),
        ]
        winner = annual_wins(versions)
        assert winner["_source_type"] == "annual"

    def test_get_survivorship_valid(self) -> None:
        fn = get_survivorship("annual_wins")
        assert fn is annual_wins

    def test_get_survivorship_invalid(self) -> None:
        with pytest.raises(KeyError, match="Unknown"):
            get_survivorship("nonexistent")

    def test_dot9_wins_picks_annual_over_dot9(self) -> None:
        versions = [
            _make_consolidated_event(
                source_type="dot9", source_version="25.9.11"
            ),
            _make_consolidated_event(
                source_type="annual", source_version="25.1"
            ),
        ]
        winner = dot9_wins(versions)
        assert winner["_source_type"] == "annual"

    def test_dot9_wins_picks_dot9_over_candidate(self) -> None:
        versions = [
            _make_consolidated_event(
                source_type="candidate", source_version="25.0.6"
            ),
            _make_consolidated_event(
                source_type="dot9", source_version="25.9.6"
            ),
        ]
        winner = dot9_wins(versions)
        assert winner["_source_type"] == "dot9"

    def test_dot9_wins_picks_latest_dot9(self) -> None:
        versions = [
            _make_consolidated_event(
                source_type="dot9", source_version="25.9.1"
            ),
            _make_consolidated_event(
                source_type="dot9", source_version="25.9.11"
            ),
        ]
        winner = dot9_wins(versions)
        assert winner["_source_version"] == "25.9.11"

    def test_dot9_wins_falls_back_to_candidate(self) -> None:
        versions = [
            _make_consolidated_event(
                source_type="candidate",
                source_version="25.0.3",
            ),
            _make_consolidated_event(
                source_type="candidate",
                source_version="25.0.11",
            ),
        ]
        winner = dot9_wins(versions)
        assert winner["_source_version"] == "25.0.11"

    def test_get_dot9_wins_by_name(self) -> None:
        fn = get_survivorship("dot9_wins")
        assert fn is dot9_wins


# ---- Version Parsing: C-106 ----


class TestParseVersionGreen:

    def test_dotted_integers(self) -> None:
        assert _parse_version("25.1") == (25, 1)

    def test_three_part(self) -> None:
        assert _parse_version("25.0.12") == (25, 0, 12)

    def test_single_integer(self) -> None:
        assert _parse_version("25") == (25,)


class TestParseVersionRed:

    def test_non_numeric_returns_zero(self) -> None:
        assert _parse_version("25.1-beta") == (0,)

    def test_empty_string_returns_zero(self) -> None:
        assert _parse_version("") == (0,)

    def test_non_numeric_sorts_below_numeric(self) -> None:
        """Non-numeric versions are never preferred."""
        assert _parse_version("beta") < _parse_version("1.0")

    def test_survivorship_with_non_numeric(self) -> None:
        """annual_wins handles non-numeric version gracefully."""
        versions = [
            _make_consolidated_event(
                source_type="candidate",
                source_version="25.1-beta",
            ),
            _make_consolidated_event(
                source_type="candidate",
                source_version="25.0.3",
            ),
        ]
        winner = annual_wins(versions)
        assert winner["_source_version"] == "25.0.3"


# ---- Temporal Distribution: Green ----


class TestTemporalDistributionGreen:

    def test_date_end_only_single_month(self) -> None:
        event = _make_consolidated_event(
            date_prec=1,
            date_start="2023-06-15",
            date_end="2023-06-15",
        )
        rows = date_end_only(event)
        assert len(rows) == 1
        assert rows[0]["date_month"] == "2023-06-01"
        assert rows[0]["best"] == 10

    def test_date_end_only_summary_not_spread(self) -> None:
        """Summary events are NOT spread — all assigned to date_end."""
        event = _make_consolidated_event(
            date_prec=5,
            date_start="1992-07-01",
            date_end="1992-12-31",
            best=6,
        )
        rows = date_end_only(event)
        assert len(rows) == 1
        assert rows[0]["date_month"] == "1992-12-01"
        assert rows[0]["best"] == 6  # unchanged

    def test_date_end_only_multimonth_not_spread(self) -> None:
        """Multi-month span with date_prec!=5 still one row."""
        event = _make_consolidated_event(
            date_prec=2,
            date_start="2023-01-29",
            date_end="2023-02-02",
            best=299,
        )
        rows = date_end_only(event)
        assert len(rows) == 1
        assert rows[0]["date_month"] == "2023-02-01"
        assert rows[0]["best"] == 299

    def test_even_split_non_summary(self) -> None:
        event = _make_consolidated_event(
            date_prec=1,
            date_start="2023-06-15",
            date_end="2023-06-15",
        )
        rows = even_split(event)
        assert len(rows) == 1
        assert rows[0]["date_month"] == "2023-06-01"
        assert rows[0]["best"] == 10  # unchanged

    def test_even_split_summary_3_months(self) -> None:
        event = _make_consolidated_event(
            date_prec=5,
            date_start="2023-01-15",
            date_end="2023-03-31",
            best=300,
            low=150,
            high=450,
        )
        rows = even_split(event)
        assert len(rows) == 3
        assert rows[0]["date_month"] == "2023-01-01"
        assert rows[1]["date_month"] == "2023-02-01"
        assert rows[2]["date_month"] == "2023-03-01"
        assert rows[0]["best"] == 100.0
        assert rows[1]["low"] == 50.0
        assert rows[2]["high"] == 150.0

    def test_even_split_preserves_fields(self) -> None:
        event = _make_consolidated_event(
            date_prec=5,
            date_start="2023-01-01",
            date_end="2023-02-28",
            best=100,
        )
        rows = even_split(event)
        for row in rows:
            assert row["id"] == 1
            assert row["country"] == "Sudan"
            assert row["type_of_violence"] == 1

    def test_even_split_uses_date_end_for_non_summary(self) -> None:
        """Non-summary events get date_month from date_end."""
        event = _make_consolidated_event(
            date_prec=2,
            date_start="2023-06-01",
            date_end="2023-07-15",
        )
        rows = even_split(event)
        assert len(rows) == 1
        assert rows[0]["date_month"] == "2023-07-01"

    def test_get_distribution_valid(self) -> None:
        fn = get_distribution("even_split")
        assert fn is even_split

    def test_get_distribution_invalid(self) -> None:
        with pytest.raises(KeyError, match="Unknown"):
            get_distribution("nonexistent")


class TestTemporalDistributionRed:

    def test_summary_missing_date_end_raises(self) -> None:
        event = _make_consolidated_event(
            date_prec=5,
            date_start="2023-01-01",
        )
        event["date_end"] = None
        event["date_start"] = None
        with pytest.raises(ValueError, match="missing date_start"):
            even_split(event)

    def test_summary_zero_months_raises(self) -> None:
        event = _make_consolidated_event(
            date_prec=5,
            date_start="2023-03-15",
            date_end="2023-02-01",
        )
        with pytest.raises(ValueError, match="zero months"):
            even_split(event)


# ---- Date Validation: C-104 ----


class TestDateValidation:

    def test_valid_date_passes(self) -> None:
        assert _validate_date_str("2023-03-15") == "2023-03-15"

    def test_iso_datetime_rejected(self) -> None:
        with pytest.raises(ValueError, match="YYYY-MM-DD"):
            _validate_date_str("2023-03-15T00:00:00")

    def test_slash_format_rejected(self) -> None:
        with pytest.raises(ValueError, match="YYYY-MM-DD"):
            _validate_date_str("2023/03/15")

    def test_missing_leading_zero_rejected(self) -> None:
        with pytest.raises(ValueError, match="YYYY-MM-DD"):
            _validate_date_str("2023-3-15")

    def test_month_first_day_rejects_bad_format(self) -> None:
        from datafactory_viewpoint.temporal_distribution import (
            _month_first_day,
        )

        with pytest.raises(ValueError, match="YYYY-MM-DD"):
            _month_first_day("2023-03-15T12:00:00")

    def test_months_between_rejects_bad_format(self) -> None:
        from datafactory_viewpoint.temporal_distribution import (
            _months_between,
        )

        with pytest.raises(ValueError, match="YYYY-MM-DD"):
            _months_between("2023/01/15", "2023-03-31")


# ---- Ceil Split (Production Parity): Green ----


class TestCeilSplitGreen:

    def test_non_summary_single_row(self) -> None:
        """best=0 → not summary, single row returned."""
        event = _make_consolidated_event(
            date_prec=1,
            date_start="2023-06-15",
            date_end="2023-06-15",
            best=0,
        )
        rows = ceil_split(event)
        assert len(rows) == 1
        assert rows[0]["date_month"] == "2023-06-01"

    def test_best_zero_multi_month_not_summary(
        self,
    ) -> None:
        """best=0, span=3 → NOT detected as summary (best < span).
        Returns single row from date_end (C-59).
        """
        event = _make_consolidated_event(
            date_prec=1,
            date_start="2023-01-15",
            date_end="2023-03-31",
            best=0,
            low=0,
            high=0,
        )
        rows = ceil_split(event)
        # best=0 < span=3 → not summary → single row
        assert len(rows) == 1
        assert rows[0]["best"] == 0

    def test_summary_3_months_ceil(self) -> None:
        """best=7, span=3 → 3 rows with ceil(7/3)=3 each."""
        event = _make_consolidated_event(
            date_prec=1,  # NOT date_prec=5 — production ignores it
            date_start="2023-01-15",
            date_end="2023-03-31",
            best=7,
            low=4,
            high=10,
        )
        rows = ceil_split(event)
        assert len(rows) == 3
        assert rows[0]["best"] == 3  # ceil(7/3) = 3
        assert rows[0]["low"] == 2   # ceil(4/3) = 2
        assert rows[0]["high"] == 4  # ceil(10/3) = 4

    def test_exact_divisible(self) -> None:
        """best=300, span=3 → 100 each (ceil agrees with exact)."""
        event = _make_consolidated_event(
            date_start="2023-01-01",
            date_end="2023-03-31",
            best=300,
            low=150,
            high=450,
        )
        rows = ceil_split(event)
        assert len(rows) == 3
        assert rows[0]["best"] == 100
        assert rows[1]["low"] == 50
        assert rows[2]["high"] == 150

    def test_date_prec5_but_zero_best_not_summary(self) -> None:
        """Production detection: date_prec=5 but best=0 → NOT summary."""
        event = _make_consolidated_event(
            date_prec=5,
            date_start="2023-01-01",
            date_end="2023-03-31",
            best=0,
        )
        rows = ceil_split(event)
        assert len(rows) == 1  # NOT expanded — best=0 fails detection

    def test_non_prec5_multi_month_is_summary(self) -> None:
        """date_prec=1 but span>1 and best>=span → IS summary."""
        event = _make_consolidated_event(
            date_prec=1,
            date_start="2023-01-01",
            date_end="2023-03-31",
            best=10,
        )
        rows = ceil_split(event)
        assert len(rows) == 3  # IS expanded — meets production criteria

    def test_best_less_than_span_not_summary(self) -> None:
        """best=2, span=3 → not summary (best < span)."""
        event = _make_consolidated_event(
            date_start="2023-01-01",
            date_end="2023-03-31",
            best=2,
        )
        rows = ceil_split(event)
        assert len(rows) == 1  # NOT expanded — best < span

    def test_get_ceil_split_by_name(self) -> None:
        fn = get_distribution("ceil_split")
        assert fn is ceil_split


# ---- Floor Split: Green ----


class TestFloorSplitGreen:

    def test_non_summary_single_row(self) -> None:
        event = _make_consolidated_event(
            date_start="2023-06-15",
            date_end="2023-06-15",
            best=5,
        )
        rows = floor_split(event)
        assert len(rows) == 1
        assert rows[0]["best"] == 5

    def test_summary_3_months_floor(self) -> None:
        """best=7, span=3 → 3 rows with floor(7/3)=2 each."""
        event = _make_consolidated_event(
            date_start="2023-01-15",
            date_end="2023-03-31",
            best=7,
            low=4,
            high=10,
        )
        rows = floor_split(event)
        assert len(rows) == 3
        assert rows[0]["best"] == 2  # floor(7/3) = 2
        assert rows[0]["low"] == 1   # floor(4/3) = 1
        assert rows[0]["high"] == 3  # floor(10/3) = 3

    def test_exact_divisible_matches_ceil(self) -> None:
        """best=300, span=3 → 100 each (floor == ceil)."""
        event = _make_consolidated_event(
            date_start="2023-01-01",
            date_end="2023-03-31",
            best=300,
        )
        rows = floor_split(event)
        assert len(rows) == 3
        assert rows[0]["best"] == 100

    def test_get_floor_split_by_name(self) -> None:
        fn = get_distribution("floor_split")
        assert fn is floor_split


# ---- Source-Aware Distribution: Green ----


class TestSourceAwareGreen:

    def test_annual_event_not_distributed(self) -> None:
        """Annual source → date_end_only (no spreading)."""
        event = _make_consolidated_event(
            source_type="annual",
            date_start="2023-01-15",
            date_end="2023-03-31",
            best=300,
        )
        rows = source_aware(event)
        assert len(rows) == 1
        assert rows[0]["date_month"] == "2023-03-01"
        assert rows[0]["best"] == 300  # unchanged

    def test_dot9_summary_gets_ceil_split(self) -> None:
        """.9 source → ceil_split distribution."""
        event = _make_consolidated_event(
            source_type="dot9",
            source_version="25.9.11",
            date_start="2023-01-15",
            date_end="2023-03-31",
            best=7,
            low=4,
            high=10,
        )
        rows = source_aware(event)
        assert len(rows) == 3
        assert rows[0]["best"] == 3  # ceil(7/3)

    def test_candidate_summary_gets_ceil_split(self) -> None:
        """Candidate source → ceil_split distribution."""
        event = _make_consolidated_event(
            source_type="candidate",
            source_version="25.0.6",
            date_start="2023-01-15",
            date_end="2023-03-31",
            best=7,
        )
        rows = source_aware(event)
        assert len(rows) == 3
        assert rows[0]["best"] == 3

    def test_annual_summary_prec5_still_not_distributed(self) -> None:
        """Even date_prec=5 annual events stay on date_end."""
        event = _make_consolidated_event(
            source_type="annual",
            date_prec=5,
            date_start="1992-07-01",
            date_end="1992-12-31",
            best=6,
        )
        rows = source_aware(event)
        assert len(rows) == 1
        assert rows[0]["best"] == 6

    def test_dot9_non_summary_single_row(self) -> None:
        """.9 non-summary event → single row from date_end."""
        event = _make_consolidated_event(
            source_type="dot9",
            date_start="2023-06-15",
            date_end="2023-06-15",
            best=5,
        )
        rows = source_aware(event)
        assert len(rows) == 1
        assert rows[0]["best"] == 5

    def test_get_source_aware_by_name(self) -> None:
        fn = get_distribution("source_aware")
        assert fn is source_aware


# ---- ViewpointConfig: Green ----


class TestViewpointConfigGreen:

    def test_defaults(self, tmp_path: Path) -> None:
        cfg = ViewpointConfig(
            consolidated_path=tmp_path / "store.parquet"
        )
        assert cfg.survivorship_strategy == "annual_wins"
        assert cfg.distribution_strategy == "even_split"
        assert cfg.filter_stale_versions is True
        assert cfg.source_distribution_map is None
        assert cfg.version == "custom"

    def test_frozen(self, tmp_path: Path) -> None:
        cfg = ViewpointConfig(
            consolidated_path=tmp_path / "store.parquet"
        )
        with pytest.raises(AttributeError):
            cfg.version = "v2"  # type: ignore[misc]

    def test_source_distribution_map_valid(
        self, tmp_path: Path,
    ) -> None:
        cfg = ViewpointConfig(
            consolidated_path=tmp_path / "store.parquet",
            source_distribution_map={
                "annual": "date_end_only",
            },
        )
        assert cfg.source_distribution_map == {
            "annual": "date_end_only",
        }


# ---- ViewpointConfig: Beige ----


class TestViewpointConfigBeige:

    def test_invalid_survivorship_strategy(
        self, tmp_path: Path
    ) -> None:
        with pytest.raises(ValueError, match="survivorship"):
            ViewpointConfig(
                consolidated_path=tmp_path / "store.parquet",
                survivorship_strategy="nonexistent",
            )

    def test_invalid_distribution_strategy(
        self, tmp_path: Path
    ) -> None:
        with pytest.raises(ValueError, match="distribution"):
            ViewpointConfig(
                consolidated_path=tmp_path / "store.parquet",
                distribution_strategy="nonexistent",
            )

    def test_source_distribution_map_invalid_strategy(
        self, tmp_path: Path,
    ) -> None:
        with pytest.raises(
            ValueError, match="source_distribution_map",
        ):
            ViewpointConfig(
                consolidated_path=tmp_path / "store.parquet",
                source_distribution_map={
                    "annual": "nonexistent",
                },
            )

    def test_empty_version(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="version"):
            ViewpointConfig(
                consolidated_path=tmp_path / "store.parquet",
                version="",
            )


# ---- Build UCDP v1: Green ----


class TestBuildUcdpV1Green:

    def test_produces_output_parquet(self, tmp_path: Path) -> None:
        events = [_make_consolidated_event(event_id=i) for i in range(5)]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        result = build_ucdp_v1(cfg)

        assert result.output_path.exists()
        assert result.n_events_output == 5
        assert len(result.output_digest) == 16

    def test_date_month_column_present(self, tmp_path: Path) -> None:
        events = [_make_consolidated_event()]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        build_ucdp_v1(cfg)

        table = pq.read_table(cfg.output_path)
        assert "date_month" in table.column_names

    def test_survivorship_applied(self, tmp_path: Path) -> None:
        """Annual + candidate for same id → only annual in output."""
        events = [
            _make_consolidated_event(
                event_id=42,
                source_type="annual",
                source_version="25.1",
                best=10,
            ),
            _make_consolidated_event(
                event_id=42,
                source_type="candidate",
                source_version="25.0.6",
                best=15,
            ),
        ]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        result = build_ucdp_v1(cfg)

        # Since #870 the candidate row goes in step (c), as an older
        # version of an event the annual release holds; survivorship would
        # have discarded it the same way.
        assert result.n_events_input == 1
        assert result.n_events_output == 1

        table = pq.read_table(cfg.output_path)
        assert table.num_rows == 1
        # Annual version won — best=10, not 15
        assert table.column("best").to_pylist()[0] == 10

    def test_summary_events_expanded(self, tmp_path: Path) -> None:
        events = [
            _make_consolidated_event(
                event_id=1,
                date_prec=5,
                date_start="2023-01-01",
                date_end="2023-03-31",
                best=300,
            ),
        ]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        result = build_ucdp_v1(cfg)

        assert result.n_events_output == 3
        assert result.n_summary_expanded == 1

        table = pq.read_table(cfg.output_path)
        months = sorted(table.column("date_month").to_pylist())
        assert months == ["2023-01-01", "2023-02-01", "2023-03-01"]

    def test_provenance_recorded(self, tmp_path: Path) -> None:
        events = [_make_consolidated_event()]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        build_ucdp_v1(cfg)

        assert cfg.ledger_path.exists()
        entry = json.loads(
            cfg.ledger_path.read_text().strip().splitlines()[-1]
        )
        assert entry["dataset"] == "ucdp_viewpoint"
        assert entry["version"] == "custom"
        assert "output_digest" in entry
        assert entry["n_events_output"] == 1

    def test_metadata_columns_stripped(self, tmp_path: Path) -> None:
        """Consolidation metadata should not appear in output."""
        events = [_make_consolidated_event()]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        build_ucdp_v1(cfg)

        table = pq.read_table(cfg.output_path)
        for col in ("_source_type", "_source_version", "_ingested_at"):
            assert col not in table.column_names


# ---- Build UCDP v1: Config Fields ----


class TestBuildConfigFields:

    def test_filter_stale_versions_false_keeps_stale(
        self, tmp_path: Path,
    ) -> None:
        """Disabling stale filtering keeps candidate-only events."""
        # Event 1: in annual. Event 2: candidate-only (not in annual)
        # within the annual coverage period → stale filtering drops it.
        events = [
            _make_consolidated_event(
                event_id=1,
                source_type="annual",
                source_version="25.1",
                best=10,
            ),
            _make_consolidated_event(
                event_id=2,
                source_type="candidate",
                source_version="25.0.6",
                best=15,
            ),
        ]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        # With stale filtering ON: event 2 dropped (candidate-only
        # in annual period, id not in annual)
        cfg_on = ViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "on" / "out.parquet",
            ledger_path=tmp_path / "on" / "ledger.jsonl",
            filter_stale_versions=True,
            spatial_distribution_strategy="passthrough",
        )
        result_on = build_ucdp_v1(cfg_on)

        # With stale filtering OFF: both events survive
        cfg_off = ViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "off" / "out.parquet",
            ledger_path=tmp_path / "off" / "ledger.jsonl",
            filter_stale_versions=False,
            spatial_distribution_strategy="passthrough",
        )
        result_off = build_ucdp_v1(cfg_off)

        assert result_on.n_events_output == 1
        assert result_off.n_events_output == 2
        assert result_off.n_events_input > result_on.n_events_input

    def test_source_distribution_map_routes(
        self, tmp_path: Path,
    ) -> None:
        """Source distribution map routes annual differently."""
        # Summary event from annual source (span=3, best=300)
        events = [
            _make_consolidated_event(
                event_id=1,
                source_type="annual",
                date_start="2023-01-01",
                date_end="2023-03-31",
                best=300,
            ),
        ]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )

        # Without map: ceil_split distributes to 3 rows
        cfg_uniform = ViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "u" / "out.parquet",
            ledger_path=tmp_path / "u" / "ledger.jsonl",
            distribution_strategy="ceil_split",
            spatial_distribution_strategy="passthrough",
        )
        result_uniform = build_ucdp_v1(cfg_uniform)
        assert result_uniform.n_events_output == 3

        # With map: annual → date_end_only → 1 row
        cfg_mapped = ViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "m" / "out.parquet",
            ledger_path=tmp_path / "m" / "ledger.jsonl",
            distribution_strategy="ceil_split",
            source_distribution_map={
                "annual": "date_end_only",
            },
            spatial_distribution_strategy="passthrough",
        )
        result_mapped = build_ucdp_v1(cfg_mapped)
        assert result_mapped.n_events_output == 1


# ---- Build UCDP v1: Beige ----


class TestBuildUcdpV1Beige:

    def test_annual_only(self, tmp_path: Path) -> None:
        """No candidate data — all annual records returned."""
        events = [
            _make_consolidated_event(
                event_id=i, source_type="annual"
            )
            for i in range(3)
        ]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        result = build_ucdp_v1(cfg)
        assert result.n_events_output == 3

    def test_later_annual_release_wins_for_a_shared_event(
        self, tmp_path: Path
    ) -> None:
        """Two annual releases carry one event — the later wins.

        UCDP revises events between annual releases. The store is
        append-only (ADR-013), so both rows are present and the
        builder has to choose.
        """
        events = [
            _make_consolidated_event(
                event_id=1,
                source_version="25.1",
                date_start="2024-06-15",
                best=100,
            ),
            _make_consolidated_event(
                event_id=1,
                source_version="26.1",
                date_start="2024-06-15",
                best=140,
            ),
        ]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        result = build_ucdp_v1(cfg)

        # n_events_input counts rows that SURVIVED stale
        # filtering, and is what distinguishes supersession from
        # survivorship here. Survivorship alone would also yield
        # best == [140], because it prefers the higher annual
        # version among two rows for one id — so asserting on the
        # output value only cannot fail. Supersession must remove
        # the v25.1 row from the input entirely: 2 rows read, 1
        # reaching survivorship.
        assert result.n_events_input == 1
        assert result.n_events_output == 1
        out = pq.read_table(cfg.output_path)
        assert out.column("best").to_pylist() == [140]

    def test_event_deleted_by_a_later_release_is_dropped(
        self, tmp_path: Path
    ) -> None:
        """An event only in the superseded release must not ship.

        UCDP deletes and merges events between annual releases,
        not only revises them. A deleted event's old row has no
        competitor, so survivorship cannot discard it — the
        stale filter has to. Regression guard for #594.
        """
        events = [
            _make_consolidated_event(
                event_id=1,
                source_version="26.1",
                date_start="2024-06-15",
            ),
            _make_consolidated_event(
                event_id=2,
                source_version="25.1",
                date_start="2023-06-15",
            ),
        ]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        result = build_ucdp_v1(cfg)

        assert result.n_events_output == 1
        out = pq.read_table(cfg.output_path)
        assert out.column("id").to_pylist() == [1]

    def test_deleted_event_does_not_return_through_dot9(
        self, tmp_path: Path
    ) -> None:
        """A deleted event's .9 row must not resurrect it.

        The annual supersession runs before the annual id set is
        derived, so a .9 row for a deleted event is dropped with
        it. Ordering the two the other way round would publish
        the event from .9 instead.
        """
        events = [
            _make_consolidated_event(
                event_id=1,
                source_version="26.1",
                date_start="2024-06-15",
            ),
            _make_consolidated_event(
                event_id=2,
                source_version="25.1",
                date_start="2023-06-15",
            ),
            _make_consolidated_event(
                event_id=2,
                source_type="dot9",
                source_version="25.9.11",
                date_start="2023-06-15",
            ),
        ]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        result = build_ucdp_v1(cfg)

        assert result.n_events_output == 1
        out = pq.read_table(cfg.output_path)
        assert out.column("id").to_pylist() == [1]

    def test_older_release_survives_beyond_the_latest_coverage(
        self, tmp_path: Path
    ) -> None:
        """The upper bound of the later release's span.

        A future annual release ending earlier than the older one
        must not silently delete the trailing history only the
        older release holds. The lower bound is the twin test
        below.
        """
        events = [
            _make_consolidated_event(
                event_id=1,
                source_version="26.1",
                date_start="2020-06-15",
            ),
            _make_consolidated_event(
                event_id=2,
                source_version="25.1",
                date_start="2024-06-15",
            ),
        ]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        result = build_ucdp_v1(cfg)

        assert result.n_events_output == 2
        out = pq.read_table(cfg.output_path)
        assert sorted(out.column("id").to_pylist()) == [1, 2]

    def test_deleted_event_does_not_return_through_candidate(
        self, tmp_path: Path
    ) -> None:
        """The .9 twin, for candidate rows.

        Candidate reaches the output by the same route as .9, so
        the ordering that stops a deleted event returning through
        .9 has to stop it returning through candidate too.
        """
        events = [
            _make_consolidated_event(
                event_id=1,
                source_version="26.1",
                date_start="2024-06-15",
            ),
            _make_consolidated_event(
                event_id=2,
                source_version="25.1",
                date_start="2023-06-15",
            ),
            _make_consolidated_event(
                event_id=2,
                source_type="candidate",
                source_version="25.0.8",
                date_start="2023-06-15",
            ),
        ]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        result = build_ucdp_v1(cfg)

        assert result.n_events_output == 1
        out = pq.read_table(cfg.output_path)
        assert out.column("id").to_pylist() == [1]

    def test_ambiguous_annual_versions_block_supersession(
        self, tmp_path: Path
    ) -> None:
        r"""Two strings parsing to one tuple must not decide.

        `_parse_version` maps "26.1" and "26.01" to the same
        tuple, so `max` would keep whichever `unique()` returned
        first and the outcome would depend on row order in the
        store. `_ANNUAL_PATTERN` captures `[\d.]+` from the
        filename, so `ucdp_ged_v26.01_1989_2025.parquet` produces
        exactly this. Supersession is refused rather than decided
        by row order.
        """
        # Row order matters, which is the defect. `unique()`
        # returns "26.1" first, so `max` elects it; its event is
        # the LATER of the two, so the "26.01" event falls inside
        # its span and is deleted once supersession proceeds.
        # Reverse the dates and the fixture cannot fail.
        events = [
            _make_consolidated_event(
                event_id=1,
                source_version="26.1",
                date_start="2023-06-15",
            ),
            _make_consolidated_event(
                event_id=2,
                source_version="26.01",
                date_start="2023-01-15",
            ),
        ]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        result = build_ucdp_v1(cfg)

        assert result.n_events_output == 2
        out = pq.read_table(cfg.output_path)
        assert sorted(out.column("id").to_pylist()) == [1, 2]

    def test_null_annual_date_end_does_not_delete_silently(
        self, tmp_path: Path
    ) -> None:
        """A null `date_end` must not be swallowed by step (a0).

        `pc.max` skips nulls, `pc.greater` against a null scalar
        yields null, and `filter()` drops null — so before this
        guard an all-null newest release deleted every annual row
        in silence, its own rows included, with conservation still
        balancing and nothing logged above INFO. On `development`,
        before supersession existed, the same input raised.

        The exception type below is step (a)'s own pre-existing
        behaviour, not something (a0) invents. The property under
        test is that (a0) stands aside and lets it fire rather
        than returning a silently empty result. A regression would
        show up here as no exception at all.
        """
        events = [
            _make_consolidated_event(
                event_id=1,
                source_version="26.1",
                date_start="2024-06-15",
            ),
            _make_consolidated_event(
                event_id=2,
                source_version="25.1",
                date_start="2023-06-15",
            ),
        ]
        events[0]["date_end"] = None
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        with pytest.raises(TypeError):
            build_ucdp_v1(cfg)

    def test_null_date_end_on_a_dot9_row_keeps_it(
        self, tmp_path: Path
    ) -> None:
        """A null `date_end` outside annual must not delete a row.

        `pc.or_` propagates nulls, so `or_(True, null)` is null and
        `filter()` drops the row. Both the supersession step and the
        coverage step open with a term that says "keep this row
        unconditionally" -- "not annual" in the first, "in an annual
        release" in the second -- and plain `or_` let a null in
        `date_end` override both. The null-count guard counts annual
        rows only, by design, so nothing upstream catches this.

        Event 1 exists in two annual releases and as a `.9` row with
        no `date_end`. The `.9` row is the one `dot9_wins` would
        elect, so losing it changes the published figure for that
        event. Measured against the same fixture with a real
        `date_end`: both must leave two rows.
        """
        events = [
            _make_consolidated_event(
                event_id=1,
                source_version="26.1",
                date_start="2024-01-01",
                date_end="2024-12-31",
            ),
            _make_consolidated_event(
                event_id=1,
                source_version="25.1",
                date_start="2024-01-01",
                date_end="2024-06-30",
            ),
            _make_consolidated_event(
                event_id=1,
                source_type="dot9",
                source_version="26.9.3",
                date_start="2024-01-01",
            ),
        ]
        events[2]["date_end"] = None
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        null_result = build_ucdp_v1(_config(tmp_path, store))

        # The control: identical store, real `date_end`. Asserting
        # against it rather than a literal means the test states the
        # property -- the null changes nothing -- and cannot pass by
        # agreeing with a number that is itself wrong.
        events[2]["date_end"] = "2024-03-31"
        control_store = _write_consolidated(
            tmp_path / "control.parquet", events
        )
        control_result = build_ucdp_v1(
            _config(tmp_path / "control", control_store)
        )

        # Since #870 step (c) keeps only an event's latest version, here
        # the annual row, so the .9 row is dropped there as an older
        # version. What this test guards is that steps (a0) and (b) do not
        # drop it first: it must reach step (c) in both stores.
        def reached_step_c(ledger: Path) -> int:
            entry = json.loads(ledger.read_text().strip().splitlines()[-1])
            return int(entry["n_older_versions_dropped"])

        assert null_result.n_events_input == 1
        assert (
            null_result.n_events_input
            == control_result.n_events_input
        )
        assert reached_step_c(tmp_path / "provenance" / "ledger.jsonl") == 1
        assert reached_step_c(
            tmp_path / "control" / "provenance" / "ledger.jsonl"
        ) == 1

    def test_non_numeric_annual_version_blocks_supersession(
        self, tmp_path: Path
    ) -> None:
        """A version string we cannot order must not delete data.

        `_parse_version` maps a non-numeric string to (0,), which
        sorts below every real version. Electing the latest
        release by that key would make a malformed new release
        lose to its predecessor and delete the new release's own
        rows. Supersession is refused instead, which overcounts
        visibly rather than deleting silently.
        """
        # The malformed release's event sits INSIDE the older
        # release's span. Were "25.1" elected latest, the newer
        # release's own row would fail both keep clauses and be
        # deleted — so this fixture fails if the guard is removed.
        events = [
            _make_consolidated_event(
                event_id=1,
                source_version="26.",
                date_start="2023-01-15",
            ),
            _make_consolidated_event(
                event_id=2,
                source_version="25.1",
                date_start="2023-06-15",
            ),
        ]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        result = build_ucdp_v1(cfg)

        assert result.n_events_output == 2
        out = pq.read_table(cfg.output_path)
        assert sorted(out.column("id").to_pylist()) == [1, 2]


# ---- Filtering: Green ----


class TestFilteringGreen:

    def test_no_filters_by_default(self, tmp_path: Path) -> None:
        """Default config has no filters — all events kept."""
        events = [
            _make_consolidated_event(
                event_id=1, priogrid_gid=0,
            ),
            _make_consolidated_event(
                event_id=2, priogrid_gid=100,
            ),
        ]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = _config(tmp_path, store)

        result = build_ucdp_v1(cfg)
        assert result.n_events_output == 2
        assert result.n_filtered == 0

    def test_filter_priogrid_gid(self, tmp_path: Path) -> None:
        events = [
            _make_consolidated_event(
                event_id=1, priogrid_gid=0,
            ),
            _make_consolidated_event(
                event_id=2, priogrid_gid=100,
            ),
        ]
        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = ViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "vp" / "out.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
            min_priogrid_gid=1,
            spatial_distribution_strategy="passthrough",
        )

        result = build_ucdp_v1(cfg)
        assert result.n_events_output == 1
        assert result.n_filtered == 1

    def test_filter_type_of_violence(
        self, tmp_path: Path
    ) -> None:
        events = [
            _make_consolidated_event(event_id=i)
            for i in range(3)
        ]
        # Manually set type_of_violence
        events[0]["type_of_violence"] = 1
        events[1]["type_of_violence"] = 3
        events[2]["type_of_violence"] = 4

        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = ViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "vp" / "out.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
            max_type_of_violence=3,
            spatial_distribution_strategy="passthrough",
        )

        result = build_ucdp_v1(cfg)
        assert result.n_events_output == 2
        assert result.n_filtered == 1

    def test_filter_where_prec(self, tmp_path: Path) -> None:
        events = [
            _make_consolidated_event(event_id=i)
            for i in range(4)
        ]
        events[0]["where_prec"] = 1
        events[1]["where_prec"] = 4  # excluded
        events[2]["where_prec"] = 5
        events[3]["where_prec"] = 6  # excluded

        store = _write_consolidated(
            tmp_path / "store.parquet", events
        )
        cfg = ViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "vp" / "out.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
            exclude_where_prec=(4, 6),
            spatial_distribution_strategy="passthrough",
        )

        result = build_ucdp_v1(cfg)
        assert result.n_events_output == 2
        assert result.n_filtered == 2

    def test_production_parity_profile_has_filters(
        self, tmp_path: Path
    ) -> None:
        from datafactory_viewpoint.profiles import load_profile

        cfg = load_profile(
            "production_parity",
            tmp_path / "store.parquet",
        )
        assert cfg.min_priogrid_gid == 1
        assert cfg.max_type_of_violence == 3
        assert cfg.exclude_where_prec == (4, 6)


# ---- Filtering: Beige (boundary conditions) ----


class TestFilteringBeige:

    def test_priogrid_gid_zero_filtered(
        self, tmp_path: Path
    ) -> None:
        """gid=0 should be filtered when min_priogrid_gid=1."""
        from conftest import make_ucdp_event, write_test_parquet

        events = [
            make_ucdp_event(event_id=1, priogrid_gid=0),
            make_ucdp_event(event_id=2, priogrid_gid=1),
        ]
        store = write_test_parquet(
            tmp_path / "store.parquet", events
        )
        cfg = ViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "vp" / "out.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
            min_priogrid_gid=1,
            spatial_distribution_strategy="passthrough",
        )
        result = build_ucdp_v1(cfg)
        assert result.n_events_output == 1
        assert result.n_filtered == 1

    def test_type_of_violence_at_boundary(
        self, tmp_path: Path
    ) -> None:
        """tov=3 kept, tov=4 filtered when max=3."""
        from conftest import make_ucdp_event, write_test_parquet

        events = [
            make_ucdp_event(event_id=1, type_of_violence=3),
            make_ucdp_event(event_id=2, type_of_violence=4),
        ]
        store = write_test_parquet(
            tmp_path / "store.parquet", events
        )
        cfg = ViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "vp" / "out.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
            max_type_of_violence=3,
            spatial_distribution_strategy="passthrough",
        )
        result = build_ucdp_v1(cfg)
        assert result.n_events_output == 1
        assert result.n_filtered == 1

    def test_where_prec_at_boundary(
        self, tmp_path: Path
    ) -> None:
        """where_prec=3 kept, where_prec=4 filtered."""
        from conftest import make_ucdp_event, write_test_parquet

        events = [
            make_ucdp_event(event_id=1, where_prec=3),
            make_ucdp_event(event_id=2, where_prec=4),
        ]
        store = write_test_parquet(
            tmp_path / "store.parquet", events
        )
        cfg = ViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "vp" / "out.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
            exclude_where_prec=(4, 6),
            spatial_distribution_strategy="passthrough",
        )
        result = build_ucdp_v1(cfg)
        assert result.n_events_output == 1
        assert result.n_filtered == 1


# ---- Build UCDP v1: Red ----


class TestBuildUcdpV1Red:

    def test_missing_store_raises(self, tmp_path: Path) -> None:
        cfg = ViewpointConfig(
            consolidated_path=tmp_path / "nonexistent.parquet",
            output_path=tmp_path / "out.parquet",
            ledger_path=tmp_path / "ledger.jsonl",
        )
        with pytest.raises(FileNotFoundError, match="not found"):
            build_ucdp_v1(cfg)

    def test_no_config_raises(self) -> None:
        with pytest.raises(TypeError):
            build_ucdp_v1()  # type: ignore[call-arg]

    def test_empty_store_raises(self, tmp_path: Path) -> None:
        # Write empty Parquet with correct schema
        table = pa.table({
            "id": pa.array([], type=pa.int64()),
            "_source_type": pa.array([], type=pa.string()),
            "_source_version": pa.array([], type=pa.string()),
            "_ingested_at": pa.array([], type=pa.string()),
        })
        path = tmp_path / "empty.parquet"
        pq.write_table(table, path)

        cfg = ViewpointConfig(
            consolidated_path=path,
            output_path=tmp_path / "out.parquet",
            ledger_path=tmp_path / "ledger.jsonl",
        )
        with pytest.raises(ValueError, match="empty"):
            build_ucdp_v1(cfg)


# ---- Registry ----


class TestBuilderRegistration:

    def test_registered_in_builders(self) -> None:
        import datafactory_viewpoint.builders.ucdp_v1  # noqa: F401
        from datafactory_viewpoint.builders import list_builders

        assert "ucdp_v1" in list_builders()


# ---- Profiles ----


class TestProfilesGreen:

    def test_load_production_parity(self, tmp_path: Path) -> None:
        from datafactory_viewpoint.profiles import load_profile

        cfg = load_profile(
            "production_parity", tmp_path / "store.parquet"
        )
        assert isinstance(cfg, ViewpointConfig)
        assert cfg.survivorship_strategy == "dot9_wins"
        assert cfg.distribution_strategy == "ceil_split"
        assert cfg.source_distribution_map == {
            "annual": "date_end_only",
        }
        assert cfg.filter_stale_versions is True
        assert cfg.version == "production_parity"

    def test_load_with_override(self, tmp_path: Path) -> None:
        from datafactory_viewpoint.profiles import load_profile

        cfg = load_profile(
            "production_parity",
            tmp_path / "store.parquet",
            distribution_strategy="even_split",
        )
        assert cfg.survivorship_strategy == "dot9_wins"
        assert cfg.distribution_strategy == "even_split"

    def test_list_profiles(self) -> None:
        from datafactory_viewpoint.profiles import list_profiles

        profiles = list_profiles()
        assert "production_parity" in profiles

    def test_freestyle_still_works(self, tmp_path: Path) -> None:
        """Config without profile — freestyle mode with
        registered strategies.
        """
        cfg = ViewpointConfig(
            consolidated_path=tmp_path / "store.parquet",
            survivorship_strategy="dot9_wins",
            distribution_strategy="ceil_split",
            version="experiment_42",
        )
        assert cfg.version == "experiment_42"


class TestProfilesRed:

    def test_unknown_profile_raises(self, tmp_path: Path) -> None:
        from datafactory_viewpoint.profiles import load_profile

        with pytest.raises(KeyError, match="Unknown viewpoint profile"):
            load_profile("nonexistent", tmp_path / "store.parquet")


# ---- Column-selective reads (C-145): Green ----


class TestColumnSelectionGreen:
    """Verify viewpoint builders skip metadata columns at read time."""

    def test_ucdp_output_excludes_harvest_metadata(
        self, tmp_path: Path,
    ) -> None:
        """UCDP builder strips _harvest_* and _ingested_at."""
        events = [
            _make_consolidated_event(event_id=1),
            _make_consolidated_event(event_id=2, best=20),
        ]
        for ev in events:
            ev["_harvest_digest"] = "abc123"
            ev["_harvest_timestamp"] = "2026-01-01T00:00:00Z"
        store = _write_consolidated(
            tmp_path / "store.parquet", events,
        )
        cfg = _config(tmp_path, store)
        result = build_ucdp_v1(cfg)

        output = pq.read_table(result.output_path)
        for col in ("_harvest_digest", "_harvest_timestamp",
                     "_ingested_at", "_source_type",
                     "_source_version"):
            assert col not in output.column_names

    def test_ucdp_survivorship_works_with_column_selection(
        self, tmp_path: Path,
    ) -> None:
        """Survivorship still works when metadata columns are skipped."""
        events = [
            _make_consolidated_event(
                event_id=42,
                source_type="annual",
                source_version="25.1",
                best=10,
            ),
            _make_consolidated_event(
                event_id=42,
                source_type="candidate",
                source_version="25.0.6",
                best=15,
            ),
        ]
        for ev in events:
            ev["_harvest_digest"] = "abc123"
            ev["_harvest_timestamp"] = "2026-01-01T00:00:00Z"
        store = _write_consolidated(
            tmp_path / "store.parquet", events,
        )
        cfg = _config(tmp_path, store)
        result = build_ucdp_v1(cfg)

        assert result.n_events_output == 1
        output = pq.read_table(result.output_path)
        assert output.column("best").to_pylist()[0] == 10

    def test_acled_output_excludes_metadata(
        self, tmp_path: Path,
    ) -> None:
        """ACLED builder strips all metadata columns."""
        from datafactory_viewpoint.builders.acled_v1 import (
            AcledViewpointConfig,
            build_acled_v1,
        )

        table = pa.table({
            "event_id_cnty": pa.array(["ETH1", "ETH2"]),
            "event_date": pa.array(
                ["2024-01-15", "2024-02-20"],
            ),
            "event_type": pa.array(
                ["Battles", "Riots"],
            ),
            "latitude": pa.array([9.0, 9.5]),
            "longitude": pa.array([38.0, 38.5]),
            "fatalities": pa.array([5, 2]),
            "_source_type": pa.array(["acled", "acled"]),
            "_source_version": pa.array(["v1", "v1"]),
            "_ingested_at": pa.array(
                ["2026-01-01", "2026-01-01"],
            ),
            "_harvest_digest": pa.array(["abc", "abc"]),
            "_harvest_timestamp": pa.array(
                ["2026-01-01T00:00:00Z",
                 "2026-01-01T00:00:00Z"],
            ),
        })
        store = tmp_path / "store.parquet"
        store.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(table, store)

        cfg = AcledViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "out" / "acled.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
        )
        result = build_acled_v1(cfg)

        output = pq.read_table(result.output_path)
        for col in ("_source_type", "_source_version",
                     "_ingested_at", "_harvest_digest",
                     "_harvest_timestamp"):
            assert col not in output.column_names
        assert "date_month" in output.column_names
        assert output.num_rows == 2
