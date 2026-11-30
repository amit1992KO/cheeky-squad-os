# Squad OS — Architecture

## The pill

Goal-driven work in Claude Code and Codex — engineering, operational, agentic business infrastructure, knowledge work — goes better when you treat an AI session like a team with roles, responsibilities, communication, and supervision.

Squad OS ships the discipline, not the team. Your goal generates the team. Every squad is bespoke to the goal that spawned it.

This means the plugin contains **zero opinionated role files**. No `frontend-dev`. No `backend-dev`. No defaults. The role generator builds what each goal needs. A Klaviyo lifecycle audit needs different roles than a homepage redesign needs different roles than a weekly competitive intel loop. The framework is domain-neutral.

## The thesis

> **The team is generated; the partnership is engineered.**

"Ship the discipline, not the team" — the line above — always asserted the first half: no shipped roster, no defaults, a team generated fresh from the goal. It never said what "the discipline" itself was. v1.0 names it: a two-party contract. Hard rules #1–#10 were always the squad's half of that contract — one goal, explicit file scope, mode-appropriate dispatch, an artifact of record for "done." v1.0 builds the half that was missing: #11–#14 bind what the squad owes back beyond doing the work — declared intent before acting, a sourced belief instead of a guess, a declared bound it stops at. And #15, for the first time in this plugin's history, binds not the squad but **the human** — the same evidence bar, applied to the party who was previously exempt from it by default. That is the release: not a bigger squad, a squad with obligations back to the person who commands it, and a person who now has one too. See README's "Why we say squad" section for what that asymmetry is, and — as pointedly — what it is not.

v1.1 makes that contract portable. It does not flatten provider differences: the
provider-neutral roster carries role intent, each adapter owns its native syntax, and
the compatibility matrix names which boundaries are mechanical, sandbox-enforced,
instructional, or unsupported.

## v1.1 portability architecture

The export path is a compiler followed by a guarded filesystem transaction:

```mermaid
flowchart LR
  INPUT["manifest v2 + roster v2<br/>or legacy roster"] --> CONTRACT["neutral contracts<br/>pure migration"]
  CONTRACT --> REGISTRY["adapter registry"]
  REGISTRY --> CLAUDE["Claude adapter"]
  REGISTRY --> CODEX["Codex adapter"]
  REGISTRY --> HERMES["Hermes adapter"]
  REGISTRY --> OPENCLAW["OpenClaw adapter"]
  CLAUDE --> PLAN["content-addressed plan"]
  CODEX --> PLAN
  HERMES --> PLAN
  OPENCLAW --> PLAN
  PLAN --> APPLY["confirmed atomic apply"]
  APPLY --> RECEIPT["ownership receipt"]
  RECEIPT --> VALIDATE["validate"]
  RECEIPT --> UNINSTALL["conservative uninstall"]
```

### Layer ownership

| Layer | Owns | Must not own |
| --- | --- | --- |
| Neutral contracts | squad identity, cadence, destination, role purpose/description, ownership, capabilities, reasoning, environment shape | Claude Markdown, Codex TOML, filesystem targets |
| Provider adapters | native role IDs, provider fields, model/tool/sandbox mapping, where their output sits under a target (`.claude/agents/`, `.codex/agents/`, `.agents/skills/`, `.hermes/skills/`, `.openclaw/`, plugin package layout), the paths they may own, provider artifact validation, activation notes | destination or target-root selection, confirmation, writes |
| Adapter registry | which adapter compiles each provider; fails closed on a provider with no adapter or a destination its adapter does not support | provider syntax, target state |
| Export engine | path boundaries, complete plans, target state, receipts and the ownership rule derived from adapter layouts, rollback, validation, uninstall | role authoring, provider syntax, or branching on a provider's identity |
| Orca dispatch plan (`orca.py`) | stage order from declared hand-offs, one worker spec per active role rendered from the squad-spawn template, the exact quoted `orca` commands, per-boundary enforcement labels, its own hash ledger under `.squad/dispatch/orca/` | a `Provider` value or adapter, running `orca`, starting or stopping workers |

Every adapter satisfies one `ProviderAdapter` Protocol (`adapters/base.py`) and has one
entry in `adapters/registry.py`, so a new provider is one adapter module plus one
registry entry and no engine edit. A receipt may claim a path only when the engine's
own layout or a registered adapter's declared layout owns it, for every destination.
See [ADR 0004](docs/adr/0004-provider-adapter-registry.md). Orca answers a different
question from a provider (who runs the agents and where, not which files a runtime
loads), so it is a dispatch plan beside the engine, reusing its plan-ID confirmation and
atomic apply; see [ADR 0006](docs/adr/0006-orca-as-dispatch-plan.md) and
[docs/orca.md](docs/orca.md).

This division promotes the central audit conclusion into an invariant: one shared
contract, provider-owned syntax. A portability bug should not be fixed by leaking a
provider path into the role model, and a target-safety bug should not be fixed inside an
adapter.

### Cadence and destination

Cadence remains `one-time | multi-use | evergreen`; destination is separately
`session | project | user | plugin`. Project and plugin are deliberately distinct:
project output participates only in the selected repository's discovery, while plugin
output is a transportable package that remains inactive until a separate activation.
User/global is never the default.

| Destination | Architectural boundary |
| --- | --- |
| Session | Empty filesystem mutation set; canonical roles are prompt-baked for this run |
| Project | Existing selected Git root; discovery output remains inside it |
| User | Exact explicit home, squad namespace, receipt, matching plan plus global confirmation |
| Plugin | Existing selected non-home directory; both selected provider packages, no install/enable step |

### Snapshot and runtime ownership

Exports vendor all static runtime material they need and have no continuing dependency
on the generator. They are immutable until explicit re-export. One selected provider is
the `runtime_owner`, preventing both provider packages from registering shared lifecycle
behavior for the same snapshot. Only Claude and Codex can own it; Hermes Agent and
OpenClaw carry no lifecycle hooks, and an export of only them names `none`.

Static runtime does not mean live squad state. `.squad/partner.md`, `.env*`, workspaces,
worktrees, engagement/hand-off records, secrets, and caches are excluded by default.

### Provider truth boundary

Claude compiles namespaced Markdown agents and can carry the runtime-owner lifecycle
hooks in a generated plugin. Codex compiles project/user TOML agents and repo-local
skills. Its standalone package has a native manifest and prompt-bakes roles because the
plugin package does not directly install the generated custom-agent discovery surface.

Codex v1 ownership is instructional, and mutating roles dispatch sequentially. A Codex
subagent inherits the parent session's sandbox and approval settings, which a custom
agent file cannot override, so the generated TOML sets no per-role sandbox: the parent's
sandbox is enforced for every role, and a role's read-only intent is instructional. No
file-scope auto-approval hook is registered or claimed.

Hermes Agent and OpenClaw compile skills: a role skill per role and a lead skill that
dispatches each role as a sub-agent (`delegate_task`, `sessions_spawn`). Hermes writes to
a project's or the home's `.hermes/skills/`; OpenClaw writes to `~/.openclaw/skills/`
plus one workspace `AGENTS.md` per role. Neither edits a shared config file; the lead
skill's activation notes print what the human adds. Their per-role tools, models and
file ownership are instructional, except an OpenClaw read-only role's tool denial once
the human adds its entry. See [docs/compatibility-security.md](docs/compatibility-security.md) for the
complete labeled matrix.

## What the plugin contains (and does not)

| Component | Ships in plugin | Generated per goal | Notes |
| --- | --- | --- | --- |
| Skills (10) | Yes | — | `squad-onboard`, `squad-goal`, `squad-role`, `squad-spawn`, `squad-roster`, `squad-env`, `squad-verify`, `squad-world`, `squad-partner`, `squad-ontology` |
| Hooks (3) | Yes | — | `SessionStart`, `UserPromptSubmit`, `PermissionRequest` |
| Templates (11) | Yes | — | `goal.md`, `role-goal.md`, `role-definition.md`, `role-plan.md`, `roster.json`, `squad-dispatch.workflow.js`, `verification.md`, `role-comm.md`, `world-claims.md`, `partner.md`, `ontology.md` |
| Role files | **No — zero** | Yes, by `squad-role` | Written to `.claude/agents/<role-name>.md` in the user's project |
| Squad goal | — | Yes, by `squad-onboard` | `.squad/goal.md` |
| Role goals | — | Yes, by `squad-role` | `.squad/role-goal-<role-name>.md` per role |
| Roster | — | Yes, by `squad-roster` | `.squad/roster.json` (source of truth) |
| Role environment | — | Yes, by `squad-env` | Optional `environment` block per roster role; materialized as a sandbox under `.squad/workspaces/<role>/` by `provision.sh` |
| Verification report | — | Yes, by `squad-verify` | `.squad/verification.md` — per-signal evidence + met/partial/unmet verdict against the goal's Definition of done |
| Partner model | — | Yes, by `squad-partner` | `.squad/partner.md` — the human's own brief about themselves, told not inferred (hard rule #12); one per project, survives every park/switch |
| Portable manifest | — | Yes, by `squad-roster export` | `.squad/manifest.json` v2 separates cadence from destination and selects providers/runtime owner |
| Provider-neutral roster | — | Yes, by `squad-role`/`squad-roster` | Schema v2 compiles to Claude, Codex, Hermes Agent and OpenClaw; legacy rosters migrate only in memory |
| Export plan/receipt | — | Yes, by `squad-export` | Complete hash-bound mutation preview and exact file ownership ledger |
| Provider export artifacts | — | Yes, by adapters | Project/user discovery or standalone package; vendored snapshot, never auto-installed |

The plugin is **discipline**. Everything else is **generated** from the user's goal.

## Hard rules

These are the load-bearing invariants the rest of the document references by number. Every skill, hook, and script upholds them.

1. **One north-star.** `.squad/goal.md` is the single binding outcome; every action a squad takes must serve it.
2. **No worker without the goal in scope.** No session, teammate, or subagent begins work without the squad goal present in its context. The `SessionStart` hook enforces this for sessions and teammates; `squad-spawn` enforces it for subagents by prompt-baking (see rule #4).
3. **Bespoke roles only.** The plugin ships zero default role files. Every role is generated to fit the goal.
4. **Prompt-baking is the only reliable parent→worker channel.** The full text of `.squad/goal.md` and the relevant `.squad/role-goal-<role>.md` is baked into every spawn prompt. `SessionStart` does not fire for subagents, so the baked prompt — not hook injection — is what guarantees a subagent sees its goal.
5. **Explicit file scope.** Each role declares a `file_scope`; the `PermissionRequest` hook auto-approves in-scope Edit/Write and defers everything else to the user. That auto-approval is additionally conditioned on the role having published its engagement record first — see hard rule #11.
6. **Mode controls cadence, not size.** One-time / Multi-use / Evergreen set persistence and dispatch primitive; squad size is set by goal decomposition.
7. **Per-role write coordination.** Roles are given disjoint `file_scope` so concurrent workers have clear ownership (agent-teams doc: "each teammate owns a different set of files"). That declaration controls hook auto-approval, not the human's ability to approve an exception. Actual filesystem separation comes from `isolation: worktree` for One-time subagents or the per-role worktrees that `skills/squad-spawn/scripts/spawn.sh` can pre-create for Multi-use workers.
   **`.squad/` is reserved from broad auto-approval** (v0.4.1): a path under `.squad/` never consults `file_scope` at all. A role is automatically approved for exactly the `.squad/` paths *derived from its own `agent_type`* — its own engagement record (`.squad/role-plan-<role>.md`, always, per rule #11), its own hand-off outbox (`.squad/role-comm-<role>--*`, once that record exists — publishing a hand-off is acting), and its own declared `environment.workspace` — and every other `.squad/` write defers to the human, whatever the role's scope says. Derived-not-declared means a role cannot widen its own automatic grant; it does not prevent a human from approving a deferred write.
8. **Sandbox-scoped autonomy.** A role's `environment` (optional) is materialized as a local workspace-and-PATH sandbox (`.squad/workspaces/<role>/` + a role-local `bin/` + a sourced `env` file). The `PermissionRequest` hook auto-approves narrow in-sandbox scaffolding (`mkdir`/`touch`/`cp`/`ln` with every operand inside the workspace) exactly as it auto-approves in-`file_scope` Edit/Write. This mechanically defines automatic approval eligibility; it is not a filesystem firewall, and other operations defer to Claude's normal permission flow.
9. **Propose what can't be contained.** Anything inherently global — a system CLI, an MCP server, a network fetch, an experimental/global flag — is never run by the provisioner. It is collected into `global_needs` and proposed to the user for approval. The escape hatch is not separate logic: "not in the sandbox vocabulary" is exactly what the hook already defers, and what `provision.sh` already refuses to execute.
10. **Synthesis summarizes, verification decides** — `.squad/verification.md` is the only authority for declaring the goal met.
11. **Plan before act.** Before a role's first write to anywhere else, it publishes its engagement record — `.squad/role-plan-<role>.md` (schema: `templates/role-plan.md`) — stating what it read the task to be, its intended approach, its deliverables, and its assumptions, each graded by evidence class (never by number — see "Evidence grades" below). Until that record exists, the `PermissionRequest` hook defers every in-scope Edit/Write and in-sandbox Bash call for that role; it never denies. The record's own path is the one grant that needs no record: a role cannot publish its plan if publishing the plan required a plan. Autonomy is purchased with intent.

12. **Told, not inferred.** `.squad/partner.md` contains only statements the human confirmed in the same turn they were written; `squad-partner` is its only intended writer, and it holds no third parties and no secrets — the plugin never observes, infers, or commits it on the human's behalf. Three sections, each earning its place because it changes what a role *does*: **Decide vs. ask** changes what a role surfaces instead of silently settling; **Standing constraints** bind every squad in this project the way `.squad/goal.md` binds one squad; **Beliefs to check** turns an assumption the human holds into verification work for whichever role touches it, rather than inherited truth — the direct answer to the paper's "possibly false beliefs." The name is the mechanism: a partner model assembled by inference is a dossier; this one is a brief the human dictates, sentence by sentence, confirmed as it goes in. `.squad/partner.md` is already reserved from broad auto-approval (hard rule #7) — confirmed by running the hook rather than assumed: a `**`-scoped role, the `./`-prefixed spelling, the in-sandbox Bash surface, a main-session call carrying no `agent_type`, and a role literally *named* `partner` all defer to the human today. That gate does not deny a human-approved write. Privacy here is a **default offer, not a mechanism** — the create flow proposes the file and the project's `.gitignore` line as one write set; accepting that default, not any enforcement, is what produces the private outcome. See "The partner model" below for the full artifact and the verification of the hook, and "The honesty table" further below for what this rule does and doesn't guarantee. This is the rule the metaphor stance (README, "Why we say squad") points at as *"the squad's model of you is subject to your authority too"* — a model the human dictates and confirms is not a dossier assembled about them.

13. **A belief with no source is a rumor — and a rumor never reaches a prompt.** A role's claims about the domain — not the task, `goal.md` already owns that — live in `.squad/world/claims-<role>.md`, one file per owner, granted positionally by the role's own `agent_type` exactly as its engagement record and hand-off outbox are (the `.squad/` reservation, hard rule #7). Every belief block carries `Claim`, `Source`, `Grade`, `Observed` — the first three and the last are **required**, and a block missing any of them is invalid and is mechanically excluded from every projected index: the guarantee is enforced by `world.sh`'s parser, not by a role goal asking nicely. `Grade` reuses hard rule #11's four-class vocabulary (`confirmed | reported | inferred | assumed`) — one vocabulary across the plugin, never a number, never a second scheme invented for this artifact. Two `live` blocks under the same key, from different owners, are a dispute; nobody writes the word `disputed` — it is derived from state, never a field a role can set or clear. The human is the sole adjudicator: never averaged, never latest-wins, never auto-resolved. See "The belief ledger" below.

14. **Declared bounds.** Every role declares `needs:` preconditions and `stop:` bounds in its role goal. A fired condition ends the run with `status: escalated` on the engagement record. An open escalation blocks a `met` verdict; escalations are opened by roles and closed only in `verification.md` by the human's recorded ruling. Escalation is evidence generation, never decision — hard rule #10 holds. *Stopping well is a deliverable.*
15. **The human meets the same evidence bar.** A NEEDS-HUMAN row or open escalation converts to PASS only against a stated what-you-checked / what-you-found, recorded verbatim in `verification.md` with attribution and date, permanently marked distinct from machine-verified truth. The human is never blocked — they are put on the record. This is the rule the metaphor stance (README, "Why we say squad") means by *"you are not exempt from the discipline you imposed"* — the one hard rule in this list that binds the human rather than the squad; see "The thesis" above.

16. **Five seats per squad.** A squad holds at most five active roles (`active: true`); deactivated roles don't count toward the cap. The cap is enforced at three points: decomposition (`squad-onboard`, when workstreams are proposed — a decomposition that needs a sixth seat is consolidated to ≤5, not exempted), registration preflight (`squad-role`, before Q1 and again on the "generate another role?" loop-back), and the roster write itself (`squad-roster`'s Add operation, last line of defense). A squad already over the cap when this rule shipped is grandfathered: it keeps running exactly as before, but no new role may be added until its active count drops back under 5.

17. **One word, one meaning.** `.squad/ontology.md` gives each term the squad's work depends on exactly one live definition, agreed by the human; `squad-ontology` is its editor and roles never write it. Two parts are mechanical: `ontology.sh`'s parser rejects a term with a missing required field, a kind outside the closed set, a duplicate live key, a relation to a term that is not live, or an avoided word that collides with another term, and keeps every rejected block out of the index, the drift check and the SKOS export; and the `PermissionRequest` hook's `.squad/` reservation (hard rule #7) defers any role write to the file. Everything else is instructed: the spawn prompt tells a role to use the defined meanings, avoid the avoided words, and report a missing or wrong term in its hand-off Caveats instead of redefining it. Nothing blocks a role from writing an avoided word; `ontology.sh --check` reports it afterwards. See "The squad ontology" below.

## Evidence grades

Hard rule #11's engagement record grades every assumption by evidence class, never by number — a role cannot derive "73% confident," so a number here would be theatre. This is the **one vocabulary**, defined here once; `templates/role-plan.md`, `templates/verification.md`, `squad-verify`, and every generated role cite it rather than restate it.

| Grade | Owes |
| --- | --- |
| `[confirmed]` | Names the file, command, or URL that proves it — checked *this* engagement. |
| `[reported]` | Names the source: the goal, a hand-off, an upstream artifact, or the human. |
| `[inferred]` | Says how it was reasoned from something else. |
| `[assumed]` | Names what breaks if it's wrong, as `if wrong → <deliverable or Definition-of-done signal>`. |

The `[assumed]` grade's `if wrong →` clause is load-bearing, not decorative: `squad-verify`'s forcing rule refuses to mark a Definition-of-done signal PASS on the strength of that same role's own `[assumed]` bullet — at most NEEDS-HUMAN, with the assumption quoted (`templates/verification.md`, "Assumptions surfaced to the human"). Naming the blast radius up front is what makes a guess reviewable instead of invisible. See `examples/landing-page-redesign.md` for a worked case where this forcing rule actually fires.

## Escalation lifecycle

Hard rules #14 and #15 give the engagement record (hard rule #11) a second job: not just declaring what a role intends, but declaring where it will stop, and making sure that stopping produces evidence a human can act on rather than a run that just goes quiet.

**Declaring the bounds.** Every role goal (`templates/role-goal.md`) carries a `## Stop conditions` section — 2–4 bullets, derived by `squad-role` from the role's purpose, its tools, and the squad goal's `Out of scope`, shown in the existing confirm block (no new question). Each bullet has exactly one of two verbs: `needs:` is a precondition, checked at `squad-spawn`'s dispatch triage and again by the role itself at the start of its run; `stop:` is a mid-run bound the role self-polices — there is no external monitor for it. A condition nothing can check ("if things get complicated") is not a condition. These ride the already-prompt-baked role goal (hard rule #4) — no new context channel.

**Firing.** When a `stop:` bound trips, the role does not push through it and does not quietly stop. It writes its own engagement record — `.squad/role-plan-<role>.md` — with `status: escalated` and `fired:` set to the bullet, verbatim, that fired. Three sections carry the hand-back: `## What happened` (which condition fired, on what evidence, at which step of the declared approach), `## State of the work` (per declared deliverable: complete / partial: `<gap>` / untouched), and `## What would unblock` (the smallest grant, file, or ruling that would let the role resume). That record is the only hand-back — there is no second escalation channel, in any mode: a Multi-use role additionally messages the lead, and a workflow-dispatched role additionally sets `status: "blocked"` on its structured result (`templates/squad-dispatch.workflow.js`), but the record is what every path treats as the source of truth.

**Blocking.** An open escalation blocks a `met` verdict. `verify.sh` emits one escalation line per record with `status: escalated` (matched by filename, not by the record's own `role:` field, on a mismatch — same discipline as everywhere else the record is read), and the summary's `escalations_open` count is computed mechanically from two inputs neither of which a role controls:

```
escalations_open = |records with status: escalated| − |their roles named in verification.md's resolved_escalations|
```

**Ruling.** The human's ruling lives in exactly one place — `.squad/verification.md` — never in the engagement record. Resolving an escalation means `squad-verify` adds the role's name to the frontmatter's `resolved_escalations:` list and quotes the ruling verbatim in the body's `## Escalations` section, alongside every fired condition, blocked signal, and (once ruled) the ruling itself. The same attestation protocol governs a bare NEEDS-HUMAN row: it converts to PASS only against a stated what-was-checked / what-was-found, recorded verbatim with attribution and date, and permanently marked `PASS (attested)` — never silently laundered into an ordinary machine PASS.

### The load-bearing invariant

**A role cannot automatically mint the human's ruling.** The engagement record's status enum stops at `active | amended | escalated` — there is no `resolved` status and no `resolution:` field anywhere in that schema. The supported ruling path is the human-driven `squad-verify` flow. The `.squad/` reservation (hard rule #7) ensures no `file_scope` gives a role automatic approval to write `.squad/verification.md`; any attempted direct write defers visibly to the human. This is an auto-approval guarantee, not an absolute write prohibition: the human permission dialog remains an explicit override.

**Residual holes, stated honestly.** A role can flip its own `status: escalated` back to `status: active` — nothing above stops that, and nothing in a future release should pretend otherwise. That is behaviorally identical to never having stopped at all, which is already the acknowledged aspirational half of hard rule #14: *"stopping well is a deliverable"* is asked of a role, not mechanically enforced on it. The hook also defers rather than denies direct writes to the human's ruling file. It prevents silent automatic approval; it cannot prevent a human from explicitly approving such a request.

## The belief ledger

Hard rule #13 gives the squad a shared **domain** representation to sit alongside `goal.md`'s shared **task** representation — desideratum 3, *"we understand the world"* (Collins et al. §2.3): a shared representation of the world, domain, or task, where partnership is synergy, not the sum of its parts. Without it, roles independently rediscover the same facts and — worse — can hold silently contradictory beliefs, with nothing in the system able to notice. See `examples/weekly-competitive-intel.md` for the ledger's own best case, worked across three weeks.

**The artifact.** `.squad/world/claims-<owner>.md` — one file per owner. Ownership is **positional, by filename**, not by anything the file's contents assert: a role is automatically granted exactly its own `.squad/world/claims-<agent_type>.md`, derived from `agent_type` the same way its engagement record (`role-plan-<agent_type>.md`) and hand-off outbox (`role-comm-<agent_type>--*`) are. The `.squad/` reservation (hard rule #7) prevents automatic approval for forging another owner's file; such an attempt still reaches the human permission flow. The gate matches hard rule #11's: a role gets no automatic grant to its own claims file until its engagement record exists — asserting a belief is acting.

Two owners on the roster are not roles:

| Owner | File | Holds |
| --- | --- | --- |
| The human | `.squad/world/claims-user.md` | The human's own beliefs, and the rulings that settle disputes. |
| Research | `.squad/world/claims-research.md` | Findings from the world, not the human's own say-so — written only by `squad-world`'s **research** verb, and only through its two human gates (see "Guided domain research" below). Absent or empty on any squad that has never run research. |

**Reserved owner names.** `user` and `research` are refused unconditionally by the hook's grant logic — a role in the roster merely *named* `user` or `research` would otherwise be derived a grant to `.squad/world/claims-user.md` or `.squad/world/claims-research.md` by the exact same mechanism that gives every other role its own file, and could then write the ruling that settles a contested belief, or a "finding," under its own name. Nothing else in the system stops that: role names come from `roster.json`, which a human hand-edits, and the hook has no way to distinguish an innocent name collision from a deliberate one. The refusal lives in the hook itself (`squad_grant`), not in a convention roles are asked to respect — and it is what makes `claims-research.md` safe to treat as `squad-world`'s own artifact: no role can ever contribute a block under that owner name, gated or not.

**The belief block:**

```markdown
## Belief: <kebab-key>

Claim: <one sentence, falsifiable>
Source: <file, command, URL, tool read, or person>   REQUIRED
Grade: confirmed | reported | inferred | assumed      REQUIRED
Observed: <ISO-8601 date>                             REQUIRED
Status: live | superseded | retired
Notes: <optional>
```

`Grade` is the same four-class vocabulary hard rule #11 defined for the engagement record (see "Evidence grades" above) — one vocabulary across the plugin, cited here rather than restated a second way.

**The parser is the enforcement.** `world.sh` — the read-only evidence script that projects the ledger, following the same jq/awk, JSON-lines-emitting pattern `skills/squad-verify/scripts/verify.sh` established — treats a block missing `Claim`, `Source`, `Grade`, or `Observed` as **invalid**: counted, surfaced on its own line in the script's output, and excluded from every projected index a role or the human reads. That is hard rule #13's one-line law made mechanical rather than aspirational: *a belief with no source is a rumor — and a rumor never reaches a prompt.* Asking a role, in prose, to source its claims would be the aspirational half only; this rule has no aspirational half — the gate is a parser, the same discipline hard rule #14 already leans on for `section_has_content`.

**`disputed` is derived, never written.** No belief block ever carries `Status: disputed`, and no script accepts one as input. Two `live` blocks under the same key, from different owners' files, *are* the dispute — `world.sh` detects it by grouping live blocks by key across every `claims-*.md` file and flagging any key with more than one, the same discipline `verify.sh` already uses to compute `escalations_open` from state nobody writes directly. A role cannot un-dispute its own claim by editing a `Status:` field, because no field's value means that.

**The human is the sole adjudicator.** Resolving a dispute is not averaging, not latest-wins, not a vote among owners — it is a ruling, the same spirit as hard rule #10 restated for belief instead of verdict. The human reads the disputed keys, decides which claim stands, and records the ruling by hand in `.squad/world/claims-user.md`: the superseded claim's own block is edited to `Status: superseded` — **never deleted, so the superseded history persists** — and `claims-user.md` gains a `live` block carrying the ruling, sourced to the human. No script performs this edit, and nothing auto-resolves, ever.

### Non-goals

Stated explicitly, because they are what keep this feature honest:

| Non-goal | What that means in practice |
| --- | --- |
| No TTL / no staleness decay | A belief observed a year ago is still `live` until something contests or retires it. Nothing ages it out on a timer. |
| **No semantic contradiction detection** | The ledger detects a dispute only when two `live` blocks share the **identical key**. Two roles contradicting each other in different words, under different keys, go unnoticed — the ledger catches key collisions, not disagreement. |
| No auto-resolution, ever | No script, hook, or role can write `Status: superseded` on another owner's block. Only the human's ruling does that, by hand, in `claims-user.md` — hard rule #10's spirit. |
| No cross-squad merge | A parked squad's ledger travels with it under `.squad/squads/<slug>/world/`; nothing merges two squads' beliefs into one on switch or restore. |
| Grades are self-reported | Nothing verifies a `Source:` line is truthful — a role can write `Source: reports/pricing.json` for a file it never opened, and the parser has no way to tell. The same honesty gap hard rule #11's evidence grades already carry, now shared by a second artifact. |

### Guided domain research — the research verb

`squad-onboard` today went goal → decompose into workstreams → propose roles, and the middle step ran entirely on model priors: for an unfamiliar tool, a specific brand, a niche regulation, a bespoke codebase, or anything post-training-cutoff, the decomposition was a guess wearing a decomposition's costume, and nothing downstream caught it — `squad-verify` checks the goal's Definition of done, never whether the *workstreams* were the right ones. **Research is a verb on `squad-world`, not a skill of its own.** The criterion is *the same one `CONTRIBUTING.md` states*: a new skill only when the human authors the artifact. A finding's content originates in the **world** — a URL, a tool read, a file — and the human *gates* it; gating is not authorship. Keeping it on `squad-world` also means one writer for `.squad/world/`, and re-running research for free via that skill's existing trigger. Research added **zero** skills. (`squad-partner` later took the count from eight to nine on the other side of that same criterion — the human dictates every sentence of `.squad/partner.md`, which is authorship, not gating — and `squad-ontology` took it to ten the same way: the human agrees every definition in `.squad/ontology.md`. The criterion did not bend for any of them; it decided all three.)

**Two gates, both the human's.** Research never runs, and a finding never reaches composition, without an explicit human decision at each of two points:

1. **Gate 1 — the plan.** `squad-onboard` derives 3–6 questions from the goal it just confirmed, one per checkable noun-phrase in the outcome or a Definition-of-done signal whose baseline could be stale, cut down to whichever would actually change a workstream or a role. Each question is shown with its proposed source class, cost (attended minutes, source-class count) printed up front. The human accepts wholesale (`go`), skips wholesale (`skip`) — the decomposition proceeds from priors exactly as it does today, nothing runs, nothing is written — or edits: rewords, drops, or adds a question, in the same reply.
2. **Gate 2 — the findings.** Every survivor is shown as a full belief block — Claim, Source, Grade, Observed — the human is ratifying exact text, not a compressed summary. One reply may rewrite a Claim, downgrade a Grade (never upgrade one — `confirmed` is refused unless the human supplies the proving locator, the glossary binds the human too), drop a finding, answer an unanswered question, or discard everything. `approve` writes the survivors to `claims-research.md`; whatever is dropped never reaches it.

Neither gate is a yes/no rubber stamp — "adjusted" means a real edit beat. Both gates complete in one word on the happy path; every further compression is already spent (Gate 1 rides the existing mode-inference message instead of opening a new one, Gate 2's approval lands directly in the decomposition instead of asking a second time) — `squad-onboard` says so explicitly and refuses to add a further beat.

**Four source classes, each degrading independently and honestly** — never silently, never guessed, never inferred:

| Class | Grade ceiling | If unavailable |
| --- | --- | --- |
| Web search/fetch | `reported` — a page attests; it does not prove | **skipped** — no network, stated at Gate 2 |
| Local codebase / project files | `confirmed` — Source names the file | always available |
| Connected MCP tools | `confirmed` — Source names the tool call + object + date | **unresearchable** — no connector, annotated at Gate 1 or Gate 2 |
| User-supplied documents | `reported` — Source names the doc | class unused if none supplied |

Independent web/codebase questions may fan out as anonymous subagents, grouped per class, bounded at **≤4 concurrent** — a squad-composing pass, not a standing research agent. MCP and user-document questions run inline in the main session, which holds the connectors. A question no available source can answer is **unanswered** — never guessed, never backfilled with an `inferred` claim wearing a finding's clothes. It gets exactly three homes, none of them the ledger: the human answers it at Gate 2 (→ `claims-user.md`); it becomes a workstream (answering it is the work); or it becomes a `needs:` bullet on whichever role's slice it points at, for `squad-spawn`'s dispatch triage to route to the human.

**The grade ceiling is absolute, and it is mechanical, not a request.** Research may write only `confirmed` or `reported` — never `inferred`, never `assumed`. `world.sh` enforces this as a per-owner ceiling: a `claims-research.md` block field-valid but graded `inferred`/`assumed` is invalid, reason `research_grade_ceiling`, distinct from `bad_grade` on purpose (the grade is on-vocabulary, it is simply too weak a grade for this one owner) — checked in the same pass as the vocabulary check, matched on the literal string `"research"` derived positionally from the filename, the same derivation every other owner check in the script uses. **This is the one deliberate research fingerprint in shipped script code** — the owner approved it explicitly over the alternative (a sentence in a skill body asking nicely), because guarding the plugin's single most tempting rumor path with an instruction alone is exactly what this repo says it does not do. If the human wants a synthesis on the ledger with more confidence than research earned, they assert it themselves, via `squad-world`'s **seed** operation, into `claims-user.md` — a different artifact, a different author, no ceiling.

**The contradiction stop (R2).** Before Gate 2, every `confirmed`/`reported` finding is checked against text quoted from `.squad/goal.md`. It fires when a finding makes a Definition-of-done signal already-true, impossible, or unmeasurable as written; falsifies a factual premise in the outcome; shows the outcome or a signal requires an act the goal lists as Out of scope; or shows the deadline or quality bar is unachievable as written. It does **not** fire on merely-harder, on a better-approach finding, or on a finding that contradicts another finding (that's an ordinary dispute — **adjudicate** handles it). No quoted goal line, no stop. When it fires it is the only thing on screen and Gate 2 is unreachable until ruled: amend the goal (hands to `squad-goal`, never auto-amended — hard rule #1 makes the goal binding, only the human changes it), reject the finding with the ruling recorded, proceed on the record, or stop outright. **Label this honestly as an instruction, not a mechanism** — nothing enforces R2 but `squad-world`'s own skill body; the quote requirement narrows judgment, it does not mechanize "unachievable."

**The composition loop — the feature's entire justification.** Citations alone are not enough: a model can decompose from priors and *decorate* with belief keys afterward. Three mechanisms close it, owned by `squad-onboard` and `squad-role`:

1. **Rewrite rules.** A finding that says a workstream's target *already exists* **removes** that workstream. A finding that says something *changed or broke* — or, same shape, was never set up — **inserts a precursor** workstream ahead of whatever depended on the old assumption. A *weight* finding — one area carries materially more risk or revenue impact than assumed — **reorders** the list around it.
2. **Citations.** Every workstream that survives the rewrite gets the belief key(s) that justify it, e.g. `Compliance (citing: gmail-bulk-sender-complaint-ceiling-0.3pct)`. A workstream with none is marked **`(from priors)`**, visibly — the mark is what makes an uncited workstream honest instead of silently indistinguishable from a grounded one.
3. **The delta line**, printed at the same decomposition-confirm the human already gave, always: *"Research changed the decomposition: +list-health workstream (new), compliance re-anchored on the Feb-2024 0.3% Gmail rule."* If research changed nothing, `squad-onboard` says that too, in the same spot — it is real information, not a null result to bury.

`squad-role` closes the loop a second way, at generation time: a `confirmed` finding that constrains a role's purpose or scope becomes a binding `stop:` bullet in that role's goal (hard rule #14) — not an ignorable index line — citing the belief key so the bound is traceable. A `reported` finding earns no `stop:` bullet this way; the human downgraded it to `reported` at Gate 2 precisely because it wasn't strong enough to bind, and it remains available context the role can read. An unanswered question that touches a role's purpose or scope becomes a `needs:` bullet, routed to the human at `squad-spawn`'s dispatch triage the same way any other non-checkable `needs:` is. No new interactive question is added anywhere in `squad-role`'s flow to make this happen — both derivations are silent, shown only in the existing confirm block.

**This feature adds no hard rule.** An optional verb is not an invariant; it is an application of rules already on the books. #1 (one north-star) — research grounds the decomposition in the same goal, it never supplies a second one. #4 (prompt-baking) — findings ride the goal-confirmed channel already baked into every spawn prompt; no new context path. #13 (a belief needs a source) — literally the same ledger, the same four-field schema, a *tighter* ceiling, not a new artifact. #15's spirit (the human meets the same evidence bar) — Gate 2 is exactly that discipline, applied to research instead of to verification. Minting a #16 for "an optional pass the human can skip in one word" would say the invariant list grows every time a skill gets a new verb, which is false for every other verb in the plugin and should be false for this one too.

**What this does not do — stated plainly, so no one goes looking for it.** Not a general-purpose research agent. It researches **to compose a squad, once, at onboarding, then stops**: no standing monitoring, no research without an approved goal, no autonomous re-run, no crawling beyond the approved plan, no budget knobs, no per-domain question banks. Re-running it later for a fresh decision is the same verb invoked fresh, with a fresh plan and its own two gates — never a background process.

### What the ledger enforces, and what it merely asks

The full-detail source for the belief-ledger rows in "The honesty table" further below.

| Surface | What's enforced | What's merely asked |
| --- | --- | --- |
| The four required fields | `world.sh`'s parser: a block missing `Claim`, `Source`, `Grade`, or `Observed` is invalid, counted, and excluded from the projected index — it never reaches a prompt. | Whether `Source:` is true, `Grade:` is honest, or `Claim:` is actually falsifiable. The parser reads text; it has no way to check the world. |
| Ownership | The `PermissionRequest` hook derives exactly one automatic grant per role — its own `claims-<agent_type>.md`, gated on its engagement record existing. Another owner's file is never auto-approved. | The file boundary is not a denial rule. A role may request another owner's path and the human may explicitly approve it. |
| `disputed` | Derived by `world.sh` from live-block key collisions across owners' files; no field a role can set or clear to fake or hide a dispute. | Whether a role *should* have noticed its claim conflicted with another owner's before asserting it — nothing polls for that; the collision surfaces only once both blocks exist. |
| Resolution | The human's ruling is the only path to `Status: superseded` — recorded in `claims-user.md`, dated, sourced. | Nothing prevents the human from ruling badly, or from never getting to a disputed key at all — an unresolved dispute simply stays surfaced, indefinitely. |
| The research grade ceiling | `world.sh`'s parser: a `claims-research.md` block graded `inferred`/`assumed` is invalid, reason `research_grade_ceiling` — the one deliberate research fingerprint in shipped script code. | Whether a `confirmed`/`reported` grade in that file is itself honest — Source truthfulness is unverifiable, the same limit every other owner's grade carries; nothing here checks the world either. |
| The R2 contradiction stop | Nothing. `world.sh` has no R2 check of any kind — the stop lives entirely in `squad-world`'s skill body, applied in the main session before Gate 2. | Whether the check actually ran, and whether it caught every genuine contradiction — "label it honestly as an instruction, not a mechanism" is `squad-world`'s own wording, not a hedge added here. |
| The composition loop | Nothing. There is no artifact of the priors-only decomposition to diff against, so no check anywhere — script, hook, or test — can confirm a rewrite rule fired, that a citation belongs to the workstream it is stapled to, or that the delta line is true. | Whether the decomposition was actually *rewritten* rather than generated from priors and then decorated with belief keys. This is the feature's entire justification and it is carried by `squad-onboard`'s skill body alone. Two things make it reviewable rather than merely hoped-for, and neither is enforcement: the delta line and the `(from priors)` marks are printed in the same message as the workstreams, next to findings the human read at Gate 2 one beat earlier — so a fabricated delta is a claim the human can check against what they just approved. A decomposition that comes back all `(from priors)` after research ran is itself a visible verdict on the questions. |
| Question coverage | Nothing. | Whether research asked the right questions at all. A plan derives from the goal as read; a domain question nobody thought to ask never becomes a finding, an `unanswered` line, or anything else visible — it simply isn't there. Unlike `unanswered` (asked, no source could answer), an unasked question leaves no trace to notice it's missing. |

## The partner model

Hard rule #12 gives the squad a third shared representation, alongside `goal.md`'s shared **task** representation and the belief ledger's shared **domain** representation: a representation of **the human** — desideratum 1, *"You understand me"* (Collins et al. §2.3): the partner models the human's goals, plans, (possibly false) beliefs, and resource limitations, and adapts strategy to an expert versus a layperson. Before this rule the plugin had **zero** representation of the human operator — every role treated every human identically, same explanation depth, same things decided silently, same things surfaced. This is the last of the four desiderata, and the only one that shipped with no mechanism at all before it.

**Three of the paper's four dimensions get a mechanism here; the fourth deliberately does not.** Goals, resource limitations, and possibly-false beliefs each map to one of the three sections below. *Adapting strategy to an expert versus a layperson* does **not** — that would have been the `## Expertise` section, and it was cut (see below) because a self-graded skill level is never checked against a consequence. Nothing in this plugin varies its explanation depth by how expert the human says they are, and no document here should imply otherwise; what a human wants decided for them, and what they want asked, is the closest thing this artifact carries — and they say it outright rather than being graded on it.

### The artifact

`.squad/partner.md` — one per **project**, not per squad. It models the single commanding human, and **survives every park/switch**: `squad-goal`'s park/switch operations move squad-scoped state (goal, roster, role-goals, verification, the belief ledger — see "One active squad, many parked" below); `partner.md` describes the human, not the initiative, and neither operation ever touches it.

```markdown
---
created: <ISO-8601 datetime>
updated: <ISO-8601 datetime>
---
# Partner model

## Decide vs. ask

## Standing constraints

## Beliefs to check
```

Exactly these three sections, in this order — each earns its place because it changes what a role *does*, not because it describes the human for description's own sake:

- **Decide vs. ask** — "Decide without me:" and "Always ask first:" lists. Changes what a role *surfaces* instead of silently settling. May carry attention lines (e.g. "batch questions, one block per session") and a deadline tie-break for when an ask-first item collides with one.
- **Standing constraints** — invariants that bind every squad in this project, the way `.squad/goal.md` binds one squad.
- **Beliefs to check** — hypotheses the human holds that a role must *verify* rather than inherit as settled fact. A role that touches one reports back confirmed / contradicted / could not test — the direct answer to the paper's "possibly false beliefs."

Two sections were deliberately cut and must not come back: `## Expertise` — self-graded, consequence-unchecked theatre. A standalone `## Attention budget` — over-structures a file that should stay well under a hundred lines; its two load-bearing lines (batching, the deadline tie-break) live as attention lines inside **Decide vs. ask** instead.

### `squad-partner` is the only writer

Four verbs, one artifact, no other writer anywhere in the plugin: **create** drafts from the conversation so far, then asks at most three skippable questions to fill real gaps — never an interrogation; **show** prints it, with a friendly staleness note past 30 days; **update** diffs the change, gets an explicit confirm, then bumps `updated` (`created` never changes); **delete** requires the human to type the literal phrase `yes, delete`. No role, no synthesis, and no verification pass ever adds, infers, or accumulates a line on the human's behalf — every sentence in the file traces to something the human said in the same turn it was written (hard rule #12). The rule's *"no third parties and no secrets"* half is a check the two writing verbs run over the body before every write, not a claim the docs make on the file's behalf: a line that characterizes someone other than the human, or carries a credential, is named, rewritten to keep the instruction without the person or the secret, re-confirmed, and only then written — because a file that is gitignored by **default** is one declined offer away from committing a sentence about someone who never consented. `squad-onboard` offers **create** once, skippably, during onboarding, and reads an existing file silently thereafter; nothing else invokes this skill unprompted.

### The hook needs no change — verified, not assumed

`.squad/partner.md` was already reserved from broad auto-approval when the `.squad/` reservation shipped (hard rule #7, v0.4.1) — `hooks/permission-request.sh`'s `squad_grant` lists `.squad/partner.md` in its reserved-artifact case (`R3` in the §5.2 flowchart, `LOGIC.md`) alongside `goal.md`, `roster.json`, and `verification.md`, so every role write to it defers to the normal human permission flow, with zero lines changed for this rule. Confirmed by running the hook, not by reading it and assuming:

| Caller | Path spelling | Result |
| --- | --- | --- |
| A role scoped `file_scope: ["**"]` | `.squad/partner.md` | defers — reserved artifacts never consult `file_scope` |
| The same role | `./.squad/partner.md` | defers — `normalize_rel` collapses the leading `./` before the reservation check runs |
| A role's in-sandbox Bash (`cp`/`ln` into its own workspace) | any operand landing on `.squad/partner.md` | defers — the Bash surface takes the same `squad_grant` reservation path as Edit/Write |
| The main session itself | `.squad/partner.md` | defers — no `agent_type` on the call, so the hook never considers a grant at all |
| A role literally named `partner` | `.squad/partner.md` | defers — the reservation check runs before any per-role derivation could match a role's own name against this path; there is no derived-grant case for `partner.md` the way there is for a role's own `role-plan-<agent>.md` |

### Privacy — a default offer, not a mechanism

This is a model of a person living in a git repo, and §5.3 of the source paper flags such models as **dual-use**. The plugin does not make the file private by any enforced mechanism — it *offers* to keep it out of git, once, at creation, and the human can decline. The create flow's confirmation proposes the file write and the project `.gitignore` line `.squad/partner.md` as **one write set**: accepting both produces the private-by-default outcome; declining the ignore-line half while keeping the file is an explicit, informed opt-in to committing a model of the human. Say it exactly this way, every time it comes up — *"the plugin never commits it for you, and proposes the ignore line at creation"* — and never say "it is private," because that overstates what a proposed-and-declinable line actually guarantees.

Three honest limits, stated plainly rather than glossed — privacy and currency reappear as rows in "The honesty table" further below:

| Claim | What's actually true |
| --- | --- |
| Privacy | A **default offer**, not a mechanism — the plugin proposes the ignore line, it cannot enforce it. A user who wants the file committed removes the line deliberately, and nothing stops it either way. |
| Currency | Nothing verifies a statement in the file is still true of the human. Neither `Decide vs. ask` nor `Standing constraints` expire on a timer, and a belief in `Beliefs to check` doesn't either, until a role checks it or the human runs `update`. |
| Completeness | The model is only as good as what the human chose to say, and it cannot know what they didn't think to tell it. There is no seed question, no interrogation — `create` asks at most three skippable questions, on purpose. |

### Desiderata → hard rule → artifact

The paper apparatus, stated once here as a reference table — not repeated as recurring narrative through the rest of this document:

| Desideratum (Collins et al. §2.3) | Hard rule | Artifact |
| --- | --- | --- |
| 1 — "You understand me" | #12 | `.squad/partner.md` |
| 2 — "I understand you" | #11 | the engagement record (`.squad/role-plan-<role>.md`) |
| 3 — "We understand the world" | #13 | the belief ledger (`.squad/world/claims-*.md`) |
| §3.4 — the infrastructure layer | #14 / #15 | stop conditions + `.squad/verification.md` |
| — (operational bound, not a Collins et al. desideratum) | #16 | active-role count check (`squad-onboard`, `squad-role` preflight, `squad-roster` Add) |
| — (shared language, not a Collins et al. desideratum) | #17 | `.squad/ontology.md` |

## The squad ontology

Hard rule #17. Two roles that both write "new customer" can mean a first order on the account and a first order in the window, and both reports read as consistent until the numbers disagree. `.squad/ontology.md` is where the human writes down what the squad's words mean, once.

### The artifact

One `## Term: <key>` block per term (`Label`, `Kind`, `Definition` and `Source` required; `Avoid`, `Relates`, `Status` optional) and one `## Question: <key>` block per competency question (`Asks`, `Needs`). The annotated format, the seven kinds and every reason code live in `templates/ontology.md`, the one source for them. `Kind` is a closed set (actor, artifact, event, metric, state, system, thing) because an open one grows its own synonyms, which is the drift the file exists to stop. The file is committed with the project, belongs to the project rather than one squad (`squad-goal` never parks it), and has one editor: `squad-ontology`, on the human's confirmation.

### Why it is not the world model

The belief ledger (hard rule #13) and the ontology are separate files on purpose. A belief is a claim about the world: it needs a source and a grade, and two owners can dispute it. A definition is a decision about words: it needs the human's agreement, and nothing about the world can make it wrong, only unhelpful. Merging them would either demand evidence for a definition (there is none to give) or let a role "define" a term by asserting a belief about it (which is exactly a role redefining a word). Roles write beliefs; only the human writes meanings.

### Where it enters the lifecycle

No new beat anywhere. `squad-onboard` proposes 3 to 8 starting terms and 1 to 3 competency questions in the same message as the workstream decomposition, confirmed by the question that message already asks; skipping writes nothing. `squad-role` runs `ontology.sh --check` over a newly composed role goal and agent file, rewrites avoided words to the canonical label before the human sees the role, and proposes a term in its existing Confirm block when the role depends on an undefined noun. `squad-spawn` (and the workflow template, through `args.ontologyIndex`) computes `ontology.sh --index` once per dispatch and bakes it under `# Squad vocabulary`, before the world model, with three rules: use these meanings, do not use the avoided words, report a missing or wrong term in the hand-off Caveats instead of redefining it. An absent file, or one with no live valid term, leaves every prompt byte-identical.

### What it enforces, and what it merely asks

| Surface | Mechanism |
| --- | --- |
| Required fields, closed kinds, duplicate live keys, dangling relations, avoided-word collisions | Mechanical: `ontology.sh` marks the block invalid and keeps it out of `--index`, `--check` and `--skos` |
| No role writes `.squad/ontology.md` | Mechanical for automatic approval: the hook's `.squad/` reservation defers the write to the human. Instructed only on the Workflow path, where `acceptEdits` makes the hook inert |
| Roles use the defined meanings and avoid the avoided words | Instructed only, by the baked prompt |
| Drift in written files | Reported after the fact by `--check`; never blocked, never auto-fixed |
| Competency-question coverage | Mechanical, and only coverage: every needed term is defined and live. Not evidence the question can be answered, or answered correctly |

### Limits

- **No meaning check.** The parser checks that a definition is present, never that it is right, clear, or consistent in meaning with another definition.
- **Exact words only.** `--check` matches avoided words and phrases case-insensitively as whole words (ASCII case folding only). A plural, a paraphrase, or a phrase split across two lines is not seen.
- **Nothing blocks.** A role can still write an avoided word, and only a later `--check` would say so.
- **SKOS is lossy and one-way.** `--skos` drops kind, source, relation names, retired terms and questions, and nothing reads Turtle back. ADR 0005 records why Markdown stays the source of truth.
- **Snapshots do not carry it yet.** The exporter copies the goal and role goals into Claude Code and Codex snapshots, not `.squad/ontology.md`, and bakes no vocabulary section. Tracked in `docs/ROADMAP.md`.
- **Thin evidence.** The practices this borrows (a controlled vocabulary, avoided synonyms, competency questions, a human owner, a prompt projection) have small 2026 preprints and practitioner guidance behind them for multi-agent LLM work, not controlled studies. They are cheap to try and easy to remove; treat any gain as unmeasured.

## Skill onboarding

A role is not just a prompt — it can carry **onboarded skills**: external, open-source
skill or agent files a role researched, adapted, and had approved before its first run.
The rule of the flow is the same one the research verb applies to domain facts, turned
toward capability instead of belief: *don't reinvent the wheel — find an existing
open-source skill first, onboard it, and improve it; always keep attribution.*

**Research first, on two dimensions, always both.** `squad-role`'s Q8 never researches
only how a role *thinks* — it researches how the role *acts*, too. **Knowledge
skills** are frameworks, logic, and domain best practice; **execution skills** are how
the role actually performs its actions on whatever platform its purpose names —
official APIs, MCP servers, CLIs, bulk/export mechanics, platform documentation. Both
dimensions check the same curated source list first (`anthropics/skills`,
`addyosmani/agent-skills`, `msitarzewski/agency-agents`, `obra/superpowers`);
execution additionally checks official platform docs and MCP server registries, and a
how-to skill distilled from official docs still counts as research-first — the docs
are the source, attributed the same as any other. Nothing is authored fresh on either
dimension until its search comes back empty, stated plainly, per dimension. A role
with no platform to operate skips the execution dimension outright — there is nothing
to research — and says so rather than silently running only the knowledge search.

**The approval gate, and its two auto-approve channels.** Default is
`approval_mode: user` — the human approves each skill before it's onboarded, mirroring
the research verb's Gate 1 (`go` / `skip` / edit in the same reply). Auto-approval
(`approval_mode: auto`) fires only through one of two channels the human set up in
advance, never inferred mid-flow: a standing constraint in `.squad/partner.md`
authorizing skill onboarding without asking (hard rule #12 — told, not inferred), or
`skill_onboarding: auto` in the squad's own `.squad/goal.md` frontmatter, set once
during `squad-onboard` when the builder said so. Every entry records which mode
approved it and when. The same gate governs `squad-roster`'s Refresh-skills operation
below — an upgrade proposed later is still a proposal, never a silent overwrite.

**The execution gap is declared, never silently absent.** A role whose purpose names a
platform or tool it must operate may not close Q8 with zero execution skills and
nothing said about it. Either an execution skill gets onboarded, or the gap is
*declared*: a `## Declared capability gaps` section on the role's role-goal file, one
bullet per gap, plus a proposal for what would close it — an MCP server to connect, a
CLI to install — handed to `squad-env`'s existing contain/propose channel
(`global_needs`), the same mechanism that already proposes any other tool a role can't
provision for itself. Knowledge without hands is exactly the failure this closes: a
paid-media specialist with great frameworks and no way to actually operate the ad
platform is not a finished role, and this makes that gap visible instead of silent.

**Every onboarded skill ends with `## Provenance & limits`, or it is not onboarded.**
The block names every source searched — including the ones that came back empty — the
intake date, the skill's known limits, and a standing line that a better way is
assumed to exist somewhere the search didn't reach. This is a stated contract, not a
courtesy: `squad-roster`'s Add operation refuses to register a role's
`onboarded_skills` entry whose file on disk lacks this block, the same way it refuses
an ID collision or a missing required field.

**Storage layout.** An onboarded skill's rewritten SKILL.md lives at
`.squad/skills/<role-id>/<skill-name>/SKILL.md`, carrying a `Source:` attribution line
(the origin URL, or `original` if authored fresh) and the mandatory `## Provenance &
limits` block. The roster's `onboarded_skills` array (schema:
`schemas/roster.schema.json`) is the manifest — name, `kind` (`knowledge` |
`execution`), source, local path, purpose, approval mode, and approval timestamp — for
every skill a role has onboarded.

**Spawn injection, plus the step-further check.** `squad-spawn` bakes a
`# Your onboarded skills` section into a role's spawn prompt whenever its roster entry
has any — one line per skill (name, kind, absolute path, purpose) plus the
instruction to read each before starting. The same section — and the equivalent block
in the generated `.claude/agents/<role>.md` — carries a standing instruction: before
executing, ask *"could one more research step find a better way than my onboarded
method?"* If yes, and the step is cheap (one search, one doc lookup, one MCP
introspection call — never a second research pass), take it; record the answer either
way in the role's own engagement record `## Assumptions` (hard rule #11 — reused, not
reinvented: the same evidence-graded record every role already publishes before its
first write). Absent entries omit the whole section, the same absence contract every
other conditional spawn-prompt section in this plugin honors (see hard rule #4).
Humility is the point: a skill is only ever the best way *found at intake*, never
asserted as the best way that exists.

**Refresh closes the loop.** `squad-roster`'s Refresh-skills operation re-runs a
role's Q8 research against its *existing* onboarded set, diffs what comes back (a
better source found, the same source materially updated, a declared limit resolved,
or a declared capability gap now closeable), and proposes upgrades through the exact
same approval gate as first onboarding — never a silent swap. Worth running on an
Evergreen or Multi-use squad's natural cadence, and any time a declared capability gap
might have closed (a newly connected MCP server can unlock an execution skill that
didn't exist at intake).

**Export stance.** The manifest entries in `onboarded_skills` are part of the portable
contract and travel with the roster on export. The skill *payload* — the actual bytes
under `.squad/skills/**` — does not; vendoring it into export packages is a documented
follow-up (see `CHANGELOG.md` and `docs/ROADMAP.md`), not a v1.2.0 guarantee.

**None of this mints a new hard rule.** Same reasoning the research verb already
established: an optional, human-approved verb is an application of rules already on
the books, not a new invariant. #12 gives skill onboarding — and its refresh — their
auto-approve channels; #11 gives the step-further check and the Provenance & limits
contract their evidence-grading vocabulary and their home in the engagement record; #4
gives it the spawn-injection channel. The execution-gap declaration and the squad-card
narration (see `squad-onboard`'s "Narration — the squad card") are both optional,
human-visible surfacing — the same shape #12's ask-first surfacing already takes, not
a new obligation on the squad. Adding a hard rule for any of this would say the invariant
list grows with every new verb, which this repo has already refused twice and should
refuse a third time.

The whole flow — the five-seat cap firing at decomposition, research-first Q8 on both
dimensions, the execution-gap declaration, Provenance & limits, the step-further
check, the auto-approve channel, refresh, and the squad card — is worked end to end in
`examples/full-funnel-agency.md`, with the real roster and adapted skill files under
`examples/full-funnel-agency/`.

**This feature — and the squad-card narration standard shipping alongside it
(structural changes now print a compact, plain-language squad card: the goal, the seat
count, one line per role) — mint no new hard rule between them.** Same reasoning the
research verb already established (see "Guided domain research" above): an optional,
human-approved verb is an application of rules already on the books, not a new
invariant. #12 gives skill onboarding its two auto-approve channels, #4 gives it the
spawn-injection channel; the squad card is pure narration over state every one of these
artifacts already tracks. Adding a hard rule for "an optional skill an approved role may pick
up" would say the invariant list grows with every new verb, which this repo has already
refused once and should refuse again.

## The three modes

Mode is inferred from goal language by `squad-onboard`. User can override. Agent count is decoupled from mode — squad size is determined by goal decomposition and domain expertise required.

| Mode | Cadence | Primitive | Example goal shape |
| --- | --- | --- | --- |
| **One-time** | Single bounded push | Subagents (stable; optional `isolation: worktree` per subagent). For large fan-outs or when adversarial cross-checking adds value, an optional **dynamic Workflow** runtime (see ["Dynamic Workflows"](#dynamic-workflows--where-they-fit-and-where-they-dont) below). | "deliver ranked Klaviyo lifecycle fix list with revenue impact estimates within one week" |
| **Multi-use** | Ongoing build over multiple workstreams | Agent Teams (experimental, env-gated). Disjoint per-role `file_scope` coordinates ownership and hook auto-approval; `skills/squad-spawn/scripts/spawn.sh` optionally pre-creates one worktree per role for actual working-tree separation (it does not launch teammates). | "ship new homepage that converts at >5% by end of sprint" |
| **Evergreen** | Recurring, scheduled | `/loop` (in-session, 7-day max per `CronCreate` recurring-task expiry) **or** user-managed Routine / Desktop scheduled task (durable, configured by the user — plugin cannot create on their behalf) | "every Monday produce a 1-page competitor movement summary" |

Mode controls **cadence and persistence**. Agent count is set by the goal decomposition (how many parallel workstreams) and the domain expertise required (how many specializations).

## The ten skills

Every skill ships as `skills/<name>/SKILL.md` with YAML frontmatter conforming to the agentskills.io open spec. Claude-Code-specific behaviors live in companion scripts (e.g. `skills/squad-spawn/scripts/spawn.sh`, `skills/squad-env/scripts/provision.sh`, `skills/squad-verify/scripts/verify.sh`) or are gracefully degraded.

### 1. `squad-onboard`

**Trigger:** "I want to build…", "I need to ship…", "help me set up a weekly…", "audit this…", "do you have a goal?", first invocation in a project with no `.squad/`.

**Contract:**
1. Ask the one question: *"Do you have a goal?"*
2. Reformulate the user's answer into a measurable, time-bounded outcome (not an ask). Confirm before saving.
3. Infer mode (one-time / multi-use / evergreen) from goal shape — not asked. User can override.
4. Decompose the goal into parallel workstreams.
5. Propose role-need analysis: how many roles, what kinds. Hand off to `squad-role` for each.
6. Walk through permissions and any Agent Teams enablement needed.

**Writes:** `.squad/goal.md` (via `squad-goal`).

### 2. `squad-goal`

**Trigger:** "set the squad goal", "change the goal", "what's our goal", "show the goal".

**Contract:**
- Owns `.squad/goal.md` as the binding north-star constraint.
- Reads, writes, replaces, prints.
- Refuses to delete without confirmation.
- Used by `squad-onboard` (write at end of flow) and by `squad-spawn` (read before every spawn).

**Schema of `.squad/goal.md`:**
```markdown
---
mode: one-time | multi-use | evergreen
created: <ISO-8601 date>
target: <ISO-8601 deadline or "ongoing">
---

# Squad goal

<one outcome-framed paragraph, measurable, time-bounded>

## Definition of done

- <observable signal 1>
- <observable signal 2>
- <observable signal 3>

## Out of scope

- <explicit exclusions>
```

### 3. `squad-role`

**Trigger:** "generate a role", "add a teammate", "we need someone who…", invoked by `squad-onboard` for each proposed role.

**Contract:** Interactive flow per role:
1. *What does this role do?* (one-sentence purpose)
2. *What files does it own?* (glob patterns — drives `PermissionRequest` auto-approval)
3. *What tools does it need?* (allowlist for subagent frontmatter)
4. *What model is appropriate?* (`sonnet` | `opus` | `haiku` | `fable` | `inherit`, or a full model ID such as `claude-opus-5`). A role may also declare an optional `effort` tier (`low` | `medium` | `high` | `xhigh` | `max`, availability model-gated) — omitted, it inherits the session's.
5. *What scope does it own?* (workstream description, used to derive role goal)

Writes:
- `.claude/agents/<role-name>.md` — subagent definition using `templates/role-definition.md` schema
- `.squad/role-goal-<role-name>.md` — role goal derived from squad goal
- Registers entry in `.squad/roster.json` (via `squad-roster`)

**Output location note:** An earlier design placed generated roles at `agents/<role-name>.md` in the repo root. Claude Code scans `.claude/agents/` for project subagents (and `~/.claude/agents/` for user subagents), per [sub-agents doc](https://code.claude.com/docs/en/sub-agents#choose-the-subagent-scope). We use `.claude/agents/` so generated roles are discoverable without extra configuration.

### 4. `squad-spawn`

**Trigger:** "dispatch the squad", "spawn the team", "start the work", invoked by `squad-onboard` at end of onboarding.

**Contract:** Branches on mode.

```
Read .squad/goal.md  →  refuse if missing
Read .squad/roster.json  →  refuse if empty
Read .squad/role-goal-<role>.md for each active role

Switch on goal.mode:

  one-time:
    For each role: spawn subagent via Agent tool
    Spawn prompt = full text of goal.md + role-goal text + task description
    Subagents run sequentially or in parallel (orchestrator decides)
    If a generated role's .claude/agents/<role>.md sets `isolation: worktree`
      in its frontmatter, the subagent runs in a temporary git worktree
      (per sub-agents doc — frontmatter mechanism applies to subagents only,
      not to teammates). Since v2.1.203 the platform itself rejects Bash
      whose cwd resolves to the main checkout inside such a subagent, and
      since v2.1.216 it also rejects commands that redirect git out of the
      worktree (`git -C`, `--git-dir`, `GIT_DIR`/`GIT_WORK_TREE`, or a `cd`
      first) — the platform now enforces what hard rule #7 previously could
      only ask for.

  multi-use:
    Check $CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS
      Set to "1":
        Optionally invoke `skills/squad-spawn/scripts/spawn.sh` (it ONLY
        pre-creates one git worktree per active role under
        .claude/worktrees/<role>/ and emits
        JSON; it launches nothing and bakes no prompt). Then, as the team
        lead, orchestrate the Agent Team:
          - For each role, spawn a teammate referencing the subagent
            definition at .claude/agents/<role>.md by name (teammates are
            spawned by the lead in natural language — there is no
            `--worktree <role>` teammate-launch flag; that flag only starts
            standalone interactive sessions per the worktrees doc).
          - Coordinate writes (hard rule #7) via disjoint per-role
            `file_scope` (agent-teams doc: "break the work so each teammate
            owns a different set of files"). If you want a teammate to work
            inside its pre-created worktree, point it there explicitly using
            the path from spawn.sh's JSON — nothing wires that automatically.
          - Spawn prompt = goal.md + role-goal text + task description
            (hard rule #4 — the only reliable context channel)
        Note (per agent-teams doc): when a subagent definition is used as
          a teammate, `skills` and `mcpServers` frontmatter do not
          propagate; `tools` and `model` do; body is appended to the
          teammate's system prompt as additional instructions.
      Not set:
        Explain what Agent Teams adds (shared task list, mailbox, direct
          teammate-to-teammate messaging) and why it's experimental.
        Offer to write {"env": {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1"}}
          into ~/.claude/settings.json (with explicit consent in the same turn).
        If user accepts: write the setting; instruct user to restart Claude
          Code; resume on next session.
        If user declines: fall back to sequential subagents (One-time path)
          with a clear printed warning that mailbox / shared-task-list
          features are unavailable.

  evergreen:
    The plugin cannot create durable scheduled work on the user's behalf.
    It sets up the goal and roles, then surfaces three options for the
    user to choose, printing exact commands or steps for each:

    Option A — /loop (in-session, 7-day max):
      Print the exact slash command for the user to run, of the form:
        /loop <interval> <command-or-prompt>
      The recurring task lives in the current session, fires at the
      chosen interval, and auto-expires 7 days after creation
      (per scheduled-tasks doc). Requires the session to be open.

    Option B — Cloud Routine (durable, Anthropic-managed):
      The user creates this themselves. The plugin prints the steps to
      configure a routine via the user's Claude Code routines surface
      (CLI or dashboard, depending on the user's version). The plugin
      does NOT call any "schedule" tool — it instructs and confirms.

    Option C — Desktop scheduled task (durable, local):
      The plugin prints the steps for the user to configure a scheduled
      task in the Claude Code desktop app, with the squad goal and
      first-role spawn command pre-formatted for copy-paste.
```

**Hard rule #4:** the full text of `.squad/goal.md` and the relevant `.squad/role-goal-<role>.md` MUST be injected into every spawn prompt — that is the only channel of context from parent to subagent/teammate.

### 5. `squad-roster`

**Trigger:** "show the roster", "who's on the squad", "remove <role>", "what does <role> own".

**Contract:**
- Manages `.squad/roster.json` (source of truth, JSON for tooling)
- Auto-generates `.squad/roster.md` for human reading (regenerated on each write)
- Used by `squad-role` to register roles and by `squad-spawn` to enumerate active teammates; the `PermissionRequest` hook does not call this skill — it reads `.squad/roster.json` directly with `jq` to look up scope rules

**Schema of `.squad/roster.json`:**
```json
{
  "squad_goal_ref": ".squad/goal.md",
  "mode": "one-time | multi-use | evergreen",
  "created": "<ISO-8601>",
  "roles": [
    {
      "name": "klaviyo-data-puller",
      "purpose": "Extract flow performance, list health, deliverability from Klaviyo MCP",
      "agent_file": ".claude/agents/klaviyo-data-puller.md",
      "role_goal": ".squad/role-goal-klaviyo-data-puller.md",
      "file_scope": ["reports/klaviyo/**", "data/klaviyo/**"],
      "tools": ["Read", "Write", "Bash", "mcp__claude_ai_Klaviyo__*"],
      "model": "sonnet",
      "environment": {
        "workspace": ".squad/workspaces/klaviyo-data-puller/",
        "dirs": ["inputs", "outputs", "scratch"],
        "env": { "REPORT_DIR": "outputs" },
        "context": [{ "from": "data/klaviyo/**", "into": "inputs", "kind": "copy" }],
        "tools": [{ "name": "jq", "kind": "system", "verify": "command -v jq" }]
      },
      "active": true,
      "created": "<ISO-8601>"
    }
  ]
}
```

The `environment` block is **optional** — it is the role's sandbox spec (see `templates/roster.json` for the annotated canonical shape), materialized by `squad-env`/`provision.sh`. `workspace` must be project-relative (no `..`). The hook grants in-sandbox Edit/Write from `workspace` itself, so the sandbox never appears in `file_scope`. `dirs` are scaffolded subdirs; `env` is written to `<workspace>/env` and sourced (never exported globally); `context` seeds local reference material; `tools` declare readiness — `kind: "local"` installs into the sandbox, `kind: "system"`/`"mcp"` is never run and becomes a `global_need` proposed to the user.

### 6. `squad-env`

**Trigger:** "set up the workspaces", "provision the environments", "build each role's sandbox", "prepare the squad to run"; invoked by `squad-role` to derive a role's environment and by `squad-spawn` before dispatch.

**Contract:** Derives and materializes a per-role **sandbox** — the role's "ideal environment for operation," generated from the goal + role goal + `file_scope` + tools.

```
Read .squad/goal.md           →  refuse if missing
Read .squad/roster.json       →  refuse if no active roles

For each active role lacking an `environment`:
  Derive { workspace, dirs, env, context, tools } from the role goal + scope + tools

Run skills/squad-env/scripts/provision.sh (dry):
  Materialize (contained, run locally):
    - workspace dir + scaffolded `dirs` + role-local bin/
    - env file (SOURCED, never exported globally)
    - context (kind copy|link from in-project paths)
  Verify tools; classify the misses:
    - kind local + install targeting the sandbox  → local_plan (install INTO sandbox)
    - kind system | mcp | a network fetch         → global_needs (PROPOSE, never run)

Present the report; then:
  local_plan  → re-run provision.sh --install (one batch, contained autonomy)
  global_needs → print exact commands, ask the user (never run them)
```

**Writes:** the `environment` block into each role's `.squad/roster.json` entry (via `squad-roster`); the materialized sandbox under `.squad/workspaces/<role>/` (gitignored — the spec in `roster.json` is the committed source of truth).

**The sandbox is a filesystem-and-PATH boundary, not a kernel jail.** What it can contain: dirs, a sourced env file, a local tool prefix on `PATH`, locally-copied reference material. What it cannot contain — and therefore proposes — system packages, MCP servers, network fetches, and global/experimental flags. This split is hard rules #8 and #9.

### 7. `squad-verify`

**Trigger:** "verify the squad", "is the work done", "check the definition of done", "did we hit the goal"; `squad-spawn`'s per-spawn synthesis ends by handing off to it.

**Contract:** The supervision component. Synthesis summarizes; verification decides (hard rule #10).

```
Read .squad/goal.md           →  refuse if missing; point at squad-onboard
Read .squad/roster.json       →  refuse if no active roles; point at squad-role

Run skills/squad-verify/scripts/verify.sh (jq-based scaffold):
  - parse the goal's "## Definition of done" bullets
  - count deliverable files under each active role's file_scope
  - check role-goal presence per active role
  - emit JSON lines

For EACH definition-of-done signal:
  Gather evidence READ-ONLY (no file mutation, no Bash side effects)
  Mark PASS / FAIL / NEEDS-HUMAN
    — never guess: an unverifiable signal goes to NEEDS-HUMAN

Compute verdict: met | partial | unmet
  — met additionally requires escalations_open == 0 (hard rule #14);
    an open escalation makes `met` unreachable regardless of signals
    (partial if anything passed, unmet if nothing did)
Write .squad/verification.md (from templates/verification.md — frontmatter:
  verdict, verified_at, goal_mode, signals_pass/fail/human,
  escalations_open* / resolved_escalations — * omitted when unused)
```

**Writes:** `.squad/verification.md` **only** — it never modifies `goal.md` or `roster.json`. The verification report is the only authority for declaring the goal met; a squad's synthesized report is a summary, not a verdict.

### 8. `squad-world`

**Trigger:** "the squad should know X", "note that X is true", "what does the squad believe about X", "show the world model", "settle the disagreement about X", "research the domain first", "research whether X changed" — plus, for the **research** verb only, offered once automatically by `squad-onboard` right after the goal is confirmed, before decomposition. `seed`/`inspect`/`adjudicate`/`retire` are never onboarding steps; `research` is the one exception.

**Contract:** Five verbs over one shared ledger (`.squad/world/claims-<owner>.md`, hard rule #13):
- **seed** — the human states a belief; written straight to `claims-user.md`, no gate, the only file this skill writes freely.
- **inspect** — renders `world.sh`'s output as a table for the human: live beliefs by owner, disputed keys shown in full, invalid blocks with what they're missing, one summary line.
- **adjudicate** — the load-bearing verb for a dispute: shows both sides in full with provenance, the human rules, the ruling lands in `claims-user.md`, and every losing block is marked `superseded` with per-edit consent — never batched, never silent.
- **retire** — marks a belief `Status: retired`; nothing is ever deleted.
- **research** — the ledger's primary producer: findings from the world, not the human's own say-so. The only verb that writes `claims-research.md`, and only through its two human gates. See "Guided domain research — the research verb" above for the two gates, the four source classes, the grade ceiling, and the composition loop it feeds into `squad-onboard`/`squad-role`.

**Writes:** `.squad/world/claims-user.md` (seed, adjudicate rulings) · `.squad/world/claims-research.md` (research, gated, never freely) · a single-field `Status` edit inside another owner's `claims-<role>.md` during adjudicate, per-edit consent only. Never writes any role's `claims-<role>.md` beyond that one field, never writes `goal.md` or `roster.json`.

### 9. `squad-partner`

**Trigger:** "here's how I want you to work with me", "decide that without me next time", "always ask before X", "no vendor mentions ever, that's a standing rule", "check whether I'm right that X", "show my partner model", "update the partner model", "delete the partner model"; offered once, skippably, by `squad-onboard` during onboarding.

**Contract:** Four verbs over one artifact (`.squad/partner.md`, hard rule #12 — see "The partner model" above for the full schema and the hook verification, and "The honesty table" further below for what's enforced and what's asked):
- **create** — drafts the three sections from the conversation so far, then asks at most three skippable questions to fill real gaps, folds in the answers, proposes the file write and the `.gitignore` line as one write set, writes with `created`/`updated` both set to now.
- **show** — prints the file in full, plus a staleness note (never a nag) if `updated` is more than 30 days old. Absent file: points at `create`, does not offer to draft one outside that verb.
- **update** — diffs the proposed change against the section it lands in, gets an explicit confirm, writes, bumps `updated`, leaves `created` untouched.
- **delete** — requires the human to type the literal phrase `yes, delete`; any other reply, including a plain "yes", restates the requirement and waits again.

This is the second place in the plugin where the human is the artifact's own author, not a delegate acting for them (`squad-world`'s `claims-user.md` is the first, `squad-ontology`'s `.squad/ontology.md` the third) — the same skill-count criterion `CONTRIBUTING.md` states once.

**Writes:** `.squad/partner.md` only. Never re-read into a running role's context — `squad-spawn` bakes its full body into every spawn prompt at dispatch time (hard rule #4), because the gitignored-by-default file is typically absent inside a worktree. Never parked or switched with a squad. Carries no CI lint — a lint enforcing the shape of a file no machine parses would guard nothing, unlike the roster lint, which guards a hook.

### 10. `squad-ontology`

**Trigger:** "define first-time order", "what do we mean by X", "add a term", "that definition is wrong", "retire this term", "add a competency question", "show the vocabulary", "check these files for drift", "export the ontology as SKOS"; reached from `squad-onboard`'s decomposition step and `squad-role`'s Confirm block, both only on the human's confirmation.

**Contract:** Six verbs over one artifact (`.squad/ontology.md`, hard rule #17 — see "The squad ontology" above):
- **add / revise** — drafts a term block from the human's words, checks it against the live terms, shows the exact block or diff, writes on an explicit yes, and runs `ontology.sh` until the key prints as a `term`. A changed meaning is a retire plus a new key, never an in-place redefinition.
- **add a question** — appends a competency question and reports its coverage.
- **inspect** — prints `--index` exactly as the next dispatch will bake it, then invalid blocks, retired terms and uncovered questions.
- **check** — runs `--check` over files the human names and reports every drift line; edits a file only on the human's go.
- **retire** — sets `Status: retired` after listing the terms and questions that depend on it; never deletes.
- **export** — prints `--skos`, or writes it where the human says, and states what SKOS drops.

**Writes:** `.squad/ontology.md` only, and only after the human confirms the exact text. Its parser, `skills/squad-ontology/scripts/ontology.sh`, is read-only in every mode.

## The role-definition template (no shipped roles — why)

Shipping default roles (`frontend-dev`, `backend-dev`, `qa-engineer`, etc.) is the trap. Defaults bias every goal toward the shape the defaults assume. A Klaviyo lifecycle audit doesn't need a `backend-dev` — it needs an `audit-researcher`, a `compliance-checker`, and a `report-writer`. A weekly competitive intel loop doesn't need any of those — it needs a `scraper`, an `analyst`, and a `summariser`.

The plugin ships the **template** (`templates/role-definition.md`) — the schema that `squad-role` fills in. Every role the generator ever writes derives from that one file.

The template's frontmatter conforms to Claude Code's subagent spec (see [sub-agents](https://code.claude.com/docs/en/sub-agents#supported-frontmatter-fields)):

```yaml
---
name: <role-name>                # lowercase, hyphenated
description: <when to delegate>  # used by Claude for auto-delegation
tools: <comma-separated>         # allowlist
model: sonnet | opus | haiku | fable | inherit   # or a full model ID, e.g. claude-opus-5
effort: low | medium | high | xhigh | max        # optional; overrides session effort; availability is model-gated
isolation: worktree              # optional; One-time subagents only — Multi-use can use pre-created per-role worktrees
---
```

The body (system prompt) is composed by `squad-role` from the interactive answers, and includes an embedded reference to the role's goal file so the role sees its own goal on every invocation.

**Reusability note in every generated role file:** the role file works as both a subagent (via Agent tool) and as an Agent Teams teammate definition. When used as a teammate, the `skills` and `mcpServers` frontmatter fields do not propagate (per [agent-teams docs](https://code.claude.com/docs/en/agent-teams#use-subagent-definitions-for-teammates)); `tools` and `model` do; body becomes additional system prompt. Neither does `hooks:` — a teammate is a full session, so the Multi-use auto-approval policy has to live in the plugin's project-level hooks (see ["Agent Teams experimental status"](#agent-teams-experimental-status)), never in per-role frontmatter. A role's own `effort:` frontmatter isn't what governs a teammate either — a teammate inherits the **lead's** `effort` level, not its `/model` selection.

## The three hooks

Hooks provide **mechanical enforcement** — markdown rules in skills are aspirational; hooks are real. All three are registered in `plugin.json` so they install automatically.

### `SessionStart`

**Trigger:** Every new Claude Code session — `startup`, `resume`, `clear`, `compact` per [hooks doc](https://code.claude.com/docs/en/hooks). Per agent-teams doc, each Agent Teams teammate is "a separate Claude Code instance" that "loads the same project context as a regular session", so SessionStart fires for teammates too. Per sub-agents doc, **subagents are not separate sessions** — they receive a Task delegation message instead, and SessionStart does **not** fire for them. Their lifecycle event is `SubagentStart` (which fires in the parent session, not in the subagent's context).

**Script:** `hooks/session-start.sh`

**Behavior:**
- If `.squad/goal.md` exists: read it, return it in `hookSpecificOutput.additionalContext` so the goal is injected into the session's working context automatically.
- The hook keeps what it injects under 9,500 bytes, because Claude Code replaces any session-start context over 10,000 characters with a file path and a 2,000-character preview. It measures bytes because the limit's unit is not documented and no other unit can come out larger. The goal goes first and whole; the partner model takes what is left and is cut at a line break, or is named and left out, with a line saying which file to read. A goal that is itself too long is cut the same way and tells the reader to open `.squad/goal.md` before acting. A file written as one line too long to fit is cut between characters, so its start is still injected.
- If `.squad/goal.md` does not exist: return a one-line notice — *"no squad goal set — run /squad-os:squad-onboard"* — also via `additionalContext`.
- Always exit 0 (never block session start).

**Goal injection has two distinct mechanisms** (hard rule #4):
1. **Main session + Agent Teams teammates:** SessionStart hook injects goal via `additionalContext`. Automatic; user does not have to remember.
2. **Subagents (One-time mode and fallback path):** SessionStart does not fire. `squad-spawn` bakes the full text of `.squad/goal.md` and the relevant `.squad/role-goal-<role>.md` into the Task prompt string. This is the only reliable context channel from parent to subagent.

Both mechanisms produce the same end state — the worker sees the goal. They differ in *how* the goal gets there.

**Why it matters:** Hard rule #2 — no session starts without a goal in scope. For sessions and teammates the hook enforces it; for subagents `squad-spawn` enforces it via prompt-baking.

**Worker↔worker hand-offs ride the same channels.** Parent→worker context is solved above; worker→worker context uses the hand-off manifest (`templates/role-comm.md`): when a role's deliverable is ready for a downstream role, it writes `.squad/role-comm-<from>--<to>.md` — frontmatter (`from`/`to`/`status`), what's ready, how to consume, caveats. `squad-role` registers each role's outbox glob (`.squad/role-comm-<name>--*`) in its `file_scope`, so publishing auto-approves while writing *another* role's outbox defers — the segment-aware glob matcher makes forged hand-offs structurally impossible to auto-approve. Delivery is mode-appropriate: One-time subagents can't receive messages mid-run, so `squad-spawn` bakes ready manifests into the downstream spawn prompt (Channel B again) and `/squad-workflow` bakes them into each role's `args.handoffs`; Multi-use teammates message each other live and use the manifest as the durable record of what was handed off.

**Manifest lifecycle (staleness).** Manifests are per-*engagement* working state, not an archive. The dispatcher clears leftover manifests at the start of each fresh run — `squad-spawn` before dispatching (and at every Evergreen iteration), `/squad-workflow` unless `--chain` is passed — so a role is never baked a hand-off from a completed prior run. The exception is the deliberately chained run (a write-stage consuming a read-stage's output), where the previous stage's manifests *are* the input. The deliverables a cleared manifest pointed at are unaffected — they live in committed `file_scope` paths; only the routing note is discarded.

### `UserPromptSubmit`

**Trigger:** Every user turn ([hooks doc](https://code.claude.com/docs/en/hooks#userpromptsubmit)).

**Script:** `hooks/user-prompt-submit.sh`

**Behavior:**
- Read prompt from stdin.
- Read `.squad/goal.md` if it exists.
- Append a one-line context tag: `[squad goal in scope: <first 80 chars of goal>]` via `hookSpecificOutput.additionalContext`.
- **Do not block in v1.** Drift detection is a future feature; v1 is observational only.

**Why it matters:** The goal stays present in the model's working memory turn by turn, not just at session start. Drift becomes visible without being punishing.

### `PermissionRequest`

**Trigger:** Permission dialog about to appear for `Bash`, `Edit`, `Write` ([hooks doc](https://code.claude.com/docs/en/hooks)). The hook *fires* for all three (the `plugin.json` matcher is `Bash|Edit|Write`) and auto-approves on **two narrow surfaces**, deferring everything else to the user. Deferral is not denial: the human may approve an out-of-scope request through the normal permission dialog.

1. **`Edit`/`Write`** to a file inside the role's `file_scope` — *except* under `.squad/`, which is structurally reserved (see below).
2. **`Bash`** that is pure in-sandbox scaffolding — verb in `{mkdir, touch, cp, ln}`, every path operand resolving inside the role's `environment.workspace`, and no shell metacharacter (so containment is provable). This is hard rule #8 — the role working freely inside its sandbox.

Both surfaces share the same containment primitives (normalize-to-relative, reject `..` traversal, fail-closed on doubt). Destructive verbs, installs, network, and any operand outside the workspace are **not** on the Bash list by design — they are the provisioner's "propose to the user" path (hard rule #9), not the running role's. A role with no `environment.workspace` gets no Bash auto-approval at all. Since v1.0, both surfaces are additionally gated on hard rule #11 — the role's engagement record must exist first. One more grant sits alongside these two: the record's own path is auto-approved unconditionally, so a role always has a way to satisfy that gate (see "The plan gate and its bootstrap grant" below).

**Script:** `hooks/permission-request.sh`

**The `.squad/` auto-approval reservation (v0.4.1).** `.squad/` holds squad *state*, not work product, and matching it against `file_scope` was an automatic-approval hole: a role whose scope was broad — `**`, or `.squad/**` — matched, and so auto-approved writes to another role's hand-off outbox, another role's role goal, `goal.md`, `roster.json`, and `verification.md`. Since v0.4.1 the hook resolves `.squad/` paths on their own track, in this order:

1. the role's **own** engagement record, `.squad/role-plan-<agent_type>.md` → allow, **unconditionally** (v1.0, hard rule #11 — the bootstrap);
2. the role's **own** outbox, `.squad/role-comm-<agent_type>--*` → allow, but only once that record exists (v1.0 — publishing a hand-off is acting, so #11 applies);
3. any **reserved artifact** — `goal.md`, `roster.json`, `roster.md`, `verification.md`, `partner.md`, `role-goal-*`, `role-comm-*`, `role-plan-*`, `world/*`, `squads/*` → defer, and never eligible through step 4;
4. inside the role's **own** `environment.workspace` (hard rule #8) → allow;
5. anything else under `.squad/` → defer.

Steps 1 and 2 precede step 3 because both paths live inside namespaces step 3 reserves; a role receives automatic approval only for its own, since the name in the pattern is its own sanitized `agent_type`. Every automatic grant is derived from that `agent_type`, so the role cannot forge or widen it; step 3 precedes step 4 so a roster that points a sandbox at `.squad/` itself cannot make another role's contract paths automatically eligible. Human approval remains possible after deferral.

Two properties of this list are load-bearing enough to name separately, because each was violated in practice before v1.0 and each violation silently auto-approved access to `verification.md`. Hard rules #10 and #14 depend on those accesses being visible to the human rather than automatically granted:

- **It applies to both auto-approve surfaces, not just Edit/Write.** A `.squad/` operand of a scaffolding-Bash call takes the same five-step decision. `cp` and `ln` write real content, so a surface that checked only the workspace prefix was a full forgery channel for any roster declaring `workspace: ".squad"`.
- **It is decided on a normalized path.** The reservation is a textual prefix test, and a prefix test is only as strong as the set of spellings it recognizes. `//`, `/./`, and a leading `./` are collapsed before any containment check, so `./.squad/verification.md` cannot slip past the auto-approval rule written for `.squad/verification.md`. `..` is never resolved — only rejected — because resolving it textually would change what a path means across a symlink. Stated plainly, because the previous invariant was cleaner: this is a net *widening* of three derived paths (a role now gets automatic approval for its own record, outbox, and sandbox whether or not the human registered them) and a net *narrowing* of automatic eligibility everywhere else under `.squad/`.

**Agent-control files are never scope-approved (mechanically enforced by the Claude lifecycle hook).** A file scope is a claim on work product. Files that configure an agent harness, git, or CI decide what the next tool call may do — grant permissions, rewrite another role's prompt, run code on the next commit or push — so they are checked before the `.squad/` reservation and before `file_scope`, on both surfaces, and always defer. The list is exact, not a category: `.git/`, `.gitmodules`, `.githooks/`, `.husky/`, `.pre-commit-config.yaml`, `lefthook.yml`; `.github/`, `.gitlab-ci.yml`, `.circleci/`; `.claude/`, `.codex/`, `.agents/`, `.gemini/`, `.cursor/`, `.vscode/`, `.hermes/`, `.openclaw/`, `.claude-plugin/`, `.codex-plugin/`, `.mcp.json`; and the instruction files `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, `AGENTS.override.md`, `GEMINI.md`, `.hermes.md`, `.cursorrules`. A path defers when any of its segments is one of those names, at any depth, because a monorepo package or a submodule has its own hooks and workflows. Build files that can also run code (`package.json`, a `Makefile`) are ordinary work product and stay under `file_scope`. One exception: `spawn.sh` puts role worktrees under `.claude/worktrees/<role>/`, and a path there is judged by what it names inside the worktree, so `.claude/worktrees/alpha/src/app.ts` reaches `file_scope` while `.claude/worktrees/alpha/.claude/settings.json` defers.

**A protection is only as strong as the spellings it recognizes.** Every check above is a textual match, and a filesystem may treat two different texts as one file. The match is therefore case-insensitive (`.Claude/settings.json` is `.claude/settings.json` on a case-insensitive disk), and any casing of `.squad` other than the exact one defers instead of falling through to `file_scope`. The two aliasing mechanisms that are known are modelled: a case-insensitive disk folds U+017F to `s` and U+212A to `k`, and some filesystems ignore zero-width characters wherever they sit. A path with a non-ASCII byte is folded, stripped of every remaining non-ASCII byte, and checked again, so `.ſquad/verification.md`, `AGENTſ.md` and a zero-width character in front of `.git` all defer. Any other non-ASCII byte in a dot-segment defers too, because folding rules differ per filesystem and are not all modelled. Non-ASCII names elsewhere (`src/café.ts`, `docs/סיכום.md`) are ordinary work product.

**The plan gate and its bootstrap grant (hard rule #11).** Outside `.squad/`, both auto-approve surfaces — in-scope Edit/Write and in-sandbox Bash — are additionally conditioned on the role having published its engagement record at `.squad/role-plan-<agent_type>.md`. That path is checked inside the `.squad/` reservation above (`squad_grant`'s first case) and is granted **unconditionally** — the bootstrap: a role cannot publish its plan if publishing the plan required a plan. Everything else that isn't structurally reserved — its own hand-off outbox (gated the same way, inside `squad_grant`'s second case), in-scope Edit/Write outside `.squad/`, and in-sandbox Bash — waits on that record existing. The check itself is a bare file-existence test, not a schema validation: judging whether the plan is any good is `squad-verify`'s job (reading it as process evidence, LOGIC.md §5.2), not the hook's — a hook that could fail closed on a malformed record would be deny-shaped, and this plugin never denies. As everywhere else in this hook, the gate **defers, never denies**: a role that declines to declare gets exactly the behavior an out-of-scope write got in v0.4.x — the human is asked — which is also why no roster migration is needed to adopt it.

**Project-root resolution (v1.0).** A role running under `isolation: worktree` (hard rule #7) works in a git worktree, and its `.squad/` lives there, not in the main checkout. Resolving the project root solely from `$CLAUDE_PROJECT_DIR` is therefore unsafe: if that variable still points at the main checkout, the hook reads the wrong roster (or none) and every containment check — including the plan gate above — runs against the wrong root, so a worktree-isolated role would get **no auto-approval at all**. The hook now resolves the root from whichever of `$CLAUDE_PROJECT_DIR` or the hook input's `cwd` actually holds `.squad/roster.json`, preferring `$CLAUDE_PROJECT_DIR` and falling back to `cwd`. Both values come from Claude Code itself, not from the role, so neither is attacker-controlled; if neither holds a roster, the hook defers exactly as before.

**Behavior:**

- Parse the request JSON from stdin. Common input fields available across all hook events (per hooks doc) include `session_id`, `transcript_path`, `cwd`, `hook_event_name`, `permission_mode`, plus the optional `agent_id` and `agent_type` (the latter is present "when inside subagent" per hooks doc). Tool-related events additionally include `tool_name`, `tool_input`, `tool_use_id`.
- Resolve the project root from `$CLAUDE_PROJECT_DIR`, or the hook input's `cwd` if only that one holds `.squad/roster.json` (see "Project-root resolution" above).
- Read `.squad/roster.json` from the resolved root.
- Determine the active role:
  - **If `agent_type` is set on the hook input:** it identifies the active subagent. Per sub-agents doc, the subagent's frontmatter `name` value is what the hook receives as `agent_type`. Match this against the `roles[].name` entries in `roster.json` to find the role's `file_scope`.
  - **If `agent_type` is absent:** the call is from the main session. Skip auto-approval and defer to the user (no decision returned).
- Outside `.squad/`: check that the role's engagement record exists at `.squad/role-plan-<agent_type>.md` (the plan gate, hard rule #11) before considering scope or sandbox at all — no record, defer.
- Check if the requested file path matches the role's `file_scope` glob patterns.
- If match: return `{decision: {behavior: "allow"}}` via `hookSpecificOutput`.
- If no match: omit decision so normal permission flow runs (user prompted).
- For a `Bash` call, the plan gate is checked first, then look up the role's `environment.workspace` instead of `file_scope`: reject any shell metacharacter, require a scaffolding verb, and require every path operand to resolve inside the workspace — else defer.
- Fail-safe: any error path exits 0 with no decision so user is prompted (never silently allowed).

### What the gate decides, and what remains outside it

The plan gate is mechanical where it applies, and honestly limited where it doesn't. The full-detail source for the plan-gate rows in "The honesty table" further below:

| Surface | What's mechanically decided | What's outside that decision |
| --- | --- | --- |
| The gate itself | A bare file-existence check: `.squad/role-plan-<agent_type>.md` must exist before in-scope Edit/Write (outside `.squad/`) or in-sandbox Bash auto-approve. | Whether the record is honest, complete, or well-reasoned. The hook cannot distinguish a careful, evidence-graded plan from a one-line stub — that judgment belongs to `squad-verify`, reading the record as process evidence (LOGIC.md §5.2), not to this hook. |
| `acceptEdits` / `bypassPermissions`, including the Workflow dispatch path (see ["Dynamic Workflows"](#dynamic-workflows--where-they-fit-and-where-they-dont)) | Nothing — the gate is inert here. The session's own permission mode decides before this hook's decision is consulted (or overrides it; which of the two is not established — see the CHANGELOG's `acceptEdits` honesty fix). A role can write anywhere its `tools` allow, record or no record. | That the role plans first is asked of it by the baked spawn prompt's Step 0, not enforced by the hook, on this path. |
| Worktree isolation (hard rule #7) | Nothing mid-run from the main checkout. A worktree-isolated role's record lives in *that worktree's* `.squad/`, resolved via the `cwd` fallback above. It is gitignored, so merging the role's branch never carries it back — no git operation syncs it. | That record reaches the project root — and so becomes visible to a human or to `squad-verify` reading from the main checkout — only at collect time: `skills/squad-spawn/scripts/spawn.sh collect`, which `squad-spawn` runs once at synthesis and copies exactly `.squad/role-plan-<role>.md` per active role, newer-mtime wins. Not continuously while the role runs, and never automatically — a `squad-verify` run with no synthesis before it sees whatever the last collect left behind. |
| Escalation resolution (hard rules #14–#15) | `escalations_open` is a mechanical count over `status: escalated` records and `verification.md`'s `resolved_escalations` list. The record schema has no `resolved` status, and the hook never automatically approves a role writing `verification.md`. | The human can explicitly approve a deferred write to `verification.md`. Whether a role's `stop:` bound fires honestly is also unmonitored, and nothing stops a role from flipping its own `status: escalated` back to `active`. |

**Field confirmed:** `agent_type` is the correct identifier per both hooks doc (common input schema) and sub-agents doc ("Hooks receive this value as `agent_type`"). Not `subagent_type`, not `agent_name`, not `subagent_name`.

**Why it matters:** Roles have file scope, and the hook mechanically decides which
requests qualify for automatic approval. A role that owns `reports/**` gets no silent
auto-approval for `src/**`; the user is prompted and can override case by case. The
hook therefore creates a visible approval boundary, not a write firewall.

## Data files

All squad state lives under `.squad/` in the user's project. Generated role definitions live under `.claude/agents/` (so Claude Code's subagent scanner finds them).

```
<user-project>/
├── .squad/
│   ├── goal.md                          # squad-onboard writes; squad-goal owns
│   ├── partner.md                       # squad-partner writes; the human's own brief, told not inferred (rule #12) — one per project, survives park/switch, gitignored by default
│   ├── ontology.md                      # squad-ontology writes on the human's confirmation; one word, one meaning (rule #17) — one per project, survives park/switch, committed
│   ├── role-goal-<role-name>.md         # squad-role writes one per role
│   ├── role-plan-<role-name>.md         # the role itself writes it before its first act (rule #11)
│   ├── world/                           # the belief ledger (rule #13)
│   │   ├── claims-<role-name>.md        #   one per role — positional grant, own beliefs only
│   │   ├── claims-user.md               #   the human's beliefs + dispute rulings
│   │   └── claims-research.md           #   squad-world's research verb only, gated (absent until research runs)
│   ├── roster.json                      # squad-roster owns (source of truth)
│   ├── roster.md                        # squad-roster auto-generates (human view)
│   └── workspaces/                      # provision.sh materializes one sandbox per role
│       └── <role-name>/                 #   (gitignored, ephemeral — spec lives in roster.json)
│           ├── bin/                     #   role-local tools, prepended to PATH by env
│           ├── env                      #   sourced, never exported globally
│           ├── inputs/ outputs/ …       #   scaffolded `dirs`
│           └── .provisioned.json        #   receipt
└── .claude/
    ├── agents/
    │   ├── <role-name-1>.md             # squad-role writes; Claude Code scans
    │   ├── <role-name-2>.md
    │   └── …
    └── worktrees/                       # spawn.sh pre-creates one per active role
        └── <role-name>/                 #   (Multi-use only; gitignored, ephemeral)
```

Schemas for `goal.md` and `roster.json` are above. `role-goal-<role-name>.md` mirrors `goal.md` structure but scoped to one role's slice of the squad goal.

### Version control

`.squad/` mixes shared squad state with ephemeral working artifacts. The repo's `.gitignore` draws the line as follows (mirror these patterns in your own project's `.gitignore`):

| Path | Status | Why |
| --- | --- | --- |
| `.squad/goal.md` | **Commit** | The north-star outcome — the most important artifact in the repo. |
| `.squad/partner.md` | **Gitignore by default** | Models a living person, and §5.3 flags such models as dual-use. Privacy here is a **default offer, not a mechanism**: the `squad-partner` create flow proposes this line as one half of a single write set, alongside the file itself; a user who wants the file committed removes the line deliberately. Never parked (`squad-goal`'s park/switch) — it describes the human, not the squad. |
| `.squad/ontology.md` | **Commit** | The squad vocabulary (hard rule #17): what the project's words mean, agreed by the human. Not in the managed `.squad/.gitignore`. Never parked — like `partner.md`, it belongs to the project, not one squad. |
| `.squad/roster.json` | **Commit** | Source of truth for who's on the squad; needs to travel with the project. |
| `.squad/roster.md` | **Commit** | Auto-generated human view; committed for diff readability. |
| `.squad/role-goal-*.md` | **Commit** | Per-role goals — derived from squad goal but stable artifacts. |
| `.squad/verification.md` | **Commit** | The verdict of record (hard rule #10) — the evidence trail for "the goal is met" should travel with the project. Overwritten on each re-verify. |
| `.squad/world/claims-*.md` | **Commit** | The belief ledger (hard rule #13) — unlike the engagement record, this is **never cleared on dispatch**; accumulating is the point. Committed so the domain knowledge travels with the project the same way `goal.md` and `roster.json` do. Parked and restored with the squad by `squad-goal`'s park/switch operations (see "One active squad, many parked" below) — a parked squad's beliefs go with it, not left behind at `.squad/world/`. |
| `.squad/workspaces/<role>/` | **Gitignore** | Per-role sandboxes materialized by `provision.sh`; ephemeral, recreated on each provision. The `environment` spec in `roster.json` is the committed source of truth. |
| `.squad/role-comm-*` | **Gitignore** | Hand-off manifests (`role-comm-<from>--<to>.md`, shape: `templates/role-comm.md`) — per-run working state, overwritten each dispatch. The deliverables they point at live in committed `file_scope` paths; the manifest itself is ephemeral routing. |
| `.squad/role-plan-*` | **Gitignore** | The engagement record (hard rule #11) — `.squad/role-plan-<role>.md`, shape: `templates/role-plan.md`. Per-engagement working state: the role writes it before its first write anywhere else, the `PermissionRequest` hook gates on its existence, and the dispatcher clears the records of the roles it's about to (re)dispatch — same lifecycle as `role-comm-*` above. `squad-verify` quotes what must outlive it into `.squad/verification.md`'s `## Process` section. A record with `status: escalated` additionally blocks a `met` verdict until the human's ruling lands in `verification.md` — see "Escalation lifecycle" above (hard rules #14–#15). |
| `.claude/agents/<role>.md` | **Commit** | Generated subagent definitions are part of the project's reproducible setup; committing them lets a teammate clone and run the same squad. |
| `.claude/worktrees/<role>/` | **Gitignore** | Git worktrees `spawn.sh` pre-creates for Multi-use teammates (per worktrees-doc tip); ephemeral, recreated on each spawn. |
| `.claude/workflows/squad-dispatch.js` | **Commit** | Generated dynamic-Workflow dispatch script (One-time mode, optional); committing it makes the squad's fan-out rerunnable by anyone who clones. |
| `.squad/squads/<slug>/` | **Commit** | Parked squads (see below) — same commit-grade state as the active squad, just inactive. |

The shipped `.gitignore` matches exactly this policy. In a user's project, `squad-goal` writes a managed `.squad/.gitignore` when it first creates `.squad/`, covering the three per-run `.squad/` paths above (`role-plan-*`, `role-comm-*`, `workspaces/`); it never edits the project's root `.gitignore`, so `.claude/worktrees/` is left for the user to add, and `partner.md` is left to the ignore line `squad-partner` offers when that file is created (hard rule #12). Users who want their generated roles to stay private can move them to `~/.claude/agents/` instead (user scope) — Claude Code's subagent scanner finds both locations.

### One active squad, many parked

A project runs **one active squad**: `.squad/goal.md` and `.squad/roster.json` are what the hooks, scripts, and skills read, and concurrent squads would collide on `.claude/agents/` names and `agent_type` lookups in the permission hook. A second initiative parks the first instead of destroying it: `squad-goal`'s **park** operation moves the active squad's durable state (goal, roster, role-goals, verification, and its role files out of `.claude/agents/`) into `.squad/squads/<slug>/`; **switch** restores a parked squad to active (parking the current one first). Ephemeral state — hand-off manifests, sandboxes, worktrees — is never parked; it is cleared or re-provisioned on resume. Because the active squad always lives at the same paths, parking adds zero complexity to the hooks and scripts: they remain single-squad readers.

## Sequence diagram

Goal injection differs between the main session / teammates (SessionStart hook) and subagents (prompt-baking). The diagram shows both.

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Onboard as squad-onboard
    participant Goal as squad-goal
    participant Role as squad-role
    participant Roster as squad-roster
    participant Spawn as squad-spawn
    participant Main as Main session
    participant SessionHook as SessionStart hook
    participant PromptHook as UserPromptSubmit hook
    participant PermHook as PermissionRequest hook
    participant Subagent as Subagent (one-time)
    participant Teammate as Agent Teams teammate (multi-use)

    Note over Main,SessionHook: At session start
    Main->>SessionHook: SessionStart fires (startup/resume)
    SessionHook->>Main: inject .squad/goal.md via additionalContext

    User->>Onboard: "I want to <X>"
    Onboard->>User: "Do you have a goal?"
    User->>Onboard: <user input>
    Onboard->>Onboard: reformulate as outcome, infer mode, confirm
    Onboard->>Goal: write .squad/goal.md
    Onboard->>Onboard: decompose into workstreams
    Onboard->>Role: generate role 1
    Role->>User: interactive questions per role
    Role->>Roster: register in .squad/roster.json
    Role->>Role: write .claude/agents/<name>.md + .squad/role-goal-<name>.md
    Onboard->>Role: generate role 2, role 3, …
    Onboard->>Spawn: dispatch the squad
    Spawn->>Goal: read .squad/goal.md
    Spawn->>Roster: read .squad/roster.json

    alt mode = one-time (subagents — SessionStart does NOT fire)
        Spawn->>Subagent: Task spawn with goal.md + role-goal.md baked into the Task prompt string (hard rule #4)
        Note right of Subagent: Subagent's context comes from the<br/>Task delegation message — there is<br/>no SessionStart hook to rely on.
    else mode = multi-use (Agent Teams teammates — SessionStart fires)
        Spawn->>Teammate: lead spawns each teammate (Agent Team) referencing .claude/agents/<role>.md by name, with a prompt containing goal.md + role-goal.md, with spawn.sh having optionally pre-created a worktree per role
        Teammate->>SessionHook: SessionStart fires (teammate is a full Claude session)
        SessionHook->>Teammate: inject .squad/goal.md via additionalContext (redundant with prompt-baking — belt and suspenders)
    end

    Note over PromptHook,PermHook: Per-turn enforcement once the worker is running

    User->>PromptHook: prompt submitted (main session)
    PromptHook->>Main: append [squad goal in scope: …] tag via additionalContext
    Main->>PermHook: tool call requesting Bash/Edit/Write
    PermHook->>Roster: look up role by agent_type, check file_scope
    alt agent_type set and path in scope
        PermHook->>Main: decision: allow
    else agent_type absent or path out of scope
        PermHook->>User: defer — user prompted
    end

    Subagent-->>Main: deliverable summary
    Teammate-->>Main: deliverable summary
    Main->>User: synthesised result
```

## Agent Teams experimental status

[Agent Teams](https://code.claude.com/docs/en/agent-teams) is explicitly experimental and disabled by default. The plugin handles this in `squad-spawn`:

1. Read `$CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` from environment.
2. If `1` and mode is `multi-use`: proceed with Agent Teams path. Disjoint per-role `file_scope` coordinates ownership and auto-approval eligibility (agent-teams doc: "break the work so each teammate owns a different set of files"); it does not itself isolate files. `skills/squad-spawn/scripts/spawn.sh` can pre-create one git worktree per role as a working directory for actual working-tree separation, but launches no teammate; there is no `--worktree <role>` teammate-launch flag (that flag only starts standalone interactive sessions per the worktrees doc). The subagent-frontmatter `isolation: worktree` field is documented for subagents (One-time path), not teammates.
3. If unset or `0` and mode is `multi-use`:
   - Print a short explanation of what Agent Teams adds (shared task list, mailbox, direct teammate-to-teammate messaging).
   - Offer to add `{"env": {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1"}}` to `~/.claude/settings.json` (asks consent first).
   - If user accepts: write the setting; instruct user to restart Claude Code; resume on next session.
   - If user declines: fall back to **sequential subagents** with a clear printed warning that mailbox / shared-task-list features are unavailable and the run will be slower than a true team.

The plugin never writes to `settings.json` without explicit user consent in the same turn.

**The teammate-inheritance gap.** The `skills`/`mcpServers` frontmatter fields not propagating to a teammate (reusability note above) has company: `hooks:` in a role's frontmatter would not fire for a teammate either — per [agent-teams docs](https://code.claude.com/docs/en/agent-teams#use-subagent-definitions-for-teammates), only `tools` and `model` are honored. Because this plugin's context and auto-approval behavior lives in hooks, that rules out per-role `hooks:` frontmatter on the Multi-use path — the behavior has to live in the three project-level hooks (`SessionStart`, `UserPromptSubmit`, `PermissionRequest`) documented above, which do fire for a teammate because a teammate is a full Claude Code session. One more asymmetry worth knowing: a teammate inherits the lead's `effort` level, but not its `/model` selection.

## Dynamic Workflows — where they fit (and where they don't)

A [dynamic Workflow](https://code.claude.com/docs/en/workflows) is a JavaScript script the Claude Code runtime executes to orchestrate subagents at scale (deterministic fan-out, branching, loops; intermediate results held in script variables). Squad OS integrates it as an **optional dispatch backend for One-time mode** — surfaced by the `/squad-os:squad-workflow` command and the canonical script `templates/squad-dispatch.workflow.js`.

### Where it fits: One-time only

| Mode | Workflow fit | Why |
| --- | --- | --- |
| **One-time** | ✅ Optional backend | One-time *is* fan-out N independent role-subagents then synthesize — exactly the workflow sweet spot. A workflow makes it deterministic, structured, and resumable. |
| **Multi-use** | ❌ Stays Agent Teams | Workflows forbid mid-run user input; Multi-use is interactive (shared task list, mailbox, address-a-teammate-by-name). The two are opposites. |
| **Evergreen** | ❌ Stays `/loop` + Routines | A workflow is not a scheduler. Scheduling stays with `/loop`, cloud Routines, or a desktop task. |

### What it solves (vs the default direct-`Agent` One-time path)

The default One-time path asks the orchestrator to remember, turn by turn, to batch all `Agent` calls, wait, then re-read every `file_scope` and synthesize. A workflow closes those gaps:

- **Deterministic fan-out** — one `agent()` per active role, every run, not model judgment.
- **Structured hand-off** — each role returns a schema'd `{role, summary, artifacts, status, follow_ups}` result, so synthesis is mechanical instead of free-text scraping.
- **Intermediate results off-context** — they live in a script variable; the main session's context holds only the final synthesis.
- **In-session resume** — a long N-role run survives interruption within the same session (it does **not** resume across a Claude Code restart).
- **Scale** — up to 16 concurrent agents and 1,000 agents total per run (a "large workflow" warning fires past 25 agents or 1.5M projected tokens), well past what hand-issued `Agent` calls comfortably manage.

A 2–3 role squad does **not** need this; the direct-`Agent` path stays the default. The workflow earns its overhead at 4+ roles or when adversarial cross-checking adds value.

### The constraints that shaped the integration (all verified against the docs)

1. **A skill cannot launch a workflow.** Triggers are: the literal keyword `workflow` in a user prompt, `/effort ultracode`, a bundled command, or a saved `/<name>` command — and each run needs user approval. So `squad-spawn` cannot silently escalate into a workflow; it *points the user* at `/squad-os:squad-workflow`, which is the user-triggered entry.
2. **Workflow subagents run in `acceptEdits`.** They always run in that mode and inherit the session's tool allowlist, whatever the session's own mode is — so their file edits are auto-approved and a role's writes are **not gated by its `file_scope`** on this path. Whether the `PermissionRequest` hook never fires for a workflow subagent, or fires and is simply overridden by `acceptEdits`, is **not established** — assume neither; what is certain is the effect, so do not rely on the file-scope auto-approval gate here. That removes the plugin's visible per-role approval boundary on this path. Compensating design: the dispatch workflow fans out **read/analyze** roles that write only inside their own `file_scope` by instruction. Roles that mutate shared code stay on the `PermissionRequest`-eligible `squad-spawn` path, or run as their own write-stage workflow with a sign-off gate between stages.
3. **No filesystem access in the script.** A workflow script can't read `.squad/`. So `/squad-os:squad-workflow` bakes the goal text, each role's role-goal, `file_scope`, and task into the workflow's `args` (this *is* hard rule #4); the spawned agents, being real subagents, additionally re-read the files.
4. **Availability.** Requires Claude Code v2.1.154+; available on all paid plans, with Anthropic API access, and on Amazon Bedrock, Google Cloud's Agent Platform, and Microsoft Foundry (on Pro, enable from the Dynamic workflows row in `/config`); org-disablable. The command detects unavailability and **falls back** to the direct-`Agent` One-time path.

### How a dispatch runs

`/squad-os:squad-workflow` preflights (goal + roster + mode=one-time), gates on availability and squad size, briefs the user on the `acceptEdits` posture, assembles `args` from the live roster, then authors/runs a script shaped like `templates/squad-dispatch.workflow.js`: one `agent()` per active role with `agentType` set to the role name (so `.claude/agents/<name>.md` loads) and a structured-output schema, then a synthesis phase. With `--save`, the concrete script is written to `.claude/workflows/squad-dispatch.js` (committed, rerunnable — regenerate when the roster changes).

## Cross-tool portability

Per the agentskills.io spec, the SKILL.md bodies contain no Claude-Code-specific behavior. Claude-Code-specific concerns:

- **Agent Teams enablement** — the env check lives in `skills/squad-spawn/scripts/spawn.sh`, not in the skill body.
- **Worktree pre-creation** — `skills/squad-spawn/scripts/spawn.sh` runs `git worktree add` to pre-create one optional working directory per role. It launches no teammate, and there is no `--worktree` teammate-launch flag.
- **`/loop` and Routines** — referenced in `squad-spawn` body, but the skill degrades gracefully on non-Claude-Code tools (it would describe scheduling abstractly).
- **Hook installation** — done by `plugin.json`, not the skills.

A user running these skills under a different agent runner gets the discipline (one-question goal flow, outcome reformulation, mode inference, role generation, prompt-baking) without the Claude-Code-specific orchestration.

## Failure modes

| Failure | Behavior |
| --- | --- |
| `squad-spawn` invoked with no `.squad/goal.md` | Refuse, point user at `/squad-os:squad-onboard` |
| `squad-spawn` invoked with empty `.squad/roster.json` | Refuse, point user at `squad-role` |
| Agent Teams env unset in multi-use mode | Offer to enable; fall back to sequential subagents on decline |
| `PermissionRequest` hook errors | Exit 0 with no decision — user prompted, never silently allowed |
| `SessionStart` hook errors | Exit 0 — never block session start |
| `UserPromptSubmit` hook errors | Exit 0 — never block user turns (v1 is observational) |
| `squad-role` invoked with no goal | Refuse, point user at `squad-onboard` |
| Role name collision in `.claude/agents/` | Refuse, prompt user to choose a different name |

## Footprint

What hard rules #14–#15 cost a human, stated as plainly as what they buy:

> Zero new setup questions; one new mandatory friction point at verification, placed deliberately at the exact moment a tired human wants to rubber-stamp. That is the design working, and it is a real cost.

## The honesty table

Every "what's enforced, and what's merely asked" surface this plugin has, assembled here in one place. Each row already has a fuller local treatment — the surrounding mechanism, the code path, sometimes a worked example — at the section its rule number points to; this table exists so a reader doesn't have to find every edge of a mechanism by reading nine hundred lines. **Cut this section and the document loses its best feature.**

| Rule | Surface | What's enforced | What's merely asked |
| --- | --- | --- | --- |
| #11 | The plan gate itself | A bare file-existence check on `.squad/role-plan-<agent_type>.md`, required before in-scope Edit/Write (outside `.squad/`) or in-sandbox Bash auto-approves. | Whether the record is honest, complete, or well-reasoned. The hook cannot tell a careful, evidence-graded plan from a one-line stub — that judgment is `squad-verify`'s, reading the record as process evidence, not the hook's. |
| #11 | `acceptEdits` / `bypassPermissions`, including the Workflow dispatch path | Nothing — **the gate is inert here.** The session's own permission mode decides before this hook's decision is consulted (or overrides it; which of the two is not established — assume neither). | That the role plans first is asked of it by the baked spawn prompt's Step 0, not enforced by the hook, on this path. |
| #7 / #11 / #13 | Worktree isolation | Nothing mid-run from the main checkout. A worktree-isolated role's engagement record *and* its belief-ledger claims file both live in that worktree's own `.squad/`, gitignored, invisible at the project root while the role runs. | **Both reach the root only at collect time**, not mid-run: `spawn.sh collect` copies `.squad/role-plan-<role>.md` and `.squad/world/claims-<role>.md` per active role, newer-mtime wins — run once at synthesis, never continuously, never automatically. A `squad-verify` run with no synthesis before it sees whatever the last collect left behind. |
| #14 / #15 | Escalation resolution — the ruling | `escalations_open` is a mechanical set difference, the record's status enum has no `resolved` value, and the hook never automatically approves a role writing `verification.md`. | A human may approve a deferred direct write. Whether a role's `stop:` bound fires honestly is unmonitored, and **a role can flip its own `status: escalated` back to `active`** — behaviorally identical to never having stopped. |
| #14 | Stop conditions themselves | `needs:` preconditions are checked at `squad-spawn`'s dispatch triage, and again by the role itself at the start of its run. | `stop:` bounds are **self-policed, not hook-enforced** — the role checks its own mid-run bound against its own conduct; there is no external monitor for it, ever. |
| #12 | Partner-model privacy | Nothing. The plugin cannot enforce a `.gitignore` line — it can only propose one, once, at creation, as one half of the same write set as the file itself. | Privacy here is **a default offer, not a mechanism.** Declining the line while keeping the file is an informed, explicit opt-in to committing a model of a person — never described in this repo as "private," only as an offer that can be declined. |
| #12 | Partner-model currency | Nothing. No section of `.squad/partner.md` expires on a timer. | Whether a line is still true of the human — nothing re-checks `Standing constraints`, and a `Beliefs to check` entry stays unchecked until a role happens to touch it or the human runs `update`. |
| #12 | Expertise adaptation | Nothing, on purpose. No `## Expertise` section shipped; no mechanism reads a self-graded skill level; **nothing in this plugin adapts explanation depth to expertise.** | Nothing either. This is the one paper desideratum (*"adapts strategy to an expert versus a layperson"*) the design cut rather than asked of a role — a self-graded skill level is never checked against a consequence, so there was nothing honest to ask for. |
| #13 | The four required belief fields | `world.sh`'s parser: a block missing `Claim`, `Source`, `Grade`, or `Observed` is invalid, counted, and excluded from every projected index — it never reaches a prompt. | Whether `Source:` is true, `Grade:` is honest, or `Claim:` is actually falsifiable. **Belief grades are self-reported**; the parser reads text, it has no way to check the world. |
| #13 | Conflict detection (`disputed`) | Derived, mechanically, from two `live` blocks sharing the identical key across different owners' files — never a field a role can set or clear to fake or hide a dispute. | **Only identically-keyed beliefs are ever compared.** Two roles contradicting each other in different words, under different keys, go unnoticed — the ledger catches key collisions, not disagreement. |
| #13 (research) | The composition loop | Nothing. **There is no artifact of the priors-only decomposition to diff against**, so no script, hook, or test can confirm a rewrite rule fired, that a citation belongs to the workstream it's stapled to, or that the printed delta line is true. | Whether the decomposition was actually *rewritten* by research rather than generated from priors and decorated with belief keys afterward — the feature's entire justification, carried by `squad-onboard`'s skill body alone. |
| #17 | Vocabulary validation | `ontology.sh`'s parser: a term missing a required field, with a kind or status outside its closed set, sharing a live key, relating to a term that is not live, or avoiding a word that is another term's key, label or avoided word is invalid and reaches no prompt, drift check or export. The hook defers any role write to `.squad/ontology.md`. | Whether a definition is right. The parser checks presence and form, never meaning. On the Workflow path (`acceptEdits`) the no-write rule is carried by the prompt alone. |
| #17 | Vocabulary use | Nothing at write time. `ontology.sh --check` reports avoided words in the files it is pointed at, after the fact. | That roles use the defined meanings and avoid the avoided words — the baked prompt asks; nothing blocks. A paraphrase or plural of an avoided word is never detected. |
| #13 (research) | The R2 contradiction stop | Nothing. `world.sh` has no R2 check of any kind — **the stop is an instruction, not a mechanism**: it lives entirely in `squad-world`'s skill body, applied in the main session before Gate 2. | Whether the check actually ran, and whether it caught every genuine contradiction. |

## What v1.0 deliberately does not do

- **No drift blocking.** `UserPromptSubmit` stays observational — it tags every turn with the goal, it never refuses one. Drift policy is a future release.
- **No plan-gated two-stage dispatch.** Deferred to v1.1, not cut. The keep/kill review found it doubles dispatch cost for the gated role and recurs as a decline-by-default offer every engagement, while the engagement record, the hook gate, and the verify integration this release ships already stand without it — see `docs/ROADMAP.md`, ranked gap 8.
- **No semantic contradiction detection.** The belief ledger's `disputed` check is a key-equality test, not a meaning check — see "The honesty table" above.
- **No TTL on beliefs.** A belief observed a year ago is still `live` until something contests or retires it; nothing ages it out on a timer.
- **No expertise-adaptation.** Cut deliberately, not merely unbuilt — see "The honesty table" and "The partner model" above.
- **No explicit-ask emission from the hook.** `PermissionRequest` never reads `.squad/partner.md`'s "Decide vs. ask" list; surfacing an ask-first item is entirely the role's own self-report in its baked prompt, never a hook decision.
- **No vocabulary in exported snapshots.** Claude Code and Codex snapshots do not carry `.squad/ontology.md` or bake its index yet — see `docs/ROADMAP.md`.
- **No cross-squad belief merge.** A parked squad's ledger travels with it under `.squad/squads/<slug>/world/`; nothing merges two squads' beliefs into one on switch or restore.
- **Squad-of-squads still unmodelled.** Subagents can't spawn subagents (per docs); v1.0 does not model nested squads.
- **No cross-session role memory.** `memory:` is a documented subagent frontmatter field — a persistent per-agent directory, scoped `user`/`project`/`local` — available to any generated role, but `squad-role` still does not set it. Future flag.
- **No automatic mode escalation.** If a One-time squad turns into a Multi-use one, the human re-runs `squad-onboard`. No silent migration.
- **Roster sync still local.** All state lives under `.squad/`; nothing syncs it across machines or teammates.

## Version targets

These are the features the plugin leans on and the surfaces that gate them. Where a version number below is quoted from the feature's own documentation it is exact; where none is given, treat the requirement as "a recent Claude Code" and check your installed `claude --version`:

- `/loop` (Evergreen mode option) — in-session recurring task
- **Agent Teams** (Multi-use mode) — experimental, env-gated by `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`
- **Dynamic Workflows** (optional One-time dispatch) — **requires v2.1.154+; available on all paid plans, with Anthropic API access, and on Amazon Bedrock, Google Cloud's Agent Platform, and Microsoft Foundry**, can be org-disabled (`disableWorkflows` / `CLAUDE_CODE_DISABLE_WORKFLOWS`). See ["Dynamic Workflows"](#dynamic-workflows--where-they-fit-and-where-they-dont).
- Plugin manifest follows the schema documented at [plugin-marketplaces](https://code.claude.com/docs/en/plugin-marketplaces)

The plugin gracefully degrades on surfaces it can't reach: missing Agent Teams falls back to subagents; missing/disabled Workflows falls back to the direct-`Agent` One-time path.
