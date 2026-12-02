import requests
import os

from dfa_lib_python.ProvenanceObject import ProvenanceObject
from dfa_lib_python.transformation import Transformation
from dfa_lib_python.attribute import Attribute
from dfa_lib_python.attribute_type import AttributeType
from dfa_lib_python.set import Set
from dfa_lib_python.set_type import SetType


dfa_url = os.environ.get("DFA_URL", "http://localhost:22000/")


class MLProvDataflow(ProvenanceObject):
    """
    MLProv predefined dataflow WITH set dependencies.

    This version is designed to generate a connected provenance graph in DfAnalyzer.

    Main design choice:
    - Each transformation has one main output set.
    - SplitData produces one output set: oSplitDataset.
    - oSplitDataset summarizes train/validation/test metadata.
    - This avoids ambiguity caused by multiple outputs such as oTrainSet,
      oValidationSet, and oTestSet.

    Connected workflow:
        DataMartAccess
        -> DatasetExtraction
        -> LoadDataset
        -> DataCleaning
        -> SplitData
        -> Preprocessing
        -> FeatureEngineering
        -> FeatureSelection
        -> TrainModel
        -> EvaluateModel
        -> SaveModel
        -> DeployModel

    V1 scope: one model per workflow execution; no SelectBestModel.
    SaveModel consumes the model produced by TrainModel and the
    evaluation metadata produced by EvaluateModel.
    """

    def __init__(self, tag, predefined=False, email="", transformations=None):
        ProvenanceObject.__init__(self, tag)

        if transformations is None:
            transformations = []

        self.transformations = transformations
        self.email = email
        self.predefined = predefined

    @property
    def transformations(self):
        return self._transformations

    @transformations.setter
    def transformations(self, transformations):
        assert isinstance(transformations, list), \
            "The transformations must be in a list."

        result = []
        for transformation in transformations:
            assert isinstance(transformation, Transformation), \
                "The transformation must be valid."
            result.append(transformation.get_specification())

        self._transformations = result

    def add_transformation(self, transformation):
        assert isinstance(transformation, Transformation), \
            "The parameter must be a Transformation."

        self._transformations.append(transformation.get_specification())

    @property
    def predefined(self):
        return self._predefined

    @predefined.setter
    def predefined(self, predefined):
        assert isinstance(predefined, bool), \
            "The predefined parameter must be a boolean."

        self._predefined = predefined

        if predefined is True:
            self._build_mlprov_predefined_dataflow()

    @property
    def email(self):
        return self._email

    @email.setter
    def email(self, email):
        assert isinstance(email, str), \
            "The email must be a string."

        self._email = email

    def _build_mlprov_predefined_dataflow(self):

        # ============================================================
        # 1. DataMartAccess
        # ============================================================

        tf1 = Transformation("DataMartAccess")

        tf1_input = Set(
            "iDataMartAccess",
            SetType.INPUT,
            [
                Attribute("DATAMART_NAME", AttributeType.TEXT),
                Attribute("DATAMART_VERSION", AttributeType.TEXT),
                Attribute("SNAPSHOT_ID", AttributeType.TEXT),
                Attribute("SCHEMA_VERSION", AttributeType.TEXT),
                Attribute("AUTH_REF", AttributeType.TEXT),
                Attribute("ACCESS_DATE", AttributeType.TEXT)
            ]
        )

        tf1_output = Set(
            "oDataMartAccess",
            SetType.OUTPUT,
            [
                Attribute("DATAMART_ACCESS_ID", AttributeType.TEXT)
            ]
        )

        tf1.set_sets([tf1_input, tf1_output])
        self.add_transformation(tf1)

        # ============================================================
        # 2. DatasetExtraction
        # Depends on DataMartAccess
        # ============================================================

        tf2 = Transformation("DatasetExtraction")

        tf1_output.set_type(SetType.INPUT)
        tf1_output.dependency = tf1._tag

        tf2_input = Set(
            "iDatasetExtraction",
            SetType.INPUT,
            [
                Attribute("SQL_QUERY", AttributeType.TEXT),
                Attribute("QUERY_HASH", AttributeType.TEXT),
                Attribute("SELECTED_TABLES", AttributeType.TEXT),
                Attribute("SELECTED_COLUMNS", AttributeType.TEXT),
                Attribute("FILTER_CONDITIONS", AttributeType.TEXT),
                Attribute("JOIN_CONDITIONS", AttributeType.TEXT),
                Attribute("COHORT_CRITERIA", AttributeType.TEXT),
                Attribute("TARGET_DEF", AttributeType.TEXT)
            ]
        )

        tf2_output = Set(
            "oDatasetExtraction",
            SetType.OUTPUT,
            [
                Attribute("DATASET_ID", AttributeType.TEXT),
                Attribute("DATASET_PATH", AttributeType.FILE),
                Attribute("DATASET_CHECKSUM", AttributeType.TEXT),
                Attribute("N_ROWS", AttributeType.NUMERIC),
                Attribute("N_COLUMNS", AttributeType.NUMERIC),
                Attribute("EXTRACTION_DATE", AttributeType.TEXT)
            ]
        )

        tf2.set_sets([tf1_output, tf2_input, tf2_output])
        self.add_transformation(tf2)

        # ============================================================
        # 3. LoadDataset
        # Depends on DatasetExtraction
        # ============================================================

        tf3 = Transformation("LoadDataset")

        tf2_output.set_type(SetType.INPUT)
        tf2_output.dependency = tf2._tag

        tf3_input = Set(
            "iLoadConfig",
            SetType.INPUT,
            [
                Attribute("DATASET_FORMAT", AttributeType.TEXT),
                Attribute("LOAD_METHOD", AttributeType.TEXT),
                Attribute("LOAD_PARAMS", AttributeType.TEXT)
            ]
        )

        tf3_output = Set(
            "oLoadedDataset",
            SetType.OUTPUT,
            [
                Attribute("ROWS_LOADED", AttributeType.NUMERIC),
                Attribute("COLS_LOADED", AttributeType.NUMERIC),
                Attribute("COLUMN_NAMES", AttributeType.TEXT),
                Attribute("COLUMN_TYPES", AttributeType.TEXT),
                Attribute("MISSING_SUMMARY", AttributeType.TEXT)
            ]
        )

        tf3.set_sets([tf2_output, tf3_input, tf3_output])
        self.add_transformation(tf3)

        # ============================================================
        # 4. DataCleaning
        # Depends on LoadDataset
        # ============================================================

        tf4 = Transformation("DataCleaning")

        tf3_output.set_type(SetType.INPUT)
        tf3_output.dependency = tf3._tag

        tf4_input = Set(
            "iDataCleaningConfig",
            SetType.INPUT,
            [
                Attribute("DUP_STRATEGY", AttributeType.TEXT),
                Attribute("TYPE_STRATEGY", AttributeType.TEXT),
                Attribute("RENAME_STRATEGY", AttributeType.TEXT),
                Attribute("DROPPED_COLUMNS", AttributeType.TEXT),
                Attribute("GLOBAL_FILTERS", AttributeType.TEXT),
                Attribute("PARAMS", AttributeType.TEXT)
            ]
        )

        tf4_output = Set(
            "oCleanedDataset",
            SetType.OUTPUT,
            [
                Attribute("ROWS_AFTER_CLEAN", AttributeType.NUMERIC),
                Attribute("COLS_AFTER_CLEAN", AttributeType.NUMERIC),
                Attribute("N_REMOVED_DUP", AttributeType.NUMERIC),
                Attribute("N_REMOVED_ROWS", AttributeType.NUMERIC),
                Attribute("MODIFIED_COLUMNS", AttributeType.TEXT),
                Attribute("CLEANING_SUMMARY", AttributeType.TEXT)
            ]
        )

        tf4.set_sets([tf3_output, tf4_input, tf4_output])
        self.add_transformation(tf4)

        # ============================================================
        # 5. SplitData
        # Depends on DataCleaning
        # Important: one main output only: oSplitDataset
        # ============================================================

        tf5 = Transformation("SplitData")

        tf4_output.set_type(SetType.INPUT)
        tf4_output.dependency = tf4._tag

        tf5_input = Set(
            "iSplitConfig",
            SetType.INPUT,
            [
                Attribute("SPLIT_METHOD", AttributeType.TEXT),
                Attribute("TRAIN_SIZE", AttributeType.NUMERIC),
                Attribute("VAL_SIZE", AttributeType.NUMERIC),
                Attribute("TEST_SIZE", AttributeType.NUMERIC),
                Attribute("K_FOLDS", AttributeType.NUMERIC),
                Attribute("RANDOM_SEED", AttributeType.NUMERIC),
                Attribute("STRAT_VAR", AttributeType.TEXT),
                Attribute("GROUP_VAR", AttributeType.TEXT)
            ]
        )

        tf5_output = Set(
            "oSplitDataset",
            SetType.OUTPUT,
            [
                Attribute("TRAIN_ROWS", AttributeType.NUMERIC),
                Attribute("VAL_ROWS", AttributeType.NUMERIC),
                Attribute("TEST_ROWS", AttributeType.NUMERIC),
                Attribute("TRAIN_IDS_HASH", AttributeType.TEXT),
                Attribute("VAL_IDS_HASH", AttributeType.TEXT),
                Attribute("TEST_IDS_HASH", AttributeType.TEXT),
                Attribute("TRAIN_CLASS_DIST", AttributeType.TEXT),
                Attribute("VAL_CLASS_DIST", AttributeType.TEXT),
                Attribute("TEST_CLASS_DIST", AttributeType.TEXT)
            ]
        )

        tf5.set_sets([tf4_output, tf5_input, tf5_output])
        self.add_transformation(tf5)

        # ============================================================
        # 6. Preprocessing
        # Depends on SplitData
        # ============================================================

        tf6 = Transformation("Preprocessing")

        tf5_output.set_type(SetType.INPUT)
        tf5_output.dependency = tf5._tag

        tf6_input = Set(
            "iPreprocessingConfig",
            SetType.INPUT,
            [
                Attribute("MISS_STRATEGY", AttributeType.TEXT),
                Attribute("IMPUTE_METHOD", AttributeType.TEXT),
                Attribute("ENCODING_METHOD", AttributeType.TEXT),
                Attribute("SCALING_METHOD", AttributeType.TEXT),
                Attribute("OUTLIER_STRATEGY", AttributeType.TEXT),
                Attribute("PARAMS", AttributeType.LONG_TEXT),
                Attribute("FITTED_ON", AttributeType.TEXT),
                Attribute("APPLIED_TO", AttributeType.TEXT)
            ]
        )

        tf6_output = Set(
            "oPreprocessedDataset",
            SetType.OUTPUT,
            [
                Attribute("ROWS_AFTER_PREP", AttributeType.NUMERIC),
                Attribute("COLS_AFTER_PREP", AttributeType.NUMERIC),
                Attribute("MODIFIED_COLUMNS", AttributeType.TEXT),
                Attribute("MISSING_AFTER", AttributeType.LONG_TEXT),
                Attribute("APPLIED_TO", AttributeType.TEXT)
            ]
        )

        tf6.set_sets([tf5_output, tf6_input, tf6_output])
        self.add_transformation(tf6)

        # ============================================================
        # 7. FeatureEngineering
        # Depends on Preprocessing
        # ============================================================

        tf7 = Transformation("FeatureEngineering")

        tf6_output.set_type(SetType.INPUT)
        tf6_output.dependency = tf6._tag

        tf7_input = Set(
            "iFeatureEngineeringConfig",
            SetType.INPUT,
            [
                Attribute("TRANSF_TYPE", AttributeType.TEXT),
                Attribute("SOURCE_COLUMNS", AttributeType.TEXT),
                Attribute("TRANSF_FORMULA", AttributeType.TEXT),
                Attribute("PARAMS", AttributeType.TEXT),
                Attribute("FITTED_ON", AttributeType.TEXT),
                Attribute("APPLIED_TO", AttributeType.TEXT)
            ]
        )

        tf7_output = Set(
            "oEngineeredDataset",
            SetType.OUTPUT,
            [
                Attribute("CREATED_FEATURES", AttributeType.TEXT),
                Attribute("ROWS_AFTER_FE", AttributeType.NUMERIC),
                Attribute("COLS_AFTER_FE", AttributeType.NUMERIC),
                Attribute("FE_SUMMARY", AttributeType.TEXT),
                Attribute("APPLIED_TO", AttributeType.TEXT)
            ]
        )

        tf7.set_sets([tf6_output, tf7_input, tf7_output])
        self.add_transformation(tf7)

        # ============================================================
        # 8. FeatureSelection
        # Depends on FeatureEngineering
        # ============================================================

        tf8 = Transformation("FeatureSelection")

        tf7_output.set_type(SetType.INPUT)
        tf7_output.dependency = tf7._tag

        tf8_input = Set(
            "iFeatureSelectionConfig",
            SetType.INPUT,
            [
                Attribute("SEL_METHOD", AttributeType.TEXT),
                Attribute("SEL_PARAMS", AttributeType.TEXT),
                Attribute("SEL_METRIC", AttributeType.TEXT),
                Attribute("FITTED_ON", AttributeType.TEXT),
                Attribute("APPLIED_TO", AttributeType.TEXT)
            ]
        )

        tf8_output = Set(
            "oSelectedFeatureDataset",
            SetType.OUTPUT,
            [
                Attribute("SELECTED_FEATURES", AttributeType.TEXT),
                Attribute("REMOVED_FEATURES", AttributeType.TEXT),
                Attribute("IMPORTANCE_SCORES", AttributeType.TEXT),
                Attribute("FEATS_BEFORE_SEL", AttributeType.NUMERIC),
                Attribute("FEATS_AFTER_SEL", AttributeType.NUMERIC),
                Attribute("APPLIED_TO", AttributeType.TEXT)
            ]
        )

        tf8.set_sets([tf7_output, tf8_input, tf8_output])
        self.add_transformation(tf8)

        # ============================================================
        # 9. TrainModel
        # Depends on FeatureSelection
        # ============================================================

        tf9 = Transformation("TrainModel")

        tf8_output.set_type(SetType.INPUT)
        tf8_output.dependency = tf8._tag

        tf9_input = Set(
            "iTrainModel",
            SetType.INPUT,
            [
                Attribute("ALGORITHM_NAME", AttributeType.TEXT),
                Attribute("LIBRARY_NAME", AttributeType.TEXT),
                Attribute("LIBRARY_VERSION", AttributeType.TEXT),
                Attribute("HYPERPARAMS", AttributeType.TEXT),
                Attribute("RANDOM_SEED", AttributeType.NUMERIC),
                Attribute("ENV_INFO", AttributeType.TEXT)
            ]
        )

        tf9_output = Set(
            "oTrainModel",
            SetType.OUTPUT,
            [
                Attribute("MODEL_RUN_ID", AttributeType.TEXT),
                Attribute("MODEL_NAME", AttributeType.TEXT),
                Attribute("MODEL_TYPE", AttributeType.TEXT),
                Attribute("TRAIN_DURATION", AttributeType.TEXT),
                Attribute("TRAIN_STATUS", AttributeType.TEXT)
            ]
        )

        tf9.set_sets([tf8_output, tf9_input, tf9_output])
        self.add_transformation(tf9)

        # ============================================================
        # 10. EvaluateModel
        # Depends on TrainModel
        # ============================================================

        tf10 = Transformation("EvaluateModel")

        tf9_output.set_type(SetType.INPUT)
        tf9_output.dependency = tf9._tag

        tf10_input = Set(
            "iEvaluationConfig",
            SetType.INPUT,
            [
                Attribute("METRICS_LIST", AttributeType.TEXT),
                Attribute("THRESHOLD", AttributeType.NUMERIC),
                Attribute("EVAL_METHOD", AttributeType.TEXT),
                Attribute("TEST_REF", AttributeType.TEXT)
            ]
        )

        tf10_output = Set(
            "oEvaluationMetrics",
            SetType.OUTPUT,
            [
                Attribute("MODEL_RUN_ID", AttributeType.TEXT),
                Attribute("MODEL_NAME", AttributeType.TEXT),
                Attribute("METRIC_NAME", AttributeType.TEXT),
                Attribute("METRIC_VALUE", AttributeType.NUMERIC),
                Attribute("CONFUSION_MATRIX", AttributeType.TEXT),
                Attribute("EVAL_DATE", AttributeType.TEXT)
            ]
        )

        tf10.set_sets([tf9_output, tf10_input, tf10_output])
        self.add_transformation(tf10)

        # ============================================================
        # 11. SaveModel
        # Depends on TrainModel (actual model identity) AND
        # EvaluateModel (evaluation context / decision to persist).
        # No SelectBestModel in MLProv V1.
        # ============================================================

        tf11 = Transformation("SaveModel")

        # Already configured as INPUT from TrainModel when building
        # EvaluateModel; reuse the same dependency for model provenance.
        # The model being saved is oTrainModel, NOT oEvaluationMetrics.
        # tf9_output.dependency == tf9._tag

        # Capture that saving takes place after evaluation. This dataset
        # carries evaluation metadata, not the model object itself.
        tf10_output.set_type(SetType.INPUT)
        tf10_output.dependency = tf10._tag

        tf11_output = Set(
            "oSavedModel",
            SetType.OUTPUT,
            [
                Attribute("MODEL_FILE_PATH", AttributeType.FILE),
                Attribute("MODEL_FORMAT", AttributeType.TEXT),
                Attribute("MODEL_CHECKSUM", AttributeType.TEXT),
                Attribute("SAVE_DATE", AttributeType.TEXT)
            ]
        )

        tf11.set_sets([tf9_output, tf10_output, tf11_output])
        self.add_transformation(tf11)

        # ============================================================
        # 12. DeployModel
        # Depends on SaveModel
        # ============================================================

        tf12 = Transformation("DeployModel")

        tf11_output.set_type(SetType.INPUT)
        tf11_output.dependency = tf11._tag

        tf12_input = Set(
            "iDeploymentConfig",
            SetType.INPUT,
            [
                Attribute("DEPLOY_ENV", AttributeType.TEXT),
                Attribute("APP_NAME", AttributeType.TEXT),
                Attribute("DEPLOY_VERSION", AttributeType.TEXT)
            ]
        )

        tf12_output = Set(
            "oDeployedModel",
            SetType.OUTPUT,
            [
                Attribute("DEPLOY_DATE", AttributeType.TEXT),
                Attribute("DEPLOY_STATUS", AttributeType.TEXT),
                Attribute("SERVICE_NAME", AttributeType.TEXT)
            ]
        )

        tf12.set_sets([tf11_output, tf12_input, tf12_output])
        self.add_transformation(tf12)

    def get_specification(self):
        specification = {
            "tag": self._tag,
            "transformations": self._transformations
        }

        if self._email != "":
            specification["email"] = self._email

        return specification

    def save(self, versioned=False):
        url = dfa_url.rstrip("/") + "/pde/dataflow/json"
        r = requests.post(url, params={"wait": "true"} if versioned else None,
                          json=self.get_specification(), timeout=65)
        if versioned:
            r.raise_for_status()
            version = r.json().get("df_version")
            if type(version) is not int or version <= 0:
                raise RuntimeError("Server did not acknowledge a persisted dataflow version")
            return version
        print(r.status_code)
        print(r.text)
