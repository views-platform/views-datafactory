# Risk register — change log

Narrative history of how `technical_risk_register.md` evolved: what was registered, what
was corrected, and what was retracted. Newest first.

**Why this file exists.** The register header used to carry this narrative inline, where it
competed for space with the header's other job — being an index. The search-window guard
(`test_falsification_merge_readiness.py`, 8000 chars) then forced someone to delete history
whenever the two collided. On 2026-08-02 two entries were retired purely to reclaim 1200
characters, not because they had stopped being true. **Both are restored below.** Separating
the two jobs keeps the index findable and lets this record grow without anything being
deleted to make room (#404).

**The corrections are the valuable part.** An entry registered, then retracted, then partly
re-confirmed by observation (C-330) says more about how this project reasons than any clean
entry could.

---

## 2026-12-14 — C-382: the wrong country on 289 border cells, found by FAO

- **C-382** (Tier 1, trigger fired) registered. The area-majority join ranks single admin-2
  polygons and inherits the country, so 289 cells (287 delivered) carry a different country than
  the one covering most of the cell, and 1,057 a different admin-1 unit. FAO's integrator reported
  Burundi with 5 cells against 11 in the public VIEWS API; the size was measured on 2026-12-14
  (#763). The same tables steer the spreading of imprecise UCDP events: about 79,000 deaths (2.0%)
  change cell under corrected labels, an estimate.
- **What the register had.** C-353 measured the same join on 2026-08-21 and recorded "none at
  `gaul0_code`". True for its question; its two rankings shared the polygon-level rule. ADR-039's
  amendment of 2026-12-07 described the behaviour and said it had not been measured. Neither led to
  a measurement. That is the finding about this register: a written "not measured" on something we
  publish was treated as a footnote.
- **C-353** gains a note pointing here. Open concerns 57 → 58; Tier 1 0 → 1; fired triggers 7 → 8.

## 2026-12-11 — C-380 and C-381 from the admin-1 table's reviews

- **C-380** (Tier 3) registered: a rollback past #725 leaves `admin1_month.parquet` served, stale
  and unlisted, because the export's stale-file cleanup covers only `region_*.csv`. Found by the
  code review of PR #742; the file now carries its store's identity in its metadata.
- **C-381** (Tier 4) registered: the reference step now reads GAUL's L1 attribute table, which the
  harvest does not re-download while its per-cell tables are cached. Found by the same review; the
  error message names `harvest_gaul.py --force`.
- Not registered: the nesting check's tolerance of one part in a million (accepted by design,
  ADR-057 amendment of 2026-12-11). Every other finding of the code review and the guard audit was
  fixed in the PR.

## 2026-12-07 — C-379's cause removed in code; header history moved here

- **C-379** updated: story 3 of epic #720 (#723, PR #737) makes the country table's cell set a
  declared setting (ADR-057, `region_definitions/regions.toml`), with value `gaul_coded`. The 53
  codes with no `land_gaul` cell gain rows. The entry stays open until the next run publishes the
  table (#730).
- The **Last update** line had grown an "Earlier, …" chain since 2026-12-01, against this file's
  rule. Those clauses are kept here, as they read: *2026-12-04: C-376 updated: the export now writes
  the build identity into `.zmetadata` and the stamp script is deleted (#682); open until a consumer
  records it (#753). 2026-12-01: C-379 registered (Tier 3): the served country-month table falls far
  below some countries' full totals and leaves 53 country codes out (#699, #698); C-301's trigger
  occurred and was met by a refusal. C-377 resolved by #671 (PR #690). C-378 registered (Tier 2), UCDP
  activity weights count an event once per surviving row (#688).*

## 2026-12-01 — C-377 resolved: the export's skip sees what the store says about itself

**Resolved:** C-377 (Tier 3).
**Source:** story 4 of epic #673 (#671, PR #690); `/code-review high` and an independent guard audit on that PR.

When the digests say "skip", the export now compares the store's combined metadata with what the running release would write. It re-exports on a missing required name, a damaged metadata file, a published name the release would not write, or a differing value known before the grid is read. One function builds those values for both the export and the check. Assembly's half was closed by #676 the same day.

**Skipped, and why.** The review's other findings on PR #690 were defects in the new code and were fixed there. One was declined, not registered: rewriting only the attributes of a stale store, instead of re-exporting it. It would save about five hours once per field-changing release, at the cost of a second write path for the published store; the monthly run already re-exports in full whenever the grid changes, which is most months.

## 2026-12-01 — C-378: activity weights count an event once per surviving row

**Added:** C-378 (Tier 2).
**Updated:** C-377 (assembly's skip now sees declaration changes; the export's half remains).
**Source:** `/code-review max`, `/code-review high` and deliberate breakage runs on PR #687, story 3 of epic #673 (#676).

**C-378.** The temporal and spatial activity weights are built from the table after stale-version filtering and before survivorship, so an event present in two releases lends its deaths to its neighbours twice. Totals are conserved; placement is not. Measured on the June local copy only: pool fatalities ×2.04, uneven by year, 12,119 deaths in a different month under the production profile. The same copy holds annual 25.1 twice, from two ingests, which is most of the doubling. Tier 2 because published deaths move with no signal and the doubling does not cancel out of the weights; not Tier 1 because totals hold and production is unmeasured. Filed as #688.

The finding came from a review whose reviewers died on a usage limit before writing up. Their experiments and printed results survived in the session's scratch area and were extracted afterwards; the mechanism and the duplicated release were then re-checked directly.

**Into C-377.** Story 3 made each carried declaration's digest an input to assembly's skip, so the assembly half of C-377 is closed and tested. The export's skip still compares the grid digest only.

**Skipped, and why.** Fourteen other review findings on PR #687 were defects in the new code and were fixed in the same PR, each with its guard broken deliberately and seen red; they are not risks. The usage-limit failure that killed the first review is a tooling event, not a project risk.

## 2026-12-01 — C-377: a release that only changes metadata does not reach a store the export skips

**Added:** C-377 (Tier 3).
**Merged into:** C-376 (the stamped build identity reached `.zattrs` and not `.zmetadata`), C-375 (the 2026-11-24 measurement was afterwards described as missing).
**Source:** `/code-review max`, `/review-diff` and an independent `/falsify guard` audit on PR #685, the export-metadata guard (#675).

**C-377.** The export's skip path compares the grid's digest with `source_digest` in the existing store and nothing else. Every field epic #673 adds changes the store's metadata and no grid value, so on a run that skips, the new release's fields never reach the served store and the run prints PASS. The scheduled run will very likely re-export because a new month of data changes the grid; a re-run after deploying a tag will not. Tier 3: no value is wrong and the 168-hour health check bounds the staleness, but the pipeline reports success while the store lacks what the release was cut to publish.

**Into C-376.** Measured on 2026-12-01: the identity stamped on 2026-11-30 is in `.zattrs` (21 keys) and absent from `.zmetadata` (14 keys), the copy the standard reading library opens. The stamp never updates the combined copy. A real export does, so the gap heals when one runs. The new round-trip test guards the export and not the stamp script.

**Into C-375.** ADR-054 §5 and several issue comments called the data path's redirect behaviour "unverified" after C-375 had measured it to forward the credential. An understatement, not a change of conclusion. Recorded because it is this register's own named failure — an entry quoted without reading what had been added to it.

**Skipped, and why.** `test_deploy_epic_issues_closed` failed locally on 2026-12-01 because two newly filed stories had been given the `deploy` label, which that test reads from live GitHub. That the test reads live state and passes silently without `gh` is already recorded in the 2026-11-12 audit notes; the label was a filing mistake, corrected on the issues, and is not a new risk. Thirteen surviving mutations from the guard audit are not registered either: eleven were closed in the same PR, each re-run and seen red, and two are accepted limits named in the PR.

## 2026-11-24 — C-375 and C-376: a guard that covers the wrong path, and a consumer that cannot name its data

**Added:** C-375 (Tier 3), C-376 (Tier 2, trigger fired).
**Merged into:** C-318 (third exposure axis for the same credential), C-336 (an ADR naming one implementation of two).
**Source:** an operator question about where a credential invariant should be declared, which turned into a measurement.

**C-375.** The invariant that the data-server credential must not leave the host it was resolved for is declared nowhere, guarded in one place, and false in another. `get_last_valid_month_id()` uses `urllib` with `add_unredirected_header` and is covered by `test_basic_auth_is_added_as_an_unredirected_header`. `_resolve_storage_options()` — the path every data read uses — hands the credential to `aiohttp` as a session-level `auth`. Measured 2026-11-24 with two local servers differing in hostname and port, against the pinned `aiohttp 3.13.5` and `fsspec 2024.12.0`, and confirmed through `fsspec` rather than only raw `aiohttp`: a session-level credential is forwarded across the redirect, a per-request one is not, and moving `auth` out of `client_kwargs` keeps authentication working on the first hop.

Registered at Tier 3 rather than 2 or 4. Reads work and values are unaffected, and C-318 already records this credential as guarding ACLED redistribution courtesy rather than confidentiality while crossing plaintext HTTP on every chunk request — so the marginal exposure is small and requires our own Caddy to redirect. But a security property that an ADR documents, a test appears to guard, and the main path does not hold is more than a code-quality note, and its falseness was invisible from every angle that looked like diligence.

The consequence that is not about security: five consumer notices written the same day argued for keeping a thin client wheel *because four repositories inherit this property for free*. They inherit it on one metadata read and not on the data path, so the argument is false as written and the #619 design question must be re-answered without it.

**C-376.** Eighteen model runs underlying a paper were produced across two store builds. The runs of 2026-11-13 and 2026-11-17 read a store built before the annual-release supersession fix existed — merged 2026-11-19, tagged v1.19.0 on 2026-11-20 — and the run of 2026-11-24 read the 2026-11-22 build that contains it. 321 events and 4,939 deaths across 24 years separate the two.

Neither consumer safeguard could detect it, and both looked like diligence. Their manifests record our library version; the three consumer-facing packages are byte-identical between v1.18.1 and v1.20.0, so that string could not have moved. Their one-cell fingerprint passed identically across the rebuild, because one cell out of roughly 24.9 million cell-months cannot see 4,939 deaths spread over 45 country-years, and the month they chose sits outside the years that moved most.

Tier 2, not Tier 1: our data was correct at every point, and the 2026-11-22 build matches UCDP release 26.1 exactly in all nine measured cells. One correct dataset was silently substituted for another, which is structural fragility with a realized instance rather than silent corruption.

**Skipped, and why.** The session also produced a tooling error of this assistant's — a `pkill` pattern that matched its own shell and killed a render before it ran — and a claim-hygiene failure, the false inheritance argument above. The first is not a project risk. The second is recorded inside C-375 as a consequence and corrected in the five notices, rather than given an entry of its own.

## The check that looks outside the repository, and the abstraction deliberately not built (2026-11-22)

~~C-372~~ resolved; **C-374** registered. The two halves are the point: one gap closed, one decision
openly postponed rather than taken by accident.

**The gap.** C-372 said that nothing here compares a published total against the source's own
published total, and that a multi-expert panel had produced four options and chosen none — which
is the state #597 exists to stop being read as an oversight. Both halves are now answered. Option
**(A)** was chosen: an out-of-band comparison inside the monthly pipeline, signalling through the
existing failure path rather than through CI. `data/` is gitignored and CI has no fetch step, so
a test asserting real totals would skip there — the C-370 pattern, a guard that cannot fire — and
branch protection carries `enforce_admins`, so anything that can fail blocks every merge.

**The decision is recorded, which was the part actually missing.** ADR-040's amendment of
2026-11-22 states the property, where it is checked, why not in CI, and why the comparison is
against the release pinned in our own store rather than the source's live web figure: the pinned
release makes the check **stationary**, so it cannot redden because the source revised its own
back catalogue, and a check that reddens for reasons outside the repository trains its reader to
ignore it.

**Observed failing before being trusted, and by the right amount.** 50 state-based 2023 events
carrying 151 deaths were removed from the annual release in a copy of the store — the exact shape
of the defect this is about. The published figure fell by exactly 151 and the unexplained
remainder rose by exactly 151. Nine mutations against the script, all nine caught.

**The first end-to-end run reported 108 of 108 totals as failures against a store that was fine.**
Annual 25.1 sits in the consolidated store under two harvest vintages — 769,836 rows for 384,918
distinct ids, each exactly twice, harvested 2026-03-23 and 2026-05-21. That is ADR-017's subject.
A check that compares our aggregate to the source's has to replicate the viewpoint's survivorship
to do it, and replicating it loosely produces a false alarm the size of the thing it is looking
for. That is the argument for (A) over (C): a tired reader of 108 failures widens a tolerance; the
script's author goes and finds ADR-017.

**C-374 is the restraint, written down so it survives.** Source parity is one instance of drift
detection, and the same shape plausibly applies to ACLED, V-Dem, SHDI and both GHS rasters. No
component, module, base class or registry is introduced, because one implementation is evidence of
one case. Three concrete reasons the abstraction is not yet knowable: the reference is not the same
kind of object per source, "equal" is not the same relation, and the survivorship replication —
the part that looks shared — is the part most likely to diverge. The trigger is the **second**
instance, to be written alongside rather than abstracted from; the **third** is when an
abstraction is owed. The operator's own framing: *"let's be mindful that this is a case of
something."*

---

## The record of epic #547 closed, and two of its holes left open on purpose (2026-11-21)

No concern registered, no tier moved. Epic #547 — the spatial allocator wrote its decision to
`priogrid_gid` and the event compiler re-derived the cell from coordinates and never read it — had
shipped, been verified at the delivered layer and been independently mutation-audited, and none of
that was written anywhere git keeps. Three documents now carry it: the v1.18.0 post-mortem
completed, a v1.18.1 post-mortem written, and the mutation audit committed under `reports/`.

**What the completed v1.18.0 post-mortem now says that it did not.** Its pre-registered table
records **three failures out of four measured bounds**, as failures, with no bound widened after the
fact. The one bound that passed is annotated with why that was luck: December 2021 was pre-registered
*because that is the month the old pipeline dumped everything into*, so after temporal spreading it
was the easiest month in the year to meet a ceiling in. Cell 148759 reading 1,782 there was reported
to the operator as a **64× improvement**; the worst cell-month for that cell across 2021 was 32,390,
a **3.5×** improvement. The pre-registration was off by a factor of 18 and the error was in the
choice of period, not the measurement.

**Two holes that cannot be filled and are now labelled rather than blank.** The v1.18.0 production
run's duration and peak memory were never captured, and the host's log has since been overwritten by
two later runs. They are recorded as not captured, with the reason, instead of as a marker someone
will later mistake for pending work.

**The same shape appears in the audit record.** 48 mutations were run and every survivor named, but
the two subagents' per-mutation tables — each mutation's prediction beside pytest's own summary line
— were returned into a conversation and never written to a file. Three of #555's acceptance items
are therefore met in substance and not in form, and the report says so in its own second section
rather than presenting a reconstruction as the original.

**The mechanism, which is the transferable part.** Each of these is the same failure as the register's
own recurring one: *the record of a thing and the thing are different objects, and only one of them
is maintained.* Here the work was done and the record was not written; in C-336's cluster the record
is written twice and only one copy is corrected. Both are cheap to fix on the day and expensive to
reconstruct afterwards — the per-mutation evidence from 48 mutations is simply gone.

---

## Four documents described a world that had ended, all in one evening (2026-11-21)

Not an audit. Four separate claims were made to the operator or to a peer session on the evening
of 2026-11-21, each read from the top of a document, each false by the bottom of that same document
or in the file next to it. They are recorded together because the pattern is the finding; the
individual corrections are small.

**1. "Nothing automated notices when serving fails."** Read from ADR-018's description of the gap.
ADR-051's 2026-08-03 amendment closed it: a Better Stack monitor has polled `status.html` every
three minutes with e-mail alerting since that date, verified live at the time, and C-335 was
resolved on that basis. What survives is narrower and is now **C-373** — the monitor polls the status
page, which is not the object a consumer reads, and the monitor's own existence is attested by one
sentence in this register. A deleted monitor would be silent, which is the cluster's rule turned on
the remedy that closed it.

**2. Five "editorial choices" shaping every published UCDP figure.** Relayed from C-366, C-364,
C-367 and C-356 as measurements of production. They are measurements of `production_parity`, retired
2026-11-10. Production builds `kgi_kti_activity`: `exclude_where_prec=()`,
`source_distribution_map=None`, `distribution_strategy="activity_weighted"`. A peer session measuring
the served store found **99.8% of GED v26.1 fatalities present** against the ~77% those entries
imply, and had the correction before publishing. C-367's own body had said production moved; its
summary row had not. **This file states every open concern twice and only the long form was
corrected** — the single most useful thing learned today.

C-366's trigger is the sharper version: it read *"before the production profile is switched away
from `production_parity`"*, the switch happened on 2026-11-10, and nobody checked the trigger. Marked
fired, eleven days late.

**3. C-224's re-tier.** The 4→2 move earlier the same day read the harvest line
`70 versions served (35 no longer available)` as *"we hold 35 files UCDP will not serve again"*. A
count of the store: 70 candidate files on disk, 70 served, no surplus. The 35 are 2018–2020 versions
never fetched. Re-tiered 2→3 — no backup for 9.9 GB is real and costly to recover from rate-limited
APIs, but it is recoverable, and Tier 2 claimed irreversibility that does not exist. The count took
one command and was available before the re-tier was written.

**4. C-368's "until #550 lands"**, corrected earlier the same day and recorded above.

**The mechanism, registered as C-336's fifth addendum.** This repository amends rather than
rewrites, on purpose: an ADR keeps its Decision, an entry keeps its narrative, a retired profile
stays in `profiles.py`. The convention is right — a document that quietly drops its premise stops
being a record of a decision. Its cost is that the top of the document is the part people quote and
the bottom is the part that is true. The remedy clause gains a fourth: *correct the summary row and
the entry in the same edit, or neither*; and an ADR's Decision is not a statement about today until
its amendments have been read.

Three of the four reached someone outside this session before being checked. That is the cost, not
the errors themselves.

---

## The only Tier 1 was a stale sentence (2026-11-21)

Wave 0 of the #616 sprint, and the first item deleted work rather than adding it.

C-368 — *the spatial allocator's chosen cell never reached delivered data*, 1,128,236 deaths,
26.49% of all UCDP fatality mass — had been the register's only Tier 1 entry since 2026-11-12.
The defect itself was fixed that same day by #562. The entry stayed at Tier 1 for one reason,
written in its trigger field:

> **Fired.** Fixed by #562; the guards proving it skip in CI until #550 lands.

**#550 closed on 2026-11-12**, hours after that sentence was written. C-370 carried the same
clause. Neither was updated, and for nine days the top of the severity ranking was held in
place by a pointer to an issue that had already landed.

**What the check actually found.** `tests/test_falsification_spatial_allocation_delivery.py`
has no skip of any kind — no `pytest.skip`, no `skipif`, no gated marker. Its single marker is an
`xfail(strict=True)` recording C-369's residue, and pytest reports that as XFAIL, not as a skip. Its fixtures come from
`scripts/generate_synthetic_data.py`, tracked and not ignored, so CI has what it needs. The file's own comment had said so for the whole
nine-day window, though it was written five hours after the trigger it contradicts: *"A module-level `skipif` on those files is what made
this defect invisible for four months; #550 removed it."*

**Proven by mutation rather than by reading**, because C-370 exists precisely because reasoning
about guard coverage was wrong before. And the CI claim was checked against CI rather than
inferred from the file: run 44920182095's skip list holds 59 entries and this module is not among
them — it appears in the XFAIL block instead. Setting `declared = None` in `_place_events`
re-introduces C-368's read half exactly as it was, and five of the eleven tests in the
enclosing module go red — three of them in a class
called `TestAllocationSurvivesCompilation`, which is the boundary C-370 says nothing crosses.
The mutation was reverted and the tree confirmed clean.

So C-368 is resolved, and **the register has no Tier 1 entry.**

C-370 stays at Tier 2, and a draft of this change had it moving to 3. Moving it would have graded the seam that is now covered and
ignored the mechanism that opened it: `test_cross_layer_contracts.py` still compares column
*names*, so a field present in both layers and ignored by one still passes, and ADR-045:16 still
rules end-to-end invariants out of scope — which is how ADR-045:57 came to certify this exact
boundary as having no gap. C-368 cannot recur; a second instance of the same class still can.
Both its summary-row title and its detail heading were rewritten, because "no test crossed the
boundary" is now simply false.

**The lesson is not about CI.** It is that a register entry can point at an
issue number as its reason for existing, and nothing checks that the pointer is still valid. The
entry was honest when written and false **five hours and thirteen minutes** later: the clause was
committed at 02:53:21Z and #550 closed at 08:06:54Z. That is the same mechanism as C-336,
which is about ADRs citing code that moved.

**And it is at least the third instance of a register field asserting something nobody re-derives.**
*"A named tripwire that could not fire"*, below, records C-356's trigger asserting a downstream test that could not
fire, with the same clause copied into C-364's and C-366's triggers. That entry already named the
failure mode as *"the register's own recurring one: a claim asserted once and never re-derived"*.
C-88's 2026-07-31 addendum records its own trigger firing unnoticed, and C-322's residual records
three clauses standing false for three weeks. Three instances over four months clears the register's
own bar — C-358 says "two instances make it a pattern rather than an accident" — so this is a
pattern, and a trigger is the field the register is read for.

**Filed, not left in narrative.** C-336 gains a fourth addendum — it is the entry that collects this
mechanism, and it has absorbed three copy-sites already — adding the clause *state the condition,
never the issue number*. No guard: `test_docs_citations.py` scans `docs/` only, and this file has
twice declined a register-grep gate because fourteen test modules already read it.

---

## A cache that was told to be quiet, and an archive mistaken for one (2026-11-21)

`/review-rr strategic`, the first full curation pass since 2026-08-04. It ran the morning after
v1.19.0 went into production, prompted by a healthchecks.io DOWN mail at 01:42 CET, and the
incident behind that mail supplied two of the three findings below.

**Structurally the register was clean.** Every header count was exact against an independent
recount of the 58 open rows — 1 Tier 1, 8 Tier 2, 18 Tier 3, 25 Tier 4, 6 accepted by design.
No duplicate IDs, no dangling cross-references in twelve spot-checks, no section misordering.
For a 4,617-line document carrying 371 concern IDs that is worth recording, because the
alternative hypothesis going in was that it had quietly drifted.

**C-224 moved from Tier 4 to Tier 2 on a measurement, not a judgement.** The entry had read,
since May, that *"all data is rebuildable from source APIs, but a full rebuild takes ~8-12
hours"* — which frames a backup as insurance against **time**. The 2026-11-21 harvest printed
`70 versions served (35 no longer available)`. UCDP no longer serves 35 of the candidate
versions our store holds. They are not re-fetchable at any price, and the same reasoning
reaches the annual releases, whose disagreement about which events occurred is the entire
subject of #594/#595 and is only auditable while we hold both. `data/raw/` is therefore an
archive of record, not a cache; ADR-013 made consolidation append-only precisely so superseded
vintages would survive, and a single un-snapshotted NVMe disk discards exactly what that
decision exists to keep. The tier was wrong because the premise under it was wrong, and nobody
had re-read the premise in six months.

**Two clusters were added, and the second one has one member on purpose.**

The first, *"a delivered number shaped by choices no consumer can see"*, binds C-356, C-364,
C-366, C-367, C-368 and C-369. Each was found by a different audit and fixed or accepted on its
own terms. The joint statement none of them makes: our published UCDP totals are UCDP's totals
minus a precision filter that drops 785,626 deaths, redistributed by a temporal rule that puts
37.4% of a four-year window's mass in four cell-months, rounded upward by 96 deaths that exist
in no version of the source, and placed by a spatial rule that until 2026-11-12 did not run.
Every step is defensible and every step is documented. The composition had never been written
down, and the 79 delivered features carry no `date_prec` or `where_prec`, so no consumer can
find any of it.

The second, *"fails red"*, is the mirror of the register's existing *"mechanisms that fail
green"* cluster and currently holds only #606. A check that reports failure while nothing is
wrong costs what a check that reports success while something is wrong costs — it stops being
read — plus something fails-green never costs: #606's false alarm aborted the pipeline at step
12 of 14, so `verify_consumer_contract.py` at step 13 **never ran**. A false alarm consumed the
real alarm. The fails-green cluster also had one member once, which is the reason for seeding
this one rather than waiting.

**C-372 registers an absence, which is the uncomfortable half.** Nothing in this repository
compares a published total against the source's own published total. That gap let the
annual-supersession error run four and a half months in the served store while every ADR-040
conservation invariant held, and it was closed by an external reader comparing a number we
mailed him to the number on ucdp.uu.se. A multi-expert panel was convened on 2026-11-17, produced
four options, and **none was chosen and nothing was recorded.** Option 4 was *"do nothing, and
record that as a deliberate dated decision rather than an oversight"* — the panel anticipated
exactly this outcome and the anticipation did not prevent it. #597 exists because unrecorded
decisions in this project get read as oversights; this one would have been.

**Mechanical curation.** C-70 merged into C-360, which had been asking for that decision in its
own cross-ref line since October. C-352 merged into C-355 (one defect, two faces, one consumer).
C-349 merged into C-336 (identical mechanism, different thing copied). C-97, C-354, C-357, C-38
and C-41 demoted to the tech-debt backlog on the 2026-08-04 criteria. Three triggers rewritten
that were perpetual or symptom-shaped: C-32 had *"accepted by design"* where a reopen condition
belongs, C-126 had a trigger true since the day it was written, C-180's summary row named a
symptom while its detail section already named the action. D-26 annotated: Beck's position was
that the discovery probe *"works fine"* and optimisation should wait for evidence, and the
evidence arrived pointing the other way — the probe is the only act establishing that we still
look at UCDP, and it leaves no record.

**Two tier questions were left open deliberately.** C-29 is *"no end-to-end integration test —
trigger fired, accepted at v1.0"*, and C-370 is the bill for that acceptance: 26.49% of all UCDP
fatality mass in the wrong cells for four months, across precisely the boundary C-29 declined to
test. Withdrawing an acceptance is a judgement about a past decision and belongs to the operator,
not to a curation pass. C-359 may belong at Tier 2 beside C-371 on the same mechanism. Both were
reported and neither was moved.

Net: 58 open concerns to 51, with one new entry, three merges, five demotions, one re-tier and
two clusters. The register got shorter and says more.

---

## A guard that inherited its defect's scope, and a fix that was almost decorative (2026-11-20)

**C-370, eighth instance. #602, residue #603.**

The 2026-11-19 null guard in `build_ucdp_v1()` refuses to supersede when an *annual* row has a
null `date_end`. It was written because `pc.max` skips nulls, which had turned a loud `TypeError`
into silent total data loss. Review on the promote PR to `main` found a second destructive path
for the same null value, on *non-annual* rows, by a mechanism the guard does not watch:
`pyarrow`'s `pc.or_` propagates nulls, so `or_(True, null)` is null and `Table.filter` treats null
as drop. A `keep` expression opening with "keep every row that is not annual" therefore dropped
non-annual rows whenever `date_end` was null. Both expressions in the filter now use
`pc.or_kleene`, the three-valued form. Nothing delivered changes: `date_end` has 0 nulls in
384,918 production rows.

**Two corrections to how the finding was reported, both mine to make.**

The review classified it as a wrong number in a log line. Measured against the adjacent case — a
`.9` row whose id *is* in the latest annual release, rather than the review's candidate row that a
later step discards anyway — it deletes the row: `n_events_input` fell from 2 to 1. Under the
production profile's `dot9_wins` survivorship that is the row that would have won its group. The
severity was a measurement nobody had taken, not a judgement call.

And fixing the step the review named would have changed nothing. The row survived the new
supersession step and was dropped six lines later by the pre-existing coverage step, for the
identical reason — plain `or_` over a null. Only correcting both made the fix real. **A fix whose
effect the next statement undoes is indistinguishable from no fix, and the log line the first
correction made honest would have read as proof that it worked.**

One case is left open as #603 rather than fixed: a non-annual row with a null `date_end` whose id
is in no annual release is still dropped, because its position relative to the annual coverage
boundary is genuinely unknown. Keeping it and refusing the whole filter are both defensible, they
differ in delivered behaviour, and neither has been measured against a real UCDP file.

---

## A fix that made its own failure mode destructive (2026-11-18)

**C-371 (Tier 2).**

#595 taught the UCDP viewpoint builder that the latest annual release supersedes older ones.
It had to: UCDP withdraws events between releases, our store is append-only, and 321 withdrawn
events were still in our published figures — 4,939 deaths across 24 years, found by an external
reader comparing a number we sent him to UCDP's own website.

The rule works by id. An event present in the older release and absent from the newer one is
dropped. That is correct when UCDP withdrew it, and wrong when our own harvest of the newer
release simply failed to fetch it — and the rule cannot tell the two apart, because they look
identical in the store.

**What makes this worth an entry is the inversion.** Before #595, a short harvest of the newest
annual release was masked: the previous release's rows stayed in place, the totals came out too
high, and nothing was lost. After #595, the same shortfall is amplified — every event missing
from the short harvest takes its predecessor's row with it. A detectability gap acquired a
data-loss path. C-359 recorded the detectability gap on the ACLED side and said "re-tier if a
shortfall is ever observed"; the consequence of one is now larger than when that was written.

The harvest guard is real but loose for this purpose. `ucdp_annual.py` raises only when a
shortfall exceeds **both** 1% and 1100 absolute events. That dual threshold was adopted
deliberately in April 2026 — the UCDP API counts `type_of_violence=4` events in `TotalCount`
and omits them from `Result`, a ~1000-event offset that is 40-100% of a small candidate version
and would otherwise fail every one of them. For a 416,968-row annual release the same offset is
0.26%, so the band is loose by inheritance rather than by design: a shortfall below ~4,169
events passes, and then deletes up to that many old rows.

Nothing would go red. The dropped rows are counted into `n_stale`, so `n_read == n_input +
n_stale` balances exactly — as it did throughout the four and a half months of #594. ADR-040
conservation compares pipeline input with pipeline output; this is a loss at selection.

Registered without fixing. The smallest candidate fix is to tighten the shortfall tolerance for
annual specifically, where the offset is 0.26% and a 1% band buys nothing.

**Found by `/code-review` on the pull request, before it merged.** The same review found that
the new rule's span bound was one-sided, which would delete history if a release ever started
later than its predecessor; that is #598, and the review is the reason neither shipped silently.

---

## The allocation that never arrived (2026-11-12)

**C-368 (Tier 1), C-369, C-370.**

The first production run under `kgi_kti_activity` completed successfully, and the data it
produced was wrong. The spatial allocator records which 0.5° cell an imprecisely-located
UCDP event belongs to by rewriting `priogrid_gid`. The event compiler never read that field —
it recomputed the cell from `latitude`/`longitude`, which the allocator leaves at the source
centroid, and `_required_columns` did not even load the column. Every allocated row returned
to the cell it came from.

**1,128,236 deaths across 60,105 events — 26.49% of all UCDP fatality mass.** At
`where_prec=6`, 97.3% of the mass, collapsing 6,896 chosen cells into 91.

Three things make this worth more than a bug entry.

**It is invisible to every aggregate.** 99.89% of displaced mass stays inside the same
country; `where_prec` 4 and 5 are 100% same-country *and* same-admin-1. Country-month sums,
coverage counts and conservation reconcile identically before and after. `conservation.py`
counts rows, and a row placed in the wrong cell is a placed row — so the module its own
docstring calls the "Tier 2 silent-corruption guard" is structurally blind to it. A consumer
validating totals would never see this, and for four months none did.

**The fix was written down in June and never implemented.** ADR-015:102-106, in a section
titled *"priogrid_gid vs. Computed Cell"*, says *"These can disagree (border cells, precision
issues) … Viewpoint v1 should prefer `priogrid_gid` to match production."* The fallback it
describes existed nowhere in `src/`. Meanwhile `PregriddedCompilationConfig.pgid_field`
already did exactly this for the pregridded sources, which is why V-Dem, SHDI and the two GHS
layers were never affected. ADR-024:29-38 enshrined the opposite as an invariant that *"cannot
be changed"*, and ADR-003:50-52 says such a contradiction *"must fail loudly and
immediately."* Nothing failed. The capability sat in the same package as the defect.

**The measurements were taken at the wrong layer.** `evaluate_temporal_allocation.py` and
`investigate_summary_event_concentration.py` both group by `priogrid_gid` — so did every
number in ADR-049, ADR-053 and the dossier, including the eight figures the v1.18.0 release
was verified against and passed. The allocator spec and the dossier's harness document
contain zero mentions of `priogrid_gid`, `latitude`, `longitude` or compilation: the spec
never said how the decision reaches the grid, and the harness never named the delivered layer
as the place to measure.

### Corrections made in this window, including to this register

**C-366 is confirmed, not corrected.** Its 43,933 events and 785,626 deaths were measured
exactly under the stale-version filter. Stronger than it had been.

**ADR-015:104's stated cause is refuted.** It explains the pre-existing `priogrid_gid`
disagreements as *"border cells, precision issues"*. Border adjacency means a pgid offset of 1
or 720. **Zero** of the seventy are offset by 1; the median offset is **1,460 cells**; 62 of
70 are `where_prec=6`, where the declared cell and the coordinates are independently-chosen
representatives of a whole country.

**The epic's own duration claim was overstated and is narrowed here.** "The spatial half never
affected delivered data" is true of the *allocator* and wrong about the *delivered
consequence*. `production_parity` excluded `where_prec` 4 and 6 outright, so 685,282 of the
displaced mass was **absent** from delivered data rather than misplaced in it, and
`where_prec` 5 sat at its nominal centroid in every release as `passthrough`'s declared
behaviour. The 2026-11-11 run is the first to deliver codes 4 and 6 at all — **one release,
not many.** The correction surfaced only because a consumer asked whether totals moved
separately from whether cells did. A correction can overstate as easily as the thing it
corrects.

**Two pre-registered criteria did not survive measurement.** A target of "worst delivered
cell-month under 5,000" is unreachable by correct allocation, which produces 11,732 — ADR-053's
own amendment had already recorded the mechanism, and the bound was carried into the falsifier
set anyway. And a criterion of "more than 100 cells with mass" reads 223 on the broken store,
so it could not fail; withdrawn rather than tightened. The rule both point at: **a
pre-registered criterion must be checked against the broken state to confirm it can fail**, and
a number is evidence only if it was measured where the consumer reads it.

### What the review passes found, which is the part worth re-reading

Three guards written during the fix to close this seam were themselves defective, each in the
same family as the defect:

- one was anchored to a CWD-relative path, so it passed from any directory but the repository
  root, having checked zero files
- one reported a reconciliation pass having compared nothing, when the compiled grid's
  temporal range did not overlap the viewpoint
- one asserted a maximum that an empty grid satisfies
- and the entry-point refusal was built for the temporal axis while the spatial axis — the one
  the defect was actually on — had none

All fixed. The pattern is the finding: **a guard written against a defect tends to inherit the
defect's own blind spot**, which is the case for having it attacked by someone other than its
author.

## Five ADRs amended, and two premises that did not survive checking (2026-11-12)

**C-366 confirmed; C-367 held; no new IDs.** The governance half of the delivery defect. Five
ADRs carried claims the defect falsified, and two of them contradicted each other for four
months while ADR-003 required that exact contradiction to fail loudly.

**ADR-015** had already decided this. Its §Decision said the compiler prefers the declared cell
and falls back to coordinates; its §Known Complexities said the two *"can disagree"* and that
the viewpoint *"should prefer `priogrid_gid`"*. Neither sentence existed in `src/`. The
amendment records that the decision stood unimplemented from acceptance until 2026-11-12, that
the disagreement it predicted did occur, and that the cost was 26.49% of UCDP fatality mass.
It also refutes the ADR's own stated cause: of the seventy pre-existing disagreements, **zero
are border-adjacent** and the median offset is **1,460 cells**, so *"border cells, precision
issues"* describes none of them.

**ADR-024** Invariant 2 is now conditional, and the amendment keeps its heading's warning rather
than softening it: the invariants *"cannot be changed without breaking all downstream
consumers"* was correct, this change does alter delivered values, which is why the three
consumer repositories were told before it shipped. It also records a tension it deliberately
does not resolve — Invariant 3 authorises skipping out-of-range input with only a warning,
which is the behaviour ADR-003 forbids.

**ADR-045** got the narrow doctrine amendment and a corrected gap table. Its row for spatial
binning at the Viewpoint → Compilation boundary recorded gap *"None"* — it certified as sound
the exact boundary where the mass was being misplaced. The row was not careless: the binning
rule *is* tested. It recorded the absence of a gap in the thing it measured and was read as
recording the absence of a gap. One rule follows for the table itself: a `Gap` cell saying
*"None"* claims that no property of that boundary is unverified, which is almost never true.

**ADR-049 and ADR-053** keep their decisions and lose the implied layer of their evidence. Every
per-cell figure in both describes allocated cells. ADR-049 is the sharper case, because it wrote
the diagnosis and missed the instance: *"a guard that cannot distinguish distribution from
relocation is not a guard for this ADR"* was written about a mutation inside the viewpoint while
the compiler was doing exactly that to every allocated event. **A correct diagnosis is scoped to
where its author was looking.** ADR-053's amendment records the opposite outcome on the temporal
axis and why — the compiler reads the month field *by name*, so that decision arrived. Two
stages, the same shape of decision, opposite fates, decided entirely by whether the downstream
stage reads the field or recomputes the quantity.

**Two premises checked and dropped.** The epic's own issue asked for C-366's figures to be
replaced as loosely derived and for three of six GAUL-dependent skip sites to be converted to
synthetic fixtures. Neither survived contact: C-366's numbers came from three full viewpoint
builds and #548 reproduced them exactly, and five of the six skip sites assert facts about real
geography, so pointing them at invented data would have raised the CI-run count and lowered the
evidence. Both are recorded where they were asked for rather than quietly done differently.
**An acceptance criterion written while diagnosing is a hypothesis about the work, not a
specification of it.**

## A named tripwire that could not fire, and the switch that found it (2026-11-10)

**C-356 corrected; its trigger fired and was actioned.** Planning the production profile switch
meant checking what downstream would break, and the answer the register gave was wrong.

**What C-356 claimed.** That flipping any of the three allocation defaults would move *"the artifact
digest that views-postprocessing's `test_gaul_lookup_fidelity.py` pins and that FAO is served
against"*. C-364 repeated the clause and so did C-366's trigger.

**What that test actually does.** It pins a lookup-version *string format* and checks GAUL
cell-to-country assignment against synthetic digest fixtures. A UCDP allocation change does not
touch the GAUL parquets, so it would not have fired — on either the old behaviour or the new.

**Why this is worth a changelog entry rather than a silent fix.** A named tripwire that cannot fire
is worse than no tripwire, because it is read as coverage. For two months the register asserted that
a specific downstream test stood between this repository and an unnoticed allocation change, and
anyone reasoning about the blast radius — including this session, at first — would have taken that at
face value. The failure mode is the register's own recurring one: a claim asserted once and never
re-derived (C-153, C-362, C-365).

**The gate that would have fired** is in a downstream evaluation dossier and pins the delivered
value at cell 148759 / month-id 504 as an exact number, which the switch moves from 113,395 to 240.
Not cited by path, per C-358: naming a sibling's file as the thing that breaks reads as attribution
even when the repository is public, and that precedent was set for this exact test.
views-postprocessing is not unaffected either — it carries a strict-xfail freshness gate comparing
the served grid's mtime against the GAUL parquets', which any re-assembly moves. So the shape of the
original worry was right and only its instrument was wrong.

**C-356's trigger has now fired and been actioned.** `refresh_pipeline.sh` builds under
`kgi_kti_activity` per ADR-053's 2026-11-10 amendment. The three-files hazard the trigger was written
against is partly closed by construction: the pipeline names its profile once, in a variable the
compile step reads, because the two used to be independent literals whose disagreement would have
been silent — the viewpoint would have been built under the new profile and the grid compiled from
the old one, with the digest unmoved and the content-addressed skip correctly skipping everything
downstream. A run that changed nothing would have reported success.

**C-367 is expected to retire with this switch** — `ceil_split` is no longer the production path, so
the 96 invented deaths go with it. Not struck through yet: that waits on a production build, because
the entry is about what is *delivered*, not about what the code is capable of.

---

## Two findings from one failed assertion (2026-11-10)

**C-366 and C-367 registered.** Both came out of `notebooks/summary_event_allocation.ipynb`
while testing the ADR-053 allocator (#533), and neither was found by an audit, a guard or a
review. They were found by an assertion that was written wrong.

**What happened.** The notebook's §3 was supposed to be the easy part: build the same store
under three profiles and assert the totals match. They do not match, and the gap is 785,626
deaths. Chasing why produced two separate findings pointing in opposite directions.

**C-366 — mass dropped, and the number existed nowhere.** `production_parity` sets
`exclude_where_prec=(4, 6)`, which filters out 43,933 events carrying 785,626 fatalities —
**+22.6% on production's own delivered total**, of which 36,608 events are state-based. The
filter itself is not a discovery: ADR-049:29 documents it and ADR-049:81 says in words that it
*"loses real deaths"*. What had never been written down was how many. The provenance counter
that could have answered it (`n_excluded_where_prec`) has existed since 2026-06-28 — adding it
is what resolved C-303 — and had never been read back.

**The part that is inconsistent rather than merely lossy.** The filter drops `where_prec` 4
(admin-1) and 6 (country) and keeps **5** (larger than admin-1). So the two bracketing classes
go and the one between them passes through whole to a regional centroid — and that surviving
class is exactly what produces C-356's 273,035-death cell and C-364's 113,368-death month. The
filter is not a precision threshold; it removes two imprecise classes and keeps the one that
does the visible damage.

**C-367 — mass invented, in the other direction.** The same notebook then checked that no
profile reports more deaths than UCDP ever recorded for an event. The two apportioned profiles
measure exactly zero. `production_parity` measures **74 events over the source ceiling, 96
invented deaths**, live today. The mechanism is documented in `ceil_split`'s own docstring
(*"may inflate totals"*) — `ceil(best/span)` per month, so 7 deaths over 3 months are delivered
as 9.

**The structural part of C-367, which is the reason it is worth an entry at 0.003%.** This
repository enforces count conservation at four boundaries (C-258) on exact integer equality,
and every one of them compares a stage's output to **that stage's own input**. None compares a
delivered total to the source. An allocator that inflates before the first boundary is
invisible to all of them by construction — which is how a defect that is loud in a docstring is
silent in the pipeline.

**Tiers, and why they differ by two levels for findings from the same cell of the same
notebook.** C-366 is Tier 3, consistent with C-356 and C-364: parity-faithful, configured
rather than defective, logged — but 22.6% of fatality mass absent from training inputs with no
marker in the 79 delivered features. C-367 is Tier 4 against its own shape: it *is* the Tier 1
definition (a delivered value exceeding anything the source recorded, with no error signal) at
0.003% of delivered mass, which impact-wise dominates. It also retires with the profile switch
rather than needing design, because exact apportionment makes inflation arithmetically
impossible. Not demoted to the tech-debt backlog, because it is live and it is a correctness
defect, not a maintainability one.

**What neither entry licenses.** `source_distribution_map={"annual": "date_end_only"}` remains
under a formal hold with Håvard, and the profile default remains spread across three files
(C-356). ADR-053 is the governance for the temporal half and names the 785,626-death recovery
as a consequence; it does not schedule the switch. Both entries record magnitudes so that
whoever does switch is not surprised — the switch *adds* deaths, it does not only move them,
and that is the first thing any consumer diffing totals will see.

---

## The guard expired the exemption against the wrong referent (2026-11-02)

**C-365 registered.** It is C-337's residual, and the uncomfortable part is that the guard named in
C-337's own resolution is the one that failed.

**What happened.** C-337 (closed 2026-08-21, #462) was a loose views-frames floor letting `uv.lock`
freeze at 1.0.0 for six weeks while three MINOR releases changed how MAP and HDI are computed. Its
fix raised the floor to 1.10.2 and added `tests/test_dependency_floors.py`, which flags any runtime
dependency whose lock resolution equals its declared floor. Since 1.10.2 *was* the latest release at
the time, views-frames legitimately sat on its floor, so the same PR added an `ALLOWED_AT_FLOOR`
exemption — with a written reason, and with `test_allow_list_has_not_rotted` to expire it.

The exemption's reason had two clauses: *"the floor IS the latest release"* and *"remove this entry
once views-frames publishes past 1.10.2 and the lock moves"*. Those clauses can come apart, and they
did. views-frames published 1.11.0, then 2.0.0, then 3.0.0. The first clause became false. The lock
never moved — because the exemption was the thing that stopped anything asking it to — so the second
clause never fired. Both tests reported success for ten weeks over a dependency frozen at 1.10.2.

**Why it mattered outside this repository.** Every published views-datafactory from 1.13.0 to 1.16.0
declared `views-frames>=1.10.2,<2`. views-pipeline-core 3.4.0 requires `views-frames>=3.0.0` to carry
views-frames 3.0.0's reconciliation fix, and every sparrow and condor member of views-models requires
`views-datafactory>=1.13.0`. A fresh resolve of the forecast lane therefore fell back to
pipeline-core 3.3.5 and views-frames 1.11.0 — the reconciler that silently drops a country's
fatalities when its grid is all zeros in a draw, measured at 2.9–7.3% of fatality mass on chrome_box
(views-frames#283) — with exit 0 and no warning. Remove views-datafactory from the install set and
the same resolve gives 3.4.0 and 3.0.0.

So: a correctness fix shipped three repositories upstream, every intermediate package widened its
pin, and the chain still delivered the old behaviour because one library declared a cap. No error
anywhere, in any repository, at any step.

**How it was found, which is the entry's own evidence.** Not by this repository. It arrived on
2026-11-02 as #527, a cross-repo request from two peer sessions, one of which had measured the lane's
resolution twice. The mechanism is undetectable from inside — what detected it was a different
repository noticing that its fix was not arriving. An audit here would not have found it, because
every guard here was green and every guard here was correct about what it checked.

**Fixed and unfixed.** v1.17.0 widened the cap to `<4`, moved the lock with
`uv lock --upgrade-package views-frames`, and deleted the exemption, leaving `ALLOWED_AT_FLOOR`
empty — which that file's docstring already argued is its strongest state, since
`test_no_dependency_is_pinned_at_its_floor` then runs with no exemptions at all. The **blindness is
unfixed**, and C-365 is open for that rather than for views-frames. The next exemption anyone writes
has the same property available to it.

**Why no mechanism is proposed.** Detecting "upstream moved past our cap" means querying an index at
test time: a network call in the suite, and a guard whose colour depends on something outside the
repository with no admin override on a protected branch. That is C-320's shape exactly. The
alternatives are out-of-band (a dependency-update bot, which cannot redden CI) or documentary
(requiring each exemption's reason to name what will observe it ceasing to be true — which a test
can check the presence of but not the truth of). The replacement comment in
`tests/test_dependency_floors.py` states that obligation. Registering a guard that cannot fire would
reproduce the defect being registered, so none was written, and saying so explicitly is the point.

**The transferable shape.** An exemption is a claim about the world with an expiry nobody set.
`test_allow_list_has_not_rotted` expires exemptions against the wrong referent — it watches the
thing the exemption protects, not the thing the exemption's reason depends on. Every allow-list,
skip-list and known-failures file in this repository has that shape available to it.

A dated addendum was added to C-337 rather than reopening it: its stated defect really is fixed, but
a resolution that cites a guard is only as good as that guard's referent, and nothing was checking
the referent.

---

## Two falsified premises, one of them the register's own (2026-10-26)

A `/review-rr strategic` pass, then a cross-session question from a modelling consumer, each
turned up an entry asserting something that had already been measured false. The two are the same
failure shape, and the second one was *in a register entry about the first kind of error*.

**C-153 — ACLED does report a total; we never asked for one.** The entry said *"there is no
server-reported total to verify pagination completeness"* and its 2026-10-10 addendum closed the
question with *"Had either field carried a value this entry would have closed; it did not."* #510
measured the same slice twice on 2026-10-20, identical but for one flag: without `with_total` the
envelope gives `count: None, total_count: None`; with `with_total=true` it gives `count: 5,
total_count: 2340`, `next_cursor` unchanged, and a full three-page walk reports 2340 on every page
— constant, and equal to events collected. The string `with_total` appears nowhere in this
repository.

**Why that addendum was wrong is the part worth keeping.** It re-confirmed `total_count: null` *"on
every page of an 8-page walk"* — a sound measurement, and a circular inference. It measured the
**default** envelope, and a field behind an opt-in flag cannot appear in a response that never
requested it. Five months of the entry, and ADR-027's ACLED exemption, rested on it. Tier unchanged
at 3: the severity did not move, the *cost* did — an accepted permanent limitation became a
one-parameter fix that also satisfies C-359's own stated redundancy condition.

**C-364 — and C-356 was wrong about the half it did not cover.** A downstream modelling session
asked why one cell-month was 35% of its entire scored target. Answer: cell 148759 at month-id 504
holds 113,395, of which **113,368 is a single UCDP event** spanning all of 2021 (`where_prec=5`,
`date_prec=5`). The cause is `profiles.py:103` — `source_distribution_map={"annual":
"date_end_only"}` — so a UCDP annual event's whole span is booked to its `date_end` month and the
`even_split` default is never reached for that source.

C-356 states the opposite: *"The repository already does the temporal version of the right thing…
one axis of the same imprecision is corrected and the other is not."* **Neither axis is corrected in
production.** That claim stood for four months inside the entry whose own cluster is *mechanisms
that fail green*, and the `121,915` peak-month figure it quotes — repeated in the June report and
everywhere since — comes from the `even_split`/gold path that production does not take. The number
everyone cites was produced by a strategy the pipeline does not run. C-356 now carries a dated
correction; C-364 carries the mechanism.

**Who found what — corrected 2026-10-26, same day, after the session I credited disowned it.**
My first write-up attributed the analysis to the modelling session that raised it with me. That
session checked its own repository, found none of the figures there, and corrected me: the flag is
**O-12 of a delivery-note joint review, raised by that review's *opponent* seat**, and the modelling
session's own seat does not mention the cell at all. It asked for the credit to be moved on the
grounds that a register entry crediting the wrong session is a provenance defect of exactly the
class C-364 records — which is right, and is the better argument than the courtesy one. Verified
against the review document before changing it.

The split, stated properly, because I had it wrong in **both** directions:

| Contribution | Whose |
|---|---|
| Noticing the cell was undischarged in a delivered denominator (O-12) | the joint review's opponent seat |
| The 113,368 + 27 = 113,395 decomposition, event by event | this session, from `data/viewpoint/production_parity.parquet` |
| The `date_end_only` mechanism at `profiles.py:103` | this session |
| The four-cell-month set and the 37.4%-of-mass figure | this session |
| The temporal vs spatial-only cut | this session — the modelling session said plainly it was *"not a distinction I would have drawn"*, and I wrote it up as theirs anyway |
| "Belongs in a placement diagnostic rather than being excluded" | the modelling session, in response |
| The modelling-consequence paragraph | relayed from the opponent seat |
| Live-pull verification of the 26 cell-months | downstream, relayed |
| The window edge — UCDP 463137, 121,848, month-id 512–514, *larger* than the artifact already there | this session, found while answering; it became C-364's trigger |

**The useful lesson is not the bookkeeping.** I credited a peer generously on the strength of its
own relayed message, and the generosity was itself the error: it moved work to a session that had
not done it, and it moved one item away from the session that had — mine — while that session was
on record telling me so. Taking a peer's framing at face value produced a wrong provenance record
inside an entry about wrong provenance records. Both corrections are one-way checkable against
primary documents, and both were checked only after being challenged.

**The asymmetry that makes the temporal half the worse one.** ADR-049 shipped a spatial strategy and
it is merely off, so the spatial defect is in principle reversible. The temporal defect destroys
information — twelve months collapsed into one with no record of which — and nothing downstream
recovers it. The half nobody had written down is the half that cannot be undone.

**Not fixed, deliberately.** `source_distribution_map={"annual": "date_end_only"}` is under a formal
hold with Håvard. C-364 records the defect and says explicitly that it does not license the change;
the peer session was told the same and did not propose one.

**Mechanical curation from the same review.** Nine strike-throughs: C-147, C-155, C-116, C-117,
C-300 and C-46 in the Work Packages table and C-337 in the causal-cluster table had all been
resolved or demoted between 2026-07-15 and 2026-08-21 while still reading as open where they were
grouped; D-41 and D-42 read "Resolved" without strike-through. Three work packages are now fully
struck and marked empty. **C-337 going stale inside the cluster table is that cluster's own
mechanism** — the section already admits its counts went stale twice and went qualitative on
purpose, and the rows then did it too.

**Guard checked, not assumed.** The header count was sabotaged 51 → 52 and
`test_register_header_count` went red, independently counting 51 open rows against the header's 51.
54 register-touching tests green, one pre-existing documented xfail.

**What was reviewed and deliberately not changed.** C-343 was *not* demoted 2 → 3 despite its first
clean deploy — one correct execution is not evidence against five recurrences in eight days.
C-355 and C-359 were examined for promotion to Tier 2 and left alone; both already carry explicit
"Tier 3, not 2" paragraphs whose reasoning holds, and re-litigating an adjudicated call is noise.
Tier 1 was checked deliberately and is correctly empty. Still outstanding and *not* applied, because
the review skill treats them as recommend-only: four trigger rewrites (C-180, C-224, C-154, C-126),
the C-70/C-360 merge answer, moving C-154 into the fail-green cluster, a proposed
*"a premise nobody re-derived"* cluster (C-153, C-356, C-362, C-336, C-349, C-343 — now six members,
having gained one during this very pass), two new work packages, marking C-88 `[DEFER — EXTERNAL]`,
and C-357's demotion.

**One blind spot recorded, not registered.** Disk capacity. `assemble_grid.py:628-629,744-747`
writes `grid.npy.tmp` then renames, so both grids exist at once; at 0.4727 GB/feature a ~120-feature
grid needs ~56.7 GB free against ~58 GB measured on 2026-10-22. The next source may not fit on disk
at all, independent of time, and nothing in the register covers it — C-224 is backup/DR, not
transient doubling. Needs a fresh measurement before it becomes an entry.

---

## C-361, C-362, C-363 — a spike that answered half of #501, and the premise it had to fix before it could ask (2026-10-25)

From #516, the measurement spike in epic #518. Three entries registered, two findings
deliberately **not** registered, and one count of this project's own corrected.

**What #516 was for, and what it found instead.** Its hypothesis was that *crossing the RAM
boundary* inverts `scan`'s share of the export (10.1% on synthetic data, 47.5% in production).
That hypothesis is now **refuted as a mechanism**, not by argument but because a better one was
measured: `scan` costs what it costs because the feature axis is the contiguous one, so
`grid[:, :, :, i]` uses **1.27% of every page it faults in** and the loop faults the whole
37.355 GB file 79 times. **2.951 TB** moved per export. `utime/wall = 0.0198`. The answer to
*"will 64 GB fix this"* is **no** — it buys ~1.4h of a 7.4h pipeline, recurring, expiring as the
grid grows by one feature, and is beaten about 20× by a change that costs nothing. **C-361.**

**The instrument is the part worth keeping.** Amplification was measured from `/proc/self/io`
`read_bytes` — bytes the process actually fetched from the block device — rather than inferred
from elapsed time. The pre-analysis plan says why in one line that should outlive the spike:
*"a model built to match one number will match it."* Four refutation criteria were written down
**before any timing ran**, including R4, a validity check, *"because a plan that can only fail in
the interesting direction is not a plan."* R4 landed at **1.028×**, which is what makes this an
account of the phase and not one candidate explanation of it.

**Two corrections the spike owed, both recorded rather than quietly fixed.**

1. **A wrong number reached the operator mid-run.** On F=1/F=2 data alone, `utime + stime` was
   attributed entirely to irreducible CPU — ~3,339s — capping the RAM win at ~85 min. The F=8
   split showed `utime/wall = 0.0198`: the irreducible part is **171.5s**, not 3,339s. Wrong in
   the direction that *understated* what was recoverable. The gap had been named in the plan
   beforehand as a known instrument weakness, which is why it got closed on resume rather than
   shipped.
2. **Peak RSS was predicted at ~473 MB and measured at 15.1 GB.** Mapped file pages count toward
   RSS — reclaimable page cache, not an allocation, so there was never an OOM path. But the plan
   had used the small number as a *safety* argument, and that argument was wrong. It surfaced only
   because the plan said to **record** RSS rather than assert it.

**C-362 is the entry the spike could not have run without.** The epic wrote S5's hypothesis
against *4 vCPU / 8 GB*, which is what 11 documents in this repo still say. The box is **8 vCPU /
16 GB RAM / 16 GB swap** and has been since a rescale on **2026-05-28 that nobody wrote down**.
The overcommit under test was not 4.7× but **1.17×**. Had the spike not been re-premised first, it
would have answered a spending question from a premise off by a factor of four. What makes this
registrable rather than a documentation chore: **ADR-030:82 and ADR-035:140 both reason from the
8 GB figure in writing.** Neither conclusion is shown wrong — a 37.3 GB grid exceeds 32 GB
addressable either way — but neither premise is true, and the difference matters when the next
decision cites them.

**The confound that will be re-derived by anyone who skips the entry.** June's 43 features at
~14 min against October's 79 at 2h20m looks like a hardware story. It is not one: the June laptop
had 32 GB + 2 GB swap = **34 GB against the server's 32 GB, within 6%**, while the feature count
nearly doubled. Two variables, one delta. E2 — a feature-count sweep at fixed hardware — was
pre-registered and is the only experiment that separates them, and it is recorded **superseded**
rather than pending, because its purpose was sizing a purchase C-361 says not to make. It becomes
necessary again the moment the RAM option is revived, and not before.

**A count of ours, corrected.** `findings.md` §4.4 reported *13 occurrences across 11 files* of
the stale hardware spec. One of those is `technical_risk_register.md:1571` — C-173's **original**
text, sitting beneath its dated 2026-05-28 update, which records the rescale correctly. That is
this register's own convention for records, not a stale copy. The actionable set is smaller than
the grep, and the remainder splits the way C-343 established: live guides edited, dated records
amended.

**C-363 was sharpened on the way past.** The #518 follow-up list carried it as
*"`pipeline_duration.json` not written on failure"*. Reading `refresh_pipeline.sh:336-341` makes
it worse than that: the write sits on the success path, after the failure sentinel is cleared, so
a failed run leaves the **previous success** standing as the newest answer. Absence would be
informative; a stale file that two guides point an operator at is not. The 21 October abort is the
worked example — that morning's duration file described September.

**What was deliberately not registered, and why.**

| Finding | Disposition |
|---|---|
| `write` is **8,558.9s, 48.2% of the export**, larger than `scan`, wholly unexplained | **Not registered.** An unexplained duration yields no trigger that passes the quality gate — the entry would say only "we do not know". It is the largest open question about the export and lives in `findings.md` §5 item 3, where it belongs until a hypothesis exists to test. Needs an issue, not a row. |
| No pipeline-wide retry budget | **Already C-360**, registered 2026-10-21 as the named residual of #511. |
| Three call paths bypass `request_with_retry` (`priogrid_static.py:76,125`, `land_mask.py:51`) | **Already recorded** inside C-332's narrative. A note in the right entry beats a fourth row. |

**The shape worth noticing.** C-362 is C-343's mechanism running in the other direction. C-343's
lesson was *a consolidation must verify what it promotes*; this one is *a figure duplicated into
eleven documents is derived from none of them*, and the two ADRs that reasoned from it are the
cost. Both entries stay Tier 4, and both are really instances of #402 — one fact, one home.

**Scope.** No optimisation was implemented, per the spike's own terms and
`post_mortems/2026-10-20_release_v1150.md:339-341`. The single-pass projection in C-361 is the
argument for opening `findings.md` §5 item 4, not licence to act inside a spike.

---

## C-332 corrected on three points, and a stale "still open" line that repeated C-72's mistake (2026-10-21)

From #513, the ACLED failed-fetch ledger entry. No new concern ID: the finding belonged
inside an open entry, which is what the deduplication rule asks for.

**What fired.** C-332's trigger is *"any change to `backends_zarr.py` or
`datafactory_http/retry.py`"*, with a remedy list that included **"export it"** — make the
single hard-won redactor reachable. #513 needed exactly that, because an ACLED fetch failure
now writes an exception message into a world-readable provenance ledger. So the trigger fired
in the ordinary, intended way: a change arrived and the note was waiting for it. That is what
a good trigger looks like, and it is worth recording one working as designed, because the
entry immediately above this one is about a trigger that did not.

**The export does not cover both consumers, and the trigger assumed it would.**
`datafactory_http.redact_url` now exists and `datafactory_harvester` uses it. It cannot help
`datafactory_query`, which `tests/test_import_enforcement.py` forbids from importing
`datafactory_http` at all — so gap 2's remedy is the *local* `_safe_url` in
`backends_zarr.py:45`, with a docstring explaining that it is the second occurrence and that
widening the allow-list would cost more than nine duplicated lines. One remedy phrase, two
consumers, two different right answers. The dependency rules decide it, not taste.

**The correction that matters: "Still open: gap 1 (userinfo)" was false.** Verified against
the project interpreter before writing it down —
`https://user:PASSWORD@host/p?token=SECRET` → `https://***:***@host/p?token=***`, and the
no-query form masks too. The fix and its three tests are in the repository and have been for
some time. The "Still open" line was written on 2026-07-31 and never revisited when the fix
landed.

**That is the same failure as C-72**, which sat for seven months carrying the words *"not
observed to date"* while the ACLED cursor migration quietly made its trigger far more
reachable. Both are the register describing a past state in the present tense. The two cases
differ in which direction the error points — C-72 understated a risk, this overstated one —
and the second direction is the more corrosive of the two, because an entry that lists
already-fixed gaps teaches the reader that the "still open" lists are not to be trusted, and
then the one that *is* still open gets skimmed as well. A register is only worth reading if
its claims are falsifiable, so **gaps 2, 3, 4 and the `;`-separator variant are explicitly
not re-audited here and not claimed either way.** Fixing one line by asserting four more
would be the same mistake with a different signature.

**The addition: a fifth sibling in the same family.**
`src/datafactory_harvester/harvest_runner.py:58` is `print(f"FAIL: {e}")`, on the failure path
of all **nine** harvest scripts (counted, not estimated), and the caller tees stdout into
`logs/refresh.log` — the precise sink of the C-322 leak. Not a live leak today: every
source's HTTP goes through `request_with_retry`, which returns messages already redacted. It
is listed because the safety is the *caller's* property rather than the sink's, and the next
error path that raises without touching the HTTP layer — a parser quoting a URL, a
credentialed path inside an `OSError` — arrives at that `print` unmasked.

**Deliberately not fixed, and the reason is the interesting part.** One line in a shared
module on nine scripts' failure path is a permanent guard in a shared file, which is the
thing this project's own remedy preference warns about: another repository's config validator
grew 303 → 1,167 lines and 17 → 111 guards exactly this way, one reasonable addition at a
time. A bug fix for one source is the wrong vehicle. The ACLED call site #513 does own
(`scripts/harvest_acled.py`) redacts, which is the bounded version of the same correction —
and the asymmetry is now written down rather than looking like an oversight.

**One self-correction while writing this.** The entry first cited the `print` at
`harvest_runner.py:57`. It is at `:58`; `:57` is the `elapsed` assignment. Caught by reading
the file instead of the note — the same "real number, wrong input" pattern already recorded
twice in this log, which is now its third appearance and the reason the citation was checked
at all.

## C-72 resolved and C-360 registered — a deferral whose trigger fired, and the fix that created it (2026-10-21)

C-72 was registered on **2026-04-26** at Tier 4, deferred, with the trigger *"if UCDP or ACLED starts
returning 429s during multi-page harvest **(not observed to date)**"*. On **2026-10-21 at 00:07 UTC**
the monthly cron aborted at step 1/14 when ACLED returned 429 at roughly request 71 of a cursor walk.
The trigger fired, and the entry was resolved the same day in #511.

**The part worth recording is the lineage.** C-72 was *created by another entry's fix.* ~~C-83~~
("Retry retries on 4xx client errors", resolved May 2026) narrowed `request_with_retry` to fail fast
on all 4xx — and swept up 429, the one 4xx whose meaning is *retry later*. C-83's own resolution note
says so explicitly: *"C-72 (429 specifically) remains — `Retry-After` header parsing not yet
implemented."* So the residual was recorded honestly at the time, assigned Tier 4, and then sat for
**seven months** until production found it. The register did its job; the tier did not.

**What the deferral got right, and what it got wrong.** The trigger was specific, foreseeable and
correctly located — the entry named `retry.py` and `acled.py:fetch_paginated()` on day one, which is
why diagnosis took an hour rather than a day. What it got wrong was the parenthetical. *"Not observed
to date"* is a statement about the past that reads, on every subsequent review, as a statement about
likelihood. It was true in April and still written in October, by which point ACLED had been migrated
to cursor pagination and was issuing ~71 sequential requests per harvest — a change that made the
unobserved condition substantially more likely, and which nothing connected back to this entry.

**The methodological note.** A deferred entry's trigger should be re-read when the *system* changes,
not only when the trigger appears to fire. The ACLED cursor migration (#487, C-153, C-359) was
reviewed carefully against the register — that review is the reason C-153 and ADR-027 were amended
rather than left silently false — and it still did not revisit C-72, whose trigger that very
migration made more reachable.

**A published ADR had to be narrowed.** ADR-027 said *"The HTTP retry layer should continue to fail
fast on 4xx"*. It was amended, not reversed: its justification is *"the pagination context is what
makes the retry safe"*, written about **ambiguous** statuses — UCDP signals a rate limit as 400,
which could equally be a malformed request, so only the pagination layer can safely retry it. 429 is
never ambiguous, so the premise does not transfer. UCDP's 400 handling stays where it is.

**C-360 is the named residual, registered on resolution rather than found later.** #511 bounds the
wait *per request* (≤100s, two attempts) and deliberately adds **no pipeline-wide budget**, because
the out-of-band healthchecks grace window already bounds a stalled run (ADR-051's preferred
instrument) and a second in-code budget would be a permanent guard on every source's path. Writing
the gap down at the moment of the fix is the alternative to discovering it as a surprise.

**Two things the fix leaves unproven, recorded because they are load-bearing.** ACLED's rate-limit
window is unmeasured — the 30s base is borrowed from UCDP's observed ~1 minute — and it is unknown
whether ACLED sends `Retry-After` at all, because the branch being replaced logged only the status
code. "Measure before fixing" was unavailable, so the fix *installs* the measurement: the new WARNING
logs the header value or `absent`.

**One implementation note worth keeping, because it is a guard that could not have fired.** The
header lookup was first written as `isinstance(headers, dict)`. Every real `requests` response
carries a `CaseInsensitiveDict`, which subclasses `MutableMapping` and is **not** a `dict` — so that
check would have been `False` in production, making the entire `Retry-After` path dead code, while
every unit test passed on a plain dict. Caught by probing the type rather than assuming it, and
pinned by `test_retry_after_is_read_from_a_case_insensitive_dict`. Same family as C-345 and the
sabotage-the-guard rule: a guard nobody has watched fail is not yet a guard.

---

## C-359, and C-153 amended — a migration deleted the detection signal another entry named (2026-10-10)

ACLED removed offset (`&page=N`) pagination on 27 October 2026. The replacement is small: one loop,
`fetch_paginated()` in `acled.py`. What made it worth more care than its size suggests is that it
**deletes a termination condition and installs a different one**, and a termination bug in a
harvester does not crash — it returns fewer events and records them as a success.

**C-153 was the entry that noticed first, by accident.** It has been open since May 2026 saying the
ACLED envelope reports `count: null, total_count: null`, so there is no server total to verify a
harvest against, and that *"the harvester terminates on empty/short pages (correct behavior for
complete pagination)"* — with ADR-027 documenting the short-page heuristic as **the only available
detection signal.**

That sentence is what the migration deletes. Reading the register before touching the code is what
turned two silent falsehoods into two amendments instead: C-153's narrative and ADR-027's
Implementation Notes both now describe a mechanism that no longer exists in the code.

**The migration improves C-153's risk and the entry stays open anyway**, which is the distinction
worth recording. `next_cursor` is a *server-declared* continuation token where the short-page rule
was a *client-side inference* — the series boundary is now stated by ACLED rather than guessed by
us. But C-153 is not about how the walk terminates; it is about there being no total to check the
result against. The live probe re-confirmed `count` and `total_count` as null on every page of an
8-page cursor walk, so the rule in ADR-027 still cannot be applied to ACLED and the entry does not
close. **Had either field carried a value it would have closed outright.** Predicting them null and
checking anyway is why that is now known rather than assumed.

**C-359 is what the planning turned up on the way past.** Asking "what would actually detect a
botched migration?" produced the answer *nothing would*: `_fetch_single_year()` writes `n_events`
into the ingestion ledger every run and **nothing reads it back** — `last_digest_for_version()`
takes only `version`, `outcome` and `content_digest`. `compare_snapshots()` computes `n_removed` and
discards it. A *zero*-event year fails loud; any non-zero shortfall is recorded as
`outcome: "success"` with a new short digest, and on the next run `_year_is_cached()` finds the
short snapshot digest-consistent with the short ledger entry. The truncation becomes the cached
truth.

ADR-027 exists because this already happened to UCDP — `page_size=50000` returned 335,918 of 384,918
events and the harvest reported success. The residue is still a **manual** check: the operations
runbook records the expected ACLED count as a number a human is supposed to read off stdout.

**It was deliberately not fixed in the same change, and the narrowing was written down rather than
left implicit.** A fix touches shared provenance code every source reads, and moving a harvest's
failure behaviour in the same release that moves its pagination would confound the two. So #487 owns
one sentence — *the pagination loop cannot silently truncate* — and #488 owns the real problem.
Tier 3 rather than 2 because it is a detectability gap that needs a truncation to happen first, and
the most likely trigger now has its termination logic pinned by eight mutation-tested cases.

**What the measurement cost, and what it bought.** Parity had to be proven before the 27th, because
after it half the comparison stops existing: 7,609 events, 8 requests each way, identical on four
oracles. The detection drill that gates it was itself verified by sabotage — forcing
`"parity": True` and separately making the two walks identical, both caught. H4 came back
**negative**: no page arrived short while the cursor was live, so the deleted break would have
agreed on this slice. That is in `findings.md` as a negative result rather than omitted, because the
deletion is structurally right but **not vindicated** by this measurement, and the honest basis for
believing it is mutant M1 being caught rather than H4 being positive.

---

## C-353 re-tiered 3 -> 2 — the escalation condition had already fired when the entry was written (2026-09-08)

C-353 set its own promotion rule: *"it rises to Tier 2 the moment a consumer aggregates on `gaul1` or
`gaul2`."* It then argued Tier 3 from *"nothing that consumes the affected fields today produces a
wrong number from them: the conflict aggregations run on `gaul0`."*

Both sentences were in the same entry. The first was already true when the second was written.

views-faoapi serves `/gaul2/data/{historical,forecast}/subset` and
`/gaul2/analysis/{historical,forecast}/hdi-map`, and lists `gaul2` as a first-class aggregation level
beside country/gaul0/gaul1. **Eight of the nine wrong labels are at exactly that level.** A partner
query against an affected unit returns a total built from the wrong cell membership, with no error
signal.

**How the mistake was made.** The tier was argued from what *this* repository's aggregation does —
`grid_to_country_month` groups by `gaul0` — and generalised to "no consumer aggregates below
country". The consumer is a different repository, it was on this machine, and one `grep` would have
settled it. That is the same failure mode as C-352, where a claim about views-postprocessing's
semantics was made from this repo's code and caught in review before it reached a partner.

**It was not caught here.** The fao02 session preparing FAO Pre-Release Note 07 found it while
reconciling Topic G's figures, pushed back on the framing rather than accepting it, and had already
corrected the note — which had inherited the false claim from this entry. Register entries propagate;
a wrong one propagates too.

**Also settled in the same exchange:** Topic G's border-cell counts did not reconcile (3,581 + 9 =
3,590, against a comment saying 3,591). Neither figure was wrong. **3,591 is border cells over the
whole grid above 55 degrees; 3,581 is border cells among the delivered `land_gaul` subset**, and both
are recorded in `projection_sensitivity.json`. The note was mixing populations — as was its 96.4%
caption, which is the whole-grid complement (97,209/100,800); the delivered figure is 80.7%. Nine
flips, all delivered, eight at `gaul2` only, one also at `gaul1`, none at `gaul0` — confirmed against
the JSON.

---

## C-355 — metadata computed every run and thrown away one step before anyone could read it (2026-08-24)

Two consumers filed the same complaint a month apart. views-pipeline-core (#420) filed it as an
unowned decision: ADR-047 line 68 said *"a future ADR may revisit this"* and nobody ever did. CRAF'd
(#476) filed it as a delivered defect with a measurement — a complete, zero-filled month for a month
nobody had reported, indistinguishable from a month with genuinely no fatalities, shipped to a
partner as `0.0` for 2,432 units.

**The fix turned out to be a filter.** `assemble_grid.py` already computes where each source's real
observation stops and writes all five values into `provenance.json` every run. `export_zarr.py`
mirrored provenance into the store using `k.startswith("first_valid_")`. None of the five matched.
The work was done and discarded one step before a consumer could see it, every month, for as long as
the mirror has existed.

So a consumer could see when ACLED *starts* and not when it *stops* — and the whole ambiguity that
#476 hit lives at the stopping end.

**ADR-014 §5 had already decided this, one layer down.** It permits interpolating between a source's
own observations on condition that *"interpolated values must be distinguishable from source-observed
values in provenance."* Assembly's zero-fill is manufactured values under another name. The principle
was settled; it had simply never been carried up to assembly.

**What the investigation would not let us leave alone.** The boundary is *inferred* — a month counts
as observed if its slice sums above zero. That is the exact inference #420 says a consumer must never
make, performed by the producer and published as fact. And it is wrong right now: the store exported
2026-08-21 declares `last_valid_month_id = 560`, the month the export ran in. A partially-reported
month reads as complete.

Registered as **C-355** rather than fixed in the same change, because fixing it moves the value of a
number three repositories read, in the same release that makes five sibling values appear for the
first time. The first consumer to notice would not know which had happened.

**And the extrapolation question, asked by the operator, answered by the code.** Does the repo ever
extrapolate outside a source's temporal support? It already does — both strategies in
`datafactory_viewpoint/temporal.py` hold the last epoch's value indefinitely, and emit zero before
the first. No ADR said so. `linear` is linear *inside* the support and constant-hold outside it.
ADR-052 names it, declines to extend it, and sets seven criteria for any future case — of which the
load-bearing one is *back-tested error, published: if the error cannot be measured, the value cannot
ship*.

The same question surfaced something we were already doing to a partner: GHS-POP's 2025 and 2030
epochs are **UN WPP projections**, our own source doc says so, and they are delivered identically to
census-derived epochs. A population value for 2026 is somebody else's forecast wearing the provenance
of a measurement.

---

## C-323 RESOLVED — identify before you destroy, and the entry's own date was wrong (2026-08-23)

`~/team_passwords.txt` — five colleagues' data-server passwords in cleartext, mode 600, sitting in
the operator's home since the 31 July provisioning. Trigger: *"before the next server snapshot or
any new shell account, confirm the file was distributed and deleted."* Neither of those events
happened; it was closed three weeks later because someone went looking.

**Identified before deletion, not after.** `wc -l` and a name-only `grep` confirmed 5 lines and all
five logins — **no password value was printed** into a terminal, a transcript or a log. ~~C-339~~
destroyed `refresh.log` on this same server three weeks earlier by running a command against a path
nobody had checked; the cost of confirming first is one round trip.

**That check found the entry's own date was wrong.** C-323 said the file was generated by
provisioning on 2026-07-31. Its mtime was **Jul 29 02:19**, and an mtime cannot precede the last
write — so the passwords were generated on the 29th and only the Caddyfile lines landed on the 31st.
Two days, and it matters only because a register with approximate dates cannot be used to
reconstruct a sequence, which is one of the things this one is for.

**What made the decision easy was realising the file had no recovery value.** The operator's
hesitation was reasonable — the recipients would probably lose the passwords. But a lost password is
reissued (`caddy hash-password`, replace the line, reload), and that costs the same whether or not
the file exists. Its only capability was *re-reading a live credential*, which is exactly what the
entry objected to. Keeping it would have bought nothing and preserved the whole risk.

---

## C-354 — the fix you can afford is not always the fix you would choose (2026-08-22)

#388 item 7: a custom credential header (`x-ucdp-access-token`) survives a cross-host redirect,
because `requests` strips only the literal `Authorization`. The canonical remedy is a
`requests.Session` overriding `rebuild_auth` — the hook the library provides for precisely this.

It was unaffordable. **Nine test modules patch `datafactory_http.retry.requests.request` directly,
63 sites, five asserting the exact kwarg set.** `Session().request` is not `requests.request`, so
the good fix breaks every one of them.

What shipped is narrower and, on its own merits, better: refuse redirects only for requests carrying
a header from a named set, and fail loudly on a 3xx rather than following it or silently dropping
the header. It preserves redirects for the eleven sources that share the function — GHSL and GAUL
downloads are exactly the kind that move to a CDN.

**Two things are worth admitting rather than smoothing over.** `Authorization` is excluded from the
sensitive set for a correct reason (requests already strips it) *and* a convenient one (it is the
header those five exact-kwarg assertions pass). And the guard tests `status_code` rather than
`resp.is_redirect` because a bare `MagicMock` has a truthy `is_redirect` — test-shape has leaked
into a production branch condition, with a comment in the source saying so.

**The audit's item 6 was also understated.** It said `_redact_url` "does not handle userinfo". True,
but the larger half was the outer filter `_redact_one(part) if "?" in part else part` — a
credential-bearing URL with no query string never reached the redactor at all. Demonstrated before
fixing:

```
https://alice:s3cret@data.test/grid.zarr  ->  unchanged
```

**And a site the audit missed entirely.** `datafactory_query/defaults.py` added the netrc basic-auth
credential with `req.add_header`; urllib copies every header but `content-length`/`content-type`
onto a redirected request. Read from the CPython source rather than assumed. One word fixes it —
`add_unredirected_header` — and that credential is the shared one every consumer holds, so it was
the more valuable of the two.

---

## C-353 — a plausible argument, measured for the first time, and it is 99.75% right (2026-08-21)

`generate_area_majority_gaul.py` ranks candidate GAUL polygons by `cell.intersection(poly).area`
in raw EPSG:4326 — **square degrees, not area**. #387 raised this on 2026-07-31 from the
views-postprocessing seat and it sat for three weeks without a C-number, because the register had
no entry to attach it to. That is the tracking failure the issue itself documents: their register
said "resolved-relocated to views-datafactory" without an issue number.

**The defence was never nonsense.** Within one 0.5° cell every candidate sits in the same latitude
band, `cos(lat)` scales them near-equally, and the ranking survives. Measured exhaustively above
55°N, it survives for **3,582 of 3,591 border cells**. Nine flip. The argument was right about the
mechanism and wrong about "always" — which is the only thing a measurement could have told us and
no amount of re-reading the code would have.

**What kept the null result honest.** The script refuses to report anything until a synthetic cell
whose two rankings disagree *by construction* is detected. Without that drill, "zero flips" and "a
script that computes the same ranking twice" are indistinguishable outputs. The drill's first
fixture was itself wrong — the southern candidate won both rankings — and would have passed while
proving nothing.

**Registered, deliberately not fixed.** Nine wrong `gaul2` labels are already delivered to FAO and
served live. The one-line fix moves the artifact digest, trips views-postprocessing's
`test_gaul_lookup_fidelity.py`, and changes data a partner is serving — while step 4 of *their*
correction procedure, who tells FAO and on what notice, is still unwritten. The pre-analysis plan
committed to stopping here **before** the measurement ran, which is what separates this from
rationalising an inconvenient number.

---

## C-341 RESOLVED by deleting the gate, and C-346 — four more that cannot fail (2026-08-11)

Epic #421 Story 4 (#425), which also closes #363. The instruction was "delete F1". It turned out
not to be one deletion.

**The gate could not fail, and that was structural rather than accidental.** `TestF1VersionBumped`
asserted *"the current version is not already tagged"*. Version here is bumped only at release time,
so from the moment a release lands until the next bump the version **is** a tag that exists — the
entire inter-release period. Measured in both states rather than argued:

| state | result | suite exit |
|---|---|---|
| version tagged (steady state) | XFAIL | 0 |
| version untagged (just bumped) | XPASS | 0 |

Green either way. It asked *"have you bumped yet?"*, which repo state cannot answer, because *"about
to release"* is not knowable from the repo — only from the tag that triggers a release.

**So it was deleted rather than given a runner**, and replaced by the two halves that *are*
answerable: `TestVersionMatchesItsTag` (if HEAD is on a tag, the version must equal it) and an
**unskippable** guard in `publish_package.yml` comparing `github.ref_name` to the version before the
build. The new test was drilled to a genuine failure in an isolated worktree checked out at
v1.11.0 — `rc=1`, naming both values. Its predecessor could not fail in any state.

**Grepping for the thing being deleted found four more.** `test_version_not_already_tagged` also
lives in three other deploy suites, using a *conditional* `xfail` that reads as more rigorous and is
worse: it runs only when the version is untagged, then asserts the version is untagged — asserting
the condition that selected it. Registered as **C-346**, Tier 4, and deliberately left in place:
removing four classes across unrelated suites plus the meta-test that *enforces* the marker is its
own change, and the replacement now exists.

**Two drills of my own were wrong before they were right, both the same way.** A `git checkout
v1.11.0` was silently refused because of uncommitted changes, so the "want FAIL" case ran with HEAD
not on a tag, skipped, and returned `rc=0` — which I would have recorded as a result. Redone in a
worktree, with the setup verified (`HEAD tag=v1.11.0`) before the assertion ran. Then the same again:
pytest was invoked from the main repo while the test shells out to `git describe` in the *current
directory*, so it still answered about the wrong tree. Fourth and fifth instances this week of a
drill whose setup did not happen while the exit code looked fine — the C-345 family.

**The replacement had a fails-green of its own, caught by review not by me.** `_head_tag()` used
`git describe --tags --exact-match HEAD`, which returns **exactly one** tag — the lexicographically
smallest — and a commit can carry several. Reproduced: tag one commit `v1.11.0` and `checkpoint`,
and `describe` answers `checkpoint`, regardless of creation order or tag type. The release tag is
then invisible, the test skips, and **it skips precisely when a real mismatch is sitting on that
commit**. Switched to `git tag --points-at`, which lists all of them, and drilled the multi-tag case
that had no drill before: mismatch with a stray non-`v` tag present now fails `rc=1`.

Worth noting where it was *not* a problem: the `publish_package.yml` guard compares
`github.ref_name` directly and never shells out to `git describe`, so the unskippable half was
immune. The two halves failing differently is the argument for having both.

**And the publish guard had a real bug the drill caught.** It read the version with bare `python3 -c
"import tomllib"`. `tomllib` needs ≥ 3.11; local `python3` is 3.10, and the runner's is whatever the
image ships. Pinned to `uv run --no-project --python 3.12`, matching the guard beside it. That one
would have surfaced at a release — the single worst moment, against an immutable tag.

---

## C-342 RESOLVED, C-341 NARROWED — the gates run somewhere, and the one that still does not is named (2026-08-11)

Epic #421 Story 3 (#424). The story shipped smaller than its issue described, and the reason is the
interesting part.

**The issue's own table was wrong, and measuring it is what showed that.** #424 claimed four gates
would start running once the workflow got a step and a token. Simulating a runner checkout first:

- `actions/checkout` leaves exactly **one** local branch, so the gates' bare
  `git merge-base --is-ancestor main development` exits **128** and they skip themselves — *even at
  `fetch-depth: 0`*, which the workflow already had. Two `git branch -f` lines fix it, and without
  them the step would have run, passed, and asserted nothing.
- The local-clone branch gate would have **passed trivially** on a runner rather than skipped. That
  is worse than skipping: it reports coverage it does not have. It now skips with a reason.
- `TestF1VersionBumped` is `xfail`. It cannot fail a suite anywhere, so scheduling it would add a
  green tick and no information.

So of the four gates named, one was redundant, one needed unblocking, one needed *demoting to a
skip*, and one cannot be made meaningful without #425. **C-341 is narrowed, not closed** — closing
it would claim a coverage the xfail denies. The back-merge conflict-free check, which nothing was
running anywhere, is a straight gain the issue never mentioned.

**C-342 resolved**: `uv lock --check` in the `test` job, before `uv sync`. Drilled clean/dirty/clean.
It is the one merge-blocking check added, and it is different in kind from the deploy gates: those
redden for reasons unrelated to the change, this reddens only when the PR itself left the lock
stale. Confirmed on its own change — this PR adds `pyyaml` to the dev group, and the check agreed
after re-locking.

**A near-miss worth recording.** The `uv lock --check` step was first inserted between
`- name: Install dependencies` and its `run:`, producing a step with a **duplicate `run:` key**.
`yaml.safe_load` reported *"YAML parses"* — PyYAML silently keeps the last duplicate — so the
syntax check passed while the lock check had been overwritten by `uv sync` and would never have
run. Twenty minutes after registering C-345, the same defect in the same shape: **a parse is not a
verification.** `tests/test_ci_gates.py` now asserts step well-formedness for exactly this.

**And the drill of that guard was itself wrong first.** Its pass criterion was `rc != 0`, which
cannot tell "the guard caught it" from "the test file failed to import" — and the file *was* failing
to import, because `pyyaml` was not a dependency. All four mutations reported CAUGHT while nothing
ran. Re-drilled with `rc == 1` meaning caught and `rc >= 2` meaning error; five mutations, five
genuine catches.

---

## C-345 — the instrument that detects this cluster is a member of it (2026-08-11)

`/register-risk` after #432. Tier 2, and the only entry so far found by watching **my own
verification** rather than the system.

**Twice in one session a failing suite was reported as passing.** First
`uv run pytest -q | tail -2; echo "EXIT=$?"` — a pipeline's status is its *last* element's, so `tail`
returned 0 while pytest had exited 1. Then a backgrounded run's task notification said *"exit code
0"* for the same reason: the command ended in an `echo`. The second was caught only by reading the
output file, and by then the user had already been told the suite was running and would be folded
in. One step from reporting green on red.

**Why it is registered rather than remembered.** The suite is the gate on every story in this epic;
a false green means a defect merges, and per C-343 a `refresh_pipeline.sh` change reaches production
only at the next cron run after a deploy — a further month later still if the deploy is tag-file-only.
The precedent for registering a workflow hazard rather than a code one is C-339, an assistant-authored
command that destroyed a production log.

**A claim was cut from this entry during review, and the cut is worth recording.** The first draft
justified the tier partly on *"two recorded false-readiness incidents that each cost a full day"*.
Those incidents are real and known to the operator — but **nothing in this repository records them**.
A grep of the register, the changelog and every post-mortem returns only the sentence making the
claim. It also attributed "two months in production" to C-343, which says *one* month and never
derives the larger figure. Both were caught by fact-checking the entry against the repo rather than
against memory. Citing evidence a reader cannot find is precisely how a register stops being
checkable, and the same overreach had already shipped inside C-331 in #432 — corrected here too.

**The shape is the cluster's own, which is the uncomfortable part.** C-330 was a nightly no-op
exiting 0. C-337 was a lockfile frozen with no error. C-343 was a deploy that deployed nothing. This
is the same defect in the instrument used to find all three. An epic about mechanisms that report
success while doing nothing spent a week using one.

**Mitigation adopted, and explicitly not a control:** redirect to a file, capture `$?` unpiped, grep
`^FAILED` as a second independent reader. A habit is not machinery — nothing stops the next pipeline
masking a status the same way. The instrument would refuse to report a result it did not obtain
unpiped; proposed for #424.

**Two findings from the same session deliberately not registered.** The guard-narrower-than-the-
property pattern (three versions of `test_heartbeat_secret.py`, each failing green) went to C-336 as
a second addendum — same mechanism, new location. And an unbounded `until … sleep 30` poll that died
on a transient DNS failure was fixed by bounding the loop; a one-line workflow correction with no
consequence, below the register's bar.

---

## C-331 RESOLVED — and the entry's own prescribed fix was the bug (2026-08-10)

Epic #421 Story 2 (#423). The heartbeat URL now reaches `curl` on stdin via `-K -` at all three
ping sites, never as an argv element.

**The correction is the valuable part, again.** C-331 did not merely describe the problem — it
prescribed the fix, in its own body: `printf 'url=%s\n' "$HEARTBEAT_URL" | curl -K -`. Unquoted.
Measured against curl 7.81.0 before shipping it, with a value carrying a stray space:

| form | result |
|---|---|
| `url=%s` | parses `http://h/uuid`, **drops the `/fail`, and sends it anyway** |
| `url = "%s"` | exit 3, nothing sent |

A trailing space or CR — a CRLF-edited `.profile`, a copy-paste — would have turned the **failure**
ping into a **success** ping. Silently. The register's own remedy for a fails-green concern
contained a fails-green defect, and it had sat there unexamined since 2026-07-31 because a
prescribed fix reads like a settled thing. The shipped form is quoted, and the reason is in the
script's comment rather than only here, so it survives the next rewrite.

**The `/proc` claim was drilled with a negative control**, because the issue insisted on it and
because a clean scan otherwise proves only that the scanner is broken. Canary against an unrouted
RFC1918 address, so the request hangs and stays in flight while `/proc` is walked. Control leaked
`curl -fsS --max-time 20 http://.../CANARY-.../fail`; the fix showed `curl -fsS --max-time 20 -K -`
in flight with nothing anywhere carrying the canary, three times, once per ping. A local listener
then confirmed all three paths arrive byte-exact — the server log is the evidence, not curl's exit
code.

**The guard was wrong first, and drilling it is what found that.** `tests/test_heartbeat_secret.py`
initially asserted "no line contains both `curl` and `HEARTBEAT_URL`" — which fails against the
*fixed* script, because `printf … "$HEARTBEAT_URL" | curl …` legitimately puts both on one line.
The property is "`HEARTBEAT_URL` never appears **after** the `curl` token". A guard only ever run
against the state it was written for proves nothing.

**Two stale line citations fixed, and the hole that hid them closed.** ADR-018 cited a line range in
`refresh_pipeline.sh` that had drifted ~55 lines; ADR-051 cited three line numbers of which one had
never been right; C-331's own Location field read `93,163,290` against real lines 112/182/309 — in
an entry whose trigger was *"next edit to this file"*. `tests/test_docs_citations.py` could not see
any of them: its pattern was `\.py:\d+`, **`.py` only**. Widened to `\.(?:py|sh):\d+` and drilled;
those three were the only offenders, so it starts green.

**Also corrected:** `server_operations.md` described "two signals" while listing three, and stated a
24-hour grace where the live check is 48 hours. Its two operator verification commands used the argv
form — running, on the box, the exact exposure this story removes. Replaced with the stdin form,
quoting verified against a local listener before being written down.

**Not live on the server.** #423's note said no server change was required. Per C-343 that is false:
the change reaches production at the first cron run after a deploy, and a further month later if the
deploy is tag-file-only — weeks to months depending on when the next release happens. (This read "two
months from merge" when written; corrected in #433 — C-343 says one month and never derives the
larger figure.)
Recorded rather than quietly assumed, and the issue has been corrected.

**The residual was checked, and it was worse than the concern.** C-331's entry flagged that
`HEARTBEAT_URL` also lives in `~/.profile`. Rather than note it and move on, the operator ran three
commands. `/home/views-deploy/.profile` was mode **644** inside a **751** home, and `test -r` from
`simmaa_prio` returned **readable** — so `UCDP_API_TOKEN`, `ACLED_USERNAME`, `ACLED_PASSWORD`,
`GDL_API_TOKEN` and `HEARTBEAT_URL` had all been readable by three other accounts continuously since
deployment. Not a window. A standing condition. Registered as **C-344**, Tier 2, and fixed the same
session with verification in both directions.

The shape is worth keeping: a Tier 4 story about a ≤10 s exposure surfaced a Tier 2 one about a
permanent exposure, and only because the residual paragraph was treated as a question to answer
rather than a caveat to write down. One hypothesis raised in the same sweep — group-writable
`.local` on the pipeline's `PATH`, which would have been code execution rather than disclosure —
was tested and **killed**: the group has no other members.

**Rotation was raised, and declined.** The question was put to the operator rather than answered
for them: they were readable by more parties than intended for months, and C-322's GDL token was
rotated on weaker evidence. The answer was no — the three accounts belong to known colleagues and
there is no indication any of them read the file.

Recorded with its basis, because the basis is the part that can expire: this rests on *who holds the
accounts*, not on evidence of non-access. No audit record exists that could establish the latter,
and none was consulted. Reasonable on a single-team research host; it would not survive the accounts
being held outside the team. Revisit if a new shell account appears (C-88).

---

## C-317 RESOLVED — the drill that had been pending for weeks (2026-08-10)

Epic #421 Story 6 (#427). **The first entry in the "fails green" cluster closed by observation
rather than by argument**, which is the only way a cluster about untested mechanisms should ever
lose a member.

**What was unverified.** PR #359 added a `/start` ping to `refresh_pipeline.sh` on the theory that
healthchecks.io would flag a run that began and never finished — the OOM-kill case, where `SIGKILL`
bypasses both the `ERR` and `EXIT` traps so neither the success nor the `/fail` ping ever fires.
Nobody had watched that happen. The entry had read *"OPEN pending live grace-timeout drill"* since
July. Closing it on the strength of *the ping is sent* would have been the cluster's own mistake:
the ping firing was never in doubt; what healthchecks.io **does** with a dangling start was.

**Method.** Throwaway check, period 5 minutes and grace 1 minute, so the timeout was observable in
about a minute rather than the production check's 30 days + 48 hours. Production `HEARTBEAT_URL` and
the production check untouched. One `/start`, then nothing.

**Prediction recorded before the ping:** red within ~1 minute, e-mail arrives.

**Observed:** *"…is DOWN (success signal did not arrive on time, grace time passed)"*, **Last Ping
Type: Started**, 03:35:56 +0200. Detection latency for an OOM kill drops from ~32 days to the grace
window. Throwaway deleted.

**Two things found that nobody was looking for.** healthchecks.io's own schedule dialog states the
mechanism outright — *"Grace Time — when a check is late, **or has received a 'start' signal**, how
long to wait to send an alert"* — so the behaviour was documented by the vendor the whole time and
simply never read. Worth sitting with: a week of uncertainty was resolvable by reading a tooltip.

And the sample check repurposed for the drill had sat **grey, never red**, for two months while
permanently overdue, because it had never been pinged. **A check that has never received a ping does
not alert.** A monitor created and never wired up is indistinguishable, from the dashboard, from one
that is fine — which is `monitoring.md` §7 "Silence lies", found by accident rather than by looking.

**Not closed by this.** The status page is still not regenerated on `SIGKILL`, so `status.html`
stays stale after an OOM kill until the next run — that is the serving path, C-338's territory. And
detection is not prevention: C-173 (memory headroom) is what stops the kill.

---

## C-343 — the deploy that wasn't (2026-08-08)

Registered Tier 2 — the first Tier 2 added since C-337, and the only entry in the fails-green
cluster found by **looking at production** rather than by reading the repository.

**How it surfaced.** While sizing the blast radius of a Story 2 (#423) change, the question came up
of when an edit to `refresh_pipeline.sh` actually reaches the server. Reasoning about it produced a
hypothesis; a throwaway git repository tested it; the test said bash buffers the script and never
re-reads it, so shell changes lag one run. That prediction implied the deploy procedure might be
ambiguous, so the operator was asked to run one command on the host. It came back `v1.11.0` — the
tag file. The next command came back `v1.10.0` — the working tree. The third came back
`views_frames-1.0.0.dist-info`.

**The release cut specifically to fix C-337 had been inert on the server for five days,** and the
floor it raised was still the frozen 1.0.0 that C-337 is about. The tag file read correctly. The
pipeline was green. Nothing anywhere had a failure mode that said otherwise.

**A retraction inside the same hour.** On seeing views-frames 1.0.0 the first framing was *"the
first fails-green instance with production consequences."* That was wrong, and checking the diff
before believing it showed why: `git diff v1.10.0..v1.11.0` spans 31 files but touches no `src/` file
and no pipeline script; outside `docs/`, `reports/` and `tests/` it is only `pyproject.toml`,
`uv.lock`, and three GitHub workflows that never run on the host.
Production imports four non-estimator symbols from views_frames. No number was ever wrong, and PyPI
consumers were never exposed, because the published wheel carried the correct floor throughout. The
damage was to what could be *claimed*, not to what was produced. The corrected framing is in the
entry.

**Remediated the same session**, with the operator at the keyboard: the three documented steps ran,
`uv sync` moved views-frames 1.0.0 → 1.10.2 and views-datafactory 1.10.0 → 1.11.0, and
`FeatureFrame` was imported on the host afterwards — because a ten-minor-version jump that nobody
has watched import is a belief, not an observation. The entry stays **open**: nothing prevents
recurrence.

**One method note.** The `uv sync` command was first given as `sudo -u views-deploy sh -c …`, which
does not source `~/.profile`, so `uv` was not on the PATH and it failed. That mistake is already a
recorded lesson in this project. It failed loudly and cost thirty seconds — which is the whole
difference between it and everything else in this cluster.

---

## v1.12.0 deployed — three concerns get evidence, one of them uncomfortable (2026-08-13)

The release reached the server, and the redeploy was run as **all three** `server_quickref.md` steps
rather than the tag file alone — which is C-343's entire content.

**C-331 was already resolved; today it became true in production.** #423 fixed the heartbeat URL and
drilled it with a canary. But a fix merged is not a fix running: the deployed tag still carried the
old form until this release. Both halves were checked on the host — all three sites read
`printf 'url = "%s"' … | curl -K -`, and then `curl -K -` was *executed* on the box. That second
check is the one that mattered: every ping is guarded by `|| true`, so a form this machine's curl
rejected would have silenced the dead-man switch while looking identical to a working one. This is
the C-322/C-324 distinction — fixed-in-code and fixed-in-production are different claims — applied
before anyone had to learn it again.

**C-348 was measured and stays open, which is the honest disposition.** The host runs Python
**3.12.3**, resolving `tifffile 2026.5.15` / `imagecodecs 2026.5.10` — the current fork, the one
`test-py313` covers. Production has been on the right side of the floor all along.

Read the reason rather than the result: 3.12.3 is Ubuntu 24.04's system interpreter, and the guide
in force said *"Install Python 3.10+"*. **The server is correct by distro accident, not by
decision** — which is precisely what the entry says, so measuring it does not close it. One
observation is not an assertion, and the next reprovision on a distro shipping 3.11 would silently
install the March-2026 decoder.

**C-343's instance was clean before we touched anything** — tag file, HEAD and environment all said
v1.11.0. On 2026-08-08 those three disagreed for five days. The instance is remediated; the concern
is not, because #434 (the pre-flight that would *prevent* recurrence) was closed unstarted with
epic #421. Worth stating plainly rather than letting a clean reading imply a fix.

**C-347's trigger fired and was actioned.** `test-py313` reported green on `development` and on
`main` — the precondition — and was then added to the required-status-check lists on both, with the
result read back rather than assumed. That readback discipline is C-340's, and it is now applied to
branch protection as well as to merge methods. This changelog entry's own pull request is the first
to pass through the new required check, which is the only way to find out that requiring it does not
deadlock every merge.

---

## Sixteen issues closed, two entries found stale, and one trigger honoured (2026-08-21)

Epic #461 Story 1 (#462). The point of this entry is what the reconciliation **did not** find.

**Sixteen issues closed with evidence.** Not "closing as stale" — each closing comment names the
commit, guard test, or register row that made it safe. The mechanism was uniform: a parent closed
and its children outlived it. Epic #170, parent of all ten `WP:` umbrellas, closed two months ago;
`/review-rr strategic` demoted C-116 and C-117 on 2026-08-04 and #187 never noticed. Epic #376
closed with four of five stories shipped and still open. #186 was **100% complete and never ticked**.

**Two entries were fixed in code and open on paper.**

- **C-329** — the register's own words: *"the highest-consequence item the sweep found."* It
  described mutable action tags at `publish_package.yml:30,33`; those lines carry full SHAs and had
  since #388's SHA-pin item. Struck.
- **C-337** — stayed Tier 2 for one stated reason: *"nothing checks the other dependency floors
  against what their locks chose."* `tests/test_dependency_floors.py` (#430) does exactly that, and
  has since 2026-08-08. The residual closed and nobody went back to the entry it belonged to.

**Three suspicions were wrong, and the probes are why.** C-346 says "four copies" of a conditional
`xfail` — there are exactly four with `@pytest.mark.xfail(`; the fifth file has none. C-332's
`_redact_url` still only touches `parsed.query` and returns early when there is none, so userinfo
is still unredacted. C-328 is still true. **Two stale entries out of forty-two is not a systemic
problem**, and saying so is the result — a reconciliation that reports "nothing further" is an
outcome, not a failure.

**C-328's trigger fired during this very edit.** It reads *"Next edit to
`technical_risk_register.md` — replace the quoted `ls /home` output with placeholders."* This was
that edit. All shell-account names are now gone from the file — the `ls /home` quotation the trigger
names, and three further mentions inside permission-test evidence where "the admin account" carries
the same finding. **The second half of that trigger — a pre-commit or CI guard so the policy is
enforced rather than remembered — is deliberately not done here.** It is a different piece of work,
and C-328 stays open for it.

**The 1:1 guard caught a real omission.** Striking C-329's summary row without striking its full
entry produced *"Summary table has 50 rows but active file has 51 full entries"* immediately. That
rule exists because a struck row with a live detail section is how an entry half-disappears.

---

## C-351 entered retroactively — a dangling ID in a published release note (2026-08-18)

Third `/falsify` on the same session-close claim. The first two found a broken workflow and a
stale issue; this one found a **reference to a concern that did not exist**.

`C-351` is cited in commit `8c8d897` and in the **published v1.12.0 release notes**, for the
`serving-freshness.yml` fix in #440 — a workflow that had failed every run of its existence
because `gh` had no repository to infer from. The fix was real and verified. The ID was never
registered: zero occurrences here, zero in the register, zero open issues.

**Why it is registered rather than corrected.** Editing the release note would leave commit
`8c8d897` citing a non-existent ID forever, and commit messages are immutable. Registering the
concern the citations *meant* makes both correct retroactively and costs one struck-through row.

**Where the finding was nearly lost.** It was first written into the closing comment of #457 —
and #457 was then closed. For a few hours the only record of an inaccuracy in a public artifact
lived in a closed issue and a chat message, which is precisely the failure written down hours
earlier as a memory. The lesson did not fire at the moment it was needed; the audit caught it
instead.

**The register's own guard caught the bookkeeping.** Adding the struck-through row without
moving `resolved-or-demoted` from 304 to 305 failed
`TestTechDebtResolved::test_concerns_header_accuracy` immediately. The counts are not
decoration.

---

## The Python floor, and a refutation that expired (2026-08-13)

`#443` lowered `requires-python` from `>=3.12` to `>=3.11`. Two entries registered: **C-347**
(the required CI check decodes rasters with a different codec build than the server) and **C-348**
(nothing asserts the server's interpreter, and the wider floor now lets it choose a codec line).
ADR-030 amended rather than superseded — its tooling decision was never in question.

**The lesson worth keeping is not about Python.** When `/code-review` ran on #430, one finder
flagged that `_locked_versions()` in `tests/test_dependency_floors.py` builds a dict keyed by
package name and would silently drop a duplicate. It was scored 25 and refuted, and the refutation
was *correct*: this project had a single `requires-python` and no environment markers, so
`uv.lock` could not contain two entries for one package. The changelog recorded it as such.

#443 deleted that premise. Lowering the floor forks the lock — `tifffile` and `imagecodecs` each
resolve twice — and the collapse became live: the guard would have compared a floor against a
version it never read and reported success. In the file whose entire subject is mechanisms that
fail green.

**A refutation is only as durable as its premise, and nothing was watching the premise.** Findings
are dismissed with a reason; the reason is a claim about the world; and claims about the world go
stale exactly like the documentation this register keeps catching. We have no mechanism that
re-examines a dismissal when its premise changes, and this is the second time in two weeks that a
"cannot happen here" turned into "happened here" (see also C-343, where three sources of truth
about the deployed version disagreed for five days).

The practical consequence adopted here: the fix ships with a **fixture-based** parser test rather
than one asserting against the real `uv.lock`. A test that reads the live lock passes vacuously
whenever the lock has no duplicates — which is the state the original refutation described, and
which will recur the moment the floor rises again.

**The fork bit within the hour, and only because both ends were run.** `python_version = "3.11"`
was added to mypy so the declared floor would be checked at the keyboard rather than only in CI.
That makes mypy parse *third-party* source at 3.11 too, and on a 3.12+ interpreter the installed
tifffile is 2026.5.15, which uses PEP 695 — so mypy died on **its** source:
`tifffile.py:929: Type statement is only supported in Python 3.12 and greater`. Under 3.11 the env
holds tifffile 2026.3.3, which predates PEP 695, so the identical command passed. A single-ended
check would have shipped a config that fails on every developer machine while CI stays green.

**The first fix for that was worse than the problem, and review caught it.** Adding
`follow_imports = "skip"` for tifffile silenced the crash — and silently deleted type checking of
`read_geotiff`, the single surface in this repository that calls tifffile. Drilled both ways:
with the skip, `page.asarray(maxworkerz=1)` type-checks **clean**; without it, mypy says
*Unexpected keyword argument "maxworkerz" ... did you mean "maxworkers"?*. The comment justifying
the skip said "we type-check our code, not tifffile's" — but the loss was **in our code**, at the
call site that decodes every production raster. So `python_version` was removed instead: CI's
typecheck job runs on the floor anyway, and ruff's `target-version = "py311"` catches
floor-violating syntax locally. A convenience was traded away to keep a real check.

**And the abandoned fix had a fails-green of its own on the way out.** The override table was first
written *inside* `[tool.mypy]`. A `[[tool.mypy.overrides]]` header ends the parent table, so
`disallow_any_generics = false` — written below it — silently became an override key instead of a
global one. mypy went from clean to **98 errors** in code nobody had touched. The TOML parsed
perfectly and meant something else; caught only because the error count was implausible. Same shape
as the duplicate `run:` key in #424, three weeks earlier: **a parse is not a verification.**

**A third round, for the guard added against the second.** `/review-diff` then found that the new
`--python` pin check regexed the raw text of every workflow, so it reddened on a legitimate
`--python 3.13` inside `test-py313` — the one job whose purpose is being off-floor — and on a
version mentioned in a *comment*. Both reproduced by probe. A guard that goes red for reasons
unrelated to what it asserts is C-320, introduced into a change that cites C-320 three times. Now
parses YAML, exempts the off-floor job, and strips comments; re-drilled all three ways, with real
drift in `publish_package.yml` still failing and naming the job. **Not registered** — it is fixed,
and an entry saying "we sometimes write guards that false-positive" would have a perpetual trigger,
which is the entry class the #421 close-out was written against.

**Two holes closed in passing, neither registered because neither stays open.** The parser
collapse above; and the absence of any LZW coverage. `imagecodecs` is imported by nothing under
`src/`, is reached only implicitly through `read_geotiff`'s `page.asarray()`, and decodes 100% of
production GHS-POP and GHS-BUILT-S rasters — yet **no test in this repository had ever written a
compressed TIFF on any interpreter**. Blocking the import and attempting an LZW write raises
`KeyError: "<COMPRESSION.LZW: 5> requires the 'imagecodecs' package"`; the uncompressed path that
every existing test used keeps working. So an import-graph audit would have called the dependency
removable, and removing it would have broken every production raster read while the suite stayed
green. That is the C-337 audit shape again: every step true, conclusion wrong, because the question
asked about imports rather than about what runs.

---

## C-342 — the lockfile nobody can catch being stale (2026-08-08)

`/register-risk` after `/code-review medium` on **#430**, the first story of epic #421.

**One entry registered.** C-342, Tier 3: `uv sync` rewrites `uv.lock` in place whenever
`pyproject.toml` has moved, and `.github/workflows/ci.yml` runs it before every job — so a pull
request whose committed lock disagrees with its committed `pyproject.toml` passes CI, because CI
repairs the lock in its own checkout, tests the repaired version, and discards it. The stale lock
stays in git. Verified by doing it: `uv lock --check` says *"The lockfile at `uv.lock` needs to be
updated"* where `uv sync` silently fixes and proceeds. Added to the **mechanisms that fail green**
cluster, which is now nine.

**Where it came from is the point.** It was not found by looking for it. It surfaced while
drilling the guard for C-337 — the cluster's own rule (*drill every guard by breaking it*) turning
up a defect adjacent to the one being guarded, for the second time in a week.

**It also weakens the guard that found it,** and the entry says so: `test_dependency_floors.py`
reads the committed lock, and only the way the suite happens to be invoked (`uv run` / `uv sync`
refresh first) makes that a real resolution rather than a stale one.

**Deliberately not fixed in #430.** The instrument is `uv lock --check` in CI, and a pytest cannot
substitute — by the time pytest runs, the lock has already been repaired. Proposed for **#424**
(Story 3, gates that run somewhere other than one laptop). Fixing it inside a story scoped to one
test file would have been the scope creep the epic's own conventions forbid.

**C-342 was wrong when first written, and `/review-diff` caught it the same hour.** The entry said
*"CI runs `uv sync` before every job … passes all four jobs."* `ci.yml` has **five** jobs. `docs` runs
bash only and needs no `uv`; `import-enforcement` is gated to `main`. A pull request to
`development` runs `uv sync` in **three**. The claim was not observed — it was inferred from four
`grep` hits, which is the exact move C-336 is about, committed inside an entry describing a
different flavour of the same thing. Corrected, and the `ci.yml:24,42,60,99` citation replaced with
the job names, since C-336's own lesson is that line citations rot. Recorded here rather than
buried, because an entry that was wrong on the day it was written says more about how this project
reasons than a clean one does.

**Six findings from the same review were not registered.** Two were fixed in place in #430 as
defects in its own docstring — a claim that `packaging` is guaranteed by matplotlib, which
`pyproject.toml` itself marks for removal (C-334); and `test_allow_list_has_not_rotted` passing
unconditionally once its allow-list empties, which is the "test that cannot fail" standard the same
file invokes to justify deleting two other guards. Two were documentation-rot observations below
the register's bar after the 2026-08-04 curation cut it from 45 open to 39. Two were refuted on
inspection: a dict-collision path that this project's single `requires-python` and marker-free
dependencies cannot reach, and a `SpecifierSet` ordering claim that is simply wrong — `packaging`
canonicalises to a sorted tuple.

---

## `/review-rr strategic` — curation (2026-08-04)

**C-324 resolved as stale.** It described a live credential in a server log; the token was revoked
2026-08-01 (GDL allows one per account, so issuing the replacement forced it), the leaking harvester
was superseded when the server moved to v1.11.0, and the log itself no longer exists — destroyed by
C-339. Every remediation the entry prescribed had happened. **The register had gone stale in exactly
the way it keeps warning about**, and a reader would have acted on exposure that ended three days
earlier.

**The "fails green" cluster named** — eight open entries (C-317, C-331, C-336, C-337, C-338, C-339,
C-340, C-341) that are symptoms of one root cause: mechanisms that report success while not doing
the thing. Individually small; together they say this project's characteristic failure is *silence,
not error*. The cluster carries a design rule rather than eight separate fixes: absence of an error
is not evidence of success, so any new mechanism needs an answer to "how would I know if this
silently did nothing?" before it ships.

**Five triggers rewritten** — C-332 (was perpetual, "any change to these files"; now names the act
that creates the exposure), C-70, C-72, C-333, and C-339 (which had stated a *rule* where a trigger
belongs).

**Five demoted to tech-debt backlog** following the C-136 precedent: C-46, C-116, C-117, C-147,
C-155 — mechanical, single-file, never fired, and loud rather than silent if they ever do. C-70 and
C-72 were on the demotion list and were kept, because their triggers had just been made concrete;
demoting an entry immediately after making it actionable is incoherent.

**Not registered, per skill rules** — blind spots go in the report, not the register: bus factor (one
person holds every credential, all server access, and the operational knowledge; unnamed across 341
entries), upstream source discontinuation, and whether a past release's grid can still be rebuilt.

Counts: 45 → 39 open, Tier 3 12→11, Tier 4 25→20, struck-through 110→115.

**Method note.** The cluster table first used `| C-317 |` as its leading column, which collides with
the summary-row format, and the repair used `replace(..., 1)` — which hit the *first* match and
silently bolded eight real summary rows. Two edits, both plausible, both wrong, neither raising an
error. The guards caught it. The cluster demonstrated itself during its own authoring.

## C-340 and C-341 registered (2026-08-04)

Two findings from the v1.11.0 close-out that had been acted on but never tracked. Both share the
property that made this whole week's work necessary: **they fail green.**

**C-340 — auto-merge fails silently, two ways.** `gh pr merge --auto --<method>` refuses to change
the method on an already-armed PR and reports nothing; during v1.10.0 that left `squash` armed on a
`development` → `main` promotion, which would have rewritten the release SHAs permanently. Caught
only by reading `auto_merge.merge_method` back. Separately, pushing a follow-up commit to a branch
whose PR has already auto-merged orphans the work — #416 merged the instant CI went green, and two
files were simply not on `development`, with `git push` reporting success. The only signal was
`commits=1` contradicting a remembered second push. Tier 3: recoverable, but live on every PR here.

**C-341 — deploy gates run only where someone types pytest.** The unexamined residual of C-320's own
fix: gates that could not answer in CI were made to skip with a reason, which was right, and the
consequence was that they now assure only whoever runs the suite at the right moment. After v1.10.0
the branch divergence went undetected for four hours and had been silently true after every prior
release. Partially mitigated by `release-topology.yml`; the rest remain local-only. Tier 4.

Skipped as duplicates or out of scope: the unchecked `numpy`/`pyarrow`/`zarr` floors (already inside
C-337 as its open residual), the views-faoapi monitor observations (different repo), and the
four-year-old `gh` (resolved; the residual is the operator's machine). Counts: 339→341 IDs, 43→45
open, Tier 3: 11→12, Tier 4: 24→25.

## C-330 resolved, C-339 registered (2026-08-03)

**C-330 was right, then corrected into being wrong, then confirmed right.** Observed on the server:
the logrotate config rotated `/root/views-datafactory/logs/refresh.log`, a path the pipeline left when
it moved to the service account, and `missingok` made it exit successfully every night for four
months. The file mode was `644` — world-readable, exactly as originally claimed and later downgraded
to "inferred, not observed". The 2026-07-31 retraction found an archived plan saying rotation was
configured, which was true, and concluded the alarm was false. **Existence was never the question;
efficacy was.** Fixed: correct path, `monthly`, `create 0640`, `su views-deploy`, and `missingok`
removed so a wrong path is loud. Verified by dry run.

**C-339 — I destroyed the log while fixing its rotation.** I handed the operator a multi-line
`sudo tee ... <<'EOF'` heredoc to paste; their terminal joined the first two lines, so `tee` took the
log path as a second output file and, running as root, overwrote it. 528 KB → 150 bytes,
unrecoverable — there was no rotated copy, because the rotation being fixed had never run. Lost:
four months of run output. Not lost: provenance ledgers, status page, ping history, git. Tier 3 for
the *mechanism*, not the damage: a root-privileged command whose failure mode is writing to an
unintended path, handed over to be pasted blind. Standing rule adopted — commands given to a human
are one line; multi-line content goes in an editor. Counts: 338→339 IDs, 43 open unchanged,
Tier 3: 10→11, Tier 4: 25→24.

## C-335 resolved, C-338 registered (2026-08-03)

The serving-path monitor is live: Better Stack on the public `status.html`, 3-minute interval,
verified **Up** at ~27 ms with a test alert delivered and read. The unbounded case C-335 was about —
Caddy stops, pipeline keeps succeeding and pinging, nothing ever notices — is closed.

Two qualifications kept in the closure rather than smoothed away: detection is by e-mail, not phone;
and the **freshness half is not in the vendor at all**, because Better Stack gates keyword matching
behind a paid plan. That half became `.github/workflows/serving-freshness.yml` — daily, on GitHub, so
genuinely external. Registered as C-338 (Tier 4: late notice of stale data, not wrong data).

**ADR-051's specification of the content check was itself wrong, and paying would not have fixed it.**
It said to alert when the body "does not contain the healthy marker". The page carries a legend —
`● OK ● Stale ● Missing` — so those words appear on *every healthy page*; the first implementation
reported one of each against a perfectly healthy server and would have opened an issue every day
until someone muted it. Caught by drilling the check against the live page before shipping. The
workflow parses per-cell `title="<status>"` attributes instead. Counts: 337→338 IDs, 43 open
unchanged (one closed, one opened), Tier 2: 3→2, Tier 4: 24→25.

## C-337 registered (2026-08-02)

A loose dependency floor **froze** an estimator version. `views-frames>=1.0` let `uv.lock` pin
**1.0.0**, and `uv lock` keeps an existing pin while it still satisfies the constraint — so every
CI run and local test since June executed against pre-amendment MAP/HDI semantics (`tip_mass` 0.5,
pre-1.2.0 HDI tower, pre-1.3.0 zeroing). views-frames changed the statistics three times in 1.2.0,
1.3.0 and 1.9.0, all shipped MINOR, so nothing looked breaking. **The audit that checked this floor
got it wrong**: it asked "what does this package import?" (four symbols, no estimators), verified
they work at 1.0.0, and stopped. A floor constrains the resolver, not the import list — and the
audit never opened `uv.lock`, which is where the damage was. Same failure class as C-336, committed
inside the audit written about it, one day later; caught by the operator, who knew the estimator
history. Floor raised to `>=1.10.2`, lock moved, guard added. Counts: 336→337 IDs, 42→43 open,
Tier 2: 2→3.

## C-336 registered (2026-08-02)

Full base-docs audit — all 54 ADRs and 34 CICs checked against the code as it exists. Three
drift mechanisms, all fixed: (1) ten `file.py:NNN` citations, three already pointing at blank
lines, all replaced by symbol names; (2) ADR-006/ADR-010 cite `lab_grid/`, a package
**views-metric-lab deleted** in their commit `6e1a34d` — ADR-010 even asserts it "remains as-is
for the lab's own use", a claim about another repo that stopped being true without anything here
failing; (3) a CIC cited a test file that has never existed, hedged with "(if present)" — a claim
qualified into unfalsifiability, which is why nobody ever corrected it. Also written:
`docs/CICs/load_dataset.md`, the public contract per ADR-050, absent while 32 config dataclasses
had contracts — the CICs had been written where writing was cheap, not where dependency was heavy.
**Near-miss recorded:** `audit_data_parity.py` was on the stale list until checked — it exists in
views-models. Deleting it would have been C-330's error committed inside the audit written to catch
it, so the new guard deliberately does not assert that every referenced path exists. Counts:
335→336 IDs, 41→42 open, Tier 4: 23→24.

## C-335 registered (2026-08-01)

**nothing watches the serving path.** The heartbeat answers "did the pipeline run?"; nothing answers "can a consumer read anything?" If Caddy stops serving while the host stays up, the pipeline still succeeds and still pings, so the check stays green while every consumer gets nothing — detected never. Host-death is bounded (~32d: 30d period + 48h grace); Caddy-death is not. Tier 2 because it reports healthy while broken, the shape of views-faoapi's C-50/C-170. ADR-051: keep the push heartbeat (Better Stack has **no `/start`** — verified — so migrating would discard C-317's OOM mitigation) and add an external poll. Counts: 334→335 IDs, 40→41 open, Tier 2: 1→2.

## C-330 corrected (2026-07-31, hours after registering it)

the falsification audit caught my own error: the sweep grepped the repo for logrotate config, found none, and concluded the log was unrotated and growing without bound. `reports/archive/product_development_plan03.md:97,136,177` says rotation was configured on the server on 2026-03-31. **Absence in the repo was read as absence in the world** — the third instance of that failure mode in this repo inside a week (with the "zero secrets in git" audit behind þing-02's Á-1, and ADR-026:97 behind #391). The entry is retitled and narrowed: what survives is that the rotation is documented *only* in an archived March product plan and nowhere in `docs/guides/`, which is why the sweep missed it and the next reader will too; and that the file-mode claim was inferred from the absence of `chmod`/`umask` in scripts, never observed. Counts unchanged.

## Five-angle security sweep (2026-07-31, #388)

seven entries, none urgent, all grounded in file:line. C-327: a Caddy basic-auth password was published in git history (3 commits, ancestors of main, public since 2026-07-27) — **tested live and dead (401)**; residual is a password *pattern*, and the process lesson that the pre-public audit searched code and config but not post-mortem *prose*. C-328: HEAD re-publishes the username the go-public redaction removed. C-329 (Tier 3, highest consequence): the PyPI-publishing job runs unpinned actions while holding OIDC rights — a poisoned wheel needs no secret to leak. C-330: `refresh.log` world-readable and unrotated (`logs/` gitignored same day, closing the accidental-commit path). C-331: HEARTBEAT_URL capability URL on the curl command line. C-332 (Tier 3): redaction incomplete — `_redact_url` ignores URL userinfo, `zarr_path` interpolated raw into 7 messages, netrc exceptions log contents, `BasicAuth`/`_TokenState` reprs. C-333: UCDP's custom auth header survives cross-host redirects. Verified clean: no `.env`/`.netrc`/key ever committed, harvest tokens never in git, heartbeat URL never committed, no CI authenticates to the data server, zero `${{ secrets.* }}`, OIDC-only publishing, no `pull_request_target`, ledgers and zarr attrs carry no URLs. Header counts: 326→333 IDs, 32→39 open, Tier 3: 7→9, Tier 4: 18→23.

## CI enforcement at the platform (2026-07-31)

C-320's recurrence note corrected: the first diagnosis (`;` vs `&&` in the merge chain) was falsified by PR #372, where `gh pr merge --auto --squash` merged with `test` still pending. Real cause: neither `development` nor `main` had branch protection (404 Branch not protected) and repo auto-merge was disabled, so every PR was mergeable on open and `--auto` degraded to a plain merge. Fixed same day: required checks `lint`/`typecheck`/`test` on development, plus `import-enforcement` on main, `enforce_admins: true` on both, PRs required (0 approvals), force-push/deletion off, auto-merge enabled; documented in `docs/guides/publishing_to_pypi.md`. Rule of record: a client-side gate is advisory; enforcement lives in required status checks.

## Epic #376

pandas becomes an output format, not a dependency (2026-07-31). pandas moved to `[project.optional-dependencies]` and matplotlib to the dev group (zero `src/` imports); imports made lazy so `from datafactory_query.defaults import DEFAULT_REMOTE` — a stdlib-only module and 29 of the 35 datafactory imports across views-models — no longer loads pandas; `tests/test_import_purity.py` guards it, and the guard was **observed red** before being trusted. C-325 registered (Tier 4: CI locks pandas 2.3.3 while fresh installs resolve 3.0.5 — mitigated by running the full suite under 3.0.5: 2301 passed, 0 failed, counts identical to the locked run). C-326 registered (Tier 4: the extra gates nothing today — xarray is the sole pandas carrier, verified per-package in a clean venv — so this makes pandas *not imported*, not *not installed*; the `ImportError` paths are unreachable until #381 resolves; REP/CRP condition recorded — one wheel, two audiences). D-42 registered-and-resolved (relocating the pandas adapters to views-pipeline-core: rejected — breaks the published ADR-050 contract, ADR-040/048 semantics belong beside the registry, no reduction in version votes; end state is deletion, not relocation, which #379's file split made cheap). Header counts: 324→326 IDs, 30→32 open, Tier 4: 16→18, disagreements 41→42.

---

## Where the findings came from

Every audit, review, and incident that contributed entries to the register, oldest first.
This list lived on the register's `**Source:**` header line and grew by one item per audit
— 71 entries and 2783 characters by 2026-08-02. The search-window guard's own docstring
named it as a growth vector (*"wide enough to find 'N open concerns' despite Source-line
growth"*), so the header was being defended against this list rather than relieved of it.
Moved here as part of #404; the header keeps a pointer.

- Multi-expert engineering review
- repo assimilation
- falsification audits
- expert code review (Martin
- GoF
- Feathers
- Nygard
- Kleppmann
- Ousterhout
- Hickey
- Beck)
- magic-values compliance audit
- stale-zarr incident 2026-04-24
- pipeline verification audit 2026-04-30
- ACLED integration test review 2026-05-02
- ACLED test review 2026-05-03
- ACLED compilation test review 2026-05-05
- base documentation review 2026-05-07
- ACLED harvester test review 2026-05-07
- GHS-POP harvester test review 2026-05-18
- GHS-POP viewpoint test review 2026-05-19
- PR #53 review 2026-05-20
- GHS-POP memory falsification + expert code review 2026-05-20
- repo-assimilation 2026-05-20
- ADR-031 compliance review 2026-05-21
- harvest caching expert code review 2026-05-21
- PR #59 falsification audit round 2 2026-05-21
- provenance/shapefile expert code review 2026-05-21
- GHS-BUILT-S review-rr triage 2026-05-22
- GHS-BUILT-S coverage parity falsification 2026-05-22
- GHS-BUILT-S visual audit falsification 2026-05-22
- GHS-BUILT-S visual audit run 2026-05-22
- C-190 resolution 2026-05-23
- GHS-BUILT-S merge-readiness falsification 2026-05-23
- pre-merge sprint (C-191/C-192/C-168/C-174) 2026-05-23
- GHS-BUILT-S merge-readiness falsification round 2 2026-05-23
- repo-assimilation v1.2.20 2026-05-24
- tech-debt-cleanup investigation 2026-05-24
- review-rr strategic + prioritize 2026-05-24
- review-base-docs 2026-05-25
- V-Dem test coverage parity falsification 2026-05-26
- V-Dem ADR/guide compliance falsification 2026-05-26
- V-Dem SOLID/package/file-org falsification 2026-05-26
- review-rr strategic curation 2026-05-26
- review-base-docs 2026-05-26
- V-Dem visual audit falsification 2026-05-26
- V-Dem visual audit documentation falsification 2026-05-26
- sprint S4 standalone fixes (C-175/C-129/C-149) 2026-05-27
- merge-readiness falsification (C-222) 2026-05-27
- review-rr strategic curation 2026-05-28
- SHDI review-diff 2026-05-29
- expert code review C-164 2026-05-30
- digest verification expert code review + 3 falsification audits 2026-06-02
- preflight netrc falsification 2026-06-02
- status page understanding falsification 2026-06-04
- status page fix plan falsification 2026-06-04
- ADR-040 scoping 2026-06-05
- test-review area-majority effort 2026-06-05
- review-base-docs area-majority effort 2026-06-05
- review-rr strategic curation 2026-06-06
- pre-deployment audit 2026-06-07
- derived-artifact drift expert-code-review 2026-06-08
- data soundness expert-method-review 2026-06-08
- content-addressed skip investigation 2026-06-09
- pipeline gap audit 2026-06-10
- tech-debt-cleanup pre-deploy 2026-06-10
- test-review deep coverage audit 2026-06-10
- review-rr strategic curation 2026-06-10
- repo-assimilation v1.3.0 2026-06-16
- expert-code-review register-risk 2026-06-18
- test-review v1.4.0 2026-06-24
- code-review on #596 (annual supersession) 2026-11-18
- code-review, review-diff and falsify-guard on #685 (export-metadata guard) 2026-12-01
- code-review max and high on #687 (viewpoint declarations) 2026-12-01
- code-review, review-diff and falsify-guard on #697 (country-month table) 2026-12-01

---

Earlier history: `git log reports/technical_risk_register.md`.
