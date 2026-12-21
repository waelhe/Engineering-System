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



def _successful_recovery_snapshot() -> dict:
    payload = _snapshot()
    deployment_id = payload["latest_deployment"]["id"]
    deployed_sha = payload["backend_repository"]["current_main_sha"]
    recovery_attempt_id = "recovery-attempt-2026-12-20T180500Z"
    deployment_created_at = "2026-12-20T18:00:00Z"
    payload["service"].update({
        "state": "online",
        "status_text": "Online",
        "active_deployments": [{
            "id": deployment_id,
            "status": "SUCCESS",
            "created_at": deployment_created_at,
            "updated_at": "2026-12-20T18:04:00Z",
        }],
        "replica_status": {"running": 1, "crashed": 0, "total": 1},
    })
    payload["latest_deployment"].update({
        "status": "SUCCESS",
        "created_at": deployment_created_at,
        "updated_at": "2026-12-20T18:04:00Z",
        "commit_sha": deployed_sha,
    })
    payload["status_card_deployment"].update({
        "id": deployment_id,
        "status": "SUCCESS",
        "created_at": deployment_created_at,
        "updated_at": "2026-12-20T18:04:00Z",
        "commit_sha": deployed_sha,
        "failure_stage": None,
        "failure_reason": None,
    })
    payload["deployment_views_disagree"] = False
    payload["backend_repository"]["current_main_is_deployed"] = True
    payload["deployment_verification"].update({
        "deployed_commit_sha": deployed_sha,
        "current_main_is_deployed": True,
        "recovery_attempt_id": recovery_attempt_id,
    })
    payload["database_evidence"]["live_connection_probe_performed"] = True
    payload["database_evidence"]["live_probe"] = {
        "attempted": True,
        "result": "success",
        "observed_at": "2026-12-20T18:06:00Z",
        "query": "SELECT 1",
        "detail": "A live read-only PostgreSQL connection and SELECT 1 succeeded after the deployment.",
        "scope": "recovery_attempt",
        "deployment_id": deployment_id,
        "deployed_commit_sha": deployed_sha,
        "recovery_attempt_id": recovery_attempt_id,
    }
    payload["database_evidence"]["interpretation"] = (
        "The current deployment is bound to a successful read-only SELECT 1 probe."
    )
    payload["deployment_verification"]["http_probe"] = {
        "attempted": True,
        "result": "http_200",
        "paths": ["/actuator/health/readiness"],
        "http_status": 200,
        "detail": "Independent readiness HTTP 200 observed after deployment.",
        "observations": [{
            "path": "/actuator/health/readiness",
            "attempted": True,
            "result": "http_200",
            "http_status": 200,
            "observed_at": "2026-12-20T18:07:00Z",
            "deployment_id": deployment_id,
            "deployed_commit_sha": deployed_sha,
            "recovery_attempt_id": recovery_attempt_id,
        }],
    }
    payload["recovery_proven"] = True
    return payload

def test_current_railway_recheck_is_valid_and_does_not_claim_recovery():
    payload = _snapshot()
    assert payload["service"]["state"] == "offline"
    assert payload["service"]["has_issues"] is False
    assert payload["service"]["active_deployments"] == []
    assert payload["latest_deployment"]["status"] == "REMOVED"
    assert payload["status_card_deployment"]["status"] == "FAILED"
    assert payload["deployment_views_disagree"] is True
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
    payload["service"].update({
        "state": "online",
        "status_text": "Online",
        "active_deployments": [{
            "id": payload["latest_deployment"]["id"],
            "status": "REMOVED",
            "created_at": payload["latest_deployment"]["created_at"],
            "updated_at": payload["latest_deployment"]["updated_at"],
        }],
        "replica_status": {"running": 1, "crashed": 0, "total": 1},
    })
    payload["latest_deployment"]["status"] = "REMOVED"
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("REMOVED latest deployment" in error for error in errors)


def test_offline_service_cannot_have_an_active_deployment(tmp_path):
    payload = _snapshot()
    payload["service"].update({
        "state": "offline",
        "status_text": "Offline",
        "has_issues": False,
        "active_deployments": [{
            "id": "stale-active",
            "status": "SUCCESS",
            "created_at": "2026-12-01T20:47:03Z",
            "updated_at": "2026-12-01T20:51:07Z",
        }],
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
    assert any("no samples" in error or "not proof of health" in error for error in errors)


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
    payload = _successful_recovery_snapshot()
    payload["database_evidence"]["live_probe"].update({
        "result": "connection_failed",
        "query": None,
        "detail": "The database connection attempt failed before a query ran.",
    })
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("W8 recovery requires" in error for error in errors)
    assert any("SELECT 1" in error for error in errors)


def test_successful_database_probe_and_readiness_evidence_can_satisfy_recovery_gate(tmp_path):
    payload = _successful_recovery_snapshot()
    assert validate_w8_railway_status(_write_snapshot(tmp_path, payload)) == []


def test_root_http_200_cannot_prove_readiness_recovery(tmp_path):
    payload = _successful_recovery_snapshot()
    probe = payload["deployment_verification"]["http_probe"]
    probe["paths"] = ["/"]
    probe["observations"][0]["path"] = "/"
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("W8 recovery requires" in error for error in errors)


def test_old_database_probe_cannot_prove_recovery_of_a_newer_deployment(tmp_path):
    payload = _successful_recovery_snapshot()
    payload["database_evidence"]["live_probe"]["observed_at"] = "2026-12-10T17:00:00Z"
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("after the current deployment creation time" in error for error in errors)


def test_deployment_current_main_flags_must_agree(tmp_path):
    payload = _snapshot()
    payload["deployment_verification"]["current_main_is_deployed"] = True
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("current_main_is_deployed flag" in error for error in errors)


def test_status_card_schema_accepts_success_without_failure_only_fields(tmp_path):
    payload = _snapshot()
    payload["status_card_deployment"].update({
        "status": "SUCCESS",
        "failure_stage": None,
        "failure_reason": None,
    })
    assert validate_w8_railway_status(_write_snapshot(tmp_path, payload)) == []


def test_empty_build_log_query_for_recent_failure_does_not_claim_retention_expiry(tmp_path):
    payload = _snapshot()
    status_card = payload["status_card_deployment"]
    status_card["id"] = "recent-failed-build"
    status_card["created_at"] = "2026-12-19T10:00:00Z"
    status_card["updated_at"] = "2026-12-19T10:01:00Z"
    payload["telemetry"]["failed_build_deployment_id"] = "recent-failed-build"
    payload["telemetry"]["failed_build_at"] = "2026-12-19T10:00:00Z"
    payload["telemetry"]["failed_build_is_outside_retention"] = False
    payload["telemetry"]["build_logs_returned"] = 0
    assert validate_w8_railway_status(_write_snapshot(tmp_path, payload)) == []


def test_http_200_result_requires_attempted_request_and_actual_200_status(tmp_path):
    for index, attempted, status in ((0, False, 503), (1, True, 503), (2, False, 200)):
        payload = _snapshot()
        payload["deployment_verification"]["http_probe"].update({
            "attempted": attempted,
            "result": "http_200",
            "http_status": status,
            "paths": ["/"] if attempted else [],
            "observations": [{
                "path": "/",
                "attempted": attempted,
                "result": "http_200",
                "http_status": status,
                "observed_at": "2026-12-20T18:00:00Z" if attempted else None,
                "deployment_id": None,
                "deployed_commit_sha": None,
                "recovery_attempt_id": None,
            }] if attempted else [],
        })
        errors = validate_w8_railway_status(_write_snapshot(tmp_path / str(index), payload))
        assert any("http_200 requires attempted=true and http_status=200" in error for error in errors)


def test_invalid_schema_types_return_diagnostics_without_semantic_type_errors(tmp_path):
    mutations = (
        lambda payload: payload["service"].update({"replica_status": {"running": None, "crashed": 0, "total": 1}}),
        lambda payload: payload["service"].update({"replica_status": {"running": "zero", "crashed": 0, "total": 1}}),
        lambda payload: payload["status_card_deployment"].update({"id": []}),
    )
    for index, mutate in enumerate(mutations):
        payload = _snapshot()
        mutate(payload)
        errors = validate_w8_railway_status(_write_snapshot(tmp_path / str(index), payload))
        assert errors
        assert any("is not of type" in error for error in errors)


def test_offline_state_with_zero_provider_issue_counts_is_still_offline():
    payload = _snapshot()
    assert payload["service"]["state"] == "offline"
    assert payload["service"]["has_issues"] is False
    assert payload["service"]["critical_issue_count"] == 0
    assert validate_w8_railway_status(ROOT) == []


def test_status_card_failure_is_not_conflated_with_latest_created_removed_deployment():
    payload = _snapshot()
    assert payload["latest_deployment"]["id"] != payload["status_card_deployment"]["id"]
    assert payload["latest_deployment"]["status"] == "REMOVED"
    assert payload["status_card_deployment"]["status"] == "FAILED"
    assert payload["deployment_views_disagree"] is True
    assert validate_w8_railway_status(ROOT) == []


def test_backend_main_sha_is_not_misreported_as_deployed(tmp_path):
    payload = _snapshot()
    payload["backend_repository"]["current_main_sha"] = payload["deployment_verification"]["deployed_commit_sha"]
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("SHA relationship" in error for error in errors)


def test_post_shutdown_telemetry_silence_is_not_health_proof(tmp_path):
    payload = _snapshot()
    payload["metrics"]["interpretation"] = "No samples were returned and service health is proven."
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("not proof of health" in error for error in errors)


def test_empty_build_log_window_rejects_false_retention_classification(tmp_path):
    payload = _snapshot()
    payload["telemetry"]["failed_build_is_outside_retention"] = False
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("derived from the failed-build time" in error for error in errors)


def test_pre_deployment_database_gate_is_valid_but_does_not_prove_recovery(tmp_path):
    payload = _snapshot()
    payload["database_evidence"]["live_connection_probe_performed"] = True
    payload["database_evidence"]["live_probe"] = {
        "attempted": True,
        "result": "success",
        "observed_at": "2026-12-01T10:00:00Z",
        "query": "SELECT 1",
        "detail": "Pre-deployment connectivity gate passed before the deployment attempt.",
        "scope": "pre_deployment_gate",
        "deployment_id": None,
        "deployed_commit_sha": None,
        "recovery_attempt_id": None,
    }
    payload["recovery_proven"] = False
    assert validate_w8_railway_status(_write_snapshot(tmp_path, payload)) == []
