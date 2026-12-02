# MLProv

MLProv records how a study dataset becomes a trained model. It connects the SQL extraction, data preparation, training, evaluation and saved model within one execution. MLProv builds on DfAnalyzer, developed by Silva and colleagues. DfAnalyzer supplies the dataflow and task machinery. MLProv adds the clinical ML stages, their typed inputs and outputs, and a Python recorder that populates them during execution. [DfAnalyzer project](https://hpcdb.github.io/armful/dfanalyzer.html) · [Software and data credits](#software-and-data-credits)

This repository accompanies *MLProv: Data Mart-to-Model Provenance for Clinical Machine Learning Pipelines*. It includes the implementation, three pipelines that use public datasets, and measurements from a workstation and a server.

To run the examples locally, clone the repository and enter its root directory.

```bash
git clone https://github.com/MOHAMMED-AMRAOUI/MLProv.git
cd MLProv
```

**First run:** [Start MonetDB and DfAnalyzer, run Heart Failure once, and query the saved model](QUICKSTART.md). The walkthrough includes four SQL examples with answers from the paper's experiments. For a native Ubuntu installation, see the [workstation guide](NATIVE.md).

## Explore a recorded experiment

The DfAnalyzer viewer shows the datasets and transformations declared for a dataflow. Select a dataset to inspect its attributes. In the example below, `oevaluationmetrics` connects model evaluation to model saving, and `metric_value` is a numeric attribute. The [native guide](NATIVE.md#3-start-dfanalyzer) gives the viewer address.

![DfAnalyzer graph for the Heart Failure dataflow with the evaluation metrics dataset selected](evidence/dataflow-viewer.png)

**Which predictors reached the Heart Failure model?** In the [recorded query results](evidence/workstation/queries.json), open `heart_failure → queries → Q7`. The pipeline computed logarithmic forms of serum creatinine and creatinine phosphokinase and kept both original columns. Then open `Q9`. Among the eight selected predictors, serum creatinine appears in both forms. Only the original creatinine phosphokinase appears. You can follow this example directly in the JSON file. The [SQL behind Q7 and Q9](evidence/provenance_queries.sql) lets you ask the same questions of a new run.

**How do I instrument a pipeline?** Compare the [ordinary Heart Failure script](Evaluation_simple/heart_failure/m0.py) with the [instrumented script](Evaluation_simple/heart_failure/m1.py). The latter creates an `MLProvRecorder` with a stable pipeline tag and records metadata at each stage. For example, the feature-engineering call records which columns were transformed, and the feature-selection call records which predictors were kept. The [dataflow specification](dfa-lib-python/dfa_lib_python/dataflow.py) defines those fields and the dependencies between stages.

## 1. Inspect the paper's measurements

Run this command from the repository root with Python 3. It reads two CSV files and needs only the Python standard library.

```bash
python3 evidence/check_timings.py
```

| Pipeline | Workstation M0 → M1 (s) | Overhead | Server M0 → M1 (s) | Overhead |
|---|---:|---:|---:|---:|
| Heart Failure | 5.199 → 6.186 | 18.97% | 3.632 → 4.284 | 17.95% |
| Diabetes, 2,000 trees | 29.857 → 31.449 | 5.33% | 28.780 → 30.113 | 4.63% |
| AMP Parkinson | 1.254 → 2.131 | 69.93% | 0.916 → 1.432 | 56.33% |

M0 runs the baseline pipeline. M1 runs the same scientific steps with explicit calls to MLProvRecorder. Each mean uses ten whole-script times. The comparison uses the unrounded means within each environment: `100 × (mean M1 / mean M0 − 1)`. The checker also recomputes the sample standard deviations from the individual observations.

- [Workstation timings](evidence/workstation/timings.csv) and [environment](evidence/workstation/environment.json). The workstation ran Python under Ubuntu/WSL2.
- [Server timings](evidence/server/timings.csv) and [environment](evidence/server/environment.json). The server ran the evaluator, DfAnalyzer and MonetDB in separate Docker containers.
- [Workstation metrics](evidence/workstation/metrics.csv) and [server metrics](evidence/server/metrics.csv). Filter by study, M0/M1, repetition and metric to inspect the individual test scores, including MAE, RMSE and R² for AMP.
- [Figure from the paper](evidence/overhead.pdf). To plot the two archived campaigns again, install Matplotlib and run `python3 evidence/check_timings.py --plot comparison.pdf`.

The two campaigns contain **120 executions** in total. The CSVs include ten observations per row (`temps_1_s` through `temps_10_s`), mean elapsed time (`temps_moyen_s`), fitting time (`fit_moyen_s`) and predictive metrics (`moyenne_*`). The overhead uses whole-script time. All timings include imports, SQL extraction, preparation, fitting, evaluation, plots and model saving/reloading. The launcher checks predictions and SQL records after the timer stops.

## 2. Prepare the study sources

Run on Linux or WSL2 with Python 3.8 or newer before building the image. Input preparation is outside the timing interval.

Review the [data credits and terms](#software-and-data-credits) before downloading the inputs. For Heart Failure alone, use the [single-case walkthrough](QUICKSTART.md).

```bash
python3 data/prepare.py --download
```

This retrieves the three recorded CSV versions, verifies their SHA-256 digests, builds the SQLite study sources and compares every row returned by the extraction SQL with the original CSV. If a provider requires a sign-in or a manual download, obtain the specified file from the source below, place it at the indicated path, then run `python3 data/prepare.py`. The [source manifest](data/sources.json) contains the versioned download URLs and expected digests.

| Study | Source file to place under `data/` | Data used for the experiment |
|---|---|---|
| [Heart Failure source](data/heart_failure/SOURCE_DESCRIPTOR.md) | `heart_failure/heart_failure_clinical_records_dataset.csv` | 299 records, binary `DEATH_EVENT` target |
| [Diabetes source](data/diabetes/SOURCE_DESCRIPTOR.md) | `diabetes/diabetic_data.csv` | 101,766 encounters before preparation, readmission within 30 days, patient-grouped split |
| [AMP Parkinson source](data/amp_parkinson/SOURCE_DESCRIPTOR.md) | `amp_parkinson/combined.csv` | 2,615 source rows, regression on `updrs_3` at the observed visit, row-level holdout |

The CSVs remain subject to the original providers' terms. Each case directory contains the input schema, extraction SQL and source descriptor. Heart Failure also uses a generated descriptor that records the fingerprint of the SQLite file built on your machine.

## 3. Run a new campaign

**Docker on Linux or WSL2.** Run the commands below from the repository root with Docker Engine and the Compose plugin. The build requires access to the Ubuntu, MonetDB and Python package repositories. The original server campaign used a previously built image with the dependencies installed. The native workstation procedure is in [NATIVE.md](NATIVE.md).

```bash
sh docker/preparer.sh
docker compose config --quiet
docker compose build
docker compose run --rm --no-deps evaluation --verifier
docker compose up -d --wait monetdb dfanalyzer
docker compose run --rm evaluation
docker compose run --rm --no-deps evaluation --graphique
```

The first command creates a local `.env`. The syntax check (`--verifier`) parses the six scripts. The evaluation runs all three cases sequentially, with ten M0 and ten M1 executions per case, seed 42, alternating which mode goes first. To run Heart Failure alone, substitute `docker compose run --rm evaluation --cas heart_failure` for the evaluation command. A new Compose project creates its own provenance volume. To isolate a campaign from an earlier stack under the same account, set a distinct `COMPOSE_PROJECT_NAME` in the new checkout's `.env` before starting the services.

After success, open `Evaluation_simple/resultats.csv` and `Evaluation_simple/overhead.pdf`. Per-run logs, metrics, model files and SQL reports are in `Evaluation_simple/sorties/<campaign>/`. The CSV and graph in this directory describe the latest successful campaign. Keep its artifacts at their recorded paths when inspecting provenance. Use `docker compose stop` after completing the SQL checks.

**Server with restricted build access.** Build once on a compatible Linux architecture after preparing the three sources. On that machine, run `docker image save "$(docker compose --profile evaluation config --images | head -n 1)" | gzip > mlprov-image.tar.gz`. Transfer the archive and the same checkout to the server. There, run `sh docker/preparer.sh`, load the archive with `docker image load -i mlprov-image.tar.gz`, and tag the image using the name printed by the load command as the source and `"$(docker compose --profile evaluation config --images | head -n 1)"` as the destination. Resume at the syntax check above. The archive contains the prepared study inputs. MonetDB stores its run history in a separate volume.

## 4. Trace a saved model in SQL

Each instrumented execution gets a new version of its case's logical dataflow. The three measured pipelines execute eleven tasks, from data mart access to model saving. The specification also declares deployment for workflows that execute it. The model-saving task depends on both training and evaluation.

List the versions in your own MonetDB catalog while the services are running:

```bash
docker compose exec -T -e DOTMONETDBFILE=/tmp/mlprov-monetdb.credentials monetdb \
  mclient -h localhost -p 50000 -d mlprov_review <<'SQL'
SELECT d.tag AS pipeline, v.version, COUNT(t.id) AS tasks
FROM "public"."dataflow" d
JOIN "public"."dataflow_version" v ON v.df_id = d.id
LEFT JOIN "public"."task" t ON t.df_version = v.version
GROUP BY d.tag, v.version
ORDER BY d.tag, v.version;
SQL
```

The [Q1–Q16 SQL file](evidence/provenance_queries.sql) uses version 1 as its example. To use the file as supplied:

```bash
docker compose exec -T -e DOTMONETDBFILE=/tmp/mlprov-monetdb.credentials monetdb \
  mclient -h localhost -p 50000 -d mlprov_review < evidence/provenance_queries.sql
```

To inspect another run, change the `df_version=1` predicates in a working copy to a version returned by the first query. Q11 intentionally searches across versions for a 2,000-tree configuration. Q14 returns the metric names and values with the test-set reference. Q16 follows the saved model back to its source.

Compare your answers with the archived [workstation](evidence/workstation/queries.json) and [server](evidence/server/queries.json) results, one representative version per case and environment. Run IDs and artifact paths belong to their original executions. The [per-run checks](evidence/verification_summary.json), [query value checks](evidence/query_value_checks.json) and [artifact reference check](evidence/sidecar_checks.json) report separate checks. Large metadata fields can refer to files produced by the pipeline. Retain the output directory from your own run to follow those references.

## Implementation

| Component | Where to read the code |
|---|---|
| Declared transformations, datasets, attributes and dependencies | [MLProv dataflow specification](dfa-lib-python/dfa_lib_python/dataflow.py) |
| Instrumentation API | [MLProvRecorder](MLProvRecorder/MLProvRecorder.py) |
| Paired baseline and instrumented scripts | [Heart Failure](Evaluation_simple/heart_failure), [Diabetes](Evaluation_simple/diabetes_2000), [AMP Parkinson](Evaluation_simple/amp_parkinson) |
| Timing, numerical checks, SQL checks and per-campaign plotting | [Evaluation launcher](Evaluation_simple/evaluer.py) |
| Provenance service and database initialization | [DfAnalyzer](DfAnalyzer), [empty catalog](DfAnalyzer/schema_empty.sql), [Compose configuration](compose.yaml) |

## Software and data credits

**DfAnalyzer.** Vítor Silva and colleagues introduced runtime dataflow analysis using provenance in *Proceedings of the VLDB Endowment* (2018) and described the DfAnalyzer software in *SoftwareX* (2020). MLProv uses the DfAnalyzer Python client, originally developed by Vinícius Campos, to submit provenance to the service. MonetDB stores the resulting records, and scikit-learn implements the estimators in the three example pipelines. [DfAnalyzer, PVLDB (2018)](https://doi.org/10.14778/3229863.3236265) · [DfAnalyzer, SoftwareX (2020)](https://doi.org/10.1016/j.softx.2020.100592) · [dfa-lib-python](https://gitlab.com/viniciusscampos/dfa-lib-python) · [MonetDB](https://www.monetdb.org/) · [scikit-learn, Pedregosa et al. (2011)](https://jmlr.org/papers/v12/pedregosa11a.html)

| Study | Dataset and scientific credit | File used in MLProv |
|---|---|---|
| Heart Failure | Ahmad et al. reported the original cohort. Chicco and Jurman described the clinical records used for survival prediction. [Original study (2017)](https://doi.org/10.1371/journal.pone.0181001) · [Chicco and Jurman (2020)](https://doi.org/10.1186/s12911-020-1023-5) · [UCI dataset](https://doi.org/10.24432/C5Z89R) | `heart_failure_clinical_records_dataset.csv` from the [pinned TracIA use case](https://github.com/elazzouzi1080/TracIA_Usecases/blob/b21bd5ec9551eb18e68d4763d0b4f73249474b41/use_cases/data/heart_failure_clinical_records_dataset.csv). |
| Diabetes readmission | John Clore, Krzysztof Cios, Jonathan DeShazo and Beata Strack deposited *Diabetes 130-US Hospitals for Years 1999–2008*. Strack et al. describe the readmission study. [UCI dataset (2014)](https://doi.org/10.24432/C5230J) · [Study (2014)](https://doi.org/10.1155/2014/781670) | `diabetic_data.csv`, version 1 of [brandao/diabetes on Kaggle](https://www.kaggle.com/datasets/brandao/diabetes). |
| AMP Parkinson | The Accelerating Medicines Partnership Parkinson’s Disease (AMP PD) hosted the progression-prediction competition. Goetz et al. describe the MDS-UPDRS motor examination used as the `updrs_3` target. [AMP PD competition (2023)](https://www.kaggle.com/competitions/amp-parkinsons-disease-progression-prediction) · [MDS-UPDRS (2008)](https://doi.org/10.1002/mds.22340) | `combined.csv`, the prepared visit table from version 1 of [sowrabhm/dataset on Kaggle](https://www.kaggle.com/datasets/sowrabhm/dataset). |

The [source manifest](data/sources.json) identifies the exact input files by SHA-256. UCI distributes Heart Failure and Diabetes under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The uploader of the prepared AMP table also lists CC BY 4.0. The original AMP data are subject to the [competition rules](https://www.kaggle.com/competitions/amp-parkinsons-disease-progression-prediction/rules). A Docker image built after data preparation includes the local data files. Check permission for the original AMP observations before sharing an image that contains them.

The [DfAnalyzer MIT notice](DfAnalyzer/LICENSE-DfAnalyzer.txt) and the [Python client BSD notice](dfa-lib-python/LICENSE.md) accompany their respective code. The viewer uses [Pico CSS 2.1.1](https://github.com/picocss/pico/tree/v2.1.1) under the [MIT license](DfAnalyzer/src/main/resources/static/css/third_party/PICO-LICENSE.txt). Its assets are served locally with DfAnalyzer. See the [component notices](NOTICE.txt).
