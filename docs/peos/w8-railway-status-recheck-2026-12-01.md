# W8 follow-up — Railway production status recheck — 2026-12-01

**Status:** Production service remains unavailable; recovery is not proven.  
**Evidence class:** Read-only Railway provider observations.  
**Scope:** Existing Railway production project/environment/service only. No deployment, restart, environment, database, billing, credential or configuration mutation was performed.

## 1. Source scope

| Field | Captured value |
|---|---|
| Provider | Railway |
| Project | `meticulous-consideration` / `c8985750-82a2-42eb-8431-ee0f49352818` |
| Environment | `production` / `c324c1a0-e4db-4a9a-8dc0-30ca1f3935d0` |
| Service | `app-java-v3` / `43b1b64b-9087-45d4-88ca-358a40c5a583` |
| Capture date | 2026-12-01 |
| Capture method | Read-only environment status, deployment history, 24-hour service metrics and bounded deploy-log query |

## 2. Current provider state

The environment status reports:

- Service state: **Offline**; `hasIssues=true`.
- Active deployments: **none**.
- Replica status: unavailable/null; no replica count is inferred.
- Critical issues: **1**; warnings: **0**.
- Failed/crashed deployments in the last 24 hours: **0**.
- Pending staged/applying Railway work: **0**.

The deployment history still identifies deployment `b76e73fd-5ad7-469d-8aa5-e68f7b09ab3f` as the latest deployment record. Its status is **REMOVED**, created `2026-11-22T07:57:55.608Z`, last updated `2026-11-23T08:07:10.870Z`, from `app-java-v3/main` at `9b5e29afd0a5a344a8ac04a51a51da32fe134d10`.

No newer deployment or active replica was returned. A zero failure count in the recent window does not override the service's Offline state or the REMOVED deployment.

## 3. Metrics and logs interpretation

The 24-hour metrics query returned 289 samples for each requested series. Current, average, minimum and maximum values were all zero for CPU usage, CPU limit, memory usage and memory limit.

These zero-valued results are recorded exactly as returned, but the service is Offline and has no active deployment. They are therefore **not evidence of health, available capacity, database connectivity or recovery**.

The bounded service deploy-log query returned zero entries and reported the selected deployment as REMOVED. This is not a successful runtime smoke test.

## 4. Database evidence boundary

No live PostgreSQL connection probe was performed on 2026-12-01 because the application service is Offline. The last directly confirmed database error remains the earlier PostgreSQL SQLSTATE `53000` message observed on 2026-11-22:

```text
Your account or project has exceeded the quota. Upgrade your plan to increase limits.
```

That is historical direct evidence, not a newly reproduced error. The current Railway read does not expose Neon billing plan, quota counter, current-period usage or reset time.

## 5. Recovery decision

The recovery gate register remains `blocked_external`. The current evidence does not satisfy any of the required recovery proofs:

1. No Neon account-owner decision or current quota evidence.
2. No live database connection acceptance/read-only query.
3. No successful Railway deployment bound to a deployed commit SHA.
4. No Flyway verification or readiness HTTP 200.
5. No production smoke report or post-deployment observation.

No billing upgrade, restart, redeploy, variable edit, database migration, credential rotation or replacement database was attempted. The zero-valued metric sample is not used to close an operational gate.

## 6. Machine-readable evidence

The exact status observation is stored in `registry/peos/operations.w8-railway-current.json`, checked by `schemas/peos-w8-railway-current.schema.json` and `tools/peos_w8_railway_validate.py`. The validator explicitly rejects an Offline/REMOVED service being labelled recovered, historical database evidence being presented as a new probe, and secret-shaped fields.
