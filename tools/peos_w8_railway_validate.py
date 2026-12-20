"""Fail-closed validation for W8 Railway status and recovery evidence."""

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
    """Validate the current point-in-time Railway snapshot without inferring DB recovery."""
    errors: list[str] = []
    schema_path = root / "schemas" / "peos-w8-railway-current.schema.json"
    registry_path = root / "registry" / "peos" / "operations.w8-railway-current.json"
    try:
        schema = _read_json(schema_path)
        Draft202012Validator.check_schema(schema)
        payload = _read_json(registry_path)
    except Exception as exc:
        return [f"W8 Railway snapshot/schema cannot be loaded: {exc}"]

    # Detect secret-shaped fields before the schema's early-return path so
    # callers always receive the explicit security diagnostic as well.
    for path in _secret_key_paths(payload):
        errors.append(f"W8 Railway snapshot forbids secret-bearing fields at {path}")

    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    for item in validator.iter_errors(payload):
        # oneOf/anyOf errors wrap useful nested diagnostics in the context.
        # Flatten those causes so invalid field types remain actionable instead
        # of returning only the aggregate "not valid under any schema" message.
        pending = [item]
        while pending:
            current = pending.pop()
            if current.context:
                pending.extend(reversed(current.context))
                continue
            location = "/".join(map(str, current.absolute_path))
            errors.append(
                f"operations.w8-railway-current.json: {location}: {current.message}"
            )

    if not isinstance(payload, dict):
        return errors or ["W8 Railway snapshot root must be a JSON object"]
    if errors:
        # Type-invalid JSON must produce schema diagnostics, never TypeErrors
        # from downstream semantic comparisons or set construction.
        return errors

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
        if service.get("status_text") != "Offline":
            errors.append("Offline service must use the provider's Offline status text")
        if service.get("active_deployments") != []:
            errors.append("Offline service must not be represented with an active deployment")
        if service.get("replica_status") is not None:
            errors.append("Offline service replica status must remain unavailable, not inferred")
    elif service.get("state") == "online":
        if service.get("status_text") != "Online":
            errors.append("Online service must use the provider's Online status text")
        active = service.get("active_deployments")
        if not isinstance(active, list) or not active:
            errors.append("Online service must have a provider-reported active deployment")
        replica = service.get("replica_status")
        if not isinstance(replica, dict) or replica.get("running", 0) < 1:
            errors.append("Online service must have at least one reported running replica")
        elif replica.get("crashed", 0) > 0:
            errors.append("Online service cannot hide provider-reported crashed replicas")

    latest = payload.get("latest_deployment", {})
    if not isinstance(latest, dict):
        errors.append("W8 latest deployment must be an object")
        latest = {}
    active_ids = {
        item.get("id")
        for item in service.get("active_deployments", [])
        if isinstance(item, dict)
    } if isinstance(service.get("active_deployments"), list) else set()
    if latest.get("status") == "REMOVED" and service.get("state") != "offline":
        errors.append("REMOVED latest deployment cannot be described as a running service")
    if service.get("state") == "online" and latest.get("id") not in active_ids:
        errors.append("Online service latest deployment must match an active deployment")
    status_card = payload.get("status_card_deployment", {})
    if not isinstance(status_card, dict):
        errors.append("W8 service status-card deployment must be an object")
        status_card = {}
    observed_disagreement = (
        latest.get("id") != status_card.get("id")
        or latest.get("status") != status_card.get("status")
        or latest.get("commit_sha") != status_card.get("commit_sha")
    )
    if payload.get("deployment_views_disagree") is not observed_disagreement:
        errors.append("Deployment-view disagreement flag must match the two provider observations")

    backend = payload.get("backend_repository", {})
    if not isinstance(backend, dict):
        errors.append("W8 backend repository reference must be an object")
        backend = {}
    if backend.get("current_main_is_deployed") is not (
        backend.get("current_main_sha") == payload.get("deployment_verification", {}).get("deployed_commit_sha")
    ):
        errors.append("Backend main/deployed SHA relationship must be recorded accurately")

    telemetry = payload.get("telemetry", {})
    if not isinstance(telemetry, dict):
        errors.append("W8 telemetry window must be an object")
        telemetry = {}
    if service.get("state") == "offline":
        for field in (
            "runtime_logs_returned_after_shutdown",
            "http_requests_returned_after_shutdown",
            "memory_usage_samples_after_shutdown",
            "cpu_limit_samples_after_shutdown",
            "memory_limit_samples_after_shutdown",
        ):
            if telemetry.get(field) != 0:
                errors.append(f"Offline post-shutdown telemetry must not claim observations for {field}")
        if telemetry.get("cpu_time_samples_after_shutdown", 0) > 0 and telemetry.get("cpu_time_all_zero") is not True:
            errors.append("Zero CPU-time telemetry must be explicitly identified as all-zero samples")
    if telemetry.get("build_logs_returned") == 0 and telemetry.get("failed_build_is_outside_retention") is not True:
        errors.append("An empty bounded build-log query must not imply the old failure was explained")

    deployment_verification = payload.get("deployment_verification", {})
    if not isinstance(deployment_verification, dict):
        errors.append("W8 deployment verification must be an object")
        deployment_verification = {}
    if latest.get("commit_sha") != deployment_verification.get("deployed_commit_sha"):
        errors.append("Latest deployment SHA must match the independently recorded deployed commit SHA")
    if latest.get("branch") != deployment_verification.get("branch"):
        errors.append("Latest deployment branch must match the deployment verification branch")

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
    if metrics.get("sample_count_per_series") == 0 and series:
        errors.append("Zero-sample metric snapshot must not contain datapoints")
    if metrics.get("sample_count_per_series") == 0:
        interpretation = str(metrics.get("interpretation", "")).lower()
        if "no samples" not in interpretation or "no capacity is inferred" not in interpretation:
            errors.append("Zero-sample metrics must state that no samples were returned and no capacity is inferred")
        if service.get("state") == "offline" and "not proof of health" not in interpretation:
            errors.append("Offline zero metrics must explicitly state they are not proof of health")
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
    if logs.get("status") == "NOT_QUERIED" and logs.get("returned_entries") is not None:
        errors.append("Not-queried logs must not invent an entry count")
    if logs.get("returned_entries") == 0 and service.get("state") == "offline":
        if logs.get("status") != "REMOVED":
            errors.append("Empty deploy-log result must retain its REMOVED deployment scope")

    database = payload.get("database_evidence", {})
    if not isinstance(database, dict):
        errors.append("W8 database evidence must be an object")
        database = {}
    live_probe = database.get("live_probe", {})
    if not isinstance(live_probe, dict):
        errors.append("W8 live database probe must be an object")
        live_probe = {}
    probe_attempted = live_probe.get("attempted")
    probe_result = live_probe.get("result")
    if database.get("live_connection_probe_performed") is not probe_attempted:
        errors.append("Database live_connection_probe_performed must match live_probe.attempted")
    if probe_result == "not_attempted":
        if probe_attempted is not False or live_probe.get("observed_at") is not None or live_probe.get("query") is not None:
            errors.append("A not_attempted database probe must have attempted=false and null timestamp/query")
        interpretation = str(database.get("interpretation", "")).lower()
        if "historical" not in interpretation or "not a fresh probe" not in interpretation:
            errors.append("Historical database error must be explicitly identified as historical and not a fresh probe")
    elif probe_result in {"connection_failed", "query_failed", "success"}:
        if probe_attempted is not True or not live_probe.get("observed_at"):
            errors.append("An attempted database probe requires attempted=true and an observation timestamp")
        if probe_result in {"query_failed", "success"} and not live_probe.get("query"):
            errors.append("A query_failed or successful database probe must identify the read-only query")
        if probe_result == "success" and live_probe.get("query") != "SELECT 1":
            errors.append("A successful recovery database probe must record the read-only SELECT 1 query")

    http_probe = deployment_verification.get("http_probe", {})
    if not isinstance(http_probe, dict):
        errors.append("W8 HTTP probe evidence must be an object")
        http_probe = {}
    http_result = http_probe.get("result")
    http_attempted = http_probe.get("attempted")
    http_status = http_probe.get("http_status")
    if http_result == "http_200" and (http_attempted is not True or http_status != 200):
        errors.append("HTTP result http_200 requires attempted=true and http_status=200")
    if http_result == "http_non_200" and (
        http_attempted is not True or not isinstance(http_status, int) or isinstance(http_status, bool) or http_status == 200
    ):
        errors.append("HTTP result http_non_200 requires an attempted request with a non-200 HTTP status")
    if http_result == "dns_resolution_failed" and (http_attempted is not True or http_status is not None):
        errors.append("DNS resolution failure requires attempted=true and no HTTP status")
    if http_result == "not_attempted" and (http_attempted is not False or http_status is not None):
        errors.append("HTTP result not_attempted requires attempted=false and no HTTP status")
    if http_result != "http_200" and payload.get("recovery_proven") is True:
        errors.append("Recovery cannot be proven without an independently observed HTTP 200 response")

    tracing = deployment_verification.get("tracing", {})
    if not isinstance(tracing, dict):
        errors.append("W8 tracing evidence must be an object")
        tracing = {}
    if tracing.get("enabled") is False and tracing.get("span_count") == 0:
        interpretation = str(tracing.get("interpretation", "")).lower()
        if "not proof" not in interpretation:
            errors.append("Disabled tracing with zero spans must not be treated as proof of no traffic or health")

    if payload.get("recovery_proven") is True and (
        service.get("state") != "online"
        or latest.get("status") != "SUCCESS"
        or database.get("live_connection_probe_performed") is not True
        or live_probe.get("attempted") is not True
        or live_probe.get("result") != "success"
        or live_probe.get("query") != "SELECT 1"
        or not live_probe.get("observed_at")
        or http_probe.get("attempted") is not True
        or http_probe.get("http_status") != 200
        or http_probe.get("result") != "http_200"
    ):
        errors.append("W8 recovery requires an online service, successful deployment, live database probe and HTTP 200")
    elif payload.get("recovery_proven") is False and (
        service.get("state") == "online"
        and (
            database.get("live_connection_probe_performed") is not True
            or http_probe.get("result") != "http_200"
        )
    ):
        # Online is a Railway deployment observation, not an end-to-end recovery proof.
        pass

    return errors


if __name__ == "__main__":
    failures = validate_w8_railway_status()
    if failures:
        for failure in failures:
            print(f"ERROR: {failure}")
        raise SystemExit(1)
    print("W8 Railway status snapshot: valid; evidence and recovery gates are structurally consistent")
