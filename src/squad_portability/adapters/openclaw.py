"""OpenClaw compiler for portable squad snapshots.

OpenClaw keeps agents, their workspaces and its shared skill library under its state
directory, ``~/.openclaw``; a project has no OpenClaw location, so only the ``user``
destination is supported. A squad installs as role skills and a lead skill in
``~/.openclaw/skills/`` (loaded for every agent with no configuration) and one
workspace per role, ``~/.openclaw/workspace-<role id>/AGENTS.md``, for role agents the
human may add to ``openclaw.json``. The export never edits that file: the activation
notes print the entries to paste. Sources:
``docs/research/2026-11-hermes-openclaw-formats.md``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass

from squad_portability.adapters.base import (
    active_roles,
    agent_prefix,
    canonical_roster,
    mount_into,
)
from squad_portability.adapters.role_prompts import (
    RuntimeDialect,
    dispatch_skill,
    is_mutating,
    role_prompt,
    role_skill,
)
from squad_portability.adapters.skill_files import (
    ACTIVATION_PATH,
    LEAD_SUFFIX,
    SEAT_MARKER,
    owned_skills,
    require_role_skills,
    require_skill,
)
from squad_portability.contracts import Destination, Provider, Role, Roster, SquadManifest
from squad_portability.errors import ContractError, ExportError
from squad_portability.layout import ArtifactLayout, OwnedRoot
from squad_portability.namespace import (
    provider_dispatch_skill_id,
    provider_namespace,
    provider_role_id,
    provider_role_skill_id,
)

# OpenClaw reads ~/.agents/skills (where a Codex user export writes "-role-" skills)
# above its own skill library, so its skills carry their own kind markers.
# The default per-file bootstrap limit; a longer AGENTS.md is truncated when injected.
BOOTSTRAP_MAX_CHARS = 20_000
# OpenClaw's documented read-only policy: deny every mutating tool and the shell.
READ_ONLY_DENY = ("exec", "process", "write", "edit", "apply_patch")
_RUNTIME = RuntimeDialect(
    label="OpenClaw", policy="the tool policy and sandbox of the OpenClaw agent running it"
)
_STATE = ".openclaw/"
_WORKSPACE = f"{_STATE}workspace-"
_MOUNTS = {"skills/": f"{_STATE}skills/", "agents/": _WORKSPACE}


def openclaw_seat_skill_id(manifest: SquadManifest, role_id: str) -> str:
    return provider_role_skill_id(manifest.squad.id, role_id, SEAT_MARKER)


def openclaw_lead_skill_id(manifest: SquadManifest) -> str:
    return provider_dispatch_skill_id(manifest.squad.id, LEAD_SUFFIX)


def compile_openclaw(manifest: SquadManifest, roster: Roster | object) -> dict[str, bytes]:
    """Compile skills (``skills/``) and role workspaces (``agents/<role id>/``)."""

    if Provider.OPENCLAW not in manifest.providers:
        raise ContractError("manifest.providers must select openclaw for OpenClaw compilation")
    roles = active_roles(canonical_roster(manifest, roster))
    lead = openclaw_lead_skill_id(manifest)
    output: dict[str, bytes] = {}
    for role in roles:
        seat = openclaw_seat_skill_id(manifest, role.id)
        output[f"skills/{seat}/SKILL.md"] = role_skill(manifest, role, seat, _RUNTIME)
        agent_id = provider_role_id(manifest.squad.id, role.id)
        output[f"agents/{agent_id}/AGENTS.md"] = role_prompt(manifest, role, _RUNTIME)
    output[f"skills/{lead}/SKILL.md"] = dispatch_skill(
        manifest,
        roles,
        skill_id=lead,
        guidance=(
            "Run each role below as a sub-agent with `sessions_spawn`. If the role agents "
            f"from `{ACTIVATION_PATH}` in this skill are configured, pass `agentId` set to "
            "the role ID in the section heading: that agent's workspace `AGENTS.md` holds "
            "the role instructions and its tool policy applies. Otherwise spawn without "
            "`agentId` and put the role's section below, verbatim, in the task.",
            "Run read-only roles in any dependency-safe order. Run every mutating role "
            "sequentially, never concurrently with another mutating role.",
        ),
        runtime=_RUNTIME,
    )
    output[f"skills/{lead}/{ACTIVATION_PATH}"] = (
        "# Activate this squad in OpenClaw\n\n" + _activation(manifest, roles)
    ).encode("utf-8")
    return dict(sorted(output.items()))


def _agent_entry(manifest: SquadManifest, role: Role) -> dict[str, object]:
    agent_id = provider_role_id(manifest.squad.id, role.id)
    entry: dict[str, object] = {
        "name": f"{manifest.squad.name}: {role.id}",
        "description": role.description,
        "workspace": f"~/{_WORKSPACE}{agent_id}",
        "skills": [openclaw_seat_skill_id(manifest, role.id)],
    }
    if not is_mutating(role):
        entry["tools"] = {"deny": list(READ_ONLY_DENY)}
    return entry


def _object_members(value: dict[str, object]) -> str:
    """The members of a JSON object, without its braces, ready to paste into another."""

    lines = json.dumps(value, indent=2, ensure_ascii=False).split("\n")[1:-1]
    return "\n".join(line.removeprefix("  ") for line in lines) + ","


def _activation(manifest: SquadManifest, roles: tuple[Role, ...]) -> str:
    lead = openclaw_lead_skill_id(manifest)
    entries = {
        provider_role_id(manifest.squad.id, role.id): _agent_entry(manifest, role) for role in roles
    }
    entries_text = _object_members(entries)
    allow = _object_members({"subagents": {"allowAgents": sorted(entries)}})
    return (
        "The skills in `~/.openclaw/skills/` load for every agent with no configuration. "
        "Check they are listed, then ask any agent to use the lead skill:\n\n"
        "```sh\nopenclaw skills list\n```\n\n"
        f"Use the `{lead}` skill to dispatch the squad. Without the optional step below, "
        "each role runs as a sub-agent of the same agent, under that agent's tools.\n\n"
        "Optional: give each role its own agent. The exporter never edits "
        "`~/.openclaw/openclaw.json`; to opt in, add these keys inside `agents.entries` "
        "yourself. Read-only roles get a `tools.deny` list. OpenClaw's tool policy "
        "removes those five tools from the role; it does not cover every tool that can "
        "change something:\n\n"
        f"```json5\n{entries_text}\n```\n\n"
        "In the entry of the agent that runs the lead skill, allow it to spawn them:\n\n"
        f"```json5\n{allow}\n```\n\n"
        'A roster of more than one entry also needs `"ownership": "explicit"` in '
        "`agents`. Check the result with `openclaw agents list`.\n\n"
        "OpenClaw registers no Squad OS lifecycle hooks. Models and file ownership per "
        "role are instructions only, and `exec` remains a shell for any role allowed it.\n"
    )


@dataclass(frozen=True)
class OpenClawAdapter:
    """OpenClaw: namespaced skills and role workspaces under the user's ``~/.openclaw``."""

    @property
    def provider(self) -> Provider:
        return Provider.OPENCLAW

    def supports(self, destination: Destination) -> bool:
        return destination is Destination.USER

    def compile(
        self,
        manifest: SquadManifest,
        roster: Roster,
        runtime_files: Mapping[str, bytes],
    ) -> Mapping[str, bytes]:
        if not self.supports(manifest.destination):
            raise ExportError(
                f"the {self.provider.value} adapter cannot compile "
                f"{manifest.destination.value} exports"
            )
        rendered: dict[str, bytes] = {}
        mount_into(rendered, self.provider, compile_openclaw(manifest, roster), _MOUNTS)
        return rendered

    def layout(self, destination: Destination, namespace: str) -> ArtifactLayout:
        if destination is not Destination.USER:
            return ArtifactLayout()
        return ArtifactLayout(
            roots=(
                *owned_skills(_MOUNTS["skills/"], namespace),
                # A namespace never contains "--", so no other squad's workspace matches.
                # Only AGENTS.md: OpenClaw seeds SOUL.md, USER.md, IDENTITY.md and memory
                # into the same directory, and those belong to the agent, not the export.
                OwnedRoot(_STATE, (f"workspace-{agent_prefix(namespace)}",), files=("AGENTS.md",)),
            )
        )

    def validate(self, manifest: SquadManifest, files: Mapping[str, bytes]) -> None:
        namespace = provider_namespace(manifest.squad.id)
        skills = _MOUNTS["skills/"]
        require_skill(files, skills, openclaw_lead_skill_id(manifest), "OpenClaw", activation=True)
        require_role_skills(files, skills, namespace, "OpenClaw")
        workspaces = 0
        for path in sorted(files):
            if path.startswith(f"{_WORKSPACE}{agent_prefix(namespace)}"):
                agent_id = path.removeprefix(_WORKSPACE).split("/")[0]
                text = files[path].decode("utf-8")
                if not path.endswith("/AGENTS.md") or not text.startswith(f"# {agent_id}\n"):
                    raise ExportError(f"OpenClaw role workspace file is not its AGENTS.md: {path}")
                if len(text) > BOOTSTRAP_MAX_CHARS:
                    raise ExportError(
                        f"OpenClaw would truncate {path}: it exceeds {BOOTSTRAP_MAX_CHARS} "
                        "characters"
                    )
                workspaces += 1
        if workspaces == 0:
            raise ExportError("OpenClaw output must include a namespaced role workspace")

    def activation_notes(self, manifest: SquadManifest) -> str:
        # The engine asks only plugin exports for these notes, and OpenClaw has no
        # plugin export; the full notes, which need the roster, ship in the lead skill.
        lead = openclaw_lead_skill_id(manifest)
        return (
            "\n## OpenClaw\n\nRead `~/.openclaw/skills/"
            f"{lead}/{ACTIVATION_PATH}`: it lists the optional `agents.entries` to add "
            "to `~/.openclaw/openclaw.json` yourself.\n"
        )
