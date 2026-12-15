"""The check of the events' own countries against the source's own
country field (ADR-058 clause 7, story 1b of #775), and its place in the
monthly run.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import verify_event_countries as ver  # noqa: E402


def _world(share_abroad: float, n_countries: int = 40) -> dict:
    """Each source country has 1,000 events, a share of them next door."""
    counts: dict[tuple[str, int], int] = {}
    for c in range(n_countries):
        abroad = round(1000 * share_abroad)
        counts[(f"country {c}", 100 + c)] = 1000 - abroad
        if abroad:
            counts[(f"country {c}", 100 + (c + 1) % n_countries)] = abroad
    return counts


class TestTheJudgement:
    def test_three_percent_abroad_passes_a_six_percent_bound(self) -> None:
        failures, stats = ver.judge(_world(0.03), max_disagreement=0.06)
        assert failures == []
        assert stats["disagreement"] == pytest.approx(0.03)

    def test_the_label_of_the_cell_fails_the_same_bound(self) -> None:
        # 9% abroad is what the cell-label rule measured on UCDP.
        failures, _ = ver.judge(_world(0.09), max_disagreement=0.06)
        assert len(failures) == 1
        assert "another GAUL country" in failures[0]

    def test_everything_in_one_country_fails_although_it_agrees_with_itself(
        self,
    ) -> None:
        counts = {(f"country {c}", 100): 1000 for c in range(40)}
        failures, stats = ver.judge(counts, max_disagreement=0.06)
        assert stats["disagreement"] == 0.0
        assert any("GAUL countries between them" in f for f in failures)

    def test_no_units_at_all_fails_although_it_agrees_with_itself(self) -> None:
        counts = {(f"country {c}", ver.NO_UNIT): 1000 for c in range(40)}
        failures, stats = ver.judge(counts, max_disagreement=0.06)
        assert stats["disagreement"] == 0.0
        assert any("have no unit; the bound" in f for f in failures)
        assert any("no unit at all" in f for f in failures)

    def test_one_source_country_wholly_without_units_fails(self) -> None:
        counts = _world(0.0)
        del counts[("country 7", 107)]
        counts[("country 7", ver.NO_UNIT)] = 25
        failures, _ = ver.judge(counts, max_disagreement=0.06,
                                max_without_unit=0.5)
        assert len(failures) == 1
        assert failures[0].startswith(
            "most events of ['country 7'] have no unit at all. ",
        )

    def test_a_source_country_with_a_handful_of_events_is_not_judged(self) -> None:
        counts = _world(0.0)
        counts[("an island", ver.NO_UNIT)] = ver.MIN_EVENTS_TO_JUDGE - 1
        failures, stats = ver.judge(counts, max_disagreement=0.06)
        assert failures == []
        assert stats["judged_source_countries"] == 40

    def test_no_events_fails(self) -> None:
        failures, _ = ver.judge({}, max_disagreement=0.06)
        assert failures == ["there are no events"]

    def test_a_tie_for_home_goes_to_the_lower_code(self) -> None:
        counts = {("a", 7): 50, ("a", 3): 50}
        _, stats = ver.judge(counts, max_disagreement=1.0)
        assert stats["home"] == {"a": 3}
        assert stats["disagreement"] == 0.5

    def test_twenty_events_are_enough_to_judge_a_source_country(self) -> None:
        counts = _world(0.0)
        counts[("an island", ver.NO_UNIT)] = ver.MIN_EVENTS_TO_JUDGE
        failures, _ = ver.judge(counts, max_disagreement=0.06)
        assert len(failures) == 1
        assert failures[0].startswith(
            "most events of ['an island'] have no unit at all. ",
        )
        assert ver.MIN_EVENTS_TO_JUDGE == 20

    def test_no_unit_can_be_a_home_and_then_it_fails(self) -> None:
        counts = _world(0.0)
        counts[("country 7", 107)] = 400
        counts[("country 7", ver.NO_UNIT)] = 600
        failures, stats = ver.judge(counts, max_disagreement=0.06,
                                    max_without_unit=0.5)
        assert stats["home"]["country 7"] == ver.NO_UNIT
        assert len(failures) == 1
        assert failures[0].startswith(
            "most events of ['country 7'] have no unit at all. ",
        )

    def test_an_event_without_a_unit_counts_as_outside_its_home(self) -> None:
        counts = _world(0.0)
        counts[("country 0", ver.NO_UNIT)] = 200
        _, stats = ver.judge(counts, max_disagreement=1.0)
        assert stats["disagreement"] == pytest.approx(200 / 40_200)

    def test_a_small_source_country_still_counts_toward_the_share(self) -> None:
        counts = {("large", 1): 90, ("small", 2): 5, ("small", 3): 5}
        _, stats = ver.judge(counts, max_disagreement=1.0)
        assert stats["judged_source_countries"] == 1
        assert stats["disagreement"] == pytest.approx(0.05)

    def test_the_bound_on_events_without_a_unit(self) -> None:
        within = _world(0.0)
        within[("country 0", ver.NO_UNIT)] = 160      # 0.40% of 40,160
        beyond = _world(0.0)
        beyond[("country 0", ver.NO_UNIT)] = 240      # 0.60% of 40,240
        assert ver.judge(within, max_disagreement=0.06)[0] == []
        failures, _ = ver.judge(beyond, max_disagreement=0.06)
        assert len(failures) == 1 and "have no unit; the bound" in failures[0]
        assert ver.judge(within, max_disagreement=0.06,
                         max_without_unit=0.003)[0] != []

    def test_nineteen_in_twenty_source_countries_need_a_home_of_their_own(
        self,
    ) -> None:
        def shared(n_sharing: int) -> dict:
            counts = _world(0.0)
            for c in range(1, n_sharing + 1):
                del counts[(f"country {c}", 100 + c)]
                counts[(f"country {c}", 100)] = 1000
            return counts

        # 38 of 40 distinct homes is 95%: enough. 37 of 40 is not.
        assert ver.judge(shared(2), max_disagreement=0.06)[0] == []
        failures, _ = ver.judge(shared(3), max_disagreement=0.06)
        assert any("GAUL countries between them" in f for f in failures)


def _with_oceans(counts: dict) -> dict:
    """The server's ACLED data of 2026-12-15, in kind: areas at sea whose
    events mostly have no unit, and a few on a coast (#828)."""
    out = dict(counts)
    out[("Pacific Ocean", ver.NO_UNIT)] = 1028
    out[("Pacific Ocean", 100)] = 217
    out[("Indian Ocean", ver.NO_UNIT)] = 791
    out[("Indian Ocean", 101)] = 208
    return out


OCEANS = frozenset({"Pacific Ocean", "Indian Ocean"})


class TestAreasAtSea:
    """A source's country field can name areas that are not countries.
    Their events lie in no GAUL unit, and that is right."""

    def test_unnamed_they_stop_the_run_and_the_message_says_what_to_check(
        self,
    ) -> None:
        failures, _ = ver.judge(
            _with_oceans(_world(0.01)), max_disagreement=0.06,
            max_without_unit=1.0,
        )
        assert len(failures) == 1
        assert "['Indian Ocean', 'Pacific Ocean'] have no unit at all" in failures[0]
        assert "--areas-at-sea" in failures[0]

    def test_named_they_are_not_judged(self) -> None:
        failures, stats = ver.judge(
            _with_oceans(_world(0.01)), max_disagreement=0.06,
            areas_at_sea=OCEANS,
        )
        assert failures == []
        assert stats["at_sea"] == {
            "Indian Ocean": (999, 791), "Pacific Ocean": (1245, 1028),
        }

    def test_their_events_count_in_no_share(self) -> None:
        # The same numbers as the world without them: not in the events,
        # not without a unit, not outside a home, not among the homes.
        _, plain = ver.judge(_world(0.01), max_disagreement=0.06)
        _, stats = ver.judge(
            _with_oceans(_world(0.01)), max_disagreement=0.06,
            areas_at_sea=OCEANS,
        )
        for key in ("events", "disagreement", "without_unit",
                    "judged_source_countries", "distinct_homes"):
            assert stats[key] == plain[key], key
        assert stats["without_unit"] == 0

    def test_many_events_at_sea_do_not_reach_the_bound_on_events_without_a_unit(
        self,
    ) -> None:
        counts = _world(0.0)                      # 40,000 events
        counts[("Pacific Ocean", ver.NO_UNIT)] = 5000
        assert ver.judge(
            counts, max_disagreement=0.06, areas_at_sea=OCEANS,
        )[0] == []
        failures, _ = ver.judge(counts, max_disagreement=0.06)
        assert len(failures) == 2                 # no home, and over the bound

    def test_only_the_named_areas_are_set_aside(self) -> None:
        counts = _with_oceans(_world(0.01))
        counts[("Red Sea", ver.NO_UNIT)] = 300
        failures, _ = ver.judge(
            counts, max_disagreement=0.06, max_without_unit=1.0,
            areas_at_sea=OCEANS,
        )
        assert len(failures) == 1 and "['Red Sea'] have no unit" in failures[0]

    def test_a_country_cannot_be_named_as_an_area_at_sea(self) -> None:
        # The list must not become a way to stop the check from looking at
        # a country: "country 3" has all its events in a GAUL unit.
        failures, _ = ver.judge(
            _world(0.01), max_disagreement=0.06,
            areas_at_sea=frozenset({"country 3"}),
        )
        assert failures == [
            "['country 3'] are named as areas at sea, but most of their "
            "events lie in a GAUL unit",
        ]

    def test_half_at_sea_is_at_sea(self) -> None:
        counts = _world(0.0)
        counts[("Pacific Ocean", ver.NO_UNIT)] = 50
        counts[("Pacific Ocean", 100)] = 50
        assert ver.judge(
            counts, max_disagreement=0.06, areas_at_sea=OCEANS,
        )[0] == []

    def test_a_named_area_with_a_handful_of_events_is_not_judged_either(
        self,
    ) -> None:
        counts = _world(0.0)
        counts[("Pacific Ocean", 100)] = 19
        assert ver.judge(
            counts, max_disagreement=0.06, areas_at_sea=OCEANS,
        )[0] == []


def _write_viewpoint(path: Path, rows: list[tuple[int, str | None, int]]) -> Path:
    pq.write_table(pa.table({
        "id": [r[0] for r in rows],
        "country": [r[1] for r in rows],
        "unit_gaul0_code": pa.array([r[2] for r in rows], type=pa.int32()),
        "best": [1] * len(rows),
    }), path)
    return path


def _events(share_abroad: float, n_countries: int = 30) -> list[tuple]:
    rows, event = [], 0
    for c in range(n_countries):
        for k in range(100):
            abroad = k < round(100 * share_abroad)
            unit = 100 + ((c + 1) % n_countries if abroad else c)
            rows.append((event, f"country {c}", unit))
            event += 1
    return rows


class TestOnAViewpoint:
    def test_it_passes_events_that_lie_where_the_source_says(
        self, tmp_path: Path,
    ) -> None:
        path = _write_viewpoint(tmp_path / "vp.parquet", _events(0.03))
        assert ver.main(["--viewpoint", str(path), "--max-disagreement", "0.06"]) == 0

    def test_it_fails_when_the_bound_is_exceeded(self, tmp_path: Path) -> None:
        path = _write_viewpoint(tmp_path / "vp.parquet", _events(0.09))
        assert ver.main(["--viewpoint", str(path), "--max-disagreement", "0.06"]) == 1

    def test_an_event_counts_once_however_many_rows_it_has(
        self, tmp_path: Path,
    ) -> None:
        rows = _events(0.03)
        # the events that lie abroad are spread over 50 rows each; counted
        # by row they would be most of the file
        spread = [r for r in rows if r[2] != 100 + int(r[1].split()[1])]
        rows += [r for r in spread for _ in range(49)]
        path = _write_viewpoint(tmp_path / "vp.parquet", rows)
        assert ver.main(["--viewpoint", str(path), "--max-disagreement", "0.06"]) == 0

    def test_it_fails_an_event_with_rows_in_two_countries(
        self, tmp_path: Path,
    ) -> None:
        rows = _events(0.0)
        rows.append((rows[0][0], rows[0][1], 999))
        path = _write_viewpoint(tmp_path / "vp.parquet", rows)
        assert ver.main(["--viewpoint", str(path), "--max-disagreement", "0.06"]) == 1

    def test_it_fails_events_without_a_source_country(self, tmp_path: Path) -> None:
        rows = _events(0.0)
        rows.append((10**6, None, 100))
        path = _write_viewpoint(tmp_path / "vp.parquet", rows)
        assert ver.main(["--viewpoint", str(path), "--max-disagreement", "0.06"]) == 1

    def test_the_id_column_can_be_named(self, tmp_path: Path) -> None:
        table = pq.read_table(_write_viewpoint(tmp_path / "vp.parquet", _events(0.0)))
        table = table.rename_columns(
            ["event_id_cnty" if n == "id" else n for n in table.column_names],
        )
        pq.write_table(table, tmp_path / "acled.parquet")
        assert ver.main(["--viewpoint", str(tmp_path / "acled.parquet"),
                         "--id-field", "event_id_cnty",
                         "--max-disagreement", "0.06"]) == 0

    def test_a_failed_drill_stops_a_real_check(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        path = _write_viewpoint(tmp_path / "vp.parquet", _events(0.0))
        monkeypatch.setattr(ver, "_self_test", lambda: 1)
        assert ver.main(["--viewpoint", str(path), "--max-disagreement", "0.06"]) == 1

    def test_the_drill_passes(self) -> None:
        assert ver.main(["--self-test"]) == 0


    def test_it_fails_a_row_without_a_code(self, tmp_path: Path) -> None:
        rows = _events(0.0)
        path = tmp_path / "vp.parquet"
        pq.write_table(pa.table({
            "id": [r[0] for r in rows] + [rows[0][0]],
            "country": [r[1] for r in rows] + [rows[0][1]],
            "unit_gaul0_code": pa.array(
                [r[2] for r in rows] + [None], type=pa.int32()),
        }), path)
        assert ver.main(["--viewpoint", str(path), "--max-disagreement", "0.06"]) == 1

    def test_the_areas_at_sea_can_be_named(self, tmp_path: Path) -> None:
        rows = _events(0.0)                     # 3,000 events
        rows += [(10**6 + k, "Pacific Ocean", ver.NO_UNIT) for k in range(40)]
        path = _write_viewpoint(tmp_path / "vp.parquet", rows)
        check = ["--viewpoint", str(path), "--max-disagreement", "0.06"]
        assert ver.main(check) == 1
        assert ver.main([*check, "--areas-at-sea", "Pacific Ocean"]) == 0
        assert ver.main(
            [*check, "--areas-at-sea", "Atlantic Ocean", "Pacific Ocean"],
        ) == 0
        assert ver.main([*check, "--areas-at-sea", "Atlantic Ocean"]) == 1

    def test_the_bound_on_events_without_a_unit_can_be_set(
        self, tmp_path: Path,
    ) -> None:
        rows = _events(0.0)                     # 3,000 events
        rows += [(10**6 + k, "country 0", ver.NO_UNIT) for k in range(6)]
        path = _write_viewpoint(tmp_path / "vp.parquet", rows)
        check = ["--viewpoint", str(path), "--max-disagreement", "0.06"]
        assert ver.main(check) == 0             # 0.2%, under the default
        assert ver.main([*check, "--max-without-unit", "0.001"]) == 1


def _commands(script: Path) -> list[str]:
    """The commands of a shell script: comment lines dropped, lines that
    end in a backslash joined, runs of spaces collapsed."""
    lines = [
        line for line in script.read_text().splitlines()
        if not line.lstrip().startswith("#")
    ]
    joined = "\n".join(lines).replace("\\\n", " ")
    return [" ".join(line.split()) for line in joined.splitlines() if line.strip()]


class TestTheMonthlyRun:
    """Where the checks sit in the run, and with which arguments. A check
    that is not run, or run on the wrong file, protects nothing."""

    def test_the_run_stops_at_the_first_failing_command(self) -> None:
        commands = _commands(REPO / "scripts" / "refresh_pipeline.sh")
        assert "set -euo pipefail" in commands

    def test_ucdp_units_are_made_checked_used_and_compared_in_that_order(
        self,
    ) -> None:
        commands = _commands(REPO / "scripts" / "refresh_pipeline.sh")
        assert 'UCDP_EVENT_UNITS="data/crosswalks/event_units_ucdp.parquet"' in commands
        assert 'UCDP_MAX_COUNTRY_DISAGREEMENT="0.06"' in commands
        assert 'UCDP_MAX_WITHOUT_UNIT="0.001"' in commands
        # the same supplement the cell labels are generated with
        labels = next(c for c in commands if "generate_area_majority_gaul.py" in c)
        supplement = labels.split("--supplement ")[1].split()[0]
        assert f'GAUL_SUPPLEMENT="{supplement}"' in commands

        wanted = [
            "uv run python scripts/consolidate_ucdp.py",
            "uv run python scripts/generate_event_units.py "
            "--store data/consolidated/ucdp_store.parquet "
            '--out "$UCDP_EVENT_UNITS" --supplement "$GAUL_SUPPLEMENT"',
            "uv run python scripts/verify_event_units.py "
            '--units "$UCDP_EVENT_UNITS" --supplement "$GAUL_SUPPLEMENT"',
            'uv run python scripts/build_viewpoint.py --profile "$VIEWPOINT_PROFILE" '
            '--event-units "$UCDP_EVENT_UNITS"',
            "uv run python scripts/verify_event_countries.py "
            '--viewpoint "$VIEWPOINT_PARQUET" --id-field id '
            '--max-disagreement "$UCDP_MAX_COUNTRY_DISAGREEMENT" '
            '--max-without-unit "$UCDP_MAX_WITHOUT_UNIT"',
            'uv run python scripts/compile_grid.py --source "$VIEWPOINT_PARQUET" '
            "--unit-table",
        ]
        positions = [commands.index(command) for command in wanted]
        assert positions == sorted(positions)

    def test_the_ucdp_store_the_table_is_made_from_is_the_one_built_on(
        self,
    ) -> None:
        # build_viewpoint.py is not told a store, so it takes its default.
        sys.path.insert(0, str(REPO / "scripts"))
        text = (REPO / "scripts" / "build_viewpoint.py").read_text()
        assert 'default=Path("data/consolidated/ucdp_store.parquet")' in text


class _Recorder:
    """Stands in for a script's ``main``: records its arguments."""

    def __init__(self, calls: list, name: str, exit_code: int = 0) -> None:
        self.calls, self.name, self.exit_code = calls, name, exit_code

    def __call__(self, argv: list[str]) -> int:
        self.calls.append((self.name, argv))
        return self.exit_code


class TestTheAcledStep:
    """``build_viewpoint_with_units`` in run_acled_pipeline.py."""

    @pytest.fixture
    def step(self, monkeypatch: pytest.MonkeyPatch):
        import generate_event_units
        import run_acled_pipeline
        import verify_event_units

        from datafactory_viewpoint.builders import acled_v1

        calls: list = []
        exit_codes = {"generate": 0, "verify_units": 0, "verify_countries": 0}

        def patch() -> None:
            monkeypatch.setattr(generate_event_units, "main",
                                _Recorder(calls, "generate", exit_codes["generate"]))
            monkeypatch.setattr(verify_event_units, "main",
                                _Recorder(calls, "verify_units",
                                          exit_codes["verify_units"]))
            monkeypatch.setattr(ver, "main",
                                _Recorder(calls, "verify_countries",
                                          exit_codes["verify_countries"]))

        class _Result:
            n_events_output = 7

        def build(config):
            calls.append(("build", config))
            return _Result()

        monkeypatch.setattr(acled_v1, "build_acled_v1", build)

        def run() -> int:
            patch()
            return run_acled_pipeline.build_viewpoint_with_units(
                Path("store.parquet"), Path("viewpoint.parquet"),
                Path("units.parquet"), Path("supplement.geojson"),
            )

        return run, calls, exit_codes, run_acled_pipeline

    def test_the_table_is_made_checked_used_and_compared_in_that_order(
        self, step,
    ) -> None:
        run, calls, _, pipeline = step

        assert run() == 7

        assert [name for name, _ in calls] == [
            "generate", "verify_units", "build", "verify_countries",
        ]
        assert calls[0][1] == ["--store", "store.parquet", "--out", "units.parquet",
                               "--supplement", "supplement.geojson"]
        assert calls[1][1] == ["--units", "units.parquet",
                               "--supplement", "supplement.geojson"]
        config = calls[2][1]
        assert config.consolidated_path == Path("store.parquet")
        assert config.output_path == Path("viewpoint.parquet")
        assert config.event_units_path == Path("units.parquet")
        assert calls[3][1] == [
            "--viewpoint", "viewpoint.parquet", "--id-field", "event_id_cnty",
            "--max-disagreement", "0.04", "--max-without-unit", "0.003",
            "--areas-at-sea", "Atlantic Ocean", "Indian Ocean",
            "Mediterranean Sea", "Pacific Ocean",
        ]
        assert pipeline.ACLED_MAX_COUNTRY_DISAGREEMENT == 0.04
        assert pipeline.ACLED_MAX_WITHOUT_UNIT == 0.003
        # ACLED's areas at sea, as the server's data of 2026-12-15 has them
        # (#828). The check does not judge them.
        assert pipeline.ACLED_AREAS_AT_SEA == (
            "Atlantic Ocean", "Indian Ocean", "Mediterranean Sea",
            "Pacific Ocean",
        )

    @pytest.mark.parametrize(("failing", "reached"), [
        ("generate", ["generate"]),
        ("verify_units", ["generate", "verify_units"]),
        ("verify_countries",
         ["generate", "verify_units", "build", "verify_countries"]),
    ])
    def test_a_failed_check_stops_the_step(
        self, step, failing: str, reached: list[str],
    ) -> None:
        run, calls, exit_codes, _ = step
        exit_codes[failing] = 1

        with pytest.raises(RuntimeError, match="failed"):
            run()

        assert [name for name, _ in calls] == reached
