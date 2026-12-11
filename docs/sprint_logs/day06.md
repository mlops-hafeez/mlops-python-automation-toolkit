# Day 06: Containerized KServe Predictor & CPU Latency Baseline

## Summary of Work

1. **Docker Packaging (`.dockerignore`, `serving/Dockerfile`):** Built `sentiment-kserve:v1.0.0` on `python:3.11-slim` with baked-in `distilbert-base-uncased-finetuned-sst-2-english` weights implementing:
   * `.dockerignore`: Excludes `venv/`, `.git/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `docs/`, `tests/`, `*.safetensors`, and `*.pt` from the build context.
   * `HF_HOME=/app/.cache/huggingface`: Stores pre-cached weights under `/app` instead of `/root/.cache` so `USER mlops` avoids runtime downloads.
   * CPU-only PyTorch (`https://pytorch.org`): Skips CUDA wheels to keep image size and pull time down.
   * Layer ordering: Installs PyTorch, installs `kserve`/`fastapi`/`uvicorn`/`pydantic`/`transformers`, and caches weights before `COPY src/` and `COPY serving/` so code edits reuse cached layers.
   * Non-root runtime: Runs `useradd -m mlops && chown -R mlops:mlops /app` and `USER mlops`, exposing port `8080` with `ENTRYPOINT ["python", "-m", "serving.kserve_model"]`.

2. **Container Verification & Benchmark (`src/utils/benchmark_kserve.py`):** Validated `kserve-test` and saved results to `docs/benchmarks/day06_kserve_cpu_baseline.json` implementing:
   * Readiness check: Polled `GET /v1/models/sentiment-classifier` via `src/utils/api_health_poller.py` and got `HTTP 200` on attempt `1/15`.
   * Cold vs. warm behavior: First `:predict` call took `843.34 ms` (`POSITIVE`, `0.9856`) from one-time PyTorch CPU init; 5 warm-up requests cleared that before timing.
   * Mixed load over `requests.Session()`: Sent 100 sequential requests (`50` single-instance, `50` batch-4) in `4.88 s` at `20.5 req/sec` (`~51.25 texts/sec`) and `0.0%` error rate.
   * Percentiles: `mean` `48.78 ms`, `p50` `24.46 ms` (single-item half), `p95` `87.9 ms`, and `p99` `93.44 ms` (batch-4 half; `5.54 ms` tail spread).
   * Sizing caveat: Local Docker exposed multiple host cores, so expect higher latency once pinned to `1` vCPU.

3. **KServe Manifest (`infra/kserve_inferenceservice.yaml`):** Defined `InferenceService/sentiment-classifier` (`serving.kserve.io/v1beta1`) in namespace `mlops-serving` implementing:
   * Autoscaling: Sets `minReplicas: 1` and `maxReplicas: 3`.
   * Compute bounds: Requests and limits `cpu: "1"` and `memory: "2Gi"` on container `kserve-container` (`sentiment-kserve:v1.0.0`).
   * Health probes: Configures readiness (`initialDelaySeconds: 5`, `periodSeconds: 10`) and liveness (`initialDelaySeconds: 15`, `periodSeconds: 20`) on `GET /v1/models/sentiment-classifier:8080`.
   * EKS readiness: Swap `sentiment-kserve:v1.0.0` for an ECR URI, create `mlops-serving`, install KServe CRDs, and re-test under `--cpus="1" --memory="2g"` with concurrent load.

## Local Execution
```bash
docker run -d --name kserve-test -p 8080:8080 sentiment-kserve:v1.0.0
```

