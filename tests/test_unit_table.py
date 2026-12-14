"""The compiler's second output: the features by (country, admin-1 unit,
month) instead of by cell (ADR-058 clause 4, story 3a of #775).

The country and admin-1 tables for an event source are built from this
file. The point of it is the case a grid cannot hold: two events in one
cell that belong to two countries.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from datafactory_compilation import CompilationConfig, FeatureSpec, compile_grid
from datafactory_compilation.grid_compilation import _required_columns
from datafactory_compilation.output import UNIT_TABLE_NAME
from datafactory_priogrid import GridConfig, TemporalConfig
from datafactory_provenance import compute_file_digest

REPO = Path(__file__).resolve().parent.parent
GRID = GridConfig(resolution=90.0)                      # 8 cells
MONTHS = TemporalConfig(start_year=2024, end_year=2024)  # 12 months
UNIT_FIELDS = ("unit_gaul0_code", "unit_gaul1_code")
FEATURES = (
    FeatureSpec("sb_count", "count", {"type_of_violence": 1}),
    FeatureSpec("sb_best", "sum_field", {"type_of_violence": 1}),
    FeatureSpec("os_best", "sum_field", {"type_of_violence": 3}),
)

# January 2024 and March 2024 on the VIEWS scale: (2024 - 1980) * 12 + m
JAN, MAR = 529, 531

# One cell (lat 10, lon 10) holds events of two countries. That is the
# border cell. A second cell (lat -10, lon 100) holds a third event of
# country 1 and an event with no unit.
#          lat    lon    date          tv  best  country admin1
EVENTS = [
    (10.0,  10.0,  "2024-01-05", 1,  7,   1,      10),
    (10.0,  10.0,  "2024-01-20", 1,  5,   2,      20),
    (10.0,  10.0,  "2024-01-21", 3,  2,   2,      20),
    (10.0,  10.0,  "2024-03-02", 1,  11,  1,      11),
    (-10.0, 100.0, "2024-01-09", 1,  3,   1,      10),
    (-10.0, 100.0, "2024-01-09", 1,  13,  -1,     -1),
]


def _source(path: Path, events: list[tuple] = EVENTS, **extra) -> Path:
    columns = {
        "latitude": [e[0] for e in events],
        "longitude": [e[1] for e in events],
        "date_start": [e[2] for e in events],
        "type_of_violence": [e[3] for e in events],
        "best": [e[4] for e in events],
        "unit_gaul0_code": pa.array([e[5] for e in events], type=pa.int32()),
        "unit_gaul1_code": pa.array([e[6] for e in events], type=pa.int32()),
        "notes": ["unused"] * len(events),
    }
    columns.update(extra)
    pq.write_table(pa.table(columns), path)
    return path


def _config(tmp_path: Path, source: Path, **kwargs) -> CompilationConfig:
    return CompilationConfig(**{
        "source_path": source,
        "grid_config": GRID,
        "temporal_config": MONTHS,
        "features": FEATURES,
        "output_dir": tmp_path / "compiled",
        "ledger_path": tmp_path / "ledger.jsonl",
        "unit_fields": UNIT_FIELDS,
        **kwargs,
    })


def _rows(output_dir: Path) -> dict[tuple[int, int, int], dict[str, float]]:
    table = pq.read_table(output_dir / UNIT_TABLE_NAME).to_pylist()
    return {
        (r["unit_gaul0_code"], r["unit_gaul1_code"], r["month_id"]): {
            f.name: r[f.name] for f in FEATURES
        }
        for r in table
    }


class TestTheTable:
    def test_two_events_in_one_cell_count_for_their_own_countries(
        self, tmp_path: Path,
    ) -> None:
        out = compile_grid(_config(tmp_path, _source(tmp_path / "events.parquet")))

        assert _rows(out) == {
            (1, 10, JAN): {"sb_count": 2, "sb_best": 10, "os_best": 0},
            (1, 11, MAR): {"sb_count": 1, "sb_best": 11, "os_best": 0},
            (2, 20, JAN): {"sb_count": 1, "sb_best": 5, "os_best": 2},
            (-1, -1, JAN): {"sb_count": 1, "sb_best": 13, "os_best": 0},
        }
        # the grid holds the border cell as one number
        grid = np.load(out / "grid.npy")
        assert sorted(grid[0, :, :, 1][grid[0, :, :, 1] > 0].tolist()) == [12.0, 16.0]

    def test_it_adds_up_to_the_grid_for_every_month_and_feature(
        self, tmp_path: Path,
    ) -> None:
        out = compile_grid(_config(tmp_path, _source(tmp_path / "events.parquet")))

        grid = np.load(out / "grid.npy").astype(np.float64)
        table = pq.read_table(out / UNIT_TABLE_NAME)
        month_ids = table.column("month_id").to_numpy()
        for month_index, month_id in enumerate(range(JAN, JAN + 12)):
            for position, feature in enumerate(FEATURES):
                of_table = table.column(feature.name).to_numpy()[
                    month_ids == month_id
                ].sum()
                assert of_table == grid[month_index, :, :, position].sum()

    def test_its_columns_types_and_order(self, tmp_path: Path) -> None:
        out = compile_grid(_config(tmp_path, _source(tmp_path / "events.parquet")))

        table = pq.read_table(out / UNIT_TABLE_NAME)
        assert table.column_names == [
            *UNIT_FIELDS, "month_id", "sb_count", "sb_best", "os_best",
        ]
        assert [table.schema.field(n).type for n in table.column_names] == [
            pa.int32(), pa.int32(), pa.int32(),
            pa.float64(), pa.float64(), pa.float64(),
        ]
        keys = list(zip(*(table.column(n).to_pylist()
                          for n in (*UNIT_FIELDS, "month_id")), strict=True))
        assert keys == sorted(keys)

    def test_a_row_the_grid_did_not_place_is_not_in_the_table_either(
        self, tmp_path: Path,
    ) -> None:
        events = [*EVENTS, (10.0, 10.0, "2031-01-01", 1, 99, 1, 10)]
        out = compile_grid(_config(
            tmp_path, _source(tmp_path / "events.parquet", events),
        ))
        assert sum(r["sb_best"] for r in _rows(out).values()) == 39

    def test_it_names_the_grid_it_was_made_with(self, tmp_path: Path) -> None:
        out = compile_grid(_config(tmp_path, _source(tmp_path / "events.parquet")))

        provenance = json.loads((out / "provenance.json").read_text())
        metadata = pq.read_schema(out / UNIT_TABLE_NAME).metadata
        assert metadata[b"grid_digest"].decode() == provenance["output_digest"]
        assert provenance["output_digest"] == compute_file_digest(out / "grid.npy")
        assert provenance["unit_table_digest"] == compute_file_digest(
            out / UNIT_TABLE_NAME,
        )


class TestWhatItRefuses:
    def test_a_source_without_the_unit_columns(self, tmp_path: Path) -> None:
        source = tmp_path / "events.parquet"
        _source(source)
        pq.write_table(pq.read_table(source).drop(["unit_gaul1_code"]), source)

        with pytest.raises(ValueError, match="unit_gaul1_code"):
            compile_grid(_config(tmp_path, source))

    def test_a_unit_code_that_is_missing_on_a_row(self, tmp_path: Path) -> None:
        source = _source(
            tmp_path / "events.parquet",
            unit_gaul0_code=pa.array([1, 2, 2, 1, 1, None], type=pa.int32()),
        )
        with pytest.raises(ValueError, match="not an integer column"):
            compile_grid(_config(tmp_path, source))

    def test_an_admin1_unit_under_two_countries(self, tmp_path: Path) -> None:
        events = [*EVENTS, (-10.0, 100.0, "2024-06-01", 1, 1, 2, 10)]
        source = _source(tmp_path / "events.parquet", events)

        with pytest.raises(ValueError, match="admin-1 unit 10 has rows under"):
            compile_grid(_config(tmp_path, source))

    def test_no_unit_under_two_countries_is_not_a_unit(self, tmp_path: Path) -> None:
        # -1 is "no unit", not an admin-1 unit shared by two countries
        events = [*EVENTS, (-10.0, 100.0, "2024-06-01", 1, 1, 1, -1)]
        out = compile_grid(_config(
            tmp_path, _source(tmp_path / "events.parquet", events),
        ))
        assert (1, -1, JAN + 5) in _rows(out)

    @pytest.mark.parametrize("fields", [
        ("unit_gaul0_code",), ("a", "a"), ("a", ""), ("a", "b", "c"),
    ])
    def test_unit_fields_that_are_not_two_different_columns(
        self, tmp_path: Path, fields: tuple,
    ) -> None:
        with pytest.raises(ValueError, match="two different columns"):
            _config(tmp_path, tmp_path / "events.parquet", unit_fields=fields)


class TestWithoutUnitFields:
    def test_no_table_is_written_and_the_grid_is_the_same(
        self, tmp_path: Path,
    ) -> None:
        source = _source(tmp_path / "events.parquet")
        with_table = compile_grid(_config(
            tmp_path, source, output_dir=tmp_path / "with",
        ))
        without = compile_grid(_config(
            tmp_path, source, output_dir=tmp_path / "without", unit_fields=None,
        ))

        assert not (without / UNIT_TABLE_NAME).exists()
        assert "unit_table_digest" not in json.loads(
            (without / "provenance.json").read_text(),
        )
        assert (without / "grid.npy").read_bytes() == (
            with_table / "grid.npy"
        ).read_bytes()

    def test_a_table_left_by_an_earlier_run_is_removed(self, tmp_path: Path) -> None:
        source = _source(tmp_path / "events.parquet")
        out = compile_grid(_config(tmp_path, source))
        assert (out / UNIT_TABLE_NAME).exists()

        compile_grid(_config(tmp_path, source, unit_fields=None))

        assert not (out / UNIT_TABLE_NAME).exists()

    def test_the_unit_columns_are_read_only_when_asked_for(
        self, tmp_path: Path,
    ) -> None:
        source = tmp_path / "events.parquet"
        assert set(UNIT_FIELDS) <= _required_columns(_config(tmp_path, source))
        assert not set(UNIT_FIELDS) & _required_columns(
            _config(tmp_path, source, unit_fields=None),
        )


def _unit_fields_argument(script: str) -> str:
    """What the script passes as ``unit_fields`` to ``CompilationConfig``."""
    tree = ast.parse((REPO / "scripts" / script).read_text())
    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", None) == "CompilationConfig"
    ]
    assert len(calls) == 1
    passed = [k.value for k in calls[0].keywords if k.arg == "unit_fields"]
    assert len(passed) == 1, f"{script} does not pass unit_fields"
    return ast.unparse(passed[0])


class TestThePipelineAsksForIt:
    """Both event sources compile with their events' own units."""

    def test_the_shared_name_is_the_two_columns_the_builders_write(self) -> None:
        from datafactory_viewpoint.event_units import UNIT_COLUMNS

        assert UNIT_COLUMNS == UNIT_FIELDS

    def test_acled_always(self) -> None:
        assert _unit_fields_argument("run_acled_pipeline.py") == "UNIT_COLUMNS"

    def test_ucdp_when_the_flag_is_given(self) -> None:
        assert _unit_fields_argument("compile_grid.py") == (
            "UNIT_COLUMNS if args.unit_table else None"
        )
        # and the monthly run gives the flag: tests/test_event_countries.py
        text = (REPO / "scripts" / "refresh_pipeline.sh").read_text()
        assert (
            'uv run python scripts/compile_grid.py --source "$VIEWPOINT_PARQUET" '
            "--unit-table\n"
        ) in text
