# Fresh-context Goldfish adversarial review and disposition — 2026-12-01

**Reviewed repository:** `waelhe/Engineering-System`
**Reviewed revision:** `497f3c3e6584f9c3589fd7442551b697813c7ec5` (the `main` head at capture; verified independently by every reviewer via `git rev-parse HEAD` on a clean clone)
**Policy executed:** [Independent review policy](../policies/review.md) — fresh child contexts created by the active harness, each receiving only its persona, target artifact and approved reading set; the parent transcript and the author's conclusions were not supplied to any reviewer.
**Trigger:** the README's standing gap — "A fresh-context Goldfish review of the merged foundation is still not recorded" — plus the repository owner's 2026-12-01 instruction to perform a deep adversarial behavioral review and complete the system's missing parts.

## Independence evidence (per review.md §Independence evidence)

| Reviewer | Persona | Reading set | Fresh context | Completed result | Verified revision |
|---|---|---|---|---|---|
| A | Goldfish comprehension reviewer | `README.md` only | Yes — separate agent context created by the harness, no parent transcript | Yes — 19 numbered findings + verdict | `497f3c3` |
| B | Goldfish design critic | 4 architecture docs, 2 policies, 2 schemas, 3 workflows, 2 tools (bounded) | Yes — separate agent context, no parent transcript | Yes — 10 findings + verdict + verified-claims list | `497f3c3` |
| C | Codebase/readiness reviewer | whole tree at the pinned revision; all documented commands executed | Yes — separate agent context, no parent transcript | Yes — 8 checks, all executed with recorded outcomes | `497f3c3` |

All three reviewers executed their checks against the same clone pinned at `497f3c3` and returned completed results with command-level evidence. Host limit recorded: the harness's fresh-context isolation is at the level of separate agent contexts without access to the parent transcript; it cannot prove isolation from ambient machine state, which is the limit review.md §"Fresh conversation context alone" anticipates. This review is therefore recorded as a Goldfish review under the policy's harness-isolation clause, not as a human review.

## Reviewer verdicts

- Comprehension (A): **pass-with-findings**.
- Design critic (B): **sound-with-findings**.
- Codebase/readiness (C): **ready** — all five documented commands, all 28 README link targets, 13/13 schema spot-checks, 163 collected and passing tests, submodule pin exact, plugin build reproducible, zero control characters in any parent-repo blob, PEOS validators pass.

## Adjudicated findings

Each review item was treated as a Signal until adjudicated, per review.md §Findings adjudication. Classification: valid / incorrect / duplicate / needs_human_decision / not_actionable. Severity is preserved as reported; nothing was downgraded without evidence.

### Reviewer B (design critic)

| # | Finding (severity) | Classification | Adjudication evidence | Disposition |
|---|---|---|---|---|
| B1 | Verification-record proof chain not bound to `ci_run` source or the exact Compare API endpoint on the knowledge-record path (high) | **valid (partial)** | `tools/egm_knowledge.py` `has_successful_verification` accepted any `https://` `proof_url` ending in `/compare/{tested}...{target}` and never bound the primary `workflow` to a `ci_run` source, while the receipt path enforces both via `_valid_github_compare_url` and `target_verification.workflow.source`. `docs/policies/verification.md` requires "The proof stores the GitHub Compare API result" and receipt-grade URL binding. The workflow↔`tested_sha` binding the critic asked for already existed (line: `workflow.get("tested_sha") == tested_sha`); the standalone-`conclusion` claim is covered by the closure gate. Zero standalone verification records exist in the store, so the change is data-compatible. | **Fixed in this PR**: `proof_url` must now pass `_valid_github_compare_url` against the repository named by the binding `commit` source, and a `ci_run` source with the same `run_id` and URL as the primary workflow is required. Regression mutations added to `test_closed_finding_requires_successful_verification_through_resolved_action` (mirror URL, missing ci_run, mismatched run id). |
| B2 | Append-only guard runs only on `pull_request`; direct pushes to `main` bypass it; Signal-ID binding is intake-PR-only (medium) | **valid (partial)** | `knowledge-validation.yml` ran `knowledge_guard.py` only for `pull_request` events; the `push` trigger had no guard step. Signal-ID re-derivation in `validate_all()` remains absent. | **Partially fixed in this PR**: new step `Enforce append-only evidence history on main pushes` runs `knowledge_guard.py --base "HEAD~1"` on `push` to `refs/heads/main`; contract test added in `test_validation_workflow_contract.py`. Direct pushes to `main` are additionally blocked by the now-active `pull_request` rule. Signal-ID re-derivation in `validate_all()` is queued (see Queued findings). |
| B3 | Intake liveness coupled to untrusted content: `api_pages` raises beyond 100 pages; sweep selection can deterministically fail the collector (medium) | **valid** | `tools/github_review_intake.py` raises at >100 pages; the scheduled sweep re-selects recently-updated PRs; collection and validation are one serialized pipeline. | **Closed** — per-PR fault isolation: a source-PR failure is recorded (`failed_prs`), reported in the intake PR body, and retried by the next sweep while the round continues with the remaining PRs; a fully failed round fails loudly (exit 1, nothing published). Validation decoupled: the full pytest suite now runs only on the intake PR before merge (required check + dispatched validation), not inside the collector, whose in-run gates remain the data-shape validators. See the closure update below. |
| B4 | Promotion-gate rules in `knowledge-learning.md` have no validator (medium) | **valid** | `validate_all()` checks relation types, not required presence of `enforced_by`/linked cases. | **Closed** — promotion-gate validators added to `validate_all()` (approved Pattern requires ≥2 distinct same-project `exhibits` Cases; approved Rule requires non-empty scope plus a same-project `enforced_by` Control, scope also schema-enforced; Control assessed verified requires `verified_by` to a successful same-project Verification on an identified revision). Rule→Control field-level minimum (tested mechanism, trigger, failure behavior) recorded as schema-inexpressible. See the closure update below. |
| B5 | Immutable-snapshot fidelity edges: redaction before digest; 1200-char excerpt; deleted comments leave no tombstone (medium) | **needs_human_decision** | Confirmed in code (bounded excerpt; no deletion tombstone). Storing full bodies or tombstones changes the store's privacy and size posture — a product decision for the owner, not a mechanical fix. | **Recorded for owner decision** — do not silently change retention/redaction semantics. |
| B6 | Concurrent intake PRs conflict on `index.json` (low) | **valid** | Single-line `record_count` + full record list in `knowledge/index.json` makes concurrent intake PRs mutually conflicting after the first merge. | **Closed** — the index is now per-record fragments under `knowledge/index/` (one JSON file per record, named by record id; no aggregate manifest by design, since a shared count file would reintroduce the conflict). Concurrent intake PRs adding disjoint Signals touch disjoint files. Intake change contracts require exactly one fragment per added Signal; `index --check` verifies the fragment set byte-for-byte. See the closure update below. |
| B7 | Unbounded automation-branch/PR channel from comment-only actors (low) | **valid (partially mitigated)** | No cap on open intake PRs; no branch cleanup. Mitigated today by `.coderabbit.yaml` ignoring `github-actions[bot]` and the intake-sync title (bot-to-bot loop broken), and by the collector's single-writer concurrency. | **Closed** — the collector now defers publication at the open-intake-PR cap (five) and deletes stale automation branches after each run (open-PR heads and the current branch protected, ten deletions per run, all reported). See the closure update below. |
| B8 | Pending-run coalescing in the single-writer group drops intermediate runs; latency unbounded (low) | **valid** | GitHub concurrency keeps one pending run per group; the daily sweep is the documented recovery path. | **Queued (documentation)** — acceptable by design; the trust boundary doc already documents the sweep. |
| B9 | Policy sentences the schema cannot express; slash-branch `target_branch_proof` URL comparison fails closed (low) | **valid** | `egm_knowledge.py` branch-proof comparison uses the literal branch name against a GitHub path that percent-encodes `/` as `%2F`; receipts targeting slash-named branches cannot validate. | **Queued** — percent-decoding fix + test with a `release/1.0`-style branch. |
| B10 | Doc/code drift: 250,000-char limit vs 250,042 truncation vs 300,000 generic intake; `event_action` records the collector trigger, not the GitHub action (low) | **valid** | Confirmed at `github_review_intake.py` truncation constant and `egm_knowledge.py` generic intake bound. | **Queued** — small doc/code alignment PR. |

### Reviewer A (comprehension)

| # | Finding (severity) | Classification | Disposition |
|---|---|---|---|
| A1 | Elephant/Goldfish model never explained in README (high) | **valid** | **Fixed in this PR** — role definition added at first mention with a link to the review policy. |
| A2 | W0–W9 nomenclature never defined (high) | **valid** | **Fixed in this PR** — one-sentence definition added to the PEOS section, linking the operating model. |
| A3 | Unexpanded acronyms (CI, PR, ADR, SHA, SQLSTATE) (medium) | **valid (partial)** | CI/PR/SHA/ADR are industry-standard for the audience of a governance repository; the W-numbering, model roles, PROJECT_ID and external-project relationship were the load-bearing gaps and are fixed. SQLSTATE 53000 is quoted verbatim as provider evidence. **not_actionable** for the remainder. |
| A4 | Unexplained external entities (Railway, CodeRabbit, app-java-v3, "stacked", "plan-limited") (medium) | **valid (partial)** | The app-java-v3 relationship is now stated in Current status; the rest are linked to their evidence docs in the same section. **partially fixed; remainder not_actionable** (entities are named and linked where they are used). |
| A5 | "four repository read permissions" not enumerated (medium) | **valid** | Enumerating them would duplicate `w3-pr-check-evidence.yml`; the workflow is linked in the same bullet. **not_actionable in README**; recorded here: contents, pull-requests, checks, commit-statuses (read). |
| A6/A7 | "The GitHub collector" connection; upstream issue #60 URL assembly (low) | **valid** | **not fixed (cosmetic)**; the referenced sections name the collector workflow and the upstream repository URL respectively. |
| A8 | No dangling file references (—) | **valid (positive)** | Confirmed independently by reviewer C (28/28). No action. |
| A9 | "Audit disabled" vs. reported audit findings contradiction (medium) | **valid** | **Fixed in this PR** — Current status now states the 2026-11-23 capture predates the disablement decision and that the live ruleset is `verified` against the registry policy. |
| A10 | "Not production-ready" vs. production narrative with no stated subject (medium) | **valid** | **Fixed in this PR** — Current status now states `app-java-v3` is an external tracked repository, not a service this repository runs. |
| A11 | 24 vs. 25 PR coverage wording (low) | **valid** | Reconcilable via the stacked-PR note in the same line; **not_actionable** beyond the W-numbering fix. |
| A12 | Claimed capabilities (risk-tiered execution, closed-loop learning) without a documented workflow step (low) | **valid** | The policies and skills under `docs/policies/` and `extensions/skills/` define them; README §Knowledge principles links the concepts. | **Closed** — README gained a "How work flows through the system" section tracing capture → validate/merge → triage → promotion-gated learning → risk-tiered execution → proof-bound closure, with links to the governing documents; the stale governance-audit status line was corrected (marketplace-admin verified). |
| A13/A14 | Falsifiable vs. vague status claims (—) | **valid (mixed)** | The Goldfish-review claim is now falsifiable (this document, revision-bound); "requested at merge time" retained as historical record with its disposition doc linked. |
| A15 | `PROJECT_ID` never defined (medium) | **valid** | **Fixed in this PR** — defined with the current project identifiers. |
| A16 | Intake round-trip underspecified (medium) | **valid (partial)** | Provider values, storage location and inspection path are defined in `docs/architecture/knowledge-lifecycle.md` and the intake trust boundary; README links both. **not_actionable further in README.** |
| A17 | Build step is a dead end (medium) | **valid** | The built packages are the runtime artifacts consumed by OpenAI-compatible and Claude hosts; `extensions/resources/system-guide.md` documents usage. **not_actionable in this PR.** |
| A18 | Token-gated commands lack prerequisite documentation (low) | **valid** | Scopes are documented in `docs/peos/repository-governance-audit.md` and the W3 docs where the commands are introduced. **not_actionable in this PR.** |
| A19 | No hidden control bytes; valid UTF-8 (—) | **valid (positive)** | Independently confirmed by reviewer C across all 300 parent-repo blobs. No action. |

### Reviewer C (codebase/readiness)

All eight checks passed at `497f3c3` (commands, link contract, policy path references, schema↔data, test collection, submodule pin + plugin build, hidden-byte sweep, PEOS validators). C's three informational notes:

| # | Note | Classification | Disposition |
|---|---|---|---|
| C1 | "80 Python tests" refers to the historical PR #1 run; current suite is 163 | **valid (informational)** | Historical figure is correctly scoped to run #45123180932 in Current status. No action. |
| C2 | `schemas/task.schema.json` has no on-repo data instances (test-enforced runtime contract) | **valid (informational)** | By design. No action. |
| C3 | Submodule binary assets contain control bytes (PNG/WOFF2 headers) | **valid (informational)** | Expected binary content, not hidden text channels. No action. |

## Behavioral observations outside the reviewers' scope (owner-directed checks)

1. **Automation `pull_request` validation runs fail with zero jobs (29/29).** Verified expected GitHub behavior, not a defect: the collector opens intake PRs with `GITHUB_TOKEN`, so their `pull_request`-triggered workflow runs enter GitHub's approval-required state ("Approve workflows to run"); unapproved runs complete as failures with no jobs. Documented in `docs/architecture/intake-trust-boundary.md` §"Two distinct validation results". **Operational consequence of the new required check:** an intake PR can no longer be merged until a write-access user approves its `pull_request` validation run (the dispatched trusted run is bound to the default-branch ref and does not satisfy the PR's required check, by design). This is recorded in the README.
2. **A previously merged intake PR (#28) landed with a stale knowledge index** — push-event validation failed at `index --check` on merge commit `dac7df7778` (run [46621824340](https://github.com/waelhe/Engineering-System/actions/runs/46621824340)); later intake merges repaired it. Root cause: merges were possible while `validate` was not a required check. **Closed by this PR's ruleset activation** (required check `validate` + PR-only + linear history + squash-only) and by the push-event append-only guard.
3. **Governance audit state, live-verified 2026-12-01:** `app-java-v3` verified; `Engineering-System` **verified** after the ruleset was updated this session from `deletion`+`non_fast_forward` only (all-branch scope) to the registry's recorded policy scoped to `refs/heads/main`; `marketplace-admin` policy gap (ruleset absent — owner action, out of this repository's scope); `mobile-marketplace` plan-limited (private-repository rulesets require a GitHub plan — owner decision, do not make the repository public to work around it).

## Fixed in this PR

1. Verification-record proof chain: exact Compare API URL binding + primary-workflow `ci_run` source binding + regression mutations (`tools/egm_knowledge.py`, `tests/test_knowledge_cli.py`).
2. Append-only guard on `push` to `main` (`.github/workflows/knowledge-validation.yml`, `tests/test_validation_workflow_contract.py`).
3. README: EGM role definition, W0–W9 definition, `PROJECT_ID` definition, external-project relationship, audit-state reconciliation, Goldfish-review recording, ruleset status.
4. This disposition document.

## Queued findings (recorded, not silently dropped)

Per the charter, related defects outside this PR's boundary are recorded and reported: B3 (collector fault isolation), B4 (promotion-gate validators), B5 (retention/tombstones — owner decision), B6 (index-conflict structural fix), B7 (intake branch cleanup/cap), B9 (percent-encoded branch proofs), B10 (intake limit doc/code alignment), A12 (workflow-oriented README section).

Closure update 2026-12-01 (later session): B9 closed by PR #44 (squash `87d5abf`) and B10 closed by PR #46 (squash `df3c93c`); the D2 owner-gated ruleset for `marketplace-admin` was executed with the paths-filter hazard removed first. Current status of every item: `docs/peos/owner-decision-brief-2026-12-01.md`.

Closure update 2026-12-01 (B6 session): B6 closed — `tools/egm_knowledge.py write_index` now renders
one JSON fragment per record under `knowledge/index/` (replacing the single `knowledge/index.json`),
with no aggregate manifest by design; `index --check` verifies the fragment set exactly.
`tools/validate_intake_pr.py` accepts exactly one added fragment per added Signal and nothing else;
the collector stages the `knowledge/index` directory. A fresh-context design-critic review (per this policy's harness-isolation clause) returned
**sound-with-findings**, empirically verifying with real Git that disjoint-signal intake PRs
merge without index conflicts and that the deferred-rebuild prune restages correctly. Its
adjudication: index --check regained the check-mode symlink hygiene of the single-file era
and now fails closed on any unexpected entry under knowledge/index/ (JSON or not, so junk
cannot pass silently); the unused index_fragment_path helper was removed; negative-path
tests (missing, extra, stale, tampered, non-JSON entries) and a real-Git prune-and-restage
pin test were added. The reviewer's needs-human-decision item - close or recreate any intake
PR still carrying the pre-migration single-file index format - is handled at merge time by
the operator.

Closure update 2026-12-01 (B7 session): B7 closed — `tools/github_review_intake.py` gained
`open_intake_pulls` (cap check in `publish_batch`: no new PR or branch once five automation
intake PRs are open, deferral reason `open_intake_pr_cap_reached`) and
`cleanup_intake_branches` (after every run: deletes remote `automation/knowledge-intake-*`
branches that are not any open PR's head and not the current run's branch, bounded at ten
per run, failures recorded); the run output reports `branch_cleanup`. At closure time 52
stale automation branches existed on the remote; the first collector run after merge starts
removing them in bounded batches. A fresh-context design-critic review (per this policy's
harness-isolation clause) returned **sound-with-findings** (it also live-verified the
matching-refs endpoint semantics and the 52-stale-branch count against the real repository).
Adjudicated and applied: a cleanup IntakeError after a successful round no longer aborts
the run — the failure is recorded under `branch_cleanup` and the round's report stands;
the reported-field semantics are documented in the function docstring; the trust-boundary
doc records the cap-deferral × sweep-window residual risk and that namespace ownership is
a convention, not a technical guard (a prefix-restricting ruleset is an owner option); pin
tests added for the cleanup-failure path and for failed_prs surviving cap deferral. The
reviewer's informational findings (matching-refs pagination fail-closed, deletion refspec
exactness, single-writer concurrency posture) required no change.

Closure update 2026-12-01 (B3 session): a fresh-context design-critic review of the B3
change (per this policy's harness-isolation clause) returned **sound-with-findings**. Its
adjudication: the Collection-notes wording no longer claims failed PRs are absent (partial
collection before a failure is possible and now stated); note text is secret-redacted and
flattened to a single line so no embedded newline can inject markdown; the trust-boundary
doc now states that the PR-body note appears only when an intake PR is created (duplicates-only
and deferred rounds carry the failure report in the run output only) and records the
residual risk that a deterministically failing source PR (over the 100-page pagination
limit) stays invisible behind green rounds with no escalation mechanism — an owner decision;
the deliberate sweep-vs-explicit-mode asymmetry of the base-repository check is documented
in code; tests added for KnowledgeError isolation, OSError non-isolation, note redaction
and flattening, and failed_prs reporting on duplicates-only rounds. The ruleset's required
`validate` check (strict) was live-verified, confirming the decoupled pytest still gates
merges.

Closure update 2026-12-01 (B4 session): B4 closed — promotion-gate validators added to
`tools/egm_knowledge.py validate_all()` with the `knowledge-record.schema.json` rule+approved
branch extended to require a non-empty `scope`; regression tests added in
`tests/test_knowledge_cli.py` (approved Pattern / approved Rule / verified Control gates,
including cross-project counterexamples). Gates fire only when a record claims the promoted
state, so the migrated store (all patterns/rules/controls still proposed) stays valid.
A fresh-context design-critic review of the change (per this policy's harness-isolation
clause) returned **sound-with-findings**; its adjudication: the Control→Proven gate was
strengthened to require `workflow.tested_sha == tested_sha` plus a corroborating `ci_run`
source (matching the action-closure gate's provenance standard), gate errors now carry the
`#record_id` suffix on JSONL batches, the case-id hashability guard was added, the
structural-not-authenticity limitation was recorded in the policy, and mutation tests for
the cross-project verification, HTTP-URL, tested-SHA-mismatch, distinctness and
unpromoted-record cases were added. Open design boundaries recorded for the owner in the
decision brief (D6): gate-condition escapes (patterns/rules gated only at
`approval=approved`; controls only at `assessment=verified`), "independent cases"
operationalized as distinct same-project case records, and an approved Rule may link an
unverified Control.

## Owner-gated items (not bypassed)

- Cross-repository review intake and the scheduled governance audit remain disabled until the read-only source GitHub App is installed and `EGM_REVIEW_APP_CLIENT_ID`/`EGM_REVIEW_APP_PRIVATE_KEY` are configured.
- `marketplace-admin` ruleset creation and the `mobile-marketplace` plan decision remain with the repository owner.
- Upstream EGM release-ZIP native verification remains open in upstream issue #60.
- Production `app-java-v3` recovery (Railway Offline, PostgreSQL quota incident) is tracked under W8 and is out of this repository's write boundary.

## Merge boundary

This document is an engineering evidence record per `docs/policies/review.md` and `docs/policies/verification.md`. It is not a human approval, a bypass of any required check, or an authorization for production mutation. AI classifications recorded here remain proposals under the charter until corroborated by the evidence cited with each one.
