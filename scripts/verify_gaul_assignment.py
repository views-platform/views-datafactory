#!/usr/bin/env python3
"""Does each cell carry the country that covers most of it?

`generate_area_majority_gaul.py` writes one country, one admin-1 unit and
one district per PRIO-GRID cell. ADR-039 states the rule for the country:
the one covering most of the cell. From June to December 2026 the code
did something else (the single largest district won, and the country was
inherited from it), 288 cells carried the wrong country, and nothing
noticed until FAO's integrator compared our delivery with another source
(#763).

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

A cell can be too close to call: the two files do not trace a shared
border identically, so when two units each hold half a cell the routes
can disagree by the width of a line. Such a cell is reported, not failed,
only when the table holds the recomputation's runner-up and the winner's
lead over it is under `--too-close` of the cell. Every other difference
fails the run, and so does an input that codes no cell at all.

Not checked: the district. GAUL has no second file below level 2 to
recompute it from. The loaders and the supplement polygons are shared
with the generator, so the cells assigned from the supplement are not
checked by a different route.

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


Ranked = list[tuple[int, float]]


def rank_cell(
    cell, polys: list, units: list[tuple[int, int]], indices: list[int],
) -> tuple[Ranked, dict[int, Ranked]]:
    """True area per country, and per admin-1 unit inside each country.

    Both are ranked largest first; an exact tie goes to the lower code.
    Areas are shares of the cell. Empty when nothing covers the cell.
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
    cell_area = _true_area(cell)

    def ranked(areas: Counter[int]) -> Ranked:
        return sorted(
            ((code, area / cell_area) for code, area in areas.items()),
            key=lambda item: (-item[1], item[0]),
        )

    return ranked(by_country), {c: ranked(a) for c, a in by_admin1.items()}


def _verdict(have: int, ranking: Ranked, too_close: float) -> tuple[str, float]:
    """Compare one generated code with a ranking: agrees, too_close or differs.

    Too close means only this: the table holds the runner-up, and the
    winner leads it by less than ``too_close`` of the cell. A code that is
    not in the ranking at all, or a ranking with nothing in it, differs.
    """
    if not ranking:
        return ("agrees" if have == -1 else "differs"), 0.0
    winner, winner_share = ranking[0]
    if have == winner:
        return "agrees", 0.0
    if len(ranking) > 1 and have == ranking[1][0]:
        lead = winner_share - ranking[1][1]
        return ("too_close" if lead < too_close else "differs"), lead
    lead = winner_share - (ranking[1][1] if len(ranking) > 1 else 0.0)
    return "differs", lead


def judge_cell(
    have: tuple[int, int],
    countries: Ranked,
    admin1s: dict[int, Ranked],
    too_close: float,
) -> dict | None:
    """None when the generated pair stands; otherwise what differs and how.

    The admin-1 unit is judged inside the country the table holds, so a
    cell whose country is too close to call still has its admin-1 unit
    checked.
    """
    country_verdict, country_lead = _verdict(have[0], countries, too_close)
    recomputed_country = countries[0][0] if countries else -1
    if country_verdict == "differs":
        recomputed_admin1 = (
            admin1s[recomputed_country][0][0] if countries else -1
        )
        return {
            "level": "country", "status": "differs", "lead": country_lead,
            "recomputed": {"gaul0_code": recomputed_country,
                           "gaul1_code": recomputed_admin1},
        }
    within = admin1s.get(have[0], [])
    admin1_verdict, admin1_lead = _verdict(have[1], within, too_close)
    recomputed = {
        "gaul0_code": recomputed_country,
        "gaul1_code": within[0][0] if within else -1,
    }
    if admin1_verdict == "differs":
        return {"level": "admin1", "status": "differs", "lead": admin1_lead,
                "recomputed": recomputed}
    if country_verdict == "too_close":
        return {"level": "country", "status": "too_close",
                "lead": country_lead, "recomputed": recomputed}
    if admin1_verdict == "too_close":
        return {"level": "admin1", "status": "too_close",
                "lead": admin1_lead, "recomputed": recomputed}
    return None


def _self_test() -> int:
    """Prove the check can see the defect it exists for, and can fail.

    The drill cell follows the example in ADR-039's amendment of
    2026-12-07: 40% one unit of country A, and two units of country B that
    are each smaller (35% and 25%) and together larger. The rule
    "largest single unit" gives A. The country covering most of the cell
    is B. If the ranking does not answer B, a clean result from the script
    means nothing.

    The second half drills the comparison, where a check can pass for the
    wrong reason: a table value that is not the runner-up, a cell nothing
    covers, and a near-tie must each come out as the docstring says.
    """
    cell = shapely_box(0.0, 0.0, 0.5, 0.5)
    polys = [
        shapely_box(0.0, 0.0, 0.20, 0.5),    # country 1, unit 10: 40%
        shapely_box(0.20, 0.0, 0.375, 0.5),  # country 2, unit 20: 35%
        shapely_box(0.375, 0.0, 0.50, 0.5),  # country 2, unit 21: 25%
    ]
    units = [(1, 10), (2, 20), (2, 21)]
    countries, admin1s = rank_cell(cell, polys, units, [0, 1, 2])
    largest_single = max(
        range(3), key=lambda i: cell.intersection(polys[i]).area,
    )
    log.info(
        "self-test: country by summed area = %d; country of the largest "
        "single unit = %d", countries[0][0], units[largest_single][0],
    )
    failures = []
    if countries[0][0] != 2 or units[largest_single][0] != 1:
        failures.append("the ranking does not separate 'country covering "
                        "most of the cell' from 'country of the largest "
                        "single unit'")

    near_tie: Ranked = [(1, 0.50002), (2, 0.49998)]
    near_units = {1: [(10, 0.50002)], 2: [(20, 0.49998)]}
    cases = [
        ("the old rule's answer on the drill cell",
         judge_cell((1, 10), countries, admin1s, 1e-4), "differs"),
        ("the right answer on the drill cell",
         judge_cell((2, 20), countries, admin1s, 1e-4), None),
        ("a near-tie with the runner-up in the table",
         judge_cell((2, 20), near_tie, near_units, 1e-4), "too_close"),
        ("a near-tie with a third country in the table",
         judge_cell((3, 30), near_tie, near_units, 1e-4), "differs"),
        ("a near-tie with a third country that is in the cell",
         judge_cell((3, 30),
                    [(1, 0.49996), (2, 0.49994), (3, 0.0001)],
                    {1: [(10, 0.49996)], 2: [(20, 0.49994)],
                     3: [(30, 0.0001)]}, 1e-4), "differs"),
        ("a coded cell that nothing covers",
         judge_cell((1, 10), [], {}, 1e-4), "differs"),
        ("an uncoded cell that nothing covers",
         judge_cell((-1, -1), [], {}, 1e-4), None),
        ("the right country with a unit of another country",
         judge_cell((2, 10), countries, admin1s, 1e-4), "differs"),
    ]
    for name, got, want in cases:
        status = got["status"] if got else None
        if status != want:
            failures.append(f"{name}: got {status}, want {want}")
    if failures:
        for failure in failures:
            log.error("SELF-TEST FAILED: %s", failure)
        log.error("A clean result from this script would be meaningless.")
        return 1
    log.info("SELF-TEST PASSED: the ranking answers with the summed-area "
             "country, and the comparison fails where it must.")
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
        countries, admin1s = rank_cell(cell, polys, units, idx)
        have = (generated["gaul0_code"].get(gid, -1),
                generated["gaul1_code"].get(gid, -1))
        if countries:
            coded += 1
        finding = judge_cell(have, countries, admin1s, args.too_close)
        if finding is None:
            continue
        row = {
            "gid": gid, "lon": lon, "lat": lat,
            "delivered": gid in delivered,
            "generated": {"gaul0_code": have[0], "gaul1_code": have[1]},
            **finding,
        }
        (too_close if row["status"] == "too_close" else differing).append(row)

    if coded == 0:
        log.error(
            "FAIL: the recomputation gave no cell a country (%d cells, %d "
            "polygons). The inputs are empty or do not overlap; nothing "
            "was checked.", len(cells), len(polys),
        )
        return 1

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
            "be published (ADR-039, #763).", len(differing),
        )
        return 1
    log.info("PASS: every cell carries the country covering most of it, "
             "and that country's largest admin-1 unit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
