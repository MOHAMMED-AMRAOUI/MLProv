"""Metadata serialization and source validation only. No scientific ML operations."""
from __future__ import annotations
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import numpy as np


def utc():
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def _json_default(value):
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError('Unsupported metadata type: ' + type(value).__name__)


def compact_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(',', ':'), default=_json_default)


def write_json(path, value):
    Path(path).write_text(json.dumps(value, sort_keys=True, indent=2,
        ensure_ascii=True, allow_nan=False, default=_json_default) + '\n')


def load_descriptor(path, project_root):
    descriptor = json.loads(Path(path).read_text())
    if descriptor.get('descriptor_format_version') != 1:
        raise ValueError('Unsupported source descriptor version')
    if descriptor.get('scope') != 'local_public_csv_sqlite_test':
        raise ValueError('Descriptor must explicitly identify the local test source')
    pairs = [('datamart', 'database_path', 'database_sha256'),
             ('extraction', 'query_file', 'query_sha256'),
             ('reference', 'csv_path', 'csv_sha256'),
             ('reference', 'm0_script_path', 'm0_script_sha256')]
    resolved = {}
    for section, key, checksum in pairs:
        original = Path(descriptor[section][key])
        candidate = (project_root / original).resolve() if not original.is_absolute() else original.resolve()
        if not candidate.is_file():
            raise FileNotFoundError(candidate)
        if sha256_file(candidate) != descriptor[section][checksum]:
            raise ValueError('Source fingerprint mismatch: ' + key)
        resolved[key] = candidate
    query = resolved['query_file'].read_text()
    if hashlib.sha256(query.encode('utf-8')).hexdigest() != descriptor['extraction']['query_sha256']:
        raise ValueError('Executed query text differs from its file fingerprint')
    return descriptor, resolved, query


def prepare_metadata(output, stage, **values):
    directory = output / 'capture_metadata'
    directory.mkdir(exist_ok=True)
    original_file = directory / (stage + '.json')
    write_json(original_file, values)
    sent = {}
    for key, value in values.items():
        if isinstance(value, (dict, list)) and key != 'metrics':
            value = compact_json(value)
        if isinstance(value, str):
            long_text = stage == 'preprocessing' and key in {'params', 'missing_after'}
            if "'" in value or (len(value) > 500 and not long_text):
                checksum = hashlib.sha256(compact_json(values[key]).encode('utf-8')).hexdigest()
                value = 'artifact:' + str(original_file) + '#' + key + ';sha256=' + checksum
            if len(value) > 500 and not long_text:
                raise ValueError('Metadata reference exceeds TEXT(500): ' + key)
            if key in {'dataset_path', 'model_file_path'} and len(value) > 300:
                raise ValueError('FILE path exceeds 300 characters: ' + key)
        sent[key] = value
    write_json(directory / (stage + '.transmitted.json'), sent)
    return sent


def _safe_fitted_value(value):
    """Preserve fitted state as strict JSON, including explicit NaN/Inf markers."""
    if isinstance(value, np.ndarray):
        return _safe_fitted_value(value.tolist())
    if isinstance(value, np.generic):
        return _safe_fitted_value(value.item())
    if isinstance(value, float) and not np.isfinite(value):
        return {'nonfinite_float': 'nan' if np.isnan(value) else ('inf' if value > 0 else '-inf')}
    if isinstance(value, (list, tuple)):
        return [_safe_fitted_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _safe_fitted_value(item) for key, item in value.items()}
    return value


def fitted_encoder_state(encoder):
    """Describe an already-fitted encoder; never fit or alter the estimator."""
    return _safe_fitted_value({
        'class': type(encoder).__name__,
        'handle_unknown': encoder.handle_unknown,
        'drop': encoder.drop,
        'min_frequency': encoder.min_frequency,
        'max_categories': encoder.max_categories,
        'categories': encoder.categories_,
        'drop_idx': encoder.drop_idx_,
        'n_features_in': encoder.n_features_in_,
        'feature_names_in': getattr(encoder, 'feature_names_in_', None),
    })


def fitted_scaler_state(scaler):
    """Describe the learned StandardScaler state without changing it."""
    return _safe_fitted_value({
        'class': type(scaler).__name__,
        'with_mean': scaler.with_mean,
        'with_std': scaler.with_std,
        'mean': scaler.mean_,
        'variance': scaler.var_,
        'scale': scaler.scale_,
        'n_samples_seen': scaler.n_samples_seen_,
        'n_features_in': scaler.n_features_in_,
        'feature_names_in': getattr(scaler, 'feature_names_in_', None),
    })


def missing_cell_count(matrix):
    """Count actual missing cells; absent sparse entries are zeros, not NaNs."""
    values = matrix.data if hasattr(matrix, 'tocsr') else np.asarray(matrix)
    return int(np.isnan(values).sum())
