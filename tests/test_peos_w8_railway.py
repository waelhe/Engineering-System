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
    assert validate_w8_railway_status(ROOT) == []


def test_offline_zero_metrics_are_not_accepted_as_health_proof(tmp_path):
    payload = _snapshot()
    payload["metrics"]["interpretation"] = "All metrics are zero, so the service is healthy."
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("not proof of health" in error for error in errors)


def test_removed_deployment_cannot_be_described_as_running(tmp_path):
    payload = _snapshot()
    payload["service"]["state"] = "online"
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("REMOVED latest deployment" in error for error in errors)


def test_offline_service_cannot_have_an_active_deployment(tmp_path):
    payload = _snapshot()
    payload["service"]["active_deployments"] = [{"id": "deployment"}]
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("must not be represented with an active deployment" in error for error in errors)


def test_historical_database_error_cannot_be_claimed_as_a_fresh_probe(tmp_path):
    payload = _snapshot()
    payload["database_evidence"]["interpretation"] = "This is a current database probe."
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("not be presented as a fresh probe" in error for error in errors)


def test_recovery_requires_online_successful_deployment_and_live_database_probe(tmp_path):
    payload = _snapshot()
    payload["recovery_proven"] = True
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("cannot be proven" in error for error in errors)


def test_snapshot_rejects_secret_shaped_fields(tmp_path):
    payload = _snapshot()
    payload["access_token"] = "must-not-be-recorded"
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("secret-bearing fields" in error for error in errors)


def test_latest_deployment_sha_remains_bound_to_the_failed_backend_revision(tmp_path):
    payload = _snapshot()
    payload["latest_deployment"]["commit_sha"] = "a" * 40
    errors = validate_w8_railway_status(_write_snapshot(tmp_path, payload))
    assert any("commit_sha" in error for error in errors)
