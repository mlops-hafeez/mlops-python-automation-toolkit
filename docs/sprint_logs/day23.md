# Production ML Observability Stack (`monitoring/`)

End-to-end **Prometheus + Grafana** observability-as-code for the sentiment inference service (`serving/app.py`)—covering low-cardinality custom ML metrics, declarative Kubernetes **`PrometheusRule`** SLA and silent-drift alerts, zero-click **Grafana Dashboard-as-Code** provisioning, and a self-contained **Docker Compose** stack for local verification at **\$0 cloud cost**.

---

## Observability Architecture

```text
  FastAPI Inference Service (serving/app.py :8080/metrics)
    ├── mlops_inference_requests_total       (Counter: throughput & HTTP status)
    ├── mlops_inference_latency_seconds      (Histogram: sub-100ms buckets for p95/p99)
    ├── mlops_prediction_class_total         (Counter: POSITIVE vs NEGATIVE class skew)
    └── mlops_prediction_confidence          (Histogram: softmax confidence drift)
                     │
                     ▼  Scrapes every 15s (EKS ServiceMonitor) / 5s (Local Compose)
           Prometheus Server (:9090)
             ├── Evaluates 4 ML Alert Rules (alert_rules.yaml)
             └── Serves PromQL queries to Grafana (:3000)
                     │
                     ▼  Auto-provisioned via YAML + JSON (Zero UI clicks)
           Grafana Dashboard (:3000)
             └── 5 Live ML Panels (Throughput, p50/p95/p99 Latency, Class Skew, Confidence, Error Burn)


Folder Structure:

    mlops-python-automation-toolkit/
        ├── monitoring/
            ├── prometheus/
            │   ├── alert_rules.yaml                # Kubernetes PrometheusRule (2 SLA alerts + 2 silent-drift alerts)
            │   └── prometheus.yml                  # Local Docker Compose scrape & rule evaluation configuration
            ├── grafana/
            │   ├── provisioning/
            │   │   ├── datasources/prometheus.yaml # Auto-wires Prometheus (uid: prometheus-mlops) as default source
            │   │   └── dashboards/dashboard.yaml   # Auto-loads JSON dashboards from /var/lib/grafana/dashboards
            │   └── dashboards/
            │       └── mlops_serving_dashboard.json # 5-panel MLOps Serving & Drift Observability dashboard
            ├── docker-compose.observability.yml    # Local FastAPI + Prometheus + Grafana stack ($0 AWS cost)
            └── README.md                           # Observability architecture, PromQL alerts & local runbook


Alert Rules & Runbook Reference (prometheus/alert_rules.yaml)

+----+---------------------------+----------+----------------------------+-----------------------------------------------------------------------------------+
| No | Alert Name                | Severity | Threshold & Window         | What It Catches & Action                                                                                                         |
+----+---------------------------+----------+----------------------------+-----------------------------------------------------------------------------------+
| 1  | HighInferenceP95Latency    | CRITICAL | p95 > 0.25s for 3m          | Inference SLA breach under load. Check pod CPU/GPU throttling, HPA replica scaling, or batch size saturation.                    |
+----+---------------------------+----------+----------------------------+-----------------------------------------------------------------------------------+
| 2  | HighInferenceErrorRate     | CRITICAL | error_ratio > 2% for 2m     | Runtime exceptions or HTTP 5xx spikes. Inspect pod logs and verify @champion registry artifact integrity; trigger rollback_model.py if regression is confirmed. |
+----+---------------------------+----------+----------------------------+-----------------------------------------------------------------------------------+
| 3  | SilentPredictionClassSkew | WARNING  | POSITIVE share > 90% or     | Silent model failure—catches a collapsed classifier predicting a single class despite returning HTTP 200. Run Evidently drift |
|    |                           |          | < 10% for 10m               | analysis (monitoring/drift_detector.py).                                                                                         |
+----+---------------------------+----------+----------------------------+-----------------------------------------------------------------------------------+
| 4  | LowModelConfidenceDrift    | WARNING  | p50 confidence < 0.75 for   | Out-of-distribution (OOD) or covariate input shift before ground-truth labels arrive. Feeds directly into the Day 14 closed-loop |
|    |                           |          | 10m                        | retraining pipeline (pipelines/run_ct_loop.py).                                                                                 |
+----+---------------------------+----------+----------------------------+---------------------------------------------------------------------------------+



Step-by-Step Local Verification ($0 AWS Cost)

1. Validate PrometheusRule PromQL Syntax with promtool

Extract spec from the Kubernetes PrometheusRule manifest and validate all 4 rules using the official promtool binary inside Docker:

cd ~/mlops-python-automation-toolkit

python3 -c '
import yaml
doc = yaml.safe_load(open("monitoring/prometheus/alert_rules.yaml"))
yaml.safe_dump(doc["spec"], open("/tmp/prom_rules.yml", "w"), sort_keys=False)
'

docker run --rm --entrypoint promtool \
  -v /tmp/prom_rules.yml:/tmp/prom_rules.yml \
  prom/prometheus:latest check rules /tmp/prom_rules.yml

Expected output: SUCCESS: 4 rules found.

2. Spin Up FastAPI + Prometheus + Grafana via Docker Compose

docker compose -f monitoring/docker-compose.observability.yml up -d

3. Wait for Model Readiness & Fire 30 Sample Predictions

# Poll /ready until DistilBERT weights finish loading

python3 -c '
import time, urllib.request
for _ in range(20):
    try:
        if urllib.request.urlopen("http://localhost:8080/ready", timeout=2).status == 200:
            print("FastAPI /ready is UP!")
            break
    except Exception:
        time.sleep(2)
'

# Send 30 sample requests (20 POSITIVE, 10 NEGATIVE) to populate all 5 Grafana panels

python3 -c '
import json, urllib.request
texts = [
    "This MLOps observability stack works smoothly!",
    "The latency and throughput are awesome.",
] * 10 + [
    "The service failed with terrible latency spikes.",
] * 10

for t in texts:
    req = urllib.request.Request(
        "http://localhost:8080/predict",
        data=json.dumps({"text": t}).encode(),
        headers={"Content-Type": "application/json"},
    )
    urllib.request.urlopen(req, timeout=10).read()
print("Sent 30 inference requests successfully!")
'

4. Inspect Live Targets, Alerts & Grafana Dashboards

• Prometheus Targets (http://localhost:9090/targets): Confirm sentiment-predictor-fastapi shows state UP.
• Prometheus Alert Rules (http://localhost:9090/alerts): Confirm all 4 rules (HighInferenceP95Latency, HighInferenceErrorRate, SilentPredictionClassSkew, LowModelConfidenceDrift) are loaded and evaluating.
• Grafana Dashboards (http://localhost:3000): Log in with "admin / admin" $\rightarrow$ Dashboards $\rightarrow$ MLOps Production $\rightarrow$ MLOps Sentiment Serving & Drift Observability to inspect all 5 real-time panels.

5. Tear Down the Local Stack

docker compose -f monitoring/docker-compose.observability.yml down
