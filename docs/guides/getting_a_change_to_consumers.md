# Getting a change to consumers

What has to happen between a merged pull request and a consumer seeing the
difference. Written because the steps exist in four separate places and the
order between them is not obvious from any one of them.

Read `server_quickref.md` for the commands and `server_operations.md` for the
explanations. This document is only the sequence and the reasons for it.

---

## Why a merge is not a deploy

The server does not track a branch. It checks out one tag, by name.

`~/.views-deploy-tag` on the server holds a single line, such as `v1.20.0`.
`refresh_pipeline.sh` reads that file, runs `git fetch --tags`, and then
`git checkout` of exactly that tag. This is ADR-022.

So a change merged to `development` reaches **no** run. Not the next run —
no run, ever, until a tag containing the change is named in that file. The
same is true of a change merged to `main` and of a tag that exists but is not
named there.

Three consequences worth stating plainly:

- Anything that must run on the server has to be released first. There is no
  way to try a new script on the box without tagging it.
- A deploy is four blocks, not one. Writing the tag file changes intent;
  the checkout and `uv sync` are what change behaviour. Doing only the first
  is the mistake recorded as C-343.
- Forgetting step 4 is no longer quiet. Since #681 the monthly run refuses
  to start when the tag file names a release older than the newest one, and
  says which tag to write. A rollback sets `VIEWS_ALLOW_OLD_TAG=1` for that
  run (`server_quickref.md`, "Deploy a new version").

## The order

| # | Step | Where | Changes what |
|---|---|---|---|
| 1 | Merge the PR into `development` | GitHub | the branch |
| 2 | Promote `development` to `main` | GitHub | the released line |
| 3 | Tag `main` and push the tag | laptop | makes a named version exist |
| 4 | Write the tag into `~/.views-deploy-tag` | server | intent |
| 5 | `git fetch --tags`, discard `uv.lock`, `git checkout <tag>` | server | the code |
| 6 | `uv sync` | server | the installed package |
| 7 | Verify the tag file, the checkout and the installed version all agree | server | nothing — it proves 4–6 |
| 8 | Run whatever the release added | server | the data or the metadata |
| 9 | Verify from a machine with nothing installed | laptop | nothing — it proves 8 |

Steps 1 to 7 are the same for every release and are in
`server_quickref.md` under "Deploy a new version". Steps 8 and 9 are whatever
the release is for.

Step 7 is not ceremony. The three can disagree: writing the tag file without
checking out leaves old code running under a new version number, and
checking out without `uv sync` leaves the old wheel installed. Each of the
three commands in that block reads a different one of the three.

## What step 8 is for the 2026-12-01 release

Three things, in this order. Commands for each are in `server_quickref.md`.

**Create the served directory.** One root command, once ever:
`install -d -o views-deploy -g views-deploy /srv/views-data/reference`.
Caddy serves `/srv/views-data`, so this is the published location, and the
service account owns it because the service account writes it.

**Generate the reference tables into it.** Since #678 the monthly run does
this in step 11, after the zarr export; by hand it is
`export_reference_data.py --store data/assembled/grid.zarr --output-dir
/srv/views-data/reference`. It writes nine files from the GAUL tables the
harvest already wrote and the region definitions in `region_definitions/`. These are the files that let a consumer
turn `gaul0_code` 223 into "Afghanistan" without installing anything.


There is deliberately **no symlink** here, although `grid.zarr`,
`dataframe.parquet` and `status.html` are all served through one. Those are
pipeline outputs that the pipeline reads back from under `data/` — the
ADR-041 export-skip gate reads the zarr store — so they have to live there
and be linked. Nothing reads the reference tables back, so they are written
where they are served. Nygard's argument in *Release It!* §17.4 is that a
symlink is "the most common workaround" for a path a program did not make
configurable; this one is configurable, so there is nothing to work around.

**Stamp build identity.** The served store records when it was exported and
not which release built it, so two people cannot show they read the same
data (#620, #632, #648). `stamp_build_identity.py` adds that to the existing
store's metadata without re-exporting, which would take five hours and
replace the data consumers are currently reading.

The stamp requires `--built-by <TAG>`, and the tag is **not** the one
deployed now. The store being served was exported on 2026-11-22. v1.19.0 was
tagged 2026-11-20 and v1.20.0 on 2026-11-24, so v1.19.0 is the release that
ran that export. Stamping it while the box is checked out at a later release
would record the later one, which would be false and which a consumer would
believe. The script therefore refuses to guess; it verifies the stated tag
exists in the repository, and `--built-by-unknown` is available when the
producing release genuinely is not known.

A stamped store is marked `build_identity_source: "stamped"` rather than
`"export"`, and leaves `build_tree_dirty` and `build_package_version` null,
because a past build's working tree and installed wheel cannot be observed
now. A store written by a pipeline run from 21 December onward carries
`"export"` and all fields, because then the running checkout really is the
producer.

## What step 9 is for that release

From a laptop with no views-datafactory installed:

```bash
curl -s -n http://204.168.219.108/reference/gaul0_countries.csv | grep -E '^223,'
curl -s -n http://204.168.219.108/grid.zarr/.zattrs | python3 -m json.tool | grep build_
```

The first must print `223,Afghanistan,AFG`. The second must print a
`build_tag`.

`-n` is not optional. Caddy requires HTTP basic authentication, so a fetch
without a credential returns 401 with an empty body — which looks exactly
like a missing file. `-n` makes curl read the credential from `~/.netrc`;
`-u` works too. A consumer needs no Python package, but it does need that
credential, and it must be told so.

If both commands work, a consumer needs no package. That is the whole point
of the release, and it is the only step that proves it.
