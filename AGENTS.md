## Project context at the start of each session

Before planning or making changes in a new session, open and read these files from the repository root, in order:

1. [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) for current progress, verification results, and pending work.
2. [`docs/PLAN.md`](docs/PLAN.md) for the implementation sequence and acceptance criteria.
3. [`docs/business-rag-architecture-v6.md`](docs/business-rag-architecture-v6.md) for the system design.

Update `docs/PROJECT_STATUS.md` after any material change to project progress, verified results, decisions, or blockers. Record what actually changed, what was verified, and the next pending step.

<!-- codex-project-bootstrap:begin -->
## Codex OpenSpec Workflow Rules

This repository uses generated OpenSpec skills under `.agents/skills/openspec-*` and project workflow skills under `.agents/skills/opsx-*`. Invoke skills such as `$openspec-propose` or select them in the Skills UI. Codex uses skills for every delivery setting. Use `.agents/skills/` as the canonical project skill directory.

- Use `$opsx-core-workflow` for `propose -> apply -> archive` when one planning step can reach apply-ready status.
- Use `$opsx-quick-feature-workflow` for Expanded Quick Feature `new -> ff -> apply -> verify -> archive` when requirements are clear. Resolve critical findings and verify again before archive.
- Use `$opsx-exploratory-workflow` for Expanded Exploratory `explore -> new -> continue -> ... -> apply -> verify -> archive`. Keep exploration read-only for product code. Run `continue` once per artifact, then stop for review. Use `ff` only if the user explicitly chooses Quick Feature.
- Use `$opsx-custom-schema` to create, fork, or maintain a project schema.

Read the generated skill for each phase. Keep the selected change and store consistent, preserve `--store <id>` on supported commands, and use CLI-resolved planning paths. Complete and verify any selected spec synchronization before archiving.

Execute workflows in the parent session unless the user explicitly requests delegation or workflow agents. Project agents under `.codex/agents/` are optional.

Inspect the active profile and generated inventory before refreshing OpenSpec. Global preference changes require explicit authorization. After `openspec update`, check workflow dependencies and preserve custom `opsx-*` skills.
<!-- codex-project-bootstrap:end -->
