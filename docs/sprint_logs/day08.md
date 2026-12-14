# Day 08: MLflow Experiment Tracking, F1 Quality Gate & Model Registry

Built a deterministic **TF-IDF + Logistic Regression** sentiment training and evaluation module (`pipelines/train_eval.py`) wired to **MLflow Experiment Tracking** and the **MLflow Model Registry**, complete with data schema validation, artifact exports, and an automated **F1 quality gate** that blocks underperforming models from registration.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── pipelines/
│   ├── components/                 # Directory prepared for Day 09 KFP v2 components
│   └── train_eval.py               # MLflow-tracked training, evaluation & F1 promotion gate
├── data/sample/
│   ├── sentiment_train.csv         # 48 balanced MLOps sentiment training examples (0/1)
│   └── sentiment_eval.csv          # 20 balanced evaluation examples for holdout metrics
└── docs/sprint_logs/
    └── day08.md                    # Day 08 experiment tracking, quality gate & registry guide
```

---

## Production Design Highlights

1. **Pre-Training Data Validation (`load_and_validate_csv`):** Enforces required columns (`text`, `label`), blocks null values before fitting, normalizes types, and logs class distribution so malformed datasets fail fast.
2. **Reproducible Baseline Pipeline:** Combines `TfidfVectorizer(max_features=5000, ngram_range=(1, 2))` with `LogisticRegression(C=..., max_iter=500, random_state=42)` inside a single `sklearn.pipeline.Pipeline` so preprocessing and inference stay coupled without training-serving skew.
3. **Full MLflow Experiment & Artifact Logging:** Logs hyperparameters (`C`, `ngram_range`, `max_features`, `train_rows`, `eval_rows`), holdout evaluation metrics (`accuracy`, `f1_score`, `precision`, `recall`), the serialized scikit-learn model (`mlflow.sklearn.log_model`), and local `artifacts/model.joblib` + `artifacts/metrics.json` exports.
4. **Automated Quality Gate (`--min-f1`):** Decouples model logging from model registration—only calling `mlflow.register_model(..., name="sentiment-classifier")` and exiting `0` when `f1_score >= min_f1`, while tagging failed runs (`quality_gate=FAILED`) and exiting `1` to halt CI/CD promotion.

---

## How to Run & Test

### 1. Run Hyperparameter Comparison Experiments (`C=0.1` vs. `C=2.0`)
```bash
cd ~/mlops-python-automation-toolkit
source venv/bin/activate

# Experiment 1: Stronger L2 regularization (C=0.1)
python pipelines/train_eval.py \
  --train-csv data/sample/sentiment_train.csv \
  --eval-csv data/sample/sentiment_eval.csv \
  --C 0.1 \
  --min-f1 0.80

# Experiment 2: Relaxed regularization (C=2.0)
python pipelines/train_eval.py \
  --train-csv data/sample/sentiment_train.csv \
  --eval-csv data/sample/sentiment_eval.csv \
  --C 2.0 \
  --min-f1 0.80
```

### 2. Inspect Runs & Model Registry in MLflow UI
```bash
mlflow ui --host 0.0.0.0 --port 5000
```
* Open `http://localhost:5000`, select **`sentiment-classifier-ct`** to compare `logreg-C-0.1` vs. `logreg-C-2.0` side by side (`accuracy: 0.9000`), and verify registered versions under **`Model training` → `Models` → `sentiment-classifier`**.

### 3. Ignore Local Tracking Databases & Push to GitHub
```bash
echo -e "\nmlruns/\nmlartifacts/\nartifacts/\nmlflow.db" >> .gitignore
pip freeze > requirements.txt
git add .
git commit -m "feat(day08): add MLflow experiment tracking, F1 quality gate, and model registration"
git push origin main
```

