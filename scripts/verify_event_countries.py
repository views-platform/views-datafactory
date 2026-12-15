#!/usr/bin/env python3
"""Do the events' own countries agree with what the source says?

Every row of a UCDP or ACLED viewpoint carries `unit_gaul0_code`, the GAUL
country its coordinates lie in (ADR-058). The source also names a country
for each event, coded by people from the report of the event, with no
polygon involved. This script compares the two. The source's country
field is the one input here that was not made by this pipeline.

The two country lists differ (GAUL codes, source names), so no crosswalk
is used. For each country name of the source, the GAUL country most of its
events fall in is taken as that name's home. An event disagrees when its
own GAUL country is not its source country's home.

Some disagreement is real and expected: states that changed (events in
what is now South Sudan are coded Sudan before 2011), and areas GAUL codes
as their own units (Jammu and Kashmir, Palestine). Measured on 2026-12-14
on the viewpoints built on the laptop, whose ACLED data was fetched in May
2026: 2.86% of UCDP events and 1.04% of ACLED events by their own
coordinates, against 9.0% and 7.2% when the country is the label of the
event's grid cell. The bound given on the command line sits between the
two, so the label rule fails it.

A source can also name areas that are not countries. ACLED's country field
holds areas at sea (Pacific Ocean, Indian Ocean and others); the laptop's
data held none, and the first run on the server's data stopped on them
(#828). Events at sea lie in no GAUL unit, and that is right. Such areas
are named on the command line (``--areas-at-sea``) and are not judged: no
home is expected of them, and their events count neither as outside their
home nor as events without a unit. A name that is not on the list and whose
events have no unit still stops the run.

Because the home is taken from the data, a table that is wrong the same
way everywhere would agree with itself. So the run also fails when:

- too many events have no unit;
- "no unit" is the home of a source country with enough events to tell;
- the homes of the source countries collapse onto fewer GAUL countries;
- one event has rows in two countries, or a row without a code.

What this cannot see: a clean relabelling, where every event of one
source country is given another country's code and nothing else moves.
The homes stay distinct and nothing disagrees. A wrong lookup scatters
events inside countries and fails; an exchange of two whole countries
would pass.

Reads only. Exits 1 on any failure.

Usage:
    uv run python scripts/verify_event_countries.py \\
        --viewpoint data/viewpoint/kgi_kti_activity.parquet \\
        --id-field id --max-disagreement 0.06
    uv run python scripts/verify_event_countries.py --self-test
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.parquet as pq

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
)
log = logging.getLogger(__name__)

UNIT_COLUMN = "unit_gaul0_code"
NO_UNIT = -1

#: A source country needs this many events before its home is judged.
MIN_EVENTS_TO_JUDGE = 20

#: At least this share of the judged source countries must have a home of
#: their own. GAUL has more units than either source has countries, so
#: homes are shared only where a source splits what GAUL joins. Measured
#: on 2026-12-14: 99 of 99 for UCDP, 198 of 199 for ACLED.
MIN_DISTINCT_HOMES = 0.95

#: At most this share of events may have no unit. Measured on 2026-12-14:
#: 0.01% of UCDP events and 0.06% of ACLED events.
DEFAULT_MAX_WITHOUT_UNIT = 0.005


def judge(
    counts: dict[tuple[str, int], int],
    *,
    max_disagreement: float,
    max_without_unit: float = DEFAULT_MAX_WITHOUT_UNIT,
    areas_at_sea: frozenset[str] = frozenset(),
) -> tuple[list[str], dict]:
    """The failures, and the numbers behind them.

    ``counts`` maps (source country, own GAUL country) to a number of
    events. ``areas_at_sea`` are values of the source's country field that
    are not countries: their events are set aside before anything is
    judged, and reported under ``at_sea``.
    """
    at_sea: dict[str, Counter[int]] = defaultdict(Counter)
    by_source: dict[str, Counter[int]] = defaultdict(Counter)
    for (source, unit), n in counts.items():
        (at_sea if source in areas_at_sea else by_source)[source][unit] += n
    counts = {
        key: n for key, n in counts.items() if key[0] not in areas_at_sea
    }
    total = sum(counts.values())
    if total == 0:
        return ["there are no events"], {"events": 0}

    home = {
        source: min(units.items(), key=lambda item: (-item[1], item[0]))[0]
        for source, units in by_source.items()
    }
    disagree = {
        source: sum(n for unit, n in units.items() if unit != home[source])
        for source, units in by_source.items()
    }
    without_unit = sum(n for (_, unit), n in counts.items() if unit == NO_UNIT)
    judged = [s for s, units in by_source.items()
              if sum(units.values()) >= MIN_EVENTS_TO_JUDGE]
    stats = {
        "events": total,
        "source_countries": len(by_source),
        "disagreement": sum(disagree.values()) / total,
        "without_unit": without_unit / total,
        "judged_source_countries": len(judged),
        "distinct_homes": len({home[s] for s in judged}),
        "home": home,
        # area -> (its events, those of them without a unit)
        "at_sea": {
            area: (sum(units.values()), units.get(NO_UNIT, 0))
            for area, units in sorted(at_sea.items())
        },
        "most_disagreeing": sorted(
            ((s, disagree[s], sum(by_source[s].values())) for s in by_source),
            key=lambda item: -item[1],
        )[:8],
    }

    failures = []
    if stats["disagreement"] > max_disagreement:
        failures.append(
            f"{stats['disagreement']:.2%} of events lie in another GAUL "
            f"country than their source country's home; the bound is "
            f"{max_disagreement:.2%}"
        )
    if stats["without_unit"] > max_without_unit:
        failures.append(
            f"{stats['without_unit']:.2%} of events have no unit; the "
            f"bound is {max_without_unit:.2%}"
        )
    homeless = sorted(s for s in judged if home[s] == NO_UNIT)
    if homeless:
        failures.append(
            f"most events of {homeless[:5]} have no unit at all. If such a "
            f"name is a country, the lookup from coordinates to units is "
            f"broken for it. If it is an area at sea, name it to this check "
            f"(--areas-at-sea)"
        )
    # A name given as an area at sea must behave like one. Otherwise the
    # list could be used to stop the check from looking at a country.
    on_land = sorted(
        area for area, units in at_sea.items()
        if sum(units.values()) >= MIN_EVENTS_TO_JUDGE
        and 2 * units.get(NO_UNIT, 0) < sum(units.values())
    )
    if on_land:
        failures.append(
            f"{on_land[:5]} are named as areas at sea, but most of their "
            f"events lie in a GAUL unit"
        )
    if judged and stats["distinct_homes"] < MIN_DISTINCT_HOMES * len(judged):
        failures.append(
            f"{len(judged)} source countries have only "
            f"{stats['distinct_homes']} GAUL countries between them"
        )
    return failures, stats


def _self_test() -> int:
    """Prove each failure can happen, before trusting that none did."""
    def world(share_abroad: float, *, n_countries: int = 40) -> dict:
        counts: dict[tuple[str, int], int] = {}
        for c in range(n_countries):
            abroad = round(1000 * share_abroad)
            counts[(f"country {c}", 100 + c)] = 1000 - abroad
            if abroad:
                counts[(f"country {c}", 100 + (c + 1) % n_countries)] = abroad
        return counts

    right = world(0.03)
    by_cell_label = world(0.09)
    one_country = {(f"country {c}", 100): 1000 for c in range(40)}
    no_units = {(f"country {c}", NO_UNIT): 1000 for c in range(40)}
    many_at_sea = dict(right)
    many_at_sea[("country 0", NO_UNIT)] = 400
    an_ocean = dict(right)
    an_ocean[("an ocean", NO_UNIT)] = 1000
    an_ocean[("an ocean", 100)] = 200

    cases = [
        ("events by their own coordinates", right, 0),
        ("events by the label of their cell", by_cell_label, 1),
        ("every event in one country", one_country, 1),
        ("no event has a unit", no_units, 2),
        ("one event in a hundred has no unit", many_at_sea, 1),
        ("no events", {}, 1),
        ("an area at sea that was not named", an_ocean, 2),
    ]
    wrong = []
    for name, counts, want_at_least in cases:
        failures, _ = judge(counts, max_disagreement=0.06)
        ok = (not failures) if want_at_least == 0 else len(failures) >= want_at_least
        if not ok:
            wrong.append(f"{name}: failures {failures}")
    named, _ = judge(
        an_ocean, max_disagreement=0.06, areas_at_sea=frozenset({"an ocean"}),
    )
    if named:
        wrong.append(f"an area at sea that was named: failures {named}")
    misnamed, _ = judge(
        right, max_disagreement=0.06, areas_at_sea=frozenset({"country 0"}),
    )
    if not misnamed:
        wrong.append("a country named as an area at sea: no failure")
    if wrong:
        for line in wrong:
            log.error("SELF-TEST FAILED: %s", line)
        log.error("A clean result from this script would be meaningless.")
        return 1
    log.info("SELF-TEST PASSED: %d cases; the label-of-the-cell rule fails "
             "the bound.", len(cases) + 2)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--viewpoint", type=Path)
    ap.add_argument("--id-field", default="id",
                    help="The column naming the event a row belongs to.")
    ap.add_argument("--country-field", default="country",
                    help="The source's own country of the event.")
    ap.add_argument("--max-disagreement", type=float,
                    help="The largest share of events that may lie outside "
                         "their source country's home.")
    ap.add_argument("--max-without-unit", type=float,
                    default=DEFAULT_MAX_WITHOUT_UNIT)
    ap.add_argument("--areas-at-sea", nargs="*", default=[],
                    help="Values of the source's country field that are "
                         "areas at sea, not countries. Their events are not "
                         "judged.")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)

    if _self_test() != 0:
        return 1
    if args.self_test:
        return 0
    if args.viewpoint is None or args.max_disagreement is None:
        ap.error("--viewpoint and --max-disagreement are required")

    table = pq.read_table(
        args.viewpoint,
        columns=[args.id_field, args.country_field, UNIT_COLUMN],
    )
    without_code = table.column(UNIT_COLUMN).null_count
    if without_code:
        log.error("FAIL: %d rows have no code in %s. Every row carries a "
                  "country code, or -1.", without_code, UNIT_COLUMN)
        return 1
    events = table.group_by(args.id_field).aggregate([
        (UNIT_COLUMN, "min"), (UNIT_COLUMN, "max"), (args.country_field, "min"),
    ])
    split = pc.sum(pc.not_equal(
        events.column(f"{UNIT_COLUMN}_min"), events.column(f"{UNIT_COLUMN}_max"),
    )).as_py() or 0
    if split:
        log.error("FAIL: %d events have rows in more than one country. A "
                  "share of an event must stay in the event's own country.",
                  split)
        return 1

    pairs = events.group_by(
        [f"{args.country_field}_min", f"{UNIT_COLUMN}_min"],
    ).aggregate([([], "count_all")])
    counts: dict[tuple[str, int], int] = {}
    unnamed = 0
    for source, unit, n in zip(
        pairs.column(f"{args.country_field}_min").to_pylist(),
        pairs.column(f"{UNIT_COLUMN}_min").to_pylist(),
        pairs.column("count_all").to_pylist(),
        strict=True,
    ):
        if source is None or unit is None:
            unnamed += n
            continue
        counts[(str(source), int(unit))] = n

    failures, stats = judge(
        counts,
        max_disagreement=args.max_disagreement,
        max_without_unit=args.max_without_unit,
        areas_at_sea=frozenset(args.areas_at_sea),
    )
    log.info("")
    log.info("=== RESULT ===")
    log.info("%d events of %d source countries (%d events without a source "
             "country or a code, not counted)",
             stats["events"], stats.get("source_countries", 0), unnamed)
    if stats["events"]:
        log.info("outside their source country's home: %.2f%% (bound %.2f%%)",
                 100 * stats["disagreement"], 100 * args.max_disagreement)
        log.info("without a unit: %.3f%% (bound %.2f%%)",
                 100 * stats["without_unit"], 100 * args.max_without_unit)
        log.info("%d judged source countries have %d GAUL countries as home",
                 stats["judged_source_countries"], stats["distinct_homes"])
        for source, n, of in stats["most_disagreeing"]:
            log.info("  %s: %d of %d events elsewhere", source, n, of)
        for area, (n, n_without_unit) in stats["at_sea"].items():
            log.info("  at sea, not judged: %s: %d events, %d of them "
                     "without a unit", area, n, n_without_unit)
        missing = sorted(set(args.areas_at_sea) - set(stats["at_sea"]))
        if missing:
            log.info("  named as at sea and not in the data: %s", missing)
    if unnamed:
        failures.append(f"{unnamed} events have no source country or no code")
    if failures:
        for failure in failures:
            log.error("FAIL: %s", failure)
        return 1
    log.info("PASS: the events' own countries agree with the source's.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
