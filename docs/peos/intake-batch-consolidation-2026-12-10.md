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
| **Total** | | **13** |

All original Signal JSON bodies and their matching generated index fragments were copied byte-for-byte. The consolidated PR contains 13 `knowledge/inbox/` records and 13 `knowledge/index/` records.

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

## Integrity and lifecycle

Before copying, every source Signal was parsed as JSON and checked for:
- `type = signal`
- `assessment = observed`
- `lifecycle = untriaged`
- `approval = not_required`
- exactly one source with `trust_level = untrusted_source`

Each index fragment was checked for the same ID, type, lifecycle, assessment, approval and corresponding inbox path.

Some source PRs contain separate snapshots of the same GitHub comment ID at different provider update times. The original payload digests and provenance differ. Because a stored summary is a bounded excerpt rather than the complete source payload, this consolidation preserves both snapshots; it does not infer equivalence or discard evidence.

This file is a provenance note only. It does not promote or adjudicate any Signal. All 13 Signals remain untrusted and untriaged. No Finding, Case, Pattern, Rule, Control, Verification, risk acceptance, approval or closure is created.

## Validation sequence

1. The consolidated branch is based on the latest default-branch commit at the time it was created.
2. The final exact-head `pull_request` `validate` run must pass before the four other original intake PRs (#95–#98) are closed.
3. The original PRs remain available as source history; their source records are not deleted from their branches.
4. A successful CI run is validation evidence only and does not authorize promotion or merge.
