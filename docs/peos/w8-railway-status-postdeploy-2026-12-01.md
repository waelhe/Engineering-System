# W8 follow-up — Railway post-deployment status — 2026-12-01

**Status:** Railway deployment is Online; end-to-end application and database recovery remain unproven.  
**Evidence class:** Read-only Railway provider observations plus an HTTP probe attempt from the verification runtime.  
**Scope:** Existing Railway production project/environment/service only. No deployment, restart, environment, database, billing, credential or configuration mutation was performed.

## 1. Source scope

| Field | Captured value |
|---|---|
| Provider | Railway |
| Project | `meticulous-consideration` / `c8985750-82a2-42eb-8431-ee0f49352818` |
| Environment | `production` / `c324c1a0-e4db-4a9a-8dc0-30ca1f3935d0` |
| Service | `app-java-v3` / `43b1b64b-9087-45d4-88ca-358a40c5a583` |
| Capture date | 2026-12-01 |
| Deployed branch / SHA | `main` / `5969f00578961be291ef3ad6b7f90fb6aa275bdc` |
| Deployment | `1a9b7d37-ae03-49df-a896-cca7330fe0b0` — `SUCCESS` |

## 2. Historical provider state captured on 2026-12-01

The read-only Railway environment status at the 2026-12-01 capture reported:

- Service state: **Online**.
- Active deployment: **one**, status **SUCCESS**.
- Replica status: **1 running, 0 crashed, 1 total**.
- Critical issues: **0**; warnings: **0**.
- Failed/crashed deployments in the last 24 hours: **0**.
- Pending staged/applying Railway work: **0**.
- Service source: `waelhe/app-java-v3`, branch `main`.
- Railway domain inventory: `app-java-v3-production.up.railway.app`, target port 8080.

This is a material change from the earlier same-day pre-deployment snapshot, which correctly recorded the service as Offline with no active deployment and a latest deployment in REMOVED state. That earlier evidence is retained in `docs/peos/w8-railway-status-recheck-2026-12-01.md` and `registry/peos/operations.w8-railway-predeployment-2026-12-01.json`; it is not overwritten.

**Historical-status boundary:** this section records what Railway reported on 2026-12-01; it is not the current provider state. The 2026-12-20 recapture in `docs/peos/w8-railway-live-observation-2026-12-20.md` supersedes it and reports Offline, no active deployments, and a deployment-view discrepancy.

## 3. Independent HTTP verification boundary

An HTTP probe was attempted from the verification runtime against:

- `/actuator/health`
- `/actuator/health/readiness`
- `/graphql`

The domain appeared in Railway's domain inventory, but DNS resolution failed from the verification runtime. No HTTP response or application readiness status was observed. This does **not** prove that the service is globally unreachable; it means this verification location could not resolve the domain.

The deployment is therefore confirmed at the Railway control-plane level, while application-level HTTP readiness remains unverified.

## 4. Metrics, logs and tracing

No service metric series or runtime log query was captured for this post-deployment snapshot; no CPU, memory, capacity or log interpretation is inferred.

Railway tracing is disabled for the service. The coverage query returned zero spans in its one-hour window. Because tracing is disabled, zero spans are an absence of tracing evidence, not proof that no requests reached the app or that the app is healthy.

## 5. Database evidence boundary

The 2026-12-01 written observation states that no direct PostgreSQL connection or read-only query was performed after this deployment. No machine-readable 2026-12-01 post-deployment JSON capture is retained, so this statement is supported by this historical narrative only and must not be attributed to a preserved JSON snapshot. A future recovery claim must record an observation timestamp and a successful read-only `SELECT 1` result; setting the legacy boolean alone is insufficient. The last confirmed database error remains the historical PostgreSQL SQLSTATE `53000` observed on 2026-11-22:

```text
Your account or project has exceeded the quota. Upgrade your plan to increase limits.
```

This is not a newly reproduced error. Equally, Railway reporting the application Online does not prove that the external PostgreSQL service accepts connections or that Flyway/readiness and application queries succeed.

## 6. Recovery decision

The current evidence proves a successful Railway deployment and an Online service with one running replica and no provider-reported issues. It does **not** prove complete application/database recovery.

The end-to-end recovery gate remains open until all of the following are evidenced on the current deployment:

1. HTTP readiness returns 200 from an independent network location.
2. A live read-only PostgreSQL connection/query succeeds.
3. Flyway and application readiness checks complete successfully.
4. A production smoke test exercises representative read/write paths without exposing sensitive data.
5. The result is recorded against the exact deployed commit SHA.

No billing upgrade, restart, redeploy, variable edit, database migration, credential rotation or replacement database was attempted.

## 7. Machine-readable evidence

This document is the historical 2026-12-01 narrative record. The current machine-readable observation is a separate 2026-12-20 capture in `registry/peos/operations.w8-railway-current.json`, checked by schema v3 at `schemas/peos-w8-railway-current.schema.json` and `tools/peos_w8_railway_validate.py`. It requires PostgreSQL SELECT 1 and `/actuator/health/readiness` evidence to be bound to the exact deployed commit, deployment ID and recovery attempt. No 2026-12-01 post-deployment JSON snapshot is retained in the current W8 registry; the narrative above remains historical evidence and is not substituted for the 2026-12-20 machine capture.
