import logging
import os
import sys
from pathlib import Path

# 1. Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

def validate_environment():
    model_name = os.getenv("MODEL_NAME")
    s3_bucket = os.getenv("S3_BUCKET")

    if not model_name or not s3_bucket:
        raise ValueError("Missing required environment variables: MODEL_NAME and S3_BUCKET must both be set.")

    logging.info(f"Environment validated: MODEL_NAME={model_name}, S3_BUCKET={s3_bucket}")

def validate_model_file(filepath: str):
    model_path = Path(filepath)
    try:
        if not model_path.is_file():
            raise FileNotFoundError(f"Model artifact not found at: {model_path.resolve()}")
        logging.info(f"Model artifact verified: {model_path.name}")
    except FileNotFoundError as err:
        logging.critical(f"Startup aborted: {err}")
        sys.exit(1)

if __name__ == "__main__":
    validate_environment()
    validate_model_file("model.safetensors")
    logging.info("All pre-flight checks passed. Ready to serve!")

