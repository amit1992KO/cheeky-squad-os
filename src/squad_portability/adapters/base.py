"""Helpers shared by every provider adapter."""

from __future__ import annotations

import json
from pathlib import PurePosixPath

from squad_portability.contracts import Role, Roster, SquadManifest
from squad_portability.errors import ContractError
from squad_portability.migration import load_roster


def canonical_roster(manifest: SquadManifest, roster: Roster | object) -> Roster:
    """Return ``roster`` as a canonical roster whose cadence matches the manifest."""

    canonical = roster if isinstance(roster, Roster) else load_roster(roster)
    if canonical.execution_mode is not manifest.execution_mode:
        raise ContractError("manifest and roster execution modes must match")
    return canonical


def active_roles(roster: Roster) -> tuple[Role, ...]:
    """Return the active roles in their stable, ID-sorted output order."""

    return tuple(sorted((role for role in roster.roles if role.active), key=lambda role: role.id))


def json_string(value: str) -> str:
    """Quote a scalar for YAML frontmatter or TOML; both accept a JSON string."""

    return json.dumps(value, ensure_ascii=False)


def runtime_path(path: str) -> str:
    """Return a vendored runtime path, rejecting anything that could leave the package."""

    candidate = PurePosixPath(path)
    if (
        not path
        or "\\" in path
        or candidate.is_absolute()
        or path != candidate.as_posix()
        or not candidate.parts
        or any(part in {"", ".", ".."} for part in candidate.parts)
    ):
        raise ContractError(
            f"runtime file path {path!r} must be a normalized relative path without traversal"
        )
    return path
