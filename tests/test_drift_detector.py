import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from pipelines.components.ct_components import detect_drift_op

def test_drift_detector_healthy_returns_exit_0(tmp_path: Path):
    html_out = tmp_path / "healthy_drift.html"
    json_out = tmp_path / "healthy_summary.json"

    proc = subprocess.run(
        [
            sys.executable,
            "monitoring/drift_detector.py",
            "--reference-csv",
            "data/sample/sentiment_eval.csv",
            "--current-csv",
            "data/sample/sentiment_eval.csv",
            "--report-html",
            str(html_out),
            "--summary-json",
            str(json_out),
            "--drift-threshold",
            "0.5",
        ],
        capture_output=True,
        text=True,
    )

    assert proc.returncode == 0
    assert html_out.is_file()
    summary = json.loads(json_out.read_text(encoding="utf-8"))
    assert summary["retrain_triggered"] is False
    assert summary["drift_share"] == 0.0

def test_drift_detector_shifted_logs_returns_exit_2(tmp_path: Path):
    html_out = tmp_path / "drifted.html"
    json_out = tmp_path / "drifted_summary.json"

    proc = subprocess.run(
        [
            sys.executable,
            "monitoring/drift_detector.py",
            "--reference-csv",
            "data/sample/sentiment_eval.csv",
            "--current-csv",
            "data/sample/prod_inference_logs.csv",
            "--report-html",
            str(html_out),
            "--summary-json",
            str(json_out),
            "--drift-threshold",
            "0.5",
        ],
        capture_output=True,
        text=True,
    )

    assert proc.returncode == 2
    assert html_out.is_file()
    summary = json.loads(json_out.read_text(encoding="utf-8"))
    assert summary["retrain_triggered"] is True
    assert summary["drift_share"] >= 0.5
    assert "Drift threshold breached" in proc.stderr

def test_kfp_detect_drift_op_component(tmp_path: Path):
    ref_art = SimpleNamespace(path="data/sample/sentiment_eval.csv", metadata={})
    prod_art = SimpleNamespace(path="data/sample/prod_inference_logs.csv", metadata={})
    html_art = SimpleNamespace(path=str(tmp_path / "kfp_drift.html"), metadata={})

    drift_detected = detect_drift_op.python_func(
        reference_dataset=ref_art,
        production_dataset=prod_art,
        drift_report=html_art,
        drift_threshold=0.5,
    )
    assert drift_detected is True
    assert Path(html_art.path).is_file()

