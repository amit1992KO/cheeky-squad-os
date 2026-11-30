# Contributing to Squad OS

Contributions must preserve one shared squad contract while keeping provider syntax,
discovery, permissions, and activation honest.

## Repository layout

```text
.claude-plugin/              Claude lifecycle plugin and marketplace manifests
.codex-plugin/               Codex plugin manifest
skills/                      the ten lifecycle skills and the scripts five of them run
commands/                    the squad-workflow command
hooks/                       SessionStart, UserPromptSubmit, PermissionRequest
templates/                   files a squad is created from
schemas/                     manifest, roster, role and export-plan JSON Schemas
src/squad_portability/       the exporter: contracts, migration, plans, receipts
  adapters/                  one module per provider, behind one Protocol and registry
  orca.py                    Orca dispatch plan (not a provider; see docs/orca.md)
tests/python/                contracts, adapters, exporter, receipts, hardening
tests/*.bats                 Bash runtime tests for hooks and skill scripts
tests/fixtures/              canonical contracts and provider goldens
docs/                        design, export guides, decision records (index: docs/README.md)
examples/                    worked squads, one per cadence (index: examples/README.md)
.github/                     CI workflow, issue forms, pull request template
```

The repository root is the plugin root. Claude Code discovers `skills/`, `commands/`
and `hooks/` there, skills read `templates/` by path, and the exporter copies from
those four folders (and `LICENSE`) into a package, so they stay at the top level.

## Architecture rules

### Shared contract, provider-owned syntax

Provider-neutral dataclasses and schemas own purpose, description, ownership,
capabilities, reasoning, environment, and overrides. Each provider adapter owns its
own file formats and mappings. Do not put `.claude`, `.codex`, TOML, or plugin layout
decisions in the neutral contract.

Adapters are pure: they validate inputs and return a deterministic path-to-bytes map.
They do not choose a destination or write to disk.

The engine reaches a provider only through its adapter. `ProviderAdapter`
(`adapters/base.py`) is the whole seam: `supports(destination)`,
`compile(manifest, roster, runtime_files)` returning target-relative paths,
`layout(destination, namespace)` declaring every path the provider may own,
`validate(manifest, files)`, and `activation_notes(manifest)` for a plugin's
`ACTIVATION.md`. `AdapterRegistry` (`adapters/registry.py`) maps each `Provider` to
one adapter; a provider without one, or a destination its adapter does not support,
fails with `ExportError`. Receipt ownership for every destination is derived from the
declared layouts, so a layout must list exactly what `compile` can produce: no more,
or a receipt can claim files the squad never wrote; no less, or the export rejects its
own output. See `docs/adr/0004-provider-adapter-registry.md`.

### Cadence is not destination

`one-time`, `multi-use`, and `evergreen` control execution. `session`, `project`, `user`,
and `plugin` control discovery/write scope. A new destination is not a new mode. A new
mode must justify a genuinely different cadence and dispatch primitive.

### Export is a lifecycle verb

The human authors goals and roles through the existing skills. Export belongs to
`squad-roster`, which owns the canonical role collection. Do not add another
provider-specific role-authoring skill.

### Vendored snapshots

Generated output must work without importing this repository. Plugin generation and
plugin installation are separate actions. No command may auto-enable, auto-install,
publish, or submit an exported package.

## Python standards

- Python 3.11+ and PEP 8.
- Type annotations for public and internal functions.
- Frozen dataclasses for contracts and value objects.
- Prefer immutable tuples/mappings and deterministic sorting.
- Validate at boundaries and raise a specific contract/export error.
- Do not mix filesystem I/O into compilers.
- Use standard-library TOML parsing in tests; do not hand-wave generated syntax.
- Format/lint with `ruff`; test with `pytest`.

When a contract changes, update its Python parser/serializer, JSON Schema, canonical
fixtures, round-trip tests, adapter goldens, and docs in the same change.

## Export safety rules

A plan must enumerate the complete write/delete/executable set and hash all generated
bytes. Apply only an exact, freshly recomputed matching plan. Preserve these invariants:

- session produces no discovery/global writes;
- project writes only inside an explicit selected Git repository;
- user writes only to an explicit matching home after a second confirmation;
- plugin writes only to an explicit non-root, non-home selected directory;
- root targets, traversal, symlink components/escapes, ambiguous paths, and unowned
  collisions fail closed;
- re-export/uninstall operates only on receipt-owned files whose hashes still match;
- interrupted apply restores prior owned files;
- `.squad/partner.md`, `.env*`, workspaces, engagement/hand-off records, credentials,
  and live/private state stay excluded by default.

Never broaden a failure into “best effort.” A stale plan or uncertain ownership requires
a new preview or human decision.

## Provider rules

### Adding a provider

1. Establish the provider's install format from primary sources, with a URL per claim
   and a "not confirmed" list, under `docs/research/`.
2. Add the provider to `Provider` in `contracts.py` and to the `providers` enum in
   `schemas/manifest.schema.json`. Add it to `RuntimeOwner` (and the `runtime_owner`
   enum) only if the adapter registers the Squad OS lifecycle hooks; otherwise add it to
   `_NO_LIFECYCLE_RUNTIME` so naming it as owner fails clearly, and to the provider list
   the hooks in `hooks/` accept.
3. Write `src/squad_portability/adapters/<provider>.py`: pure compile functions plus a
   frozen adapter class satisfying `ProviderAdapter`, reusing `adapters/base.py`, and
   `role_prompts.py` and `skill_files.py` for a skill-based runtime.
4. Register it in `DEFAULT_ADAPTERS` in `adapters/registry.py`.
5. Add adapter tests and goldens under `tests/fixtures/providers/<provider>/`, a receipt
   test per destination it supports, its plans in the golden matrix, and a provider
   guide under `docs/providers/`.

Write only standalone, squad-namespaced files. Never edit a provider's shared config
file; print the snippet the human must add in the activation notes instead. If a
skill-based provider reads another provider's skill directory in the same discovery
tier, give its skills their own kind marker (`provider_role_skill_id(..., marker)`).

Do not edit `exporter.py`. If the engine seems to need provider knowledge, the
Protocol is missing a question; raise that instead. A provider that registers shared
lifecycle hooks must register them only when `manifest.runtime_owner` names it, as
the Claude adapter does. The plan goldens under `tests/fixtures/plans/` pin existing
providers' bytes and must keep passing untouched.

### Claude

Generated agents are squad-namespaced Markdown. Generated plugins are self-contained and
register shared hooks only when Claude is the manifest-selected runtime owner. Exact
provider-only capabilities require explicit overrides.

Keep hook behavior fail-open: defer to normal user permission flow rather than silently
deny. Run the existing Bats allow/defer matrix for any hook-related documentation or
behavior change.

Official contracts:
[subagents](https://code.claude.com/docs/en/sub-agents) and
[plugins](https://code.claude.com/docs/en/plugins-reference).

### Codex

Project/user agents are namespaced TOML with `name`, `description`, and
`developer_instructions`. Standalone plugins carry native manifests and prompt-baked
role skills because plugin custom-agent discovery is not assumed.

Codex v1 ownership is instructional. Mutating roles dispatch sequentially. Do not add a
claim of mechanical file-scope enforcement unless a tested Codex runtime mechanism is
actually implemented. Sandbox restrictions are accurately labeled sandbox-enforced.

Official plugin contract:
[Build plugins](https://developers.openai.com/plugins/build/plugins).

### Hermes Agent and OpenClaw

Both compile skills, not agent files: role skills (`-seat-`) and a lead skill
(`-squad-lead`) whose `references/ACTIVATION.md` holds the manual steps. Hermes supports
`project` and `user`; OpenClaw supports `user` only. Neither supports `plugin`, and
neither may be `runtime_owner`. Keep every claim traceable to
[the format research](docs/research/2026-11-hermes-openclaw-formats.md); see
[docs/providers/hermes.md](docs/providers/hermes.md) and
[docs/providers/openclaw.md](docs/providers/openclaw.md).

## Documentation rules

- Label major behavior `mechanically enforced`, `sandbox-enforced`, `instructional`, or
  `unsupported` when the distinction affects user trust.
- Keep project and plugin output distinct; keep generation and installation distinct.
- User/global is never the default.
- Preserve legacy behavior claims only when migration tests prove them.
- Update README, architecture/logic, compatibility, provider guide, smoke test, and
  changelog alongside behavior.
- Use GitHub-flavored CommonMark and valid Mermaid syntax.
- Link documents by relative path. `tests/doc-links.sh` fails on a link to a file that
  does not exist; add a moved or new document to `docs/README.md`.

## Full local gate

Install Python development dependencies plus `bats-core` and `shellcheck`, then run:

```bash
ruff check src tests/python
ruff format --check src tests/python
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider tests
shellcheck hooks/*.sh skills/**/scripts/*.sh tests/*.sh
bats tests/*.bats
bash tests/mermaid-lint.sh
bash tests/doc-links.sh
bash tests/workflow-syntax.sh
```

The test suite must additionally cover JSON Schema validation, TOML parsing, provider
goldens, path boundaries, version consistency, generated-package validation, and secret
scanning. CI must run supported validation on Ubuntu and macOS.

Run the real manual walkthrough in [tests/smoke-test.md](tests/smoke-test.md) before a
release. It covers Claude lifecycle/plugin behavior plus Codex project-agent,
skill-discovery, plugin, and prompt-baked dispatch in temporary homes.

## Reviews and commits

- Use conventional commits: `feat|fix|refactor|docs|test|chore|perf|ci: description`.
- Check `git status` before and after changes; preserve unrelated user work.
- Never commit `.env`, credentials, caches, generated temp homes, or `node_modules`.
- Code, security, and documentation reviews are separate release gates. A specialist
  does not approve their own work.
- Do not create a tag, GitHub release, or marketplace submission as part of a code PR
  unless the task explicitly authorizes it.

## Issues

Open an issue from one of the forms; they ask for what follows.

Bug reports should include OS, Python/provider CLI versions, destination, selected
providers, redacted manifest/roster, the plan ID, and expected versus observed behavior.
Do not attach receipts or plans until checking them for private paths.

Feature proposals should lead with the user outcome and name the enforcement category.
“Provider parity” is not sufficient if the underlying runtimes expose different
mechanisms.

## License

By contributing, you agree that your contribution is licensed under the MIT License.
