# Hermes Agent and OpenClaw: install formats for a portable squad

Research date: 2026-11-30. Purpose: establish, from primary sources only, where a
Squad OS export can place standalone, squad-namespaced files for each runtime, what
loads them, and which boundaries each runtime enforces mechanically. Neither CLI was
installed or run while writing this; every claim below is from source or official
documentation at a pinned revision.

Pinned sources:

- Hermes Agent, `NousResearch/hermes-agent` at
  `326bc6eabae2c0bdf289fccb41f7b0c443adaf18`. Below, `H:` abbreviates
  `https://github.com/NousResearch/hermes-agent/blob/326bc6eabae2c0bdf289fccb41f7b0c443adaf18/`.
- OpenClaw, `openclaw/openclaw` at `7d0c76d7b5399a24e1f30657fdaf02e876000e74`. Below,
  `O:` abbreviates `https://github.com/openclaw/openclaw/blob/7d0c76d7b5399a24e1f30657fdaf02e876000e74/`
  and `D:` abbreviates `https://docs.openclaw.ai/`.

## Hermes Agent

### Confirmed

| Claim | Source |
|---|---|
| The home directory is `HERMES_HOME`, default `~/.hermes`; that directory is the default profile. | H:`hermes_constants.py`, H:`website/docs/reference/environment-variables.md` |
| Named profiles live in `~/.hermes/profiles/<name>/`, are created with `hermes profile create` and selected with `-p`/`--profile`. | H:`hermes_cli/profiles.py`, H:`website/docs/user-guide/profiles.md`, H:`website/docs/reference/profile-commands.md` |
| Skills are directories holding a `SKILL.md` with YAML frontmatter between `---` fences; `name` and `description` are the documented fields. | H:`website/docs/developer-guide/creating-skills.md`, H:`agent/skill_utils.py` (`parse_frontmatter`) |
| Skill roots, in precedence order: trusted project (`<git root>/.hermes/skills` and `<git root>/.agents/skills`, one tier), the profile's `skills/`, `skills.create_dir`, then `skills.external_dirs`. | H:`agent/skill_utils.py` (`TIER_PROJECT`…`TIER_EXTERNAL`, `PROJECT_SKILLS_SUBDIRS`, `get_skill_search_roots`) |
| Discovery walks each root recursively (`os.walk`), skipping excluded directories and a skill's support directories (`references`, `templates`, `assets`, `scripts`). | H:`agent/skill_utils.py` (`EXCLUDED_SKILL_DIRS`, `iter_skill_index_files`), H:`tools/skills_tool.py` |
| Inside one tier, two different skills with the same name are refused as ambiguous, not guessed. | H:`agent/skill_utils.py` (comment above `TIER_PROJECT`, `AMBIGUOUS_SKILL_PREFIX`), H:`tools/skills_tool.py` |
| Project skills load only when the git root is listed in `skills.trusted_project_dirs`, which `hermes skills trust` records; a project skill whose scan verdict is "dangerous" is quarantined. | H:`agent/skill_utils.py` (project-skill comments, `is_quarantined_project_skill`), H:`website/docs/user-guide/features/skills.md` |
| `delegate_task` children start with a fresh conversation: their only context is the `goal` and `context` fields, plus the workspace's project context files (`.hermes.md` > `AGENTS.md` chain > `CLAUDE.md` > `.cursorrules`); `SOUL.md` is excluded. | H:`website/docs/user-guide/features/delegation.md` ("How Subagent Context Works") |
| Children inherit the parent's enabled toolsets; `delegate_task` takes no model-facing `toolsets` argument. | H:`website/docs/user-guide/features/delegation.md`, H:`tools/delegate_tool.py` |
| A batch runs in parallel, 10 children by default (`delegation.max_concurrent_children`). | H:`website/docs/user-guide/features/delegation.md` ("Batch Mode Details") |
| The subagent model is one global setting, `delegation.model`; there is no per-task model. | H:`website/docs/user-guide/features/delegation.md` ("Model Override") |
| Routing a child to a named profile (`profile_routes`) is a plugin feature configured in `config.yaml`. | H:`website/docs/user-guide/features/delegation.md`, H:`website/docs/user-guide/features/built-in-plugins.md` |
| `SOUL.md` is loaded from `HERMES_HOME` only. | H:`agent/prompt_builder.py`, H:`website/docs/guides/use-soul-with-hermes.md` |
| Dangerous-command approval, configured by `approvals.mode` in `config.yaml`, is a mechanical human-in-the-loop gate. | H:`website/docs/user-guide/security.md` ("Dangerous Command Approval") |
| A `pre_tool_call` hook can block a tool call; shell hooks are declared in `config.yaml` and accept a Claude Code-compatible format. | H:`website/docs/user-guide/features/hooks.md`, H:`agent/shell_hooks.py` |
| Python plugins are `~/.hermes/plugins/<name>/plugin.yaml` plus `__init__.py` with `register(ctx)`, enabled by `plugins.enabled`. | H:`website/docs/user-guide/features/plugins.md` |

### Consequences for the export

- Standalone files exist at two real locations: `<project>/.hermes/skills/` and
  `~/.hermes/skills/` (default profile). Both need nothing in `config.yaml` except
  the project trust step, which `hermes skills trust` performs. Supported
  destinations: `project`, `user`.
- `plugin` is unsupported: a Hermes package is Python code plus an entry in
  `plugins.enabled`. A skills-only bundle has no package concept to target.
- Hermes role skills must not share names with Codex role skills: a project's
  `.agents/skills` (where Codex writes) and `.hermes/skills` are one tier, so a
  duplicate name would be refused as ambiguous.
- Per-role tool limits, models and file ownership have no Hermes carrier that a
  standalone file can set; they are instructional. Hooks exist, but registering
  them is a shared `config.yaml` edit, so the Squad OS lifecycle runtime is not
  ported: Hermes cannot be `runtime_owner`.

### Not confirmed

- Whether the prompt-injection scanner gives the generated skills a "caution" or a
  "dangerous" verdict. A "dangerous" verdict would quarantine a project skill.
- Whether a child spawned by `delegate_task` can call `skill_view` to load a role
  skill itself. The export therefore tells the lead to paste the role instructions
  into the child's `context` field.
- Behaviour under a non-default `HERMES_HOME` or a named profile; the export
  targets only `~/.hermes`.
- Nothing has been loaded by a real Hermes runtime.

## OpenClaw

### Confirmed

| Claim | Source |
|---|---|
| The state directory is `~/.openclaw`; configuration is `~/.openclaw/openclaw.json` (JSON5), overridable with `OPENCLAW_CONFIG_PATH`. | D:`gateway/configuration`, O:`src/config/paths.ts`, O:`src/config/io.load.ts` |
| Agents are declared in `agents.entries.<id>`; ids match `^[a-z0-9_][a-z0-9_-]{0,63}$` (case-insensitive); a roster with more than one entry needs `agents.ownership: "explicit"` or a legacy `default` marker. | O:`src/config/zod-schema.agents.ts` |
| An entry is a strict object with, among others, `name`, `description`, `workspace`, `skills`, `subagents` (`allowAgents`, `delegationMode`, `requireAgentId`), `sandbox` and `tools`. | O:`src/config/zod-schema.agent-entry-base.ts`, O:`src/config/zod-schema.agent-runtime.ts` |
| `$include` (a path or an array of paths) is resolved at object nodes, nests at most 10 deep, and refuses paths that resolve outside the config directory. | O:`src/config/includes.ts` (`INCLUDE_KEY`, `MAX_INCLUDE_DEPTH`, `traverseInclude`) |
| An agent's workspace receives `AGENTS.md`, `SOUL.md`, `IDENTITY.md`, `USER.md`, `BOOTSTRAP.md` and memory as bootstrap context; a required file that is missing is replaced by a marker. Defaults: 20000 characters per file, 60000 in total. | D:`concepts/agent-workspace`, O:`src/agents/workspace-bootstrap-policy.ts`, O:`src/agents/bootstrap-files.ts` |
| A workspace is "brand new" only when `AGENTS.md`, `SOUL.md`, `IDENTITY.md`, `USER.md` and `memory` are all absent; missing optional files are seeded from templates; `BOOTSTRAP.md` is seeded only when the profile does not already look configured. | O:`src/agents/workspace.ts` (`ensureAgentWorkspaceOwned`, `workspaceProfileLooksConfigured`) |
| `sessions_spawn` with `agentId` runs a sub-agent as another configured agent only when that id is in the caller's `subagents.allowAgents` (default: the caller itself). | D:`tools/subagents`, D:`gateway/config-tools/sessions-and-subagents` |
| Skill roots, highest precedence first: `<workspace>/skills`, `<workspace>/.agents/skills`, `~/.agents/skills` (default state only), `<state-dir>/skills`, workshop, bundled, extra dirs. `<state-dir>/skills` is shared by all agents using that state. | D:`tools/skills`, O:`src/skills/loading/workspace-skill-roots.ts` |
| A skill's name comes from the `name` frontmatter field, falling back to the directory name; agent allowlists match that name. | D:`tools/skills` |
| `agents.entries.<id>.skills` is a visibility and loading filter, not a security boundary. | D:`tools/skills-config` |
| Tool `allow`/`deny` lists filter the tools a model can call; deny wins; `exec` is still a shell, and denying `write` does not deny `apply_patch`. A read-only agent is `allow: ["read"]`, `deny: ["exec", "write", "edit", "apply_patch", "process"]`. | D:`gateway/config-tools/tool-policy`, D:`tools/multi-agent-sandbox-tools` |
| Sandboxing is off by default and is documented as not a perfect security boundary. | D:`gateway/sandboxing`, D:`gateway/sandbox-vs-tool-policy-vs-elevated` |
| Internal `HOOK.md` hooks have no tool-call event; blocking a tool call needs a TypeScript plugin with `before_tool_call`. | D:`automation/hooks/event-types`, D:`plugins/hooks` |
| `openclaw agents list` lists the configured agents (it is also what bare `openclaw agents` runs). | O:`docs/cli/agents.md` |
| Plugins carry an `openclaw.plugin.json` manifest with `id` and `configSchema` and are installed with `openclaw plugins install`. | D:`plugins/manifest`, D:`cli/plugins/install` |

### Consequences for the export

- There is no project-level OpenClaw location: agents, their workspaces and the
  shared skill library all live in the state directory. A project's
  `.agents/skills` is the Codex location. Supported destination: `user` only.
- Standalone, squad-namespaced files: `~/.openclaw/skills/<namespace>-…/SKILL.md`
  (loads for every agent with no configuration) and one workspace per role,
  `~/.openclaw/workspace-<namespace>--<role>/AGENTS.md`, the operating instructions
  a configured role agent loads at the start of every session.
- Role agents, their tool denials and the dispatcher's `allowAgents` live in
  `openclaw.json`, a shared file. The export prints that snippet and never writes it.
  The snippet is pasted into `agents.entries`; the export does not rely on
  `$include`, whose merge behaviour next to sibling keys was not confirmed.
- `plugin` is unsupported: an OpenClaw package is a TypeScript plugin; a skills-only
  package does not fit that concept. Hooks need that plugin, so OpenClaw cannot be
  `runtime_owner`.

### Not confirmed

- Whether a pre-written `AGENTS.md` survives the first run untouched. The source
  shows seeding writes only missing files, but `publishAgentInstructions` was not
  traced to the end.
- Which bootstrap files a sub-agent session receives. Secondary reading suggested
  `AGENTS.md` only; the filter (`filterBootstrapFilesForSession`, imported by
  O:`src/agents/bootstrap-files.ts`) was not read. The export writes `AGENTS.md`,
  so either answer works.
- Whether `$include` is accepted inside `agents.entries.<id>`, and how an included
  file merges with sibling keys.
- The exact semantics of `tools.fs.workspaceOnly`; the export does not use it.
- Where per-agent state files live; the documentation pages disagree.
- Whether plugins under `~/.openclaw/extensions` load without an explicit enable.
- Nothing has been loaded by a real OpenClaw runtime.
