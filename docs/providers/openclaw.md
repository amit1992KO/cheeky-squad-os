# OpenClaw provider guide

The OpenClaw adapter compiles active canonical roles into namespaced skills and role
workspaces under [OpenClaw](https://github.com/openclaw/openclaw)'s state directory. It
writes only standalone, squad-namespaced files, never edits `~/.openclaw/openclaw.json`,
and never installs or enables anything. The format facts below, with a source for each,
are in [the format research](../research/2026-11-hermes-openclaw-formats.md). No export
has yet been loaded by a real OpenClaw runtime.

## Destinations

| Destination | Supported | Where it writes | Why |
| --- | --- | --- | --- |
| `user` | Yes, with `--confirm-global-write` | `~/.openclaw/` | Agents, workspaces and the shared skill library all live there |
| `project` | No | — | OpenClaw has no project-level agent or skill location; a project's `.agents/skills` belongs to Codex |
| `plugin` | No | — | An OpenClaw package is a TypeScript plugin; a skills-only squad does not fit it |
| `session` | Engine only | — | The adapter compiles nothing for a session |

An unsupported destination fails with the registry's error, for example
`the openclaw adapter cannot compile project exports`. A non-default state directory
(`OPENCLAW_STATE_DIR`) is not targeted.

## What an export writes

```text
~/.openclaw/
├── skills/
│   ├── <namespace>-seat-<role>/SKILL.md       one per active role
│   └── <namespace>-squad-lead/
│       ├── SKILL.md                           dispatches every role
│       └── references/ACTIVATION.md           the manual steps below
└── workspace-<namespace>--<role>/AGENTS.md    one per active role
~/.squad/squads/<namespace>/                   manifest, roster, context, role map
~/.squad/receipts/<namespace>.json
```

The skills load for every agent with no configuration. Each `AGENTS.md` is the operating
instructions of an optional role agent; OpenClaw seeds its other bootstrap files
(`SOUL.md`, `USER.md` and so on) into that workspace on first run. Uninstall removes only
the files in the receipt and leaves those seeded files alone.

## Activation

The exporter runs none of these commands and edits no shared file.

1. Check the skills are listed:

   ```sh
   openclaw skills list
   ```

2. Ask any agent to use the `<namespace>-squad-lead` skill. Each role then runs as a
   sub-agent of that agent, under that agent's tools.

3. Optional: give each role its own agent. Paste the entries printed in
   `~/.openclaw/skills/<namespace>-squad-lead/references/ACTIVATION.md` into
   `agents.entries` of `~/.openclaw/openclaw.json`. For the demo squad they read:

   ```json5
   "acme-dportability-hdemo--evidence-reader": {
     "name": "Portability demo: evidence-reader",
     "description": "Read source material and produce cited findings",
     "workspace": "~/.openclaw/workspace-acme-dportability-hdemo--evidence-reader",
     "skills": ["acme-dportability-hdemo-seat-evidence-hreader"],
     "tools": {"deny": ["exec", "process", "write", "edit", "apply_patch"]}
   },
   ```

   Then add `"subagents": {"allowAgents": [...]}`, as printed, to the entry of the agent
   that runs the lead skill. A roster of more than one entry also needs
   `"ownership": "explicit"` in `agents`. Confirm with `openclaw agents list`.

## Dispatch

The lead skill runs each role with `sessions_spawn`. When the role agents are configured
it passes `agentId`, so the role's workspace `AGENTS.md` and tool policy apply; otherwise
it puts the role's instructions in the task. Read-only roles may run in any
dependency-safe order; mutating roles run in sequence.

## Enforcement boundary

| Boundary | Label |
| --- | --- |
| Namespaced paths and receipt-based removal | Mechanically enforced by the exporter |
| Read-only role tool denial | Mechanically enforced by OpenClaw's tool policy for the five denied tools (`exec`, `process`, `write`, `edit`, `apply_patch`), once the human adds the printed entry; instructional otherwise. Other tools that can change something are not denied; OpenClaw's own read-only recipe also sets `allow: ["read"]`, which the export leaves to you |
| Mutating role tools | Instructional; `exec` remains a shell |
| Per-agent skill list | Instructional: OpenClaw documents it as a visibility filter, not a security boundary |
| Sandbox | Unsupported by the export; OpenClaw's sandbox is off by default |
| Per-role model | Unsupported |
| File ownership | Instructional |
| Sequential mutating dispatch | Instructional |
| Shared lifecycle hooks and the file-scope auto-approval gate | Unsupported |

Blocking a tool call in OpenClaw needs a TypeScript plugin with a `before_tool_call`
hook, which the export does not ship. OpenClaw is therefore never a valid
`runtime_owner`.
