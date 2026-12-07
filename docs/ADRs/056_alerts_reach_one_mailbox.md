# ADR-056: Every alert reaches one mailbox, once, and nothing else reaches it

**Status:** Accepted
**Date:** 2026-12-07
**Deciders:** Simon Polichinel von der Maase
**Consulted:** the views-faoapi, views-crafdapi and views-publicapi maintainer sessions, through the shared proposal "Alerts across the VIEWS services" and the alerts report of 2026-12-07
**Applies:** ADR-018 (operational resilience), ADR-051 (two monitoring mechanisms)
**Amends:** ADR-051 §4: the revisit trigger "a third repo needs monitoring" has fired, and this ADR answers it for this repository.

---

## How to read the references to other repositories

This ADR records what **this repository** decided on 2026-12-07, and why. It cites decisions in other
repositories only as they stood on that date, for context. **It does not track them.** Those
repositories may later write ADRs that change or supersede what is cited here. That does not change
this ADR, and nothing here should be read as a claim about their current state.

Some of those ADRs did not exist when this was written. They appear as `ADR-TBD` placeholders, to
be filled in once their numbers are assigned:

- **`[platform alerting ADR: ADR-TBD]`**: the one decision on alerting for all VIEWS services that
  the proposal calls for. Its repository is also not yet decided.
- **`[views-faoapi ADR-032 amendment: TBD]`** and **`[views-crafdapi ADR-032 amendment: TBD]`**: the
  departure from their gate G3 ("at least two recipients").

---

## Context

### What was not working

On 2026-12-06 this repository had two alerts. They are described in ADR-051:

- a **healthchecks.io heartbeat**, which answers "did the monthly pipeline run?";
- a **Better Stack monitor** on the public status page, which answers "can a consumer read
  anything?".

Both emailed the operator's work address, mixed with all other mail. A third check,
`serving-freshness.yml`, opened a GitHub issue that named no one.

Across the VIEWS services, alerts were being ignored. The alerts report of 2026-12-07 names four
causes:

1. alerts often reported gaps that were already known;
2. they landed in the work inbox;
3. only the operator received them;
4. some reached no one at all.

This repository has an instance of the fourth. `serving-freshness.yml` failed every day from
2026-08-03, when it was added, to 2026-08-12, when commit 8c8d897 fixed it. GitHub's failure emails
went unread, and a code review found the bug.

### The operator's requirement (2026-12-07)

The operator runs monitoring for five services alone, as a data scientist rather than a systems
administrator, with no allocated hours. He asked for:

- the right signals to the right place;
- not alerts everywhere, not no alerts, and not wrong alerts;
- no set of websites to remember to check.

### Why now

ADR-051 §4 accepted two vendors as "a compromise, not an architecture". It named "a third repo needs
monitoring" as a reason to revisit, because "the platform should decide once, not three times". On
2026-12-07 all five VIEWS services were brought under one alerting plan, so that trigger has fired.

---

## Decision

### 1. Every alert from this repository goes to one mailbox, and nowhere else

Both alerts email `simmaa.alerts@gmail.com`, a mailbox that receives alerts and nothing else. No
alert from this repository goes to the work address.

- **healthchecks.io:** exactly one email integration, to the alerts mailbox. Periodic reports and
  reminders are off, because they go to the login address rather than to the integration.
- **Better Stack:** the operator's account email is the alerts mailbox. On the free plan Better
  Stack emails only the primary responder. Sending to any other address needs a paid plan: the app
  showed "Upgrade your account to send incident notifications to external e-mail addresses" when
  this was tried on 2026-12-07.
- **One recipient for now.** There is no second person until governance is in place (operator,
  2026-12-07).

How each vendor is configured is recorded in `docs/guides/monitoring.md`,
`docs/guides/hetzner_deployment_guide.md` §4.6 and `docs/guides/server_operations.md` (PR #714).

### 2. Two vendors stay, because both reach the same mailbox

ADR-051's split stands for this repository:

- **healthchecks.io keeps the heartbeat.** Only it has a `/start` signal, and that signal is what
  catches a run killed halfway (C-317).
- **Better Stack keeps the poll** of the status page.

This answers ADR-051 §4's trigger for this repository. The cost ADR-051 named was "two dashboards,
for one operator", and the failure it feared was a miss caused by watching two places. Neither
applies once both vendors send to one mailbox, because no dashboard is checked routinely. A
dashboard is opened only when an alert names it.

Whether the VIEWS services as a whole keep two vendors is for
`[platform alerting ADR: ADR-TBD]`. This repository does not decide that.

### 3. The freshness check stays, and its finding is to reach the mailbox

`serving-freshness.yml` is kept (operator, 2026-12-07). It is the only check that sees old or
degraded data after a pipeline run that **succeeded**:

- the heartbeat sees only a run that failed or never ran;
- Better Stack sees only whether the status page loads.

Removing it would leave that case without any alert. On 2026-12-07 it had never opened its issue,
and its last 30 runs were green.

Its finding must reach the alerts mailbox rather than an unassigned GitHub issue (operator,
2026-12-07, after review). How it does so is **not** decided here. It is #715, which proposes that
the job report to a healthchecks.io check of its own and stop opening issues.

### 4. Each check is named for its service and what it checks

The name has the form `<service> - <what it checks>`. This repository's Better Stack monitor is
`views-datafactory - status page answers`. A monitor and a heartbeat never share a name, because
Better Stack shows them on separate pages and the same name caused confusion on 2026-12-07.

### 5. The mailbox's address may appear in this repository's public files

It is written in the guides and in issue #713 (operator, 2026-12-07). The views-crafdapi public
repository deliberately leaves it out. The operator was not sure which is better. This is to be
revisited if the mailbox starts receiving spam.

### Out of scope

- Any decision for another repository.
- Whether the VIEWS services keep two vendors overall: `[platform alerting ADR: ADR-TBD]`.
- How the freshness finding reaches the mailbox: #715.
- The pipeline's own failure email: #717. See Consequences.
- A second recipient: deferred until governance is in place.
- Sorting rules and an automated weekly review in the mailbox. Those are mailbox settings, not this
  repository.

---

## Rationale

- **One place, used for nothing else.** Alerts that come too often get skimmed, and real ones are
  missed (Beyer et al. 2016, *Site Reliability Engineering*, ch. 6). Ours were mixed into the work
  inbox and were skimmed.
- **Aim for one alert per incident** (Beyer et al. 2016, ch. 11). A daily repeat of the same issue
  comment was ignored in the sister repositories for weeks: 28 days in one case and 57 comments in
  another (read: the alerts report, §2.3).
- **Check what users receive, not only that the service answers.** A service can answer while
  serving the wrong content (Beyer et al. 2016, ch. 6). That is why the freshness check is kept even
  though it is the noisiest of the three by design.
- **An alert counts only once it has been seen to arrive.** An alert path that is never exercised
  fails silently (Beyer et al. 2018, *The Site Reliability Workbook*, ch. 4). This applies to the
  healthchecks.io path, which has not been tested since its integration moved (see Consequences).
- **Keep the parts swappable.** The rules name no tool, so either vendor, or the mailbox itself, can
  be replaced without changing the rest (Beyer et al. 2018, ch. 4, "Prefer Loose Coupling"). Moving
  the mailbox means changing two fields: the Better Stack account email and the healthchecks.io
  integration.
- **Free plans only.** This is the operator's constraint (money). It rules out Better Stack's
  "Outgoing e-mails" and choosing who is on call.

---

## Considered Alternatives

| Alternative | Why not chosen | Revisit when |
|---|---|---|
| Remove `serving-freshness.yml`, as #713 first proposed | It is the only check on data after a successful run. It had opened no issue, so it was not noise. | Another check covers stale data after a successful run. |
| Move everything to healthchecks.io | It cannot poll an address, so the status-page check would be lost (views-faoapi and views-crafdapi ADR-032, gate G1, as of 2026-12-07). | — |
| Move everything to Better Stack | It loses `/start`, and with it C-317's mitigation (ADR-051). | ADR-051 §4's triggers. |
| Forward alerts from the work inbox with a mail rule | It routes alerts through the work inbox, and one alert could land in up to three inboxes. | — |
| Better Stack "Outgoing e-mails", or a second Better Stack user as recipient | The first is paid. The second receives nothing, because only the person on call is emailed, and choosing who is on call is paid. | A paid plan. |
| A shared address such as views-alerts@prio.org | Right once there are several maintainers. Today there is one. | A second maintainer. |
| Let Better Stack check a file the models download, not only the status page | Proposed, not decided. The files need the server's login, so the credential would be stored in Better Stack, which the status-page monitor avoids today (ADR-051, Consequences). | The credential question (#670) is settled. |

---

## Consequences

**Positive**

- Every alert from this repository has one destination, and that destination holds nothing else.
- The two-vendor cost ADR-051 named, "two dashboards for one operator", no longer requires watching
  two places.
- The guides describe the setup as it is (PR #714).

**Negative, and accepted**

- **One recipient.** If the operator misses an alert, nobody else sees it. This departs from the
  views-faoapi and views-crafdapi ADR-032 gate G3 (as of 2026-12-07). Their changes are
  `[views-faoapi ADR-032 amendment: TBD]` and `[views-crafdapi ADR-032 amendment: TBD]`.
- **The mailbox is also the Better Stack login.** Losing it also locks the operator out of Better
  Stack. Two-factor login is on, and its recovery codes are stored (operator, 2026-12-07).
- **The address is public** here (Decision §5).

**Known gaps at the time of writing**

- **The healthchecks.io path has not been fired by hand since its integration moved.** The test of
  2026-12-07 was a Better Stack incident. The proposal's rule of a monthly test on a fixed date would
  cover it; that rule belongs to `[platform alerting ADR: ADR-TBD]`.
- **The freshness finding still becomes an unassigned issue** until #715 is done.
- **The pipeline's own failure email is a dead second path.** `on_failure` in `refresh_pipeline.sh`
  mails `$ALERT_EMAIL` when a `mail` command exists. The server has none (checked 2026-12-07), so it
  has never sent anything. If one were ever installed, the same failure would arrive twice,
  possibly at the work address. #717 decides whether to remove it or point it at the mailbox.

---

## References

- ADR-018 (operational resilience), ADR-051 (two monitoring mechanisms; §4 is amended here).
- C-317 (`/start` is load-bearing), C-335 (the serving-path gap ADR-051 closed).
- #713 and PR #714 (guides), #715 (freshness finding to the mailbox), #716 (this ADR), #717
  (`ALERT_EMAIL`).
- The proposal "Alerts across the VIEWS services" (Claude Docs), and the alerts report of 2026-12-07
  written in views-publicapi. Both are the record of how the platform-wide plan came about. Neither
  is tracked by this ADR.
- As of 2026-12-07, not tracked: views-faoapi ADR-032 and views-crafdapi ADR-032 (Better Stack for
  the APIs; gate G1 rules out healthchecks.io for polling; gate G3 asks for two recipients), and
  views-crafdapi ADR-041 (GitHub raises no operational alarms).
- Beyer, Jones, Petoff & Murphy (eds.), *Site Reliability Engineering* (2016), ch. 6 and ch. 11.
  Beyer, Murphy, Rensin, Kawahara & Thorne (eds.), *The Site Reliability Workbook* (2018), ch. 4.
