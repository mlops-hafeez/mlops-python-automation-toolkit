import argparse
from datetime import datetime, timezone
import json
import logging
import math
import os
from pathlib import Path
import sys
import time
import mlflow
import mlflow.sklearn
from mlflow.exceptions import MlflowException
from mlflow.tracking import MlflowClient
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

def percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = math.ceil((pct / 100.0) * len(sorted_values)) - 1
    return sorted_values[max(0, min(idx, len(sorted_values) - 1))]

def evaluate_model_on_golden(model, texts: list[str], labels: list[int]) -> dict:
    """Measure F1, accuracy, raw predictions, and single-request p95 latency (ms)."""
    # Warm-up pass (up to 3 samples) to prime vectorizer/allocator overhead
    for sample in texts[: min(3, len(texts))]:
        model.predict([sample])

    preds: list[int] = []
    latencies_ms: list[float] = []

    for text in texts:
        start = time.perf_counter()
        pred = int(model.predict([text])[0])
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        preds.append(pred)
        latencies_ms.append(elapsed_ms)

    sorted_lat = sorted(latencies_ms)
    return {
        "predictions": preds,
        "f1_score": round(float(f1_score(labels, preds, zero_division=0)), 4),
        "accuracy": round(float(accuracy_score(labels, preds)), 4),
        "p95_latency_ms": round(percentile(sorted_lat, 95), 4),
        "mean_latency_ms": round(float(np.mean(sorted_lat)), 4),
    }

def compare_and_promote(
    model_name: str,
    golden_csv: Path,
    report_path: Path,
    f1_tolerance: float = 0.01,
    latency_multiplier: float = 1.20,
    tracking_uri: str | None = None,
) -> bool:
    if not golden_csv.is_file():
        logging.critical(f"Golden dataset not found: {golden_csv}")
        sys.exit(1)

    df = pd.read_csv(golden_csv)
    if not {"text", "label"}.issubset(df.columns) or df.empty:
        logging.critical(f"Golden CSV must be non-empty with 'text' and 'label' columns: {golden_csv}")
        sys.exit(1)

    texts = df["text"].astype(str).str.strip().tolist()
    labels = df["label"].astype(int).tolist()

    uri = tracking_uri or os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
    mlflow.set_tracking_uri(uri)
    client = MlflowClient(tracking_uri=uri)

    # 1. Resolve @challenger (must exist)
    try:
        challenger_mv = client.get_model_version_by_alias(name=model_name, alias="challenger")
    except MlflowException as e:
        logging.critical(f"No '@challenger' version found for '{model_name}': {e}")
        sys.exit(1)

    challenger_model = mlflow.sklearn.load_model(f"models:/{model_name}@challenger")
    challenger_eval = evaluate_model_on_golden(challenger_model, texts, labels)

    # 2. Bootstrap cleanly if no @champion exists yet
    try:
        champion_mv = client.get_model_version_by_alias(name=model_name, alias="champion")
    except MlflowException:
        logging.info(
            f"No existing '@champion' for '{model_name}'. Bootstrapping v{challenger_mv.version} -> '@champion'."
        )
        client.set_registered_model_alias(
            name=model_name,
            alias="champion",
            version=challenger_mv.version,
        )
        report = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "model_name": model_name,
            "decision": "PROMOTED_BOOTSTRAP",
            "challenger_version": str(challenger_mv.version),
            "champion_version": None,
            "challenger_metrics": {k: v for k, v in challenger_eval.items() if k != "predictions"},
        }
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return True

    # 3. Evaluate existing @champion side-by-side on the exact same golden dataset
    champion_model = mlflow.sklearn.load_model(f"models:/{model_name}@champion")
    champion_eval = evaluate_model_on_golden(champion_model, texts, labels)

    matches = sum(
        1 for a, b in zip(champion_eval["predictions"], challenger_eval["predictions"]) if a == b
    )
    agreement_rate_pct = round((matches / len(labels)) * 100.0, 2)

    min_allowed_f1 = round(champion_eval["f1_score"] - f1_tolerance, 4)
    max_allowed_p95 = round(champion_eval["p95_latency_ms"] * latency_multiplier, 4)

    f1_passed = challenger_eval["f1_score"] >= min_allowed_f1
    latency_passed = challenger_eval["p95_latency_ms"] <= max_allowed_p95
    promoted = bool(f1_passed and latency_passed)

    logging.info(
        f"Champion (v{champion_mv.version}) | F1={champion_eval['f1_score']} | p95={champion_eval['p95_latency_ms']} ms"
    )
    logging.info(
        f"Challenger (v{challenger_mv.version}) | F1={challenger_eval['f1_score']} (min {min_allowed_f1}) "
        f"| p95={challenger_eval['p95_latency_ms']} ms (max {max_allowed_p95} ms) | Agreement={agreement_rate_pct}%"
    )

    if promoted:
        # Archive old @champion -> @previous-champion before promoting @challenger -> @champion
        if str(champion_mv.version) != str(challenger_mv.version):
            client.set_registered_model_alias(
                name=model_name,
                alias="previous-champion",
                version=champion_mv.version,
            )
        client.set_registered_model_alias(
            name=model_name,
            alias="champion",
            version=challenger_mv.version,
        )
        decision = "PROMOTED"
        logging.info(
            f"GATE PASSED: Promoted v{challenger_mv.version} -> '@champion' "
            f"(archived v{champion_mv.version} -> '@previous-champion')."
        )
    else:
        decision = "REJECTED"
        reasons = []
        if not f1_passed:
            reasons.append(f"F1 regression ({challenger_eval['f1_score']} < {min_allowed_f1})")
        if not latency_passed:
            reasons.append(f"p95 latency SLA breach ({challenger_eval['p95_latency_ms']} ms > {max_allowed_p95} ms)")
        logging.warning(f"GATE REJECTED: Kept v{champion_mv.version} as '@champion'. Reasons: {', '.join(reasons)}")

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "model_name": model_name,
        "decision": decision,
        "golden_rows": len(labels),
        "prediction_agreement_pct": agreement_rate_pct,
        "champion": {
            "version": str(champion_mv.version),
            **{k: v for k, v in champion_eval.items() if k != "predictions"},
        },
        "challenger": {
            "version": str(challenger_mv.version),
            **{k: v for k, v in challenger_eval.items() if k != "predictions"},
        },
        "thresholds": {
            "min_allowed_f1": min_allowed_f1,
            "max_allowed_p95_ms": max_allowed_p95,
            "f1_passed": f1_passed,
            "latency_passed": latency_passed,
        },
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    logging.info(f"Wrote comparison report to {report_path}")
    return promoted

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compare @challenger vs @champion on golden holdout dataset.")
    parser.add_argument("--model-name", default="sentiment-classifier")
    parser.add_argument("--golden-csv", type=Path, default=Path("data/sample/sentiment_eval.csv"))
    parser.add_argument("--report-path", type=Path, default=Path("artifacts/champion_challenger_report.json"))
    parser.add_argument("--f1-tolerance", type=float, default=0.01)
    parser.add_argument("--latency-multiplier", type=float, default=1.20)
    args = parser.parse_args()

    passed = compare_and_promote(
        model_name=args.model_name,
        golden_csv=args.golden_csv,
        report_path=args.report_path,
        f1_tolerance=args.f1_tolerance,
        latency_multiplier=args.latency_multiplier,
    )
    sys.exit(0 if passed else 1)

