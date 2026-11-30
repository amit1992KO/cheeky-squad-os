<!--
The squad ontology: one word, one meaning (hard rule #17).
Path: .squad/ontology.md

Who writes it: the HUMAN, and only the human. The squad-ontology skill
  writes it from the main session, on the human's instruction and after
  the human confirms the exact block. squad-onboard writes the starting
  vocabulary the human confirmed one line per block. No role ever writes it:
  hooks/permission-request.sh reserves every .squad/ path that is not a
  role's own derived file, so a role's Write, Edit or Bash write to this
  path defers to the human instead of being granted, whatever the role's
  file scope says.

Roles never redefine a term. A role that needs a term this file lacks,
  or thinks a definition is wrong, says so in the `## Caveats` section of
  its hand-off manifest and in its final report. The human decides.

Who reads it: skills/squad-ontology/scripts/ontology.sh, read-only. It
  validates every block, prints the parse as JSON lines, projects the
  live terms into the `--index` text a spawn prompt pastes in, reports
  uses of avoided words in other files (`--check`), and exports SKOS
  Turtle (`--skos`). The human reads it directly too.

Lifecycle: COMMITTED with the project. It is not in the managed
  .squad/.gitignore. Like .squad/partner.md it belongs to the project,
  not to one squad: squad-goal never parks, moves or restores it.

THE FORMAT. One block per term or question. A block starts at its
`## Term:` or `## Question:` heading and ends at the next markdown
heading of ANY level, so a field line under an unrelated heading never
completes a block. Each field is ONE line.

Hidden text is hidden from the parser too, as a Markdown preview hides it:
  - A block inside an HTML comment, or inside a fenced code block (``` or
    ~~~), is not read. Wrap a block in a comment to disable it. A comment
    that hides blocks starts on its own line with the comment opener and
    ends at the end of the line that closes it.
  - On a field line, each comment opened and closed on that line is removed
    from the value. An opener with no closer on the same line is kept as
    text.
  - Control characters (a tab, a lone carriage return) become spaces. A
    file with Windows line endings parses as usual.

Term fields:
  Label       REQUIRED  the words a person writes in prose.
  Kind        REQUIRED  one of the seven kinds below.
  Definition  REQUIRED  one sentence a newcomer could apply without asking.
  Source      REQUIRED  where the meaning comes from: goal, human, a file
                        path, a client document. Not evidence of truth;
                        a pointer to whoever agreed the meaning.
  Avoid       optional  comma list of words NOT to use for this meaning.
  Relates     optional  semicolon list of `<relation> <term-key>`; the
                        relation is one kebab-case word, the target a live
                        term in this file.
  Status      optional  live (the default) or retired.

Question fields (a competency question: something the squad must be
able to answer, written down so the words it needs are written down):
  Asks        REQUIRED  the question, in one line.
  Needs       REQUIRED  comma list of the term keys it needs.

Keys are lowercase kebab-case: `first-time-order`, not `First Time Order`.

THE SEVEN KINDS, and why the set is closed. An open Kind field grows its
own synonyms ("measure", "KPI", "metric") - the drift this file exists to
stop. Seven coarse kinds are enough to say what sort of check a reader
should make, and few enough to learn:
  actor     someone or something that acts: a customer, a client team.
  artifact  a thing made or read: a brief, a report, a creative concept.
  event     something that happens at a time and can be counted: an order.
            Its definition should say what counts as one.
  metric    a number: its definition should name the formula and window.
  state     a condition something can be in: reconciled, flagged.
  system    a tool or source of record: the store, an ad platform.
  thing     anything else. Reaching for it is a hint the term needs a
            sharper kind or a split.
The split loosely follows common upper-level categories (agents, things
that happen, things that exist, measurements). It is a working vocabulary,
not an alignment with any formal upper ontology.

WHAT ontology.sh CHECKS (reason codes on an `invalid` line):
  missing_key, bad_key            the heading's key is empty or not kebab
  missing_label, missing_kind,
  missing_definition,
  missing_source                  a required term field is empty
  bad_kind, bad_status            a value outside the closed sets
  duplicate_key                   two live terms (or two questions) share a
                                  key; neither wins, both are invalid
  bad_relates                     a Relates item is not `<relation> <key>`
  dangling_relation               a Relates target is not a live valid term
  avoid_collision                 an avoided word is a live term's key or
                                  label (its own included)
  avoid_shared                    two live terms avoid the same word
  missing_asks, missing_needs     a required question field is empty
  too_long                        the heading's key or a field value is
                                  over 1000 bytes
Words are compared case-insensitively. An invalid block never reaches the
index, the drift check or the SKOS export. Each `--index` line is cut to
300 characters, the last one an ellipsis (…), so one long definition
cannot crowd the others out of a prompt. A retired term stays on record,
is never checked against the others and never counts as a target.

WHAT THIS DOES NOT DO - stated plainly:
  - It does not check that a definition is TRUE or good. It checks that a
    definition is present. Whether it is right is the human's call.
  - A covered question means every word it needs is defined and live.
    That is coverage, not an answer, and not evidence the answer exists.
  - It does not stop a role from using an avoided word. The spawn prompt
    tells it not to, and `--check` reports uses afterwards. Nothing blocks.
  - No synonym inference. Only the exact avoided words are matched, as
    whole words or phrases; a paraphrase, a plural or a phrase broken
    across two lines is not seen.
  - Exported snapshots do not carry this file yet.
-->

## Term: <kebab-case-key>

Label: <the words a person writes in prose>
Kind: actor | artifact | event | metric | state | system | thing
Definition: <one sentence a newcomer could apply without asking>
Avoid: <word not to use>, <another>
Relates: <relation> <term-key>; <relation> <term-key>
Source: <goal | human | a file path | a client document>
Status: live

## Question: <kebab-case-key>

Asks: <a question the squad must be able to answer>
Needs: <term-key>, <term-key>

---

## Worked example

## Term: first-time-order

Label: First-time order
Kind: event
Definition: An order placed by a customer who has no earlier paid order in the store.
Avoid: new customer order, first purchase
Relates: counted-in acquisition-cost; placed-by customer
Source: goal
Status: live

## Term: customer

Label: Customer
Kind: actor
Definition: A person with at least one paid order in the store of record.
Avoid: buyer, shopper
Source: human

## Term: acquisition-cost

Label: Acquisition cost
Kind: metric
Definition: Tracked ad spend over a trailing 28-day window divided by first-time orders in the same window.
Avoid: CAC, cost per acquisition
Relates: counted-from store-of-record
Source: goal

## Term: store-of-record

Label: Store of record
Kind: system
Definition: The store's own order system, the only authority for whether an order exists.
Avoid: backend
Source: human

## Question: which-orders-count

Asks: Which orders count toward acquisition cost, and who says an order exists?
Needs: first-time-order, acquisition-cost, store-of-record
