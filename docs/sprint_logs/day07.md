# Day 07: Serving Hardening, Edge-Case Tests & Week 1 Closeout

Hardened the **KServe** model-serving layer with **in-memory stubbed unit tests, an empirical CPU batch-size throughput vs. tail-latency benchmark (`1` vs. `8` vs. `16`), pinned container dependencies, and a Week 1 Git milestone tag (`week1-serving-complete`)**.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── tests/test_kserve_model.py                  # Fast in-memory unit tests for SentimentKServeModel
├── src/utils/benchmark_batch_tradeoff.py       # Batch-size sweep script (batch 1, 8, and 16)
├── docs/benchmarks/day07_batch_tradeoff.json   # Recorded throughput (texts/sec) & p50/p95 latencies
├── serving/requirements.txt                    # Exact pinned dependencies for the serving container
├── serving/Dockerfile                          # Hardened non-root CPU Dockerfile using requirements.txt
├── serving/README.md                           # Workload batch-sizing guidance (interactive vs. async)
└── docs/sprint_logs/day07.md                   # Day 07 architecture, benchmarks, and verification guide
```

---

## Production Design Highlights

1. **Fast, Deterministic CI Unit Tests (`tests/test_kserve_model.py`):** Injects a stub callable into `model.classifier` so `preprocess()`, `predict()`, and `postprocess()` run in milliseconds without downloading ~268 MB HuggingFace weights in CI. Validates whitespace trimming, rejects empty/whitespace/`>512`-character payloads with `InvalidInput`, checks non-negative `latency_ms` attachment, and verifies 4-decimal score rounding (`0.9912`).
2. **Throughput vs. Tail-Latency Trade-off (`src/utils/benchmark_batch_tradeoff.py`):** Sweeps batch sizes `1`, `8`, and `16` (64 scored texts per run after 3 warm-up requests) against `sentiment-kserve:v1.0.0`, demonstrating how larger batches increase `texts/sec` via vectorized CPU execution while raising per-request `p95` tail latency.
3. **Workload-Driven Batch Sizing (`serving/README.md`):** Documents capping `max_batch_size` at `1`–`4` for interactive real-time APIs (protecting caller `p95` SLAs) versus `8`–`16` for asynchronous batch scoring pipelines (maximizing CPU efficiency).
4. **Lean, Reproducible Container Builds (`serving/requirements.txt` & `serving/Dockerfile`):** Pins exact `==` versions for `torch`, `kserve`, `fastapi`, `uvicorn`, `pydantic`, and `transformers` while excluding dev/cloud packages (`boto3`, `moto`, `pytest`) to minimize attack surface and prevent dependency drift.

---

## How to Run & Test

### 1. Run Full Regression Suite (Unit + API Tests)
```bash
cd ~/mlops-python-automation-toolkit
source venv/bin/activate
python -m pytest -v
```

### 2. Run the CPU Batch-Size Trade-off Benchmark
```bash
# Start the containerized KServe predictor
docker run -d --name kserve-bench -p 8080:8080 sentiment-kserve:v1.0.0

# Wait until KServe readiness probe returns HTTP 200
python src/utils/api_health_poller.py \
  --url "http://localhost:8080/v1/models/sentiment-classifier" \
  --retries 15

# Sweep batch sizes 1, 8, and 16 and save results
python src/utils/benchmark_batch_tradeoff.py
cat docs/benchmarks/day07_batch_tradeoff.json

# Clean up test container
docker stop kserve-bench && docker rm kserve-bench
```

### 3. Rebuild & Verify Pinned Serving Container
```bash
docker build -t sentiment-kserve:v1.0.0 -f serving/Dockerfile .
docker run --rm --entrypoint python sentiment-kserve:v1.0.0 -c "import torch; print(torch.__version__)"
```

