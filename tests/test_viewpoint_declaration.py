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
        VIEWPOINT_DECLARATION_KEY.encode(),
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
        key = VIEWPOINT_DECLARATION_KEY.encode()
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

    def test_the_choices_declared_are_the_ones_the_build_ran_with(
        self, tmp_path: Path,
    ) -> None:
        config = _ucdp_config(tmp_path, [_ucdp_event(1, "annual", "26.1")])
        build_ucdp_v1(config)

        declared = _declared(config.output_path)
        assert declared is not None
        assert declared["profile"] == config.version
        assert declared["survivorship_strategy"] == config.survivorship_strategy
        assert declared["distribution_strategy"] == config.distribution_strategy
        assert (
            declared["spatial_distribution_strategy"]
            == config.spatial_distribution_strategy
        )
        assert declared["filter_stale_versions"] is config.filter_stale_versions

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
        broken = {**_ucdp_event(2, "annual", "26.1"), column: None}
        config = _ucdp_config(
            tmp_path, [_ucdp_event(1, "annual", "26.1"), broken],
            filter_stale_versions=False,
        )
        with pytest.raises(ValueError, match="malformed") as refused:
            build_ucdp_v1(config)
        assert str(config.consolidated_path) in str(refused.value)
        assert not config.output_path.exists()

    def test_the_recorded_digest_is_of_the_file_with_its_declaration(
        self, tmp_path: Path,
    ) -> None:
        # The digest in the ledger is how the next stage recognises the
        # file. It must describe the bytes on disk, declaration included.
        config = _ucdp_config(tmp_path, [_ucdp_event(1, "annual", "26.1")])
        result = build_ucdp_v1(config)
        assert result.output_digest == compute_file_digest(config.output_path)


# ── ACLED: the viewpoint declares when its data was fetched ──


def _acled_store(path: Path, harvested: list[str | None]) -> Path:
    n = len(harvested)
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({
        "event_id_cnty": [f"SOM{i:04d}" for i in range(n)],
        "event_date": ["2020-03-15"] * n,
        "event_type": ["Battles"] * n,
        "latitude": [2.0] * n,
        "longitude": [45.0] * n,
        "fatalities": [3] * n,
        "_source_type": ["acled"] * n,
        "_source_version": ["2020_2020"] * n,
        "_ingested_at": ["2026-06-07T15:36:06+00:00"] * n,
        "_harvest_digest": ["abc"] * n,
        "_harvest_timestamp": pa.array(harvested, type=pa.string()),
    }), path)
    return path


class TestAcledViewpointDeclares:

    def test_the_latest_fetch_among_the_rows_read_is_declared(
        self, tmp_path: Path,
    ) -> None:
        # ACLED has no release to name, so this is a fetch time and is
        # called one. The store holds rows from more than one harvest;
        # the newest is when this data was last brought up to date.
        store = _acled_store(tmp_path / "store.parquet", [
            "2026-05-06T12:07:26.294400+00:00",
            "2026-05-07T14:54:18.909288+00:00",
            "2026-05-06T12:07:26.294400+00:00",
        ])
        config = AcledViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "viewpoint" / "acled_v1.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
        )
        build_acled_v1(config)
        assert _declared(config.output_path) == {
            "profile": config.version,
            "acled_fetched_at": "2026-05-07T14:54:18.909288+00:00",
        }

    def test_a_store_whose_fetch_times_are_all_empty_is_refused(
        self, tmp_path: Path,
    ) -> None:
        # Declaring an empty fetch time would publish "not fetched".
        store = _acled_store(tmp_path / "store.parquet", [None, None])
        config = AcledViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "viewpoint" / "acled_v1.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
        )
        with pytest.raises(ValueError, match="is empty, so when"):
            build_acled_v1(config)
        assert not config.output_path.exists()

    def test_a_store_with_no_fetch_time_column_is_refused(
        self, tmp_path: Path,
    ) -> None:
        store = _acled_store(tmp_path / "store.parquet", ["2026-05-06T12:07:26+00:00"])
        pq.write_table(pq.read_table(store).drop(["_harvest_timestamp"]), store)
        config = AcledViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "viewpoint" / "acled_v1.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
        )
        # Matched on this repository's own message: without the check the
        # reading library raises an error that also names the column, and
        # a looser match passed with the check removed.
        with pytest.raises(ValueError, match="cannot be declared"):
            build_acled_v1(config)
        assert not config.output_path.exists()

    def test_the_fetch_time_column_itself_stays_out_of_the_output(
        self, tmp_path: Path,
    ) -> None:
        # It is read to make the declaration and is still stripped from
        # the rows, as before.
        store = _acled_store(
            tmp_path / "store.parquet", ["2026-05-06T12:07:26+00:00"],
        )
        config = AcledViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "viewpoint" / "acled_v1.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
        )
        build_acled_v1(config)
        assert "_harvest_timestamp" not in pq.read_schema(config.output_path).names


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

    def test_provenance_without_a_declaration_carries_nothing(
        self, tmp_path: Path,
    ) -> None:
        # Compiled from a source no viewpoint built. Its digest is not
        # checked either: there is nothing to attach to the wrong grid.
        grid_dir, digest = _compiled_dir(tmp_path, {"output_digest": "0" * 16})
        assert _assemble_script()._carried_viewpoint(grid_dir, digest) is None
