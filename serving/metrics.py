"""
Low-cardinality Prometheus ML metrics registry for model inference observability.

Exposes:
- mlops_inference_requests_total (Counter): Request throughput & error rates.
- mlops_inference_latency_seconds (Histogram): Sub-100ms-tuned latency buckets for p95/p99 SLAs.
- mlops_prediction_class_total (Counter): Real-time predicted class distribution (label skew).
- mlops_prediction_confidence (Histogram): Softmax confidence distribution to detect silent drift.
"""

from __future__ import annotations

from prometheus_client import Counter, Histogram

MODEL_REQUEST_COUNT = Counter(
    name="mlops_inference_requests_total",
    documentation="Total number of inference requests processed by the model endpoint",
    labelnames=["model_name", "model_version", "status"],
)

MODEL_INFERENCE_LATENCY = Histogram(
    name="mlops_inference_latency_seconds",
    documentation="End-to-end model inference latency in seconds",
    labelnames=["model_name", "model_version"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)

MODEL_PREDICTION_CLASS_COUNT = Counter(
    name="mlops_prediction_class_total",
    documentation="Count of predicted classes emitted by the model to detect real-time label skew",
    labelnames=["model_name", "model_version", "predicted_label"],
)

MODEL_CONFIDENCE_HISTOGRAM = Histogram(
    name="mlops_prediction_confidence",
    documentation="Distribution of top-class prediction confidence scores",
    labelnames=["model_name", "model_version"],
    buckets=(0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99, 1.0),
)


def record_prediction_metrics(
    model_name: str,
    model_version: str,
    elapsed_seconds: float,
    predictions: list[dict] | None = None,
    success: bool = True,
) -> None:
    """Record latency, request status, predicted class counts, and confidence scores."""
    status = "success" if success else "error"
    MODEL_REQUEST_COUNT.labels(
        model_name=model_name,
        model_version=model_version,
        status=status,
    ).inc()

    MODEL_INFERENCE_LATENCY.labels(
        model_name=model_name,
        model_version=model_version,
    ).observe(max(0.0, elapsed_seconds))

    if success and predictions:
        for item in predictions:
            label = str(item.get("label", "UNKNOWN"))
            score = float(item.get("score", 0.0))
            MODEL_PREDICTION_CLASS_COUNT.labels(
                model_name=model_name,
                model_version=model_version,
                predicted_label=label,
            ).inc()
            MODEL_CONFIDENCE_HISTOGRAM.labels(
                model_name=model_name,
                model_version=model_version,
            ).observe(score)

