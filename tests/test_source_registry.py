"""Tests for the source registry (ADR-003, ADR-009).

The source registry is the single source of truth for pipeline
sources. These tests verify structural invariants, validation
logic, and the pre-flight check function.
"""

from __future__ import annotations

import os
from unittest.mock import patch

import pytest

from datafactory_provenance.source_registry import (
    PIPELINE_SOURCES,
    SourceEntry,
    get_all_features,
    get_feature_agg_type_map,
    get_feature_unit_map,
    get_required_env_vars,
    get_source_slo,
    validate_preflight,
)


class TestSourceEntry:
    """SourceEntry frozen dataclass validation."""

    def test_valid_construction(self) -> None:
        entry = SourceEntry(
            name="test",
            required_env_vars=("TOKEN",),
            features=("feat_a",),
            feature_agg_types=("extensive",),
            feature_units=("events",),
            slo_hours=744,
        )
        assert entry.name == "test"
        assert entry.required_env_vars == ("TOKEN",)

    def test_empty_name_rejected(self) -> None:
        with pytest.raises(ValueError, match="name"):
            SourceEntry(name="")

    def test_empty_env_var_rejected(self) -> None:
        with pytest.raises(ValueError, match="empty"):
            SourceEntry(name="x", required_env_vars=("",))

    def test_empty_feature_rejected(self) -> None:
        with pytest.raises(ValueError, match="empty"):
            SourceEntry(name="x", features=("",))

    def test_negative_slo_rejected(self) -> None:
        with pytest.raises(ValueError, match="positive"):
            SourceEntry(name="x", slo_hours=-1)

    def test_zero_slo_rejected(self) -> None:
        with pytest.raises(ValueError, match="positive"):
            SourceEntry(name="x", slo_hours=0)

    def test_frozen_immutability(self) -> None:
        entry = SourceEntry(name="x")
        with pytest.raises(AttributeError):
            entry.name = "y"  # type: ignore[misc]

    def test_none_slo_allowed(self) -> None:
        entry = SourceEntry(name="static", slo_hours=None)
        assert entry.slo_hours is None


class TestPipelineSources:
    """Structural invariants on PIPELINE_SOURCES."""

    def test_no_duplicate_names(self) -> None:
        names = [s.name for s in PIPELINE_SOURCES]
        assert len(names) == len(set(names)), (
            f"duplicate names: "
            f"{[n for n in names if names.count(n) > 1]}"
        )

    def test_no_duplicate_features(self) -> None:
        all_feats: list[str] = []
        for s in PIPELINE_SOURCES:
            all_feats.extend(s.features)
        dupes = [f for f in set(all_feats) if all_feats.count(f) > 1]
        assert not dupes, f"duplicate features: {dupes}"

    def test_feature_count_is_80(self) -> None:
        """6 UCDP + 8 ACLED + 1 GHS-POP + 1 GHS-BUILT-S
        + 23 V-Dem + 4 SHDI + 34 static + 3 admin = 80."""
        assert len(get_all_features()) == 80

    def test_shdi_has_four_features(self) -> None:
        """SHDI contributes 4 features to the grid."""
        shdi = [s for s in PIPELINE_SOURCES if s.name == "SHDI"]
        assert len(shdi) == 1
        assert shdi[0].features == (
            "shdi_shdi", "shdi_healthindex",
            "shdi_edindex", "shdi_incindex",
        )

    def test_shdi_downstream_entries_exist(self) -> None:
        """SHDI viewpoint and compilation layers are registered."""
        names = {s.name for s in PIPELINE_SOURCES}
        assert "SHDI Viewpoint" in names
        assert "SHDI Compilation" in names

    def test_ucdp_features_first(self) -> None:
        feats = get_all_features()
        assert feats[0] == "ged_sb_count"
        assert feats[5] == "ged_os_best"

    def test_acled_features_after_ucdp(self) -> None:
        feats = get_all_features()
        assert feats[6] == "acled_count"
        assert feats[13] == "acled_fatalities"

    def test_admin_features_last(self) -> None:
        feats = get_all_features()
        assert feats[-1] == "gaul2_code"
        assert feats[-3] == "gaul0_code"

    def test_all_sources_have_names(self) -> None:
        for s in PIPELINE_SOURCES:
            assert s.name

    def test_sources_with_credentials(self) -> None:
        cred_sources = [
            s for s in PIPELINE_SOURCES if s.required_env_vars
        ]
        assert len(cred_sources) >= 4  # UCDP × 3 + ACLED

    def test_at_least_one_source_per_slo_category(self) -> None:
        slos = {s.slo_hours for s in PIPELINE_SOURCES}
        assert None in slos  # static sources
        assert 744 in slos   # monthly sources
        assert 8760 in slos  # yearly sources


class TestFeatureAggTypes:
    """ADR-048: feature_agg_types coherence with features."""

    def test_every_source_has_matching_lengths(self) -> None:
        for s in PIPELINE_SOURCES:
            assert len(s.feature_agg_types) == len(s.features), (
                f"{s.name}: feature_agg_types length "
                f"({len(s.feature_agg_types)}) != features length "
                f"({len(s.features)})"
            )

    def test_all_types_are_valid(self) -> None:
        valid = {"extensive", "intensive", "static"}
        for s in PIPELINE_SOURCES:
            for agg_type in s.feature_agg_types:
                assert agg_type in valid, (
                    f"{s.name}: invalid agg type {agg_type!r}"
                )

    def test_map_returns_80_entries(self) -> None:
        agg_map = get_feature_agg_type_map()
        assert len(agg_map) == 80

    def test_map_covers_all_features(self) -> None:
        agg_map = get_feature_agg_type_map()
        all_feats = get_all_features()
        assert set(agg_map.keys()) == set(all_feats)

    def test_static_count_is_37(self) -> None:
        agg_map = get_feature_agg_type_map()
        static = [f for f, t in agg_map.items() if t == "static"]
        assert len(static) == 37

    def test_ucdp_features_are_extensive(self) -> None:
        agg_map = get_feature_agg_type_map()
        assert agg_map["ged_sb_best"] == "extensive"
        assert agg_map["ged_os_count"] == "extensive"

    def test_acled_features_are_extensive(self) -> None:
        agg_map = get_feature_agg_type_map()
        assert agg_map["acled_count"] == "extensive"
        assert agg_map["acled_fatalities"] == "extensive"

    def test_ghspop_is_extensive(self) -> None:
        agg_map = get_feature_agg_type_map()
        assert agg_map["ghspop_pop_count"] == "extensive"

    def test_ghsbuilts_is_extensive(self) -> None:
        # It is summed square metres (ghsbuilts_v1, aggregation "sum"), not
        # a fraction: it adds up over cells (#724).
        agg_map = get_feature_agg_type_map()
        assert agg_map["ghsbuilts_built_area"] == "extensive"

    def test_the_extensive_features_are_exactly_these(self) -> None:
        # Pinned by name, not by count: a swap that keeps the totals (one
        # count declared intensive, one index declared extensive) would
        # otherwise pass. With the 80-feature and static-37 tests, this also
        # fixes the intensive set. That the built-up area is a sum of m² is
        # tested in test_ghsbuilts_viewpoint.py, on the aggregation helper
        # (TestAggregationConservationGreen) and end to end only by
        # test_large_uint32_full_flow (#724).
        agg_map = get_feature_agg_type_map()
        extensive = {f for f, t in agg_map.items() if t == "extensive"}
        assert extensive == {
            "ged_sb_best", "ged_ns_best", "ged_os_best",
            "ged_sb_count", "ged_ns_count", "ged_os_count",
            "acled_count", "acled_battles", "acled_explosions", "acled_vac",
            "acled_protests", "acled_riots", "acled_strategic", "acled_fatalities",
            "ghspop_pop_count", "ghsbuilts_built_area",
        }

    def test_vdem_features_are_intensive(self) -> None:
        agg_map = get_feature_agg_type_map()
        assert agg_map["vdem_v2x_libdem"] == "intensive"

    def test_shdi_features_are_intensive(self) -> None:
        agg_map = get_feature_agg_type_map()
        assert agg_map["shdi_shdi"] == "intensive"
        assert agg_map["shdi_healthindex"] == "intensive"

    def test_gaul_features_are_static(self) -> None:
        agg_map = get_feature_agg_type_map()
        assert agg_map["gaul0_code"] == "static"

    def test_priogrid_static_features_are_static(self) -> None:
        agg_map = get_feature_agg_type_map()
        assert agg_map["landarea"] == "static"
        assert agg_map["mountains_mean"] == "static"

    def test_length_mismatch_rejected(self) -> None:
        with pytest.raises(ValueError, match="must match"):
            SourceEntry(
                name="bad",
                features=("a", "b"),
                feature_agg_types=("extensive",),
            )

    def test_invalid_type_rejected(self) -> None:
        with pytest.raises(ValueError, match="invalid"):
            SourceEntry(
                name="bad",
                features=("a",),
                feature_agg_types=("unknown",),
                feature_units=("events",),
            )

    def test_custom_sources(self) -> None:
        sources = (
            SourceEntry(
                name="a",
                features=("x", "y"),
                feature_agg_types=("extensive", "intensive"),
                feature_units=("events", "index, 0-1"),
            ),
        )
        agg_map = get_feature_agg_type_map(sources)
        assert agg_map == {"x": "extensive", "y": "intensive"}


class TestFeatureUnits:
    """Each feature's unit (ADR-054 §2, #728)."""

    def test_every_feature_has_a_unit(self) -> None:
        units = get_feature_unit_map()
        assert list(units) == list(get_all_features())
        assert all(u.strip() for u in units.values())

    def test_the_counts_and_deaths_say_so(self) -> None:
        units = get_feature_unit_map()
        assert units["ged_sb_best"] == "deaths (UCDP best estimate)"
        assert units["ged_sb_count"].startswith("events")
        assert units["acled_battles"] == "events"
        assert units["ghspop_pop_count"] == "persons"
        assert units["ghsbuilts_built_area"] == "m2 of built-up surface"

    def test_the_judgments_of_issue_689(self) -> None:
        # Where PRIO-GRID's stated unit is not published as stated, and the
        # V-Dem scale split; docs/sources/ holds the evidence for each.
        units = get_feature_unit_map()
        assert units["mountains_mean"] == "proportion of the cell, 0-1"
        assert units["imr_mean"] == "infant deaths per 10,000 live births"
        assert units["vdem_v2x_libdem"] == "index, 0-1"
        assert units["vdem_v2x_horacc"].startswith("interval scale, unbounded")
        assert units["vdem_age_months"] == "months since last observed"

    def test_the_codes_say_they_are_not_quantities(self) -> None:
        units = get_feature_unit_map()
        codes = {f for f, u in units.items() if u.startswith("code:")}
        assert codes == {"maincrop", "gaul0_code", "gaul1_code", "gaul2_code"}
        assert all("not a quantity" in units[f] for f in codes)

    def test_a_missing_unit_is_refused(self) -> None:
        with pytest.raises(ValueError, match="feature_units length"):
            SourceEntry(
                name="bad",
                features=("a", "b"),
                feature_agg_types=("extensive", "extensive"),
                feature_units=("events",),
            )

    @pytest.mark.parametrize("unit", ["", "   ", None])
    def test_an_empty_or_null_unit_is_refused(self, unit: object) -> None:
        with pytest.raises(ValueError, match="has no unit"):
            SourceEntry(
                name="bad",
                features=("a",),
                feature_agg_types=("extensive",),
                feature_units=(unit,),  # type: ignore[arg-type]
            )


class TestGetSourceSlo:
    """get_source_slo() derives SLO dict from registry."""

    def test_returns_dict_with_all_names(self) -> None:
        slo = get_source_slo()
        names = {s.name for s in PIPELINE_SOURCES}
        assert set(slo.keys()) == names

    def test_static_sources_are_none(self) -> None:
        slo = get_source_slo()
        assert slo["PRIO-GRID Static"] is None
        assert slo["PRIO-GRID Shapefile"] is None

    def test_monthly_sources_are_744(self) -> None:
        slo = get_source_slo()
        assert slo["ACLED"] == 744
        assert slo["Compilation"] == 744


class TestGetAllFeatures:
    """get_all_features() returns ordered feature tuple."""

    def test_returns_tuple(self) -> None:
        feats = get_all_features()
        assert isinstance(feats, tuple)

    def test_custom_sources(self) -> None:
        sources = (
            SourceEntry(
                name="a",
                features=("x", "y"),
                feature_agg_types=("extensive", "intensive"),
                feature_units=("events", "index, 0-1"),
            ),
            SourceEntry(
                name="b",
                features=("z",),
                feature_agg_types=("static",),
                feature_units=("km2",),
            ),
        )
        assert get_all_features(sources) == ("x", "y", "z")


class TestGetRequiredEnvVars:
    """get_required_env_vars() collects all credential env vars."""

    def test_includes_ucdp_token(self) -> None:
        assert "UCDP_API_TOKEN" in get_required_env_vars()

    def test_includes_acled_creds(self) -> None:
        env_vars = get_required_env_vars()
        assert "ACLED_USERNAME" in env_vars
        assert "ACLED_PASSWORD" in env_vars


class TestValidatePreflight:
    """validate_preflight() checks env vars."""

    def test_all_ok_when_vars_set(self) -> None:
        sources = (
            SourceEntry(
                name="test",
                required_env_vars=("TEST_VAR",),
            ),
        )
        with patch.dict(os.environ, {"TEST_VAR": "value"}):
            results = validate_preflight(sources)
        assert len(results) == 1
        assert results[0]["status"] == "OK"
        assert results[0]["source"] == "test"

    def test_fail_when_var_missing(self) -> None:
        sources = (
            SourceEntry(
                name="test",
                required_env_vars=("MISSING_VAR_XYZ",),
            ),
        )
        env = os.environ.copy()
        env.pop("MISSING_VAR_XYZ", None)
        with patch.dict(os.environ, env, clear=True):
            results = validate_preflight(sources)
        assert len(results) == 1
        assert results[0]["status"] == "FAIL"
        assert "~/.profile" in results[0]["detail"]

    def test_fail_when_var_empty(self) -> None:
        sources = (
            SourceEntry(
                name="test",
                required_env_vars=("EMPTY_VAR",),
            ),
        )
        with patch.dict(os.environ, {"EMPTY_VAR": ""}):
            results = validate_preflight(sources)
        assert results[0]["status"] == "FAIL"

    def test_deduplicates_env_vars(self) -> None:
        sources = (
            SourceEntry(
                name="a",
                required_env_vars=("SHARED_TOKEN",),
            ),
            SourceEntry(
                name="b",
                required_env_vars=("SHARED_TOKEN",),
            ),
        )
        with patch.dict(os.environ, {"SHARED_TOKEN": "val"}):
            results = validate_preflight(sources)
        assert len(results) == 1
