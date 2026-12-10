# Consolidated EGM intake batch — 2026-12-10

## Provenance

This draft consolidates the generated data from these existing intake PRs:

| Original PR | Source branch | Preserved Signal count |
|---|---|---:|
| #94 | `automation/knowledge-intake-46856984381-1` | 2 |
| #95 | `automation/knowledge-intake-48583208035-1` | 3 |
| #96 | `automation/knowledge-intake-48583533558-1` | 1 |
| #97 | `automation/knowledge-intake-48583708603-1` | 4 |
| #98 | `automation/knowledge-intake-48584001621-1` | 3 |
| #100 | `automation/knowledge-intake-48604008113-1` | 11 |
| #101 | `automation/knowledge-intake-48604830809-1` | 1 |
| #102 | `automation/knowledge-intake-48605234064-1` | 1 |
| #103 | `automation/knowledge-intake-48605455061-1` | 1 |
| **Total** | | **27** |

All original Signal JSON bodies and their matching generated index fragments were copied byte-for-byte. The consolidated PR now contains 27 `knowledge/inbox/` records and 27 `knowledge/index/` records (54 JSON files), sourced from PRs #94–#98 and the subsequent batches #100–#103.

## Signal IDs

- `sig-70601df0913a741cb4a4daaf`
- `sig-8159a0ff09531ed4b9222337`
- `sig-0caf592b21e64599227b5fbe`
- `sig-563951c28e0a496d07a077c8`
- `sig-6e212b02d8cc48ab0e3bd48c`
- `sig-472ffb3557ad9ea3ffb0c72a`
- `sig-02d3c1e015baeb1b6e54f649`
- `sig-185148724ec4ee9b1f0d222f`
- `sig-373c060c7537d6ed82a44baa`
- `sig-ed56f712cbe28c9cc5a15058`
- `sig-67f5fae05b7393d35315c15b`
- `sig-98da91a29c362d498428f2f1`
- `sig-99343b75d4a48fe8420deb80`
- `sig-3056409e0b154030fd69bf87`
- `sig-3e2ea3bea68537b59ca65f42`
- `sig-40f73115b3c105895b89f91d`
- `sig-43705ffe254db6d58a38a411`
- `sig-49195125a635084c033c2626`
- `sig-4b9b84aac641062dcdc8b106`
- `sig-7f95e01aacd8e8c2d7fbf30f`
- `sig-9ae0ff69bc2dae16cef5b555`
- `sig-cca8d5ef2db3d9373be7d3e4`
- `sig-da1fedb44f0f542355c773ad`
- `sig-e3b6c4b16988b894d41d93a9`
- `sig-201fc1ede1c609458d0afac1`
- `sig-2a4060c30c79d32a3403ace1`
- `sig-c7c4e0a3c8498dc49a0876a6`

## Integrity and lifecycle

Before copying, every source Signal was parsed as JSON and checked for:
- `type = signal`
- `assessment = observed`
- `lifecycle = untriaged`
- `approval = not_required`
- exactly one source with `trust_level = untrusted_source`

Each index fragment was checked for the same ID, type, lifecycle, assessment, approval and corresponding inbox path.

Some source PRs contain separate snapshots of the same GitHub comment ID at different provider update times. The original payload digests and provenance differ. Because a stored summary is a bounded excerpt rather than the complete source payload, this consolidation preserves both snapshots; it does not infer equivalence or discard evidence.

This file is a provenance note only. It does not promote or adjudicate any Signal. All 27 Signals remain untrusted and untriaged. No Finding, Case, Pattern, Rule, Control, Verification, risk acceptance, approval or closure is created.

## Validation sequence

1. The consolidated branch is based on the latest default-branch commit at the time it was created.
2. The final exact-head `pull_request` `validate` run must pass before the source intake PRs (#95–#98 and #100–#103) are closed.
3. The original PRs remain available as source history; their source records are not deleted from their branches.
4. A successful CI run is validation evidence only and does not authorize promotion or merge.
