from dfa_lib_python.dataflow import MLProvDataflow
from dfa_lib_python.task import Task
from dfa_lib_python.dataset import DataSet
from dfa_lib_python.element import Element


# Short dataflow tag to avoid varchar length problems.
# Change it when you rerun the experiment.
dataflow_tag = "mlpconn1"


# ============================================================
# 0. Save predefined MLProv connected dataflow
# ============================================================

df = MLProvDataflow(
    tag=dataflow_tag,
    predefined=True,
    email="mohammed.amraoui@example.com"
)

df.save()


# ============================================================
# t1. DataMartAccess
# ============================================================

t1 = Task(1, dataflow_tag, "datamartaccess")

t1.add_dataset(DataSet("iDataMartAccess", [
    Element([
        "eHOP",
        "v2026",
        "snap01",
        "schema1",
        "MR004",
        "2026-06-11"
    ])
]))

t1.begin()

t1.add_dataset(DataSet("oDataMartAccess", [
    Element([
        "dma001"
    ])
]))

t1.end()


# ============================================================
# t2. DatasetExtraction
# Depends on oDataMartAccess
# ============================================================

t2 = Task(2, dataflow_tag, "datasetextraction", dependency=t1)

t2.add_dataset(DataSet("oDataMartAccess", [
    Element([
        "dma001"
    ])
]))

t2.add_dataset(DataSet("iExtractionQuery", [
    Element([
        "SELECT age, sex, creatinine, ef, target FROM hf_table;",
        "qh001",
        "hf_table",
        "age,sex,creatinine,ef,target",
        "age IS NOT NULL",
        "none",
        "adult heart failure patients",
        "target=mortality"
    ])
]))

t2.begin()

t2.add_dataset(DataSet("oExtractedDataset", [
    Element([
        "ds001",
        "/tmp/ds.csv",
        "chk001",
        100,
        5,
        "2026-06-11"
    ])
]))

t2.end()


# ============================================================
# t3. LoadDataset
# Depends on oExtractedDataset
# ============================================================

t3 = Task(3, dataflow_tag, "loaddataset", dependency=t2)

t3.add_dataset(DataSet("oExtractedDataset", [
    Element([
        "ds001",
        "/tmp/ds.csv",
        "chk001",
        100,
        5,
        "2026-06-11"
    ])
]))

t3.add_dataset(DataSet("iLoadConfig", [
    Element([
        "csv",
        "pandas.read_csv",
        '{"sep": ","}'
    ])
]))

t3.begin()

t3.add_dataset(DataSet("oLoadedDataset", [
    Element([
        100,
        5,
        "age,sex,creatinine,ef,target",
        '{"age":"int","creatinine":"float","target":"int"}',
        '{"creatinine":2}'
    ])
]))

t3.end()


# ============================================================
# t4. DataCleaning
# Depends on oLoadedDataset
# ============================================================

t4 = Task(4, dataflow_tag, "datacleaning", dependency=t3)

t4.add_dataset(DataSet("oLoadedDataset", [
    Element([
        100,
        5,
        "age,sex,creatinine,ef,target",
        '{"age":"int","creatinine":"float","target":"int"}',
        '{"creatinine":2}'
    ])
]))

t4.add_dataset(DataSet("iDataCleaningConfig", [
    Element([
        "drop_duplicates",
        "none",
        "none",
        "patient_id",
        "none",
        '{"static":"yes"}'
    ])
]))

t4.begin()

t4.add_dataset(DataSet("oCleanedDataset", [
    Element([
        98,
        4,
        2,
        2,
        "patient_id",
        '{"removed_duplicates":2}'
    ])
]))

t4.end()


# ============================================================
# t5. SplitData
# Depends on oCleanedDataset
# IMPORTANT: one main output oSplitDataset
# ============================================================

t5 = Task(5, dataflow_tag, "splitdata", dependency=t4)

t5.add_dataset(DataSet("oCleanedDataset", [
    Element([
        98,
        4,
        2,
        2,
        "patient_id",
        '{"removed_duplicates":2}'
    ])
]))

t5.add_dataset(DataSet("iSplitConfig", [
    Element([
        "stratified_split",
        0.8,
        0.0,
        0.2,
        0,
        42,
        "target",
        "none"
    ])
]))

t5.begin()

t5.add_dataset(DataSet("oSplitDataset", [
    Element([
        78,
        0,
        20,
        "trhash001",
        "none",
        "tehash001",
        '{"0":55,"1":23}',
        "none",
        '{"0":14,"1":6}'
    ])
]))

t5.end()


# ============================================================
# t6. Preprocessing
# Depends on oSplitDataset
# ============================================================

t6 = Task(6, dataflow_tag, "preprocessing", dependency=t5)

t6.add_dataset(DataSet("oSplitDataset", [
    Element([
        78,
        0,
        20,
        "trhash001",
        "none",
        "tehash001",
        '{"0":55,"1":23}',
        "none",
        '{"0":14,"1":6}'
    ])
]))

t6.add_dataset(DataSet("iPreprocessingConfig", [
    Element([
        "imputation",
        "median",
        "one_hot",
        "standard",
        "none",
        '{"imputer":"median"}',
        "train",
        "train,val,test"
    ])
]))

t6.begin()

t6.add_dataset(DataSet("oPreprocessedDataset", [
    Element([
        78,
        6,
        "creatinine,sex",
        "{}",
        "train,val,test"
    ])
]))

t6.end()


# ============================================================
# t7. FeatureEngineering
# Depends on oPreprocessedDataset
# ============================================================

t7 = Task(7, dataflow_tag, "featureengineering", dependency=t6)

t7.add_dataset(DataSet("oPreprocessedDataset", [
    Element([
        78,
        6,
        "creatinine,sex",
        "{}",
        "train,val,test"
    ])
]))

t7.add_dataset(DataSet("iFeatureEngineeringConfig", [
    Element([
        "ratio",
        "creatinine,ef",
        "risk_ratio=creatinine/ef",
        '{"eps":0.001}',
        "train",
        "train,val,test"
    ])
]))

t7.begin()

t7.add_dataset(DataSet("oEngineeredDataset", [
    Element([
        "risk_ratio",
        78,
        7,
        '{"created":1}',
        "train,val,test"
    ])
]))

t7.end()


# ============================================================
# t8. FeatureSelection
# Depends on oEngineeredDataset
# ============================================================

t8 = Task(8, dataflow_tag, "featureselection", dependency=t7)

t8.add_dataset(DataSet("oEngineeredDataset", [
    Element([
        "risk_ratio",
        78,
        7,
        '{"created":1}',
        "train,val,test"
    ])
]))

t8.add_dataset(DataSet("iFeatureSelectionConfig", [
    Element([
        "manual",
        '{"by":"expert"}',
        "none",
        "train",
        "train,val,test"
    ])
]))

t8.begin()

t8.add_dataset(DataSet("oSelectedFeatureDataset", [
    Element([
        "age,creatinine,ef,risk_ratio",
        "sex",
        '{"risk_ratio":0.5}',
        7,
        4,
        "train,val,test"
    ])
]))

t8.end()


# ============================================================
# t9. TrainModel
# Depends on oSelectedFeatureDataset
# ============================================================

t9 = Task(9, dataflow_tag, "trainmodel", dependency=t8)

t9.add_dataset(DataSet("oSelectedFeatureDataset", [
    Element([
        "age,creatinine,ef,risk_ratio",
        "sex",
        '{"risk_ratio":0.5}',
        7,
        4,
        "train,val,test"
    ])
]))

t9.add_dataset(DataSet("iTrainModelConfig", [
    Element([
        "RandomForest",
        "sklearn",
        "1.4.2",
        '{"n_estimators":100}',
        42,
        '{"python":"3.10"}'
    ])
]))

t9.begin()

t9.add_dataset(DataSet("oTrainedModel", [
    Element([
        "mr001",
        "RandomForest",
        "classification",
        "0.23s",
        "success"
    ])
]))

t9.end()


# ============================================================
# t10. EvaluateModel
# Depends on oTrainedModel
# ============================================================

t10 = Task(10, dataflow_tag, "evaluatemodel", dependency=t9)

t10.add_dataset(DataSet("oTrainedModel", [
    Element([
        "mr001",
        "RandomForest",
        "classification",
        "0.23s",
        "success"
    ])
]))

t10.add_dataset(DataSet("iEvaluationConfig", [
    Element([
        "acc,precision,recall,f1,bacc,mcc",
        0.5,
        "test_set",
        "tehash001"
    ])
]))

t10.begin()

metrics = [
    ("accuracy", 0.85),
    ("precision", 0.80),
    ("recall", 0.75),
    ("f1", 0.77),
    ("bacc", 0.82),
    ("mcc", 0.61)
]

for metric_name, metric_value in metrics:
    t10.add_dataset(DataSet("oEvaluationMetrics", [
        Element([
            "mr001",
            "RandomForest",
            metric_name,
            metric_value,
            "[[14,0],[3,3]]",
            "2026-06-11"
        ])
    ]))
    t10.save()

t10.end()


# ============================================================
# t11. SelectBestModel
# Depends on oEvaluationMetrics
# ============================================================

t11 = Task(11, dataflow_tag, "selectbestmodel", dependency=t10)

t11.add_dataset(DataSet("oEvaluationMetrics", [
    Element([
        "mr001",
        "RandomForest",
        "f1",
        0.77,
        "[[14,0],[3,3]]",
        "2026-06-11"
    ])
]))

t11.add_dataset(DataSet("iSelectionConfig", [
    Element([
        "f1",
        "highest"
    ])
]))

t11.begin()

t11.add_dataset(DataSet("oBestModel", [
    Element([
        "mr001",
        "RandomForest",
        0.77,
        "highest f1",
        "2026-06-11"
    ])
]))

t11.end()


# ============================================================
# t12. SaveModel
# Depends on oBestModel
# ============================================================

t12 = Task(12, dataflow_tag, "savemodel", dependency=t11)

t12.add_dataset(DataSet("oBestModel", [
    Element([
        "mr001",
        "RandomForest",
        0.77,
        "highest f1",
        "2026-06-11"
    ])
]))

t12.begin()

t12.add_dataset(DataSet("oSavedModel", [
    Element([
        "/tmp/model.joblib",
        "joblib",
        "mchk001",
        "2026-06-11"
    ])
]))

t12.end()


# ============================================================
# t13. DeployModel
# Depends on oSavedModel
# ============================================================

t13 = Task(13, dataflow_tag, "deploymodel", dependency=t12)

t13.add_dataset(DataSet("oSavedModel", [
    Element([
        "/tmp/model.joblib",
        "joblib",
        "mchk001",
        "2026-06-11"
    ])
]))

t13.add_dataset(DataSet("iDeploymentConfig", [
    Element([
        "local",
        "notebook_app",
        "v1"
    ])
]))

t13.begin()

t13.add_dataset(DataSet("oDeployedModel", [
    Element([
        "2026-06-11",
        "not_deployed",
        "none"
    ])
]))

t13.end()


print("MLProv connected static test finished successfully.")
