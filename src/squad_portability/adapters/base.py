"""The provider adapter seam and the helpers every adapter shares.

A provider adapter is the only code that knows one agent runtime's syntax and file
layout. The export engine asks the adapter registered for each selected provider
what it can compile for a destination and calls it; the engine never branches on a
provider's identity.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import PurePosixPath
from typing import Protocol, TypeVar

from squad_portability.contracts import Destination, Provider, Role, Roster, SquadManifest
from squad_portability.errors import ContractError, ExportError
from squad_portability.layout import ArtifactLayout, merge_outputs, relative_path
from squad_portability.migration import load_roster

AgentCompiler = Callable[[SquadManifest, Roster], Mapping[str, bytes]]
"""Compile active roles to provider-relative discovery files."""

PluginCompiler = Callable[[SquadManifest, Roster, Mapping[str, bytes]], Mapping[str, bytes]]
"""Compile a standalone package from roles plus the vendored runtime files."""

_Compiler = TypeVar("_Compiler")


class ProviderAdapter(Protocol):
    """One agent runtime's side of a portable squad export.

    An adapter is pure: it validates inputs and returns bytes keyed by paths relative
    to the export target. It never chooses or touches the target itself.
    """

    @property
    def provider(self) -> Provider:
        """The provider this adapter serves; its registry key."""
        ...

    def supports(self, destination: Destination) -> bool:
        """Whether this adapter can compile artifacts for ``destination``."""
        ...

    def compile(
        self,
        manifest: SquadManifest,
        roster: Roster,
        runtime_files: Mapping[str, bytes],
    ) -> Mapping[str, bytes]:
        """Return target-relative artifacts for ``manifest.destination``.

        ``runtime_files`` is the vendored runtime a standalone package may carry;
        destinations that install discovery files ignore it.
        """
        ...

    def layout(self, destination: Destination, namespace: str) -> ArtifactLayout:
        """Every path this adapter may write for ``destination`` under ``namespace``.

        The engine admits a receipt path only if some registered adapter's layout,
        or the engine's own, owns it; uninstall can delete nothing else. The layout's
        ``authored`` directories name the vendored files whose author placeholders
        the engine accepts; they add no ownership.
        """
        ...

    def validate(self, manifest: SquadManifest, files: Mapping[str, bytes]) -> None:
        """Raise ``ExportError`` unless ``files`` hold valid output for this provider."""
        ...

    def activation_notes(self, manifest: SquadManifest) -> str:
        """The section of a plugin's ACTIVATION.md that tells a human how to enable it."""
        ...


def require_compiler(
    compiler: _Compiler | None, provider: Provider, destination: Destination
) -> _Compiler:
    """Return ``compiler``, or fail closed when this adapter has none for ``destination``."""

    if compiler is None:
        raise ExportError(
            f"the {provider.value} adapter cannot compile {destination.value} exports"
        )
    return compiler


def mount_outputs(
    provider: Provider, rendered: Mapping[str, bytes], mounts: Mapping[str, str]
) -> dict[str, bytes]:
    """Move provider-relative output under the target roots its ``mounts`` name.

    Each mount maps a provider-relative directory prefix (``agents/``) to the
    target-relative directory that runtime discovers it from (``.claude/agents/``).
    A path under no mount fails closed.
    """

    mounted: dict[str, bytes] = {}
    for path, content in rendered.items():
        relative = relative_path(path, "provider-relative agent path")
        source = next((prefix for prefix in mounts if relative.startswith(prefix)), None)
        if source is None:
            raise ExportError(f"unexpected {provider.value} project/user compiler path: {relative}")
        mounted[mounts[source] + relative.removeprefix(source)] = content
    return mounted


def mount_into(
    target: dict[str, bytes],
    provider: Provider,
    rendered: Mapping[str, bytes],
    mounts: Mapping[str, str],
) -> None:
    """Mount one compiler's output and merge it into ``target``, failing on a conflict."""

    merge_outputs(target, mount_outputs(provider, rendered, mounts))


def agent_prefix(namespace: str) -> str:
    """Return the prefix every provider role ID of a squad starts with.

    A namespace never contains "--", so no other squad's role IDs share it.
    """

    return f"{namespace}--"


def validate_package_manifest(
    path: str, content: bytes, export_version: str, namespace: str
) -> None:
    """Require a provider plugin manifest to name the squad and its export version."""

    value = json.loads(content)
    if not isinstance(value, dict):
        raise ExportError(f"provider manifest must be a JSON object: {path}")
    if value.get("name") != namespace:
        raise ExportError(f"provider manifest name does not match squad namespace: {path}")
    if value.get("version") != export_version:
        raise ExportError(f"provider manifest version does not match export version: {path}")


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
