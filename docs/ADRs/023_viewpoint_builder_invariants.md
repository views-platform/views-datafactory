
# ADR-023: Viewpoint Builder Invariants

**Status:** Accepted
**Date:** 2026-04-08
**Deciders:** Simon Polichinel von der Maase
**Applies:** ADR-014 (Viewpoints as Derived Views), ADR-015 (UCDP Consolidation)

---

## Context

A forensic parity investigation (April 2026) compared the data factory's viewpoint output against VIEWSER's production database. The investigation required iterating over many data transformation decisions to identify root causes of discrepancy. It revealed two categories of decisions:

1. **Configurable research choices** — survivorship strategy, distribution strategy, filters, per-source routing. These are now exposed as ViewpointConfig fields (survivorship_strategy, distribution_strategy, source_distribution_map, filter_stale_versions, and the three filter fields).

2. **Architectural invariants** — decisions that are fixed for correctness or VIEWSER parity, where making them configurable would create untestable combinatorial complexity without clear research value.

This ADR documents the second category. These are the decisions that a researcher must know about but cannot change through configuration.

**Scope:** Despite the general title, this ADR covers UCDP viewpoint invariants specifically. Other viewpoint builders (ACLED, V-Dem, SHDI) have their own invariant sets documented in their respective ADRs or CICs.

---

## Decision

The following are architectural invariants of the UCDP viewpoint builder (`builders/ucdp_v1.py`). They are not configurable and are not expected to change unless VIEWSER's GedLoader fundamentally changes.

### 1. Summary Event Detection Formula

An event is treated as a summary event if and only if all three conditions hold:

```
best > 0  AND  span > 1  AND  best >= span
```

Where `span` is the number of calendar months between `date_start` and `date_end` (inclusive).

The `>=` threshold (not strict `>`) matches VIEWSER's GED_loader0 and GED_loader1 notebooks. An older version (GED_loader2) used strict `>`, but the current production notebook uses `>=`.

### 2. Month Assignment from `date_end`

Non-summary events are assigned to the calendar month of their `date_end` field (not `date_start`). This matches VIEWSER's `pd.DataFrame.pgm.from_datetime(self.ged, 'date_end')`.

If `date_end` is missing, `date_start` is used as fallback.

### 3. Stale Filtering Specifics

When `filter_stale_versions=True` (the default), the builder applies these specific rules:

- **Annual coverage boundary:** The maximum `date_end` value across all annual events defines the temporal boundary.
- **Within annual period:** Non-annual rows are dropped if their event `id` does not appear in the annual data.
- **Latest .9 only:** Among .9 sources, only the latest version (by `_parse_version`) is retained; all older .9 versions are dropped.

These rules replicate VIEWSER's sequential loading behavior (annual first, .9 overwrites trailing 12 months).

### 4. Stripped Metadata Columns

The following consolidation metadata columns are removed from viewpoint output:

```python
{"_source_type", "_source_version", "_ingested_at",
 "_harvest_digest", "_harvest_timestamp"}
```

These are internal provenance fields that do not belong in consumer-facing output.

### 5. Processing Order

- Events are sorted by `id` for deterministic grouped processing.
- Filters (min_priogrid_gid, max_type_of_violence, exclude_where_prec) are applied **after** survivorship and distribution, not before. This ensures that distribution sees the original event before filtering.

---

## Rationale

- **Detection formula:** Matching VIEWSER's current production behavior is the primary constraint. The `>=` vs `>` choice affects only edge cases (events where `best == span`), but consistency with the gold set is mandatory.
- **Month from `date_end`:** VIEWSER assigns months from `date_end`. Using `date_start` would shift events backward in time, breaking parity.
- **Stale filtering specifics:** These rules were empirically derived from the parity investigation. They eliminated 30,000+ stale rows and reduced mismatch rates from ~0.1% to ~0.03%.
- **Filter order:** Filtering before distribution would prevent summary events from being detected (a filtered event's `best` might be zeroed). VIEWSER filters after distribution.

---

## Considered Alternatives

### Make detection formula configurable

Add a `summary_detection: str` parameter to ViewpointConfig with options like `"gte"` and `"gt"`.

**Rejected:** The `>=` vs `>` distinction affects fewer than 50 events in the entire dataset. The configurability cost (new parameter, new tests, documentation) exceeds the research value. If VIEWSER changes its detection formula, we change the code.

### Make stripped fields configurable

Add a `strip_fields: set[str]` parameter.

**Rejected:** The stripped fields are consolidation-layer metadata. They have no research meaning in the viewpoint. Exposing them as configurable invites misuse (e.g., stripping `date_end` or `best`).

---

## Consequences

### Positive

- Researchers know exactly which decisions are fixed and which are configurable.
- The invariants are documented in one place rather than scattered across code comments.
- Future parity investigations can reference this ADR as the baseline.

### Negative

- If UCDP changes their data model or VIEWSER changes its loading behavior, these invariants may need updating. This ADR makes the coupling explicit.

---

## Validation & Monitoring

- The consumer parity tests (`tests/test_consumer_parity.py`) validate that these invariants produce output matching VIEWSER's gold set within the known annual-version tolerance.
- The viewpoint unit tests (`tests/test_viewpoint.py`) test each invariant directly (e.g., ceil_split detection, date_end month assignment).

---

## References

- `reports/consumer_parity_investigation.md` — Full investigation report
- `reports/dot9_investigation/parity_results.md` — .9-only parity validation
- VIEWSER GED_loader notebooks (Desktop/notebook/GED_loader{0,1,2}.ipynb) — source of truth for VIEWSER behavior

---

## Amendment 2026-11-17 — annual releases now supersede each other (#594, #595)

**The Decision above is unchanged in intent.** This amendment records that §Decision item 3
enumerated three stale-filtering rules as if they were exhaustive, that the missing fourth
rule let withdrawn events stay in published figures for as long as two annual releases
coexisted, and what it cost. Dated amendment, not a rewrite.

### 1. The gap

§Decision item 3 defines the *Annual coverage boundary* as "the maximum `date_end` value
across all annual events" — across the **union** of annual releases, not the latest one — and
its three bullets say nothing about one annual release superseding another. The third bullet
does exactly that for `.9` data: "among .9 sources, only the latest version is retained".
Annual got no equivalent.

That asymmetry was invisible while only one annual release was on disk. It became
load-bearing when v26.1 was harvested on 2026-07-02 alongside v25.1, which is the state the
production store has been in since.

### 2. What it cost

UCDP does not only revise events between annual releases — it **deletes and merges** them.
Because the consolidated store is append-only by design (ADR-013), a withdrawn event keeps
its row from the superseded release. That row is annual, so the "within annual period" rule
kept it unconditionally; the ".9" rule never looked at it; and survivorship could not discard
it, because the event id had no competing row to lose to.

Measured 2026-11-17 against UCDP release 26.1: **229 events and 2,878 deaths** across
2022–2024 were events UCDP had withdrawn, of which 2,499 were Ukraine. The per-year totals —
90, 388 and 2,400 — accounted exactly for the entire gap between our published global figures
and UCDP's own. An external reviewer found the symptom before we did.

Nothing went red. Deaths were neither created nor destroyed by the pipeline, so every ADR-040
conservation invariant held; the error entered at ingestion of a release that was later
withdrawn.

### 3. The rule now applied

A fourth rule, applied **before** the annual coverage boundary is derived:

- **Latest annual only:** among annual sources, only the latest version (by `_parse_version`)
  is retained for the span that version covers. Rows from an older release whose `date_end`
  lies beyond the latest release's coverage survive. Supersession is refused entirely, with a
  warning, in three cases: if any annual version string is non-numeric; if two distinct strings
  parse to the same tuple (`26.1` and `26.01` both give `(26, 1)`); or if any annual row has a
  null `date_end`. An unorderable version would elect the wrong release as latest and delete the
  real one; an ambiguous pair would make the outcome depend on row order in the store; and a null
  `date_end` would propagate through the span comparison, because `pc.max` skips nulls,
  `pc.greater` against a null scalar yields null, and `filter` drops null — deleting every annual
  row in silence. In the null case the rule stands aside so that the pre-existing `TypeError` in
  the *Annual coverage boundary* rule fires instead, which is the loud failure ADR-011 wants;
  no second error path is introduced. Refusing and overcounting is preferred to deleting
  silently.

**That refusal covers annual rows only, and a null `date_end` on a non-annual row was destructive
by a second mechanism (added 2026-11-20).** `pc.or_` propagates nulls, so `or_(True, null)` is null
and `filter` drops the row: the term that keeps every non-annual row was overridden by a null
elsewhere in the same expression. The *Within annual period* rule, which predates this amendment,
had the same flaw in both of its positive terms. Both expressions now use
`pc.or_kleene`, the three-valued form, so a term asserting that a row is kept holds against a null
in another term. Correcting only the new rule would have changed nothing, because the row was then
dropped by the pre-existing one for the identical reason. One case remains and is open as **#603**:
a non-annual row with a null `date_end` whose id is in no annual release is still dropped, because
its position relative to the coverage boundary is genuinely unknown.

The ordering is load-bearing. Running it first means the coverage boundary and the annual id
set are derived from a single release, and a `.9` or candidate row for a withdrawn event is
dropped with it. Running it last would leave that row to win survivorship and republish the
event from another source.

The span clause is **upper-only, and deliberately so**. It selects nothing today — v26.1 spans
1989–2025 and v25.1 spans 1989–2024 — and exists so that a release ending *earlier* than its
predecessor cannot silently delete the trailing years.

It does **not** bound the start of the span, so a release whose coverage *began* later than its
predecessor's would delete the earlier history. That gap is open as **#598**.

The bound is also derived from the data rather than declared, so a single corrupt `date_end` in the
newest release — one event dated far in the future — makes it vacuous and supersedes the older
release wholesale. This matters only in the case the bound exists for, a release ending earlier than
its predecessor, and is recorded on **#598** with it. Both have the same cause: the span is observed,
not declared. It is not closed
here because the bound cannot be derived from the data: `max(date_end)` is a sound proxy for
where coverage ends, since a release is dense up to its cutoff, but `min(date_start)` is not a
proxy for where coverage begins — in a sparse store it is merely the earliest event present, and
using it stops supersession happening at all. The declared span is in the harvest filename and is
discarded during consolidation, so closing #598 means carrying it into the store. Every UCDP
annual release so far starts at 1989.

Implemented in the UCDP viewpoint builder, inside the same block the other three rules live
in, under the existing `filter_stale_versions` flag. Guarded by `tests/test_viewpoint.py`,
which now carries the first fixtures in the suite with two annual versions present.

### 4. What this does not change

The consolidation layer still preserves every vintage (ADR-013, ADR-017). Supersession is a
viewpoint decision, which is where ADR-013 places it. Nothing is deleted from `data/raw/`.

---

## Amendment 2026-12-24 — a row goes when a newer .9 release covering it withdrew the event (#870)

Decided by the maintainer on 2026-12-24.

**§Decision item 3's rule *Latest .9 only* is replaced.** The annual rules (*Annual coverage
boundary*, *Within annual period*, and *Latest annual only* from the amendment of 2026-11-17) are
unchanged and still run first.

### 1. The gap

*Latest .9 only* kept the newest .9 release and never compared candidate rows with it. Survivorship
(`dot9_wins`) replaces a candidate row only when a .9 or annual row carries the same event id. A
candidate event that UCDP withdrew, or re-issued under a new id, therefore stayed in the newest
months. Measured on UCDP's releases downloaded complete on 2026-12-24: candidate releases 26.0.1 to
26.0.10 held 1,395 events (3,485 deaths, type of violence 1 to 3) that .9 release 26.9.11 does not
hold, all starting inside its window; Nigeria carried 2,093 of the deaths. The same class of fault
as #594, which was fixed for annual releases only.

Keeping only the newest .9 release had a second fault. Once the newest window no longer reaches a
month, that month fell back to candidate releases alone: the withdrawn events returned and the
events only the .9 release holds disappeared.

### 2. The rule now applied

The rule decides per event id, not per row: judging rows one by one lost events (an older .9
release withdrawing a candidate row while a newer one held the event as a stray) and kept others
(an older row surviving because its judge held the id, while that judge's own row had been
withdrawn by a newer release). Coordinator's decision, 2026-12-25, on the maintainer's approval of
the fix.

- **A .9 release's window comes from its name.** `YY.9.MM` covers the events that *start* in the 13
  months ending in month MM of 20YY (`DOT9_WINDOW_MONTHS`). The window is never read from the dates
  in the file: 26.9.11 holds events ending in December 2026, a month it does not cover.
- **An event's latest version** is its row from the newest release holding it, chosen among the
  rows as read, before the annual steps. An annual release outranks every release for its period,
  as steps a0 and b already ensure; otherwise releases are ordered by the month they complete, and
  a .9 release outranks the candidate release of its own month.
- **If step (b) drops that latest version** (it lies in the annual period and no annual release
  holds the id), the event goes: a newer release placed it where the annual release says it is
  not. Choosing the latest version after step (b) let a stale older row survive instead.
- **Its judge** is the newest .9 release strictly newer than the release of its latest *dated*
  version, whose window covers that version's start month. An event with no dated version is kept.
- **The event is withdrawn**, every row of it, if and only if a judge exists, the judge holds the id
  at no start month, and no annual release holds it. What a judge holds is read from its own
  download, before the annual steps (`_versions_before_annual`); a judge can hold the event when
  the latest version is undated and its own release is the judge.
- **A kept event keeps only the rows of its latest version** (an event an annual release holds
  keeps its annual rows). Every older row of the id is dropped, so the row the rule reads is the row
  the viewpoint emits; survivorship can no longer pick a stale older .9 row, which `dot9_wins`
  (any .9 over any candidate) and `annual_wins` (version tuples) could. Coordinator's decision,
  2026-12-25. Within one release, the row with the later start month is the latest. A candidate
  release newer by month than every .9 release holding the id therefore wins over an older .9
  release: the latest version wins. **While stale filtering is on, the survivorship strategy
  therefore chooses almost nothing**: only between rows step (c) leaves side by side (two rows of
  one release with the same start month, or annual rows of releases whose names cannot be ordered,
  when step a0 supersedes nothing). The docstrings of `dot9_wins` and `annual_wins` and the
  profiles say so, and the build warns when a configuration names another strategy than
  `dot9_wins` together with stale filtering.
- **A .9 release is newer than the candidate release of its own month.** 26.9.11 judges 26.0.11.
  Evidence: all 2,211 events of 26.0.11 are in 26.9.11 (checked 2026-12-24); on all 72 local and
  downloaded pairs `YY.0.M` and `YY.9.M` (2020 to 26.0.11) no candidate event was missing from its
  .9 release (checked 2026-12-25). A separate check guards the premise: the build logs how many
  distinct events of a same-month candidate release its .9 release lacks, and refuses when that is
  more than 5% of them and at least 20 (`SAME_MONTH_MAX_SHARE`, `SAME_MONTH_MIN_EVENTS`).
- **Cases the tests pin** (`tests/test_dot9_decides_per_month.py`):
  - an event a newer .9 release re-dated across a window boundary keeps the newer values;
  - a stray of the newest .9 release before its window is kept, and so is an older .9 release's
    event that no newer window covers (the third gate dropped the latter; under the event rule it is
    the best evidence there is);
  - a candidate withdrawn by 26.9.11 but held by 26.9.10 is withdrawn with the 26.9.10 row;
  - an annual-held event is kept;
  - a same-month candidate is judged by its .9 release;
  - a candidate release newer than every covering .9 release keeps its events, also when its rows
    lie after every window, and its row is emitted rather than an older .9 row of the same event;
  - within one release, the later start month is the latest version;
  - a candidate row of October 2025 whose event 26.9.10 re-dated to December 2025, where 26.9.11
    does not hold it, is withdrawn with it (the row rule had kept it);
  - an event 26.9.11 re-dated into the annual period, where the annual release lacks it, goes (it
    used to survive through its stale candidate row);
  - an undated latest version is judged by the event's latest dated version; with none, it is kept;
  - a same-month candidate and its .9 release dating the event differently emit the .9 row;
  - an older .9 release that covers a month and lacks an event does not withdraw it when a newer
    release holds it as a stray there;
  - a chain of re-dated rows is judged by its latest version;
  - the newest judge decides, not an older one that held the event;
  - judges are ordered by the month they complete, not by the text of their names.
- **The names, dates and ids must be readable where they can matter.** Two .9 names for the same
  month stop the build. A .9 or candidate name that is not `YY.9.MM` or `YY.0.MM` with a two-digit
  year stops it when that release has rows the rule must rank (rows left after the annual steps,
  of events no annual release holds), also in a store with no .9 release; a .9 error names the
  harvested file. Otherwise the build warns and goes on: such a release ranks nothing.
  An event id outside 0 to 2**40 on any candidate or .9 row, or in the .9 downloads, stops the
  build, because the rule packs those ids. On a candidate or .9 row of an event no annual release
  holds, starting in the span the windows cover, a missing event id or a candidate name that is
  not `YY.0.MM` stops it; and so does such a row's text start date that does not begin with a
  zero-padded `YYYY-MM-DD` with a month from 01 to 12 when its year cannot be read or lies in the
  covered years (inclusive). An odd date on an annual row, on a row of an annual-held event, or on
  a row from years before every window does not.

Implemented in `_withdrawn_by_a_newer_dot9`, called by `build_ucdp_v1` as step (c), under the
existing `filter_stale_versions` flag.

Step (c) records its rows apart in the ledger: `n_withdrawn_by_newer_dot9` (rows of withdrawn
events; rows of events an annual release holds are never counted here) and
`n_older_versions_dropped` (rows of kept events that are not their latest version); both are
included in `n_stale_filtered`. Dropping the older versions also keeps memory down: they no longer
reach survivorship.

### 3. The guard

The rule trusts the .9 download, so a wrong .9 release now deletes real events. Two checks stand in
front of it:

- The exact-count check in `fetch_paginated` stays a precondition: a .9 download that holds fewer
  events than UCDP's API reports is refused before it reaches the store.
- The guard reads each .9 download's health. For each .9 release, the build logs how many distinct
  events older releases place in its window (counted where it is the newest .9 release at least as
  new as the older row and covering its month, ids in no annual release, and only events whose
  latest version is no newer than it, since an event a newer release re-added is not its to lack)
  and how many of them it does not hold. Events, not rows, so that an event repeated in several candidate releases counts
  once; the release's own rows are not counted, so its .9-only events cannot dilute the share. It
  refuses with a `ValueError` when any one judge with at least `MIN_JUDGED_EVENTS` (100) judged
  events, the newest included, would withdraw more than 30% of them (`MAX_WITHDRAWN_SHARE`). The
  share is per judge so that events judged by another release cannot hide a truncated newest
  download. A judge with 10 to 99 judged events refuses above 90% (`SMALL_JUDGE_MIN_EVENTS`,
  `SMALL_JUDGE_MAX_SHARE`): a release that withdraws nearly everything it judges is broken, and a
  healthy one withdrawing all 10 of 10 events at the highest complete share (21.5%) happens about
  once in five million. Below 10 events a share says nothing.
- Measured shares in events, on complete downloads from UCDP's API (2026-12-24): 26.9.11 judging
  the 2026 rows of 26.9.1 to 26.9.10 and 26.0.1 to 26.0.11 withdraws 1,527 of 22,636 events
  (6.7%); on the candidate releases alone, 1,395 of 17,898 (7.8%). Replaying the states of
  February to June 2026 (annual 25.1, newest .9 release 26.9.2 to 26.9.6), newest judges withdrew
  11.7% to 15.9%, and older judges, each judging its one oldest month, 9.1% to 21.5%.
- The laptop's copies of 26.9.1 and 26.9.2, harvested 2026-03-22, each lack the first 1,000 events
  (one page) that UCDP's API serves. As older judges they withdraw 43.5% and 58.0% of the events
  they judge, and the bound of 30% refuses both, 8.5 points above the highest complete share. As
  the newest judge, the short 26.9.2 withdraws 19.1% (against 15.9% complete) and passes: a
  one-page loss in the newest release is caught by the exact-count check of the download, not by
  this bound. Shares of 20% to 29% quoted earlier for rows came from the short copies. Whether the
  server's copies are complete was not checked; they must be checked, or re-harvested with
  `--force`, before this rule runs there.

### 4. What changes in the output

- **The newest months lose the withdrawn events.** Applied through `build_ucdp_v1` to 26.0.1 to
  26.0.11 plus 26.9.11, the rule removes exactly the 1,395 events (3,485 deaths), and events
  starting January to October 2026 then sum to 156,012 deaths before placement, the sum of 26.9.11
  for type of violence 1 to 3 (159,497 before the change). With all .9 releases 26.9.1 to 26.9.11 in
  the store, the output differs from the old rule's by exactly those 1,395 events, and no other
  event changes its values.
- **Fewer rows reach survivorship.** Each kept event brings only its latest version. On the local
  store of February 2026, 0.80 million rows reach survivorship instead of 0.89 million (checked
  2026-12-25, with the bound raised for that measurement only, because the store's own copy of
  26.9.1 is one page short).
- **Numbers before 2026 move slightly.** The spatial weights pool every year's precisely located
  events. 1,197 of the withdrawn events are precisely located, so removing them changes where older
  imprecise events are spread: cells and admin-1 units shift in every year. Country totals per year
  do not.
- **`ucdp_versions.candidate` lists fewer or no releases.** It names only releases that contributed
  a row to the output, and a candidate row that a .9 row of the same id outranks contributes none.
  `ucdp_last_complete_month_id` also reads the .9 names, so UCDP's last complete month does not
  move.
- **Until the annual release for a year arrives, the store follows the .9 releases, which can be
  below the final annual release.** For 2024, 2,275 candidate events were missing from the last .9
  release covering their month; 540 of them are in annual release 25.1 (checked on the local
  releases, 2026-12-24). The annual release wins its own period as soon as it is harvested.
