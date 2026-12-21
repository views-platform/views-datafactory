"""Tests for UCDP Annual source — mock-based, no network.

Tests the config validation, API client retry, and full
fetch_ucdp_annual orchestration flow.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests

from datafactory_harvester.sources.ucdp_annual import (
    UcdpAnnualConfig,
    fetch_paginated,
    fetch_ucdp_annual,
)

# ---- Config Validation ----


class TestUcdpAnnualConfigGreen:

    def test_defaults(self) -> None:
        import datetime

        expected_major = datetime.datetime.now(tz=datetime.UTC).year - 2001
        cfg = UcdpAnnualConfig()
        assert cfg.version == f"{expected_major}.1"
        assert cfg.start_year == 1989
        assert cfg.end_year == expected_major + 1999

    def test_frozen(self) -> None:
        cfg = UcdpAnnualConfig()
        with pytest.raises(AttributeError):
            cfg.version = "26.1"  # type: ignore[misc]


class TestUcdpAnnualConfigDynamicVersion:

    def test_default_version_is_current_year_minus_one(self) -> None:
        import datetime

        year = datetime.datetime.now(tz=datetime.UTC).year
        cfg = UcdpAnnualConfig()
        assert cfg.version == f"{year - 2001}.1"

    def test_default_end_year_derived_from_version(self) -> None:
        cfg = UcdpAnnualConfig(version="26.1")
        assert cfg.end_year == 2025

    def test_explicit_version_preserved(self) -> None:
        cfg = UcdpAnnualConfig(version="24.1", end_year=2023)
        assert cfg.version == "24.1"
        assert cfg.end_year == 2023

    def test_explicit_version_with_sentinel_end_year(self) -> None:
        cfg = UcdpAnnualConfig(version="27.1")
        assert cfg.version == "27.1"
        assert cfg.end_year == 2026


class TestUcdpAnnualConfigBeige:

    def test_rejects_end_before_start(self) -> None:
        with pytest.raises(ValueError, match="end_year"):
            UcdpAnnualConfig(start_year=2025, end_year=2024)

    def test_rejects_zero_page_size(self) -> None:
        with pytest.raises(ValueError, match="page_size"):
            UcdpAnnualConfig(page_size=0)

    def test_rejects_zero_retries(self) -> None:
        with pytest.raises(ValueError, match="max_retries"):
            UcdpAnnualConfig(max_retries=0)

    def test_rejects_nonpositive_page_delay(self) -> None:
        with pytest.raises(ValueError, match="page_delay"):
            UcdpAnnualConfig(page_delay=0)

    def test_rejects_zero_timeout(self) -> None:
        with pytest.raises(ValueError, match="timeout"):
            UcdpAnnualConfig(timeout=0)


# ---- Mock API Helpers ----


def _make_api_response(events: list[dict]) -> dict:
    """Create a valid UCDP API response envelope."""
    return {
        "TotalCount": len(events),
        "TotalPages": 1,
        "Result": events,
    }


def _make_events(n: int = 3) -> list[dict]:
    """Create minimal valid UCDP events."""
    return [
        {
            "id": i,
            "country_id": 100 + i,
            "country": f"Country{i}",
            "date_start": f"2024-01-{i + 1:02d}",
            "best": i * 10,
            "high": i * 15,
            "low": i * 5,
            "type_of_violence": 1,
            "event_clarity": 1,
            "code_status": "Clear",
            "where_prec": 1,
            "date_prec": 1,
            "number_of_sources": 2,
            "latitude": 12.0 + i,
            "longitude": 31.0 + i,
        }
        for i in range(1, n + 1)
    ]


# ---- Full Flow (Mock) ----


class TestFetchUcdpAnnualGreen:

    @patch(
        "datafactory_harvester.sources.ucdp_annual.discover_annual_version",
        return_value="25.1",
    )
    def test_full_flow(
        self, _mock_discover: MagicMock, tmp_path: Path,
    ) -> None:
        """Mock API: fetch -> validate -> store -> provenance."""
        events = _make_events(5)
        mock_resp = MagicMock()
        mock_resp.json.return_value = _make_api_response(events)
        mock_resp.raise_for_status = MagicMock()

        config = UcdpAnnualConfig(
            data_dir=tmp_path / "data",
            ledger_path=tmp_path / "provenance" / "ledger.jsonl",
        )

        with (
            patch(
                "datafactory_http.retry.requests.request",
                return_value=mock_resp,
            ),
            patch.dict("os.environ", {"UCDP_API_TOKEN": "test-token"}),
        ):
            result = fetch_ucdp_annual(config)

        assert result.exists()
        assert result.suffix == ".parquet"

        # Provenance recorded
        ledger = config.ledger_path
        assert ledger.exists()
        entry = json.loads(ledger.read_text().strip().splitlines()[-1])
        assert entry["dataset"] == "ucdp_annual"
        assert entry["outcome"] == "success"
        assert "content_digest" in entry

    @patch(
        "datafactory_harvester.sources.ucdp_annual.discover_annual_version",
        return_value="25.1",
    )
    def test_skips_when_snapshot_exists(
        self, _mock_discover: MagicMock, tmp_path: Path,
    ) -> None:
        """When snapshot and ledger exist, skip fetch."""
        config = UcdpAnnualConfig(
            data_dir=tmp_path / "data",
            ledger_path=tmp_path / "provenance" / "ledger.jsonl",
        )

        # Pre-create snapshot and ledger
        name = (
            f"ucdp_ged_v{config.version}"
            f"_{config.start_year}_{config.end_year}.parquet"
        )
        snap_path = config.data_dir / name
        snap_path.parent.mkdir(parents=True)
        snap_path.write_text("fake")

        from datafactory_provenance import append_ledger_entry

        append_ledger_entry(config.ledger_path, {"content_digest": "abc123"})

        with patch(
            "datafactory_http.retry.requests.request"
        ) as mock_request:
            result = fetch_ucdp_annual(config)

        mock_request.assert_not_called()
        assert result == snap_path


class TestFetchUcdpAnnualBeige:

    @patch(
        "datafactory_harvester.sources.ucdp_annual.discover_annual_version",
        return_value="25.1",
    )
    def test_validation_failure_records_ledger(
        self, _mock_discover: MagicMock, tmp_path: Path,
    ) -> None:
        """When validation fails, a failed ledger entry is still recorded."""
        # Events missing required fields
        bad_events = [{"id": 1}]
        mock_resp = MagicMock()
        mock_resp.json.return_value = _make_api_response(bad_events)
        mock_resp.raise_for_status = MagicMock()

        config = UcdpAnnualConfig(
            data_dir=tmp_path / "data",
            ledger_path=tmp_path / "provenance" / "ledger.jsonl",
        )

        with (
            patch(
                "datafactory_http.retry.requests.request",
                return_value=mock_resp,
            ),
            patch.dict("os.environ", {"UCDP_API_TOKEN": "test-token"}),
            pytest.raises(ValueError, match="Validation failed"),
        ):
            fetch_ucdp_annual(config)

        # Failed attempt still recorded in ledger
        assert config.ledger_path.exists()
        entry = json.loads(
            config.ledger_path.read_text().strip().splitlines()[-1]
        )
        assert entry["outcome"] == "failed"


# ---- Pages from 0 and an exact count (#850, ADR-027 amendment 2026-12-21) ----


class _PagedApi:
    """A fake UCDP API that pages as UCDP does: pages are numbered from 0.

    A request for page p returns events [p * size, (p + 1) * size). The
    fakes elsewhere in this file return one response whatever page is
    asked for, so they could never show where paging starts.
    """

    def __init__(
        self,
        events: list[dict],
        size: int,
        *,
        total_count: int | None = None,
        alter: Callable[[dict], None] | None = None,
    ) -> None:
        self.events = events
        self.size = size
        self.total_count = len(events) if total_count is None else total_count
        self.alter = alter
        self.pages_asked: list[int] = []

    def __call__(self, *_args: object, **kwargs: object) -> MagicMock:
        params = kwargs.get("params") or {}
        page = int(params.get("page", 0))  # type: ignore[union-attr]
        self.pages_asked.append(page)
        response = MagicMock()
        response.status_code = 200
        response.raise_for_status = MagicMock()
        body = {
            "TotalCount": self.total_count,
            "TotalPages": -(-self.total_count // self.size),
            "Result": self.events[page * self.size:(page + 1) * self.size],
        }
        if self.alter is not None:
            self.alter(body)
        response.json.return_value = body
        return response


def _fetch_from(api: _PagedApi, tmp_path: Path, **kwargs: object) -> list[dict]:
    config = UcdpAnnualConfig(
        data_dir=tmp_path / "data",
        ledger_path=tmp_path / "prov" / "ledger.jsonl",
        page_size=api.size,
    )
    with (
        patch("datafactory_http.retry.requests.request", side_effect=api),
        patch("datafactory_harvester.sources.ucdp_annual.time.sleep"),
        patch.dict("os.environ", {"UCDP_API_TOKEN": "test"}),
    ):
        return fetch_paginated(config, **kwargs)  # type: ignore[arg-type]


def _numbered_events(n: int) -> list[dict]:
    return [{"id": 647107 + i} for i in range(n)]


class TestTheDownloadStartsAtPageZero:

    def test_a_release_of_three_pages_is_downloaded_whole(
        self, tmp_path: Path,
    ) -> None:
        """26.0.11 has 2,211 events: pages 0, 1 and 2 of 1,000."""
        api = _PagedApi(_numbered_events(2211), size=1000)
        result = _fetch_from(api, tmp_path)
        assert [e["id"] for e in result] == [e["id"] for e in api.events]
        assert api.pages_asked == [0, 1, 2]

    def test_a_release_of_one_page_is_not_empty(self, tmp_path: Path) -> None:
        api = _PagedApi(_numbered_events(500), size=1000)
        assert len(_fetch_from(api, tmp_path)) == 500
        assert api.pages_asked == [0]

    def test_an_empty_release_passes(self, tmp_path: Path) -> None:
        api = _PagedApi([], size=1000)
        assert _fetch_from(api, tmp_path) == []


class TestTheCountMustBeExact:

    def test_one_page_short_stops_the_download(self, tmp_path: Path) -> None:
        """The loss of #850: UCDP says 2,211, the download holds 1,211."""
        api = _PagedApi(_numbered_events(1211), size=1000, total_count=2211)
        with pytest.raises(ValueError, match=r"reports 2211 events.*holds 1211"):
            _fetch_from(api, tmp_path)

    def test_one_event_short_stops_the_download(self, tmp_path: Path) -> None:
        api = _PagedApi(_numbered_events(2210), size=1000, total_count=2211)
        with pytest.raises(ValueError, match="Fetch count mismatch"):
            _fetch_from(api, tmp_path)

    def test_a_repeated_id_stops_the_download(self, tmp_path: Path) -> None:
        """Pages that overlap give the right count but not the right events."""
        events = _numbered_events(2211)
        events[1500] = {"id": events[10]["id"]}
        api = _PagedApi(events, size=1000)
        with pytest.raises(ValueError, match="2210 distinct ids"):
            _fetch_from(api, tmp_path)

    def test_a_partial_fetch_is_not_checked(self, tmp_path: Path) -> None:
        api = _PagedApi(_numbered_events(2211), size=1000)
        result = _fetch_from(api, tmp_path, max_pages=1)
        assert len(result) == 1000
        assert api.pages_asked == [0]

    def test_a_missing_total_count_stops_the_download(
        self, tmp_path: Path,
    ) -> None:
        """Without a count there is nothing to check the download against."""
        api = _PagedApi(
            _numbered_events(500), size=1000,
            alter=lambda body: body.update(TotalCount=None),
        )
        with pytest.raises(ValueError, match="TotalCount is None"):
            _fetch_from(api, tmp_path)

    def test_an_event_without_id_stops_the_download(
        self, tmp_path: Path,
    ) -> None:
        events = _numbered_events(500)
        del events[7]["id"]
        api = _PagedApi(events, size=1000)
        with pytest.raises(ValueError, match="1 of 500 downloaded events have no id"):
            _fetch_from(api, tmp_path)

    def test_a_malformed_first_page_stops_the_download(
        self, tmp_path: Path,
    ) -> None:
        """The envelope of page 0 is checked before anything is counted."""
        api = _PagedApi(
            _numbered_events(500), size=1000,
            alter=lambda body: body.pop("TotalPages"),
        )
        with pytest.raises(ValueError, match="envelope missing keys"):
            _fetch_from(api, tmp_path)


# ---- Rate-Limit Backoff (v1.2.6 fix) ----


class TestRateLimitBackoffRed:

    def test_http_400_retried_with_backoff(self, tmp_path: Path) -> None:
        """HTTP 400 triggers rate-limit backoff, then retry succeeds."""
        events = _make_events(3)
        ok_resp = MagicMock()
        ok_resp.json.return_value = _make_api_response(events)

        fail_resp = MagicMock()
        fail_resp.status_code = 400
        http_err = requests.HTTPError(response=fail_resp)

        config = UcdpAnnualConfig(
            data_dir=tmp_path / "data",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
        )
        with (
            patch(
                "datafactory_harvester.sources.ucdp_annual.request_with_retry",
                side_effect=[http_err, ok_resp],
            ),
            patch(
                "datafactory_harvester.sources.ucdp_annual.time.sleep",
            ) as mock_sleep,
            patch(
                "datafactory_harvester.sources.ucdp_annual.random.uniform",
                return_value=0,
            ),
            patch.dict("os.environ", {"UCDP_API_TOKEN": "test"}),
        ):
            result = fetch_paginated(config)

        assert len(result) == 3
        assert mock_sleep.call_count >= 1

    def test_rate_limit_exhaustion_raises(self, tmp_path: Path) -> None:
        """All rate-limit retries exhausted raises HTTPError."""
        fail_resp = MagicMock()
        fail_resp.status_code = 400
        http_err = requests.HTTPError(response=fail_resp)

        config = UcdpAnnualConfig(
            data_dir=tmp_path / "data",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
        )
        with (
            patch(
                "datafactory_harvester.sources.ucdp_annual.request_with_retry",
                side_effect=http_err,
            ),
            patch(
                "datafactory_harvester.sources.ucdp_annual.time.sleep",
            ),
            patch(
                "datafactory_harvester.sources.ucdp_annual.random.uniform",
                return_value=0,
            ),
            patch.dict("os.environ", {"UCDP_API_TOKEN": "test"}),
            pytest.raises(requests.HTTPError),
        ):
            fetch_paginated(config)

    def test_non_400_4xx_not_caught(self, tmp_path: Path) -> None:
        """Non-400 client errors (e.g. 401) bypass rate-limit handler."""
        fail_resp = MagicMock()
        fail_resp.status_code = 401
        http_err = requests.HTTPError(response=fail_resp)

        config = UcdpAnnualConfig(
            data_dir=tmp_path / "data",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
        )
        with (
            patch(
                "datafactory_harvester.sources.ucdp_annual.request_with_retry",
                side_effect=http_err,
            ),
            patch(
                "datafactory_harvester.sources.ucdp_annual.time.sleep",
            ) as mock_sleep,
            patch.dict("os.environ", {"UCDP_API_TOKEN": "test"}),
            pytest.raises(requests.HTTPError),
        ):
            fetch_paginated(config)

        mock_sleep.assert_not_called()


# ---- Envelope Validation ----


class TestValidateEnvelopeRed:

    def test_missing_total_count(self) -> None:
        from datafactory_harvester.sources.ucdp_annual import validate_envelope

        with pytest.raises(ValueError, match="missing keys"):
            validate_envelope({"TotalPages": 1, "Result": []})

    def test_result_is_string_not_list(self) -> None:
        from datafactory_harvester.sources.ucdp_annual import validate_envelope

        with pytest.raises(ValueError, match="expected list"):
            validate_envelope({
                "TotalCount": 0,
                "TotalPages": 1,
                "Result": "not a list",
            })

    def test_empty_dict(self) -> None:
        from datafactory_harvester.sources.ucdp_annual import validate_envelope

        with pytest.raises(ValueError, match="missing keys"):
            validate_envelope({})


# ---- Version Discovery ----


class TestDiscoverAnnualVersionGreen:
    """discover_annual_version finds newer versions via API probing."""

    @patch(
        "datafactory_harvester.sources.ucdp_annual.get_ucdp_token",
        return_value="fake-token",
    )
    @patch("datafactory_harvester.sources.ucdp_annual.request_with_retry")
    def test_discovers_newer_version(
        self, mock_req: MagicMock, _mock_token: MagicMock,
    ) -> None:
        from datafactory_harvester.sources.ucdp_annual import (
            discover_annual_version,
        )

        def _side_effect(url: str, **kwargs: object) -> MagicMock:
            resp = MagicMock()
            if "26.1" in url:
                resp.json.return_value = _make_api_response(
                    _make_events(5)
                )
            else:
                resp.json.return_value = _make_api_response([])
            return resp

        mock_req.side_effect = _side_effect

        result = discover_annual_version("25.1")
        assert result == "26.1"

    @patch(
        "datafactory_harvester.sources.ucdp_annual.get_ucdp_token",
        return_value="fake-token",
    )
    @patch("datafactory_harvester.sources.ucdp_annual.request_with_retry")
    def test_stays_on_current_when_no_newer(
        self, mock_req: MagicMock, _mock_token: MagicMock,
    ) -> None:
        from datafactory_harvester.sources.ucdp_annual import (
            discover_annual_version,
        )

        mock_resp = MagicMock()
        mock_resp.json.return_value = _make_api_response([])
        mock_req.return_value = mock_resp

        result = discover_annual_version("25.1")
        assert result == "25.1"

    @patch(
        "datafactory_harvester.sources.ucdp_annual.get_ucdp_token",
        return_value="fake-token",
    )
    @patch("datafactory_harvester.sources.ucdp_annual.request_with_retry")
    def test_discovers_multiple_new_versions(
        self, mock_req: MagicMock, _mock_token: MagicMock,
    ) -> None:
        from datafactory_harvester.sources.ucdp_annual import (
            discover_annual_version,
        )

        def _side_effect(url: str, **kwargs: object) -> MagicMock:
            resp = MagicMock()
            if "26.1" in url or "27.1" in url:
                resp.json.return_value = _make_api_response(
                    _make_events(3)
                )
            else:
                resp.json.return_value = _make_api_response([])
            return resp

        mock_req.side_effect = _side_effect

        result = discover_annual_version("25.1")
        assert result == "27.1"

    @patch(
        "datafactory_harvester.sources.ucdp_annual.get_ucdp_token",
        return_value="fake-token",
    )
    @patch("datafactory_harvester.sources.ucdp_annual.request_with_retry")
    def test_handles_api_error(
        self, mock_req: MagicMock, _mock_token: MagicMock,
    ) -> None:
        from datafactory_harvester.sources.ucdp_annual import (
            discover_annual_version,
        )

        mock_req.side_effect = requests.RequestException("timeout")

        result = discover_annual_version("25.1")
        assert result == "25.1"


# ---- Source Registration ----


class TestUcdpAnnualRegistration:

    def test_registered_in_sources(self) -> None:
        # Importing ucdp_annual auto-registers it
        import datafactory_harvester.sources.ucdp_annual  # noqa: F401
        from datafactory_harvester.sources import list_sources

        assert "ucdp_annual" in list_sources()
