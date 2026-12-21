# ADR-058: A Recorded Event Belongs to the Country Its Coordinates Lie In; a Cell's Label Says Only Where Most of the Cell Is

**Status:** Accepted
**Date:** 2026-12-14 (accepted 2026-12-14)
**Deciders:** Simon Polichinel von der Maase
**Applies:** ADR-024 (Compilation Invariants), ADR-044 (Source Taxonomy), ADR-048 (Declared Feature Aggregation Types), ADR-054 (Program, Not Library)
**Amends:** ADR-039, ADR-040, ADR-049, ADR-057. **Supersedes:** ADR-055. See *What this does to earlier ADRs*.

---

## Context

### Two questions that the code answers with one table

The pipeline holds one table that gives every half-degree cell a country, an admin-1 unit and a
district (`gaul0_code`, `gaul1_code`, `gaul2_code`; ADR-039). That table is used to answer two
different questions:

1. **Where is this cell?** Used as a published label on every cell, and to paint country-year
   values (V-Dem) onto cells.
2. **Which country does this recorded event belong to?** Used twice. The country-month and
   admin-1-month tables add up cells by their label (ADR-055, ADR-057). And an event that UCDP
   locates only to a province or a country is spread over the cells that carry the label of the
   event's own cell (ADR-049).

A cell has one label. Conflict concentrates in border towns, and a border cell lies in two
countries. So the second question cannot be answered correctly through the first, whatever rule
sets the label.

### What was found on 2026-12-14

**The label does not follow its own rule (#763).** FAO's integrator reported Burundi with 5
cells in our delivery and 11 in the source they compared it with. ADR-039 states the rule as the country
covering most of the cell. The code gives each cell to the single largest district and inherits the
country from it. Measured against GAUL 2024: 288 cells carry a different country than the one
covering most of the cell (286 of the 64,742 delivered), and 771 more carry the wrong admin-1 unit
inside the right country. Romania has 93 delivered cells where the rule gives 117, Croatia 27 where
it gives 42, Burundi 5 where it gives 10.

**Correcting the label alone makes the country totals worse.** One cell on the Rwanda–Burundi
border is 50.6% Burundi and 49.4% Rwanda by area. It holds 192,690 deaths in events UCDP records as
Rwanda, 190,770 of them from 1994. Under the documented rule that cell is Burundi's, and so is its
neighbour. A label correction alone would move the 194,868 Rwandan deaths in the two cells into
Burundi's row.

**The country totals are already wrong, at any border, under either rule.** Measured on UCDP GED
25.1 (384,918 events, 3,949,495 deaths, 1989–2024), comparing the country of the cell's label with
the country UCDP's own coders recorded for each event:

| | Events in a cell labelled with another country | Deaths |
|---|---|---|
| Labels as served today | 9.1% | 10.7% |
| Labels corrected to the documented rule | about the same share of events | 16.5–18.5% of well-located deaths (the Rwanda cell) |
| **Each event located by its own coordinates** | **3.0%** | **5.6%** |

What the served country table says today, against the same events counted by their own
coordinates (deaths, 1989–2024):

| Country | By cell label (served today) | By the event's own coordinates |
|---|---|---|
| United States of America | 24,861 | 3,016 |
| Mexico | 119,244 | 141,037 |
| Israel | 44,350 | 2,566 |
| Palestine | 17,810 | 55,616 |
| Democratic Republic of the Congo | 176,367 | 139,359 |
| Rwanda | 772,597 | 794,080 |
| Burundi | 29,719 | 50,934 |

In all, 24,799 events (6.4%) and 212,086 deaths (5.4%) sit under a different country by label than
by their own coordinates. For ACLED (2,047,347 events) the country of the cell's label differs from
ACLED's own country for 7.2% of events; by the event's coordinates it is 1.0%.

**What remains when events are located by their coordinates is not misplacement.** It is states
that changed and units that GAUL codes separately: Sudan and South Sudan before 2011 (868 events),
Yugoslavia's successor states (616), Indonesia and Timor-Leste (297), Ethiopia and Eritrea (71),
Jammu and Kashmir, Palestine, Hong Kong, Western Sahara. GAUL 2024 draws today's borders; UCDP
records the state at the time.

**Cell values are affected too, through the spreading.** UCDP locates 51,686 events with deaths
only to a province or a country (1,187,006 deaths). ADR-049 spreads each over the cells that share
the label of the event's own cell. With corrected labels about 79,000 deaths (2.0%) land in
different cells (an estimate: exact shares, no whole-number rounding).

### Why nothing here caught it

ADR-040 (*Deferred Alternatives*, Alternative A) considered assigning events to countries by their
own coordinates and deferred it, because the country table was "always derived from" the grid. Its
conservation checks then proved that the country table equals the sum of its cells, which it does.
No check compared a country total with anything outside the pipeline. ADR-039's amendment of
2026-12-07 described the label behaviour and said "How often this happens has not been measured".

---

## Decision

**1. Two facts, kept apart.**

- **A cell's label** says which country covers most of the cell's area, which admin-1 unit covers
  most of it inside that country, and which district covers most of it inside that unit. Area is
  ground area, not square degrees. It is a statement about geography and is used for nothing else
  than describing the cell and painting cell values that are defined per country (V-Dem).
- **An event's units** are the GAUL country and admin-1 unit whose polygon contains the event's own
  coordinates. They are computed once per event, from the same GAUL release and the same supplement
  (ADR-043) as the labels.

**2. Events outside every polygon.** An event whose coordinates lie in no polygon takes the nearest
unit within 0.25 degrees (half a cell). Beyond that it has no unit. It stays in the grid and is
counted, by source, as an event without a country. On GED 25.1 that is 46 events with 353 deaths,
37 of them coded by UCDP as international (`where_prec` 7); 571 events with 6,707 deaths take the
nearest unit.

**3. Spreading uses the event's own unit.** A UCDP event located only to a province (`where_prec`
4–5) or a country (6 and above) is spread over the cells labelled with *the event's own* admin-1
unit or country. The weights are unchanged (ADR-049 §3).

**4. The country and admin-1 tables count events, not cells, for event sources.** In
`country_month.csv` and `admin1_month.parquet`, every feature of an event source (UCDP, ACLED) is
the sum over events by the event's own unit. A share of a spread country-level event counts for the
admin-1 unit of the cell it lands in, which lies in the event's country by clause 3. Features of
other sources (population, built-up area, V-Dem, SHDI) are unchanged: they are derived from cells
as ADR-048 and ADR-057 say.

**5. Countries are GAUL 2024 units for all of history.** An event of 2005 in what is now South
Sudan counts for South Sudan. This is what the tables do today; it is now stated.

**6. Order of release.** Clauses 2–4 are released first or together with the label correction of
clause 1. The label correction is never released alone, and not before every consumer that sums
recorded deaths by cell label has been told, with numbers, what changes for it.

**7. Each rule gets one check that does not share its mechanism, run in the monthly pipeline.**

- Labels: `verify_gaul_assignment.py` recomputes each cell's country and admin-1 unit from GAUL's
  level-1 file, where production reads level 2. Any difference fails the run, except a cell where
  the table holds the runner-up and the two files put the units within one part in ten thousand
  of the cell of each other.
- Event units: the same recomputation from the level-1 file, for each event's point.
- Country totals: the share of events whose unit differs from the source's own country field is
  computed every run. The run fails above a declared bound that separates this rule (3.0% for UCDP,
  1.0% for ACLED, measured) from the cell-label rule (9.1% and 7.2%).
- Every test of a rule in this ADR includes a case where the right rule and the nearest wrong one
  give different answers: a cell that is 40% one district of country A and 30% + 30% two districts
  of country B; an event in Rwanda inside a cell labelled Burundi.

**In scope:** the label rule; the event's units; their two uses; the checks. **Out of scope:** how
a consumer sums cell *forecasts* to countries (a forecast has no coordinates finer than its cell);
the per-country totals of population and built-up area, which are still cell sums and have the same
border-cell limit; time-varying states.

---

## Rationale

- **The question "which country" has a direct answer for an event.** It has coordinates. Routing
  the answer through a 55-kilometre cell throws that information away and then needs a rule to
  guess it back.
- **It makes the label rule safe to get right.** With events counted by their own coordinates, no
  recorded total depends on which side a border cell falls. The label can then be what ADR-039 says
  it is, and what FAO checks it against.
- **It is measured, not argued.** Disagreement with UCDP's own coders falls from 9.1% to 3.0% of
  events, and the remainder is named above.
- **GAUL stays the one country list (ADR-044).** The event is located in the same polygons the
  cells are. No second mapping is introduced.

---

## Considered Alternatives

### Alternative 1: correct the label and change nothing else

The plan as first written on 2026-12-14. **Rejected:** it moves about 195,000 Rwandan deaths to
Burundi and leaves 24,861 deaths under the United States.

### Alternative 2: use the source's own country code

Group events by UCDP's `country_id` and ACLED's country. **Rejected as the rule, kept as the
outside check (clause 7).** UCDP codes Gleditsch–Ward states at the time of the event; ACLED uses
its own list; the tables are keyed by GAUL units, which FAO uses. It would need two hand-kept
crosswalks and would put events in Gaza under Israel in a table whose other columns have a row for
Palestine. As a check it is ideal: it is made by different people with a different method.

### Alternative 3: leave the labels as they are

**Rejected.** 286 delivered cells contradict the documented rule, a partner has measured it, and
the country totals above are wrong either way.

### Alternative 4: leave imprecise events out of the cells

It would remove the label's influence on cell values. **Rejected here:** it reverses ADR-049 and
ADR-053, which were decided on measurements of their own, and it is not needed to fix attribution.

### Alternative 5: label a border cell by where its recorded events are

**Rejected.** The label would then depend on the data it is used to organise, and would change
when a war does.

---

## Consequences

### Positive

- Country and admin-1 totals of recorded events agree with the sources' own coding to within named
  historical cases.
- A country too small to win a cell gets its own events: The Gambia has recorded deaths and no row
  today. Bhutan and the Maldives have rows today that show none of their recorded deaths.
- The label rule and the code agree, and a check that fails on today's tables guards it.
- One fewer hidden dependency: a cell value no longer changes because a neighbouring cell's label
  did, except through the declared spreading rule.

### Negative

- **The country table is no longer the sum of its cells for event features.** ADR-040's
  grid-to-unit reconciliation is replaced, for those features, by an event count: every event is in
  exactly one country row or in the count of events without a country.
- **A second path from events to tables**, beside the path through the grid. ADR-040 deferred the
  idea for this reason. The cost is one more artifact per event source and its place in the
  content-addressed skip (ADR-041).
- **A unit with events and no cell has a row with empty cell-derived columns** (population and the
  rest). Readers must expect missing values there.
- **Consumers that sum cells by label get label totals, not these totals.** For recorded history
  they should read the tables. After the label correction their label sums change at every
  corrected border cell.
- **Forecast totals and recorded totals for a country are then built differently** wherever a
  consumer sums cell forecasts by label. This ADR does not solve that (see *Open Questions*).
- **Published numbers change.** Country totals for most countries with a land border; cell values
  of spread events; the three GAUL codes of about 1,060 cells; V-Dem values of the cells that
  change country. `contract_version` goes to 1.2.0.
- The GAUL polygons are loaded once more per run (one to two minutes) to locate about 2.4 million
  events.

---

## What this does to earlier ADRs

| ADR | What changes | Status after |
|---|---|---|
| **ADR-055** (country table adds up land cells with a country) | Its decision is that the table sums cells. ADR-057 already moved its cell set; this ADR moves its event features off cells altogether. Nothing of its decision is left standing on its own. | **Superseded** by ADR-057 (cell set) and ADR-058 (event features). Kept, not deleted. |
| **ADR-039** (area-majority assignment) | The rule becomes: country by summed ground area, then admin-1 within it, then district. Its amendment of 2026-12-07 ("every level comes from one admin-2 join") describes behaviour that ends. | Accepted, with a dated amendment |
| **ADR-040** (count conservation, hierarchical reconciliation) | *Deferred Alternative A* (event-level country assignment) is adopted. The section *Grid-to-administrative-unit reconciliation* no longer holds for event features. Invariant 1 gains the event count of clause 4. Invariant 2 still holds inside the tables. | Accepted, with a dated amendment |
| **ADR-049** (spatial distribution of imprecise events) | §2: the target unit is the one containing the event's coordinates, not the one labelling its cell. §3 and the rest stand. | Accepted, with a dated amendment |
| **ADR-057** (declared cell sets) | The cell sets of `country_month` and `admin1_month` apply to cell-derived features only. "Every level comes from the admin-2 join" changes with ADR-039. | Accepted, with a dated amendment |
| ADR-044 (source taxonomy) | None. Events are located in GAUL, as it requires. | Unchanged |
| ADR-024, ADR-048, ADR-052, ADR-053 | None. Cells still receive events by UCDP's own cell id; aggregation types and bounds are untouched. | Unchanged |
| ADR-025 (static grid features) | Already out of date on how the codes are made (#664). Not made worse or better here. | Unchanged; #664 stays open |

Each of these carries a dated amendment or a status line of 2026-12-14 that points here.

---

## Implementation Notes

In the order of clause 6. Each step is one issue and one pull request.

1. **Locate events.** One function gives an event its GAUL country and admin-1 codes from its
   coordinates, reusing the polygon loading of `generate_area_majority_gaul.py`. The UCDP and ACLED
   viewpoint builders (`build_ucdp_v1`, the ACLED builder) write the two codes on every row. Rows
   already carry `latitude` and `longitude` through spreading.
2. **Spread by the event's unit.** `_get_polygon_weights` reads the event's own codes where it now
   looks up the event's cell in the crosswalk.
3. **Tables from events.** The compile step writes, beside each event source's grid, the
   country-month and admin-1-month sums of its features by the events' codes, under the same
   feature definitions the grid uses. Assembly applies the same month bounds as it applies to the
   grid (ADR-052). `sum_unit_tables` in `export_reference_data.py` takes event features from there
   and everything else from cells. `check_admin1_nests` keeps holding the two tables together.
4. **Correct the labels.** `_compute_cell_polygon_map` ranks by country, then admin-1, then
   district, in an equal-area projection. `area_majority_join`, the twin the pipeline never calls,
   is deleted with its tests, and so is the test that accepted any count of changed cells between
   100 and 2,000.
5. **Checks into `refresh_pipeline.sh`** as clause 7 says, each failing the run.
6. **Documents and contract.** The amendments above; the sentences that state the old rule in the
   consumer guide, the GAUL source card and the generated index; `CONTRACT_VERSION` 1.2.0.

Already on the branch `fix/763-country-by-summed-area`: `verify_gaul_assignment.py`. On today's
tables it reports 288 and 771 and fails, as it must.

---

## Validation & Monitoring

- `verify_gaul_assignment.py` fails on today's tables and passes on the corrected ones; its
  built-in drill fails if the summed-area rule is replaced by the single-largest-unit rule.
- After release, read over HTTP: Burundi 10 delivered cells, Romania 117, Croatia 42, 64,742 in
  all. In `country_month.csv`, 1989–2024 on the 25.1 events: United States about 3,000 deaths,
  Mexico about 141,000, Rwanda about 794,000, Burundi about 51,000; The Gambia has a row.
- World totals of every event feature are equal in the grid and in the tables, up to the events
  without a country, whose count is reported.
- The exact number of deaths that change cell under clause 3 and the label correction is measured
  by running the UCDP viewpoint both ways, and replaces the estimate of 79,000.

---

## Open Questions

- **Forecasts.** A consumer that sums cell forecasts to countries by label will put a forecast for
  a Mexican border town under the United States. Serving each cell's area share per country would
  let consumers split border cells. Not decided here; it needs a consumer that asks for it.
- **Population and built-up area per country** are cell sums by label and share the border-cell
  limit. Not measured.
- **States that changed.** Whether any consumer needs Sudan before 2011 as one unit. None has
  asked.
- **The bound of clause 7** is set in the implementing pull request, from the measured shares.
- **SHDI** is joined to cells by cell centre, not by area. Whether its cells disagree with the
  labels is one of the measurements planned on #763.

---

## References

- #763.
- #592 (our country comes from coordinates, not from the source's country field), which this ADR
  answers.
- ADR-039, ADR-040, ADR-043, ADR-044, ADR-048, ADR-049, ADR-055, ADR-057.
- Measurements of 2026-12-14 are recorded on #763.

## Amendment 2026-12-14: four corrections from planning the implementation

Made the day the ADR was accepted, after the code was mapped and the plan reviewed (#775). The
seven clauses stand. Items 1, 2 and 4 correct or sharpen the text; item 3 and the last paragraph
settle details the clauses left open.

1. **Rows, not events.** *Consequences* says every event is in exactly one country row. A spread or
   temporally split event has several rows, and the `count` features count rows, in the tables as
   in the grid. The accounting is per row: every row is in exactly one country row, or among the
   rows without a country.
2. **Where the pieces live.** *Implementation Notes* put the location function in the viewpoint
   builders and carried the tables through assembly. Instead: a script computes a lookup table from
   coordinates to units, as the cell labels are computed, and the builders read it, so no boundary
   file is read inside the installed packages. The compile step writes the tables and the reference
   export reads them directly, checks that they belong to the store it is exporting, and applies
   the store's published month bounds.
3. **A unit too small to have a cell.** An imprecise event whose own admin-1 unit or country labels
   no cell is not spread. It stays in the cell its coordinates are in. Today it is spread over a
   neighbouring unit.
4. **Old provinces.** UCDP codes an event in a province that has since changed at the seat of the
   old province, with the borders of the time. Its admin-1 unit here is the GAUL 2024 unit
   containing that point. This is the admin-1 form of clause 5 and is not checked against any
   outside source.

Also settled in planning: an event without coordinates has no unit; a point exactly on a shared
boundary goes to the lower code; the two columns on every row are named `unit_gaul0_code` and
`unit_gaul1_code`, because for a share of a spread country-level event the admin-1 code is the unit
the share counts toward, not the event's own.

## Amendment 2026-12-14 (second): an imprecise event is spread like its own unit's located deaths

Decided by Simon on 2026-12-14, after clause 3 was built as written and measured (#767). It amends
clause 3, and the last sentence of clause 4.

**What clause 3 said.** An imprecise event is spread over the cells *labelled* with its own unit,
with the weights of ADR-049 §3 unchanged. Those weights were keyed by label too: a unit's weights
were the precisely located deaths in the cells labelled with it.

**What the measurement showed.** UCDP records 355 events with 22,338 deaths to the Gaza Strip as a
whole (`where_prec` 4). One cell is labelled Gaza Strip, so all of them went to that cell. The
precisely located deaths of events in the Gaza Strip lie in three cells: 23,493 in a cell labelled
Israel, 20,828 in the labelled cell, 1,046 in a third. In general, 19.6% of precisely located
deaths (577,411 of 2,939,313) lie in a cell labelled with another admin-1 unit than their own, and
141 admin-1 units have precisely located deaths (208,738) and no labelled cell. Clause 3 took the
unit from the event and then handed the answer back to the labels.

**Clause 3 now reads.** A UCDP event located only to a province (`where_prec` 4–5) or a country (6
and above) is spread like the precisely located deaths of its own unit: over the cells those
deaths fell in, in proportion to them. A cell receives one share of an event. The label of a cell
takes no part. Only a unit with no precisely located death at all falls back to the cells labelled
with it, spread evenly; a unit with neither stays in the event's own cell.

**Clause 4, last sentence, now reads.** A share of a spread country-level event counts for the
admin-1 unit of the event's country that has the most precisely located deaths in the cell it
lands in (the lower code on a tie). In the fallback it counts for the unit that labels the cell.
Either way that unit lies in the event's country.

**One share per cell, and why.** The `count` features count rows: an event counts once in each
cell and month it reaches. Splitting a country-level share between the admin-1 units of a cell
would have counted the event several times in one cell. It is not split. The grid's event counts
keep their meaning; their totals rise because spread events now reach more cells (state-based:
2,061,758 → 2,370,635 rows).

**Measured on the real store** (415,991 events, 4,258,880 deaths, the production profile), against
today's viewpoint:

- Every event keeps its own best, low and high estimates.
- No event has two rows in one cell and month.
- The Gaza-wide deaths are split 11,450 / 10,408 / 480 over the three cells.
- Following each event, 262,660 deaths (6.2%) land in a different cell-month than today, from
  26,358 events. The cell-month totals change by 249,743 deaths (5.9%).
- 328 imprecise events have all their rows in one cell; today 2,805 do.
- 5.6% of imprecise deaths land in a cell labelled with another country than the event's own.
  For precisely located deaths that share is 6.3%; under today's rule it is 3.5% for imprecise
  ones. The imprecise deaths now sit at borders about as often as the located ones do.
- No admin-1 code appears under two countries, and no event has rows in two countries.

This replaces the estimate of 79,000 deaths in *Context*, which was for corrected labels under the
old weights. Item 3 of the first amendment narrows accordingly: an event stays in its own cell
only when its unit has no precisely located death and no labelled cell.

## Amendment 2026-12-14 (third): the reader gives the same country totals

Decided by Simon on 2026-12-14 (#785), after every consumer answered how it gets country totals.

**What was found.** No consumer reads the served country table. The country-level models get their
country totals from this repository's own reader, `load_dataset(..., output_format="country_month")`,
which added up grid cells by their `gaul0_code` label. Clause 4 corrected the served tables and left
that reader as it was. After the label correction of clause 6 it would have shown 194,868 Rwandan
deaths of 1994 under Burundi.

**Clause 4 gains a sentence.** The reader's `country_month` output gives the same event totals as
the served country table. For a store of `contract_version` 1.2.0 or later it takes the event
columns from the table served beside the store, after checking that the store's `contract_version`,
`build_commit` and `source_digest` (the digest of its data) are the ones the table's `index.json`
names. It returns event counts or fails. Only three things make a store an older one, which gets
label sums and a warning: a directory of npy files, metadata that was read and holds no contract
version, and a version below 1.2.0. A store whose metadata cannot be read is not an older store.

**What stays.**

- The rows of the reader's output are the countries with a cell in the requested region. A country
  with events and no cell is in the served table only.
- A regional request does not cut a country's event total: the country keeps every event that lies
  in it. Features of cell sources are still summed over the region's cells. For a region made of
  cells this mixes two populations in one row: `africa_me_legacy` holds 9 of Afghanistan's 252
  cells, and Afghanistan's row there has all of its events (113,850 state-based deaths from 2018,
  where those 9 cells hold 200). 31 countries are cut by that region; `land_gaul`, the
  macro-regions and a country by name cut none.
- While the monthly run is publishing, the store is swapped some minutes before its reference set.
  In that window the reader fails, because the digests differ.

**What this cannot reach.** The fix is in the reader, so it reaches an environment only when that
environment installs the release that carries it. An environment built earlier keeps adding up
cells by label, and nothing in the store stops it. The consumers' requirement files decide that;
the release notice says so. A consumer that adds up cells by label in its own code is not reached
either.

**ADR-054.** That decision froze this distribution and says its consumer-facing surface gains
nothing new. This change does add to it: one keyword, `reference_dir`, and three small reads beside
the store. It is made anyway because the frozen reader returned a wrong number to every country
model, and it moves the reader toward what ADR-054 wants: the numbers come from what is served,
not from logic in the installed package.


## Amendment 2026-12-21: every GAUL unit has rows

Decided by the maintainer on 2026-12-21 for the FAO delivery (#841, #844).

**What clause 4 said.** The two tables count events by the event's own unit. A unit with events
and no cell has a row. It did not say what happens to a unit with neither. In the build it had
no row: 139 of GAUL 2024's 3,110 admin-1 units (build v1.24.1). All 272 countries had rows, but
only because each has a cell.

**Clause 4 now also says.** `country_month.csv` and `admin1_month.parquet` have a row for every
month and every country and admin-1 unit in GAUL 2024's own list (the L1 attribute table, read
by `read_gaul_admin1_units`), together with the units of the cells and of the events (the four
Azores supplement codes of ADR-043). A unit without an event has zeros in the event columns: no
event lies in it. A unit without a cell has empty cell-derived columns (population and the
rest), as a unit with events and no cell has today. `gaul0_countries.csv` and
`gaul1_admin1.csv` name every one of them.

**Why the factory, not a consumer.** The factory already reads GAUL's full list. A consumer that
filled the gaps would need its own copy of the list: the same knowledge in two places, and a
consumer that must know the producer's geography. Absent rows were also ambiguous: an absent unit
could mean zero, unknown, or not a GAUL unit. A present row with zeros means one thing.

**What is checked.** Before anything is published, the build checks that the set of admin-1 units
in the table equals GAUL's list plus the supplement codes, and the same for countries, and the
nesting check (ADR-057) runs over that full set.

**What this does not change.** No column changes. Zeros after a source's last valid month are
still unobserved, not observed zeros (`last_valid_month_ids`). The per-cell labels, the spreading
of imprecise events (#842) and the forecast side are unchanged. The installed reader's
`country_month` output still has a row only for countries with a cell in the requested region.

**Contract.** `contract_version` 1.5.0: the set of rows of the two tables is re-meant (it is now
"every GAUL unit"), and their name tables gain entries. Nothing in the store changes.

**Cost.** About 139 × (number of months) more rows in `admin1_month.parquet`; more units with
empty cell-derived columns, which readers must already expect.
