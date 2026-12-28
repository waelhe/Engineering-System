# W3 live backend PR evidence — 2026-12-28

## Source identity

- Repository: `waelhe/app-java-v3`
- Captured branch: `main@7a37aa95253899e46808d7d8081db016c90d070a`
- Open PRs: **26**, all targeting `main`.
- Queue bases: 2 PRs one commit behind; 19 PRs five commits behind; 5 PRs nine commits behind. All are ancestral; none is diverged or ahead of main.

## Exact-head CI and review evidence

| Evidence | Count |
|---|---:|
| PRs covered | 26 / 26 |
| Check Runs | 781 |
| Check Run success | 482 |
| Check Run failure | 115 |
| Check Run skipped | 163 |
| Check Run neutral | 8 |
| Check Run in progress | 10 |
| Check Run queued | 3 |
| Latest commit-status contexts | 26 (all success) |
| Review submissions | 652 |
| Reviews on current PR heads | 9 |
| Current-head approvals | 2 |
| Current-head changes requested | 0 |
| Current-head CodeRabbit reviews | 5 |
| CodeRabbit processed-file declarations | 0 |
| Checks still pending/in progress | 13 |

The 26 commit-status contexts are green, but that does **not** override the 115 failing Check Runs. There are 13 Check Runs still queued or in progress. Of nine reviews attached to exact current heads, only two are approvals; five current-head CodeRabbit reviews have no explicit processed-file declaration. A missing declaration is not accepted as coverage.

## Exact-head review-thread inventory

| Measure | Count |
|---|---:|
| Review threads | 932 |
| Resolved | 471 |
| Unresolved | 461 |
| Unresolved on tracking-only shards #806–#811 | 452 |
| Unresolved on ordinary PRs | 9 |

Unresolved ordinary threads are on PR #833 (8) and #840 (1). PR #861 has no unresolved review threads in this capture. The 452 unresolved threads on #806–#811 are tracking-only; the shards are never-merge and must not be merged independently.

## PR-specific governance

- **#787:** the single full-commerce candidate. It has no current-head review approval and its GitHub merge state is dirty/conflicting. Do not merge until conflicts, exact-head reviews and commerce coverage are resolved.
- **#806–#811:** permanent never-merge tracking shards, irrespective of future green checks.
- **#879:** T3 merge automation. It has no review submissions/current-head approval in this capture. The repository is a small public OSS repository where CodeRabbit reports auto-review as skipped/manual; the owner must arrange independent review and verify the actual token scope before authorization.
- **#880:** current W18–W21 governance ledger, but no review submissions/current-head approvals are recorded in this capture.

## Historical evidence boundary

The complete 2026-12-21 W3 queue, exact-head check snapshot and review-thread inventory are preserved under `registry/peos/history/*2026-12-21.json`. They are not reused as current evidence; the current queue/check/thread registries are all bound to `main@7a37aa95` and the 26 live PR heads.

## API sources

- [Open backend PR inventory](https://github.com/waelhe/app-java-v3/pulls)
- [Current backend main](https://github.com/waelhe/app-java-v3/commits/main)
- [Merge-queue policy implementation PR #879](https://github.com/waelhe/app-java-v3/pull/879)
- [Adversarial review ledger PR #880](https://github.com/waelhe/app-java-v3/pull/880)

**Assessment:** Exact-head CI, review and thread evidence has been recaptured for all 26 open PRs. The evidence still shows failures, pending checks, insufficient current-head approvals and absent CodeRabbit file declarations. Nothing in this report authorizes a merge.
