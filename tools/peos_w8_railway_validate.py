"""Fail-closed validation for W8 Railway status and recovery evidence."""

from __future__ import annotations

import json
from datetime import datetime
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


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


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

    deployment_verification = payload.get("deployment_verification", {})
    if not isinstance(deployment_verification, dict):
        errors.append("W8 deployment verification must be an object")
        deployment_verification = {}
    backend = payload.get("backend_repository", {})
    if not isinstance(backend, dict):
        errors.append("W8 backend repository reference must be an object")
        backend = {}
    backend_main_sha = backend.get("current_main_sha")
    deployed_sha = deployment_verification.get("deployed_commit_sha")
    verification_main_sha = deployment_verification.get("current_main_commit_sha")
    expected_current_main_deployed = backend_main_sha == deployed_sha
    if backend.get("current_main_is_deployed") is not expected_current_main_deployed:
        errors.append("Backend main/deployed SHA relationship must be recorded accurately")
    if verification_main_sha != backend_main_sha:
        errors.append("Backend and deployment-verification current main SHAs must match")
    if deployment_verification.get("current_main_is_deployed") is not (
        verification_main_sha == deployed_sha
    ):
        errors.append("Deployment-verification current_main_is_deployed flag must match its SHA values")
    if deployment_verification.get("current_main_is_deployed") is not backend.get("current_main_is_deployed"):
        errors.append("Backend and deployment-verification current_main_is_deployed flags must match")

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
    failed_at = _parse_timestamp(telemetry.get("failed_build_at"))
    build_query_end = _parse_timestamp(telemetry.get("build_logs_window_end"))
    retention_days = telemetry.get("build_logs_retention_days")
    if failed_at is None or build_query_end is None:
        errors.append("W8 failed-build and build-log query timestamps must be valid timezone-aware values")
    elif isinstance(retention_days, int) and not isinstance(retention_days, bool):
        if build_query_end < failed_at:
            errors.append("Build-log query end cannot precede the failed build record")
        else:
            outside_retention = (build_query_end - failed_at).total_seconds() > retention_days * 86400
            if telemetry.get("failed_build_is_outside_retention") is not outside_retention:
                errors.append("failed_build_is_outside_retention must be derived from the failed-build time and provider retention window")
    if status_card.get("status") == "FAILED":
        if telemetry.get("failed_build_deployment_id") != status_card.get("id"):
            errors.append("Failed build telemetry must identify the failed status-card deployment")
        if telemetry.get("failed_build_at") != status_card.get("created_at"):
            errors.append("Failed build timestamp must match the captured failed deployment creation time")
        if not status_card.get("failure_stage") or not status_card.get("failure_reason"):
            errors.append("FAILED status-card deployment must include failure stage and reason")
    elif status_card.get("failure_stage") is not None or status_card.get("failure_reason") is not None:
        errors.append("Non-failed status-card deployments must not carry failure-only fields")
    if telemetry.get("build_logs_returned") == 0:
        build_interpretation = str(telemetry.get("build_logs_interpretation", "")).lower()
        if "no rows" not in build_interpretation or "does not explain" not in build_interpretation:
            errors.append("An empty build-log result must explicitly say that it does not explain the build failure")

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
    probe_scope = live_probe.get("scope")
    if database.get("live_connection_probe_performed") is not probe_attempted:
        errors.append("Database live_connection_probe_performed must match live_probe.attempted")
    if probe_result == "not_attempted":
        if (
            probe_attempted is not False
            or probe_scope != "not_attempted"
            or live_probe.get("observed_at") is not None
            or live_probe.get("query") is not None
            or live_probe.get("deployment_id") is not None
            or live_probe.get("deployed_commit_sha") is not None
            or live_probe.get("recovery_attempt_id") is not None
        ):
            errors.append("A not_attempted database probe must not carry timestamp, query, deployment or recovery bindings")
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
        if probe_scope == "pre_deployment_gate":
            if any(live_probe.get(field) is not None for field in ("deployment_id", "deployed_commit_sha", "recovery_attempt_id")):
                errors.append("Pre-deployment database probes must not be presented as deployment-bound recovery evidence")
        elif probe_scope == "recovery_attempt":
            probe_time = _parse_timestamp(live_probe.get("observed_at"))
            deployment_time = _parse_timestamp(latest.get("created_at"))
            if (
                live_probe.get("deployment_id") != latest.get("id")
                or live_probe.get("deployed_commit_sha") != latest.get("commit_sha")
                or not live_probe.get("recovery_attempt_id")
                or live_probe.get("recovery_attempt_id") != deployment_verification.get("recovery_attempt_id")
            ):
                errors.append("Recovery database probe must match the current deployment ID, SHA and recovery attempt")
            if probe_time is None or deployment_time is None or probe_time < deployment_time:
                errors.append("Recovery database probe must be observed at or after the current deployment creation time")
        else:
            errors.append("Attempted database probes must be scoped as pre_deployment_gate or recovery_attempt")


    http_probe = deployment_verification.get("http_probe", {})
    if not isinstance(http_probe, dict):
        errors.append("W8 HTTP probe evidence must be an object")
        http_probe = {}
    http_result = http_probe.get("result")
    http_attempted = http_probe.get("attempted")
    http_status = http_probe.get("http_status")
    observations = http_probe.get("observations", [])
    observation_paths = [item.get("path") for item in observations if isinstance(item, dict)]
    if http_probe.get("paths") != observation_paths:
        errors.append("HTTP probe paths must match the individually recorded observations")
    if http_result == "not_attempted":
        if http_attempted is not False or http_status is not None or observations:
            errors.append("HTTP result not_attempted requires attempted=false, no status and no observations")
    elif http_attempted is not True or not observations:
        errors.append("Attempted HTTP probes require per-path observations")
    for observation in observations if isinstance(observations, list) else []:
        result = observation.get("result")
        attempted = observation.get("attempted")
        status = observation.get("http_status")
        if result == "http_200" and (attempted is not True or status != 200):
            errors.append(f"HTTP observation {observation.get('path')!r}: http_200 requires attempted=true and status 200")
        elif result == "http_non_200" and (
            attempted is not True or not isinstance(status, int) or isinstance(status, bool) or status == 200
        ):
            errors.append(f"HTTP observation {observation.get('path')!r}: http_non_200 requires an actual non-200 status")
        elif result == "dns_resolution_failed" and (attempted is not True or status is not None):
            errors.append(f"HTTP observation {observation.get('path')!r}: DNS failure requires attempted=true and no HTTP status")
        elif result == "not_attempted" and (attempted is not False or status is not None):
            errors.append(f"HTTP observation {observation.get('path')!r}: not_attempted must have attempted=false and no status")
        if observation.get("recovery_attempt_id") is not None:
            observation_time = _parse_timestamp(observation.get("observed_at"))
            deployment_time = _parse_timestamp(latest.get("created_at"))
            if (
                observation.get("deployment_id") != latest.get("id")
                or observation.get("deployed_commit_sha") != latest.get("commit_sha")
                or observation.get("recovery_attempt_id") != deployment_verification.get("recovery_attempt_id")
            ):
                errors.append(f"HTTP observation {observation.get('path')!r} is not bound to the current deployment and recovery attempt")
            if observation_time is None or deployment_time is None or observation_time < deployment_time:
                errors.append(f"HTTP observation {observation.get('path')!r} predates the current deployment")
    if http_result == "http_200":
        if http_attempted is not True or http_status != 200:
            errors.append("HTTP result http_200 requires attempted=true and http_status=200")
        if not any(item.get("result") == "http_200" and item.get("http_status") == 200 for item in observations):
            errors.append("HTTP summary http_200 requires a matching per-path 200 observation")
    if http_result == "http_non_200" and (
        http_attempted is not True or not isinstance(http_status, int) or isinstance(http_status, bool) or http_status == 200
    ):
        errors.append("HTTP result http_non_200 requires an attempted request with a non-200 HTTP status")
    if http_result == "dns_resolution_failed" and (http_attempted is not True or http_status is not None):
        errors.append("DNS resolution failure requires attempted=true and no HTTP status")
    if http_result != "http_200" and payload.get("recovery_proven") is True:
        errors.append("Recovery cannot be proven without an independently observed HTTP 200 response")
    readiness_observations = [
        item for item in observations
        if item.get("path") == "/actuator/health/readiness"
        and item.get("attempted") is True
        and item.get("result") == "http_200"
        and item.get("http_status") == 200
    ]


    tracing = deployment_verification.get("tracing", {})
    if not isinstance(tracing, dict):
        errors.append("W8 tracing evidence must be an object")
        tracing = {}
    if tracing.get("enabled") is False and tracing.get("span_count") == 0:
        interpretation = str(tracing.get("interpretation", "")).lower()
        if "not proof" not in interpretation:
            errors.append("Disabled tracing with zero spans must not be treated as proof of no traffic or health")

    if payload.get("recovery_proven") is True:
        current_deploy_active = any(
            item.get("id") == latest.get("id") and item.get("status") == "SUCCESS"
            for item in service.get("active_deployments", [])
            if isinstance(item, dict)
        )
        ready_bound = any(
            item.get("deployment_id") == latest.get("id")
            and item.get("deployed_commit_sha") == latest.get("commit_sha")
            and item.get("recovery_attempt_id") == deployment_verification.get("recovery_attempt_id")
            and _parse_timestamp(item.get("observed_at")) is not None
            and _parse_timestamp(latest.get("created_at")) is not None
            and _parse_timestamp(item.get("observed_at")) >= _parse_timestamp(latest.get("created_at"))
            for item in readiness_observations
        )
        database_bound = (
            live_probe.get("scope") == "recovery_attempt"
            and live_probe.get("deployment_id") == latest.get("id")
            and live_probe.get("deployed_commit_sha") == latest.get("commit_sha")
            and live_probe.get("recovery_attempt_id") == deployment_verification.get("recovery_attempt_id")
        )
        if (
            service.get("state") != "online"
            or latest.get("status") != "SUCCESS"
            or not current_deploy_active
            or not isinstance(service.get("replica_status"), dict)
            or service["replica_status"].get("running", 0) < 1
            or service["replica_status"].get("crashed", 0) != 0
            or deployment_verification.get("current_main_is_deployed") is not True
            or database.get("live_connection_probe_performed") is not True
            or live_probe.get("attempted") is not True
            or live_probe.get("result") != "success"
            or live_probe.get("query") != "SELECT 1"
            or not live_probe.get("observed_at")
            or not database_bound
            or not ready_bound
            or not deployment_verification.get("recovery_attempt_id")
        ):
            errors.append("W8 recovery requires the current successful deployment, a deployment-bound SELECT 1 and /actuator/health/readiness HTTP 200 in the same recovery attempt")


    return errors


if __name__ == "__main__":
    failures = validate_w8_railway_status()
    if failures:
        for failure in failures:
            print(f"ERROR: {failure}")
        raise SystemExit(1)
    print("W8 Railway status snapshot: valid; evidence and recovery gates are structurally consistent")
