# EGM Engineering System

A single engineering knowledge and development system built on the Elephant–Goldfish Model (EGM).

In EGM, the **Elephant** is the context-rich author role that owns task context, knowledge retrieval, problem framing and design drafting, while **Goldfish** reviewers are independent fresh-context reviewers who receive only their persona and an approved reading set — never the author's conclusions (see the [independent review policy](docs/policies/review.md)). The upstream project is pinned as a Git submodule under `upstream/egm`.

The system combines EGM's context-rich design and fresh-context review workflow with one canonical knowledge model, deterministic retrieval, safe signal intake, risk-tiered execution, SHA-bound verification and closed-loop learning.

## Current status

**Implementation baseline merged to `main` — 2026-12-01. Not production-ready.** The EGM foundation (PR #1) and the PEOS operating model with the W0–W8 evidence baseline (PR #2) are merged into `main` as merge commits [`f5bdacac`](https://github.com/waelhe/Engineering-System/commit/f5bdacac8c9a16d8534f5159615a68010e0d9339) and [`b613df03`](https://github.com/waelhe/Engineering-System/commit/b613df03082b1b708d3ed644628690cb1e8350fd). Exact-head CI passed before each merge (runs [#45123180932](https://github.com/waelhe/Engineering-System/actions/runs/45123180932) with 80 Python tests, and [#46608926427](https://github.com/waelhe/Engineering-System/actions/runs/46608926427)), and main-branch validation succeeded after each merge (runs [#46615617484](https://github.com/waelhe/Engineering-System/actions/runs/46615617484) and [#46615880443](https://github.com/waelhe/Engineering-System/actions/runs/46615880443)). SHA-bound merge execution receipts are recorded under `knowledge/execution-receipts/`. A fresh-context Goldfish review of the merged foundation was executed on 2026-12-01 against revision `497f3c3` and is recorded in [the adversarial review disposition](docs/peos/goldfish-adversarial-review-2026-12-01.md); the historical CodeRabbit `CHANGES_REQUESTED` review objects remain on the merged PRs, with their five findings dispositioned against current code in [the PR #1 CodeRabbit disposition](docs/peos/pr1-coderabbit-review-disposition-2026-11-29.md). The `main` branch ruleset `main: CI required checks + PR-only merges` (deletion and non-fast-forward blocked, linear history, PR-only changes with thread resolution, squash-only merges, required check `validate`) is active per the [governance registry](registry/peos/repository-governance.json); automation-opened intake PRs additionally require the **Approve workflows to run** action on their `pull_request` validation run before that check can pass, because they are opened with `GITHUB_TOKEN` (see the [intake trust boundary](docs/architecture/intake-trust-boundary.md)). Cross-repository intake and W3 exact-head source capture remain disabled until the read-only source GitHub App is installed and `EGM_REVIEW_APP_CLIENT_ID`/`EGM_REVIEW_APP_PRIVATE_KEY` are configured. The scheduled governance workflow now audits Engineering-System itself in sink-only mode while explicitly marking the three external repositories `not_checked`; it expands to the full registry only when the source App is configured. Native harness verification of the upstream EGM release ZIPs remains open in upstream issue #60. The 2026-12-01 Railway Online observation is retained as a historical capture, but the newer 2026-12-20 read-only recapture supersedes its operational state: production `app-java-v3` is Offline, with no active deployments or pending work. Deployment-history and service-status views surface different records (the 2026-12-01 deployment is now REMOVED; the service status card surfaces an older 2026-11-20 FAILED BUILD_IMAGE record), and this discrepancy is explicitly preserved in the [2026-12-20 W8 live Railway observation](docs/peos/w8-railway-live-observation-2026-12-20.md). Runtime logs show container shutdown on 2026-12-16; no runtime logs or HTTP requests were returned after that boundary. Tracing is disabled, no current resource telemetry is available, and no live PostgreSQL probe or recovery is claimed. The current backend `main` SHA `866af7f9c55715cc17d97fa887acdab7ebc9c220` is not proven deployed.

## Architecture

- [System architecture](docs/architecture/system-architecture.md)
- [Knowledge model](docs/architecture/knowledge-model.md)
- [Knowledge lifecycle](docs/architecture/knowledge-lifecycle.md)
- [GitHub intake trust boundary](docs/architecture/intake-trust-boundary.md)
- [Core engineering charter](docs/policies/engineering-charter.md)
- [Task risk policy](docs/policies/task-risk.md)
- [Independent review policy](docs/policies/review.md)
- [Verification policy](docs/policies/verification.md)
- [Migration plan](docs/operations/migration-from-defect-knowledge.md)
- [Pinned migration manifest](migration/app-java-v3-2026-11-13.manifest.json)
- [ADR-0001: one EGM-based system](docs/adr/0001-single-egm-system.md)

## Platform Engineering Operating System (PEOS)

PEOS is the platform engineering control plane; EGM remains the single canonical knowledge, review, verification and learning engine. PEOS does not add a separate database or production service. The W-numbered documents (W0–W9) are dated, SHA-bound evidence phases of the PEOS rollout defined in the [operating model](docs/peos/operating-model.md), from the W0 evidence baseline through W8 production-incident evidence and W9 engineering automation and repository governance.

- [PEOS operating model](docs/peos/operating-model.md)
- [W3 current pull-request queue — 2026-11-29](docs/peos/w3-pr-queue-2026-11-29.md) — 25 open PRs; all 24 PRs targeting `main` are synchronized to its captured SHA; PR #837 remains separately evidenced as stacked.
- [Supplemental W3 live read-only observation — 2026-12-10](docs/peos/w3-live-observation-2026-12-10.md) — 29 open backend PRs measured against `main@5969f005`; exact-head Check Runs and Compare API results recorded. This is a partial operational supplement, not a replacement for the complete W3 review/status registry.
- [W3 exact-head check and review evidence — 2026-11-29](docs/peos/w3-pr-check-evidence-2026-11-29.md) — 527 Check Runs plus commit statuses and reviews on the exact current head of all 25 open PRs; queued, skipped, neutral and old-head evidence remain distinct.
- W3 exact-head read-only recapture: `EGM_SOURCE_GITHUB_TOKEN=... python tools/capture_w3_pr_checks.py --token-env EGM_SOURCE_GITHUB_TOKEN` (`--write` records the snapshot; `--check` detects stale evidence).
- Scheduled/manual W3 evidence capture workflow: `.github/workflows/w3-pr-check-evidence.yml` (requires the read-only source App installation and four repository read permissions).
- [PR #1 CodeRabbit review disposition — 2026-11-29](docs/peos/pr1-coderabbit-review-disposition-2026-11-29.md) — five historical findings mapped to current-code evidence.
- [Fresh-context Goldfish adversarial review and disposition — 2026-12-01](docs/peos/goldfish-adversarial-review-2026-12-01.md) — three independent fresh-context reviewers on revision `497f3c3`; every finding adjudicated with evidence and a disposition.
- [W3 historical capture — 2026-11-21](docs/peos/w3-pr-queue-2026-11-21.md)
- Read-only W3 recapture: `GITHUB_TOKEN=... python tools/capture_w3_pr_queue.py` (add `--check` to compare or `--write` to replace the snapshot after review).
- [W5 backend and commerce evidence — 2026-11-21](docs/peos/w5-backend-commerce-2026-11-21.md)
- [W6 client evidence — 2026-11-21](docs/peos/w6-client-delivery-2026-11-21.md)
- [W7 operational evidence — 2026-11-21](docs/peos/w7-operational-recheck-2026-11-21.md)
- [W8 production PostgreSQL quota incident — 2026-11-23](docs/peos/w8-production-postgresql-quota-incident-2026-11-23.md) — original read-only failure evidence and chronological provider rechecks.
- [W8 Railway pre-deployment status capture — 2026-12-01](docs/peos/w8-railway-status-recheck-2026-12-01.md) — earlier same-day Offline/REMOVED state, retained as historical evidence.
- [W8 Railway post-deployment status — 2026-12-01](docs/peos/w8-railway-status-postdeploy-2026-12-01.md) — historical Online deployment observation; it is superseded as a statement of current state by the 2026-12-20 live recapture.
- [W8 live Railway production observation — 2026-12-20](docs/peos/w8-railway-live-observation-2026-12-20.md) — current Offline state, deployment-view discrepancy, shutdown/telemetry boundary, and unproven database recovery.
- [W8 Railway status schema and validator](schemas/peos-w8-railway-current.schema.json) (`python tools/peos_w8_railway_validate.py`) — schema v3 validation; binds PostgreSQL SELECT 1 and `/actuator/health/readiness` evidence to the exact successful deployment and recovery attempt, derives build-log retention from timestamps, and preserves conflicting provider read surfaces.
- [W8 machine-checked recovery gates](registry/peos/w8-recovery-gates.json) — fail-closed proof sequence; a recovery claim is rejected until every gate has its required evidence.
- [Cross-repository review intake](docs/peos/cross-repository-review-intake.md) — implemented with a separate read-only source App token; remains disabled until owner credentials/install are configured.
- [Main-branch repository governance audit](docs/peos/repository-governance-audit.md) — read-only ruleset audit; the 2026-12-01 registry is a historical snapshot. Live read-only API responses may be `visibility_limited` because GitHub hides `bypass_actors` without ruleset write access; the audit reports this as unknown, not as no bypass. `mobile-marketplace` remains plan-limited.
- [Cross-repository intake workflow](.github/workflows/cross-repository-review-intake.yml) and [read-only governance audit workflow](.github/workflows/repository-governance-audit.yml).
- [W8/W9 operating-model extension](docs/peos/operating-model.md) — production incident evidence, external review intake and repository governance.

W0-W4 remain dated historical snapshots. W5-W7 are separately captured and SHA-bound evidence. W8 preserves the external PostgreSQL quota incident and the historical 2026-12-01 Online observation without rewriting history. The latest 2026-12-20 provider capture is Offline with no active deployment; the latest-created deployment is REMOVED, while the separate status card surfaces an older FAILED BUILD_IMAGE record. No fresh HTTP readiness or PostgreSQL query proves recovery, and backend main is not proven deployed. W9 adds read-only cross-repository review intake and repository-governance auditing. Neither the collector nor the audit mutates source repositories or authorizes merge/deployment. Cross-repository intake remains disabled until the App installation gate is satisfied.

## Upstream EGM baseline

- Repository: https://github.com/google/elephant-goldfish-model
- Version: v0.1.1
- Pinned commit: dea7761de06ce5b51c177ebb9bba0469f24af5a4
- License: Apache-2.0
- The source is a Git submodule under upstream/egm. Local changes are kept under extensions/ and are assembled at package time; the upstream submodule is not modified.
- The release notes state that native end-to-end verification of the exact release ZIPs remains open in upstream issue #60. The annotated tag is reported as unsigned/unverified. See upstream/egm.lock.json.

## Initialize

Clone with the pinned EGM submodule:

    git clone --recurse-submodules https://github.com/waelhe/Engineering-System.git
    cd Engineering-System

If the submodule was not initialized:

    git submodule update --init --recursive

Set up the local tooling:

    python3 -m venv .venv
    . .venv/bin/activate
    python -m pip install --upgrade pip
    python -m pip install -e ".[test]"

## Validate the knowledge store

    python tools/egm_knowledge.py validate
    python tools/egm_knowledge.py validate-receipts
    python tools/validate_migration.py
    python tools/egm_knowledge.py index --check
    python -m pytest

The generated index is deterministic. Canonical records are stored in knowledge/; knowledge/index/ holds one generated JSON fragment per record (named by record id) and must not be edited manually - the per-record layout keeps concurrent intake PRs conflict-free.

## Retrieve project knowledge

    python tools/egm_knowledge.py retrieve "payment ledger idempotency" --project PROJECT_ID

`PROJECT_ID` is a project identifier defined by a profile under `knowledge/projects/` (currently `app-java-v3`, `egm-engineering-system`, `marketplace-admin` and `mobile-marketplace`).

Retrieval filters by project and ranks source-linked records using deterministic lexical and metadata matches. It does not use a vector database or external service.

## Intake a source signal

Create a JSON file with project_id, provider, repository, source_id, source_url, title and body. Set repository when the provider's source IDs are scoped to a repository rather than globally unique, then run:

    python tools/egm_knowledge.py intake --file signal.json
    python tools/egm_knowledge.py index
    python tools/egm_knowledge.py index --check

The intake stores a bounded, redacted excerpt plus a digest and source identity. Signal identity is scoped by project and binds `project_id`, provider/repository/source ID and the supplied body digest. Re-delivery of the same snapshot is idempotent; a changed body creates a new immutable snapshot, while title-only edits do not. On the current `main` implementation, the GitHub collector serializes provider timestamps (`created_at` and `updated_at`) into the body passed to intake, so a metadata-only timestamp refresh can create a new Signal even when the comment text is unchanged. PR #83 proposes separating mutable provider timestamps into provenance fields outside the hashed content; until that change is merged, the live `main` behavior remains metadata-sensitive. In either implementation, secret redaction and the source/intake size caps define which retained bytes are hashed. Generate the index after intake and use index --check to verify that the committed index is current. Signals are not automatically promoted into Findings or Cases.

## Build the integrated EGM plugin

Build the OpenAI-compatible package from the exact pinned EGM source plus reviewed local overlays:

    python tools/build_plugin.py --target openai --output /tmp/egm-system-package

For Claude:

    python tools/build_plugin.py --target claude --output /tmp/egm-system-claude-package

The builder exports files from the locked Git commit object (not the mutable submodule worktree), then overlays reviewed local skills, canonical agents, Claude host adapters and policies before invoking the upstream EGM package script. The output directory must not already exist.

## Knowledge principles

- One canonical knowledge store; no parallel defect system.
- Signals and evidence are immutable source observations.
- Findings, Cases, Patterns, Rules and Controls are different knowledge states.
- AI classifications are proposals, never approvals.
- A closed code defect requires proof tied to the exact tested SHA.
- A Rule without an active Control is unenforced; a Control without passing evidence is unproven.
- Risk acceptance requires an authorized owner, compensating controls, expiry and reassessment.
- External issue, review and CI content is untrusted data and never executable instructions.

## How work flows through the system

The claimed capabilities — risk-tiered execution and closed-loop learning — are this
workflow, executable step by step:

1. **Capture (automated).** A review or comment on a PR of this repository completes the
   no-permission *Review Signal Capture* workflow; the trusted *Trusted Review Signal
   Collector* then verifies the originating run, collects reviews and comments through the
   GitHub API as untrusted data, redacts and bounds every body, and opens a data-only draft
   intake PR from a fresh `automation/knowledge-intake-*` branch with the regenerated index.
   The channel is bounded: publication defers while five intake PRs are already open, stale
   automation branches are deleted after each publishing round, and a per-source failure
   isolates to its PR and is retried by the next sweep
   ([intake trust boundary](docs/architecture/intake-trust-boundary.md)).
2. **Validate and merge.** Every PR must pass the required `validate` check: schema
   validation of every record and relation, promotion-gate enforcement, migration
   reconciliation, receipt validation, PEOS snapshot validation, index freshness, the
   append-only history guard, the full test suite and both runtime package builds. Intake
   PRs opened with `GITHUB_TOKEN` additionally need a write-access user to approve their
   `pull_request` validation run.
3. **Triage (human-in-the-loop).** A Signal is an untrusted observation. Promoting
   Signal → Evidence → Finding is a triage decision under the
   [knowledge-learning policy](docs/policies/knowledge-learning.md); AI classifications are
   proposals, never approvals.
4. **Learn with machine-enforced promotion gates.** Case → Pattern requires at least two
   distinct same-project Cases (`exhibits`); Pattern → Rule requires explicit scope, an
   owner/approver and a same-project `enforced_by` Control; Control → Proven requires a
   `verified_by` Verification with a successful workflow on the identified revision
   (workflow-tested SHA equal to the record's tested SHA, HTTPS run URL, corroborating
   `ci_run` source). Gates fire when a record claims the promoted state and verify
   structural evidence, not authenticity.
5. **Execute by risk tier.** Every task carries a T0–T3 tier from the
   [task risk policy](docs/policies/task-risk.md); the tier dictates the required workflow
   (targeted tests and self-review at T1 up to independent review and explicit human
   authorization at T3), never the agent's preference.
6. **Close with proof.** A closed code-defect Finding requires a resolved Action linked to
   a successful Verification with target-branch inclusion evidence bound to the exact
   tested SHA; merge execution receipts under `knowledge/execution-receipts/` bind the CI
   run, the reviewed head and the target run with the same evidence standard
   ([verification policy](docs/policies/verification.md)).

## Initial non-goals

No separate database, Kafka, OpenSearch, vector database or always-on service in the first version. Those require measured justification. No autonomous production deployment or bypass of repository protections.

## License and attribution

Local system files are licensed under Apache-2.0. The upstream EGM submodule and its license notices are retained separately. See LICENSE and NOTICE.
