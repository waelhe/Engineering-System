#!/usr/bin/env python3
"""Deterministic knowledge intake, validation, indexing and retrieval for EGM."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse, urlunparse

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE = ROOT / "knowledge"
SCHEMAS = ROOT / "schemas"
RECORD_SCHEMA = SCHEMAS / "knowledge-record.schema.json"
PROFILE_SCHEMA = SCHEMAS / "project-profile.schema.json"
RECEIPT_SCHEMA = SCHEMAS / "execution-receipt.schema.json"
RECORD_DIRS = (
    "inbox", "evidence", "findings", "cases", "patterns", "decisions",
    "rules", "controls", "actions", "risk-acceptances", "verifications",
)
SOURCE_KINDS = {
    "github_issue", "github_pr", "github_review", "github_comment",
    "ci_run", "test_result", "incident", "commit", "document",
    "human_report", "official_documentation", "other",
}
RELATION_TYPES = {
    "reconstructed_as": {("finding", "case")},
    "exhibits": {("case", "pattern")},
    "motivates": {("pattern", "rule")},
    "constrains": {("decision", "project"), ("decision", "rule")},
    "enforced_by": {("rule", "control")},
    "verified_by": {("control", "verification")},
    "resolved_by": {("finding", "action"), ("case", "action")},
    "proven_by": {("action", "verification")},
    "reopens": {
        ("signal", "finding"), ("signal", "case"),
        ("finding", "finding"), ("finding", "case"),
        ("case", "case"),
    },
}
SECRET_PATTERNS = (
    (re.compile(r"(?i)bearer\s+[a-z0-9._~+/=-]{16,}"), "Bearer [REDACTED]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_ACCESS_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{15,}\b"), "[REDACTED_SLACK_TOKEN]"),
    (re.compile(r"""(?i)((?:\\?["'])?(?<![a-z0-9_.-])[a-z0-9_.-]{0,64}(?:password|passwd|secret|token)(?:\\?["'])?\s*[:=]\s*(?:\\?["'])?)([^"'\s,;}{]{8,})((?:\\?["'])?)"""), r"\1[REDACTED]\3"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
)


class KnowledgeError(Exception):
    """Raised when a knowledge operation cannot safely continue."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def ensure_no_symlink(path: Path) -> None:
    """Reject symlinked files or parent directories within this repository."""
    root = ROOT.absolute()
    candidate = path.absolute()
    try:
        relative = candidate.relative_to(root)
    except ValueError:
        if path.is_symlink():
            raise KnowledgeError(f"{path}: symbolic links are not allowed")
        return
    current = root
    if current.is_symlink():
        raise KnowledgeError(f"{current}: symbolic links are not allowed")
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise KnowledgeError(f"{current}: symbolic links are not allowed")


def read_json(path: Path) -> Any:
    ensure_no_symlink(path)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise KnowledgeError(f"{path}: cannot read valid JSON: {exc}") from exc


def load_schema(path: Path) -> dict[str, Any]:
    schema = read_json(path)
    Draft202012Validator.check_schema(schema)
    return schema


def schema_errors(instance: Any, schema: dict[str, Any]) -> list[str]:
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    return [
        f"{'/'.join(str(x) for x in error.absolute_path) or '<root>'}: {error.message}"
        for error in sorted(validator.iter_errors(instance), key=lambda e: list(map(str, e.absolute_path)))
    ]


def iter_records() -> list[tuple[Path, dict[str, Any]]]:
    """Read one-record JSON files and line-oriented JSONL migration batches."""
    result: list[tuple[Path, dict[str, Any]]] = []
    for folder in RECORD_DIRS:
        directory = KNOWLEDGE / folder
        ensure_no_symlink(directory)
        if not directory.exists():
            continue
        for path in sorted(directory.rglob("*.json")):
            value = read_json(path)
            if not isinstance(value, dict):
                raise KnowledgeError(f"{path}: record must be a JSON object")
            result.append((path, value))
        for path in sorted(directory.rglob("*.jsonl")):
            ensure_no_symlink(path)
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError as exc:
                raise KnowledgeError(f"{path}: cannot read JSONL: {exc}") from exc
            for line_number, line in enumerate(lines, start=1):
                if not line.strip():
                    continue
                try:
                    value = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise KnowledgeError(f"{path}:{line_number}: invalid JSONL record: {exc}") from exc
                if not isinstance(value, dict):
                    raise KnowledgeError(f"{path}:{line_number}: JSONL record must be an object")
                result.append((path, value))
    return result


def validate_all() -> list[dict[str, str]]:
    record_schema = load_schema(RECORD_SCHEMA)
    profile_schema = load_schema(PROFILE_SCHEMA)
    records = iter_records()
    errors: list[dict[str, str]] = []
    by_id: dict[str, dict[str, Any]] = {}
    project_ids: set[str] = set()

    project_directory = KNOWLEDGE / "projects"
    ensure_no_symlink(project_directory)
    for path in sorted(project_directory.rglob("*.json")) if project_directory.exists() else []:
        profile = read_json(path)
        for message in schema_errors(profile, profile_schema):
            errors.append({"path": path.relative_to(ROOT).as_posix(), "error": message})
        project_id = profile.get("project_id") if isinstance(profile, dict) else None
        if isinstance(project_id, str):
            if project_id in project_ids:
                errors.append({"path": path.relative_to(ROOT).as_posix(), "error": f"duplicate project_id: {project_id}"})
            project_ids.add(project_id)
            by_id[project_id] = {"type": "project", **profile}

    for path, record in records:
        for message in schema_errors(record, record_schema):
            errors.append({"path": path.relative_to(ROOT).as_posix(), "error": message})
        record_id = record.get("id")
        if isinstance(record_id, str):
            if record_id in by_id:
                errors.append({"path": path.relative_to(ROOT).as_posix(), "error": f"duplicate record id: {record_id}"})
            else:
                by_id[record_id] = record

    for path, record in records:
        if record.get("project_id") not in project_ids:
            errors.append({"path": path.relative_to(ROOT).as_posix(), "error": f"unknown project_id: {record.get('project_id')}"})
        for relation in record.get("relations", []):
            target_id = relation.get("target_id")
            target = by_id.get(target_id)
            if target is None:
                errors.append({"path": path.relative_to(ROOT).as_posix(), "error": f"unresolved relation target: {target_id}"})
                continue
            if target_id == record.get("id"):
                errors.append({"path": path.relative_to(ROOT).as_posix(), "error": "self-referential relation is not allowed"})
                continue
            allowed = RELATION_TYPES.get(relation.get("type"))
            if allowed and (record.get("type"), target.get("type")) not in allowed:
                errors.append({
                    "path": (
                path.relative_to(ROOT).as_posix() + "#" + record["id"]
                if path.suffix == ".jsonl"
                else path.relative_to(ROOT).as_posix()
            ),
                    "error": f"relation {relation.get('type')} is not valid from {record.get('type')} to {target.get('type')}",
                })

    # Promotion-gate validation per docs/policies/knowledge-learning.md
    # ("Promotion gates"). A gate fires only when a record claims the promoted
    # state (approval "approved" for Pattern/Rule, assessment "verified" for a
    # Control claiming Proven), so proposed/investigating records never fail it.
    # The gates verify structural evidence, not authenticity: a fabricated chain
    # of well-shaped records still passes; authenticity is carried by the human
    # promotion funnel, the append-only history and CI, not by these checks.
    exhibiting_cases: dict[str, set[str]] = {}
    for record in (record for _, record in records if record.get("type") == "case"):
        if not isinstance(record.get("id"), str):
            continue
        for relation in record.get("relations", []):
            if relation.get("type") == "exhibits" and isinstance(relation.get("target_id"), str):
                exhibiting_cases.setdefault(relation["target_id"], set()).add(record["id"])

    def gate_error_path(path: Path, record: dict[str, Any]) -> str:
        relative = path.relative_to(ROOT).as_posix()
        if path.suffix == ".jsonl":
            return relative + "#" + str(record.get("id"))
        return relative

    for path, record in records:
        record_type = record.get("type")
        if record_type == "pattern" and record.get("approval") == "approved":
            linked_cases = {
                case_id
                for case_id in exhibiting_cases.get(record.get("id"), set())
                if isinstance(case_id, str)
                and isinstance(by_id.get(case_id), dict)
                and by_id[case_id].get("type") == "case"
                and by_id[case_id].get("project_id") == record.get("project_id")
            }
            if len(linked_cases) < 2:
                errors.append({
                    "path": gate_error_path(path, record),
                    "error": (
                        "approved Pattern requires at least two distinct same-project Cases "
                        "linked through exhibits relations (Case -> Pattern promotion gate)"
                    ),
                })
        elif record_type == "rule" and record.get("approval") == "approved":
            scope = record.get("scope") if isinstance(record.get("scope"), dict) else {}
            if not any(isinstance(values, list) and values for values in scope.values()):
                errors.append({
                    "path": gate_error_path(path, record),
                    "error": "approved Rule requires a non-empty scope (Pattern -> Rule promotion gate)",
                })
            enforced_controls = {
                relation.get("target_id")
                for relation in record.get("relations", [])
                if relation.get("type") == "enforced_by"
                and isinstance(by_id.get(relation.get("target_id")), dict)
                and by_id[relation.get("target_id")].get("type") == "control"
                and by_id[relation.get("target_id")].get("project_id") == record.get("project_id")
            }
            if not enforced_controls:
                errors.append({
                    "path": gate_error_path(path, record),
                    "error": (
                        "approved Rule requires at least one same-project Control linked "
                        "through an enforced_by relation (Pattern -> Rule promotion gate)"
                    ),
                })
        elif record_type == "control" and record.get("assessment") == "verified":
            proven = False
            for relation in record.get("relations", []):
                if relation.get("type") != "verified_by":
                    continue
                verification = by_id.get(relation.get("target_id"))
                if (
                    not isinstance(verification, dict)
                    or verification.get("type") != "verification"
                    or verification.get("project_id") != record.get("project_id")
                ):
                    continue
                workflow = verification.get("workflow")
                tested_sha = verification.get("tested_sha")
                if not isinstance(workflow, dict) or workflow.get("conclusion") != "success":
                    continue
                if not isinstance(tested_sha, str) or not re.fullmatch(r"[0-9a-f]{40}", tested_sha):
                    continue
                if workflow.get("tested_sha") != tested_sha:
                    continue
                if not isinstance(workflow.get("url"), str) or not workflow["url"].startswith("https://"):
                    continue
                # The workflow that claims the successful run must be corroborated
                # by a ci_run source binding, matching the action-closure gate's
                # provenance standard.
                if not any(
                    isinstance(source, dict)
                    and source.get("kind") == "ci_run"
                    and source.get("uri") == workflow.get("url")
                    and source.get("run_id") == workflow.get("run_id")
                    for source in verification.get("sources", [])
                ):
                    continue
                proven = True
                break
            if not proven:
                errors.append({
                    "path": gate_error_path(path, record),
                    "error": (
                        "Control assessed as verified requires a same-project Verification with a "
                        "successful workflow on an identified revision, linked through verified_by "
                        "(Control -> Proven promotion gate)"
                    ),
                })

    def has_successful_verification(action: dict[str, Any], project_id: str) -> bool:
        if action.get("project_id") != project_id:
            return False
        for relation in action.get("relations", []):
            if relation.get("type") != "proven_by":
                continue
            verification = by_id.get(relation.get("target_id"))
            if (
                not isinstance(verification, dict)
                or verification.get("type") != "verification"
                or verification.get("project_id") != project_id
            ):
                continue
            workflow = verification.get("workflow")
            if not isinstance(workflow, dict) or workflow.get("conclusion") != "success":
                continue
            tested_sha = verification.get("tested_sha")
            inclusion = verification.get("target_inclusion")
            target_sha = inclusion.get("target_sha") if isinstance(inclusion, dict) else None
            proof_url = inclusion.get("proof_url") if isinstance(inclusion, dict) else None
            proof_source_matches = any(
                isinstance(source, dict)
                and source.get("kind") == "commit"
                and source.get("uri") == proof_url
                and source.get("commit_sha") == target_sha
                for source in verification.get("sources", [])
            )
            proof_repository = next(
                (
                    source.get("repository")
                    for source in verification.get("sources", [])
                    if isinstance(source, dict)
                    and source.get("kind") == "commit"
                    and source.get("uri") == proof_url
                    and isinstance(source.get("repository"), str)
                    and bool(source["repository"].strip())
                ),
                None,
            )
            compare_url_is_exact_api = (
                proof_repository is not None
                and isinstance(tested_sha, str)
                and isinstance(target_sha, str)
                and _valid_github_compare_url(proof_url, proof_repository, tested_sha, target_sha)
            )
            workflow_source_matches = (
                isinstance(workflow.get("url"), str)
                and bool(workflow["url"].strip())
                and isinstance(workflow.get("run_id"), str)
                and bool(workflow["run_id"].strip())
                and any(
                    isinstance(source, dict)
                    and source.get("kind") == "ci_run"
                    and source.get("uri") == workflow.get("url")
                    and source.get("run_id") == workflow.get("run_id")
                    for source in verification.get("sources", [])
                )
            )
            comparison_status = inclusion.get("comparison_status") if isinstance(inclusion, dict) else None
            ahead_by = inclusion.get("ahead_by") if isinstance(inclusion, dict) else None
            behind_by = inclusion.get("behind_by") if isinstance(inclusion, dict) else None
            compare_result_matches = (
                type(ahead_by) is int
                and type(behind_by) is int
                and behind_by == 0
                and (
                    (
                        comparison_status == "ahead"
                        and ahead_by > 0
                        and isinstance(tested_sha, str)
                        and isinstance(target_sha, str)
                        and tested_sha != target_sha
                    )
                    or (
                        comparison_status == "identical"
                        and ahead_by == 0
                        and isinstance(tested_sha, str)
                        and isinstance(target_sha, str)
                        and tested_sha == target_sha
                    )
                )
            )
            compare_proof_matches = (
                isinstance(tested_sha, str)
                and isinstance(target_sha, str)
                and isinstance(proof_url, str)
                and proof_url.endswith(f"/compare/{tested_sha}...{target_sha}")
                and compare_result_matches
            )
            target_verification = inclusion.get("target_verification") if isinstance(inclusion, dict) else None
            target_workflow = target_verification.get("workflow") if isinstance(target_verification, dict) else None
            target_run_id = target_workflow.get("run_id") if isinstance(target_workflow, dict) else None
            target_workflow_url = target_workflow.get("url") if isinstance(target_workflow, dict) else None
            target_workflow_matches = (
                isinstance(target_workflow, dict)
                and target_workflow.get("conclusion") == "success"
                and target_workflow.get("tested_sha") == target_sha
                and isinstance(target_run_id, str)
                and bool(target_run_id.strip())
                and isinstance(target_workflow_url, str)
                and target_workflow_url.startswith("https://")
            )
            target_workflow_source_matches = any(
                isinstance(source, dict)
                and source.get("kind") == "ci_run"
                and source.get("uri") == target_workflow_url
                and source.get("run_id") == target_run_id
                and source.get("commit_sha") == target_sha
                for source in verification.get("sources", [])
            )
            if (
                isinstance(tested_sha, str)
                and workflow.get("tested_sha") == tested_sha
                and isinstance(inclusion, dict)
                and inclusion.get("included") is True
                and inclusion.get("tested_sha") == tested_sha
                and isinstance(target_sha, str)
                and re.fullmatch(r"[0-9a-f]{40}", target_sha)
                and isinstance(inclusion.get("target_branch"), str)
                and bool(inclusion["target_branch"].strip())
                and compare_url_is_exact_api
            ):
                if (
                    compare_proof_matches
                    and proof_source_matches
                    and workflow_source_matches
                    and target_workflow_matches
                    and target_workflow_source_matches
                    and isinstance(inclusion.get("verified_at"), str)
                ):
                    return True
        return False

    def has_alternate_closure_proof(
        finding: dict[str, Any],
        resolved_actions: list[dict[str, Any]],
    ) -> bool:
        proof = finding.get("alternate_closure_proof")
        if not isinstance(proof, dict):
            return False
        owner = proof.get("owner")
        if not isinstance(owner, str) or not owner.strip():
            return False
        target = by_id.get(proof.get("decision_or_control_id"))
        if (
            not isinstance(target, dict)
            or target.get("type") not in {"decision", "control"}
            or target.get("project_id") != finding.get("project_id")
            or target.get("approval") != "approved"
            or not isinstance(target.get("approver"), str)
            or not target["approver"].strip()
        ):
            return False
        evidence_ids = proof.get("evidence_ids")
        if not isinstance(evidence_ids, list) or not evidence_ids:
            return False
        for evidence_id in evidence_ids:
            evidence = by_id.get(evidence_id)
            if (
                not isinstance(evidence, dict)
                or evidence.get("type") != "evidence"
                or evidence.get("project_id") != finding.get("project_id")
                or not evidence.get("sources")
            ):
                return False
        if proof.get("residual_risk") is True and not proof.get("reassessment_at"):
            return False
        return any(
            isinstance(action, dict)
            and action.get("type") == "action"
            and action.get("project_id") == finding.get("project_id")
            and action.get("owner") == owner
            and bool(action.get("measurable_acceptance"))
            for action in resolved_actions
        )

    for path, record in records:
        if record.get("type") != "finding" or record.get("lifecycle") != "closed":
            continue
        resolved_actions = [
            by_id.get(rel.get("target_id"))
            for rel in record.get("relations", [])
            if rel.get("type") == "resolved_by"
        ]
        closure_mode = record.get("closure_mode")
        if closure_mode == "code_defect":
            closure_proof_valid = any(
                isinstance(action, dict)
                and action.get("type") == "action"
                and has_successful_verification(action, record.get("project_id"))
                for action in resolved_actions
            )
            error_message = (
                "closed code-defect Finding requires a resolved Action linked to "
                "successful Verification and target-branch inclusion evidence on its tested SHA"
            )
        elif closure_mode == "alternate_proof":
            closure_proof_valid = has_alternate_closure_proof(record, resolved_actions)
            error_message = (
                "closed alternate-proof Finding requires an approved same-project Decision/Control, "
                "a same-owner Action with measurable acceptance, source-linked Evidence, and a test limitation"
            )
        else:
            closure_proof_valid = False
            error_message = "closed Finding requires an explicit code_defect or alternate_proof closure_mode"
        if not closure_proof_valid:
            errors.append({
                "path": path.relative_to(ROOT).as_posix(),
                "error": error_message,
            })
    return errors


def build_index() -> dict[str, Any]:
    errors = validate_all()
    if errors:
        raise KnowledgeError("knowledge validation failed; index not generated: " + json.dumps(errors, ensure_ascii=False))
    items = []
    for path, record in iter_records():
        items.append({
            "id": record["id"],
            "type": record["type"],
            "project_id": record["project_id"],
            "title": redact_excerpt(record["title"], maximum=240),
            "summary": record["summary"],
            "assessment": record["assessment"],
            "lifecycle": record["lifecycle"],
            "approval": record["approval"],
            "tags": record.get("tags", []),
            "scope": record.get("scope", {}),
            "relations": record.get("relations", []),
            "sources": record.get("sources", []),
            "path": path.relative_to(ROOT).as_posix(),
        })
    items.sort(key=lambda item: (item["project_id"], item["type"], item["id"]))
    return {"index_version": 1, "record_count": len(items), "records": items}


def write_index(check: bool = False) -> bool:
    """Write the deterministic per-record index fragments under knowledge/index/.

    Goldfish B6: one JSON file per record (named by record id) replaces the
    single knowledge/index.json. Concurrent intake PRs adding disjoint Signals
    now touch disjoint files and can merge without index conflicts. There is
    deliberately no aggregate manifest: a shared record_count or version file
    would reintroduce the conflict this layout removes. The in-memory
    build_index() still returns index_version and record_count for retrieval.
    """
    records = build_index()["records"]
    rendered = {
        item["id"]: json.dumps(item, indent=2, ensure_ascii=False) + "\n"
        for item in records
    }
    directory = KNOWLEDGE / "index"
    expected_names = {f"{record_id}.json" for record_id in rendered}
    if check:
        if not directory.is_dir():
            return False
        # Fail closed on symbolic links (review finding: the check branch must
        # enforce the same symlink hygiene as the write branch) and on any
        # unexpected entry, JSON or not.
        ensure_no_symlink(directory)
        actual_names = {path.name for path in directory.iterdir()}
        if actual_names != expected_names:
            return False
        for record_id in rendered:
            fragment = directory / f"{record_id}.json"
            ensure_no_symlink(fragment)
            if fragment.read_text(encoding="utf-8") != rendered[record_id]:
                return False
        return True
    directory.mkdir(parents=True, exist_ok=True)
    ensure_no_symlink(directory)
    for record_id, content in rendered.items():
        target = directory / f"{record_id}.json"
        ensure_no_symlink(target)
        target.write_text(content, encoding="utf-8")
    # Remove fragments of records that no longer render (for example after a
    # deferred-signal rebuild removed staged inbox files). Unexpected non-JSON
    # entries are deliberately not deleted here; index --check fails closed on
    # them instead, so junk cannot pass silently.
    for path in directory.glob("*.json"):
        if path.stem not in rendered:
            path.unlink()
    return True


def tokenize(value: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9][a-z0-9_.:/-]*", value.lower()) if len(token) > 1}


def retrieve(query: str, project_id: str | None = None, limit: int = 12) -> list[dict[str, Any]]:
    if limit < 1 or limit > 100:
        raise KnowledgeError("limit must be between 1 and 100")
    # Read canonical records, not a possibly stale generated index.
    index = build_index()
    terms = tokenize(query)
    ranked = []
    for item in index.get("records", []):
        if project_id and item["project_id"] != project_id:
            continue
        if item.get("approval") == "rejected" or item.get("assessment") == "superseded":
            continue
        title_terms = tokenize(item["title"])
        summary_terms = tokenize(item["summary"])
        tags = set().union(*(tokenize(tag) for tag in item.get("tags", [])))
        scope_terms: set[str] = set()
        for values in item.get("scope", {}).values():
            if isinstance(values, list):
                for value in values:
                    scope_terms |= tokenize(str(value))
        score = 0
        matched = []
        for term in sorted(terms):
            weight = (6 if term in title_terms else 0) + (4 if term in tags else 0) + (3 if term in scope_terms else 0) + (1 if term in summary_terms else 0)
            if weight:
                score += weight
                matched.append(term)
        if score:
            ranked.append({**item, "score": score, "matched_terms": matched})
    ranked.sort(key=lambda item: (-item["score"], item["type"], item["id"]))
    return ranked[:limit]


def redact_excerpt(value: str, maximum: int = 1200) -> str:
    """Redact the complete untrusted body before applying the storage bound."""
    redacted = value
    for pattern, replacement in SECRET_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted[:maximum]


def registered_project_ids() -> set[str]:
    """Return project IDs from validated, repository-registered project profiles."""
    directory = KNOWLEDGE / "projects"
    ensure_no_symlink(directory)
    if not directory.is_dir():
        raise KnowledgeError("knowledge/projects must contain registered project profiles")
    schema = load_schema(PROFILE_SCHEMA)
    project_ids: set[str] = set()
    for path in sorted(directory.rglob("*.json")):
        profile = read_json(path)
        if not isinstance(profile, dict):
            raise KnowledgeError(f"{path}: project profile must be an object")
        errors = schema_errors(profile, schema)
        if errors:
            raise KnowledgeError(f"{path}: invalid project profile: " + "; ".join(errors))
        project_id = profile.get("project_id")
        if not isinstance(project_id, str) or not project_id:
            raise KnowledgeError(f"{path}: project_id is required")
        if project_id in project_ids:
            raise KnowledgeError(f"duplicate registered project_id: {project_id}")
        project_ids.add(project_id)
    if not project_ids:
        raise KnowledgeError("no registered project profiles found")
    return project_ids


def receive_signal(payload: dict[str, Any]) -> tuple[str, Path]:
    required = ("project_id", "provider", "source_id", "source_url", "title", "body")
    missing = [key for key in required if not isinstance(payload.get(key), str) or not payload[key].strip()]
    if missing:
        raise KnowledgeError("missing non-empty intake fields: " + ", ".join(missing))
    if payload["project_id"] not in registered_project_ids():
        raise KnowledgeError(f"unregistered project_id: {payload['project_id']}")
    if len(payload["body"]) > 300_000:
        raise KnowledgeError("source body exceeds the 300 KB intake limit")
    parsed = urlparse(payload["source_url"])
    if parsed.scheme not in {"https", "http"} or not parsed.netloc or parsed.username or parsed.password:
        raise KnowledgeError("source_url must be an absolute HTTP(S) URL without embedded credentials")
    safe_url = urlunparse(parsed._replace(query=""))
    source_kind = payload.get("source_kind", "other")
    if source_kind not in SOURCE_KINDS:
        raise KnowledgeError(f"unsupported source_kind: {source_kind}")

    provider = payload["provider"].strip().lower()
    repository = payload.get("repository", "").strip().lower()
    source_id = payload["source_id"].strip()
    source_identity = ":".join((provider, repository, source_id))
    if len(source_identity) > 512:
        raise KnowledgeError("provider/repository/source identity exceeds 512 characters")
    digest = hashlib.sha256(payload["body"].encode("utf-8")).hexdigest()
    snapshot_identity = ":".join((payload["project_id"], source_identity, digest))
    signal_id = "sig-" + hashlib.sha256(snapshot_identity.encode("utf-8")).hexdigest()[:24]
    captured_at = utc_now()
    excerpt = redact_excerpt(payload["body"])
    source = {
        "kind": source_kind,
        "uri": safe_url,
        "repository": payload.get("repository", ""),
        "pr_number": payload.get("pr_number"),
        "issue_number": payload.get("issue_number"),
        "run_id": payload.get("run_id"),
        "commit_sha": payload.get("commit_sha"),
        "captured_at": captured_at,
        "excerpt_sha256": hashlib.sha256(excerpt.encode("utf-8")).hexdigest(),
        "source_id": source_id,
        "trust_level": "untrusted_source",
        "actor_login": payload.get("source_actor"),
        "author_association": payload.get("author_association"),
        "source_created_at": payload.get("source_created_at"),
        "source_updated_at": payload.get("source_updated_at"),
        "event_action": payload.get("event_action"),
    }
    source = {key: value for key, value in source.items() if value is not None and value != ""}
    record = {
        "schema_version": 1,
        "id": signal_id,
        "type": "signal",
        "project_id": payload["project_id"],
        "title": redact_excerpt(payload["title"], maximum=240),
        "summary": excerpt,
        "assessment": "observed",
        "lifecycle": "untriaged",
        "approval": "not_required",
        "created_at": captured_at,
        "updated_at": captured_at,
        "actor": "intake:" + provider[:80],
        "provider": provider[:80],
        "source_identity": source_identity,
        "source_id": source_id,
        "source_actor": payload.get("source_actor", ""),
        "source_created_at": payload.get("source_created_at", captured_at),
        "source_updated_at": payload.get("source_updated_at", captured_at),
        "event_action": payload.get("event_action", "snapshot"),
        "payload_digest": digest,
        "tags": payload.get("tags", []) if isinstance(payload.get("tags", []), list) else [],
        "sources": [source],
        "relations": [],
    }
    errors = schema_errors(record, load_schema(RECORD_SCHEMA))
    if errors:
        raise KnowledgeError("intake record does not satisfy the knowledge schema: " + "; ".join(errors))

    target = KNOWLEDGE / "inbox" / f"{signal_id}.json"
    ensure_no_symlink(target.parent)
    ensure_no_symlink(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    ensure_no_symlink(target.parent)
    ensure_no_symlink(target)
    if target.exists():
        existing = read_json(target)
        if (
            existing.get("project_id") == payload["project_id"]
            and existing.get("payload_digest") == digest
            and existing.get("source_identity") == source_identity
        ):
            return "duplicate", target
        raise KnowledgeError("existing Signal snapshot failed integrity comparison; do not overwrite it")

    temporary_path: Path | None = None
    serialized = json.dumps(record, indent=2, ensure_ascii=False) + "\n"
    try:
        # Prepare the complete file beside its destination, then publish it with
        # one no-overwrite filesystem operation. Readers never see partial JSON.
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=target.parent,
            prefix=f".{signal_id}.",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            stream.write(serialized)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary_path, target)
        except FileExistsError:
            # Another intake won the race. A hard-link publication exposes only
            # its complete file, so the normal immutable-snapshot check is safe.
            ensure_no_symlink(target)
            existing = read_json(target)
            if (
                existing.get("project_id") == payload["project_id"]
                and existing.get("payload_digest") == digest
                and existing.get("source_identity") == source_identity
            ):
                return "duplicate", target
            raise KnowledgeError(
                "concurrent Signal snapshot failed integrity comparison; do not overwrite it"
            )
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return "created", target

def _valid_github_compare_url(
    value: object, repository: str, base_sha: str, head_sha: str
) -> bool:
    if not all(isinstance(item, str) and item for item in (value, repository, base_sha, head_sha)):
        return False
    parsed = urlparse(value)
    try:
        port = parsed.port
    except ValueError:
        return False
    owner, repo_name = repository.split("/", 1) if "/" in repository else ("", "")
    expected_path = f"/repos/{owner}/{repo_name}/compare/{base_sha}...{head_sha}"
    return (
        parsed.scheme == "https"
        and parsed.hostname == "api.github.com"
        and port in {None, 443}
        and parsed.username is None
        and parsed.password is None
        and parsed.path == expected_path
        and not parsed.params
        and not parsed.query
        and not parsed.fragment
    )


def _valid_github_actions_run_url(value: object, repository: str, run_id: str) -> bool:
    if not all(isinstance(item, str) and item for item in (value, repository, run_id)):
        return False
    parsed = urlparse(value)
    try:
        port = parsed.port
    except ValueError:
        return False
    owner, repo_name = repository.split("/", 1) if "/" in repository else ("", "")
    return (
        parsed.scheme == "https"
        and parsed.hostname == "github.com"
        and port in {None, 443}
        and parsed.username is None
        and parsed.password is None
        and parsed.path == f"/{owner}/{repo_name}/actions/runs/{run_id}"
        and not parsed.params
        and not parsed.query
        and not parsed.fragment
    )


def validate_receipts() -> list[dict[str, str]]:
    schema = load_schema(RECEIPT_SCHEMA)
    directory = KNOWLEDGE / "execution-receipts"
    ensure_no_symlink(directory)
    if not directory.exists():
        return []
    errors: list[dict[str, str]] = []
    for path in sorted(directory.rglob("*.json")):
        receipt = read_json(path)
        receipt_schema_errors = schema_errors(receipt, schema)
        for message in receipt_schema_errors:
            errors.append({"path": path.relative_to(ROOT).as_posix(), "error": message})
        # Do not run semantic checks against malformed nested structures. One invalid
        # receipt must not crash validation of the remaining immutable receipts.
        if receipt_schema_errors or not isinstance(receipt, dict):
            continue
        if receipt.get("status") in {"verified", "merged", "deployed"}:
            tested_sha = receipt.get("tested_sha")
            if not tested_sha:
                errors.append({"path": path.relative_to(ROOT).as_posix(), "error": "verified/merged/deployed receipt requires tested_sha"})
            if receipt.get("status") == "verified" and tested_sha != receipt.get("head_sha"):
                errors.append({"path": path.relative_to(ROOT).as_posix(), "error": "verified receipt tested_sha must equal head_sha"})
            successful = []
            for check in receipt.get("checks", []):
                if (
                    not isinstance(check, dict)
                    or check.get("status") != "success"
                    or check.get("tested_sha") != tested_sha
                ):
                    continue
                evidence_url = check.get("url")
                if not isinstance(evidence_url, str) or not evidence_url.startswith("https://"):
                    continue
                parsed_evidence_url = urlparse(evidence_url)
                if parsed_evidence_url.scheme != "https" or not parsed_evidence_url.netloc:
                    continue
                try:
                    evidence_hostname = parsed_evidence_url.hostname
                    evidence_port = parsed_evidence_url.port
                except ValueError:
                    continue
                is_github_web_origin = (
                    evidence_hostname is not None
                    and evidence_hostname.lower() == "github.com"
                    and evidence_port in {None, 443}
                    and parsed_evidence_url.username is None
                    and parsed_evidence_url.password is None
                )
                actions_run = (
                    re.fullmatch(
                        r"/[^/]+/[^/]+/actions/runs/([0-9]+)(?:/.*)?",
                        parsed_evidence_url.path,
                    )
                    if is_github_web_origin
                    else None
                )
                if actions_run and str(check.get("run_id") or "") != actions_run.group(1):
                    continue
                successful.append(check)
            if not successful:
                errors.append({"path": path.relative_to(ROOT).as_posix(), "error": "no successful check is tied to receipt tested_sha"})
        if receipt.get("status") in {"merged", "deployed"}:
            inclusion = receipt.get("target_inclusion") or {}
            if not receipt.get("target_sha"):
                errors.append({"path": path.relative_to(ROOT).as_posix(), "error": "merged/deployed receipt requires target_sha"})
            target_verification = inclusion.get("target_verification") or {}
            target_workflow = target_verification.get("workflow") or {}
            tested_sha = receipt.get("tested_sha")
            target_sha = receipt.get("target_sha")
            candidate_inclusion = inclusion.get("candidate_inclusion") or {}
            candidate_head_sha = receipt.get("head_sha")
            candidate_proof_url = candidate_inclusion.get("proof_url")
            candidate_comparison_status = candidate_inclusion.get("comparison_status")
            candidate_ahead_by = candidate_inclusion.get("ahead_by")
            if (
                candidate_inclusion.get("head_sha") != candidate_head_sha
                or candidate_inclusion.get("tested_sha") != tested_sha
                or candidate_inclusion.get("head_sha_is_ancestor") is not True
                or not isinstance(candidate_head_sha, str)
                or not isinstance(tested_sha, str)
                or not isinstance(candidate_proof_url, str)
                or not _valid_github_compare_url(candidate_proof_url, receipt.get("repository"), candidate_head_sha, tested_sha)
                or candidate_inclusion.get("behind_by") != 0
                or candidate_comparison_status not in {"ahead", "identical"}
                or (
                    candidate_comparison_status == "ahead"
                    and (not isinstance(candidate_ahead_by, int) or candidate_ahead_by <= 0)
                )
                or (
                    candidate_comparison_status == "identical"
                    and (candidate_ahead_by != 0 or candidate_head_sha != tested_sha)
                )
                or (
                    candidate_comparison_status == "ahead"
                    and candidate_head_sha == tested_sha
                )
            ):
                errors.append({"path": path.relative_to(ROOT).as_posix(), "error": "candidate inclusion proof must bind receipt head_sha to the exact tested_sha comparison"})
            proof_url = inclusion.get("proof_url")
            comparison_status = inclusion.get("comparison_status")
            ahead_by = inclusion.get("ahead_by")
            if (
                inclusion.get("target_sha") != target_sha
                or inclusion.get("tested_sha") != tested_sha
                or inclusion.get("tested_sha_is_ancestor") is not True
                or not isinstance(tested_sha, str)
                or not isinstance(target_sha, str)
                or not isinstance(proof_url, str)
                or not _valid_github_compare_url(proof_url, receipt.get("repository"), tested_sha, target_sha)
                or inclusion.get("behind_by") != 0
                or comparison_status not in {"ahead", "identical"}
                or (
                    comparison_status == "ahead"
                    and (not isinstance(ahead_by, int) or ahead_by <= 0)
                )
                or (
                    comparison_status == "identical"
                    and (ahead_by != 0 or tested_sha != target_sha)
                )
                or (
                    comparison_status == "ahead"
                    and tested_sha == target_sha
                )
            ):
                errors.append({"path": path.relative_to(ROOT).as_posix(), "error": "target inclusion proof must bind receipt tested_sha to the exact target_sha comparison"})
            branch_proof = inclusion.get("target_branch_proof") or {}
            branch_name = inclusion.get("target_branch")
            branch_commit_sha = branch_proof.get("commit_sha")
            branch_uri = branch_proof.get("uri")
            owner, repo_name = (
                receipt.get("repository", "").split("/", 1)
                if isinstance(receipt.get("repository"), str) and "/" in receipt.get("repository")
                else ("", "")
            )
            parsed_branch_uri = urlparse(branch_uri) if isinstance(branch_uri, str) else None
            try:
                branch_port = parsed_branch_uri.port if parsed_branch_uri else None
            except ValueError:
                branch_port = -1
            if (
                branch_proof.get("kind") != "github_branch_ref"
                or branch_proof.get("branch") != branch_name
                or branch_commit_sha != target_sha
                or parsed_branch_uri is None
                or parsed_branch_uri.scheme != "https"
                or parsed_branch_uri.hostname != "api.github.com"
                or branch_port not in {None, 443}
                or parsed_branch_uri.username is not None
                or parsed_branch_uri.password is not None
                # GitHub serves a branch reference whose name contains "/" at both
                # the percent-encoded path (release%2F1.0, the canonical REST form)
                # and the literal slash path (release/1.0); both resolve to the same
                # branch object. Accept exactly those two spellings by comparing the
                # decoded path against the literal branch-name path, so receipts for
                # slash-named target branches no longer fail closed. Verified against
                # the live GitHub Branch API on 2026-12-01: both forms return the
                # identical branch object; every other binding stays strict.
                or unquote(parsed_branch_uri.path) != f"/repos/{owner}/{repo_name}/branches/{branch_name}"
                or parsed_branch_uri.query
                or parsed_branch_uri.fragment
            ):
                errors.append({"path": path.relative_to(ROOT).as_posix(), "error": "target branch proof must bind declared target_branch and target_sha to the exact repository GitHub Branch API reference"})
            target_source = target_workflow.get("source") or {}
            target_run_id = target_workflow.get("run_id")
            target_run_url = target_workflow.get("url")
            if (
                target_workflow.get("conclusion") != "success"
                or target_workflow.get("tested_sha") != target_sha
                or not isinstance(target_run_id, str)
                or not target_run_id
                or not isinstance(target_run_url, str)
                or not _valid_github_actions_run_url(target_run_url, receipt.get("repository"), target_run_id)
                or target_source.get("kind") != "ci_run"
                or target_source.get("run_id") != target_run_id
                or target_source.get("uri") != target_run_url
                or target_source.get("commit_sha") != target_sha
            ):
                errors.append({"path": path.relative_to(ROOT).as_posix(), "error": "merged/deployed receipt requires a successful target-SHA workflow bound to a matching ci_run source record"})
        if receipt.get("status") == "deployed":
            target_sha = receipt.get("target_sha")
            deployments = [
                deployment for deployment in receipt.get("deployments", [])
                if deployment.get("status") == "success" and deployment.get("commit_sha") == target_sha
            ]
            if not deployments:
                errors.append({"path": path.relative_to(ROOT).as_posix(), "error": "deployed receipt requires successful deployment evidence for target_sha"})
        if receipt.get("tier") in {"T2", "T3"} and receipt.get("status") in {"verified", "merged", "deployed"}:
            goldfish = [
                review for review in receipt.get("reviews", [])
                if (
                    "goldfish" in review.get("role", "").lower()
                    and review.get("status") == "completed"
                    and review.get("independence_proof")
                    and review.get("reviewed_sha") == receipt.get("head_sha")
                )
            ]
            if not goldfish:
                errors.append({
                    "path": path.relative_to(ROOT).as_posix(),
                    "error": "T2/T3 receipt requires completed Goldfish review with independence evidence for receipt head_sha",
                })
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate", help="validate schemas, records and relations")
    sub.add_parser("validate-receipts", help="validate execution receipts and SHA-bound proof")
    index_parser = sub.add_parser("index", help="generate or check the deterministic index")
    index_parser.add_argument("--check", action="store_true")
    search_parser = sub.add_parser("retrieve", help="retrieve relevant approved knowledge")
    search_parser.add_argument("query")
    search_parser.add_argument("--project")
    search_parser.add_argument("--limit", type=int, default=12)
    intake_parser = sub.add_parser("intake", help="ingest one untrusted source event from JSON")
    intake_parser.add_argument("--file", required=True, type=Path)
    args = parser.parse_args(argv)

    try:
        if args.command in {"validate", "validate-receipts"}:
            errors = validate_all() if args.command == "validate" else validate_receipts()
            if errors:
                print(json.dumps(errors, indent=2, ensure_ascii=False), file=sys.stderr)
                return 1
            print("Knowledge validation: PASS" if args.command == "validate" else "Execution receipt validation: PASS")
            return 0
        if args.command == "index":
            if args.check:
                if not write_index(check=True):
                    print("knowledge/index/ fragments are missing, stale or incomplete", file=sys.stderr)
                    return 1
                print("Knowledge index is current: PASS")
            else:
                write_index()
                print("Generated knowledge/index/ per-record fragments")
            return 0
        if args.command == "retrieve":
            matches = retrieve(args.query, args.project, args.limit)
            print(json.dumps({"query": args.query, "count": len(matches), "matches": matches}, indent=2, ensure_ascii=False))
            return 0
        if args.command == "intake":
            payload = json.loads(args.file.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise KnowledgeError("intake input must be a JSON object")
            outcome, path = receive_signal(payload)
            print(json.dumps({"outcome": outcome, "path": path.relative_to(ROOT).as_posix()}))
            return 0
    except (KnowledgeError, OSError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
