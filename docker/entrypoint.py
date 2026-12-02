"""Container startup only; no changes to the scientific pipelines."""
from pathlib import Path
import importlib.metadata
import json
import os
import platform
import re
import signal
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone

ROOT = Path('/opt/mlprov')
FARM = Path('/var/lib/mlprov/monetdb')
DATABASE = os.environ.get('MLPROV_DB_NAME', 'mlprov_review')
PASSWORD = os.environ.get('MLPROV_DB_PASSWORD', '')
HOST = os.environ.get('MLPROV_DB_HOST', 'monetdb')
PORT = os.environ.get('MLPROV_DB_PORT', '50000')


def credentials():
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', DATABASE):
        raise RuntimeError('Invalid database name')
    if not re.fullmatch(r'[a-zA-Z0-9_-]{16,}', PASSWORD):
        raise RuntimeError('Run docker/preparer.sh to create the local .env first')
    path = Path('/tmp/mlprov-monetdb.credentials')
    # Health checks reuse this file rather than truncate it concurrently.
    text = f'user=monetdb\npassword={PASSWORD}\nhost={HOST}\nport={PORT}\ndatabase={DATABASE}\n'
    if not path.exists() or path.read_text() != text:
        path.write_text(text)
        path.chmod(0o600)
    os.environ['DOTMONETDBFILE'] = str(path)


def query(statement):
    return subprocess.run(
        ['mclient', '-h', HOST, '-p', PORT, '-d', DATABASE, '-f', 'csv', '-s', statement],
        capture_output=True, text=True, timeout=20,
    )


def run(args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr.replace(PASSWORD, '[REDACTED]'))


def start_database():
    FARM.mkdir(exist_ok=True, parents=True)
    if not (FARM / '.merovingian_properties').exists():
        if any(FARM.iterdir()):
            raise RuntimeError('Nonempty unrecognized farm; refusing initialization')
        run(['monetdbd', 'create', str(FARM)])
    run(['monetdbd', 'set', 'listenaddr=0.0.0.0', str(FARM)])
    run(['monetdbd', 'set', f'port={PORT}', str(FARM)])
    run(['monetdbd', 'start', str(FARM)])
    def stop(*_):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        if not (FARM / DATABASE).is_dir():
            run(['monetdb', '-p', PORT, 'create', '-p', PASSWORD, DATABASE])
            run(['monetdb', '-p', PORT, 'set', 'nthreads=2', DATABASE])
        run(['monetdb', '-p', PORT, 'start', DATABASE])
        for _ in range(60):
            result = query('SELECT 1;')
            if result.returncode == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError('Database did not become ready')
        result = query("SELECT COUNT(*) FROM sys.schemas WHERE name='public';")
        if result.returncode or result.stdout.strip() not in {'0', '1'}:
            raise RuntimeError('Cannot inspect provenance schema')
        if result.stdout.strip() == '0':
            with (ROOT / 'DfAnalyzer/schema_empty.sql').open() as stream:
                result = subprocess.run(
                    ['mclient', '-h', HOST, '-p', PORT, '-d', DATABASE],
                    stdin=stream, capture_output=True, text=True, timeout=60,
                )
            if result.returncode or result.stderr.strip():
                raise RuntimeError('Empty schema initialization failed: ' + result.stderr.replace(PASSWORD, '[REDACTED]'))
            # Check only initialization; an existing volume must retain its runs.
            result = query("SELECT name FROM sys.tables WHERE schema_id = "
                           "(SELECT id FROM sys.schemas WHERE name='public') "
                           "AND system=false;")
            names = result.stdout.strip().splitlines()
            expected = {'dataflow', 'dataflow_version', 'data_transformation',
                        'program', 'use_program', 'data_set', 'data_dependency',
                        'extractor', 'extractor_combination', 'attribute',
                        'task', 'file', 'performance'}
            if result.returncode or set(names) != expected:
                raise RuntimeError('Fresh catalog does not contain exactly the 13 internal tables')
            for name in sorted(expected):
                result = query(f'SELECT COUNT(*) FROM "public"."{name}";')
                if result.returncode or result.stdout.strip() != '0':
                    raise RuntimeError('Fresh catalog is not empty: ' + name)
            print('Fresh catalog verified: 13 empty internal tables; no experiment imported.', flush=True)
        if query('SELECT COUNT(*) FROM dataflow;').returncode:
            raise RuntimeError('Existing public schema is not a valid provenance catalog')
        print('MonetDB ready; existing data and versions preserved.', flush=True)
        while True:
            time.sleep(5)
            if query('SELECT 1;').returncode:
                raise RuntimeError('Database connection lost')
    finally:
        subprocess.run(['monetdbd', 'stop', str(FARM)], timeout=40)


def environment_report():
    info = {
        'recorded_utc': datetime.now(timezone.utc).isoformat(),
        'python': platform.python_version(), 'architecture': platform.machine(),
        'kernel': platform.release(), 'visible_logical_cpus': os.cpu_count(),
        'libraries': {name: importlib.metadata.version(name) for name in [
            'pandas', 'numpy', 'scikit-learn', 'joblib', 'matplotlib', 'scipy', 'requests',
        ]},
        'thread_environment': {key: os.environ.get(key) for key in [
            'OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS',
        ]},
        'limits_note': 'CPU quota is not a CPU reservation. Host contention remains possible.',
    }
    from joblib import cpu_count
    info['joblib_effective_cpus'] = cpu_count()
    info['container_os'] = platform.freedesktop_os_release().get('PRETTY_NAME')
    for name, command in [('java_version', ['java', '-version']), ('monetdb_client_version', ['mclient', '--version'])]:
        result = subprocess.run(command, capture_output=True, text=True, timeout=10)
        info[name] = (result.stdout + result.stderr).strip()
    for name in ['cpu.max', 'memory.max', 'cpuset.cpus.effective']:
        path = Path('/sys/fs/cgroup') / name
        if path.exists():
            info[name] = path.read_text().strip()
    return info


def main():
    role = sys.argv[1] if len(sys.argv) > 1 else 'evaluation'
    if role == 'http-health':
        with urllib.request.urlopen('http://localhost:22000/', timeout=3) as response:
            sys.exit(0 if response.status == 200 else 1)
    credentials()
    if role == 'db-health':
        result = query('SELECT COUNT(*) FROM dataflow;')
        sys.exit(result.returncode)
    if role == 'monetdb':
        start_database()
    elif role == 'dfanalyzer':
        config = ROOT / 'DfAnalyzer/DfA.properties'
        config.write_text(
            f'di_dir={ROOT / "DfAnalyzer"}\ndbms=MONETDB\ndb_server={HOST}\n'
            f'db_port={PORT}\ndb_name={DATABASE}\ndb_user=monetdb\ndb_password={PASSWORD}\n'
        )
        config.chmod(0o600)
        os.chdir(ROOT / 'DfAnalyzer')
        os.execvp('java', ['java', '-Xms128m', '-Xmx1024m', '-Dmlprov.port=22000', '-jar', 'bin/DfAnalyzer-1.0.jar'])
    else:
        arguments = sys.argv[2:] if role == 'evaluation' else sys.argv[1:]
        if '--graphique' not in arguments and '--verifier' not in arguments:
            (ROOT / 'Evaluation_simple/docker_environment.json').write_text(
                json.dumps(environment_report(), indent=2) + '\n'
            )
        os.execv(sys.executable, [sys.executable, '-B', '-u', str(ROOT / 'Evaluation_simple/evaluer.py'), *arguments])


if __name__ == '__main__':
    main()
