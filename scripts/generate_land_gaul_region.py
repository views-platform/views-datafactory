"""Generate the land_gaul bundled region (land ∩ GAUL coverage).

Reads:
  - region_definitions/land_pgids.json  (every land cell)
  - data/raw/gaul_admin/gaul0_code.parquet (area-majority assignments)

Writes:
  - region_definitions/land_gaul_pgids.json  (sorted int array), the
    tracked input the served reference set is generated from (#678)
  - the same bytes to src/datafactory_query/land_gaul_pgids.json, the copy
    installed consumers read, until ADR-054 part 3 deletes that package
  - Provenance ledger entry

The excluded cells are land cells no GAUL 2024 polygon overlaps: a few
remote islands, most of them coastal cells where GAUL's coastline stops
short of land PRIO-GRID counts. They are printed with coordinates.

Related: issue #159, ADR-039 (spatial truth ownership).
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from datafactory_priogrid import pgid_to_latlon
from datafactory_provenance import (
    DIGEST_SCHEME,
    LEDGER_VERSION,
    append_ledger_entry,
    compute_content_digest,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
)
logger = logging.getLogger(__name__)

DATASET_ID = "land_gaul_region"


_CODE_FILES = ["gaul0_code", "gaul1_code", "gaul2_code"]
_NAME_FILES = ["gaul0_name", "gaul1_name", "gaul2_name", "iso3_code"]


def _completeness_valid(gaul_dir: Path) -> set[int]:
    """Return gids where all 7 GAUL fields carry a real value."""
    valid: set[int] | None = None
    for name in _CODE_FILES:
        t = pq.read_table(gaul_dir / f"{name}.parquet")
        gids = t.column("gid").to_pylist()
        vals = t.column("value").to_pylist()
        s = {g for g, v in zip(gids, vals, strict=True) if v != -1}
        valid = s if valid is None else valid & s
    for name in _NAME_FILES:
        t = pq.read_table(gaul_dir / f"{name}.parquet")
        gids = t.column("gid").to_pylist()
        vals = t.column("value").to_pylist()
        s = {g for g, v in zip(gids, vals, strict=True) if v}
        valid = valid & s  # type: ignore[operator]
    return valid  # type: ignore[return-value]


def generate(
    land_json: Path,
    gaul_parquet: Path,
    output_json: Path,
    ledger_path: Path,
    gaul_dir: Path | None = None,
    package_copy: Path | None = None,
) -> dict:
    """Compute land ∩ GAUL and write the bundled JSON."""
    land_pgids = set(json.loads(land_json.read_text()))
    logger.info("Land cells: %d", len(land_pgids))

    table = pq.read_table(gaul_parquet)
    gids = table.column("gid").to_pylist()
    codes = table.column("value").to_pylist()
    gaul0_valid = {gid for gid, code in zip(gids, codes, strict=True) if code != -1}
    logger.info("GAUL-assigned cells (gaul0 != -1): %d", len(gaul0_valid))

    if gaul_dir is None:
        gaul_dir = gaul_parquet.parent
    complete_valid = _completeness_valid(gaul_dir)
    logger.info("GAUL-complete cells (all 7 fields): %d", len(complete_valid))

    if gaul0_valid != complete_valid:
        only_gaul0 = gaul0_valid - complete_valid
        only_complete = complete_valid - gaul0_valid
        msg = (
            f"Proxy/contract divergence: {len(only_gaul0)} cells have "
            f"gaul0 but incomplete metadata, {len(only_complete)} cells "
            f"are complete but gaul0=-1. GIDs (gaul0-only): "
            f"{sorted(only_gaul0)[:10]}"
        )
        raise ValueError(msg)

    gaul_valid = complete_valid

    land_gaul = sorted(land_pgids & gaul_valid)
    excluded = sorted(land_pgids - gaul_valid)

    logger.info("land_gaul (intersection): %d", len(land_gaul))
    logger.info("Excluded (land without GAUL): %d", len(excluded))

    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(land_gaul))
    if package_copy is not None:
        package_copy.write_text(json.dumps(land_gaul))

    content_digest = compute_content_digest(
        json.dumps(land_gaul).encode()
    )

    land_digest = compute_content_digest(land_json.read_bytes())
    gaul_digest = compute_content_digest(gaul_parquet.read_bytes())

    append_ledger_entry(ledger_path, {
        "dataset": DATASET_ID,
        "version": "v1",
        "method": "land_intersection_gaul_complete",
        "n_land": len(land_pgids),
        "n_gaul_valid": len(gaul_valid),
        "n_land_gaul": len(land_gaul),
        "n_excluded": len(excluded),
        "content_digest": content_digest,
        "source_land_digest": land_digest,
        "source_gaul_digest": gaul_digest,
        "digest_algorithm": DIGEST_SCHEME,
        "ledger_version": LEDGER_VERSION,
    })

    lats, lons = pgid_to_latlon(np.array(excluded))
    print(f"\n{'='*60}")
    print(f"Excluded cells ({len(excluded)} land cells without GAUL code):")
    print(f"{'='*60}")
    for gid, lat, lon in zip(excluded, lats.tolist(), lons.tolist(), strict=True):
        print(f"  gid={gid:<8d}  lat={lat:7.2f}  lon={lon:7.2f}")
    print(f"{'='*60}\n")

    return {
        "n_land": len(land_pgids),
        "n_land_gaul": len(land_gaul),
        "n_excluded": len(excluded),
        "digest": content_digest,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--land-json",
        type=Path,
        default=Path("region_definitions/land_pgids.json"),
    )
    parser.add_argument(
        "--gaul-parquet",
        type=Path,
        default=Path("data/raw/gaul_admin/gaul0_code.parquet"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("region_definitions/land_gaul_pgids.json"),
    )
    parser.add_argument(
        "--package-copy",
        type=Path,
        default=Path("src/datafactory_query/land_gaul_pgids.json"),
        help="also written, for installed consumers, until ADR-054 part 3",
    )
    parser.add_argument(
        "--ledger-path",
        type=Path,
        default=Path("provenance/gaul_admin/ingestion_ledger.jsonl"),
    )
    args = parser.parse_args()

    result = generate(
        land_json=args.land_json,
        gaul_parquet=args.gaul_parquet,
        output_json=args.output,
        package_copy=args.package_copy,
        ledger_path=args.ledger_path,
    )

    logger.info(
        "Done: %d land_gaul cells (%d excluded), digest=%s",
        result["n_land_gaul"],
        result["n_excluded"],
        result["digest"],
    )


if __name__ == "__main__":
    main()
