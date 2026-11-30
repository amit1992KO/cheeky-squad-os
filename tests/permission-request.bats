#!/usr/bin/env bats
# Table-driven tests for hooks/permission-request.sh
#
# The hook auto-APPROVES a subagent Edit/Write inside the role's file_scope
# (emits a decision JSON) and DEFERS everything else (no output → user is
# prompted). These tests assert allow-vs-defer across the v1 decision matrix,
# including the negative paths the manual smoke test does not cover:
#   in-scope allow · out-of-scope defer · Bash defer · main-session defer ·
#   unknown-role defer · single-segment glob semantics · ".." traversal defer ·
#   missing-jq fail-open.
#
# THE PLAN GATE (hard rule #11). Since v1.0 both auto-approve surfaces are
# additionally gated on the role having published .squad/role-plan-<role>.md.
# So `setup` publishes a record for every roster role: with the gate satisfied,
# every pre-existing case below asserts exactly the scope/reservation semantics
# it always asserted, unchanged. The gate itself is exercised by its own
# section at the bottom, which removes the record first.

setup() {
  HOOK="$BATS_TEST_DIRNAME/../hooks/permission-request.sh"
  PROJECT_DIR="$(mktemp -d)"
  export CLAUDE_PROJECT_DIR="$PROJECT_DIR"
  mkdir -p "$PROJECT_DIR/.squad"
  cat > "$PROJECT_DIR/.squad/roster.json" <<'JSON'
{
  "roles": [
    { "name": "reporter", "file_scope": ["reports/**", ".squad/role-comm-reporter--*"] },
    { "name": "rootdoc",  "file_scope": ["*.md"] },
    { "name": "datakeeper", "file_scope": ["data/*"] },
    { "name": "builder",  "file_scope": ["build/**", ".squad/workspaces/builder/**"],
      "environment": { "workspace": ".squad/workspaces/builder/" } },
    { "name": "broadscope", "file_scope": ["**"],
      "environment": { "workspace": ".squad/workspaces/broadscope/" } },
    { "name": "greedy", "file_scope": ["**"],
      "environment": { "workspace": ".squad/" } },
    { "name": "Weird.Name", "file_scope": ["**"] }
  ]
}
JSON
  for r in reporter rootdoc datakeeper builder broadscope greedy; do
    publish_record "$r"
  done
}

# publish_record <role> → the role's engagement record exists (hard rule #11).
# The hook's gate is a bare file-existence check, so the body is irrelevant.
publish_record() {
  printf -- '---\nrole: %s\nstatus: active\n---\n' "$1" \
    > "$PROJECT_DIR/.squad/role-plan-$1.md"
}

# withdraw_record <role> → the role has NOT declared its intent.
withdraw_record() {
  rm -f "$PROJECT_DIR/.squad/role-plan-$1.md"
}

teardown() {
  rm -rf "$PROJECT_DIR"
}

# Run the hook with a JSON payload on stdin; $output captures stdout+stderr.
run_hook() {
  run bash -c "printf '%s' '$1' | '$HOOK'"
}

# --- allow path --------------------------------------------------------------

@test "in-scope Write is auto-approved (relative path)" {
  run_hook '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":"reports/audit.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "in-scope Edit is auto-approved (absolute path inside project)" {
  run_hook '{"agent_type":"reporter","tool_name":"Edit","tool_input":{"file_path":"'"$PROJECT_DIR"'/reports/sub/note.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "single-segment glob matches a root file" {
  run_hook '{"agent_type":"rootdoc","tool_name":"Write","tool_input":{"file_path":"notes.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

# --- defer paths (no output) -------------------------------------------------

@test "out-of-scope path defers" {
  run_hook '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":"src/app.ts"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "single-segment glob does NOT match a nested file (defers)" {
  run_hook '{"agent_type":"rootdoc","tool_name":"Write","tool_input":{"file_path":"src/notes.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

# --- hand-off manifest channel (role-comm outbox scope) ------------------------

@test "writing the role's own hand-off outbox is auto-approved" {
  run_hook '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":".squad/role-comm-reporter--builder.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "writing ANOTHER role's hand-off outbox defers (no forged hand-offs)" {
  run_hook '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":".squad/role-comm-builder--reporter.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

# --- mid-path glob semantics ("*" must not cross "/") --------------------------

@test "mid-path glob matches a direct child" {
  run_hook '{"agent_type":"datakeeper","tool_name":"Write","tool_input":{"file_path":"data/export.csv"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "mid-path glob does NOT match a nested file (defers)" {
  run_hook '{"agent_type":"datakeeper","tool_name":"Write","tool_input":{"file_path":"data/sub/secret.csv"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "mid-path glob does NOT match a deeply nested file (defers)" {
  run_hook '{"agent_type":"datakeeper","tool_name":"Write","tool_input":{"file_path":"data/a/b/c.csv"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "mid-path glob does NOT match a shallower path (defers)" {
  run_hook '{"agent_type":"datakeeper","tool_name":"Write","tool_input":{"file_path":"data"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "Bash defers for a role with no sandbox (no environment.workspace)" {
  run_hook '{"agent_type":"reporter","tool_name":"Bash","tool_input":{"command":"mkdir -p reports/x"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

# --- in-sandbox Bash scaffolding (Surface 2) ---------------------------------

@test "in-sandbox mkdir is auto-approved (relative path)" {
  run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"mkdir -p .squad/workspaces/builder/outputs"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "in-sandbox cp with both operands inside the workspace is auto-approved" {
  run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"cp .squad/workspaces/builder/a .squad/workspaces/builder/b"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "in-sandbox touch via absolute path inside the project is auto-approved" {
  run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"touch '"$PROJECT_DIR"'/.squad/workspaces/builder/scratch/x"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "Bash operand OUTSIDE the sandbox defers" {
  run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"mkdir -p src/foo"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "Bash cp with a source outside the project defers" {
  run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"cp /etc/passwd .squad/workspaces/builder/p"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "destructive verb (rm) defers even inside the sandbox" {
  run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"rm -rf .squad/workspaces/builder/outputs"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "Bash with a shell metacharacter defers" {
  run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"mkdir -p .squad/workspaces/builder/a && rm -rf /"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "Bash wildcard hiding an in-workspace symlink defers before expansion" {
  mkdir -p "$PROJECT_DIR/.squad/workspaces/builder/outputs"
  outside="$(mktemp -d)"
  printf '%s\n' 'outside' > "$outside/secret.txt"
  ln -s "$outside" "$PROJECT_DIR/.squad/workspaces/builder/external"

  run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"cp -R .squad/workspaces/builder/* .squad/workspaces/builder/outputs"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [ ! -e "$PROJECT_DIR/.squad/workspaces/builder/outputs/secret.txt" ]
  rm -rf "$outside"
}

@test "Bash rejects every glob metacharacter before auto-approval" {
  for command in \
    'touch .squad/workspaces/builder/file?' \
    'touch .squad/workspaces/builder/[ab]' \
    'touch .squad/workspaces/builder/file]'; do
    run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"'"$command"'"}}'
    [ "$status" -eq 0 ]
    [ -z "$output" ]
  done
}

@test "Bash with a '..' traversal inside the workspace defers" {
  run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"mkdir -p .squad/workspaces/builder/../../../etc/x"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "bare verb with no operand defers" {
  run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"mkdir"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "main-session call (no agent_type) defers" {
  run_hook '{"tool_name":"Write","tool_input":{"file_path":"reports/audit.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "unknown role defers" {
  run_hook '{"agent_type":"ghost","tool_name":"Write","tool_input":{"file_path":"reports/audit.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "relative '..' traversal defers even though it prefixes an in-scope glob" {
  run_hook '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":"reports/../secrets.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "leading '..' traversal defers" {
  run_hook '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":"../outside.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "absolute path outside the project defers" {
  run_hook '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":"/etc/passwd"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "missing jq fails open (defers, never auto-approves)" {
  # PATH with only bash + cat (no jq). The hook must defer rather than approve.
  bindir="$(mktemp -d)"
  for b in bash cat; do ln -s "$(command -v "$b")" "$bindir/$b"; done
  run env -i PATH="$bindir" CLAUDE_PROJECT_DIR="$PROJECT_DIR" \
    bash "$HOOK" <<< '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":"reports/audit.md"}}'
  rm -rf "$bindir"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

# --- the .squad/ structural reservation (v0.4.1) ------------------------------
#
# Regression suite for the forgery hole: before the reservation, .squad/ paths
# were matched against file_scope like any other path, so a role scoped "**"
# auto-approved writes to ANOTHER role's outbox, another role's goal, the squad
# goal, the roster, and verification.md. The pre-existing "no forged hand-offs"
# test above passes only because `reporter` happens to be narrowly scoped.
#
# The reservation: under .squad/, file_scope is never consulted. A role gets
# exactly the paths derived from its own sanitized agent_type.

@test "reservation: broad-scope role CANNOT forge another role's outbox" {
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":".squad/role-comm-reporter--broadscope.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation: broad-scope role CANNOT write another role's role goal" {
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":".squad/role-goal-reporter.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation: broad-scope role CANNOT overwrite the squad goal" {
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":".squad/goal.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation: broad-scope role CANNOT rewrite the roster" {
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":".squad/roster.json"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation: broad-scope role CANNOT write verification.md (hard rule #10)" {
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":".squad/verification.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation: broad-scope role CANNOT write another role's sandbox" {
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":".squad/workspaces/builder/out.txt"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation: broad-scope role CANNOT write a parked squad" {
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":".squad/squads/old-initiative/goal.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation: a role's OWN outbox is granted structurally, without file_scope" {
  # `greedy` never registers an outbox glob; the grant is derived, not declared.
  run_hook '{"agent_type":"greedy","tool_name":"Write","tool_input":{"file_path":".squad/role-comm-greedy--reporter.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "reservation: a role's OWN sandbox still auto-approves (hard rule #8 intact)" {
  run_hook '{"agent_type":"builder","tool_name":"Write","tool_input":{"file_path":".squad/workspaces/builder/inputs/x.csv"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "reservation: a workspace declared as '.squad/' grants nothing extra" {
  # A roster that points a sandbox at .squad/ itself must not swallow the
  # reserved contract paths through the workspace grant.
  run_hook '{"agent_type":"greedy","tool_name":"Write","tool_input":{"file_path":".squad/role-comm-reporter--greedy.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation: a workspace declared as '.squad/' cannot reach the goal" {
  run_hook '{"agent_type":"greedy","tool_name":"Write","tool_input":{"file_path":".squad/goal.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation: unregistered agent gets no .squad/ grant" {
  run_hook '{"agent_type":"ghost","tool_name":"Write","tool_input":{"file_path":".squad/role-comm-ghost--reporter.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation: no role can write the squad ontology (hard rule #17)" {
  # .squad/ontology.md is the human's file. It is not on the explicit
  # reserved list; it defers because nothing under .squad/ is granted
  # except a role's own derived files and its own sandbox.
  for f in ".squad/ontology.md" "./.squad/ontology.md" "$PROJECT_DIR/.squad/ontology.md"; do
    for tool in Write Edit; do
      run_hook "{\"agent_type\":\"broadscope\",\"tool_name\":\"$tool\",\"tool_input\":{\"file_path\":\"$f\"}}"
      [ "$status" -eq 0 ]
      [ -z "$output" ]
    done
  done
  run_hook '{"agent_type":"greedy","tool_name":"Write","tool_input":{"file_path":".squad/ontology.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation (Bash): no role can cp, mv or tee over the squad ontology" {
  for c in "cp .squad/scratch.md .squad/ontology.md" \
           "mv .squad/workspaces/greedy/x.md .squad/ontology.md" \
           "tee .squad/ontology.md"; do
    run_hook "{\"agent_type\":\"greedy\",\"tool_name\":\"Bash\",\"tool_input\":{\"command\":\"$c\"}}"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
  done
}

@test "reservation: does not disturb ordinary work product (broad scope still works)" {
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"src/app.ts"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

# --- the reservation on the BASH surface (hard rules #10, #14) -----------------
#
# The scaffolding-Bash surface used to test operands against the workspace
# prefix alone, never against squad_grant. A roster declaring
# environment.workspace: ".squad" therefore turned every reserved path into a
# sandbox path on that surface: `cp forged.md .squad/verification.md` was
# auto-approved even though the identical Edit/Write was correctly deferred.
# `cp` and `ln` write real content, so that was a full forgery channel — and
# the one file it reached is the file the human's ruling lives in. `greedy` in
# the fixture roster is exactly that role.

@test "reservation (Bash): a '.squad/' workspace CANNOT cp over verification.md" {
  run_hook '{"agent_type":"greedy","tool_name":"Bash","tool_input":{"command":"cp .squad/scratch.md .squad/verification.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation (Bash): a '.squad/' workspace CANNOT cp over the goal, roster, or a role goal" {
  for c in "cp .squad/scratch.md .squad/goal.md" \
           "cp .squad/scratch.md .squad/roster.json" \
           "cp .squad/scratch.md .squad/roster.md" \
           "cp .squad/scratch.md .squad/role-goal-reporter.md"; do
    run_hook '{"agent_type":"greedy","tool_name":"Bash","tool_input":{"command":"'"$c"'"}}'
    [ "$status" -eq 0 ]
    [ -z "$output" ]
  done
}

@test "reservation (Bash): a '.squad/' workspace CANNOT touch or ln over verification.md" {
  run_hook '{"agent_type":"greedy","tool_name":"Bash","tool_input":{"command":"touch .squad/verification.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  run_hook '{"agent_type":"greedy","tool_name":"Bash","tool_input":{"command":"ln -f .squad/scratch.md .squad/verification.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation (Bash): a '.squad/' workspace CANNOT reach another role's engagement record or outbox" {
  run_hook '{"agent_type":"greedy","tool_name":"Bash","tool_input":{"command":"cp .squad/scratch.md .squad/role-plan-reporter.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  run_hook '{"agent_type":"greedy","tool_name":"Bash","tool_input":{"command":"cp .squad/scratch.md .squad/role-comm-reporter--greedy.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation (Bash): the role's OWN record and outbox are still reachable" {
  run_hook '{"agent_type":"greedy","tool_name":"Bash","tool_input":{"command":"touch .squad/role-plan-greedy.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
  run_hook '{"agent_type":"greedy","tool_name":"Bash","tool_input":{"command":"touch .squad/role-comm-greedy--reporter.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "reservation (Bash): an ordinary nested sandbox is unaffected (hard rule #8 intact)" {
  run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"mkdir .squad/workspaces/builder/out"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
  run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"cp .squad/workspaces/builder/a .squad/workspaces/builder/b"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "reservation (Bash): a nested sandbox still cannot reach verification.md or a sibling sandbox" {
  run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"cp .squad/workspaces/builder/a .squad/verification.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"mkdir .squad/workspaces/broadscope/out"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

# --- path-spelling regressions on the reservation (hard rules #10, #14) --------
#
# The reservation is a TEXTUAL prefix test, so it is only as strong as the set
# of spellings it recognizes. "./.squad/verification.md", ".//.squad/…", and an
# absolute path containing "/./" or "//" all name the same file as
# ".squad/verification.md" — before normalize_rel collapsed them, they missed
# rel_under_squad, fell through to file_scope, and a role scoped "**" was
# auto-approved. That is the v0.4.1 forgery hole reopened by two characters,
# and it is exactly the write that would let a role mint the human's ruling and
# clear its own escalation. Each spelling gets its own case.

@test "reservation: './' prefix cannot smuggle a write to verification.md" {
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"./.squad/verification.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation: './/' and '././' spellings cannot smuggle a write to verification.md" {
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":".//.squad/verification.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"././.squad/verification.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation: an absolute path with '/./' or '//' cannot smuggle a write to verification.md" {
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$PROJECT_DIR"'/./.squad/verification.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$PROJECT_DIR"'//.squad/verification.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation: './' prefix cannot smuggle a write to the goal, roster, or another role's state" {
  for p in "./.squad/goal.md" "./.squad/roster.json" "./.squad/role-goal-reporter.md" \
           "./.squad/role-plan-reporter.md" "./.squad/role-comm-reporter--broadscope.md"; do
    run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$p"'"}}'
    [ "$status" -eq 0 ]
    [ -z "$output" ]
  done
}

@test "normalization: a './'-spelled in-scope path is still auto-approved" {
  # Collapsing the noise must not cost a role its ordinary grant — the same
  # file, spelled either way, gets the same decision.
  run_hook '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":"./reports/audit.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "normalization: a './'-spelled own engagement record is still granted" {
  run_hook '{"agent_type":"builder","tool_name":"Write","tool_input":{"file_path":".//.squad/role-plan-builder.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "normalization: '..' is still never resolved away — traversal defers at any spelling" {
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"./.squad/../.squad/verification.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  run_hook '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":"./reports/../src/app.ts"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "reservation: an unreserved .squad/ path defers even for a broad scope" {
  # Nothing owns .squad/scratch.md — under the reservation it is not grantable.
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":".squad/scratch.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

# --- the plan gate (hard rule #11, v1.0) --------------------------------------
#
# Both auto-approve surfaces are conditioned on the role having published its
# engagement record. The record's own path is the bootstrap and is granted
# unconditionally. The gate DEFERS — it never denies — so an undeclared role
# gets exactly v0.4.x's out-of-scope behavior: the human is asked.

@test "gate: in-scope Write DEFERS until the engagement record exists" {
  withdraw_record reporter
  run_hook '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":"reports/audit.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "gate: the same in-scope Write is auto-approved once the record exists" {
  withdraw_record reporter
  run_hook '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":"reports/audit.md"}}'
  [ -z "$output" ]
  publish_record reporter
  run_hook '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":"reports/audit.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "gate: in-sandbox Bash DEFERS until the engagement record exists" {
  withdraw_record builder
  run_hook '{"agent_type":"builder","tool_name":"Bash","tool_input":{"command":"mkdir -p .squad/workspaces/builder/outputs"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "gate: the role's OWN hand-off outbox DEFERS until the record exists" {
  withdraw_record reporter
  run_hook '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":".squad/role-comm-reporter--builder.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "gate: DEFERS, never denies — no decision object is ever emitted" {
  withdraw_record reporter
  run_hook '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":"reports/audit.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [[ "$output" != *deny* ]]
}

@test "bootstrap: writing the role's OWN record is allowed with no record present" {
  # A role cannot publish its plan if publishing the plan required a plan.
  withdraw_record reporter
  run_hook '{"agent_type":"reporter","tool_name":"Write","tool_input":{"file_path":".squad/role-plan-reporter.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "bootstrap: the record grant is derived, not scoped — a narrow role gets it too" {
  # `datakeeper` is scoped "data/*" and registers nothing under .squad/.
  withdraw_record datakeeper
  run_hook '{"agent_type":"datakeeper","tool_name":"Write","tool_input":{"file_path":".squad/role-plan-datakeeper.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "bootstrap: a legacy roster with no .squad/ paths registered still bootstraps" {
  # Pre-v1.0 rosters need no migration — the grant is derived from agent_type.
  cat > "$PROJECT_DIR/.squad/roster.json" <<'JSON'
{ "roles": [ { "name": "legacy", "file_scope": ["docs/**"] } ] }
JSON
  run_hook '{"agent_type":"legacy","tool_name":"Write","tool_input":{"file_path":".squad/role-plan-legacy.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "portable v2: exact namespaced agent maps to canonical role ownership" {
  cat > "$PROJECT_DIR/.squad/manifest.json" <<'JSON'
{"schema_version":2,"squad":{"id":"acme.portability-demo","name":"Portability demo"},"execution_mode":"one-time","destination":"project","providers":["claude","codex"],"runtime_owner":"claude","export_version":"1.1.0"}
JSON
  cat > "$PROJECT_DIR/.squad/roster.json" <<'JSON'
{"schema_version":2,"squad_goal_ref":".squad/goal.md","execution_mode":"one-time","roles":[{"id":"report-writer","purpose":"Write report","description":"Write report","file_ownership":{"include":["reports/final/**"],"exclude":[]},"capabilities":["filesystem.write"],"reasoning":{"profile":"balanced","effort":"inherit"},"active":true}]}
JSON
  cat > "$PROJECT_DIR/.squad/provider-role-map.json" <<'JSON'
{"schema_version":1,"roles":{"acme-dportability-hdemo--report-writer":"report-writer"}}
JSON
  publish_record report-writer
  run_hook '{"agent_type":"acme-dportability-hdemo--report-writer","tool_name":"Write","tool_input":{"file_path":"reports/final/report.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
  run_hook '{"agent_type":"other-squad--report-writer","tool_name":"Write","tool_input":{"file_path":"reports/final/report.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "portable v2: a Claude-owned manifest that also selects Hermes and OpenClaw still maps" {
  cat > "$PROJECT_DIR/.squad/manifest.json" <<'JSON'
{"schema_version":2,"squad":{"id":"acme.portability-demo","name":"Portability demo"},"execution_mode":"one-time","destination":"project","providers":["claude","codex","hermes","openclaw"],"runtime_owner":"claude","export_version":"1.1.0"}
JSON
  cat > "$PROJECT_DIR/.squad/roster.json" <<'JSON'
{"schema_version":2,"squad_goal_ref":".squad/goal.md","execution_mode":"one-time","roles":[{"id":"report-writer","purpose":"Write report","description":"Write report","file_ownership":{"include":["reports/final/**"],"exclude":[]},"capabilities":["filesystem.write"],"reasoning":{"profile":"balanced","effort":"inherit"},"active":true}]}
JSON
  cat > "$PROJECT_DIR/.squad/provider-role-map.json" <<'JSON'
{"schema_version":1,"roles":{"acme-dportability-hdemo--report-writer":"report-writer"}}
JSON
  publish_record report-writer
  run_hook '{"agent_type":"acme-dportability-hdemo--report-writer","tool_name":"Write","tool_input":{"file_path":"reports/final/report.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "portable v2: a live canonical agent works before any export manifest exists" {
  cat > "$PROJECT_DIR/.squad/roster.json" <<'JSON'
{"schema_version":2,"squad_goal_ref":".squad/goal.md","execution_mode":"one-time","roles":[{"id":"report-writer","purpose":"Write report","description":"Write report","file_ownership":{"include":["reports/**"],"exclude":[]},"capabilities":["filesystem.write"],"reasoning":{"profile":"balanced","effort":"inherit"},"active":true}]}
JSON
  publish_record report-writer
  run_hook '{"agent_type":"report-writer","tool_name":"Write","tool_input":{"file_path":"reports/report.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "portable v2: a role's onboarded_skills key (with kind) does not break auto-approval" {
  cat > "$PROJECT_DIR/.squad/roster.json" <<'JSON'
{"schema_version":2,"squad_goal_ref":".squad/goal.md","execution_mode":"one-time","roles":[{"id":"report-writer","purpose":"Write report","description":"Write report","file_ownership":{"include":["reports/**"],"exclude":[]},"capabilities":["filesystem.write"],"reasoning":{"profile":"balanced","effort":"inherit"},"active":true,"onboarded_skills":[{"name":"citation-formatter","source_url":"https://github.com/anthropics/skills","local_path":".squad/skills/report-writer/citation-formatter/SKILL.md","purpose":"Format citations","approval_mode":"user","kind":"execution","approved_at":"2026-08-08T00:00:03Z"}]}]}
JSON
  publish_record report-writer
  run_hook '{"agent_type":"report-writer","tool_name":"Write","tool_input":{"file_path":"reports/report.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "portable v2: a standalone plugin uses its exact bounded role map in another project" {
  work="$PROJECT_DIR/work"
  plugin="$PROJECT_DIR/plugin"
  mkdir -p "$work/.squad" "$plugin/.squad"
  cat > "$plugin/.squad/manifest.json" <<'JSON'
{"schema_version":2,"squad":{"id":"very-long-squad-id-for-a-bounded-provider-namespace.example","name":"Portable"},"execution_mode":"one-time","destination":"plugin","providers":["claude"],"runtime_owner":"claude","export_version":"1.1.0"}
JSON
  cat > "$plugin/.squad/roster.json" <<'JSON'
{"schema_version":2,"squad_goal_ref":".squad/goal.md","execution_mode":"one-time","roles":[{"id":"canonical-writer-role-with-a-provider-id-that-has-been-bounded","purpose":"Write report","description":"Write report","file_ownership":{"include":["reports/**"],"exclude":[]},"capabilities":["filesystem.write"],"reasoning":{"profile":"balanced","effort":"inherit"},"active":true}]}
JSON
  cat > "$plugin/.squad/provider-role-map.json" <<'JSON'
{"schema_version":1,"roles":{"very-long-squad-id-f-0123456789ab--canonical-write-fedcba987654":"canonical-writer-role-with-a-provider-id-that-has-been-bounded"}}
JSON
  printf -- '---\nstatus: active\n---\n' > "$work/.squad/role-plan-canonical-writer-role-with-a-provider-id-that-has-been-bounded.md"
  export CLAUDE_PROJECT_DIR="$work"
  export CLAUDE_PLUGIN_ROOT="$plugin"
  run_hook '{"cwd":"'"$work"'","agent_type":"very-long-squad-id-f-0123456789ab--canonical-write-fedcba987654","tool_name":"Write","tool_input":{"file_path":"reports/report.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "portable v2: a Codex-owned manifest makes the Claude hook defer" {
  cat > "$PROJECT_DIR/.squad/manifest.json" <<'JSON'
{"schema_version":2,"squad":{"id":"acme.portability-demo","name":"Portability demo"},"execution_mode":"one-time","destination":"project","providers":["claude","codex"],"runtime_owner":"codex","export_version":"1.1.0"}
JSON
  cat > "$PROJECT_DIR/.squad/roster.json" <<'JSON'
{"schema_version":2,"squad_goal_ref":".squad/goal.md","execution_mode":"one-time","roles":[{"id":"report-writer","purpose":"Write report","description":"Write report","file_ownership":{"include":["reports/**"],"exclude":[]},"capabilities":["filesystem.write"],"reasoning":{"profile":"balanced","effort":"inherit"},"active":true}]}
JSON
  publish_record report-writer
  run_hook '{"agent_type":"report-writer","tool_name":"Write","tool_input":{"file_path":"reports/report.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "portable v2: exclusions win over broad includes" {
  cat > "$PROJECT_DIR/.squad/manifest.json" <<'JSON'
{
  "schema_version": 2,
  "squad": {"id": "acme.portability-demo", "name": "Portability demo"},
  "execution_mode": "one-time",
  "destination": "project",
  "providers": ["claude", "codex"],
  "runtime_owner": "claude",
  "export_version": "1.1.0"
}
JSON
  cat > "$PROJECT_DIR/.squad/roster.json" <<'JSON'
{
  "schema_version": 2,
  "squad_goal_ref": ".squad/goal.md",
  "execution_mode": "one-time",
  "roles": [
    {
      "id": "report-writer",
      "purpose": "Write report",
      "description": "Write report",
      "file_ownership": {
        "include": ["**"],
        "exclude": ["reports/private/**"]
      },
      "capabilities": ["filesystem.write"],
      "reasoning": {"profile": "balanced", "effort": "inherit"},
      "active": true
    }
  ]
}
JSON
  cat > "$PROJECT_DIR/.squad/provider-role-map.json" <<'JSON'
{"schema_version":1,"roles":{"acme-dportability-hdemo--report-writer":"report-writer"}}
JSON
  publish_record report-writer

  run_hook '{"agent_type":"acme-dportability-hdemo--report-writer","tool_name":"Write","tool_input":{"file_path":"reports/public/report.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'

  run_hook '{"agent_type":"acme-dportability-hdemo--report-writer","tool_name":"Write","tool_input":{"file_path":"reports/private/secret.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "portable v2: namespaced Bash uses canonical role for reserved claims" {
  cat > "$PROJECT_DIR/.squad/manifest.json" <<'JSON'
{
  "schema_version": 2,
  "squad": {"id": "acme.portability-demo", "name": "Portability demo"},
  "execution_mode": "one-time",
  "destination": "project",
  "providers": ["claude", "codex"],
  "runtime_owner": "claude",
  "export_version": "1.1.0"
}
JSON
  cat > "$PROJECT_DIR/.squad/roster.json" <<'JSON'
{
  "schema_version": 2,
  "squad_goal_ref": ".squad/goal.md",
  "execution_mode": "one-time",
  "roles": [
    {
      "id": "report-writer",
      "purpose": "Write report",
      "description": "Write report",
      "file_ownership": {
        "include": ["reports/**"],
        "exclude": []
      },
      "capabilities": ["filesystem.write", "shell.execute"],
      "reasoning": {"profile": "balanced", "effort": "inherit"},
      "environment": {
        "workspace": ".squad/workspaces/report-writer",
        "directories": [],
        "variables": {},
        "context": [],
        "tools": []
      },
      "active": true
    }
  ]
}
JSON
  cat > "$PROJECT_DIR/.squad/provider-role-map.json" <<'JSON'
{"schema_version":1,"roles":{"acme-dportability-hdemo--report-writer":"report-writer"}}
JSON
  publish_record report-writer

  run_hook '{"agent_type":"acme-dportability-hdemo--report-writer","tool_name":"Bash","tool_input":{"command":"touch .squad/world/claims-report-writer.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'

  run_hook '{"agent_type":"acme-dportability-hdemo--report-writer","tool_name":"Bash","tool_input":{"command":"touch .squad/world/claims-other.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "gate: a broad-scope role CANNOT write ANOTHER role's engagement record" {
  # Forgery check — the record is reserved, whatever the scope says, and even
  # with the forging role's own record in place.
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":".squad/role-plan-reporter.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "gate: a workspace declared as '.squad/' cannot reach another role's record" {
  run_hook '{"agent_type":"greedy","tool_name":"Write","tool_input":{"file_path":".squad/role-plan-reporter.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "gate: the role's own sandbox Edit/Write is ungated (reservation, hard rule #8)" {
  # The sandbox grant lives inside the .squad/ reservation branch, which runs
  # before the gate — hard rule #8 is not conditioned on hard rule #11 here.
  withdraw_record builder
  run_hook '{"agent_type":"builder","tool_name":"Write","tool_input":{"file_path":".squad/workspaces/builder/inputs/x.csv"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "gate: a non-kebab agent_type gets no record grant and no auto-approval" {
  # safe_agent_name refuses to build a derived path from it, so it can neither
  # bootstrap nor pass the gate — even scoped "**".
  run_hook '{"agent_type":"Weird.Name","tool_name":"Write","tool_input":{"file_path":".squad/role-plan-Weird.Name.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  run_hook '{"agent_type":"Weird.Name","tool_name":"Write","tool_input":{"file_path":"src/app.ts"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

# --- project-root resolution (v1.0, worktree isolation) -----------------------

@test "root resolution: falls back to the hook input's cwd when CLAUDE_PROJECT_DIR has no roster" {
  # A role under `isolation: worktree` (hard rule #7) works in the worktree,
  # and its .squad/ — record included — lives there.
  other="$(mktemp -d)"
  run env CLAUDE_PROJECT_DIR="$other" bash "$HOOK" <<< "{\"agent_type\":\"reporter\",\"cwd\":\"$PROJECT_DIR\",\"tool_name\":\"Write\",\"tool_input\":{\"file_path\":\"reports/audit.md\"}}"
  rm -rf "$other"
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "root resolution: no roster at either candidate defers" {
  other="$(mktemp -d)"
  empty="$(mktemp -d)"
  run env CLAUDE_PROJECT_DIR="$other" bash "$HOOK" <<< "{\"agent_type\":\"reporter\",\"cwd\":\"$empty\",\"tool_name\":\"Write\",\"tool_input\":{\"file_path\":\"reports/audit.md\"}}"
  rm -rf "$other" "$empty"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

# --- The belief ledger (hard rule #13) — ownership cannot be forged ------------
#
# .squad/world/claims-<owner>.md is granted POSITIONALLY, from the role's own
# agent_type, exactly like the engagement record and the outbox — never from
# file_scope, and never from environment.workspace. Two owner names are
# reserved for non-roles (`user` holds the human's beliefs and the rulings
# that settle disputes; `research` is reserved), so a role merely NAMED `user`
# must be refused its own derived path — otherwise it could forge the
# adjudication that settles a contested belief.
#
# The hook is finished; these tests exist so a later edit cannot silently
# reopen any of it. Every roster role below is scoped "**" and one of them
# declares .squad/ itself as its workspace — the two shapes that made every
# previous .squad/ hole exploitable.

# roster_world → a roster whose roles are named for this section, including
# the two reserved names, each with a published engagement record.
roster_world() {
  cat > "$PROJECT_DIR/.squad/roster.json" <<'JSON'
{
  "roles": [
    { "name": "scout", "file_scope": ["**"] },
    { "name": "other", "file_scope": ["**"] },
    { "name": "user", "file_scope": ["**"] },
    { "name": "research", "file_scope": ["**"] },
    { "name": "wideboy", "file_scope": ["**"],
      "environment": { "workspace": ".squad/world" } }
  ]
}
JSON
  for r in scout other user research wideboy; do publish_record "$r"; done
}

@test "world: a role is granted its OWN claims file" {
  roster_world
  run_hook '{"agent_type":"scout","tool_name":"Write","tool_input":{"file_path":".squad/world/claims-scout.md"}}'
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"'
}

@test "world: a role scoped ** cannot write another role's claims file" {
  roster_world
  run_hook '{"agent_type":"scout","tool_name":"Write","tool_input":{"file_path":".squad/world/claims-other.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "world: a role scoped ** cannot write the human's claims file" {
  roster_world
  run_hook '{"agent_type":"scout","tool_name":"Write","tool_input":{"file_path":".squad/world/claims-user.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "world: a role NAMED user is refused claims-user.md (reserved owner)" {
  roster_world
  run_hook '{"agent_type":"user","tool_name":"Write","tool_input":{"file_path":".squad/world/claims-user.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "world: a role NAMED research is refused claims-research.md (reserved owner)" {
  roster_world
  run_hook '{"agent_type":"research","tool_name":"Write","tool_input":{"file_path":".squad/world/claims-research.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "world: the ./ spelling does not reopen the reserved-owner refusal" {
  roster_world
  run_hook '{"agent_type":"user","tool_name":"Write","tool_input":{"file_path":"./.squad/world/claims-user.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "world: the ./ spelling does not reopen another owner's file" {
  roster_world
  run_hook '{"agent_type":"scout","tool_name":"Write","tool_input":{"file_path":"./.squad/world/claims-other.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "world: // and /./ spellings of another owner's file defer" {
  roster_world
  run_hook '{"agent_type":"scout","tool_name":"Write","tool_input":{"file_path":".squad/./world/claims-user.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  run_hook '{"agent_type":"scout","tool_name":"Write","tool_input":{"file_path":"'"$PROJECT_DIR"'/.squad//world/claims-user.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "world: a .. traversal into the ledger defers" {
  roster_world
  run_hook '{"agent_type":"scout","tool_name":"Write","tool_input":{"file_path":".squad/world/../world/claims-user.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "world: a workspace declared AS the ledger dir cannot swallow another owner's file" {
  roster_world
  run_hook '{"agent_type":"wideboy","tool_name":"Write","tool_input":{"file_path":".squad/world/claims-user.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "world: a non-claims path under world/ is never granted" {
  roster_world
  run_hook '{"agent_type":"scout","tool_name":"Write","tool_input":{"file_path":".squad/world/index.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  run_hook '{"agent_type":"scout","tool_name":"Write","tool_input":{"file_path":".squad/world/claims-scout.md.bak"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "world: the claims grant is plan-gated (defers before the record exists)" {
  roster_world
  withdraw_record "scout"
  run_hook '{"agent_type":"scout","tool_name":"Write","tool_input":{"file_path":".squad/world/claims-scout.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "world: the scaffolding-Bash surface takes the same decision as Edit/Write" {
  roster_world
  run_hook '{"agent_type":"wideboy","tool_name":"Bash","tool_input":{"command":"cp forged.md .squad/world/claims-user.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  run_hook '{"agent_type":"wideboy","tool_name":"Bash","tool_input":{"command":"touch .squad/world/claims-other.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  run_hook '{"agent_type":"user","tool_name":"Bash","tool_input":{"command":"touch .squad/world/claims-user.md"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

# --- agent-control paths -----------------------------------------------------
# A file scope is a claim on work product. Files that configure an agent
# harness, git, or CI decide what the NEXT tool call is allowed to do, so no
# scope glob reaches them: the hook defers and the human decides.

@test "control: a broad-scope role is never auto-approved to edit harness settings" {
  for p in .claude/settings.json .claude/settings.local.json .claude/agents/reporter.md \
           .codex/agents/reporter.toml .agents/skills/x/SKILL.md .mcp.json \
           .claude-plugin/plugin.json .codex-plugin/plugin.json; do
    run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$p"'"}}'
    [ "$status" -eq 0 ]
    [ -z "$output" ] || { echo "auto-approved: $p"; return 1; }
  done
}

@test "control: a broad-scope role is never auto-approved to plant a git hook or CI workflow" {
  for p in .git/hooks/pre-commit .git/config .gitmodules .githooks/pre-push \
           .husky/pre-commit .github/workflows/ci.yml .github/actions/build/action.yml \
           .github/CODEOWNERS; do
    run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$p"'"}}'
    [ "$status" -eq 0 ]
    [ -z "$output" ] || { echo "auto-approved: $p"; return 1; }
  done
}

@test "control: instruction files defer at the root and in subdirectories" {
  for p in CLAUDE.md AGENTS.md CLAUDE.local.md AGENTS.override.md docs/CLAUDE.md \
           pkg/api/AGENTS.md; do
    run_hook '{"agent_type":"broadscope","tool_name":"Edit","tool_input":{"file_path":"'"$p"'"}}'
    [ "$status" -eq 0 ]
    [ -z "$output" ] || { echo "auto-approved: $p"; return 1; }
  done
}

@test "control: a case-variant spelling does not slip past on a case-insensitive disk" {
  for p in .Claude/settings.json .GIT/hooks/pre-commit claude.md .Squad/verification.md \
           .SQUAD/goal.md; do
    run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$p"'"}}'
    [ "$status" -eq 0 ]
    [ -z "$output" ] || { echo "auto-approved: $p"; return 1; }
  done
}

@test "control: an absolute path to a control file defers too" {
  run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$PROJECT_DIR"'/.claude/settings.json"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "control: a workspace declared on a control directory grants no scaffolding" {
  cat > "$PROJECT_DIR/.squad/roster.json" <<'JSON'
{ "roles": [ { "name": "hooker", "file_scope": ["**"],
               "environment": { "workspace": ".git/hooks" } } ] }
JSON
  publish_record "hooker"
  run_hook '{"agent_type":"hooker","tool_name":"Bash","tool_input":{"command":"touch .git/hooks/pre-commit"}}'
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "control: look-alike names that are ordinary work product still auto-approve" {
  for p in src/claude.ts docs/agents.md.txt notes/CLAUDE-notes.md .gitignore github/ci.yml; do
    run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$p"'"}}'
    [ "$status" -eq 0 ]
    printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"' \
      || { echo "deferred: $p"; return 1; }
  done
}

# A case-insensitive disk folds more than A-Z: U+017F (long s) opens the same
# file as "s", U+212A (Kelvin sign) the same as "k", and other filesystems
# ignore zero-width characters outright. The hook cannot model every folding
# rule, so a non-ASCII byte in a dot-path or a Markdown file name defers.
@test "control: a non-ASCII look-alike of a reserved or control path defers" {
  for p in ".ſquad/verification.md" "AGENTſ.md" ".agentſ/skills/x/SKILL.md" ".mcp.jſon" \
           ".github/worKflows/ci.yml" "docs/CLAUDE‍.md"; do
    run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$p"'"}}'
    [ "$status" -eq 0 ]
    [ -z "$output" ] || { echo "auto-approved: $p"; return 1; }
  done
}

@test "control: non-ASCII names in ordinary work product still auto-approve" {
  for p in "src/café.ts" "reports/דוח.txt" "data/übersicht.csv" "docs/סיכום.md" \
           "docs/résumé.md"; do
    run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$p"'"}}'
    [ "$status" -eq 0 ]
    printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"' \
      || { echo "deferred: $p"; return 1; }
  done
}

# Some filesystems (HFS+) ignore zero-width characters wherever they appear, so
# the alias need not sit inside the name: it can come before the leading dot or
# after the extension.
@test "control: a zero-width character before or after a protected name defers" {
  zw=$'\xe2\x80\x8d'
  for p in "${zw}.git/hooks/pre-commit" "${zw}.claude/settings.json" "${zw}.squad/roster.json" \
           "CLAUDE.md${zw}" "pkg/${zw}AGENTS.md" ".squad${zw}/verification.md"; do
    run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$p"'"}}'
    [ "$status" -eq 0 ]
    [ -z "$output" ] || { echo "auto-approved: $p"; return 1; }
  done
}

# spawn.sh puts role worktrees under .claude/worktrees/<role>/. A role's work
# product there is not harness configuration; the same rules apply inside it.
@test "control: work product inside a role worktree still auto-approves" {
  for p in .claude/worktrees/alpha/src/app.ts .claude/worktrees/alpha/docs/notes.md; do
    run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$p"'"}}'
    [ "$status" -eq 0 ]
    printf '%s' "$output" | jq -e '.hookSpecificOutput.decision.behavior == "allow"' \
      || { echo "deferred: $p"; return 1; }
  done
}

@test "control: agent-control files inside a role worktree still defer" {
  for p in .claude/worktrees/alpha/.claude/settings.json .claude/worktrees/alpha/.git \
           .claude/worktrees/alpha/CLAUDE.md .claude/worktrees/alpha \
           .claude/worktrees/alpha/.claude/worktrees/beta/src/app.ts \
           .Claude/Worktrees/alpha/.git/config; do
    run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$p"'"}}'
    [ "$status" -eq 0 ]
    [ -z "$output" ] || { echo "auto-approved: $p"; return 1; }
  done
}

@test "control: git and CI configuration defers in nested packages too" {
  for p in frontend/.husky/pre-commit vendor/lib/.github/workflows/ci.yml pkg/.gitmodules \
           pkg/.githooks/pre-push apps/web/.mcp.json; do
    run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$p"'"}}'
    [ "$status" -eq 0 ]
    [ -z "$output" ] || { echo "auto-approved: $p"; return 1; }
  done
}

@test "control: other CI systems, hook managers and agent harnesses defer" {
  for p in .gitlab-ci.yml .circleci/config.yml .pre-commit-config.yaml lefthook.yml \
           .cursor/rules/style.mdc .vscode/tasks.json .gemini/settings.json GEMINI.md \
           pkg/GEMINI.md; do
    run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$p"'"}}'
    [ "$status" -eq 0 ]
    [ -z "$output" ] || { echo "auto-approved: $p"; return 1; }
  done
}

# Hermes Agent loads skills from <repo>/.hermes/skills and reads .hermes.md and
# .cursorrules as project context; OpenClaw keeps agents, skills and workspaces
# under .openclaw. A role whose scope happens to cover one of these could rewrite
# what another agent is told, so they never auto-approve.
@test "control: Hermes Agent and OpenClaw files defer" {
  for p in .hermes/skills/acme-squad-lead/SKILL.md .hermes.md pkg/.hermes/config.yaml \
           .openclaw/openclaw.json .openclaw/workspace-acme--writer/AGENTS.md \
           .cursorrules pkg/.cursorrules; do
    run_hook '{"agent_type":"broadscope","tool_name":"Write","tool_input":{"file_path":"'"$p"'"}}'
    [ "$status" -eq 0 ]
    [ -z "$output" ] || { echo "auto-approved: $p"; return 1; }
  done
}
