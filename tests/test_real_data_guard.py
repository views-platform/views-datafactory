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

#: One file near the top and one three folders down, in folders and with
#: endings the listing must not single out.
_KEPT = (
    os.path.join("sub", "kept.parquet"),
    os.path.join("raw", "deep", "deeper", "kept.tif"),
    os.path.join("sub", "ledger.jsonl.lock"),
)


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A temporary checkout with files in each watched folder."""
    for root in conftest._REAL_DATA_ROOTS:
        for kept in _KEPT:
            path = tmp_path / root / kept
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"real")
    monkeypatch.setattr(conftest, "_CHECKOUT", tmp_path)
    return tmp_path


class TestTheGuardWatchesThisCheckout:
    def test_the_checkout_is_the_folder_holding_the_tests_and_the_data(
        self,
    ) -> None:
        """Not patched here: the folder the real guard watches."""
        assert (conftest._CHECKOUT / "pyproject.toml").is_file()
        assert Path(
            conftest.__file__,
        ).resolve() == conftest._CHECKOUT / "tests" / "conftest.py"
        assert conftest._CHECKOUT.is_absolute()

    def test_the_two_folders_are_data_and_provenance(self) -> None:
        assert conftest._REAL_DATA_ROOTS == ("data", "provenance")


class TestTheListingSeesEveryKindOfChange:
    def test_every_file_of_both_folders_is_listed(self, checkout: Path) -> None:
        assert set(conftest._real_data_files()) == {
            os.path.join(root, kept)
            for root in conftest._REAL_DATA_ROOTS for kept in _KEPT
        }

    @pytest.mark.parametrize("root", conftest._REAL_DATA_ROOTS)
    def test_a_new_file(self, checkout: Path, root: str) -> None:
        before = conftest._real_data_files()
        (checkout / root / "sub" / "new.jsonl").write_text("{}")
        assert conftest._real_data_files() != before

    @pytest.mark.parametrize("root", conftest._REAL_DATA_ROOTS)
    @pytest.mark.parametrize("kept", _KEPT)
    def test_a_file_written_again_with_the_same_size(
        self, checkout: Path, root: str, kept: str,
    ) -> None:
        target = checkout / root / kept
        before = conftest._real_data_files()
        stat = target.stat()
        target.write_bytes(b"fake")
        os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1))
        assert conftest._real_data_files() != before

    @pytest.mark.parametrize("root", conftest._REAL_DATA_ROOTS)
    @pytest.mark.parametrize("kept", _KEPT)
    def test_a_file_of_another_size_with_its_old_time(
        self, checkout: Path, root: str, kept: str,
    ) -> None:
        target = checkout / root / kept
        before = conftest._real_data_files()
        stat = target.stat()
        target.write_bytes(b"longer than before")
        os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        assert conftest._real_data_files() != before

    @pytest.mark.parametrize("root", conftest._REAL_DATA_ROOTS)
    @pytest.mark.parametrize("kept", _KEPT)
    def test_a_deleted_file(
        self, checkout: Path, root: str, kept: str,
    ) -> None:
        before = conftest._real_data_files()
        (checkout / root / kept).unlink()
        assert conftest._real_data_files() != before

    def test_a_file_outside_the_watched_folders_is_not_seen(
        self, checkout: Path,
    ) -> None:
        before = conftest._real_data_files()
        (checkout / "scratch.txt").write_text("x")
        assert conftest._real_data_files() == before


def _inner_conftest() -> str:
    """This repository's conftest, watching the folder it is copied into."""
    line = "_CHECKOUT = Path(__file__).resolve().parent.parent"
    source = Path(conftest.__file__).read_text()
    assert source.count(line) == 1
    return source.replace(line, "_CHECKOUT = Path(__file__).resolve().parent")


_INNER_SETUP = """
from pathlib import Path
import os
import pytest

HERE = Path(__file__).resolve().parent
"""


class TestTheGuardFailsTheTest:
    """Small suites run with this conftest in a temporary checkout."""

    def test_each_kind_of_change_fails_the_test_that_made_it(
        self, pytester: pytest.Pytester,
    ) -> None:
        for root in conftest._REAL_DATA_ROOTS:
            folder = pytester.path / root / "deep" / "deeper"
            folder.mkdir(parents=True)
            (folder / "kept.parquet").write_bytes(b"real")
            (folder / "other.tif").write_bytes(b"real")
        pytester.makeconftest(_inner_conftest())
        pytester.makepyfile(
            _INNER_SETUP + """
def test_a_writes_elsewhere(tmp_path):
    (tmp_path / "out.parquet").write_bytes(b"x")

def test_b_new_file_in_data():
    (HERE / "data" / "viewpoint.parquet").write_bytes(b"x")

def test_c_new_file_in_provenance():
    (HERE / "provenance" / "deep" / "ledger.jsonl").write_text("{}")

def test_d_rewrites_a_file_with_the_same_size():
    target = HERE / "data" / "deep" / "deeper" / "kept.parquet"
    stat = target.stat()
    target.write_bytes(b"fake")
    os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1))

def test_e_deletes_a_file():
    (HERE / "provenance" / "deep" / "deeper" / "other.tif").unlink()

def test_f_writes_elsewhere_again(tmp_path):
    (tmp_path / "out.parquet").write_bytes(b"x")
""",
        )
        result = pytester.runpytest("-p", "no:cacheprovider", "-rE")
        result.assert_outcomes(passed=6, errors=4)
        result.stdout.fnmatch_lines([
            "ERROR *test_b_new_file_in_data*",
            "ERROR *test_c_new_file_in_provenance*",
            "ERROR *test_d_rewrites_a_file_with_the_same_size*",
            "ERROR *test_e_deletes_a_file*",
        ])
        result.stdout.no_fnmatch_line("ERROR *test_a_writes_elsewhere*")
        result.stdout.no_fnmatch_line("ERROR *test_f_writes_elsewhere_again*")

    def test_a_clean_suite_passes(self, pytester: pytest.Pytester) -> None:
        (pytester.path / "data").mkdir()
        (pytester.path / "data" / "kept.parquet").write_bytes(b"real")
        pytester.makeconftest(_inner_conftest())
        pytester.makepyfile(
            _INNER_SETUP + """
def test_reads_only():
    assert (HERE / "data" / "kept.parquet").read_bytes() == b"real"
""",
        )
        result = pytester.runpytest("-p", "no:cacheprovider")
        result.assert_outcomes(passed=1)
        assert result.ret == pytest.ExitCode.OK


class TestTheSessionCheckSeesWhatNoTestOwns:
    @pytest.mark.parametrize("where", ["module fixture", "import"])
    def test_a_write_before_the_first_test_fails_the_run(
        self, pytester: pytest.Pytester, where: str,
    ) -> None:
        pytester.makeconftest(_inner_conftest())
        write = (
            '(HERE / "data").mkdir(exist_ok=True); '
            '(HERE / "data" / "x.parquet").write_bytes(b"x")'
        )
        if where == "import":
            body = write + """

def test_nothing():
    pass
"""
        else:
            body = """
@pytest.fixture(scope="module", autouse=True)
def _build_once():
    """ + write + """

def test_nothing():
    pass
"""
        pytester.makepyfile(_INNER_SETUP + body)
        result = pytester.runpytest("-p", "no:cacheprovider")
        assert result.ret == pytest.ExitCode.TESTS_FAILED
        result.stdout.fnmatch_lines(["*REAL DATA CHANGED DURING THE TEST SESSION*"])
