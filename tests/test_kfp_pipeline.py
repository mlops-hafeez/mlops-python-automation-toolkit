import os
from pathlib import Path
from types import SimpleNamespace
import boto3
from mlflow.tracking import MlflowClient
from moto import mock_aws
import yaml
from pipelines.components.ct_components import (
    evaluate_and_gate_op,
    prepare_data_op,
    register_or_promote_op,
    train_model_op,
)
from pipelines.sentiment_ct_pipeline import compile_pipeline
from src.utils.upload_model_artifact import compute_sha256

def make_mock_artifact(path: Path):
    """Lightweight stub mimicking KFP Dataset/Model artifact objects."""
    return SimpleNamespace(path=str(path), metadata={})

def make_mock_metrics(path: Path):
    """Lightweight stub mimicking KFP Metrics artifact with .log_metric()."""
    metadata = {}

    def log_metric(name: str, value: float):
        metadata[name] = value

    return SimpleNamespace(path=str(path), metadata=metadata, log_metric=log_metric)

def test_pipeline_compiles_to_valid_kfp_v2_yaml(tmp_path: Path):
    yaml_path = tmp_path / "sentiment_ct_pipeline.yaml"
    compile_pipeline(yaml_path)

    assert yaml_path.is_file()
    parsed = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))

    assert parsed["pipelineInfo"]["name"] == "sentiment-classifier-ct-pipeline"
    assert "schemaVersion" in parsed

    executors = parsed["deploymentSpec"]["executors"]
    executor_keys = " ".join(executors.keys())
    for component_name in [
        "prepare-data-op",
        "train-model-op",
        "evaluate-and-gate-op",
        "register-or-promote-op",
    ]:
        assert component_name in executor_keys

@mock_aws
def test_full_ct_pipeline_s3_and_mlflow_champion_promotion(tmp_path: Path, monkeypatch):
    # Ensure moto intercepts S3 without hitting a local MinIO endpoint
    monkeypatch.delenv("S3_ENDPOINT_URL", raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")

    bucket_name = "mlops-registry-test"
    model_name = "sentiment-classifier"
    model_version = "v1.0.0"

    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket=bucket_name)

    # Point MLflow to an isolated temporary tracking directory
    tracking_uri = f"sqlite:///{tmp_path}/mlflow.db"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", tracking_uri)

    train_art = make_mock_artifact(tmp_path / "train.csv")
    eval_art = make_mock_artifact(tmp_path / "eval.csv")
    model_art = make_mock_artifact(tmp_path / "model.joblib")
    metrics_art = make_mock_metrics(tmp_path / "metrics.json")

    # 1. Prep -> 2. Train -> 3. Evaluate
    prepare_data_op.python_func(
        raw_csv_path="data/sample/sentiment_train.csv",
        train_dataset=train_art,
        eval_dataset=eval_art,
        test_size=0.25,
        random_state=42,
    )
    train_model_op.python_func(
        train_dataset=train_art,
        trained_model=model_art,
        c_param=2.0,
        max_features=5000,
    )
    passed = evaluate_and_gate_op.python_func(
        eval_dataset=eval_art,
        trained_model=model_art,
        eval_metrics=metrics_art,
        min_f1=0.00,
    )
    assert passed is True

    # 4. Promote to mocked S3 + MLflow @champion alias
    promo_result = register_or_promote_op.python_func(
        trained_model=model_art,
        eval_metrics=metrics_art,
        model_name=model_name,
        model_version=model_version,
        s3_bucket=bucket_name,
    )
    assert f"s3://{bucket_name}/models/{model_name}/{model_version}/model.joblib" in promo_result

    # Verify S3 object exists and SHA-256 metadata matches local file
    expected_sha256 = compute_sha256(Path(model_art.path))
    s3_key = f"models/{model_name}/{model_version}/model.joblib"
    head = s3.head_object(Bucket=bucket_name, Key=s3_key)
    assert head["Metadata"]["sha256"] == expected_sha256
    assert head["Metadata"]["f1_score"] == str(metrics_art.metadata["f1_score"])

    # Verify MLflow Model Registry @champion alias resolves to Version 1
    client = MlflowClient(tracking_uri=tracking_uri)
    champion_mv = client.get_model_version_by_alias(name=model_name, alias="champion")
    assert str(champion_mv.version) == "1"
    assert champion_mv.name == model_name

