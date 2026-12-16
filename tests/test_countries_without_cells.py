"""The reader names the countries with events that it cannot give a row (#797).

``load_dataset(output_format="country_month")`` returns a row for each
country with a cell in the region. A country with events and no cell on
the grid has none, so since the country totals count events (ADR-058) its
events are in no row the caller gets. The reader says which countries, and
how much they hold. It does not add rows for them.
"""

from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from test_event_counts_wiring import IDENTITY, _tiny_store

from datafactory_query.dataset import load_dataset
from datafactory_query.event_counts import (
    ServedCounts,
    served_event_counts,
    warn_of_countries_without_cells,
)

JAN, FEB = 481, 482
#: Country 9 has one death in January and no cell; country 8 is listed as
#: without a cell and has no event at all.
TABLE = (
    "month_id,country_id,ged_sb_best,acled_count\n"
    "481,1,7.0,3.0\n481,2,5.0,0.0\n482,1,0.0,1.0\n482,2,2.0,4.0\n"
    "481,9,1.0,0.0\n482,9,0.0,0.0\n481,8,0.0,0.0\n482,8,0.0,0.0\n"
)
WITHOUT_CELLS = {"9": "Smallland", "8": "Quietland"}


def _reference(path: Path, countries: object = WITHOUT_CELLS) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "index.json").write_text(json.dumps({
        **IDENTITY,
        "event_columns": {
            "columns": ["ged_sb_best", "acled_count"],
            "units_without_cells": {"countries": countries},
        },
    }))
    (path / "country_month.csv").write_text(TABLE)
    return path


def _served() -> ServedCounts:
    rows = [line.split(",") for line in TABLE.strip().splitlines()[1:]]
    return ServedCounts(
        np.array([int(r[0]) for r in rows]),
        np.array([int(r[1]) for r in rows]),
        {
            "ged_sb_best": np.array([float(r[2]) for r in rows]),
            "acled_count": np.array([float(r[3]) for r in rows]),
        },
        "there",
        {9: "Smallland", 8: "Quietland"},
    )


def _frame(months: list[int], columns: tuple[str, ...] = ("ged_sb_best",)):
    index = pd.MultiIndex.from_product(
        [months, [1, 2]], names=["month_id", "country_id"],
    )
    return pd.DataFrame(
        {c: np.zeros(len(index), dtype=np.float32) for c in columns}, index=index,
    )


def _messages(frame: pd.DataFrame, served: ServedCounts, epoch: int = 1980):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        warn_of_countries_without_cells(frame, served, epoch)
    return [str(w.message) for w in caught]


class TestWhichCountriesAreNamed:
    def test_a_country_with_events_in_the_months_read_is_named_with_its_total(
        self,
    ) -> None:
        (message,) = _messages(_frame([JAN, FEB]), _served())
        assert message.startswith("1 country with events in the months read has")
        assert "Smallland (code 9)" in message
        assert "Together they hold 1 ged_sb_best." in message
        assert "country_month.csv at there" in message

    def test_a_listed_country_without_events_is_not_named(self) -> None:
        (message,) = _messages(_frame([JAN, FEB]), _served())
        assert "Quietland" not in message

    def test_nothing_is_said_for_months_in_which_it_has_no_event(self) -> None:
        assert _messages(_frame([FEB]), _served()) == []

    def test_nothing_is_said_for_a_column_in_which_it_has_no_event(self) -> None:
        assert _messages(_frame([JAN, FEB], ("acled_count",)), _served()) == []

    def test_every_requested_event_column_is_totalled(self) -> None:
        (message,) = _messages(
            _frame([JAN, FEB], ("ged_sb_best", "acled_count")), _served(),
        )
        assert "Together they hold 1 ged_sb_best, 0 acled_count." in message

    def test_a_country_with_cells_outside_the_region_is_not_named(self) -> None:
        """It has events and no row here, but it is not without a cell: it
        is missing because of the region. Only the listed ones are named."""
        served = _served()
        elsewhere = ServedCounts(
            np.append(served.month_ids, JAN), np.append(served.country_ids, 5),
            {c: np.append(v, 3.0) for c, v in served.columns.items()},
            served.location, served.without_cells,
        )
        (message,) = _messages(_frame([JAN, FEB]), elsewhere)
        assert "code 5" not in message
        assert "Together they hold 1 ged_sb_best." in message

    def test_a_listed_country_that_has_a_row_is_not_named(self) -> None:
        """Its events are in that row; "no row here" would be false."""
        index = pd.MultiIndex.from_product(
            [[JAN], [1, 2, 9]], names=["month_id", "country_id"],
        )
        frame = pd.DataFrame(
            {"ged_sb_best": np.zeros(3, dtype=np.float32)}, index=index,
        )
        assert _messages(frame, _served()) == []

    def test_months_on_another_epoch_are_matched(self) -> None:
        frame = _frame([2020 * 12 + 1])
        (message,) = _messages(frame, _served(), epoch=0)
        assert "Smallland (code 9)" in message

    def test_two_countries_are_counted_and_summed(self) -> None:
        served = _served()
        served.columns["ged_sb_best"][-2] = 4.0  # country 8, January
        (message,) = _messages(_frame([JAN]), served)
        assert message.startswith("2 countries with events in the months read have")
        assert "Quietland (code 8); Smallland (code 9)" in message
        assert "Together they hold 5 ged_sb_best." in message

    def test_more_than_ten_are_counted_not_all_listed(self) -> None:
        n = 13
        served = ServedCounts(
            np.full(n, JAN), np.arange(100, 100 + n),
            {"ged_sb_best": np.ones(n)}, "there",
            {100 + i: f"Land {i}" for i in range(n)},
        )
        (message,) = _messages(_frame([JAN]), served)
        assert message.startswith("13 countries")
        assert "Land 9 (code 109); and 3 more" in message
        assert "Land 10" not in message
        assert "Together they hold 13 ged_sb_best." in message

    def test_no_list_in_the_reference_set_means_nothing_to_say(self) -> None:
        served = _served()._replace(without_cells={})
        assert _messages(_frame([JAN, FEB]), served) == []


class TestTheListComesFromTheReferenceSet:
    def _store(self, tmp_path: Path) -> Path:
        store = tmp_path / "grid.zarr"
        store.mkdir()
        (store / ".zmetadata").write_text(
            json.dumps({"metadata": {".zattrs": IDENTITY}}),
        )
        return store

    def test_codes_and_names_are_read_from_the_index(self, tmp_path: Path) -> None:
        store = self._store(tmp_path)
        _reference(tmp_path / "reference")
        served = served_event_counts(store)
        assert served is not None
        assert dict(served.without_cells) == {9: "Smallland", 8: "Quietland"}

    def test_an_index_without_the_list_gives_none(self, tmp_path: Path) -> None:
        store = self._store(tmp_path)
        _reference(tmp_path / "reference", countries=None)
        served = served_event_counts(store)
        assert served is not None
        assert dict(served.without_cells) == {}

    @pytest.mark.parametrize("countries", [
        {"nine": "Smallland"}, ["9"], "9", [], ["19", "28"],
        [["9", "Smallland"]], 9,
    ])
    def test_a_list_in_another_form_is_refused(
        self, tmp_path: Path, countries: object,
    ) -> None:
        store = self._store(tmp_path)
        _reference(tmp_path / "reference", countries=countries)
        with pytest.raises(ValueError, match="countries without cells"):
            served_event_counts(store)


class TestLoadDatasetSaysItAndAddsNoRow:
    @pytest.fixture
    def store(self, tmp_path: Path) -> Path:
        _reference(tmp_path / "reference")
        return _tiny_store(tmp_path / "grid.zarr")

    def test_the_rows_stay_those_of_countries_with_cells(self, store: Path) -> None:
        with pytest.warns(UserWarning, match="no cell on the grid"):
            out = load_dataset(
                region="global", output_format="country_month", data_dir=str(store),
            )
        assert sorted(set(out.index.get_level_values("country_id"))) == [1, 2]
        assert out["ged_sb_best"].tolist() == [7, 5, 0, 2]

    def test_the_warning_points_at_the_caller_of_load_dataset(
        self, store: Path,
    ) -> None:
        with pytest.warns(UserWarning, match="no cell on the grid") as caught:
            load_dataset(
                region="global", output_format="country_month", data_dir=str(store),
            )
        said = [w for w in caught if "no cell on the grid" in str(w.message)]
        assert [w.filename for w in said] == [__file__]
        assert "Smallland (code 9)" in str(said[0].message)

    def test_a_request_for_months_without_its_events_says_nothing(
        self, store: Path,
    ) -> None:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            load_dataset(
                region="global", output_format="country_month",
                data_dir=str(store), start=FEB, end=FEB,
            )
        assert not [w for w in caught if "no cell on the grid" in str(w.message)]

    @pytest.mark.parametrize("fmt", ["dataframe", "feature_frame"])
    def test_the_cell_formats_say_nothing(self, store: Path, fmt: str) -> None:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            load_dataset(region="global", output_format=fmt, data_dir=str(store))
        assert not [w for w in caught if "no cell on the grid" in str(w.message)]

    def test_months_on_another_epoch_still_find_them(self, store: Path) -> None:
        with pytest.warns(UserWarning, match=r"Smallland \(code 9\)"):
            load_dataset(
                region="global", output_format="country_month",
                data_dir=str(store), month_id_epoch=0,
            )


class TestOnlyARegionThatCoversTheWorld:
    """In a request for one country or one macro region every country
    outside it is missing too. Naming the few without a cell would say
    nothing, and it would say it on nearly every call."""

    @pytest.fixture
    def store(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        _reference(tmp_path / "reference")
        # The small store's four cells stand for whatever region is asked.
        monkeypatch.setattr(
            "datafactory_query.dataset.load_region_pgids",
            lambda region, **kwargs: {1, 2, 3, 4},
        )
        return _tiny_store(tmp_path / "grid.zarr")

    def _said(self, store: Path, region: str) -> list[str]:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            out = load_dataset(
                region=region, output_format="country_month", data_dir=str(store),
            )
        assert out["ged_sb_best"].tolist() == [7, 5, 0, 2]
        return [
            str(w.message) for w in caught
            if "no cell on the grid" in str(w.message)
        ]

    @pytest.mark.parametrize("region", ["global", "land", "land_gaul"])
    def test_a_whole_world_region_is_told(self, store: Path, region: str) -> None:
        (message,) = self._said(store, region)
        assert "Smallland (code 9)" in message

    @pytest.mark.parametrize(
        "region", ["africa", "Ethiopia", "africa_me_legacy", "europe"],
    )
    def test_a_smaller_region_is_not(self, store: Path, region: str) -> None:
        assert self._said(store, region) == []

    def test_the_whole_world_regions_are_these_three(self) -> None:
        from datafactory_query.regions import WHOLE_WORLD_REGIONS

        assert WHOLE_WORLD_REGIONS == ("global", "land", "land_gaul")
