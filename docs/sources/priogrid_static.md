# PRIO-GRID Static

| Field | Value |
|-------|-------|
| Provider | Peace Research Institute Oslo (PRIO) |
| Product | PRIO-GRID 2.0 static features — terrain, resources, land cover |
| URL | https://grid.prio.org/ |
| DOI | 10.1177/0022343311431287 |
| License | Creative Commons Attribution 4.0 (CC-BY-4.0) |
| Citation | Tollefsen, A.F., Strand, H. & Buhaug, H. (2012). PRIO-GRID: A unified spatial data structure. Journal of Peace Research 49(2): 363–374. doi:10.1177/0022343311431287 |
| Codebook | https://grid.prio.org/extensions/codebook |
| Upstream contact | PRIO GRID team (grid@prio.org) |
| Native format | JSON (API) |
| Native CRS | WGS84 (EPSG:4326) — 0.5° × 0.5° grid cells |
| Native resolution | 0.5° × 0.5° (matching our compilation grid) |
| Spatial extent | Global land cells (64,818 cells) |
| Temporal coverage | Static (2009–2015 vintages, frozen) |
| Temporal granularity | None (time-invariant) |
| Update cadence | One-time (PRIO-GRID 2.0 is no longer updated) |
| Access method | REST API, no authentication |
| Authentication | None |
| Features produced | 34 static features: land cover shares, child malnutrition, infant mortality, resource dummies, the main crop and its season, the rainy season, land area, mountainous share, travel time |
| Grid layers | Harvest → Assembly (skips consolidation, viewpoint, compilation — already at 0.5°) |
| Selection ADR | Original source — no selection ADR (foundational spatial backbone) |
| Provenance ledger | `provenance/priogrid_static/ingestion_ledger.jsonl` |

## Description

PRIO-GRID 2.0 provides static geographic and socioeconomic variables at 0.5° × 0.5° resolution, directly matching the VIEWS compilation grid. These are time-invariant structural features — terrain elevation, slope, land cover proportions, distance to resources, and similar geographic covariates. The data is frozen (2009–2015 vintages depending on variable) and will not be updated.

Because the data is already at native PRIO-GRID resolution, it bypasses consolidation, viewpoint, and compilation layers entirely — harvested variables are stored as per-variable Parquet files with `(gid, value)` columns and assembled directly into the final grid.

## Pipeline path

**Harvest → Assembly.** Consolidation, viewpoint, and compilation are skipped — the data is already at 0.5° resolution with no versions to merge or opinions to apply.

- **Harvest:** Fetches each variable individually from the PRIO-GRID 2.0 API. Each variable stored as a separate Parquet file with columns `(gid, value)`.
- **Assembly:** Per-variable Parquet files are read and placed directly into the assembled grid alongside compiled UCDP, ACLED, GHS-POP, and GHS-BUILT-S layers.

## Known limitations

- **Frozen data.** PRIO-GRID 2.0 is no longer updated. The static features reflect conditions from 2009–2015 depending on variable. For temporal analysis, these serve as time-invariant controls, not evolving covariates.
- **Land cells only.** Only 64,818 of the 259,200 global cells contain data. Ocean cells have no static features.
- **Variable vintage variation.** Different variables may come from different base years. The codebook documents this per variable.

## Delivery facts (#750)

Not yet recorded. ADR-033 (amendment of 2026-12-12) asks for one row per fact, with its kind (agreement, observed or assumption) and its evidence with a date. Questions this section should answer:

- Is the pinned version still downloadable from the address the harvest uses?
- Would a change upstream be detected, or only a failed download?

## Units (#728)

Published in the store's `feature_units` attribute; declared in `PIPELINE_SOURCES`. PRIO-GRID's public variable list (`https://grid.prio.org/api/variables`, read 2026-12-11) states a unit for each feature. Where its statement is ambiguous or contradicted by the values, the published unit differs, as stated below. Ranges are from the local harvest (checked 2026-12-11).

| Features | PRIO-GRID states | Published unit | Why |
|---|---|---|---|
| `*_gc` (8) | % | % of the cell | Values 0-100. |
| `cmr_*` (4) | % | % of children malnourished | PRIO-GRID: "prevalence of child malnutrition" (SEDAC). Values 0-56.8. Not child mortality, as this repository's guide said before #728. |
| `diamprim_s`, `diamsec_s`, `gem_s`, `goldplacer_s`, `goldsurface_s`, `goldvein_s`, `petroleum_s` | resource presence | 1 = found in the cell, 0 = not | The harvest holds only the value 1; every other cell is 0 in the grid. |
| `growstart`, `growend`, `rainseas` | month | month of the year, 1-12 (0 = none) | Values 1-12. Cells with no value are 0 in the grid (#747). |
| `harvarea` | hectares | hectares | |
| `imr_*` (4) | persons per 10,000 | infant deaths per 10,000 live births | An infant mortality rate (SEDAC); "persons" does not say per what. Values 19-3,303. |
| `landarea` | km2 | km2 | |
| `maincrop` | (none) | code: MIRCA2000 crop class 1-52, not a quantity (0 = none) | A category code. Values 1-52, the MIRCA2000 crop classes. |
| `mountains_mean` | % | proportion of the cell, 0-1 | PRIO-GRID's description says "proportion", and the values run 0-1, not 0-100. |
| `ttime_*` (4) | minutes | minutes | |

A cell with no PRIO-GRID value is 0 in the grid, not NaN. For `mountains_mean` 0 is also a real value, and for `imr_*` and `cmr_*` 0 is not a value the harvest holds. Open as #747.
