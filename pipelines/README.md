# Closed-Loop Continuous Training (CT) Pipelines

Automated end-to-end ML training, drift-triggered retraining, quality gating, and model promotion workflows built with **Kubeflow Pipelines (KFP v2)**, **MLflow Model Registry**, **Evidently AI**, and **S3/MinIO**.

---

## Closed-Loop CT Architecture

```text
Prod Logs ─▶ Evidently Drift Check (exit 2) ─▶ KFP v2 Prep & Train ─▶ F1 Gate
                                                                       │
KServe @champion ◀─ S3 SHA-256 Publish ◀─ Golden F1/p95 Gate ◀─ @challenger



Module Overview


File: run_ct_loop.py

Responsibility: End-to-end CT orchestrator chaining Drift Check \(\rightarrow \) Train \(\rightarrow \) Gate \(\rightarrow \) S3/MLflow promotion + JSON audit log

File: train_eval.py

Responsibility: Standalone TF-IDF + Logistic Regression trainer with MLflow metric/artifact logging & F1 gate

File: promote_model.py

Responsibility: Computes SHA-256 checksum, uploads versioned .joblib to S3/MinIO, registers @challenger, and triggers comparison gate

File: compare_models.py

Responsibility: Benchmarks @challenger vs. @champion side-by-side on golden holdout data across F1 and p95 latency

File: sentiment_ct_pipeline.py

Responsibility: Declarative KFP v2 DAG with dsl.If drift and quality-gate branches

File: components/ct_components.py

Responsibility:	Modular containerized @dsl.component steps (prepare_data_op, train_model_op, evaluate_and_gate_op, register_or_promote_op, detect_drift_op)

File: compiled/sentiment_ct_pipeline.yaml

Responsibility:	Portable compiled KFP v2 IR YAML ready for Kubeflow Pipelines / Vertex AI

