"""Which build produced an artifact.

Until the export of 2026-12-02 the served store recorded what it contained
and when it was exported, but not which release of this repository produced
it. A consumer could say "I read the store on 25 November" and not "I read
v1.20.0", so two results could not be shown to have read the same data
(#620, #632, #648). This module supplies that release.

Martin's Reuse/Release Equivalence Principle is the argument: people "cannot,
and will not" reuse a component that is not given a release number. Under
ADR-054 the artifact consumers reuse is the store, not the wheel, so the
store is what needs the number.

Identity is written by the run that is writing the data, because only then
is the running checkout genuinely the producer. ``build_identity_source`` is
therefore always ``"export"``: the values were read from the producing
checkout at export time, not asserted afterwards.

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


def _empty_identity() -> dict[str, object]:
    """The field set, with nothing claimed yet."""
    return {
        "build_tag": None,
        "build_commit": None,
        "build_tree_dirty": None,
        "build_package_version": None,
        "build_identity_source": "export",
        "build_identity_resolved_at": datetime.now(UTC).isoformat(),
        "build_identity_detail": None,
    }


def resolve_build_identity(repo_dir: Path) -> dict[str, object]:
    """Describe the build that is writing an artifact, as it writes it.

    Only the export path may call this. The running checkout is reported as
    the producer, which is true exactly when the caller is the run that
    builds the data.

    Args:
        repo_dir: The checkout the pipeline is running from.

    Returns:
        A dict safe to merge into zarr ``.zattrs``. Always contains
        ``build_identity_source`` and ``build_identity_resolved_at``;
        the rest are None when they cannot be determined, with the
        reason in ``build_identity_detail``.
    """
    identity = _empty_identity()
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

