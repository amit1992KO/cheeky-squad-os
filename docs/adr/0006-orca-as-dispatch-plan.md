# ADR 0006: Run a squad through Orca as a dispatch plan, not a provider

- Status: accepted
- Date: 2026-11-30

## Context

Orca is a desktop app that creates Git worktrees and runs Claude Code or Codex workers
in them, with a CLI (`orca orchestration ...`) for starting workers, tracking tasks and
collecting their reports. Running each squad role as an Orca worker would give every
role its own working copy and branch, in parallel where the hand-offs allow.

A provider, in this repository, answers one question: which files does a runtime load
an agent from (ADR 0004). Orca does not load agents from files Squad OS writes. It
answers a different question: who runs the agents, where, and in what order. An Orca
worker still runs Claude Code or Codex.

## Decision

Orca is a **dispatch plan**, implemented in `src/squad_portability/orca.py` and exposed
as `squad-export orca-dispatch`. It is not in the `Provider` enum or the adapter
registry, and the exporter never invokes `orca`.

- **Plan, confirm, act.** The verb previews a content-addressed plan, as the exporter
  does. Only a matching `--confirm-plan-id` plus the saved preview writes, and it writes
  only the listed files under `.squad/dispatch/orca/`: `DISPATCH.md` (for a human),
  `dispatch.json` (for an agent, and the ownership ledger a re-plan checks hashes
  against) and one spec per active role. A human, or an agent following Orca's own
  orchestration skill, runs the commands. Squad OS starts nothing.
- **Specs reuse the squad-spawn template.** The canonical spawn prompt exists only as a
  fenced template inside `skills/squad-spawn/SKILL.md`. The planner slices that block at
  generation time and renders its headings and fixed bodies (Step 0, stop conditions,
  the closing hand-off paragraph) verbatim, so there is still one prompt to maintain. A
  template change that removes a section the planner needs fails the plan, naming
  squad-spawn. The partner model and the world-model index are left out: both are
  live or private state that should not be written to disk ahead of time.
- **Ordering is stages, run by the human.** The roster has no hand-off field; role goals
  declare consumers in their hand-off section. A line there that contains an active
  role's exact ID as a whole word makes that role a consumer, whatever the bullet's
  shape: recognizing too many consumers only delays a role, recognizing too few runs a
  consumer before its producer is merged. Every line that orders nothing (no active role
  named, an inactive one, a missing section) is a warning in the preview, in
  `dispatch.json` and at the top of `DISPATCH.md`; `user` and `none` end a chain without
  one. Warnings do not block the apply, because a hand-off to the person is legitimate
  and the plan-ID confirmation follows the preview that shows them. The planner layers
  roles so every producer sits in an earlier stage than its consumers, keeps at most one
  mutating role per stage when the agent is Codex, and refuses a cycle. Between stages the plan collects records
  and merges the producer's branch, which Orca task dependencies cannot express. Orca's
  guide also says a succeeded task unblocks dependents even when its report lists
  problems. So the plan does not use `--deps`.
- **Hand-offs ride the prompt.** A consumer's start command pipes its spec plus
  `spawn.sh handoffs <role>` into `worker-start --spec-file -`, the same prompt-baking
  channel squad-spawn uses (hard rule #4).
- **Collection reuses `spawn.sh collect`.** `--from <role>=<dir>` reads a worktree Orca
  placed. Such a role also returns its own outbox, because the next stage reads
  hand-offs from the project root. `squad-verify` then reads the collected records.
- **The plan reuses the engine through its public helpers.** `orca.py` calls the export
  engine's `target_path`, `reject_abandoned_transactions`, `context_snapshot`,
  `capture_state`, `source_hash_from_hashes`, `assert_preconditions` and `atomic_apply`,
  the same target checks, preconditions and rollback an export gets. It does not reach
  into the engine's private functions.
- **Its ownership ledger is `dispatch.json`, not an export receipt.** An
  `ExportReceipt` is keyed by squad and destination, and the engine derives what it may
  claim from the engine's and the adapters' declared layouts; `validate` and `uninstall`
  read it back. A dispatch plan has no destination or adapter layout (that is this
  ADR's decision), and nothing uninstalls it. Folding it into receipts would need an
  Orca destination or layout, which is the provider-shaped coupling rejected above. So
  the ledger stays separate but follows the engine's ownership rule: it is read back from
  disk and therefore untrusted, it may claim only paths the planner itself generates
  (`DISPATCH.md`, `.gitignore`, `specs/worker-<role>.md`), and a ledger that lists any
  other path is rejected before any delete is planned.
- **Enforcement is labelled per boundary** in `DISPATCH.md`, `dispatch.json` and
  `docs/orca.md`. Worktree isolation is mechanical but does not restrict writes. File
  ownership and plan-before-act are instructional, because the PermissionRequest hook
  recognizes a role only by subagent `agent_type`, which a top-level Orca worker lacks.

## Alternatives considered

- **Orca as a third provider.** It would need an `ArtifactLayout` and a receipt for
  files Orca never loads, and would imply Squad OS controls how agents run there. It
  also cannot answer "Claude or Codex", which the worker still needs.
- **Have the exporter call `orca` directly.** One command instead of a dozen, but it
  would start agents on the user's machine from a library whose contract is "preview
  every mutation, install nothing". Running workers stays a human step.
- **Encode hand-offs as Orca task dependencies.** Orca would hold consumers back
  mechanically, but a dependent would start before the producer's branch is reviewed and
  merged, and on a failed-but-reported producer.
- **A second, Orca-specific prompt template.** Simpler slicing code, but two prompts
  would drift; the hard rules baked into Step 0 must stay identical across paths.

## Consequences

- An Orca run has weaker gates than a squad-spawn run on Claude: ownership and Step 0
  are instructional. The plan says so in each spec and in its enforcement table.
- `skills/squad-spawn/SKILL.md`'s template headings are now load-bearing for the
  planner. `tests/python/test_orca_dispatch.py` fails when they move.
- Every `orca` command and flag the plan emits comes from `orca --help`, subcommand
  help and `orca skills get orchestration`; `docs/orca.md` cites them. A change to
  Orca's CLI needs the golden in `tests/fixtures/orca/expected/` updated.
- The five-seat cap holds for the plan, not for workers a human starts by hand.
