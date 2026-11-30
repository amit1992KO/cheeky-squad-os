"""Deterministic Codex compiler for portable squad snapshots.

The compile functions only render provider-relative bytes. ``CodexAdapter`` mounts
them under ``.codex/agents/`` and ``.agents/skills/`` of the selected project or
home, and declares every path a Codex export may own.
"""

from __future__ import annotations

import json
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath

from squad_portability.adapters.base import (
    AgentCompiler,
    PluginCompiler,
    active_roles,
    agent_prefix,
    canonical_roster,
    json_string,
    mount_into,
    require_compiler,
    runtime_path,
    validate_package_manifest,
)
from squad_portability.adapters.role_prompts import (
    RuntimeDialect,
    bounded_text,
    developer_instructions,
    dispatch_skill,
    is_mutating,
    role_description,
    role_prompt,
    role_skill,
    squad_dispatch_description,
)
from squad_portability.contracts import (
    CodexOverride,
    Destination,
    Provider,
    ReasoningEffort,
    ReasoningProfile,
    Role,
    Roster,
    SquadManifest,
)
from squad_portability.errors import ContractError, ExportError
from squad_portability.json_io import pretty_json
from squad_portability.layout import ArtifactLayout, OwnedRoot
from squad_portability.namespace import (
    provider_dispatch_skill_id,
    provider_namespace,
    provider_role_id,
    provider_role_skill_id,
)
from squad_portability.runtime import is_private_runtime_path

# A Codex subagent inherits the parent turn's sandbox and approval settings, and
# sandbox_mode or approval_policy in a custom agent file does not override them
# (https://learn.chatgpt.com/docs/agent-configuration/subagents). Role text names
# that parent policy and never a per-role sandbox.
_RUNTIME = RuntimeDialect(
    label="Codex v1",
    policy=(
        "the sandbox and approval policy of the Codex session running this role "
        "(a subagent inherits its parent's), which nothing in this role's files can narrow"
    ),
    read_only_note=(
        "It is read-only by instruction: nothing in this role's files narrows the "
        "sandbox Codex runs it under."
    ),
    # Codex documents no variable substitution in agent instructions or skill text,
    # so a user-destination path is written under "~" with a note to expand it.
    home="~",
    home_note=(
        "Here ~ is your home directory ($HOME); nothing substitutes it in this text, "
        "so expand it to an absolute path before reading."
    ),
)
_MARKETPLACE = ".agents/plugins/marketplace.json"
# Codex reads plugin.json at the plugin root as the portable entry point and keeps
# .codex-plugin/plugin.json as a compatibility fallback for builds that predate it
# (https://developers.openai.com/codex/plugins/build). The package carries both with
# the same settings. Claude Code reads only .claude-plugin/plugin.json, so a root
# plugin.json beside it in a dual-provider package is inert there.
_PORTABLE_MANIFEST = "plugin.json"
_PORTABLE_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
_PACKAGE_MANIFEST = ".codex-plugin/plugin.json"
# Vendored Claude lifecycle hook scripts. Codex loads plugin hooks only from
# hooks/hooks.json or a manifest "hooks" entry, and this package registers neither,
# so the scripts would never run here; only a Claude package that registers them
# carries them.
_UNUSED_RUNTIME = ("hooks/",)
_PROFILE_EFFORT = {
    ReasoningProfile.FAST: ReasoningEffort.LOW,
    ReasoningProfile.BALANCED: ReasoningEffort.MEDIUM,
    ReasoningProfile.DEEP: ReasoningEffort.HIGH,
    ReasoningProfile.INHERIT: ReasoningEffort.INHERIT,
}


def codex_role_id(manifest: SquadManifest, role: Role) -> str:
    """Return a stable, namespaced identifier accepted by Codex discovery."""

    return provider_role_id(manifest.squad.id, role.id)


def compile_codex_agents(manifest: SquadManifest, roster: Roster | object) -> dict[str, bytes]:
    """Compile active roles to destination-neutral Codex agent TOML files."""

    canonical = _canonical_roster(manifest, roster)
    return {
        f"agents/{codex_role_id(manifest, role)}.toml": _agent_toml(manifest, role)
        for role in active_roles(canonical)
    }


def compile_codex_skills(manifest: SquadManifest, roster: Roster | object) -> dict[str, bytes]:
    """Compile prompt-baked role skills for project or user skill discovery."""

    canonical = _canonical_roster(manifest, roster)
    return {
        f"skills/{provider_role_skill_id(manifest.squad.id, role.id)}/SKILL.md": (
            _role_skill(manifest, role)
        )
        for role in active_roles(canonical)
    }


def compile_codex_plugin(
    manifest: SquadManifest,
    roster: Roster | object,
    runtime_files: Mapping[str, bytes],
) -> dict[str, bytes]:
    """Compile a standalone Codex plugin with prompt-baked role dispatch.

    Codex plugins do not directly package custom-agent discovery. Consequently
    this output intentionally contains no ``agents/*.toml`` files: packaged
    skills carry the role instructions, and the dispatch skill runs mutating
    roles sequentially.
    """

    canonical = _canonical_roster(manifest, roster)
    roles = active_roles(canonical)
    plugin_name = provider_namespace(manifest.squad.id)
    mutating = any(is_mutating(role) for role in roles)
    source_description = manifest.squad.description or (
        f"Portable Codex squad snapshot for {manifest.squad.name}"
    )
    description = bounded_text(source_description, 512)
    plugin_manifest = {
        "author": {"name": "squad-os export"},
        "description": description,
        "interface": {
            "capabilities": ["Interactive", "Read", *(["Write"] if mutating else [])],
            "category": "Productivity",
            "defaultPrompt": [
                bounded_text(f"Dispatch the packaged {manifest.squad.name} squad", 128)
            ],
            "developerName": "squad-os",
            "displayName": bounded_text(manifest.squad.name, 64),
            "longDescription": bounded_text(source_description, 1024),
            "shortDescription": bounded_text(description, 96),
        },
        "keywords": ["squad", "portable-agents", "prompt-baked-roles"],
        "license": "MIT",
        "name": plugin_name,
        "skills": "./skills/",
        "version": manifest.export_version,
    }
    marketplace = {
        "interface": {"displayName": bounded_text(f"{manifest.squad.name} portable squad", 64)},
        "name": plugin_name,
        "plugins": [
            {
                "category": "Productivity",
                "name": plugin_name,
                "policy": {
                    "authentication": "ON_INSTALL",
                    "installation": "AVAILABLE",
                },
                "source": {
                    "path": f"./plugins/{plugin_name}",
                    "source": "local",
                },
            }
        ],
    }
    if "LICENSE" not in runtime_files:
        raise ContractError("a self-contained Codex plugin requires LICENSE in runtime_files")
    portable_manifest = {
        "$schema": _PORTABLE_SCHEMA,
        "author": plugin_manifest["author"],
        "description": description,
        "extensions": {"com.openai": {"interface": plugin_manifest["interface"]}},
        "keywords": plugin_manifest["keywords"],
        "license": plugin_manifest["license"],
        "name": plugin_name,
        "version": manifest.export_version,
    }
    plugin_files: dict[str, bytes] = {
        _PORTABLE_MANIFEST: pretty_json(portable_manifest).encode("utf-8"),
        _PACKAGE_MANIFEST: pretty_json(plugin_manifest).encode("utf-8"),
        "LICENSE": runtime_files["LICENSE"],
        f"skills/{provider_dispatch_skill_id(manifest.squad.id)}/SKILL.md": (
            _dispatch_skill(manifest, roles)
        ),
    }
    plugin_files.update(compile_codex_skills(manifest, canonical))
    plugin_files.update(
        {
            f"roles/{codex_role_id(manifest, role)}.md": _role_prompt(manifest, role)
            for role in roles
        }
    )
    for path, content in sorted(runtime_files.items()):
        runtime_path(path)
        if is_private_runtime_path(PurePosixPath(path)):
            raise ContractError(f"runtime file path {path!r} is private or live state")
        if not isinstance(content, bytes):
            raise ContractError(f"runtime_files[{path!r}] must be bytes")
        if path == "LICENSE" or path.startswith(_UNUSED_RUNTIME):
            continue
        plugin_files[f"runtime/{path}"] = content
    output: dict[str, bytes] = {
        _MARKETPLACE: pretty_json(marketplace).encode("utf-8"),
        **plugin_files,
    }
    output.update(
        {f"{_package_root(plugin_name)}{path}": content for path, content in plugin_files.items()}
    )
    return dict(sorted(output.items()))


def _canonical_roster(manifest: SquadManifest, roster: Roster | object) -> Roster:
    if Provider.CODEX not in manifest.providers:
        raise ContractError("manifest.providers must select codex for Codex compilation")
    return canonical_roster(manifest, roster)


def _codex_override(role: Role) -> CodexOverride | None:
    if role.provider_overrides is None:
        return None
    return role.provider_overrides.codex


def _check_sandbox_override(role: Role) -> None:
    """Reject a ``sandbox_mode`` override that contradicts the role's capabilities.

    The override is kept readable so existing rosters still load, but it compiles to
    nothing: a Codex custom agent inherits the parent session's sandbox, and a
    ``sandbox_mode`` key in its file does not override it.
    """

    override = _codex_override(role)
    requested = None if override is None else override.sandbox_mode
    if requested is None:
        return
    if is_mutating(role):
        if requested != "workspace-write":
            raise ContractError(
                f"mutating role {role.id!r} must use Codex sandbox_mode workspace-write"
            )
    elif requested != "read-only":
        raise ContractError(f"read-only role {role.id!r} must use Codex sandbox_mode read-only")


def _reasoning_effort(role: Role) -> ReasoningEffort:
    override = _codex_override(role)
    if override is not None and override.reasoning_effort is not None:
        return override.reasoning_effort
    if role.reasoning.effort is not ReasoningEffort.INHERIT:
        return role.reasoning.effort
    return _PROFILE_EFFORT[role.reasoning.profile]


def _agent_toml(manifest: SquadManifest, role: Role) -> bytes:
    _check_sandbox_override(role)
    override = _codex_override(role)
    lines = [
        f"name = {json_string(codex_role_id(manifest, role))}",
        f"description = {json_string(role_description(manifest, role))}",
        f"developer_instructions = {json_string(_developer_instructions(manifest, role))}",
    ]
    if override is not None and override.model is not None:
        lines.append(f"model = {json_string(override.model)}")
    effort = _reasoning_effort(role)
    if effort is not ReasoningEffort.INHERIT:
        lines.append(f"model_reasoning_effort = {json_string(effort.value)}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _developer_instructions(manifest: SquadManifest, role: Role) -> str:
    return developer_instructions(manifest, role, _RUNTIME)


def _role_prompt(manifest: SquadManifest, role: Role) -> bytes:
    return role_prompt(manifest, role, _RUNTIME)


def _role_skill(manifest: SquadManifest, role: Role) -> bytes:
    return role_skill(
        manifest,
        role,
        provider_role_skill_id(manifest.squad.id, role.id),
        _RUNTIME,
        description=role_description(manifest, role),
    )


def _dispatch_skill(manifest: SquadManifest, roles: tuple[Role, ...]) -> bytes:
    return dispatch_skill(
        manifest,
        roles,
        skill_id=provider_dispatch_skill_id(manifest.squad.id),
        guidance=(
            "Codex plugins do not directly install custom-agent discovery files. This skill "
            "prompt-bakes the packaged roles for standalone dispatch.",
            "Run read-only roles in any dependency-safe order. Run every mutating role "
            "sequentially, never concurrently with another mutating role.",
        ),
        runtime=_RUNTIME,
        description=squad_dispatch_description(manifest, roles),
    )


# Codex discovers custom agents in .codex/agents/ and skills in .agents/skills/,
# under a project or under the user's home.
_AGENT_MOUNTS = {"agents/": ".codex/agents/", "skills/": ".agents/skills/"}


@dataclass(frozen=True)
class CodexAdapter:
    """Codex: namespaced TOML agents and role skills, or a standalone Codex plugin."""

    agents: AgentCompiler | None = compile_codex_agents
    skills: AgentCompiler | None = compile_codex_skills
    plugin: PluginCompiler | None = compile_codex_plugin

    @property
    def provider(self) -> Provider:
        return Provider.CODEX

    def supports(self, destination: Destination) -> bool:
        if destination is Destination.PLUGIN:
            return self.plugin is not None
        if destination in {Destination.PROJECT, Destination.USER}:
            return self.agents is not None
        return False

    def compile(
        self,
        manifest: SquadManifest,
        roster: Roster,
        runtime_files: Mapping[str, bytes],
    ) -> Mapping[str, bytes]:
        destination = manifest.destination
        if destination is Destination.PLUGIN:
            plugin = require_compiler(self.plugin, self.provider, destination)
            return plugin(manifest, roster, runtime_files)
        agents = require_compiler(
            self.agents if self.supports(destination) else None, self.provider, destination
        )
        rendered: dict[str, bytes] = {}
        mount_into(rendered, self.provider, agents(manifest, roster), _AGENT_MOUNTS)
        if self.skills is not None:
            mount_into(rendered, self.provider, self.skills(manifest, roster), _AGENT_MOUNTS)
        return rendered

    def layout(self, destination: Destination, namespace: str) -> ArtifactLayout:
        if destination in {Destination.PROJECT, Destination.USER}:
            return ArtifactLayout(
                roots=(
                    OwnedRoot(_AGENT_MOUNTS["agents/"], (agent_prefix(namespace),)),
                    OwnedRoot(_AGENT_MOUNTS["skills/"], _skill_prefixes(namespace)),
                )
            )
        if destination is Destination.PLUGIN:
            # The package sits at the plugin root and again under the local
            # marketplace's plugins/<namespace>/, beside the marketplace file.
            return (
                ArtifactLayout(files=frozenset({_MARKETPLACE}))
                | _package_layout("", namespace)
                | _package_layout(_package_root(namespace), namespace)
            )
        return ArtifactLayout()

    def validate(self, manifest: SquadManifest, files: Mapping[str, bytes]) -> None:
        namespace = provider_namespace(manifest.squad.id)
        paths = sorted(files)
        if manifest.destination is Destination.PLUGIN:
            required = _PACKAGE_MANIFEST
            if required not in files:
                raise ExportError(f"Codex plugin output is missing {required}")
            validate_package_manifest(required, files[required], manifest.export_version, namespace)
            marketplace_path = _MARKETPLACE
            nested_manifest = f"{_package_root(namespace)}{_PACKAGE_MANIFEST}"
            if marketplace_path not in files or nested_manifest not in files:
                raise ExportError("Codex plugin output is missing its local marketplace wrapper")
            _validate_marketplace(
                files[marketplace_path], namespace=namespace, nested_manifest=nested_manifest
            )
            validate_package_manifest(
                nested_manifest, files[nested_manifest], manifest.export_version, namespace
            )
            # An export made before the portable root manifest has only the fallback,
            # which Codex still reads, so a missing root manifest is not an error.
            for prefix in ("", _package_root(namespace)):
                portable = f"{prefix}{_PORTABLE_MANIFEST}"
                if portable in files:
                    validate_package_manifest(
                        portable, files[portable], manifest.export_version, namespace
                    )
        elif manifest.destination is not Destination.SESSION and not any(
            path.startswith(".codex/agents/") and path.endswith(".toml") for path in paths
        ):
            raise ExportError("Codex agent output must include a namespaced TOML agent")
        for path in paths:
            if path.startswith(".codex/agents/") and path.endswith(".toml"):
                _validate_agent(path, files[path], namespace)

    def activation_notes(self, manifest: SquadManifest) -> str:
        namespace = provider_namespace(manifest.squad.id)
        return (
            "\n## Codex\n\nFrom this generated directory, register its local marketplace, "
            "then install the namespaced plugin explicitly:\n\n"
            "```sh\n"
            'codex plugin marketplace add "$(pwd -P)"\n'
            f"codex plugin add {namespace}@{namespace}\n"
            "```\n\n"
            "Packaged custom roles are dispatched from the vendored prompts because plugin "
            "custom-agent discovery is not assumed.\n"
        )


def _package_root(namespace: str) -> str:
    return f"plugins/{namespace}/"


def _package_layout(prefix: str, namespace: str) -> ArtifactLayout:
    """Every path one copy of the Codex package may hold below ``prefix``."""

    return ArtifactLayout(
        files=frozenset(
            {f"{prefix}{_PORTABLE_MANIFEST}", f"{prefix}{_PACKAGE_MANIFEST}", f"{prefix}LICENSE"}
        ),
        roots=(
            OwnedRoot(f"{prefix}skills/", _skill_prefixes(namespace)),
            OwnedRoot(f"{prefix}roles/", (agent_prefix(namespace),)),
            OwnedRoot(f"{prefix}runtime/"),
        ),
        # Vendored lifecycle skills and templates may carry an author's placeholders.
        authored=(f"{prefix}runtime/skills/", f"{prefix}runtime/templates/"),
    )


def _skill_prefixes(namespace: str) -> tuple[str, ...]:
    # A skill directory needs its kind marker, not just "<namespace>-": a squad
    # whose ID extends this one ("acme-two" beside "acme") has a namespace that
    # starts with "<namespace>-" too.
    return (f"{namespace}-role-", f"{namespace}-squad-dispatch/")


def _validate_marketplace(content: bytes, *, namespace: str, nested_manifest: str) -> None:
    value = json.loads(content)
    if not isinstance(value, dict) or value.get("name") != namespace:
        raise ExportError("Codex marketplace name does not match the squad namespace")
    plugins = value.get("plugins")
    if not isinstance(plugins, list) or len(plugins) != 1 or not isinstance(plugins[0], dict):
        raise ExportError("Codex marketplace must contain exactly one generated plugin")
    entry = plugins[0]
    source = entry.get("source")
    expected_root = str(PurePosixPath(nested_manifest).parents[1])
    expected_path = f"./{expected_root}"
    if (
        entry.get("name") != namespace
        or not isinstance(source, dict)
        or source.get("source") != "local"
        or source.get("path") != expected_path
    ):
        raise ExportError("Codex marketplace source does not match the generated plugin")


def _validate_agent(path: str, content: bytes, namespace: str) -> None:
    value = tomllib.loads(content.decode("utf-8"))
    for field in ("name", "description", "developer_instructions"):
        if not isinstance(value.get(field), str) or not value[field]:
            raise ExportError(f"Codex agent TOML is missing {field}: {path}")
    expected = PurePosixPath(path).stem
    if value["name"] != expected or not expected.startswith(agent_prefix(namespace)):
        raise ExportError(f"Codex agent name does not match its namespaced path: {path}")
