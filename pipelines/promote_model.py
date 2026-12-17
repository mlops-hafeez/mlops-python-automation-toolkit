import argparse
import logging
import os
from pathlib import Path
import sys
import boto3
from boto3.exceptions import S3UploadFailedError
from botocore.exceptions import ClientError
import joblib
import mlflow
import mlflow.sklearn
from mlflow.tracking import MlflowClient
from pipelines.compare_models import compare_and_promote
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
    golden_csv: Path = Path("data/sample/sentiment_eval.csv"),
    report_path: Path = Path("artifacts/champion_challenger_report.json"),
) -> dict:
    if not model_path.is_file():
        logging.critical(f"Model artifact not found at: {model_path}")
        sys.exit(1)

    # 1. Compute SHA-256 checksum
    file_hash = compute_sha256(model_path)
    logging.info(f"Computed SHA-256 for '{model_path.name}': {file_hash}")

    # 2. Upload versioned model artifact to S3 / MinIO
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

    # 3. Register candidate as @challenger in MLflow Model Registry
    tracking_uri = os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(f"{model_name}-promotion")

    loaded_model = joblib.load(model_path)

    with mlflow.start_run(run_name=f"candidate-{model_version}") as run:
        mlflow.log_param("model_version", model_version)
        mlflow.log_param("s3_uri", f"s3://{bucket}/{s3_key}")
        mlflow.log_metric("f1_score", float(f1_score))
        mlflow.set_tag("sha256", file_hash)

        model_info = mlflow.sklearn.log_model(sk_model=loaded_model, artifact_path="model")
        mv = mlflow.register_model(model_uri=model_info.model_uri, name=model_name)

        client = MlflowClient(tracking_uri=tracking_uri)
        client.set_registered_model_alias(
            name=model_name,
            alias="challenger",
            version=mv.version,
        )
        logging.info(f"Registered '{model_name}' version={mv.version} with alias '@challenger'.")

    # 4. Run Champion-vs-Challenger evaluation gate to decide @champion promotion
    promoted = compare_and_promote(
        model_name=model_name,
        golden_csv=golden_csv,
        report_path=report_path,
        tracking_uri=tracking_uri,
    )

    return {
        "s3_uri": f"s3://{bucket}/{s3_key}",
        "sha256": file_hash,
        "mlflow_run_id": run.info.run_id,
        "candidate_version": str(mv.version),
        "promoted_to_champion": promoted,
    }

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Publish candidate to S3, register @challenger, and run gate.")
    parser.add_argument("--model-path", required=True, type=Path)
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--model-name", default="sentiment-classifier")
    parser.add_argument("--version", required=True)
    parser.add_argument("--f1-score", required=True, type=float)
    parser.add_argument("--golden-csv", type=Path, default=Path("data/sample/sentiment_eval.csv"))
    parser.add_argument("--report-path", type=Path, default=Path("artifacts/champion_challenger_report.json"))
    args = parser.parse_args()

    result = promote_and_publish(
        model_path=args.model_path,
        bucket=args.bucket,
        model_name=args.model_name,
        model_version=args.version,
        f1_score=args.f1_score,
        golden_csv=args.golden_csv,
        report_path=args.report_path,
    )
    sys.exit(0 if result["promoted_to_champion"] else 1)

