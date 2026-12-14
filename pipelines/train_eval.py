import argparse
import json
import logging
import sys
from pathlib import Path
import joblib
import mlflow
import mlflow.sklearn
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.pipeline import Pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

REQUIRED_COLUMNS = {"text", "label"}

def load_and_validate_csv(csv_path: Path, split_name: str) -> pd.DataFrame:
    if not csv_path.is_file():
        logging.critical(f"{split_name} CSV not found: {csv_path}")
        sys.exit(1)

    df = pd.read_csv(csv_path)
    missing_cols = REQUIRED_COLUMNS - set(df.columns)
    if missing_cols:
        logging.critical(f"{split_name} CSV missing required columns: {missing_cols}")
        sys.exit(1)

    null_count = int(df[list(REQUIRED_COLUMNS)].isnull().sum().sum())
    if null_count > 0:
        logging.critical(f"{split_name} CSV contains {null_count} null value(s).")
        sys.exit(1)

    df["text"] = df["text"].astype(str).str.strip()
    df["label"] = df["label"].astype(int)

    class_counts = df["label"].value_counts().to_dict()
    logging.info(f"Loaded {split_name}: rows={len(df)} | class_balance={class_counts}")
    return df

def train_and_evaluate(
    train_csv: Path,
    eval_csv: Path,
    c_param: float,
    max_features: int,
    min_f1: float,
    experiment_name: str,
    registered_model_name: str,
    artifacts_dir: Path,
):
    train_df = load_and_validate_csv(train_csv, "train")
    eval_df = load_and_validate_csv(eval_csv, "eval")

    ngram_range = (1, 2)
    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(max_features=max_features, ngram_range=ngram_range)),
        ("clf", LogisticRegression(C=c_param, max_iter=500, random_state=42)),
    ])

    mlflow.set_experiment(experiment_name)

    with mlflow.start_run(run_name=f"logreg-C-{c_param}") as run:
        logging.info(f"Started MLflow run_id={run.info.run_id} (C={c_param})...")

        pipeline.fit(train_df["text"], train_df["label"])
        preds = pipeline.predict(eval_df["text"])

        metrics = {
            "accuracy": round(float(accuracy_score(eval_df["label"], preds)), 4),
            "f1_score": round(float(f1_score(eval_df["label"], preds, zero_division=0)), 4),
            "precision": round(float(precision_score(eval_df["label"], preds, zero_division=0)), 4),
            "recall": round(float(recall_score(eval_df["label"], preds, zero_division=0)), 4),
        }

        params = {
            "C": c_param,
            "ngram_range": str(ngram_range),
            "max_features": max_features,
            "train_rows": len(train_df),
            "eval_rows": len(eval_df),
            "min_f1_threshold": min_f1,
        }

        mlflow.log_params(params)
        mlflow.log_metrics(metrics)

        # Log model artifact to the run first
        model_info = mlflow.sklearn.log_model(sk_model=pipeline, artifact_path="model")

        # Export local artifacts for downstream KFP/CI steps
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        local_model_path = artifacts_dir / "model.joblib"
        local_metrics_path = artifacts_dir / "metrics.json"

        joblib.dump(pipeline, local_model_path)
        local_metrics_payload = {
            "run_id": run.info.run_id,
            "experiment_name": experiment_name,
            "params": params,
            "metrics": metrics,
            "passed_quality_gate": metrics["f1_score"] >= min_f1,
        }
        local_metrics_path.write_text(json.dumps(local_metrics_payload, indent=2) + "\n", encoding="utf-8")
        mlflow.log_artifact(str(local_metrics_path))

        logging.info(
            f"Evaluation Metrics | accuracy={metrics['accuracy']} | f1_score={metrics['f1_score']} "
            f"| precision={metrics['precision']} | recall={metrics['recall']}"
        )

        # Quality Gate Check
        if metrics["f1_score"] >= min_f1:
            mlflow.set_tag("quality_gate", "PASSED")
            mv = mlflow.register_model(model_uri=model_info.model_uri, name=registered_model_name)
            logging.info(
                f"QUALITY GATE PASSED (f1={metrics['f1_score']} >= {min_f1}). "
                f"Registered '{registered_model_name}' version={mv.version}."
            )
            sys.exit(0)
        else:
            mlflow.set_tag("quality_gate", "FAILED")
            logging.warning(
                f"QUALITY GATE FAILED (f1={metrics['f1_score']} < {min_f1}). "
                f"Model will NOT be registered."
            )
            sys.exit(1)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train & evaluate sentiment classifier with MLflow tracking.")
    parser.add_argument("--train-csv", type=Path, default=Path("data/sample/sentiment_train.csv"))
    parser.add_argument("--eval-csv", type=Path, default=Path("data/sample/sentiment_eval.csv"))
    parser.add_argument("--C", type=float, default=1.0, help="Inverse regularization strength (default: 1.0)")
    parser.add_argument("--max-features", type=int, default=5000, help="Max TF-IDF vocabulary size")
    parser.add_argument("--min-f1", type=float, default=0.80, help="Minimum F1 score required to register model")
    parser.add_argument("--experiment-name", default="sentiment-classifier-ct")
    parser.add_argument("--registered-model-name", default="sentiment-classifier")
    parser.add_argument("--artifacts-dir", type=Path, default=Path("artifacts"))
    args = parser.parse_args()

    train_and_evaluate(
        train_csv=args.train_csv,
        eval_csv=args.eval_csv,
        c_param=args.C,
        max_features=args.max_features,
        min_f1=args.min_f1,
        experiment_name=args.experiment_name,
        registered_model_name=args.registered_model_name,
        artifacts_dir=args.artifacts_dir,
    )

