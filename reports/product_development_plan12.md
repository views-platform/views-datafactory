# Product Development Plan v12 — current through v1.28, 11 registry sources, 79 Features, on PyPI

**Date:** 2026-06-29 (v1.10 addendum 2026-07-31)
**Supersedes:** product_development_plan11.md (2026-05-08)
**Status:** Active
**Goal:** A data factory that training scripts can depend on — robust subsetting, multiple output formats, verified parity, and data across conflict, population, built environment, democracy, and human development. Counted three ways, because one number was never right: **11** harvest entries in the source registry, **8** distinct upstream providers (UCDP is three entries, one provider), **6** sources wired into `assemble_grid.py`. Earlier revisions said "9 data sources", which matched none of these — see C-164's 2026-07-31 addendum.

---

## v1.28 Addendum (2026-12-25)

**v1.28.0 (events UCDP withdrew are no longer served).** #870, epic #887.
Contract 1.5.0, unchanged.

- **For each UCDP event the newest version wins, and an event UCDP withdrew is dropped**
  (ADR-023 and ADR-052, amendments of 2026-12-24). An event is dropped when a newer .9 release
  whose window covers it no longer holds it, and no annual release holds it. Before, a monthly
  candidate event stayed served after UCDP removed it from the corrected release.
- **One-time figure change.** On UCDP's complete downloads of 26.9.11 and 26.0.1–26.0.11 (laptop,
  2026-12-24): 1,395 events with 3,485 deaths are removed, all in 2026; January–October 2026
  state-based, non-state and one-sided deaths then total 156,012, which is UCDP's 26.9.11 figure.
  Nigeria carried the largest share (+2,047 before the fix). No other event changes.
- **Before the run:** every cached UCDP release on the server is downloaded again
  (`scripts/harvest_ucdp.py --force`), because older cached .9 copies can be one page short (#890).

Not proven on real data before the release: a full run on the server. Expected and checked after
the run: country-years before 2026 unchanged.

## v1.27 Addendum (2026-12-23)

**v1.27.0 (spreading weights come from the events the viewpoint emits).** #863, #688.
Contract 1.5.0, unchanged.

- **The weights that spread imprecise UCDP events are built from the survivorship winners only**
  (ADR-049 and ADR-053, amendments of 2026-12-23). Before, they also counted every retained
  candidate release's rows, once per release carrying the event, including rows that never reach
  the output. So published history moved whenever those rows changed: from v1.25.0 to v1.26.0,
  about 20,000 country-month deaths in 2018–2025 moved between months, with every country-year
  total unchanged.
- **One-time figure change.** Measured on laptop data (a June copy), Ethiopia state-based deaths,
  Aug/Sep/Oct 2022: 109,409 / 22,351 / 30,339 → 115,211 / 16,280 / 30,620. Country-year totals do
  not change. The server's store is measured after the run.

Not proven on real data before the release: a full run on the server.

## v1.26 Addendum (2026-12-22)

**v1.26.0 (every GAUL unit has rows; UCDP downloads start at page 0).** Epics #845 and #851.
Contract 1.5.0.

- **Every GAUL country and admin-1 unit gets a row in the reference tables** (ADR-058 and ADR-057,
  amendments of 2026-12-21; #844, #846). A unit with no cell and no event has rows of zeros
  instead of no rows.
- **UCDP downloads start at page 0** (ADR-027, amendment of 2026-12-21; #850). UCDP numbers its
  pages from 0 and the download began at 1, so every UCDP release downloaded since March 2026
  lost its first 1,000 events, and a release of 1,000 events or fewer came back empty. The
  tolerance that let it pass (1% and 1,100 events, justified by an unchecked reason) is gone: a
  download must hold exactly UCDP's `TotalCount`, each id once, or the run stops. Checked live
  before the release: 26.0.11 gave 2,211 of 2,211 events, 26.9.11 gave 24,857 of 24,857.
- **The parity check says what it compares with** (#853): our harvested copy of the annual
  release, not UCDP's own figures, so it could not see a download loss.

Not proven on real data before the release: the forced download again of every cached UCDP
release on the server (`harvest_ucdp.py --force`, once, after the deploy), and a full run with
it. Open after it: #606 (the health check cannot tell "UCDP published nothing" from "we failed
to look"), #842, #843.

## v1.25 Addendum (2026-12-16)

**v1.25.0 (ACLED gets a declared bound; the follow-ups of the border-cell epic).** Epic #805.
Contract 1.4.0 (1.3.0 was merged and never released on its own).

- **ACLED is delivered through a date read from the fetch** (ADR-052, amendment of 2026-12-15;
  #811, #825, #823). The delivered-through date is the newest ACLED event date held without a gap
  before it, minus 7 days; `last_valid_acled_month_id` is the last month that ended on or before
  it; the store and both tables hold zero for ACLED after it. Published as
  `acled_delivered_through`. Decided from a comparison of the 18 fetches of 2026 kept on the
  server (`reports/investigation_acled_delivery/`). Run on the server's own ACLED store before
  this release: delivered through 2026-12-04, November 2026.
- **`reference/index.json` states each table's valid months per source** (#729, #585; contract
  1.3.0). The reference step with this code was rehearsed on the server's store before this
  release and reproduced the served country table byte for byte.
- **ADR-033: what we need to know about a source before we trust it** (ten needs, put to three
  consumer sessions); a rule is written once and a card points to it.
- **ACLED harvest**: a year that ended is fetched once more from 20 January (#814); a run that
  would fetch several past years unasked stops (#817); the duplicate-id check reads ACLED's own
  id field (#821).
- **Reader**: a `country_month` request for a whole-world region names the countries with events
  and no cell (#797); refused credentials are reported only on a real HTTP 401 (#789).
- **Tests** can no longer write into `data/` or `provenance/` unnoticed (#741).

Not proven on real data before the release: the part of assembly that cuts ACLED, and the
reference step with that cut switched on. The laptop has too little free disk for a real
assembly. Open after it: #832 (the reader does not warn past ACLED's month), #833 (the freshness
rule and long pauses), #822 (ACLED's licence of 1 November 2026, for the maintainer).

## v1.24 Addendum (2026-12-15)

**v1.24.1 (2026-12-16), one fix.** The first run of v1.24.0 on the server stopped in the ACLED
step: the new country check took ACLED's four areas at sea (Atlantic Ocean, Indian Ocean,
Mediterranean Sea, Pacific Ocean) for countries without a unit. The check now sets named areas
at sea aside; a name not on the list still stops the run (#828). The laptop's ACLED data, on
which the check had been measured, holds none of the four names. The corrected check was run
on the server's own event file before this release. Nothing under `src/` changes.

**v1.24.0 (events are counted where they happened).** Epic #775, ADR-058, found as #763. Published
to PyPI before the server is redeployed, so that no consumer environment keeps an older reader when
the corrected labels are served.

**What shipped.**

- **Every event row carries its own GAUL country and admin-1 unit**, found from the event's
  coordinates and checked by a second route through another boundary file (#766, #771).
- **An imprecise UCDP event is spread over its own unit**, not over the unit its cell is labelled
  with (#767).
- **The compiler writes a table by country, admin-1 unit and month** beside each event source's
  grid, from the same placed rows (#772, #768).
- **The served country and admin-1 tables count events.** The UCDP and ACLED columns of
  `reference/country_month.csv` and `reference/admin1_month.parquet` come from those tables, units
  with events and no cell have rows, and `contract_version` is 1.2.0 (#773).
- **The reader's `country_month` output takes its event columns from the served table**, after
  matching the table's build to the store's; on an older store it warns and adds up cells as
  before (#785).
- **A cell's label is the country covering most of the cell, then the admin-1 unit within it**, by
  exact ground area. 288 cells change country (#769, which also closes #471).
- **Each rule has a check that does not share its code**, written in the story of the rule it
  checks, and each stops the monthly run.
- **Removed:** the ranking function the monthly run never called, with a test that could not fail
  (#774), and the ACLED compile script nothing ran (#769).

**What this release does not fix.**

- Nothing here is served until the deploy and the next run. Until then the new reader returns the
  same sums as today, with a warning.
- An older reader on the redeployed store adds up cells by the corrected labels, which is further
  from the events than today (Burundi 289,176 deaths 1989-2024 where the events give 50,934).
  Consumers raise their floor to 1.24.0 before the deploy (#770).
- A consumer that adds up cells by label in its own code is not reached by this release. The FAO
  API does so for its history files and for its forecasts.
- Population and built-up area per country still add up cells by label.
- The reference export has run end to end only on a local store for 2018-2026 without V-Dem, SHDI
  and population. The first run on the server is its first full run (#770).
- A review of every year, country and admin-1 unit for unexpected results is filed, not done (#781).
- `index.json` does not yet state each table's valid months per source (#729).

## v1.23 Addendum (2026-12-13)

**v1.23.0 (what views-models needs us to publish).** Epic #720, stories 1 to 8, plus #757. Released
ahead of story 9 so that the deploy and a hand-started run happen before the 21 December run, not
during it.

**What shipped.**

- **Cell sets are a declared setting.** ADR-057: the cells each region and each aggregate table adds
  up are declared in `regions.toml`; the country table adds up the `gaul_coded` cells (#721, #723).
- **The producer sums units itself**, not through the frozen package (#722).
- **`ghsbuilts_built_area` is declared extensive**: it is summed square metres (#724).
- **An admin-1-month table**, `reference/admin1_month.parquet`, that nests into the country table
  (#725).
- **Country V-Dem and SHDI.** GDL's national SHDI rows are kept at harvest (#726); the country table
  carries V-Dem and SHDI values (#727); V-Dem is held 12 months past its last year, with its age and
  measured error published beside it (#740).
- **Each feature's unit is published**, and `contract_version` is 1.1.0 (#728).
- **UCDP's last month is its last complete month.** `last_valid_month_id` is read from UCDP's update
  names, not from the last month holding any UCDP value; UCDP values after it are zero (ADR-052
  amendment of 2026-12-13, #748, #757).
- **Docs.** Alerts go to one mailbox (ADR-056, #713, #716); a notebook reads the served data with
  nothing from this repository installed (#707); each source card records how the source is
  delivered (#750). The build-identity stamp bridge is deleted (#682).

**What this release does not fix.**

- Nothing here is served until the deploy and the next run.
- `index.json` does not yet state each table's valid months per source (#729, story 9).
- Months after a source's last observation are written as zero, not missing (#754).
- Every zarr chunk spans the whole globe (#696); which cells the country table adds up is still open
  to feedback (#699).
- The credential rotation of #701 is not complete.

## v1.22 Addendum (2026-12-01)

**v1.22.0 (the served store describes itself).** Epic #673, ADR-054 part 1. No change to what the
pipeline computes for any existing feature. This release adds what a consumer with nothing
installed needs in order to read the store, select months and regions, get country totals, and
name exactly which build and which upstream data it read.

**What shipped.**

- **ADR-054 decided and amended.** This repository is a program that publishes files, not a library
  (#643). The amendment: readers live at the edge, in each consumer; the installable program is its
  own later epic (#674).
- **The store states what shaped it.** The export writes `contract_version`, the four selection
  choices, the UCDP release, the ACLED fetch time, `month_id_epoch`, feature units, and the build
  identity into the combined metadata that standard readers open, not only `.zattrs` (#671, #676).
  One declared list of published fields is guarded by a test that reads the store the way a
  consumer does (#675).
- **A `month_id` coordinate** beside `pgid`, on the VIEWS scale (#677).
- **The reference set is built by the monthly run** from tracked inputs outside the package, and
  `index.json` carries the store's `contract_version` and `build_commit` (#678). The land region
  files carry each cell's `gaul0_code`, so one country's cells are a filter on a small file (#669).
- **A country-month table**, `reference/country_month.csv`: 92,112 rows and about 7 MB on the
  2026-12-01 store, summed over the `land_gaul` cells (ADR-055, #679). It equals what a `land` or
  `land_gaul` request returns today. Measured per country, it leaves out 53 country codes entirely
  and is far below the full total for some countries' ACLED and population figures; for UCDP the
  gap is at most 3%. ADR-055 is amended to say so, and the choice is held open on #699.
- **`dataframe.parquet` withdrawn.** Its month ids were year × 12 + month instead of VIEWS month ids,
  no platform repository read it, and the host keeps no request log, so outside use could not be
  checked. `RemoteConfig.parquet_url` is removed with it (#680).
- **The run refuses a pinned tag older than the newest release** and says so through the heartbeat
  (#681).

**What this release does not fix.**

- Nothing here is on the server until the deploy and the 21 December run; until then the served
  store is the previous build (#682).
- The consumers still import this package; moving them is part 2 of ADR-054, owned by their own
  repositories.
- The `land` region leaves out 53 country codes, for a reason not yet established (#698).
- Every zarr chunk spans the whole globe, so a regional read still downloads global chunks (#696).
- Four credentials passed their review date on 2026-11-30 and are not yet rotated (#701).

## v1.21 Addendum (2026-11-29)

**v1.21.0 (a consumer needed our wheel to understand our data; now they need nothing).** No change
to what the pipeline computes and no change to any served number. This release changes what is
*served beside* the data, and what the documents say about it.

**What the gap was.** The grid publishes `gaul0_code`, `gaul1_code` and `gaul2_code` as bare
integers, and nothing served explained them. So a consumer who wanted to turn 223 into
"Afghanistan" had to `pip install views-datafactory` — and once installed, the wheel also handed
them `DEFAULT_REMOTE`, the server address. Measured on 2026-11-25 across views-models,
views-pipeline-core, views-postprocessing, views-bayesian, views-hydranet and views-baseline:
**124** import statements reach into this package, **113** of them import `DEFAULT_REMOTE`, and
**108** are the identical line `ZARR_URL = DEFAULT_REMOTE.zarr_url`. So 91% of the coupling between
this repository and its consumers was one string, and 87% of it was one copied line.

ADR-050 had already decided this once, in its own words: requiring consumers to
`pip install views-datafactory` for three strings "is not acceptable (Common Reuse Principle
violation)". The decision did not reach the documents or the code. That is why this release ends in
a verification transcript rather than a closed checklist.

**What shipped.**

- **The GAUL keys, as CSV.** `export_reference_data.py` writes nine files, about 1.4 MB:
  `gaul0_countries.csv` (256 rows, code to name to ISO3), `gaul1_admin1.csv` (2,551),
  `gaul2_admin2.csv` (15,890), `macro_regions.csv` (268), four region cell lists, and `index.json`
  naming them all. CSV deliberately, not parquet: these are keys, and their job is to be readable
  by a shell script, R, Stata or a spreadsheet, not to be efficient.
- **Region cell lists generated by calling the library.** `region_land.csv` (64,818 cells) and
  `region_land_gaul.csv` (64,742) are produced by `load_region_pgids`, so a served file cannot
  disagree with the library while both exist. `global` and per-country regions are deliberately not
  written, and `index.json` says why: `global` is every cell 1 to 259,200, and a country's cells
  come from the grid's own `gaul0_code` plus the crosswalk.
- **Build identity in the store.** `export_zarr.py` now records which release produced a store as
  it writes it. Martin's Reuse/Release Equivalence Principle is the argument: people "cannot, and
  will not" reuse a component that is not given a release number, and under ADR-054 the artifact
  consumers reuse is the store, not the wheel (#620, #632, #656).
- **`provenance.json` is served** instead of returning 404 (#650).
- **The documents stopped lying.** `README.md`, `model_consumer_quickstart.md` and
  `publishing_to_pypi.md` no longer tell a data consumer to install this package. New guide
  `what_this_repository_is.md` states what kind of thing this is, with a source per term: File
  Transfer (Hohpe and Woolf 2003, ch. 2 — "the files effectively become the interface of each
  application"), Communication Through Common Data (Newman 2021, ch. 4), and custodian of reference
  data (Helland 2005, §4). It also marks "data factory" as our own term with no literature behind
  it (#654, #657).
- **Country coding is stated rather than discovered.** `index.json` carries three classes of
  surprise as data: small states with no cells at all, contested places folded into the recognised
  state, and disputed units kept separate from the country claiming them. Found by checking the
  live served store: The Gambia, Luxembourg and Singapore have no cells — Banjul, Janjanbureh and
  Basse resolve to Senegal, Luxembourg City to Germany (#659, #660).
- **New guide `getting_a_change_to_consumers.md`**: why a merge reaches no run under ADR-022, and
  the nine ordered steps from a merged pull request to a consumer seeing the difference. Those steps
  existed in four separate documents and the order between them was in none of them.

**Two things caught before they shipped, recorded because the catching is the point.**

- **The stamper would have written a false release number.** `stamp_build_identity.py` adds build
  identity to an existing store without a five-hour re-export. Its first design read the release
  off the current checkout. The store being served was exported 2026-11-22 and v1.19.0 was the
  deployed tag then (tagged 2026-11-20; v1.20.0 followed on 2026-11-24), so stamping it with the
  box on a December release would have recorded that December release as the producer. Marking the
  result `"stamped"` did not cover it — a consumer reading a tag believes the tag. The two paths are
  now separate functions so the wrong one cannot be called, `--built-by TAG` is required, the tag is
  verified to exist, and `--built-by-unknown` writes `build_tag: null` with the reason. Thirteen
  tests, each building its own repository with a producer tag and a later deployed tag; five of them
  go red when the old behaviour is restored.
- **A symlink was almost added, and the literature said not to.** The reference tables were to be
  served through `/srv/views-data/reference` as a symlink, matching the three links already there.
  Asked for an authority, the only relevant passage in our library argues the other way: Nygard,
  *Release It!* (1st ed.) §17.4, under "Configuration" — "If you make the log file locations
  configurable, the administrator can just set the right property... On UNIX systems, symlinks are
  the most common workaround." A workaround for a path the program did not make configurable.
  `export_reference_data.py` already took `--output-dir`, so it now writes straight to the served
  path and there is no link to go stale. `verify_server_hardening.py` gained `SERVED_DIRS` beside
  `SERVED_LINKS`, and a link found where a directory belongs fails the check by name. The three
  existing links stay, because the pipeline reads those files back from under `data/` — the ADR-041
  skip gate reads the zarr store — and that reason is now written down instead of assumed (#661).

**What this release does not fix, measured rather than assumed.**

- **views-models still imports this package.** This release makes the wheel unnecessary; it does not
  remove it. That is Split 2, owned by a views-models session from views-models#756, and it is
  verifiable by grep rather than by judgement.
- **The served store is still a v1.19.0 build.** Nothing re-exports before the monthly run of
  21 December. The stamp records the producing release honestly, as `"stamped"` rather than
  `"export"`, with `build_tree_dirty` and `build_package_version` left null because a past build's
  working tree and installed wheel cannot be observed now.
- **`verify_source_parity.py` has still never run.** Step 14 of `refresh_pipeline.sh` first exists
  in v1.20.0, tagged 2026-11-24, and the last pipeline run was 2026-11-22. Its first execution is
  21 December.
- **Data correctness is explicitly out of scope** and stays open: #648 (per-year GED concentration),
  #653, #659, #660, #536. #536 is the one outside user reporting themselves blocked — natively
  country-level features cannot be aggregated to country-month, because the aggregation vocabulary
  has three classes and lacks a fourth for "constant within country". Deferring it is a decision
  here, not an oversight.
- **`feature_agg_types` still defaults to `None`**, and `grid_to_country_month()` turns every safety
  off when it is: no intensive refusal, no static exclusion, ADR-040 conservation reduced to a
  no-op. The store declares 15 extensive, 27 intensive and 37 static across 79 features, so the
  information exists and is simply not reached by the default path.

---

## v1.20 Addendum (2026-11-22)

**v1.20.0 (nothing we owned ever asked whether we publish what the source published — now
something does, and it is a pipeline step, not a test).** No behaviour change and no change to
`src/`. This release adds an instrument: `verify_source_parity.py`, run as step 14 of
`refresh_pipeline.sh` (#628, #629, #630).

**What the gap was.** v1.19.0 fixed a defect — withdrawn UCDP annual events still being published —
and shipped four unit tests guarding the specific rule. What it did not do is close the *class*.
Nothing in this repository compared our published aggregate against the source's published
aggregate. ADR-040's four conservation layers all held throughout the defect, correctly: they prove
the pipeline neither created nor destroyed deaths, and they are **structurally silent on whether
the data should have been there at all.** The error entered at ingestion of a release later
withdrawn, upstream of everything conservation watches. So the missing property was never a bug in
a guard; it was a property no guard expressed.

**How the gap was found.** By a reader. Håvard Hegre compared a number we mailed him against the
number on ucdp.uu.se. Four and a half months of served data, nine green conservation checks, and
the discovery path was somebody else's arithmetic.

**What shipped.** For a settled year, our served total per violence type must equal the source's
published total, plus `.9`-exclusive mass, with zero unexplained remainder. Two decisions make it
usable rather than noisy:

- **It compares against the release pinned in our own store, not the live API.** UCDP revises its
  back catalogue between releases, so "equal to UCDP's current number" is non-stationary and would
  redden for reasons outside the repository — C-320's lesson, learned when a permanently-red check
  became indistinguishable from a broken build. Compared against a pinned release, the check is
  stationary.
- **It runs out-of-band in the monthly pipeline, not in CI.** `data/` is gitignored and CI has no
  fetch step, so a test asserting real totals would skip in CI — which is the failure already
  registered as C-370 and C-320. Branch protection has `enforce_admins: true`, so anything that can
  fail blocks every merge.

ADR-040's amendment of 2026-11-22 records the property, where it runs, and one normative sentence:
**no drift-detection component, module, base class or registry is introduced until the shape is
known from more than one instance.** C-374 holds the trigger — a second data source getting its own
source-comparison check. One instance is evidence of one case.

**What it cost to get wrong once already, before the release even shipped.** The first end-to-end
run reported **108 of 108 totals as failures** against a store that was fine, because the script's
own copy of the survivorship rule double-counted a release held under two harvest vintages
(ADR-017). The answer was to find the cause, not to widen a tolerance. Two guards were added for it
and three further mutations confirmed they fire. The duplicate rule itself is filed as #631.

**What this release does not fix, measured rather than assumed.**

- **Step 14 has still never run in production.** The monthly run of 2026-11-22 finished green at
  09:52 UTC and stopped at step 13, because no tag contained the new step — it merged to
  `development` about twenty-five minutes after the run began. Two documents claimed a pipeline
  change "lands one run later"; the checkout is to a pinned tag, so it lands never, until a tag
  names it. Corrected in this release; the recurrence is C-343's fifth round (#638).
- **The served data is nonetheless right.** Measured by hand from the served store on 2026-11-22
  through `load_dataset`: 2022 = 317,936, 2023 = 170,432, 2024 = 188,209, each equal to UCDP release
  26.1's published total across the three violence types. Globals moved to `ged_sb_best` 2,682,440,
  `ged_ns_best` 419,701, `ged_os_best` 1,302,065 on ingesting candidate `26.9.10`.
- **A short harvest and a non-existent release still look identical** from inside this check — it
  cannot detect that a newer release was never fetched. That is its stated limit and the whole of
  epic #634.
- **Supersession is still bounded on the upper end only** (#598), and **a consumer still cannot name
  which release produced the number they read** — `provenance.json` is served as 404 and `.zattrs`
  carries no release identifier (#620, epic #632).

---

## v1.19 Addendum (2026-11-20)

**v1.19.0 (we were publishing 4,939 deaths that UCDP had withdrawn, and an external reader found
it before we did).** One behaviour change, in one file, in the UCDP viewpoint builder. It makes the
latest annual release supersede older ones for the span it covers (#595, #596).

**What the gap was.** UCDP does not only revise events between annual releases — it **deletes and
merges** them. Our consolidated store is append-only by design (ADR-013), so an event withdrawn in
v26.1 keeps its v25.1 row. The viewpoint's stale filter had three rules, one of which says a newer
monthly `.9` file supersedes an older one. **There was no equivalent rule for annual releases**, and
ADR-023 §Decision item 3 presented the three as if they were the complete set. So a withdrawn
event's annual row was kept unconditionally, the `.9` rule never looked at it, and survivorship
could not discard it because the id had no competing row to lose to. The asymmetry was the bug, and
it was visible on the page: supersession defined for one release family and not the other.

That asymmetry was harmless while one annual release was on disk. It became load-bearing when v26.1
was harvested on 2026-07-02 alongside v25.1, which is the state production has been in since.

**What it cost.** Measured against UCDP release v26.1 on production data: **321 events, 4,939
deaths, across 24 years and 45 country-years.** Global totals ran above UCDP's own by +0.03% (2022),
+0.2% (2023) and +1.3% (2024) — one-directional in every year, which is the signal that identified
the cause. 21 country-years moved by more than 1%, 7 by more than 10%. Ukraine 2024 was **100,601
against 98,352**.

**Nothing went red, and nothing could have.** Every ADR-040 conservation invariant held throughout:
deaths were neither created nor destroyed by the pipeline. The error entered at ingestion of a
release that was later withdrawn, which is upstream of everything conservation watches. ADR-040
already says so — its ownership table assigns "choose which events to filter or exclude" to the
viewpoint builder and requires only that filters are accounted for in the conservation equation.
Conservation proves the pipeline did not corrupt the data. It is silent on whether the data should
have been there.

**How it was found.** Håvard Hegre compared a fatality total we had mailed him to the number on
ucdp.uu.se. Not a check of ours — and the mail that prompted him carried a global table with no
scope label, which was our presentation error and the only reason anyone looked. **Nothing in this
repository compares our published totals to the source's.** That is #599, and it is the gap behind
the four and a half months.

**What shipped.** A fourth stale-filtering rule, applied *before* the annual coverage boundary is
derived, so that boundary and the annual id set come from a single release and a `.9` or candidate
row for a withdrawn event is dropped with it. After it, all nine 2022–2024 year × violence-type
global totals equal UCDP v26.1 **exactly**. Everything else in this release is tests and
documentation: 12 test files, 19 docs and reports files, from #550, #553, #554, #555, #556, #571
and #572.

**What this release does not fix.** Our country totals are still not the source's country totals:
Mexican cartel deaths in a border cell report under the United States, and Kursk reports under Sumy,
because a grid cell belongs to whichever country holds the larger share of its area (#592, #593).
Year and violence-type totals are unaffected. Also open: the span bound is upper-only and observed
rather than declared (#598), and a short harvest of the newest annual release now deletes the
previous release's rows, because the rule cannot distinguish "UCDP withdrew it" from "we failed to
fetch it" (C-371).

**The number worth remembering is not the fix.** It is 69 lines, and it took three review rounds and
a falsification audit to get right — each of which found something real: a span bound that guarded
one end while its docstring claimed both, a test that passed with the entire fix absent, and a null
`date_end` path that deleted every row in silence while conservation balanced. Four guards written
for a 69-line change, every one defective on first writing. Recorded as a dated addendum to C-370,
whose own sentence predicted it: *a guard written against a defect tends to inherit the defect's own
blind spot.*

---

## v1.17 Addendum (2026-11-02)

**v1.17.0 (a dependency cap was costing the forecast 2.9–7.3% of its fatality mass).** This release
changes one declared version range and no library code. It exists because that range was the last
constraint on the platform holding `views-frames` below 3.0.0.

**What the cap was doing.** views-frames 3.0.0 fixes reconciliation silently dropping a country's
fatalities when its grid is all zeros in a draw — measured at **2.9–7.3% of fatality mass** on the
first production run (views-frames#283). views-pipeline-core 3.4.0 requires `views-frames>=3.0.0`
to carry that fix. But every sparrow and condor member of views-models requires
`views-datafactory>=1.13.0`, and every published release from 1.13.0 to 1.16.0 declared
`views-frames>=1.10.2,<2`. A fresh resolve of the forecast lane therefore fell back to
pipeline-core **3.3.5** and views-frames **1.11.0** — the unfixed reconciler — with **exit 0 and no
warning**. Two peer sessions measured this independently; the evidence is on #527. Remove
views-datafactory from the install set and the same resolve gives 3.4.0 and 3.0.0.

That is the shape worth remembering: a correctness fix shipped three repositories upstream, every
intermediate package widened its pin, and the whole chain still delivered the old behaviour because
one library declared a cap. No error anywhere.

**What shipped.** `views-frames>=1.10.2,<2` → `>=1.10.2,<4`. The **floor stays at 1.10.2**
deliberately: the `>=3.0.0` floor belongs where reconciliation happens, pipeline-core already
carries it, and views-baseline 1.0.3 shipped this same shape. This package does not reconcile, so a
`>=3.0.0` floor here would make a widely-installed library stricter than any sibling and force 3.x
on consumers with no reason to move.

**Crossing 2.0.0 and 3.0.0 cost no code, and that is a measurement.** views-frames 2.0.0 (its
ADR-028) requires a frame's `index` to be a real `SpatioTemporalIndex`, makes `frame.values`
read-only, and makes `map_estimate` reject non-finite draws. None of the three reaches us: both
frames are built on a real `SpatioTemporalIndex`, every `.values` occurrence in `src/`, `scripts/`,
`tests/` and `examples/` is a read, and we import no estimator. Verified against 3.0.0 in a clean
venv: **2,433 passed, 16 skipped, 17 xfailed, 0 failed**, `mypy --strict` clean across 89 files,
`ruff` clean. ADR-050's fixture drift alarm **did not fire**, so 3.0.0 writes a byte-identical
FeatureFrame layout — a test that exists to go red on a layout change passing is information, not
silence.

**A wider cap does not move the lock.** `uv lock` keeps an existing pin while it still satisfies the
constraint, so `<4` alone left `uv.lock` on 1.10.2 — verified in a scratch tree — and this release
would have published a compatibility claim nothing had ever tested. That is **C-337** exactly. The
lock was moved with `uv lock --upgrade-package views-frames`.

**What that exposed, which is the part with a lesson in it.** Moving the lock turned one guard red:
`ALLOWED_AT_FLOOR` in `tests/test_dependency_floors.py` still exempted views-frames with the reason
*"the floor IS the latest release"* and the instruction *"remove this entry once views-frames
publishes past 1.10.2 and the lock moves"*. views-frames published 1.11.0, 2.0.0 and 3.0.0, so the
first clause became false. The lock never moved, so the second clause never fired. The rot check
asks whether the **lock** left the floor, never whether **upstream** left it — and an exemption is
exactly where those two questions come apart. So the guard written to catch C-337's freeze stayed
green for ten weeks over a package frozen at 1.10.2, and that is why this repository became the
platform's blocker rather than noticing on its own. The exemption is deleted; the register owes a
C-337 successor.

**ADR-009** named the range in Context item 7 as `views-frames >=1.0,<2`. It had been wrong since
2026-08-02, when C-337 raised the floor and nobody updated the ADR — three months of code and ADR
disagreeing, which ADR-000 forbids. Amended by date, original prose intact.

**Not deployed.** The production host runs v1.16.0, which already carries the 429 fix and the
failed-harvest ledger entry. This release changes only a declared dependency range, which the
server's installed environment does not resolve against, so the 21 November cron is unaffected
either way.

---

## v1.16 Addendum (2026-10-29)

**v1.16.0 (the one 4xx that means *later* is now waited out, and a failed harvest says why).** This
release exists because the monthly cron aborted. At **2026-10-21T00:07:44Z**, on its first ever run
under v1.15.0, the pipeline died at step 1/14 when ACLED returned **429 Too Many Requests** partway
through a 71-request cursor walk. Nothing was written, no export ran, and the dead-man heartbeat
fired as designed. A manual re-run at 04:27 UTC succeeded end to end — 7h25m, ACLED 363,161 events
in 230.0s — so the condition was transient, which is the whole argument for waiting it out.

**What consumers get.** Unlike v1.15.0, this release carries real library code: `datafactory_http`
and `datafactory_harvester` both changed, so the wheel is not a metadata-only bump. `request_with_retry`
no longer classifies **429** with the rest of the 4xx range. All **eleven call sites** inherit the
fix, so every source gains it, not just the one that failed.

**Why marking it retryable would have fixed nothing.** The generic backoff is `2**attempt + jitter`
and every call site passes `max_retries=3`, so the total wait before giving up is **~3 seconds**. A
429 routed into that would still have died, and would have *looked* like a fix. 429 therefore gets a
policy sized to a real rate-limit window — 30s base, doubling, **120s ceiling**, 5s jitter, named
constants each carrying the reason for its value. `Retry-After` is honoured, delta-seconds only,
`int()`-parsed so `nan`/`inf`/`1e9999`/`45.5` are rejected by construction. A value **above** the
ceiling **fails loud naming the number**, because Cloudflare-fronted 429s routinely carry 3600 and
sleeping that off would stall an unattended cron — which ADR-011 forbids more clearly than it forbids
retrying. Worst case added wall-clock is two sleeps per request, **≤100s**.

**What the server gets.** A failed ACLED fetch now writes the ADR-011-mandated ledger entry with
`outcome: "failed"` and a **redacted** reason. Diagnosing the 21 October abort cost about an hour and
required `sudo`, because the only artifact holding the reason was `logs/refresh.log` (mode
`rw-r-----`, owner `views-deploy`); everything an operator is *told* to read was world-readable and
said nothing. `vdem`, `shdi`, `ghspop` and `ghsbuilts` already complied — ACLED did not, and
`harvest_acled.py` was discarding the captured message. The redaction is applied **at the write**,
not assumed from the source: this is the C-322 class exactly, where a token reached `refresh.log`
through a `requests` exception message while the repo was public. Also: the export ledger now
persists `other`, so its phases account for the whole elapsed time rather than 17,017.2s of 17,773.8s.

**What the measurement settled.** #501's second box closes. The production export breaks down as
`scan` 8,434.2s (47.5%), `write` 8,558.9s (48.2%), `other` 756.6s, `verify` 23.8s, `swap` 0.3s. The
criterion pre-registered **before** any production figure existed was *"if `scan` comes in under ~25%
of the export, the strided-memmap explanation is refuted and abandoned"* — it came in at 47.5%, so
the explanation **survived**, and the predicted inversion from the 10.1% synthetic baseline occurred.
Surviving a refutation test is not confirmation, so E1 then measured the mechanism rather than
inferring it: `scan` re-reads the whole 37.355 GB grid **once per feature** — 79 passes, **2.951 TB**
from disk — because F is the contiguous axis and `grid[:, :, :, i]` strides 316 bytes, giving **1.27%
page utilisation**. `utime/wall = 0.0198`, and read amplification measured **8.001×** at F=8. The
cost is **O(F²)**, so it worsens with every feature added.

**Two premises falsified before they could mislead.** The docs asserted 4 vCPU / 8 GB in 13
occurrences across 11 files; the box measures **8 vCPU EPYC-Genoa / 15 GiB**. The original
RAM-boundary hypothesis rested on that 8 GB figure and would have produced a confidently wrong answer
had the spike not been re-premised first. Separately, the June-vs-October comparison that motivated
the spike moved **two variables at once** — 34 GB addressable vs 32 GB (within 6%), but 43 features
vs 79.

**And one the register had been wrong about for four months.** C-356 asserted that the temporal axis
of UCDP imprecision was already handled by `even_split`. It is not: `profiles.py` sets
`source_distribution_map={"annual": "date_end_only"}` for `production_parity`, so a UCDP *annual*
event receives **no temporal distribution at all** — its whole span books to its `date_end` month.
Measured, not estimated: cell 148759 (Mekelle, Tigray) at month_id 504 holds four events, and
113,368 + 24 + 2 + 1 = **113,395** is a twelve-month episode booked entirely to December 2021. Four
cell-months in the scored window carry **37.4%** of all `ged_sb_best` mass this way. The widely-quoted
**121,915** peak-month figure was produced by the `even_split` path the pipeline **does not take**.
Registered as C-364.

**What an independent review found, after every gate was already green.** A `/code-review` pass
over the promotion PR found **four defects**, all of them in code written for this epic, and all
four had survived the full suite on two Python versions, `ruff`, `mypy`, a secret scan and five
mutation drills administered by the author. The repo's own `falsify` skill already gave the reason —
*the auditor may not be the author, because an author cannot test what they did not imagine* — and
cites guards that cannot fire in 9 of 18 repositories. That is now demonstrated here rather than
quoted, and it is the most transferable thing this release produced.

Two of the four broke the thing this release exists to deliver. **The failed-fetch ledger entry
could swallow the reason it was added to record:** `_append_failed_fetch_entry` runs inside `except`
before a bare `raise`, and `append_ledger_entry` re-raises `OSError`, so a write failure replaced the
fetch error and left the real one only in `__context__`, which nothing prints — no entry *and* no
reason, strictly worse than the gap #513 was opened to close. A full disk is a plausible **shared**
cause of the harvest failing in the first place, with a 37 GB grid and a 3.1 GB zarr store on one
host, so the scenario it fires in is one it is likely to fire in. And **the operator line claimed an
entry that may not exist:** it printed `recorded in {path}` unconditionally, though a missing
`ACLED_USERNAME`/`ACLED_PASSWORD` raises before the loop and writes nothing — sending the operator to
grep an *append-only* ledger, where the answer may be a previous run's failure. A confident wrong
reason is worse than no reason, which is this epic's subject reappearing inside its own remedy.

**One of the four was over-stated when it was fixed, and the correction belongs here.** The third
finding — jitter added outside the 120s clamp, so the layer could sleep 125s — is real as a property
of the function, but **it was unreachable at every call site.** Reaching it needs attempt >= 2, which
needs `max_retries >= 4`, and every `max_retries` in this repository is 3: the sleeps are 35s and 65s
and the clamp never binds. It is therefore a consistency fix, not a behavioural one, and the commit
that landed it describes it without that qualification. The `<=100s` worst case stated above is
unaffected, and remains boundary-true at exactly 100s.

**A procedural finding, recorded because it undermines a practice this repository depends on.** The
first mutation drill on those fixes reported all four guards "caught", and then the full suite failed
on one of the new tests. The cause was **stale bytecode**: the drill restored each source file within
the same *second* that pytest had compiled the mutant, and Python's staleness check compares whole
seconds, so it kept executing the mutant. The fix had been correct the whole time; the evidence had
not. A mutation drill here can therefore report "caught" while measuring a mutant no longer on disk,
or "survived" while measuring one that is — which is a hole in the sabotage-the-guard discipline this
repo relies on, not in any one change. The drill was redone with `__pycache__` cleared around every
step and all four were genuinely caught.

**What this release does *not* fix.** `write` at **48.2%** is larger than `scan` and wholly
unexplained; no remedy identified for `scan` touches it, and the named candidates — compression
settings, and the 12×360×720 chunking against a 3.1 GB store — are untested. ACLED's rate-limit
window is **unmeasured** (the 30s base is borrowed from UCDP's observed ~1 minute), and it is
**unknown whether ACLED sends `Retry-After` at all**, because the branch this replaced logged only
the status code — the new WARNING logs the header value or the literal `absent` precisely to
calibrate that on the next 429. Nor is it proven the incident was rate limiting rather than the
cursor API degrading under load; 429 is what the server said. **C-364 is recorded, not fixed**:
`profiles.py` is under a formal hold, and the entry does not license the change — nor does it assert
that `even_split` is the right correction. The F1/F2 coverage-parity ratios mis-fired a third time
here and remain the wrong instrument; converting them to absolute floors is a governance decision,
tracked on #518 rather than smuggled into a bug fix.

**Governance.** ADR-027 had decided the opposite in writing — *"the HTTP retry layer should continue
to fail fast on 4xx"* — and is **narrowed by inline amendment, not reversed**: its justification is
about *ambiguous* statuses, which is what UCDP's 400 rate-limit signal is, and 429 is never
ambiguous. UCDP's 400 handling stays at the pagination layer, untouched. ADR-018's Timeout Policy
gained the classification rule. No new ADR. **C-72 resolved** after sitting open seven months behind
a trigger that read *"not observed to date"*; **C-153's premise corrected** (ACLED does report a
total — with `with_total=true`, which we never sent); **C-356 corrected**. The register stands at 51
open concerns, 364 IDs assigned.

---

## v1.15 Addendum (2026-10-19)

**v1.15.0 (the export's 5h07m gets a breakdown, and four rounds of C-343 land).** This release
contains **no library code at all** — `git diff --name-only v1.14.0 development -- src/` is empty,
so the wheel is byte-identical to v1.14.0 apart from its version metadata. That is not an oversight
and it is worth stating plainly, because it explains what the release is *for*: the server deploys
by **git tag** (ADR-022), and the two things this release carries — a script and a set of guides —
reach production no other way. A consumer installing from PyPI gets nothing new. The server gets
the only instrument that can answer #501.

**What the server gets.** `scripts/export_zarr.py` now times four phases — `scan` (the `source_sums`
loop, one strided traversal of `grid.npy` per feature), `write` (`to_zarr` plus metadata
consolidation), `verify` (the ADR-011/C-144 round-trip integrity read) and `swap` (the `.tmp`
rename) — plus an explicit `other`, so the printed columns account for the whole of the `Time:`
line rather than a selected part of it. The breakdown prints to `logs/refresh.log` **and** persists
as `phase_seconds` in `data/assembled/export_ledger.jsonl`, which is the half that matters: logs
rotate, the ledger does not, and one measurement in a rotating log is not a trend.

**Why it exists.** The 2026-10-16 production run took **21,007s (5h50m)**, of which the zarr export
alone was **18,427s (5h07m) — 88% of the pipeline**. ADR-041's Context had the export at ~57
minutes. Nothing in the repo could attribute the other four hours to a phase, so nothing could be
optimised without guessing. The candidate explanation is pre-registered on #501 with a falsification
criterion committed **before** any production figure exists: `grid.npy` is C-contiguous with
features on the last axis, so `grid[:, :, :, i]` strides 316 bytes at F=79 and a 4 KB page yields
~13 useful float32s out of 1024 — **if `scan` comes in under ~25% of the export, that explanation is
refuted and abandoned.** The synthetic baseline, where 0.1 GB fits in RAM, puts `scan` at 10.1% —
the smallest named phase. The entire claim is that crossing the RAM boundary inverts that.

**What else lands.** Four rounds of C-343 ("writing the deploy tag is not deploying"), each a
correction to the previous one's blind spot: #497 found four more copies of the one-step claim;
#498 found that `~` after `sudo` expands as the caller, so six verification commands read the wrong
home; #499 gave the procedure one home and added the tmux rule; #500 found that the authority
established in #499 carried a duration figure **nobody had ever measured** — seven places claimed a
pipeline duration, spanning 24×, and two of the wrong ones had been written two days earlier as the
fix. The through-line, now recorded: *a consolidation concentrates error as effectively as it
concentrates authority, so it must verify what it promotes, not merely absorb what it demotes.*

**What this release does *not* fix.** The phase breakdown is *recorded* but nothing *compares* it
across runs — `check_health.py` has freshness SLOs and no duration SLO, so a second 5× regression
would still be invisible until someone read a log by hand. Flagged rather than built: one datapoint
does not justify a trend watcher, and the instrument that would have caught the first regression is
what this release ships. No change was made to chunking, compression, the slicing pattern or the
integrity check — each is a plausible remedy for a cause that is **not yet established**, and the
integrity check is an ADR-011/C-144 guarantee that must not be weakened to buy time.

---

## v1.14 Addendum (2026-10-12)

**v1.14.0 (ACLED pagination walks cursors — a provider-forced mechanism change).** ACLED deprecates
offset pagination on **27 October 2026**. Our harvester walked their API by `&page=N`; after that
date the parameter stops working. The failure shape is what made this urgent rather than routine: a
missed migration does not crash on the 27th, it surfaces on the **21 November** cron as a short
harvest — quiet, a month late, and in the dataset rather than the logs. This repo has been burned by
exactly that before (ADR-027 exists because `page_size=50000` made the UCDP API silently return
335,918 of 384,918 events while the harvest reported success).

**What a consumer gets.** `fetch_paginated()` in `acled.py` now walks `&cursor=X` and terminates on
a server-declared `next_cursor is None`. Two inferential terminators were deleted: the empty-page
break and the short-page break. Under cursor pagination a short page is *not* the end of the series,
and treating it as one is precisely how this migration would have truncated a harvest silently. The
walk is bounded by a non-advancing-cursor guard, so a stalled cursor raises instead of looping
against a rate-limited API. `AcledConfig` is unchanged — no field added or removed.

**The evidence, and why it was captured when it was.** The offset and cursor walks were compared
live while both still worked: 7,609 events over a full-country slice, 8 requests each way, identical
on event count, `event_id_cnty` sets, full-record equality and `content_digest`
(`ae4a6e815168e95f`), reproduced byte-identically at a second commit. The measurement was
pre-registered before any implementation code, and real envelopes from both walks are committed as
fixtures — after 27 October the offset side can never be recorded again, so the fixture replay is
the only thing that can still make the parity claim. See `reports/investigation_acled_cursor/` and
`notebooks/acled_cursor_parity.ipynb`. One hypothesis came back **negative** and is recorded as
such: no page arrived short while the cursor was live, so the deleted break would have agreed on the
measured slice. The deletion is structurally right but not vindicated by the data.

**What this release does *not* fix.** A harvest that returns fewer events than it should is still
recorded as `outcome: "success"` — `n_events` goes into the ledger and nothing reads it back
(C-359, #488). ACLED still returns `count`/`total_count` as null, so C-153 is amended, not closed.
The loop can no longer truncate silently; the ledger still cannot notice if something else does.

---

## v1.13 Addendum (2026-08-26)

**v1.13.0 (coverage bounds reach consumers; credential-carrier fixes reach the wheel).** The first
release since v1.10.0 whose `src/` changes actually alter behaviour for someone who `pip install`s
the package.

**What a consumer gets.** Three credential carriers stopped leaking (#388). `_redact_url` handled
query parameters and ignored URL userinfo — and its outer filter only fed it strings containing
`?`, so `https://user:pass@host/grid.zarr` never reached the redactor at all. `backends_zarr`
interpolated the store URL raw into seven error messages and logged a `NetrcParseError` by value,
which embeds the offending token. And `defaults.py` added the netrc credential with urllib's
`add_header`, which copies every header but `content-length`/`content-type` onto a redirected
request — so the **shared** basic-auth credential followed a 30x to any host. That last one was not
in the audit that prompted the work; it was found by reading CPython's redirect handler rather than
assuming its behaviour.

**What the pipeline gains, and why it needs a deploy.** `export_zarr.py` now publishes
`last_valid_month_ids` — every non-anchor source's trailing coverage bound — alongside the
`first_valid_month_ids` it always published, and `generate_consumer_data.py` copies both into the
consumer manifest, which carried no coverage bounds at all. **Neither ships in the wheel:** the
sdist includes `/src` only, so `scripts/` is server-side. Until the server runs this code, the
served store gains nothing, and the next scheduled export is **2026-09-21**.

*Why it was a problem worth a release.* The trailing bounds were **already being computed on every
run** and discarded by an export filter matching `first_valid_`. A consumer could see when ACLED
started and not when it stopped — and the entire ambiguity lives at the stopping end. CRAF'd received
a complete, zero-filled month for a month nobody had reported and shipped `0.0` for 2,432 admin-1
units where their own contract requires `NaN`; views-pipeline-core filed the same defect as an
unowned decision, because ADR-047 deferred it with no owner, no trigger and no issue.

**What this release does not fix, deliberately.** The boundary is *inferred* from non-zero sums, so a
partially-reported month reads as complete — the 2026-08-21 export declares the month it ran in as
fully observed (C-355). The declared bounds already exist in the ingestion ledgers. Deferred because
correcting it *moves* a number three repositories read, in the same release that makes five sibling
values *appear*; the first consumer to notice could not tell which had happened.

**Minor, not patch:** new published attributes on the store and new manifest fields are additive
features. No existing value or name changes — `last_valid_month_id` is untouched, because
views-postprocessing and views-models read it by that name and C-352 is open on what it should mean.

**Also in this release:** ADR-052 (the coverage and extrapolation policy, discharging ADR-047's line
68), ADR-014 §5's precedent applied one layer up, the seam contract pinned at `appwrite-seam-v1.7.1`
with its diff-read recorded beside the pin, and `PROVIDER_PROJECTED_EPOCHS` declaring that GHS-POP's
and GHS-BUILT-S's 2025 and 2030 epochs are provider projections delivered identically to observed
ones.

---

## v1.12 Addendum (2026-08-13)

**v1.12.0 (Python floor; no change to shipped code).** `src/` is untouched again — the wheel is
byte-identical apart from metadata. Minor rather than patch because the *supported environment set
grew*: `requires-python` moved `>=3.12` → `>=3.11`.

*Why it was a problem worth a release.* This repository was the only one on the platform above 3.11.
Everything else declares `>=3.10` or `>=3.11`, and the views-models conda environments run 3.11.14 /
3.11.15 — so `pip install views-datafactory` failed in all four of them, and 28 requirements files
could not use the package at all. The floor was never chosen: ADR-030 set `>=3.12` in May because
*"tifffile's current releases require it"*, a fact about a vendor at a moment. 3.11 was never
considered — the string does not appear in that ADR. Nothing in our own code needs 3.12; verified by
running the suite, ruff, mypy and `compileall` at 3.11.13 before deciding.

*The cost, which is permanent and worth stating.* `uv.lock` now forks. Under 3.11 the raster stack
resolves `tifffile 2026.3.3` / `imagecodecs 2026.3.6`; under >=3.12 it stays `2026.5.15` /
`2026.5.10`. Both upstreams dropped 3.11 deliberately — tifffile adopted PEP 695 syntax, imagecodecs
ships `cp312-abi3` wheels only — so a 3.11 consumer is pinned to the March-2026 line for good. The
required CI check runs the floor and therefore exercises the *older* decoder than the server does
(**C-347**); a non-required `test-py313` job covers the production line until it can be made
required. ADR-030 amended rather than superseded — the tooling decision was never in question.

*What the change exposed rather than caused.* `imagecodecs` decodes every GHS-POP and GHS-BUILT-S
GeoTIFF — all of them LZW — is imported by **nothing** under `src/`, and until this release **no
test in this repository had ever written a compressed TIFF**. An import-graph audit would have
called the dependency removable, and removing it would have broken every production raster read
while leaving the suite green. Now covered. Also registered: **C-348** (nothing asserts which
interpreter the server runs, and the wider floor now lets that choice select a decoder) and
**C-349** (a config value restated in prose has nothing binding it back — the deployment guide said
"Install Python 3.10+" for the three months the floor was `>=3.12`).

---

## v1.11 Addendum (2026-08-03)

**v1.11.0 (governance repair; no change to shipped code).** `src/` is untouched — the wheel is
byte-identical to v1.10.0 apart from metadata. Minor rather than patch for exactly one reason: the
`views-frames` floor moved.

*The dependency floor, and why it is a release at all.* `views-frames>=1.0` was too loose, and worse,
`uv.lock` had **pinned 1.0.0 since June** — `uv lock` keeps an existing pin while it still satisfies
the constraint, so nothing ever pulled it forward. Six weeks of CI ran against pre-amendment MAP/HDI
semantics. views-frames changed how the summary statistics are computed three times (1.2.0 outside-in
HDI tower; 1.3.0 no magnitude-based zeroing; 1.9.0 tower-tip MAP `tip_mass` 0.5→0.25), all shipped
MINOR. Floor now `>=1.10.2`; the server's environment inherits it on redeploy. C-337, and
views-frames#237 filed upstream about `CONFORMANCE_FLOOR` reading as a safe dependency floor when it
is not.

*Release procedure.* Two guides described contradictory rituals and the more detailed one prescribed
commands branch protection forbids. Consolidated into `publishing_to_pypi.md` as the single home, with
the post-release back-merge that had been skipped after **every** release before v1.10.0.
`release-topology.yml` now detects the divergence daily instead of relying on someone running the
suite at the right moment (#402).

*Monitoring.* C-335 closed: a Better Stack monitor watches the serving path, verified live. The
freshness half moved to `serving-freshness.yml` because keyword matching is a paid feature — and the
drill found ADR-051's specification of that check was itself wrong, so buying it would not have
helped. Setup of record in `docs/guides/monitoring.md`.

*Documentation.* `validate_docs.sh` now runs in CI as a required check, having previously run nowhere.
Full base-docs audit of 54 ADRs and 34 CICs: ten line-number citations replaced with symbol names,
`lab_grid` references annotated (views-metric-lab deleted that package), and a CIC written for
`load_dataset` — the public contract, which had none while 32 config dataclasses did.

*Operational.* C-330 resolved on the server: logrotate had been pointing at a path the pipeline left
months earlier, exiting successfully every night. C-339 registered — I destroyed `refresh.log` while
fixing it, with a pasted multi-line command.

*Not in this release.* GDL token rotation (done 2026-08-01, operator) and the server deploy tag.

## v1.10 Addendum (2026-07-31)

**v1.10.0 (dependency hygiene + governance repair).** Minor, not patch: the
dependency set changed for consumers.

*Packaging.* `pandas` moved from a required dependency to a `[pandas]` extra
(#378) — with the honest caveat recorded in `pyproject.toml` that the extra
gates **nothing** today, because xarray requires pandas and no installable
configuration of this package lacks it. The declaration makes pandas *not
imported*, not *not installed*; #381 asks whether the remote zarr reader can
drop xarray, which is what would make it real. Verified per-package in a clean
venv (xarray is the sole carrier). Import purity is now enforced by subprocess
probes (`tests/test_import_purity.py`) — in-process assertions are worthless
once pytest has loaded the module. `matplotlib` was demoted and then
**restored**: views-hydranet imports it at module level without declaring it,
and four views-models environments receive it through us (C-334,
views-hydranet#215). Adapters split so legacy and frame-native outputs stop
sharing a file (#379).

*Consumer surface.* `load_dataset` gained a `storage_options` seam, so a new
API can bring its own auth instead of waiting on a netrc entry on our server
(P6). Local paths are unaffected — xarray rejects storage options for local
zarr, which a test caught before the code shipped.

*Governance.* Branch protection enabled on both long-lived branches with
`enforce_admins: true` (C-320) — it caught two real errors of mine within
hours. All GitHub Actions pinned to commit SHAs (C-329). ADR-026 gained a
credential ownership table with named roles and review dates (#392), and its
false "Public GitHub is safe" sentence was corrected (#391) — a working Caddy
password had been committed in post-mortem prose. C-330 was **retracted**: it
claimed no log rotation exists, but the archive records logrotate configured on
the server 2026-03-31; the entry inferred world state from repo contents. The
WET-before-DRY deferral was re-audited (C-164): half its inventory was already
done, and its "9 sources" unit counted nothing.

*Not in this release.* GDL token rotation (C-324) and the server tag bump are
operator actions. #381, #387, #341, #363, #368 remain deferred.

## v1.9 Addendum (2026-07-27)

**v1.9.0 (go-public + PyPI + onboarding):** repo public, first PyPI release
(`pip install views-datafactory`; Trusted Publishing/OIDC via
publish_package.yml, TestPyPI-rehearsed); first-time-user guide
(`docs/guides/model_consumer_quickstart.md`) + guides index; credential guide
gaps closed (GDL token); house install convention switched to PyPI floor pins
(`>=X.Y.Z`, never `@development`); docs use `DEFAULT_REMOTE`, never the bare
IP. Hardening: server SSH now key-only (C-88 addendum); C-318 cleartext-auth
trade-off recorded. Test-suite integrity restored: C-319 (lock contamination,
42 errors/run since v1.8.1) + C-320 (deploy gates red in CI) + C-321 (401 →
raw aiohttp error, found by the TestPyPI rehearsal) — CI green again.
Gates unchanged; next milestone remains WDI (after #341 Kosovo/GAUL).

## v1.8 Addendum (2026-07-21)

**v1.8.0 (epic #342 "Own the consumer contract"):** public `OutputFormat` +
`CONTRACT_VERSION` + `is_valid_output_format` (ADR-050); committed real-save()
conformance fixture + language-neutral `contract.json` (executable layout
spec with drift alarm); `datafactory_query` split by responsibility
(dataset.py 613→263: backends_zarr / backends_npy / coverage);
`docs/guides/consumer_contract.md`. Unblocks pipeline-core #162→#161
(FeatureFrame-native pipeline); views-frames#200 formalizes byte-layout
ownership. #116 closed. Gates unchanged; next milestone remains WDI.

## v1.7 Addendum (2026-07-19)

Between v1.6 and this addendum, three releases shipped without changing the
plan's gates or roadmap position:

- **v1.6.1–v1.6.3 (staleness sprint):** dynamic version/year defaults across
  harvest configs, DGP ordering check warn-only (C-311), ACLED store
  uniqueness guard (C-312), dynamic script end-years (C-313). UCDP v26.1
  (1989–2025) and ACLED through 2026 now serve with zero manual bumping.
- **v1.7.0 (epic #322 "Trust what we serve"):** consumer contract
  verification as the pipeline's final step (freshness FAILs, plausibility
  WARNs), dead-man heartbeat failure ping (verified live), zarr source
  metadata, canonical `priogrid_id`, atomic raw snapshots, ACLED Jan-2026
  spike adjudicated REAL (#320).

Next feature milestone remains **WDI (10th source)** — the WET-before-DRY
inflection (D-38): pipeline registry, assembly extraction, named channel
map (C-287).

---

## Current State

### What Works

| Layer | Component | Status | Tests |
|-------|-----------|--------|-------|
| 0 | Provenance (digests, ledgers, locking, rotation, schema fingerprint, health diagnostics) | Done | 47 |
| 0 | HTTP retry with backoff + jitter (`datafactory_http`) | Done | 7 |
| 1 | PRIO-GRID backbone (grid, temporal, parity, shapefile, land mask) | Done | 67 |
| 1 | Harvester — UCDP annual | Done | 15 |
| 1 | Harvester — UCDP candidate | Done | 16 |
| 1 | Harvester — UCDP .9 | Done | 14 |
| 1 | Harvester — PRIO-GRID static (34 variables) | Done | 13 |
| 1 | Harvester — GAUL admin boundaries (3 levels) | Done | 12 |
| 1 | Harvester — ACLED (OAuth2, paginated, year-by-year, courteous) | Done (server-proven) | 46 |
| 1 | Harvester — GHS-POP (raster, bounded memory) | Done (server-proven) | 21 |
| 1 | Harvester — GHS-BUILT-S (raster, bounded memory) | Done (server-proven) | 16 |
| 1 | Harvester — V-Dem (CSV, 485 indicators, subset extraction) | Done (server-proven) | 14 |
| 1 | Harvester — SHDI (CSV, 4 indices, GDL subnational regions) | Done (server-proven) | 8 |
| 2 | Consolidation — UCDP (3-source, vintage-aware, atomic writes) | Done | 35 |
| 2 | Consolidation — ACLED (single-source, metadata tagging) | Done (server-proven) | 13 |
| 3 | Viewpoint — UCDP (survivorship, spatial distribution ADR-049, filtering, profiles) | Done | 134 |
| 3 | Viewpoint — ACLED (event type filter, date_month, profiles) | Done (server-proven) | 20 |
| 3 | Viewpoint — GHS-POP (raster → cell-month, bounded memory) | Done (server-proven) | 18 |
| 3 | Viewpoint — GHS-BUILT-S (raster → cell-month, bounded memory) | Done (server-proven) | 15 |
| 3 | Viewpoint — V-Dem (country-year → cell-month, 8 selected indicators) | Done (server-proven) | 24 |
| 3 | Viewpoint — SHDI (GDL region → cell-month, NaN preservation ADR-042) | Done (server-proven) | 12 |
| 4 | Grid compilation — UCDP (columnar placement, feature disaggregation, configurable dtype/fill) | Done | 39 |
| 4 | Grid compilation — ACLED (8 features, column projection, OOM-safe) | Done (server-proven) | 11 |
| 4 | Grid compilation — GHS-POP, GHS-BUILT-S, V-Dem, SHDI (pregridded, skip-consolidation) | Done (server-proven) | 24 |
| — | Assembly (6 compiled sources + static + admin → 79 features, temporal anchor ADR-047, content-addressed skip ADR-041) | Done (server-proven) | 30 |
| — | Adapters (FeatureFrame via views-frames, grid-to-DataFrame, conservation ADR-040) | Done | 42 |
| — | Query (regions, temporal parsing, unified load_dataset, zarr support, pre-coverage warning) | Done | 38 |
| — | Consumer parity (DataFrame, FeatureFrame, zarr vs VIEWSER gold set) | Done | 3 (marker-gated) |
| — | DAG enforcement | Done | 1 |
| — | Cross-layer schema contract tests | Done | 12 |
| — | Falsification suites (deploy gates v1.3/v1.4/v1.5/v1.6, ADR compliance, SOLID) | Done | 155 |
| — | Structural invariants + script structure tests | Done | 38 |
| — | Health check tests | Done | 17 |
| — | HTTP serving (Caddy, basic auth, cron, healthchecks.io monitoring) | Done | 0 (operational) |
| — | Verification examples (`examples/run_examples.sh`) | Done | 15 scripts |
| — | Remote verification (10-check server probe) | Done | 0 (script) |

**Total: ~2,308 tests (pytest) + 15 verification examples + 10-check remote verification**

**Status key:**
- **Done** = code exists, tested, validated against real data
- **Done (server-proven)** = code exists, tested, and confirmed working end-to-end on the production Hetzner server

### Architecture

- **9 packages** under `src/datafactory_*`: provenance, http, priogrid, harvester, consolidation, viewpoint, compilation, adapters, query
- **8 upstream providers** (11 registry entries; UCDP is three): UCDP (annual + candidate + .9), ACLED, GHS-POP, GHS-BUILT-S, V-Dem, SHDI, PRIO-GRID static, GAUL admin — this list has always had 8 items, which is likely where the phantom "9" came from
- **79 assembled features** across conflict, population, built environment, democracy, human development, static geography, and admin codes
- **50 ADRs** (10 constitutional + 40 project-specific)
- **32 CICs** (class intent contracts)
- **Technical risk register** (ADR-020): 308 concern IDs tracked, 277 resolved, 28 open (0 Tier 1, 1 Tier 2, 4 Tier 3, 17 Tier 4, 6 deferred by design), 8 open disagreements
- **Deployed:** v1.5.0 on Hetzner, serving 79 features via zarr + parquet

### WET-before-DRY Status

Nine data source pipelines exist. They share structural patterns but have real differences:

- **Harvesters:** ACLED uses OAuth2; UCDP uses API token; GHS-POP/GHS-BUILT-S are raster downloads; V-Dem/SHDI are CSV.
- **Consolidators:** UCDP merges 3 sub-sources with vintage tracking (ADR-017); ACLED merges one source. GHS-POP, GHS-BUILT-S, V-Dem, and SHDI skip consolidation entirely (ADR-029, ADR-034, ADR-035, ADR-036).
- **Viewpoints:** UCDP has survivorship strategies, spatial distribution (ADR-049), and filtering. ACLED has event type filters. GHS-POP/GHS-BUILT-S use bounded-memory raster processing. V-Dem uses country-year broadcast. SHDI uses GDL region mapping with NaN preservation (ADR-042).
- **Compilers:** UCDP/ACLED use `FeatureSpec` (ADR-024); GHS-POP, GHS-BUILT-S, V-Dem, SHDI use `PregriddedCompilationConfig` (direct cell assignment).

**Rule (C-44/C-164):** WET-before-DRY. The unit is **pipeline sources wired into `assemble_grid.py`** — 6 today (UCDP, ACLED, GHS-POP, GHS-BUILT-S, V-Dem, SHDI), threshold 10. Abstract types (Protocol/ABC for provenance) and the assembly registry stay deferred until the 10th forces interface extraction. Provenance sub-packaging is **not** on this clock: its trigger is a consumer needing a strict subset of the 21 exports, and no source count produces that. Earlier text here said "9 sources", a number matching no artifact in the repo (C-164 addendum, 2026-07-31).

---

## Version History

### v1.0 — Single-user research deployment (2026-04-02) — COMPLETE
### v1.1 — Multi-user / external consumers — CODE COMPLETE (operator work blocked)
### v1.2 — Consumer API + ACLED (2026-05-08) — COMPLETE

29 patch releases (v1.2.0 through v1.2.29). ACLED end-to-end on server, consumer API with `load_dataset()`, VIEWSER parity, 51 features, 6 data sources, ~821 tests.

### v1.3 — Source expansion: GHS-POP, GHS-BUILT-S, SHDI, area-majority (2026-06-15) — COMPLETE

| Criterion | How verified | Status |
|-----------|-------------|--------|
| All v1.2 criteria | — | Done |
| GHS-POP harvester + viewpoint + compilation | End-to-end pipeline, 21+18 tests | Done |
| GHS-BUILT-S harvester + viewpoint + compilation | End-to-end pipeline, 16+15 tests | Done |
| SHDI harvester + viewpoint + compilation | End-to-end pipeline, 8+12 tests, NaN preservation (ADR-042) | Done |
| Area-majority GAUL assignment (ADR-039) | 259,200-cell generation, hypothesis tests H1-H5 | Done |
| Cross-layer schema contract tests | 12 tests (C-288) | Done |
| Count conservation at consolidation/viewpoint | Conservation module + hierarchical reconciliation (ADR-040) | Done |
| Grid grows from 51 to 79 features | Assembly verified, features.json updated | Done |
| Falsification deploy gate | `test_falsification_deploy_v130.py` survived | Done |

Key ADRs: ADR-029 (GHS-POP), ADR-034 (GHS-BUILT-S), ADR-036 (SHDI), ADR-039 (area-majority), ADR-040 (count conservation), ADR-041 (content-addressed skip), ADR-042 (SHDI NaN preservation), ADR-043 (GAUL Azores supplement).

### v1.4 — V-Dem, data soundness, test hardening (2026-06-24) — COMPLETE

| Criterion | How verified | Status |
|-----------|-------------|--------|
| All v1.3 criteria | — | Done |
| V-Dem harvester + viewpoint + compilation | End-to-end pipeline, 14+24 tests, 8 democracy indicators | Done |
| Data soundness invariants (ADR-045) | Cross-layer contract tests | Done |
| views-frames adoption | FeatureFrame via views-frames v1.0.0 | Done |
| Coastal gap cell validation | 946 cells verified, africa_me_gaul region | Done |
| Pre-WDI test hardening | 33 new tests: assembly, query, provenance locking | Done |
| Documentation drift cleanup | 15 governance files updated | Done |
| Falsification deploy gate | `test_falsification_deploy_v140.py` survived | Done |

Key ADRs: ADR-035 (V-Dem), ADR-044 (source taxonomy), ADR-045 (data soundness), ADR-046 (UCDP schema evolution).

### v1.5 — Conservation hardening, temporal alignment, scaling headroom (2026-06-27) — COMPLETE

| Criterion | How verified | Status |
|-----------|-------------|--------|
| All v1.4 criteria | — | Done |
| Count conservation hardening | NaN guard, float64 regression, intensive quantity warning (C-258) | Done |
| Consumer bridge cleanup | Removed `lr_*` rename, serve raw factory names | Done |
| Assembly temporal anchor (ADR-047) | `first_valid_*_month_id` in provenance, pre-coverage consumer warning | Done |
| Scaling headroom | Columnar extraction in compilation (C-144), column-selective viewpoint reads (C-145) | Done |
| Infrastructure test coverage | Aliased dict fix, ACLED column guard, placement column filter | Done |
| ADR-003 compliance — declared aggregation types | ADR-048, `feature_agg_types` in SourceEntry (C-299) | Done |
| ADR-049 — Spatial distribution of imprecise UCDP events | where_prec 4-6 distributed across admin-region cells | Done |
| Falsification deploy gate | `test_falsification_deploy_v160.py` in progress | In progress |

Key ADRs: ADR-047 (temporal anchor), ADR-048 (declared aggregation types), ADR-049 (spatial distribution).

### v1.6 — Deploy readiness (target: 2026-06-29) — IN PROGRESS

| Criterion | How verified | Status |
|-----------|-------------|--------|
| All v1.5 criteria | — | Done |
| Version bumped to 1.6.0 | `pyproject.toml` | Pending |
| Product plan current | This document (v12) | Done |
| Sprint issues closed | 50 of 68 closed, 18 remaining | Done |
| main/development mergeable (ff-only) | Merge main into development, then ff-only to main | Pending |
| Stale release branches deleted | `release/v1.5.0` | Pending |
| Falsification deploy gate passes | `test_falsification_deploy_v160.py` all green | Pending |

### v2.0 — Institutional / scaled deployment

| Criterion | How to verify |
|-----------|--------------|
| All v1.6 criteria | — |
| WDI integrated | WDI compiled + assembled + served. NB this is the **7th** pipeline source, not the 10th — the old "10th source" phrasing assumed the uncountable 9 (C-164 addendum). |
| WET-before-DRY abstractions extracted | Protocol/ABC for provenance, assembly registry — gated on **10 pipeline sources**, which WDI alone does not reach. This criterion and the WDI criterion are now independent; previously they were assumed to fall together. |
| OAuth2 / institutional SSO | Caddy `forward_auth` + oauth2-proxy |
| Per-user audit trail | Access logs with authenticated username |
| Circuit breaker on APIs | `datafactory_http` circuit breaker module |
| Pipeline duration tracked | Provenance ledger includes `duration_seconds` |

---

## Prioritized Action List

### Active (v1.6 deploy)

| # | Task | Effort | Status |
|---|------|--------|--------|
| 1 | Bump version 1.5.0 → 1.6.0 | Trivial | Pending |
| 2 | Merge main into development (resolve divergence) | 10 min | Pending |
| 3 | Delete stale `release/v1.5.0` branch | Trivial | Pending |
| 4 | Run v1.6.0 falsification tests | 5 min | Pending |
| 5 | Merge development → main (ff-only) | 5 min | Pending |
| 6 | Tag v1.6.0, deploy | 15 min | Pending |

### Blocked (v1.1 operator work)

| # | Task | Blocker |
|---|------|---------|
| 17 | Register domain + HTTPS | Domain not registered |
| 18 | Restrict SSH to institutional IPs | IT CIDRs not provided |
| 19 | Service account + deploy key | Requires SSH to server |

### Next (v2.0 source expansion)

| # | Task | Ref | Depends on |
|---|------|-----|------------|
| 30 | WDI harvester + full pipeline (27 indicators, 45 models) | `reports/rd_roadmap_wdi.md` | v1.6 deployed |
| 31 | Extract shared abstractions at 10th source | C-44/C-164 | WDI integration |

### Deferred (v2.0 infrastructure)

| # | Task | Ref | Target |
|---|------|-----|--------|
| 20 | OAuth2 (forward_auth + oauth2-proxy) | C-97 | v2.0 |
| 21 | Per-user audit trail | C-97 | v2.0 |
| 22 | Circuit breaker for APIs | C-70 | v2.0 |
| 23 | Pipeline duration tracking | C-91 | v2.0 |

---

## Architecture References

| ADR | Relevance |
|-----|-----------|
| ADR-003 | Authority of declarations over inference (constitutional) |
| ADR-011 | Fail-loud: crash-stop fault model (constitutional) |
| ADR-012 | 4-layer graph architecture |
| ADR-013 | Consolidation: lossless, append-only, bitemporal |
| ADR-014 | Viewpoints: disposable, rebuildable, versioned |
| ADR-015 | UCDP consolidation + viewpoint specifics |
| ADR-016 | Viewpoint profiles — constitutional, applies to all sources |
| ADR-017 | Vintage-aware consolidation (content-digest dedup) |
| ADR-018 | Operational resilience + timeout policy + freshness SLO |
| ADR-020 | Technical risk register |
| ADR-021 | Zarr export format |
| ADR-022 | Tag-based deployment gate |
| ADR-023 | Viewpoint builder invariants |
| ADR-024 | Compilation grid invariants |
| ADR-025 | Country identity via GAUL |
| ADR-026 | Credential management — UCDP token + ACLED OAuth2 |
| ADR-027 | Harvest count verification |
| ADR-028 | ACLED consolidation + viewpoint specifics |
| ADR-029 | GHS-POP as first population source |
| ADR-030 | Raster tooling |
| ADR-031 | Resource ownership and data representation |
| ADR-033 | Data source catalog |
| ADR-034 | GHS-BUILT-S as built-up surface source |
| ADR-035 | V-Dem as democracy source |
| ADR-036 | SHDI as subnational HDI source |
| ADR-037 | Bounded-memory compilation |
| ADR-039 | Area-majority GAUL assignment |
| ADR-040 | Count conservation and hierarchical reconciliation |
| ADR-041 | Content-addressed skip |
| ADR-042 | SHDI NaN preservation |
| ADR-045 | Data soundness invariants |
| ADR-046 | UCDP schema evolution |
| ADR-047 | Assembly temporal anchor |
| ADR-048 | Declared feature aggregation types |
| ADR-049 | Spatial distribution of imprecise UCDP events |
