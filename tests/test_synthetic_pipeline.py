"""End-to-end pipeline test with planted known-answer values.

Generates synthetic compiled grids, runs assembly → zarr export
via production scripts, then verifies exact values at each boundary.
Exercises temporal alignment, zero-fill, static broadcast, digest
gates, and consumer data loading.

Total runtime: ~10 seconds (vs 103 minutes on authentic data).
"""

from __future__ import annotations

import functools
import importlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

# scripts/ is not a package — load via importlib
_spec = importlib.util.spec_from_file_location(
    "generate_synthetic_data",
    Path(__file__).resolve().parent.parent / "scripts" / "generate_synthetic_data.py",
)
_mod = importlib.util.module_from_spec(_spec)  # type: ignore[arg-type]
_spec.loader.exec_module(_mod)  # type: ignore[union-attr]

generate = _mod.generate

_REPO = Path(__file__).resolve().parent.parent


@functools.cache
def _export():
    """The export script as a module, loaded on first use.

    Loaded lazily and by this file's own path: an import error in the
    script then fails the tests that need it, not the collection of the
    whole suite, and the load does not depend on the working directory.
    """
    spec = importlib.util.spec_from_file_location(
        "export_zarr", _REPO / "scripts" / "export_zarr.py",
    )
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


#: The root attributes the store carried when the declared list was
#: introduced (#675). Consumers read these by name, so the epic's rule is
#: additions only: a name leaves this set only as a deliberate, announced
#: breaking change, never as a side effect of an edit to the export.
PUBLISHED_AT_675 = frozenset({
    "title", "crs", "resolution_degrees", "source", "n_features",
    "feature_order", "source_digest", "export_timestamp",
    "build_tag", "build_commit", "build_tree_dirty",
    "build_package_version", "build_identity_source",
    "build_identity_resolved_at", "build_identity_detail",
    "first_valid_month_ids", "last_valid_month_ids", "source_features",
    "feature_agg_types", "last_valid_month_id", "last_valid_date",
})
ROW_A, COL_A = _mod.ROW_A, _mod.COL_A
ROW_B, COL_B = _mod.ROW_B, _mod.COL_B
PGID_A, PGID_B = _mod.PGID_A, _mod.PGID_B
UCDP_FEATURES = _mod.UCDP_FEATURES
ACLED_FEATURES = _mod.ACLED_FEATURES

pytestmark = pytest.mark.synthetic


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory: pytest.TempPathFactory) -> dict:
    """Run the full synthetic pipeline once, share across all tests."""
    root = tmp_path_factory.mktemp("synthetic")
    meta = generate(root)

    assembled = root / "assembled"
    assembled.mkdir(exist_ok=True)

    # Assembly
    result = subprocess.run(
        [
            sys.executable,
            "scripts/assemble_grid.py",
            "--ucdp-grid", str(root / "compiled"),
            "--acled-grid", str(root / "compiled" / "acled"),
            "--static-dir", str(root / "raw" / "priogrid_static"),
            "--admin-dir", str(root / "raw" / "gaul_admin"),
            "--output-dir", str(assembled),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, f"Assembly failed:\n{result.stdout}\n{result.stderr}"

    # Zarr export
    result = subprocess.run(
        [
            sys.executable,
            "scripts/export_zarr.py",
            "--input", str(assembled),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, (
        f"Zarr export failed:\n{result.stdout}\n{result.stderr}"
    )

    return {
        "root": root,
        "assembled": assembled,
        "meta": meta,
    }


# ── Assembly: feature order ────────────────────────────────

class TestAssemblyFeatures:

    def test_feature_order(self, pipeline: dict) -> None:
        features = json.loads(
            (pipeline["assembled"] / "feature_names.json").read_text()
        )
        expected = (
            UCDP_FEATURES + ACLED_FEATURES + ["landarea", "gaul0_code", "gaul1_code"]
        )
        assert features == expected


# ── Assembly: UCDP planted values ──────────────────────────

class TestAssemblyUcdp:

    def test_cell_a_month_0(self, pipeline: dict) -> None:
        grid = np.load(pipeline["assembled"] / "grid.npy", mmap_mode="r")
        assert grid[0, ROW_A, COL_A, 0] == 7.0
        assert grid[0, ROW_A, COL_A, 1] == 3.0
        assert grid[0, ROW_A, COL_A, 2] == 1.0

    def test_cell_a_month_6(self, pipeline: dict) -> None:
        grid = np.load(pipeline["assembled"] / "grid.npy", mmap_mode="r")
        assert grid[6, ROW_A, COL_A, 0] == 11.0
        assert grid[6, ROW_A, COL_A, 1] == 5.0
        assert grid[6, ROW_A, COL_A, 2] == 2.0

    def test_cell_a_empty_month(self, pipeline: dict) -> None:
        grid = np.load(pipeline["assembled"] / "grid.npy", mmap_mode="r")
        assert grid[3, ROW_A, COL_A, 0] == 0.0

    def test_cell_b_spatial_separation(self, pipeline: dict) -> None:
        grid = np.load(pipeline["assembled"] / "grid.npy", mmap_mode="r")
        assert grid[0, ROW_B, COL_B, 0] == 99.0

    def test_unpopulated_cell_is_zero(self, pipeline: dict) -> None:
        grid = np.load(pipeline["assembled"] / "grid.npy", mmap_mode="r")
        assert grid[0, ROW_A, COL_A + 2, 0] == 0.0


# ── Assembly: ACLED temporal alignment ─────────────────────

class TestAssemblyAcledAlignment:

    def test_zero_fill_before_acled_range(self, pipeline: dict) -> None:
        grid = np.load(pipeline["assembled"] / "grid.npy", mmap_mode="r")
        acled_idx = 3  # acled_count is feature 3
        for t in range(3):
            assert grid[t, ROW_A, COL_A, acled_idx] == 0.0, (
                f"Month {t} should be zero-filled (before ACLED range)"
            )

    def test_acled_data_in_range(self, pipeline: dict) -> None:
        grid = np.load(pipeline["assembled"] / "grid.npy", mmap_mode="r")
        assert grid[3, ROW_A, COL_A, 3] == 4.0   # acled_count
        assert grid[3, ROW_A, COL_A, 4] == 8.0   # acled_fatalities
        assert grid[6, ROW_A, COL_A, 3] == 6.0
        assert grid[6, ROW_A, COL_A, 4] == 12.0

    def test_zero_fill_after_acled_range(self, pipeline: dict) -> None:
        grid = np.load(pipeline["assembled"] / "grid.npy", mmap_mode="r")
        acled_idx = 3
        for t in range(9, 12):
            assert grid[t, ROW_A, COL_A, acled_idx] == 0.0, (
                f"Month {t} should be zero-filled (after ACLED range)"
            )


# ── Assembly: static + admin ───────────────────────────────

class TestAssemblyStaticAdmin:

    def test_static_broadcast_all_months(self, pipeline: dict) -> None:
        grid = np.load(pipeline["assembled"] / "grid.npy", mmap_mode="r")
        landarea_idx = 5
        for t in range(12):
            assert grid[t, ROW_A, COL_A, landarea_idx] == 1250.0, (
                f"landarea at month {t} should be 1250.0"
            )
        assert grid[0, ROW_B, COL_B, landarea_idx] == 500.0

    def test_admin_codes(self, pipeline: dict) -> None:
        grid = np.load(pipeline["assembled"] / "grid.npy", mmap_mode="r")
        gaul_idx = 6
        assert grid[0, ROW_A, COL_A, gaul_idx] == 133.0

    def test_admin_unmatched_fill(self, pipeline: dict) -> None:
        grid = np.load(pipeline["assembled"] / "grid.npy", mmap_mode="r")
        gaul_idx = 6
        assert grid[0, ROW_A, COL_A + 2, gaul_idx] == -1.0


# ── Assembly: provenance ───────────────────────────────────

class TestAssemblyProvenance:

    def test_provenance_written(self, pipeline: dict) -> None:
        prov_path = pipeline["assembled"] / "provenance.json"
        assert prov_path.exists()
        prov = json.loads(prov_path.read_text())
        assert "output_digest" in prov

    def test_what_the_viewpoints_declared_is_carried_into_assembly(
        self, pipeline: dict,
    ) -> None:
        # #676. The synthetic compiled grids carry planted declarations,
        # as compilation leaves them beside a real grid. The real assembly
        # script must bring both into its own provenance unchanged — this
        # is the file the export reads, and the only route by which the
        # selection choices and source versions reach the store.
        sources = json.loads(
            (pipeline["assembled"] / "provenance.json").read_text()
        )["sources"]
        assert sources["ucdp_viewpoint"] == _mod.UCDP_VIEWPOINT
        assert sources["acled_viewpoint"] == _mod.ACLED_VIEWPOINT


# ── Zarr export ────────────────────────────────────────────

class TestZarrExport:

    def test_zarr_ucdp_values(self, pipeline: dict) -> None:
        import zarr

        z = zarr.open(str(pipeline["assembled"] / "grid.zarr"), "r")
        assert float(z["ged_sb_best"][0, ROW_A, COL_A]) == 7.0
        assert float(z["ged_sb_best"][6, ROW_A, COL_A]) == 11.0

    def test_zarr_acled_alignment(self, pipeline: dict) -> None:
        import zarr

        z = zarr.open(str(pipeline["assembled"] / "grid.zarr"), "r")
        assert float(z["acled_count"][0, ROW_A, COL_A]) == 0.0
        assert float(z["acled_count"][3, ROW_A, COL_A]) == 4.0
        assert float(z["acled_count"][9, ROW_A, COL_A]) == 0.0

    def test_zarr_static(self, pipeline: dict) -> None:
        import zarr

        z = zarr.open(str(pipeline["assembled"] / "grid.zarr"), "r")
        assert float(z["landarea"][0, ROW_A, COL_A]) == 1250.0

    def test_zarr_source_digest(self, pipeline: dict) -> None:
        import zarr

        z = zarr.open(str(pipeline["assembled"] / "grid.zarr"), "r")
        assert "source_digest" in dict(z.attrs)

    def test_sentinel_cleared(self, pipeline: dict) -> None:
        assert not (pipeline["assembled"] / ".exports_required").exists()

    # ── #675: what the store says about itself ─────────────
    #
    # The root attributes are the interface a consumer has once nothing
    # is installed (ADR-054 §2). These read the store written by the real
    # export, and they read it through `.zmetadata` — the combined copy
    # `xr.open_zarr` opens. An attribute that reaches `.zattrs` alone is
    # seen by code that fetches that file directly and by nothing that
    # uses the standard library, which is how the build identity stamped
    # on 2026-11-30 came to be invisible to ordinary readers.

    @staticmethod
    def _store(pipeline: dict) -> Path:
        return pipeline["assembled"] / "grid.zarr"

    def _direct_attrs(self, pipeline: dict) -> dict:
        return json.loads((self._store(pipeline) / ".zattrs").read_text())

    def _consolidated(self, pipeline: dict) -> dict:
        return json.loads(
            (self._store(pipeline) / ".zmetadata").read_text()
        )["metadata"]

    def test_export_writes_exactly_the_declared_attributes(
        self, pipeline: dict,
    ) -> None:
        # The synthetic pipeline has ACLED coverage bounds, an aggregation
        # sidecar and UCDP data, so every conditional attribute applies
        # except V-Dem's, which it does not build (#740), and the published
        # set is the rest of the declared set: none missing, none extra.
        # The case where none applies is the bare export below.
        export = _export()
        declared = (export.REQUIRED_ATTRS | export.CONDITIONAL_ATTRS) - {
            "vdem_viewpoint"}
        assert set(self._consolidated(pipeline)[".zattrs"]) == declared

    def test_no_published_attribute_has_been_removed_or_renamed(
        self, pipeline: dict,
    ) -> None:
        published = set(self._consolidated(pipeline)[".zattrs"])
        assert published >= PUBLISHED_AT_675, (
            f"no longer published: {sorted(PUBLISHED_AT_675 - published)}"
        )

    def test_consolidated_metadata_agrees_with_the_store(
        self, pipeline: dict,
    ) -> None:
        # Every metadata file on disk, root and per array, against its
        # copy in .zmetadata — in both directions. A key written to any
        # of them after consolidation is one ordinary readers never see.
        store = self._store(pipeline)
        consolidated = self._consolidated(pipeline)
        on_disk = {
            str(path.relative_to(store)): json.loads(path.read_text())
            for name in (".zattrs", ".zarray", ".zgroup")
            for path in store.rglob(name)
        }
        assert on_disk == consolidated

    def test_a_consumer_opening_the_store_sees_every_attribute(
        self, pipeline: dict,
    ) -> None:
        import xarray as xr

        ds = xr.open_zarr(str(self._store(pipeline)), consolidated=True)
        try:
            assert set(ds.attrs) == set(self._direct_attrs(pipeline))
        finally:
            ds.close()

    def test_export_writes_exactly_the_declared_arrays(
        self, pipeline: dict,
    ) -> None:
        import xarray as xr

        ds = xr.open_zarr(str(self._store(pipeline)), consolidated=True)
        try:
            assert set(ds.coords) == _export().PUBLISHED_COORDS
            # One data variable per feature, and nothing else: an array
            # that feature_order does not name is published all the same.
            # Compared as sets — the store lists arrays alphabetically,
            # which is why feature_order exists at all.
            assert set(ds.data_vars) == set(ds.attrs["feature_order"])
            assert len(ds.data_vars) == ds.attrs["n_features"]
            # And feature_order itself, in order: a reader pairs it
            # position by position with feature_agg_types.
            assert ds.attrs["feature_order"] == json.loads(
                (pipeline["assembled"] / "feature_names.json").read_text()
            )
        finally:
            ds.close()

    def test_coordinates_carry_the_values_assembly_wrote(
        self, pipeline: dict,
    ) -> None:
        # Names alone are not enough: a reader that selects a cell or a
        # month by label depends on the values, and the older tests above
        # index the store by position.
        import xarray as xr

        from datafactory_priogrid.grid_config import DEFAULT_GRID_CONFIG

        assembled = pipeline["assembled"]
        ds = xr.open_zarr(str(self._store(pipeline)), consolidated=True)
        try:
            cfg = DEFAULT_GRID_CONFIG
            np.testing.assert_array_equal(
                ds["pgid"].values, np.load(assembled / "pgids.npy"),
            )
            # To the day: a label moved inside its month still decodes to
            # the right month and would pass a month-level comparison.
            np.testing.assert_array_equal(
                ds["time"].values.astype("datetime64[D]"),
                np.load(assembled / "time_steps.npy").astype("datetime64[D]"),
            )
            np.testing.assert_allclose(
                ds["lat"].values,
                cfg.south + cfg.resolution / 2
                + cfg.resolution * np.arange(cfg.nrow),
            )
            np.testing.assert_allclose(
                ds["lon"].values,
                cfg.west + cfg.resolution / 2
                + cfg.resolution * np.arange(cfg.ncol),
            )
            # And the label a consumer would use reaches the planted cell.
            cell = ds["ged_sb_best"].where(ds["pgid"] == PGID_A, drop=True)
            assert float(cell.isel(time=0).squeeze()) == 7.0
        finally:
            ds.close()

    def test_the_layout_version_and_month_epoch_are_published(
        self, pipeline: dict,
    ) -> None:
        # #671. A reader with nothing installed learns from the store which
        # layout it holds and where month ids count from.
        from datafactory_provenance.constants import (
            CONTRACT_VERSION,
            VIEWS_EPOCH_YEAR,
        )
        from datafactory_query import output_format

        attrs = self._consolidated(pipeline)[".zattrs"]
        assert attrs["contract_version"] == CONTRACT_VERSION
        assert attrs["month_id_epoch"] == VIEWS_EPOCH_YEAR
        # The reader package keeps its own copy and may not import the
        # program's; the two, and the language-neutral contract file, stay
        # equal until that package is deleted (ADR-054 §5).
        contract = json.loads(
            (Path(__file__).parent / "fixtures" / "feature_frame_contract"
             / "contract.json").read_text(),
        )
        assert output_format.CONTRACT_VERSION == CONTRACT_VERSION
        assert contract["contract_version"] == CONTRACT_VERSION

    def test_what_the_viewpoints_declared_is_published_without_the_profile(
        self, pipeline: dict,
    ) -> None:
        # #671. The choices and upstream versions behind the numbers, as the
        # viewpoints declared them and assembly carried them — values, not
        # the profile name (ADR-054 §2).
        attrs = self._consolidated(pipeline)[".zattrs"]
        for source, planted in (("ucdp", _mod.UCDP_VIEWPOINT),
                                ("acled", _mod.ACLED_VIEWPOINT)):
            expected = {k: v for k, v in planted.items() if k != "profile"}
            assert attrs[f"{source}_viewpoint"] == expected
            assert "profile" not in attrs[f"{source}_viewpoint"]

    @pytest.fixture(scope="class")
    def reference(
        self, pipeline: dict, tmp_path_factory: pytest.TempPathFactory,
    ) -> Path:
        """The reference set generated from this run's store.

        Region definitions are made to fit the synthetic grid: land_gaul is
        the cells the grid gives a country, land adds three it does not. One
        coded cell with events is left out of both, as a cell that carries a
        country's code but is not PRIO-GRID land: the country-month table adds
        up gaul_coded, so it counts that cell (ADR-057).
        """
        import shutil

        import numpy as np
        import xarray as xr
        from reference_support import DEFINITIONS, run

        tmp = tmp_path_factory.mktemp("reference")
        with xr.open_zarr(str(self._store(pipeline)), consolidated=True) as ds:
            code = ds["gaul0_code"].isel(time=0).values.ravel()
            pgid = ds["pgid"].values.ravel()
            extensive = [f for f, t in zip(ds.attrs["feature_order"],
                                           ds.attrs["feature_agg_types"], strict=True)
                         if t == "extensive"]
            activity = sum(ds[f].sum("time").values.ravel() for f in extensive)
        active = sorted(int(g) for g in pgid[(code != -1) & (activity > 0)])
        assert len(active) >= 2, active
        sea = active[0]
        coded = sorted(int(g) for g in pgid[code != -1] if g != sea)
        uncoded = sorted(int(g) for g in pgid[code == -1])[:3]
        definitions = tmp / "definitions"
        shutil.copytree(DEFINITIONS, definitions)
        for name, cells in (("land", coded + uncoded), ("land_gaul", coded),
                            ("africa_me_legacy", coded), ("africa_me_gaul", coded)):
            (definitions / f"{name}_pgids.json").write_text(json.dumps(sorted(cells)))
        assert len(coded) > 0 and np.isfinite(code).all()

        r = run(tmp, self._store(pipeline), definitions=definitions)
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        return tmp / "out"

    # ── ADR-058: the tables count events by their own units ──────────
    #
    # The grid above holds 99 deaths in cell B, which is labelled country
    # 133. Here those deaths belong to an event whose own coordinates lie in
    # country 2, a country with no cell in this grid. Everything else lies
    # in the unit that labels its cell.

    #: (date, type of violence, deaths, country, admin-1 unit)
    UCDP_EVENTS = (
        ("2020-01-01", 1, 7, 133, 1330), ("2020-01-01", 2, 3, 133, 1330),
        ("2020-01-01", 3, 1, 133, 1330), ("2020-07-01", 1, 11, 133, 1330),
        ("2020-07-01", 2, 5, 133, 1330), ("2020-07-01", 3, 2, 133, 1330),
        ("2020-01-01", 1, 99, 2, 20),
    )
    #: (date, number of events, deaths in each)
    ACLED_EVENTS = (("2020-04-10", 4, 2), ("2020-07-21", 6, 2))
    JAN, APR, JUL = 481, 484, 487

    def _event_files(self, tmp: Path) -> dict[str, Path]:
        """The two event files, and the unit tables a compile gives them."""
        import pyarrow as pa
        import pyarrow.parquet as pq
        from reference_support import write_event_table

        tmp.mkdir(parents=True, exist_ok=True)
        ucdp, acled = tmp / "ucdp_viewpoint.parquet", tmp / "acled_viewpoint.parquet"
        pq.write_table(pa.table({
            "date_month": [e[0] for e in self.UCDP_EVENTS],
            "type_of_violence": [e[1] for e in self.UCDP_EVENTS],
            "best": [e[2] for e in self.UCDP_EVENTS],
            "unit_gaul0_code": pa.array(
                [e[3] for e in self.UCDP_EVENTS], type=pa.int32()),
            "unit_gaul1_code": pa.array(
                [e[4] for e in self.UCDP_EVENTS], type=pa.int32()),
        }), ucdp)
        rows = [(day, deaths) for day, n, deaths in self.ACLED_EVENTS
                for _ in range(n)]
        pq.write_table(pa.table({
            "event_date": [r[0] for r in rows],
            "event_type": ["Battles"] * len(rows),
            "fatalities": [r[1] for r in rows],
            "unit_gaul0_code": pa.array([133] * len(rows), type=pa.int32()),
            "unit_gaul1_code": pa.array([1330] * len(rows), type=pa.int32()),
        }), acled)
        ucdp_units = tmp / "compiled" / "unit_month.parquet"
        write_event_table(ucdp_units, [
            (133, 1330, self.JAN, 7, 3, 1), (133, 1330, self.JUL, 11, 5, 2),
            (2, 20, self.JAN, 99, 0, 0),
        ], UCDP_FEATURES)
        write_event_table(tmp / "compiled" / "acled" / "unit_month.parquet", [
            (133, 1330, self.APR, 4, 8), (133, 1330, self.JUL, 6, 12),
        ], ACLED_FEATURES)
        return {"ucdp": ucdp, "acled": acled, "ucdp_units": ucdp_units}

    @pytest.fixture(scope="class")
    def by_events(
        self, pipeline: dict, reference: Path,
        tmp_path_factory: pytest.TempPathFactory,
    ) -> Path:
        """The reference set made with the events' own units, and compared
        with the event files before it is published."""
        from reference_support import run

        tmp = tmp_path_factory.mktemp("by_events")
        files = self._event_files(tmp)
        r = run(
            tmp, self._store(pipeline),
            definitions=reference.parent / "definitions",
            events=files["ucdp_units"],
            extra=("--ucdp-viewpoint", str(files["ucdp"]),
                   "--acled-viewpoint", str(files["acled"])),
        )
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        assert "Both tables equal the event files' own sums (ucdp, acled)" in r.stdout
        return tmp / "out"

    def test_an_acled_event_after_acleds_last_valid_month_is_left_out(
        self, pipeline: dict, reference: Path,
        tmp_path_factory: pytest.TempPathFactory,
    ) -> None:
        """The store holds zero for ACLED after July 2020, its last valid
        month (ADR-052, amendment of 2026-12-15). An ACLED event of August
        is in the event file and in the compiled table; the served tables
        hold zero for it, and the comparison with the event file leaves it
        out as the tables do. Without ACLED's month reaching the table or
        the comparison, the export stops.

        The store is a copy whose UCDP month is moved to August, so that
        the two sources' months differ: giving UCDP's month to the ACLED
        comparison would let the August event in, and stop the export."""
        import shutil

        import pandas as pd
        import pyarrow as pa
        import pyarrow.parquet as pq
        import zarr
        from reference_support import run, write_event_table

        tmp = tmp_path_factory.mktemp("acled_after_its_month")
        store = tmp / "grid.zarr"
        shutil.copytree(self._store(pipeline), store)
        group = zarr.open_group(str(store), mode="r+")
        assert group.attrs["last_valid_month_id"] == self.JUL
        assert group.attrs["last_valid_month_ids"][
            "last_valid_acled_month_id"] == self.JUL
        group.attrs["last_valid_month_id"] = self.JUL + 1
        group.attrs["last_valid_date"] = "2020-08"
        zarr.consolidate_metadata(str(store))
        files = self._event_files(tmp)
        events = pq.read_table(files["acled"])
        late = pa.table({
            "event_date": ["2020-08-10"],
            "event_type": ["Battles"],
            "fatalities": [2],
            "unit_gaul0_code": pa.array([133], type=pa.int32()),
            "unit_gaul1_code": pa.array([1330], type=pa.int32()),
        }).cast(events.schema)
        pq.write_table(pa.concat_tables([events, late]), files["acled"])
        write_event_table(tmp / "compiled" / "acled" / "unit_month.parquet", [
            (133, 1330, self.APR, 4, 8), (133, 1330, self.JUL, 6, 12),
            (133, 1330, self.JUL + 1, 1, 2),
        ], ACLED_FEATURES)
        r = run(
            tmp, store,
            definitions=reference.parent / "definitions",
            events=files["ucdp_units"],
            extra=("--ucdp-viewpoint", str(files["ucdp"]),
                   "--acled-viewpoint", str(files["acled"])),
        )
        assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
        table = pd.read_csv(tmp / "out" / "country_month.csv")
        august = table[table["month_id"] == self.JUL + 1]
        assert (august[ACLED_FEATURES] == 0).all().all()
        july = table[(table["month_id"] == self.JUL) & (table["country_id"] == 133)]
        assert july["acled_count"].item() == 6

    def test_an_event_counts_for_its_own_country_not_its_cells(
        self, reference: Path, by_events: Path,
    ) -> None:
        by_label = self._served_country_month(reference)
        served = self._served_country_month(by_events)

        # By label, cell B's 99 deaths are country 133's; country 2 has zero
        # rows, as every GAUL country has (ADR-058, amendment of 2026-12-21).
        assert by_label.loc[(self.JAN, 133), "ged_sb_best"] == 106
        assert (by_label.xs(2, level="country_id") == 0).all().all()
        assert served.loc[(self.JAN, 133), "ged_sb_best"] == 7
        assert served.loc[(self.JAN, 2), "ged_sb_best"] == 99
        # Nothing else moved, and country 2 has a row for every month.
        moved = [(self.JAN, 133)]
        rest = served.drop(index=2, level="country_id").drop(index=moved)
        assert rest.equals(by_label.drop(index=2, level="country_id")
                           .drop(index=moved).astype(rest.dtypes.to_dict()))
        country_2 = served.xs(2, level="country_id")
        assert len(country_2) == len(by_label.xs(133, level="country_id"))
        assert country_2.to_numpy().sum() == 99

    def test_the_admin1_rows_add_up_to_the_country_rows(
        self, by_events: Path,
    ) -> None:
        import pandas as pd

        served = self._served_country_month(by_events)
        admin1 = pd.read_parquet(by_events / "admin1_month.parquet")
        # Every GAUL unit has rows (ADR-058, amendment of 2026-12-21); only
        # these two have events.
        assert {20, 1330} <= set(admin1["gaul1_code"])
        others = admin1[~admin1["gaul1_code"].isin({20, 1330})]
        assert (others[list(served.columns)] == 0).all().all()
        summed = admin1.groupby(["month_id", "gaul0_code"])[list(served.columns)].sum()
        summed.index.names = served.index.names
        pd.testing.assert_frame_equal(
            summed, served.sort_index(), check_dtype=False)

    def test_the_index_says_how_the_event_columns_were_made(
        self, by_events: Path,
    ) -> None:
        entry = json.loads((by_events / "index.json").read_text())["event_columns"]
        assert entry["columns"] == [*UCDP_FEATURES, *ACLED_FEATURES]
        assert entry["checked_against_event_files"] == ["ucdp", "acled"]
        assert set(entry["made_from"]) == {"ucdp", "acled"}
        assert set(entry["made_from"]["ucdp"]) == {
            "grid_digest", "source_digest", "unit_table_digest",
        }
        assert entry["events_without_unit"]["totals"] == dict.fromkeys(
            [*UCDP_FEATURES, *ACLED_FEATURES], 0.0)

    def test_a_table_made_from_the_cell_labels_is_refused(
        self, pipeline: dict, reference: Path, tmp_path: Path,
    ) -> None:
        # The export handed label sums again, with the event files saying
        # where the events lie: the comparison by another route stops it,
        # and nothing is published.
        from reference_support import run

        files = self._event_files(tmp_path / "events")
        r = run(
            tmp_path, self._store(pipeline),
            definitions=reference.parent / "definitions",
            extra=("--ucdp-viewpoint", str(files["ucdp"]),
                   "--acled-viewpoint", str(files["acled"])),
        )
        assert r.returncode == 1, r.stdout
        assert "differ from the event files' own sums" in r.stderr
        assert "ged_sb_best" in r.stderr
        assert not (tmp_path / "out" / "index.json").exists()

    def test_deaths_under_the_wrong_admin1_unit_of_the_right_country_are_refused(
        self, pipeline: dict, reference: Path, tmp_path: Path,
    ) -> None:
        # Every country value is right; the 99 deaths sit under another
        # admin-1 unit of country 2 than the event file says. Only the
        # comparison of the admin-1 table stops this.
        from reference_support import run, write_event_table

        files = self._event_files(tmp_path)
        write_event_table(files["ucdp_units"], [
            (133, 1330, self.JAN, 7, 3, 1), (133, 1330, self.JUL, 11, 5, 2),
            (2, -3730, self.JAN, 99, 0, 0),
        ], UCDP_FEATURES)
        r = run(
            tmp_path, self._store(pipeline),
            definitions=reference.parent / "definitions",
            events=files["ucdp_units"],
            extra=("--ucdp-viewpoint", str(files["ucdp"]),
                   "--acled-viewpoint", str(files["acled"])),
        )
        assert r.returncode == 1, r.stdout
        assert "UCDP (admin-1) ged_sb_best" in r.stderr
        assert "UCDP ged_sb_best" not in r.stderr
        assert not (tmp_path / "out" / "index.json").exists()

    def test_the_reference_index_names_the_store_it_was_made_with(
        self, pipeline: dict, reference: Path,
    ) -> None:
        # #678: the reference set generated after this export carries the
        # store's own contract_version and build_commit, so a consumer can
        # check one against the other.
        index = json.loads((reference / "index.json").read_text())
        attrs = self._consolidated(pipeline)[".zattrs"]
        assert index["contract_version"] == attrs["contract_version"]
        assert index["build_commit"] == attrs["build_commit"]

    def test_each_served_cell_carries_the_grids_own_country_code(
        self, pipeline: dict, reference: Path,
    ) -> None:
        # #669: for every row, the code in the region file equals the grid's
        # gaul0_code feature for that cell, read here through xarray rather
        # than the route the generator uses.
        import pandas as pd
        import xarray as xr

        with xr.open_zarr(str(self._store(pipeline)), consolidated=True) as ds:
            grid = dict(zip(ds["pgid"].values.ravel().tolist(),
                            ds["gaul0_code"].isel(time=0).values.ravel().tolist(),
                            strict=True))
        for region in ("land", "land_gaul"):
            served = pd.read_csv(reference / f"region_{region}.csv")
            assert len(served) > 0
            for cell, code in zip(served["priogrid_id"], served["gaul0_code"],
                                  strict=True):
                assert code == grid[cell], (region, cell)

    def _coded_cells(self, pipeline: dict) -> set[int]:
        """Every cell the store gives a country code: gaul_coded, independently."""
        import xarray as xr

        with xr.open_zarr(str(self._store(pipeline)), consolidated=True) as ds:
            code = ds["gaul0_code"].isel(time=0).values.ravel()
            pgid = ds["pgid"].values.ravel()
        return {int(g) for g in pgid[code != -1]}

    @staticmethod
    def _served_country_month(reference: Path):
        import pandas as pd

        return pd.read_csv(reference / "country_month.csv").set_index(
            ["month_id", "country_id"])

    def test_the_served_country_month_table_is_what_the_reader_returns(
        self, pipeline: dict, reference: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # #679, ADR-057: the served table adds up gaul_coded, every cell with a
        # country code, which is what a global country-month request through
        # the installed reader counts (it drops only codes <= 0, and the grid
        # has none but -1). A land or land_gaul request leaves out the coded
        # cell outside land, so it is lower; the region files give the cells,
        # since the synthetic grid's countries are not the real ones.
        import numpy as np
        import pandas as pd

        from datafactory_query import regions
        from datafactory_query.dataset import load_dataset

        cells = {
            r: set(json.loads((reference.parent / "definitions" / f"{r}_pgids.json")
                              .read_text()))
            for r in ("land", "land_gaul")
        }
        monkeypatch.setattr(regions, "_load_land_gaul_pgids",
                            lambda: cells["land_gaul"])
        attrs = self._consolidated(pipeline)[".zattrs"]
        extensive = [f for f, t in zip(attrs["feature_order"],
                                       attrs["feature_agg_types"], strict=True)
                     if t == "extensive"]
        all_served = self._served_country_month(reference)
        assert list(all_served.columns) == extensive
        assert len(all_served) > 0
        read = load_dataset(
            region="global", output_format="country_month",
            features=[*extensive, "gaul0_code"],
            data_dir=str(self._store(pipeline)), reference_dir=reference,
        )
        # The reader returns the countries with a cell; the served table has
        # every GAUL country too (ADR-058, amendment of 2026-12-21). Those it
        # adds have no event here, so nothing is left out of the reader's.
        served = all_served.loc[read.index]
        assert (all_served.drop(index=read.index) == 0).all().all()
        pd.testing.assert_frame_equal(
            served.astype(np.float32), read, check_dtype=False,
        )
        on_land = load_dataset(
            region="land_gaul", output_format="country_month",
            features=[*extensive, "gaul0_code"],
            data_dir=str(self._store(pipeline)), reference_dir=reference,
        )
        # Every extensive feature of this grid counts events, and an event
        # counts for its country whatever the region (ADR-058): the country
        # keeps its whole total though one of its cells with events is
        # outside land. Summed over cells it would be lower.
        pd.testing.assert_frame_equal(
            served.astype(np.float32), on_land, check_dtype=False,
        )
        with pytest.warns(UserWarning, match="sums over grid cells"):
            by_label_on_land = load_dataset(
                region="land_gaul", output_format="country_month",
                features=[*extensive, "gaul0_code"],
                data_dir=pipeline["assembled"],
            )
        assert served.to_numpy().sum() > by_label_on_land.to_numpy().sum()

    def test_the_reader_gives_a_country_its_own_events_not_its_cells(
        self, pipeline: dict, by_events: Path,
    ) -> None:
        # ADR-058, #785. Cell B is labelled country 133 and holds 99 deaths
        # of an event that lies in country 2. A reader that adds up cells by
        # label gives country 133 those deaths: 106 in January, not 7.
        from datafactory_query.dataset import load_dataset

        read = load_dataset(
            region="global", output_format="country_month",
            features=[*UCDP_FEATURES, *ACLED_FEATURES, "gaul0_code"],
            data_dir=str(self._store(pipeline)), reference_dir=by_events,
        )
        served = self._served_country_month(by_events)
        assert read.loc[(self.JAN, 133), "ged_sb_best"] == 7
        assert read.loc[(self.JUL, 133), "ged_sb_best"] == 11
        # Every row the reader returns is the served table's row.
        assert (read == served.loc[read.index, read.columns]).all().all()
        # A country with events and no cell is in the served table only.
        assert 2 not in read.index.get_level_values("country_id")
        assert 2 in served.index.get_level_values("country_id")

    def test_the_reader_refuses_a_store_without_its_reference_set(
        self, pipeline: dict, reference: Path, by_events: Path,
        tmp_path: Path,
    ) -> None:
        from datafactory_query.dataset import load_dataset

        kw = {"region": "global", "output_format": "country_month",
              "features": [*UCDP_FEATURES, "gaul0_code"],
              "data_dir": str(self._store(pipeline))}
        # Beside the store there is none: it never adds up labels instead.
        with pytest.raises(FileNotFoundError, match="pass reference_dir"):
            load_dataset(**kw)
        # One made with another store is refused.
        other = tmp_path / "reference"
        shutil.copytree(by_events, other)
        index = json.loads((other / "index.json").read_text())
        index["build_commit"] = "0" * 40
        (other / "index.json").write_text(json.dumps(index))
        with pytest.raises(ValueError, match="made with another store"):
            load_dataset(**kw, reference_dir=other)

    def test_reading_several_months_at_a_time_gives_the_same_table(
        self, pipeline: dict, reference: Path, tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # The synthetic grid has 12 months, one read; read 5 at a time so a
        # second and a partial read are exercised, and every month is kept.
        import pandas as pd
        from reference_support import generator

        mod = generator()
        monkeypatch.setattr(mod, "MONTHS_PER_READ", 5)
        gaul_coded = self._coded_cells(pipeline)
        tables = mod.sum_unit_tables(self._store(pipeline), gaul_coded)
        country, admin1 = tables.country, tables.admin1
        # The served tables also have the GAUL units without a cell, with
        # zeros (ADR-058, amendment of 2026-12-21); the sums over cells are
        # compared on the units that have cells.
        country = country.set_index(["month_id", "country_id"])
        served = self._served_country_month(reference)
        pd.testing.assert_frame_equal(
            country, served.loc[country.index], check_dtype=False)
        assert (served.drop(index=country.index) == 0).all().all()
        # The served event columns are float64, the label sums float32. In
        # this fixture every event lies in the unit that labels its cell,
        # so the values are the same.
        keys = ["month_id", "gaul1_code"]
        served_admin1 = pd.read_parquet(reference / "admin1_month.parquet")
        with_cells = admin1[keys].merge(served_admin1, on=keys, how="left")
        pd.testing.assert_frame_equal(admin1, with_cells, check_dtype=False)
        extra = served_admin1.merge(admin1[keys], on=keys, how="left",
                                    indicator=True)
        extra = extra[extra["_merge"] == "left_only"]
        assert (extra[[c for c in admin1.columns if c not in
                       (*keys, "gaul0_code")]] == 0).all().all()

    def test_the_served_country_month_table_is_on_the_grids_month_scale(
        self, pipeline: dict, reference: Path,
    ) -> None:
        # #679: the table's months are the store's month_id coordinate,
        # not year * 12 + month (the dataframe.parquet error, #680).
        import xarray as xr

        with xr.open_zarr(str(self._store(pipeline)), consolidated=True) as ds:
            month_ids = sorted(int(m) for m in ds["month_id"].values)
        served = self._served_country_month(reference)
        assert sorted(served.index.get_level_values("month_id").unique()) == month_ids

    def test_the_served_country_month_table_conserves_the_grid(
        self, pipeline: dict, reference: Path,
    ) -> None:
        # #679: for each month, each extensive feature summed over the
        # table's countries equals the grid summed over the cells of its
        # declared region (gaul_coded, ADR-057), read here through xarray,
        # not the aggregation function.
        import numpy as np
        import xarray as xr

        # The cells come from the store's own codes, not the served region
        # file, which is output under test.
        gaul_coded = sorted(self._coded_cells(pipeline))
        served = self._served_country_month(reference)
        with xr.open_zarr(str(self._store(pipeline)), consolidated=True) as ds:
            cells = np.isin(ds["pgid"].values, gaul_coded)
            for feature in served.columns:
                grid = ds[feature].values[:, cells]
                by_month = served[feature].groupby(level="month_id").sum()
                assert np.allclose(by_month.values, np.nansum(grid, axis=1),
                                   rtol=1e-6), feature
        # Not vacuous: the synthetic events fall on gaul_coded cells.
        assert served.to_numpy().sum() > 0

    def test_each_time_step_carries_its_views_month_id(
        self, pipeline: dict,
    ) -> None:
        # #677. One integer per time step, equal to the VIEWS convention
        # computed from the decoded date, written as data.
        import numpy as np
        import xarray as xr

        ds = xr.open_zarr(str(self._store(pipeline)), consolidated=True)
        try:
            mid = ds["month_id"]
            assert mid.dims == ("time",)
            assert np.issubdtype(mid.dtype, np.integer)
            assert mid.size == ds.sizes["time"]
            for t, m in zip(ds["time"].values, mid.values, strict=True):
                d = np.datetime64(t, "M").astype(object)
                assert m == (d.year - ds.attrs["month_id_epoch"]) * 12 + d.month
            # Same scale as last_valid_month_id: it names a month the axis
            # holds, at the last step with UCDP data.
            assert ds.attrs["last_valid_month_id"] in mid.values
            # A coordinate, not a feature.
            assert "month_id" not in ds.attrs["feature_order"]
            assert len(ds.data_vars) == ds.attrs["n_features"]
        finally:
            ds.close()

    def test_a_month_is_selected_by_its_month_id(self, pipeline: dict) -> None:
        # The intended use, on record: select by month id without decoding
        # a date or knowing the epoch.
        import xarray as xr

        ds = xr.open_zarr(str(self._store(pipeline)), consolidated=True)
        try:
            by_id = ds.swap_dims({"time": "month_id"}).sel(month_id=484)
            k = int((ds["month_id"] == 484).argmax())
            by_position = ds.isel(time=k)
            assert by_id["acled_count"].equals(by_position["acled_count"])
            masked = ds.where(ds["month_id"] == 484, drop=True)
            assert masked.sizes["time"] == 1
        finally:
            ds.close()

    def test_the_existing_reader_gives_the_same_answer_from_either_store(
        self, pipeline: dict, reference: Path,
    ) -> None:
        # #677: the coordinate must not change what the existing reader
        # returns. The npy directory has no month_id array, so equal output
        # from the two backends shows the reader ignores it.
        import pandas as pd

        from datafactory_query.dataset import load_dataset

        kw = {"region": "land", "start": 481, "end": 492}
        for fmt in ("dataframe", "country_month"):
            # The npy directory publishes no contract version, so its
            # country totals are sums over cells. The reference set used
            # for the store here was made from the labels of its cells, so
            # the two still agree.
            from_zarr = load_dataset(
                output_format=fmt, data_dir=str(self._store(pipeline)),
                reference_dir=reference, **kw,
            )
            from_npy = load_dataset(
                output_format=fmt, data_dir=pipeline["assembled"], **kw,
            )
            pd.testing.assert_frame_equal(from_zarr, from_npy)

    def test_last_valid_month_id_is_the_last_month_holding_ucdp_data(
        self, pipeline: dict,
    ) -> None:
        # Two consumer repositories read this attribute by name. Derived
        # here from the assembled grid, independently of the export.
        assembled = pipeline["assembled"]
        grid = np.load(assembled / "grid.npy", mmap_mode="r")
        names = json.loads((assembled / "feature_names.json").read_text())
        ucdp = [i for i, n in enumerate(names) if n.startswith("ged_")]
        last = int(np.where(grid[..., ucdp].sum(axis=(1, 2, 3)) > 0)[0][-1])
        month = np.load(assembled / "time_steps.npy")[last].astype("datetime64[M]")
        year, month_of_year = (int(x) for x in str(month).split("-"))

        attrs = self._consolidated(pipeline)[".zattrs"]
        assert attrs["last_valid_month_id"] == (year - 1980) * 12 + month_of_year
        assert attrs["last_valid_date"] == str(month)

    @staticmethod
    def _bare_assembled(pipeline: dict, target: Path) -> Path:
        """An assembled directory with nothing optional in it.

        The same shape and coordinates as the pipeline's, an all-zero grid
        so no UCDP feature holds data, and no provenance or aggregation
        sidecar. Each test adds only what it is about.
        """
        target.mkdir()
        assembled = pipeline["assembled"]
        np.save(
            target / "grid.npy", np.zeros_like(np.load(assembled / "grid.npy")),
        )
        for name in ("pgids.npy", "time_steps.npy", "feature_names.json"):
            (target / name).write_bytes((assembled / name).read_bytes())
        return target

    @staticmethod
    def _run_export(directory: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "scripts/export_zarr.py", "--input", str(directory)],
            capture_output=True, text=True, timeout=60, cwd=_REPO,
        )

    def test_an_export_with_nothing_optional_writes_only_the_required_set(
        self, pipeline: dict, tmp_path: Path,
    ) -> None:
        # The other half of the classification. With no provenance, no
        # aggregation sidecar and no UCDP data, every conditional attribute
        # has nothing to describe, so the export must still succeed and
        # must write the required set and nothing more. This is what pins
        # which set each key belongs to: a conditional key moved into
        # REQUIRED_ATTRS fails here.
        bare = self._bare_assembled(pipeline, tmp_path / "bare")
        result = self._run_export(bare)
        assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
        written = json.loads(
            (bare / "grid.zarr" / ".zmetadata").read_text()
        )["metadata"][".zattrs"]
        assert set(written) == _export().REQUIRED_ATTRS

    def test_a_stale_aggregation_sidecar_is_not_published(
        self, pipeline: dict, tmp_path: Path,
    ) -> None:
        # A sidecar whose length does not match the grid describes some
        # other grid. It is left out, never published against this one.
        bare = self._bare_assembled(pipeline, tmp_path / "bare")
        (bare / "feature_agg_types.json").write_text(json.dumps(["extensive"]))
        # Assembly writes the units with the types (#728); only the types
        # are stale here.
        (bare / "feature_units.json").write_bytes(
            (pipeline["assembled"] / "feature_units.json").read_bytes(),
        )
        result = self._run_export(bare)
        assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
        written = json.loads(
            (bare / "grid.zarr" / ".zmetadata").read_text()
        )["metadata"][".zattrs"]
        assert "feature_agg_types" not in written

    def test_the_export_refuses_an_undeclared_source_before_reading_the_grid(
        self, pipeline: dict, tmp_path: Path,
    ) -> None:
        # The real script, driven into its refusal. Without this, the call
        # in main() could be deleted and only the function's unit tests
        # would remain — which do not run the export at all.
        bare = self._bare_assembled(pipeline, tmp_path / "bare")
        (bare / "provenance.json").write_text(
            json.dumps({"first_valid_wdi_month_id": 361})
        )
        result = self._run_export(bare)
        assert result.returncode == 1
        assert "ABORT:" in result.stdout
        assert "first_valid_wdi_month_id" in result.stdout
        assert not (bare / "grid.zarr").exists()
        # Refused before the grid was loaded, not after the scan: on the
        # production grid that is the first second against the third hour.
        assert "Grid: [T=" not in result.stdout

    def test_the_export_refuses_an_undeclared_attribute_built_late(
        self, pipeline: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # No input makes the real export build an undeclared root key, so
        # the one way to drive main() into that refusal is from inside:
        # have the last contributor to the attributes return one. The key
        # arrives after the build identity and with the conditional
        # attributes, so this fails both if the check is removed from
        # main() and if it is moved above the place they are added.
        bare = self._bare_assembled(pipeline, tmp_path / "bare")
        (bare / "provenance.json").write_text("{}")
        export = _export()
        monkeypatch.setattr(
            export, "_attrs_from_provenance", lambda prov: {"profile_name": "x"},
        )
        monkeypatch.setattr(
            sys, "argv",
            ["export_zarr.py", "--input", str(bare), "--force-no-lock"],
        )
        monkeypatch.chdir(_REPO)
        assert export.main() == 1
        assert not (bare / "grid.zarr").exists()

    # ── #501: the export's phase breakdown ─────────────────

    @staticmethod
    def _export_entry(pipeline: dict) -> dict:
        """The successful export entry from the run's own ledger."""
        ledger = pipeline["assembled"] / "export_ledger.jsonl"
        assert ledger.exists(), "export wrote no ledger"
        entries = [
            json.loads(line)
            for line in ledger.read_text().splitlines()
            if line.strip()
        ]
        successes = [
            e for e in entries
            if e.get("stage") == "export" and e.get("outcome") == "success"
        ]
        assert successes, f"no successful export entry in {entries}"
        return successes[-1]

    def test_phase_timings_recorded(self, pipeline: dict) -> None:
        """Every phase #501 asks about reaches the ledger, by name.

        The export took 5h07m on 2026-10-16 with no breakdown, so the
        cost could not be attributed. If a phase label is dropped here,
        that blindness returns silently — hence an exact-set assertion
        rather than a subset one.

        ``other`` is in the set as of 2026-10-21 (#514), and it is the
        member most worth asserting. The four named phases were already
        persisted; ``other`` was printed to the log and dropped, so the
        production entry for the 17,773.8s export accounted for
        17,017.2s. A reader had to sum four numbers and subtract to
        discover 756.6s was missing. Logs rotate monthly keeping 12 and
        the ledger does not, so the durable copy was the lossy one —
        which inverts the reason the ledger carries timings at all.

        Exact-set still, and for a second reason now: ``other`` is a
        residual, so a *new* phase added to the dict after it would be
        counted twice. An exact set makes that addition fail here, where
        the fix is obvious, rather than only in
        ``test_phases_account_for_the_total``, where the symptom is an
        arithmetic mismatch.
        """
        entry = self._export_entry(pipeline)
        assert "phase_seconds" in entry, entry
        assert set(entry["phase_seconds"]) == {
            "scan", "write", "verify", "swap", "other"
        }, entry["phase_seconds"]

    def test_phase_timings_are_nonnegative(self, pipeline: dict) -> None:
        phases = self._export_entry(pipeline)["phase_seconds"]
        assert all(v >= 0 for v in phases.values()), phases

    def test_phases_account_for_the_total(self, pipeline: dict) -> None:
        """The phases must account for the whole reported total.

        Was ``test_phases_do_not_exceed_the_total``, a one-sided
        ``sum <= elapsed + 0.5``. That form was right while ``other``
        sat outside ``phase_seconds`` and the phases genuinely need not
        have summed to the total. Since #514 ``other`` is the residual
        *inside* the dict, so the sum should equal the total and the
        one-sided check would pass on an entry that silently lost a
        phase. Two-sided is now the honest assertion, and the rename
        says what it checks.

        The tolerance is derived, not picked, and the derivation is why
        the ledger stores two decimals. Every value goes through
        ``round(v, 2)``: five phases contribute at most 0.005s of
        rounding each and ``elapsed_seconds`` another 0.005s, so the
        worst-case disagreement is 0.03s. 0.05 leaves headroom.

        At the previous ``round(v, 1)`` that bound was **0.30s**, and the
        synthetic export this fixture runs takes **0.4s end to end** — so
        the tolerance exceeded the entire runtime and this assertion
        passed on every wrong value it was handed. Measured, not
        suspected: with ``other`` forced to ``0.0`` the sum was 0.2s
        against an elapsed of 0.4s, a 0.2s gap, comfortably inside 0.5.
        A guard that cannot fail on the only fixture that runs it is
        decoration, which is what the drill in #514 exposed.

        What this still catches, which is why it is not a tautology
        despite ``other`` being defined as the residual: a phase
        recorded *after* the residual is computed. That addition would
        be double-counted and push the sum past the total. A negative
        residual — a timer spanning work it does not own, the original
        worry #501 had — is caught by the nonnegativity test next door.
        """
        entry = self._export_entry(pipeline)
        elapsed = entry["elapsed_seconds"]
        assert elapsed > 0, entry
        total = sum(entry["phase_seconds"].values())
        assert abs(total - elapsed) <= 0.05, (
            f"phases sum to {total}s but total is {elapsed}s "
            f"(worst case from rounding is 0.03s): "
            f"{entry['phase_seconds']}"
        )


# ── Consumer data loading ──────────────────────────────────

class TestConsumerLoading:

    @pytest.fixture(scope="class")
    def consumer_df(self, pipeline: dict):
        from datafactory_query.dataset import load_dataset

        return load_dataset(
            region="land",
            start=481,
            end=492,
            features=[
                "ged_sb_best", "ged_ns_best", "ged_os_best",
                "acled_count", "gaul0_code",
            ],
            output_format="dataframe",
            data_dir=pipeline["assembled"],
        )

    def test_planted_ucdp_values(self, consumer_df) -> None:
        assert consumer_df.loc[(481, PGID_A), "ged_sb_best"] == 7.0
        assert consumer_df.loc[(481, PGID_A), "ged_ns_best"] == 3.0

    def test_planted_acled_alignment(self, consumer_df) -> None:
        assert consumer_df.loc[(481, PGID_A), "acled_count"] == 0.0
        assert consumer_df.loc[(484, PGID_A), "acled_count"] == 4.0

    def test_admin_code_loaded(self, consumer_df) -> None:
        assert consumer_df.loc[(481, PGID_A), "gaul0_code"] == 133.0

    def test_spatial_separation(self, consumer_df) -> None:
        assert consumer_df.loc[(481, PGID_B), "ged_sb_best"] == 99.0
