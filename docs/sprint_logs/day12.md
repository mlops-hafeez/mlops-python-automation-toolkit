# Day 12: Champion-vs-Challenger Evaluation Gate & Safe Rollback CLI

Implemented an automated **Champion-vs-Challenger** side-by-side evaluation gate (`pipelines/compare_models.py`) that benchmarks newly registered `@challenger` models against the live `@champion` across both **F1 accuracy** and **`p95` tail latency** before promotion, paired with a one-command **instant alias rollback CLI (`src/utils/rollback_model.py`)** and full `pytest` lifecycle coverage.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── pipelines/
│   ├── compare_models.py           # Side-by-side golden dataset evaluation & promotion gate
│   └── promote_model.py            # Updated to register @challenger first and invoke compare_models
├── src/utils/
│   └── rollback_model.py           # Instant CLI rollback (@champion <- @previous-champion) + audit log
├── tests/
│   └── test_champion_challenger.py # Unit & integration tests for promotion, p95 rejection & rollback


Production Design Highlights:

1. Multi-Dimensional Promotion Gate (pipelines/compare_models.py): Evaluates @challenger and @champion side-by-side on a golden holdout CSV (data/sample/sentiment_eval.csv), measuring f1_score, accuracy, prediction agreement rate (%), and single-request p95 latency (time.perf_counter()). Automatically bootstraps @challenger to @champion on first run, and requires both challenger_f1 >= champion_f1 - 0.01 and challenger_p95_ms <= champion_p95_ms * 1.20 before promoting.
2. Safe Alias Shifting (@previous-champion): Before promoting @challenger to @champion, atomically archives the outgoing champion version under the @previous-champion alias and writes a structured JSON comparison report (artifacts/champion_challenger_report.json).
3. One-Command Instant Rollback & Audit Trail (src/utils/rollback_model.py): Restores @champion back to @previous-champion in milliseconds without retraining or re-uploading artifacts, supports --dry-run previews, appends structured audit entries (timestamp_utc, operator, reason, from_version, to_version) to artifacts/rollback_audit.jsonl, and optionally polls KServe readiness (--health-url) post-rollback.
4. End-to-End Lifecycle Verification (tests/test_champion_challenger.py): Verifies happy-path promotion + @previous-champion archival, rejection on p95 latency regression (SlowPipeline serialized via cloudpickle), --dry-run safety, and live rollback restoration across all 18 suite tests.

### 1. Run Champion-vs-Challenger Gate & Rollback CLI:

# Compare @challenger vs @champion on golden dataset
python -m pipelines.compare_models \
  --model-name sentiment-classifier \
  --golden-csv data/sample/sentiment_eval.csv

# Preview rollback safely with --dry-run
python -m src.utils.rollback_model \
  --model-name sentiment-classifier \
  --reason "Preview rollback check" \
  --dry-run

# Execute instant rollback to @previous-champion
python -m src.utils.rollback_model \
  --model-name sentiment-classifier \
  --reason "Production p95 latency regression"

### 2. Run Full Regression & Integration Test Suite (14 Tests)

python -m pytest -v

