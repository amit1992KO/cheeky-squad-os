# Codex provider guide

The Codex adapter compiles active canonical roles into namespaced TOML custom agents for
project/user discovery and into prompt-baked skills for standalone plugin transport.

## Project and user agents

Each role TOML contains the required fields:

```toml
name = "<generated-provider-role-id>"
description = "Write the verified release report. Use when the Release squad's work needs its report-writer role."
developer_instructions = "...provider-neutral purpose and boundaries..."
```

Codex picks a custom agent or a skill by its `description`, which it calls "guidance for
when Codex should use this agent"; for skills it asks authors to "front-load the key use
case and trigger words so a host can still match the skill if descriptions are
shortened" ([Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents),
[Build skills](https://learn.chatgpt.com/docs/build-skills)). Every generated
description is built only from roster and manifest fields: the role's `purpose` first,
then a "Use when" clause. An authored role `description` that already starts with "Use"
becomes that clause verbatim; any other authored description is appended to a clause
naming the squad and role. The squad dispatch skill names the role count, the role IDs,
the squad description and when to use it. Each description is capped at 1024
characters, the Agent Skills frontmatter limit.

Optional model and reasoning settings are derived from the canonical reasoning profile
or an explicit Codex override. Repo-local role skills are generated under
`.agents/skills/`.

The TOML carries no `sandbox_mode`. Codex documents that a subagent inherits "the
parent turn's current sandbox and approval settings", and that `sandbox_mode`,
`approval_policy`, `model_provider` and `mcp_servers` "don't override the parent
configuration when placed in a custom agent file"
([Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents)). Writing the
key would present a setting the runtime ignores as a per-role sandbox. A role's
read-only intent is therefore **instructional**: its developer instructions say it is
read-only by instruction and that it runs under the parent session's sandbox.

`provider_overrides.codex.sandbox_mode` stays a valid roster field, so existing rosters
keep loading. It is still checked against the role's capabilities (a mutating role
cannot ask for `read-only`, a read-only role cannot ask for `workspace-write`), and it
compiles to nothing. Set sandbox and approval controls on the Codex session that
dispatches the squad.

Environment requirements may identify variable names, directories, or tool names;
generated instructions do not embed environment variable values, live context locations,
or tool install/verification commands. Canonical authored goals arrive through the
vendored context snapshot instead.

Codex documents no variable substitution in a custom agent's `developer_instructions`
or in skill text, so user-destination agents and skills name their snapshot as
`~/.squad/squads/<namespace>` and say that `~` is the home directory to expand. Project
agents and skills name `.squad/exports/<namespace>`, and plugin skills `.squad`, relative
to the project or plugin root.

The exporter mounts project agents under `.codex/agents/`. User output uses the
corresponding namespaced user discovery surface and requires a separate global-write
confirmation.

## Standalone plugin

The generated directory carries two Codex manifests, at its top level and again in the
installable copy. `plugin.json` at the package root is the portable Agent Plugins
manifest, with the Codex listing under `extensions.com.openai`; Codex calls it "the
portable entry point". `.codex-plugin/plugin.json` holds the same settings in the Codex
compatibility layout, which Codex keeps as "a compatibility fallback" for builds that
predate the root manifest ([Build plugins](https://developers.openai.com/codex/plugins/build)).
A Claude Code package beside it reads only `.claude-plugin/plugin.json`, so the root
`plugin.json` is inert for Claude; `claude plugin validate` passes a generated
dual-provider package without a warning about it. An export made before the root
manifest still validates, and re-export adds it as a receipt-owned file.

The installable Codex surface is a matching vendored copy
under `plugins/<squad-namespace>/`, cataloged by
`.agents/plugins/marketplace.json` with the local source
`./plugins/<squad-namespace>`. It also includes packaged role prompts, role skills, a
squad dispatch skill, canonical contracts, runtime snapshot, activation instructions,
license, and receipt.

The package's `runtime/` copy leaves out the Claude lifecycle hook scripts (`hooks/`).
Codex loads plugin hooks only from `hooks/hooks.json` or a manifest `hooks` entry ("By
default, Codex looks for `hooks/hooks.json` inside the plugin root",
[Hooks](https://learn.chatgpt.com/docs/hooks)), and this package declares neither, so the
scripts could never run in Codex. They ship only in a Claude package whose manifest
registers them. The engine's provider-neutral `shared/runtime/` archive still holds
every vendored file; no provider loads anything from `shared/`. The adapter's layout
marks each copy's `runtime/skills/` and `runtime/templates/` as authored, so export
validation accepts an author's placeholder there and rejects one in the generated
`skills/<namespace>-...` files.

Codex plugins do not directly package custom-agent discovery for these generated roles.
The standalone dispatcher therefore prompt-bakes every packaged role. This is a stated
compatibility strategy, not an invisible substitute for custom-agent discovery.

Inspect the selected directory, then activate it deliberately with the current two-step
Codex CLI flow. Run the first command from the generated directory, then copy the
generated install command verbatim from `ACTIVATION.md`; collision-safe identifiers are
not meant to be hand-derived from the squad ID:

```bash
codex plugin marketplace add "$(pwd -P)"
# Then run the exact `codex plugin add ...` line from ACTIVATION.md.
```

The first command registers the local marketplace; the second installs the plugin selected
from that marketplace. `codex plugin add /path` is not the plugin-install syntax. Generation
runs neither command and never installs, enables, publishes, or submits the package. No
public Codex marketplace submission is part of this release. Official package reference:
[Build plugins](https://developers.openai.com/plugins/build/plugins).

For project/user role identifiers, inspect the export plan and the generated
`.squad/provider-role-map.json`; do not infer identifiers from canonical role names.

The repository's base `.codex-plugin/plugin.json` is validated as a plugin manifest, but
the source checkout is not itself advertised as a local marketplace. It deliberately has
no portable root `plugin.json`: a portable package always exposes its root `skills/`
directory, and this checkout's `skills/` holds the Claude lifecycle skills, which its
Codex metadata does not claim. Equally, a marketplace source
must point to `./plugins/<plugin-name>`, not back to `./`. Generate a standalone export or
place a copied checkout at `plugins/squad-os` in a deliberately managed personal
marketplace when testing the base plugin.

## Sequential mutation policy

The generated developer instructions and dispatch skill distinguish read-only from
mutating roles:

- dependency-safe read-only roles may run concurrently;
- every mutating role runs sequentially and never concurrently with another mutating
  squad role.

This avoids two writers racing across an instructional boundary. It is not a claim that
the role owns a mechanically locked set of files.

## Enforcement boundary

In Codex v1:

- the parent Codex session's sandbox and approval policy are **sandbox-enforced** for
  every role, because each subagent inherits them;
- a role's read-only or mutating intent is **instructional**: no generated file sets a
  per-role sandbox, since a custom agent file cannot override the parent's;
- `file_ownership` is instructional;
- there is no exported file-scope auto-approval hook;
- the exporter does not claim Claude’s `PermissionRequest` hook applies to Codex.

If a role writes outside its instructed ownership paths, the parent session's sandbox
may still restrict where it can write, but this release does not register a narrower
per-role file-scope mechanism. Reports and user-facing docs must preserve that distinction.
