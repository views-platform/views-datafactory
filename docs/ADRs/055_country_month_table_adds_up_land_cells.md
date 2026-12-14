# ADR-055: The Served Country-Month Table Adds Up Land Cells With a Country

**Status:** Superseded by ADR-057 and ADR-058
**Date:** 2026-12-01
**Deciders:** Simon Polichinel von der Maase
**Superseded:** 2026-12-14 — the cell set moved to [ADR-057](057_declared_cell_sets.md) on 2026-12-07, and the features of event sources are counted from events, not cells, under [ADR-058](058_events_belong_to_the_country_of_their_coordinates.md). What this ADR measured stays valid as a record of the table on 2026-12-01.
**Applies:** ADR-048 (Declared Feature Aggregation Types), ADR-054 (Program, Not Library)

> **Amended 2026-12-01** — see the *Amendment* section at the end. The "under 1%" figures below
> are shares of the world total, not of each country's total; per country the gap can be large,
> and 53 country codes have no cell in the table. The decision stands, as an open question (#699).
>
> **Amended 2026-12-07 by ADR-057** — see the second *Amendment* at the end. The cell set is now a
> declared setting, and its value is every cell GAUL gives a country (`gaul_coded`), not `land_gaul`.
> The extra cells are mostly Antarctica and Greenland, not coastal sea cells as *Context* says.

---

## Context

ADR-054, as amended on 2026-12-01, requires the producer to serve a country-month table, so that a
consumer with nothing installed can get country totals without summing cells itself (epic #673,
story #679). Today a consumer gets country-month totals only through our installed reader:
`load_dataset(region=..., output_format="country_month")`, which calls `grid_to_country_month`
and passes it the cells of the requested region.

The totals therefore depend on which region the consumer asks for. Model configurations request
three: `land`, `land_gaul` and, in one case, `global`.

**Measured on the served store on 2026-12-01** (read-only, over HTTP, three sampled years; the
full table is on #679):

- 30,836 cells outside the `land` region carry a country's `gaul0_code`. They are mostly sea cells
  along coasts. `global` counts them in their country's total; `land` and `land_gaul` do not.
- Those cells are not empty. In the most recent sampled year, every extensive feature is non-zero
  there. As a share of the country totals over all coded cells: `acled_riots` 0.93%,
  `acled_strategic` 0.78%, `acled_protests` 0.51%, `acled_count` 0.38%, `ged_sb_count` 0.29%,
  `ghspop_pop_count` about 0.15%.

**Checked on the tracked region definitions on 2026-12-01:** `land` holds 64,818 cells and
`land_gaul` 64,742. `land_gaul` is `land` without the 76 land cells that no country polygon covers
(GAUL code −1). Those 76 cells cannot enter a country table under any definition.

So one served table cannot equal all three of today's answers. A definition has to be chosen.

---

## Decision

**The served country-month table sums, for each country and month, the cells of the served
`land_gaul` region file: every land cell that carries a country code, and no other cell.**

- In scope: the cell set of the served country-month table, and the rule that it stays identical
  to the cell set of the served `land_gaul` region file.
- Out of scope: which features the table carries and how each is aggregated (ADR-048 decides that:
  extensive features are summed, intensive and static features are not); the file format and name
  (story #679); whether sea cells should carry a country code at all in the grid.

---

## Rationale

- It is the answer almost every model configuration gets today. The `land` and `land_gaul`
  requests both produce these totals, because the 76 cells without a country fall out of any
  country grouping.
- It matches the served region files of story #669, so a consumer who filters the region file by
  country and sums the store gets the same number as the table. One definition, served twice,
  instead of two that disagree.
- What it leaves out is small. The cells it drops are coastal cells that are mostly sea; they hold
  under 1% of every country total measured above. — **Corrected by the Amendment of 2026-12-01
  below:** under 1% of the world total; per country it can be most of the total.

---

## Considered Alternatives

### Alternative 2: every cell with a country code (`global`)
- **Pros:** the one `global` configuration keeps its numbers.
- **Cons:** every `land` and `land_gaul` configuration would see its totals rise by the shares
  above; the table would disagree with the served region files.
- **Reason for rejection:** it changes the numbers of the many to preserve the numbers of the one.

### Alternative 3: two tables, one per definition
- **Pros:** every configuration keeps its numbers.
- **Cons:** a second file to produce, test and document, and a choice every reader has to get
  right. Two tables that differ by under 1% invite the wrong one being used without anyone noticing.
- **Reason for rejection:** it moves a decision we can make once onto every consumer, permanently.
- **Revisit if:** a consumer shows that its model needs coastal sea cells in a country's total.

---

## Consequences

### Positive
- One country-month definition across the table, the region files and the existing `land` and
  `land_gaul` requests.
- A consumer can reproduce any table row from the store and one region file.

### Negative
- The one configuration that requests `global` country-month data will see its country totals
  fall by up to the shares above (largest for ACLED riots, about 0.9% in the most recent year)
  once it reads the served table instead of calling our reader. Its owner must be told before it
  moves. — **Corrected by the Amendment of 2026-12-01 below:** those are world shares; for single
  countries the fall can be most of the total, and 53 country codes disappear.
- Coastal events that the grid places in a sea cell do not appear in any country's total in the
  served table. They remain in the cell-level store.

---

## Implementation Notes

- Story #679 writes the table with `grid_to_country_month`, passing the `land_gaul` cell set as
  `land_pgids`, from the same tracked definitions `export_reference_data.py` serves.
- Story #679 must include a test that fails if the table's cell set and the served `land_gaul`
  region file's cell set ever differ.
- The served `index.json` and the consumer guide state the definition in one sentence.

---

## Validation & Monitoring

- The test above holds on every run.
- After the first production run that serves the table, one country-month row recomputed from the
  store and the `land_gaul` region file equals the served row.

---

## Open Questions

- Should sea cells carry a country code in the grid at all? Not decided here; it does not affect
  this table.

---

## References

- #679 — story 8 of epic #673; the measurement and the three options.
- #669 — region files carry the country code.
- #673 — epic: ADR-054, part 1.
- ADR-054 — Amendment 2026-12-01, "readers live at the edge".

---

## Amendment 2026-12-01: the gap per country, and the choice held open

**Why.** The shares in *Context* were measured over all countries together. Measured per country
on the served store (2025 data, over HTTP; story #679), the cells outside `land_gaul` are not small
for every country.

**Measured on 2026-12-01:**

- 53 of the 255 country codes in the grid have no `land_gaul` cell, so they have no row in the
  table. Most are overseas territories and small islands: Puerto Rico, Réunion, Guadeloupe,
  Mayotte, French Polynesia, New Caledonia and others. Together they hold about 7.0 million people
  and 745 ACLED events in 2025, and no UCDP events.
- For some countries that are in the table, most of a feature lies outside `land_gaul`. The share
  of 2025 ACLED events outside it was 100% for Greenland, 94% for Martinique, 93% for Viet Nam and
  93% for French Guiana. For population, 14 countries lose more than 5% and 8 more than 20%.
- For UCDP the largest share outside `land_gaul` is 3% (the Philippines).

Part of this may come from how the `land` region is built rather than from this decision (#698).

**What changes.**

- The decision stands: the table sums the `land_gaul` cells. It is still the number the `land` and
  `land_gaul` requests return today.
- The *Rationale* claim that what the table leaves out is small holds for the world total and for
  UCDP, not for every country and feature.
- The second *Negative* consequence is extended: places and events whose cells are not in
  `land_gaul` are absent from the table, not only coastal sea cells.
- The served `index.json` states the per-country gap instead of a single percentage.
- The choice is held open until the table has been used. #699 tracks the question and what would
  close it: feedback from at least one consumer, then a further amendment that keeps, switches or
  adds a definition. Once consumers read the table, a change of definition should add a file rather
  than change this one, so nobody's numbers change under them.

## Amendment 2026-12-07: the cell set becomes a declared setting, and its value changes

Recorded by ADR-057 (epic #720, story #721). Decided by the operator on 2026-12-07; #699 closes with this.

**What changes.**

- The country table's cell set is no longer fixed in code. It is the key `country_month` in
  `region_definitions/regions.toml` (ADR-057).
- Its value is `gaul_coded`, every cell whose `gaul0_code` is not −1, instead of `land_gaul`.
  The 53 territories with no `land` cell, Puerto Rico and Réunion among them, gain rows. Partly cut
  countries such as Indonesia gain their island cells.

**A correction to *Context*.** The 30,836 cells outside `land` that carry a country code are not
"mostly sea cells along coasts". Measured on 2026-12-07: Antarctica holds 25,444 and Greenland 3,036.
The rest are territories and the island cells of countries otherwise present. They are outside
`land` because PRIO-GRID takes land from CShapes, which holds independent states only (#668).

**This adopts Alternative 2, and its reason for rejection no longer holds.** Alternative 2,
every cell with a country code, was rejected because "it changes the numbers of the many to preserve
the numbers of the one". No consumer reads the served table yet: views-models still reads country
totals through the package (views-models#792), and its 21 land-only country models will see the
difference in the parity check it plans (views-models#796). So nobody's served numbers change under
them. The first amendment said that a change made once consumers read the table should add a file;
made before that, the one table can change. It is announced through `contract_version` 1.1.0.

The trigger was a views-models country model, `shining_codex`, that reads every coded cell (#719),
and the finding that the cells `land_gaul` leaves out hold 53 territories and 9.6 million people.
ADR-057's test, that each served region equals its declared definition, replaces this ADR's test
that the table's cells equal the `land_gaul` region file.

## Amendment 2026-12-07 (second): the producer sums the table itself

Recorded by story 2 of epic #720 (#722). It changes how the table is computed, not which cells or
features it contains.

*Implementation Notes* above say the table is written with `grid_to_country_month` and its
`land_pgids`. That function is in the frozen consumer package, which ADR-054 §5 deletes. The table is
now written with `sum_by_unit` in `datafactory_compilation`. Its output on the served cell set is
identical: a test shows identical frames on grids whose cells all carry a positive code, and the
synthetic pipeline's table still equals what the installed reader returns.

Its rules differ from the consumer function's where that function is unsafe for the tables that
follow:
- A negative code other than −1 is a unit (the Azores, ADR-043). The consumer function drops every
  code ≤ 0.
- A declared cell whose code is −1, a missing count, or a code that is not a whole number is
  **refused**. The consumer function drops the first with a warning. Refusing means every value
  inside the declared cells is in exactly one row, so ADR-040's conservation holds by construction;
  a test checks it.
- Months are the store's `month_id`, and `check_month_ids_on_views_scale` refuses a store whose
  `month_id` is not its time axis on the VIEWS scale.
