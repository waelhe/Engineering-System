from __future__ import annotations

import pytest

from tools.capture_w3_pr_checks import CaptureError, build_snapshot


MAIN_SHA = "a" * 40
HEAD_ONE = "b" * 40
HEAD_TWO = "c" * 40


def _queue():
    return {
        "schema_version": 1,
        "kind": "w3_pr_queue_snapshot",
        "snapshot_date": "2026-11-29",
        "sources": [{
            "system": "github",
            "repository": "waelhe/app-java-v3",
            "ref": "main",
            "commit_sha": MAIN_SHA,
            "capture_method": "Read-only capture fixture.",
        }],
        "open_pr_count": 2,
        "records": [
            {
                "id": "W3-PR-816",
                "pr_number": 816,
                "state": "open",
                "draft": False,
                "base_branch": "main",
                "base_sha": MAIN_SHA,
                "head_branch": "feature/816",
                "head_sha": HEAD_ONE,
                "category": "review",
                "merge_policy": "ordinary_review_required",
                "assessment": "Fixture record for PR #816.",
            },
            {
                "id": "W3-PR-820",
                "pr_number": 820,
                "state": "open",
                "draft": False,
                "base_branch": "main",
                "base_sha": MAIN_SHA,
                "head_branch": "feature/820",
                "head_sha": HEAD_TWO,
                "category": "review",
                "merge_policy": "ordinary_review_required",
                "assessment": "Fixture record for PR #820.",
            },
        ],
    }


def _pull(number: int, head_sha: str):
    return {
        "number": number,
        "state": "open",
        "draft": False,
        "base": {"sha": MAIN_SHA, "ref": "main"},
        "head": {"sha": head_sha, "ref": f"feature/{number}"},
        "changed_files": 2,
    }


def _check(head_sha: str, *, status: str = "completed", conclusion: str | None = "success", name: str = "CI"):
    return {
        "id": 1001,
        "name": name,
        "app": {"slug": "github-actions"},
        "status": status,
        "conclusion": conclusion,
        "head_sha": head_sha,
        "html_url": "https://github.com/owner/repo/runs/1001",
        "details_url": "https://github.com/owner/repo/actions/runs/1001",
        "started_at": "2026-11-29T08:00:00Z",
        "completed_at": "2026-11-29T08:01:00Z" if status == "completed" else None,
    }


def _status(head_sha: str):
    return {
        "context": "external/security",
        "state": "success",
        "queried_sha": head_sha,
        "target_url": "https://example.invalid/status/1",
        "description": "Completed",
        "updated_at": "2026-11-29T08:01:00Z",
        "creator": "security-bot",
    }


def _review(review_id: int, commit_id: str, body: str, *, state: str = "COMMENTED"):
    return {
        "id": review_id,
        "user": {"login": "coderabbitai[bot]", "type": "Bot"},
        "author_association": "NONE",
        "state": state,
        "commit_id": commit_id,
        "submitted_at": "2026-11-29T08:02:00Z",
        "html_url": f"https://github.com/owner/repo/pull/816#pullrequestreview-{review_id}",
        "body": body,
    }


def test_w3_check_capture_binds_checks_statuses_and_reviews_to_exact_heads():
    queue = _queue()
    old_head = "d" * 40
    snapshot = build_snapshot(
        "waelhe/app-java-v3",
        queue,
        [_pull(816, HEAD_ONE), _pull(820, HEAD_TWO)],
        {
            816: [_check(HEAD_ONE)],
            820: [_check(HEAD_TWO, status="queued", conclusion=None, name="Integration")],
        },
        {
            816: [_status(HEAD_ONE)],
            820: [_status(HEAD_TWO)],
        },
        {
            816: [
                _review(1, old_head, "Files selected for processing: 2"),
                _review(2, HEAD_ONE, "Files selected for processing: 2", state="APPROVED"),
            ],
            820: [],
        },
        snapshot_date="2026-11-29",
        captured_at="2026-11-29T08:03:00Z",
    )

    by_number = {item["pr_number"]: item for item in snapshot["records"]}
    pr816 = by_number[816]
    pr820 = by_number[820]

    assert snapshot["open_pr_count"] == 2
    assert snapshot["captured_at"] == "2026-11-29T08:03:00Z"
    assert pr816["head_sha"] == HEAD_ONE
    assert pr816["check_runs"][0]["head_sha"] == HEAD_ONE
    assert pr816["commit_statuses"][0]["queried_sha"] == HEAD_ONE
    assert pr816["reviews"][0]["is_current_head"] is False
    assert pr816["reviews"][1]["is_current_head"] is True
    assert pr816["reviews"][1]["has_processed_file_declaration"] is True
    assert pr816["reviews"][1]["processed_file_count"] == 2
    assert pr816["check_summary"]["current_head_coderabbit_review_count"] == 1
    assert pr816["check_summary"]["latest_current_head_coderabbit_state"] == "APPROVED"
    assert pr820["check_summary"]["pending_check_run_count"] == 1
    assert pr820["check_runs"][0]["conclusion"] is None


def test_w3_check_capture_fails_if_pr_head_changed_after_queue_capture():
    queue = _queue()
    with pytest.raises(CaptureError, match="refs changed during capture"):
        build_snapshot(
            "waelhe/app-java-v3",
            queue,
            [_pull(816, "e" * 40), _pull(820, HEAD_TWO)],
            {816: [], 820: []},
            {816: [], 820: []},
            {816: [], 820: []},
        )


def test_w3_check_capture_fails_if_any_check_run_is_not_for_exact_head():
    queue = _queue()
    with pytest.raises(CaptureError, match="not its exact head"):
        build_snapshot(
            "waelhe/app-java-v3",
            queue,
            [_pull(816, HEAD_ONE), _pull(820, HEAD_TWO)],
            {816: [_check("e" * 40)], 820: []},
            {816: [], 820: []},
            {816: [], 820: []},
        )


def test_w3_check_capture_fails_if_commit_status_is_not_for_exact_head():
    queue = _queue()
    with pytest.raises(CaptureError, match="not tied to queried current head"):
        build_snapshot(
            "waelhe/app-java-v3",
            queue,
            [_pull(816, HEAD_ONE), _pull(820, HEAD_TWO)],
            {816: [], 820: []},
            {816: [_status("e" * 40)], 820: []},
            {816: [], 820: []},
        )


def test_w3_check_capture_requires_one_to_one_coverage_of_queue():
    queue = _queue()
    with pytest.raises(CaptureError, match="inventory changed"):
        build_snapshot(
            "waelhe/app-java-v3",
            queue,
            [_pull(816, HEAD_ONE)],
            {816: []},
            {816: []},
            {816: []},
        )


def test_w3_check_capture_marks_reviews_on_old_commits_as_not_current():
    queue = _queue()
    snapshot = build_snapshot(
        "waelhe/app-java-v3",
        queue,
        [_pull(816, HEAD_ONE), _pull(820, HEAD_TWO)],
        {816: [], 820: []},
        {816: [], 820: []},
        {
            816: [_review(1, "e" * 40, "Old review")],
            820: [],
        },
    )
    by_number = {item["pr_number"]: item for item in snapshot["records"]}
    assert by_number[816]["reviews"][0]["is_current_head"] is False
    assert by_number[816]["check_summary"]["current_head_review_count"] == 0


def test_commit_status_capture_records_the_sha_from_the_exact_query_path(monkeypatch):
    from tools import capture_w3_pr_checks

    queried_paths = []

    def fake_api_pages(path, token):
        queried_paths.append(path)
        # GitHub status objects contain context/state/target_url, not a repeated SHA.
        return [{
            "context": "continuous-integration",
            "state": "success",
            "target_url": "https://example.invalid/build/42",
            "description": "Passed",
            "updated_at": "2026-11-29T08:01:00Z",
            "creator": {"login": "ci"},
        }]

    monkeypatch.setattr(capture_w3_pr_checks, "api_pages", fake_api_pages)
    captured = capture_w3_pr_checks._latest_statuses(
        "waelhe/app-java-v3", HEAD_ONE, "read-only-token", 816
    )

    assert queried_paths == [
        f"/repos/waelhe/app-java-v3/commits/{HEAD_ONE}/statuses"
    ]
    assert captured[0]["queried_sha"] == HEAD_ONE
    assert "sha" not in captured[0]
