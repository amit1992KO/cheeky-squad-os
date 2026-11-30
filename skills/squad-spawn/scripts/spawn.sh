#!/usr/bin/env bash
# spawn.sh — Multi-use mode dispatch helper for squad-os.
#
# Two subcommands:
#
#   spawn.sh [roster] [goal]     Pre-creates one git worktree per active role
#                                 under .claude/worktrees/<role-name>/ (branch
#                                 squad-<role-name>) so each Multi-use teammate
#                                 can be pointed at an isolated copy of the
#                                 repo. Launches no teammate, bakes no prompt.
#
#   spawn.sh collect [roster] [--from <role>=<worktree>]...
#                                 Collects each active role's engagement
#                                 record out of its worktree and into the
#                                 project root's .squad/. See "collect" below.
#
#   spawn.sh handoffs <role>     Prints every ready hand-off manifest addressed
#                                 to <role> (or to `any`), for an Orca start
#                                 command to append to that worker's spec. See
#                                 "handoffs" below.
#
# Invoked by the squad-spawn skill via Bash. NOT invoked directly by users.
#
# --- handoffs ------------------------------------------------------------------
#
# A consumer role's Orca worker starts in a fresh worktree, where the gitignored
# hand-off manifests from earlier stages do not exist. The dispatch plan's start
# command pipes the planned spec plus this output into `orca orchestration
# worker-start --spec-file -`, so the manifests ride the prompt-baking channel
# (hard rule #4) exactly as squad-spawn's sequential chains bake them.
#
# Reads .squad/role-comm-*--<role>.md and .squad/role-comm-*--any.md at the
# project root (CWD), after `collect --from` has brought them back, and prints
# each one whose frontmatter says `status: ready`, in full. Prints a plain
# "none found" line instead of silently omitting the section.
#
# Reads only regular files reached through no symbolic link: a manifest that is
# a link (even a dangling one) or another file type is never printed. It is
# reported on stderr as skipped and the command exits 1 after printing the rest,
# so the dispatch plan's start command, which runs this once as a check before
# piping it, does not start the worker. A `.squad` that is a link is refused
# outright.
#
# Inputs: $1 — the consumer role's identifier (lowercase letters, digits, "-").

frontmatter_status() {
  awk 'NR == 1 && $0 != "---" { exit } NR > 1 && $0 == "---" { exit }
       NR > 1 && /^status:/ { sub(/^status:[[:space:]]*/, ""); sub(/[[:space:]]+$/, ""); print; exit }' "$1"
}

cmd_handoffs() {
  local role="${1:-}"
  case "$role" in
    ""|*[!a-z0-9-]*|-*)
      err "handoffs needs a role identifier (lowercase letters, digits, -): '$role'"
      exit 1
      ;;
  esac

  if [ -L .squad ] || { [ -e .squad ] && [ ! -d .squad ]; }; then
    err "refused: .squad is not a directory (it is a symbolic link or another file); no hand-off was read"
    exit 1
  fi

  printf '\n# Incoming hand-off manifests (appended at dispatch)\n'
  local manifest found=0 refused=0
  for manifest in .squad/role-comm-*--"$role".md .squad/role-comm-*--any.md; do
    if [ -L "$manifest" ] || { [ -e "$manifest" ] && [ ! -f "$manifest" ]; }; then
      err "skipped $manifest: not a regular file (a symbolic link or another file type); remove it or replace it with the manifest itself"
      refused=1
      continue
    fi
    [ -f "$manifest" ] || continue
    [ "$(frontmatter_status "$manifest")" = "ready" ] || continue
    printf '\n## %s\n\n' "${manifest#.squad/}"
    cat "$manifest"
    found=1
  done
  if [ "$found" -eq 0 ]; then
    printf '\nNo ready hand-off manifest addressed to %s was found in .squad/ when this worker started.\n' "$role"
  fi
  if [ "$refused" -ne 0 ]; then
    exit 1
  fi
}

# --- spawn (default) ----------------------------------------------------------
#
# Inputs:
#   $1 — path to .squad/roster.json (default: .squad/roster.json relative to CWD)
#   $2 — path to .squad/goal.md (default: .squad/goal.md relative to CWD)
#
# Outputs (stdout, one JSON object per line — easy to parse by the skill):
#   {"role": "<name>", "worktree": "<absolute path>", "branch": "squad-<name>", "status": "created|exists"}
#   A "created" line also carries "branch_state":
#     "new"      — the branch did not exist; it starts at HEAD.
#     "advanced" — the branch existed with nothing unmerged; it was moved to HEAD.
#     "kept"     — the branch held commits HEAD lacks; attached as it stood.
#   {"summary": {"created": N, "existed": M, "errors": K}}
#
# Errors go to stderr. Exit 0 on full success, 1 on any per-role error.
#
# --- collect -------------------------------------------------------------
#
# The problem: a role running under `isolation: worktree` (hard rule #7)
# writes its engagement record (.squad/role-plan-<role>.md, hard rule #11)
# INSIDE the worktree. A git worktree's `.git` is a FILE — a pointer back to
# the main checkout's object store, not a directory — and the worktree itself
# lives entirely outside the main checkout. So the record ends up at
# .claude/worktrees/<role>/.squad/role-plan-<role>.md, and at the project
# root — where squad-verify and squad-spawn's synthesis step read — it is
# invisible. The same is true of a role's belief-ledger claims file
# (.squad/world/claims-<role>.md, hard rule #13) — it too is written inside
# the worktree and is invisible at the root until collected.
#
# `collect` closes that gap: for each ACTIVE role (per roster.json) with a
# worktree under .claude/worktrees/<role>/, it copies BOTH
# .squad/role-plan-<role>.md and .squad/world/claims-<role>.md from the
# worktree to the project root, newer-mtime wins, independently per artifact
# (a role can have collected one and not the other — e.g. it published its
# record but never asserted a belief this run).
#
# It copies NOTHING else under .squad/. permission-request.sh's .squad/
# structural reservation (v0.4.1) guarantees a role can only ever WRITE its
# own record, its own claims file, and its own outbox; `collect` is that same
# guarantee applied on the read/consolidate side — it names exactly the two
# files it moves, and never globs or directory-copies .squad/.
#
# Extension seam: if a later release gives a role a third contract artifact
# under .squad/, collecting it is one more collect_artifact() call below with
# that filename — do not widen this to a directory copy to get there.
#
# Inputs:
#   $1 — path to .squad/roster.json (default: .squad/roster.json relative to
#        CWD). CWD is assumed to be the project root, same as spawn's default.
#   --from <role>=<dir> (repeatable) — read <role>'s artifacts from <dir>, an
#        existing worktree anywhere on disk, instead of .claude/worktrees/<role>.
#        This is the Orca dispatch path (docs/orca.md): Orca names and places
#        each worker's worktree itself. <role> must be active in the roster.
#        A role named this way ALSO returns its own hand-off outbox,
#        .squad/role-comm-<role>--*.md: on that path the next stage starts in a
#        fresh worktree and reads its hand-offs from the root. Still the role's
#        own files only — the same three surfaces permission-request.sh grants a
#        role under .squad/ — never a directory copy.
#
# Only regular files are copied, and only through paths with no symbolic link
# in them. The worker controls its worktree, so a link there could otherwise
# copy any file it points at into the project (and `handoffs` would then print
# it into the next worker's prompt). Checked on both sides, every component:
# from the worktree root (the --from directory as given, or the project root
# for .claude/worktrees/<role>) down to the artifact, and .squad/ down to the
# destination at the project root, so a copy never writes through a link
# either. A refused artifact is reported on stderr as skipped, gets the status
# refused-not-regular-file, and counts as an error.
#
# Outputs (stdout, one JSON object per line — one PER ARTIFACT per role, so
# two lines per role with a worktree, plus one per outbox manifest for a
# --from role):
#   {"role": "<name>", "artifact": ".squad/role-plan-<name>.md", "status": "copied|skipped-no-worktree|skipped-not-newer|refused-not-regular-file|error"}
#   {"role": "<name>", "artifact": ".squad/world/claims-<name>.md", "status": "copied|skipped-no-worktree|skipped-not-newer|refused-not-regular-file|error"}
#   {"summary": {"collected": N, "skipped": M, "errors": K}}
#
# Errors go to stderr. Exit non-zero ONLY on a real per-role copy error or a
# refused artifact — never merely because nothing was collected. Exit 0
# otherwise.

set -euo pipefail

WORKTREE_BASE=".claude/worktrees"

err() { echo "spawn.sh: $*" >&2; }

# --- collect -------------------------------------------------------------

# has_link_component <base> <relative-path>
# Succeeds when a component of <relative-path>, walked one at a time from
# <base>, is a symbolic link (dangling or not). Stops at the first component
# that does not exist: nothing below it can be a link.
has_link_component() {
  local current="$1" rest="$2" part
  while [ -n "$rest" ]; do
    part="${rest%%/*}"
    if [ "$part" = "$rest" ]; then rest=""; else rest="${rest#*/}"; fi
    current="$current/$part"
    if [ -L "$current" ]; then return 0; fi
    if [ ! -e "$current" ]; then return 1; fi
  done
  return 1
}

# refuse_artifact <role> <filename> <path>
refuse_artifact() {
  err "skipped $3 for role '$1': not a regular file, or reached through a symbolic link"
  printf '{"role":"%s","artifact":".squad/%s","status":"refused-not-regular-file"}\n' "$1" "$2"
  COLLECT_ERRORS=$((COLLECT_ERRORS + 1))
}

# collect_artifact <role> <filename> <base> [<worktree-under-base>]
# Copies <base>/<worktree-under-base>/.squad/<filename> to .squad/<filename>
# at the project root if the worktree's copy is newer than the root's (or the
# root has none yet). <base> is where the link check starts: the project root
# (".") for .claude/worktrees/<role>, or the --from directory itself, with no
# <worktree-under-base>. Prints one JSON status line and updates the running
# COLLECTED/SKIPPED/COLLECT_ERRORS counters. <filename> may itself contain a
# "/" (e.g. "world/claims-<role>.md") — the destination's parent directory is
# created on demand so a nested contract artifact collects the same way a
# flat one does; this does NOT widen the copy to a directory (see header).
# Two artifacts are collected today, independently: the engagement record
# and the belief-ledger claims file — see the extension-seam note above.
collect_artifact() {
  local role="$1" filename="$2" base="$3" under="${4:-}"
  local wt_dir="$base${under:+/$under}"
  local walk="${under:+$under/}.squad/$filename"
  local src="$base/$walk"
  local dst=".squad/$filename"

  if has_link_component "$base" "$walk"; then
    refuse_artifact "$role" "$filename" "$src"
    return 0
  fi

  if [ ! -d "$wt_dir" ] || [ ! -e "$src" ]; then
    printf '{"role":"%s","artifact":".squad/%s","status":"skipped-no-worktree"}\n' "$role" "$filename"
    SKIPPED=$((SKIPPED + 1))
    return 0
  fi

  if [ ! -f "$src" ]; then
    refuse_artifact "$role" "$filename" "$src"
    return 0
  fi

  if has_link_component "." "$dst" || { [ -e "$dst" ] && [ ! -f "$dst" ]; }; then
    refuse_artifact "$role" "$filename" "$dst"
    return 0
  fi

  if [ -f "$dst" ] && ! [ "$src" -nt "$dst" ]; then
    printf '{"role":"%s","artifact":".squad/%s","status":"skipped-not-newer"}\n' "$role" "$filename"
    SKIPPED=$((SKIPPED + 1))
    return 0
  fi

  mkdir -p "$(dirname "$dst")"

  if cp -p "$src" "$dst" 2>/dev/null; then
    printf '{"role":"%s","artifact":".squad/%s","status":"copied"}\n' "$role" "$filename"
    COLLECTED=$((COLLECTED + 1))
  else
    err "failed to copy $src to $dst for role '$role'"
    printf '{"role":"%s","artifact":".squad/%s","status":"error"}\n' "$role" "$filename"
    COLLECT_ERRORS=$((COLLECT_ERRORS + 1))
  fi
}

cmd_collect() {
  local roster=".squad/roster.json"
  # Newline-separated "<role>=<dir>" pairs from --from; bash 3.2 has no
  # associative arrays.
  local sources=""
  if [ $# -gt 0 ] && [ "${1#--}" = "$1" ]; then
    roster="$1"
    shift
  fi
  while [ $# -gt 0 ]; do
    case "$1" in
      --from)
        if [ $# -lt 2 ]; then
          err "--from needs <role>=<worktree>"
          exit 1
        fi
        sources="$sources$2
"
        shift 2
        ;;
      *)
        err "unknown collect argument: $1"
        exit 1
        ;;
    esac
  done

  if [ ! -f "$roster" ]; then
    err "no roster at $roster — run /squad-os:squad-role"
    exit 1
  fi

  if ! command -v jq >/dev/null 2>&1; then
    err "jq is required but not installed. Install with: brew install jq (macOS) / apt-get install jq (Linux)"
    exit 1
  fi

  # Root for the collected records to land in. Created even when there is
  # nothing to collect, matching cmd_spawn's mkdir -p of its own base dir.
  if [ -L .squad ]; then
    err "refused: .squad is a symbolic link; collect never writes through one"
    exit 1
  fi
  mkdir -p .squad

  COLLECTED=0
  SKIPPED=0
  COLLECT_ERRORS=0

  local roles
  roles=$(jq -r '.roles[] | select(.active == true) | (.id // .name)' "$roster")

  # Validate every --from before copying anything.
  local pair from_role from_dir
  while IFS= read -r pair; do
    [ -z "$pair" ] && continue
    from_role="${pair%%=*}"
    from_dir="${pair#*=}"
    if [ "$from_role" = "$pair" ] || ! printf '%s\n' "$roles" | grep -Fxq -- "$from_role"; then
      err "--from names no active role in $roster: $from_role"
      exit 1
    fi
    if [ ! -d "$from_dir" ]; then
      err "--from worktree for '$from_role' is not a directory: $from_dir"
      exit 1
    fi
  done <<< "$sources"

  local base under named manifest
  if [ -n "$roles" ]; then
    while IFS= read -r role; do
      [ -z "$role" ] && continue
      base="."
      under="$WORKTREE_BASE/$role"
      named=0
      while IFS= read -r pair; do
        if [ -n "$pair" ] && [ "${pair%%=*}" = "$role" ]; then
          base="${pair#*=}"
          under=""
          named=1
        fi
      done <<< "$sources"
      collect_artifact "$role" "role-plan-$role.md" "$base" "$under"
      collect_artifact "$role" "world/claims-$role.md" "$base" "$under"
      if [ "$named" -eq 1 ]; then
        for manifest in "$base/.squad/role-comm-$role--"*.md; do
          # -L too: a dangling link is still reported, never silently passed over.
          [ -e "$manifest" ] || [ -L "$manifest" ] || continue
          collect_artifact "$role" "${manifest##*/}" "$base"
        done
      fi
    done <<< "$roles"
  fi

  printf '{"summary":{"collected":%d,"skipped":%d,"errors":%d}}\n' "$COLLECTED" "$SKIPPED" "$COLLECT_ERRORS"

  if [ "$COLLECT_ERRORS" -gt 0 ]; then
    exit 1
  fi
  exit 0
}

# --- spawn (default) ----------------------------------------------------------

cmd_spawn() {
  ROSTER="${1:-.squad/roster.json}"
  GOAL="${2:-.squad/goal.md}"

  # --- Preflight ---------------------------------------------------------------

  if [ ! -f "$GOAL" ]; then
    err "no squad goal at $GOAL — run /squad-os:squad-onboard"
    exit 1
  fi

  if [ ! -f "$ROSTER" ]; then
    err "no roster at $ROSTER — run /squad-os:squad-role"
    exit 1
  fi

  if ! command -v jq >/dev/null 2>&1; then
    err "jq is required but not installed. Install with: brew install jq (macOS) / apt-get install jq (Linux)"
    exit 1
  fi

  if ! command -v git >/dev/null 2>&1; then
    err "git is required but not installed"
    exit 1
  fi

  if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    err "not inside a git repository — worktrees require a git repo. run 'git init' first."
    exit 1
  fi

  # Agent Teams env check — the skill is responsible for the user-facing flow
  # (offer-to-enable, fall-back-to-subagents). spawn.sh just refuses cleanly
  # so the skill can handle the response.
  if [ "${CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS:-0}" != "1" ]; then
    err "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS is not set to 1 — Agent Teams disabled"
    err "the squad-spawn skill should have offered to enable this or fallen back to subagents"
    exit 1
  fi

  MODE=$(awk '/^mode:/ {print $2; exit}' "$GOAL")
  if [ "$MODE" != "multi-use" ]; then
    err "spawn.sh is for multi-use mode only — goal mode is '$MODE'"
    err "for one-time mode, use the Agent tool directly; for evergreen, see the squad-spawn skill body"
    exit 1
  fi

  # --- Worktree creation per active role ---------------------------------------

  mkdir -p "$WORKTREE_BASE"

  CREATED=0
  EXISTED=0
  ERRORS=0

  # Canonical v2 uses `id`; schema-less legacy rosters use `name`.
  ROLES=$(jq -r '.roles[] | select(.active == true) | (.id // .name)' "$ROSTER")

  if [ -z "$ROLES" ]; then
    err "no active roles in roster — nothing to spawn"
    exit 1
  fi

  while IFS= read -r ROLE; do
    [ -z "$ROLE" ] && continue
    WT_PATH="$WORKTREE_BASE/$ROLE"
    # Branch name: squad-<role>. A new branch starts from the current HEAD.
    BRANCH="squad-$ROLE"

    # Already-registered check. `git worktree list --porcelain` prints CANONICAL
    # (symlink-resolved) absolute paths, so compare against the resolved physical
    # path (pwd -P) with a full-line literal match — a substring grep on $(pwd)
    # breaks on symlinked roots (e.g. macOS /tmp -> /private/tmp).
    if [ -d "$WT_PATH" ]; then
      WT_REAL=$( (cd "$WT_PATH" 2>/dev/null && pwd -P) || true )
      if [ -n "$WT_REAL" ] && git worktree list --porcelain \
          | awk '/^worktree /{print $2}' | grep -Fxq "$WT_REAL"; then
        printf '{"role":"%s","worktree":"%s","branch":"%s","status":"exists"}\n' "$ROLE" "$WT_REAL" "$BRANCH"
        EXISTED=$((EXISTED + 1))
        continue
      fi
    fi

    # A role branch can outlive its worktree. If it holds commits HEAD does not
    # have, the worktree starts from the branch's own tip: starting from HEAD
    # would reset it and silently discard a teammate's work. A branch with
    # nothing unmerged starts from HEAD, because that loses nothing.
    # Always the full ref: a bare name would resolve a same-named tag first.
    BRANCH_STATE=new
    START=HEAD
    if git show-ref --verify --quiet "refs/heads/$BRANCH"; then
      if git merge-base --is-ancestor "refs/heads/$BRANCH" HEAD 2>/dev/null; then
        BRANCH_STATE=advanced
      else
        BRANCH_STATE=kept
        START="refs/heads/$BRANCH"
      fi
    fi

    if GIT_ERR=$(git worktree add -B "$BRANCH" "$WT_PATH" "$START" 2>&1 >/dev/null); then
      WT_ABS=$(cd "$WT_PATH" && pwd -P)
      printf '{"role":"%s","worktree":"%s","branch":"%s","status":"created","branch_state":"%s"}\n' \
        "$ROLE" "$WT_ABS" "$BRANCH" "$BRANCH_STATE"
      CREATED=$((CREATED + 1))
    elif WT_ABS=$(cd "$WT_PATH" 2>/dev/null && pwd -P) \
        && [ -n "$WT_ABS" ] \
        && git worktree list --porcelain | awk '/^worktree /{print $2}' | grep -Fxq "$WT_ABS"; then
      # add failed only because the path is already a registered worktree → idempotent
      printf '{"role":"%s","worktree":"%s","branch":"%s","status":"exists"}\n' "$ROLE" "$WT_ABS" "$BRANCH"
      EXISTED=$((EXISTED + 1))
    else
      err "failed to create worktree for role '$ROLE' at $WT_PATH: ${GIT_ERR:-unknown git error}"
      ERRORS=$((ERRORS + 1))
    fi
  done <<< "$ROLES"

  # --- Summary -----------------------------------------------------------------

  printf '{"summary":{"created":%d,"existed":%d,"errors":%d}}\n' "$CREATED" "$EXISTED" "$ERRORS"

  if [ "$ERRORS" -gt 0 ]; then
    exit 1
  fi
  exit 0
}

# --- Dispatch ------------------------------------------------------------------

SUBCOMMAND="${1:-}"
case "$SUBCOMMAND" in
  collect)
    shift
    cmd_collect "$@"
    ;;
  handoffs)
    shift
    cmd_handoffs "$@"
    ;;
  *)
    cmd_spawn "$@"
    ;;
esac
