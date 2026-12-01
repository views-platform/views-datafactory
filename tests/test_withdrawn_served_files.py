"""A file withdrawn from the server stays withdrawn (#680).

Nothing regenerates a withdrawn file, so a link left on the host keeps serving
a stale copy without any error. verify_server_hardening.py fails while one is
present, and no guide may tell an operator to link one again.
"""

from __future__ import annotations

import importlib.util
import inspect
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def hardening() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "_verify_server_hardening_for_tests",
        ROOT / "scripts" / "verify_server_hardening.py",
    )
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def test_dataframe_parquet_is_withdrawn_not_served(hardening: ModuleType) -> None:
    assert "dataframe.parquet" in hardening.WITHDRAWN
    assert not set(hardening.WITHDRAWN) & set(hardening.SERVED_LINKS)


def test_a_withdrawn_file_still_present_is_reported(
    hardening: ModuleType, tmp_path: Path,
) -> None:
    (tmp_path / "dataframe.parquet").write_bytes(b"stale")
    assert hardening.still_served(tmp_path, ("dataframe.parquet",)) == [
        "dataframe.parquet"
    ]


def test_a_dangling_link_to_a_withdrawn_file_is_reported(
    hardening: ModuleType, tmp_path: Path,
) -> None:
    (tmp_path / "dataframe.parquet").symlink_to(tmp_path / "gone" / "x.parquet")
    assert hardening.still_served(tmp_path, ("dataframe.parquet",)) == [
        "dataframe.parquet"
    ]


def test_a_directory_with_a_withdrawn_name_is_reported(
    hardening: ModuleType, tmp_path: Path,
) -> None:
    (tmp_path / "dataframe.parquet").mkdir()
    assert hardening.still_served(tmp_path, ("dataframe.parquet",)) == [
        "dataframe.parquet"
    ]


def test_every_withdrawn_name_is_looked_at(
    hardening: ModuleType, tmp_path: Path,
) -> None:
    (tmp_path / "second.parquet").write_bytes(b"stale")
    assert hardening.still_served(
        tmp_path, ("dataframe.parquet", "second.parquet"),
    ) == ["second.parquet"]


def test_nothing_is_reported_once_removed(
    hardening: ModuleType, tmp_path: Path,
) -> None:
    (tmp_path / "grid.zarr").mkdir()
    assert hardening.still_served(tmp_path, ("dataframe.parquet",)) == []


def _run_check_withdrawn(
    hardening: ModuleType, served_dir: Path, monkeypatch: pytest.MonkeyPatch,
) -> tuple[int, int]:
    monkeypatch.setattr(hardening, "passed", 0)
    monkeypatch.setattr(hardening, "failed", 0)
    hardening.check_withdrawn(served_dir)
    return hardening.passed, hardening.failed


def test_the_hardening_check_fails_while_the_file_is_served(
    hardening: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "dataframe.parquet").symlink_to(tmp_path / "gone")
    passed, failed = _run_check_withdrawn(hardening, tmp_path, monkeypatch)
    assert (passed, failed) == (0, len(hardening.WITHDRAWN))
    assert f"remove {tmp_path / 'dataframe.parquet'}" in capsys.readouterr().out


def test_the_hardening_check_passes_once_removed(
    hardening: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    passed, failed = _run_check_withdrawn(hardening, tmp_path, monkeypatch)
    assert (passed, failed) == (len(hardening.WITHDRAWN), 0)
    assert "remove" not in capsys.readouterr().out


def test_main_runs_the_withdrawn_check_on_the_served_directory(
    hardening: ModuleType,
) -> None:
    # main() needs root and the service account, so it cannot run here.
    # Its source must call the check with the default, served directory.
    source = inspect.getsource(hardening.main)
    assert "check_withdrawn()" in source
    assert inspect.signature(hardening.check_withdrawn).parameters[
        "served_dir"
    ].default == hardening.SYMLINK_DIR == Path("/srv/views-data")


# The guides an operator follows, and the two READMEs. ADRs are records of
# their time and are not instructions, so they are left out.
_OPERATOR_DOCS = [
    ROOT / "README.md",
    ROOT / "data" / "README.md",
    *sorted((ROOT / "docs" / "guides").rglob("*.md")),
    *sorted((ROOT / "docs" / "CICs").rglob("*.md")),
]


def test_documents_name_a_withdrawn_file_only_to_say_it_was_withdrawn(
    hardening: ModuleType,
) -> None:
    # Any other mention — a link, a copy, a URL, a loop over file names —
    # tells someone to serve or fetch it again.
    offenders = [
        f"{path.relative_to(ROOT)}: {line.strip()}"
        for path in _OPERATOR_DOCS
        for line in path.read_text().splitlines()
        if any(name in line for name in hardening.WITHDRAWN)
        and not any(word in line.lower() for word in ("withdrawn", "removed"))
    ]
    assert offenders == []
