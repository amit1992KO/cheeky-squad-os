# ADR 0004: Compile and own exports through a provider adapter registry

- Status: accepted
- Date: 2026-11-30

## Context

The export engine named Claude and Codex directly. It picked a compiler with "Claude,
else Codex", spelled out where each provider's files are mounted, and held a
hand-written table of the path prefixes a receipt may own. A third provider would have
been compiled as Codex, and every new provider meant edits across the engine. Plugin
receipts were not checked at all, so a hand-edited receipt could authorize deleting any
file in the plugin directory.

## Decision

Each provider is one adapter satisfying the `ProviderAdapter` Protocol
(`src/squad_portability/adapters/base.py`) and one entry in `DEFAULT_ADAPTERS`
(`adapters/registry.py`). The adapter compiles target-relative bytes for the
destinations it supports and declares an `ArtifactLayout`: the files and namespaced
roots it may write, and which of its directories hold runtime files vendored verbatim
(`authored`), whose author placeholders are content rather than unfinished generation.
`authored` only classifies paths the layout already owns; it never makes a path owned,
and a path under a namespaced root is generated even inside an authored directory. The engine asks the registry for each selected provider's adapter
and fails closed on a missing adapter or unsupported destination.

Three choices a reader might question:

- **Ownership is the union over every registered adapter, not just the selected
  providers.** A receipt is validated before the manifest it vouches for is trusted, and
  a re-export that drops a provider must still delete that provider's old files. The
  union stays confined to paths namespaced for this squad (project, user) or to the
  package layout (plugin). It is not exact in two places. A project or user receipt may
  name the squad's dispatch skill, which only plugin packages ship. And a plugin's
  vendored runtime directories are owned whole, because the caller chooses which
  runtime files to vendor and uninstall has no copy of that list; inside them a
  receipt can claim a file the export never wrote. `tests/python/test_exporter.py`
  pins the dropped-provider case.
- **Adapters place their output relative to the target.** "Adapters never choose a
  filesystem destination" still holds: the engine alone chooses and validates the
  target root. Where `.claude/agents/` or `plugins/<namespace>/` sits is provider
  syntax, so it lives with the provider, and the same declaration drives receipt
  ownership.
- **`ProviderCompilers` stays as a compatibility constructor.** It builds a Claude and
  Codex registry from bare compile functions, so existing callers and test doubles keep
  working. It is not a second mechanism: the engine only sees the registry.
  `plan_export` without either argument now uses `DEFAULT_ADAPTERS` instead of failing
  for lack of compilers.

## Consequences

- Adding a provider touches the contract enums and schema, one adapter module, one
  registry entry, its tests and its provider guide. `exporter.py` does not change: a
  provider that vendors skills or templates names those directories in its layout's
  `authored`, and the engine's placeholder check reads them from the joined layout.
- `validate_installed_export` and `plan_uninstall_export` take the same `adapters=`
  registry as `plan_export`. An export made with a custom registry must be validated
  and uninstalled with it; the built-in registry refuses a receipt whose paths it does
  not know.
- A layout must list exactly what the adapter's `compile` can produce. A broader layout
  lets a receipt claim files the squad never wrote; a narrower one makes the export
  reject its own output.
- Where a runtime, a human or an agent also writes into a directory the export creates,
  the layout names files, not the directory (`OwnedRoot.files`). OpenClaw seeds
  `SOUL.md`, `USER.md` and memory into a role's workspace, so only that workspace's
  `AGENTS.md` is owned; a Hermes or OpenClaw skill directory owns only its `SKILL.md`,
  and the lead skill its `references/ACTIVATION.md` as well. Role names are not known at
  uninstall, so any `<namespace>-seat-<x>/SKILL.md` remains claimable: the namespace
  prefix is the squad's, the role part is not checked.
- Plan goldens in `tests/fixtures/plans/` pin every existing provider and destination
  byte for byte.
