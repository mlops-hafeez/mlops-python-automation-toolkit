# MLOps Python Automation Toolkit

A hands-on, production-focused repository of Python automation scripts built for real-world **MLOps workflows, model validation, infrastructure health checks, and CI/CD pipelines**.

Unlike exploratory Jupyter notebooks, every script in this toolkit is designed to run headless in Linux/CI environments using **CLI arguments, structured logging, fault-tolerant retries, and standard POSIX exit codes (`0` for success, `1` for failure)**.

---

## Repository Structure

```text
mlops-python-automation-toolkit/
├── day01_basics/
│   ├── parse_inference_logs.py     # Log parsing and inference metrics aggregation
│   ├── validate_model_config.py    # Environment variable & model artifact validator
│   └── api_health_poller.py        # Fault-tolerant API health checker with retries
├── .gitignore                      # Excludes venv/, dummy artifacts, and local outputs
├── requirements.txt                # Pinned Python dependencies
└── README.md                       # Project documentation and usage guide
```

---

## Environment Setup (Linux / WSL2 Ubuntu)

Follow these steps to set up the project locally in a clean virtual environment:

1. **Clone the repository:**
   ```bash
   git clone https://github.com/mlops-hafeez/mlops-python-automation-toolkit.git
   cd mlops-python-automation-toolkit
   ```

2. **Create and activate a Python virtual environment:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```
   *(Your terminal prompt should now start with `(venv)`.)*

3. **Install required dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

---

## Daily Modules & Detailed Usage

### Day 01: Production Python Basics, Validation & Health Checks (`day01_basics/`)

In MLOps pipelines (such as GitHub Actions, Jenkins, or Kubernetes init containers), scripts must fail loudly and predictably when configurations or endpoints are broken. Day 01 covers three core automation utilities:

---

#### 1. `parse_inference_logs.py` — Inference Log Parser
Parses raw model inference logs to extract latency, status codes, and summary metrics into structured JSON output for monitoring and debugging.

---

#### 2. `validate_model_config.py` — Pre-Flight Model & Config Validator
Verifies that required deployment environment variables (`MODEL_NAME`, `S3_BUCKET`) are configured and ensures the model weights file (`model.safetensors`) exists on disk before starting an inference server.

* **Key Concepts:** `logging` (structured timestamps & severity levels instead of `print()`), `os.getenv()`, `pathlib.Path`, `try/except`, and `sys.exit()`.

**How to Run & Test All 3 Scenarios:**

```bash
cd day01_basics
```

* **Scenario A: Missing Environment Variables (Fails with `ValueError`)**
  ```bash
  python validate_model_config.py
  ```
  *Expected Result:* Logs an `ERROR` message and raises a `ValueError` alerting that `MODEL_NAME` and `S3_BUCKET` are missing.

* **Scenario B: Env Vars Set, Missing Model Artifact (Logs `CRITICAL` & Exits with Code `1`)**
  ```bash
  export MODEL_NAME="llama-3-8b"
  export S3_BUCKET="my-mlops-models"
  python validate_model_config.py
  echo "Exit code: \$?"
  ```
  *Expected Result:* Logs `CRITICAL - Model artifact not found...` and outputs `Exit code: 1` (signaling a CI/CD pipeline to halt deployment).

* **Scenario C: Valid Config & Existing Model File (Passes with Exit Code `0`)**
  ```bash
  touch model.safetensors
  python validate_model_config.py
  echo "Exit code: \$?"
  ```
  *Expected Result:* Logs `INFO` confirmations for both config and artifact path, outputting `Exit code: 0`.

---

#### 3. `api_health_poller.py` — API Health Poller with Retry Backoff
Polls a target model-serving or REST endpoint via HTTP `GET` with configurable retry attempts and a 2-second backoff delay. Ideal for waiting until a containerized model service is ready before running integration tests.

* **Key Concepts:** `argparse` CLI flags (`--url`, `--retries`), `requests.get(..., timeout=5)`, `requests.exceptions.RequestException`, `time.sleep()`, and POSIX exit codes.

**CLI Arguments:**

| Flag | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `--url` | `str` | Yes | — | Target HTTP/HTTPS endpoint to poll |
| `--retries` | `int` | No | `3` | Maximum number of polling attempts |

**How to Run & Test All 3 Scenarios:**

* **Scenario A: Healthy Endpoint (HTTP 200 → Immediate Exit `0`)**
  ```bash
  python api_health_poller.py --url "https://httpbin.org" --retries 3
  echo "Exit code: \$?"
  ```
  *Expected Result:* Succeeds on Attempt 1 and outputs `Exit code: 0`.

* **Scenario B: Server Error (HTTP 500 → Retries & Exits with Code `1`)**
  ```bash
  python api_health_poller.py --url "https://httpbin.org" --retries 3
  echo "Exit code: \$?"
  ```
  *Expected Result:* Detects non-200 status, waits 2 seconds between all 3 attempts, prints failure summary, and outputs `Exit code: 1`.

* **Scenario C: Unreachable Host / Connection Refused (Catches Exception → Exits with Code `1`)**
  ```bash
  python api_health_poller.py --url "http://127.0.0.1:9999" --retries 2
  echo "Exit code: \$?"
  ```
  *Expected Result:* Catches `RequestException`, retries after 2 seconds, and exits cleanly with `Exit code: 1`.

---

## Roadmap

- [x] **Day 01:** CLI Tools, Structured Logging, Env/Artifact Validation & HTTP Health Polling

