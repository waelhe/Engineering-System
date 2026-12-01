"""Fail-closed validation for the W8 follow-up Railway production snapshot."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SECRET_KEYS = {
    "token", "access_token", "refresh_token", "private_key", "secret",
    "client_secret", "password", "connection_string", "database_url", "db_url",
}


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path}: invalid JSON: {exc}") from exc


def _secret_key_paths(value: Any, path: str = "$") -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            child = f"{path}.{key}"
            if str(key).lower() in SECRET_KEYS:
                found.append(child)
            found.extend(_secret_key_paths(item, child))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found.extend(_secret_key_paths(item, f"{path}[{index}]"))
    return found


def validate_w8_railway_status(root: Path = ROOT) -> list[str]:
    """Validate the 2026-12-01 provider snapshot without inferring recovery."""
    errors: list[str] = []
    schema_path = root / "schemas" / "peos-w8-railway-current.schema.json"
    registry_path = root / "registry" / "peos" / "operations.w8-railway-current.json"
    try:
        schema = _read_json(schema_path)
        Draft202012Validator.check_schema(schema)
        payload = _read_json(registry_path)
    except Exception as exc:
        return [f"W8 Railway snapshot/schema cannot be loaded: {exc}"]

    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    for item in validator.iter_errors(payload):
        location = "/".join(map(str, item.absolute_path))
        errors.append(f"operations.w8-railway-current.json: {location}: {item.message}")

    if not isinstance(payload, dict):
        return errors + ["W8 Railway snapshot root must be a JSON object"]

    source = payload.get("source", {})
    if not isinstance(source, dict):
        errors.append("W8 Railway source must be an object")
        source = {}
    expected_source = {
        "provider": "railway",
        "project_id": "c8985750-82a2-42eb-8431-ee0f49352818",
        "environment_id": "c324c1a0-e4db-4a9a-8dc0-30ca1f3935d0",
        "service_id": "43b1b64b-9087-45d4-88ca-358a40c5a583",
    }
    for key, expected in expected_source.items():
        if source.get(key) != expected:
            errors.append(f"W8 Railway source pin mismatch: {key}")

    service = payload.get("service", {})
    if not isinstance(service, dict):
        errors.append("W8 Railway service state must be an object")
        service = {}
    if service.get("state") == "offline":
        if service.get("active_deployments") != []:
            errors.append("Offline service must not be represented with an active deployment")
        if service.get("replica_status") is not None:
            errors.append("Offline service replica status must remain unavailable, not inferred")
        if service.get("has_issues") is not True:
            errors.append("Offline service must retain the provider-reported issue state")

    latest = payload.get("latest_deployment", {})
    if not isinstance(latest, dict):
        errors.append("W8 latest deployment must be an object")
        latest = {}
    if latest.get("status") == "REMOVED" and service.get("state") != "offline":
        errors.append("REMOVED latest deployment cannot be described as a running service")

    metrics = payload.get("metrics", {})
    if not isinstance(metrics, dict):
        errors.append("W8 Railway metrics must be an object")
        metrics = {}
    series = metrics.get("series", [])
    if not isinstance(series, list):
        series = []
    names = [item.get("measurement") for item in series if isinstance(item, dict)]
    if len(names) != len(set(names)):
        errors.append("W8 Railway metric measurements must be unique")
    if service.get("state") == "offline" and series:
        interpretation = str(metrics.get("interpretation", "")).lower()
        if "not proof of health" not in interpretation:
            errors.append("Offline zero metrics must explicitly state they are not proof of health")
        if any(
            isinstance(item, dict)
            and all(item.get(field) == 0 for field in ("current", "average", "min", "max"))
            for item in series
        ) and "no active deployment" not in interpretation:
            errors.append("Zero metrics on an offline service must be tied to the absence of an active deployment")

    logs = payload.get("logs", {})
    if not isinstance(logs, dict):
        errors.append("W8 Railway logs evidence must be an object")
        logs = {}
    if logs.get("returned_entries") == 0 and service.get("state") == "offline":
        if logs.get("status") != "REMOVED":
            errors.append("Empty deploy-log result must retain its REMOVED deployment scope")

    database = payload.get("database_evidence", {})
    if not isinstance(database, dict):
        errors.append("W8 database evidence must be an object")
        database = {}
    if database.get("live_connection_probe_performed") is not True:
        interpretation = str(database.get("interpretation", "")).lower()
        if "not a fresh probe" not in interpretation and "not represented as a fresh probe" not in interpretation:
            errors.append("Historical database error must not be presented as a fresh probe")
    if payload.get("recovery_proven") is True and (
        service.get("state") != "online"
        or latest.get("status") != "SUCCESS"
        or database.get("live_connection_probe_performed") is not True
    ):
        errors.append("W8 recovery cannot be proven without an online service, successful deployment and live database probe")

    for path in _secret_key_paths(payload):
        errors.append(f"W8 Railway snapshot forbids secret-bearing fields at {path}")
    return errors


if __name__ == "__main__":
    failures = validate_w8_railway_status()
    if failures:
        for failure in failures:
            print(f"ERROR: {failure}")
        raise SystemExit(1)
    print("W8 Railway production status snapshot: valid (recovery not proven)")
