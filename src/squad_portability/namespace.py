"""Stable provider-safe namespaces for portable squad artifacts."""

from __future__ import annotations

import re
from hashlib import sha256

from squad_portability.errors import ContractError

SQUAD_ID_MAX_LENGTH = 63
ROLE_ID_MAX_LENGTH = 64
PROVIDER_NAMESPACE_MAX_LENGTH = 31
PROVIDER_ROLE_ID_MAX_LENGTH = 64
PROVIDER_SKILL_ID_MAX_LENGTH = 64
_DIGEST_LENGTH = 12
ROLE_SKILL_MARKER = "-role-"
DISPATCH_SKILL_SUFFIX = "-squad-dispatch"
# A kind marker follows the namespace, so it must not be readable as more of some
# other squad's namespace. Every hyphen inside a namespace is followed by "h" or
# "d" (the escapes) or by a hex digest, so a marker word starting with "g" or with
# "i" to "z" can never continue one.
_SKILL_MARKER = re.compile(r"^-[gi-z][a-z]*-$")
_SKILL_SUFFIX = re.compile(r"^-[gi-z][a-z]*(?:-[a-z]+)*$")


def _bounded_identifier(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    digest = sha256(value.encode("utf-8")).hexdigest()[:_DIGEST_LENGTH]
    prefix = value[: limit - _DIGEST_LENGTH - 1].rstrip("-")
    return f"{prefix}-{digest}"


def provider_namespace(squad_id: str) -> str:
    """Encode a squad ID collision-resistently using provider-safe lowercase text.

    A literal hyphen becomes ``-h`` and a namespace dot becomes ``-d``. Because
    every input hyphen is escaped, short representations remain reversible. Long
    representations keep a readable prefix and a stable SHA-256 suffix.
    """

    if not squad_id or len(squad_id) > SQUAD_ID_MAX_LENGTH:
        raise ContractError(f"squad.id must contain at most {SQUAD_ID_MAX_LENGTH} characters")
    encoded = squad_id.replace("-", "-h").replace(".", "-d")
    return _bounded_identifier(encoded, PROVIDER_NAMESPACE_MAX_LENGTH)


def provider_role_id(squad_id: str, role_id: str) -> str:
    """Return the shared provider discovery ID for a canonical role."""

    if not role_id or len(role_id) > ROLE_ID_MAX_LENGTH:
        raise ContractError(f"role.id must contain at most {ROLE_ID_MAX_LENGTH} characters")
    namespace = provider_namespace(squad_id)
    component_limit = PROVIDER_ROLE_ID_MAX_LENGTH - len(namespace) - 2
    role_component = _bounded_identifier(role_id, component_limit)
    return f"{namespace}--{role_component}"


def provider_role_skill_id(squad_id: str, role_id: str, marker: str = ROLE_SKILL_MARKER) -> str:
    """Return a kind-marked role-skill identifier; ``marker`` names the skill kind.

    Codex uses the default ``-role-``. A runtime whose skills share a discovery
    tier with Codex's passes its own marker so the names never collide.
    """

    if not _SKILL_MARKER.fullmatch(marker):
        raise ContractError(f"role-skill marker {marker!r} could alias another namespace")
    if not role_id or len(role_id) > ROLE_ID_MAX_LENGTH:
        raise ContractError(f"role.id must contain at most {ROLE_ID_MAX_LENGTH} characters")
    namespace = provider_namespace(squad_id)
    component_limit = PROVIDER_SKILL_ID_MAX_LENGTH - len(namespace) - len(marker)
    encoded_component = role_id.replace("-", "-h")
    bounded_component = _bounded_identifier(encoded_component, component_limit)
    return f"{namespace}{marker}{bounded_component}"


def provider_dispatch_skill_id(squad_id: str, suffix: str = DISPATCH_SKILL_SUFFIX) -> str:
    """Return a dispatch-skill identifier distinct from every role skill.

    Codex uses the default ``-squad-dispatch``; other runtimes pass their own suffix.
    """

    if not _SKILL_SUFFIX.fullmatch(suffix):
        raise ContractError(f"dispatch-skill suffix {suffix!r} could alias another namespace")
    identifier = f"{provider_namespace(squad_id)}{suffix}"
    if len(identifier) > PROVIDER_SKILL_ID_MAX_LENGTH:
        raise ContractError("provider dispatch skill identifier exceeds its bound")
    return identifier
