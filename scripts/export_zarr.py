#!/usr/bin/env python3
"""Export assembled grid to zarr store for HTTP serving.

Usage:
    uv run python scripts/export_zarr.py
    uv run python scripts/export_zarr.py --input data/assembled
    uv run python scripts/export_zarr.py --output data/zarr
    uv run python scripts/export_zarr.py --chunks-time 12

Reads an assembled grid directory (grid.npy + pgids.npy +
time_steps.npy + feature_names.json) and produces an
xarray-compatible zarr store.

Each feature becomes a separate data variable with dimensions
(time, lat, lon). Coordinates include lat/lon cell centers,
datetime timestamps, and PRIO-GRID cell IDs as a non-dimension
coordinate.

The zarr store can be served by any static HTTP server (nginx,
caddy). Consumers open it with:

    import xarray as xr
    ds = xr.open_zarr("https://yourserver/grid.zarr")
    ethiopia = ds["ged_sb_best"].sel(lat=slice(3, 15), lon=slice(33, 48))
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import zarr

from datafactory_provenance.build_identity import resolve_build_identity
from datafactory_provenance.constants import CONTRACT_VERSION, VIEWS_EPOCH_YEAR
from datafactory_provenance.skip import acled_bound_digest, ucdp_bound_digest

# ── What this export publishes ─────────────────────────────────────────
#
# The store's root attributes are an interface: once nothing is installed
# they are the only way a consumer learns what it is holding (ADR-054 §2).
# So what the export builds is declared here, once, and the export refuses
# to build a key that is not declared. Adding a field means adding it here
# in the same change — which is the moment to ask whether its value names
# one source, one operation or one choice, for good.
#
# Three declared attributes are dictionaries keyed per source. Their inner
# keys are declared too, through ASSEMBLED_SOURCES, because a nested name
# is published exactly as a top-level one is.
#
# What this cannot see is a key the writing library adds by itself after
# the check has passed. The round-trip test in test_synthetic_pipeline.py
# reads the finished store, so that is where such a key is caught.

#: Written by every export.
REQUIRED_ATTRS: frozenset[str] = frozenset({
    "title",
    "crs",
    "resolution_degrees",
    "source",
    "n_features",
    "feature_order",
    "source_digest",
    "export_timestamp",
    # Build identity — the seven fields resolve_build_identity returns.
    "build_tag",
    "build_commit",
    "build_tree_dirty",
    "build_package_version",
    "build_identity_source",
    "build_identity_resolved_at",
    "build_identity_detail",
    # How to read the store (ADR-054 §2): the layout version, and the year
    # VIEWS month ids count from. Neither depends on any input.
    "contract_version",
    "month_id_epoch",
})

#: Written only when the thing they describe exists: coverage bounds and
#: source feature groups when assembly recorded them, aggregation types
#: when the sidecar matches the grid, the UCDP data boundary when any
#: UCDP feature holds data. Absent, never null (#476).
CONDITIONAL_ATTRS: frozenset[str] = frozenset({
    "first_valid_month_ids",
    "last_valid_month_ids",
    "source_features",
    "feature_agg_types",
    # Each feature's unit (ADR-054 §2, #728), from the assembly sidecar.
    "feature_units",
    "last_valid_month_id",
    "last_valid_date",
    # The day through which ACLED is taken as delivered (ADR-052, amendment
    # of 2026-12-15, #823): written when the store holds ACLED data.
    "acled_delivered_through",
    # What shaped the numbers (ADR-054 §2): each viewpoint's declared
    # choices and the upstream data it drew on, carried from the viewpoint
    # through compilation and assembly (#676). Written when assembly
    # carried a declaration — a raw export has none.
    "ucdp_viewpoint",
    "acled_viewpoint",
    # How V-Dem was held past its last year, and the measured error of
    # holding (ADR-052 §5, #740).
    "vdem_viewpoint",
})

#: Sources built by a viewpoint, whose declaration the store must publish
#: whenever their data is in it (ADR-054 §2, #676).
VIEWPOINT_SOURCES: tuple[str, ...] = ("ucdp", "acled", "vdem")

#: The per-source coverage dictionaries. In these a null entry would read as
#: "no coverage", so one is refused rather than published (#476). The
#: viewpoint dictionaries are different: a null there is a declared value —
#: no seed, no event filter — and is published as such.
COVERAGE_ATTRS: frozenset[str] = frozenset({
    "first_valid_month_ids",
    "last_valid_month_ids",
    "source_features",
})

#: Sources whose coverage bounds and feature lists assembly records, and
#: which the three per-source dictionaries may therefore name. A bound for
#: a source not listed here is refused rather than published or dropped.
ASSEMBLED_SOURCES: tuple[str, ...] = (
    "acled", "ghspop", "ghsbuilts", "vdem", "shdi",
)

#: Coordinates written beside the feature arrays, as built by
#: ``coords_known_before_the_grid`` (a test holds the two equal). The skip
#: re-exports a store that does not hold exactly these.
PUBLISHED_COORDS: frozenset[str] = frozenset(
    {"time", "lat", "lon", "pgid", "month_id"},
)


def check_published_attrs(attrs: dict) -> None:
    """Refuse to export an attribute set that departs from the declared one.

    Every problem is reported at once. A rename shows up as one undeclared
    key and one missing key, and naming only the first would send the
    reader to declare the new name while the old one stayed lost.

    Raises:
        ValueError: A key is not declared, a required key is missing, or a
            conditional key was written as null instead of being omitted.
    """
    undeclared = sorted(set(attrs) - REQUIRED_ATTRS - CONDITIONAL_ATTRS)
    missing = sorted(REQUIRED_ATTRS - set(attrs))
    # Required keys may be null — build_tag is, on any untagged checkout.
    # A conditional key may not: it is written only when what it describes
    # exists, and a null would read as "no coverage" (#476).
    # The same holds one level down: the per-source dictionaries publish
    # their inner names exactly as top-level ones are published.
    nulled = sorted(
        k for k in CONDITIONAL_ATTRS
        if k in attrs and (
            attrs[k] is None
            or (
                k in COVERAGE_ATTRS
                and isinstance(attrs[k], dict)
                and None in attrs[k].values()
            )
        )
    )
    problems = []
    if undeclared:
        problems.append(
            f"undeclared attribute(s) {undeclared} — declare them in "
            f"REQUIRED_ATTRS or CONDITIONAL_ATTRS in export_zarr.py, or "
            f"stop writing them"
        )
    if missing:
        problems.append(f"missing required attribute(s) {missing}")
    if nulled:
        problems.append(
            f"conditional attribute(s) {nulled} written as null, or "
            f"holding a null entry — omit them instead"
        )
    if problems:
        raise ValueError(
            "export refused (ADR-054 §2): " + "; ".join(problems)
        )


def attrs_known_before_the_grid(
    input_dir: Path, feature_names: list[str], n_features: int,
) -> dict:
    """Every published attribute whose value does not depend on the grid.

    Constants, the feature list and its aggregation types, and what
    assembly provenance contributes. The export writes these, and the skip
    compares a published store against them, so both come from here: a
    value added or changed in one place cannot be missed by the other.

    Not included, because they are not known before the grid is read or
    describe the run rather than the data: ``source_digest`` (compared by
    the digest skip itself), ``export_timestamp`` and the build identity.
    UCDP's last complete month is included: assembly declares it from the
    update names (ADR-052, amendment of 2026-12-13), so it is known here.

    Raises:
        ValueError: Assembly provenance is refused by
            ``_attrs_from_provenance``.
    """
    from datafactory_priogrid.grid_config import DEFAULT_GRID_CONFIG

    attrs: dict = {
        "title": "VIEWS Conflict Data Factory — Assembled Grid",
        "crs": "EPSG:4326",
        "resolution_degrees": DEFAULT_GRID_CONFIG.resolution,
        "source": "views-datafactory",
        "n_features": n_features,
        "feature_order": feature_names,
        "contract_version": CONTRACT_VERSION,
        "month_id_epoch": VIEWS_EPOCH_YEAR,
    }
    provenance_path = input_dir / "provenance.json"
    if provenance_path.exists():
        attrs.update(_attrs_from_provenance(json.loads(provenance_path.read_text())))
    agg_path = input_dir / "feature_agg_types.json"
    if agg_path.exists():
        agg_list = json.loads(agg_path.read_text())
        if len(agg_list) == n_features:
            attrs["feature_agg_types"] = agg_list
        else:
            print(
                f"WARNING: feature_agg_types.json has "
                f"{len(agg_list)} entries, grid has {n_features} "
                f"features — not embedding (stale sidecar)"
            )
    units_path = input_dir / "feature_units.json"
    if units_path.exists():
        attrs["feature_units"] = _feature_units(
            json.loads(units_path.read_text()), n_features,
        )
    elif agg_path.exists():
        # An assembly output writes both sidecars (#728). One with the
        # aggregation types and no units was assembled before units existed;
        # publishing it would label the store 1.1.0 without the field.
        msg = (
            f"{input_dir} has feature_agg_types.json but no "
            f"feature_units.json: assembled before #728. Re-run assembly."
        )
        raise ValueError(msg)
    return attrs


def _feature_units(units: object, n_features: int) -> list[str]:
    """The assembly's unit sidecar, refused unless it names every feature.

    Unlike a stale aggregation-type sidecar, which is left out with a
    warning, a unit list that does not match the grid is an error: assembly
    writes it beside ``feature_names.json`` in the same run, so a mismatch
    means the inputs are not one build's (#728). A missing or empty unit is
    refused, never published as null (ADR-054 §2).
    """
    if not isinstance(units, list) or len(units) != n_features:
        n = len(units) if isinstance(units, list) else type(units).__name__
        msg = (
            f"feature_units.json has {n} entries, the grid has "
            f"{n_features} features: not one build's sidecar"
        )
        raise ValueError(msg)
    bad = [i for i, u in enumerate(units) if not isinstance(u, str) or not u.strip()]
    if bad:
        msg = f"feature_units.json has no unit for feature positions {bad}"
        raise ValueError(msg)
    return units


def coords_known_before_the_grid(input_dir: Path) -> dict:
    """The coordinates the export writes, built from the small input files.

    The export writes these, and the skip compares a published store's
    coordinates against them by value, so both come from here.

    ``month_id`` is each time step's VIEWS month id (#677), from
    ``to_views_month_id``, the function and scale of ``last_valid_month_id``.
    A reader that selects on it never applies the epoch (#588).

    Raises:
        ValueError: A time step before January 1980, which has no VIEWS
            month id (``to_views_month_id`` would return 0 or less).
    """
    import numpy as np

    from datafactory_priogrid import to_views_month_id
    from datafactory_priogrid.grid_config import DEFAULT_GRID_CONFIG

    cfg = DEFAULT_GRID_CONFIG
    res = cfg.resolution
    time_steps = np.load(input_dir / "time_steps.npy")
    month_ids = to_views_month_id(time_steps)
    if month_ids.size and int(month_ids.min()) < 1:
        raise ValueError(
            f"time_steps.npy starts at {time_steps[0]}, before January "
            f"{VIEWS_EPOCH_YEAR}; such a month has no VIEWS month id"
        )
    return {
        "time": time_steps,
        "lat": np.linspace(cfg.south + res / 2, cfg.north - res / 2, cfg.nrow),
        "lon": np.linspace(cfg.west + res / 2, cfg.east - res / 2, cfg.ncol),
        "pgid": (["lat", "lon"], np.load(input_dir / "pgids.npy")),
        "month_id": ("time", month_ids),
    }


#: Published attributes the staleness check does not compare by value:
#: they describe the run that wrote the store.
NOT_COMPARED_BY_VALUE: frozenset[str] = frozenset({
    "source_digest",
    "export_timestamp",
    "build_tag",
    "build_commit",
    "build_tree_dirty",
    "build_package_version",
    "build_identity_source",
    "build_identity_resolved_at",
    "build_identity_detail",
})


def why_store_metadata_is_stale(input_dir: Path, store: Path) -> str | None:
    """Why an existing store's metadata is out of date, or ``None`` if it is not.

    The export's skip compares the grid's digest, and the grid is not all a
    store publishes. A release that adds, removes or changes a field, or a
    viewpoint whose declaration changed over an identical grid, leaves the
    digest unchanged and the published metadata stale — and a skip would
    keep it (C-377).

    Compared against ``.zmetadata``, the copy readers open: every published
    coordinate and every required name must be present, and every published
    name other than those in ``NOT_COMPARED_BY_VALUE`` must be one this
    release would write, with the value it would write. A field a later
    release drops or renames is therefore a difference too. Build identity
    is not compared by value: a store skipped by a newer release was still
    written by the older one, and says so truthfully.
    """
    zmetadata = store / ".zmetadata"
    try:
        combined = json.loads(zmetadata.read_text())["metadata"]
        published = combined[".zattrs"]
    except (OSError, ValueError, KeyError, TypeError):
        return "the store's combined metadata is missing or cannot be read"


    missing = sorted(REQUIRED_ATTRS - set(published))
    if missing:
        return f"the store lacks required attribute(s) {missing}"

    try:
        import numpy as np

        feature_names = json.loads((input_dir / "feature_names.json").read_text())
        n_features = int(np.load(input_dir / "grid.npy", mmap_mode="r").shape[-1])
        expected = attrs_known_before_the_grid(input_dir, feature_names, n_features)
    except (OSError, ValueError):
        # Unreadable or refused inputs are the full export's to report.
        return "the assembled inputs could not be read for comparison"

    compared = (set(expected) | set(published)) - NOT_COMPARED_BY_VALUE
    differ = sorted(k for k in compared if published.get(k) != expected.get(k))
    if differ:
        return f"published attribute(s) {differ} differ from what would be written"

    # Coordinates are arrays, not attributes. The store must hold exactly
    # the feature arrays and coordinates this release writes — so a
    # coordinate added later (month_id, #677) reaches a store whose grid has
    # not changed, and one retired later leaves it — and each coordinate
    # must hold the values this release would write.
    arrays = {k.split("/")[0] for k in combined if k.endswith("/.zarray")}
    if arrays != set(feature_names) | PUBLISHED_COORDS:
        extra = sorted(arrays - set(feature_names) - PUBLISHED_COORDS)
        absent = sorted(PUBLISHED_COORDS - arrays)
        return f"the store's arrays differ: lacks {absent}, has extra {extra}"
    try:
        coords = coords_known_before_the_grid(input_dir)
        # zarr directly, not xarray: the skip path stays light. time is
        # stored encoded as an offset from a date, so it is not compared
        # raw; month_id is computed from the same time steps, so a changed
        # time axis shows up there.
        group = zarr.open_group(str(store), mode="r")
        changed = sorted(
            name for name, value in coords.items()
            if name != "time" and not np.array_equal(
                group[name][:],
                value[1] if isinstance(value, tuple) else value,
            )
        )
    except (OSError, ValueError, KeyError):
        return "the store's coordinates could not be read for comparison"
    if changed:
        return f"coordinate(s) {changed} differ from what would be written"
    return None


def _attrs_from_provenance(prov: dict) -> dict:
    """Coverage bounds and feature lists, mirrored from assembly provenance.

    Assembly records BOTH edges of every non-anchor source's coverage —
    ``first_valid_<source>_month_id`` and ``last_valid_<source>_month_id``
    (the provenance block in ``assemble_grid.py``). Only the leading
    edge used to be
    mirrored here, so all five trailing bounds were computed and then
    discarded one step before a consumer could read them.

    That asymmetry is what #476 hit: a consumer could see when ACLED
    starts but not when it stops, so a zero-filled month for a source
    that has not reported yet was indistinguishable from a month the
    source observed as zero. ADR-014 §5 already requires manufactured
    values to be distinguishable from observed ones in provenance; this
    applies the same rule to assembly's zero-fill.

    The singular ``last_valid_month_id`` is deliberately NOT folded into
    the per-source map. views-postprocessing reads it by that exact name
    (``_read_historical_frame`` in ``crafd/managers/crafd.py`` and its
    ``unfao`` twin) and
    so does views-models; C-352 is open on what it actually means, and
    moving it before that is answered would break two repos.

    Keys with a ``None`` value are omitted rather than published as null:
    "not recorded" and "no coverage" are different claims, and a null
    reads as the second.
    """
    # A source a viewpoint builds must say what shaped it before its numbers
    # are published (ADR-054 §2). Assembly carries the declaration (#676);
    # if it carried none, the store would publish the numbers without it,
    # which is the blank this refuses.
    sources = prov.get("sources", {})
    for source in VIEWPOINT_SOURCES:
        if sources.get(f"{source}_digest") and not sources.get(f"{source}_viewpoint"):
            raise ValueError(
                f"assembly provenance has {source.upper()} data but no "
                f"{source}_viewpoint declaration, so the store could not say "
                f"what shaped its {source.upper()} numbers. Rebuild the "
                f"{source.upper()} viewpoint, recompile and reassemble."
            )

    first_valid: dict = {}
    last_valid: dict = {}
    src_feats: dict = {}
    # *_features keys nest under "sources" in real assembly provenance;
    # scan both levels (same as the npy loader).
    for space in (prov, prov.get("sources", {})):
        for k, v in space.items():
            if k.startswith("first_valid_") and v is not None:
                first_valid[k] = v
            elif (
                k.startswith("last_valid_")
                and k != "last_valid_month_id"
                and v is not None
            ):
                last_valid[k] = v
            if k.endswith("_features") and isinstance(v, list):
                src_feats[k] = v

    declared = (
        {f"first_valid_{src}_month_id" for src in ASSEMBLED_SOURCES}
        | {f"last_valid_{src}_month_id" for src in ASSEMBLED_SOURCES}
        | {f"{src}_features" for src in ASSEMBLED_SOURCES}
    )
    unknown = sorted((set(first_valid) | set(last_valid) | set(src_feats)) - declared)
    if unknown:
        raise ValueError(
            f"assembly provenance carries {unknown}, which have the shape of "
            f"a per-source coverage bound or feature list but name no source "
            f"in ASSEMBLED_SOURCES. Add the source there to publish them, or "
            f"rename the key if it is not meant for consumers (ADR-054 §2)."
        )

    attrs: dict = {}
    # UCDP's last complete month, declared by assembly from the update
    # names (ADR-052, amendment of 2026-12-13, #748). Published as written;
    # the export does not search the grid for it. Assembly records
    # ``ucdp_bound_digest`` beside it only since then: without it the value
    # is the old search's, which counts a month holding only stray events.
    if sources.get("ucdp_digest"):
        bound = prov.get("last_valid_month_id")
        # The digest is of the value's text, so the type check is what
        # keeps "487" (a string) from matching the digest of 487.
        if (
            not isinstance(bound, int)
            or sources.get("ucdp_bound_digest") != ucdp_bound_digest(bound)
        ):
            raise ValueError(
                "assembly provenance has UCDP data but no last complete "
                "month declared from the update names (its "
                "ucdp_bound_digest is missing or does not match its "
                "last_valid_month_id), so the value may be the old search's. "
                "Reassemble with this release (ADR-052, amendment of "
                "2026-12-13)."
            )
        from datafactory_priogrid import from_views_month_id

        attrs["last_valid_month_id"] = bound
        attrs["last_valid_date"] = str(from_views_month_id(bound))
    # ACLED's delivered-through date and the month it gives, declared by
    # assembly from the viewpoint's newest event dates (ADR-052, amendment
    # of 2026-12-15, #823). Assembly records ``acled_bound_digest`` beside
    # them only since then: without it the month is the old search's, the
    # last month holding any ACLED value, and the grid was never cut.
    if sources.get("acled_digest"):
        through = prov.get("acled_delivered_through")
        acled_bound = prov.get("last_valid_acled_month_id")
        if (
            not isinstance(through, str)
            or not isinstance(acled_bound, int)
            or sources.get("acled_bound_digest")
            != acled_bound_digest(through, acled_bound)
        ):
            raise ValueError(
                "assembly provenance has ACLED data but no delivered-through "
                "date declared with its last complete month (its "
                "acled_bound_digest is missing or does not match "
                "acled_delivered_through and last_valid_acled_month_id), so "
                "the month may be the old search's and the grid uncut. "
                "Reassemble with this release (ADR-052, amendment of "
                "2026-12-15)."
            )
        attrs["acled_delivered_through"] = through
    if first_valid:
        attrs["first_valid_month_ids"] = first_valid
    if last_valid:
        attrs["last_valid_month_ids"] = last_valid
    if src_feats:
        attrs["source_features"] = src_feats

    # What each viewpoint declared about itself, published without the
    # profile name: a profile is registered in code and means whatever that
    # code says on the day, so the values are published instead (ADR-054 §2).
    for source in VIEWPOINT_SOURCES:
        declaration = sources.get(f"{source}_viewpoint")
        if declaration:
            attrs[f"{source}_viewpoint"] = {
                k: v for k, v in declaration.items() if k != "profile"
            }
    return attrs


def main() -> int:
    """Export assembled grid to zarr."""
    sys.stdout.reconfigure(line_buffering=True)  # type: ignore[attr-defined]

    parser = argparse.ArgumentParser(
        description="Export assembled grid to zarr store"
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/assembled"),
        help="Assembled grid directory",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output zarr store path",
    )
    parser.add_argument(
        "--chunks-time",
        type=int,
        default=12,
        help="Temporal chunk size in months (default: 12)",
    )
    parser.add_argument(
        "--skip-if-unchanged",
        action="store_true",
        help=(
            "Skip export if assembly digest matches the "
            "zarr store's source_digest"
        ),
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force export, bypassing content-addressed skip",
    )
    parser.add_argument(
        "--force-no-lock",
        action="store_true",
        help="Bypass the pipeline writer lock (C-316) — only for "
        "deliberate recovery while no pipeline is running",
    )
    args = parser.parse_args()

    from datafactory_provenance import hold_pipeline_lock

    hold_pipeline_lock(force=args.force_no_lock)

    grid_path = args.input / "grid.npy"
    pgids_path = args.input / "pgids.npy"
    time_path = args.input / "time_steps.npy"
    features_path = args.input / "feature_names.json"
    provenance_path = args.input / "provenance.json"
    output = args.output or (args.input / "grid.zarr")

    for p in [grid_path, pgids_path, time_path, features_path]:
        if not p.exists():
            print(f"FAIL: {p} not found")
            return 1

    print("=" * 60)
    print("ZARR EXPORT")
    print(f"Input:  {args.input}")
    print(f"Output: {output}")
    print(f"Chunks: {args.chunks_time} months (time)")
    print("=" * 60)
    print()

    # Content-addressed skip (ADR-041): compare assembly digest
    # against zarr store, record outcome in ledger.
    if args.skip_if_unchanged and not args.force:
        from datafactory_provenance import (
            DIGEST_SCHEME,
            LEDGER_VERSION,
            append_ledger_entry,
            check_export_skip,
        )

        verdict = check_export_skip(provenance_path, output)
        stale_metadata = (
            why_store_metadata_is_stale(args.input, output)
            if verdict.should_skip else None
        )
        if verdict.should_skip and stale_metadata is not None:
            print(f"Grid unchanged, but {stale_metadata} — re-exporting")
        elif verdict.should_skip:
            print(f"SKIP: {verdict.reason}")
            sentinel = args.input / ".exports_required"
            if sentinel.exists():
                sentinel.unlink()
                print("  Cleared .exports_required sentinel")
            ledger_path = args.input / "export_ledger.jsonl"
            append_ledger_entry(ledger_path, {
                "stage": "export",
                "outcome": "unchanged",
                "ledger_version": LEDGER_VERSION,
                "digest_algorithm": DIGEST_SCHEME,
            })
            print("PASS")
            return 0
        else:
            print(f"{verdict.reason} — re-exporting")

    from datafactory_provenance import (
        DIGEST_SCHEME,
        LEDGER_VERSION,
        append_ledger_entry,
    )
    _ledger_path = args.input / "export_ledger.jsonl"
    _ledger_written = False

    try:
        import numpy as np
        import xarray as xr

        t0 = time.monotonic()

        # Where the export's wall time actually goes (#501). The total
        # below has never been broken down, so the 5h07m measured on
        # 2026-10-16 could not be attributed to a phase. One dict so the
        # printed table and the ledger entry cannot drift apart.
        phase_seconds: dict[str, float] = {}

        # What assembly provenance will contribute to the published
        # attributes is known before any array is read. Refuse it here,
        # not after the scan: on the production grid that is the
        # difference between the first second and the third hour.
        from_provenance: dict = {}
        if provenance_path.exists():
            try:
                from_provenance = _attrs_from_provenance(
                    json.loads(provenance_path.read_text()),
                )
            except ValueError as exc:
                print(f"ABORT: {exc}")
                return 1

        # UCDP's last complete month comes only from assembly provenance
        # (ADR-052, amendment of 2026-12-13); the export no longer searches
        # the grid for it. Provenance with UCDP data and no bound is refused
        # above. An export with no provenance at all publishes no bound, as
        # it publishes no viewpoint declaration, and the reader warns that
        # the boundary is unknown. A bound off this store's time axis would
        # cut history at a month it lacks; refused before the scan.
        from datafactory_priogrid import to_views_month_id

        bound = from_provenance.get("last_valid_month_id")
        if bound is not None:
            axis = to_views_month_id(np.load(time_path))
            if bound not in axis:
                print(
                    f"ABORT: assembly declares UCDP's last complete month "
                    f"{bound}, which is not on the store's time axis "
                    f"(months {int(axis[0])} to {int(axis[-1])})."
                )
                return 1
            print(
                f"UCDP last complete month: {bound} "
                f"({from_provenance['last_valid_date']}), from assembly "
                f"provenance"
            )

        # Load grid and metadata
        grid = np.load(grid_path, mmap_mode="r")
        feature_names = json.loads(features_path.read_text())

        from datafactory_priogrid.grid_config import DEFAULT_GRID_CONFIG

        DEFAULT_GRID_CONFIG.assert_grid_shape(grid)
        n_t, n_h, n_w, n_f = grid.shape
        print(f"Grid: [T={n_t}, H={n_h}, W={n_w}, F={n_f}]")
        print(f"Features ({n_f}): {feature_names}")
        print()


        # Build xarray Dataset — one variable per feature.
        #
        # Timed separately because this loop reads the whole grid once per
        # feature. grid is [T, H, W, F] in C order, so grid[:, :, :, i] is a
        # last-axis slice: it touches every page of the file while using
        # 1/F of each page. With the grid larger than RAM the page cache
        # cannot absorb that, and the sums here are computed only to be
        # compared against the zarr read-back further down.
        _t_scan = time.monotonic()
        data_vars = {}
        source_sums: dict[str, float] = {}
        for i, name in enumerate(feature_names):
            feature_slice = grid[:, :, :, i]
            source_sums[name] = float(feature_slice.sum())
            data_vars[name] = (
                ["time", "lat", "lon"],
                feature_slice,
            )
            print(f"  {i:2d}: {name}")
        phase_seconds["scan"] = time.monotonic() - _t_scan

        try:
            coords = coords_known_before_the_grid(args.input)
        except ValueError as exc:
            print(f"ABORT: {exc}")
            return 1

        # Source-digest gate: verify grid.npy matches assembly provenance
        # before exporting. Prevents serving stale data (C-253).
        from datafactory_provenance import compute_file_digest

        print("Computing grid digest (streaming)...")
        grid_digest = compute_file_digest(grid_path)
        print(f"  grid.npy digest: {grid_digest}")

        if provenance_path.exists():
            prov = json.loads(provenance_path.read_text())
            recorded = prov.get("output_digest")
            if recorded and recorded != grid_digest:
                print(
                    f"ABORT: grid.npy digest ({grid_digest}) does "
                    f"not match provenance.json ({recorded}). "
                    f"grid.npy was modified after assembly — "
                    f"re-run: uv run python scripts/assemble_grid.py"
                )
                return 1
            if recorded:
                print(f"  provenance.json digest: {recorded} — MATCH")
        else:
            print("  provenance.json not found — skipping gate")

        # Everything known before the grid is read: constants, the feature
        # list and its aggregation types, and what assembly provenance
        # contributes (coverage bounds at both edges, C-300 and #476; the
        # viewpoint declarations, #671). The skip compares against the same
        # function, so the two cannot drift.
        attrs = attrs_known_before_the_grid(args.input, feature_names, n_f)
        attrs["source_digest"] = grid_digest

        # Build identity (#620, #632): which release produced this
        # store. Without it a consumer can say when they read the
        # data but not what they read, so two results cannot be shown
        # to have used the same build (#648). Resolved from the
        # checkout this run is executing from; never raises.
        attrs.update(
            resolve_build_identity(Path(__file__).resolve().parent.parent),
        )

        # Freshness indicator (D-03): consumers can check when data
        # was last exported. ISO 8601 UTC timestamp.
        attrs["export_timestamp"] = (
            datetime.now(tz=UTC).isoformat()
        )

        # The declared set is the interface; a key outside it does not
        # get published by accident. Printed and returned like this
        # script's other refusals, so the reason is in the run's output
        # and not only in a traceback.
        try:
            check_published_attrs(attrs)
        except ValueError as exc:
            print(f"ABORT: {exc}")
            return 1

        ds = xr.Dataset(
            data_vars=data_vars,
            coords=coords,
            attrs=attrs,
        )

        print()
        print(f"Dataset: {ds.dims}")
        print(
            f"Size: "
            f"{n_t * n_h * n_w * n_f * 4 / 1e9:.1f} GB "
            f"(float32)"
        )

        # Write zarr with chunking
        encoding = {
            name: {"chunks": (args.chunks_time, n_h, n_w)}
            for name in feature_names
        }

        # Atomic swap (C-144): write to .tmp, verify, then rename into
        # the live path. Shrinks the consumer-visible gap to a single rename.
        tmp_output = output.parent / (output.name + ".tmp")

        if tmp_output.exists():
            shutil.rmtree(tmp_output)

        try:
            # Second traversal of the grid: xarray pulls each feature_slice
            # again to compress and write it.
            _t_write = time.monotonic()
            ds.to_zarr(
                tmp_output,
                mode="w",
                encoding=encoding,
            )
            zarr.consolidate_metadata(str(tmp_output))
            phase_seconds["write"] = time.monotonic() - _t_write

            print()
            print("Round-trip integrity check...")
            # Reads back from the zarr store, not the memmap — fully
            # decompresses every feature to re-sum it.
            _t_verify = time.monotonic()
            store = zarr.open(str(tmp_output), mode="r")
            n_checked = 0
            for name in feature_names:
                zarr_sum = float(np.array(store[name]).sum())
                src_sum = source_sums[name]
                if abs(src_sum - zarr_sum) > 0.5:
                    print(
                        f"FAIL: {name} sum mismatch — "
                        f"grid={src_sum:.1f}, zarr={zarr_sum:.1f}"
                    )
                    del store
                    shutil.rmtree(tmp_output)
                    return 1
                n_checked += 1
            del store
            phase_seconds["verify"] = time.monotonic() - _t_verify
            print(f"  {n_checked} features verified (sums match)")

            # The C-144 atomic swap. Measured so it can be ruled out
            # rather than assumed cheap.
            _t_swap = time.monotonic()
            old_output = output.parent / (output.name + ".old")
            if old_output.exists():
                shutil.rmtree(old_output)
            if output.exists():
                os.rename(str(output), str(old_output))
            os.rename(str(tmp_output), str(output))
            if old_output.exists():
                shutil.rmtree(old_output)
            phase_seconds["swap"] = time.monotonic() - _t_swap
        except Exception:
            if tmp_output.exists():
                shutil.rmtree(tmp_output)
            raise

        # Clear assembly sentinel — this export matches the current grid
        sentinel = args.input / ".exports_required"
        if sentinel.exists():
            sentinel.unlink()
            print("  Cleared .exports_required sentinel")

        elapsed = time.monotonic() - t0

        # Compute store size
        store_bytes = sum(
            f.stat().st_size
            for f in output.rglob("*")
            if f.is_file()
        )

        print()
        print(f"Output: {output}")
        print(f"Store size: {store_bytes / 1e9:.1f} GB")
        print(f"Chunks: {args.chunks_time} months x "
              f"{n_h} lat x {n_w} lon")
        print(f"Time: {elapsed:.1f}s")

        # Phase breakdown (#501). "other" is whatever the named phases do
        # not cover — grid load, coordinate construction, digests, the
        # sentinel.
        #
        # Folded into phase_seconds HERE, before anything reads the dict,
        # so the printed table and the ledger entry are the same five
        # numbers by construction. They were not: until this change
        # "other" was printed and never persisted, so the 2026-10-21
        # production entry accounted for 17,017.2s of a 17,773.8s export
        # and a reader had to subtract to find the 756.6s hole — in the
        # artifact that exists precisely because logs rotate monthly
        # (keeping 12) and the ledger does not. The surviving copy was
        # the incomplete one (#514).
        #
        # This assignment must stay AFTER the last named phase is
        # recorded: it is a residual, so a phase added below it would be
        # double-counted and push the sum past the total.
        # test_phases_account_for_the_total is what catches that.
        #
        # Deliberately not clamped at zero. The named phases are disjoint
        # sub-intervals of the same [t0, now] window, so a negative
        # residual means a timer spans work it does not own — a real
        # defect, and test_phase_timings_are_nonnegative exists to catch
        # it. max(0.0, ...) would hide exactly that.
        phase_seconds["other"] = elapsed - sum(phase_seconds.values())

        print("Phases:")
        _denom = max(elapsed, 1e-9)
        for _label, _secs in phase_seconds.items():
            print(f"  {_label:<7}{_secs:>10.1f}s  {100 * _secs / _denom:>5.1f}%")

        append_ledger_entry(_ledger_path, {
            "stage": "export",
            "outcome": "success",
            "source_digest": grid_digest,
            "ledger_version": LEDGER_VERSION,
            "digest_algorithm": DIGEST_SCHEME,
            # Two decimals, not one. The printed table above stays at
            # 0.1s because it is read by a human; the ledger is read by
            # arithmetic. At 0.1s the stored values cannot support a sum
            # check on a fast run: the synthetic export takes 0.4s total,
            # and six values rounded to 0.1s admit 0.30s of disagreement
            # — more than the whole run — so
            # test_phases_account_for_the_total passed on every wrong
            # value it was given (measured, #514). At 0.01s the bound is
            # 0.03s and the guard bites. Units and meaning are unchanged,
            # so by the rule in datafactory_provenance/ARCHITECTURE.md
            # this is not a LEDGER_VERSION bump.
            "elapsed_seconds": round(elapsed, 2),
            "phase_seconds": {
                k: round(v, 2) for k, v in phase_seconds.items()
            },
        })
        _ledger_written = True

        print("PASS")
        return 0
    finally:
        if not _ledger_written:
            with contextlib.suppress(Exception):
                append_ledger_entry(_ledger_path, {
                    "stage": "export",
                    "outcome": "failed",
                    "ledger_version": LEDGER_VERSION,
                    "digest_algorithm": DIGEST_SCHEME,
                })


if __name__ == "__main__":
    sys.exit(main())
