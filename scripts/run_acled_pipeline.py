#!/usr/bin/env python3
"""Run the full ACLED pipeline: harvest → consolidate → viewpoint → compile.

Usage:
    uv run python scripts/run_acled_pipeline.py
    uv run python scripts/run_acled_pipeline.py --start-year 2020 --end-year 2025
    uv run python scripts/run_acled_pipeline.py --skip-to compile

Requires ACLED_USERNAME and ACLED_PASSWORD environment variables.
"""

from __future__ import annotations

import argparse
import datetime
import os
import sys
from pathlib import Path

from datafactory_harvester.pipeline_runner import (
    PipelineStep,
    run_pipeline,
)

STEPS = ("harvest", "consolidate", "viewpoint", "compile")

#: The largest share of ACLED events that may lie in another GAUL country
#: than their own country's home (verify_event_countries.py). Measured on
#: 2026-12-14 on the laptop's ACLED data, fetched in May 2026: 1.04% by the
#: event's coordinates, 7.2% by the label of its grid cell. The bound sits
#: between, so the label rule fails it.
ACLED_MAX_COUNTRY_DISAGREEMENT = 0.04

#: The largest share of ACLED events that may have no unit. Measured on
#: 2026-12-14 on the same data: 0.059%. An event without a unit is in no
#: country's total. Events of the areas at sea below are not counted here.
ACLED_MAX_WITHOUT_UNIT = 0.003

#: Values of ACLED's ``country`` field that are areas at sea, not
#: countries. Their events lie in no GAUL unit, which is right, so the
#: country check does not judge them. The server's ACLED data of
#: 2026-12-15 holds these four; the laptop's data of May 2026 held none,
#: and the first server run of v1.24.0 stopped on them (#828). A new such
#: name stops the run until it is added here, so that a real country
#: without a unit cannot pass as one.
ACLED_AREAS_AT_SEA = (
    "Atlantic Ocean", "Indian Ocean", "Mediterranean Sea", "Pacific Ocean",
)


def _must_pass(name: str, exit_code: int) -> None:
    if exit_code != 0:
        msg = f"{name} failed (exit {exit_code}); see its output above"
        raise RuntimeError(msg)


def build_viewpoint_with_units(
    store_path: Path,
    viewpoint_path: Path,
    event_units_path: Path,
    gaul_supplement: Path,
) -> int:
    """Build the ACLED viewpoint with each event's own GAUL units.

    ADR-058: compute the coordinate -> unit table from this store, check
    it by another route, build the viewpoint on it, then compare the
    events' countries with ACLED's own. Any failed check stops here.

    Returns the number of events written.
    """
    import generate_event_units
    import verify_event_countries
    import verify_event_units

    from datafactory_viewpoint.builders.acled_v1 import (
        AcledViewpointConfig,
        build_acled_v1,
    )

    _must_pass("generate_event_units", generate_event_units.main([
        "--store", str(store_path), "--out", str(event_units_path),
        "--supplement", str(gaul_supplement),
    ]))
    _must_pass("verify_event_units", verify_event_units.main([
        "--units", str(event_units_path),
        "--supplement", str(gaul_supplement),
    ]))
    result = build_acled_v1(AcledViewpointConfig(
        consolidated_path=store_path,
        output_path=viewpoint_path,
        ledger_path=Path("provenance/viewpoint/acled_v1_ledger.jsonl"),
        event_units_path=event_units_path,
    ))
    _must_pass("verify_event_countries", verify_event_countries.main([
        "--viewpoint", str(viewpoint_path),
        "--id-field", "event_id_cnty",
        "--max-disagreement", str(ACLED_MAX_COUNTRY_DISAGREEMENT),
        "--max-without-unit", str(ACLED_MAX_WITHOUT_UNIT),
        "--areas-at-sea", *ACLED_AREAS_AT_SEA,
    ]))
    return result.n_events_output


def main() -> int:
    """Orchestrate the ACLED pipeline end-to-end."""
    parser = argparse.ArgumentParser(
        description="Run full ACLED pipeline (Layers 1–4)",
    )
    parser.add_argument(
        "--start-year", type=int, default=2020,
        help="Harvest start year (default: 2020)",
    )
    parser.add_argument(
        "--end-year", type=int, default=datetime.datetime.now(tz=datetime.UTC).year,
        help="Harvest end year (default: current year)",
    )
    parser.add_argument(
        "--skip-to",
        choices=("consolidate", "viewpoint", "compile"),
        default=None,
        help="Skip earlier steps (reuse existing data)",
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Force re-fetch even if data exists",
    )
    parser.add_argument(
        "--several-past-years",
        action="store_true",
        help="Let the harvest fetch more than one past year (a first "
        "harvest on a new machine). Write to ACLED first.",
    )
    parser.add_argument(
        "--force-no-lock",
        action="store_true",
        help="Bypass the pipeline writer lock (C-316) — only for "
        "deliberate recovery while no pipeline is running",
    )
    args = parser.parse_args()

    from datafactory_provenance import hold_pipeline_lock

    hold_pipeline_lock(force=args.force_no_lock)

    raw_dir = Path("data/raw/acled")
    store_path = Path(
        "data/consolidated/acled/acled_store.parquet",
    )
    viewpoint_path = Path("data/viewpoint/acled_v1.parquet")
    event_units_path = Path("data/crosswalks/event_units_acled.parquet")
    gaul_supplement = Path("data/raw/gaul_admin/supplement_azores.geojson")
    output_dir = Path("data/compiled/acled")

    # ── Step closures ───────────────────────────────────────────

    def harvest() -> None:
        if (
            not os.environ.get("ACLED_USERNAME")
            or not os.environ.get("ACLED_PASSWORD")
        ):
            msg = (
                "Set ACLED_USERNAME and ACLED_PASSWORD "
                "environment variables."
            )
            raise ValueError(msg)

        from datafactory_harvester.sources.acled import (
            AcledConfig,
            fetch_acled,
        )

        config = AcledConfig(
            start_year=args.start_year,
            end_year=args.end_year,
            data_dir=raw_dir,
            ledger_path=Path(
                "provenance/acled/ingestion_ledger.jsonl",
            ),
        )
        data_dir = fetch_acled(
            config, force_refresh=args.force,
            several_past_years=args.several_past_years,
        )

        import pyarrow.parquet as pq

        snapshots = sorted(data_dir.glob("acled_*.parquet"))
        total = sum(
            pq.read_metadata(s).num_rows for s in snapshots
        )
        print(
            f"  {total:,} events across "
            f"{len(snapshots)} snapshots → {data_dir}"
        )

    def check_harvest() -> str:
        snapshots = sorted(raw_dir.glob("acled_*.parquet"))
        if not snapshots:
            msg = (
                f"No ACLED snapshots in {raw_dir}. "
                f"Run without --skip-to first."
            )
            raise FileNotFoundError(msg)
        return f"{len(snapshots)} snapshots in {raw_dir}"

    def consolidate() -> None:
        from datafactory_consolidation.consolidators.acled import (
            AcledConsolidationConfig,
            consolidate_acled,
        )

        cons_config = AcledConsolidationConfig(
            source_dir=raw_dir,
            harvest_ledger_path=Path(
                "provenance/acled/ingestion_ledger.jsonl",
            ),
            output_path=store_path,
            ledger_path=Path(
                "provenance/consolidation/acled_ledger.jsonl",
            ),
        )
        result = consolidate_acled(cons_config)
        print(
            f"  {result.n_records_total:,} records "
            f"({result.n_records_new:,} new) → {store_path}"
        )

    def check_consolidate() -> str:
        if not store_path.exists():
            msg = f"Expected {store_path} but not found."
            raise FileNotFoundError(msg)
        return f"using {store_path}"

    def viewpoint() -> None:
        n_events = build_viewpoint_with_units(
            store_path, viewpoint_path, event_units_path, gaul_supplement,
        )
        print(f"  {n_events:,} events → {viewpoint_path}")

    def check_viewpoint() -> str:
        if not viewpoint_path.exists():
            msg = (
                f"Expected {viewpoint_path} but not found."
            )
            raise FileNotFoundError(msg)
        return f"using {viewpoint_path}"

    def compile_step() -> None:
        from datafactory_compilation import compile_grid
        from datafactory_compilation.compilation_config import (
            CompilationConfig,
            FeatureSpec,
        )
        from datafactory_priogrid import (
            GridConfig,
            TemporalConfig,
        )
        from datafactory_viewpoint.event_units import UNIT_COLUMNS

        config = CompilationConfig(
            source_path=viewpoint_path,
            grid_config=GridConfig(),
            temporal_config=TemporalConfig(
                start_year=args.start_year,
                end_year=args.end_year,
            ),
            features=(
                FeatureSpec("acled_count", "count"),
                FeatureSpec(
                    "acled_battles", "count",
                    {"event_type": "Battles"},
                ),
                FeatureSpec(
                    "acled_explosions", "count",
                    {"event_type": "Explosions/Remote violence"},
                ),
                FeatureSpec(
                    "acled_vac", "count",
                    {"event_type": "Violence against civilians"},
                ),
                FeatureSpec(
                    "acled_protests", "count",
                    {"event_type": "Protests"},
                ),
                FeatureSpec(
                    "acled_riots", "count",
                    {"event_type": "Riots"},
                ),
                FeatureSpec(
                    "acled_strategic", "count",
                    {"event_type": "Strategic developments"},
                ),
                FeatureSpec(
                    "acled_fatalities", "sum_field",
                    value_field="fatalities",
                ),
            ),
            output_dir=output_dir,
            ledger_path=Path(
                "provenance/compilation/acled_ledger.jsonl",
            ),
            date_field="event_date",
            # ACLED events are single-day points and nothing
            # relocates them, so the coordinates are the
            # authority here. Declared rather than inherited.
            pgid_field=None,
            lat_field="latitude",
            lon_field="longitude",
            # The country and admin-1 tables count events by each
            # event's own unit, not by the label of its cell (ADR-058).
            unit_fields=UNIT_COLUMNS,
        )
        result_dir = compile_grid(config)

        import numpy as np

        grid = np.load(result_dir / "grid.npy", mmap_mode="r")
        print(f"  Grid shape: {grid.shape}")
        print(f"  Output: {result_dir}")

    # ── Run pipeline ────────────────────────────────────────────

    pipeline_steps = (
        PipelineStep("harvest", harvest, check_harvest),
        PipelineStep(
            "consolidate", consolidate, check_consolidate,
        ),
        PipelineStep("viewpoint", viewpoint, check_viewpoint),
        PipelineStep("compile", compile_step),
    )

    result = run_pipeline(
        source_name="ACLED",
        steps=pipeline_steps,
        config_summary={
            "Layers": "1–4",
            "Range": f"{args.start_year}–{args.end_year}",
        },
        skip_to=args.skip_to,
    )

    if not result.success:
        return 1

    print("=" * 60)
    print(f"ACLED PIPELINE COMPLETE ({result.elapsed:.1f}s)")
    print()
    print(
        "Next: uv run python scripts/verify_acled_grid.py"
    )
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
