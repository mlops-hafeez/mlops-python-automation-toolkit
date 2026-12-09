import json

# 1. Mock inference logs
inference_logs = [
    {"request_id": "req-001", "model_name": "llama-3-8b", "status_code": 200, "latency_ms": 145},
    {"request_id": "req-002", "model_name": "llama-3-8b", "status_code": 500, "latency_ms": 980},
    {"request_id": "req-003", "model_name": "llama-3-8b", "status_code": 200, "latency_ms": 132},
    {"request_id": "req-004", "model_name": "mistral-7b", "status_code": 429, "latency_ms": 45},
    {"request_id": "req-005", "model_name": "mistral-7b", "status_code": 200, "latency_ms": 160},
    {"request_id": "req-006", "model_name": "mistral-7b", "status_code": 503, "latency_ms": 1200},
    {"request_id": "req-007", "model_name": "llama-3-8b", "status_code": 200, "latency_ms": 151},
]

# 2. Filter failed requests (status_code != 200)
failed_request_ids = []
for log in inference_logs:
    if log["status_code"] != 200:
        failed_request_ids.append(log["request_id"])

print(f"Failed Request IDs: {failed_request_ids}")

# 3. Calculate average latency of successful (200) requests using list comprehension
successful_latencies = [log["latency_ms"] for log in inference_logs if log["status_code"] == 200]
avg_latency = round(sum(successful_latencies) / len(successful_latencies), 2) if successful_latencies else 0.0

print(f"Average Latency (200 OK): {avg_latency} ms")

# 4. Save summary report to summary.json
summary_report = {
    "total_requests": len(inference_logs),
    "successful_count": len(successful_latencies),
    "failed_count": len(failed_request_ids),
    "failed_request_ids": failed_request_ids,
    "average_successful_latency_ms": avg_latency,
}

with open("summary.json", "w") as f:
    json.dump(summary_report, f, indent=4)

print("Saved summary report to summary.json")