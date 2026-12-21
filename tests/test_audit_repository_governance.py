from __future__ import annotations

import json

import pytest

import tools.audit_repository_governance as audit


def policy(required_checks=None):
    return {
        "schema_version": 1,
        "repositories": [
            {
                "repository": "owner/repo",
                "default_branch": "main",
                "expected": {
                    "required_rules": [
                        "deletion",
                        "non_fast_forward",
                        "required_linear_history",
                        "pull_request",
                        "required_status_checks",
                    ],
                    "required_approving_review_count": 0,
                    "require_thread_resolution": True,
                    "required_merge_methods": ["squash"],
                    "required_status_checks": required_checks if required_checks is not None else ["validate"],
                },
            }
        ],
    }


def matching_ruleset(checks=None):
    return {
        "id": 5,
        "name": "main governance",
        "target": "branch",
        "enforcement": "active",
        "source": "owner/repo",
        # Presence of an empty list represents a response from a caller
        # permitted to inspect bypass actors; omission is tested separately.
        "bypass_actors": [],
        "conditions": {"ref_name": {"include": ["refs/heads/main"], "exclude": []}},
        "rules": [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {"type": "required_linear_history"},
            {
                "type": "pull_request",
                "parameters": {
                    "required_approving_review_count": 0,
                    "required_review_thread_resolution": True,
                    "allowed_merge_methods": ["squash"],
                },
            },
            {
                "type": "required_status_checks",
                "parameters": {
                    "required_status_checks": [
                        {"context": name, "app_id": 15368}
                        for name in (checks if checks is not None else ["validate"])
                    ]
                },
            },
        ],
    }


def test_load_policy_requires_unique_repository_and_explicit_checks(tmp_path):
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(policy()), encoding="utf-8")
    loaded = audit.load_policy(path)
    assert loaded["repositories"][0]["repository"] == "owner/repo"

    invalid = policy() | {"repositories": policy()["repositories"] * 2}
    path.write_text(json.dumps(invalid), encoding="utf-8")
    with pytest.raises(audit.GovernanceAuditError, match="Duplicate repository"):
        audit.load_policy(path)


def test_audit_repository_verifies_exact_active_branch_policy(monkeypatch):
    details = matching_ruleset()
    calls = []

    def fake_api(path, token):
        calls.append(path)
        if path.endswith("/branches/main"):
            return {"name": "main", "protected": True}
        if path.endswith("/rulesets?includes_parents=true"):
            return [{"id": 5, "target": "branch", "enforcement": "active"}]
        if path.endswith("/rulesets/5"):
            return details
        raise AssertionError(path)

    monkeypatch.setattr(audit, "api_get", fake_api)
    result = audit.audit_repository(policy()["repositories"][0], "read-only-token")

    assert result["status"] == "verified"
    assert result["active_rulesets"] == [
        {"id": 5, "name": "main governance", "source": "owner/repo"}
    ]
    assert result["observed_status_checks"] == ["validate"]
    assert calls == [
        "/repos/owner/repo/branches/main",
        "/repos/owner/repo/rulesets?includes_parents=true",
        "/repos/owner/repo/rulesets/5",
    ]


def test_audit_repository_reports_missing_required_check(monkeypatch):
    details = matching_ruleset(checks=["different-check"])

    def fake_api(path, token):
        if path.endswith("/branches/main"):
            return {"protected": True}
        if path.endswith("/rulesets?includes_parents=true"):
            return [{"id": 5, "target": "branch", "enforcement": "active"}]
        if path.endswith("/rulesets/5"):
            return details
        raise AssertionError(path)

    monkeypatch.setattr(audit, "api_get", fake_api)
    result = audit.audit_repository(policy()["repositories"][0], "read-only-token")

    assert result["status"] == "policy_gap"
    assert result["missing_status_checks"] == ["validate"]
    assert result["missing_rules"] == []


def test_audit_repository_uses_most_restrictive_overlapping_ruleset_parameters(monkeypatch):
    first = matching_ruleset()
    second = matching_ruleset()
    for details, approvals, methods in (
        (first, 0, ["squash", "rebase"]),
        (second, 1, ["rebase"]),
    ):
        pull_request_rule = next(rule for rule in details["rules"] if rule["type"] == "pull_request")
        pull_request_rule["parameters"]["required_approving_review_count"] = approvals
        pull_request_rule["parameters"]["allowed_merge_methods"] = methods

    def fake_api(path, token):
        if path.endswith("/branches/main"):
            return {"protected": True}
        if path.endswith("/rulesets?includes_parents=true"):
            return [
                {"id": 5, "target": "branch", "enforcement": "active"},
                {"id": 6, "target": "branch", "enforcement": "active"},
            ]
        if path.endswith("/rulesets/5"):
            return first
        if path.endswith("/rulesets/6"):
            return second
        raise AssertionError(path)

    monkeypatch.setattr(audit, "api_get", fake_api)
    result = audit.audit_repository(policy()["repositories"][0], "read-only-token")

    assert result["status"] == "policy_gap"
    assert "pull_request.approving_review_count" in result["missing_rules"]
    assert "pull_request.merge_methods" in result["missing_rules"]


def test_audit_repository_accepts_compatible_overlapping_merge_method_constraints(monkeypatch):
    first = matching_ruleset()
    second = matching_ruleset()
    for details, methods in (
        (first, ["squash", "rebase"]),
        (second, ["squash"]),
    ):
        pull_request_rule = next(rule for rule in details["rules"] if rule["type"] == "pull_request")
        pull_request_rule["parameters"]["required_approving_review_count"] = 0
        pull_request_rule["parameters"]["allowed_merge_methods"] = methods

    def fake_api(path, token):
        if path.endswith("/branches/main"):
            return {"protected": True}
        if path.endswith("/rulesets?includes_parents=true"):
            return [
                {"id": 5, "target": "branch", "enforcement": "active"},
                {"id": 6, "target": "branch", "enforcement": "active"},
            ]
        if path.endswith("/rulesets/5"):
            return first
        if path.endswith("/rulesets/6"):
            return second
        raise AssertionError(path)

    monkeypatch.setattr(audit, "api_get", fake_api)
    result = audit.audit_repository(policy()["repositories"][0], "read-only-token")

    assert result["status"] == "verified"
    assert result["missing_rules"] == []


def test_audit_repository_does_not_call_plan_limited_private_repo_unprotected(monkeypatch):
    def fake_api(path, token):
        if path.endswith("/branches/main"):
            return {"protected": False}
        raise audit.GovernanceApiError(
            403,
            "Upgrade to GitHub Pro or make this repository public to enable this feature.",
        )

    monkeypatch.setattr(audit, "api_get", fake_api)
    result = audit.audit_repository(policy()["repositories"][0], "read-only-token")

    assert result["status"] == "plan_limited"
    assert result["branch_protected"] is False
    assert result["missing_rules"] == []


def test_audit_repository_distinguishes_unreadable_classic_protection(monkeypatch):
    def fake_api(path, token):
        if path.endswith("/branches/main"):
            return {"protected": True}
        if path.endswith("/rulesets?includes_parents=true"):
            return []
        raise AssertionError(path)

    monkeypatch.setattr(audit, "api_get", fake_api)
    result = audit.audit_repository(policy()["repositories"][0], "read-only-token")

    assert result["status"] == "protected_but_details_unavailable"
    assert "classic protection details" in result["reason"]


def test_audit_repository_ignores_non_matching_inactive_ruleset(monkeypatch):
    inactive = matching_ruleset()
    inactive["enforcement"] = "disabled"

    def fake_api(path, token):
        if path.endswith("/branches/main"):
            return {"protected": False}
        if path.endswith("/rulesets?includes_parents=true"):
            return [inactive]
        raise AssertionError(path)

    monkeypatch.setattr(audit, "api_get", fake_api)
    result = audit.audit_repository(policy()["repositories"][0], "read-only-token")

    assert result["status"] == "policy_gap"
    assert "required_status_checks" in result["missing_rules"]


def test_audit_repository_rejects_bypass_actors_even_when_rules_otherwise_match(monkeypatch):
    details = matching_ruleset()
    details["bypass_actors"] = [{"actor_id": 1, "actor_type": "RepositoryRole", "bypass_mode": "always"}]

    def fake_api(path, token):
        if path.endswith("/branches/main"):
            return {"protected": True}
        if path.endswith("/rulesets?includes_parents=true"):
            return [{"id": 5, "target": "branch", "enforcement": "active"}]
        if path.endswith("/rulesets/5"):
            return details
        raise AssertionError(path)

    monkeypatch.setattr(audit, "api_get", fake_api)
    result = audit.audit_repository(policy()["repositories"][0], "read-only-token")

    assert result["status"] == "policy_gap"
    assert "bypass_actors" in result["missing_rules"]


def test_audit_repository_uses_source_token_for_non_sink_repository(monkeypatch):
    observed_tokens = []

    def fake_api(path, token):
        observed_tokens.append((path, token))
        if path.endswith("/branches/main"):
            return {"protected": True}
        if path.endswith("/rulesets?includes_parents=true"):
            return [{"id": 5, "target": "branch", "enforcement": "active"}]
        if path.endswith("/rulesets/5"):
            return matching_ruleset()
        raise AssertionError(path)

    monkeypatch.setattr(audit, "api_get", fake_api)
    audit.audit_repository(policy()["repositories"][0], "sink-token", "source-read-only-token")

    assert observed_tokens
    assert all(token == "source-read-only-token" for _, token in observed_tokens)


def test_audit_repository_uses_sink_token_only_for_engineering_system(monkeypatch):
    sink_policy = policy()["repositories"][0] | {"repository": "waelhe/Engineering-System"}
    observed_tokens = []

    def fake_api(path, token):
        observed_tokens.append(token)
        if path.endswith("/branches/main"):
            return {"protected": True}
        if path.endswith("/rulesets?includes_parents=true"):
            return [{"id": 5, "target": "branch", "enforcement": "active"}]
        if path.endswith("/rulesets/5"):
            return matching_ruleset()
        raise AssertionError(path)

    monkeypatch.setattr(audit, "api_get", fake_api)
    audit.audit_repository(sink_policy, "sink-token", "source-read-only-token")

    assert observed_tokens
    assert set(observed_tokens) == {"sink-token"}



def test_sink_only_cli_audits_sink_and_reports_external_repositories_not_checked(
    tmp_path, monkeypatch, capsys
):
    sink = policy()["repositories"][0] | {"repository": "waelhe/Engineering-System"}
    external = policy()["repositories"][0] | {"repository": "waelhe/app-java-v3"}
    config = tmp_path / "policy.json"
    config.write_text(json.dumps({"schema_version": 1, "repositories": [sink, external]}), encoding="utf-8")
    monkeypatch.setenv("GITHUB_TOKEN", "sink-token")
    monkeypatch.delenv("EGM_SOURCE_GITHUB_TOKEN", raising=False)

    calls = []

    def fake_api(path, token):
        calls.append((path, token))
        if path.endswith("/branches/main"):
            return {"name": "main", "protected": True}
        if path.endswith("/rulesets?includes_parents=true"):
            return [{"id": 5, "target": "branch", "enforcement": "active"}]
        if path.endswith("/rulesets/5"):
            return matching_ruleset()
        raise AssertionError(path)

    monkeypatch.setattr(audit, "api_get", fake_api)

    assert audit.main(["--config", str(config), "--sink-only"]) == 0
    report = json.loads(capsys.readouterr().out)

    assert [item["repository"] for item in report["results"]] == ["waelhe/Engineering-System"]
    assert report["results"][0]["status"] == "verified"
    assert report["skipped_repositories"] == [
        {
            "repository": "waelhe/app-java-v3",
            "branch": "main",
            "status": "not_checked",
            "reason": "Source GitHub App credentials are not configured; only the canonical sink was audited.",
        }
    ]
    assert report["summary"]["not_checked"] == 1
    assert all(token == "sink-token" for _, token in calls)


def test_sink_only_cli_fails_closed_when_canonical_sink_policy_is_missing(tmp_path, monkeypatch, capsys):
    config = tmp_path / "policy.json"
    config.write_text(json.dumps(policy()), encoding="utf-8")
    monkeypatch.setenv("GITHUB_TOKEN", "sink-token")
    monkeypatch.delenv("EGM_SOURCE_GITHUB_TOKEN", raising=False)

    assert audit.main(["--config", str(config), "--sink-only"]) == 2
    assert "exactly one waelhe/Engineering-System" in capsys.readouterr().err


def test_audit_repository_is_visibility_limited_when_read_only_api_hides_bypass_actors(monkeypatch):
    details = matching_ruleset()
    details.pop("bypass_actors")

    def fake_api(path, token):
        if path.endswith("/branches/main"):
            return {"protected": True}
        if path.endswith("/rulesets?includes_parents=true"):
            return [{"id": 5, "target": "branch", "enforcement": "active"}]
        if path.endswith("/rulesets/5"):
            return details
        raise AssertionError(path)

    monkeypatch.setattr(audit, "api_get", fake_api)
    result = audit.audit_repository(policy()["repositories"][0], "read-only-token")

    assert result["status"] == "visibility_limited"
    assert result["unverifiable_fields"] == ["ruleset:5.bypass_actors"]
    assert result["missing_rules"] == []
    assert "cannot verify whether bypass actors exist" in result["reason"]


def test_targets_branch_matches_glob_patterns_and_honors_exclusions():
    ruleset = matching_ruleset()
    ruleset["conditions"]["ref_name"]["include"] = ["refs/heads/*"]
    assert audit.targets_branch(ruleset, "main") is True

    ruleset["conditions"]["ref_name"]["include"] = ["refs/heads/main*"]
    assert audit.targets_branch(ruleset, "main") is True

    ruleset["conditions"]["ref_name"]["exclude"] = ["refs/heads/main"]
    assert audit.targets_branch(ruleset, "main") is False


def test_sink_only_cli_fails_closed_when_bypass_actor_visibility_is_limited(
    tmp_path, monkeypatch, capsys
):
    sink = policy()["repositories"][0] | {"repository": "waelhe/Engineering-System"}
    config = tmp_path / "policy.json"
    config.write_text(
        json.dumps({"schema_version": 1, "repositories": [sink]}), encoding="utf-8"
    )
    monkeypatch.setenv("GITHUB_TOKEN", "sink-token")
    monkeypatch.delenv("EGM_SOURCE_GITHUB_TOKEN", raising=False)

    def fake_api(path, token):
        if path.endswith("/branches/main"):
            return {"protected": True}
        if path.endswith("/rulesets?includes_parents=true"):
            return [{"id": 5, "target": "branch", "enforcement": "active"}]
        if path.endswith("/rulesets/5"):
            details = matching_ruleset()
            details.pop("bypass_actors")
            return details
        raise AssertionError(path)

    monkeypatch.setattr(audit, "api_get", fake_api)

    assert audit.main(["--config", str(config), "--sink-only"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["results"][0]["status"] == "visibility_limited"
    assert report["summary"]["visibility_limited"] == 1


def test_audit_repository_rejects_extra_effective_merge_methods(monkeypatch):
    first = matching_ruleset()
    second = matching_ruleset()
    for details in (first, second):
        pull_request_rule = next(rule for rule in details["rules"] if rule["type"] == "pull_request")
        pull_request_rule["parameters"]["allowed_merge_methods"] = ["squash", "rebase"]

    def fake_api(path, token):
        if path.endswith("/branches/main"):
            return {"protected": True}
        if path.endswith("/rulesets?includes_parents=true"):
            return [
                {"id": 5, "target": "branch", "enforcement": "active"},
                {"id": 6, "target": "branch", "enforcement": "active"},
            ]
        if path.endswith("/rulesets/5"):
            return first
        if path.endswith("/rulesets/6"):
            return second
        raise AssertionError(path)

    monkeypatch.setattr(audit, "api_get", fake_api)
    result = audit.audit_repository(policy()["repositories"][0], "read-only-token")
    assert result["status"] == "policy_gap"
    assert "pull_request.merge_methods" in result["missing_rules"]


def test_github_ref_patterns_keep_single_star_within_one_path_segment():
    assert audit.github_ref_pattern_matches("refs/heads/*", "refs/heads/main")
    assert not audit.github_ref_pattern_matches("refs/heads/*", "refs/heads/release/stable")
    assert audit.github_ref_pattern_matches("refs/heads/release/*", "refs/heads/release/stable")
    assert not audit.github_ref_pattern_matches("refs/heads/release/*", "refs/heads/release/stable/hotfix")


def test_github_ref_double_star_matches_nested_segments_and_exclusions():
    assert audit.github_ref_pattern_matches("refs/heads/release/**/*", "refs/heads/release/stable")
    assert audit.github_ref_pattern_matches("refs/heads/release/**/*", "refs/heads/release/stable/hotfix")
    ruleset = {
        "conditions": {"ref_name": {
            "include": ["refs/heads/release/**/*"],
            "exclude": ["refs/heads/release/private/**/*"],
        }}
    }
    assert audit.targets_branch(ruleset, "release/stable/hotfix")
    assert not audit.targets_branch(ruleset, "release/private/stable/hotfix")
