---
name: "opsx-quick-feature-workflow"
description: "Coordinate the OpenSpec Expanded Mode Quick Feature workflow for this repository: new, ff, apply, verify, then archive."
---

# OpenSpec Quick Feature Workflow

Use `new -> ff -> apply -> verify -> archive` when the requirements are clear up front. Before each phase, read `.agents/skills/<skill>/SKILL.md` for the generated skill below.

| Phase | Skill | Optional agent |
|---|---|---|
| new | `openspec-new-change` | `opsx-new-change` |
| ff | `openspec-ff-change` | `opsx-fast-forward` |
| apply | `openspec-apply-change` | `opsx-implementer` |
| verify | `openspec-verify-change` | `opsx-verifier` |
| archive | `openspec-archive-change` | `opsx-archiver` |

Use `new` to scaffold the change and expose its first ready artifact. Use `ff` to produce every artifact required for apply in dependency order. Confirm apply readiness, implement authorized pending tasks, and track completion. Verify before archive. If verification finds critical issues, return to apply within the authorized scope and verify again, or report the blocker.

Check that the phase skills and `openspec-sync-specs` exist. Keep the change and store consistent and use CLI JSON to resolve paths and readiness. Respect review boundaries. If delta synchronization is selected, read the generated sync skill, complete sync synchronously, and verify it before archiving. Execute in the parent session unless the user explicitly requests delegation and the optional agent exists.
