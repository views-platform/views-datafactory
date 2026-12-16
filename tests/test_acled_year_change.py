"""ACLED: a past year is fetched once more after it has ended (#814).

The monthly run fetches the current year only; a past year is kept as it
was last fetched. Without a further rule the year froze as the last run of
December left it, and the last days of December were never fetched.

The rule: a year whose last fetch was before ACLED had delivered all of it
(``DAYS_UNTIL_A_YEAR_IS_DELIVERED`` days after the year ended) is fetched
once more, by the first run on or after that day. A run before that day
keeps it. So each year costs ACLED's service exactly one further fetch;
ACLED asked us in May 2026 not to fetch every year on every run.
"""

from __future__ import annotations

import contextlib
import datetime
import json
import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from test_acled_harvester import (
    _make_acled_events,
    _make_acled_response,
    _mock_token_response,
    _write_cached_snapshot,
)

from datafactory_harvester.sources.acled import (
    DAYS_UNTIL_A_YEAR_IS_DELIVERED,
    AcledConfig,
    _year_is_cached,
    fetch_acled,
)
from datafactory_provenance import last_fetch_time_for_version

THIS_YEAR = datetime.datetime.now(tz=datetime.UTC).year
LAST_YEAR = THIS_YEAR - 1
#: The moment the harvest is run at in the tests that run it: well after
#: the day on which the year just ended is fetched again. Without it these
#: tests would fail from 1 to 20 January, when that year is still kept.
MID_YEAR = datetime.datetime(THIS_YEAR, 6, 15, 4, tzinfo=datetime.UTC)


class _MidYear(datetime.datetime):
    @classmethod
    def now(cls, tz: datetime.tzinfo | None = None) -> datetime.datetime:
        return MID_YEAR


@contextlib.contextmanager
def at_mid_year():
    """The harvest's clock and the ledger's clock both read MID_YEAR."""
    with (
        patch("datafactory_harvester.sources.acled._now", return_value=MID_YEAR),
        patch("datafactory_provenance.digests_and_ledgers.datetime", _MidYear),
    ):
        yield


def _config(tmp_path: Path, **kwargs: int) -> AcledConfig:
    return AcledConfig(
        data_dir=tmp_path / "data",
        ledger_path=tmp_path / "provenance" / "ledger.jsonl", **kwargs,
    )


def _entry(config: AcledConfig, **fields: object) -> None:
    """One more ledger line, written as it is: with its own timestamp."""
    with config.ledger_path.open("a") as ledger:
        ledger.write(json.dumps(fields, sort_keys=True) + "\n")


def _fetched(config: AcledConfig, year: int, when: str | None) -> None:
    """A snapshot of ``year`` whose ledger entry says it was fetched ``when``."""
    _write_cached_snapshot(
        config.data_dir / f"acled_{year}_{year}.parquet",
        config.ledger_path, _make_acled_events(3), f"{year}_{year}",
    )
    lines = config.ledger_path.read_text().splitlines()
    entry = json.loads(lines[-1])
    entry["outcome"] = "success"  # as fetch_acled writes it
    if when is None:
        del entry["timestamp"]
    else:
        entry["timestamp"] = when
    config.ledger_path.write_text(
        "\n".join([*lines[:-1], json.dumps(entry, sort_keys=True)]) + "\n",
    )


def _at(text: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(text).replace(tzinfo=datetime.UTC)


class TestAPastYearIsFetchedOnlyAfterItHasEnded:
    def test_a_year_last_fetched_in_its_own_december_is_fetched_again(
        self, tmp_path: Path,
    ) -> None:
        config = _config(tmp_path)
        _fetched(config, 2024, "2024-12-21T04:00:00+00:00")
        assert not _year_is_cached(2024, config)

    def test_the_boundary_is_nineteen_days_after_the_year_ended(
        self, tmp_path: Path,
    ) -> None:
        """20 January 00:00 UTC, the day before the scheduled run."""
        assert DAYS_UNTIL_A_YEAR_IS_DELIVERED == 19
        config = _config(tmp_path)
        _fetched(config, 2024, "2025-01-19T23:59:59+00:00")
        assert not _year_is_cached(2024, config)
        _fetched(config, 2024, "2025-01-20T00:00:00+00:00")
        assert _year_is_cached(2024, config)

    def test_a_fetch_in_another_time_zone_is_compared_as_a_moment(
        self, tmp_path: Path,
    ) -> None:
        config = _config(tmp_path)
        # 01:00 on the 20th in Oslo is 00:00 UTC that day: just in time.
        _fetched(config, 2024, "2025-01-20T01:00:00+01:00")
        assert _year_is_cached(2024, config)
        _fetched(config, 2024, "2025-01-20T00:30:00+01:00")
        assert not _year_is_cached(2024, config)

    def test_a_year_fetched_long_after_it_ended_is_left_alone(
        self, tmp_path: Path,
    ) -> None:
        """The years 2020 to 2025 on the server: all fetched on 2026-06-29."""
        config = _config(tmp_path)
        for year in (2020, 2023, 2025):
            _fetched(config, year, "2026-06-29T05:33:34.535976+00:00")
            assert _year_is_cached(year, config)

    def test_the_current_year_is_never_kept(self, tmp_path: Path) -> None:
        config = _config(tmp_path)
        _fetched(config, THIS_YEAR, f"{THIS_YEAR + 1}-06-01T00:00:00+00:00")
        assert not _year_is_cached(THIS_YEAR, config)
        assert not _year_is_cached(2026, config, now=_at("2026-12-21T04:00"))


class TestEachYearCostsExactlyOneFurtherFetch:
    """What ACLED's service sees around a turn of the year. A run before
    the day ACLED has delivered all of December must not fetch the year:
    that fetch would not hold December either, and the year would be
    fetched again later."""

    def _fetches(self, tmp_path: Path, runs: list[str]) -> list[str]:
        """Play the runs in order; return those that fetch 2026 again."""
        config = _config(tmp_path)
        _fetched(config, 2026, "2026-12-21T04:00:00+00:00")
        fetched_on = []
        for run in runs:
            if not _year_is_cached(2026, config, now=_at(run)):
                fetched_on.append(run)
                _fetched(config, 2026, run + "+00:00")
        return fetched_on

    @pytest.mark.parametrize("run", [
        "2027-01-01T00:00", "2027-01-02T09:00", "2027-01-10T04:00",
        "2027-01-14T04:00", "2027-01-19T23:59",
    ])
    def test_a_run_before_the_day_keeps_the_year(
        self, tmp_path: Path, run: str,
    ) -> None:
        assert self._fetches(tmp_path, [run]) == []

    @pytest.mark.parametrize("run", [
        "2027-01-20T00:00",   # the first moment of the day
        "2027-01-20T22:00",   # "the 21st, 00:00" kept two hours east of UTC
        "2027-01-21T00:00", "2027-01-21T04:00",
    ])
    def test_a_run_from_20_january_fetches_it(
        self, tmp_path: Path, run: str,
    ) -> None:
        assert self._fetches(tmp_path, [run]) == [run]

    def test_runs_by_hand_in_january_do_not_add_fetches(
        self, tmp_path: Path,
    ) -> None:
        runs = [
            "2027-01-02T09:00", "2027-01-05T09:00", "2027-01-10T09:00",
            "2027-01-14T09:00", "2027-01-21T04:00", "2027-01-25T09:00",
            "2027-02-21T04:00", "2027-03-21T04:00", "2028-01-21T04:00",
        ]
        assert self._fetches(tmp_path, runs) == ["2027-01-21T04:00"]

    def test_a_schedule_on_another_day_fetches_it_once_a_month_later(
        self, tmp_path: Path,
    ) -> None:
        runs = ["2027-01-10T04:00", "2027-02-10T04:00", "2027-03-10T04:00"]
        assert self._fetches(tmp_path, runs) == ["2027-02-10T04:00"]

    def test_a_first_run_long_after_the_year_changed_fetches_it(
        self, tmp_path: Path,
    ) -> None:
        assert self._fetches(tmp_path, ["2027-06-01T04:00"]) == ["2027-06-01T04:00"]


class TestWhichLedgerEntryCounts:
    """The time of the fetch that produced the snapshot, nothing later."""

    def test_a_later_cached_entry_does_not_make_the_year_fetched(
        self, tmp_path: Path,
    ) -> None:
        config = _config(tmp_path)
        _fetched(config, 2024, "2024-12-21T04:00:00+00:00")
        _entry(config, version="2024_2024", outcome="cached",
               timestamp="2025-02-21T04:00:00+00:00")
        assert not _year_is_cached(2024, config)

    def test_a_later_failed_fetch_does_not_either(self, tmp_path: Path) -> None:
        config = _config(tmp_path)
        _fetched(config, 2024, "2024-12-21T04:00:00+00:00")
        first = json.loads(config.ledger_path.read_text().splitlines()[-1])
        # The same digest as the snapshot: only the outcome tells it apart.
        _entry(config, version="2024_2024", outcome="failed",
               content_digest=first["content_digest"],
               timestamp="2025-01-21T04:00:00+00:00")
        assert not _year_is_cached(2024, config)

    def test_a_later_fetch_that_found_nothing_new_does(
        self, tmp_path: Path,
    ) -> None:
        config = _config(tmp_path)
        _fetched(config, 2024, "2024-12-21T04:00:00+00:00")
        first = json.loads(config.ledger_path.read_text().splitlines()[-1])
        _entry(config, version="2024_2024", outcome="unchanged",
               content_digest=first["content_digest"],
               timestamp="2025-01-21T04:00:00+00:00")
        assert _year_is_cached(2024, config)

    def test_another_years_entry_is_not_read(self, tmp_path: Path) -> None:
        config = _config(tmp_path)
        _fetched(config, 2024, "2024-12-21T04:00:00+00:00")
        _fetched(config, 2023, "2026-06-29T05:00:00+00:00")
        assert not _year_is_cached(2024, config)
        assert _year_is_cached(2023, config)


class TestALedgerThatDoesNotSayWhen:
    @pytest.mark.parametrize("when", [None, "yesterday", "2025-01-21T04:00:00"])
    def test_the_year_is_kept_and_a_warning_says_why(
        self, tmp_path: Path, when: str | None,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Not fetched again: fetching every such year is the load ACLED
        asked us to stop. A time without a zone is not a moment."""
        config = _config(tmp_path)
        _fetched(config, 2024, when)
        with caplog.at_level(logging.WARNING):
            assert _year_is_cached(2024, config)
        assert "does not say when it was fetched" in caplog.text

    def test_the_time_is_read_from_the_fetchs_own_entry(
        self, tmp_path: Path,
    ) -> None:
        config = _config(tmp_path)
        _fetched(config, 2024, "2025-01-21T04:00:00+00:00")
        assert last_fetch_time_for_version(
            config.ledger_path, "2024_2024",
        ) == datetime.datetime(2025, 1, 21, 4, tzinfo=datetime.UTC)
        assert last_fetch_time_for_version(config.ledger_path, "2019_2019") is None


class TestTheRunAfterTheYearChanged:
    """What ACLED's service sees: one data request per year fetched here
    (three events fit on one page), and one for the token."""

    def _run(self, config: AcledConfig) -> list[str]:
        """Run the harvest; return the year of each data request."""
        responses = [_mock_token_response()]
        for _ in range(config.end_year - config.start_year + 1):
            data = MagicMock()
            data.json.return_value = _make_acled_response(_make_acled_events(3))
            data.raise_for_status = MagicMock()
            responses.append(data)
        with (
            patch(
                "datafactory_http.retry.requests.request", side_effect=responses,
            ) as request,
            patch.dict("os.environ", {
                "ACLED_USERNAME": "testuser", "ACLED_PASSWORD": "testpass",
            }),
            patch("datafactory_harvester.sources.acled.time.sleep"),
            at_mid_year(),
        ):
            fetch_acled(config)
        asked = []
        for call in request.call_args_list[1:]:
            params = call.kwargs.get("params") or {}
            asked.append(str(params.get("event_date", ""))[:4])
        return asked

    def test_the_previous_year_is_fetched_once_more_and_older_years_are_not(
        self, tmp_path: Path,
    ) -> None:
        config = _config(tmp_path, start_year=LAST_YEAR - 1, end_year=THIS_YEAR)
        _fetched(config, LAST_YEAR - 1, f"{THIS_YEAR}-06-29T05:00:00+00:00")
        _fetched(config, LAST_YEAR, f"{LAST_YEAR}-12-21T04:00:00+00:00")
        assert self._run(config) == [str(LAST_YEAR), str(THIS_YEAR)]

    def test_the_run_after_that_fetches_the_current_year_only(
        self, tmp_path: Path,
    ) -> None:
        config = _config(tmp_path, start_year=LAST_YEAR - 1, end_year=THIS_YEAR)
        _fetched(config, LAST_YEAR - 1, f"{THIS_YEAR}-06-29T05:00:00+00:00")
        _fetched(config, LAST_YEAR, f"{THIS_YEAR}-01-21T04:00:00+00:00")
        assert self._run(config) == [str(THIS_YEAR)]

    def test_the_harvests_own_ledger_entry_ends_the_exception(
        self, tmp_path: Path,
    ) -> None:
        """Nothing written by hand: the first run fetches the year and
        records it; the second run reads that record and leaves it."""
        config = _config(tmp_path, start_year=LAST_YEAR, end_year=THIS_YEAR)
        _fetched(config, LAST_YEAR, f"{LAST_YEAR}-12-21T04:00:00+00:00")
        assert self._run(config) == [str(LAST_YEAR), str(THIS_YEAR)]
        assert self._run(config) == [str(THIS_YEAR)]
