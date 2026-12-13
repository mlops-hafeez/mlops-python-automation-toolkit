# Day 06: Containerized KServe Predictor & CPU Latency Baseline

Packaged the custom **`SentimentKServeModel`** predictor into a **non-root, CPU-optimized Docker image with baked-in HuggingFace weights, benchmarked live container latency (`p50`, `p95`, `p99`) across 100 mixed requests, and defined a declarative Kubernetes KServe `InferenceService` manifest**.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── .dockerignore                                  # Excludes venv/, .git/, docs/, tests/, and local weights
├── serving/Dockerfile                             # CPU PyTorch + pre-cached DistilBERT + non-root mlops user
├── src/utils/benchmark_kserve.py                  # Warm-up + mixed single/batch-4 KServe latency benchmark
├── docs/benchmarks/day06_kserve_cpu_baseline.json # Recorded CPU baseline metrics (p95: 87.9 ms)
├── infra/kserve_inferenceservice.yaml             # Declarative KServe InferenceService (1–3 replicas)
└── docs/sprint_logs/day06.md                      # Day 06 build, verification, and benchmark guide
```

---

## Production Design Highlights

1. **Baked-In Model Weights (`serving/Dockerfile`):** Pre-downloads `distilbert-base-uncased-finetuned-sst-2-english` into `HF_HOME=/app/.cache/huggingface` during `docker build` so pods start in seconds without runtime HuggingFace downloads or `CrashLoopBackOff` timeouts.
2. **Layer Caching & Non-Root Security:** Installs CPU-only PyTorch and serving dependencies before `COPY src/` and `COPY serving/` so code edits rebuild in seconds, and switches to unprivileged `USER mlops` (`chown -R mlops:mlops /app`) to meet EKS Pod Security Standards.
3. **Warm-Up & Mixed-Batch Latency Baseline (`src/utils/benchmark_kserve.py`):** Runs 5 unmeasured warm-up requests (clearing the `843.34 ms` cold PyTorch CPU initialization spike) followed by 100 sequential requests (`50` single-instance, `50` batch-4) over a reused `requests.Session()`, recording `20.5 req/sec`, `p50: 24.46 ms`, `p95: 87.9 ms`, `p99: 93.44 ms`, and `0.0%` errors.
4. **Declarative KServe Autoscaling Manifest (`infra/kserve_inferenceservice.yaml`):** Configures `InferenceService/sentiment-classifier` in namespace `mlops-serving` with `minReplicas: 1`, `maxReplicas: 3`, `1` CPU / `2Gi` memory limits, and HTTP readiness/liveness probes on `/v1/models/sentiment-classifier:8080`.

---

## How to Run & Test

### 1. Build, Start & Verify Container Readiness
```bash
cd ~/mlops-python-automation-toolkit
source venv/bin/activate

# Build image and start detached container on port 8080
docker build -t sentiment-kserve:v1.0.0 -f serving/Dockerfile .
docker run -d --name kserve-test -p 8080:8080 sentiment-kserve:v1.0.0

# Poll KServe V1 readiness endpoint until HTTP 200
python src/utils/api_health_poller.py \
  --url "http://localhost:8080/v1/models/sentiment-classifier" \
  --retries 15
```

### 2. Smoke-Test Inference & Run CPU Latency Benchmark
```bash
# Send a single KServe V1 prediction request
curl -s -X POST "http://localhost:8080/v1/models/sentiment-classifier:predict" \
  -H "Content-Type: application/json" \
  -d '{"instances": [{"text": "Baked weights started fast!"}]}' \
  | python3 -m json.tool

# Run 5 warm-up + 100 mixed requests and save baseline JSON
python src/utils/benchmark_kserve.py \
  --url "http://localhost:8080/v1/models/sentiment-classifier:predict" \
  --warmup 5 \
  --requests 100 \
  --output docs/benchmarks/day06_kserve_cpu_baseline.json

cat docs/benchmarks/day06_kserve_cpu_baseline.json

# Clean up local test container
docker stop kserve-test && docker rm kserve-test
```

### 3. Validate KServe YAML Syntax Locally
```bash
python3 -c "import yaml; doc = yaml.safe_load(open('infra/kserve_inferenceservice.yaml')); print(doc['kind'], doc['metadata']['name'])"
```

