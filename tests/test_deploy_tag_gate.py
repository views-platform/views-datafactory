"""The monthly run refuses a pinned tag older than the newest release (#681).

Run against scratch git repositories: the comparison script on its own, and
the deployment gate as it stands in refresh_pipeline.sh, so the test sees the
same lines the server runs.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CHECK = ROOT / "scripts" / "check_deploy_tag.sh"
PIPELINE = ROOT / "scripts" / "refresh_pipeline.sh"


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
        env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
             "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"},
    ).stdout


def repo_with_tags(path: Path, tags: list[str], untagged_after: int = 0) -> Path:
    """A repository with one commit per tag, in order, then untagged commits."""
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    for i, tag in enumerate(tags):
        (path / "f").write_text(str(i))
        git(path, "add", "f")
        git(path, "commit", "-q", "-m", f"c{i}")
        git(path, "tag", tag)
    for j in range(untagged_after):
        (path / "f").write_text(f"later {j}")
        git(path, "commit", "-qam", f"later {j}")
    return path


def check(
    repo: Path, pinned: str, override: bool = False,
) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k != "VIEWS_ALLOW_OLD_TAG"}
    if override:
        env["VIEWS_ALLOW_OLD_TAG"] = "1"
    return subprocess.run(["bash", str(CHECK), pinned], cwd=repo, env=env,
                          capture_output=True, text=True, timeout=30)


class TestTheComparison:

    def test_the_newest_release_passes(self, tmp_path: Path) -> None:
        repo = repo_with_tags(tmp_path / "r", ["v1.0.0", "v1.1.0"])
        r = check(repo, "v1.1.0")
        assert r.returncode == 0
        assert r.stdout.strip() == "newest=v1.1.0 override=false"

    def test_an_older_release_is_refused_naming_both_and_the_fix(
        self, tmp_path: Path,
    ) -> None:
        repo = repo_with_tags(tmp_path / "r", ["v1.0.0", "v1.1.0"])
        r = check(repo, "v1.0.0")
        assert r.returncode == 1
        assert "v1.0.0 is older than the newest release, v1.1.0" in r.stderr
        assert "echo 'v1.1.0' > ~/.views-deploy-tag" in r.stderr
        assert r.stdout == ""

    def test_the_override_lets_an_older_release_run_and_says_so(
        self, tmp_path: Path,
    ) -> None:
        repo = repo_with_tags(tmp_path / "r", ["v1.0.0", "v1.1.0"])
        r = check(repo, "v1.0.0", override=True)
        assert r.returncode == 0
        assert r.stdout.strip() == "newest=v1.1.0 override=true"
        assert "VIEWS_ALLOW_OLD_TAG=1" in r.stderr

    def test_version_order_is_numeric(self, tmp_path: Path) -> None:
        # Text order puts v1.9.0 after v1.10.0; version order does not.
        repo = repo_with_tags(tmp_path / "r", ["v1.9.0", "v1.10.0"])
        assert check(repo, "v1.10.0").returncode == 0
        assert check(repo, "v1.9.0").returncode == 1

    def test_commits_after_the_newest_tag_do_not_count(
        self, tmp_path: Path,
    ) -> None:
        # Only a release tag is a release; untagged work on a branch is not.
        repo = repo_with_tags(tmp_path / "r", ["v1.0.0", "v1.1.0"],
                              untagged_after=3)
        assert check(repo, "v1.1.0").returncode == 0

    def test_a_pre_release_tag_does_not_count_as_newer(
        self, tmp_path: Path,
    ) -> None:
        repo = repo_with_tags(tmp_path / "r", ["v1.1.0", "v1.2.0-rc1"])
        assert check(repo, "v1.1.0").returncode == 0

    @pytest.mark.parametrize("pinned", ["v1.2.0-rc1", "release-1", "v9.9.9"])
    def test_a_tag_that_cannot_be_compared_is_refused(
        self, tmp_path: Path, pinned: str,
    ) -> None:
        # Not a release tag, or not in this repository: fail closed, even
        # with the override, which only lets a known older release run.
        repo = repo_with_tags(tmp_path / "r", ["v1.1.0", "v1.2.0-rc1", "release-1"])
        for override in (False, True):
            r = check(repo, pinned, override=override)
            assert r.returncode == 1
            assert "cannot be compared" in r.stderr

    def test_a_wrong_format_and_a_missing_tag_are_told_apart(
        self, tmp_path: Path,
    ) -> None:
        repo = repo_with_tags(tmp_path / "r", ["v1.0.0", "v1.1.0"])
        assert "is not a release tag" in check(repo, "release-1").stderr
        missing = check(repo, "v1.2.0").stderr
        assert "was not found after fetching tags" in missing
        assert "not a release tag" not in missing

    def test_newest_mode_prints_the_newest_release(self, tmp_path: Path) -> None:
        repo = repo_with_tags(tmp_path / "r", ["v1.9.0", "v1.10.0", "v1.11.0-rc1"])
        r = check(repo, "--newest")
        assert r.returncode == 0 and r.stdout.strip() == "v1.10.0"

    def test_the_status_page_names_the_same_newest_release(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # One definition of "newest release": the status page asks the
        # gate's script rather than sorting tags itself.
        import importlib.util

        repo = repo_with_tags(tmp_path / "r", ["v1.9.0", "v1.10.0", "v1.11.0-rc1"])
        spec = importlib.util.spec_from_file_location(
            "_generate_status", ROOT / "scripts" / "generate_status.py")
        mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        # Registered first: its dataclasses look themselves up by module.
        monkeypatch.setitem(sys.modules, "_generate_status", mod)
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        monkeypatch.chdir(repo)
        assert mod._get_latest_tag() == "v1.10.0"

    def test_no_release_tags_at_all_is_refused(self, tmp_path: Path) -> None:
        repo = repo_with_tags(tmp_path / "r", ["release-1"])
        r = check(repo, "release-1")
        assert r.returncode == 1
        assert "no release tags" in r.stderr


def gate_section() -> str:
    """The deployment gate exactly as refresh_pipeline.sh runs it."""
    text = PIPELINE.read_text()
    start = text.index("# ---- Deployment gate (C-98) ----")
    end = text.index("# uv sync writes platform-specific changes")
    return text[start:end]


def run_gate(tmp_path: Path, tag_file: str | None, tags: list[str],
             override: bool = False, withdrawn: tuple[str, ...] = (),
             ) -> tuple[subprocess.CompletedProcess, Path]:
    """Run the pipeline's gate in a clone of a scratch origin.

    The failure path is replaced by one that records it fired, so the test
    shows the ERR trap is reached; the success path prints GATE PASSED.
    """
    origin = repo_with_tags(tmp_path / "origin", tags)
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(origin), str(clone))
    for tag in withdrawn:
        # Deleted on origin after the server last fetched it.
        git(origin, "tag", "-d", tag)
    (clone / "scripts").mkdir(exist_ok=True)
    shutil.copy(CHECK, clone / "scripts" / "check_deploy_tag.sh")
    home = tmp_path / "home"
    home.mkdir()
    if tag_file is not None:
        (home / ".views-deploy-tag").write_text(tag_file + "\n")
    fired = tmp_path / "failure_path_fired"
    harness = (
        "set -euo pipefail\n"
        f"on_failure() {{ echo \"$CURRENT_STEP\" > '{fired}'; }}\n"
        "trap on_failure ERR\n"
        + gate_section()
        + 'echo "GATE PASSED $NEWEST_RELEASE $DEPLOY_TAG_OVERRIDE"\n'
    )
    env = {**os.environ, "HOME": str(home)}
    env.pop("VIEWS_ALLOW_OLD_TAG", None)
    if override:
        env["VIEWS_ALLOW_OLD_TAG"] = "1"
    r = subprocess.run(["bash", "-c", harness], cwd=clone, env=env,
                       capture_output=True, text=True, timeout=60)
    return r, fired


class TestTheRunsGate:

    def test_the_newest_tag_runs_as_today(self, tmp_path: Path) -> None:
        r, fired = run_gate(tmp_path, "v1.1.0", ["v1.0.0", "v1.1.0"])
        assert r.returncode == 0, r.stdout + r.stderr
        assert "GATE PASSED v1.1.0 false" in r.stdout
        assert not fired.exists()

    def test_an_older_tag_stops_the_run_through_the_failure_path(
        self, tmp_path: Path,
    ) -> None:
        r, fired = run_gate(tmp_path, "v1.0.0", ["v1.0.0", "v1.1.0"])
        assert r.returncode != 0
        assert "GATE PASSED" not in r.stdout
        assert fired.read_text().strip() == "deploy gate"

    def test_the_override_runs_and_is_recorded(self, tmp_path: Path) -> None:
        r, fired = run_gate(tmp_path, "v1.0.0", ["v1.0.0", "v1.1.0"],
                            override=True)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "GATE PASSED v1.1.0 true" in r.stdout
        assert not fired.exists()

    @pytest.mark.parametrize("tag_file", [None, "", "v9.9.9"])
    def test_every_other_refusal_reaches_the_failure_path_too(
        self, tmp_path: Path, tag_file: str | None,
    ) -> None:
        # No file, an empty file, and a tag not pushed yet (newer than every
        # fetched tag): each stops the run and now tells the monitor.
        r, fired = run_gate(tmp_path, tag_file, ["v1.0.0", "v1.1.0"])
        assert r.returncode != 0
        assert "GATE PASSED" not in r.stdout
        assert fired.read_text().strip() == "deploy gate"

    def test_a_withdrawn_release_stops_counting_as_the_newest(
        self, tmp_path: Path,
    ) -> None:
        # v1.1.0 was tagged, fetched by the server, then withdrawn by
        # deleting the tag on origin. The run on v1.0.0 must not be refused.
        r, fired = run_gate(tmp_path, "v1.0.0", ["v1.0.0", "v1.1.0"],
                            withdrawn=("v1.1.0",))
        assert r.returncode == 0, r.stdout + r.stderr
        assert "GATE PASSED v1.0.0 false" in r.stdout
        assert not fired.exists()

    def test_the_lock_is_taken_before_the_gate(self) -> None:
        # A second run started during a healthy one stops at the lock,
        # before it can check out another tag or report a failure.
        text = PIPELINE.read_text()
        assert text.index("flock -n 200") < text.index("# ---- Deployment gate (C-98)")

    def test_the_override_is_written_to_the_duration_record(self) -> None:
        text = PIPELINE.read_text()
        record = next(line for line in text.splitlines()
                      if "pipeline_duration" not in line and '"deploy_tag' in line
                      and "DURATION_FILE" in line)
        assert '\\"deploy_tag_override\\": $DEPLOY_TAG_OVERRIDE' in record
        assert '\\"newest_release\\": \\"$NEWEST_RELEASE\\"' in record
