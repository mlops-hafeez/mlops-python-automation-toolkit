import argparse
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import time
import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import Pipeline
from pipelines.promote_model import promote_and_publish

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

def _write_summary(summary_path: Path, payload: dict):
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    logging.info(f"Wrote CT execution summary to {summary_path}")

def _train_and_validate_candidate(
    train_csv: Path,
    eval_csv: Path,
    c_param: float,
    max_features: int,
    min_f1: float,
    artifacts_dir: Path,
) -> tuple[bool, float, Path]:
    """Train TF-IDF + LogisticRegression candidate and check F1 quality gate."""
    train_df = pd.read_csv(train_csv)
    eval_df = pd.read_csv(eval_csv)

    for split_name, df in [("train", train_df), ("eval", eval_df)]:
        if not {"text", "label"}.issubset(df.columns) or df.empty:
            raise ValueError(f"Invalid or empty {split_name} CSV.")

    model = Pipeline([
        ("tfidf", TfidfVectorizer(max_features=max_features, ngram_range=(1, 2))),
        ("clf", LogisticRegression(C=c_param, max_iter=500, random_state=42)),
    ])
    model.fit(train_df["text"].astype(str).str.strip(), train_df["label"].astype(int))

    preds = model.predict(eval_df["text"].astype(str).str.strip())
    f1 = round(float(f1_score(eval_df["label"].astype(int), preds, zero_division=0)), 4)
    acc = round(float(accuracy_score(eval_df["label"].astype(int), preds)), 4)

    artifacts_dir.mkdir(parents=True, exist_ok=True)
    model_path = artifacts_dir / "model.joblib"
    joblib.dump(model, model_path)

    logging.info(f"Candidate Evaluation | accuracy={acc} | f1_score={f1} (min_f1={min_f1})")
    return f1 >= min_f1, f1, model_path

def run_ct_orchestrator(
    reference_csv: Path,
    prod_logs_csv: Path,
    train_csv: Path,
    eval_csv: Path,
    golden_csv: Path,
    force_retrain: bool = False,
    drift_threshold: float = 0.5,
    c_param: float = 2.0,
    max_features: int = 5000,
    min_f1: float = 0.80,
    model_name: str = "sentiment-classifier",
    model_version: str | None = None,
    s3_bucket: str = "mlops-registry",
    artifacts_dir: Path = Path("artifacts"),
    summary_path: Path = Path("artifacts/ct_run_summary.json"),
) -> dict:
    wall_start = time.perf_counter()
    version_tag = model_version or datetime.now(timezone.utc).strftime("v%Y%m%d-%H%M%S")

    summary: dict = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "model_name": model_name,
        "candidate_version_tag": version_tag,
        "force_retrain": force_retrain,
        "drift_detected": False,
        "retrained": False,
        "quality_gate_passed": False,
        "challenger_version": None,
        "promoted_to_champion": False,
        "s3_uri": None,
        "sha256": None,
        "duration_sec": 0.0,
    }

    # --- Step 1: Drift Gate ---
    drift_html = artifacts_dir / "drift_report.html"
    drift_json = artifacts_dir / "drift_summary.json"

    logging.info("Step 1/3: Running Evidently AI drift detection gate...")
    drift_proc = subprocess.run(
        [
            sys.executable,
            "monitoring/drift_detector.py",
            "--reference-csv",
            str(reference_csv),
            "--current-csv",
            str(prod_logs_csv),
            "--report-html",
            str(drift_html),
            "--summary-json",
            str(drift_json),
            "--drift-threshold",
            str(drift_threshold),
        ],
        capture_output=True,
        text=True,
    )

    if drift_proc.returncode == 1:
        logging.critical(f"Drift detector failed with script error:\n{drift_proc.stderr}")
        sys.exit(1)

    drift_detected = drift_proc.returncode == 2
    summary["drift_detected"] = drift_detected

    if not drift_detected and not force_retrain:
        logging.info("No drift detected — skipping retraining.")
        summary["duration_sec"] = round(time.perf_counter() - wall_start, 3)
        _write_summary(summary_path, summary)
        return summary

    trigger_reason = "drift threshold breached (exit 2)" if drift_detected else "--force-retrain enabled"
    logging.info(f"Retraining triggered ({trigger_reason}). Proceeding to Step 2...")

    # --- Step 2: Train Candidate & F1 Quality Gate ---
    logging.info("Step 2/3: Training candidate model and evaluating F1 quality gate...")
    gate_passed, f1_val, local_model_path = _train_and_validate_candidate(
        train_csv=train_csv,
        eval_csv=eval_csv,
        c_param=c_param,
        max_features=max_features,
        min_f1=min_f1,
        artifacts_dir=artifacts_dir,
    )
    summary["retrained"] = True
    summary["eval_f1_score"] = f1_val
    summary["quality_gate_passed"] = gate_passed

    if not gate_passed:
        logging.warning(f"Candidate F1 ({f1_val}) below min_f1 ({min_f1}) — aborting promotion.")
        summary["duration_sec"] = round(time.perf_counter() - wall_start, 3)
        _write_summary(summary_path, summary)
        return summary

    # --- Step 3: S3 Publish + @challenger Registration + Champion-vs-Challenger Gate ---
    logging.info("Step 3/3: Publishing artifact to S3 and running Champion-vs-Challenger gate...")
    promo_result = promote_and_publish(
        model_path=local_model_path,
        bucket=s3_bucket,
        model_name=model_name,
        model_version=version_tag,
        f1_score=f1_val,
        golden_csv=golden_csv,
        report_path=artifacts_dir / "champion_challenger_report.json",
    )

    summary["challenger_version"] = promo_result["candidate_version"]
    summary["promoted_to_champion"] = promo_result["promoted_to_champion"]
    summary["s3_uri"] = promo_result["s3_uri"]
    summary["sha256"] = promo_result["sha256"]
    summary["duration_sec"] = round(time.perf_counter() - wall_start, 3)

    _write_summary(summary_path, summary)
    logging.info(
        f"CT Loop Complete | drift_detected={summary['drift_detected']} | retrained={summary['retrained']} "
        f"| challenger=v{summary['challenger_version']} | promoted_to_champion={summary['promoted_to_champion']} "
        f"| duration={summary['duration_sec']}s"
    )
    return summary

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="End-to-end Continuous Training (CT) loop orchestrator.")
    parser.add_argument("--reference-csv", type=Path, default=Path("data/sample/sentiment_eval.csv"))
    parser.add_argument("--prod-logs-csv", type=Path, default=Path("data/sample/prod_inference_logs.csv"))
    parser.add_argument("--train-csv", type=Path, default=Path("data/sample/sentiment_train.csv"))
    parser.add_argument("--eval-csv", type=Path, default=Path("data/sample/sentiment_eval.csv"))
    parser.add_argument("--golden-csv", type=Path, default=Path("data/sample/sentiment_eval.csv"))
    parser.add_argument("--force-retrain", action="store_true", help="Bypass drift check and force retraining")
    parser.add_argument("--drift-threshold", type=float, default=0.5)
    parser.add_argument("--C", type=float, default=2.0)
    parser.add_argument("--max-features", type=int, default=5000)
    parser.add_argument("--min-f1", type=float, default=0.80)
    parser.add_argument("--model-name", default="sentiment-classifier")
    parser.add_argument("--model-version", default=None)
    parser.add_argument("--s3-bucket", default="mlops-registry")
    parser.add_argument("--artifacts-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--summary-path", type=Path, default=Path("artifacts/ct_run_summary.json"))
    args = parser.parse_args()

    run_ct_orchestrator(
        reference_csv=args.reference_csv,
        prod_logs_csv=args.prod_logs_csv,
        train_csv=args.train_csv,
        eval_csv=args.eval_csv,
        golden_csv=args.golden_csv,
        force_retrain=args.force_retrain,
        drift_threshold=args.drift_threshold,
        c_param=args.C,
        max_features=args.max_features,
        min_f1=args.min_f1,
        model_name=args.model_name,
        model_version=args.model_version,
        s3_bucket=args.s3_bucket,
        artifacts_dir=args.artifacts_dir,
        summary_path=args.summary_path,
    )

