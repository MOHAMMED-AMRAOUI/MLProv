# Workstation reproduction under Ubuntu or WSL2

Prepare the study sources using the [root guide](README.md#2-prepare-the-study-sources) before running any pipeline. Run all commands from the repository root unless stated otherwise.

## 1. Prerequisites and Python

Use Ubuntu/Linux (including WSL). The working project uses Python 3.10.11,
OpenJDK 11 and MonetDB 11.55.7; see the recorded environments in evidence/.
Python 3.10, Java, and MonetDB tools (`monetdbd`, `monetdb`, `mclient`) must already
be installed. Maven is only needed for the optional Java rebuild.

From this directory, regardless of where it was cloned:

```bash
python3.10 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B Evaluation_simple/evaluer.py --verifier
```

## 2. Configure a NEW provenance database

Use a dedicated empty database `mlprov_review`. Do not import the catalog into
an existing research database. The supplied SQL contains no previous runs and
does not drop or restore any database. It must be imported once only.

If a MonetDB farm already runs on port 50000, use it to create the new database.
If no farm is available, create one locally (only if `DfAnalyzer/data` is absent):

```bash
monetdbd create "$PWD/DfAnalyzer/data"
monetdbd start "$PWD/DfAnalyzer/data"
```

Create the dedicated database; if its name is already in use, choose another
new name and change both config files and `MLPROV_DB_NAME` consistently:

```bash
monetdb create mlprov_review
monetdb release mlprov_review
monetdb start mlprov_review
cp DfAnalyzer/DfA.properties.example DfAnalyzer/DfA.properties
cp DfAnalyzer/.monetdb.example DfAnalyzer/.monetdb
chmod 600 DfAnalyzer/DfA.properties DfAnalyzer/.monetdb
```

Edit the two copied config files for the local database account and replace
`CHANGE_ME`. No credentials from the development machine are included.
Then, from the repository root:

```bash
export DOTMONETDBFILE="$PWD/DfAnalyzer/.monetdb"
export MLPROV_DB_NAME=mlprov_review
export MLPROV_DB_HOST=localhost
export MLPROV_DB_PORT=50000
mclient -h "$MLPROV_DB_HOST" -p "$MLPROV_DB_PORT" -d "$MLPROV_DB_NAME" < DfAnalyzer/schema_empty.sql
```

The empty catalog starts its sequences at 1. Dataset tables are subsequently
created by DfAnalyzer registration and reused across execution versions.

## 3. Start DfAnalyzer

In a separate terminal, from this repository:

```bash
cd DfAnalyzer
java -Dmlprov.port=22000 -jar bin/DfAnalyzer-1.0.jar
```

Leave it running. In the evaluation terminal:

```bash
export DFA_URL=http://localhost:22000/
curl -I "$DFA_URL"
```

For another port, change both the Java `-Dmlprov.port` and `DFA_URL`.
Open [the viewer](http://localhost:22000/dfview) in a browser on the same machine.
After the first instrumented run, select its dataflow, then click a dataset
in the graph or choose it from the dataset menu. **Fit graph** restores
the overview. The nodes represent the declared datasets for the dataflow.
No old restore/start scripts are included. The launcher never starts, stops,
resets or deletes a database/service.

## 4. Evaluate

```bash
.venv/bin/python -B -u Evaluation_simple/evaluer.py
```

This runs 10 M0 and 10 M1 executions per case, 60 total, alternating mode order.
The random seed and partitions remain fixed. These are timing/fidelity repeats,
not independent clinical validation splits. Each script gets a fresh Python
process; services are already running and shared. No slow successful run is
discarded, and the first pair is included. The 600-second timeout applies per
script; a failure stops the campaign and preserves its log.

The measured interval covers the whole subprocess: imports, read-only SQL
extraction, data preparation, training, prediction, figures, model saving and
reload checks, plus capture for M1. Parent-process ML/SQL checks are untimed.
The launcher checks fidelity to the first M0, reloading, persisted metadata,
tasks and dependency isolation. One successful campaign adds 30 M1 versions.

`Evaluation_simple/resultats.csv` is written only after full success. Details
remain in `Evaluation_simple/sorties/<timestamp>/`. Preserve these artifacts
while traces reference them. Each rerun makes new versions and a new output
directory. The summary CSV describes the latest successful campaign.

## 5. Create the overhead figure

```bash
.venv/bin/python -B Evaluation_simple/evaluer.py --graphique
```

This only reads the CSV; it needs neither a new training nor a database query.
It produces `Evaluation_simple/overhead.png` and `overhead.pdf`: execution means,
sample standard deviations, all timing observations, and percentage overhead.

Overhead (%) = 100 × (mean M1 / mean M0 − 1).
The percentage is a point estimate; variability must be considered.

