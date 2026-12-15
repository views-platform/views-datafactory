#!/usr/bin/env python3
"""Layer 1: Harvest ACLED data from the API.

Usage:
    uv run python scripts/harvest_acled.py --proof         # prove API access (1 page)
    uv run python scripts/harvest_acled.py                 # full harvest
    uv run python scripts/harvest_acled.py --force         # re-fetch

Fetches raw ACLED event data and stores as Parquet snapshots.
Does NOT consolidate, build viewpoints, or compile to grid.

Requires ACLED_USERNAME and ACLED_PASSWORD environment variables.
"""

from __future__ import annotations

import argparse
import datetime
import sys
import time
from pathlib import Path

from datafactory_harvester.harvest_runner import run_harvest
from datafactory_http import redact_url


def main() -> int:
    """Run the ACLED harvester."""
    parser = argparse.ArgumentParser(
        description="Harvest ACLED data (Layer 1)"
    )
    parser.add_argument(
        "--proof",
        action="store_true",
        help="Prove API access only (fetch 1 page, no storage)",
    )
    parser.add_argument(
        "--start-year",
        type=int,
        default=2020,
        help="Start year (default: 2020)",
    )
    parser.add_argument(
        "--end-year",
        type=int,
        default=datetime.datetime.now(tz=datetime.UTC).year,
        help="End year (default: current year)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Fetch every year from --start-year to --end-year again, "
        "whatever is stored, without the stop for several past years. For "
        "one year: --start-year Y --end-year Y --force.",
    )
    parser.add_argument(
        "--several-past-years",
        action="store_true",
        help="Let this run fetch more than one past year: a first harvest "
        "on a new machine. Several hundred requests; write to ACLED first "
        "(see the deployment guide). Without it such a run stops before "
        "any request.",
    )
    args = parser.parse_args()

    if args.proof:
        return _proof_of_access(args.start_year, args.end_year)

    return _full_harvest(
        args.start_year, args.end_year, args.force, args.several_past_years,
    )


def _proof_of_access(start_year: int, end_year: int) -> int:
    """Fetch 1 page to prove API connectivity. No storage."""
    sys.stdout.reconfigure(line_buffering=True)  # type: ignore[attr-defined]

    print("=" * 60)
    print("ACLED PROOF OF ACCESS")
    print(f"Date range: {start_year}-01-01 to {end_year}-12-31")
    print("=" * 60)
    print()

    from datafactory_harvester.sources.acled import (
        AcledConfig,
        fetch_paginated,
        get_acled_credentials,
    )

    try:
        username, password = get_acled_credentials()
        print(f"[auth] Username: {username}")
    except ValueError as e:
        print(f"[auth] FAIL: {e}")
        return 1

    config = AcledConfig(start_year=start_year, end_year=end_year)

    print("[fetch] Requesting 1 page from ACLED API...")
    t0 = time.monotonic()

    try:
        events = fetch_paginated(
            config, username, password, max_pages=1
        )
    except Exception as e:
        print(f"[fetch] FAIL: {e}")
        return 1

    elapsed = time.monotonic() - t0
    print(f"[fetch] Got {len(events)} events in {elapsed:.1f}s")
    print()

    if not events:
        print("WARNING: API returned 0 events. Check date range.")
        return 1

    print("Sample events:")
    for ev in events[:3]:
        print(
            f"  {ev.get('event_id_cnty', '?'):>12} | "
            f"{ev.get('event_date', '?')} | "
            f"{ev.get('country', '?')} | "
            f"{ev.get('event_type', '?')}"
        )
    if len(events) > 3:
        print(f"  ... and {len(events) - 3} more")

    print()
    print("=" * 60)
    print(
        f"ACCESS VERIFIED: fetched {len(events)} events "
        f"from ACLED API"
    )
    print("=" * 60)
    return 0


def _full_harvest(
    start_year: int, end_year: int, force: bool,
    several_past_years: bool = False,
) -> int:
    """Run the full ACLED harvest pipeline."""
    from datafactory_harvester.sources.acled import (
        AcledConfig,
        fetch_acled,
    )

    config = AcledConfig(
        start_year=start_year,
        end_year=end_year,
        data_dir=Path("data/raw/acled"),
        ledger_path=Path("provenance/acled/ingestion_ledger.jsonl"),
    )

    result = run_harvest(
        source_name="ACLED",
        fetch_fn=fetch_acled,
        config_summary={
            "Date range": f"{start_year}-01-01 to {end_year}-12-31",
            "Force refresh": str(force),
        },
        force_refresh=force,
        fetch_kwargs={
            "config": config, "several_past_years": several_past_years,
        },
    )

    if result.outcome == "failed":
        # `result.error` used to be dropped on the floor here. run_harvest
        # has already printed `FAIL: <exc>` to stdout, so under cron the
        # reason reaches logs/refresh.log and nowhere else — mode
        # rw-r-----, which is why the 2026-10-21 abort cost an hour and a
        # sudo (#513). The durable fix is the ledger entry the source now
        # writes; these two lines serve the OTHER way this script runs,
        # by hand during diagnosis, where stdout is the operator's
        # terminal: say the reason, then say which world-readable file
        # holds it for next time.
        #
        # Redacted even though run_harvest already printed it raw. Not a
        # fix for that path (it is shared by nine harvest scripts and
        # out of scope here — noted on #518); simply the correct thing to
        # do at a line this story owns.
        print(
            "[harvest] reason: "
            + redact_url(result.error or "<none recorded>")
        )
        # "look in" rather than "recorded in". This script cannot know
        # whether an entry was written: the source writes one on a fetch,
        # auth or validation failure, but `get_acled_credentials` raises
        # before the loop when ACLED_USERNAME/ACLED_PASSWORD is missing —
        # the most common operator error — and a snapshot write can fail
        # after a successful fetch. Both reach here with outcome
        # "failed" and no entry. Claiming one exists would send the
        # operator to grep a ledger that, being append-only, may answer
        # with a PREVIOUS run's failure. A confident wrong reason is
        # worse than no reason, which is the defect this story exists to
        # fix, so the line says where to look and the reason above is
        # the authority for this run.
        if "--several-past-years" in (result.error or ""):
            # The harvest refused to start (#817): nothing was requested
            # and no ledger entry was written. The reason above says what
            # to run; pointing at the ledger would show an older failure.
            return 1
        print(
            f"[harvest] look in {config.ledger_path} for an entry with "
            "outcome: failed — world-readable, no sudo needed; check its "
            "timestamp, the ledger is append-only"
        )
        return 1

    import pyarrow.parquet as pq

    data_dir = result.data
    snapshots = sorted(data_dir.glob("acled_*.parquet"))
    total_events = 0
    for snap in snapshots:
        n = pq.read_metadata(snap).num_rows
        total_events += n
        print(f"  {snap.name}: {n:,} events")
    print(
        f"[harvest] {total_events:,} events across "
        f"{len(snapshots)} snapshots in {data_dir}"
    )
    print(f"[harvest] Completed in {result.elapsed:.1f}s — PASS")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
