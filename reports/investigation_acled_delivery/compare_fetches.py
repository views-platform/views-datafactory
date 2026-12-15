"""Compare the saved fetches of one ACLED year with each other. Read-only.

Question: how much of a period had ACLED delivered on the day of a fetch, and
how much did events and deaths move afterwards? One fetch cannot say; two
fetches of the same months, made at different times, can.

Usage:  python -I 07_compare_fetches.py DATA_DIR [LEDGER]
  DATA_DIR  the folder holding acled_<year>_<year>.parquet and archive/
  LEDGER    optional: the ACLED ingestion ledger (jsonl), printed for reference

Needs pyarrow only. Opens files for reading and nothing else. No network.
A fetch's time is its file's modification time: archiving renames the file,
which keeps that time. The time in an archived file's NAME is when the next
fetch replaced it.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.parquet as pq

UTC = dt.timezone.utc
MONDAY_REGIONS = {
    "Western Africa", "Eastern Africa", "Middle Africa", "Southern Africa",
    "Northern Africa", "South America", "Central America", "Caribbean",
    "Middle East",
}
NAME = re.compile(r"^acled_(\d{4})_(\d{4})(?:_(\d{8}_\d{6}))?\.parquet$")
WEEKS_SHOWN = 8
MONTHS_SHOWN = 4


def release_day(region: str, country: str) -> str:
    """ACLED's stated upload day for a region: 'Mon' or 'Tue'."""
    if region in MONDAY_REGIONS:
        return "Mon"
    if region == "North America" and country not in ("United States", "Canada"):
        return "Mon"
    return "Tue"


def find_fetches(data_dir: Path) -> dict[str, list[dict]]:
    """Every fetch file by year span, oldest fetch first."""
    found: dict[str, list[dict]] = defaultdict(list)
    for path in [*data_dir.glob("acled_*.parquet"), *data_dir.glob("archive/acled_*.parquet")]:
        m = NAME.match(path.name)
        if not m:
            continue
        stat = path.stat()
        found[f"{m.group(1)}_{m.group(2)}"].append({
            "path": path,
            "fetched": dt.datetime.fromtimestamp(stat.st_mtime, tz=UTC),
            "replaced": m.group(3) or "(current file)",
            "bytes": stat.st_size,
        })
    for fetches in found.values():
        fetches.sort(key=lambda f: f["fetched"])
    return dict(sorted(found.items()))


def load(path: Path) -> dict[str, tuple[dt.date, int, int, str]]:
    """event id -> (event date, fatalities, ACLED upload time, release day)."""
    have = set(pq.read_schema(path).names)
    cols = [c for c in ("event_id_cnty", "event_date", "fatalities", "timestamp", "region", "country") if c in have]
    t = pq.read_table(path, columns=cols).to_pydict()
    n = len(t["event_id_cnty"])
    stamps = t.get("timestamp") or [0] * n
    regions = t.get("region") or [""] * n
    countries = t.get("country") or [""] * n
    out = {}
    for i in range(n):
        out[t["event_id_cnty"][i]] = (
            dt.date.fromisoformat(str(t["event_date"][i])[:10]),
            int(t["fatalities"][i] or 0),
            int(stamps[i] or 0),
            release_day(regions[i], countries[i]),
        )
    if len(out) != n:
        print(f"   NOTE {path.name}: {n - len(out)} repeated event ids; the last row of each is used")
    return out


def month_of(d: dt.date) -> str:
    return f"{d.year}-{d.month:02d}"


def months_back(month: str, k: int) -> str:
    y, m = int(month[:4]), int(month[5:])
    i = y * 12 + (m - 1) - k
    return f"{i // 12}-{i % 12 + 1:02d}"


def months_between(newer: str, older: str) -> int:
    return (int(newer[:4]) * 12 + int(newer[5:])) - (int(older[:4]) * 12 + int(older[5:]))


def week_start(d: dt.date) -> dt.date:
    """The Saturday that opens the Saturday-to-Friday week holding d."""
    return d - dt.timedelta(days=(d.weekday() - 5) % 7)


def pct(part: int, whole: int) -> str:
    return "    -" if whole == 0 else f"{100 * part / whole:5.1f}"


def per_month(then: dict, now: dict, fetched: dt.datetime) -> None:
    f_month = month_of(fetched.date())
    wanted = [months_back(f_month, k) for k in range(MONTHS_SHOWN)]
    rows = {m: Counter() for m in wanted}
    for eid, (d, fat, _, _) in then.items():
        m = month_of(d)
        if m not in rows:
            continue
        r = rows[m]
        r["n_then"] += 1
        r["fat_then"] += fat
        if eid not in now:
            r["removed"] += 1
            r["fat_removed"] += fat
            continue
        d2, fat2, _, _ = now[eid]
        if month_of(d2) != m:
            r["moved_out"] += 1
        if fat2 != fat:
            r["fat_changed"] += 1
            r["fat_change_net"] += fat2 - fat
            r["fat_change_abs"] += abs(fat2 - fat)
    for eid, (d, fat, _, _) in now.items():
        m = month_of(d)
        if m not in rows:
            continue
        r = rows[m]
        r["n_now"] += 1
        r["fat_now"] += fat
        if eid not in then:
            r["added"] += 1
            r["fat_added"] += fat
    print("   month    events: then     now  then/now%   added removed moved | deaths: then     now  then/now%  in added  in removed  changed events  net change  abs change")
    for m in reversed(wanted):
        r = rows[m]
        print(
            f"   {m}  {r['n_then']:12d} {r['n_now']:7d}   {pct(r['n_then'], r['n_now'])}  {r['added']:7d} {r['removed']:7d} {r['moved_out']:5d} |"
            f" {r['fat_then']:12d} {r['fat_now']:7d}   {pct(r['fat_then'], r['fat_now'])}  {r['fat_added']:8d}  {r['fat_removed']:10d}  {r['fat_changed']:14d}  {r['fat_change_net']:+10d}  {r['fat_change_abs']:10d}"
        )


def per_week(then: dict, now: dict, fetched: dt.datetime) -> None:
    this_week = week_start(fetched.date())
    starts = [this_week - dt.timedelta(days=7 * k) for k in range(WEEKS_SHOWN + 1)]
    rows = {(s, day): Counter() for s in starts for day in ("Mon", "Tue")}
    for label, events in (("then", then), ("now", now)):
        for d, fat, _, day in events.values():
            key = (week_start(d), day)
            if key in rows:
                rows[key]["n_" + label] += 1
                rows[key]["fat_" + label] += fat
    print("   week Sat..Fri            its Friday is N days before the fetch | upload day | events: then     now  then/now% | deaths: then     now  then/now%")
    for s in reversed(starts):
        friday = s + dt.timedelta(days=6)
        for day in ("Mon", "Tue"):
            r = rows[(s, day)]
            print(
                f"   {s} .. {friday}   {(fetched.date() - friday).days:4d}{'  (week not over)' if friday >= fetched.date() else '':16s}               |    {day}     |"
                f" {r['n_then']:12d} {r['n_now']:7d}   {pct(r['n_then'], r['n_now'])}   | {r['fat_then']:12d} {r['fat_now']:7d}   {pct(r['fat_then'], r['fat_now'])}"
            )


def newest(then: dict, fetched: dt.datetime) -> None:
    for day in ("Mon", "Tue"):
        dates = [d for d, _, _, g in then.values() if g == day]
        stamps = [ts for _, _, ts, g in then.values() if g == day]
        if not dates:
            continue
        top = max(dates)
        last_upload = dt.datetime.fromtimestamp(max(stamps), tz=UTC) if max(stamps) else None
        print(
            f"   {day}-regions: newest event {top} ({top:%a}), {(fetched.date() - top).days} days before the fetch;"
            f" newest ACLED upload time {last_upload:%Y-%m-%d %H:%M %a} UTC" if last_upload else f"   {day}-regions: newest event {top}; no upload times in file"
        )


def step(older: dict, newer: dict, fetched_older: dt.datetime) -> None:
    f_month = month_of(fetched_older.date())
    buckets = ["month of the older fetch or later", "1 month before", "2 months before", "3-5 months before", "6+ months before"]

    def bucket(d: dt.date) -> str:
        k = months_between(f_month, month_of(d))
        return buckets[0] if k <= 0 else buckets[1] if k == 1 else buckets[2] if k == 2 else buckets[3] if k <= 5 else buckets[4]

    rows = {b: Counter() for b in buckets}
    for eid, (d, fat, _, _) in newer.items():
        r = rows[bucket(d)]
        if eid not in older:
            r["added"] += 1
            r["fat_added"] += fat
        else:
            d1, fat1, _, _ = older[eid]
            if fat1 != fat:
                r["changed"] += 1
                r["net"] += fat - fat1
            if d1 != d:
                r["redated"] += 1
    for eid, (d, fat, _, _) in older.items():
        if eid not in newer:
            r = rows[bucket(d)]
            r["removed"] += 1
            r["fat_removed"] += fat
    print("   event month, counted from the older fetch |   added  deaths in added | removed  deaths in removed | deaths changed on  net change | date changed on")
    for b in buckets:
        r = rows[b]
        print(f"   {b:41s} | {r['added']:7d}  {r['fat_added']:15d} | {r['removed']:7d}  {r['fat_removed']:17d} | {r['changed']:17d}  {r['net']:+10d} | {r['redated']:15d}")


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    data_dir = Path(sys.argv[1])
    found = find_fetches(data_dir)
    print(f"=== ACLED fetch files under {data_dir} (times in UTC)")
    for span, fetches in found.items():
        for f in fetches:
            print(f"   {span}  fetched {f['fetched']:%Y-%m-%d %H:%M %a}  replaced at {f['replaced']:17s}  {f['bytes'] / 1e6:7.1f} MB  {f['path'].relative_to(data_dir)}")
    if not found:
        print("   none found")

    for span, fetches in found.items():
        if len(fetches) < 2:
            continue
        print(f"\n\n################ {span}: {len(fetches)} fetches. 'now' is the newest: fetched {fetches[-1]['fetched']:%Y-%m-%d %H:%M} UTC")
        now = load(fetches[-1]["path"])
        print(f"   now: {len(now)} events, {sum(v[1] for v in now.values())} deaths")
        previous = None
        for f in fetches[:-1]:
            then = load(f["path"])
            print(f"\n=== fetch of {f['fetched']:%Y-%m-%d %H:%M %a} UTC: {len(then)} events, {sum(v[1] for v in then.values())} deaths")
            top_stamp = max((v[2] for v in then.values()), default=0)
            if top_stamp and dt.datetime.fromtimestamp(top_stamp, tz=UTC) > f["fetched"]:
                print("   WARNING: an ACLED upload time in this file is later than the file's own time; the fetch time above is not to be trusted")
            print("--- newest event in this fetch")
            newest(then, f["fetched"])
            print("--- by week: what this fetch held ('then') against the newest fetch ('now')")
            per_week(then, now, f["fetched"])
            print("--- by month: what this fetch held ('then') against the newest fetch ('now')")
            per_month(then, now, f["fetched"])
            if previous is not None:
                print(f"--- what changed between the fetch of {previous[1]:%Y-%m-%d} and this one")
                step(previous[0], then, previous[1])
            previous = (then, f["fetched"])
        if previous is not None:
            print(f"\n=== newest fetch, {fetches[-1]['fetched']:%Y-%m-%d %H:%M %a} UTC")
            print("--- newest event in this fetch")
            newest(now, fetches[-1]["fetched"])
            print(f"--- what changed between the fetch of {previous[1]:%Y-%m-%d} and this one")
            step(previous[0], now, previous[1])

    if len(sys.argv) > 2 and Path(sys.argv[2]).exists():
        print("\n\n=== ledger entries (newest 40)")
        lines = Path(sys.argv[2]).read_text().splitlines()[-40:]
        for line in lines:
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            warns = "; ".join(str(w) for w in (e.get("warnings") or []))[:230]
            print(f"   {str(e.get('timestamp'))[:16]}  {str(e.get('version')):10s} {str(e.get('outcome')):9s} n={e.get('n_events')} max_date={e.get('max_date')}  {warns}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
