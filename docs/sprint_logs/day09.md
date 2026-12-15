# Day 09: Kubeflow Pipelines (KFP v2) Components, Conditional DAG & YAML Compiler

Refactored the standalone sentiment training script into modular, containerized **Kubeflow Pipelines (KFP v2)** components using typed artifacts (`Input[Dataset]`, `Output[Dataset]`, `Output[Model]`, `Output[Metrics]`), wired a **conditional promotion branch (`dsl.If`)**, compiled the pipeline to portable KFP v2 IR YAML, and added fast offline `pytest` verification.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── pipelines/
│   ├── __init__.py                             # Pipelines package initializer
│   ├── components/
│   │   ├── __init__.py                         # Components package initializer
│   │   └── ct_components.py                    # Modular @dsl.component definitions (prep, train, eval)
│   ├── sentiment_ct_pipeline.py                # Conditional KFP v2 DAG & kfp.compiler.Compiler CLI
│   └── compiled/
│       └── sentiment_ct_pipeline.yaml          # Compiled portable KFP v2 IR YAML artifact
├── tests/
    └── test_kfp_pipeline.py                    # Offline IR YAML compilation & .python_func unit tests

```

---

## Production Design Highlights

1. **Self-Contained Container Components (`pipelines/components/ct_components.py`):** Defines `prepare_data_op`, `train_model_op`, and `evaluate_and_gate_op` via `@dsl.component(base_image="python:3.11-slim", packages_to_install=[...])` with all library imports scoped inside each function body so KFP serializes isolated step containers cleanly.
2. **Typed Artifact Lineage (`Dataset`, `Model`, `Metrics`):** Passes data and serialized weights between isolated pipeline steps via KFP-managed object storage paths (`train_dataset.path`, `trained_model.path`), attaches lineage metadata (`framework`, `C`, `row_count`), and logs metric cards automatically via `eval_metrics.log_metric(...)`.
3. **Conditional Quality Gate Branching (`dsl.If`):** Evaluates `eval_task.outputs["Output"] == True` (referencing KFP v2's multi-output `"Output"` primitive return key alongside `eval_metrics`) to trigger `register_or_promote_op` only when `f1_score >= min_f1`.
4. **Fast Offline CI Verification (`tests/test_kfp_pipeline.py`):** Validates IR YAML schema compilation (`schemaVersion: 2.1.0` and all 4 component executors) and tests end-to-end component execution in `<1s` via `.python_func(...)` with `SimpleNamespace` artifact stubs—requiring zero live Kubernetes cluster overhead in CI.

---

## How to Run & Test

### 1. Compile the KFP v2 Pipeline to IR YAML
```bash
cd ~/mlops-python-automation-toolkit
source venv/bin/activate

python -m pipelines.sentiment_ct_pipeline
head -n 25 pipelines/compiled/sentiment_ct_pipeline.yaml
```

### 2. Run Full Regression & KFP Component Suite
```bash
python -m pytest -v
```
