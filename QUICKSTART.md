# Run Heart Failure once and query its provenance

This walkthrough starts two services, runs the instrumented Python pipeline once, and opens an SQL prompt. By the end you can identify the source cohort, the predictors used in training and the test score for the model you just saved.

Use a Linux or WSL2 terminal with Python 3.8+ and Docker Compose. Run the shell commands from the repository root, in the same terminal. The source download and image build need Internet access.

## 1. Prepare Heart Failure and build the image

```bash
python3 data/prepare.py --case heart_failure --download
sh docker/preparer.sh
export COMPOSE_PROJECT_NAME="mlprov_demo_$(id -u)"
docker compose --profile evaluation build
```

The preparation script checks the source CSV and the 299 rows returned by the extraction SQL. The image includes that SQLite snapshot. The demo project name gives the walkthrough a separate MonetDB volume from the default benchmark project. Keep the generated `.env` with this checkout for subsequent starts.

## 2. Start MonetDB and DfAnalyzer

```bash
docker compose up -d --wait monetdb dfanalyzer
docker compose ps
```

MonetDB starts first. On the first start it creates the provenance database and its catalog. Once MonetDB is healthy, Compose starts DfAnalyzer, which receives the recorder's requests. Both services should show **healthy** before training. If either fails to start, inspect `docker compose logs --tail=50 monetdb dfanalyzer`.

## 3. Run the instrumented pipeline once

```bash
docker compose run --rm --no-deps --entrypoint python evaluation \
  -u Evaluation_simple/heart_failure/m1.py
```

The [M1 script](Evaluation_simple/heart_failure/m1.py) opens the study source, extracts the dataset, trains and evaluates the model, and saves it. It calls `MLProvRecorder` at each stage. The last line prints the **version number**, the tag `mlprov_heartfailure_m1` and the task count. Keep the version number for the next step. The script also writes `run_identity.json`, `metrics.csv` and the model under `Evaluation_simple/heart_failure/results/<run>/` on your machine.

## 4. Open MonetDB and paste the queries

From the same terminal:

```bash
docker compose exec -e DOTMONETDBFILE=/tmp/mlprov-monetdb.credentials monetdb \
  mclient -h localhost -p 50000 -d mlprov_review
```

At the `sql>` prompt, paste each SQL block, including its final semicolon. All four queries are read-only and show the version in the first column. If you have run the example more than once, read the row for the version printed in step 3.

**Which executions were captured?** A successful Heart Failure run should show 11 tasks and 11 finished. Running the M1 script again adds another version under the same tag.

```sql
SELECT v.version, d.tag, COUNT(t.id) AS tasks,
       COUNT(CASE WHEN t.status = 'FINISHED' THEN 1 END) AS finished
FROM "public"."dataflow" d
JOIN "public"."dataflow_version" v ON v.df_id = d.id
LEFT JOIN "public"."task" t ON t.df_version = v.version
WHERE d.tag = 'mlprov_heartfailure_m1'
GROUP BY v.version, d.tag
ORDER BY v.version DESC;
```

**Which cohort and prediction target were recorded?** The reference run used all 299 Heart Failure records and the source's `DEATH_EVENT` target. The `sql_query` column gives the actual extraction statement (Q3 in the paper).

```sql
SELECT v.version, x.cohort_criteria, x.target_def, x.sql_query
FROM "public"."dataflow" d
JOIN "public"."dataflow_version" v ON v.df_id = d.id
JOIN "public"."task" t ON t.df_version = v.version
JOIN "public"."ds_idatasetextraction" x ON x.datasetextraction_task_id = t.id
WHERE d.tag = 'mlprov_heartfailure_m1'
ORDER BY v.version DESC;
```

**Which predictors reached training?** The selection record lists eight in the reference run, including both `serum_creatinine` and `log1p_serum_creatinine` (Q9).

```sql
SELECT v.version, f.feats_after_sel, f.selected_features
FROM "public"."dataflow" d
JOIN "public"."dataflow_version" v ON v.df_id = d.id
JOIN "public"."task" t ON t.df_version = v.version
JOIN "public"."ds_oselectedfeaturedataset" f ON f.featureselection_task_id = t.id
WHERE d.tag = 'mlprov_heartfailure_m1'
ORDER BY v.version DESC;
```

**What score did this model obtain, and on which partition?** The reference runs reported a test ROC-AUC of **0.8100**. The `test_ref` value records 60 test rows and a partition fingerprint (Q14). The model run ID lets you compare the SQL row with your `run_identity.json`.

```sql
SELECT v.version, m.model_run_id, m.metric_name, m.metric_value, c.test_ref
FROM "public"."dataflow" d
JOIN "public"."dataflow_version" v ON v.df_id = d.id
JOIN "public"."task" t ON t.df_version = v.version
JOIN "public"."ds_oevaluationmetrics" m ON m.evaluatemodel_task_id = t.id
JOIN "public"."ds_ievaluationconfig" c ON c.evaluatemodel_task_id = t.id
WHERE d.tag = 'mlprov_heartfailure_m1' AND m.metric_name = 'test.roc_auc'
ORDER BY v.version DESC;
```

Compare these answers with the archived [workstation](evidence/workstation/queries.json) or [server](evidence/server/queries.json) results under `heart_failure`. The [complete SQL file](evidence/provenance_queries.sql) contains all 16 questions, including the path from the saved model back to its source.

## 5. Stop and resume

Type `\q` at the SQL prompt. Then, in the shell:

```bash
docker compose stop
```

To query the same records later, use the same checkout and project name, repeat step 2 and reopen `mclient`. The named volume retains the recorded versions.

For the [full three-case evaluation](README.md#2-prepare-the-study-sources), run `unset COMPOSE_PROJECT_NAME` in the shell, prepare all three sources, and follow the README's build and campaign commands.
