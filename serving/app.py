import logging
import time
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from transformers import pipeline
from serving.schemas import (
    BatchPredictRequest,
    BatchPredictResponse,
    PredictRequest,
    PredictResponse,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

MODEL_NAME = "distilbert-base-uncased-finetuned-sst-2-english"
MODEL_VERSION = "distilbert-sst2-v1.0.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load model weights once on startup and release resources on shutdown."""
    logging.info(f"Loading HuggingFace model '{MODEL_NAME}' into memory...")
    start_load = time.perf_counter()
    app.state.classifier = pipeline("sentiment-analysis", model=MODEL_NAME)
    load_time = time.perf_counter() - start_load
    logging.info(f"Model '{MODEL_NAME}' loaded successfully in {load_time:.2f}s.")

    yield

    logging.info("Shutting down inference service and releasing model resources...")
    app.state.classifier = None


app = FastAPI(
    title="MLOps Sentiment Inference Service",
    description="Production FastAPI wrapper around HuggingFace DistilBERT with K8s probes.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health", tags=["Kubernetes Probes"])
def liveness_probe():
    """Kubernetes Liveness Probe: confirms the web server process is alive."""
    return {"status": "alive"}


@app.get("/ready", tags=["Kubernetes Probes"])
def readiness_probe(request: Request):
    """Kubernetes Readiness Probe: confirms model weights are loaded before routing traffic."""
    classifier = getattr(request.app.state, "classifier", None)
    if classifier is None:
        raise HTTPException(status_code=503, detail="Model not loaded")
    return {"status": "ready", "model_version": MODEL_VERSION}


@app.post("/predict", response_model=PredictResponse, tags=["Inference"])
def predict(payload: PredictRequest, request: Request):
    classifier = getattr(request.app.state, "classifier", None)
    if classifier is None:
        raise HTTPException(status_code=503, detail="Model not loaded")

    req_id = payload.request_id or str(uuid.uuid4())
    start_time = time.perf_counter()

    prediction = classifier(payload.text)[0]
    latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

    # Privacy-safe structured log (never log raw user text/PII in production)
    logging.info(
        f"Inference | request_id={req_id} | text_length={len(payload.text)} "
        f"| label={prediction['label']} | latency_ms={latency_ms}"
    )

    return PredictResponse(
        request_id=req_id,
        label=prediction["label"],
        score=round(float(prediction["score"]), 4),
        model_version=MODEL_VERSION,
        latency_ms=latency_ms,
    )


@app.post("/predict/batch", response_model=BatchPredictResponse, tags=["Inference"])
def predict_batch(payload: BatchPredictRequest, request: Request):
    classifier = getattr(request.app.state, "classifier", None)
    if classifier is None:
        raise HTTPException(status_code=503, detail="Model not loaded")

    batch_id = payload.request_id or str(uuid.uuid4())
    start_time = time.perf_counter()

    raw_predictions = classifier(payload.texts)
    batch_latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
    per_item_latency_ms = round(batch_latency_ms / len(payload.texts), 2)

    results = [
        PredictResponse(
            request_id=f"{batch_id}-{idx}",
            label=pred["label"],
            score=round(float(pred["score"]), 4),
            model_version=MODEL_VERSION,
            latency_ms=per_item_latency_ms,
        )
        for idx, pred in enumerate(raw_predictions)
    ]

    logging.info(
        f"Batch Inference | request_id={batch_id} | batch_size={len(payload.texts)} "
        f"| batch_latency_ms={batch_latency_ms}"
    )

    return BatchPredictResponse(
        request_id=batch_id,
        results=results,
        total_items=len(results),
        batch_latency_ms=batch_latency_ms,
    )

