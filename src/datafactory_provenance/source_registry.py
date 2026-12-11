"""Source registry — single source of truth for pipeline sources.

Every data source in the pipeline is declared here as a SourceEntry.
Consumers (health checks, pre-flight validation, assembly, remote
verification) import from this module instead of maintaining their
own hardcoded lists. Adding or removing a source is a one-entry
change. ADR-003 (declarations over inference), ADR-009 (boundary
contracts).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "PIPELINE_SOURCES",
    "SourceEntry",
    "get_all_features",
    "get_feature_agg_type_map",
    "get_required_env_vars",
    "get_source_slo",
    "validate_preflight",
]

_VALID_AGG_TYPES = frozenset({"extensive", "intensive", "static"})


@dataclass(frozen=True)
class SourceEntry:
    """A declared pipeline data source.

    Fields
    ------
    name : str
        Human-readable source name (must be unique across the registry).
    required_env_vars : tuple[str, ...]
        Environment variables that must be set for this source to run.
    features : tuple[str, ...]
        Feature names this source contributes to the assembled grid.
        Empty for sources that don't produce grid features directly
        (e.g. downstream layers like Consolidation).
    slo_hours : int | None
        Maximum acceptable age in hours before data is stale.
        None means static (never stale from age alone).
    ledger_path : Path | None
        Path to the provenance ledger relative to the provenance
        root directory (e.g. ``ucdp_annual/ingestion_ledger.jsonl``,
        not ``provenance/ucdp_annual/...``). Health scripts prepend
        their ``--provenance-dir`` argument.
    feature_units : tuple[str, ...]
        The unit of each feature, in the order of ``features`` (ADR-054
        §2, #728). A code that is not a quantity says so and names its
        code list (``"code: ..."``). Every feature has one: a missing or
        empty unit is refused, because a guessed or absent unit lets one
        published value mean two things. The evidence for each judgment
        is in the source's page under ``docs/sources/``.
    """

    name: str
    required_env_vars: tuple[str, ...] = ()
    features: tuple[str, ...] = ()
    feature_agg_types: tuple[str, ...] = ()
    feature_units: tuple[str, ...] = ()
    slo_hours: int | None = None
    ledger_path: Path | None = None

    def __post_init__(self) -> None:
        if not self.name:
            msg = "SourceEntry.name must be non-empty"
            raise ValueError(msg)
        for var in self.required_env_vars:
            if not var:
                msg = "required_env_vars must not contain empty strings"
                raise ValueError(msg)
        for feat in self.features:
            if not feat:
                msg = "features must not contain empty strings"
                raise ValueError(msg)
        if len(self.feature_agg_types) != len(self.features):
            msg = (
                f"feature_agg_types length ({len(self.feature_agg_types)}) "
                f"must match features length ({len(self.features)})"
            )
            raise ValueError(msg)
        for agg_type in self.feature_agg_types:
            if agg_type not in _VALID_AGG_TYPES:
                msg = (
                    f"invalid feature_agg_type {agg_type!r}, "
                    f"must be one of {sorted(_VALID_AGG_TYPES)}"
                )
                raise ValueError(msg)
        if len(self.feature_units) != len(self.features):
            msg = (
                f"{self.name}: feature_units length ({len(self.feature_units)}) "
                f"must match features length ({len(self.features)})"
            )
            raise ValueError(msg)
        for feat, unit in zip(self.features, self.feature_units, strict=True):
            if not isinstance(unit, str) or not unit.strip():
                msg = f"{self.name}: feature {feat!r} has no unit ({unit!r})"
                raise ValueError(msg)
        if self.slo_hours is not None and self.slo_hours <= 0:
            msg = f"slo_hours must be positive, got {self.slo_hours}"
            raise ValueError(msg)


# Units repeated across features (#728). The evidence behind each is in the
# source's page under docs/sources/.

#: One row of the viewpoint output per cell-month. An event the viewpoint
#: spreads over several months or cells is a row in each, so it counts once
#: in each; its deaths are divided among them (ADR-053).
UCDP_EVENTS = "events (an event spread over cell-months counts once in each)"
UCDP_DEATHS = "deaths (UCDP best estimate)"
#: PRIO-GRID states "%"; the values run 0-100.
PCT_COVER = "% of the cell"
PCT_MALNOURISHED = "% of children malnourished"
#: PRIO-GRID states "resource presence"; the harvest holds only 1s.
RESOURCE_FOUND = "1 = found in the cell, 0 = not"
#: PRIO-GRID states "persons per 10,000"; the source (SEDAC) is a rate.
INFANT_DEATHS = "infant deaths per 10,000 live births"
#: The grid holds 0 where PRIO-GRID has no value (assembly zero-fills).
MONTH_OF_YEAR = "month of the year, 1-12 (0 = none)"
VDEM_BOUNDED = "index, 0-1"
#: V-Dem's measurement-model point estimates: no fixed bounds.
VDEM_INTERVAL = "interval scale, unbounded, centred near 0"
SHDI_INDEX = "index, 0-1"


PIPELINE_SOURCES: tuple[SourceEntry, ...] = (
    # ── Harvest layer (raw data ingestion) ──
    SourceEntry(
        name="UCDP Annual",
        required_env_vars=("UCDP_API_TOKEN",),
        features=(
            "ged_sb_count", "ged_sb_best",
            "ged_ns_count", "ged_ns_best",
            "ged_os_count", "ged_os_best",
        ),
        feature_agg_types=(
            "extensive", "extensive",
            "extensive", "extensive",
            "extensive", "extensive",
        ),
        feature_units=(
            UCDP_EVENTS, UCDP_DEATHS,
            UCDP_EVENTS, UCDP_DEATHS,
            UCDP_EVENTS, UCDP_DEATHS,
        ),
        slo_hours=8760,
        ledger_path=Path(
            "ucdp_annual/ingestion_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="UCDP Candidate",
        required_env_vars=("UCDP_API_TOKEN",),
        slo_hours=744,
        ledger_path=Path(
            "ucdp_candidate/ingestion_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="UCDP .9",
        required_env_vars=("UCDP_API_TOKEN",),
        slo_hours=744,
        ledger_path=Path(
            "ucdp_dot9/ingestion_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="ACLED",
        required_env_vars=("ACLED_USERNAME", "ACLED_PASSWORD"),
        features=(
            "acled_count", "acled_battles",
            "acled_explosions", "acled_vac",
            "acled_protests", "acled_riots",
            "acled_strategic", "acled_fatalities",
        ),
        feature_agg_types=(
            "extensive", "extensive",
            "extensive", "extensive",
            "extensive", "extensive",
            "extensive", "extensive",
        ),
        feature_units=(
            "events", "events",
            "events", "events",
            "events", "events",
            "events", "deaths (ACLED reported fatalities)",
        ),
        slo_hours=744,
        ledger_path=Path(
            "acled/ingestion_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="GHS-POP",
        features=(
            "ghspop_pop_count",
        ),
        feature_agg_types=(
            "extensive",
        ),
        feature_units=(
            "persons",
        ),
        slo_hours=None,
        ledger_path=Path(
            "ghspop/ingestion_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="GHS-BUILT-S",
        features=(
            "ghsbuilts_built_area",
        ),
        # Square metres of built-up surface summed over the cell's pixels
        # (_aggregate_with_alignment in the ghsbuilts_v1 builder; ADR-034):
        # a quantity, so it adds up over cells like population (#724;
        # ADR-048 amendment of 2026-12-07).
        feature_agg_types=(
            "extensive",
        ),
        feature_units=(
            "m2 of built-up surface",
        ),
        slo_hours=None,
        ledger_path=Path(
            "ghsbuilts/ingestion_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="PRIO-GRID Static",
        features=(
            "agri_gc", "aquaveg_gc", "barren_gc",
            "cmr_max", "cmr_mean", "cmr_min", "cmr_sd",
            "diamprim_s", "diamsec_s",
            "forest_gc", "gem_s",
            "goldplacer_s", "goldsurface_s", "goldvein_s",
            "growend", "growstart", "harvarea",
            "herb_gc",
            "imr_max", "imr_mean", "imr_min", "imr_sd",
            "landarea", "maincrop", "mountains_mean",
            "petroleum_s", "rainseas",
            "shrub_gc",
            "ttime_max", "ttime_mean", "ttime_min", "ttime_sd",
            "urban_gc", "water_gc",
        ),
        feature_agg_types=(
            "static", "static", "static",
            "static", "static", "static", "static",
            "static", "static",
            "static", "static",
            "static", "static", "static",
            "static", "static", "static",
            "static",
            "static", "static", "static", "static",
            "static", "static", "static",
            "static", "static",
            "static",
            "static", "static", "static", "static",
            "static", "static",
        ),
        feature_units=(
            PCT_COVER, PCT_COVER, PCT_COVER,
            PCT_MALNOURISHED, PCT_MALNOURISHED, PCT_MALNOURISHED, PCT_MALNOURISHED,
            RESOURCE_FOUND, RESOURCE_FOUND,
            PCT_COVER, RESOURCE_FOUND,
            RESOURCE_FOUND, RESOURCE_FOUND, RESOURCE_FOUND,
            MONTH_OF_YEAR, MONTH_OF_YEAR, "hectares",
            PCT_COVER,
            INFANT_DEATHS, INFANT_DEATHS, INFANT_DEATHS, INFANT_DEATHS,
            "km2", "code: MIRCA2000 crop class 1-52, not a quantity (0 = none)",
            "proportion of the cell, 0-1",
            RESOURCE_FOUND, MONTH_OF_YEAR,
            PCT_COVER,
            "minutes", "minutes", "minutes", "minutes",
            PCT_COVER, PCT_COVER,
        ),
        slo_hours=None,
        ledger_path=Path(
            "priogrid_static/ingestion_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="V-Dem",
        features=(
            "vdem_v2xcl_dmove",
            "vdem_v2xeg_eqdr",
            "vdem_v2xpe_exlsocgr",
            "vdem_v2x_clphy",
            "vdem_v2xcl_prpty",
            "vdem_v2x_ex_military",
            "vdem_v2x_ex_party",
            "vdem_v2x_horacc",
            "vdem_v2xnp_client",
            "vdem_v2xnp_regcorr",
            "vdem_v2xpe_exlgeo",
            "vdem_v2x_veracc",
            "vdem_v2xpe_exlpol",
            "vdem_v2x_diagacc",
            "vdem_v2x_divparctrl",
            "vdem_v2xeg_eqprotec",
            "vdem_v2x_genpp",
            "vdem_v2xpe_exlgender",
            "vdem_v2x_hosabort",
            "vdem_v2x_libdem",
            "vdem_v2xcl_rol",
            "vdem_v2x_accountability",
            "vdem_age_months",
        ),
        feature_agg_types=(
            "intensive", "intensive", "intensive",
            "intensive", "intensive", "intensive",
            "intensive", "intensive", "intensive",
            "intensive", "intensive", "intensive",
            "intensive", "intensive", "intensive",
            "intensive", "intensive", "intensive",
            "intensive", "intensive", "intensive",
            "intensive",
            "intensive",
        ),
        feature_units=(
            VDEM_BOUNDED,  # vdem_v2xcl_dmove
            VDEM_BOUNDED,  # vdem_v2xeg_eqdr
            VDEM_BOUNDED,  # vdem_v2xpe_exlsocgr
            VDEM_BOUNDED,  # vdem_v2x_clphy
            VDEM_BOUNDED,  # vdem_v2xcl_prpty
            VDEM_BOUNDED,  # vdem_v2x_ex_military
            VDEM_BOUNDED,  # vdem_v2x_ex_party
            VDEM_INTERVAL,  # vdem_v2x_horacc
            VDEM_BOUNDED,  # vdem_v2xnp_client
            VDEM_BOUNDED,  # vdem_v2xnp_regcorr
            VDEM_BOUNDED,  # vdem_v2xpe_exlgeo
            VDEM_INTERVAL,  # vdem_v2x_veracc
            VDEM_BOUNDED,  # vdem_v2xpe_exlpol
            VDEM_INTERVAL,  # vdem_v2x_diagacc
            VDEM_INTERVAL,  # vdem_v2x_divparctrl
            VDEM_BOUNDED,  # vdem_v2xeg_eqprotec
            VDEM_BOUNDED,  # vdem_v2x_genpp
            VDEM_BOUNDED,  # vdem_v2xpe_exlgender
            VDEM_BOUNDED,  # vdem_v2x_hosabort
            VDEM_BOUNDED,  # vdem_v2x_libdem
            VDEM_BOUNDED,  # vdem_v2xcl_rol
            VDEM_INTERVAL,  # vdem_v2x_accountability
            "months since last observed",
        ),
        slo_hours=None,
        ledger_path=Path(
            "vdem/ingestion_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="SHDI",
        required_env_vars=("GDL_API_TOKEN",),
        features=(
            "shdi_shdi", "shdi_healthindex",
            "shdi_edindex", "shdi_incindex",
        ),
        feature_agg_types=(
            "intensive", "intensive",
            "intensive", "intensive",
        ),
        feature_units=(
            SHDI_INDEX, SHDI_INDEX,
            SHDI_INDEX, SHDI_INDEX,
        ),
        slo_hours=None,
        ledger_path=Path(
            "shdi/ingestion_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="PRIO-GRID Shapefile",
        slo_hours=None,
        ledger_path=Path(
            "priogrid/ingestion_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="GAUL Admin",
        features=(
            "gaul0_code", "gaul1_code", "gaul2_code",
        ),
        feature_agg_types=(
            "static", "static", "static",
        ),
        feature_units=(
            "code: GAUL 2024 country code, not a quantity (-1 = none)",
            (
                "code: GAUL 2024 admin-1 code, not a quantity "
                "(-1 = none; other negatives: ADR-043)"
            ),
            (
                "code: GAUL 2024 admin-2 code, not a quantity "
                "(-1 = none; other negatives: ADR-043)"
            ),
        ),
        slo_hours=None,
        # No ledger_path: GAUL admin boundaries are static shapefiles
        # read directly by assemble_grid.py, not harvested via a
        # provenance-tracked ingestion pipeline.
    ),
    # ── Downstream layers ──
    SourceEntry(
        name="Consolidation",
        slo_hours=744,
        ledger_path=Path(
            "consolidation/ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="ACLED Consolidation",
        slo_hours=744,
        ledger_path=Path(
            "consolidation/acled_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="Viewpoint",
        slo_hours=744,
        ledger_path=Path(
            "viewpoint/ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="ACLED Viewpoint",
        slo_hours=744,
        ledger_path=Path(
            "viewpoint/acled_v1_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="GHS-POP Viewpoint",
        slo_hours=None,
        ledger_path=Path(
            "viewpoint/ghspop_v1_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="GHS-BUILT-S Viewpoint",
        slo_hours=None,
        ledger_path=Path(
            "viewpoint/ghsbuilts_v1_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="V-Dem Viewpoint",
        slo_hours=None,
        ledger_path=Path(
            "viewpoint/vdem_v1_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="SHDI Viewpoint",
        slo_hours=None,
        ledger_path=Path(
            "viewpoint/shdi_v1_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="Compilation",
        slo_hours=744,
        ledger_path=Path(
            "compilation/ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="ACLED Compilation",
        slo_hours=744,
        ledger_path=Path(
            "compilation/acled_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="GHS-POP Compilation",
        slo_hours=None,
        ledger_path=Path(
            "compilation/ghspop_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="GHS-BUILT-S Compilation",
        slo_hours=None,
        ledger_path=Path(
            "compilation/ghsbuilts_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="V-Dem Compilation",
        slo_hours=None,
        ledger_path=Path(
            "compilation/vdem_ledger.jsonl"
        ),
    ),
    SourceEntry(
        name="SHDI Compilation",
        slo_hours=None,
        ledger_path=Path(
            "compilation/shdi_ledger.jsonl"
        ),
    ),
)


def get_source_slo(
    sources: tuple[SourceEntry, ...] = PIPELINE_SOURCES,
) -> dict[str, int | None]:
    """Build name → SLO-hours mapping from the registry."""
    return {s.name: s.slo_hours for s in sources}


def get_all_features(
    sources: tuple[SourceEntry, ...] = PIPELINE_SOURCES,
) -> tuple[str, ...]:
    """Ordered feature tuple from all sources that declare features."""
    result: list[str] = []
    for s in sources:
        result.extend(s.features)
    return tuple(result)


def get_feature_agg_type_map(
    sources: tuple[SourceEntry, ...] = PIPELINE_SOURCES,
) -> dict[str, str]:
    """Build feature_name → agg_type mapping from the registry."""
    result: dict[str, str] = {}
    for s in sources:
        for feat, agg_type in zip(
            s.features, s.feature_agg_types, strict=True,
        ):
            result[feat] = agg_type
    return result


def get_feature_unit_map(
    sources: tuple[SourceEntry, ...] = PIPELINE_SOURCES,
) -> dict[str, str]:
    """Build feature_name → unit mapping from the registry (#728)."""
    result: dict[str, str] = {}
    for s in sources:
        for feat, unit in zip(s.features, s.feature_units, strict=True):
            result[feat] = unit
    return result


def get_required_env_vars(
    sources: tuple[SourceEntry, ...] = PIPELINE_SOURCES,
) -> set[str]:
    """Union of all required environment variables."""
    result: set[str] = set()
    for s in sources:
        result.update(s.required_env_vars)
    return result


def validate_preflight(
    sources: tuple[SourceEntry, ...] = PIPELINE_SOURCES,
) -> list[dict[str, str]]:
    """Validate all source prerequisites.

    Checks that required environment variables are set and non-empty.
    Returns a list of {name, source, status, detail} dicts. Status
    is "OK" or "FAIL". The ``source`` field names the first
    SourceEntry that requires this variable.
    """
    results: list[dict[str, str]] = []
    seen_vars: set[str] = set()

    for source in sources:
        for var in source.required_env_vars:
            if var in seen_vars:
                continue
            seen_vars.add(var)
            value = os.environ.get(var, "")
            if value:
                results.append({
                    "name": var,
                    "source": source.name,
                    "status": "OK",
                    "detail": "set",
                })
            else:
                results.append({
                    "name": var,
                    "source": source.name,
                    "status": "FAIL",
                    "detail": (
                        f"not set — add to ~/.profile: "
                        f"export {var}=\"...\""
                    ),
                })

    return results
