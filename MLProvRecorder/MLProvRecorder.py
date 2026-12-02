
from dfa_lib_python.dataflow import MLProvDataflow
from dfa_lib_python.task import Task
from dfa_lib_python.dataset import DataSet
from dfa_lib_python.element import Element
from dfa_lib_python.dependency import Dependency


class MLProvRecorder:
    """Recorder aligned with the 12-stage MLProv V1 dataflow (no SelectBestModel)."""

    def __init__(
        self,
        dataflow_tag,
        email="user@example.com",
        save_dataflow=True,
    ):
        if not isinstance(dataflow_tag, str) or not dataflow_tag.strip():
            raise ValueError("dataflow_tag must be a non-empty string")

        self.dataflow_tag = dataflow_tag
        self.email = email
        self.task_counter = 1
        self.previous_task = None
        self.df_version = None
        self.tasks = {}
        self.outputs = {}
        # Actual rows produced by the latest EvaluateModel call.
        self._evaluation_rows = []

        self.dataflow = MLProvDataflow(
            tag=self.dataflow_tag,
            predefined=True,
            email=self.email,
        )

        if save_dataflow:
            self.df_version = self.dataflow.save(versioned=True)

    def _build_dataset(self, tag, values):
        if not isinstance(tag, str) or not tag:
            raise ValueError("Dataset tag must be a non-empty string")

        if not isinstance(values, list):
            raise ValueError("Dataset values must be a list")

        normalized_values = [
            "null" if value is None else value
            for value in values
        ]

        return DataSet(tag, [Element(normalized_values)])

    def _build_dataset_rows(self, tag, rows):
        """Represent several records of the same declared DfAnalyzer Set."""
        if not rows:
            raise ValueError(f"Missing records for dataset: {tag}")
        elements = [
            Element(["null" if value is None else value for value in row])
            for row in rows
        ]
        return DataSet(tag, elements)

    def _track_output(self, tag, values):
        self.outputs[tag] = values
        return self._build_dataset(tag, values)

    def _get_output_dataset(self, tag):
        if tag not in self.outputs:
            raise ValueError(
                f"Missing stored output dataset: {tag}"
            )
        return self._build_dataset(tag, self.outputs[tag])

    def _run_task(
        self,
        transformation_name,
        input_datasets=None,
        output_datasets=None,
        save_each_output=False,
    ):
        task = Task(
            self.task_counter,
            self.dataflow_tag,
            transformation_name.lower(),
            dependency=self.previous_task,
            df_version=self.df_version,
        )
        if self.df_version is not None:
            specification = next(
                stage for stage in self.dataflow.get_specification()["transformations"]
                if stage["tag"] == transformation_name.lower()
            )
            parents = list(dict.fromkeys(
                item["dependency"] for item in specification["sets"]
                if item.get("dependency")
            ))
            if parents:
                task.add_dependency(Dependency(
                    parents, [",".join(self.tasks[parent]._id for parent in parents)]
                ))

        if input_datasets:
            task.set_datasets(input_datasets)

        task.begin()

        if output_datasets:
            if save_each_output:
                for dataset in output_datasets:
                    task.add_dataset(dataset)
                    task.save()
            else:
                task.set_datasets(output_datasets)

        task.end()

        self.tasks[transformation_name.lower()] = task
        self.previous_task = task
        self.task_counter += 1

        return task

    # ---------------------------------------------------------
    # 1. DataMartAccess
    # ---------------------------------------------------------

    def datamart_access(
        self,
        datamart_name,
        datamart_version,
        snapshot_id,
        schema_version,
        auth_ref,
        access_date,
        datamart_access_id,
    ):
        input_dataset = self._build_dataset(
            "iDataMartAccess",
            [
                datamart_name,
                datamart_version,
                snapshot_id,
                schema_version,
                auth_ref,
                access_date,
            ],
        )

        output_dataset = self._track_output(
            "oDataMartAccess",
            [datamart_access_id],
        )

        return self._run_task(
            "DataMartAccess",
            [input_dataset],
            [output_dataset],
        )

    # ---------------------------------------------------------
    # 2. DatasetExtraction
    # ---------------------------------------------------------

    def dataset_extraction(
        self,
        sql_query,
        query_hash,
        selected_tables,
        selected_columns,
        filter_conditions,
        join_conditions,
        cohort_criteria,
        target_def,
        dataset_id,
        dataset_path,
        dataset_checksum,
        n_rows,
        n_columns,
        extraction_date,
    ):
        input_datasets = [
            self._get_output_dataset("oDataMartAccess"),
            self._build_dataset(
                "iDatasetExtraction",
                [
                    sql_query,
                    query_hash,
                    selected_tables,
                    selected_columns,
                    filter_conditions,
                    join_conditions,
                    cohort_criteria,
                    target_def,
                ],
            ),
        ]

        output_dataset = self._track_output(
            "oDatasetExtraction",
            [
                dataset_id,
                dataset_path,
                dataset_checksum,
                n_rows,
                n_columns,
                extraction_date,
            ],
        )

        return self._run_task(
            "DatasetExtraction",
            input_datasets,
            [output_dataset],
        )

    # ---------------------------------------------------------
    # 3. LoadDataset
    # ---------------------------------------------------------

    def load_dataset(
        self,
        dataset_format,
        load_method,
        load_params,
        rows_loaded,
        cols_loaded,
        column_names,
        column_types,
        missing_summary,
    ):
        input_datasets = [
            self._get_output_dataset("oDatasetExtraction"),
            self._build_dataset(
                "iLoadConfig",
                [
                    dataset_format,
                    load_method,
                    load_params,
                ],
            ),
        ]

        output_dataset = self._track_output(
            "oLoadedDataset",
            [
                rows_loaded,
                cols_loaded,
                column_names,
                column_types,
                missing_summary,
            ],
        )

        return self._run_task(
            "LoadDataset",
            input_datasets,
            [output_dataset],
        )

    # ---------------------------------------------------------
    # 4. DataCleaning
    # ---------------------------------------------------------

    def data_cleaning(
        self,
        dup_strategy,
        type_strategy,
        rename_strategy,
        dropped_columns,
        global_filters,
        params,
        rows_after_clean,
        cols_after_clean,
        n_removed_dup,
        n_removed_rows,
        modified_columns,
        cleaning_summary,
    ):
        input_datasets = [
            self._get_output_dataset("oLoadedDataset"),
            self._build_dataset(
                "iDataCleaningConfig",
                [
                    dup_strategy,
                    type_strategy,
                    rename_strategy,
                    dropped_columns,
                    global_filters,
                    params,
                ],
            ),
        ]

        output_dataset = self._track_output(
            "oCleanedDataset",
            [
                rows_after_clean,
                cols_after_clean,
                n_removed_dup,
                n_removed_rows,
                modified_columns,
                cleaning_summary,
            ],
        )

        return self._run_task(
            "DataCleaning",
            input_datasets,
            [output_dataset],
        )

    # ---------------------------------------------------------
    # 5. SplitData
    # ---------------------------------------------------------

    def split_data(
        self,
        split_method,
        train_size,
        val_size,
        test_size,
        k_folds,
        random_seed,
        strat_var,
        group_var,
        train_rows,
        val_rows,
        test_rows,
        train_ids_hash,
        val_ids_hash,
        test_ids_hash,
        train_class_dist,
        val_class_dist,
        test_class_dist,
    ):
        input_datasets = [
            self._get_output_dataset("oCleanedDataset"),
            self._build_dataset(
                "iSplitConfig",
                [
                    split_method,
                    train_size,
                    val_size,
                    test_size,
                    k_folds,
                    random_seed,
                    strat_var,
                    group_var,
                ],
            ),
        ]

        output_dataset = self._track_output(
            "oSplitDataset",
            [
                train_rows,
                val_rows,
                test_rows,
                train_ids_hash,
                val_ids_hash,
                test_ids_hash,
                train_class_dist,
                val_class_dist,
                test_class_dist,
            ],
        )

        return self._run_task(
            "SplitData",
            input_datasets,
            [output_dataset],
        )

    # ---------------------------------------------------------
    # 6. Preprocessing
    # ---------------------------------------------------------

    def preprocessing(
        self,
        miss_strategy,
        impute_method,
        encoding_method,
        scaling_method,
        outlier_strategy,
        params,
        fitted_on,
        applied_to,
        rows_after_prep,
        cols_after_prep,
        modified_columns,
        missing_after,
        applied_to_output,
    ):
        input_datasets = [
            self._get_output_dataset("oSplitDataset"),
            self._build_dataset(
                "iPreprocessingConfig",
                [
                    miss_strategy,
                    impute_method,
                    encoding_method,
                    scaling_method,
                    outlier_strategy,
                    params,
                    fitted_on,
                    applied_to,
                ],
            ),
        ]

        output_dataset = self._track_output(
            "oPreprocessedDataset",
            [
                rows_after_prep,
                cols_after_prep,
                modified_columns,
                missing_after,
                applied_to_output,
            ],
        )

        return self._run_task(
            "Preprocessing",
            input_datasets,
            [output_dataset],
        )

    # ---------------------------------------------------------
    # 7. FeatureEngineering
    # ---------------------------------------------------------

    def feature_engineering(
        self,
        transf_type,
        source_columns,
        transf_formula,
        params,
        fitted_on,
        applied_to_config,
        created_features,
        rows_after_fe,
        cols_after_fe,
        fe_summary,
        applied_to_output,
    ):
        input_datasets = [
            self._get_output_dataset("oPreprocessedDataset"),
            self._build_dataset(
                "iFeatureEngineeringConfig",
                [
                    transf_type,
                    source_columns,
                    transf_formula,
                    params,
                    fitted_on,
                    applied_to_config,
                ],
            ),
        ]

        output_dataset = self._track_output(
            "oEngineeredDataset",
            [
                created_features,
                rows_after_fe,
                cols_after_fe,
                fe_summary,
                applied_to_output,
            ],
        )

        return self._run_task(
            "FeatureEngineering",
            input_datasets,
            [output_dataset],
        )

    # ---------------------------------------------------------
    # 8. FeatureSelection
    # ---------------------------------------------------------

    def feature_selection(
        self,
        sel_method,
        sel_params,
        sel_metric,
        fitted_on,
        applied_to_config,
        selected_features,
        removed_features,
        importance_scores,
        feats_before_sel,
        feats_after_sel,
        applied_to_output,
    ):
        input_datasets = [
            self._get_output_dataset("oEngineeredDataset"),
            self._build_dataset(
                "iFeatureSelectionConfig",
                [
                    sel_method,
                    sel_params,
                    sel_metric,
                    fitted_on,
                    applied_to_config,
                ],
            ),
        ]

        output_dataset = self._track_output(
            "oSelectedFeatureDataset",
            [
                selected_features,
                removed_features,
                importance_scores,
                feats_before_sel,
                feats_after_sel,
                applied_to_output,
            ],
        )

        return self._run_task(
            "FeatureSelection",
            input_datasets,
            [output_dataset],
        )

    # ---------------------------------------------------------
    # 9. TrainModel
    # ---------------------------------------------------------

    def train_model(
        self,
        algorithm_name,
        library_name,
        library_version,
        hyperparams,
        random_seed,
        env_info,
        model_run_id,
        model_name,
        model_type,
        train_duration,
        train_status,
    ):
        input_datasets = [
            self._get_output_dataset("oSelectedFeatureDataset"),
            self._build_dataset(
                "iTrainModel",
                [
                    algorithm_name,
                    library_name,
                    library_version,
                    hyperparams,
                    random_seed,
                    env_info,
                ],
            ),
        ]

        output_dataset = self._track_output(
            "oTrainModel",
            [
                model_run_id,
                model_name,
                model_type,
                train_duration,
                train_status,
            ],
        )

        return self._run_task(
            "TrainModel",
            input_datasets,
            [output_dataset],
        )

    # ---------------------------------------------------------
    # 10. EvaluateModel
    # ---------------------------------------------------------

    def evaluate_model(
        self,
        model_run_id,
        model_name,
        metrics,
        metrics_list,
        threshold,
        eval_method,
        test_ref,
        confusion_matrix,
        eval_date,
    ):
        if not isinstance(metrics, list) or not metrics:
            raise ValueError(
                "metrics must be a non-empty list"
            )

        if any(
            not isinstance(item, (tuple, list))
            or len(item) != 2
            for item in metrics
        ):
            raise ValueError(
                "Each metric must be a (name, value) pair"
            )

        input_datasets = [
            self._get_output_dataset("oTrainModel"),
            self._build_dataset(
                "iEvaluationConfig",
                [
                    metrics_list,
                    threshold,
                    eval_method,
                    test_ref,
                ],
            ),
        ]

        # Validate before changing state or persisting the task.
        metric_names = [item[0] for item in metrics]
        if any(not isinstance(name, str) or not name.strip() for name in metric_names):
            raise ValueError("Every metric name must be a non-empty string")
        if len(metric_names) != len(set(metric_names)):
            raise ValueError("Metric names must be unique in one evaluation")

        trained_model = self.outputs.get("oTrainModel")
        if trained_model is None:
            raise ValueError("EvaluateModel requires a prior TrainModel call")
        if model_run_id != trained_model[0] or model_name != trained_model[1]:
            raise ValueError("EvaluateModel identity differs from the trained model")

        output_datasets = []
        self.outputs["oEvaluationMetrics"] = {}
        self._evaluation_rows = []

        for metric_name, metric_value in metrics:
            if not isinstance(metric_name, str):
                raise ValueError(
                    "Each metric name must be a string"
                )

            row = [
                model_run_id,
                model_name,
                metric_name,
                metric_value,
                confusion_matrix,
                eval_date,
            ]
            dataset = self._build_dataset("oEvaluationMetrics", row)
            self._evaluation_rows.append(row)
            self.outputs["oEvaluationMetrics"][metric_name] = dataset

            output_datasets.append(dataset)

        return self._run_task(
            "EvaluateModel",
            input_datasets,
            output_datasets,
            save_each_output=True,
        )

    # ---------------------------------------------------------
    # 11. SaveModel (no model selection in MLProv V1)
    # Inputs: oTrainModel and oEvaluationMetrics
    # ---------------------------------------------------------

    def save_model(
        self,
        model_file_path,
        model_format,
        model_checksum,
        save_date,
    ):
        # Match the two input dependencies declared in dataflow.py.
        # The model comes from TrainModel, NOT from EvaluateModel.
        # All metric rows come from the single EvaluateModel execution.
        if not self._evaluation_rows:
            raise ValueError(
                "SaveModel requires a completed EvaluateModel call in MLProv V1"
            )

        input_datasets = [
            self._get_output_dataset("oTrainModel"),
            self._build_dataset_rows("oEvaluationMetrics", self._evaluation_rows),
        ]

        output_dataset = self._track_output(
            "oSavedModel",
            [
                model_file_path,
                model_format,
                model_checksum,
                save_date,
            ],
        )

        return self._run_task(
            "SaveModel",
            input_datasets,
            [output_dataset],
        )

    # ---------------------------------------------------------
    # 12. DeployModel
    # ---------------------------------------------------------

    def deploy_model(
        self,
        deploy_env,
        app_name,
        deploy_version,
        deploy_date,
        deploy_status,
        service_name,
    ):
        input_datasets = [
            self._get_output_dataset("oSavedModel"),
            self._build_dataset(
                "iDeploymentConfig",
                [
                    deploy_env,
                    app_name,
                    deploy_version,
                ],
            ),
        ]

        output_dataset = self._track_output(
            "oDeployedModel",
            [
                deploy_date,
                deploy_status,
                service_name,
            ],
        )

        return self._run_task(
            "DeployModel",
            input_datasets,
            [output_dataset],
        )
