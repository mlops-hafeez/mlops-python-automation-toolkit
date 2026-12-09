from fastapi.testclient import TestClient
from serving.app import app


def test_kubernetes_probes():
    with TestClient(app) as client:
        health_res = client.get("/health")
        assert health_res.status_code == 200
        assert health_res.json() == {"status": "alive"}

        ready_res = client.get("/ready")
        assert ready_res.status_code == 200
        assert ready_res.json()["status"] == "ready"


def test_predict_valid_sentiment():
    with TestClient(app) as client:
        pos_res = client.post(
            "/predict",
            json={"text": "This MLOps pipeline deployment is blazingly fast!", "request_id": "req-001"},
        )
        assert pos_res.status_code == 200
        data = pos_res.json()
        assert data["request_id"] == "req-001"
        assert data["label"] == "POSITIVE"
        assert 0.90 <= data["score"] <= 1.0
        assert data["latency_ms"] >= 0

        neg_res = client.post(
            "/predict",
            json={"text": "The model accuracy crashed and latency is terrible."},
        )
        assert neg_res.status_code == 200
        assert neg_res.json()["label"] == "NEGATIVE"


def test_predict_rejects_empty_and_whitespace():
    with TestClient(app) as client:
        empty_res = client.post("/predict", json={"text": ""})
        assert empty_res.status_code == 422

        whitespace_res = client.post("/predict", json={"text": "    \t\n  "})
        assert whitespace_res.status_code == 422


def test_predict_batch():
    with TestClient(app) as client:
        batch_res = client.post(
            "/predict/batch",
            json={
                "texts": [
                    "Kubernetes autoscaling handled the traffic spike effortlessly.",
                    "Out of memory error killed the training pod."
                ],
                "request_id": "batch-100"
            },
        )
        assert batch_res.status_code == 200
        body = batch_res.json()
        assert body["request_id"] == "batch-100"
        assert body["total_items"] == 2
        assert body["results"][0]["label"] == "POSITIVE"
        assert body["results"][1]["label"] == "NEGATIVE"

