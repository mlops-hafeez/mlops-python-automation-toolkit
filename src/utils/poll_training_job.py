import argparse
import logging
import os
import sys
import time
from unittest.mock import patch
import boto3
from botocore.exceptions import ClientError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

def setup_mock_training_job(sm_client, job_name: str):
    """Creates an in-memory SageMaker training job when --mock is enabled."""
    sm_client.create_training_job(
        TrainingJobName=job_name,
        AlgorithmSpecification={
            "TrainingImage": "https://amazonaws.com",
            "TrainingInputMode": "File"
        },
        RoleArn="arn:aws:iam::123456789012:role/SageMakerExecutionRole",
        OutputDataConfig={"S3OutputPath": "s3://mlops-registry/sagemaker-outputs/"},
        ResourceConfig={"InstanceType": "ml.g5.xlarge", "InstanceCount": 1, "VolumeSizeInGB": 50},
        StoppingCondition={"MaxRuntimeInSeconds": 3600}
    )

def poll_job(job_name: str, poll_interval: int, use_mock: bool = False):
    region = os.getenv("AWS_DEFAULT_REGION", "us-east-1")
    sm_client = boto3.client("sagemaker", region_name=region)

    if use_mock:
        setup_mock_training_job(sm_client, job_name)

    logging.info(f"Starting status poll for SageMaker training job: '{job_name}' (interval: {poll_interval}s)")

    while True:
        try:
            response = sm_client.describe_training_job(TrainingJobName=job_name)
        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            logging.critical(f"AWS ClientError ({error_code}): {e.response['Error']['Message']}")
            sys.exit(1)

        status = response["TrainingJobStatus"]
        secondary_status = response.get("SecondaryStatus", "N/A")
        logging.info(f"Job '{job_name}' | Status: {status} | SecondaryStatus: {secondary_status}")

        if status == "Completed":
            artifact_uri = response.get("ModelArtifacts", {}).get("S3ModelArtifacts", "N/A")
            logging.info(f"Training completed! Model artifact URI: {artifact_uri}")
            sys.exit(0)

        if status in ("Failed", "Stopped"):
            failure_reason = response.get("FailureReason", "No failure reason provided.")
            logging.error(f"Training terminated with status '{status}'. Reason: {failure_reason}")
            sys.exit(1)

        time.sleep(poll_interval)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Poll an AWS SageMaker training job until completion.")
    parser.add_argument("--job-name", required=True, help="SageMaker TrainingJobName")
    parser.add_argument("--poll-interval", type=int, default=15, help="Polling interval in seconds (default: 15)")
    parser.add_argument("--mock", action="store_true", help="Run against in-memory moto SageMaker mock")
    parser.add_argument("--mock-fail", action="store_true", help="Simulate a Failed job in mock mode")
    args = parser.parse_args()

    if args.mock:
        from moto import mock_aws
        os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
        os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
        with mock_aws():
            if args.mock_fail:
                failed_payload = {
                    "TrainingJobStatus": "Failed",
                    "SecondaryStatus": "Stopped",
                    "FailureReason": "AlgorithmError: CUDA out of memory on ml.g5.xlarge"
                }
                with patch("botocore.client.BaseClient._make_api_call", return_value=failed_payload):
                    poll_job(args.job_name, args.poll_interval, use_mock=False)
            else:
                poll_job(args.job_name, args.poll_interval, use_mock=True)
    else:
        poll_job(args.job_name, args.poll_interval)

