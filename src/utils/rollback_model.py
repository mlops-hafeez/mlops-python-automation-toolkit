import argparse
from datetime import datetime, timezone
import getpass
import json
import logging
import os
from pathlib import Path
import sys
import mlflow
from mlflow.exceptions import MlflowException
from mlflow.tracking import MlflowClient
import time
import requests

## from src.utils.api_health_poller import poll_endpoint

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

def verify_endpoint_health(url: str, max_retries: int = 5, delay_seconds: float = 2.0) -> bool:
    """Poll HTTP readiness endpoint post-rollback until HTTP 200 or retries exhaust."""
    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.get(url, timeout=5)
            if resp.status_code == 200:
                logging.info(f"Health check passed at {url} (attempt {attempt}/{max_retries}).")
                return True
        except requests.exceptions.RequestException as exc:
            logging.warning(f"Attempt {attempt}/{max_retries} failed for {url}: {exc}")
        if attempt < max_retries:
            time.sleep(delay_seconds)
    return False

def rollback_model_alias(
    model_name: str,
    target_alias: str = "previous-champion",
    reason: str = "Manual operator rollback",
    dry_run: bool = False,
    health_url: str | None = None,
    tracking_uri: str | None = None,
    audit_log_path: Path = Path("artifacts/rollback_audit.jsonl"),
) -> dict:
    uri = tracking_uri or os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
    mlflow.set_tracking_uri(uri)
    client = MlflowClient(tracking_uri=uri)

    try:
        current_champion = client.get_model_version_by_alias(name=model_name, alias="champion")
    except MlflowException as e:
        logging.critical(f"Cannot inspect '@champion' for '{model_name}': {e}")
        sys.exit(1)

    try:
        rollback_target = client.get_model_version_by_alias(name=model_name, alias=target_alias)
    except MlflowException as e:
        logging.critical(f"Rollback target alias '@{target_alias}' not found for '{model_name}': {e}")
        sys.exit(1)

    operator = os.getenv("USER") or getpass.getuser()
    audit_entry = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "operator": operator,
        "model_name": model_name,
        "from_champion_version": str(current_champion.version),
        "to_champion_version": str(rollback_target.version),
        "target_alias": target_alias,
        "reason": reason,
        "dry_run": dry_run,
    }

    logging.info(
        f"Rollback Plan | model='{model_name}' | current @champion=v{current_champion.version} "
        f"-> target @{target_alias}=v{rollback_target.version}"
    )

    if dry_run:
        logging.warning(f"DRY-RUN ENABLED: Would restore '@champion' to v{rollback_target.version}. No changes applied.")
        return audit_entry

    # Atomically re-point @champion back to @previous-champion
    client.set_registered_model_alias(
        name=model_name,
        alias="champion",
        version=rollback_target.version,
    )

    audit_log_path.parent.mkdir(parents=True, exist_ok=True)
    with audit_log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(audit_entry) + "\n")

    logging.info(
        f"ROLLBACK COMPLETE: '@champion' now points to v{rollback_target.version} "
        f"(operator={operator}, reason='{reason}')."
    )

    if health_url:
        logging.info(f"Verifying serving readiness post-rollback at {health_url}...")
        healthy = verify_endpoint_health(url=health_url, max_retries=5, delay_seconds=2.0)
        if not healthy:
            logging.critical(f"Post-rollback health check failed for {health_url}!")
            sys.exit(1)

    return audit_entry

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Instant rollback of MLflow @champion alias to @previous-champion.")
    parser.add_argument("--model-name", default="sentiment-classifier")
    parser.add_argument("--target-alias", default="previous-champion")
    parser.add_argument("--reason", default="Production latency/quality rollback")
    parser.add_argument("--dry-run", action="store_true", help="Preview rollback without modifying MLflow aliases")
    parser.add_argument(
        "--health-url",
        default=None,
        help="Optional KServe readiness URL (e.g. http://localhost:8080/v1/models/sentiment-classifier)",
    )
    args = parser.parse_args()

    rollback_model_alias(
        model_name=args.model_name,
        target_alias=args.target_alias,
        reason=args.reason,
        dry_run=args.dry_run,
        health_url=args.health_url,
    )

