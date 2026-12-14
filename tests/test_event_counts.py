"""``datafactory_query.event_counts``: the country output of the reader
takes its event columns from the served country table, not from sums over
cells by label (ADR-058, #785).

The numbers are chosen so the two differ: by label, country 1 has 12 deaths
in January 2020; counted from the events it has 7, and country 2 has 5.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from datafactory_query.event_counts import (
    ServedCounts,
    reference_location,
    served_event_counts,
    store_identity,
    with_event_counts,
)

JAN, FEB = 481, 482
IDENTITY = {
    "contract_version": "1.2.0", "build_commit": "abc123",
    "source_digest": "8c0c614735edbcc7",
}
TABLE = (
    "month_id,country_id,ged_sb_best,pop_count,acled_count\n"
    "481,1,7.0,100.5,3.0\n481,2,5.0,50.0,0.0\n"
    "482,1,0.0,100.5,1.0\n482,2,2.0,50.0,4.0\n481,9,1.0,,0.0\n482,9,0.0,,0.0\n"
)


def _store(path: Path, **attrs: object) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / ".zmetadata").write_text(json.dumps(
        {"metadata": {".zattrs": {**IDENTITY, **attrs}}}))
    return path


def _reference(path: Path, table: str = TABLE, **index: object) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "index.json").write_text(json.dumps({
        **IDENTITY,
        "event_columns": {"columns": ["ged_sb_best", "acled_count"]},
        **index,
    }))
    (path / "country_month.csv").write_text(table)
    return path


def _by_label(epoch_shift: int = 0) -> pd.DataFrame:
    """What the grid gives: country 2's five deaths under country 1."""
    index = pd.MultiIndex.from_tuples(
        [(JAN + epoch_shift, 1), (JAN + epoch_shift, 2),
         (FEB + epoch_shift, 1), (FEB + epoch_shift, 2)],
        names=["month_id", "country_id"],
    )
    return pd.DataFrame({
        "ged_sb_best": np.array([12, 0, 0, 2], dtype=np.float32),
        "pop_count": np.array([90.0, 40.0, 90.0, 40.0], dtype=np.float32),
    }, index=index)


class TestWhereTheReferenceSetIs:
    @pytest.mark.parametrize(("store", "given", "expected"), [
        ("https://host.example/grid.zarr", None, "https://host.example/reference"),
        ("https://host.example/data/grid.zarr/", None,
         "https://host.example/data/reference"),
        ("/srv/views-data/grid.zarr", None, "/srv/views-data/reference"),
        (Path("data/assembled/grid.zarr"), None, "data/assembled/reference"),
        ("grid.zarr", None, "reference"),
        ("https://host.example/grid.zarr", "https://other.example/ref/",
         "https://other.example/ref"),
        ("/srv/grid.zarr", Path("/somewhere/else"), "/somewhere/else"),
    ])
    def test_beside_the_store_unless_given(
        self, store: object, given: object, expected: str,
    ) -> None:
        assert reference_location(store, given) == expected  # type: ignore[arg-type]


class TestTheStoresIdentity:
    def test_a_store_publishes_both_fields(self, tmp_path: Path) -> None:
        assert store_identity(_store(tmp_path / "grid.zarr"), None) == IDENTITY

    def test_an_older_store_and_an_npy_directory_have_none(
        self, tmp_path: Path,
    ) -> None:
        # The three cases that mean "from before event counts", and no other.
        assert store_identity(
            _store(tmp_path / "a.zarr", contract_version=None), None) is None
        assert store_identity(
            _store(tmp_path / "b.zarr", contract_version="1.1.0"), None) is None
        assert store_identity(_store(tmp_path / "assembled"), None) is None

    @pytest.mark.parametrize("version", ["1.2", "1.2.0", "1.10.0", "2.0"])
    def test_a_store_from_1_2_0_on_has_one(
        self, tmp_path: Path, version: str,
    ) -> None:
        identity = store_identity(
            _store(tmp_path / "grid.zarr", contract_version=version), None)
        assert identity == {**IDENTITY, "contract_version": version}

    @pytest.mark.parametrize("version", [
        "1.2.0rc1", "v1.2.0", "1.3.0-beta", "1.2.0+local", "not a version",
        "1", "1.2.0.0", "",
    ])
    def test_a_version_that_is_not_a_version_is_refused_not_read_as_old(
        self, tmp_path: Path, version: str,
    ) -> None:
        store = _store(tmp_path / "grid.zarr", contract_version=version)
        with pytest.raises(ValueError, match="not a version of the form"):
            store_identity(store, None)

    @pytest.mark.parametrize("field", ["build_commit", "source_digest"])
    def test_a_new_store_without_its_commit_or_digest_is_refused(
        self, tmp_path: Path, field: str,
    ) -> None:
        store = _store(tmp_path / "grid.zarr", **{field: None})
        with pytest.raises(ValueError, match=rf"does not publish \['{field}'\]"):
            store_identity(store, None)

    def test_a_store_whose_metadata_cannot_be_read_is_refused(
        self, tmp_path: Path,
    ) -> None:
        # No consolidated metadata at all, and metadata that is not JSON or
        # not a store's: none of them says "older store".
        (tmp_path / "bare.zarr").mkdir()
        with pytest.raises(FileNotFoundError, match="the store's metadata"):
            store_identity(tmp_path / "bare.zarr", None)
        for name, text in (("a", "not json"), ("b", "{}"), ("c", "[1]"),
                           ("d", '{"metadata": {".zattrs": 3}}')):
            store = tmp_path / f"{name}.zarr"
            store.mkdir()
            (store / ".zmetadata").write_text(text)
            with pytest.raises(ValueError, match="not the combined metadata"):
                store_identity(store, None)


class TestFetchingTheCounts:
    def test_the_event_columns_of_the_table_beside_the_store(
        self, tmp_path: Path,
    ) -> None:
        store = _store(tmp_path / "grid.zarr")
        _reference(tmp_path / "reference")
        served = served_event_counts(store)

        assert served is not None
        assert sorted(served.columns) == ["acled_count", "ged_sb_best"]
        assert served.month_ids.tolist() == [481, 481, 482, 482, 481, 482]
        assert served.country_ids.tolist() == [1, 2, 1, 2, 9, 9]
        assert served.columns["ged_sb_best"].tolist() == [7, 5, 0, 2, 1, 0]

    def test_a_reference_set_given_by_path(self, tmp_path: Path) -> None:
        store = _store(tmp_path / "grid.zarr")
        elsewhere = _reference(tmp_path / "elsewhere")
        assert served_event_counts(store, elsewhere) is not None
        assert served_event_counts(store, str(elsewhere) + "/") is not None

    def test_a_remote_store_and_reference_set(self) -> None:
        import fsspec

        fs = fsspec.filesystem("memory")
        fs.pipe("/remote/grid.zarr/.zmetadata", json.dumps(
            {"metadata": {".zattrs": IDENTITY}}).encode())
        fs.pipe("/remote/reference/index.json", json.dumps({
            **IDENTITY, "event_columns": {"columns": ["ged_sb_best"]},
        }).encode())
        fs.pipe("/remote/reference/country_month.csv", TABLE.encode())
        try:
            served = served_event_counts("memory://remote/grid.zarr", None, {})
        finally:
            fs.rm("/remote", recursive=True)
        assert served is not None
        assert list(served.columns) == ["ged_sb_best"]
        assert served.location == "memory://remote/reference"

    @pytest.mark.parametrize("attrs", [
        {"contract_version": "1.1.0"}, {"contract_version": "0.9.9"},
        {"contract_version": None}, {"contract_version": "1.1"},
    ])
    def test_an_older_store_has_only_label_sums_and_says_so(
        self, tmp_path: Path, attrs: dict,
    ) -> None:
        store = _store(tmp_path / "grid.zarr", **attrs)
        _reference(tmp_path / "reference")
        with pytest.warns(UserWarning, match="sums over grid cells"):
            assert served_event_counts(store) is None

    def test_an_npy_directory_has_only_label_sums_and_says_so(
        self, tmp_path: Path,
    ) -> None:
        _reference(tmp_path / "reference")
        with pytest.warns(UserWarning, match="sums over grid cells"):
            assert served_event_counts(_store(tmp_path / "assembled")) is None

    @pytest.mark.parametrize("version", ["1.2.0", "1.2.1", "1.10.0", "2.0.0"])
    def test_from_1_2_0_on_there_is_no_falling_back(
        self, tmp_path: Path, version: str,
    ) -> None:
        store = _store(tmp_path / "grid.zarr", contract_version=version)
        with pytest.raises(FileNotFoundError, match="pass reference_dir"):
            served_event_counts(store)

    def test_a_reference_set_without_its_table_is_refused(
        self, tmp_path: Path,
    ) -> None:
        store = _store(tmp_path / "grid.zarr")
        (_reference(tmp_path / "reference") / "country_month.csv").unlink()
        with pytest.raises(FileNotFoundError, match=r"country_month\.csv"):
            served_event_counts(store)

    @pytest.mark.parametrize("other", [
        {"build_commit": "def456"}, {"contract_version": "1.3.0"},
        {"build_commit": None},
        # the same code, another month's data
        {"source_digest": "0000000000000000"}, {"source_digest": None},
    ])
    def test_a_reference_set_of_another_store_is_refused(
        self, tmp_path: Path, other: dict,
    ) -> None:
        store = _store(tmp_path / "grid.zarr")
        _reference(tmp_path / "reference", **other)
        with pytest.raises(ValueError, match="made with another store"):
            served_event_counts(store)

    @pytest.mark.parametrize("event_columns", [None, {}, {"columns": "ged"}])
    def test_a_reference_set_that_does_not_name_its_event_columns_is_refused(
        self, tmp_path: Path, event_columns: object,
    ) -> None:
        store = _store(tmp_path / "grid.zarr")
        _reference(tmp_path / "reference", event_columns=event_columns)
        with pytest.raises(ValueError, match="event_columns"):
            served_event_counts(store)

    def test_a_table_without_a_named_event_column_is_refused(
        self, tmp_path: Path,
    ) -> None:
        store = _store(tmp_path / "grid.zarr")
        _reference(tmp_path / "reference", event_columns={
            "columns": ["ged_sb_best", "ged_os_best"]})
        with pytest.raises(
            ValueError, match=r"lacks the columns \['ged_os_best'\]",
        ):
            served_event_counts(store)

    def test_a_table_with_an_empty_event_value_is_refused(
        self, tmp_path: Path,
    ) -> None:
        store = _store(tmp_path / "grid.zarr")
        _reference(tmp_path / "reference", TABLE.replace("481,2,5.0,", "481,2,,"))
        with pytest.raises(ValueError, match=r"empty values in \['ged_sb_best'\]"):
            served_event_counts(store)

    def test_a_table_with_no_rows_gives_a_clear_refusal(
        self, tmp_path: Path,
    ) -> None:
        store = _store(tmp_path / "grid.zarr")
        _reference(tmp_path / "reference", TABLE.splitlines()[0] + "\n")
        served = served_event_counts(store)
        assert served is not None
        with pytest.raises(ValueError, match="no row in country_month.csv"):
            with_event_counts(_by_label(), served, 1980)


class TestPuttingThemIntoTheTable:
    def _served(self, tmp_path: Path) -> ServedCounts:
        store = _store(tmp_path / "grid.zarr")
        _reference(tmp_path / "reference")
        served = served_event_counts(store)
        assert served is not None
        return served

    def test_event_columns_are_replaced_and_cell_columns_are_not(
        self, tmp_path: Path,
    ) -> None:
        by_label = _by_label()
        out = with_event_counts(by_label, self._served(tmp_path), 1980)

        assert out["ged_sb_best"].tolist() == [7, 5, 0, 2]
        assert out["pop_count"].tolist() == [90, 40, 90, 40]
        assert out.index.equals(by_label.index)
        assert out["ged_sb_best"].dtype == np.float32
        # the frame handed in is not changed
        assert by_label["ged_sb_best"].tolist() == [12, 0, 0, 2]
        # an event column the request did not ask for is not added, and a
        # country with events and no cell (9) is not added either
        assert list(out.columns) == ["ged_sb_best", "pop_count"]

    def test_rows_in_another_order(self, tmp_path: Path) -> None:
        by_label = _by_label().iloc[[3, 0, 2, 1]]
        out = with_event_counts(by_label, self._served(tmp_path), 1980)
        assert out["ged_sb_best"].tolist() == [2, 7, 0, 5]

    def test_month_ids_on_another_epoch(self, tmp_path: Path) -> None:
        # epoch 0: month id = year * 12 + month, 1980 * 12 above VIEWS
        shifted = _by_label(epoch_shift=1980 * 12)
        out = with_event_counts(shifted, self._served(tmp_path), 0)
        assert out["ged_sb_best"].tolist() == [7, 5, 0, 2]
        with pytest.raises(ValueError, match="no row in country_month.csv"):
            with_event_counts(shifted, self._served(tmp_path), 1980)

    @pytest.mark.parametrize(("month", "country"), [(483, 1), (481, 3), (480, 2)])
    def test_a_row_the_served_table_does_not_have_is_refused(
        self, tmp_path: Path, month: int, country: int,
    ) -> None:
        by_label = _by_label()
        by_label.index = pd.MultiIndex.from_tuples(
            [(month, country), *by_label.index[1:]], names=by_label.index.names)
        with pytest.raises(
            ValueError, match=rf"first: month {month}, country {country}",
        ):
            with_event_counts(by_label, self._served(tmp_path), 1980)

    def test_a_served_table_that_repeats_a_row_is_refused(
        self, tmp_path: Path,
    ) -> None:
        store = _store(tmp_path / "grid.zarr")
        _reference(tmp_path / "reference", TABLE + "481,1,99.0,1.0,0.0\n")
        served = served_event_counts(store)
        assert served is not None
        with pytest.raises(ValueError, match="repeats a"):
            with_event_counts(_by_label(), served, 1980)

    def test_negative_codes_in_the_served_table_shadow_nothing(
        self, tmp_path: Path,
    ) -> None:
        # A country absent from the table must not be matched to another
        # month's row of a negative code.
        store = _store(tmp_path / "grid.zarr")
        _reference(tmp_path / "reference", TABLE + "482,-2,60.0,,0.0\n")
        served = served_event_counts(store)
        assert served is not None
        by_label = _by_label()
        by_label.index = pd.MultiIndex.from_tuples(
            [(481, 5), *by_label.index[1:]], names=by_label.index.names)
        with pytest.raises(ValueError, match="first: month 481, country 5"):
            with_event_counts(by_label, served, 1980)

    def test_no_event_column_requested_or_no_row(self, tmp_path: Path) -> None:
        served = self._served(tmp_path)
        only_cells = _by_label()[["pop_count"]]
        assert with_event_counts(only_cells, served, 1980) is only_cells
        empty = _by_label().iloc[:0]
        assert with_event_counts(empty, served, 1980) is empty
