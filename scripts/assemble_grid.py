#!/usr/bin/env python3
"""Assemble a canonical [T, H, W, F] grid from all data sources.

Usage:
    uv run python scripts/assemble_grid.py
    uv run python scripts/assemble_grid.py --acled-grid data/compiled/acled
    uv run python scripts/assemble_grid.py --ghspop-grid data/compiled/ghspop
    uv run python scripts/assemble_grid.py --ghsbuilts-grid data/compiled/ghsbuilts
    uv run python scripts/assemble_grid.py --admin-dir data/gaul_admin

Combines the compiled UCDP conflict grid, ACLED conflict grid,
GHS-POP population grid, GHS-BUILT-S built-up surface grid, V-Dem
democracy indicators, PRIO-GRID static features, and GAUL admin
boundary codes into a single array. ACLED, GHS-POP, GHS-BUILT-S,
and V-Dem are temporally aligned to the UCDP timeline and zero-filled
outside their coverage range. Static and admin features are broadcast
across all time steps.

Output: grid.npy [T, H, W, F]
        F = UCDP + ACLED + GHS-POP + GHS-BUILT-S + V-Dem + SHDI + static + admin.

Admin channels (gaul0_code, gaul1_code, gaul2_code) are categorical
integers stored as float32. Downstream models should treat them as
categorical (embedding / one-hot), not continuous.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import sys
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import ClassVar

import numpy as np

from datafactory_priogrid.grid_config import DEFAULT_GRID_CONFIG


@dataclass(frozen=True)
class AssemblyConfig:
    """Configuration for grid assembly (ADR-009).

    Declares all input sources, output destination, and the set of
    admin boundary fields that become grid channels. Argparse
    provides CLI overrides; this dataclass validates at entry.
    """

    ucdp_grid_dir: Path = Path("data/compiled")
    acled_grid_dir: Path | None = None
    ghspop_grid_dir: Path | None = None
    ghsbuilts_grid_dir: Path | None = None
    vdem_grid_dir: Path | None = None
    shdi_grid_dir: Path | None = None
    static_dir: Path = Path("data/raw/priogrid_static")
    admin_dir: Path = Path("data/raw/gaul_admin")
    output_dir: Path = Path("data/assembled")

    admin_numeric_fields: tuple[str, ...] = (
        "gaul0_code", "gaul1_code", "gaul2_code",
    )
    admin_fill_value: float = -1.0
    output_dtype: str = "float32"
    disk_space_margin: float = 1.2

    _ALLOWED_DTYPES: ClassVar[frozenset[str]] = frozenset({
        "float16", "float32", "float64",
    })

    def __post_init__(self) -> None:
        if not self.admin_numeric_fields:
            msg = "admin_numeric_fields must be non-empty"
            raise ValueError(msg)
        if len(self.admin_numeric_fields) != len(
            set(self.admin_numeric_fields)
        ):
            msg = "duplicate admin_numeric_fields"
            raise ValueError(msg)
        if self.output_dtype not in self._ALLOWED_DTYPES:
            msg = (
                f"output_dtype must be one of "
                f"{sorted(self._ALLOWED_DTYPES)}, "
                f"got {self.output_dtype!r}"
            )
            raise ValueError(msg)
        if self.disk_space_margin < 1.0:
            msg = (
                f"disk_space_margin must be >= 1.0, "
                f"got {self.disk_space_margin}"
            )
            raise ValueError(msg)


def _load_source_grid(
    name: str,
    grid_dir: Path,
    time_steps: np.ndarray,
    n_t: int,
) -> tuple[np.ndarray, list[str], int] | None:
    """Load, validate, and align a compiled source grid."""
    grid_path = grid_dir / "grid.npy"
    feat_path = grid_dir / "feature_names.json"
    time_path = grid_dir / "time_steps.npy"
    for p in (grid_path, feat_path, time_path):
        if not p.exists():
            print(f"FAIL: {p} not found")
            return None

    grid = np.load(grid_path, mmap_mode="r")
    features = json.loads(feat_path.read_text())
    source_time_steps = np.load(time_path)
    DEFAULT_GRID_CONFIG.assert_grid_shape(grid)

    start_dt = source_time_steps[0]
    matches = np.where(time_steps == start_dt)[0]
    if len(matches) != 1:
        print(
            f"FAIL: {name} start {start_dt} not found "
            f"in UCDP timeline (or ambiguous)"
        )
        return None
    offset = int(matches[0])
    n_source_t = grid.shape[0]
    end_idx = offset + n_source_t
    if end_idx > n_t:
        print(
            f"FAIL: {name} extends beyond UCDP timeline "
            f"(offset {offset} + {n_source_t} > {n_t})"
        )
        return None

    n_features = len(features)
    print(
        f"{name} grid: [T={n_source_t}, "
        f"H={grid.shape[1]}, W={grid.shape[2]}, "
        f"C={n_features}]"
    )
    print(f"{name} features: {features}")
    print(
        f"{name} temporal alignment: indices "
        f"{offset}-{end_idx - 1} in assembled grid"
    )
    if offset > 0 or end_idx < n_t:
        print(
            f"  Zero-fill: 0-{offset - 1}, "
            f"{end_idx}-{n_t - 1}"
        )
    return grid, features, offset


#: The longest a yearly source may be held past its last observation: one
#: sampling interval (ADR-052 §5 criterion 3). Deliberately not imported
#: from the V-Dem builder, because this is the check on that builder.
MAX_HOLD_MONTHS = 12

#: The V-Dem feature saying how many months each value has been held (#740).
VDEM_AGE_FEATURE = "vdem_age_months"


def _vdem_observed_months(
    grid: np.ndarray, feature_names: list[str],
) -> np.ndarray:
    """Time indices at which V-Dem was observed rather than held.

    A month is observed when some cell has age 0 in the age feature (#740),
    so ``last_valid_vdem_month_id`` keeps meaning the last observed month
    and the held months are disclosed by the age column, not hidden inside
    the coverage bound (ADR-052 §1). Called before anything is written.

    Raises:
        ValueError: The grid has no age feature, so held months could not
            be told from observed ones; or a value is held more than
            ``MAX_HOLD_MONTHS`` months, by its age or by its distance from
            the last observed month.
    """
    if VDEM_AGE_FEATURE not in feature_names:
        raise ValueError(
            f"the V-Dem grid has no {VDEM_AGE_FEATURE} feature, so its held "
            f"months cannot be told from its observed ones (ADR-052 §5). "
            f"Rebuild the V-Dem viewpoint and recompile it."
        )
    age_idx = feature_names.index(VDEM_AGE_FEATURE)
    has_data = np.zeros(len(grid), dtype=bool)
    observed = np.zeros(len(grid), dtype=bool)
    oldest = 0.0
    for t in range(len(grid)):
        month = np.asarray(grid[t])
        has_data[t] = np.nansum(month) > 0
        age = month[:, :, age_idx]
        finite = age[np.isfinite(age)]
        if finite.size:
            observed[t] = bool((finite == 0).any())
            oldest = max(oldest, float(finite.max()))
    if oldest > MAX_HOLD_MONTHS:
        raise ValueError(
            f"V-Dem holds a value {oldest:g} months past its last observed "
            f"year; ADR-052 §5 allows at most {MAX_HOLD_MONTHS}. Fix the "
            f"V-Dem viewpoint and rebuild it."
        )
    observed_at = np.where(observed)[0]
    if len(observed_at):
        too_late = np.where(has_data[observed_at[-1] + MAX_HOLD_MONTHS + 1:])[0]
        if len(too_late):
            raise ValueError(
                f"V-Dem has values {MAX_HOLD_MONTHS + 1 + int(too_late[0])} "
                f"months after its last observed month; ADR-052 §5 allows "
                f"at most {MAX_HOLD_MONTHS}. Fix the V-Dem viewpoint and "
                f"rebuild it."
            )
    return observed_at


def _carried_viewpoint(grid_dir: Path, grid_digest: str) -> dict | None:
    """What the viewpoint behind a compiled grid declared, if anything.

    Compilation writes ``provenance.json`` beside ``grid.npy``. For a
    source a viewpoint built it holds the viewpoint's declaration — the
    selection choices and upstream versions behind the numbers — which
    assembly carries on unchanged, towards the published store
    (ADR-054 §2, #676).

    It is carried only if that provenance describes the grid being
    assembled. A ``provenance.json`` left beside a different ``grid.npy``
    would attach one build's choices to another build's numbers, and
    nothing downstream could tell.

    Returns ``None`` when there is no provenance file or it carries no
    declaration: a compiled directory no viewpoint built has neither.

    Raises:
        ValueError: The provenance records a different digest from the
            grid's, or carries a declaration that is empty or not an object.
    """
    path = grid_dir / "provenance.json"
    if not path.exists():
        return None
    compiled = json.loads(path.read_text())
    # Checked whether or not it declares anything: a record left beside a
    # grid it does not describe is stale either way, and a stale record
    # without a declaration would otherwise read as "no viewpoint built
    # this", which is a different claim.
    if compiled.get("output_digest") != grid_digest:
        raise ValueError(
            f"{path} describes a grid with digest "
            f"{compiled.get('output_digest')}, and the grid beside it has "
            f"digest {grid_digest}. The record belongs to a different build; "
            f"recompile {grid_dir} before assembling."
        )
    declared = compiled.get("viewpoint")
    if declared is None:
        return None
    if not isinstance(declared, dict) or not declared:
        raise ValueError(
            f"{path} carries a viewpoint declaration that is empty or not a "
            f"JSON object ({declared!r}); it cannot be carried towards the "
            f"published store. Rebuild the viewpoint and recompile."
        )
    return dict(declared)


#: How each kind of UCDP update names the month it completes (ADR-052,
#: amendment of 2026-12-13; evidence in ``docs/sources/ucdp.md``). The
#: pattern is tied to the kind, so a name in the wrong place stops the run
#: rather than being read under another kind's rule.
_UCDP_UPDATE_NAME = {
    "annual": re.compile(r"(\d{2})\.1"),
    "candidate": re.compile(r"(\d{2})\.0\.(\d{1,2})"),
    "dot9": re.compile(r"(\d{2})\.9\.(\d{1,2})"),
}


def ucdp_last_complete_month_id(ucdp_versions: dict[str, list[str]]) -> int:
    """UCDP's last complete month, as a VIEWS month id, from the update names.

    Each UCDP update names the month it completes: candidate ``YY.0.M``
    and .9 ``YY.9.M`` complete month M of 20YY, and annual ``YY.1``
    completes December of 20(YY-1). The bound is the newest month named
    by any update that contributed events to the build (ADR-052,
    amendment of 2026-12-13, #748). It replaces the search for the last
    month holding any UCDP value, which found months that hold only
    events ending after the last complete month.

    Raises:
        ValueError: No update is recorded, a kind is not one of annual,
            candidate or dot9, or a name does not follow its kind's
            pattern. The rule must never guess.
    """
    months: list[int] = []
    for kind, names in ucdp_versions.items():
        pattern = _UCDP_UPDATE_NAME.get(kind)
        if pattern is None:
            raise ValueError(
                f"UCDP update kind {kind!r} has no naming rule (known: "
                f"{sorted(_UCDP_UPDATE_NAME)}), so its last complete month "
                f"cannot be read. Add the rule to ADR-052 and to this "
                f"function before building with it."
            )
        for name in names:
            match = pattern.fullmatch(name)
            if match is None:
                raise ValueError(
                    f"UCDP {kind} update {name!r} does not follow the naming "
                    f"rule for {kind} updates, so the month it completes "
                    f"cannot be read. Check docs/sources/ucdp.md (Delivery "
                    f"facts) and whether UCDP changed its naming."
                )
            year = 2000 + int(match.group(1))
            if kind == "annual":
                year, month = year - 1, 12
            else:
                month = int(match.group(2))
                if not 1 <= month <= 12:
                    raise ValueError(
                        f"UCDP {kind} update {name!r} names month {month}, "
                        f"which is not a calendar month."
                    )
            months.append((year - 1980) * 12 + month)
    if not months:
        raise ValueError(
            "The UCDP viewpoint records no contributing update, so UCDP's "
            "last complete month cannot be read. Rebuild the UCDP viewpoint "
            "and recompile."
        )
    return max(months)


#: Days taken off ACLED's newest event date to get its delivered-through
#: date (ADR-052, amendment of 2026-12-15). The newest week in a fetch is the
#: one that can be half uploaded and is the least complete when it is not;
#: one week back, every measured fetch held at least 92.6% of the events.
ACLED_DELIVERY_MARGIN_DAYS = 7


def acled_newest_event_held(
    newest_event_per_year: dict[str, str],
    fetched_per_batch: dict[str, str],
) -> date:
    """The newest ACLED event date held without a gap before it.

    We hold ACLED one year at a time, each year fetched at its own time. In
    the first weeks of January the new year can hold events while the old
    year was last fetched in December; the newest event held is then a
    January date, and December is not whole. So the date is taken from the
    oldest year that does not reach its own 31 December, and from the
    newest year when all do (ADR-052, amendment of 2026-12-15, #823).

    Args:
        newest_event_per_year: What the ACLED viewpoint declares as
            ``acled_newest_event_per_year``: year as text to ISO date.
        fetched_per_batch: What it declares as ``acled_fetched_per_batch``:
            batch label to the ISO instant of its fetch.

    Raises:
        ValueError: Nothing is declared; a date cannot be read or lies in
            another year than its key; or the date is later than the newest
            fetch, which no real event can be. The rule must never guess.
    """
    if not newest_event_per_year:
        raise ValueError(
            "The ACLED viewpoint does not say how far ACLED's data reaches "
            "(it declares no acled_newest_event_per_year), so ACLED's "
            "delivered-through date cannot be worked out. Rebuild the ACLED "
            "viewpoint with this release and recompile."
        )
    newest: dict[int, date] = {}
    for year_text, day_text in newest_event_per_year.items():
        try:
            year, day = int(year_text), date.fromisoformat(str(day_text))
        except ValueError:
            raise ValueError(
                f"The ACLED viewpoint declares {day_text!r} as the newest "
                f"event date of {year_text!r}, which cannot be read as a "
                f"year and a date. Rebuild the ACLED viewpoint and recompile."
            ) from None
        if day.year != year:
            raise ValueError(
                f"The ACLED viewpoint declares {day_text} as the newest "
                f"event date of {year}, which is another year. Rebuild the "
                f"ACLED viewpoint and recompile."
            )
        newest[year] = day

    held = newest[max(newest)]
    for year in range(min(newest), max(newest) + 1):
        if year not in newest:
            # No event of this year at all: we hold nothing after the year
            # before it, which the loop has just found whole.
            held = date(year - 1, 12, 31)
            break
        if newest[year] < date(year, 12, 31):
            held = newest[year]
            break

    try:
        fetches = [datetime.fromisoformat(v) for v in fetched_per_batch.values()]
    except (TypeError, ValueError):
        fetches = []
    if not fetches or any(f.tzinfo is None for f in fetches):
        raise ValueError(
            "The ACLED viewpoint declares no readable fetch time "
            "(acled_fetched_per_batch), so its newest event date cannot be "
            "checked against the day it was fetched. Rebuild the ACLED "
            "viewpoint and recompile."
        )
    last_fetch = max(fetches).astimezone(UTC).date()
    if held > last_fetch:
        raise ValueError(
            f"ACLED's newest event date {held} is later than its newest "
            f"fetch ({last_fetch}). No event can be dated after it was "
            f"fetched, so one event carries a wrong date; find it in the "
            f"ACLED event file before publishing."
        )
    return held


def acled_delivered_through(newest_event_held: date) -> date:
    """The day through which ACLED is taken as delivered: 7 days before the
    newest event date held (ADR-052, amendment of 2026-12-15)."""
    return newest_event_held - timedelta(days=ACLED_DELIVERY_MARGIN_DAYS)


def acled_last_complete_month_id(delivered_through: date) -> int:
    """The last month that ended on or before ``delivered_through``, as a
    VIEWS month id (ADR-052, amendment of 2026-12-15)."""
    month_end = (delivered_through + timedelta(days=1)).day == 1
    year, month = delivered_through.year, delivered_through.month
    if not month_end:
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    return (year - 1980) * 12 + month


def _composite_parquet_digest(directory: Path) -> str | None:
    """SHA-256 digest of sorted Parquet files in *directory*."""
    from datafactory_provenance import compute_content_digest, compute_file_digest

    files = sorted(directory.glob("*.parquet"))
    if not files:
        return None
    return compute_content_digest(
        b"|".join(compute_file_digest(f).encode() for f in files)
    )


def main() -> int:
    """Assemble the canonical grid."""
    sys.stdout.reconfigure(line_buffering=True)  # type: ignore[attr-defined]

    defaults = AssemblyConfig()

    parser = argparse.ArgumentParser(
        description="Assemble canonical grid from all sources"
    )
    parser.add_argument(
        "--ucdp-grid",
        type=Path,
        default=defaults.ucdp_grid_dir,
        help="Compiled UCDP grid directory",
    )
    parser.add_argument(
        "--static-dir",
        type=Path,
        default=defaults.static_dir,
        help="PRIO-GRID static Parquet directory",
    )
    parser.add_argument(
        "--admin-dir",
        type=Path,
        default=defaults.admin_dir,
        help="GAUL admin boundary Parquet directory",
    )
    parser.add_argument(
        "--acled-grid",
        type=Path,
        default=None,
        help="Compiled ACLED grid directory (omit to skip ACLED)",
    )
    parser.add_argument(
        "--ghspop-grid",
        type=Path,
        default=None,
        help="Compiled GHS-POP grid directory (omit to skip GHS-POP)",
    )
    parser.add_argument(
        "--ghsbuilts-grid",
        type=Path,
        default=None,
        help=(
            "Compiled GHS-BUILT-S grid directory "
            "(omit to skip GHS-BUILT-S)"
        ),
    )
    parser.add_argument(
        "--vdem-grid",
        type=Path,
        default=None,
        help=(
            "Compiled V-Dem grid directory "
            "(omit to skip V-Dem)"
        ),
    )
    parser.add_argument(
        "--shdi-grid",
        type=Path,
        default=None,
        help=(
            "Compiled SHDI grid directory "
            "(omit to skip SHDI)"
        ),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=defaults.output_dir,
        help="Output directory",
    )
    parser.add_argument(
        "--skip-if-unchanged",
        action="store_true",
        help=(
            "Skip assembly if all input source digests match "
            "the previous provenance.json"
        ),
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force rebuild, bypassing content-addressed skip",
    )
    parser.add_argument(
        "--force-no-lock",
        action="store_true",
        help="Bypass the pipeline writer lock (C-316) — only for "
        "deliberate recovery while no pipeline is running",
    )
    args = parser.parse_args()

    from datafactory_provenance import hold_pipeline_lock

    hold_pipeline_lock(force=args.force_no_lock)

    config = AssemblyConfig(
        ucdp_grid_dir=args.ucdp_grid,
        acled_grid_dir=args.acled_grid,
        ghspop_grid_dir=args.ghspop_grid,
        ghsbuilts_grid_dir=args.ghsbuilts_grid,
        vdem_grid_dir=args.vdem_grid,
        shdi_grid_dir=args.shdi_grid,
        static_dir=args.static_dir,
        admin_dir=args.admin_dir,
        output_dir=args.output_dir,
    )

    # Validate inputs
    grid_path = config.ucdp_grid_dir / "grid.npy"
    pgids_path = config.ucdp_grid_dir / "pgids.npy"
    time_path = config.ucdp_grid_dir / "time_steps.npy"
    features_path = config.ucdp_grid_dir / "feature_names.json"

    for p in [grid_path, pgids_path, time_path, features_path]:
        if not p.exists():
            print(f"FAIL: {p} not found")
            return 1

    if not config.static_dir.exists():
        print(f"FAIL: {config.static_dir} not found")
        return 1

    has_admin = config.admin_dir.exists()
    if not has_admin:
        print(
            f"NOTE: {config.admin_dir} not found, "
            "skipping admin channels"
        )

    has_acled = config.acled_grid_dir is not None
    if has_acled and not config.acled_grid_dir.exists():
        print(
            f"FAIL: --acled-grid {config.acled_grid_dir} "
            "not found"
        )
        return 1

    has_ghspop = config.ghspop_grid_dir is not None
    if has_ghspop and not config.ghspop_grid_dir.exists():
        print(
            f"FAIL: --ghspop-grid {config.ghspop_grid_dir} "
            "not found"
        )
        return 1

    has_ghsbuilts = config.ghsbuilts_grid_dir is not None
    if has_ghsbuilts and not config.ghsbuilts_grid_dir.exists():
        print(
            f"FAIL: --ghsbuilts-grid "
            f"{config.ghsbuilts_grid_dir} not found"
        )
        return 1

    has_vdem = config.vdem_grid_dir is not None
    if has_vdem and not config.vdem_grid_dir.exists():
        print(
            f"FAIL: --vdem-grid "
            f"{config.vdem_grid_dir} not found"
        )
        return 1

    has_shdi = config.shdi_grid_dir is not None
    if has_shdi and not config.shdi_grid_dir.exists():
        print(
            f"FAIL: --shdi-grid "
            f"{config.shdi_grid_dir} not found"
        )
        return 1

    print("=" * 60)
    print("GRID ASSEMBLY — All Data Sources")
    print(f"UCDP grid:   {config.ucdp_grid_dir}")
    print(f"ACLED grid:  "
          f"{config.acled_grid_dir if has_acled else '(skipped)'}")
    print(f"GHS-POP grid: "
          f"{config.ghspop_grid_dir if has_ghspop else '(skipped)'}")
    print(f"GHS-BUILT-S grid: "
          f"{config.ghsbuilts_grid_dir if has_ghsbuilts else '(skipped)'}")
    print(f"V-Dem grid:  "
          f"{config.vdem_grid_dir if has_vdem else '(skipped)'}")
    print(f"SHDI grid:   "
          f"{config.shdi_grid_dir if has_shdi else '(skipped)'}")
    print(f"Static dir:  {config.static_dir}")
    print(f"Admin dir:   {config.admin_dir}"
          f"{'' if has_admin else ' (skipped)'}")
    print(f"Output:      {config.output_dir}")
    print("=" * 60)
    print()

    # What the viewpoints behind the compiled grids declared (#676).
    # Resolved before any work is done, so a declaration that belongs to a
    # different build stops the run before the assembled directory is
    # touched, and so the skip below can see a changed declaration.
    from datafactory_provenance import compute_content_digest, compute_file_digest

    try:
        ucdp_viewpoint = _carried_viewpoint(
            config.ucdp_grid_dir, compute_file_digest(grid_path),
        )
        acled_viewpoint = (
            _carried_viewpoint(
                config.acled_grid_dir,
                compute_file_digest(config.acled_grid_dir / "grid.npy"),
            )
            if has_acled else None
        )
        # Hashed once: the same digest serves the skip and the provenance.
        vdem_grid_digest = (
            compute_file_digest(config.vdem_grid_dir / "grid.npy")
            if has_vdem else None
        )
        vdem_viewpoint = (
            _carried_viewpoint(config.vdem_grid_dir, vdem_grid_digest)
            if vdem_grid_digest is not None else None
        )
        # UCDP's last complete month, read from the update names the
        # viewpoint recorded (ADR-052, amendment of 2026-12-13, #748).
        # Worked out before any work, so a name the rule cannot read stops
        # the run before the assembled directory is touched.
        ucdp_last_complete_month = ucdp_last_complete_month_id(
            (ucdp_viewpoint or {}).get("ucdp_versions") or {},
        )
        # ACLED's delivered-through date and the month it gives, from what
        # the viewpoint declares (ADR-052, amendment of 2026-12-15, #823).
        # Also before any work, for the same reason.
        acled_newest_event: date | None = None
        acled_through: date | None = None
        acled_last_complete_month: int | None = None
        if has_acled:
            acled_newest_event = acled_newest_event_held(
                (acled_viewpoint or {}).get("acled_newest_event_per_year") or {},
                (acled_viewpoint or {}).get("acled_fetched_per_batch") or {},
            )
            acled_through = acled_delivered_through(acled_newest_event)
            acled_last_complete_month = acled_last_complete_month_id(
                acled_through,
            )
    except ValueError as exc:
        print(f"FAIL: {exc}")
        return 1

    def _declaration_digest(declaration: dict | None) -> str | None:
        if declaration is None:
            return None
        return compute_content_digest(
            json.dumps(declaration, sort_keys=True).encode(),
        )

    ucdp_viewpoint_digest = _declaration_digest(ucdp_viewpoint)
    from datafactory_provenance import ucdp_bound_digest as _bound_digest

    ucdp_bound_digest = _bound_digest(ucdp_last_complete_month)
    from datafactory_provenance import acled_bound_digest as _acled_bound_digest

    acled_bound_digest = (
        _acled_bound_digest(
            acled_through.isoformat(), acled_last_complete_month,
        )
        if acled_through is not None and acled_last_complete_month is not None
        else None
    )
    acled_viewpoint_digest = _declaration_digest(acled_viewpoint)
    vdem_viewpoint_digest = _declaration_digest(vdem_viewpoint)
    # What the registry declares about the features (their aggregation
    # types and units) is an input too: a re-declaration over byte-identical
    # grids must rebuild, or the assembled sidecars keep the old declaration
    # (#724, #728).
    from datafactory_provenance.source_registry import (
        get_feature_agg_type_map,
        get_feature_unit_map,
    )

    feature_declarations_digest = _declaration_digest({
        "agg_types": get_feature_agg_type_map(),
        "units": get_feature_unit_map(),
    })

    # Content-addressed skip (ADR-041): compare input digests against
    # previous run, verify output integrity, record outcome in ledger.
    if args.skip_if_unchanged and not args.force:
        prov_path = config.output_dir / "provenance.json"
        output_grid = config.output_dir / "grid.npy"

        from datafactory_provenance import (
            DIGEST_SCHEME,
            LEDGER_VERSION,
            append_ledger_entry,
            check_assembly_skip,
            compute_file_digest,
        )

        current_digests = {
            "ucdp_digest": compute_file_digest(
                config.ucdp_grid_dir / "grid.npy"
            ),
        }
        if has_acled:
            current_digests["acled_digest"] = compute_file_digest(
                config.acled_grid_dir / "grid.npy"
            )
        if has_ghspop:
            current_digests["ghspop_digest"] = compute_file_digest(
                config.ghspop_grid_dir / "grid.npy"
            )
        if has_ghsbuilts:
            current_digests["ghsbuilts_digest"] = compute_file_digest(
                config.ghsbuilts_grid_dir / "grid.npy"
            )
        if vdem_grid_digest is not None:
            current_digests["vdem_digest"] = vdem_grid_digest
        if has_shdi:
            current_digests["shdi_digest"] = compute_file_digest(
                config.shdi_grid_dir / "grid.npy"
            )

        # A changed declaration over a byte-identical grid is still a
        # changed input: the assembled provenance would otherwise go on
        # recording what the previous build declared (#676).
        if ucdp_viewpoint_digest is not None:
            current_digests["ucdp_viewpoint_digest"] = ucdp_viewpoint_digest
        if acled_viewpoint_digest is not None:
            current_digests["acled_viewpoint_digest"] = acled_viewpoint_digest
        if vdem_viewpoint_digest is not None:
            current_digests["vdem_viewpoint_digest"] = vdem_viewpoint_digest
        current_digests["feature_declarations_digest"] = feature_declarations_digest
        # The bound changes the assembled grid (UCDP values after it are
        # zeroed). An output assembled under another bound, or before the
        # bound was declared at all, records no matching key and rebuilds.
        current_digests["ucdp_bound_digest"] = ucdp_bound_digest
        # The same for ACLED: its values after its last complete month are
        # zeroed, so an output assembled before that rule rebuilds.
        if acled_bound_digest is not None:
            current_digests["acled_bound_digest"] = acled_bound_digest

        static_digest = _composite_parquet_digest(config.static_dir)
        if static_digest is not None:
            current_digests["static_digest"] = static_digest

        if has_admin:
            admin_digest = _composite_parquet_digest(config.admin_dir)
            current_digests["admin_digest"] = admin_digest

        verdict = check_assembly_skip(
            current_digests, prov_path, output_grid,
        )

        if verdict.should_skip:
            print("SKIP: all input digests match previous assembly")
            for k, v in current_digests.items():
                print(f"  {k}: {v}")
            print(f"Output unchanged: {output_grid}")
            ledger_path = config.output_dir / "ledger.jsonl"
            append_ledger_entry(ledger_path, {
                "stage": "assembly",
                "outcome": "unchanged",
                "input_digests": current_digests,
                "ledger_version": LEDGER_VERSION,
                "digest_algorithm": DIGEST_SCHEME,
            })
            print("PASS")
            return 0
        else:
            print(f"Input changed: {verdict.reason} — rebuilding")

    from datafactory_provenance import (
        DIGEST_SCHEME,
        LEDGER_VERSION,
        append_ledger_entry,
        compute_file_digest,
    )
    from datafactory_provenance.source_registry import (
        get_feature_agg_type_map,
    )
    _ledger_path = config.output_dir / "ledger.jsonl"
    _ledger_written = False

    try:
        import pyarrow.parquet as pq

        t0 = time.monotonic()

        # Load UCDP grid (mmap to reduce peak memory)
        ucdp_grid = np.load(grid_path, mmap_mode="r")
        pgids = np.load(pgids_path)
        time_steps = np.load(time_path)
        ucdp_features = json.loads(features_path.read_text())

        DEFAULT_GRID_CONFIG.assert_grid_shape(ucdp_grid)
        n_t, n_h, n_w, n_ucdp = ucdp_grid.shape
        print(
            f"UCDP grid: [T={n_t}, H={n_h}, W={n_w}, "
            f"C={n_ucdp}]"
        )
        print(f"UCDP features: {ucdp_features}")

        # Where UCDP's last complete month sits on the time axis. A bound
        # off the axis means the grid cannot hold what UCDP delivered, or
        # the versions belong to another grid: neither is published.
        from datafactory_priogrid import to_views_month_id

        bound_at = np.where(
            to_views_month_id(time_steps) == ucdp_last_complete_month
        )[0]
        if len(bound_at) != 1:
            print(
                f"FAIL: UCDP's last complete month "
                f"{ucdp_last_complete_month}, read from the update names, "
                f"is not on the UCDP grid's time axis "
                f"({time_steps[0]} to {time_steps[-1]}). Recompile UCDP "
                f"over a time axis that covers it."
            )
            return 1
        ucdp_bound_idx = int(bound_at[0])
        print(
            f"UCDP last complete month: {ucdp_last_complete_month} "
            f"({time_steps[ucdp_bound_idx]}), from the update names"
        )

        if has_acled:
            acled_result = _load_source_grid(
                "ACLED", config.acled_grid_dir, time_steps, n_t,
            )
            if acled_result is None:
                return 1
            acled_grid, acled_features, acled_offset = acled_result
            # Where ACLED's last complete month sits on the time axis, and
            # that ACLED's own months reach it.
            acled_bound_at = np.where(
                to_views_month_id(time_steps) == acled_last_complete_month
            )[0]
            acled_last_idx = acled_offset + acled_grid.shape[0] - 1
            if (
                len(acled_bound_at) != 1
                or not acled_offset <= int(acled_bound_at[0]) <= acled_last_idx
            ):
                print(
                    f"FAIL: ACLED's last complete month "
                    f"{acled_last_complete_month} (delivered through "
                    f"{acled_through}) is not among the months the ACLED "
                    f"grid covers ({time_steps[acled_offset]} to "
                    f"{time_steps[acled_last_idx]}). Before the first, the "
                    f"store would hold no complete month of ACLED; after the "
                    f"last, it would name months the grid does not hold. "
                    f"Check the ACLED fetch and the years ACLED was compiled "
                    f"over."
                )
                return 1
            acled_bound_idx = int(acled_bound_at[0])
            newest_year_held = max(
                int(y) for y in acled_viewpoint["acled_newest_event_per_year"]
            )
            if acled_newest_event.year != newest_year_held:
                print(
                    f"NOTE: ACLED events are held up to {newest_year_held}, "
                    f"but {acled_newest_event.year} decides the "
                    f"delivered-through date: it is the oldest year that "
                    f"does not reach its own 31 December (newest event "
                    f"{acled_newest_event}). Fetch that year again to move "
                    f"the date."
                )
            if acled_newest_event.weekday() != 4:
                print(
                    f"WARNING: ACLED's newest event date "
                    f"{acled_newest_event} is a "
                    f"{acled_newest_event:%A}, not a Friday. ACLED's weekly "
                    f"files end on a Friday; an event with a wrong date, or "
                    f"a change in how ACLED delivers, would show like this."
                )
            print(
                f"ACLED delivered through: {acled_through} (newest event "
                f"{acled_newest_event} minus {ACLED_DELIVERY_MARGIN_DAYS} "
                f"days); last complete month {acled_last_complete_month} "
                f"({time_steps[acled_bound_idx]})"
            )
        else:
            acled_grid, acled_features, acled_offset = None, [], 0
            acled_bound_idx = -1
        n_acled = len(acled_features)

        if has_ghspop:
            ghspop_result = _load_source_grid(
                "GHS-POP", config.ghspop_grid_dir, time_steps, n_t,
            )
            if ghspop_result is None:
                return 1
            ghspop_grid, ghspop_features, ghspop_offset = ghspop_result
        else:
            ghspop_grid, ghspop_features, ghspop_offset = None, [], 0
        n_ghspop = len(ghspop_features)

        if has_ghsbuilts:
            ghsbuilts_result = _load_source_grid(
                "GHS-BUILT-S", config.ghsbuilts_grid_dir,
                time_steps, n_t,
            )
            if ghsbuilts_result is None:
                return 1
            ghsbuilts_grid, ghsbuilts_features, ghsbuilts_offset = (
                ghsbuilts_result
            )
        else:
            ghsbuilts_grid, ghsbuilts_features, ghsbuilts_offset = (
                None, [], 0,
            )
        n_ghsbuilts = len(ghsbuilts_features)

        if has_vdem:
            vdem_result = _load_source_grid(
                "V-Dem", config.vdem_grid_dir,
                time_steps, n_t,
            )
            if vdem_result is None:
                return 1
            vdem_grid, vdem_features, vdem_offset = vdem_result
            # Checked before anything is written: a refused hold must not
            # leave a new grid beside an old provenance record (#740).
            try:
                vdem_observed = _vdem_observed_months(vdem_grid, vdem_features)
            except ValueError as exc:
                print(f"FAIL: {exc}")
                return 1
        else:
            vdem_grid, vdem_features, vdem_offset = None, [], 0
        n_vdem = len(vdem_features)

        if has_shdi:
            shdi_result = _load_source_grid(
                "SHDI", config.shdi_grid_dir,
                time_steps, n_t,
            )
            if shdi_result is None:
                return 1
            shdi_grid, shdi_features, shdi_offset = shdi_result
        else:
            shdi_grid, shdi_features, shdi_offset = None, [], 0
        n_shdi = len(shdi_features)

        # Build gid → (row, col) lookup from pgids array
        gid_to_rowcol: dict[int, tuple[int, int]] = {}
        for r in range(n_h):
            for c in range(n_w):
                gid_to_rowcol[int(pgids[r, c])] = (r, c)

        # Discover and sort static variable files
        static_files = sorted(config.static_dir.glob("*.parquet"))
        print(f"Static variables: {len(static_files)}")
        print()

        # Build static [H, W] arrays first (small: 360x720 each)
        static_names = []
        static_spatial: list[np.ndarray] = []

        for sf in static_files:
            var_name = sf.stem
            table = pq.read_table(sf)
            gids = table.column("gid").to_pylist()
            values = table.column("value").to_pylist()

            spatial = np.zeros(
                (n_h, n_w), dtype=np.dtype(config.output_dtype),
            )
            n_placed = 0
            for gid, val in zip(gids, values, strict=True):
                if gid in gid_to_rowcol:
                    r, c = gid_to_rowcol[gid]
                    spatial[r, c] = float(val)
                    n_placed += 1

            static_spatial.append(spatial)
            static_names.append(var_name)
            print(
                f"  {var_name}: {n_placed:,} cells placed"
            )

        # ── Admin boundary channels (GAUL codes) ──
        admin_names: list[str] = []
        admin_spatial: list[np.ndarray] = []

        if has_admin:
            admin_files = sorted(config.admin_dir.glob("*.parquet"))
            print(f"Admin variables: {len(admin_files)}")

            for af in admin_files:
                var_name = af.stem
                if var_name not in config.admin_numeric_fields:
                    continue

                table = pq.read_table(af)
                gids = table.column("gid").to_pylist()
                values = table.column("value").to_pylist()

                spatial = np.full(
                    (n_h, n_w),
                    config.admin_fill_value,
                    dtype=np.dtype(config.output_dtype),
                )
                n_placed = 0
                for gid, val in zip(gids, values, strict=True):
                    if gid in gid_to_rowcol:
                        r, c = gid_to_rowcol[gid]
                        spatial[r, c] = float(val)
                        n_placed += 1

                admin_spatial.append(spatial)
                admin_names.append(var_name)
                n_unmatched = len(gids) - n_placed
                print(
                    f"  {var_name}: {n_placed:,} cells placed"
                    f" ({n_unmatched:,} unmatched)"
                )

            print()

        n_static = len(static_names)
        n_admin = len(admin_names)
        n_total = (
            n_ucdp + n_acled + n_ghspop + n_ghsbuilts
            + n_vdem + n_shdi + n_static + n_admin
        )
        all_features = (
            ucdp_features + acled_features + ghspop_features
            + ghsbuilts_features + vdem_features + shdi_features
            + static_names + admin_names
        )
        agg_type_map = get_feature_agg_type_map()
        feature_agg_types = [agg_type_map[f] for f in all_features]
        unit_map = get_feature_unit_map()
        feature_units = [unit_map[f] for f in all_features]

        print(
            f"Assembling [T={n_t}, H={n_h}, "
            f"W={n_w}, F={n_total}]..."
        )
        dtype = np.dtype(config.output_dtype)
        bytes_per_element = dtype.itemsize
        print(
            f"  Size: "
            f"{n_t * n_h * n_w * n_total * bytes_per_element / 1e9:.1f} GB"
        )

        # Allocate output as memory-mapped file to avoid OOM on
        # servers with limited RAM. Writes go directly to disk;
        # peak memory is ~150 MB instead of 4.6 GB.
        config.output_dir.mkdir(parents=True, exist_ok=True)
        output_path = config.output_dir / "grid.npy"
        tmp_path = config.output_dir / "grid.npy.tmp"

        # Pre-flight disk space check (C-105)
        expected_bytes = (
            n_t * n_h * n_w * n_total * bytes_per_element
        )
        free_bytes = shutil.disk_usage(config.output_dir).free
        if free_bytes < expected_bytes * config.disk_space_margin:
            margin = config.disk_space_margin
            print(
                f"FAIL: insufficient disk space "
                f"({free_bytes / 1e9:.1f} GB free, "
                f"need {expected_bytes * margin / 1e9:.1f} GB)"
            )
            return 1

        try:
            assembled = np.lib.format.open_memmap(
                str(tmp_path),
                mode="w+",
                dtype=dtype,
                shape=(n_t, n_h, n_w, n_total),
            )

            # Copy UCDP channels through UCDP's last complete month only.
            # After it the grid holds only events that end later than the
            # update that delivered them; they come back with the next .9
            # update (ADR-052, amendment of 2026-12-13). Those months stay
            # zero, as the new file starts, like every source's months
            # outside its coverage (ADR-047).
            keep = ucdp_bound_idx + 1
            assembled[:keep, :, :, :n_ucdp] = ucdp_grid[:keep]
            n_dropped = int(np.count_nonzero(ucdp_grid[keep:]))
            del ucdp_grid  # free memory
            print(
                f"Left out {n_dropped} UCDP values after the last complete "
                f"month"
            )

            # Copy ACLED channels through ACLED's last complete month only
            # (ADR-052, amendment of 2026-12-15). The months after it hold
            # weeks ACLED has delivered in part or not at all; they stay
            # zero, as the new file starts.
            if acled_grid is not None:
                acled_end = min(
                    acled_offset + acled_grid.shape[0], acled_bound_idx + 1,
                )
                acled_keep = acled_end - acled_offset
                assembled[
                    acled_offset:acled_end,
                    :, :,
                    n_ucdp:n_ucdp + n_acled,
                ] = acled_grid[:acled_keep]
                n_acled_dropped = int(np.count_nonzero(acled_grid[acled_keep:]))
                del acled_grid
                print(
                    f"Left out {n_acled_dropped} ACLED values after the "
                    f"last complete month"
                )

            # Copy GHS-POP channels (temporal slice, rest stays zero)
            if ghspop_grid is not None:
                ghspop_end = ghspop_offset + ghspop_grid.shape[0]
                ch_ghspop = n_ucdp + n_acled
                assembled[
                    ghspop_offset:ghspop_end,
                    :, :,
                    ch_ghspop:ch_ghspop + n_ghspop,
                ] = ghspop_grid
                del ghspop_grid

            # Copy GHS-BUILT-S channels (temporal slice, rest stays zero)
            if ghsbuilts_grid is not None:
                ghsbuilts_end = (
                    ghsbuilts_offset + ghsbuilts_grid.shape[0]
                )
                ch_ghsbuilts = n_ucdp + n_acled + n_ghspop
                assembled[
                    ghsbuilts_offset:ghsbuilts_end,
                    :, :,
                    ch_ghsbuilts:ch_ghsbuilts + n_ghsbuilts,
                ] = ghsbuilts_grid
                del ghsbuilts_grid

            # Copy V-Dem channels (temporal slice, rest stays zero)
            if vdem_grid is not None:
                vdem_end = vdem_offset + vdem_grid.shape[0]
                ch_vdem = (
                    n_ucdp + n_acled + n_ghspop + n_ghsbuilts
                )
                assembled[
                    vdem_offset:vdem_end,
                    :, :,
                    ch_vdem:ch_vdem + n_vdem,
                ] = vdem_grid
                del vdem_grid

            # Copy SHDI channels (temporal slice, rest stays zero)
            if shdi_grid is not None:
                shdi_end = shdi_offset + shdi_grid.shape[0]
                ch_shdi = (
                    n_ucdp + n_acled + n_ghspop + n_ghsbuilts
                    + n_vdem
                )
                assembled[
                    shdi_offset:shdi_end,
                    :, :,
                    ch_shdi:ch_shdi + n_shdi,
                ] = shdi_grid
                del shdi_grid

            # Fill static channels (broadcast in-place)
            ch_static = (
                n_ucdp + n_acled + n_ghspop + n_ghsbuilts
                + n_vdem + n_shdi
            )
            for i, spatial in enumerate(static_spatial):
                assembled[:, :, :, ch_static + i] = spatial

            del static_spatial  # free memory

            # Fill admin channels (broadcast in-place)
            ch_admin = ch_static + n_static
            for i, spatial in enumerate(admin_spatial):
                assembled[:, :, :, ch_admin + i] = spatial

            del admin_spatial  # free memory

            print(f"Assembled shape: {assembled.shape}")
            print(f"  [T={assembled.shape[0]}, "
                  f"H={assembled.shape[1]}, "
                  f"W={assembled.shape[2]}, "
                  f"F={assembled.shape[3]}]")
            print(f"Features ({len(all_features)}):")
            for i, name in enumerate(all_features):
                print(f"  {i:2d}: {name}")

            # Flush mmap to disk, then atomic rename (C-105)
            assembled.flush()
            del assembled  # release mmap before rename
            os.rename(str(tmp_path), str(output_path))
        except BaseException:
            if tmp_path.exists():
                tmp_path.unlink()
            raise
        np.save(config.output_dir / "pgids.npy", pgids)
        np.save(config.output_dir / "time_steps.npy", time_steps)
        (config.output_dir / "feature_names.json").write_text(
            json.dumps(all_features)
        )
        (config.output_dir / "feature_agg_types.json").write_text(
            json.dumps(feature_agg_types)
        )
        (config.output_dir / "feature_units.json").write_text(
            json.dumps(feature_units)
        )

        # Provenance
        output_digest = compute_file_digest(
            config.output_dir / "grid.npy"
        )
        ucdp_digest = compute_file_digest(grid_path)
        acled_digest = (
            compute_file_digest(config.acled_grid_dir / "grid.npy")
            if has_acled else None
        )
        ghspop_digest = (
            compute_file_digest(config.ghspop_grid_dir / "grid.npy")
            if has_ghspop else None
        )
        ghsbuilts_digest = (
            compute_file_digest(config.ghsbuilts_grid_dir / "grid.npy")
            if has_ghsbuilts else None
        )
        vdem_digest = vdem_grid_digest
        shdi_digest = (
            compute_file_digest(config.shdi_grid_dir / "grid.npy")
            if has_shdi else None
        )

        static_digest = _composite_parquet_digest(config.static_dir)
        admin_digest = (
            _composite_parquet_digest(config.admin_dir)
            if has_admin else None
        )

        # Data boundaries
        from datafactory_priogrid import to_views_month_id

        # ACLED data boundary
        last_valid_acled_month_id: int | None = None
        first_valid_acled_month_id: int | None = None
        if has_acled:
            acled_ts = np.load(config.acled_grid_dir / "time_steps.npy")
            first_valid_acled_month_id = int(
                to_views_month_id(acled_ts[0])
            )
            # Declared from the delivered-through date, not searched for:
            # the last month holding any ACLED value is a month delivered
            # in part (ADR-052, amendment of 2026-12-15).
            last_valid_acled_month_id = acled_last_complete_month
            print(f"Last valid ACLED month: {last_valid_acled_month_id}")
            print(
                f"First valid ACLED month: "
                f"{first_valid_acled_month_id} ({acled_ts[0]})"
            )

        # GHS-POP data boundary
        last_valid_ghspop_month_id: int | None = None
        first_valid_ghspop_month_id: int | None = None
        if has_ghspop:
            ghspop_grid_ro = np.load(
                config.ghspop_grid_dir / "grid.npy", mmap_mode="r",
            )
            ghspop_ts = np.load(
                config.ghspop_grid_dir / "time_steps.npy",
            )
            first_valid_ghspop_month_id = int(
                to_views_month_id(ghspop_ts[0])
            )
            ghspop_has_data = ghspop_grid_ro.sum(axis=(1, 2, 3)) > 0
            ghspop_valid = np.where(ghspop_has_data)[0]
            if len(ghspop_valid) > 0:
                ghspop_last = int(ghspop_valid[-1])
                ghspop_last_dt = ghspop_ts[ghspop_last]
                last_valid_ghspop_month_id = int(
                    to_views_month_id(ghspop_last_dt)
                )
                print(
                    f"Last valid GHS-POP month: "
                    f"{last_valid_ghspop_month_id} "
                    f"({ghspop_last_dt})"
                )
            print(
                f"First valid GHS-POP month: "
                f"{first_valid_ghspop_month_id} ({ghspop_ts[0]})"
            )
            del ghspop_grid_ro

        # GHS-BUILT-S data boundary
        last_valid_ghsbuilts_month_id: int | None = None
        first_valid_ghsbuilts_month_id: int | None = None
        if has_ghsbuilts:
            ghsbuilts_grid_ro = np.load(
                config.ghsbuilts_grid_dir / "grid.npy",
                mmap_mode="r",
            )
            ghsbuilts_ts = np.load(
                config.ghsbuilts_grid_dir / "time_steps.npy",
            )
            first_valid_ghsbuilts_month_id = int(
                to_views_month_id(ghsbuilts_ts[0])
            )
            ghsbuilts_has_data = (
                ghsbuilts_grid_ro.sum(axis=(1, 2, 3)) > 0
            )
            ghsbuilts_valid = np.where(ghsbuilts_has_data)[0]
            if len(ghsbuilts_valid) > 0:
                ghsbuilts_last = int(ghsbuilts_valid[-1])
                ghsbuilts_last_dt = ghsbuilts_ts[ghsbuilts_last]
                last_valid_ghsbuilts_month_id = int(
                    to_views_month_id(ghsbuilts_last_dt)
                )
                print(
                    f"Last valid GHS-BUILT-S month: "
                    f"{last_valid_ghsbuilts_month_id} "
                    f"({ghsbuilts_last_dt})"
                )
            print(
                f"First valid GHS-BUILT-S month: "
                f"{first_valid_ghsbuilts_month_id} "
                f"({ghsbuilts_ts[0]})"
            )
            del ghsbuilts_grid_ro

        # V-Dem data boundary
        last_valid_vdem_month_id: int | None = None
        first_valid_vdem_month_id: int | None = None
        if has_vdem:
            vdem_ts = np.load(
                config.vdem_grid_dir / "time_steps.npy",
            )
            first_valid_vdem_month_id = int(
                to_views_month_id(vdem_ts[0])
            )
            # Observed months, from the age, found before writing.
            vdem_valid = vdem_observed
            if len(vdem_valid) > 0:
                vdem_last = int(vdem_valid[-1])
                vdem_last_dt = vdem_ts[vdem_last]
                last_valid_vdem_month_id = int(
                    to_views_month_id(vdem_last_dt)
                )
                print(
                    f"Last valid V-Dem month: "
                    f"{last_valid_vdem_month_id} "
                    f"({vdem_last_dt})"
                )
            print(
                f"First valid V-Dem month: "
                f"{first_valid_vdem_month_id} ({vdem_ts[0]})"
            )

        # SHDI data boundary
        last_valid_shdi_month_id: int | None = None
        first_valid_shdi_month_id: int | None = None
        if has_shdi:
            shdi_grid_ro = np.load(
                config.shdi_grid_dir / "grid.npy",
                mmap_mode="r",
            )
            shdi_ts = np.load(
                config.shdi_grid_dir / "time_steps.npy",
            )
            first_valid_shdi_month_id = int(
                to_views_month_id(shdi_ts[0])
            )
            shdi_has_data = np.nansum(
                shdi_grid_ro, axis=(1, 2, 3),
            ) > 0
            shdi_valid = np.where(shdi_has_data)[0]
            if len(shdi_valid) > 0:
                shdi_last = int(shdi_valid[-1])
                shdi_last_dt = shdi_ts[shdi_last]
                last_valid_shdi_month_id = int(
                    to_views_month_id(shdi_last_dt)
                )
                print(
                    f"Last valid SHDI month: "
                    f"{last_valid_shdi_month_id} "
                    f"({shdi_last_dt})"
                )
            print(
                f"First valid SHDI month: "
                f"{first_valid_shdi_month_id} ({shdi_ts[0]})"
            )
            del shdi_grid_ro

        provenance = {
            "sources": {
                "ucdp_grid": str(grid_path),
                "ucdp_digest": ucdp_digest,
                "ucdp_viewpoint": ucdp_viewpoint,
                "ucdp_viewpoint_digest": ucdp_viewpoint_digest,
                "ucdp_bound_digest": ucdp_bound_digest,
                "feature_declarations_digest": feature_declarations_digest,
                "acled_grid": (
                    str(config.acled_grid_dir / "grid.npy")
                    if has_acled else None
                ),
                "acled_digest": acled_digest,
                "acled_viewpoint": acled_viewpoint,
                "acled_viewpoint_digest": acled_viewpoint_digest,
                "acled_bound_digest": acled_bound_digest,
                "acled_features": acled_features or None,
                "acled_temporal_offset": (
                    acled_offset if has_acled else None
                ),
                "ghspop_grid": (
                    str(config.ghspop_grid_dir / "grid.npy")
                    if has_ghspop else None
                ),
                "ghspop_digest": ghspop_digest,
                "ghspop_features": ghspop_features or None,
                "ghspop_temporal_offset": (
                    ghspop_offset if has_ghspop else None
                ),
                "ghsbuilts_grid": (
                    str(config.ghsbuilts_grid_dir / "grid.npy")
                    if has_ghsbuilts else None
                ),
                "ghsbuilts_digest": ghsbuilts_digest,
                "ghsbuilts_features": ghsbuilts_features or None,
                "ghsbuilts_temporal_offset": (
                    ghsbuilts_offset if has_ghsbuilts else None
                ),
                "vdem_grid": (
                    str(config.vdem_grid_dir / "grid.npy")
                    if has_vdem else None
                ),
                "vdem_digest": vdem_digest,
                "vdem_viewpoint": vdem_viewpoint,
                "vdem_viewpoint_digest": vdem_viewpoint_digest,
                "vdem_features": vdem_features or None,
                "vdem_temporal_offset": (
                    vdem_offset if has_vdem else None
                ),
                "shdi_grid": (
                    str(config.shdi_grid_dir / "grid.npy")
                    if has_shdi else None
                ),
                "shdi_digest": shdi_digest,
                "shdi_features": shdi_features or None,
                "shdi_temporal_offset": (
                    shdi_offset if has_shdi else None
                ),
                "static_dir": str(config.static_dir),
                "static_digest": static_digest,
                "static_variables": static_names,
                "admin_dir": str(config.admin_dir),
                "admin_digest": admin_digest,
                "admin_variables": admin_names,
            },
            "output_shape": [n_t, n_h, n_w, n_total],
            "n_features": len(all_features),
            "feature_names": all_features,
            "feature_agg_types": feature_agg_types,
            "feature_units": feature_units,
            "output_digest": output_digest,
        }
        # UCDP's bound, declared from the update names rather than searched
        # for (ADR-052, amendment of 2026-12-13, #748). The export
        # publishes this value; it does not search again.
        provenance["last_valid_month_id"] = ucdp_last_complete_month
        if last_valid_acled_month_id is not None:
            provenance["last_valid_acled_month_id"] = (
                last_valid_acled_month_id
            )
        if first_valid_acled_month_id is not None:
            provenance["first_valid_acled_month_id"] = (
                first_valid_acled_month_id
            )
        if acled_through is not None:
            provenance["acled_delivered_through"] = acled_through.isoformat()
        if last_valid_ghspop_month_id is not None:
            provenance["last_valid_ghspop_month_id"] = (
                last_valid_ghspop_month_id
            )
        if first_valid_ghspop_month_id is not None:
            provenance["first_valid_ghspop_month_id"] = (
                first_valid_ghspop_month_id
            )
        if last_valid_ghsbuilts_month_id is not None:
            provenance["last_valid_ghsbuilts_month_id"] = (
                last_valid_ghsbuilts_month_id
            )
        if first_valid_ghsbuilts_month_id is not None:
            provenance["first_valid_ghsbuilts_month_id"] = (
                first_valid_ghsbuilts_month_id
            )
        if last_valid_vdem_month_id is not None:
            provenance["last_valid_vdem_month_id"] = (
                last_valid_vdem_month_id
            )
        if first_valid_vdem_month_id is not None:
            provenance["first_valid_vdem_month_id"] = (
                first_valid_vdem_month_id
            )
        if last_valid_shdi_month_id is not None:
            provenance["last_valid_shdi_month_id"] = (
                last_valid_shdi_month_id
            )
        if first_valid_shdi_month_id is not None:
            provenance["first_valid_shdi_month_id"] = (
                first_valid_shdi_month_id
            )
        (config.output_dir / "provenance.json").write_text(
            json.dumps(provenance, indent=2)
        )

        input_digests = {
            k: v for k, v in provenance["sources"].items()
            if k.endswith("_digest") and v is not None
        }
        append_ledger_entry(config.output_dir / "ledger.jsonl", {
            "stage": "assembly",
            "outcome": "success",
            "output_digest": output_digest,
            "input_digests": input_digests,
            "ledger_version": LEDGER_VERSION,
            "digest_algorithm": DIGEST_SCHEME,
        })
        _ledger_written = True

        # Signal that derived artifacts (zarr, consumer parquet) need
        # re-export. Export scripts clear this after success (C-253).
        sentinel = config.output_dir / ".exports_required"
        sentinel.write_text(json.dumps({
            "grid_digest": output_digest,
            "assembled_at": provenance.get(
                "assembled_at",
                datetime.now(tz=UTC).isoformat(),
            ),
        }))

        elapsed = time.monotonic() - t0
        size_gb = (config.output_dir / "grid.npy").stat().st_size / 1e9
        print()
        print(f"Output: {config.output_dir / 'grid.npy'}")
        print(f"Size: {size_gb:.1f} GB")
        print(f"Digest: {output_digest}")
        print(f"Time: {elapsed:.1f}s")
        print("PASS")
        return 0
    finally:
        if not _ledger_written:
            with contextlib.suppress(Exception):
                append_ledger_entry(_ledger_path, {
                    "stage": "assembly",
                    "outcome": "failed",
                    "ledger_version": LEDGER_VERSION,
                    "digest_algorithm": DIGEST_SCHEME,
                })


if __name__ == "__main__":
    sys.exit(main())
