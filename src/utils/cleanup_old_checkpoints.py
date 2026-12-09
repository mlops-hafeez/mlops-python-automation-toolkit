import argparse
import logging
import os
import sys
import boto3
from botocore.exceptions import ClientError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

def cleanup_checkpoints(bucket: str, prefix: str, keep_latest: int, dry_run: bool):
    s3_client = boto3.client("s3", endpoint_url=os.getenv("S3_ENDPOINT_URL"))

    try:
        # 1. Paginate through all checkpoints under prefix
        paginator = s3_client.get_paginator("list_objects_v2")
        all_objects = []
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            all_objects.extend(page.get("Contents", []))

        if not all_objects:
            logging.info(f"No checkpoints found under s3://{bucket}/{prefix}")
            return

        # 2. Sort descending by LastModified (newest first)
        sorted_objects = sorted(all_objects, key=lambda x: x["LastModified"], reverse=True)

        to_keep = sorted_objects[:keep_latest]
        to_delete = sorted_objects[keep_latest:]

        logging.info(f"Total checkpoints found: {len(sorted_objects)} | Keeping latest: {len(to_keep)}")
        for obj in to_keep:
            logging.info(f"  [KEEP]   {obj['Key']} (Modified: {obj['LastModified']})")

        if not to_delete:
            logging.info("Nothing to delete.")
            return

        if dry_run:
            logging.warning("DRY-RUN MODE ENABLED: The following objects would be deleted:")
            for obj in to_delete:
                logging.warning(f"  [DRY-RUN DELETE] {obj['Key']} (Modified: {obj['LastModified']})")
            return

        # 3. Batch delete in chunks of 1,000 (S3 delete_objects API limit)
        for i in range(0, len(to_delete), 1000):
            batch = [{"Key": obj["Key"]} for obj in to_delete[i:i + 1000]]
            response = s3_client.delete_objects(Bucket=bucket, Delete={"Objects": batch})
            deleted = response.get("Deleted", [])
            logging.info(f"Batch deleted {len(deleted)} old checkpoint(s).")

    except ClientError as e:
        logging.critical(f"S3 ClientError: {e.response['Error']['Message']}")
        sys.exit(1)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Retain only the latest N model checkpoints in S3.")
    parser.add_argument("--bucket", required=True, help="Target S3 bucket")
    parser.add_argument("--prefix", required=True, help="Checkpoint prefix (e.g., models/resnet/v1/)")
    parser.add_argument("--keep-latest", type=int, default=3, help="Number of recent checkpoints to keep (default: 3)")
    parser.add_argument("--dry-run", action="store_true", help="Preview deletions without deleting files")
    args = parser.parse_args()

    cleanup_checkpoints(args.bucket, args.prefix, args.keep_latest, args.dry_run)

