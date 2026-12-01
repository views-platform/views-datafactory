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
    "last_valid_month_id",
    "last_valid_date",
})

#: Sources whose coverage bounds and feature lists assembly records, and
#: which the three per-source dictionaries may therefore name. A bound for
#: a source not listed here is refused rather than published or dropped.
ASSEMBLED_SOURCES: tuple[str, ...] = (
    "acled", "ghspop", "ghsbuilts", "vdem", "shdi",
)

#: Coordinates written beside the feature arrays. The export builds them
#: in one literal, so this is not checked when the export runs; the
#: round-trip test asserts the finished store has exactly these.
PUBLISHED_COORDS: frozenset[str] = frozenset({"time", "lat", "lon", "pgid"})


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
            or (isinstance(attrs[k], dict) and None in attrs[k].values())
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
    if first_valid:
        attrs["first_valid_month_ids"] = first_valid
    if last_valid:
        attrs["last_valid_month_ids"] = last_valid
    if src_feats:
        attrs["source_features"] = src_feats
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
        if verdict.should_skip:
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
        if provenance_path.exists():
            try:
                _attrs_from_provenance(json.loads(provenance_path.read_text()))
            except ValueError as exc:
                print(f"ABORT: {exc}")
                return 1

        # Load grid and metadata
        grid = np.load(grid_path, mmap_mode="r")
        pgids = np.load(pgids_path)
        time_steps = np.load(time_path)
        feature_names = json.loads(features_path.read_text())

        from datafactory_priogrid.grid_config import DEFAULT_GRID_CONFIG

        DEFAULT_GRID_CONFIG.assert_grid_shape(grid)
        n_t, n_h, n_w, n_f = grid.shape
        print(f"Grid: [T={n_t}, H={n_h}, W={n_w}, F={n_f}]")
        print(f"Features ({n_f}): {feature_names}")
        print()

        # Compute lat/lon cell centers from PRIO-GRID convention
        res = DEFAULT_GRID_CONFIG.resolution
        lat_centers = np.linspace(
            DEFAULT_GRID_CONFIG.south + res / 2,
            DEFAULT_GRID_CONFIG.north - res / 2,
            n_h,
        )
        lon_centers = np.linspace(
            DEFAULT_GRID_CONFIG.west + res / 2,
            DEFAULT_GRID_CONFIG.east - res / 2,
            n_w,
        )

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

        coords = {
            "time": time_steps,
            "lat": lat_centers,
            "lon": lon_centers,
            "pgid": (["lat", "lon"], pgids),
        }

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

        # Provenance metadata
        attrs = {
            "title": (
                "VIEWS Conflict Data Factory "
                "— Assembled Grid"
            ),
            "crs": "EPSG:4326",
            "resolution_degrees": res,
            "source": "views-datafactory",
            "n_features": n_f,
            "feature_order": feature_names,
            "source_digest": grid_digest,
        }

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

        # Source metadata (C-300): mirror the npy sidecars into zarr
        # attrs so remote consumers get coverage bounds at BOTH edges
        # and type-aware aggregation. Keys match provenance.json.
        # The trailing edge was computed and dropped here until #476.
        if provenance_path.exists():
            prov = json.loads(provenance_path.read_text())
            attrs.update(_attrs_from_provenance(prov))
        agg_path = grid_path.parent / "feature_agg_types.json"
        if agg_path.exists():
            agg_list = json.loads(agg_path.read_text())
            if len(agg_list) == n_f:
                attrs["feature_agg_types"] = agg_list
            else:
                print(
                    f"WARNING: feature_agg_types.json has "
                    f"{len(agg_list)} entries, grid has {n_f} "
                    f"features — not embedding (stale sidecar)"
                )

        # Data boundary: last month with real UCDP observations.
        # The grid is pre-allocated through --end-year (ADR-003) but
        # only months through this boundary have observed data; later
        # months are zero-filled padding.
        ucdp_indices = [
            i for i, name in enumerate(feature_names)
            if name.startswith("ged_")
        ]
        if ucdp_indices:
            ucdp_slice = grid[:, :, :, ucdp_indices]
            has_data = ucdp_slice.sum(axis=(1, 2, 3)) > 0
            valid_steps = np.where(has_data)[0]
            if len(valid_steps) > 0:
                from datafactory_priogrid import to_views_month_id

                last_idx = int(valid_steps[-1])
                last_dt = time_steps[last_idx]
                last_mid = int(to_views_month_id(last_dt))
                attrs["last_valid_month_id"] = last_mid
                attrs["last_valid_date"] = str(last_dt)
                print(
                    f"Last valid UCDP month: {last_mid} "
                    f"({last_dt})"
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
