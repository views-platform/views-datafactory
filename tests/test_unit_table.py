"""The compiler's second output: the features by (country, admin-1 unit,
month) instead of by cell (ADR-058 clause 4, story 3a of #775).

The country and admin-1 tables for an event source are to be built from
this file. The point of it is the case a grid cannot hold: two events in
one cell that belong to two countries.
"""

from __future__ import annotations

import ast
import json
import sys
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

    def test_two_admin1_units_of_one_country_in_one_cell_and_month(
        self, tmp_path: Path,
    ) -> None:
        events = [
            (10.0, 10.0, "2024-01-05", 1, 7, 1, 10),
            (10.0, 10.0, "2024-01-06", 1, 5, 1, 11),
        ]
        out = compile_grid(_config(
            tmp_path, _source(tmp_path / "events.parquet", events),
        ))
        assert _rows(out) == {
            (1, 10, JAN): {"sb_count": 1, "sb_best": 7, "os_best": 0},
            (1, 11, JAN): {"sb_count": 1, "sb_best": 5, "os_best": 0},
        }

    def test_no_placed_row_gives_an_empty_table_with_its_columns(
        self, tmp_path: Path,
    ) -> None:
        events = [(10.0, 10.0, "2031-01-05", 1, 7, 1, 10)]
        out = compile_grid(_config(
            tmp_path, _source(tmp_path / "events.parquet", events),
        ))
        table = pq.read_table(out / UNIT_TABLE_NAME)
        assert table.num_rows == 0
        assert table.column_names == [
            *UNIT_FIELDS, "month_id", "sb_count", "sb_best", "os_best",
        ]

    def test_the_file_name_is_the_one_the_documents_state(self) -> None:
        assert UNIT_TABLE_NAME == "unit_month.parquet"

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
        assert metadata[b"source_digest"].decode() == compute_file_digest(
            tmp_path / "events.parquet",
        )
        assert provenance["source_digest"] == metadata[b"source_digest"].decode()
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

    @pytest.mark.parametrize("column", UNIT_FIELDS)
    def test_a_unit_code_that_is_missing_on_a_row(
        self, tmp_path: Path, column: str,
    ) -> None:
        source = _source(tmp_path / "events.parquet", **{
            column: pa.array([1, 2, 2, 1, 1, None], type=pa.int32()),
        })
        with pytest.raises(ValueError, match=f"{column}.*not an integer column"):
            compile_grid(_config(tmp_path, source))

    @pytest.mark.parametrize("values", [
        pa.array([1.0, 2.0, 2.0, 1.0, 1.0, -1.0]),
        pa.array(["1", "2", "2", "1", "1", "-1"]),
    ])
    def test_a_unit_column_that_is_not_an_integer_column(
        self, tmp_path: Path, values: pa.Array,
    ) -> None:
        source = _source(tmp_path / "events.parquet", unit_gaul0_code=values)
        with pytest.raises(ValueError, match="not an integer column"):
            compile_grid(_config(tmp_path, source))

    def test_an_admin1_unit_under_two_countries(self, tmp_path: Path) -> None:
        events = [*EVENTS, (-10.0, 100.0, "2024-06-01", 1, 1, 2, 10)]
        source = _source(tmp_path / "events.parquet", events)

        with pytest.raises(ValueError, match="admin-1 unit 10 has rows under"):
            compile_grid(_config(tmp_path, source))

    @pytest.mark.parametrize(("country", "admin1"), [(1, -1), (-1, 10)])
    def test_a_row_with_one_of_the_two_codes_and_not_the_other(
        self, tmp_path: Path, country: int, admin1: int,
    ) -> None:
        events = [*EVENTS, (-10.0, 100.0, "2024-06-01", 1, 1, country, admin1)]
        source = _source(tmp_path / "events.parquet", events)

        with pytest.raises(ValueError, match="both codes or neither"):
            compile_grid(_config(tmp_path, source))

    def test_a_refusal_leaves_the_earlier_output_as_it_was(
        self, tmp_path: Path,
    ) -> None:
        out = compile_grid(_config(tmp_path, _source(tmp_path / "events.parquet")))
        before = {p.name: p.read_bytes() for p in out.iterdir()}

        events = [*EVENTS, (-10.0, 100.0, "2024-06-01", 1, 1, 2, 10)]
        with pytest.raises(ValueError, match="admin-1 unit 10"):
            compile_grid(_config(
                tmp_path, _source(tmp_path / "second.parquet", events),
            ))

        assert {p.name: p.read_bytes() for p in out.iterdir()} == before

    def test_a_failed_write_leaves_no_grid_beside_an_older_table(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        out = compile_grid(_config(tmp_path, _source(tmp_path / "events.parquet")))
        assert (out / UNIT_TABLE_NAME).exists()

        def fails(*args: object, **kwargs: object) -> None:
            raise OSError("no space left on device")

        monkeypatch.setattr(pq, "write_table", fails)
        with pytest.raises(OSError, match="no space"):
            compile_grid(_config(
                tmp_path, tmp_path / "events.parquet",
                features=(FeatureSpec("sb_count", "count"),),
            ))

        assert not (out / UNIT_TABLE_NAME).exists()
        assert not (out / "provenance.json").exists()

    @pytest.mark.parametrize("fields", [
        ("unit_gaul0_code",), ("a", "a"), ("a", ""), ("a", "b", "c"),
        "ab", ["a", "b"], (1, 2),
        ("latitude", "b"), ("a", "longitude"), ("a", "date_start"),
    ])
    def test_unit_fields_that_are_not_two_different_columns(
        self, tmp_path: Path, fields: object,
    ) -> None:
        with pytest.raises(ValueError, match="two different columns"):
            _config(tmp_path, tmp_path / "events.parquet", unit_fields=fields)

    @pytest.mark.parametrize("strategy", ["max_field", "max_best"])
    def test_a_feature_that_does_not_add_up(
        self, tmp_path: Path, strategy: str,
    ) -> None:
        features = (*FEATURES, FeatureSpec("largest", strategy))
        with pytest.raises(ValueError, match=r"a count or a sum.*\['largest'\]"):
            _config(tmp_path, tmp_path / "events.parquet", features=features)
        # without the unit table a maximum is still allowed
        _config(
            tmp_path, tmp_path / "events.parquet", features=features,
            unit_fields=None,
        )

    def test_every_sum_and_count_strategy_is_allowed(self, tmp_path: Path) -> None:
        _config(tmp_path, tmp_path / "events.parquet", features=(
            FeatureSpec("a", "count"), FeatureSpec("b", "sum_field"),
            FeatureSpec("c", "sum_best"),
        ))

    def test_a_fill_value_other_than_zero(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="fill_value must be 0"):
            _config(tmp_path, tmp_path / "events.parquet", fill_value=-1.0)
        _config(
            tmp_path, tmp_path / "events.parquet", fill_value=-1.0,
            unit_fields=None,
        )

    @pytest.mark.parametrize("name", [*UNIT_FIELDS, "month_id"])
    def test_a_feature_named_like_a_key_column(
        self, tmp_path: Path, name: str,
    ) -> None:
        with pytest.raises(ValueError, match="named like a key column"):
            _config(
                tmp_path, tmp_path / "events.parquet",
                features=(FeatureSpec(name, "count"),),
            )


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


def _script(name: str):
    sys.path.insert(0, str(REPO / "scripts"))
    try:
        return __import__(name)
    finally:
        sys.path.remove(str(REPO / "scripts"))


class TestThePipelineAsksForIt:
    """Both event sources compile with their events' own units. Each
    script's compile is run on three rows, one country with two admin-1
    units, so a swapped or dropped pair of columns shows."""

    def _ucdp(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *flags: str,
    ) -> Path:
        source = tmp_path / "viewpoint.parquet"
        pq.write_table(pa.table({
            "latitude": [10.25] * 3, "longitude": [10.25] * 3,
            "date_month": ["2024-01-01"] * 3,
            "priogrid_gid": pa.array([144741] * 3, type=pa.int64()),
            "type_of_violence": [1, 1, 3], "best": [7, 5, 2],
            "unit_gaul0_code": pa.array([1, 1, 2], type=pa.int32()),
            "unit_gaul1_code": pa.array([10, 11, 20], type=pa.int32()),
        }), source)
        out = tmp_path / "out"
        monkeypatch.setattr(sys, "argv", [
            "compile_grid.py", "--source", str(source),
            "--output-dir", str(out),
            "--provenance-dir", str(tmp_path / "provenance"),
            "--start-year", "2024", "--end-year", "2024", *flags,
        ])
        assert _script("compile_grid").main() == 0
        return out

    def test_ucdp_with_the_flag(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        out = self._ucdp(tmp_path, monkeypatch, "--unit-table")

        rows = pq.read_table(out / UNIT_TABLE_NAME).to_pylist()
        assert [
            (r["unit_gaul0_code"], r["unit_gaul1_code"], r["month_id"],
             r["ged_sb_best"], r["ged_os_best"])
            for r in rows
        ] == [(1, 10, JAN, 7.0, 0.0), (1, 11, JAN, 5.0, 0.0), (2, 20, JAN, 0.0, 2.0)]

    def test_ucdp_without_the_flag(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        out = self._ucdp(tmp_path, monkeypatch)

        assert (out / "grid.npy").exists()
        assert not (out / UNIT_TABLE_NAME).exists()

    def test_acled_always(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.chdir(tmp_path)
        viewpoint = pa.table({
            "latitude": ["10.25", "10.25", "-10.25"],
            "longitude": ["10.25", "10.25", "100.25"],
            "event_date": ["2024-01-05", "2024-01-06", "2024-02-01"],
            "event_type": ["Battles", "Riots", "Battles"],
            "fatalities": [7, 0, 2],
            "unit_gaul0_code": pa.array([1, 1, 2], type=pa.int32()),
            "unit_gaul1_code": pa.array([10, 11, 20], type=pa.int32()),
        })
        # --skip-to compile wants the earlier steps' outputs to exist
        for name in (
            "data/raw/acled/acled_x.parquet",
            "data/consolidated/acled/acled_store.parquet",
            "data/viewpoint/acled_v1.parquet",
        ):
            (tmp_path / name).parent.mkdir(parents=True)
            pq.write_table(viewpoint, tmp_path / name)
        monkeypatch.setattr(sys, "argv", [
            "run_acled_pipeline.py", "--skip-to", "compile", "--force-no-lock",
            "--start-year", "2024", "--end-year", "2024",
        ])
        assert _script("run_acled_pipeline").main() == 0

        rows = pq.read_table(
            tmp_path / "data/compiled/acled" / UNIT_TABLE_NAME,
        ).to_pylist()
        assert [
            (r["unit_gaul0_code"], r["unit_gaul1_code"], r["month_id"],
             r["acled_count"], r["acled_fatalities"])
            for r in rows
        ] == [
            (1, 10, JAN, 1.0, 7.0), (1, 11, JAN, 1.0, 0.0),
            (2, 20, JAN + 1, 1.0, 2.0),
        ]

    def test_acled_asks_for_it_on_every_route_through_the_script(self) -> None:
        # The run above enters at the compile step. This reads the one
        # CompilationConfig call: the argument is the shared name, not an
        # expression that depends on how the script was started.
        tree = ast.parse((REPO / "scripts" / "run_acled_pipeline.py").read_text())
        calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and getattr(node.func, "id", None) == "CompilationConfig"
        ]
        assert len(calls) == 1
        passed = [k.value for k in calls[0].keywords if k.arg == "unit_fields"]
        assert [ast.unparse(value) for value in passed] == ["UNIT_COLUMNS"]

    def test_the_monthly_run_compiles_ucdp_once_and_with_the_flag(self) -> None:
        text = (REPO / "scripts" / "refresh_pipeline.sh").read_text()
        lines = [
            line.strip() for line in text.splitlines()
            if "scripts/compile_grid.py" in line
            and not line.lstrip().startswith("#")
        ]
        assert lines == [
            'uv run python scripts/compile_grid.py --source "$VIEWPOINT_PARQUET" '
            "--unit-table",
        ]
