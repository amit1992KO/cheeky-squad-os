"""Hermes Agent compiler for portable squad snapshots.

Hermes discovers skills in ``<project>/.hermes/skills/`` (once the project is
trusted) and in ``~/.hermes/skills/`` (the default profile). It has no per-role
agent file, so a squad installs as one role skill per role plus a lead skill that
dispatches each role as a ``delegate_task`` child. Nothing here is a Hermes package,
so the ``plugin`` destination is unsupported. Sources:
``docs/research/2026-11-hermes-openclaw-formats.md``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from squad_portability.adapters.base import active_roles, canonical_roster, mount_into
from squad_portability.adapters.role_prompts import (
    RuntimeDialect,
    dispatch_skill,
    role_skill,
)
from squad_portability.adapters.skill_files import (
    ACTIVATION_PATH,
    require_skill,
    skill_prefixes,
)
from squad_portability.contracts import Destination, Provider, Roster, SquadManifest
from squad_portability.errors import ContractError, ExportError
from squad_portability.layout import ArtifactLayout, OwnedRoot
from squad_portability.namespace import (
    provider_dispatch_skill_id,
    provider_namespace,
    provider_role_skill_id,
)

# Hermes reads a project's .agents/skills (where Codex writes "-role-" skills) in the
# same tier as .hermes/skills and refuses two different skills with one name, so
# Hermes skills carry their own kind markers.
SEAT_MARKER = "-seat-"
LEAD_SUFFIX = "-squad-lead"
_RUNTIME = RuntimeDialect(
    label="Hermes Agent",
    policy="the toolsets, command approvals and terminal backend of the Hermes session",
)
_MOUNTS = {"skills/": ".hermes/skills/"}


def hermes_seat_skill_id(manifest: SquadManifest, role_id: str) -> str:
    return provider_role_skill_id(manifest.squad.id, role_id, SEAT_MARKER)


def hermes_lead_skill_id(manifest: SquadManifest) -> str:
    return provider_dispatch_skill_id(manifest.squad.id, LEAD_SUFFIX)


def compile_hermes_skills(manifest: SquadManifest, roster: Roster | object) -> dict[str, bytes]:
    """Compile role skills, the lead skill and its activation notes, skills-relative."""

    if Provider.HERMES not in manifest.providers:
        raise ContractError("manifest.providers must select hermes for Hermes compilation")
    roles = active_roles(canonical_roster(manifest, roster))
    lead = hermes_lead_skill_id(manifest)
    output = {
        f"skills/{hermes_seat_skill_id(manifest, role.id)}/SKILL.md": role_skill(
            manifest, role, hermes_seat_skill_id(manifest, role.id), _RUNTIME
        )
        for role in roles
    }
    output[f"skills/{lead}/SKILL.md"] = dispatch_skill(
        manifest,
        roles,
        skill_id=lead,
        guidance=(
            "Hermes Agent has no per-role agent files. Run each role below as a "
            "`delegate_task` child. A child starts with a fresh conversation and sees only "
            "its `goal`, its `context` and the project's context files, so put the role's "
            "section below, verbatim, plus the vendored goals in the child's `context`.",
            "Run read-only roles together in one batch. Give every mutating role its own "
            "`delegate_task` call and run those sequentially, never concurrently with "
            "another mutating role.",
            "Children inherit this session's toolsets and the global `delegation.model`; "
            "per-role tools and models are not enforced.",
        ),
        runtime=_RUNTIME,
    )
    output[f"skills/{lead}/{ACTIVATION_PATH}"] = (
        "# Activate this squad in Hermes Agent\n\n" + _activation(manifest)
    ).encode("utf-8")
    return dict(sorted(output.items()))


def _activation(manifest: SquadManifest) -> str:
    lead = hermes_lead_skill_id(manifest)
    if manifest.destination is Destination.PROJECT:
        enable = (
            "Project skills load only from a trusted repository. From the repository "
            "root, trust it once (this records the root in `skills.trusted_project_dirs` "
            "in your Hermes `config.yaml`):\n\n"
            "```sh\nhermes skills trust\n```\n\n"
        )
    else:
        enable = (
            "These skills are in `~/.hermes/skills/`, the default profile. They load in "
            "every new session of that profile; there is nothing to enable.\n\n"
        )
    return (
        enable + "Then start a new session, check the skills are listed, and ask for the lead "
        "skill:\n\n"
        "```sh\nhermes skills list\n```\n\n"
        f"Use the `{lead}` skill to dispatch the squad.\n\n"
        "Hermes registers no Squad OS lifecycle hooks. Tool limits, models and file "
        "ownership per role are instructions only.\n"
    )


@dataclass(frozen=True)
class HermesAdapter:
    """Hermes Agent: namespaced role skills plus a lead skill, in a project or home."""

    @property
    def provider(self) -> Provider:
        return Provider.HERMES

    def supports(self, destination: Destination) -> bool:
        return destination in {Destination.PROJECT, Destination.USER}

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
        mount_into(rendered, self.provider, compile_hermes_skills(manifest, roster), _MOUNTS)
        return rendered

    def layout(self, destination: Destination, namespace: str) -> ArtifactLayout:
        if destination in {Destination.PROJECT, Destination.USER}:
            return ArtifactLayout(
                roots=(
                    OwnedRoot(
                        _MOUNTS["skills/"], skill_prefixes(namespace, SEAT_MARKER, LEAD_SUFFIX)
                    ),
                )
            )
        return ArtifactLayout()

    def validate(self, manifest: SquadManifest, files: Mapping[str, bytes]) -> None:
        namespace = provider_namespace(manifest.squad.id)
        root = _MOUNTS["skills/"]
        require_skill(files, root, hermes_lead_skill_id(manifest), "Hermes", activation=True)
        for path in sorted(files):
            if path.startswith(f"{root}{namespace}{SEAT_MARKER}") and path.endswith("/SKILL.md"):
                require_skill(files, root, path.removeprefix(root).split("/")[0], "Hermes")

    def activation_notes(self, manifest: SquadManifest) -> str:
        return "\n## Hermes Agent\n\n" + _activation(manifest)
