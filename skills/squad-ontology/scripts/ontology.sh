#!/usr/bin/env bash
# ontology.sh — the squad ontology's parser (hard rule #17).
#
# READ-ONLY. Parses the human-owned .squad/ontology.md and never writes any
# file. Run from the PROJECT ROOT. Errors go to stderr. Exit 0 in every case
# except a missing jq or awk (exit 1) and a usage error: a --cap that is
# missing, not a whole number, or outside 1..99999 (exit 2). The block
# format, the seven kinds and every reason code are documented in
# templates/ontology.md.
#
# USAGE
#   ontology.sh                    JSON lines, summary last:
#     {"term":"<key>","label":…,"kind":…,"definition":…,"avoid":[…],
#      "relates":[{"relation":…,"target":…}],"source":…,"status":"live|retired"}
#     {"invalid":"<key>","block":"term|question","reasons":[…]}
#     {"question":"<key>","asks":…,"needs":[…],"covered":true|false,"missing":[…]}
#     {"summary":true,"terms":N,"live":N,"retired":N,"invalid":N,
#      "questions":N,"covered":N,"uncovered":N}
#   ontology.sh --index [--cap N]  the literal text a spawn prompt pastes in:
#     ## Vocabulary
#     - <key> "<label>" (<kind>): <definition> [avoid: <w>, <w>]   key order,
#       each line cut to 300 characters, the last one "…"
#     +<N> more terms not shown                 only beyond --cap (default 40)
#   ontology.sh --check <file>...  every remaining argument is a file:
#     {"drift":"<avoided word>","use":"<term-key>","file":"<path>","line":N}
#     {"skipped":"<path>"}                      not a readable regular file
#     {"summary":true,"files":N,"drift":N,"skipped":N}
#   ontology.sh --skos             SKOS Turtle for the live valid terms.
#
# "covered" means every term a question needs is defined and live. That is
# coverage, not truth: it says the words exist, never that the answer does.
#
# ABSENCE CONTRACT: no .squad/ontology.md, or one with no "## Term:" or
# "## Question:" block, prints NOTHING in every mode, not even a summary.
# --index and --skos are also silent when no live valid term exists, so a
# prompt never gets an empty heading. The default mode keeps talking then:
# it is the human's inspection surface, and silence would hide why.
#
# LIMITS: a heading key or field value over 1000 bytes makes its block
# invalid (too_long); an --index line is cut to 300 characters.
#
# Other unknown arguments are ignored: this is a reporting tool, not a gate.

set -u  # no -e: a malformed block degrades to "invalid", it never aborts.

LC_ALL=C
export LC_ALL

err() { echo "ontology.sh: $*" >&2; }

for dep in jq awk; do
  if ! command -v "$dep" >/dev/null 2>&1; then
    err "$dep is required but not installed."
    exit 1
  fi
done

# A cap is 1 to 99999, written in decimal digits only (leading zeros allowed).
valid_cap() {
  case "$1" in
    ''|*[!0-9]*) return 1 ;;
  esac
  [ "${#1}" -le 9 ] && [ "$((10#$1))" -ge 1 ] && [ "$((10#$1))" -le 99999 ]
}

MODE="default"
CAP=40
while [ $# -gt 0 ]; do
  case "$1" in
    --index) MODE="index"; shift ;;
    --cap)
      if [ $# -lt 2 ] || ! valid_cap "$2"; then
        err "usage: --cap takes a whole number from 1 to 99999"
        exit 2
      fi
      CAP=$((10#$2))
      shift 2
      ;;
    --skos) MODE="skos"; shift ;;
    --check) MODE="check"; shift; break ;;
    *) shift ;;
  esac
done

ONTOLOGY=".squad/ontology.md"
[ -f "$ONTOLOGY" ] || exit 0

TMP=$(mktemp -d 2>/dev/null) || exit 0
trap 'rm -rf "$TMP"' EXIT

US=$'\037'  # field separator; list items inside a field are joined with \036

# Size limits. A heading key or a field value longer than FIELD_MAX bytes
# (after trimming) makes its block invalid with too_long; nothing of it
# reaches a prompt. Every --index line is cut to INDEX_WIDTH characters,
# the last one an ellipsis, so one term can never dominate a prompt.
FIELD_MAX=1000
INDEX_WIDTH=300

# --- Clean the input, once, for every mode -------------------------------------
#
# Everything below reads this copy, never the raw file. One CR at the end of
# a line is dropped (CRLF files parse as LF files). Then every other C0
# control character (U+0000-U+001F, tab and a lone CR included) and DEL
# becomes one space, so the line's own newline is the only control character
# any output can carry: a lone CR, which Markdown renders as a line break,
# can never start a new heading in a prompt. jq reads the file as raw text,
# which also replaces every invalid UTF-8 sequence with U+FFFD.
CLEAN="$TMP/clean"
jq -Rr 'rtrimstr("\r") | explode | map(if . < 32 or . == 127 then 32 else . end) | implode' \
  < "$ONTOLOGY" > "$CLEAN" 2>/dev/null || exit 0

# --- Parse: one record per "## Term:" / "## Question:" block -----------------
#
# A block ends at the next markdown heading of ANY level, so a field line
# under an unrelated heading can never complete a block from outside it
# (the same rule world.sh follows). Inside a heading key or a field value,
# every closed "<!-- ... -->" on that line is removed; a "<!--" with no
# "-->" after it on the same line stays as text. A repeated field inside one
# block: the last one wins.
#
# Hidden text is skipped whole, as a Markdown renderer hides it, so a human
# can disable a block by commenting it out and can show an example in a
# fence. An HTML comment block starts on a line whose first characters
# (after up to three spaces) are "<!--" and ends at the end of the first line
# that contains "-->", the opening line included. A fenced code block opens
# on a line of three or more backticks or tildes (after up to three spaces;
# a backtick fence's info string has no backtick) and closes on a line of
# the same character, at least as long, with nothing after it but spaces;
# an unclosed fence runs to the end of the file. No heading, field or
# block inside either is seen.
RECORDS="$TMP/records"
awk -v max="$FIELD_MAX" '
  # Every closed "<!-- ... -->" pair on the line is removed, left to right;
  # an unclosed "<!--" is ordinary text, as a Markdown renderer shows it.
  function uncomment(s,    out, a, b) {
    out = ""
    while ((a = index(s, "<!--")) > 0) {
      b = index(substr(s, a + 4), "-->")
      if (b == 0) break
      out = out substr(s, 1, a - 1)
      s = substr(s, a + b + 6)
    }
    return out s
  }
  function trim(s) {
    s = uncomment(s)
    sub(/^[[:space:]]+/, "", s); sub(/[[:space:]]+$/, "", s); return s
  }
  function fence_open(line,    s, c, n) {
    s = line; sub(/^ */, "", s)
    c = substr(s, 1, 1); n = 0
    while (substr(s, n + 1, 1) == c) n++
    if (n < 3) return 0
    if (c == "`" && index(substr(s, n + 1), "`") > 0) return 0
    fch = c; flen = n
    return 1
  }
  function fence_close(line,    s, n) {
    if (line !~ /^(   |  | )?(```|~~~)/) return 0
    s = line; sub(/^ */, "", s)
    n = 0
    while (substr(s, n + 1, 1) == fch) n++
    return n >= flen && substr(s, n + 1) ~ /^[ \t]*$/
  }
  # A value over the limit marks the block too long and is cut, so a huge
  # value never travels further than this parse.
  function bounded(v) {
    if (length(v) > max) { long = 1; v = substr(v, 1, max) }
    return v
  }
  function value(line, name) { sub("^" name ":", "", line); return bounded(trim(line)) }
  function emit() {
    if (type == "T") {
      printf "T\037%s\037%s\037%s\037%s\037%s\037%s\037%s\037%s\037%d\n", \
        key, f["Label"], f["Kind"], f["Definition"], f["Avoid"], \
        f["Relates"], f["Source"], f["Status"], long
    } else if (type == "Q") {
      printf "Q\037%s\037%s\037%s\037%d\n", key, f["Asks"], f["Needs"], long
    }
    type = ""
  }
  function start(t, line) {
    emit()
    type = t; key = line; long = 0
    sub(/^##[ \t]+(Term|Question):/, "", key)
    key = bounded(trim(key))
    split("Label Kind Definition Avoid Relates Source Status Asks Needs", names, " ")
    for (i in names) f[names[i]] = ""
  }
  incomment { if (index($0, "-->") > 0) incomment = 0; next }
  infence   { if (fence_close($0)) infence = 0; next }
  /^(   |  | )?<!--/ {
    s = $0; sub(/^ *<!--/, "", s)
    if (index(s, "-->") == 0) incomment = 1
    next
  }
  /^(   |  | )?(```|~~~)/ && fence_open($0) { infence = 1; next }
  /^##[ \t]+Term:/     { start("T", $0); next }
  /^##[ \t]+Question:/ { start("Q", $0); next }
  /^#+[ \t]/           { emit(); next }
  type == "T" && /^(Label|Kind|Definition|Avoid|Relates|Source|Status):/ {
    n = $0; sub(/:.*/, "", n); f[n] = value($0, n); next
  }
  type == "Q" && /^(Asks|Needs):/ {
    n = $0; sub(/:.*/, "", n); f[n] = value($0, n); next
  }
  END { emit() }
' "$CLEAN" > "$RECORDS" 2>/dev/null

# Absence contract: no parseable block anywhere → nothing, in every mode.
[ -s "$RECORDS" ] || exit 0

# --- Validate -------------------------------------------------------------------
#
# Output records:
#   V <key> <label> <kind> <definition> <avoid list> <relates list> <source> <status>
#   X <key> <block> <reasons csv>
#   Q <key> <asks> <needs list> <covered 0|1> <missing list>
# Lists are joined with \036; a relates item is "<relation> <target>".
VALIDATED="$TMP/validated"
awk -F"$US" '
  function trim(s) { sub(/^[[:space:]]+/, "", s); sub(/[[:space:]]+$/, "", s); return s }
  function list(raw, sep,    parts, n, i, out, item) {
    out = ""
    n = split(raw, parts, sep)
    for (i = 1; i <= n; i++) {
      item = trim(parts[i])
      if (item != "") out = (out == "" ? item : out "\036" item)
    }
    return out
  }
  function add(r) { reasons = (reasons == "" ? r : reasons "," r) }
  function check_key(k) {
    if (k == "") add("missing_key")
    else if (k !~ /^[a-z0-9]+(-[a-z0-9]+)*$/) add("bad_key")
  }
  BEGIN {
    split("actor artifact event metric state system thing", ks, " ")
    for (i in ks) KIND[ks[i]] = 1
  }
  # Pass 1: each block on its own. A block that fails here never reaches
  # pass 2, so one broken block cannot make a healthy one look broken.
  $1 == "T" {
    reasons = ""
    status = ($9 == "" ? "live" : $9)
    check_key($2)
    if ($3 == "") add("missing_label")
    if ($4 == "") add("missing_kind"); else if (!($4 in KIND)) add("bad_kind")
    if ($5 == "") add("missing_definition")
    if ($8 == "") add("missing_source")
    if (status != "live" && status != "retired") add("bad_status")
    if ($10 == "1") add("too_long")
    if (reasons != "") { printf "X\037%s\037term\037%s\n", $2, reasons; next }
    nt++
    tkey[nt] = $2; tlabel[nt] = $3; tkind[nt] = $4; tdef[nt] = $5
    tavoid[nt] = list($6, ","); trel[nt] = list($7, ";"); tsrc[nt] = $8
    tstatus[nt] = status
    next
  }
  $1 == "Q" {
    reasons = ""
    check_key($2)
    if ($3 == "") add("missing_asks")
    if (list($4, ",") == "") add("missing_needs")
    if ($5 == "1") add("too_long")
    if (reasons != "") { printf "X\037%s\037question\037%s\n", $2, reasons; next }
    nq++; qkey[nq] = $2; qasks[nq] = $3; qneeds[nq] = list($4, ","); nqk[$2]++
    next
  }
  # Pass 2: across blocks, over pass-1 survivors only. Retired terms are
  # kept for the record but are never checked here and never count as a
  # target, a key or a label: retiring a term takes it out of the language.
  END {
    for (i = 1; i <= nt; i++) {
      bad[i] = ""
      if (tstatus[i] == "live") nlive[tkey[i]]++
    }
    # Duplicate live keys: neither block wins, both go.
    for (i = 1; i <= nt; i++)
      if (tstatus[i] == "live" && nlive[tkey[i]] > 1) bad[i] = "duplicate_key"
    # The base vocabulary for the remaining checks (lower-cased).
    for (i = 1; i <= nt; i++) {
      if (tstatus[i] != "live" || bad[i] != "") continue
      word[tolower(tkey[i])] = 1; word[tolower(tlabel[i])] = 1
      na = split(tavoid[i], av, "\036")
      for (j = 1; j <= na; j++) {
        w = tolower(av[j])
        if (!((w SUBSEP i) in seen)) { seen[w, i] = 1; claims[w]++ }
      }
    }
    for (i = 1; i <= nt; i++) {
      if (tstatus[i] != "live" || bad[i] != "") continue
      r = ""
      nr = split(trel[i], rl, "\036")
      for (j = 1; j <= nr; j++)
        if (rl[j] !~ /^[a-z0-9]+(-[a-z0-9]+)*[ \t]+[a-z0-9]+(-[a-z0-9]+)*$/) {
          r = "bad_relates"; break
        }
      na = split(tavoid[i], av, "\036"); coll = 0; shared = 0
      for (j = 1; j <= na; j++) {
        w = tolower(av[j])
        if (w in word) coll = 1
        if (claims[w] > 1) shared = 1
      }
      if (coll) r = (r == "" ? "avoid_collision" : r ",avoid_collision")
      if (shared) r = (r == "" ? "avoid_shared" : r ",avoid_shared")
      bad[i] = r
    }
    # Relations last, to a fixed point: a relation must land on a term that
    # survives every check, so invalidating one term can invalidate the
    # terms that point at it. Only ever removes terms, so it terminates.
    do {
      changed = 0
      delete ok
      for (i = 1; i <= nt; i++)
        if (tstatus[i] == "live" && bad[i] == "") ok[tkey[i]] = 1
      for (i = 1; i <= nt; i++) {
        if (tstatus[i] != "live" || bad[i] != "") continue
        nr = split(trel[i], rl, "\036")
        for (j = 1; j <= nr; j++) {
          n2 = split(rl[j], parts, /[ \t]+/)
          if (!(parts[n2] in ok)) { bad[i] = "dangling_relation"; changed = 1; break }
        }
      }
    } while (changed)
    # Coverage: every needed key is a term that survived every check.
    # Coverage says the words exist, never that an answer is true.
    for (i = 1; i <= nq; i++) {
      if (nqk[qkey[i]] > 1) { printf "X\037%s\037question\037duplicate_key\n", qkey[i]; continue }
      miss = ""
      nn = split(qneeds[i], nd, "\036")
      for (j = 1; j <= nn; j++)
        if (!(nd[j] in ok)) miss = (miss == "" ? nd[j] : miss "\036" nd[j])
      printf "Q\037%s\037%s\037%s\037%d\037%s\n", qkey[i], qasks[i], qneeds[i], (miss == "" ? 1 : 0), miss
    }
    for (i = 1; i <= nt; i++) {
      if (bad[i] != "") {
        printf "X\037%s\037term\037%s\n", tkey[i], bad[i]
      } else {
        printf "V\037%s\037%s\037%s\037%s\037%s\037%s\037%s\037%s\n", \
          tkey[i], tlabel[i], tkind[i], tdef[i], tavoid[i], trel[i], tsrc[i], tstatus[i]
      }
    }
  }
' "$RECORDS" > "$VALIDATED"

# --- Mode: default JSON lines ------------------------------------------------------
#
# One jq reads every record from its input, so no value is ever an argument
# (no size can hit the argument limit), and the summary is counted from the
# same records as the lines above it, so the two always agree.
if [ "$MODE" = "default" ]; then
  jq -nRc '
    def items: if . == "" then [] else split("\u001e") end;
    [inputs | split("\u001f")] as $r
    | ([$r[] | select(.[0] == "V")]) as $v
    | ([$r[] | select(.[0] == "Q")]) as $q
    | ($v[] | {term:.[1], label:.[2], kind:.[3], definition:.[4], avoid:(.[5] | items),
               relates:(.[6] | items | map(split(" ") | map(select(. != ""))
                                         | {relation:.[0], target:.[-1]})),
               source:.[7], status:.[8]}),
      ($r[] | select(.[0] == "X") | {invalid:.[1], block:.[2], reasons:(.[3] | split(","))}),
      ($q[] | {question:.[1], asks:.[2], needs:(.[3] | items), covered:(.[4] == "1"),
               missing:(.[5] | items)}),
      ([$v[] | select(.[8] == "live")] | length) as $live
      | ([$q[] | select(.[4] == "1")] | length) as $covered
      | {summary:true, terms:($v | length), live:$live, retired:(($v | length) - $live),
         invalid:([$r[] | select(.[0] == "X")] | length), questions:($q | length),
         covered:$covered, uncovered:(($q | length) - $covered)}
  ' < "$VALIDATED"
  exit 0
fi

# Live, valid terms only, sorted by key (byte order under LC_ALL=C).
LIVE_TERMS="$TMP/live"
awk -F"$US" '$1=="V" && $9=="live"' "$VALIDATED" | sort -t"$US" -k2,2 > "$LIVE_TERMS"

# --- Mode: --index --------------------------------------------------------------
#
# The literal text a spawn prompt pastes in. Silent when no live valid term
# exists: a prompt has nothing to be told, so it gets no heading at all. The
# tail past --cap reports the omission without naming the file: a role is
# never sent to read .squad/ontology.md (squad-spawn).
if [ "$MODE" = "index" ]; then
  [ -s "$LIVE_TERMS" ] || exit 0
  jq -nRr --argjson cap "$CAP" --argjson width "$INDEX_WIDTH" '
    [inputs | split("\u001f")] as $t
    | "## Vocabulary",
      ($t[:$cap][]
       | "- \(.[1]) \"\(.[2])\" (\(.[3])): \(.[4])"
         + (if .[5] == "" then "" else " [avoid: \(.[5] | split("\u001e") | join(", "))]" end)
       | if length > $width then .[:$width - 1] + "\u2026" else . end),
      (if ($t | length) > $cap then "+\(($t | length) - $cap) more terms not shown" else empty end)
  ' < "$LIVE_TERMS"
  exit 0
fi

# --- Mode: --check <file>... ------------------------------------------------------
#
# Reports, never edits. One drift line per avoided word per line of a file,
# in the order the words first appear on that line; then a summary. One
# occurrence is one word: where avoided words overlap ("first purchase" and
# "purchase"), the leftmost wins, then the longest, and a word inside an
# occurrence already counted is not counted again. Matching
# is case-insensitive (ASCII letters only, under LC_ALL=C) on whole words or
# phrases: the characters on either side must not be a letter, digit or
# underscore, and runs of spaces or tabs count as one space. A phrase broken
# across two lines is not seen.
#
# Every argument is a path, whatever it looks like: a file is read through a
# shell redirect, never named to awk, so "x=y.md" is not a variable
# assignment and "-" is the file called "-", not stdin. A path that is not a
# readable regular file (missing, a directory, a FIFO) prints a
# {"skipped":"<path>"} line instead. Paths travel only as jq arguments, so a
# newline or an invalid byte in one stays inside its JSON string. The summary
# is counted from the lines actually printed, so it always agrees with them.
if [ "$MODE" = "check" ]; then
  AVOIDS="$TMP/avoids"   # word \037 term-key, live valid terms only
  awk -F"$US" '$6 != "" {
    n = split($6, a, "\036")
    for (i = 1; i <= n; i++) printf "%s\037%s\n", a[i], $2
  }' "$LIVE_TERMS" > "$AVOIDS"
  OUT="$TMP/check"
  : > "$OUT"
  FILES=0
  for f in "$@"; do
    if [ ! -f "$f" ] || [ ! -r "$f" ]; then
      jq -nc --arg skipped "$f" '{skipped:$skipped}' >> "$OUT"
      continue
    fi
    FILES=$((FILES + 1))
    [ -s "$AVOIDS" ] || continue
    # The avoid list is read from its own file by getline: BWK awk rejects
    # a newline inside a -v value, and the environment has a size limit.
    # SC2094: "$f" is only read here; the pipeline writes to "$OUT".
    # shellcheck disable=SC2094
    ONTOLOGY_AVOIDS="$AVOIDS" awk '
      BEGIN {
        n = 0
        while ((getline row < ENVIRON["ONTOLOGY_AVOIDS"]) > 0) {
          split(row, kv, "\037")
          n++; word[n] = kv[1]; use[n] = kv[2]
          w = tolower(kv[1]); gsub(/[ \t]+/, " ", w); needle[n] = w
        }
      }
      function wordch(c) { return c ~ /[a-z0-9_]/ }
      # The first whole-word occurrence of needle i at or after column from.
      function find(i, from,    rest, p, at, before, after) {
        rest = substr(l, from)
        while ((p = index(rest, needle[i])) > 0) {
          at = from + p - 1
          before = (at > 1) ? substr(l, at - 1, 1) : ""
          after = substr(l, at + length(needle[i]), 1)
          if (!wordch(before) && !wordch(after)) return at
          from = at + 1; rest = substr(l, from)
        }
        return 0
      }
      # Left to right: at each step the leftmost occurrence wins, the longest
      # avoided word when several start there, and it claims its span; an
      # occurrence that overlaps a claimed span is not an occurrence. A word
      # is reported at its first unclaimed occurrence on the line only.
      {
        l = tolower($0); gsub(/[ \t]+/, " ", l)
        left = 0
        for (i = 1; i <= n; i++) { nxt[i] = find(i, 1); done[i] = 0; if (nxt[i]) left++ }
        while (left > 0) {
          best = 0
          for (i = 1; i <= n; i++)
            if (nxt[i] && (!best || nxt[i] < nxt[best] ||
                (nxt[i] == nxt[best] && length(needle[i]) > length(needle[best])))) best = i
          if (!best) break
          if (!done[best]) {
            done[best] = 1
            printf "%s\037%s\037%d\n", word[best], use[best], NR
          }
          end = nxt[best] + length(needle[best])
          left = 0
          for (i = 1; i <= n; i++) {
            if (nxt[i] && nxt[i] < end) nxt[i] = find(i, end)
            if (nxt[i] && !done[i]) left++
          }
        }
      }
    ' < "$f" | jq -nRc --arg file "$f" '
      inputs | split("\u001f") | {drift:.[0], use:.[1], file:$file, line:(.[2] | tonumber)}' >> "$OUT"
  done
  cat "$OUT"
  # Count with awk, not grep -c: grep exits 1 on a zero count.
  awk -v files="$FILES" '
    index($0, "{\"drift\":") == 1 { d++ }
    index($0, "{\"skipped\":") == 1 { s++ }
    END { printf "{\"summary\":true,\"files\":%d,\"drift\":%d,\"skipped\":%d}\n", files, d, s }
  ' "$OUT"
  exit 0
fi

# --- Mode: --skos ---------------------------------------------------------------------
#
# SKOS Turtle for live valid terms, sorted by key, no dependency beyond awk.
# Keys are lowercase kebab-case (bad_key otherwise), which is always a legal
# Turtle local name, so term:<key> needs no escaping. Literals escape the
# backslash, the double quote, tab and carriage return; everything else,
# UTF-8 included, is written as is, which Turtle allows. What SKOS cannot
# carry is dropped, not invented: Kind, Source, retired terms, questions,
# and relation names (skos:related is one unnamed, symmetric link).
if [ "$MODE" = "skos" ]; then
  [ -s "$LIVE_TERMS" ] || exit 0
  awk -F"$US" '
    function lit(s,    out, i, c) {
      out = ""
      for (i = 1; i <= length(s); i++) {
        c = substr(s, i, 1)
        if (c == "\\") out = out "\\\\"
        else if (c == "\"") out = out "\\\""
        else if (c == "\t") out = out "\\t"
        else if (c == "\r") out = out "\\r"
        else out = out c
      }
      return "\"" out "\""
    }
    BEGIN {
      print "@prefix skos: <http://www.w3.org/2004/02/skos/core#> ."
      print "@prefix term: <urn:squad-os:term:> ."
    }
    {
      print ""
      print "term:" $2 " a skos:Concept ;"
      printf "    skos:prefLabel %s ;\n", lit($3)
      printf "    skos:definition %s", lit($5)
      if ($6 != "") {
        n = split($6, a, "\036"); line = ""
        for (i = 1; i <= n; i++) line = line (i > 1 ? " , " : "") lit(a[i])
        printf " ;\n    skos:hiddenLabel %s", line
      }
      if ($7 != "") {
        n = split($7, r, "\036"); line = ""; delete got
        for (i = 1; i <= n; i++) {
          k = split(r[i], parts, /[ \t]+/); t = parts[k]
          if (t in got) continue
          got[t] = 1
          line = line (line == "" ? "" : " , ") "term:" t
        }
        printf " ;\n    skos:related %s", line
      }
      print " ."
    }
  ' "$LIVE_TERMS"
  exit 0
fi

exit 0
