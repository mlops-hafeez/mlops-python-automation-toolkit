# Day 02: S3 Model Registry & Artifact Automation

Production-grade Python automation scripts built with **`boto3`** to manage the full lifecycle of machine learning artifacts in S3-compatible object storage: **versioned model uploads with SHA-256 integrity checks, incremental dataset syncing, and automated checkpoint retention cleanup**.

All scripts support both **AWS S3** and local **MinIO** via the `S3_ENDPOINT_URL` environment variable, enabling zero-cost local development and seamless cloud deployment.

---

## Folder Contents

```text
day02_s3_artifacts/
├── upload_model_artifact.py      # Uploads versioned model weights with SHA-256 metadata
├── sync_training_data.py         # Incrementally syncs local datasets via Paginator & MD5 ETags
├── cleanup_old_checkpoints.py    # Retains latest N checkpoints & batch-deletes older ones
├── test_lifecycle.sh             # End-to-end automated integration test script
└── README.md                     # Day 02 setup, architecture, and testing guide
```

---

## Local S3 Setup (Zero-Cost Testing with MinIO)

To test real network calls and S3 error handling locally without AWS charges, run a local S3 server using Chainguard's public MinIO container image:

1. **Start MinIO in Docker:**
   ```bash
   docker run -p 9000:9000 -p 9001:9001 \
     -e "MINIO_ROOT_USER=minioadmin" \
     -e "MINIO_ROOT_PASSWORD=minioadmin" \
     cgr.dev/chainguard/minio:latest server /tmp/data --console-address ":9001"
   ```

2. **Create the Test Bucket:**
   * Open **`http://localhost:9001`** in your browser and log in with `minioadmin` / `minioadmin`.
   * Navigate to **Buckets → Create Bucket** and create a bucket named **`mlops-registry`**.

3. **Export S3 Credentials in Your Working Terminal:**
   ```bash
   cd ~/mlops-python-automation-toolkit/day02_s3_artifacts
   source ../venv/bin/activate

   export AWS_ACCESS_KEY_ID="minioadmin"
   export AWS_SECRET_ACCESS_KEY="minioadmin"
   export S3_ENDPOINT_URL="http://localhost:9000"
   ```
   *(Note: When deploying to AWS in production, simply leave `S3_ENDPOINT_URL` unset and `boto3` will connect directly to AWS S3 using IAM roles.)*

---

## Scripts & Detailed Usage

### 1. `upload_model_artifact.py` — Versioned Model Uploader & Checksum Verifier
Computes a streaming **SHA-256 checksum** (in 64 KB chunks to protect memory on multi-gigabyte models) and uploads model weights to a structured S3 path (`models/<model-name>/<version>/<filename>`) with the hash stored in S3 object `Metadata`.

* **Key Concepts:** `hashlib.sha256`, `boto3.client("s3").upload_file()`, S3 custom `Metadata`, `ClientError` & `S3UploadFailedError` handling, and POSIX exit codes.

**CLI Arguments:**

| Flag | Required | Description |
| :--- | :---: | :--- |
| `--file` | Yes | Local path to the model artifact (e.g., `model.safetensors`) |
| `--bucket` | Yes | Target S3 bucket name |
| `--model-name` | Yes | Logical model name (e.g., `llama-3`) |
| `--version` | Yes | Semantic version tag (e.g., `v1.0.0`) |

**How to Test:**
```bash
echo "dummy-model-weights-data" > model.safetensors

# 1. Valid upload (Logs SHA-256 and uploads to s3://mlops-registry/models/llama-3/v1.0.0/model.safetensors)
python upload_model_artifact.py \
  --file model.safetensors \
  --bucket mlops-registry \
  --model-name llama-3 \
  --version v1.0.0

# 2. Failure handling test (Logs CRITICAL on NoSuchBucket and exits with code 1)
python upload_model_artifact.py \
  --file model.safetensors \
  --bucket non-existent-bucket-999 \
  --model-name llama-3 \
  --version v1.0.0
echo "Exit code: \$?"
```

---

### 2. `sync_training_data.py` — Incremental Dataset Sync
Synchronizes a local dataset directory to an S3 prefix while avoiding redundant network transfers. It indexes existing S3 objects via a **`list_objects_v2` Paginator** (handling >1,000 objects safely) and compares file size and MD5 ETag hashes before uploading.

* **Key Concepts:** `s3.get_paginator("list_objects_v2")`, MD5 ETag verification, incremental uploads, and transfer telemetry (`Uploaded` vs. `Skipped`).

**CLI Arguments:**

| Flag | Required | Description |
| :--- | :---: | :--- |
| `--local-dir` | Yes | Local directory containing training/validation files |
| `--bucket` | Yes | Target S3 bucket name |
| `--prefix` | Yes | Destination S3 key prefix (e.g., `datasets/v1`) |

**How to Test:**
```bash
mkdir -p sample_data
echo "id,feature1,label" > sample_data/train.csv
echo "id,feature1,label" > sample_data/val.csv

# 1. Initial sync -> Uploads both files (Uploaded: 2 | Skipped: 0)
python sync_training_data.py --local-dir sample_data --bucket mlops-registry --prefix datasets/v1

# 2. Immediate re-run -> Skips unchanged files (Uploaded: 0 | Skipped: 2)
python sync_training_data.py --local-dir sample_data --bucket mlops-registry --prefix datasets/v1

# 3. Modify 1 file and re-sync -> Uploads only modified file (Uploaded: 1 | Skipped: 1)
echo "1,0.95,1" >> sample_data/train.csv
python sync_training_data.py --local-dir sample_data --bucket mlops-registry --prefix datasets/v1
```

---

### 3. `cleanup_old_checkpoints.py` — Automated Checkpoint Retention Cleaner
Prevents runaway S3 storage costs during long training runs by listing all checkpoints under a prefix, sorting them descending by `LastModified`, keeping the latest `N` checkpoints, and batch-deleting older artifacts via `delete_objects`.

* **Key Concepts:** `LastModified` timestamp sorting, `--dry-run` safety preview (`action="store_true"`), and batch deletion (`delete_objects` in chunks of 1,000).

**CLI Arguments:**

| Flag | Required | Default | Description |
| :--- | :---: | :---: | :--- |
| `--bucket` | Yes | — | Target S3 bucket name |
| `--prefix` | Yes | — | S3 prefix containing model checkpoints |
| `--keep-latest` | No | `3` | Number of most recent checkpoints to retain |
| `--dry-run` | No | `False` | Preview objects marked for deletion without deleting them |

---

### 4. `test_lifecycle.sh` — End-to-End Integration Test
An automated Bash test harness (`set -euo pipefail`) with a `trap` cleanup hook that validates the full upload → dry-run → batch-delete → idempotency lifecycle:

```bash
chmod +x test_lifecycle.sh
./test_lifecycle.sh
```
* **Stages Verified:**
  1. Uploads 5 sequential checkpoints (`ckpt_1.pt` – `ckpt_5.pt`) spaced 1 second apart.
  2. Runs `--dry-run` to confirm `ckpt_5`, `ckpt_4`, and `ckpt_3` are kept while `ckpt_2` and `ckpt_1` are flagged.
  3. Executes live batch deletion of the 2 oldest checkpoints.
  4. Re-runs cleanup to verify idempotency (`Nothing to delete.`).

---

## Engineering Lessons Learned

* **`S3UploadFailedError` vs. `ClientError`:** While low-level `boto3` S3 calls raise `botocore.exceptions.ClientError`, high-level managed transfers like `s3_client.upload_file()` wrap failures in `boto3.exceptions.S3UploadFailedError` (which does not carry a `.response` dictionary). Catching `(ClientError, S3UploadFailedError)` ensures clean `CRITICAL` logging without unhandled tracebacks.
* **Pagination at Scale:** Always use `s3.get_paginator("list_objects_v2")` rather than a single `list_objects_v2()` call, which silently truncates results at 1,000 objects and can cause sync or cleanup scripts to miss artifacts.

