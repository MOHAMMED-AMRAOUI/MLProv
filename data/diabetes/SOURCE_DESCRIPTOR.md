# Source and SQL extraction: diabetes

Public source recorded during preparation: https://www.kaggle.com/datasets/brandao/diabetes
This is a local SQLite fixture populated from the supplied public CSV, not a
hospital data warehouse connection. Dataset origin and local SQL access must
not be confused. Dataset-specific terms remain those of the original provider.

## DataMartAccess
Open `public_source.sqlite3` in read-only mode (`mode=ro`, `query_only=ON`).
`schema.sql` documents the local staging table, whose columns preserve raw text.
The database SHA-256 identifies the source snapshot. No clinical account is used.

## DatasetExtraction
Execute the exact query in `extraction.sql`, export its rows, and compare the
parsed result with `diabetic_data.csv` before performing ML operations.
CSV SHA-256: `0689e7ec031237dc63031b938805c48377748761a3b26acab621567afa24df97`.

All of these paths are relative to this descriptor. M1 records the new access
and extraction during each actual execution; this document does not claim that
an execution has already taken place on the reviewer's machine.
