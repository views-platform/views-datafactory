# ADR-039: Area-Majority GAUL Assignment with Precomputed Table

**Status:** Accepted
**Date:** 2026-06-04 (accepted 2026-06-05)
**Deciders:** Simon Polichinel von der Maase
**Supersedes:** Centroid-in-polygon assignment (implicit, undocumented)
**Applies:** ADR-025 (Static Grid Features), ADR-030 (Raster Tooling — Rust Long-Term), ADR-012 (Four-Layer Data Architecture)

> **Amended 2026-12-07 and 2026-12-14** — see the amendments at the end. Since the second one a
> cell's country is the one covering most of the cell, then its admin-1 unit within that country,
> then its district, by ground area. The first amendment's rule (the parents of the largest
> admin-2 polygon) is what the code did until 2026-12-15.

---

## Context

The datafactory assigns PRIO-GRID cells to GAUL administrative regions using the `_spatial_join()` helper in `gaul_admin.py`. The current method tests whether each cell's centroid (center point of the 0.5-degree square) falls inside a GAUL polygon. This is a point-in-polygon operation.

For 149 coastal cells in Africa+ME (9,481 globally), the centroid falls in water — outside any GAUL polygon. These cells are assigned `gaul0_code = -1` (unassigned) and excluded from country-level aggregations. This drops 409,743 fatalities (~3.9% of the state-based total) silently from country-month output. No error is emitted. The gap was identified in `postmortem_cm_unmapped_gaul_cells.md` and registered as C-149 (Tier 2 — silent data gap).

FAO GAUL documentation (Release Note 02) specifies area-majority as the correct assignment method for gridded data. Tollefsen et al. (2012, Journal of Peace Research) describe area-weighted aggregation as a standard PRIO-GRID operation.

Both inputs are effectively static. GAUL had a 9-year gap between releases (2015 → 2024). PRIO-GRID 2.0 is frozen. A precomputed assignment table is valid indefinitely.

The `views-postprocessing` repository implements area-majority via a 3,100-line geopandas runtime mapper with 774 MB bundled shapefiles — a known liability with 22 risk register concerns. This ADR documents a simpler approach.

---

## Decision

### Precomputed area-majority lookup table

The GAUL spatial join is precomputed using shapely polygon intersection and stored as static Parquet files. The pipeline reads a lookup table instead of computing spatial joins at runtime.

**Generation:** A standalone script (`scripts/generate_area_majority_gaul.py`) computes area-majority assignments for all 259,200 PRIO-GRID cells using shapely 2.x (already a dependency). For each cell, it builds a 0.5-degree polygon, queries an STRtree for overlapping GAUL polygons, computes intersection areas, and assigns the cell to the polygon with the largest overlap.

**Output:** Three Parquet files in `data/raw/gaul_admin/`:
- `gaul0_code.parquet` — country-level (GAUL Level 0)
- `gaul1_code.parquet` — province-level (GAUL Level 1)
- `gaul2_code.parquet` — district-level (GAUL Level 2)

Each file has columns `gid` (int) and `value` (int). Same schema as the former centroid-based files.

**Pipeline integration:** `refresh_pipeline.sh` runs `harvest_gaul.py` (for shapefile download + name files), then `generate_area_majority_gaul.py` which overwrites the three code files with area-majority versions. ~~Name files and iso3_code remain from the centroid harvester.~~ — **Corrected 2026-11-12.** They do not. `generate_area_majority_gaul.py` writes all seven files itself: the three code files, the three name files, and `iso3_code`. Its `GAUL_NAME_VARIABLES` declares the four non-code outputs alongside `GAUL_CODE_VARIABLES`, both are written in the same pass, and all seven on disk carry the full 259,200 rows. Every file is therefore area-majority; none is centroid-derived.

**Regeneration:** Run the generation script when GAUL updates (estimated next: ~2030). The script, GAUL shapefile version, computation method, and content digest are recorded in the provenance ledger.

### In scope

- Precomputed area-majority Parquet files for all three GAUL levels
- Generation script using shapely + pyshp (existing dependencies)
- Provenance ledger integration
- Before/after comparison artifact documenting the change
- Pipeline integration (refresh_pipeline.sh)

### Out of scope

- Runtime spatial computation during harvest or assembly
- Rust implementation (deferred — see "Relationship to ADR-030")
- Changes to the `(gid, value)` Parquet schema
- Retroactive recalculation of historical pipeline outputs
- Name file generation for recovered cells (known gap; see Consequences)

---

## Rationale

### Static inputs justify a precomputed table

GAUL and PRIO-GRID are both static. Computing the spatial join at runtime — on every server, every pipeline run — wastes time and introduces unnecessary dependencies. A precomputed table:
- Runs on every server without shapefile loading or spatial computation
- Has zero runtime dependency beyond Parquet reading (pyarrow, already installed)
- Is deterministic: same input data, same output, same content digest

This follows the existing pattern: `land_pgids.json` and `africa_me_legacy_pgids.json` are also precomputed static tables derived from PRIO-GRID geometry.

### Shapely for generation, not a new dependency

The generation script uses shapely 2.x and pyshp — both already in `pyproject.toml`. No new dependencies are introduced for either generation or consumption. The generation script runs once per GAUL version. Performance is acceptable: 17.1 minutes for the full global grid across all three levels.

### Area-majority is strictly more complete than centroid

Every cell that centroid assigns correctly, area-majority also assigns correctly (the centroid's polygon must overlap the cell by some area). Area-majority additionally handles the 9,481 coastal cells that centroid misses. It also reassigns 368 border cells (gaul0 level) to the country that covers the most area — a more geographically accurate assignment.

The reassignment of border cells is a correction, not a regression. A cell on a national border whose centroid is 0.1 degrees inside country A but whose area is 60% in country B should be assigned to country B. This is the intended behavior of area-majority and the reason FAO specifies it.

### WET-before-DRY and ADR-030 consistency

ADR-030 established the principle: "no Rust code is written until the pattern is proven in Python." The area-majority spatial join is the second spatial computation pattern in the datafactory (after centroid). Building it in shapely first:
1. Proves the pattern works
2. Produces a test oracle for the eventual Rust implementation
3. Documents the exact operations needed (STRtree query, polygon intersection, area comparison)

When a third spatial computation need arises, the combined evidence from centroid and area-majority will justify the Rust investment.

---

## Considered Alternatives

### Alternative A: Extend gaul_admin.py to run area-majority at harvest time

Replace the centroid join with area-majority in the harvester, computing it on every pipeline run.

- **Pros:** No precomputed artifact to maintain. Self-contained.
- **Cons:** Every server loads the 775 MB GAUL shapefile and computes 259,200 intersections on every pipeline run (~17 minutes). The result is always the same. Wastes time and makes the harvester more complex.
- **Reason for rejection:** Runtime computation of a static result contradicts the "immutable input" batch processing principle. The lookup table is simpler and faster.

### Alternative B: Rust binary (geo-rs)

A standalone Rust program using `geo` v0.31.0, `rstar` v0.12.2, and `shapefile` v0.7.0.

- **Pros:** Fastest option. Zero runtime dependencies. Aligns with ADR-030's Rust direction.
- **Cons:** Requires Rust knowledge and a build pipeline. Premature for a one-time computation on static data.
- **Reason for deferral:** The computation runs once per GAUL version (~every 9 years). Building and maintaining a Rust binary for this frequency is over-engineering.
- **Revisit condition:** When the datafactory needs a spatial computation that runs frequently enough to justify the Rust investment, or when a third spatial operation pattern emerges.

### Alternative C: geopandas

Use `geopandas.sjoin()` for the spatial join.

- **Reason for rejection:** Pulls in GDAL/fiona. Same rationale as ADR-030.

### Alternative D: DuckDB Spatial / ogr2ogr

SQL-based spatial join via DuckDB, or command-line via GDAL's ogr2ogr.

- **Reason for rejection:** DuckDB Spatial bundles GDAL internally. Same dependency chain.

---

## Consequences

### Positive

- **9,481 coastal cells recovered globally.** Valid GAUL codes assigned to all cells classified as "land" by PRIO-GRID whose centroids fall in water. In Africa+ME, 149 cells carrying 409,743 fatalities are restored to country-level aggregations.
- **Zero new dependencies.** Generation uses shapely + pyshp (existing). Consumption uses pyarrow (existing).
- **368 border cells corrected (gaul0).** Border cells assigned to the country covering the most area. gaul1: 1,453 redistributed. gaul2: 4,845 redistributed.
- **Zero consumer code changes.** Assembly, CM aggregation, consumer bridge, and region subsetting work without modification.
- **Documented Rust path.** Area-majority is the second spatial computation pattern, strengthening the case for eventual Rust migration.

### Negative

- **Precomputed table is an opaque artifact.** Mitigated by: generation script committed, provenance recorded, before/after comparison artifact produced.
- **Regeneration process must be documented.** When GAUL updates (~2030), someone must run the script and commit new files.
- **Name file gap.** Recovered cells have country codes but no names in `gaul0_name.parquet` (86,091 rows from centroid era vs 259,200 code rows). Region subsetting via `regions.py` is unaffected (name files unchanged), but recovered cells cannot be looked up by country name. Not a regression — these cells were previously unmapped entirely.
- **Shapely generation code is eventually throwaway.** When Rust is adopted, the Python generation script will be replaced. Accepted as the cost of WET-before-DRY.

---

## Validation Results

### Pre-analysis plan

This decision was pre-registered: hypotheses H1-H5 were stated before experiments were run, with pre-committed decision criteria. See `reports/investigation_area_majority_gaul/pre_analysis_plan.md`.

| Hypothesis | Verdict | Key Metric |
|------------|---------|------------|
| H1 Coastal Recovery | SURVIVED | 9,481 cells recovered (204 countries) |
| H2 No Assignment Loss | SURVIVED | 0 cells lost valid assignments; valid: 86,091 → 95,572 |
| H3 Border Redistribution | SURVIVED | 368 cells changed (gaul0), within [100, 2000] |
| H4 Performance | DEVIATION | 17.1 min total (threshold: 10 min; acceptable for batch job) |
| H5 Format Compatibility | SURVIVED | Schema match, all 3 levels, zero consumer code changes |

Per pre-committed decision criteria: H1 + H2 + H3 + H5 all hold → **adopt area-majority**.

### Before/after comparison

Documented in `reports/investigation_area_majority_gaul/before_after_comparison.md`.

### Ongoing monitoring

- **Content digest:** The provenance ledger records the content digest of each Parquet file. If the file changes unexpectedly, the digest check fails loudly.
- **Test suite:** 39 area-majority tests (unit, hypothesis, integration, splash zone) verify correctness across all phases. CM aggregation tests verify country-level totals.
- **Regeneration trigger:** When GAUL is next updated (~2030), run `scripts/generate_area_majority_gaul.py` with the new shapefile.

---

## Relationship to ADR-030

ADR-030 established the "tifffile now, Rust long-term" pattern for raster I/O. This ADR extends the same principle to vector spatial operations: "shapely now, Rust long-term."

The area-majority spatial join is the **second spatial computation pattern** in the datafactory:
1. Centroid-in-polygon (existing, `gaul_admin.py`)
2. Polygon-polygon intersection + area comparison (this ADR)

ADR-030's revisit condition for Rust was "after 2-3 raster sources are implemented." The equivalent for vector operations: when a third spatial computation need arises (e.g., distance-to-border, spatial lag, polygon simplification), the case for a Rust spatial tool becomes compelling. Two proven Python implementations provide the specification.

---

## Resolved Questions

1. **Island cells with minimal GAUL overlap.** Verified: area-majority assigns cells to the GAUL polygon with the largest intersection area, regardless of how small. No minimum threshold needed — any overlap is better than no assignment.

2. **Tied areas.** The generation script uses a deterministic tiebreaker: lowest GAUL code wins. In practice, exact ties are extremely rare with real polygon geometry. The tiebreaker is tested with synthetic data.

3. **Before/after impact on trained models.** The 368 border cells that change gaul0 assignment are a correction. Models should be retrained on the corrected data. No transition period needed — the old assignments were wrong.

4. **GAUL L1/L2 quality.** All three levels verified independently. L0: 95,572 valid cells, L1: 95,572 valid, L2: 95,572 valid. Zero invalid geometries in GAUL 2024 L2 shapefile.

---

## References

- Tollefsen, A. F., Strand, H., & Buhaug, H. (2012). PRIO-GRID: A unified spatial data structure. *Journal of Peace Research*, 49(2), 363-374.
- FAO GAUL 2024, Release Note 02 (area-majority assignment specification)
- ADR-025: Static Grid Features
- ADR-030: Raster Tooling — tifffile Now, Rust Long-Term
- ADR-012: Four-Layer Data Architecture
- C-149: `reports/postmortem_cm_unmapped_gaul_cells.md`
- Investigation: `reports/investigation_area_majority_gaul/`

## Amendment 2026-12-07: every level comes from one admin-2 join

Recorded while planning the admin-1 table (epic #720, story #721).

*Decision* reads as if each GAUL level were assigned by its own area-majority join. The code has
done otherwise since the load-once refactor of 2026-06-06. `_compute_cell_polygon_map` in
`generate_area_majority_gaul.py` joins every cell once, against the GAUL 2024 **admin-2** polygons
plus, in production, the four Azores supplement polygons of ADR-043, which carry all three codes.
The cell takes the admin-2 polygon with the largest overlap, and `gaul1_code` and `gaul0_code` are
that polygon's parents. `_check_nesting_integrity` checks that the three codes nest, using `check_nesting`.

**What this means.**

- Only `gaul2_code` is an area-majority result. A cell that is 40% one district of country A and
  30% + 30% two districts of country B is assigned to A, although B covers more of it. How often
  this happens has not been measured.
- Each cell's three codes come from one record, so they cannot disagree within a cell. Whether the
  codes nest across cells, with no admin-2 code under two admin-1 codes, is a property of the GAUL
  data. It holds today (0 violations, checked 2026-12-07). The only guard,
  `_check_nesting_integrity`, logs a warning and does not fail the run. The served admin-1 table
  (story #725) relies on nesting, so its build checks that its totals add up exactly to the
  country table's and fails if they do not.
- The redistribution counts in *Validation Results* are historical.

## Amendment 2026-12-14: the label is the country covering most of the cell, then admin-1, then district (ADR-058)

Decided by ADR-058 after #763. It takes effect with the pull request that changes
`_compute_cell_polygon_map`; until then the amendment of 2026-12-07 describes what the code does.

**What was wrong.** *Decision* and the pre-analysis plan say a cell goes to the country covering
most of it. The plan's method step, and the code, give the cell to the single district with the
largest overlap and inherit the country. Measured on 2026-12-14 with an independent recomputation
from GAUL's level-1 file (`verify_gaul_assignment.py`): 288 cells carry another country than the
one covering most of the cell (286 of the 64,742 delivered), and 771 more carry the wrong admin-1
unit inside the right country.

**The rule.**

1. The country is the one whose districts together cover the most of the cell.
2. The admin-1 unit is the one covering the most of the cell among that country's units.
3. The district is the one covering the most of the cell among that unit's districts.
4. Area is ground area, measured in an equal-area projection, not square degrees. This is the
   correction #471 asks for.
5. An exact tie goes to the lower GAUL code, as *Resolved Questions* has always said. The code broke
   ties by position in the file.

The three codes of a cell still come from one district record, so they cannot disagree within a
cell, and a cell's admin-1 unit always lies in its country.

**What the label is for.** ADR-058 limits it: the label describes the cell, and paints cell values
defined per country. It no longer decides which country a recorded event belongs to.

**What this replaces in this document.** The amendment of 2026-12-07 ("every level comes from one
admin-2 join") describes behaviour that ends. The counts in *Validation Results* (368, 1,453,
4,845) stay historical. Hypothesis H3 accepted any count of changed cells between 100 and 2,000; a
range on a count cannot tell this rule from the one that was implemented, and the test built on it
is removed with the change.
