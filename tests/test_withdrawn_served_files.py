"""A file withdrawn from the server stays withdrawn (#680).

Nothing regenerates a withdrawn file, so a link left on the host keeps serving
a stale copy without any error. verify_server_hardening.py fails while one is
present, and no guide may tell an operator to link one again.
"""

from __future__ import annotations

import importlib.util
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


def test_nothing_is_reported_once_removed(
    hardening: ModuleType, tmp_path: Path,
) -> None:
    (tmp_path / "grid.zarr").mkdir()
    assert hardening.still_served(tmp_path, ("dataframe.parquet",)) == []


def test_no_guide_links_a_withdrawn_file(hardening: ModuleType) -> None:
    offenders = [
        f"{path.relative_to(ROOT)}: {line.strip()}"
        for path in sorted((ROOT / "docs").rglob("*.md"))
        for line in path.read_text().splitlines()
        if "ln -s" in line
        and any(name in line for name in hardening.WITHDRAWN)
    ]
    assert offenders == []
