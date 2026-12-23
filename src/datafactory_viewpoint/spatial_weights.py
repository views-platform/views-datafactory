"""Spatial weight map for proportional distribution of imprecise events.

An imprecise event is spread like the precisely located deaths of its own
unit (ADR-058). The weights are therefore taken from events, by each
event's own GAUL unit: the cells the unit's precisely located deaths fall
in. For a country, each of those cells also has one admin-1 unit: the
unit of that country with the most located deaths there, which a share
landing in the cell counts toward. The labels of the cells take no part
in that. They are read only for the fallback, a unit with no precisely
located death at all, which is spread evenly over the cells labelled
with it.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from datafactory_viewpoint.event_units import NO_UNIT, UNIT_COLUMNS

logger = logging.getLogger(__name__)

K = TypeVar("K")

__all__ = ["SpatialWeightMap", "build_spatial_weight_map"]

_WELL_LOCATED_MAX: int = 3


@dataclass(frozen=True)
class SpatialWeightMap:
    """Where the precisely located deaths of each GAUL unit lie.

    Shares sum to 1.0 per unit. Used by spatial distribution strategies
    to allocate imprecise-event deaths.

    Attributes:
        admin1_weights: gaul1_code -> {pgid: share}, from the precisely
            located deaths of events whose own admin-1 unit it is. Only
            units with such deaths.
        country_weights: gaul0_code -> {pgid: share}, from the precisely
            located deaths of events whose own country it is. Only
            countries with such deaths.
        country_cell_admin1: gaul0_code -> {pgid: gaul1_code}, for every
            cell of ``country_weights``: the admin-1 unit of that country
            with the most located deaths in the cell (the lower code on
            a tie). A share of a country-level event landing in the cell
            counts toward it.
        pgid_to_gaul1: pgid -> the admin-1 unit labelling the cell.
        pgid_to_gaul0: pgid -> the country labelling the cell.
        admin1_all_cells: gaul1_code -> the cells labelled with it, for
            the uniform fallback.
        country_all_cells: gaul0_code -> the cells labelled with it, for
            the uniform fallback.
    """

    admin1_weights: dict[int, dict[int, float]] = field(
        default_factory=dict,
    )
    country_weights: dict[int, dict[int, float]] = field(
        default_factory=dict,
    )
    country_cell_admin1: dict[int, dict[int, int]] = field(
        default_factory=dict,
    )
    pgid_to_gaul1: dict[int, int] = field(default_factory=dict)
    pgid_to_gaul0: dict[int, int] = field(default_factory=dict)
    admin1_all_cells: dict[int, list[int]] = field(
        default_factory=dict,
    )
    country_all_cells: dict[int, list[int]] = field(
        default_factory=dict,
    )


def _load_gaul_crosswalk(path: Path) -> dict[int, int]:
    """Load a GAUL crosswalk parquet (gid, value) -> {pgid: gaul_code}.

    Filters out cells with value == -1 (unassigned / water).
    """
    if not path.exists():
        err_msg = f"GAUL crosswalk not found: {path}"
        logger.error(err_msg)
        raise FileNotFoundError(err_msg)

    table = pq.read_table(path)
    gids = table.column("gid").to_pylist()
    values = table.column("value").to_pylist()

    mapping: dict[int, int] = {}
    for gid, val in zip(gids, values, strict=True):
        if val is None or val == -1:
            continue
        mapping[int(gid)] = int(val)

    return mapping


def _build_all_cells(
    pgid_to_gaul: dict[int, int],
) -> dict[int, list[int]]:
    """Invert pgid->gaul_code to gaul_code->[pgids]."""
    result: dict[int, list[int]] = {}
    for pgid, gaul_code in pgid_to_gaul.items():
        if gaul_code not in result:
            result[gaul_code] = []
        result[gaul_code].append(pgid)
    for cells in result.values():
        cells.sort()
    return result


def _shares(deaths: dict[int, dict[K, float]]) -> dict[int, dict[K, float]]:
    """Each unit's deaths as shares of its total; units with none dropped."""
    shares: dict[int, dict[K, float]] = {}
    for unit, by_key in deaths.items():
        total = sum(by_key.values())
        if total > 0:
            shares[unit] = {key: n / total for key, n in by_key.items()}
    return shares


def build_spatial_weight_map(
    table: pa.Table,
    gaul1_path: Path,
    gaul0_path: Path,
) -> SpatialWeightMap:
    """Build a spatial weight map from the consolidated event table.

    Scans well-located events (where_prec <= 3) and adds up their deaths
    by the event's own unit and the cell it fell in. The cell crosswalks
    are read for the uniform fallback only.

    Args:
        table: One row per event: the rows that won survivorship, which
            are the rows the viewpoint will emit (#863, #688). It carries
            ``unit_gaul0_code`` and ``unit_gaul1_code``.
        gaul1_path: Path to gaul1_code.parquet (pgid -> admin-1 label).
        gaul0_path: Path to gaul0_code.parquet (pgid -> country label).

    Returns:
        SpatialWeightMap with precomputed weights.

    Raises:
        FileNotFoundError: If a GAUL crosswalk parquet is missing.
        ValueError: If the table does not carry the unit columns.
    """
    missing = [c for c in UNIT_COLUMNS if c not in table.column_names]
    if missing:
        msg = (
            f"The event table has no {missing}. The weights are taken from "
            f"each event's own GAUL unit; attach the event-units table "
            f"first (datafactory_viewpoint.event_units)."
        )
        logger.error(msg)
        raise ValueError(msg)

    pgid_to_gaul1 = _load_gaul_crosswalk(gaul1_path)
    pgid_to_gaul0 = _load_gaul_crosswalk(gaul0_path)

    admin1_all_cells = _build_all_cells(pgid_to_gaul1)
    country_all_cells = _build_all_cells(pgid_to_gaul0)

    logger.info(
        "GAUL crosswalks: %d admin-1 cells, %d country cells",
        len(pgid_to_gaul1),
        len(pgid_to_gaul0),
    )

    well_located_mask = pc.less_equal(
        table.column("where_prec"),
        pa.scalar(_WELL_LOCATED_MAX, type=pa.int64()),
    )
    well_located = table.filter(well_located_mask)

    admin1_deaths: dict[int, dict[int, float]] = {}
    country_deaths: dict[int, dict[tuple[int, int], float]] = {}
    for pgid, best, gaul0, gaul1 in zip(
        well_located.column("priogrid_gid").to_pylist(),
        well_located.column("best").to_pylist(),
        well_located.column(UNIT_COLUMNS[0]).to_pylist(),
        well_located.column(UNIT_COLUMNS[1]).to_pylist(),
        strict=True,
    ):
        if pgid is None or gaul0 is None or gaul1 is None:
            continue
        if gaul0 == NO_UNIT or gaul1 == NO_UNIT:
            continue
        cell = int(pgid)
        deaths = float(best or 0)
        by_cell = admin1_deaths.setdefault(gaul1, {})
        by_cell[cell] = by_cell.get(cell, 0.0) + deaths
        by_pair = country_deaths.setdefault(gaul0, {})
        by_pair[(cell, gaul1)] = by_pair.get((cell, gaul1), 0.0) + deaths

    admin1_weights = _shares(admin1_deaths)
    country_by_cell: dict[int, dict[int, float]] = {}
    country_cell_admin1: dict[int, dict[int, int]] = {}
    for gaul0, by_pair in country_deaths.items():
        by_cell = country_by_cell.setdefault(gaul0, {})
        largest: dict[int, tuple[float, int]] = {}
        for (cell, gaul1), deaths in by_pair.items():
            by_cell[cell] = by_cell.get(cell, 0.0) + deaths
            # most deaths first, then the lower code
            candidate = (-deaths, gaul1)
            if cell not in largest or candidate < largest[cell]:
                largest[cell] = candidate
        country_cell_admin1[gaul0] = {
            cell: gaul1 for cell, (_, gaul1) in largest.items()
        }
    country_weights = _shares(country_by_cell)
    country_cell_admin1 = {
        gaul0: country_cell_admin1[gaul0] for gaul0 in country_weights
    }

    logger.info(
        "Spatial weight map: %d admin-1 units with weights, "
        "%d countries with weights, from %d well-located events",
        len(admin1_weights),
        len(country_weights),
        len(well_located),
    )

    return SpatialWeightMap(
        admin1_weights=admin1_weights,
        country_weights=country_weights,
        country_cell_admin1=country_cell_admin1,
        pgid_to_gaul1=pgid_to_gaul1,
        pgid_to_gaul0=pgid_to_gaul0,
        admin1_all_cells=admin1_all_cells,
        country_all_cells=country_all_cells,
    )
