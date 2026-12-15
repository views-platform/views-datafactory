"""The guard that keeps tests out of the checkout's real data (#741).

``_real_data_untouched`` in ``conftest.py`` fails a test that creates,
changes or deletes a file under ``data/`` or ``provenance/``. These tests
point the guard's file listing at a temporary checkout and make each kind
of change there.
"""

from __future__ import annotations

import os
from pathlib import Path

import conftest
import pytest


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A temporary checkout with one file in each watched folder."""
    for root in conftest._REAL_DATA_ROOTS:
        (tmp_path / root / "sub").mkdir(parents=True)
        (tmp_path / root / "sub" / "kept.parquet").write_bytes(b"real")
    monkeypatch.setattr(conftest, "_CHECKOUT", tmp_path)
    return tmp_path


class TestTheListingSeesEveryKindOfChange:
    def test_both_folders_are_watched(self, checkout: Path) -> None:
        assert set(conftest._real_data_files()) == {
            os.path.join("data", "sub", "kept.parquet"),
            os.path.join("provenance", "sub", "kept.parquet"),
        }

    @pytest.mark.parametrize("root", conftest._REAL_DATA_ROOTS)
    def test_a_new_file(self, checkout: Path, root: str) -> None:
        before = conftest._real_data_files()
        (checkout / root / "sub" / "new.jsonl").write_text("{}")
        assert conftest._real_data_files() != before

    @pytest.mark.parametrize("root", conftest._REAL_DATA_ROOTS)
    def test_a_file_written_again_with_the_same_size(
        self, checkout: Path, root: str,
    ) -> None:
        target = checkout / root / "sub" / "kept.parquet"
        before = conftest._real_data_files()
        stat = target.stat()
        target.write_bytes(b"fake")
        os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1))
        assert conftest._real_data_files() != before

    @pytest.mark.parametrize("root", conftest._REAL_DATA_ROOTS)
    def test_a_deleted_file(self, checkout: Path, root: str) -> None:
        before = conftest._real_data_files()
        (checkout / root / "sub" / "kept.parquet").unlink()
        assert conftest._real_data_files() != before

    def test_a_file_outside_the_watched_folders_is_not_seen(
        self, checkout: Path,
    ) -> None:
        before = conftest._real_data_files()
        (checkout / "scratch.txt").write_text("x")
        assert conftest._real_data_files() == before


class TestTheGuardFailsTheTest:
    def test_a_test_that_writes_into_data_fails(
        self, pytester: pytest.Pytester,
    ) -> None:
        """Run a small suite with this conftest in a temporary checkout."""
        source = Path(conftest.__file__).read_text()
        pytester.makeconftest(
            source.replace(
                "_CHECKOUT = Path(__file__).resolve().parent.parent",
                "_CHECKOUT = Path(__file__).resolve().parent",
            ),
        )
        pytester.makepyfile(
            """
            from pathlib import Path

            HERE = Path(__file__).resolve().parent

            def test_writes_real_data():
                (HERE / "data").mkdir(exist_ok=True)
                (HERE / "data" / "viewpoint.parquet").write_bytes(b"x")

            def test_writes_a_ledger():
                (HERE / "provenance").mkdir(exist_ok=True)
                (HERE / "provenance" / "ledger.jsonl").write_text("{}")

            def test_writes_elsewhere(tmp_path):
                (tmp_path / "out.parquet").write_bytes(b"x")
            """,
        )
        result = pytester.runpytest("-p", "no:cacheprovider")
        result.assert_outcomes(passed=3, errors=2)
        result.stdout.fnmatch_lines(["*created, changed or deleted 1 file(s)*"])
