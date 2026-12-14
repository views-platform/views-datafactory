"""Grid compilation: place event data onto the spatiotemporal grid.

Reads viewpoint output Parquet, assigns each event to a (cell, month) bin,
aggregates using declared strategies, and outputs npy arrays with
sidecar coordinate files and provenance.
"""

from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from collections import defaultdict
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from datafactory_compilation.aggregation import get_strategy
from datafactory_compilation.compilation_config import (
    CompilationConfig,
    FeatureSpec,
)
from datafactory_compilation.conservation import (
    PlacementAccounting,
    assert_placement_conservation,
)
from datafactory_compilation.output import write_compilation_output
from datafactory_compilation.preflight import check_disk_space
from datafactory_priogrid.cell_generator import generate_grid
from datafactory_priogrid.temporal_generator import (
    generate_time_steps,
    to_views_month_id,
)
from datafactory_provenance import (
    VIEWPOINT_DECLARATION_KEY,
    compute_file_digest,
)

logger = logging.getLogger(__name__)

DATASET_ID = "compilation"

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _required_columns(config: CompilationConfig) -> set[str]:
    """Derive the minimal set of Parquet columns needed for compilation."""
    cols = {config.lat_field, config.lon_field, config.date_field}
    # Without this the pgid_field branch in _place_events reads a column
    # that was never loaded, so it falls back to the coordinates on every
    # row and the fix is inert while looking present. That is its own
    # mutation drill: reverting this line alone must turn the delivery
    # tests red.
    if config.pgid_field:
        cols.add(config.pgid_field)
    # The unit table groups the placed rows by these two columns. Unread,
    # there is nothing to group by; the same trap as pgid_field above.
    if config.unit_fields:
        cols.update(config.unit_fields)
    for feat in config.features:
        if feat.filter:
            cols.update(feat.filter.keys())
        if feat.strategy != "count" and feat.value_field:
            cols.add(feat.value_field)
    return cols


def _parse_month_index(
    date_str: str,
    start_year: int,
    start_month: int,
) -> int | None:
    """Parse a date string (YYYY-MM-DD) to a 0-based monthly index.

    Returns None if the date is outside the temporal range or malformed.
    """
    if not _DATE_RE.match(date_str):
        logger.warning("Malformed date string: %r", date_str)
        return None
    try:
        parts = date_str.split("-")
        year = int(parts[0])
        month = int(parts[1])
    except (ValueError, IndexError):
        return None

    if not (1 <= month <= 12):
        return None

    idx = (year - start_year) * 12 + (month - start_month)
    return idx if idx >= 0 else None


def _place_events(
    table: pa.Table,
    config: CompilationConfig,
) -> tuple[
    dict[tuple[int, int], np.ndarray], dict[str, np.ndarray]
]:
    """Assign events to (pgid_index, time_index) bins.

    Extracts placement columns (lat, lon, date) as lists, computes
    bin assignments, then extracts remaining columns as numpy arrays.
    Returns row-index bins and column arrays for aggregation.

    Args:
        table: A PyArrow Table with event data.
        config: Compilation configuration.

    Returns:
        Tuple of (bins, col_arrays) where bins maps
        (pgid_idx, time_idx) to numpy arrays of row indices,
        and col_arrays maps column names to numpy arrays.
    """
    from datafactory_priogrid.cell_generator import latlon_to_pgid

    n_cells = config.grid_config.n_cells
    n_steps = config.temporal_config.n_steps
    n_rows = table.num_rows

    # Extract only placement columns as Python lists
    lats = table[config.lat_field].to_pylist()
    lons = table[config.lon_field].to_pylist()
    dates = table[config.date_field].to_pylist()
    declared = (
        table[config.pgid_field].to_pylist()
        if config.pgid_field
        else None
    )

    # Phase 1: compute bin assignments (row_index → bin key)
    row_bins: dict[int, tuple[int, int]] = {}
    n_skipped_spatial = 0
    n_skipped_temporal = 0
    n_declared_cell = 0
    n_declared_absent = 0
    n_declared_invalid = 0

    for i in range(n_rows):
        lat, lon, date_str = lats[i], lons[i], dates[i]

        # A cell an upstream stage decided beats one derived from
        # coordinates the upstream stage did not update (ADR-015). The
        # fallback is for rows that carry no decision, not for rows
        # whose decision we dislike -- an out-of-range declared cell is
        # a data error, so it is counted rather than clamped. Invariant
        # 2 of ADR-024 clamps an out-of-bounds *coordinate* to the
        # nearest valid cell; that leniency is not extended here.
        pgid: int | None = None
        if declared is not None:
            raw = declared[i]
            if raw is None:
                # No decision was made for this row. This is the case
                # ADR-015:66 describes, and falling back is correct.
                n_declared_absent += 1
            else:
                candidate: int | None
                try:
                    candidate = int(raw)
                except (ValueError, TypeError):
                    candidate = None
                if candidate is not None and 1 <= candidate <= n_cells:
                    pgid = candidate
                    n_declared_cell += 1
                else:
                    # A decision was made and it is unusable: not an
                    # integer, or outside [1, n_cells]. Counted apart
                    # from the absent case because the two need
                    # different responses -- one is normal, the other
                    # means the upstream stage wrote something wrong.
                    n_declared_invalid += 1

        if pgid is None:
            if lat is None or lon is None:
                n_skipped_spatial += 1
                continue

            try:
                pgid = int(
                    latlon_to_pgid(
                        float(lat), float(lon), config.grid_config
                    )
                )
            except (ValueError, TypeError):
                n_skipped_spatial += 1
                continue

            if pgid < 1 or pgid > n_cells:
                n_skipped_spatial += 1
                continue

        if not isinstance(date_str, str):
            n_skipped_temporal += 1
            continue

        time_idx = _parse_month_index(
            date_str,
            config.temporal_config.start_year,
            config.temporal_config.start_month,
        )
        if time_idx is None or time_idx >= n_steps:
            n_skipped_temporal += 1
            continue

        pgid_idx = pgid - 1
        row_bins[i] = (pgid_idx, time_idx)

    # ADR-040 Invariant 1: placed + excluded = input
    assert_placement_conservation(PlacementAccounting(
        n_input=n_rows,
        n_placed=len(row_bins),
        n_skipped_spatial=n_skipped_spatial,
        n_skipped_temporal=n_skipped_temporal,
    ))

    if n_skipped_spatial > 0:
        logger.warning(
            "Skipped %d events: invalid spatial coordinates",
            n_skipped_spatial,
        )
    if n_skipped_temporal > 0:
        logger.warning(
            "Skipped %d events: outside temporal range",
            n_skipped_temporal,
        )
    if config.pgid_field:
        logger.info(
            "Placement authority '%s': %d rows used the declared cell, "
            "%d had none, %d were unusable",
            config.pgid_field,
            n_declared_cell,
            n_declared_absent,
            n_declared_invalid,
        )
        # Said out loud because ADR-003 forbids an implicit fallback for
        # decision-relevant semantics.
        #
        # ANY unusable value is reported, not a majority of them. The
        # first version warned only when fallbacks outnumbered uses,
        # which left a source with 49% corrupt declared cells silent --
        # and an upstream stage that writes one bad cell is a stage
        # that can write a million. There is no benign rate for this:
        # the allocator either decided a placeable cell or it did not.
        if n_declared_invalid:
            logger.warning(
                "Placement authority '%s' was unusable on %d of %d "
                "rows -- not an integer, or outside [1, %d]. Those "
                "rows were placed from their coordinates instead, "
                "which discards whatever the upstream stage intended "
                "for them.",
                config.pgid_field,
                n_declared_invalid,
                n_rows,
                n_cells,
            )

    # Phase 2: extract columns as numpy arrays, build row-index bins
    if not row_bins:
        logger.info("Placed 0 events into 0 non-empty bins")
        return {}, {}

    placement_cols = {
        config.lat_field, config.lon_field, config.date_field,
    }
    col_arrays: dict[str, np.ndarray] = {
        col: table[col].to_numpy(zero_copy_only=False)
        for col in table.column_names
        if col not in placement_cols
    }
    del table

    idx_lists: dict[tuple[int, int], list[int]] = defaultdict(list)
    for row_idx, bin_key in row_bins.items():
        idx_lists[bin_key].append(row_idx)
    bins = {
        k: np.array(v, dtype=np.intp)
        for k, v in idx_lists.items()
    }

    logger.info(
        "Placed %d events into %d non-empty bins",
        len(row_bins),
        len(bins),
    )
    return bins, col_arrays


def _feature_values(
    row_indices: np.ndarray,
    features: Sequence[FeatureSpec],
    strategies: Sequence[Callable[[list[dict], str], float]],
    col_arrays: dict[str, np.ndarray],
) -> list[float]:
    """The value of every feature over one bin of rows.

    For each feature: keep the rows its filter admits, then apply its
    strategy to them. One call per bin, whatever the bin is a bin of.
    """
    values: list[float] = []
    for spec, strategy_fn in zip(features, strategies, strict=True):
        if spec.filter:
            mask = np.ones(len(row_indices), dtype=bool)
            for k, v in spec.filter.items():
                mask &= col_arrays[k][row_indices] == v
            filtered = row_indices[mask]
        else:
            filtered = row_indices

        vf = spec.value_field
        if vf and vf in col_arrays:
            events = [{vf: col_arrays[vf][i]} for i in filtered]
        else:
            events = [{} for _ in range(len(filtered))]
        values.append(strategy_fn(events, vf))
    return values


#: Both codes of a row that counts toward no unit.
NO_UNIT = -1


def _unit_table(
    bins: dict[tuple[int, int], np.ndarray],
    col_arrays: dict[str, np.ndarray],
    config: CompilationConfig,
    strategies: Sequence[Callable[[list[dict], str], float]],
    time_steps: np.ndarray,
) -> pa.Table:
    """The features by (country, admin-1 unit, month) instead of by cell.

    The same placed rows the grid was filled from, and the same feature
    definitions: every bin of the grid is split by the two unit columns
    and the pieces of one unit and month are put together. A row that
    was not placed on the grid is in neither. Rows without a unit (-1)
    are kept, so the table's total equals the grid's for every month and
    feature (as far as the grid's dtype holds the values exactly; the
    config admits only counts and sums here).

    Only placed rows are looked at. With no placed row the table is
    empty and nothing below is checked.

    Raises:
        ValueError: If a unit column holds a null or is not an integer
            column, a row has one of the two codes and not the other, or
            an admin-1 code appears under two countries.
    """
    assert config.unit_fields is not None
    country_field, admin1_field = config.unit_fields
    codes: list[np.ndarray] = []
    for name in (country_field, admin1_field):
        if name not in col_arrays:
            # every row was skipped at placement, so no column was kept
            codes.append(np.empty(0, dtype=np.int64))
            continue
        column = col_arrays[name]
        if not np.issubdtype(column.dtype, np.integer):
            err_msg = (
                f"unit column {name!r} is {column.dtype}, not an integer "
                f"column without nulls; a row with no unit carries "
                f"{NO_UNIT}, never a null"
            )
            logger.error(err_msg)
            raise ValueError(err_msg)
        codes.append(column)
    countries, admin1s = codes

    pieces: dict[tuple[int, int, int], list[np.ndarray]] = defaultdict(list)
    for (_, time_idx), row_indices in bins.items():
        pairs = np.stack(
            [countries[row_indices], admin1s[row_indices]], axis=1,
        )
        for country, admin1 in np.unique(pairs, axis=0):
            mask = (pairs[:, 0] == country) & (pairs[:, 1] == admin1)
            pieces[(int(country), int(admin1), time_idx)].append(
                row_indices[mask],
            )

    country_of: dict[int, int] = {}
    for country, admin1, _ in pieces:
        if (country == NO_UNIT) != (admin1 == NO_UNIT):
            err_msg = (
                f"a row has country {country} and admin-1 unit {admin1}; "
                f"a row carries both codes or neither ({NO_UNIT}), or the "
                f"admin-1 table could not add up to the country table"
            )
            logger.error(err_msg)
            raise ValueError(err_msg)
        if country_of.setdefault(admin1, country) != country:
            err_msg = (
                f"admin-1 unit {admin1} has rows under countries "
                f"{country_of[admin1]} and {country}; the admin-1 table "
                f"could not add up to the country table"
            )
            logger.error(err_msg)
            raise ValueError(err_msg)

    keys = sorted(pieces)
    month_ids = to_views_month_id(time_steps)
    values = [
        _feature_values(
            np.concatenate(pieces[key]), config.features, strategies,
            col_arrays,
        )
        for key in keys
    ]
    columns: dict[str, pa.Array] = {
        country_field: pa.array([k[0] for k in keys], type=pa.int32()),
        admin1_field: pa.array([k[1] for k in keys], type=pa.int32()),
        "month_id": pa.array(
            [int(month_ids[k[2]]) for k in keys], type=pa.int32(),
        ),
    }
    for position, spec in enumerate(config.features):
        columns[spec.name] = pa.array(
            [float(row[position]) for row in values], type=pa.float64(),
        )
    logger.info(
        "Unit table: %d rows for %d countries and %d admin-1 units; "
        "%d of the rows are for no unit",
        len(keys),
        len({k[0] for k in keys} - {NO_UNIT}),
        len(country_of) - (NO_UNIT in country_of),
        sum(1 for k in keys if k[0] == NO_UNIT),
    )
    return pa.table(columns)


def compile_grid(config: CompilationConfig) -> Path:
    """Compile source events onto the spatiotemporal grid.

    Reads the source Parquet, places events onto the grid, aggregates
    using declared strategies, and writes npy output with coordinate
    sidecar files and provenance.

    Args:
        config: Compilation configuration.

    Returns:
        Path to the output directory containing grid.npy and sidecars.

    Raises:
        FileNotFoundError: If source_path does not exist.
        ValueError: If source Parquet lacks required columns.
    """
    # Validate source exists
    if not config.source_path.exists():
        err_msg = f"Source file not found: {config.source_path}"
        logger.error(err_msg)
        raise FileNotFoundError(err_msg)

    # Compute source digest (chunked to avoid doubling memory)
    source_digest = compute_file_digest(config.source_path)

    # Read only the columns needed for placement + aggregation
    needed_cols = _required_columns(config)
    source_schema = pq.read_schema(config.source_path)
    available_cols = set(source_schema.names)

    # What the source says shaped it, read from the same file whose digest
    # was just taken — so it cannot describe some other parquet. Absent on
    # a source no viewpoint built, such as a raw snapshot (#676).
    _declared = (source_schema.metadata or {}).get(
        VIEWPOINT_DECLARATION_KEY,
    )
    viewpoint_declaration = None
    if _declared is not None:
        try:
            viewpoint_declaration = json.loads(_declared)
        except json.JSONDecodeError as exc:
            viewpoint_declaration = exc
        if not isinstance(viewpoint_declaration, dict):
            err_msg = (
                f"{config.source_path} carries a viewpoint declaration that "
                f"is not a JSON object; it cannot be carried towards the "
                f"published store. Rebuild the viewpoint."
            )
            logger.error(err_msg)
            raise ValueError(err_msg)
    missing_cols = needed_cols - available_cols
    if missing_cols:
        err_msg = (
            f"Source Parquet missing required columns: {sorted(missing_cols)}. "
            f"Available: {sorted(available_cols)}"
        )
        logger.error(err_msg)
        raise ValueError(err_msg)
    table = pq.read_table(config.source_path, columns=sorted(needed_cols))

    # Place events into (cell, month) bins using columnar extraction.
    # Placement columns (lat, lon, date) are read as lists;
    # remaining columns are extracted as numpy arrays for aggregation.
    logger.info("Read %d events from %s", table.num_rows, config.source_path)
    bins, col_arrays = _place_events(table, config)
    del table

    # Build output array: [T, H, W, C] — canonical z-stack layout
    nrow = config.grid_config.nrow
    ncol = config.grid_config.ncol
    n_steps = config.temporal_config.n_steps
    n_features = len(config.features)
    dtype = np.dtype(config.output_dtype)

    config.output_dir.mkdir(parents=True, exist_ok=True)
    check_disk_space(
        config.output_dir,
        n_steps * nrow * ncol * n_features * dtype.itemsize,
    )

    # Allocate grid as memory-mapped file (ADR-037).
    # OS pages data in/out as needed — peak RSS stays bounded
    # regardless of feature count.
    tmp_fd, tmp_mmap_path = tempfile.mkstemp(
        prefix="_memmap_", suffix=".npy",
        dir=str(config.output_dir),
    )
    os.close(tmp_fd)

    grid_array = None
    try:
        grid_array = np.lib.format.open_memmap(
            tmp_mmap_path,
            mode="w+",
            dtype=dtype,
            shape=(n_steps, nrow, ncol, n_features),
        )
        grid_array[:] = config.fill_value

        # Resolve strategies
        strategies = [
            get_strategy(feat.strategy)
            for feat in config.features
        ]
        feature_names = [feat.name for feat in config.features]

        # Aggregate using columnar lookups with ephemeral dicts.
        # Memory bounded by max bin size (~100), not total events.
        for (pgid_idx, time_idx), row_indices in sorted(
            bins.items()
        ):
            row = pgid_idx // ncol
            col = pgid_idx % ncol
            values = _feature_values(
                row_indices, config.features, strategies, col_arrays,
            )
            for feat_idx, value in enumerate(values):
                grid_array[time_idx, row, col, feat_idx] = value

        # Generate coordinate arrays
        pgids_flat, _, _ = generate_grid(config.grid_config)
        pgids_2d = pgids_flat.reshape(nrow, ncol)
        time_steps = generate_time_steps(config.temporal_config)

        unit_table = None
        if config.unit_fields is not None:
            unit_table = _unit_table(
                bins, col_arrays, config, strategies, time_steps,
            )

        # Write output
        write_compilation_output(
            grid_array=grid_array,
            pgids_2d=pgids_2d,
            time_steps=time_steps,
            feature_names=feature_names,
            output_dir=config.output_dir,
            ledger_path=config.ledger_path,
            dataset_id=DATASET_ID,
            source_path=config.source_path,
            source_digest=source_digest,
            viewpoint=viewpoint_declaration,
            placement={
                "pgid_field": config.pgid_field,
                "date_field": config.date_field,
            },
            unit_table=unit_table,
        )

        logger.info(
            "Compiled grid: shape=%s, features=%s, output=%s",
            grid_array.shape,
            feature_names,
            config.output_dir,
        )
    finally:
        if grid_array is not None:
            del grid_array
        if os.path.exists(tmp_mmap_path):
            os.unlink(tmp_mmap_path)

    return config.output_dir
