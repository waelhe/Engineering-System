# Main-branch repository governance audit

**Capture date:** 2026-12-01 (backend main SHA refreshed after PR #850 merge)  
**Capture method:** direct, read-only GitHub REST API GET requests for each repository's `main` branch metadata, active repository rulesets, and exact matching ruleset definitions.  
**Policy registry:** `registry/peos/repository-governance.json`.  
**Write boundary:** this audit does not create, modify, or delete rulesets.

## 1. Current observed state

| Repository | Main SHA | Branch protected | Rulesets API | Active ruleset | Required check |
|---|---|---:|---|---|---|
| `waelhe/app-java-v3` | `5969f00` | true | Readable | #22305466 | Build & Test (JDK 25), Full Integration Test (JDK 25), CodeQL Analyze (Java 25), Container Image Scan (Docker), CodeRabbit, CodeRabbit Gate |
| `waelhe/marketplace-admin` | `2bbab24` | true | Readable | #28488563 | Materialize pinned Dashboard, apply overlay, type-check and build |
| `waelhe/Engineering-System` | `7dcf514` | true | Readable | #28460263 | validate |
| `waelhe/mobile-marketplace` | `3e2357a` | false | HTTP 403 — plan-limited | Not inspectable | Not inspectable |

The three public repositories had active rulesets applying to `refs/heads/main` in this point-in-time capture. The 2026-12-01 observation recorded rules blocking branch deletion and non-fast-forward updates, requiring pull requests and review-thread resolution, and allowing squash merges only. The same historical capture recorded no bypass actors and a required approval count of zero; this is not a fresh automated assertion. The separate EGM independent-review policy remains applicable; the GitHub approval count of zero does not prove a Goldfish or human review occurred.

The backend ruleset requires the six check contexts listed above. Its strict up-to-date policy is currently false. The Admin ruleset requires the single observed dashboard build check with strict up-to-date enforcement. Engineering-System requires `validate` with strict up-to-date enforcement.

## 2. Private mobile repository limitation

A live read of `GET /repos/waelhe/mobile-marketplace/rulesets?includes_parents=true` returned HTTP 403:

```text
Upgrade to GitHub Pro or make this repository public to enable repository rulesets.
```

The branch metadata endpoint is readable and currently reports `protected=false`, but the rulesets API cannot reveal whether any other protection exists. The repository is intentionally private. Do not make it public as a workaround. Keep its status `plan_limited`, not `policy_gap` and not `verified`, until a plan that supports private-repository rulesets is chosen or another independently verifiable protection mechanism is established.

## 3. Desired policy

The registry preserves the established backend policy without inventing a new approval count:

- PR required for every change to `main`.
- No branch deletion or non-fast-forward update.
- Linear history.
- Review conversation resolution required.
- Squash merge only.
- Required CI contexts taken from observed workflow check-run names.
- No bypass actors.
- GitHub required approval count remains zero; EGM's independent review/approval requirements remain a separate proof obligation.

The source rulesets were read-only observations. No source repository settings were changed during this capture.

## 4. Audit implementation and activation boundary

`tools/audit_repository_governance.py` reads branch metadata, the rulesets collection, and every active matching ruleset; it compares the result with the checked-in PEOS expectation. The audit never creates, modifies, or deletes a ruleset.

The scheduled workflow uses two separated token roles:

- `GITHUB_TOKEN` is scoped to the canonical Engineering-System sink.
- The dedicated source GitHub App installation token is used only for the three registered source repositories.

The EGM Review App's installation permission ceiling is read-only: Contents, Pull Requests, Issues, Checks, Commit statuses, and GitHub's mandatory Metadata read baseline. Each workflow narrows its token further.

GitHub's repository-ruleset GET API intentionally omits `bypass_actors` unless the caller has write access to that ruleset. The least-privilege audit App does not have that write access. Therefore, when the field is omitted, the audit emits `visibility_limited` with `unverifiable_fields` and exits non-zero; it must not infer that the ruleset has no bypass actors. Do not grant write access merely to make an audit green. A fresh bypass-actor inspection requires an owner/admin-context read-only GET by an identity that already has permission to see that field; no mutation is required.

- review intake: Pull Requests and Issues read on the three source repositories;
- W3 exact-head capture: Contents, Pull Requests, Checks and Commit statuses read on `app-java-v3` only;
- governance audit: Contents read plus Metadata read on the registered source repositories (branch metadata and ruleset GET APIs respectively).

No source Administration, Actions, Deployments, or write permission is granted.

Until the App is installed and the repository Client ID variable/private-key secret are configured, the governance workflow audits Engineering-System in sink-only mode and explicitly reports external repositories as `not_checked`. Cross-repository intake and W3 exact-head capture remain disabled. No source access is inferred from the presence of the registry alone.

## 5. Official references

- [GitHub rulesets REST API](https://docs.github.com/en/rest/repos/rules) — read rulesets and rule definitions.
- [GitHub Apps: required permissions](https://docs.github.com/en/rest/authentication/permissions-required-for-github-apps) — exact permission requirements by endpoint.
- [GitHub App token action](https://github.com/actions/create-github-app-token) — short-lived, repository-scoped and permission-scoped installation tokens.
- [GitHub rulesets availability](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets) — private-repository plan limits.

**Disposition:** the three public repositories are protected by active, inspectable rulesets. The private mobile repository remains plan-limited and currently reports `protected=false`; the project should keep it private and treat this as an explicit owner/plan decision. The automated source audit remains gated on the dedicated read-only App installation; the sink-only governance check is available independently.
