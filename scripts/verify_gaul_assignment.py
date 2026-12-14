#!/usr/bin/env python3
"""Does each cell carry the country that covers most of it?

`generate_area_majority_gaul.py` writes one country, one admin-1 unit and
one district per PRIO-GRID cell. ADR-039 states the rule for the country:
the one covering most of the cell. From June to December 2026 the code
did something else (the single largest district won, and the country was
inherited from it), 289 cells carried the wrong country, and nothing
noticed until FAO's integrator compared our delivery with another source
(#763, C-382).

This script is the check that was missing. It recomputes the answer by a
different route and compares it with the generated tables:

- It reads GAUL's **level-1** file. Production reads the level-2 file. A
  mistake in how districts are ranked or summed cannot repeat itself
  here, because no district is read.
- Per cell it sums true area by country, takes the largest, and inside
  that country takes the admin-1 unit with the largest area.
- True area is each sliver's square degrees times the cosine of the
  sliver's own latitude. Production measures area in an equal-area
  projection instead. Two formulas for one quantity.

The ranking is deliberately not imported from the generator: a change
there must not silently change what it is checked against.

Two cells can be too close to call: the two files do not trace a shared
border identically, so when two countries each hold half a cell the
routes can disagree by the width of a line. Such a cell is reported, not
failed, when the winner's lead is under `--too-close` of the cell. Every
other difference fails the run.

Reads only. Exits 1 on any difference that is not too close to call.

Usage:
    uv run python scripts/verify_gaul_assignment.py
    uv run python scripts/verify_gaul_assignment.py --self-test
    uv run python scripts/verify_gaul_assignment.py --supplement \
        data/raw/gaul_admin/supplement_azores.geojson
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import sys
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq
from shapely.geometry import box as shapely_box
from shapely.strtree import STRtree
from shapely.validation import make_valid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_area_majority_gaul import (  # noqa: E402
    _filter_covered_supplements,
    _load_centroids,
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
DEFAULT_CENTROIDS = Path("data/raw/priogrid/shapefile/priogrid_centroid.shp")
DEFAULT_DATA_DIR = Path("data/raw/gaul_admin")
DEFAULT_LAND_GAUL = Path("region_definitions/land_gaul_pgids.json")

#: A lead smaller than this share of the cell is too close to call
#: between two boundary files. One part in ten thousand of a half-degree
#: cell is about a third of a square kilometre at the equator.
DEFAULT_TOO_CLOSE = 1e-4

UNITS = ("gaul0_code", "gaul1_code")


def _true_area(sliver) -> float:
    """Square degrees times cos(latitude): proportional to ground area."""
    if sliver.is_empty:
        return 0.0
    return sliver.area * math.cos(math.radians(sliver.centroid.y))


def country_and_admin1(
    cell, polys: list, units: list[tuple[int, int]], indices: list[int],
) -> tuple[int, int, float, float]:
    """The country covering most of the cell, and its largest admin-1 unit.

    Returns (country, admin1, country_lead, admin1_lead). A lead is the
    winner's true area minus the runner-up's, as a share of the cell.
    (-1, -1, 0, 0) when nothing covers the cell.
    """
    by_country: Counter[int] = Counter()
    by_admin1: dict[int, Counter[int]] = {}
    for idx in indices:
        area = _true_area(cell.intersection(polys[idx]))
        if area <= 0:
            continue
        country, admin1 = units[idx]
        by_country[country] += area
        by_admin1.setdefault(country, Counter())[admin1] += area
    if not by_country:
        return -1, -1, 0.0, 0.0

    cell_area = _true_area(cell)

    def lead(ranked: list[tuple[int, float]]) -> float:
        second = ranked[1][1] if len(ranked) > 1 else 0.0
        return (ranked[0][1] - second) / cell_area

    countries = by_country.most_common()
    country = countries[0][0]
    admin1s = by_admin1[country].most_common()
    return country, admin1s[0][0], lead(countries), lead(admin1s)


def _self_test() -> int:
    """Prove the check can see the defect it exists for.

    ADR-039's amendment of 2026-12-07 gave the example: a cell that is 40%
    one unit of country A and 30% + 30% two units of country B. The rule
    "largest single unit" gives A. The country covering most of the cell
    is B. If this function does not answer B, a clean result from the
    script means nothing.
    """
    cell = shapely_box(0.0, 0.0, 0.5, 0.5)
    polys = [
        shapely_box(0.0, 0.0, 0.20, 0.5),   # country 1, unit 10: 40%
        shapely_box(0.20, 0.0, 0.35, 0.5),  # country 2, unit 20: 30%
        shapely_box(0.35, 0.0, 0.50, 0.5),  # country 2, unit 21: 30%
    ]
    units = [(1, 10), (2, 20), (2, 21)]
    country, admin1, c_lead, _ = country_and_admin1(cell, polys, units, [0, 1, 2])
    largest_single = max(
        range(3), key=lambda i: cell.intersection(polys[i]).area,
    )
    log.info(
        "self-test: country by summed area = %d (lead %.2f); "
        "country of the largest single unit = %d",
        country, c_lead, units[largest_single][0],
    )
    if country != 2 or admin1 not in (20, 21) or units[largest_single][0] != 1:
        log.error(
            "SELF-TEST FAILED: the check does not separate 'country "
            "covering most of the cell' from 'country of the largest "
            "single unit'. A clean result from it would be meaningless."
        )
        return 1
    log.info("SELF-TEST PASSED: the two rules differ on the drill cell, "
             "and the check answers with the summed-area country.")
    return 0


def _read_table(path: Path) -> dict[int, int]:
    table = pq.read_table(path)
    return dict(zip(
        table.column("gid").to_pylist(),
        table.column("value").to_pylist(),
        strict=True,
    ))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--gaul-l1", type=Path, default=DEFAULT_GAUL_L1)
    ap.add_argument("--centroids", type=Path, default=DEFAULT_CENTROIDS)
    ap.add_argument(
        "--data-dir", type=Path, default=DEFAULT_DATA_DIR,
        help="Where the generated gaul0_code.parquet and gaul1_code.parquet "
             "are.",
    )
    ap.add_argument(
        "--supplement", type=Path, default=None,
        help="The same supplement file the generator was run with "
             "(ADR-043). Its polygons count as their own admin-1 units.",
    )
    ap.add_argument(
        "--land-gaul", type=Path, default=DEFAULT_LAND_GAUL,
        help="The delivered cell list. Counts are given over every coded "
             "cell and over this set.",
    )
    ap.add_argument("--too-close", type=float, default=DEFAULT_TOO_CLOSE)
    ap.add_argument(
        "--out", type=Path, default=None,
        help="Optional JSON with every differing cell.",
    )
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if _self_test() != 0:
        return 1
    if args.self_test:
        return 0

    log.info("Loading GAUL level-1 polygons...")
    raw_polys, records = _load_gaul_polygons(args.gaul_l1, list(UNITS))
    if args.supplement is not None:
        sup_polys, sup_recs = _load_supplement_polygons(
            args.supplement, list(UNITS),
        )
        kept_polys, kept_recs = _filter_covered_supplements(
            raw_polys, sup_polys, sup_recs,
        )
        raw_polys.extend(kept_polys)
        records.extend(kept_recs)
        log.info("  %d supplement polygons added", len(kept_polys))
    polys = [make_valid(p) for p in raw_polys]
    units = [(int(r["gaul0_code"]), int(r["gaul1_code"])) for r in records]
    tree = STRtree(polys)
    log.info("  %d polygons", len(polys))

    generated = {
        unit: _read_table(args.data_dir / f"{unit}.parquet") for unit in UNITS
    }
    delivered = set(json.loads(args.land_gaul.read_text()))
    cells = _load_centroids(args.centroids)
    log.info("Checking %d cells...", len(cells))

    differing: list[dict] = []
    too_close: list[dict] = []
    coded = 0
    for gid, lon, lat in cells:
        cell = shapely_box(lon - 0.25, lat - 0.25, lon + 0.25, lat + 0.25)
        idx = [int(i) for i in tree.query(cell, predicate="intersects")]
        country, admin1, c_lead, a_lead = country_and_admin1(
            cell, polys, units, idx,
        )
        have = (generated["gaul0_code"].get(gid, -1),
                generated["gaul1_code"].get(gid, -1))
        if country != -1:
            coded += 1
        if (country, admin1) == have:
            continue
        country_differs = country != have[0]
        row = {
            "gid": gid, "lon": lon, "lat": lat,
            "delivered": gid in delivered,
            "level": "country" if country_differs else "admin1",
            "generated": {"gaul0_code": have[0], "gaul1_code": have[1]},
            "recomputed": {"gaul0_code": country, "gaul1_code": admin1},
            "lead": c_lead if country_differs else a_lead,
        }
        (too_close if row["lead"] < args.too_close else differing).append(row)

    def count(rows: list[dict], level: str, *, delivered_only: bool) -> int:
        return sum(
            1 for r in rows
            if r["level"] == level and (r["delivered"] or not delivered_only)
        )

    log.info("")
    log.info("=== RESULT ===")
    log.info("cells with a country in the recomputation: %d", coded)
    for level in ("country", "admin1"):
        log.info(
            "%s differs: %d cells (%d delivered); too close to call: %d",
            level,
            count(differing, level, delivered_only=False),
            count(differing, level, delivered_only=True),
            count(too_close, level, delivered_only=False),
        )
    losing = Counter(
        r["recomputed"]["gaul0_code"] for r in differing
        if r["level"] == "country"
    )
    if losing:
        log.info(
            "countries (gaul0_code) that should hold more cells, largest "
            "first: %s",
            ", ".join(f"{code}: {n}" for code, n in losing.most_common(10)),
        )

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({
            "too_close_threshold": args.too_close,
            "cells_checked": len(cells),
            "differing": differing,
            "too_close_to_call": too_close,
            "method": (
                "GAUL level 1; true area = sliver square degrees x "
                "cos(sliver latitude); country by summed area, then the "
                "largest admin-1 unit inside it"
            ),
        }, indent=2) + "\n")
        log.info("Wrote %s", args.out)

    if differing:
        log.error(
            "FAIL: %d cells carry a country or admin-1 unit other than the "
            "one covering most of the cell. The generated tables must not "
            "be published (ADR-039, C-382).", len(differing),
        )
        return 1
    log.info("PASS: every cell carries the country covering most of it, "
             "and that country's largest admin-1 unit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
