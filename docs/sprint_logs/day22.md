# Day 22: Custom Prometheus ML Metrics & Kubernetes ServiceMonitor

Instrumented the **FastAPI** sentiment inference service (`serving/app.py`) with a low-cardinality **Prometheus ML metrics registry (`serving/metrics.py`)** exposing request throughput/errors, sub-100ms-tuned latency histograms (`mlops_inference_latency_seconds`), real-time predicted class skew counters (`mlops_prediction_class_total`), and confidence score histograms (`mlops_prediction_confidence`) at **`GET /metrics`**, paired with a Prometheus Operator **`ServiceMonitor`** and local scrape configuration (`monitoring/prometheus/`).

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── serving/
│   ├── metrics.py                      # Low-cardinality Prometheus Counter & Histogram definitions
│   ├── app.py                          # Instrumented /predict, /predict/batch & exposed GET /metrics
│   └── requirements.txt                # Added prometheus-client to serving container dependencies
├── monitoring/prometheus/
│   ├── servicemonitor.yaml             # Prometheus Operator ServiceMonitor scraping mlops-serving
│   └── prometheus.yml                  # Local Docker Prometheus scrape configuration (\$0 cost)
├── tests/
    └── test_prometheus_metrics.py      # Verifies /metrics exposition & custom ML metric labels


Step-by-Step Implementation & Verification Summary

1. Built Low-Cardinality ML Metrics Registry (serving/metrics.py):

	• Installed prometheus-client and defined four ML-specific metrics: mlops_inference_requests_total (Counter), mlops_inference_latency_seconds (Histogram with sub-100ms buckets 0.005s to 2.5s), mlops_prediction_class_total (Counter for real-time class skew tracking), and mlops_prediction_confidence (Histogram for softmax confidence drift).

	• Restricted labels strictly to model_name, model_version, status, and predicted_label (never high-cardinality request_id or raw input text) to protect Prometheus TSDB memory.

2. Instrumented FastAPI Endpoints & Exposed GET /metrics (serving/app.py):
	• Added @app.get("/metrics") returning Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST).
	• Wrapped both /predict and /predict/batch with time.perf_counter() timers and try/except blocks calling record_prediction_metrics(...) so both successful predictions (status="success") and inference errors (status="error") are recorded.

3. Created Kubernetes ServiceMonitor & Local Scrape Config (monitoring/prometheus/):
	• Defined monitoring/prometheus/servicemonitor.yaml (coreos.com) targeting mlops-serving pods (app: sentiment-predictor) at /metrics every 15s.
	• Created monitoring/prometheus/prometheus.yml configured to scrape host.docker.internal:8000 for zero-cost local Docker Prometheus testing.

4. Verified via Unit Tests & Live curl Scrape (27 passed):
	• Added tests/test_prometheus_metrics.py mocking app.state.model_wrapper across single and batch predictions and asserting Prometheus exposition output (27 passed across the full suite).
	• Verified live metrics emission locally by starting uvicorn serving.app:app --port 8000, firing a real POST /predict request (needed to initialize labeled time-series counters/histograms), and confirming mlops_inference_requests_total, mlops_inference_latency_seconds_bucket, mlops_prediction_class_total, and mlops_prediction_confidence_bucket at /metrics.


How to Run & Test

1. Run Full Test Suite (Including Prometheus Metrics Tests)

cd ~/mlops-python-automation-toolkit
source venv/bin/activate

python -m pytest -v

2. Verify Live /metrics Exposition Locally ($0 AWS Cost)

# Terminal 1: Start FastAPI inference server
uvicorn serving.app:app --host 0.0.0.0 --port 8000

# Terminal 2: Fire a prediction to initialize labeled series, then scrape /metrics
curl -s -X POST http://localhost:8000/predict \
  -H "Content-Type: application/json" \
  -d '{"text": "Prometheus metrics are live!"}'

curl -s http://localhost:8000/metrics | grep "^mlops_"


pip freeze | grep -v "^checkov==" | sed 's/+cpu//g' > requirements.txt

