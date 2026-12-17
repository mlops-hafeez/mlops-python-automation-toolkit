import json
from pathlib import Path
import boto3
from mlflow.tracking import MlflowClient
from moto import mock_aws
from pipelines.run_ct_loop import run_ct_orchestrator
from src.utils.upload_model_artifact import compute_sha256

@mock_aws
def test_ct_loop_path_a_healthy_skips_retraining(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("S3_ENDPOINT_URL", raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")

    tracking_uri = f"sqlite:///{tmp_path}/mlflow.db"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", tracking_uri)

    artifacts_dir = tmp_path / "artifacts"
    summary_path = artifacts_dir / "ct_run_summary.json"

    summary = run_ct_orchestrator(
        reference_csv=Path("data/sample/sentiment_eval.csv"),
        prod_logs_csv=Path("data/sample/sentiment_eval.csv"),
        train_csv=Path("data/sample/sentiment_train.csv"),
        eval_csv=Path("data/sample/sentiment_eval.csv"),
        golden_csv=Path("data/sample/sentiment_eval.csv"),
        force_retrain=False,
        s3_bucket="mlops-e2e-healthy",
        artifacts_dir=artifacts_dir,
        summary_path=summary_path,
    )

    assert summary["drift_detected"] is False
    assert summary["retrained"] is False
    assert summary["promoted_to_champion"] is False
    assert summary_path.is_file()

    # Verify zero models were registered in MLflow
    client = MlflowClient(tracking_uri=tracking_uri)
    assert client.search_registered_models() == []

@mock_aws
def test_ct_loop_path_b_drifted_triggers_full_promotion(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("S3_ENDPOINT_URL", raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")

    bucket_name = "mlops-e2e-drifted"
    model_name = "sentiment-classifier"
    version_tag = "v1.0.0-ct"

    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket=bucket_name)

    tracking_uri = f"sqlite:///{tmp_path}/mlflow.db"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", tracking_uri)

    artifacts_dir = tmp_path / "artifacts"
    summary_path = artifacts_dir / "ct_run_summary.json"

    summary = run_ct_orchestrator(
        reference_csv=Path("data/sample/sentiment_eval.csv"),
        prod_logs_csv=Path("data/sample/prod_inference_logs.csv"),
        train_csv=Path("data/sample/sentiment_train.csv"),
        eval_csv=Path("data/sample/sentiment_eval.csv"),
        golden_csv=Path("data/sample/sentiment_eval.csv"),
        force_retrain=False,
        min_f1=0.70,
        model_name=model_name,
        model_version=version_tag,
        s3_bucket=bucket_name,
        artifacts_dir=artifacts_dir,
        summary_path=summary_path,
    )

    assert summary["drift_detected"] is True
    assert summary["retrained"] is True
    assert summary["quality_gate_passed"] is True
    assert summary["challenger_version"] == "1"
    assert summary["promoted_to_champion"] is True
    assert summary_path.is_file()

    saved_json = json.loads(summary_path.read_text(encoding="utf-8"))
    assert saved_json["promoted_to_champion"] is True

    # Verify S3 artifact exists and SHA-256 metadata matches local model.joblib
    s3_key = f"models/{model_name}/{version_tag}/model.joblib"
    head = s3.head_object(Bucket=bucket_name, Key=s3_key)
    expected_sha = compute_sha256(artifacts_dir / "model.joblib")
    assert head["Metadata"]["sha256"] == expected_sha
    assert summary["sha256"] == expected_sha

    # Verify MLflow @champion alias resolves to Version 1
    client = MlflowClient(tracking_uri=tracking_uri)
    champion_mv = client.get_model_version_by_alias(name=model_name, alias="champion")
    assert str(champion_mv.version) == "1"

