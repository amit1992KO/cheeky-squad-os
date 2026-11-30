"""Generated discovery descriptions say what a role does, then when to use it.

Claude Code delegates to a subagent and loads a skill by its ``description``; Codex
does the same for skills and custom agents. Each description is built only from
roster and manifest fields, front-loads what the role does, and stays within the
limits both platforms document.
"""

from __future__ import annotations

import json
import tomllib
from dataclasses import replace
from pathlib import Path

from squad_portability.adapters.claude import compile_claude_agents
from squad_portability.adapters.codex import (
    compile_codex_agents,
    compile_codex_plugin,
    compile_codex_skills,
)
from squad_portability.contracts import Roster, SquadManifest

ROOT = Path(__file__).parents[2]
PORTABLE = ROOT / "tests" / "fixtures" / "portable"
NAMESPACE = "acme-dportability-hdemo"

READER = (
    "Read source material and produce cited findings. "
    "Use when the Portability demo squad's work needs its evidence-reader role."
)
WRITER = (
    "Write the verified final report. "
    "Use when the Portability demo squad's work needs its report-writer role."
)
DISPATCH = (
    "Dispatch the 2 packaged roles of the Portability demo squad "
    "(evidence-reader, report-writer). Canonical dual-provider fixture. "
    "Use when a task calls for the Portability demo squad."
)


def _contracts() -> tuple[SquadManifest, Roster]:
    manifest = SquadManifest.from_dict(json.loads((PORTABLE / "manifest-v2.json").read_text()))
    roster = Roster.from_dict(json.loads((PORTABLE / "roster-v2.json").read_text()))
    return manifest, roster


def _frontmatter_description(content: bytes) -> str:
    frontmatter = content.decode("utf-8").split("---\n", 2)[1]
    line = next(item for item in frontmatter.splitlines() if item.startswith("description: "))
    return json.loads(line.removeprefix("description: "))


def _claude(manifest: SquadManifest, roster: Roster) -> dict[str, str]:
    return {
        path: _frontmatter_description(content)
        for path, content in compile_claude_agents(manifest, roster).items()
    }


def _codex_agents(manifest: SquadManifest, roster: Roster) -> dict[str, str]:
    return {
        path: tomllib.loads(content.decode("utf-8"))["description"]
        for path, content in compile_codex_agents(manifest, roster).items()
    }


def test_agent_and_role_skill_descriptions_say_what_then_when() -> None:
    manifest, roster = _contracts()

    assert _claude(manifest, roster) == {
        f"agents/{NAMESPACE}--evidence-reader.md": READER,
        f"agents/{NAMESPACE}--report-writer.md": WRITER,
    }
    assert _codex_agents(manifest, roster) == {
        f"agents/{NAMESPACE}--evidence-reader.toml": READER,
        f"agents/{NAMESPACE}--report-writer.toml": WRITER,
    }
    skills = {
        path: _frontmatter_description(content)
        for path, content in compile_codex_skills(manifest, roster).items()
    }
    assert skills == {
        f"skills/{NAMESPACE}-role-evidence-hreader/SKILL.md": READER,
        f"skills/{NAMESPACE}-role-report-hwriter/SKILL.md": WRITER,
    }


def test_dispatch_skill_description_names_the_squad_and_its_roles() -> None:
    manifest, roster = _contracts()

    plugin = compile_codex_plugin(manifest, roster, {"LICENSE": b"MIT\n"})

    dispatch = plugin[f"skills/{NAMESPACE}-squad-dispatch/SKILL.md"]
    assert _frontmatter_description(dispatch) == DISPATCH


def test_an_authored_when_to_use_description_is_kept_after_the_purpose() -> None:
    manifest, roster = _contracts()
    writer = replace(
        roster.roles[1], description="Use when the squad needs its final release report"
    )
    reader = replace(roster.roles[0], description="Collects the citations a report relies on")
    changed = replace(roster, roles=(reader, writer))

    claude = _claude(manifest, changed)

    assert claude[f"agents/{NAMESPACE}--report-writer.md"] == (
        "Write the verified final report. Use when the squad needs its final release report."
    )
    assert claude[f"agents/{NAMESPACE}--evidence-reader.md"] == (
        "Read source material and produce cited findings. "
        "Use when the Portability demo squad's work needs its evidence-reader role: "
        "Collects the citations a report relies on."
    )
    assert set(_codex_agents(manifest, changed).values()) == set(claude.values())


def test_long_descriptions_keep_the_purpose_first_within_documented_limits() -> None:
    manifest, roster = _contracts()
    purpose = "Audit " + "every cited source " * 120
    long_role = replace(roster.roles[0], purpose=purpose.strip(), description="x " * 600)
    long_roster = replace(roster, roles=(long_role,))

    for description in (
        *_claude(manifest, long_roster).values(),
        *_codex_agents(manifest, long_roster).values(),
    ):
        assert len(description) <= 1024
        assert description.startswith("Audit every cited source")
    plugin = compile_codex_plugin(manifest, long_roster, {"LICENSE": b"MIT\n"})
    for path, content in plugin.items():
        if path.endswith("SKILL.md"):
            assert len(_frontmatter_description(content)) <= 1024
