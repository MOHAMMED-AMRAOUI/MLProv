SELECT
    "visit_id",
    "patient_id",
    "visit_month",
    "updrs_1",
    "updrs_2",
    "updrs_3",
    "updrs_4",
    "upd23b_clinical_state_on_medication",
    "PeptideAbundance_mean",
    "PeptideAbundance_median",
    "PeptideAbundance_std",
    "PeptideAbundance_min",
    "PeptideAbundance_max",
    "NPX_mean",
    "NPX_median",
    "NPX_std",
    "NPX_min",
    "NPX_max"
FROM "amp_visit_summary"
ORDER BY rowid;
