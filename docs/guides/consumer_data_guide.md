# Consumer Data Guide

How to get conflict data from the data factory into your training script, experiment, or notebook.

---

## Which format do you need?

| You want to... | Use | Result |
|----------------|-----|--------|
| **Train a model** (purple_alien, white_ranger) | The served `grid.zarr` and the tables under `/reference/` ([Training a model](#training-a-model)) | Cell-months and country-months; each model makes its own partitions |
| **Run metric-lab experiments** | `load_dataset(output_format="feature_frame")` | FeatureFrame (numpy arrays with identifiers) |
| **Explore data interactively** | `load_dataset(output_format="dataframe")` | pandas DataFrame with MultiIndex |
| **Access from remote server** | Any of the above with `data_dir="http://..."` | Same formats, loaded over HTTP |
| **Read the served data with nothing installed from this repository** (ADR-054) | `notebooks/reading_without_installing.ipynb` | xarray Dataset and pandas tables, read with standard libraries |

---

## Quick start

### 3 lines: get a DataFrame

```python
from datafactory_query import load_dataset

df = load_dataset(
    region="africa",
    start=480,        # 2020-01 (VIEWS month_id)
    end=491,          # 2020-12
    features=["ged_sb_best"],
    output_format="dataframe",
)
```

Returns a pandas DataFrame with MultiIndex `(month_id, priogrid_gid)` and one column `ged_sb_best`.

### 3 lines: get a FeatureFrame

```python
from datafactory_query import load_dataset

ff = load_dataset(
    region="land",
    start="2020",
    end="2020",
    output_format="feature_frame",
)
```

Returns a FeatureFrame (views-frames v1.0.0) with `ff.values` (numpy array `[N, D, 1]`), `ff.identifiers` (time/unit), `ff.feature_names`. The third dimension is always 1 for datafactory output; views-frames reserves it for multi-sample scenarios (e.g., ensemble predictions).

### 3 lines: get a country-month DataFrame

```python
from datafactory_query import load_dataset

df = load_dataset(
    region="africa",
    start=480,
    end=491,
    features=["ged_sb_best"],
    output_format="country_month",
    gaul_dir="data/raw/gaul_admin",
)
```

Returns a pandas DataFrame with MultiIndex `(month_id, country_id)` where `country_id` is the GAUL admin-0 code. UCDP and ACLED features are each country's own event totals per month; population and built-up area are summed over the country's cells (see `"country_month"` under output formats).

### From the remote server

Same code, different `data_dir` — use `DEFAULT_REMOTE` (the canonical
server location) instead of typing a URL, so your code survives a future
server move:

```python
from datafactory_query.defaults import DEFAULT_REMOTE

df = load_dataset(
    region="africa",
    start=480,
    end=491,
    features=["ged_sb_best"],
    output_format="dataframe",
    data_dir=DEFAULT_REMOTE.zarr_url,
)
```

Requires `~/.netrc` credentials (see [Remote access](#remote-access) below).

---

## Training a model

A model reads the served store over HTTP and installs nothing from this repository (ADR-054); `load_dataset`, used in the quick start above, is for metric-lab and exploration work. The grid is `/grid.zarr`; the country-month and admin-1-month tables are under `/reference/` (see [Server endpoints](#server-endpoints)). Each source's first and last valid month is in the store's attributes and in `/reference/index.json`; what each source's last valid month means is under [Server endpoints](#server-endpoints).

Column names are the factory's source names, such as `ged_sb_best` and `gaul0_code`. Renaming them, if a model needs other names, is the model's work, as is splitting the months into partitions. A model that needs grid positions derives them from `priogrid_gid`:
- `row = (priogrid_gid - 1) // 720 + 1` (1-indexed, south to north)
- `col = (priogrid_gid - 1) % 720 + 1` (1-indexed, west to east)

---

## Partitions

Training scripts split data into three time ranges for train/test evaluation:

### Standard partitions

The calibration and validation ranges below are `datafactory_query.defaults.PARTITIONS`, which is the source to read them from.

| Partition | Train range | Test range | Purpose |
|-----------|------------|------------|---------|
| **Calibration** | 121-456 (1990-01 to 2017-12) | 457-504 (2018-01 to 2021-12) | Model selection and hyperparameter tuning |
| **Validation** | 121-504 (1990-01 to 2021-12) | 505-552 (2022-01 to 2025-12) | Out-of-sample performance estimation |
| **Forecasting** | 121 to the last valid month | The months after it | Production predictions |

Nothing in this repository computes the forecasting partition. Each model sets its own forecasting window from the store's `last_valid_month_id` (UCDP's last complete month, in the store's `.zattrs` and in `/reference/index.json`).

### VIEWS month_id

Month IDs encode year and month as a single integer:

```
month_id = (year - 1980) * 12 + month
```

Examples:

| month_id | Date |
|----------|------|
| 1 | 1980-01 |
| 121 | 1990-01 |
| 456 | 2017-12 |
| 504 | 2021-12 |
| 552 | 2025-12 |

To convert back:
```python
year = 1980 + (month_id - 1) // 12
month = (month_id - 1) % 12 + 1
```

---

## `load_dataset()` reference

```python
from datafactory_query import load_dataset

result = load_dataset(
    region="land",                          # geographic filter
    start=None,                             # time range start (inclusive)
    end=None,                               # time range end (inclusive)
    features=None,                          # feature subset (None = all 80)
    output_format="feature_frame",          # "feature_frame" or "dataframe"
    data_dir=Path("data/assembled"),        # local path or zarr URL
    gaul_dir=Path("data/raw/gaul_admin"),   # GAUL admin data
    month_id_epoch=1980,                    # VIEWS convention
)
```

### `region` parameter

Predefined macro-regions:

| Name | Coverage |
|------|----------|
| `"land"` | All land cells (64,818 cells) — **default** |
| `"land_gaul"` | Land cells with GAUL coverage (64,736 cells). Excludes 82 sub-Antarctic islands outside FAO GAUL 2024. Use when every cell must carry complete country metadata. |
| `"global"` | All 259,200 cells including ocean |
| `"africa"` | 56 African countries |
| `"middle_east"` | 14 Middle Eastern countries |
| `"africa_me"` | Africa + Middle East combined |
| `"americas"` | 30 countries in North/South America |
| `"europe"` | 46 European countries |
| `"asia_oceania"` | 40 countries in Asia and Oceania |

Or pass a country name: `region="Ethiopia"`, `region="Colombia"`. Country lookup uses GAUL admin boundaries.

### `start` and `end` parameters

Accepts multiple formats:

| Format | Example | Meaning |
|--------|---------|---------|
| VIEWS month_id (int) | `480` | Exact month (2020-01) |
| Year string | `"2020"` | January through December 2020 |
| Year-month string | `"2020-06"` | June 2020 |
| Full date string | `"2020-06-15"` | June 2020 (day ignored) |
| `None` | `None` | Dataset start or end |

### `output_format` parameter

**`"feature_frame"`** (default) — for metric-lab and array-based pipelines:
- `result.values`: numpy array `[N, D, 1]` (N observations, D features, 1 sample), float32
- `result.identifiers`: dict with `"time"` and `"unit"` arrays (month_id and priogrid_gid)
- `result.feature_names`: list of D feature name strings

**`"dataframe"`** — for pandas-based analysis and training scripts:
- MultiIndex: `(month_id, priogrid_gid)`
- Columns: requested features
- Sorted by index

**`"country_month"`** — for country-level models (e.g., shining_codex):
- MultiIndex: `(month_id, country_id)` where `country_id` is `gaul0_code`
- Rows: every month and every country with a cell in the region
- Columns: the requested features. UCDP and ACLED features are the country's own totals: each event counts for the country its own coordinates lie in, whatever the label of its cell and whatever the region (ADR-058). The reader takes them from the store's `reference/country_month.csv` and checks that the table was made with the store it reads. Population and built-up area are summed over the region's cells of the country.
- A store older than `contract_version` 1.2.0 has only sums over cells for the event features too, and the reader warns. See [Country-month aggregation caveat](#country-month-aggregation-caveat) below.
- `reference_dir` says where the reference set is when it is not beside the store. A copy of the store on your own disk needs its `reference/` folder beside it.
- A region made of cells can cut a country (`africa_me_legacy` and `africa_me_gaul` cut 31). Such a country keeps its whole event total, while its cell-derived columns cover only its cells in the region: 9 of Afghanistan's 252 cells are in `africa_me_legacy`, and its row holds all of Afghanistan's events. `africa_me`, the other macro-regions, `land_gaul` and a country by name cut no country.
- A country with events and no cell has no row here (`index.json` lists them under `event_columns`). It is in the served `country_month.csv`. For a region that covers the whole world (`global`, `land`, `land_gaul`) the reader warns once (`UserWarning`) when such countries have events in the months and event features you read: it names them (the first ten, then how many more) and gives one total per feature for all of them together (#797). It adds no row for them: a row without cells has no value in the columns summed over cells. For a smaller region it says nothing, because every country outside the region is missing too. The rows returned do not add up to the world total: besides these countries, events in no GAUL unit (at sea, or on land GAUL does not cover) are in no row; `index.json` gives their total under `event_columns.events_without_unit`.

### `data_dir` parameter

| Value | Source |
|-------|--------|
| `Path("data/assembled")` | Local npy files (default, fastest) |
| `"data/assembled/grid.zarr"` | Local zarr store |
| `DEFAULT_REMOTE.zarr_url` | Remote server (requires `~/.netrc`; import from `datafactory_query.defaults`) |

**Feature ordering caveat:** The npy backend returns features in
`feature_names.json` order (compilation-time order). The zarr backend
returns features alphabetically unless the store includes a
`feature_order` attribute. Always access features by name, not by
position index. See C-127 in the risk register and ADR-021.

---

## Remote access

> See [`credential_setup.md`](credential_setup.md) for the full credential management guide.

### Prerequisites

Create a `~/.netrc` file with the server credentials:

```bash
cat >> ~/.netrc << EOF
machine 204.168.219.108
login views
password <your-password>
EOF
chmod 600 ~/.netrc
```

Ask the data factory administrator for the password. The `chmod 600` is required — `~/.netrc` with open permissions is rejected by most tools.

### How it works

`load_dataset()` reads `~/.netrc` automatically when given an HTTP URL. No boilerplate code needed. Under the hood, it creates an `aiohttp.BasicAuth` from the netrc entry and passes it to xarray/fsspec.

The remote path uses **lazy subsetting**: if you request a time range and specific features, only those chunks are downloaded from the server — not the full 1.8 GB store.

### Error messages

| Error | Meaning | Fix |
|-------|---------|-----|
| `PermissionError: Authentication failed... Check ~/.netrc credentials.` | Wrong password or missing netrc entry | Verify `~/.netrc` has correct credentials for the server hostname |
| `FileNotFoundError: Cannot open zarr store...` | Server unreachable or URL wrong | Check network connectivity and URL spelling |
| `FileNotFoundError: Zarr store not found...` | Store doesn't exist at that path | Verify the URL path (should end in `/grid.zarr`) |

---

## GAUL country codes

The assembled grid includes three GAUL (Global Administrative Unit Levels) columns from the FAO:

| Column | Level | Example |
|--------|-------|---------|
| `gaul0_code` | Country | Ethiopia = 79, Colombia = 57 |
| `gaul1_code` | Province / State | |
| `gaul2_code` | District / County | |

These are **NOT** the same as Gleditsch-Ward (GW) codes used in VIEWSER. GAUL and GW use different numbering systems. The `c_id` column in training script parquet files contains GAUL country codes, not GW codes. Models use `c_id` as a grouping identifier, not for external lookups, so the different numbering is functionally equivalent.

To filter by country, use the `region` parameter:

```python
df = load_dataset(region="Ethiopia", output_format="dataframe")
```

This uses the GAUL admin boundary Parquet files to identify which PRIO-GRID cells belong to the country.

---

## Server endpoints

The server at `http://204.168.219.108` serves the grid at `/grid.zarr`: **80 features** (6 UCDP + 8 ACLED + 1 GHS-POP + 1 GHS-BUILT-S + 23 V-Dem + 4 SHDI + 34 static + 3 GAUL), from `data/assembled/`. Beside it, `/reference/` holds the region files, the code tables, the country-month table and the admin-1-month table; `/reference/index.json` lists them.

**The UCDP and ACLED columns of the two tables are not sums over cells** (ADR-058, since `contract_version` 1.2.0). Each event counts for the GAUL 2024 country and admin-1 unit its own coordinates lie in, whatever the label of its grid cell. A cell on a border lies in two countries and carries one label, so adding up the grid's cells by `gaul0_code` gives other numbers: use these columns for a country or a province. A country or unit with events and no cell has a row for every month; its columns summed over cells are empty, and so is V-Dem, which is read from a country's cells. A `_count` column is not a count of distinct events: as on the grid, an event counts once for each cell and month it reaches. What lies in no GAUL unit within 0.25 degrees is in no row; `index.json` reports its total under `event_columns`, with how the columns were made and checked.

`country_month.csv` also carries each country's V-Dem and SHDI values beside the sums (#727). These are not sums. V-Dem is the one value every cell of the country holds on the grid; the export refuses a country whose cells disagree. SHDI is GDL's own national value, joined through ISO3, not the grid's subnational values, and is empty after GDL's last year (2023 in the release harvested on 2026-12-11; `index.json` gives it as `last_year`). `index.json` gives each column's aggregation type under `agg_types`, and under `country_values` lists what these columns cannot hold: the V-Dem units that no country row holds, the countries with a row and no V-Dem value, the countries with V-Dem gaps, and the countries GDL gives no national SHDI (mostly territories). The numbers are in `index.json` and change with the grid's labels: nine V-Dem units and 72 of 255 countries without SHDI were measured on 2026-12-11, before the labels were corrected and before countries with events and no cell had rows. Static features have no monthly country value and are not in the table. The V-Dem columns include the held months after V-Dem's last year, with `vdem_age_months` beside them; `index.json` gives the error of holding under `country_values.vdem.held` (#740).

`/reference/admin1_month.parquet` holds each extensive feature per GAUL admin-1 unit (province) and month, made as `country_month.csv` is: the UCDP and ACLED columns counted from the events by each event's own province, the others summed over the same cells. It is Parquet, not CSV, because as CSV it would be about 85 MB. Reading it needs a Parquet reader: pandas with `pyarrow` installed, R's `arrow` package, or DuckDB. Its file metadata carries the `contract_version` and `build_commit` of the store it was built from. Each row carries `gaul1_code`, named in `gaul1_admin1.csv`, and the unit's country, `gaul0_code`. Adding up one month's rows for a `gaul0_code` gives that country's sums in `country_month.csv`, to within float32 rounding; the export checks this, and that every unit has a row for every month, before publishing. The negative `gaul1_code` values -3727 to -3730 are not missing values: they are synthetic codes for parts of the Azores that GAUL 2024 leaves out, with polygons from Natural Earth, not FAO (ADR-043). Some GAUL provinces win no cell: a cell goes to the country covering most of it, and within that country to the province covering most of it, and these provinces cover the most of no cell. Those with events have rows with only the event columns filled, and an entry in `gaul1_admin1.csv`; the others have neither. `index.json` gives both numbers (#725, ADR-058).

**What `index.json` says about the months of each column** (since `contract_version` 1.3.0, #729). Its top level carries `last_valid_month_id` (UCDP's), `last_valid_month_ids` and `first_valid_month_ids` (one entry per other source), copied from the store the set was made with. Under `files`, each table's `sources` lists for every source its columns, its first and last valid month, and `last_valid_month_is`: what that last month is. It is not the same kind of month for every source:

- **UCDP:** the last complete month. The UCDP columns are zero after it, and those zeros were not observed. Cut there.
- **ACLED:** the last month that ended on or before `acled_delivered_through` (since `contract_version` 1.4.0, #823). That date is the newest ACLED event date we hold without a gap before it, minus 7 days (at a year change, while the old year has not been fetched again, the old year's newest date decides), and it is published beside the months, in the store's metadata and at the top level of `index.json`. The ACLED columns are zero after the month, and those zeros were not observed. Cut there. ACLED never declares a month complete: this month has had its weekly deliveries (it held 97.9% or more of its later events in the fetches measured in 2026), and ACLED still revises it afterwards, in both directions. If you work in another period than months, read your own last complete period off the date. Before 1.4.0 this field was the last month holding any ACLED event, a month delivered in part, and nothing was cut.
- **V-Dem:** the last month observed. After it the table holds each country's last values for a stated time (`country_values.vdem.held`), with their age in `vdem_age_months`.
- **SHDI:** the last month of GDL's last year. Empty after it.
- **Population and built-up area:** the last month of the grid. Values after the provider's last observed epoch are interpolated toward its projected epochs.

A month the store does not state is left out of `index.json`, not guessed.

**`country_id` in `country_month.csv` is GAUL's country code**, the same number as `gaul0_code` on the grid and in `admin1_month.parquet`. It is not the VIEWS `country_id` of other VIEWS data, although the column has that name: a join of the two on `country_id` matches rows of different countries and raises no error. `index.json` says so under the table's `country_id_is`.

`admin1_month.parquet` carries `source_digest` in its file metadata beside `contract_version` and `build_commit` (since 1.3.0), so the file alone can be matched to its store.

`notebooks/reading_without_installing.ipynb` reads all of this with `xarray`, `pandas` and `~/.netrc` only: the build identity, months by `month_id`, one country's cells, and the country-month table checked against the grid.

**Withdrawn 2026-12-01:** `/dataframe.parquet`, a table of the six UCDP features only. Its `month_id` was year × 12 + month (23869–24324) instead of the VIEWS month id (109–564), and nothing in the platform read it (#680). A grid-cell table is one read of `grid.zarr` away: `load_dataset(output_format="dataframe")`, or any zarr reader.

---

## Country-month aggregation caveat

**This section describes a store older than `contract_version` 1.2.0, and the cell-derived features of any store.** From 1.2.0 on, the UCDP and ACLED features of the `country_month` output are counted from the events (ADR-058) and nothing below applies to them: an event in a cell without a country label still counts for its country when it lies in, or within 0.25 degrees of, a GAUL unit, and an event in a border cell counts for the country it lies in. What lies in no unit is in no country's total; `index.json` gives that total.

When using `output_format="country_month"` on an older store, the factory sums grid-cell values by `(month_id, gaul0_code)`. Cells with `gaul0_code = -1` — land cells whose PRIO-GRID centroids fall outside any FAO GAUL polygon — are excluded because they cannot be attributed to a country. A cell on a border counts wholly for the one country that labels it.

In `africa_me_legacy`, 603 of 13,110 cells are unmapped (coastal cells, small islands). These cells carry real conflict events: ~45,600 state-based fatalities across 435 months, with single-month peaks up to 2,688. This means CM totals are systematically ~4% lower than PGM totals for the same region and time range.

If your model uses `output_format="country_month"`, be aware that:
- The aggregation is correct for cells that *have* a country assignment
- Some events in coastal areas are not counted in any country's total
- The gap varies by month (higher in months with coastal conflict)

To check the gap for your specific query, compare `load_dataset(output_format="dataframe")` totals against `load_dataset(output_format="country_month")` totals.

See [ADR-025](../ADRs/025_country_identity_gaul.md) and C-149 in the risk register.

---

## Feature inventory

The assembled grid contains 80 features across eight groups. The store attribute `feature_units` gives each one's unit, in the order of `feature_order` (since `contract_version` 1.1.0, #728). A unit starting with `code:` is an identifier, not a quantity. The evidence for each unit is in the source's page under `docs/sources/`.

### UCDP conflict events (6 features)

| Feature | Description |
|---------|-------------|
| `ged_sb_count` | State-based conflict events (count) |
| `ged_sb_best` | State-based conflict fatalities (best estimate) |
| `ged_ns_count` | Non-state conflict events (count) |
| `ged_ns_best` | Non-state conflict fatalities (best estimate) |
| `ged_os_count` | One-sided violence events (count) |
| `ged_os_best` | One-sided violence fatalities (best estimate) |

These are monthly counts and deaths (best estimate) from UCDP's Georeferenced Event Dataset (GED). The rules that made them are recorded in the store's `.zattrs` under `ucdp_viewpoint`. The server builds with the profile `kgi_kti_activity`. The store holds that profile's values, not its name. Where a rule below is an entry of `ucdp_viewpoint`, it names the entry.

**Which events are kept.**
- An event is kept if it has a grid cell (`min_priogrid_gid` is 1) and its type of violence is 1, 2 or 3 (`max_type_of_violence` is 3).
- No event is dropped for how precisely it is located (`exclude_where_prec` is empty).
- Type of violence 4 is not published. UCDP's published types are 1 to 3, but the .9 release (below) can hold type 4 events (#872); `max_type_of_violence` drops them.
- Each build counts the rows and deaths dropped by each filter in its viewpoint ledger, under `filtered_by_reason`. The ledger is a provenance file of the build, not part of the served store; the [UCDP data card](../sources/ucdp.md) has the details.

**Where an imprecisely located event goes** (`spatial_distribution_strategy` is `"proportional"`).
- An event that UCDP locates only to an admin 1 unit (`where_prec` 4), to a larger area (`where_prec` 5), or only to a country (`where_prec` 6 or higher) is spread over grid cells.
- The event's own unit decides: the admin 1 unit or country its coordinates lie in, or the nearest one within 0.25 degrees, not the label of its cell. Events with `where_prec` 4 and 5 are both spread over that admin 1 unit.
- The shares follow where that unit's precisely located deaths (`where_prec` 1 to 3) fell, from all years together. A cell that holds a fifth of those deaths gets a fifth of the event.
- A unit with no precisely located death spreads the event in equal shares over the cells labelled with it. Population is never used.
- An event with no GAUL unit within 0.25 degrees stays in its own cell.

**Which month an event goes to** (`distribution_strategy` is `"activity_weighted"`).
- An event that UCDP dates only to a month or a longer period (`date_prec` 4 or higher), and whose dates cross a month end, is spread over its own months, from its start month to its end month.
- Each month's share follows the deaths that precisely located and precisely dated events (`where_prec` and `date_prec` 1 or 2) of the same dyad recorded in that month.
- If the dyad has no such deaths in those months, the conflict is tried, then side B, then the country. If none has any, the months get equal shares.
- A month with no such deaths gets nothing when another month of the span has some.
- Events of the annual release follow the same rule (`source_distribution_map` is null).

**Short, precisely dated events go wholly to their end month** (ADR-023 rule 2, #873).
- An event dated to within a week or better (`date_prec` 1 to 3) is never spread, under the same `distribution_strategy`. All its deaths go to the month of its end date, even when most of its days fall in the month before.
- Example: the Kyrgyz–Tajik border war, 28 April to 1 May 2021, 38 deaths, all booked in May 2021.
- In GED 26.1, 2,240 such events, with 44,642 deaths, cross a month end. For 727 of them, with 26,930 deaths, fewer than half the days fall in the month they are booked to (measured 2026-12-24 by an outside review, #873).

**Deaths stay whole numbers** (largest-remainder rounding).
- Both strategies above, `distribution_strategy` and `spatial_distribution_strategy`, split `best`, `low` and `high` separately into whole numbers.
- Each part's exact share is rounded down. The deaths left over go one each to the parts with the largest fractions (`apportion`).
- So the event's total is kept exactly, and no part gets more than its exact share rounded up.

**The newest months come from the .9 release** (`filter_stale_versions` is true; `ucdp_versions` lists the releases that contributed rows).
- UCDP publishes three kinds of release. The annual release (`YY.1`) holds final data up to December of the year before. The candidate release (`YY.0.M`) and the .9 release (`YY.9.M`) come each month.
- A .9 release republishes, with UCDP's corrections, the events that start in the 13 months up to its month M (`DOT9_WINDOW_MONTHS`).
- For each event, the newest version wins. An annual release outranks every other release for its years. Otherwise the release of the later month wins, and a .9 release outranks the candidate release of its own month.
- An event is dropped as withdrawn when a newer .9 release that covers its start month no longer holds it, and no annual release holds it (ADR-023 amendment of 2026-12-24, #870). An event also goes when its newest version starts inside the years of the annual release and the annual release does not hold it.
- So the months after the last annual release come from the .9 releases. The exception is a month whose candidate release has arrived and whose .9 release has not: its events come from the candidate release until the .9 release arrives.
- These months are provisional. The next annual release can change their events or withdraw them.

**Many deaths in the newest months are in events UCDP is still checking.** These numbers were measured on 2026-12-25 (#871), with each event counted in the month it starts.
- UCDP marks each event in its field `code_status` as "Clear" or with a flag such as "Check deaths" or "Check dyad". The served store does not carry this field.
- About a third of the newest year's deaths are in events not yet Clear: 33.0% of the deaths of 2026 in release 26.9.11.
- Final annual data hold none: every event of 2023 to 2025 in annual release 26.1 is Clear.
- Most of these deaths become Clear at the annual release, not between .9 releases; the rest are withdrawn. Of the deaths not yet Clear, 62% (2025, in 26.1) and 90% (2024, in 25.1) became Clear.
- The share varies a lot by month: from 13% to 67% within one release. One large event still under review can push a month to 60–80%, as in January 2026.
- 2026 is not unusual: in each November .9 release from 2018 to 2025, between 17% and 46% of that year's deaths were not yet Clear.

A `_count` is not a count of distinct events: an event the viewpoint spreads over several months or cells counts once in each cell-month it reaches, while its deaths are divided among them, so the `_best` totals are conserved and the `_count` totals are not.

### ACLED conflict events (8 features)

| Feature | Description |
|---------|-------------|
| `acled_count` | Total ACLED events (count) |
| `acled_battles` | Battle events (count) |
| `acled_explosions` | Explosions/remote violence events (count) |
| `acled_vac` | Violence against civilians events (count) |
| `acled_protests` | Protest events (count) |
| `acled_riots` | Riot events (count) |
| `acled_strategic` | Strategic developments events (count) |
| `acled_fatalities` | Total fatalities across all ACLED event types |

### GHS-POP population (1 feature)

| Feature | Description |
|---------|-------------|
| `ghspop_pop_count` | Population count per cell (GHS-POP, JRC/Copernicus) |

Population grid from the EU Joint Research Centre Global Human Settlement Layer, in persons. 5-year epochs interpolated to monthly. Cells with no population, ocean included, hold 0, not NaN: the grid is zero-filled.

### GHS-BUILT-S built-up surface (1 feature)

| Feature | Description |
|---------|-------------|
| `ghsbuilts_built_area` | Built-up surface area per cell, in m² (GHS-BUILT-S, JRC/Copernicus) |

Built-up surface area from the EU Joint Research Centre Global Human Settlement Layer: the built-up square metres of the cell's pixels, summed, so it adds up over cells like population (extensive since 2026-12-07, #724). 5-year epochs interpolated to monthly. Cells with no built-up surface, ocean included, hold 0, not NaN (checked on the served store, 2026-12-07).

### V-Dem democracy indicators (22 features and their age)

**Scale types:** V-Dem features use two distinct scales. 17 features are bounded indices in [0, 1] (higher = more of what the index names; for the exclusion, corruption and clientelism indices that is less democratic). 5 accountability features use an interval scale centered near 0 with approximate range [-2.3, +2.3] (V-Dem's additive polyarchy measurement model). Do not normalize interval-scale features to [0, 1] — this clips meaningful variation.

| Feature | Description | Scale |
|---------|-------------|-------|
| `vdem_v2xcl_dmove` | Freedom of domestic movement | Bounded [0, 1] |
| `vdem_v2xeg_eqdr` | Equal distribution of resources | Bounded [0, 1] |
| `vdem_v2xpe_exlsocgr` | Exclusion by social group † | Bounded [0, 1] |
| `vdem_v2x_clphy` | Physical violence index | Bounded [0, 1] |
| `vdem_v2xcl_prpty` | Property rights | Bounded [0, 1] |
| `vdem_v2x_ex_military` | Military dimension of executive | Bounded [0, 1] |
| `vdem_v2x_ex_party` | Party dimension of executive | Bounded [0, 1] |
| `vdem_v2x_horacc` | Horizontal accountability | Interval [-2.3, +2.3] |
| `vdem_v2xnp_client` | Clientelism index | Bounded [0, 1] |
| `vdem_v2xnp_regcorr` | Regime corruption | Bounded [0, 1] |
| `vdem_v2xpe_exlgeo` | Exclusion by urban-rural location † | Bounded [0, 1] |
| `vdem_v2x_veracc` | Vertical accountability | Interval [-2.3, +2.3] |
| `vdem_v2xpe_exlpol` | Political exclusion † | Bounded [0, 1] |
| `vdem_v2x_diagacc` | Diagonal accountability | Interval [-2.3, +2.3] |
| `vdem_v2x_divparctrl` | Divided party control | Interval [-2.3, +2.3] |
| `vdem_v2xeg_eqprotec` | Equal protection index | Bounded [0, 1] |
| `vdem_v2x_genpp` | Gender equality in power | Bounded [0, 1] |
| `vdem_v2xpe_exlgender` | Exclusion by gender † | Bounded [0, 1] |
| `vdem_v2x_hosabort` | Head of state removal by legislature | Bounded [0, 1] |
| `vdem_v2x_libdem` | Liberal democracy index | Bounded [0, 1] |
| `vdem_v2xcl_rol` | Rule of law | Bounded [0, 1] |
| `vdem_v2x_accountability` | Accountability index | Interval [-2.3, +2.3] |

† Exclusion features have data through 2023 only (V-Dem v16). Values are NaN for 2024 onward. See `docs/sources/vdem.md` (Temporal Caveats).

V-Dem (Varieties of Democracy) v16 indicators. Country-year data mapped to PRIO-GRID cells via GAUL ISO3 crosswalk and expanded to monthly. NaN for countries/years not covered by V-Dem.

**Held months, and `vdem_age_months` (#740).** Past V-Dem's last observed year, each country V-Dem observed in that year keeps that year's values for at most 12 months, so a forecast has a value at its origin. The 23rd V-Dem feature, `vdem_age_months`, says per cell-month how many months the value has been held: 0 when observed, 1–12 when held. To refuse held values, keep rows where it is 0. `last_valid_vdem_month_id` remains the last observed month. The error of holding, measured in every build by holding the year before the last over the last, is in the store attribute `vdem_viewpoint.hold.backtest` and in `reference/index.json`. Features whose error cannot be measured (the † exclusion features in v16) are not held. SHDI is never held: its last year is too far back (ADR-052, amendment of 2026-12-11).

### SHDI subnational human development (4 features)

| Feature | Description | Scale |
|---------|-------------|-------|
| `shdi_shdi` | Subnational Human Development Index (composite) | Bounded [0, 1] |
| `shdi_healthindex` | Health sub-index (life expectancy) | Bounded [0, 1] |
| `shdi_edindex` | Education sub-index (schooling years) | Bounded [0, 1] |
| `shdi_incindex` | Income sub-index (GNI per capita, log) | Bounded [0, 1] |

GDL SHDI v10.2 indicators. Admin-1 data (1,801 GDL regions) mapped to PRIO-GRID cells via spatial join crosswalk and expanded to monthly. NaN for cells outside GDL coverage and years before 1990. Coverage: 89.9% of land cells in 2023; 6,546 cells (10.1%) are never covered — this missingness is MNAR (correlates with low development). NaN is preserved; imputation is a consumer concern (ADR-042). See [SHDI data card](../sources/shdi.md) for per-category imputation guidance.

### PRIO-GRID static variables (34 features)

| Feature | Description |
|---------|-------------|
| `agri_gc` | Agricultural land cover (%) |
| `aquaveg_gc` | Aquatic vegetation cover (%) |
| `barren_gc` | Barren land cover (%) |
| `cmr_max`, `cmr_mean`, `cmr_min`, `cmr_sd` | Child malnutrition, % of children (max/mean/min/stdev) |
| `diamprim_s`, `diamsec_s` | Diamond deposits (primary/secondary; 1 = found, 0 = not) |
| `forest_gc` | Forest cover (%) |
| `gem_s` | Gemstone deposits (1 = found, 0 = not) |
| `goldplacer_s`, `goldsurface_s`, `goldvein_s` | Gold deposits (placer/surface/vein; 1 = found, 0 = not) |
| `growend`, `growstart` | Growing season of the main crop (end/start month, 1–12; 0 = none) |
| `harvarea` | Harvested area of the main crop (hectares) |
| `herb_gc` | Herbaceous cover (%) |
| `imr_max`, `imr_mean`, `imr_min`, `imr_sd` | Infant mortality, deaths per 10,000 live births (max/mean/min/stdev) |
| `landarea` | Land area (km2) |
| `maincrop` | Main crop: a MIRCA2000 crop class code, 1–52 (0 = none) |
| `mountains_mean` | Mountainous share of the cell, 0–1 |
| `petroleum_s` | Onshore petroleum deposits (1 = found, 0 = not) |
| `rainseas` | Starting month of the rainy season (1–12) |
| `shrub_gc` | Shrub cover (%) |
| `ttime_max`, `ttime_mean`, `ttime_min`, `ttime_sd` | Travel time to the nearest major city, minutes (max/mean/min/stdev) |
| `urban_gc` | Urban land cover (%) |
| `water_gc` | Water cover (%) |

These are time-invariant — the same value for every month in the grid. A cell PRIO-GRID gives no value holds 0, not NaN. For some features 0 is then also a real value (`mountains_mean`) or a value the unit cannot take (`imr_*`, `cmr_*`); this is open as #747.

### GAUL administrative boundaries (3 features)

| Feature | Description |
|---------|-------------|
| `gaul0_code` | Country code (GAUL level 0) |
| `gaul1_code` | Province/state code (GAUL level 1) |
| `gaul2_code` | District/county code (GAUL level 2) |

These are categorical integers, not continuous values. Use them for grouping and filtering, not as model inputs.
