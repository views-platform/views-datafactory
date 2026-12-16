"""The checks around the served tables' event columns (ADR-058, story 3b
of #775), case by case. Written to close the gaps an independent mutation
audit of the first version found: each test here fails when the check it
names is weakened in the way its comment says.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import reference_support as rs

ATTRS = {"contract_version": "9.9.9", "build_commit": "abc"}
MONTH = 481


def _store(tmp_path: Path, **kwargs: object) -> Path:
    store = tmp_path / "grid.zarr"
    rs.write_store(store, ATTRS, **kwargs)
    return store


def _moved(rows, amount, src, dst, month=MONTH):
    out = {(c, a, m): v for c, a, m, v in rows}
    out[(*src, month)] -= amount
    out[(*dst, month)] = out.get((*dst, month), 0.0) + amount
    return [(*k, v) for k, v in out.items()]


def _run_with(tmp_path: Path, store: Path, rows, features=("ged_sb_count",), **kwargs):
    events = tmp_path / "events" / "unit_month.parquet"
    rs.write_event_table(events, rows, list(features))
    return rs.run(tmp_path, store, events=events, **kwargs)


# R4: a table that also holds a feature the store does not.
def test_a_table_with_one_feature_more_than_the_store_is_refused(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    rows, _ = rs.label_sums(store)
    r = _run_with(
        tmp_path,
        store,
        [(*row, 0.0) for row in rows],
        features=("ged_sb_count", "ged_extra"),
    )
    assert r.returncode == 1, r.stdout
    assert "holds ['ged_extra', 'ged_sb_count'] where" in r.stderr
    assert not (tmp_path / "out" / "index.json").exists()


# R5: a table with a (month, country, admin-1) key twice.
def test_a_table_that_repeats_a_key_is_refused(tmp_path: Path) -> None:
    store = _store(tmp_path)
    rows, _ = rs.label_sums(store)
    events = tmp_path / "events" / "unit_month.parquet"
    rs.write_event_table(events, rows, ["ged_sb_count"])
    table = pq.read_table(events)
    # the row of unit (1, 10) split in two rows of the same key and the same total
    frame = table.to_pandas()
    at = frame.index[
        (frame["unit_gaul0_code"] == 1) & (frame["unit_gaul1_code"] == 10)
    ][0]
    half = frame.loc[[at]].copy()
    frame.loc[at, "ged_sb_count"] -= 1.0
    half["ged_sb_count"] = 1.0
    doubled = pa.Table.from_pandas(
        pd.concat([frame, half]), schema=table.schema, preserve_index=False
    )
    pq.write_table(
        doubled.replace_schema_metadata(
            {
                k: v
                for k, v in table.schema.metadata.items()
                if k in (b"grid_digest", b"source_digest")
            }
        ),
        events,
    )
    r = rs.run(tmp_path, store, events=events)
    assert r.returncode == 1, r.stdout
    assert "repeats a (month, country, admin-1) row" in r.stderr


def _zero_the_events(store: Path) -> None:
    """Set ged_sb_count to zero everywhere, as assembly does after UCDP's bound."""
    import zarr

    group = zarr.open_group(str(store), mode="r+")
    group["ged_sb_count"][:] = 0.0


# R9: the bound must zero every feature, not the first.
def test_the_bound_zeroes_every_feature_of_the_table(tmp_path: Path) -> None:
    mod = rs.generator()
    events = tmp_path / "unit_month.parquet"
    rs.write_event_table(
        events,
        [(1, 10, 480, 5.0, 50.0), (1, 10, 481, 7.0, 70.0)],
        ["ged_sb_count", "ged_sb_best"],
    )
    frame, _ = mod.read_event_table(
        events, "ucdp", ["ged_sb_count", "ged_sb_best"], {480, 481}, 480
    )
    assert frame[["ged_sb_count", "ged_sb_best"]].to_numpy().tolist() == [
        [5.0, 50.0],
        [0.0, 0.0],
    ]


# T1: the export itself applies the store's published bound to the UCDP table.
def test_the_export_zeroes_ucdp_after_the_stores_last_complete_month(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path, cell_feature=True)
    rows, _ = rs.label_sums(store)  # events in month 481
    import zarr

    _zero_the_events(store)  # the grid holds none after month 480
    group = zarr.open_group(str(store), mode="r+")
    group.attrs["last_valid_month_id"] = 480
    zarr.consolidate_metadata(str(store))
    r = _run_with(tmp_path, store, rows)
    assert r.returncode == 0, r.stderr
    table = pd.read_csv(tmp_path / "out" / "country_month.csv")
    assert (table["ged_sb_count"] == 0).all()
    assert table[rs.CELL_FEATURE].sum() > 0  # the cell column is untouched
    entry = json.loads((tmp_path / "out" / "index.json").read_text())["event_columns"]
    assert entry["events_without_unit"]["totals"] == {"ged_sb_count": 0.0}


# T1, the other way: a bound the grid does not follow stops the export.
def test_a_bound_the_grid_does_not_follow_stops_the_export(tmp_path: Path) -> None:
    store = _store(tmp_path)
    import zarr

    group = zarr.open_group(str(store), mode="r+")
    group.attrs["last_valid_month_id"] = 480
    zarr.consolidate_metadata(str(store))
    r = rs.run(tmp_path, store)
    assert r.returncode == 1, r.stdout
    assert "monthly total(s) of the event tables differ" in r.stderr


# T2: UCDP's bound is not ACLED's.
def test_ucdps_bound_does_not_zero_acled(tmp_path: Path) -> None:
    store = tmp_path / "grid.zarr"
    rs.write_store(
        store,
        {
            **ATTRS,
            "last_valid_month_id": 480,
            "source_features": {"acled_features": ["ged_sb_count"]},
        },
    )
    rows, features = rs.label_sums(store, "acled")
    assert features == ["ged_sb_count"] and rs.label_sums(store, "ucdp")[1] == []
    r = rs.run(tmp_path, store)
    assert r.returncode == 0, r.stderr
    table = pd.read_csv(tmp_path / "out" / "country_month.csv")
    assert table["ged_sb_count"].sum() == sum(v for c, *_, v in rows if c != -1) > 0


def _acled_store(tmp_path: Path, last_valid_acled: int) -> Path:
    """A store whose one event feature is ACLED's, with ACLED's own bound."""
    store = tmp_path / "grid.zarr"
    rs.write_store(
        store,
        {
            **ATTRS,
            "source_features": {"acled_features": ["ged_sb_count"]},
            "last_valid_month_ids": {"last_valid_acled_month_id": last_valid_acled},
        },
    )
    return store


# ACLED's own bound cuts ACLED's table (ADR-052, amendment of 2026-12-15).
def test_the_export_zeroes_acled_after_acleds_last_valid_month(
    tmp_path: Path,
) -> None:
    store = _acled_store(tmp_path, last_valid_acled=480)
    rows, features = rs.label_sums(store, "acled")  # events in month 481
    assert sum(v for *_, v in rows) > 0
    acled = tmp_path / "compiled" / "acled" / "unit_month.parquet"
    rs.write_event_table(acled, rows, features)
    _zero_the_events(store)  # as assembly leaves the grid after ACLED's bound
    r = rs.run(tmp_path, store, events=tmp_path / "compiled" / "unit_month.parquet")
    assert r.returncode == 0, r.stderr
    table = pd.read_csv(tmp_path / "out" / "country_month.csv")
    assert (table["ged_sb_count"] == 0).all()
    index = json.loads((tmp_path / "out" / "index.json").read_text())
    entry = index["files"]["country_month.csv"]["sources"]["acled"]
    assert entry["last_valid_month_id"] == 480


# The other way: an ACLED bound the grid does not follow stops the export.
def test_an_acled_bound_the_grid_does_not_follow_stops_the_export(
    tmp_path: Path,
) -> None:
    store = _acled_store(tmp_path, last_valid_acled=480)
    r = rs.run(tmp_path, store)  # the grid still holds the events of 481
    assert r.returncode == 1, r.stdout
    assert "monthly total(s) of the event tables differ" in r.stderr


# T9: a month the store has events in and the table has no row for.
def test_a_table_without_any_row_for_a_month_with_events_is_refused(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    r = _run_with(tmp_path, store, [])
    assert r.returncode == 1, r.stdout
    assert "monthly total(s) of the event tables differ" in r.stderr
    assert not (tmp_path / "out" / "index.json").exists()


# C4, C5, C6: the totals check looks at every month and every feature, and
# refuses a table that holds less than the store as well as one that holds more.
@pytest.mark.parametrize(
    ("month", "feature", "by"),
    [
        (480, "a", 1.0),
        (480, "b", 1.0),
        (481, "a", 1.0),
        (481, "b", 1.0),
        (481, "b", -1.0),
        (480, "a", -1.0),
    ],
)
def test_the_totals_check_sees_every_month_and_feature(
    month: int, feature: str, by: float
) -> None:
    mod = rs.generator()
    index = pd.Index([480, 481], name="month_id")
    world = pd.DataFrame(
        {"a": [10.0, 20.0], "b": [30.0, 40.0], "pop": [1.0, 1.0]}, index=index
    )
    totals = world[["a", "b"]].copy()
    events = mod.EventTables(
        pd.DataFrame(), ["a", "b"], totals, {"a": 0.0, "b": 0.0}, {}
    )
    mod.check_event_totals(events, world)  # equal: passes
    totals.loc[month, feature] += by
    with pytest.raises(ValueError, match=rf"first: month {month}, {feature}:"):
        mod.check_event_totals(events, world)


# C4 through the export: a second event feature that does not add up.
def test_a_second_event_feature_that_does_not_add_up_is_refused(tmp_path: Path) -> None:
    store = tmp_path / "grid.zarr"
    # pop_count listed under no cell source: the store's second event feature
    rs.write_store(store, ATTRS, cell_feature=True)
    import zarr

    group = zarr.open_group(str(store), mode="r+")
    group.attrs["source_features"] = {}
    zarr.consolidate_metadata(str(store))
    rows, features = rs.label_sums(store)
    assert features == ["ged_sb_count", rs.CELL_FEATURE]
    good = _run_with(tmp_path / "good", store, rows, features=tuple(features))
    assert good.returncode == 0, good.stderr
    off = [*rows[:-1], (*rows[-1][:4], rows[-1][4] + 1.0)]  # the second feature only
    r = _run_with(tmp_path / "off", store, off, features=tuple(features))
    assert r.returncode == 1, r.stdout
    assert "monthly total(s) of the event tables differ" in r.stderr
    assert rs.CELL_FEATURE in r.stderr


# D2, D3: the run log's numbers, not only its names.
def test_the_run_log_gives_label_sum_then_event_count_and_what_has_no_unit(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    rows, _ = rs.label_sums(store)
    by_label = {(c, a): v for c, a, _, v in rows}
    r = _run_with(tmp_path, store, _moved(rows, 2.0, (1, 10), (2, 20)))
    assert r.returncode == 0, r.stderr
    old_1 = by_label[(1, 10)]
    old_2 = by_label[(2, 20)] + by_label[(2, -3730)]
    assert f"      Alpha: {old_1:,.0f} -> {old_1 - 2:,.0f}" in r.stdout
    assert f"      Beta: {old_2:,.0f} -> {old_2 + 2:,.0f}" in r.stdout
    assert by_label[(-1, -1)] >= 1
    assert f"(for no unit: {by_label[(-1, -1)]:,.0f}); 2 of " in r.stdout


# A5: an empty value against a number is a difference, whichever side is empty.
@pytest.mark.parametrize(
    ("country_value", "unit_value"), [(5.0, float("nan")), (float("nan"), 5.0)]
)
def test_an_empty_sum_against_a_number_does_not_nest(
    country_value: float, unit_value: float
) -> None:
    mod = rs.generator()
    country = pd.DataFrame({"month_id": [481], "country_id": [1], "f": [country_value]})
    admin1 = pd.DataFrame(
        {"month_id": [481], "gaul1_code": [10], "gaul0_code": [1], "f": [unit_value]}
    )
    with pytest.raises(ValueError, match="beyond float32 rounding"):
        mod.check_admin1_nests(admin1, country, {10})


def test_two_empty_sums_nest() -> None:
    mod = rs.generator()
    nan = float("nan")
    country = pd.DataFrame(
        {"month_id": [481, 481], "country_id": [1, 2], "f": [5.0, nan]}
    )
    admin1 = pd.DataFrame(
        {
            "month_id": [481] * 3,
            "gaul1_code": [10, 11, 20],
            "gaul0_code": [1, 1, 2],
            "f": [5.0, nan, nan],
        }
    )
    mod.check_admin1_nests(admin1, country, {10, 11, 20})


# A6: a small relative difference after the event columns are in place.
def test_the_nesting_check_refuses_one_part_in_a_thousand() -> None:
    mod = rs.generator()
    country = pd.DataFrame({"month_id": [481], "country_id": [1], "f": [1000.0]})
    admin1 = pd.DataFrame(
        {
            "month_id": [481, 481],
            "gaul1_code": [10, 11],
            "gaul0_code": [1, 1],
            "f": [600.0, 401.0],
        }
    )
    with pytest.raises(ValueError, match="beyond float32 rounding"):
        mod.check_admin1_nests(admin1, country, {10, 11})


# A3: the tables are checked again after the event columns are put in.
def test_tables_that_do_not_nest_after_the_event_columns_are_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    store = _store(tmp_path)
    gaul = tmp_path / "gaul"
    rs.write_gaul(gaul)
    out = tmp_path / "out"
    events = tmp_path / "unit_month.parquet"
    rs.write_event_table(events, *rs.label_sums(store))
    mod = rs.generator()
    real = mod.with_event_columns

    def one_unit_off(*a: object, **k: object) -> tuple:
        country, admin1 = real(*a, **k)
        admin1 = admin1.copy()
        admin1.loc[admin1.index[0], "ged_sb_count"] += 1
        return country, admin1

    monkeypatch.setattr(mod, "with_event_columns", one_unit_off)
    monkeypatch.setenv("VIEWS_PIPELINE_LOCK_HELD", "1")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "export_reference_data.py",
            "--store",
            str(store),
            "--gaul-dir",
            str(gaul),
            "--definitions-dir",
            str(rs.DEFINITIONS),
            "--ucdp-units",
            str(events),
            "--output-dir",
            str(out),
        ],
    )
    assert mod.main() == 1
    assert "beyond float32 rounding" in capsys.readouterr().err
    assert not (out / "index.json").exists()


# M7: the comparison with the event file is told the store's last complete month.
def test_the_comparison_leaves_out_ucdp_events_after_the_last_complete_month(
    tmp_path: Path,
) -> None:
    import zarr

    store = _store(tmp_path)
    rows, _ = rs.label_sums(store)
    _zero_the_events(store)
    group = zarr.open_group(str(store), mode="r+")
    group.attrs["last_valid_month_id"] = 480
    zarr.consolidate_metadata(str(store))
    viewpoint = tmp_path / "ucdp_viewpoint.parquet"
    pq.write_table(
        pa.table(
            {
                "date_month": ["2020-01-01", "2020-01-01"],
                "type_of_violence": [1, 1],
                "best": [3, 4],
                "unit_gaul0_code": pa.array([1, 2], type=pa.int32()),
                "unit_gaul1_code": pa.array([10, 20], type=pa.int32()),
            }
        ),
        viewpoint,
    )
    r = _run_with(tmp_path, store, rows, extra=("--ucdp-viewpoint", str(viewpoint)))
    assert r.returncode == 0, r.stderr
    assert "Both tables equal the event files' own sums (ucdp)" in r.stdout
    assert (
        pd.read_csv(tmp_path / "out" / "country_month.csv")["ged_sb_count"] == 0
    ).all()


# N11: the check against GAUL's list is what holds a unit WITHOUT cells to its country.
def test_a_unit_without_cells_under_another_country_than_gauls_is_refused(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    rows, _ = rs.label_sums(store)
    # GAUL lists unit 99990 under country 9999; the events put it under country 1
    r = _run_with(tmp_path, store, _moved(rows, 1.0, (1, 10), (1, 99990)))
    assert r.returncode == 1, r.stdout
    assert "lie in another country than GAUL's own list says" in r.stderr
    assert "unit 99990 under 1, GAUL has 9999" in r.stderr
    assert not (tmp_path / "out" / "index.json").exists()


# R3: a stamped file whose first columns are not the compiler's keys.
def test_a_stamped_file_with_other_key_columns_is_refused(tmp_path: Path) -> None:
    store = _store(tmp_path)
    events = tmp_path / "events.parquet"
    rs.write_event_table(events, rs.label_sums(store)[0], ["ged_sb_count"])
    table = pq.read_table(events)
    renamed = table.rename_columns(["country", "admin1", "month_id", "ged_sb_count"])
    pq.write_table(
        renamed.replace_schema_metadata(table.schema.metadata), events
    )  # stamp kept
    assert b"grid_digest" in pq.read_schema(events).metadata
    r = rs.run(tmp_path, store, events=events)
    assert r.returncode == 1, r.stdout
    assert "not a unit table of the compiler" in r.stderr


# The index must not say a source was compared with its event file when
# the store holds no column of it. The monthly run always gives both files.
def test_the_index_names_only_the_sources_whose_columns_were_compared(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    acled = tmp_path / "acled.parquet"
    pq.write_table(
        pa.table(
            {
                "event_date": ["2020-01-05"],
                "event_type": ["Battles"],
                "fatalities": [3],
                "unit_gaul0_code": pa.array([1], type=pa.int32()),
                "unit_gaul1_code": pa.array([10], type=pa.int32()),
            }
        ),
        acled,
    )
    r = rs.run(tmp_path, store, extra=("--acled-viewpoint", str(acled)))
    assert r.returncode == 0, r.stderr
    entry = json.loads((tmp_path / "out" / "index.json").read_text())["event_columns"]
    assert entry["columns"] == ["ged_sb_count"]
    assert entry["checked_against_event_files"] == []
    assert "not compared with the event files" in r.stdout


# A country with events and no cell: what is empty and what is not, as the
# index says. V-Dem is read from a country's cells; SHDI is GDL's national
# value, joined through ISO3.
def test_a_country_with_events_and_no_cell_has_shdi_and_no_vdem(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path, country_values=True, cell_feature=True)
    rows, feats = rs.label_sums(store)
    events = tmp_path / "ev" / "unit_month.parquet"
    rs.write_event_table(events, _moved(rows, 3.0, (-1, -1), (9999, 99990)), feats)
    (tmp_path / "harvest").mkdir()
    pd.DataFrame(
        {
            "GDLCODE": ["X01t", "X99t"],
            "Level": ["National", "National"],
            "Year": [2020, 2020],
            "shdi": [0.731, 0.555],
        }
    ).to_parquet(tmp_path / "harvest" / "shdi.parquet", index=False)
    pd.DataFrame(
        {
            "country_text_id": ["X01", "X02", "X99"],
            "year": [2020, 2020, 2020],
        }
    ).to_parquet(tmp_path / "harvest" / "vdem.parquet", index=False)
    r = rs.run(tmp_path, store, events=events)
    assert r.returncode == 0, r.stderr

    row = (
        pd.read_csv(tmp_path / "out" / "country_month.csv")
        .set_index("country_id")
        .loc[9999]
    )
    assert row["ged_sb_count"] == 3.0
    assert pd.isna(row[rs.CELL_FEATURE])
    assert pd.isna(row["vdem_v2x_polyarchy"])
    assert row["shdi_shdi"] == pytest.approx(0.555)
    index = json.loads((tmp_path / "out" / "index.json").read_text())
    said = index["event_columns"]["units_without_cells"]["meaning"]
    assert "summed over cells are empty" in said
    assert "SHDI is GDL's national value" in said
    vdem = index["country_values"]["vdem"]
    assert "X99" not in vdem["units_without_cells"]["units"]
    assert "country 9999" in vdem["countries_without_values"]


# The admin-1 table has its own comparison with the event files: deaths
# moved between two admin-1 units of one country leave every country value
# right, so only this stops them.
def test_the_admin1_table_is_compared_with_the_event_file_too(tmp_path: Path) -> None:
    # The fixture store's event column is not a whole number per cell, so
    # an event file cannot reproduce it. The comparison reads the served
    # files only, so it is called as the export calls it, on files written
    # here.
    mod = rs.generator()
    viewpoint = tmp_path / "ucdp.parquet"
    pq.write_table(
        pa.table(
            {
                "date_month": ["2020-01-03", "2020-01-04"],
                "type_of_violence": [1, 1],
                "best": [7, 5],
                "unit_gaul0_code": pa.array([2, 2], type=pa.int32()),
                "unit_gaul1_code": pa.array([20, 21], type=pa.int32()),
            }
        ),
        viewpoint,
    )
    country = tmp_path / "country_month.csv"
    country.write_text("month_id,country_id,ged_sb_best\n481,2,12.0\n")

    def admin1(values: dict[int, float]) -> Path:
        path = tmp_path / "admin1_month.parquet"
        pd.DataFrame(
            {
                "month_id": [481] * len(values),
                "gaul1_code": list(values),
                "gaul0_code": [2] * len(values),
                "ged_sb_best": list(values.values()),
            }
        ).to_parquet(path, index=False)
        return path

    made_from = {"ucdp": {}}
    assert mod.check_against_event_files(
        country,
        admin1({20: 7.0, 21: 5.0}),
        viewpoint,
        None,
        None,
        made_from,
        ["ged_sb_best"],
    ) == ["ucdp"]
    with pytest.raises(ValueError, match=r"UCDP \(admin-1\) ged_sb_best: 2 of 2"):
        mod.check_against_event_files(
            country,
            admin1({20: 9.0, 21: 3.0}),
            viewpoint,
            None,
            None,
            made_from,
            ["ged_sb_best"],
        )


# The export reads the table the compiler writes: the two agree on the
# file's name, key columns, types and stamps. Every other test here hands
# the export a table written by the test fixtures.
def test_a_table_the_compiler_wrote_is_one_the_export_reads(tmp_path: Path) -> None:
    from datafactory_compilation import CompilationConfig, FeatureSpec, compile_grid
    from datafactory_compilation.output import UNIT_TABLE_NAME
    from datafactory_priogrid import GridConfig, TemporalConfig

    source = tmp_path / "events.parquet"
    pq.write_table(
        pa.table(
            {
                "latitude": [10.0, 10.0, -10.0],
                "longitude": [10.0, 10.0, 100.0],
                "date_start": ["2020-01-05", "2020-01-20", "2020-02-09"],
                "best": [7, 5, 3],
                "unit_gaul0_code": pa.array([1, 2, -1], type=pa.int32()),
                "unit_gaul1_code": pa.array([10, 20, -1], type=pa.int32()),
            }
        ),
        source,
    )
    out = compile_grid(
        CompilationConfig(
            source_path=source,
            grid_config=GridConfig(resolution=90.0),
            temporal_config=TemporalConfig(start_year=2020, end_year=2020),
            features=(
                FeatureSpec("ged_sb_count", "count"),
                FeatureSpec("ged_sb_best", "sum_field"),
            ),
            output_dir=tmp_path / "compiled",
            ledger_path=tmp_path / "ledger.jsonl",
            unit_fields=("unit_gaul0_code", "unit_gaul1_code"),
        )
    )
    mod = rs.generator()
    assert mod.DEFAULT_UCDP_UNITS.name == UNIT_TABLE_NAME
    frame, stamps = mod.read_event_table(
        out / UNIT_TABLE_NAME,
        "ucdp",
        ["ged_sb_count", "ged_sb_best"],
        set(range(481, 493)),
        None,
    )
    assert frame.to_dict("records") == [
        {
            "month_id": 482,
            "gaul0_code": -1,
            "gaul1_code": -1,
            "ged_sb_count": 1.0,
            "ged_sb_best": 3.0,
        },
        {
            "month_id": 481,
            "gaul0_code": 1,
            "gaul1_code": 10,
            "ged_sb_count": 1.0,
            "ged_sb_best": 7.0,
        },
        {
            "month_id": 481,
            "gaul0_code": 2,
            "gaul1_code": 20,
            "ged_sb_count": 1.0,
            "ged_sb_best": 5.0,
        },
    ]
    assert (
        stamps["grid_digest"]
        == json.loads((out / "provenance.json").read_text())["output_digest"]
    )


# The served files keep the types they had as sums over cells.
def test_the_admin1_tables_event_columns_keep_their_type(tmp_path: Path) -> None:
    store = _store(tmp_path, cell_feature=True)
    r = rs.run(tmp_path, store)
    assert r.returncode == 0, r.stderr
    schema = pq.read_schema(tmp_path / "out" / "admin1_month.parquet")
    assert schema.field("ged_sb_count").type == schema.field(rs.CELL_FEATURE).type
    assert schema.field("ged_sb_count").type == pa.float32()
