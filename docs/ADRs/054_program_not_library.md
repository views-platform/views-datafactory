# ADR-054: views-datafactory is a Program that Publishes a Self-Describing Artifact, Not a Library

**Status:** Accepted
**Date:** 2026-11-24 (drafted) · 2026-12-01 (accepted)
**Deciders:** Simon Polichinel von der Maase
**Applies:** ADR-001 (Ontology of the Repository), ADR-011 (Fail Loud), ADR-012 (Four-Layer Data Architecture), ADR-021 (Zarr Export Format), ADR-022 (Tag-Based Deployment Gate), ADR-050 (Consumer Contract Export)

> **This ADR answers a question that fifty-three ADRs left open.** Nothing in this repository
> states whether it is a library that consumers install or a program that serves them. It has been
> both since the server arrived, by accident of order rather than by decision, and the question has
> been re-litigated in conversation roughly once per incident.

> **The decision below is derived, not preferred.** Three evidence sources were consulted and
> nothing else: what is failing now, what has failed before as recorded in our risks and
> GitHub issues, and what seven works say: Hohpe & Woolf's *Enterprise Integration Patterns*,
> Newman's *Building Microservices*, Kleppmann's *Designing Data-Intensive Applications*,
> Ousterhout's *A Philosophy of Software Design*, Sculley et al.'s *Machine Learning: The
> High-Interest Credit Card of Technical Debt*, Gebru et al.'s *Datasheets for Datasets*, and
> Nygard's *Release It!* Each is cited by chapter at the point of use. Each claim carries
> its source. Where the three sources agree, the decision follows; where they do not, the
> disagreement is recorded in *Open Questions* rather than resolved by taste.

> **Every number in this document was measured on 2026-11-24 and is expected to drift.** The store
> grows with each month of data, the feature count grows as sources are added, and the consumer
> import counts fall as the sequence in §5 proceeds. A later reader who measures a different value
> has not found a defect in this ADR, and the reasoning does not depend on any of these figures
> holding. Where a number is load-bearing it is named as such at the point of use.

> **Amended 2026-12-01** — see the *Amendment* section at the end. It resolves three of the *Open
> Questions* below, records where consumer readers live, and moves the installable program into its
> own later epic. The Decision is unchanged. A second amendment of the same date corrects one
> statement of fact in §5.

---

## Context

### What is not working

This repository pays the cost of two integration models simultaneously. It runs a monthly pipeline
on a single host and publishes a zarr store over HTTP — 3.1 GB as measured on 2026-11-24 — and it
also publishes a Python distribution to PyPI that consumers install in order to read that store.
Nothing decided that both should exist. The read client was written as a Python function before
there was a server, and when the server arrived the function was not removed.

The cost is not theoretical and it is not evenly distributed between the two halves. It is recorded
in this repository's own history, and it has changed delivered fatality figures twice.

---

## Decision

**views-datafactory is a program. It publishes one self-describing artifact over HTTP. It is not a
library, and nothing installable from this repository is on the data path.**

**What a reader needs in order to follow the eight clauses below.** This repository has been two
things at once. As a *program* it runs an unattended pipeline once a month on one host and
publishes a zarr store plus a set of reference CSV files to an HTTP server. As a *library* it
publishes a Python distribution, and four repositories — views-models, views-pipeline-core,
views-postprocessing and views-bayesian — install it in order to read that data. Being both means
every change is reasoned about twice, and the two halves drift from each other. This decision keeps
the program and takes the library off the data path. Each clause below says what that commits us to
and why; the evidence it was derived from is in *How this decision was derived*, at the end, and
nothing here depends on having read it first.

Explicitly in scope:

1. **No consumer installs anything from this repository in order to read data.** The artifact on
   the wire is the whole interface. This confirms as governance the decision the operator stated on
   2026-11-22 and extends it from *fetching* to the full data path.
2. **The artifact must be self-describing, and every field in it must resolve to one thing.**
   Once nothing is installed, the only thing a consumer holds is the store, so the store has to
   answer for itself: which build of this repository produced it, which upstream data went into it,
   and which selection choices shaped the numbers. A zarr store keeps its metadata in a small text
   file at its root called `.zattrs`, which a consumer can fetch on its own in one request. Today
   that file carries a content digest of the grid and the time of export, and none of those three
   things. It must carry all three.

   **Which build, named exactly, and which field to cite.** `build_commit` is the commit of *this*
   repository that wrote the store, and it is **the field a consumer asserts on**: a commit cannot
   be moved or deleted, so it resolves to one thing permanently. `build_tag` is the release tag
   that commit carried — in production the two describe one release, because a deploy checks out a
   tag under ADR-022. `build_package_version` is the version of the installed wheel, which can
   disagree with the tag because it says what was installed rather than what was checked out, and
   `build_tree_dirty` reports whether the working tree was clean.

   **Those last three are diagnostics for explaining a mismatch, not fields to cite**, and saying
   so is part of the requirement rather than advice. A consumer that cites a package version as the
   provenance of data is the eighteen-run failure in *Evidence class 1* repeated, and
   `build_package_version` is the field most likely to invite it. `build_tree_dirty` carries a
   second warning: it describes a git working tree on the host, and Implementation Note 4 removes
   that checkout, so it is a field whose referent this ADR plans to delete.

   **The admission test, and it is restrictive on purpose.** A field is published only if its value
   names one source, one operation or one choice, unambiguously and for good. A field that looks
   like provenance without being provenance is worse than no field at all, because a consumer will
   cite it. Publishing too little is the lesser error. Two consequences follow, and both cut against
   the obvious design:

   - **Publish the selection choices, not the profile name.** A viewpoint profile is registered in
     code, so what its name means changes whenever that code changes: the name resolves to one set
     of choices only in combination with the commit. The values carry no such ambiguity, so publish
     `survivorship_strategy`, `distribution_strategy`, `spatial_distribution_strategy` and
     `filter_stale_versions` themselves.
   - **An upstream that does not version itself cannot be given a version by us.** UCDP publishes
     numbered annual releases, so the release number is admissible and is the field whose absence
     let withdrawn events stay in published figures for four and a half months. ACLED does not
     version its back catalogue, so the only honest field is when we fetched it — labelled as a
     fetch time, never as a source version.

   **The artifact must also say how to read it, not only which build it is.** Everything above
   answers *which build am I holding*. None of it answers *how do I decode this*, and that is the
   half a consumer cannot do without once nothing is installed. Removing the distribution does not
   remove the coupling between this repository and its consumers; it moves that coupling from a
   resolved package version to the store's own layout, where Martin holds it still binds everyone:
   services sharing data are *"strongly coupled by the data they share […] The services must also
   strongly agree about the interpretation of the data in that field"* (ch. 27). The move is still
   right, because the two failure modes are not comparable — a version skew changes values silently
   and a layout mismatch fails on the first read — but it is a trade and not a cure, and it holds
   only while the layout is stated and its changes are announced.

   So the store carries, under the same admission test:

   - **`contract_version`**, which is the existing frozen `1.0.0` of ADR-050 moved onto the wire.
     That value lives today in `output_format.py` inside the distribution, so a consumer can obtain
     the contract version only by installing the thing §1 says not to install. It is incremented
     when a published field is added, removed, renamed or re-meant, and it is what lets a consumer
     fail loudly on a layout change rather than decode the wrong thing quietly.
   - **The decoding conventions a reader cannot derive**: what each feature means and its units;
     what each dimension's index means, including its origin and whether a range bound is
     inclusive; missing as distinct from zero; and which cells are defined. The live instance is
     `month_id_epoch`, whose value is `1980` and whose only home today is a default argument of
     `load_dataset`. It passes the admission test — one choice, unambiguous, permanent — and when
     the distribution goes, four consumers each guess it.

   Note the asymmetry with the rule above. "Publishing too little is the lesser error" holds for
   provenance, where an absent field makes a consumer cite nothing. It is **reversed** for decoding
   conventions, where an absent field makes a consumer guess, and a wrong guess is silent.

   **What the store carries today, and what is owed.** Verified against the served store on
   2026-11-30: the build-identity fields are present, applied by a stamp after the fact rather than
   written by the export that produced the data. `contract_version`, the upstream source versions,
   the four selection choices and the decoding conventions are **absent**. This clause states what
   the artifact must carry, not what it carries. **#671** owes `contract_version`, the decoding
   conventions and the upstream source versions; **#609** owes the four selection choices; both sit
   in epic **#632**. Until they land a consumer should expect only the build identity.

   **This clause sets the rule; it does not hold the list.** What the artifact contains, and what a
   consumer may derive rather than fetch, is stated in the artifact's own served metadata —
   `.zattrs` for the store and `index.json` for the reference set — and those files are
   authoritative. Writing that list into this document instead would rebuild the exact problem §1
   removes: knowledge a consumer cannot reach, in a place where going stale is invisible. An ADR is
   a record on one laptop; the artifact is what four repositories read. So the list travels with
   the data, and this clause governs only what has to be in it and what may not be.

   Two obligations follow, and they are the ones a reviewer should check:

   - **A served statement that something is derivable has to be worth what the derivation costs.**
     `index.json` lists the cell list of one country under `derivable_without_a_file` — "not served
     because the grid already carries it", which is true, since `gaul0_code` is one of the grid's
     features. But the derivation is a whole-store read to answer a question about one country, and
     the same holds for a macro-region. Declaring something derivable is a design decision, not a
     statement of fact, and #669 reopens this one.
   - **The metadata is generated, and the prose inside it is not.** `export_reference_data.py`
     writes `index.json` from the data, but its explanatory strings — what the country coding does,
     what is derivable — are literals in the generator. They are the only part of a generated file
     that nothing checks, and four of them were published wrong once already (#667).
3. **Anything a consumer genuinely needs that is not derivable from the artifact must be served as
   part of the artifact**, not bundled into a distribution. Data that describes the grid — which
   cells make up a region, which code means which country — is *data*, and until recently some of
   it travelled as *code*, inside the installed package. That is the pattern this clause forbids: a
   consumer who installs nothing would otherwise be unable to obtain it at all.

   The instance when this was written was region-to-cell resolution — the mapping from a region's
   name to the set of grid cells in it, in that direction only. `load_region_pgids` answered
   `"land"` and the macro-regions from data bundled in the wheel, and raised `FileNotFoundError`
   for every individual country name, because those were read from a local GAUL parquet that no
   consumer has. The error told the reader to harvest GAUL, which means two FAO shapefile archives
   and a seventeen-minute spatial join (#590). A consumer could not name the cells of Ethiopia at
   all, and nothing in the function's signature distinguished the argument that worked from the one
   that raised.

   Most of that gap is now closed. Since v1.21.0 the server carries `region_land.csv`,
   `region_land_gaul.csv`, `region_africa_me_gaul.csv` and `region_africa_me_legacy.csv`, each a
   column of cell ids; `gaul0_countries.csv`, `gaul1_admin1.csv` and `gaul2_admin2.csv`, which give
   code to name; and `macro_regions.csv`, which gives macro-region to country. Cell-to-country and
   cell-to-admin were never part of this gap: `gaul0_code`, `gaul1_code` and `gaul2_code` are three
   of the grid's seventy-nine features, so a consumer reading the store already holds them.

   What is still unserved is the cell list of one country, and the same is true of a macro-region:
   `macro_regions.csv` publishes which countries are in each, not which cells. No served file holds
   either, and the only way to obtain them is to read the grid's `gaul0_code` feature and filter.
   That is derivable, so this clause does not compel serving it — but the derivation costs a
   consumer the whole artifact to answer a question about one country, which is the shape of
   problem this clause exists to catch. **#669** carries the decision, with one cheap candidate
   answer: a second column on a reference file that already lists exactly those cells.
4. **Consumers install nothing; the operator installs the program.** The distribution's audience is
   the host that runs the pipeline, not anybody reading data. Publishing a numbered release is
   therefore a **deployment mechanism** and not a consumer offer, and the target state is that
   deploying means installing one numbered version of the component rather than checking out a tag
   and building in place. The distribution's consumer-facing surface is frozen at
   `CONTRACT_VERSION 1.0.0` under ADR-050 and gains nothing new; its operator-facing surface — the
   runnable program — is what grows.

Explicitly out of scope:

5. **The distribution is frozen now and deleted when one command says it is unused.** It cannot be
   deleted while consumers import `load_dataset` and while it carries reference data that is not
   yet on the wire (#590, #589). Freezing it is the decision. **Retirement has a condition rather
   than a negotiation:** the distribution is deleted when no import of `datafactory_*` remains in
   any consumer repository —

   ```
   grep -rn "^\s*\(from\|import\)\s*datafactory_" --include="*.py" <repo>
   ```

   **There is no exemption for an adapter module, and that is deliberate.** A consumer's adapter
   reads the artifact over HTTP, so it has no reason to import this package. An exemption would let
   a consumer satisfy the condition by moving its imports into one file while every import
   remained, and the condition would then authorise deleting a distribution still in use. This
   condition is written to be executed without a conversation, so it has to be one that cannot pass
   while the thing it tests is false.

   A condition a single command decides can be checked by one maintainer in a minute; "a plan the
   consumers agreed to" cannot be checked at all, and a boundary whose condition never fires is one
   that quietly decays (Martin ch. 24, on the partial boundary that was never completed). Nobody is
   broken before they have a way off; #644 coordinates that, and the condition above is what closes
   it.

   Four repositories depend on this one, established by grep over each sibling checkout for
   `^\s*(from|import)\s+datafactory_` and for declared dependencies; the twelve others that merely
   mention us in prose or CI comments are not consumers. Each now holds its own notice, with its
   measured import inventory and the proposed sequence: **views-models#753** (113 files, 108
   requirement files), **views-pipeline-core#618** (2 files, plus the install instructions other
   repositories copy), **views-postprocessing#342** (1 file), **views-bayesian#6** (1 file, and the
   only consumer using `FeatureFrame` and real subsetting). Coordination is tracked here as **#644**.

   Two findings from that inventory bear on the decision. **112 of views-models' 113 import sites
   import only `DEFAULT_REMOTE`** — a frozen dataclass of three strings and two URL properties,
   holding no credentials and no logic — so the platform's largest coupling to this distribution is
   a URL, and across all four repositories only five sites use anything a library is needed for.
   The second finding is about credential handling, and it carries less weight than it first
   appears to. `get_last_valid_month_id` resolves `~/.netrc` and attaches the header with
   `add_unredirected_header` rather than `add_header`, which is *written* so that a redirect cannot
   forward the credential to another host (#388). Three things qualify that:

   - **It has never been tested against a redirect.** The guard named for it replaces the network
     with a fake, issues no redirect, and asserts which internal dictionary `urllib` filed the
     header in. It cannot fail for the reason it exists.
   - **It covers the small metadata fetch and not the bulk data read.** `_resolve_storage_options`
     attaches `aiohttp.BasicAuth` through fsspec, a different library whose redirect behaviour is
     unverified here (#645). So the property is asserted on one of this repository's own two paths.
     — **Corrected by the second Amendment of 2026-12-01 below:** it was measured, and it forwards
     the credential.
   - **The store is served over plain HTTP.** The credential crosses the network readable, so a
     redirect is not required to obtain it.

   **So this is not a reason to keep a library, and the choice between a client and a published
   interpretation is closed in both directions.** Not a thin separately-versioned client: it would
   hand four
   repositories a version to resolve, which is the cost this whole decision exists to remove. Not a
   conformance suite shipped from here either, for the same reason under a different name — a test
   suite four repositories resolve is a shared versioned component, and tests are meant to depend
   on the system rather than the system on them (Martin ch. 28). What is published instead is the
   interpretation of the fields, which is §2.

   The ranking this follows is Ousterhout's, ch. 10: defining an error out of existence is the
   first-best remedy and hiding it inside a module is the second. A client library is the second.
   **The first-best remedy is out of scope here and gets its own ADR, tracked as #670** — whether
   the artifact needs a credential at all, and whether the transport is HTTPS, turns on
   data-sharing terms and on PRIO infrastructure rather than on this repository's architecture.
6. **This is not a decision to become microservices.** Moving from a library to a published file
   is sometimes read as a first step towards splitting a system into services. It is not one here.
   No service decomposition, no second repository, no per-feature endpoint, no remote procedure
   call. One program, one artifact, one unattended monthly run. Three of the cited works argue
   against the alternative independently, and the cost to a team of one is named in the derivation
   as the microservice tax.
7. **This does not alter ADR-022's intent, and may eventually replace its mechanism.** ADR-022 is
   the rule that the host runs a named release and never whatever happens to be on a branch; it
   enforces that by checking out a tag named in a file on the host. What it protects is that a
   *reviewed, named version* reaches the host and never a tracked branch. Installing
   `views-datafactory==1.20.0` satisfies that as fully as checking out `v1.20.0`, and satisfies it
   in one place rather than two. Until the program is installable, the pinned-tag gate stands
   unchanged.
8. **This does not alter ADR-050's contract** for the consumers who hold the distribution today.
   ADR-050 froze a small public vocabulary in the package — the output-format names and a contract
   version — for consumers that already import it. This clause forbids *extending* that contract,
   not honouring it: existing consumers keep what they have, and nothing new is added to it.

---

## Rationale

The decision follows from a single asymmetry in Evidence class 2, which the literature in Evidence
class 3 then explains.

Both halves of this repository have cost us. The two costs are not the same kind. Being a program
has made us serve data later than we should have — the five-day tag drift, #638, and the
four-and-a-half-month parity gap — and Hohpe & Woolf name
timeliness and consistency as exactly the price of the File Transfer style. That price is payable
inside the style: an artifact that states its own build identity lets the consumer detect staleness
without anyone watching, which is the only kind of check that survives two hours a week.

Being a library has twice changed the numbers we delivered. The frozen pin behind #527 moved
fatality mass by 2.9–7.3% in the forecast lane for ten weeks. The credential fix in #619 left a known-broken client in
production consumers while the server was correct. Newman's chapter 5 explains why neither was a
discipline failure: you cannot update all uses of a library at once, so multiple versions are
always live.

**He gives conditional permission, not a prohibition, and the condition is the load-bearing step of
this whole decision.** His sentence continues: *"as long as you are OK with this fact, then by all
means reuse code via libraries."* We are not OK with this fact — twice it changed delivered
fatality figures. For the case where every use must change at once his remedy is not to stop
reusing but to move the code behind a boundary where one deployment serves everyone: *"If you
really do need to update that code for all users at exactly the same time, then you'll actually
want to look at reusing code via a dedicated microservice instead."* **Clause 3 is that remedy,
already executed** — the region files are served rather than bundled, so one publish serves every
consumer at once.

So the program half has a documented price that we can pay with machinery, and the library half has
a documented price that we cannot pay at all with one maintainer. That is the whole derivation.

**One thing this ADR's title obscures.** Zarr, HTTP, PyPI, pip and release tags are the delivery
mechanism, and Martin's ch. 30 holds that the delivery mechanism is a detail while *"the
organizational structure of data, the data model, is architecturally significant"*. The thing being
stabilised here is the grid: 0.5 degrees, 259,200 cells, the feature set and what a cell-month
means. "Library or program" is a question about the mechanism; §2's layout contract is the part
that is about the architecture.

Three further points, each held because a source says so rather than because it is appealing:

- **The artifact, not a client, carries the version.** Kleppmann's "data outlives code" is the
  reason the fix for the 2026-11-24 incident is two fields in `.zattrs` and not a better release
  process. The consumer that recorded our library version was doing the only thing available to it.
- **Minimalism is a constraint, not an aesthetic.** Newman's defence of the monolith and
  Ousterhout's four complexities of subdivision both bear on a repository with one maintainer, and
  they rule out the architecturally fashionable answer.
- **The distribution's bundled contents are a leak, not a feature.** Newman predicted server logic
  creeping into a client library written by the server's authors. Issue #590 is that prediction,
  measured on this repository and filed independently of this decision.

---

## Consequences

### Positive
- The question is settled and citable. Future sessions answer "library or service?" from this
  document instead of improvising, which is the inconsistency this ADR was asked to end.
- The class behind the 2026-11-24 incident closes once §2 is implemented: a consumer can detect a
  stale read from the artifact alone, with nobody watching. **This covers identification failures
  and not semantic ones.** The withdrawn-UCDP-deaths incident had unchanged structure, unchanged
  dtypes, every invariant green and wrong values; no attribute in `.zattrs` can catch that. Newman
  separates the two and holds that "catching semantic breakages requires the use of testing" — the
  source-parity check in #638 is that test. §2 and #638 are not alternatives.
- No failure of the version-skew family in Evidence class 2 can arise **through the package
  manager**, because no consumer resolves a version of ours in order to read data. The coupling
  does not disappear; it moves to the artifact's layout, which is why §2 carries a contract version
  and why *Validation & Monitoring* watches structural stability. What changes is the failure mode:
  a resolved-version skew changes delivered values silently, and a layout mismatch fails on the
  first read. That trade is the point of the decision.
- Epic #576 gets an answer to its unstated premise. #577 asks whether identity lookup earns a tenth
  package; under this decision it does not — it earns a served file.

### Negative
- Consumers who hold the wheel keep holding it, so the library costs do not vanish today. They stop
  growing; they do not stop.
- Served reference data is new work that only exists because of this decision (§3). Without it the
  wheel cannot retire, so the staged plan has a real unfinished middle.
- A consumer writing its own reader duplicates a few dozen lines of request and decode code in each
  repository. This is accepted deliberately: Newman ch. 5 treats that duplication as the price of
  not coupling across the boundary, and our own recorded risks price the alternative higher.
- ADR-050's reasoning is now partly superseded. It saw this cost — it records that requiring a
  consumer to install the wheel "for three strings is not acceptable" — and routed around it with a
  JSON side-channel rather than deciding. That compromise stands for existing consumers and is not
  extended.

---

## Implementation Notes

Nothing in this ADR requires a change to `src/` on acceptance. The two code changes it implies are
small and independently useful:

1. **Add the fields §2 admits to the served store's attributes**, beside the `source_digest` and
   `export_timestamp` that `export_zarr.py` already writes: the build identity, the upstream source
   versions, the selection choices, `contract_version`, and the decoding conventions. One dict in
   one write. This is §2 and it is the remedy for the 2026-11-24 incident. Tracked as **#671** and
   **#609** inside epic **#632**; the build identity it already carries was **#620**, closed.
2. **Have the pipeline compare its pinned deploy tag against the newest release tag and fail loudly
   through the existing heartbeat if it is behind.** This is the #638 class, and it is reported by
   the machine rather than remembered by a person. `refresh_pipeline.sh` already pings `/start`, a
   failure path, and success, so the channel exists.

Then, in order and not before:

3. **Make the program installable.** The distribution ships only `src/datafactory_*`. The pipeline
   is 27 scripts under `scripts/` plus a bash orchestrator, and `[project.scripts]` declares no
   entry points at all, so installing the distribution today yields nothing runnable. Packaging
   those scripts with entry points is what turns §4 from intent into a deploy, and it is the
   largest piece of work this ADR implies.
4. Once 3 has landed, deploying becomes installing one numbered version, the host no longer needs a
   git remote, and the hand-edited tag file — the origin of both the five-day version drift and
   #638 — is deleted rather than guarded.
5. Move region-to-cell resolution onto the wire (§3 of the Decision), which unblocks #590 and makes
   the distribution's bundled data redundant.
6. Remove the six pipeline-internal packages from the consumer-facing surface. No consumer imports
   them. Whether they stay in the operator-facing distribution is a separate question, since the
   host does need them. — **Corrected by the Amendment of 2026-12-01 below:** the count is seven.

Guardrails against regression:

- The release ritual in the server quick reference must stop naming publication as a step.
  — **Qualified by the Amendment of 2026-12-01 below.**
- Any proposal to add a consumer-facing capability to the distribution is answered by §4 of the
  Decision, and the proposal becomes a served-artifact proposal instead.
- No check introduced under this ADR may require a human to read a number and compare it by eye.
  ADR-027's residue is the counter-example: an expected count an operator is meant to read off
  stdout, which with two hours a week is equivalent to no check.

---

## Validation & Monitoring

This decision is correct if, after one full release cycle:

- A consumer can name the store build it read using only the served store, and at least one
  downstream repository asserts it the way views-models asserts its cell fingerprint today.
- No new recorded risk describes a consumer resolving a version of ours at a moment nobody chose.
- The pipeline, not a person, is what reports a deploy-tag gap.
- **The structure of the served store has not changed.** This is the obligation the decision takes
  on, not a nice-to-have: Newman's test for when sharing data is benign requires that the structure
  change rarely, so structural stability is the condition under which the whole arrangement is
  sound. A field added is fine; a field removed, renamed or re-meant without the contract version
  changing is the failure this criterion watches for.

It should be reconsidered if:

- A consumer demonstrates a need that cannot be met by a served file, which would make Alternative B
  or C live again.
- The artifact's self-description proves insufficient to detect a stale read after it exists, which
  would mean the diagnosis in Evidence class 1 was wrong.
- A party outside this project takes over maintenance of a client, which restores both of Newman's
  conditions for the AWS model.

---

## Open Questions

- **Is the distribution eventually deleted, or frozen indefinitely?** This ADR freezes it and does
  not decide. #619's options 2 and 3 remain the live pair, and §3 of the Decision is the gate.
  — **Resolved by the Amendment of 2026-12-01 below:** §5 of the Decision deletes it on a stated
  condition.
- **Does region resolution become a served file or a separate data-only package?** A data-only
  package has none of the version-skew properties argued against above, because it would carry no
  logic. Not decided here. — **Resolved by the Amendment of 2026-12-01 below:** a served file.
- **What are the two new attributes called, and who asserts them?** The views-models session has
  offered to assert them downstream once named. #620 is where that is settled.
  — **Resolved by the Amendment of 2026-12-01 below:** §2 of the Decision names them.
- **Does `provenance.json` get served or get removed from the documentation?** It returns 404 on the
  served store today while code and docs still refer to it.
- **Does the monthly artifact need to be fetchable in parts?** Only this would make a query endpoint
  worth its cost, and nothing has asked for it.
- **Does installing the program on the host come from the public index or a private one?** The
  public index is also a public offer, which is the mechanism that produced the consumer version
  skew in Evidence class 2. A private index, or an attached release asset, gives the same numbered
  immutable artifact without the offer. Not decided here.
- **Can the store be served without a credential, or over HTTPS? Not decided here — this belongs
  in its own ADR, and #670 carries it.** Deriving this decision uncovered the question and is the
  reason it is now recorded rather than left implicit: §5's hazard has a first-best remedy that
  §5 cannot reach, because removing the credential would delete the handling in
  `get_last_valid_month_id` and `_resolve_storage_options` outright rather than relocating it. It
  is deliberately out of scope. This ADR decides what the artifact *is*; how it is protected on the
  wire turns on data-sharing terms and on PRIO infrastructure, which are not this document's to
  settle. The facts it will need are measured in #670, including that the one obstacle to HTTPS is
  a DNS name rather than code.
- **The one disagreement between the sources, recorded as the preamble requires.** Hohpe & Woolf
  score File Transfer well: integrators need no knowledge of an application's internals. Newman
  scores the same arrangement badly — he classes a shared filesystem as *common coupling* and calls
  it "one of the least desirable forms of coupling", and his own *Disadvantages* section for the
  pattern this ADR cites approvingly says "the common data store becomes a potential source of
  coupling. If that data store changes structure in some way, it can break communication between
  microservices." Both are right on different axes: Hohpe & Woolf score knowledge of internals,
  Newman scores the impact of a structural change. The decision stands because Newman's own test
  for when common coupling is benign is met here — the data is read-only, has a single writer, and
  changes monthly, and he names the aggravating conditions as frequent structural change and
  multiple writers. That test is also an obligation, and it is in *Validation & Monitoring* below.
- **Does the operator-facing distribution stay one component or become two?** Martin's ch. 13
  tension triangle is the relevant frame: the consumer-facing surface and the pipeline have
  different reasons to change, which argues for splitting, while one maintainer argues for one
  release unit.

---

## How this decision was derived

Everything below is the working. The decision above does not depend on reading it, and a reader
who only needs to know what was decided can stop at *Open Questions*. What follows is here so
that the decision can be checked rather than taken on trust: what is failing now, what has
failed before, what seven works say, and what else was considered.

### Why now

Issue **#619** has carried this question since 2026-11-21 without a decision. In the three days
since, the question stopped being architectural: a downstream repository produced eighteen model
runs against two different store builds, because the only provenance a consumer could record
was our library version, which is not provenance at all. The next monthly run is
2026-12-21. A decision taken after it is a decision taken after the same failure can recur.

### Evidence class 1 — what is failing now

Established 2026-11-22 to 2026-11-24.

- **Enough model runs for a paper read two different datasets, and nothing could have told them.**
  Eighteen model runs in a downstream repository spanned two store builds. Their manifests recorded
  **our client library version** as the provenance of the data they read. That version says nothing
  about the values, which are compiled by the pipeline and not by the query client.

  *Reported from views-models. The store-build dates and the fix's tag date were then verified
  against git and against the served store directly.*

- **Two tagged releases are unpublished, and it mattered to nobody.**
  The published distribution's latest version is 1.18.1, while `v1.19.0` and `v1.20.0` are both
  tagged. No consumer noticed, because publication is irrelevant to the numbers.

  *Checked against the package index's JSON API and `git tag`, 2026-11-24.*

- **The distribution ships nine packages; a consumer uses three.**
  The three are the query client, the grid config and the frame adapters. The other six are pipeline
  internals that no consumer calls.

  *Checked: the wheel build list in `pyproject.toml` against the internal imports of
  `datafactory_query`.*

- **One public function answers some arguments and raises for others.**
  `load_region_pgids` resolves some region names from JSON bundled in the distribution, and reads a
  **relative** filesystem path for the rest — a path that cannot exist in an installed environment.
  Only `global`, `land` and `land_gaul` work from a plain install.

  *Checked in `regions.py`. Filed as issue **#590** on 2026-11-21, independently of this
  decision.*

### Evidence class 2 — what has failed before

From this repository's own incident record. The entries divide cleanly by which half of the
repository caused them. Where a cost has a GitHub issue it is named; the rest were recorded internally
only and are marked as such, because an internal identifier means nothing to a reader.

**Costs caused by being a library.** Every one is a version-skew cost, and the mechanism is always
the same: a consumer resolves a version of ours, or ours resolves a version of someone else's, at a
moment nobody chose.

- **A packaging decision here changed delivered fatality figures.**
  A frozen lockfile pin left this repository the last constraint holding `views-frames` below 3.0.0
  for ten weeks. The forecast lane silently resolved the reconciler that loses 2.9–7.3% of fatality
  mass. Ten weeks, no error.

  *Issues #527 and views-frames#283.*

- **A loose dependency floor froze a version instead of permitting a new one.**
  `uv lock` keeps an existing pin while it still satisfies the constraint, so `>=1.0` held 1.0.0
  through roughly six weeks of every CI run and every local test. The guard written afterwards
  expires its exemption only when the lockfile leaves the floor, never when upstream does.

  *Same family as #527; otherwise tracked internally only.*

- **Removing a runtime dependency broke a dependent that relied on it transitively.**
  The reasoning that failed — "nothing under `src/` imports it" — is correct for a program and wrong
  for a library. `pip install --upgrade` never reproduces it, because pip does not prune orphaned
  transitive dependencies, so the developer's environment stays green while every clean build fails.

  *Caught in review before shipping. Issue views-hydranet#215.*

- **CI certifies a dependency combination that no new consumer has.**
  The suite tests one pandas major version while a clean install of the built wheel resolves
  another, and the optional `[pandas]` extra introduced to prevent exactly this gates nothing,
  because `xarray` is a required dependency and carries pandas regardless.

  *Issues #376 and #378, closed; #381, the open spike asking whether the store can be read without
  xarray.*

- **Live version skew on a credential fix.**
  Consumer environments declared `>=1.9.0` while the fix that stopped a netrc credential crossing a
  redirect to another host landed in 1.13.0. The server being one login away prevented nothing,
  because the broken code was in the installed wheel.

  *Recorded on issue #619, checked 2026-11-21.*

- **The distribution makes promises it does not keep.**
  It declares `Typing :: Typed` and ships no `py.typed`, so every consumer type-checks against
  `Any`; and nothing checks that a package is in the wheel's build list, so an omission ships a
  broken wheel with the suite green.

  *Issues #587, #586 and #583, all open.*

**Costs caused by being a program.** Every one is a staleness or identification cost.

- **Writing the deploy tag is not deploying.**
  The server ran v1.10.0 for five days while every signal said v1.11.0.

  *No issue of its own; tracked internally, under the fails-green epic #421.*

- **A merged change lands on no run at all.**
  The pipeline checks out the tag pinned in a file on the host, so a change merged to `development`
  reaches no run until somebody writes a new tag into that file. The source-parity check therefore
  did not run on the release that introduced it.

  *Issue #638, open.*

- **Nothing compared a published total against the source's own published total.**
  A defect ran four and a half months, and was found by an external reader comparing a number we
  mailed him against the source's own website.

  *Issues #594, #595 and #628, all closed.*

- **A consumer cannot name what produced the number they read** — which release, which editorial
  choices, which allocation profile.

  *Issues #620, #533 and #609, all open, under epic #632.*

The asymmetry is the finding. The library half has twice changed numbers we delivered. The program
half has served numbers later than it should have, and has never changed one.

### Evidence class 3 — what the literature says

Every passage below was read in the source text itself, chapter by chapter, and not taken from a
summary or a secondhand quotation. Edition and chapter are named at each citation and again in full
under *References*.

**We already have a name.** Hohpe & Woolf, *Enterprise Integration Patterns*, ch. 2, sets out four
integration styles: File Transfer, Shared Database, Remote Procedure Invocation, and Messaging.
Publishing a file that consumers read is **File Transfer**. Fowler, who wrote that pattern inside
their book, states its advantage and its first cost:

> The great advantage of files is that integrators need no knowledge of the internals of an
> application. […] The files effectively become the interface of each application.

> One of the most obvious issues with File Transfer is that updates tend to occur infrequently, as
> a result systems can get out of synchronization.

**We use the first and simplest of the four, and that is the choice rather than an accident.** The
chapter is ordered by increasing sophistication, so File Transfer is the least sophisticated of
them. That is its recommendation here: one maintainer, one unattended monthly run, and no part of
it that has to be running for a consumer to read data. Each of the other three buys something and
charges for it in attention we do not have.

- **Shared Database** — consumers read our storage directly. The chapter's objection is the one we
  would hit first: "coming up with a unified schema that can meet the needs of multiple
  applications is a very difficult exercise, often resulting in a schema that application
  programmers find difficult to work with", and concurrent readers and writers "can cause
  performance bottlenecks and even deadlocks". It does have one genuine advantage over what we
  chose, recorded in §2's reasoning: it "forces out problems in semantic dissonance" rather than
  letting them fester, which is exactly the class that ran for four and a half months here.
- **Remote Procedure Invocation** — a service we run, answering queries. It requires something to
  be up when a consumer calls, which is a thing to operate rather than a file to publish, and the
  chapter warns it "can lead to slow and unreliable systems" while leaving applications "still
  fairly tightly coupled together". Nothing has asked to fetch the artifact in parts, which is the
  only need that would justify it.
- **Messaging** — buys precisely what File Transfer lacks: a consumer is *told* when new data
  exists instead of discovering it. The chapter says it leaves applications "much more decoupled
  from each other than in Remote Procedure Invocation and File Transfer". It costs a broker to run.
  **This is the move up if one is ever needed**, and this clause is what such a decision would
  amend.

So the ordering is not a ranking of quality. The simplest style that answers the need is the right
one, and the need is a monthly bulk publication that four repositories read when they choose.

Two of the four program-half costs in Evidence class 2 are deployment faults rather than costs of
the style, and the style does not excuse them: the five-day tag drift, and #638. The parity gap is
the style's documented cost, under the name the chapter gives it. File Transfer "may not enforce
data format sufficiently", so nobody is ever made to agree what a field means, and the chapter says
such problems are left "to fester until they are difficult to solve with transforms" — this is
**semantic dissonance**, and it is what ran for four and a half months. Clause 2's self-description
is not a style cost at all; it is an addition File Transfer never supplies.

**The style is endorsed for exactly our case.** Newman, *Building Microservices*, 2nd ed., ch. 4,
on communication through common data:

> Another major sweet spot for this pattern is in sharing large volumes of data. If you need to
> send a multigigabyte file to a filesystem or load a few million rows into a database, then
> this pattern is the way to go.

We publish a multi-gigabyte store monthly. This is the case the pattern is for.

**The literature argues against the library half on precisely the mechanism our own records
describe.**
Newman, ch. 5, verbatim:

> If your use of shared code ever leaks outside your service boundary, you have introduced a
> potential form of coupling.

> The really important point about sharing code via libraries is that you cannot update all uses of
> the library at once. […] So if you are using libraries for code reuse across microservice
> boundaries, you have to accept that multiple different versions of the same library might be out
> there at the same time.

> If you really do need to update that code for all users at exactly the same time, then you'll
> actually want to look at reusing code via a dedicated microservice instead.

The credential fix in Evidence class 2 is the case where we needed to update all users at once and
could not. Newman's own test therefore returns the answer directly.

**And specifically against a client library written by the server's authors**, which is our exact
arrangement — Newman, ch. 5:

> The problem, of course, is that if the same people create both the server API and the client API,
> there is a danger that logic that should exist on the server will start leaking into the client. I
> should know: I've done this myself. The more logic that creeps into the client library, the more
> cohesion starts to break down, and you find yourself having to change multiple clients to roll out
> fixes to your server.

Issue #590 is that leak, already measured: the wheel carries bundled region data and a relative
filesystem path, so region resolution is partly a client-side concern that belongs on the server.

Newman's counter-model is the AWS SDK, and he names why it works:

> These SDKs, though, are written by the wider community, or else by people inside AWS other than
> those who work on the API itself. This degree of separation seems to work […] Part of the reason
> this works so well is that the client is in charge of when the upgrade happens.

Neither condition holds here. The same author writes both halves, and the ten-week version freeze
above (#527) is the case where the client was *not* in charge of the upgrade.

**The artifact must carry its own identity.** Kleppmann, *Designing Data-Intensive Applications*,
ch. 4, on encoding and evolution, states the governing fact in four words: **data outlives code.**
A reader's schema and a writer's schema differ, and the schema travelling with the data is what
makes the difference survivable. Gebru et al., *Datasheets for Datasets*, gives the form: a dataset
ships documentation of its motivation, composition, collection, preprocessing, uses, distribution
and maintenance.

**The host should install a numbered version rather than build from a checkout, and the whole
argument is one hand-edited file.** Nygard carries it; the two supports after him are weaker and
named as such.

- Nygard, *Release It!*, ch. 14, on administration, warns that configuration mixing
  environment-specific properties with application plumbing *"create[s] a catastrophic interface"*
  where administrators must hand-edit files. The tag file on the host is exactly an
  environment-specific property, hand-edited, and it is the single point where the five-day version
  drift and #638 both originated. Installing a numbered version removes it, because the installed
  version is the pinned version.

- Martin, ch. 13, the Reuse/Release Equivalence Principle: components *"cannot, and will not"* be
  used *"unless those components are tracked through a release process and are given release
  numbers"*, because users *"need to know when new releases are coming, and which changes those new
  releases will bring."* **Caveat:** REP argues from *reuse*, and installing on one host we control
  is not reuse. It supports numbered releases, not specifically this deployment model.
- Helland, *Immutability Changes Everything*, argues that coordination is now the expensive resource
  and that immutability recurs at every layer of the stack. A published release is immutable; a
  checkout that is rebuilt in place is not. **Caveat:** Helland writes about data, not deployment
  artifacts, so this is an analogy rather than a statement about this case.

Martin's ch. 12 does not bear on this clause, which is worth stating because its opening
definition reads as though it does. He calls a component "the granule of deployment" and names jar,
gem and DLL files, but the same paragraph adds *"In interpreted languages, they are aggregations of
source files"* — so a Python source tree is already a component by that definition, and the
definition cannot distinguish a checkout from an install. The chapter itself is a history of
linkers and loaders whose subject is plugins that a running program loads.

Newman's **independent deployability** does not bear on this clause either, and is worth the same
note. His definition is the ability "to make a change to a microservice, deploy it, and release
that change to our users, without having to deploy any other microservices" — a statement about not
having to co-deploy other things, not about installing versus checking out. With one program there
is nothing to be deployed independently *of*. Where it does apply is the library half: this
repository and its four consumers must be releasable independently of one another, and the
distribution is what prevents that.

**"Something else" is not microservices.** Newman, ch. 1, defines microservices as "independently
releasable services that are modeled around a business domain" — two properties, of which
independent deployability is the one he says to take away above all others. He holds that the
monolith is the sensible default architectural style, and names the cost to a small team as the
**microservice tax**: "if one person out of your five-person team is spending their time on these
issues, that's a lot of valuable time not being spent building your product." With one maintainer
the tax is the whole of the maintainer.
Ousterhout, *A Philosophy of Software Design*, ch. 9, names four distinct complexities that
subdivision adds, and licenses the question at this level: "this question applies at all levels in
a system, such as functions, methods, classes, and services". Sculley et al., *Machine Learning:
The High-Interest Credit Card of Technical Debt*, records that at most 5% of a mature
machine-learning system does machine learning and that
configuration debt commonly exceeds code debt. There is one maintainer with roughly two hours a
week for every server job in the platform. Nothing in the literature supports splitting this
repository into services, and three sources argue against it.

### Considered Alternatives

#### Alternative A: Keep both halves as they are
- **Pros:** Zero work today. The dependency-floor guard written after #527 exists. Consumers are
  unbroken.
- **Cons:** Every entry in Evidence class 2's library table remains live, and the mechanism behind
  the 2026-11-24 incident is untouched. Leaves the question open to be re-litigated at the next
  incident, which is the specific failure this ADR exists to end.
- **Reason for rejection:** it is the status quo whose cost Evidence class 2 prices at two
  fatality-figure changes.

#### Alternative B: Split the distribution into a thin transport client plus a separate data package
- **Pros:** Closest to Newman's AWS separation; confines version fan-out to the half that changes
  rarely. Listed as option 2 on #619.
- **Cons:** Newman's AWS model works because the client's authors are *not* the server's authors
  and the client controls its own upgrade timing. Neither becomes true by splitting our own package
  in two. It also multiplies release units for one maintainer, against Ousterhout ch. 9.
- **Reason for rejection:** it buys a fraction of the benefit at more than the whole cost.
  **Revisit if** a party outside this project maintains the client.

#### Alternative C: Decompose into services with per-concern endpoints
- **Pros:** Removes bundled data from clients entirely; a query endpoint could do subsetting
  server-side.
- **Cons:** Newman ch. 1 holds the monolith to be the sensible default and microservices a poor
  choice for small teams; Ousterhout ch. 9 prices subdivision; Sculley prices the surrounding
  machinery. No source in the library supports it at this scale.
- **Reason for rejection:** the literature argues against it on three independent grounds.
  **Revisit if** the artifact grows past what a consumer can usefully fetch whole.

#### Alternative D: Retire the distribution immediately
- **Pros:** Removes the version-pin surface at once. Option 3 on #619.
- **Cons:** #590 and #589 record reference data living only in the wheel; a paper is mid-flight in
  views-models; `load_dataset` is imported today. Immediate retirement breaks live consumers to fix
  a problem that freezing already stops from growing.
- **Reason for rejection:** correct destination, wrong sequence. It is what §3 of the Decision
  makes reachable.

---

## References

**This repository.** Issues #619 (the open decision this answers), #620 and epic #632 (a consumer
cannot tell what produced the number they read), #638 (a merged change lands on no run), #590 and
#589 and #669 (region data a consumer cannot get without the wheel or the whole store), #587,
#586, #583 (wheel-quality defects), #577 and epic
#576 (identity lookup), #533 and #609 (the artifact does not disclose its own editorial choices).
The library-cost and program-cost incidents are set out in Evidence class 2 with their issues;
those without one are recorded internally only, which is not a reference a reader outside this
machine can follow.

**Prior decisions.** ADR-001 (ontology: sources, compilation edges, consumer nodes), ADR-011 (fail
loud, no stale serving), ADR-021 (zarr export format), ADR-022 (tag-based deployment gate), ADR-050
(consumer contract export, whose compromise this ADR declines to extend).

**Literature.** Cited by chapter above; in full here.

- Hohpe & Woolf, *Enterprise Integration Patterns* (2003), ch. 2 "Integration Styles" — the four
  styles and the price of File Transfer. Also ch. 11 "System Management" on management data
  travelling on separate channels from application data.
- Newman, *Building Microservices*, 2nd ed. (2021), ch. 1 "What Are Microservices?", ch. 4
  "Microservice Communication Styles" (communication through common data), ch. 5 "Implementing
  Microservice Communication" (shared code across boundaries; client libraries; the AWS model).
- Kleppmann, *Designing Data-Intensive Applications* (2017), ch. 4 "Encoding and Evolution" (data
  outlives code), ch. 5 "Replication" (the consistency anomalies conflated as eventual
  consistency).
- Ousterhout, *A Philosophy of Software Design* (2018), ch. 9 "Better Together or Better Apart?".
  Also ch. 10 "Define Errors Out of Existence", which ranks eliminating a hazard above masking it
  inside a module, and ch. 4 "Modules Should Be Deep", whose Red Flag for a shallow module is a
  worked example of a method that wraps one line.
- Sculley et al., *Machine Learning: The High-Interest Credit Card of Technical Debt* (2014) — glue
  code, data dependencies, configuration debt.
- Gebru et al., *Datasheets for Datasets* (2021) — the form a self-describing dataset takes.
- Nygard, *Release It!* (2007), ch. 17 "Transparency" — a system without transparency cannot survive
  in production. Also ch. 14 "Administration" on hand-edited environment configuration as a
  catastrophic interface.
- Martin, *Clean Architecture* (2017), ch. 13 "Component Cohesion" for the Reuse/Release
  Equivalence Principle, ch. 14 "Component Coupling", ch. 17 "Boundaries: Drawing Lines",
  ch. 24 "Partial Boundaries" (a boundary whose condition never fires decays), ch. 27
  "Services: Great and Small" (the Decoupling Fallacy), ch. 28 "The Test Boundary" (nothing in
  the system depends on the tests), ch. 30 "The Database Is a Detail".
- Helland, "Immutability Changes Everything" (2016) — coordination is the expensive resource;
  immutability recurs at every layer.

**Literature not held, and which would strengthen or challenge this decision:**
data-as-a-product and data mesh (Dehghani), consumer-driven contract testing, and a treatment of
semantic versioning as a discipline. The most important absence is **Humble & Farley,
*Continuous Delivery* (2010)**, which states the position argued above outright — build the binary
once, and deploy that same immutable artifact everywhere — and which nothing currently held says in
those terms. Named so they can be acquired: Humble & Farley, *Continuous Delivery* (Addison-Wesley,
2010); Dehghani, *Data Mesh* (O'Reilly, 2022); Wilkinson et al., "The FAIR Guiding Principles for scientific data management and
stewardship", *Scientific Data* 3 (2016); Raemaekers et al., "Semantic versioning versus breaking
changes"; and any treatment of consumer-driven contract testing. Every "FAIR" match currently held
is fair scoring rules for forecasts, which is a different subject entirely.

---

## Amendment 2026-12-01 — readers live at the edge, and the installable program is its own epic

**The Decision above is unchanged.** This amendment records two decisions the operator took on
2026-12-01 about how the Decision is carried out, and closes five places where this document's
later sections had fallen behind its own accepted clauses.

### 1. Three open questions the accepted clauses already answer

- **Whether the distribution is ever deleted.** §5 decides it: the distribution is deleted when no
  import of `datafactory_*` remains in any consumer repository.
- **Whether region resolution is a served file or a data-only package.** §3 decides it: served.
  Four region files, three code-to-name tables and the macro-region memberships are served already.
- **What the new attributes are called.** §2 names them. The build identity is written to the
  store's `.zattrs`, but not yet to the combined metadata that the standard reading library opens,
  so a reader using that library does not see it until the next export writes both (#682). #671
  owns `contract_version`, the decoding conventions and the upstream source versions; #609 owns the
  four selection choices. #620, named in the original question, is closed.

### 2. Where a consumer's reader lives

§1 says no consumer installs anything in order to read data, and that each consumer therefore reads
the served files with code of its own. It did not say *which* repositories are consumers. They are:

- **views-models**, to get data to its models, through one adapter module of its own;
- **views-postprocessing**, to combine forecasts with historical data;
- **experimental and paper repositories**, such as views-bayesian, which download directly;
- **views-featurefactory**, when it exists.

**views-pipeline-core is not one of them.** Today it is the pass-through: every model that uses
this repository's data, and both postprocessors, reach `load_dataset` through its data loader,
which picks between hard-coded sources by name. The direction is that this stops — knowledge of
this repository ends at views-models, in its adapter, and the framework names no data source. Martin
describes the arrangement in ch. 17: *"The business rules don't need to know about the schema, or
the query language, or any of the other details about the database. All the business rules need to
know is that there is a set of functions that can be used to fetch or save data."* The framework
owns that set of functions; a data source plugs in behind it.

That change is made in views-pipeline-core and views-models and is theirs to design. It is recorded
here because it fixes what this repository owes: **a reader that lives at the edge has to be small,
so the artifact has to be easy to read.**

### 3. Serve more, read less

So the producer takes on what would otherwise be reader logic, which is §3 applied:

- a `month_id` coordinate in the store, so no reader computes a month id or applies an epoch;
- region cell lists carrying each cell's country code, so one country's or one macro-region's
  cells are a filter on a small served file;
- the country-month table, so no reader sums cells into countries or re-implements the
  conservation check that guards that sum.

Each is an addition. Nothing a current reader uses is removed or renamed while that reader still
exists. This is tracked as epic #673.

### 4. The installable program is a later epic

Implementation Notes 3 and 4 — package the pipeline with entry points, deploy by installing one
numbered version, delete the hand-edited tag file on the host — are **not withdrawn**. They are
sequenced after the data path, as an epic of their own. The tag file can be lived with meanwhile:
its recorded failures delayed a release, and none is recorded as having changed a published number.
Implementation Note 2, the pipeline reporting that its pinned tag is behind the newest release,
stays with the data path, because it is the protection for exactly that meantime.

### 5. Two corrections

- **Implementation Note 6 says six pipeline-internal packages. There are seven.** Nine packages
  ship; two are consumer-facing, `datafactory_query` and `datafactory_adapters`.
- **The guardrail about publication, read with §4 of the Decision.** §4 keeps publishing a numbered
  release as the deployment mechanism; the guardrail says the release ritual must stop naming
  publication as a step. Both hold in sequence, not at once: publication continues while any
  consumer still installs the distribution, and what becomes of it afterwards is decided with the
  installable-program epic, which is where the host's own need for a numbered artifact is settled.

---

## Amendment 2026-12-01 (second) — the data path's redirect behaviour was measured, not unverified

**The Decision above is unchanged.** This corrects one statement of fact in §5.

§5 says of `_resolve_storage_options` that it "attaches `aiohttp.BasicAuth` through fsspec, a
different library whose redirect behaviour is unverified here (#645)". That is an understatement.
The behaviour was measured on 2026-11-24, before this ADR was accepted, and the measurement is on
#645:

| How the credential is attached | Sent to our server | Sent to the other host on a redirect |
|---|---|---|
| `client_kwargs={"auth": BasicAuth(...)}`, as the code does today | yes | **yes — forwarded** |
| `auth=BasicAuth(...)` outside `client_kwargs` | yes | no |

Measured with the pinned `aiohttp` 3.13.5 and `fsspec` 2024.12.0, between two local servers that
differ in host and port, through the real `fsspec` session. `aiohttp` drops a credential given per
request when it follows a redirect and forwards one given to the session.

So the property §5 discusses is not unknown on the path that carries the data. It is known to be
false there. What was true when §5 was written is narrower: no test covers that path.

**What this changes.** Nothing in the Decision. §5 concludes that the credential property is not a
reason to keep a library, and a property measured to fail on the data path supports that more
strongly than one that was merely unverified. The exposure is bounded as §5 already says: the
credential crosses plain HTTP on every request, and a forward requires our own server to issue a
redirect, which it does not do.

**What it leaves to do**, tracked on #645: move `auth` out of `client_kwargs`, which is measured to
keep the first request authenticated; a guard built as the two-server probe rather than a mock;
and the invariant stated once in ADR-026. All three become unnecessary if #670 removes the
credential.

## Amendment 2026-12-01 — the reference set is generated by the run, from inputs outside the package

Recorded by story 6 of epic #673 (#678). It changes how §3 is implemented, not what it decides.

- **The served reference set no longer comes from the package.** `export_reference_data.py` reads its region definitions from `region_definitions/`, tracked outside `src/`, and imports nothing from `datafactory_query`. The package keeps identical copies for installed consumers until part 3 deletes it, and a test holds the copies equal. The last obstacle §3 named to deleting the package's bundled files, that the served file was made from them, is gone.
- **The monthly run generates the set, after the zarr export.** `index.json` carries the `contract_version` and `build_commit` of the store it was made with, read from that store's own metadata, so a consumer can check one against the other.
- **Every count inside the index's prose is computed, over the cells a consumer actually filters.** The disputed-unit counts are taken within `land_gaul`, not over the whole grid; over the whole grid they had published Western Sahara as 102 cells (101 in `land_gaul`) and the Kuril Islands as 16 (none). A named unit with no cells in a served region now says so, and the country table states how many of its units the served regions hold (#667). This narrows the paragraph in §2 above, where the explanatory strings are listed as literals that nothing checks. The numbers in them are now computed and tested by changing the inputs. The prose around the numbers is still hand-written, and still unchecked.
- **One of those prose statements was wrong and is corrected.** The index described the 76 land cells with no country as sub-Antarctic islands. Measured against the GAUL 2024 polygons on 2026-12-01, none of the 76 is overlapped by any GAUL polygon. 9 are remote islands with no polygon within about 100 km: 8 sub-Antarctic cells and one Pacific atoll. The other 67 are coastal cells within about 10 km of a neighbouring country's boundary. The index now says only what that measurement supports.

## Amendment 2026-12-04 — the build identity is in the combined metadata

Recorded by story 11 of epic #673 (#682). It closes the gap that the first amendment's §1 names, and changes nothing in the Decision.

The export of 2026-12-02, the first under v1.22.0, wrote the build identity before consolidating the metadata. Checked over HTTP on 2026-12-02: `.zmetadata` carries `build_tag`, `build_commit` and `build_identity_source: "export"`, so a reader using xarray sees them. The stamp that put the identity in `.zattrs` alone on 2026-11-30 is deleted, with its script, and `build_identity_source` is now always `"export"`.
