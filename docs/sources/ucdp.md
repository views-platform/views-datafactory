# UCDP/GED

| Field | Value |
|-------|-------|
| Provider | Uppsala University, Department of Peace and Conflict Research |
| Product | UCDP Georeferenced Event Dataset (GED) — annual, candidate monthly, .9 consolidated monthly |
| URL | https://ucdp.uu.se/apidocs/ |
| DOI | 10.1177/0022343311431070 |
| License | Creative Commons Attribution 4.0 (CC-BY-4.0) |
| Citation | Sundberg, R. & Melander, E. (2013). Introducing the UCDP Georeferenced Event Dataset. Journal of Peace Research 50(4): 523–532. doi:10.1177/0022343311431070 |
| Codebook | https://ucdp.uu.se/downloads/ged/ged-codebook.pdf |
| Upstream contact | UCDP (ucdp@pcr.uu.se) |
| Native format | JSON (API) |
| Native CRS | WGS84 (EPSG:4326) — point events with latitude/longitude |
| Native resolution | Point events (latitude, longitude) |
| Spatial extent | Global |
| Temporal coverage | 1989– |
| Temporal granularity | Daily events |
| Update cadence | Annual (GED release) + monthly (candidate + .9 consolidated) |
| Access method | REST API, token required |
| Authentication | `UCDP_API_TOKEN` environment variable, sent as the `x-ucdp-access-token` header (corrected 2026-12-12; the card said None) |
| Features produced | `ged_sb_best`, `ged_ns_best`, `ged_os_best`, `ged_sb_count`, `ged_ns_count`, `ged_os_count` |
| Grid layers | Harvest → Consolidation → Viewpoint → Compilation → Assembly |
| Selection ADR | Original source — no selection ADR (foundational) |
| Provenance ledger | `provenance/ucdp_annual/`, `provenance/ucdp_candidate/`, `provenance/ucdp_dot9/` |

## Description

The UCDP Georeferenced Event Dataset provides individual events of organised violence — state-based conflict, non-state conflict, and one-sided violence — with geographic coordinates and casualty estimates. Three data streams are harvested independently:

- **Annual (GED):** Definitive dataset released once per year, covering events through the previous calendar year. The most thoroughly coded and verified stream.
- **Candidate Monthly:** Preliminary monthly data with events coded in near real-time. Subject to revision.
- **.9 Consolidated Monthly:** Monthly aggregation retaining all candidate versions from January 2018 onward. Includes version metadata for tracking revisions.

UCDP is the foundational conflict data source for the VIEWS project and was the first source integrated into the data factory.

## Pipeline path

**Harvest → Consolidation → Viewpoint → Compilation → Assembly.** All three streams pass through every layer.

- **Harvest:** Fetches events from the UCDP API. Annual fetches all events; candidate and .9 discover and fetch all available versions. Digest-based caching skips unchanged versions.
- **Consolidation:** Merges annual, candidate, and .9 snapshots into a single version-aware event store with bitemporal metadata (`_source_type`, `_source_version`, `_ingested_at`).
- **Viewpoint:** Applies survivorship rules (which version of a duplicated event wins), temporal distribution (spreading multi-month summary events), and event filters (type_of_violence, precision).
- **Compilation:** Places events onto the PRIO-GRID (latlon → pgid) and aggregates per cell-month using declared strategies (count, sum_best, max_best).
- **Assembly:** Combined with ACLED, GHS-POP, GHS-BUILT-S, PRIO-GRID static, and GAUL admin into the final grid.

## Known limitations

- **Candidate revision.** Candidate events are preliminary and may be revised or removed in the next annual release. The consolidation layer preserves all versions; the viewpoint layer chooses which wins.
- **Geocoding precision.** Events vary in spatial precision from exact coordinates to country centroids. The `where_prec` field encodes this — viewpoints can filter by precision.
- **Summary events.** Some events span multiple months (`date_start` ≠ `date_end`). Temporal distribution strategies handle this, but the choice of strategy affects results.
- **Type of violence 4.** UCDP's published types of violence are 1 to 3, but the .9 release can hold events of type 4: UCDP 26.9.11 holds 36, with 1,707 deaths (measured 2026-12-24, issue #872). What type 4 means is not known from our documentation. Every UCDP viewpoint profile drops them (`max_type_of_violence` is 3), and every run's ledger counts them in `filtered_by_reason["max_type_of_violence"]`, as output rows (`rows`) and deaths (`best`), beside the other two filters (`min_priogrid_gid`, `exclude_where_prec`); the three row counts add up to `n_filtered`. The row counts include the rows created by spreading an event over months or cells, so they can exceed the number of events.
- **Annual lag.** The definitive GED release lags ~6 months behind real-time. Candidate data fills this gap but at lower confidence.

## Delivery facts (#750)

What we know about how UCDP delivers its updates, and how we know it. These are facts to reason from when choosing a check; they do not prescribe one. Kind is one of: **agreement** (promised by UCDP), **observed** (seen in the data, our code or our configuration), **assumption** (believed, not yet shown).

| Fact | Kind | Evidence |
|---|---|---|
| Updates are named `YY.0.M` (candidate), `YY.9.M` (.9) and `YY.1` (annual). | observed | File names of every local update: 64 candidate, 98 .9, 1 annual. Checked 2026-12-12. |
| A candidate or .9 update `YY.x.M` holds no event that starts after month M of 20YY, and its newest start month is month M. So the name says which month the update completes. | observed | Held on all 162 local candidate and .9 updates (candidate `20.0.10` to `26.0.3`, .9 `18.9.1` to `26.9.2`). Checked 2026-12-12. Updates newer than the local copy were not checked. |
| An update holds events that start in month M and end in a later month. Their end month is not yet complete when the update is published. | observed | 55 of 64 candidate updates (602 events) and 93 of 98 .9 updates (987 events) hold an event that ends after month M. Checked 2026-12-12. The viewpoint places a precisely dated event in its end month, so these events land in month M+1 (#748). |
| Those events are not repeated in the next candidate update; they stay in the harvest from the update that carried them. | observed | 0 of 46, checked by event id on five consecutive pairs of candidate updates in December 2026 (#748). A small sample. |
| The next .9 update does carry them again. | observed | 830 of 867 such events reappear by event id in the next .9 update, across all 92 local pairs of consecutive .9 updates. Checked 2026-12-13 (#748). The newest .9 update decides every start month in its window (ADR-023, amendment of 2026-12-24), so the next build places them. This is why UCDP values after the last complete month can be zeroed without losing events (ADR-052, amendment of 2026-12-13). |
| How far back an update reaches: a candidate update holds 1 to 13 months ending at month M (median 4); a .9 update holds 13 to 25 (median 13). | observed | The same local updates. Checked 2026-12-12. |
| Annual `YY.1` covers January 1989 to December 20(YY-1). | observed | `25.1` holds events starting 1989-01-01 to 2024-12-31 (384,918 events). One annual release checked, 2026-12-12. |
| The .9 update for month M is ready by the 20th of month M+1. | assumption | The operator's current understanding, stated 2026-12-12. No written agreement with UCDP is recorded in this repository. Our local ledgers cannot test it: they record bulk fetches (candidate updates on 2026-04-26, .9 updates on 2026-03-21 and 22), not when each update first appeared. The server's ledgers record when each monthly run first saw each update; not read yet. Consistent with it: the store built on 2026-12-02 held `26.9.10` (October), not November. |
| Our monthly run starts on the 21st at 00:00 UTC. | observed | The cron line recorded in the deployment guide and the deployment log. Read from those documents, not checked on the server. Neither document ties the day to UCDP's timing. |
| The harvest finds candidate and .9 updates by asking for each number in turn from January 2018, and stops at the first number that returns no events or an error. | observed | `discover_versions` and `discover_dot9_versions`. Whether UCDP's numbering can have holes is unknown (#751). The local candidate copy lacks `20.0.12` and `22.0.2`. |
| The API needs a token. | observed | `get_ucdp_token` reads `UCDP_API_TOKEN`; requests send it as `x-ucdp-access-token`. |

**Rules that rest on these facts.** UCDP's last complete month, read from the names of its updates: ADR-052, amendment of 2026-12-13. This card states the facts only.

## Units (#728)

Published in the store's `feature_units` attribute; declared in `PIPELINE_SOURCES`.

| Features | Unit | Evidence |
|---|---|---|
| `ged_*_best` | deaths (UCDP best estimate) | `sum_field` over the GED `best` field. A summary event spread over months has its deaths divided among the months, conserving the total (`_EXTENSIVE_FIELDS` in `temporal_distribution`; ADR-053). |
| `ged_*_count` | events (an event spread over cell-months counts once in each) | The `count` aggregation counts viewpoint rows per cell-month. The viewpoint writes one row per month and cell an event is spread to, so a spread event counts once in each, and the grid's total count exceeds the number of distinct events. |
