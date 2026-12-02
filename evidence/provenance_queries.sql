-- MLProv provenance queries; SELECT statements only.
-- Example execution version: 1. Replace the version predicate for another run.
-- The two campaigns use independent databases; version 1 is not a global ID across hosts.
-- In the audited campaigns: 1 = Heart Failure, 11 = Diabetes, 21 = AMP.
-- Q11 searches all versions for the fixed 2000-tree configuration.
-- Long metadata values can be artifact references requiring retained sidecar files.

-- Q1
SELECT DISTINCT m.model_run_id,x.dataset_id,x.dataset_checksum,i.datamart_name FROM "public"."ds_osavedmodel" s
JOIN "public"."task" ts ON ts.id=s.savemodel_task_id
JOIN "public"."ds_otrainmodel" m ON m.savemodel_task_id=ts.id
JOIN "public"."ds_oselectedfeaturedataset" f ON f.trainmodel_task_id=m.trainmodel_task_id
JOIN "public"."ds_oengineereddataset" g ON g.featureselection_task_id=f.featureselection_task_id
JOIN "public"."ds_opreprocesseddataset" p ON p.featureengineering_task_id=g.featureengineering_task_id
JOIN "public"."ds_osplitdataset" z ON z.preprocessing_task_id=p.preprocessing_task_id
JOIN "public"."ds_ocleaneddataset" c ON c.splitdata_task_id=z.splitdata_task_id
JOIN "public"."ds_oloadeddataset" l ON l.datacleaning_task_id=c.datacleaning_task_id
JOIN "public"."ds_odatasetextraction" x ON x.loaddataset_task_id=l.loaddataset_task_id
JOIN "public"."ds_odatamartaccess" a ON a.datasetextraction_task_id=x.datasetextraction_task_id
JOIN "public"."ds_idatamartaccess" i ON i.datamartaccess_task_id=a.datamartaccess_task_id
JOIN "public"."ds_oevaluationmetrics" e ON e.savemodel_task_id=ts.id
    AND e.evaluatemodel_task_id=m.evaluatemodel_task_id
    AND e.model_run_id=m.model_run_id
WHERE ts.df_version=1;

-- Q2
SELECT t.df_version, d.datamart_version,d.snapshot_id,d.auth_ref FROM "public"."ds_idatamartaccess" d JOIN "public"."task" t ON t.id=d.datamartaccess_task_id WHERE t.df_version=1;

-- Q3
SELECT t.df_version, d.sql_query,d.cohort_criteria,d.target_def FROM "public"."ds_idatasetextraction" d JOIN "public"."task" t ON t.id=d.datasetextraction_task_id WHERE t.df_version=1;

-- Q4
SELECT t.df_version, d.rows_loaded,d.cols_loaded,d.column_names,d.column_types,d.missing_summary FROM "public"."ds_oloadeddataset" d JOIN "public"."task" t ON t.id=d.loaddataset_task_id WHERE t.df_version=1;

-- Q5
SELECT t.df_version, d.rows_after_clean,d.n_removed_dup,d.n_removed_rows,d.cleaning_summary FROM "public"."ds_ocleaneddataset" d JOIN "public"."task" t ON t.id=d.datacleaning_task_id WHERE t.df_version=1;

-- Q6
SELECT t.df_version,d.train_rows,d.val_rows,d.test_rows,d.train_ids_hash,d.test_ids_hash,c.split_method,c.group_var,c.random_seed FROM "public"."ds_osplitdataset" d JOIN "public"."task" t ON t.id=d.splitdata_task_id JOIN "public"."ds_isplitconfig" c ON c.splitdata_task_id=t.id WHERE t.df_version=1;

-- Q7
SELECT t.df_version, d.transf_type,d.source_columns,d.transf_formula,d.params FROM "public"."ds_ifeatureengineeringconfig" d JOIN "public"."task" t ON t.id=d.featureengineering_task_id WHERE t.df_version=1;

-- Q8
SELECT t.df_version, 'preprocessing' AS stage,d.fitted_on,d.applied_to FROM "public"."ds_ipreprocessingconfig" d JOIN "public"."task" t ON t.id=d.preprocessing_task_id WHERE t.df_version=1 UNION ALL SELECT t.df_version, 'selection' AS stage,d.fitted_on,d.applied_to FROM "public"."ds_ifeatureselectionconfig" d JOIN "public"."task" t ON t.id=d.featureselection_task_id WHERE t.df_version=1;

-- Q9
SELECT t.df_version, d.selected_features,d.removed_features,d.importance_scores,d.feats_before_sel,d.feats_after_sel FROM "public"."ds_oselectedfeaturedataset" d JOIN "public"."task" t ON t.id=d.featureselection_task_id WHERE t.df_version=1;

-- Q10
SELECT t.df_version, d.algorithm_name,d.hyperparams,d.random_seed FROM "public"."ds_itrainmodel" d JOIN "public"."task" t ON t.id=d.trainmodel_task_id WHERE t.df_version=1;

-- Q11
SELECT df.tag,t.df_version,d.algorithm_name,d.hyperparams FROM "public"."ds_itrainmodel" d JOIN "public"."task" t ON t.id=d.trainmodel_task_id JOIN "public"."dataflow_version" v ON v.version=t.df_version JOIN "public"."dataflow" df ON df.id=v.df_id WHERE d.hyperparams LIKE '%"n_estimators":2000,%' ORDER BY t.df_version;

-- Q12
SELECT t.df_version, d.env_info,d.library_name,d.library_version FROM "public"."ds_itrainmodel" d JOIN "public"."task" t ON t.id=d.trainmodel_task_id WHERE t.df_version=1;

-- Q13
SELECT t.df_version, d.eval_method,d.test_ref FROM "public"."ds_ievaluationconfig" d JOIN "public"."task" t ON t.id=d.evaluatemodel_task_id WHERE t.df_version=1;

-- Q14
SELECT t.df_version,m.model_run_id,m.metric_name,m.metric_value,c.test_ref FROM "public"."ds_oevaluationmetrics" m JOIN "public"."task" t ON t.id=m.evaluatemodel_task_id JOIN "public"."ds_ievaluationconfig" c ON c.evaluatemodel_task_id=t.id WHERE t.df_version=1 ORDER BY m.metric_name;

-- Q15
SELECT t.df_version, d.model_file_path,d.model_format,d.model_checksum FROM "public"."ds_osavedmodel" d JOIN "public"."task" t ON t.id=d.savemodel_task_id WHERE t.df_version=1;

-- Q16
SELECT DISTINCT a.datamartaccess_task_id,x.datasetextraction_task_id,l.loaddataset_task_id,c.datacleaning_task_id,z.splitdata_task_id,p.preprocessing_task_id,g.featureengineering_task_id,f.featureselection_task_id,m.trainmodel_task_id,m.evaluatemodel_task_id,s.savemodel_task_id FROM "public"."ds_osavedmodel" s
JOIN "public"."task" ts ON ts.id=s.savemodel_task_id
JOIN "public"."ds_otrainmodel" m ON m.savemodel_task_id=ts.id
JOIN "public"."ds_oselectedfeaturedataset" f ON f.trainmodel_task_id=m.trainmodel_task_id
JOIN "public"."ds_oengineereddataset" g ON g.featureselection_task_id=f.featureselection_task_id
JOIN "public"."ds_opreprocesseddataset" p ON p.featureengineering_task_id=g.featureengineering_task_id
JOIN "public"."ds_osplitdataset" z ON z.preprocessing_task_id=p.preprocessing_task_id
JOIN "public"."ds_ocleaneddataset" c ON c.splitdata_task_id=z.splitdata_task_id
JOIN "public"."ds_oloadeddataset" l ON l.datacleaning_task_id=c.datacleaning_task_id
JOIN "public"."ds_odatasetextraction" x ON x.loaddataset_task_id=l.loaddataset_task_id
JOIN "public"."ds_odatamartaccess" a ON a.datasetextraction_task_id=x.datasetextraction_task_id
JOIN "public"."ds_idatamartaccess" i ON i.datamartaccess_task_id=a.datamartaccess_task_id
JOIN "public"."ds_oevaluationmetrics" e ON e.savemodel_task_id=ts.id
    AND e.evaluatemodel_task_id=m.evaluatemodel_task_id
    AND e.model_run_id=m.model_run_id
WHERE ts.df_version=1;

