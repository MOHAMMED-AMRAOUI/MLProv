#!/usr/bin/env python3
"""M1 instrumenté explicitement : predire la readmission a moins de 30 jours.

Le CSV local est fourni dans data/. Le nettoyage, les splits, les transformations,
le modele et les sorties sont definis dans ce seul fichier.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
import uuid

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import VarianceThreshold
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score,
    matthews_corrcoef, precision_score, recall_score, roc_auc_score,
)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

SEED = 42
THRESHOLD = 0.5
SCRIPT_DIR = Path(__file__).resolve().parent


def print_step(number, title):
    print(f"\n{'=' * 68}\n[ETAPE {number:02d}] {title}\n{'=' * 68}", flush=True)


# BEGIN EVAL CAPTURE
import sys,hashlib,sqlite3,csv,platform,re
import sklearn
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'MLProvRecorder'), str(ROOT/'MLProvRecorder'), str(ROOT/'dfa-lib-python')]
from m1_support import prepare_metadata,sha256_file,utc,write_json,compact_json,fitted_encoder_state,fitted_scaler_state,missing_cell_count
from MLProvRecorder import MLProvRecorder
SCRIPT_DIR = ROOT / 'data/diabetes'
case = 'diabetes'
DATAFLOW_TAG = 'mlprov_'+case+'_m1'
# END EVAL CAPTURE

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=SCRIPT_DIR / 'diabetic_data.csv')
    parser.add_argument('--output-dir', type=Path, default=None)
    args = parser.parse_args()
    data_path = args.data.expanduser().resolve()
    if not data_path.is_file():
        parser.error(f'CSV absent : {data_path}')
    run_name = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid.uuid4().hex[:8]
    output_dir = args.output_dir.expanduser().resolve() if args.output_dir else ROOT / 'Evaluation_simple/sorties/diabetes_2000' / run_name
    output_dir.mkdir(parents=True, exist_ok=False)
    # BEGIN EVAL CAPTURE
    MODEL_RUN_ID = case + '_' + run_name
    split_hashes = {}
    recorder = MLProvRecorder(DATAFLOW_TAG, email='')
    # END EVAL CAPTURE

    print_step(1, 'Chargement des donnees')
    # BEGIN EVAL CAPTURE
    base = ROOT / 'data' / 'diabetes'
    source = base / 'public_source.sqlite3'
    query = (source.parent / 'extraction.sql').read_text()
    source_checksum = sha256_file(source)
    target = output_dir / 'extracted_dataset.csv'
    with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as con:
        con.execute('PRAGMA query_only=ON')
        if con.execute('PRAGMA query_only').fetchone()[0] != 1:
            raise RuntimeError('Read-only source access not confirmed')
        metadata = prepare_metadata(
            output_dir, 'datamart_access',
            datamart_name='LOCAL_PUBLIC_SQLITE_' + 'diabetes',
            datamart_version='sha256:' + source_checksum,
            snapshot_id=source_checksum,
            schema_version='raw_csv_text_v1',
            auth_ref='local_read_only',
            access_date=utc(),
            datamart_access_id=MODEL_RUN_ID,
        )
        recorder.datamart_access(**metadata)
        cur = con.execute(query)
        cols = [x[0] for x in cur.description]
        with target.open('w', newline='') as stream:
            writer = csv.writer(stream, lineterminator='\n')
            writer.writerow(cols)
            writer.writerows(cur)
    raw = pd.read_csv(target)
    pd.testing.assert_frame_equal(raw, pd.read_csv(data_path), check_exact=True)
    write_json(output_dir / 'source_evidence.json', {'original_csv_sha256': sha256_file(data_path), 'extracted_csv_sha256': sha256_file(target), 'parsed_data_exactly_equal': True, 'database_sha256': sha256_file(source), 'query_sha256': hashlib.sha256(query.encode()).hexdigest()})
    tables = re.findall('\\bFROM\\s+["\\[]?([A-Za-z_][A-Za-z_0-9]*)', query, re.I)
    if not tables:
        raise AssertionError('Cannot identify source table in executed SQL')
    metadata = prepare_metadata(
        output_dir, 'dataset_extraction',
        sql_query=query,
        query_hash=hashlib.sha256(query.encode()).hexdigest(),
        selected_tables=tables,
        selected_columns=cols,
        filter_conditions='none',
        join_conditions='none',
        cohort_criteria='all public source records',
        target_def='readmitted <30',
        dataset_id=MODEL_RUN_ID,
        dataset_path=str(target),
        dataset_checksum=sha256_file(target),
        n_rows=len(raw),
        n_columns=len(cols),
        extraction_date=utc(),
    )
    recorder.dataset_extraction(**metadata)
    metadata = prepare_metadata(
        output_dir, 'load_dataset',
        dataset_format='CSV',
        load_method='pandas.read_csv',
        load_params={},
        rows_loaded=len(raw),
        cols_loaded=len(cols),
        column_names=cols,
        column_types=raw.dtypes.astype(str).to_dict(),
        missing_summary=raw.isna().sum().astype(int).to_dict(),
    )
    recorder.load_dataset(**metadata)
    # END EVAL CAPTURE
    print(f'Fichier : {data_path}\nDimensions : {raw.shape[0]} lignes, {raw.shape[1]} colonnes')
    print(raw.head().to_string(index=False))
    required = {'readmitted', 'patient_nbr', 'encounter_id'}
    if not required.issubset(raw.columns):
        raise ValueError(f'Colonnes absentes : {sorted(required - set(raw.columns))}')

    print_step(2, 'Exploration et qualite des donnees')
    print('Distribution de readmitted :\n' + raw.readmitted.value_counts(dropna=False).to_string())
    print(f'Doublons exacts : {raw.duplicated().sum()}')
    print('Marqueurs ? par colonne :\n' + raw.eq('?').sum().loc[lambda values: values > 0].to_string())

    print_step(3, 'Nettoyage')
    df = raw.dropna(subset=['readmitted']).copy().replace('?', np.nan)
    if not set(df.readmitted.unique()).issubset({'<30', '>30', 'NO'}):
        raise ValueError('Labels readmitted inattendus')
    dropped_columns = [column for column in ['weight', 'payer_code', 'medical_specialty'] if column in df]
    df = df.drop(columns=dropped_columns)
    if 'gender' in df:
        df = df.loc[df.gender != 'Unknown/Invalid'].copy()
    df = df.drop_duplicates().reset_index(drop=True)
    if df.patient_nbr.isna().any():
        raise ValueError('patient_nbr manquant : impossible de garantir la separation des patients')
    print(f'Colonnes retirees : {dropped_columns}')
    print(f'Avant : {raw.shape} ; apres : {df.shape} ; lignes retirees : {len(raw) - len(df)}')

    # BEGIN EVAL CAPTURE
    out = output_dir
    metadata = prepare_metadata(
        output_dir, 'data_cleaning',
        dup_strategy='drop_duplicates',
        type_strategy='replace_question_mark_with_nan',
        rename_strategy='none',
        dropped_columns=dropped_columns,
        global_filters=['drop_missing_target'] + ['exclude_unknown_gender'],
        params={'target': 'readmitted <30'},
        rows_after_clean=len(df),
        cols_after_clean=df.shape[1],
        n_removed_dup=int(raw.dropna(subset=['readmitted']).replace('?', np.nan).drop(columns=dropped_columns).loc[lambda x: x.gender != 'Unknown/Invalid'].duplicated().sum()),
        n_removed_rows=len(raw) - len(df),
        modified_columns=[c for c in df.columns if raw[c].eq('?').any()],
        cleaning_summary={'raw_shape': list(raw.shape), 'clean_shape': list(df.shape)},
    )
    recorder.data_cleaning(**metadata)
    # END EVAL CAPTURE
    print_step(4, 'Definition des predicteurs et de la cible')
    y = (df.readmitted == '<30').astype(int)
    ids = df.encounter_id.astype(str)
    groups = df.patient_nbr
    X = df.drop(columns=['readmitted', 'encounter_id', 'patient_nbr'])
    print('Cible : 1 si readmitted == <30 ; 0 si NO ou >30')
    print(f'{X.shape[1]} predicteurs ; identifiants exclus de X')
    print('Classes :\n' + y.value_counts().sort_index().to_string())

    print_step(5, 'Split par patient : train / test (80/20)')
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=SEED)
    train_indices, test_indices = next(splitter.split(X, y, groups=groups))
    X_train, X_test = X.iloc[train_indices], X.iloc[test_indices]
    y_train, y_test = y.iloc[train_indices], y.iloc[test_indices]
    train_patients = set(groups.iloc[train_indices])
    test_patients = set(groups.iloc[test_indices])
    if not train_patients.isdisjoint(test_patients):
        raise AssertionError('Un patient apparait dans train et test')
    if y_train.nunique() != 2 or y_test.nunique() != 2:
        raise ValueError('Chaque partition doit contenir les deux classes')
    print(f'Train : {len(X_train)} sejours ; test : {len(X_test)} sejours')
    print(f'Patients : {len(train_patients)} train ; {len(test_patients)} test')
    print('Patients communs : 0 ; seed = 42 ; 80/20 porte sur les patients')

    # BEGIN EVAL CAPTURE
    df = df
    out = output_dir
    for k in ['train', 'test']:
        split_hashes[k] = hashlib.sha256(compact_json([int(i) for i in {'train': train_indices, 'test': test_indices}[k]]).encode()).hexdigest()
    metadata = prepare_metadata(
        output_dir, 'split_data',
        split_method='GroupShuffleSplit',
        train_size=0.8,
        val_size=0,
        test_size=0.2,
        k_folds=0,
        random_seed=42,
        strat_var='none',
        group_var='patient_nbr',
        train_rows=len(X_train),
        val_rows=0,
        test_rows=len(X_test),
        train_ids_hash=split_hashes['train'],
        val_ids_hash='not_used',
        test_ids_hash=split_hashes['test'],
        train_class_dist=y_train.value_counts().to_dict(),
        val_class_dist='not_used',
        test_class_dist=y_test.value_counts().to_dict(),
    )
    recorder.split_data(**metadata)
    # END EVAL CAPTURE
    print_step(6, 'Pretraitement ajuste uniquement sur train')
    numeric_columns = X_train.select_dtypes(include=['number', 'bool']).columns.tolist()
    categorical_columns = [column for column in X_train if column not in numeric_columns]
    numeric_pipeline = Pipeline([
        ('imputer', SimpleImputer(strategy='median')),
        ('scaler', StandardScaler(with_mean=False)),
    ])
    categorical_pipeline = Pipeline([
        ('imputer', SimpleImputer(strategy='most_frequent')),
        ('encoder', OneHotEncoder(handle_unknown='ignore', sparse_output=True)),
    ])
    preprocessor = ColumnTransformer([
        ('num', numeric_pipeline, numeric_columns),
        ('cat', categorical_pipeline, categorical_columns),
    ], remainder='drop')
    X_train_prepared = preprocessor.fit_transform(X_train)
    X_test_prepared = preprocessor.transform(X_test)
    feature_names = preprocessor.get_feature_names_out()
    print(f'Numeriques : {len(numeric_columns)} ; categorielles : {len(categorical_columns)}')
    print(f'Dimensions apres imputation / encodage : {X_train_prepared.shape}, {X_test_prepared.shape}')
    print('Aucune variable derivee supplementaire dans ce protocole.')

    # BEGIN EVAL CAPTURE
    df = df
    out = output_dir
    p = preprocessor
    numeric = numeric_columns
    cat = categorical_columns
    tr = p.named_transformers_
    learned = {'numeric_medians': tr['num'].named_steps['imputer'].statistics_.tolist(), 'categorical_modes': tr['cat'].named_steps['imputer'].statistics_.tolist()}
    learned['encoder'] = fitted_encoder_state(tr['cat'].named_steps['encoder'])
    learned['scaler'] = fitted_scaler_state(tr['num'].named_steps['scaler'])
    shape = X_train_prepared.shape
    metadata = prepare_metadata(
        output_dir, 'preprocessing',
        miss_strategy='train_fitted_imputation',
        impute_method='median_numeric_mode_categorical',
        encoding_method='OneHotEncoder',
        scaling_method='StandardScaler(with_mean=False)',
        outlier_strategy='none',
        params={'numeric_columns': numeric, 'categorical_columns': cat, 'learned': learned},
        fitted_on='train',
        applied_to=['train', 'test'],
        rows_after_prep=len(df),
        cols_after_prep=shape[1],
        modified_columns=list(X.columns),
        missing_after={'train': missing_cell_count(X_train_prepared), 'test': missing_cell_count(X_test_prepared)},
        applied_to_output={'train': list(shape), 'test': list(X_test_prepared.shape)},
    )
    recorder.preprocessing(**metadata)
    metadata = prepare_metadata(
        output_dir, 'feature_engineering',
        transf_type='none_passthrough',
        source_columns=[],
        transf_formula='none',
        params={},
        fitted_on='not_applicable',
        applied_to_config=['train', 'test'],
        created_features=[],
        rows_after_fe=len(df),
        cols_after_fe=shape[1],
        fe_summary='No additional engineered variables; encoding is in Preprocessing',
        applied_to_output=['train', 'test'],
    )
    recorder.feature_engineering(**metadata)
    # END EVAL CAPTURE
    print_step(7, 'Selection : retrait des variables constantes')
    selector = VarianceThreshold(threshold=0.0)
    X_train_selected = selector.fit_transform(X_train_prepared)
    X_test_selected = selector.transform(X_test_prepared)
    selected_features = feature_names[selector.get_support()].tolist()
    print(f'Avant : {len(feature_names)} ; apres : {len(selected_features)} variables')

    # BEGIN EVAL CAPTURE
    df = df
    out = output_dir
    selected = selected_features
    names = feature_names
    selector = selector
    metadata = prepare_metadata(
        output_dir, 'feature_selection',
        sel_method='VarianceThreshold' if selector is not None else 'none_passthrough',
        sel_params={'threshold': 0} if selector is not None else {},
        sel_metric='variance' if selector is not None else 'not_applicable',
        fitted_on='train' if selector is not None else 'not_applicable',
        applied_to_config=['train', 'test'],
        selected_features=selected,
        removed_features=[str(x) for x in names if x not in selected],
        importance_scores=selector.variances_.tolist() if selector is not None else [],
        feats_before_sel=len(names),
        feats_after_sel=len(selected),
        applied_to_output=['train', 'test'],
    )
    recorder.feature_selection(**metadata)
    # END EVAL CAPTURE
    print_step(8, 'Entrainement du RandomForestClassifier')
    model = RandomForestClassifier(
        n_estimators=2000, max_depth=12, min_samples_leaf=10,
        class_weight='balanced_subsample', random_state=SEED, n_jobs=-1,
    )
    print(model)
    started = time.perf_counter()
    model.fit(X_train_selected, y_train)
    train_seconds = time.perf_counter() - started
    print(f'Entrainement termine en {train_seconds:.4f} secondes')

    # BEGIN EVAL CAPTURE
    df = df
    out = output_dir
    model = model
    metadata = prepare_metadata(
        output_dir, 'train_model',
        algorithm_name=type(model).__name__,
        library_name='scikit-learn',
        library_version=sklearn.__version__,
        hyperparams=model.get_params(),
        random_seed=42,
        env_info={'python': platform.python_version(), 'numpy': np.__version__},
        model_run_id=MODEL_RUN_ID,
        model_name='diabetes',
        model_type='classification',
        train_duration=str(train_seconds),
        train_status='SUCCESS',
    )
    recorder.train_model(**metadata)
    # END EVAL CAPTURE
    print_step(9, 'Evaluation sur test')
    probabilities = model.predict_proba(X_test_selected)[:, 1]
    predictions = (probabilities >= THRESHOLD).astype(int)
    metrics = {
        'subset': 'test',
        'accuracy': accuracy_score(y_test, predictions),
        'balanced_accuracy': balanced_accuracy_score(y_test, predictions),
        'precision': precision_score(y_test, predictions, zero_division=0),
        'recall': recall_score(y_test, predictions, zero_division=0),
        'f1': f1_score(y_test, predictions, zero_division=0),
        'mcc': matthews_corrcoef(y_test, predictions),
        'roc_auc': roc_auc_score(y_test, probabilities),
    }
    print('TEST : ' + json.dumps(metrics, sort_keys=True))
    print('Matrice de confusion :\n', confusion_matrix(y_test, predictions, labels=[0, 1]))
    pd.DataFrame({
        'encounter_id': ids.iloc[test_indices].to_numpy(),
        'observed': y_test.to_numpy(), 'predicted_probability': probabilities,
        'predicted_class': predictions,
    }).to_csv(output_dir / 'test_predictions.csv', index=False)
    results = pd.DataFrame([metrics]).set_index('subset')

    # BEGIN EVAL CAPTURE
    df = df
    out = output_dir
    evaluation_rows = [('test.' + k, float(v)) for (k, v) in metrics.items() if k != 'subset']
    metadata = prepare_metadata(
        output_dir, 'evaluate_model',
        model_run_id=MODEL_RUN_ID,
        model_name='diabetes',
        metrics=evaluation_rows,
        metrics_list=[m[0] for m in evaluation_rows],
        threshold=0.5,
        eval_method='test_holdout',
        test_ref={'hash': split_hashes['test'], 'rows': len(y_test), 'threshold_applicable': True},
        confusion_matrix=confusion_matrix(y_test, predictions).tolist(),
        eval_date=utc(),
    )
    recorder.evaluate_model(**metadata)
    # END EVAL CAPTURE
    print_step(10, 'Sauvegarde des resultats et du modele')
    results.to_csv(output_dir / 'metrics.csv')
    pd.DataFrame({'feature': selected_features}).to_csv(output_dir / 'selected_features.csv', index=False)
    model_path = output_dir / 'diabetes_random_forest.joblib'
    joblib.dump({
        'preprocessor': preprocessor, 'selector': selector, 'model': model,
        'input_columns': X.columns.tolist(), 'selected_features': selected_features,
        'target': 'readmitted <30', 'threshold': THRESHOLD,
    }, model_path)
    print(f'Modele sauvegarde : {model_path}')

    # BEGIN EVAL CAPTURE
    df = df
    out = output_dir
    metadata = prepare_metadata(
        output_dir, 'save_model',
        model_file_path=str(model_path),
        model_format='joblib',
        model_checksum=sha256_file(model_path),
        save_date=utc(),
    )
    recorder.save_model(**metadata)
    # END EVAL CAPTURE
    print_step(11, 'Rechargement et verification des predictions')
    loaded = joblib.load(model_path)
    replay = loaded['selector'].transform(loaded['preprocessor'].transform(X_test))
    np.testing.assert_allclose(
        model.predict_proba(X_test_selected), loaded['model'].predict_proba(replay), rtol=0, atol=1e-12,
    )
    print('OK : le modele recharge reproduit les probabilites du test.')
    summary = {
        'dataset': 'diabetes', 'raw_shape': list(raw.shape), 'clean_shape': list(df.shape),
        'split_rows': {'train': len(X_train), 'test': len(X_test)},
        'split_patients': {'train': len(train_patients), 'test': len(test_patients)},
        'patient_overlap_train_test': 0,
        'train_seconds': train_seconds, 'selected_feature_count': len(selected_features),
        'replay_check': 'passed', 'model_path': str(model_path),
    }
    (output_dir / 'run_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    # BEGIN EVAL CAPTURE
    write_json(out / 'run_identity.json', {'status': 'complete', 'dataflow_tag': DATAFLOW_TAG, 'df_version': recorder.df_version, 'model_run_id': MODEL_RUN_ID, 'executed_tasks': len(recorder.tasks), 'model_reload_check': 'passed'})
    # END EVAL CAPTURE
    print(f'\nTERMINE — resultats : {output_dir}', flush=True)


if __name__ == '__main__':
    main()
