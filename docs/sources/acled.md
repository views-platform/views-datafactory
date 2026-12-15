# ACLED

| Field | Value |
|-------|-------|
| Provider | ACLED (Armed Conflict Location & Event Data Project) |
| Product | ACLED event-level conflict and protest data |
| URL | https://acleddata.com/ |
| DOI | 10.1177/0022343310378914 |
| License | ACLED Terms of Use — free for academic use, registration required |
| Citation | Raleigh, C., Linke, A., Hegre, H. & Karlsen, J. (2010). Introducing ACLED: An Armed Conflict Location and Event Dataset. Journal of Peace Research 47(5): 651–660. doi:10.1177/0022343310378914 |
| Codebook | https://acleddata.com/acleddatanew/wp-content/uploads/dlm_uploads/2019/04/ACLED-Codebook_2019FINAL.docx.pdf |
| Upstream contact | Katayoun (ACLED data team) — contact before large re-fetches |
| Native format | JSON (API) |
| Native CRS | WGS84 (EPSG:4326) — point events with latitude/longitude |
| Native resolution | Point events (latitude, longitude) |
| Spatial extent | Global |
| Temporal coverage | 1997– |
| Temporal granularity | Daily events |
| Update cadence | Weekly |
| Access method | REST API, OAuth2 password grant (ADR-026), cursor pagination (`&cursor=X`) |
| Authentication | OAuth2 (username + API key → bearer token). Credential sharing prohibited by EULA. |
| Features produced | `acled_battles`, `acled_explosions`, `acled_vac`, `acled_protests`, `acled_riots`, `acled_strategic`, `acled_fatalities`, `acled_count` |
| Grid layers | Harvest → Consolidation → Viewpoint → Compilation → Assembly |
| Selection ADR | [ADR-028](../ADRs/028_acled_consolidation_and_viewpoint.md) |
| Provenance ledger | `provenance/acled/ingestion_ledger.jsonl` |

## Description

ACLED provides real-time data on political violence and protest events worldwide. Unlike UCDP, ACLED covers a broader taxonomy including protests, riots, and strategic developments alongside battles and violence against civilians. Events are single-day atomic records — no multi-day spanning — which simplifies temporal assignment compared to UCDP.

ACLED is the second conflict data source in the data factory, complementing UCDP's focus on organised violence with broader coverage of political contention.

## Pipeline path

**Harvest → Consolidation → Viewpoint → Compilation → Assembly.**

- **Harvest:** Fetches events from the ACLED API using OAuth2 authentication. Year-by-year harvesting adopted May 2026 (courtesy protocol — contact Katayoun before large re-fetches). Within a year, `fetch_paginated()` in `acled.py` walks the API with **cursor pagination** (see below). ~4.2 GB total across all years.
- **Consolidation:** Merges weekly snapshots into a version-aware event store. Simpler than UCDP — single stream, no candidate/annual distinction.
- **Viewpoint:** Applies event type filtering and aggregation. No survivorship rules needed (single stream). No temporal distribution needed (single-day events).
- **Compilation:** Places events onto the PRIO-GRID (latlon → pgid) and aggregates per cell-month using declared strategies.
- **Assembly:** Combined with UCDP, GHS-POP, GHS-BUILT-S, PRIO-GRID static, and GAUL admin into the final grid.

## Pagination

ACLED deprecated offset (`&page=N`) pagination on **2026-10-27** and we migrated to cursors
before that date (#487). The contract, confirmed against a live response on 2026-10-10:

| Thing | Value |
|---|---|
| Parameter | `&cursor=X`, starting at `&cursor=0` |
| Continuation token | `next_cursor`, a **top-level key in the JSON body** |
| Type | integer (observed values are monotonically increasing, consistent with row ids) |
| End of series | `next_cursor` is `null` — **the only authoritative terminator** |
| Precedence | if both `cursor` and `page` are sent, cursor wins and `page` is ignored *silently* |
| CSV | under `_format=csv` the value moves to an `X-Next-Cursor` response header; we use `_format=json` |
| Unsupported | `export_type=monadic` must keep `&page=X`. We never request monadic exports |

**A short page is not the end of the series.** Under offset pagination it was, and
`fetch_paginated()` used to stop on `len(results) < page_size`. That inference is invalid under
cursor pagination and the break was deleted; keeping it is how the migration would have silently
truncated a harvest. Two conditions now raise rather than guess (ADR-011): a response with no
`next_cursor` key, and a response with no events while the cursor is still live.

Because the cursor is an integer, `0` is both the starting value and falsy — so termination tests
`is None` and never falsiness.

Parity between the two methods was measured before the deadline and the recording is kept, because
the comparison cannot be repeated: see `reports/investigation_acled_cursor/findings.md` and
`tests/test_acled_cursor_parity_fixture.py`.

## Known limitations

- **Authentication required.** Each user must have their own ACLED credentials. OAuth2 tokens expire and must be refreshed.
- **No total unless asked for.** By default the response reports `count: null` and `total_count: null`, re-confirmed under cursor pagination on 2026-10-10. Asked with `with_total=true` the API does report a total; the harvest does not send it, so a fetch is not checked against a figure from ACLED today (#510). This is why ACLED is exempt from [ADR-027](../ADRs/027_harvest_count_verification.md) for now.
- **Rate limiting.** The API has rate limits. The harvester respects these, but large historical re-fetches should be coordinated with ACLED.
- **Taxonomy differences.** ACLED's event taxonomy does not map 1:1 to UCDP's. The 8 features in the compiled grid are ACLED-native categories, not harmonised with UCDP.
- **Which years are fetched again.** Every run fetches the current year. A past year is kept as it was last fetched, because ACLED asked us in May 2026 not to fetch every year on every run. One exception: a year that was last fetched before ACLED had delivered all of it is fetched one more time, by the first run at least 19 days after the year ended, from 20 January, in practice the scheduled run of the 21st; a run before that day keeps the year (`_year_is_cached`, #814). So each year costs ACLED's service exactly one further fetch. The day rests on when ACLED has resumed uploading after its year-end pause in the years we can see (Delivery facts below), not on a promise.
- **A run never fetches several past years unasked.** If more than one past year counts as not fetched (the snapshots or the ledger are missing), the harvest stops before any request and says what allows it: `--several-past-years`, or `ACLED_SEVERAL_PAST_YEARS=1` for the monthly script (`_refuse_several_past_years`, #817). A first harvest on a new machine uses it, after writing to ACLED. `--force` is the other way to fetch every year; it is a decision too, and it does not stop.
- **Historical revisions are picked up for the current year, and once more for the year just ended.** ACLED changes and deletes events after publishing them. A changed event of the current year replaces the stored one at the next fetch, and the January fetch of the year just ended does the same for that year. After that a past year is not fetched again, so our copy of it is as ACLED had it then (the store's `acled_fetched_per_batch` gives the dates). ACLED's later changes to past years are not picked up; that part of #814 is open.
- **Deleted events stay.** The consolidated store replaces and adds events; it never removes one that ACLED has deleted. Not measured how many there are (#803).

## Delivery facts (#750)

What we know about how ACLED delivers and changes its data, and how we know it. These are facts to reason from when choosing a rule or a check; they do not prescribe one. Kind is one of: **agreement** (stated by ACLED; for ACLED this means its public pages, nothing was agreed with us), **observed** (seen in the data, our code or our configuration), **assumption** (believed, not yet shown).

The observed facts about uploads were measured on 2026-12-15 on one stored fetch: 2,047,347 events dated 2020-01-01 to 2025-12-31, fetched on 2026-05-06 (#815). Each event carries `timestamp`, the time ACLED uploaded or last changed it. A later change replaces the earlier time, so a time says when an event was last touched, not when it first appeared.

| Fact | Kind | Evidence |
|---|---|---|
| The weekly file covers Saturday to Friday of the week before. It is published on Monday for Africa, Latin America and the Caribbean, and the Middle East, and on Tuesday for Asia-Pacific, Europe and Central Asia, and the United States and Canada. | agreement | ACLED's page "When are ACLED data updated?", read 2026-12-15. The page says nothing about holidays or delays. |
| The uploads follow that split. Of the events last touched at most 14 days after they happened, 82.6 to 99.4% in the Monday regions are stamped on Monday and 94.0 to 100% in the Tuesday regions on Tuesday, per year and group of regions, counting a day from 06:00 to 06:00 UTC. In November and December 2025 the Monday regions were uploaded between Monday 21:00 and Tuesday 05:00 UTC, the Tuesday regions between Tuesday 17:00 and Wednesday 02:00 UTC. | observed | The stored fetch. One exception: Europe and Central Asia in 2020, 57.8%. |
| No event was last touched less than 2 days after it happened. From 2022 the youngest are 3 days old in the Monday regions and 4 in the Tuesday regions. | observed | The stored fetch: no event's `timestamp` is on its event date or the day after; 538 events, all of 2020, are 2 days old; in 2021, 28 events of Europe and Central Asia are 3 days old. More than half of all events were last touched over a year after they happened, so their first publication cannot be seen. |
| **ACLED uploads nothing for three to four weeks at every year-end.** No event carries a time between 2020-12-15 and 2021-01-06, 2021-12-14 and 2022-01-10, 2022-12-15 and 2023-01-06, 2023-12-12 and 2024-01-08, 2024-12-17 and 2025-01-14, 2025-12-16 and 2026-01-06. So uploads stop between 12 and 17 December and resume between 6 and 14 January. | observed | The stored fetch, all six year turns in it. An absent date is weaker evidence for the older years, because a later change replaces an event's time. |
| There are shorter pauses in other months: 19 to 34 days in August or early September of 2020 to 2023, and 10 to 19 days around May or June of 2020 to 2024 (in 2022 from 29 April). Also 12 days in early August 2021 and 13 days in July 2025. | observed | The same file, gaps of more than 8 days between dates that carry any time. The same caution about older years. |
| December is delivered over about a week after uploads resume, not on the day. In January 2026 uploads resumed on the 6th. Of December 2025's 31,591 events, 0.7% were last touched within 7 days after the month ended and 87.7% within 14 days; 27,425 carry the time 2026-01-14. By the estimate from the order of ACLED's event numbers, 21.6% of December existed before 1 January, 69.4% by the end of 6 January and 96.8% by 14 January. | observed | The stored fetch. Only the newest year turn can be read this way: older months were re-uploaded in bulk later. The estimate rests on an assumption (next row but one). |
| A month is not final when it has been delivered. Of the events of November and December 2025, about 88% were last touched within 14 days after the month ended, 89 to 90% within 30 days, 95 to 96% within 90. These are lower bounds on how complete the month was on that day, because a later change moves an event's time forward. | observed | The stored fetch. An estimate from the order of ACLED's event numbers puts first entry at 97% within 14 days and above 99% within 90 for these two months; it rests on the assumption that numbers are given in order of entry. Two tests of that: 0.004% of events contradict it outright; 0.088% of freshly uploaded events are out of order by more than 7 days (0.25% for events of 2025). |
| Late changes carry more deaths. The events last touched more than 30 days after the month ended are 11.2% of November 2025's events and 16.0% of its fatalities; for December 2025, 9.7% and 18.4%. | observed | The stored fetch. |
| ACLED keeps changing events of every year. Of each year's events, the share last touched in 2026, up to the fetch on 6 May: 2020 2.3%, 2021 2.5%, 2022 5.5%, 2023 3.4%, 2024 4.8%, 2025 14.2%. Of the events touched in the last 30 days before the fetch, 68% happened before 2025. | observed | The stored fetch. It cannot show how often an event changed or what changed in it. |
| Some days re-upload a large part of the data at once: 384,789 events of all years 2020 to 2025 on 2025-07-31, and 234,634 events of 2024 and 2025 on 2025-11-26. The ten busiest days hold 48% of all events' times. | observed | The stored fetch. Whether such a day changed the events or only their time is not known. |
| A changed event keeps its `EVENT_ID_CNTY`. ACLED's advice for a local copy: replace changed events by that id, append new ones, remove deleted ones. A query can ask for events uploaded or changed at or after a `timestamp`; a deletions endpoint lists events deleted since 9 July 2021. | agreement | ACLED's page "Keeping ACLED data updated", read 2026-12-15. Neither the filter nor the endpoint has been tried by us, and the API moved to cursor pagination in October 2026. |
| A fetch can be checked against a total from ACLED, and we do not ask for it. By default the API reports no total and no count; asked with `with_total=true` it reports `total_count`. | observed | The default response carries `count: null` and `total_count: null` (Known limitations above). The parameter was found on 2026-10-10 and is not sent by the harvest; #510 is open for it. |
| ACLED asked us not to fetch every year on every run. Since then a run fetches the current year only, with a longer wait between pages, and a larger fetch is announced to ACLED beforehand. | agreement | ACLED's data team contacted the operator in May 2026, after a day with more than a thousand requests. Informal, by message, not written into any terms. The harvest stops a run that would fetch several past years unasked (`_refuse_several_past_years`). |
| ACLED changes how its service works without telling us beforehand. | observed | Its pagination moved from page numbers to a cursor in October 2026 (`fetch_paginated`, #487); the harvest stops if the response no longer says whether more pages follow. Its weekly rhythm stops without notice (the pauses above). |
| ACLED's coverage does not start on the same date for every country. We fetch events from 2020 onwards. | agreement | ACLED's pages on its updates and coverage, read 2026-12-15: coverage start dates vary by country. Which countries start after 2020 has not been listed here. The monthly harvest starts at 2020 (the default of `harvest_acled.py`); the served store lists the years 2020 to 2026 (`acled_fetched_per_batch`, read over HTTP on 2026-12-15). |
| ACLED does not mark a period as not yet reported. It delivers events and nothing else, so a week or a country without events looks the same whether nothing happened or nothing has been entered yet. | observed | The API's responses as the harvest reads them (`fetch_paginated`): a list of events. The pauses above are only visible because events of later weeks are absent. |
| How long after a month ends it has been delivered. Read directly, December 2025 was in 14 days after it ended, with a year-end pause in between. Put together from the longest pause (34 days) and the longest a delivered week trails its first day (11 days: a Saturday event in a Tuesday region, uploaded up to Wednesday 02:00 UTC), the worst case is 45 days. | assumption | The direct reading is the stored fetch, for the two newest months only. The worst case is reasoned from two observed rows above and has not been seen. |
| Each event carries ACLED's own country. What we publish per country can be compared with it. | observed | `verify_event_countries.py` does so in every run; 1.04% of events lay in another GAUL country than ACLED's own on 2026-12-14 (`ACLED_MAX_COUNTRY_DISAGREEMENT` in `run_acled_pipeline.py` records the measurement). |
| ACLED has no named releases. Nothing in a fetch says which week or month it completes. | observed | The API's responses as the harvest reads them (`fetch_paginated`); compare UCDP, whose update names say it. |
| We fetch the current year on every run and keep each past year as it was last fetched, with one further fetch from 20 January (see Known limitations). So ACLED's later changes to a past year, and its deletions in any year, are not in our data. | observed | `_year_is_cached` for which years are fetched; `consolidate_acled` replaces an event by its id and adds new ones, and never removes one; the served store of 2026-12-14 gives 2026-06-29 as the fetch date of 2020 to 2025 (`acled_fetched_per_batch`, read over HTTP on 2026-12-15). |
| The store names as ACLED's last valid month the last month holding any ACLED event, which can be a month delivered in part. The store of 2026-12-14 names December 2026, with 4,687 events against 39,118 in November. | observed | `reference/country_month.csv` and the store's metadata, read over HTTP on 2026-12-15 (#811). |
| Our monthly run starts on the 21st at 00:00 UTC. | observed | The cron line recorded in the deployment guide and the deployment log. Read from those documents, not checked on the server. |
| The year-end pause will end, and December will be in, by 20 January in future years as in these six. | assumption | Nothing from ACLED says so. The one further fetch of a year (from 20 January) rests on it. In the two newest year turns nearly all of December carries a time of 14 January, which leaves 6 days. |

**The three questions this section was opened with.**

- *How soon after an event does ACLED publish it, and how long does it keep revising it?* At the earliest 3 or 4 days after (2 in 2020), on the Monday or Tuesday that follows the Friday closing its week; several weeks later around the year-end. It keeps revising without a limit we can see: events of 2020 were still being changed in 2026.
- *Has ACLED promised a publication schedule?* It publishes one on its site. It was not promised to us, it does not mention the pauses, and the data shows the pauses every year.
- *Which month can be treated as complete on the day our run starts?* The facts: a run on the 21st has last month's weekly files in most months, has only the first third of December on 21 December, has had all of December for about a week on 21 January, and after a summer pause lacks at most the last day or two of the month before (reasoned from the dates of the pauses and the weekly schedule, not measured). The rule decided from these facts is in ADR-052 (amendment of 2026-12-15).

**Not known.** Whether a week or a month of ACLED is ever final; nothing suggests it is. Whether ACLED has changed over the years what an event type or a fatality count means; nothing in a fetch would show it. Whether ACLED announces its pauses. How many events it deletes (one fetch cannot show a deletion; #803). What a bulk re-upload changes. How complete a month looks in the first days after it ends, beyond one month: the stored fetch can show it for November 2025 only, and as lower bounds (57.6% of its events last touched by the month's end and 79.9% within 7 days; 64.9% and 88.7% by the estimate from event numbers).

## Units (#728)

Published in the store's `feature_units` attribute; declared in `PIPELINE_SOURCES`.

| Features | Unit | Evidence |
|---|---|---|
| `acled_count` and the six event-type features | events | ACLED events are single-day records, so no event is spread over months, and each counts once. |
| `acled_fatalities` | deaths (ACLED reported fatalities) | The sum of ACLED's `fatalities` field. ACLED's own estimate, not UCDP's. |
