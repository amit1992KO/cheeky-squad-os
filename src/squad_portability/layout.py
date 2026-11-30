"""Target-relative paths and engine-owned artifacts shared by the engine and adapters."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from squad_portability.contracts import Destination, Roster, SquadManifest
from squad_portability.errors import ExportError
from squad_portability.json_io import pretty_json
from squad_portability.namespace import provider_role_id
from squad_portability.receipt import ReceiptError, normalize_relative_path


@dataclass(frozen=True)
class OwnedRoot:
    """A target-relative directory whose entries one squad's export may own.

    A path is owned when it lies under ``root`` and the rest of it starts with one of
    ``names``, the prefixes that mark an entry as this squad's. With no ``names`` the
    whole subtree is owned, which only suits a directory the export alone creates.

    ``files`` narrows that to named files inside each entry: the path must be
    ``<root><entry>/<one of files>``. Use it wherever the runtime, a human or an agent
    also writes into the entry's directory, so that a receipt can claim only what the
    export itself puts there.
    """

    root: str
    names: tuple[str, ...] = ()
    files: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.root.endswith("/") or self.root.startswith("/"):
            raise ExportError(f"an owned root must be a relative directory: {self.root!r}")

    def owns(self, path: str) -> bool:
        if not path.startswith(self.root):
            return False
        rest = path.removeprefix(self.root)
        if self.names and not rest.startswith(self.names):
            return False
        return not self.files or rest.partition("/")[2] in self.files


@dataclass(frozen=True)
class ArtifactLayout:
    """Every target-relative path one export participant may write, and so own.

    ``authored`` names directories whose files are copied verbatim from the caller's
    vendored runtime (lifecycle skills, templates), so an author's placeholder in them
    is content rather than unfinished generation. It only classifies paths that
    ``files`` or ``roots`` already own; it never makes a path owned.
    """

    files: frozenset[str] = frozenset()
    roots: tuple[OwnedRoot, ...] = ()
    authored: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for directory in self.authored:
            if not directory.endswith("/") or directory.startswith("/"):
                raise ExportError(f"an authored directory must be relative: {directory!r}")

    def owns(self, path: str) -> bool:
        return path in self.files or any(root.owns(path) for root in self.roots)

    def is_authored(self, path: str) -> bool:
        """Whether ``path`` is vendored verbatim rather than generated for the squad.

        A path under a namespaced root is this squad's generated output even inside
        an authored directory: a dual-provider plugin vendors Claude lifecycle skills
        under ``skills/``, where Codex also writes the squad's own skills.
        """

        if not path.startswith(self.authored):
            return False
        return not any(root.names and root.owns(path) for root in self.roots)

    def __or__(self, other: ArtifactLayout) -> ArtifactLayout:
        return ArtifactLayout(
            files=self.files | other.files,
            roots=self.roots + other.roots,
            authored=self.authored + other.authored,
        )


def snapshot_prefix(destination: Destination, namespace: str) -> str:
    """Return the target-relative directory holding the vendored squad snapshot."""

    if destination is Destination.PROJECT:
        return f".squad/exports/{namespace}"
    if destination is Destination.USER:
        return f".squad/squads/{namespace}"
    return ".squad"


def provider_role_map(manifest: SquadManifest, roster: Roster) -> bytes:
    """Map provider discovery IDs back to canonical active role IDs."""

    roles: dict[str, str] = {}
    for role in sorted((item for item in roster.roles if item.active), key=lambda item: item.id):
        provider_id = provider_role_id(manifest.squad.id, role.id)
        if provider_id in roles:
            raise ExportError(
                f"roles {roles[provider_id]!r} and {role.id!r} compile to the same provider ID "
                f"{provider_id!r}; rename one of them"
            )
        roles[provider_id] = role.id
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
