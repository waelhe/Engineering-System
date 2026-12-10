from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_knowledge_validation_cancels_superseded_pull_request_runs():
    workflow = (ROOT / ".github" / "workflows" / "knowledge-validation.yml").read_text(encoding="utf-8")
    assert "concurrency:" in workflow
    assert "github.event.pull_request.number || github.run_id" in workflow
    assert "cancel-in-progress: true" in workflow


def test_knowledge_validation_enforces_append_only_guard_on_main_pushes():
    workflow = (ROOT / ".github" / "workflows" / "knowledge-validation.yml").read_text(encoding="utf-8")
    assert "Enforce append-only evidence history on main pushes" in workflow
    assert "github.event_name == 'push' && github.ref == 'refs/heads/main'" in workflow
    assert 'python tools/knowledge_guard.py --base "HEAD~1"' in workflow


def test_cross_repository_collector_is_manual_or_scheduled_and_never_checks_out_source_code():
    workflow = (ROOT / ".github" / "workflows" / "cross-repository-review-intake.yml").read_text(encoding="utf-8")
    assert "schedule:" in workflow
    assert "workflow_dispatch:" in workflow
    assert "actions/checkout@" in workflow
    assert "EGM_SOURCE_GITHUB_TOKEN" in workflow
    assert "GITHUB_TOKEN: ${{ github.token }}" in workflow
    assert "EGM_SINK_GITHUB_TOKEN: ${{ steps.publisher-token.outputs.token }}" in workflow
    assert "EGM_INTAKE_PUBLISHER_APP_CLIENT_ID" in workflow
    assert "EGM_INTAKE_PUBLISHER_APP_PRIVATE_KEY" in workflow
    assert "permission-pull-requests: read" in workflow
    assert "permission-issues: read" in workflow
    assert "permission-contents: write" in workflow  # Publisher App token only.
    job_permissions = workflow.split("    permissions:", 1)[1].split("    steps:", 1)[0]
    assert "actions: write" in job_permissions
    assert "contents: read" in job_permissions
    assert "contents: write" not in job_permissions
    assert "pull-requests: write" not in job_permissions


def test_review_signal_collector_uses_sink_only_publisher_app():
    workflow = (ROOT / ".github" / "workflows" / "review-signal-collector.yml").read_text(encoding="utf-8")
    assert "EGM_INTAKE_PUBLISHER_APP_CLIENT_ID" in workflow
    assert "EGM_INTAKE_PUBLISHER_APP_PRIVATE_KEY" in workflow
    assert "EGM_SINK_GITHUB_TOKEN: ${{ steps.publisher-token.outputs.token }}" in workflow
    assert "GITHUB_TOKEN: ${{ github.token }}" in workflow
    assert "permission-contents: write" in workflow
    job_permissions = workflow.split("    permissions:", 1)[1].split("    steps:", 1)[0]
    assert "actions: write" in job_permissions
    assert "contents: read" in job_permissions
    assert "contents: write" not in job_permissions
    assert "pull-requests: write" not in job_permissions


def test_sink_publisher_manifest_is_minimal_and_does_not_grant_source_or_actions_access():
    manifest = json.loads(
        (ROOT / "docs" / "operations" / "egm-intake-publisher-app-manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["hook_attributes"]["active"] is False
    assert manifest["default_permissions"] == {
        "contents": "write",
        "pull_requests": "write",
        "issues": "read",
    }
    assert "default_events" not in manifest or manifest["default_events"] == []


def test_governance_audit_has_separate_sink_and_read_only_source_tokens():
    workflow = (ROOT / ".github" / "workflows" / "repository-governance-audit.yml").read_text(encoding="utf-8")
    assert "EGM_SOURCE_GITHUB_TOKEN" in workflow
    assert "GITHUB_TOKEN: ${{ github.token }}" in workflow
    assert "permission-pull-requests: read" in workflow
    assert "permission-issues: read" in workflow
    assert "permission-administration: write" not in workflow


def test_w3_exact_head_evidence_workflow_uses_read_only_source_permissions():
    workflow = (ROOT / ".github" / "workflows" / "w3-pr-check-evidence.yml").read_text(encoding="utf-8")
    assert "schedule:" in workflow
    assert "workflow_dispatch:" in workflow
    assert "repositories: |" in workflow
    assert "app-java-v3" in workflow
    assert "permission-contents: read" in workflow
    assert "permission-pull-requests: read" in workflow
    assert "permission-checks: read" in workflow
    assert "permission-commit-statuses: read" in workflow
    assert "permission-contents: write" not in workflow
    assert "persist-credentials: false" in workflow
    assert "actions/upload-artifact@" in workflow
    assert "retention-days: 14" in workflow
    assert "python tools/capture_w3_pr_checks.py" in workflow
    assert "python tools/capture_w3_pr_queue.py --token-env GITHUB_TOKEN --write" in workflow
    assert "registry/peos/app-java-v3.w3-pr-queue.json" in workflow
    assert "registry/peos/app-java-v3.w3-pr-checks.json" in workflow
