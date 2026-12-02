#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Heart Failure M1 : acces SQLite reel, extraction SQL et capture MLProv.
Les calculs ML sont conserves depuis le baseline M0 80/20. Source locale publique de test, aucun acces hospitalier.
"""
from __future__ import annotations

def print_step(number, title):
    print(f"\n{'=' * 68}\n[ETAPE {number:02d}] {title}\n{'=' * 68}", flush=True)


import os as _cli_os
# Use a noninteractive plotting backend on a headless Linux workstation/server.
if not _cli_os.environ.get("DISPLAY"):
    _cli_os.environ.setdefault("MPLBACKEND", "Agg")


# ------------------------------------------------------------------------
# Heart Failure Clinical Records
# Reproducible binary-classification experiment

# ------------------------------------------------------------------------
# 0 · Reproducibility and setup

# %% Cell 2
from pathlib import Path
import argparse
import json
import sys
import csv
import sqlite3
from contextlib import closing
import hashlib
PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / 'MLProvRecorder'))
from m1_support import utc, sha256_file, compact_json, write_json, load_descriptor, prepare_metadata
import uuid
from datetime import datetime, timezone
import os
import platform
import time

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    average_precision_score, balanced_accuracy_score, brier_score_loss,
    confusion_matrix, ConfusionMatrixDisplay, f1_score, matthews_corrcoef,
    precision_score, recall_score, roc_auc_score, RocCurveDisplay,
    PrecisionRecallDisplay,
)
from sklearn.model_selection import train_test_split

SEED = 42
TARGET = "DEATH_EVENT"
TEST_FRACTION = 0.20
THRESHOLD = 0.50
N_SELECTED_FEATURES = 8
LOG_COLUMNS = ("creatinine_phosphokinase", "serum_creatinine")

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parents[1]
DATAFLOW_TAG = 'mlprov_heartfailure_m1'
MODEL_NAME = 'HeartFailure_RandomForest'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--descriptor', type=Path, default=PROJECT_ROOT / 'data/heart_failure/source_descriptor.json')
parser.add_argument('--output-dir', type=Path, default=None)
parser.add_argument('--dfa-url', default=os.environ.get('DFA_URL', 'http://localhost:22000/'))
args = parser.parse_args()
descriptor, source_paths, extraction_query = load_descriptor(args.descriptor, PROJECT_ROOT)
run_name = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid.uuid4().hex[:8]
OUTPUT_DIR = args.output_dir.expanduser().resolve() if args.output_dir else SCRIPT_DIR / 'results' / run_name
DATA_PATH = OUTPUT_DIR / 'extracted_dataset.csv'
if max(len(str(DATA_PATH)), len(str(OUTPUT_DIR / 'heart_failure_random_forest.joblib'))) > 300:
    parser.error('Output path exceeds the existing FILE attribute limit (300)')
OUTPUT_DIR.mkdir(parents=True, exist_ok=False)
os.environ['DFA_URL'] = args.dfa_url
sys.path[:0] = [str(PROJECT_ROOT / 'MLProvRecorder'), str(PROJECT_ROOT / 'dfa-lib-python')]
from MLProvRecorder import MLProvRecorder
MODEL_RUN_ID = 'heart_failure_' + run_name
recorder = MLProvRecorder(DATAFLOW_TAG, email='')
DF_VERSION = recorder.df_version
if type(DF_VERSION) is not int or DF_VERSION <= 0:
    raise RuntimeError('No acknowledged execution version received')
write_json(OUTPUT_DIR / 'run_identity.json', {
    'status': 'started', 'dataflow_tag': DATAFLOW_TAG, 'df_version': DF_VERSION,
    'model_run_id': MODEL_RUN_ID, 'source_scope': descriptor['scope'],
})

print(f"Python {platform.python_version()} | pandas {pd.__version__} | scikit-learn {sklearn.__version__}")
print(f"Dataset: {DATA_PATH}")
print(f"Results: {OUTPUT_DIR}")

# Terminal-friendly rendering of the notebook's display() calls.
# Only console formatting changes. No DataFrame/model calculation is changed.
def display(value):
    if value.__class__.__name__ == "Styler" and hasattr(value, "data"):
        value = value.data
    if hasattr(value, "to_string"):
        print(value.to_string())
    else:
        print(value)



# BEGIN MLPROV CAPTURE 1
print('[DataMartAccess] Opening the verified local SQLite snapshot in read-only mode.', flush=True)
access_started = utc()
access_id = 'access_' + run_name
database = source_paths['database_path']
with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as connection:
    connection.execute('PRAGMA query_only = ON')
    if connection.execute('PRAGMA query_only').fetchone()[0] != 1:
        raise RuntimeError('Read-only source access not confirmed')
    engine_version = connection.execute('SELECT sqlite_version()').fetchone()[0]
    columns = descriptor['extraction']['columns']
    table_name = descriptor['extraction']['table']
    metadata = prepare_metadata(OUTPUT_DIR, 'datamart_access',
        datamart_name=descriptor['datamart']['name'],
        datamart_version=descriptor['datamart']['version'],
        snapshot_id=descriptor['datamart']['database_sha256'],
        schema_version=descriptor['datamart']['schema_version'],
        auth_ref='local_file;sqlite_uri_mode=ro;query_only=1',
        access_date=access_started, datamart_access_id=access_id)
    recorder.datamart_access(**metadata)

    print('[DatasetExtraction] Executing SQL and exporting the real result.', flush=True)
    extraction_started = utc()
    cursor = connection.execute(extraction_query)
    observed_columns = [item[0] for item in cursor.description]
    if observed_columns != columns:
        raise ValueError('SQL result columns differ from the descriptor')
    extracted_rows = 0
    with DATA_PATH.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(observed_columns)
        for row in cursor:
            writer.writerow(row)
            extracted_rows += 1
    extraction_finished = utc()
    if extracted_rows != descriptor['extraction']['expected_rows']:
        raise ValueError('SQL extraction returned an unexpected number of rows')
    extracted_checksum = sha256_file(DATA_PATH)
    if extracted_checksum != descriptor['reference']['csv_sha256']:
        raise ValueError('Heart Failure extraction is not byte-identical to the M0 input')
    metadata = prepare_metadata(OUTPUT_DIR, 'dataset_extraction',
        sql_query=extraction_query, query_hash=descriptor['extraction']['query_sha256'],
        selected_tables=[table_name], selected_columns=observed_columns,
        filter_conditions=descriptor['extraction']['filters'],
        join_conditions=descriptor['extraction']['joins'],
        cohort_criteria=descriptor['extraction']['cohort'],
        target_def=descriptor['extraction']['target_definition'],
        dataset_id='hf_extract_' + run_name, dataset_path=str(DATA_PATH),
        dataset_checksum=extracted_checksum, n_rows=extracted_rows,
        n_columns=len(observed_columns), extraction_date=extraction_finished)
    recorder.dataset_extraction(**metadata)
if sha256_file(database) != descriptor['datamart']['database_sha256']:
    raise RuntimeError('Source database fingerprint changed during access')
write_json(OUTPUT_DIR / 'source_access_evidence.json', {
    'scope': descriptor['scope'], 'database': str(database),
    'database_sha256': descriptor['datamart']['database_sha256'],
    'query_sha256': descriptor['extraction']['query_sha256'],
    'sqlite_version': engine_version, 'access_id': access_id,
    'access_started_utc': access_started, 'extraction_started_utc': extraction_started,
    'extraction_finished_utc': extraction_finished,
    'source_database_unchanged': True, 'm0_input_bytes_identical': True,
    'csv_sha256': extracted_checksum, 'rows': extracted_rows,
    'columns': observed_columns,
})
# END MLPROV CAPTURE 1

# ------------------------------------------------------------------------
# 1 · Load the original public dataset

print_step(1, 'Chargement du CSV')

# %% Cell 4
df = pd.read_csv(DATA_PATH)
print(f"Loaded: {len(df)} rows × {df.shape[1]} columns")
display(df.head())


# BEGIN MLPROV CAPTURE 2
metadata = prepare_metadata(OUTPUT_DIR, 'load_dataset',
    dataset_format='CSV', load_method='pandas.read_csv',
    load_params={'explicit_kwargs': {}, 'source':'verified SQLite extraction'},
    rows_loaded=len(df), cols_loaded=df.shape[1],
    column_names=df.columns.tolist(), column_types={c:str(t) for c,t in df.dtypes.items()},
    missing_summary={c:int(n) for c,n in df.isna().sum().items()})
recorder.load_dataset(**metadata)
# END MLPROV CAPTURE 2

# ------------------------------------------------------------------------
# 2 · Explore the dataset before modelling

print_step(2, 'Exploration et verification du schema')

# %% Cell 6
EXPECTED_COLUMNS = {
    "age", "anaemia", "creatinine_phosphokinase", "diabetes",
    "ejection_fraction", "high_blood_pressure", "platelets",
    "serum_creatinine", "serum_sodium", "sex", "smoking",
    "time", TARGET,
}
if set(df.columns) != EXPECTED_COLUMNS:
    raise ValueError(
        f"Unexpected schema. Missing: {sorted(EXPECTED_COLUMNS - set(df.columns))}; "
        f"extra: {sorted(set(df.columns) - EXPECTED_COLUMNS)}"
    )
if len(df) != 299:
    raise ValueError(f"Expected 299 rows in the original UCI CSV; found {len(df)}.")

schema = pd.DataFrame({
    "dtype": df.dtypes.astype(str),
    "missing": df.isna().sum(),
    "unique_values": df.nunique(dropna=True),
})
display(schema)
display(df.describe().T.round(2))
print("Exact matching rows:", int(df.duplicated().sum()), "(not automatically deleted)")
print("Target distribution:")
display(df[TARGET].value_counts(dropna=False).sort_index().rename("observations").to_frame())

# %% Cell 7
fig, axes = plt.subplots(1, 3, figsize=(13, 3.5), constrained_layout=True)
df[TARGET].value_counts().sort_index().plot.bar(ax=axes[0], color=["#64748b", "#2563eb"])
axes[0].set(title="Observed outcome", xlabel="DEATH_EVENT", ylabel="Patients")
axes[0].tick_params(axis="x", rotation=0)
for variable, axis in zip(["ejection_fraction", "serum_creatinine"], axes[1:]):
    for label, color in [(0, "#64748b"), (1, "#2563eb")]:
        axis.hist(df.loc[df[TARGET] == label, variable].dropna(), bins=18,
                  alpha=0.50, label=f"Event={label}", color=color)
    axis.set(title=variable.replace("_", " ").title(), xlabel=variable, ylabel="Frequency")
    axis.legend(fontsize=8)
plt.close('all')

# ------------------------------------------------------------------------
# 3 · Data cleaning and quality controls

print_step(3, 'Nettoyage et controles cliniques')

# %% Cell 9

# BEGIN MLPROV CAPTURE cleaning_snapshot
before_cleaning = df.copy(deep=True)
# END MLPROV CAPTURE cleaning_snapshot

non_numeric = df.select_dtypes(exclude=["number"]).columns.tolist()
if non_numeric:
    raise TypeError(f"Expected numeric UCI columns, found nonnumeric: {non_numeric}")

n_before_cleaning = len(df)
df = df.replace([np.inf, -np.inf], np.nan)
df = df.dropna(subset=[TARGET]).copy()
if not df[TARGET].isin([0, 1]).all():
    raise ValueError("DEATH_EVENT must contain only 0 and 1.")
df[TARGET] = df[TARGET].astype(int)

BINARY_COLUMNS = ["anaemia", "diabetes", "high_blood_pressure", "sex", "smoking"]
for col in BINARY_COLUMNS:
    if not df[col].dropna().isin([0, 1]).all():
        raise ValueError(f"Unexpected binary coding in {col}.")

if (df["age"].dropna() <= 0).any():
    raise ValueError("Non-positive age detected.")
if (df["ejection_fraction"].dropna() < 0).any() or (df["ejection_fraction"].dropna() > 100).any():
    raise ValueError("Ejection fraction must be a percentage between 0 and 100.")
for col in ["creatinine_phosphokinase", "serum_creatinine", "platelets", "serum_sodium"]:
    if (df[col].dropna() < 0).any():
        raise ValueError(f"Negative laboratory value detected in {col}.")

print(f"Rows before / after cleaning: {n_before_cleaning} / {len(df)}")
print(f"Rows removed for missing target: {n_before_cleaning - len(df)}")
print(f"Exact duplicate rows retained: {int(df.duplicated().sum())}")
print(f"Missing predictor values still present: {int(df.drop(columns=TARGET).isna().sum().sum())}")


# BEGIN MLPROV CAPTURE 4
modified_columns = [c for c in df.columns if not before_cleaning.loc[df.index,c].equals(df[c])]
metadata = prepare_metadata(OUTPUT_DIR, 'data_cleaning',
    dup_strategy='inspect_and_retain', type_strategy='validate_numeric_and_binary',
    rename_strategy='none', dropped_columns=[],
    global_filters=[{'operation':'dropna','columns':[TARGET]}],
    params={'replace_inf_with_nan':True, 'binary_columns':BINARY_COLUMNS,
            'range_checks':{'age':'>0','ejection_fraction':'0..100',
            'nonnegative':['creatinine_phosphokinase','serum_creatinine','platelets','serum_sodium']}},
    rows_after_clean=len(df), cols_after_clean=df.shape[1], n_removed_dup=0,
    n_removed_rows=len(before_cleaning)-len(df), modified_columns=modified_columns,
    cleaning_summary={'duplicates_detected':int(before_cleaning.duplicated().sum()),
                      'duplicates_removed':0,'missing_predictor_cells':int(df.drop(columns=[TARGET]).isna().sum().sum())})
recorder.data_cleaning(**metadata)
# END MLPROV CAPTURE 4

# ------------------------------------------------------------------------
# 4 · Define the prediction task and partition the data

print_step(4, 'Definition de X/y et split train / test')

# %% Cell 11
X = df.drop(columns=[TARGET, "time"])
y = df[TARGET]

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=TEST_FRACTION,
    stratify=y, random_state=SEED,
)

assert not (set(X_train.index) & set(X_test.index))
assert len(X_train) + len(X_test) == len(df)

split_summary = pd.DataFrame({
    "subset": ["train", "test"],
    "rows": [len(X_train), len(X_test)],
    "positive": [int(y_train.sum()), int(y_test.sum())],
    "positive_rate": [float(y_train.mean()), float(y_test.mean())],
}).set_index("subset")
display(split_summary.style.format({"positive_rate": "{:.1%}"}))


# BEGIN MLPROV CAPTURE 5
split_hashes = {name:hashlib.sha256(compact_json(sorted(int(i) for i in part.index)).encode()).hexdigest()
                for name,part in [('train',X_train),('test',X_test)]}
metadata = prepare_metadata(OUTPUT_DIR, 'split_data',
    split_method='stratified_holdout_train_test', train_size=1-TEST_FRACTION,
    val_size=0, test_size=TEST_FRACTION, k_folds=0, random_seed=SEED,
    strat_var=TARGET, group_var='not_applicable_no_patient_id',
    train_rows=len(X_train), val_rows=0, test_rows=len(X_test),
    train_ids_hash=split_hashes['train'], val_ids_hash='not_used', test_ids_hash=split_hashes['test'],
    train_class_dist={str(k):int(v) for k,v in y_train.value_counts().sort_index().items()},
    val_class_dist='not_used', test_class_dist={str(k):int(v) for k,v in y_test.value_counts().sort_index().items()})
recorder.split_data(**metadata)
write_json(OUTPUT_DIR / 'split_manifest.json', {
    'train_indices':[int(i) for i in X_train.index],
    'test_indices':[int(i) for i in X_test.index], 'hashes':split_hashes,
    'seed':SEED, 'validation_used':False})
# END MLPROV CAPTURE 5

# ------------------------------------------------------------------------
# 5 · Preprocessing: fit on training data only

print_step(5, 'Imputation : apprentissage des medianes sur train')

# %% Cell 13
imputer = SimpleImputer(strategy="median")

X_train_preprocessed = pd.DataFrame(
    imputer.fit_transform(X_train), columns=X.columns, index=X_train.index
)
X_test_preprocessed = pd.DataFrame(
    imputer.transform(X_test), columns=X.columns, index=X_test.index
)

assert X_train_preprocessed.notna().all().all()
assert X_test_preprocessed.notna().all().all()
print("Numeric features:", X_train_preprocessed.shape[1])
print("Missing cells after preprocessing:", sum(
    int(a.isna().sum().sum()) for a in (X_train_preprocessed, X_test_preprocessed)
))


# BEGIN MLPROV CAPTURE 6
missing_before = {name:{c:int(n) for c,n in part.isna().sum().items()}
                  for name,part in [('train',X_train),('test',X_test)]}
missing_after = {name:{c:int(n) for c,n in part.isna().sum().items()}
                 for name,part in [('train',X_train_preprocessed),('test',X_test_preprocessed)]}
metadata = prepare_metadata(OUTPUT_DIR, 'preprocessing',
    miss_strategy='median_imputation_if_missing', impute_method='SimpleImputer(strategy=median)',
    encoding_method='none_numeric_dataset', scaling_method='none_random_forest', outlier_strategy='none',
    params={'imputer_class':type(imputer).__name__,'strategy':imputer.strategy,
            'statistics_fitted_on_train':dict(zip(X.columns,imputer.statistics_.tolist())),
            'missing_before_by_subset':missing_before},
    fitted_on='train', applied_to=['train','test'],
    rows_after_prep=len(X_train_preprocessed)+len(X_test_preprocessed),
    cols_after_prep=X_train_preprocessed.shape[1],
    modified_columns=sorted({c for part in missing_before.values() for c,n in part.items() if n>0}),
    missing_after=missing_after,
    applied_to_output={'train':list(X_train_preprocessed.shape),'test':list(X_test_preprocessed.shape)})
recorder.preprocessing(**metadata)
# END MLPROV CAPTURE 6

# ------------------------------------------------------------------------
# 6 · Feature engineering: two prespecified transformations

print_step(6, 'Creation des deux variables log1p')

# %% Cell 15
def add_log_features(features: pd.DataFrame) -> pd.DataFrame:
    transformed = features.copy()
    for col in LOG_COLUMNS:
        if (transformed[col] < 0).any():
            raise ValueError(f"log1p requires non-negative values: {col}")
        transformed[f"log1p_{col}"] = np.log1p(transformed[col])
    return transformed

X_train_engineered = add_log_features(X_train_preprocessed)
X_test_engineered = add_log_features(X_test_preprocessed)

assert X_train_engineered.columns.equals(X_test_engineered.columns)
print("Feature count before / after engineering:", X_train_preprocessed.shape[1], "/", X_train_engineered.shape[1])
display(X_train_engineered.loc[:, [*LOG_COLUMNS, *(f"log1p_{v}" for v in LOG_COLUMNS)]].head())


# BEGIN MLPROV CAPTURE 7
metadata = prepare_metadata(OUTPUT_DIR, 'feature_engineering',
    transf_type='deterministic_log1p', source_columns=list(LOG_COLUMNS),
    transf_formula={c:'ln(1+x)' for c in LOG_COLUMNS}, params={'keep_original_columns':True},
    fitted_on='not_applicable_deterministic', applied_to_config=['train','test'],
    created_features=['log1p_'+c for c in LOG_COLUMNS],
    rows_after_fe=len(X_train_engineered)+len(X_test_engineered),
    cols_after_fe=X_train_engineered.shape[1],
    fe_summary={'before':X_train_preprocessed.shape[1],'after':X_train_engineered.shape[1],
                'added':len(LOG_COLUMNS),'original_columns_retained':True},
    applied_to_output={'train':list(X_train_engineered.shape),'test':list(X_test_engineered.shape)})
recorder.feature_engineering(**metadata)
# END MLPROV CAPTURE 7

# ------------------------------------------------------------------------
# 7 · Feature selection: training data only

print_step(7, 'Selection de huit variables sur train')

# %% Cell 17
selector = SelectKBest(score_func=f_classif, k=N_SELECTED_FEATURES)
feature_names = X_train_engineered.columns.to_numpy()

X_train_selected = selector.fit_transform(X_train_engineered, y_train)
X_test_selected = selector.transform(X_test_engineered)

selected_features = feature_names[selector.get_support()].tolist()
selection_table = pd.DataFrame({
    "feature": feature_names,
    "ANOVA_F": selector.scores_,
    "selected": selector.get_support(),
}).sort_values("ANOVA_F", ascending=False)

print("Selected features:", selected_features)
display(selection_table.reset_index(drop=True).round(3))
assert X_train_selected.shape[1] == N_SELECTED_FEATURES


# BEGIN MLPROV CAPTURE 8
metadata = prepare_metadata(OUTPUT_DIR, 'feature_selection',
    sel_method='SelectKBest', sel_params={'k':N_SELECTED_FEATURES,'score_func':'f_classif'},
    sel_metric='ANOVA_F', fitted_on='train', applied_to_config=['train','test'],
    selected_features=selected_features,
    removed_features=[str(c) for c in feature_names if c not in set(selected_features)],
    importance_scores={str(c):(float(v) if np.isfinite(v) else None) for c,v in zip(feature_names,selector.scores_)},
    feats_before_sel=X_train_engineered.shape[1], feats_after_sel=X_train_selected.shape[1],
    applied_to_output={'train':list(X_train_selected.shape),'test':list(X_test_selected.shape)})
recorder.feature_selection(**metadata)
# END MLPROV CAPTURE 8

# ------------------------------------------------------------------------
# 8 · Train one predefined model

print_step(8, 'Entrainement du RandomForestClassifier')

# %% Cell 19
model = RandomForestClassifier(
    n_estimators=100,
    max_depth=10,
    min_samples_split=5,
    class_weight="balanced",
    random_state=SEED,
    n_jobs=1,
)

t0 = time.perf_counter()
model.fit(X_train_selected, y_train)
fit_seconds = time.perf_counter() - t0
print(f"Fitted {type(model).__name__} on {len(X_train_selected)} observations in {fit_seconds:.4f} s")


# BEGIN MLPROV CAPTURE 9
metadata = prepare_metadata(OUTPUT_DIR, 'train_model',
    algorithm_name=type(model).__name__, library_name='scikit-learn', library_version=sklearn.__version__,
    hyperparams=model.get_params(deep=True), random_seed=SEED,
    env_info={'python':platform.python_version(),'numpy':np.__version__,
              'pandas':pd.__version__,'scikit_learn':sklearn.__version__,'joblib':joblib.__version__},
    model_run_id=MODEL_RUN_ID, model_name=MODEL_NAME, model_type='binary_classification',
    train_duration=f'{fit_seconds:.9f} seconds', train_status='SUCCESS')
recorder.train_model(**metadata)
# END MLPROV CAPTURE 9

# ------------------------------------------------------------------------
# 9 · Evaluate on test

print_step(9, 'Evaluation sur test')

# %% Cell 21
def evaluate_classifier(estimator, features, labels, split_name: str):
    probability = estimator.predict_proba(features)[:, 1]
    predicted = (probability >= THRESHOLD).astype(int)
    tn, fp, fn, tp = confusion_matrix(labels, predicted, labels=[0, 1]).ravel()
    metrics = {
        "subset": split_name,
        "n": len(labels),
        "balanced_accuracy": balanced_accuracy_score(labels, predicted),
        "precision": precision_score(labels, predicted, zero_division=0),
        "recall_sensitivity": recall_score(labels, predicted, zero_division=0),
        "specificity": tn / (tn + fp) if (tn + fp) else np.nan,
        "negative_predictive_value": tn / (tn + fn) if (tn + fn) else np.nan,
        "f1_score": f1_score(labels, predicted, zero_division=0),
        "mcc": matthews_corrcoef(labels, predicted),
        "roc_auc": roc_auc_score(labels, probability) if len(np.unique(labels)) == 2 else np.nan,
        "average_precision": average_precision_score(labels, probability),
        "brier_score": brier_score_loss(labels, probability),
        "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp),
    }
    predictions = pd.DataFrame({
        "row_index": labels.index,
        "observed": labels.to_numpy(),
        "predicted_probability": probability,
        "predicted_class": predicted,
    })
    return metrics, predictions

test_metrics, test_predictions = evaluate_classifier(model, X_test_selected, y_test, "test")
results = pd.DataFrame([test_metrics]).set_index("subset")
display(results.T.round(3))

# BEGIN MLPROV CAPTURE evaluation
metric_names = ['balanced_accuracy','precision','recall_sensitivity','specificity',
                'negative_predictive_value','f1_score','mcc','roc_auc','average_precision','brier_score']
evaluation_rows = [('test.'+name,float(test_metrics[name])) for name in metric_names]
metadata = prepare_metadata(OUTPUT_DIR, 'evaluate_model',
    model_run_id=MODEL_RUN_ID, model_name=MODEL_NAME, metrics=evaluation_rows,
    metrics_list=[name for name,value in evaluation_rows], threshold=THRESHOLD,
    eval_method='stratified_holdout_test_only',
    test_ref={'test_rows':len(y_test),'test_ids_hash':split_hashes['test'],'validation_used':False},
    confusion_matrix={key:int(test_metrics[key]) for key in ['tn','fp','fn','tp']}, eval_date=utc())
recorder.evaluate_model(**metadata)
# END MLPROV CAPTURE evaluation


# %% Cell 22
fig, axes = plt.subplots(1, 3, figsize=(13, 3.7), constrained_layout=True)
RocCurveDisplay.from_predictions(y_test, test_predictions["predicted_probability"],
                                 ax=axes[0], name="Random Forest")
axes[0].plot([0, 1], [0, 1], "--", color="gray", linewidth=1)
axes[0].set_title("Test ROC")
PrecisionRecallDisplay.from_predictions(y_test, test_predictions["predicted_probability"],
                                        ax=axes[1], name="Random Forest")
axes[1].set_title("Test precision–recall")
ConfusionMatrixDisplay.from_predictions(y_test, test_predictions["predicted_class"],
                                        labels=[0, 1], ax=axes[2], colorbar=False)
axes[2].set_title("Test confusion matrix (0.50)")
fig.savefig(OUTPUT_DIR / "test_evaluation.png", dpi=160, bbox_inches="tight")
plt.close('all')

# ------------------------------------------------------------------------
# 9.1 · Sampling uncertainty (test only)
print("\nIncertitude test : bootstrap de 2000 tirages, sans reentrainement.", flush=True)

# %% Cell 24
rng = np.random.default_rng(SEED + 1)
observed = test_predictions["observed"].to_numpy()
probs = test_predictions["predicted_probability"].to_numpy()
roc_values, bacc_values = [], []
for _ in range(2000):
    idx = rng.integers(0, len(observed), len(observed))
    if len(np.unique(observed[idx])) < 2:
        continue
    roc_values.append(roc_auc_score(observed[idx], probs[idx]))
    bacc_values.append(balanced_accuracy_score(observed[idx], (probs[idx] >= THRESHOLD).astype(int)))

ci_table = pd.DataFrame([
    {"metric": "ROC-AUC", "test_estimate": test_metrics["roc_auc"],
     "ci_2.5%": np.percentile(roc_values, 2.5), "ci_97.5%": np.percentile(roc_values, 97.5)},
    {"metric": "Balanced accuracy", "test_estimate": test_metrics["balanced_accuracy"],
     "ci_2.5%": np.percentile(bacc_values, 2.5), "ci_97.5%": np.percentile(bacc_values, 97.5)},
]).set_index("metric")
display(ci_table.round(3))

# ------------------------------------------------------------------------
# 10 · Review model features and save ordinary ML artifacts

print_step(10, 'Importance des variables et sauvegarde des resultats / modele')

# %% Cell 26
importance = (pd.DataFrame({"feature": selected_features,
                            "rf_impurity_importance": model.feature_importances_})
              .sort_values("rf_impurity_importance", ascending=False))
display(importance.round(3))
fig, ax = plt.subplots(figsize=(8, 3.8), constrained_layout=True)
ax.barh(importance["feature"][::-1], importance["rf_impurity_importance"][::-1], color="#2563eb")
ax.set(xlabel="Impurity-based feature importance", title="Model interpretation (exploratory)")
fig.savefig(OUTPUT_DIR / "feature_importance.png", dpi=160, bbox_inches="tight")
plt.close('all')

# %% Cell 27
results.to_csv(OUTPUT_DIR / "metrics.csv")
test_predictions.to_csv(OUTPUT_DIR / "test_predictions.csv", index=False)
ci_table.to_csv(OUTPUT_DIR / "test_uncertainty.csv")
importance.to_csv(OUTPUT_DIR / "feature_importance.csv", index=False)

bundle = {
    "input_columns": X.columns.tolist(),
    "log_columns": LOG_COLUMNS,
    "imputer": imputer,
    "feature_selector": selector,
    "classifier": model,
    "threshold": THRESHOLD,
    "selected_features": selected_features,
}
model_path = OUTPUT_DIR / "heart_failure_random_forest.joblib"
joblib.dump(bundle, model_path)
print("Saved trained model bundle:", model_path)
print("Saved results and figures to:", OUTPUT_DIR.resolve())


# BEGIN MLPROV CAPTURE 11
metadata = prepare_metadata(OUTPUT_DIR, 'save_model',
    model_file_path=str(model_path), model_format='joblib',
    model_checksum=sha256_file(model_path), save_date=utc())
recorder.save_model(**metadata)
# END MLPROV CAPTURE 11

# ------------------------------------------------------------------------
# 11 · Reload and verify inference

print_step(11, 'Rechargement du modele et verification des predictions')

# %% Cell 29
loaded = joblib.load(model_path)  # Only load joblib files from trusted sources.

def predict_from_raw(raw_features: pd.DataFrame, saved_bundle: dict) -> np.ndarray:
    expected = saved_bundle["input_columns"]
    missing = set(expected) - set(raw_features.columns)
    if missing:
        raise ValueError(f"Missing input features: {sorted(missing)}")
    x = raw_features.loc[:, expected].copy()
    x = pd.DataFrame(saved_bundle["imputer"].transform(x), columns=expected, index=x.index)
    for col in saved_bundle["log_columns"]:
        if (x[col] < 0).any():
            raise ValueError(f"Unexpected negative values for {col}")
        x[f"log1p_{col}"] = np.log1p(x[col])
    x = saved_bundle["feature_selector"].transform(x)
    return saved_bundle["classifier"].predict_proba(x)[:, 1]

reloaded_probability = predict_from_raw(X_test, loaded)
np.testing.assert_allclose(reloaded_probability,
                           test_predictions["predicted_probability"].to_numpy(),
                           rtol=0, atol=1e-12)
print("PASS — Loaded model reproduces the held-out test probabilities.")

# ------------------------------------------------------------------------
# Scientific interpretation and limitations

summary = {
    'dataset': 'heart_failure', 'raw_shape': [299, 13],
    'clean_shape': list(df.shape),
    'split_rows': {'train': len(X_train), 'test': len(X_test)},
    'selected_features': selected_features,
    'train_seconds': fit_seconds,
    'replay_check': 'passed',
    'model_path': str(model_path),
}
(OUTPUT_DIR / 'run_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
print(f"\nTERMINE — modele : {model_path}\nResultats : {OUTPUT_DIR}", flush=True)

# BEGIN MLPROV CAPTURE completed
write_json(OUTPUT_DIR / 'run_identity.json', {
    'status':'complete', 'dataflow_tag':DATAFLOW_TAG, 'df_version':DF_VERSION,
    'model_run_id':MODEL_RUN_ID, 'source_scope':descriptor['scope'],
    'database_sha256':descriptor['datamart']['database_sha256'],
    'dataset_sha256':extracted_checksum, 'query_sha256':descriptor['extraction']['query_sha256'],
    'model_sha256':sha256_file(model_path), 'm0_reference_script_sha256':descriptor['reference']['m0_script_sha256'],
    'executed_tasks':len(recorder.tasks), 'model_reload_check':'passed',
    'note':'Capture calls acknowledged; SQL persistence must be independently verified.'})
print('MLProv version:', DF_VERSION, '; stable tag:', DATAFLOW_TAG, '; tasks:', len(recorder.tasks))
# END MLPROV CAPTURE completed

