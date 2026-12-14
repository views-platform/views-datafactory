#!/usr/bin/env python3
"""Does each event coordinate carry the unit it lies in?

`generate_event_units.py` gives every distinct event coordinate a GAUL
country and admin-1 unit (ADR-058). This script checks that table by a
different route:

- It reads GAUL's **level-1** file. The generator reads level 2. A
  mistake in how districts are loaded, chosen or tie-broken cannot repeat
  itself here, because no district is read.
- It does not import the generator's lookup. It asks its own question of
  each point: which level-1 units contain it, and failing that, which are
  nearest.

A coordinate agrees when the table's unit is one of the units that
contain it, or one of the nearest when none does. It is too close to call
only when the table's unit is within `--too-close` degrees of being so:
the two files do not trace a shared border identically. Every other
difference fails the run, and so does a table in which no coordinate has
a unit.

Not checked: which unit a point exactly on a shared boundary goes to (the
generator's lowest-code rule; its tests cover that). The supplement
polygons and the shapefile loader are shared with the generator.

Reads only. Exits 1 on any difference that is not too close to call.

Usage:
    uv run python scripts/verify_event_units.py \\
        --units data/crosswalks/event_units_ucdp.parquet \\
        --supplement data/raw/gaul_admin/supplement_azores.geojson
    uv run python scripts/verify_event_units.py --self-test
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import shapely
from shapely.geometry import Point
from shapely.geometry import box as shapely_box
from shapely.strtree import STRtree
from shapely.validation import make_valid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_area_majority_gaul import (  # noqa: E402
    _filter_covered_supplements,
    _load_gaul_polygons,
    _load_supplement_polygons,
)

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
)
log = logging.getLogger(__name__)

DEFAULT_GAUL_L1 = Path(
    "data/raw/gaul_admin/shapefiles/GAUL_2024_L1/GAUL_2024_L1.shp"
)

#: The generator's reach for a point in no polygon (ADR-058 clause 2).
#: Stated here, not imported: a change there must show up as a difference.
MAX_DISTANCE_DEG = 0.25

#: Two boundary files can put one border this far apart, in degrees.
#: 0.001 degrees is about 110 metres.
DEFAULT_TOO_CLOSE_DEG = 1e-3

NO_UNIT = (-1, -1)
UNIT_FIELDS = ("gaul0_code", "gaul1_code")

Unit = tuple[int, int]


def judge_point(
    table: Unit,
    containing: set[Unit],
    nearest: set[Unit],
    nearest_distance: float | None,
    table_distance: float | None,
    *,
    max_distance: float = MAX_DISTANCE_DEG,
    too_close: float = DEFAULT_TOO_CLOSE_DEG,
) -> str:
    """"agrees", "too_close" or "differs" for one coordinate.

    ``containing``: the units whose polygon contains the point.
    ``nearest``: when none contains it, the units at the smallest distance,
    with that distance in ``nearest_distance`` (None when no unit exists).
    ``table_distance``: the distance from the point to the table's own
    unit, None when the table has no unit or names one that does not
    exist.
    """
    if containing:
        if table in containing:
            return "agrees"
        if table_distance is not None and table_distance <= too_close:
            return "too_close"
        return "differs"

    reachable = nearest_distance is not None and nearest_distance <= max_distance
    if table == NO_UNIT:
        if not reachable:
            return "agrees"
        # a unit is in reach; only a hair's breadth excuses missing it
        if nearest_distance is not None and nearest_distance > max_distance - too_close:
            return "too_close"
        return "differs"
    if table_distance is None:
        return "differs"
    if reachable and table in nearest:
        return "agrees"
    if nearest_distance is None:
        return "differs"
    if (
        table_distance - nearest_distance <= too_close
        and table_distance <= max_distance + too_close
    ):
        return "too_close"
    return "differs"


def _self_test() -> int:
    """Prove the comparison can fail, before trusting that it passed.

    The first case is the defect this work exists for: a point in country
    A inside a grid cell most of which is country B. The rule "the label
    of the cell" answers B. A table that says B must come out as differs.
    """
    # the cell [0, 0.5] x [0, 0.5]: A covers 40% of it, B 60%
    unit_a, unit_b = (1, 10), (2, 20)
    poly_a = shapely_box(0.0, 0.0, 0.2, 0.5)
    poly_b = shapely_box(0.2, 0.0, 0.5, 0.5)
    point = Point(0.1, 0.25)
    contains = {u for u, p in ((unit_a, poly_a), (unit_b, poly_b))
                if p.intersects(point)}
    cases = [
        ("a point in A whose cell is mostly B, table says B (the cell's label)",
         judge_point(unit_b, contains, set(), None, point.distance(poly_b)),
         "differs"),
        ("the same point, table says A",
         judge_point(unit_a, contains, set(), None, 0.0), "agrees"),
        ("a point a few metres inside A, table says the neighbour B",
         judge_point(unit_b, {unit_a}, set(), None, 0.0002), "too_close"),
        ("a point in A, table says a unit that does not exist",
         judge_point((9, 99), {unit_a}, set(), None, None), "differs"),
        ("a point in A, table says no unit",
         judge_point(NO_UNIT, {unit_a}, set(), None, None), "differs"),
        ("a point 0.1 degrees offshore of A, table says A",
         judge_point(unit_a, set(), {unit_a}, 0.1, 0.1), "agrees"),
        ("the same point, table says no unit",
         judge_point(NO_UNIT, set(), {unit_a}, 0.1, None), "differs"),
        ("the same point, table says B, which is farther",
         judge_point(unit_b, set(), {unit_a}, 0.1, 0.2), "differs"),
        ("a point 3 degrees from any unit, table says no unit",
         judge_point(NO_UNIT, set(), {unit_a}, 3.0, None), "agrees"),
        ("the same point, table says A",
         judge_point(unit_a, set(), {unit_a}, 3.0, 3.0), "differs"),
        ("a point with no unit anywhere, table says no unit",
         judge_point(NO_UNIT, set(), set(), None, None), "agrees"),
        ("a point at 0.2495 degrees, table says no unit",
         judge_point(NO_UNIT, set(), {unit_a}, 0.2495, None), "too_close"),
    ]
    failures = [
        f"{name}: got {got}, want {want}"
        for name, got, want in cases if got != want
    ]
    if failures:
        for failure in failures:
            log.error("SELF-TEST FAILED: %s", failure)
        log.error("A clean result from this script would be meaningless.")
        return 1
    log.info("SELF-TEST PASSED: %d cases, among them the cell-label rule "
             "coming out as a difference.", len(cases))
    return 0


def _as_float(values: list) -> np.ndarray:
    out = np.full(len(values), np.nan, dtype=np.float64)
    for i, value in enumerate(values):
        try:
            out[i] = float(value)
        except (TypeError, ValueError):
            continue
    return out


def check_table(
    lons: np.ndarray,
    lats: np.ndarray,
    table_units: list[Unit],
    polygons: list,
    units: list[Unit],
    *,
    max_distance: float = MAX_DISTANCE_DEG,
    too_close: float = DEFAULT_TOO_CLOSE_DEG,
) -> list[dict]:
    """One finding per coordinate that does not agree."""
    tree = STRtree(polygons)
    poly_array = np.array(polygons, dtype=object)
    of_unit: dict[Unit, list[int]] = {}
    for i, unit in enumerate(units):
        of_unit.setdefault(unit, []).append(i)

    known = ~(np.isnan(lons) | np.isnan(lats))
    points = shapely.points(np.where(known, lons, 0.0), np.where(known, lats, 0.0))

    containing: list[set[Unit]] = [set() for _ in range(len(lons))]
    hit_point, hit_poly = tree.query(points, predicate="intersects")
    for p, g in zip(hit_point.tolist(), hit_poly.tolist(), strict=True):
        if known[p]:
            containing[p].add(units[g])

    findings: list[dict] = []
    for i, table in enumerate(table_units):
        if not known[i]:
            if table != NO_UNIT:
                findings.append({"row": i, "status": "differs", "table": table,
                                 "recomputed": [NO_UNIT], "why": "no coordinate"})
            continue
        if table in containing[i]:
            continue
        point = points[i]
        nearest: set[Unit] = set()
        nearest_distance: float | None = None
        if not containing[i]:
            near = tree.query_nearest(point, all_matches=True)
            if len(near):
                nearest = {units[int(g)] for g in near}
                nearest_distance = float(point.distance(poly_array[int(near[0])]))
        table_distance: float | None = None
        if table in of_unit:
            table_distance = float(min(
                point.distance(poly_array[g]) for g in of_unit[table]
            ))
        status = judge_point(
            table, containing[i], nearest, nearest_distance, table_distance,
            max_distance=max_distance, too_close=too_close,
        )
        if status == "agrees":
            continue
        recomputed = sorted(containing[i] or nearest) or [NO_UNIT]
        if not containing[i] and (
            nearest_distance is None or nearest_distance > max_distance
        ):
            recomputed = [NO_UNIT]
        findings.append({
            "row": i, "status": status, "table": table,
            "recomputed": recomputed,
            "level": ("country" if table[0] not in {u[0] for u in recomputed}
                      else "admin1"),
            "lon": float(lons[i]), "lat": float(lats[i]),
            "table_distance": table_distance,
            "nearest_distance": nearest_distance,
        })
    return findings


def load_units(gaul_l1: Path, supplement: Path | None) -> tuple[list, list[Unit]]:
    polygons, records = _load_gaul_polygons(gaul_l1, list(UNIT_FIELDS))
    if supplement is not None:
        sup_polys, sup_recs = _load_supplement_polygons(
            supplement, list(UNIT_FIELDS),
        )
        kept_polys, kept_recs = _filter_covered_supplements(
            polygons, sup_polys, sup_recs,
        )
        polygons.extend(kept_polys)
        records.extend(kept_recs)
    units = [(int(r["gaul0_code"]), int(r["gaul1_code"])) for r in records]
    return [make_valid(p) for p in polygons], units


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--units", type=Path,
                    help="The table written by generate_event_units.py.")
    ap.add_argument("--gaul-l1", type=Path, default=DEFAULT_GAUL_L1)
    ap.add_argument("--supplement", type=Path, default=None,
                    help="The same supplement the generator was run with.")
    ap.add_argument("--too-close", type=float, default=DEFAULT_TOO_CLOSE_DEG)
    ap.add_argument("--out", type=Path, default=None,
                    help="Optional JSON with every finding.")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)

    if _self_test() != 0:
        return 1
    if args.self_test:
        return 0
    if args.units is None:
        ap.error("--units is required unless --self-test is given")

    table = pq.read_table(args.units)
    meta = {k.decode(): v.decode() for k, v in (table.schema.metadata or {}).items()}
    lat_field = meta.get("lat_field", "latitude")
    lon_field = meta.get("lon_field", "longitude")
    lats = _as_float(table.column(lat_field).to_pylist())
    lons = _as_float(table.column(lon_field).to_pylist())
    table_units = list(zip(
        table.column("unit_gaul0_code").to_pylist(),
        table.column("unit_gaul1_code").to_pylist(),
        strict=True,
    ))
    with_unit = sum(1 for u in table_units if u != NO_UNIT)
    log.info("%d coordinates, %d with a unit", len(table_units), with_unit)
    if with_unit == 0:
        log.error("FAIL: no coordinate in %s has a unit. The table is empty "
                  "or was made without polygons; nothing was checked.",
                  args.units)
        return 1

    log.info("Loading GAUL level-1 polygons...")
    polygons, units = load_units(args.gaul_l1, args.supplement)
    log.info("  %d polygons", len(polygons))
    if not polygons:
        log.error("FAIL: no level-1 polygons loaded from %s.", args.gaul_l1)
        return 1

    findings = check_table(
        lons, lats, table_units, polygons, units, too_close=args.too_close,
    )
    differs = [f for f in findings if f["status"] == "differs"]
    close = [f for f in findings if f["status"] == "too_close"]
    by_level = Counter(f.get("level", "country") for f in differs)

    log.info("")
    log.info("=== RESULT ===")
    log.info("agree: %d; too close to call: %d; differ: %d (country %d, "
             "admin-1 %d)", len(table_units) - len(findings), len(close),
             len(differs), by_level["country"], by_level["admin1"])
    for f in differs[:10]:
        log.info("  differs at lon=%s lat=%s: table %s, recomputed %s",
                 f.get("lon"), f.get("lat"), f["table"], f["recomputed"])

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({
            "too_close_deg": args.too_close,
            "max_distance_deg": MAX_DISTANCE_DEG,
            "coordinates": len(table_units),
            "findings": findings,
        }, indent=2, default=list) + "\n")
        log.info("Wrote %s", args.out)

    if differs:
        log.error(
            "FAIL: %d coordinates carry a unit other than the one they lie "
            "in. The event tables must not be built from this (ADR-058, "
            "#775).", len(differs),
        )
        return 1
    log.info("PASS: every coordinate carries a unit it lies in, or the "
             "nearest one within %.2f degrees.", MAX_DISTANCE_DEG)
    return 0


if __name__ == "__main__":
    sys.exit(main())
