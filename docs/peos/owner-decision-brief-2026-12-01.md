# Owner Decision Brief — 2026-12-01

Status record for the owner-gated items of the 2026-12-01 Goldfish adversarial
review disposition and the governance registry. Each item states the evidence,
the options, the action taken or required, and who must act. This is an
engineering evidence record per `docs/policies/review.md`, not a human approval.

---

## D1. Read-only GitHub App for cross-repository intake and governance audit

**Status: owner action required (one click + two repo settings).**

The governance workflow is active in **sink-only mode**: it audits
Engineering-System with the repository token and explicitly marks the three
external repositories `not_checked`. Only the full external governance audit,
cross-repository review intake, and W3 exact-head capture remain gated until
`EGM_REVIEW_APP_CLIENT_ID` (repository **variable**) and
`EGM_REVIEW_APP_PRIVATE_KEY` (repository **secret**) are configured in this
repository. The same read-only App supports those three source-repository
workflows and therefore needs the union of their read-only installation permissions:

- Contents: read.
- Pull requests: read.
- Issues: read.
- Checks: read.
- Commit statuses: read.
- Metadata: read (GitHub's mandatory baseline).
- No Actions, Administration, Deployments, webhook events, or write permissions.

The workflows narrow each short-lived token at mint time: review intake receives
only Pull requests/Issues read on the three source repositories; W3 receives
Contents/Pull requests/Checks/Commit statuses read on `app-java-v3` only; the
governance audit receives Contents read plus Metadata read on the three registered repositories (branch metadata and ruleset GET APIs respectively).
No token is reused across jobs.

**Prepared for the owner (this session):** a pre-filled, official GitHub App
manifest at `docs/operations/egm-review-app-manifest.json`. Registering via the
manifest flow (`https://github.com/settings/apps/new?manifest=...`, per
[Registering a GitHub App from a
manifest](https://docs.github.com/en/apps/sharing-github-apps/registering-a-github-app-from-a-manifest))
creates the App with the read-only permission union and no events. After
registration the owner must:

1. Install the App on the three source repositories (read-only access).
2. Copy the **Client ID** into Engineering-System repository variable
   `EGM_REVIEW_APP_CLIENT_ID`.
3. Generate a private key and store the `.pem` content in repository secret
   `EGM_REVIEW_APP_PRIVATE_KEY`.

Until then:
- Cross-repository review intake and W3 exact-head capture remain disabled.
- The governance workflow still audits Engineering-System itself with a
  sink-only token and explicitly reports the three external repositories as
  not checked.
No source repository is queried without the source App. The trust boundary in
`docs/architecture/intake-trust-boundary.md` remains intact.

---

## D2. `marketplace-admin` main-branch ruleset — **executed 2026-12-01**

The registry (`registry/peos/repository-governance.json`) expects the same
five-rule policy as Engineering-System, with required check
`Materialize pinned Dashboard, apply overlay, type-check and build`.

**Hazard found and removed first.** The dashboard-build workflow filtered
`pull_request` events by `paths`. A required check that a paths-filtered
workflow skips stays in "Expected — Waiting for status to be reported" and
blocks the PR forever ([Troubleshooting required status
checks](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/collaborating-on-repositories-with-code-quality-features/troubleshooting-required-status-checks)).
With 4,826 files under `src/` and 30 under `.github/` outside the watched
paths, applying the ruleset as-was would have deadlocked ordinary PRs.
Resolution, in order:

1. `waelhe/marketplace-admin#3` (squash-merged `2bbab24e`): removed the
   `pull_request` paths filter so the check is always reported; push builds on
   main keep the filter; the existing concurrency group bounds the cost. The
   full build ran on that PR and passed before merge.
2. Ruleset `main: CI required checks + PR-only merges` (id **28488563**,
   active) created on `refs/heads/main`: deletion, non-fast-forward, linear
   history, PR-only (0 approvals, thread resolution, squash-only) and the
   required check with strict up-to-date policy — the exact shape the audit
   tool verifies, identical to the Engineering-System ruleset that already
   reports `verified`.

**Verification:** `tools/audit_repository_governance.py` re-run at
2026-12-01T15:24:08Z reports `marketplace-admin: verified` (missing rules:
none; missing checks: none).

---

## D3. `mobile-marketplace` — private repository, plan-limited rulesets

**Status: owner decision required (money).**

Live recheck (2026-12-01): `GET /repos/waelhe/mobile-marketplace/rules/...`
returns HTTP 403 — "Upgrade to GitHub Pro or make this repository public to
enable this feature." Per [About
rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets):
rulesets are available in public repositories on GitHub Free, and in public and
**private** repositories on GitHub Pro, Team and Enterprise Cloud.

The registry policy note forbids making the repository public as a workaround.
The two real options:

| Option | Cost | Effect |
|---|---|---|
| **A. GitHub Pro** (per-user, $4/month at time of writing — verify current pricing) | money | Rulesets enforceable on the private repo; the registry's expected policy becomes enforceable and auditable. |
| **B. Stay on the free plan** | none | Rulesets stay unavailable; the audit tool already records the distinct status `plan_limited` (not a policy gap). Compensating control: manual PR review discipline plus the registry's recorded expectation. |

Recommendation: stay on B while the repository is idle (its last recorded
activity is low); upgrade to Pro when active development resumes there. The
audit tool keeps reporting the honest `plan_limited` status either way.

---

## D4. Retention and redaction semantics of source snapshots (Goldfish B5)

**Status: owner decision required (product trade-off).**

Current verified behavior: the complete raw source body is secret-redacted and
capped at 250,000 characters; the serialized snapshot is truncated at
250,000 + a 43-character marker (max 250,043); the digest is computed after
truncation; stored excerpts are bounded at 1,200 characters; deleted source
comments leave no tombstone.

| Option | Gains | Costs |
|---|---|---|
| **A. Keep current bounded redacted snapshots** | Smallest privacy and size footprint; secrets never stored; digest still binds the exact stored bytes. | A source edit that only changes content beyond the truncation boundary or after deletion is invisible to the store. |
| **B. Store full untruncated bodies** | Complete evidence. | Larger store; more untrusted content at rest; the redaction-before-digest property still holds but the excerpt bound is lost. |
| **C. Add deletion tombstones** | Integrity signal when a source comment disappears. | Extra collector state and schema change; no evidence today that deletions have occurred or misled an investigation. |

Recommendation: keep A now (no integrity incident recorded; privacy-preserving
by construction), and record C as the first countermeasure if a
deleted/edited-source discrepancy ever misleads an adjudication. Changing
retention semantics is a product decision the owner must make explicitly.

---

## D5. `app-java-v3` production recovery

Out of this repository's write boundary; tracked under W8. The
2026-12-01 registry snapshot records active ruleset 22305466 and its expected
check contexts; it is historical evidence, not a fresh source-repository
audit. The current read-only auditor treats a hidden `bypass_actors` field as
`visibility_limited`, not `verified`, because the source App is not configured
and the GET response cannot establish that no bypass actors exist. The 2026-12-01 post-deployment observation (Online with one running
replica) is historical only. The latest read-only Railway capture is
2026-12-20: the service is Offline, with no active deployments or pending work;
deployment-history and service-status surfaces disagree (newest-created
deployment REMOVED, separate older status card FAILED at BUILD_IMAGE). The
current backend main SHA is not proven deployed. No fresh external readiness
HTTP 200 or PostgreSQL SELECT 1 has been recorded; SQLSTATE 53000 remains
historical and must not be asserted as the present cause. No production
mutation is claimed or performed from here.

---

## Queued Goldfish findings — status update (2026-12-01, this session)

| Finding | Status |
|---|---|
| B9 percent-encoded branch proofs | **Closed** — Engineering-System #44 (squash `87d5abf`), CodeRabbit completed with no actionable comments. |
| B10 intake-limit doc/code drift | **Closed** — Engineering-System #46 (squash `df3c93c`). CodeRabbit was rate-limited at review time (free tier); docs-only change, self-reviewed, `validate` green. |
| B3 collector fault isolation | **Closed** — per-PR fault isolation in `tools/github_review_intake.py` (recorded `failed_prs`, PR-body "Collection notes", loud all-failed exit); full pytest suite decoupled from collection and kept on the intake PR merge gate. |
| B4 promotion-gate validators | **Closed** — promotion-gate validators in `tools/egm_knowledge.py` + schema scope requirement for approved rules; gates fire only on claimed promotions. |
| B5 retention/tombstones | Owner decision — see D4 above. |
| B6 index-conflict structural fix | **Closed** — per-record index fragments under `knowledge/index/`; concurrent intake PRs with disjoint Signals no longer conflict on a shared index file (PR #71, fresh-context review adjudicated). |
| B7 intake branch cleanup / open-PR cap | **Closed** — open-intake-PR cap (5) with deferral, plus bounded stale-branch cleanup after every publishing round and idle sweep; both reported in the run output (PR #62, fresh-context review adjudicated). |
| A12 workflow-oriented README section | **Closed** — README "How work flows through the system" section added with links to the governing policies. |

---

## D6. Promotion-gate design boundaries recorded from the B4 fresh-context review

The B4 fresh-context design-critic review (2026-12-01, sound-with-findings)
surfaced three design boundaries that are policy decisions, not mechanical
fixes. Each is recorded with the current, defensible default:

| Boundary | Current default | Open alternative |
|---|---|---|
| Gate conditions | Patterns and Rules are gated only at `approval: approved`; Controls claim Proven only at `assessment: verified`. A `proposed` or `in_review` record with `assessment: verified` is not gated. | Also gate patterns/rules at `assessment: verified` (stricter; no data impact today, but a policy extension). |
| "Independent cases" (Case → Pattern) | Operationalized as ≥2 distinct same-project case records; cross-project promotion is inexpressible. | Define independence by distinct sources/fingerprints, or allow cross-project exhibits. |
| Approved Rule → Control link | The gate requires the existence of a same-project `enforced_by` Control, regardless of the Control's own state. | Require the linked Control to at least not be `refuted`/`superseded`, or require it to be approved. |

No action is required to keep the current defaults; any change is an explicit
policy decision recorded here first.
