# Source and SQL extraction: heart_failure

Ahmad et al. reported the original cohort in 2017, and Chicco and Jurman described these records in 2020. The UCI Machine Learning Repository distributes *Heart Failure Clinical Records*. [Original cohort](https://doi.org/10.1371/journal.pone.0181001) · [Chicco and Jurman](https://doi.org/10.1186/s12911-020-1023-5) · [UCI dataset](https://doi.org/10.24432/C5Z89R)

The experiment reads the CSV distributed with the TracIA clinical use case at commit `b21bd5ec9551eb18e68d4763d0b4f73249474b41`. [TracIA input file](https://github.com/elazzouzi1080/TracIA_Usecases/blob/b21bd5ec9551eb18e68d4763d0b4f73249474b41/use_cases/data/heart_failure_clinical_records_dataset.csv)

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

File paths are relative to this descriptor. Each M1 execution records its own
source access and SQL extraction.
