# Region definitions

The cell lists and country lists behind the served `reference/` set. They are
inputs to `scripts/export_reference_data.py`, which the monthly run executes
after the zarr export. That script reads them from here, not from the Python
package, so the served files do not depend on anything a consumer installs
(ADR-054 §3).

| file | what it is | written by |
|---|---|---|
| `regions.toml` | **which cells each served region and each aggregate table contains** (ADR-057): base sets, regions written from them with `and` / `or`, and the region each table adds up. The code reads it; no cell set is written in the code. | by hand; a change is a contract change |
| `land_pgids.json` | every PRIO-GRID cell with land, as PRIO-GRID defines it: from CShapes, independent states only, so Antarctica, Greenland and non-state territories are absent (#668) | PRIO-GRID's `landarea` variable |
| `land_gaul_pgids.json` | land cells that GAUL 2024 gives a country. The served `land_gaul` is computed from `regions.toml`; this list is kept for the package's copy, and the export refuses to run if the two differ | `scripts/generate_land_gaul_region.py` |
| `africa_me_legacy_pgids.json` | Africa and the Middle East, as viewser served it | extracted once from viewser |
| `africa_me_gaul_pgids.json` | the legacy set, keeping only cells with a country | `scripts/generate_africa_me_gaul_region.py` |
| `macro_regions.json` | which countries each macro-region names | by hand; mirrors `REGIONS` in `datafactory_query.regions` |

**Two copies until the reader package is deleted.** `src/datafactory_query/`
holds the same four cell lists, and `datafactory_query.regions` holds the same
country lists, because installed consumers still read them there. A test keeps
the copies identical. When ADR-054 part 3 deletes the package, the package
copies go and these remain.
