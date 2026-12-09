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

def get_md5(file_path: Path) -> str:
    """Compute MD5 to compare against single-part S3 ETags."""
    md5 = hashlib.md5()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            md5.update(chunk)
    return md5.hexdigest()

def list_existing_s3_objects(s3_client, bucket: str, prefix: str) -> dict:
    """Use a Paginator to retrieve all objects under prefix (handles >1,000 objects)."""
    existing = {}
    paginator = s3_client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            existing[obj["Key"]] = {
                "Size": obj["Size"],
                "ETag": obj["ETag"].strip('"')
            }
    return existing

def sync_directory(local_dir: Path, bucket: str, prefix: str):
    if not local_dir.is_dir():
        logging.error(f"Local directory not found: {local_dir}")
        sys.exit(1)

    s3_client = boto3.client("s3", endpoint_url=os.getenv("S3_ENDPOINT_URL"))
    clean_prefix = prefix.strip("/")

    try:
        logging.info(f"Fetching existing object index from s3://{bucket}/{clean_prefix}...")
        s3_objects = list_existing_s3_objects(s3_client, bucket, clean_prefix)

        uploaded_count = 0
        skipped_count = 0

        for local_file in local_dir.rglob("*"):
            if not local_file.is_file():
                continue

            rel_path = local_file.relative_to(local_dir).as_posix()
            s3_key = f"{clean_prefix}/{rel_path}" if clean_prefix else rel_path
            local_size = local_file.stat().st_size

            # Check if file exists in S3 with identical size and MD5 ETag
            if s3_key in s3_objects:
                remote_meta = s3_objects[s3_key]
                if remote_meta["Size"] == local_size and remote_meta["ETag"] == get_md5(local_file):
                    logging.info(f"SKIPPED (unchanged): {s3_key}")
                    skipped_count += 1
                    continue

            logging.info(f"UPLOADING (new/modified): {s3_key}")
            s3_client.upload_file(str(local_file), bucket, s3_key)
            uploaded_count += 1

        logging.info(f"Sync complete! Uploaded: {uploaded_count} | Skipped: {skipped_count}")

    except (ClientError, S3UploadFailedError) as e:
        logging.critical(f"S3 Sync Failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Incrementally sync a local dataset directory to S3.")
    parser.add_argument("--local-dir", required=True, type=Path, help="Local dataset directory")
    parser.add_argument("--bucket", required=True, help="Target S3 bucket")
    parser.add_argument("--prefix", required=True, help="Target S3 key prefix (e.g., datasets/v1)")
    args = parser.parse_args()

    sync_directory(args.local_dir, args.bucket, args.prefix)

