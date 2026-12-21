# Server Quick Reference

Copy-paste commands for the Hetzner server. For explanations, see `server_operations.md`.

```
ssh <your-user>@204.168.219.108
```

All commands below assume you are on the server.

---

## Deploy a new version

**All four blocks. Step 1 alone is not a deploy (C-343)** — the pipeline's own
`git checkout` is to the tag pinned in `~/.views-deploy-tag`, so a change merged
to `development` lands on **no** run until that file names a tag containing it,
and `uv sync` never runs at all.

> This sentence read *"lands a change to `refresh_pipeline.sh` one run later"*
> until 2026-11-22. That is what would happen if the checkout tracked a branch;
> it tracks a pinned tag, so the change lands never, not later. The wrong
> version of this sentence is why the source-parity step did not run on the
> 2026-11-22 release — #638.

```bash
# 1. Set version
sudo -u views-deploy bash -c 'source ~/.profile && echo v1.2.6 > ~/.views-deploy-tag'

# 2. Pull and checkout (git checkout -- uv.lock discards platform-local lock changes)
sudo -u views-deploy bash -c 'source ~/.profile && cd ~/views-datafactory && git fetch --tags && git checkout -- uv.lock && git checkout v1.2.6'

# 3. Sync dependencies
sudo -u views-deploy bash -c 'source ~/.profile && cd ~/views-datafactory && uv sync'

# 4. Verify — all three must name the same version.
#    Every path goes inside bash -c: a bare ~ is expanded by YOUR shell
#    before sudo runs, so it reads your home, not views-deploy's.
sudo -u views-deploy bash -c 'cat ~/.views-deploy-tag'
sudo -u views-deploy bash -c 'cd ~/views-datafactory && git describe --tags --exact-match 2>/dev/null || git log --oneline -1'
sudo -u views-deploy bash -c 'ls ~/views-datafactory/.venv/lib/python*/site-packages | grep views_datafactory'
```

A **rollback is a deploy**: same four blocks, previous tag.

**The run refuses an older tag unless told to (#681).** Before any work, the
monthly run compares the tag in `~/.views-deploy-tag` with the newest release
tag (`vX.Y.Z`, compared in version order) and stops through the failure path,
heartbeat included, if the file names an older one. Its message names both tags
and the command that fixes it. For a deliberate rollback, set the override for
that run only, and run it as any run is run (inside tmux, logged; see "Run the
pipeline" below):

```bash
tmux new -s pipeline
sudo -u views-deploy bash -c 'source ~/.profile && cd ~/views-datafactory && VIEWS_ALLOW_OLD_TAG=1 bash scripts/refresh_pipeline.sh 2>&1 | tee -a logs/refresh.log'
```

A release withdrawn by deleting its tag on GitHub stops counting as the newest
one on the next run: the gate fetches with `--prune-tags`.

The run's log line and `logs/pipeline_duration.json` record that the override
was used (`deploy_tag_override: true`) and which release was newest. A tag that
is not a release tag, or not found after `git fetch --tags`, is refused even
with the override.

**After a release that adds a published field, the next run re-exports in full.**
Since #671 the ADR-041 skip gate also reads the store's combined metadata
(`.zmetadata`) whenever the digests say "skip". A store that lacks a field
the running release publishes, or whose published viewpoint declarations
differ from what assembly carried, is exported again instead of skipped
(`why_store_metadata_is_stale` in `export_zarr.py`). So the first monthly run
after a release that adds a published field re-exports in full, which took
about five hours on 2026-10-16 — expected, once.

## Run the pipeline

**Start tmux first. Not optional.** The run takes about six hours and SSH will
drop inside that window; without a multiplexer the drop sends SIGHUP and kills
the run. This is not hypothetical — see the note below.

**Expect ~7.5 hours, and do not kill a run for "taking too long".** Two
measured runs: **7h25m** (26,708s) on 2026-10-21 with assembly running, and
**5h50m** (21,007s) on 2026-10-16 with assembly cached. The zarr export alone
runs for roughly five hours and prints nothing at all while it works — a silent
terminal is the normal state, not a hang.

| Step | Time | Note |
|------|------|------|
| Harvest → consolidate → viewpoint → compile | ~43 min | all sources, most cached |
| Assemble grid | ~45 min | skipped when inputs are unchanged (ADR-041) |
| **Export zarr** | **4h56m–5h07m** | 17,774s / 18,427s for a 3.1 GB store — two runs |
| Export parquet | ~12 s | 29.5M rows |
| Health check + consumer contract | <1 min | |
| **Source parity (step 14)** | **~3 min** | reads the served store once per year per violence type |

### If step 14 fails

Step 14 is `verify_source_parity.py`. It compares our served totals against
our own harvested copy of the annual UCDP release, held in the consolidated
store, per year and per violence type. It cannot see an event our download
never received, because that event is missing from both sides; the exact count
check in `fetch_paginated` catches a short download instead (#850).

**What a failure means.** For a settled year the two should be exactly equal. A
**negative** remainder means we serve fewer deaths than our copy of the release holds —
a dropped release or a filter nobody meant to apply. A **positive**
remainder means we serve deaths UCDP did not — the signature of the 2026-11-17
defect, where events UCDP had withdrawn were still being published.

**What it does not mean.** It does not mean the newest release was fetched. A
short harvest and a release that does not exist look identical from here; that
gap is tracked separately.

**Do not widen the tolerance.** The first end-to-end run of this check reported
108 of 108 totals as failures against a store that was fine, because the script
double-counted a release that sits in the store under two harvest vintages. The
answer was to find that cause, not to raise a threshold. Any failure here is a
finding until someone has read the numbers.

Run it by hand, on the server, to see the table:

```sh
sudo -u views-deploy bash -c 'source ~/.profile && cd ~/views-datafactory && uv run python scripts/verify_source_parity.py --skip-last-year'
```

**The export's share of the run is not a constant — do not plan with one.** It
depends entirely on whether assembly ran:

| Run | Export | Pipeline | Export share | Assembly |
|---|---|---|---|---|
| 2026-10-21 | 17,774s | 26,708s | **67%** | ran |
| 2026-10-16 | 18,427s | 21,007s | **88%** | skipped (ADR-041) |

The earlier "88% of the run" described the cached-assembly case only. The export
cost itself is stable: 3.5% apart across the two runs.

The assembly figure is ADR-041's; the rest are measured. **Plan with the larger
duration**, not the smaller — an under-estimate is what tells you a healthy run
is hung. Breakdown and what it does *not* explain:
`reports/investigation_zarr_export_cost/findings.md`.

```bash
# 1. ALWAYS start tmux first
tmux new -s pipeline

# 2. Then run, INSIDE tmux (output streams to terminal + logs to file)
sudo -u views-deploy bash -c 'source ~/.profile && cd ~/views-datafactory && bash scripts/refresh_pipeline.sh 2>&1 | tee -a logs/refresh.log'

# Detach:   Ctrl-b then d          Reattach: tmux attach -t pipeline
# Confirm you are inside tmux: a status bar sits at the BOTTOM of the
# terminal, e.g. "[pipeline] 0:sudo*". The shell prompt does NOT change,
# so the prompt alone never tells you.
```

> **2026-10-16: a run was killed this way.** `client_loop: send disconnect:
> Broken pipe` ended a foreground run after the 37 GB assembly had completed
> but before the zarr export. Nothing was corrupted — assembly renames from
> `grid.npy.tmp`, so `grid.npy` was whole, and `.exports_required` recorded the
> owed export — but `grid.zarr` was left three weeks stale while `grid.npy` was
> current, and the work had to be re-run. The lock needs no cleanup (`flock` is
> released by the kernel when the process dies), but the `/start` heartbeat ping
> is left dangling and healthchecks.io will flag it at the ~24h grace timeout.

```bash
# Force re-fetch: delete data first, then run normally
# (there is no --force flag; the pipeline skips existing data by default)
```

## Nuke and rebuild

```bash
# Delete all data
sudo -u views-deploy bash -c 'rm -rf ~/views-datafactory/data/*'

# Then run the pipeline with --force (see above).
# With the ACLED files gone, the harvest stops at step 1 before any
# request (#817): ACLED asked us not to fetch every year unasked. Write
# to ACLED first, then start the pipeline with ACLED_SEVERAL_PAST_YEARS=1.
```

## Verify data

```bash
# Check assembled grid totals
sudo -u views-deploy bash -c 'source ~/.profile && cd ~/views-datafactory && uv run python3 -c "
import numpy as np, json
grid = np.load(\"data/assembled/grid.npy\", mmap_mode=\"r\")
features = json.loads(open(\"data/assembled/feature_names.json\").read())
for i, name in enumerate(features):
    if name.startswith(\"ged_\"):
        print(f\"{name}: {grid[:,:,:,i].sum():,.0f}\")
"'
```

**These totals changed in v1.18.0 and the old ones will read a healthy run as
broken.** ADR-053's amendment of 2026-11-10 moved production to the
`kgi_kti_activity` profile, which stops *dropping* UCDP events located only to
an admin-1 region or a country and distributes them instead. That recovers
43,933 events carrying 785,626 fatalities, so every `ged_*_best` total rises.
**The switch adds deaths; it does not only move them.**

| Feature | Before v1.18.0 | Projected from v1.18.0 | **Measured, served** | vs projection |
|---------|---------------:|-----------------------:|---------------------:|-------:|
| `ged_sb_best` | ~1,956,320 | ~2,557,600 | **2,682,440** | +4.9% |
| `ged_ns_best` | ~285,346 | ~406,500 | **419,701** | +3.2% |
| `ged_os_best` | ~1,232,241 | ~1,294,800 | **1,302,065** | +0.6% |

The "before" column is as of v1.2.7, UCDP GED v25.1, verified 2026-04-26. The
"projected" column came from a 2026-11-06 full build under the new profile,
whose parity build reproduced the "before" column to within 0.01%.

**The "measured" column replaces the projection and is what a healthy run should
reproduce.** Read 2026-11-22 from the served store at
`http://204.168.219.108/grid.zarr` through `load_dataset` — the consumer entry
point, not a build-time readback — summing years 1989–2026 of the artifact the
2026-11-22 pipeline run built. Each lands above its projection by a few percent,
which is the fresher-harvest drift the projection's own note predicted;
`ged_os_best` is within 0.6%.

The previous measurement, taken 2026-11-21 against the artifact of the run
before, read 2,671,067 / 417,786 / 1,300,819. The rise is a fresher harvest, not
a change in code: no commit between v1.19.0 and v1.20.0 touches `src/`.

Re-measure and replace at the next release rather than carrying this forward: a
figure that was measured once and then quoted for three releases is a projection
again, with a measurement's authority.

If a run comes in near the "before" column after v1.18.0, that is the signal
worth chasing: it means the viewpoint was built under the old profile, or the
compile step read a stale viewpoint parquet.

The script also prints `ged_sb_count`, `ged_ns_count`, `ged_os_count`
— compare against prior runs rather than a fixed reference value.

## Publish the reference tables

The grid serves `gaul0_code`, `gaul1_code` and `gaul2_code` as bare integers.
Nothing else served explains them, so a consumer who installs nothing cannot
turn 223 into "Afghanistan". `export_reference_data.py` writes the keys as CSV
from the already-harvested GAUL tables.

CSV, not parquet, on purpose: these are keys, and their job is to be readable
by anything — including `grep`.

```bash
# 1. Once only — create the served directory, owned by the service account
sudo install -d -o views-deploy -g views-deploy /srv/views-data/reference
```

Since #678 the monthly run generates the set itself, in step 11, right
after the zarr export: from the region definitions tracked in
`region_definitions/`, and with `index.json` carrying the `contract_version`
and `build_commit` of the store it was made with. Step 2 is only for
regenerating it between runs.

```bash
# 2. Generate straight into it (needs data/raw/gaul_admin, from harvest_gaul.py, and the exported store)
sudo -u views-deploy bash -c 'source ~/.profile && cd ~/views-datafactory && uv run python scripts/export_reference_data.py --store data/assembled/grid.zarr --output-dir /srv/views-data/reference'
```

```bash
# 3. Verify from your laptop — no package, not even Python
curl -s -n http://204.168.219.108/reference/gaul0_countries.csv | grep -E '^223,'
```

**No symlink.** `grid.zarr` and `status.html` are served
through links because the pipeline reads them back from under `data/` — the
ADR-041 export-skip gate reads the zarr store — so they must live there.
Nothing reads the reference tables back, and the script takes `--output-dir`,
so it writes to the served path and there is no link to go stale.

That is Nygard's own argument. *Release It!* §17.4, under "Configuration":
"If you make the log file locations configurable, the administrator can just
set the right property to locate the files. If you don't make the location
configurable, then they'll probably relocate the files anyway... On UNIX
systems, symlinks are the most common workaround." A workaround for a
non-configurable path. This path is configurable, so there is nothing to work
around.

`verify_server_hardening.py` checks that `/srv/views-data/reference` exists,
is a real directory and is owned by the service account — see `SERVED_DIRS`.
A forgotten step fails a check instead of being found by a consumer.

That last command must print `223,Afghanistan,AFG`. If it prints nothing, the
symlink or the generation step did not happen.

Twelve files are written:

| File | Rows | What it is |
|---|---:|---|
| `gaul0_countries.csv` | 256 before `contract_version` 1.2.0; from 1.2.0 on, the countries with a cell (257 with the corrected labels) plus those with events and no cell; `index.json` gives the count | country code → name → ISO3 |
| `gaul1_admin1.csv` | 2,551 before 1.2.0; from 1.2.0 on, the units with a cell (2,611) plus those with events and no cell; `index.json` gives the count | admin-1 code → name |
| `gaul2_admin2.csv` | 15,890 | admin-2 code → name |
| `macro_regions.csv` | 268 | which countries each macro-region claims |
| `region_land.csv` | 64,818 | the cells of `land`, each with its `gaul0_code` (-1 where the cell has no country) |
| `region_land_gaul.csv` | 64,742 | the cells of `land_gaul`, each with its `gaul0_code` |
| `region_gaul_coded.csv` | 95,578 | every cell GAUL gives a country, land or not, each with its `gaul0_code` (ADR-057) |
| `region_africa_me_legacy.csv` | 13,110 | |
| `region_africa_me_gaul.csv` | 13,105 | |
| `country_month.csv` | 92,112 on the 2026-12-01 store (202 countries × 456 months, over `land_gaul`); more from 1.2.0 on, see `index.json` | each extensive feature per country and month. Population and built-up area are summed over the cells of the declared region, `gaul_coded` since #723 (ADR-057). The UCDP and ACLED columns count each event for its own country (ADR-058, `contract_version` 1.2.0), and a country with events and no cell has a row |
| `admin1_month.parquet` | about 1.16 million before 1.2.0 (2,550 admin-1 units × 456 months); from 1.2.0 on, 2,611 units with a cell plus those with events and no cell, times the months; see `index.json` | each extensive feature per GAUL admin-1 unit and month, made as `country_month.csv` is (cell sums, and events counted for their own unit); Parquet (zstd), about 11 MB; keyed by `month_id`, `gaul1_code` and `gaul0_code`, and the build refuses to publish it unless it sums to `country_month.csv` |
| `index.json` | — | names the others, so a consumer can discover them |

`global` is **not** written: it is every cell, 1 to 259,200. Since #669 one
country's land cells are a filter on `region_land_gaul.csv`, with the code
from `gaul0_countries.csv`, and one macro-region's are a filter on the codes
`macro_regions.csv` lists. The `gaul0_code` in the region files is read from
the exported store, so it is the grid's own; the run refuses if the region
definitions and the store disagree about which land cells have a country.

`region_land.csv` and `region_land_gaul.csv` list **PRIO-GRID land cells
only**. `region_gaul_coded.csv` lists every cell GAUL gives a country, land
or not, and it is what `country_month.csv` adds up (ADR-057). The package's
`load_region_pgids("<country>")` returns every grid cell with that country's
code, which is the `region_gaul_coded.csv` set for that country (#590).

**`index.json` also states three things about country coding that surprise
people** — small states with no cells at all, contested places folded into the
recognised state, and disputed units kept separate from the country claiming
them. See issues 659, 660 and 341. `macro_regions.csv` carries the first of
those as data: a row with an empty `gaul0_code` is a country the macro-region
claims and the grid does not have.

Re-run step 2 after any GAUL re-harvest. Step 1 is once only.

## Build identity on the served store

Every export writes which release built the store into its metadata:
`build_tag`, `build_commit` and the other `build_*` fields, with
`build_identity_source: "export"` (`resolve_build_identity` in
`datafactory_provenance`). There is nothing to run by hand.

```bash
# Verify from your laptop
curl -fsS -n http://204.168.219.108/grid.zarr/.zmetadata | python3 -c "import json,sys; a=json.load(sys.stdin)['metadata']['.zattrs']; print({k: v for k, v in a.items() if k.startswith('build_')})"
```

A correct result shows `build_tag` as the deployed release (for example
`v1.22.0`, not `None`) and `build_identity_source` as `export`. `-f` makes a
missing credential fail as an HTTP 401 instead of a JSON error that looks like
a broken store.

On 2026-11-30 the identity was stamped onto the store exported on 2026-11-22
by a one-off script, because that store predated the feature. The stamp
reached `.zattrs` but not `.zmetadata`, so readers that open the store with
xarray, which reads `.zmetadata`, never saw it. The export of 2026-12-02 wrote the identity itself, and the
script was deleted on 2026-12-04 (#682).

## Check health

```bash
# Per-source freshness + export SLO (run after any pipeline run)
sudo -u views-deploy bash -c 'source ~/.profile && cd ~/views-datafactory && uv run python scripts/check_health.py'
```

## Check status

```bash
# Every path goes inside bash -c — see the note in step 4 above.

# Version the server is CONFIGURED to run (intent, not evidence —
# use all three checks in §"Deploy a new version" step 4 to confirm)
sudo -u views-deploy bash -c 'cat ~/.views-deploy-tag'

# Last run duration
sudo -u views-deploy bash -c 'cat ~/views-datafactory/logs/pipeline_duration.json'

# Last failure. The fallback is INSIDE bash -c on purpose: outside it, an
# unreadable path makes `cat` fail and the || branch print "No recent
# failure" — a permission error reported as good news.
sudo -u views-deploy bash -c 'cat ~/views-datafactory/logs/pipeline_failure.json 2>/dev/null || echo "No recent failure"'

# Raw data size
sudo -u views-deploy bash -c 'du -sh ~/views-datafactory/data/raw/*/'

# Zarr metadata (from laptop)
curl -s -n http://204.168.219.108/grid.zarr/.zattrs | python3 -m json.tool
```

## Troubleshooting

```bash
# "uv: command not found" → you forgot source ~/.profile
# Always start with: source ~/.profile &&

# "Permission denied" → you forgot sudo -u views-deploy
# Always prefix with: sudo -u views-deploy bash -c '...'

# Check if symlinks are intact
sudo -u views-deploy ls -la /srv/views-data/

# Recreate broken zarr symlink
sudo ln -sf /home/views-deploy/views-datafactory/data/assembled/grid.zarr /srv/views-data/grid.zarr
```

### The run stopped at a check of ADR-058

From `contract_version` 1.2.0 the monthly run has five checks that stop it. Each prints `FAIL` or `ERROR` with the first case. A check at step 1 or 3 stops the run before anything is published: the store and the reference set stay as the previous run left them. A check in step 11 stops it after the new store was put in place: the new store is then served beside the previous run's reference set, and the reader's `country_month` output refuses that pair until a run completes.

| Step | Check | It stops when | First thing to look at |
|---|---|---|---|
| 1 | `verify_gaul_assignment.py`, straight after the cell labels are written | a cell's country or admin-1 unit is not the one covering most of the cell, recomputed from GAUL's level-1 file | GAUL was re-downloaded in another version, or the label generator changed. The label tables in `data/raw/gaul_admin/` are already written when this stops: do not continue from a later step by hand |
| 3 and ACLED | `verify_event_units.py` | a coordinate's country or admin-1 unit differs from a recomputation from GAUL's level-1 file | the same |
| 3 and ACLED | `verify_event_countries.py` | too many events lie in another country than the source's own country field says (bounds: UCDP 6%, ACLED 4%), or too many have no unit | a change in the source's coordinates or country names |
| 11 | the reference export: monthly totals | the compiled unit tables do not add up to the store for some month and feature | a compile that did not finish, or `data/compiled/` from another run |
| 11 | the reference export: `verify_country_table.py` | a value of the country or admin-1 table differs from a plain sum over the event file | the export or the compiler changed what a feature means |

In a run that completes, the store is also put in place some minutes before the reference set. In that window the reader's `country_month` output refuses, because the two do not match yet.
