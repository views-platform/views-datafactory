# Region definitions

The cell lists and country lists behind the served `reference/` set. They are
inputs to `scripts/export_reference_data.py`, which the monthly run executes
after the zarr export. That script reads them from here, not from the Python
package, so the served files do not depend on anything a consumer installs
(ADR-054 §3).

| file | what it is | written by |
|---|---|---|
| `land_pgids.json` | every PRIO-GRID cell with land | PRIO-GRID's `landarea` variable |
| `land_gaul_pgids.json` | land cells that GAUL 2024 gives a country | `scripts/generate_land_gaul_region.py` |
| `africa_me_legacy_pgids.json` | Africa and the Middle East, as viewser served it | extracted once from viewser |
| `africa_me_gaul_pgids.json` | the legacy set, keeping only cells with a country | `scripts/generate_africa_me_gaul_region.py` |
| `macro_regions.json` | which countries each macro-region names | by hand; mirrors `REGIONS` in `datafactory_query.regions` |

**Two copies until the reader package is deleted.** `src/datafactory_query/`
holds the same four cell lists, and `datafactory_query.regions` holds the same
country lists, because installed consumers still read them there. A test keeps
the copies identical. When ADR-054 part 3 deletes the package, the package
copies go and these remain.
