# Hermes Agent provider guide

The Hermes adapter compiles active canonical roles into namespaced skills that
[Hermes Agent](https://github.com/NousResearch/hermes-agent) discovers on its own. It
writes only standalone, squad-namespaced files, never edits `config.yaml`, and never
installs or enables anything. The format facts below, with a source for each, are in
[the format research](../research/2026-11-hermes-openclaw-formats.md). No export has yet
been loaded by a real Hermes runtime.

## Destinations

| Destination | Supported | Where it writes | Why |
| --- | --- | --- | --- |
| `project` | Yes | `<repository>/.hermes/skills/` | Hermes reads a trusted repository's `.hermes/skills/` |
| `user` | Yes, with `--confirm-global-write` | `~/.hermes/skills/` | The skill directory of the default profile |
| `plugin` | No | — | A Hermes package is a Python plugin enabled in `config.yaml`; a skills-only squad has no package to target |
| `session` | Engine only | — | As for Codex, a session export is the engine's prompt; the adapter compiles nothing |

An unsupported destination fails with the registry's error, for example
`the hermes adapter cannot compile plugin exports`. Named profiles and a non-default
`HERMES_HOME` are not targeted.

## What an export writes

```text
.hermes/skills/
├── <namespace>-seat-<role>/SKILL.md          one per active role
└── <namespace>-squad-lead/
    ├── SKILL.md                              dispatches every role
    └── references/ACTIVATION.md              the manual steps below
.squad/exports/<namespace>/                   (user: ~/.squad/squads/<namespace>/)
    manifest, roster, context snapshot, role map, receipt
```

Hermes reads a project's `.agents/skills/`, where Codex writes `<namespace>-role-*`
skills, in the same tier as `.hermes/skills/`, and refuses two different skills with one
name. Hermes skills therefore use their own `-seat-` and `-squad-lead` markers, so a squad
exported to both providers never produces two skills with one name. Whether Hermes then
loads them has not been checked against a running Hermes.

## Activation

The exporter runs none of these commands.

1. Project only: from the repository root, trust it once. Hermes records the root in
   `skills.trusted_project_dirs` itself:

   ```sh
   hermes skills trust
   ```

2. Start a new session and check the skills are listed:

   ```sh
   hermes skills list
   ```

3. Ask for the `<namespace>-squad-lead` skill. The exact name is in
   `references/ACTIVATION.md`.

## Dispatch

Hermes has no per-role agent file. The lead skill runs each role as a `delegate_task`
child. A child starts with a fresh conversation, so the lead puts the role's
instructions and the vendored goals in the child's `context`. Read-only roles run
together in one batch; each mutating role runs alone and in sequence.

## Enforcement boundary

| Boundary | Label |
| --- | --- |
| Namespaced skill paths and receipt-based removal | Mechanically enforced by the exporter |
| Project skills loading only after `hermes skills trust` | Mechanically enforced by Hermes |
| Dangerous-command approval | Mechanically enforced by Hermes, per its `approvals.mode` |
| Per-role tools or capabilities | Instructional: children inherit the parent's toolsets |
| Per-role model | Unsupported: `delegation.model` is one global setting |
| File ownership | Instructional |
| Sequential mutating dispatch | Instructional |
| Shared lifecycle hooks and the file-scope auto-approval gate | Unsupported |

Hermes can block a tool call with a `pre_tool_call` shell hook, but registering one is
an edit to the shared `config.yaml`, so the Squad OS lifecycle is not ported. Hermes is
therefore never a valid `runtime_owner`; a manifest selecting only Hermes and OpenClaw
names `runtime_owner: "none"`.
