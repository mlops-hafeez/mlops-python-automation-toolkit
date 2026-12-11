FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/app/.cache/huggingface \
    MODEL_NAME="distilbert-base-uncased-finetuned-sst-2-english" \
    MODEL_VERSION="distilbert-sst2-v1.0.0"

WORKDIR /app

# Install CPU-only PyTorch first to maximize Docker layer cache hits
## RUN pip install --no-cache-dir torch --index-url https://pytorch.org

RUN URL="https://download.""pytorch.org/whl/cpu" && pip install --no-cache-dir torch --index-url "$URL"

# Install serving dependencies
RUN pip install --no-cache-dir kserve fastapi "uvicorn[standard]" pydantic transformers

# Bake HuggingFace weights into the image layer for fast pod startup
RUN python -c "from transformers import pipeline; pipeline('sentiment-analysis', model='${MODEL_NAME}')"

# Copy application packages
COPY src/ /app/src/
COPY serving/ /app/serving/

# Run as non-root user (chown covers /app/.cache/huggingface too)
RUN useradd -m mlops && chown -R mlops:mlops /app
USER mlops

EXPOSE 8080
ENTRYPOINT ["python", "-m", "serving.kserve_model"]

