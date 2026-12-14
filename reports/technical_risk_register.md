# Technical Risk Register

**Date:** 2026-03-17 (updated 2026-07-27)
**Last update:** 2026-12-14 — **C-382** registered (Tier 1, trigger fired): 289 border cells carry the wrong country because the join ranks single districts (#763, found from FAO's report on Burundi). C-353 cross-referenced. Earlier changes: `reports/register_changelog.md`, newest first.
**Source:** 74 audits, reviews, and incidents — multi-expert engineering review, repo assimilation, falsification audits, test reviews, security sweeps, and production incidents. Full list in [`register_changelog.md`](register_changelog.md#where-the-findings-came-from). Add new sources there, not here (#404).
**Status:** 382 concern IDs assigned (C-28 merged into C-31, C-107 merged into C-60, C-183 merged into C-44, C-44 merged into C-164, C-03 merged into C-176, C-70 merged into C-360, C-352 merged into C-355, C-349 merged into C-336): 321 resolved-or-demoted, 58 open concerns (**1 Tier 1**, 10 Tier 2, 22 Tier 3, 21 Tier 4, 4 deferred by design; 8 with fired trigger); 10 demoted to tech-debt backlog (5 on 2026-08-04, 5 on 2026-11-21), 8 open disagreements. 168 resolved concerns as full entries + 19 early-archive reference rows + 137 struck-through in active register (315 unique after dedup — 8 appear in both archive and active), plus 5 struck as detail sections with no summary row = 320 + 26 resolved disagreements in archive. 42 disagreement IDs total: 34 resolved, 8 open.
**Archive:** Resolved concerns and disagreements are in `archive/technical_risk_register_resolved.md`.

**Ranking criteria:** Impact if wrong x likelihood x detectability. Items marked **[DEFER]** are accepted risks or wait for a specific trigger condition. See ADR-020 for governance rationale.

---

## Open Items Summary

| ID | Tier | Title | Trigger | Package |
|----|------|-------|---------|---------|
| ~~C-253~~ | ~~1~~ | ~~Export scripts have no source-digest verification — stale data served silently~~ | Resolved 2026-06-09 (commit 975b401: source-digest gates in export_zarr.py + generate_consumer_data.py) | Artifact consistency |
| ~~C-259~~ | ~~1~~ | ~~Assembly skip logic does not digest static/admin inputs — false skip serves stale grid~~ | Resolved 2026-06-09 (ADR-041: composite static/admin digests in provenance + check_assembly_skip) | Artifact consistency |
| ~~C-262~~ | ~~1~~ | ~~Skip path serves corrupt output — no output integrity verification on skip~~ | Resolved 2026-06-09 (ADR-041: check_assembly_skip verifies output_digest on skip path) | Artifact consistency |
| C-88 | 2 | SSH not restricted to PRIO/Uppsala IPs | **Fired** — colleagues already hold shell accounts (2026-07-31 reconciliation); allowlist blocked on PRIO IT VPN CIDRs | Server hardening |
| ~~C-121~~ | ~~4~~ | ~~Phase 6.4 documented but unexecuted (lessons from C-87)~~ | Demoted to tech-debt backlog 2026-06-10 (blocked on external — PRIO IT CIDRs) | — |
| ~~C-36~~ | ~~4~~ | ~~UCDP API contract has no schema versioning~~ | Resolved 2026-06-19 (ADR-046 documents schema defense strategy, #209) | UCDP schema |
| ~~C-37~~ | ~~4~~ | ~~`date_prec=5` semantics hardcoded~~ | Resolved 2026-06-19 (DGP validation fail-loud on unknown date_prec, #212) | UCDP schema |
| ~~C-45~~ | ~~4~~ | ~~No Parquet schema evolution strategy~~ | Resolved 2026-06-19 (ADR-046 documents promote_options + fingerprint approach, #209) | UCDP schema |
| ~~C-46~~ | ~~4~~ | ~~No ledger write idempotency~~ | Demoted to tech-debt backlog 2026-08-04 (`/review-rr strategic`): mechanical (idempotency guard on one writer), single-file scope, never fired in ~4 months; ledger corruption would be loud, not silent. Re-register if the trigger becomes concrete. | — |
| C-32 | — | Source registry returns `Any` | **Deferred by design.** Reopens if a caller is added that branches on a registry field's type, or if `SourceEntry` gains a field whose type a consumer must trust | — |
| C-29 | 4 | No end-to-end integration test — trigger fired, accepted at v1.0 | Before WDI integration (10th source) or multi-target deployment | Test infra |
| ~~C-70~~ | ~~4~~ | ~~No circuit breaker for UCDP API~~ | Merged into C-360 on 2026-11-21 (`/review-rr strategic`) — C-360's own text asked for this decision rather than leaving both deferred | — |
| ~~C-72~~ | ~~4~~ | ~~HTTP 429 not distinguished from 500~~ | Trigger fired 2026-10-21; **RESOLVED** 2026-10-21 (#511) | — |
| ~~C-74~~ | ~~4~~ | ~~CompilationConfig leaks strategy vocabulary~~ | Demoted to tech-debt backlog 2026-06-06 | — |
| ~~C-78~~ | ~~4~~ | ~~`_place_events` hard to test in isolation~~ | Demoted to tech-debt backlog 2026-06-06 | — |
| ~~C-79~~ | ~~4~~ | ~~Compilation/consolidation require real Parquet I/O~~ | Demoted to tech-debt backlog 2026-06-14 (trigger permanently fired — suite at 6m38s, functioning normally) | — |
| ~~C-97~~ | ~~4~~ | ~~Basic auth + Caddy scalability ceiling at ~30-50 users~~ | Demoted to tech-debt backlog 2026-11-21 (`/review-rr strategic`): a capacity observation with a far-future trigger — 6 logins to date against a ceiling of 30. Re-register when a consumer count above 20 is actually in prospect | — |
| ~~C-116~~ | ~~4~~ | ~~No retry on remote zarr network failures~~ | Demoted to tech-debt backlog 2026-08-04 (`/review-rr strategic`): mechanical (wrap one read in the existing retry helper), never fired; a network failure here raises, it does not corrupt. Re-register if the trigger becomes concrete. | Query resilience |
| ~~C-117~~ | ~~4~~ | ~~Remote zarr downloads all spatial cells before region filter~~ | Demoted to tech-debt backlog 2026-08-04 (`/review-rr strategic`): a performance observation, not a risk — remote reads are already time/feature-subset before materialising (v1.8.0); the residual is spatial only and nobody has hit it. Re-register if the trigger becomes concrete. | Query performance |
| ~~C-131~~ | ~~2~~ | ~~No external monitoring for cron job failure on Hetzner~~ | Resolved 2026-06-24 (heartbeat hook) — 2026-07-19 correction: HEARTBEAT_URL WAS configured and success pings were arriving (e.g. 2026-07-06 run). The real gap: success-only pings make failure = silence, detectable only after the 30-day schedule + grace lapses — so the 2026-07-02 mid-run failures alerted nobody for weeks by design. Failure-side /fail ping shipped (PR #330) closes this; live drill 2026-07-19: /fail flipped the check red in seconds | Operational monitoring |
| ~~C-136~~ | ~~4~~ | ~~`read_last_entries()` crashes on non-UTF8 ledger files~~ | Demoted to tech-debt backlog 2026-06-16 (mechanical fix, single-file, perpetual trigger, loud failure) | — |
| C-126 | 3 | No transform layer — 14 viewser transforms not replaceable | **Before telling any model repository that datafactory can replace viewser for their inputs** — that statement is what makes the gap load-bearing. (Superseded trigger, perpetual: "model migration requires derived features") | Migration scope |
| ~~C-177~~ | ~~4~~ | ~~`_aggregate_to_prio_grid` holds source + copy simultaneously (ADR-031 P3)~~ | Demoted to tech-debt backlog 2026-06-14 (function not actively used; dead code concern) | — |
| ~~C-179~~ | ~~4~~ | ~~Consolidation dedup uses `.to_pylist()` + Python set (ADR-031 P1)~~ | Demoted to tech-debt backlog 2026-06-24 (mechanical fix, single-file, perpetual, data volume 60x below threshold) | — |
| C-180 | 4 | No falsification tests for non-GHS-POP compilation/viewpoint paths | **Before changing allocation or memory behaviour in the UCDP or ACLED compilation path.** (Superseded trigger, symptom-shaped: "memory regression introduced in UCDP or ACLED path") | Test coverage |
| ~~C-181~~ | ~~4~~ | ~~UCDP candidate/dot9 discovery probes API even when all versions cached~~ | Demoted to tech-debt backlog 2026-06-24 (optimization, single-file, no correctness impact, UCDP has not rate-limited) | — |
| ~~C-185~~ | ~~4~~ | ~~GHS-POP caching has no digest comparison (no change detection)~~ | Demoted to tech-debt backlog 2026-06-24 (hypothetical risk, JRC releases immutable by convention) | — |
| ~~C-186~~ | ~~3~~ | ~~Shapefile harvester lacks outcome vocabulary~~ | Resolved 2026-05-31 (outcome vocabulary added, ADR-032 updated) | Harvest correctness |
| ~~C-189~~ | ~~4~~ | ~~GHS-BUILT-S test coverage parity gap — 19% of combined other sources~~ | Resolved 2026-06-26 (#284): 74 new tests across harvester/viewpoint/compilation; parity ≥70% on all 3 metrics (functions 74%, assertions 70%, Red classes 100%); xfail markers replaced with 70% thresholds | Test coverage |
| ~~C-261~~ | ~~3~~ | ~~No provenance ledger entry for skip events — audit trail has temporal gaps~~ | Resolved 2026-06-09 (ADR-041: ledger entries for both skip and success, --force flag added) | Artifact consistency |
| ~~C-256~~ | ~~3~~ | ~~No definition of "data soundness" as a testable property~~ | Resolved 2026-06-18 (ADR-045 data soundness invariants, #200) | Data soundness |
| ~~C-223~~ | ~~3~~ | ~~Compilation pipeline allocates full grid in RAM (bounded-memory R&D)~~ | Resolved 2026-06-24 (memmap implemented in pregridded_compilation.py:191 + grid_compilation.py:257, ADR-037) | Scaling headroom |
| C-224 | 3 | No server backup for 9.9 GB of raw harvests on a single NVMe disk — recoverable, but only by re-fetching from rate-limited APIs over days | Disk failure, accidental deletion, or Hetzner incident. **Re-tiered 4→2 and then 2→3 on 2026-11-21**: the 4→2 move read `35 no longer available` as 35 irreplaceable local files; the measurement shows 70 candidate files on disk against 70 UCDP serves | Server hardening |
| ~~C-293~~ | ~~2~~ | ~~Three-way feature name sync only partially tested~~ | Resolved 2026-06-19 (5 guard tests in test_assemble.py, #208) | Source registry |
| ~~C-294~~ | ~~4~~ | ~~Digest computation after lock release in event store~~ | Resolved 2026-06-24 (digest moved inside file_lock in event_store.py, #238) | Consolidation correctness |
| ~~C-295~~ | ~~4~~ | ~~No timeout on LOCK_EX in file_lock()~~ | Resolved 2026-06-24 (LOCK_NB + retry loop with 60s timeout, #238) | Provenance locking |
| D-23 | — | ADR-031 P1 strict columnar purity vs pragmatic materialization | Open | ADR-031 compliance |
| D-26 | — | Discovery probing cost vs cache staleness (UCDP candidate/dot9) | **Settled in substance by #606** (2026-11-21): that fix writes a ledger entry on the all-cached discovery path, which is a decision on this exact trade-off — the probe's cost buys a freshness signal. Close this when #606 lands | Harvest caching |
| ~~D-29~~ | ~~—~~ | ~~Shapefile harvester retrofit depth — full outcome compliance vs organic~~ | Resolved 2026-06-24 (organic retrofit achieved — C-186 added outcome vocabulary 2026-05-31) | Harvest correctness |
| ~~D-30~~ | ~~—~~ | ~~Config validator extraction depth — utility functions vs declarative specs~~ | Resolved 2026-06-14 (utility functions first; declarative deferred to 12+ sources) | WET-before-DRY |
| ~~D-31~~ | ~~—~~ | ~~Harvest script consolidation — single unified script vs thin delegates~~ | Resolved 2026-06-14 (middle path: shared HarvestRunner + thin delegates. Deferred to WDI sprint.) | WET-before-DRY |
| ~~D-32~~ | ~~—~~ | ~~`assembled` flag vs removing features from partially-integrated sources~~ | Resolved #105 (features and phantom entries removed) | Source registry |
| ~~C-230~~ | ~~4~~ | ~~Script layer (harvest + pipeline) has zero unit tests~~ | Resolved 2026-06-18 (harvest + pipeline CLI tests, #201/#202) | Test coverage |
| ~~C-231~~ | ~~4~~ | ~~No compilation idempotence guard — silent recompilation with stale inputs~~ | Demoted to tech-debt backlog 2026-06-24 (single-operator, ordered pipeline, post-hoc audit exists) | — |
| ~~C-235~~ | ~~3~~ | ~~Source registry declares nonexistent SHDI downstream entries~~ | Resolved: #105 removed SHDI features and phantom entries | Source registry |
| ~~C-236~~ | ~~4~~ | ~~Status page artifact mapping requires manual update per source~~ | Resolved 2026-06-18 (3 alignment tests, #203) | Status page |
| ~~C-237~~ | ~~3~~ | ~~Status page generation + delivery verification gap~~ | Resolved 2026-06-18 (4 delivery tests, #204) | Operational monitoring |
| ~~C-238~~ | ~~3~~ | ~~Issue #104 stale Caddy claims + orphaned daily cron requirement~~ | Resolved 2026-06-06 (#104 closed, superseded by #123) | Operational monitoring |
| ~~C-239~~ | ~~2~~ | ~~Issue #104 paths produce silent wrong status page~~ | Resolved 2026-06-06 (#104 closed, superseded by #123) | Operational monitoring |
| ~~C-240~~ | ~~4~~ | ~~generate_status.py docstring specifies nonexistent /www/ path~~ | Resolved 2026-06-06 (commit dd69544, docstring updated) | Status page |
| ~~C-241~~ | ~~4~~ | ~~No invariant for intensive feature conservation across resolution or aggregation~~ | Resolved 2026-06-24 (UserWarning in grid_to_country_month.py for intensive features, #258) | Aggregation correctness |
| ~~C-246~~ | ~~2~~ | ~~`_compute_cell_polygon_map` is production code path with zero direct tests~~ | Resolved 2026-06-07 (#136: 15 tests — Green/Beige/Red/Equivalence) | GAUL data integrity |
| ~~C-247~~ | ~~3~~ | ~~Dual source of truth for GAUL name files~~ | Resolved 2026-06-19 (pipeline ordering guard test + docstrings, #211) | GAUL data integrity |
| ~~C-248~~ | ~~4~~ | ~~`area_majority_join` string tiebreaker crashes on mixed types~~ | Resolved 2026-06-07 (#136: type-safe tiebreaker + regression test) | GAUL data integrity |
| ~~C-249~~ | ~~4~~ | ~~Float64 CM conservation fix has no regression guard~~ | Resolved 2026-06-24 (regression test at 500K cells proves float32 divergence, #258) | Count conservation |
| ~~C-250~~ | ~~4~~ | ~~Hierarchical reconciliation not wired into any production code path~~ | Resolved 2026-06-19 (check_nesting() wired into generate_area_majority_gaul.py, #211) | GAUL data integrity |
| ~~C-251~~ | ~~1~~ | ~~ACLED consolidator cross-file event duplication (2× overcounting)~~ | Resolved 2026-06-07 (#138: dedup on event_id_cnty alone + overlap detection + 6 tests) | ACLED consolidation |
| ~~C-252~~ | ~~2~~ | ~~ACLED cross-run dedup drops updated events (first-seen wins, not latest)~~ | Resolved 2026-06-19 (latest-wins dedup with replacement tracking, #210) | ACLED consolidation |
| ~~C-254~~ | ~~2~~ | ~~Consumer parquet has zero provenance — no audit trail for training data~~ | Resolved 2026-06-18 (5 provenance tests, #199) | Artifact consistency |
| ~~C-255~~ | ~~2~~ | ~~Health check reports "SLO MET" for content-stale artifacts (time-fresh, content-wrong)~~ | Resolved 2026-06-09 (commit 975b401: check_export_freshness compares source_digest) | Artifact consistency |
| ~~C-260~~ | ~~2~~ | ~~Assembly skip logic ignores source removal — `all()` checks only current keys~~ | Resolved 2026-06-09 (ADR-041: check_assembly_skip uses key-set equality, not subset) | Artifact consistency |
| ~~C-257~~ | ~~2~~ | ~~No input data validation at system boundary — DGP assumptions untested~~ | Resolved 2026-06-19 (validate_dgp_assumptions() + ACLED/UCDP checks, #212) | Data soundness |
| ~~C-258~~ | ~~2~~ | ~~Count conservation not enforced at consolidation or viewpoint boundaries~~ | Resolved 2026-06-15 (conservation assertions at 4 boundaries + 14 tests in test_boundary_conservation.py) | Data soundness |
| ~~C-242~~ | ~~2~~ | ~~ADR-040 count conservation invariants accepted but zero test enforcement~~ | Resolved 2026-06-06 (PR #135: 10 tests + runtime assertions) | Count conservation |
| ~~C-243~~ | ~~3~~ | ~~ADR-040 hierarchical reconciliation untested (gaul0/1/2 sum equality)~~ | Resolved 2026-06-06 (PR #135: 6 tests + check_nesting + assert_hierarchical_reconciliation) | Count conservation |
| ~~C-244~~ | ~~4~~ | ~~4 CICs + ADR-025 not updated after ADR-040 acceptance~~ | Resolved 2026-06-06 (PR #135: 4 CICs + ADR-025 updated) | Count conservation |
| ~~C-245~~ | ~~3~~ | ~~Name file gap — 9,481 recovered cells have codes but no country names~~ | Resolved 2026-06-06 (PR #135: area-majority script generates name Parquet files) | Data completeness |
| D-33 | — | Pipeline-path information: registry field vs standalone mapping vs convention | Open | Source registry |
| ~~D-34~~ | ~~—~~ | ~~Provenance enforcement location: library gate vs pipeline gate vs both~~ | Resolved 2026-06-10 (both approaches implemented: library gates in ADR-041 skip.py, pipeline gates in EXIT trap + health check) | Artifact consistency |
| D-35 | — | Test scope: exhaustive verification vs minimum viable testing | Open | Data soundness |
| ~~D-36~~ | ~~—~~ | ~~Skip decision location: inline in script vs. provenance package function~~ | Resolved 2026-06-09 (ADR-041: extracted to provenance/skip.py) | Artifact consistency |
| D-37 | — | Code identity in skip decisions: include git hash or not | Open | Artifact consistency |
| D-38 | — | Script extraction timing — when does WET in scripts/ cross the extraction threshold | Deferred by design — WDI sprint provides 3rd pipeline script instance to validate abstraction | WET-before-DRY |
| D-39 | — | Viewpoint builder abstraction — Protocol extraction vs explicit repetition | Open | Viewpoint architecture |
| D-40 | — | DGP check module placement — source-agnostic `event_validation.py` vs per-source definitions | Open | Data soundness |
| ~~D-41~~ | — | ~~OutputFormat vocabulary home: datafactory (chosen, ADR-050) vs views-frames (rejected: wrong dependency direction)~~ | Resolved 2026-07-21 by ADR-050; revisit only if the vocabulary becomes multi-producer | Consumer contract |
| ~~D-42~~ | — | ~~Pandas adapters home: stay in datafactory (chosen) vs relocate to views-pipeline-core (rejected: breaks the published ADR-050 contract; ADR-040/048 semantics belong beside the registry)~~ | Resolved 2026-07-31; end state is deletion, not relocation. Revisit if the contract breaks for unrelated reasons | Dependency policy |
| ~~C-144~~ | ~~3~~ | ~~Compilation `to_pydict()` materializes millions of Python objects~~ | Resolved 2026-06-26 (columnar `.to_numpy()` extraction + row-index bins, #275) | Scaling headroom |
| ~~C-145~~ | ~~3~~ | ~~Viewpoint builder loads full consolidated store into memory~~ | Resolved 2026-06-26 (column-selective `pq.read_table()` in UCDP + ACLED builders, #276) | Scaling headroom |
| C-146 | 4 | Assembly logic lives in script, not importable package | Assembly orchestration refactored or new assembly path added | Testability |
| ~~C-147~~ | ~~4~~ | ~~No pipeline orchestrator in repository~~ | Demoted to tech-debt backlog 2026-08-04 (`/review-rr strategic`): wants a tool this project does not need at one monthly cron; carried since v1.2.x with a perpetual trigger and no incident. Re-register if the trigger becomes concrete. | Operations |
| ~~C-148~~ | ~~4~~ | ~~Hardcoded Hetzner server IP in `defaults.py`~~ | Demoted to tech-debt backlog 2026-06-16 (mechanical fix, single-file, perpetual, Tier 4) | — |
| C-153 | 3 | **ACLED completeness is unverified because we never sent `with_total=true` — not because ACLED has no total.** The entry asserted "there is no server-reported total" and closed the question on it; #510 measured the same slice twice on 2026-10-20 and the flag returns `total_count`, constant across a full walk and equal to events collected. The string `with_total` appears nowhere in this repo | **Before the next change to ACLED fetch or pagination logic, or when #510 lands** — sending the flag makes ADR-027's tolerance rule applicable and closes this entry. Superseded trigger (unobservable, kept for the record): "ACLED enforces server-side result caps within a page" | ACLED data integrity |
| C-154 | 4 | ACLED_FEATURES config duplicated between script and tests | Feature filter values changed in script but not tests | ACLED test quality |
| ~~C-155~~ | ~~4~~ | ~~No shared visual audit framework — per-source scripts are idiosyncratic~~ | Demoted to tech-debt backlog 2026-08-04 (`/review-rr strategic`): a nice-to-have framework for per-source audit scripts; five sources shipped without it and none of them needed it. Re-register if the trigger becomes concrete. | Visual audit |
| ~~C-195~~ | ~~4~~ | ~~37 falsification test files accumulated without curation (3,129 lines)~~ | Demoted to tech-debt backlog 2026-06-19 (no correctness risk, single-developer scope) | — |
| C-173 | 4 | Hetzner server memory headroom (CPX42 + swap) | CPX42 RSS usage during full pipeline run exceeds 80% of available RAM (observed during WDI pilot) | Server hardening |
| C-164 | 3 | Cross-layer WET debt: 6 sources replicate patterns across all 4 layers — **trigger fired** | Before WDI integration or next data source | WET-before-DRY |
| ~~C-156~~ | ~~4~~ | ~~ACLED temporal range mismatch — zero-fill before 2020 in assembled grid~~ | Resolved 2026-06-26 (#266): `first_valid_acled_month_id` in provenance + `load_dataset()` pre-coverage UserWarning (ADR-047) | Assembly temporal alignment |
| ~~C-265~~ | ~~2~~ | ~~SHDI harvest missing from `refresh_pipeline.sh` — status page RED, data never collected~~ | Resolved 2026-06-10 (commit cd23624: harvest_shdi.py added to refresh_pipeline.sh line 173) | Pipeline completeness |
| ~~C-264~~ | ~~3~~ | ~~Factory/models partition boundary drift — 4 alignment tests failing~~ | Resolved 2026-06-14 (commit cd23624: partition boundaries updated in defaults.py lines 92-94) | Cross-repo alignment |
| ~~C-266~~ | 4 | ~~Flaky `test_latest_harvest_wins` — filesystem timestamp resolution~~ | ~~Full suite run where both test Parquet files created in same second~~ | ~~Test reliability~~ |
| ~~C-267~~ | ~~2~~ | ~~event_store.py crash-safety and concurrency untested — system of record at risk~~ | Resolved 2026-06-18 (6 characterization tests, #195) | Data soundness |
| ~~C-268~~ | ~~3~~ | ~~gaul_admin.py has zero test coverage — 7-feature spatial join untested~~ | Resolved 2026-06-19 (4 spatial join characterization tests, #211) | GAUL data integrity |
| ~~C-269~~ | ~~3~~ | ~~event_validation.py validate_events() and compare_snapshots() — zero direct tests~~ | Resolved 2026-06-18 (8 characterization tests, #196) | Data soundness |
| ~~C-270~~ | ~~3~~ | ~~_rotate_ledger() has zero tests — provenance rotation bug could destroy audit history~~ | Resolved 2026-06-18 (5 characterization tests, #197) | Provenance |
| ~~C-271~~ | ~~4~~ | ~~compute_file_digest() has zero direct tests~~ | Resolved 2026-06-26 (#281): 8 direct tests (Green/Beige/Red) covering determinism, hex length, content equivalence, empty file, multi-chunk, missing file, directory, binary content | Provenance |
| ~~C-272~~ | ~~4~~ | ~~TemporalConfig CIC Section 6 failure modes untested~~ | Demoted to tech-debt backlog 2026-06-10 (standard __post_init__ pattern, loud failure) | — |
| ~~C-273~~ | ~~4~~ | ~~snapshot_storage.py has no dedicated tests~~ | Demoted to tech-debt backlog 2026-06-24 (exercised indirectly, single-file, mechanical) | — |
| ~~C-274~~ | ~~4~~ | ~~tagging.py has only 1 test — no edge cases~~ | Demoted to tech-debt backlog 2026-06-12 (no correctness impact on data pipeline; thin metadata annotation layer) | — |
| ~~C-275~~ | ~~4~~ | ~~raster_io.py has only 1 test — no error path coverage~~ | Demoted to tech-debt backlog 2026-06-12 (exercised end-to-end by GHS-POP/GHS-BUILT-S tests; loud failures) | — |
| ~~C-276~~ | ~~4~~ | ~~UCDP candidate/dot9 per-version fetch failure modes untested~~ | Resolved 2026-06-26 (#283): 10 per-version tests (5 candidate + 5 dot9) covering not_served, all_cached, mixed outcomes, validation failure isolation, network errors | UCDP resilience |
| ~~C-277~~ | ~~4~~ | ~~check_disk_space() RuntimeError path untested~~ | Demoted to tech-debt backlog 2026-06-10 (simple utility, loud failure, zero data risk) | — |
| ~~C-278~~ | ~~4~~ | ~~ConsolidationResult / ViewpointResult no frozen-mutation tests~~ | Demoted to tech-debt backlog 2026-06-10 (testing Python machinery, zero correctness risk) | — |
| ~~C-279~~ | ~~4~~ | ~~land_mask.py has zero red tests~~ | Demoted to tech-debt backlog 2026-06-12 (downloaded once, cached permanently; loud HTTP failures; minimal surface) | — |
| ~~C-280~~ | ~~4~~ | ~~skip.py corrupted provenance.json / .zattrs untested~~ | Resolved 2026-06-26 (#282): 8 corrupted-input tests (assembly + export) covering empty provenance, malformed JSON, missing keys, null digests, malformed .zattrs | Artifact consistency |
| ~~C-281~~ | ~~4~~ | ~~No SHDI CIC — only source without governance document~~ | Resolved 2026-06-11 (ShdiViewpointConfig.md written) | Documentation |
| ~~C-282~~ | ~~3~~ | ~~V-Dem and SHDI bypass shared temporal module — ADR-014 P5 claim false for 2 of 4 builders~~ | Resolved 2026-06-14 (PR #169 commit 85601ec: V-Dem and SHDI migrated to shared temporal.py) | Doc/code consistency |
| ~~C-283~~ | ~~3~~ | ~~V-Dem viewpoint reads GAUL admin crosswalk — cross-source dependency violates ADR-014 P6~~ | Resolved 2026-06-14 (PR #169 commit 85601ec: ADR-014 P6 rewritten to allow reference source deps) | Doc/code consistency |
| ~~C-284~~ | ~~4~~ | ~~ACLED event_type_filter implemented but absent from ADR-028~~ | Resolved 2026-06-14 (PR #169: ADR-028 line 56 clarified event_type_filter) | Doc/code consistency |
| ~~C-285~~ | ~~3~~ | ~~No process lock prevents concurrent pipeline runs — data file overwrites possible~~ | Resolved 2026-06-14 (commit 428e479: flock in refresh_pipeline.sh lines 136-142) | Pipeline safety |
| ~~C-286~~ | ~~3~~ | ~~UCDP as implicit temporal anchor — source data silently dropped if UCDP contracts~~ | Resolved 2026-06-26 (#266): ADR-047 declares UCDP temporal anchor + `first_valid_*_month_id` provenance fields + consumer warning | Assembly temporal alignment |
| C-287 | 3 | Assembly channel order is positional — hardcoded offsets fragile if feature counts change | Source adds/removes a feature, assembly channel offsets shift silently — re-tiered 4→3 2026-07-15: WDI (10th source) makes the trigger near-term (FM-3, 2026-07-13 review) | Assembly maintainability |
| ~~C-288~~ | ~~2~~ | ~~No cross-layer schema contract tests — viewpoint column rename silently breaks compilation~~ | Resolved 2026-06-15 (tests/test_cross_layer_contracts.py: 24 tests covering all 6 sources) | Cross-layer verification |
| ~~C-289~~ | ~~3~~ | ~~cell_generator.py has zero characterization tests — spatial backbone unpinned~~ | Resolved 2026-06-18 (6 characterization tests, #198) | Test coverage |
| ~~C-290~~ | ~~3~~ | ~~datafactory_query has 25% module coverage — consumer API mostly untested~~ | Resolved 2026-06-24 (RemoteConfig, PARTITIONS, country_month tests, #237) | Test coverage |
| ~~C-296~~ | ~~3~~ | ~~grid_from_feature_frame has zero tests — 89-line consumer-facing adapter untested~~ | Resolved 2026-06-24 (8 standalone Green/Beige/Red tests, #236) | Test coverage |
| ~~C-297~~ | ~~3~~ | ~~Assembly has zero Red team tests — partial-flag footgun unguarded~~ | Resolved 2026-06-24 (8 Red/Beige tests in test_assemble.py, #235) | Test coverage |
| ~~C-291~~ | ~~3~~ | ~~Conservation assertions use np.nansum() — NaN exclusion weakens partition invariant~~ | Resolved 2026-06-24 (assert_no_unexpected_nan pre-check in _conservation.py, #258) | Count conservation |
| ~~C-292~~ | ~~3~~ | ~~Fuvahmulah-signature cells unverified — distance discriminator proven unreliable~~ | Resolved 2026-06-19 (3 pgids verified in classification JSON, #211) | GAUL data integrity |
| ~~C-263~~ | ~~3~~ | ~~Assembly finally block `mkdir` outside `contextlib.suppress` — can mask original exception~~ | Resolved 2026-06-10 (removed redundant mkdir — append_ledger_entry handles directory creation internally) | Ledger reliability |
| ~~C-299~~ | ~~4~~ | ~~ADR-048 §5 claims `_SOURCE_DISPLAY_NAMES` deleted but it still exists~~ | Resolved 2026-06-28 (commit c45b919: ADR-048 §5 corrected to say `_SOURCE_DISPLAY_NAMES` retained) | ADR-003 compliance |
| ~~C-300~~ | ~~4~~ | ~~Zarr path returns empty `source_features` — pre-coverage warnings silently skipped~~ | Resolved 2026-07-15 (#325, PR #331: zarr attrs mirror npy sidecars; live after next export) | Query layer resilience |
| C-301 | 3 | Conservation no-op for direct callers without `feature_agg_types` — ADR-040 regression. 2026-12-01: the trigger occurred once, in `write_country_month` (now `sum_unit_tables`, #725) (#679), which passes the store's declared types and refuses a store without them; still open for any other direct caller | New consumer calls `grid_to_country_month()` directly without `feature_agg_types` | Aggregation correctness |
| ~~C-302~~ | ~~4~~ | ~~Inline prefix check in excluded-cell warning — 4th ADR-003 pattern survived epic~~ | Resolved 2026-07-15 (#325, PR #331: declared-extensive membership; xfail stub now passes) | ADR-003 compliance |
| ~~C-309~~ | ~~4~~ | ~~Main/development divergence blocks ff-only merge~~ | Resolved 2026-06-29 (merged main into development, topology restored) | Deploy procedure |
| ~~C-310~~ | ~~4~~ | ~~Deployment guide omits merge-main-into-development step~~ | Resolved 2026-06-29 (added step 1 to deployment procedure) | Deploy procedure |
| ~~C-311~~ | ~~2~~ | ~~DGP ordering check contradicts observed UCDP data — blocked v26.1 harvest~~ | Resolved 2026-07-02 (ordering check moved to warn-only, verified on real v25.1 data) | Data soundness |
| ~~C-312~~ | ~~2~~ | ~~ACLED store carried 2x duplicates — cryptic conservation crash~~ | Resolved 2026-07-02 (store rebuilt + uniqueness guard with remediation message) | Data soundness |
| ~~C-313~~ | ~~2~~ | ~~Hardcoded end-year defaults in 9 pipeline scripts — ACLED 2026 silently clipped~~ | Resolved 2026-07-05 (dynamic current-year defaults + regression test banning hardcoded --end-year) | Data soundness |
| ~~C-314~~ | ~~2~~ | ~~ACLED January 2026 fatality sum 3-4x typical — unverified anomaly served to consumers~~ | Resolved 2026-07-15 (#320: verdict REAL — Jan 8-9 Iran crackdown; falsification audit SURVIVED 5/5; UCDP corroborates) | Data soundness |
| ~~C-315~~ | ~~3~~ | ~~source_features readers scan top-level provenance but real assembly nests under "sources" — pre-coverage warnings never fired on real data~~ | Resolved 2026-07-19 (both readers scan both levels + real-shape regression test; caught by verify_consumer_contract's first server run) | Data soundness |
| ~~C-316~~ | ~~3~~ | ~~Standalone writer scripts bypass the pipeline flock — manual export collided with cron assembly~~ | Resolved 2026-07-22 (#353/PR #359: hold_pipeline_lock in 9 writers, refuse-fast + --force-no-lock; live drill named holder PID) | Pipeline safety |
| ~~C-317~~ | ~~3~~ | ~~SIGKILL bypasses ERR+EXIT traps — no failure ping on OOM kill~~ | Resolved 2026-08-10 by live drill: throwaway check (5 min period / 1 min grace), `/start` then silence — flipped DOWN with *Last Ping Type: Started*, e-mail delivered. Detection latency ~32 days → the grace window. Status page on SIGKILL is a separate matter (C-338) | Operational monitoring |
| C-318 | 4 | Data server basic-auth password crosses the wire in cleartext (HTTP, no TLS) — **partially fired** (6 logins as of 2026-07-31, all trusted circle) | Before adding external consumers or serving anything beyond courtesy-protected research data | Server hardening |
| ~~C-319~~ | ~~2~~ | ~~In-process writer main() in tests holds the production pipeline lock for pytest lifetime — 42 suite errors on every full run since v1.8.1~~ | Resolved 2026-07-27 (test_consumer_provenance sets VIEWS_PIPELINE_LOCK_HELD=1 around in-process main(); full suite green) | Test infra |
| ~~C-320~~ | ~~3~~ | ~~Deploy-gate falsification tests fail in CI (shallow checkout breaks merge-base; no GH_TOKEN breaks gh) — CI red on every branch, releases merged unnoticed~~ | Resolved 2026-07-27 (gates skip with reason where the environment cannot answer; still enforce locally) | Test infra |
| ~~C-321~~ | ~~4~~ | ~~Remote-zarr 401 escapes as raw aiohttp ClientResponseError — documented PermissionError contract broken (ClientResponseError is not an OSError)~~ | Resolved 2026-07-27 (non-OSError 401s mapped to PermissionError + netrc hint; found by TestPyPI clean-room rehearsal) | Query resilience |
| ~~C-322~~ | ~~3~~ | ~~GDL token leaks into crash tracebacks — requests embeds the full ?token= URL in exception messages, which land in refresh.log~~ | Resolved 2026-07-28 (#369 audit: credential-redaction at the shared HTTP layer; UCDP/ACLED/netrc flows verified clean) | Credential hygiene |
| ~~C-323~~ | ~~4~~ | ~~Five team passwords in cleartext at rest on the server (`~/team_passwords.txt`)~~ | Resolved 2026-08-23: operator confirmed the five were distributed; file `shred -u`'d and absence verified in the same command. Identity checked before deletion — 5 lines, all five logins, **without printing any value**. Note the entry's own date was wrong: mtime was **Jul 29**, not the 2026-07-31 it claimed | Server hardening |
| ~~C-324~~ | ~~3~~ | ~~GDL token unrotated after the C-322 leak~~ | Resolved 2026-08-01: token rotated and the leaked one **revoked** at GDL (one-token-per-account forced it), replacement verified live; server on v1.11.0 so the leaking harvester is gone; the log itself was destroyed by C-339 | Credential hygiene |
| C-325 | 4 | CI tests pandas 2.3.3 while a fresh consumer install resolves pandas 3 (cap removed with the extra; suite verified green on 3.0.5) | Before the next release, re-run the suite under the then-current pandas 3.x | Dependency policy |
| C-326 | 4 | The `[pandas]` extra gates nothing — xarray is the real pandas carrier; the fail-loud `ImportError` paths are unreachable until it leaves | When #381 resolves: go makes the extra real and the error paths live; no-go makes it vestigial | Dependency policy |
| C-327 | 4 | A Caddy basic-auth password was published in git history — **credential verified dead (401)**, password pattern exposed | Next rotation of the `views` password, or retiring the shared account for per-user logins; also check future post-mortems for quoted credentials | Server hardening |
| C-328 | 4 | HEAD re-publishes the admin username the 2026-07-27 go-public redaction removed, plus two colleagues' shell accounts | Next edit to `technical_risk_register.md` — placeholders + a pre-commit guard so the policy is enforced, not remembered | Server hardening |
| ~~C-329~~ | ~~3~~ | ~~The PyPI-publishing job runs unpinned third-party actions while holding OIDC publish rights~~ | Resolved — **found stale 2026-08-21 (#462), not fixed by it**: `publish_package.yml:30,33` already carry full SHAs (`actions/checkout@11d5960a…`, `astral-sh/setup-uv@d4b2f3b6…`). The fix shipped with #388's SHA-pin item and the entry was never closed | Supply chain |
| ~~C-330~~ | ~~4~~ | ~~Rotation undocumented; file mode inferred, not observed~~ | Resolved 2026-08-03 on the server: the config pointed at `/root/...`, a path the pipeline left months ago, and `missingok` made it exit successfully every night. Path fixed, `monthly`, `create 0640`, `su views-deploy`; verified by dry run. Mode observed: was 644, now 640 | Server hardening |
| C-346 | 4 | Four copies of `test_version_not_already_tagged` use a conditional `xfail` that reads as rigorous and is circular — the test runs only when the version is untagged, then asserts it is untagged. Measured green in every reachable state | **Before trusting any `xfail`-marked test as a gate**: name the state that makes it fail. If none does, it is decoration | Test infra |
| C-345 | 2 | Verification tooling reported a green suite that was red, twice in one session — a piped `pytest \| tail; echo $?` yields the pipe's status, and a task notification reported "exit code 0" for a run that exited 1 | **When capturing a long-running check's result** — piping it, backgrounding it, or reading a notification instead of an unpiped `$?`. Redirect to a file, capture `$?` unpiped, and grep `^FAILED` as a second reader | Test infra |
| ~~C-344~~ | ~~2~~ | ~~`views-deploy`'s `~/.profile` was mode 644 inside a 751 home — every harvest credential (`UCDP_API_TOKEN`, `ACLED_*`, `GDL_API_TOKEN`, `HEARTBEAT_URL`) readable by all four accounts, continuously~~ | Registered and resolved 2026-08-10 (#432): `chmod 600`, verified unreadable from a second account and still readable by the owner. Rotation considered and **declined** by the operator 2026-08-10 — a judgement about who holds the three accounts, not evidence of non-access; revisit if a new shell account appears (C-88) | Credential hygiene |
| ~~C-331~~ | ~~4~~ | ~~`HEARTBEAT_URL` capability URL passed on the curl command line — readable via `/proc`~~ | Resolved 2026-08-10 (#423): all three pings take the URL on stdin via `-K -`; drilled with a canary and a negative control. The entry's own suggested unquoted form was superseded — it truncates at whitespace and sends anyway. **Deployed and exercised on the host 2026-08-13** with v1.12.0: all three sites verified in the checked-out script, and `curl -K -` itself run on the box — a deployed-but-rejected form would have silenced every ping behind `|| true`, so shipping the fix and running it are different claims (C-322/C-324) | Operational monitoring |
| C-332 | 3 | Credential redaction incomplete — `_redact_url` ignores URL userinfo, `zarr_path` interpolated raw into 7 messages, netrc exceptions log contents, `BasicAuth`/`_TokenState` reprs | **Before interpolating any URL, path, or credential-bearing value into a log line or exception message** — that is the act that creates the exposure, not editing these files | Credential hygiene |
| C-334 | 3 | Removing a runtime dependency from a published library breaks dependents relying on it transitively — caught pre-release (matplotlib/views-hydranet) | **Before removing any runtime dependency**, grep sibling repos for module-level imports; "nothing under src/ imports it" is not sufficient evidence | Dependency policy |
| ~~C-335~~ | ~~2~~ | ~~Nothing watches the data-serving path — green while every consumer gets nothing~~ | Resolved 2026-08-03: Better Stack monitor live and verified (Up, ~27ms, test alert delivered) + serving-freshness.yml for the content half | Operational monitoring |
| C-336 | 4 | Governance docs drift against a world that changed elsewhere — ADR-006/ADR-010 cite `lab_grid/`, a package **views-metric-lab deleted** (their 6e1a34d); 10 line-number citations, 3 already pointing at blank lines | **Before citing code in any ADR or CIC**: cite the symbol, never the line; and before calling a cross-repo reference stale, check the sibling repo — `audit_data_parity.py` looked dead and is not | Documentation drift |
| ~~C-337~~ | ~~2~~ | ~~A loose dependency floor **froze** an estimator version: `views-frames>=1.0` let `uv.lock` pin 1.0.0, so every CI run since June tested against pre-amendment MAP/HDI semantics~~ | Resolved 2026-08-21 (#462). Floor raised to `>=1.10.2` and `uv.lock` moved; `tests/test_views_frames_floor.py` guards the declared floor; and the residual this entry stayed open for — *nothing checks the other floors against what their locks chose* — was closed by `tests/test_dependency_floors.py` (#430), which checks every runtime floor against every resolution in the lock | Dependency policy |
| C-365 | 2 | C-337's successor: the floor-versus-lock guard asks whether the **lock** left the floor, never whether **upstream** left it, so an `ALLOWED_AT_FLOOR` exemption reading "the floor IS the latest release" stayed green for ten weeks while views-frames published 1.11.0, 2.0.0 and 3.0.0 and this repo's lock sat frozen at 1.10.2 | **Fired** 2026-11-02 (#527) — the frozen cap made views-datafactory the last constraint holding views-frames below 3.0.0, and the forecast lane silently resolved the reconciler that loses 2.9–7.3% of fatality mass. Re-fires whenever any entry is added to `ALLOWED_AT_FLOOR`, and on any dependency whose cap excludes the current major | Dependency policy |
| C-338 | 4 | Freshness detection depends on a GitHub-scheduled workflow, not the monitoring vendor — Better Stack's free tier cannot do content checks. GitHub may delay cron under load, so notice of stale data can slip a day | **If freshness notice ever needs to be prompt, or if the Better Stack plan is upgraded**: move the content check to a keyword monitor (matching status cells, NOT page text — see below) and retire the workflow | Operational monitoring |
| C-339 | 3 | **Incident 2026-08-03:** an assistant-authored multi-line heredoc, pasted into a terminal that joined the lines, made `tee` treat the log path as a second output file and **destroyed `refresh.log`** (528 KB → 150 B) as root. Unrecoverable | **Before giving any human a command to paste** — if it spans more than one line it is unsafe (terminals join wrapped lines, and the joined form is often still valid shell); if it runs as root, ask what it writes to when mis-parsed | Operational safety |
| C-340 | 3 | Auto-merge fails silently two ways: `gh pr merge --auto --<method>` refuses to change the method on an already-armed PR (nearly put a squash on `main`), and pushing to a branch whose PR already merged orphans the commit with no error | **Before arming a non-default merge method**, read `auto_merge.merge_method` back; **before any follow-up push to a PR branch**, check `merged` first or use a new branch | Operational safety |
| ~~C-341~~ | ~~4~~ | ~~Deploy gates only run where someone types pytest — C-320's fix made them skip-with-reason in CI, so they assure only whoever runs the suite at the right moment | **When adding a deploy gate, or relying on one for release assurance:** ~~ | Resolved 2026-08-11 (#424 gave the answerable gates a scheduled runner; #425 deleted the one that could never answer and replaced it with a publish-time guard) | Test infra |
| ~~C-342~~ | ~~3~~ | ~~A stale committed `uv.lock` is invisible — `uv sync` (ci.yml:24,42,60,99) rewrites it in place, so CI goes green on a lock that does not match the committed `pyproject.toml` and the stale one stays in git~~ | Resolved 2026-08-11 (#424): `uv lock --check` in the `test` job, before `uv sync`; drilled both directions and the ordering is itself guarded by `tests/test_ci_gates.py` | Dependency policy |
| C-343 | 2 | Writing `~/.views-deploy-tag` is not deploying — the server ran v1.10.0 for five days while the tag file said v1.11.0 and views-frames stayed at the frozen 1.0.0. The in-script `git checkout` cannot fix the running script (bash has buffered it) and never runs `uv sync` | **At the next release** — deploy with all four `server_quickref.md` blocks, the fourth being the verification that tag file, `git describe --tags` and installed distribution all name the same version | Deployment |
| C-347 | 3 | The required CI check exercises a different raster decoder than production — since the 3.11 floor the lock forks, so `test` decodes with `imagecodecs 2026.3.6` while the server uses `2026.5.10`. `test-py313` covers the production line but is **not a required check**, and a red nobody must satisfy is ignorable | **Fired and actioned 2026-08-13.** `test-py313` reported green on `development` and on `main`, and was then added to the required-status-check lists on both (readback verified). Re-opens if the job is renamed or the requirement dropped | Test infra |
| C-348 | 3 | Nothing asserts which Python the production server runs, and the floor now admits one that installs a **different raster line**. `preflight.py`, `check_health.py` and `refresh_pipeline.sh` contain no `sys.version_info` check of any kind. Created by #443 — this risk did not exist under `>=3.12`. **Measured 2026-08-13: the host runs Python 3.12.3 (Ubuntu 24.04's system interpreter), so it resolves `tifffile 2026.5.15` / `imagecodecs 2026.5.10` — the current fork.** Reassuring, and it is an accident: the guide said "Install Python 3.10+" and this distro happened to hand it 3.12. Still OPEN because one observation is not an assertion | **At the next server provisioning, Python upgrade on the Hetzner host, or any runbook edit that says `apt install python3`** — pin the interpreter explicitly and record which raster fork it resolves | Server hardening |
| ~~C-349~~ | ~~4~~ | ~~A config value restated in prose has nothing binding it back~~ | Merged into C-336 on 2026-11-21 (`/review-rr strategic`) — identical mechanism, a value restated with nothing binding the copy to the declaration; C-336 covers code citations, this covered config values | — |
| ~~C-350~~ | ~~3~~ | ~~`release-topology.yml` ran **nothing** for two days: `git branch -f main origin/main` is refused when `main` is the checked-out branch, which it always is on `release`/`schedule`. The job died at step 3 of 13, skipping the deploy gates and the step that closes the tracking issue. Its own guard asserted the step *exists* and *precedes* the gates — both true throughout | Resolved 2026-08-18: fixed in #451, promoted in #452, verified by dispatch **and** by the 06:25 scheduled run; the procedural residual is now step 0b of `publishing_to_pypi.md` §C | Test infra |
| ~~C-351~~ | ~~3~~ | ~~`serving-freshness.yml` failed every run of its existence — ten runs, ten failures from 2026-08-03. `gh` infers the repo from the git remote and the job has no `actions/checkout`, deliberately, so every `gh issue` call died~~ | Resolved 2026-08-12 (#440): `GH_REPO: ${{ github.repository }}` supplies the input that was missing; verified by the workflow's first successful run. **Registered retroactively 2026-08-18** — the ID was cited in commit `8c8d897` and the v1.12.0 release notes but never entered here | Operational monitoring |
| ~~C-352~~ | ~~3~~ | ~~`last_valid_month_id` is UCDP-scoped but generally named~~ | Merged into C-355 on 2026-11-21 (`/review-rr strategic`) — one defect with two faces: the boundary is both UCDP-scoped and inferred rather than declared, and both faces reach views-postprocessing's fabricated-month split | — |
| C-353 | 2 | **Area-majority ranks candidate GAUL polygons in square degrees, not area** (`generate_area_majority_gaul.py:157-172`). Measured 2026-08-21 over every cell above 55°N: **9 of 3,591 border cells flip** under true area. All nine are in the FAO delivery. Eight differ at `gaul2_code` only, one also at `gaul1_code`, **none at `gaul0_code`** | **Before any correction of `data/raw/gaul_admin/*.parquet`** — views-postprocessing's `test_gaul_lookup_fidelity.py` breaks loudly on a changed digest and step 4 of their correction procedure (who tells FAO, on what notice) is still open. Also when GAUL is next reharvested, which reruns the same ranking | Compilation |
| ~~C-354~~ | ~~4~~ | ~~Nine test modules patch `datafactory_http.retry.requests.request` directly — 63 sites~~ | Demoted to tech-debt backlog 2026-11-21 (`/review-rr strategic`): test-churn cost, no correctness impact, and the trigger is a refactor nobody has scheduled. Re-register when a `Session` or transport wrapper is actually proposed | — |
| C-355 | 3 | **The published observation boundary is inferred from non-zero sums, not declared by the harvest** (`export_zarr.py:280-296`). A genuinely all-zero month reads as unobserved; a **partially-reported month reads as complete**. Measured: the 2026-08-21 export declared `last_valid_month_id = 560` — the month it ran in. views-postprocessing uses this value to mark months **fabricated in the FAO delivery** | **Before any consumer builds logic on `last_valid_month_ids`** (published by ADR-052), or when views-postprocessing answers C-352 — whichever first. The declared bounds already exist in the ingestion ledgers: `ucdp_candidate.max_date_start`, `acled.max_date`, `shdi.year_range` | Consumer contract |
| C-356 | 3 | **UCDP `where_prec >= 4` events are geocoded whole into one cell — measured live 2026-09-02.** Cell **148759 (Mekelle, Tigray) holds 121,915 in its peak month and 273,035 across the war window; 96.1% of all state-based fatalities in its 5x5 neighbourhood**, against a panel 99.99th percentile of 255. ADR-049 **did** ship the mirror strategy opt-in with parity default, and production uses parity. **The default is spread across three files that must stay aligned** — `viewpoint_config.py` says `proportional`, `profiles.py` overrides to `passthrough`, `refresh_pipeline.sh` passes no `--profile` | **Before changing any one of the three:** `spatial_distribution_strategy`'s default in `viewpoint_config.py`, the `production_parity` profile in `profiles.py`, or the `build_viewpoint.py` invocation in `refresh_pipeline.sh`. Any single edit silently changes delivered values. (**Fired and actioned 2026-11-10**: the pipeline moved to `kgi_kti_activity` under ADR-053's amendment, and `refresh_pipeline.sh` now names the profile once in a variable the compile step reads. See the entry's 2026-11-10 correction for the downstream tripwire this trigger used to misname.) | Viewpoint |
| ~~C-357~~ | ~~4~~ | ~~UCDP's temporal assignment is a swappable strategy; ACLED's is a hardcoded one-liner~~ | Demoted to tech-debt backlog 2026-11-21 (`/review-rr strategic`): correct today, asymmetry only, and the trigger needs ACLED to gain multi-day events — which its event model forbids. Re-register if ACLED's event model changes | — |
| C-358 | 4 | **This register is public and nothing screens what it cites from sibling repositories.** On 2026-09-08 a C-353 amendment published `managers/api.py` line numbers from **views-faoapi, which is private**, into this register and a public issue. Corrected the same day. **15 of the 32 views-platform repositories are private**, and this register cites siblings constantly | **Before citing a views-platform repository by file path in this register or a public issue, check it against the visibility list in the entry.** Also when any repository changes visibility, or a new private one is added | Disclosure hygiene |
| C-359 | 3 | **A short ACLED harvest is recorded as `outcome: "success"` — `n_events` is written to the ingestion ledger and never read back.** `compare_snapshots()` computes `n_removed` and discards it; no aggregate count check exists on the path. A *zero*-event year fails loud; any non-zero shortfall does not. Worst case is the current year, re-fetched every run: the short snapshot overwrites the good one and the next run finds it digest-consistent, making the truncation the cached truth. ADR-027 exists because this happened to UCDP (335,918 of 384,918) | **Before the next change to how any harvester terminates a fetch** — pagination, retry or cache logic. Also if ACLED's envelope starts reporting `total_count`, which would make ADR-027's existing rule applicable (see C-153) | ACLED data integrity |
| C-333 | 4 | UCDP's custom auth header survives a cross-host redirect (`requests` strips only `Authorization`) — credential egress, not log leakage | **Before the next harvester auth review**, or if UCDP announces a host or redirect change — whichever is first | Credential hygiene |
| C-360 | 4 | **A 429 is now waited out per request, but nothing bounds the wait across a run.** The per-request wait is capped (≤100s, two attempts), so a single request cannot stall. The pipeline-wide total is linear in request count and bounded only by the healthchecks.io grace window — ACLED alone walks ~30 years. Successor to resolved C-72, which fixed the classification without adding a budget | **Before harvest concurrency is raised above 1**, or the first run whose wall clock exceeds the monitoring grace window. Same family as C-70 — decide whether the two merge rather than both staying deferred | HTTP resilience |
| C-361 | 3 | **The export's `scan` phase reads the whole 37.355 GB grid once per feature — 79 passes, 2.951 TB from the block device — to collect 1/79 of it each time.** The feature axis is contiguous, so `grid[:, :, :, i]` strides 316 bytes and uses 51.9 of every 4096-byte page (**1.27%**). Measured 8,434.2s, 47.5% of the export; `utime/wall = 0.0198`, so 98% of the phase is moving bytes and 2% is arithmetic. Cost is **O(F²)** in feature count. This is #501's missing *why* for `scan`; the remedy (traverse once, ~165s projected) is deliberately not implemented | **Before the 10th source's features enter the grid** (WDI, 20–50 features — same trigger as C-29): at ~120 features this code reads ~6.8 TB and `scan` alone passes 5 hours. Also before any RAM purchase is costed against export time | Export cost |
| C-362 | 4 | **The server was rescaled on 2026-05-28 and the rescale was never recorded, so two ADRs reason from a hardware premise that is false.** Measured 8 vCPU / 16 GB RAM / 16 GB swap against a documented 4 vCPU / 8 GB. ADR-030:82 justifies the Rust raster path on *"memory predictability. The production server has 8 GB RAM"*; ADR-035:140 concludes *"No OOM risk"* for V-Dem's ~4.1 GB from the same figure. Neither conclusion is shown wrong — only its stated premise. Demonstrated cost: #516's hypothesis was written against 8 GB and would have answered a RAM-purchase question from a 4.7× overcommit that is really 1.17× | **Before any analysis, ADR or purchase decision rests on the server's RAM or vCPU figure**, and at the next rescale. Re-check ADR-030 and ADR-035 on their merits rather than assuming they survive | Hardware premise |
| C-364 | 3 | **Corrected 2026-11-21: this measures the retired `production_parity` profile, not the served store.** Under `source_distribution_map={"annual": "date_end_only"}` a UCDP annual event's whole date span is booked to its `date_end` month, so a 365-day episode becomes one cell-month. Production has built `kgi_kti_activity` since 2026-11-10, where `source_distribution_map=None` and apportionment is activity-weighted (ADR-053), so **no figure in this row is a property of what is served.** Measured: cell 148759 month-id 504 holds **113,395**, of which **113,368 is a single event** spanning all of 2021 (UCDP 463131, `where_prec=5`, `date_prec=5`). In a 457–504 window, **4 cell-months carry 37.4% of all `ged_sb_best` mass** and no feature distinguishes them — the 79 delivered features carry no `date_prec`/`where_prec`. C-356 asserted the temporal axis *was* corrected; it was not, under that profile | **Before quoting any number in this row as a property of the served store** — re-measure against `kgi_kti_activity` first. The original trigger (**when the delivered partition is extended past month-id 504** — UCDP 463137 (**121,848**, Aug–Oct 2022) lands in the same cell at month-id 512–514, larger than the one already there. and before any change to the three-file distribution default, see C-356) is retained in the entry | UCDP imprecision |
| C-363 | 4 | **`logs/pipeline_duration.json` is written only on the success path, so after a failed run it still reports the previous success.** `refresh_pipeline.sh:336-341` writes it after the failure sentinel is cleared; a failure leaves the last good file untouched. Two operator-facing guides send an operator to it by name. The embedded `finished` timestamp is the only thing separating stale from fresh, and nothing prompts the reader to check it | **Before the duration record is used to answer whether a run got slower, or how far a failed run got** — the 21 October abort left the September duration standing as the newest answer | Operational observability |
| C-366 | 3 | **Trigger fired 2026-11-10 and was not honoured; corrected 2026-11-21.** The retired `production_parity` profile dropped 43,933 UCDP events carrying 785,626 fatalities — 22.6% of what *that profile* delivered — via `exclude_where_prec=(4, 6)`, while **country-or-larger (5) passed through whole** to its centroid cell — the class that produces C-356's and C-364's artifacts. ADR-049:29 documents the filter and ADR-049:81 says it *"loses real deaths"*; **neither ever stated how many.** Measured 2026-11-06: 36,608 of the dropped events were state-based. **The served store does not drop them:** `kgi_kti_activity` sets `exclude_where_prec=()`, this entry's own table shows that profile carrying all 415,991 events and 4,258,880 deaths, and an independent measurement by another session on 2026-11-21 found 99.8% of GED v26.1 fatalities present | **Fired, unnoticed (C-336).** The trigger read *"before the production profile is switched away from `production_parity`"*; the switch happened 2026-11-10 and nobody checked it. What remains: before any statement that this repository's UCDP totals match UCDP's own, and before quoting +22.6% anywhere — it is not a property of the served store | UCDP imprecision |
| C-367 | 4 | **The production temporal strategy reports 96 deaths that appear in no version of the source.** `ceil_split` assigns `ceil(best/span)` to every spanned month, so a 7-death, 3-month event is delivered as 9. Measured 2026-11-06 against the per-event source maximum: **74 events over the ceiling, 96 invented deaths** live in production; both apportioned profiles measure **zero**. Documented in the strategy's own docstring as *"may inflate totals"* — what did not exist was the number, or any guard that would notice | **Before a conservation guard is added that bounds delivered per-event totals by the source** — it goes red on the current production path, and the cause is this, not a new defect. Also before any claim that the pipeline conserves fatality mass end to end | UCDP imprecision |
| ~~C-368~~ | ~~1~~ | ~~**The spatial allocator's chosen cell never reached delivered data — in any release.** `spatial_distribution.proportional` records its decision by rewriting `priogrid_gid`; `grid_compilation._place_events` re-derived the cell from `latitude`/`longitude`, which the allocator leaves at the source centroid, and `_required_columns` did not even load the column. Every allocated row returned to the cell it came from. Measured 2026-11-12: **1,128,236 deaths across 60,105 events, 26.49% of all UCDP fatality mass**; 97.3% of the mass at `where_prec=6`, collapsing 6,896 chosen cells into 91. Totals conserve under relocation, so none of the four conservation boundaries could see it. ADR-015:102-106 chose `priogrid_gid` in June 2026 and nothing implemented it; `PregriddedCompilationConfig.pgid_field` already did exactly this for the pregridded sources~~ | **RESOLVED 2026-11-21 (#607).** Fixed by #562; the entry stayed open only because its trigger said the proving guards skipped in CI until #550 landed, and #550 closed 2026-11-12. Confirmed against CI run 44920182095's own skip list, and by mutation | UCDP imprecision |
| C-369 | 2 | **`CompilationConfig.date_field` defaults to a raw field while the temporal allocator writes `date_month`.** A caller taking the default on an allocated source collapses every distributed month onto the event's start month, conserving totals. Production survived only because `compile_grid.py`'s argparse default happens to be `date_month`. Closed inside this repository by `preflight.reject_ignored_allocation` plus an AST guard over every `scripts/` call site (#562); **the residual is an external library caller**, since `CompilationConfig` ships in the wheel and removing the default is a breaking change owed to a MAJOR. An auto-detecting default was rejected: inferring decision-relevant semantics is what ADR-003 forbids | **At the next MAJOR release** — make `date_field` required then. Until then, recorded as a strict xfail so that whoever makes the default safe is forced to remove the marker | UCDP imprecision |
| C-370 | 2 | **The viewpoint-to-compilation boundary is contracted by column name only — which is why C-368 survived four months.** 47 tests exercised spatial distribution and none called the compiler; `test_cross_layer_contracts.py` compares column *names*, so a field present in both layers and ignored by one passed, and its `UCDP_COMPILATION_COLUMNS` omitted `priogrid_gid` — the contract described the compiler rather than the requirement. ADR-045:57 certified this exact boundary as having no gap, because ADR-045:16 rules end-to-end invariants out of scope by construction. **2026-11-21 (#607): one seam is now covered, the mechanism is not — stays Tier 2.** `TestAllocationSurvivesCompilation` calls the compiler, runs in CI (confirmed against run 44920182095's skip list, where this module appears only as the deliberate C-369 xfail), and a mutation setting `declared = None` in `_place_events` turns five tests red, three of them in this class. That covers the `priogrid_gid` seam. What it does not do is make the next one automatic: `test_cross_layer_contracts.py` still compares column *names*, so a field present in both layers and ignored by one still passes, and ADR-045's 2026-11-12 amendment states the general rule — a decision a later stage could re-derive must be verified where the consumer reads — as doctrine with **no mechanical enforcement**. Nothing asserts that a new decision-carrying field got a consumer-layer check. Also unchanged: `TestAdr053ComposedGoldenCriterion` still never runs in CI, because `.gitignore` keeps its store and crosswalks out — the synthetic class covers the seam instead of it, not as well as it | **Before adding any further allocation strategy** — the guards cover the one seam that exists, not a second one. (the "#550 must land" clause is struck in the detail Trigger cell) | Testing |
| C-371 | 2 | **A short harvest of the newest annual release now deletes the previous release's rows for every event it is missing.** The annual supersession added in #595 cannot distinguish "UCDP withdrew this event" from "our harvest did not fetch it" — both look like an id present in the old release and absent from the new one, and both are dropped. Before #595 a short harvest left the old rows in place, which overcounted but preserved the data; after it, the same shortfall destroys it. The harvest guard in `ucdp_annual.py` raises only when a shortfall exceeds **both** 1% and 1100 events, so on a 416,968-row release a shortfall of up to ~4,169 events passes silently and then deletes up to that many old rows. Nothing goes red: the dropped rows are counted into `n_stale`, so the count-conservation check still balances exactly | **At the next annual release harvest** (UCDP publishes mid-year; v27.1 expected ~July 2027), and at any re-harvest of the current annual release after a partial or interrupted fetch | UCDP schema |
| ~~C-372~~ | ~~2~~ | ~~**Nothing in this repository compares a published total against the source's own published total.** The 2026-11-17 annual-supersession error ran for four and a half months in the served store and was found by an external reader comparing a number we mailed him to the number on ucdp.uu.se. Every ADR-040 conservation invariant held throughout, because conservation proves the pipeline did not corrupt the data and is structurally silent on whether the data should have been there at all (ADR-040 disclaims this itself). A multi-expert panel was convened on 2026-11-17 and produced four options — out-of-band comparison in the pipeline, a fail-loud assertion at viewpoint-build time, a manual runbook step, or a dated decision to do nothing — and **no option was chosen and no decision was recorded**, which is the state #597 exists to prevent being read as an oversight **RESOLVED 2026-11-22 (#628): option (A) chosen, recorded in ADR-040's amendment, implemented as `refresh_pipeline.sh` step 14.**~~ | ~~**Before the next statement to anyone outside this repository that our figures agree with a source's** — including the pending follow-up to the external reviewer. Also when the panel's four options are next weighed, whichever comes first~~ | Consumer contract |
| C-373 | 3 | **The external monitor polls the status page, not a data object — and nothing in this repository can tell whether that monitor still exists.** C-335 (resolved 2026-08-03) rested on a Better Stack check of `status.html` (unauthenticated, ADR-038) every 3 minutes. `status.html` is served from the same Caddy, but it is **not** what a consumer reads: a permissions change on the data directory, a broken route on the authenticated prefix, or an export that writes an unreadable file leaves the monitor green while every fetch fails. The monitor's existence is attested by one register sentence dated 2026-08-03 and by `monitoring.md`; if the account lapses or the check is deleted, nothing here notices — the same shape as the entry it resolves | **Before citing the Better Stack monitor as evidence that consumers can fetch data** — and whenever a release changes what is served or where it is written. First step is a two-minute look at the vendor dashboard to confirm the monitor is still live | Server hardening |
| C-374 | 4 | **Source-parity checking is one instance of drift detection and there is no second instance to generalise from.** `verify_source_parity.py` compares one source's published aggregate against ours. The same shape plausibly applies to ACLED, V-Dem, SHDI, GHS-POP and GHS-BUILT-S, and to other references for UCDP itself — but one implementation is evidence of one case, not of a pattern, and these checks answer to different sources, change at different rates and disagree on what "the reference" even is: ACLED has no annual release to pin and V-Dem's revision discipline is different again. Registered so the **second** instance is recognised as a second instance rather than written from scratch, and the **third** is the moment to ask whether an abstraction is owed. Operator's framing, 2026-11-22: *"let's be mindful that this is a case of something"* — mark it, do not build it | **When a second data source gets its own source-comparison check** — at that point write it alongside this one and record what the two actually share. Not before: ADR-040's amendment §3 states that no component, module, base class or registry is introduced until the shape is known from more than one instance | Consumer contract |
| C-375 | 3 | **The documented redirect guard on the data-server credential protects the metadata read and is absent from the data read.** `get_last_valid_month_id()` attaches the netrc credential with `add_unredirected_header` (#388) and a test proves it. `_resolve_storage_options()` — the path `load_dataset` and therefore every data read goes through — hands the credential to `aiohttp` as a session-level `auth`, and a session-level credential **is** forwarded across a redirect to another host while a per-request one is not. Measured 2026-11-24 against the pinned `aiohttp 3.13.5` and `fsspec 2024.12.0`, through `fsspec` itself and not only raw `aiohttp`; the one-line fix is measured to keep authentication working on the first hop. Severity bounded by C-318: this credential guards ACLED redistribution courtesy rather than confidentiality and already crosses plaintext HTTP on every chunk request. The consequence that is not about security is that five consumer notices argue for keeping a client wheel *because consumers inherit this property*, which is false as written | **Before publishing a credential recipe for consumers to implement, before citing "the client holds this property" in the #619 decision, and at any `aiohttp` or `fsspec` upgrade** — the measured behaviour is version-dependent | Server hardening |
| C-376 | 2 | **A consumer cannot tell which store build it read, and the fingerprint consumers chose instead cannot see a change.** Eighteen model runs underlying a paper were produced across two different store builds: the runs of 2026-11-13 and 2026-11-17 read a store predating the annual-release supersession fix, which was tagged v1.19.0 on 2026-11-20, and the run of 2026-11-24 read the 2026-11-22 build that contains it. 321 events and 4,939 deaths across 24 years separate the two. Neither of the consumer's two safeguards could see it: their manifests record our **library version**, and the three consumer-facing packages are byte-identical between v1.18.1 and v1.20.0, so that string cannot move; and their one-cell fingerprint (cell 148759, month 504) passed identically across the rebuild, because one cell out of ~24.9M cell-months cannot see 4,939 deaths over 45 country-years. `source_digest` in the served attributes would have caught it and is already there; what is missing is the pipeline version that wrote a build | **Fired** — it fires again on every consumer run until the store carries a build identity (#620) and a consumer asserts it (#753) | Consumer contract |
| ~~C-377~~ | ~~3~~ | ~~The export's skip path looks at the grid and not at what the store says about itself.~~ | Resolved 2026-12-01 (#671, PR #690): the export's skip also compares the store's combined metadata with what the release would write; assembly's half closed by #676 | Artifact consistency |
| C-378 | 2 | **UCDP activity weights count each event once per surviving row, not once.** `build_temporal_weight_map` and `build_spatial_weight_map` are given the table after stale-version filtering and before survivorship, so an event still present in two releases lends its deaths to its neighbours twice. Totals are conserved; where imprecisely dated or located deaths land is not. Measured on the local store copy only: pool fatalities ×2.04, uneven by year, 12,119 deaths placed in a different month. | Fires on every monthly build that uses `activity_weighted` or `proportional` — the production profile does. Becomes acute if production's store is shown to hold a release twice, as the local copy does (#688) | Viewpoint allocation |
| C-379 | 3 | **The served country-month table is far below some countries' full totals, and has no rows for 53 country codes.** `write_country_month` (now `sum_unit_tables`, #725) sums only the `land_gaul` cells (ADR-055). Measured on 2025 data: 53 of 255 codes have no such cell (about 7.0 M people, 745 ACLED events, 0 UCDP); ACLED outside `land_gaul` is 93–100% for Greenland, Martinique, Viet Nam and French Guiana; 8 countries lose over 20% of population; UCDP at most 3%. Stated in the served `index.json`, but nothing stops a reader taking a row as the country's total | A consumer or outside reader uses `country_month.csv` as a country's total — compares it with ucdp.uu.se or acleddata.com, or reports an ACLED or population figure per country from it (#699) | Aggregation correctness |
| C-380 | 3 | **A rollback leaves reference files that only the newer exporter writes served, stale and unlisted.** The reference export removes stale `region_*.csv` files only; any other file a newer exporter added stays. After a rollback past #725, `admin1_month.parquet` would stay served, absent from `index.json`, and after the next store its totals would disagree with `country_month.csv` (16181 against 32362 in the code review's probe). It now carries `contract_version` and `build_commit` in its Parquet metadata (#725), so a careful reader can detect it; nothing removes it | A deploy rolls back to a tag older than the release that adds `admin1_month.parquet` (server_quickref's rollback procedure), or any later release adds a served file and is then rolled back | Reference set |
| C-381 | 4 | **The reference step needs GAUL's L1 attribute table, and the harvest does not restore it once its per-cell tables are cached.** `count_admin1_units_without_cells` reads `GAUL_2024_L1.dbf` under `data/raw/gaul_admin/shapefiles`; no other step reads L1. `harvest_gaul.py` returns before any download while the per-cell tables exist, so a deleted L1 folder (433 MB) fails every monthly run at the reference step until someone runs it with `--force`. It fails red, with that remedy in the message; the reference set then stays at the previous store while the grid is already new | Someone deletes the GAUL shapefiles to free disk on the server (the development machine ran out of disk during epic #720) | Pipeline operations |
| C-382 | 1 | **289 border cells carry the wrong country, and 1,057 the wrong province and district: the area-majority join ranks single admin-2 polygons, not countries** (`_compute_cell_polygon_map` in `generate_area_majority_gaul.py`). A country with small districts loses border cells to a neighbour with large ones. Measured 2026-12-14 against GAUL 2024: Romania 93 cells where the rule gives 117, Croatia 27/42, Burundi 5/10 (delivered region). The same tables steer the spreading of imprecise UCDP events (about 79,000 deaths, 2.0%, change cell — an estimate) and V-Dem's country mapping. Served since 2026-06-05; found by FAO's integrator, not by us | **Fired** — every store since June 2026 carries it; #763. Before the fix is released: tell views-postprocessing, views-crafdapi (#433 there), views-models and views-faoapi, and settle who tells FAO (C-353's trigger) | Admin assignment |
| ~~C-303~~ | ~~4~~ | ~~ADR-049 §Validation mandates 3 provenance counters; builder logs only 1~~ | Resolved 2026-06-28 (added `n_excluded_where_prec` and `n_passthrough_where_prec` to builder ledger entry) | ADR-049 provenance |
| ~~C-304~~ | ~~4~~ | ~~ADR-049 §2 table says `adm_1` field lookup for where_prec 4/5; code uses pgid→gaul1 crosswalk~~ | Resolved 2026-06-28 (ADR-049 §2 table updated to document crosswalk approach) | ADR-049 documentation |
| ~~C-305~~ | ~~4~~ | ~~ViewpointConfig default crosswalk paths point to `gaul_admin_area_majority/`; pipeline writes to `gaul_admin/`~~ | Resolved 2026-06-28 (config defaults changed to `gaul_admin/`) | ADR-049 pipeline alignment |
| ~~C-306~~ | ~~4~~ | ~~xfail neutralizes F1 hard falsification — test never blocks deployment~~ | Resolved 2026-06-28 (xfail removed, test fails loud pre-deploy) | Test quality |
| ~~C-307~~ | ~~4~~ | ~~gh CLI failure silently treated as "all issues closed" in F6~~ | Resolved 2026-06-28 (returncode guard + fail-loud on gh unavailable) | Test quality |
| ~~C-308~~ | ~~4~~ | ~~Hardcoded plan path in F7 silently skips when plan renamed~~ | Resolved 2026-06-28 (glob pattern finds highest-numbered plan) | Test quality |
| ~~C-159~~ | ~~4~~ | ~~ACLED snapshot archiving and revision comparison paths untested~~ | Demoted to tech-debt backlog 2026-06-06 | — |
| C-10 | — | Ontology vocabulary overhead | Accepted | — |
| ~~C-38~~ | ~~—~~ | ~~Version string year offset assumes 21st century~~ | Demoted to tech-debt backlog 2026-11-21 (`/review-rr strategic`): trigger is the year 2099 | — |
| ~~C-41~~ | ~~—~~ | ~~Digest truncation collision risk~~ | Demoted to tech-debt backlog 2026-11-21 (`/review-rr strategic`): trigger is 100M records against a current 2.9M. Re-register at 50M | — |
| C-06 | — | Provenance composability | Deferred by design | — |
| C-07 | — | Frozen dataclass pattern repeated | Deferred by design | — |

## Causal cluster: mechanisms that fail green

*Added by `/review-rr strategic`, 2026-08-04.*

Eight open entries are symptoms of one root cause, and read very differently together than apart.
Individually each is small. Together they say that **this project's characteristic failure is
silence, not error** — a thing reports success while not doing what it claims.

*C-342 was added to the cluster 2026-08-08, found while building the guard for C-337 — which is the
cluster's own rule working: the drill found a defect adjacent to the one it was aimed at. C-343 was
added 2026-08-08 from the production host, and C-317 was **closed by drill** 2026-08-10 — struck in
the table below rather than removed, so the table has ten rows. C-331 closed 2026-08-10; C-345 and C-346 added and C-342 and C-341 closed 2026-08-11, leaving eight open members of twelve rows.*

| ID | What reported success while being wrong |
|---|---|
| ~~**C-317**~~ | ~~`SIGKILL` bypasses the `ERR`/`EXIT` traps, so a killed run sends no failure ping~~ — **closed by drill 2026-08-10, the first member closed by observation** |
| **C-345** | A piped exit status and a task notification each reported a failing suite as passing |
| **C-346** | A conditional `xfail` that asserts the very condition selecting it — green in every state |
| ~~**C-331**~~ | ~~`HEARTBEAT_URL` on the curl command line — leaks via `/proc` with nothing to notice~~ — **closed 2026-08-10, drilled with a negative control** |
| **C-336** | Governance docs true when written, false later, nothing failing in between |
| ~~**C-337**~~ | ~~`views-frames>=1.0` let `uv.lock` freeze at 1.0.0 for six weeks; no error, ever~~ — **closed 2026-08-21 (#462)** |
| **C-365** | The guard built to catch C-337 reported success for ten weeks over the same package frozen again — an exemption's reason expired and nothing was watching the reason |
| **C-338** | Freshness detection that runs daily-and-by-issue rather than alerting |
| **C-339** | `tee` wrote to an unintended path as root and exited 0 |
| **C-340** | `git push` succeeds onto a merged branch; `gh pr merge` exits 0 without changing the method |
| ~~**C-341**~~ | ~~A skipped test is not a red test — gates that assure only whoever ran them~~ — **closed 2026-08-11** |
| ~~**C-342**~~ | ~~`uv sync` repairs a stale lockfile in CI's checkout, so CI is green and the stale lock stays committed~~ — **closed 2026-08-11** |
| **C-343** | The deploy tag file read correctly, the pipeline was green, and the server ran the previous release |
| **C-373** | A monitor green because the page it polls is not the thing consumers read — and a monitor whose own absence would be silent |

**Why this belongs in the register rather than a post-mortem.** The individual fixes are already
made or tracked. What the cluster adds is a *design rule*: in this system, **absence of an error is
not evidence of success**, so any new mechanism needs an answer to "how would I know if this
silently did nothing?" before it ships. Several were caught by the operator rather than by any
check, twice by contradicting an assistant's stated conclusion; two were caught only by reading a
value back and finding it disagreed with what had just been commanded; and C-343 was caught only by
looking at the production host. **The counts in this paragraph used to be exact and went stale
twice** — they said "eight" while the table held nine and then ten. That is C-336 happening inside
the cluster section about it, so the tally is now qualitative on purpose.

**Cluster-level action, cheaper than eight separate ones:** when adding any guard, workflow, or
operational step, drill it by breaking it. Every guard drilled in the 2026-08 window found a real
defect — including one in its own author's work, one day after writing it.

Cross-ref: ~~C-320~~ and ~~C-330~~ are resolved members of the same family; the v1.9.0 → v1.11.0
post-mortem documents six instances end to end.

---

## Causal cluster: a delivered number shaped by choices no consumer can see

*Added by `/review-rr strategic`, 2026-11-21.*

Six entries — five open, with C-368 resolved on 2026-11-21 and kept in the table because the cluster's
shape depends on it — are each individually defensible, each separately documented, and each the result of a
deliberate decision. Read together they say something none of them says alone, and that nobody has
written down: **the UCDP fatality figures this repository publishes are the product of at least five
undeclared editorial choices, and no delivered feature lets a consumer detect any of them.**

| ID | The choice | Measured effect on what we deliver |
|---|---|---|
| **C-366** | `exclude_where_prec=(4, 6)` drops admin-1 and country-coded events rather than placing them imprecisely | **43,933 events, 785,626 fatalities — +22.6% of everything delivered** |
| **C-364** | `source_distribution_map={"annual": "date_end_only"}` books a whole date span to its final month | **4 cell-months carry 37.4% of all `ged_sb_best` mass** in a 48-month window |
| **C-367** | `ceil_split` rounds each spanned month up | **74 events over the source ceiling, 96 fatalities that exist in no version of the source** |
| ~~**C-368**~~ | ~~The spatial allocator's chosen cell never reached the compiler~~ | ~~**1,128,236 deaths, 26.49% of all UCDP mass, returned to the cell they came from**~~ — **resolved 2026-11-21 (#607)**, fixed by #562 and now guarded in CI |
| **C-369** | `CompilationConfig.date_field` defaults to a raw field while the allocator writes `date_month` | Production survived on an argparse default; the residual is any external library caller |
| **C-356** | The production distribution default is spread across three files that must stay aligned | Any single edit silently changes delivered values |

**Why this is a cluster and not six entries.** Each was found separately, by a different audit, and each
was fixed or accepted on its own terms. What none of them records is the **joint** statement, which is
the one a consumer needs: our UCDP totals are not UCDP's totals, they are UCDP's totals minus a precision
filter, redistributed by a temporal rule that concentrates mass, rounded upward, and placed by a spatial
rule that until 2026-11-12 did not run. Every step is defensible. The composition has never been stated.

**The reason this bit, and will bite again.** The delivered feature set carries no `date_prec` and no
`where_prec` — 79 features and not one of them distinguishes an event placed to a village from an event
placed to a country centroid. A modeller cannot find these artifacts even when looking straight at them,
which is why C-364's four cell-months read as a real war rather than as a coding convention.

**Cluster-level action, cheaper than six separate ones:** before any statement to an outside party that
our figures agree with a source's, state the composition above. C-366's trigger says exactly this, and it
fires on the pending follow-up to the external reviewer. See **C-372**, which is the missing instrument.

Cross-ref: the "mechanisms that fail green" cluster above — these six are its data-layer counterpart. Every
one of them conserved totals, so no conservation boundary could see any of them (ADR-040:137 disclaims this
by construction).

---

## Causal cluster: fails red — a check that cries wolf

*Added by `/review-rr strategic`, 2026-11-21. One member today. The fails-green cluster also had one once.*

The cluster above this one records mechanisms that **report success while being wrong**. This records the
mirror: mechanisms that **report failure while nothing is wrong**. The cost is the same in kind — a signal
that is wrong in either direction stops being read — and the first member demonstrated a second cost that
fails-green does not have.

| Instance | What reported failure while nothing was wrong |
|---|---|
| **#606** (2026-11-21) | The pipeline's freshness check declared UCDP Candidate and UCDP `.9` stale at 31 days and 41 minutes against a 744-hour SLO. The harvest had run that morning, discovery completed, and all 70 candidate and 105 `.9` versions were already on disk — UCDP had simply published nothing since 21 October. The ledger is written only when a file actually downloads, so a fully-cached run leaves no trace; `report_ledger()` in `health.py` already accepts `"cached"` as a success, so **the reader is waiting for a signal the writer never sends.** |

**The second cost, which is the reason this is a cluster and not a bug report.** The health check is step
12 of 14. Its failure aborted the run, so step 13 — `verify_consumer_contract.py`, the check that actually
inspects the served data — **never ran**. A false alarm suppressed the real alarm. A fails-green defect
wastes nothing; a fails-red defect consumes the attention and the execution path of the checks downstream
of it.

**Design rule, stated alongside its fails-green sibling:** a check must measure the thing whose absence
would hurt. The freshness SLO was written to answer *"are we still looking?"* and was implemented as
*"has the source published?"* — a question about the world, not about us, and one we do not control. Before
shipping a check, name the quantity it measures and confirm it is a property of this system.

Cross-ref: ~~C-320~~ (a permanently-red CI is indistinguishable from a broken build — the same lesson, learned
in CI rather than in the pipeline), C-338 (freshness detection that runs rather than alerts), **C-372**.

---

## Work Packages

Items that should be resolved together:

| Package | Items | Trigger |
|---------|-------|---------|
| **Server hardening** | C-88, ~~C-97~~, ~~C-148~~, C-173, **C-224**, C-318 (C-84, C-85, C-86, C-87 resolved; C-173 recalibrated 3→4; C-121 demoted 2026-06-10; C-97, C-148 added 2026-06-12; C-148 demoted 2026-06-16; C-318 added 2026-07-27; **C-97 demoted and C-224 re-tiered 4→2 on 2026-11-21**) | Before production deployment or server migration. **C-224 no longer waits for that trigger** — the raw store holds 35 UCDP candidate versions the upstream no longer serves, so a disk failure is an unrecoverable loss today |
| **UCDP API resilience** | ~~C-70~~, ~~C-72~~, C-360, ~~C-181~~ (C-181 added 2026-06-12; C-181 demoted 2026-06-24; C-72 resolved 2026-10-21 and succeeded by C-360; **C-70 merged into C-360 on 2026-11-21** — the package is now the single entry C-360) | Multi-operator deployment, or harvest concurrency raised above 1 — the rate-limiting half of this package is no longer hypothetical: it was observed 2026-10-21 |
| ~~**UCDP schema defense**~~ | ~~C-36~~, ~~C-37~~, ~~C-45~~, ~~C-175~~ | Resolved 2026-06-19 (ADR-046 + DGP validation, #209/#212) |
| **Test infrastructure** | C-29, ~~C-79~~, C-146, ~~C-267~~, ~~C-270~~ (C-60, C-169 resolved; C-78 demoted; C-79 demoted 2026-06-14; C-146 recalibrated 3→4; C-267, C-270 resolved 2026-06-18) | Test suite growth |
| ~~**Operational monitoring**~~ | ~~C-131~~, ~~C-136~~, ~~C-147~~, ~~C-237~~ (C-132, C-191 resolved; C-238, C-239 resolved 2026-06-06; C-265 resolved 2026-06-10; C-136 demoted 2026-06-16; C-237 resolved 2026-06-18; C-131 resolved 2026-06-24 #258; C-147 demoted 2026-08-04 — package now empty) | Before relying on Hetzner pipeline without manual checks |
| **Source registry integrity** | ~~C-236~~, ~~C-293~~, D-33 (C-235, D-32 resolved #105; C-293 resolved 2026-06-19 #208) | Before next data source integration (WDI) |
| ~~**Scaling headroom**~~ | ~~C-144~~, ~~C-145~~, ~~C-179~~, ~~C-223~~ (C-179 demoted 2026-06-24; C-223 resolved 2026-06-24 — memmap, ADR-037; C-144 resolved 2026-06-26 — columnar extraction #275; C-145 resolved 2026-06-26 — column-selective reads #276) | Resolved 2026-06-26 (all items resolved) |
| ~~**Harvest correctness**~~ | ~~C-185~~ (C-182, C-184, C-186, C-188 resolved; C-185 demoted 2026-06-24) | All items resolved or demoted |
| ~~**Count conservation**~~ | ~~C-241~~, ~~C-249~~, ~~C-291~~, C-301 (C-242, C-243, C-244 resolved PR #135; C-291 resolved #260, C-249 resolved #261, C-241 resolved #262 — sprint #258; C-301 added 2026-06-28 — ADR-048 regression, conservation no-op for direct callers) | C-301: new consumer calls `grid_to_country_month()` directly without `feature_agg_types` |
| ~~**GAUL data integrity**~~ | ~~C-247~~, ~~C-250~~, ~~C-268~~ (C-246, C-248 resolved #136) | Resolved 2026-06-19 (#211) |
| **WET-before-DRY refactor** | C-07, C-154, ~~C-155~~, C-164, ~~C-195~~, ~~C-230~~, C-287, D-38, D-39 (C-44 merged into C-164; C-230 resolved 2026-06-18; C-154 added 2026-06-12; C-287 added 2026-06-14; C-195 demoted 2026-06-19; D-38, D-39 added 2026-06-19; C-155 demoted 2026-08-04) | Before WDI or next refactor sprint |
| ~~**V-Dem test & doc gaps**~~ | ~~C-203~~, ~~C-204~~, ~~C-205~~, ~~C-206~~, ~~C-207~~, ~~C-208~~, ~~C-209~~, ~~C-210~~, ~~C-211~~, ~~C-212~~, ~~C-213~~, ~~C-214~~, ~~C-215~~, ~~C-216~~ | Resolved 2026-05-26: all items resolved in V-Dem sprint |
| **Artifact consistency** | ~~C-253~~, ~~C-254~~, ~~C-255~~, ~~C-259~~, ~~C-260~~, ~~C-261~~, ~~C-262~~, ~~C-231~~, ~~C-280~~, ~~D-34~~, ~~D-36~~, D-37 (C-231 demoted 2026-06-24; C-280 resolved 2026-06-26 #282) | Before expanding consumer bridge beyond UCDP-only features |
| **Data soundness** | ~~C-256~~, ~~C-257~~, ~~C-258~~, ~~C-269~~, D-35 | Before next data source integration (WDI) or next consolidation/viewpoint change |
| ~~**Infrastructure test coverage**~~ | ~~C-189~~, ~~C-271~~, ~~C-273~~, ~~C-276~~, ~~C-280~~, ~~C-296~~, ~~C-297~~, ~~C-289~~ (C-272, C-277, C-278 demoted 2026-06-10; C-274, C-275, C-279 demoted 2026-06-12; C-281 resolved 2026-06-11; C-189 added 2026-06-12; C-289 added 2026-06-14; C-289 resolved 2026-06-18; C-296, C-297 added 2026-06-24; C-273 demoted 2026-06-24; C-296, C-297 resolved 2026-06-24 #235, #236; C-189, C-271, C-276, C-280 resolved 2026-06-26 #281-#284) | Resolved 2026-06-26 (all items resolved or demoted) |
| ~~**Provenance resilience**~~ | ~~C-46~~, ~~C-136~~, ~~C-270~~, ~~C-271~~ (C-270 resolved 2026-06-18; C-271 resolved 2026-06-26 #281; C-46 demoted 2026-08-04 — package now empty) | Before production ledger exceeds 10MB or next provenance refactor |
| ~~**Query layer resilience**~~ | ~~C-116~~, ~~C-117~~, ~~C-300~~, ~~C-290~~ (C-290 added 2026-06-14; C-290 resolved 2026-06-24 #237; C-300 added 2026-06-28; C-300 resolved 2026-07-15 #325; C-116, C-117 demoted 2026-08-04 — package now empty) | Consumer reports transient failures or slow remote queries |
| ~~**Cross-layer verification**~~ | ~~C-288~~ | Resolved 2026-06-15 (tests/test_cross_layer_contracts.py: 24 tests covering all 6 sources) |
| ~~**Cross-repo alignment**~~ | ~~C-264~~ | Resolved 2026-06-14 (partition boundaries updated in defaults.py) |
| ~~**Doc/code consistency**~~ | ~~C-282~~, ~~C-283~~, ~~C-284~~ | Resolved 2026-06-14 (PR #169: temporal routing, ADR-014 P6, ADR-028 event_type_filter) |
| ~~**Pipeline safety**~~ | ~~C-285~~ | Resolved 2026-06-14 (commit 428e479: flock in refresh_pipeline.sh) |
| ~~**Assembly temporal alignment**~~ | ~~C-156~~, ~~C-286~~ | Resolved 2026-06-26 (#266): ADR-047, `first_valid_*_month_id` provenance, `load_dataset()` pre-coverage warning |
| ~~**Provenance locking**~~ | ~~C-294~~, ~~C-295~~ | Resolved 2026-06-24 (#238): digest inside lock + timeout with non-blocking poll |
| **Cross-source agreement** | **C-372**, C-366, C-371, C-359, C-153 (added 2026-11-21 by `/review-rr strategic`) | **Before any statement to an outside party that our figures agree with a source's.** The five move together: C-372 is the missing instrument, C-366 the 785,626 deaths such a statement would omit, C-371 the UCDP shortfall that is now destructive, C-359 and C-153 the ACLED counterparts. One instrument should cover all five |
| **Migration scope** | C-126 (C-125 resolved) | Before claiming full viewser replacement for the fleet |

---

## Tier 1 — Fix Immediately

### C-382: 289 border cells carry the wrong country — the join ranks single districts, not countries — [OPEN, trigger fired]

**Source:** Report from FAO's integrator of 2026-12-09 (Burundi has 5 cells in our delivery, 11 in the public VIEWS API), relayed 2026-12-14; measured the same day. Issue #763.

**Trigger:** Fired. Every store built since area-majority went live (ADR-039, accepted 2026-06-05) carries it. For the correction itself C-353's trigger applies: before `data/raw/gaul_admin/*.parquet` changes, the consumers that pin or aggregate on these labels are told, and who tells FAO is settled.

**Location:** `_compute_cell_polygon_map` and `main` in `scripts/generate_area_majority_gaul.py`. Downstream: `build_spatial_weight_map` (`src/datafactory_viewpoint/spatial_weights.py`), `_build_iso3_to_pgids` (the V-Dem viewpoint), the country and admin-1 tables in `scripts/export_reference_data.py`.

**Tier 1.** Wrong published numbers with no error signal, for six months, in what is delivered to FAO and CRAF'd.

**The defect.** Each cell is joined once, to the GAUL 2024 admin-2 polygon with the largest overlap, and takes that polygon's admin-1 unit and country. ADR-039's *Decision* and its pre-analysis plan state the rule as the country covering most of the cell; the plan's method step 4 says "the GAUL polygon with the largest intersection area", and the code followed step 4. A cell split between several small districts of one country and one large district of another goes to the second country.

**Measured 2026-12-14** (GAUL 2024 level 2, 45,524 polygons, square degrees as the code ranks; the rule was reimplemented and reproduces the served assignment for all 5,216 cells touched by more than one country):

| | All coded cells (95,572) | Delivered (`land_gaul`, 64,742) |
|---|---|---|
| Country differs from the country with the largest summed area | 289 | 287 |
| Admin-1 differs under a nested correction | 1,057 | 1,053 |
| of which inside the right country | 768 | 766 |
| Countries losing at least one cell | 100 | 98 |

Delivered cells, now → corrected: Romania 93 → 117, Croatia 27 → 42, Burundi 5 → 10, Lesotho 8 → 12. In 105 of the 289 the rightful country covers 60% or more of the cell; the largest share is 90.5%.

**Values change too, not only labels.** Imprecise UCDP events (`where_prec >= 4`) are spread over the cells of the event's admin-1 unit or country, taken from these tables. Recomputing the weights with corrected labels on annual release 25.1 (384,918 events, 3,949,495 deaths, 1989–2024): about 79,000 deaths change cell (2.0%), from 30,774 events. An estimate: exact shares, no whole-number rounding, 2025–2026 not covered. V-Dem values follow the country label, so 287 delivered cells carry a neighbour's values.

**Why nothing caught it.**
- H3 of the pre-analysis plan accepted any count of changed cells between 100 and 2,000. A range on a count cannot tell a right rule from a wrong one.
- Every fixture in `tests/test_area_majority.py` has one polygon per country, so both rules give the same answer in every test.
- `verify_area_majority_projection.py` (C-353) compares two rankings of the same polygon-level rule. That is why C-353 could record "`gaul0_code` is identical in all nine" while 289 cells had the wrong country.
- **It was written down and not measured.** ADR-039's amendment of 2026-12-07 describes this behaviour with a worked example and ends "How often this happens has not been measured." No issue or register entry followed.

**What would close this:** the plan approved on 2026-12-14 (#763): an independent recomputation of each cell's country from the boundary file, seen to report 289 on today's tables and run in the monthly pipeline; the rule changed to country, then admin-1 within it, then district, in true area (which also closes C-353); a test built on the amendment's own 40% against 30% + 30% example; the exact count of deaths that change cell; consumers told before release.

**Cross-refs:** C-353 (same join, different mechanism), C-372 (the previous defect found by an outside reader), C-374 (independent checks, one instance), C-379 (the country table's cell set), cluster "mechanisms that fail green".

---

### ~~C-251: ACLED consolidator cross-file event duplication (2× overcounting)~~ — RESOLVED

The ACLED consolidator deduplicated on `(event_id_cnty, _harvest_digest)`, where `_harvest_digest` is a per-file content digest. When the same event appeared in two source files (`acled_2020_2025.parquet` and `acled_2025_2025.parquet`), each file had a different digest, so both copies survived dedup. All 411,089 ACLED events for 2025 were double-counted in the assembled grid (822,178 instead of 411,089). Silent data corruption with no error signal.

Root cause: the UCDP vintage pattern (ADR-017) was incorrectly applied to ACLED, which has a single source type with no vintage semantics. The dedup key should have been `event_id_cnty` alone from the start.

| Field | Value |
|-------|-------|
| ID | C-251 |
| Tier | 1 — silent data corruption, no error signal |
| Source | Visual audit investigation + manual data inspection, 2026-06-07 |
| Trigger | Multiple ACLED harvest files covering overlapping year ranges |
| Location | `src/datafactory_consolidation/consolidators/acled.py:252-270` |

**Resolution (2026-06-07):** Changed dedup key to `event_id_cnty` alone. Added cross-file dedup within new data (keeps latest harvest per event). Added `_check_year_overlap()` warning for overlapping source files. Added 6 red-team tests. Updated ADR-028. See #138.

---

### ~~C-253~~: Export scripts have no source-digest verification — stale data served silently — RESOLVED

Resolved 2026-06-09 (commit 975b401, branch `chore/pre-deploy-drift-detection`). Source-digest gates added to both export scripts:

- `export_zarr.py` (lines 172-194): calls `compute_file_digest(grid_path)` and compares against `provenance.json["output_digest"]`. ABORTs with exit code 1 on mismatch, preventing stale data export.
- `generate_consumer_data.py` (lines 206-234): same digest gate pattern. ABORTs if grid.npy doesn't match its provenance.
- `health.py:check_export_freshness()` (lines 208-310): now compares `zarr/.zattrs["source_digest"]` against assembly `provenance.json["output_digest"]` — content-based staleness detection (C-255).

The ACLED dedup incident vector (stale zarr after grid correction) is now structurally blocked. Both automated runs and manual out-of-band re-assembly are covered.

**Note:** The original concern is resolved, but the content-addressed skip feature on `feat/content-addressed-skip` introduces a new Tier 1 concern (C-259) — the skip logic does not digest static/admin inputs, creating a different vector for stale data.

See also C-259 (new: skip logic completeness gap), C-147 (no pipeline orchestrator), C-231 (compilation idempotence guard). Part of causal cluster: **Artifact consistency**.


### ~~C-259: Assembly skip logic does not digest static/admin inputs — false skip serves stale grid~~

**Resolved 2026-06-09:** ADR-041 implementation adds composite static/admin digests (sorted `*.parquet` file digests hashed together) to both the provenance write and the skip comparison. `check_assembly_skip` in `datafactory_provenance/skip.py` includes `static_digest` and `admin_digest` in key-set comparison. Integration tests `test_static_change_triggers_rebuild` and `test_admin_change_triggers_rebuild` verify the fix.

| Field | Value |
|-------|-------|
| ID | C-259 |
| Tier | ~~1~~ → Resolved |
| Source | content-addressed skip investigation (2026-06-09) |
| Trigger | Static or admin Parquet files updated (e.g., new GAUL release, updated landarea/mountainous values) and operator runs assembly with `--skip-if-unchanged` |
| Location | `scripts/assemble_grid.py` (skip logic), `src/datafactory_provenance/skip.py` (check_assembly_skip) |

The content-addressed skip logic in `assemble_grid.py` computes SHA256 digests of 5 compiled grid.npy files and compares them against the previous run's `provenance.json`. If all 5 match, it skips assembly. However, the assembly also reads static Parquet files (landarea, mountainous, etc. from `--static-dir`) and admin boundary Parquet files (gaul0_code, gaul1_code, etc. from `--admin-dir`). These inputs are NOT included in the digest set. If someone updates a static or admin file, the skip logic would incorrectly report "all input digests match" and exit early, serving a grid built from stale Parquet data.

The provenance-writing section (lines 784-853) records `static_dir` and `admin_dir` as path strings in the provenance but does NOT compute or store their digests — there is nothing to compare against even if the skip logic tried to check them.

This is the same class of bug as C-253 (stale data served silently) but introduced by the skip feature rather than by missing digest gates.

See also ~~C-253~~ (resolved — same bug class at export boundary), C-260 (source removal false skip — same skip logic), C-261 (no provenance for skips), C-262 (corrupt output passes skip). Part of causal cluster: **Artifact consistency**.


### ~~C-262: Skip path serves corrupt output — no output integrity verification on skip~~

**Resolved 2026-06-09:** ADR-041 implementation adds output integrity verification to the skip path. `check_assembly_skip` computes `compute_file_digest(output_path)` and compares against `provenance["output_digest"]`. If they don't match, `should_skip=False` with `output_valid=False` — assembly rebuilds. Integration test `test_corrupt_output_triggers_rebuild` verifies the fix. `--force` flag added per ADR-032 precedent.

| Field | Value |
|-------|-------|
| ID | C-262 |
| Tier | ~~1~~ → Resolved |
| Source | expert-code-review (2026-06-09), Nygard perspective |
| Trigger | Disk-full condition or `kill -9` during grid.npy write, followed by `--skip-if-unchanged` on the next pipeline run |
| Location | `src/datafactory_provenance/skip.py` (check_assembly_skip output integrity check) |

The skip path at `assemble_grid.py:314` checks `prov_path.exists() and (config.output_dir / "grid.npy").exists()` — both conditions can be true even if `grid.npy` is truncated (partial write from a disk-full condition or process kill). It then compares source digests at lines 341-343 — all match because the source digests describe *inputs*, not the *output*. Assembly skips, and the truncated `grid.npy` is served to consumers.

This failure mode is **self-reinforcing**: every subsequent run with `--skip-if-unchanged` also skips because inputs haven't changed. The corrupt output persists indefinitely. There is no `--force` flag to bypass the skip cache (ADR-032 mandates this as a safety valve), and no health check verifies `grid.npy` integrity between assembly and export.

The fix is to add output integrity verification to the skip path: after determining all input digests match, call `compute_file_digest(output_dir / "grid.npy")` and compare against `provenance.json["output_digest"]`. If they don't match, the output is corrupt — fall through to rebuild.

This is distinct from C-259 (which is about missing *input* digests for static/admin). C-262 is about missing *output* verification on the skip path itself.

See also C-259 (missing input digests), C-261 (no `--force` flag), ADR-032 (harvest idempotence — mandates `--force`). Part of causal cluster: **Artifact consistency**.

---

## Tier 2 — Fix Before Sharing Server Access

### C-88: SSH not restricted to PRIO/Uppsala IPs — [DEFER]
SSH is open to all source IPs. IT head advised whitelisting PRIO and Uppsala VPN IPs via fail2ban or Hetzner firewall, requiring VPN for SSH access. **Trigger: before granting additional SSH users, or when PRIO IT provides VPN CIDR ranges for firewall rules (trigger rewritten during review-rr 2026-05-24).** Procedure documented in `hetzner_deployment_guide.md` Phase 6.4. Requires PRIO/Uppsala VPN CIDR ranges from IT.

**Addendum (2026-07-27, go-public gate):** pre-public sshd audit found `PasswordAuthentication` effectively **yes** — the stock config only *comments* the directive, so the internet-open SSH port was accepting password attempts the whole time. Fixed: drop-in `/etc/ssh/sshd_config.d/99-key-only.conf` (`PasswordAuthentication no`), `sshd -t` validated, `systemctl reload ssh`; verified `sshd -T` reports `passwordauthentication no` + `kbdinteractiveauthentication no`, and a fresh key-based login succeeded before the old session closed. With password auth off, publishing the repo (server IP; admin username redacted but present in git history) no longer creates a credential-stuffing surface — key-only SSH exposed to the internet is standard practice. The IP-allowlist scope of this entry stays open/[DEFER] as defense-in-depth.
**Addendum (2026-07-31, trigger fired — recorded, not resolved):** the trigger reads "before granting additional SSH users", and `ls /home` on the server shows **four accounts — the service account plus three named people** — so colleagues already hold shell accounts (names redacted 2026-08-21 per C-328's trigger, which reads *"next edit to `technical_risk_register.md`"*; this was that edit), so the condition fired at some earlier point without the entry being updated. No IP allowlist is in place; it remains blocked on PRIO IT supplying VPN CIDR ranges (same external block as C-121). Mitigating: key-only SSH since 2026-07-27, and the accounts belong to trusted colleagues. Recording it so the entry is honest about its own trigger. Note this is a different credential from the Caddy data logins added the same week — the five HTTP users (C-318 addendum) got **no** shell accounts.
**Source:** PRIO IT security guidance, server setup 2026-03-28; go-public sshd audit 2026-07-27; trigger-fired reconciliation 2026-07-31. Cross-ref: C-324 (what a shell account can read in `logs/refresh.log`).


### ~~C-131: No external monitoring for cron job failure on Hetzner~~ — RESOLVED

**Resolved 2026-06-24:** Heartbeat ping implemented in `refresh_pipeline.sh:260-263` — on successful pipeline completion, pings `$HEARTBEAT_URL` (env var) via `curl -fsS --max-time 10`. healthchecks.io service configured and operational since v1.2.29. ADR-018 documents bounded staleness SLO with operator monitoring mandate. Deployment guide (`docs/guides/hetzner_deployment_guide.md`) documents healthchecks.io setup procedure.

The monthly pipeline runs via a single cron job (`0 0 21 * *`) under the `views-deploy` user. If the cron daemon crashes, the server reboots without re-enabling cron, or the `views-deploy` user is deleted during maintenance, the pipeline silently stops running. No external monitoring (cronitor, uptime check, systemd watchdog) exists to detect this. ADR-018 explicitly defers monitoring to operators (line 76: "Operators must monitor and intervene during outages") but no operator-side monitoring has been configured. The `ALERT_EMAIL` variable in `refresh_pipeline.sh:68` is a documented TODO (deployment log line 332) and is not set on the server.

**Fix applied (2026-04-22):** Added optional heartbeat ping to `refresh_pipeline.sh` — on successful pipeline completion, pings `$HEARTBEAT_URL` (env var) if set. Operator must configure a healthchecks.io/cronitor service and set the URL on the server. Architectural review confirmed this is a deployment concern (not a new module) per ADR-018.

**Trigger:** ~~Before 2nd month of production cron without `HEARTBEAT_URL` configured on server, or Hetzner server reboots and cron daemon fails to restart.~~ Resolved.
**Location:** Server crontab (`views-deploy` user), `scripts/refresh_pipeline.sh:260-263` (heartbeat ping), `docs/ADRs/018_operational_resilience.md:76,90`.
**Source:** Falsification audit P1/P2 (2026-04-22).


### ~~C-252: ACLED cross-run dedup drops updated events (first-seen wins, not latest)~~ — Resolved 2026-06-19 (#210)

The ACLED consolidator's cross-run dedup path (existing-store merge at lines 309-321) drops new rows when `event_id_cnty` already exists in the store. This contradicts the within-run dedup (`_dedup_by_event_id`) which keeps the latest harvest. If ACLED revises a past event (corrected fatalities, reclassified event_type, updated coordinates), the corrected version is silently dropped in favor of the stale version. ADR-028 states "the version from the most recent harvest is kept" — the cross-run path violates this.

Mitigating factor: current operational pattern deletes and rebuilds the store from all raw files, so cross-file dedup (stage 1) handles most cases. The risk materializes only when the store already exists from a prior run and new data arrives with a corrected event.

| Field | Value |
|-------|-------|
| ID | C-252 |
| Tier | 2 — silent data staleness when ACLED revises events, no error signal |
| Source | review-diff, 2026-06-07 |
| Trigger | ACLED revises a past event (corrected fatalities, reclassified type) and operator re-consolidates incrementally against existing store |
| Location | `src/datafactory_consolidation/consolidators/acled.py:309-321` |

Cross-ref: C-251 (resolved — same-run cross-file duplication, different path).

**Update (2026-06-19, expert-code-review of sprint issues):** Implementation hazard identified — `_harvest_timestamp` may be stored as ISO string in legacy store entries and as Unix epoch in newer entries. String comparison of heterogeneous formats yields wrong ordering. The fix (#210) must normalize timestamps to a comparable format before comparison, and fall back to first-seen-wins with a warning if `_harvest_timestamp` is missing from either side.


### ~~C-254: Consumer parquet has zero provenance — no audit trail for training data~~ — [RESOLVED]

| Field | Value |
|-------|-------|
| ID | C-254 |
| Tier | 2 — structural fragility; becomes Tier 1 when consumer bridge expands beyond UCDP-only features |
| Source | expert-review (2026-06-08), derived-artifact drift audit; content-addressed skip investigation (2026-06-09) |
| Trigger | Consumer bridge expanded to include ACLED or other features (`FEATURE_RENAME` dict in `generate_consumer_data.py:45-50`), or model trains on stale parquet after a mid-cycle grid correction |
| Location | `scripts/generate_consumer_data.py` (no ledger entry, no manifest — only digest gate), `scripts/export_dataframe.py` (zero provenance infrastructure — no digest, no gate, no ledger) |

`generate_consumer_data.py` calls `load_dataset()` at line 120, transforms the result, and writes parquet at line 237. It records nothing about what data version it read, when, or from what source. There is no way to determine what grid version a consumer parquet was generated from — no sidecar manifest, no parquet metadata, no provenance ledger entry. Currently low-risk because the consumer bridge only exports UCDP features (`ged_sb_best`, `ged_ns_best`, `ged_os_best`, `gaul0_code`) renamed to VIEWSER convention. But the R&D roadmap plans to expand this bridge. When ACLED or other features are added, the same stale-export vector that caused C-253 applies to training data with no forensic capability. A model suspected of training on stale data has no audit trail.

**Partially resolved (2026-06-09, commit 975b401):** `generate_consumer_data.py` now has a source-digest gate (lines 206-234) that ABORTs if `grid.npy` doesn't match its provenance. This prevents serving stale data but does NOT create an audit trail — no ledger entry, no manifest, no record of what was exported when. The "stale data served" vector is closed; the "no forensics" vector remains open.

**Additional location (2026-06-09, content-addressed skip investigation):** `scripts/export_dataframe.py` has zero provenance infrastructure — no `compute_file_digest()`, no digest gate, no ledger entry, no skip logic. It reads assembled data and writes DataFrame output with no provenance awareness at all.

See also ~~C-253~~ (resolved — digest gates added), C-06 (provenance composability — deferred by design). Part of causal cluster: **Artifact consistency**.

**Resolved 2026-06-18:** 5 characterization tests added in `tests/test_consumer_provenance.py` (#199). Pins provenance.json creation, schema keys, source digest match, output file digests, and abort on digest mismatch.


### ~~C-255~~: Health check reports "SLO MET" for content-stale artifacts (time-fresh, content-wrong) — RESOLVED

Resolved 2026-06-09 (commit 975b401, branch `chore/pre-deploy-drift-detection`). `check_export_freshness()` (lines 208-310 in `health.py`) now compares `zarr/.zattrs["source_digest"]` against `provenance.json["output_digest"]` — content-based staleness detection. The function reports `content_fresh: bool` separately from `time_fresh: bool`, decomplecting the two concerns as Hickey recommended. The `verify_source_digest()` function (lines 163-205) provides the reusable building block.

The ACLED dedup incident vector is now detectable: a zarr with a stale `source_digest` would be flagged even if the `export_timestamp` is within SLO.

See also ~~C-253~~ (resolved — root cause), D-34 (enforcement location disagreement, still open). Part of causal cluster: **Artifact consistency**.


### ~~C-260: Assembly skip logic ignores source removal — `all()` checks only current keys~~

**Resolved 2026-06-09:** ADR-041 implementation replaces the inline `all()` with `check_assembly_skip`, which compares the full key set in both directions (current vs prev). If `current_keys != prev_digest_keys`, the function returns `should_skip=False` with `missing_keys` or `changed_keys` populated. Unit test `test_no_skip_when_source_removed` and `test_no_skip_when_source_added` verify both directions.

| Field | Value |
|-------|-------|
| ID | C-260 |
| Tier | ~~2~~ → Resolved |
| Source | content-addressed skip investigation (2026-06-09) |
| Trigger | A source is removed from the assembly CLI args (e.g., `--acled-grid` removed) while `--skip-if-unchanged` is active |
| Location | `src/datafactory_provenance/skip.py` (check_assembly_skip key-set equality) |

The skip logic's `all()` check iterates only over `current_digests.items()` — the keys present in the current run. It does NOT check whether `prev_src` (from `provenance.json`) contains keys that are absent from `current_digests`. If a source was part of the previous assembly but is removed from the current invocation (e.g., operator drops `--acled-grid`), the old digest key persists in `prev_src` but is never compared. The `all()` check succeeds for all *current* keys, and the skip proceeds, serving a grid that still contains the removed source's data from the previous run.

This is a realistic scenario during source integration/removal and during debugging when operators selectively disable sources.

See also C-259 (static/admin not digested — same skip logic), C-261 (no provenance for skips). Part of causal cluster: **Artifact consistency**.


### ~~C-257: No input data validation at system boundary — DGP assumptions untested~~ — Resolved 2026-06-19 (#212)

| Field | Value |
|-------|-------|
| ID | C-257 |
| Tier | 2 — structural fragility; silent corruption if any source changes its data model |
| Source | expert-method-review (2026-06-08), McElreath perspective |
| Trigger | ACLED or UCDP changes their data model (e.g., ACLED introduces multi-day events, UCDP adds a new `date_prec` value, GHS-POP switches from float to int encoding) |
| Location | `src/datafactory_harvester/sources/` (all source modules — acled.py, ucdp_annual.py, ghspop.py, ghsbuilts.py, vdem.py) |

The harvest layer trusts that external sources send data matching the pipeline's DGP assumptions. No test verifies incoming ACLED events have single dates (not ranges, per ADR-028), UCDP coordinates are non-null and within valid spatial bounds, UCDP `date_prec` values fall within the expected set `{1,2,3,4,5}`, or GHS-POP raster values are non-negative. These are assumptions about the data-generating process, not the pipeline code. If a source silently changes its data model — ACLED introducing multi-day events, UCDP adding a new precision category, GHS-POP switching encoding — the pipeline would process invalid data without detection, producing silent corruption downstream. Breck et al. 2019 ("Data Validation for ML") calls these "data unit tests" and identifies them as the highest-priority data testing investment. Currently mitigated only by manual inspection during visual audits, which is neither systematic nor automated. The ACLED harvester does validate `event_id_cnty` presence (for dedup), but does not validate event content against DGP assumptions.

See also C-36 (UCDP API contract has no schema versioning — related but narrower), C-45 (no Parquet schema evolution strategy), C-153 (ACLED API has no TotalCount). Part of causal cluster: **Data soundness**.

**Update (2026-06-19, expert-code-review of sprint issues):** Failure mode unspecified — original DoD had "or documented" escape clause allowing checks to exist without being wired in. Expert review correction: `validate_dgp_assumptions()` raises `ValueError` on any violation (fail-loud per ADR-011). No silent skip, no "log and continue." Check definitions live in per-source modules, not in `event_validation.py`. See also D-40 (DGP check module placement).

**Update (2026-07-02, v1.6.1 deploy incident):** The `best/high/low` ordering check contradicted the observed UCDP DGP — published data violates the ordering in ~1.3% of events (all versions, all years). It blocked the first fresh fetch (v26.1) and was downgraded to warn-only (C-311). The "fail-loud on any violation" stance holds for genuine invariants only; checks encoding assumptions the source never promised must be verified against real data before being made blocking.


### ~~C-258: Count conservation not enforced at consolidation or viewpoint boundaries~~ RESOLVED

Resolved 2026-06-15. Conservation assertions now enforced at 4 boundaries: (1) ACLED consolidation — `_dedup_by_event_id` returns `(table, n_removed)`, fail-loud assertion `n_concat == n_new_raw + n_dedup_removed`, store merge assertion `n_total == n_before + n_new`, ledger records `n_records_concat`/`n_dedup_removed`/`n_records_dedup_filtered`. (2) UCDP consolidation — ledger records `n_records_raw`/`n_records_dedup_filtered` (already had assertions). (3) ACLED viewpoint — fail-loud assertion `n_input == n_output + n_filtered`. (4) UCDP viewpoint — fail-loud assertion `n_read == n_input + n_stale`, ledger records `n_events_read`/`n_stale_filtered`/`n_groups`/`n_survivorship_discarded`. 14 tests in `tests/test_boundary_conservation.py`.

**Source:** expert-method-review (2026-06-08), Betancourt perspective. Cross-ref: C-242 (resolved — conservation at compilation/CM boundaries), C-251 (resolved — the incident that demonstrates this gap).


### ~~C-239: Issue #104 paths produce silent wrong status page~~ RESOLVED

Resolved 2026-06-06 (review-rr strategic curation). Issue #104 closed with comment pointing to #123 as the superseding issue. The wrong `--data-dir` and `--provenance-dir` paths can no longer mislead developers because the issue is closed. The docstring path was also fixed (C-240, commit dd69544).

**Source:** falsification audit (2026-06-04, G4). Cross-ref: C-238 (resolved same session), C-237 (delivery gap, still open), C-240 (resolved, docstring fixed).


### ~~C-242: ADR-040 count conservation invariants accepted but zero test enforcement~~ RESOLVED

Resolved 2026-06-06 (PR #135). Runtime assertions added at both layer boundaries: `assert_placement_conservation()` in `grid_compilation.py` (exact integer equality) and `assert_cm_conservation()` in `grid_to_country_month.py` (`np.allclose` for float32 sums). Uses `if/raise RuntimeError` — not `assert`. 10 tests in `tests/test_count_conservation.py` (Green/Beige/Red tiers).

Cross-ref: C-241 (intensive feature gap — different invariant, still open), C-243 (resolved same PR), ADR-040.


### ~~C-246: `_compute_cell_polygon_map` is production code path with zero direct tests~~ — RESOLVED

| Field | Value |
|-------|-------|
| ID | C-246 |
| Tier | 2 |
| Source | Pre-deployment test coverage audit (2026-06-07) |
| Resolution | 2026-06-07 (#136): 15 direct tests across 4 classes — TestCellPolygonMapGreen (6), TestCellPolygonMapBeige (4), TestCellPolygonMapRed (2), TestCellPolygonMapEquivalence (3). Equivalence tests cross-check against `area_majority_join` results. |
| Location | `scripts/generate_area_majority_gaul.py:122-166` (`_compute_cell_polygon_map`) |

Cross-ref: C-230 (script layer has zero unit tests), ADR-039 (area-majority spatial join).

---

### ~~C-265: SHDI harvest missing from `refresh_pipeline.sh` — status page RED, data never collected~~ — RESOLVED

Resolved 2026-06-10 (commit cd23624: `uv run python scripts/harvest_shdi.py` added to `refresh_pipeline.sh` line 173).

| Field | Value |
|-------|-------|
| Trigger | ~~Pipeline runs on server; SHDI remains permanently unharvested~~ — resolved |
| ID | C-265 |
| Tier | ~~2~~ |
| Source | Pipeline gap audit (2026-06-10) |
| Location | `scripts/refresh_pipeline.sh:173` (SHDI harvest now wired in) |

Cross-ref: C-236 (status page artifact mapping requires manual update per source), C-164 (cross-layer WET debt — SHDI is the 6th source copied without wiring).

---

### ~~C-267: event_store.py crash-safety and concurrency paths untested — system of record at risk~~

`event_store.py` implements the atomic write path for the consolidated store (the system of record per DDIA Ch.1 pp.10-11): temp file + `os.rename()` for crash-safe writes, `file_lock` for concurrent access via `fcntl.flock()` with a 5-minute stale threshold. None of these paths have direct tests. The atomic write pattern is correct (temp+rename is the standard POSIX idiom), but a regression during refactoring — e.g., writing directly without temp file, or removing the lock — would silently compromise the authoritative store with no test to catch it. The stale lock cleanup (5-minute threshold, `os.stat().st_mtime` comparison) has zero tests for: lock file older than threshold, lock file younger than threshold, missing lock file, or clock skew.

**RESOLVED with C-316 (2026-07-22, PR #359):** the age-based deletion is removed from `file_lock` entirely — flock crash-release makes it unnecessary, and it actively broke mutual exclusion (deleting a live holder's file re-inodes the lock). Tests pin: dead holder → instant reacquire; live holder unstealable despite backdated mtime.

**Stale-lock misclassification FIRED (2026-07-21):** the cron export step ran >9h under swap pressure; a manual export_zarr.py run classified the cron's LIVE export_ledger lock as stale (age > 300s) and removed it — exactly the "legitimate operations can exceed 5 minutes" scenario below. No ledger corruption resulted (the manual run ABORTed at the digest gate before writing), but the age-based staleness heuristic is now empirically demonstrated to misfire under load. See C-316 for the collision that exposed it.

**Lock file race window (added 2026-06-16, repo-assimilation):** The stale-lock cleanup in `file_lock()` (`_STALE_LOCK_SECONDS = 300` at `digests_and_ledgers.py:145`) has a race window: if process A crashes while holding the lock and a monitoring system restarts it within the 5-minute window, process B may detect the stale lock (age > 300s), remove it, and acquire a new lock — but the restarted process A may still reference the old lock. Additionally, some legitimate operations (consolidation of large stores) can exceed 5 minutes, causing a live lock to be incorrectly classified as stale. Currently mitigated by: (1) pipeline-level flock in `refresh_pipeline.sh` (C-285, resolved) prevents concurrent runs, (2) single-operator deployment reduces collision risk.

| Field | Value |
|-------|-------|
| Trigger | Refactoring `event_store.py` write path (e.g., adding compression, changing serialization format) without characterization tests to catch behavioral change; or consolidation run exceeds 5 minutes on constrained hardware |
| ID | C-267 |
| Tier | 2 |
| Source | test-review (2026-06-10), repo-assimilation (2026-06-16) |
| Location | `src/datafactory_consolidation/event_store.py` (atomic write, file_lock), `src/datafactory_provenance/digests_and_ledgers.py:120-160` (stale lock cleanup) |

Cross-ref: C-258 (count conservation at consolidation boundary — same code path), C-257 (no input validation — same layer).

**Resolved 2026-06-18:** 6 characterization tests added in `tests/test_consolidation.py::TestStoreCharacterization` (#195). Pins write-read roundtrip, atomic temp file usage, None on missing path, content digest, concurrent reads, and overwrite behavior.

---

### ~~C-293: Three-way feature name sync only partially tested~~ — Resolved 2026-06-19 (#208)

| Field | Value |
|-------|-------|
| ID | C-293 |
| Tier | 2 — silent feature mismatch produces wrong grid channel if name lists diverge; promoted from 3 during review-rr strategic 2026-06-19 |
| Source | expert-code-review (2026-06-18), Martin/Kleppmann |
| Trigger | Adding a new data source — developer updates `source_registry.py` feature names but forgets to update `assemble_grid.py`'s stacking order or vice versa |
| Location | `src/datafactory_provenance/source_registry.py` (feature names), `scripts/assemble_grid.py` (stacking order), `scripts/generate_status.py` (SOURCE_STAGES), `tests/test_generate_status.py` (TestSourceRegistryAlignment — only tests registry↔status pair) |

Feature names appear in three places that must stay synchronized: (1) `source_registry.py` declares canonical feature names per source, (2) `assemble_grid.py` stacks compiled npy files into the grid using a hardcoded source order that determines channel offsets, (3) `generate_status.py` maps sources to display stages. `TestSourceRegistryAlignment` (C-236, #203) verifies the registry↔status pair, but no test verifies the registry↔assembly pair. If a developer adds features to the registry but doesn't update assembly's stacking order, the assembled grid silently maps features to wrong channels — a Tier 1 failure mode that currently depends on manual discipline, not automated enforcement.

**To resolve:** Add a test in `tests/test_grid.py` or a new test file that loads `assemble_grid.py`'s source ordering and compares it against `source_registry.py`'s `get_all_features()` — verifying that every registry feature appears in assembly and the channel count matches.

Cross-ref: ~~C-236~~ (resolved — registry↔status pair tested), C-146 (assembly logic in script not importable package). Part of work package: **Source registry**.

---

### ~~C-335: Nothing watches the serving path — Caddy can stop serving behind a green heartbeat~~ — RESOLVED

**Source:** Monitoring options review (2026-08-01), prompted by the operator asking whether views-faoapi's Better Stack setup generalises to this repo.

**Trigger:** Set up the external poll described in ADR-051. Until that exists, a green heartbeat is evidence the *pipeline ran*, never evidence the *data is reachable* — do not let the two be conflated in any status report, runbook, or handover.

**Location:** `scripts/refresh_pipeline.sh:92,163,290` (the three heartbeat pings); ADR-018 §"External monitoring"; ADR-038 (the public `status.html` that a poller could target); Caddy on the Hetzner host.

The monitoring we have is a **dead-man switch on the batch job**: `refresh_pipeline.sh` pings healthchecks.io on `/start`, on success, and on `/fail`. It answers exactly one question — *did the monthly pipeline run?* It is drilled and it works (C-131, live drill 2026-07-19).

It answers nothing about whether consumers can actually *read* anything. Those are two different systems: the pipeline writes on the host, Caddy serves over HTTP. They fail independently, and only one of them is watched.

Two failure classes, and they are not equally bad:

- **Host down.** The pipeline cannot run, no success ping arrives, healthchecks fires after period (30d) + grace (48h). Worst case ≈ **32 days** if the host dies the day after a good run. Slow, but bounded, and it does alert.
- **Caddy down, host up.** The pipeline runs, succeeds, and pings. **The check stays green.** Every consumer gets nothing. Detection: **never**, by any automated means — only a human noticing and complaining.

The second is why this is Tier 2 rather than Tier 3. It is not "unmonitored", which would merely be a gap; the system *actively reports healthy while broken*, which is worse than no signal at all, because a green light is used as evidence. That is the same failure views-faoapi hit (C-50/C-170: a 139-day-old artifact served behind green health), and the reason their ADR-032 added a second, content-checking monitor on top of liveness.

Caddy is `systemctl enable`d (`hetzner_deployment_log.md:432`), so a bare process crash self-heals. What does not self-heal: a bad config after an edit, a full disk, a port conflict, a firewall change. Each leaves a healthy host serving nothing.

**Why an on-host check is not the answer.** A cron on the same box would catch the Caddy-down case (the host is fine, by definition) but shares fate with the host for everything else, and monitoring that dies with the thing it monitors is a known anti-pattern. It also cannot see the parts that live outside the box — DNS, the network path, and eventually TLS.

**To resolve:** an external poll of the public `status.html` (ADR-051). `status.html` is deliberately unauthenticated (ADR-038), so unlike views-faoapi — which must store an `X-API-Key` in its monitoring vendor — we can do this with **no credential handed to a third party**. Requires no code change, no release, and no server access; it is browser-only operator setup.

**RESOLVED 2026-08-03.** Better Stack monitor live on `http://204.168.219.108/status.html`, 3-minute interval, e-mail alerting. Verified rather than assumed: reached **Up** at ~27 ms from Europe, and a test alert was delivered and read. The unbounded case — Caddy stops while the host stays up, pipeline keeps succeeding, nothing ever notices — is closed.

Two honest qualifications on the closure, because the resolution is narrower than the entry's ambition:

- **Detection is 3-minute-and-by-e-mail, not by phone.** The free tier alerts by e-mail only. For reachability of research data that is proportionate; §5 of `docs/guides/monitoring.md` records phone escalation as the second thing to buy if we ever upgrade.
- **The freshness half is not in the vendor.** ADR-051 specified a content check too; Better Stack gates keyword matching behind a paid plan. That half is `.github/workflows/serving-freshness.yml`, running daily on GitHub — genuinely external, since it does not share fate with the monitored host. Residual registered as C-338.

**Worth keeping:** ADR-051's specification of the content check was *itself wrong*, and buying the paid feature would not have helped. It said to alert when the body "does not contain the healthy marker". The page carries a legend — `● OK ● Stale ● Missing` — explaining the dot colours, so those words appear on every healthy page; the first implementation reported one of each against a perfectly healthy server and would have opened an issue daily until muted. Caught by drilling the check against the live page before shipping. The workflow parses per-cell `title="<status>"` attributes instead.

Cross-ref: ~~C-131~~ (external monitoring for cron — resolved; this is the sibling gap it did not cover), C-317 (SIGKILL bypasses the traps — same "the job cannot always report its own death" theme), C-318 (the serving path is also the cleartext-auth path), ADR-018, ADR-038, ADR-051. GitHub: #401. Part of work package: **Operational monitoring**.

---

### ~~C-337: A loose floor froze an estimator version — and the audit that checked it asked the wrong question~~ — RESOLVED

**Addendum 2026-11-02 — the guard named in this resolution is the one that failed (#527).** This
entry's resolution rests on `tests/test_dependency_floors.py` checking every runtime floor against
every resolution in the lock. It does, and views-frames froze again anyway: the `ALLOWED_AT_FLOOR`
exemption written alongside that guard said *"the floor IS the latest release"*, upstream published
1.11.0, 2.0.0 and 3.0.0, the lock stayed on 1.10.2, and `test_allow_list_has_not_rotted` reported
success throughout — it expires an exemption only when the **lock** leaves the floor, never when
**upstream** does. Ten weeks, no error. The consequence left this repository as the last constraint
holding views-frames below 3.0.0, so the forecast lane silently resolved the reconciler that loses
2.9–7.3% of fatality mass. Registered as **C-365**, which stays open for the blindness; the specific
freeze is fixed in v1.17.0. This entry remains resolved, because its stated defect is genuinely
fixed — but a resolution that cites a guard is only as good as that guard's referent, and nothing
was checking the referent.

**Source:** views-frames floor audit (2026-08-02), corrected after operator pushback.

**Trigger:** **Before declaring or keeping any dependency floor.** Ask two questions, not one: what does this floor *permit*, and what has the lockfile actually *chosen*? "Our imports resolve at the floor" answers neither.

**Location:** `pyproject.toml` (`views-frames` floor), `uv.lock`. Guarded by `tests/test_views_frames_floor.py`.

**What was wrong.** `views-frames>=1.0,<2` was too loose, and `uv.lock` had pinned **1.0.0** since June. `uv lock` keeps an existing pin while it still satisfies the constraint, and `>=1.0` satisfies 1.0.0 forever — so nothing ever pulled it forward. The loose floor did not merely *permit* stale semantics, it **froze** them: every CI run and every local test for roughly six weeks executed against views-frames 1.0.0.

**Why that matters.** views-frames changed how the summary statistics are computed, three times, none of it labelled breaking because it shipped MINOR:

| Version | Change |
|---|---|
| 1.2.0 | outside-in HDI tower + mass-aware tip — "fixes a silent" error |
| 1.3.0 | no magnitude-based zeroing by default (`tower_point`/`hdi_tower`/`summarize_tower`) |
| 1.9.0 | tower-tip MAP: `tip_mass` 0.5 → 0.25. Their words: *"Behavior change to `tower_point`/`summarize_tower` outputs, shipped MINOR"* |

`views_frames_summarize` ships in the same wheel as `views_frames`. Two systems on different versions produce **different numbers from the same posterior**, with no error.

**How the audit missed it.** The first pass asked *"what does this package import?"* — four symbols, none of them estimators — verified they all work at 1.0.0 by installing it in a clean venv, and concluded the floor could stay. Every step was true and the conclusion was wrong, for two reasons. A floor constrains **the resolver**, not our import list; and we are a widely-installed package, so if we are the loosest constraint we are the one admitting old semantics. The audit also never looked at `uv.lock`, which is where the actual damage was.

This is the same failure the base-docs audit (C-336) was written about — reading the artifact in front of you and inferring the world from it — committed *inside* that audit, one day later. Caught by the operator, who knew the estimator history. Recorded because the recurrence is the finding: the error survived a deliberate, evidence-gathering audit by an agent that had just spent a day cataloguing this exact mistake.

**Resolution.** Floor raised to `>=1.10.2` (1.9.0 is the strict minimum; 1.10.2 is current and the intervening releases are docs/tests). `uv.lock` moved 1.0.0 → 1.10.2. `tests/test_views_frames_floor.py` fails if the floor drops below the audited value, with a message naming what a lower floor re-admits, and separately if any estimator symbol is imported — because that reopens the question.

**That residual is now closed.** This entry stayed Tier 2 because *nothing checked the other dependency floors against what their locks chose*. `tests/test_dependency_floors.py` (#430) does exactly that — it compares every `>=` floor in `[project].dependencies` against **every** resolution in `uv.lock`, with a written-reason allow-list and a rot check on the allow-list itself. Drilled four ways before shipping. Historically: `numpy>=1.26,<3`, `pyarrow>=14,<20`, `zarr>=2.16,<3` and the rest have the same structure, and the same "the lock froze at the floor" failure is available to all of them.

Cross-ref: C-336 (same failure class, one day earlier), C-334 (dependency policy — removing a runtime dep), C-325/C-326 (pandas floor evidence). GitHub: **views-frames#237** — filed upstream, not as "your floor value is wrong" (it is correct by their governance rule: the floor bumps only on *breaking* changes to the conformance surface, and the 1.9.0 MAP-containment law was additive) but as the accurate defect: `CONFORMANCE_FLOOR` reads as a safe dependency floor and is not one, with this incident as the evidence.

---

### ~~C-372: Nothing compares a published total against the source's own published total~~ — RESOLVED 2026-11-22 (#628)

| Field | Value |
|-------|-------|
| ID | C-372 |
| Tier | 2 |
| Source | `/review-rr strategic` 2026-11-21, registering a blind spot the 2026-11-17 expert panel identified and left unrecorded |
| Trigger | **Before the next statement to anyone outside this repository that our figures agree with a source's** — including the pending follow-up to the external reviewer. Also when the panel's four options are next weighed, whichever comes first |
| Location | Absence, not a location. The nearest existing instrument is ADR-027's harvest `TotalCount` check, which compares a fetch against the API's own count and lives in production code rather than a test |

**What is missing.** No test, assertion, runbook step or monitor in this repository compares a figure we
publish against the figure the source publishes. Conservation (ADR-040) proves the pipeline neither created
nor destroyed deaths; it is structurally silent on whether the deaths should have been there at all, and
ADR-040:137 says so in its own words.

**What that cost.** The annual-release supersession defect (#594/#595) ran in the served store for four and
a half months. Global totals sat above UCDP's by +0.03% (2022), +0.2% (2023) and +1.3% (2024); Ukraine 2024
read 100,601 against UCDP's 98,352. Every conservation invariant held the entire time, and **nothing went
red, because nothing could.** It was found by an external reader comparing a number we had mailed him to
the number on ucdp.uu.se.

**Why this is registered as an absence rather than closed.** A multi-expert panel was convened on 2026-11-17
on exactly this question and produced four options:

1. an out-of-band comparison in the monthly pipeline, signalling through the existing healthchecks.io path;
2. a fail-loud assertion at viewpoint-build time, in the manner of ADR-027's harvest check;
3. a manual step in the redeploy runbook, reading the per-country-year movement table against UCDP's figures;
4. nothing — accept that cross-source agreement is verified by measurement at incident time, and record that
   as a deliberate, dated decision rather than an oversight.

**No option was chosen and no decision was written down.** Option 4 is a legitimate answer and may well be
the right one for a solo operator; what is not legitimate is arriving at it by default. #597 was filed on
2026-11-17 precisely because enumerated lists in this project's ADRs get read as exhaustive when they are
not, and an unrecorded decision will be read the same way — as an oversight nobody noticed, by whoever next
asks why there is no such check.

**The open design question, which is why this is hard rather than merely undone.** The property is
non-stationary: UCDP revises its own back catalogue between releases, so *"our total equals UCDP's total"*
is only true against a pinned release version. A check asserting agreement with a third party's *current*
figure is a test of the world, not of this code, and will go red for reasons outside the repository —
exactly the failure now recorded in the **fails-red** cluster. Any instrument chosen here must pin the
release it compares against.

**Tier 2, not Tier 1.** No corruption is in flight: the specific defect is fixed, verified against production
on 2026-11-20 (2022 = 317,936; 2023 = 170,432; 2024 = 188,209; Ukraine 2024 = 91,779 on UCDP's own country
field, all exact). This is structural fragility with a near-term trigger, which is the Tier 2 definition.

**Whatever instrument is chosen should be weighed against C-371 as well.** C-371 is the same family — a short
harvest of the newest annual release now deletes the previous release's rows, because the supersession rule
cannot tell "UCDP withdrew it" from "we failed to fetch it". One instrument covering both is worth more than
two.

Cross-ref: C-366 (its trigger fires on the same act — a statement to an outside party that our figures agree
with a source's; and the +22.6% that statement would omit), C-371 (same family), C-359 and C-153 (the ACLED
counterparts — a short harvest recorded as success), the **"a delivered number shaped by choices no consumer
can see"** cluster, the **fails-red** cluster, ADR-027, ADR-040:137. GitHub: #597.

**Resolved 2026-11-22 (#628).** The narrative above is kept; what it says about the gap was true
until this date. Option **(A)** of the panel's four was chosen: an out-of-band comparison inside
the monthly pipeline, signalling through the existing failure path rather than through CI.

- The decision is **recorded** in ADR-040's amendment of 2026-11-22, which is the half of this
  entry that was missing — the panel had produced four options and chosen none, and #597 exists
  because an unrecorded choice reads as an oversight.
- `scripts/verify_source_parity.py` compares the served grid against the annual UCDP release held
  in our own consolidated store, per year and per violence type, reporting the remainder left
  unexplained by the `.9`-exclusive mass. It reads the **served** store by default, so an export
  that wrote nothing cannot pass it.
- It runs as **`refresh_pipeline.sh` step 14**, after the consumer-contract check, with
  `--skip-last-year`.
- **Observed failing before being trusted.** 50 state-based 2023 events carrying **151 deaths**
  were removed from the annual release in a copy of the store — the exact shape of the defect this
  entry is about. The check's published figure fell by exactly 151, the unexplained remainder rose
  by exactly 151, and it exited 1. Not merely red: red by the right amount.
- 17 guards, and **nine mutations** applied to the script with `__pycache__` cleared around each,
  all nine caught by the right test.

Two things this does **not** resolve, stated so the resolution is not read as wider than it is.
**C-371 is not subsumed:** comparing against the release in our store cannot detect that the
newest release was never fetched, because a short harvest and a non-existent release look the
same from here. And the parity reader has to replicate the viewpoint's survivorship to do its
job; the first end-to-end run got that wrong and reported 108 of 108 totals as failures against a
store that was fine — ADR-017's two harvest vintages of one release, double-counted. Fixed and
guarded, but the coupling is live and is why option (C), a human reading the table by eye, was
rejected: a tired reader widens a tolerance where a script's author goes and finds ADR-017.

Generalising this shape to other sources is **C-374**, deliberately not done.

---

## Tier 3 — Improve Quality

### ~~C-261: No provenance ledger entry for skip events — audit trail has temporal gaps~~

**Resolved 2026-06-09:** ADR-041 implementation adds ledger entries for both skip (`outcome: "unchanged"`) and success (`outcome: "success"`) in both assembly and export. `--force` flag added to both scripts, bypassing skip entirely per ADR-032 precedent. Integration tests `test_skip_records_ledger_entry` and `test_export_skip_records_ledger_entry` verify ledger writes. `test_force_flag_bypasses_skip` and `test_export_force_bypasses_skip` verify the override.

| Field | Value |
|-------|-------|
| ID | C-261 |
| Tier | ~~3~~ → Resolved |
| Source | content-addressed skip investigation (2026-06-09) |
| Trigger | Operator investigates a data freshness question and cannot determine from the ledger whether the pipeline ran and found no changes, or simply didn't run |
| Location | `scripts/assemble_grid.py`, `scripts/export_zarr.py`, `src/datafactory_provenance/skip.py` |

When the content-addressed skip logic determines that inputs haven't changed, both `assemble_grid.py` and `export_zarr.py` print "SKIP: ..." and return 0. Neither script appends a ledger entry recording the skip event. The provenance trail has temporal gaps — there is no way to distinguish "pipeline ran at 21:00, nothing changed" from "pipeline didn't run at 21:00."

The established pattern from ADR-032 (harvest idempotence and caching) records `"outcome": "unchanged"` in ledger entries when a harvest finds no new data. The skip logic should follow this vocabulary: `success` (work done), `unchanged` (inputs matched, work skipped), `cached` (output reused), `failed` (error).

Additionally, the skip logic has no `--force` flag to bypass caching, which ADR-032 mandates as a safety valve ("all cache layers must be bypassable with `--force`"). A corrupted `provenance.json` with matching digests would permanently prevent rebuild with no override mechanism.

See also C-259 (skip completeness gap), C-260 (source removal), ADR-032 (harvest idempotence — the model pattern). Part of causal cluster: **Artifact consistency**.


### ~~C-256: No definition of "data soundness" as a testable property~~

| Field | Value |
|-------|-------|
| ID | C-256 |
| Tier | 3 — organizational/maintainability gap affecting multiple operators and the deploy decision |
| Source | expert-method-review (2026-06-08), synthesis of Betancourt/Gelman/Gneiting/Hyndman perspectives |
| Trigger | Before next deploy that follows a mid-cycle data correction or new source integration — operator must manually integrate pytest, visual audits, `check_health.py`, and manual inspection with no composite decision |
| Location | No artifact exists; concept is implicit across `tests/test_falsification_deploy_readiness.py`, `scripts/check_health.py`, `src/datafactory_provenance/health.py`, and operator knowledge |

"Data soundness" is used informally across ADRs, test names, and operational procedures but has no formal definition as a testable property. Without a definition, testing is reactive (add a test per incident) rather than systematic (test against a specification). The expert-method-review proposes a four-part definition: data is sound if (a) all count conservation invariants hold at every boundary, (b) all derived artifact digests match their sources, (c) no feature-month parity exceeds float32 tolerance, (d) no temporal coherence anomaly is flagged. This should be codified in an ADR and implemented as a single `check_deploy_readiness.py` script returning PASS/FAIL. Currently, the operator must mentally integrate 4+ signal sources with no composite score.

See also C-253 (digest gates — component b), C-258 (conservation at all boundaries — component a), C-255 (health check false assurance — symptom of missing definition). Part of causal cluster: **Data soundness**.

**Resolved 2026-06-18:** ADR-045 (`docs/ADRs/045_data_soundness_invariants.md`) defines soundness as layer-boundary invariant preservation (#200). Includes invariant chain table, extensive vs intensive distinction, and gap table of tested vs untested invariants.

---

### C-126: No transform layer — models using viewser transforms cannot migrate — [DEFER]
14 distinct viewser transforms are in active use across the fleet: `replace_na`, `fill`, `tlag` (832 uses), `countrylag` (486), `gte` (316), `decay` (288), `time_since` (285), `ln` (233), `moving_sum`, `spatial.lag`, `sptime_dist`, `treelag`, `delta`, `moving_average`. The factory provides raw values + `fillna(0)` only. Models using any transform beyond fillna cannot migrate without reimplementing those transforms outside viewser. The transform layer will likely be a separate repo or integrated into model classes (hydranet, r2darts2, stepshifter) — too early to decide architecture. **Trigger (rewritten 2026-11-21, `/review-rr strategic`): before telling any model repository that datafactory can replace viewser for their inputs.** That statement is the act that makes this gap load-bearing — until it is made, the absence of a transform layer costs nothing. The superseded trigger, *"model migration plan requires features derived from viewser transforms"*, was perpetual: it has been true since the entry was written.
**Source:** Falsification audit 2026-04-20 (F7). Cross-ref: S2 in `test_falsification_viewser_replacement.py`.

### ~~C-144~~: ~~Compilation `to_pydict()` materializes millions of Python objects~~ — Resolved #275

| Field | Value |
|-------|-------|
| ID | ~~C-144~~ |
| Tier | ~~3~~ |
| Source | repo-assimilation (2026-04-30) |
| Trigger | ~~When the consolidated store exceeds ~5M events (currently ~2.3M), compilation memory usage on the CPX32 server (32GB) may exceed available RAM~~ |
| Location | `src/datafactory_compilation/grid_compilation.py` (`_place_events`) |

**Resolved 2026-06-26 (#275).** Replaced `table.to_pydict()` with columnar `.to_numpy(zero_copy_only=False)` extraction per column, producing `dict[str, np.ndarray]`. Bin assignment now stores integer row indices (`dict[tuple[int,int], np.ndarray]`) instead of full event dicts. Aggregation constructs ephemeral 1-key dicts on-the-fly, bounded by bin size (~100 events) not total events (~2M). Strategy function interface `(list[dict], str) -> float` preserved unchanged. Tests in `TestColumnarExtractionGreen` and `TestColumnarExtractionBeige` verify row-index arrays, column-array values, filtered aggregation, and empty-input edge case.

### ~~C-145~~: ~~Viewpoint builder loads full consolidated store into memory~~ — Resolved #276

| Field | Value |
|-------|-------|
| ID | ~~C-145~~ |
| Tier | ~~3~~ |
| Source | repo-assimilation (2026-04-30) |
| Trigger | ~~When the consolidated store exceeds ~5M rows on a memory-constrained machine, or when building viewpoints on developer laptops with <16GB RAM~~ |
| Location | `src/datafactory_viewpoint/builders/ucdp_v1.py`, `src/datafactory_viewpoint/builders/acled_v1.py` |

**Resolved 2026-06-26 (#276).** Both UCDP and ACLED viewpoint builders now use column-selective Parquet reads. UCDP: `pq.read_schema()` first, then `pq.read_table(columns=...)` skipping `_ingested_at`, `_harvest_digest`, `_harvest_timestamp` (pure metadata) while keeping `_source_type` and `_source_version` (needed for survivorship). ACLED: same schema-first pattern, validates `REQUIRED_CONSOLIDATED_FIELDS` against schema before reading, then skips all `STRIPPED_FIELDS`. Tests in `TestColumnSelectionGreen` verify metadata exclusion and survivorship correctness with column selection.

### ~~C-235~~: Source registry declares nonexistent SHDI downstream entries — Resolved #105

| Field | Value |
|-------|-------|
| ID | C-235 |
| Tier | 3 |
| Source | expert-code-review (2026-06-03), pipeline status page initiative |
| Trigger | SHDI viewpoint implemented without removing or updating phantom downstream entries; or new developer reads registry and assumes SHDI is fully integrated |
| Location | `src/datafactory_provenance/source_registry.py:273-278` (SHDI Viewpoint), `src/datafactory_provenance/source_registry.py:315-320` (SHDI Compilation) |

`PIPELINE_SOURCES` contains `SourceEntry` declarations for "SHDI Viewpoint" (with `viewpoint/shdi_v1_ledger.jsonl`) and "SHDI Compilation" (with `compilation/shdi_ledger.jsonl`). No corresponding code exists: no `builders/shdi_v1.py`, no `compile_shdi.py`, no assembly integration. These entries create false expectation of integration completeness. The SHDI harvest entry (line 192-205) declares 4 features (`shdi_shdi`, `shdi_healthindex`, `shdi_edindex`, `shdi_incindex`) that `get_all_features()` returns, causing `verify_remote.py` to expect 79 features when the grid contains 75.

The root cause is that the source registry conflates "this source will eventually produce these features" (planning document) with "these features are in the grid" (deployment document). Six experts in the 8-expert review flagged this as the core issue. See D-32 for the disagreement on the fix approach.

Cross-ref: C-164 (WET debt — SHDI copied patterns), D-32 (assembled flag vs feature removal). GitHub: #101, #103.

### ~~C-237: Status page generation + delivery verification gap~~ — RESOLVED 2026-06-18

| Field | Value |
|-------|-------|
| ID | C-237 |
| Tier | 3 |
| Source | expert-code-review (2026-06-03), Nygard perspective; falsification audit (2026-06-04, F5) |
| Trigger | Before next production deploy — verify #126 implementation closes delivery gap; or EXIT trap runs but output doesn't land at Caddy path |
| Location | `scripts/refresh_pipeline.sh:47` (`set -euo pipefail`), `scripts/refresh_pipeline.sh:92-98` (EXIT trap), `scripts/generate_status.py:410` (output path default) |

Two gaps in the status page generation chain:

**Gap 1 — Generation reliability:** The original `set -e` concern was mitigated by moving generation into a `trap EXIT` handler (lines 92-98). The EXIT trap fires on normal exit, ERR, SIGTERM, SIGHUP, SIGINT — but NOT on SIGKILL. The `|| echo` pattern inside the trap suppresses `generate_status.py` failures silently.

**Gap 2 — Delivery verification (from falsification audit F5):** Even when the EXIT trap runs and `generate_status.py` succeeds, nothing verifies the output file exists at the path Caddy actually serves (`/srv/views-data/status.html`). The script writes to `data/status.html` (relative to repo). No post-generation check confirms reachability. The v1.2.27 diagnosis was built on HTTP status codes (401/404) without ever verifying whether the file was generated on the server — symptom-based diagnosis, not root-cause verification.

**Mitigation:** #126 proposes adding a verify check to `verify_remote.py` and a file-existence check to the EXIT trap. When implemented, this resolves Gap 2 for deployments but not for the daily cron (C-238, now resolved — daily cron covered by #123).

Cross-ref: C-131 (no external monitoring for cron), ~~C-238~~ (resolved 2026-06-06). GitHub: #101, #104, #123, #126.

**Resolution (2026-06-18):** 4 characterization tests in `tests/test_generate_status.py::TestDeliveryContract` pin: HTML output written, all sources present, generation timestamp, feature count 79. Sprint epic #205, issue #204.

### ~~C-238: Issue #104 stale Caddy claims + orphaned daily cron requirement~~ RESOLVED

Resolved 2026-06-06 (review-rr strategic curation). Issue #104 closed with comment pointing to #123 as the superseding issue. The stale Caddy claims, wrong paths, and orphaned daily cron requirement in #104 can no longer mislead developers because the issue is closed. #123 and #125 were updated with concrete fix instructions and acknowledgment of manual post-pipeline server steps.

**Source:** falsification audit (2026-06-04, F2+F4). Cross-ref: C-237 (delivery gap, still open), C-239 (resolved same session).

### ~~C-243: ADR-040 hierarchical reconciliation untested (gaul0/1/2 sum equality)~~ RESOLVED

Resolved 2026-06-06 (PR #135). `check_nesting()` and `assert_hierarchical_reconciliation()` added in `src/datafactory_adapters/_reconciliation.py`. 6 tests in `tests/test_hierarchical_reconciliation.py` (Green/Beige/Red tiers + real-data skipif test). Tests verify nesting (every L2→L1 and L1→L0 mapping is unique) and sum reconciliation (grouping by any level produces identical totals).

Cross-ref: C-242 (resolved same PR), C-241 (intensive feature gap, still open), ADR-040.

### ~~C-156: ACLED temporal range mismatch — zero-fill before 2020 in assembled grid~~ — RESOLVED 2026-06-26

| Field | Value |
|-------|-------|
| ID | C-156 |
| Tier | 4 (demoted from 3 during review-rr strategic curation 2026-06-24 — documented, consumer-responsibility, single-developer, trigger requires consumer unawareness) |
| Source | ACLED grid verification (2026-05-06) |
| Trigger | Model uses ACLED features for pre-2020 months without awareness that values are zero-fill, not observed zeros |
| Location | `scripts/assemble_grid.py`, `src/datafactory_query/dataset.py` |

**Resolved:** Assembly temporal alignment hardening sprint (#266, 2026-06-26). All three resolution options (a) and (b) implemented: (a) `first_valid_acled_month_id` recorded in `provenance.json` alongside existing `last_valid_acled_month_id`; (b) `load_dataset()` emits `UserWarning` when consumer requests ACLED features for months before `first_valid_acled_month_id`. Same pattern applied to all 5 non-UCDP sources (ACLED, GHS-POP, GHS-BUILT-S, V-Dem, SHDI). Option (c) NaN-fill deferred — would break models expecting float32 without NaN handling. ADR-047 documents the temporal anchor architecture.

See also C-130 (zero-filled future months), C-133 (zero-padding warning bypass), C-286 (temporal anchor).

### C-153: ACLED API has no TotalCount — silent truncation undetectable — [OPEN — PREMISE CORRECTED 2026-10-20]

| Field | Value |
|-------|-------|
| ID | C-153 |
| Tier | 3 |
| Source | ACLED test review (2026-05-03) |
| Trigger | ~~ACLED API starts enforcing server-side result caps or query complexity limits that return partial data within a single page~~ — **rewritten 2026-10-25:** the original fires on a world event we have no instrument to observe, which on a *detectability* concern means it can never be known to have fired. **Before the next change to ACLED fetch or pagination logic, or when #510 lands.** |
| Location | `src/datafactory_harvester/sources/acled.py:fetch_paginated()`, `docs/ADRs/027_harvest_count_verification.md` |

The ACLED API response envelope has `"count": null, "total_count": null` — there is no server-reported total to verify pagination completeness. The harvester terminates on empty/short pages (correct behavior for complete pagination) but cannot detect if the API silently caps results within a page. Unlike UCDP (which provides `TotalCount`), there is no way to verify "did I get everything?" without an independent count source. ADR-027 documents this as an accepted limitation with the short-page heuristic as the only available detection signal. Not Tier 1/2 because: (a) short-page heuristic catches most truncation, (b) documented in ADR-027, (c) no evidence truncation occurs in practice. Medium because: if it does occur, downstream models train on incomplete data with no error signal.

See also C-72 (HTTP 429 not distinguished), C-45 (no schema evolution strategy).

**Addendum 2026-10-10 (#487) — the detection signal this entry names no longer exists.**
The paragraph above says the harvester *"terminates on empty/short pages (correct behavior for
complete pagination)"* and that ADR-027 documents the **short-page heuristic as the only available
detection signal**. ACLED deprecated offset pagination on 2026-10-27, so `fetch_paginated()` now
walks cursors and terminates only on `next_cursor is null`. **The short-page break was deleted** —
under cursor pagination a short page is not evidence of anything, and keeping the break is how the
migration would have truncated harvests silently.

**This is a net improvement to the risk, and the entry stays open anyway.** `next_cursor` is a
*server-declared* continuation token where the short-page rule was a *client-side inference*, so the
series boundary is now stated by ACLED rather than guessed by us, and two conditions that used to be
indistinguishable from a clean finish now raise (ADR-011): a missing `next_cursor` key, and no
events while the cursor is still live.

**What has not changed is the thing this entry is actually about.** The envelope still reports
`"count": null, "total_count": null` — re-confirmed against live cursor responses on 2026-10-10, on
every page of an 8-page walk. There is still no server-reported total, ADR-027's tolerance rule
still cannot be applied to ACLED, and "did I get everything?" is still unanswerable from the
response alone. Had either field carried a value this entry would have **closed**; it did not.

Tier unchanged at 3. The trigger is unchanged and still correct: it fires on server-side capping
*within* a page, which cursor pagination does nothing to reveal.

Parity between the two methods was measured before the deadline, because it could not be measured
after: 7,609 events, 8 requests each way, identical on four oracles
(`reports/investigation_acled_cursor/findings.md`). Cross-ref C-359 (the harvest-count gap this
investigation surfaced), #487, #488.

**Amendment 2026-10-20 (#510) — the premise is false. ACLED does report a total; we never asked for one.**

The paragraph above states *"There is still no server-reported total"* and closes with *"Had either
field carried a value this entry would have **closed**; it did not."* **It does, with one query
parameter.** #510 measured the same slice twice, identical but for the flag:

```
without with_total   ->  count: None   total_count: None
with with_total=true ->  count: 5      total_count: 2340
```

`next_cursor` was unchanged by the flag, so it composes with cursor pagination rather than replacing
it. A full three-page walk then reported `total_count: 2340` on **every** page — constant across the
walk, and exactly equal to the events collected. The string **`with_total` appears nowhere in this
repository** — not in code, not in docs, not in this register.

**Why this entry got it wrong, which is the part worth keeping.** The 2026-10-10 addendum above
re-confirmed `total_count: null` *"on every page of an 8-page walk"* and treated that as settling
the question. It did not, because it measured the **default** envelope — and a field that requires
an opt-in flag cannot appear in a response that never requested it. The measurement was sound and
the inference from it was circular: it confirmed the absence of something we were not asking for.
Five months of this entry, and ADR-027's ACLED exemption, rest on that inference.

**What changes.** Tier stays 3 — the severity is unchanged, and nothing about the delivered data is
known to be wrong. What changes is cost and closability: this was an accepted permanent limitation
and is now a one-parameter fix that closes this entry, makes ADR-027's existing tolerance rule
applicable to ACLED, and renders C-359 largely redundant by its own stated condition. It also
removes the reason ACLED is exempt from a rule every other source follows.

**Not fixed here.** Sending the flag is #510's work, and ADR-027's ACLED exemption needs amending
when it lands. This amendment only stops the register asserting the opposite.

Cross-ref: **#510** (the measurement and the fix), C-359 (whose redundancy condition this
satisfies), ADR-027 (the exemption that rests on the false premise), C-362 and C-336 (the same
failure shape: a premise measured once and never re-derived).

### C-164: Cross-layer WET debt — 6 sources replicate patterns across all 4 layers — [TRIGGER FIRED]

| Field | Value |
|-------|-------|
| ID | C-164 |
| Tier | 3 |
| Source | WET-before-DRY audit (2026-05-19), GHS-POP Phase 4 completion, expert code review (2026-05-30) |
| Trigger | **Fired 2026-05-22 (GHS-BUILT-S), 2026-05-26 (V-Dem), 2026-05-29 (SHDI):** 6th pipeline source copied cross-layer patterns without extraction. Acknowledged 2026-06-12 (review-rr strategic): accepted at Tier 3 — WET-before-DRY strategy is intentional, patterns are clear, extraction is safe when WDI arrives. **Rewritten trigger:** Before WDI integration (10th source). |
| Location | All `src/datafactory_*` packages — see inventory below |

**Addendum 2026-07-31 (falsification audit, P5) — the deferral was uncountable, and the threshold had been moved after it fired.**

Three `xfail` markers in `tests/test_falsification_solid_compliance.py` deferred this work with the reason *"9 sources, threshold 10"*. **No artifact in this repository counts 9.** Measured: pipeline scripts 5, harvester source modules 10, harvest entries in `PIPELINE_SOURCES` 11, total registry entries 25, source flags in `assemble_grid.py` 6, compile steps in `refresh_pipeline.sh` 6. A trigger stated in a unit nobody can count can never be observed to fire, which turns a deliberate deferral into a permanent one by accident — the opposite of what WET-before-DRY is for.

Worse, this entry already says so itself. The Trigger field above records **"Fired 2026-05-22 (GHS-BUILT-S), 2026-05-26 (V-Dem), 2026-05-29 (SHDI): 6th pipeline source copied cross-layer patterns without extraction"**, and the title still carries **[TRIGGER FIRED]** — then the same field rewrites the trigger to *"Before WDI integration (10th source)."* **The threshold was raised from 6 to 10 after it fired**, and the tests then reported a third number that matched neither.

Corrected, without changing the policy — WET-before-DRY is deliberate and stays:

- **The unit is pipeline sources wired end-to-end into `assemble_grid.py` and `refresh_pipeline.sh`.** That is the thing the duplication is proportional to, and it is what this entry's own "6th pipeline source" language already meant.
- **The count is 6**: UCDP, ACLED, GHS-POP, GHS-BUILT-S, V-Dem, SHDI. Threshold remains 10.
- The three `xfail` reasons now state unit, count and threshold, so the next reader can check the arithmetic rather than trust a number.
- **Both test lists were stale**: they enumerated 5 hardcoded flags/steps and omitted SHDI, so the guards under-reported the very duplication they exist to measure. SHDI added to both.

What is *not* being changed: the decision to defer. Extraction against 6 near-identical instances is safer than against 3, and the operator's rule is explicit. The defect was that the deferral could not be audited, not that it was wrong.

With 4 sources implemented (UCDP, ACLED, GHS-POP, GHS-BUILT-S), the codebase has accumulated intentional WET patterns across all four layers. The WET-before-DRY strategy (ADR: write 3 times before abstracting) has succeeded — concrete patterns are now clear. The 4th source (GHS-BUILT-S, v1.2.20) copied all patterns again, confirming the abstraction boundaries.

**Inventory status re-audited 2026-07-31 — half of it was already paid down, and this entry never noticed.** The list below was written in May and has been read since as the outstanding debt. Four of the eight items are complete, verified by *adoption* rather than by the existence of a file:

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | Harvester config validation | **DONE** | `src/datafactory_harvester/validation.py` holds `validate_positive_int`, `validate_positive_float`, `validate_nonempty_string`, `validate_string_tuple`; **10 source modules import it** |
| 2 | Consolidation helpers | open | `_build_harvest_index` still duplicated in `consolidators/ucdp.py` and `consolidators/acled.py`; no shared home |
| 3 | Viewpoint builder scaffolding | open | no shared scaffold module in `datafactory_viewpoint/`; **0 builders** import one |
| 4 | Compilation output writing | open | no `_write_grid_output` anywhere in `src/` |
| 5 | `_VIEWS_EPOCH_YEAR` duplication | **DONE** | zero occurrences in `src/` — the constant is gone |
| 6 | Provenance ledger dict building | open | no ledger-entry builder in `src/` |
| 7 | Pipeline runner scripts | **DONE** | `pipeline_runner.py` exists and **5 of 5** `run_*_pipeline.py` use it |
| 8 | Harvest script wrappers | **DONE** | `harvest_runner.py` exists and **9 of 9** `harvest_*.py` use it |

These correspond to the completed PR-1, PR-3, PR-5 and PR-6 work. The lesson is the same one this register keeps relearning: **a debt entry that is never re-audited overstates the debt**, and an inventory written once reads as current forever. The four open items are ordinary backlog with honest status, not a deferral hiding behind a threshold.

**Threshold correction.** The trigger above was rewritten to "10th source" after firing at the 6th. The repo's own rule — quoted in this entry's own text — is *write 3 times before abstracting*. **The threshold is 3.** At 6 wired pipeline sources the remaining four items are therefore **overdue, not deferred**, and should be scheduled as normal work rather than waiting on a number that was raised to avoid them. Nothing about WET-before-DRY changes; 3 is what it always said.

**Original inventory of cross-layer WET patterns (May 2026), retained for the record:**

1. **Harvester config validation** (5 files): `timeout >= 1`, `page_size >= 1`, `max_retries >= 1`, year range validation — all follow identical `if val < 1: raise ValueError` patterns. Files: `ucdp_annual.py`, `ucdp_candidate.py`, `ucdp_dot9.py`, `acled.py`, `ghspop.py`. Abstraction: trivial (shared validators or base config).

2. **Consolidation helpers** (2 files): `_build_harvest_index()`, `_get_harvest_metadata()`, and `_tag_table()` are line-by-line identical between `consolidators/ucdp.py` and `consolidators/acled.py`. Only dedup key construction differs. Abstraction: trivial-moderate (extract shared functions, parameterize dedup key).

3. **Viewpoint builder scaffolding** (3 files): Config-or-shortcut pattern, file existence check, provenance recording, ViewpointResult construction — structurally identical across `acled_v1.py`, `ghspop_v1.py`, and `ucdp_v1.py` (via `builders/ucdp_v1.py`). Core logic differs (event filtering vs. spatial aggregation). Abstraction: moderate (base builder class with template method).

4. **Compilation output writing** (2 files): `grid.npy`, `pgids.npy`, `time_steps.npy`, `feature_names.json`, `provenance.json` — identical output generation code in `grid_compilation.py` and `pregridded_compilation.py`. Input logic is fundamentally different (lat/lon events vs. pgid/month_id rows). Abstraction: moderate (extract `_write_grid_output()` helper).

5. **`_VIEWS_EPOCH_YEAR = 1980`** (2 files): Duplicated in `ghspop_v1.py` and `pregridded_compilation.py`. Already defined as `_VIEWS_EPOCH` in `temporal_generator.py`. Abstraction: trivial (import from single source).

6. **Provenance recording** (~48 call sites): `append_ledger_entry()` called with structurally similar dicts across all layers. Common fields: dataset, outcome, ledger_version, digest_algorithm. Source-specific fields vary. Abstraction: trivial-moderate (builder pattern for ledger dicts). See also C-06.

7. **Pipeline runner scripts** (3 files): `run_ucdp_pipeline.py`, `run_ghspop_pipeline.py`, `run_ghsbuilts_pipeline.py` replicate the same orchestration pattern (~846 lines combined): argparse setup, `--skip-to` logic, sequential step execution with log headers. Core logic varies (which steps to run, source-specific paths). Abstraction: moderate (shared runner with pluggable step definitions).

8. **Harvest script wrappers** (7 files): `harvest_ucdp.py`, `harvest_acled.py`, `harvest_ghspop.py`, `harvest_ghsbuilts.py`, `harvest_priogrid.py`, `harvest_gaul.py`, `harvest_candidates.py` are thin ~150-line wrappers (~1,035 lines combined) that parse args and call the harvester function. Structurally identical. Abstraction: trivial (shared `harvest_main()` wrapper with source config).

**Recommended abstraction order** (by ROI when 5th source arrives):
1. `_VIEWS_EPOCH_YEAR` constant dedup (trivial, 5 min)
2. Compilation output writer extraction (moderate, prevents most duplication)
3. Harvest script wrappers (trivial, 7 near-identical files)
4. Harvester config validators (trivial, prevents 5→6+ duplication)
5. Pipeline runner shared infrastructure (moderate, 3 files with shared arg/step pattern)
6. Consolidation shared helpers (moderate, 3 near-identical functions)
7. Viewpoint builder base class (moderate, highest design risk)

Cross-ref: C-44 (harvest pipeline template), C-07 (frozen dataclass pattern), C-155 (visual audit framework), C-06 (provenance composability), C-219 (PrecomputedData CIC).

**Note (2026-05-26, visual audit docs falsification):** Beyond code duplication, the verification scripts also lack governance: no ADR, CIC, or standard defines what a verification script must check, how plots are selected, or what "PASS" means. ADR-005 covers unit/integration tests. ADR-019 covers aesthetics. Neither covers visual audit methodology. When extraction happens, a verification standard should accompany it.

**Note (2026-05-22):** Trigger fired — GHS-BUILT-S (8th source, 4th raster) copied all 6 patterns. `ghsbuilts_v1.py` duplicates `_read_geotiff`, `_aggregate_with_alignment`, `_interpolate_temporal` from `ghspop_v1.py`. `_VIEWS_EPOCH_YEAR` now duplicated in 3 files. Accepted for v1.2.20; extract shared raster utilities before 5th source (V-Dem or WDI).

**Note (2026-05-24, tech-debt-cleanup investigation):** Quantified each pattern for extraction planning:

| # | Pattern | Identical lines | Files | Extraction risk | Notes |
|---|---------|----------------|-------|----------------|-------|
| 1 | Harvester config validators | 36 (12×3 UCDP) | 5 | Safe | `page_size`, `max_retries`, `timeout` checks |
| 2 | `_tag_table()` | 34 | 2 | Safe | 100% copy-paste; zero domain variance |
| 3 | Viewpoint scaffolding | 35 | 4 | Moderate | Config-or-shortcut + provenance; tightly coupled to config classes |
| 4 | Compilation output writer | 30 | 2 | Safe | Only diff: pregridded adds 3 diagnostic fields to ledger dict |
| 5 | `_VIEWS_EPOCH_YEAR` | 2 | 3 (ghspop_v1, ghsbuilts_v1, pregridded imports correctly) | Safe | Trivial: replace private copies with import |
| 6 | Provenance recording | ~48 call sites | all layers | Moderate | Deferred — C-06 tracks this |
| 7 | Pipeline runners `--skip-to` | 80-120 | 3 | Moderate | Step index handling, timing, fallback validation |
| 8 | Harvest script wrappers | 200-250 | 7 | Moderate | argparse + timing + banner boilerplate |

Raster-specific functions confirmed identical copy-paste between `ghspop_v1.py` and `ghsbuilts_v1.py`:
- `_read_geotiff()`: 39 lines identical (pure I/O, no domain coupling)
- `_interpolate_temporal()` + `_interp_step()` + `_interp_linear()`: 103 lines identical (pure data transformation)
- `_aggregate_with_alignment()`: 74 lines each, **NOT identical** — ghspop has nodata masking (float32, `strip[(strip == nodata) | (strip < 0.0)] = 0.0`), ghsbuilts has no masking (uint32, no nodata sentinel). Domain-justified divergence — **do not extract**.

**Total confirmed-safe extraction candidates: ~340 lines across patterns 1-5 + raster functions. Total deferred: ~530 lines across patterns 3, 6-8 (moderate risk or larger refactor scope).**

**v1.2.21 extractions completed (2026-05-25):**
- Pattern #2 resolved: `_tag_table()` extracted to `datafactory_consolidation/tagging.py` (Task 6)
- Pattern #4 resolved: compilation output writer extracted to `datafactory_compilation/output.py` (Task 7)
- Pattern #5 resolved: `VIEWS_EPOCH_YEAR` moved to `datafactory_provenance/constants.py` (Task 3)
- Raster I/O resolved: `_read_geotiff()` extracted to `datafactory_viewpoint/raster_io.py` (Task 4)
- Temporal interpolation resolved: `_interpolate_temporal()`, `_interp_step()`, `_interp_linear()`, `VALID_TEMPORAL_INTERPOLATIONS` extracted to `datafactory_viewpoint/temporal.py` (Task 5)
- Remaining: patterns 1 (harvester config validators), 3 (viewpoint scaffolding), 6 (provenance recording), 7 (pipeline runners), 8 (harvest wrappers) deferred to next cycle.

**Note (2026-05-26, review-rr strategic):** V-Dem (9th source, 5th pipeline source) added — replicated harvest, viewpoint, compilation, pipeline runner, and harvest wrapper patterns. V-Dem viewpoint uses ISO3→pgid crosswalk (new pattern, not raster-based), so raster-specific extractions (patterns already done in v1.2.21) don't apply. Remaining unextracted patterns (1, 3, 7, 8) were each copied one more time. Total: 5 pipeline sources replicating 5 remaining patterns = 25 pattern copies.

**Note (2026-05-28, review-rr strategic curation):** C-44 merged into this entry. C-44 (harvest pipeline template) was a subset covering only the harvest layer; its 9 accumulated notes tracked each source addition. The harvest template gap is covered here as patterns #1 (harvester config validators) and #8 (harvest script wrappers). C-183 was previously merged into C-44, and now transitively merges here.

**Note (2026-05-30, expert code review C-164):** SHDI (10th source, 6th pipeline source) added — replicated all remaining unextracted patterns. Deep audit quantified actual pattern scope:
- Pattern #1: 10 config classes (not 5) with `__post_init__` validation: `ucdp_annual.py`, `ucdp_candidate.py`, `ucdp_dot9.py`, `acled.py`, `ghspop.py`, `ghsbuilts.py`, `priogrid_static.py`, `gaul_admin.py`, `vdem.py`, `shdi.py`. `timeout < 1` check appears in all 10.
- Pattern #3: 5 viewpoint builders (not 3-4): `ucdp_v1.py`, `acled_v1.py`, `ghspop_v1.py`, `ghsbuilts_v1.py`, `vdem_v1.py`. All share config-or-shortcut entry point + `append_ledger_entry` with `LEDGER_VERSION`/`DIGEST_SCHEME`.
- Pattern #7: 4 pipeline runners (not 3): `run_acled_pipeline.py`, `run_ghspop_pipeline.py`, `run_ghsbuilts_pipeline.py`, `run_vdem_pipeline.py`. All use `STEPS.index(args.skip_to)` + `if skip_idx < N` pattern. Total 1,093 lines.
- Pattern #8: 9 harvest scripts (not 7): `harvest_ucdp.py`, `harvest_acled.py`, `harvest_ghspop.py`, `harvest_ghsbuilts.py`, `harvest_priogrid.py`, `harvest_gaul.py`, `harvest_shapefile.py`, `harvest_vdem.py`, `harvest_shdi.py`. Total 1,185 lines of argparse + banner + timing boilerplate.
- Pattern #6: 87 provenance call sites in `/src` (47 `append_ledger_entry`, 16 `last_digest_for_version`, 10 `compute_content_digest`, 9 `compute_file_digest`, 5 other).

Total: 6 sources × 5 remaining patterns = 30 pattern copies, 8,537 lines in pattern-affected files.

Extraction risks identified (failure mode analysis):
- FM-1 (Pattern #1): Extracted validator could produce wrong field name in error message → mitigated by TDD (test error message includes field name).
- FM-2 (Pattern #8): Shared HarvestRunner could change exit codes → mitigated by characterization tests before extraction.
- FM-3 (Pattern #7): Shared PipelineRunner could change `--skip-to` precondition checking → mitigated by source-specific preconditions declared per pipeline.
- FM-4 (Pattern #3): Config-or-shortcut resolution varies (V-Dem accepts 2 shortcuts, others accept 1) → mitigated by per-config `@classmethod from_shortcuts()`.

Recommended extraction order (TDD): #1 (config validators, trivial, low risk) → #8 (harvest wrappers, moderate, characterize first) → #7 (pipeline runners, moderate) → #3 (viewpoint scaffolding, low risk but low payoff) → #6 (provenance, HIGH risk, DEFER to C-06).

**Note (2026-06-09, content-addressed skip investigation):** A 9th WET pattern identified: digest comparison logic ("compare current digest against recorded digest, decide whether to skip/gate/detect"). This pattern appears in 5 locations: (a) `assemble_grid.py:312-357` (assembly skip), (b) `export_zarr.py:96-119` (export skip), (c) `export_zarr.py:172-194` (export digest gate), (d) `generate_consumer_data.py:206-234` (consumer digest gate), (e) `health.py:208-310` (`check_export_freshness` drift detection). Each implements the same "load provenance JSON, extract digest key, compare against computed/stored digest" logic independently. When the skip feature ships, this should be factored into `datafactory_provenance` as a reusable function (e.g., `should_skip()` or `compare_digests()`) — aligns with C-261 (no skip provenance) and the broader pattern extraction plan.

**Source:** WET-before-DRY inventory audit after GHS-POP Phase 4 completion (2026-05-19), updated GHS-BUILT-S (2026-05-22), tech-debt-cleanup investigation (2026-05-24), v1.2.21 maintenance sprint (2026-05-25), expert code review C-164 (2026-05-30).

### ~~C-186: Shapefile harvester lacks outcome vocabulary~~ RESOLVED

Resolved 2026-05-31. Outcome vocabulary (`"outcome": "success"/"unchanged"/"failed"`) and failure recording added to shapefile harvester. ADR-032 updated to reflect resolution. Tests cover all three paths. See archive.

Cross-ref: C-164 (cross-layer WET debt), ADR-032.

### ~~C-223: Compilation pipeline allocates full grid in RAM~~ RESOLVED

Resolved 2026-06-24. Both `compile_pregridded()` (`pregridded_compilation.py:191`) and `compile_grid()` (`grid_compilation.py:257`) now use `np.lib.format.open_memmap()` instead of `np.full()`. Peak RSS stays ~200 MB regardless of feature count. ADR-037 documents the bounded-memory decision. WDI readiness falsification audit confirmed memmap is in place — the R&D plan (`rd_plan_bounded_memory_compilation.md`) has been executed. See archive.

Cross-ref: C-144 (compilation to_pydict), C-145 (viewpoint full store load), C-173 (server memory headroom), D-24 (hardware vs software — resolved: both).

### ~~C-247: Dual source of truth for GAUL name files~~ — Resolved 2026-06-19 (#211)

| Field | Value |
|-------|-------|
| ID | C-247 |
| Tier | 3 |
| Source | Pre-deployment behavioral change audit (2026-06-07) |
| Trigger | `harvest_gaul.py` and `generate_area_majority_gaul.py` both run in Step 1 of `refresh_pipeline.sh`, writing `gaul0_name.parquet`, `gaul1_name.parquet`, `gaul2_name.parquet`, `iso3_code.parquet` to the same directory with different spatial join methods |
| Location | `scripts/harvest_gaul.py` (centroid-in-polygon), `scripts/generate_area_majority_gaul.py` (area-majority), `scripts/refresh_pipeline.sh` Step 1 |

Both scripts write name Parquet files to `data/raw/gaul_admin/`. `harvest_gaul.py` uses centroid-in-polygon assignment; `generate_area_majority_gaul.py` uses area-majority (ADR-039). They disagree for ~9,481 coastal cells whose centroids fall in water. In `refresh_pipeline.sh`, `harvest_gaul.py` runs before `generate_area_majority_gaul.py`, so area-majority wins — but this ordering is fragile and undocumented. Whichever runs last wins. A developer running only `harvest_gaul.py` would silently revert the name files to centroid-based assignments.

Cross-ref: C-245 (resolved — name file gap), C-246 (untested production code path), ADR-039.

---

### ~~C-245: Name file gap — 9,481 recovered cells have codes but no country names~~ RESOLVED

Resolved 2026-06-06 (PR #135). `generate_area_majority_gaul.py` extended to produce 4 name Parquet files (`gaul0_name`, `gaul1_name`, `gaul2_name`, `iso3_code`) using OCP `dtype=pa.utf8()` parameter. `GAUL_VARIABLES` split into `GAUL_CODE_VARIABLES` + `GAUL_NAME_VARIABLES` (CRP). Name files regenerated on both server (via `refresh_pipeline.sh`) and dev machine (2026-06-11). The xfail on `test_name_file_row_count_matches_code_file` has been removed — test now passes.

Cross-ref: C-149 (resolved — the root cause this gap is a residual of), ADR-039.

---

### ~~C-282: V-Dem and SHDI bypass shared temporal module — ADR-014 Principle 5 claim false for 2 of 4 builders~~

ADR-014 Principle 5 states "The shared implementation lives in `datafactory_viewpoint.temporal`" and describes two strategies (`linear`, `step`). GHS-POP and GHS-BUILT-S route through this module. However, V-Dem (`vdem_v1.py:257-258`) and SHDI (`shdi_v1.py:225-226`) implement step-function temporal expansion inline via `np.repeat()`/`np.tile()` without importing from `temporal.py`. The shared module is used by only 2 of 4 builders that perform temporal expansion — ADR-014's characterization of it as THE shared implementation is misleading.

The inline implementations produce correct results. The risk is that a future contributor reads ADR-014, assumes all temporal logic flows through `temporal.py`, modifies that module (e.g., adding provenance metadata to interpolated values), and misses the two inline implementations. The fix is either: (a) refactor V-Dem/SHDI to use `temporal.py`'s `step` strategy, or (b) narrow ADR-014's claim to accurately describe which builders use the shared module.

| Field | Value |
|-------|-------|
| ID | C-282 |
| Tier | 3 — maintainability; ADR makes a false architectural claim affecting 2 of 6 viewpoint builders |
| Source | falsify (2026-06-13), probe P-1 |
| Trigger | New builder author reads ADR-014 P5, modifies only temporal.py, misses inline implementations in vdem_v1.py and shdi_v1.py |
| Location | `src/datafactory_viewpoint/builders/vdem_v1.py:257-258`, `src/datafactory_viewpoint/builders/shdi_v1.py:225-226`, `docs/ADRs/014_viewpoints_as_derived_views.md` (Principle 5, line 86) |

Cross-ref: C-164 (WET debt — temporal.py extraction completed v1.2.21 but V-Dem/SHDI predate it), C-283 (V-Dem cross-source dep — same builder, different issue).

---

### ~~C-283: V-Dem viewpoint reads GAUL admin crosswalk — cross-source dependency violates ADR-014 Principle 6~~

ADR-014 Principle 6 states "A viewpoint builder must be a pure function of its own source data plus configuration. It must not read from other sources' consolidated stores, viewpoints, or compiled outputs." The V-Dem builder's `VdemViewpointConfig` has a default `crosswalk_path = "data/raw/gaul_admin/iso3_code.parquet"` (line 82) — a file produced by the GAUL admin harvester, stored in GAUL admin's data directory. This is a cross-source dependency: V-Dem's viewpoint reads another source's raw data.

The dependency is architecturally necessary — V-Dem publishes country-year data, so mapping to PRIO-GRID cells requires an ISO3→pgid crosswalk. By contrast, SHDI's builder uses `data/raw/shdi/gdl_to_pgid.parquet`, a crosswalk produced by its own harvester. The V-Dem builder could be fixed by: (a) having the V-Dem harvester produce its own ISO3→pgid crosswalk, or (b) moving the crosswalk to `datafactory_priogrid` as a shared spatial utility (not owned by any source), or (c) acknowledging the dependency in ADR-014 as an accepted exception. Option (c) is the simplest but weakens the principle.

| Field | Value |
|-------|-------|
| ID | C-283 |
| Tier | 3 — structural coupling; violates a newly-formalized constitutional principle |
| Source | falsify (2026-06-13), probe P-6 |
| Trigger | GAUL admin data regenerated (e.g., area-majority update changes iso3_code.parquet) without triggering V-Dem viewpoint rebuild |
| Location | `src/datafactory_viewpoint/builders/vdem_v1.py:82` (crosswalk_path default), `docs/ADRs/014_viewpoints_as_derived_views.md` (Principle 6, lines 88-94) |

Cross-ref: C-282 (V-Dem temporal bypass — same builder, different issue), C-247 (dual GAUL source of truth — same data directory).

---

### ~~C-264: Factory/models partition boundary drift — 4 alignment tests failing~~

`datafactory_query.defaults.PARTITIONS` defined calibration/validation boundaries that no longer match the partition configs in `views-models`. Factory had `calibration: train=(121,444), test=(445,492), validation: train=(121,492), test=(493,540)`. Models updated to `calibration: train=(121,456), test=(457,504), validation: train=(121,504), test=(505,552)`. All 5 integrated models (`bright_starship`, `heavy_freighter`, `heavy_strider`, `light_strider`, `shining_codex`) agreed on the new boundaries, but the factory wasn't updated. Four `TestPartitionAlignment` tests failed as a result.

| Field | Value |
|-------|-------|
| Trigger | Factory partitions updated without coordinating with views-models, or model training uses mismatched partitions |
| ID | C-264 |
| Tier | 3 |
| Source | Deploy-readiness falsification (2026-06-10) |
| Location | `src/datafactory_query/defaults.py:92-94` (`_partitions_raw`), `tests/test_structural_invariants.py:121-205` (`TestPartitionAlignment`) |

**Update (2026-06-10):** Test review found `PARTITIONS` boundaries in `defaults.py` have no unit tests for correctness or immutability. No test verifies `start < end` for all partition ranges, no test guards against silent mutation. Location: `src/datafactory_query/defaults.py:92-94`.

Cross-ref: C-29 (no end-to-end integration test).

---

### ~~C-268: gaul_admin.py has zero test coverage — 7-feature spatial join untested~~ — Resolved 2026-06-19 (#211)

`gaul_admin.py` produces 7 features (`gaul0_code`, `gaul1_code`, `gaul2_code`, `gaul0_name`, `gaul1_name`, `gaul2_name`, `iso3_code`) via area-majority spatial join with L1/L2 fallback logic. No dedicated test file exists. The CIC `gaul_admin.md` states "not yet written" in its test alignment section. The `_compute_cell_polygon_map()` function has 15 tests (C-246 resolved), but the higher-level pipeline functions — GAUL data loading, admin hierarchy parsing, fallback when L2 is unavailable — have zero tests.

| Field | Value |
|-------|-------|
| Trigger | Modification to GAUL admin hierarchy parsing, or new GAUL data release with different field names |
| ID | C-268 |
| Tier | 3 |
| Source | test-review (2026-06-10) |
| Location | `src/datafactory_harvester/sources/gaul_admin.py` (entire module), missing test file |

Cross-ref: C-246 (resolved — `_compute_cell_polygon_map` tested), C-247 (dual source of truth for GAUL name files), C-164 (WET debt — GAUL is pattern instance).

---

### ~~C-269: event_validation.py validate_events() and compare_snapshots() — zero direct tests~~

`event_validation.py` exports `validate_events()` (field presence, type checks, dedup) and `compare_snapshots()` (revision detection across harvests). Neither function has direct tests. `compare_snapshots()` is the only mechanism to detect upstream data mutations between harvest runs — if it silently fails to detect a revision, the consolidated store misses an update. `validate_events()` is called in the consolidation path but never tested for boundary conditions: empty events, missing required fields, duplicate event IDs. C-159 was demoted with the claim "both compare_snapshots and archive_snapshot are tested in their own modules" — the test review contradicts this for `compare_snapshots()`.

| Field | Value |
|-------|-------|
| Trigger | UCDP or ACLED revises a past event and `compare_snapshots()` fails to detect it, or a new field is added that `validate_events()` should reject |
| ID | C-269 |
| Tier | 3 |
| Source | test-review (2026-06-10) |
| Location | `src/datafactory_consolidation/event_validation.py` (`validate_events`, `compare_snapshots`), no dedicated test file |

Cross-ref: C-159 (demoted — demotion rationale partially contradicted), C-257 (no input validation at system boundary).

**Resolved 2026-06-18:** 8 characterization tests added in `tests/test_event_validation.py` (#196). Covers validate_events (valid input, missing field, null column, empty list) and compare_snapshots (identical, added, removed, revised).

---

### ~~C-270: _rotate_ledger() has zero tests — provenance rotation bug could destroy audit history~~

`_rotate_ledger()` in `ledger_ops.py` rotates the provenance JSONL ledger when it exceeds 10MB. The function creates a timestamped backup and starts a new ledger file. Zero tests exist for this function. A bug in rotation (e.g., truncating before backup completes, wrong backup path, race with concurrent append) could silently destroy the audit trail — the append-only property of the provenance ledger (DDIA Ch.1 p.10, Ch.11 p.457) would be violated. The function is only triggered at scale (production ledgers approaching 10MB), so any bug would first manifest in production.

| Field | Value |
|-------|-------|
| Trigger | Production ledger exceeds 10MB and rotation fires for the first time |
| ID | C-270 |
| Tier | 3 |
| Source | test-review (2026-06-10) |
| Location | `src/datafactory_provenance/ledger_ops.py` (`_rotate_ledger`), no test coverage |

Cross-ref: C-46 (no ledger write idempotency), C-136 (non-UTF8 ledger crash).

**Resolved 2026-06-18:** 5 characterization tests added in `tests/test_provenance.py::TestRotateLedgerCharacterization` (#197). Pins .1 creation, backup shifting, .10 cap, below-threshold no-op, and original file absence after rotation.

---

### ~~C-286: UCDP as implicit temporal anchor — source data silently dropped if UCDP contracts~~ — RESOLVED 2026-06-26

Assembly (`assemble_grid.py`) aligns all sources to UCDP's `time_steps.npy`. Each source's temporal offset is computed as the position where its start date matches in the UCDP timeline. If UCDP's temporal range contracts (e.g., early years removed in a future UCDP release), data from other sources that extends beyond UCDP's range is silently dropped — the offset computation produces an out-of-bounds index and the assertion `source_end <= assembled_length` fails. Conversely, if UCDP extends, other sources are zero-filled. The dependency on UCDP as the temporal anchor is implicit in the assembly script's control flow, not declared in any ADR or config.

| Field | Value |
|-------|-------|
| ID | C-286 |
| Tier | 3 — architectural coupling; UCDP temporal range contraction would break assembly for all sources with no recovery path except reverting UCDP |
| Source | repo-assimilation (2026-06-14), Phase 3 |
| Trigger | UCDP temporal range shortened (early years removed) or a new source with a start date before UCDP's start (1989) |
| Location | `scripts/assemble_grid.py`, `docs/ADRs/047_assembly_temporal_anchor.md` |

**Resolved:** Assembly temporal alignment hardening sprint (#266, 2026-06-26). ADR-047 explicitly declares UCDP as the temporal anchor. The dependency is now documented with rules for future sources: all sources must fit within UCDP's timeline; temporal backbone extension is a manual operator decision requiring an ADR amendment. `first_valid_*_month_id` provenance fields record each source's leading edge; `load_dataset()` warns consumers about pre-coverage zero-fill.

Cross-ref: C-156 (ACLED zero-fill before 2020 — also resolved in this sprint).

---

### ~~C-290: datafactory_query has 25% module coverage — consumer API mostly untested~~ — RESOLVED 2026-06-24

The `datafactory_query` package is the primary consumer-facing interface (`load_dataset()`), yet only 1 of 4 modules (`temporal.py`) has a dedicated test file. The untested modules: `dataset.py` (the `load_dataset()` entry point and `_load_grid_from_zarr` backend), `defaults.py` (`DEFAULT_REMOTE`, `get_last_valid_month_id`), `regions.py` (`list_regions`, `load_region_pgids`). While `test_query.py` (18 tests) exercises some `dataset.py` paths via integration, it only covers the npy backend — the remote zarr code path has zero happy-path tests (see C-116 note). Consumer-facing edge cases are untested: zero-grid response, stale grid without warning, empty feature list, unknown region name. This is the layer that downstream forecasting models directly depend on.

| Field | Value |
|-------|-------|
| ID | C-290 |
| Tier | 3 — consumer-facing API; failures affect model training; currently works but unguarded against regression |
| Source | test-review (2026-06-14), Leveson perspective |
| Trigger | Developer changes `load_dataset()`, region subsetting, or zarr backend without regression tests |
| Location | `src/datafactory_query/dataset.py`, `src/datafactory_query/defaults.py`, `src/datafactory_query/regions.py` |
| Resolution | Resolved 2026-06-24 (#237). 12 tests added: RemoteConfig (4 Green, 2 Beige), PARTITIONS (4 Green), country_month (2 Green). RemoteConfig frozen enforcement, URL construction, and PARTITIONS immutability now covered. |

Cross-ref: C-116 (remote zarr no retry + zero test coverage note), C-117 (remote zarr downloads all cells).

**Update (2026-06-24, test-review v1.4.0):** RemoteConfig (`defaults.py:25`) is a CIC-governed frozen dataclass with 6 guarantees (frozen, valid scheme, valid host, non-negative port, zarr_url computation, timeout > 0) and zero test coverage. The CIC Section 10 references `tests/test_defaults.py` which does not exist. This is the most specific untested class in the query module — any change to its defaults or validation will be undetected.

---

### ~~C-291: Conservation assertions use np.nansum() — NaN exclusion weakens partition invariant~~ — RESOLVED

**Resolved 2026-06-24:** `assert_no_unexpected_nan()` added to `_conservation.py` — raises `RuntimeError` before nansum if any extensive feature column contains NaN. Called for all three partitions (all, land, excluded) inside `assert_cm_conservation()`. NaN in intensive features (SHDI, V-Dem) is still allowed. 5 tests: `test_nan_in_extensive_feature_raises`, `test_nan_in_non_extensive_feature_does_not_raise`, `test_nan_detected_in_all_partition`, `test_clean_data_passes`, `test_empty_array_passes`. Sprint epic #258, issue #260.

| Field | Value |
|-------|-------|
| ID | C-291 |
| Tier | ~~3~~ → Resolved |
| Source | repo-assimilation (2026-06-16) |
| Trigger | ~~NaN-type corruption introduced during grid-to-country-month aggregation~~ Resolved. |
| Location | `src/datafactory_adapters/_conservation.py` (`assert_no_unexpected_nan`, `assert_cm_conservation`) |

`assert_cm_conservation()` verifies the partition invariant `grid_total ≈ land_total + excluded_total` using `np.nansum()` and `np.allclose()`. The `np.nansum()` call silently excludes NaN values from all three sums. If a bug during aggregation converts valid counts to NaN (e.g., division by zero in area-weighted aggregation), the conservation check still passes because NaN is excluded from both sides of the comparison. The check verifies that the partition holds for non-NaN values, but does not verify that the NaN pattern is consistent across the partition or that NaN count hasn't increased relative to the input grid. The placement conservation at the compilation boundary (`assert_placement_conservation`) uses exact integer equality and would catch most corruption — this gap is specifically in the downstream aggregation path. Currently mitigated by: (1) compilation-level conservation catches most corruption vectors, (2) NaN is expected in the grid (SHDI 10.1% of land cells, V-Dem 9 dropped countries), so `np.nansum()` is the correct function choice. The gap is that NaN-producing bugs in the aggregation code itself would pass this check.

See also ~~C-241~~ (resolved — intensive feature warning), ~~C-249~~ (resolved — float64 regression guard). Part of causal cluster: **Count conservation**.

---

### ~~C-292: Fuvahmulah-signature cells unverified — distance discriminator proven unreliable~~ — Resolved 2026-06-19 (#211)

| Field | Value |
|-------|-------|
| ID | C-292 |
| Tier | 3 — verification gap; 3 cells classified by a discriminator proven wrong at the same distance band |
| Source | falsification audit round 3 (test_falsification_round3.py) |
| Trigger | Next GAUL release or excluded-cell reclassification exercise relies on distance discriminator output without knowing it was never revalidated after Fuvahmulah |
| Location | `reports/investigation_gaul_excluded_cells/excluded_cell_classification.json`, `tests/test_falsification_round3.py:56-85` |

Three PRIO-GRID cells (pgids 118753, 129574, 132525) are classified as `coastal_resolution_gap` based on a distance-to-nearest-polygon discriminator. Round 2 of the falsification audit proved this discriminator unreliable: Fuvahmulah (Maldives) sat at 0.33° from its nearest polygon — inside the same distance band as all 66 coastal_resolution_gap cells — yet was a genuine source defect (the correct GAUL unit was absent). The fix corrected Fuvahmulah by hand but never revalidated the other cells with a reliable method. The 3 flagged cells share Fuvahmulah's signature (island-nation or "Administrative Unit Not Available" nearest admin2) and carry no recorded per-cell verification that their correct GAUL unit actually exists in the dataset. Their classification rationale is asserted, not established.

**To resolve:** For each of pgids 118753, 129574, 132525, verify by polygon presence (not distance proxy) that the correct GAUL admin unit exists. Record the result as `unit_verified: true` or `verification_note` in the classification JSON. The failing test (`test_fuvahmulah_signature_cells_carry_recorded_unit_verification`) passes once all 3 entries carry verification.

Cross-ref: ~~C-246~~ (resolved — cell polygon map tests), ~~C-248~~ (resolved — tiebreaker bug). Part of causal cluster: **GAUL data integrity**.

---

### ~~C-296: grid_from_feature_frame has zero tests — 89-line consumer-facing adapter untested~~ — RESOLVED 2026-06-24

`grid_from_feature_frame.py` exports `feature_frame_to_grid()`, the inverse of `grid_to_feature_frame()`. It reconstructs a [T, H, W, F] grid from a FeatureFrame using pgids lookup. The module has 89 lines, a single public function, and zero test coverage — no test file references it. A regression here silently produces wrong grid reconstructions for any consumer using the round-trip path. The forward path (`grid_to_feature_frame`) has 4 Green tests + 6 Beige tests + 2 Red tests in `test_adapters.py`, but the inverse has none.

| Field | Value |
|-------|-------|
| ID | C-296 |
| Tier | 3 — consumer-facing adapter; shape mismatch would likely raise (not silent), but value-mapping errors would silently corrupt |
| Source | test-review v1.4.0 (2026-06-24), Feathers perspective |
| Trigger | Developer modifies inverse adapter or consumer calls `feature_frame_to_grid()` without regression coverage |
| Location | `src/datafactory_adapters/grid_from_feature_frame.py` |
| Resolution | Resolved 2026-06-24 (#236). 8 standalone tests added: 3 Green (reconstruction, dtype, shape), 3 Beige (unmapped pgids, skipped unit_ids, single row), 2 Red (NaN propagation, duplicate pgid last-write-wins). |

Cross-ref: C-290 (query module coverage gap — same consumer-facing theme).

---

### ~~C-297: Assembly has zero Red team tests — partial-flag footgun unguarded~~ — RESOLVED 2026-06-24

`test_assemble.py` has 33 tests across 9 classes but zero Red team tests (0% ADR-005 compliance). Assembly is the most critical integration point — it combines all sources into the final grid. The most dangerous untested scenario: running `assemble_grid.py` with a subset of source flags (e.g., omitting `--vdem-grid`) silently produces a grid with fewer features (42 instead of 79) that passes all shape checks. This footgun is documented in `docs/guides/server_operations.md:142-145` but no test catches it. Other untested adversarial scenarios: misaligned temporal ranges from different sources, corrupted provenance.json during skip-if-unchanged, and concurrent assembly + export.

| Field | Value |
|-------|-------|
| ID | C-297 |
| Tier | 3 — operator error produces silently incomplete grid; documented but unguarded; downstream feature-count check would catch for aware consumers |
| Source | test-review v1.4.0 (2026-06-24), Nygard + Leveson perspectives |
| Trigger | Operator runs `assemble_grid.py` with subset of source flags, producing a grid with fewer features than expected |
| Location | `scripts/assemble_grid.py`, `tests/test_assemble.py` |
| Resolution | Resolved 2026-06-24 (#235). 8 Red/Beige tests added: partial-sources fewer features, NaN propagation, feature-names length, correct offset, corrupted provenance (Red); missing files, start outside timeline, extends beyond timeline (Beige). |

Cross-ref: C-146 (assembly in script — testability), C-287 (channel order positional — assembly fragility), C-280 (skip.py corrupted provenance.json untested).

### ~~C-298: Integration guide missing tabular non-event source path~~ — RESOLVED 2026-06-24

| Field | Value |
|-------|-------|
| ID | C-298 |
| Tier | 4 — documentation drift, single-developer scope, no correctness impact |
| Source | WDI readiness falsification audit (2026-06-24) |
| Trigger | Developer follows the integration guide for a tabular non-event source (WDI) and cannot find the correct layer path pattern |
| Location | `docs/guides/data_source_integration_guide.md` lines 20–25 (layer path table) |
| Resolution | Resolved 2026-06-24. Layer path table updated with 4th path type (Tabular, non-event: V-Dem, SHDI, WDI). Intro updated to reflect 8 source integrations. Dimension naming corrected from `[T, H, W, F]` to `[T, H, W, C]`. |

Layer path table lists 3 path types (Event data, Raster data, Static data) but V-Dem and SHDI added a 4th type: tabular, non-event sources that skip consolidation and go Harvest → Viewpoint → Compilation → Assembly. A WDI developer following the guide would not find their pattern type in the table.

Cross-ref: C-164 (cross-layer WET debt).

---

### C-301: Conservation no-op for direct callers without `feature_agg_types` — ADR-040 regression

Before epic #290 (ADR-048), `_EXTENSIVE_PREFIXES = ("ged_", "acled_")` provided a built-in default for `_extensive_indices()`, so conservation checking always ran — even for callers that didn't explicitly opt in. After the epic deleted `_EXTENSIVE_PREFIXES` and replaced it with declared `feature_agg_types`, calling `_extensive_indices(feature_names, None)` returns `[]`, making `assert_cm_conservation()` a complete no-op. The production path through `load_dataset()` passes `feature_agg_types` from provenance, so the invariant holds there. But any direct caller of `grid_to_country_month()` without `feature_agg_types` silently loses all conservation checking — NaN corruption and aggregation bugs would go undetected.

| Field | Value |
|-------|-------|
| ID | C-301 |
| Tier | 3 — structural regression in safety invariant (ADR-040); direct callers silently lose conservation; currently no direct callers outside `load_dataset()`, but the API accepts `None` without warning |
| Source | Falsification audit, epic #290 (2026-06-28), probe P6 |
| Trigger | New consumer calls `grid_to_country_month()` directly without passing `feature_agg_types` — conservation checking silently disabled, NaN or aggregation bugs go undetected |
| Location | `src/datafactory_adapters/_conservation.py:_extensive_indices` (returns `[]` when `feature_agg_types=None`), `src/datafactory_adapters/grid_to_country_month.py` (passes `None` through to conservation) |

Cross-ref: ~~C-241~~ (resolved — intensive feature gap, same function, different invariant), ~~C-291~~ (resolved — NaN pre-check in conservation), ADR-040, ADR-048.

---

### C-339: A pasted heredoc destroyed the pipeline log — the command was assistant-authored

**Source:** Incident during the C-330 logrotate fix, 2026-08-03.

**Trigger:** **Before giving a human any command to paste.** If it spans more than one line, it is unsafe: terminals join wrapped lines, and the joined form is often still valid shell. Use one command per line, or open an editor.

**Location:** operator procedure, not code. Consequence at `/home/views-deploy/views-datafactory/logs/refresh.log`.

**What happened.** Fixing C-330 required rewriting `/etc/logrotate.d/views-datafactory`. I gave the operator a `sudo tee ... <<'EOF'` heredoc to paste. Their terminal joined the first two lines, so the shell saw:

```
sudo tee /etc/logrotate.d/views-datafactory > /dev/null <<'EOF' /home/views-deploy/views-datafactory/logs/refresh.log {
```

`tee` writes to **every** file it is given. Running as root it therefore wrote the config text into the logrotate file, into `refresh.log`, and into a file literally named `{`. The log went from **528 KB to 150 bytes**.

**Unrecoverable.** There was no backup and no rotated copy — because the rotation this work was fixing had never run. The fix for the missing rotation destroyed the thing the rotation would have preserved.

**What was lost:** four months of pipeline run output — start/finish lines, per-source counts, recorded errors. **Not lost:** the provenance ledgers under `data/`, the status page, healthchecks.io ping history, git history. Nothing reads `refresh.log`; the pipeline appends to it. The loss is diagnostic history, not function or data. It also destroyed the last copy of the leaked GDL token, revoked 2026-08-01 and worthless.

**Why this is Tier 3 and not Tier 4.** The consequence here was mild. The mechanism was not: a root-privileged command whose failure mode is *writing to an unintended path*, handed to someone to paste blind. The same slip against a data directory, a config under `/etc`, or a zarr store is a different day. The register should carry the mechanism, not the luck.

**Three failures, in order:**

1. **Format.** Single-line commands had been used with this operator all session, precisely because pasting was already causing trouble. Switching to a heredoc for the one root-privileged write was the error.
2. **No dry run.** The command wrote first. It could have printed to stdout for inspection, then been re-run with `| sudo tee` once the content was confirmed.
3. **No backup of the target.** The command backed up the *config* it was replacing and not the *log* it could reach. The backup protected the thing I was thinking about.

**Standing rule adopted:** commands given to a human to paste are one line. If content is multi-line, use an editor (`sudo nano <file>`) and describe the edit — which is what actually worked afterwards.

Cross-ref: ~~C-330~~ (the work being done when this happened), ~~C-323~~/~~C-324~~ (the log's contents mattered because of what had leaked into it). No GitHub issue: the fix is a rule, not a change.

---

### C-340: Auto-merge fails silently, in two different ways

**Source:** v1.11.0 release close-out (2026-08-03/04). Both observed; neither raised an error.

**Trigger:** **Before arming auto-merge with a non-default merge method** — read `auto_merge.merge_method` back rather than trusting the command. **Before pushing any follow-up commit to a PR branch** — check `merged` first, or put the work on a new branch.

**Location:** operational procedure. Affects every PR in this repo, since all of them are auto-merge armed.

**Mechanism 1 — the method silently does not change.** During v1.10.0 a `development` → `main` PR was armed `squash`, then re-armed with `gh pr merge --auto --merge`. The command printed nothing and left `squash` in place. Caught only by reading `auto_merge.merge_method` back and seeing it still said `squash`. A squash onto `main` rewrites the release SHAs and permanently breaks the ancestry the back-merge exists to maintain — the damage would not have been noticed until a later release diffed against a base that never existed. Worked around with the GraphQL `disablePullRequestAutoMerge` / `enablePullRequestAutoMerge` pair, which does change it.

**Mechanism 2 — pushing to an already-merged branch orphans the work.** #416 merged the moment CI went green. A follow-up commit was then pushed to that branch, which by then had no open PR. Two pieces of work — the C-320 addendum and the post-mortem's fourth finding — were simply not on `development`. `git push` reported success. The only signal was `commits=1` on a PR that had been pushed to twice.

**Why Tier 3.** No data or model-output impact, and both are recoverable — mechanism 2 by cherry-pick, mechanism 1 by re-arming before the merge lands. Not Tier 4, because auto-merge is armed on every PR here so both are live on every change, and mechanism 1's damage to `main` would be permanent rather than recoverable.

**The shared property, which is the reason this is registered at all:** both fail *green*. `git push` succeeds; `gh pr merge` exits 0. Neither has a failure mode that announces itself, so neither can be caught by anything except deliberately reading state back. That is the same class as C-330 (a nightly no-op reporting success) and C-337 (a lockfile frozen with no error).

Cross-ref: ~~C-320~~ (auto-merge silently degrading to a plain merge when branch protection was absent — same family, different mechanism, resolved), C-339 (the other silent-failure incident of this session). Part of work package: **Operational safety**.

---

### C-359: A short ACLED harvest is recorded as a success — `n_events` is written to the ledger and never read

**Source:** Surfaced while planning the ACLED cursor migration, 2026-10-10 (#487). Found by asking
what would detect a botched migration, not by any guard or audit.

**Trigger:** **Before the next change to how any harvester terminates a fetch** — pagination,
retry, or cache logic. That is when a shortfall becomes likely and when nothing would notice. Also
fires if ACLED's envelope ever starts reporting `total_count`, which would make ADR-027's existing
rule applicable and this entry largely redundant (see C-153).

**Update 2026-10-20 (#510): that condition is satisfied, and this entry is now waiting on a fix
rather than on a provider.** ACLED reports `total_count` when `with_total=true` is sent — measured,
constant across a full walk, equal to events collected. The clause above was written as a
hypothetical about ACLED changing; it was in fact a parameter we had never sent (see C-153's
2026-10-20 amendment). Once #510 sends it, `n_events` has something to be checked against and this
entry largely closes. **It does not close on its own** — the ledger-write-never-read gap is this
entry's actual subject, and a total that arrives in the envelope is only useful if something
compares the two.

**Location:** `_fetch_single_year()` and `fetch_acled()` in
`src/datafactory_harvester/sources/acled.py`; `last_digest_for_version()` in
`src/datafactory_provenance/digests_and_ledgers.py`; `compare_snapshots()` in
`src/datafactory_harvester/event_validation.py`. The same gap exists in every other harvester.

**What is written, and what is read.** `_fetch_single_year()` records `n_events`, `min_date`,
`max_date` and `content_digest` into the ingestion ledger on every run. **Nothing reads `n_events`
back.** Confirmed by grep across `src/` and `scripts/`: `last_digest_for_version()` reads only
`version`, `outcome` and `content_digest`; `report_ledger()` reads `outcome` and `timestamp` for the
freshness SLO; `check_health.py` checks ledger freshness and the zarr digest match. The harvest
scripts print per-snapshot row counts and compare them to nothing.

`compare_snapshots()` *does* compute `n_removed`, and it is **discarded** — it survives only as an
unthresholded warning string folded into the ledger `warnings` list, and only when a snapshot
already exists on disk.

**What is caught:** a *zero*-event year. `validate_events()` returns `valid=False` with
`errors=["No events to validate."]` for an empty list, so the year gets a `failed` ledger entry and
raises.

**What is not caught: any non-zero shortfall.** `validate_events()` checks required-field presence,
types and per-event values, with no minimum-count and no expected-count parameter. ACLED's three
`validate_dgp_assumptions()` checks are per-event. No aggregate check exists anywhere on the path.

**The worst case is the current year**, which is deliberately re-fetched every run because ACLED
publishes biweekly. A truncated current-year harvest emits a `"N events removed"` warning with no
threshold and no raise, archives the good snapshot, overwrites it with the short one, and records
`outcome: "success"` with the new short digest. On the following run `_year_is_cached()` finds the
short snapshot digest-consistent with the short ledger entry — **the truncation is now the cached
truth.**

**Tier 3, not 2.** Silent and reaching delivered data, which argues for 2. Held at 3 because the
failure requires a provider-side or code-side truncation to occur first — it is a *detectability*
gap rather than an active corruption — and because the single most likely trigger (the cursor
migration) now has its termination logic pinned by eight mutation-tested cases. Re-tier to 2 if a
shortfall is ever observed in practice.

**This is not hypothetical, and ADR-027 is the proof.** That ADR exists because `page_size=50000`
made the UCDP API silently return 335,918 of 384,918 events while the harvest reported success —
it validated schema and provenance but never counted
(`reports/post_mortems/2026-04-25_stale_zarr_store.md`). The residue of that incident is still a
**manual** check: `server_operations.md` records the expected ACLED count (384,918) as a number an
operator is meant to read off stdout and compare by eye.

**Deliberately not fixed in #487.** A fix touches shared provenance code every source reads, and
changing a harvest's failure behaviour in the same release that changes how it paginates would
confound the two. #487 owns the narrower guarantee — the pagination loop cannot silently truncate —
and says so explicitly rather than leaving the narrowing implicit. The open design questions (what
tolerance, given legitimate retroactive corrections; raise or warn; per-source or shared) are in
**#488**.

Cross-ref: C-153 (no server-declared total — the reason ADR-027's rule cannot simply be applied),
C-72 (429 not distinguished from 500). ADR-027, ADR-011, ADR-032. GitHub: #487, #488.

---

### C-373: The serving monitor watches the status page, not a data object

**Source:** Peer-session decision issue #621, 2026-11-21 — filed from a claim this repository's session made and then found to be false.

**Trigger:** **Before citing the Better Stack monitor as evidence that a consumer can fetch data**, and whenever a release changes what is served or where it is written. The first step is not code: it is a look at the vendor dashboard to confirm the monitor still exists.

**Location:** Better Stack monitor on `http://204.168.219.108/status.html` (vendor-side, no repository artifact); `docs/guides/monitoring.md`; ADR-051 (2026-08-03 amendment); ADR-038 (why the page is unauthenticated).

~~C-335~~ was the unbounded failure: Caddy stops serving while the host stays up, the pipeline still succeeds, still pings, and nothing notices. It was resolved on 2026-08-03 by an external Better Stack check of `status.html` every three minutes with e-mail alerting, verified live rather than assumed. That resolution is real and this entry does not reopen it.

**What it does not cover.** `status.html` is deliberately unauthenticated so that no credential goes to the vendor. The consequence is that the monitored object is not the delivered object. Three failures leave the page green and every consumer empty:

- a permissions change on the data directory, so Caddy serves the page and 403s the data;
- a route or `basicauth` change on the authenticated prefix;
- an export that writes a file the server cannot read, or writes it to the wrong path.

Each is a deploy-time mistake, which is exactly when this kind of thing happens.

**The second half, which is the register's own cluster rule applied to the remedy.** The monitor lives in a third-party account. Its existence in this repository is a sentence dated 2026-08-03 and a setup note in `monitoring.md`. If the check is deleted, paused, or the free tier changes, no test fails and no document changes — *absence of an error is not evidence of success*, and the mechanism that closed C-335 has the same blind spot C-335 had. This is not hypothetical scepticism: the claim that no serving monitor existed at all was stated to the operator and to a peer session on 2026-11-21 from ADR-018's body, and the correction took reading ADR-051's amendment. A reader of this repository could not tell either way.

**Tier 3, not 2.** The broad failure modes — host death, Caddy down, network path broken — are covered, with minutes of notice. What remains is a narrower class with a real but bounded consequence: consumers receive nothing while every signal is green, and the operator finds out when someone tells him. Not Tier 4, because that is the *"actively reports healthy while broken"* shape, which this register treats as worse than no signal.

**Smallest change that would close it** (not proposed here; #621 owns the decision): point the existing availability check at a small served object behind the same authentication a consumer uses, or add a second check that does, and record the monitor's identity somewhere in the repository so its disappearance is visible. The second half costs one line in `monitoring.md` and is worth more than the first.

Cross-ref: ~~C-335~~ (the entry this is the uncovered remainder of), C-338 (the freshness half, which lives in a GitHub workflow), C-336 (quoting a document's body past its amendment — how this was found), C-131, C-317, C-343. Cluster: *mechanisms that fail green*. ADR-051, ADR-038, ADR-018. GitHub: #621.

---

## Tier 4 — Accept or Defer

### C-374: Source parity is one instance of drift detection, with nothing to generalise from yet

**Source:** Operator, 2026-11-22, on choosing option (A) for ~~C-372~~ — *"this should be marked as a subset or an instance of a greater phenomenon that we might want to generalise or abstract later… let's be mindful that this is a case of something."*

**Trigger:** **When a second data source gets its own source-comparison check.** At that point write it alongside `verify_source_parity.py` and record what the two actually share. Not before.

**Location:** `scripts/verify_source_parity.py`; `tests/test_source_parity.py`; `scripts/refresh_pipeline.sh` step 14; ADR-040 amendment 2026-11-22 §3.

**Tier 4, not 3.** Nothing is wrong, nothing is at risk, and no correctness or reliability property depends on this. It is a note about a decision that will be owed later, filed so that the moment to make it is recognised rather than missed. The register is the only artifact here that survives both context compaction and a six-month gap, which is why it is here and not in a comment.

### The class

`verify_source_parity.py` answers one question — *does our published UCDP aggregate equal UCDP's published aggregate?* — and the general shape is **drift detection**: compare what we publish against an external reference and signal when the two separate.

That shape plausibly applies to every other source in this repository: ACLED, V-Dem, SHDI, GHS-POP, GHS-BUILT-S. It also plausibly applies more than once to UCDP, against references other than the annual release.

### Why nothing is being built

**One implementation is evidence of one case, not of a pattern.** Three concrete reasons the eventual abstraction is not yet knowable:

- **The reference is not the same kind of object.** UCDP publishes a pinned annual release we can hold in our own store. ACLED has no annual release to pin — it is a continuously-revised API, which is ADR-027's subject and C-359's. V-Dem publishes a yearly dataset with a different revision discipline again. GHS-POP and GHS-BUILT-S are raster releases with no event counts at all.
- **"Equal" is not the same relation.** For UCDP's settled years the right assertion is exact equality, because apportionment conserves `best` exactly. For a continuously-revised source it cannot be, and choosing the band is the entire difficulty — the existing harvest guard's dual threshold is loose by inheritance for a 416,968-row release, which is C-371.
- **The survivorship replication differs per source.** This check had to reproduce the viewpoint's version-selection rule to compare anything, and got it wrong on the first run. Each source's rule is different, so the part that looks shared is the part most likely to diverge.

Similar shape is not true duplication: these would answer to different sources, change at different rates, and drift apart. Unifying them is far harder to undo than never joining them.

### What to do when the trigger fires

Write the second one **next to** the first, deliberately duplicated, and record in this entry what the two genuinely share and what they do not. The third instance is the moment to ask whether an abstraction is owed — not the second.

What would make this a Tier 3 rather than a Tier 4: three or more of these existing, each with its own copy of a survivorship rule, so that a change to the viewpoint's version selection would have to be made in three places and nothing would say so.

Cross-ref: ~~C-372~~ (the gap this closed, and the decision this defers), C-371 (not subsumed — a short harvest and a non-existent release look alike from here), C-359 and C-153 (the ACLED counterparts, where the reference is not pinnable), ADR-040 (amendment 2026-11-22 §3 is the normative statement that no component is introduced yet), ADR-017 (the two-vintage duplication that bit the first run). GitHub: #628.

---

### C-375: The redirect guard on the data server credential protects the metadata read and not the data read

**Source:** Operator question on where the credential invariant should be declared (2026-11-24), which turned into a measurement rather than a documentation answer.

**Trigger:** **Before publishing a credential-handling recipe for consumers to implement, and before citing "the client holds this property" as a reason to keep a client wheel.** Both were about to happen: the argument appears in five consumer notices written on 2026-11-24. Also fires on any `aiohttp` or `fsspec` upgrade, since the behaviour measured below is version-dependent.

**Location:** `_resolve_storage_options()` in `backends_zarr.py` — the leaking path. `get_last_valid_month_id()` in `defaults.py` — the protected path. `tests/test_query.py`, `test_basic_auth_is_added_as_an_unredirected_header` — the guard that covers only the protected path. ADR-026 §Implementation, which names one netrc implementation.

**Tier 3, not 2 and not 4.** Not Tier 2: no structural fragility and no failure under realistic change — reads work, values are unaffected, and the exposure requires our own server to issue a redirect. Not Tier 4: a security property that is declared in an ADR, guarded by a test, and *false on the path every data read uses* is more than a code-quality observation. The escalating factor is that the falseness was invisible: the guard passes, the ADR reads as satisfied, and nothing connects the two paths.

### Measured, 2026-11-24

Two local servers, dummy credentials, this repository's pinned `aiohttp 3.13.5` and `fsspec 2024.12.0`. Server A issues a 302 to server B, which differs in both hostname and port. Four runs:

| Configuration | Credential to our server | Credential to the other host |
|---|---|---|
| `client_kwargs={"auth": BasicAuth(...)}` — what the code does today | sent | **forwarded** |
| `auth=BasicAuth(...)` outside `client_kwargs` | sent | not sent |

Confirmed through the real plumbing, not only raw `aiohttp`: `fsspec.filesystem("http", client_kwargs=...)` builds the session, and `fs.open()` across the redirect handed the credential over. `aiohttp` 3.13.5 drops a per-request credential on redirect and forwards a session-level one.

So the candidate fix is to move `auth` out of `client_kwargs`, and it is measured to keep authentication working on the first hop. One line.

### Update 2026-12-01 — the measurement above was then described as missing

ADR-054 §5, accepted 2026-12-01, says of `_resolve_storage_options` that its redirect behaviour "is unverified here (#645)". It is not unverified: the table above is the measurement, and #645 carries it in a comment dated 2026-11-24. Several issue comments written on 2026-11-30 and 2026-12-01 repeat "unverified". The error is an understatement — the property is not unknown, it is known to be false on the data path — and it does not change ADR-054's conclusion, which the measured leak supports more strongly than an unknown would. It is the failure this register's own guidance names: an entry quoted without reading what had been added to it.

To correct: a dated amendment to ADR-054 stating the measurement, and corrections on the issues that say "unverified".

### Why this is the third axis of the same credential, not a new credential problem

C-318 separates the auth **transport** (cleartext on bare-IP HTTP) from C-97's auth **model** (shared basic auth). This is the auth **propagation** axis, and it is the first of the three with a measured defect rather than an accepted trade-off.

Its severity is bounded by C-318's own reasoning: that entry records the password as guarding *"ACLED redistribution courtesy, not confidentiality"*, already base64 over plaintext on every chunk request, to six accounts, accepted at Tier 4 since 2026-07-27. A credential already transmitted in the clear gains little additional exposure from being forwarded, and the forwarding requires our own Caddy to redirect, which it does not do.

### The consequence that is not about security

On 2026-11-24 five GitHub notices (#753, #618, #342, #6, #644) argued that a thin client should perhaps be kept *because four consumer repositories inherit this property for free*. That argument is false as written: they inherit it on one metadata read and not on the data path. The notices need correcting, and the design question in #619 and ADR-054 must be re-answered without that argument.

### What would close this

1. Move `auth` out of `client_kwargs`.
2. A guard that fails if the credential is forwarded, written as the two-server probe rather than a mock — C-370's lesson is that a guard written against a defect inherits the defect's blind spot, and a mock of `aiohttp` would assert our model of `aiohttp` rather than its behaviour.
3. A dated amendment to **ADR-026** stating the invariant once: a resolved credential must not leave the host it was resolved for. ADR-026 today declares where credentials live and who resolves them, and is silent on this.

Ousterhout's chapter on pulling complexity downwards is the reason the invariant belongs in one place rather than in a recipe four repositories implement — a decision pushed to every caller is *"a decision that the module developer was too lazy to make"*. His chapter on defining errors out of existence is the reason the better end state is a data path carrying no shared secret at all, which is a licensing question about ACLED redistribution rather than an engineering one.

Cross-ref: C-318 (transport axis; this entry is the propagation axis), ~~C-97~~ (model axis, demoted), C-370 (guards that inherit the defect's blind spot), C-320 (a signal that looks like assurance and is not), C-336 (the ADR naming one implementation of two), ADR-026, ADR-011, ADR-038. GitHub: #645, #388, #619, #643, #644, #646 (three sprint-era guards that can no longer pass, found while running the enclosing set for this entry — one of them has been silently reading the wrong number).

---

### C-376: A consumer cannot tell which store build it read, and the fingerprint they chose instead cannot see a change

**Source:** Reported by the views-models session, 2026-11-24, after three model runs were found to span two store builds; store-build dates and the fix's tag date then verified against git and the served store.

**Trigger:** **Fired.** Eighteen model runs underlying a paper were produced across two different datasets. It fires again on every consumer run until the store carries a build identity and a consumer asserts it.

**Location:** The served store's `.zattrs` (carries `source_digest` and `export_timestamp`; carries no pipeline version and no deploy tag); `provenance.json` on the served store, which returns 404; `export_zarr.py`, which writes the attribute set.

**Tier 2.** Not Tier 1: nothing here corrupts our data, and at no point were our published numbers wrong in the way the consumer feared — the 2026-11-22 build is correct against UCDP release 26.1 in all nine measured cells. The defect is that one correct dataset was silently substituted for another correct dataset, and no consumer could detect it. That is structural fragility with a realized instance, which is Tier 2. It is not Tier 3 because the consequence landed on published research rather than on cost of change.

### What happened

Three model runs, on 2026-11-13, 2026-11-17 and 2026-11-24, produced an eighteen-model comparison set. The first two read a store built before the annual-release supersession fix existed — that fix was merged 2026-11-19 and tagged v1.19.0 on 2026-11-20, so no store built on either earlier date could contain it. The third read the 2026-11-22 build, which does. The set therefore mixes pre-fix and post-fix data, and the movement between them is 321 events and 4,939 deaths across 24 years, with a documented single-cell example of 2,205 deaths falling to 752.

### Why nothing detected it

Two mechanisms, both worth recording because each looks like diligence.

**The consumer recorded our library version as data provenance.** Their manifests carry `views-datafactory 1.18.1`. The values are compiled by the pipeline and not by the query client, so that string says nothing about the data. Measured on 2026-11-24: the three consumer-facing packages are byte-identical between v1.18.1 and v1.20.0, so the version could not have moved even in principle.

**The consumer asserted a one-cell fingerprint.** PRIO-grid cell 148759, month 504, `ged_sb_best` == 240, checked at the start of every run. It passed identically on all three dates, including across a rebuild that demonstrably changed values. One cell out of roughly 24.9 million cell-months cannot see 4,939 deaths spread over 45 country-years, and month 504 is 2021-12, outside the years that moved most.

### What exists already and what is missing

`source_digest` is a content digest of the whole assembled grid, written by `export_zarr.py` from `compute_file_digest()` over `grid.npy`, and it is already in the served attributes. Any change to a served value changes it. A consumer recording that one string would have caught this with no work on our side.

What is missing is the code version that produced a build: `source_digest` says the content changed, not which pipeline wrote it. `last_valid_month_id` is not a substitute — it is the data extent, currently 563, and two builds covering the same months share it.

### Update 2026-12-01 — the stamped identity reached one metadata copy and not the other

The build identity was stamped onto the served store on 2026-11-30 with `stamp_build_identity.py`. Measured on 2026-12-01: `.zattrs` carries 21 keys including the seven `build_*` fields; `.zmetadata`, the combined copy `xr.open_zarr` reads, carries 14 and none of them. So a consumer fetching `.zattrs` directly can name the build, and one using the standard reading library still cannot.

The cause is that the stamp writes `.zattrs` and never updates `.zmetadata`. A real export writes its attributes before consolidation, so the two copies agree — measured on the synthetic pipeline, 21 keys in each. The gap therefore heals on the first export that actually runs (see C-377 for the case where it does not).

A guard now exists for the export: `test_consolidated_metadata_agrees_with_the_store` compares every metadata file on disk with its copy in `.zmetadata` (#675). **It does not cover the stamp script**, which no test runs and which can still make the two copies disagree. The script is deleted by #682 after the first export under the new release; until then it should not be run.

### Update 2026-12-04 — the export writes the identity, and the stamp is gone

Checked over HTTP on 2026-12-02, after the first export under v1.22.0: `.zmetadata` carries all seven `build_*` fields, with `build_tag` v1.22.0 and `build_identity_source` "export". So a consumer using xarray can now name the build. The stamp script and `stamped_build_identity` were deleted on 2026-12-04 (#682, PR #710), so the two copies can no longer be made to disagree by it.

Our half of "What would close this" is done. The entry stays open because the other half, a consumer recording `build_commit` or `source_digest` with its results, is theirs (#753). Two weaknesses remain in the identity itself: `build_tree_dirty` is null on a clean tree (#709), and an export that follows a skipped assembly labels older numbers with the newer release (#711). The published identity values are untested (#712).

### What would close this

The pipeline version and deploy tag added to the served attributes (#620, epic #632), and at least one consumer asserting `source_digest` in place of a single-cell fingerprint. The second half is theirs, and is recorded in #753.

Cross-ref: ~~C-372~~ (the defect whose fix moved the numbers), C-373 (the serving monitor watches the page, not a data object), C-355 (a boundary inferred rather than declared), C-320 (a signal that looks like assurance), ADR-050, ADR-021. GitHub: #620, #632, #533, #609, #753, #643, #644.

---

### C-378: UCDP activity weights count each event once per surviving row, not once

**Source:** `/code-review max` on PR #687 (story 3 of epic #673), 2026-12-01. Its reviewers died on a usage limit before writing up; the experiments and their printed results survived in the session's scratch area and were extracted afterwards. The mechanism was then confirmed by reading `build_ucdp_v1`, and the local store's duplicate release was measured directly.

**Trigger:** Fires on every monthly build that uses `activity_weighted` temporal distribution or `proportional` spatial distribution; the production profile `kgi_kti_activity` uses both. **Becomes acute** if production's consolidated store is found to hold a release twice, as the local copy does.

**Location:** `build_ucdp_v1` in `datafactory_viewpoint/builders/ucdp_v1.py`, which calls `build_temporal_weight_map(table)` and `build_spatial_weight_map(table, ...)` before survivorship; the two builders in `temporal_weights.py` and `spatial_weights.py`, whose pools filter on precision only. GitHub: #688.

**Tier 2, not 1 and not 3.** Not Tier 1: totals are conserved, every precisely dated and located event is placed exactly as before, and the size on production is unmeasured — the 12,119 below is from a June local copy. Not Tier 3: published deaths move between months and cells with no error, no warning and no invariant able to see it, and the doubling is uneven across years, so it does not cancel out of the weights. If production holds a release twice, revisit toward Tier 1.

### Measured on the local copy only

Local `data/consolidated/ucdp_store.parquet`, June 2026, annual 25.1. Not production, which holds 26.1.

| | |
|---|---|
| rows given to the weight builders | 885,075 for 416,049 events |
| temporal pool | 569,774 rows for 267,267 events; fatalities 4,211,750 summed over rows against 2,066,043 counted once (×2.04) |
| rows per event by year of `date_start` | 2.0 in 2015 · 2.46 in 2021 · 2.71 in 2024 · 1.49 in 2026 |
| production profile, as built vs. one pool row per event | output totals equal; 1,110 event-months differ across 324 events; 12,119 deaths in a different month |
| annual 25.1 in the store | 769,836 rows for 384,918 ids, from two `_ingested_at` values — the whole release twice |

A three-event case reproduces the mechanism without real data: a summary event split 50/50 becomes 33/67 when one neighbouring event gains a candidate row that loses survivorship. The losing row never reaches the output and still moves the numbers.

### Why nothing caught it

Conservation (ADR-040) checks totals, and totals hold. The docstring of `build_temporal_weight_map` says the table is "after stale-version filtering so that the indicator reflects the same events the viewpoint will emit" — the events, yes, but not one row per event, and nothing asserts the difference.

### What would close this

First, the three numbers for production's store (rows, distinct ids, distinct `_ingested_at` per release), read-only on the host. Then the weight pools built from one row per event. A fix moves where deaths land and is a figure change: sized on the published store and announced to consumers, as with #595.

Cross-ref: C-376 and story 3 of epic #673 (#676), whose declared UCDP versions are exact only once this is fixed — a release whose rows all lose survivorship can still shift placement; ~~C-372~~ (the annual-supersession defect, the last figure change of this kind). GitHub: #688, #687, #676.

---

### C-379: The served country-month table is far below some countries' full totals, and has no rows for 53 country codes

**Source:** `/code-review` on PR #697 (story 8 of epic #673), 2026-12-01, which flagged ADR-055's "under 1%" as a world share; then measured per country on the served store over HTTP.

**Trigger:** A consumer or outside reader takes a row of `reference/country_month.csv` as a country's total: compares it with ucdp.uu.se or acleddata.com, or reports a per-country ACLED or population figure from it.

**Location:** `write_country_month` (now `sum_unit_tables`, #725) in `scripts/export_reference_data.py`, called with the `land_gaul` cells; the served `region_land_gaul.csv`. GitHub: #699 (which cells to count — held open), #698 (why `land` leaves the 53 codes out).

**Tier 3, not 2.** The table equals what `land` and `land_gaul` requests already return, so no model's input changes; the gap is stated in the served `index.json` and in ADR-055's amendment; for UCDP, the forecast target, it is at most 3%. It is above Tier 4 because the number is wrong for its natural reading with no error signal, and some countries lose almost all of a feature.

**Measured on 2026-12-01 (2025 data):** 53 of 255 codes have no `land_gaul` cell, among them Puerto Rico (about 3.3 M people, 276 ACLED events), Réunion, Guadeloupe, Mayotte, French Polynesia and New Caledonia. Share of ACLED events outside `land_gaul`: Greenland 100%, Martinique 94%, Viet Nam 93%, French Guiana 93%. Population: 14 countries lose over 5%, 8 over 20%.

**What would close this:** #698 explains or fixes the `land` region, and #699 is decided after use: keep, switch definition, or add a second file. A switch after consumers adopt the file should add a file, not change this one.


### Update 2026-12-07: the cause is removed in code, effective on the next run

Story 3 of epic #720 (#723, PR #737) and ADR-057 make the table's cell set a declared setting, `region_definitions/regions.toml`, with value `gaul_coded`: every cell GAUL gives a country. The 53 codes with no `land_gaul` cell gain rows, and partly cut countries gain their coded cells outside PRIO-GRID land (measured on the served store on 2026-12-07: 30,836 such cells, 9.6 M people, mostly Antarctica 25,444 and Greenland 3,036). The cause was PRIO-GRID's CShapes-based land, not GAUL (#668).

The entry stays open until a release carrying #723 is deployed and a run publishes the new table (#730), then closes with that run's evidence. Remaining divergence from the sources' own country totals is a different question: our country comes from coordinates, not from the source's country field (#592).

Cross-ref: C-301 (the same function's conservation check). GitHub: #699, #698, #679.

---

### ~~C-377: The export's skip path looks at the grid, not at what the store says about itself~~ — RESOLVED

**Resolved 2026-12-01** by story 4 of epic #673 (#671, PR #690). When the digests say "skip", the export now also compares the store's `.zmetadata` with what the running release would write (`why_store_metadata_is_stale`). It re-exports on a missing required name, a damaged metadata file, a published name the release would not write, or any value known before the grid is read that differs. The export and the check build those values with one function (`attrs_known_before_the_grid`), so a field added to one cannot be missed by the other. Assembly's half was closed by #676. Tested end to end on the synthetic pipeline, including the shape of the served store on 2026-12-01 (build identity in `.zattrs` only). Cost, accepted: a store whose metadata is stale is re-exported in full, about five hours on the production grid, once after each release that changes a published field.


**Source:** `/code-review max` on PR #685 (story 2 of epic #673), 2026-12-01. Reproduced by the reviewer on a scratch copy; the skip path's single comparison was then read in `check_export_skip`.

**Trigger:** The first release that changes what `export_zarr.py` writes to the store's attributes or coordinates is deployed (#682), and a run executes whose grid digest equals the served store's. The scheduled monthly run is unlikely to be that run — a new month of data changes the grid, which is an estimate and not a measurement. A re-run shortly after deploying the new tag is exactly that run.

**Location:** `check_export_skip` in `datafactory_provenance/skip.py`; the `--skip-if-unchanged` call in `refresh_pipeline.sh`; ADR-041, which documents `--force` for this case and records that the pipeline never sets it.

**Tier 3, not 2 and not 4.** Not Tier 2: no published value is wrong, and `check_health.py` fails on an export older than 168 hours, so a store cannot stay stale for long without a signal. Not Tier 4: the run reports PASS while the served store lacks fields the release was cut to publish, and epic #673's completion check (#682, step 4) would be run against a store the new code never wrote.

### What happens

The skip path reads `source_digest` from the existing store's `.zattrs`, compares it with the assembled grid's digest, and on a match prints `SKIP: export digest matches assembly output` and `PASS` and returns 0. Nothing else about the store is examined. A store whose attributes lack every field a later release declares is "unchanged" by that test.

Reproduced: a store whose consolidated root attributes lack the seven `build_*` keys, with an unchanged grid digest, is skipped, and still has 14 root keys afterwards.

### Why it matters now

Stories 3 to 5 of epic #673 add attributes and a coordinate and change no grid value. They are metadata-only by construction. The declared list introduced in #675 is enforced when the export *writes*; it is not consulted when the export *skips*.

### Update 2026-12-01 — the assembly half is closed

Story 3 (#676, PR #687) made each carried viewpoint declaration's digest an input to assembly's `--skip-if-unchanged`, so a changed declaration over byte-identical grids now rebuilds the assembled provenance instead of keeping the old one. Tested end to end. **The export's skip still compares the grid digest only**, and story 4 (#671) is still where that is decided.

### What would close this

The skip path treats a store that lacks a declared attribute, or carries a different contract version, as changed. Story 4 (#671) is where the declared set first grows, and is where this is decided.

Cross-ref: ~~C-262~~ and ~~C-259~~ (earlier defects of the same skip logic, both resolved under ADR-041), C-376 (the fields this would keep from the served store), C-320 (a signal that looks like assurance and is not). GitHub: #675, #671, #682, #673.

---

### C-146: Assembly logic lives in script, not importable package — [DEFER]

| Field | Value |
|-------|-------|
| ID | C-146 |
| Tier | 4 (recalibrated from 3 during strategic curation 2026-05-28) |
| Source | repo-assimilation (2026-04-30) |
| Trigger | When assembly orchestration needs refactoring, or a second assembly path is needed (e.g., different feature sets for different consumers) |
| Location | `scripts/assemble_grid.py` (~350 LOC procedural, not in any `src/datafactory_*` package) |

Every other layer exposes its core logic as an importable function: `consolidate_ucdp()`, `build_ucdp_v1()`, `compile_grid()`, `load_dataset()`. Assembly is the exception — its spatial join, static feature broadcast, and admin boundary merge logic lives entirely in `assemble_grid.py`'s `main()`. `test_assemble.py` tests sub-components (spatial join helper, GID lookup) but cannot import and test the orchestration function directly. Extracting an `assemble_grid()` function into `datafactory_compilation` or a new `datafactory_assembly` package would make the logic importable and directly testable.

**Note (2026-05-24, repo-assimilation v1.2.20):** At 4 sources / 831 lines, the script grows linearly per source (~100-150 lines per source for loading, slicing, and stacking). At source #8-10, `assemble_grid.py` will exceed 1,200 lines of procedural code with no importable interface. The linear growth compounds the testability concern: each new source adds code paths that cannot be unit-tested in isolation.

**Note (2026-05-24, tech-debt-cleanup investigation):** The linear growth mechanism is now identified: lines 240-441 contain 3 source load-validate-align blocks (ACLED 59 lines, GHS-POP 66 lines, GHS-BUILT-S 77 lines = 202 lines total) that are **structurally identical** with only variable-name substitution. Each block: load grid.npy + feature_names.json + time_steps.npy → assert existence → assert_grid_shape → find temporal offset → validate bounds → print diagnostics. A parameterized `_load_source_grid(name, grid_dir, time_steps)` function (~40 lines) would replace all 3 blocks and handle the 5th source without new code. Extraction is safe (no memory or behavioral change — same np.load with mmap_mode="r"), but the function must remain in the script until C-146's testability concern is also addressed (extraction to importable package).

See also C-29 (no end-to-end integration test), C-164 (cross-layer WET debt).

### ~~C-121: Phase 6.4 (SSH IP restriction) is documented but unexecuted~~ — DEMOTED
Phase 6.4 of `hetzner_deployment_guide.md` documents SSH IP restriction via Hetzner Cloud Firewall or ufw, but has never been executed end-to-end. C-87 surfaced the same pattern: Phase 6.3 was documented in March but only executed today (2026-04-10), revealing a missing `passwd` step that locked the new user out of `sudo`. The fix took 30 minutes; the bug was in the documentation since v1.0. **Lesson: untested documentation is broken documentation.** Phase 6.4 should be audited and ideally dry-run before the first real execution. **Trigger: before executing Phase 6.4 (which itself is blocked on PRIO IT CIDRs).** Resolution: walk through Phase 6.4 line-by-line, verify each command, add missing edge cases, then execute on the server.
**Source:** Lessons from C-87 incident, 2026-04-10

### ~~C-37: `date_prec=5` semantics hardcoded~~ — Resolved 2026-06-19 (#212, DGP validation fail-loud on unknown date_prec)
`temporal_distribution.py:22` defines `_SUMMARY_DATE_PREC = 5`. If UCDP changes `date_prec` semantics, temporal distribution silently produces wrong results. No UCDP documentation exists for `date_prec` values. **Trigger: UCDP publishes a codebook or changes observed empirically.**
**Source:** Repo assimilation

### ~~C-36: UCDP API contract has no schema versioning~~ — Resolved 2026-06-19 (#209, ADR-046 documents fail-loud + fingerprint defense)
API envelope format and 13 `REQUIRED_FIELDS` are hardcoded in `ucdp_annual.py:43-72,176-190`. No schema version negotiation. Fail-loud catches field removals; field additions are harmless (silently preserved). Kleppmann (Ch.4 pp.131-136) notes that service providers often cannot control client upgrades, making forward compatibility essential — our fail-loud on missing fields is the correct strategy, but we have no mechanism to detect silent semantic changes in existing fields. **Trigger: UCDP announces API v2 or breaking change.**
**Source:** Repo assimilation. DDIA Ch.4 pp.112, 131-136.

### ~~C-45: No Parquet schema evolution strategy~~ — Resolved 2026-06-19 (#209, ADR-046 documents promote_options + fingerprint approach)
`pa.concat_tables(promote_options="default")` in `ucdp.py:439-441` silently adds columns when UCDP adds fields. Removed fields leave nulls in new records. No schema registry. Kleppmann (Ch.4 pp.112-127) treats schema evolution as essential for long-lived data: backward compatibility (new code reads old data) and forward compatibility (old code reads new data) must both be maintained. Our `promote_options="default"` handles column additions (backward compat) but not removals or renames. Ch.4 p.125 recommends a schema versioning database; Ch.4 p.131 notes archival storage should re-encode using the latest schema. **Trigger: UCDP removes a field or renames a column.**
**Source:** Kleppmann (expert review 6). DDIA Ch.4 pp.112-127, 131.
**Update (2026-06-10):** Test review found UCDP consolidation has no schema drift test and no corrupted Parquet test — ACLED has both (`test_acled_consolidation.py::TestSchemaEvolution`, `TestCorruptedParquet`). This is a specific instance of C-45: when UCDP does change schema, no test detects the regression. Location: `src/datafactory_consolidation/ucdp.py`, missing test in `tests/test_consolidation.py`.

### ~~C-46: No ledger write idempotency~~ — DEMOTED

Demoted to tech-debt backlog 2026-08-04 (`/review-rr strategic`). Mechanical (idempotency guard on one writer), single-file scope, never fired in ~4 months; ledger corruption would be loud, not silent. Re-register if the trigger becomes concrete.

`append_ledger_entry()` has no dedup key. Process crash after append but before caller return causes duplicate on retry. Ledger readers tolerate duplicates. Kleppmann (Ch.12 pp.516-518) argues exactly-once semantics require idempotence via operation identifiers — each write carries a unique ID; consumers deduplicate on read. Ch.7 p.231 warns that retrying a successful-but-unacknowledged write without dedup causes silent duplication. Recommended approach: add an `operation_id` field (e.g., content digest of the entry) to each ledger record. **Trigger: Before monitoring dashboard or external audit tool reads provenance JSONL directly (trigger rewritten during review-rr 2026-06-19).**
**Source:** Kleppmann (expert review 6). DDIA Ch.7 p.231, Ch.12 pp.516-518.

### C-29: No end-to-end integration test — [DEFER]
Partially addressed by `test_integration.py` (100 events, realistic pipeline). Full-scale end-to-end with all 9 sources untested. **Trigger: Before WDI integration (10th source) or multi-target deployment (trigger rewritten during review-rr 2026-06-19).**
**Note (2026-04-04):** Trigger condition met — server in production at 204.168.219.108. Accepted at v1.0 scope: integration test covers the critical harvest→compile path, `verify_remote.py` validates the deployed output (10/10 checks). Reassess before V-Dem.
**Update (2026-04-26):** Test review identified specific gap: no harvest→consolidation integration test. `test_integration.py` tests the full pipeline but with synthetic events. No test verifies that actual UCDP Parquet output (column names, types, date format) is consumed correctly by `consolidate_ucdp()`. The stale-zarr incident showed that harvester changes (page_size, assertion thresholds) can produce subtly different output that breaks downstream.
**Update (2026-05-05):** ACLED compilation test review identified same gap for ACLED pipeline: no integration test connecting harvest→consolidate→viewpoint→compile. No test verifies viewpoint→compilation Parquet schema compatibility (that viewpoint output columns match what `compile_grid` expects via `date_field`, `lat_field`, `lon_field`, and filter fields). ACLED pipeline has the same structural risk as UCDP.
**Update (2026-06-10):** Test review found pipeline consistency tests (`test_pipeline_consistency.py`) are all green-only and consumer-gated. No beige/red tests verify boundary conditions at layer transitions (e.g., empty viewpoint output → compiler, malformed viewpoint Parquet → compiler). These gaps compound the existing e2e gap.
**Source:** Repo assimilation, Feathers, Test review 2026-04-26, ACLED compilation test review 2026-05-05, test-review 2026-06-10

### ~~C-70: No circuit breaker for UCDP API~~ — MERGED INTO C-360 (2026-11-21)

**Merged by `/review-rr strategic` 2026-11-21.** C-360's own text asked for this decision: *"Same family as C-70 — decide whether the two merge rather than both staying deferred."* Both entries say the same thing at different scopes: nothing bounds how long this pipeline will keep talking to an unhealthy UCDP. C-70 framed it as a missing circuit breaker, C-360 as a missing wait budget; one remedy closes both. Original text below, unedited.

~~[DEFER]~~
After `max_retries` exhaustion, harvest fails immediately. If UCDP API is down for hours, every harvest attempt exhausts retries. No "open circuit" to fail fast on known-dead endpoints. Kleppmann (Ch.7 p.231) warns that retrying overload "will make the problem worse, not better" and recommends exponential backoff with distinct handling for overload vs transient errors. Ch.8 pp.281-283 discusses timeout-based fault detection and network congestion amplification. **Trigger: implement before multi-operator or automated deployment.**
**Source:** Nygard (expert review #4). DDIA Ch.7 p.231, Ch.8 pp.281-283.

### ~~C-72: HTTP 429 not distinguished from 500~~ RESOLVED 2026-10-21
**Trigger fired 2026-10-21 and the deferral expired the same day.** The monthly cron aborted at 00:07 UTC, step 1/14, when ACLED returned 429 partway through a 71-request cursor walk — exactly the condition this entry predicted on 2026-04-26 and deferred as *"not observed to date"*. Resolved in #511: `request_with_retry` retries 429 on a rate-limit-scale backoff honouring `Retry-After` under a 120s ceiling, every other 4xx still fails fast, and ADR-027's "fail fast on 4xx" sentence was narrowed by inline amendment. Full entry in `archive/technical_risk_register_resolved.md`. Successor: **C-360** (no pipeline-wide budget). Original text below, unedited.

~~[DEFER]~~
Rate-limit responses get the same retry treatment as server errors. No `Retry-After` header parsing. `request_with_retry` fails fast on all 4xx (no retry), meaning a 429 rate-limit terminates the harvest immediately. Kleppmann (Ch.7 p.231) explicitly argues "it is only worth retrying after transient errors (e.g., deadlock, network interruption); after a permanent error, a retry would be pointless" and that overload errors need distinct handling. Ch.8 p.281 notes short timeouts risk declaring healthy services dead during load spikes. **Trigger: if UCDP or ACLED starts returning 429s during multi-page harvest (not observed to date). Impact is higher for ACLED because multi-page pagination can be long-running and all in-memory events are lost on failure.**
**Source:** Nygard (expert review #4). DDIA Ch.7 p.231, Ch.8 p.281. Updated: ACLED test review 2026-05-03.
**Location:** `src/datafactory_http/retry.py` (4xx fail-fast logic), `src/datafactory_harvester/sources/acled.py:fetch_paginated()`.

### ~~C-74: CompilationConfig leaks strategy vocabulary~~ DEMOTED
Demoted to tech-debt backlog 2026-06-06 (review-rr strategic curation). Naming/API ergonomics concern with no correctness impact. Single-developer project. Re-register if onboarding new developers.
**Source:** Ousterhout (expert review #4)

### ~~C-78: `_place_events` hard to test in isolation~~ DEMOTED
Demoted to tech-debt backlog 2026-06-06 (review-rr strategic curation). Test ergonomics concern; compilation tests run well under 5s. No correctness impact. Re-register if compilation tests exceed 5s.
**Source:** Feathers (expert review #4), ADR-031 compliance review (2026-05-21). Cross-ref: C-144.

### ~~C-79: Compilation/consolidation require real Parquet I/O in tests — [DEFER]~~
`compile_grid()` and `consolidate_ucdp()` always read from disk. No seam to inject mock reader. Tests create actual Parquet files. **Trigger: add `read_table_fn` parameter when test suite exceeds 30 seconds.**
**Source:** Feathers (expert review #4)

### ~~C-115: Summary detection threshold (>= vs >) is architectural~~ DEMOTED
Demoted to tech-debt backlog 2026-05-28 (review-rr strategic curation). Threshold is documented in ADR-023 and matches VIEWSER. No evidence of UCDP or VIEWSER changing this. Re-register if threshold changes.
**Source:** Parity investigation 2026-04-08, notebook archaeology (GED_loader{0,1,2}.ipynb).

### ~~C-116: No retry on remote zarr network failures~~ — DEMOTED

Demoted to tech-debt backlog 2026-08-04 (`/review-rr strategic`). Mechanical (wrap one read in the existing retry helper), never fired; a network failure here raises, it does not corrupt. Re-register if the trigger becomes concrete.

`_load_grid_from_zarr` in `dataset.py` opens a remote zarr store via xarray/fsspec/aiohttp. Transient network errors (DNS timeout, TCP reset, server restart) fail immediately — no retry, no backoff. `datafactory_http.retry.request_with_retry()` exists but is designed for `requests`-based harvester calls, not the xarray/fsspec path. For consumers, a transient failure at 2am during automated training means a full pipeline retry. **Trigger: consumer reports intermittent failures loading remote data.** Cross-ref: C-70 (circuit breaker, harvester path).
**Source:** Expert review #5 (M12 investigation), Nygard perspective, 2026-04-08.
**Update (2026-06-14, repo-assimilation):** The entire remote zarr code path has zero test coverage — `test_query.py` (18 tests) exercises only the npy backend. Not just edge cases; the happy path through `_load_grid_from_zarr` is also untested.

### ~~C-117: Remote zarr downloads all spatial cells before region filter~~ — DEMOTED

Demoted to tech-debt backlog 2026-08-04 (`/review-rr strategic`). A performance observation, not a risk — remote reads are already time/feature-subset before materialising (v1.8.0); the residual is spatial only and nobody has hit it. Re-register if the trigger becomes concrete.

`_load_grid_from_zarr` applies temporal and feature subsetting lazily (xarray isel/variable selection), but spatial subsetting (region → pgid set) happens AFTER full grid materialization in `load_dataset`. For remote stores, this means downloading all 259,200 cells even when only ~13,000 are needed (e.g., Africa). The spatial dimension is 360x720 per time step per feature — less impactful than temporal (which IS subsetted), but still ~20x more data than needed for typical region queries. xarray does not support efficient irregular spatial selection on chunked stores without rechunking. **Trigger: consumer queries a single country over a slow connection and complains about latency.**
**Source:** Expert review #5 (M12 investigation), Kleppmann perspective, 2026-04-08.

### ~~C-97: Basic auth + Caddy scalability ceiling at ~30-50 users~~ — DEMOTED

Demoted to tech-debt backlog 2026-11-21 (`/review-rr strategic`): a capacity observation, not a risk — 6 logins recorded to date against a ceiling of 30, and the failure mode is slow logins, not wrong data. Re-register when a consumer count above 20 is actually in prospect. Original text below, unedited.

Caddy's `basic_auth` stores username/bcrypt-hash pairs in a flat Caddyfile. No audit trail (who accessed what, when), no per-user rate limiting, no credential rotation, no MFA. Acceptable for a small research team (5-20 users). Breaks down at 30-50 users when credential management, audit requirements, and revocation coordination become operational burdens. Migration path: Caddy `forward-auth` directive + oauth2-proxy with institutional SSO (PRIO/Uppsala). **Trigger: before consumer count exceeds 30, or before institutional audit/compliance requirements emerge.**
**Note (2026-07-31):** the flat-file model is now actually in multi-user service — 6 logins (`views` + 5 colleagues), each individually revocable. The manual add/revoke recipe is written down (`docs/guides/server_operations.md`), which is what keeps this workable at this size; the audit-trail and rotation gaps the entry describes are unchanged. 6 of ~30.
**Source:** Falsification audit 2026-04-01 (F2). Cross-ref: C-318 (transport), ~~C-323~~ (provisioning residue).

### ~~C-135: No runtime type validation for zarr `.zattrs` values~~ DEMOTED
Demoted to tech-debt backlog 2026-05-28 (review-rr strategic curation). Only risk vector is manual server-side editing of `.zattrs`, which is unlikely. Our code writes correct types. Re-register if external consumers can write attrs.
**Source:** Tech-debt-cleanup audit (2026-04-22). Cross-ref: C-130 (zero-padding metadata).

### ~~C-136: `read_last_entries()` crashes on non-UTF8 ledger files~~ DEMOTED
Demoted to tech-debt backlog 2026-06-16 (review-rr strategic curation). Mechanical fix (add encoding guard), single-file scope, perpetual trigger, loud failure (crash, not silent corruption). Re-register if ledger files are exposed to external writers.
**Source:** Test review gap implementation (2026-04-22). Cross-ref: C-131, C-132 (operational monitoring).

### ~~C-147: No pipeline orchestrator in repository~~ — DEMOTED

Demoted to tech-debt backlog 2026-08-04 (`/review-rr strategic`). Wants a tool this project does not need at one monthly cron; carried since v1.2.x with a perpetual trigger and no incident. Re-register if the trigger becomes concrete.


| Field | Value |
|-------|-------|
| ID | C-147 |
| Tier | 4 |
| Source | repo-assimilation (2026-04-30) |
| Trigger | When a new operator runs the pipeline for the first time without reading documentation, or when a 2nd deployment target is set up |
| Location | `scripts/` directory (19 scripts, no ordering definition) |

The pipeline is executed via individual scripts called in sequence: `harvest_ucdp.py` → `consolidate_ucdp.py` → `build_viewpoint.py` → `compile_grid.py` → `assemble_grid.py` → `export_zarr.py`. No Makefile, DAG definition, or workflow file in the repository defines or enforces this order. Correct sequencing depends on operator knowledge or reading CLAUDE.md. Each script validates its inputs exist (raises `FileNotFoundError`), so running out of order produces a clear error rather than silent corruption. `check_health.py` detects staleness after the fact. The server deployment uses cron under `views-deploy` (single `refresh_pipeline.sh` script). Currently mitigated by fail-loud input validation and single-operator deployment.

See also C-131 (no cron monitoring), C-29 (no e2e integration test).

### ~~C-148: Hardcoded Hetzner server IP in `defaults.py`~~ DEMOTED
Demoted to tech-debt backlog 2026-06-16 (review-rr strategic curation). Mechanical fix (extract to env var), single-file scope, perpetual, Tier 4. Single constant, trivial to update on server migration. Re-register if multi-server deployment is planned.
**Source:** repo-assimilation (2026-04-30).

### C-154: ACLED_FEATURES config duplicated between script and tests — [DEFER]

| Field | Value |
|-------|-------|
| ID | C-154 |
| Tier | 4 |
| Source | ACLED compilation test review (2026-05-05) |
| Trigger | Developer changes an event_type filter value in `scripts/compile_acled.py` but not in the test fixture `ACLED_FEATURES` |
| Location | `scripts/compile_acled.py` (lines 97-125), `tests/test_acled_compilation.py` (lines 29-59) |

The `ACLED_FEATURES` tuple in `tests/test_acled_compilation.py` is a copy-paste of the feature configuration in `scripts/compile_acled.py`. They are not shared — the script is not importable as a module (it uses `if __name__ == "__main__"` with `sys.exit(main())`). If a developer updates a filter value (e.g., renames `"Battles"` to `"Armed clashes"` to track an ACLED codebook change) in the script but not the test, the per-type column would silently produce zeros in production while the test still passes against its own stale fixture. Tier 4 because: (a) single-developer project, (b) filter values come from ACLED's codebook which rarely changes, (c) the `test_feature_names_match_adr028` test would catch name changes but not filter value changes.

See also C-29 (no integration test), C-74 (strategy vocabulary).

### ~~C-155: No shared visual audit framework — per-source scripts are idiosyncratic~~ — DEMOTED

Demoted to tech-debt backlog 2026-08-04 (`/review-rr strategic`). A nice-to-have framework for per-source audit scripts; five sources shipped without it and none of them needed it. Re-register if the trigger becomes concrete.


| Field | Value |
|-------|-------|
| ID | C-155 |
| Tier | 4 |
| Source | ACLED grid verification (2026-05-06), GHS-BUILT-S visual audit falsification (2026-05-22) |
| Trigger | Before WDI verify script is needed, or next visual audit sprint (trigger rewritten during review-rr 2026-06-19). Previous trigger (5th source, V-Dem) resolved 2026-05-26. |
| Location | `scripts/visualize_audit.py` (UCDP), `scripts/verify_acled_grid.py` (ACLED), `scripts/verify_ghspop_grid.py` (GHS-POP), `scripts/verify_ghsbuilts_grid.py` (GHS-BUILT-S), `scripts/viz_style.py` (shared aesthetics only) |

Each data source has its own plotting/audit script with duplicated structural patterns: `PrecomputedData` dataclass, single-pass `precompute()`, `cell_to_label()`, `REGION_BOUNDS`, per-plot functions, and statistical pass/fail checks. The scripts share `viz_style.py` for aesthetic constants and helpers (`spatial_imshow`, `style_ax`, `save_plot`) but nothing for plot structure, check logic, or report generation.

**Note (2026-05-20):** Trigger condition met — GHS-POP is the third visual audit script. The three scripts share structural patterns but differ in domain-specific checks (population density vs. fatality rates vs. event counts). Accepted for now: three scripts is enough to see the abstraction clearly, but the abstraction is moderate complexity (pluggable feature specs, check definitions, report generation). Consider extraction when 4th source arrives. Cross-ref: C-164 (WET inventory).
**Note (2026-05-22):** GHS-BUILT-S added as 4th data source. Falsification audit proved total absence of visual audit capability — 5/5 probes hard-falsified. Escalated from Tier 4 DEFER to Tier 2.
**Note (2026-05-22):** C-155 remediated — `verify_ghsbuilts_grid.py` created (10 plots, 6 statistical checks), `--verify` flag added to pipeline, falsification stubs F1-F3 flipped. Full pipeline run successful with all checks PASS. Demoted back to Tier 4 DEFER — the original idiosyncrasy concern (4 bespoke scripts) remains but is not acute. Reassess at 5th source.

**Note (2026-05-24, repo-assimilation v1.2.20):** Quantified: 4 verification scripts total 2,804 lines (UCDP 1,015, GHS-POP 811, GHS-BUILT-S 978, ACLED not counted separately). ~60% structural overlap across scripts (`PrecomputedData` dataclass, `precompute()`, `cell_to_label()`, `REGION_BOUNDS`, per-plot functions, statistical pass/fail checks). At source #5, the extraction cost (~2 days) will be less than the duplication cost (~1 day per copy + ongoing maintenance).

**Note (2026-05-26, review-rr strategic):** V-Dem (5th pipeline source) added without verify script — trigger fired. V-Dem data is country-level democracy indicators (not spatial raster), so the existing raster-oriented verify framework doesn't directly apply. A V-Dem verify script would need different checks (ISO3 coverage, NaN rates, annual→monthly step-function verification). Cross-ref: C-204 (V-Dem has zero falsification files).

**Note (2026-05-26, review-rr strategic curation):** V-Dem verify script created (`scripts/verify_vdem_grid.py`, 15 plots), resolving the "5th source, no verify script" trigger. Underlying concern remains: 5 bespoke verify scripts (UCDP 1,015 lines, GHS-POP 811 lines, GHS-BUILT-S 978 lines, ACLED ~600 lines, V-Dem ~1,770 lines = ~5,174 lines total) with ~60% structural overlap. Trigger updated to 6th source (WDI).

See also C-44 (harvest pipeline template — same WET-before-DRY decision), C-154 (ACLED feature config duplication), C-164 (cross-layer WET inventory), C-195 (falsification test accumulation).

### ~~C-181: UCDP candidate/dot9 discovery probes API even when all versions cached~~ — DEMOTED

Demoted to tech-debt backlog 2026-06-24 (review-rr strategic curation). Optimization, single-file scope, no correctness impact, UCDP has not rate-limited. Re-register if UCDP rate-limits or blocks IP.

| Field | Value |
|-------|-------|
| ID | C-181 |
| Tier | 4 |
| Source | Expert code review of harvest caching (2026-05-21) |
| Trigger | UCDP rate-limits or blocks IP after repeated full-range discovery probes on every pipeline run |
| Location | `src/datafactory_harvester/sources/ucdp_candidate.py:146-200` (`discover_versions`), `src/datafactory_harvester/sources/ucdp_dot9.py:132-182` (`discover_dot9_versions`) |

Both candidate and dot9 harvesters probe the UCDP API month-by-month from `start_year`/`start_month` until a version returns no data. With data from Jan 2018 onward, this is 98+ API calls per harvest run — even when every version is already cached locally. The probes are small (pagesize=1) but still hit the API on every run. The caching check happens _after_ discovery: `_fetch_version` skips download for cached versions, but `discover_versions` always probes the full range. A discovery cache (persist known versions to disk, only probe beyond the last known month) would reduce 98+ calls to 1-3. Tier 4 because: (a) UCDP has not rate-limited us, (b) each probe is tiny, (c) the cost is latency (~2 min) not correctness.

Cross-ref: D-26 (discovery probing cost vs cache staleness), C-44 (harvest pipeline template).

### ~~C-185: GHS-POP epoch caching has no digest comparison~~ — DEMOTED

Demoted to tech-debt backlog 2026-06-24 (review-rr strategic curation). Hypothetical risk — JRC releases are immutable by convention. Re-downloading 450 MB ZIP for comparison is impractical. Re-register if JRC changes release practice.

| Field | Value |
|-------|-------|
| ID | C-185 |
| Tier | 4 |
| Source | Expert code review of harvest caching (2026-05-21) |
| Trigger | JRC silently updates a GeoTIFF epoch at the same URL without changing the filename |
| Location | `src/datafactory_harvester/sources/ghspop.py:140-164` (`_fetch_epoch` cache check) |

GHS-POP uses single-tier caching: file exists + ledger has digest → skip. Unlike UCDP candidate/dot9, there is no post-fetch digest comparison that would detect if the remote file changed. This is architecturally appropriate for GHS-POP because JRC releases are immutable (a new epoch gets a new URL, not a replacement file). However, if JRC ever silently replaces a file, the harvester would not detect it. Tier 4 because: (a) JRC releases are versioned and immutable by convention, (b) the risk is hypothetical, (c) a digest comparison would require re-downloading a 450 MB ZIP to compare.

Cross-ref: C-184 (ACLED same weakness), D-27 (two-tier vs single-tier cache), C-44 (harvest pipeline template).

### ~~C-109: Advisory file locks (fcntl) don't work across NFS~~ DEMOTED
Demoted to tech-debt backlog 2026-05-28 (review-rr strategic curation). NFS migration is hypothetical; server uses local NVMe SSD. Re-register if multi-server deployment is planned.
**Source:** Repo assimilation 2026-04-04 (Phase 5, invariant 10). DDIA Ch.7 pp.234-236, Ch.8 pp.301-303.

### ~~C-159: ACLED snapshot archiving and revision comparison paths untested~~ DEMOTED
Demoted to tech-debt backlog 2026-06-06 (review-rr strategic curation). Integration wiring gap only — both `compare_snapshots` and `archive_snapshot` are tested in their own modules. Re-register if archiving logic is implicated in a data integrity incident.
**Source:** ACLED test review (2026-05-07). Cross-ref: C-164 (harvest pipeline template).

### ~~C-160: ACLED `fetch_paginated` string-data corruption has no guard~~ DEMOTED
Demoted to tech-debt backlog 2026-05-28 (review-rr strategic curation). Downstream `validate_events` catches this; type guard at fetch layer is defense-in-depth, not load-bearing. Re-register if validation layer is refactored.
**Source:** ACLED test review (2026-05-07). Cross-ref: C-153.

### C-173: Hetzner server memory headroom — [DEFER]

| Field | Value |
|-------|-------|
| ID | C-173 |
| Tier | 4 (recalibrated from 3 during strategic curation 2026-05-28) |
| Source | Falsification audit + 8-expert code review (2026-05-20) |
| Trigger | When WDI or next source is added and pipeline peak RSS on CPX42+swap exceeds 28 GB during full pipeline run (trigger rewritten during review-rr 2026-06-24) |
| Location | Hetzner CPX32 server configuration, `docs/guides/hetzner_deployment_guide.md` (troubleshooting section) |

**Update 2026-05-28 (review-rr strategic curation):** Server rescaled to CPX42 (16 GB RAM) + 16 GB swap = 32 GB total (confirmed during v1.2.22 deployment). V-Dem compilation (9.7 GB), assembly (35.5 GB on mmap), and zarr export all completed successfully. Tier recalibrated 3→4: the immediate risk (OOM on 8 GB) is resolved; remaining concern is architectural (R&D plan for bounded-memory compilation at `reports/rd_plan_bounded_memory_compilation.md`).

The Hetzner CPX32 (8 GB RAM) has no swap partition or swapfile. Without swap, the Linux OOM killer is the only backstop — any process that exceeds available RAM is killed immediately (exit code 137) with no chance to degrade gracefully. The GHS-POP viewpoint loads a 6.88 GiB GeoTIFF array, leaving ~600 MB headroom for Python, tifffile buffers, and OS services. A 2 GB swapfile would convert hard kills into degraded performance. Swap setup documented in deployment guide troubleshooting section (v1.2.18). Cross-ref: C-165 (original OOM), C-170 (list accumulation OOM), C-88 (server hardening).

### ~~C-184~~ — Resolved 2026-06-02. See archive.

### ~~C-189: GHS-BUILT-S test coverage parity gap — 19% of combined other sources~~ RESOLVED

Resolved 2026-06-26 (#284). 74 new tests added across all three GHS-BUILT-S test files. Parity metrics now meet ≥70% threshold on all 3 dimensions: functions 177 vs 239 (74%), assertions 287 vs 410 (70%), Red classes 10 vs 10 (100%). `xfail strict=True` markers replaced with `assert ours >= int(theirs * 0.7)` thresholds in `test_falsification_ghsbuilts_coverage_parity.py`. F4 (falsification file count) and F5 (viewpoint line parity) also pass.

| Field | Value |
|-------|-------|
| ID | C-189 |
| Tier | 4 (recalibrated from 3 during strategic curation 2026-05-28) |
| Source | Falsification audit — coverage parity (2026-05-22) |
| Trigger | Before GHS-BUILT-S viewpoint or compilation refactor, or next red-test sprint (trigger rewritten during review-rr 2026-06-19) |
| Location | `tests/test_ghsbuilts_harvester.py`, `tests/test_ghsbuilts_viewpoint.py`, `tests/test_ghsbuilts_compilation.py`; parity stubs in `tests/test_falsification_ghsbuilts_coverage_parity.py` |

Cross-ref: C-164 (WET-before-DRY raster code duplication), C-180 (no falsification tests for non-GHS-POP compilation/viewpoint paths).

### ~~C-177: `_aggregate_to_prio_grid` holds source + copy simultaneously (ADR-031 P3) — [DEFER]~~

| Field | Value |
|-------|-------|
| ID | C-177 |
| Tier | 4 |
| Source | ADR-031 compliance review (2026-05-21) |
| Trigger | When `_aggregate_to_prio_grid` is re-activated for a new data source or the function is called outside the builder's strip-based path |
| Location | `src/datafactory_viewpoint/builders/ghspop_v1.py:263` (`clean = data.copy()`) |

`_aggregate_to_prio_grid` creates a full copy of the input array (`clean = data.copy()`) to replace nodata with 0.0. For a 43200x86400 float32 array (~14 GiB), this doubles peak memory — a direct ADR-031 P3 violation ("never hold source and copy simultaneously at scale"). The function is no longer called from `build_ghspop_v1` (v1.2.18 switched to unconditional `_aggregate_with_alignment`), but it is retained because 7 tests exercise it directly. A docstring warning has been added (v1.2.18). If the function is ever re-activated, it must be rewritten to use in-place nodata replacement.

Tier recalibrated from 3 to 4 during review-rr (2026-05-24). Dead function, single developer, docstring warning. D-25 tracks the design question.

Cross-ref: C-170 (GHS-POP list accumulation OOM, resolved), C-173 (no swap on Hetzner).

### ~~C-179: Consolidation dedup uses `.to_pylist()` + Python set (ADR-031 P1)~~ — DEMOTED

Demoted to tech-debt backlog 2026-06-24 (review-rr strategic curation). Mechanical fix (PyArrow `pc.is_in()`), single-file scope, perpetual trigger, data volume 60x below threshold. Re-register if any consolidation path exceeds 5M rows.

| Field | Value |
|-------|-------|
| ID | C-179 |
| Tier | 4 |
| Source | ADR-031 compliance review (2026-05-21) |
| Trigger | When consolidated store exceeds ~5M rows on an 8 GB machine |
| Location | `src/datafactory_consolidation/consolidators/ucdp.py:451-458`, `src/datafactory_consolidation/consolidators/acled.py:283-291` |

Both UCDP and ACLED consolidators extract 4 columns via `.to_pylist()` and build Python sets for deduplication. At ~2.3M UCDP rows this is ~260 MB (manageable). The pattern is a P1 violation (columnar Arrow → row-oriented Python objects). PyArrow's `pc.is_in()` + `pc.filter()` would accomplish dedup without materialization. Deferred: current data volume fits comfortably, and consolidation runs infrequently.

Cross-ref: C-145 (viewpoint full store load), C-144 (compilation to_pydict).

### C-180: No falsification tests for non-GHS-POP compilation/viewpoint paths — [DEFER]

| Field | Value |
|-------|-------|
| ID | C-180 |
| Tier | 4 |
| Source | ADR-031 compliance review (2026-05-21) |
| Trigger | **Before changing allocation or memory behaviour in the UCDP or ACLED compilation path** (rewritten review-rr 2026-06-19; summary row aligned to this wording 2026-11-21, where it still read as the symptom "memory regression introduced in UCDP or ACLED path") |
| Location | `tests/test_falsification_ghspop_memory.py` (GHS-POP only; no equivalent for UCDP/ACLED) |

The GHS-POP memory falsification tests (`test_falsification_ghspop_memory.py`) use AST analysis to verify structural memory safety properties (e.g., `del` targets, no `.to_pylist()`, maxworkers=1). No equivalent tests exist for UCDP viewpoint (`ucdp_v1.py`), ACLED viewpoint (`acled_v1.py`), or grid compilation (`grid_compilation.py`). Memory regressions in those paths would not be caught by the falsification framework. Deferred: the GHS-POP path is the only one that currently operates near the memory ceiling.

Cross-ref: C-144 (grid_compilation to_pydict), C-145 (viewpoint full store load), C-178 (compute_content_digest).

### D-23: ADR-031 P1 — strict columnar purity vs pragmatic materialization

Martin/Hickey favor strict P1 compliance: every `.to_pylist()` and dict-of-lists accumulation is a violation regardless of data volume. Beck/Feathers counter that fixing low-volume paths (UCDP at ~2.3M rows, ACLED at ~800K) adds complexity without preventing any real failure — the 8 GB constraint only binds on GHS-POP (~60M cells). **Resolution: fix GHS-POP and compilation paths (where it matters), defer UCDP/ACLED (where data volume is 60x smaller). Re-evaluate when any non-GHS-POP path exceeds 5M rows.**

**Source:** ADR-031 compliance review (2026-05-21). Cross-ref: C-144, C-145, C-179.


### D-26: Discovery probing cost vs cache staleness (UCDP candidate/dot9)

Nygard argues the 98+ discovery probes per run are a reliability risk: if UCDP starts rate-limiting, the pipeline fails before any useful work. A discovery cache (persist known versions, probe only the frontier) reduces API calls from 98+ to 1-3. Kleppmann counters that a discovery cache introduces a staleness window: if UCDP retracts a version or changes the available set, the cache would serve stale metadata. Beck notes the current approach "works fine" and the optimization should wait for evidence of rate-limiting. **No resolution yet — monitor for rate-limiting before investing in a discovery cache.**

**2026-11-21 update (`/review-rr strategic`) — the evidence Beck asked for arrived, and it points the other way.** Beck's position was that the discovery probe *"works fine"* and the optimisation should wait for evidence of rate-limiting. The 2026-11-21 incident (#606) produced evidence of a different kind: the probe is not merely a cost, it is **the only act that establishes we are still looking at UCDP at all**, and it currently leaves no record. All 70 candidate and 105 `.9` versions came back cached, the probe did its job, and the pipeline then failed its own freshness check because nothing wrote that down. That reframes the disagreement: a discovery cache that probes only the frontier would make this worse, not better, unless it records the probe. #606's fix — write a ledger entry on the all-cached path — settles the trade-off in substance by making the probe's cost buy something. **Close this disagreement when #606 lands.**

**Source:** Expert code review of harvest caching (2026-05-21). Cross-ref: ~~C-181~~ (discovery probing, demoted 2026-06-24), the **fails-red** cluster, GitHub #606.

### ~~D-29: Shapefile harvester retrofit depth — full outcome compliance vs organic~~ — RESOLVED

Nygard and Martin argue for full outcome-vocabulary compliance now (add try/except, record `"failed"` entries, use `"outcome": "success"/"unchanged"`). Feathers and Beck argue the current code works correctly via backward compat and the retrofit should happen organically when the shapefile harvester is next touched. Hickey notes `"changed": True/False` is accidental complexity but not dangerous. **Trigger: when shapefile harvester is next touched for a bug fix, or when a future source requires shapefile-like ingestion.**

**Resolution (2026-06-24, review-rr strategic curation):** Resolved organically. C-186 added outcome vocabulary to the shapefile harvester (2026-05-31) — `"outcome": "success"/"unchanged"/"failed"` and ADR-032 updated. The Feathers/Beck position (organic retrofit on next touch) was vindicated. Full compliance achieved without a dedicated retrofit sprint.

**Source:** Expert code review of provenance/shapefile (2026-05-21). Cross-ref: ~~C-186~~ (resolved — shapefile outcome vocabulary added), C-44 (harvest pipeline template).

### ~~C-195: 37 falsification test files accumulated without curation (3,129 lines)~~ DEMOTED

| Field | Value |
|-------|-------|
| ID | C-195 |
| Tier | 4 |
| Source | repo-assimilation v1.2.20 (2026-05-24) |
| Trigger | Next audit round adds files, or total exceeds 45 — consolidation then reduces navigation cost (trigger rewritten during review-rr 2026-05-26) |
| Location | `tests/test_falsification_*.py` (37 files, 3,129 lines, 129 test functions) |

Falsification audits produce `test_falsification_*.py` files containing failing test stubs that flip green after fixes. Over 10+ audit rounds (GHS-POP memory, coverage parity, visual audit, merge-readiness ×2, deployment ×2, plus earlier UCDP/ACLED audits), 37 files have accumulated. Many test stubs target concerns that are now resolved (C-190, C-191, C-193, C-194) — their stubs pass but serve no ongoing purpose beyond documentation that the fix exists. The test files are not consolidated by concern or source: `test_falsification_ghsbuilts_coverage_parity.py`, `test_falsification_ghsbuilts_merge_ready.py`, `test_falsification_ghsbuilts_deploy_v2.py` all test overlapping aspects of GHS-BUILT-S readiness. Curation options: (a) archive resolved stubs into a `tests/archive/` directory, (b) consolidate per-source stubs into one file per source, (c) tag resolved stubs with `@pytest.mark.resolved` and skip in CI. Tier 4 because: (a) all tests pass, (b) no correctness impact, (c) single-developer scope, (d) the accumulation is a navigation and maintenance burden, not a risk.

**Note (2026-05-26, review-rr strategic):** V-Dem added 0 falsification files (opposite extreme from GHS-BUILT-S at 12 files). The prediction "5th source adds 5-8 files" was wrong — C-204 tracks the V-Dem gap separately. File count remains at 37.

Cross-ref: C-189 (GHS-BUILT-S coverage parity gap), C-180 (no falsification for non-GHS-POP paths), C-164 (WET-before-DRY broader inventory), C-204 (V-Dem zero falsification files).

**Demoted to tech-debt backlog 2026-06-19** (review-rr strategic curation). No correctness impact, single-developer scope, navigation burden only. Re-register if test count exceeds 50 or onboarding new developers.

### ~~C-225~~, ~~C-226~~, ~~C-227~~, ~~C-228~~, ~~C-229~~ — Resolved 2026-05-29. See archive.

### C-224: No server backup — and the raw store is not rebuildable

| Field | Value |
|-------|-------|
| ID | C-224 |
| Tier | 3 |
| Source | review-rr strategic blind spot (2026-05-28); **re-tiered 4→2 by `/review-rr strategic` 2026-11-21, then 2→3 the same evening** when the measurement the 4→2 move rested on was actually taken |
| Trigger | Disk failure, accidental `rm -rf`, or Hetzner datacenter incident causes data loss |
| Location | Hetzner server `/home/views-deploy/views-datafactory/data/` (raw, consolidated, compiled, assembled) |

The Hetzner server stores all pipeline data (raw harvests, consolidated stores, compiled grids, assembled output) on a single NVMe disk with no backup, snapshot, or disaster recovery plan. Hetzner Cloud offers automated snapshots (~€0.01/GB/month) and Volumes for incremental backups.

**2026-11-21 correction — the premise that justified Tier 4 is false.** This entry said *"all data is rebuildable from source APIs (UCDP, ACLED, JRC, V-Dem), but a full rebuild from scratch takes ~8-12 hours."* That framed the risk as **time**. It is not. The 2026-11-21 harvest reported `70 versions served (35 no longer available)` for UCDP candidate: **UCDP no longer serves 35 of the candidate versions our store holds.** They cannot be re-fetched at any price. The same reasoning reaches the annual releases, where v25.1 and v26.1 disagree about which events occurred — the whole subject of #594/#595 — and that disagreement is only auditable while we hold both.

**So `data/raw/` is an archive of record, not a cache.** ADR-013 made consolidation append-only precisely so that superseded vintages survive; a disk failure would discard exactly the history that decision exists to keep, and no rebuild would recover it. Tier 2 rather than Tier 4 because the loss is **irreversible**, not slow.

**2026-11-21, same evening — the measurement was taken, and the re-tier above is wrong.**
The paragraph above read the harvest line `70 versions served (35 no longer available)` as *"we hold
35 files UCDP will not serve again"*. It does not say that. A count of the store answers it
directly: `data/raw/ucdp_candidate/` holds **70 files** spanning versions 20.0.10 to 26.0.9, and
UCDP serves **70**. There is no surplus. The 35 are versions from 2018–2020 that this repository
**never fetched**, so there is nothing irreplaceable in the candidate store and nothing that a
rebuild could not recover. `data/raw/ucdp_dot9/` holds 105 files (392 MB) and `ucdp_annual/` 2 files
(116 MB); `data/raw/` totals **9.9 GB**.

**What is actually true, and why it is Tier 3 rather than 4 or 2.** Nothing in the raw store is
known to be irreplaceable today, so the loss is not irreversible and Tier 2 is not justified. But
the original Tier 4 framing — *"a full rebuild takes 8–12 hours"* — is also too cheap: re-fetching
9.9 GB means UCDP's rate-limited API (ADR-027, the 2026-04-25 post-mortem) and an ACLED re-fetch
that requires a courtesy e-mail to Katayoun first. That is days of calendar time and an external
favour, not an overnight job. The irreplaceability argument survives only as a **future** risk:
UCDP's documented retention is "all candidate versions from January 2018 onward", so the 2018–2020
versions we never fetched are still offered, and the day that changes for versions we *do* hold is
the day this returns to Tier 2. Harvesting the 35 we never took is the cheap way to make the
question moot, and is #608's to decide.

**The lesson, not the fix.** The 4→2 re-tier was made on a sentence read from a log line rather than
on a count of the files it described, and it reached the operator through a peer session before it
was checked. Registered as C-336's fifth addendum, with three siblings from the same day.

What had **not** been checked when the re-tier was made, and has been now: whether snapshots for those 35 withdrawn versions are actually present on disk, or whether discovery is naming versions we never fetched. That measurement decides whether this is urgent or merely true.

Cross-ref: C-88 (SSH access control), ~~C-131~~ (no external monitoring), C-371 (a short harvest of a newer release now deletes the older one's rows — same underlying fact, that superseded vintages are irreplaceable).

### ~~C-230: Script layer (harvest + pipeline) has zero unit tests~~ — RESOLVED 2026-06-18

| Field | Value |
|-------|-------|
| ID | C-230 |
| Tier | 4 |
| Source | Expert code review of C-164 (2026-05-30), Feathers and Beck perspectives |
| Trigger | Harvest script or pipeline runner refactoring (Pattern #7/#8 extraction) changes exit codes, banner format, or `--skip-to` behavior with no test to catch the regression |
| Location | `scripts/harvest_*.py` (9 files, 1,185 lines), `scripts/run_*_pipeline.py` (4 files, 1,093 lines) |

The 9 harvest scripts and 4 pipeline runners have zero unit tests. The scripts are tested only via integration (running the full pipeline on a live server). There are no tests for: correct argument forwarding (`--force` → `force_refresh=True`), exit code semantics (0 on success, 1 on failure), `--skip-to` precondition checking (file existence before skipping), or banner output correctness. This is the largest untested surface in the codebase (2,278 lines, 13 files). When Pattern #8 and #7 extraction begins, characterization tests must be written FIRST to capture current behavior before refactoring. Tier 4 because: (a) scripts are thin wrappers with most logic in the tested source modules, (b) single-developer project, (c) no correctness risk from script bugs beyond operational inconvenience.

**Update (2026-06-10):** Test review confirmed assembly (`assemble_grid.py`) and export (`export_zarr.py`, `generate_consumer_data.py`) are only tested via synthetic test path (`test_content_addressed_skip.py`, `test_skip_module.py`). No unit tests exercise individual script functions (argument parsing, provenance computation, error paths). Assembly/export scripts combined are ~1,200 lines with zero function-level testing.

Cross-ref: C-164 (WET-before-DRY — patterns #7 and #8), C-180 (no falsification tests for non-GHS-POP paths), C-189 (test coverage parity gap), C-146 (assembly in script not package).

**Resolution (2026-06-18):** Harvest: 2 parametrized tests + 1 completeness test in `tests/test_harvest_scripts.py` (9 scripts, #201). Pipeline: 2 parametrized tests + 2 step tests + 1 completeness test in `tests/test_pipeline_scripts.py` (5 scripts, #202). Sprint epic #205.

### ~~C-236: Status page artifact mapping requires manual update per source~~ — RESOLVED 2026-06-18

| Field | Value |
|-------|-------|
| ID | C-236 |
| Tier | 4 |
| Source | expert-code-review (2026-06-03), Feathers + Ousterhout perspectives |
| Trigger | Next source integration (e.g., WDI) adds source to registry and pipeline but omits artifact mapping in `generate_status.py` |
| Location | `scripts/generate_status.py` (proposed — artifact path mapping dict) |

The status page will contain a hardcoded mapping from source names to artifact paths per pipeline stage. This mapping must be manually updated whenever a new source is integrated. The same pipeline-path information also exists in `docs/guides/data_source_integration_guide.md:22-25`, `refresh_pipeline.sh` (implicit in step ordering), and `test_operational_integration.py:22-28` (exclusion list). Four locations for the same information is an information leakage risk. Tier 4 because: (a) single-developer project, (b) impact is "wrong status page" not "wrong data," (c) the status page itself can derive some answers from filesystem state.

Long-term mitigation: standardize artifact output paths by convention (e.g., `data/compiled/{source_id}/grid.npy`) so the status page derives paths instead of hardcoding them. Short-term: add a test that all sources with features in the registry have an entry in the artifact mapping.

**Resolution (2026-06-18):** 3 alignment tests in `tests/test_generate_status.py::TestSourceRegistryAlignment` pin: all PIPELINE_SOURCES in status, no orphan status sources, feature counts match. Sprint epic #205, issue #203.

Cross-ref: C-164 (cross-layer WET debt), C-155 (no shared verify framework), D-33 (pipeline-path location). GitHub: #101, #102.

### ~~C-240: generate_status.py docstring specifies nonexistent /www/ path~~ RESOLVED

Resolved 2026-06-06 (commit dd69544). Docstring updated to show `--output data/status.html` matching actual deployment usage. The `/www/` path no longer appears anywhere in the codebase.

**Source:** falsification audit (2026-06-04, G1). Cross-ref: C-239 (resolved), C-238 (resolved).

### ~~C-241: No invariant for intensive feature conservation across resolution or aggregation~~ — RESOLVED

**Resolved 2026-06-24:** `UserWarning` added to `grid_to_country_month.py`. **Re-resolved 2026-06-28 (ADR-048, epic #290):** Root-cause fix — prefix inference (`_INTENSIVE_PREFIXES`) deleted and replaced with declared `feature_agg_types` from the source registry. Intensive features now raise `ValueError` (fail-loud, ADR-011) instead of emitting a suppressible warning. Static features excluded from aggregation output. All three prefix-based ADR-003 violations (`_INTENSIVE_PREFIXES`, `_EXTENSIVE_PREFIXES`, `_SOURCE_PREFIXES`) deleted. 4 tests: `test_intensive_feature_raises_when_types_declared`, `test_extensive_only_succeeds_with_types`, `test_static_features_excluded_from_output`, `test_no_types_falls_through_without_error`.

| Field | Value |
|-------|-------|
| ID | C-241 |
| Tier | ~~4~~ → Resolved |
| Source | ADR-040 scoping discussion (2026-06-05) |
| Trigger | ~~First consumer aggregates intensive features~~ Resolved. |
| Location | `src/datafactory_adapters/grid_to_country_month.py` (`_INTENSIVE_PREFIXES`, warning block) |

ADR-040 establishes count conservation (Invariant 1) and hierarchical reconciliation (Invariant 2) for extensive quantities — fatalities, event counts, population counts — where sums must balance across layers and aggregation levels. Intensive features (V-Dem democracy scores, SHDI human development index, GHS-BUILT-S built-up surface fraction) are explicitly out of scope because sums are not meaningful for these quantities. There is no ADR and no defined invariant for how intensive features should behave under aggregation (area-weighted average? population-weighted average?) or when grid resolution changes (does a 0.25° cell inherit its parent 0.5° cell's value? does it interpolate?).

Currently this is not acute: `grid_to_country_month.py` sums all features including intensive ones (line 115), which is mathematically wrong for HDI and democracy scores but harmless because no downstream consumer currently uses country-month intensive feature totals. The problem becomes acute when: (a) a model or consumer aggregates V-Dem or SHDI to country-month and interprets the sum as meaningful, or (b) grid resolution changes and intensive features must be resampled. Both scenarios require defining what "conservation" means for non-additive quantities — likely area-weighted or population-weighted averaging, which is a research decision, not an engineering one.

Cross-ref: ADR-040 (scope boundary table, "Intensive feature conservation"), ADR-024 (Invariant 6: country-level broadcast for V-Dem), ADR-035 (GHS-BUILT-S integration).

### ~~C-244: 4 CICs + ADR-025 not updated after ADR-040 acceptance~~ RESOLVED

Resolved 2026-06-06 (PR #135). All 5 documents updated: ADR-040 added to Related ADRs, conservation guarantees in Section 3, test alignment in Section 10 for grid_to_country_month.md, CompilationConfig.md, AssemblyConfig.md, GaulAdminConfig.md, and ADR-025 back-reference added.

Cross-ref: C-242 (resolved same PR), C-243 (resolved same PR), ADR-040.

### ~~C-266: Flaky `test_latest_harvest_wins` — filesystem timestamp resolution~~ — RESOLVED

| Field | Value |
|-------|-------|
| ID | C-266 |
| Tier | 4 |
| Source | tech-debt-cleanup pre-deploy (2026-06-10) |
| Trigger | Full suite run where both test Parquet files are created within the same filesystem timestamp granularity (same second) |
| Location | `tests/test_acled_consolidation.py:406` (`test_latest_harvest_wins`), `src/datafactory_consolidation/consolidators/acled.py:117` (`st_mtime` fallback) |

`test_latest_harvest_wins` creates two Parquet files sequentially and expects the second file's data to win cross-file dedup. `_get_harvest_metadata()` falls back to `stat().st_mtime` when no ledger entry exists. When both files are created within the same filesystem timestamp tick, they get identical timestamps. The dedup uses `ts > timestamps[seen[eid]]` (strict greater-than), so ties keep first-seen — the test expects the second file's `fatalities=99` but gets the first file's `fatalities=0`. Observed as intermittent failure in full suite runs (passes in isolation, passes most full runs, fails occasionally).

**Resolution (2026-06-10):** Added explicit `os.utime()` calls in the test to set distinct mtimes on the two Parquet files (1000000 and 2000000), guaranteeing the second file always has a later mtime regardless of filesystem timestamp resolution. Verified with 5 consecutive full-file test runs (100/100 pass).

Cross-ref: C-252 (ACLED cross-run dedup — same dedup code, different concern).

### ~~C-231: No compilation idempotence guard — silent recompilation with stale inputs~~ — DEMOTED

Demoted to tech-debt backlog 2026-06-24 (review-rr strategic curation). Single-operator deployment, pipeline runs steps in order, provenance provides post-hoc audit. Re-register if multi-operator deployment or automated recompilation is planned.

| Field | Value |
|-------|-------|
| ID | C-231 |
| Tier | 4 |
| Source | Expert code review of C-164 (2026-05-30), Kleppmann perspective |
| Trigger | Operator re-runs compilation after viewpoint is re-built with different parameters, producing a grid from mixed-vintage inputs without warning |
| Location | `src/datafactory_compilation/grid_compilation.py` (`compile_grid`), `src/datafactory_compilation/pregridded_compilation.py` (`compile_pregridded`), `src/datafactory_compilation/output.py` (`write_compilation_output`) |

`compile_grid()` and `compile_pregridded()` always overwrite the output directory. If run twice with different inputs (e.g., viewpoint was re-built between runs with different parameters), there is no warning that the input context changed. The provenance ledger records what happened, but nothing reads the ledger to check input consistency before writing. A pre-compilation digest check — compute digests of all input files, compare against the previous compilation's input digests in the ledger — would be cheap and would catch accidental recompilation with stale or mixed inputs. Tier 4 because: (a) single-operator deployment, (b) the pipeline script runs steps in order so mixed inputs are unlikely, (c) provenance provides post-hoc audit capability.

Cross-ref: C-223 (compilation memory — same functions, different concern), C-46 (no ledger write idempotency), C-253 (same pattern at export layer — no digest verification). Part of causal cluster: **Artifact consistency**.

### ~~C-232~~ — Resolved 2026-06-02 (PR #98, v1.2.25). See archive.

### ~~C-248: `area_majority_join` string tiebreaker crashes on mixed types~~ — RESOLVED

| Field | Value |
|-------|-------|
| ID | C-248 |
| Tier | 4 |
| Source | Pre-deployment test coverage audit (2026-06-07) |
| Resolution | 2026-06-07 (#136): type-safe tiebreaker with `isinstance` guard + `default` fallback. Regression test `test_string_field_tiebreaker_no_crash` added to `TestGenerationScriptRed`. |
| Location | `scripts/generate_area_majority_gaul.py:112-115` |

Cross-ref: C-246 (resolved — production code path tested), C-247 (dual source of truth).

### ~~C-249: Float64 CM conservation fix has no regression guard~~ — RESOLVED

**Resolved 2026-06-24:** Two regression tests added in `TestRedFloat64Regression`: (1) `test_float32_has_nonzero_partition_error` — at 500K cells with values in [10, 100], proves float32 accumulation introduces 0.6875 gap (>0.01) while float64 has zero gap. (2) `test_production_code_passes_at_scale` — verifies `assert_cm_conservation()` passes at 500K-cell production scale. The float64 path is demonstrated as providing exact partition-sum equality vs measurable float32 error. Sprint epic #258, issue #261.

| Field | Value |
|-------|-------|
| ID | C-249 |
| Tier | ~~4~~ → Resolved |
| Source | Pre-deployment test coverage audit (2026-06-07) |
| Trigger | ~~When `_conservation.py` is refactored~~ Resolved. |
| Location | `tests/test_count_conservation.py::TestRedFloat64Regression` (2 tests) |

The `dtype=np.float64` fix prevents float32 summation order divergence between `nansum(all)` and `nansum(land) + nansum(excluded)`. But the test uses 10,000 cells with values in [0,1), producing sums around 5,000 — well within float32's exact range. The `allclose(rtol=1e-6, atol=1e-4)` tolerance passes with or without the fix at this scale. Removing `dtype=np.float64` causes zero test failures. The same gap applies to the `assert_cm_conservation` wiring in `grid_to_country_month.py:99-104` — deleting the call also causes no test failure.

Cross-ref: ~~C-242~~ (resolved — the assertion this fix belongs to), ~~C-241~~ (resolved — intensive feature warning), ADR-040.

### ~~C-250: Hierarchical reconciliation not wired into any production code path~~ — Resolved 2026-06-19 (#211)

| Field | Value |
|-------|-------|
| ID | C-250 |
| Tier | 4 |
| Source | Pre-deployment behavioral change audit (2026-06-07) |
| Trigger | New GAUL release introduces hierarchy corruption (L2 unit maps to two different L1 units) and `generate_area_majority_gaul.py` processes it without checking nesting |
| Location | `src/datafactory_adapters/_reconciliation.py` (`check_nesting`, `assert_hierarchical_reconciliation`), `scripts/generate_area_majority_gaul.py` (no import of reconciliation) |

`check_nesting()` and `assert_hierarchical_reconciliation()` are tested (6 tests in `test_hierarchical_reconciliation.py`) but not called from any production script or pipeline step. The GAUL area-majority script produces L0/L1/L2 code files but never verifies that the hierarchy nests correctly. A corrupted GAUL release with inconsistent nesting would produce silently wrong CM aggregations (L0 sums != L1 sums != L2 sums). Tier 4 because: (a) GAUL releases are manually curated and stable, (b) the real-data test (`TestRealDataHierarchy`) catches this when run locally, (c) wiring is a small change when needed.

Cross-ref: C-243 (resolved — test existence), C-246 (untested production code path), ADR-040.

### ~~C-271: compute_file_digest() has zero direct tests~~ RESOLVED

Resolved 2026-06-26 (#281). 8 direct tests added to `tests/test_provenance.py`: Green (deterministic output, 16-hex length, equivalence with content digest), Beige (empty file, multi-chunk streaming via 200KB file), Red (missing file raises, directory raises, binary content determinism).

| Field | Value |
|-------|-------|
| ID | C-271 |
| Tier | 4 |
| Source | test-review (2026-06-10) |
| Trigger | Changing digest algorithm or chunk size without a regression test |
| Location | `src/datafactory_provenance/digest.py` (`compute_file_digest`) |

Cross-ref: C-267 (event_store crash-safety — same provenance layer).

### ~~C-272: TemporalConfig CIC Section 6 failure modes untested~~ — DEMOTED

`TemporalConfig` CIC documents failure modes for `month=0`, `month=13`, `start_month > end_month`. No test exercises these boundary conditions. The `__post_init__` validation in `TemporalConfig` rejects these values, but the rejection behavior is untested. Tier 4 because: (a) frozen dataclass `__post_init__` is a standard pattern unlikely to regress, (b) single-developer project, (c) the CIC itself serves as documentation.

| Field | Value |
|-------|-------|
| Trigger | Modifying TemporalConfig validation logic or adding new temporal boundary checks |
| ID | C-272 |
| Tier | 4 |
| Source | test-review (2026-06-10) |
| Location | CIC `docs/CICs/temporal_config.md` (Section 6), `src/datafactory_priogrid/temporal.py` |

### ~~C-273: snapshot_storage.py has no dedicated tests~~ — DEMOTED

**Trigger fired and honored (2026-07-15, #326/PR #332):** snapshot_storage.py was modified (atomic writes + archive subdirectory) and characterization/Red tests were written first-class in tests/test_harvester.py (crash simulation, no-clobber, subdirectory placement, round-trip). Remains demoted.

Demoted to tech-debt backlog 2026-06-24 (review-rr strategic curation). Exercised indirectly through consolidation integration tests, single-file scope, mechanical gap. Re-register if snapshot storage logic is refactored.

`snapshot_storage.py` in `datafactory_consolidation` handles snapshot file operations: empty event handling, field merging across snapshots, and archive management. No dedicated test file exists. These functions are exercised indirectly through consolidation integration tests, but edge cases — empty snapshots, field schema mismatch between snapshots, corrupt archive files — are untested.

| Field | Value |
|-------|-------|
| Trigger | When snapshot_storage.py is modified: write characterization tests before making changes (trigger rewritten during review-rr 2026-06-24) |
| ID | C-273 |
| Tier | ~~4~~ |
| Source | test-review (2026-06-10) |
| Location | `src/datafactory_consolidation/snapshot_storage.py` |

### ~~C-274: tagging.py has only 1 test — no edge cases or adversarial~~ — DEMOTED

Demoted to tech-debt backlog 2026-06-12 (review-rr strategic). No correctness impact on data pipeline; thin metadata annotation layer. Same class as already-demoted C-272/C-277/C-278. Re-register if tag-based filtering or tag-driven pipeline logic is added.

| Field | Value |
|-------|-------|
| ID | C-274 |
| Tier | ~~4~~ |
| Source | test-review (2026-06-10) |
| Location | `src/datafactory_harvester/tagging.py` |

### ~~C-275: raster_io.py has only 1 test — no error path coverage~~ — DEMOTED

Demoted to tech-debt backlog 2026-06-12 (review-rr strategic). Exercised end-to-end by GHS-POP/GHS-BUILT-S compilation tests; error paths produce loud failures (FileNotFoundError, rasterio exceptions). Re-register if a new raster source uses raster_io with different format characteristics.

| Field | Value |
|-------|-------|
| ID | C-275 |
| Tier | ~~4~~ |
| Source | test-review (2026-06-10) |
| Location | `src/datafactory_compilation/raster_io.py` |

### ~~C-276: UCDP candidate/dot9 per-version fetch failure modes untested~~ RESOLVED

Resolved 2026-06-26 (#283). 10 per-version tests added (5 candidate in `tests/test_ucdp_candidate.py`, 5 dot9 in `tests/test_ucdp_dot9.py`): Beige (not_served version returns not_served, all versions cached), Red (mixed batch outcomes with partial success/failure, validation failure does not corrupt prior success, network error on fetch_version).

| Field | Value |
|-------|-------|
| Trigger | UCDP changes version numbering scheme or per-version API endpoint format |
| ID | C-276 |
| Tier | 4 |
| Source | test-review (2026-06-10) |
| Location | `src/datafactory_harvester/sources/ucdp_candidate.py`, `src/datafactory_harvester/sources/ucdp_dot9.py` |

Cross-ref: C-181 (discovery probes even when cached), C-70 (no circuit breaker).

### ~~C-277: check_disk_space() RuntimeError path untested~~ — DEMOTED

`check_disk_space()` in `preflight.py` raises `RuntimeError` when available disk is below the threshold. No test exercises this path. Tier 4 because: (a) preflight runs before any data processing, (b) the RuntimeError produces a loud failure, (c) the check is a simple `shutil.disk_usage` comparison.

| Field | Value |
|-------|-------|
| Trigger | Modifying disk space thresholds or adding per-step space checks |
| ID | C-277 |
| Tier | 4 |
| Source | test-review (2026-06-10) |
| Location | `scripts/preflight.py` (`check_disk_space`) |

### ~~C-278: ConsolidationResult / ViewpointResult have no frozen-mutation tests~~ — DEMOTED

`ConsolidationResult` and `ViewpointResult` are frozen dataclasses that carry pipeline stage outputs. No test verifies their immutability — i.e., that attempting to assign to a field raises `FrozenInstanceError`. Tier 4 because: (a) `@dataclass(frozen=True)` is enforced by Python's dataclass machinery, (b) a regression would require removing the `frozen=True` flag, which would be visible in code review.

| Field | Value |
|-------|-------|
| Trigger | Refactoring result containers to use a different data class pattern (e.g., attrs, Pydantic) |
| ID | C-278 |
| Tier | 4 |
| Source | test-review (2026-06-10) |
| Location | `src/datafactory_consolidation/` (ConsolidationResult), `src/datafactory_viewpoint/` (ViewpointResult) |

### ~~C-279: land_mask.py has zero red (adversarial) tests~~ — DEMOTED

Demoted to tech-debt backlog 2026-06-12 (review-rr strategic). Downloaded once and cached permanently; download failures produce loud HTTP errors; minimal surface area. Re-register if Natural Earth API changes endpoint URL or response format.

| Field | Value |
|-------|-------|
| ID | C-279 |
| Tier | ~~4~~ |
| Source | test-review (2026-06-10) |
| Location | `src/datafactory_priogrid/land_mask.py` |

### ~~C-284: ACLED event_type_filter implemented but absent from ADR-028 — [DEFER]~~

`acled_v1.py` implements an `event_type_filter` capability (lines 138-151) using PyArrow `pc.is_in()` to conditionally filter events by type. The `AcledViewpointConfig` CIC lists the field (`event_type_filter: Optional[tuple[str, ...]]`), but ADR-028 does not mention filtering at all. ADR-028 characterizes the ACLED viewpoint as "no survivorship, no temporal distribution, no spatial transformation, no aggregation" — accurate, but the filtering capability is an undocumented behavior. A developer reading ADR-028 to understand what the ACLED viewpoint does would miss this capability entirely.

| Field | Value |
|-------|-------|
| ID | C-284 |
| Tier | 4 — documentation gap; no correctness risk, single-developer scope |
| Source | falsify (2026-06-13), probe P-8 |
| Trigger | Developer reads ADR-028 to understand ACLED viewpoint behavior and misses the event_type_filter capability, or adds a similar filter to another viewpoint without knowing the ACLED precedent |
| Location | `src/datafactory_viewpoint/builders/acled_v1.py:138-151`, `docs/ADRs/028_acled_consolidation_and_viewpoint.md` |

Cross-ref: C-154 (ACLED feature config duplication — same builder, different concern).

---

### ~~C-285: No process lock prevents concurrent pipeline runs — data file overwrites possible~~

`refresh_pipeline.sh` and individual `run_*_pipeline.py` scripts write grid.npy, assembled grid, and zarr stores using an atomic `.tmp` + rename pattern. Ledger writes are protected by `fcntl.flock`, but data file writes have no process-level lock. If two pipeline runs overlap (e.g., cron schedule fires while a previous run is still assembling), the atomic rename prevents file corruption but the slower run's output silently replaces the faster one's — potentially reverting a more recent assembly to an older state. The risk increases if cron intervals are shorter than pipeline duration (~7 min for full refresh).

| Field | Value |
|-------|-------|
| ID | C-285 |
| Tier | 3 — operational risk; not silent corruption (atomic writes are correct), but potential data staleness from race condition |
| Source | repo-assimilation (2026-06-14), Phase 5 |
| Trigger | Operator starts second pipeline run (cron overlap or manual re-trigger) while first is still writing grid.npy or assembled output |
| Location | `scripts/refresh_pipeline.sh`, `scripts/assemble_grid.py` (atomic rename pattern), `scripts/export_zarr.py` |

Cross-ref: C-267 (event_store.py crash-safety — same concern class, different data files), C-147 (no pipeline orchestrator).

---

### C-287: Assembly channel order is positional — hardcoded offsets fragile if feature counts change — [DEFER]

**Re-tiered 4→3 (2026-07-15, epic #322 Story 5):** WDI integration (10th source) is the next planned feature work and is exactly the trigger event; the 2026-07-13 expert review flagged this as FM-3 (silent feature misalignment is numerically plausible and model-poisoning). Must land no later than the WDI sprint alongside a named channel map.

`assemble_grid.py` concatenates features from all sources using cumulative positional offsets: UCDP occupies channels `[0:n_ucdp]`, ACLED occupies `[n_ucdp:n_ucdp+n_acled]`, and so on. If a source adds or removes a feature (e.g., ACLED adds a 9th event type), all subsequent channel offsets shift. The `feature_names.json` sidecar correctly records the actual feature order, so consumers using named feature access are safe. The risk is to the assembly script maintainer: a mismatch between the hardcoded assignment order and the feature names list would produce silent misalignment. The repetitive load-validate-align blocks (C-164 pattern #7) compound this — each source block independently computes its offset range.

| Field | Value |
|-------|-------|
| ID | C-287 |
| Tier | 3 — maintainability with a near-term trigger (WDI); consumers are protected by feature_names.json; risk is assembly-time misalignment |
| Source | repo-assimilation (2026-06-14), Phase 3 |
| Trigger | Source adds/removes a feature without updating channel offset logic in assemble_grid.py |
| Location | `scripts/assemble_grid.py` (channel assignment block — positional offsets: `n_ucdp`, `n_ucdp + n_acled`, etc.) |

**Test gap note (test-review 2026-06-14):** No test verifies that planted data values appear at the correct channel index. The synthetic pipeline test (`test_synthetic_pipeline.py`) checks that planted values exist somewhere in the grid but does not verify they are in the right feature channel. If two source arrays were swapped during assembly (e.g., GHS-POP data placed in V-Dem channels), all current tests would pass. A channel-data-name consistency test is needed.

Cross-ref: C-146 (assembly logic in script — same file, testability concern), C-164 (WET debt — repetitive load-validate-align blocks), C-288 (cross-layer schema verification gap).

---

### ~~C-299: ADR-048 §5 claims `_SOURCE_DISPLAY_NAMES` deleted but it still exists~~ — Resolved 2026-06-28

ADR-048 §5 line 62 states: "Delete `_SOURCE_DISPLAY_NAMES` — source-to-feature ownership now read from provenance `*_features` keys." However, `_SOURCE_DISPLAY_NAMES` still exists at `dataset.py:343-349`. The dict maps source keys (`"acled"`, `"ucdp"`, etc.) to human-readable names for the pre-coverage warning message. It is not a prefix-inference mechanism (it doesn't infer aggregation type from names), so its continued existence doesn't violate ADR-003. But the ADR makes a false statement about the codebase.

| Field | Value |
|-------|-------|
| ID | C-299 |
| Tier | 4 — documentation accuracy; the dict serves a display purpose, not inference; no correctness impact |
| Source | Falsification audit, epic #290 (2026-06-28), probe P2 |
| Trigger | Developer reads ADR-048 §5 and assumes `_SOURCE_DISPLAY_NAMES` was removed, then writes code that duplicates the display-name mapping |
| Location | `docs/ADRs/048_declared_feature_aggregation_types.md:62` (false claim), `src/datafactory_query/dataset.py:343-349` (`_SOURCE_DISPLAY_NAMES` still present) |

Cross-ref: ADR-048, ~~C-241~~ (resolved — intensive feature gap, same codebase area).

---

### ~~C-300: Zarr path returns empty `source_features` — pre-coverage warnings silently skipped~~

**Resolved 2026-07-15 (#325, PR #331).** export_zarr.py embeds `source_features`, `first_valid_month_ids`, and `feature_agg_types` in zarr attrs (mirroring npy sidecars); `_load_grid_from_zarr` consumes them. Pre-coverage warning verified end-to-end on a synthetic zarr store; older stores without the attrs warn explicitly. Fully live for remote consumers after the next server export.

`_load_grid_from_zarr()` returns `source_features={}` (line 223), while `_load_grid_from_npy()` reads the actual source-feature mapping from provenance `*_features` keys. When `source_features` is empty, `_warn_pre_coverage()` has no sources to check and returns immediately — zarr consumers get no warning about pre-coverage zero-padding. The npy path correctly warns. This is a pre-existing parity gap widened by the epic: before, `_SOURCE_PREFIXES` provided a fallback for both paths; now the npy path reads from provenance but the zarr path has no equivalent metadata.

| Field | Value |
|-------|-------|
| ID | C-300 |
| Tier | 4 — informational warning gap; data is correct, consumers may misinterpret zero-padding; zarr is a secondary path |
| Source | Falsification audit, epic #290 (2026-06-28), probe P4 |
| Trigger | Consumer loads data via zarr backend and misinterprets zero-padding in pre-coverage months as observed data |
| Location | `src/datafactory_query/dataset.py:223` (`_load_grid_from_zarr` returns `source_features={}`) |

Cross-ref: C-116 (remote zarr no retry), C-117 (remote zarr downloads all cells). Part of work package: **Query layer resilience**.

---

### ~~C-302: Inline prefix check in excluded-cell warning — 4th ADR-003 pattern survived epic~~

**Resolved 2026-07-15 (#325, PR #331).** Excluded-cell warning now uses declared-extensive membership (`feature_agg_types`, ADR-048); regression test covers a novel-prefix WDI-like feature; falsification stub in test_falsification_adr003_round2.py un-xfailed. CIC grid_to_country_month.md §5 updated. `grep 'startswith(("ged_' src/` returns nothing — ADR-003 name-inference sweep complete.

`grid_to_country_month.py:90-93` uses `f.startswith(("ged_", "acled_"))` to identify event features for the excluded-cell diagnostic warning. This is functionally the same class as the deleted `_EXTENSIVE_PREFIXES` — inferring feature type from name prefix instead of reading declared `feature_agg_types`. The epic deleted three named prefix constants but this inline check survived because it wasn't a named constant (the `grep` for prefix lists missed it). CIC §5 line 60 documents this prefix behavior. The warning would miss GHS-POP (also extensive) in excluded cells, though GHS-POP values are zero in ocean cells by construction.

| Field | Value |
|-------|-------|
| ID | C-302 |
| Tier | 4 — diagnostic warning path, not correctness; single inline instance; GHS-POP is zero in ocean cells so the gap is theoretical |
| Source | Falsification audit round 2 (2026-06-28), probe Q2 |
| Trigger | New extensive source (e.g., WDI count feature) added; excluded cells with nonzero values for the new source not included in diagnostic warning |
| Location | `src/datafactory_adapters/grid_to_country_month.py:90-93` (inline `startswith`), `docs/CICs/grid_to_country_month.md:60` (documents prefix behavior) |

Cross-ref: ~~C-241~~ (resolved — intensive feature gap, same function), C-301 (conservation no-op — same function, different gap), C-299 (ADR-048 doc accuracy — same epic). Part of work package: **ADR-003 compliance**.

---

### ~~C-303: ADR-049 §Validation mandates 3 provenance counters; builder logs only 1~~

ADR-049 §Validation & Monitoring (line 136) requires three provenance counters: `n_spatially_distributed`, `n_excluded_where_prec`, and `n_passthrough_where_prec`. The builder (`ucdp_v1.py:372-396`) logs `n_spatially_distributed` and `n_spatial_cells_created` but never computes or logs `n_excluded_where_prec` or `n_passthrough_where_prec`. The existing `n_filtered` counter conflates all filter types (priogrid_gid, type_of_violence, where_prec). An auditor checking the ledger for the ADR-specified counters would find them absent. Fix: either add the two missing counters to the builder, or amend ADR-049 §Validation to match what is actually logged.

| Field | Value |
|-------|-------|
| ID | C-303 |
| Tier | 4 — audit metadata, not data-path values; no correctness or reliability impact |
| Source | Falsification audit (2026-06-28), probe F3 |
| Trigger | Auditor checks provenance ledger for `n_excluded_where_prec` or `n_passthrough_where_prec` after reading ADR-049 |
| Location | `src/datafactory_viewpoint/builders/ucdp_v1.py:372-396` (ledger entry), `docs/ADRs/049_spatial_distribution_of_imprecise_ucdp_events.md:136` (§Validation) |

Cross-ref: C-304 (ADR-049 §2 method divergence — same ADR, different section).

---

### ~~C-304: ADR-049 §2 table says `adm_1` field lookup for where_prec 4/5; code uses pgid→gaul1 crosswalk~~

ADR-049 §2 table (lines 43-48) specifies three distinct polygon-determination methods: `adm_1` field matching for where_prec=4, `adm_1` matching for where_prec=5-with-adm_1, and centroid spatial join for where_prec=5-without-adm_1. The implementation (`spatial_distribution.py:118-129`) uses a single uniform method for all where_prec 4/5 cases: `weight_map.pgid_to_gaul1.get(pgid_int)` — a pgid→gaul1_code crosswalk lookup. The `adm_1` field is never read anywhere in the codebase. The implementation plan explicitly stated "no name matching" — the crosswalk approach is arguably more robust (no transliteration/abbreviation fragility), but the ADR was drafted after implementation and describes a different method. Fix: update ADR-049 §2 table to document the crosswalk approach actually used.

| Field | Value |
|-------|-------|
| ID | C-304 |
| Tier | 4 — documentation inaccuracy, not a code bug; the crosswalk approach is correct behavior |
| Source | Falsification audit (2026-06-28), probe F4 |
| Trigger | Developer reads ADR-049 §2 and implements `adm_1`-based GAUL name matching, creating divergent or fragile behavior |
| Location | `src/datafactory_viewpoint/spatial_distribution.py:118-129` (code), `docs/ADRs/049_spatial_distribution_of_imprecise_ucdp_events.md:43-50` (ADR §2 table) |

Cross-ref: C-303 (ADR-049 §Validation counter gap — same ADR, different section), C-305 (crosswalk path mismatch — same epic, different gap).

---

### ~~C-305: ViewpointConfig default crosswalk paths point to `gaul_admin_area_majority/`; pipeline writes to `gaul_admin/`~~

`ViewpointConfig` (`viewpoint_config.py:47-51`) defaults `gaul1_crosswalk_path` and `gaul0_crosswalk_path` to `data/raw/gaul_admin_area_majority/gaul{0,1}_code.parquet`. The pipeline (`refresh_pipeline.sh:168`) runs `generate_area_majority_gaul.py --data-dir data/raw/gaul_admin`, writing crosswalks to `data/raw/gaul_admin/`. The `gaul_admin_area_majority/` directory exists on the development machine as a leftover from the area-majority development era — it is not the pipeline's output target. On a fresh server with `spatial_distribution_strategy="proportional"` (the default), `build_spatial_weight_map()` reads the config default paths and raises `FileNotFoundError`. Currently masked in production because `build_viewpoint.py` defaults to `production_parity` profile (passthrough — crosswalks never read). Fix: change ViewpointConfig defaults to `data/raw/gaul_admin/`.

| Field | Value |
|-------|-------|
| ID | C-305 |
| Tier | 4 — fail-loud (FileNotFoundError), not silent corruption; only affects non-production-parity configs on fresh servers |
| Source | Falsification audit round 2 (2026-06-28), probe G5 |
| Trigger | Fresh server (or data wipe) runs viewpoint with proportional strategy using default config paths |
| Location | `src/datafactory_viewpoint/viewpoint_config.py:47-51` (config defaults), `scripts/refresh_pipeline.sh:168` (pipeline `--data-dir`) |

Cross-ref: C-303 (ADR-049 provenance counters), C-304 (ADR-049 §2 method divergence).

---

### ~~C-306: xfail neutralizes F1 hard falsification — test never blocks deployment~~

`test_falsification_deploy_v160.py:42-45` wraps the version-tag check with `@pytest.mark.xfail(condition=_tag_exists(...))`. When the tag already exists (the exact condition the test should flag), the assertion failure is caught as XFAIL and CI stays green. The "hard falsification" F1 can never turn the suite red, defeating its purpose as a deploy gate.

| Field | Value |
|-------|-------|
| ID | C-306 |
| Tier | 4 — test quality, no production data impact |
| Source | PR #307 review (2026-06-28), Angle A |
| Trigger | Developer relies on F1 to block deployment when version is not bumped |
| Location | `tests/test_falsification_deploy_v160.py:42-45` |

Cross-ref: C-307 (same file, different test quality gap).

---

### ~~C-307: gh CLI failure silently treated as "all issues closed" in F6~~

`test_falsification_deploy_v160.py:88-98` loops over 10 issue numbers calling `gh issue view`. If `gh` is missing, unauthenticated, or the API fails, `result.stdout` is empty (not `"OPEN"`), so every issue silently passes as closed. The test gives a false green when it has no data.

| Field | Value |
|-------|-------|
| ID | C-307 |
| Tier | 4 — test quality, no production data impact |
| Source | PR #307 review (2026-06-28), Angle A |
| Trigger | CI runs without `gh` installed or authenticated |
| Location | `tests/test_falsification_deploy_v160.py:88-98` |

Cross-ref: C-306 (same file, different gap), C-308 (same file, different gap).

---

### ~~C-308: Hardcoded plan path in F7 silently skips when plan renamed~~

`test_falsification_deploy_v160.py:113` hardcodes `product_development_plan11.md`. When the plan is renamed to v12+, the path doesn't exist, `pytest.skip` fires, and the staleness check is permanently disabled. A falsification test that skips when its input is absent is self-defeating.

| Field | Value |
|-------|-------|
| ID | C-308 |
| Tier | 4 — test quality, no production data impact |
| Source | PR #307 review (2026-06-28), Altitude angle |
| Trigger | Product plan renamed from v11 to v12+ |
| Location | `tests/test_falsification_deploy_v160.py:113` |

Cross-ref: C-306 (same file), C-307 (same file).

---

### ~~C-309: Main/development divergence blocks ff-only merge — GitHub merge commits create non-ancestor topology~~

GitHub PR squash-merges create merge commits on `main` that do not exist on `development`. After enough PRs, `main` is no longer an ancestor of `development`, causing `git merge development --ff-only` on main to fail. Fixed by merging main into development before the ff-only merge.

| Field | Value |
|-------|-------|
| ID | C-309 |
| Tier | 4 — operational procedure, single-developer scope, no correctness impact; merge is conflict-free |
| Source | Falsification audit round 2 (2026-06-29), probe DF-1 |
| Trigger | Operator runs `git merge development --ff-only` on main after GitHub PR merges created divergent topology |
| Location | Git topology (main vs development branches), `docs/guides/hetzner_deployment_guide.md` |

Cross-ref: C-310 (deploy guide omits the prerequisite step).

---

### ~~C-310: Deployment guide omits merge-main-into-development prerequisite step~~

The Hetzner deployment guide says `git merge development --ff-only` without documenting that this requires main to be an ancestor of development. When GitHub PR merges create commits on main, the ff-only merge fails. Fixed by adding a prerequisite step to the guide: merge main into development first.

| Field | Value |
|-------|-------|
| ID | C-310 |
| Tier | 4 — documentation gap, single-developer scope, no correctness impact |
| Source | Falsification audit round 2 (2026-06-29), probe DF-2 |
| Trigger | Operator follows deployment guide verbatim; ff-only merge fails with no guidance on resolution |
| Location | `docs/guides/hetzner_deployment_guide.md` (ff-only merge step without prerequisite) |

Cross-ref: C-309 (the topology divergence this guide gap fails to prevent).

---

### ~~C-311: DGP ordering check contradicts observed UCDP data — blocked v26.1 harvest~~

`_check_best_high_low_ordering` (added with C-257, #212) asserted `low <= best <= high` as a hard invariant. Published UCDP data violates this ordering in ~1.3% of events (v25.1: 3,594 best>high + 1,415 low>best across 1989-2024). The check never fired in production because v25.1 was harvested before the check existed and cache-hit ever since; the first v26.1 fetch (2026-07-02, triggered by v1.6.1 version discovery) crashed the harvest and killed the whole pipeline (`set -e`). Fixed by moving the ordering check to `UCDP_DGP_WARN_CHECKS` (warn-not-block) with `warn_only=True` support in `validate_dgp_assumptions()`. The four remaining hard checks verified clean on all 384,918 real v25.1 events.

| Field | Value |
|-------|-------|
| ID | C-311 |
| Tier | 2 — pipeline-blocking failure on real published data; a validation check encoding an assumption the source never promised |
| Source | v1.6.1 deploy incident (2026-07-02), server refresh_pipeline failure |
| Trigger | Any fresh UCDP Annual fetch (new version discovery or cache miss) |
| Location | `src/datafactory_harvester/sources/ucdp_annual.py` (UCDP_DGP_CHECKS/UCDP_DGP_WARN_CHECKS), `src/datafactory_harvester/event_validation.py` (warn_only) |

Resolved 2026-07-02 (warn-not-fail split; empirically verified against real v25.1 snapshot). Lesson: DGP checks must be validated against real source data before being made blocking — the check shipped in v1.4.0 but was only ever exercised by synthetic test events. Cross-ref: C-257 (the sprint that introduced the check), D-40 (check module placement).

---

### ~~C-312: ACLED consolidated store carried 2x duplicate events — cryptic conservation crash on replacement~~

The server's ACLED store (4,095,646 rows, only 2,049,899 unique event_ids) predated cross-file dedup and carried ~2x duplicates. The C-252 cross-run replacement filter removes ALL rows matching a replaced event_id, so the merge lost ~2M more rows than the conservation formula expected, crashing with a numerically confusing error (`expected 4310703, got 2265408`). Store was rebuilt clean from raw snapshots (2,262,881 records). Guard added: `consolidate_acled()` now fails loud with a diagnostic error (row count vs unique count + remediation: delete store, re-run) when the existing store contains duplicate event_ids.

| Field | Value |
|-------|-------|
| ID | C-312 |
| Tier | 2 — silent store corruption persisted across runs until a replacement event exposed it; conservation check caught it only accidentally with a misleading message |
| Source | v1.6.1 deploy incident (2026-07-02), server refresh_pipeline failure at ACLED consolidation |
| Trigger | Consolidation merge into a store containing duplicate event_ids (historical corruption or future dedup regression) |
| Location | `src/datafactory_consolidation/consolidators/acled.py` (uniqueness guard after existing_lookup) |

Resolved 2026-07-02 (store rebuilt on server; uniqueness guard + 2 regression tests in `tests/test_acled_consolidation.py::TestCorruptedStoreGuard`). Cross-ref: C-252 (the replacement logic that exposed the corruption), C-258 (conservation assertions — the accidental guard).

---

### ~~C-313: Hardcoded end-year defaults in 9 pipeline scripts — ACLED 2026 silently clipped at compile~~

Third instance of the year-rot pattern (after `AcledConfig.end_year` and `UcdpAnnualConfig.version`, both fixed in v1.6.1). `run_acled_pipeline.py` defaulted `--end-year` to 2025, so the compile step's `TemporalConfig` clipped 210,954 harvested 2026 ACLED events ("outside temporal range") — the consumer FeatureFrame served zeros for all 2026 ACLED months while UCDP showed data, verified end-to-end from the server zarr on 2026-07-05. Eight more scripts defaulted to 2026 and would rot identically on 2027-01-01. All nine now compute the default from the current UTC year; a parametrized regression test bans hardcoded `--end-year` defaults in these scripts (help text must read "default: current year"). Start years remain hardcoded by design (fixed historical anchors).

| Field | Value |
|-------|-------|
| ID | C-313 |
| Tier | 2 — silent data truncation at a layer boundary; consumer saw zeros with no error signal |
| Source | Consumer contract verification (2026-07-05), FeatureFrame pull from server zarr |
| Trigger | Calendar year advances past a script's hardcoded --end-year default (annual, automatic) |
| Location | `scripts/run_acled_pipeline.py`, `scripts/compile_acled.py`, `scripts/compile_grid.py`, `scripts/compile_vdem.py`, `scripts/compile_shdi.py`, `scripts/run_{ghspop,ghsbuilts,vdem,shdi}_pipeline.py` |

Resolved 2026-07-05 (dynamic defaults + `tests/test_pipeline_scripts.py::TestDynamicEndYearDefaults`). Cross-ref: C-311 (same incident family — v1.6.1/v1.6.2 staleness sprint), viewpoint builder end_years (shdi=2023, ghspop/ghsbuilts=2030, vdem=2025) are declared source coverage per ADR-003, NOT instances of this pattern.

---

### ~~C-314: ACLED January 2026 fatality sum 3-4x typical — unverified anomaly served to consumers~~

**Resolved 2026-07-15 (#320, operator-confirmed verdict: REAL — serve as published).** The spike is the Jan 8-9 2026 Iran protest crackdown: 99% of fatalities on two days, concentrated in Tehran/Qom/Ahvaz; UCDP independently shows 6,589 one-sided deaths same month/country; falsification audit SURVIVED 5/5 — served value matches the ACLED API to 0.01% (27,657 vs 27,661). Iran's baseline is 17 deaths/month → 1,627x ratio: the #323 plausibility monitor uses max(median, floor) and warn-only semantics because of exactly this case.

---

### ~~C-315: source_features readers scan top-level provenance but real assembly nests under "sources" — pre-coverage warnings never fired on real data~~

`assemble_grid.py` writes `*_features` keys nested inside `provenance["sources"]`; both consumers — `_load_grid_from_npy()` and the C-300 zarr-attr embedding in `export_zarr.py` — scanned only the top level. Result: `source_features` was always empty on real artifacts, so the ADR-047/C-156 pre-coverage warning never fired in production on EITHER backend, and the v1.7.0 zarr export shipped without the `source_features` attr. All tests passed because fixtures wrote synthetic top-level provenance — the shape the readers expected, not the shape assembly produces. Discovered by `verify_consumer_contract.py`'s first production run (2026-07-19), which warned about the missing attr on the freshly exported store.

| Field | Value |
|-------|-------|
| ID | C-315 |
| Tier | 3 — silent degradation of a consumer-honesty feature (warnings absent, data itself correct); persisted across two sprints because tests validated against fabricated artifact shapes |
| Source | verify_consumer_contract.py first server run (2026-07-19), v1.7.0 pipeline step 13 |
| Trigger | Any consumer query predating a source's coverage (warning silently absent) |
| Location | `scripts/assemble_grid.py` (~965-1010, nested writer), `src/datafactory_query/dataset.py` (npy reader), `scripts/export_zarr.py` (attr embedding) |

Resolved 2026-07-19 (both readers scan top-level AND `prov["sources"]`; regression test uses the real nested shape). **Lesson (pairs with C-311):** test fixtures must mirror real artifact shapes — synthetic-shape fixtures validate the reader against itself, not against the writer. Cross-ref: C-300 (the zarr half of the plumbing), C-156/ADR-047 (the warning this silently disabled), C-288 (cross-layer contract testing — this is a provenance-schema instance of the same gap).

Consumer contract verification of v1.6.3 (2026-07-06) found the Africa+ME monthly sum of `acled_fatalities` for 2026-01 at **34,727** — 3-4x the surrounding months (2024-12: 9,631; 2025-06: 10,807; 2026-03: 8,985). The 2026 ACLED months entered the served grid for the first time in v1.6.3, so this value has never been inspected. Two live hypotheses: (a) genuine mass-fatality episode(s) — must NOT be "fixed"; (b) artifact (duplicated events surviving a path the C-312 guard doesn't cover, bulk-revision mis-merge, or unit error at harvest) — silent corruption that models would train on with no error signal. Investigation checklist in #320: country/event-level breakdown (concentrated → likely real, diffuse → likely artifact), raw-snapshot January sum at the harvest boundary, duplicate `event_id_cnty` check within 2026-01, cross-check against ACLED's public dashboard.

| Field | Value |
|-------|-------|
| ID | C-314 |
| Tier | 2 — unverified anomaly in served data; if artifactual it is silent training-data corruption, but a benign explanation is plausible and the value is loud enough that verification was the discovery path |
| Source | Consumer contract verification (2026-07-06), FeatureFrame pull from server zarr |
| Trigger | Before the next model training run that consumes ACLED 2026 months |
| Location | Served zarr `acled_fatalities` at month 2026-01; upstream `data/raw/acled/` 2026 snapshot, `data/consolidated/acled/acled_store.parquet` |

Tracked in #320. Cross-ref: C-312 (store duplicate corruption — the guard passed on this run, but only covers the existing-store merge path), C-313 (the fix that first exposed 2026 ACLED data to consumers).


---

### ~~C-316: Standalone writer scripts bypass the pipeline flock — manual export collided with cron assembly~~

**Resolved 2026-07-22 (#353, PR #359).** `hold_pipeline_lock()` in all 9 writer scripts (refuse-fast with holder PID + remediation; `--force-no-lock` escape hatch; idempotent per process; `VIEWS_PIPELINE_LOCK_HELD` for the pipeline's own children). Root cause of the companion C-267 misfire also removed: the age-based stale-lock deletion broke flock mutual exclusion and is gone — crash safety is kernel-level. 13 tests + live drill.

C-285's resolution added `flock` on `/var/lock/views-pipeline.lock` to `refresh_pipeline.sh` (2026-06-14), preventing pipeline-vs-pipeline overlap. But standalone writer scripts (`export_zarr.py`, `assemble_grid.py`, `run_*_pipeline.py` invoked manually) neither take nor check that lock. On 2026-07-21 the trigger FIRED: the monthly cron run (started 00:00, v1.7.1) was mid-assembly when the operator ran `export_zarr.py` manually in tmux; the manual run read a half-rewritten grid.npy and ABORTed at the C-253 digest gate (`27797305b8d4f0fa` vs provenance `2649c3f8a0717236`). Defense-in-depth worked — the gate prevented serving a torn grid — but only the LAST line of defense held, and the manual run also removed the cron's live export-ledger lock (see C-267 addendum). Canonical fix candidate (follow-up issue): standalone writer scripts acquire the same pipeline lock (shared helper or flock wrapper), plus lock-holder liveness (PID check) instead of pure age-based staleness.

| Field | Value |
|-------|-------|
| ID | C-316 |
| Tier | 3 — operational; digest gate caught it this time, but the collision class can also silently revert newer outputs (C-285 narrative) via paths with no gate |
| Source | Server incident investigation (2026-07-21) |
| Trigger | Operator runs assemble/export/run_* manually while the monthly cron is active — FIRED 2026-07-21 |
| Location | `scripts/export_zarr.py`, `scripts/assemble_grid.py`, `scripts/run_*_pipeline.py` (no lock acquisition), `scripts/refresh_pipeline.sh` (lock exists, lines ~146-151) |

Cross-ref: ~~C-285~~ (the pipeline-vs-pipeline half, resolved — this is the uncovered variant), ~~C-267~~ (stale-lock misclassification, fired same incident), ~~C-253~~ (the digest gate that held).

---

### ~~C-317: SIGKILL bypasses ERR and EXIT traps — no failure ping on OOM kill~~ — RESOLVED

The failure alerting shipped in #324 (heartbeat `/fail` ping in the ERR trap) and the status page (EXIT trap) both depend on bash trap execution. SIGKILL — which is what the kernel OOM killer sends — bypasses both: an OOM-killed pipeline dies with no alert, no status page regeneration, and the dead-man detection only fires at the next missed monthly schedule (up to ~31 days). Near-miss 2026-07-21: the cron export ran for 9+ hours at 95.9% RSS (15.3 of 16 GB) in swap — one allocation away from an invisible death. Mitigation options for the follow-up issue: (a) healthchecks.io start-ping (`$HEARTBEAT_URL/start`) at pipeline start, so a kill leaves a visible dangling "started" state that alerts at the check's grace timeout instead of the schedule period; (b) memory headroom (C-173, RAM upgrade); (c) an external watchdog comparing pipeline PID liveness to lock state.

| Field | Value |
|-------|-------|
| ID | C-317 |
| Tier | 3 — alerting blind spot for exactly the failure mode this box is most prone to (OOM under swap pressure); undermines the C-131 closure for the SIGKILL case |
| Source | Server incident investigation (2026-07-21) |
| Trigger | Pipeline process OOM-killed during assembly/export — near-miss observed 2026-07-21 |
| Location | `scripts/refresh_pipeline.sh` (on_failure ERR trap, generate_status_on_exit EXIT trap), healthchecks.io check configuration |

**RESOLVED 2026-08-10 — the drill ran, and the mitigation works.**

The `/start` ping shipped in PR #359 on the theory that healthchecks.io would flag a run that began and never finished. That theory sat unverified for weeks, and this entry said so: *"OPEN pending live grace-timeout drill."* An untested mitigation for a silent-failure concern is itself a silent failure, which is why it was never closed on the strength of the ping being sent.

**Method.** A throwaway check was created on healthchecks.io — period 5 minutes, grace 1 minute — so the timeout was observable in about a minute instead of the production check's 30 days + 48 hours. Production `HEARTBEAT_URL` and the production check were not touched. A single `/start` was sent and then **nothing**: no success, no `/fail`. That is the OOM kill, reproduced exactly — the traps never run, so neither ping ever fires.

**Prediction, recorded before the ping** (per this repo's falsification discipline): the check flips red roughly one minute later and an e-mail arrives.

**Observed.** It did. The alert:

> *"THROWAWAY - C-317 drill - delete me" is DOWN (success signal did not arrive on time, grace time passed).*
> **Last Ping Type: Started** · Status Changed to Down at Mon, 10 Aug 2026 03:35:56 +0200

`Last Ping Type: Started` is the whole finding: healthchecks.io alerted on the *dangling start*, with no failure signal ever sent. Detection latency drops from up to ~32 days to the grace window. Throwaway check deleted afterwards; dashboard confirmed back to one check, green.

**Two things learned that were not being looked for.** healthchecks.io's own schedule dialog documents the mechanism — *"Grace Time — when a check is late, **or has received a 'start' signal**, how long to wait to send an alert"* — so this was documented by the vendor all along and simply never read. And the sample check repurposed for the drill had sat at **grey, never red**, for two months while permanently overdue: **a check that has never been pinged does not alert.** A monitor someone creates and never wires up stays silent forever, and silence is what we are trained to read as healthy — see the "Silence lies" section of `docs/guides/monitoring.md`.

**What this does not close.** The status page is still not regenerated on a SIGKILL (the EXIT trap does not run), so after an OOM kill the served `status.html` is stale until the next run. That is the serving-path question, covered by ~~C-335~~/C-338, not here. And detection is not prevention: C-173 (memory headroom) is what stops the kill happening.

Cross-ref: ~~C-131~~ (heartbeat — closed for the trap-reachable case; this was the trap-unreachable case), C-173 (memory headroom — the underlying pressure, still open), C-316 (same incident), C-338. Part of the **mechanisms that fail green** cluster — the first member closed by observation rather than by argument. GitHub: #427.

---

### C-318: Data server basic-auth password crosses the wire in cleartext — [DEFER]

The data server (`204.168.219.108`) serves the zarr/parquet endpoints over plain HTTP on a bare IP — no domain, no TLS. HTTP basic auth therefore sends the shared password base64-encoded (effectively cleartext) on every chunk request; anyone positioned on the network path can read it. This is a **conscious, recorded trade-off**, not an oversight: the worst outcome is a stranger reading research data that would be shared on request anyway, and the credential guards ACLED redistribution courtesy, not confidentiality. Decision made explicit 2026-07-27 alongside the go-public/PyPI decision (a public repo and PyPI listing enlarge the audience that knows the server exists, which strengthens the eventual case for TLS). Cheap remediation when triggered: point a domain at the server and let Caddy auto-provision HTTPS (~1 hour, no architecture change); per-user credentials are the separate C-97 concern.

| Field | Value |
|-------|-------|
| ID | C-318 |
| Tier | 4 — no silent-corruption or fragility vector; confidentiality-only exposure of a courtesy credential for shareable research data |
| Source | Go-public/PyPI readiness assessment (2026-07-27) |
| Trigger | Before adding external consumers, or before serving anything beyond courtesy-protected research data; revisit alongside C-97's SSO migration |
| Location | Server Caddy config (HTTP on bare IP), `docs/guides/data_serving_guide.md`, `docs/guides/hetzner_deployment_guide.md:295-298` (documents the accepted risk) |

**Trigger partially fired (2026-07-31):** five per-user credentials were added for VIEWS colleagues (dylan, haavard, haakon, martina, sonja), taking the data server from one shared login to six. That is still the *trusted circle*, not external consumers, and the passwords were issued as throwaways precisely because of this entry — but the credential count is no longer 1, and five more people now type a cleartext-transported password on untrusted networks. The line stays where it was drawn: **onboarding anyone outside the trusted circle triggers the domain + Caddy auto-HTTPS move first** (~1 hour). Add/revoke procedure now documented in `docs/guides/server_operations.md` (PR #371).

**A third axis, measured 2026-11-24 — C-375.** This entry covers *transport* and C-97 covered the *model*. The third is *propagation*: `_resolve_storage_options()` passes the netrc credential to `aiohttp` as a session-level `auth`, and a session-level credential is forwarded across a redirect to another host, while a per-request one is not. Measured against the pinned `aiohttp 3.13.5` and `fsspec 2024.12.0` with two local servers. Registered separately as **C-375** because the remedy is a one-line code change rather than this entry's deferred domain-plus-TLS move, and because C-375 carries a consequence that is not about security at all. The severity reasoning above is what bounds it: a credential already sent base64 over plaintext on every chunk request gains little from being forwarded.

Cross-ref: C-97 (basic-auth scalability ceiling — the auth *model*; this entry is the auth *transport*), C-375 (the auth *propagation* axis), C-88 (SSH exposure — same server, same hardening cluster), ~~C-323~~ (the cleartext password file the provisioning step left behind — resolved 2026-08-23).
---

### ~~C-319: In-process writer main() in tests holds the production pipeline lock for pytest lifetime~~ — RESOLVED

**Resolved 2026-07-27:** `tests/test_consumer_provenance.py::_run_main` now sets `VIEWS_PIPELINE_LOCK_HELD=1` (the existing cooperating-child seam) around its in-process `generate_consumer_data.main()` calls.

The v1.8.1 writer lock (`hold_pipeline_lock`, C-316) holds for **process lifetime** by design. `test_consumer_provenance` invokes `generate_consumer_data.main()` in-process, so the **pytest process itself** acquired the real `/var/lock/views-pipeline.lock` and held it for the rest of the suite — every later test that spawns a real writer subprocess (`test_content_addressed_skip`, `test_synthetic_pipeline`: 42 tests) was correctly refused by its own lock. The lock behaved exactly as specified; the test isolation was the defect. Shipped in v1.8.1 with CI already red (see C-320), so no green-to-red transition flagged it. Found by the go-public onboarding work: the fresh-clone "uv run pytest just works" claim was empirically false. Residual note: subprocess-spawning integration tests still briefly acquire the real lock path (realistic, released at subprocess exit) — running the suite on the server during a cron run would refuse; operator anti-pattern, accepted.

| Field | Value |
|-------|-------|
| ID | C-319 |
| Tier | 2 — every full-suite run fails with 42 errors; blocks the fresh-clone contract and masks real regressions behind expected noise |
| Source | Go-public/PyPI readiness verification (2026-07-27), full-suite run 2247 passed / 42 errors |
| Trigger | Fired on every full-suite run since v1.8.1 (PR #359) |
| Location | `tests/test_consumer_provenance.py:_run_main` (fix), `src/datafactory_provenance/pipeline_lock.py:hold_pipeline_lock` (correct-by-design holder) |

Cross-ref: C-316 (the lock this contaminates on), C-320 (why CI didn't catch the day it shipped).
---

### ~~C-320: Deploy-gate falsification tests fail in CI — CI red on every branch, releases merged unnoticed~~ — RESOLVED

**Addendum 2026-08-04 — the same defect, in the gate that catches it.** `TestF8StaleBranches` read `git branch -a`, which folds in **remote-tracking refs** — a local cache that goes stale the moment anyone deletes a branch, and that only `git fetch --prune` refreshes. So the gate failed against a repository that was genuinely clean.

Observed while closing out v1.11.0: `delete_branch_on_merge` had removed every merged branch from the remote, yet the gate went red because the local clone had been fetched without `--prune` all session. Nine local branches were deleted chasing a problem that did not exist, and the actual cause was a stale view.

Demonstrated rather than argued: fabricating **only** a `refs/remotes/origin/release/v1.11.0` ref — with no branch on the remote and none locally — was enough to fail it.

This is C-320's own failure mode: *a gate that reddens for reasons unrelated to what it asserts stops being read.* Split into two checks — local branches from `git branch`, remote branches from `git ls-remote` (authoritative, and skipped when offline per this file's existing idiom). Drilled all three ways: clean passes, the stale-ref case now passes, a real local leftover still fails.

**Resolved 2026-07-27:** the four gates now `pytest.skip` with an explicit reason when the environment cannot answer the question, and still enforce locally: merge-topology tests skip when `git merge-base` cannot resolve `main`/`development` (CI shallow single-branch checkout returns exit 128; only 0/1 are verdicts); the issue-hygiene test skips when `gh` is unauthenticated (no `GH_TOKEN` in CI).

`test_falsification_deploy_v160.py` (TestF2, TestF6) and `test_falsification_deploy_v160_r2.py` (TestDF1 ×2) are **local pre-deploy gates** that assumed a full clone with both branches and an authenticated `gh`. In GitHub Actions neither holds, so the `test` job failed on every push — including the entire v1.8.1 release chain — and the failures were old enough that nobody was watching. Lesson (extends the no-preexisting-failures rule): **a release ritual step must include confirming CI is green on the release commits**; a permanently-red CI is indistinguishable from a broken build.

| Field | Value |
|-------|-------|
| ID | C-320 |
| Tier | 3 — no data-path defect, but it silenced CI as a safety net for every merge including releases |
| Source | Go-public/PyPI readiness verification (2026-07-27), gh api runs audit: 10/10 latest runs failed, incl. v1.8.1 chain |
| Trigger | Fired on every CI run; discovered when pre-public audit checked the Actions history |
| Location | `tests/test_falsification_deploy_v160.py` (TestF2, TestF6), `tests/test_falsification_deploy_v160_r2.py` (TestDF1) |

**Recurrence ×2 and root cause (2026-07-31, PRs #371 and #372) — FIXED:** the lesson was violated twice in two days, and the first diagnosis was wrong.

- **#371** — a background CI watcher was chained to the merge with `;` (`watch_ci ; gh pr merge`). The watcher died on a transient `TLS handshake timeout` from `gh api` — a *network* failure, not a verdict — and `;` ran the merge regardless.
- **#372** — after that, the merge was deliberately issued as `gh pr merge --auto --squash`, the supposedly safe form. It merged **immediately**, with the `test` job still pending.

`#372` falsified the "`;` versus `&&`" diagnosis originally written here. The actual cause was structural: **neither `development` nor `main` had any branch protection** (`GET /repos/.../branches/{branch}/protection` → `404 Branch not protected`) and **repo-level auto-merge was disabled** (`allow_auto_merge: false`). With zero required status checks a PR is mergeable the instant it opens, so `--auto` has nothing to arm and silently degrades to a plain merge. The generalizable rule: **a client-side gate is advisory — `&&`, watchers, and personal discipline gate the *client*, not the merge. Enforcement lives in required status checks on the branch.** Both merges happened to land green afterwards (#371 → 9119501, #372 → run 30587163592, both `lint`/`typecheck`/`test` success) and both were docs-only, so nothing broke; the record is here because the near-miss was structural, not lucky.

**Fix applied 2026-07-31:** classic branch protection on both branches via the API — `development` requires `lint`, `typecheck`, `test`; `main` requires those plus `import-enforcement` (its job-level `if: github.base_ref == 'main'` in `.github/workflows/ci.yml:67` means it only reports *skipped* on development PRs, so requiring it there would be theatre). Both: `enforce_admins: true` (no bypass, including the repo owner), PRs required with 0 approvals (a solo maintainer cannot approve their own PR, so requiring one would deadlock every merge), force-pushes and deletions off. Repo-level auto-merge enabled so `--auto` genuinely arms. Settings and break-glass procedure documented in `docs/guides/publishing_to_pypi.md`.

**Drill (2026-07-31, PR #373 — this correction's own PR):** verified by behaviour, not by reading the settings back. An immediate `gh pr merge 373 --squash` was **refused**: `Pull request #373 is not mergeable: the base branch policy prohibits the merge` (`mergeable_state: blocked`), where the identical command had merged #372 outright hours earlier. `gh pr merge 373 --auto --squash` then *armed* (`auto_merge: squash`) instead of merging, and the PR landed only after `lint`/`typecheck`/`test` reported green. **Second drill (2026-07-31, PR #374 — throwaway `development`→`main`, closed unmerged):** the `main` gate and the admin bypass, both previously untested. All four required checks reported on a main-targeted PR — `import-enforcement` *runs* there rather than skipping, so there is no wait-forever deadlock at release time (the live failure mode of requiring a check that never reports). Plain merge refused (`the base branch policy prohibits the merge`); **`gh pr merge --admin --squash` also refused** — `2 of 4 required status checks are in progress` — so `enforce_admins: true` holds against the documented bypass flag. `main` was left untouched at `ae414a7`.

**Also closed (2026-07-31):** the release path itself was ungated — branch protection covers branches, not tags, and the route to PyPI is tag → GitHub Release → publish workflow. Ruleset "Release tags are immutable" (id 20084902, active, no bypass) now blocks deletion and update of `refs/tags/v*`. Tag *creation* is untouched, so the release ritual is unaffected; published versions can no longer be silently moved or removed, matching PyPI's own immutability.

Cross-ref: C-319 (the concurrent 42-error defect CI would also have caught), C-131 lesson-family (alert channels that only signal on transitions fail silently when never green).
---

### ~~C-321: Remote-zarr 401 escapes as raw aiohttp ClientResponseError — documented PermissionError contract broken~~ — RESOLVED

**Resolved 2026-07-27:** `_load_grid_from_zarr` gained a non-OSError handler that maps any exception whose message carries `401`/`Unauthorized` to the documented `PermissionError` + netrc hint, re-raising everything else untouched. Regression tests pin both branches (`TestZarrAuthErrorMapping`).

The existing 401→PermissionError mapping only caught `OSError` — but aiohttp's `ClientResponseError` (what a real no-credential request raises through fsspec/xarray) is not an OSError, so first-time users without `~/.netrc` saw `ClientResponseError: 401, message='Unauthorized'` instead of the `PermissionError: ... Check ~/.netrc credentials` promised by `credential_setup.md` and the quickstart. The prior unit test simulated the failure as `OSError("HTTP 401 Unauthorized")` — a fixture that did not mirror the real exception type (C-315 lesson-family: test fixtures must mirror real artifact shapes). Found empirically by the TestPyPI clean-room rehearsal's no-netrc probe.

| Field | Value |
|-------|-------|
| ID | C-321 |
| Tier | 4 — loud failure either way; cost is a confusing first-run error and a false documentation promise, not corruption |
| Source | TestPyPI clean-room rehearsal, no-netrc data-gating probe (2026-07-27) |
| Trigger | Fired on every credential-less remote query since the zarr backend shipped |
| Location | `src/datafactory_query/backends_zarr.py:_load_grid_from_zarr` (fix), `tests/test_query.py:TestZarrAuthErrorMapping` (regression) |

Cross-ref: C-315 (fixture-shape lesson), C-300 (the mapping's origin), C-116 (query resilience cluster).
---

### ~~C-322: GDL token leaks into crash tracebacks via requests exception messages~~ — RESOLVED

**Resolved 2026-07-28 (þing-01 DF3, #369):** `datafactory_http.retry` now redacts credential-bearing
query values (`token`, `api_key`, `password`, …) in every exception it raises and every URL it logs:
same exception type re-raised with a redacted message, `response`/`request` preserved (ACLED's
401-refresh and UCDP's 400-dispatch depend on them), `from None` so the token-bearing original never
prints as chained context. Five regression tests pin it with real exception shapes (C-321 rule).

The #369 harvester-auth redaction audit found exactly one leak vector: GDL/SHDI is the only source
whose credential travels as a URL query parameter (`params={"token": ...}` — the upstream API's
transport, not ours to change). The retry module's own log lines print only the base URL (clean),
but `raise_for_status()` and connection-pool errors embed the **full** URL — query string included —
in the exception message, and a fail-loud harvest crash writes that traceback into `logs/refresh.log`
on the server. Verified clean: UCDP ×3 (header `x-ucdp-access-token`), ACLED (OAuth password grant in
POST body + Bearer header; token never in URL or logs), netrc consumers (Authorization header built
in-memory; error paths name the netrc *path*, never contents).

| Field | Value |
|-------|-------|
| ID | C-322 |
| Tier | 3 — a real credential in a server log file on crash; requires a crash + log access to exploit, and the GDL token is a free-registration credential |
| Source | þing-01 DF3 harvester-auth redaction audit (#369, 2026-07-28) |
| Trigger | Fired on any SHDI harvest HTTP failure since the source shipped (ADR-036) |
| Location | `src/datafactory_http/retry.py` (fix: `_redact_url`, `_redacted_copy`), `src/datafactory_harvester/sources/shdi.py:231` (the query-param transport), `tests/test_http_retry.py:TestCredentialRedaction` |

Cross-ref: C-318 (transport-layer credential exposure, sibling concern), The Appwrite Seam Contract's redaction clause (the platform-wide rule this enforces), C-321 (the real-exception-type test rule applied here).

**Residual (2026-07-31) — DISCHARGED.** As written, this said the code fix removed the *future* leak vector only: the credential was unrotated and the server still ran the pre-fix harvester. All three clauses are now false and the line stood stale for three weeks. The token was **rotated and the leaked one revoked** at GDL on 2026-08-01 (~~C-324~~); the server has run post-fix code since v1.11.0 and is on v1.12.0 as of 2026-08-21; and the log holding the leaked lines was destroyed under C-339. **Corrected 2026-08-22** after the stale text was repeated as live in #388's close-out — a resolved concern that goes on being described as open in a *different* entry is how a closed item gets re-reported.
---

### C-325: CI tests pandas 2.3.3 while a fresh consumer install resolves pandas 3 — [DEFER]

Moving pandas out of `[project] dependencies` into the `[pandas]` extra (epic #376, story #378) also removed the `<3` cap from the **default install path**. `uv.lock` pins pandas 2.3.3, which is what CI and the dev environment test; a clean-venv install of the built wheel resolves **pandas 3.0.5** (via xarray, which is unconstrained). Green CI therefore certifies a version combination no new consumer has — structurally the C-320 shape, where a signal that looks like assurance isn't.

Mitigated at registration rather than left open-ended: the **full suite was run under pandas 3.0.5** and passed — 2301 passed, 18 xfailed, 15 skipped, 0 failed, with outcome counts *identical* to the locked 2.3.3 run. `pd.MultiIndex.from_arrays` and the `grid_to_country_month` groupby behave the same across the major version. The residual risk is drift: nothing re-runs that check, so a future pandas 3.x release could diverge silently until a consumer hits it.

Deliberately not fixed by capping. A `<3` bound in the extra would bind only opt-in users while xarray — the actual carrier — stays unconstrained, generating conflicts without preventing pandas 3 for anyone. The platform-wide rule is: libraries declare widely or not at all; environments pin.

| Field | Value |
|-------|-------|
| ID | C-325 |
| Tier | 4 — no defect known or observed; the concern is untested-combination drift, and the current combination is empirically green |
| Source | Epic #376 packaging change + multi-expert code review (2026-07-31) |
| Trigger | Before the next release, re-run the suite under the then-current pandas 3.x; or on the first consumer report mentioning a pandas API change |
| Location | `pyproject.toml` `[project.optional-dependencies]`, `uv.lock` (pandas 2.3.3), `.github/workflows/ci.yml` (`uv sync`, no extras) |

Cross-ref: C-320 (green-CI-means-nothing lesson family), C-326 (the reason the extra exists at all).
---

### C-326: The `[pandas]` extra gates nothing — xarray is the real pandas carrier — [DEFER]

`views-datafactory[pandas]` was introduced (#376/#378) so consumers who never build DataFrames need not install pandas. **It achieves nothing at install time today.** `xarray` is a required dependency — one call, `xr.open_zarr` at `src/datafactory_query/backends_zarr.py:121-128` — and xarray requires pandas. Verified per-package in a clean venv: xarray is the *sole* carrier; zarr, fsspec, pyarrow, shapely, tifffile, imagecodecs, views-frames, pyshp, requests and aiohttp are all clean.

So there is **no installable configuration of this package without pandas**. Two consequences worth tracking:

1. The extra is a claim the resolver contradicts. It is preparation for #381 (the spike asking whether the remote reader can drop xarray), not a fix. If that spike says "keep xarray", the extra becomes vestigial packaging that every consumer must reason about — accepted knowingly, because doing the packaging change once now is cheaper than a second visible break across 28 views-models requirements files.
2. The `ImportError` fail-loud paths in `grid_to_dataframe.py` and `grid_to_country_month.py` are **unreachable in any real install**, hence `# pragma: no cover`, hence never executed. They go live the moment xarray leaves. C-321 is the precedent: an error contract never exercised against a real shape was wrong for months.

What the change *did* achieve, measured and guarded: pandas is no longer **imported**. `from datafactory_query.defaults import DEFAULT_REMOTE` — 29 of the 35 datafactory imports across views-models, and a stdlib-only module — no longer loads pandas. `tests/test_import_purity.py` pins it, and the guard was observed failing before being trusted.

Underneath both points sits a REP/CRP condition, recorded here rather than acted on: **one wheel ships nine packages** serving two audiences that are never reused together — the server-side pipeline (harvester, consolidation, viewpoint, compilation) and the consumer read path (query, adapters). The extra is a plaster over a distribution boundary. Splitting would mean two release cycles and version skew between `query` and `provenance`, and no consumer has complained about install weight; revisit if one does, or if the query package ever needs a release cadence of its own.

| Field | Value |
|-------|-------|
| ID | C-326 |
| Tier | 4 — no runtime impact; a documentation-honesty and future-dead-code concern |
| Source | Dependency-graph audit + multi-expert code review + SOLID/component-principle audit (2026-07-31) |
| Trigger | When #381 resolves: "go" makes the extra real and the `ImportError` paths live (test them then); "no go" makes the extra vestigial (decide whether to keep or revert it) |
| Location | `pyproject.toml` `[project.optional-dependencies]`, `src/datafactory_query/backends_zarr.py:121-128`, the two `# pragma: no cover` handlers in `datafactory_adapters` |

Cross-ref: C-325 (the version divergence this change caused), D-42 (the relocation alternative that was rejected), C-321 (untested error contracts).
---

### C-327: A Caddy basic-auth password was published in git history — credential dead, pattern exposed — [DEFER]

Two plaintext basic-auth passwords for the `views` data-server account were committed on 2026-06-03 in `reports/post_mortems/2026-06-02_deployment_v1226.md` and `reports/technical_risk_register.md`, quoted in prose while explaining an incident. Commit `14a583a8` (2026-06-04, *"security: redact plaintext Caddy password"*) rewrote only the working tree — **3 commits still contain them and are ancestors of `origin/main`**, so both have been world-readable since the repo went public on 2026-07-27. The matching username is unredacted at `docs/guides/hetzner_deployment_log.md:430`.

**Tested directly 2026-07-31: both return HTTP 401 against the live server, while the account itself authenticates.** The credential was rotated at some point after the post-mortem, so this is not an open door. What remains is a **password pattern** — the two published strings are near-identical variants of one another — which is a weak guessing aid if the current password was derived the same way.

History rewrite is explicitly **not** recommended: the credential is dead, the repo already has clones a rewrite cannot reach, and HEAD currently leaks more identity information than the rewrite would remove (C-328). The proportionate response is rotation on a normal schedule, and preferably retiring the shared `views` account in favour of per-user logins — which is C-97's actual fix and now has a documented recipe.

The generalizable lesson, and the reason this is registered rather than just fixed: **a post-mortem is a document that quotes the incident, and incidents contain credentials.** The pre-public audit searched for secrets in code and config, and missed prose.

| Field | Value |
|-------|-------|
| ID | C-327 |
| Tier | 4 — the credential is empirically dead; residual is a pattern hint plus a process lesson about where secrets hide |
| Source | Five-angle security sweep, git-history forensics over all 2,544 blobs (2026-07-31) |
| Trigger | Whichever comes first: the next scheduled rotation of the `views` password, or retiring the shared account for per-user logins. Also: before writing any future post-mortem, check it for quoted credentials |
| Location | Commits `dc543d58`, `425b355b`, `14a583a8`; `docs/guides/hetzner_deployment_log.md:430` (username, current) |

Cross-ref: C-318 (the transport this credential crosses), C-97 (shared-account model — retiring it closes this properly), C-328 (why a history rewrite would be premature).
---

### C-328: HEAD publishes more identity information than the go-public redaction removed — [DEFER]

On 2026-07-27, commit `f3ee8b80` redacted the admin SSH username and a workstation hostname from the current files ahead of going public, deliberately leaving history alone. Four days later, register edits on 2026-07-31 re-published the username at HEAD: `reports/technical_risk_register.md` quotes `ls /home` output twice (≈ lines 291 and 2101), naming the admin account **plus two colleagues' shell accounts**. C-323 additionally names five data-server users by first name.

The exposure is modest — SSH has been key-only and verified since 2026-07-27 (C-88 addendum), so a username against key-only SSH yields no credential-stuffing surface. It matters because it makes the redaction incoherent: scrubbing history for usernames accomplishes nothing while HEAD re-publishes them, and it means the redaction decision is not actually being enforced by anything.

| Field | Value |
|-------|-------|
| ID | C-328 |
| Tier | 4 — no credential, no access; an identity-hygiene and policy-coherence gap |
| Source | Five-angle security sweep (2026-07-31) |
| Trigger | Next edit to `technical_risk_register.md` — replace the quoted `ls /home` output with placeholders, and add a pre-commit or CI guard so the policy is enforced rather than remembered |
| Location | `reports/technical_risk_register.md` (two `ls /home` quotations), `docs/guides/hetzner_deployment_log.md:430` |

Cross-ref: C-88 (key-only SSH is what makes this tolerable), C-327 (both concern the same incomplete redaction pass).
---

### ~~C-329: The PyPI-publishing job runs unpinned third-party actions while holding OIDC publish rights~~ — RESOLVED

**Resolved — found stale on 2026-08-21 (#462), not fixed by it.** Both lines now carry full SHAs: `actions/checkout@11d5960a326750d5838078e36cf38b85af677262` and `astral-sh/setup-uv@d4b2f3b6ecc6e67c4457f6d3e41ec42d3d0fcb86`. The fix shipped with #388's SHA-pin item and this entry was never closed — so the register carried what it called *"the highest-consequence item the sweep found"* as open for weeks after it was fixed. What follows is the original text.

`.github/workflows/publish_package.yml:30,33` used mutable tags — `actions/checkout@v4`, `astral-sh/setup-uv@v5` — in the job that carries `id-token: write` (`:22-24`). A compromised upstream tag executes inside a job able to mint a PyPI OIDC token and publish a backdoored `views-datafactory` wheel. **No stored secret needs to leak for the artifact to be poisoned**, which is precisely why Trusted Publishing does not make this safe by itself. `ci.yml:14,16,21` has the same pattern but is unprivileged, so it is a lesser concern.

This is the highest-consequence item the sweep found: the blast radius is every consumer who installs the package, whereas every other finding is bounded by the server or the repo.

| Field | Value |
|-------|-------|
| ID | C-329 |
| Tier | 3 — no known compromise and the attack requires an upstream account takeover, but the consequence is a poisoned published artifact reaching all consumers |
| Source | Five-angle security sweep, CI/workflow audit (2026-07-31) |
| Trigger | Before the next release — pin `publish_package.yml` actions to full commit SHAs. That release runs this exact workflow |
| Location | `.github/workflows/publish_package.yml:30,33` (privileged), `.github/workflows/ci.yml:14,16,21` (unprivileged) |

Cross-ref: C-326 (the same release that would carry this fix), the tag-immutability ruleset (complementary supply-chain control added 2026-07-31).
---

### ~~C-330: `refresh.log`'s rotation is undocumented and its permissions are unverified~~ — RESOLVED

**⚠ CORRECTED 2026-07-31, same day it was registered. The original entry was wrong.** It read:
*"`refresh.log` is world-readable, unrotated, and grows unbounded … no logrotate configuration exists
anywhere in the repo. Net effect: … it grows without bound."* The rotation half is **false**.

`reports/archive/product_development_plan03.md` records the opposite:

- `:97` — F4 *"No log rotation (11 KB/month, years until problem)"* → **Resolved — logrotate configured on server**
- `:136` — verification criterion: `/etc/logrotate.d/views-datafactory` exists on server
- `:177` — *"Add logrotate config on server"*, 30m → **Done (2026-03-31)**

**How the error was made, because the method matters more than the instance.** The sweep grepped the
repository for logrotate configuration, found none, and concluded rotation was not happening. The
observation was correct and the inference was not: logrotate configs live in `/etc/logrotate.d/` on
the host, which is exactly where ours is. **Absence in the repo was read as absence in the world.**
This is the same failure mode as the "zero secrets in git — ever" audit that Á-1 of þing-02 turned
on, and as ADR-026:97's "Public GitHub is safe" (#391) — a confident negative claim whose scope is
narrower than the reader will take it. Three instances now, all in this repo, all within a week.

**The permissions half is unverified, not established.** The original entry asserted mode 644 in a
755 directory. That was inferred from repo evidence — no `chmod` or `umask` in any script, so
`mkdir -p logs` (`scripts/refresh_pipeline.sh:77,297`) and `tee -a` (`:50-51`) take process defaults
— and the actual mode on the server was never observed. `chmod o+x /home/views-deploy`
(`docs/guides/hetzner_deployment_guide.md:1064`) does make the path traversable, which is checkable
from the docs; the file mode itself is not. Treat as plausible and unconfirmed.

**What actually survives, and it is a real finding.** The rotation config exists on the server and
appears **nowhere in `docs/guides/`** — `grep -rn logrotate docs/guides/*.md` returns zero hits. It
is recorded only in an archived product plan from March. That is precisely why the sweep missed it,
and why the next person auditing this repo will miss it too. **The defect is documentation, not
operations.**

**Closed 2026-07-31:** `logs/` and `*.log` were added to `.gitignore`, removing the sharpest edge — a
single `git add -A` publishing the log to a public repo. Nothing was tracked under those paths.

Still open, narrowed: rotation is undocumented in the operator-facing guides, and the file mode is
unverified. This is the container for C-324's leaked token, so confirming the mode is worth doing
when the server is next touched — but the unbounded-growth hazard was never real.

| Field | Value |
|-------|-------|
**RESOLVED 2026-08-03, and the original claim was right after all.**

Observed on the server, which is the only way this entry could ever have been settled:

- **The rotation config was pointing at a path the pipeline left behind.** It rotated
  `/root/views-datafactory/logs/refresh.log`; the log has been at
  `/home/views-deploy/views-datafactory/logs/refresh.log` since the pipeline moved to the service
  account. Because the config carries `missingok`, logrotate found nothing at that path and **exited
  successfully every night for four months.** A silent no-op that reported success.
- **The file mode was `644` — world-readable**, as originally claimed and later downgraded to
  "inferred, not observed". Four accounts have shells on that box. Now `640`.

So this entry was **correct, then corrected into being wrong, then confirmed correct**. The 2026-07-31
retraction found an archived plan saying "logrotate configured on server — Done 2026-03-31", which was
true when written, and concluded the rotation half was a false alarm. Existence was never the question;
**efficacy** was. Checking that the config existed is not checking that it worked.

**Fixed:** path corrected; `size 100M` → `monthly` (a size trigger on a 130 KB/month log bounds nothing,
and the point is bounding *time*, not disk); `create 0640 views-deploy views-deploy`; `su views-deploy
views-deploy`, without which logrotate refuses to touch a file in a non-root directory and we would have
swapped one silent failure for another; and **`missingok` removed**, since that option is what hid the
bug. Verified by `logrotate --debug`, which reported `Handling 1 logs` against the real path.

Recorded in `docs/guides/monitoring.md`? No — deliberately in the deployment guide's server section,
where an operator looks. The absence of any mention in `docs/guides/` was the surviving half of this
entry and is now closed too.

| ID | C-330 |
| Tier | 4 — narrowed on correction; no data-path impact, no growth hazard, and the remaining exposure (who can read the log) is inferred rather than observed |
| Source | Five-angle security sweep, scripts/CI audit (2026-07-31); **corrected same day** by falsification audit against `reports/archive/product_development_plan03.md` |
| Trigger | Next time the server is touched: (1) `ls -l logs/refresh.log` and `stat -c %a` on `logs/` — settle the mode question with an observation instead of an inference; (2) document the existing `/etc/logrotate.d/views-datafactory` in `docs/guides/hetzner_deployment_guide.md`, where an operator will look for it |
| Location | `docs/guides/hetzner_deployment_guide.md` (the gap — no logrotate mention), `reports/archive/product_development_plan03.md:97,136,177` (where the fact is actually recorded), `scripts/refresh_pipeline.sh:50-51,77,297` |

Cross-ref: C-324 (what is currently sitting in this file), C-322 (how it got there), C-88 (who can reach the shell to read it), #391 (the same overreach in ADR-026:97), C-327 (the same failure mode in a security audit).
---

### ~~C-331: `HEARTBEAT_URL` is a capability URL passed on the command line~~ — RESOLVED

`scripts/refresh_pipeline.sh:93,163,290` pass `$HEARTBEAT_URL` to `curl` as an argv element. Command lines are world-readable via `/proc/<pid>/cmdline`, and no `hidepid` mount option is configured. The URL is a healthchecks.io bearer capability: anyone who reads it can send forged success pings and **permanently silence the C-131 dead-man alert**, which is the only detector for a silently dead pipeline. It is currently stored and treated as ordinary configuration in `~/.profile`, not as a secret (`docs/ADRs/018_operational_resilience.md:107`).

Exposure window is ≤10s per ping, three times per run, to local users only. The fix is mechanical: `printf 'url=%s\n' "$HEARTBEAT_URL" | curl -fsS --max-time 10 -K -`.

| Field | Value |
|-------|-------|
| ID | C-331 |
| Tier | 4 — requires local shell access and a well-timed read; consequence is loss of alerting rather than data harm |
| Source | Five-angle security sweep, scripts audit (2026-07-31) |
| Trigger | Next edit to `refresh_pipeline.sh` — switch the three pings to `curl -K -` from stdin and reclassify the URL as a secret in ADR-018 |
| Location | `scripts/refresh_pipeline.sh` — the `/fail` ping in `on_failure()`, the `/start` ping after the `flock`, the bare success ping before the duration record; `docs/ADRs/018_operational_resilience.md` §monitoring. **Cited by symbol**: the line numbers here read `93,163,290` and had drifted to 112/182/309, in an entry whose own trigger was "next edit to this file" (C-336) |

**RESOLVED 2026-08-10 (#423).** All three pings pass the URL to `curl` on stdin as a config file
(`printf 'url = "%s"\n' "$HEARTBEAT_URL..." | curl -fsS --max-time 10 -K -`), never as an argv
element. Guarded by `tests/test_heartbeat_secret.py`.

**Drilled with a negative control, because a clean scan otherwise proves only that the scanner is
broken.** Canary string against an unrouted RFC1918 address, so the request hangs until `--max-time`
and stays in flight while `/proc` is walked:

```
DRILL A — control:  LEAK /proc/1037255 :: curl -fsS --max-time 20 http://10.255.255.1:8099/CANARY-.../fail
DRILL B — the fix:  in flight: 1038214 curl -fsS --max-time 20 -K -
                    (clean — no process carries the canary in argv)   [x3, one per ping]
DRILL C — delivery: GET /CANARY-.../fail   GET /CANARY-.../start   GET /CANARY-...
```

`printf` is a bash **builtin**, so no helper process carries the URL in its own argv either — which
is what Drill B actually establishes, rather than the weaker "stdin implies safety".

**This entry's own prescribed fix was wrong, and wrong in this cluster's signature way.** The text
above suggested `printf 'url=%s\n'` — unquoted. Measured against curl 7.81.0 with a value carrying
a stray space:

| form | result |
|---|---|
| `url=%s` | parses `http://h/uuid`, **drops the `/fail`, and sends it** — the failure ping becomes a success ping |
| `url = "%s"` | exit 3, nothing sent |

A trailing space or CR is the realistic contamination for a hex-UUID URL. The unquoted form fails
*green*; the quoted form fails *safe*. **Superseded** — the shipped form is quoted, and the reason
is in the script's own comment so it survives the next rewrite.

**What this does not close.** The URL remains in the process environment (`/proc/<pid>/environ`,
mode `-r--------`, owner and root only). Root is out of scope by any mechanism available here.

**The `~/.profile` residual was checked, and it was real — see C-344.** Observed 2026-08-10:
`/home/views-deploy/.profile` was mode **644** inside a **751** home, and `test -r` from
the admin account returned **readable**. So the URL — and every harvest credential beside it — had been
readable by three other accounts continuously, which dwarfed the ≤10 s × 3 window this entry is
about. Fixed the same session; registered separately because it is a different concern with a
different blast radius.

**Not live on the server yet**, and the issue said otherwise. #423 stated "no server change is
required — the script is deployed by tag." C-343 established that bash buffers the script, so a
change to `refresh_pipeline.sh` lands one run *after* a deploy — a month on a monthly cron — and
deploying is three steps, not one. The fix reaches production at the first cron run after a deploy,
and a further month later if the deploy is tag-file-only — so weeks to months depending on when the
next release happens, with the argv exposure continuing until then. (Corrected 2026-08-11: this
read "two months from merge", a figure C-343 does not derive — #433.)

Cross-ref: C-131 (the alert this would silence), ~~C-317~~ (the SIGKILL gap the failure ping closes,
resolved by drill the same week), C-343 (why this is not yet live), C-336 (why this entry's own
Location was stale). Part of the **mechanisms that fail green** cluster. GitHub: #423.

---

### C-332: Credential redaction is incomplete — userinfo URLs, raw store paths, netrc exceptions, and credential reprs

The C-322 fix redacts credential-bearing **query parameters** in `datafactory_http.retry`. The sweep found four gaps in the same family; none is currently reachable, each is one careless line from becoming a live leak:

1. **`_redact_url` ignores URL userinfo** (`src/datafactory_http/retry.py:31-62`). Verified empirically: `https://user:PASSWORD@host/p?token=SECRET` → the query is masked, `user:PASSWORD@` survives untouched. Worse, the `if "?" in part` guard at `:60` means a userinfo URL with no query string is never parsed at all.
2. **The zarr store path is interpolated raw into seven messages** (`src/datafactory_query/backends_zarr.py:130,136,141-143,154,166,180,213`) — three `warnings.warn` plus `FileNotFoundError`/`PermissionError`. `load_dataset(data_dir=...)` accepts any URL, so a consumer using `https://user:pass@.../grid.zarr` instead of netrc puts cleartext credentials into a traceback. Nothing on this path calls `_redact_url`.
3. **A netrc parse error is logged as the exception object** (`src/datafactory_query/backends_zarr.py:80-86`). CPython's parser embeds the offending token in `bad follower token %r`, so an unquoted password containing a space leaks fragments into `logger.warning`. Verified against the project interpreter. `defaults.py:71-72` catches the same exception correctly and passes.
4. **Default reprs carry cleartext credentials** — `aiohttp.BasicAuth` (a NamedTuple, returned by `_resolve_storage_options`) and `_TokenState` (`src/datafactory_harvester/sources/acled.py:244-249`, a plain dataclass holding the ACLED bearer token, live in the frame of every ACLED HTTP call). Neither is logged today; both are reachable by any locals-printing traceback handler.

Also noted: `_redacted_copy` preserves `response`/`request` by design (callers dispatch on `status_code`), so the exception object handed to callers still holds the full URL and headers — only its `__str__` is clean. And three calls bypass `request_with_retry` entirely (`priogrid_static.py:76,125`, `land_mask.py:51`), unauthenticated today but outside the redaction guarantee.

| Field | Value |
|-------|-------|
| ID | C-332 |
| Tier | 3 — same class as C-322, which was tiered 3; not currently reachable, but the sinks are ordinary log lines and the guarantee is not structural |
| Source | Five-angle security sweep, credential-carrier audit of `src/` (2026-07-31) |
| Trigger | Any change to `backends_zarr.py` or `datafactory_http/retry.py` — extend `_redact_url` to strip userinfo, export it, apply it to `zarr_path`, and log the netrc *path* and exception *type* rather than the exception |
| Location | `src/datafactory_http/retry.py:31-62`, `src/datafactory_query/backends_zarr.py:80-86,130-213`, `src/datafactory_harvester/sources/acled.py:244-249`, `src/datafactory_harvester/harvest_runner.py:58` (added 2026-10-21, #513 — see addendum) |

Cross-ref: C-322 (the partial fix this completes), C-324 (the live instance), C-318 (why a userinfo URL is tempting for consumers in the first place).

**Partially resolved 2026-07-31 (pre-release review of `main...development`):** gap 1's *crash* path is fixed and the finding was more serious than first written — `_redact_url` did not merely fail to redact, it **raised**. `urlsplit` throws on an unbalanced `[`/`]` ("Invalid IPv6 URL", reachable from urllib3 pool messages) and on netlocs that change under NFKC. Because the raise happened while building the argument to `_redacted_copy` — inside the `except` block — `from None` never executed and Python printed the chained original, credential included, into `logs/refresh.log`. The sanitiser's failure mode was to emit exactly what it exists to suppress. Second-order: `ValueError` is not a `RequestException`, so every harvester handler missed it, losing the ACLED 401 refresh, the UCDP 400 backoff, and the provenance `"failed"` ledger entry.

Fixed by wrapping `_redact_one` in `try/except ValueError` returning `<unparseable-url-redacted>` — deliberately *not* the input, since returning the input on failure is what made this a leak. Also fixed: the mask rendered as `%2A%2A%2A` because `urlencode` escapes `*`, so an operator grepping `refresh.log` for `token=***` to confirm redaction was running would find nothing; now `urlencode(..., safe="*")`. Four regression tests added, including a parametrized "never raises" table and a positive `token=***` assertion — the pre-existing tests asserted only that the secret was *absent*, which is how the encoded form shipped unnoticed.

**Still open:** gaps 1 (userinfo), the `;`-separator variant, gap 2 (`zarr_path` interpolated raw into seven messages), gap 3 (netrc exception contents), gap 4 (credential reprs). Trigger unchanged.

**Addendum 2026-10-21 (#513) — the trigger's "export it" is done, the "still open" line above is stale on gap 1, and a fifth sibling turned up.**

Three corrections and one addition, from the ACLED failed-fetch work. The trigger fired in the ordinary way: a change touched `datafactory_http/retry.py` and needed the redactor somewhere new.

1. **"Export it" — done.** The trigger's remedy list said to export `_redact_url`. It is now `datafactory_http.redact_url` (`src/datafactory_http/__init__.py`), re-exported under `__all__` while the implementation stays module-private. The consumer is the new ACLED failed-fetch ledger entry, which writes an exception message to a world-readable file. Note what the export did *not* do: it cannot serve `datafactory_query`, which `tests/test_import_enforcement.py` forbids from importing `datafactory_http` at all — which is why gap 2's fix is the local `_safe_url` (`backends_zarr.py:45`) and not a shared call. The trigger's phrasing assumed one remedy would cover both consumers; it does not, and that is a property of the dependency rules rather than an oversight.

2. **Gap 1 is fixed, and the "Still open" line above is wrong.** Verified empirically on 2026-10-21 against the project interpreter: `https://user:PASSWORD@host/p?token=SECRET` → `https://***:***@host/p?token=***`, and the no-query form `https://user:PASSWORD@host/p` → `https://***:***@host/p`. Both the userinfo masking and the widened `("?" in part or "@" in part)` filter are in `retry.py`, pinned by `test_redact_url_masks_userinfo_without_a_query` and two siblings. The line above was written 2026-07-31 and the fix landed later without it being revisited — **the same failure mode as C-72**, where a deferral note kept reading as current long after the system under it had changed. Gaps 2, 3, 4 and the `;`-separator variant were **not** re-audited here and are not claimed either way.

3. **A fifth sibling, not previously listed: the shared harvest runner prints the raw exception.** `src/datafactory_harvester/harvest_runner.py:58` is `print(f"FAIL: {e}")`, on the failure path of **all nine** harvest scripts, and the caller tees stdout into `logs/refresh.log` — the exact sink of C-322. Today it is not a live leak: every source's HTTP goes through `request_with_retry`, which hands back messages already passed through `_redacted_copy`. It is listed because the guarantee is the caller's rather than the sink's, so any future error path that raises without the HTTP layer — a parse error quoting a URL, a credentialed path in an `OSError` — reaches that `print` unmasked. Deliberately **not** fixed in #513: it is one shared line on nine scripts' failure path, which is a permanent guard in a shared file and the wrong thing to attach to a bug fix. The ACLED call site that this story owns does redact (`scripts/harvest_acled.py`).

The Location row above carries it.
---

### C-334: Removing a runtime dependency from a published library breaks dependents that relied on it transitively

Caught in pre-release review, before shipping. `matplotlib` was demoted from `[project] dependencies` to the dev group on the grounds that **nothing under `src/` imports it** — only unpackaged `scripts/` do. That reasoning is correct for an application and wrong for a published library: the invariant a runtime dependency encodes is not *"we import it"* but *"everything that depends on us gets it"*.

The concrete chain: `views-hydranet` imports matplotlib at module level on its model-run path (`views_hydranet/utils/visual_diagnostics.py:10,13,14`, reached from `hydranet_manager.py:37` and three others) and **does not declare it**. Four views-models environments pin `views-hydranet` + `views-datafactory>=1.9.0` uncapped, and none declares matplotlib — so matplotlib reaches those environments through us. Published `views-pipeline-core 2.3.0` masks this via `seaborn`, but hydranet pins pipeline-core `>=3.0.0` and the 3.x line dropped seaborn, so source-built environments would have broken.

The property that makes this class of change dangerous: **`pip install --upgrade` does not reproduce it.** pip never prunes now-orphaned transitive dependencies, so an upgraded local environment stays green while every clean CI build and container image fails with a `ModuleNotFoundError` pointing at a package the developer never touched.

Resolution for now: matplotlib stays a runtime dependency, with a comment in `pyproject.toml` explaining why so it is not re-removed. views-hydranet#215 filed to declare it there; once that lands, the removal is safe.

| Field | Value |
|-------|-------|
| ID | C-334 |
| Tier | 3 — no defect shipped (review caught it), but the reasoning error is repeatable and its failure mode is invisible in the environment where the change is tested |
| Source | Max-effort code review of `main...development` before v1.10.0 (2026-07-31) |
| Trigger | **Before removing any runtime dependency**, grep the sibling repos for module-level imports of it and check whether any consumer environment installs us alongside a package that relies on us for it. "Nothing under `src/` imports it" is not sufficient evidence |
| Location | `pyproject.toml` `[project] dependencies` (matplotlib, with the warning comment); `views-hydranet/views_hydranet/utils/visual_diagnostics.py:10,13,14`; four `views-models/models/*/requirements.txt` |

Cross-ref: C-326 (the pandas half of the same change, which *is* safe — xarray supplies pandas regardless), views-hydranet#215.
---

### C-333: The UCDP token survives a cross-host redirect — [DEFER]

UCDP authentication uses a custom header, `x-ucdp-access-token` (`src/datafactory_harvester/sources/ucdp_annual.py:263,423`, `ucdp_candidate.py:153`, `ucdp_dot9.py:155`). `requests.Session.rebuild_auth` strips only the literal `Authorization` header when a redirect changes host, so a 30x from the UCDP API to any other host forwards the token to that host. ACLED's `Authorization: Bearer` is protected by that same mechanism; UCDP's custom header is not.

Related: `src/datafactory_query/defaults.py:32-34` defaults the remote scheme to `http`, and `:63-70` attaches `Authorization: Basic` from netrc to that plaintext request; CPython's `HTTPRedirectHandler` copies all headers across hosts on redirect. That is C-318's cleartext exposure with an extra egress path attached.

This is credential *egress*, not log leakage — a different failure mode from C-322/C-332, hence its own entry.

| Field | Value |
|-------|-------|
| ID | C-333 |
| Tier | 4 — requires UCDP to serve a redirect to a host we do not control; no evidence they ever have |
| Source | Five-angle security sweep, credential-carrier audit of `src/` (2026-07-31) |
| Trigger | If UCDP changes API hosts or introduces redirects, or at the next harvester auth review — pass `allow_redirects=False` on authenticated UCDP calls, or drop the header on host change |
| Location | `src/datafactory_harvester/sources/ucdp_annual.py:263,423`, `ucdp_candidate.py:153`, `ucdp_dot9.py:155`, `src/datafactory_query/defaults.py:32-34,63-70` |

Cross-ref: C-318 (plaintext scheme default), C-332 (the logging-side siblings).
---

### ~~C-324: GDL token unrotated after the C-322 leak — pre-fix log lines persist and the deployed harvester still leaks~~ — RESOLVED

**RESOLVED 2026-08-01/03.** Every remediation this entry prescribed has happened, and the entry had gone stale in exactly the way it warned about — a record describing a world that changed. Found by `/review-rr strategic` on 2026-08-04.

| What the entry says | What is true |
|---|---|
| "carrying a **still-valid** credential" | Revoked 2026-08-01. GDL allows one token per account, so issuing the replacement *forced* revocation; the new token was verified with a live request (HTTP 200) |
| "rotate the token at globaldatalab.org" | Done, by the operator |
| "the deployed harvester is still the leaking version… newest tag v1.9.0" | Server runs **v1.11.0**; the redaction fix shipped in v1.10.0 |
| "scrub the pre-fix lines from `logs/refresh.log`" | Moot — the log was destroyed on 2026-08-03 (C-339). Rotation had already made the logged value inert, which the entry itself notes is the sufficient step |

**Residual: none.** Both residues named in the entry are closed by different means, one of them accidental.

C-322 closed the leak *in code*. Two residues remain on the production server, and neither is fixed by that merge:

1. **Historical exposure.** Any SHDI harvest HTTP failure between ADR-036 (source shipped) and the fix wrote the full `?token=<GDL_API_TOKEN>` URL into `logs/refresh.log`. Those lines are still there, carrying a still-valid credential, on a machine that now has several shell accounts (`ls /home`: the four shell accounts — the service account plus three named people).
2. **Deployment lag.** The fix merged to `development` on 2026-07-28 (65c3f54, PR #370); the newest tag is **v1.9.0, cut 2026-07-27** — one day earlier. The server deploys tagged releases, so unless it has been pointed at `development`, the harvester running the monthly cron is still the leaking version and can append fresh token-bearing lines on the next SHDI failure. Verify the deployed ref before assuming otherwise.

Remediation is cheap, independent of the release cycle, and entirely operator-side: rotate the token at globaldatalab.org (My GDL → API Access), update `GDL_API_TOKEN` in `~/.profile` on the server, then scrub the pre-fix lines from `logs/refresh.log` (rotation alone makes the logged value inert, which is the sufficient step; scrubbing is hygiene). Cutting the next release and redeploying closes residue 2 as a side effect.

| Field | Value |
|-------|-------|
| ID | C-324 |
| Tier | 3 — same exposure C-322 was tiered at (a live credential sitting in a server log file), unmitigated: the code fix neither invalidated the leaked value nor reached the deployed version |
| Source | C-322 fix follow-through, flagged as optional hygiene during þing-01 execution (2026-07-28), registered 2026-07-31 |
| Trigger | Whichever comes first: cutting the next tagged release + redeploy (fold rotation into the deploy step), or granting anyone new read access to the server's logs or `views-deploy` home |
| Location | Server `logs/refresh.log` (pre-fix lines), server `~/.profile` (`GDL_API_TOKEN`), `src/datafactory_http/retry.py` (fix, merged 65c3f54, unreleased as of v1.9.0) |

Cross-ref: C-322 (the code fix this is the residual of), ~~C-323~~ (the other credential-at-rest item on the same server, same week), C-88 (who can reach that shell in the first place).
---

### ~~C-323: Five team passwords sit in cleartext at rest on the server pending out-of-band distribution~~ — RESOLVED

**Resolved 2026-08-23.** The operator confirmed the five passwords had been distributed; `~/team_passwords.txt` was `shred -u`'d and its absence verified in the same command. The trigger read *"confirm the file was distributed and deleted"* — both halves are now confirmed, three weeks after it was written and without the snapshot or new shell account that was supposed to prompt it.

**Checked before deleting, not after.** The file was confirmed to be the one this entry describes — 5 lines, all five logins present — using `wc -l` and a name-only `grep`, so **no password value was printed** into a terminal, a transcript or a log. Deleting a file you have not identified is how the wrong thing gets destroyed (~~C-339~~, the same server, three weeks earlier).

**This entry had its own date wrong**, found by the same check: it says provisioning on 2026-07-31 generated the file, but the mtime was **Jul 29 02:19**. An mtime cannot precede the last write, so the passwords were generated on the 29th and only the Caddyfile lines landed on the 31st. Minor, and recorded because a register whose dates are approximate cannot be used to reconstruct a sequence.

**The plaintext had no recovery value, which is what made this easy.** A colleague who loses their password is reissued one — `caddy hash-password`, replace their line, reload (`server_operations.md`, "Add a data user" / "Revoke a data user"). That costs the same whether or not the file exists. Its only capability was *re-reading a live credential*, which is precisely what this entry objected to.


Provisioning five per-user data credentials on 2026-07-31 (dylan, haavard, haakon, martina, sonja — Caddy `basicauth`) generated the passwords into `~/team_passwords.txt` on the server (`chmod 600`, admin's home) so they could be handed out of band; only bcrypt hashes went into the Caddyfile, which is correct. The file is meant to be deleted once the passwords are distributed — until then five live credentials exist in plaintext on a multi-account machine. Exposure is genuinely bounded: `0600` means owner-plus-root only, the passwords are throwaway by design (C-318 already accepts that they cross the wire in cleartext), and they guard courtesy-protected research data. What makes it register-worthy rather than nothing is that it is a *pending* cleanup step with no automatic reminder — a file like this is exactly what survives a year unnoticed and then rides into a provider snapshot or a support session.

| Field | Value |
|-------|-------|
| ID | C-323 |
| Tier | 4 — confidentiality-only, `0600`-bounded, throwaway credentials for shareable data; no correctness, reliability, or data-path impact |
| Source | Team credential provisioning session (2026-07-31) |
| Trigger | Before the next server snapshot/backup or any additional shell account is created, confirm `~/team_passwords.txt` was distributed and deleted (`shred -u`) |
| Location | Server `~/team_passwords.txt` (admin home), `/etc/caddy/Caddyfile` (hashes only — clean), `docs/guides/server_operations.md` "Add a data user" |

Cross-ref: C-318 (the transport these credentials cross), C-97 (the auth model they extend — user count now 6), C-224 (no backup/DR plan — so it is not currently known whether snapshots would carry this file), C-324 (sibling credential-at-rest item, same server).
---

### ~~C-288: No cross-layer schema contract tests — viewpoint column rename silently breaks compilation~~

No test verifies that a viewpoint builder's output Parquet schema matches the compilation layer's input expectations. The viewpoint produces columns like `date_month`, `latitude`, `longitude`, `best`, etc., and compilation reads those exact column names via `CompilationConfig.lat_field`, `lon_field`, `date_field`, and feature names. If a viewpoint builder renames an output column (e.g., `date_month` → `month_id`), compilation would raise `KeyError` at runtime — but no test catches this at the contract boundary. The SHDI and V-Dem paths use `PregriddedCompilationConfig` with `pgid_field`/`month_id_field`, adding a second contract surface. The gap is structural: each layer tests its own inputs and outputs, but no test validates that one layer's outputs are the other layer's valid inputs.

| Field | Value |
|-------|-------|
| ID | C-288 |
| Tier | 2 — silent pipeline breakage; no error until runtime compilation; affects every source path |
| Source | test-review (2026-06-14), Kleppmann perspective |
| Trigger | Developer renames a viewpoint output column without updating compilation input expectations, or vice versa |
| Location | viewpoint builders (`src/datafactory_viewpoint/builders/*.py` output schemas) → compilation configs (`src/datafactory_compilation/compilation_config.py`, `pregridded_compilation.py` input field names) |

Cross-ref: C-287 (assembly channel order — same class of positional/naming fragility at a different boundary), C-258 (conservation not enforced at boundaries — same inter-layer gap theme).

---

### ~~C-289: cell_generator.py has zero characterization tests — spatial backbone unpinned~~

`cell_generator.py` in `datafactory_priogrid` implements `pgid_to_latlon()`, `latlon_to_pgid()`, and `generate_grid()` — the spatial backbone for the entire PRIO-GRID system. These functions determine which geographic coordinates map to which grid cell ID. Despite being foundational, no test pins exact (lat, lon) → pgid mappings. The functions are tested only indirectly through `test_grid.py`'s higher-level tests (cell count, resolution, boundary checks). A change in rounding mode, boundary convention (cell-center vs cell-edge), or floating-point comparison would silently shift every grid placement, corrupting all downstream data. This is a characterization test gap, not a code bug — the functions work correctly today, but their exact behavior is not pinned.

| Field | Value |
|-------|-------|
| ID | C-289 |
| Tier | 3 — no current bug; risk is undetected regression from future modification |
| Source | test-review (2026-06-14), Feathers perspective |
| Trigger | Developer modifies pgid calculation, cell boundary logic, or rounding mode in `cell_generator.py` |
| Location | `src/datafactory_priogrid/cell_generator.py` (`pgid_to_latlon`, `latlon_to_pgid`, `generate_grid`) |

Cross-ref: C-268 (gaul_admin.py zero coverage — same "foundational module with zero characterization tests" pattern).

**Resolved 2026-06-18:** 6 characterization tests added in `tests/test_grid.py::TestGridCharacterization` (#198). Pins cell count, known pgid↔latlon for 5 cities, roundtrip identity for 10 pgids, bbox dimensions, and global coverage bounds.

---

### ~~C-294: Digest computation after lock release in event store~~ — RESOLVED 2026-06-24

| Field | Value |
|-------|-------|
| ID | C-294 |
| Tier | 4 — narrow race window; requires concurrent writes to same store file within milliseconds |
| Source | expert-code-review (2026-06-18), Nygard |
| Trigger | Concurrent pipeline runs on the same source write overlapping consolidated stores — digest returned by `write_store()` may not match the file on disk if another writer intervenes |
| Location | `src/datafactory_consolidation/event_store.py:59-60` (digest computed after `file_lock` context exits) |
| Resolution | Resolved 2026-06-24 (#238). Moved `compute_file_digest(path)` inside the `file_lock` block in `write_store()`. 2 Red tests verify digest matches file contents and changes on rewrite. |

In `write_store()`, the `file_lock` context manager (line 58) releases the lock when its block exits, then `compute_file_digest()` (line 60) reads the file to compute the digest. If a concurrent process acquires the lock and overwrites the file between these two operations, the returned digest describes the new writer's content, not the caller's. The provenance ledger entry would then record a digest that doesn't match what this process wrote. In practice this is unlikely — the lock release and digest computation are microseconds apart, and concurrent single-source runs are operationally rare — but it violates the provenance contract (the digest should describe exactly what was written).

**To resolve:** Move `compute_file_digest(path)` inside the `file_lock` block, or compute the digest from the bytes before writing (avoiding a second read).

Cross-ref: ~~C-267~~ (resolved — event store crash safety characterization tests), ~~C-285~~ (resolved — concurrent pipeline run safety). Part of work package: **Provenance locking**.

### ~~C-295: No timeout on LOCK_EX in file_lock()~~ — RESOLVED 2026-06-24

| Field | Value |
|-------|-------|
| ID | C-295 |
| Tier | 4 — operational annoyance, not data correctness; pipeline hangs visibly |
| Source | expert-code-review (2026-06-18), Nygard |
| Trigger | Pipeline process hangs indefinitely waiting for a lock held by a dead or stuck process whose PID was recycled (stale lock cleanup matched wrong process) |
| Location | `src/datafactory_provenance/digests_and_ledgers.py:156` (`fcntl.flock(fd, fcntl.LOCK_EX)`) |
| Resolution | Resolved 2026-06-24 (#238). Replaced blocking `flock(fd, LOCK_EX)` with non-blocking retry loop (`LOCK_EX | LOCK_NB`), 0.1s poll interval, warning after 5s, `TimeoutError` after 60s (configurable). 3 Red tests verify timeout raises, acquisition after release, and error message content. |

`file_lock()` uses `fcntl.flock(fd, LOCK_EX)` which blocks indefinitely until the lock is acquired. The function includes a 5-minute stale-lock cleanup heuristic (checks lock file age, removes if older than threshold), but `flock()` itself has no timeout — if the stale cleanup doesn't trigger (e.g., lock was recently created by a process that then hung), the pipeline blocks forever with no diagnostic output. Adding `LOCK_NB` with a retry loop and a configurable timeout (e.g., 60 seconds) would convert an indefinite hang into a fail-loud error, consistent with ADR-011.

**To resolve:** Replace the blocking `flock(fd, LOCK_EX)` with a retry loop using `flock(fd, LOCK_EX | LOCK_NB)` + sleep + timeout. Log a warning after N seconds of waiting. Raise `TimeoutError` after the limit.

Cross-ref: C-46 (ledger write idempotency). Part of work package: ~~**Provenance locking**~~ (fully resolved).

---

### ~~C-280: skip.py does not test corrupted provenance.json or .zattrs~~ RESOLVED

Resolved 2026-06-26 (#282). 8 corrupted-input tests added to `tests/test_skip_module.py`: Assembly Beige (empty provenance file raises JSONDecodeError, missing source_digest key returns should_skip=False, null digest values return should_skip=True), Assembly Red (malformed JSON raises JSONDecodeError), Export Beige (empty provenance file raises JSONDecodeError, missing output_digest key returns should_skip=False), Export Red (malformed provenance JSON raises JSONDecodeError, malformed .zattrs raises JSONDecodeError).

| Field | Value |
|-------|-------|
| Trigger | When skip.py is extended to new script types or provenance.json schema changes (trigger rewritten during review-rr 2026-06-24) |
| ID | C-280 |
| Tier | 4 |
| Source | test-review (2026-06-10) |
| Location | `src/datafactory_provenance/skip.py` (`check_assembly_skip`, `check_export_skip`) |

Cross-ref: C-262 (resolved — skip output integrity), ADR-041.

### ~~C-281: No SHDI CIC — only source without governance document~~ RESOLVED

Resolved 2026-06-11. `docs/CICs/ShdiViewpointConfig.md` written with all 10 CIC sections: purpose, non-goals, responsibilities (value range [0,1], step function, NaN for unmapped), inputs/outputs, failure modes (FileNotFoundError, unmapped GDL codes warn+skip), boundaries (ADR-036 skip consolidation, ADR-040 intensive quantity), correct/incorrect usage, and test alignment (green/beige/red).

| Field | Value |
|-------|-------|
| Trigger | Before SHDI pipeline path is extended beyond harvest (consolidation, viewpoint, compilation) |
| ID | C-281 |
| Tier | 4 |
| Source | test-review (2026-06-10) |
| Location | `docs/CICs/ShdiViewpointConfig.md` |

Cross-ref: C-265 (SHDI harvest not wired), C-164 (WET debt — SHDI is pattern instance).

### ~~D-30~~: Config validator extraction depth — utility functions vs declarative specs — Resolved

Martin/Beck advocate extracting simple utility functions (`validate_positive_int(value, name)`) that configs call in their `__post_init__`. Each config retains its `__post_init__` method but delegates to shared validators. This preserves the existing seam, is easy to TDD, and follows the proven extraction precedent (`raster_io.py`, `temporal.py`). Hickey advocates a declarative validation spec where configs declare constraints as data and a single generic validator applies them, eliminating `__post_init__` entirely for standard constraints. The declarative approach is more elegant but harder to reverse: once configs drop their `__post_init__`, re-adding them requires touching every config class. **Recommendation: start with utility functions (lower risk, reversible), promote to declarative specs only if utility approach still feels repetitive at 12+ sources.**

**Source:** Expert code review of C-164 (2026-05-30). Cross-ref: C-07 (frozen dataclass pattern), C-164 (pattern #1).

**Resolution (2026-06-14):** Recommendation accepted: utility functions first. Declarative validation specs deferred until 12+ sources make utility approach feel repetitive. Implementation deferred to WDI sprint.

### ~~D-31~~: Harvest script consolidation — single unified script vs thin delegates — Resolved

Ousterhout argues the 9 harvest scripts should be merged into one deep `harvest.py` with `--source acled|vdem|shdi|...` dispatch via the existing Registry. The scripts are shallow modules (pure boilerplate) and 9 copies of a shallow module is worse than 1. Nygard counters that a single script creates a single failure domain — a bug in shared argparse handling blocks all 9 sources. Feathers proposes a middle path: extract a shared `HarvestRunner` function, but keep source-specific scripts as 5-10 line thin delegates that call it. This satisfies both deep-module design (Ousterhout) and blast-radius isolation (Nygard). **No resolution yet — the middle path (shared runner + thin delegates) appears to be the pragmatic choice, but extraction hasn't started.**

**Source:** Expert code review of C-164 (2026-05-30). Cross-ref: C-164 (pattern #8), C-230 (script layer zero tests).

**Resolution (2026-06-14):** Middle path accepted: shared HarvestRunner function with source-specific scripts as thin delegates. Satisfies both deep-module design (Ousterhout) and blast-radius isolation (Nygard). Implementation deferred to WDI sprint.

### ~~D-32~~: `assembled` flag vs removing features from partially-integrated sources — Resolved #105

**Positions:**

- **Add `assembled: bool` to `SourceEntry`** (#103 proposal): SHDI keeps its features in the registry but gets `assembled=False`. `get_all_features()` filters by default. Pro: registry remains a planning document; features are declared even before code exists. Con: adds a second source of truth (flag vs filesystem); flag can drift from reality; every `get_all_features()` caller must understand the default.

- **Remove SHDI features and phantom downstream entries** (Martin, Hickey, Kleppmann): Delete SHDI's `features` tuple and the SHDI Viewpoint / SHDI Compilation entries from `PIPELINE_SOURCES`. Re-add when code exists. Pro: zero code changes to `get_all_features()`; registry stops lying; simpler. Con: registry loses its planning role; source exists in registry with no features (confusing?).

- **Create separate function `get_assembled_features()`** (Kleppmann): Leave `get_all_features()` unchanged (returns all 79). Add a new function for consumers that need only assembled features. Pro: no breaking change, explicit semantics. Con: two functions for overlapping concepts.

**Key tension:** Is the source registry a planning document or a deployment document? The `assembled` flag says both; removing features says deployment-only. The answer determines whether future sources should be declared before or after their code is written.

**Source:** expert-code-review (2026-06-03). Cross-ref: C-235, D-30 (config validator depth).

### D-33: Pipeline-path information — registry field vs standalone mapping vs convention

**Positions:**

- **Add `pipeline_path` field to `SourceEntry`** (Ousterhout, GoF): An enum or literal `"event" | "raster" | "static"` on the harvest-level entry. One source of truth. `generate_status.py`, `test_operational_integration.py`, and future tools derive behavior from it. Pro: eliminates information leakage across 4 files. Con: registry grows; pipeline path is a reporting/operational concern, not a data-model concern.

- **Keep as standalone mapping in `generate_status.py`** (plan proposal, WET-before-DRY): The status page script owns its own mapping. Extract to registry only when a second consumer needs it. Pro: keeps registry simple; one consumer, one mapping. Con: mapping will drift; `test_operational_integration.py` already needs the same information and hardcodes its own version.

- **Derive from conventions** (Hickey): Standardize artifact paths (`data/compiled/{source_id}/grid.npy`). The status page probes predictable paths instead of maintaining a mapping. Pro: zero maintenance; self-healing. Con: requires all sources to follow the convention (they currently don't); retrofit cost.

**Source:** expert-code-review (2026-06-03). Cross-ref: C-236 (artifact mapping maintenance), C-164 (cross-layer WET).

### ~~D-34: Provenance enforcement location — library gate vs pipeline gate vs both~~ — RESOLVED

Resolved 2026-06-10 (review-rr strategic curation). Both approaches implemented: library-level digest gates in `datafactory_provenance/skip.py` (ADR-041: `check_assembly_skip`, `check_export_skip`, source-digest verification in `export_zarr.py` and `generate_consumer_data.py`), and pipeline-level gates via EXIT trap status page and health check step in `refresh_pipeline.sh`. The Hickey position ("both, separated") was adopted in practice. C-253 (the concrete concern) is resolved.

| Field | Value |
|-------|-------|
| ID | D-34 |
| Source | expert-review (2026-06-08), derived-artifact drift audit |
| Perspectives | Martin/Ousterhout (library gate), Nygard (pipeline gate), Hickey (both, separated) |
| Resolution | Resolved. Both approaches adopted: library gates (ADR-041, commit 975b401) + pipeline gates (EXIT trap, health check). |

Cross-ref: ~~C-253~~ (resolved — the concrete concern), C-147 (no pipeline orchestrator — related structural gap).

---

### D-35: Test scope — exhaustive verification vs minimum viable testing

| Field | Value |
|-------|-------|
| ID | D-35 |
| Source | expert-method-review (2026-06-08), data soundness audit |
| Perspectives | Betancourt/Gelman (exhaustive computational faithfulness — verify every intermediate representation against the DGP, posterior predictive checks at each boundary), Hyndman (minimum viable testing — count conservation at boundaries plus known-answer tests on synthetic data is sufficient; exhaustive checking costs more than the bugs it catches), McElreath (generative model — write a DGP simulator and test the pipeline against synthetic data with known answers; covers both camps) |
| Resolution | Unresolved. Recommendation from audit: start with minimum viable testing (count conservation at all layer boundaries, digest gates on derived artifacts), then add generative/synthetic tests for the highest-risk paths (ACLED dedup, UCDP survivorship). Exhaustive per-cell verification is infeasible at 259k cells × 456 months. |

Cross-ref: C-256 (no testable definition of data soundness), C-258 (count conservation gaps at consolidation/viewpoint). Part of work package: **Data soundness**.


### ~~D-36: Skip decision location — inline in script vs. provenance package function~~

| Field | Value |
|-------|-------|
| ID | D-36 |
| Source | expert-code-review (2026-06-09), Martin/Ousterhout vs Beck/Hickey |
| Perspectives | Martin/Ousterhout (extract to `datafactory_provenance` — the 5-location WET pattern crossed the abstraction threshold; the provenance.json schema is leaked to all consumers; a `should_skip()` function with a clean interface would concentrate the complexity), Beck/Hickey (premature — only 2 scripts use skip today; the user's WET-before-DRY preference says write 3 times before abstracting; extracting a broken pattern is worse than duplicating a broken pattern; fix C-259/C-260/C-262 first, then extract) |
| Resolution | **Resolved 2026-06-09.** Followed the Beck/Hickey recommendation: fixed correctness gaps (C-259, C-260, C-261, C-262) first, then extracted to `datafactory_provenance/skip.py` with `check_assembly_skip` and `check_export_skip`. Martin/Ousterhout were right about the threshold (5 locations); Beck/Hickey were right about the order (fix then extract). Both sides vindicated. See ADR-041. |

Cross-ref: C-164 (WET debt — digest comparison is pattern #9), C-259/C-260/C-262 (correctness gaps that should be fixed before extraction). Part of work package: **Artifact consistency**.


### D-37: Code identity in skip decisions — include git hash or not

| Field | Value |
|-------|-------|
| ID | D-37 |
| Source | expert-code-review (2026-06-09), Hickey vs Nygard |
| Perspectives | Hickey (the skip logic conflates data identity with code identity — a bug fix to assembly code would be masked by unchanged input digests; a `code_version` field in provenance.json decomplects the two concerns), Nygard (adding code version creates operational cost — every code deployment invalidates the skip cache, defeating the feature; documentation changes and unrelated fixes would trigger unnecessary rebuilds; the false-negative cost is already manageable) |
| Resolution | Unresolved. Pragmatic middle ground proposed: hash the specific script file (`sha256sum assemble_grid.py`) rather than the repo HEAD. This catches assembly code changes without invalidating on unrelated commits. Not blocking for initial ship — acceptable to defer. |

Cross-ref: C-259 (skip completeness — same skip logic), D-36 (skip decision location — same feature). Part of work package: **Artifact consistency**.

### D-38: Script extraction timing — when does WET in scripts/ cross the extraction threshold

| Field | Value |
|-------|-------|
| ID | D-38 |
| Source | expert-code-review (2026-06-18), Martin vs Feathers vs Beck |
| Perspectives | Martin (scripts/ has crossed the extraction threshold — 14 scripts averaging 200+ lines, with repeated argparse/logging/EXIT-trap patterns; extract now to prevent accidental behavioral drift between copies), Feathers (scripts are the seams that make the system testable — if extraction breaks the seam, the characterization tests lose their anchor; extract only when the next functional change touches 3+ scripts simultaneously), Beck (wait for the WDI sprint — that's the 3rd instance of the pipeline script pattern, which triggers the WET-before-DRY rule; extracting before the 3rd data source risks encoding an abstraction that doesn't generalize) |
| Resolution | Deferred by design (2026-06-24, #239). All three perspectives have merit. D-31 resolved the harvest-script subset (shared HarvestRunner + thin delegates). Pipeline scripts are the next candidate. WDI sprint provides the 3rd pipeline script instance to validate the abstraction — extraction before that risks encoding an abstraction that doesn't generalize. Revisit when WDI pipeline script is implemented. |

Cross-ref: D-31 (resolved — harvest script consolidation), C-164 (WET debt), C-230 (resolved — script layer tests). Part of work package: **WET-before-DRY**.

### D-39: Viewpoint builder abstraction — Protocol extraction vs explicit repetition

| Field | Value |
|-------|-------|
| ID | D-39 |
| Source | expert-code-review (2026-06-18), GoF vs Hickey |
| Perspectives | GoF (the 6 viewpoint builders — UCDP annual, UCDP candidate, ACLED, GHS-POP, GHS-BUILT-S, V-Dem, SHDI — share a common Template Method shape: read consolidated/raw, apply temporal alignment, write viewpoint Parquet. A `ViewpointBuilder` Protocol with `build(config) -> ViewpointResult` would enforce the contract and let composition tests verify new builders automatically), Hickey (the builders are simple-and-boring; a Protocol adds a layer of indirection that conflates the interface with the implementation. Each builder's build function already has a clear signature. Extract a Protocol only when the 7th builder arrives and proves the need — adding indirection to working code to satisfy an aesthetic principle is the wrong trade-off at this scale) |
| Resolution | Unresolved. With 7 builders now (6 existing + SHDI), the threshold for extraction is approaching. But each builder has genuinely different inputs (Parquet vs GeoTIFF vs CSV) and different temporal semantics, so a Protocol would need to be very thin. Defer until builder count reaches 8 or a consumer needs to iterate all builders programmatically. |

Cross-ref: D-30 (resolved — config validator extraction), C-07 (frozen dataclass pattern), C-164 (WET debt). Part of work package: **Viewpoint architecture**.


### D-40: DGP check module placement — source-agnostic `event_validation.py` vs per-source definitions

| Field | Value |
|-------|-------|
| ID | D-40 |
| Source | expert-code-review of sprint issues (2026-06-19), Martin vs GoF |
| Perspectives | Martin (`event_validation.py` docstring declares "No knowledge of specific data sources" — adding ACLED event-type enums and UCDP date_prec ranges violates this contract), GoF/Kleppmann (Strategy pattern: define DGP checks as callables per source module, inject into a source-agnostic `validate_dgp_assumptions()` framework in `event_validation.py` — framework stays source-agnostic, checks live in source modules), Hickey (the checks are pure data — a list of callables — and should be defined close to the source they describe, not in a shared module that becomes a magnet for source-specific knowledge) |
| Resolution | Unresolved. All perspectives converge on: framework function in `event_validation.py`, check definitions in per-source modules (e.g., `ucdp_annual.py`, `acled.py`). Sprint issue #212 should follow this pattern. |

Cross-ref: C-257 (no input data validation), D-35 (test scope). Part of work package: **Data soundness**.

---

### ~~D-41: OutputFormat vocabulary home — datafactory (chosen) vs views-frames (rejected)~~ — RESOLVED

| Field | Value |
|-------|-------|
| ID | D-41 |
| Source | Multi-expert design review of #116 solutions (2026-07-21), Kleppmann vs Martin/Hickey |
| Perspectives | Kleppmann (views-frames is the dependency-light shared package both sides already depend on — one contract home, cheap imports for every consumer), Martin/Hickey (`OutputFormat` names datafactory's `load_dataset` return shapes — placing it in views-frames couples the platform's stable leaf to one producer's API vocabulary; wrong dependency direction per SDP/SAP) |
| Resolution | Resolved 2026-07-21 by ADR-050: vocabulary stays in datafactory (`output_format.py`); the no-install consumer path is `contract.json`, not a views-frames import. views-frames owns the byte-level layout spec (views-frames#200). Revisit condition: `OutputFormat` provably becomes multi-producer platform vocabulary. |

Cross-ref: ADR-050, #116, epic #342, views-frames#200. Part of work package: **Consumer contract**.

### ~~D-42: Home of the pandas adapters — stay in datafactory (chosen) vs relocate to views-pipeline-core (rejected)~~ — RESOLVED

| Field | Value |
|-------|-------|
| ID | D-42 |
| Source | Operator proposal during epic #376 (2026-07-31): "the more we can consolidate pandas in pipeline-core, the less chance of conflict" |
| Perspectives | **For relocation:** the platform is phasing pandas out; concentrating every pandas-touching module in the one repo that still needs the legacy tier reduces the number of places that must be reasoned about, and pipeline-core is the only consumer of both DataFrame formats. **Against:** (1) it breaks the published ADR-050 consumer contract — `load_dataset(output_format="dataframe")` returning a DataFrame is `CONTRACT_VERSION 1.0.0`, on PyPI since 1.9.0, so relocating the implementation means `load_dataset` can no longer honour those formats and every consumer call site changes; (2) `grid_to_country_month` is not a format converter — it enforces ADR-040 conservation and ADR-048 intensive/extensive rules read from *our* source registry, and moving it lets those semantics drift from the declarations that drive them; (3) it does not reduce version votes, which is the actual conflict mechanism — datafactory stopped voting when pandas became an extra (#378), and moving code changes no vote; (4) views-bayesian imports `datafactory_adapters` directly (`scripts/fetch_data.py`) for the pandas-free FeatureFrame path, so relocating the package would drag the clean path into pipeline-core, and relocating only the two pandas functions would split a coherent module across repos. |
| Resolution | Rejected 2026-07-31. The adapters stay. The correct end state for the pandas tier is **deletion, not relocation** — when the frame-native migration completes and nobody requests `dataframe`, the two modules and the extra are removed together. Story #379 made that cheap by splitting the frame-native converter out of the legacy file, so deletion is `rm` rather than surgery. **Revisit condition:** the consumer contract breaks for unrelated reasons (a `CONTRACT_VERSION` major bump would be the natural moment), or pipeline-core becomes the sole consumer of both formats *and* the frame-native path has left `datafactory_adapters`. |

Cross-ref: C-326 (why the extra exists), ADR-050 (the contract this would break), ADR-040/ADR-048 (the semantics that belong beside the registry), epic #376.

---

### C-336: Governance docs drift against a world that changed in another repository

**Source:** Full base-docs audit (2026-08-02, #402 item 5) — all 54 ADRs and 34 CICs checked against the code as it exists.

**Trigger:** **Before citing code in any ADR or CIC.** Cite the symbol (`get_ucdp_token()` in `ucdp_annual.py`), never the line (`ucdp_annual.py:132-142`). And before deleting a cross-repo reference as stale, open the sibling repo — one that looked dead was not.

**Location:** `docs/ADRs/006_intent_contracts_for_non_trivial_classes.md`, `docs/ADRs/010_gridconfig_spatial_only.md`, `docs/CICs/grid_to_country_month.md`, and eight other ADRs. Guarded by `tests/test_docs_citations.py`.

**Addendum 2026-11-24 — an ADR names one implementation where there are two.** ADR-026's implementation notes cite `_resolve_storage_options()` in `backends_zarr.py` as *"the netrc implementation"*. There are two: that one, and `get_last_valid_month_id()` in `defaults.py`. They use different HTTP libraries, and the credential invariant documented for one is false for the other — measured, and registered as C-375. This is the same mechanism as the entries below, with a sharper consequence: the single-implementation phrasing is why nobody looked at the second path for seven months. The citation guard cannot catch it, because the symbol it names does exist; what is wrong is the definite article.

**Addendum 2026-08-10 — it happened in this file.** The "mechanisms that fail green" cluster's prose said *"three of the eight"* and *"cheaper than eight separate ones"* while the table below it held nine entries, and then ten. Nothing failed: the header count and the per-tier sums are guarded, the **prose** is not. Found by `/code-review medium` on #431 — an agent counting rows, not a test. The counts there are now deliberately qualitative, because a tally no guard protects is a claim that will go stale again. Registered here rather than as a new concern: same mechanism, new location.

**Second addendum, 2026-08-10 (#432) — the same shape, in a guard rather than in prose.** `tests/test_heartbeat_secret.py` was written to assert that the heartbeat URL never reaches curl's argv. It went through three versions before it asserted that. v1 checked *"the line contains both `curl` and `HEARTBEAT_URL`"* and failed against the **fixed** script, because `printf … | curl …` legitimately puts both on one line. v2 checked *"the literal `HEARTBEAT_URL` appears after `curl`"* and passed a two-line reintroduction of the exact defect — `FAIL_URL="$HEARTBEAT_URL/fail"; curl "$FAIL_URL"` — caught by review, not by the author. v3 tracks assignment to a fixpoint; its first regex anchored at column 0 and matched no indented assignment, so the hardening itself did nothing until drilled. **A guard is a claim about a property, and the claim is usually narrower than the property.** Only running it against states it was *not* written for tells them apart — three times here, and all three gaps failed green.

**Fourth addendum, 2026-11-21 (#607) — the same mechanism in this register's own trigger fields.**
C-368 sat at Tier 1 for nine days because its trigger said the proving guards *"skip in CI until
#550 lands"* and #550 had closed the same day the clause was written. That is this entry exactly:
true when written, false later, nothing failing in between — a third copy-site after code citations
and config values. It is not isolated. C-356's trigger named a downstream test that could not fire,
with the clause copied into C-364's and C-366's (changelog, 2026-11-10); C-88's 2026-07-31 addendum
records its own trigger firing unnoticed; C-322's residual records three clauses standing false for
three weeks. **The merged remedy therefore gains a third clause: state the condition, never the
issue number — an issue number is a pointer to a condition, and the pointer outlives the condition.**
No guard is proposed. `tests/test_docs_citations.py` scans `docs/` only, and this file has twice
declined a register-grep gate on the grounds that fourteen test modules already read it and each new
gate sits on the path of every future edit.

**Fifth addendum, 2026-11-21 — a document's body outliving its own amendment, four times in one day.**
The house convention is to amend rather than rewrite: an ADR keeps its Decision and adds a dated
amendment, an entry here keeps its narrative and adds a correction header, a retired viewpoint
profile stays in `profiles.py`. The convention is right — a document that quietly drops its premise
stops being a record. The cost is that **the top of every such document describes a world that may
have ended, and the sentence saying so is at the bottom, or in another file.** On 2026-11-21 four
claims were stated to the operator or to a peer session from the top of a document and were false at
the bottom of it: ADR-018's serving blind spot (closed by ADR-051's 2026-08-03 amendment and
~~C-335~~, now C-373); C-366/C-364/C-367's figures (measurements of `production_parity`, retired
2026-11-10 — and C-367's *own body* says so while its summary row did not); C-224's "35 versions no
longer available"; and C-370's "until #550 lands". **Two of the four were corrected in the entry body
and left standing in the Open Items Summary row** — this file states every open concern twice, and
only the long form gets fixed. The remedy clause gains a fourth: *correct the row and the entry in
the same edit, or neither.* And for readers: an ADR's Decision is not a statement about today until
its amendments have been read.

**Third addendum, 2026-11-21 — ~~C-349~~ merged in (`/review-rr strategic`).** C-349 was *"a config value restated in prose has nothing binding it back"*: from 2026-05-18 to 2026-08-13 `hetzner_deployment_guide.md` said *"Install Python 3.10+"* while `pyproject.toml` declared `>=3.12`, so following the guide produced an environment in which this package could not be installed at all. Neither document was wrong on its own terms; they were never compared. That is this entry's mechanism exactly — true when written, false later, nothing failing in between — differing only in what was copied: C-336 is about **code citations**, C-349 was about **config values**. The merged remedy is the same editorial rule in two clauses: *cite the symbol, never the line; and link to the declaration, never restate its value.* C-349's own finding about why the obvious instrument is wrong is retained, because it generalises: a test that greps docs for a version string and compares it to the floor would be a C-320 machine, since prose legitimately names other versions throughout this repository — historical entries, changelog drills, the ADR-030 amendment — and a guard that cannot tell a stale instruction from an accurate history reddens constantly and stops being read. One restatement is accepted deliberately: `hetzner_deployment_guide.md` §1.3 names an interpreter because that number selects the raster fork (C-348) and must be pinned rather than derived.

The audit found three distinct drift mechanisms, all fixed here.

**1. Line-number citations rot silently.** Ten `file.py:NNN` references across the ADRs. Three were already wrong: ADR-026 cited `ucdp_annual.py:132-142` for `get_ucdp_token()` and line 132 had become blank; ADR-040 cited a line in `grid_compilation.py` that is now empty. Nothing detects this, because a line number is still syntactically valid when it points at whitespace. All ten replaced with symbol names — views-frames reached the same conclusion independently (their #212).

**2. A sibling repository deleted a package we cite.** ADR-006 and ADR-010 describe `GridConfig`, `TemporalConfig` and `SpatioTemporalGrid` as coming "from `lab_grid/config.py`". That package lived at `views-metric-lab/src/lab_grid/` and **was deleted** in their commit `6e1a34d` ("remove redundant data modules, add FeatureFrame consumer bridge"). ADR-010 even asserts "the metric lab's `lab_grid/config.py` is not modified (it remains as-is for the lab's own use)" — a sentence about another repo's state that stopped being true without anything here failing. Kept and annotated rather than deleted: an ADR that quietly drops its own premise stops being a record of a decision.

**3. A citation that excuses its own absence never gets fixed.** `grid_to_country_month.md` read "Tests in `tests/test_grid_to_country_month.py` (if present)." That file has never existed; the tests are in `test_country_month.py`. The hedge is why it survived — a claim qualified into unfalsifiability cannot be wrong, so nobody corrects it.

**The near-miss worth recording.** `audit_data_parity.py` and `config_queryset.py` were on the stale list until checked: both exist, in `views-models/models/bright_starship/`. Deleting them would have been the C-330 error — *absence in this repo read as absence in the world* — committed inside the audit written to catch that class of error. The new guard therefore does **not** assert that every referenced path exists; a guard that cannot distinguish "gone" from "elsewhere" teaches people to delete true references.

**Also fixed:** `load_dataset` had no CIC. Thirty-two contracts existed, all for config dataclasses — the classes that are easy to describe — while the one surface ADR-050 declares a *public contract*, and that every downstream model calls, had none. Written, including the `storage_options` seam added in v1.10.0.

Tier 4: no correctness or reliability impact; the cost is a reader trusting a citation that no longer resolves. Not lower, because this is the **fourth** instance in a week of the same failure — the phantom "9 sources" (C-164), the logrotate path pointing at a directory the pipeline left (C-330), ADR-026's "Public GitHub is safe" (#391), and now this. The pattern is durable enough to deserve a standing entry.

Cross-ref: C-164 (uncountable unit), C-330 (inference from repo contents), C-335 (ADR-051), ADR-006, ADR-050. GitHub: #402.

---

### C-338: Freshness detection lives in a scheduled workflow, not the monitoring vendor

**Source:** Monitoring follow-through (2026-08-03), residual of ~~C-335~~.

**Trigger:** **If notice of stale data ever needs to be prompt**, or if the Better Stack plan is upgraded. Then move the content check into a keyword monitor and retire the workflow — matching the per-cell status attributes, **not** page text, for the reason in C-335's resolution.

**Location:** `.github/workflows/serving-freshness.yml`, `docs/guides/monitoring.md` §5, ADR-051 (2026-08-03 amendment).

ADR-051 specified two external checks. Availability is a Better Stack monitor. Freshness could not be: keyword matching is a paid feature on that vendor, and paying was declined in favour of a scheduled GitHub Action.

That is a real difference in guarantee, not just a difference in implementation:

| | Availability | Freshness |
|---|---|---|
| Runs on | Better Stack probes | GitHub Actions |
| Interval | 3 minutes | daily, and GitHub may delay `schedule` under load |
| Reaches you by | e-mail | a GitHub issue |

So notice of stale data can slip a day or more, and arrives somewhere you have to look rather than somewhere that interrupts you. Tier 4 because the consequence is **late notice of stale data, not wrong data** — consumers still receive whatever the last good run produced, and ADR-047's coverage warnings still fire in `load_dataset`.

The upgrade path is written down in `docs/guides/monitoring.md` §5 so the decision is ready-made rather than re-derived: keyword monitor first, then phone escalation, then multi-region.

Cross-ref: ~~C-335~~ (the gap this is the residual of), C-320 (why none of this blocks a merge), ADR-051, ADR-038. GitHub: #401.

---

### ~~C-341: Deploy gates only run where someone types pytest~~ — RESOLVED

**Source:** v1.9.0 → v1.11.0 post-mortem (2026-08-03), as the residual of ~~C-320~~'s fix.

**Trigger:** **When adding a new deploy gate, or when relying on one for release assurance.** Ask whether it can answer in CI. If it cannot, say so in its skip message and give it an out-of-band runner — otherwise it assures only the person who happens to run the suite.

**Location:** `tests/test_falsification_deploy_v160.py`, `tests/test_falsification_deploy_v160_r2.py`; `.github/workflows/release-topology.yml` (the one gate that now has a runner).

C-320 was that these gates failed in CI — shallow checkout cannot answer `git merge-base`, and there is no `gh` auth — leaving CI red on every branch. The fix was right: skip with a reason where the environment cannot answer, rather than fail. The consequence was not examined at the time. **They now run nowhere except a local suite.**

The cost is measurable. After v1.10.0 the `main`/`development` divergence went undetected for four hours, and was found by accident when the full suite happened to be run. It had been silently true after **every** prior release.

Partially mitigated 2026-08-03: `release-topology.yml` runs the topology gate daily with `fetch-depth: 0`, and opens one reusable issue. The others — stale release branches, version-not-already-tagged, issue hygiene — remain local-only.

**Tier 4:** no correctness impact. What is lost is timeliness of bookkeeping errors, and those are recoverable whenever they are found.

**Note the shape rather than just the instance.** A guard that cannot run in the environment where it matters is a guard that reports on the runner's discipline, not on the repository. C-337's floor-versus-lock check has the same property today: it is a rule nobody executes.

**NARROWED 2026-08-11 (#424) — most gates now have a runner; one genuinely still does not.**

`release-topology.yml` (display name **Release hygiene**) now runs the gates that can answer on a schedule, with `GH_TOKEN` and full history:

| Gate | Before | Now |
|---|---|---|
| main ancestor of development | shell check only | shell check **plus** the pytest gate |
| back-merge is conflict-free | nowhere | **runs** — the shell check never did this |
| remote stale release branches | local only | **runs** |
| issue hygiene | local only | **runs**, with `GH_TOKEN` |
| local-clone branch hygiene | local only | **skips on CI, by design** |
| version-not-already-tagged | local only | **still nowhere** |

Two classes are deliberately absent from that table rather than forgotten:
`TestF7ProductPlanCurrency` and `TestDF2ReleaseGuideCompleteness` read only files, so they already
run in the ordinary PR suite and never needed a scheduled runner. The table covers gates that
require a *deploy environment* — git history, a token, or a real clone.

**Two things had to be measured rather than assumed**, and both would have produced a silent non-check:

1. `actions/checkout` leaves exactly **one** local branch, so the gates' bare `git merge-base --is-ancestor main development` exits **128** and they skip themselves — *even at `fetch-depth: 0`*. Verified in a simulated runner checkout. Two `git branch -f` lines fix it, and `tests/test_ci_gates.py` asserts they precede the gate step.
2. The local-clone branch gate would have **passed trivially** on a runner rather than skipped — claiming coverage it did not have. It now skips with a reason, per this file's C-320 idiom.

**RESOLVED 2026-08-11 (#425) — the residue is gone, by deletion rather than by a runner.**

The residue was `TestF1VersionBumped::test_version_not_already_tagged`, unconditionally `xfail`. #425 established *why* it could not simply be un-xfailed: version is bumped only at release time, so between releases the version is always a tag that exists, and the assertion is false for the entire inter-release period. Measured in both states — XFAIL when tagged, XPASS when not, **exit 0 either way**.

It was asking a question repo state cannot answer. Deleted, and replaced by the two halves that *are* answerable: `TestVersionMatchesItsTag` (if HEAD is on a tag, the version must equal it — drilled to a real failure) and an **unskippable** guard in `publish_package.yml` comparing `github.ref_name` to the version before the build.

**Four sibling copies of the deleted assertion survive** in three other deploy suites, using a conditional `xfail` that is circular rather than merely inert. Registered as **C-346** rather than swept up here — they are cleanup, not a gap, because the replacement now exists.

Cross-ref: ~~C-320~~ (the fix whose residual this is), C-337 (same "nobody runs it" property), C-340, ~~C-342~~ (resolved by the same PR). GitHub: #402 item 4, #424. Part of work package: **Test infra**.

---

### ~~C-342: A stale committed `uv.lock` is invisible — every command that reads it also silently rewrites it~~ — RESOLVED

**Source:** investigation while building the C-337 regression guard, epic #421 Story 1 (2026-08-08). Verified empirically, not inferred.

**Trigger:** **When editing `[project].dependencies` and committing without running `uv lock`** — the working tree self-heals, so nothing tells you the committed lock is now stale. Also whenever anyone reasons from `uv.lock` about what an environment resolved.

**Location:** `uv.lock`; `.github/workflows/ci.yml` — the `uv sync` step in the `lint`, `typecheck`, `test` and `import-enforcement` jobs (named rather than cited by line, because line citations rot — C-336).

**What happens.** `uv sync` re-resolves and **rewrites `uv.lock` in place** whenever `pyproject.toml` has moved. Every CI job that needs Python runs it first — three on a PR to `development` (`lint`, `typecheck`, `test`; `import-enforcement` is gated to `main`, and `docs` is bash and needs no `uv`). So a pull request whose committed lock does not match its committed `pyproject.toml` goes green: CI repairs the lock in its own checkout, tests the repaired version, and throws it away. The stale lock stays in git, unremarked.

**Verified, not assumed.** Adding a dependency to `pyproject.toml` without re-locking (output elided at `...`):

```
$ uv lock --check
Resolved 54 packages in 46ms
The lockfile at `uv.lock` needs to be updated, but `--locked` was provided.
To update the lockfile, run `uv lock`.
$ uv sync
... Uninstalled 1 package ... Installed 1 package
$ git diff --stat uv.lock
 uv.lock | 2 ++
```

**Why it matters, and why only Tier 3.** No consumer is affected: PyPI wheels carry `pyproject.toml` metadata, not the lock, so an installer never reads it. What is lost is the lock's one job — being the reproducible record of what was resolved. A stale lock means the committed artifact describes an environment nobody ran, and a reviewer reasoning from it reasons from fiction. No data corruption, no wrong numbers, recoverable by one command.

**Also worth stating plainly:** this weakens the guard that found it. `tests/test_dependency_floors.py` reads the committed lock. In practice both CI and `uv run` refresh it before pytest starts, so the test reads a real resolution — but that is a property of how the suite is invoked, not of the file, and it would stop being true under `uv sync --frozen`.

**The instrument is `uv lock --check` in CI, not a test.** A pytest reading `tomllib` cannot see this: by the time pytest runs, the lock has already been repaired. Deliberately **not** fixed in Story 1 (#422), whose scope is a test file. Proposed for Story 3 (#424), which is the story about giving gates somewhere to run other than one laptop.

**RESOLVED 2026-08-11 (#424).** `uv lock --check` runs in `ci.yml`'s **`test` job**, before `uv sync`. Drilled both directions: clean tree `rc=0`; a dependency added to `pyproject.toml` without re-locking `rc=1`, with the message *"The lockfile at `uv.lock` needs to be updated"*; re-locked `rc=0` again.

**The ordering is the whole fix, and it is guarded.** After `uv sync` the check would inspect a lockfile CI has already repaired and pass unconditionally — a green tick verifying nothing. `tests/test_ci_gates.py` asserts the position, and was drilled by moving the step and by deleting it.

**Why this one blocks a PR when the deploy gates deliberately do not.** Those redden for reasons unrelated to the change under review — a diverged `main` is *correct* between a release and its back-merge — which is C-320. This reddens only when the pull request itself left the lock stale: its own fault, fixable inside it with one command. The distinction is stated in the workflow comment so nobody has to re-derive it.

**Confirmed on its own change.** This PR adds `pyyaml` to the dev group for `test_ci_gates.py`; `uv lock --check` was run after re-locking and agreed.

Cross-ref: C-337 (the floor-versus-lock concern this sits beside — same file, different failure), C-341 (narrowed by the same PR), C-336 (an artifact true when written and false later). Part of the **mechanisms that fail green** cluster. GitHub: #430, resolved in #424.

---

### C-343: Writing the deploy tag is not deploying — the server ran v1.10.0 for five days while every signal said v1.11.0

**Source:** direct observation on the production host, 2026-08-08, during epic #421. Not a code reading — the operator ran the commands and pasted the output.

**Trigger:** **At the next release.** Deploy with all four blocks from `server_quickref.md`; the fourth is the verification that the three sources agree — tag file, `git describe --tags`, installed distribution. A release that changes `scripts/refresh_pipeline.sh` or any dependency is the acute case.

**Location:** `scripts/refresh_pipeline.sh` (deployment-gate header comment, and the `git checkout "$DEPLOY_TAG"` in the deployment gate), `docs/guides/server_quickref.md` §"Deploy a new version".

**Observed.** On 2026-08-08 the production host reported:

```
~/.views-deploy-tag           v1.11.0
git log -1 --decorate         d72602b (tag: v1.10.0)      <- five days stale
site-packages/views_frames-   1.0.0.dist-info             <- the frozen version C-337 was about
git fetch --tags              * [new tag] v1.11.0         <- the tag was not even present
```

Three sources of truth, all disagreeing, no error anywhere. v1.11.0 shipped on 2026-08-03 **for the sole purpose of raising the views-frames floor** — and the floor was still 1.0.0 on the box.

**Why it happened.** Two documents describe deploying, and they contradict:

| Source | Says |
|---|---|
| `refresh_pipeline.sh` header | *"To deploy a new version: update `~/.views-deploy-tag` on the server."* |
| `server_quickref.md` §Deploy | tag file **plus** `git fetch --tags && git checkout <tag>` **plus** `uv sync` |

The wrong one is the one a person reads while inside the file they are editing. Corrected in the same PR as this entry.

**Why the in-script checkout does not rescue it — tested, not reasoned.** `refresh_pipeline.sh` runs `git checkout "$DEPLOY_TAG"` while bash is executing that same file. A throwaway repository was built to see what bash actually does, at 31 KB — nearly triple the real script's 11,592 bytes at v1.11.0 (this PR's own comment fix grows it to 12,385 — the anchor is the tag, not "current", precisely so the number cannot rot):

```
start: I am V1
TAIL EXECUTED FROM: V1        <- V2 was checked out at line 3 and never executed
```

Bash buffers the script and does not re-read it; git writes in place (inode unchanged), so a *large enough* script could in principle splice, but at this size it simply runs the old body to completion. Two consequences:

1. A change to `refresh_pipeline.sh` itself takes effect **one run later** — on a monthly cron, one month.
2. `uv sync` is never invoked by the pipeline at all, so a dependency change **never** lands, however many times it runs.

**Tier 2, and the justification is required.** Not Tier 3: this is not a maintainability cost, it is the server running code nobody believes it is running, with no error at any point — the status page is green, the heartbeat pings, the tag file reads correctly. Not Tier 1: it does not itself corrupt data. What it does is **silently prevent fixes from landing**, which converts every future correctness fix into a fix that may or may not be in effect. The trigger is not hypothetical — it fires at the next release, and epic #421's own Story 2 (#423) ships a `refresh_pipeline.sh` change, precisely the class that lags.

**Blast radius on this occasion was small, and saying so matters.** `git diff v1.10.0..v1.11.0` spans 31 files, but **no `src/` file and no pipeline script**; outside `docs/`, `reports/` and `tests/` it is only `pyproject.toml`, `uv.lock` and three GitHub workflows that never run on the host. Production imports four non-estimator symbols from views_frames and no estimator, so no number was wrong. Consumers were never exposed: the published PyPI wheel carried the correct floor throughout. The damage was to what we could *claim*, not to what we produced.

**Remediated 2026-08-08** by running the three documented steps; `uv sync` moved views-frames 1.0.0 → 1.10.2 and views-datafactory 1.10.0 → 1.11.0, and `FeatureFrame` was imported on the host afterwards to confirm the ten-minor-version jump is clean. The entry stays **open** because nothing prevents recurrence.


**Update 2026-10-13 — the fix reached two of six copies, and the four it missed are the ones an operator reads.** Found by the operator asking, before deploying v1.14.0, whether a one-line tag write was really the procedure. It was not, and the reason the question had to be asked is that #431 corrected `scripts/refresh_pipeline.sh` and `docs/guides/server_quickref.md` and stopped there. Four further copies of the one-step claim were still live:

| Document | What it said |
|---|---|
| `docs/guides/hetzner_deployment_guide.md` §"How to deploy a new version" | the tag file, then *"That's it."* — **and this is the file `refresh_pipeline.sh` itself points to "for full detail"** |
| `docs/guides/server_operations.md` §"Deploy a new version" + the summary table | local `git tag && git push`, then the tag file, then run the pipeline |
| `docs/ADRs/022_tag_based_deployment_gate.md` §Consequences + §Deployment Procedure | *"One-line rollback"* as a claimed **benefit**; three-step deploy with no checkout and no `uv sync`; a Verify block listing the tag file and `git describe` but **not the installed distribution** — the one of the three that was actually wrong in August |
| `docs/guides/data_serving_guide.md` §9 | *"If the new version breaks, you write the old tag name back and you're running known-good code again."* |

All four corrected, each pointing at `server_quickref.md` as the single operational home with "if they disagree, the quickref wins", and `server_quickref.md` grew the verification block it was missing (step 4: tag file, checked-out tag, **installed distribution version**). ADR-022 carries a dated amendment in the ADR-027 style rather than a rewrite — the Decision it records is sound; what was wrong was the inference that the gate's own `git checkout` makes the tag file sufficient.

**Update 2026-10-16 — the corrected procedure was run, and the verification step did not work.** v1.14.0 deployed cleanly: `git checkout` moved HEAD from `10c4d24` (v1.13.0) to `2b22a64` (v1.14.0), and `uv sync` reported `- views-datafactory==1.13.0` / `+ views-datafactory==1.14.0` — direct confirmation, on the box, that step 3 is load-bearing and that the tag file alone would have left 1.13.0 installed.

Then step 4's first command failed:

```
$ sudo -u views-deploy cat ~/.views-deploy-tag
cat: /home/simmaa_prio/.views-deploy-tag: Permission denied
```

**`~` is expanded by the calling shell, before `sudo` runs.** Every such command reads the *operator's* home, not `views-deploy`'s. Six were live in the guides, two of them added by the 2026-10-13 correction above. All now wrapped in `bash -c '...'`, where the inner shell expands `~` as the target user.

One of the six failed green rather than loud, which is why this is recorded here rather than left as a typo:

```
sudo -u views-deploy cat ~/.../pipeline_failure.json 2>/dev/null || echo "No recent failure"
```

The `||` sat **outside** `bash -c`, so a permission error on the wrong home directory printed **"No recent failure"** — an unreadable path reported as good news, in the command an operator runs to ask whether the last pipeline run broke. Belongs to the **mechanisms that fail green** cluster alongside the rest of this entry. The fallback is now inside the quoted command.

**Addendum 2026-10-16 — consolidating onto one authority moved content *out* of reach, not just into it.** The 2026-10-13 correction made `server_quickref.md` the single operational home and told every other document "if they disagree, the quickref wins." `hetzner_deployment_guide.md` carried a rule the quickref did not: **start `tmux` before a pipeline run**, stated at its line 30 with the reason ("pipeline runs 3-4 hours; SSH will drop without a multiplexer") and backed by a post-mortem section titled *"tmux saved us from the SSH drop"* (`2026-05-25_deployment_v1221.md`). Promoting the quickref silently demoted that rule.

It cost a run the same day. `client_loop: send disconnect: Broken pipe` killed a foreground pipeline after the 37 GB assembly completed but before the zarr export, leaving `grid.npy` current and `grid.zarr` three weeks stale. **Every designed defence held** — `assemble_grid.py` renames from `grid.npy.tmp` so the grid was whole, `.exports_required` recorded the owed export, `flock` released with the process, and `check_health.py` reports the sentinel as PENDING. Nothing was corrupted and nothing was silent. The cost was a re-run and a window in which served data lagged the grid.

Every interactive `refresh_pipeline.sh` invocation in the guides now starts with `tmux new -s pipeline`, and the quickref carries the rule, the dated evidence and the detail that catches people out: **tmux does not change the shell prompt**, so only the status bar tells you whether you are inside it. Cron invocations are deliberately left alone — cron has no controlling terminal and no SIGHUP to receive.

**No new register entry.** The failure is loud, the defences worked, and the trigger would be perpetual ("whenever someone runs the pipeline"), which the trigger-quality gate rejects. What is registrable is the pattern above, and it belongs to this entry: a consolidation is only safe if the authority absorbs everything the demoted copies knew. Checking that was not part of the 2026-10-13 work and should have been.

**Addendum 2026-10-18 — the new authority carried a number nobody had measured.** The 2026-10-16 addendum above records that consolidation can move content *out* of reach. This one records the complement, which is worse: **consolidation concentrates error as effectively as it concentrates authority.** When `server_quickref.md` was promoted on 2026-10-13 it was given "the run takes 3-4 hours." That figure was a guess. No measurement existed for it in the repo, and the document that stated it had just been declared the winner over every document that disagreed.

Seven places claimed a pipeline duration, and they spanned a factor of 24:

| Location | Claimed | Kind of document |
|---|---|---|
| `data_serving_guide.md:177` | 15-30 min | live guide |
| `hetzner_deployment_guide.md:192` | 25-45 min | live guide |
| `hetzner_deployment_log.md:296` | ~2.5 h | dated log (March 2026) |
| `hetzner_deployment_guide.md:466` | 2-3 h | live guide (justifies the 48h healthcheck grace) |
| `server_quickref.md:41` | 3-4 h | **the authority, set 2026-10-13** |
| `hetzner_deployment_guide.md:30` | 3-4 h | live guide |
| `ADR-041:12` | ~6 h | ADR |
| **2026-10-16 run, measured** | **5h50m** | — |

The closest figure was in an **ADR about something else**. ADR-041 got it right incidentally, while arguing for content-addressed skipping. The document whose job is to be correct about it was wrong by 40%, and it was wrong because the correction that created its authority did not come with a measurement.

**The direction of the error is the operational hazard, not the magnitude.** An over-estimate is harmless; an under-estimate licenses intervention on a healthy run. "25-45 minutes" tells an operator two hours in that the run is hung, and the reasonable response to a hung run is to kill it — reproducing the 2026-10-16 outage from a document instead of a dropped connection. Every stale figure also mis-attributed the cost to harvesting; harvest through compile is ~43 min, and the zarr export alone is ~5h07m, 88% of the run.

Corrected by kind rather than uniformly, which is the part worth keeping: the four live guides now carry the measured figure and point at the quickref; **ADR-041 and the March deployment log were not rewritten** but carry dated amendments, because both are records of what was true when written and falsifying a record to make it current is a different defect from the one being fixed.

**No new register entry, again.** The trigger would be perpetual. What is registrable belongs here: a consolidation must verify what it promotes, not only absorb what it demotes. Two rounds of this entry have now found that the 2026-10-13 work was sound in mechanism and unverified in content.

**One finding escapes this entry and is not a documentation problem.** ADR-041 measured the zarr export at ~57 min in June 2026; it measured **18,427s (5h07m)** on 2026-10-16, a ~5x increase against a store that grew 1.8 GB → 3.1 GB. The cause is unestablished and deliberately not guessed at. Filed as **#501**, because it is a performance question requiring instrumentation rather than a figure requiring correction, and because ADR-041 consequently understates its own benefit by ~3.4x — a no-change deploy avoids ~350 min, not the ~103 min it claims.

**The shape worth noticing.** C-343 is now on its fourth round of correction, and each round fixed the written procedure while the *instrument that would have caught it* stayed unbuilt. A documented verification step that nobody has executed is not evidence, and this one had been in the quickref §"Check status" since before the entry existed.

**What this update changes about the entry's severity, honestly.** It does not raise the tier, but it does weaken the "corrected in the same PR as this entry" claim above: the correction was partial, and the stale copies outlived it by two months and one release. The pattern is #402's — *one procedure, one home* — and C-343 is an instance of it as much as it is a deployment risk. The entry stays **open**, and the still-unbuilt instrument below is now the only thing that would catch a sixth copy appearing.

**Update 2026-10-20 — the corrected procedure completed, step 4 included, for the first time.** v1.15.0 deployed with all four blocks and all three verification commands agreeing:

```
cat ~/.views-deploy-tag                                → v1.15.0
git describe --tags --exact-match                      → v1.15.0
ls .venv/lib/python*/site-packages | grep views_data…  → views_datafactory-1.15.0.dist-info
```

`uv sync` again printed the transition — `- views-datafactory==1.14.0` / `+ views-datafactory==1.15.0` — so block 3 is load-bearing twice measured, not once. **What is new is that step 4 ran at all:** on 2026-10-16 its first command died on the `~`-expansion defect, so the 2026-10-13 verification block had never once been executed successfully. The #498 fix is now confirmed by execution rather than by reading, which is the distinction this entry keeps failing on.

**What this deploy did *not* test, stated so the confirmation is not read as broader than it is.** `scripts/refresh_pipeline.sh` is byte-identical between v1.14.0 and v1.15.0, so the buffered-running-script half of this entry — the reason a `refresh_pipeline.sh` change lands one cron later — was not exercised. Two of the three mechanisms are now confirmed working; the third remains confirmed only by the August incident that created the entry. And nothing yet *refuses* a mismatched deploy: step 4 detects, it does not gate.

**A fifth instance, one layer up, by the author of the fourth correction.** During this release the instrumentation for #501 was merged to `development` and then described — in session, to the operator — as something the next cron run would pick up "automatically". It would not have: the server runs a tag, and `v1.14.0` did not contain it. *Merging the instrumentation is not deploying the instrumentation* is the same confusion as *writing the tag is not deploying*, displaced from the tag file to the branch, and it was committed three days after this entry's fourth round by whoever wrote that round. Corrected on #501 before any wait was incurred. The same slip recurred twice more in the same session as chat-only paraphrase ("three steps" for the four blocks), each time from recalling the procedure instead of reading it — not registrable, since chat is not a repo artifact, but the frequency is the evidence: five instances across three months, every one from *reasoning about* the procedure rather than *opening* it.

**Four more copies still said "three steps", and two of them were in this entry.** Writing the update above prompted a grep for the step *count* rather than the step *content* — a dimension none of the four previous rounds had audited. All four were live, and the correction is round five:

| Location | Said |
|---|---|
| `reports/technical_risk_register.md` — C-343's row in `## Open Items Summary` | *"deploy with all three `server_quickref.md` steps"*, then listed the three checks that constitute step **4** — four things while naming three |
| `reports/technical_risk_register.md` — C-343's own **Trigger:** field | *"Deploy with all three steps from `server_quickref.md`"* |
| `docs/guides/hetzner_deployment_guide.md` §"the release ritual" item 5 | *"**Deploy** = three steps on the server, not one"*, enumerating exactly three |
| `scripts/refresh_pipeline.sh` header comment | *"with ALL THREE steps in docs/guides/server_quickref.md"* |

The last is the sharpest: that comment's very next sentence says *"two copies of a procedure drifting apart is what C-343 IS, and a fix that adds a third copy would be the same bug"* — and it had drifted, because **a count is a copy too.** The comment carefully avoided duplicating the commands and then duplicated the number, which was the one part that changed.

Not registrable as a new entry: same entry, same mechanism, fifth round. But it relocates where the mechanism hides. Rounds one through four hunted copies of the *procedure* and found them in guides and ADRs; this round found that the procedure's **cardinality** is independently copyable, and that two of the four stale copies were inside the register entry doing the hunting — including its trigger, the field an operator is meant to act on. #500 audited seven duration figures across the guides and did not check a step count, because nothing suggested a count could rot.

**Deliberately left as written**, because each is a dated record rather than an instruction, and per #500's precedent a record is amended and never rewritten to look current: ~~C-331~~'s narrative at *"deploying is three steps, not one"* (true when written, and the sentence is about the one-run lag, not the procedure); ADR-022's *"This section previously gave deploying as three steps"* (correct as a description of what it previously said); and `reports/register_changelog.md`'s account of a past redeploy *"run as all three `server_quickref.md` steps"* (it was three at the time).

`docs/guides/server_quickref.md:136` says *"use all three checks in §'Deploy a new version' step 4"* and is **correct** — step 4 does contain three checks. Four blocks, the fourth holding three commands, is what makes "three" and "four" both appear legitimately in the same procedure, and is a fair part of why the count drifted.

**What that implies for the instrument below, which is now the entry's only remaining work.** Four rounds of documentation correction have produced a procedure that executes correctly when followed. They have not produced anything that notices when it is not followed, and the failure mode has simply moved — from stale copies, to a stale mental model of where code must be before it runs. A pre-flight gate cannot catch the #501 variant either. What would is the duration/version comparison noted as absent in #502's review: nothing compares what the server *is running* against what the repository *expects*, at any layer.

**The instrument, not yet built.** A pre-flight check in `refresh_pipeline.sh` comparing `$DEPLOY_TAG` against the HEAD the script *started* from, and refusing to run when they disagree — fail-loud per ADR-011, rather than silently self-correcting one run late. Proposed for #424; deliberately not built here, because this PR is a register entry and a comment fix.

Cross-ref: C-337 (the fix this failed to deliver), C-342 (the other lockfile-versus-reality entry from the same day), C-341 (gates that run nowhere), C-98/ADR-022 (the deployment gate this undermines). Part of the **mechanisms that fail green** cluster. GitHub: #421.

---

### ~~C-344: `views-deploy`'s `~/.profile` was world-readable — every harvest credential, to every account, permanently~~ — RESOLVED

**Source:** residual check while resolving ~~C-331~~ (2026-08-10). Found by asking a question the C-331 work implied but did not require, then measuring instead of reasoning.

**Trigger:** **Before adding any secret to a dotfile on the host, and at the next server touch** — check the mode of the file *and* the traversability of its directory, then confirm with `test -r` from another account. Permission arithmetic is not evidence; `test -r` is.

**Location:** `/home/views-deploy/.profile` (host, not in this repo). Documented by `docs/guides/hetzner_deployment_guide.md` §4.6 and `docs/guides/server_operations.md` §Dead-Man Heartbeat, both of which show `>> ~/.profile` without a `chmod`.

**Observed.**

```
$ stat -c '%a %n' /home/views-deploy/.profile     644 /home/views-deploy/.profile
$ stat -c '%a %n' /home/views-deploy              751 /home/views-deploy
$ test -r /home/views-deploy/.profile && echo ... READABLE BY THE ADMIN ACCOUNT
```

`751` on the home lets any account traverse in by name; `644` on the file then lets it read. Confirmed by direct test from a second account, not inferred from the bits.

**What was exposed.** Everything the pipeline exports: `UCDP_API_TOKEN`, `ACLED_USERNAME`, `ACLED_PASSWORD`, `GDL_API_TOKEN`, `HEARTBEAT_URL`. To the three named shell accounts, continuously, from deployment until 2026-08-10 — not a window, a standing condition.

**Tier 2.** Broader than any single credential concern registered so far: C-331 was one capability URL for ≤10 s three times a month; C-322 was one token in one log. This was **every** credential, always. Not Tier 1 — no data was corrupted and no model output was wrong — and the readers are named colleagues on a research host rather than adversaries, which is why this is an exposure to close rather than an incident to declare.

**Resolved 2026-08-10:** `chmod 600`, then verified from the account that could read it a moment earlier (`no longer readable by the admin account`), then verified the owner still can (`views-deploy reads its own profile fine — pipeline path intact`). Both directions, because a permission fix that also breaks the pipeline is not a fix.

**Swept the rest of the home rather than assuming this was the only one.** `.netrc` was already `600` — the data-server credentials were never exposed. `.ssh` `700`; `.bash_history`, `.python_history`, `.lesshst` all `600`. `.views-deploy-tag` is `644` and contains `v1.11.0`, not a secret.

**One hypothesis raised and killed.** `.local`, `.config`, `.cache` are `775` and `.zshrc` is `664` — group-writable — and `refresh_pipeline.sh` prepends `$HOME/.local/bin` to `PATH`. Had another account shared the group, it could have dropped a binary there and had the monthly pipeline execute it as `views-deploy` with every credential: strictly worse than reading them. `getent group views-deploy` returns `views-deploy:x:1000:` — **no other members**. Not a finding. Recorded because the next person to see `775` on that path deserves the answer rather than the alarm.

**Rotation: decided against, 2026-08-10, by the operator.** The question was raised deliberately — they were readable by more parties than intended for months, and C-322's GDL token was rotated on weaker evidence. The operator's answer: *"no I don't think anyone have been on the server to read the credentials — that would be a huge surprise to me."*

**What that decision rests on, stated plainly so a later reader can re-weigh it:** the three accounts belong to known colleagues, and there is no indication any of them read the file. It does **not** rest on evidence of non-access — no audit record exists that could establish that, and none was consulted. This is a judgement about who holds the accounts, which is the operator's to make and is reasonable on a single-team research host. It would not survive the accounts being held by anyone outside the team, or the host being multi-tenant.

**Revisit if:** a new shell account is created here (C-88 tracks who has one), or any of these credentials appears in a place with a wider audience than intended — which is exactly what C-322 was, and it *was* rotated.

**The docs that caused it are fixed in the same PR.** Both setup guides showed `echo 'export ...' >> ~/.profile` with no `chmod`, so the mode was whatever `umask` gave it. A guide that creates a secret without securing it will keep producing this.

Cross-ref: ~~C-331~~ (the residual this was found chasing), C-322/~~C-324~~ (GDL token exposure and rotation — the precedent for the open question above), C-318 (cleartext auth on the same host), C-88 (who has shells here at all). GitHub: #423/#432.

---

### C-345: The verification tooling reported a green suite that was red — twice in one session

**Source:** observed while executing epic #421 Story 2 (2026-08-10/11). Not analysis — it happened, twice, and was caught by accident the second time.

**Trigger:** **When capturing the result of a long-running check** — piping it, backgrounding it, or reading its outcome from a task notification rather than its exit status. Concretely: any `pytest`/`ruff`/`mypy` invocation whose status is read from anything other than an unpiped `$?`.

**Location:** the verification step of every story in this epic. Not a repo file — a workflow defect, registered on the precedent of C-339.

**What happened.** Twice, a full-suite run was reported as passing when it had failed.

1. `uv run pytest -q | tail -2; echo "EXIT=$?"` — a pipeline's exit status is that of its **last** element. `tail` succeeds whatever pytest did, so `EXIT` was `0` while pytest had exited `1`.
2. A backgrounded run's harness task-notification reported *"exit code 0"* for a command whose pytest had exited `1`, because the command ended in an `echo`.

The second was caught only by reading the output file instead of the notification — and by then the user had already been told the suite was running and would be folded in. **One step from reporting a green suite that was red.**

**Tier 2, and the justification is required rather than assumed.** Not Tier 3: this is not a maintainability cost. The suite is the primary gate on every story in this epic, and a false green on it means a defect merges. And per C-343 the defect is not merely merged but slow to surface: a `refresh_pipeline.sh` change reaches production at the next cron run after a deploy, and **one run later still** — a further month — if the deploy is tag-file-only. Not Tier 1: no data was corrupted and no model output was wrong; the failure is in *knowing whether* work is sound, not in the work itself.

**The trigger is not hypothetical — it fired twice in one session.** That is the whole evidentiary basis, and it is deliberately the only one cited. An earlier draft justified the tier by appealing to "two prior false-readiness incidents that each cost a full day". Those incidents are real and known to the operator, but **this repository records neither of them** — not in the register, the changelog, or any post-mortem. Citing history a reader cannot find is how a register stops being checkable, which is C-336's whole subject. The claim is removed rather than softened; that the incidents went unrecorded is itself a gap, and belongs to whoever writes the next post-mortem.

**The shape is the cluster's, exactly.** A mechanism that reports success while establishing nothing. It is the same defect as C-330 (a nightly no-op exiting 0), C-337 (a lockfile frozen with no error) and C-343 (a deploy that deployed nothing) — this time in the instrument used to detect all of them, which is why it belongs registered rather than remembered.

**Mitigation adopted mid-session, not yet enforced by anything:** redirect to a file, capture `$?` on the **unpiped** command, then grep the output for `^FAILED` as a second independent reader:

```bash
uv run pytest -q > out.txt 2>&1; echo "PYTEST_EXIT=$?"
grep -cE '^FAILED' out.txt
```

Two readers, because one reader that can be wrong is what this entry is about.

**Open, because a habit is not a control.** Nothing prevents the next pipeline from masking a status the same way. The instrument would be a wrapper that refuses to report a result it did not obtain unpiped — proposed for **#424**, which is the story about giving checks somewhere to run other than one operator's discretion.

Cross-ref: C-339 (the other assistant-workflow hazard, and the precedent for registering one), C-330/C-337/C-343 (same shape, different mechanisms), C-341 (gates that assure only whoever ran them — this is the failure mode *of* running them). Part of the **mechanisms that fail green** cluster. GitHub: #432.

---

### C-346: Four surviving copies of a version gate that cannot fail — the conditional form looks rigorous and is circular

**Source:** #425, while removing the fifth copy (2026-08-11). Found by grepping for the one being deleted and discovering it was not alone.

**Trigger:** **Before trusting any `xfail`-marked test as a gate**, and specifically before the next release: ask which state makes it *fail*. If no state does, it is decoration. Also whenever the release flow changes — these become answerable only if version stops being bumped at release time.

**Location:** `tests/test_falsification_deploy_v130.py`, `tests/test_falsification_ghspop_deploy_v2.py`, `tests/test_falsification_ghsbuilts_deploy_v2.py`, `tests/test_falsification_vdem_deploy.py` — each a `test_version_not_already_tagged`. Plus the meta-test in `test_falsification_deploy_v130.py` that *enforces* the marker.

**The construction.** Four of the five copies use a conditional marker:

```python
@pytest.mark.xfail(condition=_version_already_tagged(), reason="version already tagged")
def test_version_not_already_tagged(self):
    assert not _tag_exists(f"v{version}")
```

It reads as rigorous — xfail only when expected. It is **circular**: the test runs only when the version is *not* tagged, and then asserts the version is *not* tagged. It asserts the condition that selected it.

**Measured in both states rather than argued** (the fifth copy, since deleted, behaved identically):

| state | result | suite exit |
|---|---|---|
| version tagged (steady state, all but release day) | XFAIL | 0 |
| version untagged (just bumped) | XPASS / pass | 0 |

**Green in every reachable state.** None of the four can report a failure.

**Why the question is unanswerable here at all.** They ask *"have you bumped yet?"*, which repo state cannot answer, because *"about to release"* is not knowable from the repo. Version is bumped only at release time, so between releases the version is always a tag that exists — the whole inter-release period. The question is answerable exactly one place: the release workflow, where `github.ref_name` is the tag that triggered the run. #425 put it there, unskippably, before the build.

**Tier 4.** No correctness impact and no data exposure; the cost is four tests that read as coverage and are not, plus a meta-test that actively *requires* the marker keeping them that way. Not Tier 3: they mislead a reader, they do not increase the cost of change.

**Deliberately not fixed here.** #425's scope was the fifth copy, and removing four more classes across three unrelated deploy suites — plus reworking the meta-test that enforces the marker — is its own change. The replacement already exists (`TestVersionMatchesItsTag` plus the publish-time guard), so this is cleanup, not a gap.

**One thing to preserve if they are ever removed:** the meta-test exists because of the v1.2.29 post-mortem, which asked that these be xfailed *or restructured to check "tag exists AND tag commit matches HEAD"*. The second option is what #425 finally built. Whoever removes them should close that post-mortem item rather than silently drop it.

Cross-ref: ~~C-341~~ (this was its last residue; resolved by the same PR), C-336 (a claim narrower than the property it names), C-345 (a check reporting success while establishing nothing). Part of the **mechanisms that fail green** cluster. GitHub: #425, #363.

---

### C-347: The required CI check decodes rasters with a different codec build than production

**Source:** #443, lowering `requires-python` to `>=3.11` (2026-08-13).

**Trigger:** **Before the next release tag, and whenever `tifffile` or `imagecodecs` moves in either fork.** Confirm `test-py313` is green, and confirm whether it has yet been added to the required-check lists.

**Location:** `.github/workflows/ci.yml` (jobs `test` and `test-py313`); `uv.lock` (forked entries for `tifffile` and `imagecodecs`); `src/datafactory_viewpoint/raster_io.py` (`read_geotiff`).

**What happens.** Since the floor dropped to 3.11 the lockfile is multi-version: 3.11 resolves `tifffile 2026.3.3` / `imagecodecs 2026.3.6`, and >=3.12 keeps `2026.5.15` / `2026.5.10`. The **required** `test` job pins the floor, so the codec build that CI blocks merges on is not the one decoding production GHS-POP and GHS-BUILT-S pixels. `test-py313` runs the production line but is deliberately **not required**: a required check that has never reported blocks every merge, so it must report first.

**Why this is the fails-green shape and not merely a coverage note.** A check nobody must satisfy carries the same information as no check. It can go red on a Friday and be merged past on the same Friday, and nothing distinguishes that from green. The mitigation is not documentation — it is making it required.

**Why a matrix is not the answer.** `strategy.matrix` renames the reported context to `test (3.11)`. Branch protection on both branches requires the bare name `test` with `enforce_admins: true`, so the required check would never report and every pull request would wait forever. Adding a separate job name is the only shape that does not deadlock.

**Closure condition, stated so it cannot be quietly dropped:** resolved when `test-py313` appears in the required-status-check list on **both** `main` and `development`. That is a GitHub settings action, not a file edit, which is exactly why it is registered — a control whose enforcement lives outside the repository is weaker than one inside it.

Cross-ref: C-348 (the server-side half of the same question), C-320 (a check that reddens for unrelated reasons stops being read; this is its mirror — a red that binds nothing). Part of the **mechanisms that fail green** cluster. GitHub: #443.

---

### C-348: Nothing asserts which Python the production server runs — and the floor now admits one that installs a different raster line

**Source:** #443 (2026-08-13). **Created by that change**; under `>=3.12` this risk did not exist.

**Trigger:** **At the next server provisioning, the next Python upgrade on the Hetzner host, or any runbook edit that reintroduces `apt install python3`.** Pin the interpreter explicitly and record which raster fork it resolves.

**Location:** `docs/guides/hetzner_deployment_guide.md` (§1.3); `scripts/refresh_pipeline.sh`, `scripts/preflight.py`, `scripts/check_health.py` — none contains a `sys.version_info` check.

**What happens.** While the floor was `>=3.12`, a too-old interpreter on the host produced a loud failure: the package would not install. At `>=3.11` it installs on either, and the interpreter silently selects the codec build. On 3.11 the server would decode every production raster with `imagecodecs 2026.3.6`; on 3.12+ with `2026.5.10`. Nothing in the repository, the status page, or the provenance ledger records which.

The deployment guide made this concrete: it said *"Install Python 3.10+"* for the three months the project declared `>=3.12` — an instruction that produced an uninstallable environment, and nothing noticed, because the guide and `pyproject.toml` were each internally consistent and never compared. Fixed in #443 by naming an explicit interpreter.

**Measured, 2026-08-13, during the v1.12.0 redeploy.** `.venv/bin/python` on the host reports **3.12.3**, with `tifffile 2026.5.15` and `imagecodecs 2026.5.10` — the current fork, the same one `test-py313` covers. So production has been on the right side of the floor throughout. Read the *reason* rather than the result: 3.12.3 is Ubuntu 24.04's system Python, and the guide in force said "Install Python 3.10+". The box is correct by distro accident, not by decision, which is the whole content of this entry. **Not resolved:** an observation on one day is not an assertion, and the next reprovision on a distro shipping 3.11 would silently install the March-2026 decoder.

**Tier 3, not 2.** No evidence of a wrong number today, and the two codec lines are two months apart on a mature library rather than a semantic rewrite. But it is a silent, unrecorded determinant of production numeric output, which is why it is not Tier 4.

**Note for whoever closes this.** If it becomes a check, it must **skip with a reason** when run off-server rather than pass trivially (C-320). A test that quietly passes everywhere except the one machine it is about would be a new instance of the class it is meant to close.

Cross-ref: C-347 (the CI-side half), C-343 (three sources of truth about the deployed version disagreeing, unnoticed for five days), ADR-030 amendment. GitHub: #443.

---

### ~~C-349: A config value restated in prose has nothing binding it back~~ — MERGED INTO C-336 (2026-11-21)

**Merged by `/review-rr strategic` 2026-11-21** into C-336: identical mechanism — a value true when written, false later, with nothing failing in between. C-336 covers code citations, this covered config values; the merged remedy is one editorial rule in two clauses. Original text below, unedited.


**Source:** `/code-review medium` on #444 (2026-08-13), as the *residual* of the guard added in that PR.

**Trigger:** **When writing a Python version — or any `pyproject.toml` value — into a guide or ADR.** Link to the declaration rather than restating it; if you restate it, know that nothing will check the copy.

**Location:** `docs/guides/hetzner_deployment_guide.md`; `docs/ADRs/030_raster_tooling.md`; `tests/test_ci_gates.py` (the guard that covers workflows and not prose).

**What happened.** From 2026-05-18 to 2026-08-13 the deployment guide said *"Install Python 3.10+"* while `pyproject.toml` declared `>=3.12`. Following the guide produced an environment in which this package **could not be installed at all**. Neither document was wrong on its own terms; they were never compared, and nothing compared them.

**Why this is registered rather than closed by #444.** That PR added `TestCiPinsTrackTheDeclaredFloor`, and the first draft of its docstring — and the PR body — claimed it would have caught this. **It would not.** Checked against `12d5afa`: CI pinned 3.12 and pyproject declared `>=3.12`, so the guard would have been **green** for the entire window. Only the prose disagreed. The claim was corrected in review; the gap it papered over is this entry.

**Why the obvious instrument is wrong.** A test that greps docs for `Python 3.x` and compares to the floor would be a C-320 machine. Prose legitimately names other versions all over this repository — the ADR-030 amendment records that *"tifffile dropped 3.11 at 2026.4.11"*, the changelog records a drill run on `python3.10`, and historical entries describe the world as it was. A guard that cannot distinguish a stale instruction from an accurate history would redden constantly and stop being read.

**So the mitigation is editorial, not mechanical:** in runbooks, point at `requires-python` instead of copying its value. `hetzner_deployment_guide.md` §1.3 now names an interpreter for a *different* reason — it selects the raster fork (C-348) — which is a restatement this entry would otherwise object to, and is accepted deliberately because that number must be pinned rather than derived.

**Tier 4:** documentation quality, no correctness or reliability impact on outputs. It cost onboarding time and a broken instruction, both recoverable the moment anyone tried the command.

Cross-ref: C-336 (the same family — docs true when written, false later; that entry is about *code* citations, this one about *config values*), C-348 (the server-interpreter question the guide's number now decides). GitHub: #444.

---

### ~~C-350: The workflow built to run the deploy gates ran nothing for two days~~ — RESOLVED

**Source:** `/falsify` on the session-close claim (2026-08-16). Reproduced locally, not inferred.

**Trigger:** **Before changing any workflow that has no `pull_request` trigger.** Dispatch it against the branch before promoting. CI cannot verify it, and it goes live the instant it reaches the default branch.

**Location:** `.github/workflows/release-topology.yml` (the "Create local main/development refs" step); `tests/test_ci_gates.py` (`TestDeployGatesCanActuallyAnswer`).

**What happened.** The step ran `git branch -f main origin/main`. This workflow triggers on `release` and `schedule`, both of which check out the **default branch**, so HEAD is on `main` and git refuses: *"fatal: Cannot force update the current branch."* Step 3 of 13 died and the remaining ten were skipped — the topology check, the deploy gates, and the step that closes the tracking issue. Hence ~~#447~~ sitting open since 08-13 describing a divergence healed sixteen minutes later.

**Why it survived.** It shipped in #435 — the story whose *purpose* was making the deploy gates run somewhere other than one laptop — and landed on `development` on 08-11. This workflow has no `pull_request` trigger, deliberately (running it on PRs would redden every PR between a release and its back-merge, which is C-320). So the step was **never executed once** until the v1.12.0 promotion put it on `main` on 08-13.

**The part worth carrying forward.** Its guard asserted the step *exists* and *runs before* the gates. Both were true, continuously, while the job died on that very step. **An assertion about a thing's presence is not an assertion about its behaviour** — the same shape as ~~C-346~~ (a gate that could not fail) and ~~C-330~~ (a nightly no-op reporting success). The new guard asserts the step cannot use `git branch -f` on a branch that may be checked out, and was drilled to failure both ways.

**Resolution.** `git update-ref refs/heads/<b> origin/<b>`, which writes the ref regardless of what is checked out. **Residual, and it is not closed by the fix:** a workflow with no `pull_request` trigger cannot be verified before it reaches the default branch. `workflow_dispatch` was already present and could have caught this — the two dispatch runs on 08-12 both targeted `main`, whose copy lacked the step. The trigger existed; nobody aimed it at the change. The mitigation is procedural, and whether it belongs in `publishing_to_pypi.md` is an open question.

**BOTH closure conditions are now met (2026-08-18), so this entry is resolved. Kept in full because the mechanism is the useful part:**

1. **A SCHEDULED run succeeds.** Everything known about the fix comes from `workflow_dispatch`. The fix reached `main` at 2026-08-17 08:07; the last scheduled run was 06:33 that morning, before it landed. Verified-in-one-context-untested-in-another is the exact shape that caused this entry — #435's step passed every PR check and was never executed where it mattered. Check with `gh run list --workflow=release-topology.yml --limit 3`; the newest `schedule` row must read `success`. **MET: the 2026-08-18 06:25 scheduled run succeeded** — the first ever on the schedule path with the fix in place.
2. **A decision on the procedural gap** — either a line in `publishing_to_pypi.md` saying to dispatch a workflow against the branch before promoting a change to it, or an explicit note that we accept the risk. Not both, not neither. **MET: step 0b of `publishing_to_pypi.md` §C now says to dispatch such a workflow against the branch before promoting, with the reason.**

Cross-ref: ~~C-341~~ (the concern #435 was closing when it introduced this), ~~C-346~~ and ~~C-330~~ (assertions true while the thing was broken), C-320 (why this workflow deliberately has no PR trigger). Part of the **mechanisms that fail green** cluster. GitHub: #450.

---

### ~~C-351: `serving-freshness.yml` never succeeded once in its existence~~ — RESOLVED

**Source:** code review aimed at something else (2026-08-12, #440). **Entered here retroactively on 2026-08-18** — see the note at the end.

**Trigger (historical):** any workflow job that calls `gh` without `actions/checkout` — `gh` infers the repository from the git remote, so the call fails hard rather than returning empty.

**Location:** `.github/workflows/serving-freshness.yml`.

**What was wrong.** Ten runs, ten failures, from the day the workflow was added on 2026-08-03. Every one died identically: `failed to run git: fatal: not a git repository`. The job has no `actions/checkout` — correctly, since it fetches one URL, reads it, and never touches the repo — so `gh` had nothing to infer from. Because that is a hard error rather than an empty result, it took the whole run with it.

**Why it mattered.** This workflow is the half of ADR-051 §2 that Better Stack's free tier cannot do — the content check on served data, built precisely because that gap was unacceptable. **It did not work for its entire existence**, and was found nine days in by a review looking for something else.

**Resolution.** `GH_REPO: ${{ github.repository }}` supplies the missing input. `actions/checkout` would also have silenced it, by giving `gh` a remote to infer from, but it clones a repository the job has no use for in order to satisfy an inference step that can be skipped outright — it works for the wrong reason. Verified by dispatch: the workflow's first successful run in its existence.

**Why this entry exists at all, given it was already fixed.** The ID `C-351` was cited in commit `8c8d897` and in the **published v1.12.0 release notes**, and was never registered — a dangling reference in a public artifact, found by `/falsify` on 2026-08-18. Commit messages and published releases are immutable; editing the release note would leave the commit citing a non-existent ID forever. Registering the concern the citations *meant* makes both correct retroactively, and costs one struck-through row.

Cross-ref: ~~C-335~~ (the serving-path gap this workflow closes), C-338 (freshness depends on a GitHub-scheduled workflow rather than the monitoring vendor), ~~C-350~~ (the sibling workflow that also ran nothing, found the same way — by looking). Part of the **mechanisms that fail green** cluster. GitHub: #440.

---

### ~~C-352: `last_valid_month_id` is UCDP-scoped but generally named, and two repos read it as the store's frontier~~ — MERGED INTO C-355 (2026-11-21)

**Merged by `/review-rr strategic` 2026-11-21** into C-355: one defect with two faces — the published observation boundary is both UCDP-scoped and inferred rather than declared, and both faces reach views-postprocessing's fabricated-month split by the same path. The open question (confirm with views-postprocessing whether UCDP-scoping is what their observed/fabricated split intends) is carried over verbatim. Original text below, unedited.


**Source:** `/code-review medium` on #469 (2026-08-21), while answering #453 for FAO. Found as a **wrong claim in a partner-facing document before it published** — the document is fixed; this entry is the underlying fact it exposed.

**Trigger:** **Before relying on `last_valid_month_id` to mean anything other than "UCDP's observed frontier"**, and before adding a source whose coverage can outrun UCDP's. Also: confirm with views-postprocessing whether UCDP-scoping is what their observed-versus-fabricated split actually intends.

**Location:** `scripts/export_zarr.py:276-296`; consumed via `src/datafactory_query/defaults.py:48-86` (`get_last_valid_month_id`); read by views-postprocessing (`delivery/observed_range.py`) and views-models (`tools/liveness/datafactory_input.py`).

**The mismatch.** The attribute is computed from `ged_*` features alone:

```python
ucdp_indices = [i for i, name in enumerate(feature_names) if name.startswith("ged_")]
```

The grid carries five other source families. The name says `last_valid_month_id`; the value means *last month in which UCDP has a non-zero observation*.

**The code comment makes the same slip**, two lines apart:

```
# Data boundary: last month with real UCDP observations.        <- correctly scoped
# ...only months through this boundary have observed data;      <- generalised, and false
```

**Why it matters beyond tidiness.** views-postprocessing uses this value to decide which months are labelled **fabricated in the delivery to FAO**. Months no source observed are correctly fabricated; months observed by a source other than UCDP are labelled on a UCDP-shaped boundary.

**This is not hypothetical, and ADR-047 contradicts itself about it.** Rule 3 under `### Rules` states the assumption — *"Sources with **shorter** temporal coverage **than UCDP** get zeros in months outside their range"* — i.e. UCDP is both the anchor and the longest. The coverage table twelve lines later in the same ADR says otherwise:

| Source | Temporal range |
|---|---|
| UCDP (GED) | 1989-01 – present (anchor) |
| **GHS-POP** | 1975 – **2030** |
| **GHS-BUILT-S** | 1975 – **2030** |

Two sources extend past UCDP by design rather than by harvest lag. Whether those months reach the assembled grid depends on `--end-year`, which `scripts/refresh_pipeline.sh:288-294` does not pass — and `export_zarr.py:277` states the grid *is* pre-allocated beyond the boundary, calling the excess *"zero-filled padding"*, which holds only if no other source populated it.

**A UCDP frontier may still be the intended semantics** — the delivery is conflict forecasting and UCDP is the outcome variable. Nobody in this repository can decide that, which is why the trigger asks views-postprocessing rather than asserting.

**How it surfaced.** The draft answer to #453 claimed that a changed `source_digest` with an unchanged `last_valid_month_id` was *"the only unambiguous restatement signal in the system."* An ACLED-only append produces exactly that signature. Published, it would have had views-postprocessing report a history rewrite to FAO in a month where nothing was rewritten. The reviewer caught it; the document now carries a two-state table and records the error.

**Tier 3, not 2.** No values are wrong and nothing is silently corrupted — the numbers in the grid are correct. What can be wrong is a **label applied to them in a partner-facing product**, and the coupling spans three repositories. Not Tier 4 because a partner sees the consequence.

**One part of this survives whatever views-postprocessing answers.** Even if UCDP-scoping is exactly the intended semantics, **ADR-047 still contradicts itself** — rule 3 asserts UCDP is the longest source while the table below it lists two that are not. That is a one-line amendment to the ADR and it is owed either way. Recorded here rather than as a separate entry, because a second entry would carry the same trigger and this register was cut from 45 to 40 open precisely to stop that.

**Not fixed here, deliberately.** Renaming the attribute would break `get_last_valid_month_id` in two repos — and that accessor, not `.zattrs`, is the de-facto contract surface. The cheap first move is the conversation the trigger names, not a rename.

Cross-ref: C-130 (zero-filled future months, the concern this attribute was added for), C-133, ~~C-300~~ (the `first_valid_month_ids` sibling, which *is* per-source). GitHub: #469, #453.

### C-353: Area-majority ranks in square degrees, and above 55°N nine delivered cells rank differently under true area

**Source:** #387, filed 2026-07-31 from the views-postprocessing seat, untracked for three weeks — the register had no C-number for it. Measured under #465 (epic #461) as pre-registered hypothesis **H6**.

**Trigger:** **Before correcting `data/raw/gaul_admin/*.parquet`.** views-postprocessing pins `lookup_version = land_gaul@<our digest>` and their `test_gaul_lookup_fidelity.py` fails loudly on any change — that alarm is the intended one and it is theirs. Step 4 of their `docs/operations/correction_procedure.md`, *who contacts FAO and on what notice*, is **explicitly open**; correcting before it is settled puts an inconsistent first message in front of a partner. Also fires **when GAUL is next reharvested**, because the regeneration reruns the same ranking.

**Location:** `scripts/generate_area_majority_gaul.py:157-172` (`_compute_cell_polygon_map`, the function `main()` actually calls) and `:103-126` (`area_majority_join`, its tested twin). Measurement: `scripts/verify_area_majority_projection.py`. Result: `reports/investigation_area_majority_gaul/projection_sensitivity.json`.

**The defect.** Each PRIO-GRID cell is built as `shapely_box(lon-0.25, lat-0.25, lon+0.25, lat+0.25)` in raw EPSG:4326 and candidates are ranked by `cell.intersection(poly).area`. In that CRS `.area` is **square degrees**. At 60°N a degree of longitude spans about half the ground distance of a degree of latitude, so east-west extent is overstated by close to 2×.

**The mitigation argument, and why it is only mostly right.** Within one 0.5° cell every candidate sits in the same narrow latitude band, so `cos(lat)` scales them near-equally and the ranking usually survives. That argument is why nobody caught this when ADR-039 was written — and it holds for 3,582 of 3,591 border cells. It fails where two candidates are asymmetric *in latitude* inside the cell and close in size: then the northern sliver's smaller `cos(lat)` is enough to move the winner.

**Measured, not estimated.** Exhaustive over every cell with |lat| > 55, north and south:

| | Whole grid | Delivered (`land_gaul`) |
|---|---|---|
| Cells above 55° | 100,800 | 18,601 |
| **Border cells** (>1 candidate — only these can flip) | **3,591** | 3,581 |
| **Flips** | **9** | **9** |

**Read with C-382 (2026-12-14).** The sentence below, that `gaul0_code` is identical in all nine, is true of the projection question only. Both rankings compared here use the same polygon-level rule, so this measurement could not see that 289 cells have the wrong country for a different reason. C-382's correction ranks in true area and closes this entry with it.

**Severity is bounded by which level moved.** Eight flips differ at `gaul2_code` only; gid 214278 also differs at `gaul1_code`. **`gaul0_code` is identical in all nine.** No cell changes country, so country-month aggregation, `land_gaul` membership and the 64,742-cell delivery boundary are untouched. What is wrong is the admin-2 (and in one case admin-1) label on nine cells out of 64,742.

**RE-TIERED TO 2 — 2026-09-08. The original tier rested on a claim I did not check.**

The entry read: *"nothing that consumes the affected fields today produces a wrong number from them: the conflict aggregations run on `gaul0`"*, and set the escalation condition as *"it rises to Tier 2 the moment a consumer aggregates on `gaul1` or `gaul2`."*

**That condition was already met on the day this entry was written.** views-faoapi serves:

views-faoapi exposes **second-level subset and HDI-map endpoints** for both historical and forecast
data, and enumerates `gaul2` alongside `country`/`gaul0`/`gaul1` as a selectable aggregation level.

*(Verified in the views-faoapi source 2026-09-08. That repository is **private**, so the capability is
recorded here and the file paths and line numbers are not — this register is public. An earlier
revision of this entry cited them; that was a disclosure error of mine, corrected the same day.)*

Second-level totals are retrievable by the partner, and **eight of the nine wrong labels are at exactly that level**. A `gaul2` subset or HDI-map query touching an affected unit returns a total assembled from the wrong cell membership, with no error signal.

**How the error was made, since it is the instructive part.** The tier was argued from what *this repository's* aggregation does (`grid_to_country_month` groups by `gaul0`) and generalised to "no consumer aggregates below country". The consumer is a different repository, it was on this machine, and checking it would have cost one `grep`. The same failure mode as C-352 — reasoning about a downstream repo's behaviour from this one's code — caught there by review, and here by the FAO-note session pushing back rather than accepting the framing.

**Source of the correction:** the fao02 Pre-Release Note 07 session, 2026-09-08, while reconciling Topic G's figures. It also corrected the note, which had inherited the same false claim from this entry.

**What the tier now rests on, and what would settle it.** That the *capability* exists is verified.
That FAO *uses* it is not — and it is being asked directly: Pre-Release Note 07 gained a decision
point **G.1** asking FAO-FSFC whether any of their processing retrieves or joins on the second-level
unit. A "yes" makes this a live partner-facing defect; a "no" makes it reachable-in-principle and the
tier is arguable again. **The fao02 session will report the answer.** Recording the dependency rather
than leaving the tier resting on an inference from route definitions — inferring a consumer's
behaviour from a producer's code is the error that put this entry at Tier 3 in the first place.

**Still not Tier 1.** No fatality value is wrong and nothing is corrupted — the counts are correct, the grouping label on nine of 64,742 cells is not. A country-level query is unaffected. Tier 2 is right: structural, a clear consumer path exists, and it is live in served data.

**Tier 3, not 2.** ~~The values are wrong~~ *(superseded by the re-tiering above; the original reasoning is kept rather than deleted so the correction is legible.)* The values are wrong — this is not a naming or coupling issue — but nothing that consumes the affected fields today produces a wrong number from them: the conflict aggregations run on `gaul0`. Not Tier 4 because the wrong labels are **already delivered to an external partner** and served live by views-faoapi. It rises to Tier 2 the moment a consumer aggregates on `gaul1` or `gaul2`.

**The tests cannot catch this, by construction.** `tests/test_area_majority.py:121-145` recomputes area-majority in square degrees inside its own oracles, so all thirty-nine tests would agree with any square-degree implementation, right or wrong. The empirical ones are `@pytest.mark.falsification`, gated behind `--run-falsification`, and not in CI. This is why the measurement needed its own detection drill — `verify_area_majority_projection.py:_self_test` constructs a cell where the two rankings disagree by construction and refuses to report a result unless it sees the flip.

**No dependency was added and none is needed.** #387's own correction comment proposed `pyproj`; `pyproj` is not a dependency and its wheels bundle PROJ — the GDAL-family chain ADR-039 rejected in Alternatives C and D. Within a cell the true-area ratio is a function of latitude alone, so ranking by `sliver.area * cos(sliver.centroid.y)` is equivalent to ranking by true area. The constant of proportionality is identical for every candidate and cancels. `pyproject.toml` and `uv.lock` are unchanged.

**Deliberately not fixed here.** The fix is one line in `_compute_cell_polygon_map`, but applying it regenerates seven parquets, moves the digest, trips views-postprocessing's fidelity test, and changes data a partner is already serving — with the notification procedure for exactly that event still unwritten. The pre-analysis plan committed to this outcome before the measurement ran (§4: *"Report the count and the exact gid list; stop there"*), which is what keeps stopping here from being a rationalisation of an inconvenient result.

**A second thing the measurement surfaced, not fixed:** `area_majority_join` (`:103-126`, tested) and `_compute_cell_polygon_map` (`:157-172`, called) are near-duplicates whose tie-breaking differs — lowest GAUL code versus lowest polygon index. The tested one is not the one that runs. Out of scope for #465 and recorded in its own right.

Cross-ref: C-149 (the coastal gap this assignment was built to fix), ADR-039, ADR-030 (dependency floor). GitHub: #387, #465, epic #461.

### ~~C-354: Nine test modules patch `datafactory_http.retry.requests.request` directly~~ — DEMOTED

Demoted to tech-debt backlog 2026-11-21 (`/review-rr strategic`): test-churn cost with no correctness impact, and the trigger is a `request_with_retry` transport refactor nobody has scheduled. Re-register when a `Session`, adapter or transport wrapper is actually proposed — the churn should be budgeted into that change, which is the finding worth keeping. Original text below, unedited.


**Source:** #388 item 7, while designing the cross-host redirect guard (2026-08-21). Found because the obvious fix was impossible, not by reading the tests.

**Trigger:** **Before changing how `request_with_retry` issues its request** — a `requests.Session` for connection pooling or urllib3-level retries, an adapter, a transport wrapper. Budget the test churn as part of that work.

**Location:** `src/datafactory_http/retry.py:106` (`request_with_retry`); mocked from `tests/test_http_retry.py`, `test_acled_harvester.py`, `test_ucdp_annual.py`, `test_ucdp_dot9.py`, `test_ucdp_candidate.py`, `test_ghspop_harvester.py`, `test_gaul_admin.py`, `test_grid.py`, `test_falsification_acled_phase2.py`.

**The coupling.** `MOCK_TARGET = "datafactory_http.retry.requests.request"` — 63 patch sites across nine modules name the module-level function this implementation happens to call. Five go further and assert the exact kwargs:

```python
mock_request.assert_called_once_with(
    "GET", "http://test", headers=..., params=...,
    data=None, json=None, timeout=10,
)
```

**What it cost, concretely.** #388 item 7 asks that a custom credential header not survive a cross-host redirect. The canonical fix is a `requests.Session` overriding `rebuild_auth` — the hook `requests` provides for exactly this, which strips sensitive headers on host change while leaving redirects working. **All 63 sites would have broken**, because `Session().request` is not `requests.request`.

The shipped fix instead passes `allow_redirects=False` only when a request carries a header from a named set, and fails loudly on a 3xx. It is a good fix on its merits — narrower blast radius, fails loud per ADR-011, and does not disable redirects for the eleven sources that share the function. **But it was chosen partly because the better-known one was unaffordable, and that is worth recording.**

**Two details that make this sharper than "tests use mocks".**

1. **`Authorization` was deliberately excluded** from the sensitive-header set. It is genuinely unnecessary — `requests` already strips it on host change — but it is *also* the header those five exact-kwarg assertions pass. The right answer and the cheap answer coincided here. They will not always.
2. **The guard checks `status_code`, not `resp.is_redirect`**, because a bare `MagicMock` has a truthy `is_redirect` and would have made every UCDP test raise. The production code carries a comment saying so. **Test-shape has leaked into a production branch condition** — small, and exactly the kind of thing this entry exists to make visible.

**Tier 4, not 3.** Nothing is wrong and no data can be corrupted; the tests pass and test what they claim. The cost is entirely future: a change that should touch one file touches ten. Not dismissed as noise because it has already redirected one design decision, on the day it was found.

**Not fixed here, and possibly not worth fixing.** Rewriting 63 sites to patch at a seam of our own choosing is a large mechanical change with real risk of weakening what the tests assert, in exchange for a benefit nobody needs today. WET-before-DRY applies to test doubles too. The point of this entry is that the next person meets the constraint in writing rather than three hours into an implementation.

**Adjacent, verified, not a concern.** The same cross-host question for the *other* two credential carriers was checked: `urllib` (`datafactory_query/defaults.py`) copies every header but `content-length`/`content-type` onto a redirected request, and **was** leaking the netrc basic-auth credential — fixed in #388 with `add_unredirected_header`. `aiohttp` 3.13.5, reached via fsspec in `backends_zarr.py`, already does `if url.origin() != redirect_origin: auth = None`, so it is safe. The declared floor is `aiohttp>=3.9` and **it was not verified that 3.9 carries that strip**; `uv.lock` pins 3.13.5, so every environment built from the lock is safe.

Cross-ref: C-322 (the redaction this layer performs), C-345, ADR-011 (fail-loud). GitHub: #388.

### C-355: The observation boundary is inferred from a run of zeros, and says the running month is fully observed

**Source:** Investigation of #476 (CRAF'd) and #420 (views-pipeline-core), 2026-08-24, while writing ADR-052. Found by reading the live store, not by a failing test.

**Trigger:** **Before any consumer builds logic on the newly published `last_valid_month_ids`**, and before adding a source whose coverage can outrun UCDP's. Also fires if a new source is added whose reporting lag differs from UCDP's.

**2026-11-21 — ~~C-352~~ merged in (`/review-rr strategic`).** C-352 said the boundary is *UCDP-scoped but generally named*: computed from `ged_*` features only while the grid carries ACLED, GHS-POP, GHS-BUILT-S, V-Dem, SHDI and GAUL. This entry says the boundary is *inferred rather than declared*. They are two faces of one defect — the published frontier is neither the store's nor anybody's stated claim, it is a guess drawn from one source's zeros — and they reach the same consumer by the same path: views-postprocessing uses the value to decide which months are marked **fabricated in the FAO delivery**, and views-models uses it to gate liveness. C-352's open question is carried over unchanged: **confirm with views-postprocessing whether UCDP-scoping is what their observed/fabricated split intends.** The remedy is also shared — the declared bounds already exist in the ingestion ledgers (`ucdp_candidate.max_date_start`, `ucdp_annual.max_date_start`, `acled.max_date`, `shdi.year_range`), so reading them answers both faces at once.

**Location:** `scripts/export_zarr.py:280-296` (the global boundary), `scripts/assemble_grid.py:820-822` and the four sibling blocks (the per-source ones, same method). Consumed by `views-postprocessing/delivery/observed_range.py`.

**The mechanism.** A month is marked observed when the source's slice sums to more than zero:

```python
has_data = ucdp_slice.sum(axis=(1, 2, 3)) > 0
```

That is an inference about the world drawn from the data alone, and it is wrong in both directions:

- **A genuinely all-zero month reads as unobserved.** Globally implausible for UCDP; entirely plausible for a source with narrower scope, and this is the exact inference views-pipeline-core's ADR-040 forbids them from making. We make it for them, one layer up, and publish the result as fact.
- **A partially-reported month reads as complete**, because *any* non-zero cell in the month satisfies the test. This is the live case.

**Measured, not theorised.** The store served on 2026-08-24 was exported **2026-08-21 03:08** and declares:

```
last_valid_month_id  560
last_valid_date      2026-08
```

Month 560 is August 2026 — **the month the export ran in**, three weeks old. It cannot have been fully reported by any source. Every consumer reading that attribute is being told a partial month is complete.

**Why Tier 3 and not 4.** No stored value is wrong — the numbers in the grid are correct. What is wrong is a **label**, and views-postprocessing uses that label to decide which months are marked *fabricated* in the delivery to FAO (`crafd/managers/crafd.py:188`, `unfao/managers/unfao.py:188`). A partner-visible classification rests on it. Same tier and the same reason as C-352, which is about the same attribute's scoping.

**Why Tier 3 and not 2.** Nothing is silently corrupted and the direction of the error is conservative in the case that matters most: marking a partial month *observed* means views-postprocessing ships it as history rather than dropping it — visible as thin data, not as a missing month.

**The fix exists and was deliberately not taken here.** The declared bounds are already recorded at harvest: `ucdp_candidate.max_date_start` (`2026-03-31` in the local ledger), `ucdp_annual.max_date_start`, `acled.max_date`, `shdi.year_range`. Reading those instead of summing would answer the question from the source's own statement rather than from a guess about its data.

It was deferred because **it changes the value of a number three repositories already read**, and ADR-052's change makes five sibling values visible for the first time. Doing both at once would confound "the value moved" with "the value appeared", and the first consumer to notice would not know which had happened. Sequencing, not reluctance.

**This entry exists because of what ADR-052 was written to fix.** ADR-047 line 68 deferred a decision with no owner, no trigger and no issue; it was raised twice from outside the repository before anyone took it, the second time by a partner-facing consumer with a month of zeros they could not explain. A deferral without a C-number is the same failure in a different file.

Cross-ref: C-352 (the same attribute's UCDP scoping — open, with views-postprocessing), C-130 (zero-filled future months, the concern the attribute was added for), ADR-052, ADR-047. GitHub: #476, #420.

### C-356: A quarter of a million deaths in one cell, kept there on purpose, tracked by nothing

**Source:** `/graphify` knowledge-graph traversal (2026-09-02), following an AMBIGUOUS edge between two rationale nodes — *"Clean-room design: no legacy system to match"* (ADR-028) and *"VIEWSER GedLoader parity as the primary constraint"* (ADR-023). The graph connected a design stance to its cost across three documents that never cite each other.

**Trigger:** **Before the next consumer trains on or reports cell-level UCDP fatalities**, confirm which `spatial_distribution` strategy built the delivered store. Also fires the moment viewser parity stops being a project goal — at which point the parity default is no longer a reason, only a habit.

**Location:** `src/datafactory_viewpoint/spatial_distribution.py`, `src/datafactory_viewpoint/builders/ucdp_v1.py` (strategy resolution), `docs/ADRs/049_spatial_distribution_of_imprecise_ucdp_events.md`, `reports/2026-06-28_ucdp_spatial_distribution_of_low_precision_summary_events.md`.

**The measurement.** UCDP records events with `where_prec >= 4` — location known only to admin-1 or coarser — and must still attach one lat/lon, so it uses a regional centroid. For the Tigray war that centroid lands in **cell 148759**:

| | |
|---|---|
| Cell 148759 (Mekelle, Tigray) | **273,076 fatalities** |
| Panel 99.99th percentile | 255 |
| Panel median | 0 |
| Ratio to next-worst African cell | **3.4x** |

**Systemic, not one bad record.** Cell 150919 (79,841 deaths) is the 1999–2000 Eritrea–Ethiopia border war, same `where_prec=5` mechanism, twenty years apart.

**Why it is still there.** The repository already does the *temporal* version of the right thing — `even_split` in `temporal_distribution.py` spreads date-imprecise events across their months. There is no spatial analogue, and the report says why in terms this entry exists to make trackable: *"Today datafactory deliberately reproduces this (it targets viewser production-parity)."*

So one axis of the same imprecision is corrected and the other is not, for fidelity to a system being migrated away from.

**Correction 2026-10-26 — the paragraph above is wrong about production, and the error ran for four months.** `even_split` is the dataclass default but **not what production uses for the UCDP annual source.** `profiles.py:103` sets `source_distribution_map={"annual": "date_end_only"}`, so an annual event receives **no temporal distribution at all** — its whole span is booked to its `date_end` month. Measured in `data/viewpoint/production_parity.parquet`: cell 148759's peak month-id 504 (2021-12) holds **113,395**, of which **113,368 is one event** (UCDP id 463131, `where_prec=5`, `date_prec=5`, 2021-01-01 → 2021-12-31). Not ~9,447 x 12.

**So neither axis is corrected in production, and this entry claimed one was.** The `121,915` peak-month figure quoted above and in the June report is from the `even_split`/gold path, which production does not take for this source — the number everyone cites was produced by a different strategy than the pipeline runs. The spatial half is tracked here; the temporal half was tracked nowhere until **C-364**, which carries it. See C-364 for the mechanism, the affected cell-months and the modelling consequence.

**What is actually unverified, and why that is the concern.** ADR-049 proposes the mirror strategy and recommends it ship **opt-in, with parity as the default**. Whether that is what shipped — and therefore whether the delivered store contains the concentration today — **has not been confirmed by anyone**. ~~C-304~~ tracked ADR-049's §2 table drifting from its code and was resolved; the far larger question of which mode is live was never registered.

**AMENDED 2026-09-02 — investigated, and the answer is yes on both counts.**

ADR-049 shipped **exactly as it recommended**: the mirror strategy exists (`proportional`), it is opt-in, and parity (`passthrough`) is the default. Production uses parity, so **the concentration is in the served store today.** Four checks, agreeing:

| Check | Finding |
|---|---|
| `spatial_distribution.py` | exists; registers `proportional` and `passthrough` |
| `viewpoint_config.py` | class default is **`proportional`** — the fix, ON |
| `profiles.py` | `production_parity` overrides it to **`passthrough`** — parity, OFF |
| `refresh_pipeline.sh` | calls `build_viewpoint.py` with **no `--profile`**, so the parity profile wins |
| **live store, read 2026-09-02** | **confirmed** |

```
cell 148759 (13.25N, 39.25E)     peak month           121,915
                                 sum 2020-11..2022-12 273,035
5x5 neighbourhood sum                                 284,062
share held by that one cell                             96.1%
```

The peak-month figure matches the 2026-06-28 report's raw value **to the digit**, twenty-six months read from the store the models train on.

**The sharper concern, which the investigation found and the original entry did not state.** The effective default is spread across **three files that must stay aligned**, and nothing asserts that they are:

1. `viewpoint_config.py` declares `spatial_distribution_strategy: str = "proportional"` — read this file alone and you would conclude the fix is on;
2. `profiles.py` overrides it to `passthrough` in the `production_parity` profile;
3. `refresh_pipeline.sh` passes no `--profile`, so the CLI default selects that profile.

**Flip any one and the delivered values change silently.** The intended behaviour holds by the coincidence of three independent defaults, not by any assertion.

**Correction 2026-11-10 — this entry named the wrong downstream tripwire.** The sentence above used to say the flip would move "the artifact digest that views-postprocessing's `test_gaul_lookup_fidelity.py` pins and that FAO is served against". That test pins a *lookup-version string format* and checks GAUL cell-to-country assignment against synthetic digest fixtures; a UCDP allocation change does not touch the GAUL parquets, so it would not have fired. Measured while planning the profile switch. Two consequences worth keeping: a named tripwire that does not exist is worse than none, because it is read as coverage; and the gate that **would** have fired is in a downstream evaluation dossier, which pins the delivered value at cell 148759 / month-id 504 as an exact number. Not cited by path here, per C-358 — naming a sibling's file as the thing that breaks reads as attribution even when the repository is public. views-postprocessing is not unaffected: it carries a strict-xfail freshness gate comparing the served grid's mtime against the GAUL parquets', which any re-assembly moves.

That is why the trigger is now written against the three files rather than against a consumer's future behaviour: a consumer cannot cause this, and an ordinary edit to any of the three can.

**What is NOT in doubt any more:** whether the fix shipped (it did), whether it is opt-in (it is), whether parity is the default (it is), and whether the concentration is live (it is). What remains open is only the question ADR-049 deliberately left to the operator — whether to keep parity now that viewser is being retired.

**Tier 3, not 2.** The values are not silently wrong: they are what viewser produces, deliberately, and a loud report describes them. Not Tier 4 because these are model *training inputs*, the artifact is 3.4x the next worst cell, and a consumer reading cell-level fatalities without knowing about `where_prec` will draw a conclusion about Mekelle that the data does not support.

**The pattern, stated because it keeps recurring.** ADR-047 line 68 deferred a decision with no owner and was raised twice from outside before anyone took it (ADR-052, C-355). This is the same shape: a deliberate choice, well documented in prose, with **no register entry, no trigger and no owner** — so nothing makes anyone revisit it when the reason for it expires. The reason here is viewser parity, and viewser is being retired.

GitHub: #483. Cross-ref: ~~C-304~~ (ADR-049's table drift — the small half that *was* registered), C-357 (the same parity constraint's effect on the ACLED builder), C-355 and ADR-052 (the same unowned-deferral pattern), ADR-049, ADR-023, ADR-040 (count conservation, which the mirror strategy must preserve).

---

### ~~C-357: UCDP's temporal assignment is a swappable strategy; ACLED's is a hardcoded one-liner~~ — DEMOTED

Demoted to tech-debt backlog 2026-11-21 (`/review-rr strategic`): correct today and an asymmetry only. The trigger requires ACLED to gain multi-day or date-imprecise events, which its event model forbids — ACLED events are single-day atomic records. Re-register if that event model changes. Original text below, unedited.


**Source:** `/graphify` traversal (2026-09-02), comparing the two builders' shapes after the graph flagged their rationales as related-but-unresolved.

**Trigger:** **If ACLED gains multi-day or date-imprecise events, or a second temporal profile is wanted for ACLED.** Then the change lands inline in the builder, where UCDP would absorb the same change as a config value.

**Location:** `src/datafactory_viewpoint/builders/ucdp_v1.py` (strategy resolution from config), `src/datafactory_viewpoint/builders/acled_v1.py` (`_assign_date_month`), `src/datafactory_viewpoint/temporal_distribution.py`.

**The asymmetry.** UCDP resolves `survivorship_fn` and `distribution_fn` from config through a registry, with a `production_parity` profile selecting `date_end_only`. ACLED calls a private one-liner inline in a list comprehension.

**Correct today, and correct for a reason that is written down.** `docs/sources/acled.md` states it: *"Events are single-day atomic records — no multi-day spanning — which simplifies temporal assignment compared to UCDP."* With `date_start == date_end`, "assign from `date_end`" and "extract the month" are the same operation. Adding a strategy registry for one call site would fail the repository's own WET-before-DRY rule.

**What is worth recording is the cause, not the shape.** UCDP has the seam **because a legacy system had to be matched**; ACLED lacks it because clean-room design gave no reason to build one. The extensibility difference between the two sources is a side effect of a migration constraint, not a design decision anyone took — and it will outlive the constraint.

**Tier 4.** Nothing is wrong, no data is affected, and the current shape is the right one under WET-before-DRY. The cost is entirely future and entirely bounded: one source's temporal policy is configurable and the other's is not.

Cross-ref: C-356 (the same parity constraint, where it costs something now), C-164 (cross-layer WET debt — the rule that makes ACLED's inline form correct), ADR-023, ADR-028.

### C-358: The register is public, cites sibling repositories constantly, and nothing checks which of them are private

**Source:** Self-inflicted, 2026-09-08. Caught by a visibility check run for an unrelated reason — confirming whether views-postprocessing's fidelity test could be named in a partner-facing document — not by any guard.

**Trigger:** **Before citing a views-platform repository by file path in this register or in a public issue**, check it against the list below. Also fires when a repository changes visibility, or a new private one appears.

**Location:** `reports/technical_risk_register.md` (public), and every public issue in this repository.

**What happened.** A C-353 amendment cited views-faoapi's route definitions as `managers/api.py:600,613,620,627` and `:1095`. The finding was correct and load-bearing — it re-tiered C-353 from 3 to 2. But **views-faoapi is private**, and those line numbers were published into this register and into public issue #471. Both were corrected within the hour; the register keeps the correction visible rather than overwriting it.

**Why it is worth an entry rather than just a fix.** This is the second instance of the same mechanism. ~~C-328~~ is the first: the go-public redaction removed the admin username, and a register edit four days later re-published it. Different content — identities there, private-repo internals here — but the same shape: **a public artifact, edited constantly, with no screening step.** Two instances make it a pattern rather than an accident.

**The check is a lookup, not a judgement.** Recorded so the trigger is answerable in seconds. As of 2026-09-08, of 32 `views-platform` repositories:

**PRIVATE (15)** — `views-faoapi`, `views-bayesian`, `views-impact`, `views-lab00`, `views-transforms`, `views-uncertainty`, `views-activelearning`, `views-markov`, `views-ingester`, `views-nowcasting`\*, `views-dashboard-v1`, `views-dashboard-v2`, `views-predcomp-dashboard`, `ensemble-updater`, `internal-documentation`, `demo-repository`

**PUBLIC (17)** — `views-datafactory`, `views-postprocessing`, `views-pipeline-core`, `views-models`, `views-frames`, `views-appwrite`, `views-crafdapi`, `views-evaluation`, `views-reporting`, `views-baseline`, `views-stepshifter`, `views-hydranet`, `views-r2darts2`, `views-impact-results`, `docs`, `.github`, `ideas-fastforward-2025`

\*Re-check before relying on this list; it is a snapshot and visibility changes without notice.

**The surprising members are the ones that matter.** `views-postprocessing` and `views-appwrite` are **public** — so citing their tests and contracts, as this register does throughout, is fine. `views-faoapi` is **private** despite being the FAO-facing delivery service, which is exactly why it was the one to get wrong.

**Tier 4.** No credential, no correctness impact, and the specific exposure was route names FAO already uses plus line numbers worthless to anyone outside. It stays on the register because the *mechanism* will recur — the next edit that cites a private sibling will look exactly as reasonable as this one did.

**A guard was considered and not built.** A pre-commit or CI check could grep register diffs for `<repo>/<path>.py:<line>` and fail on a private repo. It was declined for the same reason the equivalent username guard was declined under ~~C-328~~: 14 test files already read this register, and each new gate sits on the path of every future edit. The lookup table above is the cheaper instrument, and unlike a guard it also helps the person who is *about* to write the citation rather than only the one who already did.

**A better reason not to cite privately than "it is private".** The fao02 session, told the fidelity test *was* safe to name, declined to name it anyway: naming a repository as the thing whose test fails reads as attribution however carefully it is phrased. That is a stronger standard than visibility, and it also caught an inconsistency inside their own document — a note whose Topic C asks FAO whether a private repository may be published should not, in Topic G, casually cite that repository's internals. **Visibility is the floor, not the test.**

Cross-ref: ~~C-328~~ (the first instance of the same mechanism — identities rather than repositories), C-353 (the amendment that carried the disclosure), C-323 (the same "public artifact, unscreened content" family on the server side). GitHub: #471.

### C-360: A 429 is waited out per request; nothing bounds the waiting across a run

Successor to ~~C-72~~, registered on its resolution rather than discovered separately: #511 fixed the *classification* (429 is retryable) and deliberately did **not** add a budget.

**What is bounded.** Per request, a 429 costs at most two sleeps. With no `Retry-After` that is 30s then 60s, plus up to 5s jitter each — **≤100s, then the request fails loud.** A `Retry-After` above the 120s ceiling fails immediately. So no single request can stall a run.

**What is not bounded.** The pipeline-wide total, which is linear in request count. ACLED alone walks roughly thirty years of data; a world where every request is rate-limited once and then succeeds adds ~30s per request, which is hours on top of an already ~7-hour run. The pipeline's only global bound is the healthchecks.io `/start` ping and its grace window (`scripts/refresh_pipeline.sh`), which converts a stalled run into an alert rather than silence.

**Why no budget was built.** A global retry budget is a permanent guard in shared code, on the path of every future change to every source — the exact cost this project has measured elsewhere (one sibling repo's config validator grew 303 → 1,167 lines and 17 → 111 guards). The out-of-band grace window is pre-existing machinery already doing the job, and ADR-051 established out-of-band alerting that does not block the pipeline as the preferred instrument. Adding a second, in-code budget would duplicate it with worse failure behaviour.

**Tier 4.** No correctness impact and no silent failure: the outcome is a longer run or a loud abort, both visible. It is on the register because the trigger is specific and foreseeable rather than hypothetical.

**Trigger: before harvest concurrency is raised above 1, or the first run whose wall clock exceeds the monitoring grace window.** At concurrency 1 the arithmetic above holds; at concurrency *n* it does not, and the jitter that currently decorrelates nothing starts to matter.

**Location:** `src/datafactory_http/retry.py` (`_rate_limit_delay`, `_RATE_LIMIT_MAX_WAIT_S`), `scripts/refresh_pipeline.sh` (the `/start` heartbeat that is the de facto bound).
**Source:** #511 implementation, 2026-10-21. Registered as the named residual of a fix rather than found by an audit.
**2026-11-21 — ~~C-70~~ merged in (`/review-rr strategic`), answering the question the paragraph below used to ask.** C-70 was *"no circuit breaker for the UCDP API: after `max_retries` exhaustion every harvest attempt re-exhausts its retries against a known-dead endpoint."* That is this entry at a different scope — C-70 bounded the *endpoint*, this one bounds the *run* — and one remedy closes both, so they no longer sit open as two deferrals of the same decision. C-70's trigger (*before a second operator runs harvests concurrently, or before harvest concurrency is raised above 1*) is already this entry's first trigger; its source was Nygard, expert review #4, DDIA Ch.7 p.231 and Ch.8 pp.281-283, which is retained here.

Cross-ref: ~~C-70~~ (merged in 2026-11-21), ~~C-72~~ (resolved predecessor), ADR-018 Timeout Policy, ADR-027's 2026-10-21 amendment.
### C-361: `scan` reads the grid once per feature because the feature axis is the contiguous one

The residual of #501 and the finding of #516. #501 established *where* the export's five hours go; it
could not say *why*, and the honest statement in its report was "something is non-linear and we do not
know what". For `scan`, we now do.

**The mechanism, arithmetic first.** `grid.npy` is **37,349,683,328 bytes** — shape `(456, 360, 720, 79)`
`float32`, C-order, strides `(81907200, 227520, 316, 4)`, read from the file header rather than inferred.
F is the last and therefore contiguous axis, so `grid[:, :, :, i]` steps 316 bytes between wanted
elements. A 4096-byte page yields `4096 / 316 = 12.96` of them — **51.9 useful bytes per page, 1.27%
utilisation.** One pass must therefore touch every page in the file to collect 1/79 of it, and
`export_zarr.py:252-263` does that 79 times. The code's own comment already said this; what did not
exist was the number.

**Measured, 2026-10-22, `views-datafactory-00`, production numpy 2.4.3** (`e1_raw_2026-10-22.jsonl`):

| F | wall/pass | `read_bytes`/pass | amplification | MB/s |
|---:|---:|---:|---:|---:|
| 1 | 122.35s | 37,351,559,168 | 1.000× | 305.3 |
| 2 | 126.05s | 37,355,397,120 | 2.000× | 296.4 |
| 4 | 125.63s | 37,355,213,824 | 4.001× | 297.3 |
| 8 | 109.76s | 37,355,058,176 | **8.001×** | 340.3 |

Amplification was measured from `/proc/self/io` `read_bytes` — bytes fetched from the block device —
not inferred from a clock, which is what makes it a measurement of the mechanism rather than a model
fitted to a duration. Production's 79 passes therefore move **2.951 TB** to traverse a 37.35 GB file.

**It is not CPU.** At F=8, `utime/wall = 0.0198` and `stime/wall = 0.3648`. Extrapolated to 79 passes:
**171.5s** of arithmetic, **3,163.1s** of kernel fault servicing, ~5,336s blocked on disk. **98% of the
phase is moving bytes.** Validity check: `79 × 109.76 = 8,671.0s` against the measured 8,434.2s —
**1.028×**, so the account covers the phase rather than merely being consistent with it.

**Why this is Tier 3 and not Tier 2.** Nothing is silently wrong and nothing fails: the outcome is a
slow run, visible in the ledger, inside the monitoring grace window. But the cost is quadratic in
feature count — 43 features cost ~14 min in June, 79 cost 2h20m — and the next source is the 10th
(C-29's trigger) with 20–50 features. That is a scheduled change, not a hypothetical one, which is
what lifts it above Tier 4.

**The remedy, and what it does not fix.** Three rows, with the labels kept honest:

| | export `scan` | basis |
|---|---:|---|
| today | 8,434.2s | **measured** |
| enough RAM to cache the grid | ~3,400s | inferred — removes the wait, keeps the mapping |
| traverse the grid once | ~165s | inferred from the F=1 pass and the utime split |

Both collapse disk reads to 37.355 GB; only the second removes the 79 mappings. **This is why 64 GB of
RAM is not the remedy** — it buys ~1.4h of a 7.4h pipeline, recurring, expiring as the grid grows by a
feature, and is beaten roughly 20× by a code change that costs nothing. Recorded here because the
purchase question will be asked again.

**Not implemented, deliberately.** `reports/post_mortems/2026-10-20_release_v1150.md:339-341` forbids
optimising the export before a production number exists; the number exists, and #516 was a measurement
spike whose own terms excluded optimisation. Whether `scan` needs to exist at all is open:
`source_sums` serves the ADR-011 / C-144 per-feature verification, and whether that check needs a
strided traversal per feature or could read the same bytes once is the question the fix would answer.

**What this does not touch.** `write` is **8,558.9s, 48.2% of the export** — larger than `scan`, wholly
unexplained, and untouched by either remedy above. It is the largest open question about the export and
is recorded in `reports/investigation_zarr_export_cost/findings.md` §5 item 3, not here, because an
unexplained duration yields no trigger that passes the quality gate. Registering it would add a row
that says only "we do not know".

**Trigger: before the 10th source's features enter the grid, or before export time is used to justify
hardware spend.**

**Location:** `scripts/export_zarr.py:252-263`.
**Evidence:** `reports/investigation_zarr_export_cost/pre_analysis_plan.md` (pre-registered 2026-10-22,
before any timing, with four refutation criteria), `e1_results.md`, `e1_raw_2026-10-22.jsonl`,
`findings.md` §1.1 and §5.
**Source:** #516 (SPIKE, epic #518 S5), measurement on production hardware.
Cross-ref: **C-343** (which filed the 5× export regression as #501), C-29 (10th source), C-144
(`source_sums`' reason for existing), C-362 (the hardware premise this spike had to correct before it
could run), ~~C-223~~ (memmap in compilation — the same access-pattern family, resolved).

### C-362: The server was rescaled and the rescale was never recorded, so two ADRs reason from a false premise

Found while filling in the machine slot that #515 insisted on — *a production measurement without the
machine it ran on is not reproducible* — and it immediately falsified the premise of the next story in
the same epic.

| | documented | measured 2026-10-21 |
|---|---|---|
| vCPU | 4 | **8** (AMD EPYC-Genoa) |
| RAM | 8 GB | **16 GB** (`MemTotal: 15982924 kB`) |
| swap | 2–4 GB, "added as a fix" | **16 GB** swapfile |
| root disk | 160 GB | 150 GB usable |

The repo documents the procedure that produces exactly this machine
(`docs/guides/server_operations.md:534-536`, Rescale to CPX42), and the box has been up since
**2026-05-28 08:50 UTC**, consistent with that power-off. The rescale was performed, it worked, and
nothing wrote it down.

**The registrable part is not the figure — it is that conclusions were drawn from it.**

- `docs/ADRs/030_raster_tooling.md:82` justifies the Rust raster path on *"memory predictability. The
  production server has 8 GB RAM."*
- `docs/ADRs/035_vdem_as_democracy_source.md:140` concludes *"No OOM risk"* for V-Dem's ~4.1 GB from the
  same premise.
- `docs/guides/server_operations.md:499` tells an operator *"The CPX32 has 8 GB RAM"* and derives swap
  advice from it.

Neither ADR is shown to be wrong. A 37.3 GB grid exceeds 32 GB addressable either way. What is
established is that **their stated premise is false**, which is enough to require re-checking and not
enough to overturn anything.

**The demonstrated cost, which is why this is on the register rather than only in a report.** #516's
hypothesis was that *crossing the RAM boundary* inverts `scan`'s share of the export. Written against
8 GB, the overcommit under test was 4.7×; measured, it is **1.17×** (16 GB RAM + 16 GB swap against a
37.35 GB grid). The spike had to be re-premised before it ran. Had it not been, it would have produced
a confident answer to a hardware-purchase question from a premise off by a factor of four.

**A confound that outlives the premise, and will be re-derived by anyone who does not read this.** The
comparison that motivated the spike — June's 43 features at ~14 min against October's 79 at 2h20m —
moved two variables at once. The June laptop had 32 GB RAM + 2 GB swap = **34 GB addressable against
the server's 32 GB, within 6%**, so the hardware barely differed; the feature count nearly doubled.
Only a feature-count sweep at fixed hardware separates them. That experiment (E2) was
**pre-registered and then recorded as superseded** rather than pending, because its purpose was sizing
a RAM purchase that C-361 says not to make. **If the RAM option is ever revived, E2 is the only
experiment that answers it**, and the June/October delta on its own is not evidence.

**A correction to this entry's own occurrence count.** `findings.md` §4.4 counts *13 occurrences across
11 files* from `grep -rn "4 vCPU\|8 GB RAM" docs/ reports/`. One of those hits is
`reports/technical_risk_register.md:1571` — C-173's **original** text, preserved beneath its dated
2026-05-28 update, which already records the rescale correctly. That is the register's own convention
for records, not a stale copy, so the actionable set is smaller than the grep suggests. The remainder
splits the way C-343 established: live guides get edited, dated records (the deployment log, the
post-mortems, the two sprint plans) get dated amendments, and ADR-030 and ADR-035 get dated amendments
because both are decisions that reasoned from the figure.

**Tier 4.** No correctness or reliability impact: the server is *better* than documented, so every
conclusion drawn from the pessimistic figure is conservative rather than unsafe. The cost is analytical
— wrong premises in two ADRs and one near-miss on a spending recommendation. Consistent with C-343,
where stale duration figures that could license killing a healthy run also stayed low-tier.

**Trigger: before any analysis, ADR or purchase decision rests on the server's RAM or vCPU figure, and
at the next rescale.**

**Location:** `docs/ADRs/030_raster_tooling.md:82`, `docs/ADRs/035_vdem_as_democracy_source.md:140`,
`docs/guides/server_operations.md:499`, `docs/guides/hetzner_deployment_log.md:22,370`,
`reports/rd_plan_bounded_memory_compilation.md:51,310`, `reports/sprint_plan_bounded_memory.md:223`,
`reports/sprint_plan_s3_hetzner_deployment.md:16,40`, and three post-mortems.
Correct figures: `reports/pipeline_performance_profile.md:155`,
`reports/investigation_zarr_export_cost/findings.md` §4.4.
**Source:** #515 (S4), confirmed by direct measurement on the box 2026-10-21/22.
Cross-ref: **C-343** (same family — a figure duplicated into many documents and derived from none;
that entry's rule *"a consolidation must verify what it promotes"* is this one's mechanism in the
other direction), **C-361** (the spike whose premise this corrected), C-173 (server memory headroom,
whose dated update already carries the right numbers), C-345 (exit 137 is not green).
GitHub: #518.

### C-363: `pipeline_duration.json` is written only on success, so after a failure it reports the last good run

`scripts/refresh_pipeline.sh:336-341` writes the duration record *after* the success path has already
cleared the failure sentinel. A run that aborts therefore leaves the previous success's file in place,
unchanged and newest. The 21 October ACLED 429 abort is the worked example: the file an operator would
have read that morning described the September run.

**Why it is not merely absent.** Absence would be informative. A stale file is not: two operator-facing
documents send the reader to it by name (`docs/guides/server_operations.md:278,295`,
`docs/guides/server_quickref.md:153`), and the only thing distinguishing stale from fresh is the
embedded `finished` timestamp, which nothing prompts the reader to compare against the run they are
diagnosing.

**Tier 4.** Detectable — the timestamp is right there in the file — and it corrupts no data. It costs
diagnosis time at exactly the moment diagnosis time is expensive, which is the same cost C-343 measured
for stale duration *estimates*; this is the same defect in the measured record.

**Also the reason a failed run contributes nothing to the duration series.** Every abort is a gap, and
a gap is indistinguishable from a month that was skipped under ADR-041. So the series cannot answer
"did this get slower" across any period containing a failure — which, given C-361's quadratic growth,
is the question most likely to be asked of it.

**Trigger: before the duration record is used to answer whether a run got slower, or how far a failed
run got.**

**Location:** `scripts/refresh_pipeline.sh:336-341` (success-path write), `on_failure()` (no
corresponding write); read per `docs/guides/server_operations.md:278,295` and
`docs/guides/server_quickref.md:153`.
**Source:** #518 follow-up list; sharpened from "not written on failure" to "reports the previous run"
during the #516 spike, 2026-10-25.
Cross-ref: C-91 (the concern the duration record was built for), **C-343** (stale figures licensing
wrong operator action), C-345 (a failed run's record must not read as a successful one), **C-361** (the
growth this series would be used to watch).

---

### C-364: A UCDP annual event's whole span is booked to one month under `production_parity` — `date_end_only`, not `even_split` — [OPEN]

| Field | Value |
|-------|-------|
| ID | C-364 |
| Tier | 3 |
| Source | Reached this repository 2026-10-26 as a confirmation request from a downstream modelling session, relayed from **finding O-12 of a delivery-note joint review**, where it was raised by that review's *opponent* seat — not by the modelling session itself, and not by any guard or audit here. O-12's own form is worth keeping: it observed that an earlier note had asked the recipient to settle the 113,395-fatality cell *before* producing numbers from it, and that the later note produced them without mentioning it. The cell was in a delivered MCR denominator either way. |
| Trigger | **When the delivered partition is extended past month-id 504.** UCDP 463137 (121,848, 2022-08-24 → 2022-10-24) lands in cell 148759 at month-id 512–514, larger than the artifact already present. Also before any change to the three-file distribution default (see C-356). |
| Location | `src/datafactory_viewpoint/profiles.py:103`; `src/datafactory_viewpoint/temporal_distribution.py:103` (`date_end_only`) and `:116` (`even_split`); `src/datafactory_compilation/pregridded_compilation.py` |

**Correction 2026-11-21 — everything below measures a profile the pipeline no longer selects.**
`scripts/refresh_pipeline.sh` sets `VIEWPOINT_PROFILE="kgi_kti_activity"`, and that profile
(`profiles.py`) sets `source_distribution_map=None` with `distribution_strategy="activity_weighted"`.
`date_end_only` is not applied to the annual source in the served store, and has not been since
2026-11-10. The measurement below is kept because it is a correct measurement of
`production_parity`, and because the *delivered-feature* half of the finding survives the switch
untouched: the 79 features still carry no `date_prec` and no `where_prec`, so a consumer still
cannot see how any event was placed in time. Re-measure the concentration under
`kgi_kti_activity` before quoting a number from here. This entry was read as a statement about
production on 2026-11-21 and relayed outside the repository; see C-336's fifth addendum.

**The mechanism.** `date_end_only` assigns every event to its `date_end` month regardless of span. The `production_parity` profile applies it to the UCDP **annual** source via `source_distribution_map={"annual": "date_end_only"}`, so a UCDP summary event with `date_prec=5` — a date known only to a range longer than a month — has its entire toll placed in a single cell-month. `even_split`, which would divide the span across its months, is the `ViewpointConfig` default and is **never reached for this source**.

**The measurement.** From `data/viewpoint/production_parity.parquet`, `type_of_violence=1`, cell 148759:

| month-id | UCDP id | best | where_prec | date_prec | span |
|---|---|---:|---:|---:|---|
| 504 (2021-12) | **463131** | **113,368** | 5 | 5 | 2021-01-01 → 2021-12-31 |
| 504 | 425658 | 24 | 2 | 1 | single day |
| 504 | 500797 | 2 | 1 | 1 | single day |
| 504 | 425755 | 1 | 1 | 1 | single day |

113,368 + 27 = **113,395**, which is the delivered `ged_sb_best` for that cell-month. One event, one year, one month.

**Scope, in a 457–504 window.** Four cell-months are imprecision-driven, out of 26 at or above 500:

| gid | month-id | date | total | driver |
|---|---|---|---:|---|
| 148759 | 504 | 2021-12 | 113,395 | `date_prec=5` **and** `where_prec=5` |
| 187654 | 491 | 2020-11 | 5,503 | `date_prec=5` **and** `where_prec=5` |
| 187655 | 490 | 2020-10 | 1,370 | `where_prec=5` only (~45 exact-day events on one centroid) |
| 146599 | 502 | 2021-10 | 604 | `where_prec=5`, `date_prec=4` |

Those four carry **120,872 of 323,343** total mass — **37.4%**. The other 22 have no imprecise mass at all. Two sanity checks came out clean and are worth recording because they bound the claim: cell 148759 at month-id 494 (1,934) is a precisely-located single-day village strike (UCDP 510583, `where_prec=2`, `date_prec=1`) and is **real**; so is 148758 at month-id 498.

**The distinction that matters, and it is not the one C-356 draws.** Only the first two rows are *temporal* artifacts — an episode that is not a monthly observation of anything. Row three is ~45 genuinely exact-day events whose *location* is coarse: a correct time series in the wrong place, which belongs in a placement diagnostic rather than being excluded.

**Why this is worse than the spatial half it was mistaken for.** The spatial defect is in principle reversible — ADR-049 shipped a `spatial_distribution` strategy and it is merely off. The temporal defect **destroys information**: twelve months are collapsed into one with no record of which, and no amount of downstream work recovers the distribution. The half nobody had written down is the half that cannot be undone.

**The modelling consequence**, in the words of the consumer that found it: a 365-day episode booked to one month is not a monthly observation of anything, and a monthly model is being asked to fit it. It cannot and should not. With no flag reaching the model — the 79 delivered features carry `ged_{sb,ns,os}_{best,count}` and `acled_*`, and no `date_prec`, `where_prec` or aggregation marker — these cell-months are indistinguishable from real massacres, and they are among the largest values in the target. The loss sees them as the most important cells in the data. A measured consequence: on that consumer's scored window, excluding the four changes the `500+` bin's predicted-per-actual ratio from 0.4 to 1.0 and leaves every bin below 100 byte-identical.

**Tier 3, not 2.** Consistent with C-356, which adjudicated the same question for the spatial half: the values are not *silently* wrong in the sense Tier 2 requires — they are what viewser deliberately produces under production parity, the behaviour is a configured strategy rather than a defect, and nothing about the delivered pipeline is broken. Not Tier 4 because these are model *training inputs*, four cell-months hold 37.4% of the target's mass in a real scored window, and a consumer reading cell-level fatalities without knowing about `date_prec` will draw a conclusion the data does not support — which is exactly what happened, and it took a cross-session query to resolve.

**Not fixed, and not to be fixed from here.** `source_distribution_map={"annual": "date_end_only"}` is **under a formal hold with Håvard** and must not be changed on this entry's authority. C-356's trigger states the reason in general terms: the distribution default is spread across `viewpoint_config.py`, `profiles.py` and the `build_viewpoint.py` invocation in `refresh_pipeline.sh`, and any single edit silently changes delivered values. (The clause about a views-postprocessing digest was wrong and is corrected under C-356, 2026-11-10.) This entry records the defect; it does not license the change.

**What this does not touch.** Whether `even_split` is the *right* correction is a separate question this entry takes no position on — dividing a year's toll evenly across twelve months asserts a uniformity UCDP does not claim either. Both strategies are encodings of an unknown; only one of them is currently invisible.

**Independent verification.** The affected set was derived from a 2026-06-01 viewpoint parquet; the same 26 cell-months at or above 500 were reproduced downstream from a live 2026-10-25 pull, and the 113,368 + 27 identity holds in both. The relevant GED records are unchanged across four months and two releases.

**Blast radius, as far as it has been checked (2026-10-26).** The modelling session that relayed O-12 reports that its calibration partition is train 121–456 / test 457–504 and its ladder and drift work ran on 421–456 in-sample and 457–469 out-of-sample, so UCDP 463137 at month-id 512–514 is outside everything it currently measures. It also searched its own artifacts for `121,915` and `121,848` — the figures produced by the `even_split`/gold path that production does not take — and found neither in markdown, code or TeX. So the wrong peak-month number has not propagated into that consumer, which bounds this entry's demonstrated reach to this repository's own documents. Not checked elsewhere.

**Source:** `reports/2026-06-28_ucdp_spatial_distribution_of_low_precision_summary_events.md` documents the spatial half and the UCDP precision-code semantics; its §4 reconstruction (~9,447/month) describes the `even_split` path and **not** production, which is how the temporal half stayed hidden.

Cross-ref: **C-356** (the spatial half, whose claim that the temporal axis was corrected this entry falsifies), C-37 (`date_prec=5` semantics — resolved, fail-loud on *unknown* values, which these are not), ADR-049 (the spatial strategy that exists and is off), ADR-023 (summary-event detection), C-153 and C-362 (the same failure shape: a premise asserted once, never re-derived).

---

### C-366: `production_parity` dropped 43,933 events carrying 785,626 fatalities — 22.6% of what that profile delivered — and the number existed nowhere — [OPEN]

| Field | Value |
|-------|-------|
| ID | C-366 |
| Tier | 3 |
| Source | `notebooks/summary_event_allocation.ipynb` §3, written 2026-11-06 while testing the ADR-053 allocator (#533). The notebook set out to assert that all three profiles carry the same total; they do not, and the first attempt at that assertion was wrong. This finding is what the failed assertion uncovered. Not raised by any audit, guard or review. |
| Trigger | **Before the production profile is switched away from `production_parity`.** The switch *adds* 785,626 deaths rather than only redistributing mass, so a consumer diffing totals across the change sees +22.6% before they see anything else, and will reasonably read it as corruption. Also before any statement — in a delivery note, a README or a paper — that this repository's UCDP fatality totals match UCDP's own. |
| Location | `src/datafactory_viewpoint/profiles.py:107` (`exclude_where_prec=(4, 6)` in `production_parity`); the filter itself at `src/datafactory_viewpoint/builders/ucdp_v1.py:94-96` and `:363-366`; `src/datafactory_viewpoint/viewpoint_config.py:88`, where the dataclass default is `()` — no exclusion at all. |

**Correction 2026-11-21 — the trigger fired on 2026-11-10 and nothing checked it.**
This entry's trigger was *"before the production profile is switched away from `production_parity`"*.
The switch happened on 2026-11-10: `scripts/refresh_pipeline.sh` sets
`VIEWPOINT_PROFILE="kgi_kti_activity"`, and that profile sets `exclude_where_prec=()`. **The served
store drops nothing on precision.** The table immediately below is the proof, and it was in this
entry all along — `kgi_kti_activity` carries all 415,991 events and 4,258,880 deaths against
`production_parity`'s 372,058 and 3,473,358. An independent measurement by another session on
2026-11-21, against the served store, found 99.8% of GED v26.1 fatalities present, which is what
`exclude_where_prec=()` predicts and is incompatible with a 22.6% loss.

The title and the summary row said "production drops" in the present tense for eleven days, and the
figure was relayed to the operator and to two peer sessions, one of which nearly carried it into a
paper. **What survives:** `where_prec` 4 and 6 events are now *placed* rather than dropped, which
makes the imprecision visible in the data instead of absent from it — and no delivered feature says
which events those are. That is the live question, and it is #609's.

**The measurement.** Three builds of the same consolidated store, produced by the same `scripts/build_viewpoint.py` the pipeline runs:

| profile | rows | events | all deaths | state-based |
|---|---:|---:|---:|---:|
| `production_parity` | 372,303 | 372,058 | 3,473,358 | 1,955,611 |
| `kgi_kti_distributed` | 2,815,165 | 415,991 | 4,258,880 | 2,557,595 |
| `kgi_kti_activity` | 2,654,111 | 415,991 | 4,258,880 | 2,557,595 |

**43,933 events** are in the two new builds and in no production build. They carry **785,626 fatalities**, which is **+22.6%** on production's own total. Their `where_prec`: 38,602 at 4, 5,325 at 6, 6 everything else. Their `type_of_violence`: 36,608 state-based, 2,755 non-state, 4,569 one-sided.

**The mechanism, and the part of it that is inconsistent rather than merely lossy.** UCDP's `where_prec` runs 1 = exact point, 2 = ≤25 km, 3 = admin-2, 4 = admin-1, 5 = larger than admin-1, 6 = country, 7 = international (ADR-049:19). `production_parity` excludes **4 and 6 — and not 5**. So the two *bracketing* classes are dropped while the one between them passes through whole to a regional centroid. That surviving class is exactly the one that puts 113,368 deaths into cell 148759 (C-364) and 273,035 across the Tigray window (C-356). The filter is therefore not a precision threshold: it removes two imprecise classes and keeps the one that does the visible damage.

**Why this is a finding when the behaviour is documented.** ADR-049:29 states the filter plainly, and ADR-049:81 names its cost: *"Loses real deaths but eliminates false hotspots."* Both are true and neither is new. What did not exist anywhere — not in the ADR, not in a report, not in the ledger's narrative — was **a number**. A reader of ADR-049 learns that deaths are lost; nothing told them it was more than a fifth of the delivered total, or that 36,608 of the lost events are state-based, which is the target most models here fit. The provenance counter `n_excluded_where_prec` exists (that is what resolved C-303) and is written per run, so the count *is* recoverable from a ledger — but it had never been read back and turned into a figure, and no delivered artifact or document carries one.

**Tier 3, not 2.** Consistent with C-356 and C-364, which adjudicated the same question for the spatial and temporal halves. The delivered values are not silently wrong: they are what viewser deliberately produces under production parity, the exclusion is a configured strategy rather than a defect, and the count is logged. Not Tier 4 because these are model *training inputs*, the omission is 22.6% of all fatality mass with no marker in the 79 delivered features, and the magnitude was unmeasured for the five months ADR-049 has been accepted.

**Not fixed, and not fixable from here.** Setting `exclude_where_prec=()` is one of the two changes a profile switch makes, and the profile default is spread across `viewpoint_config.py`, `profiles.py` and the `build_viewpoint.py` invocation in `refresh_pipeline.sh` — C-356's trigger explains why no single edit is safe. ADR-053 is the governance for the temporal half of that switch and records this recovery as a consequence; it does not schedule it. This entry records the magnitude so that whoever switches is not surprised by it.

**Confirmed 2026-11-12 (#548), not corrected.** The epic that measured the delivery defect
asked for these figures to be replaced, on the premise that they had been derived the same
loose way as that epic's own indicative 32.8% — last-version-wins rather than the real
stale-version filter. **That premise was wrong.** The table above comes from three full builds
of the same consolidated store through the same `build_viewpoint.py` the pipeline runs, not
from a shortcut over the store. #548's independent measurement reproduces **43,933 events and
785,626 fatalities exactly**. The entry stands as written, and now carries a second measurement
behind it.

Worth keeping: the epic's own figure was the loose one, and it corrected *downward* (32.8%
eligible → 26.49% displaced) when measured properly. Assuming a neighbouring number shared
that flaw was reasonable and still wrong. A premise about how a number was obtained is
checkable, and checking it took one reading.

Cross-ref: **C-356** (the spatial artifact produced by the `where_prec = 5` class this filter keeps), **C-364** (the temporal artifact in the same cell), **C-367** (the other finding from the same notebook — the opposite sign, mass invented rather than dropped), C-303 (resolved — added the `n_excluded_where_prec` counter that could have produced this number at any point since 2026-06-28), ADR-049 (§Alternatives documents the filter and its cost in words), ADR-053 (names the recovery as a consequence of the temporal decision).

---

### C-367: `ceil_split` reports 96 deaths that appear in no version of the source — live in production — [OPEN]

| Field | Value |
|-------|-------|
| ID | C-367 |
| Tier | 4 |
| Source | `notebooks/summary_event_allocation.ipynb` §3, 2026-11-06 (#533). The check was written to prove the *new* allocators conserve — `assert invented == 0` on both, which passes. The production column was added for contrast and did not come out zero. |
| Trigger | **Before a conservation guard is added that bounds delivered per-event totals by the source maximum.** Such a guard goes red immediately on the current production path, and the cause is this entry rather than whatever change prompted the guard — budget it as part of that work. Also before any claim, in a delivery note or an ADR, that the pipeline conserves fatality mass end to end. |
| Location | `src/datafactory_viewpoint/temporal_distribution.py` — `ceil_split`, via `_split_summary` with `math.ceil`; selected by `src/datafactory_viewpoint/profiles.py:101` (`distribution_strategy="ceil_split"` in `production_parity`). |

**The measurement.** Delivered per-event totals compared against each event's maximum `best` across every version in the consolidated store — a ceiling no profile may exceed:

| profile | events over the ceiling | deaths invented |
|---|---:|---:|
| `production_parity` | 74 | 96 |
| `kgi_kti_distributed` | 0 | 0 |
| `kgi_kti_activity` | 0 | 0 |

**The mechanism, which is documented.** `ceil_split` reproduces the legacy GedLoader's `fix_summary_events`: an event is a summary event if `best > 0`, its span crosses a month boundary, and `best >= span`; each spanned month then receives `ceil(best / span)`. The sum is therefore at least `best` and usually more. The docstring says so outright — *"This may inflate totals (e.g., best=7 over 3 months → 3+3+3=9, not 7)"* — and `uniform_span`'s docstring records the excess as 0.91% across the store for the events `ceil_split` splits. The production-level total is only 96 because `source_distribution_map={"annual": "date_end_only"}` keeps `ceil_split` off the **annual** source, which is where the long spans are (C-364). *That last step is inference from the two configurations, not a separate measurement.*

**So what is the finding.** Not the mechanism, which was written down. Two things: the **production-level number**, which had never been taken, and the **absence of any guard that would notice**. This repository enforces count conservation at four boundaries (C-258, resolved) and asserts placement conservation on exact integer equality, but every one of those checks compares a stage's output to **the stage's own input**. None compares a delivered total to the *source*. An allocator that inflates before the first conservation boundary is invisible to all of them, by construction — which is why a defect that is loud in a docstring is silent in the pipeline.

**Tier 4, and the reasoning is worth keeping because it points the other way first.** By shape this is the register's Tier 1 definition: a delivered value exceeds anything the source ever recorded, with no error signal. By magnitude it is 96 of 3,473,358 deaths — **0.003%** — spread over 74 events, no one of which is large. Impact dominates likelihood and detectability here: nothing downstream turns on 96 deaths, and no consumer could act on them differently if flagged. Tier 4 also because the remedy is already specified and tested rather than needing design — largest-remainder apportionment makes inflation arithmetically impossible, and both apportioned profiles measure exactly zero — so this retires with the profile switch instead of needing its own work. **Not demoted to the tech-debt backlog**, because it is live, it is a correctness defect rather than a maintainability one, and the zero in the other two rows is the only reason anyone can see it.

**Held, not retired — 2026-11-12 (#556).** The condition that made this live has gone:
production moved to `kgi_kti_activity` on 2026-11-10, and both apportioned profiles measure
exactly **0** events over the ceiling and **0** deaths invented. The deployed pipeline was
re-read on the server on 2026-11-12 and names `kgi_kti_activity`, so `ceil_split` is not on the
production path.

It is held rather than retired because the defect is **dormant, not removed**. `ceil_split` is
still a registered strategy, `production_parity` is still a registered profile, and
`build_viewpoint.py` still defaults to it — so naming that profile reactivates the inflation
with no warning. Retiring the entry would record that the problem was solved when what happened
is that the configuration moved away from it.

The arithmetic remedy is now covered by a test that runs in CI rather than by a notebook cell:
composition across both allocation stages is asserted to conserve every extensive field exactly,
on synthetic data, with no real store required (#550). That is stronger evidence than the
measurement this hold was asked to wait for — but it is evidence about the apportioned path, and
says nothing about `ceil_split`, which still behaves exactly as its docstring says.

**Retire this entry when** `ceil_split` is removed from the registry, or when `production_parity`
stops being reachable as a profile. Not before.

Cross-ref: **C-366** (the other finding from the same notebook, opposite sign: mass dropped rather than invented), **C-364** (`date_end_only` on the annual source, which is why this number is 96 and not larger), C-258 and C-242 (resolved — the conservation boundaries that cannot see this, because they compare each stage to its own input), ADR-023 (the summary-event detection rule `best >= span` that `ceil_split` implements), ADR-040 (count conservation invariants), ADR-053 (§Decision adopts exact apportionment, under which this is impossible).

---

### ~~C-368: the spatial allocator's chosen cell never reached delivered data~~ — RESOLVED 2026-11-21 (#607)

**Resolved by measurement, nine days late.** The defect was fixed by #562 on 2026-11-12 and the
fixed allocator built the served grid in **v1.19.0, in production since 2026-11-20** — so the
delivered-data half of this entry is discharged, not only the regression half. It stayed open at
Tier 1 for one reason: its trigger said the proving guards *"skip in CI until #550 lands"*, and
#550 closed on 2026-11-12, the same day. Nobody re-read the clause until `/review-rr prioritize`
on 2026-11-21.

**Checked, not reasoned.** `tests/test_falsification_spatial_allocation_delivery.py` contains no
`pytest.skip`, no `skipif`, no module `pytestmark` and no gated marker — its single marker is an
`xfail(strict=True)` recording C-369's residue, which pytest reports as XFAIL and never as a skip.
In CI run 44920182095 it appears in the XFAIL block and nowhere in the 59-line skip list, so the
module runs there. Re-introducing the defect
with `declared = None` in `_place_events` turns five of the eleven tests in the enclosing module
red — three in `TestAllocationSurvivesCompilation`, two in `TestUnusableDeclaredCellRed`. Of those
five, **three assert on delivered grid values**; the other two assert log substrings and would also
redden for a reworded message. Branch protection catches a regression on the strength of those
three: `test` and `test-py313` are required checks on `development` and `main` with
`enforce_admins: true`, and the module carries no gated marker.

The second mandated drill is stronger still. `_required_columns` says of its own line *"reverting
this line alone must turn the delivery tests red"* — it turns **nine** red, including the four
out-of-range cases that survive the first drill.

**And the breadth is the opposite of reassuring.** Run against all 351 tests that touch
`compile_grid`, `grid_compilation` or `pgid_field`, the same mutation still reddens only those
five: **346 of 351 are blind to it**, including all 39 in `test_compiler.py` and all 24 in
`test_cross_layer_contracts.py`. One eleven-test module guards this boundary and nothing else in
the compiler's test population would notice. That is C-370's thesis as a measurement, and it is
why C-370 stays at Tier 2.

**The register has no Tier 1 entry.** Full narrative in the 2026-11-21 changelog entry.

| | |
|---|---|
| ID | C-368 |
| Tier | ~~1~~ → Resolved |
| Source | `/falsify` claim-mode audit 2026-11-12, after the first production run under `kgi_kti_activity` |
| #607 Q5 | *"Is the comment 'this assertion has never executed' still true?"* **Yes**, checked 2026-11-21. `TestAdr053ComposedGoldenCriterion` is still `skipif`'d on the store and crosswalks, and CI run 44920182095 skips its five tests plus the built-viewpoint guard — the six skips in that file. The synthetic class covers the seam instead of it |
| Trigger | ~~**Fired.** Fixed by #562; the guards proving it skip in CI until #550 lands~~ |
| Location | `src/datafactory_viewpoint/spatial_distribution.py` `proportional`; `src/datafactory_compilation/grid_compilation.py` `_place_events`, `_required_columns` |
| Cross-refs | C-369 (the same seam on the temporal axis), C-370 (why nothing saw it), C-356, C-364, C-366, C-365 (a decision with no observer), C-336 (why its trigger went stale — fourth addendum) |

Two stages disagreed about which field carries a decision. The allocator wrote an authority
field; the compiler read a raw observation field and recomputed. Nothing reconciled them, and
the disagreement was invisible because both fields were present and both were valid.

Verified end to end through the real compiler: six allocated cells in, **one cell out**, totals
conserved exactly, no warning. `conservation.py` counts rows — a row placed in the *wrong* cell
is a placed row — so the module its own docstring calls the "Tier 2 silent-corruption guard"
is structurally blind to this.

**The displacement preserves every aggregate.** 99.89% of displaced mass stays inside the same
GAUL country; `where_prec` 4 and 5 are **100%** same-country and same-admin-1. Country-month
sums, coverage counts and conservation all reconcile before and after. No check above cell
level can see this, in either direction — which is why a consumer validating totals saw
nothing for four months.

**Scope correction worth keeping.** The allocator never worked, but the *delivered consequence*
is shorter than that: `production_parity` excluded `where_prec` 4 and 6 outright, so 685,282 of
the displaced mass was **absent** from delivered data rather than misplaced in it, and
`where_prec` 5 sat at its nominal centroid in every prior release as `passthrough`'s declared
behaviour. The 2026-11-11 run is the first to deliver codes 4 and 6 at all. One release of
exposure, not many. "The allocator never worked" and "delivered data has always been wrong this
way" are different claims; only the first had been measured.

---

### C-369: the temporal twin — a default that discards an allocation — [OPEN]

| | |
|---|---|
| ID | C-369 |
| Tier | 2 — structural fragility, one argument away from a silent wrong answer |
| Source | The same audit, 2026-11-12 |
| Trigger | At the next MAJOR release, make `date_field` required |
| Location | `src/datafactory_compilation/compilation_config.py` `date_field`; all seven strategies in `src/datafactory_viewpoint/temporal_distribution.py` |
| Cross-refs | C-368, C-370 |

ADR-053 found and fixed the **filename** version of this pattern during the v1.18.0 release —
viewpoint decides, compile step independently re-derives, nothing reconciles — and shipped a
test for it. The lesson was not generalised one line down, to the **field** version carrying
the other inherited default.

Closed inside this repository; the residual is an external caller, and it is recorded as a
strict xfail rather than left to memory.

---

### C-370: the layer boundary is contracted by column name only — [OPEN, Tier 2]

**2026-11-21 (#607) — the historical half of this entry is discharged; the forward half is not.**
This entry said no test crossed the viewpoint-to-compilation boundary. One now does:
`TestAllocationSurvivesCompilation` calls the compiler, runs in CI with no `skipif`, and was shown by mutation
to turn red when C-368 is re-introduced. The clause
*"#550 must land, or the replacement guards skip in CI exactly as their predecessor did"* is therefore spent —
#550 closed on 2026-11-12.

**Stays Tier 2. A re-tier to 3 was drafted and withdrawn during review of this change**, because it would have
graded the covered seam and ignored the uncovered mechanism. What is now guarded is `priogrid_gid` specifically.
What is unchanged is the reason that seam was open at all: `test_cross_layer_contracts.py` still compares column
*names*, so a field present in both layers and ignored by one still passes, and ADR-045:16 still rules end-to-end
invariants out of scope by construction — which is why ADR-045:57 was able to certify this boundary as having no
gap. Both are structural fragility with a clear trigger, which is the Tier 2 definition.

The honest summary: C-368 cannot recur, and a second instance of the same class still can.

| | |
|---|---|
| ID | C-370 |
| Tier | 2 — the mechanism by which C-368 survived four months |
| Source | The same audit, plus a cross-layer test survey, 2026-11-12 |
| Trigger | **Before adding any further allocation strategy.** Nothing fires this today — it depends on someone remembering. The cheap hook, noted 2026-11-21 (#607) and not built here: strategies are registered, so one membership assertion in the existing `TestRegistryGreen` in `tests/test_spatial_distribution.py`, naming C-370 in its failure message, would hand the entry to whoever adds the eighth temporal or second spatial strategy. (Second clause discharged 2026-11-21: *"and #550 must land"* — it closed 2026-11-12) |
| Location | `tests/test_cross_layer_contracts.py`; `TestAdr053ComposedGoldenCriterion` in `test_adr053_production_profile.py`; `.gitignore`; `tests/conftest.py` marker deselection (line citation `:93` replaced with the symbol on 2026-11-21 — it had drifted to a comment block, and C-336's rule forbids line citations for exactly that reason) |
| Cross-refs | C-368, C-369, C-365, C-345, C-320, C-336 (the stale-trigger mechanism, fourth addendum) |

**2026-11-21 (#607): two sentences below are superseded.** *"The handover between them was
unobserved"* — it is observed now, by `TestAllocationSurvivesCompilation`, in CI. *"58 of 62 skip
sites"* — `test_skip_catalogue.md` records 61 sites measured 2026-11-12; the 62nd was the
module-level `skipif` #550 deleted, which is this entry's own remedy.

The allocator was verified at its source and placement at its destination; the handover between
them was unobserved. **58 of 62 skip sites skip on a fresh CI runner**, and `conftest.py`
silently *deselects* two whole markers — deselected items do not even report as skipped.

Three guards written during #562 to close this were themselves found defective by review, each
in the same family: one passed from any directory but the repo root, checking zero files; one
reported a reconciliation pass having compared nothing; one asserted a maximum that an empty
grid satisfies. All three are fixed, and the pattern is the finding: **a guard written against
a defect tends to inherit the defect's own blind spot.**

**2026-11-19 addendum — four more instances, and the process gap that let three of them
through (#595/#596).** Four guards were written for the annual-supersession fix; every one was
defective on first writing, which makes the count for this entry seven in two windows:

1. `test_older_release_survives_beyond_the_latest_coverage` claimed the whole span property in
   its docstring and exercised the upper half only. **Sabotage did not catch it** — mutating
   the `pc.greater` clause turned it red, correctly. Mutation testing cannot detect an
   *incomplete claim*; it only detects a *non-discriminating fixture*. Caught by review.
2. `test_non_numeric_annual_version_blocks_supersession` — first fixture put the malformed
   release's event outside the older release's span, so it survived either way. Caught by
   reasoning before the first run.
3. `test_later_annual_release_wins_for_a_shared_event` asserted only the output value, which
   survivorship alone produces for an id with two annual rows. **It passed against
   `development` with the entire supersession block absent.** Caught by review, second round.
4. `test_ambiguous_annual_versions_block_supersession` — first fixture had the same flaw as 2.
   Caught by own sabotage run.

**The process gap is specific and worth more than the instances.** Sabotage was applied, and
it worked where applied: 2 and 4 were caught by it. Instance 3 escaped because the mutation was
run against a **hand-picked subset** of the affected tests — the supersession block was disabled
and two of the four tests were executed, not the class. Had the whole `TestBuildUcdpV1Beige`
class run under each mutation, a test staying green would have been visible immediately.

**Remedy adopted, no new machinery:** when a mutation is applied, run every test in the
enclosing class or module, not the tests believed to cover it. A guard that stays green under a
mutation that should break it is the signal, and selecting which tests to run hides exactly that
signal. Mutation tooling (mutmut, cosmic-ray) was considered and rejected: ongoing upkeep and
runtime against a 2,625-test suite, to automate a discipline whose failure here was scope of
execution rather than absence.

**Instance 1 is the one with no procedural answer.** An incomplete claim in a docstring cannot
be caught by mutating code, because the code and the test agree — only the prose overclaims. The
partial answer is #597: a claim stated in prose beside a guard that tests less than the claim is
the same failure, one layer down.

**2026-11-20 addendum — an eighth instance, and the one where the guard's scope was the
blind spot (#602/#603).** The null-count guard added on 2026-11-19 (`n_null_ends` in
`build_ucdp_v1()`) refuses to supersede when an **annual** row has a null `date_end`, because
`pc.max` skips nulls and the resulting comparison deletes every row in silence. It counts annual
rows only. Review on the promote PR found that the same null, on a **non-annual** row, was also
destructive, by a different mechanism the guard does not watch: `pc.or_` propagates nulls, so
`or_(True, null)` is null and `Table.filter` drops the row — a term saying "keep this row
unconditionally" was overridden by a null elsewhere in the expression. Both `keep` expressions now
use `pc.or_kleene`, including the one in step (b) that predates the fix.

This is instance 1's pattern, not instance 3's: the guard was written against the observed defect
and inherited its **scope**. The observed defect was in annual rows, so the guard counts annual
rows. Nothing was wrong with the guard as written; it simply answers a narrower question than its
neighbourhood needs, and no amount of mutating the code it watches would say so.

**Two things worth carrying forward.** First, the review reported this one severity level too low —
as a wrong count in a log line — because its probe used a row that a later step discards in any
case. Probing the adjacent case showed a row actually deleted. A finding's severity is a
measurement, not a reading. Second, **fixing the new code alone would have been decorative**: the
row survived step (a0) and was then dropped by step (b) six lines later for the identical reason,
with no change in the delivered result. The fix was only real once both were corrected, and the
only reason that was visible is that the probe measured the end of the filter rather than the log
line the first fix had just made honest.

Registered without fixing, found in the same window:

- `builders/acled_v1.py` writes `date_month` as `YYYY-MM` while `grid_compilation.py`'s
  validator requires `YYYY-MM-DD`. Pointing ACLED at that field would skip **every** row, log
  one aggregate warning, and still pass conservation — an all-zero grid reported green.
- `where_prec` has no range check; value `99` is undeclared in the UCDP codebook and routes to
  the country branch.
- Four independent `month_id` re-derivations, agreeing today, with no single owner.
- ADR-039:40 and :141 are stale — the name and `iso3_code` crosswalks are no longer
  centroid-derived.
- `test_falsification_deploy_v140.py` reads **live GitHub state**, so it is flaky by
  construction, and `if result.returncode != 0: return` makes it pass silently with no `gh`,
  no auth or no network.
- ADR-015:104 explains the pre-existing `priogrid_gid` disagreements as *"border cells,
  precision issues"*. Refuted: zero of the seventy are border-adjacent, median offset **1,460
  cells**, and 62 of 70 are `where_prec=6` where the declared cell and the coordinates are
  independently-chosen country representatives.

---

### C-371: a short annual harvest is now destructive, not merely short — [OPEN]

| | |
|---|---|
| ID | C-371 |
| Tier | 2 — structural fragility with a precise trigger and no error signal. Not Tier 1: it corrupts nothing today, requires a harvest shortfall to occur first, and large shortfalls do fail loudly. Re-tier to 1 if a shortfall inside the tolerance window is ever observed |
| Source | `/code-review` of #596 (the #595 fix), 2026-11-18, finding 2 |
| Trigger | At the next annual release harvest (v27.1, expected ~July 2027), and at any re-harvest of the current annual release after a partial or interrupted fetch |
| Location | `src/datafactory_viewpoint/builders/ucdp_v1.py` step (a0) in `build_ucdp_v1`; `src/datafactory_harvester/sources/ucdp_annual.py` `_TOTALCOUNT_ABS_TOLERANCE` (1100), `_TOTALCOUNT_PCT_TOLERANCE` (0.01) |
| Cross-refs | C-359 (its ACLED sibling — a short harvest recorded as success; this entry is the reason that detectability gap now has teeth), C-345 (pass/fail derived from the wrong signal) |

The supersession rule is correct about what it can see and blind to why it sees it. An event id
present in the older annual release and absent from the newer one has exactly two causes, and
the rule cannot tell them apart:

- **UCDP withdrew the event.** Dropping the old row is right. This is #594, and it is what the
  rule was built for.
- **Our harvest of the newer release did not fetch the event.** Dropping the old row destroys
  data we hold and UCDP still publishes.

**This change inverted the failure mode of a short harvest.** Before #595, a shortfall in the
newest annual release was *masked*: the previous release's rows stayed, so the figures were too
high and the data was all still there. After #595, the same shortfall is *amplified*: every
event missing from the short harvest also takes its predecessor's row with it. A detectability
gap became a data-loss path.

**The mitigation has a quantified blind spot.** `ucdp_annual.py` raises only when a shortfall
exceeds **both** 1% and 1100 absolute events — a dual threshold adopted deliberately in April
2026, because the UCDP API counts `type_of_violence=4` events in `TotalCount` and omits them
from `Result`, a consistent ~1000-event offset that would otherwise fail every small candidate
version (`reports/post_mortems/2026-04-25_stale_zarr_store.md`). The consequence here: on the
416,968-row v26.1 release, 1% is ~4,169 events. A shortfall anywhere below that passes the
guard, and each missing event then deletes its predecessor's row.

**No invariant can see it.** The dropped rows are counted into `n_stale`, so
`n_read == n_input + n_stale` balances exactly, as it did throughout #594. ADR-040 conservation
compares what entered the pipeline with what left it; this is a loss at selection, upstream of
the comparison. The per-country-year movement table produced before a redeploy would show the
size of the drop, but only to someone who reads it and knows what size to expect.

**Not fixed, and the cheap fix is not obviously right.** The available options are to bound
supersession by the newest release's declared row count or declared span (which means carrying
the span into the consolidated store — see #598), to require the newest annual release's row
count to be within some band of its predecessor's before it may supersede, or to tighten the
harvest tolerance for annual specifically, where the ~1000-event offset is 0.26% rather than
40-100%. The last of those is the smallest and is probably where to start: the dual threshold
exists for small candidate versions and is loose for annual by inheritance, not by design.

**Source:** `/code-review` on #596, 2026-11-18. Confirmed by reading the supersession condition
and the harvest tolerances; the shortfall scenario itself is reasoned, not reproduced.



### C-380: A rollback leaves reference files that only the newer exporter writes served, stale and unlisted

**Source:** `/code-review` on PR #742 (story 5 of epic #720, #725), 2026-12-11, checked by running the new exporter and then the pre-PR exporter into one directory.

**Trigger:** A deploy rolls back to a tag older than the release that adds `admin1_month.parquet`, or a later release adds a served file and is then rolled back.

**Location:** the stale-file removal at the end of `main` in `scripts/export_reference_data.py`, which covers `region_*.csv` only.

**Tier 3, not 4.** A consumer reading the stale file gets totals from an older store, with no error, after the next run (16181 against 32362 in the review's probe). Not Tier 2: it needs a rollback past this release, and none is recorded. Since #725 the file carries the store's `contract_version` and `build_commit` in its Parquet metadata, so it can be detected, but nothing removes it.

**What would close this:** the exporter removes every served file it does not write, not only region files, or rollbacks clear the reference directory.

### C-381: The reference step needs GAUL's L1 attribute table, and the harvest does not restore it once its per-cell tables are cached

**Source:** `/code-review` on PR #742 (#725), 2026-12-11, checked by deleting the L1 folder with the per-cell tables cached and running `harvest_gaul.py`.

**Trigger:** Someone deletes the GAUL shapefiles under `data/raw/gaul_admin/shapefiles` to free disk on the server.

**Location:** `count_admin1_units_without_cells` in `scripts/export_reference_data.py`; the cache check in `src/datafactory_harvester/sources/gaul_admin.py`.

**Tier 4.** It fails red at once, with `harvest_gaul.py --force` named in the message. The cost is a failed monthly run and a reference set left at the previous store while the grid is new, until someone acts.

**What would close this:** the harvest re-downloads L1 when its attribute table is missing, or the unit list is kept as a small tracked file.

## Deferred by Design

### C-365: The rot check watched the lock, not upstream — so C-337's guard reported success over the same package, frozen again — [OPEN]

| Field | Value |
|-------|-------|
| ID | C-365 |
| Tier | 2 |
| Source | Found 2026-11-02 while investigating #527, which arrived as a cross-repo request from two peer sessions rather than from any audit or guard here. Not found by this repository. That is the finding's own evidence: the mechanism is undetectable from inside, and what detected it was a different repository noticing that its fix was not arriving. |
| Trigger | **Fired** 2026-11-02 (#527). Re-fires on two specific actions: adding any entry to `ALLOWED_AT_FLOOR` in `tests/test_dependency_floors.py`, and declaring or keeping a cap on any runtime dependency that excludes that dependency's current major version. |
| Location | `tests/test_dependency_floors.py` — `ALLOWED_AT_FLOOR` and `test_allow_list_has_not_rotted` |

**The mechanism.** `test_no_dependency_is_pinned_at_its_floor` flags a runtime dependency whose lock
resolution equals its declared floor, because `uv lock` keeps an existing pin while it still
satisfies the constraint — so a loose floor freezes a version rather than merely permitting one.
`ALLOWED_AT_FLOOR` exempts the cases where resting on the floor is correct, and
`test_allow_list_has_not_rotted` is what stops an exemption outliving its reason.

It cannot. It fires only when a package in the exemption list is **no longer** on its floor. The
views-frames entry read *"the floor IS the latest release"* and *"remove this entry once views-frames
publishes past 1.10.2 and the lock moves"* — two clauses that come apart. Upstream published 1.11.0,
2.0.0 and 3.0.0, so the first clause became false on 2026-08-21 or shortly after. The lock never
moved, because the exemption was what stopped anything asking it to, so the second clause never
fired. Both tests were green for ten weeks over a dependency frozen at 1.10.2.

**Why Tier 2 rather than Tier 4.** The freeze was not inert. Every published views-datafactory from
1.13.0 to 1.16.0 declared `views-frames>=1.10.2,<2`, and every sparrow and condor member of
views-models requires `views-datafactory>=1.13.0`. views-pipeline-core 3.4.0 requires
`views-frames>=3.0.0` to carry views-frames 3.0.0's reconciliation fix. So a fresh resolve of the
forecast lane fell back to pipeline-core **3.3.5** and views-frames **1.11.0** — the reconciler that
silently drops a country's fatalities when its grid is all zeros in a draw, measured at **2.9–7.3%
of fatality mass** on chrome_box (views-frames#283) — with **exit 0 and no warning**. Remove
views-datafactory from the install set and the same resolve gives 3.4.0 and 3.0.0.

A correctness fix shipped three repositories upstream, every intermediate package widened its pin,
and the chain still delivered the old behaviour because one library declared a cap. No error
anywhere, in any repository, at any step.

**What is fixed and what is not.** #527 widened the cap to `<4`, moved the lock with
`uv lock --upgrade-package views-frames`, and deleted the stale exemption — `ALLOWED_AT_FLOOR` is now
empty, which is that file's strongest state, because `test_no_dependency_is_pinned_at_its_floor` then
runs with no exemptions at all. **The blindness is unfixed.** The next exemption anyone writes will
have the same property, and the entry is open for that reason rather than for views-frames.

**What a fix would have to do, and why none is proposed here.** Detecting "upstream moved past our
cap" requires querying an index at test time. That is a network call in the suite, a guard whose
red/green depends on something outside the repository, and the C-320 shape — a check that can go red
for reasons unrelated to the code under test, with no admin override on a protected branch. The
cheaper instruments are: a dependency-update bot, which is out-of-band and cannot redden CI; or
requiring every `ALLOWED_AT_FLOOR` reason to name **what will observe it ceasing to be true**, which
is a documentation obligation a test can check the presence but not the truth of. The deleted
exemption's replacement comment states that obligation. Neither is a mechanism, and saying so is
better than registering a guard that cannot fire — which is the defect this entry is about.

**The general shape, which is the part worth carrying.** An exemption is a claim about the world
with an expiry nobody set. `test_allow_list_has_not_rotted` was written to expire exemptions and
expires them against the wrong referent: it watches the thing the exemption protects, not the thing
the exemption's reason depends on. Any guard with an allow-list, a skip-list, or a known-failures
file has this shape available to it.

Cross-ref: ~~C-337~~ (the predecessor — this is its residual, and the guard named in its resolution
is the one that failed), C-336 (an artifact true when written and false later — same class, different
medium), ~~C-342~~ (`uv sync` repairing a stale lock in CI, same file's subject), C-320 (why the
obvious fix is not proposed). Part of the **mechanisms that fail green** cluster. GitHub: #527.


### C-10: Ontology vocabulary overhead
Terms like "Source Nodes," "Compilation Edges," "Explicit Non-Entities" are precise but add conceptual overhead. For a 7-package project, governance is heavy. **Accepted: governance has proven itself (ADR-008 caught bugs in 3 audits). Cost is documentation maintenance, not development velocity.**
**Source:** Ousterhout

### ~~C-38: Version string year offset assumes 21st century~~ — DEMOTED

Demoted to tech-debt backlog 2026-11-21 (`/review-rr strategic`): the trigger is the year 2099. Original text below, unedited.

`_DOT9_YEAR_OFFSET = 2000` / `_CANDIDATE_YEAR_OFFSET = 2000` in `ucdp_dot9.py:50` and `ucdp_candidate.py:43`. Breaks silently for pre-2000 or post-2099 data. UCDP data starts 1989 (annual uses full version strings). **Trigger: never (2099 is 73 years away).**
**Source:** Repo assimilation

### ~~C-41: Digest truncation collision risk~~ — DEMOTED

Demoted to tech-debt backlog 2026-11-21 (`/review-rr strategic`): the trigger is 100M records against a current 2.9M — a 34x margin, and the failure would be a loud digest clash rather than silent corruption. Re-register at 50M. Original text below, unedited.

`DIGEST_TRUNCATE = 16` hex chars = 64-bit space. 50% collision at ~4B items. Fine at ~2M events. **Trigger: consider when total records exceed 100M or digests are used as unique keys.**
**Source:** Repo assimilation

### C-06: Provenance logic should be a composable utility
Every module independently calls `append_ledger_entry()` with its own format. A `@provenance` decorator or context manager would centralize ~50 lines of boilerplate across 4 modules. Kleppmann (Ch.12 pp.499-501) advocates Unix philosophy: composable tools with uniform interfaces. Our current approach (each module calls the same function with its own format) is composition via shared function, not shared abstraction — acceptable at this scale. **Accepted: explicit > implicit for now.**
**Source:** Hickey. DDIA Ch.12 pp.499-501.

### C-07: Frozen dataclass pattern repeated
14 config classes (10 harvester + 4 viewpoint) follow the same frozen-dataclass-with-`__post_init__` pattern. No shared Protocol or base. A declarative validation approach or `ValidatedConfig` Protocol would reduce duplication. Kleppmann (Ch.4 p.127) argues schemas serve as documentation that "cannot diverge from reality" — our frozen dataclasses with `__post_init__` validation are effectively runtime schemas. **Accepted: explicit repetition is simple and readable; each config is its own schema.** See D-30 for the utility-functions vs declarative-specs disagreement.
**Source:** Hickey. DDIA Ch.4 p.127. Updated: expert code review C-164 (2026-05-30).

### C-32: Source registry returns `Any`
`fetch_source` returns `Any` (widened from `Path` for candidate's `list[dict]`). Sources, consolidators, and builders are intentionally heterogeneous — each has a different signature. The three strategy registries (aggregation, survivorship, temporal_distribution) already use precise types. Kleppmann (Ch.4 p.126) notes dynamically generated schemas are an acceptable trade-off when sources have heterogeneous structures. **Accepted: heterogeneous signatures are by design.**
**Source:** GoF, Hickey (expert review 5). DDIA Ch.4 p.126. Reclassified 2026-04-06.
**Reopen condition (added 2026-11-21, `/review-rr strategic`):** "Accepted by design" is a verdict, not a trigger, so this entry had nothing that could ever make it actionable again. It reopens if a caller is added that **branches on the runtime type** of a `fetch_source` return value, or if `SourceEntry` gains a field whose type a consumer must trust. Until then the heterogeneity is deliberate and the `Any` is honest about it.
