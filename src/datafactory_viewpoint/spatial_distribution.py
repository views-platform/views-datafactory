"""Spatial distribution strategy registry for viewpoint building.

Each strategy is a function: (dict, SpatialWeightMap) -> list[dict].
Given a single event and a precomputed weight map, the strategy
returns one or more rows depending on whether the event has low
spatial precision (where_prec >= 4).

Adding a new strategy means adding a function here with the
@_registry.decorator — no changes to the builder (OCP).

Mirrors temporal_distribution.py for the spatial dimension.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from typing import TypeVar

from datafactory_provenance.registry import Registry
from datafactory_viewpoint.apportionment import apportion
from datafactory_viewpoint.event_units import NO_UNIT, UNIT_COLUMNS
from datafactory_viewpoint.spatial_weights import SpatialWeightMap

logger = logging.getLogger(__name__)

K = TypeVar("K")

_registry: Registry[
    Callable[[dict, SpatialWeightMap], list[dict]]
] = Registry("spatial distribution strategy")

__all__ = [
    "get_spatial_distribution",
    "proportional",
    "passthrough",
]

_SPATIAL_THRESHOLD: int = 4
_COUNTRY_LEVEL: int = 6


def get_spatial_distribution(
    name: str,
) -> Callable[[dict, SpatialWeightMap], list[dict]]:
    """Look up a spatial distribution strategy by name.

    Raises:
        KeyError: If the strategy name is not registered.
    """
    return _registry.get(name)


def _distribute_value(
    value: int,
    weights: Mapping[K, float],
) -> dict[K, int]:
    """Distribute an integer value across shares by weight.

    Delegates to the shared largest-remainder rounder so that
    conservation (ADR-040 Invariant 1) is proved in one place for every
    allocation strategy. See ``datafactory_viewpoint.apportionment``.

    **Behaviour change 2026-11-05.** This previously floored every share
    and then handed the integer remainder to the *highest-weighted*
    cell. That conserves but is not bounded: for ``value=10`` over
    weights ``(0.5, 0.25, 0.25)`` it returned ``(6, 2, 2)`` although the
    first cell's ideal share is exactly ``5.0``. It also sent the
    remainder to the already-largest cell every time, which is the
    concentration bias ADR-049 lists among its own negative
    consequences. Largest remainder returns ``(5, 3, 2)`` and cannot
    exceed any cell's ceiling.

    The change cannot affect ``production_parity``: that profile selects
    the ``passthrough`` strategy, which never reaches this function.
    """
    return apportion(value, weights)


def _shares_of_the_events_unit(
    event: dict,
    weight_map: SpatialWeightMap,
) -> tuple[dict[tuple[int, int], float] | None, int | None]:
    """Where an imprecise event's deaths go: {(cell, admin-1 unit): share}.

    The event's own unit decides: the GAUL country (``where_prec`` 6 and
    above) or admin-1 unit (4-5) its coordinates lie in, read from the
    two unit columns the builder attached (ADR-058). It is not the unit
    that labels the event's cell: a cell has one label and a border cell
    lies in two countries.

    The shares follow the precisely located deaths of that unit: the
    cells they fell in. Each cell gets one share. A share of a country
    counts toward the admin-1 unit of that country with the most located
    deaths in the cell. A unit with no precisely located death is spread
    evenly over the cells labelled with it, each share counting toward
    the admin-1 unit that labels its cell.

    Returns (shares, unit code), or (None, None) when the event is not
    to be spread: it has no cell, lies in no unit, or its unit has
    neither precisely located deaths nor a labelled cell.

    Raises:
        KeyError: If the event does not carry the unit columns.
        ValueError: If a cell of the fallback has no admin-1 label.
    """
    pgid = event.get("priogrid_gid")
    if pgid is None or pgid == 0:
        logger.warning(
            "Event %s has no priogrid_gid, passing through",
            event.get("id"),
        )
        return None, None

    country_level = event.get("where_prec", 1) >= _COUNTRY_LEVEL
    column = UNIT_COLUMNS[0] if country_level else UNIT_COLUMNS[1]
    if column not in event:
        msg = (
            f"Event {event.get('id')} has no {column}. Spatial distribution "
            f"needs each event's own GAUL unit; build the viewpoint with an "
            f"event-units table (ViewpointConfig.event_units_path)."
        )
        logger.error(msg)
        raise KeyError(msg)
    unit = event[column]
    if unit is None or unit == NO_UNIT:
        logger.warning(
            "Event %s lies in no GAUL unit, passing through",
            event.get("id"),
        )
        return None, None

    if country_level:
        from_events = weight_map.country_weights.get(unit)
        if from_events:
            admin1_of = weight_map.country_cell_admin1[unit]
            return {
                (cell, admin1_of[cell]): share
                for cell, share in from_events.items()
            }, unit
        cells = weight_map.country_all_cells.get(unit)
        if not cells:
            return None, None
        shares: dict[tuple[int, int], float] = {}
        for cell in cells:
            admin1 = weight_map.pgid_to_gaul1.get(cell)
            if admin1 is None:
                msg = (
                    f"Event {event.get('id')}: cell {cell} is labelled with "
                    f"country {unit} and has no admin-1 label, so a share "
                    f"landing there would count toward no admin-1 unit. "
                    f"The two cell crosswalks disagree."
                )
                logger.error(msg)
                raise ValueError(msg)
            shares[(cell, admin1)] = 1.0 / len(cells)
        return shares, unit

    by_cell = weight_map.admin1_weights.get(unit)
    if not by_cell:
        cells = weight_map.admin1_all_cells.get(unit)
        if not cells:
            return None, None
        by_cell = {cell: 1.0 / len(cells) for cell in cells}
    return {(cell, unit): share for cell, share in by_cell.items()}, unit


@_registry.decorator("proportional")
def proportional(
    event: dict,
    weight_map: SpatialWeightMap,
) -> list[dict]:
    """Spread an imprecise event like its own unit's located deaths.

    For events with where_prec >= 4: the event's own unit (admin-1 for
    4/5, country for 6+) decides, and best/low/high are distributed in
    the proportions of ``_shares_of_the_events_unit``. Conserves totals
    exactly via the shared largest-remainder rounder.

    Every share keeps the event's country. A share of a country-level
    event takes the admin-1 unit it counts toward, which lies in that
    country; a share of an admin-1 event keeps the event's own. A cell
    receives at most one share of an event, so the event counts once in
    each cell and month it reaches.

    For where_prec <= 3, or when the event is not to be spread: returns
    the event unchanged, in its own cell with its own codes.
    """
    where_prec = event.get("where_prec", 1)
    if where_prec < _SPATIAL_THRESHOLD:
        return [event]

    shares, unit = _shares_of_the_events_unit(event, weight_map)
    if shares is None:
        return [event]

    best = int(event.get("best") or 0)
    low = int(event.get("low") or 0)
    high = int(event.get("high") or 0)

    best_alloc = _distribute_value(best, shares)
    low_alloc = _distribute_value(low, shares)
    high_alloc = _distribute_value(high, shares)

    original_pgid = event.get("priogrid_gid")
    n_shares = len(shares)

    rows: list[dict] = []
    for key in sorted(shares):
        cell, admin1 = key
        rows.append({
            **event,
            "priogrid_gid": cell,
            UNIT_COLUMNS[1]: admin1,
            "best": best_alloc[key],
            "low": low_alloc[key],
            "high": high_alloc[key],
            "_spatial_distributed": True,
            "_spatial_source_pgid": original_pgid,
            "_spatial_polygon_code": unit,
            "_spatial_n_cells": n_shares,
        })

    return rows


@_registry.decorator("passthrough")
def passthrough(
    event: dict,
    weight_map: SpatialWeightMap,  # noqa: ARG001
) -> list[dict]:
    """Return event unchanged regardless of where_prec.

    Legacy / production-parity behavior: no spatial distribution.
    """
    return [event]
