# Squad OS contributor guide

## Product contract

Squad OS generates a bespoke squad from a goal, then exports an immutable,
self-contained snapshot for Claude Code, Codex, Hermes Agent, OpenClaw, or any
combination. Execution cadence
(`one-time`, `multi-use`, `evergreen`) and export destination (`session`, `project`,
`user`, `plugin`) are independent choices.

The exporter has three architectural layers:

- `contracts.py`, `migration.py`, and `plan.py` own provider-neutral schemas,
  deterministic legacy migration, and content-addressed plans.
- `adapters/` owns provider syntax and layout. Each provider is one module whose
  adapter satisfies the `ProviderAdapter` Protocol in `adapters/base.py` and has one
  entry in `adapters/registry.py`. An adapter compiles bytes for the destinations it
  supports, places them relative to the target, and declares every path it may own.
  It never chooses or touches the target root. Claude and Codex compile agents;
  Hermes (`hermes.py`) and OpenClaw (`openclaw.py`) compile skills. Shared prompt-baked
  role text lives in `role_prompts.py`, and `SKILL.md` layout and validation in
  `skill_files.py`.
- the export engine (`exporter.py`) owns target boundaries, receipts, atomic
  application, validation, and receipt-based uninstall. It asks the registry for each
  selected provider's adapter and never branches on which provider it is. Receipt
  ownership is the union of the engine's layout and every registered adapter's.

Beside the layers, `orca.py` plans an Orca dispatch (`squad-export orca-dispatch`):
which worker, worktree, agent CLI and prompt each active role gets, in hand-off order.
Orca is a dispatch layer, not a provider: keep it out of the `Provider` enum and the
adapter registry, never invoke `orca` from Python, and write only the plan files under
`.squad/dispatch/orca/` after plan-ID confirmation. Its role specs are rendered from the
squad-spawn template in `skills/squad-spawn/SKILL.md`, so that template's headings are
load-bearing. See `docs/adr/0006-orca-as-dispatch-plan.md` and `docs/orca.md`.

The existing ten lifecycle skills remain the authoring surface. `export` is a verb
of `squad-roster`; do not add a provider-specific role-authoring skill.

## Safety invariants

- A plan must enumerate the complete write/delete set. Apply only a freshly
  recomputed plan whose ID exactly matches the user's confirmation.
- `session` writes no discovery or global files. `project` stays inside the selected
  Git repository. `user` requires a second global-write confirmation and namespaces
  every artifact. `plugin` writes only to the selected directory and never installs
  or enables the result.
- Re-export may replace or delete only receipt-owned, unmodified files. Unowned
  collisions, traversal, symlink components, roots, home-directory misuse, and
  ambiguous paths fail closed.
- Exported packages are vendored snapshots. Do not introduce a runtime dependency on
  this repository.
- Never export `.squad/partner.md`, `.env*`, workspaces, engagement records, secrets,
  or other live/private state by default.
- Codex v1 file ownership is instructional. Mutating Codex roles run sequentially.
  Do not claim a file-scope blocking hook exists.
- Only a provider that carries the Squad OS lifecycle hooks may be `runtime_owner`
  (Claude, Codex). Hermes and OpenClaw never may; an export of only them names `none`.
- An adapter writes only standalone, squad-namespaced files. It never edits a shared
  provider config (`config.yaml`, `openclaw.json`); it prints the snippet a human adds.

## Development standards

- Python: Python 3.11+, type annotations, frozen dataclasses, immutable values where
  practical, `ruff` formatting/linting, and `pytest`.
- Shell: run `shellcheck` and `bats`; hooks fail open and defer permission decisions
  to the human.
- JavaScript: run `bash tests/workflow-syntax.sh`, which parses the workflow template
  the way the Workflow runtime does (`node --check` rejects its top-level `return`).
- JSON/TOML: parse generated artifacts and keep golden fixtures deterministic.
- Use conventional commits and update code, tests, and documentation together.

Before a PR, run the full gate documented in [CONTRIBUTING.md](CONTRIBUTING.md).
Preserve unrelated working-tree changes and never commit credentials or `.env` files.

## Documentation map

- [README.md](README.md): product contract and quickstart
- [docs/README.md](docs/README.md): index of every document and decision record; add a
  new or moved document there
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): system design and enforcement boundaries
- [docs/LOGIC.md](docs/LOGIC.md): lifecycle and data-flow diagrams
- [docs/portability.md](docs/portability.md): export contract and destinations
- [docs/compatibility-security.md](docs/compatibility-security.md): provider matrix and
  security posture
- [docs/providers/claude.md](docs/providers/claude.md),
  [docs/providers/codex.md](docs/providers/codex.md),
  [docs/providers/hermes.md](docs/providers/hermes.md) and
  [docs/providers/openclaw.md](docs/providers/openclaw.md): provider-specific activation
- [docs/research/](docs/research/): primary-source research behind the Hermes Agent and
  OpenClaw formats
- [SECURITY.md](SECURITY.md): how to report a vulnerability and what is in scope
