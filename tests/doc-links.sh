#!/usr/bin/env bash
# Check that every relative link in a tracked Markdown file points at a file
# that exists. GitHub does not redirect a moved file, so a link to an old path
# fails silently for the reader; this fails loudly for the author instead.
#
# Covers Markdown links and images, and <img src> / <source srcset> in HTML.
# Skips fenced code blocks, absolute URLs, pure #anchors and template
# placeholders (${VAR}, <name>). Anchors are not verified, only the file.
#
# Usage: doc-links.sh   (run from the repository root)
set -euo pipefail

python3 - <<'PY'
import re
import subprocess
import sys
from pathlib import Path

LINK = re.compile(
    r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)"
    r"|<img[^>]+src=\"([^\"]+)\""
    r"|srcset=\"([^\"]+)\""
)
tracked = subprocess.run(
    ["git", "ls-files", "*.md"], capture_output=True, text=True, check=True
).stdout.splitlines()
broken = []
for name in tracked:
    path = Path(name)
    if not path.is_file():
        continue
    text = re.sub(r"```.*?```", "", path.read_text(encoding="utf-8"), flags=re.S)
    for match in LINK.finditer(text):
        target = next(group for group in match.groups() if group)
        if re.match(r"[a-z][a-z0-9+.-]*:|#", target) or "${" in target or "<" in target:
            continue
        if not (path.parent / target.split("#")[0]).exists():
            broken.append(f"{name}: {target}")
if broken:
    print("\n".join(broken))
    sys.exit(f"doc links: {len(broken)} broken")
print(f"doc links: {len(tracked)} files, all relative links resolve")
PY
