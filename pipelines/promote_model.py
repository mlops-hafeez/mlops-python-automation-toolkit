import argparse
import logging
import os
import sys
from pathlib import Path
import boto3
from boto3.exceptions import S3UploadFailedError
from botocore.exceptions import ClientError
import joblib
import mlflow
from mlflow.tracking import MlflowClient
import mlflow.sklearn
from src.utils.upload_model_artifact import compute_sha256

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

def promote_and_publish(
    model_path: Path,
    bucket: str,
    model_name: str,
    model_version: str,
    f1_score: float,
    alias: str = "champion",
) -> dict:
    if not model_path.is_file():
        logging.critical(f"Model artifact not found at: {model_path}")
        sys.exit(1)

    # 1. Compute SHA-256 checksum (reusing Day 02 utility)
    file_hash = compute_sha256(model_path)
    logging.info(f"Computed SHA-256 for '{model_path.name}': {file_hash}")

    # 2. Upload versioned model artifact to S3 / MinIO with checksum + F1 metadata
    s3_key = f"models/{model_name}/{model_version}/model.joblib"
    s3_client = boto3.client("s3", endpoint_url=os.getenv("S3_ENDPOINT_URL"))

    try:
        logging.info(f"Uploading {model_path} -> s3://{bucket}/{s3_key}...")
        s3_client.upload_file(
            Filename=str(model_path),
            Bucket=bucket,
            Key=s3_key,
            ExtraArgs={
                "Metadata": {
                    "sha256": file_hash,
                    "f1_score": str(f1_score),
                }
            },
        )
        logging.info(f"S3 upload complete: s3://{bucket}/{s3_key}")
    except (ClientError, S3UploadFailedError) as e:
        logging.critical(f"S3 Upload Failed: {e}")
        sys.exit(1)

    # 3. Register model in MLflow Model Registry & assign @champion alias
    tracking_uri = os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(f"{model_name}-promotion")

    loaded_model = joblib.load(model_path)

    with mlflow.start_run(run_name=f"promote-{model_version}") as run:
        mlflow.log_param("model_version", model_version)
        mlflow.log_param("s3_uri", f"s3://{bucket}/{s3_key}")
        mlflow.log_metric("f1_score", float(f1_score))
        mlflow.set_tag("sha256", file_hash)
        mlflow.set_tag("promoted_alias", alias)

        model_info = mlflow.sklearn.log_model(sk_model=loaded_model, artifact_path="model")
        mv = mlflow.register_model(model_uri=model_info.model_uri, name=model_name)

        client = MlflowClient()
        client.set_registered_model_alias(
            name=model_name,
            alias=alias,
            version=mv.version,
        )
        logging.info(
            f"MLflow Registry updated: '{model_name}' version={mv.version} aliased as '@{alias}'."
        )

    return {
        "s3_uri": f"s3://{bucket}/{s3_key}",
        "sha256": file_hash,
        "mlflow_run_id": run.info.run_id,
        "registered_version": str(mv.version),
        "alias": alias,
    }

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Publish model artifact to S3 and promote in MLflow.")
    parser.add_argument("--model-path", required=True, type=Path)
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--model-name", default="sentiment-classifier")
    parser.add_argument("--version", required=True)
    parser.add_argument("--f1-score", required=True, type=float)
    parser.add_argument("--alias", default="champion")
    args = parser.parse_args()

    promote_and_publish(
        model_path=args.model_path,
        bucket=args.bucket,
        model_name=args.model_name,
        model_version=args.version,
        f1_score=args.f1_score,
        alias=args.alias,
    )

