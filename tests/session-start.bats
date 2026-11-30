#!/usr/bin/env bats
# Table-driven tests for hooks/session-start.sh
#
# The hook injects the squad goal (unchanged behavior) and, since hard rules
# #14/#15, an open-escalation notice appended AFTER the goal:
#   goal injected · no-goal nudge unchanged · one open escalation notified ·
#   escalation resolved via resolved_escalations not notified · multiple
#   escalations counted · status: active not counted · malformed
#   verification.md degrades safely · no .squad/ at all emits nothing · exit 0 on every
#   path · byte-identical output when nothing is escalated.
#
# THE LOAD-BEARING INVARIANT is exercised indirectly here: "resolved" is
# recognized ONLY via .squad/verification.md's frontmatter
# resolved_escalations: list, never via anything on the role-plan record
# itself (there is no `resolved` status, no `resolution:` field — a role
# has nothing in its own file it could flip to silence this notice).
#
# Since hard rule #12, the hook also appends the partner model
# (.squad/partner.md) immediately after the goal:
#   goal-only behavior unchanged when no partner.md exists · partner
#   appended after the goal, in the documented order relative to the
#   escalation notice · appended even with no squad goal set (the file
#   describes the human, not the squad) · empty partner.md ([ -s ] gate)
#   changes nothing, byte-identical · absent partner.md is byte-identical
#   to a build with no partner-model support · exit 0 even when
#   partner.md is unreadable.

setup() {
  HOOK="$BATS_TEST_DIRNAME/../hooks/session-start.sh"
  PROJECT_DIR="$(mktemp -d)"
  export CLAUDE_PROJECT_DIR="$PROJECT_DIR"
}

teardown() {
  rm -rf "$PROJECT_DIR"
  if [ -n "${PLUGIN_DIR:-}" ]; then
    rm -rf "$PLUGIN_DIR"
  fi
}

# run_hook → invoke the hook with an empty stdin payload (SessionStart's
# input carries no fields this hook reads); $output captures stdout+stderr.
run_hook() {
  run bash -c "printf '{}' | '$HOOK'"
}

# ctx → the decoded additionalContext string from the last $output.
ctx() {
  printf '%s' "$output" | jq -r '.hookSpecificOutput.additionalContext'
}

publish_goal() {
  mkdir -p "$PROJECT_DIR/.squad"
  printf '%s\n' "$1" > "$PROJECT_DIR/.squad/goal.md"
}

publish_manifest() {
  mkdir -p "$PROJECT_DIR/.squad"
  printf '%s\n' "$1" > "$PROJECT_DIR/.squad/manifest.json"
}

publish_plugin_snapshot() {
  local owner="${1:-claude}" providers="${2:-[\"claude\"]}"
  PLUGIN_DIR="$(mktemp -d)"
  export CLAUDE_PLUGIN_ROOT="$PLUGIN_DIR"
  mkdir -p "$PLUGIN_DIR/.squad/context"
  printf '{"schema_version":2,"squad":{"id":"portable.demo","name":"Demo"},"execution_mode":"one-time","destination":"plugin","providers":%s,"runtime_owner":"%s","export_version":"1.1.0"}\n' \
    "$providers" "$owner" > "$PLUGIN_DIR/.squad/manifest.json"
  printf '%s\n' '{"schema_version":1,"squad_goal":{"source":".squad/goal.md","status":"included","snapshot":"context/squad-goal.md"},"role_goals":[]}' \
    > "$PLUGIN_DIR/.squad/context/index.json"
  printf '%s\n' '# Vendored goal' '' 'Use only the portable snapshot.' \
    > "$PLUGIN_DIR/.squad/context/squad-goal.md"
}

# publish_partner <content> → writes .squad/partner.md with the given
# content (non-empty by construction, since printf always adds a newline).
publish_partner() {
  mkdir -p "$PROJECT_DIR/.squad"
  printf '%s\n' "$1" > "$PROJECT_DIR/.squad/partner.md"
}

# publish_plan <role> <status> → an engagement record for <role> with the
# given frontmatter status (active | escalated | ...).
publish_plan() {
  mkdir -p "$PROJECT_DIR/.squad"
  printf -- '---\nrole: %s\ncreated: 2026-07-29T00:00:00Z\nstatus: %s\n---\n\n# Engagement record — %s\n' \
    "$1" "$2" "$1" > "$PROJECT_DIR/.squad/role-plan-$1.md"
}

# publish_verification <resolved-roles...> → verification.md whose
# frontmatter resolved_escalations: list names each given role.
publish_verification() {
  mkdir -p "$PROJECT_DIR/.squad"
  {
    printf -- '---\n'
    printf 'verdict: partial\n'
    printf 'resolved_escalations:\n'
    for r in "$@"; do
      printf '  - %s\n' "$r"
    done
    printf -- '---\n\n# Squad verification\n'
  } > "$PROJECT_DIR/.squad/verification.md"
}

# --- goal injection (unchanged) ------------------------------------------------

@test "goal is injected as before, unchanged by escalation logic" {
  publish_goal '# Goal

Ship the thing.'
  run_hook
  [ "$status" -eq 0 ]
  out="$(ctx)"
  [[ "$out" == *"[squad-os squad goal in scope — every action must serve this outcome]"* ]]
  [[ "$out" == *"Ship the thing."* ]]
}

@test "no-goal nudge is unchanged when nothing is escalated" {
  mkdir -p "$PROJECT_DIR/.squad"
  run_hook
  [ "$status" -eq 0 ]
  [ "$(ctx)" = "no squad goal set — run /squad-os:squad-onboard to set one" ]
}

# --- portable runtime-owner arbitration ---------------------------------------

@test "v2 project manifest emits only for a selected Claude runtime owner" {
  publish_goal 'Claude-owned project goal.'
  publish_manifest '{"schema_version":2,"squad":{"id":"portable.demo","name":"Demo"},"execution_mode":"one-time","destination":"project","providers":["claude","codex"],"runtime_owner":"claude","export_version":"1.1.0"}'
  run_hook
  [ "$status" -eq 0 ]
  [[ "$(ctx)" == *"Claude-owned project goal."* ]]

  publish_manifest '{"schema_version":2,"squad":{"id":"portable.demo","name":"Demo"},"execution_mode":"one-time","destination":"project","providers":["claude","codex"],"runtime_owner":"codex","export_version":"1.1.0"}'
  run_hook
  [ "$status" -eq 0 ]
  [ -z "$output" ]

  publish_manifest '{"schema_version":2,"squad":{"id":"portable.demo","name":"Demo"},"execution_mode":"one-time","destination":"project","providers":["codex"],"runtime_owner":"claude","export_version":"1.1.0"}'
  run_hook
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "a Claude-owned manifest that also selects Hermes and OpenClaw still emits" {
  publish_goal 'Four-provider goal.'
  publish_manifest '{"schema_version":2,"squad":{"id":"portable.demo","name":"Demo"},"execution_mode":"one-time","destination":"project","providers":["claude","codex","hermes","openclaw"],"runtime_owner":"claude","export_version":"1.1.0"}'
  run_hook
  [ "$status" -eq 0 ]
  [[ "$(ctx)" == *"Four-provider goal."* ]] || false

  publish_manifest '{"schema_version":2,"squad":{"id":"portable.demo","name":"Demo"},"execution_mode":"one-time","destination":"project","providers":["hermes"],"runtime_owner":"none","export_version":"1.1.0"}'
  run_hook
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "malformed or unknown adjacent manifest defers instead of using legacy goal" {
  publish_goal 'Legacy fallback must not leak.'
  publish_manifest '{not-json'
  run_hook
  [ "$status" -eq 0 ]
  [ -z "$output" ]

  publish_manifest '{"schema_version":99,"providers":["claude"],"runtime_owner":"claude"}'
  run_hook
  [ "$status" -eq 0 ]
  [ -z "$output" ]

  publish_manifest '{"schema_version":2,"providers":["claude"],"runtime_owner":"claude"}'
  run_hook
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "standalone plugin emits vendored context and never substitutes live goal" {
  publish_goal 'LIVE SOURCE MUST NOT APPEAR.'
  publish_plugin_snapshot
  run_hook
  [ "$status" -eq 0 ]
  out="$(ctx)"
  [[ "$out" == *"Use only the portable snapshot."* ]]
  [[ "$out" != *"LIVE SOURCE MUST NOT APPEAR"* ]]
}

@test "standalone plugin with missing or unavailable context defers without live fallback" {
  publish_goal 'LIVE SOURCE MUST NOT APPEAR.'
  publish_plugin_snapshot
  rm "$PLUGIN_DIR/.squad/context/squad-goal.md"
  run_hook
  [ "$status" -eq 0 ]
  [ -z "$output" ]

  printf '%s\n' '{"schema_version":1,"squad_goal":{"source":".squad/goal.md","status":"missing","snapshot":null},"role_goals":[]}' \
    > "$PLUGIN_DIR/.squad/context/index.json"
  printf '%s\n' 'forged fallback' > "$PLUGIN_DIR/.squad/context/squad-goal.md"
  run_hook
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "standalone Codex-owned plugin makes Claude session hook defer" {
  publish_plugin_snapshot codex '["claude","codex"]'
  run_hook
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

# --- byte-identical absence contract -------------------------------------------

@test "no .squad/ at all: the hook emits nothing" {
  # PROJECT_DIR has no .squad/ whatsoever — not even the directory. A project
  # that never used a squad gets no nudge in its context, on any session.
  run_hook
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "no .squad/ at all: still silent when jq is missing" {
  bindir="$(mktemp -d)"
  for b in bash cat grep awk; do ln -s "$(command -v "$b")" "$bindir/$b"; done
  run env -i PATH="$bindir" CLAUDE_PROJECT_DIR="$PROJECT_DIR" bash -c "printf '{}' | '$HOOK'"
  rm -rf "$bindir"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "output is byte-identical whether or not the escalation machinery ran, when nothing is escalated" {
  publish_goal 'Goal body.'
  run_hook
  baseline="$output"

  # Add role-plan records, none escalated, and a verification.md with no
  # resolved_escalations at all — must not change a single byte of output.
  publish_plan "alpha" "active"
  publish_plan "beta" "amended"
  {
    printf -- '---\nverdict: met\n---\n\n# Squad verification\n'
  } > "$PROJECT_DIR/.squad/verification.md"

  run_hook
  [ "$status" -eq 0 ]
  [ "$output" = "$baseline" ]
}

# --- open escalation notice ----------------------------------------------------

@test "one open escalation is notified, appended after the goal" {
  publish_goal 'Goal body.'
  publish_plan "alpha" "escalated"
  run_hook
  [ "$status" -eq 0 ]
  out="$(ctx)"
  [[ "$out" == *"Goal body."* ]]
  [[ "$out" == *"[squad-os: 1 open escalation is waiting on your ruling — see .squad/verification.md]"* ]]
  # goal text precedes the notice
  goal_pos=$(printf '%s' "$out" | grep -bo "Goal body." | head -1 | cut -d: -f1)
  notice_pos=$(printf '%s' "$out" | grep -bo "squad-os: 1 open escalation" | head -1 | cut -d: -f1)
  [ "$goal_pos" -lt "$notice_pos" ]
}

@test "escalation resolved via resolved_escalations is not notified" {
  publish_goal 'Goal body.'
  publish_plan "alpha" "escalated"
  publish_verification "alpha"
  run_hook
  [ "$status" -eq 0 ]
  out="$(ctx)"
  [[ "$out" != *"open escalation"* ]]
}

@test "multiple open escalations are counted" {
  publish_goal 'Goal body.'
  publish_plan "alpha" "escalated"
  publish_plan "beta" "escalated"
  publish_plan "gamma" "escalated"
  publish_verification "beta"   # only beta is resolved -> 2 remain open
  run_hook
  [ "$status" -eq 0 ]
  out="$(ctx)"
  [[ "$out" == *"[squad-os: 2 open escalations are waiting on your ruling — see .squad/verification.md]"* ]]
}

@test "escalation resolved via flow-style resolved_escalations: [a, b] is also recognized" {
  publish_goal 'Goal body.'
  publish_plan "alpha" "escalated"
  {
    printf -- '---\nverdict: partial\nresolved_escalations: [alpha, beta]\n---\n\n# Squad verification\n'
  } > "$PROJECT_DIR/.squad/verification.md"
  run_hook
  [ "$status" -eq 0 ]
  out="$(ctx)"
  [[ "$out" != *"open escalation"* ]]
}

@test "a record with status: active is not counted" {
  publish_goal 'Goal body.'
  publish_plan "alpha" "active"
  run_hook
  [ "$status" -eq 0 ]
  out="$(ctx)"
  [[ "$out" != *"open escalation"* ]]
}

# --- degradation --------------------------------------------------------------

@test "malformed verification.md degrades safely (still notifies, still exits 0)" {
  publish_goal 'Goal body.'
  publish_plan "alpha" "escalated"
  # No frontmatter fences at all — garbage content.
  printf 'this is not yaml at all\njust some prose\n' > "$PROJECT_DIR/.squad/verification.md"
  run_hook
  [ "$status" -eq 0 ]
  out="$(ctx)"
  [[ "$out" == *"[squad-os: 1 open escalation is waiting on your ruling — see .squad/verification.md]"* ]]
}

@test "exit 0 on every path, including a role-plan file that is unreadable" {
  publish_goal 'Goal body.'
  publish_plan "alpha" "escalated"
  chmod 000 "$PROJECT_DIR/.squad/role-plan-alpha.md"
  run_hook
  [ "$status" -eq 0 ]
  chmod 644 "$PROJECT_DIR/.squad/role-plan-alpha.md"
}

@test "missing jq: escalation notice still surfaces, goal-content injection degrades with the loss named" {
  publish_goal 'Goal body.'
  publish_plan "alpha" "escalated"
  bindir="$(mktemp -d)"
  for b in bash cat grep awk; do ln -s "$(command -v "$b")" "$bindir/$b"; done
  run env -i PATH="$bindir" CLAUDE_PROJECT_DIR="$PROJECT_DIR" bash -c "printf '{}' | '$HOOK'"
  rm -rf "$bindir"
  [ "$status" -eq 0 ]
  [[ "$output" == *"jq not installed"* ]]
  [[ "$output" == *"full goal injection disabled"* ]]
  [[ "$output" == *"1 open escalation is waiting on your ruling"* ]]
}

# --- partner model (hard rule #12) ----------------------------------------------

@test "goal-only behavior is unchanged when no partner.md exists" {
  publish_goal 'Goal body.'
  run_hook
  [ "$status" -eq 0 ]
  out="$(ctx)"
  [[ "$out" == *"Goal body."* ]]
  [[ "$out" != *"partner model"* ]]
  [[ "$out" != *"partner.md"* ]]
}

@test "partner model is appended after the goal, when present and non-empty" {
  publish_goal 'Goal body.'
  publish_partner '# Partner model

## Decide vs. ask

Always ask first: anything customer-facing.'
  run_hook
  [ "$status" -eq 0 ]
  out="$(ctx)"
  [[ "$out" == *"Goal body."* ]]
  [[ "$out" == *"[squad-os partner model in scope — .squad/partner.md, hard rule #12: told, not inferred]"* ]]
  [[ "$out" == *"Always ask first: anything customer-facing."* ]]
  goal_pos=$(printf '%s' "$out" | grep -bo "Goal body." | head -1 | cut -d: -f1)
  partner_pos=$(printf '%s' "$out" | grep -bo "Always ask first: anything customer-facing." | head -1 | cut -d: -f1)
  [ "$goal_pos" -lt "$partner_pos" ]
}

@test "partner model is appended even with no squad goal set" {
  publish_partner 'Partner content with no goal on file.'
  run_hook
  [ "$status" -eq 0 ]
  out="$(ctx)"
  [[ "$out" == *"no squad goal set"* ]]
  [[ "$out" == *"Partner content with no goal on file."* ]]
}

@test "partner model, escalation notice, and goal coexist in the documented order" {
  publish_goal 'Goal body.'
  publish_plan "alpha" "escalated"
  publish_partner 'Standing constraint: never touch prod directly.'
  run_hook
  [ "$status" -eq 0 ]
  out="$(ctx)"
  goal_pos=$(printf '%s' "$out" | grep -bo "Goal body." | head -1 | cut -d: -f1)
  partner_pos=$(printf '%s' "$out" | grep -bo "Standing constraint" | head -1 | cut -d: -f1)
  notice_pos=$(printf '%s' "$out" | grep -bo "open escalation" | head -1 | cut -d: -f1)
  [ "$goal_pos" -lt "$partner_pos" ]
  [ "$partner_pos" -lt "$notice_pos" ]
}

@test "empty partner.md file ([ -s ] gate) changes nothing, byte-identical" {
  publish_goal 'Goal body.'
  run_hook
  baseline="$output"

  mkdir -p "$PROJECT_DIR/.squad"
  : > "$PROJECT_DIR/.squad/partner.md"   # zero bytes — exists but empty

  run_hook
  [ "$status" -eq 0 ]
  [ "$output" = "$baseline" ]
}

@test "absent partner.md is byte-identical to a build with no partner-model support" {
  publish_goal 'Goal body.'
  publish_plan "alpha" "escalated"
  run_hook
  [ "$status" -eq 0 ]
  out="$(ctx)"
  [[ "$out" == *"Goal body."* ]]
  [[ "$out" == *"1 open escalation"* ]]
  [[ "$out" != *"partner"* ]]
}

@test "exit 0 even when partner.md is unreadable" {
  publish_goal 'Goal body.'
  publish_partner 'Some standing constraint.'
  chmod 000 "$PROJECT_DIR/.squad/partner.md"
  run_hook
  [ "$status" -eq 0 ]
  chmod 644 "$PROJECT_DIR/.squad/partner.md"
}

@test "missing jq: partner model degrades the same way goal content does (no crash, notice still fires)" {
  publish_goal 'Goal body.'
  publish_plan "alpha" "escalated"
  publish_partner 'Some standing constraint.'
  bindir="$(mktemp -d)"
  for b in bash cat grep awk; do ln -s "$(command -v "$b")" "$bindir/$b"; done
  run env -i PATH="$bindir" CLAUDE_PROJECT_DIR="$PROJECT_DIR" bash -c "printf '{}' | '$HOOK'"
  rm -rf "$bindir"
  [ "$status" -eq 0 ]
  [[ "$output" == *"jq not installed"* ]]
  [[ "$output" == *"1 open escalation is waiting on your ruling"* ]]
}

# ---- Context size (Claude Code caps additionalContext at 10,000 characters) ----
#
# Past the cap Claude Code replaces the whole string with a file path and a
# 2,000-character preview, and does not ask the model to read the file. So an
# oversized partner model would silently push the goal out of context, which
# is exactly what hard rule #2 forbids. The hook keeps its own output under
# the cap: the goal first and whole, the partner model cut at a line break
# with a pointer to the file.

# long_lines <count> <label> → <count> lines of 100 characters, each numbered.
long_lines() {
  awk -v n="$1" -v label="$2" 'BEGIN {
    for (i = 1; i <= n; i++) printf "%s line %04d %s\n", label, i, sprintf("%080d", 0)
  }'
}

@test "size: a large partner model is cut at a line break and the goal stays whole" {
  publish_goal "$(long_lines 30 goal)"
  long_lines 120 partner > "$PROJECT_DIR/.squad/partner.md"
  run_hook
  [ "$status" -eq 0 ]
  [ "$(ctx | wc -m)" -le 10000 ]
  ctx | grep -q "goal line 0001"
  ctx | grep -q "goal line 0030"
  ctx | grep -q "partner line 0001"
  ! ctx | grep -q "partner line 0120"
  ctx | grep -q "partner.md is cut here"
  # Every partner line that made it is a whole line.
  [ "$(ctx | grep -c '^partner line [0-9]* 0\{80\}$')" -eq "$(ctx | grep -c '^partner line')" ]
}

@test "size: an oversized goal is cut at a line break and says to read the file" {
  publish_goal "$(long_lines 150 goal)"
  run_hook
  [ "$status" -eq 0 ]
  [ "$(ctx | wc -m)" -le 10000 ]
  ctx | grep -q "goal line 0001"
  ! ctx | grep -q "goal line 0150"
  ctx | grep -q "goal.md is cut here"
}

@test "size: with an oversized goal the partner model is named, not injected" {
  publish_goal "$(long_lines 150 goal)"
  long_lines 20 partner > "$PROJECT_DIR/.squad/partner.md"
  run_hook
  [ "$(ctx | wc -m)" -le 10000 ]
  ! ctx | grep -q "partner line 0001"
  ctx | grep -q "partner.md was left out"
}

@test "size: context under the cap is emitted exactly as before" {
  publish_goal "$(long_lines 30 goal)"
  long_lines 20 partner > "$PROJECT_DIR/.squad/partner.md"
  run_hook
  ! ctx | grep -q "cut here"
  ! ctx | grep -q "left out"
  ctx | grep -q "goal line 0030"
  ctx | grep -q "partner line 0020"
}

@test "size: the escalation notice survives a cut" {
  publish_goal "$(long_lines 150 goal)"
  printf -- '---\nrole: scout\nstatus: escalated\n---\n' > "$PROJECT_DIR/.squad/role-plan-scout.md"
  run_hook
  [ "$(ctx | wc -m)" -le 10000 ]
  ctx | grep -q "open escalation"
}

# Claude Code does not say whether its limit counts characters, UTF-16 units or
# bytes, so the hook measures bytes: no other unit can come out larger. These run
# in a UTF-8 locale, where bash would otherwise count characters.

# utf8_locale → a UTF-8 locale this machine has, or nothing.
utf8_locale() {
  locale -a 2>/dev/null | grep -i -E '^(C|en_US)\.(UTF-8|utf8)$' | head -1
}

# repeat_lines <count> <text> → <count> numbered lines, each ending in <text>.
repeat_lines() {
  awk -v n="$1" -v text="$2" 'BEGIN { for (i = 1; i <= n; i++) printf "goal line %04d %s\n", i, text }'
}

# utf16_units → the length of the decoded context as JavaScript's .length sees it.
utf16_units() {
  printf '%s' "$output" | jq '.hookSpecificOutput.additionalContext
    | explode | map(if . > 65535 then 2 else 1 end) | add'
}

@test "size: a goal of four-byte characters stays under the limit in every unit" {
  local loc; loc="$(utf8_locale)"
  [ -n "$loc" ] || skip "no UTF-8 locale on this machine"
  # 7,200 characters, 11,200 UTF-16 units, 21,200 bytes.
  publish_goal "$(repeat_lines 200 '🎯🎯🎯🎯🎯🎯🎯🎯🎯🎯🎯🎯🎯🎯🎯🎯🎯🎯🎯🎯')"
  LC_ALL="$loc" run_hook
  [ "$status" -eq 0 ]
  [ "$(utf16_units)" -le 10000 ]
  [ "$(ctx | LC_ALL=C wc -c)" -le 10000 ]
  ctx | grep -q "goal line 0001"
  ctx | grep -q "goal.md is cut here"
}

@test "size: a goal written as one long line keeps its start, not just the cut notice" {
  publish_goal "START $(awk 'BEGIN { for (i = 0; i < 12000; i++) printf "a" }') END"
  run_hook
  [ "$status" -eq 0 ]
  [ "$(ctx | LC_ALL=C wc -c)" -le 10000 ]
  ctx | grep -q "START aaaa"
  ! ctx | grep -q " END"
  ctx | grep -q "goal.md is cut here"
  [ "$(ctx | LC_ALL=C wc -c)" -ge 9000 ]
}

@test "size: one long line without spaces is cut between characters, never inside one" {
  local loc; loc="$(utf8_locale)"
  [ -n "$loc" ] || skip "no UTF-8 locale on this machine"
  publish_goal "$(awk 'BEGIN { for (i = 0; i < 5000; i++) printf "目標" }')"
  LC_ALL="$loc" run_hook
  [ "$status" -eq 0 ]
  [ "$(ctx | LC_ALL=C wc -c)" -le 10000 ]
  ctx | grep -q "目標目標"
  # jq replaces a broken sequence with U+FFFD when it encodes the string.
  [ "$(printf '%s' "$output" | jq '.hookSpecificOutput.additionalContext | explode | map(select(. == 65533)) | length')" -eq 0 ]
  ctx | grep -q "goal.md is cut here"
}

@test "size: an oversized partner model written as one long line keeps its start" {
  publish_goal "Ship the thing."
  printf 'PARTNER %s\n' "$(awk 'BEGIN { for (i = 0; i < 12000; i++) printf "b" }')" > "$PROJECT_DIR/.squad/partner.md"
  run_hook
  [ "$status" -eq 0 ]
  [ "$(ctx | LC_ALL=C wc -c)" -le 10000 ]
  ctx | grep -q "Ship the thing."
  ctx | grep -q "PARTNER bbbb"
  ctx | grep -q "partner.md is cut here"
}
