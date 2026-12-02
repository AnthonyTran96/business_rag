---
name: "opsx-custom-schema"
description: "Create, fork, and maintain OpenSpec custom schemas under openspec/schemas for this repository."
---

# OpenSpec Custom Schema

Inspect the installed CLI help and existing schemas. For a new schema, prefer `openspec schema init <name> --no-default`. To extend the built-in schema, inspect it first and use `openspec schema fork spec-driven <name>`.

Maintain `openspec/schemas/<name>/schema.yaml` and its `templates/`. Keep the dependency graph, concrete outputs, templates, and apply requirements consistent. After creation or structural edits, run `openspec schema which <name>` and `openspec schema validate <name>` to verify resolution and validity.

Use the project-local schema commands. Check CLI help before assuming store support. Change the default schema in the root config only at the user's explicit request, then verify resolution. Execute in the parent session unless the user explicitly requests delegation and the optional `opsx-schema-author` agent exists.
