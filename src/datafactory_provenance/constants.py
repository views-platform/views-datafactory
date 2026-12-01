"""Platform-wide constants for the VIEWS conflict forecasting system."""

VIEWS_EPOCH_YEAR: int = 1980

#: Key under which a viewpoint parquet carries its own declaration — the
#: choices and upstream versions that shaped it — in the file's schema
#: metadata. The viewpoint builders write it and compilation reads it, so
#: the declaration travels inside the file it describes and cannot go
#: missing or describe a different file (#676).
VIEWPOINT_DECLARATION_KEY: str = "views_datafactory.viewpoint"
