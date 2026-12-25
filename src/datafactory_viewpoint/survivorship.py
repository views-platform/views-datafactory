"""Survivorship strategy registry for viewpoint building.

Each strategy is a function: list[dict] -> dict.
Given all versions of the same event (same id, different source
versions), the strategy picks the winning record.

A strategy returns one of its input dicts itself, unchanged -- not a
copy and not a new dict. The builder keeps only the winner's position
among the inputs and reads the row again from the table (#863), so a
change made to the dict is not carried through, and a dict that is not
one of the inputs stops the build.

Adding a new strategy means adding a function here with the
@_registry.decorator — no changes to the builder (OCP).
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from datafactory_provenance.registry import Registry

logger = logging.getLogger(__name__)

_registry: Registry[Callable[[list[dict]], dict]] = Registry(
    "survivorship strategy"
)

__all__ = [
    "get_survivorship", "prefers_the_newest_dot9", "annual_wins", "dot9_wins",
]

#: The attribute a strategy carries when, among the .9 rows of one
#: event, only the newest .9 release can win. Set beside each strategy
#: with :func:`_newest_dot9_wins`; the UCDP builder reads it and may then
#: drop older .9 rows before survivorship without changing the output
#: (#870).
NEWEST_DOT9_WINS_ATTRIBUTE = "prefers_the_newest_dot9"


def _newest_dot9_wins(
    fn: Callable[[list[dict]], dict],
) -> Callable[[list[dict]], dict]:
    """Mark a strategy as never preferring an older .9 row of an event."""
    setattr(fn, NEWEST_DOT9_WINS_ATTRIBUTE, True)
    return fn


def prefers_the_newest_dot9(name: str) -> bool:
    """Whether strategy ``name`` never lets an older .9 row of an event win
    over a newer one. A strategy without the attribute answers no.

    Raises:
        KeyError: If the strategy name is not registered.
    """
    return getattr(get_survivorship(name), NEWEST_DOT9_WINS_ATTRIBUTE, False) is True


def get_survivorship(name: str) -> Callable[[list[dict]], dict]:
    """Look up a survivorship strategy by name.

    Raises:
        KeyError: If the strategy name is not registered.
    """
    return _registry.get(name)


def _parse_version(version_str: str) -> tuple[int, ...]:
    """Parse a version string into a tuple of ints for comparison.

    Examples: "25.1" → (25, 1), "25.0.12" → (25, 0, 12)

    Non-numeric versions return (0,) with a warning — they sort
    below all numeric versions, ensuring unknown formats are never
    preferred in survivorship strategies.
    """
    parts = version_str.split(".")
    try:
        return tuple(int(p) for p in parts)
    except ValueError:
        logger.warning(
            "Non-numeric version string %r, "
            "treating as lowest priority",
            version_str,
        )
        return (0,)


@_registry.decorator("annual_wins")
@_newest_dot9_wins  # the highest version wins; a newer .9 is higher
def annual_wins(versions: list[dict]) -> dict:
    """Pick annual if available, else latest candidate by version.

    Survivorship rule per ADR-015: annual is authoritative for
    months it covers. For the trailing window, the latest
    candidate version wins.
    """
    annuals = [
        v for v in versions if v.get("_source_type") == "annual"
    ]
    if annuals:
        # If multiple annual versions, pick the latest
        return max(annuals, key=lambda v: _parse_version(
            v.get("_source_version", "0")
        ))

    # No annual — pick latest candidate by version number
    return max(versions, key=lambda v: _parse_version(
        v.get("_source_version", "0")
    ))


@_registry.decorator("dot9_wins")
@_newest_dot9_wins  # without an annual row, the newest .9 row wins
def dot9_wins(versions: list[dict]) -> dict:
    """Annual > .9 > candidate. Production-parity survivorship.

    Prefers annual (authoritative, curated) when available.
    Falls back to .9 (UCDP's own consolidation with exclusive
    content). Last resort: latest individual candidate version.
    """
    annuals = [
        v for v in versions
        if v.get("_source_type") == "annual"
    ]
    if annuals:
        return max(annuals, key=lambda v: _parse_version(
            v.get("_source_version", "0")
        ))

    dot9s = [
        v for v in versions
        if v.get("_source_type") == "dot9"
    ]
    if dot9s:
        return max(dot9s, key=lambda v: _parse_version(
            v.get("_source_version", "0")
        ))

    return max(versions, key=lambda v: _parse_version(
        v.get("_source_version", "0")
    ))
