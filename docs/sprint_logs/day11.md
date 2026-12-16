# Day 11: Dynamic MLflow `@champion` Model Loader & SHA-256 Checksum Guardrail

Closed the Continuous Training (CT) to Continuous Deployment (CD) loop by upgrading the `/serving` layer (`serving/model_loader.py`, `serving/kserve_model.py`, and `serving/app.py`) to dynamically resolve and load models from **HuggingFace**, the **MLflow Model Registry (`@champion` alias)**, or **S3/MinIO**—enforcing streamed **SHA-256 checksum verification** before marking Kubernetes readiness probes healthy.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── serving/
│   ├── model_loader.py             # Unified loader supporting HuggingFace, MLflow @champion & S3 SHA-256 checks
│   ├── kserve_model.py             # Upgraded KServe predictor using load_active_model() & metadata route
│   └── app.py                      # Upgraded FastAPI app with dynamic model_version & /model-info endpoint
├── tests/
│   ├── test_kserve_model.py        # Updated stub wrapper to align with LoadedModelWrapper interface
│   └── test_model_loader.py        # Unit tests for @champion alias resolution & SHA-256 mismatch blocking

```

---

## Production Design Highlights

1. **Unified Multi-Source Model Loader (`serving/model_loader.py`):** Driven by `MODEL_SOURCE` (`huggingface`, `mlflow_registry`, or `s3`), `LoadedModelWrapper` normalizes HuggingFace pipelines and scikit-learn `Pipeline` outputs behind a single `.predict_texts()` contract returning `[{"label": ..., "score": ...}]`.
2. **MLflow `@champion` Alias Resolution:** Queries `MlflowClient().get_model_version_by_alias(model_name, "champion")` to dynamically fetch the active promoted version, `run_id`, and expected `sha256` tag, tagging every `/predict` response with `sentiment-classifier@champion-v<N>`.
3. **Cryptographic Integrity Guardrail (`_load_from_s3_with_sha256`):** Downloads artifacts to a temporary directory and verifies their streamed SHA-256 digest against S3 object metadata / MLflow tags *before* calling `joblib.load()`. Any checksum mismatch raises `ValueError` and keeps `self.ready = False`, preventing corrupted or tampered pods from passing Kubernetes readiness probes.
4. **Live Rollout Introspection Endpoints:** Added `GET /v1/models/sentiment-classifier/metadata` (and `GET /model-info` in FastAPI) exposing `model_name`, `model_source`, `resolved_version`, and `sha256_verified` so operators and CI smoke tests can confirm rollouts picked up the latest `@champion` version.

---

## How to Run & Test

### 1. Run Full Regression & Registry Loader Test Suite (16 Tests)
```bash
cd ~/mlops-python-automation-toolkit
source venv/bin/activate

python -m pytest -v
```

### 2. Run KServe Locally with MLflow `@champion` Backend
```bash
export MODEL_SOURCE="mlflow_registry"
export MLFLOW_TRACKING_URI="sqlite:///mlflow.db"
export MODEL_NAME="sentiment-classifier"
export MODEL_ALIAS="champion"

python -m serving.kserve_model
```
* **Verify active model metadata:**
  ```bash
  curl -s "http://localhost:8080/v1/models/sentiment-classifier/metadata" | python3 -m json.tool
  ```
