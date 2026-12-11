import argparse
import json
import logging
import math
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

SINGLE_PAYLOAD = {
    "instances": [
        {"text": "KServe container startup is fast with baked weights."}
    ]
}

BATCH_4_PAYLOAD = {
    "instances": [
        {"text": "Autoscaling handled the morning traffic spike smoothly."},
        {"text": "Inference latency regressed after the tokenizer change."},
        {"text": "Readiness probes prevented traffic from hitting cold pods."},
        {"text": "Batching improved CPU utilization during peak load."},
    ]
}


def percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = math.ceil((pct / 100.0) * len(sorted_values)) - 1
    return sorted_values[max(0, min(idx, len(sorted_values) - 1))]


def send_request(session: requests.Session, url: str, payload: dict, timeout: float) -> tuple[bool, float]:
    start = time.perf_counter()
    try:
        response = session.post(url, json=payload, timeout=timeout)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return response.status_code == 200, elapsed_ms
    except requests.exceptions.RequestException:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return False, elapsed_ms


def run_benchmark(url: str, warmup: int, total_requests: int, timeout: float, output_path: Path):
    session = requests.Session()

    logging.info(f"Running {warmup} warm-up requests against {url}...")
    for i in range(warmup):
        payload = SINGLE_PAYLOAD if i % 2 == 0 else BATCH_4_PAYLOAD
        send_request(session, url, payload, timeout)

    latencies_ms: list[float] = []
    errors = 0
    single_count = 0
    batch_count = 0

    logging.info(f"Starting benchmark: {total_requests} mixed requests (single + batch-4)...")
    wall_start = time.perf_counter()

    for i in range(total_requests):
        if i % 2 == 0:
            payload = SINGLE_PAYLOAD
            single_count += 1
        else:
            payload = BATCH_4_PAYLOAD
            batch_count += 1

        ok, elapsed_ms = send_request(session, url, payload, timeout)
        if ok:
            latencies_ms.append(elapsed_ms)
        else:
            errors += 1

    wall_seconds = time.perf_counter() - wall_start
    latencies_ms.sort()

    error_rate_pct = round((errors / total_requests) * 100.0, 2) if total_requests else 0.0
    throughput_rps = round(total_requests / wall_seconds, 2) if wall_seconds > 0 else 0.0

    summary = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "endpoint_url": url,
        "runtime": "docker-cpu",
        "warmup_requests": warmup,
        "total_requests": total_requests,
        "payload_mix": {
            "single_instance": single_count,
            "batch_4_instances": batch_count,
        },
        "successful_requests": len(latencies_ms),
        "failed_requests": errors,
        "error_rate_pct": error_rate_pct,
        "wall_time_sec": round(wall_seconds, 2),
        "throughput_rps": throughput_rps,
        "latency_ms": {
            "mean": round(statistics.mean(latencies_ms), 2) if latencies_ms else 0.0,
            "p50": round(percentile(latencies_ms, 50), 2),
            "p95": round(percentile(latencies_ms, 95), 2),
            "p99": round(percentile(latencies_ms, 99), 2),
        },
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    logging.info("=== KServe Container Benchmark Summary ===")
    logging.info(f"Throughput : {summary['throughput_rps']} req/sec")
    logging.info(f"p50        : {summary['latency_ms']['p50']} ms")
    logging.info(f"p95        : {summary['latency_ms']['p95']} ms")
    logging.info(f"p99        : {summary['latency_ms']['p99']} ms")
    logging.info(f"Error Rate : {summary['error_rate_pct']}%")
    logging.info(f"Saved report to {output_path}")

    if not latencies_ms:
        sys.exit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Benchmark a KServe V1 prediction endpoint.")
    parser.add_argument(
        "--url",
        default="http://localhost:8080/v1/models/sentiment-classifier:predict",
        help="KServe V1 :predict endpoint URL",
    )
    parser.add_argument("--warmup", type=int, default=5, help="Unmeasured warm-up requests (default: 5)")
    parser.add_argument("--requests", type=int, default=100, help="Measured requests (default: 100)")
    parser.add_argument("--timeout", type=float, default=15.0, help="Per-request timeout in seconds")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/benchmarks/day06_kserve_cpu_baseline.json"),
        help="Output JSON path",
    )
    args = parser.parse_args()

    run_benchmark(args.url, args.warmup, args.requests, args.timeout, args.output)

