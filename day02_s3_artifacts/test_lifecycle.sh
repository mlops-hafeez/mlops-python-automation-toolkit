#!/usr/bin/env bash
set -euo pipefail

# Configuration
BUCKET="mlops-registry"
MODEL_NAME="resnet"
VERSION="v1"
PREFIX="models/${MODEL_NAME}/${VERSION}/"
KEEP_LATEST=3

# Ensure local dummy files are cleaned up on exit (even if a command fails)
cleanup_local() {
  rm -f ckpt_*.pt
}
trap cleanup_local EXIT

echo "=== 1. Uploading 5 dummy checkpoints (1s apart) ==="
for i in {1..5}; do
  FILE="ckpt_${i}.pt"
  echo "checkpoint-${i}" > "$FILE"
  echo "Uploading ${FILE}..."
  python upload_model_artifact.py \
    --file "$FILE" \
    --bucket "$BUCKET" \
    --model-name "$MODEL_NAME" \
    --version "$VERSION"
  sleep 1
done

echo ""
echo "=== 2. Previewing deletions with --dry-run (Keeping latest ${KEEP_LATEST}) ==="
python cleanup_old_checkpoints.py \
  --bucket "$BUCKET" \
  --prefix "$PREFIX" \
  --keep-latest "$KEEP_LATEST" \
  --dry-run

echo ""
echo "=== 3. Deleting oldest checkpoints ==="
python cleanup_old_checkpoints.py \
  --bucket "$BUCKET" \
  --prefix "$PREFIX" \
  --keep-latest "$KEEP_LATEST"

echo ""
echo "=== 4. Verifying idempotency (Should output 'Nothing to delete.') ==="
python cleanup_old_checkpoints.py \
  --bucket "$BUCKET" \
  --prefix "$PREFIX" \
  --keep-latest "$KEEP_LATEST"

echo ""
echo "Lifecycle test completed successfully!"

