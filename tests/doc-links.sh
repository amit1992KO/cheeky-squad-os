#!/usr/bin/env bash
# Check that every relative link in a tracked Markdown file points at a file
# or folder this repository tracks. GitHub does not redirect a moved file, so
# a link to an old path fails silently for the reader; this fails loudly for
# the author instead.
#
# A target is compared with the tracked paths exactly, not with the disk. The
# default macOS disk ignores case, so `docs/architecture.md` exists there and
# is a 404 on GitHub; an untracked file exists on one machine only.
#
# Covers Markdown links and images (with or without a title, with a
# <bracketed> target), reference definitions (`[name]: path`), and the href,
# src and srcset attributes of inline HTML. Skips fenced code blocks, inline
# code, absolute URLs, pure #anchors and template placeholders such as
# ${VAR}. An anchor is not verified, only the file it is on.
#
# Usage: doc-links.sh [file ...]   (defaults to every tracked *.md)
# Paths are relative to the repository root; run it from anywhere inside.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

python3 - "$@" <<'PY'
import os
import re
import subprocess
import sys


def git(*args: str) -> list[str]:
    done = subprocess.run(["git", *args], capture_output=True, text=True, check=True)
    return done.stdout.splitlines()


TARGET = r"<([^>\n]+)>|((?:[^()\s]|\([^()\s]*\))+)"
TITLE = r"(?:\s+(?:\"[^\"]*\"|'[^']*'))?"
PATTERNS = (
    re.compile(rf"\]\(\s*(?:{TARGET}){TITLE}\s*\)"),
    re.compile(rf"(?m)^ {{0,3}}\[[^\]\n]+\]:\s*(?:{TARGET})"),
    re.compile(r"\b(?:href|src)\s*=\s*(?:\"([^\"]+)\"|'([^']+)')"),
    re.compile(r"\bsrcset\s*=\s*(?:\"([^\"]+)\"|'([^']+)')"),
)
SKIP = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*:|#|$")

files = set(git("ls-files"))
folders = {path.rsplit("/", i)[0] for path in files for i in range(1, path.count("/") + 1)}
checked = sys.argv[1:] or [name for name in sorted(files) if name.endswith(".md")]
broken = []
for name in checked:
    with open(name, encoding="utf-8") as handle:
        text = handle.read()
    text = re.sub(r"(?ms)^ {0,3}(```|~~~).*?^ {0,3}\1[^\n]*$", "", text)
    text = re.sub(r"`[^`\n]*`", "", text)
    for index, pattern in enumerate(PATTERNS):
        for match in pattern.finditer(text):
            found = next(group for group in match.groups() if group)
            # srcset is a comma-separated list of "path descriptor" pairs.
            targets = [part.split()[0] for part in found.split(",")] if index == 3 else [found]
            for target in targets:
                path = target.split("#")[0].split("?")[0]
                if SKIP.match(target) or "${" in target or not path:
                    continue
                resolved = os.path.normpath(os.path.join(os.path.dirname(name), path))
                if resolved not in files and resolved not in folders and resolved != ".":
                    broken.append((name, target))
if broken:
    for name, target in broken:
        print(f"::error file={name}::relative link to a path the repository does not track: {target}")
    sys.exit(f"doc links: {len(broken)} broken")
print(f"doc links: {len(checked)} files, all relative links resolve")
PY
