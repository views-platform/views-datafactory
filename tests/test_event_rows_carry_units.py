"""Every event row carries the GAUL country and admin-1 unit of its own
coordinates (ADR-058, story 1b of #775).

The builders do not compute the unit; they read the table that
``scripts/generate_event_units.py`` wrote and look each row up by its
coordinates. What matters here is that the answer comes from that table
and from nothing else, that every row gets one, and that a row the table
does not know stops the build.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from datafactory_provenance import compute_file_digest
from datafactory_viewpoint.builders.acled_v1 import (
    AcledViewpointConfig,
    build_acled_v1,
)
from datafactory_viewpoint.builders.ucdp_v1 import build_ucdp_v1
from datafactory_viewpoint.event_units import (
    NO_UNIT,
    UNIT_COLUMNS,
    attach_event_units,
    load_event_units,
)
from datafactory_viewpoint.viewpoint_config import ViewpointConfig

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import generate_synthetic_data as synthetic  # noqa: E402

COUNTRY_A = (101, 1010)
COUNTRY_B = (202, 2020)


def _write_units(path: Path, rows: dict[tuple, tuple[int, int]]) -> Path:
    keys = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({
        "latitude": [k[0] for k in keys],
        "longitude": [k[1] for k in keys],
        "unit_gaul0_code": pa.array([rows[k][0] for k in keys], type=pa.int32()),
        "unit_gaul1_code": pa.array([rows[k][1] for k in keys], type=pa.int32()),
        "unit_distance_deg": [0.0] * len(keys),
    }), path)
    return path


def _units_of(path: Path) -> list[tuple[int, int]]:
    table = pq.read_table(path, columns=list(UNIT_COLUMNS))
    for name in UNIT_COLUMNS:
        column = table.column(name)
        assert column.type == pa.int32()
        assert column.null_count == 0
    return list(zip(
        table.column(UNIT_COLUMNS[0]).to_pylist(),
        table.column(UNIT_COLUMNS[1]).to_pylist(),
        strict=True,
    ))


class TestTheLookup:
    def test_each_row_gets_the_unit_of_its_own_coordinate(self) -> None:
        table = pa.table({"latitude": [1.0, 2.0, 1.0], "longitude": [5.0, 6.0, 5.0]})
        units = {(1.0, 5.0): COUNTRY_A, (2.0, 6.0): COUNTRY_B}

        out, n_without = attach_event_units(table, units)

        assert out.column("unit_gaul0_code").to_pylist() == [101, 202, 101]
        assert out.column("unit_gaul1_code").to_pylist() == [1010, 2020, 1010]
        assert n_without == 0

    def test_a_row_without_a_coordinate_has_no_unit_and_is_not_looked_up(
        self,
    ) -> None:
        table = pa.table({
            "latitude": [None, 1.0, float("nan"), 1.0],
            "longitude": [5.0, None, 5.0, 5.0],
        })

        out, n_without = attach_event_units(table, {(1.0, 5.0): COUNTRY_A})

        assert out.column("unit_gaul0_code").to_pylist() == [
            NO_UNIT, NO_UNIT, NO_UNIT, 101,
        ]
        assert n_without == 3

    def test_a_coordinate_the_table_does_not_know_stops_the_build(self) -> None:
        table = pa.table({"latitude": [1.0, 9.0, 9.0], "longitude": [5.0, 9.0, 9.0]})

        with pytest.raises(ValueError, match=r"2 rows \(1 distinct"):
            attach_event_units(table, {(1.0, 5.0): COUNTRY_A})

    def test_string_coordinates_are_looked_up_as_they_are_stored(self) -> None:
        table = pa.table({"latitude": ["1.50", "1.5"], "longitude": ["5.0", "5.0"]})
        units = {("1.50", "5.0"): COUNTRY_A, ("1.5", "5.0"): COUNTRY_B}

        out, _ = attach_event_units(table, units)

        assert out.column("unit_gaul0_code").to_pylist() == [101, 202]

    def test_a_coordinate_the_table_gives_no_unit_is_found_not_refused(
        self,
    ) -> None:
        # At sea: the table holds the coordinate, with no unit. That is an
        # answer. Only a coordinate the table does not hold stops the build.
        table = pa.table({"latitude": [1.0, 3.0], "longitude": [5.0, 60.0]})
        units = {(1.0, 5.0): COUNTRY_A, (3.0, 60.0): (NO_UNIT, NO_UNIT)}

        out, n_without = attach_event_units(table, units)

        assert out.column("unit_gaul0_code").to_pylist() == [101, NO_UNIT]
        assert n_without == 1

    def test_it_will_not_overwrite_the_columns(self) -> None:
        table = pa.table({
            "latitude": [1.0], "longitude": [5.0], "unit_gaul0_code": [7],
        })
        with pytest.raises(ValueError, match="already has"):
            attach_event_units(table, {(1.0, 5.0): COUNTRY_A})


class TestReadingTheTable:
    def test_a_missing_table_names_the_script_that_makes_it(
        self, tmp_path: Path,
    ) -> None:
        with pytest.raises(FileNotFoundError, match="generate_event_units"):
            load_event_units(tmp_path / "nothing.parquet")

    def test_a_coordinate_with_two_different_units_is_refused(
        self, tmp_path: Path,
    ) -> None:
        path = tmp_path / "units.parquet"
        pq.write_table(pa.table({
            "latitude": [1.0, 1.0], "longitude": [5.0, 5.0],
            "unit_gaul0_code": pa.array([101, 202], type=pa.int32()),
            "unit_gaul1_code": pa.array([1010, 2020], type=pa.int32()),
        }), path)
        with pytest.raises(ValueError, match="two different units"):
            load_event_units(path)

    def test_zero_and_minus_zero_are_one_place(self, tmp_path: Path) -> None:
        # The table keeps 0.0 and -0.0 as two rows; a lookup sees one key.
        path = tmp_path / "units.parquet"
        pq.write_table(pa.table({
            "latitude": [0.0, -0.0], "longitude": [5.0, 5.0],
            "unit_gaul0_code": pa.array([101, 101], type=pa.int32()),
            "unit_gaul1_code": pa.array([1010, 1010], type=pa.int32()),
        }), path)

        units = load_event_units(path)

        table = pa.table({"latitude": [-0.0, 0.0], "longitude": [5.0, 5.0]})
        out, _ = attach_event_units(table, units)
        assert out.column("unit_gaul0_code").to_pylist() == [101, 101]

    def test_a_row_without_a_code_is_refused(self, tmp_path: Path) -> None:
        path = tmp_path / "units.parquet"
        pq.write_table(pa.table({
            "latitude": [1.0], "longitude": [5.0],
            "unit_gaul0_code": pa.array([None], type=pa.int32()),
            "unit_gaul1_code": pa.array([1010], type=pa.int32()),
        }), path)
        with pytest.raises(ValueError, match="without a code"):
            load_event_units(path)


def _ucdp_event(event_id: int, latitude, longitude, **fields) -> dict:
    event = {
        "id": event_id, "country_id": 200, "country": "Sudan",
        "latitude": latitude, "longitude": longitude,
        "date_start": "2023-06-15", "date_end": "2023-06-15", "date_prec": 1,
        "best": 10, "low": 5, "high": 15, "type_of_violence": 1,
        "where_prec": 1, "priogrid_gid": 150000,
        "_source_type": "annual", "_source_version": "25.1",
        "_ingested_at": "2026-03-21T10:00:00Z",
    }
    event.update(fields)
    return event


def _write_ucdp_store(path: Path, events: list[dict]) -> Path:
    fields = sorted({k for ev in events for k in ev})
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({
        f: pa.array([ev.get(f) for ev in events], from_pandas=True)
        for f in fields
    }), path)
    return path


def _ucdp_config(tmp_path: Path, store: Path, units: Path | None, **kwargs):
    return ViewpointConfig(
        consolidated_path=store,
        output_path=tmp_path / "viewpoint" / "ucdp.parquet",
        ledger_path=tmp_path / "provenance" / "ledger.jsonl",
        event_units_path=units,
        **{"spatial_distribution_strategy": "passthrough", **kwargs},
    )


class TestTheUcdpBuilder:
    def test_two_events_in_one_cell_keep_their_own_countries(
        self, tmp_path: Path,
    ) -> None:
        # One grid cell, two events, two countries. A unit taken from the
        # cell would have to give both the same answer.
        cell = 150000
        store = _write_ucdp_store(tmp_path / "store.parquet", [
            _ucdp_event(1, 4.10, 31.10, priogrid_gid=cell),
            _ucdp_event(2, 4.40, 31.40, priogrid_gid=cell),
        ])
        units = _write_units(tmp_path / "units.parquet", {
            (4.10, 31.10): COUNTRY_A, (4.40, 31.40): COUNTRY_B,
        })
        config = _ucdp_config(tmp_path, store, units)

        build_ucdp_v1(config)

        rows = pq.read_table(config.output_path).sort_by("id")
        assert rows.column("priogrid_gid").to_pylist() == [cell, cell]
        assert sorted(_units_of(config.output_path)) == [COUNTRY_A, COUNTRY_B]
        assert list(zip(
            rows.column("unit_gaul0_code").to_pylist(),
            rows.column("unit_gaul1_code").to_pylist(), strict=True,
        )) == [COUNTRY_A, COUNTRY_B]

    @pytest.mark.parametrize("annual_is_in", ["A", "B"])
    def test_the_surviving_version_of_an_event_keeps_its_own_unit(
        self, tmp_path: Path, annual_is_in: str,
    ) -> None:
        # Two versions of one event at two coordinates, in two countries.
        # The annual release survives; its coordinate decides.
        coordinate = {"A": (4.10, 31.10), "B": (7.70, 30.30)}
        other = "B" if annual_is_in == "A" else "A"
        store = _write_ucdp_store(tmp_path / "store.parquet", [
            _ucdp_event(1, *coordinate[other],
                        _source_type="candidate", _source_version="23.0.6"),
            _ucdp_event(1, *coordinate[annual_is_in]),
            _ucdp_event(2, *coordinate[other]),
        ])
        units = _write_units(tmp_path / "units.parquet", {
            coordinate["A"]: COUNTRY_A, coordinate["B"]: COUNTRY_B,
        })
        config = _ucdp_config(tmp_path, store, units,
                              filter_stale_versions=False)

        build_ucdp_v1(config)

        rows = pq.read_table(config.output_path).sort_by("id")
        assert rows.column("id").to_pylist() == [1, 2]
        assert rows.column("latitude").to_pylist()[0] == coordinate[annual_is_in][0]
        want = {"A": COUNTRY_A, "B": COUNTRY_B}
        assert list(zip(
            rows.column("unit_gaul0_code").to_pylist(),
            rows.column("unit_gaul1_code").to_pylist(), strict=True,
        )) == [want[annual_is_in], want[other]]

    def test_every_row_of_an_event_split_over_months_carries_them(
        self, tmp_path: Path,
    ) -> None:
        store = _write_ucdp_store(tmp_path / "store.parquet", [
            _ucdp_event(1, 4.10, 31.10, best=90, date_prec=5,
                        date_start="2023-01-01", date_end="2023-03-31"),
        ])
        units = _write_units(tmp_path / "units.parquet", {(4.10, 31.10): COUNTRY_A})
        config = _ucdp_config(tmp_path, store, units,
                              distribution_strategy="ceil_split")

        result = build_ucdp_v1(config)

        assert result.n_events_output == 3
        assert _units_of(config.output_path) == [COUNTRY_A] * 3

    def test_every_share_of_a_spread_event_carries_them(
        self, tmp_path: Path,
    ) -> None:
        gaul = synthetic.write_synthetic_gaul(tmp_path / "gaul_admin")
        store = tmp_path / "events.parquet"
        events = synthetic.write_synthetic_ucdp_events(store)
        units = synthetic.write_synthetic_event_units(
            tmp_path / "units.parquet", events,
        )
        config = _ucdp_config(
            tmp_path, store, units,
            spatial_distribution_strategy="proportional",
            gaul0_crosswalk_path=gaul["gaul0_code"],
            gaul1_crosswalk_path=gaul["gaul1_code"],
        )

        build_ucdp_v1(config)

        table = pq.read_table(config.output_path)
        shares = table.filter(
            pa.compute.equal(table.column("id"), synthetic.COUNTRY_EVENT_ID),
        )
        assert shares.num_rows > 1, "premise: the country event was spread"
        assert set(_units_of(config.output_path)) <= {
            (synthetic.GAUL0_CODE, synthetic.GAUL1_CODE_A),
            (synthetic.GAUL0_CODE, synthetic.GAUL1_CODE_B),
        }
        assert set(shares.column("unit_gaul0_code").to_pylist()) == {
            synthetic.GAUL0_CODE,
        }

    def test_a_row_without_coordinates_has_no_unit(self, tmp_path: Path) -> None:
        store = _write_ucdp_store(tmp_path / "store.parquet", [
            _ucdp_event(1, 4.10, 31.10),
            _ucdp_event(2, None, None),
        ])
        units = _write_units(tmp_path / "units.parquet", {(4.10, 31.10): COUNTRY_A})
        config = _ucdp_config(tmp_path, store, units)

        build_ucdp_v1(config)

        rows = pq.read_table(config.output_path).sort_by("id")
        assert rows.column("unit_gaul0_code").to_pylist() == [101, NO_UNIT]
        entry = json.loads(config.ledger_path.read_text().splitlines()[-1])
        assert entry["n_input_rows_without_unit"] == 1
        assert entry["event_units_digest"] == compute_file_digest(units)
        assert entry["event_units_digest"] != compute_file_digest(store)

    def test_a_table_made_from_another_store_stops_the_build(
        self, tmp_path: Path,
    ) -> None:
        store = _write_ucdp_store(tmp_path / "store.parquet", [
            _ucdp_event(1, 4.10, 31.10), _ucdp_event(2, 7.70, 30.30),
        ])
        units = _write_units(tmp_path / "units.parquet", {(4.10, 31.10): COUNTRY_A})
        config = _ucdp_config(tmp_path, store, units)

        with pytest.raises(ValueError, match="not in the event-units table"):
            build_ucdp_v1(config)
        assert not config.output_path.exists()

    def test_without_a_table_the_rows_have_no_unit_columns(
        self, tmp_path: Path,
    ) -> None:
        store = _write_ucdp_store(tmp_path / "store.parquet", [
            _ucdp_event(1, 4.10, 31.10),
        ])
        config = _ucdp_config(tmp_path, store, None)

        build_ucdp_v1(config)

        names = pq.read_schema(config.output_path).names
        assert not set(UNIT_COLUMNS) & set(names)


def _write_acled_store(path: Path, latitudes: list, longitudes: list) -> Path:
    n = len(latitudes)
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({
        "event_id_cnty": [f"SOM{i:04d}" for i in range(n)],
        "event_date": ["2020-05-17"] * n,
        "event_type": ["Battles"] * n,
        "sub_event_type": ["Armed clash"] * n,
        "actor1": ["A"] * n, "actor2": ["B"] * n,
        "country": ["Somalia"] * n, "admin1": ["Banadir"] * n,
        "latitude": latitudes, "longitude": longitudes,
        "fatalities": list(range(n)),
        "notes": [""] * n, "source": ["Test"] * n,
        "source_scale": ["National"] * n,
        "_source_type": ["acled"] * n, "_source_version": ["2020_2020"] * n,
        "_ingested_at": ["2026-01-01T00:00:00Z"] * n,
        "_harvest_digest": ["abc123"] * n,
        "_harvest_timestamp": ["2026-01-01T00:00:00Z"] * n,
    }), path)
    return path


class TestTheAcledBuilder:
    def _config(self, tmp_path: Path, store: Path, units: Path | None):
        return AcledViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "viewpoint" / "acled.parquet",
            ledger_path=tmp_path / "provenance" / "acled.jsonl",
            event_units_path=units,
        )

    def test_rows_with_string_coordinates_carry_their_own_unit(
        self, tmp_path: Path,
    ) -> None:
        store = _write_acled_store(
            tmp_path / "store.parquet",
            latitudes=["2.0500", "2.4", None], longitudes=["45.1", "45.4", "45.1"],
        )
        units = _write_units(tmp_path / "units.parquet", {
            ("2.0500", "45.1"): COUNTRY_A, ("2.4", "45.4"): COUNTRY_B,
        })
        config = self._config(tmp_path, store, units)

        build_acled_v1(config)

        none = (NO_UNIT, NO_UNIT)
        assert _units_of(config.output_path) == [COUNTRY_A, COUNTRY_B, none]
        entry = json.loads(config.ledger_path.read_text().splitlines()[-1])
        assert entry["n_input_rows_without_unit"] == 1
        assert entry["event_units_digest"] == compute_file_digest(units)
        assert entry["event_units_digest"] != compute_file_digest(store)

    def test_a_table_made_from_another_store_stops_the_build(
        self, tmp_path: Path,
    ) -> None:
        store = _write_acled_store(
            tmp_path / "store.parquet", ["2.05", "9.9"], ["45.1", "9.9"],
        )
        units = _write_units(tmp_path / "units.parquet", {("2.05", "45.1"): COUNTRY_A})
        config = self._config(tmp_path, store, units)

        with pytest.raises(ValueError, match="not in the event-units table"):
            build_acled_v1(config)
        assert not config.output_path.exists()

    def test_without_a_table_the_rows_have_no_unit_columns(
        self, tmp_path: Path,
    ) -> None:
        store = _write_acled_store(tmp_path / "store.parquet", ["2.05"], ["45.1"])
        config = self._config(tmp_path, store, None)

        build_acled_v1(config)

        names = pq.read_schema(config.output_path).names
        assert not set(UNIT_COLUMNS) & set(names)
