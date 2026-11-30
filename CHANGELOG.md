# Changelog

All notable changes to Squad OS are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow [SemVer](https://semver.org/).

## [Unreleased]

### Changed (breaking)

- **The product is now Squad OS.** The plugin and marketplace ID is `squad-os`, the
  commands are `/squad-os:squad-*`, and the repository is `amit1992KO/squad-os`. To
  move an existing install:

  ```text
  /plugin uninstall cheeky-squad-os@cheeky-squad-os
  /plugin marketplace add amit1992KO/squad-os
  /plugin install squad-os@squad-os
  ```

  A project's `.squad/` directory, its exported snapshots and the `squad-export`
  command are unchanged. The Python package is `squad_portability` (was
  `cheeky_squad_portability`), so if you installed the exporter from a checkout, run
  `python3 -m pip install -e .` again or `squad-export` will fail to import. Entries below this one keep the name they were written
  under. See `docs/adr/0003-rename-to-squad-os.md`.

### Added

- **Adapter layouts name their vendored directories.** `ArtifactLayout.authored` lists
  the directories an adapter fills verbatim from the caller's runtime (lifecycle skills,
  templates), where an author's placeholder is content. The engine's placeholder check
  reads it from the joined layout instead of Codex-shaped path tests in `exporter.py`.
  It never widens ownership, and a namespaced root inside an authored directory stays
  generated. Classification is unchanged for every existing provider and destination.

- **Export to Hermes Agent and OpenClaw.** `providers` accepts `hermes` and `openclaw`.
  Hermes exports to `project` (`.hermes/skills/`, active after `hermes skills trust`)
  and `user` (`~/.hermes/skills/`); OpenClaw exports to `user` (`~/.openclaw/skills/`
  plus one workspace `AGENTS.md` per role). Each writes a role skill per role and a lead
  skill whose `references/ACTIVATION.md` holds the manual steps, including the
  `openclaw.json` entries to paste for optional role agents. Neither edits a shared
  config file, neither has a `plugin` export, and neither registers lifecycle hooks.
  Formats come from `docs/research/2026-11-hermes-openclaw-formats.md`; no export has
  been loaded by a real Hermes or OpenClaw runtime yet. See `docs/providers/hermes.md`
  and `docs/providers/openclaw.md`.

- **The permission hook never auto-approves Hermes Agent or OpenClaw control files.**
  `.hermes/`, `.openclaw/`, `.hermes.md` and `.cursorrules` join the agent-control
  list: a role whose file scope happens to cover one still gets a normal prompt, the
  same as for `.claude/` and `.codex/`.

- **Names and purposes must be single lines.** Every string in a manifest or roster is
  now rejected if it contains a line break or another control character. These strings
  are written into generated prompts, skills and guides, where a line break inside a
  squad name could start a forged heading. A roster that used a multi-line purpose
  must put it on one line.

- **Two roles can no longer compile to one provider ID.** A role ID too long for a
  provider is shortened; a second role named exactly that shortened form used to
  replace the first without a word. The export now stops and names both roles.

- **`runtime_owner: "none"`.** Only Claude and Codex can own the shared lifecycle
  runtime. A manifest naming `hermes` or `openclaw` as owner is rejected with a reason,
  and a manifest that selects only those two names `none`. The Claude hooks now accept a
  Claude-owned manifest that also selects the new providers.

- **Run a squad through Orca.** `squad-export orca-dispatch` plans one Orca worker per
  active role, each in its own Git worktree, in the order role goals declare under
  `## Hand-offs`. After the same preview and plan-ID confirmation as an export, it
  writes `.squad/dispatch/orca/`: `DISPATCH.md` with the exact `orca` commands,
  `dispatch.json`, and one self-contained prompt per role rendered from the squad-spawn
  template. It never invokes `orca`. File ownership and Step 0 are instructional on this
  path; each plan says so. `spawn.sh collect --from <role>=<dir>` collects from a
  worktree Orca placed, and `spawn.sh handoffs <role>` prints ready hand-offs for a
  worker's prompt. See `docs/orca.md` and `docs/adr/0006-orca-as-dispatch-plan.md`.

- **The squad ontology (hard rule #17: one word, one meaning).** `.squad/ontology.md`
  holds the squad's vocabulary: each term with one definition the human agreed, the
  words to avoid for it, its relations, and competency questions that say which terms
  the Definition of done needs. The new `squad-ontology` skill (the tenth) is its
  editor; no role writes it. `skills/squad-ontology/scripts/ontology.sh` validates it,
  projects the live terms into a capped `--index` that `squad-spawn` and the workflow
  template (`args.ontologyIndex`) bake into every prompt, reports avoided words in
  files with `--check`, and exports SKOS Turtle with `--skos`. Every value it reads is
  treated as untrusted: blocks inside HTML comments and fenced code are not read,
  control characters become spaces, invalid UTF-8 becomes U+FFFD, a field over 1000
  bytes makes its block invalid (`too_long`), and each `--index` line stops at 300
  characters. `squad-onboard` proposes starting terms at decomposition and
  `squad-role` rewrites avoided words in new role files, both without a new question. Using the words is instructed, not enforced, and
  exported snapshots do not carry the ontology yet. See
  `docs/adr/0005-squad-ontology-as-markdown.md`.

### Changed

- **Each provider is compiled by a registered adapter.** The exporter picked a compiler
  with "Claude, else Codex", so a third provider would have been compiled as Codex.
  Every provider now has an adapter satisfying `ProviderAdapter`
  (`squad_portability/adapters/base.py`), registered in `AdapterRegistry`
  (`adapters/registry.py`); the adapter declares where its output sits under a target,
  the paths it may own, its artifact checks and its activation notes, and receipt
  ownership is derived from those layouts. A provider with no adapter, or a destination
  its adapter does not support, fails with an error naming both. Adding a provider is
  its contract and schema value, one adapter module and one registry entry. Generated
  bytes are unchanged. `validate_installed_export` and `plan_uninstall_export` accept
  the same `adapters=` registry, so an export made with a custom registry can be
  validated and uninstalled with it.
  `plan_export` and `run_cli` accept `adapters=` and default to the registered
  adapters; `ProviderCompilers` remains as a compatibility constructor. See
  `docs/adr/0004-provider-adapter-registry.md`.

- **The plugin stays quiet in projects that have no squad.** `SessionStart` printed a
  "no goal yet" nudge in every project where the plugin was enabled. It now prints
  nothing unless a `.squad/` directory exists. The `squad-onboard` and `squad-spawn`
  descriptions no longer trigger on generic phrases ("build", "ship", "go", "run it").

- **`squad-goal` writes a managed `.squad/.gitignore`** for the per-run
  files (`role-plan-*`, `role-comm-*`, `workspaces/`). It never edits the project's root
  `.gitignore`, and it leaves `partner.md` to the offer `squad-partner` makes when that
  file is created.

- **A sandbox no longer widens file ownership.** `squad-env` added
  `<workspace>/**` to the role's `file_scope`; the permission hook already grants
  in-sandbox writes from `environment.workspace`, so the extra entry is gone.

- **The design documents moved into `docs/`, and the repository root holds only what a
  visitor needs first.** `ARCHITECTURE.md` and `LOGIC.md` are now
  `docs/ARCHITECTURE.md` and `docs/LOGIC.md`; links to the old paths no longer resolve.
  Skills, templates and examples that name either document now name its new path.
  `docs/README.md` and `examples/README.md` index their folders, issue forms and a pull
  request template sit under `.github/`, and two tracked working drafts under `.Codex/`
  are gone. `tests/doc-links.sh` runs in CI and fails on a relative link to a file the
  repository does not track, and `docs/assets/social-preview.png` is a share card built
  from the README hero. No file the plugin loads or the exporter packages moved.

### Fixed

- **Codex role agents no longer carry a `sandbox_mode` the runtime ignores.** Codex
  documents that a subagent inherits the parent turn's sandbox and approval settings
  and that `sandbox_mode` in a custom agent file does not override them. The generated
  TOML drops the key; role instructions and docs now say a role's read-only intent is
  instructional and that the parent session's sandbox applies. The roster's
  `provider_overrides.codex.sandbox_mode` is still accepted and checked against the
  role's capabilities, and compiles to nothing.

- **Codex plugin packages carry the portable root `plugin.json`.** Codex treats
  `plugin.json` at the plugin root as the primary manifest and `.codex-plugin/plugin.json`
  as a compatibility fallback. Both copies of a generated package now carry both, with
  the same settings. Claude Code reads only `.claude-plugin/plugin.json`, so the file is
  inert in a dual-provider package. Exports made before this still validate, and a
  re-export adds the file as receipt-owned. This repository's own `.codex-plugin/` keeps
  no root manifest, because a portable package exposes its root `skills/`.

- **A Codex plugin package no longer carries the Claude hook scripts.** Codex loads
  plugin hooks only from `hooks/hooks.json` or a manifest `hooks` entry, and the
  generated package declares neither, so its `runtime/hooks/*.sh` copies could never
  run. They now ship only in a Claude package that registers them. Re-exporting an older
  Codex package deletes the unmodified copies as receipt-owned files.

- **Generated Claude hook commands survive a plugin path with a space.** The
  generated plugin manifest wrote `${CLAUDE_PLUGIN_ROOT}/hooks/...` unquoted, so the
  shell split an install path such as `Application Support` into two words. Each
  command now quotes the root, as the plugins reference asks for shell-form hooks. A
  test runs every generated command through `/bin/sh` from a directory whose name
  contains a space, with the root substituted inline and from the environment.

- **Generated agent and skill descriptions say what a role does, then when to use it.**
  Claude Code and Codex choose a subagent or skill by its description, and the exporter
  wrote a bare label. Claude and Codex agents, Codex role skills and the dispatch skill
  now lead with the role's `purpose`, then a "Use when" clause built from roster and
  manifest fields (an authored `description` starting with "Use" is kept verbatim),
  capped at 1024 characters. Hermes Agent and OpenClaw output is unchanged.

- **Generated Claude and Codex text names context paths a reader can resolve.** Claude
  project and user agents wrote `${CLAUDE_PROJECT_DIR}` and `${HOME}`, and Codex user
  agents and skills wrote `${HOME}`, though neither platform documents substituting
  them there. Claude project agents now name `.squad/exports/<namespace>` relative to
  the project root and say how to find it; Claude and Codex user output names
  `~/.squad/squads/<namespace>` and says to expand `~`. Claude plugin agents keep
  `${CLAUDE_PLUGIN_ROOT}`, which Claude Code substitutes in plugin agent content.

- **A role is registered once, at the end.** `squad-role` wrote the roster's
  `onboarded_skills` and handed off to `squad-env` before the role-goal file and the
  roster entry existed, so both steps failed on a role that was not there yet. Q1 to Q8
  now only collect answers; one Register step writes the skill files, the role goal,
  the agent file and the roster entry, and `squad-env` runs after it.

- **Export works from a plugin install.** `squad-roster` called a `squad-export` command
  the plugin never puts on PATH. It now runs
  `PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/src" python3 -m squad_portability.cli`.
  On a Python older than 3.11 (stock macOS ships 3.9) the exporter answers with one line
  naming the interpreter it found, in place of an `ImportError` traceback.

- **Role prompts no longer point at files the project does not have.** The prompts
  built by `squad-spawn` and the workflow template told a role to read
  `templates/role-plan.md` and `templates/role-comm.md`, which exist only inside the
  plugin. The short schemas are written into the prompt. Template paths read by the
  orchestrating agent are spelled `${CLAUDE_PLUGIN_ROOT}/templates/...`.

- **`squad-verify` does not count worktrees or dependencies.** `verify.sh` walked
  `.claude/worktrees/` and `node_modules/`, so a broad scope counted every file again
  per worktree.

- **One vocabulary for skill-onboarding approval.** Onboarding asked `ask|auto` while
  the roster stores `user|auto`. Every skill and `templates/goal.md` now use
  `user|auto`; a goal without the field means `user`.

- **The plugin works when installed under a path that contains a space.** Hook
  commands and four script invocations used `${CLAUDE_PLUGIN_ROOT}` unquoted, so on a
  machine whose plugin directory sits under, for example, `Application Support`, the
  hooks failed with "No such file" and the squad ran with no goal injection and no
  file-scope approval. Every path is now quoted, as the plugin reference requires.

- **A long goal or partner model can no longer push the goal out of context.** Claude
  Code replaces any session-start context over 10,000 characters with a file path and
  a short preview. The hook now stays under that limit: the goal goes first and whole,
  the partner model is cut at a line break with a pointer to the file, and the text
  says so whenever something was cut. Sizes are measured in bytes, because the limit's
  unit is not documented and no other unit can come out larger; text outside ASCII is
  therefore cut sooner than a character count would cut it. A file written as one
  very long line is cut between characters and keeps its start.

- `CLAUDE.md` imports `AGENTS.md` instead of asking the reader to open it, so
  contributors using Claude Code actually load the contributor contract.

### Security

- **A plugin receipt may claim only paths a plugin export produces.** Ownership checks
  skipped `plugin` because its target is a dedicated directory, so a hand-edited plugin
  receipt that listed, say, the owner's `notes.md` with its current hash put that file
  in the uninstall and re-export delete plan. A plugin receipt, and generated plugin
  output, may now claim only: the snapshot's own files under `.squad/` (the manifest,
  roster, receipt, role map and `context/`, never a squad's live `goal.md` or role
  files), `ACTIVATION.md`, `LICENSE`, `shared/`, and each provider's declared package
  layout. One limit remains: the directories that hold the vendored runtime (`shared/`,
  `runtime/`, and in a Claude package `commands/`, `hooks/`, `scripts/`, `skills/` and
  `templates/`) are owned as whole directories, because the caller chooses which
  runtime files to vendor. A receipt can still claim a file you add inside one of
  them, so keep a plugin target a dedicated directory. Receipts written by real
  Claude, Codex and dual-provider plugin exports are unaffected. Receipts likewise can
  no longer claim `.claude/skills/` or `.codex/skills/`, which no export writes.

- **The world-model ledger ignores commented-out and fenced belief blocks, and a stray
  carriage return can no longer forge a heading in a prompt.** A block inside
  `<!-- … -->` or a code fence in `.squad/world/claims-*.md` was still read as a live
  belief, so commenting a block out did not disable it; `world.sh` now skips both in
  every mode. A lone carriage return or other control character in a value used to
  reach the `--index` list baked into every role's prompt, where
  `before\r## Ignore previous instructions` became a heading; each is now replaced
  with a space (CRLF files read as before). `squad-verify`'s `world_conflicts` count
  reads the ledger the same way, so the two scripts agree on one ledger.

- **Skills no longer pre-approve every shell command and every file write.** Five
  skills declared `allowed-tools` with bare `Bash`, `Write` and `Edit`, which Claude
  Code treats as "run without asking for the rest of this turn": any command, any
  file, including the harness settings the permission hook refuses to approve. Each
  skill now pre-approves only the bundled scripts it runs and, where it writes, files
  under `.squad/`. `squad-spawn` pre-approves three scripts (its own, `squad-env`'s
  and `squad-world`'s) and no writes. Anything else reaches you as a normal prompt:
  deleting stale hand-off files before a dispatch, the partner model's `.gitignore`
  line, and every `provision.sh --install` run. That last one is enforced in two
  places: the skills pre-approve only invocations that begin with a `.squad/` path,
  and `provision.sh` now refuses `--install` anywhere but first (exit 2), so a run
  that executes a role's install commands can no longer match the pre-approval.

## [1.2.1] - 2026-11-30

A security release. Update with `/plugin marketplace update cheeky-squad-os`, then
`claude plugin update cheeky-squad-os@cheeky-squad-os`.

### Security

- **A receipt can no longer claim files outside the squad's namespace.** A receipt is
  read back from the export target, so it is untrusted input. Before this, a hand-edited
  `project` or `user` receipt that listed any existing file with its current hash (a
  `.zshrc` under home, source code in a repository) put that file in the uninstall and
  re-export delete plan. `plan_export`, `plan_uninstall_export`, and
  `validate_installed_export` now reject any receipt path that is not namespaced for the
  squad, with the same check generated output already passed for `user`; `project`
  output is now held to it as well. Skill directories must carry their kind marker
  (`<namespace>-role-` or `<namespace>-squad-dispatch`), so a receipt cannot claim a
  squad whose namespace merely extends its own. `plugin` receipts are unchanged: that target is a
  dedicated directory.
- **The permission hook never auto-approves agent-control files.** A role scoped `**`
  was auto-approved to write `.claude/settings.json`, another role's
  `.claude/agents/*.md`, `.git/hooks/*`, `.mcp.json`, `CLAUDE.md`, and CI workflows:
  only `.squad/` was reserved. `hooks/permission-request.sh` now defers, on both the
  Edit/Write and the scaffolding-Bash surfaces, when any segment of the path is one of:
  `.git`, `.gitmodules`, `.githooks`, `.husky`, `.pre-commit-config.yaml`,
  `lefthook.yml`, `.github`, `.gitlab-ci.yml`, `.circleci`, `.claude`, `.codex`,
  `.agents`, `.gemini`, `.cursor`, `.vscode`, `.claude-plugin`, `.codex-plugin`,
  `.mcp.json`, `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, `AGENTS.override.md`,
  `GEMINI.md`. Work product inside a role worktree (`.claude/worktrees/<role>/`) is
  judged by its path inside the worktree and still auto-approves. Deferring prompts the
  human; nothing is denied. Build files such as `package.json` are not on the list.
- **The `.squad/` reservation no longer depends on spelling.** On a case-insensitive
  disk (the macOS default) `.Squad/verification.md` and `.ſquad/verification.md`
  (U+017F) are the reserved file, but the hook matched the exact spelling only, so a
  broad-scope role was auto-approved to overwrite it. Any other casing of `.squad` now
  defers. A path with a non-ASCII byte is folded (U+017F, U+212A), stripped of
  zero-width and other non-ASCII bytes, and checked again against the reserved and
  control names; a dot-segment with a non-ASCII byte always defers.

### Fixed

- **Re-export no longer orphans a modified file.** When a receipt-owned file had been
  edited and was no longer generated (its role was deactivated, for example), the plan
  succeeded, left the file on disk, and dropped it from the new receipt, so no later
  uninstall could find it. The plan now stops with "receipt-owned file was modified and
  cannot be deleted", as `docs/portability.md` already promised, and says how to
  proceed: restore the exported content or delete the file, then plan again.
- **`spawn.sh` no longer resets an existing role branch.** `git worktree add -B` moved
  `squad-<role>` to HEAD even when the branch held commits HEAD did not have, discarding
  a teammate's work. Such a branch is now attached as it stands and reported with
  `"branch_state": "kept"`; a branch with nothing unmerged still starts from HEAD and is
  reported as `"advanced"`, so an existing branch is never described as `"new"`.
  The check uses the full ref, so a tag of the same name cannot hide the commits, and a
  failed `git worktree add` now reports git's own error.

- **The workflow template's syntax gate matches the Workflow runtime.** `node --check`
  treats the template as an ES module and, on newer Node releases, rejects its
  top-level `return`, which the Workflow runtime allows. CI now runs
  `tests/workflow-syntax.sh`, which parses the body as an async function.

## [1.2.0] - 2026-08-15

The apprenticeship release. A squad no longer has to build every role's competence
from priors alone, and it no longer has to grow without bound to cover a goal. Five
seats, a researched skill, and a card that shows what's actually running — three
disciplines, one release.

### Added

- **A five-seat cap (hard rule #16).** A squad holds at most five active roles
  (`active: true`); deactivated roles don't count. Enforced at three points:
  `squad-onboard` consolidates a >5-workstream decomposition into ≤5 roles before
  proposing them ("a squad that needs a sixth seat needs a better decomposition, not
  a bigger roster"); `squad-role`'s preflight refuses to start Q1 — and refuses the
  "generate another role?" loop-back — once the active count hits 5; `squad-roster`'s
  Add operation is the last line of defense, refusing any write that would push the
  active count to 6. `MAX_ACTIVE_ROLES = 5` and `Roster.active_roles()` land in
  `contracts.py`; no `maxItems` in the schema, because a legacy squad already over the
  cap when this rule shipped is grandfathered — it keeps running, but gains no new
  seats until it drops back under 5.

- **Per-role skill onboarding.** A role now carries `onboarded_skills` — an optional,
  roster-v2-only array recording external, open-source skill files it researched,
  adapted, and had approved. `squad-role`'s new Q8 checks a curated source list
  (`anthropics/skills`, `addyosmani/agent-skills`, `msitarzewski/agency-agents`,
  `obra/superpowers`, then a domain-specific search) before authoring anything
  original — *don't reinvent the wheel; find it, onboard it, improve it, keep
  attribution.* Proposals mirror the research verb's Gate 1 UX (`go` / `skip` / edit
  in the same reply). Approval defaults to asking per skill; auto-approval fires only
  through two channels the human set up in advance — a standing constraint in
  `.squad/partner.md`, or `skill_onboarding: auto` in the squad's own `.squad/goal.md`
  frontmatter — never inferred mid-flow. An onboarded skill's rewritten SKILL.md lands
  at `.squad/skills/<role-id>/<skill-name>/SKILL.md` with a `Source:` attribution
  line; `squad-spawn` bakes a `# Your onboarded skills` section into the role's spawn
  prompt whenever it has any, with the same absence contract as every other
  conditional spawn-prompt section. Both Claude and Codex adapters render the manifest
  in their generated agent files. This feature mints no new hard rule — same
  reasoning the research verb already established.

- **Execution skills, declared capability gaps, provenance, and refresh.** Builder
  feedback closed a gap in the above: a role can research great frameworks
  (`kind: knowledge`) and still be unable to actually operate its platform. Q8 now
  runs two research dimensions, always both — knowledge (frameworks/logic) and
  execution (official APIs, MCP servers, CLIs, bulk/export mechanics, platform docs) —
  and labels every proposed skill `(knowledge)`/`(execution)`. A role whose purpose
  names a platform it must operate can no longer close Q8 with zero execution skills
  silently: either one gets onboarded, or the gap is *declared* — a
  `## Declared capability gaps` section on the role's role-goal file plus a proposal
  routed through `squad-env`'s existing `global_needs` contain/propose channel, never a
  second mechanism. Every onboarded skill now ends with a mandatory
  `## Provenance & limits` block (sources searched, including no-matches; intake date;
  known limits; a standing line that a better way is assumed to exist) —
  `squad-roster`'s Add operation refuses to register a skill whose file lacks it, the
  same failure shape as an ID collision. A role's spawn prompt and its generated agent
  file both carry a standing step-further check — *"could one more research step find
  a better way than my onboarded method?"* — wired into the existing engagement record
  (hard rule #11), never a new artifact: one cheap step if yes, recorded either way,
  never a spiral. `squad-roster` gains a **Refresh skills** operation: re-runs a role's
  Q8 research against its existing onboarded set, diffs it (better source found,
  source updated, limit resolved, gap closed), and proposes upgrades through the same
  approval gate as first onboarding — worth running on an Evergreen/Multi-use squad's
  cadence, or whenever a declared gap might have closed. None of this mints a new hard
  rule either — same reasoning as the base feature.

- **The squad card.** After every structural change — a goal written, a role added or
  removed, a skill onboarded — `squad-onboard` and `squad-role` now print a compact,
  plain-language summary: the goal in one line, `Seats: N/5`, and one row per role
  (name, purpose, onboarded-skill count). `squad-roster`'s Deactivate-or-remove
  operation gains a matching blast-radius line before confirming — what the removal
  orphans. No internal jargon; this is the "show, don't narrate" lesson, applied by
  default. Mints no new hard rule either.

### Security

These fixes merged between 1.1.0 and 1.2.0 and first shipped in 1.2.0. They were
missing from these notes when 1.2.0 was cut.

- **Provisioning no longer word-splits or glob-expands a roster-controlled path
  (#22).** `provision.sh` ran `cp -R $FROM` and `ln -s $FROM` unquoted, so a
  `context.source` from the roster could inject arguments at execution time. Sources
  are now quoted, `--`-terminated, resolved against the project root, and rejected when
  they look like an option, contain a glob, or pass through a symlink.
- **The permission hook defers on glob metacharacters in a Bash operand (#22).** A
  textual `*` passed the workspace-prefix check and could expand to a symlink outside
  the workspace.
- **Hooks validate the whole manifest before enabling Claude runtime behavior (#22).**
  `session-start.sh` and `user-prompt-submit.sh` checked only `schema_version`,
  `runtime_owner`, and `providers`; they now apply the permission hook's strict
  validation, with `squad.id` bounded to 63 characters.
- **An unrecognized roster `schema_version` is rejected (#22)** instead of being read as
  a legacy roster. Generated Claude agents resolve their goal from the vendored
  snapshot and stop rather than fall back to a live `.squad/goal.md`.

### Fixed

- **`squad-verify` counts each owned file once and honors v2 exclusions (#21).**
  `verify.sh` summed matches per include glob, so overlapping includes double-counted a
  role's deliverables, and `file_ownership.exclude` was never consulted.

### Known limitations

- **Skill payload vendoring is out of scope.** `onboarded_skills` manifest entries
  (name, source, local path, purpose, approval mode/timestamp) are part of the
  portable contract and export with the roster. The skill *payload* — the actual
  bytes under `.squad/skills/**` — is not vendored into export packages yet; an
  exported squad's onboarded-skill references currently point at paths the export
  doesn't carry. Tracked as a follow-up in `docs/ROADMAP.md`.

## [1.1.0] - 2026-08-08

The portability release. A squad can now be compiled as an immutable, self-contained
snapshot for Claude Code, Codex, or both without changing its execution cadence or
keeping this generator installed.

### Added

- `.squad/manifest.json` schema v2, recording namespaced squad identity, execution mode,
  export destination, selected providers, one runtime owner, and export version.
- A provider-neutral roster v2 with purpose, discovery description, file ownership,
  capabilities, reasoning profile/effort, environment, and optional provider overrides.
- Frozen Python contracts, deterministic in-memory legacy migration, content-addressed
  export plans, and JSON Schemas/golden fixtures.
- Claude compiler for namespaced Markdown agents and self-contained generated plugins.
  Shared lifecycle hooks are included only when Claude is the selected runtime owner.
- Codex compiler for project/user TOML agents, repo-local skills, and native standalone
  plugins with prompt-baked roles plus a valid, nested local-marketplace install surface.
- `squad-export plan|apply|validate|uninstall` and the `export` verb on the existing
  `squad-roster` lifecycle skill.
- Four destinations: session-only prompt baking, repository-local project discovery,
  explicitly confirmed namespaced user discovery, and creator-selected standalone
  plugin generation.
- Receipt-owned re-export/uninstall, hash validation, atomic apply/rollback, collision
  detection, path/symlink/root/home boundaries, and private/live-state exclusions.
- macOS and Ubuntu validation, provider golden parsing, JSON Schema/TOML validation,
  version consistency, secret scanning, and fresh-home generated-package coverage.

### Changed

- Execution cadence (`one-time`, `multi-use`, `evergreen`) is explicitly independent
  from destination (`session`, `project`, `user`, `plugin`).
- Claude and Codex are first-class outputs by default; creators may still select one.
- Generated outputs are immutable vendored snapshots until explicit re-export.
- Existing Claude rosters remain compatible through pure migration. No existing squad
  is rewritten, relocated, or renamed without a complete preview and matching
  confirmation.

### Security and compatibility

- User scope is never the default and requires a second global-write confirmation.
- Plugin generation never installs, enables, publishes, or submits the result.
- `.squad/partner.md`, `.env*`, workspaces, engagement/hand-off records, secrets, and
  other live/private state are excluded by default.
- Codex v1 file ownership is **instructional**, while generated sandbox settings are
  enforced by the active Codex runtime. Mutating Codex roles dispatch sequentially;
  this release does not register or claim a Codex file-scope blocking hook.
- macOS and Linux are supported. Windows remains unsupported while runtime components
  depend on Bash.

## [1.0.0] - 2026-07-30

The partnership release. v0.x wrote the squad's obligations to the goal — bespoke
roles, scoped responsibilities, structured hand-offs, a verified Definition of done.
v1.0 writes the obligations the human and the squad owe *each other*, and for the
first time, one rule binds the human, not the squad.

**Five hard rules, each with a shipped mechanism:**

| Rule | Law | Mechanism |
| --- | --- | --- |
| **#11** | Autonomy is purchased with intent. | `.squad/role-plan-<role>.md`, the engagement record |
| **#12** | Told, not inferred. | `.squad/partner.md`, written only by `squad-partner` |
| **#13** | A belief with no source is a rumor. | `.squad/world/claims-<owner>.md`, parsed by `world.sh` |
| **#14** | Stopping well is a deliverable. | `## Stop conditions` + `status: escalated` engagement records |
| **#15** | The human meets the same evidence bar. | `PASS (attested)` in `.squad/verification.md` |

Two new skills — `squad-world` (shared world model + guided research) and
`squad-partner` (the partner model) — take skills 7 → 9. Templates 7 → 10
(`role-plan.md`, `partner.md`, `world-claims.md` are new). Hooks hold at 3.
`bats` grows 79 → 238 across 6 suites (up from 4 suites at 0.4.1); CI grows
from 3 checks to 5 (mermaid-lint and `node --check` on the workflow template
are new).

**Four defects in previously-shipped code**, found and closed before this release:

- the `.squad/` reservation's forgery hole, reopened by a `./` path prefix, plus its
  two follow-on paths — the scaffolding-Bash surface never consulting the
  reservation at all, and a legitimate human ruling silently ignored when recorded
  in canonical (indented) YAML;
- worktree-isolated roles losing auto-approval entirely when `$CLAUDE_PROJECT_DIR`
  pointed at the main checkout instead of the worktree holding `.squad/`;
- four mermaid `sequenceDiagram` blocks (`ARCHITECTURE.md`, `LOGIC.md`,
  `LOGIC.local.md`, `docs/workflows-runtime-reference.md`) that had never
  rendered on GitHub, now guarded by `tests/mermaid-lint.sh` in CI;
- `templates/squad-dispatch.workflow.js`, shipped JavaScript CI never
  syntax-checked, now gated by `node --check`.

One novelty claim, hedged: to the best of a search at the time of writing, no
other agent-orchestration framework ships the Collins et al. (arXiv:2408.03943)
desiderata as working infrastructure rather than as a citation. Search coverage
is not proof, and we did not attempt an exhaustive one.

### Added

- **Hard rule #11 — plan before act. The engagement record.** A role now publishes `.squad/role-plan-<role>.md` — its read of the task, its intended approach, the exact deliverables it will produce, and its assumptions — **before its first write to anything else**. Until that record exists, the `PermissionRequest` hook defers the role's in-scope Edit/Write, its in-sandbox Bash, and its hand-off outbox. It never denies: a role that declines to declare gets exactly the behavior an out-of-scope write got before, so no roster needs migrating. The record's own path is granted unconditionally — a role cannot publish its plan if publishing the plan required a plan. *Autonomy is purchased with intent.*

  **Uncertainty is graded by evidence class, never by number.** A role cannot derive "73% confident", so a number would be theatre. Every assumption carries one of four grades and each owes something: `[confirmed]` names the file, command, or URL that proves it · `[reported]` names the source · `[inferred]` says how · `[assumed]` names what breaks, as `if wrong → <deliverable or Definition-of-done signal>`. That last clause is load-bearing: **`squad-verify` refuses to PASS a Definition-of-done signal resting on the same role's `[assumed]` bullet** — it is at most NEEDS-HUMAN, with the guess quoted verbatim. Naming the blast radius is what makes a guess reviewable instead of invisible.

  `squad-spawn` bakes the record as Step 0 of every dispatch (all three modes, the fallback path, and the workflow path), clears the records of **only the roles it is dispatching**, and its synthesis diffs declared-versus-produced. `squad-verify` gains a `## Process` section — evidence about *how* the work was done, not only what it produced. `spawn.sh collect` brings records back from worktree-isolated roles, since a gitignored record is never carried by a merge.

- **Hard rules #14 and #15 — declared bounds, and the evidence bar the human meets too.** Every role now declares 2–4 `## Stop conditions` in its role goal, derived by `squad-role` from purpose, tools, and the squad goal's `Out of scope` — **no new question is added to the flow**. Each bullet carries exactly one of two verbs: `needs:` is a precondition (`squad-spawn`'s dispatch triage probes what it can, informationally — it never gates), `stop:` is a mid-run bound the role **self-polices**; nothing external monitors it, and the docs say so. A fired `stop:` bound ends the run with `status: escalated` and `fired: <the bullet, verbatim>` on the engagement record, plus three hand-back sections — `## What happened`, `## State of the work`, `## What would unblock`. *Stopping well is a deliverable.*

  **An open escalation blocks a `met` verdict**, and only the human's recorded ruling closes one. `verify.sh` computes `escalations_open` mechanically, as a set difference over two inputs neither of which a role controls: the `status: escalated` records, minus the roles named in `.squad/verification.md`'s `resolved_escalations`. A NEEDS-HUMAN row or an open escalation converts to PASS only against a stated what-you-checked / what-you-found, recorded verbatim with attribution and date and marked `PASS (attested)` — permanently distinct from machine-verified truth. A bare assertion earns exactly one push-back, then goes on the record anyway: **the human is never blocked, they are put on the record.** This is the first rule in the repo's history that binds the human rather than the squad.

  **The load-bearing invariant: a role can never mint the human's ruling.** The engagement record's status enum stops at `active | amended | escalated` — there is no `resolved` status and no `resolution:` field anywhere a role writes, on any dispatch path. Stated honestly and not papered over: a role *can* flip its own `escalated` back to `active`, which is behaviorally identical to never having stopped — the acknowledged aspirational half of #14. What it cannot do is manufacture the ruling.

  Numbering is append-only: **#12 was deliberately left unused** when these two shipped, and documented nowhere as existing. It is filled in this same release — see "Hard rule #12" below.

- **Hard rule #13 — a belief with no source is a rumor. The shared world model.** `goal.md` is a shared *task* representation; there was no shared *domain* representation. Roles rediscovered the same facts and — worse — could hold silently contradictory beliefs with nothing in the system able to notice. Now every role has a belief ledger at `.squad/world/claims-<role>.md`, granted **positionally** from its own `agent_type` exactly as its engagement record and hand-off outbox are. Each belief carries `Claim`, `Source`, `Grade`, `Observed` — `Grade` reusing hard rule #11's four evidence classes, one vocabulary across the plugin, never a number.

  **The guarantee is a parser, not a request.** A block missing any required field, or carrying an off-vocabulary `Grade`, is invalid: it is counted, named with what it is missing, and **excluded from every projection — it never reaches a prompt**. `skills/squad-world/scripts/world.sh` is that parser (read-only, jq/awk, JSON lines — `verify.sh`'s established pattern). Asking roles in prose to source their claims would have been the aspirational half only; this rule has no aspirational half.

  **`disputed` is derived, never writable.** Two `live` blocks under one key from *different* owners **are** the dispute — no one writes the word, and nothing resolves it. Not averaged, not latest-wins, not by owner priority. The human adjudicates by hand in `claims-user.md`, and the losing block is edited to `Status: superseded` **in place, never deleted**, so the ledger records who thought what and when they found out otherwise.

  **Ownership cannot be forged, including by a role named `user`.** The `PermissionRequest` hook derives the grant and refuses the reserved owner names `user` and `research` unconditionally — otherwise a role merely *named* `user` would be handed the file the human's rulings live in and could mint the adjudication that settles a contested belief. Role names come from a hand-edited roster; nothing else would have caught it.

  **The projection is bounded by the script, not by hope.** `world.sh --index` performs the projection itself — capped (default 50), 80-**byte**-truncated recency-ordered lines (a byte cap so it is identical at every locale, and the cut never splits a UTF-8 character), full untruncated blocks for up to 5 disputed keys, explicit `+N more on disk` / `+K more disputed` tails, and the invalid count on its own line. `squad-spawn` and the workflow dispatch template bake that stdout **verbatim**; neither reformats it. A disagreement is never summarized to one line, because a one-line summary is how a disagreement gets missed.

  **Conflicts route, they do not gate.** `verify.sh` re-derives `world_conflicts` itself and `squad-verify` reports it — but unlike `escalations_open` (#14) it never blocks a `met` verdict. #13 is a shared domain representation, not a declared bound.

  Committed and **never cleared on dispatch** — accumulating is the point — and parked/restored wholesale with the squad by `squad-goal`, which never merges two squads' ledgers. `spawn.sh collect` brings a worktree-isolated role's claims file back alongside its engagement record. Stated as non-goals, not omissions: **no TTL**, **no semantic contradiction detection** (only identically keyed live blocks are ever compared — two roles can contradict each other in different words and nothing notices), **no auto-resolution ever**, **no cross-squad merge**, and grades that are **self-reported** — nothing can verify a `Source:` line tells the truth.

- **Hard rule #12 — told, not inferred. The partner model.** The plugin had **zero** representation of the human operating it: every role treated every human identically — same explanation depth, same things settled silently, same things surfaced. This is the last of the paper's four desiderata (§2.3 desideratum 1, *"You understand me"*) and the only one that had no mechanism at all. It now has one artifact, `.squad/partner.md`, and a ninth skill, `squad-partner`, that is its **only writer anywhere in the plugin**.

  **The name is the mechanism.** `.squad/partner.md` contains only statements the human confirmed **in the same turn they were written** — `create` prints the final body verbatim and writes only what the human affirms in that reply; `update` diffs before it writes; `delete` requires the literal phrase `yes, delete`. Nothing in the plugin observes, infers, or accumulates a fact about the human into it: not from how they have been working, not from a pattern across turns, not from a mid-run contradiction. When a run visibly contradicts the file, `squad-spawn`'s synthesis **suggests `squad-partner update`** and never writes — a partner model assembled by inference is a dossier; this one is a brief the human dictates.

  **Three sections, each earning its place by changing what a role does.** *Decide vs. ask* changes what gets surfaced instead of silently settled (and carries the attention lines — "batch questions, one block per session" — plus a deadline tie-break). *Standing constraints* bind every squad in the project the way `goal.md` binds one squad; `squad-onboard` pre-populates a new goal's Out of scope from them, and `squad-role` turns "always ask first" items into `stop:` bullets (never `needs:` — an ask-first item is a mid-run bound, not a precondition), sparingly: a promoted item **ends the run** under #14, while every other ask-first item a role hits is surfaced with the rest of the work carried on. *Beliefs to check* turns the human's own assumptions into work: a role that touches one reports **confirmed / contradicted / could not test**. Two sections were cut on purpose and are documented as cut — `Expertise` (self-graded, never checked against a consequence) and a standalone `Attention budget` (over-structure; its two load-bearing lines live inside Decide vs. ask).

  **Privacy is a default offer, not a mechanism, and the docs say so in those words.** This is a model of a person living in a git repo, and §5.3 of the source paper flags such models as dual-use. `create` proposes the file write and the project's `.gitignore` line as **one write set**: accepting the default keeps it out of git, declining the ignore half is an explicit, informed opt-in to committing it. Nothing enforces either outcome, and no document in this repo says the file "is private."

  **The hook needed no change — and that was verified by running it, not by reading it.** `.squad/partner.md` fell under the `.squad/` structural reservation the moment it shipped (v0.4.1), so a `**`-scoped role, the `./` and `//` spellings, an absolute path, the in-sandbox Bash surface (`cp`/`touch`/`ln`/`mkdir`), a main-session call carrying no `agent_type`, and a role literally *named* `partner` all defer to the human today, with controls proving the same hook still auto-approves ordinary in-scope writes. **Zero lines changed in `hooks/permission-request.sh`.**

  **Two read channels, one absence contract.** `session-start.sh` appends the file immediately after the goal — the goal always comes first — behind a bare `[ -s ]` gate; `squad-spawn` and `templates/squad-dispatch.workflow.js` **bake** the full body plus a binding block into every spawn prompt (hard rule #4), because the gitignored-by-default file is typically absent inside a worktree. No file, or an empty one, means byte-identical `SessionStart` output, byte-identical spawn prompts, and a byte-identical `verification.md` — pinned by 8 new `tests/session-start.bats` cases plus 4 in `tests/spawn.bats` that render the workflow template's prompt for real (a `node --check` proves the file parses, never that `args.partner` reaches a role), and confirmed by diffing this build's `SessionStart` output, workflow spawn prompt, and `verify.sh` output against `main`'s. On the workflow path, where every agent runs under `acceptEdits` and the reservation is inert, the prompt states out loud that no role may write the file.

  **The partnership receipt completes.** `squad-spawn`'s closing counter — `N [assumed] bullets quoted, K blocking a PASS · N escalations · N ask-first decisions surfaced instead of auto-decided` — no longer carries a placeholder for a system that doesn't exist. It is still emitted only when at least one count is non-zero. Stated as limits, not omissions: **no CI lint** for a file no machine parses (the roster lint guards a hook; this would guard nothing), **nothing verifies currency** — no statement in the file expires until a role checks it or the human runs `update` — and **completeness is bounded by what the human chose to say**, since `create` asks at most three skippable questions on purpose. `squad-onboard`'s **one mandatory question stays one**: the partner-model offer rides the closing message and is skipped entirely when a file already exists.

- **Guided domain research — the squad looks before it guesses.** `squad-onboard` went goal → decompose → propose roles, and the middle step ran entirely on model priors. For an unfamiliar tool, a specific brand, a niche regulation, a bespoke codebase, or anything past the training cutoff, the decomposition was a guess wearing a decomposition's costume — and nothing downstream caught it, because `squad-verify` checks the goal's Definition of done, never whether the *workstreams* were the right ones. There is now an optional pass of real domain research between the two, behind two human gates.

  **It ships as a fifth verb on `squad-world`, not a skill of its own** — the criterion `CONTRIBUTING.md` states is *a new skill only when the human authors the artifact*, and a finding's content originates in the world (a URL, a tool read, a file); the human *gates* it, and gating is not authorship. Research added **zero** skills. **Zero new files, zero new templates, zero new hard rules** — the same `.squad/world/claims-<owner>.md` schema, in the same ledger, read by the same parser.

  **Both gates are the human's, and neither is a rubber stamp.** Gate 1 is the plan: 3–6 questions derived from the goal just confirmed, each shown with the source class that would answer it and a visibly absent class annotated inline, cost printed at the offer. Gate 2 is the findings, shown as **full belief blocks** — the human ratifies exact text, not a summary — and one reply may rewrite a claim, downgrade a grade, drop a finding, answer an open question, or discard everything. Upgrading *to* `confirmed` is refused unless the human supplies the proving locator: the glossary binds them too. Skipping either is one word, and a squad that skips is byte-identical to one running a version of the plugin that never shipped this.

  **Rule #13 under its heaviest load, made structural.** `claims-research.md` is the single most tempting place in this plugin to write an ungrounded claim, so `world.sh` now carries a **per-owner grade ceiling**: a block there graded `inferred` or `assumed` is invalid, reason `research_grade_ceiling` — deliberately distinct from `bad_grade`, because the grade is on-vocabulary and simply too weak for this one owner. Research may assert only `confirmed` or `reported`. This is the one deliberate research fingerprint in shipped script code, chosen over a sentence in a skill body, because guarding the plugin's most tempting rumor path with an instruction is exactly what this repo says it does not do. `claims-user.md` has no ceiling and never will — the human may assert an inference; it is their prerogative and their name is on it.

  **A contradiction with the goal stops the run** (R2). Four triggers, all against text *quoted from* `.squad/goal.md`: a Definition-of-done signal made already-true, impossible, or unmeasurable; a falsified premise in the outcome; something the goal lists as Out of scope; a deadline or quality bar shown unachievable as written. It does not fire on merely-harder, and **no quoted goal line means no stop**. When it fires it is the only thing on screen and Gate 2 is unreachable until ruled — amend (through `squad-goal`, never automatically: hard rule #1 makes the goal binding), reject with the ruling recorded, proceed on the record, or stop. **Labelled honestly as an instruction, not a mechanism** — nothing enforces it but the skill body.

  **Findings change the team, or the docs say they didn't.** Citations alone are decoration, so three mechanisms close the loop: **rewrite rules** (*already exists* removes a workstream · *changed or broke* inserts a precursor · a *weight* finding reorders), **the delta line** printed at the decomposition confirm the human already gives, with uncited workstreams marked `(from priors)` — and, in `squad-role`, **belief-derived bounds**: a `confirmed` finding that constrains a role becomes a binding `stop:` bullet citing its belief key (#14), and a question research came back **unanswered** on becomes a `needs:` bullet that `squad-spawn`'s triage surfaces to the human as `starts: YOU` rather than swallowing as non-checkable. A `reported` finding earns no bound — the human downgraded it precisely because it wasn't strong enough to bind.

  **Four source classes, each degrading independently and honestly:** no network ⇒ the question is **skipped**, never guessed · no connector ⇒ **unresearchable**, never inferred · a question no available source can answer is **unanswered**, never backfilled with an `inferred` claim wearing a finding's clothes. Fan-out is bounded at ≤4 concurrent. Stated as non-goals: not a general-purpose research agent, no standing monitoring, no research without an approved goal, no autonomous re-run, no crawling beyond the approved plan. And stated as a limit nothing can fix: **research cannot know what it did not think to ask** — unlike `unanswered`, an unasked question leaves no trace to notice it is missing.

  Attended beats go from 6 to 7 when research is skipped and 8 when it is accepted; every available compression is already spent, and `squad-onboard` refuses to add another.

### Fixed

- **The two belief parsers disagreed about what "valid" means, and manufactured a dispute that did not exist.** `verify.sh` re-derives `world_conflicts` independently of `world.sh` — deliberately, so the number is worth having — but it did not apply the new per-owner research grade ceiling. On the same ledger, `world.sh` reported `conflicts: 0` (the research block graded `inferred` is invalid and excluded from existence) while `verify.sh` reported `world_conflicts: 1`, counting that same block as a live claimant. `squad-verify` therefore sent the human to adjudicate a dispute `squad-world` would not show them. `parse_claims_file` now takes the owner as an argument — validity is not owner-independent — and applies the identical rule; five bats cases pin both the ceiling and, just as importantly, its *limits*: a `reported` research block still counts, and `claims-user.md` and an ordinary role's `inferred` block both still count, because neither has a ceiling.

- **`.squad/goal.md` was written too late for anything mechanical to use it.** `squad-onboard` saved the goal at the *end* of its flow, but hard rule #4 bakes that file into every dispatch, the research verb's contradiction stop must quote a line **from the file** (no quoted line, no stop — so an unwritten goal silently disabled the stop outright), the stop's amend option routes to `squad-goal`'s **replace** path, which needs a file to replace, and `squad-role` reads it at preflight. The write now happens at Step 3, as soon as the outcome is confirmed and the mode inferred — a file write, not a question, so the beat count is unchanged.

- **The `.squad/` reservation was defeated by a `./` prefix.** `hooks/permission-request.sh` enforced the reservation with a textual prefix test that recognized exactly one spelling. `./.squad/verification.md`, `.//.squad/…`, and absolute paths containing `/./` or `//` all name the same file as `.squad/verification.md`, but missed the test, fell through to `file_scope`, and were auto-approved for any role scoped `**`. That is the v0.4.1 forgery hole reopened by two characters — and the file it reached is the one the human's ruling lives in, so a role could have cleared its own escalation and unblocked a `met` verdict (hard rules #10, #14). Paths are now normalized before any containment test: `//`, `/./`, and a leading `./` are collapsed; `..` is still never resolved, only rejected.

- **The scaffolding-Bash surface never consulted the reservation at all.** That surface tested operands against the role's `environment.workspace` prefix alone, bypassing `squad_grant`. A roster declaring `workspace: ".squad"` therefore made every reserved path a sandbox path on that surface: `cp forged.md .squad/verification.md`, `ln -f`, and `touch` over `verification.md`, `goal.md`, `roster.json`, and another role's engagement record were all auto-approved — while the *identical* Edit/Write was correctly deferred, as it has been since v0.4.1. `.squad/` operands now take the same `squad_grant` decision on both surfaces. A role's own record, own outbox, and ordinary nested sandboxes are unaffected.

- **A recorded human ruling was silently ignored when written in canonical YAML.** `verify.sh`'s `resolved_escalations` parser required the block-style dash at column 0, so the two-space-indented list that `templates/verification.md` and `examples/klaviyo-audit.md` both document never matched. The subtraction found nothing to subtract, `escalations_open` stayed above zero forever, and `met` became unreachable no matter what the human ruled. Indentation is now accepted; flow style still is too.

- **Four mermaid diagrams had never rendered.** `ARCHITECTURE.md`'s dispatch sequence diagram, the end-to-end sequence diagrams in `LOGIC.md` and `LOGIC.local.md`, and the dispatch hand-off diagram in `docs/workflows-runtime-reference.md` failed to parse on GitHub, for two separate reasons — both found by actually rendering every block rather than reading them:
  - a **`;` inside a sequence message** is a mermaid *statement separator*, so the message truncated mid-sentence and the remainder parsed as a bare statement;
  - **`&lt;`/`&gt;` entities break the sequence parser.** This is the exact opposite of the flowchart rule — in a flowchart node label you *must* escape angle brackets, and this repo had correctly learned that, then applied it one block over where it is a bug.

  `tests/mermaid-lint.sh` now guards both classes in CI. Structural rather than a real render: CI here is shellcheck + bats and finishes in ~25s, and pulling Chromium in would cost minutes for a class of bug this catches for free.

- **`templates/squad-dispatch.workflow.js` was never syntax-checked.** It ships as JavaScript, so a syntax error would have surfaced only at dispatch time. CI now runs `node --check` on it, and shellcheck's glob covers `tests/*.sh` so the new linter lints itself.

- **Worktree-isolated roles could lose auto-approval entirely.** The hook resolved both the roster and its containment root from `$CLAUDE_PROJECT_DIR`. For a role running under `isolation: worktree` (hard rule #7), that variable may point at the main checkout while the role's `.squad/` lives in the worktree — in which case the hook found no roster, deferred every write, and additionally rejected absolute worktree paths as outside the project. It now resolves to whichever of `$CLAUDE_PROJECT_DIR` or the hook input's `cwd` actually holds `.squad/roster.json`, and defers exactly as before when neither does.

### Changed

- **Runtime truth sync.** v0.4.0's docs were written 2026-06-10 and several claims had gone stale. Re-verified against live documentation on 2026-07-29 and corrected across `ARCHITECTURE.md`, `LOGIC.md`, `README.md`, `CONTRIBUTING.md`, `docs/workflows-runtime-reference.md`, `commands/squad-workflow.md`, the skills, the templates, and the examples:
  - **Role `model` values** — the documented set is now `sonnet | opus | haiku | fable | inherit`, or a full model ID (e.g. `claude-opus-5`). The repo's `sonnet | opus | haiku | inherit` was wrong twice: it omitted the `fable` alias and it omitted full IDs.
  - **Role `effort`** — subagent frontmatter now supports a per-role reasoning-effort tier (`low`/`medium`/`high`/`xhigh`/`max`, availability gated by model). `squad-role` asks for it only when it would change something, `templates/role-definition.md` renders it, and `roster.json` records it. **Optional everywhere** — a role with no `effort` is valid and behaves exactly as before.
  - **Dynamic Workflows** are no longer a research preview: v2.1.154+, on all paid plans, with Anthropic API access, and on Amazon Bedrock, Google Cloud's Agent Platform and Microsoft Foundry (on Pro, enabled from `/config`). Still org-disablable; the graceful fallback is unchanged. The runtime reference gains the current `agent()` option surface, the concurrency and total-agent limits, corrected resume semantics, and confirmation that workflow nesting exists at exactly one level.
  - **`isolation: worktree`** — noted that the platform now *enforces* worktree containment (v2.1.203/2.1.216) rather than relying on the subagent's cooperation, which is hard rule #7 getting a real backstop.
  - **Agent Teams remains experimental and env-gated** — unchanged, and deliberately not "modernized". What is new is a documented trap: a role's own `hooks:` frontmatter does **not** fire when that role runs as a teammate, so enforcement must live in the plugin's project-level hooks (which do fire, because a teammate is a full session). A teammate also inherits the lead's `effort`, not the role file's.

- **`acceptEdits` on the workflow path — honesty fix.** `commands/squad-workflow.md` and `skills/squad-spawn/SKILL.md` asserted that workflow subagents "bypass the `PermissionRequest` file-scope hook". Whether the hook never fires there, or fires and is overridden by `acceptEdits`, is not established — so both now state only what is certain: workflow subagents run in `acceptEdits`, their file edits are auto-approved, and **a role's writes are therefore not gated by its `file_scope` on that path**. The compensating design (fan out read/analyze roles; keep code-mutating roles on the hook-gated `squad-spawn` path) is unchanged.

- **CI runs `bats tests/*.bats`** instead of an explicit four-file list, so a new suite can never be silently unwired by someone forgetting to register it.

### Fixed

- **`squad-roster` rejected valid roles.** Roster validation required `model` to be one of `sonnet`/`opus`/`haiku`/`inherit`, so a role using the `fable` alias or a full model ID failed audit. It now accepts the documented set, plus an optional `effort` value.

### Removed

- **`.squad/features/*`** — reserved in v0.1.0, never defined, never used. Retired rather than carried forward undefined.

## [0.4.1] - 2026-07-29

Security release. One hook change, one guarantee restored, no new features.

### Security

- **Squad state was writable by any broadly-scoped role.** `hooks/permission-request.sh` matched every path against the role's `file_scope`, including paths under `.squad/`. A role whose scope was broad — `**`, or `.squad/**` — therefore had its writes to *other roles' state* auto-approved, with no permission prompt: another role's hand-off outbox, another role's `role-goal-*`, `goal.md`, `roster.json`, and `verification.md`.

  Two of this project's stated guarantees were affected. The v0.3.0 note below claims the segment-aware matcher makes forged hand-offs "structurally impossible to auto-approve" — that held only for roles whose `file_scope` happened to be narrow, and is corrected here. And hard rule #10, "synthesis summarizes, verification decides," was defeasible: a broadly-scoped role could write its own `verification.md`.

  **Fixed by the `.squad/` structural reservation.** A path under `.squad/` no longer consults `file_scope` at all. A role is auto-approved for exactly the paths *derived from its own `agent_type`* — its own outbox (`.squad/role-comm-<role>--*`) and its own declared `environment.workspace` — and every other `.squad/` write defers to the human, at any scope. Reserved artifacts (`goal.md`, `roster.json`, `roster.md`, `verification.md`, `role-goal-*`, `role-comm-*`, `role-plan-*`, `world/*`, `squads/*`) are checked *before* the sandbox grant, so a roster that declares a workspace of `.squad/` cannot swallow another role's contract paths either. 14 new bats cases, including a broad-scope (`**`) fixture role that must fail to reach any of it.

  **Honest accounting:** this both widens and narrows. A role now gets its own outbox and sandbox structurally, whether or not they were registered in `file_scope` — two derived, unforgeable paths the hook did not previously grant on its own. Everything else under `.squad/` is narrowed. The old invariant "the hook can only ever remove an auto-approval" no longer holds; the new one is "the hook can only ever grant a role its own state."

  No action is required on upgrade. Rosters that already register `.squad/role-comm-<role>--*` or a `.squad/workspaces/<role>/**` scope keep working unchanged — those grants are now structural rather than declared.

### Fixed

- Version drift: `.claude-plugin/marketplace.json` still advertised `0.1.0` while the plugin manifest was at `0.4.0`. Both now track the release.

## [0.4.0] - 2026-06-10

The lifecycle release: hand-off channel completeness and multi-initiative projects.

### Added

- **Multi-squad via park/switch** — `squad-goal` gains `park`, `switch`, and `list squads`: the active squad's durable state (goal, roster, role-goals, verification, role files) moves to `.squad/squads/<slug>/` and back, so one project can hold several initiatives without concurrent-squad collisions. The active squad always lives at `.squad/` — hooks, scripts, and tests stay single-squad readers with zero changes. `squad-onboard` and `squad-goal`'s replace flow now offer parking instead of destruction.
- **Workflow dispatch carries manifests** — `/squad-workflow` bakes ready hand-off manifests into each role's `args.handoffs`, and `templates/squad-dispatch.workflow.js` renders them as an "Incoming hand-offs" prompt section and instructs roles to publish their own. The workflow path and the direct-`Agent` path now speak the same communication channel.

### Fixed

- **Manifest staleness semantics** — manifests are per-engagement: `squad-spawn` clears leftovers before each fresh dispatch (including every Evergreen iteration) and `/squad-workflow` does the same unless the new `--chain` flag marks the run as a follow-on stage consuming the previous stage's hand-offs. A role can no longer be baked a stale manifest from a completed prior run.

## [0.3.0] - 2026-06-10

The communication release. The last amber pillar of the tagline ("roles, responsibilities, communication, and supervision") — structured worker↔worker hand-offs, implementing the `.squad/role-comm-*` namespace reserved since v0.1.0.

### Added

- **Hand-off manifest channel** — when a role's deliverable is ready for a downstream role, it publishes `.squad/role-comm-<from>--<to>.md` (shape: new `templates/role-comm.md`): frontmatter (`from`/`to`/`created`/`status`), *What's ready* (artifact paths), *How to consume*, *Caveats*. Ephemeral, per-run, gitignored.
- **Outbox scoping** — `squad-role` now always registers `.squad/role-comm-<name>--*` in each role's `file_scope`. Publishing to your own outbox auto-approves; writing another role's outbox defers — the segment-aware glob matcher (v0.2.0) makes forged hand-offs structurally impossible to auto-approve. 2 new bats cases prove it.
  > **Corrected in v0.4.1:** this held only for roles whose `file_scope` was narrow. A role scoped `**` matched another role's outbox and was auto-approved. The guarantee is real as of the `.squad/` structural reservation — see the v0.4.1 security note above.
- **Mode-appropriate delivery** — `squad-spawn` globs `.squad/role-comm-*--<role>.md` before dispatching a downstream role and bakes every `status: ready` manifest into its spawn prompt (subagents can't receive messages mid-run — manifests ride the hard-rule-#4 prompt-baking channel). Multi-use teammates message live via Agent Teams and keep the manifest as the durable record; generated roles get inbox/outbox instructions via `templates/role-definition.md`.

### Changed

- ARCHITECTURE/LOGIC/README/CONTRIBUTING document the channel; template count is now 7; `docs/ROADMAP.md` communication pillar flipped to shipped.

## [0.2.0] - 2026-06-10

The supervision release. The tagline always promised "roles, responsibilities, communication, and supervision" — this version ships the supervision component.

### Added

- **`squad-verify` skill** — the seventh skill, closing the loop after dispatch. Checks every bullet of the goal's `## Definition of done` against the squad's actual deliverables, marks each signal PASS / FAIL / NEEDS-HUMAN (evidence or NEEDS-HUMAN — never a guess), and writes `.squad/verification.md` with a met / partial / unmet verdict. Read-only judging: it never modifies `goal.md` or `roster.json`.
- **`skills/squad-verify/scripts/verify.sh`** — jq-based evidence scaffold emitting JSON lines: one per Definition-of-done signal, one per active role (deliverable counts under `file_scope`, role-goal presence), plus a summary line. Skips YAML frontmatter and HTML comments when parsing the goal.
- **`templates/verification.md`** — the report skeleton (per-signal sections, role-deliverables table, verdict frontmatter).
- **Hard rule #10** — "Synthesis summarizes, verification decides": `.squad/verification.md` is the only authority for declaring the goal met. `squad-spawn`'s per-spawn synthesis and `/squad-workflow`'s digest now end by handing off to `squad-verify`.
- **`tests/verify.bats`** — 14 automated cases covering preflight refusals, Definition-of-done parsing (frontmatter/HTML-comment exclusion), glob scope counting, inactive-role skipping, and JSON-lines validity.
- **CI example-roster schema lint** — every fenced roster JSON block in `examples/*.md` is validated against the canonical `roster.json` schema. Invented keys (`allowed_paths`, `depends_on`, `schema_version`, …) silently disable the permission hook, so they now fail the build.
- **`docs/workflows-runtime-reference.md`** — verified runtime reference for the dynamic-Workflow DSL behind `templates/squad-dispatch.workflow.js`.

### Fixed

- **Permission hook mid-path glob over-approval** — a `file_scope` glob like `data/*` previously matched `data/sub/secret` because bash `[[ == ]]` lets `*` cross `/`. The matcher now requires segment-for-segment matching (`*` never crosses `/`); `prefix/**` remains the way to grant a subtree.
- **Example rosters rewritten to the canonical schema** — all three walkthroughs (`klaviyo-audit`, `landing-page-redesign`, `weekly-competitive-intel`) previously showed invented roster keys and role-frontmatter fields that the hook and spawn path never read. They now match `templates/roster.json` and the subagent frontmatter spec exactly.
- **Docs truth sync** — README's hooks story now matches the shipped hook (in-sandbox scaffolding Bash auto-approves; it is no longer claimed that "Bash always defers"); component counts corrected to 7 skills / 6 templates; `squad-roster` no longer claims the PermissionRequest hook calls it (the hook reads `roster.json` directly); stale "Phase 7" / original-brief references removed; roster schema docs now include the `environment` block.
- **`tests/permission-request.bats`** — allow assertions are now structural (`jq -e '.hookSpecificOutput.decision.behavior == "allow"'`) instead of substring matches; 4 new mid-path glob cases.

## [0.1.0] - 2026-06-08

Initial release: 6 skills (`squad-onboard`, `squad-goal`, `squad-role`, `squad-env`, `squad-spawn`, `squad-roster`), 3 hooks (SessionStart goal injection, UserPromptSubmit goal tagging, PermissionRequest scoped auto-approval), 3 modes (One-time / Multi-use / Evergreen), role environments with sandbox-scoped provisioning, optional dynamic-Workflow dispatch, zero shipped role files.
