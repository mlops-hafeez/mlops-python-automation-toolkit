FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/app/.cache/huggingface \
    HF_HUB_DISABLE_XET=1 \
    MODEL_NAME="distilbert-base-uncased-finetuned-sst-2-english" \
    MODEL_VERSION="distilbert-sst2-v1.0.0"

WORKDIR /app

COPY serving/requirements.txt .
RUN pip install --no-cache-dir --default-timeout=100 \
    --extra-index-url https://download.pytorch.org/whl/cpu \
    -r requirements.txt

RUN python -c "from transformers import pipeline; pipeline('sentiment-analysis', model='${MODEL_NAME}')"

COPY src/ /app/src/
COPY serving/ /app/serving/

RUN useradd -m mlops && chown -R mlops:mlops /app
USER mlops

EXPOSE 8080
ENTRYPOINT ["python", "-m", "serving.kserve_model"]

