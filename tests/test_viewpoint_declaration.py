"""What shaped a viewpoint travels with it, stage by stage, to assembly (#676).

The published store has to name the selection choices and the upstream
data behind its numbers (ADR-054 §2). Those facts exist where the
viewpoint is built and the export never saw them. They are now declared
inside the viewpoint parquet, copied by compilation into the provenance
beside the compiled grid, and carried by assembly into its own provenance,
where the export reads everything else.

Each class below is one hand-off. Publishing is the next story's; nothing
here changes what the store says.
"""

from __future__ import annotations

import functools
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from datafactory_compilation.compilation_config import (
    CompilationConfig,
    FeatureSpec,
)
from datafactory_compilation.grid_compilation import compile_grid
from datafactory_priogrid.grid_config import GridConfig
from datafactory_priogrid.temporal_config import TemporalConfig
from datafactory_provenance import (
    VIEWPOINT_DECLARATION_KEY,
    compute_file_digest,
)
from datafactory_viewpoint.builders.acled_v1 import (
    AcledViewpointConfig,
    build_acled_v1,
)
from datafactory_viewpoint.builders.ucdp_v1 import build_ucdp_v1
from datafactory_viewpoint.declaration import with_declaration
from datafactory_viewpoint.viewpoint_config import ViewpointConfig

_REPO = Path(__file__).resolve().parent.parent


def _declared(parquet: Path) -> dict | None:
    """The declaration a parquet carries, read the way compilation reads it."""
    raw = (pq.read_schema(parquet).metadata or {}).get(
        VIEWPOINT_DECLARATION_KEY,
    )
    return json.loads(raw) if raw is not None else None


# ── The declaration lives inside the file ──────────────────


class TestDeclarationInFile:

    def test_it_round_trips_through_a_parquet_file(self, tmp_path: Path) -> None:
        table = with_declaration(pa.table({"x": [1, 2]}), {"profile": "p"})
        pq.write_table(table, tmp_path / "v.parquet")
        assert _declared(tmp_path / "v.parquet") == {"profile": "p"}

    def test_existing_metadata_is_kept(self) -> None:
        table = pa.table({"x": [1]}).replace_schema_metadata({b"other": b"kept"})
        metadata = with_declaration(table, {"profile": "p"}).schema.metadata
        assert metadata[b"other"] == b"kept"

    def test_the_same_declaration_gives_the_same_bytes(self) -> None:
        # The file's digest identifies it to the next stage, so the order
        # in which a builder happened to list its fields must not move it.
        table = pa.table({"x": [1]})
        key = VIEWPOINT_DECLARATION_KEY
        one = with_declaration(table, {"a": 1, "b": 2}).schema.metadata[key]
        two = with_declaration(table, {"b": 2, "a": 1}).schema.metadata[key]
        assert one == two

    def test_a_file_no_viewpoint_built_carries_none(self, tmp_path: Path) -> None:
        pq.write_table(pa.table({"x": [1]}), tmp_path / "raw.parquet")
        assert _declared(tmp_path / "raw.parquet") is None


# ── UCDP: the viewpoint declares its choices and its releases ──


def _ucdp_event(
    event_id: int, source_type: str, source_version: str,
) -> dict:
    return {
        "id": event_id,
        "country_id": 200,
        "country": "Sudan",
        "latitude": 4.0,
        "longitude": 31.5,
        "date_start": "2023-06-15",
        "date_end": "2023-06-15",
        "date_prec": 1,
        "best": 10,
        "low": 5,
        "high": 15,
        "type_of_violence": 1,
        "where_prec": 1,
        # Read by activity-weighted temporal distribution, which one
        # registered profile uses.
        "conflict_new_id": 1,
        "dyad_new_id": 1,
        "side_b_new_id": 1,
        "_source_type": source_type,
        "_source_version": source_version,
        "_ingested_at": "2026-03-21T10:00:00Z",
        "_harvest_digest": "abc",
        "_harvest_timestamp": "2026-03-21T09:00:00Z",
    }


def _ucdp_config(tmp_path: Path, events: list[dict], **overrides) -> ViewpointConfig:
    store = tmp_path / "consolidated" / "ucdp_store.parquet"
    store.parent.mkdir(parents=True, exist_ok=True)
    fields = sorted({k for ev in events for k in ev})
    pq.write_table(
        pa.table({f: [ev.get(f) for ev in events] for f in fields}), store,
    )
    return ViewpointConfig(
        consolidated_path=store,
        output_path=tmp_path / "viewpoint" / "output.parquet",
        ledger_path=tmp_path / "provenance" / "ledger.jsonl",
        # No GAUL crosswalk in these fixtures; spatial distribution has its
        # own tests.
        spatial_distribution_strategy="passthrough",
        **overrides,
    )


class TestUcdpViewpointDeclares:

    #: Two configurations that differ in every declared setting. A builder
    #: that declared a default or any fixed value instead of the setting it
    #: ran with matches at most one of them, so it fails here.
    _CHOICES = (
        {
            "version": "first",
            "survivorship_strategy": "dot9_wins",
            "distribution_strategy": "ceil_split",
            "source_distribution_map": {"annual": "date_end_only"},
            "filter_stale_versions": False,
            "min_priogrid_gid": 1,
            "max_type_of_violence": 3,
            "exclude_where_prec": (4, 6),
            "seed": 7,
        },
        {
            "version": "second",
            "survivorship_strategy": "annual_wins",
            "distribution_strategy": "even_split",
            "source_distribution_map": None,
            "filter_stale_versions": True,
            "min_priogrid_gid": 5,
            "max_type_of_violence": 2,
            "exclude_where_prec": (),
            "seed": 11,
        },
    )

    def test_the_two_choice_sets_differ_in_every_setting(self) -> None:
        first, second = self._CHOICES
        assert first.keys() == second.keys()
        assert all(first[k] != second[k] for k in first)

    @pytest.mark.parametrize("choices", _CHOICES, ids=["first", "second"])
    def test_the_choices_declared_are_the_ones_the_build_ran_with(
        self, tmp_path: Path, choices: dict,
    ) -> None:
        config = _ucdp_config(
            tmp_path, [_ucdp_event(1, "annual", "26.1")], **choices,
        )
        build_ucdp_v1(config)
        declared = _declared(config.output_path)

        expected = {
            **{k: v for k, v in choices.items() if k != "version"},
            "profile": choices["version"],
            "exclude_where_prec": list(choices["exclude_where_prec"]),
            "spatial_distribution_strategy": config.spatial_distribution_strategy,
        }
        for key, value in expected.items():
            assert declared[key] == value, key

    @pytest.mark.parametrize(
        "name", sorted(__import__(
            "datafactory_viewpoint.profiles", fromlist=["PROFILES"],
        ).PROFILES),
    )
    def test_each_registered_profile_declares_its_own_choices(
        self, tmp_path: Path, name: str,
    ) -> None:
        # #671: what is published equals what the profile registered.
        # Spatial distribution is overridden (no crosswalk in this fixture)
        # and checked against the override, not the profile.
        from datafactory_viewpoint.profiles import PROFILES, load_profile

        events = [_ucdp_event(1, "annual", "26.1")]
        base = _ucdp_config(tmp_path, events)
        config = load_profile(
            name, base.consolidated_path,
            output_path=base.output_path, ledger_path=base.ledger_path,
            spatial_distribution_strategy="passthrough",
        )
        build_ucdp_v1(config)
        declared = _declared(config.output_path)

        # Every setting the profile registers, whatever it is called. One a
        # declaration does not carry fails here, so a setting added to a
        # profile cannot go unpublished.
        for key, value in PROFILES[name].items():
            if key == "version":
                assert declared["profile"] == value
            elif key == "spatial_distribution_strategy":
                assert declared[key] == "passthrough"  # overridden above
            elif isinstance(value, tuple):
                assert declared[key] == list(value), key
            else:
                assert declared[key] == value, key

    def test_a_superseded_annual_release_is_not_declared(
        self, tmp_path: Path,
    ) -> None:
        # Event 1 is in both releases and event 2 only in the newer one.
        # Stale-version filtering drops the 25.1 row, so 25.1 contributes
        # no number to the output and must not be named as a source of it.
        config = _ucdp_config(tmp_path, [
            _ucdp_event(1, "annual", "25.1"),
            _ucdp_event(1, "annual", "26.1"),
            _ucdp_event(2, "annual", "26.1"),
        ])
        build_ucdp_v1(config)
        assert _declared(config.output_path)["ucdp_versions"] == {
            "annual": ["26.1"],
        }

    def test_with_filtering_off_every_release_read_is_declared_in_order(
        self, tmp_path: Path,
    ) -> None:
        # Version order, not string order: "9.1" sorts after "26.1" as text.
        config = _ucdp_config(
            tmp_path,
            [
                _ucdp_event(1, "annual", "26.1"),
                _ucdp_event(2, "annual", "9.1"),
                _ucdp_event(3, "annual", "25.1"),
            ],
            filter_stale_versions=False,
        )
        build_ucdp_v1(config)
        assert _declared(config.output_path)["ucdp_versions"] == {
            "annual": ["9.1", "25.1", "26.1"],
        }

    def test_versions_are_declared_per_source_type(self, tmp_path: Path) -> None:
        events = [
            _ucdp_event(1, "annual", "26.1"),
            {**_ucdp_event(2, "candidate", "26.0.11"), "date_start": "2026-11-03",
             "date_end": "2026-11-03"},
        ]
        config = _ucdp_config(tmp_path, events)
        build_ucdp_v1(config)
        assert _declared(config.output_path)["ucdp_versions"] == {
            "annual": ["26.1"],
            "candidate": ["26.0.11"],
        }

    @pytest.mark.parametrize("column", ["_source_type", "_source_version"])
    def test_a_row_that_cannot_be_attributed_to_a_release_is_refused(
        self, tmp_path: Path, column: str,
    ) -> None:
        # Such a row cannot be declared honestly. The build stops and
        # names the store, rather than failing somewhere in a sort.
        # With the default configuration — stale-version filtering on, as in
        # every registered profile — so the refusal is shown to be reached.
        broken = {**_ucdp_event(2, "annual", "26.1"), column: None}
        config = _ucdp_config(tmp_path, [_ucdp_event(1, "annual", "26.1"), broken])
        with pytest.raises(ValueError, match="malformed") as refused:
            build_ucdp_v1(config)
        assert str(config.consolidated_path) in str(refused.value)
        assert not config.output_path.exists()

    def test_a_release_whose_rows_all_lose_survivorship_is_not_declared(
        self, tmp_path: Path,
    ) -> None:
        # The same event in the annual release and in a monthly candidate.
        # annual_wins keeps the annual row, so the candidate release puts no
        # row in the output and is not named as a source of it.
        config = _ucdp_config(
            tmp_path,
            [_ucdp_event(1, "annual", "26.1"), _ucdp_event(1, "candidate", "26.0.11")],
            filter_stale_versions=False,
        )
        build_ucdp_v1(config)
        assert _declared(config.output_path)["ucdp_versions"] == {"annual": ["26.1"]}

    def test_a_release_whose_rows_are_all_filtered_out_is_not_declared(
        self, tmp_path: Path,
    ) -> None:
        # Event 2 is one-sided violence and the profile keeps only state-
        # based; its release contributes nothing that is published.
        kept = _ucdp_event(1, "annual", "26.1")
        dropped = {**_ucdp_event(2, "candidate", "26.0.11"), "type_of_violence": 3,
                   "date_start": "2026-11-03", "date_end": "2026-11-03"}
        config = _ucdp_config(tmp_path, [kept, dropped], max_type_of_violence=1)
        build_ucdp_v1(config)
        assert _declared(config.output_path)["ucdp_versions"] == {"annual": ["26.1"]}

    @pytest.mark.parametrize(
        "arrived",
        [["26.0.1", "26.0.01"], ["26.0.01", "26.0.1"], ["26.1", "9.1", "25.1"]],
    )
    def test_versions_are_ordered_the_same_however_they_arrive(
        self, arrived: list[str],
    ) -> None:
        # 26.0.1 and 26.0.01 are the same version to the parser. Their order
        # must not follow arrival order, or the declaring file's digest could
        # change between two builds of the same data.
        from datafactory_viewpoint.builders.ucdp_v1 import _ordered_versions

        expected = {
            frozenset({"26.0.1", "26.0.01"}): ["26.0.01", "26.0.1"],
            frozenset({"26.1", "9.1", "25.1"}): ["9.1", "25.1", "26.1"],
        }[frozenset(arrived)]
        assert _ordered_versions(list(arrived)) == expected

    def test_the_recorded_digest_is_of_the_file_with_its_declaration(
        self, tmp_path: Path,
    ) -> None:
        # The digest in the ledger is how the next stage recognises the
        # file. It must describe the bytes on disk, declaration included.
        config = _ucdp_config(tmp_path, [_ucdp_event(1, "annual", "26.1")])
        result = build_ucdp_v1(config)
        assert result.output_digest == compute_file_digest(config.output_path)


# ── ACLED: the viewpoint declares when its data was fetched ──


def _acled_store(
    path: Path,
    harvested: list,
    *,
    batches: list[str | None] | None = None,
    event_types: list[str] | None = None,
    event_dates: list[str | None] | None = None,
) -> Path:
    n = len(harvested)
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({
        "event_id_cnty": [f"SOM{i:04d}" for i in range(n)],
        "event_date": pa.array(
            event_dates or ["2020-03-15"] * n, type=pa.string(),
        ),
        "event_type": event_types or ["Battles"] * n,
        "latitude": [2.0] * n,
        "longitude": [45.0] * n,
        "fatalities": [3] * n,
        "_source_type": ["acled"] * n,
        "_source_version": pa.array(batches or ["2020_2025"] * n, type=pa.string()),
        "_ingested_at": ["2026-06-07T15:36:06+00:00"] * n,
        "_harvest_digest": ["abc"] * n,
        "_harvest_timestamp": (
            pa.array(harvested)
            if harvested and not isinstance(harvested[0], (str, type(None)))
            else pa.array(harvested, type=pa.string())
        ),
    }), path)
    return path


def _acled_build(tmp_path: Path, store: Path, **overrides) -> AcledViewpointConfig:
    config = AcledViewpointConfig(
        consolidated_path=store,
        output_path=tmp_path / "viewpoint" / "acled_v1.parquet",
        ledger_path=tmp_path / "prov" / "ledger.jsonl",
        **overrides,
    )
    build_acled_v1(config)
    return config


class TestAcledViewpointDeclares:

    def test_each_batch_declares_its_own_fetch_time(self, tmp_path: Path) -> None:
        # Past years are harvested once and cached; only the current batch
        # is fetched again. One "fetched at" would be true of the newest
        # batch only. Each batch is declared at its own latest fetch.
        store = _acled_store(
            tmp_path / "store.parquet",
            [
                "2026-05-06T12:07:26.294400+00:00",
                "2026-12-21T00:05:00+00:00",
                "2026-05-06T12:07:26.294400+00:00",
            ],
            batches=["2020_2025", "2026_2026", "2020_2025"],
        )
        config = _acled_build(tmp_path, store)
        assert _declared(config.output_path) == {
            "profile": config.version,
            "event_type_filter": None,
            "acled_fetched_per_batch": {
                "2020_2025": "2026-05-06T12:07:26.294400+00:00",
                "2026_2026": "2026-12-21T00:05:00+00:00",
            },
            "acled_newest_event_per_year": {"2020": "2020-03-15"},
        }

    def test_each_year_declares_its_newest_event_date(
        self, tmp_path: Path,
    ) -> None:
        # ACLED never says how far it is delivered; the newest event date
        # is what a fetch shows (ADR-052, amendment of 2026-12-15). Per
        # calendar year of the event, whatever batch a row came in: 2024
        # and 2025 share a batch here, 2026 has its own, fetched later,
        # and one row of 2025 sits in the newer batch. Not in date order,
        # so "the last row" is not the answer either.
        old, new = "2026-06-29T06:53:00+00:00", "2026-12-14T04:55:00+00:00"
        store = _acled_store(
            tmp_path / "store.parquet",
            [new, old, new, old, new, old],
            batches=[
                "2026_2026", "2024_2025", "2026_2026", "2024_2025",
                "2026_2026", "2024_2025",
            ],
            event_dates=[
                "2026-12-04", "2025-12-31", "2026-11-27", "2024-12-30",
                "2025-02-01", "2025-11-30",
            ],
        )
        config = _acled_build(tmp_path, store)
        assert _declared(config.output_path)["acled_newest_event_per_year"] == {
            "2024": "2024-12-30",
            "2025": "2025-12-31",
            "2026": "2026-12-04",
        }

    def test_a_date_with_a_time_after_it_is_read_by_its_day(
        self, tmp_path: Path,
    ) -> None:
        # The month is read from the first seven characters of the same
        # text; the day is read from the first ten.
        stamp = "2026-12-14T04:55:00+00:00"
        store = _acled_store(
            tmp_path / "store.parquet",
            [stamp],
            event_dates=["2026-12-04T00:00:00"],
        )
        config = _acled_build(tmp_path, store)
        assert _declared(config.output_path)["acled_newest_event_per_year"] == {
            "2026": "2026-12-04",
        }

    def test_the_newest_event_date_is_not_narrowed_by_the_event_filter(
        self, tmp_path: Path,
    ) -> None:
        # The newest event is a protest, which this profile drops. How far
        # ACLED is delivered is a fact about the source, so it is still
        # the declared date.
        stamp = "2026-12-14T04:55:00+00:00"
        store = _acled_store(
            tmp_path / "store.parquet",
            [stamp, stamp],
            batches=["2026_2026", "2026_2026"],
            event_types=["Battles", "Protests"],
            event_dates=["2026-11-20", "2026-12-04"],
        )
        config = _acled_build(tmp_path, store, event_type_filter=("Battles",))
        assert _declared(config.output_path)["acled_newest_event_per_year"] == {
            "2026": "2026-12-04",
        }

    @pytest.mark.parametrize(
        "bad",
        # The last two would not be their year's newest date: a row is
        # refused for what it is, not only when it would decide the answer.
        ["", "04/12/2026", "2026-13-01", None, "2026-02-30"],
    )
    def test_a_date_that_names_no_day_is_refused(
        self, tmp_path: Path, bad: str | None,
    ) -> None:
        stamp = "2026-12-14T04:55:00+00:00"
        store = _acled_store(
            tmp_path / "store.parquet",
            [stamp, stamp],
            event_dates=["2026-12-04", bad],
        )
        with pytest.raises(ValueError, match="is not a date"):
            _acled_build(tmp_path, store)

    @pytest.mark.parametrize(
        "harvested",
        [
            ["2026-05-07T16:00:00+02:00", "2026-05-07T15:30:00+00:00"],
            ["2026-05-07T15:30:00+00:00", "2026-05-07T16:00:00+02:00"],
        ],
    )
    def test_fetch_times_are_compared_as_instants_not_as_text(
        self, tmp_path: Path, harvested: list[str],
    ) -> None:
        # As text, "16:00+02:00" sorts after "15:30+00:00"; as instants it
        # is an hour and a half earlier. Both arrival orders, because a
        # comparison done as text can come out right in one of them.
        store = _acled_store(tmp_path / "store.parquet", harvested)
        config = _acled_build(tmp_path, store)
        assert _declared(config.output_path)["acled_fetched_per_batch"] == {
            "2020_2025": "2026-05-07T15:30:00+00:00",
        }

    def test_only_batches_with_rows_kept_are_declared(self, tmp_path: Path) -> None:
        # A batch whose every row the event filter drops contributed
        # nothing and is not named.
        store = _acled_store(
            tmp_path / "store.parquet",
            ["2026-05-06T12:00:00+00:00", "2026-12-21T00:05:00+00:00"],
            batches=["2020_2025", "2026_2026"],
            event_types=["Battles", "Protests"],
        )
        config = _acled_build(tmp_path, store, event_type_filter=("Battles",))
        declared = _declared(config.output_path)
        assert declared["acled_fetched_per_batch"] == {
            "2020_2025": "2026-05-06T12:00:00+00:00",
        }
        assert declared["event_type_filter"] == ["Battles"]

    def test_a_fetch_time_typed_as_a_timestamp_is_accepted(
        self, tmp_path: Path,
    ) -> None:
        from datetime import UTC, datetime

        store = _acled_store(
            tmp_path / "store.parquet",
            [datetime(2026, 5, 7, 14, 54, tzinfo=UTC)],
        )
        config = _acled_build(tmp_path, store)
        assert _declared(config.output_path)["acled_fetched_per_batch"] == {
            "2020_2025": "2026-05-07T14:54:00+00:00",
        }

    @pytest.mark.parametrize(
        "harvested, batches, message",
        [
            ([None, None], None, "no batch label or no fetch time"),
            (["", ""], None, "no batch label or no fetch time"),
            (["2026-05-06T12:00:00+00:00"], [None], "no batch label or no fetch time"),
            (["2026-05-06T12:00:00"], None, "no time zone"),
        ],
    )
    def test_a_fetch_that_cannot_be_declared_is_refused(
        self, tmp_path: Path, harvested: list, batches, message: str,
    ) -> None:
        store = _acled_store(tmp_path / "store.parquet", harvested, batches=batches)
        config = AcledViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "viewpoint" / "acled_v1.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
        )
        with pytest.raises(ValueError, match=message):
            build_acled_v1(config)
        assert not config.output_path.exists()

    @pytest.mark.parametrize("column", ["_harvest_timestamp", "_source_version"])
    def test_a_store_missing_a_fetch_column_is_refused(
        self, tmp_path: Path, column: str,
    ) -> None:
        store = _acled_store(tmp_path / "store.parquet", ["2026-05-06T12:07:26+00:00"])
        pq.write_table(pq.read_table(store).drop([column]), store)
        config = AcledViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "viewpoint" / "acled_v1.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
        )
        # Matched on this repository's own message: without the check the
        # reading library raises an error that also names the column, and
        # a looser match passed with the check removed.
        with pytest.raises(ValueError, match="re-run ACLED consolidation"):
            build_acled_v1(config)
        assert not config.output_path.exists()

    def test_the_fetch_columns_themselves_stay_out_of_the_output(
        self, tmp_path: Path,
    ) -> None:
        store = _acled_store(tmp_path / "store.parquet", ["2026-05-06T12:07:26+00:00"])
        config = _acled_build(tmp_path, store)
        names = pq.read_schema(config.output_path).names
        assert "_harvest_timestamp" not in names
        assert "_source_version" not in names


# ── Compilation copies it beside the grid ──────────────────

_TINY_GRID = GridConfig(resolution=90.0)
_TINY_TEMPORAL = TemporalConfig(start_year=2023, end_year=2023)


def _compile(tmp_path: Path, source: Path) -> dict:
    compile_grid(CompilationConfig(
        source_path=source,
        grid_config=_TINY_GRID,
        temporal_config=_TINY_TEMPORAL,
        features=(FeatureSpec("event_count", "count"),),
        output_dir=tmp_path / "compiled",
        ledger_path=tmp_path / "ledger.jsonl",
    ))
    return json.loads((tmp_path / "compiled" / "provenance.json").read_text())


def _events_table() -> pa.Table:
    return pa.table({
        "id": [1, 2],
        "latitude": [4.0, -30.0],
        "longitude": [31.5, 100.0],
        "date_start": ["2023-06-15", "2023-09-01"],
        "best": [10, 20],
    })


class TestCompilationCarriesTheDeclaration:

    def test_a_declared_source_has_its_declaration_copied_unchanged(
        self, tmp_path: Path,
    ) -> None:
        declaration = {
            "profile": "p",
            "survivorship_strategy": "dot9_wins",
            "ucdp_versions": {"annual": ["26.1"]},
        }
        source = tmp_path / "viewpoint.parquet"
        pq.write_table(with_declaration(_events_table(), declaration), source)

        provenance = _compile(tmp_path, source)
        assert provenance["viewpoint"] == declaration
        # And it sits beside the digest of the very file it came from.
        assert provenance["source_digest"] == compute_file_digest(source)

    @pytest.mark.parametrize(
        "raw", [b"[1, 2]", b"not json at all", b'"a string"', b"null"],
    )
    def test_a_declaration_that_is_not_a_json_object_is_refused(
        self, tmp_path: Path, raw: bytes,
    ) -> None:
        # Something other than a viewpoint wrote under the key. Carrying it
        # on would only fail later, in assembly, with nothing pointing here.
        source = tmp_path / "odd.parquet"
        table = _events_table().replace_schema_metadata(
            {VIEWPOINT_DECLARATION_KEY: raw},
        )
        pq.write_table(table, source)
        with pytest.raises(ValueError, match="not a JSON object"):
            _compile(tmp_path, source)

    def test_a_source_no_viewpoint_built_gets_no_block(
        self, tmp_path: Path,
    ) -> None:
        # A raw snapshot is a legitimate thing to compile. It declares
        # nothing, and nothing is invented for it.
        source = tmp_path / "raw.parquet"
        pq.write_table(_events_table(), source)
        assert "viewpoint" not in _compile(tmp_path, source)

    def test_the_grid_is_the_same_with_or_without_a_declaration(
        self, tmp_path: Path,
    ) -> None:
        # The declaration describes the numbers; it must not move them.
        plain = tmp_path / "a" / "plain.parquet"
        declared = tmp_path / "b" / "declared.parquet"
        plain.parent.mkdir()
        declared.parent.mkdir()
        pq.write_table(_events_table(), plain)
        pq.write_table(with_declaration(_events_table(), {"profile": "p"}), declared)

        one = _compile(tmp_path / "a", plain)
        two = _compile(tmp_path / "b", declared)
        assert one["output_digest"] == two["output_digest"]


# ── Assembly carries it on, if it belongs to the grid ──────


@functools.cache
def _assemble_script():
    """``scripts/assemble_grid.py`` as a module, loaded on first use by path."""
    # Registered before it is executed, under a name of its own: the
    # script defines a dataclass, and dataclasses look their module up in
    # sys.modules while the class body runs.
    name = "_assemble_grid_for_declaration_tests"
    spec = importlib.util.spec_from_file_location(
        name, _REPO / "scripts" / "assemble_grid.py",
    )
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    sys.modules[name] = module
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def _compiled_dir(tmp_path: Path, provenance: dict | None) -> tuple[Path, str]:
    grid_dir = tmp_path / "compiled"
    grid_dir.mkdir()
    np.save(grid_dir / "grid.npy", np.arange(6, dtype=np.float32))
    digest = compute_file_digest(grid_dir / "grid.npy")
    if provenance is not None:
        (grid_dir / "provenance.json").write_text(json.dumps(provenance))
    return grid_dir, digest


class TestAssemblyCarriesTheDeclaration:

    def test_a_declaration_for_this_grid_is_carried(self, tmp_path: Path) -> None:
        grid_dir, digest = _compiled_dir(tmp_path, None)
        (grid_dir / "provenance.json").write_text(json.dumps({
            "output_digest": digest, "viewpoint": {"profile": "p"},
        }))
        carried = _assemble_script()._carried_viewpoint(grid_dir, digest)
        assert carried == {"profile": "p"}

    def test_a_declaration_for_another_grid_is_refused(
        self, tmp_path: Path,
    ) -> None:
        # A provenance file left beside a grid it does not describe would
        # attach one build's choices to another build's numbers.
        grid_dir, digest = _compiled_dir(tmp_path, {
            "output_digest": "0" * 16, "viewpoint": {"profile": "p"},
        })
        with pytest.raises(ValueError, match="different build") as refused:
            _assemble_script()._carried_viewpoint(grid_dir, digest)
        assert str(grid_dir / "provenance.json") in str(refused.value)

    def test_a_compiled_directory_without_provenance_carries_nothing(
        self, tmp_path: Path,
    ) -> None:
        grid_dir, digest = _compiled_dir(tmp_path, None)
        assert _assemble_script()._carried_viewpoint(grid_dir, digest) is None

    def test_provenance_for_this_grid_without_a_declaration_carries_nothing(
        self, tmp_path: Path,
    ) -> None:
        # Compiled from a source no viewpoint built, such as a raw snapshot.
        grid_dir, digest = _compiled_dir(tmp_path, None)
        (grid_dir / "provenance.json").write_text(json.dumps({"output_digest": digest}))
        assert _assemble_script()._carried_viewpoint(grid_dir, digest) is None

    def test_a_stale_record_without_a_declaration_is_refused_too(
        self, tmp_path: Path,
    ) -> None:
        # Otherwise a stale record would read as "no viewpoint built this
        # grid", which is a different and false claim.
        grid_dir, digest = _compiled_dir(tmp_path, {"output_digest": "0" * 16})
        with pytest.raises(ValueError, match="different build"):
            _assemble_script()._carried_viewpoint(grid_dir, digest)

    @pytest.mark.parametrize("declared", [{}, ["profile", "p"], "p", 3])
    def test_a_declaration_that_is_empty_or_not_an_object_is_refused(
        self, tmp_path: Path, declared: object,
    ) -> None:
        grid_dir, digest = _compiled_dir(tmp_path, None)
        (grid_dir / "provenance.json").write_text(
            json.dumps({"output_digest": digest, "viewpoint": declared}),
        )
        with pytest.raises(ValueError, match="empty or not a JSON object"):
            _assemble_script()._carried_viewpoint(grid_dir, digest)

    def test_what_compilation_writes_is_what_assembly_carries(
        self, tmp_path: Path,
    ) -> None:
        # Writer and reader end to end, so the name of the key between them
        # cannot drift on one side with each side's own tests still green.
        declaration = {"profile": "p", "ucdp_versions": {"annual": ["26.1"]}}
        source = tmp_path / "viewpoint.parquet"
        pq.write_table(with_declaration(_events_table(), declaration), source)
        provenance = _compile(tmp_path, source)
        carried = _assemble_script()._carried_viewpoint(
            tmp_path / "compiled", provenance["output_digest"],
        )
        assert carried == declaration
