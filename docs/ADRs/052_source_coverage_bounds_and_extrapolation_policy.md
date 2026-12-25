# ADR-052: Coverage bounds are published per source, and extrapolation stays where it is

**Status:** Accepted
**Date:** 2026-08-24
**Deciders:** Simon (operator), views-datafactory maintainers
**Consulted:** ADR-011 (fail-loud), ADR-014 §5 (temporal interpolation policy — the precedent this
applies), ADR-042 (SHDI preserves NaN — forward-fill evaluated and rejected), ADR-047 (assembly
temporal anchor — **this ADR answers its line 68**), ADR-040 (count conservation),
views-pipeline-core ADR-040, CRAF'd ADR-025
**Supersedes:** nothing. **Discharges** ADR-047's deferred question.

---

## Context

ADR-047 closes with a sentence that was never assigned:

> Zero-fill remains the gap-filling strategy (not NaN-fill)… **A future ADR may revisit this.**

That deferral was raised twice from outside this repository within a month.

**views-pipeline-core (#420)** filed it as an unowned decision: they audited their own
`fillna(0.0)`, fixed their half so a manufactured zero is logged rather than silent, and stated they
will not build gap-detection on a schema that cannot carry the distinction — *"inferring 'nobody
looked' from a run of zeros is exactly the kind of semantic guess our ADR-040 forbids."*

**CRAF'd, via views-crafdapi (#476)**, filed it as a live defect with a measurement. The historical
artifact they serve carried a complete, zero-filled month for a month nobody had reported:

```
RAW month 557 (May 2026): rows=64742  sum(lr_ged_sb)=3705.0
RAW month 558 (Jun 2026): rows=64742  sum(lr_ged_sb)=2974.0
RAW month 559 (Jul 2026): rows=64742  sum(lr_ged_sb)=0.0
```

Their ADR-025 requires `NaN` for months with no actuals. They shipped `0.0` for 2,432 admin-1 units,
so a consumer scoring forecasts reads *"no fatalities anywhere"* where the truth is *"July has not
been reported"*.

## What investigation found

**The metadata already existed and was discarded.** The provenance-writing block in
`scripts/assemble_grid.py` computes and records into `provenance.json` the trailing bound for
every non-anchor source —
`last_valid_acled_month_id`, `last_valid_ghspop_month_id`, `last_valid_ghsbuilts_month_id`,
`last_valid_vdem_month_id`, `last_valid_shdi_month_id`. `scripts/export_zarr.py` then mirrored
provenance into the published store with a filter matching `first_valid_`. **None of the five
matched.** The work was done every run and thrown away one step before a consumer could read it.

Verified against the live store: `first_valid_month_ids` carried 5 entries, `last_valid_month_id`
carried 1. A consumer could see when ACLED *starts* and not when it *stops*.

**The parquet path published neither.** `scripts/generate_consumer_data.py` wrote a manifest of
digests and filenames with no coverage bounds at all — and FAO and CRAF'd consume that path, not the
zarr.

**ADR-014 §5 already required this, one layer down.** It permits interpolating between a source's own
observations on two conditions, the second being that *"interpolated values must be distinguishable
from source-observed values in provenance."* Assembly's zero-fill is manufactured values under
another name. The principle was settled; it had not been carried up to assembly.

## Decision

### 1. Both edges of every source's coverage are published, on both paths

`last_valid_month_ids` is published in the zarr attributes, symmetric with the existing
`first_valid_month_ids`, and both are copied into the consumer manifest.

**Month-level, per source. No per-cell mask.** A mask would be a second array the size of the grid,
and neither consumer asked for one — #420 asks to be able to tell the difference, #476 asks for one
month-level flag. Minimum machinery that answers the question actually asked.

### 2. `last_valid_month_id` (singular) is untouched

It keeps its name, its value and its meaning. views-postprocessing reads it by that exact name
(`_read_historical_frame` in `crafd/managers/crafd.py` and its `unfao` twin) to decide which
months are labelled **fabricated in the delivery to FAO**, and views-models gates liveness on it.

**C-352 is open on what it should mean** — it is computed from `ged_*` features alone while being
generally named, so it is UCDP's frontier, not the store's. That question is with
views-postprocessing (views-postprocessing#292) and is not answered here. Renaming or re-scoping it
before they answer would break two repositories to fix a name.

### 3. The published bound is INFERRED, not declared, and this ADR says so

`export_zarr.py` marks a month valid when `ucdp_slice.sum(...) > 0`. Two consequences follow
directly, and neither is hypothetical:

- **A genuinely all-zero month reads as unobserved.** This is the same inference #420 calls
  illegitimate, performed by the producer rather than the consumer.
- **A partially-reported month reads as complete.** The live store, exported **2026-08-21**, declared
  `last_valid_month_id = 560` — August 2026, *the month the export ran in*, three weeks old and
  impossible to have fully reported.

**Declaring coverage from harvest provenance is the correct fix and is deliberately deferred.** The
raw material already exists in the ingestion ledgers: `ucdp_candidate.max_date_start`,
`ucdp_annual.max_date_start`, `acled.max_date`, `shdi.year_range`. It is deferred because it changes
the value of a number three repositories already read, and doing that in the same change that first
makes the values visible would confound the two.

**Trigger:** before the next consumer builds logic on `last_valid_month_ids`, or when
views-postprocessing answers C-352 — whichever comes first.

### 4. Extrapolation: name it, bound it by disclosure, do not extend it

**The repository already extrapolates, and no ADR said so.** Both strategies in
`src/datafactory_viewpoint/temporal.py` hold the last epoch's value indefinitely past the end of
support (`interp_step` and `interp_linear`) and emit `0.0` before the first. So `linear` is
linear *inside* the support and constant-hold outside it, and the two edges behave differently for no
recorded reason.

That behaviour is **retained and now disclosed** rather than changed. `last_valid_month_ids` tells a
consumer where real observation stops, which makes held values identifiable and refusable — the
bound is on knowledge, not on the code path. Removing the carry-forward would change delivered values
for GHS-POP and GHS-BUILT-S in every month past their last epoch, and ADR-047 rejected NaN-fill
precisely because consumers assume float32 without NaN handling.

**No new extrapolation is introduced**, because criterion 7 below fails today: nobody is blocked by
missing values, and #476 asks for the opposite — the ability to *tell* that data is absent.

### 5. Criteria for any future extrapolation

All must hold. These are a gate, not a checklist to argue around.

1. **Stock, not flow.** A slowly-varying state — population, built-up area, an index. **Never an
   event count.** Extrapolating UCDP or ACLED fabricates deaths; this one is categorical.
2. **Constant-hold only. No trend extension.** The trend is precisely the quantity not measured, and
   extending it compounds an unmeasured rate. Counter-intuitively this makes `step` the *safer*
   strategy and `linear` the forbidden one, outside the support.
3. **Bounded horizon, expressed in the source's own sampling interval** — at most one interval past
   the last observation. SHDI's three-year gap on an annual series fails this; V-Dem's ~1-year lag
   does not.
4. **Back-tested error, published.** Hold out the last real epoch, extrapolate to it, measure the
   error, publish the number. **If the error cannot be measured, the value cannot ship.** This is the
   criterion that does the most work, and the one ADR-042's rejected B1 would have failed.
5. **Distinguishable per cell-month, not per config.** ADR-014 §5 condition 2, extended: recording
   that a strategy was configured is not the same as marking which values it manufactured.
6. **Refusable.** One consumer-side filter must drop every extrapolated month.
7. **NaN must be demonstrably worse**, with a named consumer who says so. Absent that, NaN plus
   coverage metadata wins — it is strictly more honest, and ADR-042 established that a filled value
   without an error bar narrows downstream confidence intervals *"even with provenance flags"*.

### 6. Provider projections are declared where they are produced

`docs/sources/ghspop.md` and `docs/sources/ghsbuilts.md` state that the **2025 and 2030 epochs
are projections** — UN WPP-based for GHS-POP, classification projections for GHS-BUILT-S. They are
delivered in the grid identically to observed epochs, so a population value for 2026 is somebody
else's forecast wearing the provenance of a measurement.

`PROVIDER_PROJECTED_EPOCHS` is now declared in both builders and recorded in each viewpoint ledger.

**Known limitation, stated rather than implied:** this is not surfaced in the served store. Doing so
would require assembly to read viewpoint ledgers — new coupling for a static, documented fact that no
consumer has asked to filter on programmatically. **Trigger: when a consumer needs to select on
projected epochs.** Recorded explicitly because the defect this ADR exists to fix was metadata that
was computed and then hidden, and repeating that pattern silently would be worse than not computing
it at all.

## Consequences

- **Positive.** #476 and #420 are answerable with data rather than prose. A consumer on either path
  can bound every source's real observation window. The change is a filter and a dict; no schema
  version, no new artifact, no dependency.
- **Negative.** The published bounds are only as good as an inference this ADR admits is wrong at
  both ends. A consumer trusting `last_valid_month_ids` inherits the partial-month flaw until §3's
  trigger fires. Said plainly here so it is not discovered downstream.
- **Neutral.** `last_valid_month_id` remains UCDP-scoped and ambiguously named until C-352 is
  answered elsewhere.

## Inconsistency noted, not resolved

ADR-042 states *"All other viewpoints (UCDP, ACLED, V-Dem, GHS-POP, GHS-BUILT-S) preserve NaN."*
GHS-POP and GHS-BUILT-S carry their last epoch forward past the end of support, which is not NaN
preservation. The two are most likely talking about different axes — ADR-042 about *spatial* absence,
this about the *temporal* tail — but the sentence as written is broader than that reading. Flagged
for whoever next amends ADR-042; not amended here, because guessing which of two readings its author
meant is how a correction becomes a second error.

## References

- ADR-014 §5 (interpolation policy — the precedent), §6 (the responsibility boundary)
- ADR-042 (forward-fill evaluated and rejected; Harrell 2015, Gelman et al. 2013)
- ADR-047 line 68 (the deferral this discharges)
- `scripts/assemble_grid.py` (where both bounds are computed)
- `scripts/export_zarr.py::_coverage_attrs_from_provenance` (where they are now published)
- `scripts/generate_consumer_data.py` (the manifest)
- `src/datafactory_viewpoint/temporal.py` (the carry-forward this ADR names)
- GitHub: #476, #420; views-postprocessing#292; register C-352, C-130

## Amendment 2026-12-11: V-Dem is held for one year; SHDI is not (#740)

§4 introduced no new extrapolation because criterion 7 failed: nobody was blocked by missing
values. That changed. A forecasting model needs each feature's value at the forecast origin, and
views-dhurb (views-dhurb#61, #68; #736) is the named consumer for whom an empty V-Dem month is
worse than a held one. The views-models adapter only translates (#719), so the decision is made
here. The operator decided on 2026-12-07, by applying §5:

| §5 criterion | V-Dem | SHDI |
|---|---|---|
| 1. Stock, not flow | an index of a state | an index of a state |
| 2. Constant-hold only | the last observed year's value, no trend | — |
| 3. At most one sampling interval | at most 12 months on a yearly series | **fails**: its last year is about three years before the origin |
| 4. Back-tested error, published | measured in every build, below | — |
| 5. Distinguishable per cell-month | `vdem_age_months` | — |
| 6. Refusable | keep rows where `vdem_age_months` is 0 | — |
| 7. A named consumer | views-dhurb | — |

**V-Dem is held. SHDI is not**, and stays empty after its last year unless this ADR is amended
again.

**How the hold works.** The V-Dem viewpoint builder (`build_vdem_v1`) gives every country that V-Dem
observes in its last year that year's values for the next `HOLD_MONTHS` (12) months, and writes the
age of each value: 0 inside an observed year, 1 to 12 when held. A country whose series ended
earlier, such as a state that no longer exists, is not held. Assembly checks the result
independently (`_vdem_observed_months`, `MAX_HOLD_MONTHS`): it refuses an age above 12 and any V-Dem
value more than 12 months after the last observed month.

**The coverage bound keeps its meaning.** `last_valid_vdem_month_id` is the last *observed* month,
read from the age, so the held months are disclosed by the age column and not hidden inside the
bound (§1).

**The error is measured in every build, from the harvest itself.** The builder holds the year
before V-Dem's last year forward over the last year and measures, per feature, the mean absolute
error and the 90th percentile of the absolute error over countries, each country weighted equally
(`hold_backtest`). The numbers are published in the store's `vdem_viewpoint.hold` attribute and in
`index.json` under `country_values.vdem.held`. **A feature whose error cannot be measured is not
held** (criterion 4). In V-Dem v16 that is the four exclusion indices (`v2xpe_exl*`), which have no
2025 value for any country.

Measured on the v16 harvest on 2026-12-11, holding 2024 over 2025 across 179 countries: the mean
absolute error per feature runs from 0.006 (`v2x_hosabort`) to 0.226 (`v2x_divparctrl`, an interval
scale). On the liberal democracy index (`v2x_libdem`, 0 to 1) it is 0.016, and 90% of countries
erred by at most 0.041.

**What this leaves unproven.** One year's back-test is one sample of the hold's error. A year of
abrupt change (a coup, a war) errs by more than the published percentile suggests, and the hold
cannot know when one has happened.

## Amendment 2026-12-13: UCDP's bound is declared from the update names, not inferred (#748)

**Decision.** `last_valid_month_id` is UCDP's **last complete month**: the newest month that a UCDP
update used in the build says it completes. It is no longer the last month holding any UCDP value.
This is the fix §3 deferred, for UCDP. It changes the value §2 left untouched; the name stays.

**Why.** The store exported on 2026-12-02 published 563 (November 2026). November held 3 cells and
240 deaths of `ged_sb_best`, against October's 543 cells and 11,076 (checked against the served store,
#748). They were October events that end in November: the viewpoint places a precisely dated event
in its end month. views-postprocessing cuts its history at this field, so the CRAF'd delivery took
near-empty November as recorded deaths and its forecast started a month late (views-crafdapi#383).
§3 predicted exactly this ("a partially-reported month reads as complete").

**The rule.** Each UCDP update names the month it completes:

| Update | Completes |
|---|---|
| candidate `YY.0.M` | month M of 20YY |
| .9 `YY.9.M` | month M of 20YY |
| annual `YY.1` | December of 20(YY-1) |

The bound is the newest month named by any update that contributed events to the build. For the
2026-12-02 store, whose updates were annual `26.1`, candidate `26.0.1` to `26.0.9` and .9 `26.9.10`,
that is October 2026, month 562. The evidence is in `docs/sources/ucdp.md` (Delivery facts): on all
162 local candidate and .9 updates, no event starts after the named month and the newest start month
is the named month. The rule does not use the calendar or the date UCDP publishes, so it holds when
UCDP is late.

**How.** One rule, computed in one place, by the step that already computes the bound today.

1. The UCDP viewpoint already records which updates contributed (`ucdp_versions` in its
   declaration, #676), and assembly already carries that declaration (`_carried_viewpoint`).
   Nothing changes in the viewpoint.
2. Assembly works out the bound from that list with the rule above, in place of its search for the
   last non-zero month. It sets every UCDP value after the bound to zero, and writes the bound to
   its `provenance.json` as `last_valid_month_id`, as today.
3. The export publishes the bound assembly wrote, in place of its own search for the last non-zero
   month. Two searches become one rule.
4. An update name that does not parse, or a build with no UCDP update recorded, stops the run.
   The rule must never guess.

**Months after the bound hold zero**, as every source's months outside its coverage do (ADR-047).
Whether the store should write missing values instead is a separate question for all sources
(#754), not part of this amendment.

**Nothing is lost.** The events zeroed after the bound come back with the next .9 update. On all 92
local pairs of consecutive .9 updates, 830 of the 867 such events reappear by event id in the next
one (checked 2026-12-13). The viewpoint keeps only the newest .9 update, so the next build places
them.

**What consumers see.** views-postprocessing needs no change. It already drops months after this
field, so its deliveries stop at the last complete month once a store with this rule is served.
views-models chooses its months from the calendar, not from this field, so this does not change
what it loads. That is its own question, to be raised with views-models.

**Contract.** The field's name and type are unchanged; its meaning narrows from "last month with
any UCDP value" to "last month UCDP delivered in full". This is recorded in the change note of
`contract_version` 1.1.0, which is not yet released.

**Not changed.** The bounds of the other sources (§1), and this ADR's position on extrapolation
(§4, §5).

**What this leaves unproven.** The naming rule is checked on updates up to candidate `26.0.3` and
.9 `26.9.2`, the newest in the local copy. If UCDP changes how it names updates, the run stops
(point 4 above) rather than publishing a wrong bound. The rule also takes the newest update *that
contributed events*. If UCDP published an update whose events were all superseded, the bound would
be one month too early: an understatement, never an overstatement.

## Amendment 2026-12-15: ACLED is delivered through a date read from the fetch (#811)

**Accepted by Simon on 2026-12-15**, after the rule had been run against the 18 fetches of 2026
kept on the server and attacked by a reviewer who did not write it. His conditions: the rule is
simple enough for one person to keep; it does not know how often models run, at what time step, or
on which day our own run happens; and what it states can be used for two-week periods as well as
for months.

**What we need to know** (ADR-033, amendment of 2026-12-15): when a period is complete; how "not
yet reported" differs from "nothing happened"; whether published data changes.

**What can be known.** From `docs/sources/acled.md`, Delivery facts. ACLED's own statements were
read on its pages on 2026-12-15. The measurements compare each of the 18 fetches of 2026 kept on
the server (29 June to 14 December 2026) with the newest of them.

- ACLED never says a period is complete. It calls itself "a living dataset", updates events with
  "no limit to how far back", and "no longer releases formal versions".
- ACLED says it delivers in weekly files: a file covers Saturday to Friday and is uploaded on the
  following Monday or Tuesday, by region.
- **A fetch shows how far ACLED is delivered.** In all 18 fetches the newest event is dated on a
  Friday, 4 to 10 days before the fetch, and the week after it holds no event at all.
- A week is not whole when it first arrives. Per group of regions, in the 13 fetches made at least
  30 days before the newest: the newest week in a fetch held 82 to 96% of the events it holds now
  (leaving out the fetch of 21 July, below); the week before it 93 to 99%; weeks a month old or
  older 96 to 99.7%.
- One fetch was made between ACLED's Monday and Tuesday uploads (21 July, 00:12 UTC). Its newest
  week held 85% of the Monday regions' events and 8 of 4,880 of the Tuesday regions'. Its newest
  event date was the same Friday all the same.
- How complete a week is grows with ACLED's uploads, not with the days that pass: fetches made days
  apart with no new weekly file between them hold the same events, dates and deaths.
- The last month that lies wholly at least 7 days behind the newest event held 97.9 to 99.9% of the
  events it holds now, and 96.5 to 105.0% of the deaths.
- The month holding the newest event held 18 to 89% of its events. That is the month the store
  names as ACLED's last valid month today.
- Delivered data keeps changing, in both directions. One week of the Monday regions (26 September
  to 2 October) held 3,666 deaths in the fetch of 16 October and 2,354 five days later: 36% fewer.

**Decision.**

1. For ACLED we state one date, **delivered through: the newest event date among the ACLED events
   we hold, minus 7 days.** Where the year files we hold do not all reach their own 31 December,
   the newest event date is taken from the oldest file that does not. A year with no event at all
   between two years we hold is such a gap: we hold ACLED without a gap through 31 December of
   the year before it. (Built per calendar year of the events, which is what a year file holds:
   #825.)
2. `last_valid_acled_month_id` is derived from it: **the last month that ended on or before that
   date.** It is no longer the last month holding any ACLED value.
3. In the monthly store, ACLED values after that month are zero, as UCDP's are after its last
   complete month (amendment of 2026-12-13). The event files are not cut.
4. The date is published beside the month, as `acled_delivered_through`. A consumer working in
   another period than months reads its own last complete period off the date.

Nothing in the rule counts days from the fetch, knows today's date, or knows the pauses. A pause
shows as a date that does not move.

**Why minus 7 days.** The newest week in a fetch is the one that can be half uploaded (21 July) and
is the least complete when it is not (82 to 96%). One week back, each of those 13 fetches held at least
92.6% of the events in both groups of regions. For two-week periods the margin matters more than for
months: in the same 13 fetches, two weeks ending on the newest event date held 92 to 95% of their
events (64% on 21 July); two weeks ending 7 days earlier held 95 to 98%.

**Why the oldest year file that does not reach its 31 December.** We hold one file per year, each
fetched at its own time. In the first weeks of January the new year's file can hold events while
the old year's file was last fetched in December. The newest event we hold is then a January date,
and December is not whole. Taking the date from the old year's file states what is true: we hold
ACLED without a gap through that file's newest event.

**What the rule would have said.** The 13 different fetches among the 18 (five were repeats holding the same events, dates and
deaths). "Held" is events / deaths in that fetch as a share of the newest fetch.

| Fetched (2026, UTC) | Newest event | Delivered through | Last complete month | It held | Today's bound | It held |
|---|---|---|---|---|---|---|
| 29 June | 19 June | 12 June | May | 98.3% / 98.4% | June | 62.6% / 60.1% |
| 2 July | 26 June | 19 June | May | 98.5% / 99.0% | June | 83.7% / 79.8% |
| 19 July | 10 July | 3 July | June | 97.9% / 97.8% | July | 28.0% / 30.0% |
| 21 July | 17 July | 10 July | June | 98.2% / 99.3% | July | 37.1% / 42.1% |
| 31 July | 24 July | 17 July | June | 98.6% / 100.3% | July | 72.9% / 70.8% |
| 21 August | 14 August | 7 August | July | 98.5% / 99.7% | August | 41.9% / 40.3% |
| 21 September | 11 September | 4 September | August | 98.2% / 96.5% | September | 33.7% / 30.0% |
| 16 October | 9 October | 2 October | September | 98.3% / 105.0% | October | 28.5% / 28.2% |
| 21 October | 16 October | 9 October | September | 98.7% / 97.4% | October | 50.3% / 47.3% |
| 11 November | 6 November | 30 October | September | 99.5% / 99.1% | November | 18.4% / 16.1% |
| 20 November | 13 November | 6 November | October | 99.4% / 99.5% | November | 41.5% / 39.9% |
| 2 December | 27 November | 20 November | October | 99.9% / 100.0% | November | 89.4% / 87.9% |
| 14 December | 4 December | 27 November | October | not measurable: it is the newest fetch | December | not measurable |

The rows of 20 November and 2 December compare with a fetch made only 24 and 12 days later, so
their shares flatter the rule. Every share is against a fetch that is not final either.

**What consumers see.**

- The published ACLED month moves back from a month delivered in part to a month holding 97.9% of
  its events or more. That is one month earlier than today in 11 of the 13 fetches above, and two months earlier
  in two (11 November and 14 December).
- When a month's last day is less than 7 days behind the newest event, that month is not named yet,
  although it may be nearly whole (11 November: October held 98.6% and was not named). That is the
  price of the margin, and it ends with ACLED's next weekly upload.
- A store whose newest ACLED event is 31 December of a year fetched long after it ended, and
  which holds no newer year, pays the same price and no upload ends it: the years 2020 to 2025,
  fetched in May 2026, give 24 December 2025 and name November 2025, although December is whole.
  The rule cannot tell that store from a January fetch whose last December week is half uploaded
  without reading the day of the fetch, which it must not. On the server this can happen only
  between the old year's last fetch and the new year's first events.
- views-postprocessing delivers UCDP deaths only and is not affected. Three grid models in
  views-models take seven ACLED features as inputs (its session's answer of 2026-12-15, #811). None
  is in an ensemble or a delivery. What a consumer does with the months after the bound is its own
  decision.
- A zero after the bound cannot be told from "no events" by reading the values alone. That is the
  open question of missing values for every source (#754), and it is not answered here.

**Contract.** `last_valid_acled_month_id` keeps its name and type; its meaning narrows from "last
month with any ACLED value" to the rule above. `acled_delivered_through` is an added field. Both
are recorded in the change note of the next `contract_version`.

**What stays as it is.** Every run fetches the current year whole and replaces it. The year just
ended is fetched once more from 20 January (#814); that date is observed, not promised by ACLED,
and the rule above does not rest on it: if that fetch misses the end of December, the date stays in
December. A run that would fetch several past years unasked stops (#817).

**Not decided here.** Which checks guard the rule and how it is built: that is for the issue that
builds it, from the need and the facts above. The review named two things for that issue: a warning
when the newest event date is not a Friday, and, before it, the repair of the duplicate-id warning
that is false on every ACLED fetch today (#821).

**Proposed, not decided: a yearly refresh of ACLED's past years.** Simon deferred this on
2026-12-15.

- The need behind it: whether published data changes. What can be known: ACLED changes and deletes
  events of every year, and we fetch a past year only once after it ends. Between 2 and 29 June
  2026 the events of 2025 gained 1,524, lost 103, and 63 changed their deaths, by 1,510 fewer in
  all. So ACLED's later changes to past years, and its deletions in any year, are not in our data.
- The proposal: once a year, in June with UCDP's yearly release, fetch every ACLED year whole and
  rebuild the ACLED store from those fetches, announced to ACLED beforehand. It is the load ACLED
  asked us in May 2026 not to make on every run (about 560 pages by the deployment guide's count).
- Until it is decided, the limit stands and is stated in the source card. #814 holds it.

**What was not chosen, and why.**

- *A fixed wait counted from the fetch* (a first draft of this amendment: the last month that
  ended at least 45 days before the fetch; never merged). It was built from the longest pause and
  the slowest week placed end to end, a case never seen, and it gave up a month holding about 98% of its events. It
  also counts the wrong thing: completeness grows with uploads, not with days.
- *The newest event date without the 7 days.* False on 21 July, and for the newest week in general.
- *A date per group of regions, taking the older.* It needs ACLED's table of regions and upload
  days in the pipeline, and it did not catch 21 July: the Tuesday regions' 8 early events carried
  the same Friday.
- *Reading completeness from the counts* (a month is whole when its last week reaches some share
  of a usual week). A threshold on conflict counts fails when conflict changes.
- *Keeping the last month with any event.* It names a month holding 18 to 89% of its events.

**Not changed.** The bounds of the other sources (§1), UCDP's rule (amendment of 2026-12-13), and
this ADR's position on extrapolation (§4, §5).

**What this leaves unproven.**

- The 18 fetches contain no pause and no year change. Both parts of the rule that deal with them
  are reasoned, not measured. January 2027 is the first test of both.
- Whether ACLED uploads several weeks at once after a pause is not known. If it does, the newest
  event date could jump several weeks on one upload and 7 days would be too small a margin for the
  weeks behind it.
- "Delivered" is not "final". ACLED goes on adding to, changing and removing events of a month it
  has delivered, and the rule does not protect against a later revision, in either direction.
- The measurements are of 2026 only, and of the access our account has. ACLED's pages say that what
  an account receives depends on its level.
- Nothing was asked of ACLED for this amendment.

## Amendment 2026-12-24: the newest .9 update no longer stands alone (#870)

The amendment of 2026-12-13 says, under **Nothing is lost**: "The viewpoint keeps only the newest .9
update, so the next build places them." Since #870 that is no longer how the viewpoint works. An
event is now dropped when the newest .9 update strictly newer than its latest version, and covering
that version's start month, no longer holds it (ADR-023, amendment of 2026-12-24); events of older
.9 updates that no newer update covers are kept.
The conclusion of 2026-12-13 still holds: an event that starts in the last complete month and ends
after it is carried again by the next .9 update, whose window covers its start month, so the next
build places it. The amendment of 2026-12-13 is left as written.

## Amendment 2026-12-25: the parquet path is deleted (#885)

`scripts/generate_consumer_data.py` and its manifest are deleted; the served store's attributes and reference tables are the only published path.
