import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

def evaluate_drift_report(report_path: Path, webhook_url: str, model_name: str):
    if not report_path.is_file():
        logging.error(f"Drift report file not found: {report_path}")
        sys.exit(1)

    try:
        report_data = json.loads(report_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        logging.critical(f"Invalid JSON in {report_path}: {e}")
        sys.exit(1)

    violations = report_data.get("violations", [])

    if not violations:
        logging.info(f"No drift or constraint violations detected for '{model_name}'. CI/CD gate PASSED.")
        sys.exit(0)

    logging.warning(f"Detected {len(violations)} constraint violation(s) for '{model_name}'!")
    for v in violations:
        logging.warning(f"  - [{v.get('constraint_check_type')}] {v.get('feature_name')}: {v.get('description')}")

    alert_payload = {
        "alert_type": "MODEL_DRIFT_VIOLATION",
        "severity": "CRITICAL",
        "model_name": model_name,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "violation_count": len(violations),
        "violations": violations
    }

    try:
        logging.info(f"Dispatching drift alert webhook to {webhook_url}...")
        response = requests.post(webhook_url, json=alert_payload, timeout=10)
        response.raise_for_status()
        logging.info(f"Alert delivered successfully (HTTP {response.status_code}).")
    except requests.exceptions.RequestException as e:
        logging.error(f"Failed to deliver alert webhook: {e}")

    logging.critical("Failing CI/CD deployment gate (exit code 1) due to model drift violations.")
    sys.exit(1)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Check SageMaker Model Monitor violations and trigger CI/CD gate.")
    parser.add_argument("--report-file", default="constraint_violations.json", type=Path, help="Path to violations JSON")
    parser.add_argument("--webhook-url", default="https://httpbin.org" + "/post", help="Alert webhook endpoint URL")
    parser.add_argument("--model-name", default="prod-llm-v1", help="Monitored model identifier")
    args = parser.parse_args()

    evaluate_drift_report(args.report_file, args.webhook_url, args.model_name)

