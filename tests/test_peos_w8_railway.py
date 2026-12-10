from __future__ import annotations

import json
import shutil
from pathlib import Path

from tools.peos_w8_railway_validate import validate_w8_railway_status

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "peos-w8-railway-current.schema.json"
REGISTRY = "operations.w8-railway-current.json"


def _write_snapshot(tmp_path: Path, payload: dict) -> Path:
    schema_dir = tmp_path / "schemas"
    registry_dir = tmp_path / "registry" / "peos"
    schema_dir.mkdir(parents=True)
    registry_dir.mkdir(parents=True)
    shutil.copyfile(ROOT / "schemas" / SCHEMA, schema_dir / SCHEMA)
    (registry_dir / REGISTRY).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return tmp_path


def _snapshot() -> dict:
    return json.loads(
        (ROOT / "registry" / "peos" / REGISTRY).read_text(encoding="utf-8")
    )


def test_current_railway_recheck_is_valid_and_does_not_claim_recovery():
    payload = _snapshot()
    assert payload["service"]["state"] == "online"
    assert payload["recovery_proven"] is False
    assert validate_w8_railway_status(ROOT) == []


def test_offline_zero_metrics_are_not_accepted_as_health_proof(tmp_path):
    payload = _snapshot()
    payload["service"].update({
        "state": "offline",
        "status_text": "Offline",
        "has_issues": True,
        "active_deployments": [],
        "replica_status": None,
    })
    payload["latest_deployment"]["status"] = "REMOVED"
    payload["latest_deployment"]["id"] = "old-removed-deployment"
    payload["metrics"] = {
        "sample_count_per_series": 4,
        "series": [
            {"measurement": name, "current": 0, "average": 0, "min": 0, "max": 0, "sample_count": 4}
            for name in ("CPU_USAGE", "CPU_LIMIT", "MEMORY_USAGE_GB", "MEMORY_LIMIT_GB")
        ],
        "interpretation": "All metric values are zero, so the service is healthy.",
    }
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("not proof of health" in error for error in errors)


def test_removed_deployment_cannot_be_described_as_running(tmp_path):
    payload = _snapshot()
    payload["latest_deployment"]["status"] = "REMOVED"
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("REMOVED latest deployment" in error for error in errors)


def test_offline_service_cannot_have_an_active_deployment(tmp_path):
    payload = _snapshot()
    payload["service"].update({
        "state": "offline",
        "status_text": "Offline",
        "has_issues": True,
        "replica_status": None,
    })
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("Offline service must not be represented with an active deployment" in error for error in errors)


def test_historical_database_error_cannot_be_claimed_as_a_fresh_probe(tmp_path):
    payload = _snapshot()
    payload["database_evidence"]["interpretation"] = "This historical message is a current database probe."
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("Historical database error" in error for error in errors)


def test_recovery_requires_online_successful_deployment_and_live_database_probe(tmp_path):
    payload = _snapshot()
    payload["recovery_proven"] = True
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("Recovery cannot be proven without" in error for error in errors)
    assert any("W8 recovery requires" in error for error in errors)


def test_database_probe_and_http_200_are_both_required_for_recovery(tmp_path):
    payload = _snapshot()
    payload["database_evidence"]["live_connection_probe_performed"] = True
    payload["recovery_proven"] = True
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("Recovery cannot be proven without" in error for error in errors)


def test_zero_metric_samples_are_not_a_capacity_observation(tmp_path):
    payload = _snapshot()
    payload["metrics"]["interpretation"] = "The provider returned zero values; no capacity is inferred."
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("not queried" in error for error in errors)


def test_snapshot_rejects_secret_shaped_fields(tmp_path):
    payload = _snapshot()
    payload["access_token"] = "must-not-be-recorded"
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("secret-bearing fields" in error for error in errors)


def test_latest_deployment_sha_is_bound_to_deployed_sha(tmp_path):
    payload = _snapshot()
    payload["latest_deployment"]["commit_sha"] = "a" * 40
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("deployed commit SHA" in error for error in errors)


def test_recovery_requires_successful_structured_database_probe(tmp_path):
    payload = _snapshot()
    payload["database_evidence"]["live_connection_probe_performed"] = True
    payload["database_evidence"]["live_probe"] = {
        "attempted": True, "result": "connection_failed",
        "observed_at": "2026-12-10T17:00:00Z", "query": None,
        "detail": "The database connection attempt failed before a query ran.",
    }
    payload["deployment_verification"]["http_probe"].update({
        "attempted": True, "result": "http_200", "http_status": 200,
        "detail": "A successful HTTP 200 response was observed in the test fixture.",
    })
    payload["recovery_proven"] = True
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("W8 recovery requires" in error for error in errors)
    assert any("SELECT 1" in error or "live database probe" in error for error in errors)


def test_successful_database_probe_and_http_evidence_can_satisfy_recovery_gate(tmp_path):
    payload = _snapshot()
    payload["database_evidence"]["live_connection_probe_performed"] = True
    payload["database_evidence"]["live_probe"] = {
        "attempted": True, "result": "success",
        "observed_at": "2026-12-10T17:00:00Z", "query": "SELECT 1",
        "detail": "The read-only SELECT 1 query completed successfully in this test fixture.",
    }
    payload["database_evidence"]["interpretation"] = (
        "A fresh read-only PostgreSQL connection and SELECT 1 query succeeded in this test fixture."
    )
    payload["deployment_verification"]["http_probe"].update({
        "attempted": True, "result": "http_200", "http_status": 200,
        "detail": "A successful HTTP 200 response was observed in the test fixture.",
    })
    payload["recovery_proven"] = True
    assert validate_w8_railway_status(_write_snapshot(tmp_path, payload)) == []


def test_http_200_result_requires_attempted_request_and_actual_200_status(tmp_path):
    for index, attempted, status in ((0, False, 503), (1, True, 503), (2, False, 200)):
        payload = _snapshot()
        payload["deployment_verification"]["http_probe"].update({
            "attempted": attempted, "result": "http_200", "http_status": status,
        })
        errors = validate_w8_railway_status(_write_snapshot(tmp_path / str(index), payload))
        assert any("http_200 requires attempted=true and http_status=200" in error for error in errors)


def test_invalid_schema_types_return_diagnostics_without_semantic_type_errors(tmp_path):
    mutations = (
        lambda payload: payload["service"]["replica_status"].update({"running": None}),
        lambda payload: payload["service"]["replica_status"].update({"crashed": "zero"}),
        lambda payload: payload["service"]["active_deployments"][0].update({"id": []}),
    )
    for index, mutate in enumerate(mutations):
        payload = _snapshot()
        mutate(payload)
        errors = validate_w8_railway_status(_write_snapshot(tmp_path / str(index), payload))
        assert errors
        assert any("is not of type" in error for error in errors)
