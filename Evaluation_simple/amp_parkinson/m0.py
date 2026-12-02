#!/usr/bin/env python3
"""M0 : même accès SQL et mêmes calculs que M1, sans capture de provenance."""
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


import sys, hashlib, sqlite3, csv, platform, re
import sklearn
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'MLProvRecorder'), str(ROOT / 'MLProvRecorder'), str(ROOT / 'dfa-lib-python')]
from m1_support import prepare_metadata, sha256_file, utc, write_json, compact_json
SCRIPT_DIR = ROOT / 'data/amp_parkinson'
case = 'amp_parkinson'
DATAFLOW_TAG = 'mlprov_' + case + '_m1'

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

    print_step(1, 'Chargement du fichier clinique et moleculaire')
    base = ROOT / 'data' / 'amp_parkinson'
    source = base / 'public_source.sqlite3'
    query = (source.parent / 'extraction.sql').read_text()
    target = output_dir / 'extracted_dataset.csv'
    with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as con:
        con.execute('PRAGMA query_only=ON')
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

    print_step(7, 'Entrainement du RandomForestRegressor')
    model = RandomForestRegressor(n_estimators=10, random_state=SEED, n_jobs=-1)
    print(model)
    started = time.perf_counter()
    model.fit(X_train_prepared, y_train)
    train_seconds = time.perf_counter() - started
    print(f'Entrainement termine en {train_seconds:.4f} secondes')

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

    print_step(9, 'Sauvegarde des resultats et du modele')
    results.to_csv(output_dir / 'metrics.csv')
    model_path = output_dir / 'amp_parkinson_random_forest.joblib'
    joblib.dump({
        'preprocessor': preprocessor, 'model': model, 'input_columns': X.columns.tolist(),
        'target': TARGET, 'prediction_scope': 'observed visit, row holdout',
    }, model_path)
    print(f'Modele sauvegarde : {model_path}')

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
    print(f'\nTERMINE — resultats : {output_dir}', flush=True)


if __name__ == '__main__':
    main()
