"""Helpers for running the reference-set generator in tests (#678).

Shared by tests/test_reference_data.py and the synthetic pipeline test.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "export_reference_data.py"
DEFINITIONS = ROOT / "region_definitions"
PACKAGE = ROOT / "src" / "datafactory_query"
REGION_FILES = (
    "land_pgids.json",
    "land_gaul_pgids.json",
    "africa_me_legacy_pgids.json",
    "africa_me_gaul_pgids.json",
)

# Runs the generator with the reader package made unimportable, so any
# import of it — direct or through a helper — fails the run.
_WITHOUT_THE_READER = (
    "import runpy, sys; sys.modules['datafactory_query'] = None; "
    "sys.argv = [sys.argv[1]] + sys.argv[2:]; "
    "runpy.run_path(sys.argv[0], run_name='__main__')"
)


def generator():
    """The generator as a module, for its declared constants."""
    spec = importlib.util.spec_from_file_location("_export_reference_data", SCRIPT)
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def write_gaul(gaul_dir: Path, disputed_cells: int = 4,
               rename: dict[int, str] | None = None) -> None:
    """A tiny GAUL table set on real land_gaul cells.

    Two ordinary countries, one cell with no unit, Western Sahara (167) on
    ``disputed_cells`` cells, one cell for every other named disputed unit,
    and the Kuril Islands (249) on a cell outside every served region.
    ``rename`` gives a code a different name, to test the name check.
    """
    gaul_dir.mkdir(parents=True, exist_ok=True)
    land_gaul = sorted(json.loads((DEFINITIONS / "land_gaul_pgids.json").read_text()))
    land = set(json.loads((DEFINITIONS / "land_pgids.json").read_text()))
    names = {1: "Alpha", 2: "Beta", NO_UNIT: ""}
    names.update({code: name for name, code, _ in generator().DISPUTED_UNITS})
    names.update(rename or {})
    code0 = [1] * 5 + [2] * 5 + [NO_UNIT] + [167] * disputed_cells
    code0 += [c for _, c, _ in generator().DISPUTED_UNITS if c not in (167, 249)]
    gids = land_gaul[:len(code0)]
    # The Kuril Islands on a cell that is in no served region at all.
    gids.append(next(g for g in range(1, 259201) if g not in land))
    code0.append(249)
    tables = {
        "gaul0_code": code0,
        "gaul0_name": [names[c] for c in code0],
        "iso3_code": [f"X{abs(c):02d}"[:3] for c in code0],
        "gaul1_code": [c * 10 for c in code0],
        "gaul1_name": [f"unit {c * 10}" for c in code0],
        "gaul2_code": [c * 100 for c in code0],
        "gaul2_name": [f"unit {c * 100}" for c in code0],
    }
    for name, values in tables.items():
        pd.DataFrame({"gid": gids, "value": values}).to_parquet(
            gaul_dir / f"{name}.parquet", index=False,
        )


NO_UNIT = -1


def write_store(
    store: Path,
    attrs: dict,
    definitions: Path = DEFINITIONS,
    codes: dict[int, int] | None = None,
) -> None:
    """A small zarr store with the two arrays the generator reads.

    ``pgid`` over the full grid, and a one-step ``gaul0_code`` consistent
    with ``definitions``: code 1 on every land_gaul cell, -1 elsewhere.
    ``codes`` overrides single cells.
    """
    import numpy as np
    import zarr

    land_gaul = json.loads((definitions / "land_gaul_pgids.json").read_text())
    pgid = np.arange(1, 360 * 720 + 1, dtype=np.int32).reshape(360, 720)
    code = np.full(360 * 720, -1, dtype=np.float32)
    code[np.asarray(land_gaul) - 1] = 1
    for cell, value in (codes or {}).items():
        code[cell - 1] = value
    group = zarr.open_group(str(store), mode="w")
    group.array("pgid", pgid)
    group.array("gaul0_code", code.reshape(1, 360, 720))
    group.attrs.update(attrs)
    zarr.consolidate_metadata(str(store))


def run(tmp: Path, store: Path, definitions: Path = DEFINITIONS,
        gaul: Path | None = None, out: Path | None = None,
        ) -> subprocess.CompletedProcess:
    if gaul is None:
        gaul = tmp / "gaul"
        write_gaul(gaul)
    return subprocess.run(
        [sys.executable, "-c", _WITHOUT_THE_READER, str(SCRIPT),
         "--store", str(store), "--gaul-dir", str(gaul),
         "--definitions-dir", str(definitions),
         "--output-dir", str(out or tmp / "out")],
        capture_output=True, text=True, cwd=ROOT, timeout=120,
    )
