---
name: "opsx-exploratory-workflow"
description: "Coordinate the OpenSpec Expanded Mode Exploratory workflow for this repository: explore, new, continue, apply, verify, then archive."
---

# OpenSpec Exploratory Workflow

Use `explore -> new -> continue -> ... -> apply -> verify -> archive` when requirements need investigation or the user wants to review each artifact. Before each phase, read `.agents/skills/<skill>/SKILL.md` for the generated skill below.

| Phase | Skill | Optional agent |
|---|---|---|
| explore | `openspec-explore` | `opsx-explorer` |
| new | `openspec-new-change` | `opsx-new-change` |
| continue | `openspec-continue-change` | `opsx-artifact-author` |
| apply | `openspec-apply-change` | `opsx-implementer` |
| verify | `openspec-verify-change` | `opsx-verifier` |
| archive | `openspec-archive-change` | `opsx-archiver` |

Explore without editing product code. Use `new` to scaffold the change. Author one artifact with `continue`, then stop for review. On the next authorized continuation, re-read status and dependencies. Repeat until every apply-required artifact is complete. Use `ff` only if the user explicitly chooses Quick Feature.

Apply authorized pending tasks, track completion, and verify before archive. If verification finds critical issues, return to apply and verify again within the authorized scope, or report the blocker.

Check that the phase skills and `openspec-sync-specs` exist. Keep the change and store consistent and use CLI JSON to resolve paths and readiness. If delta synchronization is selected, read the generated sync skill, complete sync synchronously, and verify it before archiving. Execute in the parent session unless the user explicitly requests delegation and the optional agent exists.
