"""Country totals of event features, read from the served country table.

ADR-058: an event belongs to the country its own coordinates lie in. A grid
cell on a border lies in two countries and carries one label, so adding up
cells by ``gaul0_code`` gives a border country its neighbour's events. The
producer publishes the right totals beside the store, in
``reference/country_month.csv``, with ``reference/index.json`` naming the
store they were made with and the columns counted from events. This module
fetches them for the ``country_month`` output of ``load_dataset``.

One responsibility: find the reference set that belongs to a store, check
that it does, and hand back the event columns as arrays.
"""

from __future__ import annotations

import io
import json
import logging
import warnings
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import numpy as np

if TYPE_CHECKING:
    import pandas as pd

from datafactory_query.backends_zarr import (
    _is_remote,
    _resolve_storage_options,
    _safe_url,
    _use_zarr_loader,
)

logger = logging.getLogger(__name__)

REFERENCE_DIR_NAME = "reference"
INDEX_FILE = "index.json"
COUNTRY_TABLE = "country_month.csv"
#: The first contract version whose country table counts events by their
#: own country. An older store's table holds sums over cells, as its grid
#: does, so there is nothing better to fetch for it.
FIRST_WITH_EVENT_COUNTS = (1, 2, 0)
#: The served table's month ids are VIEWS month ids: month 1 is January 1980.
VIEWS_EPOCH_YEAR = 1980
_IDENTITY = ("contract_version", "build_commit")


class ServedCounts(NamedTuple):
    """The served country table's event columns."""

    #: VIEWS month id of each row.
    month_ids: np.ndarray
    #: GAUL country code of each row.
    country_ids: np.ndarray
    #: One array per event column, a value per row.
    columns: dict[str, np.ndarray]
    #: Where they were read from, for messages.
    location: str


def reference_location(
    data_dir: Path | str, reference_dir: Path | str | None,
) -> str:
    """Where the reference set of a store is: given, or beside the store.

    The producer serves ``reference/`` next to ``grid.zarr``, so the default
    is the store's sibling of that name.
    """
    if reference_dir is not None:
        return str(reference_dir).rstrip("/")
    store = str(data_dir).rstrip("/")
    return store.rsplit("/", 1)[0] + "/" + REFERENCE_DIR_NAME if "/" in store else (
        REFERENCE_DIR_NAME
    )


def _read(location: str, name: str, storage_options: dict | None) -> bytes:
    """One file of a store or reference set, local or remote."""
    target = f"{location}/{name}"
    if not _is_remote(location):
        return Path(target).read_bytes()
    import fsspec

    options = storage_options
    if options is None:
        options = _resolve_storage_options(target) or {}
    with fsspec.open(target, "rb", **options) as handle:
        return handle.read()  # type: ignore[no-any-return]


def _version(text: object) -> tuple[int, ...] | None:
    try:
        return tuple(int(part) for part in str(text).split("."))
    except ValueError:
        return None


def store_identity(
    data_dir: Path | str, storage_options: dict | None,
) -> dict[str, str] | None:
    """The store's ``contract_version`` and ``build_commit``, or None.

    None for a store that does not publish both: a directory of npy files,
    or a zarr store older than the contract version.
    """
    if not _use_zarr_loader(data_dir):
        return None
    try:
        attrs = json.loads(_read(
            str(data_dir).rstrip("/"), ".zmetadata", storage_options,
        ))["metadata"][".zattrs"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if any(attrs.get(k) is None for k in _IDENTITY):
        return None
    return {k: str(attrs[k]) for k in _IDENTITY}


def served_event_counts(
    data_dir: Path | str,
    reference_dir: Path | str | None = None,
    storage_options: dict | None = None,
) -> ServedCounts | None:
    """The event columns of the country table that belongs to this store.

    Returns:
        The columns, or None for a store from before the table counted
        events (its contract version is older than 1.2.0, or it publishes
        none). The caller then has only sums over cells, and is warned.

    Raises:
        FileNotFoundError: The store's reference set cannot be read.
        ValueError: The reference set was made with another store, or
            does not say which columns count events.
    """
    identity = store_identity(data_dir, storage_options)
    version = _version(identity["contract_version"]) if identity else None
    if version is None or version < FIRST_WITH_EVENT_COUNTS:
        warnings.warn(
            "This store is from before contract_version 1.2.0, or publishes "
            "no contract_version. Its country totals of event features "
            "(UCDP, ACLED) are sums over grid cells by each cell's country "
            "label, which gives a border country its neighbour's events "
            "(ADR-058). A store from 1.2.0 on gives totals counted from the "
            "events.",
            stacklevel=3,
        )
        return None
    assert identity is not None
    location = reference_location(data_dir, reference_dir)
    shown = _safe_url(location) if _is_remote(location) else location
    try:
        index = json.loads(_read(location, INDEX_FILE, storage_options))
        table_bytes = _read(location, COUNTRY_TABLE, storage_options)
    except Exception as exc:
        msg = (
            f"Cannot read the reference set of this store at {shown} "
            f"({type(exc).__name__}). Country totals of event features are "
            f"read from its {COUNTRY_TABLE}, because adding up grid cells by "
            f"their country label is wrong at borders (ADR-058). If the "
            f"reference set is elsewhere, pass reference_dir."
        )
        raise FileNotFoundError(msg) from exc
    theirs = {k: str(index.get(k)) for k in _IDENTITY}
    if theirs != identity:
        msg = (
            f"The reference set at {shown} was made with another store "
            f"({theirs}) than the one being read ({identity}); its country "
            f"totals do not belong to this grid."
        )
        raise ValueError(msg)
    event_columns = (index.get("event_columns") or {}).get("columns")
    if not isinstance(event_columns, list):
        msg = (
            f"The reference set at {shown} does not say which columns of "
            f"{COUNTRY_TABLE} are counted from events (index.json has no "
            f"event_columns.columns)."
        )
        raise ValueError(msg)

    import pyarrow.csv as pv

    table = pv.read_csv(io.BytesIO(table_bytes))
    missing = [c for c in event_columns if c not in table.column_names]
    if missing:
        msg = f"{COUNTRY_TABLE} at {shown} lacks the event columns {missing}"
        raise ValueError(msg)
    return ServedCounts(
        table.column("month_id").to_numpy().astype(np.int64),
        table.column("country_id").to_numpy().astype(np.int64),
        {
            c: table.column(c).to_numpy(zero_copy_only=False).astype(np.float64)
            for c in event_columns
        },
        shown,
    )


def with_event_counts(
    table: pd.DataFrame, served: ServedCounts, month_id_epoch: int,
) -> pd.DataFrame:
    """``table`` with its event columns taken from the served counts.

    ``table`` is the country-month frame summed from the grid: one row per
    (month_id, country_id) for the countries with a cell in the requested
    region. Its rows stay as they are. In the columns counted from events,
    each value becomes the country's own total for that month: every event
    whose coordinates lie in the country, wherever its cell is and whatever
    the region. Columns summed over cells are left alone.

    A country with events and no cell is not in ``table`` and is not added;
    it is in the served table.

    Raises:
        ValueError: A row of ``table`` has no row in the served table.
    """
    columns = [c for c in table.columns if c in served.columns]
    if not columns or len(table) == 0:
        return table
    months = table.index.get_level_values("month_id").to_numpy().astype(np.int64)
    months = months + (month_id_epoch - VIEWS_EPOCH_YEAR) * 12
    countries = table.index.get_level_values("country_id").to_numpy().astype(np.int64)
    span = int(max(countries.max(), served.country_ids.max())) + 2

    def key(month: np.ndarray, country: np.ndarray) -> np.ndarray:
        return np.asarray(month * span + country + 1, dtype=np.int64)

    served_keys = key(served.month_ids, served.country_ids)
    order = np.argsort(served_keys)
    wanted = key(months, countries)
    position = np.minimum(
        np.searchsorted(served_keys[order], wanted), len(order) - 1,
    )
    found = served_keys[order][position] == wanted
    if not found.all():
        first = int(np.argmax(~found))
        msg = (
            f"{int((~found).sum())} (month, country) row(s) of the grid have "
            f"no row in {COUNTRY_TABLE} at {served.location} (first: month "
            f"{int(months[first])}, country {int(countries[first])}); the "
            f"table does not cover the months or countries requested."
        )
        raise ValueError(msg)
    table = table.copy()
    for column in columns:
        table[column] = served.columns[column][order][position].astype(
            table[column].dtype,
        )
    logger.info(
        "Country totals of %d event feature(s) taken from %s",
        len(columns), served.location,
    )
    return table
