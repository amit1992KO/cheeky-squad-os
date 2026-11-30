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
from squad_portability.layout import OwnedRoot

ACTIVATION_PATH = "references/ACTIVATION.md"
SEAT_MARKER = "-seat-"
"""Marks a role skill. Not Codex's ``-role-``: Hermes reads ``.agents/skills`` too."""
LEAD_SUFFIX = "-squad-lead"
"""Names the skill that dispatches the squad and carries the activation notes."""


def owned_skills(root: str, namespace: str) -> tuple[OwnedRoot, ...]:
    """The files a squad's role skills and lead skill occupy under a skills ``root``.

    Only the generated files are owned, never the directories: the runtime, a human
    or an agent may add files beside a skill, and those are not the export's.
    """

    return (
        OwnedRoot(root, (f"{namespace}{SEAT_MARKER}",), files=("SKILL.md",)),
        OwnedRoot(root, (f"{namespace}{LEAD_SUFFIX}/",), files=("SKILL.md", ACTIVATION_PATH)),
    )


def require_role_skills(
    files: Mapping[str, bytes], root: str, namespace: str, runtime: str
) -> None:
    """Require every generated role skill under ``root`` to be well formed."""

    for path in sorted(files):
        if path.startswith(f"{root}{namespace}{SEAT_MARKER}") and path.endswith("/SKILL.md"):
            require_skill(files, root, path.removeprefix(root).split("/")[0], runtime)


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
