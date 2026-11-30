# ADR 0005: The squad ontology is Markdown, exported to SKOS

- Status: accepted
- Date: 2026-11-30

## Context

Roles in one squad write about the same things in different words, and the same word
with different meanings: "new customer" as a first order on the account in one report
and a first order in the window in another. Nothing in the plugin pinned a meaning down.
Hard rule #17 (one word, one meaning) adds a vocabulary the human owns,
`.squad/ontology.md`, which every spawn prompt carries.

Two questions needed a decision: what format is the source of truth, and whether the
vocabulary belongs inside the belief ledger (`.squad/world/`, hard rule #13).

The evidence that a shared vocabulary helps multi-agent LLM work is thin: small 2026
preprints and practitioner guidance, no controlled studies. The design therefore had to
stay cheap to adopt and cheap to remove.

## Decision

**Markdown is the source of truth.** One `## Term:` block per term with `Label`,
`Kind`, `Definition`, `Source` (required) and `Avoid`, `Relates`, `Status` (optional),
plus `## Question:` blocks for competency questions. The same block-and-field shape as
the belief ledger, parsed by a read-only Bash, awk and jq script (`ontology.sh`) that
shares `world.sh`'s conventions: it runs from the project root and writes no file, a
block ends at the next heading of any level, an invalid block is reported with its
reasons and kept out of every projection, the default output is JSON lines with the
summary last, and a missing file prints nothing. `ontology.sh` also does three things
`world.sh` does not: it skips blocks inside HTML comments and fenced code, turns control
characters into spaces, and limits field length. The format is documented once, in
`templates/ontology.md`.

**SKOS Turtle is an export, never an input.** `ontology.sh --skos` emits
`skos:Concept`, `skos:prefLabel`, `skos:definition`, `skos:hiddenLabel` and
`skos:related` for live valid terms, with no dependency beyond awk. Nothing reads Turtle
back.

**The ontology is a separate file from the belief ledger.** A belief is a claim about
the world: it carries a source and an evidence grade, any role may assert one, and two
owners can dispute it. A definition is a decision about words: it needs the human's
agreement, not evidence, and no role may write it. Mixing them would either demand
evidence that a definition cannot have, or let a role redefine a word by asserting a
belief about it.

## Alternatives considered

- **OWL or Turtle as the source (rejected).** Formally richer and directly loadable by
  reasoners. But the author is a human editing a file in a project repository, and every
  other human-authored artifact here (`goal.md`, `partner.md`, `claims-user.md`) is
  Markdown. Turtle adds a syntax the human must learn, a parser dependency the shared
  runtime does not have (Bash, awk and jq only), and expressiveness (classes,
  restrictions, inference) that nothing in the lifecycle would use. A spawn prompt
  needs one line per term, not a class hierarchy.
- **Terms as belief blocks in `.squad/world/` (rejected).** Reuses an existing parser,
  but a role could then write a definition into its own claims file, and the ledger's
  dispute and grade machinery would apply to something that is not a claim.
- **No file; definitions inside `goal.md` (rejected).** The goal is one squad's
  outcome; the vocabulary outlives a squad (it is never parked) and needs machine
  validation the goal does not get.

## Consequences

- The human edits plain text, and `ontology.sh` validates it on every run. Invalid
  blocks never reach a prompt.
- The SKOS export is lossy by design: kind, source, relation names, retired terms and
  questions do not survive it. Anyone who needs a formal ontology can start from the
  export, but the Markdown stays authoritative.
- A second parser (`ontology.sh`) now lives beside `world.sh` with the shared
  conventions listed above. Sharing code between them is possible later; today each is
  self-contained, like every other skill script.
- Exported snapshots do not carry the ontology yet. Tracked in `docs/ROADMAP.md`.
