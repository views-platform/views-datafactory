
# ADR README and Governance Map

This repository uses Architectural Decision Records (ADRs) to govern
structural, semantic, and operational behavior.

ADRs are divided into two categories:

1. **Constitutional ADRs (000-009)**
   Foundational architectural rules that apply across the system.

2. **Project-Specific ADRs (010+)**
   Domain, implementation, or feature-level decisions.

---

## Constitutional ADRs

These ADRs define system philosophy and governance:

- **ADR-000** -- Use of Architecture Decision Records
  Establishes the ADR practice.

- **ADR-001** -- Ontology of views-datafactory
  Defines what concepts exist: Source Nodes, The Grid, Compilation Edges, Configurations, Provenance Records.

- **ADR-002** -- Topology and Dependency Rules
  Defines the DAG: core (L0) -> grid/harvester (L1) -> consolidation (L2) -> viewpoint (L3) -> compilation (L4). Filesystem-mediated data flow.

- **ADR-003** -- Authority of Declarations Over Inference
  Defines where semantic authority lives. Fail-loud on ambiguity.

- **ADR-004** -- Rules for Evolution and Stability (Deferred)
  Placeholder for future stability guarantees. Revisit when consumers formally depend on this repo.

- **ADR-005** -- Testing as Mandatory Critical Infrastructure
  Defines red / beige / green test doctrine for data integrity.

- **ADR-006** -- Intent Contracts for Non-Trivial Classes
  Requires declared class-level purpose. Priority: GridConfig, HarvesterConfig, ValidationResult.

- **ADR-007** -- Silicon-Based Agents as Untrusted Contributors
  Governs automated modification. Heightened scrutiny on provenance and grid coordinate logic.

- **ADR-008** -- Observability and Explicit Failure
  Defines fail-loud + log requirements. JSONL provenance as primary observability.

- **ADR-009** -- Boundary Contracts and Configuration Validation
  Defines explicit interface contracts: frozen dataclasses, digest verification, shape contracts.

These ADRs form the architectural constitution of the repository.

---

## Project-Specific ADRs

- **ADR-010** -- GridConfig Contains Only Spatial Parameters
  Paths and URLs removed from GridConfig (SRP). Injected at call sites.

- **ADR-011** -- Fail Loud, No Stale Data Serving
  System crashes on failure. No automatic fallback.

- **ADR-012** -- Four-Layer Data Architecture
  Graph topology: provenance/http (L0) → priogrid/harvester (L1) → consolidation (L2) → viewpoint (L3) → compilation (L4). Supersedes ADR-002.

- **ADR-013** -- Consolidation Principles
  Lossless, append-only, bitemporal. No fields dropped.

- **ADR-014** -- Viewpoints as Derived Views
  Opinionated, versioned, rebuildable. Multiple viewpoints coexist.

- **ADR-015** -- UCDP Consolidation and Viewpoint Specifics
  Three-source consolidation (annual + candidate + .9). Survivorship and distribution strategies.

- **ADR-016** -- Viewpoint Profiles
  Named presets (e.g., production_parity) for strategy + filter combinations.

- **ADR-017** -- Vintage-Aware Consolidation
  Content-addressed dedup. Mutable versions preserved as distinct vintages.

- **ADR-018** -- Operational Resilience Policy
  Pipeline stays fail-loud. Operators may serve bounded-stale data under documented conditions.

- **ADR-019** -- Visualization Style Guide
  Shared style module (`scripts/viz_style.py`) for all visualization scripts. Tufte-derived aesthetic.

- **ADR-020** -- Technical Risk Register
  Formalized risk register as governance artifact. Active + resolved archive split.

- **ADR-021** -- Zarr as Servable Export Format
  xarray-compatible zarr store for HTTP serving. One variable per feature, 12-month chunks.

- **ADR-022** -- Tag-Based Deployment Gate
  Server runs a specific tagged release, not a branch tip. Operator controls version via `~/.views-deploy-tag`. Fail-loud on misconfiguration.

- **ADR-023** -- Viewpoint Builder Invariants
  Defines invariants for viewpoint construction: survivorship, distribution, and filtering rules.

- **ADR-024** -- Compilation Grid Invariants
  Defines invariants for grid compilation: spatial join, temporal alignment, feature ordering.

- **ADR-025** -- Country Identity Uses GAUL Codes
  GAUL-2014 as the authoritative country coding system. No G&W or C-Shapes.

- **ADR-026** -- Credential Management Strategy
  Env vars + netrc for credential resolution. Credentials are not configuration. Fail-loud on missing. No `.env` files, no `python-dotenv`.

- **ADR-027** -- Harvest Count Verification
  Harvest success requires count verification against the API's declared total. Dual-threshold assertions for APIs with fixed-count inconsistencies. Rate-limit recovery at the pagination layer.

- **ADR-028** -- ACLED Consolidation and Viewpoint
  Consolidation and viewpoint strategies for ACLED event data.

- **ADR-029** -- GHS-POP as First Population Source
  GHS-POP raster ingestion. Skips consolidation (single release); harvester → compilation direct path.

- **ADR-030** -- Raster Tooling
  Shared raster utilities for GHS-POP and other raster sources.

- **ADR-031** -- Resource Ownership and Data Representation
  Ownership semantics and data representation rules for factory resources.

- **ADR-032** -- Harvest Idempotence
  Harvests are idempotent: re-running does not re-fetch existing data.

- **ADR-033** -- Data Source Catalog
  Central catalog of all data sources with metadata and integration status.

- **ADR-034** -- GHS-BUILT-S as Built-Up Surface Source
  GHS-BUILT-S raster ingestion. Skips consolidation (single release); harvester → compilation direct path.

- **ADR-035** -- V-Dem as Democracy Indicator Source
  V-Dem v16 integration. 22 democracy indicators, country-year to monthly grid via GAUL crosswalk. Skips consolidation (single release); harvester → viewpoint → compilation path.

- **ADR-036** -- GDL Subnational HDI (SHDI) as First Admin-1 Socioeconomic Source
  SHDI v10.2 integration. 4 subnational HDI features, admin-1 to grid via direct spatial join (GDL shapefiles → PRIO-GRID centroids). Skips consolidation (single release); harvester → viewpoint → compilation path.

- **ADR-037** -- Bounded-Memory Compilation via Memory-Mapped Arrays
  Replace `np.full()` with `np.lib.format.open_memmap()` in compilation. Peak RSS drops from grid-size to ~200 MB regardless of feature count. Pre-flight disk space check. Follows `assemble_grid.py` precedent.

- **ADR-038** -- Public Pipeline Status via Caddy Path Exemption
  Exposes `data/status.html` at a public URL via a Caddy path exemption, bypassing auth for the status page only.

- **ADR-039** -- Area-Majority GAUL Assignment with Precomputed Table — amended 2026-12-14 by ADR-058
  Replaces centroid-based GAUL assignment with area-majority spatial join. Precomputed lookup table (259,200 cells) eliminates coastal misassignment. **Amended 2026-12-07 and 2026-12-14**: a cell's country is the one covering most of the cell, then its admin-1 unit within that country, then its district, by ground area (ADR-058 clause 1).

- **ADR-040** -- Count Conservation and Hierarchical Reconciliation — amended 2026-12-14 by ADR-058
  Guarantees event counts are conserved through the assembly pipeline and that admin-level aggregations reconcile with grid-level totals.

- **ADR-041** -- Content-Addressed Skip for Assembly and Export
  SHA-256 digest comparison skips redundant assembly and export when inputs are unchanged. Key-set equality detects source addition/removal; output integrity check prevents serving corrupt artifacts. Extends ADR-032 pattern.

- **ADR-042** -- SHDI Viewpoint Preserves NaN — Imputation Is a Consumer Concern
  SHDI missing data (10.1% never-covered, 11.5% intermittent) is preserved as NaN. Primary missingness is MNAR (correlates with low development). Imputation is a modeling choice that belongs downstream. Consistent with all other viewpoints.

- **ADR-043** -- GAUL Azores Supplement
  FAO's GAUL 2024 is missing 4 of 9 Azorean islands from both L1 and L2. Supplemented with Natural Earth 10m polygons using synthetic negative GAUL codes. Self-deactivating guard removes supplement when FAO fixes the defect.

- **ADR-044** -- Source Taxonomy: Reference Infrastructure vs Feature Sources
  Data sources are classified as reference (define coordinate system: PRIO-GRID, GAUL) or feature (provide measured values: UCDP, ACLED, GHS-POP, GHS-BUILT-S, V-Dem, SHDI). Feature sources may depend on reference sources for spatial/temporal mapping; feature sources must not depend on other feature sources. Refines ADR-014 Principle 6.

- **ADR-045** -- Data Soundness Invariants Across Layers
  A grid is "sound" when every layer boundary preserves its documented invariants. Defines the invariant chain from harvest through query, distinguishes extensive/intensive/static feature types, and maintains a gap table of tested vs untested invariants.

- **ADR-046** -- UCDP Schema Evolution Strategy
  Documents how the harvester handles UCDP API schema changes across versions: field addition detection, type-change detection, and the schema fingerprint mechanism that flags breaking changes in the provenance ledger.

- **ADR-047** -- Assembly Temporal Anchor
  Declares UCDP as the temporal anchor for the assembled grid. All sources align to UCDP's `time_steps.npy`; partial-coverage sources are zero-filled. Each source records `first_valid_*_month_id` in provenance; `load_dataset()` warns consumers about pre-coverage zero-fill.

- **ADR-048** -- Declared Feature Aggregation Types
  Every feature's aggregation type (extensive/intensive/static) is declared in `SourceEntry.feature_agg_types`, propagated through assembly provenance, and read by downstream consumers. Eliminates prefix-sniffing violations of ADR-003.

- **ADR-049** -- Spatial Distribution of Imprecise UCDP Events (Known Geographical Imprecision) — amended 2026-12-14 by ADR-058
  UCDP events with low spatial precision (`where_prec` ≥ 4) are distributed across the cells of their target polygon (admin-1 or country), weighted proportionally by existing well-located fatalities. Mirrors `temporal_distribution.py`. On by default; viewser parity available via configuration.

- **ADR-050** -- Consumer Contract Export
  The `output_format` vocabulary becomes a public contract (`OutputFormat` StrEnum + `CONTRACT_VERSION` + language-neutral `contract.json`); the FeatureFrame layout spec is executable (committed real-`save()` fixture + digest + regeneration-identity drift alarm). Ownership split: views-frames owns byte layout, datafactory owns query vocabulary and hosts the fixture. Implemented by epic #342.

- **ADR-051** -- Two Monitoring Mechanisms, Because There Are Two Failure Modes
  The push heartbeat (healthchecks.io) answers "did the pipeline run?"; an external poll of the public `status.html` answers "can a consumer read anything?" They are not substitutes — a poller cannot see a cron that never fired, and a heartbeat cannot see a web server that died between runs. Keeps the heartbeat where it is because Better Stack heartbeats have no `/start` signal, which C-317's OOM-kill mitigation depends on. Records C-335 and an explicit revisit path; the two-vendor split is a compromise, not an end state.

- **ADR-052** -- Coverage Bounds Are Published Per Source, and Extrapolation Stays Where It Is
  Answers ADR-047's line 68, which sat unowned until two consumers raised it — views-pipeline-core (#420) as an unowned decision, CRAF'd (#476) as a delivered month of zeros a partner could not distinguish from observation. Assembly already computed every source's trailing coverage bound and the export mirror silently dropped all five; both edges are now published in the zarr attrs and the consumer manifest. States plainly that the bound is *inferred* from non-zero sums and is therefore wrong at both ends (C-355). Names the constant-hold extrapolation the repo already performs past the end of support, declines to extend it, and sets seven criteria for any future case — the load-bearing one being back-tested, published error. Also declares GHS-POP/GHS-BUILT-S 2025 and 2030 as provider projections.

- **ADR-053** -- Temporal Distribution of Imprecise UCDP Events (Known Temporal Imprecision)
  ADR-049's twin on the other axis. UCDP events where `date_prec` >= 4 declares the month unknown are distributed across their spanned months, weighted by observed monthly activity in the same conflict (dyad-first cascade), through the same conserving rounder. Fixes a measured calendar artifact: December carried 12.27% of all state-based fatalities, October 13.33%, because `date_end_only` stacked every annual summary event on its end month — and the spatial fix alone makes December *worse* (15.60%). Restores what the legacy ingestor already did, with a declared trigger instead of a magnitude proxy and exact conservation instead of `ceil`. **Accepted**. **Amended 2026-11-10**: the production pipeline now invokes `kgi_kti_activity` — the separate gated action the original deliberately declined to take — which drops the artifact cell-month from 113,395 to 240 and December's share to 6.62%, at the cost of +22.6% total fatalities as previously-excluded imprecise events are readmitted. `production_parity` stays registered and reachable.

- **ADR-054** -- views-datafactory is a Program that Publishes a Self-Describing Artifact, Not a Library
  Answers the question fifty-three ADRs left open and #619 has carried since 2026-11-21: library,
  service, or something else. Derived from three evidence sources only — what is failing now, what
  has failed before in our own issues and risk notes, and what seven works say. The incident record
  splits cleanly: library costs are version skew (a frozen pin behind #527 moved forecast-lane
  fatality mass 2.9–7.3% for ten weeks; a credential fix sat unreached in consumer environments),
  program costs are staleness and never a wrong number (#638, #594/#595/#628). The 2026-11-24
  incident is the one that forced it — eighteen downstream model runs spanned two store builds
  because our *client library version* was the only provenance a consumer could record.
  **Decision:** a program. Nothing installable is on the consumer's data path; the artifact must be
  self-describing, and every field it publishes must resolve to one source, operation or choice;
  anything a consumer needs that is not derivable is served rather than bundled; the distribution's
  audience is the host that runs the pipeline, so publishing a numbered release is a deployment
  mechanism and not a consumer offer; the distribution is frozen now and deleted when no consumer
  imports it. Explicitly not microservices. Packaging the scripts with entry points is what makes a
  one-command deploy possible and deletes the hand-edited tag file behind both the five-day version
  drift and #638 — the argument there is Nygard ch. 14 on hand-edited production configuration.
  Hohpe & Woolf ch. 2 names the style File Transfer, the first and least sophisticated of their
  four, chosen because it needs one unattended monthly run and nothing that must be up for a
  consumer to read; Newman ch. 4 endorses it for multi-gigabyte volumes and ch. 5 argues against a
  client library written by the server's own authors. Open questions are deliberately deferred and
  named: transport security and whether a credential is needed at all (#670, its own ADR), the
  per-country cell list (#669), region definitions as served files (#651). **Accepted 2026-12-01.**
  **Amended 2026-12-01**: consumer readers live at the edge — views-models, views-postprocessing,
  experimental and paper repositories — and views-pipeline-core names no data source; the producer
  therefore serves a `month_id` coordinate, region files with country codes and the country-month
  table (epic #673); the installable program becomes its own later epic; three open questions the
  accepted clauses already answered are marked resolved. A second amendment of the same date corrects one
  statement in §5: the data path's redirect behaviour was measured on 2026-11-24, and it forwards the
  credential.

- **ADR-055** -- The Served Country-Month Table Adds Up Land Cells With a Country — **Superseded 2026-12-14 by ADR-057 and ADR-058**
  Decides the cell set of the country-month table that epic #673 serves. Today a consumer's
  country totals depend on the region it requests: `global` also counts 30,836 coded sea cells,
  which in the most recent year hold up to 0.93% of a country's ACLED riots, 0.29% of its UCDP
  state-based events and about 0.15% of its population (measured 2026-12-01). **Decision:** the
  table sums the cells of the served `land_gaul` region file, matching every `land` and
  `land_gaul` request; the one `global` configuration loses those shares. Two tables were rejected
  as moving the choice onto every reader. **Accepted 2026-12-01.** **Amended 2026-12-07 by ADR-057**: the cell set is a declared setting, now `gaul_coded`; the 30,836 extra cells are mostly Antarctica and Greenland, not sea.

- **ADR-056** -- Every Alert Reaches One Mailbox, Once, and Nothing Else Reaches It
  Records the alerting decisions of 2026-12-07 for this repository. The healthchecks.io heartbeat and the Better Stack status-page monitor both email one alerts mailbox, which receives nothing else; one recipient for now. ADR-051's two vendors stay, because with one mailbox no dashboard is watched routinely; this answers ADR-051 §4's "third repo" trigger for this repository only. `serving-freshness.yml` stays, as the only check on data after a successful run, and its finding is to reach the mailbox (#715). Checks are named `<service> - <what it checks>`. Decisions in other repositories are cited as of that date and not tracked; ADRs not yet numbered are placeholders. **Accepted 2026-12-07.**

- **ADR-057** -- Which Cells a Region or an Aggregate Table Contains Is a Declared Setting — amended 2026-12-14 by ADR-058
  Every served region, and the cell set each served aggregate table adds up, is declared in `region_definitions/regions.toml` as base sets combined with `and` / `or`. Two base sets today, `priogrid_land` and `gaul_coded`, which are not nested (76 land cells have no GAUL code). The country and admin-1 tables add up `gaul_coded`, so the 53 territories and 9.6 million people that PRIO-GRID's CShapes-based land mask drops are counted; `land` and `land_gaul` are unchanged. Amends ADR-055. **Accepted 2026-12-07.**

- **ADR-058** -- A Recorded Event Belongs to the Country Its Coordinates Lie In; a Cell's Label Says Only Where Most of the Cell Is
  **Accepted 2026-12-14.** Separates two facts one table used to answer: where a cell is (its label: the country covering most of its ground area, then admin-1, then district) and which country a recorded event belongs to (the GAUL unit containing the event's own coordinates). Imprecise events are spread over their own unit's cells, and the country and admin-1 tables count events, not cells, for UCDP and ACLED. Found from #763: 288 cells break the label rule, and summing cells by label puts 24,861 deaths under the United States where the events' coordinates give 3,016. It supersedes ADR-055 and amends ADR-039, ADR-040, ADR-049 and ADR-057.

These must comply with the constitutional ADRs above.

---

## Governance Structure (Conceptual Map)

- **Ontology (001)** defines what exists.
- **Topology (002)** defines structural direction.
- **Authority (003)** defines who owns meaning.
- **Boundary Contracts (009)** define interaction rules.
- **Observability (008)** enforces failure semantics.
- **Testing (005)** verifies system integrity.
- **Intent Contracts (006)** bind class-level behavior.
- **Automation Governance (007)** constrains silicon-based agents.

Together, these define the invariant layer of the system.

---

## Recommended Adoption Order

Constitutional ADRs are designed to be adopted incrementally:

### Phase 1 -- Foundation
- **ADR-000** (Use of ADRs) -- establishes the practice
- **ADR-003** (Authority of Declarations) -- the fail-loud invariant
- **ADR-008** (Observability and Explicit Failure) -- failure handling

These three are load-bearing. Start here.

### Phase 2 -- Structure
- **ADR-001** (Ontology) -- define what exists
- **ADR-002** (Topology) -- define dependency direction

### Phase 3 -- Testing & Intent
- **ADR-005** (Testing Doctrine) -- red/beige/green framework
- **ADR-006** (Intent Contracts) -- class-level purpose declarations

### Phase 4 -- Boundaries & Automation
- **ADR-007** (Silicon-Based Agents) -- AI governance
- **ADR-009** (Boundary Contracts) -- configuration validation

ADR-004 (Evolution & Stability) is intentionally deferred and should be
revisited when external consumers or reproducibility requirements emerge.
