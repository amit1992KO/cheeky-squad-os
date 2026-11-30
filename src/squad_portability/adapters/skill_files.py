"""Layout and validation of agentskills-style ``SKILL.md`` directories.

Hermes Agent and OpenClaw both discover a skill as a directory holding ``SKILL.md``
with ``name`` and ``description`` in YAML frontmatter, and neither treats a skill's
``references/`` directory as another skill. An adapter keeps its human activation
notes there, inside its own namespaced lead skill.
"""

from __future__ import annotations

import json
from collections.abc import Mapping

from squad_portability.errors import ExportError

ACTIVATION_PATH = "references/ACTIVATION.md"


def skill_prefixes(namespace: str, marker: str, lead_suffix: str) -> tuple[str, ...]:
    """The directory-name prefixes a squad's role skills and lead skill occupy."""

    return (f"{namespace}{marker}", f"{namespace}{lead_suffix}/")


def require_skill(
    files: Mapping[str, bytes],
    root: str,
    skill_id: str,
    runtime: str,
    *,
    activation: bool = False,
) -> None:
    """Require ``<root><skill_id>/SKILL.md`` whose frontmatter names that directory."""

    path = f"{root}{skill_id}/SKILL.md"
    if path not in files:
        raise ExportError(f"{runtime} output is missing the skill {path}")
    frontmatter = _frontmatter(files[path].decode("utf-8"), path)
    if frontmatter.get("name") != skill_id:
        raise ExportError(f"{runtime} skill name does not match its directory: {path}")
    if not frontmatter.get("description"):
        raise ExportError(f"{runtime} skill is missing its description: {path}")
    if activation and f"{root}{skill_id}/{ACTIVATION_PATH}" not in files:
        raise ExportError(f"{runtime} output is missing its activation notes under {skill_id}")


def _frontmatter(text: str, path: str) -> dict[str, str]:
    lines = text.split("\n")
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise ExportError(f"skill has no frontmatter: {path}")
    fields: dict[str, str] = {}
    for line in lines[1 : lines.index("---", 1)]:
        key, separator, value = line.partition(": ")
        if not separator:
            raise ExportError(f"skill frontmatter line is not 'key: value': {path}")
        fields[key] = json.loads(value) if value.startswith('"') else value
    return fields
