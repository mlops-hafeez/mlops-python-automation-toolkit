from pathlib import Path
import boto3
import joblib
import mlflow
import mlflow.sklearn
from mlflow.tracking import MlflowClient
from moto import mock_aws
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from serving.kserve_model import SentimentKServeModel
from serving.model_loader import compute_file_sha256, load_active_model

def _train_dummy_sklearn_model() -> Pipeline:
    pipe = Pipeline([
        ("tfidf", TfidfVectorizer()),
        ("clf", LogisticRegression(random_state=42)),
    ])
    texts = [
        "Kubernetes autoscaling handled traffic smoothly",
        "Zero downtime canary rollout succeeded",
        "Pod crashed with OOMKilled memory leak",
        "Deployment failed due to readiness probe timeout",
    ]
    labels = [1, 1, 0, 0]
    pipe.fit(texts, labels)
    return pipe

def test_load_active_model_from_mlflow_champion_alias(tmp_path: Path, monkeypatch):
    tracking_uri = f"sqlite:///{tmp_path}/mlflow.db"
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment("test-serving-loader")

    sk_model = _train_dummy_sklearn_model()
    local_joblib = tmp_path / "model.joblib"
    joblib.dump(sk_model, local_joblib)
    expected_sha = compute_file_sha256(local_joblib)

    with mlflow.start_run():
        mlflow.set_tag("sha256", expected_sha)
        info = mlflow.sklearn.log_model(sk_model=sk_model, artifact_path="model")
        mv = mlflow.register_model(model_uri=info.model_uri, name="sentiment-classifier")

    client = MlflowClient(tracking_uri=tracking_uri)
    client.set_registered_model_alias(name="sentiment-classifier", alias="champion", version=mv.version)

    monkeypatch.setenv("MODEL_SOURCE", "mlflow_registry")
    monkeypatch.setenv("MLFLOW_TRACKING_URI", tracking_uri)
    monkeypatch.setenv("MODEL_NAME", "sentiment-classifier")
    monkeypatch.setenv("MODEL_ALIAS", "champion")
    monkeypatch.delenv("S3_MODEL_URI", raising=False)

    wrapper = load_active_model()
    assert wrapper.model_source == "mlflow_registry"
    assert wrapper.resolved_version == "sentiment-classifier@champion-v1"
    assert wrapper.sha256_verified is True
    assert wrapper.sha256 == expected_sha

    preds = wrapper.predict_texts([
        "Autoscaling handled traffic smoothly",
        "Pod crashed with memory leak",
    ])
    assert len(preds) == 2
    assert preds[0]["label"] in {"POSITIVE", "NEGATIVE"}
    assert 0.0 <= preds[0]["score"] <= 1.0

    # Verify KServe wrapper integrates load_active_model() and metadata endpoint
    kserve_model = SentimentKServeModel("sentiment-classifier")
    assert kserve_model.load() is True
    assert kserve_model.ready is True
    assert kserve_model.model_version == "sentiment-classifier@champion-v1"

    meta = kserve_model.get_metadata()
    assert meta["resolved_version"] == "sentiment-classifier@champion-v1"
    assert meta["sha256_verified"] is True

@mock_aws
def test_s3_sha256_mismatch_blocks_kserve_readiness(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("S3_ENDPOINT_URL", raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")

    bucket = "mlops-integrity-test"
    key = "models/sentiment-classifier/v1.0.0/model.joblib"
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket=bucket)

    local_joblib = tmp_path / "model.joblib"
    joblib.dump(_train_dummy_sklearn_model(), local_joblib)

    # Upload artifact with a deliberately corrupted/mismatched sha256 metadata tag
    s3.upload_file(
        Filename=str(local_joblib),
        Bucket=bucket,
        Key=key,
        ExtraArgs={"Metadata": {"sha256": "0" * 64}},
    )

    monkeypatch.setenv("MODEL_SOURCE", "s3")
    monkeypatch.setenv("S3_MODEL_URI", f"s3://{bucket}/{key}")

    kserve_model = SentimentKServeModel("sentiment-classifier")
    with pytest.raises(ValueError, match="SHA-256 integrity mismatch"):
        kserve_model.load()

    # Critical K8s guardrail: pod must stay unready if integrity verification fails
    assert kserve_model.ready is False

