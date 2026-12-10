# W3 — Supplemental live read-only PR observation

**Capture date:** 2026-12-10  
**Repository:** `waelhe/app-java-v3`  
**Captured default branch:** `main@5969f00578961be291ef3ad6b7f90fb6aa275bdc`  
**Method:** Read-only GitHub REST API observations of the open-PR inventory, PR metadata, exact-head Check Runs, and Compare API results.  
**Purpose:** A dated operational supplement to the complete W3 snapshots of 2026-11-29. This document does **not** replace the canonical W3 registries.

## Scope and evidence boundary

GitHub returned **29 open PRs**: 28 target `main`, and PR #837 targets the commerce integration branch. The exact-head Check Run collection below was queried using each recorded PR head SHA. Compare results were queried independently against the captured current `main` SHA, except for #837, whose branch relationship is recorded separately.

This is a **partial live recapture**, not a complete W3 snapshot:
- Check Runs are recorded by their exact PR head.
- This pass did not recapture every PR's commit-status history, submitted reviews, review-thread resolution, CodeRabbit processed-file declarations, all changed-file identities, or owner adjudications into the W3 registry schema.
- Therefore this document does not claim that a PR is approved, ready to merge, or safe to merge. A green Check Run or GitHub's `mergeable` metadata is not merge authorization.
- The 2026-11-29 W3 queue and exact-head evidence remain historical snapshots and are retained unchanged.

## Queue-wide findings

| Measure | Live observation |
|---|---:|
| Open PRs | 29 |
| PRs targeting `main` | 28 |
| PRs targeting another branch | 1 (#837) |
| Main-target PRs whose base SHA equals captured main | 6 |
| Main-target PRs whose base SHA is the preceding main commit | 22 |
| Check-run evidence | Exact-head Check Runs queried for all 29 PR heads |
| Complete exact-head review/status recapture | Not performed in this supplement |

The old base SHA used by those 22 branches is `9b5e29afd0a5a344a8ac04a51a51da32fe134d10`. The Compare API result for `9b5e29afd0a5a344a8ac04a51a51da32fe134d10...5969f00578961be291ef3ad6b7f90fb6aa275bdc` is `ahead=1, behind=0`: the old base is an ancestor of the current main, but the PR branches have not yet been refreshed to the current base. No force-push or branch synchronization was performed during this read-only capture.

## Exact-head Check Run summary

The columns below are `S/F/N/K`: completed successful / completed failed / neutral / skipped Check Runs. Queued and in-progress Check Runs are not counted as successes. All entries were read from the Check Runs endpoint for the exact SHA listed on the corresponding PR at capture time.

| PR | Base branch | Current-main-to-head comparison | S/F/N/K | Observation |
|---:|---|---:|---:|---|
| [#864](https://github.com/waelhe/app-java-v3/pull/864) | main (current) | +1 / 0 | 1/8/1/8 | Dependency update; Build & Test, Build, OpenAPI, GraphQL, integration, container scan, CodeQL and CodeRabbit Gate failed. |
| [#863](https://github.com/waelhe/app-java-v3/pull/863) | main (current) | +1 / 1 | 23/1/1/3 | Media presigned-upload size binding; CodeRabbit Gate failed. |
| [#862](https://github.com/waelhe/app-java-v3/pull/862) | main (current) | +2 / 1 | 23/1/0/4 | Booking completion/payment gate; CodeRabbit Gate failed. |
| [#861](https://github.com/waelhe/app-java-v3/pull/861) | main (current) | +6 / 1 | 23/1/0/5 | Resource-exhaustion limits; CodeRabbit Gate failed. |
| [#860](https://github.com/waelhe/app-java-v3/pull/860) | main (current) | +19 / 1 | 23/1/0/4 | Fulfillment/payment capture gate; CodeRabbit Gate failed at review-coverage verification. |
| [#847](https://github.com/waelhe/app-java-v3/pull/847) | main (previous) | +6 / 1 | 22/1/1/2 | CodeRabbit skipped-file coverage change; CodeRabbit Gate failed. |
| [#841](https://github.com/waelhe/app-java-v3/pull/841) | main (previous) | +22 / 1 | 24/1/0/3 | Modulith publication diagnostics; CodeRabbit Gate failed. |
| [#840](https://github.com/waelhe/app-java-v3/pull/840) | main (previous) | +59 / 1 | 20/3/1/4 | Draft HTTPS email transport; Build & Test, app shard 1/8, and CodeRabbit Gate failed. |
| [#837](https://github.com/waelhe/app-java-v3/pull/837) | commerce integration branch | base-to-head +8 / 16 | 20/0/0/4 | Stacked documentation PR; see stack relationship below. |
| [#834](https://github.com/waelhe/app-java-v3/pull/834) | main (previous) | +156 / 1 | 23/1/1/5 | Draft defect-knowledge governance PR; CodeRabbit Gate failed. |
| [#833](https://github.com/waelhe/app-java-v3/pull/833) | main (current) | +223 / 0 | 23/1/0/6 | Account-erasure media purge; CodeRabbit Gate failed. |
| [#832](https://github.com/waelhe/app-java-v3/pull/832) | main (previous) | +36 / 1 | 23/1/1/5 | Delivery-fee/ledger modeling; CodeRabbit Gate failed. |
| [#831](https://github.com/waelhe/app-java-v3/pull/831) | main (previous) | +14 / 1 | 23/1/1/3 | Refund/completion serialization; CodeRabbit Gate failed. |
| [#828](https://github.com/waelhe/app-java-v3/pull/828) | main (previous) | +64 / 1 | 23/1/1/5 | Refund retry transaction ownership; CodeRabbit Gate failed. |
| [#827](https://github.com/waelhe/app-java-v3/pull/827) | main (previous) | +9 / 1 | 23/1/1/3 | PSP absence 503 contract; CodeRabbit Gate failed. |
| [#826](https://github.com/waelhe/app-java-v3/pull/826) | main (previous) | +19 / 1 | 21/1/0/2 | Adversarial follow-up ledger; CodeRabbit Gate failed. |
| [#823](https://github.com/waelhe/app-java-v3/pull/823) | main (previous) | +10 / 1 | 23/1/1/5 | Payment/dispute closure tests; CodeRabbit Gate failed. |
| [#822](https://github.com/waelhe/app-java-v3/pull/822) | main (previous) | +12 / 1 | 23/1/1/3 | Identity mail-origin fail-fast; CodeRabbit Gate failed. |
| [#821](https://github.com/waelhe/app-java-v3/pull/821) | main (previous) | +19 / 1 | 23/1/1/3 | API type-mismatch problem response; CodeRabbit Gate failed. |
| [#820](https://github.com/waelhe/app-java-v3/pull/820) | main (previous) | +7 / 1 | 23/1/1/3 | Payment terminal-state tests; CodeRabbit Gate failed. |
| [#819](https://github.com/waelhe/app-java-v3/pull/819) | main (previous) | +11 / 1 | 23/1/1/3 | GraphQL problem taxonomy; CodeRabbit Gate failed. |
| [#816](https://github.com/waelhe/app-java-v3/pull/816) | main (previous) | +25 / 1 | 21/1/0/2 | Adversarial findings ledger; CodeRabbit Gate failed. |
| [#811](https://github.com/waelhe/app-java-v3/pull/811) | main (previous) | +2 / 1 | 2/9/1/9 | Tracking-only commerce review shard; multiple build, integration, compatibility, security and CodeRabbit failures. |
| [#810](https://github.com/waelhe/app-java-v3/pull/810) | main (previous) | +2 / 1 | 1/10/1/8 | Tracking-only commerce review shard; multiple build, integration, compatibility, OpenRewrite, security and CodeRabbit failures. |
| [#809](https://github.com/waelhe/app-java-v3/pull/809) | main (previous) | +1 / 1 | 0/6/2/3 | Tracking-only commerce review shard; no successful Check Runs in this capture. |
| [#808](https://github.com/waelhe/app-java-v3/pull/808) | main (previous) | +2 / 1 | 1/10/2/7 | Tracking-only commerce review shard; multiple build, integration, compatibility, OpenRewrite, security and CodeRabbit failures. |
| [#807](https://github.com/waelhe/app-java-v3/pull/807) | main (previous) | +2 / 1 | 2/10/1/7 | Tracking-only commerce review shard; multiple build, integration, compatibility, OpenRewrite, security and CodeRabbit failures. |
| [#806](https://github.com/waelhe/app-java-v3/pull/806) | main (previous) | +1 / 1 | 5/9/1/9 | Tracking-only commerce review shard; multiple build, integration, compatibility, OpenRewrite, security and CodeRabbit failures. |
| [#787](https://github.com/waelhe/app-java-v3/pull/787) | main (previous) | +461 / 1 | 26/0/0/4 | Single full-commerce candidate; 571 changed files; review coverage is a separate required proof. |

`current-main-to-head` means the GitHub Compare API pair `5969f00578961be291ef3ad6b7f90fb6aa275bdc...{head_sha}`. The pair for #837 is different because it is stacked. These counts describe Check Runs, not commit statuses or approvals.

## CodeRabbit Gate failure: verified causes

The gate failure is not one uniform condition. Two exact job logs were inspected:

1. [PR #863 CodeRabbit Gate run](https://github.com/waelhe/app-java-v3/actions/runs/46847173423/job/143342318172) ended with no completed CodeRabbit review on the exact PR head. The log states that this repository does not receive automatic reviews because it has fewer than 10 stars; it asks for a manual `@coderabbitai review` invocation and a rerun of the gate.
2. [PR #860 CodeRabbit Gate run](https://github.com/waelhe/app-java-v3/actions/runs/48580049478/job/149270998991) found a `COMMENTED` review on the exact head, but the subsequent review-coverage verifier failed because no CodeRabbit review declared its processed-file list. A generic review state is not enough to satisfy the exact file-coverage manifest.

The logs therefore distinguish a missing review from an incomplete coverage declaration. Do not weaken the gate or reinterpret `COMMENTED`, `neutral`, `skipped`, or a provider rate-limit response as approval. The repository's official gate implementation also treats the oversized #787 candidate separately because CodeRabbit's review limit is 100 files; its shard coverage verifier and exact blob-identity manifest remain required.

## Commerce candidate and stack rules retained

- #787 remains the one full-commerce candidate. Its current head is 461 commits ahead of current main but one commit behind it; the candidate has 571 changed files. The 26 successful Check Runs do not prove complete shard review coverage or release readiness.
- #806–#811 remain permanent `tracking_only_do_not_merge` review shards. Their failed Check Runs are evidence to retain, not a reason to merge a shard.
- #837 remains stacked on `integration/saleor-full-commerce-20261021`. Its base SHA is `a3996d53d877fcf24ff4cfcb22bb068c9e53d321`; the PR #787 candidate head is `a57a5d238f314e036096aeceafc9ce3fdd2e9cbd`. The Compare API result for the stack base against candidate head is `ahead=7, behind=0`. The #837 branch's own base-to-head comparison is `ahead=8, behind=16`, so it must not be treated as a main-target PR or considered independently mergeable.

## Operational next actions

1. Refresh each base/head and compare proof before considering any branch synchronization. Do not force-push; branch synchronization is a separate write operation and needs its own review/CI cycle.
2. For PRs with only CodeRabbit Gate failure, obtain a completed review on the exact current head and the processed-file declaration required by the repository's review-coverage verifier; rerun the gate itself after that evidence exists.
3. For #864 and #840 and the #806–#811 shards, investigate and resolve their additional failing checks; a CodeRabbit review alone is insufficient.
4. Keep #787's six-shard coverage and exact-blob manifest as a release gate. Do not merge #806–#811.
5. Capture commit statuses, PR reviews, and review-thread state through the full W3 capture workflow before updating the canonical W3 registries. Until then, use this supplement only as an operational observation.

## Source endpoints

- [GitHub Pull Requests REST API](https://docs.github.com/en/rest/pulls/pulls)
- [GitHub Check Runs REST API](https://docs.github.com/en/rest/checks/runs)
- [GitHub Compare two commits REST API](https://docs.github.com/en/rest/commits/commits#compare-two-commits)
- [GitHub Actions workflow runs REST API](https://docs.github.com/en/rest/actions/workflow-runs)
- [CodeRabbit seat assignment](https://docs.coderabbit.ai/management/seat-assignment)
