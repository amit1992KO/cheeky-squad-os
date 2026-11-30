# Compatibility and security

Squad OS treats Claude Code and Codex as first-class outputs, and exports to Hermes Agent
and OpenClaw as skill-based targets, without pretending their runtimes have identical
control surfaces.

## Enforcement labels

- **Mechanically enforced**: code rejects or blocks a violating operation. A hook that
  only limits automatic approval is described separately and does not earn this label
  for the underlying write.
- **Sandbox-enforced**: the active provider sandbox/tool policy restricts the operation.
- **Instructional**: the role or dispatcher is told the rule; there is no blocking
  mechanism proving compliance.
- **Unsupported**: this release does not provide the capability for that provider/path.

## Provider capability matrix

| Capability | Claude project/user | Claude plugin | Codex project/user | Codex plugin |
| --- | --- | --- | --- | --- |
| Namespaced role discovery | Mechanically enforced by compiler/path validation | Mechanically enforced by compiler; plugin-scoped discovery | Mechanically enforced by compiler/path validation | Unsupported directly; roles are prompt-baked into skills |
| Required role fields | Mechanically enforced; Markdown frontmatter | Mechanically enforced; Markdown frontmatter | Mechanically enforced; TOML `name`, `description`, `developer_instructions` | Mechanically enforced for native plugin manifest and skills |
| Tool/capability mapping | Mechanically validated by adapter | Mechanically validated by adapter | Instructional; the parent session's tool policy applies | Instructional plus active Codex tool policy |
| File ownership boundary | Instructional for the write itself; the active runtime-owner hook mechanically limits **automatic approval eligibility** | Instructional for the write itself; vendored hooks mechanically limit **automatic approval eligibility** when Claude is runtime owner | **Instructional in v1** | **Instructional in v1** |
| Workspace access | Provider permission policy; eligible writes may be auto-approved by the hook | Provider permission policy plus runtime-owner auto-approval hook | Sandbox-enforced by the parent Codex session's sandbox, which every subagent inherits; a role's read-only intent is instructional (no per-role `sandbox_mode` is generated, because a custom agent file cannot override the parent's) | Sandbox-enforced by the invoking Codex session |
| Concurrent read-only dispatch | Supported where dependencies allow | Supported where dependencies allow | Instructional, dependency-safe concurrency allowed | Instructional, dependency-safe concurrency allowed |
| Concurrent mutating dispatch | Claude dispatch path plus hook/runtime policy | Claude dispatch path plus hook/runtime policy | Unsupported by squad policy; dispatched sequentially | Unsupported by squad policy; prompt-baked dispatcher is sequential |
| File-scope auto-approval gate | Supported only by the active Claude lifecycle runtime; out-of-scope requests and agent-control files (harness, git, and CI configuration) defer to the human | Supported only when Claude is runtime owner; out-of-scope requests and agent-control files defer to the human | Unsupported | Unsupported |
| Shared lifecycle hooks | Runtime-owner only | Runtime-owner only | Unsupported as an equivalent file-scope auto-approval gate | Unsupported; the package registers no hooks and ships no hook scripts |
| Standalone vendored package | Supported | Supported | Supported through plugin skills/prompts | Supported |
| Squad vocabulary (hard rule #17) | Unsupported: snapshots carry no `.squad/ontology.md` and bake no vocabulary section | Unsupported, same | Unsupported, same | Unsupported, same |
| Receipt-based removal | Mechanically enforced by exporter; every receipt is untrusted input and may claim only paths an export of its squad to that destination can produce | Mechanically enforced by exporter, same receipt rule | Mechanically enforced by exporter, same receipt rule | Mechanically enforced by exporter, same receipt rule |

The important negative claim is explicit: Codex v1 has no registered file-scope
auto-approval hook. `file_ownership` coordinates roles and is included in developer instructions, but
it is not a mechanical boundary. Mutating Codex roles run sequentially to avoid races;
that policy is prompt-baked and tested, not represented as a nonexistent scope hook.

The squad vocabulary exists only in the source Claude lifecycle plugin today. There,
`ontology.sh` mechanically validates terms and keeps invalid ones out of the baked
index, the `PermissionRequest` hook mechanically limits automatic approval of a role's
write to `.squad/ontology.md` (it defers to the human), and using the defined words is
**instructional**: no runtime blocks a role from writing an avoided word.

### Hermes Agent and OpenClaw

Both targets install skills, not agent files, and neither supports the `plugin`
destination. Their formats were established from source, not from a running CLI; see
[the format research](research/2026-11-hermes-openclaw-formats.md).

| Capability | Hermes project/user | OpenClaw user |
| --- | --- | --- |
| Namespaced role discovery | Mechanically enforced by compiler/path validation; `-seat-` skill names never collide with Codex skills in Hermes's shared project tier | Mechanically enforced by compiler/path validation |
| Required skill fields | Mechanically enforced: `SKILL.md` frontmatter `name` matches its directory and has a `description` | Same, plus each role workspace `AGENTS.md` within OpenClaw's 20000-character bootstrap limit |
| Tool/capability mapping | Instructional: `delegate_task` children inherit the parent's toolsets | Read-only roles: mechanically enforced by OpenClaw's tool policy for the five denied tools (`exec`, `process`, `write`, `edit`, `apply_patch`) once the human adds the printed `agents.entries`; instructional otherwise, and for any other tool |
| Per-role model | Unsupported: one global `delegation.model` | Unsupported |
| File ownership boundary | Instructional | Instructional |
| Concurrent mutating dispatch | Unsupported by squad policy; dispatched sequentially | Unsupported by squad policy; dispatched sequentially |
| File-scope auto-approval gate | Unsupported | Unsupported |
| Shared lifecycle hooks | Unsupported; never a valid `runtime_owner` | Unsupported; never a valid `runtime_owner` |
| Shared configuration files | Never written; project skills load after the human runs `hermes skills trust` | Never written; the `openclaw.json` snippet is printed for the human |
| Squad vocabulary (hard rule #17) | Unsupported: snapshots carry no `.squad/ontology.md` and bake no vocabulary section | Unsupported, same |
| Receipt-based removal | Mechanically enforced by exporter, same receipt rule | Mechanically enforced by exporter, same receipt rule |

## Orca dispatch path

`squad-export orca-dispatch` plans one Orca worker per active role
([orca.md](orca.md)). An Orca worker is a top-level Claude Code or Codex session, not a
subagent, so the rows above for Claude do not carry over:

| Boundary | Label on the Orca path |
| --- | --- |
| Worktree isolation | Mechanically enforced by Orca and Git: one worktree and branch per worker. Separates working copies; does not restrict writes |
| File ownership | Instructional. The PermissionRequest hook recognizes a role only by subagent `agent_type`, so it defers every worker write to the normal permission flow. A Codex `workspace-write` sandbox bounds writes to the worktree, not the role |
| Plan before act (Step 0) | Instructional; the hook's plan gate never sees an Orca worker |
| Five-seat cap | Mechanically enforced when the plan is generated; workers started by hand are not counted |
| Stage order and sequential Codex mutation | Instructional; the plan orders stages, the person running it starts them |
| Plan writes | Mechanically enforced: plan-ID confirmation, a project Git root, only `.squad/dispatch/orca/`, hash-checked replacement and deletion against a ledger that may claim only the paths the planner generates; the planner never invokes `orca` |

## Destination boundary matrix

| Destination | Target requirement | Confirmation | Filesystem guarantee |
| --- | --- | --- | --- |
| `session` | No target accepted | Matching plan ID | Mechanically enforced empty write/delete set |
| `project` | Existing selected Git root | Matching plan ID | Mechanically constrained to that repository |
| `user` | Target exactly equals explicit absolute home | Plan ID plus separate global-write confirmation | Mechanically namespaced and receipted under that home |
| `plugin` | Existing selected non-root, non-home directory | Matching plan ID | Mechanically constrained to package directory; no installation step |

## Export safety properties

The exporter validates at boundaries and fails before mutation for:

- malformed manifests, rosters, plans, TOML, and JSON;
- missing selected providers or inconsistent execution modes;
- absolute, non-normalized, traversal, or private/live output paths;
- symlink components and escapes;
- filesystem-root, home-directory, or wrong-repository targets;
- file/directory ambiguity and duplicate output paths;
- unowned collisions and receipt-owned files modified after export;
- stale plan confirmations and target state changes after preview;
- unresolved generated placeholders or missing provider artifacts.

Application stages all bytes, preserves prior owned files in a transaction backup, and
restores them on interruption or failure. Re-export and uninstall use hashes from the
receipt. They do not infer ownership from filenames or directories.

## Runtime ownership

A dual-provider manifest selects one `runtime_owner`. The owner may carry the shared
lifecycle implementation; the non-owner compiles discovery and dispatch artifacts only.
This prevents two adapters from reacting to the same lifecycle event or making duplicate
writes.

Only Claude and Codex may own the runtime. Hermes Agent and OpenClaw register no Squad OS
lifecycle hooks, so a manifest naming either as `runtime_owner` is rejected; a manifest
that selects only those two names `runtime_owner: "none"`.

Runtime ownership does not make provider permissions portable. A Claude hook cannot be
claimed as Codex enforcement, and a Codex sandbox setting cannot be claimed as a Claude
file-scope firewall. Even on Claude, the hook gates automatic approval eligibility; a
human can still approve a deferred out-of-scope operation.

## Private state and secrets

The vendoring collector accepts only static regular files inside approved runtime
directories and rejects symlinks. Snapshot planning excludes `.squad/partner.md`,
`.env*`, workspaces, engagement records, secrets, caches, version-control state, and
other live/private material by default.

Generated provider instructions strip environment variable values; at most they identify
the variable names a role expects. They also omit live context-source locations and tool
install/verification commands. Authored squad and role goals are copied only through the
canonical `.squad/goal.md` and `.squad/role-goal-<id>.md` context snapshots. A canonical
environment entry is not permission to copy its live details into a prompt or package.

Before release, run a secret scan over tracked changes and generated fixtures. Generated
packages should contain only the canonical roles, provider artifacts, selected static
runtime, activation instructions, license, and receipt.

## Platform support

| Platform | Status | Reason |
| --- | --- | --- |
| macOS | Supported | Primary development and smoke-test platform |
| Linux (Ubuntu) | Supported | Bash, Python, provider artifact tests in CI |
| Windows | Unsupported | Shared runtime and validation gates depend on Bash |

Support refers to this project’s runtime, not every external provider feature. Provider
CLIs may impose their own platform, authentication, model, or feature availability.

## Official provider contracts

- Claude Code project/user/session agent discovery:
  [Subagents](https://code.claude.com/docs/en/sub-agents)
- Claude Code plugin structure and namespacing:
  [Plugins reference](https://code.claude.com/docs/en/plugins-reference)
- Codex standalone plugin structure:
  [Build plugins](https://developers.openai.com/plugins/build/plugins)
- Hermes Agent skills and delegation:
  [Skills](https://hermes-agent.nousresearch.com/docs/user-guide/features/skills),
  [Delegation](https://hermes-agent.nousresearch.com/docs/user-guide/features/delegation)
- OpenClaw skills and agents:
  [Skills](https://docs.openclaw.ai/tools/skills),
  [Multi-agent](https://docs.openclaw.ai/concepts/multi-agent)

Generated Codex packages include a local marketplace whose source is constrained to the
vendored `./plugins/<squad-namespace>` directory. Export validation checks that path and the
nested manifest name/version before activation. Generation never runs the marketplace-add
or plugin-add commands, and this release made no public marketplace submission.
