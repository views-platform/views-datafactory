# datafactory_viewpoint -- Architecture

## Purpose

Opinionated, versioned, rebuildable materialized views over consolidated event stores. Each viewpoint applies explicit survivorship rules, temporal distribution strategies, and uncertainty handling to produce a single perspective on the data. Multiple viewpoints coexist over the same consolidated base. This implements the golden record concept from master data management (ADR-014). This is a Layer 3 package in the dependency DAG (ADR-012).

## Responsibility Boundary

**Owns:**
- Survivorship rules (which version of an event wins when sources disagree — `annual_wins`, `dot9_wins`)
- Temporal distribution (how summary events spanning multiple months are spread — `even_split`, `ceil_split`)
- Event filtering (priogrid_gid, type_of_violence, where_prec — configurable per viewpoint)
- Field selection (which fields from the consolidated store propagate to the viewpoint)
- Month assignment (whether `date_start` or `date_end` determines the event's month)
- Named profiles — pre-configured strategy + filter combinations (`production_parity`, etc.)
- Viewpoint configuration versioning

**Does NOT own:**
- Data fetching or harvesting (datafactory_harvester — Layer 1)
- Raw snapshot consolidation (datafactory_consolidation — Layer 2)
- Grid placement or aggregation (datafactory_compilation — Layer 4)
- Output format decisions (datafactory_compilation — Layer 4)

## Dependency Rules

**May import:** `datafactory_provenance`
**Reads filesystem output of:** `datafactory_consolidation` (consolidated event store)
**Must never import:** `datafactory_priogrid`, `datafactory_harvester`, `datafactory_consolidation`, `datafactory_compilation`, or any consumer

## Package Structure

```
datafactory_viewpoint/
    __init__.py                    # Public API: ViewpointConfig, ViewpointResult, registry
    ARCHITECTURE.md                # This file
    viewpoint_config.py            # Frozen config: strategies, filters, version tag
    viewpoint_result.py            # Frozen result dataclass
    survivorship.py                # Strategy registry: annual_wins, dot9_wins
    temporal_distribution.py       # Strategy registry: even_split, ceil_split
    profiles.py                    # Named presets: production_parity, etc.
    raster_io.py                   # GeoTIFF raster I/O: read, reproject, aggregate to PRIO-GRID
    temporal.py                    # Temporal interpolation for epoch-based raster sources
    builders/
        __init__.py                # Registry: register_builder, build_viewpoint
        ucdp_v1.py                 # UCDP viewpoint builder (survivorship + distribution + filters)
        acled_v1.py                # ACLED viewpoint builder (event type filter + aggregation)
        ghspop_v1.py               # GHS-POP viewpoint builder (raster spatial agg + temporal interp)
        ghsbuilts_v1.py            # GHS-BUILT-S viewpoint builder (raster spatial agg + temporal interp)
```

## Key Concepts

| Concept | Description |
|---------|-------------|
| Viewpoint | An opinionated materialized view: one perspective on consolidated data, produced by explicit rules |
| Builder | Source-specific function that reads a consolidated store and writes a viewpoint Parquet |
| Survivorship strategy | Pluggable rule for choosing between versions of the same event (decorator-registered, OCP) |
| Temporal distribution strategy | Pluggable rule for distributing summary events across months (decorator-registered, OCP) |
| ViewpointConfig | Frozen dataclass declaring which strategies to apply, which fields to select, which version tag |

## Invariants

- **Rebuildable:** A viewpoint can be deleted and rebuilt from the consolidated store at any time. This is normal operation, not error recovery.
- **Pure function:** Output = f(consolidated store, configuration). No hidden state.
- **Versioned:** Each viewpoint configuration has a version tag. Multiple versions coexist.
- **Provenance:** Every build writes a ledger entry: consolidated store digest + config version → output digest.
- **Self-declaring output:** The UCDP and ACLED builders write what shaped the output into the parquet's own schema metadata, through `with_declaration` — the selection choices and the UCDP versions the kept rows came from, or for ACLED the most recent fetch. Compilation reads it from the same file it compiles, so the declaration cannot go missing or describe another file. It is the only route by which these facts reach the published store (ADR-054 §2).
- **Fail-loud:** Build failures are logged and raised (ADR-008). No silent fallbacks.
- **No data invention:** A viewpoint must not contain information absent from the consolidated store.
