#!/usr/bin/env python3
"""Which GAUL country and admin-1 unit does each event's own coordinate lie in?

ADR-058: a recorded event belongs to the unit containing its coordinates,
not to the unit that labels the grid cell it falls in. A cell has one
label and a border cell lies in two countries, so the label of the cell
puts border-town events in the wrong country (#763, #775).

This script is the lookup. It takes every distinct coordinate of one
consolidated event store and writes one table: coordinate -> country code
and admin-1 code. The viewpoint builders read that table. It is made the
way the cell labels are made (ADR-039): a script computes a lookup table
from the boundary file, and nothing inside the installed packages reads a
boundary file.

The rule, in order:

1. The unit whose polygon contains the point. GAUL's level-2 polygons are
   used, with the supplement of ADR-043; each carries its country and
   admin-1 codes. A point in several polygons (on a shared boundary, or
   where polygons overlap) goes to the lowest (country, admin-1) code.
2. A point in no polygon takes the nearest unit within 0.25 degrees, half
   a cell. Coastal coordinates sit a little offshore of a simplified
   coastline.
3. Otherwise the point has no unit: both codes are -1. So does a missing
   or unreadable coordinate.

Coordinates are kept in the store's own type (ACLED's are strings), so
the builders look a row up by exactly the value it holds. The table has
one row per distinct pair, sorted, so two runs on the same inputs write
the same bytes.

Reads the store's `latitude` and `longitude` and the boundary files.
Writes one parquet, stamped with the digests of the boundary files it was
made from. A store with no usable coordinate is an error and leaves any
existing table alone.

Usage:
    uv run python scripts/generate_event_units.py \\
        --store data/consolidated/ucdp_store.parquet \\
        --out data/crosswalks/event_units_ucdp.parquet \\
        --supplement data/raw/gaul_admin/supplement_azores.geojson
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import shapely
from shapely.strtree import STRtree
from shapely.validation import make_valid

from datafactory_provenance import compute_file_digest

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

DEFAULT_GAUL_L2 = Path(
    "data/raw/gaul_admin/shapefiles/GAUL_2024_L2/GAUL_2024_L2.shp"
)

#: A point in no polygon takes the nearest unit within this many degrees:
#: half a PRIO-GRID cell (ADR-058 clause 2).
MAX_DISTANCE_DEG = 0.25

#: Both codes of a point without a unit.
NO_UNIT = -1

UNIT_FIELDS = ("gaul0_code", "gaul1_code")

#: The coordinate columns of both event stores.
COORDINATE_FIELDS = ("latitude", "longitude")


def _lowest_unit_per_point(
    point_idx: np.ndarray,
    poly_idx: np.ndarray,
    unit_codes: np.ndarray,
    n_points: int,
) -> np.ndarray:
    """For each point, the candidate polygon with the lowest unit codes.

    ``point_idx`` and ``poly_idx`` are matching arrays of candidate pairs.
    Returns the chosen polygon index per point, -1 where a point has no
    candidate. Lowest means lowest country code, then lowest admin-1 code.
    """
    chosen = np.full(n_points, -1, dtype=np.int64)
    if len(point_idx) == 0:
        return chosen
    codes = unit_codes[poly_idx]
    order = np.lexsort((codes[:, 1], codes[:, 0], point_idx))
    sorted_points = point_idx[order]
    first = np.ones(len(order), dtype=bool)
    first[1:] = sorted_points[1:] != sorted_points[:-1]
    chosen[sorted_points[first]] = poly_idx[order][first]
    return chosen


def locate_points(
    lons: np.ndarray,
    lats: np.ndarray,
    polygons: list,
    units: list[tuple[int, int]],
    *,
    max_distance: float = MAX_DISTANCE_DEG,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The (country, admin-1) codes of each point, and its distance to them.

    ``polygons`` must be valid geometries; ``units`` gives each polygon's
    (country code, admin-1 code). ``lons`` and ``lats`` are floats, NaN
    for a missing coordinate.

    Returns ``(gaul0, gaul1, distance)``. Distance is 0.0 for a point
    inside its unit, the distance in degrees for a point that took the
    nearest unit, and NaN for a point without a unit.
    """
    n = len(lons)
    gaul0 = np.full(n, NO_UNIT, dtype=np.int32)
    gaul1 = np.full(n, NO_UNIT, dtype=np.int32)
    distance = np.full(n, np.nan, dtype=np.float64)
    if n == 0 or not polygons:
        return gaul0, gaul1, distance

    unit_codes = np.asarray(units, dtype=np.int64).reshape(-1, 2)
    if np.abs(unit_codes).max() > np.iinfo(np.int32).max:
        msg = "a unit code does not fit the table's 32-bit columns"
        raise ValueError(msg)
    tree = STRtree(polygons)
    known = ~(np.isnan(lons) | np.isnan(lats))
    known_idx = np.flatnonzero(known)
    points = shapely.points(lons[known], lats[known])

    hit_point, hit_poly = tree.query(points, predicate="intersects")
    inside = _lowest_unit_per_point(hit_point, hit_poly, unit_codes, len(points))
    found = inside >= 0
    gaul0[known_idx[found]] = unit_codes[inside[found], 0]
    gaul1[known_idx[found]] = unit_codes[inside[found], 1]
    distance[known_idx[found]] = 0.0

    missed = np.flatnonzero(~found)
    if len(missed):
        (near_point, near_poly), near_dist = tree.query_nearest(
            points[missed], max_distance=max_distance,
            return_distance=True, all_matches=True,
        )
        nearest = _lowest_unit_per_point(
            near_point, near_poly, unit_codes, len(missed),
        )
        took = nearest >= 0
        rows = known_idx[missed[took]]
        gaul0[rows] = unit_codes[nearest[took], 0]
        gaul1[rows] = unit_codes[nearest[took], 1]
        dist_of = np.full(len(missed), np.nan)
        # every candidate of one point is at the same (nearest) distance
        dist_of[near_point] = near_dist
        distance[rows] = dist_of[took]
    return gaul0, gaul1, distance


def _as_float(values: list) -> np.ndarray:
    """Coordinates as floats; NaN for a missing or unreadable one."""
    out = np.full(len(values), np.nan, dtype=np.float64)
    for i, value in enumerate(values):
        try:
            out[i] = float(value)
        except (TypeError, ValueError):
            continue
    return out


def distinct_coordinates(store: Path) -> pa.Table:
    """Every distinct (latitude, longitude) of the store, in its own type.

    Sorted, because the grouping returns rows in an order that changes
    from run to run. Rows where either coordinate is missing are left
    out: the builders give such a row no unit without looking it up.
    """
    table = pq.read_table(store, columns=list(COORDINATE_FIELDS))
    pairs = table.group_by(list(COORDINATE_FIELDS)).aggregate([])
    keep = pc.and_(
        pc.is_valid(pairs.column("latitude")),
        pc.is_valid(pairs.column("longitude")),
    )
    return pairs.filter(keep).sort_by(
        [(name, "ascending") for name in COORDINATE_FIELDS],
    )


def load_units(
    gaul_l2: Path, supplement: Path | None,
) -> tuple[list, list[tuple[int, int]]]:
    """Valid polygons and their (country, admin-1) codes."""
    polygons, records = _load_gaul_polygons(gaul_l2, list(UNIT_FIELDS))
    if supplement is not None:
        sup_polys, sup_recs = _load_supplement_polygons(
            supplement, list(UNIT_FIELDS),
        )
        kept_polys, kept_recs = _filter_covered_supplements(
            polygons, sup_polys, sup_recs,
        )
        polygons.extend(kept_polys)
        records.extend(kept_recs)
        log.info("  %d supplement polygons added", len(kept_polys))
    units = [(int(r["gaul0_code"]), int(r["gaul1_code"])) for r in records]
    return [make_valid(p) for p in polygons], units


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--store", type=Path, required=True,
                    help="A consolidated event store (parquet).")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--gaul-l2", type=Path, default=DEFAULT_GAUL_L2)
    ap.add_argument("--supplement", type=Path, default=None)
    args = ap.parse_args(argv)

    log.info("Reading distinct coordinates of %s...", args.store)
    pairs = distinct_coordinates(args.store)
    lats = _as_float(pairs.column("latitude").to_pylist())
    lons = _as_float(pairs.column("longitude").to_pylist())
    unreadable = int((np.isnan(lats) | np.isnan(lons)).sum())
    log.info("  %d distinct coordinates (%d unreadable)", len(lats), unreadable)
    if len(lats) == unreadable:
        log.error("FAIL: %s has no usable coordinate. Nothing was written.",
                  args.store)
        return 1

    log.info("Loading GAUL level-2 polygons...")
    polygons, units = load_units(args.gaul_l2, args.supplement)
    log.info("  %d polygons", len(polygons))

    gaul0, gaul1, distance = locate_points(lons, lats, polygons, units)
    inside = int((distance == 0.0).sum())
    nearest = int((distance > 0.0).sum())
    none = int(np.isnan(distance).sum())
    log.info("inside a unit: %d; nearest unit within %.2f degrees: %d; "
             "no unit: %d", inside, MAX_DISTANCE_DEG, nearest, none)

    out = pairs.append_column(
        "unit_gaul0_code", pa.array(gaul0, type=pa.int32()),
    ).append_column(
        "unit_gaul1_code", pa.array(gaul1, type=pa.int32()),
    ).append_column(
        "unit_distance_deg", pa.array(distance, type=pa.float64()),
    )
    metadata = {
        "gaul_l2_digest": compute_file_digest(args.gaul_l2),
        "supplement_digest": (
            compute_file_digest(args.supplement) if args.supplement else ""
        ),
        "max_distance_deg": repr(MAX_DISTANCE_DEG),
    }
    out = out.replace_schema_metadata(metadata)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_suffix(args.out.suffix + ".tmp")
    pq.write_table(out, tmp)
    tmp.replace(args.out)
    log.info("Wrote %s (%d rows)", args.out, out.num_rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
