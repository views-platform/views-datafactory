#!/usr/bin/env python3
"""Check the served unit tables against the event files, by another route.

ADR-058 clause 7. The tables' event columns reach the served files through
the compiler's unit table and the reference export. This script takes none
of that: it reads an event file (a viewpoint parquet) directly, adds its
rows up by the country each row carries and by month, and compares the
result with ``country_month.csv`` for every country and month. Given the
admin-1 table, it does the same by the admin-1 unit each row carries.

The feature definitions below are a second copy of the compiler's, on
purpose. A change to one that is not made to the other fails here.

Usage:
    uv run python scripts/verify_country_table.py \\
        --served data/reference/country_month.csv \\
        --ucdp-viewpoint data/viewpoint/production_parity.parquet \\
        --acled-viewpoint data/viewpoint/acled_v1.parquet \\
        --admin1 data/reference/admin1_month.parquet \\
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

#: The column of an event row that names its unit, and the key column of
#: the served table it is compared with.
COUNTRY = ("unit_gaul0_code", "country_id")
ADMIN1 = ("unit_gaul1_code", "gaul1_code")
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
    """The VIEWS month id of each date, NaN where there is none.

    Dates, timestamps, or ISO text with or without a time of day.
    """
    stamps = pc.cast(dates, pa.timestamp("s"))
    years = pc.year(stamps).to_numpy(zero_copy_only=False).astype(np.float64)
    months = pc.month(stamps).to_numpy(zero_copy_only=False).astype(np.float64)
    return (years - EPOCH_YEAR) * 12 + months


def sums_from_events(
    viewpoint: Path, source: Source, columns: set[str] | None = None,
    unit_column: str = COUNTRY[0],
) -> dict[str, dict[tuple[int, int], float]]:
    """Each feature per (month id, unit), added up from the event rows.

    With ``columns``, only the features of that name. A row without a date
    is in no month and is left out, as the compiler leaves it out.
    """
    wanted_features = [
        f for f in source.features if columns is None or f.name in columns
    ]
    needed = {unit_column, source.date_column}
    for feature in wanted_features:
        if feature.where:
            needed.add(feature.where[0])
        if feature.value:
            needed.add(feature.value)
    table = pq.read_table(viewpoint, columns=sorted(needed))
    months = month_ids(table.column(source.date_column))
    dated = ~np.isnan(months)
    units = table.column(unit_column).to_numpy(zero_copy_only=False)
    keys = np.stack(
        [np.where(dated, months, 0).astype(np.int64), units.astype(np.int64)],
        axis=1,
    )
    out: dict[str, dict[tuple[int, int], float]] = {}
    for feature in wanted_features:
        keep = dated.copy()
        if feature.where:
            column, wanted = feature.where
            keep &= pc.fill_null(
                pc.equal(table.column(column), wanted), False,
            ).to_numpy(zero_copy_only=False).astype(bool)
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
    key: str = COUNTRY[1],
) -> list[str]:
    """What differs between the served table and the events' own sums.

    ``last_month`` is the source's last complete month: the served table
    holds zeros after it, so the events after it are left out here too.
    Events without a unit (-1) are in no row. ``key`` is the served
    table's unit column.
    """
    months = served.column("month_id").to_numpy()
    countries = served.column(key).to_numpy()
    rows = {
        (int(m), int(c)): i
        for i, (m, c) in enumerate(zip(months, countries, strict=True))
    }
    if len(rows) != len(months):
        return [f"{source_name}: the served table repeats a (month, {key}) row"]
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
                f"{source_name} {name}: {len(missing)} (month, {key}) with "
                f"events have no served row (first: {sorted(missing)[:3]})"
            )
        off = ~np.isclose(column, expected, rtol=RTOL, atol=1e-9)
        if off.any():
            first = int(np.argmax(off))
            problems.append(
                f"{source_name} {name}: {int(off.sum())} of {len(column)} "
                f"served values differ from the events' own sums (first: "
                f"month {int(months[first])}, {key} {int(countries[first])}: "
                f"served {column[first]}, events {expected[first]})"
            )
    return problems


def check(
    served_path: Path,
    ucdp_viewpoint: Path | None,
    acled_viewpoint: Path | None,
    ucdp_last_month: int | None,
    columns: list[str] | None = None,
    admin1_path: Path | None = None,
    acled_last_month: int | None = None,
) -> list[str]:
    """Every difference between the served tables and the event files.

    Every feature this script defines that the country table holds is
    compared, whatever the caller thinks of it. ``columns`` are what the
    caller says the table's event columns are: each must be one this script
    defines, because a column it cannot add up from the events is a
    problem, not a pass. Without ``columns`` every feature defined here
    must be in the table. With ``admin1_path``, the admin-1 table is
    compared in the same way by each row's admin-1 unit.

    ``ucdp_last_month`` and ``acled_last_month`` are each source's last
    valid month as the store publishes it: the tables hold zeros after it,
    so that source's events after it are left out of the comparison.
    """
    served = pv.read_csv(served_path)
    tables = [(served, COUNTRY, "")]
    if admin1_path is not None:
        tables.append((pq.read_table(admin1_path), ADMIN1, " (admin-1)"))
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
        ("ACLED", acled_viewpoint, ACLED, acled_last_month),
    ):
        if viewpoint is None:
            continue
        for table, (unit_column, key), label in tables:
            problems += compare(
                table,
                sums_from_events(
                    viewpoint, source,
                    None if columns is None else set(table.column_names),
                    unit_column,
                ),
                last_month, name + label, key,
            )
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--served", type=Path, required=True,
                        help="country_month.csv")
    parser.add_argument("--ucdp-viewpoint", type=Path, default=None)
    parser.add_argument("--acled-viewpoint", type=Path, default=None)
    parser.add_argument("--admin1", type=Path, default=None,
                        help="admin1_month.parquet, compared in the same way")
    parser.add_argument(
        "--ucdp-last-month", type=int, default=None,
        help="UCDP's last complete month id; the served table holds zeros "
             "after it",
    )
    parser.add_argument(
        "--acled-last-month", type=int, default=None,
        help="ACLED's last valid month id (ADR-052, amendment of "
             "2026-12-15); the served table holds zeros after it",
    )
    args = parser.parse_args(argv)
    if args.ucdp_viewpoint is None and args.acled_viewpoint is None:
        print("ERROR: give at least one event file", file=sys.stderr)
        return 2
    problems = check(
        args.served, args.ucdp_viewpoint, args.acled_viewpoint,
        args.ucdp_last_month, admin1_path=args.admin1,
        acled_last_month=args.acled_last_month,
    )
    for problem in problems:
        print(f"FAIL: {problem}", file=sys.stderr)
    if problems:
        return 1
    print("PASS: the served tables equal the events' own sums")
    return 0


if __name__ == "__main__":
    sys.exit(main())
