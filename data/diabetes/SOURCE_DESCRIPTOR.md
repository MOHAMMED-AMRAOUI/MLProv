# Source and SQL extraction: diabetes

John Clore, Krzysztof Cios, Jonathan DeShazo and Beata Strack deposited *Diabetes 130-US Hospitals for Years 1999–2008* at UCI. Strack et al. describe the source data and the readmission study. [UCI dataset](https://doi.org/10.24432/C5230J) · [Study publication](https://doi.org/10.1155/2014/781670)

The experiment reads `diabetic_data.csv` from version 1 of the Kaggle distribution by `brandao`. The early-readmission notebook by `amangiri` was an inspiration for the example pipeline. [Input distribution](https://www.kaggle.com/datasets/brandao/diabetes) · [Reference notebook](https://www.kaggle.com/code/amangiri/early-readmission-prediction)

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

File paths are relative to this descriptor. Each M1 execution records its own
source access and SQL extraction.
