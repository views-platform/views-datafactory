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
- **Rate limiting.** The API has rate limits. The harvester respects these. ACLED asked in May 2026 that we do not fetch every year on every run (see Delivery facts).
- **Taxonomy differences.** ACLED's event taxonomy does not map 1:1 to UCDP's. The 8 features in the compiled grid are ACLED-native categories, not harmonised with UCDP.
- **Which years are fetched again.** Every run fetches the current year. A past year is kept as it was last fetched, because ACLED asked us in May 2026 not to fetch every year on every run. One exception: a year that was last fetched before ACLED had delivered all of it is fetched one more time, by the first run at least 19 days after the year ended, which is from 20 January; a run before that day keeps the year (`_year_is_cached`, #814). So each year costs ACLED's service exactly one further fetch. The day rests on when ACLED has resumed uploading after its year-end pause in the years we can see (Delivery facts below), not on a promise.
- **A run never fetches several past years unasked.** If more than one past year counts as not fetched (the snapshots or the ledger are missing), the harvest stops before any request and says what allows it: `--several-past-years`, or `ACLED_SEVERAL_PAST_YEARS=1` for the monthly script (`_refuse_several_past_years`, #817). A first harvest on a new machine needs it; ACLED is told beforehand, as it asked in May 2026. `--force` is the other way to fetch every year; it is a decision too, and it does not stop.
- **Historical revisions are picked up for the current year, and once more for the year just ended.** ACLED changes and deletes events after publishing them. A changed event of the current year replaces the stored one at the next fetch, and the January fetch of the year just ended does the same for that year. After that a past year is not fetched again, so our copy of it is as ACLED had it then (the store's `acled_fetched_per_batch` gives the dates). ACLED's later changes to past years are not picked up; that part of #814 is open.
- **Deleted events stay.** The consolidated store replaces and adds events; it never removes one that ACLED has deleted. Not measured how many there are (#803).

## Delivery facts (#750)

What we know about how ACLED delivers and changes its data, and how we know it. These are facts to reason from when choosing a rule or a check; they do not prescribe one. Kind is one of: **agreement** (stated by ACLED; for ACLED this means its public pages, nothing was agreed with us), **observed** (seen in the data, our code or our configuration), **assumption** (believed, not yet shown).

The observed facts about uploads were measured on 2026-12-15 on one stored fetch: 2,047,347 events dated 2020-01-01 to 2025-12-31, fetched on 2026-05-06 (#815). Each event carries `timestamp`, the time ACLED uploaded or last changed it. A later change replaces the earlier time, so a time says when an event was last touched, not when it first appeared.

A second measurement was made on 2026-12-15 on the server: the 18 fetches of the year 2026 kept there, made between 29 June and 14 December 2026, each compared with the newest (#811). "The fetch comparison" below means this. It shows what one fetch cannot: what a fetch held on its day against what the same weeks hold later. Its limits: one year, no pause and no year change in it, and the newest fetch is not final either. The script and its output are in `reports/investigation_acled_delivery/`.

| Fact | Kind | Evidence |
|---|---|---|
| The weekly file covers Saturday to Friday of the week before. It is published on Monday for Africa, Latin America and the Caribbean, and the Middle East, and on Tuesday for Asia-Pacific, Europe and Central Asia, and the United States and Canada. | agreement | ACLED's page "When are ACLED data updated?", read 2026-12-15. The page says nothing about holidays or delays. |
| The uploads follow that split. Of the events last touched at most 14 days after they happened, 82.6 to 99.4% in the Monday regions are stamped on Monday and 94.0 to 100% in the Tuesday regions on Tuesday, per year and group of regions, counting a day from 06:00 to 06:00 UTC. In November and December 2025 the Monday regions were uploaded between Monday 21:00 and Tuesday 05:00 UTC, the Tuesday regions between Tuesday 17:00 and Wednesday 02:00 UTC. | observed | The stored fetch. One exception: Europe and Central Asia in 2020, 57.8%. |
| No event was last touched less than 2 days after it happened. From 2022 the youngest are 3 days old in the Monday regions and 4 in the Tuesday regions. | observed | The stored fetch: no event's `timestamp` is on its event date or the day after; 538 events, all of 2020, are 2 days old; in 2021, 28 events of Europe and Central Asia are 3 days old. More than half of all events were last touched over a year after they happened, so their first publication cannot be seen. |
| **ACLED uploads nothing for three to four weeks at every year-end.** No event carries a time between 2020-12-15 and 2021-01-06, 2021-12-14 and 2022-01-10, 2022-12-15 and 2023-01-06, 2023-12-12 and 2024-01-08, 2024-12-17 and 2025-01-14, 2025-12-16 and 2026-01-06. So uploads stop between 12 and 17 December and resume between 6 and 14 January. | observed | The stored fetch, all six year turns in it. An absent date is weaker evidence for the older years, because a later change replaces an event's time. |
| There are shorter pauses in other months: 19 to 34 days in August or early September of 2020 to 2023, and 10 to 19 days around May or June of 2020 to 2024 (in 2022 from 29 April). Also 12 days in early August 2021 and 13 days in July 2025. | observed | The same file, gaps of more than 8 days between dates that carry any time. The same caution about older years. |
| December is delivered over about a week after uploads resume, not on the day. In January 2026 uploads resumed on the 6th. Of December 2025's 31,591 events, 0.7% were last touched within 7 days after the month ended and 87.7% within 14 days; 27,425 carry the time 2026-01-14. By the estimate from the order of ACLED's event numbers, 21.6% of December existed before 1 January, 69.4% by the end of 6 January and 96.8% by 14 January. | observed | The stored fetch. Only the newest year turn can be read this way: older months were re-uploaded in bulk later. The estimate rests on an assumption (next row but one). |
| A month is not final when it has been delivered, and the upload times alone overstate how much it changes. Of the events of November and December 2025, about 88% were last uploaded within 14 days after the month ended and 95 to 96% within 90. But ACLED uploads events again without changing them (next row), so a late upload time does not mean a late change. | observed | The stored fetch, for the upload times. The fetch comparison, for what actually changed. |
| Measured directly, a delivered month changes little afterwards. The last month lying wholly at least 7 days behind the newest event held 97.9 to 99.9% of the events it holds in the newest fetch, and 96.5 to 105.0% of the deaths. An earlier reading of this card, that events uploaded more than 30 days after a month ended hold 16 to 18% of its deaths, was a wrong reading of the upload times: those events were mostly uploaded again unchanged. | observed | The fetch comparison, 12 fetches (the 13th is the newest itself). The two newest of them are compared with a fetch only 24 and 12 days later. |
| ACLED keeps changing events of every year. Of each year's events, the share last touched in 2026, up to the fetch on 6 May: 2020 2.3%, 2021 2.5%, 2022 5.5%, 2023 3.4%, 2024 4.8%, 2025 14.2%. Of the events touched in the last 30 days before the fetch, 68% happened before 2025. | observed | The stored fetch. It cannot show how often an event changed or what changed in it. |
| Some days re-upload a large part of the data at once: 384,789 events of all years 2020 to 2025 on 2025-07-31, and 234,634 events of 2024 and 2025 on 2025-11-26. The ten busiest days hold 48% of all events' times. | observed | The stored fetch. Whether such a day changed the events or only their time is not known. |
| A changed event keeps its `EVENT_ID_CNTY`. ACLED's advice for a local copy: replace changed events by that id, append new ones, remove deleted ones. A query can ask for events uploaded or changed at or after a `timestamp`; a deletions endpoint lists events deleted since 9 July 2021. | agreement | ACLED's page "Keeping ACLED data updated", read 2026-12-15. Neither the filter nor the endpoint has been tried by us, and the API moved to cursor pagination in October 2026. |
| A fetch can be checked against a total from ACLED, and we do not ask for it. By default the API reports no total and no count; asked with `with_total=true` it reports `total_count`. | observed | The default response carries `count: null` and `total_count: null` (Known limitations above). The parameter was found on 2026-10-10 and is not sent by the harvest; #510 is open for it. |
| ACLED asked us not to fetch every year on every run. Since then a run fetches the current year only, with a longer wait between pages, and a larger fetch is announced to ACLED beforehand. | agreement | ACLED's data team contacted the operator in May 2026, after a day with more than a thousand requests. Informal, by message, not written into any terms. The harvest stops a run that would fetch several past years unasked (`_refuse_several_past_years`). |
| ACLED changes how its service works without telling us beforehand. | observed | Its pagination moved from page numbers to a cursor in October 2026 (`fetch_paginated`, #487); the harvest stops if the response no longer says whether more pages follow. Its weekly rhythm stops without notice (the pauses above). |
| ACLED's coverage does not start on the same date for every country. We fetch events from 2020 onwards. | agreement | ACLED's pages on its updates and coverage, read 2026-12-15: coverage start dates vary by country. Which countries start after 2020 has not been listed here. The monthly harvest starts at 2020 (the default of `harvest_acled.py`); the served store lists the years 2020 to 2026 (`acled_fetched_per_batch`, read over HTTP on 2026-12-15). |
| ACLED does not mark a period as not yet reported. It delivers events and nothing else, so a week or a country without events looks the same whether nothing happened or nothing has been entered yet. | observed | The API's responses as the harvest reads them (`fetch_paginated`): a list of events. The pauses above are only visible because events of later weeks are absent. |
| Each event carries ACLED's own country. What we publish per country can be compared with it. | observed | `verify_event_countries.py` does so in every run; 1.04% of events lay in another GAUL country than ACLED's own on 2026-12-14 (`ACLED_MAX_COUNTRY_DISAGREEMENT` in `run_acled_pipeline.py` records the measurement). |
| ACLED's `country` field also names areas at sea, which are not countries. In the server's data of 2026-12-15: Atlantic Ocean (107 events, 95 of them in no GAUL unit), Indian Ocean (999, 791), Mediterranean Sea (927, 881) and Pacific Ocean (1,245, 1,028). An event at sea lies in no country, so it is in no country's total; it is counted under events without a unit. The laptop's fetch of May 2026 holds none of the four names, so ACLED introduced them, or recoded events to them, after that. | observed | `verify_event_countries.py` run on the server's ACLED event file on 2026-12-15 (#828): the first run of v1.24.0 stopped on these names, and v1.24.1 names them in `ACLED_AREAS_AT_SEA`. Whether ACLED uses further such names is not known; a new one stops the run. |
| ACLED has no named releases and never says a period is complete. Its pages call it "a living dataset", say "There is no limit to how far back events are updated within our temporal coverage per country", and say "ACLED no longer releases formal versions". | agreement | ACLED's pages "Keeping ACLED Data Updated", "Is historical ACLED data ever revised?" and the codebook; each sentence found on the page itself on 2026-12-15. |
| **A fetch shows how far ACLED is delivered.** In all 18 fetches the newest event is dated on a Friday, the last day of a weekly file, 4 to 10 days before the fetch, and the week after it holds no event. It equals the `max_date` the harvest writes to its ledger. | observed | The fetch comparison. |
| A week is not whole when it first arrives. Share of the events a week holds in the newest fetch that an earlier fetch held, by how far the week's Friday lay behind the fetch. Regions uploaded on Mondays: 82 to 88% at 4 to 10 days (median 86%), 93 to 97% at 11 to 17 days, 96 to 99% at 18 to 24 days, 96 to 99.5% at 25 to 38 days, 97 to 99.6% beyond. Regions uploaded on Tuesdays: 92 to 96% (median 93%), 93 to 99%, 97 to 99%, 98 to 99.7%, 98.5 to 99.6%. Deaths are less steady than events: the newest week of the Monday regions held 66 to 92% of its deaths, the week before it 78 to 151%. | observed | The fetch comparison, the 13 fetches made at least 30 days before the newest, 100 week-rows per group of regions; computed by the independent reviewer of #811. The Tuesday figure for the newest week leaves out the fetch of 21 July (next row). |
| A fetch made while ACLED is uploading holds half a week. The fetch of 2026-07-21 00:12 UTC, a Tuesday, came 75 minutes after ACLED's Monday upload and before its Tuesday upload. Its newest week held 85% of the Monday regions' events and 8 of 4,880 of the Tuesday regions'. The newest event date was the same Friday in both groups. | observed | The fetch comparison. Why 8 events of the Tuesday regions were there early is not known. |
| How complete a week is grows with ACLED's uploads, not with the days that pass. Fetches made days apart with no new weekly file between them hold the same events, dates and deaths (2 and 6 July; 11 and 12 November; 20, 21 and 22 November). Between 11 and 12 November ACLED did upload again: the upload time of the Tuesday regions moved, and no event, date or death count changed. | observed | The fetch comparison. |
| The month holding the newest event is held in part: 18 to 89% of its events, depending on how far into the month the newest event lies. | observed | The fetch comparison. |
| Delivered data is revised downward as well as upward. One week of the Monday regions (26 September to 2 October 2026) held 3,666 deaths in the fetch of 16 October and 2,354 in the fetch of 21 October. A week of the Tuesday regions (6 to 12 June) held 1,437 deaths seven weeks after it ended and holds 1,259 now. | observed | The fetch comparison. |
| A past year goes on changing after we have fetched it. Between the fetches of 2 and 29 June 2026 the events of 2025 gained 1,524, lost 103, and 63 changed their deaths, by 1,510 fewer in all. | observed | The fetch comparison, the four fetches of 2025. |
| What an account receives depends on its level: "your account level determines whether you have access to more or less frequent updates". The new events of November and December 2025 reached us on Mondays to Wednesdays only, which is the weekly schedule. Which level our account has is not recorded here. | agreement, observed | ACLED's page "When are ACLED data updated?", sentence found on the page on 2026-12-15; the stored fetch. See #822 for the licence. |
| We fetch the current year on every run and keep each past year as it was last fetched, with one further fetch from 20 January (see Known limitations). So ACLED's later changes to a past year, and its deletions in any year, are not in our data. | observed | `_year_is_cached` for which years are fetched; `consolidate_acled` replaces an event by its id and adds new ones, and never removes one; the served store of 2026-12-14 gives 2026-06-29 as the fetch date of 2020 to 2025 (`acled_fetched_per_batch`, read over HTTP on 2026-12-15). |
| Until `contract_version` 1.4.0 the store named as ACLED's last valid month the last month holding any ACLED event, a month delivered in part, and cut nothing. The store of 2026-12-14 names December 2026, with 4,687 events against 39,118 in November. From 1.4.0 the month is derived from the delivered-through date and the store holds zero for ACLED after it (see the rules below). | observed | `reference/country_month.csv` and the store's metadata, read over HTTP on 2026-12-15, for the store of 2026-12-14; `acled_last_complete_month_id` in `assemble_grid.py` for the rule's code. |
| The year-end pause will end, and December will be in, by 20 January in future years as in these six. | assumption | Nothing from ACLED says so. The one further fetch of a year (from 20 January) rests on it. In the two newest year turns nearly all of December carries a time of 14 January. |

**The three questions this section was opened with.**

- *How soon after an event does ACLED publish it, and how long does it keep revising it?* At the earliest 3 or 4 days after (2 in 2020), on the Monday or Tuesday that follows the Friday closing its week; several weeks later around the year-end. It keeps revising without a limit we can see: events of 2020 were still being changed in 2026.
- *Has ACLED promised a publication schedule?* It publishes one on its site. It was not promised to us, it does not mention the pauses, and the data shows the pauses every year.
- *Which period can be treated as complete?* ACLED never says. What a fetch shows is its newest event date, a Friday, and what the fetch comparison shows is how whole the weeks behind that date are: the newest week 82 to 96%, the week before it 93 to 99%, a month or more back 96 to 99.7% (per group of regions, in the 13 fetches made at least 30 days before the newest).

**Not known.** Whether a week or a month of ACLED is ever final; nothing suggests it is. Whether ACLED has changed over the years what an event type or a fatality count means; nothing in a fetch would show it. Whether ACLED announces its pauses. How many events it deletes (one fetch cannot show a deletion; #803). What a bulk re-upload changes. How complete a month looks in the first days after it ends, beyond one month: the stored fetch can show it for November 2025 only, and as lower bounds (57.6% of its events last touched by the month's end and 79.9% within 7 days; 64.9% and 88.7% by the estimate from event numbers). What ACLED's uploads look like after a pause, in particular whether several weeks arrive at once: the fetch comparison holds no pause. What a January fetch holds of December: it holds no year change.

**Rules that rest on these facts.** ACLED's delivered-through date and last complete month: ADR-052, amendment of 2026-12-15, built in `acled_newest_event_held`, `acled_delivered_through` and `acled_last_complete_month_id` (#823). Which past years a run fetches: `_year_is_cached` and #814. This card states the facts only.

## Units (#728)

Published in the store's `feature_units` attribute; declared in `PIPELINE_SOURCES`.

| Features | Unit | Evidence |
|---|---|---|
| `acled_count` and the six event-type features | events | ACLED events are single-day records, so no event is spread over months, and each counts once. |
| `acled_fatalities` | deaths (ACLED reported fatalities) | The sum of ACLED's `fatalities` field. ACLED's own estimate, not UCDP's. |
