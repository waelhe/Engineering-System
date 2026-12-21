# W3 live PR queue recapture — 2026-12-21

**Status:** Complete read-only queue and base-ancestry capture for the backend repository. Exact-head CI, commit statuses, reviews, review threads and merge authorization are not part of this snapshot.

## Capture identity

| Field | Value |
|---|---|
| Repository | `waelhe/app-java-v3` |
| Default branch | `main` |
| Captured main SHA | `866af7f9c55715cc17d97fa887acdab7ebc9c220` |
| Open PR count | 31 |
| Capture method | GitHub REST GET of open PR collection, PR base/head metadata and Compare API for each distinct main base SHA |

## Queue summary

| Measure | Count |
|---|---:|
| Open PRs | 31 |
| Target `main` | 31 |
| Base equals current main | 2 |
| Base one commit behind main | 14 |
| Base two commits behind main | 15 |
| Diverged / base ahead | 0 |

Base SHA distribution:

| Base SHA | PR count | Compare result against current main |
|---|---:|---|
| `866af7f9c55715cc17d97fa887acdab7ebc9c220` | 2 | Identical |
| `5969f00578961be291ef3ad6b7f90fb6aa275bdc` | 14 | Main ahead by 1; base is an ancestor |
| `9b5e29afd0a5a344a8ac04a51a51da32fe134d10` | 15 | Main ahead by 2; base is an ancestor |

Every main-targeting PR has a Compare API proof in the machine-readable registry. No branch was synchronized, rebased or force-pushed in this capture.

## Current open PR inventory

| PR | Category | Base relation | Merge policy | Updated (UTC) |
| [#787](https://github.com/waelhe/app-java-v3/pull/787) | full_commerce_release | base behind current main | single_full_commerce_candidate | 2026-12-12T18:33:46Z |
| [#806](https://github.com/waelhe/app-java-v3/pull/806) | commerce_review_shard | base behind current main | tracking_only_do_not_merge | 2026-12-12T17:48:29Z |
| [#807](https://github.com/waelhe/app-java-v3/pull/807) | commerce_review_shard | base behind current main | tracking_only_do_not_merge | 2026-12-12T17:48:36Z |
| [#808](https://github.com/waelhe/app-java-v3/pull/808) | commerce_review_shard | base behind current main | tracking_only_do_not_merge | 2026-12-12T17:48:39Z |
| [#809](https://github.com/waelhe/app-java-v3/pull/809) | commerce_review_shard | base behind current main | tracking_only_do_not_merge | 2026-12-12T17:48:41Z |
| [#810](https://github.com/waelhe/app-java-v3/pull/810) | commerce_review_shard | base behind current main | tracking_only_do_not_merge | 2026-12-12T17:48:43Z |
| [#811](https://github.com/waelhe/app-java-v3/pull/811) | commerce_review_shard | base behind current main | tracking_only_do_not_merge | 2026-12-12T17:48:45Z |
| [#816](https://github.com/waelhe/app-java-v3/pull/816) | adversarial_review_evidence | base behind current main | ordinary_review_required | 2026-11-29T08:07:47Z |
| [#819](https://github.com/waelhe/app-java-v3/pull/819) | graphql_error_contract | base behind current main | ordinary_review_required | 2026-12-12T17:12:48Z |
| [#820](https://github.com/waelhe/app-java-v3/pull/820) | payment_state_machine | base behind current main | ordinary_review_required | 2026-11-29T07:45:40Z |
| [#821](https://github.com/waelhe/app-java-v3/pull/821) | api_error_contract | base behind current main | ordinary_review_required | 2026-12-12T17:12:40Z |
| [#822](https://github.com/waelhe/app-java-v3/pull/822) | identity_configuration | base behind current main | ordinary_review_required | 2026-12-12T17:12:41Z |
| [#823](https://github.com/waelhe/app-java-v3/pull/823) | payment_and_booking_tests | base behind current main | ordinary_review_required | 2026-12-12T17:12:45Z |
| [#826](https://github.com/waelhe/app-java-v3/pull/826) | owner_gate_governance | base behind current main | ordinary_review_required | 2026-12-12T17:12:56Z |
| [#827](https://github.com/waelhe/app-java-v3/pull/827) | payment_provider_contract | base behind current main | ordinary_review_required | 2026-12-01T20:46:22Z |
| [#828](https://github.com/waelhe/app-java-v3/pull/828) | refund_transaction | base behind current main | ordinary_review_required | 2026-12-12T17:12:59Z |
| [#831](https://github.com/waelhe/app-java-v3/pull/831) | ledger_concurrency | base behind current main | ordinary_review_required | 2026-12-12T17:12:04Z |
| [#832](https://github.com/waelhe/app-java-v3/pull/832) | financial_ledger | base behind current main | blocked_owner_decision | 2026-12-12T14:01:28Z |
| [#833](https://github.com/waelhe/app-java-v3/pull/833) | privacy_erasure | base behind current main | ordinary_review_required | 2026-12-12T17:12:43Z |
| [#834](https://github.com/waelhe/app-java-v3/pull/834) | knowledge_governance | base behind current main | ordinary_review_required | 2026-12-01T20:47:32Z |
| [#840](https://github.com/waelhe/app-java-v3/pull/840) | email_transport | base behind current main | draft_blocked_by_failed_workflows | 2026-12-01T21:11:14Z |
| [#841](https://github.com/waelhe/app-java-v3/pull/841) | observability_diagnostics | base behind current main | ordinary_review_required | 2026-12-12T17:12:45Z |
| [#860](https://github.com/waelhe/app-java-v3/pull/860) | fulfillment_payment_gate | base behind current main | ordinary_review_required | 2026-12-12T18:16:48Z |
| [#861](https://github.com/waelhe/app-java-v3/pull/861) | resource_exhaustion_controls | base behind current main | ordinary_review_required | 2026-12-12T17:13:24Z |
| [#862](https://github.com/waelhe/app-java-v3/pull/862) | booking_payment_gate | base behind current main | ordinary_review_required | 2026-12-12T17:11:57Z |
| [#863](https://github.com/waelhe/app-java-v3/pull/863) | media_presigned_upload | base behind current main | ordinary_review_required | 2026-12-12T17:12:33Z |
| [#866](https://github.com/waelhe/app-java-v3/pull/866) | unclassified | base behind current main | not_authorized_pending_adjudication | 2026-12-12T18:16:29Z |
| [#867](https://github.com/waelhe/app-java-v3/pull/867) | security_dependency_update | base behind current main | ordinary_review_required | 2026-12-12T19:36:51Z |
| [#872](https://github.com/waelhe/app-java-v3/pull/872) | ci_dependency_update | base behind current main | ordinary_review_required | 2026-12-18T08:14:55Z |
| [#874](https://github.com/waelhe/app-java-v3/pull/874) | platform_upgrade | base matches current main | not_authorized_pending_adjudication | 2026-12-20T20:11:19Z |
| [#875](https://github.com/waelhe/app-java-v3/pull/875) | review_coverage | base matches current main | ordinary_review_required | 2026-12-21T07:50:12Z |

## Governed commerce branch disposition

- PR #787 remains the single full-commerce release candidate. Its base SHA is `9b5e29af...`, two commits behind current main. It is not merge-authorized by this queue snapshot.
- PRs #806–#811 remain permanent `tracking_only_do_not_merge` review-coverage shards. Do not merge a shard independently.
- PR #837 is no longer open. GitHub reports it merged on 2026-12-12 into `integration/saleor-full-commerce-20261021`; its merge commit `bd606d8f88732ab9f215708c824d56d72679be6b` equals the current PR #787 head SHA. The former stacked-PR relation is retained as a disposition, not as an open queue entry.
- PR #874 is a broad platform/BOM upgrade wave (Boot 4.2.1, Modulith 2.2.0, DGS 12.2.0, Cloud 2026.0.1, Spring AI 2.1.1). Its registry policy remains `not_authorized_pending_adjudication`; no version adoption is inferred.
- PR #875 changes the CodeRabbit skipped-file coverage path. Its appearance as an open PR does not constitute a passed exact-head review or approval.

## Evidence boundaries

This queue capture includes the current title, base/head branch and SHA, draft state, changed-file count, update timestamp, and Compare API proof. It does **not** capture current Check Runs, commit statuses, submitted reviews, review-thread resolution, CodeRabbit processed-file declarations or current merge authorization.

The 2026-11-29 complete W3 queue/check snapshots and the 2026-12-10 supplemental observation remain immutable historical evidence. The 2026-12-21 exact-head capture binds Check Runs, commit statuses and review submissions to all 31 live PR heads. A separate review-thread capture now records resolved/unresolved state across all 31 heads.

## Source links

- [GitHub open pull requests](https://github.com/waelhe/app-java-v3/pulls)
- [Compare old base `5969f005` to captured main](https://github.com/waelhe/app-java-v3/compare/5969f00578961be291ef3ad6b7f90fb6aa275bdc...866af7f9c55715cc17d97fa887acdab7ebc9c220)
- [Compare old base `9b5e29af` to captured main](https://github.com/waelhe/app-java-v3/compare/9b5e29afd0a5a344a8ac04a51a51da32fe134d10...866af7f9c55715cc17d97fa887acdab7ebc9c220)

**Assessment:** Current W3 queue and base ancestry are known for this capture. Merge readiness, review approvals and CI health remain unknown/not revalidated until exact-head evidence is captured; base ancestry alone does not authorize branch synchronization or merge.


## Historical check-snapshot binding

The complete exact-head check snapshot from 2026-11-29 remains unchanged at `registry/peos/app-java-v3.w3-pr-checks.json`. Its source baseline is preserved at `registry/peos/history/app-java-v3.w3-pr-queue-2026-11-29.json`. PEOS validation checks each historical Check Run, commit status and review against that exact historical queue and SHA, while validating the 2026-12-21 queue independently. This prevents a historical review from being represented as a current approval and avoids rejecting a valid archive merely because the open-PR inventory later changed.


## Current exact-head checks and reviews

Captured: `2026-12-21T11:30:06Z` (UTC); PR #875 refreshed on its latest head. Source: `waelhe/app-java-v3/main@866af7f9c55715cc17d97fa887acdab7ebc9c220`.

| Measure | Current capture |
|---|---:|
| Open PRs covered | 31 / 31 |
| Exact-head Check Runs | 1,046 |
| Check Run conclusions: success | 635 |
| Check Run conclusions: failure | 131 |
| Check Run conclusions: skipped | 187 |
| Check Run conclusions: neutral | 22 |
| Check Run conclusions: cancelled | 71 |
| Latest commit status contexts | 31 |
| Submitted review records | 694 |
| Reviews on exact current PR heads | 6 |
| Exact-head approvals | 4 |
| Exact-head changes requested | 0 |
| Exact-head CodeRabbit reviews | 5 |
| CodeRabbit exact-head processed-file declarations | 0 |

The high historical Check Run volume includes repeated runs across earlier PR commits; only the records queried for each currently open PR's exact head are represented in this snapshot. No conclusion was collapsed into a boolean success. The 4 approvals are not sufficient to satisfy review-coverage policy: all 5 current-head CodeRabbit review records lack the required processed-file declaration. PR #787 has 178 exact commit Check Run records and no review submitted on its current head. PRs #862, #863, #866 and #872–#874 have no review submissions in the captured endpoint response.

The 2026-11-29 check snapshot was moved unchanged to `registry/peos/history/app-java-v3.w3-pr-checks-2026-11-29.json`, paired with its archived queue. The current snapshot occupies `registry/peos/app-java-v3.w3-pr-checks.json` and is bound to the 2026-12-21 live queue. PR #875 was refreshed to head `07620cb8f2d4f18d4234604d56620710620b8ff1` after its update; earlier `900ecf9` review/check evidence is historical.


## Current review-thread resolution inventory

Captured: `2026-12-21T11:40:52Z` (UTC), after confirming each PR head/base/draft against the W3 queue. The read-only GraphQL capture covers all 31 currently open PR heads.

| Measure | Current capture |
|---|---:|
| Open PRs covered | 31 / 31 |
| Review threads | 954 |
| Resolved threads | 490 |
| Unresolved threads | 464 |
| Unresolved threads on tracking-only #806–#811 | 452 |
| Unresolved threads on ordinary work PRs | 12 |

The 452 unresolved threads on #806–#811 belong to review shards explicitly classified `tracking_only_do_not_merge`; they must not be merged independently. The three outdated PR #816 threads covering the B4/G7 registration rule and two 2026-11-14 report corrections were verified against the current report, answered and resolved. The three outdated PR #840 event-key findings were verified against current code, answered and resolved. One current PR #840 thread remains for the owner-gated email payload/idempotency decision in issue #857. The remaining unresolved threads are on PR #833 (8), #840 (1) and #861 (3). The other open PRs have no unresolved inline review threads in this capture. PR #787 has no unresolved inline threads, but the exact-head review record still has no current-head approval: resolved conversation threads are not approval evidence.

Thread state is stored separately in `registry/peos/app-java-v3.w3-review-threads.json`, schema-validated and SHA-bound to the matching W3 queue. It does not authorize merge, prove independent review coverage, or replace Check Run/review-submission evidence.
