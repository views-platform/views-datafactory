"""Sum grid features over administrative units, for the served reference tables.

The served country-month table, and the admin tables that follow it (epic
#720), are totals of the store's extensive features per unit and month. This
is the producer's copy of that aggregation. It is kept apart from
``grid_to_country_month`` in ``datafactory_adapters`` on purpose: that one is
the frozen consumer package, which ADR-054 §5 deletes once no consumer imports
it, and it changes for a different reason (what installed readers get) than
this one does (what the reference set serves).

It differs from the consumer function in four ways, each needed by a table
that function cannot produce safely:

- Any integer code column can be the unit (``gaul0_code``, ``gaul1_code``),
  and the output key is named by the caller.
- Every code other than -1 is a unit, including 0 and negative codes. The
  consumer function drops every code ``<= 0``, which would silently lose the
  Azores' negative admin codes (ADR-043).
- A cell inside the declared cells must have a unit. The consumer function
  drops a cell coded -1 with a warning; here it is refused, because every
  table's cell set is declared (ADR-057) and a declared cell with no unit
  means the declaration is wrong. So every value inside the cells lands in
  exactly one row, and conservation (ADR-040, Invariant 1) holds by
  construction rather than by a check that could never fire.
- Months are the store's own ``month_id`` values, passed in. Nothing is
  derived from dates, so no epoch can be wrong (#588).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING, NoReturn

import numpy as np

if TYPE_CHECKING:
    import pandas as pd

logger = logging.getLogger(__name__)

#: The code a cell carries when no administrative unit covers it (ADR-025).
NO_UNIT_CODE = -1


def sum_by_unit(
    values: np.ndarray,
    unit_codes: np.ndarray,
    pgids: np.ndarray,
    month_ids: Sequence[int] | np.ndarray,
    features: Sequence[str],
    feature_agg_types: Mapping[str, str],
    cells: AbstractSet[int],
    key: str,
    unit_feature: str,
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
        unit_feature: the store variable ``unit_codes`` was read from,
            named in error messages.

    Returns:
        One row per ``(month_id, key)``, sorted, with one column per feature.
        Every month has rows, and every value inside ``cells`` is in exactly
        one of them.

    Raises:
        ValueError: The shapes or lengths disagree; no features, no cells, or
            a repeated feature name; a declared cell that is not in
            ``pgids``; a feature not declared extensive (a sum of an index or
            a static value means nothing); or, inside ``cells``, a feature
            value is missing, or a unit code is missing, is not a whole
            number, or is the no-unit code.
    """
    import pandas as pd

    n_t, n_h, n_w, n_f = values.shape
    if unit_codes.shape != (n_t, n_h, n_w) or pgids.shape != (n_h, n_w):
        _refuse(
            f"values {values.shape}, unit_codes {unit_codes.shape} and "
            f"pgids {pgids.shape} do not describe the same grid"
        )
    if len(month_ids) != n_t or len(features) != n_f:
        _refuse(
            f"{len(month_ids)} month ids and {len(features)} feature names "
            f"for a grid of {n_t} months and {n_f} features"
        )
    if not features or len(set(features)) != len(features):
        _refuse(f"features must be non-empty and unique, got {list(features)}")
    if not cells:
        _refuse("no cells were declared, so the table would have no rows")
    not_summable = [f for f in features if feature_agg_types.get(f) != "extensive"]
    if not_summable:
        _refuse(
            f"only extensive features can be summed over a unit (ADR-048); "
            f"these are not declared extensive: {not_summable}"
        )

    declared = np.fromiter(cells, dtype=np.int64)
    absent = np.setdiff1d(declared, pgids.ravel())
    if absent.size:
        _refuse(
            f"{absent.size} declared cell(s) are not in the grid "
            f"(first: {absent[:3].tolist()}); a declared cell that cannot be "
            f"placed means the declaration is wrong (ADR-057)"
        )
    in_cells = np.isin(pgids.ravel(), declared)
    flat = values.reshape(n_t, n_h * n_w, n_f)[:, in_cells, :].reshape(-1, n_f)
    codes = unit_codes.reshape(n_t, n_h * n_w)[:, in_cells].ravel()

    gaps = [f for i, f in enumerate(features) if np.isnan(flat[:, i]).any()]
    if gaps:
        # A count with a gap is a pipeline bug, not missing data: summing it
        # would publish a total that silently treats the gap as zero.
        _refuse(
            f"extensive feature(s) {gaps} have NaN inside the declared cells; "
            f"a count with a gap cannot be totalled"
        )
    not_whole = ~np.isfinite(codes) | (codes != np.round(codes))
    if not_whole.any():
        _refuse(
            f"{int(not_whole.sum())} cell-month(s) inside the declared cells "
            f"have a {unit_feature} that is missing or not a whole number "
            f"(first: {codes[not_whole][:3].tolist()})"
        )
    no_unit = codes == NO_UNIT_CODE
    if no_unit.any():
        _refuse(
            f"{int(no_unit.sum())} cell-month(s) inside the declared cells have "
            f"{unit_feature} {NO_UNIT_CODE} (no unit); a declared cell set for a "
            f"unit table must hold only cells with a unit (ADR-057)"
        )

    frame = pd.DataFrame(flat, columns=list(features))
    frame["month_id"] = np.repeat(
        np.asarray(month_ids, dtype=np.int64), int(in_cells.sum()),
    )
    frame[key] = codes.astype(np.int64)
    return frame.groupby(["month_id", key], sort=True).sum()


def _refuse(message: str) -> NoReturn:
    """Log, then raise: every error path logs first (ADR-008)."""
    logger.error(message)
    raise ValueError(message)
