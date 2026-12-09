# Day 04: Production FastAPI + HuggingFace Inference Service

A production-ready **FastAPI** model serving wrapper around HuggingFace's **`distilbert-base-uncased-finetuned-sst-2-english`** sentiment classification pipeline, built with **Pydantic v2 contracts, `@asynccontextmanager` lifespan model caching, Kubernetes health probes, and automated `TestClient` tests**.

---

## Folder Contents

```text
day04_fastapi_hf/
├── schemas.py              # Pydantic v2 request/response contracts & validators
├── app.py                  # FastAPI app with lifespan model loading & K8s probes
├── test_inference_api.py   # Automated pytest suite using FastAPI TestClient
└── README.md               # Day 04 architecture, endpoints, and testing guide
```

---

## Production Design Highlights

1. **Startup Model Loading (`@asynccontextmanager` Lifespan):** Loads the HuggingFace `pipeline()` once into `app.state.classifier` at startup and releases it cleanly on shutdown—eliminating per-request model reload overhead.
2. **Kubernetes Liveness & Readiness Probes:**
   * `GET /health`: Liveness probe confirming the Uvicorn worker process is responsive (`HTTP 200`).
   * `GET /ready`: Readiness probe verifying model weights are loaded in memory before Kubernetes routes traffic (`HTTP 200` when ready, `HTTP 503` otherwise).
3. **Strict Input Validation (`schemas.py`):** Rejects empty strings, whitespace-only payloads, texts >512 characters, and batches >32 items with `HTTP 422 Unprocessable Entity`.
4. **Privacy-Safe Structured Telemetry:** Logs `request_id`, `text_length`, predicted `label`, and `latency_ms` (`time.perf_counter()`) without ever logging raw user input/PII.

---

## How to Run & Test

### 1. Run Automated Pytest Suite
```bash
cd ~/mlops-python-automation-toolkit/day04_fastapi_hf
pytest -v test_inference_api.py
```

### 2. Start the Live Uvicorn Inference Server
```bash
uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```
* **Interactive Swagger UI:** Open `http://localhost:8000/docs` in your browser to test `/health`, `/ready`, `/predict`, and `/predict/batch`.

### 3. Sample `curl` Request
```bash
curl -X POST "http://localhost:8000/predict" \
  -H "Content-Type: application/json" \
  -d '{"text": "Kubernetes autoscaling handled the traffic spike effortlessly!", "request_id": "req-101"}'
```

