# Day 05: Production Repo Architecture & Custom KServe Model Wrapper

Reorganized Days 01–04 scripts into a **unified, production-grade MLOps repository layout (`src/utils/`, `serving/`, `tests/`, `docs/sprint_logs/`)** using `git mv` to preserve full commit history, and implemented a custom **KServe `Model` predictor (`SentimentKServeModel`)** following KServe's standard `load()` → `preprocess()` → `predict()` → `postprocess()` execution lifecycle.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── src/utils/                  # Cloud automation, S3 artifact management & SageMaker ops (Days 01–03)
├── serving/
│   ├── __init__.py             # Serving package initializer
│   ├── app.py                  # FastAPI wrapper with lifespan caching & K8s probes (Day 04)
│   ├── schemas.py              # Shared Pydantic v2 input/output contracts & validators
│   └── kserve_model.py         # Custom KServe Model predictor (preprocess -> predict -> postprocess)
├── tests/
│   ├── test_inference_api.py   # Automated pytest suite for FastAPI endpoints
│   ├── test_lifecycle.sh       # End-to-end S3 checkpoint lifecycle test
│   └── fixtures/               # Sample JSON payloads & drift violation reports
└── docs/sprint_logs/
    └── day05.md                # Day 05 repository layout & KServe predictor guide
```

---

## Production Design Highlights

1. **History-Preserving Repository Standardization (`git mv`):** Migrated scattered daily folders into modular `src/utils/`, `serving/`, `tests/`, and `docs/sprint_logs/` packages while keeping 100% of Git blame and commit history intact.
2. **Standard KServe Execution Pipeline (`serving/kserve_model.py`):** Subclasses `kserve.Model` (`SentimentKServeModel`) to decouple model lifecycle management from HTTP server routing:
   * `load()`: Loads `distilbert-base-uncased-finetuned-sst-2-english` once on startup and sets `self.ready = True` so KServe readiness probes pass.
   * `preprocess()`: Parses KServe V1 (`instances`) and V2 (`inputs`) JSON payloads, reusing `PredictRequest` from `serving/schemas.py` to reject malformed or whitespace-only inputs with `kserve.errors.InvalidInput`.
   * `predict()`: Executes batched HuggingFace inference and records per-batch latency with `time.perf_counter()`.
   * `postprocess()`: Formats predictions into KServe's standard `{"predictions": [...]}` envelope with 4-decimal score rounding and `model_version` metadata.
3. **Shared Validation Contracts (`serving/schemas.py`):** Reuses identical Pydantic v2 validation logic across both standalone FastAPI (`serving/app.py`) and KServe (`serving/kserve_model.py`) runtimes, preventing validation drift between local dev and Kubernetes serving.

---

## How to Run & Test

### 1. Verify Reorganized Package Imports with `pytest`
```bash
cd ~/mlops-python-automation-toolkit
source venv/bin/activate
python -m pytest -v
```

### 2. Start the Local KServe Model Server (Port `8080`)
```bash
python -m serving.kserve_model
```

### 3. Test KServe V1 Readiness & `:predict` Endpoints
In a second terminal tab:
```bash
# Check KServe V1 model readiness
curl -s "http://localhost:8080/v1/models/sentiment-classifier" | python3 -m json.tool

# Send a KServe V1 batch prediction request
curl -s -X POST "http://localhost:8080/v1/models/sentiment-classifier:predict" \
  -H "Content-Type: application/json" \
  -d '{"instances": [{"text": "KServe custom predictor works smoothly!"}, {"text": "Pod crashed due to OOM."}]}' \
  | python3 -m json.tool
```

