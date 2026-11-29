#!/usr/bin/env python3
"""Stamp build identity onto a zarr store that already exists.

``export_zarr.py`` records which release produced a store as it writes it.
That is the trustworthy path, and it only happens on an export. The monthly
pipeline exports on the 21st, so a store built before this feature existed
carries no identity until then.

This script adds it to a store in place, without re-exporting — a five-hour
operation that would also replace the data consumers are currently reading.

**You must say which release built the store.** This script will not read it
off the current checkout. The box is checked out at whatever release is
deployed *today*, which is not the release that ran the export: a store
exported on 2026-11-22 was built by v1.19.0, and stamping it while the box
sits at v1.21.0 would write "v1.21.0 built this" — false, and a consumer
would believe it. The tag is verified to exist here, which catches a typo.

If you do not know which release built it, pass ``--built-by-unknown``. The
store then records that the producing release is unknown, which is true and
is more use than a plausible wrong tag.

The result is marked ``build_identity_source: "stamped"`` rather than
``"export"``, so a consumer can tell an asserted identity from an observed
one. ``build_tree_dirty`` and ``build_package_version`` stay null, because a
past build's working tree and installed wheel cannot be observed now.

Safe to run against a live store: ``.zattrs`` gains keys and loses none.
Every reader in this repository reads named keys with ``.get()``, and the
ADR-041 export-skip gate reads only ``source_digest``, which is untouched.

Usage:
    uv run python scripts/stamp_build_identity.py --built-by v1.19.0 --dry-run
    uv run python scripts/stamp_build_identity.py --built-by v1.19.0
    uv run python scripts/stamp_build_identity.py --built-by-unknown
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from datafactory_provenance.build_identity import stamped_build_identity

DEFAULT_STORE = Path("data/assembled/grid.zarr")
REPO_DIR = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument(
        "--built-by",
        metavar="TAG",
        help=(
            "the release tag that produced this store — NOT the one deployed "
            "now; check the deploy log for the run that wrote it"
        ),
    )
    which.add_argument(
        "--built-by-unknown",
        action="store_true",
        help="record that the producing release is not known",
    )
    parser.add_argument(
        "--store",
        type=Path,
        default=DEFAULT_STORE,
        help=f"zarr store to stamp (default: {DEFAULT_STORE})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print what would be written, change nothing",
    )
    args = parser.parse_args()

    zattrs_path = args.store / ".zattrs"
    if not zattrs_path.exists():
        print(f"ERROR: no .zattrs at {zattrs_path}", file=sys.stderr)
        return 1

    try:
        attrs = json.loads(zattrs_path.read_text())
    except (json.JSONDecodeError, OSError) as exc:
        print(f"ERROR: cannot read {zattrs_path}: {exc}", file=sys.stderr)
        return 1

    identity = stamped_build_identity(REPO_DIR, args.built_by)

    # A stated tag that does not exist here is a typo, not a thing to record.
    if args.built_by is not None and identity["build_tag"] is None:
        print(
            f"ERROR: {args.built_by!r} is not a tag in this repository.\n"
            f"       {identity['build_identity_detail']}\n"
            f"       Run 'git tag --list' to see the releases that exist.",
            file=sys.stderr,
        )
        return 1

    print(f"Store:  {args.store}")
    print(f"Existing export_timestamp: {attrs.get('export_timestamp', '—')}")
    print(f"Existing keys: {len(attrs)}")
    for key, value in identity.items():
        was = attrs.get(key, "—")
        print(f"  {key:<30} {was} -> {value}")

    if args.dry_run:
        print("\nDry run; nothing written.")
        return 0

    attrs.update(identity)
    # Write through a temporary file in the same directory, then replace,
    # so a store being served never sees a half-written .zattrs.
    tmp_path = zattrs_path.with_suffix(".zattrs.tmp")
    tmp_path.write_text(json.dumps(attrs, indent=4) + "\n")
    tmp_path.replace(zattrs_path)

    print(f"\nWrote {len(attrs)} keys to {zattrs_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
