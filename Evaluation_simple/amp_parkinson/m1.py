#!/usr/bin/env python3
"""M1 instrumenté explicitement : estimation du score updrs_3 a la visite observee.

Entree : le combined.csv clinique/moleculaire du notebook source. Tous les
predicteurs autres que la cible sont conserves, y compris les identifiants et
les autres scores UPDRS. Le split est par lignes : ce protocole ne mesure pas
une prediction future ni la generalisation a des patients jamais vus.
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
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

SEED = 42
TARGET = 'updrs_3'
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
SCRIPT_DIR = ROOT / 'data/amp_parkinson'
case = 'amp_parkinson'
DATAFLOW_TAG = 'mlprov_'+case+'_m1'
# END EVAL CAPTURE

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=SCRIPT_DIR / 'combined.csv')
    parser.add_argument('--output-dir', type=Path, default=None)
    args = parser.parse_args()
    data_path = args.data.expanduser().resolve()
    if not data_path.is_file():
        parser.error(f'CSV absent : {data_path}')
    run_name = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid.uuid4().hex[:8]
    output_dir = args.output_dir.expanduser().resolve() if args.output_dir else ROOT / 'Evaluation_simple/sorties/amp_parkinson' / run_name
    output_dir.mkdir(parents=True, exist_ok=False)
    # BEGIN EVAL CAPTURE
    MODEL_RUN_ID = case + '_' + run_name
    split_hashes = {}
    recorder = MLProvRecorder(DATAFLOW_TAG, email='')
    # END EVAL CAPTURE

    print_step(1, 'Chargement du fichier clinique et moleculaire')
    # BEGIN EVAL CAPTURE
    base = ROOT / 'data' / 'amp_parkinson'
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
            datamart_name='LOCAL_PUBLIC_SQLITE_' + 'amp_parkinson',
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
        target_def='observed visit updrs_3',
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
    required = {TARGET, 'patient_id', 'visit_month'}
    if not required.issubset(raw.columns):
        raise ValueError(f'Colonnes absentes : {sorted(required - set(raw.columns))}')
    if not any('NPX' in column or 'Peptide' in column for column in raw):
        raise ValueError('Le CSV doit contenir les mesures moleculaires AMP')

    print_step(2, 'Exploration et valeurs manquantes')
    print(f'Nombre de patients : {raw.patient_id.nunique()}')
    print('Valeurs manquantes par colonne :\n' + raw.isna().sum().to_string())
    print('Distribution du score cible :\n' + raw[TARGET].describe().to_string())

    print_step(3, 'Nettoyage de la cible')
    df = raw.dropna(subset=[TARGET]).reset_index(drop=True)
    if not pd.api.types.is_numeric_dtype(df[TARGET]) or not np.isfinite(df[TARGET]).all():
        raise ValueError('updrs_3 doit contenir des scores numeriques finis')
    print(f'Cibles manquantes exclues : {len(raw) - len(df)} ; lignes conservees : {len(df)}')
    print('Les valeurs manquantes des predicteurs seront imputees apres le split.')

    # BEGIN EVAL CAPTURE
    out = output_dir
    metadata = prepare_metadata(
        output_dir, 'data_cleaning',
        dup_strategy='retain',
        type_strategy='numeric_target_validation',
        rename_strategy='none',
        dropped_columns=[],
        global_filters=['drop_missing_target'] + [],
        params={'target': 'updrs_3'},
        rows_after_clean=len(df),
        cols_after_clean=df.shape[1],
        n_removed_dup=0,
        n_removed_rows=len(raw) - len(df),
        modified_columns=[],
        cleaning_summary={'raw_shape': list(raw.shape), 'clean_shape': list(df.shape)},
    )
    recorder.data_cleaning(**metadata)
    # END EVAL CAPTURE
    print_step(4, 'Definition des predicteurs et de la cible')
    X = df.drop(columns=[TARGET])
    y = df[TARGET]
    print(f'Cible : {TARGET} ; nombre de predicteurs : {X.shape[1]}')
    print('Predicteurs : ' + ', '.join(X.columns))
    print('Les statistiques peptide/proteine sont deja presentes dans le CSV : aucune jointure a executer.')
    print('Aucune variable derivee ni selection supplementaire dans ce protocole.')

    print_step(5, 'Split train / test par lignes (80/20)')
    positions = np.arange(len(X))
    train_indices, test_indices = train_test_split(
        positions, test_size=0.20, random_state=SEED,
    )
    if len(train_indices) < 2 or len(test_indices) < 2:
        raise ValueError('Chaque partition doit contenir au moins deux observations')
    X_train, X_test = X.iloc[train_indices], X.iloc[test_indices]
    y_train, y_test = y.iloc[train_indices], y.iloc[test_indices]
    if set(train_indices) & set(test_indices):
        raise AssertionError('Une observation apparait dans train et test')
    patient_overlap = len(
        set(df.patient_id.iloc[train_indices]) & set(df.patient_id.iloc[test_indices])
    )
    print(f'Train : {len(X_train)} ; test : {len(X_test)} ; seed = 42')
    print(f'Patients communs train/test : {patient_overlap} (split par lignes comme dans le notebook)')

    # BEGIN EVAL CAPTURE
    df = df
    out = output_dir
    for k in ['train', 'test']:
        split_hashes[k] = hashlib.sha256(compact_json([int(i) for i in {'train': train_indices, 'test': test_indices}[k]]).encode()).hexdigest()
    metadata = prepare_metadata(
        output_dir, 'split_data',
        split_method='train_test_split_rows',
        train_size=0.8,
        val_size=0,
        test_size=0.2,
        k_folds=0,
        random_seed=42,
        strat_var='none',
        group_var='none',
        train_rows=len(X_train),
        val_rows=0,
        test_rows=len(X_test),
        train_ids_hash=split_hashes['train'],
        val_ids_hash='not_used',
        test_ids_hash=split_hashes['test'],
        train_class_dist='regression',
        val_class_dist='not_used',
        test_class_dist='regression',
    )
    recorder.split_data(**metadata)
    # END EVAL CAPTURE
    print_step(6, 'Pretraitement ajuste uniquement sur train')
    numeric_columns = X_train.select_dtypes(include='number').columns.tolist()
    categorical_columns = [column for column in X_train if column not in numeric_columns]
    preprocessor = Pipeline([
        ('columns', ColumnTransformer([
            ('cat', OneHotEncoder(handle_unknown='ignore'), categorical_columns),
            ('num', SimpleImputer(strategy='mean'), numeric_columns),
        ])),
        ('scaler', StandardScaler(with_mean=False)),
    ])
    X_train_prepared = preprocessor.fit_transform(X_train)
    X_test_prepared = preprocessor.transform(X_test)
    print(f'Numeriques : {len(numeric_columns)} ; categorielles : {len(categorical_columns)}')
    print('Imputation numerique : moyenne du train ; categories : OneHotEncoder ; scaling : StandardScaler')
    print(f'Dimensions transformees : {X_train_prepared.shape}, {X_test_prepared.shape}')

    # BEGIN EVAL CAPTURE
    df = df
    out = output_dir
    p = preprocessor
    numeric = numeric_columns
    cat = categorical_columns
    learned = {'numeric_means': p.named_steps['columns'].named_transformers_['num'].statistics_.tolist()}
    learned['encoder'] = fitted_encoder_state(p.named_steps['columns'].named_transformers_['cat'])
    learned['scaler'] = fitted_scaler_state(p.named_steps['scaler'])
    shape = X_train_prepared.shape
    metadata = prepare_metadata(
        output_dir, 'preprocessing',
        miss_strategy='train_fitted_imputation',
        impute_method='mean_numeric',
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
    selected = preprocessor.get_feature_names_out().tolist()
    names = selected
    selector = None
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
    print_step(7, 'Entrainement du RandomForestRegressor')
    model = RandomForestRegressor(n_estimators=10, random_state=SEED, n_jobs=-1)
    print(model)
    started = time.perf_counter()
    model.fit(X_train_prepared, y_train)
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
        model_name='amp_parkinson',
        model_type='regression',
        train_duration=str(train_seconds),
        train_status='SUCCESS',
    )
    recorder.train_model(**metadata)
    # END EVAL CAPTURE
    print_step(8, 'Evaluation sur test : MAE, RMSE et R2')
    predictions = model.predict(X_test_prepared)
    metrics = {
        'subset': 'test',
        'mae': mean_absolute_error(y_test, predictions),
        'rmse': float(np.sqrt(mean_squared_error(y_test, predictions))),
        'r2': r2_score(y_test, predictions),
    }
    print('TEST : ' + json.dumps(metrics, sort_keys=True))
    pd.DataFrame({
        'row_index': test_indices,
        'patient_id': df.patient_id.iloc[test_indices].to_numpy(),
        'observed': y_test.to_numpy(), 'predicted': predictions,
    }).to_csv(output_dir / 'test_predictions.csv', index=False)
    results = pd.DataFrame([metrics]).set_index('subset')

    # BEGIN EVAL CAPTURE
    df = df
    out = output_dir
    evaluation_rows = [('test.' + k, float(v)) for (k, v) in metrics.items() if k != 'subset']
    metadata = prepare_metadata(
        output_dir, 'evaluate_model',
        model_run_id=MODEL_RUN_ID,
        model_name='amp_parkinson',
        metrics=evaluation_rows,
        metrics_list=[m[0] for m in evaluation_rows],
        threshold=0,
        eval_method='test_holdout',
        test_ref={'hash': split_hashes['test'], 'rows': len(y_test), 'threshold_applicable': False},
        confusion_matrix='not_applicable_regression',
        eval_date=utc(),
    )
    recorder.evaluate_model(**metadata)
    # END EVAL CAPTURE
    print_step(9, 'Sauvegarde des resultats et du modele')
    results.to_csv(output_dir / 'metrics.csv')
    model_path = output_dir / 'amp_parkinson_random_forest.joblib'
    joblib.dump({
        'preprocessor': preprocessor, 'model': model, 'input_columns': X.columns.tolist(),
        'target': TARGET, 'prediction_scope': 'observed visit, row holdout',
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
    print_step(10, 'Rechargement et verification des predictions')
    loaded = joblib.load(model_path)
    replay = loaded['preprocessor'].transform(X_test)
    np.testing.assert_allclose(
        model.predict(X_test_prepared), loaded['model'].predict(replay), rtol=0, atol=1e-12,
    )
    print('OK : le modele recharge reproduit les predictions du test.')
    summary = {
        'dataset': 'amp_parkinson', 'raw_shape': list(raw.shape), 'clean_shape': list(df.shape),
        'split_rows': {'train': len(X_train), 'test': len(X_test)},
        'patient_overlap_train_test': patient_overlap,
        'train_seconds': train_seconds, 'replay_check': 'passed', 'model_path': str(model_path),
    }
    (output_dir / 'run_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    # BEGIN EVAL CAPTURE
    write_json(out / 'run_identity.json', {'status': 'complete', 'dataflow_tag': DATAFLOW_TAG, 'df_version': recorder.df_version, 'model_run_id': MODEL_RUN_ID, 'executed_tasks': len(recorder.tasks), 'model_reload_check': 'passed'})
    # END EVAL CAPTURE
    print(f'\nTERMINE — resultats : {output_dir}', flush=True)


if __name__ == '__main__':
    main()
