"""Which build produced an artifact.

The served store records what it contains and when it was exported, but not
which release of this repository produced it. A consumer can therefore say
"I read the store on 25 November" and cannot say "I read v1.20.0" — so two
results cannot be shown to have read the same data (#620, #632, #648).

Martin's Reuse/Release Equivalence Principle is the argument: people "cannot,
and will not" reuse a component that is not given a release number. Under
ADR-054 the artifact consumers reuse is the store, not the wheel, so the
store is what needs the number.

There are two ways identity reaches a store, and they differ in what can
honestly be claimed:

``resolve_build_identity`` is called by the run that is writing the data. The
checkout it reports genuinely is the producer, so every field is observed.
``build_identity_source`` is ``"export"``.

``stamped_build_identity`` is applied to a store that already exists. The
current checkout is *not* the producer — a store exported on 22 November by
v1.19.0 may be stamped on 1 December with the box checked out at v1.21.0 — so
reporting the checkout would write a false release number. It therefore
reports only what the operator states, verified against this repository's
tags, and leaves unobservable fields None. ``build_identity_source`` is
``"stamped"``.

Nothing here raises. A metadata nicety must never fail a seven-hour pipeline
run, so every failure degrades to a recorded reason.
"""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path

_GIT_TIMEOUT_SECONDS = 10


def _git(repo_dir: Path, *args: str) -> str | None:
    """Run a git command, returning None rather than raising."""
    try:
        result = subprocess.run(  # noqa: S603
            ["git", "-C", str(repo_dir), *args],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=_GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def _package_version() -> str | None:
    try:
        from importlib.metadata import PackageNotFoundError, version
    except ImportError:
        return None
    try:
        return version("views-datafactory")
    except PackageNotFoundError:
        return None


def _empty_identity(source: str) -> dict[str, object]:
    """The field set, with nothing claimed yet."""
    return {
        "build_tag": None,
        "build_commit": None,
        "build_tree_dirty": None,
        "build_package_version": None,
        "build_identity_source": source,
        "build_identity_resolved_at": datetime.now(UTC).isoformat(),
        "build_identity_detail": None,
    }


def resolve_build_identity(repo_dir: Path) -> dict[str, object]:
    """Describe the build that is writing an artifact, as it writes it.

    Only the export path may call this. The running checkout is reported as
    the producer, which is true exactly when the caller is the run that
    builds the data. For a store that already exists, call
    ``stamped_build_identity`` instead.

    Args:
        repo_dir: The checkout the pipeline is running from.

    Returns:
        A dict safe to merge into zarr ``.zattrs``. Always contains
        ``build_identity_source`` and ``build_identity_resolved_at``;
        the rest are None when they cannot be determined, with the
        reason in ``build_identity_detail``.
    """
    identity = _empty_identity("export")
    identity["build_package_version"] = _package_version()

    if not (repo_dir / ".git").exists():
        identity["build_identity_detail"] = f"not a git checkout: {repo_dir}"
        return identity

    identity["build_commit"] = _git(repo_dir, "rev-parse", "HEAD")

    # The exact tag, when HEAD is one. A deploy checks out a tag (ADR-022),
    # so in production this is the release. On a development branch there is
    # no exact tag and the field stays None rather than guessing at the
    # nearest one — a near tag would read as the release and would be wrong.
    identity["build_tag"] = _git(
        repo_dir, "describe", "--tags", "--exact-match",
    )

    status = _git(repo_dir, "status", "--porcelain")
    if status is not None:
        identity["build_tree_dirty"] = bool(status)

    if identity["build_commit"] is None:
        identity["build_identity_detail"] = "git did not answer"
    elif identity["build_tag"] is None:
        identity["build_identity_detail"] = (
            "HEAD is not exactly a tag; this is not a tagged release"
        )

    return identity


def stamped_build_identity(
    repo_dir: Path,
    built_by: str | None,
) -> dict[str, object]:
    """Describe the build that produced a store that already exists.

    The current checkout is not the producer and is never reported. Only
    ``built_by`` is, and only after this repository confirms such a tag
    exists — which is what catches a typo. ``build_tree_dirty`` and
    ``build_package_version`` stay None because a past build's working tree
    and installed wheel cannot be observed now.

    Args:
        repo_dir: A checkout of this repository, used only to look the tag up.
        built_by: The release tag the operator states produced the store, or
            None when it is genuinely not known.

    Returns:
        A dict safe to merge into zarr ``.zattrs``. ``build_tag`` is the
        stated tag, or None when it was not stated or does not exist here;
        ``build_identity_detail`` always says which of those happened.
    """
    identity = _empty_identity("stamped")

    if built_by is None:
        identity["build_identity_detail"] = (
            "stamped after export; the release that produced this store was "
            "not recorded and is not known"
        )
        return identity

    commit = _git(repo_dir, "rev-list", "-n", "1", f"refs/tags/{built_by}")
    if commit is None:
        identity["build_identity_detail"] = (
            f"stamped after export; the stated release {built_by!r} is not a "
            f"tag in this repository, so it was not recorded"
        )
        return identity

    identity["build_tag"] = built_by
    identity["build_commit"] = commit
    identity["build_identity_detail"] = (
        f"stamped after export; the operator stated that {built_by} produced "
        f"this store, and that tag exists here. The producing run's working "
        f"tree and installed package version were not observed"
    )
    return identity
