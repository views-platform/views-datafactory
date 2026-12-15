"""The label generator from end to end and at its edges (ADR-039 as amended
on 2026-12-14, ADR-058 clause 1): ``main`` on a small shapefile written in
the test, the area on the sphere, small real differences, a speck of land,
and the lines around the check in the monthly run.

Each test fails when the line it names is weakened; they close the gaps an
independent mutation audit of the first version found. The rule itself is
tested in ``tests/test_area_majority.py`` (``TestCountryFirst``).
"""

from __future__ import annotations

import importlib.util
import math
from pathlib import Path

import pyarrow.parquet as pq
import pytest
import shapefile as shp
from shapely.geometry import Polygon, box

REPO = Path(__file__).resolve().parent.parent
GEN_PATH = REPO / "scripts" / "generate_area_majority_gaul.py"
SH_PATH = REPO / "scripts" / "refresh_pipeline.sh"


def _gen():
    spec = importlib.util.spec_from_file_location("gen_under_test", GEN_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CELL = (1, 0.25, 0.25)


def _strip(x0, x1):
    return box(x0, 0.0, x1, 0.5)


# --- 1. main() passes each polygon's three codes, in the right order --------


def _write_inputs(tmp: Path, polys, units):
    l2 = tmp / "shapefiles" / "GAUL_2024_L2"
    l2.mkdir(parents=True)
    with shp.Writer(str(l2 / "GAUL_2024_L2")) as w:
        w.field("iso3_code", "C", 3)
        w.field("gaul0_code", "N", 10, 0)
        w.field("gaul0_name", "C", 100)
        w.field("gaul1_code", "N", 10, 0)
        w.field("gaul1_name", "C", 100)
        w.field("gaul2_code", "N", 10, 0)
        w.field("gaul2_name", "C", 100)
        for poly, (c0, c1, c2) in zip(polys, units, strict=True):
            w.poly([list(poly.exterior.coords)[::-1]])  # pyshp: clockwise = outer ring
            w.record(
                f"X{c0}", c0, f"country {c0}", c1, f"unit {c1}", c2, f"district {c2}"
            )
    cent = tmp / "cent"
    cent.mkdir()
    with shp.Writer(str(cent / "priogrid_centroid")) as w:
        w.field("gid", "N", 10, 0)
        w.point(CELL[1], CELL[2])
        w.record(CELL[0])
    return tmp / "shapefiles", cent / "priogrid_centroid.shp"


def test_main_labels_by_country_first_with_the_codes_in_their_places(tmp_path):
    # Country 9: one unit, one district, 40%. Country 5: two units of 30%
    # each. The single largest district is country 9's; the largest admin-1
    # unit is country 9's too; only the country sum gives 5.
    polys = [_strip(0, 0.2), _strip(0.2, 0.35), _strip(0.35, 0.5)]
    units = [(9, 90, 900), (5, 51, 510), (5, 50, 500)]
    cache, centroids = _write_inputs(tmp_path, polys, units)
    out = tmp_path / "out"
    _gen().main(
        data_dir=out,
        cache_dir=cache,
        centroid_path=centroids,
        ledger_path=tmp_path / "ledger.jsonl",
    )
    got = tuple(
        pq.read_table(out / f"{name}.parquet").column("value").to_pylist()[0]
        for name in ("gaul0_code", "gaul1_code", "gaul2_code")
    )
    assert got == (5, 50, 500)


# --- 2. the projection is an equal-area one, and curved edges are followed --


@pytest.mark.parametrize("lat", [-75.0, -30.0, 30.0, 45.0, 60.0, 75.0, 85.0])
def test_ground_area_of_a_box_is_its_area_on_the_sphere(lat):
    g = _gen()
    here = g._ground_area(box(10, lat, 10.5, lat + 0.5))
    equator = g._ground_area(box(10, 0, 10.5, 0.5))
    exact = (
        math.sin(math.radians(lat + 0.5)) - math.sin(math.radians(lat))
    ) / math.sin(math.radians(0.5))
    assert here / equator == pytest.approx(exact, rel=1e-9)


def test_a_diagonal_edge_is_followed_not_cut_straight():
    g = _gen()
    # Half of a cell at 60 north, below its diagonal. On the sphere it is
    # 50.126% of the cell (the southern part of a cell is larger); a
    # projection of the three corners alone gives 50.000%.
    lower = Polygon([(10, 60), (10.5, 60), (10.5, 60.5)])
    share = g._ground_area(lower) / g._ground_area(box(10, 60, 10.5, 60.5))
    lo, hi = math.radians(60), math.radians(60.5)
    # exact: the mean of sin(latitude) along the diagonal, less sin(lo)
    exact = ((math.cos(lo) - math.cos(hi)) / (hi - lo) - math.sin(lo)) / (
        math.sin(hi) - math.sin(lo)
    )
    assert 0.5012 < exact < 0.5013
    assert share == pytest.approx(exact, abs=1e-5)


def test_the_larger_half_on_the_ground_wins_a_diagonal_split():
    cpm = _gen()._compute_cell_polygon_map
    lower = Polygon([(10, 60), (10.5, 60), (10.5, 60.5)])  # larger on the ground
    upper = Polygon([(10, 60), (10.5, 60.5), (10, 60.5)])  # the lower code
    result = cpm([(1, 10.25, 60.25)], [upper, lower], [(5, 50, 500), (9, 90, 900)])
    assert result[1] == 1


# --- 3. a real difference is not a tie ---------------------------------------


@pytest.mark.parametrize("edge", [0.2500025, 0.250000002])
def test_a_small_real_difference_is_decided_by_area_not_by_code(edge):
    # The smallest lead on the real tables is 2.2e-5 of the winner's area
    # (measured 2026-12-15). The first case is that size; the second is
    # 1.6e-8, still far above float noise. The larger unit has the higher code.
    cpm = _gen()._compute_cell_polygon_map
    result = cpm(
        [CELL], [_strip(0, edge), _strip(edge, 0.5)], [(9, 90, 900), (3, 30, 300)]
    )
    assert result[1] == 0


# --- 4. any overlap at all labels a cell, on both paths ----------------------


def test_a_cell_with_a_speck_of_land_is_labelled():
    cpm = _gen()._compute_cell_polygon_map
    speck = box(0.1, 0.1, 0.100001, 0.100001)
    assert cpm([CELL], [speck], [(9, 90, 900)])[1] == 0
    other = box(0.3, 0.3, 0.3000005, 0.3000005)
    assert cpm([CELL], [other, speck], [(5, 50, 500), (9, 90, 900)])[1] == 1


# --- 5. nothing switches the stop-on-failure off, and the labels are made once


def test_the_check_cannot_be_bypassed_by_the_lines_around_it():
    text = SH_PATH.read_text()
    commands = [
        " ".join(c.split())
        for c in text.replace("\\\n", " ").splitlines()
        if c.strip() and not c.lstrip().startswith("#")
    ]
    check = next(i for i, c in enumerate(commands) if "verify_gaul_assignment.py" in c)
    assert sum("generate_area_majority_gaul.py" in c for c in commands) == 1
    switched = [
        c for c in commands[:check] if c.startswith("set ") and "+e" in c.split()
    ]
    assert switched == []


# --- 6. a district given as several polygons counts as one district ----------


def test_a_district_in_several_polygons_is_added_up():
    # District 500 as two polygons of 24% each, district 501 as one of 40%,
    # in one admin-1 unit. The district covering most of the cell is 500.
    cpm = _gen()._compute_cell_polygon_map
    polys = [_strip(0, 0.2), _strip(0.2, 0.32), _strip(0.32, 0.44)]
    units = [(5, 50, 501), (5, 50, 500), (5, 50, 500)]
    result = cpm([CELL], polys, units)
    assert units[result[1]] == (5, 50, 500)
    # of its two equal pieces, the earlier polygon
    assert result[1] == 1


def test_lines_and_points_of_an_intersection_have_no_area():
    from shapely.geometry import GeometryCollection, LineString, Point

    g = _gen()
    square = box(10, 60, 10.5, 60.5)
    mixed = GeometryCollection([square, LineString([(0, 0), (1, 1)]), Point(2, 2)])
    assert g._ground_area(mixed) == g._ground_area(square)
    assert g._ground_area(LineString([(0, 0), (1, 1)])) == 0.0
    assert g._ground_area(Polygon()) == 0.0
    ring = Polygon(
        square.exterior.coords, [box(10.1, 60.1, 10.2, 60.2).exterior.coords]
    )
    assert g._ground_area(ring) == pytest.approx(
        g._ground_area(square) - g._ground_area(box(10.1, 60.1, 10.2, 60.2)),
        rel=1e-12,
    )
