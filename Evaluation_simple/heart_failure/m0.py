"""M0 : même accès SQL et mêmes calculs que M1, sans capture de provenance."""
from __future__ import annotations

def print_step(number, title):
    print(f"\n{'=' * 68}\n[ETAPE {number:02d}] {title}\n{'=' * 68}", flush=True)
import os as _cli_os
if not _cli_os.environ.get('DISPLAY'):
    _cli_os.environ.setdefault('MPLBACKEND', 'Agg')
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
from sklearn.metrics import average_precision_score, balanced_accuracy_score, brier_score_loss, confusion_matrix, ConfusionMatrixDisplay, f1_score, matthews_corrcoef, precision_score, recall_score, roc_auc_score, RocCurveDisplay, PrecisionRecallDisplay
from sklearn.model_selection import train_test_split
SEED = 42
TARGET = 'DEATH_EVENT'
TEST_FRACTION = 0.2
THRESHOLD = 0.5
N_SELECTED_FEATURES = 8
LOG_COLUMNS = ('creatinine_phosphokinase', 'serum_creatinine')
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parents[1]
DATAFLOW_TAG = 'mlprov_heartfailure_m1'
MODEL_NAME = 'HeartFailure_RandomForest'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--descriptor', type=Path, default=PROJECT_ROOT / 'data/heart_failure/source_descriptor.json')
parser.add_argument('--output-dir', type=Path, default=None)
parser.add_argument('--dfa-url', default=os.environ.get('DFA_URL', 'http://localhost:22000/'))
args = parser.parse_args()
(descriptor, source_paths, extraction_query) = load_descriptor(args.descriptor, PROJECT_ROOT)
run_name = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid.uuid4().hex[:8]
OUTPUT_DIR = args.output_dir.expanduser().resolve() if args.output_dir else SCRIPT_DIR / 'results' / run_name
DATA_PATH = OUTPUT_DIR / 'extracted_dataset.csv'
if max(len(str(DATA_PATH)), len(str(OUTPUT_DIR / 'heart_failure_random_forest.joblib'))) > 300:
    parser.error('Output path exceeds the existing FILE attribute limit (300)')
OUTPUT_DIR.mkdir(parents=True, exist_ok=False)
os.environ['DFA_URL'] = args.dfa_url
sys.path[:0] = [str(PROJECT_ROOT / 'MLProvRecorder'), str(PROJECT_ROOT / 'dfa-lib-python')]
MODEL_RUN_ID = 'heart_failure_' + run_name
print(f'Python {platform.python_version()} | pandas {pd.__version__} | scikit-learn {sklearn.__version__}')
print(f'Dataset: {DATA_PATH}')
print(f'Results: {OUTPUT_DIR}')

def display(value):
    if value.__class__.__name__ == 'Styler' and hasattr(value, 'data'):
        value = value.data
    if hasattr(value, 'to_string'):
        print(value.to_string())
    else:
        print(value)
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
if sha256_file(database) != descriptor['datamart']['database_sha256']:
    raise RuntimeError('Source database fingerprint changed during access')
write_json(OUTPUT_DIR / 'source_access_evidence.json', {'scope': descriptor['scope'], 'database': str(database), 'database_sha256': descriptor['datamart']['database_sha256'], 'query_sha256': descriptor['extraction']['query_sha256'], 'sqlite_version': engine_version, 'access_id': access_id, 'access_started_utc': access_started, 'extraction_started_utc': extraction_started, 'extraction_finished_utc': extraction_finished, 'source_database_unchanged': True, 'm0_input_bytes_identical': True, 'csv_sha256': extracted_checksum, 'rows': extracted_rows, 'columns': observed_columns})
print_step(1, 'Chargement du CSV')
df = pd.read_csv(DATA_PATH)
print(f'Loaded: {len(df)} rows × {df.shape[1]} columns')
display(df.head())
print_step(2, 'Exploration et verification du schema')
EXPECTED_COLUMNS = {'age', 'anaemia', 'creatinine_phosphokinase', 'diabetes', 'ejection_fraction', 'high_blood_pressure', 'platelets', 'serum_creatinine', 'serum_sodium', 'sex', 'smoking', 'time', TARGET}
if set(df.columns) != EXPECTED_COLUMNS:
    raise ValueError(f'Unexpected schema. Missing: {sorted(EXPECTED_COLUMNS - set(df.columns))}; extra: {sorted(set(df.columns) - EXPECTED_COLUMNS)}')
if len(df) != 299:
    raise ValueError(f'Expected 299 rows in the original UCI CSV; found {len(df)}.')
schema = pd.DataFrame({'dtype': df.dtypes.astype(str), 'missing': df.isna().sum(), 'unique_values': df.nunique(dropna=True)})
display(schema)
display(df.describe().T.round(2))
print('Exact matching rows:', int(df.duplicated().sum()), '(not automatically deleted)')
print('Target distribution:')
display(df[TARGET].value_counts(dropna=False).sort_index().rename('observations').to_frame())
(fig, axes) = plt.subplots(1, 3, figsize=(13, 3.5), constrained_layout=True)
df[TARGET].value_counts().sort_index().plot.bar(ax=axes[0], color=['#64748b', '#2563eb'])
axes[0].set(title='Observed outcome', xlabel='DEATH_EVENT', ylabel='Patients')
axes[0].tick_params(axis='x', rotation=0)
for (variable, axis) in zip(['ejection_fraction', 'serum_creatinine'], axes[1:]):
    for (label, color) in [(0, '#64748b'), (1, '#2563eb')]:
        axis.hist(df.loc[df[TARGET] == label, variable].dropna(), bins=18, alpha=0.5, label=f'Event={label}', color=color)
    axis.set(title=variable.replace('_', ' ').title(), xlabel=variable, ylabel='Frequency')
    axis.legend(fontsize=8)
plt.close('all')
print_step(3, 'Nettoyage et controles cliniques')
non_numeric = df.select_dtypes(exclude=['number']).columns.tolist()
if non_numeric:
    raise TypeError(f'Expected numeric UCI columns, found nonnumeric: {non_numeric}')
n_before_cleaning = len(df)
df = df.replace([np.inf, -np.inf], np.nan)
df = df.dropna(subset=[TARGET]).copy()
if not df[TARGET].isin([0, 1]).all():
    raise ValueError('DEATH_EVENT must contain only 0 and 1.')
df[TARGET] = df[TARGET].astype(int)
BINARY_COLUMNS = ['anaemia', 'diabetes', 'high_blood_pressure', 'sex', 'smoking']
for col in BINARY_COLUMNS:
    if not df[col].dropna().isin([0, 1]).all():
        raise ValueError(f'Unexpected binary coding in {col}.')
if (df['age'].dropna() <= 0).any():
    raise ValueError('Non-positive age detected.')
if (df['ejection_fraction'].dropna() < 0).any() or (df['ejection_fraction'].dropna() > 100).any():
    raise ValueError('Ejection fraction must be a percentage between 0 and 100.')
for col in ['creatinine_phosphokinase', 'serum_creatinine', 'platelets', 'serum_sodium']:
    if (df[col].dropna() < 0).any():
        raise ValueError(f'Negative laboratory value detected in {col}.')
print(f'Rows before / after cleaning: {n_before_cleaning} / {len(df)}')
print(f'Rows removed for missing target: {n_before_cleaning - len(df)}')
print(f'Exact duplicate rows retained: {int(df.duplicated().sum())}')
print(f'Missing predictor values still present: {int(df.drop(columns=TARGET).isna().sum().sum())}')
print_step(4, 'Definition de X/y et split train / test')
X = df.drop(columns=[TARGET, 'time'])
y = df[TARGET]
(X_train, X_test, y_train, y_test) = train_test_split(X, y, test_size=TEST_FRACTION, stratify=y, random_state=SEED)
assert not set(X_train.index) & set(X_test.index)
assert len(X_train) + len(X_test) == len(df)
split_summary = pd.DataFrame({'subset': ['train', 'test'], 'rows': [len(X_train), len(X_test)], 'positive': [int(y_train.sum()), int(y_test.sum())], 'positive_rate': [float(y_train.mean()), float(y_test.mean())]}).set_index('subset')
display(split_summary.style.format({'positive_rate': '{:.1%}'}))
print_step(5, 'Imputation : apprentissage des medianes sur train')
imputer = SimpleImputer(strategy='median')
X_train_preprocessed = pd.DataFrame(imputer.fit_transform(X_train), columns=X.columns, index=X_train.index)
X_test_preprocessed = pd.DataFrame(imputer.transform(X_test), columns=X.columns, index=X_test.index)
assert X_train_preprocessed.notna().all().all()
assert X_test_preprocessed.notna().all().all()
print('Numeric features:', X_train_preprocessed.shape[1])
print('Missing cells after preprocessing:', sum((int(a.isna().sum().sum()) for a in (X_train_preprocessed, X_test_preprocessed))))
print_step(6, 'Creation des deux variables log1p')

def add_log_features(features: pd.DataFrame) -> pd.DataFrame:
    transformed = features.copy()
    for col in LOG_COLUMNS:
        if (transformed[col] < 0).any():
            raise ValueError(f'log1p requires non-negative values: {col}')
        transformed[f'log1p_{col}'] = np.log1p(transformed[col])
    return transformed
X_train_engineered = add_log_features(X_train_preprocessed)
X_test_engineered = add_log_features(X_test_preprocessed)
assert X_train_engineered.columns.equals(X_test_engineered.columns)
print('Feature count before / after engineering:', X_train_preprocessed.shape[1], '/', X_train_engineered.shape[1])
display(X_train_engineered.loc[:, [*LOG_COLUMNS, *(f'log1p_{v}' for v in LOG_COLUMNS)]].head())
print_step(7, 'Selection de huit variables sur train')
selector = SelectKBest(score_func=f_classif, k=N_SELECTED_FEATURES)
feature_names = X_train_engineered.columns.to_numpy()
X_train_selected = selector.fit_transform(X_train_engineered, y_train)
X_test_selected = selector.transform(X_test_engineered)
selected_features = feature_names[selector.get_support()].tolist()
selection_table = pd.DataFrame({'feature': feature_names, 'ANOVA_F': selector.scores_, 'selected': selector.get_support()}).sort_values('ANOVA_F', ascending=False)
print('Selected features:', selected_features)
display(selection_table.reset_index(drop=True).round(3))
assert X_train_selected.shape[1] == N_SELECTED_FEATURES
print_step(8, 'Entrainement du RandomForestClassifier')
model = RandomForestClassifier(n_estimators=100, max_depth=10, min_samples_split=5, class_weight='balanced', random_state=SEED, n_jobs=1)
t0 = time.perf_counter()
model.fit(X_train_selected, y_train)
fit_seconds = time.perf_counter() - t0
print(f'Fitted {type(model).__name__} on {len(X_train_selected)} observations in {fit_seconds:.4f} s')
print_step(9, 'Evaluation sur test')

def evaluate_classifier(estimator, features, labels, split_name: str):
    probability = estimator.predict_proba(features)[:, 1]
    predicted = (probability >= THRESHOLD).astype(int)
    (tn, fp, fn, tp) = confusion_matrix(labels, predicted, labels=[0, 1]).ravel()
    metrics = {'subset': split_name, 'n': len(labels), 'balanced_accuracy': balanced_accuracy_score(labels, predicted), 'precision': precision_score(labels, predicted, zero_division=0), 'recall_sensitivity': recall_score(labels, predicted, zero_division=0), 'specificity': tn / (tn + fp) if tn + fp else np.nan, 'negative_predictive_value': tn / (tn + fn) if tn + fn else np.nan, 'f1_score': f1_score(labels, predicted, zero_division=0), 'mcc': matthews_corrcoef(labels, predicted), 'roc_auc': roc_auc_score(labels, probability) if len(np.unique(labels)) == 2 else np.nan, 'average_precision': average_precision_score(labels, probability), 'brier_score': brier_score_loss(labels, probability), 'tn': int(tn), 'fp': int(fp), 'fn': int(fn), 'tp': int(tp)}
    predictions = pd.DataFrame({'row_index': labels.index, 'observed': labels.to_numpy(), 'predicted_probability': probability, 'predicted_class': predicted})
    return (metrics, predictions)
(test_metrics, test_predictions) = evaluate_classifier(model, X_test_selected, y_test, 'test')
results = pd.DataFrame([test_metrics]).set_index('subset')
display(results.T.round(3))
(fig, axes) = plt.subplots(1, 3, figsize=(13, 3.7), constrained_layout=True)
RocCurveDisplay.from_predictions(y_test, test_predictions['predicted_probability'], ax=axes[0], name='Random Forest')
axes[0].plot([0, 1], [0, 1], '--', color='gray', linewidth=1)
axes[0].set_title('Test ROC')
PrecisionRecallDisplay.from_predictions(y_test, test_predictions['predicted_probability'], ax=axes[1], name='Random Forest')
axes[1].set_title('Test precision–recall')
ConfusionMatrixDisplay.from_predictions(y_test, test_predictions['predicted_class'], labels=[0, 1], ax=axes[2], colorbar=False)
axes[2].set_title('Test confusion matrix (0.50)')
fig.savefig(OUTPUT_DIR / 'test_evaluation.png', dpi=160, bbox_inches='tight')
plt.close('all')
print('\nIncertitude test : bootstrap de 2000 tirages, sans reentrainement.', flush=True)
rng = np.random.default_rng(SEED + 1)
observed = test_predictions['observed'].to_numpy()
probs = test_predictions['predicted_probability'].to_numpy()
(roc_values, bacc_values) = ([], [])
for _ in range(2000):
    idx = rng.integers(0, len(observed), len(observed))
    if len(np.unique(observed[idx])) < 2:
        continue
    roc_values.append(roc_auc_score(observed[idx], probs[idx]))
    bacc_values.append(balanced_accuracy_score(observed[idx], (probs[idx] >= THRESHOLD).astype(int)))
ci_table = pd.DataFrame([{'metric': 'ROC-AUC', 'test_estimate': test_metrics['roc_auc'], 'ci_2.5%': np.percentile(roc_values, 2.5), 'ci_97.5%': np.percentile(roc_values, 97.5)}, {'metric': 'Balanced accuracy', 'test_estimate': test_metrics['balanced_accuracy'], 'ci_2.5%': np.percentile(bacc_values, 2.5), 'ci_97.5%': np.percentile(bacc_values, 97.5)}]).set_index('metric')
display(ci_table.round(3))
print_step(10, 'Importance des variables et sauvegarde des resultats / modele')
importance = pd.DataFrame({'feature': selected_features, 'rf_impurity_importance': model.feature_importances_}).sort_values('rf_impurity_importance', ascending=False)
display(importance.round(3))
(fig, ax) = plt.subplots(figsize=(8, 3.8), constrained_layout=True)
ax.barh(importance['feature'][::-1], importance['rf_impurity_importance'][::-1], color='#2563eb')
ax.set(xlabel='Impurity-based feature importance', title='Model interpretation (exploratory)')
fig.savefig(OUTPUT_DIR / 'feature_importance.png', dpi=160, bbox_inches='tight')
plt.close('all')
results.to_csv(OUTPUT_DIR / 'metrics.csv')
test_predictions.to_csv(OUTPUT_DIR / 'test_predictions.csv', index=False)
ci_table.to_csv(OUTPUT_DIR / 'test_uncertainty.csv')
importance.to_csv(OUTPUT_DIR / 'feature_importance.csv', index=False)
bundle = {'input_columns': X.columns.tolist(), 'log_columns': LOG_COLUMNS, 'imputer': imputer, 'feature_selector': selector, 'classifier': model, 'threshold': THRESHOLD, 'selected_features': selected_features}
model_path = OUTPUT_DIR / 'heart_failure_random_forest.joblib'
joblib.dump(bundle, model_path)
print('Saved trained model bundle:', model_path)
print('Saved results and figures to:', OUTPUT_DIR.resolve())
print_step(11, 'Rechargement du modele et verification des predictions')
loaded = joblib.load(model_path)

def predict_from_raw(raw_features: pd.DataFrame, saved_bundle: dict) -> np.ndarray:
    expected = saved_bundle['input_columns']
    missing = set(expected) - set(raw_features.columns)
    if missing:
        raise ValueError(f'Missing input features: {sorted(missing)}')
    x = raw_features.loc[:, expected].copy()
    x = pd.DataFrame(saved_bundle['imputer'].transform(x), columns=expected, index=x.index)
    for col in saved_bundle['log_columns']:
        if (x[col] < 0).any():
            raise ValueError(f'Unexpected negative values for {col}')
        x[f'log1p_{col}'] = np.log1p(x[col])
    x = saved_bundle['feature_selector'].transform(x)
    return saved_bundle['classifier'].predict_proba(x)[:, 1]
reloaded_probability = predict_from_raw(X_test, loaded)
np.testing.assert_allclose(reloaded_probability, test_predictions['predicted_probability'].to_numpy(), rtol=0, atol=1e-12)
print('PASS — Loaded model reproduces the held-out test probabilities.')
summary = {'dataset': 'heart_failure', 'raw_shape': [299, 13], 'clean_shape': list(df.shape), 'split_rows': {'train': len(X_train), 'test': len(X_test)}, 'selected_features': selected_features, 'train_seconds': fit_seconds, 'replay_check': 'passed', 'model_path': str(model_path)}
(OUTPUT_DIR / 'run_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
print(f'\nTERMINE — modele : {model_path}\nResultats : {OUTPUT_DIR}', flush=True)
