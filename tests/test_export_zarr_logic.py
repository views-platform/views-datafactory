"""Tests for export logic in export_zarr.py.

Addresses C-102: no tests for zarr export. Tests coordinate
computation, xarray Dataset construction, and zarr round-trip
without requiring real assembled data or a running server.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
import xarray as xr
import zarr

from datafactory_provenance import ucdp_bound_digest as _bound


class TestCoordinateComputation:
    """Lat/lon cell center calculations."""

    def test_lat_boundaries_360(self) -> None:
        """Standard 360-row grid: lat[0]=-89.75, lat[-1]=89.75."""
        resolution = 0.5
        lat = np.linspace(
            -90 + resolution / 2,
            90 - resolution / 2,
            360,
        )
        assert np.isclose(lat[0], -89.75)
        assert np.isclose(lat[-1], 89.75)
        assert len(lat) == 360

    def test_lon_boundaries_720(self) -> None:
        """Standard 720-col grid: lon[0]=-179.75, lon[-1]=179.75."""
        resolution = 0.5
        lon = np.linspace(
            -180 + resolution / 2,
            180 - resolution / 2,
            720,
        )
        assert np.isclose(lon[0], -179.75)
        assert np.isclose(lon[-1], 179.75)
        assert len(lon) == 720

    def test_spacing_is_half_degree(self) -> None:
        """Adjacent cells are 0.5 degrees apart."""
        resolution = 0.5
        lat = np.linspace(
            -90 + resolution / 2,
            90 - resolution / 2,
            360,
        )
        diffs = np.diff(lat)
        assert np.allclose(diffs, 0.5)


class TestXarrayConstruction:
    """xarray Dataset construction from grid arrays."""

    def test_dataset_dims_match_grid(self) -> None:
        """Dataset dimensions match input grid shape."""
        n_t, n_h, n_w, n_f = 3, 4, 6, 2
        grid = np.ones((n_t, n_h, n_w, n_f), dtype=np.float32)
        feature_names = ["feat_a", "feat_b"]
        time_steps = np.arange(
            "2023-01", "2023-04", dtype="datetime64[M]"
        )
        lat = np.linspace(-89.75, 89.75, n_h)
        lon = np.linspace(-179.75, 179.75, n_w)
        pgids = np.arange(n_h * n_w).reshape(n_h, n_w)

        data_vars = {
            name: (
                ["time", "lat", "lon"],
                np.asarray(grid[:, :, :, i]),
            )
            for i, name in enumerate(feature_names)
        }
        coords = {
            "time": time_steps,
            "lat": lat,
            "lon": lon,
            "pgid": (["lat", "lon"], pgids),
            "month_id": ("time", np.arange(n_t, dtype=np.int32) + 517),
        }
        ds = xr.Dataset(data_vars=data_vars, coords=coords)

        assert ds.sizes["time"] == n_t
        assert ds.sizes["lat"] == n_h
        assert ds.sizes["lon"] == n_w
        assert len(ds.data_vars) == n_f

    def test_each_feature_is_separate_variable(self) -> None:
        """Each grid channel becomes a named xarray variable."""
        grid = np.zeros((2, 3, 4, 3), dtype=np.float32)
        grid[:, :, :, 0] = 1.0
        grid[:, :, :, 1] = 2.0
        grid[:, :, :, 2] = 3.0
        names = ["alpha", "beta", "gamma"]

        data_vars = {
            name: (
                ["time", "lat", "lon"],
                np.asarray(grid[:, :, :, i]),
            )
            for i, name in enumerate(names)
        }
        ds = xr.Dataset(data_vars=data_vars)

        assert set(ds.data_vars) == {"alpha", "beta", "gamma"}
        assert float(ds["alpha"].values.mean()) == 1.0
        assert float(ds["gamma"].values.mean()) == 3.0


class TestZarrRoundTrip:
    """Write zarr + consolidate + read back."""

    def test_roundtrip_preserves_data(
        self, tmp_path: Path
    ) -> None:
        """Zarr write → consolidate → read preserves values."""
        n_t, n_h, n_w = 4, 3, 5
        grid = np.random.default_rng(42).standard_normal(
            (n_t, n_h, n_w, 2)
        ).astype(np.float32)
        names = ["var_a", "var_b"]
        time_steps = np.arange(
            "2023-01", "2023-05", dtype="datetime64[M]"
        )

        data_vars = {
            name: (
                ["time", "lat", "lon"],
                np.asarray(grid[:, :, :, i]),
            )
            for i, name in enumerate(names)
        }
        coords = {
            "time": time_steps,
            "lat": np.linspace(-45, 45, n_h),
            "lon": np.linspace(-90, 90, n_w),
        }
        attrs = {
            "export_timestamp": datetime.now(
                tz=UTC
            ).isoformat(),
        }

        ds_out = xr.Dataset(
            data_vars=data_vars,
            coords=coords,
            attrs=attrs,
        )
        store_path = tmp_path / "test.zarr"
        ds_out.to_zarr(store_path, mode="w")
        zarr.consolidate_metadata(str(store_path))

        ds_in = xr.open_zarr(store_path)
        xr.testing.assert_identical(ds_out, ds_in)

    def test_export_timestamp_is_iso8601(self) -> None:
        """Export timestamp is valid ISO 8601."""
        ts = datetime.now(tz=UTC).isoformat()
        parsed = datetime.fromisoformat(ts)
        assert parsed.tzinfo is not None

    def test_consolidated_metadata_exists(
        self, tmp_path: Path
    ) -> None:
        """.zmetadata file created after consolidation."""
        ds = xr.Dataset({"x": (["t"], [1, 2, 3])})
        store_path = tmp_path / "meta.zarr"
        ds.to_zarr(store_path, mode="w")
        zarr.consolidate_metadata(str(store_path))

        assert (store_path / ".zmetadata").exists()


def _make_ds(
    n_t: int = 4,
    n_h: int = 3,
    n_w: int = 5,
    seed: int = 42,
) -> xr.Dataset:
    """Create a small xarray Dataset for swap tests."""
    rng = np.random.default_rng(seed)
    grid = rng.standard_normal((n_t, n_h, n_w, 2)).astype(
        np.float32
    )
    names = ["var_a", "var_b"]
    time_steps = np.arange(
        "2023-01",
        f"2023-{1 + n_t:02d}",
        dtype="datetime64[M]",
    )
    data_vars = {
        name: (
            ["time", "lat", "lon"],
            np.asarray(grid[:, :, :, i]),
        )
        for i, name in enumerate(names)
    }
    coords = {
        "time": time_steps,
        "lat": np.linspace(-45, 45, n_h),
        "lon": np.linspace(-90, 90, n_w),
    }
    return xr.Dataset(data_vars=data_vars, coords=coords)


def _source_sums(ds: xr.Dataset) -> dict[str, float]:
    """Compute per-feature sums matching the integrity check."""
    return {
        name: float(ds[name].values.sum())
        for name in ds.data_vars
    }


def _encoding(
    ds: xr.Dataset, n_h: int, n_w: int
) -> dict[str, dict[str, tuple[int, ...]]]:
    return {
        name: {"chunks": (4, n_h, n_w)}
        for name in ds.data_vars
    }


class TestAtomicZarrSwap:
    """C-144: zarr export must write to tmp, verify, then swap."""

    def test_write_to_tmp_then_rename(
        self, tmp_path: Path
    ) -> None:
        """Write to .tmp, rename to final. Final readable, .tmp gone."""
        ds = _make_ds()
        output = tmp_path / "grid.zarr"
        tmp_output = tmp_path / "grid.zarr.tmp"

        ds.to_zarr(tmp_output, mode="w")
        zarr.consolidate_metadata(str(tmp_output))
        os.rename(str(tmp_output), str(output))

        assert output.exists()
        assert not tmp_output.exists()
        ds_back = xr.open_zarr(output)
        xr.testing.assert_identical(ds, ds_back)

    def test_existing_store_replaced_not_clobbered(
        self, tmp_path: Path
    ) -> None:
        """Old store replaced by new data after atomic swap."""
        output = tmp_path / "grid.zarr"
        tmp_output = tmp_path / "grid.zarr.tmp"

        ds_old = _make_ds(seed=1)
        ds_old.to_zarr(output, mode="w")
        zarr.consolidate_metadata(str(output))
        old_sum = float(ds_old["var_a"].values.sum())

        ds_new = _make_ds(seed=99)
        ds_new.to_zarr(tmp_output, mode="w")
        zarr.consolidate_metadata(str(tmp_output))
        new_sum = float(ds_new["var_a"].values.sum())

        assert old_sum != new_sum

        old_output = tmp_path / "grid.zarr.old"
        os.rename(str(output), str(old_output))
        os.rename(str(tmp_output), str(output))
        shutil.rmtree(old_output)

        ds_back = xr.open_zarr(output)
        assert float(ds_back["var_a"].values.sum()) == pytest.approx(
            new_sum, abs=0.5
        )
        assert not tmp_output.exists()
        assert not old_output.exists()

    def test_tmp_cleaned_on_write_failure(
        self, tmp_path: Path
    ) -> None:
        """If zarr write fails, .tmp is cleaned up and original untouched."""
        output = tmp_path / "grid.zarr"
        tmp_output = tmp_path / "grid.zarr.tmp"

        ds_old = _make_ds(seed=1)
        ds_old.to_zarr(output, mode="w")
        zarr.consolidate_metadata(str(output))

        ds_new = _make_ds(seed=99)
        enc = _encoding(ds_new, 3, 5)

        with pytest.raises(RuntimeError, match="simulated"):
            if tmp_output.exists():
                shutil.rmtree(tmp_output)
            try:
                ds_new.to_zarr(tmp_output, mode="w", encoding=enc)
                raise RuntimeError("simulated export failure")
            except BaseException:
                if tmp_output.exists():
                    shutil.rmtree(tmp_output)
                raise

        assert not tmp_output.exists()
        assert output.exists()

    def test_integrity_check_runs_against_tmp(
        self, tmp_path: Path
    ) -> None:
        """Integrity check targets tmp path; bad tmp blocks swap."""
        output = tmp_path / "grid.zarr"
        tmp_output = tmp_path / "grid.zarr.tmp"

        ds_old = _make_ds(seed=1)
        ds_old.to_zarr(output, mode="w")
        zarr.consolidate_metadata(str(output))

        ds_new = _make_ds(seed=99)
        ds_new.to_zarr(tmp_output, mode="w")
        zarr.consolidate_metadata(str(tmp_output))

        sums = _source_sums(ds_new)
        store = zarr.open(str(tmp_output), mode="r")
        for name in ds_new.data_vars:
            zarr_sum = float(np.array(store[name]).sum())
            assert abs(sums[name] - zarr_sum) < 0.5
        del store


class TestCoverageBoundsArePublished:
    """A consumer must be able to see where each source STOPS.

    `assemble_grid.py:1038-1078` computes `last_valid_<source>_month_id`
    for every non-anchor source and records it in provenance.json. The
    export mirror matched only `first_valid_`, so all five were computed
    and discarded one step before anyone could read them: a consumer
    could see when ACLED starts but not when it ends, and a zero-filled
    month for a source that has not reported yet was indistinguishable
    from an observed zero (#476, #420).
    """

    def _prov(self) -> dict:
        """Assembly provenance in the shape export_zarr actually reads."""
        return {
            "last_valid_month_id": 560,
            "first_valid_acled_month_id": 481,
            "last_valid_acled_month_id": 559,
            "first_valid_vdem_month_id": 109,
            "last_valid_vdem_month_id": 547,
            "first_valid_shdi_month_id": 109,
            "last_valid_shdi_month_id": 527,
            "sources": {"acled_features": ["acled_count"]},
        }

    def test_trailing_bounds_are_published_per_source(self) -> None:
        sys.path.insert(0, str(Path("scripts")))
        from export_zarr import _attrs_from_provenance

        attrs = _attrs_from_provenance(self._prov())

        assert attrs["last_valid_month_ids"] == {
            "last_valid_acled_month_id": 559,
            "last_valid_vdem_month_id": 547,
            "last_valid_shdi_month_id": 527,
        }

    def test_the_singular_ucdp_bound_is_not_swallowed(self) -> None:
        """`last_valid_month_id` is read by name in views-postprocessing
        (`crafd/managers/crafd.py:168`) and views-models. It must stay
        its own attribute and must not appear inside the per-source map
        — C-352 is still open on what it means."""
        sys.path.insert(0, str(Path("scripts")))
        from export_zarr import _attrs_from_provenance

        attrs = _attrs_from_provenance(self._prov())

        assert "last_valid_month_id" not in attrs["last_valid_month_ids"]
        assert "last_valid_month_id" not in attrs

    def test_leading_bounds_still_published(self) -> None:
        """Regression: the existing attribute must not change shape."""
        sys.path.insert(0, str(Path("scripts")))
        from export_zarr import _attrs_from_provenance

        attrs = _attrs_from_provenance(self._prov())

        assert attrs["first_valid_month_ids"] == {
            "first_valid_acled_month_id": 481,
            "first_valid_vdem_month_id": 109,
            "first_valid_shdi_month_id": 109,
        }

    def test_absent_bounds_are_omitted_not_nulled(self) -> None:
        """A source with no recorded bound must not appear at all — a
        null entry reads as 'no coverage' rather than 'not recorded'."""
        sys.path.insert(0, str(Path("scripts")))
        from export_zarr import _attrs_from_provenance

        attrs = _attrs_from_provenance(
            {"last_valid_acled_month_id": None,
             "first_valid_acled_month_id": 481},
        )

        assert "last_valid_month_ids" not in attrs
        assert attrs["first_valid_month_ids"] == {
            "first_valid_acled_month_id": 481,
        }

    def test_empty_provenance_yields_no_attrs(self) -> None:
        sys.path.insert(0, str(Path("scripts")))
        from export_zarr import _attrs_from_provenance

        assert _attrs_from_provenance({}) == {}


class TestPublishedAttributesAreDeclared:
    """#675: the export refuses an attribute set that departs from the
    declared one, so a field cannot be published by accident."""

    @staticmethod
    def _export():
        # Loaded by this file's own path, not through sys.path: the result
        # must not depend on the directory pytest was started from, and it
        # must be this checkout's script that is under test.
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "export_zarr",
            Path(__file__).resolve().parent.parent / "scripts" / "export_zarr.py",
        )
        module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(module)  # type: ignore[union-attr]
        return module

    def _required(self) -> dict:
        return dict.fromkeys(self._export().REQUIRED_ATTRS, "x")

    def test_the_required_set_alone_is_accepted(self) -> None:
        self._export().check_published_attrs(self._required())

    def test_every_conditional_attribute_is_accepted(self) -> None:
        export = self._export()
        attrs = self._required() | dict.fromkeys(export.CONDITIONAL_ATTRS, "x")
        export.check_published_attrs(attrs)

    def test_an_undeclared_attribute_is_refused_by_name(self) -> None:
        # The wording is matched as well as the name: a message that called
        # this key "missing" would send the reader the wrong way.
        attrs = self._required() | {"profile_name": "kgi_kti_activity"}
        with pytest.raises(
            ValueError, match=r"undeclared attribute\(s\) \['profile_name'\]",
        ):
            self._export().check_published_attrs(attrs)

    @pytest.mark.parametrize("dropped", ["source_digest", "build_commit"])
    def test_a_missing_required_attribute_is_refused_by_name(
        self, dropped: str,
    ) -> None:
        attrs = self._required()
        del attrs[dropped]
        with pytest.raises(
            ValueError,
            match=rf"missing required attribute\(s\) \['{dropped}'\]",
        ):
            self._export().check_published_attrs(attrs)

    def test_a_rename_reports_the_lost_name_as_well_as_the_new_one(self) -> None:
        # One undeclared key and one missing key at once is what a rename
        # looks like. Reporting only the new name would send the reader to
        # declare it while the name consumers read stayed lost.
        attrs = self._required()
        attrs["grid_digest"] = attrs.pop("source_digest")
        with pytest.raises(ValueError) as refused:
            self._export().check_published_attrs(attrs)
        assert "grid_digest" in str(refused.value)
        assert "source_digest" in str(refused.value)

    def test_a_conditional_attribute_written_as_null_is_refused(self) -> None:
        attrs = self._required() | {"feature_agg_types": None}
        with pytest.raises(ValueError, match="feature_agg_types"):
            self._export().check_published_attrs(attrs)

    @pytest.mark.parametrize(
        "key", ["first_valid_month_ids", "last_valid_month_ids", "source_features"],
    )
    def test_a_null_entry_inside_a_per_source_dictionary_is_refused(
        self, key: str,
    ) -> None:
        # One level down is published all the same, and the reader in this
        # repository calls list() on each source_features entry.
        attrs = self._required() | {key: {"acled": None}}
        with pytest.raises(ValueError, match=key):
            self._export().check_published_attrs(attrs)

    def test_the_coordinates_built_are_the_ones_declared(
        self, tmp_path: Path,
    ) -> None:
        import numpy as np

        np.save(tmp_path / "time_steps.npy",
                np.arange("1989-01", "1989-04", dtype="datetime64[M]"))
        np.save(tmp_path / "pgids.npy", np.zeros((360, 720), dtype=np.int32))
        coords = self._export().coords_known_before_the_grid(tmp_path)
        assert set(coords) == self._export().PUBLISHED_COORDS
        assert list(coords["month_id"][1]) == [109, 110, 111]

    def test_a_month_before_1980_is_refused(self, tmp_path: Path) -> None:
        # It has no VIEWS month id; to_views_month_id would give 0.
        import numpy as np

        np.save(tmp_path / "time_steps.npy",
                np.arange("1979-12", "1980-02", dtype="datetime64[M]"))
        np.save(tmp_path / "pgids.npy", np.zeros((360, 720), dtype=np.int32))
        with pytest.raises(ValueError, match="before January 1980"):
            self._export().coords_known_before_the_grid(tmp_path)

    def test_the_remote_verifier_knows_every_published_coordinate(self) -> None:
        # Otherwise it counts a coordinate as a feature (#677).
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "_verify_remote_for_tests",
            Path(__file__).resolve().parent.parent / "scripts" / "verify_remote.py",
        )
        mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        assert mod.COORDINATES == self._export().PUBLISHED_COORDS

    def test_the_units_sidecar_is_published(self, tmp_path: Path) -> None:
        # #728: one unit per feature, in feature order.
        (tmp_path / "feature_units.json").write_text(json.dumps(["events", "km2"]))
        attrs = self._export().attrs_known_before_the_grid(
            tmp_path, ["ged_sb_count", "landarea"], 2,
        )
        assert attrs["feature_units"] == ["events", "km2"]
        self._export().check_published_attrs(
            dict.fromkeys(self._export().REQUIRED_ATTRS, "x")
            | {"feature_units": attrs["feature_units"]},
        )

    def test_without_a_units_sidecar_nothing_is_published(
        self, tmp_path: Path,
    ) -> None:
        attrs = self._export().attrs_known_before_the_grid(tmp_path, ["a"], 1)
        assert "feature_units" not in attrs

    def test_an_assembly_output_from_before_units_is_refused(
        self, tmp_path: Path,
    ) -> None:
        # Review of PR #749: it would be published as 1.1.0 without units.
        (tmp_path / "feature_agg_types.json").write_text(json.dumps(["static"]))
        with pytest.raises(ValueError, match="assembled before #728"):
            self._export().attrs_known_before_the_grid(tmp_path, ["a"], 1)

    @pytest.mark.parametrize(
        ("units", "match"),
        [
            (["events"], "1 entries, the grid has 2"),
            (["events", "km2", "km2"], "3 entries, the grid has 2"),
            ({"a": "events"}, "dict entries"),
            (["events", None], r"positions \[1\]"),
            (["", "km2"], r"positions \[0\]"),
        ],
    )
    def test_a_units_sidecar_that_is_not_one_per_feature_is_refused(
        self, tmp_path: Path, units: object, match: str,
    ) -> None:
        # Unlike the aggregation types, not left out with a warning: assembly
        # writes it with feature_names.json, so a mismatch is not one build.
        (tmp_path / "feature_units.json").write_text(json.dumps(units))
        with pytest.raises(ValueError, match=match):
            self._export().attrs_known_before_the_grid(tmp_path, ["a", "b"], 2)

    @pytest.mark.parametrize("key", ["ucdp_viewpoint", "acled_viewpoint"])
    def test_a_null_inside_a_viewpoint_declaration_is_a_value(
        self, key: str,
    ) -> None:
        # "No seed", "no event filter": declared settings, published as such.
        # The nested-null refusal is for the coverage dictionaries only.
        attrs = self._required() | {key: {"seed": None, "event_type_filter": None}}
        self._export().check_published_attrs(attrs)

    def test_a_viewpoint_declaration_written_as_null_is_refused(self) -> None:
        attrs = self._required() | {"ucdp_viewpoint": None}
        with pytest.raises(ValueError, match="ucdp_viewpoint"):
            self._export().check_published_attrs(attrs)

    @pytest.mark.parametrize("source", ["ucdp", "acled", "vdem"])
    def test_a_viewpoint_source_without_a_declaration_is_refused(
        self, source: str,
    ) -> None:
        # #671: its numbers would be published without saying what shaped
        # them. Refused before any array is read.
        for declared in (None, {}):
            prov = {"sources": {f"{source}_digest": "abc",
                                f"{source}_viewpoint": declared}}
            with pytest.raises(ValueError, match=f"{source}_viewpoint"):
                self._export()._attrs_from_provenance(prov)
        prov = {"sources": {f"{source}_digest": "abc"}}
        with pytest.raises(ValueError, match=f"{source}_viewpoint"):
            self._export()._attrs_from_provenance(prov)

    def test_a_source_that_was_not_assembled_needs_no_declaration(self) -> None:
        prov = {"sources": {"ucdp_digest": "abc", "ucdp_viewpoint": {"seed": 1},
                            "ucdp_bound_digest": _bound(487),
                            "acled_digest": None, "acled_viewpoint": None},
                "last_valid_month_id": 487}
        attrs = self._export()._attrs_from_provenance(prov)
        assert attrs["ucdp_viewpoint"] == {"seed": 1}
        assert "acled_viewpoint" not in attrs

    def test_the_vdem_hold_is_published(self) -> None:
        # #740: how V-Dem was held past its last year, and the error of
        # holding, reach the store's attributes unchanged.
        hold = {"max_months": 12, "backtest": {"errors": {}}}
        prov = {"sources": {"ucdp_digest": "abc", "ucdp_viewpoint": {"seed": 1},
                            "ucdp_bound_digest": _bound(487),
                            "vdem_digest": "def",
                            "vdem_viewpoint": {"hold": hold}},
                "last_valid_month_id": 487}
        attrs = self._export()._attrs_from_provenance(prov)
        assert attrs["vdem_viewpoint"] == {"hold": hold}
        self._export().check_published_attrs(self._required() | attrs)

    def test_the_profile_name_is_not_published(self) -> None:
        prov = {"sources": {"ucdp_digest": "abc",
                            "ucdp_viewpoint": {"profile": "p", "seed": 1},
                            "ucdp_bound_digest": _bound(487)},
                "last_valid_month_id": 487}
        attrs = self._export()._attrs_from_provenance(prov)
        assert attrs["ucdp_viewpoint"] == {"seed": 1}

    def test_ucdps_last_complete_month_is_published_as_assembly_declared(
        self,
    ) -> None:
        # ADR-052, amendment of 2026-12-13 (#748): the export publishes the
        # bound assembly read from the update names; it does not search.
        prov = {"sources": {"ucdp_digest": "abc", "ucdp_viewpoint": {"seed": 1},
                            "ucdp_bound_digest": _bound(562)},
                "last_valid_month_id": 562}
        attrs = self._export()._attrs_from_provenance(prov)
        assert attrs["last_valid_month_id"] == 562
        assert attrs["last_valid_date"] == "2026-10"

    def test_an_assembly_from_before_the_declared_bound_is_refused(self) -> None:
        # An older assembly wrote last_valid_month_id from its search for the
        # last non-zero month, which counts a month of stray events (#748).
        # Without ucdp_bound_digest the value cannot be told apart from that.
        prov = {"sources": {"ucdp_digest": "abc", "ucdp_viewpoint": {"seed": 1}},
                "last_valid_month_id": 563}
        with pytest.raises(ValueError, match="update names"):
            self._export()._attrs_from_provenance(prov)
        prov = {"sources": {"ucdp_digest": "abc", "ucdp_viewpoint": {"seed": 1},
                            "ucdp_bound_digest": _bound(487)}}
        with pytest.raises(ValueError, match="update names"):
            self._export()._attrs_from_provenance(prov)

    @pytest.mark.parametrize("bound", [488, True, "487", 487.0])
    def test_a_bound_its_digest_does_not_vouch_for_is_refused(self, bound) -> None:
        # The digest is recorded for 487; any other value beside it was not
        # read from the update names by the assembly that wrote the digest.
        prov = {"sources": {"ucdp_digest": "abc", "ucdp_viewpoint": {"seed": 1},
                            "ucdp_bound_digest": _bound(487)},
                "last_valid_month_id": bound}
        with pytest.raises(ValueError, match="update names"):
            self._export()._attrs_from_provenance(prov)

    def test_a_required_attribute_may_be_null(self) -> None:
        # build_tag is null on any checkout that is not exactly a tag.
        attrs = self._required() | {"build_tag": None}
        self._export().check_published_attrs(attrs)

    def test_no_attribute_is_both_required_and_conditional(self) -> None:
        export = self._export()
        assert not (export.REQUIRED_ATTRS & export.CONDITIONAL_ATTRS)


class TestPerSourceAttributesAreDeclared:
    """#675: three published attributes are dictionaries keyed per source,
    filled from assembly provenance by the shape of the key. A nested name
    is published exactly as a top-level one is, so it is declared too."""

    _export = staticmethod(TestPublishedAttributesAreDeclared._export)

    def test_every_declared_source_is_published(self) -> None:
        export = self._export()
        prov = {"sources": {}}
        for src in export.ASSEMBLED_SOURCES:
            prov[f"first_valid_{src}_month_id"] = 100
            prov[f"last_valid_{src}_month_id"] = 200
            prov["sources"][f"{src}_features"] = [f"{src}_x"]
        attrs = export._attrs_from_provenance(prov)
        n = len(export.ASSEMBLED_SOURCES)
        assert len(attrs["first_valid_month_ids"]) == n
        assert len(attrs["last_valid_month_ids"]) == n
        assert len(attrs["source_features"]) == n

    @pytest.mark.parametrize(
        "key, value",
        [
            ("first_valid_wdi_month_id", 361),
            ("last_valid_wdi_month_id", 540),
            ("dropped_features", ["x"]),
        ],
    )
    def test_a_key_for_an_undeclared_source_is_refused_by_name(
        self, key: str, value: object,
    ) -> None:
        # Refused, not silently dropped and not silently published. A
        # bound computed and then discarded one step before a consumer
        # could read it is the defect #476 was filed for.
        with pytest.raises(ValueError, match=key):
            self._export()._attrs_from_provenance({key: value})

    @pytest.mark.parametrize(
        "prov",
        [
            {"first_valid_acled_month_id": None},
            {"last_valid_acled_month_id": None},
            {"sources": {"acled_features": None}},
        ],
    )
    def test_a_null_for_a_declared_source_is_omitted_not_published(
        self, prov: dict,
    ) -> None:
        # Assembly writes `<source>_features: None` for a source it did not
        # assemble. Absent and null are different claims (#476).
        assert self._export()._attrs_from_provenance(prov) == {}

    def test_the_declared_sources_still_include_every_assembled_one(self) -> None:
        # An independent copy on purpose. Every other test here builds its
        # input from ASSEMBLED_SOURCES, so a source dropped from that tuple
        # would pass them all — and the monthly export would then refuse
        # that source's bounds in its first second.
        assert set(self._export().ASSEMBLED_SOURCES) >= {
            "acled", "ghspop", "ghsbuilts", "vdem", "shdi",
        }

    def test_the_same_key_nested_under_sources_is_refused(self) -> None:
        with pytest.raises(ValueError, match="dropped_features"):
            self._export()._attrs_from_provenance(
                {"sources": {"dropped_features": ["x"]}},
            )

    def test_keys_that_only_resemble_the_pattern_are_left_alone(self) -> None:
        # n_features ends in "_features" and is not a list; the singular
        # last_valid_month_id is deliberately kept out of the per-source
        # map. Neither is a per-source key and neither may trip this.
        attrs = self._export()._attrs_from_provenance(
            {"n_features": 79, "last_valid_month_id": 560},
        )
        assert attrs == {}
