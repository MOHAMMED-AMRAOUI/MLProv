# Source and SQL extraction: amp_parkinson

Public source recorded during preparation: https://www.kaggle.com/datasets/sowrabhm/dataset
This is a local SQLite fixture populated from the supplied public CSV, not a
hospital data warehouse connection. Dataset origin and local SQL access must
not be confused. Dataset-specific terms remain those of the original provider.

## DataMartAccess
Open `public_source.sqlite3` in read-only mode (`mode=ro`, `query_only=ON`).
`schema.sql` documents the local staging table, whose columns preserve raw text.
The database SHA-256 identifies the source snapshot. No clinical account is used.

## DatasetExtraction
Execute the exact query in `extraction.sql`, export its rows, and compare the
parsed result with `combined.csv` before performing ML operations.
CSV SHA-256: `49eb774a9919789609f3150161dffa4506d3a2f5fb21626549145e823aeb9908`.

All of these paths are relative to this descriptor. M1 records the new access
and extraction during each actual execution; this document does not claim that
an execution has already taken place on the reviewer's machine.
