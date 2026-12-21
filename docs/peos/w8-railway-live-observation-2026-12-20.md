# W8 live Railway production observation — 2026-12-20

**Status:** Production service is **Offline**; no active deployment or end-to-end recovery is proven.  
**Evidence class:** Read-only Railway control-plane, deployment-history, RailQL telemetry and GitHub source observations.  
**Scope:** Existing Railway production environment for `waelhe/app-java-v3`. No Railway setting, secret, billing plan, database, deployment or application source was changed during this capture.

## 1. Capture identity

| Field | Observation |
|---|---|
| Provider | Railway |
| Project / environment | `meticulous-consideration` / `production` |
| Service | `app-java-v3` |
| Capture date | 2026-12-20 |
| Source repository | `waelhe/app-java-v3`, branch `main` |
| Current source SHA | `866af7f9c55715cc17d97fa887acdab7ebc9c220` |
| Railway domain | `app-java-v3-production.up.railway.app` |

## 2. Live service state

The Railway environment-health read returned:

- Service state: **Offline**.
- Active deployments: **none**.
- Running/crashed replica counts: unavailable; no replica is inferred.
- Pending or staged Railway work: **none**.
- Provider issue counters: zero critical and zero warnings; `hasIssues=false`.

The zero issue counters do not override the explicit Offline state. The service resource still exists and has no staged configuration changes. Its recorded builder is Railpack, build environment V3, runtime V2, with the Railway domain targeting port 8080.

## 3. Deployment evidence and provider-view discrepancy

Two Railway read surfaces return different records as the deployment currently associated with the service. They are preserved separately rather than silently selecting one:

| Read surface | Deployment | Created | Current status | Commit |
|---|---|---|---|---|
| Deployment history, newest-created record | `1a9b7d37-ae03-49df-a896-cca7330fe0b0` | 2026-12-01 20:47 UTC | **REMOVED**, updated 2026-12-16 09:04 UTC | `5969f00578961be291ef3ad6b7f90fb6aa275bdc` |
| Environment/service status card | `b725182f-91d9-4dcc-a811-7922ac6a7eaa` | 2026-11-20 14:02 UTC | **FAILED** | `8ab2c667aef190b58d88cb116d8ce004bf948cf9` |

The failed status-card record reports stage `BUILD_IMAGE` and the generic error: “The Dockerfile failed validation. Please check the build logs for more details.” The diagnosis endpoint returned no further diagnosis.

The bounded build-log query returned no rows. Railway's build-log retention is seven days; the recorded failure is from 2026-11-20 and is outside that window. Therefore the exact Dockerfile validation error cannot be recovered from the current log retention. No Dockerfile change is justified from the generic error alone.

The current GitHub `main` SHA (`866af7f9...`) differs from the deployment-history SHA (`5969f005...`). The current repository head is therefore **not proven deployed**.

## 4. Runtime, HTTP and resource telemetry

The container's last runtime log before the post-shutdown query window was:

- `2026-12-16 09:04:47.889` — `Stopping Container`.

The newest HTTP row before that boundary was `GET /actuator/health/readiness` with status 200 at `2026-12-16 07:30:04.242`. A separate request shortly before it returned **503** for `GET /actuator/health` at `2026-12-16 07:30:01.987`. These are historical edge observations, not a current external smoke test and not proof of database recovery.

For the bounded post-shutdown interval `2026-12-16T09:05:00Z` through `2026-12-20T19:00:00Z`:

- Runtime log rows: **0**.
- HTTP request rows: **0**.
- Memory-usage, CPU-limit and memory-limit samples: **0**.
- CPU-time samples: **212**, all zero.
- Tracing is disabled; the service exported **0 spans** in `2026-12-19T00:00:00Z` through `2026-12-20T19:00:00Z`.

The missing and zero-valued observations after shutdown are not health, capacity or no-traffic proof. They describe the absence of a running service and of telemetry.

## 5. Database evidence

No PostgreSQL connection or read-only `SELECT 1` was attempted during this capture. The last confirmed database error remains the historical SQLSTATE `53000` from 2026-11-22:

```text
Your account or project has exceeded the quota. Upgrade your plan to increase limits.
```

This error is retained as historical evidence only. It has not been re-tested and must not be presented as the current cause without a fresh probe.

## 6. Recovery decision

Recovery remains **unproven**. The gates still open are:

1. Resolve the Railway deployment-view discrepancy and establish the exact intended deployment record.
2. Confirm whether the current backend `main` SHA is approved and deployable on the existing Railway service.
3. Obtain a successful deployment bound to an exact commit SHA.
4. Verify external HTTP readiness and the application health endpoint.
5. Perform a live, read-only PostgreSQL connection/query and verify Flyway/readiness.
6. Run a bounded production smoke test and record results against the deployed SHA.
7. Re-enable tracing only after the service is running and verify application spans are actually arriving.

No automatic redeploy, restart, environment-variable edit, database reset, credential rotation, plan upgrade or replacement database was attempted. The failed deployment's original build logs are outside retention, so a source-level fix or production redeploy must wait for fresh, actionable build evidence and the normal T3 authorization/review gates.

## 7. Machine-readable evidence

The point-in-time record is `registry/peos/operations.w8-railway-current.json`, schema-checked by `schemas/peos-w8-railway-current.schema.json` and validated by `python tools/peos_w8_railway_validate.py`. The 2026-12-01 post-deployment and pre-deployment reports remain unchanged as historical captures.


## 8. W8 schema v3 evidence binding

The W8 schema/validator v3 introduced on 2026-12-21 keeps this capture unchanged but strengthens future recovery claims:

- A PostgreSQL probe carries an explicit scope (`not_attempted`, `pre_deployment_gate`, or `recovery_attempt`). A recovery-attempt probe is bound to the deployment ID, deployed commit SHA, and the same recovery-attempt identifier; its timestamp must not predate deployment creation.
- HTTP outcomes are captured per path. A recovery claim requires an actual 200 from `/actuator/health/readiness`, bound to the same deployment SHA/ID and recovery attempt; a generic page/root 200 is insufficient.
- The backend repository's current-main SHA and deployment-verification current-main SHA are checked for consistency, and both duplicate `current_main_is_deployed` flags must agree with the SHA values.
- Failed-build retention is derived from the failed-build timestamp and the provider's seven-day log-retention window. An empty log query alone is not treated as proof that a failure is outside retention or as an explanation of the failure.
- The service status-card schema permits SUCCESS as well as FAILED; failure-only fields are mandatory only for FAILED observations.

These are validation-contract changes only. They do not perform a database connection, HTTP probe, restart, deployment, credential change, or billing operation.
