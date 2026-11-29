"""The store must never claim a release that did not build it.

``stamped_build_identity`` exists because the obvious implementation is
wrong. A store exported on 2026-11-22 was built by v1.19.0; stamping it on
2026-12-01 while the box is checked out at a later release must not record
that later release. These tests pin that: the stamped identity comes from
what the operator states, never from the running checkout.

Each test builds its own throwaway repository with known tags, so nothing
here depends on this checkout's branch, tags or CI fetch depth and nothing
needs to skip.

Red tests — they assert the failure mode is absent, not that a feature works.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from datafactory_provenance.build_identity import (
    resolve_build_identity,
    stamped_build_identity,
)

STAMP_KEYS = {
    "build_tag",
    "build_commit",
    "build_tree_dirty",
    "build_package_version",
    "build_identity_source",
    "build_identity_resolved_at",
    "build_identity_detail",
}

PRODUCER_TAG = "v1.19.0"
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

    This is the production situation the stamper must get right: the store
    was built by PRODUCER_TAG, and the box is sitting on DEPLOYED_TAG.
    """
    path = tmp_path / "repo"
    path.mkdir()
    _run(path, "init", "-q")
    _run(path, "config", "user.email", "test@example.invalid")
    _run(path, "config", "user.name", "Test")
    for tag in (PRODUCER_TAG, DEPLOYED_TAG):
        (path / f"{tag}.txt").write_text(tag)
        _run(path, "add", f"{tag}.txt")
        _run(path, "commit", "-q", "-m", f"release {tag}")
        _run(path, "tag", tag)
    return path


class TestStampedNeverReportsTheCheckout:
    """The defect this module was rewritten to remove."""

    def test_the_deployed_release_is_not_recorded(self, repo: Path) -> None:
        """The whole point: HEAD is DEPLOYED_TAG, the store is not."""
        identity = stamped_build_identity(repo, PRODUCER_TAG)

        assert identity["build_tag"] == PRODUCER_TAG
        assert identity["build_tag"] != DEPLOYED_TAG

    def test_the_commit_is_the_stated_tags_not_head(self, repo: Path) -> None:
        identity = stamped_build_identity(repo, PRODUCER_TAG)

        assert identity["build_commit"] == _run(
            repo, "rev-list", "-n", "1", f"refs/tags/{PRODUCER_TAG}",
        )
        assert identity["build_commit"] != _run(repo, "rev-parse", "HEAD")

    def test_unobservable_fields_stay_null(self, repo: Path) -> None:
        """A past build's tree state and wheel cannot be seen now."""
        identity = stamped_build_identity(repo, PRODUCER_TAG)

        assert identity["build_tree_dirty"] is None
        assert identity["build_package_version"] is None

    def test_unknown_producer_records_no_tag(self, repo: Path) -> None:
        identity = stamped_build_identity(repo, None)

        assert identity["build_tag"] is None
        assert identity["build_commit"] is None
        assert "not known" in str(identity["build_identity_detail"])

    def test_nonexistent_tag_is_refused_not_recorded(self, repo: Path) -> None:
        """A typo must not become the store's declared release."""
        identity = stamped_build_identity(repo, "v1.19")

        assert identity["build_tag"] is None
        assert "not a tag in this repository" in str(
            identity["build_identity_detail"],
        )

    def test_source_marks_the_assertion(self, repo: Path) -> None:
        identity = stamped_build_identity(repo, PRODUCER_TAG)

        assert identity["build_identity_source"] == "stamped"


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


class TestFieldSetIsStableAcrossBothPaths:
    """Consumers read named keys, so both paths must write the same set."""

    def test_export_path_writes_the_full_key_set(self, repo: Path) -> None:
        assert set(resolve_build_identity(repo)) == STAMP_KEYS

    def test_stamped_path_writes_the_full_key_set(self, repo: Path) -> None:
        assert set(stamped_build_identity(repo, None)) == STAMP_KEYS


class TestNothingRaises:
    """A metadata nicety must never fail a seven-hour pipeline run."""

    def test_missing_checkout_is_reported_not_raised(
        self,
        tmp_path: Path,
    ) -> None:
        identity = resolve_build_identity(tmp_path)

        assert identity["build_tag"] is None
        assert "not a git checkout" in str(identity["build_identity_detail"])

    def test_stamping_outside_a_checkout_refuses_the_tag(
        self,
        tmp_path: Path,
    ) -> None:
        identity = stamped_build_identity(tmp_path, PRODUCER_TAG)

        assert identity["build_tag"] is None
