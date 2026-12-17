# Day 14: End-to-End CT Loop Orchestrator & Week 2 Closeout

Unified all **Week 2** components (`monitoring/drift_detector.py`, `pipelines/train_eval.py`, `pipelines/promote_model.py`, and `pipelines/compare_models.py`) into a single closed-loop **Continuous Training (CT) Orchestrator (`pipelines/run_ct_loop.py`)**, verified both healthy early-exit and drifted full-promotion paths against live MinIO + MLflow and automated `pytest` tests.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── pipelines/
│   ├── run_ct_loop.py              # Unified Drift -> Train -> Gate -> S3/MLflow CT orchestrator
│   └── README.md                   # Closed-loop CT architecture diagram & module reference
├── tests/
    └── test_e2e_ct_loop.py         # Automated Path A (no drift) & Path B (drift promotion) E2E tests


Production Design Highlights


1. Closed-Loop Event-Driven Retraining (pipelines/run_ct_loop.py): Chains Evidently AI drift detection (exit 2), TF-IDF + Logistic Regression retraining, F1 quality gating, SHA-256 S3/MinIO artifact publishing, @challenger registration, and Champion-vs-Challenger golden dataset evaluation in one idempotent CLI entrypoint.

2. Compute-Saving Early Exit (exit 0): Skips redundant training runs and preserves existing @champion versions whenever production drift stays below --drift-threshold (0.5) and --force-retrain is unset.

3. Unified Execution Audit Log (artifacts/ct_run_summary.json): Records timestamp_utc, drift_detected, retrained, quality_gate_passed, challenger_version, promoted_to_champion, s3_uri, sha256, and duration_sec on every run for scheduled cron, Airflow, or GitHub Actions observability.

4. Automated Dual-Path E2E Verification (tests/test_e2e_ct_loop.py): Validates both Path A (healthy logs \(\rightarrow \) zero redundant versions registered) and Path B (drifted logs \(\rightarrow \) @champion promoted + S3 SHA-256 verified) using @mock_aws and isolated SQLite MLflow tracking.

How to Run & Test

1. Run End-to-End CT Orchestrator Locally

cd ~/mlops-python-automation-toolkit
source venv/bin/activate

python -m pipelines.run_ct_loop --force-retrain
cat artifacts/ct_run_summary.json

2. Run Full Regression & Closed-Loop Test Suite (23 Tests)

python -m pytest -v

