# Upstream EGM v0.2.0 candidate review — 2026-12-21

**Decision:** Keep the Engineering-System EGM submodule and runtime baseline pinned to **v0.1.1**. Record v0.2.0 as a reviewed candidate, not an adopted dependency. No submodule, runtime package, or lock-file update is included in this change.

## 1. Current adopted baseline

The current `upstream/egm.lock.json` pins:

| Field | Adopted value |
|---|---|
| Release | `v0.1.1` |
| Source commit | `dea7761de06ce5b51c177ebb9bba0469f24af5a4` |
| Annotated tag object | `0c00c16fcae1c0985c2faeaaf4f651ac529f2ddf` |
| Release date | 2026-11-06 |
| OpenAI ZIP SHA-256 | `4fda088376452a2c66f79db6a367a94270255a4e369aa0eb49c05c15261f9098` |
| Claude ZIP SHA-256 | `893945da23df29ffb7e47ee3713fc7dfd790e9d6e52cb22fcecd4be74593f8d6` |

The repository lock sets `automaticUpdates=false` and requires source/changelog review, inspection of skills/agents/resources/harness adapters, offline package tests, supported native probes, and host/model plus child-context isolation evidence before an update.

## 2. New upstream release observed

The upstream repository published [EGM v0.2.0](https://github.com/google/elephant-goldfish-model/releases/tag/v0.2.0) on **2026-12-04**.

| Field | Candidate value |
|---|---|
| Release tag | `v0.2.0` |
| Tag target commit | `95a088f4348798a1e0053d026d27d9b4b81ec613` |
| Annotated tag object | `7b3598eccb689c3e1816cc5fe3da783a0c3b1326` |
| GitHub tag verification | Unsigned / unverified |
| OpenAI runtime ZIP | `egm-openai-0.2.0.zip` |
| OpenAI ZIP SHA-256 | `3801b61f2f0e5ab21ef2b1fe5ca76f4b6ab379113e157fde444d048354f47165` |
| Claude runtime ZIP | `egm-claude-0.2.0.zip` |
| Claude ZIP SHA-256 | `87528d7937b882afc078f70c97ae126c00d8fde5eed86644037d3662a49f072b` |
| in-toto provenance bundle | `egm-v0.2.0.intoto.jsonl` |
| Provenance asset SHA-256 | `ef4845801384665f17891fd58cfc8eb8d2443f99b731740041ae63858dae7c5e` |

The upstream release notes recommend verifying downloaded ZIPs with `sha256sum -c SHA256SUMS` and verifying workflow-built archives with `gh attestation verify` against the upstream release workflow. The asset digests above are release metadata; this review did not download the ZIPs or independently verify their attestations. The tag itself is reported by GitHub as unsigned, and the release notes caution that the source identity supplied to the release preparation script is not independently authenticated by that script.

## 3. Functional delta to review

The official v0.2.0 release notes describe these changes:

- A single OpenAI runtime package for ChatGPT web and desktop, containing nine skills.
- `egm-lite`, for smaller repository-backed engineering tasks with explicit checklist, execution, and review phases.
- `egm-in-chat`, for document-first brainstorming, drafting, and same-context review without a shell or repository.
- The Claude archive and repository-based coding-harness package remain on the eight-skill set, including `egm-lite`; `egm-in-chat` is OpenAI-only.
- A full EGM workflow still requires the relevant host capabilities. Independent Goldfish review requires verified fresh-context subagents; repository work also requires repository access and command execution.

This is a user-visible capability expansion, not a pure patch update. It should be reviewed as a minor feature baseline change under the upstream release policy. Do not copy upstream main into the submodule or treat a newer tag as sufficient adoption evidence.

## 4. What current upstream CI proves — and what it does not

The upstream main source commit `3eeb6e990fce6b160e68811fb7534247c6a26a80` has successful workflow evidence:

| Workflow | Run | Result | Scope |
|---|---:|---|---|
| Tests | [#50580806862](https://github.com/google/elephant-goldfish-model/actions/runs/50580806862) | Success | Current main checkout |
| Scorecard | [#50580806780](https://github.com/google/elephant-goldfish-model/actions/runs/50580806780) | Success | Current main checkout |
| Harness native probes | [#50580806778](https://github.com/google/elephant-goldfish-model/actions/runs/50580806778) | Success | Current main checkout, offline probes |

The harness-probe run completed:
- Cursor native discovery and loader verification (12 unit tests passed).
- Copilot CLI offline child-isolation and tool-restriction probe.
- OpenCode native child-permission probe.

These runs are useful evidence for the current upstream main checkout and its tested native CLIs. They are **not** tests of the exact v0.2.0 tagged ZIPs. They do not prove that the installed files match the published archives, nor do they complete every interactive brainstorm/draft/review workflow, all host isolation checks, or cloud-host verification.

## 5. Exact-artifact release gate remains open

Upstream [issue #60 — Verify exact release bundles across hosts](https://github.com/google/elephant-goldfish-model/issues/60) remains **open** (last observed update: 2026-12-15). It asks for evidence tied to the exact tagged artifacts: tag/source/archive identity, installed-file identity, host/model versions, and separate installation, workflow, and isolation outcomes.

The host-specific evidence is intentionally split across the upstream tracking issues:

| Host / surface | Issue | Current evidence boundary |
|---|---:|---|
| Claude Cowork | [#105](https://github.com/google/elephant-goldfish-model/issues/105) | Partial cloud workflow; reviewer-isolation and attachment/resource evidence remain incomplete. |
| ChatGPT Work | [#106](https://github.com/google/elephant-goldfish-model/issues/106) | Partial UI/artifact verification; full native traces and exhaustive isolation audit remain incomplete. |
| Cursor | [#145](https://github.com/google/elephant-goldfish-model/issues/145) | Current-main native loader discovery probe exists; full workflow and isolation acceptance remains open. |
| OpenCode V1 | [#146](https://github.com/google/elephant-goldfish-model/issues/146) | Native scripted probe exists; full interactive workflow/isolation remains open. |
| OpenCode V2 | [#282](https://github.com/google/elephant-goldfish-model/issues/282) | Separate V2 adapter and host verification remains open. |
| GitHub Copilot CLI | [#147](https://github.com/google/elephant-goldfish-model/issues/147) | Offline native child probe exists; full workflow and isolation acceptance remains open. |
| VS Code Copilot | [#375](https://github.com/google/elephant-goldfish-model/issues/375) | Workspace packaging and live reviewer-isolation verification remain open. |

The upstream `TESTING.md` distinguishes a documented installation, an installed package, completed workflows, parent-turn isolation, and instruction-file exclusion. A pass in one column is not evidence for the others. This review preserves that distinction.

## 6. Adoption checklist

Do not change `upstream/egm.lock.json` until the following are complete for the exact v0.2.0 artifacts:

1. Download both runtime ZIPs and `SHA256SUMS` from the same official release. Verify checksums and verify the release attestations using the official command in the upstream release notes. Record the GitHub tag's unsigned status as a separate provenance limitation.
2. Review the source diff `v0.1.1...v0.2.0`, especially the new skills, agents/personas, resources, plugin manifests, and host adapters.
3. Reconcile the manifest/skill inventory differences between OpenAI (nine skills) and Claude/repository runtime (eight skills).
4. Run offline package tests against the exact release archives, not only a source checkout.
5. For each host claimed as supported, record exact archive checksum, installed-file byte comparison, host/model versions, installation, brainstorm, draft, review, parent-turn isolation, and instruction-file exclusion independently.
6. Carry forward upstream #105/#106/#145/#146/#147/#282/#375 as explicit host limitations where exact-artifact evidence is still incomplete.
7. Update the submodule pointer and lock file only in a separate reviewed change after the evidence and compatibility disposition are approved.

## 7. Engineering-System disposition

**Candidate observed; dependency not adopted.** The current submodule and `upstream/egm.lock.json` remain at v0.1.1. No source submodule, production host, credential, or runtime installation was changed by this review.

This is consistent with the lock's explicit `automaticUpdates=false` policy and avoids turning the existence of a new upstream tag or green main-branch CI into an unverified dependency upgrade.
