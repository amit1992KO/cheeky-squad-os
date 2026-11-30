# Activate this squad in OpenClaw

The skills in `~/.openclaw/skills/` load for every agent with no configuration. Check they are listed, then ask any agent to use the lead skill:

```sh
openclaw skills list
```

Use the `acme-dportability-hdemo-squad-lead` skill to dispatch the squad. Without the optional step below, each role runs as a sub-agent of the same agent, under that agent's tools.

Optional: give each role its own agent. The exporter never edits `~/.openclaw/openclaw.json`; to opt in, add these keys inside `agents.entries` yourself. Read-only roles get a `tools.deny` list. OpenClaw's tool policy removes those five tools from the role; it does not cover every tool that can change something:

```json5
"acme-dportability-hdemo--evidence-reader": {
  "name": "Portability demo: evidence-reader",
  "description": "Read source material and produce cited findings",
  "workspace": "~/.openclaw/workspace-acme-dportability-hdemo--evidence-reader",
  "skills": [
    "acme-dportability-hdemo-seat-evidence-hreader"
  ],
  "tools": {
    "deny": [
      "exec",
      "process",
      "write",
      "edit",
      "apply_patch"
    ]
  }
},
"acme-dportability-hdemo--report-writer": {
  "name": "Portability demo: report-writer",
  "description": "Write the verified final report",
  "workspace": "~/.openclaw/workspace-acme-dportability-hdemo--report-writer",
  "skills": [
    "acme-dportability-hdemo-seat-report-hwriter"
  ]
},
```

In the entry of the agent that runs the lead skill, allow it to spawn them:

```json5
"subagents": {
  "allowAgents": [
    "acme-dportability-hdemo--evidence-reader",
    "acme-dportability-hdemo--report-writer"
  ]
},
```

A roster of more than one entry also needs `"ownership": "explicit"` in `agents`. Check the result with `openclaw agents list`.

OpenClaw registers no Squad OS lifecycle hooks. Models and file ownership per role are instructions only, and `exec` remains a shell for any role allowed it.
