#!/usr/bin/env bash
# permission-request.sh — Squad OS PermissionRequest hook
#
# Fires when Claude Code is about to prompt for permission on a tool call.
# If the call comes from a registered subagent (agent_type set on the hook
# input — confirmed field name per hooks doc + sub-agents doc) it may be
# auto-approved on one of two narrow surfaces; everything else defers to the
# user (no decision emitted → normal permission flow → user prompted; never
# silently denied):
#
#   1. Edit/Write to a file inside the role's file_scope — EXCEPT under
#      .squad/, which is structurally reserved (see below).
#   2. Bash that does pure in-sandbox SCAFFOLDING (mkdir/touch/cp/ln) where
#      EVERY path operand resolves inside the role's environment.workspace.
#      This is the role working freely inside its own sandbox. Anything that
#      cannot be proven contained — a different verb, an operand outside the
#      workspace, any shell metacharacter (so we can't reason about it), or a
#      role with no declared workspace — defers to the user. Installs, network,
#      and global mutations are NOT on this list by design: they are the
#      provisioner's "propose to the user" path, not the running role's.
#
# The two surfaces share the same containment primitives (normalize-to-relative,
# reject ".." traversal, fail-closed on doubt) — auto-approving Bash never
# reopens the path-traversal hole hardened on the Edit/Write surface.
#
# THE .squad/ STRUCTURAL RESERVATION (v0.4.1)
# -------------------------------------------
# .squad/ holds squad STATE, not work product. Consulting file_scope there was a
# forgery hole: a role whose scope is broad — "**", or ".squad/**" — matched, and
# therefore auto-approved writes to another role's hand-off outbox, another
# role's goal, the squad goal, the roster, and verification.md. That defeats the
# v0.3.0 outbox guarantee (true only for narrowly-scoped roles) and hard rule #10
# (a role could write its own verdict).
#
# So: a path under .squad/ NEVER consults file_scope. A role is granted exactly
# the .squad/ paths derived from its OWN sanitized agent_type, and every other
# .squad/ write defers to the user. Derived-not-declared is what makes the grant
# unforgeable — a role cannot widen it, because the roster entry the grant reads
# is selected by the agent_type Claude Code reports, and roster.json itself is
# now deferred.
#
# Granted:
#   - .squad/role-plan-<agent>.md        its own engagement record (rule #11)
#   - .squad/role-comm-<agent>--*        its own hand-off outbox
#   - <its own environment.workspace>/** its own sandbox (hard rule #8)
# Deferred: every other .squad/ path, for every role, at every scope.
#
# AGENT-CONTROL FILES
# -------------------
# Checked before the .squad/ reservation and before file_scope, on both
# surfaces: files that configure an agent harness, git, or CI are never
# auto-approved, whatever the role's scope or workspace says. So is any path
# that could open one of them, or a reserved .squad/ file, under a spelling a
# textual match cannot recognize. See rel_is_agent_control and
# rel_may_alias_protected.
#
# THE PLAN GATE (hard rule #11)
# -----------------------------
# Both auto-approve surfaces above — in-scope Edit/Write and in-sandbox Bash —
# are additionally conditioned on the role having published its engagement
# record at .squad/role-plan-<agent>.md. Autonomy is purchased with intent.
#
# The record's own path is granted UNCONDITIONALLY (see squad_grant): a role
# cannot publish its plan if publishing the plan required a plan. Everything
# else waits on it.
#
# The gate DEFERS, it never denies. A role that declines to declare gets
# exactly the behavior an out-of-scope write got in v0.4.x — the human is
# asked. That is also why a pre-v1.0 roster needs no migration.
#
# Note this is a net WIDENING of three derived paths and a net NARROWING of
# everything else: a role with a narrow scope that never registered its record
# or outbox now gets both structurally, and a role with a broad scope loses the
# rest. Stated plainly because "the hook only ever removes an auto-approval" is
# no longer true. What is true: the hook only ever grants a role its own state.
#
# Always exits 0. Fail-open on any error.

set -u

# Byte-order collation for every case/glob comparison below — locale-dependent
# ranges must never change a containment decision.
LC_ALL=C
export LC_ALL

# Read hook input from stdin into a variable. If anything fails downstream
# we exit 0 with no output, which means "no decision — defer to user".
INPUT=$(cat 2>/dev/null || true)
if [ -z "$INPUT" ]; then
  exit 0
fi

# jq is required for safe JSON parsing. If it's missing, defer to user
# (fail-open — never auto-approve without a parser we trust).
if ! command -v jq >/dev/null 2>&1; then
  exit 0
fi

# --- Extract input fields ----------------------------------------------------

AGENT_TYPE=$(printf '%s' "$INPUT" | jq -r '.agent_type // empty' 2>/dev/null)
TOOL_NAME=$(printf '%s' "$INPUT" | jq -r '.tool_name // empty' 2>/dev/null)
FILE_PATH=$(printf '%s' "$INPUT" | jq -r '.tool_input.file_path // empty' 2>/dev/null)
COMMAND=$(printf '%s' "$INPUT" | jq -r '.tool_input.command // empty' 2>/dev/null)

# Main-session calls (no agent_type) → defer to user. Auto-approval is only
# for subagent/teammate calls where the active role is identifiable.
if [ -z "$AGENT_TYPE" ]; then
  exit 0
fi

# --- Resolve work and configuration roots -----------------------------------
#
# A role running under `isolation: worktree` (hard rule #7) works in a git
# worktree, not the main checkout — and its .squad/ lives there. Resolving
# solely from CLAUDE_PROJECT_DIR is therefore not safe: if that variable points
# at the main checkout, this hook reads the wrong roster (or none), every
# containment check runs against the wrong root, and the role gets no
# auto-approval at all.
#
# The hook input carries `cwd` — where the tool call is actually happening.
# This is always the containment root. The roster may instead be vendored in a
# standalone plugin, so configuration has a separate fallback root. Never use
# the plugin directory as the filesystem boundary for a role working elsewhere.
PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$PWD}"
HOOK_CWD=$(printf '%s' "$INPUT" | jq -r '.cwd // empty' 2>/dev/null)
if [ -n "$HOOK_CWD" ]; then
  PROJECT_DIR="$HOOK_CWD"
fi
PROJECT_ABS=$(cd "$PROJECT_DIR" 2>/dev/null && pwd -P)
PROJECT_LOGICAL_ABS=$(cd "$PROJECT_DIR" 2>/dev/null && pwd -L)
if [ -z "$PROJECT_ABS" ] || [ -z "$PROJECT_LOGICAL_ABS" ]; then
  exit 0
fi

# Exported provider IDs are accepted only through the exact receipt-owned map
# adjacent to their immutable roster and manifest. There is deliberately no
# namespace-prefix decoding: bounded IDs contain hashes and a textual fallback
# can bind the wrong role. Live authoring without a manifest keeps canonical
# v2 IDs; legacy rosters keep their historical `name` lookup.
validate_manifest() {
  jq -e '
    type == "object" and
    ((keys_unsorted - ["schema_version","squad","execution_mode","destination","providers","runtime_owner","export_version"]) | length == 0) and
    .schema_version == 2 and
    (.squad | type == "object") and
    ((.squad | keys_unsorted) - ["id","name","description"] | length == 0) and
    (.squad.id | type == "string" and length <= 63 and test("^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?(?:\\.[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?)*$")) and
    (.squad.name | type == "string" and length > 0) and
    (.execution_mode == "one-time" or .execution_mode == "multi-use" or .execution_mode == "evergreen") and
    (.destination == "session" or .destination == "project" or .destination == "user" or .destination == "plugin") and
    (.providers | type == "array" and length > 0 and all(. == "claude" or . == "codex" or . == "hermes" or . == "openclaw") and length == (unique | length)) and
    (.runtime_owner == "claude" or .runtime_owner == "codex") and
    (.runtime_owner as $owner | .providers | index($owner) != null) and
    (.export_version | type == "string" and test("^(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)(?:-[0-9A-Za-z-]+(?:\\.[0-9A-Za-z-]+)*)?(?:\\+[0-9A-Za-z-]+(?:\\.[0-9A-Za-z-]+)*)?$"))
  ' "$1" >/dev/null 2>&1
}

validate_role_map() {
  jq -e '
    type == "object" and
    ((keys_unsorted - ["schema_version","roles"]) | length == 0) and
    .schema_version == 1 and (.roles | type == "object") and
    (.roles | length > 0) and
    (.roles | to_entries | all(
      (.key | test("^[a-z0-9][a-z0-9-]*$")) and
      (.value | type == "string" and test("^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$"))
    )) and
    ((.roles | to_entries | map(.value) | length) == (.roles | to_entries | map(.value) | unique | length))
  ' "$1" >/dev/null 2>&1
}

validate_v2_roster() {
  jq -e '
    def strings: type == "array" and all(type == "string");
    def role_ok:
      type == "object" and
      ((keys_unsorted - ["id","purpose","description","file_ownership","capabilities","reasoning","active","goal_ref","created","environment","provider_overrides","onboarded_skills"]) | length == 0) and
      (has("id") and has("purpose") and has("description") and has("file_ownership") and has("capabilities") and has("reasoning") and has("active")) and
      (.id | type == "string" and test("^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")) and
      (.purpose | type == "string" and length > 0) and
      (.description | type == "string" and length > 0) and
      (.active | type == "boolean") and
      (.file_ownership | type == "object") and
      ((.file_ownership | keys_unsorted) - ["include","exclude"] | length == 0) and
      (.file_ownership.include | strings and length > 0) and
      (.file_ownership.exclude | strings) and
      (.capabilities | strings and length > 0) and
      (.reasoning | type == "object") and
      ((.reasoning | keys_unsorted) - ["profile","effort"] | length == 0) and
      (.reasoning.profile == "fast" or .reasoning.profile == "balanced" or .reasoning.profile == "deep" or .reasoning.profile == "inherit") and
      (.reasoning.effort == "inherit" or .reasoning.effort == "low" or .reasoning.effort == "medium" or .reasoning.effort == "high" or .reasoning.effort == "xhigh" or .reasoning.effort == "max") and
      ((has("environment") | not) or (
        (.environment | type == "object") and
        ((.environment | keys_unsorted) - ["workspace","directories","variables","context","tools"] | length == 0) and
        (.environment.workspace | type == "string") and
        (.environment.directories | strings) and
        (.environment.variables | type == "object") and
        (.environment.context | type == "array") and
        (.environment.tools | type == "array")
      ));
    type == "object" and
    ((keys_unsorted - ["schema_version","squad_goal_ref","execution_mode","created","roles"]) | length == 0) and
    .schema_version == 2 and
    (.squad_goal_ref | type == "string" and length > 0) and
    (.execution_mode == "one-time" or .execution_mode == "multi-use" or .execution_mode == "evergreen") and
    (.roles | type == "array" and all(role_ok))
  ' "$1" >/dev/null 2>&1
}

validate_legacy_roster() {
  jq -e '
    type == "object" and ((has("schema_version") | not) or .schema_version == null) and
    (.roles | type == "array") and
    all(.roles[]; type == "object" and (.name | type == "string") and (.file_scope | type == "array" and all(type == "string")))
  ' "$1" >/dev/null 2>&1
}

CONFIG_DIR=''
ROSTER=''
ROSTER_KIND=''
ROLE_NAME=''
ROLE_JSON=''
MAP_MATCHES=0
MAP_BLOCKED=0

consider_role_map() {
  local role_map="$1" root manifest roster canonical
  [ -f "$role_map" ] || return 0
  validate_role_map "$role_map" || return 0
  canonical=$(jq -r --arg provider "$AGENT_TYPE" '.roles[$provider] // empty' "$role_map" 2>/dev/null)
  [ -n "$canonical" ] || return 0
  root="${role_map%/provider-role-map.json}"
  manifest="$root/manifest.json"
  roster="$root/roster.json"
  if [ ! -f "$manifest" ] || [ ! -f "$roster" ] || ! validate_manifest "$manifest" \
      || ! validate_v2_roster "$roster" \
      || ! jq -e '.runtime_owner == "claude" and (.providers | index("claude") != null)' \
        "$manifest" >/dev/null 2>&1; then
    MAP_BLOCKED=1
    return 0
  fi
  if ! jq -e --arg role "$canonical" \
      'any(.roles[]; .id == $role and .active == true)' "$roster" >/dev/null 2>&1; then
    MAP_BLOCKED=1
    return 0
  fi
  MAP_MATCHES=$((MAP_MATCHES + 1))
  CONFIG_DIR="$root"
  ROSTER="$roster"
  ROSTER_KIND='v2'
  ROLE_NAME="$canonical"
}

consider_role_map "$PROJECT_ABS/.squad/provider-role-map.json"
for role_map in "$PROJECT_ABS"/.squad/exports/*/provider-role-map.json; do
  [ -f "$role_map" ] || continue
  consider_role_map "$role_map"
done
if [ -n "${CLAUDE_PLUGIN_ROOT:-}" ]; then
  consider_role_map "$CLAUDE_PLUGIN_ROOT/.squad/provider-role-map.json"
fi
if [ -n "${HOME:-}" ]; then
  for role_map in "$HOME"/.squad/squads/*/provider-role-map.json; do
    [ -f "$role_map" ] || continue
    consider_role_map "$role_map"
  done
fi

if [ "$MAP_MATCHES" -gt 0 ] || [ "$MAP_BLOCKED" -eq 1 ]; then
  [ "$MAP_MATCHES" -eq 1 ] && [ "$MAP_BLOCKED" -eq 0 ] || exit 0
else
  # No exported map claimed this provider ID. Only a manifest-free live roster
  # (or a legacy plugin roster) may bind the raw agent_type directly.
  CONFIG_DIR="$PROJECT_ABS/.squad"
  ROSTER="$CONFIG_DIR/roster.json"
  if [ -f "$CONFIG_DIR/manifest.json" ]; then
    exit 0
  fi
  if [ ! -f "$ROSTER" ] && [ -n "${CLAUDE_PLUGIN_ROOT:-}" ] \
      && [ -f "$CLAUDE_PLUGIN_ROOT/.squad/roster.json" ] \
      && [ ! -f "$CLAUDE_PLUGIN_ROOT/.squad/manifest.json" ]; then
    CONFIG_DIR="$CLAUDE_PLUGIN_ROOT/.squad"
    ROSTER="$CONFIG_DIR/roster.json"
  fi
  [ -f "$ROSTER" ] || exit 0
  if jq -e 'has("schema_version") and .schema_version != null' "$ROSTER" >/dev/null 2>&1; then
    validate_v2_roster "$ROSTER" || exit 0
    ROSTER_KIND='v2'
    ROLE_NAME="$AGENT_TYPE"
  else
    validate_legacy_roster "$ROSTER" || exit 0
    ROSTER_KIND='legacy'
    ROLE_NAME="$AGENT_TYPE"
  fi
fi

if [ "$ROSTER_KIND" = 'v2' ]; then
  ROLE_JSON=$(jq -c --arg role "$ROLE_NAME" \
    'first(.roles[] | select(.id == $role and .active == true)) // empty' "$ROSTER" 2>/dev/null)
else
  ROLE_JSON=$(jq -c --arg role "$ROLE_NAME" \
    'first(.roles[] | select(.name == $role and (.active // true) == true)) // empty' "$ROSTER" 2>/dev/null)
fi
[ -n "$ROLE_JSON" ] || exit 0

# --- Shared containment primitives -------------------------------------------

# normalize_rel <raw-path> → prints the project-relative form on stdout.
# Returns 1 if the path is absolute and outside the project root (caller defers).
#
# Cosmetic path noise is collapsed FIRST, before any containment test runs:
# "//", "/./", and a leading "./" all name the same file, and a reservation
# enforced by a textual prefix test is not a reservation if it only recognizes
# one spelling. Before this, ".squad/verification.md" was reserved but
# "./.squad/verification.md" fell through to file_scope and a role scoped "**"
# auto-approved it — the v0.4.1 forgery hole, reopened by two characters, and
# the exact write that would let a role mint its own ruling (hard rules #10,
# #14). skills/squad-verify/scripts/verify.sh's is_squad_path() already
# recognized the "./" form; this brings the hook in line with it.
#
# ".." is deliberately NOT resolved here — has_traversal rejects it outright,
# and textually resolving it would change what a path means whenever a symlink
# is involved. Fail closed, don't get clever.
normalize_rel() {
  local p="$1" rel lead='' rest seg out=''

  case "$p" in
    /*) lead=/ ;;
  esac
  # Rebuild from "/"-separated segments, dropping "" (from "//" or a trailing
  # "/") and "." (from "/./" or a leading "./"). Done with parameter expansion
  # rather than `set -- $p`, so a path containing a glob character is never
  # accidentally expanded here. ".." segments are kept VERBATIM — has_traversal
  # is what rejects them, and it must still be able to see them.
  rest="$p"
  while [ -n "$rest" ]; do
    seg="${rest%%/*}"
    if [ "$seg" = "$rest" ]; then rest=''; else rest="${rest#*/}"; fi
    case "$seg" in
      ''|.) continue ;;
    esac
    out="${out:+$out/}$seg"
  done
  p="$lead$out"

  case "$p" in
    /*)
      case "$p" in
        "$PROJECT_ABS"/*) rel="${p#"$PROJECT_ABS"/}" ;;
        "$PROJECT_ABS")   rel="" ;;
        "$PROJECT_LOGICAL_ABS"/*) rel="${p#"$PROJECT_LOGICAL_ABS"/}" ;;
        "$PROJECT_LOGICAL_ABS")   rel="" ;;
        *) return 1 ;;  # absolute path outside project → defer
      esac
      ;;
    *)
      rel="$p"  # already relative
      ;;
  esac
  printf '%s' "$rel"
  return 0
}

# has_traversal <rel> → returns 0 if the relative path contains a ".." segment.
# A ".." could escape scope/sandbox even when the path textually matches; an
# auto-APPROVE decision must never depend on caller pre-normalization.
has_traversal() {
  case "$1" in
    ..|../*|*/..|*/../*) return 0 ;;
  esac
  return 1
}

# path_has_symlink <rel> — success when any existing path component is a
# symlink. Textual scope checks cannot prove containment through symlinks, so
# callers defer even when the final path does not exist yet.
path_has_symlink() {
  local rel="$1" current="$PROJECT_ABS" rest="$1" seg
  while [ -n "$rest" ]; do
    seg="${rest%%/*}"
    if [ "$seg" = "$rest" ]; then rest=''; else rest="${rest#*/}"; fi
    [ -z "$seg" ] && continue
    current="$current/$seg"
    [ -L "$current" ] && return 0
  done
  return 1
}

# emit_allow → print the minimal allow decision. The PermissionRequest decision
# object's documented shape is decision.behavior ("allow"|"deny"); there is NO
# `permissionRule` field (silently ignored). To persist a rule the documented
# field is `updatedPermissions`; v1 leaves it unset and re-evaluates each call.
emit_allow() {
  jq -n \
    '{hookSpecificOutput: {hookEventName: "PermissionRequest", decision: {behavior: "allow"}}}' \
    2>/dev/null || true
}

# rel_under_dir <rel> <dir> → returns 0 if <rel> is <dir> itself or nested
# beneath it. <dir> is a plain prefix (the role's workspace), not a glob.
rel_under_dir() {
  local rel="$1" dir="$2"
  case "$rel" in
    "$dir") return 0 ;;
    "$dir"/*) return 0 ;;
  esac
  return 1
}

# path_in_scope <rel> <glob> — file_scope glob matcher (Edit/Write surface).
# Glob semantics:
#   "<prefix>/**"        → any path whose first segments are <prefix>
#   "**"                 → match anything
#   other patterns       → segment-for-segment bash [[ ]] matching: "*" never
#                          crosses "/" (e.g. "*.md" matches "notes.md" but NOT
#                          "src/notes.md"; "data/*" matches "data/x" but NOT
#                          "data/sub/x"). Unmatched paths defer — fail closed.
path_in_scope() {
  local rel="$1"
  local glob="$2"

  # Strip trailing "/**" → recursive directory match
  case "$glob" in
    */\*\*)
      local prefix="${glob%/\*\*}"
      if [ "$rel" = "$prefix" ]; then return 0; fi
      case "$rel" in
        "$prefix"/*) return 0 ;;
      esac
      return 1
      ;;
    \*\*)
      # Bare "**" → match anything
      return 0
      ;;
  esac

  # bash [[ == ]] lets "*" cross "/" (no FNM_PATHNAME), so before falling
  # through, require glob and rel to have the SAME number of "/" — each "*"
  # then matches within a single segment. Catches both the no-"/" case
  # ("*.md" vs "src/notes.md") and the mid-path case ("data/*" vs
  # "data/sub/secret"), which would otherwise silently over-approve.
  local g_slashes="${glob//[!\/]/}" r_slashes="${rel//[!\/]/}"
  if [ "${#g_slashes}" -ne "${#r_slashes}" ]; then
    return 1
  fi

  # Fall back to bash pattern matching for everything else
  # shellcheck disable=SC2053
  [[ "$rel" == $glob ]] && return 0
  return 1
}

# has_engagement_record <agent> → returns 0 if this role has published its
# engagement record (hard rule #11). This is the plan gate: autonomy is
# purchased with intent. Until the record exists a role's in-scope Edit/Write
# and in-sandbox Bash DEFER — they are never denied, so a role that declines to
# plan simply falls back to v0.4.x's out-of-scope behavior (the human is asked).
#
# Deliberately a bare file-existence check, not a schema validation: the gate's
# job is "did you declare before acting", and squad-verify is what judges the
# declaration's quality. A hook that parsed the record could fail closed on a
# malformed one, which would be deny-shaped — this plugin never denies.
has_engagement_record() {
  local agent="$1"
  safe_agent_name "$agent" || return 1
  [ -f "$PROJECT_ABS/.squad/role-plan-$agent.md" ]
}

# rel_under_squad <rel> → returns 0 if <rel> is the .squad/ dir or nested in it.
# Anything matching this takes the reservation path and never sees file_scope.
rel_under_squad() {
  case "$1" in
    .squad|.squad/*) return 0 ;;
  esac
  return 1
}

# rel_is_agent_control <rel> → returns 0 if <rel> configures an agent harness,
# git, or CI. A file scope is a claim on work product; these files decide what
# the NEXT tool call may do (grant permissions, rewrite another role's prompt,
# run code on the next commit or push), so no scope glob and no workspace
# prefix ever reaches them. The caller defers and the human decides.
#
# The list is exact, not a category: a path defers when any of its segments is
# one of the names below. Build files that can also run code (package.json,
# Makefile) are ordinary work product and stay under file_scope.
#
# Matched in lower case: on a case-insensitive disk (the macOS default)
# ".Claude/settings.json" IS ".claude/settings.json". LC_ALL=C is set above,
# so the fold is exactly A-Z.
#
# Matched at any depth: harnesses read their files from nested packages, and
# a monorepo package or a submodule has its own hooks and workflows.
#
# One exception. spawn.sh puts role worktrees under .claude/worktrees/<role>/.
# A worktree is a second copy of the project, so the path is judged by what it
# names inside the worktree. One level only: a worktree nested in a worktree
# is not something spawn.sh creates.
rel_is_agent_control() {
  local rel seg
  rel=$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')
  case "$rel" in
    .claude/worktrees/?*/?*)
      rel="${rel#.claude/worktrees/}"
      rel="${rel#*/}"
      ;;
  esac

  while [ -n "$rel" ]; do
    seg="${rel%%/*}"
    if [ "$seg" = "$rel" ]; then rel=''; else rel="${rel#*/}"; fi
    case "$seg" in
      # git, and what runs on commit or push
      .git|.gitmodules|.githooks|.husky) return 0 ;;
      .pre-commit-config.yaml|lefthook.yml|.lefthook.yml) return 0 ;;
      # CI
      .github|.gitlab-ci.yml|.circleci) return 0 ;;
      # agent harnesses and editors that run tasks or load rules
      .claude|.codex|.agents|.gemini|.cursor|.vscode|.hermes|.openclaw) return 0 ;;
      .claude-plugin|.codex-plugin|.mcp.json) return 0 ;;
      # instruction files
      claude.md|claude.local.md|agents.md|agents.override.md|gemini.md) return 0 ;;
      .hermes.md|.cursorrules) return 0 ;;
    esac
  done
  return 1
}

# rel_may_alias_protected <rel> → returns 0 if <rel> could open a reserved or
# control file under a spelling the textual checks cannot recognize.
#
# Every protection in this hook is a textual match, and a filesystem may treat
# two different texts as one file. Three cases are closed here:
#
#   1. Any casing of ".squad" other than the exact one. Only the exact
#      spelling takes the structural reservation; ".Squad/verification.md"
#      would otherwise fall through to file_scope and be auto-approved.
#   2. The two aliasing mechanisms that are known. A case-insensitive disk
#      folds U+017F to "s" and U+212A to "k", and some filesystems ignore
#      zero-width characters wherever they sit, before the leading dot
#      included. So the path is folded, stripped of every remaining non-ASCII
#      byte, and asked the same questions again: ".ſquad", "AGENTſ.md" and
#      "<U+200D>.git" all come out as the names they open.
#   3. Any other non-ASCII byte in a dot-segment. Folding rules differ per
#      filesystem and are not all modelled; a dot-directory with a non-ASCII
#      name is rare enough in work product that it simply defers.
#
# Non-ASCII names elsewhere ("src/café.ts", "docs/סיכום.md") are ordinary work
# product and reach file_scope as usual.
rel_may_alias_protected() {
  local rest="$1" seg lower folded
  local long_s=$'\xc5\xbf' kelvin=$'\xe2\x84\xaa'

  lower=$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')
  case "$lower" in
    .squad|.squad/*)
      rel_under_squad "$1" || return 0
      ;;
  esac

  case "$1" in
    *[!\ -~]*) ;;
    *) return 1 ;;     # printable ASCII only: the textual checks are complete
  esac

  folded="${1//$long_s/s}"
  folded="${folded//$kelvin/k}"
  folded="${folded//[! -~]/}"
  if rel_is_agent_control "$folded"; then
    return 0
  fi
  lower=$(printf '%s' "$folded" | tr '[:upper:]' '[:lower:]')
  case "$lower" in
    .squad|.squad/*) return 0 ;;
  esac

  while [ -n "$rest" ]; do
    seg="${rest%%/*}"
    if [ "$seg" = "$rest" ]; then rest=''; else rest="${rest#*/}"; fi
    case "$seg" in
      .*[!\ -~]*) return 0 ;;
    esac
  done
  return 1
}

# rel_never_scope_approved <rel> → the one question both auto-approve surfaces
# ask before any scope or workspace test.
rel_never_scope_approved() {
  rel_is_agent_control "$1" || rel_may_alias_protected "$1"
}

# safe_agent_name <agent_type> → returns 0 if the name is safe to build a path
# from: lowercase kebab, no dots, no slashes, no leading hyphen. A name failing
# this is never used in a derived path (it could otherwise smuggle "../" or a
# glob metacharacter into the grant) — the role simply gets no .squad/ grant.
safe_agent_name() {
  case "$1" in
    ''|-*) return 1 ;;
    *[!a-z0-9-]*) return 1 ;;
  esac
  return 0
}

# squad_grant <rel> <agent> <workspace> → returns 0 if this role may write this
# .squad/ path. Order is load-bearing: the role's own outbox is granted BEFORE
# the reserved-artifact check, because the outbox lives inside that namespace.
#
#   1. own outbox  .squad/role-comm-<agent>--*      → allow
#   2. reserved squad artifact                      → defer (never grantable)
#   3. inside the role's own declared workspace     → allow (hard rule #8)
#   4. anything else under .squad/                  → defer
#
# Step 2 exists so a roster that declares a wide environment.workspace (say
# ".squad/") cannot swallow another role's contract paths through step 3.
squad_grant() {
  local rel="$1" agent="$2" ws="$3"

  if safe_agent_name "$agent"; then
    case "$rel" in
      # The engagement record (hard rule #11). ALWAYS granted, unconditionally
      # — it is the bootstrap: a role cannot publish its plan if publishing the
      # plan required a plan. This is also what lets a pre-v1.0 roster upgrade
      # with no migration, since the grant is derived, not registered.
      ".squad/role-plan-$agent.md") return 0 ;;
      # The role's own hand-off outbox — granted only once it has declared
      # intent. Publishing a hand-off is acting; #11 applies.
      ".squad/role-comm-$agent--"*)
        has_engagement_record "$agent" && return 0
        return 1
        ;;
      # The role's own belief-ledger file (hard rule #13), same gate as the
      # outbox: asserting a belief is acting.
      #
      # RESERVED OWNER NAMES. `user` and `research` are ledger owners that are
      # NOT roles — claims-user.md holds the human's own beliefs and the
      # rulings that settle disputes, and claims-research.md holds gated
      # findings. Without this guard a role merely NAMED `user` would be
      # granted the human's file by the ordinary derivation and could forge
      # the adjudication that settles a contested belief. Nothing else stops
      # it: role names come from the roster, which a human hand-edits.
      ".squad/world/claims-$agent.md")
        case "$agent" in
          user|research) return 1 ;;
        esac
        has_engagement_record "$agent" && return 0
        return 1
        ;;
    esac
  fi

  # Reserved: squad-wide state and any role's per-role artifacts. Structurally
  # owned by the skills that write them; never reachable via a workspace grant.
  case "$rel" in
    .squad/goal.md|.squad/roster.json|.squad/roster.md|.squad/verification.md) return 1 ;;
    .squad/partner.md) return 1 ;;
    .squad/role-goal-*|.squad/role-comm-*|.squad/role-plan-*) return 1 ;;
    .squad/world/*) return 1 ;;
    .squad/squads/*) return 1 ;;
  esac

  # The role's own sandbox. Empty workspace, or one that is .squad/ itself,
  # grants nothing — a sandbox must be strictly nested to be containable.
  if [ -n "$ws" ] && [ "$ws" != ".squad" ] && rel_under_dir "$rel" "$ws"; then
    return 0
  fi

  return 1
}

# --- Branch on tool ----------------------------------------------------------

case "$TOOL_NAME" in
  Edit|Write)
    # ----- Surface 1: in-scope Edit/Write ------------------------------------
    if [ -z "$FILE_PATH" ]; then
      exit 0
    fi

    REL_PATH=$(normalize_rel "$FILE_PATH") || exit 0
    if has_traversal "$REL_PATH"; then
      exit 0  # never auto-approve traversal — defer to user
    fi
    if path_has_symlink "$REL_PATH"; then
      exit 0  # a textual in-scope path can escape through a symlink
    fi
    if rel_never_scope_approved "$REL_PATH"; then
      exit 0  # harness, git and CI configuration is never scope-approved
    fi

    # ----- The .squad/ structural reservation --------------------------------
    # Squad state never consults file_scope. See the header for why.
    if rel_under_squad "$REL_PATH"; then
      WS=$(printf '%s' "$ROLE_JSON" \
        | jq -r '.environment.workspace // empty' 2>/dev/null)
      WS="${WS%/}"
      if squad_grant "$REL_PATH" "$ROLE_NAME" "$WS"; then
        emit_allow
      fi
      exit 0  # granted or not, .squad/ never falls through to file_scope
    fi

    # ----- The plan gate (hard rule #11) -------------------------------------
    # Outside .squad/, scope auto-approval is conditioned on the role having
    # declared its intent first. Defer — never deny — until it has.
    if ! has_engagement_record "$ROLE_NAME"; then
      exit 0
    fi

    if [ "$ROSTER_KIND" = 'v2' ]; then
      SCOPES=$(printf '%s' "$ROLE_JSON" \
        | jq -r '.file_ownership.include[]' 2>/dev/null)
      EXCLUDES=$(printf '%s' "$ROLE_JSON" \
        | jq -r '.file_ownership.exclude[]' 2>/dev/null)
    else
      SCOPES=$(printf '%s' "$ROLE_JSON" | jq -r '.file_scope[]' 2>/dev/null)
      EXCLUDES=''
    fi
    if [ -z "$SCOPES" ]; then
      exit 0  # no file_scope → defer
    fi
    while IFS= read -r GLOB; do
      [ -z "$GLOB" ] && continue
      if path_in_scope "$REL_PATH" "$GLOB"; then
        exit 0  # an explicit exclusion always wins; defer to the user
      fi
    done <<< "$EXCLUDES"

    MATCHED=0
    while IFS= read -r GLOB; do
      [ -z "$GLOB" ] && continue
      if path_in_scope "$REL_PATH" "$GLOB"; then
        MATCHED=1
        break
      fi
    done <<< "$SCOPES"

    if [ "$MATCHED" -eq 1 ]; then
      emit_allow
    fi
    exit 0
    ;;

  Bash)
    # ----- Surface 2: in-sandbox scaffolding ---------------------------------
    if [ -z "$COMMAND" ]; then
      exit 0
    fi

    # The plan gate applies to the sandbox surface too (hard rule #11) — a role
    # scaffolding its workspace is still acting, and intent is bought first.
    if ! has_engagement_record "$ROLE_NAME"; then
      exit 0
    fi

    # The role's sandbox root. No declared workspace → no sandbox → defer.
    WS=$(printf '%s' "$ROLE_JSON" \
      | jq -r '.environment.workspace // empty' 2>/dev/null)
    if [ -z "$WS" ]; then
      exit 0
    fi
    WS="${WS%/}"

    # Reject any shell metacharacter: substitution, chaining, redirection,
    # subshell, brace expansion, glob expansion, escapes, newline. We can only
    # reason about a plain "verb operand operand …" line; anything else defers
    # (fail closed). Globs are especially unsafe here: a textual `*` can pass
    # the workspace-prefix check, then expand at execution time to a symlink
    # whose target is outside the workspace.
    case "$COMMAND" in
      *';'*|*'&'*|*'|'*|*'<'*|*'>'*|*'`'*|*'$'*|*\\*|*'('*|*')'*|*'{'*|*'}'*|*'*'*|*'?'*|*'['*|*']'*) exit 0 ;;
    esac
    case "$COMMAND" in
      *"
"*) exit 0 ;;  # embedded newline
    esac

    # Tokenize on whitespace. First token is the verb.
    read -ra TOKENS <<< "$COMMAND"
    VERB="${TOKENS[0]:-}"
    case "$VERB" in
      mkdir|touch|cp|ln) ;;
      *) exit 0 ;;  # only non-destructive scaffolding verbs are auto-approved
    esac

    # Every non-flag operand must resolve inside the workspace. Zero operands
    # (e.g. a bare verb) → nothing to approve → defer.
    OPERANDS=0
    for tok in "${TOKENS[@]:1}"; do
      case "$tok" in
        -*)
          # Permit only options whose semantics do not introduce another path.
          # Path-bearing and unknown options defer the whole command.
          case "$VERB:$tok" in
            mkdir:-p|cp:-R|cp:-r|ln:-s) continue ;;
            *) exit 0 ;;
          esac
          ;;
      esac
      OPERANDS=$((OPERANDS + 1))
      REL=$(normalize_rel "$tok") || exit 0   # outside project → defer
      if has_traversal "$REL"; then
        exit 0  # traversal → defer
      fi
      if path_has_symlink "$REL"; then
        exit 0  # a workspace path can escape through a symlink
      fi
      if rel_never_scope_approved "$REL"; then
        exit 0  # a workspace declared on a control directory grants nothing
      fi
      # An operand under .squad/ takes the SAME structural reservation the
      # Edit/Write surface takes — squad_grant decides, the workspace prefix
      # never does. Without this, a roster declaring
      # environment.workspace: ".squad" made every reserved path a sandbox
      # path on this surface: `cp forged.md .squad/verification.md` was
      # auto-approved, and with it a role could mint the human's ruling,
      # clear its own escalation, and unblock a `met` verdict (hard rules
      # #10, #14). The Edit/Write surface has guarded exactly this since
      # v0.4.1 (squad_grant's ws != ".squad" clause); this one did not.
      if rel_under_squad "$REL"; then
        squad_grant "$REL" "$ROLE_NAME" "$WS" || exit 0
        continue
      fi
      if ! rel_under_dir "$REL" "$WS"; then
        exit 0  # operand escapes the sandbox → defer
      fi
    done

    if [ "$OPERANDS" -ge 1 ]; then
      emit_allow
    fi
    exit 0
    ;;

  *)
    exit 0  # every other tool defers to the user
    ;;
esac
