# Source and SQL extraction: amp_parkinson

The Accelerating Medicines Partnership Parkinson’s Disease (AMP PD) hosted the 2023 progression-prediction competition. The MLProv regression target, `updrs_3`, is the motor examination score from Part III of the MDS-UPDRS described by Goetz et al. [Competition](https://www.kaggle.com/competitions/amp-parkinsons-disease-progression-prediction) · [MDS-UPDRS publication](https://doi.org/10.1002/mds.22340)

The experiment reads the prepared visit-level `combined.csv` from version 1 of the Kaggle dataset distributed by `sowrabhm`. The same contributor’s UPDRS analysis notebook inspired the example pipeline. [Prepared input table](https://www.kaggle.com/datasets/sowrabhm/dataset) · [Reference notebook](https://www.kaggle.com/code/sowrabhm/predictive-analysis-of-updrs-scores-for-parkinson)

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

File paths are relative to this descriptor. Each M1 execution records its own
source access and SQL extraction.
