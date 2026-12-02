"""Comparer dix exécutions M0/M1 pour chacun des trois cas MLProv."""

import argparse
import ast
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
CASES = ['heart_failure', 'diabetes_2000', 'amp_parkinson']
TAGS = {
    'heart_failure': 'mlprov_heartfailure_m1',
    'diabetes_2000': 'mlprov_diabetes_m1',
    'amp_parkinson': 'mlprov_amp_parkinson_m1',
}
REPETITIONS = 10
STAGES = [
    'datamart_access', 'dataset_extraction', 'load_dataset', 'data_cleaning',
    'split_data', 'preprocessing', 'feature_engineering', 'feature_selection',
    'train_model', 'evaluate_model', 'save_model',
]
RESULT_FILES = [
    'metrics.csv', 'test_predictions.csv', 'test_uncertainty.csv',
    'feature_importance.csv', 'selected_features.csv',
]


def verifier_fichiers(cases):
    """Vérifier les six scripts sans les exécuter."""
    for case in cases:
        for mode in ['m0', 'm1']:
            script = HERE / case / (mode + '.py')
            ast.parse(script.read_text(), filename=str(script))


def executer_script(case, mode, repetition, output):
    """Chronométrer uniquement le processus du pipeline, pas les contrôles."""
    folder = output / f'{case}_{mode}_{repetition}'
    script = HERE / case / (mode + '.py')
    log_path = output / (folder.name + '.log')
    commande = [
        sys.executable, '-B', '-u', str(script), '--output-dir', str(folder),
    ]
    with log_path.open('w') as log:
        debut = time.perf_counter()
        try:
            subprocess.run(
                commande, cwd=ROOT,
                env=dict(os.environ, MPLBACKEND='Agg'),
                stdout=log, stderr=subprocess.STDOUT,
                timeout=600, check=True,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            raise RuntimeError(f'Échec du pipeline. Consulter {log_path}') from error
        duree = time.perf_counter() - debut
    return folder, duree


def verifier_resultats_ml(reference, folder):
    """Comparer les sorties au premier M0, avec une tolérance de 1e-12."""
    import numpy as np
    import pandas as pd

    for name in RESULT_FILES:
        if not (reference / name).exists():
            if name in ['metrics.csv', 'test_predictions.csv']:
                raise AssertionError(f'Sortie obligatoire absente : {name}')
            if (folder / name).exists():
                raise AssertionError(f'Sortie supplémentaire : {name}')
            continue
        a = pd.read_csv(reference / name)
        b = pd.read_csv(folder / name)
        if list(a.columns) != list(b.columns) or a.shape != b.shape:
            raise AssertionError(f'Structure différente : {name}')
        for col in a:
            if pd.api.types.is_numeric_dtype(a[col]):
                np.testing.assert_allclose(a[col], b[col], rtol=0, atol=1e-12)
            elif not a[col].equals(b[col]):
                raise AssertionError(f'Valeurs différentes : {name}, {col}')
    info = json.loads((folder / 'run_summary.json').read_text())
    if info['replay_check'] != 'passed':
        raise AssertionError('Le contrôle de rechargement du modèle a échoué')
    return info


def sql(query):
    """Lire MonetDB avec le client et la configuration existants du projet."""
    result = subprocess.run(
        ['mclient', '-f', 'csv', '-h', os.environ.get('MLPROV_DB_HOST', 'localhost'),
         '-p', os.environ.get('MLPROV_DB_PORT', '50000'),
         '-d', os.environ.get('MLPROV_DB_NAME', 'mlprov_review'), '-s', query],
        env=dict(os.environ, DOTMONETDBFILE=os.environ.get('DOTMONETDBFILE', str(ROOT / 'DfAnalyzer/.monetdb'))),
        capture_output=True, text=True, timeout=30,
    )
    if result.returncode or result.stderr.strip():
        raise RuntimeError(
            'MonetDB indisponible ou contrôle SQL en échec. '
            'Vérifier les services ; le lanceur ne les démarre pas.'
        )
    escapes = {
        'n': '\n', 'r': '\r', 't': '\t', 'f': '\f', 'b': '\b',
        '0': '\0', chr(92): chr(92),
    }
    def decode(value):
        return re.sub(
            r'\\([nrtfb0\\])', lambda match: escapes[match.group(1)], value,
        )
    csv.field_size_limit(16 * 1024 * 1024)  # Full fitted-state JSON can exceed 128 KiB.
    return [
        [decode(value) for value in row]
        for row in csv.reader(io.StringIO(result.stdout))
    ]


def valeurs_attendues(folder, tag):
    """Lire la spécification DfAnalyzer et les métadonnées transmises par M1."""
    sys.path.insert(0, str(ROOT / 'dfa-lib-python'))
    from dfa_lib_python.dataflow import MLProvDataflow

    specification = MLProvDataflow(tag=tag, predefined=True).get_specification()
    methods = {method.replace('_', ''): method for method in STAGES}
    for stage in specification['transformations']:
        if stage['tag'] == 'deploymodel':
            continue
        method = methods[stage['tag']]
        metadata = json.loads(
            (folder / 'capture_metadata' / (method + '.transmitted.json')).read_text()
        )
        for dataset in stage['sets']:
            if dataset.get('dependency'):
                continue
            sources = [metadata]
            if dataset['tag'] == 'oevaluationmetrics':
                sources = [
                    dict(metadata, metric_name=name, metric_value=value)
                    for name, value in metadata['metrics']
                ]
            rows = []
            for source in sources:
                row = []
                for attr in dataset['attributes']:
                    key = attr['name'].lower()
                    if key == 'applied_to' and method in {
                        'feature_engineering', 'feature_selection',
                    }:
                        key = 'applied_to_config' if dataset['type'] == 'INPUT' else 'applied_to_output'
                    elif key == 'applied_to' and dataset['tag'] == 'opreprocesseddataset':
                        key = 'applied_to_output'
                    if key == 'format' and method == 'load_dataset':
                        key = 'dataset_format'
                    row.append(source[key])
                rows.append(row)
            yield dataset['tag'], stage['tag'], dataset['attributes'], rows


def verifier_provenance(folder, tag):
    """Contrôler les tâches, valeurs persistées et dépendances de cette version."""
    identity = json.loads((folder / 'run_identity.json').read_text())
    version = identity['df_version']
    if type(version) is not int or version <= 0:
        raise AssertionError('Version M1 invalide')
    if identity['status'] != 'complete' or identity['dataflow_tag'] != tag:
        raise AssertionError('Exécution M1 incomplète ou mauvais dataflow')
    for parent in [folder, *folder.parents]:
        context = parent / 'TEST_CONTEXT.json'
        if context.exists() and json.loads(context.read_text()).get('transport') == 'MOCKED':
            raise AssertionError('Une capture simulée ne constitue pas une preuve SQL')
    registered = sql(
        'SELECT df.tag FROM dataflow_version v '
        'JOIN dataflow df ON df.id=v.df_id '
        f'WHERE v.version={version}'
    )
    if registered != [[tag]]:
        raise AssertionError('La version ne correspond pas au dataflow attendu')
    tasks = sql(
        'SELECT identifier,status FROM task '
        f'WHERE df_version={version} ORDER BY identifier'
    )
    if tasks != [[str(i), 'FINISHED'] for i in range(1, 12)]:
        raise AssertionError('Les onze tâches attendues ne sont pas terminées')
    fields = 0
    for set_tag, stage, attrs, expected in valeurs_attendues(folder, tag):
        projection = ','.join('d."' + attr['name'].lower() + '"' for attr in attrs)
        order = ' ORDER BY d.metric_name' if set_tag == 'oevaluationmetrics' else ''
        actual = sql(
            f'SELECT {projection} FROM "ds_{set_tag}" d '
            f'JOIN task t ON t.id=d."{stage}_task_id" '
            f'WHERE t.df_version={version}' + order
        )
        if set_tag == 'oevaluationmetrics':
            expected = sorted(expected, key=lambda row: row[2])
        if len(actual) != len(expected):
            raise AssertionError(f'Nombre de lignes incorrect : {set_tag}')
        for row, reference in zip(actual, expected):
            if len(row) != len(attrs):
                raise AssertionError(f'Nombre de colonnes incorrect : {set_tag}')
            for value, wanted, attr in zip(row, reference, attrs):
                if attr['type'] == 'NUMERIC':
                    valid = (
                        math.isfinite(float(value)) and math.isfinite(float(wanted))
                        and abs(float(value) - float(wanted)) <= 1e-12
                    )
                else:
                    valid = value == str(wanted)
                if not valid:
                    raise AssertionError(f'Valeur persistée différente : {set_tag}.{attr["name"]}')
                fields += 1
    relations = sql(
        'SELECT ds.tag,p.tag,n.tag FROM data_dependency dep '
        'JOIN data_set ds ON ds.id=dep.ds_id '
        'JOIN dataflow df ON df.id=ds.df_id '
        'JOIN data_transformation p ON p.id=dep.previous_dt_id '
        'JOIN data_transformation n ON n.id=dep.next_dt_id '
        f"WHERE df.tag='{tag}' AND n.tag<>'deploymodel' ORDER BY ds.tag,n.tag"
    )
    for set_tag, producer, consumer in relations:
        count = sql(
            f'SELECT COUNT(*) FROM "ds_{set_tag}" d '
            f'JOIN task p ON p.id=d."{producer}_task_id" '
            f'JOIN task n ON n.id=d."{consumer}_task_id" '
            f'WHERE p.df_version={version} AND n.df_version={version}'
        )
        if not count or int(count[0][0]) <= 0:
            raise AssertionError(f'Dépendance absente : {producer} → {consumer}')
    required = {
        ('datamartaccess', 'datasetextraction'),
        ('trainmodel', 'savemodel'), ('evaluatemodel', 'savemodel'),
    }
    if not required.issubset({(a, b) for _, a, b in relations}):
        raise AssertionError('Une dépendance obligatoire manque dans le dataflow')
    proof = {
        'df_version': version, 'tasks': len(tasks),
        'persisted_values_compared': fields, 'materialized_relations': len(relations),
    }
    (folder / 'controle_sql.json').write_text(json.dumps(proof, indent=2))
    return version


def verifier_isolation(versions, tag):
    """Vérifier l'unicité du dataflow, des versions et l'absence de liens croisés."""
    if len(set(versions)) != REPETITIONS:
        raise AssertionError('Chaque M1 doit posséder une nouvelle version distincte')
    if sql(f"SELECT COUNT(*) FROM dataflow WHERE tag='{tag}'") != [['1']]:
        raise AssertionError('Un seul dataflow logique est attendu pour ce cas')
    columns = sql(
        'SELECT t.name,c.name FROM sys.tables t '
        'JOIN sys.columns c ON c.table_id=t.id '
        'JOIN sys.schemas s ON s.id=t.schema_id '
        "WHERE s.name='public' AND t.name LIKE 'ds_%' AND c.name LIKE '%_task_id'"
    )
    groups = {}
    for table, column in columns:
        groups.setdefault(table, []).append(column)
    clause = ','.join(map(str, versions))
    for table, cols in groups.items():
        for i, left in enumerate(cols):
            for right in cols[i + 1:]:
                bad = sql(
                    f'SELECT COUNT(*) FROM "{table}" d '
                    f'JOIN task a ON a.id=d."{left}" '
                    f'JOIN task b ON b.id=d."{right}" '
                    f'WHERE (a.df_version IN ({clause}) OR b.df_version IN ({clause})) '
                    'AND a.df_version<>b.df_version'
                )
                if bad != [['0']]:
                    raise AssertionError(f'Dépendance entre versions : {table}')


def calculer_resume(case, collected):
    """Moyennes, écarts-types et rapport des moyennes ; aucun run supprimé."""
    means = {
        mode: statistics.mean(r['duration'] for r in records)
        for mode, records in collected.items()
    }
    rows = []
    for mode, records in collected.items():
        row = {
            'dataset': case, 'mode': mode.upper(), 'executions': len(records),
            'temps_moyen_s': means[mode],
            'ecart_type_s': statistics.stdev(r['duration'] for r in records),
            'fit_moyen_s': statistics.mean(r['train'] for r in records),
            'surcout_pct': 100 * (means['m1'] / means['m0'] - 1) if mode == 'm1' else 0,
        }
        row.update({f'temps_{i}_s': r['duration'] for i, r in enumerate(records, 1)})
        row.update({
            'moyenne_' + key: statistics.mean(r['metrics'][key] for r in records)
            for key in records[0]['metrics']
        })
        rows.append(row)
    return rows


def creer_graphique(csv_path, output):
    """Tracer les résultats existants, sans modèle ni connexion SQL."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np

    with csv_path.open() as stream:
        rows = list(csv.DictReader(stream))
    cases = [case for case in CASES if any(r['dataset'] == case for r in rows)]
    if not cases or len(rows) != 2 * len(cases):
        raise ValueError('Le CSV doit contenir une ligne M0 et une ligne M1 par cas')
    data = {}
    for case in cases:
        for mode in ['M0', 'M1']:
            matches = [r for r in rows if r['dataset'] == case and r['mode'] == mode]
            if len(matches) != 1:
                raise ValueError(f'Ligne absente ou dupliquée : {case} {mode}')
            row = matches[0]
            if int(row['executions']) != REPETITIONS:
                raise ValueError('Dix répétitions sont attendues par mode')
            times = [float(row[f'temps_{i}_s']) for i in range(1, REPETITIONS + 1)]
            if not all(math.isfinite(t) and t > 0 for t in times):
                raise ValueError('Durée invalide dans le CSV')
            mean, std = statistics.mean(times), statistics.stdev(times)
            if not math.isclose(mean, float(row['temps_moyen_s']), rel_tol=1e-10):
                raise ValueError('Moyenne incohérente avec les durées individuelles')
            if not math.isclose(std, float(row['ecart_type_s']), rel_tol=1e-10, abs_tol=1e-10):
                raise ValueError('Écart-type incohérent avec les durées individuelles')
            data[case, mode] = (mean, std, times)

    labels = {
        'heart_failure': 'Heart Failure',
        'diabetes_2000': 'Diabetes\n2,000 trees',
        'amp_parkinson': 'AMP Parkinson',
    }
    plt.rcParams.update({
        'font.family': 'DejaVu Sans', 'font.size': 10, 'pdf.fonttype': 42,
        'axes.spines.top': False, 'axes.spines.right': False,
    })
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))
    x = np.arange(len(cases))
    maximum = max(mean + std for mean, std, _ in data.values())
    for j, (mode, color) in enumerate([('M0', '#8294A7'), ('M1', '#007F86')]):
        means = [data[case, mode][0] for case in cases]
        stds = [data[case, mode][1] for case in cases]
        positions = x + (j - 0.5) * 0.34
        axes[0].bar(
            positions, means, width=0.34, yerr=stds,
            color=color, capsize=3, label=mode,
        )
        for position, case, mean, std in zip(positions, cases, means, stds):
            # Show all ten measurements, including slow runs.
            axes[0].scatter(
                position + np.linspace(-0.09, 0.09, REPETITIONS),
                data[case, mode][2], s=12, color='#263746', alpha=0.55, zorder=3,
            )
            axes[0].text(position, mean + std + maximum * 0.035, f'{mean:.2f}', ha='center', fontsize=8)
    axes[0].set_title('(a) Whole-script execution time', loc='left', fontsize=11)
    axes[0].set_ylabel('Time (s): mean ± sample SD')
    axes[0].set_ylim(0, max(max(times) for _, _, times in data.values()) * 1.25)
    axes[0].legend(frameon=False)

    overheads = [100 * (data[case, 'M1'][0] / data[case, 'M0'][0] - 1) for case in cases]
    axes[1].bar(x, overheads, width=0.5, color='#007F86')
    axes[1].axhline(0, color='#8294A7', linewidth=1)
    for i, (case, overhead) in enumerate(zip(cases, overheads)):
        added = data[case, 'M1'][0] - data[case, 'M0'][0]
        axes[1].annotate(
            f'{overhead:+.2f}%\n({added:+.2f} s)', (i, overhead),
            xytext=(0, 5 if overhead >= 0 else -5), textcoords='offset points',
            ha='center', va='bottom' if overhead >= 0 else 'top', fontsize=9,
        )
    axes[1].margins(y=0.3)
    axes[1].set_title('(b) Overhead: ratio of means', loc='left', fontsize=11)
    axes[1].set_ylabel('Relative time difference (%)')
    for ax in axes:
        ax.set_xticks(x, [labels[case] for case in cases])
        ax.yaxis.grid(True, color='#E4E8EB')
        ax.set_axisbelow(True)
    fig.text(
        0.5, 0.02,
        '10 runs per mode and case; M0: without capture; M1: with MLProv capture.\n'
        'Dots: individual runs. Error bars: sample SD. Overhead percentages are point estimates.',
        ha='center', fontsize=8, color='#566679',
    )
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    for extension in ['png', 'pdf']:
        path = output / ('overhead.' + extension)
        fig.savefig(path, dpi=300, bbox_inches='tight')
        print(f'Graphique créé : {path}')
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--verifier', action='store_true', help='Vérifier la syntaxe seulement')
    actions.add_argument('--graphique', action='store_true', help='Tracer resultats.csv sans relancer les expériences')
    parser.add_argument('--cas', nargs='+', choices=CASES, default=CASES)
    args = parser.parse_args()
    if len(set(args.cas)) != len(args.cas):
        parser.error('Chaque cas ne doit apparaître qu’une fois')
    if args.graphique:
        csv_path = HERE / 'resultats.csv'
        if not csv_path.is_file():
            parser.error('Aucun resultats.csv : terminer une campagne avant de créer le graphique')
        creer_graphique(csv_path, HERE)
        return
    verifier_fichiers(args.cas)
    if args.verifier:
        print('Syntaxe valide. Aucun entraînement ni accès SQL exécuté.')
        return

    import pandas as pd

    sql('SELECT 1;')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    output = HERE / 'sorties' / stamp
    output.mkdir(parents=True, exist_ok=False)
    fingerprints = {
        p: hashlib.sha256(p.read_bytes()).hexdigest()
        for case in args.cas for p in (HERE / case).glob('*.py')
    }
    print(f'Campagne : {len(args.cas) * REPETITIONS * 2} exécutions. Résultats : {output}', flush=True)
    summary = []
    for case in args.cas:
        collected = {'m0': [], 'm1': []}
        reference = None
        versions = []
        for repetition in range(1, REPETITIONS + 1):
            ordre = ['m0', 'm1'] if repetition % 2 else ['m1', 'm0']
            for mode in ordre:
                folder, duree = executer_script(case, mode, repetition, output)
                if reference is None:
                    reference = folder
                info = verifier_resultats_ml(reference, folder)
                if mode == 'm1':
                    versions.append(verifier_provenance(folder, TAGS[case]))
                metrics = pd.read_csv(folder / 'metrics.csv').select_dtypes(include='number').iloc[0].to_dict()
                collected[mode].append({
                    'duration': duree, 'train': info['train_seconds'], 'metrics': metrics,
                })
                print(f'{case} {mode.upper()} {repetition}/{REPETITIONS} : {duree:.3f} s — contrôles OK', flush=True)
        verifier_isolation(versions, TAGS[case])
        summary.extend(calculer_resume(case, collected))
    for path, digest in fingerprints.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise AssertionError('Script modifié pendant la campagne')
    fields = list(dict.fromkeys(key for row in summary for key in row))
    campaign_csv = output / 'resultats.csv'
    with campaign_csv.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(summary)
    temporary = HERE / 'resultats.csv.tmp'
    temporary.write_bytes(campaign_csv.read_bytes())
    temporary.replace(HERE / 'resultats.csv')
    # Retirer les graphiques précédents : ils correspondraient à un ancien CSV.
    for extension in ['png', 'pdf']:
        (HERE / ('overhead.' + extension)).unlink(missing_ok=True)
    print(f'TERMINÉ : {HERE / "resultats.csv"}', flush=True)


if __name__ == '__main__':
    main()
