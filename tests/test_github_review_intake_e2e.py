from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import tools.egm_knowledge as knowledge
import tools.github_review_intake as intake


REPO = Path(__file__).resolve().parents[1]


def test_workflow_dispatch_collects_validates_and_publishes_one_data_only_signal(
    tmp_path, monkeypatch, capsys
):
    """Exercise the collector's full local lifecycle without live credentials or GitHub writes."""
    root = tmp_path / "checkout"
    (root / "knowledge" / "projects").mkdir(parents=True)
    schemas = root / "schemas"
    schemas.mkdir()
    for name in (
        "knowledge-record.schema.json",
        "project-profile.schema.json",
        "execution-receipt.schema.json",
    ):
        shutil.copy(REPO / "schemas" / name, schemas / name)
    for folder in knowledge.RECORD_DIRS:
        (root / "knowledge" / folder).mkdir(parents=True, exist_ok=True)

    profile = {
        "schema_version": 1,
        "project_id": "sample-project",
        "name": "Sample Project",
        "repositories": [{"name": "owner/repo", "default_branch": "main"}],
        "technology": [],
        "module_map": [],
        "source_of_truth": ["README.md"],
    }
    (root / "knowledge/projects/sample-project.json").write_text(
        json.dumps(profile), encoding="utf-8"
    )
    monkeypatch.setattr(knowledge, "ROOT", root)
    monkeypatch.setattr(knowledge, "KNOWLEDGE", root / "knowledge")
    monkeypatch.setattr(knowledge, "SCHEMAS", schemas)
    monkeypatch.setattr(knowledge, "RECORD_SCHEMA", schemas / "knowledge-record.schema.json")
    monkeypatch.setattr(knowledge, "PROFILE_SCHEMA", schemas / "project-profile.schema.json")
    monkeypatch.setattr(knowledge, "RECEIPT_SCHEMA", schemas / "execution-receipt.schema.json")
    monkeypatch.chdir(root)

    event_file = root / "event.json"
    event_file.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_TOKEN", "destination-write-token")
    monkeypatch.setenv("EGM_SINK_GITHUB_TOKEN", "destination-write-token")
    monkeypatch.setenv("EGM_PROJECT_ID", "sample-project")

    now = datetime.now(timezone.utc).isoformat()
    open_pr = {
        "number": 7,
        "updated_at": now,
        "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
        "head": {"ref": "feature/reviewed-change", "sha": "a" * 40},
    }
    review = {
        "id": 501,
        "state": "CHANGES_REQUESTED",
        "body": "Add a regression test for the reported boundary condition.",
        "html_url": "https://github.com/owner/repo/pull/7#pullrequestreview-501",
        "user": {"login": "reviewer"},
        "author_association": "MEMBER",
        "submitted_at": now,
        "created_at": now,
        "updated_at": now,
        "commit_id": "a" * 40,
    }
    api_calls = []
    git_calls = []
    child_commands = []
    dispatched = []
    pushed = []

    def fake_api_request(method, path, token, payload=None):
        api_calls.append((method, path, token, payload))
        if method == "GET" and path == "/repos/owner/repo":
            return {"default_branch": "main"}
        if method == "GET" and path == "/repos/owner/repo/pulls/7":
            return {
                "number": 7,
                "base": {"repo": {"full_name": "owner/repo"}, "ref": "main"},
                "head": {"repo": {"full_name": "owner/repo"}, "ref": "feature/reviewed-change"},
            }
        if method == "POST" and path == "/repos/owner/repo/pulls":
            return {
                "number": 99,
                "html_url": "https://github.com/owner/repo/pull/99",
                "head": {"ref": payload["head"], "sha": "c" * 40},
                "base": {"ref": payload["base"]},
            }
        if method == "POST" and path.endswith(
            "/actions/workflows/knowledge-validation.yml/dispatches"
        ):
            dispatched.append(payload)
            return None
        raise AssertionError(f"unexpected GitHub API request: {method} {path}")

    def fake_api_pages(path, token):
        if path == "/repos/owner/repo/git/matching-refs/heads/automation/knowledge-intake-":
            return []
        if "/pulls?state=open&sort=updated" in path:
            return [open_pr]
        if path == "/repos/owner/repo/pulls/7/reviews":
            return [review]
        if path == "/repos/owner/repo/pulls/7/comments":
            return []
        if path == "/repos/owner/repo/issues/7/comments":
            return []
        if "/pulls?state=open&sort=created" in path:
            return []
        raise AssertionError(f"unexpected paginated GitHub API request: {path}")

    def fake_git(*args, check=True):
        git_calls.append(args)
        if args[:3] == ("diff", "--cached", "--quiet"):
            return subprocess.CompletedProcess(args, 1, stdout="", stderr="")
        if args[:3] == ("diff", "--cached", "--name-only"):
            signal_paths = sorted((root / "knowledge/inbox").glob("*.json"))
            names = "".join(
                f"knowledge/inbox/{path.name}\0" for path in signal_paths
            )
            return subprocess.CompletedProcess(args, 0, stdout=names, stderr="")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    def fake_run_trusted_python(*args):
        child_commands.append(args)
        if args == ("tools/egm_knowledge.py", "validate"):
            assert knowledge.validate_all() == []
        elif args == ("tools/validate_migration.py",):
            # Migration provenance is validated by the repository CI workflow;
            # this isolated fixture deliberately contains no migration manifest.
            return
        elif args == ("tools/egm_knowledge.py", "index"):
            knowledge.write_index()
        elif args == ("tools/egm_knowledge.py", "validate-receipts"):
            assert knowledge.validate_receipts() == []
        else:
            raise AssertionError(f"unexpected trusted child command: {args}")

    monkeypatch.setattr(intake, "api_request", fake_api_request)
    monkeypatch.setattr(intake, "api_pages", fake_api_pages)
    monkeypatch.setattr(intake, "git", fake_git)
    monkeypatch.setattr(intake, "git_with_token", lambda args, token: git_calls.append(tuple(args)))
    monkeypatch.setattr(intake, "git_push", lambda branch_name, token: pushed.append(branch_name))
    monkeypatch.setattr(intake, "run_trusted_python", fake_run_trusted_python)

    result = intake.main([
        "--event-file", str(event_file),
        "--event-name", "workflow_dispatch",
        "--run-id", "12345",
        "--run-attempt", "2",
    ])

    assert result == 0
    output = json.loads(capsys.readouterr().out)
    assert output["selected_prs"] == [7]
    assert output["totals"] == {"created": 1, "duplicate": 0, "objects": 1, "prs": 1}
    assert output["publication"]["number"] == 99
    assert output["publication"]["validation"]["status"] == "dispatched"

    signals = sorted((root / "knowledge/inbox").glob("*.json"))
    assert len(signals) == 1
    stored = json.loads(signals[0].read_text(encoding="utf-8"))
    assert stored["project_id"] == "sample-project"
    assert stored["source_id"] == "github_review-501"
    assert stored["sources"][0]["commit_sha"] == "a" * 40
    assert stored["lifecycle"] == "untriaged"
    assert (root / "knowledge/index").is_dir()
    assert len(list((root / "knowledge/index").glob("*.json"))) == 1

    staged = next(args for args in git_calls if args and args[0] == "add")
    assert staged == ("add", "--", "knowledge/inbox", "knowledge/index")
    assert pushed == ["automation/knowledge-intake-12345-2"]
    assert len(dispatched) == 1
    assert dispatched[0] == {
        "ref": "main",
        "inputs": {
            "intake_pr_number": "99",
            "intake_head_ref": "automation/knowledge-intake-12345-2",
            "intake_head_sha": "c" * 40,
            "intake_base_ref": "main",
        },
    }
    assert [command for command in child_commands if command == ("tools/egm_knowledge.py", "validate")]
    # Goldfish B3: the full test suite is decoupled from collection liveness;
    # it runs on the intake PR before merge, not inside the collector.
    assert not any(command[:2] == ("-m", "pytest") for command in child_commands)
    assert child_commands.index(("tools/egm_knowledge.py", "validate")) < child_commands.index(
        ("tools/egm_knowledge.py", "index")
    )
    assert all(call[2] == "destination-write-token" for call in api_calls)


def _collector_scenario(tmp_path, monkeypatch, open_prs, reviews_by_pr, failing_prs=()):
    """Isolated collector environment for fault-isolation scenarios.

    open_prs: entries returned by the sweep listing. reviews_by_pr maps a PR
    number to its review items. failing_prs: PR numbers whose detail fetch
    raises a provider-style IntakeError.
    """
    root = tmp_path / "checkout"
    (root / "knowledge" / "projects").mkdir(parents=True, exist_ok=True)
    schemas = root / "schemas"
    schemas.mkdir(exist_ok=True)
    for name in (
        "knowledge-record.schema.json",
        "project-profile.schema.json",
        "execution-receipt.schema.json",
    ):
        shutil.copy(REPO / "schemas" / name, schemas / name)
    for folder in knowledge.RECORD_DIRS:
        (root / "knowledge" / folder).mkdir(parents=True, exist_ok=True)
    (root / "knowledge/projects/sample-project.json").write_text(json.dumps({
        "schema_version": 1,
        "project_id": "sample-project",
        "name": "Sample Project",
        "repositories": [{"name": "owner/repo", "default_branch": "main"}],
        "technology": [],
        "module_map": [],
        "source_of_truth": ["README.md"],
    }), encoding="utf-8")
    monkeypatch.setattr(knowledge, "ROOT", root)
    monkeypatch.setattr(knowledge, "KNOWLEDGE", root / "knowledge")
    monkeypatch.setattr(knowledge, "SCHEMAS", schemas)
    monkeypatch.setattr(knowledge, "RECORD_SCHEMA", schemas / "knowledge-record.schema.json")
    monkeypatch.setattr(knowledge, "PROFILE_SCHEMA", schemas / "project-profile.schema.json")
    monkeypatch.setattr(knowledge, "RECEIPT_SCHEMA", schemas / "execution-receipt.schema.json")
    monkeypatch.chdir(root)

    event_file = root / "event.json"
    event_file.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_TOKEN", "destination-write-token")
    monkeypatch.setenv("EGM_SINK_GITHUB_TOKEN", "destination-write-token")
    monkeypatch.setenv("EGM_PROJECT_ID", "sample-project")

    observations = {"pushed": [], "dispatched": [], "pr_payloads": [], "child_commands": []}
    now = datetime.now(timezone.utc).isoformat()

    def fake_api_request(method, path, token, payload=None):
        if method == "GET" and path == "/repos/owner/repo":
            return {"default_branch": "main"}
        if method == "GET" and path.startswith("/repos/owner/repo/pulls/"):
            number = int(path.rsplit("/", 1)[-1])
            if number in failing_prs:
                raise intake.IntakeError(
                    f"GitHub API GET {path} returned HTTP 404: provider detail"
                )
            return {
                "number": number,
                "base": {"repo": {"full_name": "owner/repo"}, "ref": "main"},
                "head": {"repo": {"full_name": "owner/repo"}, "ref": f"feature/{number}"},
            }
        if method == "POST" and path == "/repos/owner/repo/pulls":
            observations["pr_payloads"].append(payload)
            return {
                "number": 99,
                "html_url": "https://github.com/owner/repo/pull/99",
                "head": {"ref": payload["head"], "sha": "c" * 40},
                "base": {"ref": payload["base"]},
            }
        if method == "POST" and path.endswith(
            "/actions/workflows/knowledge-validation.yml/dispatches"
        ):
            observations["dispatched"].append(payload)
            return None
        raise AssertionError(f"unexpected GitHub API request: {method} {path}")

    def fake_api_pages(path, token):
        if path == "/repos/owner/repo/git/matching-refs/heads/automation/knowledge-intake-":
            return []
        if "/pulls?state=open&sort=updated" in path:
            return open_prs
        if "/pulls?state=open&sort=created" in path:
            return []
        for marker in ("/pulls/", "/issues/"):
            if marker in path:
                number = int(path.split(marker)[1].split("/")[0])
                break
        else:
            raise AssertionError(f"unexpected paginated request: {path}")
        if "/reviews" in path:
            return reviews_by_pr.get(number, [])
        return []

    def fake_git(*args, check=True):
        if args[:3] == ("diff", "--cached", "--quiet"):
            return subprocess.CompletedProcess(args, 1, stdout="", stderr="")
        if args[:3] == ("diff", "--cached", "--name-only"):
            names = "".join(
                f"knowledge/inbox/{path.name}\0"
                for path in sorted((root / "knowledge/inbox").glob("*.json"))
            )
            return subprocess.CompletedProcess(args, 0, stdout=names, stderr="")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    def fake_run_trusted_python(*args):
        observations["child_commands"].append(args)
        if args == ("tools/egm_knowledge.py", "validate"):
            assert knowledge.validate_all() == []
        elif args == ("tools/egm_knowledge.py", "index"):
            knowledge.write_index()

    monkeypatch.setattr(intake, "api_request", fake_api_request)
    monkeypatch.setattr(intake, "api_pages", fake_api_pages)
    monkeypatch.setattr(intake, "git", fake_git)
    monkeypatch.setattr(intake, "git_with_token", lambda args, token: None)
    monkeypatch.setattr(intake, "git_push", lambda branch_name, token: observations["pushed"].append(branch_name))
    monkeypatch.setattr(intake, "run_trusted_python", fake_run_trusted_python)
    return event_file, observations


def test_collector_isolates_per_pr_failure_and_publishes_the_rest(tmp_path, monkeypatch, capsys):
    """Goldfish B3: one failing source PR must not void the whole round."""
    now = datetime.now(timezone.utc).isoformat()
    open_prs = [
        {"number": 7, "updated_at": now,
         "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
         "head": {"ref": "feature/7", "sha": "a" * 40}},
        {"number": 8, "updated_at": now,
         "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
         "head": {"ref": "feature/8", "sha": "b" * 40}},
    ]
    review = {
        "id": 501, "state": "CHANGES_REQUESTED",
        "body": "Boundary condition needs a regression test.",
        "html_url": "https://github.com/owner/repo/pull/7#pullrequestreview-501",
        "user": {"login": "reviewer"}, "author_association": "MEMBER",
        "submitted_at": now, "created_at": now, "updated_at": now,
        "commit_id": "a" * 40,
    }
    event_file, observations = _collector_scenario(
        tmp_path, monkeypatch, open_prs, {7: [review]}, failing_prs=(8,),
    )

    result = intake.main([
        "--event-file", str(event_file),
        "--event-name", "workflow_dispatch",
        "--run-id", "12345",
        "--run-attempt", "1",
    ])

    assert result == 0
    output = json.loads(capsys.readouterr().out)
    assert output["selected_prs"] == [7, 8]
    assert output["totals"]["prs"] == 1
    assert output["totals"]["created"] == 1
    assert [entry["pr"] for entry in output["failed_prs"]] == [8]
    assert "HTTP 404" in output["failed_prs"][0]["error"]
    assert output["publication"]["number"] == 99
    assert observations["pushed"], "the successful PR's signals must still be published"
    assert len(observations["pr_payloads"]) == 1
    body = observations["pr_payloads"][0]["body"]
    assert "Collection notes" in body
    assert "PR #8" in body


def test_collector_fails_loudly_when_every_selected_pr_fails(tmp_path, monkeypatch, capsys):
    """Goldfish B3: a fully failed round is a systemic condition, not success."""
    now = datetime.now(timezone.utc).isoformat()
    open_prs = [
        {"number": 8, "updated_at": now,
         "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
         "head": {"ref": "feature/8", "sha": "b" * 40}},
    ]
    event_file, observations = _collector_scenario(
        tmp_path, monkeypatch, open_prs, {}, failing_prs=(8,),
    )

    result = intake.main([
        "--event-file", str(event_file),
        "--event-name", "workflow_dispatch",
        "--run-id", "12345",
        "--run-attempt", "1",
    ])

    assert result == 1
    captured = capsys.readouterr()
    report = json.loads(captured.err)
    assert report["selected_prs"] == [8]
    assert [entry["pr"] for entry in report["failed_prs"]] == [8]
    assert not observations["pushed"]
    assert not observations["pr_payloads"]

def test_collection_notes_are_redacted_and_flattened(tmp_path, monkeypatch):
    """Goldfish B3 review hardening: no secret or newline survives into the PR body."""
    now = datetime.now(timezone.utc).isoformat()
    open_prs = [
        {"number": 7, "updated_at": now,
         "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
         "head": {"ref": "feature/7", "sha": "a" * 40}},
        {"number": 8, "updated_at": now,
         "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
         "head": {"ref": "feature/8", "sha": "b" * 40}},
    ]
    review = {
        "id": 501, "state": "APPROVED", "body": "One review.",
        "html_url": "https://github.com/owner/repo/pull/7#pullrequestreview-501",
        "user": {"login": "reviewer"}, "author_association": "MEMBER",
        "submitted_at": now, "created_at": now, "updated_at": now,
        "commit_id": "a" * 40,
    }
    event_file, observations = _collector_scenario(
        tmp_path, monkeypatch, open_prs, {7: [review]},
    )
    original_request = intake.api_request

    # Built by concatenation so no literal credential ever appears in source.
    fake_token = "ghp" + "_" + "a1b2c3d4e5f6g7h8i9j0k1l2"

    def failing_detail(method, path, token, payload=None):
        if method == "GET" and path == "/repos/owner/repo/pulls/8":
            raise intake.IntakeError(
                "GitHub API GET /repos/owner/repo/pulls/8 returned HTTP 418: "
                "detail with " + fake_token + " and\na newline\nand more text"
            )
        return original_request(method, path, token, payload)

    monkeypatch.setattr(intake, "api_request", failing_detail)

    result = intake.main([
        "--event-file", str(event_file),
        "--event-name", "workflow_dispatch",
        "--run-id", "12345",
        "--run-attempt", "1",
    ])

    assert result == 0
    body = observations["pr_payloads"][0]["body"]
    assert "Collection notes" in body
    assert "ghp_" not in body
    assert "[REDACTED_GITHUB_TOKEN]" in body
    assert "did not complete" in body
    note_line = next(line for line in body.splitlines() if line.startswith("- PR #8:"))
    assert "newline" in note_line  # content survives, flattened to one line


def test_knowledge_error_from_one_pr_is_isolated_and_oserror_aborts(tmp_path, monkeypatch, capsys):
    """Goldfish B3 review: the isolated exception set is exactly (IntakeError, KnowledgeError)."""
    now = datetime.now(timezone.utc).isoformat()
    open_prs = [
        {"number": 7, "updated_at": now,
         "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
         "head": {"ref": "feature/7", "sha": "a" * 40}},
        {"number": 8, "updated_at": now,
         "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
         "head": {"ref": "feature/8", "sha": "b" * 40}},
    ]
    review = {
        "id": 501, "state": "APPROVED", "body": "One review.",
        "html_url": "https://github.com/owner/repo/pull/7#pullrequestreview-501",
        "user": {"login": "reviewer"}, "author_association": "MEMBER",
        "submitted_at": now, "created_at": now, "updated_at": now,
        "commit_id": "a" * 40,
    }

    # Scenario A: a KnowledgeError on PR 8 isolates per PR; PR 7 still publishes.
    event_file, observations = _collector_scenario(
        tmp_path, monkeypatch, open_prs, {7: [review]},
    )
    original_request = intake.api_request

    def knowledge_error_detail(method, path, token, payload=None):
        if method == "GET" and path == "/repos/owner/repo/pulls/8":
            raise knowledge.KnowledgeError("missing non-empty intake fields: body")
        return original_request(method, path, token, payload)

    monkeypatch.setattr(intake, "api_request", knowledge_error_detail)
    result = intake.main([
        "--event-file", str(event_file), "--event-name", "workflow_dispatch",
        "--run-id", "12345", "--run-attempt", "1",
    ])
    assert result == 0
    output = json.loads(capsys.readouterr().out)
    assert output["totals"]["prs"] == 1
    assert [entry["pr"] for entry in output["failed_prs"]] == [8]

    # Scenario B: an OSError inside collection is NOT isolated; the run aborts.
    event_file, observations = _collector_scenario(
        tmp_path, monkeypatch, open_prs, {7: [review]},
    )

    def oserror_detail(method, path, token, payload=None):
        if method == "GET" and path == "/repos/owner/repo/pulls/7":
            raise OSError("simulated trusted-side I/O failure")
        return original_request(method, path, token, payload)

    monkeypatch.setattr(intake, "api_request", oserror_detail)
    result = intake.main([
        "--event-file", str(event_file), "--event-name", "workflow_dispatch",
        "--run-id", "12345", "--run-attempt", "1",
    ])
    assert result == 1
    assert not observations["pushed"]


def test_failed_prs_are_reported_when_nothing_is_publishable(tmp_path, monkeypatch, capsys):
    """Goldfish B3 review: duplicates-only rounds still report failed_prs in the output."""
    now = datetime.now(timezone.utc).isoformat()
    open_prs = [
        {"number": 7, "updated_at": now,
         "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
         "head": {"ref": "feature/7", "sha": "a" * 40}},
        {"number": 8, "updated_at": now,
         "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
         "head": {"ref": "feature/8", "sha": "b" * 40}},
    ]
    review = {
        "id": 501, "state": "APPROVED", "body": "One review.",
        "html_url": "https://github.com/owner/repo/pull/7#pullrequestreview-501",
        "user": {"login": "reviewer"}, "author_association": "MEMBER",
        "submitted_at": now, "created_at": now, "updated_at": now,
        "commit_id": "a" * 40,
    }
    event_file, observations = _collector_scenario(
        tmp_path, monkeypatch, open_prs, {7: [review]}, failing_prs=(8,),
    )
    monkeypatch.setattr(
        intake, "receive_signal",
        lambda payload: ("duplicate", Path("knowledge/inbox/duplicate.json")),
    )
    original_git = intake.git

    def no_staged_changes(*args, check=True):
        if args[:3] == ("diff", "--cached", "--quiet"):
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
        return original_git(*args, check=check)

    monkeypatch.setattr(intake, "git", no_staged_changes)

    result = intake.main([
        "--event-file", str(event_file), "--event-name", "workflow_dispatch",
        "--run-id", "12345", "--run-attempt", "1",
    ])

    assert result == 0
    output = json.loads(capsys.readouterr().out)
    assert output["publication"] is None
    assert [entry["pr"] for entry in output["failed_prs"]] == [8]
    assert not observations["pushed"], "duplicates-only rounds publish nothing"

