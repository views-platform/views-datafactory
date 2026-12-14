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
CELL = box(0.0, 0.0, 0.5, 0.5)


def _locate(points: list[tuple[float, float]], polygons, units):
    lons = np.array([p[0] for p in points], dtype=float)
    lats = np.array([p[1] for p in points], dtype=float)
    gaul0, gaul1, distance = gen.locate_points(lons, lats, polygons, units)
    return list(zip(gaul0.tolist(), gaul1.tolist(), strict=True)), distance


class TestThePointDecidesNotTheCell:
    def test_a_point_in_a_inside_a_cell_that_is_mostly_b_gets_a(self) -> None:
        # The rule this replaces: the unit covering most of the cell.
        label_of_the_cell = max(
            (UNIT_A, UNIT_B),
            key=lambda u: CELL.intersection(POLY_A if u == UNIT_A else POLY_B).area,
        )
        assert label_of_the_cell == UNIT_B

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

    def test_two_units_equally_near_give_the_lower_code(self) -> None:
        west = box(-1.0, 0.0, -0.1, 0.5)
        east = box(0.1, 0.0, 1.0, 0.5)
        got, _ = _locate([(0.0, 0.25)], [east, west], [(7, 70), (3, 30)])
        assert got == [(3, 30)]

    def test_a_point_beyond_reach_has_no_unit(self) -> None:
        got, distance = _locate([(2.0, 0.25)], [POLY_A, POLY_B], [UNIT_A, UNIT_B])
        assert got == [(gen.NO_UNIT, gen.NO_UNIT)]
        assert np.isnan(distance[0])

    def test_the_reach_is_a_quarter_of_a_degree(self) -> None:
        got, _ = _locate(
            [(1.5 + 0.249, 0.25), (1.5 + 0.251, 0.25)],
            [POLY_A, POLY_B], [UNIT_A, UNIT_B],
        )
        assert got == [UNIT_B, (gen.NO_UNIT, gen.NO_UNIT)]

    def test_a_missing_coordinate_has_no_unit(self) -> None:
        got, _ = _locate(
            [(float("nan"), 0.25), (0.1, float("nan"))],
            [POLY_A, POLY_B], [UNIT_A, UNIT_B],
        )
        assert got == [(gen.NO_UNIT, gen.NO_UNIT)] * 2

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
    return {
        (r["latitude"], r["longitude"]): (r["unit_gaul0_code"], r["unit_gaul1_code"])
        for r in table
    }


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
            latitudes=[0.25, 0.25, 0.25, 0.25],
            longitudes=[0.1, 0.4, 1.6, 3.0],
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
        table = pq.read_table(units)
        # every point of the cell [0, 0.5] takes the cell's majority unit, B
        relabelled = [
            UNIT_B if lon < 0.5 else (g0, g1)
            for lon, g0, g1 in zip(
                table.column("longitude").to_pylist(),
                table.column("unit_gaul0_code").to_pylist(),
                table.column("unit_gaul1_code").to_pylist(), strict=True,
            )
        ]
        wrong = table.set_column(
            table.schema.get_field_index("unit_gaul0_code"), "unit_gaul0_code",
            pa.array([u[0] for u in relabelled], type=pa.int32()),
        ).set_column(
            table.schema.get_field_index("unit_gaul1_code"), "unit_gaul1_code",
            pa.array([u[1] for u in relabelled], type=pa.int32()),
        )
        pq.write_table(wrong, units)

        assert ver.main(["--units", str(units), "--gaul-l1", str(level1)]) == 1

    def test_it_fails_a_table_in_which_nothing_has_a_unit(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        level2, level1 = boundary_files
        units = self._table(tmp_path, level2)
        table = pq.read_table(units)
        none = pa.array([gen.NO_UNIT] * table.num_rows, type=pa.int32())
        for name in ("unit_gaul0_code", "unit_gaul1_code"):
            table = table.set_column(
                table.schema.get_field_index(name), name, none,
            )
        pq.write_table(table, units)

        assert ver.main(["--units", str(units), "--gaul-l1", str(level1)]) == 1

    def test_it_fails_when_the_reach_was_longer_than_it_says(
        self, tmp_path: Path, boundary_files: tuple[Path, Path],
    ) -> None:
        level2, level1 = boundary_files
        units = self._table(tmp_path, level2)
        table = pq.read_table(units)
        # the point 1.5 degrees from any unit is given the nearest one
        given = [
            UNIT_B if lon == 3.0 else (g0, g1)
            for lon, g0, g1 in zip(
                table.column("longitude").to_pylist(),
                table.column("unit_gaul0_code").to_pylist(),
                table.column("unit_gaul1_code").to_pylist(), strict=True,
            )
        ]
        for position, name in enumerate(("unit_gaul0_code", "unit_gaul1_code")):
            table = table.set_column(
                table.schema.get_field_index(name), name,
                pa.array([u[position] for u in given], type=pa.int32()),
            )
        pq.write_table(table, units)

        assert ver.main(["--units", str(units), "--gaul-l1", str(level1)]) == 1

    def test_a_border_drawn_a_few_metres_apart_is_too_close_to_call(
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

        assert ver.main(["--units", str(units), "--gaul-l1", str(level1)]) == 0
        assert ver.main(["--units", str(units), "--gaul-l1", str(level1),
                         "--too-close", "0.00001"]) == 1

    def test_the_drill_passes(self) -> None:
        assert ver.main(["--self-test"]) == 0
