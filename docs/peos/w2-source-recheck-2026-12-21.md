# W2 source recheck — 2026-12-21

**Status:** Source inventory refreshed against the exact current backend main SHA. The Maven/Modulith graph is unchanged from the 2026-11-15 capture. This is a source/verification refresh, not a domain ownership decision or production-readiness claim.

## 1. Captured repository heads

| Repository | Default branch SHA | Observed state |
|---|---|---|
| `waelhe/app-java-v3` | `866af7f9c55715cc17d97fa887acdab7ebc9c220` | Public backend; exact main commit dated 2026-12-20. |
| `waelhe/marketplace-admin` | `2bbab24e41ca1e7bbaeb8900219bb00d7069cdf5` | Public admin repository; package manifest still declares Dashboard 3.23.39; no open PRs observed. |
| `waelhe/mobile-marketplace` | `3e2357ac3f5ed00cfffc51b2909c60f9f214f1f4` | Private mobile repository; no open PRs observed. |
| `waelhe/Engineering-System` | `51bdb60d9eda4042654a6ae68e851631d0b57a17` | Engineering-System main; the W2 update is proposed on a separate PR branch. |

The upstream EGM dependency remains pinned to v0.1.1, commit `dea7761de06ce5b51c177ebb9bba0469f24af5a4`. Its newer upstream main is not substituted for the lock-file pin.

## 2. Backend module graph comparison

The previous W2 registry was captured from `app-java-v3/main@8b1d2a82bf5c870d88ffc7d5d05e36bb06175c26` on 2026-11-15. The current source was read at `866af7f9c55715cc17d97fa887acdab7ebc9c220` on 2026-12-21.

The comparison covered **87 tracked source references** recorded by the W2 inventory:

- 30 module POM files.
- 30 Spring Modulith module declaration files.
- The root `pom.xml`.
- The W2 application, test, API/SPI, SYSTEM.md, ARCHITECTURE.md and PROJECT_MAP.md source references.

Exactly three tracked files changed:

| File | Previous blob | Current blob | Impact on W2 graph |
|---|---|---|---|
| `pom.xml` | `0d53d259fd440a88e3517c34e7e6703420171439` | `38d08f1c9873392adbe88a3fbd3b1836921b7730` | Re-anchored the reactor and version evidence; module list and mapping remain unchanged. |
| `SYSTEM.md` | `5494939326a6ddaea1fb5f34adc68a89bac1d281` | `d0a605a8e53dce20850dfd408163e7edf29a52ad` | Documentation/source hash refresh only. |
| `PROJECT_MAP.md` | `97d40df6ceb9ced95d397cbac845889843cb5035` | `370528a4be57b0e400a8d4b4b6899a31614953f6` | Documentation/source hash refresh only. |

The other **84 references are unchanged**. This includes every module POM, every logical Modulith declaration and the other tracked interface/test files. Therefore the source comparison supports retaining the existing graph data rather than inventing a new topology.

The W4 critical-risk register remains a separate historical capture from 2026-11-17 at `8b1d2a82...`; it has **not** been relabelled as evidence about the December source. The validator now checks that W4’s captured main SHA matches its own embedded source evidence and that the W4 capture does not post-date the W2 snapshot, rather than incorrectly forcing two different point-in-time snapshots to share one SHA. W4 therefore remains auditable as historical, while W2 can advance independently.

The refreshed graph remains:

| Measure | Current value |
|---|---:|
| Maven reactor artifacts | 30 |
| Logical Spring Modulith modules | 30 |
| Bounded-context modules | 26 |
| Application-support modules | 3 |
| Type-level `@ApplicationModule` declarations | 5 |
| Standalone Edge app outside root Modulith verification | 1 |

Maven artifacts and logical Modulith modules remain a many-to-many mapping: `shared` spans two Maven artifacts, `marketplace-app` contains `app`, `admin` and `config`, and `marketplace-edge` is standalone. The graph and named-interface allow-lists were not changed because their source hashes are unchanged.

**Domain ownership remains `not_adjudicated` for every module.** No responsibility or bounded-context ownership is inferred from artifact/package names. Any ownership changes still require package/code and governing-ADR review.

## 3. Exact-head verification

Backend main at `866af7f9...` has the following successful workflow evidence:

| Workflow | Run | Result |
|---|---:|---|
| CI — Build (JDK 25), sharded tests, module suite, coverage gate and compatibility gates | [#50665838482](https://github.com/waelhe/app-java-v3/actions/runs/50665838482) | Success |
| Full Integration Test, including composed visitor smoke scenario | [#50665838974](https://github.com/waelhe/app-java-v3/actions/runs/50665838974) | Success |
| Container Scan | [#50665838545](https://github.com/waelhe/app-java-v3/actions/runs/50665838545) | Success |
| CodeQL | [#50665838485](https://github.com/waelhe/app-java-v3/actions/runs/50665838485) | Success |
| OpenRewrite Catalog | [#50665838516](https://github.com/waelhe/app-java-v3/actions/runs/50665838516) | Success |

The CI run includes Build (JDK 25), the eight app integration shards, the non-app module suite, coverage enforcement at 0.70, GraphQL schema compatibility, OpenAPI compatibility and the Android GraphQL contract compilation gate. The Integration Test run's composed visitor scenario also succeeded.

Three separate `Probe public production endpoints` check runs on the same backend SHA failed. They are operational HTTP probes, not build/test results. This agrees with the separate 2026-12-20 W8 live capture on PR #77, which reports Railway Offline; neither this W2 record nor green code CI claims production availability.

## 4. Cross-repository inventory corrections

- The EGM foundation PR #1 is **merged** as `f5bdacac8c9a16d8534f5159615a68010e0d9339`.
- The PEOS operating-model PR #2 is **merged** as `b613df03082b1b708d3ed644628690cb1e8350fd`. The old project baseline incorrectly showed it stacked and open.
- The Admin repository main is `2bbab24e41ca1e7bbaeb8900219bb00d7069cdf5`; its package manifest still states `saleor-dashboard@3.23.39`. No open PRs were observed. This does not certify every target PAOS workflow.
- The private mobile repository main is `3e2357ac3f5ed00cfffc51b2909c60f9f214f1f4`; its package and app manifests declare Expo SDK `~57.0.26`, React Native `0.86.3`, TypeScript `~6.0.3` and Expo Router. No Gradle/Kotlin build files were present in the captured tree. It is therefore recorded as Expo/React Native, not Kotlin/Compose. This inventory does not itself decide whether a future native migration is desirable.
- The private mobile repository's ruleset visibility remains plan-limited in the governance registry. No repository protection settings were changed.

## 5. What this refresh does not claim

This update does not adjudicate domain ownership, verify Android/Admin product journeys, complete W3 capability acceptance, or prove production/database recovery. W3 capabilities and journeys remain candidate/historical records until source journeys, contracts and current per-surface evidence are revalidated. Railway operation is recorded separately under W8.

## 6. Updated machine-readable records

- `registry/peos/app-java-v3.modules.json` — root Maven reactor source pin.
- `registry/peos/app-java-v3.module-boundaries.json` — current source SHAs, current exact-head CI evidence and source-comparison disposition.
- `registry/peos/projects.json` — refreshed backend/admin/mobile/system repository heads and corrected PR #1/#2 merge states.
- `tests/test_peos_registry.py` — regression assertions for current W2 source/CI alignment and the measured mobile stack.
