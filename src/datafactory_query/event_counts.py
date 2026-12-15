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

The rule that shapes every branch below: for a store that counts events
(``contract_version`` 1.2.0 or later) the reader returns event counts or
fails. "Could not find out" is never read as "an older store".
"""

from __future__ import annotations

import io
import json
import logging
import warnings
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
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
STORE_METADATA = ".zmetadata"
#: The first contract version whose country table counts events by their
#: own country. An older store's table holds sums over cells, as its grid
#: does, so there is nothing better to fetch for it.
FIRST_WITH_EVENT_COUNTS = (1, 2, 0)
#: The served table's month ids are VIEWS month ids: month 1 is January 1980.
VIEWS_EPOCH_YEAR = 1980
#: What a store and its reference set must agree on. ``build_commit`` is the
#: code that wrote them and ``source_digest`` the data: the same code writes
#: a new store every month, so the commit alone would accept last month's
#: table beside this month's grid.
_IDENTITY = ("contract_version", "build_commit", "source_digest")
_WHY = (
    "Country totals of event features are read from the store's reference "
    "set, because adding up grid cells by their country label is wrong at "
    "borders (ADR-058)."
)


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
    #: GAUL code and name of each country that has events and no cell on
    #: the grid, as the reference set lists them. Such a country has a row
    #: in the served table and can have none in the reader's output.
    without_cells: Mapping[int, str] = MappingProxyType({})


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


def _shown(location: str) -> str:
    """``location`` as it may appear in a message: no credentials."""
    return _safe_url(location) if _is_remote(location) else location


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


def _fetch(
    location: str, name: str, storage_options: dict | None, what: str,
) -> bytes:
    """``_read``, with a failure the caller can act on.

    The cause is not chained: a remote library's message repeats the URL,
    credentials included.

    Raises:
        PermissionError: The server refused the credentials.
        FileNotFoundError: Anything else. A remote read reports every HTTP
            status as a missing file, so "not there" and "server error"
            cannot be told apart here; the status is named when known.
    """
    try:
        return _read(location, name, storage_options)
    except Exception as exc:
        # The status as the HTTP library gives it, on the error or on its
        # cause. Never the digits "401" somewhere in the message: a port or
        # a path holds them too, and a missing file then read as refused
        # credentials.
        status = getattr(exc, "status", None) or getattr(
            exc.__cause__, "status", None,
        )
        where = f"{_shown(location)}/{name}"
        if status == 401:
            msg = f"Authentication failed for {where}. Check ~/.netrc credentials."
            raise PermissionError(msg) from None
        detail = type(exc).__name__ + (f", HTTP {status}" if status else "")
        msg = f"Cannot read {what} at {where} ({detail}). {_WHY}"
        raise FileNotFoundError(msg) from None


def _version(text: object) -> tuple[int, int, int]:
    """A contract version as three numbers; "1.2" is 1.2.0.

    Raises:
        ValueError: It is not two or three whole numbers.
    """
    parts = str(text).split(".")
    if len(parts) not in (2, 3) or not all(p.isdigit() for p in parts):
        msg = (
            f"The store's contract_version {text!r} is not a version of the "
            f"form 1.2.0, so it cannot be told whether its country totals "
            f"count events. {_WHY}"
        )
        raise ValueError(msg)
    major, minor, patch = (*map(int, parts), 0)[:3]
    return major, minor, patch


def store_identity(
    data_dir: Path | str, storage_options: dict | None,
) -> dict[str, str] | None:
    """What identifies a store that counts events, or None for an older one.

    None in exactly three cases: a directory of npy files, which publishes
    no contract version; a zarr store whose metadata was read and holds no
    ``contract_version``; and one whose version is below 1.2.0. Anything
    else that stops the identity from being known is an error, not an older
    store.

    Raises:
        PermissionError, FileNotFoundError: The store's metadata cannot be
            read (``_fetch``).
        ValueError: The metadata is not what a store publishes; the version
            is not a version; or a store from 1.2.0 on lacks its
            ``build_commit`` or ``source_digest``.
    """
    if not _use_zarr_loader(data_dir):
        return None
    location = str(data_dir).rstrip("/")
    raw = _fetch(location, STORE_METADATA, storage_options, "the store's metadata")
    try:
        attrs = json.loads(raw)["metadata"][".zattrs"]
        version_text = attrs.get("contract_version")
    except (ValueError, KeyError, TypeError, AttributeError):
        msg = (
            f"{_shown(location)}/{STORE_METADATA} is not the combined "
            f"metadata of a store, so its contract_version is unknown. {_WHY}"
        )
        raise ValueError(msg) from None
    if version_text is None or _version(version_text) < FIRST_WITH_EVENT_COUNTS:
        return None
    missing = [k for k in _IDENTITY if attrs.get(k) is None]
    if missing:
        msg = (
            f"The store at {_shown(location)} has contract_version "
            f"{version_text} and does not publish {missing}, so no reference "
            f"set can be matched to it. {_WHY}"
        )
        raise ValueError(msg)
    return {k: str(attrs[k]) for k in _IDENTITY}


def served_event_counts(
    data_dir: Path | str,
    reference_dir: Path | str | None = None,
    storage_options: dict | None = None,
) -> ServedCounts | None:
    """The event columns of the country table that belongs to this store.

    Returns:
        The columns, or None for a store from before the table counted
        events (``store_identity``). The caller then has only sums over
        cells, and is warned.

    Raises:
        PermissionError, FileNotFoundError: The store's metadata or its
            reference set cannot be read.
        ValueError: The store's identity is unknown; the reference set was
            made with another store; or it does not say which columns count
            events, lacks one of them, repeats a row or has an empty value.
    """
    identity = store_identity(data_dir, storage_options)
    if identity is None:
        warnings.warn(
            "This store does not count events by their own country: it is a "
            "directory of npy files, or its contract_version is older than "
            "1.2.0 or absent. Its country totals of event features (UCDP, "
            "ACLED) are sums over grid cells by each cell's country label, "
            "which gives a border country its neighbour's events (ADR-058). "
            "A store from 1.2.0 on gives totals counted from the events.",
            stacklevel=3,
        )
        return None
    location = reference_location(data_dir, reference_dir)
    shown = _shown(location)
    what = (
        "the reference set of this store (if it is elsewhere, pass "
        "reference_dir)"
    )
    raw_index = _fetch(location, INDEX_FILE, storage_options, what)
    table_bytes = _fetch(location, COUNTRY_TABLE, storage_options, what)
    try:
        index = json.loads(raw_index)
        theirs = {k: str(index.get(k)) for k in _IDENTITY}
    except (ValueError, AttributeError):
        msg = f"{shown}/{INDEX_FILE} is not a reference index. {_WHY}"
        raise ValueError(msg) from None
    if theirs != identity:
        msg = (
            f"The reference set at {shown} was made with another store "
            f"({theirs}) than the one being read ({identity}); its country "
            f"totals do not belong to this grid. While the producer's "
            f"monthly run is publishing, the two differ for some minutes."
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
    missing = [
        c for c in ("month_id", "country_id", *event_columns)
        if c not in table.column_names
    ]
    if missing:
        msg = f"{COUNTRY_TABLE} at {shown} lacks the columns {missing}"
        raise ValueError(msg)
    columns = {
        c: table.column(c).to_numpy(zero_copy_only=False).astype(np.float64)
        for c in event_columns
    }
    empty = sorted(c for c, values in columns.items() if np.isnan(values).any())
    if empty:
        msg = f"{COUNTRY_TABLE} at {shown} has empty values in {empty}"
        raise ValueError(msg)
    return ServedCounts(
        table.column("month_id").to_numpy().astype(np.int64),
        table.column("country_id").to_numpy().astype(np.int64),
        columns,
        shown,
        _countries_without_cells(index, shown),
    )


def _countries_without_cells(index: dict, shown: str) -> dict[int, str]:
    """The countries the index lists as having events and no cell.

    Raises:
        ValueError: The index lists them in another form than code to name.
    """
    units = (index.get("event_columns") or {}).get("units_without_cells")
    listed = (units or {}).get("countries") if isinstance(units, dict) else None
    if listed is None:
        return {}
    try:
        if not isinstance(listed, dict):
            raise TypeError
        return {int(code): str(name) for code, name in listed.items()}
    except (TypeError, ValueError):
        msg = (
            f"{INDEX_FILE} at {shown} does not list its countries without "
            "cells as code to name (event_columns.units_without_cells."
            "countries)."
        )
        raise ValueError(msg) from None


def warn_of_countries_without_cells(
    table: pd.DataFrame, served: ServedCounts, month_id_epoch: int,
    stacklevel: int = 3,
) -> None:
    """Say which countries with events ``table`` leaves out, and their totals.

    ``table`` has a row for each country with a cell in the requested
    region. A country with events and no cell on the grid can have no row,
    so its events are in no row the caller gets, where they used to be in a
    neighbour's (#797). Rows are not added for them: a row without cells
    has no value in the columns summed over cells, and a caller that fills
    empty values with zero would read that as an observation.

    Warns once, naming the countries that have a non-zero value in an event
    column of ``table`` in the months of ``table`` (the first ten by code,
    then how many more), with one sum per column over all of them together.
    Says nothing when there is none. A listed country that does have a row
    in ``table`` is not named: its events are in that row.

    The caller decides whether the question makes sense for its region:
    ``load_dataset`` asks only for a region that covers the whole world.
    """
    columns = [c for c in table.columns if c in served.columns]
    if not columns or len(table) == 0 or not served.without_cells:
        return
    shift = (month_id_epoch - VIEWS_EPOCH_YEAR) * 12
    months = np.unique(
        table.index.get_level_values("month_id").to_numpy().astype(np.int64),
    ) + shift
    theirs = np.isin(served.month_ids, months) & np.isin(
        served.country_ids, np.fromiter(served.without_cells, dtype=np.int64),
    )
    theirs &= ~np.isin(
        served.country_ids,
        table.index.get_level_values("country_id").to_numpy().astype(np.int64),
    )
    values = np.column_stack([served.columns[c][theirs] for c in columns])
    codes = served.country_ids[theirs]
    left_out = sorted({int(c) for c in codes[(values != 0).any(axis=1)]})
    if not left_out:
        return
    names = [f"{served.without_cells[c]} (code {c})" for c in left_out]
    shown = "; ".join(names[:10]) + (
        f"; and {len(names) - 10} more" if len(names) > 10 else ""
    )
    totals = ", ".join(
        f"{values[np.isin(codes, left_out), i].sum():,.0f} {column}"
        for i, column in enumerate(columns)
    )
    one = len(left_out) == 1
    warnings.warn(
        f"{len(left_out)} {'country' if one else 'countries'} with events "
        f"in the months read {'has' if one else 'have'} no cell on the grid "
        f"and so no row here: {shown}. Together they hold {totals}. Rows are "
        f"returned for countries with a cell in the region; these "
        f"countries' totals are in {COUNTRY_TABLE} at {served.location}.",
        stacklevel=stacklevel,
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
        ValueError: The served table repeats a row, or a row of ``table``
            has no row in it.
    """
    columns = [c for c in table.columns if c in served.columns]
    if not columns or len(table) == 0:
        return table
    row_of = {
        key: row for row, key in enumerate(
            zip(served.month_ids.tolist(), served.country_ids.tolist(), strict=True),
        )
    }
    if len(row_of) != len(served.month_ids):
        msg = f"{COUNTRY_TABLE} at {served.location} repeats a (month, country) row"
        raise ValueError(msg)
    shift = (month_id_epoch - VIEWS_EPOCH_YEAR) * 12
    months = table.index.get_level_values("month_id").to_numpy().astype(np.int64)
    countries = table.index.get_level_values("country_id").to_numpy().astype(np.int64)
    wanted = list(zip((months + shift).tolist(), countries.tolist(), strict=True))
    missing = [key for key in wanted if key not in row_of]
    if missing:
        msg = (
            f"{len(missing)} (month, country) row(s) of the grid have no row "
            f"in {COUNTRY_TABLE} at {served.location} (first: month "
            f"{missing[0][0]}, country {missing[0][1]}); the table does not "
            f"cover the months or countries requested."
        )
        raise ValueError(msg)
    position = np.fromiter((row_of[key] for key in wanted), dtype=np.int64)
    table = table.copy()
    for column in columns:
        table[column] = served.columns[column][position].astype(
            table[column].dtype,
        )
    logger.info(
        "Country totals of %d event feature(s) taken from %s",
        len(columns), served.location,
    )
    return table
