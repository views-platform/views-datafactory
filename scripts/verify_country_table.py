#!/usr/bin/env python3
"""Check the served country table against the event files, by another route.

ADR-058 clause 7. The country table's event columns reach the served file
through the compiler's unit table and the reference export. This script
takes none of that: it reads an event file (a viewpoint parquet) directly,
adds its rows up by the country each row carries and by month, and compares
the result with ``country_month.csv`` for every country and month.

The feature definitions below are a second copy of the compiler's, on
purpose. A change to one that is not made to the other fails here.

Usage:
    uv run python scripts/verify_country_table.py \\
        --served data/reference/country_month.csv \\
        --ucdp-viewpoint data/viewpoint/production_parity.parquet \\
        --acled-viewpoint data/viewpoint/acled_v1.parquet \\
        --ucdp-last-month 562
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pv
import pyarrow.parquet as pq

COUNTRY_COLUMN = "unit_gaul0_code"
NO_UNIT = -1
#: Month 1 is January 1980 (the VIEWS month scale).
EPOCH_YEAR = 1980
#: The served values are sums of whole numbers held as float32 per cell.
RTOL = 1e-6


class Feature(NamedTuple):
    """One served column: which rows it counts, and what it adds up."""

    name: str
    #: Column and value a row must have, or None for every row.
    where: tuple[str, object] | None
    #: The column to add up, or None to count rows.
    value: str | None


class Source(NamedTuple):
    date_column: str
    features: tuple[Feature, ...]


UCDP = Source("date_month", tuple(
    feature
    for kind, code in (("sb", 1), ("ns", 2), ("os", 3))
    for feature in (
        Feature(f"ged_{kind}_count", ("type_of_violence", code), None),
        Feature(f"ged_{kind}_best", ("type_of_violence", code), "best"),
    )
))

ACLED = Source("event_date", (
    Feature("acled_count", None, None),
    Feature("acled_battles", ("event_type", "Battles"), None),
    Feature("acled_explosions", ("event_type", "Explosions/Remote violence"), None),
    Feature("acled_vac", ("event_type", "Violence against civilians"), None),
    Feature("acled_protests", ("event_type", "Protests"), None),
    Feature("acled_riots", ("event_type", "Riots"), None),
    Feature("acled_strategic", ("event_type", "Strategic developments"), None),
    Feature("acled_fatalities", None, "fatalities"),
))


def month_ids(dates: pa.ChunkedArray) -> np.ndarray:
    """The VIEWS month id of each date (dates, timestamps or ISO text)."""
    as_dates = pc.cast(dates, pa.date32())
    years = pc.year(as_dates).to_numpy(zero_copy_only=False)
    months = pc.month(as_dates).to_numpy(zero_copy_only=False)
    return (years - EPOCH_YEAR) * 12 + months


def sums_from_events(
    viewpoint: Path, source: Source, columns: set[str] | None = None,
) -> dict[str, dict[tuple[int, int], float]]:
    """Each feature per (month id, country), added up from the event rows.

    With ``columns``, only the features of that name.
    """
    wanted_features = [
        f for f in source.features if columns is None or f.name in columns
    ]
    needed = {COUNTRY_COLUMN, source.date_column}
    for feature in wanted_features:
        if feature.where:
            needed.add(feature.where[0])
        if feature.value:
            needed.add(feature.value)
    table = pq.read_table(viewpoint, columns=sorted(needed))
    months = month_ids(table.column(source.date_column))
    countries = table.column(COUNTRY_COLUMN).to_numpy(zero_copy_only=False)
    keys = np.stack([months, countries], axis=1)
    out: dict[str, dict[tuple[int, int], float]] = {}
    for feature in wanted_features:
        keep = np.ones(len(keys), dtype=bool)
        if feature.where:
            column, wanted = feature.where
            keep = pc.equal(table.column(column), wanted).to_numpy(
                zero_copy_only=False,
            ).astype(bool)
        if feature.value:
            values = pc.fill_null(table.column(feature.value), 0).to_numpy(
                zero_copy_only=False,
            ).astype(np.float64)[keep]
        else:
            values = np.ones(int(keep.sum()), dtype=np.float64)
        unique, inverse = np.unique(keys[keep], axis=0, return_inverse=True)
        totals = np.bincount(
            inverse.ravel(), weights=values, minlength=len(unique),
        )
        out[feature.name] = {
            (int(m), int(c)): float(t)
            for (m, c), t in zip(unique, totals, strict=True)
        }
    return out


def compare(
    served: pa.Table,
    from_events: dict[str, dict[tuple[int, int], float]],
    last_month: int | None,
    source_name: str,
) -> list[str]:
    """What differs between the served table and the events' own sums.

    ``last_month`` is the source's last complete month: the served table
    holds zeros after it, so the events after it are left out here too.
    Events without a country (-1) are in no country row.
    """
    months = served.column("month_id").to_numpy()
    countries = served.column("country_id").to_numpy()
    rows = {
        (int(m), int(c)): i
        for i, (m, c) in enumerate(zip(months, countries, strict=True))
    }
    if len(rows) != len(months):
        return [f"{source_name}: the served table repeats a (month, country) row"]
    served_months = set(months.tolist())
    problems: list[str] = []
    for name, sums in from_events.items():
        if name not in served.column_names:
            problems.append(f"{source_name}: the served table has no column {name}")
            continue
        column = served.column(name).to_numpy(zero_copy_only=False).astype(np.float64)
        expected = np.zeros(len(column))
        missing: list[tuple[int, int]] = []
        for (month, country), total in sums.items():
            if (
                country == NO_UNIT
                or month not in served_months
                or (last_month is not None and month > last_month)
            ):
                continue
            row = rows.get((month, country))
            if row is None:
                if total:
                    missing.append((month, country))
            else:
                expected[row] = total
        if missing:
            problems.append(
                f"{source_name} {name}: {len(missing)} (month, country) with "
                f"events have no served row (first: {sorted(missing)[:3]})"
            )
        off = ~np.isclose(column, expected, rtol=RTOL, atol=1e-9)
        if off.any():
            first = int(np.argmax(off))
            problems.append(
                f"{source_name} {name}: {int(off.sum())} of {len(column)} "
                f"served values differ from the events' own sums (first: "
                f"month {int(months[first])}, country {int(countries[first])}: "
                f"served {column[first]}, events {expected[first]})"
            )
    return problems


def check(
    served_path: Path,
    ucdp_viewpoint: Path | None,
    acled_viewpoint: Path | None,
    ucdp_last_month: int | None,
    columns: list[str] | None = None,
) -> list[str]:
    """Every difference between the served table and the event files.

    ``columns`` are the served table's event columns. Each must be one this
    script defines: a column it cannot add up from the events is a problem,
    not a pass. A feature defined here and not among them is left out.
    Without ``columns`` every feature defined here must be in the table.
    """
    served = pv.read_csv(served_path)
    problems: list[str] = []
    defined = {f.name for source in (UCDP, ACLED) for f in source.features}
    if columns is not None:
        unknown = sorted(set(columns) - defined)
        if unknown:
            problems.append(
                f"the served event columns {unknown} have no second "
                "definition in verify_country_table.py, so they cannot be "
                "checked against the event files"
            )
    for name, viewpoint, source, last_month in (
        ("UCDP", ucdp_viewpoint, UCDP, ucdp_last_month),
        ("ACLED", acled_viewpoint, ACLED, None),
    ):
        if viewpoint is None:
            continue
        problems += compare(
            served,
            sums_from_events(
                viewpoint, source, None if columns is None else set(columns),
            ),
            last_month, name,
        )
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--served", type=Path, required=True,
                        help="country_month.csv")
    parser.add_argument("--ucdp-viewpoint", type=Path, default=None)
    parser.add_argument("--acled-viewpoint", type=Path, default=None)
    parser.add_argument(
        "--ucdp-last-month", type=int, default=None,
        help="UCDP's last complete month id; the served table holds zeros "
             "after it",
    )
    args = parser.parse_args(argv)
    if args.ucdp_viewpoint is None and args.acled_viewpoint is None:
        print("ERROR: give at least one event file", file=sys.stderr)
        return 2
    problems = check(
        args.served, args.ucdp_viewpoint, args.acled_viewpoint,
        args.ucdp_last_month,
    )
    for problem in problems:
        print(f"FAIL: {problem}", file=sys.stderr)
    if problems:
        return 1
    print("PASS: the served country table equals the events' own sums")
    return 0


if __name__ == "__main__":
    sys.exit(main())
