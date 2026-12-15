# Class Intent Contract: load_dataset

**Status:** Active
**Owner:** Simon Polichinel von der Maase
**Last reviewed:** 2026-12-14
**Related ADRs:** ADR-050 (consumer contract), ADR-047 (temporal anchor), ADR-048 (feature aggregation types), ADR-018 (bounded staleness), ADR-026 (credentials), ADR-011 (fail-loud), ADR-058 (events belong to the country of their coordinates)

> **Why this contract was missing until now.** `load_dataset` is the primary consumer
> entry point and the surface ADR-050 declares a public contract, yet the base-docs audit
> (2026-08-02) found it had no CIC while 32 config dataclasses did. ADR-006 requires a
> contract for anything that "produces compiled output that downstream models consume" —
> this qualifies twice over. The CICs had been written for the classes that were easy to
> describe, not the ones most depended upon.

---

## 1. Purpose

> Loads a subset of the assembled PRIO-GRID by region, time range, and feature selection,
> and returns it in one of three declared output formats. This is the function downstream
> models call; everything else in this repository exists to make its output correct.

---

## 2. Non-Goals (Explicit Exclusions)

- **Does not transform.** No lags, no rolling windows, no spatial neighbourhood features,
  no normalisation. Feature engineering is a modelling concern and lives downstream
  (see the deliberate xfail in `tests/test_falsification_viewser_replacement.py`).
- **Does not impute.** Missing data stays missing. A `NaN` means the source had no value
  for that cell-month, and the consumer decides what that means.
- **Does not write.** Read-only. It never mutates the store, the ledger, or any cache.
- **Does not own the byte layout.** `FeatureFrame`'s in-memory layout belongs to
  views-frames; this repository owns the *query vocabulary* and hosts the conformance
  fixture (ADR-050).
- **Does not authenticate on the caller's behalf beyond resolution.** It resolves
  credentials via the documented order; it does not prompt, cache, or store them.

---

## 3. Responsibilities and Guarantees

1. **Format is declared, not inferred.** `output_format` must be a member of
   `OutputFormat` (`feature_frame`, `dataframe`, `country_month`). An unknown value raises
   `ValueError` listing the valid set — it never guesses.
2. **Subsetting is applied before materialisation for zarr.** Time range and feature
   selection are pushed into the zarr read so a remote store is not downloaded in full to
   return a slice.
3. **Coverage is announced, not silently padded.** Requesting months beyond the last
   observed data, or before a source's first coverage, emits a `UserWarning` naming the
   months and the source. Zeros that are absence-of-data are never presented as
   observation (ADR-047).
4. **Aggregation respects declared types.** `country_month` sums extensive features and
   refuses to sum intensive ones, using `feature_agg_types` from provenance rather than
   inferring from the feature name (ADR-048, ADR-003).
5. **`gaul0_code` is auto-included** when `country_month` is requested with an explicit
   feature list, because the aggregation cannot be performed without it.
6. **A country's event totals are counted from events, not summed over cells** (ADR-058).
   For `country_month` on a store of `contract_version` 1.2.0 or later, the features the
   store's reference set names as event columns (`index.json`, `event_columns.columns`)
   are taken from its `country_month.csv`: each event counts for the country its own
   coordinates lie in, whatever the label of its cell and whatever the region. The rows
   stay those of the grid: every month and every country with a cell in the region. A
   country with events and no cell is in the served table only. Features of cell sources
   are still summed over the region's cells.
7. **The reference set must belong to the store.** It is read from `reference_dir`, or
   from `reference/` beside the store. The store's `contract_version`, `build_commit` and
   `source_digest` (the digest of its data) must equal those in the set's `index.json`:
   the commit names the code, and the same code writes a new store every month.
   `FileNotFoundError` if the set cannot be read, `PermissionError` on refused
   credentials; `ValueError` if the three differ, if the set names no event columns, if
   the table repeats a row or has an empty event value, or if a row of the output has no
   row in the table. For such a store the reader returns event counts or fails.
8. **An older store says what it gives, and nothing else counts as older.** Exactly three
   cases give sums over cells by label, with a `UserWarning`: a directory of npy files; a
   zarr store whose metadata was read and holds no `contract_version`; and a version below
   1.2.0. A store whose metadata cannot be read, whose version is not of the form 1.2.0,
   or which is 1.2.0 or later and lacks `build_commit` or `source_digest`, is refused.
9. **A regional request does not cut a country's event total.** A region made of cells
   (`africa_me_legacy`, `africa_me_gaul`) can hold a few cells of a country; its row then
   has the whole country's events beside sums over those few cells.

---

## 4. Inputs and Assumptions

| Parameter | Contract |
|---|---|
| `region` | Predefined region, `"global"`, `"land"`, or a GAUL country name. Unknown values raise. |
| `start` / `end` | `"YYYY"`, `"YYYY-MM"`, `"YYYY-MM-DD"`, VIEWS `month_id` int, or `None` for the dataset bound. Inclusive. |
| `features` | Feature names; `None` means all. An unknown name raises `ValueError` listing what is available. |
| `output_format` | Must be an `OutputFormat` value. |
| `data_dir` | A `Path` to an npy directory, or a string path/URL ending `.zarr`. |
| `reference_dir` | Where the store's reference set is, for `country_month`. Default: `reference/` beside the store, where the producer serves it. With `storage_options` given, the same options go to the reference files, on whatever host `reference_dir` names; without, netrc is looked up for that host. Added with ADR-058 (#785). |
| `storage_options` | fsspec options for **remote** stores. Added v1.10.0 (#394) so a new data source can bring its own credentials instead of waiting on a netrc entry on our server. |
| `month_id_epoch` | Defaults to 1980 (VIEWS convention). |

**Assumption:** the assembled grid exists and carries provenance. A store without
`last_valid_month_id` / `first_valid_month_ids` degrades the coverage warnings to silence,
which is why assembly writes them (ADR-047).

### `storage_options` — the non-obvious rule

Passing `storage_options` for a **local** path is an error in xarray, not a no-op. The
implementation therefore resolves to `None` for local stores regardless of what the caller
passed, and only forwards options for remote ones. This was found by a test before the code
shipped: an earlier version forwarded them unconditionally and turned every local zarr read
into a `FileNotFoundError`.

---

## 5. Outputs and Side Effects

- Returns `FeatureFrame` (default), `pandas.DataFrame`, or a country-month `DataFrame`.
- **pandas is an optional extra.** The `dataframe` and `country_month` formats require it.
  Importing this module does not import pandas (guarded by
  `tests/test_import_purity.py`, which probes in a subprocess because an in-process
  assertion is meaningless once pytest has loaded the module).
- Side effects: log lines and `UserWarning`s. Nothing else.

---

## 6. Failure Modes and Loudness

| Condition | Behaviour |
|---|---|
| Unknown `output_format` | `ValueError` with the valid set — loud |
| Unknown feature name | `ValueError` listing available features — loud |
| Unknown region | `ValueError` — loud |
| Missing store / unreadable path | `FileNotFoundError` — loud |
| Requested range exceeds observed data | `UserWarning`, returns zeros for the excess — **loud but not fatal** |
| Requested range precedes a source's coverage | `UserWarning` naming source and months — loud but not fatal |
| `country_month`: the store's metadata or reference set unreadable | `FileNotFoundError` naming the file and the HTTP status when known; `PermissionError` on 401. The underlying error is not chained, because it repeats the URL with its credentials — loud |
| `country_month`: reference set of another store, or without event columns | `ValueError` — loud |
| `country_month` on a store older than 1.2.0 or an npy directory | `UserWarning`; event features are sums over cells by label — **loud but not fatal** |
| `country_month` for a whole-world region (`global`, `land`, `land_gaul`): countries with events in the months and event features read have no cell on the grid | `UserWarning` naming them (code and name; the first ten, then how many more) with one total per event feature for all of them together; no row is added — **loud but not fatal**. For a smaller region nothing is said |
| `country_month`: the reference set lists its countries without cells in another form than code to name | `ValueError` — loud |
| Remote store unreachable / 401 | Underlying transport error, with credentials redacted from the message (`datafactory_http.retry`) |

The warning cases are deliberately not exceptions: a consumer may legitimately want a
window that overhangs coverage, an older store, or the world's rows without the countries
that have no cell. What is forbidden is *silence* (ADR-011). A caller that turns warnings
into errors gets an exception from each of them; all but the older-store warning are
raised after the grid has been read.

---

## 7. Boundaries and Interactions

- **Upstream:** the assembled grid written by `scripts/assemble_grid.py`.
- **Downstream:** views-models training scripts; views-pipeline-core.
- **Sibling:** `views-frames` owns `FeatureFrame`; this function constructs one but does
  not define its layout.
- **Credentials:** netrc for the data server, resolved per ADR-026; `storage_options` is
  the caller-supplied alternative.

---

## 8. Examples of Correct Usage

```python
from datafactory_query import load_dataset

ff = load_dataset(region="africa_me", start="2020-01", end="2023-12")

df = load_dataset(region="Ethiopia", start=2020, output_format="country_month")

remote = load_dataset(
    data_dir="https://example.org/grid.zarr",
    storage_options={"client_kwargs": {"headers": {"Authorization": "Bearer ..."}}},
)
```

---

## 9. Examples of Incorrect Usage

```python
# WRONG — format guessed from a string that is not in the vocabulary
load_dataset(output_format="pandas")        # ValueError; use "dataframe"

# WRONG — storage_options on a local path; xarray rejects them
load_dataset(data_dir=Path("data/assembled"),
             storage_options={"anon": True})  # ignored by design, not honoured

# WRONG — treating zeros beyond coverage as observed
ff = load_dataset(end="2030-12")            # warns; the tail is padding, not data
```

---

## 10. Test Alignment

| Guarantee | Test |
|---|---|
| Format vocabulary is closed | `tests/test_query.py` |
| `storage_options` seam, local vs remote | `tests/test_query.py::TestStorageOptionsSeam` |
| Coverage warnings fire | `tests/test_query.py`, `tests/test_falsification_staleness.py` |
| Aggregation type respected | `tests/test_country_month.py` |
| Country event totals come from the served table; every refusal | `tests/test_event_counts.py`, `tests/test_event_counts_wiring.py`, `tests/test_synthetic_pipeline.py` |
| pandas not imported at rest | `tests/test_import_purity.py` (subprocess) |
| Contract version / vocabulary | `tests/test_output_format.py` |

---

## End of Contract
