---
name: "opsx-core-workflow"
description: "Coordinate the OpenSpec core workflow for this repository: propose, apply, then archive."
---

# OpenSpec Core Workflow

Use `propose -> apply -> archive` when one planning step can produce all artifacts required for apply.

1. Read `.agents/skills/openspec-propose/SKILL.md` and follow it to create the change and its planning artifacts. Confirm apply readiness using CLI status and instructions.
2. Read `.agents/skills/openspec-apply-change/SKILL.md`. Implement the authorized pending tasks and update the tracked checklist.
3. Read `.agents/skills/openspec-archive-change/SKILL.md`. Follow its completion and sync checks. When delta synchronization is selected, read `.agents/skills/openspec-sync-specs/SKILL.md`, complete sync synchronously, and verify it before archiving.

Check dependency files before starting. Use CLI JSON for planning paths and readiness, keep the same change and store across phases, and respect the user's review boundaries. Apply and archive follow their generated checks. Execute in the parent session unless the user explicitly requests delegation. If requested and available, the optional agents are `opsx-proposer`, `opsx-implementer`, and `opsx-archiver` for the respective phases.
