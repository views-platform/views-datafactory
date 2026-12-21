# ADR-057: Which Cells a Region or an Aggregate Table Contains Is a Declared Setting

**Status:** Accepted
**Date:** 2026-12-07
**Deciders:** Simon Polichinel von der Maase
**Applies:** ADR-025 (Static Grid Features), ADR-039 (Area-Majority GAUL Assignment), ADR-054 (Program, Not Library)
**Amends:** ADR-055: the country-month table's cell set becomes this setting, and its value changes.

---

## Context

The served reference set gives consumers named sets of grid cells, the regions `land`, `land_gaul`
and the two Africa/Middle East sets. It also gives tables that add cells up, today
`country_month.csv`, with an admin-1 table to follow (epic #720). Which cells each of these contains
is currently decided in two places:

- **Tracked cell lists** in `region_definitions/*.json`, plus a hard-coded tuple of served region
  names in `export_reference_data.py` (`SERVED_REGIONS`, `REGIONS_WITH_COUNTRY`).
- **A constant in code** for the country table. ADR-055 fixed it to the cells of `land_gaul`.

views-models is moving to an adapter that only translates (#719; views-models#792). Every level and
total a model needs must therefore be served here, and the definitions behind them must be stated
where a consumer can read them.

**Why the current country table is incomplete.** Measured on the served store on 2026-12-07:

- 95,578 cells carry a GAUL country code. 30,836 of them lie outside `land`, and they hold
  9.6 million people.
- 53 GAUL units have no `land` cell at all, with 7.0 million people: Puerto Rico, Réunion,
  Guadeloupe, Mayotte, French Polynesia and others.
- Of the 30,836, Antarctica holds 25,444 and Greenland 3,036. The rest are territories and island
  cells of countries that are otherwise present, such as Indonesia (165 cells) and Viet Nam (90).

The cause is not GAUL, which codes these places correctly. It is our `land` region: PRIO-GRID's
`landarea`, which PRIO-GRID takes from CShapes, a dataset of independent states only. The PRIO-GRID
codebook says so: "we exclude Antarctica, Greenland, and several smaller island states" (#668). The
country table adds up `land_gaul`, which is `land` cells that carry a country code, so places that
are not states drop out.

**The two base sets are not nested.** 30,836 coded cells lie outside `land`, as above, and 76
PRIO-GRID land cells have no GAUL code (64,818 against 64,742). So neither set is a subset of the
other. Another country coding, if one is ever requested, may well not nest with either.

**The operator's requirement (2026-12-07).** The definition of these cell sets must not be
hard-coded deep in the code. It must be a setting, recorded in an ADR together with where its key
lives. It must stay simple today without locking us in, because another country coding may be
requested and a region may then need to be a union of codings.

---

## Decision

**Every served region, and the cell set every served aggregate table adds up, is declared in one
tracked file, `region_definitions/regions.toml`. The code reads that file and contains no cell set
as a literal.**

### The file

- **Base sets.** Named sources of cells, each with one stated origin:
  - `priogrid_land`: PRIO-GRID's `landarea` cells, as tracked in `region_definitions/land_pgids.json`
    (64,818 cells).
  - `gaul_coded`: every cell whose `gaul0_code` is not −1, read from the store being served.
- **Regions.** Each served region is a name and a definition: a base set, or base sets combined with
  `and` and `or`. Nothing more expressive is allowed. A region that cannot be written this way, such
  as the two Africa/Middle East sets, names its tracked cell list instead.
- **Tables.** One key per served aggregate table, naming the region whose cells it adds up. A
  table always names a **region**, never a base set. A region may share its base set's name, as
  `gaul_coded` does, and it then contains exactly that base set.

### Today's values

| Key | Value | Unchanged? |
|---|---|---|
| region `land` | `priogrid_land` | yes, 64,818 cells |
| region `land_gaul` | `priogrid_land and gaul_coded` | yes, 64,742 cells |
| region `gaul_coded` | `gaul_coded` | **new**, 95,578 cells |
| region `africa_me_legacy`, `africa_me_gaul` | their tracked lists | yes |
| table `country_month` | `gaul_coded` | **changed** from `land_gaul` |
| table `admin1_month` | `gaul_coded` | **new** (story #725) |

**Why `gaul_coded` for the tables.** A country total should count every cell GAUL gives that
country. With `land_gaul`, 53 territories and 9.6 million people disappear from the country table
because a different dataset does not treat them as states. That is a property of PRIO-GRID's land
mask, not a statement about where conflict or people are.

**What follows from the value:**

- **Antarctica** (GAUL code 371) has a country row. It has zero people and is listed in GAUL, so it
  is kept rather than special-cased.
- **The 76 land cells with no GAUL code** are in no country row under any definition, because they
  have no country.
- **The grid models' own `land` region does not change.** 77 grid-level views-models
  configurations read it.
  Whether it should also take in GAUL's land is a separate question, left open on #668.

### How the file is held to account

- `index.json` publishes each region's definition and the region each table adds up, so a consumer
  reads the rule beside the data.
- A test fails if a served region file differs from its declared definition, or if a table names a
  region that does not exist. It replaces ADR-055's test that the table's cells equal `land_gaul`.
- The admin-1 table (story #725) fails its build if its totals do not add up exactly to the country
  table's. Today's guard on GAUL nesting only logs a warning (ADR-039, amendment of this date).

### Changing it later

- **Another country coding** is added as a third base set, and a region or table is redefined with
  `or`. Matching identifiers between codings is separate work, which this decision neither does nor
  blocks.
- **A change to a served region or table** changes what consumers get. It is announced through
  `contract_version` (ADR-054 §2) and recorded as a dated amendment to this ADR.

### Out of scope

- Admin-2 tables. #649 stays open for them.
- Renaming the country key `country_id`. It is deferred to views-models#798; the hazard is
  documented in story #729.
- Spatial chunking of the store (#696).

---

## Rationale

- **A rule a consumer depends on belongs beside the data, not in code.** ADR-054 §2 puts the list
  of what the artifact contains into the artifact's own metadata, because a list kept anywhere else
  goes stale invisibly. A region's definition is exactly such a list.
- **One file, two set operations, is the smallest mechanism that handles non-nested codings.** A
  union is needed as soon as a second coding is not a subset of the first. Today it is not needed:
  the 76 cells a union would add carry no country. The file still allows it without code changes.
- **Changing the country table now costs no consumer anything.** views-models reads country totals
  through the package (views-models#792), and its adapter is not built yet. The parity check it
  plans (views-models#796) will show the difference for its 21 land-only country models, so the
  change is seen rather than silent.

---

## Considered Alternatives

| Alternative | Why not | Revisit when |
|---|---|---|
| Keep ADR-055's `land_gaul` cell set | Drops 53 territories and 9.6 M people for a reason unrelated to the data | — |
| Serve two country tables, `land_gaul` and `gaul_coded` | Twice the files and tests, and every reader must choose. Nobody reads the table yet, so nobody's numbers need protecting. | A consumer needs the `land_gaul` totals specifically |
| Hard-code `gaul_coded` in Python | Violates the operator's requirement; the definition would be invisible to consumers | — |
| A general expression language or a database of regions | More than two set operations is more than any current or foreseen need | A third coding needs set difference or attributes |
| Redefine `land` itself as PRIO-GRID land or GAUL land | Changes the input of 77 grid models | #668 |

---

## Consequences

**Positive**

- Every cell set is stated once, in a file a reviewer can read, and published to consumers.
- The country table includes every place GAUL names, including the 53 territories.
- A second coding later is a change to one file, not to code.

**Negative, and accepted**

- The served `country_month.csv` changes content: more rows, and higher totals for partly cut
  countries. It is announced through `contract_version` 1.1.0 (story #728).
- `region_definitions/regions.toml` becomes one more file whose correctness matters. The test that
  compares served regions with their definitions is what makes it safe.
- The 76 uncoded land cells remain outside every country total.

---

## References

- ADR-054 §2 and §3 (self-describing artifact; serve, do not bundle), ADR-055 (amended here),
  ADR-039 (area-majority assignment; its amendment of the same date records that every level comes
  from the admin-2 join).
- #668 (why `land` excludes territories), #699 (the question this answers), #719 (what views-models
  needs), epic #720, story #721 (this ADR), story #723 (the file and the change).
- PRIO-GRID Codebook, `landarea` entry; Weidmann, Kuse & Gleditsch (2010), CShapes.

## Amendment 2026-12-07: the expression rule, as implemented

Recorded by story 3 of epic #720 (#723). It makes *The file* above exact; nothing else changes.

- A region written from base sets uses **one** operator: `and` or `or`, never both, and no
  parentheses. A file that mixes them is refused. Three or more sets joined by one operator are
  allowed.
- A region that shares a base set's name must be exactly that base set; anything else is refused.
- A region written from base sets carries each cell's `gaul0_code` in its served file; a tracked
  cell list does not.
- Every base set must say what it `describes`; the text is published in `index.json`.
- The file must declare the regions the served index describes by name (`land`, `land_gaul`,
  `gaul_coded` and the two Africa sets) and exactly the tables the exporter writes.

---

## Amendment 2026-12-11: the admin-1 table, as implemented

Recorded by story 5 of epic #720 (#725). It makes *How the file is held to account* exact on one
point. The values are unchanged.

- `[tables]` now declares `admin1_month = "gaul_coded"`, served as `admin1_month.parquet`.
- `admin1_month` must name the **same region** as `country_month`. A file that gives them
  different regions is refused. If the tables added up different cells, admin-1 totals could not
  sum to country totals.
- **"Add up exactly" means this.** Before anything is published, the build checks that the
  admin-1 table has one row for every month and every admin-1 unit with a cell, and that admin-1
  totals summed per month and `gaul0_code` give exactly the country table's rows. Each value must
  match to within float32 rounding: one part in a million (`NESTING_RTOL`). The values cannot match
  bit for bit. Both tables are float32 sums, and adding the same cells in a different order rounds
  differently, by about one float32 step: 1.1e-7 relative, measured on 200,000 random values on
  2026-12-11. A wrong value or a dropped feature is far larger than that, and fails the build. A
  missing row fails the row check, even when its values are near zero and change no sum.
- The build also fails if an admin-1 unit has cells in two countries, which would give its total to
  no single country row. Checked on the served store on 2026-12-11, no unit does: each of the 2,550
  admin-1 units with a `gaul_coded` cell has one country.

## Amendment 2026-12-14: the tables' cell sets apply to cell-derived features (ADR-058)

Decided by ADR-058 after #763. It takes effect with the pull request that builds the tables' event
features from events.

- The keys `country_month` and `admin1_month` in `regions.toml` still name the cells each table adds
  up, for features derived from cells: population, built-up area and the values painted per
  country. Their value stays `gaul_coded`.
- Features of event sources (UCDP, ACLED) are no longer sums over those cells. They are sums over
  events by the event's own unit. A unit with events and no cell has a row; its cell-derived
  columns are empty.
- *References* says of ADR-039 that "every level comes from the admin-2 join". That changes with ADR-039's
  amendment of 2026-12-14: a cell's country is chosen first, then its admin-1 unit, then its
  district. The build still refuses an admin-1 unit with cells in two countries.

## Amendment 2026-12-21: the row check covers every GAUL unit

The row check of "Add up exactly" now covers every admin-1 unit in GAUL's own list, not only
those with a cell (ADR-058, amendment of 2026-12-21).
