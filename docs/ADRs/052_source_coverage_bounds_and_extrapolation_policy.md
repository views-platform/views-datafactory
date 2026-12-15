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

## Amendment 2026-12-15: ACLED's bound is a fixed wait after the fetch, and its past years are refreshed once a year (#811, #814)

**Decided by Simon on 2026-12-15**, from three rulesets put to him. His condition: the rules for
ACLED must be simple enough for one person to keep. This is the fix §3 deferred, for ACLED.

**Decision.**

1. `last_valid_acled_month_id` is ACLED's **last complete month: the last month that ended at least
   45 days before the fetch of the current year.** It is no longer the last month holding any ACLED
   value. ACLED values after it are zero.
2. **Once a year, every ACLED year is fetched whole and the ACLED store is rebuilt from those
   fetches**, by hand, in June with UCDP's yearly release, after writing to ACLED. Between two
   refreshes, ACLED's changes and deletions of events in past years are not in our data.

**Why.** The store exported on 2026-12-14 names December 2026 as ACLED's last valid month. December
holds 4,687 ACLED events against 39,118 in November (read from the served store, #811). §3 predicted
it ("a partially-reported month reads as complete"), and since `contract_version` 1.3.0 the bound is
published beside the served tables, so consumers can build on it.

**Why a wait counted in days, and not UCDP's kind of rule.** UCDP names its updates, and the name
says which month an update completes. ACLED has no releases: it is one table that changes every
week. What can be known is recorded in `docs/sources/acled.md` (Delivery facts, measured
2026-12-15):

- A weekly file covers Saturday to Friday and comes out on the following Monday and Tuesday. So
  ACLED is at best 3 to 10 days behind.
- ACLED stops uploading at every year-end and in some summers. The longest pause in the six years
  on file is 34 days.

34 days and 10 days make 44. After 45 days a month has been delivered in every case seen.

**What the rule gives.**

| Fetch on | Last complete month | Days since that month ended |
|---|---|---|
| 21 January | November | 52 |
| 21 March | January | 49 |
| 21 December | October | 51 |
| 7 March (a run every two weeks) | December | 66 |
| 16 March (a run every two weeks) | January | 45 or 44, depending on the year: so December in most years |

With the run on the 21st the complete month is always the month before last. The rule is written
in days from the fetch and not as "two months before the run", so that it stays right if the run
moves to every two weeks: a second run in the month does not by itself bring a newer complete
month, and it must not.

**What was not chosen, and why.**

- *Read the complete month from the data* (the last month every ACLED region has delivered events
  beyond). It would be about a month fresher. It needs a rule per region with its own tests, and a
  region with few events can hold a month back, which needs a second rule. More to own than the
  freshness is worth to one maintainer.
- *Follow ACLED's changes* (ask each run for what changed since the last, and for deletions). The
  most correct, and the most machinery: a copy that is patched, where every other source here is
  fetched whole and replaced.

The points from the literature that weighed: a result made by replacing the whole from unchanged
inputs can be repaired by running again (Kleppmann 2017, ch. 10); being late can be repaired and
being wrong cannot (ch. 12); most of the cost of software is its upkeep (ch. 1). Recent conflict
data is provisional whoever publishes it: over half of UCDP's own preliminary events changed before
the final release (Hegre et al. 2020).

**How.** One rule, computed in one place, by the step that computes the bound today.

1. The ACLED viewpoint already records when each year was fetched (`acled_fetched_per_batch` in its
   declaration, #676), and assembly already carries that declaration. Nothing changes in the
   viewpoint.
2. Assembly works out the bound from the fetch time of the current year with the rule above, in
   place of its search for the last non-zero month. It sets every ACLED value after the bound to
   zero and writes the bound as `last_valid_acled_month_id`, as today.
3. A fetch time that is missing or cannot be read stops the run. The rule must never guess.
4. One check that does not use the rule's own arithmetic: the fetch must hold at least one event
   dated after the last day of the complete month. If it does not, ACLED has not delivered as far
   as the rule assumes, or the fetch came back short, and the run stops.
5. The reference set's sentence for ACLED (`LAST_VALID_MONTH_IS`) changes from "the last month
   holding any ACLED event" to the rule above.

**The yearly refresh.**

- What: every ACLED year fetched whole, and the consolidated ACLED store rebuilt from those fetches
  alone. A rebuild is needed because the store replaces and adds events and never removes one; only
  a rebuild drops what ACLED has deleted.
- When: once a year, in June, in the same sitting as UCDP's yearly release, so that there is one
  day in the year for old data.
- How: by hand, with the option that allows a run to fetch several past years (#817), after
  writing to ACLED. It is about 560 requests, the load ACLED asked us in May 2026 not to make on
  every run. Once a year and announced, it is a different thing.
- So that it is not forgotten: when the oldest fetch of a past year is more than 13 months old,
  the run says so in its log. It does not stop.

**What stays as it is.** Every run fetches the current year whole and replaces it. The year just
ended is fetched once more from 20 January (#814). A run that would fetch several past years
unasked stops (#817).

**What consumers see.** ACLED features end one month earlier than today in most months: today the
store holds whatever ACLED had delivered, including a month delivered in part.

- views-postprocessing delivers UCDP deaths only and is not affected.
- Three grid models in views-models take seven ACLED features as inputs, and read ACLED's newest
  months when they forecast (its session's answer of 2026-12-15, #811). None of the three is in an
  ensemble or a delivery. The rule does not stop their runs. It changes their newest input month:
  after a run on the 21st, UCDP is complete through the previous month and ACLED through the month
  before it, so the last month a model reads holds UCDP values and zero for ACLED. Today that month
  holds a partly delivered ACLED count, which is wrong in the other direction.
- A zero after the bound cannot be told from "no events" by a model. That is the open question of
  missing values for every source (#754), and it is not answered here.

**Contract.** The field's name and type are unchanged; its meaning narrows from "last month with
any ACLED value" to "last month ACLED delivered in full, by the rule above". Recorded in the change
note of the next `contract_version`.

**Not changed.** The bounds of the other sources (§1), UCDP's rule (amendment of 2026-12-13), and
this ADR's position on extrapolation (§4, §5).

**What this leaves unproven.**

- The 45 days rest on six years of ACLED's upload times in one stored fetch. A longer pause than
  any seen would make the rule name a month that is not fully delivered. Point 4 of "How" catches a
  delivery that has not reached past the month at all; it does not catch one that has reached past
  it and is thin.
- "Complete" means delivered, not final. ACLED goes on changing a month after delivering it. For
  November and December 2025, about 3% of a month's events were first entered more than two weeks
  after the month ended (an estimate), and about 12% were last changed after that. The events
  changed late carry more deaths than their share of events. The yearly refresh brings these in;
  until then they are missing.
- How much the yearly refresh changes the numbers is not measured. The first one will show it.
- Whether ACLED announces its pauses, and whether a week or a month is ever final, is not known.
  Nothing was asked of ACLED for this amendment.
