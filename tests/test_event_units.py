"""The lookup from an event's coordinates to its GAUL country and admin-1 unit.

ADR-058, story 1a of #775. ``generate_event_units.py`` makes the table;
``verify_event_units.py`` checks it by a different route. The case that
matters most is the one the old rule got wrong: a point in country A
inside a grid cell most of which is country B. The label of the cell says
B. The point is in A.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import shapefile
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import generate_event_units as gen  # noqa: E402
import verify_event_units as ver  # noqa: E402

# One 0.5-degree cell, [0, 0.5] x [0, 0.5]. Country 1 covers 40% of it,
# country 2 covers 60% and runs on to the east.
UNIT_A = (1, 10)
UNIT_B = (2, 20)
POLY_A = box(0.0, 0.0, 0.2, 0.5)
POLY_B = box(0.2, 0.0, 1.5, 0.5)


def _locate(points: list[tuple[float, float]], polygons, units):
    lons = np.array([p[0] for p in points], dtype=float)
    lats = np.array([p[1] for p in points], dtype=float)
    gaul0, gaul1, distance = gen.locate_points(lons, lats, polygons, units)
    return list(zip(gaul0.tolist(), gaul1.tolist(), strict=True)), distance


class TestThePointDecidesNotTheCell:
    def test_a_point_in_a_inside_a_cell_that_is_mostly_b_gets_a(self) -> None:
        # The rule this replaces answers B: B covers 60% of the cell.
        units, distance = _locate([(0.1, 0.25)], [POLY_A, POLY_B], [UNIT_A, UNIT_B])

        assert units == [UNIT_A]
        assert distance[0] == 0.0

    def test_two_points_in_one_cell_can_have_two_countries(self) -> None:
        units, _ = _locate(
            [(0.1, 0.25), (0.4, 0.25)], [POLY_A, POLY_B], [UNIT_A, UNIT_B],
        )
        assert units == [UNIT_A, UNIT_B]


class TestPointsOnAndBetweenUnits:
    @pytest.mark.parametrize("order", [(0, 1), (1, 0)])
    def test_a_point_on_a_shared_boundary_goes_to_the_lower_code(
        self, order: tuple[int, int],
    ) -> None:
        polygons = [POLY_A, POLY_B]
        units = [UNIT_A, UNIT_B]
        got, _ = _locate(
            [(0.2, 0.25)],
            [polygons[i] for i in order],
            [units[i] for i in order],
        )
        assert got == [UNIT_A]

    def test_the_lower_admin1_code_wins_inside_one_country(self) -> None:
        got, _ = _locate(
            [(0.2, 0.25)], [POLY_B, POLY_A], [(1, 30), (1, 10)],
        )
        assert got == [(1, 10)]

    def test_a_point_just_offshore_takes_the_nearest_unit(self) -> None:
        got, distance = _locate([(1.6, 0.25)], [POLY_A, POLY_B], [UNIT_A, UNIT_B])
        assert got == [UNIT_B]
        assert distance[0] == pytest.approx(0.1)

    @pytest.mark.parametrize("lower_is", ["west", "east"])
    @pytest.mark.parametrize("west_first", [True, False])
    def test_two_units_equally_near_give_the_lower_code(
        self, lower_is: str, west_first: bool,
    ) -> None:
        west = box(-1.0, 0.0, -0.1, 0.5)
        east = box(0.1, 0.0, 1.0, 0.5)
        codes = {"west": (3, 30), "east": (7, 70)}
        if lower_is == "east":
            codes = {"west": (7, 70), "east": (3, 30)}
        polygons = [west, east] if west_first else [east, west]
        units = ([codes["west"], codes["east"]] if west_first
                 else [codes["east"], codes["west"]])
        got, _ = _locate([(0.0, 0.25)], polygons, units)
        assert got == [(3, 30)]

    @pytest.mark.parametrize("near_first", [True, False])
    def test_the_nearer_unit_wins_over_a_lower_code_that_is_farther(
        self, near_first: bool,
    ) -> None:
        # Both are within reach. "Lowest code within reach" would answer
        # the western unit; the nearest is the eastern one.
        west = box(-1.0, 0.0, -0.2, 0.5)   # 0.2 away, the lower code
        east = box(0.1, 0.0, 1.0, 0.5)     # 0.1 away
        polygons = [east, west] if near_first else [west, east]
        units = [(7, 70), (3, 30)] if near_first else [(3, 30), (7, 70)]
        got, distance = _locate([(0.0, 0.25)], polygons, units)
        assert got == [(7, 70)]
        assert distance[0] == pytest.approx(0.1)

    def test_a_point_beyond_reach_has_no_unit(self) -> None:
        got, distance = _locate([(2.0, 0.25)], [POLY_A, POLY_B], [UNIT_A, UNIT_B])
        assert got == [(gen.NO_UNIT, gen.NO_UNIT)]
        assert np.isnan(distance[0])

    def test_the_reach_is_a_quarter_of_a_degree(self) -> None:
        # exactly a quarter of a degree is in reach; a hair more is not
        got, _ = _locate(
            [(1.75, 0.25), (1.7502, 0.25)],
            [POLY_A, POLY_B], [UNIT_A, UNIT_B],
        )
        assert got == [UNIT_B, (gen.NO_UNIT, gen.NO_UNIT)]

    def test_a_polygon_that_crosses_itself_is_repaired_before_use(
        self, tmp_path: Path,
    ) -> None:
        path = tmp_path / "bowtie.shp"
        with shapefile.Writer(str(path), shapeType=shapefile.POLYGON) as writer:
            writer.field("gaul0_code", "N", 10)
            writer.field("gaul1_code", "N", 10)
            # a figure of eight: the ring crosses itself at (0.5, 0.5)
            writer.poly([[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]])
            writer.record(1, 10)

        polygons, units = gen.load_units(path, None)

        assert all(p.is_valid for p in polygons)
        assert units == [UNIT_A]

    def test_a_missing_coordinate_has_no_unit_and_shifts_no_other_row(self) -> None:
        got, distance = _locate(
            [(float("nan"), 0.25), (0.1, float("nan")), (0.4, 0.25),
             (1.6, 0.25), (0.1, 0.25)],
            [POLY_A, POLY_B], [UNIT_A, UNIT_B],
        )
        none = (gen.NO_UNIT, gen.NO_UNIT)
        assert got == [none, none, UNIT_B, UNIT_B, UNIT_A]
        assert distance[3] == pytest.approx(0.1)

    def test_a_point_inside_two_overlapping_units_gets_the_lower_code(self) -> None:
        got, _ = _locate(
            [(0.25, 0.25)],
            [box(0.2, 0.0, 1.5, 0.5), box(0.0, 0.0, 0.3, 0.5)],
            [UNIT_B, UNIT_A],
        )
        assert got == [UNIT_A]

    def test_a_code_too_large_for_the_table_is_refused(self) -> None:
        with pytest.raises(ValueError, match="32-bit"):
            _locate([(0.1, 0.25)], [POLY_A], [(2**31, 10)])

    def test_a_supplement_unit_with_a_negative_code_is_a_unit(self) -> None:
        got, _ = _locate([(0.1, 0.25)], [POLY_A], [(325, -3728)])
        assert got == [(325, -3728)]

    def test_no_polygons_and_no_points(self) -> None:
        got, _ = _locate([(0.1, 0.25)], [], [])
        assert got == [(gen.NO_UNIT, gen.NO_UNIT)]
        gaul0, gaul1, distance = gen.locate_points(
            np.array([]), np.array([]), [POLY_A], [UNIT_A],
        )
        assert len(gaul0) == len(gaul1) == len(distance) == 0


def _write_units_shapefile(path: Path, shapes: list[tuple[tuple[int, int], tuple]]):
    """A shapefile with the two code fields the loaders read."""
    with shapefile.Writer(str(path), shapeType=shapefile.POLYGON) as writer:
        writer.field("gaul0_code", "N", 10)
        writer.field("gaul1_code", "N", 10)
        for (gaul0, gaul1), (x0, y0, x1, y1) in shapes:
            # clockwise: the exterior ring of a shapefile polygon
            writer.poly([[[x0, y0], [x0, y1], [x1, y1], [x1, y0], [x0, y0]]])
            writer.record(gaul0, gaul1)
    return path


SHAPES = [(UNIT_A, (0.0, 0.0, 0.2, 0.5)), (UNIT_B, (0.2, 0.0, 1.5, 0.5))]


@pytest.fixture
def boundary_files(tmp_path: Path) -> tuple[Path, Path]:
    """Two files tracing the same two units, as GAUL's two levels do."""
    level2 = _write_units_shapefile(tmp_path / "level2.shp", SHAPES)
    level1 = _write_units_shapefile(tmp_path / "level1.shp", SHAPES)
    return level2, level1


def _write_store(path: Path, latitudes: list, longitudes: list) -> Path:
    pq.write_table(
        pa.table({"latitude": latitudes, "longitude": longitudes,
                  "best": list(range(len(latitudes)))}),
        path,
    )
    return path


def _rows(path: Path) -> dict[tuple, tuple[int, int]]:
    table = pq.read_table(path).to_pylist()
    rows = {
        (r["latitude"], r["longitude"]): (r["unit_gaul0_code"], r["unit_gaul1_code"])
        for r in table
    }
    assert len(rows) == len(table), "a coordinate appears on two rows"
    return rows


def _set_units(path: Path, change) -> None:
    """Rewrite the two code columns: ``change(row) -> (gaul0, gaul1)``."""
    table = pq.read_table(path)
    units = [change(row) for row in table.to_pylist()]
    for position, name in enumerate(("unit_gaul0_code", "unit_gaul1_code")):
        table = table.set_column(
            table.schema.get_field_index(name), name,
            pa.array([u[position] for u in units], type=pa.int32()),
        )
    pq.write_table(table, path)


def _keep(row: dict) -> tuple[int, int]:
    return row["unit_gaul0_code"], row["unit_gaul1_code"]


def _write_supplement(path: Path) -> Path:
    """An island east of both units that the shapefiles do not have."""
    import json

    path.write_text(json.dumps({"type": "FeatureCollection", "features": [{
        "type": "Feature",
        "properties": {"gaul0_code": 325, "gaul1_code": -3728},
        "geometry": {"type": "Polygon", "coordinates": [[
            [5.0, 0.0], [5.0, 0.5], [5.5, 0.5], [5.5, 0.0], [5.0, 0.0],
        ]]},
    }]}))
    return path


class TestTheTable:
    def test_one_row_per_distinct_coordinate_with_its_unit(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        level2, _ = boundary_files
        store = _write_store(
            tmp_path / "store.parquet",
            latitudes=[0.25, 0.25, 0.25, 0.25, None, 0.25],
            longitudes=[0.1, 0.1, 0.4, 3.0, 0.1, None],
        )
        out = tmp_path / "units.parquet"

        assert gen.main(["--store", str(store), "--out", str(out),
                         "--gaul-l2", str(level2)]) == 0

        assert _rows(out) == {
            (0.25, 0.1): UNIT_A,
            (0.25, 0.4): UNIT_B,
            (0.25, 3.0): (gen.NO_UNIT, gen.NO_UNIT),
        }

    def test_the_rows_are_sorted_so_two_runs_write_the_same_table(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        level2, _ = boundary_files
        rng = np.random.default_rng(0)
        lons = rng.uniform(0.0, 1.5, 400).round(3).tolist()
        lats = rng.uniform(0.0, 0.5, 400).round(3).tolist()
        store = _write_store(tmp_path / "store.parquet", lats, lons)
        out = tmp_path / "units.parquet"
        gen.main(["--store", str(store), "--out", str(out), "--gaul-l2", str(level2)])

        table = pq.read_table(out)
        keys = list(zip(table.column("latitude").to_pylist(),
                        table.column("longitude").to_pylist(), strict=True))
        assert keys == sorted(set(zip(lats, lons, strict=True)))

    def test_a_store_with_no_usable_coordinate_writes_nothing(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        level2, _ = boundary_files
        store = _write_store(tmp_path / "store.parquet", [None, None], [0.1, None])
        out = tmp_path / "units.parquet"
        out.write_bytes(b"the table of the last run")

        assert gen.main(["--store", str(store), "--out", str(out),
                         "--gaul-l2", str(level2)]) == 1
        assert out.read_bytes() == b"the table of the last run"

    def test_a_supplement_unit_is_found_only_with_the_supplement(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        level2, level1 = boundary_files
        supplement = _write_supplement(tmp_path / "supplement.geojson")
        store = _write_store(tmp_path / "store.parquet", [0.25, 0.25], [0.1, 5.2])
        out = tmp_path / "units.parquet"

        gen.main(["--store", str(store), "--out", str(out), "--gaul-l2", str(level2)])
        assert _rows(out)[(0.25, 5.2)] == (gen.NO_UNIT, gen.NO_UNIT)

        gen.main(["--store", str(store), "--out", str(out),
                  "--gaul-l2", str(level2), "--supplement", str(supplement)])
        assert _rows(out)[(0.25, 5.2)] == (325, -3728)
        assert ver.main(["--units", str(out), "--gaul-l1", str(level1),
                         "--supplement", str(supplement)]) == 0
        assert ver.main(["--units", str(out), "--gaul-l1", str(level1)]) == 1

    def test_string_coordinates_stay_strings(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        level2, _ = boundary_files
        store = _write_store(
            tmp_path / "store.parquet",
            latitudes=["0.2500", "0.25", "not a number"],
            longitudes=["0.1000", "0.4", "0.1"],
        )
        out = tmp_path / "units.parquet"

        assert gen.main(["--store", str(store), "--out", str(out),
                         "--gaul-l2", str(level2)]) == 0

        assert _rows(out) == {
            ("0.2500", "0.1000"): UNIT_A,
            ("0.25", "0.4"): UNIT_B,
            ("not a number", "0.1"): (gen.NO_UNIT, gen.NO_UNIT),
        }

    def test_it_names_the_boundary_file_it_was_made_from(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        from datafactory_provenance import compute_file_digest

        level2, _ = boundary_files
        store = _write_store(tmp_path / "store.parquet", [0.25], [0.1])
        out = tmp_path / "units.parquet"
        gen.main(["--store", str(store), "--out", str(out), "--gaul-l2", str(level2)])

        meta = {k.decode(): v.decode()
                for k, v in pq.read_schema(out).metadata.items()}
        assert meta["gaul_l2_digest"] == compute_file_digest(level2)
        assert meta["supplement_digest"] == ""
        assert float(meta["max_distance_deg"]) == gen.MAX_DISTANCE_DEG


class TestTheCheck:
    def _table(self, tmp_path: Path, level2: Path) -> Path:
        store = _write_store(
            tmp_path / "store.parquet",
            latitudes=[0.25, 0.25, 0.25, 0.25, 0.25],
            longitudes=[0.1, 0.4, 1.6, 2.0, 3.0],
        )
        out = tmp_path / "units.parquet"
        gen.main(["--store", str(store), "--out", str(out), "--gaul-l2", str(level2)])
        return out

    def test_it_passes_the_generated_table(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        level2, level1 = boundary_files
        units = self._table(tmp_path, level2)
        assert ver.main(["--units", str(units), "--gaul-l1", str(level1)]) == 0

    def test_it_fails_a_table_made_from_the_label_of_the_cell(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        level2, level1 = boundary_files
        units = self._table(tmp_path, level2)
        # every point of the cell [0, 0.5] takes the cell's majority unit, B
        _set_units(units, lambda r: UNIT_B if r["longitude"] < 0.5 else _keep(r))

        assert ver.main(["--units", str(units), "--gaul-l1", str(level1)]) == 1

    def test_it_fails_the_right_country_with_the_wrong_admin1_unit(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        level2, level1 = boundary_files
        units = self._table(tmp_path, level2)
        _set_units(units, lambda r: (1, 99) if r["longitude"] == 0.1 else _keep(r))

        assert ver.main(["--units", str(units), "--gaul-l1", str(level1)]) == 1

    def test_it_fails_an_empty_table(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        level2, level1 = boundary_files
        units = self._table(tmp_path, level2)
        pq.write_table(pq.read_table(units).slice(0, 0), units)

        assert ver.main(["--units", str(units), "--gaul-l1", str(level1)]) == 1

    def test_it_fails_a_coordinate_that_appears_twice(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        level2, level1 = boundary_files
        units = self._table(tmp_path, level2)
        table = pq.read_table(units)
        pq.write_table(pa.concat_tables([table, table.slice(0, 1)]), units)

        assert ver.main(["--units", str(units), "--gaul-l1", str(level1)]) == 1

    def test_it_fails_when_the_reach_was_longer_than_it_says(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        level2, level1 = boundary_files
        units = self._table(tmp_path, level2)
        # the point half a degree from any unit is given the nearest one
        assert _rows(units)[(0.25, 2.0)] == (gen.NO_UNIT, gen.NO_UNIT)
        _set_units(units, lambda r: UNIT_B if r["longitude"] == 2.0 else _keep(r))

        assert ver.main(["--units", str(units), "--gaul-l1", str(level1)]) == 1

    def test_it_fails_a_point_in_reach_that_was_given_no_unit(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        level2, level1 = boundary_files
        units = self._table(tmp_path, level2)
        none = (gen.NO_UNIT, gen.NO_UNIT)
        _set_units(units, lambda r: none if r["longitude"] == 1.6 else _keep(r))

        assert ver.main(["--units", str(units), "--gaul-l1", str(level1)]) == 1

    def test_it_reads_string_coordinates(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        level2, level1 = boundary_files
        store = _write_store(
            tmp_path / "store.parquet", ["0.25", "0.25"], ["0.1", "0.4"],
        )
        units = tmp_path / "units.parquet"
        gen.main(["--store", str(store), "--out", str(units), "--gaul-l2", str(level2)])
        assert ver.main(["--units", str(units), "--gaul-l1", str(level1)]) == 0

        _set_units(units, lambda r: UNIT_B)
        assert ver.main(["--units", str(units), "--gaul-l1", str(level1)]) == 1

    def test_a_unit_in_two_pieces_is_measured_to_its_nearest_piece(self) -> None:
        # The point is 0.1 from unit C and 0.1004 from the eastern piece
        # of unit A, whose western piece is 5 degrees away. With A in the
        # table that is too close to call; measured to the western piece
        # it would be a plain difference.
        unit_c = (3, 30)
        polygons = [POLY_A, box(5.7004, 0.0, 6.0, 0.5), box(5.0, 0.0, 5.5, 0.5)]
        units = [UNIT_A, UNIT_A, unit_c]
        findings = ver.check_table(
            np.array([5.6]), np.array([0.25]), [UNIT_A], polygons, units,
        )
        assert [f["status"] for f in findings] == ["too_close"]

    def test_it_fails_a_unit_on_a_row_whose_coordinate_cannot_be_read(self) -> None:
        findings = ver.check_table(
            np.array([np.nan]), np.array([0.25]), [UNIT_A], [POLY_A], [UNIT_A],
        )
        assert [f["status"] for f in findings] == ["differs"]

    def test_a_border_drawn_half_a_kilometre_apart_is_a_difference(
        self, tmp_path: Path,
    ) -> None:
        level2 = _write_units_shapefile(tmp_path / "level2.shp", SHAPES)
        level1 = _write_units_shapefile(tmp_path / "level1.shp", [
            (UNIT_A, (0.0, 0.0, 0.205, 0.5)), (UNIT_B, (0.205, 0.0, 1.5, 0.5)),
        ])
        store = _write_store(tmp_path / "store.parquet", [0.25], [0.2001])
        units = tmp_path / "units.parquet"
        gen.main(["--store", str(store), "--out", str(units), "--gaul-l2", str(level2)])

        assert ver.main(["--units", str(units), "--gaul-l1", str(level1),
                         "--max-too-close", "1"]) == 1

    def test_a_failed_drill_stops_a_real_check(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        level2, level1 = boundary_files
        units = self._table(tmp_path, level2)
        monkeypatch.setattr(ver, "_self_test", lambda: 1)

        assert ver.main(["--units", str(units), "--gaul-l1", str(level1)]) == 1

    def test_a_border_drawn_a_few_metres_apart_is_counted_and_bounded(
        self, tmp_path: Path,
    ) -> None:
        level2 = _write_units_shapefile(tmp_path / "level2.shp", SHAPES)
        # level 1 puts the shared border 0.0002 degrees further east
        level1 = _write_units_shapefile(tmp_path / "level1.shp", [
            (UNIT_A, (0.0, 0.0, 0.2002, 0.5)), (UNIT_B, (0.2002, 0.0, 1.5, 0.5)),
        ])
        store = _write_store(tmp_path / "store.parquet", [0.25], [0.2001])
        units = tmp_path / "units.parquet"
        gen.main(["--store", str(store), "--out", str(units), "--gaul-l2", str(level2)])
        assert _rows(units) == {(0.25, 0.2001): UNIT_B}
        check = ["--units", str(units), "--gaul-l1", str(level1)]

        # too close to call, and none is allowed unless stated
        assert ver.main(check) == 1
        assert ver.main([*check, "--max-too-close", "1"]) == 0
        # with a tighter tolerance it is a plain difference
        assert ver.main([*check, "--max-too-close", "1",
                         "--too-close", "0.00001"]) == 1

    def test_the_drill_passes(self) -> None:
        assert ver.main(["--self-test"]) == 0
