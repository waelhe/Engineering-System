from __future__ import annotations
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest
from urllib.parse import parse_qs, urlsplit
import tools.egm_knowledge as knowledge
import tools.github_review_intake as intake

def test_api_pages_reads_all_pages(monkeypatch):
    calls=[]
    def fake(method,path,token,payload=None):
        calls.append(path)
        page=int(parse_qs(urlsplit(path).query)["page"][0])
        return [{"id":page*100+i} for i in range(100 if page==1 else 2)]
    monkeypatch.setattr(intake,"api_request",fake)
    assert len(intake.api_pages("/repos/owner/repo/pulls/1/reviews","token"))==102
    assert len(calls)==2

def test_workflow_run_accepts_only_trusted_capture_and_deduplicates_pr_numbers(monkeypatch):
    def fake(method, path, token, payload=None):
        if path.endswith("/actions/workflows/review-signal-capture.yml"):
            return {"id": 700}
        return {"name":intake.CAPTURE_WORKFLOW,"workflow_id":700,
            "path":".github/workflows/review-signal-capture.yml","event":"pull_request_review",
            "status":"completed","conclusion":"success",
            "repository":{"full_name":"owner/repo"},"pull_requests":[{"number":42},{"number":42},{"number":43}]}
    monkeypatch.setattr(intake,"api_request",fake)
    assert intake.resolve_pr_numbers("owner/repo","token","workflow_run",
        {"workflow_run":{"id":17}},None,7,50)==[42,43]


def test_workflow_run_metadata_uses_actions_token_not_publisher_token(monkeypatch):
    observed = []

    def fake(method, path, token, payload=None):
        observed.append((method, path, token))
        if path.endswith("/actions/workflows/review-signal-capture.yml"):
            return {"id": 700}
        if path.endswith("/pulls/42"):
            return {
                "head": {
                    "ref": "feature/reviewed-change",
                    "repo": {"full_name": "owner/repo"},
                }
            }
        return {
            "name": intake.CAPTURE_WORKFLOW,
            "workflow_id": 700,
            "path": ".github/workflows/review-signal-capture.yml",
            "event": "pull_request_review",
            "status": "completed",
            "conclusion": "success",
            "repository": {"full_name": "owner/repo"},
            "pull_requests": [{"number": 42}],
        }

    monkeypatch.setattr(intake, "api_request", fake)
    assert intake.resolve_pr_numbers(
        "owner/repo", "publisher-token", "workflow_run",
        {"workflow_run": {"id": 17}}, None, 7, 50,
        actions_token="workflow-actions-token",
    ) == [42]

    assert len(observed) == 3
    assert all(token == "workflow-actions-token" for _, _, token in observed[:2])
    assert observed[2] == (
        "GET", "/repos/owner/repo/pulls/42", "publisher-token"
    )
    assert all(method == "GET" for method, _, _ in observed)


@pytest.mark.parametrize(
    ("changed", "message"),
    [
        ({"workflow_id": 701}, "workflow ID mismatch"),
        ({"path": ".github/workflows/untrusted.yml"}, "path does not match"),
        ({"event": "push"}, "not an allowed review signal event"),
        ({"repository": {"full_name": "attacker/repo"}}, "another repository"),
    ],
)
def test_workflow_run_rejects_each_trust_boundary_independently(monkeypatch, changed, message):
    trusted_run = {
        "name": intake.CAPTURE_WORKFLOW,
        "workflow_id": 700,
        "path": ".github/workflows/review-signal-capture.yml",
        "event": "pull_request_review",
        "status": "completed",
        "conclusion": "success",
        "repository": {"full_name": "owner/repo"},
        "pull_requests": [{"number": 12}],
    }

    def fake(method, path, token, payload=None):
        if path.endswith("/actions/workflows/review-signal-capture.yml"):
            return {"id": 700}
        return {**trusted_run, **changed}

    monkeypatch.setattr(intake, "api_request", fake)
    with pytest.raises(intake.IntakeError, match=message):
        intake.resolve_pr_numbers(
            "owner/repo", "token", "workflow_run",
            {"workflow_run": {"id": 5}}, None, 7, 50,
        )


def test_prepare_branch_starts_only_from_trusted_default_branch(monkeypatch):
    events = []

    def fake_api(method, path, token, payload=None):
        assert method == "GET"
        assert path == "/repos/owner/repo"
        return {"default_branch": "main"}

    def fake_git_with_token(arguments, token):
        events.append(("fetch", tuple(arguments), token))

    def fake_git(*args, **kwargs):
        events.append(("git", args))

    monkeypatch.setattr(intake, "api_request", fake_api)
    monkeypatch.setattr(intake, "git_with_token", fake_git_with_token)
    monkeypatch.setattr(intake, "git", fake_git)
    branch, base = intake.prepare_branch("owner/repo", "secret", "12345", "2")

    git_calls = [event[1] for event in events if event[0] == "git"]
    assert branch == "automation/knowledge-intake-12345-2"
    assert base == "main"
    assert events[0] == ("fetch", ("fetch", "origin", "main", "--no-tags"), "secret")
    assert ("checkout", "-B", branch, "refs/remotes/origin/main") in git_calls
    assert not any("pulls?state=open" in " ".join(call) for call in git_calls)
    assert not any(call[0] == "merge" for call in git_calls)
    checkout_index = next(i for i, event in enumerate(events)
                          if event == ("git", ("checkout", "-B", branch, "refs/remotes/origin/main")))
    config_index = next(i for i, event in enumerate(events)
                        if event == ("git", ("config", "user.name", "EGM Knowledge Intake Bot")))
    assert events.index(("fetch", ("fetch", "origin", "main", "--no-tags"), "secret")) < checkout_index
    assert config_index < checkout_index


def test_child_environment_drops_github_credentials(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "must-not-leak")
    monkeypatch.setenv("GH_TOKEN", "must-not-leak-either")
    monkeypatch.setenv("EGM_SOURCE_GITHUB_TOKEN", "source-must-not-leak")
    monkeypatch.setenv("EGM_SINK_GITHUB_TOKEN", "publisher-must-not-leak")
    environment = intake.unprivileged_child_environment()
    assert "GITHUB_TOKEN" not in environment
    assert "GH_TOKEN" not in environment
    assert "EGM_SOURCE_GITHUB_TOKEN" not in environment
    assert "EGM_SINK_GITHUB_TOKEN" not in environment


def test_source_payload_redacts_secrets_before_its_size_limit():
    private_key = (
        "-----BEGIN PRIVATE KEY-----\\n"
        + ("SOURCE-PAYLOAD-SECRET-" * 1000)
        + "\\n-----END PRIVATE KEY-----"
    )
    review = {
        "id": 102,
        "body": ("x" * (intake.MAX_SOURCE_BODY - 2000)) + private_key,
        "user": {"login": "reviewer"},
        "created_at": "2026-11-14T00:00:00Z",
    }

    payload = intake.source_payload(
        "owner/repo", "sample-project", {"number": 9},
        review, "github_review", "workflow_run",
    )

    assert "SOURCE-PAYLOAD-SECRET" not in payload["body"]
    assert "BEGIN PRIVATE KEY" not in payload["body"]



def test_publish_batch_defers_when_same_signal_is_in_a_pending_intake_pr(monkeypatch):
    calls = []

    def fake_git(*args, **kwargs):
        calls.append(args)
        if args[:3] == ("diff", "--cached", "--quiet"):
            return subprocess.CompletedProcess(args, 1, stdout="", stderr="")
        if args[:3] == ("diff", "--cached", "--name-only"):
            return subprocess.CompletedProcess(
                args, 0, stdout="knowledge/inbox/sig-same-snapshot.json\0", stderr=""
            )
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    def fake_api_pages(path, token):
        if path.startswith("/repos/owner/repo/pulls?"):
            return [{
                "number": 17,
                "draft": False,
                "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
                "head": {"ref": "automation/knowledge-intake-123-1", "repo": {"full_name": "owner/repo"}},
            }]
        if path == "/repos/owner/repo/pulls/17/files":
            return [{"filename": "knowledge/inbox/sig-same-snapshot.json"}]
        raise AssertionError(f"unexpected API page: {path}")

    monkeypatch.setattr(intake, "git", fake_git)
    monkeypatch.setattr(intake, "api_pages", fake_api_pages)

    result = intake.publish_batch("owner/repo", "token", "automation/knowledge-intake-456-1", "main")

    assert result == {
        "deferred": True,
        "reason": "equivalent_signal_batch_pending",
        "overlapping_signal_count": 1,
    }
    assert not any(args and args[0] in {"commit", "push"} for args in calls)


def test_pending_intake_pr_does_not_suppress_unrelated_signal_paths(monkeypatch):
    pages = {
        "/repos/owner/repo/pulls?state=open&sort=created&direction=desc": [{
            "number": 18,
            "draft": True,
            "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
            "head": {"ref": "automation/knowledge-intake-123-1", "repo": {"full_name": "owner/repo"}},
        }],
        "/repos/owner/repo/pulls/18/files": [
            {"filename": "knowledge/inbox/sig-another-snapshot.json"}
        ],
    }

    monkeypatch.setattr(intake, "api_pages", lambda path, token: pages[path])

    pending = intake.pending_intake_signal_paths("owner/repo", "token", "main")

    assert pending == {"knowledge/inbox/sig-another-snapshot.json"}



def test_review_signal_binds_author_sha_and_source_link():
    review={"id":101,"state":"CHANGES_REQUESTED","body":"Please fix this.",
        "html_url":"https://github.com/owner/repo/pull/9#pullrequestreview-101",
        "user":{"login":"reviewer"},"author_association":"MEMBER",
        "submitted_at":"2026-11-13T20:00:00Z","commit_id":"b"*40}
    payload=intake.source_payload("owner/repo","sample-project",{"number":9},review,"github_review","workflow_run")
    assert payload["repository"] == "owner/repo"
    assert payload["source_id"]=="github_review-101" and payload["source_actor"]=="reviewer"
    assert payload["commit_sha"]=="b"*40
    assert json.loads(payload["body"])["state"]=="CHANGES_REQUESTED"



def test_publish_batch_filters_only_pending_signals_and_publishes_new_signal(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    inbox = tmp_path / "knowledge" / "inbox"
    inbox.mkdir(parents=True)
    (inbox / "sig-pending.json").write_text("{}", encoding="utf-8")
    (inbox / "sig-new.json").write_text("{}", encoding="utf-8")
    calls = []
    staged_paths = {
        "knowledge/inbox/sig-pending.json",
        "knowledge/inbox/sig-new.json",
    }

    def fake_git(*args, **kwargs):
        calls.append(args)
        if args[:3] == ("diff", "--cached", "--quiet"):
            return subprocess.CompletedProcess(args, 1, stdout="", stderr="")
        if args[:3] == ("diff", "--cached", "--name-only"):
            return subprocess.CompletedProcess(args, 0, stdout="\0".join(sorted(staged_paths)) + "\0", stderr="")
        if args and args[0] == "reset":
            staged_paths.discard(args[-1])
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    def fake_api_pages(path, token):
        if path.startswith("/repos/owner/repo/pulls?"):
            return [{
                "number": 18,
                "draft": False,
                "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
                "head": {"ref": "automation/knowledge-intake-123-1", "repo": {"full_name": "owner/repo"}},
            }]
        if path == "/repos/owner/repo/pulls/18/files":
            return [{"filename": "knowledge/inbox/sig-pending.json"}]
        raise AssertionError(f"unexpected API page: {path}")

    published = []
    monkeypatch.setattr(intake, "git", fake_git)
    monkeypatch.setattr(intake, "api_pages", fake_api_pages)
    monkeypatch.setattr(intake, "run_trusted_python", lambda *args: published.append(args))
    api_calls = []
    def fake_api_request(method, path, token, payload=None):
        api_calls.append((method, path, payload, token))
        if path == "/repos/owner/repo/pulls":
            return {
                "number": 19,
                "html_url": "https://github.com/owner/repo/pull/19",
                "head": {"ref": "automation/knowledge-intake-456-1", "sha": "a" * 40},
                "base": {"ref": "main"},
            }
        if path.endswith("/actions/workflows/knowledge-validation.yml/dispatches"):
            return None
        raise AssertionError(f"unexpected API request: {method} {path}")

    pushes = []
    monkeypatch.setattr(intake, "git_push", lambda branch, token: pushes.append((branch, token)))
    monkeypatch.setattr(intake, "api_request", fake_api_request)

    result = intake.publish_batch(
        "owner/repo", "publisher-token", "automation/knowledge-intake-456-1", "main",
        actions_token="workflow-actions-token",
    )

    assert result["number"] == 19
    assert result["validation"] == {
        "status": "dispatched",
        "workflow": "knowledge-validation.yml",
        "trusted_ref": "main",
        "head_sha": "a" * 40,
    }
    assert pushes == [("automation/knowledge-intake-456-1", "publisher-token")]
    assert published == [("tools/egm_knowledge.py", "index")]
    assert ("commit", "-m", "Capture trusted GitHub review signals") in calls
    assert any(
        method == "POST"
        and path.endswith("/actions/workflows/knowledge-validation.yml/dispatches")
        and payload == {
            "ref": "main",
            "inputs": {
                "intake_pr_number": "19",
                "intake_head_ref": "automation/knowledge-intake-456-1",
                "intake_head_sha": "a" * 40,
                "intake_base_ref": "main",
            },
        }
        and token == "workflow-actions-token"
        for method, path, payload, token in api_calls
    )
    assert any(
        method == "POST" and path == "/repos/owner/repo/pulls"
        and token == "publisher-token"
        for method, path, payload, token in api_calls
    )
    assert "knowledge/inbox/sig-pending.json" not in staged_paths
    assert "knowledge/inbox/sig-new.json" in staged_paths
    assert not (inbox / "sig-pending.json").exists()
    assert (inbox / "sig-new.json").exists()


def test_pending_intake_pr_ignores_removed_signal_files(monkeypatch):
    pages = {
        "/repos/owner/repo/pulls?state=open&sort=created&direction=desc": [{
            "number": 21,
            "draft": False,
            "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
            "head": {"ref": "automation/knowledge-intake-321-1", "repo": {"full_name": "owner/repo"}},
        }],
        "/repos/owner/repo/pulls/21/files": [
            {"filename": "knowledge/inbox/sig-removed.json", "status": "removed"},
            {"filename": "knowledge/inbox/sig-current.json", "status": "added"},
        ],
    }

    monkeypatch.setattr(intake, "api_pages", lambda path, token: pages[path])

    pending = intake.pending_intake_signal_paths("owner/repo", "token", "main")

    assert pending == {"knowledge/inbox/sig-current.json"}

def test_publish_batch_noops_when_no_generated_paths_exist(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "knowledge").mkdir()
    calls = []

    def fake_git(*args, **kwargs):
        calls.append(args)
        if args[:3] == ("diff", "--cached", "--quiet"):
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
        raise AssertionError(f"unexpected git call: {args}")

    monkeypatch.setattr(intake, "git", fake_git)

    result = intake.publish_batch("owner/repo", "token", "automation/knowledge-intake-456-1", "main")

    assert result is None
    assert not any(args and args[0] == "add" for args in calls)




def test_git_push_scopes_token_to_temporary_askpass_environment(monkeypatch):
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["environment"] = kwargs["env"]
        askpass = Path(kwargs["env"]["GIT_ASKPASS"])
        captured["askpass"] = askpass
        assert askpass.is_file()
        assert kwargs["env"]["EGM_GIT_TOKEN"] == "secret-token"
        script = askpass.read_text(encoding="utf-8")
        assert script.startswith("#!/bin/sh\n")
        assert 'printf "%s\\n" "x-access-token"' in script
        assert 'printf "%s\\n" "$EGM_GIT_TOKEN"' in script
        assert "secret-token" not in " ".join(command)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(intake.subprocess, "run", fake_run)
    monkeypatch.setenv("GITHUB_TOKEN", "ambient-token")

    intake.git_push("automation/knowledge-intake-9-1", "secret-token")

    assert captured["command"] == ["git", "push", "--set-upstream", "origin", "automation/knowledge-intake-9-1"]
    assert "GITHUB_TOKEN" not in captured["environment"]
    assert not captured["askpass"].exists()


def _open_automation_pr(number, branch):
    return {
        "number": number,
        "draft": True,
        "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
        "head": {"ref": branch, "repo": {"full_name": "owner/repo"}},
    }


def test_publish_batch_defers_when_open_intake_pr_cap_is_reached(monkeypatch):
    """Goldfish B7: no new intake PR is created once the cap is reached."""
    calls = []

    def fake_git(*args, **kwargs):
        calls.append(args)
        if args[:3] == ("diff", "--cached", "--quiet"):
            return subprocess.CompletedProcess(args, 1, stdout="", stderr="")
        if args[:3] == ("diff", "--cached", "--name-only"):
            return subprocess.CompletedProcess(
                args, 0, stdout="knowledge/inbox/sig-fresh-snapshot.json\0", stderr=""
            )
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    open_prs = [
        _open_automation_pr(30 + i, f"automation/knowledge-intake-{100 + i}-1")
        for i in range(intake.MAX_OPEN_INTAKE_PRS)
    ]

    def fake_api_pages(path, token):
        if path.startswith("/repos/owner/repo/pulls?"):
            return open_prs
        if path.startswith("/repos/owner/repo/pulls/") and path.endswith("/files"):
            return []
        raise AssertionError(f"unexpected API page: {path}")

    monkeypatch.setattr(intake, "git", fake_git)
    monkeypatch.setattr(intake, "api_pages", fake_api_pages)

    result = intake.publish_batch(
        "owner/repo", "token", "automation/knowledge-intake-999-1", "main"
    )

    assert result["deferred"] is True
    assert result["reason"] == "open_intake_pr_cap_reached"
    assert result["open_intake_pr_count"] == intake.MAX_OPEN_INTAKE_PRS
    assert not any(args and args[0] in {"commit", "push"} for args in calls)


def test_publish_batch_publishes_below_the_open_intake_pr_cap(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "knowledge" / "inbox").mkdir(parents=True)
    (tmp_path / "knowledge/inbox/sig-fresh.json").write_text("{}", encoding="utf-8")

    def fake_git(*args, **kwargs):
        if args[:3] == ("diff", "--cached", "--quiet"):
            return subprocess.CompletedProcess(args, 1, stdout="", stderr="")
        if args[:3] == ("diff", "--cached", "--name-only"):
            return subprocess.CompletedProcess(
                args, 0, stdout="knowledge/inbox/sig-fresh.json\0", stderr=""
            )
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    open_prs = [
        _open_automation_pr(30 + i, f"automation/knowledge-intake-{100 + i}-1")
        for i in range(intake.MAX_OPEN_INTAKE_PRS - 1)
    ]

    def fake_api_pages(path, token):
        if path.startswith("/repos/owner/repo/pulls?"):
            return open_prs
        if path.startswith("/repos/owner/repo/pulls/") and path.endswith("/files"):
            return []
        raise AssertionError(f"unexpected API page: {path}")

    pushed = []
    monkeypatch.setattr(intake, "git", fake_git)
    monkeypatch.setattr(intake, "api_pages", fake_api_pages)
    monkeypatch.setattr(intake, "run_trusted_python", lambda *args: None)
    monkeypatch.setattr(intake, "git_push", lambda branch, token: pushed.append(branch))
    def fake_api_request(method, path, token, payload=None):
        if method == "POST" and path == "/repos/owner/repo/pulls":
            return {
                "number": 99, "html_url": "https://github.com/owner/repo/pull/99",
                "head": {"ref": payload["head"], "sha": "c" * 40},
                "base": {"ref": payload["base"]},
            }
        if method == "POST" and path.endswith(
            "/actions/workflows/knowledge-validation.yml/dispatches"
        ):
            return None
        raise AssertionError(f"unexpected API request: {method} {path}")

    monkeypatch.setattr(intake, "api_request", fake_api_request)

    result = intake.publish_batch(
        "owner/repo", "token", "automation/knowledge-intake-999-1", "main"
    )

    assert result["number"] == 99
    assert pushed == ["automation/knowledge-intake-999-1"]


def test_cleanup_deletes_only_stale_automation_branches(monkeypatch):
    """Goldfish B7: merged/closed/orphan automation branches go; open heads stay."""
    matching_refs = [
        {"ref": "refs/heads/automation/knowledge-intake-1-1"},
        {"ref": "refs/heads/automation/knowledge-intake-2-1"},
        {"ref": "refs/heads/automation/knowledge-intake-3-1"},
        {"ref": "refs/heads/automation/knowledge-intake-4-1"},
    ]
    open_prs = [
        _open_automation_pr(41, "automation/knowledge-intake-1-1"),
        {"number": 42, "head": {"ref": "feature/unrelated", "repo": {"full_name": "owner/repo"}}},
    ]

    def fake_api_pages(path, token):
        if path == "/repos/owner/repo/git/matching-refs/heads/automation/knowledge-intake-":
            return matching_refs
        if path.startswith("/repos/owner/repo/pulls?"):
            return open_prs
        raise AssertionError(f"unexpected API page: {path}")

    deletions = []

    def fake_git_with_token(args, token):
        if args[:3] == ["push", "origin", "--delete"]:
            deletions.append(args[3])
            return None
        raise AssertionError(f"unexpected git call: {args}")

    monkeypatch.setattr(intake, "api_pages", fake_api_pages)
    monkeypatch.setattr(intake, "git_with_token", fake_git_with_token)

    result = intake.cleanup_intake_branches(
        "owner/repo", "token", "automation/knowledge-intake-2-1"
    )

    # -1-1 is an open PR head (protected); -2-1 is the current run's branch;
    # -3-1 and -4-1 are stale (merged/closed/orphan) and get deleted.
    assert result["deleted_branches"] == [
        "automation/knowledge-intake-3-1",
        "automation/knowledge-intake-4-1",
    ]
    assert result["automation_branches_seen"] == 4
    assert result["protected_open_heads"] == 1
    assert result["deletions_remaining"] == 0
    assert result["failed_deletions"] == []
    assert deletions == [
        "refs/heads/automation/knowledge-intake-3-1",
        "refs/heads/automation/knowledge-intake-4-1",
    ]


def test_cleanup_is_bounded_and_reports_failed_deletions(monkeypatch):
    matching_refs = [
        {"ref": f"refs/heads/automation/knowledge-intake-{i}-1"} for i in range(15)
    ]

    def fake_api_pages(path, token):
        if path == "/repos/owner/repo/git/matching-refs/heads/automation/knowledge-intake-":
            return matching_refs
        if path.startswith("/repos/owner/repo/pulls?"):
            return []
        raise AssertionError(f"unexpected API page: {path}")

    def fake_git_with_token(args, token):
        if args[:3] == ["push", "origin", "--delete"]:
            if args[3].endswith("-3-1"):
                raise intake.IntakeError("remote ref does not exist")
            return None
        raise AssertionError(f"unexpected git call: {args}")

    monkeypatch.setattr(intake, "api_pages", fake_api_pages)
    monkeypatch.setattr(intake, "git_with_token", fake_git_with_token)

    result = intake.cleanup_intake_branches(
        "owner/repo", "token", "automation/knowledge-intake-99-1"
    )

    assert len(result["deleted_branches"]) == intake.MAX_BRANCH_DELETIONS_PER_RUN - 1
    assert result["deletions_remaining"] == 15 - intake.MAX_BRANCH_DELETIONS_PER_RUN
    assert [item["branch"] for item in result["failed_deletions"]] == [
        "automation/knowledge-intake-3-1"
    ]


def test_main_reports_cleanup_failure_without_voiding_the_round(monkeypatch, tmp_path, capsys):
    """Review finding: hygiene failure after publication keeps the round green."""
    root = tmp_path / "checkout"
    (root / "knowledge" / "projects").mkdir(parents=True, exist_ok=True)
    (root / "knowledge" / "inbox").mkdir(parents=True)
    event_file = root / "event.json"
    event_file.write_text("{}", encoding="utf-8")
    monkeypatch.chdir(root)
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_TOKEN", "destination-write-token")
    monkeypatch.setenv("EGM_SINK_GITHUB_TOKEN", "destination-write-token")
    monkeypatch.setenv("EGM_PROJECT_ID", "sample-project")
    now = datetime.now(timezone.utc).isoformat()
    open_pr = {
        "number": 7, "updated_at": now,
        "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
        "head": {"ref": "feature/7", "sha": "a" * 40},
    }
    review = {
        "id": 501, "state": "APPROVED", "body": "One review.",
        "html_url": "https://github.com/owner/repo/pull/7#pullrequestreview-501",
        "user": {"login": "reviewer"}, "author_association": "MEMBER",
        "submitted_at": now, "created_at": now, "updated_at": now,
        "commit_id": "a" * 40,
    }

    def fake_api_request(method, path, token, payload=None):
        if method == "GET" and path == "/repos/owner/repo":
            return {"default_branch": "main"}
        if method == "GET" and path == "/repos/owner/repo/pulls/7":
            return {
                "number": 7,
                "base": {"repo": {"full_name": "owner/repo"}, "ref": "main"},
                "head": {"repo": {"full_name": "owner/repo"}, "ref": "feature/7"},
            }
        if method == "POST" and path == "/repos/owner/repo/pulls":
            return {
                "number": 99, "html_url": "https://github.com/owner/repo/pull/99",
                "head": {"ref": payload["head"], "sha": "c" * 40},
                "base": {"ref": payload["base"]},
            }
        if method == "POST" and path.endswith(
            "/actions/workflows/knowledge-validation.yml/dispatches"
        ):
            return None
        raise AssertionError(f"unexpected GitHub API request: {method} {path}")

    def fake_api_pages(path, token):
        if "/pulls?state=open&sort=updated" in path:
            return [open_pr]
        if path == "/repos/owner/repo/pulls/7/reviews":
            return [review]
        if path == "/repos/owner/repo/git/matching-refs/heads/automation/knowledge-intake-":
            raise intake.IntakeError(
                "GitHub API GET matching-refs returned HTTP 503: provider outage"
            )
        return []

    def fake_git(*args, check=True):
        if args[:3] == ("diff", "--cached", "--quiet"):
            return subprocess.CompletedProcess(args, 1, stdout="", stderr="")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    inbox_file = root / "knowledge/inbox/sig-collected.json"

    def fake_receive_signal(payload):
        inbox_file.write_text("{}", encoding="utf-8")
        return "created", inbox_file

    monkeypatch.setattr(intake, "api_request", fake_api_request)
    monkeypatch.setattr(intake, "api_pages", fake_api_pages)
    monkeypatch.setattr(intake, "git", fake_git)
    monkeypatch.setattr(intake, "git_with_token", lambda args, token: None)
    monkeypatch.setattr(intake, "git_push", lambda branch, token: None)
    monkeypatch.setattr(intake, "receive_signal", fake_receive_signal)
    monkeypatch.setattr(
        intake, "run_trusted_python",
        lambda *args: None,
    )

    result = intake.main([
        "--event-file", str(event_file), "--event-name", "workflow_dispatch",
        "--run-id", "12345", "--run-attempt", "1",
    ])

    assert result == 0
    output = json.loads(capsys.readouterr().out)
    assert output["publication"]["number"] == 99
    assert "503" in output["branch_cleanup"]["error"]
    assert "branch_cleanup" in output


def test_cap_deferral_preserves_failed_prs_in_the_run_output(monkeypatch):
    """Review finding: deferred-by-cap rounds still report per-PR failures."""
    calls = []

    def fake_git(*args, **kwargs):
        calls.append(args)
        if args[:3] == ("diff", "--cached", "--quiet"):
            return subprocess.CompletedProcess(args, 1, stdout="", stderr="")
        if args[:3] == ("diff", "--cached", "--name-only"):
            return subprocess.CompletedProcess(
                args, 0, stdout="knowledge/inbox/sig-fresh-snapshot.json\0", stderr=""
            )
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    open_prs = [
        _open_automation_pr(30 + i, f"automation/knowledge-intake-{100 + i}-1")
        for i in range(intake.MAX_OPEN_INTAKE_PRS)
    ]

    def fake_api_pages(path, token):
        if path.startswith("/repos/owner/repo/pulls?"):
            return open_prs
        if path.startswith("/repos/owner/repo/pulls/") and path.endswith("/files"):
            return []
        raise AssertionError(f"unexpected API page: {path}")

    monkeypatch.setattr(intake, "git", fake_git)
    monkeypatch.setattr(intake, "api_pages", fake_api_pages)

    result = intake.publish_batch(
        "owner/repo", "token", "automation/knowledge-intake-999-1", "main",
        failed_prs=[{"pr": 8, "error": "GitHub API GET returned HTTP 404"}],
    )

    assert result["deferred"] is True
    assert result["reason"] == "open_intake_pr_cap_reached"
    assert not any(args and args[0] in {"commit", "push"} for args in calls)


def test_idle_sweep_still_runs_branch_cleanup(monkeypatch, tmp_path, capsys):
    """CodeRabbit finding: idle sweeps must not leave stale branches untouched."""
    root = tmp_path / "checkout"
    root.mkdir(parents=True)
    event_file = root / "event.json"
    event_file.write_text("{}", encoding="utf-8")
    monkeypatch.chdir(root)
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_TOKEN", "destination-write-token")
    monkeypatch.setenv("EGM_SINK_GITHUB_TOKEN", "destination-write-token")
    monkeypatch.setenv("EGM_PROJECT_ID", "sample-project")
    deleted = []

    def fake_api_pages(path, token):
        if path == "/repos/owner/repo/git/matching-refs/heads/automation/knowledge-intake-":
            return [
                {"ref": "refs/heads/automation/knowledge-intake-1-1"},
                {"ref": "refs/heads/automation/knowledge-intake-2-1"},
            ]
        if path.startswith("/repos/owner/repo/pulls?"):
            return []  # no open PRs: an idle sweep
        raise AssertionError(f"unexpected API page: {path}")

    def fake_git_with_token(args, token):
        if args[:3] == ["push", "origin", "--delete"]:
            deleted.append(args[3])
            return None
        return None

    monkeypatch.setattr(intake, "api_pages", fake_api_pages)
    monkeypatch.setattr(intake, "git_with_token", fake_git_with_token)

    result = intake.main([
        "--event-file", str(event_file), "--event-name", "schedule",
        "--run-id", "12345", "--run-attempt", "1",
    ])

    assert result == 0
    output = json.loads(capsys.readouterr().out)
    assert "No recently updated PRs" in output["message"]
    assert output["branch_cleanup"]["deleted_branches"] == [
        "automation/knowledge-intake-1-1",
        "automation/knowledge-intake-2-1",
    ]
    assert deleted == [
        "refs/heads/automation/knowledge-intake-1-1",
        "refs/heads/automation/knowledge-intake-2-1",
    ]


def test_source_payload_identity_ignores_timestamp_refresh_but_tracks_semantic_edits():
    """Provider timestamp refreshes are provenance changes, not new review content."""
    original = {
        "id": 902,
        "state": "CHANGES_REQUESTED",
        "body": "Add a regression test for the retry boundary.",
        "html_url": "https://github.com/owner/repo/pull/19#issuecomment-902",
        "user": {"login": "reviewer"},
        "author_association": "MEMBER",
        "created_at": "2026-12-01T10:00:00Z",
        "updated_at": "2026-12-01T10:00:00Z",
        "commit_id": "a" * 40,
    }
    refreshed = original | {"updated_at": "2026-12-01T11:30:00Z"}

    first = intake.source_payload(
        "owner/repo", "sample-project", {"number": 19},
        original, "github_comment", "workflow_run",
    )
    timestamp_refresh = intake.source_payload(
        "owner/repo", "sample-project", {"number": 19},
        refreshed, "github_comment", "workflow_run",
    )

    assert first["source_id"] == timestamp_refresh["source_id"]
    assert first["body"] == timestamp_refresh["body"]
    assert first["source_created_at"] == timestamp_refresh["source_created_at"]
    assert first["source_updated_at"] != timestamp_refresh["source_updated_at"]

    edited = refreshed | {
        "body": "Add a regression test for the retry boundary and timeout.",
    }
    semantic_edit = intake.source_payload(
        "owner/repo", "sample-project", {"number": 19},
        edited, "github_comment", "workflow_run",
    )
    assert semantic_edit["source_id"] == first["source_id"]
    assert semantic_edit["body"] != first["body"]



def test_timestamp_refresh_is_duplicate_but_semantic_edit_creates_new_signal(
    tmp_path, monkeypatch
):
    """Exercise the canonical inbox identity, not only the collector payload."""
    root = tmp_path / "checkout"
    knowledge_root = root / "knowledge"
    projects = knowledge_root / "projects"
    projects.mkdir(parents=True)
    schemas = root / "schemas"
    schemas.mkdir()
    shutil.copy(
        Path(__file__).resolve().parents[1] / "schemas" / "knowledge-record.schema.json",
        schemas / "knowledge-record.schema.json",
    )
    for folder in knowledge.RECORD_DIRS:
        (knowledge_root / folder).mkdir(parents=True, exist_ok=True)

    profile = {
        "schema_version": 1,
        "project_id": "sample-project",
        "name": "Sample Project",
        "repositories": [{"name": "owner/repo", "default_branch": "main"}],
        "technology": [],
        "module_map": [],
        "source_of_truth": ["README.md"],
    }
    (projects / "sample-project.json").write_text(
        json.dumps(profile), encoding="utf-8"
    )
    monkeypatch.setattr(knowledge, "ROOT", root)
    monkeypatch.setattr(knowledge, "KNOWLEDGE", knowledge_root)
    monkeypatch.setattr(knowledge, "SCHEMAS", schemas)
    monkeypatch.setattr(knowledge, "RECORD_SCHEMA", schemas / "knowledge-record.schema.json")
    monkeypatch.chdir(root)

    original = {
        "id": 902,
        "state": "CHANGES_REQUESTED",
        "body": "Add a regression test for the retry boundary.",
        "html_url": "https://github.com/owner/repo/pull/19#issuecomment-902",
        "user": {"login": "reviewer"},
        "author_association": "MEMBER",
        "created_at": "2026-12-01T10:00:00Z",
        "updated_at": "2026-12-01T10:00:00Z",
        "commit_id": "a" * 40,
    }

    first_payload = intake.source_payload(
        "owner/repo", "sample-project", {"number": 19},
        original, "github_comment", "workflow_run",
    )
    first_outcome, first_path = knowledge.receive_signal(first_payload)
    assert first_outcome == "created"

    refreshed = original | {"updated_at": "2026-12-01T11:30:00Z"}
    refreshed_payload = intake.source_payload(
        "owner/repo", "sample-project", {"number": 19},
        refreshed, "github_comment", "workflow_run",
    )
    refresh_outcome, refresh_path = knowledge.receive_signal(refreshed_payload)
    assert refresh_outcome == "duplicate"
    assert refresh_path == first_path

    edited = refreshed | {
        "body": "Add a regression test for the retry boundary and timeout.",
    }
    edited_payload = intake.source_payload(
        "owner/repo", "sample-project", {"number": 19},
        edited, "github_comment", "workflow_run",
    )
    edit_outcome, edit_path = knowledge.receive_signal(edited_payload)
    assert edit_outcome == "created"
    assert edit_path != first_path

    original_record = json.loads(first_path.read_text(encoding="utf-8"))
    edited_record = json.loads(edit_path.read_text(encoding="utf-8"))
    assert original_record["source_updated_at"] == original["updated_at"]
    assert edited_record["source_updated_at"] == refreshed["updated_at"]

    # Raw bodies that differ only inside a redacted secret normalize to the same payload.
    secret_a = original | {
        "id": 903,
        "body": "Review the credential token=abcdefgh",
    }
    secret_b = secret_a | {
        "body": "Review the credential token=ijklmnop",
        "updated_at": "2026-12-01T12:00:00Z",
    }
    secret_payload_a = intake.source_payload(
        "owner/repo", "sample-project", {"number": 19},
        secret_a, "github_comment", "workflow_run",
    )
    secret_payload_b = intake.source_payload(
        "owner/repo", "sample-project", {"number": 19},
        secret_b, "github_comment", "workflow_run",
    )
    assert secret_payload_a["body"] == secret_payload_b["body"]
    assert "abcdefgh" not in secret_payload_a["body"]
    secret_outcome, secret_path = knowledge.receive_signal(secret_payload_a)
    secret_duplicate, secret_duplicate_path = knowledge.receive_signal(secret_payload_b)
    assert secret_outcome == "created"
    assert secret_duplicate == "duplicate"
    assert secret_duplicate_path == secret_path

    # Changes after the collector's raw-body retention boundary are not identifiable.
    tail_a = original | {
        "id": 904,
        "body": ("x" * (intake.MAX_SOURCE_BODY + 100)) + "tail-a",
    }
    tail_b = tail_a | {
        "body": ("x" * (intake.MAX_SOURCE_BODY + 100)) + "tail-b",
    }
    tail_payload_a = intake.source_payload(
        "owner/repo", "sample-project", {"number": 19},
        tail_a, "github_comment", "workflow_run",
    )
    tail_payload_b = intake.source_payload(
        "owner/repo", "sample-project", {"number": 19},
        tail_b, "github_comment", "workflow_run",
    )
    assert tail_payload_a["body"] == tail_payload_b["body"]
    tail_outcome, tail_path = knowledge.receive_signal(tail_payload_a)
    tail_duplicate, tail_duplicate_path = knowledge.receive_signal(tail_payload_b)
    assert tail_outcome == "created"
    assert tail_duplicate == "duplicate"
    assert tail_duplicate_path == tail_path



def test_recent_open_prs_skips_collector_owned_intake_prs(monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    pulls = [
        {
            "number": 90,
            "updated_at": now,
            "head": {
                "ref": f"{intake.INTAKE_BRANCH_PREFIX}123-1",
                "repo": {"full_name": "owner/repo"},
            },
        },
        {
            "number": 91,
            "updated_at": now,
            "head": {
                "ref": "feature/real-review",
                "repo": {"full_name": "owner/repo"},
            },
        },
    ]
    monkeypatch.setattr(intake, "api_pages", lambda path, token: pulls)

    assert intake.recent_open_prs("owner/repo", "token", 7, 50) == [91]


def test_workflow_run_skips_collector_owned_intake_prs(monkeypatch):
    def fake_api(method, path, token, payload=None):
        if path.endswith("/actions/workflows/review-signal-capture.yml"):
            return {"id": 700}
        if path.endswith("/actions/runs/17"):
            return {
                "name": intake.CAPTURE_WORKFLOW,
                "workflow_id": 700,
                "path": ".github/workflows/review-signal-capture.yml",
                "event": "issue_comment",
                "status": "completed",
                "conclusion": "success",
                "repository": {"full_name": "owner/repo"},
                "pull_requests": [{"number": 90}, {"number": 91}],
            }
        if path.endswith("/pulls/90"):
            return {
                "head": {
                    "ref": f"{intake.INTAKE_BRANCH_PREFIX}123-1",
                    "repo": {"full_name": "owner/repo"},
                }
            }
        if path.endswith("/pulls/91"):
            return {
                "head": {
                    "ref": "feature/real-review",
                    "repo": {"full_name": "owner/repo"},
                }
            }
        raise AssertionError(path)

    monkeypatch.setattr(intake, "api_request", fake_api)
    assert intake.resolve_pr_numbers(
        "owner/repo", "token", "workflow_run",
        {"workflow_run": {"id": 17}}, None, 7, 50,
    ) == [91]
