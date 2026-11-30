#!/usr/bin/env bats
# Tests for skills/squad-spawn/scripts/spawn.sh
#
# spawn.sh pre-creates one git worktree per ACTIVE role for Multi-use mode.
# It launches no teammate and bakes no prompt. These tests cover the preflight
# refusals (missing goal/roster, missing jq/git, Agent Teams off, wrong mode,
# not a git repo) and idempotent worktree creation.

setup() {
  SPAWN="$BATS_TEST_DIRNAME/../skills/squad-spawn/scripts/spawn.sh"
  REPO="$(mktemp -d)"
  cd "$REPO"
  git init -q
  git config user.email t@example.com
  git config user.name tester
  echo "# test" > README.md
  git add . && git commit -q -m init
  mkdir -p .squad
  printf -- '---\nmode: multi-use\n---\n' > .squad/goal.md
  cat > .squad/roster.json <<'JSON'
{ "roles": [
    { "name": "alpha", "active": true,  "file_scope": ["a/**"] },
    { "name": "beta",  "active": true,  "file_scope": ["b/**"] },
    { "name": "gamma", "active": false, "file_scope": ["g/**"] }
] }
JSON
  export CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1
}

teardown() {
  cd /
  rm -rf "$REPO"
}

write_v2_roster() {
  cat > .squad/roster.json <<'JSON'
{
  "schema_version": 2,
  "squad_goal_ref": ".squad/goal.md",
  "execution_mode": "multi-use",
  "roles": [
    {
      "id": "v2-alpha",
      "purpose": "Produce the v2 artifact",
      "description": "Use when the v2 artifact is needed",
      "file_ownership": {"include": ["artifacts/**"], "exclude": []},
      "capabilities": ["filesystem.read"],
      "reasoning": {"profile": "balanced", "effort": "inherit"},
      "active": true,
      "goal_ref": ".squad/role-goal-v2-alpha.md",
      "provider_overrides": {
        "claude": {
          "model": "sonnet",
          "tools": ["Read"],
          "agent_file": ".claude/agents/v2-alpha.md"
        }
      }
    }
  ]
}
JSON
}

# --- happy path --------------------------------------------------------------

@test "creates one worktree per ACTIVE role (inactive excluded)" {
  run "$SPAWN"
  [ "$status" -eq 0 ]
  [[ "$output" == *'"role":"alpha"'* ]]
  [[ "$output" == *'"role":"beta"'* ]]
  [[ "$output" != *'"role":"gamma"'* ]]
  [[ "$output" == *'"created":2'* ]]
  [ -d .claude/worktrees/alpha ]
  [ -d .claude/worktrees/beta ]
  [ ! -d .claude/worktrees/gamma ]
}

@test "second run is idempotent (reports exists, creates nothing)" {
  run "$SPAWN"; [ "$status" -eq 0 ]
  run "$SPAWN"
  [ "$status" -eq 0 ]
  [[ "$output" == *'"status":"exists"'* ]]
  [[ "$output" == *'"created":0'* ]]
  [[ "$output" == *'"existed":2'* ]]
}

@test "canonical v2 roster IDs drive worktree creation" {
  write_v2_roster
  run "$SPAWN"
  [ "$status" -eq 0 ]
  [[ "$output" == *'"role":"v2-alpha"'* ]]
  [[ "$output" == *'"branch":"squad-v2-alpha"'* ]]
  [ -d .claude/worktrees/v2-alpha ]
}

# --- existing role branches ---------------------------------------------------
# A role branch can outlive its worktree (the worktree was removed, the branch
# was not). Re-spawning must never throw away what a teammate committed there.

@test "an existing role branch with unmerged commits is kept, never reset" {
  git checkout -q -b squad-alpha
  echo "teammate work" > teammate.txt
  git add teammate.txt && git commit -q -m "teammate work"
  WORK=$(git rev-parse HEAD)
  git checkout -q -

  run "$SPAWN"
  [ "$status" -eq 0 ]
  [ "$(git rev-parse squad-alpha)" = "$WORK" ]
  [ -f .claude/worktrees/alpha/teammate.txt ]
  printf '%s\n' "$output" | grep '"role":"alpha"' | jq -e '.branch_state == "kept"'
  printf '%s\n' "$output" | grep '"role":"beta"' | jq -e '.branch_state == "new"'
}

@test "a tag named like the role branch cannot make its commits look merged" {
  git checkout -q -b squad-alpha
  echo "teammate work" > teammate.txt
  git add teammate.txt && git commit -q -m "teammate work"
  WORK=$(git rev-parse HEAD)
  git checkout -q -
  git tag squad-alpha

  run "$SPAWN"
  [ "$status" -eq 0 ]
  [ "$(git rev-parse refs/heads/squad-alpha)" = "$WORK" ]
  [ "$(git -C .claude/worktrees/alpha symbolic-ref HEAD)" = "refs/heads/squad-alpha" ]
  [ -f .claude/worktrees/alpha/teammate.txt ]
}

@test "an existing role branch with nothing unmerged starts from the current HEAD" {
  git branch squad-alpha
  echo "later" > later.txt
  git add later.txt && git commit -q -m "later"

  run "$SPAWN"
  [ "$status" -eq 0 ]
  [ "$(git rev-parse squad-alpha)" = "$(git rev-parse HEAD)" ]
  [ -f .claude/worktrees/alpha/later.txt ]
  # The branch existed and was moved; "new" would hide that from the human.
  printf '%s\n' "$output" | grep '"role":"alpha"' | jq -e '.branch_state == "advanced"'
  printf '%s\n' "$output" | grep '"role":"beta"' | jq -e '.branch_state == "new"'
}

# --- preflight refusals ------------------------------------------------------

@test "refuses when goal is missing" {
  rm -f .squad/goal.md
  run "$SPAWN"
  [ "$status" -eq 1 ]
  [[ "$output" == *"no squad goal"* ]]
}

@test "refuses when roster is missing" {
  rm -f .squad/roster.json
  run "$SPAWN"
  [ "$status" -eq 1 ]
  [[ "$output" == *"no roster"* ]]
}

@test "refuses when Agent Teams is not enabled" {
  export CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=0
  run "$SPAWN"
  [ "$status" -eq 1 ]
  [[ "$output" == *"AGENT_TEAMS"* ]]
}

@test "refuses when mode is not multi-use" {
  printf -- '---\nmode: one-time\n---\n' > .squad/goal.md
  run "$SPAWN"
  [ "$status" -eq 1 ]
  [[ "$output" == *"multi-use mode only"* ]]
}

@test "refuses when not inside a git repository" {
  rm -rf .git
  run "$SPAWN"
  [ "$status" -eq 1 ]
  [[ "$output" == *"git repository"* ]]
}

@test "refuses when jq is missing (preflight, before git check)" {
  bindir="$(mktemp -d)"
  for b in bash git; do ln -s "$(command -v "$b")" "$bindir/$b"; done
  run env -i PATH="$bindir" CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1 \
    bash "$SPAWN" "$REPO/.squad/roster.json" "$REPO/.squad/goal.md"
  rm -rf "$bindir"
  [ "$status" -eq 1 ]
  [[ "$output" == *"jq is required"* ]]
}

@test "refuses when git is missing (preflight)" {
  bindir="$(mktemp -d)"
  for b in bash jq; do ln -s "$(command -v "$b")" "$bindir/$b"; done
  run env -i PATH="$bindir" CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1 \
    bash "$SPAWN" "$REPO/.squad/roster.json" "$REPO/.squad/goal.md"
  rm -rf "$bindir"
  [ "$status" -eq 1 ]
  [[ "$output" == *"git is required"* ]]
}

# --- collect -------------------------------------------------------------
#
# `spawn.sh collect` pulls each active role's engagement record
# (.squad/role-plan-<role>.md, hard rule #11) out of its worktree — created
# by real `git worktree add` via a prior `run "$SPAWN"`, per this file's
# existing fixture pattern — and into the project root's .squad/.

@test "collect: copies a newer worktree record to the project root" {
  run "$SPAWN"; [ "$status" -eq 0 ]
  mkdir -p .claude/worktrees/alpha/.squad
  printf -- '---\nrole: alpha\ncreated: 2026-01-01T00:00:00Z\nstatus: active\n---\n# Engagement record\n' \
    > .claude/worktrees/alpha/.squad/role-plan-alpha.md

  run "$SPAWN" collect
  [ "$status" -eq 0 ]
  [[ "$output" == *'{"role":"alpha","artifact":".squad/role-plan-alpha.md","status":"copied"}'* ]]
  [[ "$output" == *'"collected":1'* ]]
  [ -f .squad/role-plan-alpha.md ]
  grep -q "role: alpha" .squad/role-plan-alpha.md
}

@test "collect: canonical v2 roster IDs locate role artifacts" {
  write_v2_roster
  run "$SPAWN"; [ "$status" -eq 0 ]
  mkdir -p .claude/worktrees/v2-alpha/.squad
  printf 'v2 record\n' > .claude/worktrees/v2-alpha/.squad/role-plan-v2-alpha.md

  run "$SPAWN" collect
  [ "$status" -eq 0 ]
  [[ "$output" == *'"role":"v2-alpha","artifact":".squad/role-plan-v2-alpha.md","status":"copied"'* ]]
  [ "$(cat .squad/role-plan-v2-alpha.md)" = "v2 record" ]
}

@test "collect: leaves a newer root record alone" {
  run "$SPAWN"; [ "$status" -eq 0 ]
  mkdir -p .claude/worktrees/alpha/.squad
  printf 'stale worktree copy\n' > .claude/worktrees/alpha/.squad/role-plan-alpha.md
  touch -t 202601010000 .claude/worktrees/alpha/.squad/role-plan-alpha.md

  mkdir -p .squad
  printf 'authoritative root copy\n' > .squad/role-plan-alpha.md
  touch -t 202606010000 .squad/role-plan-alpha.md

  run "$SPAWN" collect
  [ "$status" -eq 0 ]
  [[ "$output" == *'{"role":"alpha","artifact":".squad/role-plan-alpha.md","status":"skipped-not-newer"}'* ]]
  [ "$(cat .squad/role-plan-alpha.md)" = "authoritative root copy" ]
}

@test "collect: skips a role with no worktree" {
  run "$SPAWN" collect
  [ "$status" -eq 0 ]
  [[ "$output" == *'{"role":"alpha","artifact":".squad/role-plan-alpha.md","status":"skipped-no-worktree"}'* ]]
  [[ "$output" == *'{"role":"beta","artifact":".squad/role-plan-beta.md","status":"skipped-no-worktree"}'* ]]
  [ ! -f .squad/role-plan-alpha.md ]
  [ ! -f .squad/role-plan-beta.md ]
}

@test "collect: copies only the two named contract artifacts, never other .squad/ paths" {
  run "$SPAWN"; [ "$status" -eq 0 ]
  mkdir -p .claude/worktrees/alpha/.squad/world
  printf 'record\n' > .claude/worktrees/alpha/.squad/role-plan-alpha.md
  printf 'claims\n' > .claude/worktrees/alpha/.squad/world/claims-alpha.md
  printf 'decoy outbox\n' > .claude/worktrees/alpha/.squad/role-comm-alpha--beta.md
  printf 'decoy sibling\n' > .claude/worktrees/alpha/.squad/world/claims-beta.md
  printf 'decoy flat claims\n' > .claude/worktrees/alpha/.squad/claims-alpha.md

  run "$SPAWN" collect
  [ "$status" -eq 0 ]
  [ -f .squad/role-plan-alpha.md ]
  [ -f .squad/world/claims-alpha.md ]
  [ ! -f .squad/role-comm-alpha--beta.md ]
  [ ! -f .squad/world/claims-beta.md ]
  [ ! -f .squad/claims-alpha.md ]
}

# A worktree role's claims file is invisible at the project root until this
# runs — and an uncollected ledger is what the NEXT dispatch's world index is
# computed from, so a silent miss propagates.
@test "collect: brings back a worktree role's claims file, creating world/ on demand" {
  run "$SPAWN"; [ "$status" -eq 0 ]
  [ ! -d .squad/world ]
  mkdir -p .claude/worktrees/alpha/.squad/world
  printf '## Belief: k\n\nClaim: c\nSource: s\nGrade: confirmed\nObserved: 2026-07-01\nStatus: live\n' \
    > .claude/worktrees/alpha/.squad/world/claims-alpha.md

  run "$SPAWN" collect
  [ "$status" -eq 0 ]
  [ -f .squad/world/claims-alpha.md ]
  printf '%s\n' "$output" | grep '"artifact":".squad/world/claims-alpha.md"' | jq -e '.status == "copied"'
}

@test "collect: a role with a record but no claims file reports each artifact separately" {
  run "$SPAWN"; [ "$status" -eq 0 ]
  mkdir -p .claude/worktrees/alpha/.squad
  printf 'record\n' > .claude/worktrees/alpha/.squad/role-plan-alpha.md

  run "$SPAWN" collect
  [ "$status" -eq 0 ]
  [ -f .squad/role-plan-alpha.md ]
  [ ! -f .squad/world/claims-alpha.md ]
  printf '%s\n' "$output" | grep '"artifact":".squad/role-plan-alpha.md"' | jq -e '.status == "copied"'
  printf '%s\n' "$output" | grep '"artifact":".squad/world/claims-alpha.md"' | jq -e '.status != "copied"'
}

@test "collect: emits valid JSON on every line" {
  run "$SPAWN"; [ "$status" -eq 0 ]
  mkdir -p .claude/worktrees/alpha/.squad
  printf 'record\n' > .claude/worktrees/alpha/.squad/role-plan-alpha.md

  run "$SPAWN" collect
  [ "$status" -eq 0 ]
  while IFS= read -r line; do
    [ -z "$line" ] && continue
    echo "$line" | jq empty
  done <<< "$output"
}

@test "collect: exits 0 when there is nothing to collect" {
  cat > .squad/roster.json <<'JSON'
{ "roles": [
    { "name": "gamma", "active": false, "file_scope": ["g/**"] }
] }
JSON
  run "$SPAWN" collect
  [ "$status" -eq 0 ]
  [[ "$output" == *'"collected":0'* ]]
  [[ "$output" == *'"errors":0'* ]]
}

# --- The workflow dispatch template's world-model wiring (hard rule #13) --------
#
# templates/squad-dispatch.workflow.js is shipped JavaScript that CI otherwise
# only `node --check`s — a syntax check proves nothing about whether
# args.worldIndex actually reaches the spawned prompt. It once did not: the
# command built the field and the template never read it, so the belief ledger
# was silently absent on the whole workflow path. And a rename that keeps the
# file parseable (an unused-variable autofix, say) reintroduces exactly that,
# invisibly. So: render the prompt for real and assert on the text.

# render_workflow_prompt <args-json> → the spawnPrompt() output for one role.
# Evaluates the template's DEFINITIONS only (everything before the runtime
# phase call), so no agent is ever dispatched.
render_workflow_prompt() {
  node --input-type=module -e '
    import fs from "fs";
    let src = fs.readFileSync(process.argv[1], "utf8").replace(/^export /gm, "");
    src = src.slice(0, src.indexOf("phase(\"Dispatch\")"));
    const args = JSON.parse(process.argv[2]);
    const render = new Function("args", "log",
      "return (()=>{" + src +
      "\nreturn spawnPrompt({name:\"scout\",roleGoal:\"RG\",fileScope:[\"src/**\"],task:\"T\"});})();");
    process.stdout.write(render(args, () => {}));
  ' "$TEMPLATE" "$1"
}

@test "workflow template: args.worldIndex reaches the spawned prompt verbatim" {
  command -v node >/dev/null || skip "node not installed"
  TEMPLATE="$BATS_TEST_DIRNAME/../templates/squad-dispatch.workflow.js"
  IDX='## World model\n- rate-limit: 100rps. — scout [confirmed, observed 2026-07-01]\n\nInvalid: 0 (excluded from every projection)'
  run render_workflow_prompt "{\"goal\":\"G\",\"roles\":[{\"name\":\"scout\"}],\"worldIndex\":\"$IDX\"}"
  [ "$status" -eq 0 ]
  [[ "$output" == *"# Shared world model"* ]]
  [[ "$output" == *"- rate-limit: 100rps. — scout [confirmed, observed 2026-07-01]"* ]]
  [[ "$output" == *".squad/world/claims-scout.md"* ]]
}

@test "workflow template: an absent worldIndex renders no world section at all" {
  command -v node >/dev/null || skip "node not installed"
  TEMPLATE="$BATS_TEST_DIRNAME/../templates/squad-dispatch.workflow.js"
  run render_workflow_prompt '{"goal":"G","roles":[{"name":"scout"}]}'
  [ "$status" -eq 0 ]
  [[ "$output" != *"Shared world model"* ]]
  [[ "$output" != *"claims-scout.md"* ]]
}

@test "workflow template: a blank worldIndex renders no world section either" {
  command -v node >/dev/null || skip "node not installed"
  TEMPLATE="$BATS_TEST_DIRNAME/../templates/squad-dispatch.workflow.js"
  run render_workflow_prompt '{"goal":"G","roles":[{"name":"scout"}],"worldIndex":"   \n  "}'
  [ "$status" -eq 0 ]
  [[ "$output" != *"Shared world model"* ]]
}

# --- The workflow dispatch template's vocabulary wiring (hard rule #17) ---------
#
# Same exposure as the world-model block: a parse check never proves that
# args.ontologyIndex reaches the prompt, or that its absence leaves no trace.

@test "workflow template: args.ontologyIndex reaches the prompt, before the world model" {
  command -v node >/dev/null || skip "node not installed"
  TEMPLATE="$BATS_TEST_DIRNAME/../templates/squad-dispatch.workflow.js"
  OI='## Vocabulary\n- first-time-order \"First-time order\" (event): A first paid order. [avoid: first purchase]'
  run render_workflow_prompt "{\"goal\":\"G\",\"roles\":[{\"name\":\"scout\"}],\"ontologyIndex\":\"$OI\",\"worldIndex\":\"## World model\"}"
  [ "$status" -eq 0 ]
  [[ "$output" == *"# Squad vocabulary (hard rule #17)"* ]]
  [[ "$output" == *'- first-time-order "First-time order" (event): A first paid order. [avoid: first purchase]'* ]]
  [[ "$output" == *"Do not use the avoided words"* ]]
  [[ "$output" == *"## Caveats section of your hand-off manifest"* ]]
  [[ "$output" == *"Never write that file"* ]]
  before="${output%%# Shared world model*}"
  [[ "$before" == *"# Squad vocabulary"* ]]
}

@test "workflow template: an absent or blank ontologyIndex renders no vocabulary section" {
  command -v node >/dev/null || skip "node not installed"
  TEMPLATE="$BATS_TEST_DIRNAME/../templates/squad-dispatch.workflow.js"
  run render_workflow_prompt '{"goal":"G","roles":[{"name":"scout"}]}'
  [ "$status" -eq 0 ]
  [[ "$output" != *"vocabulary"* ]]
  [[ "$output" != *"ontology.md"* ]]
  run render_workflow_prompt '{"goal":"G","roles":[{"name":"scout"}],"ontologyIndex":"  \n "}'
  [ "$status" -eq 0 ]
  [[ "$output" != *"vocabulary"* ]]
}

# --- The workflow dispatch template's partner-model wiring (hard rule #12) ------
#
# Exactly the same exposure as the worldIndex block above, and for the same
# reason: `node --check` proves the file parses, never that args.partner
# reaches the prompt. The partner model is the one section a role cannot
# recover by reading the disk (the file is gitignored by default), so a
# silent drop here is unrecoverable rather than merely degraded — and the
# absence contract (no partner.md => byte-identical prompts) is only a
# guarantee if something asserts it.

@test "workflow template: args.partner reaches the spawned prompt verbatim" {
  command -v node >/dev/null || skip "node not installed"
  TEMPLATE="$BATS_TEST_DIRNAME/../templates/squad-dispatch.workflow.js"
  PM='# Partner model\n\n## Decide vs. ask\nAlways ask first: anything customer-facing.'
  run render_workflow_prompt "{\"goal\":\"G\",\"roles\":[{\"name\":\"scout\"}],\"partner\":\"$PM\"}"
  [ "$status" -eq 0 ]
  [[ "$output" == *"# Partner model (hard rule #12)"* ]]
  [[ "$output" == *"Always ask first: anything customer-facing."* ]]
  # the binding block, and the never-write instruction acceptEdits makes load-bearing
  [[ "$output" == *"[surfaced-ask-first]"* ]]
  [[ "$output" == *"[belief-check:"* ]]
  [[ "$output" == *"squad-partner is its only writer"* ]]
}

@test "workflow template: an absent partner renders no partner section at all" {
  command -v node >/dev/null || skip "node not installed"
  TEMPLATE="$BATS_TEST_DIRNAME/../templates/squad-dispatch.workflow.js"
  run render_workflow_prompt '{"goal":"G","roles":[{"name":"scout"}]}'
  [ "$status" -eq 0 ]
  [[ "$output" != *"Partner model"* ]]
  [[ "$output" != *"surfaced-ask-first"* ]]
  [[ "$output" != *"partner.md"* ]]
}

@test "workflow template: a blank partner renders no partner section either" {
  command -v node >/dev/null || skip "node not installed"
  TEMPLATE="$BATS_TEST_DIRNAME/../templates/squad-dispatch.workflow.js"
  run render_workflow_prompt '{"goal":"G","roles":[{"name":"scout"}],"partner":"   \n  "}'
  [ "$status" -eq 0 ]
  [[ "$output" != *"Partner model"* ]]
}

@test "workflow template: the partner model sits after the goal and before the role goal" {
  command -v node >/dev/null || skip "node not installed"
  TEMPLATE="$BATS_TEST_DIRNAME/../templates/squad-dispatch.workflow.js"
  run render_workflow_prompt '{"goal":"GOALBODY","roles":[{"name":"scout"}],"partner":"PARTNERBODY"}'
  [ "$status" -eq 0 ]
  goal_pos=$(printf '%s' "$output" | grep -bo "GOALBODY" | head -1 | cut -d: -f1)
  partner_pos=$(printf '%s' "$output" | grep -bo "PARTNERBODY" | head -1 | cut -d: -f1)
  rolegoal_pos=$(printf '%s' "$output" | grep -bo "# Your role's goal" | head -1 | cut -d: -f1)
  [ "$goal_pos" -lt "$partner_pos" ]
  [ "$partner_pos" -lt "$rolegoal_pos" ]
}

# --- The workflow template's syntax gate -------------------------------------
#
# The gate must accept what the Workflow runtime accepts (top-level await and
# return) and still reject a real syntax error, or it is not a gate.

@test "workflow syntax gate accepts the shipped template" {
  run bash "$BATS_TEST_DIRNAME/workflow-syntax.sh" \
    "$BATS_TEST_DIRNAME/../templates/squad-dispatch.workflow.js"
  [ "$status" -eq 0 ]
}

@test "workflow syntax gate rejects a template with a syntax error" {
  BROKEN="$BATS_TEST_TMPDIR/broken.workflow.js"
  { cat "$BATS_TEST_DIRNAME/../templates/squad-dispatch.workflow.js"; echo 'const = ;'; } > "$BROKEN"
  run bash "$BATS_TEST_DIRNAME/workflow-syntax.sh" "$BROKEN"
  [ "$status" -eq 1 ]
}

@test "workflow syntax gate rejects a script with no meta export" {
  PLAIN="$BATS_TEST_TMPDIR/plain.js"
  echo 'const x = 1' > "$PLAIN"
  run bash "$BATS_TEST_DIRNAME/workflow-syntax.sh" "$PLAIN"
  [ "$status" -eq 1 ]
}

# --- The workflow dispatch template is self-contained ----------------------------
#
# A spawned role runs in the user's project, where the plugin's templates/
# directory does not exist. A prompt that says "follow templates/role-plan.md"
# points the role at a file it cannot open, so the schemas it needs ride the
# prompt itself.

@test "workflow template: the spawned prompt names no plugin template file" {
  command -v node >/dev/null || skip "node not installed"
  TEMPLATE="$BATS_TEST_DIRNAME/../templates/squad-dispatch.workflow.js"
  run render_workflow_prompt '{"goal":"G","roles":[{"name":"scout"}]}'
  [ "$status" -eq 0 ]
  [[ "$output" != *"templates/"* ]] || false
  # the engagement-record and hand-off schemas are inlined instead
  [[ "$output" == *"status: active"* ]] || false
  [[ "$output" == *"## What would unblock"* ]] || false
  [[ "$output" == *"## How to consume"* ]] || false
  [[ "$output" == *"## Caveats"* ]] || false
}

# --- collect --from (Orca and other explicitly named worktrees) ---------------
#
# An Orca worker runs in a worktree Orca names and places, not under
# .claude/worktrees/<role>/. `--from <role>=<dir>` points collect at it. On that
# path the next stage starts in a fresh worktree and reads its hand-offs from
# the root, so the role's own outbox comes back too.

@test "collect --from: copies record, claims and the role's own outbox from a named worktree" {
  WT="$(mktemp -d)"
  mkdir -p "$WT/.squad/world"
  printf 'record\n' > "$WT/.squad/role-plan-alpha.md"
  printf 'claims\n' > "$WT/.squad/world/claims-alpha.md"
  printf -- '---\nstatus: ready\n---\nfor beta\n' > "$WT/.squad/role-comm-alpha--beta.md"
  printf 'not alpha outbox\n' > "$WT/.squad/role-comm-beta--alpha.md"
  printf 'not a contract artifact\n' > "$WT/.squad/notes.md"

  run "$SPAWN" collect .squad/roster.json --from "alpha=$WT"
  [ "$status" -eq 0 ]
  [ "$(cat .squad/role-plan-alpha.md)" = "record" ]
  [ "$(cat .squad/world/claims-alpha.md)" = "claims" ]
  grep -q "for beta" .squad/role-comm-alpha--beta.md
  [ ! -f .squad/role-comm-beta--alpha.md ]
  [ ! -f .squad/notes.md ]
  [[ "$output" == *'"artifact":".squad/role-comm-alpha--beta.md","status":"copied"'* ]]
  [[ "$output" == *'"collected":3'* ]]
  # beta was not named and has no .claude worktree: nothing for it.
  [[ "$output" == *'"role":"beta","artifact":".squad/role-plan-beta.md","status":"skipped-no-worktree"'* ]]
  rm -rf "$WT"
}

@test "collect --from: a path with spaces and shell characters is taken literally" {
  WT="$(mktemp -d)/it's a \$(touch PWNED) dir"
  mkdir -p "$WT/.squad"
  printf 'record\n' > "$WT/.squad/role-plan-alpha.md"

  run "$SPAWN" collect .squad/roster.json --from "alpha=$WT"
  [ "$status" -eq 0 ]
  [ "$(cat .squad/role-plan-alpha.md)" = "record" ]
  [ ! -e PWNED ]
}

# A worker controls everything under its worktree's .squad/. A symbolic link
# there must never become a copy of the file it points at: collect would bring
# that file into the project, and `handoffs` would print it into the next
# worker's prompt. Only regular files reached through no link are collected.

@test "collect --from: a symlinked record is refused, reported on stderr, and fails the run" {
  bats_require_minimum_version 1.5.0
  WT="$(mktemp -d)"
  SECRET="$(mktemp)"
  printf 'SECRET-CONTENT\n' > "$SECRET"
  mkdir -p "$WT/.squad"
  ln -s "$SECRET" "$WT/.squad/role-plan-alpha.md"

  run --separate-stderr "$SPAWN" collect .squad/roster.json --from "alpha=$WT"
  [ "$status" -ne 0 ]
  [ ! -e .squad/role-plan-alpha.md ]
  [[ "$stderr" == *"skipped"*"role-plan-alpha.md"*"not a regular file"* ]]
  [[ "$output" == *'"artifact":".squad/role-plan-alpha.md","status":"refused-not-regular-file"'* ]]
  [[ "$output" == *'"errors":1'* ]]
  [[ "$output" != *"SECRET-CONTENT"* ]]
  rm -rf "$WT" "$SECRET"
}

@test "collect --from: a symlinked outbox manifest is refused, even a dangling one" {
  bats_require_minimum_version 1.5.0
  WT="$(mktemp -d)"
  SECRET="$(mktemp)"
  printf -- '---\nstatus: ready\n---\nSECRET-CONTENT\n' > "$SECRET"
  mkdir -p "$WT/.squad"
  ln -s "$SECRET" "$WT/.squad/role-comm-alpha--beta.md"
  ln -s "$WT/nowhere" "$WT/.squad/role-comm-alpha--any.md"

  run --separate-stderr "$SPAWN" collect .squad/roster.json --from "alpha=$WT"
  [ "$status" -ne 0 ]
  [ ! -e .squad/role-comm-alpha--beta.md ]
  [ ! -L .squad/role-comm-alpha--any.md ]
  [[ "$stderr" == *"role-comm-alpha--beta.md"* ]]
  [[ "$stderr" == *"role-comm-alpha--any.md"* ]]
  [[ "$output" == *'"errors":2'* ]]
  rm -rf "$WT" "$SECRET"
}

@test "collect --from: a symlinked .squad or world directory in the worktree is refused" {
  bats_require_minimum_version 1.5.0
  WT="$(mktemp -d)"
  ELSEWHERE="$(mktemp -d)"
  mkdir -p "$ELSEWHERE/world"
  printf 'linked record\n' > "$ELSEWHERE/role-plan-alpha.md"
  printf 'linked claims\n' > "$ELSEWHERE/world/claims-alpha.md"
  ln -s "$ELSEWHERE" "$WT/.squad"

  run --separate-stderr "$SPAWN" collect .squad/roster.json --from "alpha=$WT"
  [ "$status" -ne 0 ]
  [ ! -e .squad/role-plan-alpha.md ]
  [ ! -e .squad/world/claims-alpha.md ]

  rm "$WT/.squad"
  mkdir -p "$WT/.squad"
  ln -s "$ELSEWHERE/world" "$WT/.squad/world"
  run --separate-stderr "$SPAWN" collect .squad/roster.json --from "alpha=$WT"
  [ "$status" -ne 0 ]
  [ ! -e .squad/world/claims-alpha.md ]
  [[ "$stderr" == *"world/claims-alpha.md"*"not a regular file"* ]]
  rm -rf "$WT" "$ELSEWHERE"
}

@test "collect: never writes through a symlink at the project root" {
  bats_require_minimum_version 1.5.0
  WT="$(mktemp -d)"
  OUTSIDE="$(mktemp)"
  printf 'untouched\n' > "$OUTSIDE"
  mkdir -p "$WT/.squad"
  printf 'record\n' > "$WT/.squad/role-plan-alpha.md"
  ln -s "$OUTSIDE" .squad/role-plan-alpha.md

  run --separate-stderr "$SPAWN" collect .squad/roster.json --from "alpha=$WT"
  [ "$status" -ne 0 ]
  [ "$(cat "$OUTSIDE")" = "untouched" ]
  [[ "$stderr" == *".squad/role-plan-alpha.md"*"not a regular file"* ]]
  rm -rf "$WT" "$OUTSIDE"
}

@test "collect: a symlinked default worktree is refused" {
  bats_require_minimum_version 1.5.0
  ELSEWHERE="$(mktemp -d)"
  mkdir -p "$ELSEWHERE/.squad" .claude/worktrees
  printf 'linked record\n' > "$ELSEWHERE/.squad/role-plan-alpha.md"
  ln -s "$ELSEWHERE" .claude/worktrees/alpha

  run --separate-stderr "$SPAWN" collect
  [ "$status" -ne 0 ]
  [ ! -e .squad/role-plan-alpha.md ]
  rm -rf "$ELSEWHERE"
}

@test "collect --from: refuses a role that is not active in the roster" {
  WT="$(mktemp -d)"
  run "$SPAWN" collect .squad/roster.json --from "gamma=$WT"
  [ "$status" -ne 0 ]
  [[ "$output" == *"gamma"* ]]
  run "$SPAWN" collect .squad/roster.json --from "alpha=$WT/missing"
  [ "$status" -ne 0 ]
  rm -rf "$WT"
}

# --- handoffs ------------------------------------------------------------------
#
# `spawn.sh handoffs <role>` prints every ready hand-off manifest addressed to
# the role (or to `any`) for an Orca start command to append to the worker's
# spec: the prompt-baking channel (hard rule #4), at start time.

@test "handoffs: prints ready manifests addressed to the role or to any, nothing else" {
  printf -- '---\nfrom: alpha\nto: beta\nstatus: ready\n---\nREADY-FOR-BETA\n' > .squad/role-comm-alpha--beta.md
  printf -- '---\nfrom: gamma\nto: any\nstatus: ready\n---\nREADY-FOR-ANY\n' > .squad/role-comm-gamma--any.md
  printf -- '---\nfrom: alpha\nto: beta\nstatus: superseded\n---\nOLD\n' > .squad/role-comm-gamma--beta.md
  printf -- '---\nfrom: beta\nto: alpha\nstatus: ready\n---\nFOR-ALPHA\n' > .squad/role-comm-beta--alpha.md

  run "$SPAWN" handoffs beta
  [ "$status" -eq 0 ]
  [[ "$output" == *"# Incoming hand-off manifests"* ]]
  [[ "$output" == *"READY-FOR-BETA"* ]]
  [[ "$output" == *"READY-FOR-ANY"* ]]
  [[ "$output" != *"OLD"* ]]
  [[ "$output" != *"FOR-ALPHA"* ]]
}

@test "handoffs: says so plainly when no ready manifest exists" {
  run "$SPAWN" handoffs beta
  [ "$status" -eq 0 ]
  [[ "$output" == *"No ready hand-off manifest addressed to beta"* ]]
}

@test "handoffs: a symlinked manifest is refused, never printed, and fails the run" {
  bats_require_minimum_version 1.5.0
  SECRET="$(mktemp)"
  printf -- '---\nstatus: ready\n---\nSECRET-CONTENT\n' > "$SECRET"
  printf -- '---\nstatus: ready\n---\nREADY-FOR-BETA\n' > .squad/role-comm-alpha--beta.md
  ln -s "$SECRET" .squad/role-comm-gamma--beta.md
  ln -s "$REPO/nowhere" .squad/role-comm-gamma--any.md

  run --separate-stderr "$SPAWN" handoffs beta
  [ "$status" -ne 0 ]
  [[ "$output" != *"SECRET-CONTENT"* ]]
  [[ "$output" == *"READY-FOR-BETA"* ]]
  [[ "$stderr" == *"skipped"*"role-comm-gamma--beta.md"*"not a regular file"* ]]
  [[ "$stderr" == *"role-comm-gamma--any.md"* ]]
  rm -f "$SECRET"
}

@test "handoffs: a symlinked .squad directory is refused" {
  bats_require_minimum_version 1.5.0
  ELSEWHERE="$(mktemp -d)"
  printf -- '---\nstatus: ready\n---\nSECRET-CONTENT\n' > "$ELSEWHERE/role-comm-alpha--beta.md"
  mv .squad .squad-real
  ln -s "$ELSEWHERE" .squad

  run --separate-stderr "$SPAWN" handoffs beta
  [ "$status" -ne 0 ]
  [[ "$output" != *"SECRET-CONTENT"* ]]
  [[ "$stderr" == *".squad"*"not a directory"* ]]
  rm -rf "$ELSEWHERE"
}

@test "handoffs: refuses a role name that is not a plain identifier" {
  run "$SPAWN" handoffs '../x'
  [ "$status" -ne 0 ]
  run "$SPAWN" handoffs 'a*'
  [ "$status" -ne 0 ]
}
