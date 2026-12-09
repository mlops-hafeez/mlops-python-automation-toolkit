# Day 05: Production Repo Architecture & Custom KServe Model Wrapper

## Summary of Work

1. **Repository Standardization (`git mv`):** Migrated Days 01–04 scripts into a unified production MLOps layout (`src/utils/`, `serving/`, `tests/`, `docs/sprint_logs/`) while preserving full Git commit history.

2. **Custom KServe Predictor (`serving/kserve_model.py`):** Subclassed `kserve.Model` (`SentimentKServeModel`) implementing:
   * `load()`: Loads `distilbert-base-uncased-finetuned-sst-2-english` once on startup and sets `self.ready = True`.
   * `preprocess()`: Validates KServe V1/V2 JSON payloads using Pydantic `PredictRequest` schemas.
   * `predict()`: Runs batched HuggingFace inference with `time.perf_counter()` latency tracking.
   * `postprocess()`: Returns standardized KServe `{"predictions": [...]}` output.

## Local Execution
```bash
python -m serving.kserve_model
```

