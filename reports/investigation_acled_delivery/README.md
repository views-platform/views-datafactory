# ACLED delivery investigation (#811), 2026-12-15

What the server's saved ACLED fetches show about how ACLED delivers and changes its data.
The facts drawn from it are in `docs/sources/acled.md`; the rule decided from them is in
ADR-052, amendment of 2026-12-15.

- `compare_fetches.py`: read-only script. It lists every saved fetch file of a year and compares
  each with the newest: per Saturday-to-Friday week, per month, and between consecutive fetches.
  Needs pyarrow only. It was first run on two local fetches of 2025 made a day apart (no
  difference reported) and on a copy altered on purpose (3 events removed, 2 added, 5 deaths
  changed, 1 date moved: reported exactly).
- `server_fetch_comparison_2026-12-15.txt`: its output on the production server on 2026-12-15,
  while the fetch of 2026-12-14 was the newest. 18 fetches of 2026 (29 June to 14 December) and
  four fetches of each year 2020 to 2025 (May to June 2026). The last lines are the ingestion
  ledger's newest entries.

How it was run on the server (it only reads):

    .venv/bin/python -I compare_fetches.py data/raw/acled provenance/acled/ingestion_ledger.jsonl

Limits: one year of fetches; no pause and no year change among them; "now" in every comparison is
the fetch of 2026-12-14, which is not final either. The duplicate-id warning on every ledger line
is false (#821).
