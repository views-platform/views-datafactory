"""The months each source is valid for, in the reference set's index (#729).

A reader of ``country_month.csv`` or ``admin1_month.parquet`` must be able
to cut each column at its source's last valid month without opening the
store: the count columns hold zeros after it that were not observed.
"""

from __future__ import annotations

import json
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from reference_support import generator, run, write_store

KEYS = {"month_id", "country_id", "gaul1_code", "gaul0_code"}
MONTHS = {
    "last_valid_month_id": 481,
    "first_valid_month_ids": {"first_valid_vdem_month_id": 469},
}
IDENTITY = {
    "contract_version": "9.9.9", "build_commit": "abc",
    "source_digest": "5" * 16,
}


def _export(tmp_path: Path, **attrs: object) -> tuple[Path, dict]:
    store = tmp_path / "grid.zarr"
    write_store(
        store, {**IDENTITY, **attrs}, country_values=True, cell_feature=True,
    )
    result = run(tmp_path, store)
    assert result.returncode == 0, result.stderr[-2000:] + result.stdout[-2000:]
    out = tmp_path / "out"
    return out, json.loads((out / "index.json").read_text())


@pytest.fixture
def exported(tmp_path: Path) -> tuple[Path, dict]:
    return _export(tmp_path, **MONTHS)


class TestTheIndexStatesTheStoresMonths:
    def test_the_three_fields_are_the_stores_own(self, exported) -> None:
        _out, index = exported
        assert index["last_valid_month_id"] == 481
        assert index["first_valid_month_ids"] == {"first_valid_vdem_month_id": 469}
        # Set by the fixture store for its V-Dem and SHDI features.
        assert index["last_valid_month_ids"] == {
            "last_valid_vdem_month_id": 481, "last_valid_shdi_month_id": 492,
        }

    def test_the_meaning_is_stated_beside_them(self, exported) -> None:
        _out, index = exported
        meaning = index["valid_months_meaning"]
        assert "were not observed" in meaning
        assert "last complete month of UCDP" in meaning

    def test_a_field_the_store_does_not_publish_is_left_out(
        self, tmp_path: Path,
    ) -> None:
        _out, index = _export(tmp_path)
        assert "last_valid_month_id" not in index
        assert "first_valid_month_ids" not in index
        assert "last_valid_month_ids" in index
        for table in ("country_month.csv", "admin1_month.parquet"):
            assert index["files"][table]["sources"]["ucdp"] == {
                "columns": ["ged_sb_count"],
            }


class TestEachTableListsItsColumnsBySource:
    @pytest.mark.parametrize("table", ["country_month.csv", "admin1_month.parquet"])
    def test_every_column_but_the_keys_is_under_exactly_one_source(
        self, exported, table: str,
    ) -> None:
        _out, index = exported
        entry = index["files"][table]
        listed = [c for s in entry["sources"].values() for c in s["columns"]]
        assert sorted(listed) == sorted(set(entry["columns"]) - KEYS)
        assert len(listed) == len(set(listed))

    def test_the_country_tables_sources_and_their_months(self, exported) -> None:
        _out, index = exported
        assert index["files"]["country_month.csv"]["sources"] == {
            "ucdp": {"columns": ["ged_sb_count"], "last_valid_month_id": 481},
            "ghspop": {"columns": ["pop_count"]},
            "vdem": {
                "columns": ["vdem_v2x_polyarchy"],
                "first_valid_month_id": 469, "last_valid_month_id": 481,
            },
            "shdi": {"columns": ["shdi_shdi"], "last_valid_month_id": 492},
        }

    def test_the_admin1_table_has_no_source_without_a_column_in_it(
        self, exported,
    ) -> None:
        _out, index = exported
        assert index["files"]["admin1_month.parquet"]["sources"] == {
            "ucdp": {"columns": ["ged_sb_count"], "last_valid_month_id": 481},
            "ghspop": {"columns": ["pop_count"]},
        }

    def test_acled_columns_take_acleds_months_not_ucdps(self) -> None:
        attrs = {
            "feature_order": ["ged_sb_best", "acled_count"],
            "feature_agg_types": ["extensive", "extensive"],
            "source_features": {"acled_features": ["acled_count"]},
            "last_valid_month_id": 562,
            "last_valid_month_ids": {"last_valid_acled_month_id": 552},
            "first_valid_month_ids": {"first_valid_acled_month_id": 481},
        }
        sources = generator().table_sources(
            ["month_id", "country_id", "ged_sb_best", "acled_count"], attrs,
        )
        assert sources == {
            "ucdp": {"columns": ["ged_sb_best"], "last_valid_month_id": 562},
            "acled": {
                "columns": ["acled_count"],
                "first_valid_month_id": 481, "last_valid_month_id": 552,
            },
        }


class TestTheTablesCarryTheirBuild:
    def test_the_parquet_file_carries_the_digest_of_the_stores_data(
        self, exported,
    ) -> None:
        out, index = exported
        meta = pq.read_schema(out / "admin1_month.parquet").metadata
        assert meta[b"source_digest"] == b"5" * 16
        for key in ("contract_version", "build_commit", "source_digest"):
            assert meta[key.encode()].decode() == index[key] == IDENTITY[key]

    def test_a_store_without_a_digest_gets_no_digest_in_the_file(
        self, tmp_path: Path,
    ) -> None:
        store = tmp_path / "grid.zarr"
        write_store(store, {"contract_version": "9.9.9", "build_commit": "abc"})
        assert run(tmp_path, store).returncode == 0
        meta = pq.read_schema(tmp_path / "out" / "admin1_month.parquet").metadata
        assert b"source_digest" not in meta
        assert meta[b"build_commit"] == b"abc"


class TestTheCountryColumnIsNamedForWhatItHolds:
    def test_the_index_says_country_id_is_gauls_code(self, exported) -> None:
        _out, index = exported
        statement = index["files"]["country_month.csv"]["country_id_is"]
        assert "gaul0_code" in statement
        assert "not the VIEWS country_id" in statement
        assert "raises no error" in statement
