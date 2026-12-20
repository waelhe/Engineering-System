#!/usr/bin/env python3
"""Safely synchronize GitHub PR reviews/comments into the EGM Signal inbox."""

from __future__ import annotations
import argparse, json, os, subprocess, sys, tempfile, urllib.error, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from tools.egm_knowledge import KnowledgeError, receive_signal, redact_excerpt

API = "https://api.github.com"
API_VERSION = "2022-11-28"
CAPTURE_WORKFLOW = "Review Signal Capture"
MAX_SOURCE_BODY = 250_000
INTAKE_BRANCH_PREFIX = "automation/knowledge-intake-"
# Goldfish B7: bound the automation channel. Publication defers while this many
# automation intake PRs are already open, and each run deletes at most this many
# stale automation branches.
MAX_OPEN_INTAKE_PRS = 5
MAX_BRANCH_DELETIONS_PER_RUN = 10

class IntakeError(Exception):
    pass

def api_request(method: str, path: str, token: str, payload: dict[str, Any] | None = None) -> Any:
    url = path if path.startswith("https://") else API + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={
        "Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": API_VERSION, "User-Agent": "egm-engineering-knowledge-intake",
        **({"Content-Type": "application/json"} if data is not None else {}),
    })
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
            return json.loads(raw.decode("utf-8")) if raw else None
    except urllib.error.HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", errors="replace")
        raise IntakeError(f"GitHub API {method} {url} returned HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise IntakeError(f"GitHub API request failed for {url}: {exc}") from exc

def api_pages(path: str, token: str) -> list[dict[str, Any]]:
    """Fetch every REST page; default page-size is not a complete snapshot."""
    result: list[dict[str, Any]] = []
    page = 1
    while True:
        separator = "&" if "?" in path else "?"
        batch = api_request("GET", f"{path}{separator}per_page=100&page={page}", token)
        if not isinstance(batch, list):
            raise IntakeError(f"Expected paginated array from {path}")
        result.extend(item for item in batch if isinstance(item, dict))
        if len(batch) < 100:
            return result
        page += 1
        if page > 100:
            raise IntakeError(f"Pagination safety limit reached for {path}")

def unprivileged_child_environment() -> dict[str, str]:
    """Do not pass Actions credentials to validators, tests or Git subprocesses."""
    environment = os.environ.copy()
    for name in (
        "GITHUB_TOKEN", "GH_TOKEN", "ACTIONS_RUNTIME_TOKEN",
        "ACTIONS_ID_TOKEN_REQUEST_TOKEN", "ACTIONS_ID_TOKEN_REQUEST_URL",
        "EGM_SOURCE_GITHUB_TOKEN", "EGM_SINK_GITHUB_TOKEN",
    ):
        environment.pop(name, None)
    return environment


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", *args], check=False, capture_output=True, text=True,
        env=unprivileged_child_environment(),
    )
    if check and result.returncode:
        raise IntakeError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result


def run_trusted_python(*args: str) -> None:
    """Run only code from the trusted default-branch checkout, without API credentials."""
    subprocess.run(
        [sys.executable, *args], check=True,
        env=unprivileged_child_environment(),
    )


def git_with_token(arguments: list[str], token: str) -> None:
    """Run one Git network operation with credentials scoped to its subprocess."""
    if not token:
        raise IntakeError("a GitHub token is required for this Git network operation")
    with tempfile.TemporaryDirectory(prefix="egm-git-askpass-") as temporary:
        askpass = Path(temporary) / "askpass.sh"
        script = "\n".join((
            "#!/bin/sh",
            'case "$1" in',
            '  *Username*) printf "%s\\n" "x-access-token" ;;',
            '  *Password*) printf "%s\\n" "$EGM_GIT_TOKEN" ;;',
            '  *) exit 1 ;;',
            "esac",
            "",
        ))
        askpass.write_text(script, encoding="utf-8")
        askpass.chmod(0o700)
        environment = unprivileged_child_environment()
        environment["GIT_ASKPASS"] = str(askpass)
        environment["GIT_TERMINAL_PROMPT"] = "0"
        environment["EGM_GIT_TOKEN"] = token
        result = subprocess.run(
            ["git", *arguments], check=False, capture_output=True, text=True,
            env=environment,
        )
        if result.returncode:
            raise IntakeError(result.stderr.strip() or f"git {' '.join(arguments)} failed")

def git_push(branch: str, token: str) -> None:
    git_with_token(["push", "--set-upstream", "origin", branch], token)

def read_event(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise IntakeError(f"Cannot read GitHub event payload: {exc}") from exc
    if not isinstance(payload, dict):
        raise IntakeError("GitHub event payload must be an object")
    return payload

def is_collector_owned_intake_pr(pull: dict[str, Any], repo: str) -> bool:
    """Identify sink PRs created by this collector; never ingest their own chatter."""
    head = pull.get("head") or {}
    head_repo = (head.get("repo") or {}).get("full_name", "")
    head_ref = head.get("ref")
    return (
        isinstance(head_ref, str)
        and head_ref.startswith(INTAKE_BRANCH_PREFIX)
        and isinstance(head_repo, str)
        and head_repo.lower() == repo.lower()
    )


def recent_open_prs(repo: str, token: str, since_days: int, maximum: int) -> list[int]:
    if not 1 <= since_days <= 90:
        raise IntakeError("since_days must be between 1 and 90")
    cutoff = datetime.now(timezone.utc) - timedelta(days=since_days)
    pulls = api_pages(f"/repos/{repo}/pulls?state=open&sort=updated&direction=desc", token)
    selected = []
    for pull in pulls:
        try:
            updated = datetime.fromisoformat(str(pull.get("updated_at")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if updated < cutoff:
            break
        # Collector-owned sink PRs contain intake payloads and bot chatter,
        # not source reviews. Excluding them prevents a self-ingestion loop.
        if is_collector_owned_intake_pr(pull, repo):
            continue
        if isinstance(pull.get("number"), int):
            selected.append(pull["number"])
        if len(selected) >= maximum:
            break
    return selected

def resolve_pr_numbers(repo: str, token: str, event_name: str, payload: dict[str, Any],
                       explicit_pr: int | None, since_days: int, maximum: int,
                       actions_token: str | None = None) -> list[int]:
    if explicit_pr is not None:
        if explicit_pr < 1:
            raise IntakeError("PR number must be positive")
        pr = api_request("GET", f"/repos/{repo}/pulls/{explicit_pr}", token)
        if pr.get("base", {}).get("repo", {}).get("full_name", "").lower() != repo.lower():
            raise IntakeError("PR base repository does not match configured repository")
        if is_collector_owned_intake_pr(pr, repo):
            return []
        return [explicit_pr]
    if event_name == "workflow_run":
        run_id = (payload.get("workflow_run") or {}).get("id")
        if not isinstance(run_id, int):
            raise IntakeError("workflow_run event has no run ID")
        # Actions metadata is deliberately read with the workflow token; the
        # publisher App has no Actions permission.
        workflow_token = actions_token or token
        run = api_request("GET", f"/repos/{repo}/actions/runs/{run_id}", workflow_token)
        trusted_workflow = api_request("GET", f"/repos/{repo}/actions/workflows/review-signal-capture.yml", workflow_token)
        if run.get("workflow_id") != trusted_workflow.get("id"):
            raise IntakeError("workflow_run did not originate from the trusted review-capture workflow: workflow ID mismatch")
        if run.get("path") != ".github/workflows/review-signal-capture.yml":
            raise IntakeError("workflow_run path does not match the trusted capture workflow")
        if run.get("event") not in {"pull_request_review", "pull_request_review_comment", "issue_comment"}:
            raise IntakeError("workflow_run event is not an allowed review signal event")
        if run.get("name") != CAPTURE_WORKFLOW:
            raise IntakeError("workflow_run name does not match the trusted capture workflow")
        if run.get("status") != "completed" or run.get("conclusion") != "success":
            raise IntakeError("capture workflow did not complete successfully")
        if run.get("repository", {}).get("full_name", "").lower() != repo.lower():
            raise IntakeError("capture workflow belongs to another repository")
        numbers = [x["number"] for x in run.get("pull_requests", [])
                   if isinstance(x, dict) and isinstance(x.get("number"), int)]
        if numbers:
            source_numbers = []
            for number in sorted(set(numbers)):
                source_pr = api_request("GET", f"/repos/{repo}/pulls/{number}", token)
                if not is_collector_owned_intake_pr(source_pr, repo):
                    source_numbers.append(number)
            if source_numbers:
                return source_numbers
        return recent_open_prs(repo, token, min(since_days, 7), maximum)
    if event_name in {"schedule", "workflow_dispatch"}:
        return recent_open_prs(repo, token, since_days, maximum)
    raise IntakeError(f"Unsupported collector event: {event_name}")

def source_payload(repo: str, project_id: str, pr: dict[str, Any], item: dict[str, Any],
                   source_kind: str, event_action: str) -> dict[str, Any]:
    number = int(pr["number"])
    user = item.get("user") or {}
    login = str(user.get("login") or "unknown")
    created = item.get("submitted_at") or item.get("created_at") or datetime.now(timezone.utc).isoformat()
    updated = item.get("updated_at") or created
    if item.get("id") is None:
        raise IntakeError(f"GitHub {source_kind} object on PR #{number} has no stable ID")
    url = item.get("html_url") or f"https://github.com/{repo}/pull/{number}"
    commit_sha = item.get("commit_id")
    if not (isinstance(commit_sha, str) and len(commit_sha) == 40
            and all(c in "0123456789abcdef" for c in commit_sha)):
        commit_sha = None
    # Redact the complete original body before either JSON serialization or the
    # intake size bound; otherwise a PEM/API credential crossing the cap leaks.
    raw_body = str(item.get("body") or "")
    safe_body = redact_excerpt(raw_body, maximum=MAX_SOURCE_BODY)
    # Keep mutable provider timestamps in the Signal provenance fields above,
    # not in the content digest. A timestamp-only refresh must remain idempotent;
    # semantic edits to the review/comment still create a new immutable snapshot.
    body_data = {
        "state": item.get("state"), "body": safe_body, "path": item.get("path"),
        "line": item.get("line"), "original_line": item.get("original_line"),
        "diff_hunk": item.get("diff_hunk"), "commit_id": commit_sha,
        "author_login": login,
        "author_association": item.get("author_association"),
    }
    body = json.dumps(body_data, ensure_ascii=False, separators=(",", ":"))
    if len(body) > MAX_SOURCE_BODY:
        body = body[:MAX_SOURCE_BODY] + " [source payload truncated by intake limit]"
    noun = "review" if source_kind == "github_review" else "review comment"
    return {
        "project_id": project_id, "provider": "github", "repository": repo,
        "source_id": f"{source_kind}-{item['id']}", "source_url": url, "source_kind": source_kind,
        "source_actor": login, "author_association": item.get("author_association"),
        "source_created_at": created, "source_updated_at": updated, "event_action": event_action,
        "commit_sha": commit_sha, "pr_number": number,
        "title": f"PR #{number} {noun} ({item.get('state') or 'comment'}) by {login}",
        "body": body, "tags": ["github", "review", "untrusted-source"],
    }

def collect_one_pr(repo: str, project_id: str, token: str, number: int,
                   event_action: str) -> dict[str, int]:
    # NOTE: inside the sweep loop this function runs under per-PR fault
    # isolation (see main), so a base-repository mismatch on one swept PR only
    # skips that PR. The explicit --pr-number path resolves before that loop
    # and still aborts the run: an explicitly requested cross-repository PR is
    # a caller error, not a listing anomaly.
    pr = api_request("GET", f"/repos/{repo}/pulls/{number}", token)
    if pr.get("base", {}).get("repo", {}).get("full_name", "").lower() != repo.lower():
        raise IntakeError(f"PR #{number} is not based in {repo}")
    if is_collector_owned_intake_pr(pr, repo):
        raise IntakeError(f"PR #{number} is a collector-owned intake PR, not a source PR")
    endpoints = (
        ("github_review", f"/repos/{repo}/pulls/{number}/reviews"),
        ("github_comment", f"/repos/{repo}/pulls/{number}/comments"),
        ("github_comment", f"/repos/{repo}/issues/{number}/comments"),
    )
    counts = {"created": 0, "duplicate": 0, "objects": 0}
    for kind, endpoint in endpoints:
        for item in api_pages(endpoint, token):
            outcome, _ = receive_signal(source_payload(repo, project_id, pr, item, kind, event_action))
            counts[outcome] = counts.get(outcome, 0) + 1
            counts["objects"] += 1
    return counts

def prepare_branch(repo: str, token: str, run_id: str, run_attempt: str) -> tuple[str, str]:
    """Create a fresh branch from trusted default; never execute an intake PR branch.

    User-writable intake PR branches are data, not program code. This privileged
    collector does not fetch, check out, merge or reuse any such branch.
    """
    repository = api_request("GET", f"/repos/{repo}", token)
    base_branch = repository.get("default_branch")
    if not isinstance(base_branch, str) or not base_branch:
        raise IntakeError("repository API did not return a default branch")
    if not run_id.isdigit() or not run_attempt.isdigit():
        raise IntakeError("GitHub run ID and attempt must be numeric")
    git_with_token(["fetch", "origin", base_branch, "--no-tags"], token)
    git("config", "user.name", "EGM Knowledge Intake Bot")
    git("config", "user.email", "egm-knowledge-intake@users.noreply.github.com")
    branch = f"{INTAKE_BRANCH_PREFIX}{run_id}-{run_attempt}"
    git("checkout", "-B", branch, f"refs/remotes/origin/{base_branch}")
    return branch, base_branch

def open_intake_pulls(repo: str, token: str) -> list[dict[str, Any]]:
    """Open PRs whose head is a collector automation branch in this repository."""
    pulls = api_pages(
        f"/repos/{repo}/pulls?state=open&sort=created&direction=desc",
        token,
    )
    selected: list[dict[str, Any]] = []
    for pull in pulls:
        head = pull.get("head") or {}
        if not str(head.get("ref") or "").startswith(INTAKE_BRANCH_PREFIX):
            continue
        if (head.get("repo") or {}).get("full_name", "").lower() != repo.lower():
            continue
        if isinstance(pull.get("number"), int):
            selected.append(pull)
    return selected


def cleanup_intake_branches(repo: str, token: str, current_branch: str) -> dict[str, Any]:
    """Delete remote automation intake branches that no open PR still needs.

    Goldfish B7: the automation/knowledge-intake- namespace is owned by this
    collector. Branches whose PR is merged or closed (or that never got a PR)
    are disposable. The current run's branch and the head of every open PR are
    always protected; deletions are bounded per run and reported.

    Reported fields: automation_branches_seen (distinct automation refs found),
    deleted_branches (removed this run), protected_open_heads (open automation
    heads protected besides the current run's branch), deletions_remaining
    (stale branches beyond this run's cap), failed_deletions (per-branch errors).
    """
    refs = api_pages(f"/repos/{repo}/git/matching-refs/heads/{INTAKE_BRANCH_PREFIX}", token)
    branch_names = [
        str(ref.get("ref", ""))[len("refs/heads/"):] for ref in refs
        if str(ref.get("ref", "")).startswith(f"refs/heads/{INTAKE_BRANCH_PREFIX}")
    ]
    protected: set[str] = {current_branch}
    for pull in api_pages(
        f"/repos/{repo}/pulls?state=open&sort=created&direction=desc", token
    ):
        head = pull.get("head") or {}
        if (head.get("repo") or {}).get("full_name", "").lower() != repo.lower():
            continue
        head_ref = head.get("ref")
        if isinstance(head_ref, str) and head_ref:
            protected.add(head_ref)
    stale = sorted(
        name for name in set(branch_names)
        if name != current_branch and name not in protected
    )
    deleted: list[str] = []
    failed: list[dict[str, str]] = []
    for name in stale[:MAX_BRANCH_DELETIONS_PER_RUN]:
        try:
            git_with_token(["push", "origin", "--delete", f"refs/heads/{name}"], token)
            deleted.append(name)
        except IntakeError as exc:
            # A branch may already be gone (concurrent run); record and continue.
            failed.append({"branch": name, "error": str(exc)})
    return {
        "automation_branches_seen": len(set(branch_names)),
        "deleted_branches": deleted,
        "protected_open_heads": len(set(branch_names) & protected - {current_branch}),
        "deletions_remaining": max(0, len(stale) - MAX_BRANCH_DELETIONS_PER_RUN),
        "failed_deletions": failed,
    }


def pending_intake_signal_paths(repo: str, token: str, base_branch: str) -> set[str]:
    """Return Signal paths already present in qualifying open, trusted intake PRs.

    PR file metadata is treated strictly as data. This privileged collector
    never fetches, checks out, merges or executes a pending intake branch.
    """
    pending: set[str] = set()
    pulls = api_pages(
        f"/repos/{repo}/pulls?state=open&sort=created&direction=desc",
        token,
    )
    for pull in pulls:
        number = pull.get("number")
        base = pull.get("base") or {}
        head = pull.get("head") or {}
        if base.get("ref") != base_branch:
            continue
        if (base.get("repo") or {}).get("full_name", "").lower() != repo.lower():
            continue
        if not str(head.get("ref") or "").startswith(INTAKE_BRANCH_PREFIX):
            continue
        if (head.get("repo") or {}).get("full_name", "").lower() != repo.lower():
            continue
        if not isinstance(number, int):
            continue
        for item in api_pages(f"/repos/{repo}/pulls/{number}/files", token):
            filename = item.get("filename")
            if (
                item.get("status") != "removed"
                and isinstance(filename, str)
                and filename.startswith("knowledge/inbox/")
                and filename.endswith(".json")
            ):
                pending.add(filename)
    return pending


def staged_signal_paths() -> set[str]:
    result = git("diff", "--cached", "--name-only", "-z", "--", "knowledge/inbox")
    return {
        path for path in result.stdout.split("\0")
        if path.startswith("knowledge/inbox/") and path.endswith(".json")
    }


def stage_generated_paths() -> None:
    """Stage only generated paths that exist in this checkout."""
    paths = [
        path for path in ("knowledge/inbox", "knowledge/index")
        if Path(path).exists()
    ]
    if paths:
        git("add", "--", *paths)


def dispatch_intake_validation(
    repo: str,
    token: str,
    pull_request: dict[str, Any],
    expected_branch: str,
    default_branch: str,
) -> dict[str, str]:
    """Run validation from trusted default-branch code against a pinned intake SHA."""
    number = pull_request.get("number")
    head = pull_request.get("head") or {}
    base = pull_request.get("base") or {}
    head_ref = head.get("ref")
    head_sha = head.get("sha")
    base_ref = base.get("ref")
    if not isinstance(number, int) or number < 1:
        raise IntakeError("created intake PR has no valid number")
    if head_ref != expected_branch:
        raise IntakeError("created intake PR head does not match the generated branch")
    if base_ref != default_branch:
        raise IntakeError("created intake PR base does not match the trusted default branch")
    if not isinstance(head_sha, str) or len(head_sha) != 40 or any(c not in "0123456789abcdef" for c in head_sha):
        raise IntakeError("created intake PR head SHA is invalid")
    api_request(
        "POST",
        f"/repos/{repo}/actions/workflows/knowledge-validation.yml/dispatches",
        token,
        {
            "ref": default_branch,
            "inputs": {
                "intake_pr_number": str(number),
                "intake_head_ref": head_ref,
                "intake_head_sha": head_sha,
                "intake_base_ref": base_ref,
            },
        },
    )
    return {
        "status": "dispatched",
        "workflow": "knowledge-validation.yml",
        "trusted_ref": default_branch,
        "head_sha": head_sha,
    }


def publish_batch(repo: str, token: str, branch: str, base_branch: str,
                   failed_prs: list[dict[str, Any]] | None = None, *,
                   actions_token: str | None = None) -> dict[str, Any] | None:
    """Publish generated inbox/index data on a fresh branch based on trusted main."""
    stage_generated_paths()
    staged = git("diff", "--cached", "--quiet", check=False)
    if staged.returncode == 0:
        return None
    if staged.returncode != 1:
        raise IntakeError(staged.stderr.strip() or "Cannot inspect staged intake changes")
    current_signal_paths = staged_signal_paths()
    if current_signal_paths:
        overlap = current_signal_paths & pending_intake_signal_paths(repo, token, base_branch)
        if overlap == current_signal_paths:
            return {
                "deferred": True,
                "reason": "equivalent_signal_batch_pending",
                "overlapping_signal_count": len(overlap),
            }
        if overlap:
            # Remove only already-pending snapshots from this fresh branch.
            # Rebuild the index from the remaining inbox so it cannot reference
            # Signals whose records are intentionally deferred to another PR.
            for path in sorted(overlap):
                git("reset", "-q", "HEAD", "--", path)
                Path(path).unlink(missing_ok=True)
            run_trusted_python("tools/egm_knowledge.py", "index")
            stage_generated_paths()
    # Goldfish B7: bound the open-PR channel before creating another one.
    open_intake_prs = open_intake_pulls(repo, token)
    if len(open_intake_prs) >= MAX_OPEN_INTAKE_PRS:
        return {
            "deferred": True,
            "reason": "open_intake_pr_cap_reached",
            "open_intake_pr_count": len(open_intake_prs),
            "open_intake_pr_numbers": [pull["number"] for pull in open_intake_prs],
        }
    git("commit", "-m", "Capture trusted GitHub review signals")
    git_push(branch, token)
    body = ("## Automated intake batch\n\n"
            "Source-linked GitHub reviews/comments are stored as untrusted Signals. "
            "No Finding, Pattern, Rule or closure is auto-approved.\n\n"
            "This branch was created from the trusted default branch and contains only "
            "generated intake data. Review and merge only through normal protections.")
    if failed_prs:
        # Report per-PR collection failures to the merging human; error text is
        # provider-side/API-side messages, redacted defensively and flattened to a
        # single line so no embedded newline can inject markdown structure.
        notes = "\n".join(
            f"- PR #{entry.get('pr')}: "
            + " ".join(redact_excerpt(str(entry.get('error', '')), maximum=400).split())
            for entry in failed_prs
        )
        body += ("\n\n## Collection notes\n\n"
                 "Collection of these source PRs did not complete in this round; items "
                 "collected before the failure may already be present in this batch. "
                 "The next sweep retries them:\n\n" + notes)
    pr = api_request("POST", f"/repos/{repo}/pulls", token, {
        "title": "Engineering knowledge intake sync", "head": branch, "base": base_branch,
        "body": body,
        "draft": True,
    })
    # Dispatch uses the narrowly scoped workflow GITHUB_TOKEN; the publisher
    # App intentionally has no Actions permission.
    validation = dispatch_intake_validation(repo, actions_token or token, pr, branch, base_branch)
    return {
        "number": pr.get("number"),
        "url": pr.get("html_url"),
        "branch": branch,
        "validation": validation,
    }

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event-file", type=Path, required=True)
    parser.add_argument("--event-name", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--run-attempt", default=os.environ.get("GITHUB_RUN_ATTEMPT", "1"))
    parser.add_argument("--pr-number", type=int)
    parser.add_argument("--since-days", type=int, default=7)
    parser.add_argument("--max-prs", type=int, default=50)
    parser.add_argument("--project-id", default=os.environ.get("EGM_PROJECT_ID", "egm-engineering-system"))
    args = parser.parse_args(argv)
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    publisher_token = os.environ.get("EGM_SINK_GITHUB_TOKEN", "")
    workflow_token = os.environ.get("GITHUB_TOKEN", "")
    if "/" not in repo or not publisher_token or not workflow_token:
        print(
            "GITHUB_REPOSITORY, EGM_SINK_GITHUB_TOKEN and GITHUB_TOKEN are required",
            file=sys.stderr,
        )
        return 2
    try:
        payload = read_event(args.event_file)
        numbers = resolve_pr_numbers(
            repo, publisher_token, args.event_name, payload,
            args.pr_number, args.since_days, args.max_prs,
            actions_token=workflow_token,
        )
        if not numbers:
            # Idle sweep: still run the bounded branch hygiene so stale
            # automation branches do not survive quiet periods (CodeRabbit finding).
            idle_branch = f"{INTAKE_BRANCH_PREFIX}{args.run_id}-{args.run_attempt}"
            try:
                idle_cleanup = cleanup_intake_branches(repo, publisher_token, idle_branch)
            except IntakeError as exc:
                idle_cleanup = {"error": str(exc)}
            print(json.dumps({
                "message": "No recently updated PRs selected; no changes made.",
                "branch_cleanup": idle_cleanup,
            }, ensure_ascii=False))
            return 0
        branch, base_branch = prepare_branch(repo, publisher_token, args.run_id, args.run_attempt)
        totals = {"created": 0, "duplicate": 0, "objects": 0, "prs": 0}
        failed_prs: list[dict[str, Any]] = []
        for number in numbers:
            try:
                counts = collect_one_pr(repo, args.project_id, publisher_token, number, args.event_name)
            except (IntakeError, KnowledgeError) as exc:
                # Per-PR fault isolation (Goldfish B3): untrusted per-source
                # content or a per-source API error must not void the whole
                # round. The failure is recorded, reported in the intake PR
                # body, and retried by the next scheduled sweep.
                failed_prs.append({"pr": number, "error": str(exc)})
                continue
            totals["prs"] += 1
            for key in ("created", "duplicate", "objects"):
                totals[key] += counts[key]
        if not totals["prs"]:
            # Every selected PR failed: a systemic condition. Fail loudly and
            # publish nothing instead of reporting an empty successful round.
            print(json.dumps(
                {"selected_prs": numbers, "failed_prs": failed_prs}, ensure_ascii=False
            ), file=sys.stderr)
            return 1
        # Data-shape validation of the generated branch runs here, from trusted
        # default-branch code. The full test suite is decoupled from collection
        # liveness: it runs on the intake PR (required check and dispatched
        # validation) before any merge, so a code-test failure on main cannot
        # block signal collection (Goldfish B3).
        run_trusted_python("tools/egm_knowledge.py", "validate")
        run_trusted_python("tools/validate_migration.py")
        run_trusted_python("tools/egm_knowledge.py", "index")
        run_trusted_python("tools/egm_knowledge.py", "validate-receipts")
        published = publish_batch(
            repo, publisher_token, branch, base_branch, failed_prs,
            actions_token=workflow_token,
        )
        try:
            cleanup = cleanup_intake_branches(repo, publisher_token, branch)
        except IntakeError as exc:
            # Hygiene must not void a successful round's report (review finding):
            # record the failure and keep publishing green. Trusted-side errors
            # outside IntakeError still abort the run loudly.
            cleanup = {"error": str(exc)}
        output = {
            "selected_prs": numbers,
            "totals": totals,
            "publication": published,
            "branch_cleanup": cleanup,
        }
        if failed_prs:
            output["failed_prs"] = failed_prs
        if (
            isinstance(published, dict)
            and published.get("reason") == "open_intake_pr_cap_reached"
        ):
            # CodeRabbit finding: cap-deferred Signals exist only in this ephemeral
            # workspace. Once their source PR closes, only a manual dispatch with
            # that PR number can recover them, so name the affected PRs here.
            output["unpublished_collected_prs"] = numbers
        print(json.dumps(output, ensure_ascii=False))
        return 0
    except (IntakeError, KnowledgeError, OSError, ValueError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
