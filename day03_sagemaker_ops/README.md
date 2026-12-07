# Day 03: AWS SageMaker Training, Benchmarking & Drift Gates

Production Python automation scripts for **AWS SageMaker** lifecycle operations: polling training jobs, benchmarking inference endpoint tail latencies (`p50`, `p95`, `p99`), and enforcing CI/CD deployment gates on Model Monitor drift violations.

Includes built-in **`moto`** (`--mock`) support for zero-cost local execution and verification.

---

## Folder Contents

```text
day03_sagemaker_ops/
├── poll_training_job.py          # Polls DescribeTrainingJob until terminal status
├── invoke_endpoint_benchmark.py  # Measures p50, p95, and p99 endpoint inference latencies
├── check_model_drift_alerts.py   # Dispatches drift alert webhooks & blocks CI/CD on violations
├── constraint_violations.json    # Sample SageMaker Model Monitor violations report
├── sample_payload.json           # Sample JSON inference request payload
└── README.md                     # Day 03 usage and testing guide
```

---

## Scripts & Usage

### 1. `poll_training_job.py`
Polls `sagemaker.describe_training_job()` at fixed intervals, logging `TrainingJobStatus` and `SecondaryStatus`. Exits `0` with the S3 model artifact URI on `Completed`, or `1` with `FailureReason` on `Failed`/`Stopped`.

```bash
# Local mock run (Success -> Exit 0)
python poll_training_job.py --job-name llama3-finetune-run-01 --poll-interval 2 --mock

# Local mock run (Failure -> Exit 1)
python poll_training_job.py --job-name llama3-finetune-run-02 --poll-interval 2 --mock --mock-fail
```

### 2. `invoke_endpoint_benchmark.py`
Benchmarks `sagemaker-runtime.invoke_endpoint()` across `N` sequential requests using `time.perf_counter()` and reports Mean, `p50`, `p95`, and `p99` latencies in milliseconds.

```bash
python invoke_endpoint_benchmark.py \
  --endpoint-name prod-llm-endpoint \
  --payload-file sample_payload.json \
  --requests 25 \
  --mock
```

### 3. `check_model_drift_alerts.py`
Parses SageMaker Model Monitor `constraint_violations.json`. If drift or completeness violations exist, formats a structured JSON alert, `POST`s it to a webhook endpoint, and exits with `sys.exit(1)` to halt automated deployment pipelines.

```bash
python check_model_drift_alerts.py \
  --report-file constraint_violations.json \
  --webhook-url https://httpbin.org
```

