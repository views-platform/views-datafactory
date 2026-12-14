"""Each event row's own GAUL country and admin-1 unit (ADR-058).

A recorded event belongs to the unit its coordinates lie in, not to the
unit that labels the grid cell it falls in. ``generate_event_units.py``
computes, for every distinct coordinate of an event store, the country and
admin-1 codes of the polygon containing it. This module reads that table
and writes the two codes on every row of a viewpoint.

No boundary file is read here. The table is looked up by exactly the
coordinate values the store holds (floats for UCDP, strings for ACLED).
"""

from __future__ import annotations

import logging
import math
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

logger = logging.getLogger(__name__)

__all__ = [
    "NO_UNIT",
    "UNIT_COLUMNS",
    "attach_event_units",
    "load_event_units",
]

#: The two columns every event row carries: the country and the admin-1
#: unit of the event's own coordinates. Every row an event is split or
#: spread into carries the event's own two codes, with one exception made
#: by the spatial strategy: a share of a spread country-level event keeps
#: the event's country and takes the admin-1 unit of that country with the
#: most precisely located deaths in the cell it lands in, which is the
#: unit the share counts toward.
UNIT_COLUMNS: tuple[str, str] = ("unit_gaul0_code", "unit_gaul1_code")

#: The code of a row without a unit: no coordinate, or a coordinate that
#: lies in no unit and within reach of none.
NO_UNIT: int = -1

Coordinate = tuple[object, object]
Unit = tuple[int, int]


def load_event_units(path: Path) -> dict[Coordinate, Unit]:
    """Read the coordinate -> (country, admin-1) table.

    Raises:
        FileNotFoundError: If the table does not exist.
        ValueError: If a coordinate has two different units, or a code
            is missing.
    """
    if not path.exists():
        msg = (
            f"Event-units table not found: {path}. Run "
            f"scripts/generate_event_units.py on the consolidated store "
            f"first."
        )
        logger.error(msg)
        raise FileNotFoundError(msg)
    table = pq.read_table(
        path, columns=["latitude", "longitude", *UNIT_COLUMNS],
    )
    keys = list(zip(
        table.column("latitude").to_pylist(),
        table.column("longitude").to_pylist(),
        strict=True,
    ))
    codes = list(zip(
        table.column(UNIT_COLUMNS[0]).to_pylist(),
        table.column(UNIT_COLUMNS[1]).to_pylist(),
        strict=True,
    ))
    if any(g0 is None or g1 is None for g0, g1 in codes):
        msg = f"Event-units table {path} has a row without a code"
        logger.error(msg)
        raise ValueError(msg)
    units: dict[Coordinate, Unit] = {}
    for key, unit in zip(keys, codes, strict=True):
        # 0.0 and -0.0 are two rows of the table and one key here; that is
        # one place, and harmless when both rows name the same unit.
        if units.setdefault(key, unit) != unit:
            msg = (
                f"Event-units table {path} gives the coordinate {key} two "
                f"different units; a lookup could not tell which is meant"
            )
            logger.error(msg)
            raise ValueError(msg)
    return units


def _is_missing(value: object) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def attach_event_units(
    table: pa.Table, units: dict[Coordinate, Unit],
) -> tuple[pa.Table, int]:
    """Append ``UNIT_COLUMNS`` to ``table``, looked up by coordinate.

    A row without a coordinate gets ``NO_UNIT`` for both codes and is not
    looked up. A row whose coordinate is not in ``units`` stops the build:
    the table was made from another store, and guessing would put the
    event in no country without saying so.

    Returns:
        The table with the two int32 columns, and the number of rows
        without a unit.

    Raises:
        ValueError: If a coordinate is not in ``units``, or the table
            already has one of the columns.
    """
    present = [c for c in UNIT_COLUMNS if c in table.column_names]
    if present:
        msg = f"The table already has {present}; refusing to overwrite them"
        logger.error(msg)
        raise ValueError(msg)

    latitudes = table.column("latitude").to_pylist()
    longitudes = table.column("longitude").to_pylist()
    gaul0: list[int] = []
    gaul1: list[int] = []
    not_found: list[Coordinate] = []
    for key in zip(latitudes, longitudes, strict=True):
        if _is_missing(key[0]) or _is_missing(key[1]):
            unit = (NO_UNIT, NO_UNIT)
        else:
            found = units.get(key)
            if found is None:
                not_found.append(key)
                continue
            unit = found
        gaul0.append(unit[0])
        gaul1.append(unit[1])

    if not_found:
        distinct = sorted(set(not_found), key=repr)
        msg = (
            f"{len(not_found)} rows ({len(distinct)} distinct coordinates) "
            f"are not in the event-units table, for example "
            f"{distinct[:3]}. The table was made from another store; run "
            f"scripts/generate_event_units.py on this one."
        )
        logger.error(msg)
        raise ValueError(msg)

    n_without_unit = sum(1 for code in gaul0 if code == NO_UNIT)
    table = table.append_column(
        UNIT_COLUMNS[0], pa.array(gaul0, type=pa.int32()),
    ).append_column(
        UNIT_COLUMNS[1], pa.array(gaul1, type=pa.int32()),
    )
    return table, n_without_unit
