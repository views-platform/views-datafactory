"""Sum grid features over administrative units, for the served reference tables.

The served country-month table, and the admin tables that follow it (epic
#720), are totals of the store's extensive features per unit and month. This
is the producer's copy of that aggregation. It is kept apart from
``grid_to_country_month`` in ``datafactory_adapters`` on purpose: that one is
the frozen consumer package, which ADR-054 §5 deletes once no consumer imports
it, and it changes for a different reason (what installed readers get) than
this one does (what the reference set serves).

It differs from the consumer function in three ways, each needed by a table
that function cannot produce:

- Any integer code column can be the unit (``gaul0_code``, ``gaul1_code``),
  and the output key is named by the caller.
- Only the no-unit code, −1, is dropped. The consumer function drops every
  code ``<= 0``, which would silently lose the Azores' negative admin codes
  (ADR-043).
- Months are the store's own ``month_id`` values, passed in. Nothing is
  derived from dates, so no epoch can be wrong (#588).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet

import numpy as np
import pandas as pd

#: The code a cell carries when no administrative unit covers it (ADR-025).
NO_UNIT_CODE = -1

#: The tolerance ADR-040's conservation check uses for float32 grids.
_RTOL = 1e-6
_ATOL = 1e-4


def sum_by_unit(
    values: np.ndarray,
    unit_codes: np.ndarray,
    pgids: np.ndarray,
    month_ids: Sequence[int] | np.ndarray,
    features: Sequence[str],
    feature_agg_types: Mapping[str, str],
    cells: AbstractSet[int],
    key: str,
) -> pd.DataFrame:
    """Total each feature per unit and month, over the given cells.

    Args:
        values: ``[T, H, W, F]`` feature values, one slice per feature in
            ``features``.
        unit_codes: ``[T, H, W]`` unit code of each cell-month.
        pgids: ``[H, W]`` PRIO-GRID id of each cell.
        month_ids: ``T`` VIEWS month ids, the store's own coordinate.
        features: names of the ``F`` features.
        feature_agg_types: the declared aggregation type of every feature
            (ADR-048).
        cells: the cells to add up, from the table's declared region
            (ADR-057).
        key: the name of the unit column in the result.

    Returns:
        One row per ``(month_id, key)``, sorted, with one column per feature.
        A cell-month whose unit is −1 is in no row.

    Raises:
        ValueError: The shapes disagree, a feature is not declared extensive
            (a sum of an index or a static value means nothing), or a unit
            code or a feature value inside ``cells`` is missing.
        RuntimeError: The totals do not add back up to the grid (ADR-040,
            Invariant 1).
    """
    n_t, n_h, n_w, n_f = values.shape
    if unit_codes.shape != (n_t, n_h, n_w) or pgids.shape != (n_h, n_w):
        raise ValueError(
            f"values {values.shape}, unit_codes {unit_codes.shape} and "
            f"pgids {pgids.shape} do not describe the same grid"
        )
    if len(month_ids) != n_t or len(features) != n_f:
        raise ValueError(
            f"{len(month_ids)} month ids and {len(features)} feature names "
            f"for a grid of {n_t} months and {n_f} features"
        )
    not_summable = [f for f in features if feature_agg_types.get(f) != "extensive"]
    if not_summable:
        raise ValueError(
            f"only extensive features can be summed over a unit (ADR-048); "
            f"these are not declared extensive: {not_summable}"
        )

    in_cells = np.isin(pgids.ravel(), np.fromiter(cells, dtype=np.int64))
    flat = values.reshape(n_t, n_h * n_w, n_f)[:, in_cells, :].reshape(-1, n_f)
    codes_raw = unit_codes.reshape(n_t, n_h * n_w)[:, in_cells].ravel()
    if np.isnan(codes_raw).any():
        raise ValueError(
            f"{int(np.isnan(codes_raw).sum())} cell-month(s) inside the declared "
            f"cells have no {key} code at all; −1, not a gap, marks no unit"
        )
    gaps = [f for i, f in enumerate(features) if np.isnan(flat[:, i]).any()]
    if gaps:
        # A count with a gap is a pipeline bug, not missing data: summing it
        # would publish a total that silently treats the gap as zero.
        raise ValueError(
            f"extensive feature(s) {gaps} have NaN inside the declared cells; "
            f"a count with a gap cannot be totalled"
        )
    codes = codes_raw.astype(np.int64)
    months = np.repeat(np.asarray(month_ids, dtype=np.int64), int(in_cells.sum()))

    has_unit = codes != NO_UNIT_CODE
    frame = pd.DataFrame(flat[has_unit], columns=list(features))
    frame["month_id"] = months[has_unit]
    frame[key] = codes[has_unit]
    table = frame.groupby(["month_id", key], sort=True).sum()

    _assert_conserved(flat, has_unit, table, features)
    return table


def _assert_conserved(
    flat: np.ndarray,
    has_unit: np.ndarray,
    table: pd.DataFrame,
    features: Sequence[str],
) -> None:
    """The unit totals plus the cells with no unit equal the grid's total."""
    for i, feature in enumerate(features):
        grid_total = float(np.nansum(flat[:, i], dtype=np.float64))
        no_unit = float(np.nansum(flat[~has_unit, i], dtype=np.float64))
        served = float(table[feature].to_numpy(dtype=np.float64).sum())
        if not np.isclose(grid_total, served + no_unit, rtol=_RTOL, atol=_ATOL):
            raise RuntimeError(
                f"{feature}: unit totals {served} plus no-unit cells {no_unit} "
                f"do not equal the grid total {grid_total} (ADR-040)"
            )
