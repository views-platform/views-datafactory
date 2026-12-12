# V-Dem

| Field | Value |
|-------|-------|
| Provider | V-Dem Institute, University of Gothenburg |
| Product | V-Dem Country-Year Dataset v16 |
| URL | https://www.v-dem.net/ |
| DOI | 10.23696/vdemds16 |
| License | CC-BY-SA 4.0 |
| Citation | Coppedge, Michael et al. (2026). V-Dem Dataset v16. Varieties of Democracy (V-Dem) Project. https://doi.org/10.23696/vdemds16 |
| Codebook | https://www.v-dem.net/documents/38/V-Dem_Codebook_v16.pdf |
| Native format | CSV (inside ZIP) |
| Native resolution | Country-year |
| Spatial extent | Global (202 countries) |
| Temporal coverage | 1789–2025 (4 exclusion features end at 2023; grid uses 1980–2025) |
| Temporal granularity | Annual |
| Update cadence | Annual (typically March) |
| Access method | Direct download (no authentication) |
| Authentication | None |
| Features produced | `vdem_v2xcl_dmove`, `vdem_v2xeg_eqdr`, `vdem_v2xpe_exlsocgr`, `vdem_v2x_clphy`, `vdem_v2xcl_prpty`, `vdem_v2x_ex_military`, `vdem_v2x_ex_party`, `vdem_v2x_horacc`, `vdem_v2xnp_client`, `vdem_v2xnp_regcorr`, `vdem_v2xpe_exlgeo`, `vdem_v2x_veracc`, `vdem_v2xpe_exlpol`, `vdem_v2x_diagacc`, `vdem_v2x_divparctrl`, `vdem_v2xeg_eqprotec`, `vdem_v2x_genpp`, `vdem_v2xpe_exlgender`, `vdem_v2x_hosabort`, `vdem_v2x_libdem`, `vdem_v2xcl_rol`, `vdem_v2x_accountability`, `vdem_age_months` |
| Grid layers | Harvest → Viewpoint → Compilation → Assembly |
| Selection ADR | [ADR-035](../ADRs/035_vdem_as_democracy_source.md) |
| Provenance ledger | `provenance/vdem/ingestion_ledger.jsonl` |

## Description

V-Dem (Varieties of Democracy) is the standard academic dataset for measuring democracy and institutional characteristics across countries and time. Version 16 covers 202 countries from 1789 to 2025, with 531 indicators. The 22 variables selected for the data factory were chosen by cross-referencing V-Dem codebook variables against actual usage in 28/29 production models.

V-Dem is country-year data — every cell in a country gets the same value for each time step. This is not a limitation; it is what the data says.

## Pipeline path

**Harvest → Viewpoint → Compilation → Assembly.** Consolidation is skipped (single annual release).

- **Harvest:** Downloads V-Dem CSV (ZIP) from the V-Dem distribution. Filters to 22 variables + country/year identifiers. Stores as Parquet.
- **Viewpoint:** Reads GAUL `iso3_code.parquet` for ISO3→pgid crosswalk. Expands annual values to 12 monthly rows (step function: constant within year). Holds the last observed year's values for at most 12 more months, with an age column, and measures the error of doing so (ADR-052, amendment of 2026-12-11; #740). Outputs (pgid, month_id, variables, age_months) Parquet.
- **Compilation:** Places (pgid, month_id, value) data onto [T, H, W, C] grid via `compile_pregridded`.
- **Assembly:** Combined with UCDP, ACLED, GHS-POP, GHS-BUILT-S, PRIO-GRID static, and GAUL admin into the final grid.

## Scale Classification

| Scale | Range | Features |
|-------|-------|----------|
| Bounded index | [0, 1] | 17 features: v2xcl_dmove, v2xeg_eqdr, v2xpe_exlsocgr, v2x_clphy, v2xcl_prpty, v2x_ex_military, v2x_ex_party, v2xnp_client, v2xnp_regcorr, v2xeg_eqprotec, v2x_genpp, v2x_hosabort, v2x_libdem, v2xcl_rol, v2xpe_exlgeo, v2xpe_exlpol, v2xpe_exlgender |
| Interval (additive polyarchy) | ~[-2.3, +2.3] | 5 features: v2x_horacc, v2x_veracc, v2x_diagacc, v2x_divparctrl, v2x_accountability |

The interval-scale features use V-Dem's additive polyarchy measurement model. They are centered near 0 and can take negative values. The authoritative code constant is `INTERVAL_SCALE_FEATURES` in `scripts/verify_vdem_grid.py`.

## Temporal Caveats

| Features | Coverage | Grid behavior after cutoff |
|----------|----------|---------------------------|
| 18 main features | Through 2025 | Held at the 2025 value through Dec 2026 (`vdem_age_months` 1–12); NaN after |
| 4 exclusion features (v2xpe_exl*) | Through 2023 | NaN after Dec 2023: not held, because without a 2025 value the error of holding cannot be measured |

**Held months (#740).** A forecast needs V-Dem at the forecast origin, which is up to a year past V-Dem's last release. So each country V-Dem observes in its last year keeps that year's values for at most 12 more months. `vdem_age_months` says how many months a value has been held: 0 when observed, 1–12 when held. Keep rows where it is 0 to refuse held values. `last_valid_month_ids.last_valid_vdem_month_id` stays the last *observed* month. The error of holding is measured in every build, by holding the year before the last over the last, and is published per feature in the store's `vdem_viewpoint.hold.backtest` and in `reference/index.json`. On the v16 harvest (2024 held over 2025, 179 countries, measured 2026-12-11) the mean absolute error was 0.016 on `v2x_libdem`, and 0.006 to 0.226 across features.

The 4 exclusion indices (v2xpe_exlsocgr, v2xpe_exlgeo, v2xpe_exlpol, v2xpe_exlgender) are published with a ~2 year lag in V-Dem's release cycle. Consumers using these features for 2024–2025 predictions should be aware that values will be NaN. The verification script (`scripts/verify_vdem_grid.py`, Plot 13) visualizes this cutoff as a vertical dashed line.

## Known limitations

- **Country-level granularity.** All grid cells in a country share the same V-Dem value. No subnational variation.
- **Annual step function.** Values are constant across all 12 months within a year. No sub-annual variation exists in the source data.
- **ISO3 crosswalk gaps.** Some V-Dem countries may not map to GAUL ISO3 codes (e.g., historical states, disputed territories). These are logged as warnings.
- **Version coupling.** Tied to V-Dem v16. When v17 is released, the harvester URL and potentially variable names may need updating.

## Delivery facts (#750)

Not yet recorded. ADR-033 (amendment of 2026-12-12) asks for one row per fact, with its kind (agreement, observed or assumption) and its evidence with a date. Questions this section should answer:

- How are releases named, and does a name say which period is complete?
- When does the provider publish, and has it promised a date?
- How does our harvest learn that a new release exists?

## Units (#728)

Published in the store's `feature_units` attribute; declared in `PIPELINE_SOURCES`.

| Features | Unit | Evidence |
|---|---|---|
| The 17 bounded indices (see *Scale Classification*) | index, 0-1 | Classified as bounded in *Scale Classification* above (`INTERVAL_SCALE_FEATURES` in `verify_vdem_grid` names the others). On the local v16 viewpoint (checked 2026-12-11) every value lies in [0, 1]. |
| `v2x_horacc`, `v2x_veracc`, `v2x_diagacc`, `v2x_divparctrl`, `v2x_accountability` | interval scale, unbounded, centred near 0 | Point estimates of V-Dem's measurement model, with no fixed bounds. On the local v16 viewpoint they run from -2.13 to 2.33 (checked 2026-12-11). Stated as unbounded, not as [-2.3, 2.3], because a later V-Dem release can exceed the range seen so far. |
| `vdem_age_months` | months since last observed | 0 when observed, 1-12 when held (#740). |
