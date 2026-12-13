"""The store must name the release that built it, and never guess one.

``resolve_build_identity`` runs during the export, where the running checkout
is the producer. These tests pin that it reports that checkout exactly: the
exact tag or none, never the nearest tag, and a dirty tree as dirty.

Each test builds its own throwaway repository with known tags, so nothing
here depends on this checkout's branch, tags or CI fetch depth and nothing
needs to skip.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from datafactory_provenance.build_identity import resolve_build_identity

IDENTITY_KEYS = {
    "build_tag",
    "build_commit",
    "build_tree_dirty",
    "build_package_version",
    "build_identity_source",
    "build_identity_resolved_at",
    "build_identity_detail",
}

EARLIER_TAG = "v1.19.0"
DEPLOYED_TAG = "v1.21.0"


def _run(repo: Path, *args: str) -> str:
    result = subprocess.run(  # noqa: S603
        ["git", "-C", str(repo), *args],  # noqa: S607
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository with two releases, checked out at the later one.

    Two tags, so a test can tell the tag at HEAD from an earlier one.
    """
    path = tmp_path / "repo"
    path.mkdir()
    _run(path, "init", "-q")
    _run(path, "config", "user.email", "test@example.invalid")
    _run(path, "config", "user.name", "Test")
    for tag in (EARLIER_TAG, DEPLOYED_TAG):
        (path / f"{tag}.txt").write_text(tag)
        _run(path, "add", f"{tag}.txt")
        _run(path, "commit", "-q", "-m", f"release {tag}")
        _run(path, "tag", tag)
    return path


class TestExportPathReportsTheRunningCheckout:
    """On an export the checkout really is the producer, so it is reported."""

    def test_exact_tag_is_reported(self, repo: Path) -> None:
        identity = resolve_build_identity(repo)

        assert identity["build_tag"] == DEPLOYED_TAG
        assert identity["build_commit"] == _run(repo, "rev-parse", "HEAD")
        assert identity["build_identity_source"] == "export"

    def test_an_untagged_head_does_not_guess_the_nearest_tag(
        self,
        repo: Path,
    ) -> None:
        (repo / "later.txt").write_text("after the tag")
        _run(repo, "add", "later.txt")
        _run(repo, "commit", "-q", "-m", "unreleased work")

        identity = resolve_build_identity(repo)

        assert identity["build_tag"] is None
        assert "not exactly a tag" in str(identity["build_identity_detail"])

    def test_a_dirty_tree_is_reported(self, repo: Path) -> None:
        (repo / "scratch.txt").write_text("uncommitted")

        assert resolve_build_identity(repo)["build_tree_dirty"] is True


class TestFieldSet:
    """Consumers read named keys, so the set must not drift."""

    def test_export_path_writes_the_full_key_set(self, repo: Path) -> None:
        assert set(resolve_build_identity(repo)) == IDENTITY_KEYS


class TestNothingRaises:
    """A metadata nicety must never fail a seven-hour pipeline run."""

    def test_missing_checkout_is_reported_not_raised(
        self,
        tmp_path: Path,
    ) -> None:
        identity = resolve_build_identity(tmp_path)

        assert identity["build_tag"] is None
        assert "not a git checkout" in str(identity["build_identity_detail"])
