import argparse
import logging
import math
import os
import statistics
import sys
import time
from pathlib import Path
import boto3
from botocore.exceptions import ClientError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

def percentile(sorted_data: list[float], pct: float) -> float:
    """Compute exact nearest-rank percentile from a sorted list of floats."""
    if not sorted_data:
        return 0.0
    idx = math.ceil((pct / 100.0) * len(sorted_data)) - 1
    return sorted_data[max(0, min(idx, len(sorted_data) - 1))]

def setup_mock_endpoint(region: str, endpoint_name: str):
    """Creates an in-memory SageMaker model, endpoint config, and endpoint for moto."""
    sm = boto3.client("sagemaker", region_name=region)
    sm.create_model(
        ModelName=f"{endpoint_name}-model",
        PrimaryContainer={
            "Image": "https://amazonaws.com",
            "ModelDataUrl": "s3://mlops-registry/models/llama-3/v1.0.0/model.tar.gz"
        },
        ExecutionRoleArn="arn:aws:iam::123456789012:role/SageMakerExecutionRole"
    )
    sm.create_endpoint_config(
        EndpointConfigName=f"{endpoint_name}-config",
        ProductionVariants=[{
            "VariantName": "AllTraffic",
            "ModelName": f"{endpoint_name}-model",
            "InitialInstanceCount": 1,
            "InstanceType": "ml.m5.large"
        }]
    )
    sm.create_endpoint(
        EndpointName=endpoint_name,
        EndpointConfigName=f"{endpoint_name}-config"
    )

def run_benchmark(endpoint_name: str, payload_file: Path, num_requests: int, use_mock: bool = False):
    if not payload_file.is_file():
        logging.error(f"Payload file not found: {payload_file}")
        sys.exit(1)

    payload_bytes = payload_file.read_bytes()
    region = os.getenv("AWS_DEFAULT_REGION", "us-east-1")

    if use_mock:
        setup_mock_endpoint(region, endpoint_name)

    runtime_client = boto3.client("sagemaker-runtime", region_name=region)
    latencies_ms: list[float] = []

    logging.info(f"Benchmarking endpoint '{endpoint_name}' with {num_requests} requests...")

    for i in range(1, num_requests + 1):
        start_time = time.perf_counter()
        try:
            response = runtime_client.invoke_endpoint(
                EndpointName=endpoint_name,
                ContentType="application/json",
                Body=payload_bytes
            )
            # Read response stream to include full payload transfer time
            _ = response["Body"].read()
        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            logging.critical(f"Request {i}/{num_requests} failed ({error_code}): {e.response['Error']['Message']}")
            sys.exit(1)

        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        latencies_ms.append(elapsed_ms)

    latencies_ms.sort()
    p50 = percentile(latencies_ms, 50)
    p95 = percentile(latencies_ms, 95)
    p99 = percentile(latencies_ms, 99)
    avg = statistics.mean(latencies_ms)

    logging.info("=== Inference Latency Benchmark Summary ===")
    logging.info(f"Total Requests : {num_requests}")
    logging.info(f"Mean Latency   : {avg:.2f} ms")
    logging.info(f"p50  Latency   : {p50:.2f} ms")
    logging.info(f"p95  Latency   : {p95:.2f} ms")
    logging.info(f"p99  Latency   : {p99:.2f} ms")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Benchmark p50/p95/p99 inference latency of a SageMaker endpoint.")
    parser.add_argument("--endpoint-name", required=True, help="SageMaker EndpointName")
    parser.add_argument("--payload-file", required=True, type=Path, help="Path to JSON inference payload")
    parser.add_argument("--requests", type=int, default=20, help="Number of sequential requests (default: 20)")
    parser.add_argument("--mock", action="store_true", help="Run against in-memory moto SageMaker endpoint")
    args = parser.parse_args()

    if args.mock:
        from moto import mock_aws
        os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
        os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
        with mock_aws():
            run_benchmark(args.endpoint_name, args.payload_file, args.requests, use_mock=True)
    else:
        run_benchmark(args.endpoint_name, args.payload_file, args.requests)

