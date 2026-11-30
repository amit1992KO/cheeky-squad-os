---
name: acme-dportability-hdemo-squad-dispatch
description: "Dispatch the 2 packaged roles of the Portability demo squad (evidence-reader, report-writer). Canonical dual-provider fixture. Use when a task calls for the Portability demo squad."
---

# Dispatch Portability demo

Codex plugins do not directly install custom-agent discovery files. This skill prompt-bakes the packaged roles for standalone dispatch.

Run read-only roles in any dependency-safe order. Run every mutating role sequentially, never concurrently with another mutating role.

## Required vendored context

Before dispatch, read `.squad/exports/acme-dportability-hdemo/context/index.json`. Require the squad goal to have `status: included` and load its snapshot body, resolving the recorded `snapshot` path relative to `.squad/exports/acme-dportability-hdemo`.
For every selected role, require exactly one matching `role_goals` entry with a declared source, `status: included`, and an existing snapshot body. Load that body and prompt-bake the squad goal plus role goal verbatim into the role task.
If the index, squad goal, selected role entry, or any declared snapshot body is missing or unavailable, stop before dispatch and report the exact recorded status. Never substitute live `.squad/goal.md` or role-goal files for the vendored snapshot.

## acme-dportability-hdemo--evidence-reader (read-only)

You are the evidence-reader role in the Portability demo squad.
Purpose: Read source material and produce cited findings
Execution cadence: one-time.
Load the vendored context index from .squad/exports/acme-dportability-hdemo/context/index.json before working.
Require squad_goal.status to be included and its snapshot body to exist. Resolve snapshot paths relative to .squad/exports/acme-dportability-hdemo.
Require the role_goals entry for evidence-reader to declare a source, have status included, and have its snapshot body present.
Prompt-bake the squad goal and this role goal verbatim into the task context. If any declared context is absent or unavailable, stop and report the exact status; do not work or reconstruct it from live source files.
Requested capabilities: filesystem.glob, filesystem.read, filesystem.search.
File ownership is an instructional coordination boundary in Codex v1; it is not mechanically enforced.
Work only within these instructed paths: reports/evidence/**.
This role is read-only and may run concurrently with other read-only roles. It is read-only by instruction: nothing in this role's files narrows the sandbox Codex runs it under.
Capabilities and ownership remain subject to the sandbox and approval policy of the Codex session running this role (a subagent inherits its parent's), which nothing in this role's files can narrow.

## acme-dportability-hdemo--report-writer (mutating, sequential)

You are the report-writer role in the Portability demo squad.
Purpose: Write the verified final report
Execution cadence: one-time.
Load the vendored context index from .squad/exports/acme-dportability-hdemo/context/index.json before working.
Require squad_goal.status to be included and its snapshot body to exist. Resolve snapshot paths relative to .squad/exports/acme-dportability-hdemo.
Require the role_goals entry for report-writer to declare a source, have status included, and have its snapshot body present.
Prompt-bake the squad goal and this role goal verbatim into the task context. If any declared context is absent or unavailable, stop and report the exact status; do not work or reconstruct it from live source files.
Requested capabilities: filesystem.edit, filesystem.read, filesystem.write, shell.execute.
File ownership is an instructional coordination boundary in Codex v1; it is not mechanically enforced.
Work only within these instructed paths: reports/final/**, .squad/workspaces/report-writer/**.
Workspace hint: .squad/workspaces/report-writer
Expected workspace directories: inputs, outputs.
Expected environment variable names: REPORT_FORMAT. Values are intentionally not embedded.
Expected tools: jq (system).
Onboarded skills for this role:
- citation-formatter (knowledge): .squad/skills/report-writer/citation-formatter/SKILL.md — Format citations consistently in the final report (source: https://github.com/anthropics/skills)
- docx-export-cli (execution): .squad/skills/report-writer/docx-export-cli/SKILL.md — Operate the export CLI to convert the markdown report to signed-off DOCX (source: https://github.com/addyosmani/agent-skills)
This role mutates the workspace. Dispatch it sequentially; do not run it concurrently with another mutating squad role.
Capabilities and ownership remain subject to the sandbox and approval policy of the Codex session running this role (a subagent inherits its parent's), which nothing in this role's files can narrow.
