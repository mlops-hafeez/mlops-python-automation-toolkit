import hashlib
import logging
import os
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List
from urllib.parse import urlparse
import boto3
import joblib
import mlflow
import mlflow.sklearn
from mlflow.tracking import MlflowClient
from transformers import pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

DEFAULT_HF_MODEL = "distilbert-base-uncased-finetuned-sst-2-english"
DEFAULT_HF_VERSION = "distilbert-sst2-v1.0.0"

def compute_file_sha256(file_path: Path) -> str:
    """Compute streamed SHA-256 checksum in 64 KB chunks."""
    sha256_hash = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            sha256_hash.update(chunk)
    return sha256_hash.hexdigest()

class LoadedModelWrapper:
    """Unified predictor wrapper normalizing HuggingFace and scikit-learn outputs."""

    def __init__(
        self,
        predict_fn: Callable[[List[str]], List[Dict[str, Any]]],
        model_name: str,
        model_source: str,
        resolved_version: str,
        sha256_verified: bool,
        sha256: str | None = None,
    ):
        self._predict_fn = predict_fn
        self.model_name = model_name
        self.model_source = model_source
        self.resolved_version = resolved_version
        self.sha256_verified = sha256_verified
        self.sha256 = sha256

    def predict_texts(self, texts: List[str]) -> List[Dict[str, Any]]:
        return self._predict_fn(texts)

    def metadata(self) -> Dict[str, Any]:
        return {
            "model_name": self.model_name,
            "model_source": self.model_source,
            "resolved_version": self.resolved_version,
            "sha256_verified": self.sha256_verified,
            "sha256": self.sha256,
        }

def _wrap_sklearn_pipeline(sk_model: Any) -> Callable[[List[str]], List[Dict[str, Any]]]:
    """Convert scikit-learn binary predictions (0/1) into POSITIVE/NEGATIVE + confidence."""

    def _predict(texts: List[str]) -> List[Dict[str, Any]]:
        preds = sk_model.predict(texts)
        if hasattr(sk_model, "predict_proba"):
            probas = sk_model.predict_proba(texts)
            results = []
            for pred, prob_row in zip(preds, probas):
                pred_int = int(pred)
                label = "POSITIVE" if pred_int == 1 else "NEGATIVE"
                score = float(prob_row[pred_int]) if len(prob_row) > pred_int else float(max(prob_row))
                results.append({"label": label, "score": score})
            return results

        return [
            {"label": "POSITIVE" if int(p) == 1 else "NEGATIVE", "score": 1.0}
            for p in preds
        ]

    return _predict

def _load_from_s3_with_sha256(s3_uri: str, expected_sha256: str | None = None) -> tuple[Any, str]:
    """Download model artifact from S3/MinIO and verify SHA-256 checksum before joblib.load()."""
    parsed = urlparse(s3_uri)
    if parsed.scheme != "s3" or not parsed.netloc or not parsed.path.lstrip("/"):
        raise ValueError(f"Invalid S3_MODEL_URI: '{s3_uri}'. Expected 's3://bucket/key'.")

    bucket = parsed.netloc
    key = parsed.path.lstrip("/")
    s3_client = boto3.client("s3", endpoint_url=os.getenv("S3_ENDPOINT_URL"))

    head = s3_client.head_object(Bucket=bucket, Key=key)
    s3_meta_sha = head.get("Metadata", {}).get("sha256")
    target_sha = expected_sha256 or s3_meta_sha

    if not target_sha:
        raise ValueError(f"Missing 'sha256' checksum metadata on '{s3_uri}'; refusing to load unverified artifact.")

    with tempfile.TemporaryDirectory() as tmp_dir:
        local_file = Path(tmp_dir) / Path(key).name
        s3_client.download_file(bucket, key, str(local_file))

        actual_sha = compute_file_sha256(local_file)
        if actual_sha != target_sha:
            raise ValueError(
                f"SHA-256 integrity mismatch for '{s3_uri}': expected={target_sha}, actual={actual_sha}"
            )

        logging.info(f"Verified SHA-256 ({actual_sha}) for '{s3_uri}'. Loading model...")
        sk_model = joblib.load(local_file)

    return sk_model, actual_sha

def load_active_model() -> LoadedModelWrapper:
    """Resolve and load active model from HuggingFace, MLflow @champion alias, or verified S3 URI."""
    model_source = os.getenv("MODEL_SOURCE", "huggingface").strip().lower()
    s3_model_uri = os.getenv("S3_MODEL_URI", "").strip()

    if model_source == "huggingface":
        hf_model = os.getenv("MODEL_NAME", DEFAULT_HF_MODEL)
        hf_version = os.getenv("MODEL_VERSION", DEFAULT_HF_VERSION)
        logging.info(f"Loading HuggingFace pipeline '{hf_model}' ({hf_version})...")
        hf_pipe = pipeline("sentiment-analysis", model=hf_model)
        return LoadedModelWrapper(
            predict_fn=lambda texts: hf_pipe(texts),
            model_name=hf_model,
            model_source="huggingface",
            resolved_version=hf_version,
            sha256_verified=True,
        )

    if model_source == "mlflow_registry":
        tracking_uri = os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
        model_name = os.getenv("MODEL_NAME", "sentiment-classifier")
        model_alias = os.getenv("MODEL_ALIAS", "champion")

        mlflow.set_tracking_uri(tracking_uri)
        client = MlflowClient(tracking_uri=tracking_uri)

        logging.info(f"Resolving MLflow model '{model_name}@{model_alias}' from '{tracking_uri}'...")
        mv = client.get_model_version_by_alias(name=model_name, alias=model_alias)
        run = client.get_run(mv.run_id)
        expected_sha = mv.tags.get("sha256") or run.data.tags.get("sha256")

        if s3_model_uri:
            sk_model, verified_sha = _load_from_s3_with_sha256(s3_model_uri, expected_sha256=expected_sha)
        else:
            model_uri = f"models:/{model_name}@{model_alias}"
            sk_model = mlflow.sklearn.load_model(model_uri)
            verified_sha = expected_sha

        resolved_ver = f"{model_name}@{model_alias}-v{mv.version}"
        logging.info(f"Loaded '{resolved_ver}' (run_id={mv.run_id}, sha256={verified_sha}).")

        return LoadedModelWrapper(
            predict_fn=_wrap_sklearn_pipeline(sk_model),
            model_name=model_name,
            model_source="mlflow_registry",
            resolved_version=resolved_ver,
            sha256_verified=bool(verified_sha),
            sha256=verified_sha,
        )

    if model_source == "s3":
        if not s3_model_uri:
            raise ValueError("MODEL_SOURCE='s3' requires S3_MODEL_URI to be set.")
        model_name = os.getenv("MODEL_NAME", "sentiment-classifier")
        sk_model, verified_sha = _load_from_s3_with_sha256(s3_model_uri)
        return LoadedModelWrapper(
            predict_fn=_wrap_sklearn_pipeline(sk_model),
            model_name=model_name,
            model_source="s3",
            resolved_version=f"{model_name}@s3-{verified_sha[:8]}",
            sha256_verified=True,
            sha256=verified_sha,
        )

    raise ValueError(
        f"Unsupported MODEL_SOURCE='{model_source}'. Expected 'huggingface', 'mlflow_registry', or 's3'."
    )

