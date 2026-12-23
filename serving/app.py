import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from serving.metrics import record_prediction_metrics
from serving.model_loader import LoadedModelWrapper, load_active_model
from serving.schemas import (
    BatchPredictRequest,
    BatchPredictResponse,
    PredictRequest,
    PredictResponse,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

MODEL_NAME = "sentiment-classifier"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load active model once on startup via model_loader and release on shutdown."""
    logging.info("Loading active sentiment model into memory...")
    start_load = time.perf_counter()
    wrapper = load_active_model()
    load_time = time.perf_counter() - start_load

    app.state.model_wrapper = wrapper
    logging.info(
        f"Model '{wrapper.resolved_version}' loaded in {load_time:.2f}s (source={wrapper.model_source})."
    )

    yield

    logging.info("Shutting down inference service and releasing model resources...")
    app.state.model_wrapper = None


app = FastAPI(
    title="MLOps Sentiment Inference Service",
    description="Production FastAPI wrapper supporting HuggingFace, MLflow @champion, and verified S3 artifacts.",
    version="1.1.0",
    lifespan=lifespan,
)


def _get_wrapper(request: Request) -> LoadedModelWrapper:
    wrapper = getattr(request.app.state, "model_wrapper", None)
    if wrapper is None:
        raise HTTPException(status_code=503, detail="Model not loaded")
    return wrapper


@app.get("/health", tags=["Kubernetes Probes"])
def liveness_probe():
    """Kubernetes Liveness Probe: confirms the web server process is alive."""
    return {"status": "alive"}


@app.get("/ready", tags=["Kubernetes Probes"])
def readiness_probe(request: Request):
    """Kubernetes Readiness Probe: confirms model weights are loaded before routing traffic."""
    wrapper = _get_wrapper(request)
    return {"status": "ready", "model_version": wrapper.resolved_version}


@app.get("/metrics", tags=["Observability"])
def prometheus_metrics():
    """Prometheus scrape endpoint exposing custom ML latency, throughput, class skew, and confidence metrics."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/v1/models/sentiment-classifier/metadata", tags=["Model Metadata"])
@app.get("/model-info", tags=["Model Metadata"])
def model_metadata(request: Request):
    """Expose active model source, resolved registry version, and SHA-256 verification status."""
    wrapper = _get_wrapper(request)
    return wrapper.metadata()


@app.post("/predict", response_model=PredictResponse, tags=["Inference"])
def predict(payload: PredictRequest, request: Request):
    wrapper = _get_wrapper(request)
    req_id = payload.request_id or str(uuid.uuid4())
    start_time = time.perf_counter()

    try:
        prediction = wrapper.predict_texts([payload.text])[0]
        elapsed_sec = time.perf_counter() - start_time
        record_prediction_metrics(
            model_name=MODEL_NAME,
            model_version=wrapper.resolved_version,
            elapsed_seconds=elapsed_sec,
            predictions=[prediction],
            success=True,
        )
    except Exception:
        elapsed_sec = time.perf_counter() - start_time
        record_prediction_metrics(
            model_name=MODEL_NAME,
            model_version=wrapper.resolved_version,
            elapsed_seconds=elapsed_sec,
            success=False,
        )
        raise

    latency_ms = round(elapsed_sec * 1000.0, 2)
    logging.info(
        f"Inference | request_id={req_id} | version={wrapper.resolved_version} "
        f"| text_length={len(payload.text)} | label={prediction['label']} | latency_ms={latency_ms}"
    )

    return PredictResponse(
        request_id=req_id,
        label=prediction["label"],
        score=round(float(prediction["score"]), 4),
        model_version=wrapper.resolved_version,
        latency_ms=latency_ms,
    )


@app.post("/predict/batch", response_model=BatchPredictResponse, tags=["Inference"])
def predict_batch(payload: BatchPredictRequest, request: Request):
    wrapper = _get_wrapper(request)
    batch_id = payload.request_id or str(uuid.uuid4())
    start_time = time.perf_counter()

    try:
        raw_predictions = wrapper.predict_texts(payload.texts)
        elapsed_sec = time.perf_counter() - start_time
        record_prediction_metrics(
            model_name=MODEL_NAME,
            model_version=wrapper.resolved_version,
            elapsed_seconds=elapsed_sec,
            predictions=raw_predictions,
            success=True,
        )
    except Exception:
        elapsed_sec = time.perf_counter() - start_time
        record_prediction_metrics(
            model_name=MODEL_NAME,
            model_version=wrapper.resolved_version,
            elapsed_seconds=elapsed_sec,
            success=False,
        )
        raise

    batch_latency_ms = round(elapsed_sec * 1000.0, 2)
    per_item_latency_ms = round(batch_latency_ms / len(payload.texts), 2)

    results = [
        PredictResponse(
            request_id=f"{batch_id}-{idx}",
            label=pred["label"],
            score=round(float(pred["score"]), 4),
            model_version=wrapper.resolved_version,
            latency_ms=per_item_latency_ms,
        )
        for idx, pred in enumerate(raw_predictions)
    ]

    logging.info(
        f"Batch Inference | request_id={batch_id} | version={wrapper.resolved_version} "
        f"| batch_size={len(payload.texts)} | batch_latency_ms={batch_latency_ms}"
    )

    return BatchPredictResponse(
        request_id=batch_id,
        results=results,
        total_items=len(results),
        batch_latency_ms=batch_latency_ms,
    )

