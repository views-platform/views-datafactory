"""V-Dem viewpoint v1 — country-year to grid-monthly broadcast.

Reads V-Dem harvest output (country-year Parquet), applies ISO3→pgid
crosswalk via GAUL admin boundaries, and expands annual values to
monthly (step function: constant within each year).

Past V-Dem's last observed year, each country observed in that year keeps
that year's values for at most ``HOLD_MONTHS`` months, and an age column
says, per row, how many months a value has been held (ADR-052 §5, #740).
The error of holding is measured by holding the year before the last
forward over the last, and is written into the parquet's declaration.
A feature whose error cannot be measured is not held.

No consolidation layer (ADR-035: single annual release).
Viewpoint reads directly from data/raw/vdem/.

Implements ADR-014 (viewpoints as derived views), ADR-035 (V-Dem).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from datafactory_provenance import (
    DIGEST_SCHEME,
    LEDGER_VERSION,
    VIEWS_EPOCH_YEAR,
    append_ledger_entry,
    compute_file_digest,
)
from datafactory_viewpoint.builders import register_builder
from datafactory_viewpoint.declaration import with_declaration
from datafactory_viewpoint.temporal import (
    VALID_TEMPORAL_INTERPOLATIONS,
    interpolate_temporal,
)
from datafactory_viewpoint.viewpoint_result import ViewpointResult

logger = logging.getLogger(__name__)

DATASET_ID = "vdem_viewpoint"

#: How many months past V-Dem's last observed year its values are held:
#: one sampling interval of a yearly series, the most ADR-052 §5
#: criterion 3 allows. Assembly checks the result independently.
HOLD_MONTHS = 12

#: The output column giving, per row, how many months its values have
#: been held: 0 inside an observed year, 1 to ``HOLD_MONTHS`` after it.
AGE_COLUMN = "age_months"

#: Compilation publishes every V-Dem column under this prefix
#: (``compile_vdem.VDEM_FEATURES``); the declaration names features as
#: the store does.
STORE_PREFIX = "vdem_"

VDEM_VARIABLES: tuple[str, ...] = (
    "v2xcl_dmove",
    "v2xeg_eqdr",
    "v2xpe_exlsocgr",
    "v2x_clphy",
    "v2xcl_prpty",
    "v2x_ex_military",
    "v2x_ex_party",
    "v2x_horacc",
    "v2xnp_client",
    "v2xnp_regcorr",
    "v2xpe_exlgeo",
    "v2x_veracc",
    "v2xpe_exlpol",
    "v2x_diagacc",
    "v2x_divparctrl",
    "v2xeg_eqprotec",
    "v2x_genpp",
    "v2xpe_exlgender",
    "v2x_hosabort",
    "v2x_libdem",
    "v2xcl_rol",
    "v2x_accountability",
)


# ---- Holding forward ----


def hold_backtest(
    country_epochs: dict[str, dict[str, dict[int, float]]],
    variables: tuple[str, ...],
    last_year: int,
) -> dict[str, dict[str, float | int | None]]:
    """The error of holding one year's values forward over the next.

    For each variable: every country with a finite value in both
    ``last_year - 1`` and ``last_year`` contributes the absolute
    difference, which is the error a one-year hold of ``last_year - 1``
    would have made (ADR-052 §5 criterion 4). Countries are weighted
    equally, whatever their number of cells.

    Returns, per variable, ``n_countries``, ``mae`` and
    ``p90_abs_error``. With no country to compare, ``n_countries`` is 0
    and the two errors are ``None``: the error cannot be measured.
    """
    result: dict[str, dict[str, float | int | None]] = {}
    for var in variables:
        errors = [
            abs(epochs[var][last_year] - epochs[var][last_year - 1])
            for epochs in country_epochs.values()
            if last_year in epochs[var] and last_year - 1 in epochs[var]
            and np.isfinite(epochs[var][last_year])
            and np.isfinite(epochs[var][last_year - 1])
        ]
        if errors:
            result[var] = {
                "n_countries": len(errors),
                "mae": round(float(np.mean(errors)), 6),
                "p90_abs_error": round(
                    float(np.quantile(errors, 0.9)), 6,
                ),
            }
        else:
            result[var] = {
                "n_countries": 0, "mae": None, "p90_abs_error": None,
            }
    return result


# ---- Config ----


@dataclass(frozen=True)
class VdemViewpointConfig:
    """Configuration for building a V-Dem viewpoint.

    Reads harvest Parquet (country-year), applies ISO3→pgid
    crosswalk from GAUL, expands annual to monthly, writes
    Parquet with (pgid, month_id, variable_columns).
    """

    source_path: Path = field(
        default_factory=lambda: Path(
            "data/raw/vdem/vdem_v16.parquet"
        )
    )
    crosswalk_path: Path = field(
        default_factory=lambda: Path(
            "data/raw/gaul_admin/iso3_code.parquet"
        )
    )

    output_path: Path = Path("data/viewpoint/vdem_v1.parquet")
    ledger_path: Path = Path(
        "provenance/viewpoint/vdem_v1_ledger.jsonl"
    )

    variables: tuple[str, ...] = VDEM_VARIABLES

    start_year: int = 1980
    end_year: int = 2025

    temporal_interpolation: str = "step"

    version: str = "vdem_v1"

    def __post_init__(self) -> None:
        if not self.version:
            msg = "version must be non-empty"
            logger.error(msg)
            raise ValueError(msg)
        if not self.variables:
            msg = "variables must be non-empty"
            logger.error(msg)
            raise ValueError(msg)
        if (
            self.temporal_interpolation
            not in VALID_TEMPORAL_INTERPOLATIONS
        ):
            msg = (
                f"temporal_interpolation "
                f"'{self.temporal_interpolation}' not in "
                f"{VALID_TEMPORAL_INTERPOLATIONS}"
            )
            logger.error(msg)
            raise ValueError(msg)
        if self.start_year < VIEWS_EPOCH_YEAR:
            msg = (
                f"start_year {self.start_year} is before "
                f"VIEWS epoch {VIEWS_EPOCH_YEAR}"
            )
            logger.error(msg)
            raise ValueError(msg)
        if self.end_year < self.start_year:
            msg = (
                f"end_year {self.end_year} < "
                f"start_year {self.start_year}"
            )
            logger.error(msg)
            raise ValueError(msg)

    @classmethod
    def from_shortcuts(
        cls,
        *,
        source_path: Path | None = None,
        crosswalk_path: Path | None = None,
    ) -> VdemViewpointConfig:
        """Construct config from shortcut arguments."""
        kwargs: dict = {}
        if source_path is not None:
            kwargs["source_path"] = source_path
        if crosswalk_path is not None:
            kwargs["crosswalk_path"] = crosswalk_path
        return cls(**kwargs)


# ---- Crosswalk ----


def _build_iso3_to_pgids(
    crosswalk_path: Path,
) -> dict[str, list[int]]:
    """Build ISO3 → list[pgid] mapping from GAUL iso3_code.parquet.

    The GAUL harvester writes iso3_code.parquet with columns
    (gid, value) where gid is pgid and value is ISO3 alpha-3.
    """
    table = pq.read_table(crosswalk_path)
    gids = table.column("gid").to_pylist()
    iso3s = table.column("value").to_pylist()

    mapping: dict[str, list[int]] = {}
    for gid, iso3 in zip(gids, iso3s, strict=True):
        if iso3 is None or iso3 == "":
            continue
        iso3_str = str(iso3)
        if iso3_str not in mapping:
            mapping[iso3_str] = []
        mapping[iso3_str].append(int(gid))

    logger.info(
        "Crosswalk: %d ISO3 codes → %d pgids",
        len(mapping),
        sum(len(v) for v in mapping.values()),
    )
    return mapping


# ---- Builder ----


def build_vdem_v1(
    config: VdemViewpointConfig,
) -> ViewpointResult:
    """Build V-Dem viewpoint v1 from harvested country-year data.

    For each (country, year): look up pgids via GAUL crosswalk,
    create 12 monthly rows (step function), write Parquet with
    (pgid, month_id, variable_columns).

    Returns:
        ViewpointResult with row counts and output digest.
    """
    if not config.source_path.exists():
        msg = f"Source file not found: {config.source_path}"
        logger.error(msg)
        raise FileNotFoundError(msg)

    if not config.crosswalk_path.exists():
        msg = (
            f"Crosswalk file not found: {config.crosswalk_path}"
        )
        logger.error(msg)
        raise FileNotFoundError(msg)

    # Build ISO3 → pgids mapping
    iso3_to_pgids = _build_iso3_to_pgids(config.crosswalk_path)

    # Read harvest output
    source_table = pq.read_table(config.source_path)
    n_input = source_table.num_rows

    iso3_col = source_table.column(
        "country_text_id"
    ).to_pylist()
    year_col = source_table.column("year").to_pylist()
    source_last_year = max(year_col, default=None)
    var_arrays = {
        var: source_table.column(var).to_numpy(
            zero_copy_only=False
        )
        for var in config.variables
        if var in source_table.column_names
    }
    del source_table

    missing_vars = (
        set(config.variables) - set(var_arrays.keys())
    )
    if missing_vars:
        msg = (
            f"Source Parquet missing variables: "
            f"{sorted(missing_vars)}"
        )
        logger.error(msg)
        raise ValueError(msg)

    # Phase 1: group source rows by country, building epoch dicts
    unmapped_countries: set[str] = set()
    n_filtered = 0

    country_epochs: dict[
        str, dict[str, dict[int, float]]
    ] = {}

    for i in range(n_input):
        iso3 = str(iso3_col[i])
        year = int(year_col[i])

        if year < config.start_year or year > config.end_year:
            n_filtered += 1
            continue

        if iso3_to_pgids.get(iso3) is None:
            unmapped_countries.add(iso3)
            continue

        if iso3 not in country_epochs:
            country_epochs[iso3] = {
                var: {} for var in config.variables
            }
        for var in config.variables:
            country_epochs[iso3][var][year] = float(
                var_arrays[var][i]
            )

    # Phase 2: interpolate via shared temporal module, expand
    pgid_chunks: list[np.ndarray] = []
    month_chunks: list[np.ndarray] = []
    var_chunks: dict[str, list[np.ndarray]] = {
        var: [] for var in config.variables
    }

    if not country_epochs:
        msg = "Viewpoint produced zero output rows"
        logger.error(msg)
        raise ValueError(msg)
    last_year = max(
        max(epochs[config.variables[0]])
        for epochs in country_epochs.values()
    )
    backtest = hold_backtest(country_epochs, config.variables, last_year)
    held_vars = [
        var for var in config.variables
        if backtest[var]["n_countries"]
    ]
    unmeasured = sorted(set(config.variables) - set(held_vars))
    # Hold only past the source's own last year. A build whose end_year
    # stops earlier would otherwise call real, filtered-out years "held".
    hold_allowed = last_year == source_last_year
    if not hold_allowed:
        logger.info(
            "V-Dem: end_year %d stops before the source's last year %s; "
            "nothing is held", config.end_year, source_last_year,
        )
    if unmeasured:
        logger.warning(
            "V-Dem: holding error not measurable for %s (no country has "
            "finite values in both %d and %d); these stay empty after %d",
            unmeasured, last_year - 1, last_year, last_year,
        )
    age_chunks: list[np.ndarray] = []
    n_countries_held = 0

    for iso3, var_epoch_map in country_epochs.items():
        pgid_arr = np.array(
            iso3_to_pgids[iso3], dtype=np.int32
        )
        n_pgids = len(pgid_arr)

        first_var = next(iter(var_epoch_map))
        years_present = sorted(var_epoch_map[first_var].keys())
        min_year = years_present[0]
        max_year = years_present[-1]
        # Only a country observed in V-Dem's last year is held: one whose
        # series ended earlier (a state that no longer exists) is not, nor
        # one whose last-year values are all missing, since its age would
        # then say "held" over nothing.
        has_value_to_hold = any(
            np.isfinite(var_epoch_map[var].get(last_year, np.nan))
            for var in held_vars
        )
        n_held = (
            HOLD_MONTHS
            if hold_allowed and max_year == last_year and has_value_to_hold
            else 0
        )
        n_countries_held += bool(n_held)

        monthly_vals: dict[str, list[float]] = {}
        for var, epochs in var_epoch_map.items():
            monthly_vals[var] = interpolate_temporal(
                epochs,
                strategy=config.temporal_interpolation,
                start_year=min_year,
                start_month=1,
                end_year=max_year,
                end_month=12,
            )

        n_observed = len(monthly_vals[first_var])
        for var in config.variables:
            held = (
                var_epoch_map[var].get(max_year, np.nan)
                if var in held_vars else np.nan
            )
            monthly_vals[var] = (
                list(monthly_vals[var]) + [held] * n_held
            )
        n_months = n_observed + n_held
        month_id_arr = np.array(
            [
                (min_year - VIEWS_EPOCH_YEAR) * 12 + m + 1
                for m in range(n_months)
            ],
            dtype=np.int32,
        )
        age_arr = np.concatenate([
            np.zeros(n_observed, dtype=np.float64),
            np.arange(1, n_held + 1, dtype=np.float64),
        ])

        pgid_chunks.append(np.tile(pgid_arr, n_months))
        month_chunks.append(
            np.repeat(month_id_arr, n_pgids)
        )
        age_chunks.append(np.repeat(age_arr, n_pgids))
        for var in config.variables:
            vals = np.array(
                monthly_vals[var], dtype=np.float64
            )
            var_chunks[var].append(
                np.repeat(vals, n_pgids)
            )

    empty_i32 = np.array([], dtype=np.int32)
    empty_f64 = np.array([], dtype=np.float64)
    pgid_rows = (
        np.concatenate(pgid_chunks) if pgid_chunks
        else empty_i32
    )
    month_id_rows = (
        np.concatenate(month_chunks) if month_chunks
        else empty_i32
    )
    age_rows = np.concatenate(age_chunks)
    var_rows: dict[str, np.ndarray] = {}
    for var in config.variables:
        chunks = var_chunks[var]
        var_rows[var] = (
            np.concatenate(chunks) if chunks else empty_f64
        )

    if unmapped_countries:
        logger.warning(
            "%d V-Dem countries not in GAUL crosswalk: %s",
            len(unmapped_countries),
            sorted(unmapped_countries)[:10],
        )

    if n_filtered > 0:
        logger.info(
            "Filtered %d rows outside year range %d–%d",
            n_filtered, config.start_year, config.end_year,
        )

    # Not empty: country_epochs was checked above, and every country in it
    # has at least one cell.
    n_output = len(pgid_rows)

    # Build Arrow table
    columns: dict[str, pa.Array] = {
        "pgid": pa.array(pgid_rows, type=pa.int32()),
        "month_id": pa.array(month_id_rows, type=pa.int32()),
    }
    for var in config.variables:
        columns[var] = pa.array(
            var_rows[var], type=pa.float64()
        )
    columns[AGE_COLUMN] = pa.array(age_rows, type=pa.float64())
    del pgid_rows, month_id_rows, var_rows, age_rows

    # What shaped the held months, carried to the published store
    # (ADR-052 §5 criteria 4 and 5, ADR-054 §2).
    hold = {
        "last_observed_year": last_year,
        "max_months": HOLD_MONTHS,
        "strategy": "constant: the last observed year's value",
        "age_feature": STORE_PREFIX + AGE_COLUMN,
        "features_held": (
            [STORE_PREFIX + var for var in held_vars] if hold_allowed else []
        ),
        "features_not_held": [
            STORE_PREFIX + var for var in config.variables
            if not hold_allowed or var in unmeasured
        ],
        "backtest": {
            "method": (
                f"hold {last_year - 1} forward over {last_year}; absolute "
                f"error per country, each country weighted equally"
            ),
            "errors": {
                STORE_PREFIX + var: backtest[var]
                for var in config.variables
            },
        },
    }
    table = with_declaration(pa.table(columns), {"hold": hold})

    # Write Parquet
    config.output_path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, config.output_path, compression="snappy")

    output_digest = compute_file_digest(config.output_path)

    # Provenance
    append_ledger_entry(config.ledger_path, {
        "dataset": DATASET_ID,
        "version": config.version,
        "n_input_rows": n_input,
        "n_output_rows": n_output,
        "n_variables": len(config.variables),
        "unmapped_countries": len(unmapped_countries),
        "n_filtered_years": n_filtered,
        "year_range": [config.start_year, config.end_year],
        "last_observed_year": last_year,
        "n_countries_held": n_countries_held,
        "hold": hold,
        "output_path": str(config.output_path),
        "output_digest": output_digest,
        "outcome": "success",
        "ledger_version": LEDGER_VERSION,
        "digest_algorithm": DIGEST_SCHEME,
    })

    logger.info(
        "V-Dem viewpoint %s built: %d input → %d output rows "
        "(%d variables, %d unmapped countries, digest: %s)",
        config.version,
        n_input,
        n_output,
        len(config.variables),
        len(unmapped_countries),
        output_digest,
    )

    return ViewpointResult(
        output_path=config.output_path,
        n_events_input=n_input,
        n_events_output=n_output,
        n_summary_expanded=0,
        n_spatially_distributed=0,
        n_filtered=n_filtered,
        output_digest=output_digest,
        version=config.version,
    )


register_builder("vdem_v1", build_vdem_v1)
