import argparse
import json
import logging
import math
import time
from datetime import datetime, timezone
from pathlib import Path
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

SAMPLE_TEXTS = [
    "Autoscaling handled the morning traffic spike smoothly.",
    "Inference latency regressed after the tokenizer change.",
    "Readiness probes prevented traffic from hitting cold pods.",
    "Batching improved CPU utilization during peak load.",
]

def percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = math.ceil((pct / 100.0) * len(sorted_values)) - 1
    return sorted_values[max(0, min(idx, len(sorted_values) - 1))]

def make_payload(batch_size: int) -> dict:
    return {
        "instances": [
            {"text": SAMPLE_TEXTS[i % len(SAMPLE_TEXTS)]}
            for i in range(batch_size)
        ]
    }

def sweep_batch_size(
    session: requests.Session,
    url: str,
    batch_size: int,
    total_texts: int,
    warmup: int,
    timeout: float,
) -> dict:
    payload = make_payload(batch_size)
    num_requests = max(1, math.ceil(total_texts / batch_size))
    actual_texts = num_requests * batch_size

    for _ in range(warmup):
        session.post(url, json=payload, timeout=timeout)

    latencies_ms: list[float] = []
    errors = 0

    wall_start = time.perf_counter()
    for _ in range(num_requests):
        req_start = time.perf_counter()
        try:
            res = session.post(url, json=payload, timeout=timeout)
            elapsed_ms = (time.perf_counter() - req_start) * 1000.0
            if res.status_code == 200:
                latencies_ms.append(elapsed_ms)
            else:
                errors += 1
        except requests.exceptions.RequestException:
            errors += 1
    wall_sec = time.perf_counter() - wall_start

    latencies_ms.sort()
    texts_per_sec = round(actual_texts / wall_sec, 2) if wall_sec > 0 else 0.0

    result = {
        "batch_size": batch_size,
        "requests": num_requests,
        "total_texts": actual_texts,
        "errors": errors,
        "wall_time_sec": round(wall_sec, 3),
        "texts_per_sec": texts_per_sec,
        "p50_ms": round(percentile(latencies_ms, 50), 2),
        "p95_ms": round(percentile(latencies_ms, 95), 2),
    }
    logging.info(
        f"batch={batch_size:<2} | reqs={num_requests:<2} | texts/sec={result['texts_per_sec']:<6} "
        f"| p50={result['p50_ms']} ms | p95={result['p95_ms']} ms"
    )
    return result

def main():
    parser = argparse.ArgumentParser(description="Compare throughput vs p95 across batch sizes.")
    parser.add_argument(
        "--url",
        default="http://localhost:8080/v1/models/sentiment-classifier:predict",
    )
    parser.add_argument("--batch-sizes", type=int, nargs="+", default=[1, 8, 16])
    parser.add_argument("--total-texts", type=int, default=64)
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/benchmarks/day07_batch_tradeoff.json"),
    )
    args = parser.parse_args()

    session = requests.Session()
    results = [
        sweep_batch_size(session, args.url, bs, args.total_texts, args.warmup, args.timeout)
        for bs in args.batch_sizes
    ]

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "endpoint_url": args.url,
        "target_texts_per_run": args.total_texts,
        "warmup_requests": args.warmup,
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    logging.info(f"Saved batch tradeoff report to {args.output}")

if __name__ == "__main__":
    main()

