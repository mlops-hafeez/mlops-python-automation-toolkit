# Day 10: KFP v2 Promotion Gate, S3 Checksum Publishing & MLflow `@champion` Alias

Connected the conditional **KFP v2** promotion gate (`register_or_promote_op`) to **S3/MinIO** artifact publishing with **SHA-256 integrity metadata** and **MLflow Model Registry `@champion` aliasing**, verified end-to-end with an automated `moto` + SQLite MLflow integration test suite.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── pipelines/
│   ├── promote_model.py                        # Standalone CLI & library for S3 upload + MLflow @champion alias
│   ├── components/
│   │   └── ct_components.py                    # Updated register_or_promote_op with SHA-256, S3 & MLflow logic
│   ├── sentiment_ct_pipeline.py                # Wired conditional promotion step with caching disabled
│   └── compiled/
│       └── sentiment_ct_pipeline.yaml          # Recompiled KFP v2 IR YAML with promotion step
├── tests/
│   └── test_kfp_pipeline.py                    # End-to-end @mock_aws S3 + SQLite MLflow integration test
└── docs/sprint_logs/
    └── day10.md                                # Day 10 promotion architecture, test & troubleshooting guide
```

---

## Production Design Highlights

1. **DRY Cryptographic Integrity (`pipelines/promote_model.py`):** Reuses `compute_sha256` from `src/utils/upload_model_artifact.py` to hash `model.joblib` in 64 KB chunks and attaches `{"sha256": file_hash, "f1_score": ...}` directly to S3 object `Metadata` under `s3://<bucket>/models/<model-name>/<version>/model.joblib`.
2. **Modern MLflow Model Aliases (`@champion`):** Registers passing models in the MLflow Model Registry (backed by SQLite `sqlite:///mlflow.db`) and assigns the **`champion`** alias via `MlflowClient().set_registered_model_alias(...)` rather than deprecated `Staging`/`Production` stages—allowing serving runtimes to pull `models:/sentiment-classifier@champion` dynamically.
3. **Cache-Disabled Promotion Step (`set_caching_options(False)`):** Keeps KFP step caching enabled on expensive upstream preprocessing and training tasks while explicitly disabling caching on `register_or_promote_op` so registry promotion and S3 publishing are never skipped on pipeline re-runs.
4. **Zero-Cost End-to-End Integration Testing (`tests/test_kfp_pipeline.py`):** Combines `@mock_aws` (`moto`) and an isolated `tmp_path` SQLite MLflow database (`sqlite:///{tmp_path}/mlflow.db`) to verify the entire `prep -> train -> eval -> promote` chain, confirming S3 SHA-256 metadata integrity and `@champion` alias resolution to Version `1`.

---

## How to Run & Test

### 1. Recompile the KFP v2 Pipeline YAML
```bash
cd ~/mlops-python-automation-toolkit
source venv/bin/activate

python -m pipelines.sentiment_ct_pipeline
```

### 2. Run Full Regression & Integration Test Suite (14 Tests)
```bash
python -m pytest -v
```

