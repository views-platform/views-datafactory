#!/usr/bin/env python3
"""Layer 4: Compile event data onto the PRIO-GRID.

Usage:
    uv run python scripts/compile_grid.py
    uv run python scripts/compile_grid.py --source data/viewpoint/parity.parquet
    uv run python scripts/compile_grid.py --end-year 2026

Reads a viewpoint Parquet and produces npy arrays on the 259,200-cell
PRIO-GRID.

The source must carry `priogrid_gid` -- the cell the viewpoint's spatial
allocator decided -- because that field is the placement authority and
`--pgid-field` defaults to it. For a raw event Parquet that has only
lat, lon and a date, pass `--pgid-field ''` to place by coordinates
instead.

Does NOT fetch data, consolidate, or build viewpoints.
"""

from __future__ import annotations

import argparse
import datetime
import logging
import sys
import time
from pathlib import Path


def main() -> int:
    """Compile events to PRIO-GRID."""
    sys.stdout.reconfigure(line_buffering=True)  # type: ignore[attr-defined]

    parser = argparse.ArgumentParser(
        description="Compile to PRIO-GRID (Layer 4)"
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=Path(
            "data/viewpoint/production_parity.parquet"
        ),
        help="Source Parquet file",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/compiled"),
        help="Output directory for grid.npy + sidecars",
    )
    parser.add_argument(
        "--start-year",
        type=int,
        default=1989,
        help="Temporal range start year (default: 1989)",
    )
    parser.add_argument(
        "--end-year",
        type=int,
        default=datetime.datetime.now(tz=datetime.UTC).year,
        help="Temporal range end year (default: current year)",
    )
    parser.add_argument(
        "--date-field",
        default="date_month",
        help=(
            "Date column for temporal binning "
            "(default: date_month for viewpoint output, "
            "use date_start for raw data)"
        ),
    )
    parser.add_argument(
        "--pgid-field",
        default="priogrid_gid",
        help=(
            "Column holding a cell an upstream stage already decided; "
            "it wins over the coordinates, which stay as the fallback "
            "for rows where it is null or out of range (ADR-015). "
            "Pass an empty string to place purely by coordinates "
            "(default: priogrid_gid)"
        ),
    )
    parser.add_argument(
        "--provenance-dir",
        type=Path,
        default=Path("provenance"),
        help="Provenance directory",
    )
    parser.add_argument(
        "--unit-table",
        action="store_true",
        help="Also write unit_month.parquet: the same features summed by "
        "each row's own country and admin-1 unit (ADR-058). The source "
        "must carry unit_gaul0_code and unit_gaul1_code.",
    )
    args = parser.parse_args()

    # Without this, every logger.info in the compilation layer is
    # discarded: no handler is configured, and Python's lastResort
    # handler only emits WARNING and above. The placement counters --
    # how many rows used the declared cell and how many fell back --
    # are INFO, so they were written and never seen, which is the same
    # "correct code that never runs" shape as the skipped test that let
    # the seam ship in the first place. ADR-008 wants the pipeline
    # observable; a counter nobody can read is not observability.
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    print("=" * 60)
    print("PRIO-GRID COMPILER (Layer 4)")
    print(f"Source: {args.source}")
    print(f"Output: {args.output_dir}")
    print(
        f"Temporal: {args.start_year}-01 to "
        f"{args.end_year}-12"
    )
    print(f"Date field: {args.date_field}")
    print(
        "Placement: "
        + (
            f"{args.pgid_field}, coordinates as fallback"
            if args.pgid_field
            else "coordinates only"
        )
    )
    print("=" * 60)
    print()

    if not args.source.exists():
        print(f"FAIL: Source not found: {args.source}")
        print(
            "Run scripts/build_viewpoint.py first."
        )
        return 1

    from datafactory_compilation.preflight import (
        reject_ignored_allocation,
        reject_ignored_declared_cell,
    )

    # Both axes, because the allocator decides on both and the compiler
    # can discard either independently.
    for refusal in (
        reject_ignored_allocation(args.source, args.date_field),
        reject_ignored_declared_cell(args.source, args.pgid_field),
    ):
        if refusal is not None:
            print(refusal)
            return 1

    from datafactory_compilation import compile_grid
    from datafactory_compilation.compilation_config import (
        CompilationConfig,
        FeatureSpec,
    )
    from datafactory_priogrid import GridConfig, TemporalConfig
    from datafactory_viewpoint.event_units import UNIT_COLUMNS

    # Disaggregated by UCDP type of violence:
    #   1 = state-based (sb), 2 = non-state (ns), 3 = one-sided (os)
    config = CompilationConfig(
        source_path=args.source,
        grid_config=GridConfig(),
        temporal_config=TemporalConfig(
            start_year=args.start_year,
            end_year=args.end_year,
        ),
        features=(
            FeatureSpec(
                "ged_sb_count", "count",
                {"type_of_violence": 1},
            ),
            FeatureSpec(
                "ged_sb_best", "sum_field",
                {"type_of_violence": 1},
            ),
            FeatureSpec(
                "ged_ns_count", "count",
                {"type_of_violence": 2},
            ),
            FeatureSpec(
                "ged_ns_best", "sum_field",
                {"type_of_violence": 2},
            ),
            FeatureSpec(
                "ged_os_count", "count",
                {"type_of_violence": 3},
            ),
            FeatureSpec(
                "ged_os_best", "sum_field",
                {"type_of_violence": 3},
            ),
        ),
        output_dir=args.output_dir,
        ledger_path=(
            args.provenance_dir
            / "compilation"
            / "ledger.jsonl"
        ),
        date_field=args.date_field,
        pgid_field=args.pgid_field or None,
        unit_fields=UNIT_COLUMNS if args.unit_table else None,
    )

    n_cells = config.grid_config.n_cells
    n_months = config.temporal_config.n_steps
    print(f"Grid: {n_cells:,} cells x {n_months} months")
    print()

    t0 = time.monotonic()
    try:
        import numpy as np

        output_dir = compile_grid(config)
        elapsed = time.monotonic() - t0

        from datafactory_priogrid.grid_config import DEFAULT_GRID_CONFIG

        grid = np.load(output_dir / "grid.npy")
        DEFAULT_GRID_CONFIG.assert_grid_shape(grid)
        # [T, H, W, C] — sum first feature across all dims
        first_feat = grid[:, :, :, 0]

        print(f"Grid shape: {grid.shape}")
        print(f"  [T={grid.shape[0]}, "
              f"H={grid.shape[1]}, "
              f"W={grid.shape[2]}, "
              f"C={grid.shape[3]}]")
        print(
            f"Non-zero bins: "
            f"{(first_feat > 0).sum():,}"
        )
        print(
            f"Total across all features: "
            f"{grid.sum():,.0f}"
        )
        print(f"Output: {output_dir}")
        print(f"Time: {elapsed:.1f}s")
        print("PASS")
        return 0
    except Exception as e:
        print(f"FAIL: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
