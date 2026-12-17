import argparse
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sys
import pandas as pd

try:
    # Evidently >= 0.7 API
    from evidently import Report
    from evidently.presets import DataDriftPreset
    EVIDENTLY_V7 = True
except ImportError:
    # Evidently 0.4 - 0.6 fallback API
    from evidently.metric_preset import DataDriftPreset
    from evidently.report import Report
    EVIDENTLY_V7 = False

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

def engineer_features(df: pd.DataFrame, is_reference: bool = False) -> pd.DataFrame:
    """Add text_length, word_count, and normalized prediction/confidence columns for drift analysis."""
    if "text" not in df.columns or df.empty:
        raise ValueError("Input dataframe must be non-empty and contain a 'text' column.")

    out = pd.DataFrame()
    clean_text = df["text"].astype(str).str.strip()

    out["text_length"] = (
        df["text_length"].astype(float)
        if "text_length" in df.columns
        else clean_text.str.len().astype(float)
    )
    out["word_count"] = clean_text.str.split().str.len().astype(float)

    if "predicted_label" in df.columns:
        out["predicted_label"] = df["predicted_label"].astype(int)
    elif is_reference and "label" in df.columns:
        out["predicted_label"] = df["label"].astype(int)

    if "confidence" in df.columns:
        out["confidence"] = df["confidence"].astype(float)
    elif is_reference:
        out["confidence"] = 0.92

    return out

def _extract_drift_metrics(report_dict: dict) -> tuple[bool, float, list[str]]:
    """Parse dataset_drift, share_of_drifted_columns, and drifted column names across Evidently versions."""
    dataset_drift = False
    drift_share = 0.0
    drifted_columns: list[str] = []

    for metric_entry in report_dict.get("metrics", []):
        metric_id = (
            str(metric_entry.get("metric_name", ""))
            or str(metric_entry.get("metric", ""))
            or str(metric_entry.get("metric_id", ""))
        )
        result = metric_entry.get("result") if "result" in metric_entry else metric_entry.get("value")

        # Evidently 0.4 - 0.6 DatasetDriftMetric
        if "DatasetDriftMetric" in metric_id and isinstance(result, dict):
            dataset_drift = bool(result.get("dataset_drift", False))
            drift_share = float(result.get("share_of_drifted_columns", 0.0))

        # Evidently 0.4 - 0.6 DataDriftTable
        if "DataDriftTable" in metric_id and isinstance(result, dict):
            for col_name, col_info in result.get("drift_by_columns", {}).items():
                if isinstance(col_info, dict) and col_info.get("drift_detected"):
                    drifted_columns.append(col_name)

        # Evidently 0.7+ DriftedColumnsCount -> value={"count": 4.0, "share": 1.0}
        if "DriftedColumnsCount" in metric_id and isinstance(result, dict):
            drift_share = float(result.get("share", drift_share))
            drifted_count = float(result.get("count", 0.0))
            if drifted_count > 0 and drift_share >= 0.5:
                dataset_drift = True

        # Evidently 0.7+ ValueDrift(column=text_length, method=..., threshold=0.1) -> value=<float>
        if "ValueDrift" in metric_id and isinstance(result, (int, float)):
            col_name = None
            if "column=" in metric_id:
                col_name = metric_id.split("column=")[1].split(",")[0].rstrip(")")
            threshold = 0.05
            if "threshold=" in metric_id:
                try:
                    threshold = float(metric_id.split("threshold=")[1].split(",")[0].rstrip(")"))
                except ValueError:
                    threshold = 0.05

            is_pvalue = any(k in metric_id.lower() for k in ("ks", "chi2", "z_test", "wasserstein_p"))
            is_drifted = (result < threshold) if is_pvalue else (result > threshold)
            if col_name and is_drifted:
                drifted_columns.append(col_name)

    return dataset_drift, round(drift_share, 4), sorted(set(drifted_columns))

def run_drift_analysis(
    reference_csv: Path,
    current_csv: Path,
    report_html_path: Path,
    summary_json_path: Path,
    drift_threshold: float = 0.5,
) -> dict:
    if not reference_csv.is_file():
        raise FileNotFoundError(f"Reference dataset not found: {reference_csv}")
    if not current_csv.is_file():
        raise FileNotFoundError(f"Current production dataset not found: {current_csv}")

    ref_raw = pd.read_csv(reference_csv)
    cur_raw = pd.read_csv(current_csv)

    ref_features = engineer_features(ref_raw, is_reference=True)
    cur_features = engineer_features(cur_raw, is_reference=False)

    shared_cols = [c for c in ref_features.columns if c in cur_features.columns]
    ref_aligned = ref_features[shared_cols]
    cur_aligned = cur_features[shared_cols]

    logging.info(
        f"Running Evidently DataDriftPreset | ref_rows={len(ref_aligned)} | cur_rows={len(cur_aligned)} "
        f"| features={shared_cols}"
    )

    report = Report(metrics=[DataDriftPreset()])
    report_html_path.parent.mkdir(parents=True, exist_ok=True)

    if EVIDENTLY_V7:
        snapshot = report.run(reference_data=ref_aligned, current_data=cur_aligned)
        snapshot.save_html(str(report_html_path))
        report_dict = snapshot.dict()
    else:
        report.run(reference_data=ref_aligned, current_data=cur_aligned)
        report.save_html(str(report_html_path))
        report_dict = report.as_dict()

    dataset_drift, drift_share, drifted_cols = _extract_drift_metrics(report_dict)
    retrain_triggered = bool(dataset_drift or (drift_share >= drift_threshold))

    summary = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "reference_csv": str(reference_csv),
        "current_csv": str(current_csv),
        "analyzed_columns": shared_cols,
        "drifted_columns": drifted_cols,
        "dataset_drift": dataset_drift,
        "drift_share": drift_share,
        "drift_threshold": drift_threshold,
        "retrain_triggered": retrain_triggered,
        "html_report_path": str(report_html_path),
    }

    summary_json_path.parent.mkdir(parents=True, exist_ok=True)
    summary_json_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    logging.info(
        f"Drift Summary | dataset_drift={dataset_drift} | drift_share={drift_share} "
        f"(threshold={drift_threshold}) | drifted_columns={drifted_cols}"
    )
    return summary

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Evidently AI drift detection and CT trigger gate.")
    parser.add_argument("--reference-csv", type=Path, default=Path("data/sample/sentiment_eval.csv"))
    parser.add_argument("--current-csv", type=Path, default=Path("data/sample/prod_inference_logs.csv"))
    parser.add_argument("--report-html", type=Path, default=Path("artifacts/drift_report.html"))
    parser.add_argument("--summary-json", type=Path, default=Path("artifacts/drift_summary.json"))
    parser.add_argument("--drift-threshold", type=float, default=0.5)
    args = parser.parse_args()

    try:
        result = run_drift_analysis(
            reference_csv=args.reference_csv,
            current_csv=args.current_csv,
            report_html_path=args.report_html,
            summary_json_path=args.summary_json,
            drift_threshold=args.drift_threshold,
        )
    except Exception as exc:
        logging.critical(f"Drift analysis failed with error: {exc}")
        sys.exit(1)

    if result["retrain_triggered"]:
        logging.warning("Drift threshold breached — triggering KFP Continuous Training pipeline!")
        sys.exit(2)

    logging.info("No significant drift detected. Production model remains healthy.")
    sys.exit(0)

