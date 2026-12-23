"""
Post-Deploy SLA Gate & Automated Rollback Orchestrator.

Validates a newly deployed inference endpoint before signing off a rollout:
1. Polls model readiness endpoint until HTTP 200 or timeout.
2. Executes warm-up requests followed by a configurable :predict burst.
3. Evaluates p95 latency (ms) and HTTP error rate (%) against strict SLAs.
4. Automatically rolls back MLflow @champion -> @previous-champion if an SLA
   breaches and --auto-rollback is enabled, writing an audit report to disk.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from src.utils.api_health_poller import poll_health
from src.utils.rollback_model import rollback_model_alias

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger("post_deploy_gate")

DEFAULT_PAYLOAD: dict[str, Any] = {
    "instances": [{"text": "The new production release is fast, accurate, and reliable."}]
}


def compute_percentile(values: list[float], percentile: float) -> float:
    """Compute nearest-rank percentile in milliseconds."""
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, math.ceil((percentile / 100.0) * len(ordered)) - 1)
    return round(ordered[idx], 3)


def evaluate_post_deploy_sla(
    endpoint_url: str,
    model_name: str = "sentiment-classifier",
    max_p95_ms: float = 150.0,
    max_error_rate: float = 1.0,
    num_requests: int = 30,
    warmup_requests: int = 3,
    readiness_retries: int = 10,
    readiness_delay_sec: float = 2.0,
    request_timeout_sec: float = 5.0,
    auto_rollback: bool = False,
    target_alias: str = "previous-champion",
    tracking_uri: str | None = None,
    report_path: str | Path = "artifacts/post_deploy_gate_report.json",
) -> tuple[bool, dict[str, Any]]:
    """Run readiness poll + predict SLA burst and trigger rollback on breach."""
    base_url = endpoint_url.rstrip("/")
    readiness_url = f"{base_url}/v1/models/{model_name}"
    predict_url = f"{base_url}/v1/models/{model_name}:predict"

    logger.info("Step 1/3: Polling readiness at %s", readiness_url)
    ready = poll_health(
        url=readiness_url,
        retries=readiness_retries,
        delay=readiness_delay_sec,
        timeout=request_timeout_sec,
    )

    latencies_ms: list[float] = []
    errors = 0
    failure_reasons: list[str] = []

    if not ready:
        failure_reasons.append(f"Readiness check failed after {readiness_retries} attempts at {readiness_url}")
    else:
        logger.info("Step 2/3: Running %d warm-up + %d benchmark requests against %s", warmup_requests, num_requests, predict_url)
        for _ in range(warmup_requests):
            try:
                requests.post(predict_url, json=DEFAULT_PAYLOAD, timeout=request_timeout_sec)
            except requests.RequestException:
                pass

        for idx in range(num_requests):
            start = time.perf_counter()
            try:
                resp = requests.post(predict_url, json=DEFAULT_PAYLOAD, timeout=request_timeout_sec)
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                latencies_ms.append(elapsed_ms)
                if resp.status_code != 200:
                    errors += 1
                    logger.warning("Request %d/%d returned HTTP %d", idx + 1, num_requests, resp.status_code)
            except requests.RequestException as exc:
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                latencies_ms.append(elapsed_ms)
                errors += 1
                logger.warning("Request %d/%d raised exception: %s", idx + 1, num_requests, exc)

    p50_ms = compute_percentile(latencies_ms, 50.0)
    p95_ms = compute_percentile(latencies_ms, 95.0)
    p99_ms = compute_percentile(latencies_ms, 99.0)
    error_rate_pct = round((errors / num_requests) * 100.0, 2) if ready and num_requests > 0 else 100.0

    if ready and p95_ms > max_p95_ms:
        failure_reasons.append(f"p95 latency {p95_ms:.2f}ms exceeded SLA ceiling {max_p95_ms:.2f}ms")
    if ready and error_rate_pct > max_error_rate:
        failure_reasons.append(f"Error rate {error_rate_pct:.2f}% exceeded SLA ceiling {max_error_rate:.2f}%")

    sla_passed = len(failure_reasons) == 0
    rollback_triggered = False
    rolled_back_to_version: str | None = None

    if sla_passed:
        logger.info(
            "PASS: Deployment meets production SLA (p50=%.2fms, p95=%.2fms <= %.2fms, errors=%.2f%% <= %.2f%%)",
            p50_ms,
            p95_ms,
            max_p95_ms,
            error_rate_pct,
            max_error_rate,
        )
    else:
        logger.error("CRITICAL: SLA breached — triggering automated rollback! Reasons: %s", "; ".join(failure_reasons))
        if auto_rollback:
            rollback_triggered = True
            result = rollback_model_alias(
                model_name=model_name,
                target_alias=target_alias,
                reason=f"Post-deploy SLA breach: {'; '.join(failure_reasons)}",
                tracking_uri=tracking_uri,
            )
            rolled_back_to_version = str(result.get("to_champion_version", result) if isinstance(result, dict) else result)
            logger.warning("Rollback complete: %s @champion reverted to version %s", model_name, rolled_back_to_version)

    report: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "endpoint_url": base_url,
        "model_name": model_name,
        "readiness_passed": ready,
        "total_requests": num_requests if ready else 0,
        "failed_requests": errors,
        "error_rate_pct": error_rate_pct,
        "max_error_rate_pct": max_error_rate,
        "p50_latency_ms": p50_ms,
        "p95_latency_ms": p95_ms,
        "p99_latency_ms": p99_ms,
        "max_p95_ms": max_p95_ms,
        "sla_passed": sla_passed,
        "auto_rollback_enabled": auto_rollback,
        "rollback_triggered": rollback_triggered,
        "rolled_back_to_version": rolled_back_to_version,
        "failure_reasons": failure_reasons,
    }

    out_path = Path(report_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    logger.info("Saved post-deploy gate report to %s", out_path)

    return sla_passed, report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Post-deploy SLA gate and automated MLflow alias rollback")
    parser.add_argument("--endpoint-url", default="http://localhost:8080", help="Base KServe/predictor URL")
    parser.add_argument("--model-name", default="sentiment-classifier", help="Model name in KServe & MLflow Registry")
    parser.add_argument("--max-p95-ms", type=float, default=150.0, help="Maximum allowed p95 latency in ms")
    parser.add_argument("--max-error-rate", type=float, default=1.0, help="Maximum allowed HTTP error percentage")
    parser.add_argument("--num-requests", type=int, default=30, help="Number of benchmark :predict requests")
    parser.add_argument("--warmup-requests", type=int, default=3, help="Number of unmeasured warm-up requests")
    parser.add_argument("--readiness-retries", type=int, default=10, help="Max readiness poll attempts")
    parser.add_argument("--auto-rollback", action="store_true", help="Automatically revert @champion on SLA breach")
    parser.add_argument("--target-alias", default="previous-champion", help="Fallback MLflow alias for rollback")
    parser.add_argument("--tracking-uri", default=None, help="Optional MLflow tracking URI override")
    parser.add_argument(
        "--report-path",
        default="artifacts/post_deploy_gate_report.json",
        help="Path to write JSON verification report",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    passed, _ = evaluate_post_deploy_sla(
        endpoint_url=args.endpoint_url,
        model_name=args.model_name,
        max_p95_ms=args.max_p95_ms,
        max_error_rate=args.max_error_rate,
        num_requests=args.num_requests,
        warmup_requests=args.warmup_requests,
        readiness_retries=args.readiness_retries,
        auto_rollback=args.auto_rollback,
        target_alias=args.target_alias,
        tracking_uri=args.tracking_uri,
        report_path=args.report_path,
    )
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

