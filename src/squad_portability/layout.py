"""Engine-owned snapshot locations and artifacts that provider adapters reference."""

from __future__ import annotations

from squad_portability.contracts import Destination, Roster, SquadManifest
from squad_portability.json_io import pretty_json
from squad_portability.namespace import provider_role_id


def snapshot_prefix(destination: Destination, namespace: str) -> str:
    """Return the target-relative directory holding the vendored squad snapshot."""

    if destination is Destination.PROJECT:
        return f".squad/exports/{namespace}"
    if destination is Destination.USER:
        return f".squad/squads/{namespace}"
    return ".squad"


def provider_role_map(manifest: SquadManifest, roster: Roster) -> bytes:
    """Map provider discovery IDs back to canonical active role IDs."""

    roles = {
        provider_role_id(manifest.squad.id, role.id): role.id
        for role in sorted((item for item in roster.roles if item.active), key=lambda item: item.id)
    }
    return pretty_json({"schema_version": 1, "roles": roles}).encode("utf-8")
