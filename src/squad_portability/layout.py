"""Target-relative paths and engine-owned artifacts shared by the engine and adapters."""

from __future__ import annotations

from collections.abc import Mapping

from squad_portability.contracts import Destination, Roster, SquadManifest
from squad_portability.errors import ExportError
from squad_portability.json_io import pretty_json
from squad_portability.namespace import provider_role_id
from squad_portability.receipt import ReceiptError, normalize_relative_path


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


def relative_path(value: str, label: str) -> str:
    """Return ``value`` as one normalized path inside an export target."""

    try:
        return normalize_relative_path(value, label=label)
    except ReceiptError as error:
        raise ExportError(str(error)) from error


def merge_outputs(target: dict[str, bytes], rendered: Mapping[str, bytes]) -> None:
    """Add generated artifacts to ``target``; identical duplicates are tolerated."""

    if not isinstance(rendered, Mapping):
        raise ExportError("provider compiler output must be a path-to-bytes mapping")
    for raw_path, content in rendered.items():
        if not isinstance(raw_path, str) or not isinstance(content, bytes):
            raise ExportError("provider compiler output must map string paths to bytes")
        path = relative_path(raw_path, "compiler output path")
        if path in target:
            if target[path] == content:
                continue
            raise ExportError(f"multiple generated artifacts collide at {path}")
        target[path] = content
