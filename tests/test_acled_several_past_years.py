"""ACLED: a run about to fetch more than one past year stops and asks (#817).

Without the ledger that says a year was fetched, or without its snapshot,
every year counts as never fetched, and one run fetches them all: several
hundred requests. ACLED asked us in May 2026 not to do that on every run.
A lost file must not do it by itself.
"""

from __future__ import annotations

import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from test_acled_harvester import (
    _make_acled_events,
    _make_acled_response,
    _mock_token_response,
)
from test_acled_year_change import MID_YEAR, _config, _fetched, at_mid_year

from datafactory_harvester.sources.acled import (
    SEVERAL_PAST_YEARS_OPTION,
    SEVERAL_PAST_YEARS_VARIABLE,
    _refuse_several_past_years,
    fetch_acled,
)

THIS_YEAR = datetime.datetime.now(tz=datetime.UTC).year
ENV = {"ACLED_USERNAME": "testuser", "ACLED_PASSWORD": "testpass"}


def _answers(n_years: int) -> list[MagicMock]:
    responses = [_mock_token_response()]
    for _ in range(n_years):
        data = MagicMock()
        data.json.return_value = _make_acled_response(_make_acled_events(3))
        data.raise_for_status = MagicMock()
        responses.append(data)
    return responses


REQUEST = "datafactory_http.retry.requests.request"


class TestARunThatWouldFetchSeveralPastYears:
    def test_it_stops_before_any_request(self, tmp_path: Path) -> None:
        """An empty ledger: a new machine, or a ledger that was lost."""
        config = _config(tmp_path, start_year=THIS_YEAR - 3, end_year=THIS_YEAR)
        with (
            patch(REQUEST) as request,
            patch.dict("os.environ", ENV),
            at_mid_year(),
            pytest.raises(ValueError, match="past years of ACLED") as refused,
        ):
            fetch_acled(config)
        assert request.call_count == 0
        message = str(refused.value)
        years = ", ".join(str(THIS_YEAR - n) for n in (3, 2, 1))
        assert f"3 past years of ACLED besides the current one: {years}." in message
        assert "Nothing was requested" in message
        assert "write to ACLED first" in message

    def test_the_message_gives_the_command_and_the_monthly_scripts_variable(
        self, tmp_path: Path,
    ) -> None:
        config = _config(tmp_path, start_year=THIS_YEAR - 2, end_year=THIS_YEAR)
        with (
            patch(REQUEST), patch.dict("os.environ", ENV), at_mid_year(),
            pytest.raises(ValueError) as refused,
        ):
            fetch_acled(config)
        message = str(refused.value)
        assert (
            f"uv run python scripts/harvest_acled.py {SEVERAL_PAST_YEARS_OPTION}"
            in message
        )
        assert f"{SEVERAL_PAST_YEARS_VARIABLE}=1" in message
        assert SEVERAL_PAST_YEARS_OPTION == "--several-past-years"
        assert SEVERAL_PAST_YEARS_VARIABLE == "ACLED_SEVERAL_PAST_YEARS"

    def test_it_stops_before_the_credentials_are_even_read(
        self, tmp_path: Path,
    ) -> None:
        config = _config(tmp_path, start_year=THIS_YEAR - 2, end_year=THIS_YEAR)
        with (
            patch(REQUEST) as request,
            patch.dict("os.environ", {}, clear=True),
            at_mid_year(),
            pytest.raises(ValueError, match="past years of ACLED"),
        ):
            fetch_acled(config)
        assert request.call_count == 0

    def test_nothing_is_written(self, tmp_path: Path) -> None:
        config = _config(tmp_path, start_year=THIS_YEAR - 2, end_year=THIS_YEAR)
        with (
            patch(REQUEST) as request,
            patch.dict("os.environ", ENV),
            at_mid_year(),
            pytest.raises(ValueError, match="past years of ACLED"),
        ):
            fetch_acled(config)
        assert request.call_count == 0
        assert not config.ledger_path.exists()
        assert not list(tmp_path.rglob("*.parquet"))

    def test_a_ledger_that_exists_is_left_as_it_was(self, tmp_path: Path) -> None:
        """No "failed" entry for a run that never started: a later run
        must not read one."""
        config = _config(tmp_path, start_year=THIS_YEAR - 3, end_year=THIS_YEAR)
        _fetched(config, THIS_YEAR - 3, f"{THIS_YEAR}-06-01T05:00:00+00:00")
        before = config.ledger_path.read_bytes()
        with (
            patch(REQUEST), patch.dict("os.environ", ENV), at_mid_year(),
            pytest.raises(ValueError, match="2 past years of ACLED"),
        ):
            fetch_acled(config)
        assert config.ledger_path.read_bytes() == before

    def test_a_ledger_lost_beside_its_snapshots_is_such_a_run(
        self, tmp_path: Path,
    ) -> None:
        config = _config(tmp_path, start_year=THIS_YEAR - 2, end_year=THIS_YEAR)
        for year in (THIS_YEAR - 2, THIS_YEAR - 1):
            _fetched(config, year, f"{THIS_YEAR}-06-01T05:00:00+00:00")
        config.ledger_path.unlink()
        with (
            patch(REQUEST) as request,
            patch.dict("os.environ", ENV),
            at_mid_year(),
            pytest.raises(ValueError, match="2 past years of ACLED"),
        ):
            fetch_acled(config)
        assert request.call_count == 0

    def test_the_years_are_listed_one_by_one_not_as_a_span(
        self, tmp_path: Path,
    ) -> None:
        """The year due its one further fetch beside one damaged year:
        two years, which "A to B" would make look like more."""
        config = _config(tmp_path, start_year=THIS_YEAR - 5, end_year=THIS_YEAR)
        for year in range(THIS_YEAR - 5, THIS_YEAR - 1):
            _fetched(config, year, f"{THIS_YEAR}-06-01T05:00:00+00:00")
        _fetched(config, THIS_YEAR - 1, f"{THIS_YEAR - 1}-12-21T04:00:00+00:00")
        (config.data_dir / f"acled_{THIS_YEAR - 4}_{THIS_YEAR - 4}.parquet").unlink()
        with (
            patch(REQUEST) as request,
            patch.dict("os.environ", ENV),
            at_mid_year(),
            pytest.raises(ValueError) as refused,
        ):
            fetch_acled(config)
        assert request.call_count == 0
        assert (
            f"2 past years of ACLED besides the current one: "
            f"{THIS_YEAR - 4}, {THIS_YEAR - 1}." in str(refused.value)
        )
        assert "and once after the year has ended" in str(refused.value)


class TestTheOptionAndForce:
    @pytest.mark.parametrize("option", ["several_past_years", "force_refresh"])
    def test_with_either_the_years_are_fetched(
        self, tmp_path: Path, option: str,
    ) -> None:
        config = _config(tmp_path, start_year=THIS_YEAR - 2, end_year=THIS_YEAR)
        with (
            patch(REQUEST, side_effect=_answers(3)) as request,
            patch.dict("os.environ", ENV),
            patch("datafactory_harvester.sources.acled.time.sleep"),
            at_mid_year(),
        ):
            fetch_acled(config, **{option: True})
        assert request.call_count == 4  # the token and three years
        for year in range(THIS_YEAR - 2, THIS_YEAR + 1):
            assert (config.data_dir / f"acled_{year}_{year}.parquet").exists()


class TestTheNormalRunsNeedNoOption:
    def _years_asked(self, config) -> int:
        n = config.end_year - config.start_year + 1
        with (
            patch(REQUEST, side_effect=_answers(n)) as request,
            patch.dict("os.environ", ENV),
            patch("datafactory_harvester.sources.acled.time.sleep"),
            at_mid_year(),
        ):
            fetch_acled(config)
        return request.call_count - 1

    def test_the_current_year_alone(self, tmp_path: Path) -> None:
        config = _config(tmp_path, start_year=THIS_YEAR - 2, end_year=THIS_YEAR)
        for year in (THIS_YEAR - 2, THIS_YEAR - 1):
            _fetched(config, year, f"{THIS_YEAR}-06-01T05:00:00+00:00")
        assert self._years_asked(config) == 1

    def test_the_current_year_and_the_year_just_ended(self, tmp_path: Path) -> None:
        """The one further fetch of a year after it ended (#814)."""
        config = _config(tmp_path, start_year=THIS_YEAR - 2, end_year=THIS_YEAR)
        _fetched(config, THIS_YEAR - 2, f"{THIS_YEAR}-06-01T05:00:00+00:00")
        _fetched(config, THIS_YEAR - 1, f"{THIS_YEAR - 1}-12-21T04:00:00+00:00")
        assert self._years_asked(config) == 2

    def test_one_past_year_missing_is_still_fetched(self, tmp_path: Path) -> None:
        config = _config(tmp_path, start_year=THIS_YEAR - 2, end_year=THIS_YEAR)
        _fetched(config, THIS_YEAR - 2, f"{THIS_YEAR}-06-01T05:00:00+00:00")
        assert self._years_asked(config) == 2

    def test_the_run_reads_the_clock_once(self, tmp_path: Path) -> None:
        """Which years are kept and which are past are judged at one
        moment, so a run across midnight on 31 December cannot disagree
        with itself."""
        config = _config(tmp_path, start_year=THIS_YEAR - 1, end_year=THIS_YEAR)
        _fetched(config, THIS_YEAR - 1, f"{THIS_YEAR}-06-01T05:00:00+00:00")
        with (
            patch(REQUEST, side_effect=_answers(2)),
            patch.dict("os.environ", ENV),
            patch("datafactory_harvester.sources.acled.time.sleep"),
            patch(
                "datafactory_harvester.sources.acled._now", return_value=MID_YEAR,
            ) as clock,
        ):
            fetch_acled(config)
        assert clock.call_count == 1


class TestTheRuleItself:
    def test_the_current_year_and_later_do_not_count_as_past(
        self, tmp_path: Path,
    ) -> None:
        config = _config(tmp_path)
        _refuse_several_past_years([THIS_YEAR - 1, THIS_YEAR, THIS_YEAR + 1], config)

    def test_two_past_years_are_refused(self, tmp_path: Path) -> None:
        config = _config(tmp_path)
        with pytest.raises(ValueError, match="2 past years"):
            _refuse_several_past_years([THIS_YEAR - 5, THIS_YEAR - 1], config)

    def test_past_is_judged_at_the_moment_given(self, tmp_path: Path) -> None:
        config = _config(tmp_path)
        later = MID_YEAR.replace(year=THIS_YEAR + 2)
        with pytest.raises(ValueError, match="2 past years"):
            _refuse_several_past_years([THIS_YEAR, THIS_YEAR + 1], config, later)

    def test_nothing_to_fetch_is_fine(self, tmp_path: Path) -> None:
        _refuse_several_past_years([], _config(tmp_path))


class TestTheScriptsPassTheOptionOn:
    """The option exists to be typed by a person at the first harvest."""

    @staticmethod
    def _script(name: str):
        import importlib.util

        path = Path(__file__).resolve().parent.parent / "scripts" / f"{name}.py"
        spec = importlib.util.spec_from_file_location(f"{name}_under_test", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    @pytest.mark.parametrize(("argv", "expected"), [
        (["harvest_acled.py"], False),
        (["harvest_acled.py", "--several-past-years"], True),
    ])
    def test_harvest_acled_hands_it_to_the_harvest(
        self, argv: list[str], expected: bool,
    ) -> None:
        from datafactory_harvester.harvest_runner import HarvestResult

        module = self._script("harvest_acled")
        done = HarvestResult(source_name="ACLED", outcome="failed", elapsed=0.1,
                             error="stopped by the test")
        with (
            patch("sys.argv", argv),
            patch.object(module, "run_harvest", return_value=done) as run,
        ):
            module.main()
        assert run.call_args.kwargs["fetch_kwargs"]["several_past_years"] is expected

    def test_the_pipeline_script_knows_the_option(self) -> None:
        source = (
            Path(__file__).resolve().parent.parent / "scripts" / "run_acled_pipeline.py"
        ).read_text()
        assert '"--several-past-years"' in source
        assert "several_past_years=args.several_past_years" in source

    def test_the_monthly_script_turns_its_variable_into_the_option(self) -> None:
        source = (
            Path(__file__).resolve().parent.parent / "scripts" / "refresh_pipeline.sh"
        ).read_text()
        assert (
            "uv run python scripts/harvest_acled.py "
            "${ACLED_SEVERAL_PAST_YEARS:+--several-past-years}\n" in source
        )

    def test_a_refused_harvest_tells_the_operator_what_to_run_and_no_more(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """The whole script, nothing mocked but the service: on a machine
        with no ACLED files it exits 1, prints the command, and does not
        send the operator to a ledger entry that was never written."""
        monkeypatch.chdir(tmp_path)
        module = self._script("harvest_acled")
        with (
            patch("sys.argv", ["harvest_acled.py"]),
            patch(REQUEST) as request,
            patch.dict("os.environ", ENV),
            at_mid_year(),
        ):
            code = module.main()
        printed = capsys.readouterr().out
        assert code == 1
        assert request.call_count == 0
        assert "scripts/harvest_acled.py --several-past-years" in printed
        assert "ACLED_SEVERAL_PAST_YEARS=1" in printed
        assert "outcome: failed" not in printed
        assert not (tmp_path / "data").exists()
        assert not (tmp_path / "provenance").exists()
