#!/usr/bin/env python3
"""Generate area-majority GAUL assignments for all PRIO-GRID cells.

Usage:
    uv run python scripts/generate_area_majority_gaul.py
    uv run python scripts/generate_area_majority_gaul.py --data-dir data/raw/gaul_admin
    uv run python scripts/generate_area_majority_gaul.py --dry-run

For each 0.5° PRIO-GRID cell: the GAUL country covering most of the
cell, then the admin-1 unit covering most of it within that country,
then that unit's district covering most of it (ADR-039 as amended on
2026-12-14, ADR-058 clause 1). Areas are measured on the sphere. A cell
is labelled whenever any GAUL polygon covers part of it, which labels
the 9,481 coastal cells whose centroids fall in water.

Produces seven Parquet files with (gid, value) schema:
    gaul0_code.parquet  — GAUL country code (int32)
    gaul1_code.parquet  — GAUL admin-1 code (int32)
    gaul2_code.parquet  — GAUL admin-2 code (int32)
    gaul0_name.parquet  — GAUL country name (utf8)
    gaul1_name.parquet  — GAUL admin-1 name (utf8)
    gaul2_name.parquet  — GAUL admin-2 name (utf8)
    iso3_code.parquet   — ISO 3166-1 alpha-3 code (utf8)

Dependencies: shapely 2.x, pyshp (both already installed).
No geopandas, no GDAL (ADR-030 compliance).

Ordering: harvest_gaul.py MUST run first — this script reads the
GAUL shapefiles it downloads. See refresh_pipeline.sh for the
canonical ordering (C-247).

See: ADR-039, investigation #115, issue #118.
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import shapefile as shp
import shapely
from shapely import make_valid
from shapely.geometry import box as shapely_box
from shapely.geometry import shape
from shapely.strtree import STRtree

from datafactory_adapters._reconciliation import check_nesting
from datafactory_provenance import (
    DIGEST_SCHEME,
    LEDGER_VERSION,
    append_ledger_entry,
    compute_content_digest,
)

logger = logging.getLogger(__name__)

DATASET_ID = "gaul_admin_area_majority"
_INT32 = pa.int32()
_UTF8 = pa.utf8()


#: Two areas that agree to this many significant digits are a tie, decided
#: by the lower code. The areas themselves are exact to about 15 digits;
#: sums of the same pieces in another order differ in the last few.
_TIE_DIGITS = 10


def _ring_area(coords: np.ndarray) -> float:
    """The area a ring encloses on the sphere, up to one constant factor.

    The line integral of sin(latitude) d(longitude) around the ring, with
    each edge taken as the straight line in degrees that GAUL's polygons
    and the cell's box are made of. Exact for such edges: no projection
    and no cutting into segments. ``np.sinc`` gives the mean of sin along
    an edge, sin(mid) * sin(half) / half, and is 1 for an edge along a
    parallel.
    """
    lat = np.radians(coords[:, 1])
    half = 0.5 * np.diff(lat)
    mean_sin = np.sin(0.5 * (lat[1:] + lat[:-1])) * np.sinc(half / np.pi)
    return abs(float(np.sum(np.diff(coords[:, 0]) * mean_sin)))


def _ground_area(piece) -> float:  # noqa: ANN001
    """The piece's area on the sphere, up to one constant factor.

    Square degrees are not area: a degree of longitude is shorter the
    further from the equator, so within one cell a northern piece counts
    for more than it covers (#471). Lines and points, which an
    intersection can return beside polygons, have none.
    """
    total = 0.0
    for part in shapely.get_parts(piece):
        if part.geom_type == "Polygon" and not part.is_empty:
            total += _ring_area(np.asarray(part.exterior.coords))
            total -= sum(_ring_area(np.asarray(h.coords)) for h in part.interiors)
        elif part.geom_type in ("MultiPolygon", "GeometryCollection"):
            total += _ground_area(part)
    return total


def _largest(areas: dict):  # noqa: ANN202
    """The key with the largest area; the lower key on a tie."""
    return min(areas, key=lambda k: (-float(f"{areas[k]:.{_TIE_DIGITS}g}"), k))


def _compute_cell_polygon_map(
    cells: list[tuple[int, float, float]],
    gaul_polys: list,
    units: list[tuple[int, int, int]] | None = None,
) -> dict[int, int]:
    """Map each cell to one district polygon: its country first.

    ADR-039 as amended on 2026-12-14, ADR-058 clause 1. A cell's country is
    the one covering most of the cell, adding up all of that country's
    districts in it. Its admin-1 unit is the one covering most of the cell
    within that country, and its district the one covering most of it
    within that unit, adding up a district given as several polygons. Areas
    are ground areas (``_ground_area``); a tie goes to the lower code. The
    polygon returned is the district's largest piece in the cell.

    Taking the single largest district and inheriting its country, as this
    function did before, gives a cell that is 40% one district of country A
    and 30% + 30% two districts of country B to A.

    Args:
        cells: (gid, longitude, latitude) of each cell's centre.
        gaul_polys: The district polygons.
        units: The (country, admin-1 unit, district) codes of each polygon.
            None makes every polygon its own country: the largest polygon
            wins.

    Returns:
        Dict mapping gid → polygon index. Cells with no overlap get -1.
    """
    if not cells:
        return {}
    if units is None:
        units = [(i, i, i) for i in range(len(gaul_polys))]

    valid_polys = [make_valid(p) for p in gaul_polys]
    tree = STRtree(valid_polys)

    result: dict[int, int] = {}
    for gid, lon, lat in cells:
        cell = shapely_box(lon - 0.25, lat - 0.25, lon + 0.25, lat + 0.25)
        indices = [int(i) for i in tree.query(cell, predicate="intersects")]

        if len(indices) == 1:
            # Nothing to rank: any area at all gives the cell to it.
            idx = indices[0]
            area = cell.intersection(valid_polys[idx]).area
            result[gid] = idx if area > 0 else -1
            continue

        areas = {
            idx: _ground_area(cell.intersection(valid_polys[idx]))
            for idx in indices
        }
        areas = {idx: area for idx, area in areas.items() if area > 0}
        if not areas:
            result[gid] = -1
            continue

        by_country: dict[int, float] = {}
        by_admin1: dict[tuple[int, int], float] = {}
        by_district: dict[tuple[int, int, int], float] = {}
        for idx, area in areas.items():
            country, admin1, _ = units[idx]
            by_country[country] = by_country.get(country, 0.0) + area
            by_admin1[(country, admin1)] = (
                by_admin1.get((country, admin1), 0.0) + area
            )
            by_district[units[idx]] = by_district.get(units[idx], 0.0) + area
        country = _largest(by_country)
        unit = _largest(
            {key: area for key, area in by_admin1.items() if key[0] == country},
        )
        district = _largest(
            {key: area for key, area in by_district.items() if key[:2] == unit},
        )
        # The district's largest piece; the earlier polygon on a tie.
        result[gid] = _largest(
            {idx: area for idx, area in areas.items() if units[idx] == district},
        )

    return result


def _load_gaul_polygons(
    shp_path: Path,
    field_names: list[str],
) -> tuple[list, list[dict]]:
    """Load GAUL polygons and records from a shapefile."""
    polygons = []
    records = []
    with shp.Reader(str(shp_path)) as sf:
        dbf_fields = [f[0] for f in sf.fields[1:]]
        field_indices = []
        for fn in field_names:
            if fn not in dbf_fields:
                msg = f"Field {fn!r} not in shapefile. Available: {dbf_fields}"
                raise ValueError(msg)
            field_indices.append(dbf_fields.index(fn))

        for sr in sf.iterShapeRecords():
            geo = sr.shape.__geo_interface__
            if geo["type"] == "Null":
                continue
            polygons.append(shape(geo))
            records.append(
                {fn: sr.record[idx]
                 for fn, idx in zip(field_names, field_indices, strict=True)}
            )

    logger.info("Loaded %d GAUL polygons from %s", len(polygons), shp_path.name)
    return polygons, records


def _load_centroids(centroid_path: Path) -> list[tuple[int, float, float]]:
    """Load PRIO-GRID centroids from shapefile."""
    if not centroid_path.exists():
        msg = f"Centroid shapefile not found: {centroid_path}"
        raise FileNotFoundError(msg)

    centroids: list[tuple[int, float, float]] = []
    with shp.Reader(str(centroid_path)) as sf:
        fields = [f[0] for f in sf.fields[1:]]
        gid_idx = fields.index("gid")
        for sr in sf.iterShapeRecords():
            gid = int(sr.record[gid_idx])
            lon, lat = sr.shape.points[0]
            centroids.append((gid, lon, lat))

    logger.info("Loaded %d centroids", len(centroids))
    return centroids


def _write_area_majority_parquet(
    var_name: str,
    assignments: dict[int, int] | dict[int, str],
    data_dir: Path,
    ledger_path: Path,
    *,
    dtype: pa.DataType = _INT32,
    method: str = "area_majority",
    gaul_version: str = "GAUL_2024",
) -> dict:
    """Write area-majority assignments as Parquet (gid, value)."""
    snap_path = data_dir / f"{var_name}.parquet"

    gids = sorted(assignments.keys())
    values = [assignments[gid] for gid in gids]

    table = pa.table({
        "gid": pa.array(gids, type=pa.int32()),
        "value": pa.array(values, type=dtype),
    })

    content_bytes = json.dumps(
        list(zip(gids, values, strict=True)),
        sort_keys=True,
    ).encode()
    content_digest = compute_content_digest(content_bytes)

    snap_path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, snap_path, compression="snappy")

    if pa.types.is_integer(dtype):
        n_valid = sum(1 for v in values if v > 0)
        n_unassigned = sum(1 for v in values if v == -1)
    else:
        n_valid = sum(1 for v in values if v)
        n_unassigned = sum(1 for v in values if not v)

    append_ledger_entry(ledger_path, {
        "dataset": DATASET_ID,
        "version": var_name,
        "method": method,
        "gaul_version": gaul_version,
        "n_cells": len(gids),
        "n_valid": n_valid,
        "n_unassigned": n_unassigned,
        "content_digest": content_digest,
        "ledger_version": LEDGER_VERSION,
        "digest_algorithm": DIGEST_SCHEME,
    })

    logger.info(
        "%s: %d cells (%d valid, %d unassigned), digest=%s",
        var_name, len(gids), n_valid, n_unassigned, content_digest,
    )
    return {
        "variable": var_name,
        "n_cells": len(gids),
        "n_valid": n_valid,
        "n_unassigned": n_unassigned,
        "digest": content_digest,
    }


def _load_supplement_polygons(
    geojson_path: Path,
    field_names: list[str],
) -> tuple[list, list[dict]]:
    """Load supplement polygons from a GeoJSON file."""
    data = json.loads(geojson_path.read_text())
    polygons = []
    records = []
    for feature in data["features"]:
        geom = shape(feature["geometry"])
        polygons.append(geom)
        props = feature["properties"]
        records.append({fn: props[fn] for fn in field_names})

    logger.info(
        "Loaded %d supplement polygons from %s",
        len(polygons), geojson_path.name,
    )
    return polygons, records


def _filter_covered_supplements(
    gaul_polys: list,
    sup_polys: list,
    sup_recs: list[dict],
    *,
    coverage_threshold: float = 0.5,
) -> tuple[list, list[dict]]:
    """Filter supplement polygons already covered by GAUL.

    Returns (kept_polys, kept_recs) — only supplements where no GAUL
    polygon covers more than ``coverage_threshold`` of their area.
    """
    gaul_tree = STRtree([make_valid(p) for p in gaul_polys])
    kept_polys = []
    kept_recs = []
    for poly, rec in zip(sup_polys, sup_recs, strict=True):
        hits = gaul_tree.query(poly, predicate="intersects")
        covered = any(
            make_valid(gaul_polys[int(i)]).intersection(poly).area
            / poly.area > coverage_threshold
            for i in hits
        )
        if covered:
            logger.warning(
                "Supplement %s skipped — GAUL already covers it "
                "(source defect likely fixed)",
                rec.get("gaul1_name", "unknown"),
            )
        else:
            kept_polys.append(poly)
            kept_recs.append(rec)
    return kept_polys, kept_recs


GAUL_CODE_VARIABLES = [
    ("gaul0_code", ["gaul0_code"]),
    ("gaul1_code", ["gaul1_code"]),
    ("gaul2_code", ["gaul2_code"]),
]

GAUL_NAME_VARIABLES = [
    ("gaul0_name", ["gaul0_name"]),
    ("gaul1_name", ["gaul1_name"]),
    ("gaul2_name", ["gaul2_name"]),
    ("iso3_code", ["iso3_code"]),
]


def _check_nesting_integrity(
    code_assignments: dict[str, dict[int, int]],
) -> None:
    """Check GAUL hierarchy nesting and log violations (ADR-040)."""
    required = ("gaul0_code", "gaul1_code", "gaul2_code")
    if not all(v in code_assignments for v in required):
        return

    gids = sorted(code_assignments["gaul0_code"].keys())
    gaul0 = np.array([code_assignments["gaul0_code"][g] for g in gids])
    gaul1 = np.array([code_assignments["gaul1_code"][g] for g in gids])
    gaul2 = np.array([code_assignments["gaul2_code"][g] for g in gids])

    violations = check_nesting(gaul0, gaul1, gaul2)
    if violations:
        for v in violations[:10]:
            logger.warning("Nesting violation: %s", v)
        logger.warning(
            "GAUL hierarchy check: %d nesting violation(s) "
            "(see ADR-040)",
            len(violations),
        )
    else:
        logger.info("GAUL hierarchy check: no nesting violations")


def main(
    data_dir: Path = Path("data/raw/gaul_admin"),
    cache_dir: Path = Path("data/raw/gaul_admin/shapefiles"),
    centroid_path: Path = Path(
        "data/raw/priogrid/shapefile/priogrid_centroid.shp"
    ),
    ledger_path: Path = Path(
        "provenance/gaul_admin/ingestion_ledger.jsonl"
    ),
    supplement_path: Path | None = None,
    *,
    dry_run: bool = False,
) -> list[dict]:
    """Generate area-majority GAUL assignments for all PRIO-GRID cells."""
    l2_shp = list(cache_dir.glob("**/GAUL_2024_L2*.shp"))
    if not l2_shp:
        msg = f"No GAUL L2 shapefile in {cache_dir}. Run harvest_gaul.py first."
        raise FileNotFoundError(msg)
    l2_shp_path = l2_shp[0]

    centroids = _load_centroids(centroid_path)

    all_field_names = [f for _, fields in GAUL_CODE_VARIABLES + GAUL_NAME_VARIABLES
                       for f in fields]
    polygons, records = _load_gaul_polygons(l2_shp_path, all_field_names)

    if supplement_path is not None:
        if not supplement_path.exists():
            msg = f"Supplement file not found: {supplement_path}"
            raise FileNotFoundError(msg)
        sup_polys, sup_recs = _load_supplement_polygons(
            supplement_path, all_field_names,
        )
        kept_polys, kept_recs = _filter_covered_supplements(
            polygons, sup_polys, sup_recs,
        )
        if kept_polys:
            polygons.extend(kept_polys)
            records.extend(kept_recs)
            logger.info("Appended %d supplement polygons", len(kept_polys))
        elif sup_polys:
            logger.warning(
                "All %d supplement polygons skipped — GAUL now covers "
                "them. Consider retiring the supplement (ADR-043).",
                len(sup_polys),
            )

    t0 = time.monotonic()
    units = [
        (int(r["gaul0_code"]), int(r["gaul1_code"]), int(r["gaul2_code"]))
        for r in records
    ]
    cell_poly_map = _compute_cell_polygon_map(centroids, polygons, units)
    elapsed = time.monotonic() - t0
    rate = len(centroids) / elapsed
    logger.info(
        "Area-majority join: %d cells, %.1fs (%.0f cells/sec)",
        len(centroids), elapsed, rate,
    )

    results = []
    code_assignments: dict[str, dict[int, int]] = {}

    all_variables = [
        (var_name, fields[0], _INT32, -1)
        for var_name, fields in GAUL_CODE_VARIABLES
    ] + [
        (var_name, fields[0], _UTF8, "")
        for var_name, fields in GAUL_NAME_VARIABLES
    ]

    for var_name, field_name, dtype, default in all_variables:
        assignments: dict[int, int] | dict[int, str] = {}
        for gid, poly_idx in cell_poly_map.items():
            if poly_idx == -1:
                assignments[gid] = default
            else:
                assignments[gid] = records[poly_idx][field_name]

        if var_name in ("gaul0_code", "gaul1_code", "gaul2_code"):
            code_assignments[var_name] = assignments  # type: ignore[assignment]

        if dry_run:
            if pa.types.is_integer(dtype):
                n_valid = sum(1 for v in assignments.values() if v > 0)
            else:
                n_valid = sum(1 for v in assignments.values() if v)
            logger.info(
                "[DRY RUN] %s: %d valid, %d unassigned",
                var_name, n_valid, len(assignments) - n_valid,
            )
            results.append({
                "variable": var_name,
                "n_cells": len(assignments),
                "dry_run": True,
            })
        else:
            result = _write_area_majority_parquet(
                var_name, assignments, data_dir, ledger_path,
                dtype=dtype,
            )
            results.append(result)

    if not dry_run:
        _check_nesting_integrity(code_assignments)

    return results


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--data-dir", type=Path,
        default=Path("data/raw/gaul_admin"),
    )
    parser.add_argument(
        "--cache-dir", type=Path,
        default=Path("data/raw/gaul_admin/shapefiles"),
    )
    parser.add_argument(
        "--centroid-path", type=Path,
        default=Path("data/raw/priogrid/shapefile/priogrid_centroid.shp"),
    )
    parser.add_argument(
        "--ledger-path", type=Path,
        default=Path("provenance/gaul_admin/ingestion_ledger.jsonl"),
    )
    parser.add_argument(
        "--supplement", type=Path, default=None,
        help="GeoJSON supplement for missing GAUL polygons",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Compute but don't write files",
    )
    args = parser.parse_args()

    results = main(
        data_dir=args.data_dir,
        cache_dir=args.cache_dir,
        centroid_path=args.centroid_path,
        ledger_path=args.ledger_path,
        supplement_path=args.supplement,
        dry_run=args.dry_run,
    )

    for r in results:
        print(json.dumps(r))
