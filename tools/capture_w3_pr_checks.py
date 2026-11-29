"""Read-only capture of exact-head workflow checks, commit statuses and PR reviews.

The W3 queue is the authoritative PR inventory. This companion snapshot binds
all check/review evidence to the exact W3 head SHA and fails closed if the queue
or any PR changes during capture. It never mutates GitHub state.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.capture_w3_pr_queue import CaptureError, api_get, api_pages

API = "https://api.github.com"
QUEUE = Path("registry/peos/app-java-v3.w3-pr-queue.json")
REGISTRY = Path("registry/peos/app-java-v3.w3-pr-checks.json")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
FILE_LIST_RE = re.compile(r"Files selected for processing:\s*(\d+)", re.IGNORECASE)
CHECK_STATUSES = {"queued", "in_progress", "completed"}
COMMIT_STATES = {"pending", "error", "failure", "success"}
REVIEW_STATES = {"APPROVED", "CHANGES_REQUESTED", "COMMENTED", "DISMISSED", "PENDING"}


def _require_sha(value: Any, label: str) -> str:
    if not isinstance(value, str) or not SHA_RE.fullmatch(value):
        raise CaptureError(f"{label} must be a full lowercase 40-character SHA")
    return value


def _check_pages(repository: str, head_sha: str, token: str) -> list[dict[str, Any]]:
    """Read the latest check run for each check suite on the exact commit."""
    records: list[dict[str, Any]] = []
    page = 1
    while True:
        response = api_get(
            f"/repos/{repository}/commits/{head_sha}/check-runs"
            f"?filter=latest&per_page=100&page={page}",
            token,
        )
        if not isinstance(response, dict) or not isinstance(response.get("check_runs"), list):
            raise CaptureError(f"GitHub returned an invalid check-runs response for {head_sha}")
        batch = response["check_runs"]
        records.extend(item for item in batch if isinstance(item, dict))
        if len(batch) < 100:
            return records
        page += 1
        if page > 100:
            raise CaptureError(f"Check-run pagination safety limit reached for {head_sha}")


def _check_record(raw: dict[str, Any], head_sha: str, pr_number: int) -> dict[str, Any]:
    check_head = _require_sha(raw.get("head_sha"), f"PR #{pr_number} check-run head_sha")
    if check_head != head_sha:
        raise CaptureError(
            f"PR #{pr_number} received check-run {raw.get('name')!r} for {check_head}, "
            f"not its exact head {head_sha}"
        )
    status = raw.get("status")
    if status not in CHECK_STATUSES:
        raise CaptureError(f"PR #{pr_number} has unknown check-run status {status!r}")
    conclusion = raw.get("conclusion")
    if status == "completed" and not isinstance(conclusion, str):
        raise CaptureError(f"PR #{pr_number} completed check-run has no conclusion")
    if status != "completed" and conclusion is not None:
        raise CaptureError(f"PR #{pr_number} unfinished check-run unexpectedly has a conclusion")
    name = raw.get("name")
    if not isinstance(name, str) or not name.strip():
        raise CaptureError(f"PR #{pr_number} has a check-run without a name")
    app = raw.get("app") or {}
    check_id = raw.get("id")
    if not isinstance(check_id, int) or check_id < 1:
        raise CaptureError(f"PR #{pr_number} check-run has no valid id")
    return {
        "id": check_id,
        "name": name,
        "app_slug": app.get("slug") if isinstance(app, dict) else None,
        "status": status,
        "conclusion": conclusion,
        "head_sha": check_head,
        "html_url": raw.get("html_url"),
        "details_url": raw.get("details_url"),
        "started_at": raw.get("started_at"),
        "completed_at": raw.get("completed_at"),
    }


def _latest_statuses(repository: str, head_sha: str, token: str, pr_number: int) -> list[dict[str, Any]]:
    """Capture one newest commit status per context; GitHub returns newest first."""
    raw_statuses = api_pages(f"/repos/{repository}/commits/{head_sha}/statuses", token)
    latest_by_context: dict[str, dict[str, Any]] = {}
    for raw in raw_statuses:
        status_sha = _require_sha(raw.get("sha"), f"PR #{pr_number} commit-status SHA")
        if status_sha != head_sha:
            raise CaptureError(
                f"PR #{pr_number} received commit status for {status_sha}, not exact head {head_sha}"
            )
        context = raw.get("context")
        state = raw.get("state")
        if not isinstance(context, str) or not context.strip() or state not in COMMIT_STATES:
            raise CaptureError(f"PR #{pr_number} has malformed commit status context/state")
        latest_by_context.setdefault(context, {
            "context": context,
            "state": state,
            "sha": status_sha,
            "target_url": raw.get("target_url"),
            "description": raw.get("description"),
            "updated_at": raw.get("updated_at"),
            "creator": (raw.get("creator") or {}).get("login"),
        })
    return [latest_by_context[key] for key in sorted(latest_by_context)]


def _review_record(raw: dict[str, Any], head_sha: str, pr_number: int) -> dict[str, Any]:
    review_id = raw.get("id")
    if not isinstance(review_id, int) or review_id < 1:
        raise CaptureError(f"PR #{pr_number} has a review without a valid id")
    state = raw.get("state")
    if state not in REVIEW_STATES:
        raise CaptureError(f"PR #{pr_number} review {review_id} has unknown state {state!r}")
    commit_id = raw.get("commit_id")
    if commit_id is not None:
        _require_sha(commit_id, f"PR #{pr_number} review {review_id} commit_id")
    user = raw.get("user") or {}
    author = user.get("login") if isinstance(user, dict) else None
    if not isinstance(author, str) or not author:
        author = "unknown"
    body = raw.get("body") if isinstance(raw.get("body"), str) else ""
    file_match = FILE_LIST_RE.search(body)
    return {
        "id": review_id,
        "author": author,
        "author_type": user.get("type") if isinstance(user, dict) else None,
        "author_association": raw.get("author_association"),
        "state": state,
        "commit_id": commit_id,
        "is_current_head": commit_id == head_sha,
        "submitted_at": raw.get("submitted_at"),
        "html_url": raw.get("html_url"),
        "has_processed_file_declaration": file_match is not None,
        "processed_file_count": int(file_match.group(1)) if file_match else None,
    }


def _summarize(
    checks: list[dict[str, Any]],
    statuses: list[dict[str, Any]],
    reviews: list[dict[str, Any]],
) -> dict[str, Any]:
    conclusions = Counter(
        item["conclusion"] if item["status"] == "completed" else item["status"]
        for item in checks
    )
    status_states = Counter(item["state"] for item in statuses)
    current_reviews = [item for item in reviews if item["is_current_head"]]
    current_coderabbit = [
        item for item in current_reviews
        if item["author"].lower() in {"coderabbitai", "coderabbitai[bot]"}
    ]
    latest_coderabbit = current_coderabbit[-1] if current_coderabbit else None
    return {
        "check_run_count": len(checks),
        "check_run_states": dict(sorted(conclusions.items())),
        "pending_check_run_count": sum(item["status"] != "completed" for item in checks),
        "commit_status_count": len(statuses),
        "commit_status_states": dict(sorted(status_states.items())),
        "current_head_review_count": len(current_reviews),
        "current_head_approval_count": sum(item["state"] == "APPROVED" for item in current_reviews),
        "current_head_changes_requested_count": sum(
            item["state"] == "CHANGES_REQUESTED" for item in current_reviews
        ),
        "current_head_coderabbit_review_count": len(current_coderabbit),
        "current_head_coderabbit_file_declaration_count": sum(
            item["has_processed_file_declaration"] for item in current_coderabbit
        ),
        "latest_current_head_coderabbit_state": (
            latest_coderabbit["state"] if latest_coderabbit else None
        ),
    }


def build_snapshot(
    repository: str,
    queue: dict[str, Any],
    pull_details: list[dict[str, Any]],
    check_runs_by_pr: dict[int, list[dict[str, Any]]],
    statuses_by_pr: dict[int, list[dict[str, Any]]],
    reviews_by_pr: dict[int, list[dict[str, Any]]],
    snapshot_date: str | None = None,
    captured_at: str | None = None,
) -> dict[str, Any]:
    """Build a W3 check/review snapshot bound one-to-one to the W3 queue."""
    source = next(
        (item for item in queue.get("sources", []) if item.get("repository") == repository),
        {},
    )
    main_sha = _require_sha(source.get("commit_sha"), "W3 current main SHA")
    if source.get("ref") != "main":
        raise CaptureError("W3 queue source must refer to main")

    expected = {
        int(item["pr_number"]): item
        for item in queue.get("records", [])
        if isinstance(item.get("pr_number"), int)
    }
    details_by_number: dict[int, dict[str, Any]] = {}
    for pr in pull_details:
        number = pr.get("number")
        if not isinstance(number, int) or number in details_by_number:
            raise CaptureError("Pull request details contain a missing or duplicate PR number")
        details_by_number[number] = pr
    if set(details_by_number) != set(expected):
        missing = sorted(set(expected) - set(details_by_number))
        extra = sorted(set(details_by_number) - set(expected))
        raise CaptureError(f"PR inventory changed during check capture; missing={missing}, extra={extra}")

    records: list[dict[str, Any]] = []
    for number in sorted(expected):
        queued = expected[number]
        pr = details_by_number[number]
        if pr.get("state") != "open":
            raise CaptureError(f"PR #{number} is no longer open; refresh W3 before capturing checks")
        base = pr.get("base") or {}
        head = pr.get("head") or {}
        base_sha = _require_sha(base.get("sha"), f"PR #{number} current base SHA")
        head_sha = _require_sha(head.get("sha"), f"PR #{number} current head SHA")
        if (
            base.get("ref") != queued.get("base_branch")
            or base_sha != queued.get("base_sha")
            or head_sha != queued.get("head_sha")
            or head.get("ref") != queued.get("head_branch")
            or bool(pr.get("draft", False)) != bool(queued.get("draft", False))
        ):
            raise CaptureError(
                f"PR #{number} refs changed during capture; refresh W3 before recording check evidence"
            )

        raw_checks = check_runs_by_pr.get(number)
        raw_statuses = statuses_by_pr.get(number)
        raw_reviews = reviews_by_pr.get(number)
        if raw_checks is None or raw_statuses is None or raw_reviews is None:
            raise CaptureError(f"PR #{number} is missing check, status or review capture")
        checks = sorted(
            (_check_record(item, head_sha, number) for item in raw_checks),
            key=lambda item: (item["name"].casefold(), item["app_slug"] or "", item["id"] or 0),
        )
        statuses = sorted(
            (_latest_status_record for _latest_status_record in raw_statuses),
            key=lambda item: item["context"].casefold(),
        )
        for status in statuses:
            if status.get("sha") != head_sha:
                raise CaptureError(f"PR #{number} status evidence is not tied to current head")
        reviews = [_review_record(item, head_sha, number) for item in raw_reviews]
        reviews.sort(key=lambda item: (item["submitted_at"] or "", item["id"]))

        records.append({
            "id": f"W3-CHECKS-PR-{number}",
            "pr_number": number,
            "state": "open",
            "draft": bool(pr.get("draft", False)),
            "base_sha": base_sha,
            "head_sha": head_sha,
            "changed_files": pr.get("changed_files"),
            "check_runs": checks,
            "commit_statuses": statuses,
            "reviews": reviews,
            "check_summary": _summarize(checks, statuses, reviews),
            "assessment": (
                f"Read-only exact-head evidence for PR #{number}; check conclusions and review states "
                "are observations only and do not authorize merge."
            ),
        })

    observed = captured_at or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return {
        "schema_version": 1,
        "kind": "w3_pr_check_snapshot",
        "snapshot_date": snapshot_date or date.today().isoformat(),
        "captured_at": observed,
        "sources": [{
            "system": "github",
            "repository": repository,
            "ref": "main",
            "commit_sha": main_sha,
            "capture_method": (
                "Read-only GitHub REST API capture of current PR metadata, latest check runs "
                "for each exact head SHA, latest commit status per context, and all PR review "
                "submissions with current-head and CodeRabbit processed-file declaration flags."
            ),
        }],
        "open_pr_count": len(records),
        "records": records,
        "assessment": (
            f"Exact-head check and review evidence for {len(records)} open PRs. "
            "Queued, in-progress, skipped, neutral and missing checks are not treated as success; "
            "review states remain separate from check conclusions."
        ),
        "anomalies": [
            "Evidence is invalidated when a PR base/head SHA changes; refresh the W3 queue and recapture.",
            "A review on an earlier commit is not a review of the current PR head.",
            "An APPROVED review without a processed-file declaration is not CodeRabbit file-coverage proof.",
            "GitHub mergeable metadata and successful checks do not authorize merge.",
        ],
    }


def capture(repository: str, token: str, root: Path = ROOT) -> dict[str, Any]:
    if not token:
        raise CaptureError("A read-only GitHub token is required")
    queue_path = root / QUEUE
    queue = json.loads(queue_path.read_text(encoding="utf-8"))
    source = next(
        (item for item in queue.get("sources", []) if item.get("repository") == repository),
        {},
    )
    main_sha = _require_sha(source.get("commit_sha"), "W3 current main SHA")
    repo_info = api_get(f"/repos/{repository}", token)
    if repo_info.get("default_branch") != "main":
        raise CaptureError("Configured repository default branch is not main")
    latest_main = api_get(f"/repos/{repository}/commits/main", token)
    if latest_main.get("sha") != main_sha:
        raise CaptureError("GitHub main changed since W3 capture; refresh W3 before capturing check evidence")

    queue_records = queue.get("records", [])
    details = [
        api_get(f"/repos/{repository}/pulls/{item['pr_number']}", token)
        for item in queue_records
    ]
    checks_by_pr: dict[int, list[dict[str, Any]]] = {}
    statuses_by_pr: dict[int, list[dict[str, Any]]] = {}
    reviews_by_pr: dict[int, list[dict[str, Any]]] = {}
    for pr in details:
        number = pr.get("number")
        head_sha = _require_sha((pr.get("head") or {}).get("sha"), f"PR #{number} head SHA")
        checks_by_pr[number] = _check_pages(repository, head_sha, token)
        statuses_by_pr[number] = _latest_statuses(repository, head_sha, token, number)
        reviews_by_pr[number] = api_pages(f"/repos/{repository}/pulls/{number}/reviews", token)

    return build_snapshot(
        repository, queue, details, checks_by_pr, statuses_by_pr, reviews_by_pr
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", default="waelhe/app-java-v3")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--token-env", default="GITHUB_TOKEN")
    parser.add_argument("--check", action="store_true", help="compare against checked-in evidence; do not write")
    parser.add_argument("--write", action="store_true", help="replace the checked-in evidence snapshot")
    args = parser.parse_args(argv)
    if args.check and args.write:
        parser.error("--check and --write are mutually exclusive")
    path = args.root / REGISTRY
    try:
        snapshot = capture(args.repository, os.environ.get(args.token_env, ""), args.root)
        rendered = json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != rendered:
                print("W3 check/review evidence is stale; capture and review the current exact-head evidence.")
                return 1
            print("W3 check/review evidence: current")
            return 0
        if args.write:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(path.suffix + ".tmp")
            temporary.write_text(rendered, encoding="utf-8")
            temporary.replace(path)
            print(f"Updated {path.relative_to(args.root)} with {snapshot['open_pr_count']} exact-head PR records.")
            return 0
        print(rendered, end="")
        return 0
    except (OSError, json.JSONDecodeError, CaptureError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
