# EGM Intake Publisher — sink-only GitHub App

**Purpose:** Publish generated EGM Signal data as a branch and a draft pull request in the canonical `waelhe/Engineering-System` repository. This App is separate from the read-only EGM Review App.

## Trust boundary

Three independent credentials have distinct authority:

| Credential | Scope | Permitted use |
|---|---|---|
| `EGM_SOURCE_GITHUB_TOKEN` | Read-only EGM Review App, installed only on the registered source repositories | Read PR reviews and issue/PR comments from source repositories |
| `EGM_SINK_GITHUB_TOKEN` | EGM Intake Publisher App, installed only on `waelhe/Engineering-System` | Fetch/push generated intake branches, inspect pending intake PR files, create draft intake PRs, and clean up stale collector-owned branches |
| `GITHUB_TOKEN` | Current workflow job in `Engineering-System`; `actions: write` and `contents: read` only | Read trusted workflow-run metadata, check out the trusted default branch, and dispatch the trusted validation workflow |

The Publisher App receives only these installation permissions:

- **Contents: read and write** — Git branch fetch/push and bounded cleanup of collector-owned refs.
- **Pull requests: read and write** — inspect pending intake PR metadata/files and create draft PRs.
- **Issues: read** — read issue-level comments associated with PRs.
- **Metadata: read** — GitHub's mandatory repository permission baseline.

Do **not** grant this App Actions, Workflows, Administration, Checks, Commit statuses, Deployments, webhook events, or any other write permission. Do not install it on `app-java-v3`, `marketplace-admin`, `mobile-marketplace`, or any repository other than `Engineering-System`.

The App token is minted per job with `actions/create-github-app-token`, restricted to the single sink repository, and narrowed to the three permissions above. It is short-lived. The action's official implementation is pinned in the workflows. The workflow's own `GITHUB_TOKEN` is not used for Git pushes or PR creation; it is retained only for the Actions endpoints that require it.

## One-time owner activation

1. Register a **private GitHub App** using the checked-in manifest `docs/operations/egm-intake-publisher-app-manifest.json`. Start from GitHub's official manifest flow: <https://github.com/settings/apps/new?manifest=...>.
2. In the App permissions, set exactly Contents: **Read and write**, Pull requests: **Read and write**, Issues: **Read**. Keep Webhook active disabled and subscribe to no events.
3. Install the App on **only** `waelhe/Engineering-System`.
4. Add repository variable `EGM_INTAKE_PUBLISHER_APP_CLIENT_ID` with the App's Client ID.
5. Generate a private key and store its PEM contents in repository secret `EGM_INTAKE_PUBLISHER_APP_PRIVATE_KEY`.
6. Run **Actions → Trusted Review Signal Collector → Run workflow**, then **Actions → Cross-Repository Review Signal Intake → Run workflow** when the separate read-only source App has also been installed and configured.

The private key belongs only in the repository secret. Never commit it, put it in a workflow artifact, or pass it to a child process.

## Fail-closed behavior and validation

- If the Publisher App is not configured, the collectors do not read source reviews, create branches, or open PRs; they report the exact missing configuration.
- The cross-repository collector does not read any source repository until both source-read and sink-publisher tokens are available.
- Source review bodies remain untrusted data. The collector checks out only the trusted default branch, never checks out or executes a source PR or pending intake PR branch, redacts content before applying size limits, and publishes only generated `knowledge/inbox/` and `knowledge/index/` data.
- Every batch remains a **Draft** PR. No Signal is automatically promoted to Finding, Pattern, Rule, Control, or closure.
- The trusted default-branch validation workflow is dispatched with the workflow token and validates the exact head SHA reported by the newly created PR. The PR's ordinary required checks and the human review/merge process remain in force.
- The App cannot modify repository rulesets, workflow files, repository secrets, or Actions configuration.

## Official references

- GitHub App permissions: <https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app>
- GitHub App installation token action: <https://github.com/actions/create-github-app-token>
- Official action token permission/repository narrowing inputs: <https://github.com/actions/create-github-app-token#inputs>
- GitHub Actions `GITHUB_TOKEN` event behavior: <https://docs.github.com/en/actions/concepts/security/github_token>

**Activation status:** Prepared in code and manifest. Live publication remains disabled until the owner registers/installs the Publisher App and adds the Client ID and private-key secret.
