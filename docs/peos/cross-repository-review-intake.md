# Cross-repository EGM review-signal intake

**Implementation:** Collector, source-audit and sink-publisher workflows are implemented on their respective change branches.  
**Activation:** Requires two separately scoped GitHub Apps and their owner-managed credentials.  
**Write boundary:** `waelhe/Engineering-System` only.  
**Source repositories:** `waelhe/app-java-v3`, `waelhe/marketplace-admin`, `waelhe/mobile-marketplace`.

## 1. What the collector does

The scheduled/manual workflow reads open PR metadata, submitted reviews, PR review comments and issue-level PR comments from the three registered source repositories. It only selects PRs whose base is the configured default branch.

Each item is converted into a source-linked EGM **Signal** under the source project's knowledge scope. The original body is redacted before storage and is explicitly tagged as untrusted source data. Provider timestamps are retained as provenance; they do not participate in the semantic content digest. Re-delivery after a timestamp-only refresh is therefore idempotent. A new Signal is created only when the final retained, redacted and bounded payload changes.

The collector does not:
- fetch, check out, merge, build, test or execute any source PR branch;
- download or execute source artifacts;
- change, approve, dismiss, close or merge source PRs;
- promote a Signal to a Finding, Pattern, Rule, Control or Verification;
- change repository settings or deploy any application.

After collecting Signals, trusted code from the canonical default branch validates the EGM knowledge store, migration manifest, receipts, PEOS registry and tests. Only generated knowledge/index data is pushed to a fresh branch in Engineering-System and offered as a **Draft** PR. The normal review and merge process remains mandatory.

## 2. Token and repository permissions

Three credentials have deliberately disjoint authority. The workflow token is not used to write branches or create PRs.

### Source token — read-only EGM Review App

Install a dedicated, private GitHub App only on these source repositories:

- `waelhe/app-java-v3`
- `waelhe/marketplace-admin`
- `waelhe/mobile-marketplace`

Grant the App the following **read-only installation permissions** (plus GitHub's mandatory Metadata: read baseline):

- Contents: read.
- Pull requests: read.
- Issues: read.
- Checks: read.
- Commit statuses: read.
- Metadata: read (mandatory baseline).
- No Actions, Administration, Deployments, webhook events or write permissions.

This is the permission union for the three source-side jobs, not the permission set of every token minted at runtime. The workflows narrow each short-lived installation token to the minimum scope required for that job:

| Job | Repositories | Token permissions |
|---|---|---|
| Review-signal collector | The three registered sources | Pull requests: read; Issues: read |
| W3 exact-head evidence capture | `waelhe/app-java-v3` only | Contents: read; Pull requests: read; Checks: read; Commit statuses: read |
| External repository governance audit | The three registered sources | Contents: read; Metadata: read |

The collector reads PR and review/comment APIs only; it does not read source files or execute source code. The W3 collector reads exact-head check, status and review evidence. The governance audit uses GET-only branch/ruleset endpoints. No source token has write permission, and no token is shared across jobs.

The workflows use the official `actions/create-github-app-token` action pinned to the reviewed v3.4.0 commit `f418cff399f7aef4c2f0ad47e25ca7a6abbdd6fc`. Each workflow explicitly sets `owner`, the permitted repository list and the required `permission-*` inputs. The action's post step revokes the installation token when the job completes.

### Sink token — EGM Intake Publisher App

Install a **separate** GitHub App only on `waelhe/Engineering-System`. Grant:

- Contents: read and write — fetch/push generated intake branches and clean up bounded collector-owned stale branches.
- Pull requests: read and write — inspect pending intake PRs and create data-only Draft PRs.
- Issues: read — read issue-level comment data associated with PRs.
- Metadata: read — GitHub's mandatory baseline.

Do not grant this App Actions, Administration, Checks, Commit statuses, Deployments, webhook events or any additional write permission. Do not install it on source repositories. The publisher token is minted for `Engineering-System` only and explicitly narrowed to Contents, Pull requests and Issues as above. Full owner setup is recorded in [the publisher-App activation runbook](intake-publisher-app.md).

### Workflow token — repository-scoped GITHUB_TOKEN

The workflow's `GITHUB_TOKEN` is limited to the canonical sink repository and the job requests only:
- Contents: read — check out the trusted default-branch code.
- Actions: write — read trusted Actions run/workflow metadata and dispatch the trusted validation workflow for the exact intake PR head.

It does **not** push branches, create or edit PRs, or read the source repositories. Those repository operations use the sink publisher token. Neither source nor sink App credentials are passed to validators, tests or child Git processes. The shared subprocess environment removes GitHub and EGM token variables before executing unprivileged child code.

## 3. One-time activation

The owner must complete both App installations; no credential or private key is created by the workflow.

1. Register the read-only EGM Review App using `docs/operations/egm-review-app-manifest.json`. Install it on only the three source repositories above, grant the permission union listed in this document and approve the requested installation permissions.
2. Set repository variable `EGM_REVIEW_APP_CLIENT_ID` and repository secret `EGM_REVIEW_APP_PRIVATE_KEY` in `waelhe/Engineering-System`.
3. Register the separate sink-only EGM Intake Publisher App using `docs/operations/egm-intake-publisher-app-manifest.json`. Install it on **only** `waelhe/Engineering-System`, with Contents: read/write, Pull requests: read/write and Issues: read.
4. Set repository variable `EGM_INTAKE_PUBLISHER_APP_CLIENT_ID` and repository secret `EGM_INTAKE_PUBLISHER_APP_PRIVATE_KEY`.
5. Run **Actions → Trusted Review Signal Collector → Run workflow** to verify the local-source collector, and run **Actions → Cross-Repository Review Signal Intake → Run workflow** to verify cross-repository collection. The workflows report the missing gate and do not query sources or publish when either required App token is unavailable.

The private keys remain only in repository secrets. Never commit them, place them in workflow artifacts or pass them to child processes.

## 4. Schedule and bounds

The cross-repository workflow runs daily at 05:43 UTC and can also be started manually. The checked-in registry caps the scan at 50 recently updated backend PRs and 25 for each client repository, with a seven-day update window. These bounds can be revised only through a reviewed change to the registry.

A source PR targeting another base branch is skipped. The source repository's actual default branch is checked against the registry before collection; branch drift fails closed and requires a reviewed registry update.

## 5. Verification and failure behavior

The implementation has unit and end-to-end tests for:
- registry schema and duplicate-source rejection;
- source/sink credential separation and least-privilege workflow permissions;
- source default-branch drift and PR base-branch filtering;
- read-only source token routing and sink-only publication;
- trusted-run validation dispatch and exact PR-head binding;
- removal of source, publisher and workflow credentials from child-process environments;
- data-only intake, idempotent Signal identity and index freshness.

The PR workflow must additionally pass the canonical EGM validation, PEOS validation, receipt validation, index check, full pytest suite and both integrated runtime-package builds. Because PRs created with the repository `GITHUB_TOKEN` enter GitHub's approval-required workflow state, a user with write access must approve the PR validation run before the required check can complete. A token, API permission, pagination, source repository or validation failure stops publication. Signals remaining only on an isolated runner are not treated as durable; later sweeps re-collect the source objects.

## 6. Official references

- [GitHub App permission selection](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app)
- [GitHub App installation and selected repositories](https://docs.github.com/en/apps/using-github-apps/installing-a-github-app-from-a-third-party)
- [Official create-github-app-token action](https://github.com/actions/create-github-app-token)
- [GitHub Actions GITHUB_TOKEN event behavior](https://docs.github.com/en/actions/concepts/security/github_token)
- [GitHub Actions token least privilege](https://docs.github.com/en/actions/reference/security/secure-use)

**Current state:** implementation and manifests are prepared, but live cross-repository collection/publication remains disabled until the owner completes both App installations and stores the four repository variable/secret values. No token, private key or repository setting is created or changed by this code.
