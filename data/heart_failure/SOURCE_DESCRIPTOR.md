# Source and SQL extraction: heart_failure

Public source recorded during preparation: https://github.com/elazzouzi1080/TracIA_Usecases/tree/b21bd5ec9551eb18e68d4763d0b4f73249474b41
This is a local SQLite fixture populated from the supplied public CSV, not a
hospital data warehouse connection. Dataset origin and local SQL access must
not be confused. Dataset-specific terms remain those of the original provider.

## DataMartAccess
Open `public_source.sqlite3` in read-only mode (`mode=ro`, `query_only=ON`).
`schema.sql` documents the local staging table, whose columns preserve raw text.
The database SHA-256 identifies the source snapshot. No clinical account is used.

## DatasetExtraction
Execute the exact query in `extraction.sql`, export its rows, and compare the
parsed result with `heart_failure_clinical_records_dataset.csv` before performing ML operations.
CSV SHA-256: `9c73cea7468ff5d517801ec050fe9993da5912fce4b56f296f8df3b38dd75912`.

All of these paths are relative to this descriptor. M1 records the new access
and extraction during each actual execution; this document does not claim that
an execution has already taken place on the reviewer's machine.
