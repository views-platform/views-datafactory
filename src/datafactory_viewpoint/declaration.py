"""A viewpoint parquet says what shaped it, inside the file itself.

The store this pipeline publishes has to name the choices and the upstream
data behind its numbers (ADR-054 §2). Those facts are known here, where the
viewpoint is built, and nowhere later. They are written into the parquet's
schema metadata, so they travel with the file: the stage that compiles it
reads them from the same bytes it compiles, and there is no second file to
go missing or to describe some other parquet.
"""

from __future__ import annotations

import json

import pyarrow as pa

from datafactory_provenance import VIEWPOINT_DECLARATION_KEY


def with_declaration(table: pa.Table, declaration: dict) -> pa.Table:
    """Return ``table`` carrying ``declaration`` in its schema metadata.

    Existing metadata is kept. The declaration is stored as JSON with
    sorted keys, so the same declaration always produces the same bytes
    and therefore the same file digest.
    """
    metadata = dict(table.schema.metadata or {})
    metadata[VIEWPOINT_DECLARATION_KEY.encode()] = json.dumps(
        declaration, sort_keys=True,
    ).encode()
    return table.replace_schema_metadata(metadata)
