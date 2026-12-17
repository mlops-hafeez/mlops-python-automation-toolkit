markdown
# Day 13: Evidently AI Drift Detection & Automated Retraining Trigger

Implemented automated **data and prediction drift monitoring** using **Evidently AI** (`monitoring/drift_detector.py`), wired a semantic CI/CD exit-code gate (`0` = healthy, `1` = error, `2` = drift breached → trigger Continuous Training), wrapped the check into a reusable **KFP v2** component (`detect_drift_op`), and verified both healthy and drifted scenarios with automated `pytest` tests.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── monitoring/
│   ├── __init__.py                             # Monitoring package initializer
│   └── drift_detector.py                       # Evidently DataDriftPreset analyzer & exit-code trigger
├── data/sample/
│   └── prod_inference_logs.csv                 # Simulated production inference logs with feature/label drift
├── pipelines/
│   ├── components/
│   │   └── ct_components.py                    # Added detect_drift_op (Output[HTML] -> bool)
│   ├── sentiment_ct_pipeline.py                # Wired load_production_logs_op & dsl.If drift retraining gate
│   └── compiled/
│       └── sentiment_ct_pipeline.yaml          # Recompiled KFP v2 IR YAML with drift-triggered DAG
├── tests/
    └── test_drift_detector.py                  # Automated tests for exit 0, exit 2 & KFP detect_drift_op


Production Design Highlights

1. Engineered NLP Drift Features (monitoring/drift_detector.py): Extracts text_length, word_count, predicted_label, and confidence distributions from both reference holdout data (data/sample/sentiment_eval.csv) and live inference logs (data/sample/prod_inference_logs.csv), catching silent prompt-length expansion, prediction skew, and confidence drops before customer complaints arrive.
2. Cross-Version Evidently AI Parser (DataDriftPreset): Supports both Evidently 0.7+ (DriftedColumnsCount / ValueDrift) and 0.4–0.6 (DatasetDriftMetric / DataDriftTable) report schemas, generating an interactive HTML dashboard (artifacts/drift_report.html) alongside a machine-readable JSON summary (artifacts/drift_summary.json).
3. Orchestrator-Ready Exit Codes (0 / 1 / 2): Exits with 0 when drift is below --drift-threshold (0.5), 1 on invalid inputs/errors, and 2 (retrain_triggered: True) when drift breaches the threshold—allowing GitHub Actions, Airflow, or AWS EventBridge to trigger retraining deterministically.
4. KFP v2 Drift-Triggered Continuous Training (detect_drift_op): Exposes drift detection as a typed KFP v2 component (reference_dataset: Input[Dataset], production_dataset: Input[Dataset], drift_report: Output[HTML] -> bool) with caching disabled (set_caching_options(False)), conditionally gating train_model_op inside with dsl.If(drift_task.outputs["Output"] == True):.

How to Run & Test


1. Run Drift Detection CLI (Drifted vs. Healthy Logs)

cd ~/mlops-python-automation-toolkit
source venv/bin/activate

# 1. Drifted production logs -> Logs WARNING and exits with code 2
python3 monitoring/drift_detector.py
echo "Drift run exit code: \$?"
cat artifacts/drift_summary.json

# 2. Healthy baseline logs -> Logs INFO and exits with code 0
python3 monitoring/drift_detector.py --current-csv data/sample/sentiment_eval.csv
echo "Healthy run exit code: \$?"

2. Recompile KFP v2 Drift-Triggered Pipeline & Run Full Test Suite (21 Tests)

python3 -m pipelines.sentiment_ct_pipeline
python3 -m pytest -v
