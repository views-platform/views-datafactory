# Class Intent Contract: ViewpointConfig

**Status:** Active
**Owner:** Simon Polichinel von der Maase
**Last reviewed:** 2026-06-28
**Related ADRs:** ADR-009, ADR-014, ADR-016, ADR-023, ADR-049

---

## 1. Purpose

> Immutable configuration declaring which strategies and filters to apply when building a viewpoint from a consolidated event store.

Combines strategy selection (survivorship, temporal distribution, spatial distribution), event filtering (priogrid_gid, type_of_violence, where_prec), version tagging, and I/O paths into a single frozen config. Strategy names are validated against the strategy registries at config time.

---

## 2. Non-Goals (Explicit Exclusions)

- This class does **not** validate that `consolidated_path` exists (the file may not exist yet)
- This class does **not** perform any I/O, building, or transformation
- This class does **not** know about specific data sources (UCDP, ACLED, etc.)
- This class does **not** define strategies — it references them by name
- This class does **not** know about profiles — profiles create instances of this class

---

## 3. Responsibilities and Guarantees

- Guarantees immutability (frozen dataclass)
- Guarantees `version` is non-empty
- Guarantees `survivorship_strategy` is a registered strategy name
- Guarantees `distribution_strategy` is a registered strategy name
- Guarantees `spatial_distribution_strategy` is a registered spatial distribution strategy name
- Guarantees all strategies in `source_distribution_map` values are registered distribution strategy names
- All guarantees enforced via `__post_init__` validation

---

## 4. Inputs and Assumptions

- `consolidated_path`: Path, input consolidated event store (no default)
- `output_path`: Path, viewpoint output location (default: `data/viewpoint/ucdp_v1.parquet`)
- `ledger_path`: Path, provenance ledger (default: `provenance/viewpoint/ucdp_v1_ledger.jsonl`)
- `survivorship_strategy`: str, must be registered (default: `"annual_wins"`)
- `distribution_strategy`: str, must be registered (default: `"even_split"`)
- `spatial_distribution_strategy`: str, must be registered (default: `"proportional"`)
- `gaul1_crosswalk_path`: Path, GAUL admin-1 crosswalk for spatial distribution (default: `data/raw/gaul_admin/gaul1_code.parquet`)
- `gaul0_crosswalk_path`: Path, GAUL country crosswalk for spatial distribution (default: `data/raw/gaul_admin/gaul0_code.parquet`)
- `event_units_path`: Path | None, the table of each coordinate's own GAUL country and admin-1 unit written by `generate_event_units.py` (ADR-058). When set, every output row carries `unit_gaul0_code` and `unit_gaul1_code`, and a coordinate the table does not hold stops the build (default: `None`)
- `filter_stale_versions`: bool, controls stale-version filtering in builder (default: `True`)
- `source_distribution_map`: dict[str, str] | None, per-source-type distribution strategy overrides. Keys are source type strings, values are registered strategy names. When None, `distribution_strategy` applies uniformly. (default: `None`)
- `min_priogrid_gid`: int | None, spatial filter threshold (default: None = no filter)
- `max_type_of_violence`: int | None, violence type filter (default: None = no filter)
- `exclude_where_prec`: tuple[int, ...], precision exclusion list (default: empty)
- `version`: str, non-empty provenance tag (default: `"custom"`)

Assumptions not met cause immediate `ValueError`.

---

## 5. Outputs and Side Effects

- No side effects. Pure configuration container.
- No derived properties or computed fields.

---

## 6. Failure Modes and Loudness

- `ValueError` on empty `version`
- `ValueError` on unregistered `survivorship_strategy` (chained from `KeyError` via `from exc` for debuggability)
- `ValueError` on unregistered `distribution_strategy` (chained from `KeyError` via `from exc` for debuggability)
- `ValueError` on unregistered `spatial_distribution_strategy` (chained from `KeyError` via `from exc` for debuggability)
- `ValueError` on unregistered strategy in `source_distribution_map` values
- `AttributeError` on any attempt to mutate fields (frozen)

All failures are immediate and loud. No silent fallbacks.

---

## 7. Boundaries and Interactions

- Created directly, via `profiles.load_profile()`, or via `from_shortcuts(consolidated_path=...)`
- Consumed by viewpoint builders (e.g., `builders/ucdp_v1.py`)
- Strategy names resolved via `survivorship.get_survivorship()`, `temporal_distribution.get_distribution()`, and `spatial_distribution.get_spatial_distribution()`
- Must not depend on any other `datafactory_*` config class

---

## 8. Examples of Correct Usage

```python
cfg = ViewpointConfig(consolidated_path=Path("data/store.parquet"))
cfg = ViewpointConfig.from_shortcuts(consolidated_path=Path("data/store.parquet"))
cfg = load_profile("production_parity", Path("data/store.parquet"))
```

---

## 9. Examples of Incorrect Usage

```python
# WRONG: unregistered strategy
ViewpointConfig(
    consolidated_path=p,
    survivorship_strategy="nonexistent",
)  # ValueError

# WRONG: empty version
ViewpointConfig(consolidated_path=p, version="")  # ValueError
```

---

## 10. Test Alignment

- **Green:** Default construction, custom parameters
- **Beige:** Invalid survivorship strategy, invalid distribution strategy, empty version
- **Red:** Mutation attempt (frozen enforcement)

Tests in `tests/test_viewpoint.py`.

---

## End of Contract

This document defines the **intended meaning** of `ViewpointConfig`.

Changes to behavior that violate this intent are bugs.
Changes to intent must update this contract.
