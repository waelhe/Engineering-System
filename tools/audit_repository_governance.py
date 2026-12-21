#!/usr/bin/env python3
"""Read-only audit of repository main-branch rulesets against the PEOS policy."""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "registry" / "peos" / "repository-governance.json"
API = "https://api.github.com"
API_VERSION = "2022-11-28"


class GovernanceAuditError(RuntimeError):
    pass


class GovernanceApiError(GovernanceAuditError):
    def __init__(self, status: int, message: str):
        super().__init__(f"GitHub API HTTP {status}: {message}")
        self.status = status
        self.message = message


def api_get(path: str, token: str) -> Any:
    request = urllib.request.Request(
        API + path,
        method="GET",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": API_VERSION,
            "User-Agent": "peos-repository-governance-audit",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
            return json.loads(raw.decode("utf-8")) if raw else None
    except urllib.error.HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", errors="replace")
        raise GovernanceApiError(exc.code, detail) from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise GovernanceAuditError(f"GitHub API read failed for {path}: {exc}") from exc


def load_policy(path: Path) -> dict[str, Any]:
    try:
        policy = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GovernanceAuditError(f"Cannot read governance policy: {exc}") from exc
    if not isinstance(policy, dict) or policy.get("schema_version") != 1:
        raise GovernanceAuditError("Governance policy must be a JSON object with schema_version=1")
    repositories = policy.get("repositories")
    if not isinstance(repositories, list) or not repositories:
        raise GovernanceAuditError("Governance policy repositories must be a non-empty array")
    names: set[str] = set()
    for index, item in enumerate(repositories):
        if not isinstance(item, dict):
            raise GovernanceAuditError(f"repositories[{index}] must be an object")
        repository = item.get("repository")
        branch = item.get("default_branch")
        expected = item.get("expected")
        if not isinstance(repository, str) or repository.count("/") != 1:
            raise GovernanceAuditError(f"repositories[{index}].repository must use owner/repository form")
        if repository.lower() in names:
            raise GovernanceAuditError(f"Duplicate repository policy: {repository}")
        names.add(repository.lower())
        if not isinstance(branch, str) or not branch:
            raise GovernanceAuditError(f"repositories[{index}].default_branch is required")
        if not isinstance(expected, dict):
            raise GovernanceAuditError(f"repositories[{index}].expected must be an object")
        if not isinstance(expected.get("required_rules"), list):
            raise GovernanceAuditError(f"repositories[{index}].expected.required_rules must be an array")
        if not isinstance(expected.get("required_status_checks"), list):
            raise GovernanceAuditError(f"repositories[{index}].expected.required_status_checks must be an array")
    return policy


def github_ref_pattern_matches(pattern: str, ref: str) -> bool:
    """Match GitHub ruleset ref globs with pathname-aware '*' and segment '**'.

    GitHub ref ruleset patterns do not let '*' cross '/' boundaries. A
    standalone '**' segment can consume zero or more complete path segments.
    """
    pattern_parts = pattern.split("/")
    ref_parts = ref.split("/")

    def match(pattern_index: int, ref_index: int) -> bool:
        if pattern_index == len(pattern_parts):
            return ref_index == len(ref_parts)
        part = pattern_parts[pattern_index]
        if part == "**":
            return any(
                match(pattern_index + 1, candidate)
                for candidate in range(ref_index, len(ref_parts) + 1)
            )
        return (
            ref_index < len(ref_parts)
            and fnmatch.fnmatchcase(ref_parts[ref_index], part)
            and match(pattern_index + 1, ref_index + 1)
        )

    return match(0, 0)


def targets_branch(ruleset: dict[str, Any], branch: str) -> bool:
    conditions = ruleset.get("conditions") or {}
    ref_name = conditions.get("ref_name") or {}
    includes = ref_name.get("include") or []
    excludes = ref_name.get("exclude") or []
    target = f"refs/heads/{branch}"

    def matches(pattern: str) -> bool:
        if pattern in {"~DEFAULT_BRANCH", "~ALL"}:
            return True
        return github_ref_pattern_matches(pattern, target)

    matched = any(isinstance(value, str) and matches(value) for value in includes)
    excluded = any(isinstance(value, str) and matches(value) for value in excludes)
    return matched and not excluded

def audit_repository(
    repository_policy: dict[str, Any],
    sink_token: str,
    source_token: str | None = None,
) -> dict[str, Any]:
    repository = repository_policy["repository"]
    branch = repository_policy["default_branch"]
    expected = repository_policy["expected"]
    # The sink token is local to Engineering-System. Source repositories use
    # the separate read-only GitHub App installation token.
    token = (
        sink_token
        if repository.lower() == "waelhe/engineering-system"
        else (source_token or sink_token)
    )
    encoded_branch = urllib.parse.quote(branch, safe="")
    branch_data = api_get(f"/repos/{repository}/branches/{encoded_branch}", token)
    branch_protected = bool(branch_data.get("protected"))

    try:
        rulesets = api_get(f"/repos/{repository}/rulesets?includes_parents=true", token)
    except GovernanceApiError as exc:
        if exc.status == 403 and (
            "Upgrade to GitHub Pro" in exc.message
            or "make this repository public" in exc.message
        ):
            return {
                "repository": repository,
                "branch": branch,
                "branch_protected": branch_protected,
                "status": "plan_limited",
                "reason": "GitHub plan does not expose repository rulesets for this private repository",
                "missing_rules": [],
                "missing_status_checks": [],
                "unverifiable_fields": [],
                "active_rulesets": [],
            }
        raise

    if not isinstance(rulesets, list):
        raise GovernanceAuditError(f"{repository}: rulesets endpoint returned a non-array response")

    matching: list[dict[str, Any]] = []
    for listed in rulesets:
        if (
            not isinstance(listed, dict)
            or listed.get("target") != "branch"
            or listed.get("enforcement") != "active"
        ):
            continue
        detail = api_get(f"/repos/{repository}/rulesets/{listed['id']}", token)
        if isinstance(detail, dict) and targets_branch(detail, branch):
            matching.append(detail)

    if not matching:
        if branch_protected:
            status = "protected_but_details_unavailable"
            reason = "Branch API reports protection, but no matching active repository/parent ruleset was readable; classic protection details need an admin-scoped audit."
        else:
            status = "policy_gap"
            reason = "No active repository or inherited branch ruleset applies to the default branch."
        return {
            "repository": repository,
            "branch": branch,
            "branch_protected": branch_protected,
            "status": status,
            "reason": reason,
            "missing_rules": list(expected["required_rules"]),
            "missing_status_checks": list(expected["required_status_checks"]),
            "unverifiable_fields": [],
            "active_rulesets": [],
        }

    rule_types: set[str] = set()
    required_contexts: set[str] = set()
    pull_request_parameters: list[dict[str, Any]] = []
    merge_method_constraints: list[set[str]] = []
    approval_counts: list[int] = []
    for ruleset in matching:
        for rule in ruleset.get("rules") or []:
            if not isinstance(rule, dict) or not isinstance(rule.get("type"), str):
                continue
            rule_types.add(rule["type"])
            parameters = rule.get("parameters") or {}
            if rule["type"] == "required_status_checks":
                for check in parameters.get("required_status_checks") or []:
                    if isinstance(check, dict) and isinstance(check.get("context"), str):
                        required_contexts.add(check["context"])
            elif rule["type"] == "pull_request":
                pull_request_parameters.append(parameters)
                allowed_methods = parameters.get("allowed_merge_methods")
                if isinstance(allowed_methods, list) and all(
                    isinstance(method, str) for method in allowed_methods
                ):
                    merge_method_constraints.append(set(allowed_methods))
                approval_count = parameters.get("required_approving_review_count")
                if isinstance(approval_count, int) and not isinstance(approval_count, bool):
                    approval_counts.append(approval_count)

    # GitHub aggregates overlapping rulesets and applies the most restrictive
    # version of each rule: approvals use the maximum count, while allowed
    # merge methods are the intersection of every applicable allow-list.
    merge_methods = (
        set.intersection(*merge_method_constraints)
        if pull_request_parameters
        and len(merge_method_constraints) == len(pull_request_parameters)
        else set()
    )
    effective_approval_count = (
        max(approval_counts)
        if pull_request_parameters and len(approval_counts) == len(pull_request_parameters)
        else None
    )

    missing_rules = sorted(set(expected["required_rules"]) - rule_types)
    missing_status_checks = sorted(set(expected["required_status_checks"]) - required_contexts)

    # GitHub intentionally omits bypass_actors from GET ruleset responses
    # unless the caller has write access to that ruleset. A read-only audit
    # must report this as unknown rather than treating omission as no bypass.
    unverifiable_fields: list[str] = []
    for ruleset in matching:
        bypass_actors = ruleset.get("bypass_actors")
        if not isinstance(bypass_actors, list):
            unverifiable_fields.append(f"ruleset:{ruleset.get('id')}.bypass_actors")
        elif bypass_actors:
            missing_rules.append("bypass_actors")

    if "pull_request" in expected["required_rules"]:
        if not pull_request_parameters:
            missing_rules.append("pull_request")
        else:
            if not any(
                parameters.get("required_review_thread_resolution") is True
                for parameters in pull_request_parameters
            ):
                missing_rules.append("pull_request.thread_resolution")
            expected_approvals = expected.get("required_approving_review_count")
            if expected_approvals is not None and effective_approval_count != expected_approvals:
                missing_rules.append("pull_request.approving_review_count")
            expected_merge_methods = set(expected.get("required_merge_methods") or [])
            if expected_merge_methods and merge_methods != expected_merge_methods:
                missing_rules.append("pull_request.merge_methods")

    missing_rules = sorted(set(missing_rules))
    if missing_rules or missing_status_checks:
        status = "policy_gap"
    elif unverifiable_fields:
        status = "visibility_limited"
    else:
        status = "verified"
    result = {
        "repository": repository,
        "branch": branch,
        "branch_protected": branch_protected,
        "status": status,
        "active_rulesets": [
            {"id": item.get("id"), "name": item.get("name"), "source": item.get("source")}
            for item in matching
        ],
        "observed_rules": sorted(rule_types),
        "observed_status_checks": sorted(required_contexts),
        "missing_rules": missing_rules,
        "missing_status_checks": missing_status_checks,
        "unverifiable_fields": unverifiable_fields,
    }
    if status == "visibility_limited":
        result["reason"] = (
            "GitHub omitted bypass_actors because the audit caller lacks write access "
            "to the ruleset; a read-only token cannot verify whether bypass actors exist."
        )
    return result


def write_summary(report: dict[str, Any]) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return
    lines = [
        "# PEOS repository governance audit",
        "",
        "| Repository | Default branch | Result | Missing rules / checks |",
        "|---|---|---|---|",
    ]
    for result in report["results"]:
        gaps = ", ".join(
            result.get("missing_rules", [])
            + result.get("missing_status_checks", [])
            + result.get("unverifiable_fields", [])
        )
        if result["status"] in {"plan_limited", "visibility_limited", "protected_but_details_unavailable"}:
            gaps = result.get("reason", result["status"])
        elif not gaps:
            gaps = "—"
        lines.append(
            f"| {result['repository']} | {result['branch']} | {result['status']} | {gaps} |"
        )
    for result in report.get("skipped_repositories", []):
        lines.append(
            f"| {result['repository']} | {result['branch']} | not_checked | {result['reason']} |"
        )
    lines.extend([
        "",
        "This audit is read-only. It does not create, update or delete rulesets.",
        "A plan-limited or not-checked repository is unknown, not verified and not evidence of an absent ruleset.",
    ])
    with Path(summary_path).open("a", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument(
        "--sink-only",
        action="store_true",
        help="Audit only waelhe/Engineering-System when the read-only source App is not configured",
    )
    args = parser.parse_args(argv)
    sink_token = os.environ.get("GITHUB_TOKEN", "")
    source_token = os.environ.get("EGM_SOURCE_GITHUB_TOKEN", "")
    if not sink_token:
        print("GITHUB_TOKEN is required for the canonical sink repository", file=sys.stderr)
        return 2
    if not source_token and not args.sink_only:
        print(
            "EGM_SOURCE_GITHUB_TOKEN is required for a full multi-repository audit; "
            "use --sink-only for an explicitly partial local audit",
            file=sys.stderr,
        )
        return 2
    try:
        policy = load_policy(args.config)
        sink_repository = "waelhe/engineering-system"
        if args.sink_only:
            selected = [
                item for item in policy["repositories"]
                if item["repository"].lower() == sink_repository
            ]
            if len(selected) != 1:
                raise GovernanceAuditError(
                    "Sink-only audit requires exactly one waelhe/Engineering-System policy entry"
                )
            skipped_repositories = [
                {
                    "repository": item["repository"],
                    "branch": item["default_branch"],
                    "status": "not_checked",
                    "reason": "Source GitHub App credentials are not configured; only the canonical sink was audited.",
                }
                for item in policy["repositories"]
                if item["repository"].lower() != sink_repository
            ]
        else:
            selected = policy["repositories"]
            skipped_repositories = []
        results = [
            audit_repository(item, sink_token, source_token)
            for item in selected
        ]
        report = {
            "captured_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "policy_snapshot_date": policy.get("snapshot_date"),
            "results": results,
            "skipped_repositories": skipped_repositories,
            "summary": {
                "verified": sum(item["status"] == "verified" for item in results),
                "policy_gaps": sum(item["status"] == "policy_gap" for item in results),
                "plan_limited": sum(item["status"] == "plan_limited" for item in results),
                "protected_details_unavailable": sum(
                    item["status"] == "protected_but_details_unavailable" for item in results
                ),
                "visibility_limited": sum(item["status"] == "visibility_limited" for item in results),
                "not_checked": len(skipped_repositories),
            },
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        write_summary(report)
        return 1 if (
            report["summary"]["policy_gaps"] or report["summary"]["visibility_limited"]
        ) else 0
    except (GovernanceAuditError, OSError, ValueError, KeyError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
