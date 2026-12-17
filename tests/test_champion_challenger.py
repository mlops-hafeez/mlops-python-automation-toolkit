import json
from pathlib import Path
import time
import mlflow
import mlflow.sklearn
from mlflow.tracking import MlflowClient
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from pipelines.compare_models import compare_and_promote
from src.utils.rollback_model import rollback_model_alias

class SlowPipeline(Pipeline):
    """Scikit-learn Pipeline subclass adding a deterministic 15ms latency penalty."""

    def predict(self, X, **params):
        time.sleep(0.015)
        return super().predict(X, **params)

def _register_candidate(
    tracking_uri: str,
    model_name: str,
    alias: str,
    train_df: pd.DataFrame,
    c_param: float = 2.0,
    slow: bool = False,
) -> str:
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment("test-champion-challenger")

    steps = [
        ("tfidf", TfidfVectorizer(max_features=2000, ngram_range=(1, 2))),
        ("clf", LogisticRegression(C=c_param, max_iter=500, random_state=42)),
    ]
    model = SlowPipeline(steps) if slow else Pipeline(steps)
    model.fit(train_df["text"], train_df["label"])

    with mlflow.start_run():
        info = mlflow.sklearn.log_model(sk_model=model, artifact_path="model", serialization_format=mlflow.sklearn.SERIALIZATION_FORMAT_CLOUDPICKLE,)
        mv = mlflow.register_model(model_uri=info.model_uri, name=model_name)

    client = MlflowClient(tracking_uri=tracking_uri)
    client.set_registered_model_alias(name=model_name, alias=alias, version=mv.version)
    return str(mv.version)

def test_challenger_promoted_and_instant_rollback(tmp_path: Path):
    tracking_uri = f"sqlite:///{tmp_path}/mlflow.db"
    model_name = "sentiment-classifier"
    train_df = pd.read_csv("data/sample/sentiment_train.csv")
    golden_csv = Path("data/sample/sentiment_eval.csv")
    report_path = tmp_path / "report.json"

    # Register v1 on a small subset so v2 trained on full data improves F1
    v1 = _register_candidate(tracking_uri, model_name, "champion", train_df.head(16), c_param=0.5)
    v2 = _register_candidate(tracking_uri, model_name, "challenger", train_df, c_param=2.0)

    promoted = compare_and_promote(
        model_name=model_name,
        golden_csv=golden_csv,
        report_path=report_path,
        latency_multiplier=5.0,
        tracking_uri=tracking_uri,
    )
    assert promoted is True

    client = MlflowClient(tracking_uri=tracking_uri)
    assert str(client.get_model_version_by_alias(model_name, "champion").version) == v2
    assert str(client.get_model_version_by_alias(model_name, "previous-champion").version) == v1

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["decision"] == "PROMOTED"
    assert 0.0 <= report["prediction_agreement_pct"] <= 100.0

    # Test dry-run rollback does NOT mutate aliases
    audit_path = tmp_path / "rollback_audit.jsonl"
    rollback_model_alias(
        model_name=model_name,
        target_alias="previous-champion",
        reason="Dry run check",
        dry_run=True,
        tracking_uri=tracking_uri,
        audit_log_path=audit_path,
    )
    assert str(client.get_model_version_by_alias(model_name, "champion").version) == v2
    assert not audit_path.exists()

    # Execute live instant rollback -> restores v1 to @champion
    rollback_model_alias(
        model_name=model_name,
        target_alias="previous-champion",
        reason="p99 spike in production",
        dry_run=False,
        tracking_uri=tracking_uri,
        audit_log_path=audit_path,
    )
    assert str(client.get_model_version_by_alias(model_name, "champion").version) == v1
    assert audit_path.is_file()

def test_challenger_rejected_on_p95_latency_regression(tmp_path: Path):
    tracking_uri = f"sqlite:///{tmp_path}/mlflow.db"
    model_name = "sentiment-classifier"
    train_df = pd.read_csv("data/sample/sentiment_train.csv")
    golden_csv = Path("data/sample/sentiment_eval.csv")
    report_path = tmp_path / "latency_reject_report.json"

    v1 = _register_candidate(tracking_uri, model_name, "champion", train_df, c_param=2.0, slow=False)
    v2 = _register_candidate(tracking_uri, model_name, "challenger", train_df, c_param=2.0, slow=True)

    promoted = compare_and_promote(
        model_name=model_name,
        golden_csv=golden_csv,
        report_path=report_path,
        tracking_uri=tracking_uri,
    )
    assert promoted is False

    client = MlflowClient(tracking_uri=tracking_uri)
    # @champion must remain v1; v2 must NOT overwrite it
    assert str(client.get_model_version_by_alias(model_name, "champion").version) == v1
    assert str(client.get_model_version_by_alias(model_name, "challenger").version) == v2

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["decision"] == "REJECTED"
    assert report["thresholds"]["f1_passed"] is True
    assert report["thresholds"]["latency_passed"] is False

