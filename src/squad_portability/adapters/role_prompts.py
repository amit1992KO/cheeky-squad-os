"""Prompt-baked role text that skill-based adapters share.

Codex, Hermes Agent and OpenClaw all carry a squad role as Markdown instructions: a
role skill, a dispatch skill that lists every role, and a plain role prompt. The
wording is the same for each runtime except where it names the runtime and the
policy that bounds it, which ``RuntimeDialect`` supplies.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from squad_portability.adapters.base import json_string
from squad_portability.contracts import Capability, Destination, Role, SquadManifest
from squad_portability.layout import snapshot_prefix
from squad_portability.namespace import provider_namespace, provider_role_id

MUTATING_CAPABILITIES = frozenset(
    {
        Capability.FILESYSTEM_EDIT.value,
        Capability.FILESYSTEM_WRITE.value,
        Capability.NOTEBOOK_EDIT.value,
        Capability.SHELL_EXECUTE.value,
    }
)


@dataclass(frozen=True)
class RuntimeDialect:
    """How role text names its runtime.

    ``label`` completes "an instructional coordination boundary in ..."; ``policy``
    completes "remain subject to ...". ``read_only_note``, when set, follows the
    sentence that calls a role read-only, for a runtime where nothing in the role's
    own files can make it so. ``home`` prefixes a user-destination snapshot path, and
    ``home_note``, when set, follows the first sentence that names it.
    """

    label: str
    policy: str
    read_only_note: str = ""
    home: str = "${HOME}"
    home_note: str = ""


def is_mutating(role: Role) -> bool:
    """Whether ``role`` requests any capability that changes the workspace."""

    return bool(MUTATING_CAPABILITIES.intersection(role.capabilities))


def bounded_text(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def skill_description(value: str) -> str:
    return bounded_text(value.replace("<", "[").replace(">", "]"), 1024)


# Claude Code and Codex choose a subagent or skill by its description; both ask for
# what it does and when to use it, with the key use case first so a shortened
# listing still matches. Neither documents a per-field limit for an agent; Codex
# shortens skill descriptions to fit a listing budget and the Agent Skills format
# caps them at 1024 characters, so every generated description stays within that.
DESCRIPTION_LIMIT = 1024


def _sentence(value: str) -> str:
    text = " ".join(value.split())
    return text if text.endswith((".", "!", "?")) else f"{text}."


def _same_text(left: str, right: str) -> bool:
    return _sentence(left).casefold() == _sentence(right).casefold()


def role_description(manifest: SquadManifest, role: Role) -> str:
    """What ``role`` does, then when to use it, from roster fields alone.

    The purpose comes first. An authored description that already says when to use
    the role ("Use when ...") follows it verbatim; any other authored description is
    appended to a when-clause naming the squad and role.
    """

    when = f"Use when the {manifest.squad.name} squad's work needs its {role.id} role"
    if _same_text(role.description, role.purpose):
        when = f"{when}."
    elif role.description.lstrip().casefold().startswith("use "):
        when = _sentence(role.description)
    else:
        when = f"{when}: {_sentence(role.description)}"
    return bounded_text(f"{_sentence(role.purpose)} {when}", DESCRIPTION_LIMIT)


def squad_dispatch_description(manifest: SquadManifest, roles: Sequence[Role]) -> str:
    """What a squad's dispatch skill does, then when to use it."""

    count = f"{len(roles)} packaged role{'' if len(roles) == 1 else 's'}"
    ids = ", ".join(role.id for role in roles)
    parts = [f"Dispatch the {count} of the {manifest.squad.name} squad ({ids})."]
    if manifest.squad.description:
        parts.append(_sentence(manifest.squad.description))
    parts.append(f"Use when a task calls for the {manifest.squad.name} squad.")
    return bounded_text(" ".join(parts), DESCRIPTION_LIMIT)


def developer_instructions(manifest: SquadManifest, role: Role, runtime: RuntimeDialect) -> str:
    """The complete instructions one role runs under, as plain text."""

    lines = [
        f"You are the {role.id} role in the {manifest.squad.name} squad.",
        f"Purpose: {role.purpose}",
        f"Execution cadence: {manifest.execution_mode.value}.",
        *_role_context_instructions(manifest, role, runtime),
        "Requested capabilities: " + ", ".join(sorted(role.capabilities)) + ".",
        f"File ownership is an instructional coordination boundary in {runtime.label}; "
        "it is not mechanically enforced.",
        "Work only within these instructed paths: " + ", ".join(role.file_ownership.include) + ".",
    ]
    if role.file_ownership.exclude:
        lines.append("Do not modify these paths: " + ", ".join(role.file_ownership.exclude) + ".")
    if role.environment is not None:
        lines.extend(_environment_instructions(role))
    if role.onboarded_skills:
        lines.extend(_onboarded_skills_instructions(role))
    if is_mutating(role):
        lines.append(
            "This role mutates the workspace. Dispatch it sequentially; do not run it "
            "concurrently with another mutating squad role."
        )
    else:
        read_only = "This role is read-only and may run concurrently with other read-only roles."
        if runtime.read_only_note:
            read_only = f"{read_only} {runtime.read_only_note}"
        lines.append(read_only)
    lines.append(f"Capabilities and ownership remain subject to {runtime.policy}.")
    return "\n".join(lines)


def role_prompt(manifest: SquadManifest, role: Role, runtime: RuntimeDialect) -> bytes:
    """A Markdown file holding one role's instructions under its provider role ID."""

    title = f"# {provider_role_id(manifest.squad.id, role.id)}\n\n"
    return (title + developer_instructions(manifest, role, runtime) + "\n").encode("utf-8")


def role_skill(
    manifest: SquadManifest,
    role: Role,
    skill_id: str,
    runtime: RuntimeDialect,
    *,
    description: str | None = None,
) -> bytes:
    """A ``SKILL.md`` that applies one role's instructions to the current task.

    ``description`` replaces the role's authored description in the frontmatter.
    """

    text = role.description if description is None else description
    body = (
        "---\n"
        f"name: {skill_id}\n"
        f"description: {json_string(skill_description(text))}\n"
        "---\n\n"
        f"# {skill_id}\n\n"
        "Apply the following packaged role instructions to the current task.\n\n"
        + developer_instructions(manifest, role, runtime)
        + "\n"
    )
    return body.encode("utf-8")


def dispatch_skill(
    manifest: SquadManifest,
    roles: Sequence[Role],
    *,
    skill_id: str,
    guidance: Sequence[str],
    runtime: RuntimeDialect,
    description: str | None = None,
) -> bytes:
    """A ``SKILL.md`` that dispatches every role; ``guidance`` is its runtime-specific
    paragraphs, printed before the vendored-context rules and the role sections.
    ``description`` replaces the default frontmatter description."""

    text = (
        f"Dispatch the packaged {manifest.squad.name} squad" if description is None else description
    )
    sections = [
        "---",
        f"name: {skill_id}",
        "description: " + json_string(skill_description(text)),
        "---",
        "",
        f"# Dispatch {manifest.squad.name}",
        "",
    ]
    for paragraph in guidance:
        sections.extend([paragraph, ""])
    sections.extend(_dispatch_context_instructions(manifest, runtime))
    for role in roles:
        mode = "mutating, sequential" if is_mutating(role) else "read-only"
        sections.extend(
            [
                "",
                f"## {provider_role_id(manifest.squad.id, role.id)} ({mode})",
                "",
                developer_instructions(manifest, role, runtime),
            ]
        )
    return ("\n".join(sections) + "\n").encode("utf-8")


def _environment_instructions(role: Role) -> list[str]:
    assert role.environment is not None
    environment = role.environment
    lines = [f"Workspace hint: {environment.workspace}"]
    if environment.directories:
        lines.append("Expected workspace directories: " + ", ".join(environment.directories) + ".")
    if environment.variables:
        variables = ", ".join(key for key, _ in environment.variables)
        lines.append(
            f"Expected environment variable names: {variables}. "
            "Values are intentionally not embedded."
        )
    if environment.context:
        context = ", ".join(
            f"{item.source} -> {item.target} ({item.kind})" for item in environment.context
        )
        lines.append(f"Expected context material: {context}.")
    if environment.tools:
        rendered_tools = [f"{tool.name} ({tool.kind})" for tool in environment.tools]
        tools = ", ".join(rendered_tools)
        lines.append(f"Expected tools: {tools}.")
    return lines


def _onboarded_skills_instructions(role: Role) -> list[str]:
    lines = ["Onboarded skills for this role:"]
    for skill in role.onboarded_skills:
        attribution = skill.source_url if skill.source_url is not None else "original"
        lines.append(
            f"- {skill.name} ({skill.kind}): {skill.local_path} — {skill.purpose} "
            f"(source: {attribution})"
        )
    return lines


def _snapshot_prefix(manifest: SquadManifest, runtime: RuntimeDialect) -> str:
    prefix = snapshot_prefix(manifest.destination, provider_namespace(manifest.squad.id))
    if manifest.destination is Destination.USER:
        return f"{runtime.home}/{prefix}"
    return prefix


def _home_note(manifest: SquadManifest, runtime: RuntimeDialect) -> str:
    if manifest.destination is Destination.USER and runtime.home_note:
        return f" {runtime.home_note}"
    return ""


def _role_context_instructions(
    manifest: SquadManifest, role: Role, runtime: RuntimeDialect
) -> list[str]:
    prefix = _snapshot_prefix(manifest, runtime)
    context_root = f"{prefix}/context"
    return [
        f"Load the vendored context index from {context_root}/index.json before working."
        + _home_note(manifest, runtime),
        "Require squad_goal.status to be included and its snapshot body to exist. "
        f"Resolve snapshot paths relative to {prefix}.",
        f"Require the role_goals entry for {role.id} to declare a source, have status "
        "included, and have its snapshot body present.",
        "Prompt-bake the squad goal and this role goal verbatim into the task context. "
        "If any declared context is absent or unavailable, stop and report the exact "
        "status; do not work or reconstruct it from live source files.",
    ]


def _dispatch_context_instructions(manifest: SquadManifest, runtime: RuntimeDialect) -> list[str]:
    prefix = _snapshot_prefix(manifest, runtime)
    context_root = f"{prefix}/context"
    return [
        "## Required vendored context",
        "",
        f"Before dispatch, read `{context_root}/index.json`. Require the squad goal to "
        "have `status: included` and load its snapshot body, resolving the recorded "
        f"`snapshot` path relative to `{prefix}`." + _home_note(manifest, runtime),
        "For every selected role, require exactly one matching `role_goals` entry with a "
        "declared source, `status: included`, and an existing snapshot body. Load that "
        "body and prompt-bake the squad goal plus role goal verbatim into the role task.",
        "If the index, squad goal, selected role entry, or any declared snapshot body is "
        "missing or unavailable, stop before dispatch and report the exact recorded "
        "status. Never substitute live `.squad/goal.md` or role-goal files for the "
        "vendored snapshot.",
    ]
