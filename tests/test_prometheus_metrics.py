"""Tests for custom Prometheus ML metrics and GET /metrics exposition endpoint."""

from __future__ import annotations

from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from serving.app import app


def test_metrics_endpoint_exposes_custom_ml_metrics() -> None:
    """Firing /predict and /predict/batch populates Prometheus counters and histograms at /metrics."""
    mock_wrapper = MagicMock()
    mock_wrapper.resolved_version = "distilbert-sst2-v1.1.0"
    mock_wrapper.model_source = "huggingface"
    mock_wrapper.predict_texts.side_effect = [
        [{"label": "POSITIVE", "score": 0.985}],
        [{"label": "POSITIVE", "score": 0.972}],
        [{"label": "POSITIVE", "score": 0.961}],
        [{"label": "POSITIVE", "score": 0.990}],
        [{"label": "POSITIVE", "score": 0.954}],
        [
            {"label": "POSITIVE", "score": 0.940},
            {"label": "NEGATIVE", "score": 0.880},
        ],
    ]

    app.state.model_wrapper = mock_wrapper
    client = TestClient(app, raise_server_exceptions=True)

    for _ in range(5):
        resp = client.post("/predict", json={"text": "FastAPI Prometheus observability works great!"})
        assert resp.status_code == 200

    batch_resp = client.post(
        "/predict/batch",
        json={"texts": ["Awesome deployment!", "Latency spiked unexpectedly."]},
    )
    assert batch_resp.status_code == 200

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200
    body = metrics_resp.text

    assert "mlops_inference_requests_total" in body
    assert 'status="success"' in body
    assert "mlops_inference_latency_seconds_bucket" in body
    assert "mlops_prediction_class_total" in body
    assert 'predicted_label="POSITIVE"' in body
    assert 'predicted_label="NEGATIVE"' in body
    assert "mlops_prediction_confidence_bucket" in body

