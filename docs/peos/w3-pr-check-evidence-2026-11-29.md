# W3 exact-head check and review evidence — 2026-11-29

**Captured at:** 2026-11-29T07:56:56.994Z  
**Source:** `waelhe/app-java-v3/main@9b5e29afd0a5a344a8ac04a51a51da32fe134d10`  
**Queue:** 25 open PRs; registry `registry/peos/app-java-v3.w3-pr-queue.json`  
**Evidence registry:** `registry/peos/app-java-v3.w3-pr-checks.json`  
**Capture tool:** `tools/capture_w3_pr_checks.py`

## Capture contract

This is a separate, read-only snapshot. For each of the 25 open PRs it records:
- the exact base SHA, head SHA, and Draft state checked against W3;
- the latest GitHub Check Runs returned for that exact head;
- the newest commit Status per context, queried through `/commits/{head_sha}/statuses`;
- submitted PR reviews, their reviewed commit IDs, whether they apply to the exact current head, and whether CodeRabbit declared its processed-file list.

The Check Runs include their returned `head_sha`. GitHub's combined commit-status objects do not repeat the SHA in each status object; therefore the registry records `queried_sha`, the exact SHA in the status endpoint path, rather than inventing a response field. A review on an earlier commit remains in the history with `is_current_head=false`.

## Queue-wide measurement

| Signal | Count |
|---|---:|
| Open PRs captured | 25 |
| Check Runs | 527 |
| Successful Check Runs | 186 |
| Failed Check Runs | 65 |
| Skipped Check Runs | 105 |
| Neutral Check Runs | 24 |
| Queued Check Runs | 126 |
| In-progress Check Runs | 21 |
| Latest commit statuses | 25 (24 success, 1 failure) |
| Reviews attached to exact current heads | 3 |
| Exact-head approvals | 2 |
| Exact-head changes requested | 1 |
| Exact-head CodeRabbit reviews with a processed-file declaration | 1 |

A completed success is the only success state. Queued and in-progress checks remain pending; skipped and neutral checks are not promoted to success. The snapshot is dated: a changed PR head invalidates its check/review evidence and requires a new capture.

## Findings requiring action

| PR | Exact-head evidence at capture | Assessment |
|---:|---|---|
| #787 | 45 success, 6 skipped, 2 failures; 571 changed files; no direct exact-head review | CodeRabbit Gate and Gate Health failed. Gate Health reported 15 production watchdog probe failures and that 5/5 recent CodeRabbit gate failures were provider refusals/rate-limit or skipped responses. The full-commerce candidate still requires a valid six-shard exact-blob coverage manifest; inventory/mergeable metadata is not coverage proof. |
| #806–#811 | 51 total Check Run failures across the six shards; zero exact-head reviews | These are permanently tracking-only coverage shards, not feature candidates to merge. Failures are retained and visible; no shard is authorized for merge. |
| #816 | Exact-head CodeRabbit review is CHANGES_REQUESTED; its processed-file declaration covers 2 files; 10 checks queued/in progress | Resolve current findings and obtain a new review on the final head; current gate failed. |
| #819 | Test shard 2/8 and CodeRabbit Gate failed; 9 checks pending | The test shard log shows Maven Central HTTP 429 while resolving `surefire-junit-platform:3.5.6`; this is repository rate limiting, not a demonstrated assertion failure. Gate still lacks an exact-head completed review. |
| #820 | Exact-head CodeRabbit review is APPROVED but its body has no processed-file declaration; CodeRabbit Gate failed; 11 checks pending | Approval alone does not satisfy the repository's file-coverage gate. Obtain the bot's full processed-file declaration and rerun the gate. |
| #821 | CodeRabbit Gate failed; 4 checks pending; no exact-head review | Current-head review remains outstanding. |
| #822 | No failed Check Runs; 10 checks queued; no exact-head review | Not ready for a merge decision until checks and review are complete. |
| #823 | No failed Check Runs; 7 checks pending; no exact-head review | Not ready for a merge decision until checks and review are complete. |
| #826 | No failed Check Runs; 13 checks pending; no exact-head review | Not ready for a merge decision until checks and review are complete. |
| #827 | Exact-head CodeRabbit review is APPROVED but has no processed-file declaration; CodeRabbit Gate failed; 3 checks pending | Same coverage-proof gap as #820. Approval without processed-file evidence is insufficient. |
| #828, #831, #832, #833 | No failed Check Runs in this capture; 11, 16, 11, and 11 checks respectively queued/in progress; no exact-head review | Not yet merge-ready. PR #832 also remains blocked by the separate owner accounting decision. PR #833's object-version deletion proof remains a separate release requirement. |
| #834 | No failed Check Runs; 5 checks pending; no exact-head review | Not yet merge-ready. |
| #837 | 21 success, 4 skipped, 1 neutral, no pending checks; no exact-head review | Documentation PR remains stacked on PR #787's branch; preserve stack dependency. |
| #840 | Draft; 16 checks pending; latest Snyk commit status is failure (`18 tests have failed`); no exact-head review | Keep Draft. Do not treat skipped checks or a missing CodeRabbit review as promotion permission. |
| #841 | OpenRewrite recipe discovery/dry-run failed; 5 checks pending; no exact-head review | Job log shows Maven Central HTTP 429 resolving `maven-help-plugin:3.5.1`; retry only after repository rate limiting clears. |
| #847 | No failed Check Runs; 5 checks pending; no exact-head review | Not yet merge-ready. |
| #850 | 22 success and 4 skipped; commit status success; no review | New Dependabot dependency-review action update. Checks are clean in this capture, but merge still requires the repository's dependency/update policy and maintainer acceptance. |

## Guardrails

- PR #787 remains the single full-commerce release candidate.
- PRs #806–#811 remain `tracking_only_do_not_merge`.
- PR #832 remains blocked by the accounting owner decision.
- PR #840 remains Draft.
- PR #837 remains stacked; do not retarget it to `main` without resolving its dependency on #787.
- No record in this snapshot grants merge authorization. Passing checks alone do not prove architectural acceptance, exact-head review, migration safety, or production readiness.

## Post-capture invalidation

After this snapshot was captured, backend PR #816 received documentation-only corrections to the B4/G7 registration rule and adversarial finding counts. Its new head is `9da02b88d2c81a6695f22b70b553ab30e8f1a448`; GitHub shows its new check runs queued at the time of this note. Therefore the #816 record in this 07:56Z snapshot is historical and must not be used as evidence for the new head. The PR queue and check evidence must be recaptured together before any current-state or merge decision.

## Re-capture

Use a read-only GitHub App installation token scoped to `waelhe/app-java-v3`, with repository permissions **Contents: read**, **Pull requests: read**, **Checks: read**, and **Commit statuses: read**. Do not grant source write permissions.

```bash
EGM_SOURCE_GITHUB_TOKEN=... python tools/capture_w3_pr_checks.py --token-env EGM_SOURCE_GITHUB_TOKEN
```

The command defaults to stdout. Use `--write` only after reviewing the captured JSON, and `--check` to detect stale evidence. The capture fails closed if `main`, the W3 queue, or any PR base/head/draft ref changes during collection. The scheduled/manual workflow is `.github/workflows/w3-pr-check-evidence.yml`. It skips cleanly when App credentials are absent; when configured, it requests a short-lived source token scoped to `app-java-v3` with Contents, Pull requests, Checks and Commit statuses read permissions, refreshes the W3 queue and base comparisons first, captures exact-head evidence second, and uploads both JSON snapshots as a 14-day artifact. The source App must be installed on `waelhe/app-java-v3` with those permissions approved by its owner. The workflow never writes to the source repository and does not commit the generated snapshot back to `main`.
