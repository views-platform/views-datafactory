#!/usr/bin/env bash
# Full pipeline refresh — harvest, compile, export.
#
# Usage:
#   bash scripts/refresh_pipeline.sh
#
# This script runs the entire data pipeline end-to-end:
#   0.  Pre-flight checks (credentials, disk space)
#   1.  Harvest raw data from UCDP, PRIO-GRID, GAUL, ACLED, GHS-POP, GHS-BUILT-S, V-Dem, SHDI
#   2.  Consolidate UCDP sources into event store
#   3.  Build viewpoint (survivorship + distribution + filtering)
#   4.  Compile UCDP grid
#   5.  Compile ACLED grid (consolidate + viewpoint + compile)
#   6.  Compile GHS-POP grid (viewpoint + compile, no consolidation)
#   7.  Compile GHS-BUILT-S grid (viewpoint + compile, no consolidation)
#   8.  Compile V-Dem grid (viewpoint + compile, no consolidation)
#   9.  Compile SHDI grid (viewpoint + compile, no consolidation — ADR-036)
#  10.  Assemble all features (UCDP + ACLED + GHS-POP + GHS-BUILT-S + V-Dem + SHDI + static + admin)
#  11.  Export to consumer formats (zarr, reference tables)
#  12.  Run health check
#  13.  Verify consumer contract — freshness + plausibility (#323)
#
# Status page (EXIT trap):
#   generate_status.py runs on exit — success or failure — via
#   trap EXIT. This ensures the status page reflects the pipeline's
#   final state even when a step crashes (C-237).
#
# Deployment gate:
#   Before running any steps, the script reads ~/.views-deploy-tag
#   to find which tagged release to run (e.g., "v1.1.0"). It then
#   checks out that exact tag, so the PYTHON the pipeline invokes is a
#   specific, tested version — not whatever happens to be on a branch.
#   It does NOT make that true of this shell script or of the installed
#   dependencies; see "DEPLOYING IS NOT ONE STEP" below before relying
#   on it.
#   If the file is missing, empty, or the tag doesn't exist, the script
#   stops immediately (fail-loud, ADR-011). See ADR-022 for rationale.
#   Since #681 the tag must also be the newest release tag (vX.Y.Z, in
#   version order); an older one stops the run unless VIEWS_ALLOW_OLD_TAG=1
#   is set for that run, a deliberate rollback. A branch, a commit or a
#   non-release tag is refused even then. Every one of these refusals goes
#   through the failure path, heartbeat included.
#
#   STEP LABELS: "N/14" means step N of a run whose LAST step is 14.
#   Pre-flight is step 0, so there are fifteen numbered steps and the
#   denominator is the final step's number, not a count. The run is
#   over when you see 14/14. Do not "fix" the denominator to 15: the
#   quickref and ADR-040 both name source parity as step 14, and a
#   last label reading 14/15 is what makes a finished run look one
#   step short. Until 2026-11-22 the last label was 13/14, which
#   promised a step that did not exist in the deployed tag — see #638.
#
#   DEPLOYING IS NOT ONE STEP. This comment used to say "to deploy a
#   new version: update ~/.views-deploy-tag" and that is WRONG — it is
#   what left the server on v1.10.0 for five days while the tag file
#   said v1.11.0 and views-frames stayed at the frozen 1.0.0 (C-343,
#   observed 2026-08-08). Two reasons the checkout below does not save
#   you:
#     1. the checkout is to the PINNED TAG named in
#        ~/.views-deploy-tag, so a change merged to development takes
#        effect on NO run at all until somebody writes a new tag into
#        that file. bash having already buffered THIS FILE is a second
#        reason it cannot land on the current run; the pinned tag is
#        the reason it cannot land on any later one either.
#        Corrected 2026-11-22: this said "takes effect only on the
#        NEXT run — one month away on a monthly cron", which is what
#        "one run later" would mean if the checkout tracked a branch.
#        It does not. That sentence predicted that step 14 would run
#        on the following cron; no tag contained it, so it could not.
#        See #638.
#     2. `uv sync` never runs, so a dependency change never lands at
#        all, no matter how many times the pipeline runs.
#
#   Deploy — and roll back — with ALL FOUR BLOCKS in
#   docs/guides/server_quickref.md §"Deploy a new version": the tag
#   file, then the git fetch/checkout, then `uv sync`, then the
#   verification that all three name the same version. Deliberately not
#   repeated here: two copies of a procedure drifting apart is what
#   C-343 IS, and a fix that adds a third copy would be the same bug.
#   This comment said THREE until 2026-10-20, five weeks after the
#   fourth block was added — a count is a copy too, which is exactly
#   the drift the sentence above warns about.
#   **If this comment and the quickref ever disagree, the quickref
#   wins.** See docs/guides/hetzner_deployment_guide.md for full detail.
#
# Requires:
#   - ~/.views-deploy-tag file containing the newest release tag (vX.Y.Z),
#     or an older one with VIEWS_ALLOW_OLD_TAG=1 set for the run
#   - UCDP_API_TOKEN environment variable
#   - ACLED_USERNAME and ACLED_PASSWORD environment variables
#   - Internet access (for UCDP, PRIO-GRID, GAUL, ACLED APIs)
#   - uv installed
#
# The script stops on first error (set -e). Check output for
# which step failed. Each step writes provenance to provenance/.
#
# For cron:  0 0 21 * * cd /path/to/views-datafactory && bash scripts/refresh_pipeline.sh 2>&1 | tee -a logs/refresh.log
# Manual:    sudo -u views-deploy bash -c 'source ~/.profile && cd ~/views-datafactory && bash scripts/refresh_pipeline.sh 2>&1 | tee -a logs/refresh.log'

set -euo pipefail

# ---- Environment ----
# Cron runs with minimal PATH; ensure uv and cargo binaries are available.
export PATH="$HOME/.cargo/bin:$HOME/.local/bin:/usr/local/bin:$PATH"

# REFERENCE_DIR: where step 11 writes the served reference set (#678).
# Defaults to /srv/views-data/reference, the directory the deployment
# guide creates. Set it to run this script anywhere else.

# Source env vars (UCDP_API_TOKEN, etc.) for non-interactive shells.
# .bashrc exits early when PS1 is unset (non-interactive), so env vars
# defined after that guard are unreachable. Use .profile instead.
if [ -f "$HOME/.profile" ]; then
    set +u
    # shellcheck source=/dev/null
    source "$HOME/.profile"
    set -u
fi

# ---- Failure notification ----
# On any step failure, write a machine-readable sentinel and
# optionally send email (if mail is configured and ALERT_EMAIL set).
ALERT_FILE="logs/pipeline_failure.json"
CURRENT_STEP="init"

on_failure() {
    local exit_code=$?
    mkdir -p logs
    echo "{\"timestamp\": \"$(date -Iseconds)\", \"exit_code\": $exit_code, \"step\": \"$CURRENT_STEP\"}" > "$ALERT_FILE"
    echo
    echo "PIPELINE FAILED at step: $CURRENT_STEP (exit code $exit_code)"
    echo "Failure logged to $ALERT_FILE"
    if [ -n "${ALERT_EMAIL:-}" ] && command -v mail &>/dev/null; then
        echo "Pipeline failed at $CURRENT_STEP on $(hostname). Check logs/refresh.log" | \
            mail -s "VIEWS pipeline failure $(date -Iseconds)" "$ALERT_EMAIL"
    fi
    # Immediate dead-man alert (C-131): the success ping at the end
    # of the script never fires on failure, so healthchecks would
    # only alert at the next missed schedule (up to the grace
    # period). /fail flips the check to failing right now. The
    # || true guard must stay — an unreachable monitoring service
    # must never mask the original exit code under set -e. It still
    # covers the whole pipeline below, because || binds looser than |.
    #
    # C-331 — the URL goes to curl on STDIN, never as an argument.
    # HEARTBEAT_URL is a capability: anyone holding it can forge a
    # success ping and silence this alert permanently. Command lines
    # are world-readable via /proc/<pid>/cmdline and four accounts
    # have shells on the box. printf is a bash BUILTIN, so no helper
    # process carries the URL in its own argv either — that is the
    # part worth re-drilling if this is ever rewritten.
    #
    # The quotes in 'url = "%s"' are load-bearing. Unquoted, curl
    # truncates the value at the first whitespace AND SENDS IT: a
    # stray space or CR in HEARTBEAT_URL would turn this /fail into
    # a plain success ping. Quoted, curl exits 3 and sends nothing,
    # which is the safe direction. Measured, not assumed:
    #   unquoted 'http://h/uuid /fail' -> parsed http://h/uuid, sent
    #   quoted   'http://h/uuid /fail' -> exit 3, nothing sent
    if [ -n "${HEARTBEAT_URL:-}" ]; then
        printf 'url = "%s"\n' "$HEARTBEAT_URL/fail" | curl -fsS --max-time 10 -K - >/dev/null 2>&1 || true
    fi
}
trap on_failure ERR

# ---- Status page (C-237) ----
# Runs on exit regardless of success or failure. The status page is
# most valuable when a step has failed — it shows which stage broke.
# || echo ensures generation failure doesn't mask the real exit code.
generate_status_on_exit() {
    echo
    echo "── Generating status page ──"
    uv run python scripts/generate_status.py \
        --output data/status.html \
        || echo "Warning: status page generation failed (non-fatal)"
    if [ -f "data/status.html" ]; then
        echo "  Status page: http://204.168.219.108/status.html"
    else
        echo "  WARNING: data/status.html not found after generation"
    fi
}
trap generate_status_on_exit EXIT

# ---- Concurrent execution guard (C-147) ----
# Taken before the deploy gate (#681). A second run started while one is
# in progress stops here, before it can fetch tags, check out another
# tag under the running one, or report a failure for a run that is
# healthy. This refusal deliberately uses a plain `exit 1`, not the
# failure path: another run holding the lock is not a failure, and a
# /fail ping here would flag the healthy run as broken.
LOCK_FILE="/var/lock/views-pipeline.lock"
exec 200>"$LOCK_FILE"
if ! flock -n 200; then
    echo "FATAL: Another pipeline run is already in progress (lock: $LOCK_FILE)"
    exit 1
fi
echo "$$" >&200
# Child writer scripts check this instead of contending with
# their own parent's flock (C-316; see pipeline_lock.py).
export VIEWS_PIPELINE_LOCK_HELD=1

# ---- Deployment gate (C-98) ----
# The pipeline only runs a specific tagged release. Operators set the
# tag in ~/.views-deploy-tag. Without this file, the pipeline refuses
# to start (fail-loud per ADR-011).
#
# Every refusal here goes through refuse_to_start, which returns
# non-zero: under set -e that fires the ERR trap, so on_failure writes
# the sentinel and pings the heartbeat's /fail. A plain `exit 1` skips
# the ERR trap, and until #681 a missing or wrong tag file stopped the
# run without telling the monitor.
CURRENT_STEP="deploy gate"
refuse_to_start() {
    echo "FATAL: $1"
    return 1
}

DEPLOY_TAG_FILE="$HOME/.views-deploy-tag"
if [ ! -f "$DEPLOY_TAG_FILE" ]; then
    echo "Create it with the newest release tag: echo 'vX.Y.Z' > $DEPLOY_TAG_FILE"
    refuse_to_start "No deploy tag file at $DEPLOY_TAG_FILE"
fi

DEPLOY_TAG=$(tr -d '[:space:]' < "$DEPLOY_TAG_FILE")
if [ -z "$DEPLOY_TAG" ]; then
    refuse_to_start "Deploy tag file is empty: $DEPLOY_TAG_FILE"
fi

# --prune-tags drops local tags that origin no longer has, so a release
# withdrawn by deleting its tag on GitHub stops counting as the newest
# one (#681); the server never makes tags of its own.
git fetch --tags --prune --prune-tags --quiet
# A tag named in the file but not pushed yet is not found here, so it
# is refused too: that is the "pinned tag newer than every fetched tag"
# case, and it fails closed.
if ! git rev-parse "$DEPLOY_TAG" >/dev/null 2>&1; then
    refuse_to_start "Tag '$DEPLOY_TAG' not found in repository"
fi

# The pinned tag must be the newest release (#681). An older one is
# refused unless VIEWS_ALLOW_OLD_TAG=1 is set for this run — a deliberate
# rollback — and then the override is recorded in the log and in
# logs/pipeline_duration.json. The check script is run from the tree as
# it is before the checkout below, so it takes effect from the run after
# the release that adds it is deployed.
DEPLOY_GATE=$(scripts/check_deploy_tag.sh "$DEPLOY_TAG")
NEWEST_RELEASE=$(sed -n 's/^newest=\([^ ]*\) .*/\1/p' <<< "$DEPLOY_GATE")
DEPLOY_TAG_OVERRIDE=$(sed -n 's/.* override=\(true\|false\)$/\1/p' <<< "$DEPLOY_GATE")
if [ -z "$NEWEST_RELEASE" ] || [ -z "$DEPLOY_TAG_OVERRIDE" ]; then
    refuse_to_start "the deploy-tag check gave no verdict: '$DEPLOY_GATE'"
fi

# uv sync writes platform-specific changes to uv.lock which blocks
# git checkout on the next deploy. Safe to discard — we never commit
# on the server.
git checkout -- uv.lock 2>/dev/null || true
git checkout "$DEPLOY_TAG" --quiet


# Start-ping (C-317): SIGKILL (OOM killer) bypasses the ERR and
# EXIT traps, so a killed run would otherwise leave no signal at
# all until the next monthly schedule lapses. The /start ping
# leaves a dangling "started" state that healthchecks flags at
# the grace timeout (~24h) instead.
if [ -n "${HEARTBEAT_URL:-}" ]; then
    # stdin, not argv — see the C-331 note in on_failure().
    printf 'url = "%s"\n' "$HEARTBEAT_URL/start" | curl -fsS --max-time 10 -K - >/dev/null 2>&1 || true
fi

PIPELINE_START=$(date +%s)
PIPELINE_START_ISO=$(date -Iseconds)

echo "========================================"
echo "VIEWS Data Factory — Pipeline Refresh"
echo "Deploy tag: $DEPLOY_TAG (newest release: $NEWEST_RELEASE, override: $DEPLOY_TAG_OVERRIDE)"
echo "Started: $PIPELINE_START_ISO"
echo "========================================"
echo

# Step 0: Pre-flight checks (credentials, disk space)
CURRENT_STEP="0/14: Pre-flight checks"
echo "── $CURRENT_STEP ──"
uv run python scripts/preflight.py
echo

# Step 1: Harvest
CURRENT_STEP="1/14: Harvest raw data"
echo "── $CURRENT_STEP ──"
uv run python scripts/harvest_ucdp.py
uv run python scripts/harvest_priogrid.py
uv run python scripts/harvest_shapefile.py
uv run python scripts/harvest_gaul.py
uv run python scripts/generate_area_majority_gaul.py \
    --data-dir data/raw/gaul_admin \
    --ledger-path provenance/gaul_admin/ingestion_ledger.jsonl \
    --supplement data/raw/gaul_admin/supplement_azores.geojson
# The labels just written, recomputed by another route: from GAUL's
# level-1 file, the country covering most of each cell and then its
# admin-1 unit (ADR-058 clause 7). A cell that differs stops the run
# before anything is built on the labels. It does not check districts,
# and it accepts either answer where two units are within one part in
# ten thousand of the cell (six cells today).
uv run python scripts/verify_gaul_assignment.py \
    --data-dir data/raw/gaul_admin \
    --supplement data/raw/gaul_admin/supplement_azores.geojson
# The ACLED harvest stops before any request when it would fetch more
# than one past year: a new server, or lost snapshots or ledger (#817).
# ACLED asked us not to fetch every year unasked. For a first harvest,
# after writing to ACLED, start this script with
# ACLED_SEVERAL_PAST_YEARS=1; a monthly run never needs it.
uv run python scripts/harvest_acled.py ${ACLED_SEVERAL_PAST_YEARS:+--several-past-years}
uv run python scripts/harvest_ghspop.py
uv run python scripts/harvest_ghsbuilts.py
uv run python scripts/harvest_vdem.py
uv run python scripts/harvest_shdi.py
echo

# Step 2: Consolidate
CURRENT_STEP="2/14: Consolidate UCDP sources"
echo "── $CURRENT_STEP ──"
uv run python scripts/consolidate_ucdp.py
echo

# ---- The UCDP allocation profile (steps 3 and 4) ----
#
# ONE name, used twice, because the two uses MUST agree and used to be two
# literals in two files. build_viewpoint.py writes to
# data/viewpoint/<profile>.parquet when given no --output, and
# compile_grid.py defaults --source to data/viewpoint/production_parity.parquet.
# So changing only step 3's --profile made step 4 recompile the PREVIOUS
# profile's parquet: the UCDP digest never moved, the ADR-041 skip logic
# correctly skipped assembly and export, and the run reported success having
# changed nothing. A variable cannot drift from itself.
#
# The profile is also still passed EXPLICITLY rather than inherited. It used
# to be omitted, which meant production's allocation policy was decided by an
# argparse default in another file, where a one-line edit could switch what
# production emits silently.
#
# kgi_kti_activity is ADR-053's recommendation composed with ADR-049's:
# activity-weighted in time, proportional in space, where_prec 4 and 6 no
# longer dropped, and no annual date_end_only override. It replaced
# production_parity on 2026-11-10 -- see ADR-053's amendment of that date for
# the decision, what it costs, and who was told. production_parity remains
# registered and reachable, and build_viewpoint.py still defaults to it, so
# VIEWSER parity is a profile rather than a thing we lost.
VIEWPOINT_PROFILE="kgi_kti_activity"
VIEWPOINT_PARQUET="data/viewpoint/${VIEWPOINT_PROFILE}.parquet"

# Each event's own GAUL country and admin-1 unit, from its coordinates
# (ADR-058): compute the table, check it from GAUL's level-1 file, build the
# viewpoint on it, then compare the events' countries with UCDP's own.
# The bound: 2.86% of events differ by their own coordinates, 9.0% by the
# label of their grid cell (measured 2026-12-14); the label rule fails it.
# 0.012% of events have no unit; such an event is in no country's total.
UCDP_EVENT_UNITS="data/crosswalks/event_units_ucdp.parquet"
GAUL_SUPPLEMENT="data/raw/gaul_admin/supplement_azores.geojson"
UCDP_MAX_COUNTRY_DISAGREEMENT="0.06"
UCDP_MAX_WITHOUT_UNIT="0.001"

# Step 3: Build viewpoint
CURRENT_STEP="3/14: Build viewpoint"
echo "── $CURRENT_STEP ──"
uv run python scripts/generate_event_units.py \
    --store data/consolidated/ucdp_store.parquet \
    --out "$UCDP_EVENT_UNITS" --supplement "$GAUL_SUPPLEMENT"
uv run python scripts/verify_event_units.py \
    --units "$UCDP_EVENT_UNITS" --supplement "$GAUL_SUPPLEMENT"
uv run python scripts/build_viewpoint.py --profile "$VIEWPOINT_PROFILE" \
    --event-units "$UCDP_EVENT_UNITS"
uv run python scripts/verify_event_countries.py \
    --viewpoint "$VIEWPOINT_PARQUET" --id-field id \
    --max-disagreement "$UCDP_MAX_COUNTRY_DISAGREEMENT" \
    --max-without-unit "$UCDP_MAX_WITHOUT_UNIT"
echo

# Step 4: Compile UCDP grid
CURRENT_STEP="4/14: Compile UCDP to PRIO-GRID"
echo "── $CURRENT_STEP ──"
uv run python scripts/compile_grid.py --source "$VIEWPOINT_PARQUET" --unit-table
echo

# Step 5: Compile ACLED grid
CURRENT_STEP="5/14: Compile ACLED to PRIO-GRID"
echo "── $CURRENT_STEP ──"
uv run python scripts/run_acled_pipeline.py --skip-to consolidate
echo

# Step 6: Compile GHS-POP grid (no consolidation — ADR-029)
CURRENT_STEP="6/14: Compile GHS-POP to PRIO-GRID"
echo "── $CURRENT_STEP ──"
uv run python scripts/run_ghspop_pipeline.py --skip-to viewpoint
echo

# Step 7: Compile GHS-BUILT-S grid (no consolidation — ADR-034)
CURRENT_STEP="7/14: Compile GHS-BUILT-S to PRIO-GRID"
echo "── $CURRENT_STEP ──"
uv run python scripts/run_ghsbuilts_pipeline.py --skip-to viewpoint
echo

# Step 8: Compile V-Dem grid (no consolidation — ADR-035)
CURRENT_STEP="8/14: Compile V-Dem to PRIO-GRID"
echo "── $CURRENT_STEP ──"
uv run python scripts/run_vdem_pipeline.py --skip-to viewpoint
echo

# Step 9: Compile SHDI grid (no consolidation — ADR-036)
CURRENT_STEP="9/14: Compile SHDI to PRIO-GRID"
echo "── $CURRENT_STEP ──"
uv run python scripts/run_shdi_pipeline.py --skip-to viewpoint
echo

# Step 10: Assemble
CURRENT_STEP="10/14: Assemble all features"
echo "── $CURRENT_STEP ──"
uv run python scripts/assemble_grid.py \
    --acled-grid data/compiled/acled \
    --ghspop-grid data/compiled/ghspop \
    --ghsbuilts-grid data/compiled/ghsbuilts \
    --vdem-grid data/compiled/vdem \
    --shdi-grid data/compiled/shdi \
    --skip-if-unchanged
echo

# Step 11: Export
CURRENT_STEP="11/14: Export consumer formats"
echo "── $CURRENT_STEP ──"
uv run python scripts/export_zarr.py --skip-if-unchanged

# The reference set (#678), regenerated from the tracked region definitions
# after every export, so the region files and their index always describe
# the store served beside them: index.json takes contract_version and
# build_commit from that store. It also writes the country-month table
# (#679) and the admin-1-month table (#725), summed from that store over the
# cells of the region declared for them in region_definitions/regions.toml
# (ADR-057); it reads GAUL's admin-1 unit list from the harvest's shapefiles.
# The UCDP and ACLED columns of both tables are counted from the compiled
# unit tables, each event for its own country and admin-1 unit (ADR-058),
# and the country table is compared with the two event files before
# anything is published.
# Written straight to the served directory,
# which the deployment guide creates; a failure here fails the run.
# Labelled as part of step 11 rather than a new step, so "N/14" and the
# step numbers the guides name stay true.
CURRENT_STEP="11/14: Export consumer formats (reference set)"
uv run python scripts/export_reference_data.py \
    --store data/assembled/grid.zarr \
    --ucdp-units data/compiled/unit_month.parquet \
    --acled-units data/compiled/acled/unit_month.parquet \
    --ucdp-viewpoint "$VIEWPOINT_PARQUET" \
    --acled-viewpoint data/viewpoint/acled_v1.parquet \
    --output-dir "${REFERENCE_DIR:-/srv/views-data/reference}"
echo

# Step 12: Health check
CURRENT_STEP="12/14: Health check"
echo "── $CURRENT_STEP ──"
uv run python scripts/check_health.py
echo

# Step 13: Consumer contract verification (#323)
# Freshness (C-313 detector) + plausibility (C-314 detector),
# checked at the consumer boundary via load_dataset(). Replaces
# verify_remote_data.py in the nightly path — that script compares
# against the operator's LOCAL grid copy and false-alarms when the
# local copy is stale (62 false MISMATCHes on 2026-07-05).
CURRENT_STEP="13/14: Verify consumer contract"
echo "── $CURRENT_STEP ──"
uv run python scripts/verify_consumer_contract.py
echo

# Step 14: Source parity (#628)
#
# The only check in this pipeline that compares our output to someone
# else's. Every other one compares a stage of ours to another stage of
# ours, which is why withdrawn UCDP events ran in the served store for
# four and a half months while ADR-040's conservation invariants held
# throughout and an external reader found it.
#
# Deliberately here and not in CI. `data/` is gitignored and CI has no
# fetch step, so a test asserting real totals would skip there -- the
# C-370 pattern, a guard that cannot fire. Branch protection also has
# enforce_admins, so anything that can fail blocks every merge.
#
# --skip-last-year because a mid-year annual release covers its newest
# year only partially, and comparing a partial year would fail for a
# reason that is not a defect. A failure here goes through on_failure
# like any other step: the sentinel file, the operator line, and the
# heartbeat /fail.
#
# It reads the SERVED store by default, not the local grid, so an
# export that wrote nothing cannot pass it (C-313).
CURRENT_STEP="14/14: Verify source parity"
echo "── $CURRENT_STEP ──"
uv run python scripts/verify_source_parity.py --skip-last-year
echo

# Success — remove any stale failure sentinel
rm -f "$ALERT_FILE"

# Optional heartbeat for external monitoring (C-131).
# Set HEARTBEAT_URL to a healthchecks.io/cronitor/uptimerobot ping URL.
if [ -n "${HEARTBEAT_URL:-}" ]; then
    # stdin, not argv — see the C-331 note in on_failure().
    printf 'url = "%s"\n' "$HEARTBEAT_URL" | curl -fsS --max-time 10 -K - >/dev/null 2>&1 || true
fi

# Record pipeline duration (C-91)
PIPELINE_END=$(date +%s)
PIPELINE_DURATION=$((PIPELINE_END - PIPELINE_START))
DURATION_FILE="logs/pipeline_duration.json"
mkdir -p logs
echo "{\"deploy_tag\": \"$DEPLOY_TAG\", \"newest_release\": \"$NEWEST_RELEASE\", \"deploy_tag_override\": $DEPLOY_TAG_OVERRIDE, \"started\": \"$PIPELINE_START_ISO\", \"finished\": \"$(date -Iseconds)\", \"duration_seconds\": $PIPELINE_DURATION}" > "$DURATION_FILE"

echo "========================================"
echo "Pipeline refresh complete"
echo "Duration: ${PIPELINE_DURATION}s"
echo "Finished: $(date -Iseconds)"
echo "========================================"
