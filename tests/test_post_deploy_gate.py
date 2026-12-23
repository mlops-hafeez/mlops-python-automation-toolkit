"""Unit & integration tests for src/utils/post_deploy_gate.py."""

from __future__ import annotations

import json
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import mlflow
from mlflow.tracking import MlflowClient

from src.utils.post_deploy_gate import evaluate_post_deploy_sla


def _seed_champion_and_fallback(tracking_uri: str, model_name: str = "sentiment-classifier") -> None:
    """Create a local MLflow registry with v1 (@previous-champion) and v2 (@champion)."""
    mlflow.set_tracking_uri(tracking_uri)
    client = MlflowClient(tracking_uri=tracking_uri)
    client.create_registered_model(model_name)
    v1 = client.create_model_version(name=model_name, source="s3://mlops-registry/models/v1", run_id="run-1")
    v2 = client.create_model_version(name=model_name, source="s3://mlops-registry/models/v2", run_id="run-2")
    client.set_registered_model_alias(model_name, "previous-champion", v1.version)
    client.set_registered_model_alias(model_name, "champion", v2.version)


def test_post_deploy_gate_sla_pass(tmp_path: Path) -> None:
    """Fast HTTP 200 responses (< 50ms) pass SLA without triggering rollback."""
    report_file = tmp_path / "gate_pass.json"

    ok_response = MagicMock()
    ok_response.status_code = 200
    ok_response.json.return_value = {"predictions": [{"label": "POSITIVE", "score": 0.99}]}

    with patch("src.utils.post_deploy_gate.poll_health", return_value=True), patch(
        "src.utils.post_deploy_gate.requests.post", return_value=ok_response
    ), patch("src.utils.post_deploy_gate.rollback_model_alias") as mock_rollback:
        passed, report = evaluate_post_deploy_sla(
            endpoint_url="http://localhost:8080",
            max_p95_ms=150.0,
            max_error_rate=1.0,
            num_requests=10,
            warmup_requests=2,
            auto_rollback=True,
            report_path=report_file,
        )

    assert passed is True
    assert report["sla_passed"] is True
    assert report["p95_latency_ms"] < 50.0
    assert report["error_rate_pct"] == 0.0
    assert report["rollback_triggered"] is False
    mock_rollback.assert_not_called()
    assert json.loads(report_file.read_text(encoding="utf-8"))["sla_passed"] is True


def test_post_deploy_gate_latency_breach_triggers_rollback(tmp_path: Path) -> None:
    """Slow responses (> max_p95_ms) trigger automated MLflow @champion rollback and return False."""
    db_path = tmp_path / "mlflow.db"
    tracking_uri = f"sqlite:///{db_path}"
    model_name = "sentiment-classifier"
    _seed_champion_and_fallback(tracking_uri, model_name=model_name)

    report_file = tmp_path / "gate_latency_breach.json"

    def slow_post(*args, **kwargs):
        time.sleep(0.03)  # 30ms simulated latency > 10ms SLA threshold
        resp = MagicMock()
        resp.status_code = 200
        return resp

    with patch("src.utils.post_deploy_gate.poll_health", return_value=True), patch(
        "src.utils.post_deploy_gate.requests.post", side_effect=slow_post
    ):
        passed, report = evaluate_post_deploy_sla(
            endpoint_url="http://localhost:8080",
            model_name=model_name,
            max_p95_ms=10.0,
            max_error_rate=1.0,
            num_requests=6,
            warmup_requests=1,
            auto_rollback=True,
            tracking_uri=tracking_uri,
            report_path=report_file,
        )

    assert passed is False
    assert report["sla_passed"] is False
    assert report["rollback_triggered"] is True
    assert report["rolled_back_to_version"] == "1"

    client = MlflowClient(tracking_uri=tracking_uri)
    champion = client.get_model_version_by_alias(model_name, "champion")
    assert str(champion.version) == "1"


def test_post_deploy_gate_http_500_breach_triggers_rollback(tmp_path: Path) -> None:
    """High HTTP 500 error rate breaches SLA and reverts @champion to @previous-champion."""
    db_path = tmp_path / "mlflow_err.db"
    tracking_uri = f"sqlite:///{db_path}"
    model_name = "sentiment-classifier"
    _seed_champion_and_fallback(tracking_uri, model_name=model_name)

    report_file = tmp_path / "gate_error_breach.json"

    err_response = MagicMock()
    err_response.status_code = 500

    with patch("src.utils.post_deploy_gate.poll_health", return_value=True), patch(
        "src.utils.post_deploy_gate.requests.post", return_value=err_response
    ):
        passed, report = evaluate_post_deploy_sla(
            endpoint_url="http://localhost:8080",
            model_name=model_name,
            max_p95_ms=500.0,
            max_error_rate=5.0,
            num_requests=5,
            warmup_requests=0,
            auto_rollback=True,
            tracking_uri=tracking_uri,
            report_path=report_file,
        )

    assert passed is False
    assert report["error_rate_pct"] == 100.0
    assert report["rollback_triggered"] is True
    assert report["rolled_back_to_version"] == "1"

