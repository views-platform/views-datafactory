
# ADR-049: Spatial Distribution of Imprecise UCDP Events (Known Geographical Imprecision)

**Status:** Accepted
**Date:** 2026-06-28
**Deciders:** Simon Polichinel von der Maase
**Applies:** ADR-014 (Viewpoints as Derived Views), ADR-015 (UCDP Consolidation), ADR-023 (Viewpoint Builder Invariants), ADR-040 (Count Conservation), ADR-044 (Source Taxonomy)

> **Amended 2026-11-04 and 2026-11-05**, and narrowed as to the production pipeline by ADR-053's
> Amendment of 2026-11-10 — see the two *Amendment* sections below. The 2026-11-05
> amendment narrows the *Deferred* entry on input uncertainty sampling, resolving a contradiction
> with ADR-014. The 2026-11-04 one: One statement in **Context** was wrong
> about the code and is corrected there; the relationship between this decision and the profile the
> production pipeline invokes was never recorded and now is. The Decision itself is unchanged.

---

## Context

UCDP GED encodes spatial uncertainty in the `where_prec` field: 1 = exact point, 2 = ≤25 km, 3 = admin-2, 4 = admin-1, 5 = larger than admin-1, 6 = country, 7 = international. When spatial precision is low (≥ 4), UCDP geocodes the event to a **regional centroid** — a single lat/lon point representing an entire administrative region, sub-national area, or country.

The data factory's viewpoint builder already handles the **temporal** analog: `temporal_distribution.py` spreads imprecise-date events across their spanned months (ADR-023). But there is **no spatial analog**. An event with `where_prec = 5` whose deaths span "northern Ethiopia" is placed entirely into the single PRIO-GRID cell containing the centroid (Mekelle, cell 148759).

This produces false hotspots. Cell 148759 accumulates 273,076 deaths over all history — a quarter of a million fatalities in a single 55×55 km grid square. For scale, the 99.99th percentile of the PGM target is 255. This is not a single-event outlier: the Eritrea–Ethiopia border war (1999–2000) creates the same artifact at cell 150919 (79,841 deaths), confirming a systemic mechanism keyed on `where_prec`, not a data entry error.

The asymmetry is concrete: the Tigray war event (id 463131, 113,368 deaths, `date_prec = 5`, `where_prec = 5`) is spread across 12 months by temporal distribution (correct) but dumped into one cell spatially (incorrect). The temporal and spatial imprecision are the same kind of problem and warrant the same kind of solution.

### Current behavior

The `production_parity` viewpoint profile sets `exclude_where_prec=(4, 6)`, which **drops** events with `where_prec` 4 (admin-1) and 6 (country). Events with `where_prec = 5` are **not excluded** — they pass through to the centroid cell. This gap is where the largest false hotspots occur.

### Scale

The consolidated UCDP store contains 20,787 unique events with `where_prec = 5`, totaling 806,959 deaths (deduplicated). Of these, 72% have a populated `adm_1` field (admin-1 region known); 28% lack `adm_1` but all have `country_id` (100%).

---

## Decision

### 1. Spatial distribution strategy

Add a `spatial_distribution.py` module in the viewpoint layer, mirroring `temporal_distribution.py`. For any event with `where_prec` ≥ 4, instead of placing all deaths in one centroid cell, **distribute deaths across the cells of the event's target polygon, weighted proportionally by existing well-located fatalities in those cells**.

"Well-located" means events with `where_prec` ≤ 3 (location known to admin-2 or better). These provide the spatial conflict pattern used as weights. Cells with zero well-located fatalities receive zero distributed deaths. This ensures deaths are placed where conflict is empirically observed, not spread into peaceful cells.

### 2. Polygon determination by precision level

The same two-step mechanism applies at all levels — only the polygon source varies:

| `where_prec` | Polygon | How determined |
|--------------|---------|----------------|
| 4 | Admin-1 region | Centroid cell's GAUL admin-1 code via `gaul1_code.parquet` crosswalk |
| 5 | Admin-1 region | Centroid cell's GAUL admin-1 code via `gaul1_code.parquet` crosswalk |
| 6 | Country | Centroid cell's GAUL country code via `gaul0_code.parquet` crosswalk |

All precision levels use the same mechanism: the centroid PRIO-GRID cell is looked up in the precomputed GAUL crosswalk parquet to find the containing polygon. No free-text field parsing or name matching is required.

### 3. Proportional weighting

Within the target polygon, deaths are distributed proportionally to existing well-located fatalities:

```
cell_share = well_located_deaths_in_cell / well_located_deaths_in_polygon
cell_allocation = event_best × cell_share
```

If the target polygon has zero well-located fatalities (rare — would mean no precisely-located conflict has ever been recorded there), fall back to uniform distribution across the polygon's cells.

### 4. Composition with temporal distribution

Events with both temporal and spatial imprecision (e.g., Tigray: `date_prec = 5` and `where_prec = 5`) require both strategies. Order of application: **temporal first, then spatial**. Temporal distribution produces per-month records; spatial distribution then distributes each month's total across cells. Each stage conserves independently.

### 5. Conservation

Total deaths are conserved: the sum of distributed deaths across all target cells equals the original `best` (and `low`, `high`), subject to a documented rounding policy. This extends ADR-040's count conservation invariant to the spatial dimension.

### 6. Default behavior

Spatial distribution is **on by default** for all events with `where_prec` ≥ 4. This is the datafactory's recommended behavior — it conserves total deaths and eliminates false hotspots. The existing `exclude_where_prec` option and a pass-through option remain available for researchers who need alternative handling:

- **Distribute (default):** Spread deaths across the target polygon proportionally. Conserves total deaths. Introduces a spatial allocation assumption.
- **Drop:** Remove the event entirely. Loses real deaths but eliminates false hotspots. To approximate viewser production parity, set `exclude_where_prec=(4, 6)` and disable spatial distribution for `where_prec = 5` — this replicates the legacy behavior where `where_prec` 4 and 6 are dropped and 5 passes through to the centroid cell.
- **Pass-through:** Do nothing; deaths land in the centroid cell. Creates false hotspots. Not recommended.

All three options remain configurable per `where_prec` level. Researchers choose based on their analysis requirements.

### 7. No cross-source dependency

The weighting uses only UCDP's own well-located events — no other feature source (GHS-POP, V-Dem, etc.) is read. GAUL admin boundaries are spatial infrastructure (ADR-044: reference source), not a cross-source dependency.

### 8. Provenance

Every spatially distributed event carries provenance annotation: the original event ID, the distribution strategy applied, the target polygon identifier, and the number of cells across which deaths were distributed. This supports audit and reproducibility.

---

## Deferred

### Actor-informed distribution

UCDP events carry structured actor fields (`side_a`, `side_b`, `dyad_name`). In principle, the spatial footprint of well-located events for a specific actor dyad could provide more discriminating weights than all-conflict fatalities within a polygon. Deferred because: (a) actor name normalization across UCDP versions is non-trivial, (b) some actors appear only in summary events with no well-located history, and (c) this approaches a conflict-process model rather than a data materialization step.

### Input uncertainty sampling

A more principled treatment of known geographical imprecision (KGI) would represent each imprecise event as a distribution over cells rather than a point allocation. This would compose with analogous treatment of temporal imprecision and propagate uncertainty to downstream models. This is a future capability that belongs in a downstream transformation or modeling layer, not in the viewpoint.

Both deferred approaches may be revisited when the platform's input uncertainty infrastructure matures.

---

## Rationale

- **Mirror of temporal distribution:** The viewpoint layer already makes temporal allocation decisions for imprecise events (ADR-023). Spatial allocation is the same kind of decision at the same layer. Doing one but not the other is an inconsistency, not a principled boundary.
- **Proportional over uniform:** Uniform distribution spreads deaths into cells with no observed conflict, creating implausible low-level noise everywhere. Proportional distribution places deaths where fighting is empirically observed — a weaker assumption than population weighting (which would require cross-source data) but stronger than uniform.
- **Distribute over drop:** Dropping `where_prec` ≥ 4 events loses real deaths systematically. Models trained on data with missing fatalities underestimate conflict intensity — a silent bias arguably worse than the spatial concentration bias of proportional distribution.
- **Country-level distribution for `where_prec = 6`:** With proportional weighting, country-level distribution is not as diffuse as it appears — deaths only flow to cells with existing conflict, which constrains the spread to conflict-affected areas within the country.
- **Graceful precision degradation:** The strategy's spatial resolution degrades naturally with source precision: admin-1 polygon for `where_prec` 4–5, country polygon for `where_prec` 6. Less precise source data produces more diffuse distribution, which is the honest behavior.

---

## Consequences

### Positive

- Eliminates false hotspots: cell 148759 (Mekelle) drops from 273,076 to a realistic share of Tigray-region fatalities.
- Conserves total deaths: no signal lost, unlike the drop strategy.
- Consistent with temporal distribution: the viewpoint layer now handles both dimensions of UCDP imprecision symmetrically.
- Viewser parity remains achievable via configuration (§6) for researchers who need it.

### Negative

- Spatial allocation is a modeling assumption. Proportional weighting assumes imprecise events follow the same spatial pattern as well-located events. This is reasonable for civil wars (fighting clusters geographically) but may not hold for all conflict types.
- Reinforces spatial concentration: cells with existing conflict receive more distributed deaths, which could amplify existing patterns. This is a known property of the weighting, not a hidden bias.
- Composition complexity: temporal × spatial distribution requires careful ordering and independent conservation checks at each stage.

---

## Validation & Monitoring

- **Golden test (Tigray):** After spatial distribution, cell 148759's all-history total should drop from 273,076 to its proportional share within the Tigray admin-1 region. The sum across all cells in the region must equal 273,076 (± rounding).
- **Conservation assertion:** `sum(distributed_cells) == original_best` for every distributed event.
- **Provenance counters:** The viewpoint builder logs `n_spatially_distributed`, `n_excluded_where_prec`, and `n_passthrough_where_prec` to the provenance ledger for audit.

---

## Amendment 2026-11-04 — which profile, and a correction (#533)

Prompted by views-datafactory#533 and the catalog in
`reports/investigation_summary_event_concentration/findings.md`. The **Decision above stands
unchanged**; this amendment corrects one factual error in Context and records a relationship the
original left implicit. Dated amendment, not a rewrite, per the register's editorial rule.

### 1. Correction to Context

Context states that the Tigray event (id 463131) *"is spread across 12 months by temporal
distribution (correct) but dumped into one cell spatially (incorrect)."*

**The first half is wrong.** Measured 2026-11-04 against the `production_parity` viewpoint output,
event 463131 produces **exactly one output row**, at `date_month` 2021-12-01. It is not spread at
all. The cause is the profile's `source_distribution_map` entry sending annual-source events to
`date_end_only`, which assigns one row at `date_end` whatever the span, and event 463131 is
annual-source. The temporal override wins over `ceil_split` for that source type.

So the asymmetry the original Context described is real but **both halves concentrate**, not one.
That strengthens rather than weakens the case for this ADR's decision; it was simply mis-stated.
The temporal half remains an open question and is **not** settled by this ADR.

### 2. The decision was implemented; the invoked profile overrides it

This has caused confusion and is worth stating precisely, because an earlier reading of the same
evidence concluded wrongly that this ADR "was never implemented."

**It was.** `proportional` in `spatial_distribution.py` implements §3's mechanism in full — polygon
determination through the GAUL crosswalks, proportional weighting by well-located fatalities, uniform
fallback, and exact conservation by floor-plus-remainder — and it is covered by 46 unit tests in
`tests/test_spatial_distribution.py`. The viewpoint builder wires it, builds the weight map whenever
the strategy is not `passthrough`, and records the strategy in the provenance ledger.
**`ViewpointConfig.spatial_distribution_strategy` defaults to `"proportional"`, which honours §6's
"on by default" exactly as written.**

What was never recorded is the join to production. Until 2026-11-04 the only registered UCDP profile
was `production_parity`, which overrides the default back to `passthrough` to reproduce VIEWSER's
`GedLoader` — a legitimate use of the configurability §6 provides. But:

- §6's **recommended** behaviour had no profile name, so it could not be selected, compared, or
  tested end to end; and
- **no test asserted either choice**, so the ADR and the invoked configuration could drift apart in
  silence — and did, unnoticed, for four months.

§Validation's golden criterion (cell 148759 dropping from 273,076 to its proportional share) was
therefore never checkable. The cell's all-history total has since **grown to 274,358** under
`passthrough`, and nothing went red, because nothing was watching. That is concern C-365's mechanism
recurring: a decision with no observer.

### 3. What this amendment adds

**A name for the recommendation.** Profile **`kgi_distributed`** is registered in `profiles.py`. It
differs from `production_parity` in exactly one concern — how events whose own `where_prec` disowns
their cell are handled — which takes two fields, because §6 frames drop, passthrough and distribute
as three options on one mechanism:

| field | `production_parity` | `kgi_distributed` |
|---|---|---|
| `spatial_distribution_strategy` | `passthrough` | `proportional` |
| `exclude_where_prec` | `(4, 6)` | `()` |

The temporal axis is left identical. One variable at a time.

Two consequences of `exclude_where_prec=()` worth naming: `where_prec` 7 (276 events) and an
**undocumented `where_prec = 99`** (19 events, 84 fatalities, absent from the UCDP codebook) also
flow in, both routed to the country polygon by the `>= 6` branch. That is the intended graceful
degradation of §Rationale, but it had not been considered for value 99 and is recorded here so it is
a decision rather than an accident.

**Observers, so this cannot recur.** `tests/test_adr049_profile_contract.py` pins:

- every strategy field of `production_parity`, so a parity break must be deliberate;
- that `scripts/build_viewpoint.py` still defaults to `production_parity`, so switching what
  production runs cannot happen by diff — and, since 2026-11-10, that the pipeline names its
  profile in one place which the compile step reads, so the two cannot name different
  profiles (see ADR-053's Amendment);
- that `ViewpointConfig`'s default is still `proportional`, i.e. that §6 and the code still agree;
- that `kgi_distributed` differs from parity in exactly the two fields above;
- **§Validation's golden criterion on the real event** — the centroid's share collapses, the
  allocation matches the weight map cell by cell to within the rounding tolerance, and `best`, `low`
  and `high` are each conserved exactly.

The proportionality assertion exists because of a mutation that survived without it: concentrating
the whole total onto a *different* single cell left the centroid at zero and passed the
"centroid share fell" check. A guard that cannot distinguish distribution from relocation is not a
guard for this ADR.

### 4. What this amendment does **not** decide

**It does not change what the production pipeline invokes.** `scripts/build_viewpoint.py` still
defaults to `production_parity`, and the monthly pipeline still calls it. — **No longer true as of 2026-11-10:**
the pipeline builds under `kgi_kti_activity`, which composes §3's spatial strategy with
ADR-053's temporal one. See ADR-053's Amendment of that date; `build_viewpoint.py`'s default is
still `production_parity`, so this clause holds for everything except the pipeline. Switching to
`kgi_distributed` would move every published grid-level fatality figure for `where_prec >= 4` events
and invalidate the ADR-041 content digests, so it is a separate decision requiring agreement on the
VIEWSER-parity contract. It should also wait on evidence: whether §3's proportional weighting beats
uniform allocation by enough to justify its extra assumption has **never been measured**, and
`reports/2026-11-04_summary_event_allocation_dossier/` exists to measure it.

**It does not revisit the Deferred section**, though new literature bears on it directly — see
`Croicu2026` in that dossier's literature review, which finds actor-level modelling essential rather
than premature and treats location sampling as data preparation rather than a downstream concern.
Both deferrals are left standing here and raised as decisions in the dossier's roadmap.

---

## Amendment 2026-11-05 — sampling is a viewpoint concern (resolves a conflict with ADR-014)

Prompted by `Croicu2026` (*Enhancing geospatial precision in conflict data*) and decision D5 in
`reports/2026-11-04_summary_event_allocation_dossier/`. This amendment **narrows the *Deferred*
entry on input uncertainty sampling**; the Decision above is again unchanged.

### 1. The conflict

The *Deferred* section says a distributional treatment of KGI *"is a future capability that belongs
in a downstream transformation or modeling layer, not in the viewpoint."*

**ADR-014 says the opposite.** Its Principle 1 (*Volatile by Design*) names the category directly:
*"New survivorship rules, new temporal distribution methods, **new uncertainty models** — these are
research outputs, not bugs."* Its Principle 4 (*Versioned*) then gives, as worked examples of
coexisting viewpoint versions, *"v2: Uncertainty-weighted temporal distribution, proportional
fatality spread"* and *"v3: Nowcasting-adjusted with revision-informed confidence."*

Two Accepted ADRs therefore disagreed about which layer owns uncertainty representation, which
ADR-000 does not permit. **Resolved in ADR-014's favour**, for the reasons below.

### 2. The distinction the original deferral missed

The deferral conflated **producing** an uncertainty representation with **consuming** one.

- **Producing** is viewpoint work. ADR-014 Principle 4 already allows many coexisting
  materialisations of one consolidated store, so *m* sampled realisations are *m* versioned
  viewpoints. That needs no new output shape at this layer; it is this layer's existing model.
- **Consuming** *m* realisations is a downstream concern — *m* grids through compilation and
  assembly, and a consumer contract (ADR-050) that can express a realisation axis. **That** is where
  the deferral's caution belongs, and it stands.

Restated: *"sampling belongs downstream"* was wrong; *"consumers must be able to read m realisations
before we emit them"* is right.

### 3. ADR-014 Principle 3 gives the admissibility test

The builder *"must be a pure function of (consolidated store + configuration)"* and *"must not
contain information that is absent from the consolidated store."* A sampling strategy meets both,
but only conditionally:

| Requirement | Status for a `Croicu2026`-style sampler |
|---|---|
| No information absent from the store | ✅ the conflict-space model is fitted to the store's **own** precisely-located events; no covariate or external surface enters. §7's no-cross-source rule already required this. |
| Pure function of (store + configuration) | ⚠️ **only if the seed is configuration.** A sampler seeded from entropy breaks Principle 3 invisibly — the same build would produce different output with no recorded cause. |

**`ViewpointConfig.seed` is therefore declared now**, defaulting to `None` ("no stochastic strategy
in use"), and written to the provenance ledger on every build. It is deliberately **unused today**:
every registered strategy is deterministic, and stating the contract before the first sampler
arrives is cheaper than retrofitting it. A stochastic strategy must **reject `None`** rather than
seed itself.

`tests/test_adr049_profile_contract.py` holds the tripwire: it asserts the seed is declared, that
its default is `None`, and that no registered strategy module has acquired randomness. The last
assertion is designed to **fail** when the first sampler lands — that failure is the prompt to
thread the seed through.

### 4. Scope admitted, and scope withheld

**Admitted:** fitting and sampling a location model in the viewpoint layer, with a declared seed,
is within this layer's responsibilities.

**Withheld:** *m > 1* realisations. No consumer has asked for them. The one request on record
(views-datafactory#533) asks for a **per-cell-month precision flag**, not *m* datasets, and
`Croicu2026` measures that even **m = 1** beats centroid placement in 100% of his simulations. So
the staged path is a single declared seed, which changes nothing downstream. Emitting *m* becomes a
decision when a consumer needs it, and it carries the ADR-050 work in §2.

**Also withheld:** building the sampler. This amendment establishes admissibility, nothing more. No
MSI implementation is authorised by it, and `production_parity` remains what the pipeline invokes.
(**Superseded 2026-11-10** as to the pipeline only — see ADR-053's Amendment of that date. No MSI implementation is authorised by this amendment either way.)

### 5. What measurement showed, so the next decision is cheaper

Building the `kgi_distributed` profile over the full store (**140 s**, 8.6 GB peak RSS, 885,075
events in, **2,414,552 rows out** against `production_parity`'s 372,303 — a 6.5× row increase that
downstream would have to absorb):

| | `production_parity` | `kgi_distributed` |
|---|---:|---:|
| cell 148759, month 504, state-based | 113,395 | **13,866** |
| cell 148759, all history | 274,358 | **39,221** |
| event 463131 | 1 row | 18 rows, total conserved exactly |
| largest state-based cell at month 504 | 113,395 | **41,645** |

§Validation's criterion is met: the cell falls, by 7.0× over all history. **But the last row is the
one to carry forward — the largest cell that month is still 41,645, about 36% of it.** Proportional
distribution reduces the concentration roughly 2.7× and does **not** remove it. A pre-registered
skepticism in the dossier was that a remedy might move the spike rather than remove it; on this
evidence it partly does. That is an argument for continuing to the next rung of the
change-of-support ladder (`Gotway2002`), not for stopping here.

Scale, if a `Croicu2026`-style sampler is ever built: **15,722** dyad-months contain a KGI event and
would need a fitted model; **68,084** KGI events need placing. Only **298 KGI events (0.4%, 7,981
fatalities)** belong to a dyad with no precisely-located events anywhere — so *Deferred* reason (b),
actors visible only in summary events, is a **fallback case, not a blocker**, and §3's existing
uniform fallback already covers it. Reason (a), actor normalisation, is **partly vindicated**:
`dyad_new_id` is always populated, but 122 ids carry more than one name, 75 names carry more than one
id, and **15,020 events (3.4%) change `dyad_new_id` between store versions.** Real, modest, and
largely absorbed by survivorship choosing one version per event.

### 6. A gap in §8 found while measuring

§8 requires that *"every spatially distributed event carries provenance annotation: the original
event ID, the distribution strategy applied, the target polygon identifier, and the number of cells
across which deaths were distributed."*

`proportional` **does** attach all four to each row it emits. **They do not reach the output
parquet** — the written schema has no `_spatial_distributed`, `_spatial_source_pgid`,
`_spatial_polygon_code` or `_spatial_n_cells` column. The ledger counters from §Validation are
present and correct; the per-row annotations are computed and dropped at the write.

So **§8 is only partly implemented.** Recorded here rather than fixed, because it is the same defect
as the one views-datafactory#533 asks us to close — precision information computed and then
discarded at a boundary — and it should be fixed once, deliberately, as that issue's deliverable
rather than incidentally here. This is now the **third** recorded instance of the pattern: the
legacy `GedLoader`'s `is_summary` flag, event precision at cell-month aggregation, and these.

---

## References

- `reports/2026-06-28_ucdp_spatial_distribution_of_low_precision_summary_events.md` — Original investigation report
- `src/datafactory_viewpoint/temporal_distribution.py` — Temporal distribution registry (architectural template)
- ADR-023 — Viewpoint Builder Invariants (temporal distribution decisions)
- ADR-040 — Count Conservation and Hierarchical Reconciliation
- ADR-044 — Source Taxonomy: Reference Infrastructure vs Feature Sources
- UCDP GED Codebook — `where_prec` field definitions

---

## Amendment 2026-11-12 — the measured evidence describes allocated cells, not delivered ones (#547, #556)

**The Decision and both amendments above stand. Nothing here changes what this ADR decided.**
What changes is the status of its numbers. Dated amendment, not a rewrite.

### 1. Which numbers, and what they describe

Every measurement in this ADR was computed by grouping on `priogrid_gid` — the field the
viewpoint writes its chosen cell into. Until 2026-11-12 the event compiler did not read that
field: it re-derived each event's cell from `latitude`/`longitude`, which the allocator leaves
at the source centroid. So the figures describe **what the allocator decided**, not what a
consumer receives.

Concretely, in §Measured outcome:

| reported as | actually |
|---|---|
| cell 148759, month 504: 113,395 → **13,866** | allocated. Delivered was **113,395 → 113,395**. |
| cell 148759, all history: 274,358 → **39,221** | allocated. Delivered was unchanged. |
| event 463131: 1 row → **18 rows** | allocated 18 cells; **delivered 1**. |
| largest state-based cell at month 504: **41,645** | allocated. |

The delivered figures, measured through the consumer entry point
`datafactory_query.load_dataset`, are in `reports/investigation_allocation_delivery/findings.md`.

**The conclusions drawn from these numbers survive**, because every one of them is a statement
about the allocation: that proportional distribution reduces concentration roughly 2.7× and
does not remove it, that the largest cell is still about 36% of its slice, that a remedy can
move a spike rather than remove it. Those remain true of the allocator's output and are now
true of delivered data as well. What was wrong was the implied claim that they had already
*arrived*.

### 2. §Validation's golden criterion was weaker than it read

The criterion — the centroid's share collapses, the allocation matches the weight map cell by
cell, totals conserved — was checked on the allocator's return value. All three held there and
none of them held in delivered data. A criterion stated over a stage's output cannot grade the
pipeline that stage feeds.

### 3. This ADR wrote the diagnosis and missed the instance

Two sentences in the 2026-11-10 amendment describe this failure exactly, and both were applied
one layer too high:

- *"A guard that cannot distinguish distribution from relocation is not a guard for this ADR."*
  Written about a mutation that moved the whole total onto a different single cell. The
  compiler was doing precisely that, to every allocated event, and the guard did not reach it.
- *"A decision with no observer"* — written about the drift between this ADR and the invoked
  configuration. The same mechanism was running one layer down: the decision was observed where
  it was made and nowhere after.

The pattern worth carrying is not that the diagnosis was wrong. It was right, and it was applied
to the scope the author had in view. **A correct diagnosis is scoped to where its author was
looking.**

### 4. What follows for future amendments here

Any figure this ADR reports in future must name the layer it was read at. ADR-045's amendment of
the same date adds the governing rule: a decision a later stage could re-derive must be verified
at the layer the consumer reads. The practical consequence for this ADR is that its validation
criteria belong against the served store, not against the allocator's return value.

## Amendment 2026-12-14: the target unit is the one containing the event's coordinates (ADR-058)

Decided by ADR-058 after #763. It takes effect with the pull request that changes
`_get_polygon_weights`.

**§2 changes.** The target unit of an event with `where_prec` 4 or above is the GAUL admin-1 unit
(4–5) or country (6 and above) whose polygon contains the event's own coordinates. It is no longer
the unit that labels the event's cell. The event is then spread over the cells labelled with that
unit, as before.

**Why.** A cell has one label and a border cell lies in two countries. An event whose coordinates
are in one country and whose cell is labelled with another was spread over the wrong country.
Measured on 2026-12-14: with the labels as served, about 2.0% of recorded deaths land in different
cells than they would under labels that follow ADR-039's rule (an estimate on GED 25.1).

**Unchanged.** §3 (weights from well-located deaths), §4 (composition with the temporal step), §5
(conservation) and the amendments of 2026-11-04 and 2026-11-05.

**One more change follows.** An event whose own unit labels no cell (a province or a country too
small to win one) is not spread; it stays in the cell its coordinates are in. Today such an event
is spread over the unit that labels its cell, which is a neighbour.

## Amendment 2026-12-14 (second): the weights follow the events, not the labels (ADR-058)

Decided by Simon on 2026-12-14 (#767; ADR-058's second amendment of the same date has the
measurement). It changes §3. In the amendment above it replaces the last sentence of **§2 changes**
("The event is then spread over the cells labelled with that unit, as before") and the paragraphs
**Unchanged** and **One more change follows**.

**§3 changes.** A unit's weights are no longer the well-located fatalities in the cells labelled
with it. They are where the well-located fatalities of *its own events* fell.
`build_spatial_weight_map` reads each event's own unit from the two columns the builder attached.
The cell crosswalks are read for one thing only, the uniform fallback of §3 for a unit with no
well-located fatality.

**§2, completed.** The target unit comes from the event's coordinates (the amendment above), and
the cells come from the unit's own events. The label of a cell decides nothing unless the unit has
no well-located fatality at all.

**Consequences for this ADR's own text.**

- A cell receives one share of an event, so an event still counts once in each cell and month it
  reaches. A share of a country-level event counts toward the admin-1 unit of the event's country
  with the most well-located fatalities in the cell.
- An event is left in its own cell only when it lies in no unit, or its unit has neither a
  well-located fatality nor a labelled cell. On the real store 328 imprecise events have all their
  rows in one cell (2,805 before); for most of them that cell holds all of their unit's
  well-located fatalities, and it need not be the event's own cell.
- §4 (composition with the temporal step), §5 (conservation) and the amendments of 2026-11-04 and
  2026-11-05 stand.

## Amendment 2026-12-23: the weights come from the rows the viewpoint emits (#863, #688)

Decided by the maintainer on 2026-12-23: the fix ships before the 24 December FAO delivery.

It changes §3 of this ADR and §3 of ADR-053 (the monthly activity that spreads an event over
months). ADR-053 carries a pointer to this amendment.

**What the code did.** `build_ucdp_v1` built both weight maps (`build_spatial_weight_map` and
`build_temporal_weight_map`) from every row left after the stale-version filter, before
survivorship. Survivorship then kept one row per event id (`dot9_wins`: annual, then .9, then
candidate). So an event carried by the annual release and by three candidate releases counted four
times in the weights. A candidate row with another month or cell than the annual row added weight
to a month or cell where the output shows no such event. That row loses survivorship and never
reaches the output, but it moved where other events' deaths were spread (#688).

**§3 now reads, for both weight maps.** The weights are counted from the rows the viewpoint emits:
the rows that win survivorship (one row per event id) and also pass the output filters of the
profile (`min_priogrid_gid`, `max_type_of_violence`). The filters on which of those rows count
are unchanged: `where_prec` 3 or less for the spatial weights; `where_prec` 2 or less and
`date_prec` 2 or less for the monthly activity. The cascade keys of ADR-053 §3, the distribution
strategies and the uniform fallbacks are unchanged.

**Why.** The weights are meant to describe the events the viewpoint emits. Counted from every
retained row, they moved when rows that never reach the output changed: v1.26.0 re-downloaded
every candidate release in full (#850) and moved about 20,000 country-month deaths in 2018–2025
with no output event changing (#863).

**What it changes.** Published figures move once, in the months and cells of spread events.

- Every event keeps its own best, low and high estimates and stays in its own country, so
  country-year totals do not change.
- Country-month totals can move from 2018 on, the first year with retained candidate releases
  (#863, measured there on the served tables).
- Earlier years can move only between cells and admin-1 units of one country. The spatial weights
  pool all years (ADR-058), so candidate rows of 2018 and later also set the weights of earlier
  imprecise events in the same unit.
- Every output digest changes, even where no figure moves. The weights are now summed in event-id
  order rather than store order, so a floating-point sum can differ in its last bit.

One country, measured on 2026-12-23 on the laptop's copy of the consolidated store (June 2026,
annual release 25.1; months older than the server's data), production profile. Ethiopia,
state-based deaths by month: August 2022 109,409 → 115,211, September 22,351 → 16,280, October
30,339 → 30,620. The "before" figures equal the served v1.25.0 figures quoted on #863. In Ethiopia
on that copy, country-month totals change only from 2021 on, and cell-months change in every year
from 1989, by at most 168 deaths a year before 2020. The size of the change on the server's store
has not been measured.

**What it does not change.** The spatial weights still pool all years (ADR-058). History can
therefore still move when a new release adds or revises events, now only through rows the
viewpoint emits. Freezing the weights at the annual boundary is a separate option on #863 and is
not decided here.

**Where.** `build_ucdp_v1` runs survivorship over the whole table first, then builds both weight
maps from the winners that pass the output filters, then spreads each winner. Tested in `tests/test_weights_from_survivors.py`.
