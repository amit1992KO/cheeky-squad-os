# Running a squad through Orca

Orca (a desktop app with an `orca` CLI) runs Claude Code or Codex workers, each in its own Git worktree.
`squad-export orca-dispatch` turns an active roster into a plan for that: one worker per
active role, in hand-off order, with a self-contained prompt each. It writes the plan
and starts nothing. Why it is shaped this way: [ADR 0006](adr/0006-orca-as-dispatch-plan.md).

## What you need

- An onboarded squad: `.squad/goal.md`, one `.squad/role-goal-<role>.md` per active role,
  `.squad/roster.json`, and `.squad/manifest.json` from the `squad-roster` export flow.
  The manifest's `runtime_owner` is the default agent; `--agent claude|codex` overrides
  it, and must be one of the manifest's providers.
- The project is a Git repository on a branch (not a detached HEAD). Every worker starts
  from that branch, and each stage is merged back into it.
- At most five active roles.
- To run the plan: Orca, `jq`, and an Orca terminal open in the project.

## 1. Preview and write the plan

```sh
squad-export orca-dispatch --manifest .squad/manifest.json --roster .squad/roster.json \
  --target "$PWD" --plan-file /tmp/orca-plan.json
```

This prints the plan (writes, deletes, `plan_id`, `warnings`) and writes only the
preview file. Each warning is also printed on stderr. Review it, then confirm with the
exact ID:

```sh
squad-export orca-dispatch --manifest .squad/manifest.json --roster .squad/roster.json \
  --target "$PWD" --plan-file /tmp/orca-plan.json --confirm-plan-id <plan_id>
```

If anything changed in between (roster, goals, branch, existing plan files), the apply
refuses with "does not match"; preview again. Without `squad-export` on PATH, use
`PYTHONPATH=<plugin>/src python3 -m squad_portability.cli orca-dispatch ...`.

The apply writes `.squad/dispatch/orca/`:

| File | For |
| --- | --- |
| `DISPATCH.md` | You: stages, enforcement table, and every command in order |
| `dispatch.json` | An agent: the same plan as data, plus a hash ledger of the files it wrote |
| `specs/worker-<role>.md` | Each worker's whole prompt |
| `.gitignore` | Git: the plan holds absolute paths from this machine, so the whole directory is ignored. Regenerate it on another machine instead of committing it |

Re-running replaces a plan file only when its hash matches the ledger in
`dispatch.json`, and deletes the spec of a role you deactivated the same way. It
refuses to go on when a plan file was edited, or when a file sits at a path it would
write but the ledger does not list it. The ledger is read back from disk, so the planner
trusts it only for paths it generates itself (`DISPATCH.md`, `.gitignore` and
`specs/worker-<role>.md`); a ledger listing any other path is rejected before anything
is planned, so no other file in the directory is ever replaced or deleted.

## How stages are ordered

The roster has no hand-off field, so the planner reads each active role's role goal.
Under a heading that starts with `Hand-off`, `Handoff` or `Hand off` (singular or
plural, any level, any case), every bullet or paragraph that contains another active role's exact ID as a whole
word, in any case, makes that role wait for this one. Bold, backticks and prose all
count: `- report-writer: findings`, `- The **report-writer** consumes…` and
`## Hand-offs (outputs)` order the same way. A longer ID does not match a shorter one
(`report-writer-2` does not name `report-writer`). Roles are then layered so every
producer sits in an earlier stage than its consumers; a cycle is refused.

Matching errs towards waiting: an ID that appears in a line for another reason (a file
path, say) still makes that role wait, which costs time but never runs a consumer
early. The opposite mistake is the dangerous one, so no line that orders nothing is
dropped silently. Each of these becomes a warning, shown in the preview, on stderr, in
`dispatch.json` under `warnings` and at the top of `DISPATCH.md`:

- a role goal with no hand-off section, or an empty one;
- a line that names no active role by its exact ID (a nickname such as "the writer",
  a typo, a role not in the roster);
- a line that names an inactive role, or only the role itself.

`- user: …` and `- none` end a chain and are not warnings. A plan with warnings can
still be applied: a hand-off to the person, or a note, legitimately orders nothing, and
the plan-ID confirmation means you have seen the warnings first. If a warning line means
a role, rewrite it to start with that role's ID (`- <role-id>: <what it needs>`, the
shape `templates/role-goal.md` prescribes) and preview again.

## 2. Run it

Open `DISPATCH.md` and run its commands from an Orca terminal in the project, or hand
it to an agent that follows Orca's orchestration skill. In order:

1. `orca agent installed --json`: check the agent id (`claude` or `codex`) is listed.
2. `provision.sh` (only if a role has an environment), then
   `orca orchestration run-create --environment local --objective '...'`.
3. Per stage: one `orca orchestration worker-start` per role, all together. A consumer's
   command pipes its spec plus `spawn.sh handoffs <role>` into `--spec-file -`, so the
   ready hand-off manifests from earlier stages ride in its prompt. It runs `handoffs`
   once first as a check: `handoffs` refuses a manifest that is a symbolic link or not
   a regular file, reports it on stderr and exits 1, and then the worker is not started.
4. When every worker of the stage has reported (`orca orchestration task-list` shows
   their status): `spawn.sh collect --from <role>="<worktree path>"` copies each
   engagement record, claims file and hand-off outbox into the project's `.squad/`. It
   copies only regular files reached through no symbolic link, on either side; anything
   else is reported on stderr as skipped, counted as an error, and the command exits 1.
5. Review each worker's branch, then `git merge --no-ff --` it, so the next stage
   starts from its deliverables.
6. After the last stage: `/squad-os:squad-verify`.

Each worker's worktree is named `squad-<role>`; the commands look its path and branch up
with `orca worktree show --worktree name:squad-<role> --json`. Orca keeps the worktrees
until you remove them.

## What is enforced on this path

Labels as defined in [compatibility-security.md](compatibility-security.md).

| Boundary | Label | Why |
| --- | --- | --- |
| Worktree isolation | Mechanically enforced | Orca creates one worktree and branch per worker. This separates working copies; it does not restrict writes. A worker can write any path its agent's permissions allow, including the main checkout by absolute path. |
| File ownership | Instructional | Stated in the spec. The PermissionRequest hook recognizes a role only by subagent `agent_type`; an Orca worker is a top-level session, so the hook defers every write to the normal permission flow. Codex: a `workspace-write` sandbox bounds writes to the worktree, wider than the role. |
| Plan before act (Step 0) | Instructional | Baked into every spec; the hook's plan gate never sees an Orca worker. |
| Five-seat cap | Mechanically enforced at plan time | The planner refuses more than five active roles. Workers started by hand are not counted. |
| Stage order | Instructional | You start each stage. The plan does not use Orca task dependencies (ADR 0006). |
| Sequential Codex mutation | Instructional at run time | With `--agent codex` the plan puts at most one mutating role in each stage. |

Not in the worker prompts on this path: the partner model (`.squad/partner.md`) and the
world-model index. Use `squad-spawn` when a dispatch needs them.

## Where each `orca` command comes from

Every command and flag in the plan appears in Orca's own help or skill text. Nothing in
Squad OS runs them.

| Command, flags | Source |
| --- | --- |
| `orca agent installed --json` (agent ids such as `claude`, `codex`) | `orca agent --help` ("the IDs --agent takes"); ids read from a read-only call |
| `orca orchestration run-create --environment local --objective` | `orca orchestration run-create --help`; orchestration skill ("A Run is a namespace and home inbox") |
| `orca orchestration worker-start --environment local --spec-file <path\|-> --worktree new-child --name --display-name --base-branch --agent --task-title` | `orca orchestration worker-start --help`, which also says `--spec-file -` reads stdin so quotes need no escaping, and that creation flags apply to new worktrees |
| `orca orchestration task-list --environment local` | `orca orchestration task-list --help` |
| `orca worktree show --worktree name:<displayName> --json` (`.result.worktree.path`, `.branch`) | `orca worktree show --help` (selector `name:<displayName>`); JSON shape read from a read-only call |
| `ORCA_CLI_COMMAND`, `orca-ide` | Orca's orchestration skill stub: how to resolve the executable |

## Try it on a throwaway repository

```sh
cd "$(mktemp -d)" && git init -q -b main && git commit -q --allow-empty -m init
cp -R <squad-os>/tests/fixtures/orca/project/.squad .squad
cp <squad-os>/tests/fixtures/portable/manifest-v2.json .squad/manifest.json
cp <squad-os>/tests/fixtures/portable/roster-v2.json .squad/roster.json
squad-export orca-dispatch --manifest .squad/manifest.json --roster .squad/roster.json \
  --target "$PWD" --plan-file plan.json
```

Then confirm with the printed `plan_id` and read `.squad/dispatch/orca/DISPATCH.md`.
Running its commands starts real Orca workers.
