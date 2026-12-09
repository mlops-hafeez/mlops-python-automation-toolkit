import argparse
import hashlib
import logging
import os
import sys
from pathlib import Path
import boto3
from boto3.exceptions import S3UploadFailedError
from botocore.exceptions import ClientError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hash in chunks so large model files don't exhaust RAM."""
    sha256_hash = hashlib.sha256()
    with file_path.open("rb") as f:
        for byte_block in iter(lambda: f.read(65536), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()

def upload_artifact(file_path: Path, bucket: str, model_name: str, version: str):
    if not file_path.is_file():
        logging.error(f"Local file does not exist: {file_path}")
        sys.exit(1)

    logging.info(f"Computing SHA-256 checksum for {file_path.name}...")
    file_hash = compute_sha256(file_path)
    logging.info(f"SHA-256: {file_hash}")

    s3_key = f"models/{model_name}/{version}/{file_path.name}"
    s3_client = boto3.client("s3", endpoint_url=os.getenv("S3_ENDPOINT_URL"))

    try:
        logging.info(f"Uploading {file_path} to s3://{bucket}/{s3_key}...")
        s3_client.upload_file(
            Filename=str(file_path),
            Bucket=bucket,
            Key=s3_key,
            ExtraArgs={"Metadata": {"sha256": file_hash}}
        )
        logging.info(f"Successfully uploaded artifact to s3://{bucket}/{s3_key}")
    except (ClientError, S3UploadFailedError) as e:
        logging.critical(f"S3 Upload Failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Upload versioned model artifact to S3 with SHA-256 metadata.")
    parser.add_argument("--file", required=True, type=Path, help="Path to local model file")
    parser.add_argument("--bucket", required=True, help="Target S3 bucket name")
    parser.add_argument("--model-name", required=True, help="Model name (e.g., fraud-detector)")
    parser.add_argument("--version", required=True, help="Model version (e.g., v1.0.2)")
    args = parser.parse_args()

    upload_artifact(args.file, args.bucket, args.model_name, args.version)

