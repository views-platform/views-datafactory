"""Platform-wide constants for the VIEWS conflict forecasting system."""

VIEWS_EPOCH_YEAR: int = 1980

#: Key — as bytes, the type parquet schema metadata keys are read back as,
#: so a lookup cannot silently miss — under which a viewpoint parquet
#: carries its own declaration — the
#: choices and upstream versions that shaped it — in the file's schema
#: metadata. The viewpoint builders write it and compilation reads it, so
#: the declaration travels inside the file it describes and cannot go
#: missing or describe a different file (#676).
VIEWPOINT_DECLARATION_KEY: bytes = b"views_datafactory.viewpoint"

#: The version of the layout the published store is written in (ADR-054
#: §2, ADR-050). The export writes it into the store, so a reader with
#: nothing installed can refuse a layout it does not know. 1.0.0 is the
#: first layout to carry it, and covers every field the store held when it
#: was introduced (#671); a store with no ``contract_version`` predates it.
#: From 1.0.0 on, incremented when a published field is added, removed,
#: renamed or re-meant. The reader
#: package keeps its own copy (``datafactory_query.output_format``), which
#: it may not import from here; a test keeps the two equal until that
#: package is deleted.
#:
#: 1.1.0 (#728): adds ``feature_units``, each feature's unit. Re-means one
#: field: ``feature_agg_types`` declares ``ghsbuilts_built_area``
#: extensive, no longer intensive (ADR-048, amendment of 2026-12-07), so
#: the installed reader's ``country_month`` output sums it instead of
#: refusing it. Narrows one field (#757): ``last_valid_month_id`` is
#: UCDP's last complete month, read from the update names, no longer the
#: last month holding any UCDP value; UCDP values after it are zero
#: (ADR-052, amendment of 2026-12-13).
#:
#: 1.2.0 (#773): re-means the UCDP and ACLED columns of the served
#: ``country_month.csv`` and ``admin1_month.parquet``. They count each
#: event for the country and admin-1 unit its own coordinates lie in, no
#: longer for the unit labelling its grid cell (ADR-058). Both tables and
#: the two name tables gain rows for units with events and no cell.
#: ``index.json`` gains ``event_columns``. Nothing in the store changes
#: with this number.
#:
#: 1.3.0 (#729): additions only, all in the reference set. ``index.json``
#: gains the store's ``last_valid_month_id``, ``last_valid_month_ids`` and
#: ``first_valid_month_ids``, and per table ``sources``: each source's
#: columns, its first and last valid month, and what its last valid month
#: is (a complete month for UCDP only). ``admin1_month.parquet`` carries
#: ``source_digest`` in its file metadata. Nothing in the store changes
#: with this number.
#:
#: 1.4.0 (#823, ADR-052 amendment of 2026-12-15): ACLED gets a declared
#: bound. The store and ``index.json`` gain ``acled_delivered_through``, an
#: ISO date: the newest ACLED event date held without a gap before it,
#: minus 7 days.
#: ``last_valid_acled_month_id`` keeps its name and type and narrows in
#: meaning: it was the last month holding any ACLED value (a month
#: delivered in part) and is now the last month that ended on or before
#: that date. ACLED values after it are zero in the store and in the
#: country and admin-1 tables, where they were partial counts. The store's
#: ``acled_viewpoint`` gains ``acled_newest_event_per_year``.
#:
#: 1.5.0 (#844, ADR-058 amendment of 2026-12-21): re-means the set of
#: rows of the served ``country_month.csv`` and ``admin1_month.parquet``.
#: With event columns (every store from 1.2.0 on), each has a row for
#: every month and every country and admin-1 unit of GAUL's own list (plus
#: the Azores supplement's units), no longer only for units with a cell or
#: an event; a unit without an event has zeros in
#: the event columns. The name tables name every one of them. No column
#: changes. Nothing in the store changes with this number.
CONTRACT_VERSION: str = "1.5.0"
