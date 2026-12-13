FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/app/.cache/huggingface \
    MODEL_NAME="distilbert-base-uncased-finetuned-sst-2-english" \
    MODEL_VERSION="distilbert-sst2-v1.0.0"

WORKDIR /app

COPY serving/requirements.txt .
RUN pip install --no-cache-dir \
    --extra-index-url https://pytorch.org \
    -r requirements.txt

RUN python -c "from transformers import pipeline; pipeline('sentiment-analysis', model='${MODEL_NAME}')"

COPY src/ /app/src/
COPY serving/ /app/serving/

RUN useradd -m mlops && chown -R mlops:mlops /app
USER mlops

EXPOSE 8080
ENTRYPOINT ["python", "-m", "serving.kserve_model"]

