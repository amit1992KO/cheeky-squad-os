"""Orca dispatch plans: who runs each role, where, with which agent CLI and prompt.

Orca is a dispatch layer, not a provider (docs/adr/0006-orca-as-dispatch-plan.md). A
provider answers "which files does this runtime load an agent from"; Orca answers "who
runs the agents, and where". So this module stays out of the ``Provider`` enum and the
adapter registry. It composes with them: an Orca worker runs Claude Code or Codex.

The plan is an artifact a human (or an agent following Orca's orchestration skill)
reads and then runs. Generating it writes only the files the plan lists, under the same
plan-ID confirmation the exporter uses. Nothing here invokes ``orca``.
"""

from __future__ import annotations

import hmac
import json
import re
import shlex
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from squad_portability.adapters.role_prompts import is_mutating
from squad_portability.contracts import (
    MAX_ACTIVE_ROLES,
    Destination,
    Provider,
    Role,
    Roster,
    SquadManifest,
)
from squad_portability.errors import ExportError
from squad_portability.exporter import (
    ApplyResult,
    PathState,
    PreparedWrite,
    assert_preconditions,
    atomic_apply,
    capture_state,
    context_snapshot,
    reject_abandoned_transactions,
    source_hash_from_hashes,
    target_path,
)
from squad_portability.json_io import pretty_json, sha256_bytes
from squad_portability.layout import relative_path
from squad_portability.plan import ExportPlan, build_export_plan

DISPATCH_DIR = ".squad/dispatch/orca"
ORCA_AGENTS = (Provider.CLAUDE, Provider.CODEX)
"""The agents Orca can start as a worker. Other providers are export targets only."""
"""Where the plan lives inside the project. ``dispatch.json`` there is also the
ownership ledger: a re-plan may replace or delete only files it lists, unmodified."""

_LEDGER = f"{DISPATCH_DIR}/dispatch.json"
_GUIDE = f"{DISPATCH_DIR}/DISPATCH.md"
_IGNORE = f"{DISPATCH_DIR}/.gitignore"
_IGNORE_BODY = (
    b"# Managed by squad-os. This plan holds absolute paths from one machine;\n"
    b"# regenerate it with `squad-export orca-dispatch` instead of committing it.\n"
    b"*\n"
)
_ROSTER = ".squad/roster.json"
_SPAWN_SKILL = "skills/squad-spawn/SKILL.md"
_SPAWN_SCRIPT = "skills/squad-spawn/scripts/spawn.sh"
_PROVISION_SCRIPT = "skills/squad-env/scripts/provision.sh"
_LEDGER_KIND = "squad-os/orca-dispatch-plan"
# The role ID shape the roster contract enforces (contracts.Role.id: lowercase kebab-case).
_ROLE_ID = r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?"

# Enforcement on this path, per boundary. The vocabulary is docs/compatibility-security.md's.
_WORKTREE_ISOLATION = (
    "mechanically enforced",
    "Orca creates one Git worktree and branch per role (`worker-start --worktree "
    "new-child`). That separates working copies. It does not restrict what a worker "
    "writes: a worker can still write any path its agent's permissions allow, "
    "including the main checkout or another worktree by absolute path.",
)
_FILE_OWNERSHIP = {
    Provider.CLAUDE: (
        "instructional",
        "The prompt states the role's file ownership. The Squad OS PermissionRequest "
        "hook, where the plugin is installed for the worker, recognizes a role only by "
        "the subagent `agent_type`; an Orca worker is a top-level session, so the hook "
        "defers every write to the worker's normal permission flow. It neither approves "
        "nor blocks a write by ownership on this path.",
    ),
    Provider.CODEX: (
        "instructional",
        "The prompt states the role's file ownership. Codex has no file-scope hook. A "
        "`workspace-write` sandbox, when the Codex session runs one, bounds writes to the "
        "worktree, which is wider than the role's ownership.",
    ),
}
_PLAN_BEFORE_ACT = (
    "instructional",
    "Step 0 is baked into every prompt. The hook's plan gate keys on the subagent "
    "`agent_type`, which an Orca worker does not have, so nothing on this path holds a "
    "write back until the engagement record exists.",
)
_SEAT_CAP = (
    "mechanically enforced",
    f"The planner refuses a roster with more than {MAX_ACTIVE_ROLES} active roles, so "
    "the plan never starts a sixth worker. Workers started by hand outside the plan are "
    "not counted.",
)
_STAGE_ORDER = (
    "instructional",
    "The plan orders stages so a producer finishes, is collected and is merged before "
    "its consumer starts. It does not use Orca task dependencies, so Orca does not hold "
    "a stage back; whoever runs the plan does.",
)
_CODEX_SEQUENTIAL = (
    "instructional",
    "The plan puts at most one mutating role in each stage, so mutating Codex workers "
    "never run at the same time if the stages are run in order.",
)
_OMITTED = (
    "the partner model (.squad/partner.md): private state this plan never writes to disk",
    "the shared world-model index (world.sh --index): live state computed at dispatch",
)


@dataclass(frozen=True)
class PreparedDispatch:
    """Exact bytes, filesystem preconditions and public plan for one Orca dispatch plan."""

    plan: ExportPlan
    writes: tuple[PreparedWrite, ...]
    preconditions: tuple[PathState, ...]
    warnings: tuple[HandoffWarning, ...] = ()

    def write_map(self) -> dict[str, bytes]:
        return {item.path: item.content for item in self.writes}


@dataclass(frozen=True)
class _Template:
    """The squad-spawn prompt template, sliced from skills/squad-spawn/SKILL.md.

    The canonical spawn prompt exists only as a fenced template inside that skill.
    Rather than write a second version, the plan renders that text: headings, the
    onboarded-skills, ownership and workspace bodies, Step 0, the stop-condition
    contract and the hand-off paragraph all come from the skill, verbatim.
    """

    header: str
    sections: Mapping[str, tuple[str, str]]

    def heading(self, prefix: str) -> str:
        return self.sections[prefix][0]

    def body(self, prefix: str) -> str:
        return self.sections[prefix][1]


_TEMPLATE_SECTIONS = (
    "# Squad goal",
    "# Your role's goal",
    "# Your onboarded skills",
    "# Incoming hand-offs",
    "# Your role's file ownership",
    "# Your workspace (sandbox)",
    "# Step 0",
    "# Your stop conditions",
    "# Your task on this invocation",
)


def _load_template(runtime_root: Path) -> _Template:
    path = runtime_root / _SPAWN_SKILL
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise ExportError(f"Orca dispatch needs the squad-spawn skill at {path}") from error
    marker = "## Build the spawn prompt (per role)"
    parts = text.split(marker, 1)[-1].split("```", 2) if marker in text else []
    if len(parts) < 3:
        raise ExportError(f"squad-spawn prompt template not found in {path}")
    lines = parts[1].strip("\n").splitlines()
    header: list[str] = []
    sections: dict[str, tuple[str, list[str]]] = {}
    current: list[str] = header
    for line in lines:
        if line.startswith("# "):
            heading = line.split(" — only if", 1)[0]
            current = []
            for prefix in _TEMPLATE_SECTIONS:
                if heading.startswith(prefix):
                    sections[prefix] = (heading, current)
            continue
        current.append(line)
    missing = [prefix for prefix in _TEMPLATE_SECTIONS if prefix not in sections]
    if missing or not header:
        raise ExportError(
            f"squad-spawn prompt template in {path} lacks {', '.join(missing) or 'its header'}"
        )
    return _Template(
        header="\n".join(header).strip(),
        sections={
            key: (heading, "\n".join(body).strip()) for key, (heading, body) in sections.items()
        },
    )


def _replace_line(body: str, prefix: str, replacement: str) -> str:
    lines = body.splitlines()
    matches = [index for index, line in enumerate(lines) if line.startswith(prefix)]
    if len(matches) != 1:
        raise ExportError(f"squad-spawn prompt template changed near {prefix!r}")
    lines[matches[0]] = replacement
    return "\n".join(lines)


def _bullets(items: Sequence[str]) -> str:
    return "\n".join(f"- {item}" for item in items)


@dataclass(frozen=True)
class HandoffWarning:
    """A hand-off line that orders nothing, shown to the person before any worker starts.

    ``line`` is the role goal's text, one entry joined onto one line; it is empty when
    the warning is about the section itself.
    """

    role: str
    role_goal: str
    line: str
    problem: str

    def to_dict(self) -> dict[str, str]:
        return {
            "role": self.role,
            "role_goal": self.role_goal,
            "line": self.line,
            "problem": self.problem,
        }


_HEADING = re.compile(r"(#{1,6})\s")
_HANDOFF_HEADING = re.compile(r"#{1,6}\s+hand[- ]?offs?\b", re.IGNORECASE)
_FENCE = re.compile(r"\s*(?:```|~~~)")
_ENTRY_START = re.compile(r"(?:[-*+]|\d+[.)])\s+")
_CHAIN_ENDS = frozenset({"user", "none"})
"""Labels the role-goal template prescribes for "nothing in the squad consumes this"."""


def _handoff_entries(role_goal: str) -> tuple[str, ...] | None:
    """Each entry of a role goal's hand-off sections, as one line; None if it has none.

    A hand-off section is any heading that starts with "Hand-off", "Handoff" or "Hand
    off", singular or plural, at any level and in any case, up to the next heading at
    the same or a higher level. An entry is a top-level bullet (with its continuation
    lines and nested bullets) or a paragraph. HTML comments are not entries.
    """

    text = re.sub(r"<!--.*?-->", "", role_goal, flags=re.DOTALL)
    entries: list[list[str]] = []
    current: list[str] | None = None
    level = 0
    found = False
    fenced = False
    for line in text.splitlines():
        if _FENCE.match(line):
            fenced = not fenced
            continue
        heading = None if fenced else _HEADING.match(line)
        if heading is not None:
            depth = len(heading.group(1))
            if _HANDOFF_HEADING.match(line):
                level, found = depth, True
            elif depth <= level:
                level = 0
            current = None
            continue
        stripped = line.strip()
        if not level:
            continue
        if not stripped:
            current = None
        elif current is None or (not line[:1].isspace() and _ENTRY_START.match(stripped)):
            current = [stripped]
            entries.append(current)
        else:
            current.append(stripped)
    return tuple(" ".join(entry) for entry in entries) if found else None


def _names(entry: str, role_id: str) -> bool:
    """Whether ``entry`` contains ``role_id`` as a whole word, in any case.

    Bold, italics, backticks and punctuation around the ID still count; a longer ID
    such as ``report-writer-2`` does not name ``report-writer``.
    """

    pattern = rf"(?<![A-Za-z0-9-]){re.escape(role_id)}(?![A-Za-z0-9-])"
    return re.search(pattern, entry, flags=re.IGNORECASE) is not None


def _label(entry: str) -> str:
    """The text before an entry's first colon or dash, without list or emphasis marks."""

    text = _ENTRY_START.sub("", entry, count=1)
    text = re.split(":| \u2014 | \u2013 | - ", text, maxsplit=1)[0]
    return text.strip().strip("`*_").strip().lower()


def _hand_offs(
    role_goal: str, role_id: str, active: Sequence[str], inactive: Sequence[str]
) -> tuple[tuple[str, ...], tuple[tuple[str, str], ...]]:
    """The active roles that consume ``role_id``'s outputs, and every line that orders nothing.

    The roster schema has no hand-off field; the role goal's "Hand-offs" section is where
    a squad declares who consumes a role's outputs. A consumer is recognized wherever an
    active role's ID appears as a whole word in an entry: running a consumer too early is
    the dangerous direction, running it later than needed is harmless. Every entry that
    names no other active role, or names an inactive one, comes back as ``(line,
    problem)`` so the plan can show it, except ``user`` and ``none``, which end a chain.
    """

    entries = _handoff_entries(role_goal)
    if entries is None:
        return (), (
            ("", "The role goal has no hand-off section (`## Hand-offs`), so no role waits for it"),
        )
    if not entries:
        return (), (("", "The role goal's hand-off section is empty, so no role waits for it"),)
    consumers: list[str] = []
    problems: list[tuple[str, str]] = []
    for entry in entries:
        named = [other for other in active if other != role_id and _names(entry, other)]
        consumers.extend(other for other in named if other not in consumers)
        dormant = [other for other in inactive if _names(entry, other)]
        if dormant:
            listed = ", ".join(f"`{other}`" for other in dormant)
            problems.append(
                (entry, f"This line names inactive role {listed}, which this plan does not start")
            )
        if named or dormant:
            continue
        label = _label(entry)
        if label in _CHAIN_ENDS:
            continue
        if _names(entry, role_id):
            problem = "This line names only this role itself, so it orders nothing"
        elif re.fullmatch(_ROLE_ID, label):
            problem = (
                f"This line names `{label}`, which is not a role in the roster, "
                "so it orders nothing"
            )
        else:
            problem = "This line names no active role by its exact ID, so it orders nothing"
        problems.append((entry, problem))
    return tuple(consumers), tuple(problems)


def _stages(
    roles: Sequence[Role], producers: Mapping[str, Sequence[str]], agent: Provider
) -> tuple[tuple[str, ...], ...]:
    """Layer roles so every producer runs in an earlier stage than its consumers."""

    remaining = list(roles)
    done: set[str] = set()
    stages: list[tuple[str, ...]] = []
    while remaining:
        ready = [role for role in remaining if set(producers[role.id]) <= done]
        if not ready:
            names = ", ".join(role.id for role in remaining)
            raise ExportError(f"declared hand-offs form a cycle among: {names}")
        if agent is Provider.CODEX:
            # Mutating Codex roles run sequentially: at most one per stage.
            writers = [role for role in ready if is_mutating(role)]
            ready = [role for role in ready if not is_mutating(role)] + writers[:1]
            ready.sort(key=roles.index)
        stage = tuple(role.id for role in ready)
        stages.append(stage)
        done.update(stage)
        remaining = [role for role in remaining if role.id not in done]
    return tuple(stages)


def _base_branch(root: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), "symbolic-ref", "--quiet", "--short", "HEAD"],
        check=False,
        capture_output=True,
        text=True,
    )
    branch = result.stdout.strip()
    if result.returncode != 0 or not branch:
        raise ExportError(
            "Orca dispatch needs the project on a branch, not a detached HEAD: every "
            "worker starts from it and each stage is merged back into it"
        )
    return branch


def _worktree(role_id: str) -> str:
    return f"squad-{role_id}"


def _spec_path(role_id: str) -> str:
    # Never "<id>.md": a role ID such as claims-x would read as private live state.
    return f"{DISPATCH_DIR}/specs/worker-{role_id}.md"


def _render_spec(
    template: _Template,
    *,
    role: Role,
    goal: str,
    role_goal: str,
    producers: Sequence[str],
    root: Path,
    base_branch: str,
) -> bytes:
    role_goal_heading = template.heading("# Your role's goal")
    ownership_heading = template.heading("# Your role's file ownership")
    sections = [
        template.header,
        f"{template.heading('# Squad goal')}\n{goal.rstrip()}",
        f"{role_goal_heading}\n{role_goal.rstrip()}",
    ]
    if role.onboarded_skills:
        lines = [
            f"- {skill.name} — {skill.kind} — "
            f"{root.joinpath(*PurePosixPath(skill.local_path).parts)} — {skill.purpose}"
            for skill in role.onboarded_skills
        ]
        body = _replace_line(
            template.body("# Your onboarded skills"), "<one line per skill", "\n".join(lines)
        )
        sections.append(f"{template.heading('# Your onboarded skills')}\n{body}")
    if producers:
        sections.append(
            f"{template.heading('# Incoming hand-offs')}\n"
            f"Declared upstream roles: {', '.join(producers)}. Each ran in its own Orca "
            "worktree in an earlier stage. Their deliverables were merged into "
            f"`{base_branch}` before this stage started, so they are in your worktree. "
            "The command that started you appends every `status: ready` hand-off "
            "manifest addressed to you (or to `any`) at the end of this prompt, under "
            '"Incoming hand-off manifests"; honor each one\'s Caveats. If none is '
            "appended, an expected hand-off was missing when you started: work without "
            "it and say so in your engagement record's `## Assumptions`."
        )
    ownership = template.body("# Your role's file ownership")
    ownership = _replace_line(
        ownership,
        "<one projected file_ownership.include",
        _bullets(role.file_ownership.include),
    )
    ownership = _replace_line(
        ownership,
        "<one projected file_ownership.exclude",
        _bullets(role.file_ownership.exclude) or "- (none)",
    )
    sections.append(f"{ownership_heading}\n{ownership}")
    if role.environment is not None:
        workspace = str(root.joinpath(*PurePosixPath(role.environment.workspace).parts))
        body = template.body("# Your workspace (sandbox)")
        body = body.replace("<role.environment.workspace>", workspace).replace(
            "<workspace>", workspace
        )
        sections.append(f"{template.heading('# Your workspace (sandbox)')}\n{body}")
    sections.append(f"{template.heading('# Step 0')}\n{template.body('# Step 0')}")
    stop = template.body("# Your stop conditions").split("**[Multi-use teammate]**", 1)[0]
    sections.append(
        f"{template.heading('# Your stop conditions')}\n{stop.rstrip()}\n\n"
        "**[Orca worker]** Also say in your final report to the coordinator that you "
        "escalated and where the record is — the report is faster visibility, the "
        "record is still the authority."
    )
    sections.append(
        "# This dispatch path (Orca worker)\n"
        f"You run as an Orca worker in your own Git worktree, created for this role from "
        f"`{base_branch}`. Orca's own worker instructions tell you how to ask your "
        "coordinator a question and how to report when you are done; follow them.\n\n"
        "- Your worktree separates your working copy from every other role's. It does "
        "not limit what you can write. Nothing on this path mechanically holds your "
        "writes to your file ownership, and the Squad OS PermissionRequest hook does not "
        "recognize you as a role here, so the Step 0 gate above is not enforced either. "
        "Police both yourself.\n"
        "- Before you report, commit your deliverables, and only paths inside your file "
        "ownership, to your worktree's branch. The human reviews that branch and merges "
        "it before any role that depends on you starts.\n"
        "- Leave your engagement record, hand-off manifests and claims file under "
        "`.squad/` in your worktree, where the steps above put them. They are not "
        "committed: the coordinator collects them into the project root after you "
        "report, which is where `squad-verify` reads them."
    )
    task = template.body("# Your task on this invocation")
    closing = task.split("\n", 1)[1].strip() if "\n" in task else ""
    if not closing.startswith("Read .squad/goal.md"):
        raise ExportError("squad-spawn prompt template changed near its hand-off paragraph")
    sections.append(
        f"{template.heading('# Your task on this invocation')}\n"
        f"Contribute your role's slice of the squad goal this run: {role.purpose}. "
        "Produce your owned outputs inside your file ownership.\n\n"
        f"{closing}"
    )
    text = "\n\n".join(section.strip("\n") for section in sections)
    return f"{text.replace('<role.name>', role.id)}\n".encode()


def _command(kind: str, shell: str, *, stage: int | None = None, role: str | None = None) -> dict:
    command: dict[str, object] = {"kind": kind}
    if stage is not None:
        command["stage"] = stage
    if role is not None:
        command["role"] = role
    command["shell"] = shell
    return command


def _worktree_field(role_id: str, field: str) -> str:
    """Shell text that prints one field of a worker's Orca worktree.

    `orca worktree show --json` returns the worktree under `.result.worktree`, with
    `path` and `branch` fields. Role IDs are kebab-case by contract, so the selector
    needs no quoting.
    """

    return (
        f"$(orca worktree show --worktree name:{_worktree(role_id)} --json "
        f"| jq -r .result.worktree.{field})"
    )


def _commands(
    *,
    manifest: SquadManifest,
    roles: Sequence[Role],
    stages: Sequence[Sequence[str]],
    producers: Mapping[str, Sequence[str]],
    agent: Provider,
    root: Path,
    runtime_root: Path,
    base_branch: str,
    goal_ref: str,
) -> list[dict]:
    spawn = shlex.quote(str(runtime_root / _SPAWN_SCRIPT))
    commands = [
        _command("enter-project", shlex.join(["cd", str(root)])),
        _command("check-agent", shlex.join(["orca", "agent", "installed", "--json"])),
    ]
    if any(role.environment is not None for role in roles):
        provision = [
            "bash",
            str(runtime_root / _PROVISION_SCRIPT),
            _ROSTER,
            goal_ref,
        ]
        commands.append(_command("provision", shlex.join(provision)))
    objective = f"Squad OS squad {manifest.squad.name} ({manifest.squad.id})"
    commands.append(
        _command(
            "create-run",
            shlex.join(
                [
                    "orca",
                    "orchestration",
                    "run-create",
                    "--environment",
                    "local",
                    "--objective",
                    objective,
                ]
            ),
        )
    )
    for number, stage in enumerate(stages, start=1):
        for role_id in stage:
            argv = [
                "orca",
                "orchestration",
                "worker-start",
                "--environment",
                "local",
                "--spec-file",
                "-" if producers[role_id] else _spec_path(role_id),
                "--worktree",
                "new-child",
                "--name",
                _worktree(role_id),
                "--display-name",
                _worktree(role_id),
                "--base-branch",
                base_branch,
                "--agent",
                agent.value,
                "--task-title",
                f"squad {role_id}",
            ]
            shell = shlex.join(argv)
            if producers[role_id]:
                # `handoffs` exits 1 when it refuses a manifest (a symbolic link, say).
                # A pipeline would start the worker anyway, so run it once as a check.
                handoffs = f"bash {spawn} handoffs {shlex.quote(role_id)}"
                shell = (
                    f"{handoffs} > /dev/null && "
                    f"{{ cat {shlex.quote(_spec_path(role_id))}; {handoffs}; }} | {shell}"
                )
            commands.append(_command("start-worker", shell, stage=number, role=role_id))
        commands.append(
            _command(
                "check-stage",
                shlex.join(["orca", "orchestration", "task-list", "--environment", "local"]),
                stage=number,
            )
        )
        sources = " ".join(
            f'--from {role_id}="{_worktree_field(role_id, "path")}"' for role_id in stage
        )
        commands.append(
            _command("collect", f"bash {spawn} collect {_ROSTER} {sources}", stage=number)
        )
        for role_id in stage:
            commands.append(
                _command(
                    "merge",
                    f'git merge --no-ff -- "{_worktree_field(role_id, "branch")}"',
                    stage=number,
                    role=role_id,
                )
            )
    return commands


def _code(commands: Sequence[Mapping[str, object]]) -> str:
    return "```sh\n" + "\n".join(str(item["shell"]) for item in commands) + "\n```"


def _code_span(text: str) -> str:
    """``text`` as one inline code span, whatever backticks it holds."""

    fence = "`" * (max((len(run) for run in re.findall(r"`+", text)), default=0) + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def _render_warnings(warnings: Sequence[Mapping[str, str]]) -> str:
    items = "\n".join(
        f"- {_code_span(item['role'])} ({_code_span(item['role_goal'])}): {item['problem']}"
        + (f": {_code_span(item['line'])}" if item["line"] else ".")
        for item in warnings
    )
    return (
        "## Warnings: read these before you start\n\n"
        "Stages are ordered only by hand-off lines that name an active role by its exact "
        "ID. Each entry below orders nothing:\n\n"
        f"{items}\n\n"
        "If a line means a role, rewrite it to start with that role's ID (`- <role-id>: "
        "<what it needs>`) and plan again; otherwise that role could start before this "
        "one's deliverables are merged. If a line names no role on purpose, the plan is "
        "right as it stands."
    )


def _render_guide(dispatch: Mapping[str, object], agent: Provider) -> bytes:
    roles: list[dict] = dispatch["roles"]  # type: ignore[assignment]
    commands: list[dict] = dispatch["commands"]  # type: ignore[assignment]
    enforcement: dict[str, dict] = dispatch["enforcement"]  # type: ignore[assignment]
    base = dispatch["base_branch"]
    stage_rows = "\n".join(
        f"| {role['stage']} | `{role['id']}` | `{role['worktree']}` | "
        f"`{role['spec_file'].removeprefix(DISPATCH_DIR + '/')}` | "
        f"{', '.join(f'`{item}`' for item in role['producers']) or '-'} |"
        for role in sorted(roles, key=lambda item: item["stage"])
    )
    labels = "\n".join(
        f"| {name.replace('_', ' ')} | {item['label']} | {item['detail']} |"
        for name, item in enforcement.items()
    )
    preflight = [item for item in commands if "stage" not in item]
    warnings: list[dict] = dispatch["warnings"]  # type: ignore[assignment]
    parts = [f"# Orca dispatch plan: {dispatch['squad']['name']}"]  # type: ignore[index]
    if warnings:
        parts.append(_render_warnings(warnings))
    parts += [
        "Generated by `squad-export orca-dispatch`. This file starts nothing. Read it, then "
        "run the commands below yourself, or hand it to an agent that follows Orca's "
        "orchestration skill. Squad OS never invokes `orca`.",
        f"- Squad: `{dispatch['squad']['id']}`\n"  # type: ignore[index]
        f"- Agent CLI for every worker: `{agent.value}` (an Orca agent id)\n"
        f"- Base branch: {_code_span(str(base))}. Every worker's worktree starts from it, "
        "and each stage is merged back into it before the next stage starts.\n"
        f"- Project root: {_code_span(str(dispatch['project_root']))}",
        "## Stages\n\n"
        "| Stage | Role | Worktree | Spec | Waits for |\n"
        "| --- | --- | --- | --- | --- |\n"
        f"{stage_rows}\n\n"
        "A role waits for every active role whose role goal names it in a hand-off "
        "section: under a heading that starts with `Hand-off`, `Handoff` or `Hand off` "
        "(singular or plural, any level, any case), a bullet or paragraph that contains "
        "the role's exact ID as a whole word, in any case, bold, backticks or prose "
        "alike. A line that names no active role orders nothing. Apart from `user` and "
        "`none`, which end a chain, "
        + (
            "each such line is listed under Warnings at the top of this file."
            if warnings
            else "this plan has no such line."
        ),
        "## What is enforced on this path\n\n"
        "| Boundary | Label | What it means here |\n"
        "| --- | --- | --- |\n"
        f"{labels}\n\n"
        "Not baked into worker prompts on this path: "
        + "; ".join(dispatch["omitted_from_prompts"])  # type: ignore[arg-type]
        + ". Use `squad-spawn` when a dispatch needs them.",
        "## Commands\n\n"
        "Run these from an Orca terminal in this project: `--worktree new-child` nests each "
        "worker under the workspace you run it from. `orca` is Orca's CLI; if "
        "`ORCA_CLI_COMMAND` is set, use that executable instead, and on Linux outside "
        "Orca's terminals use `orca-ide`.",
        "### Before you start\n\n"
        f"{_code(preflight)}\n\n"
        f"Check that `agent installed` lists `{agent.value}` before you go on.",
    ]
    stage_count = max((int(role["stage"]) for role in roles), default=0)
    for number in range(1, stage_count + 1):
        of_stage = [item for item in commands if item.get("stage") == number]
        starts = [item for item in of_stage if item["kind"] == "start-worker"]
        checks = [item for item in of_stage if item["kind"] == "check-stage"]
        collects = [item for item in of_stage if item["kind"] == "collect"]
        merges = [item for item in of_stage if item["kind"] == "merge"]
        parts.append(
            f"### Stage {number}: start\n\n{_code(starts)}\n\n"
            "Workers in one stage declare no hand-off to each other; start them together. "
            "A consumer's start command first checks its incoming hand-offs and does not "
            "start the worker if one is refused. Each spec is the "
            "worker's whole prompt. Orca wakes the coordinator with each worker's report, "
            "and this lists every task's status:\n\n"
            f"{_code(checks)}"
        )
        parts.append(
            f"### Stage {number}: collect and merge\n\n"
            f"Wait until every stage {number} worker has reported. Then copy their "
            "engagement records, claims files and hand-off manifests back to the project "
            f"root:\n\n{_code(collects)}\n\n"
            f"Review each worker's branch, then merge it into `{base}` so the next stage "
            f"starts from its deliverables:\n\n{_code(merges)}"
        )
    parts.append(
        "### Verify\n\n"
        "After the last stage is collected and merged, run `/squad-os:squad-verify` at "
        "the project root. It reads the collected engagement records and checks the "
        "squad goal's Definition of done. The workers' worktrees stay in Orca until you "
        "remove them."
    )
    return ("\n\n".join(parts) + "\n").encode()


_GENERATED_SPEC = re.compile(re.escape(f"{DISPATCH_DIR}/specs/worker-") + _ROLE_ID + r"\.md")


def _generated_path(path: str) -> bool:
    """Whether ``path`` is one the planner writes and lists in its ledger."""

    return path in {_GUIDE, _IGNORE} or _GENERATED_SPEC.fullmatch(path) is not None


def _load_ledger(root: Path) -> tuple[dict[str, str], PathState]:
    state = capture_state(root, _LEDGER)
    if state.kind == "missing":
        return {}, state
    try:
        data = json.loads(root.joinpath(*PurePosixPath(_LEDGER).parts).read_bytes())
        files = data["files"] if data.get("kind") == _LEDGER_KIND else None
        if not isinstance(files, dict):
            raise TypeError("files must be an object")
        owned: dict[str, str] = {}
        for path, digest in files.items():
            # The ledger is read back from disk, so it is untrusted: it may claim only
            # a path this planner can generate. It never lists itself.
            normalized = relative_path(path, "dispatch ledger path")
            if not _generated_path(normalized):
                raise ValueError(f"lists a path the planner never writes: {path}")
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError(f"invalid hash for {path}")
            owned[normalized] = digest
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        raise ExportError(f"existing Orca dispatch ledger {_LEDGER} is invalid: {error}") from error
    return owned, state


def plan_orca_dispatch(
    *,
    manifest: SquadManifest,
    roster: Roster,
    target_root: Path,
    runtime_root: Path,
    agent: Provider | None = None,
    source_root: Path | None = None,
) -> PreparedDispatch:
    """Validate inputs and return the exact Orca dispatch plan, writing nothing.

    ``target_root`` is the project's Git root. ``runtime_root`` holds the squad-spawn
    skill whose prompt template the role specs reuse. ``agent`` is the Orca agent id
    every worker runs, Claude or Codex; it defaults to the manifest's runtime owner and
    must be one of the manifest's selected providers.
    """

    if manifest.execution_mode is not roster.execution_mode:
        raise ExportError("manifest and roster execution modes must match")
    owner = manifest.runtime_owner.value
    selected = (
        agent
        if agent is not None
        else next((item for item in ORCA_AGENTS if item.value == owner), None)
    )
    if selected is None or selected not in ORCA_AGENTS:
        named = owner if agent is None else agent.value
        raise ExportError(
            f"Orca workers run claude or codex, not {named}; pass --agent with one of "
            "those that the manifest selects"
        )
    if selected not in manifest.providers:
        raise ExportError(
            f"Orca workers would run {selected.value}, which the manifest does not select"
        )
    root = target_path(Destination.PROJECT, target_root, None)
    assert root is not None
    reject_abandoned_transactions(root)
    roles = roster.active_roles()
    if not roles:
        raise ExportError("the roster has no active roles to dispatch")
    if len(roles) > MAX_ACTIVE_ROLES:
        raise ExportError(
            f"an Orca dispatch starts at most {MAX_ACTIVE_ROLES} workers; "
            f"the roster has {len(roles)} active roles"
        )
    template = _load_template(runtime_root)
    base_branch = _base_branch(root)

    context = context_snapshot(roster, root if source_root is None else source_root)
    index = json.loads(context.index)
    bodies = {path: content.decode("utf-8") for path, content in context.files}
    if index["squad_goal"]["status"] != "included":
        raise ExportError(f"no readable squad goal at {roster.squad_goal_ref}; run squad-onboard")
    role_goals: dict[str, str] = {}
    statuses = {entry["role_id"]: entry for entry in index["role_goals"]}
    for role in roles:
        entry = statuses[role.id]
        if entry["status"] != "included":
            raise ExportError(
                f"role {role.id} has no readable role goal ({entry['status']}); run squad-role"
            )
        role_goals[role.id] = bodies[entry["snapshot"]]
    goal = bodies[index["squad_goal"]["snapshot"]]

    active = [role.id for role in roles]
    inactive = [role.id for role in roster.roles if role.id not in active]
    consumers: dict[str, tuple[str, ...]] = {}
    warnings: list[HandoffWarning] = []
    for role in roles:
        consumers[role.id], problems = _hand_offs(role_goals[role.id], role.id, active, inactive)
        warnings.extend(
            HandoffWarning(
                role=role.id, role_goal=statuses[role.id]["source"], line=line, problem=problem
            )
            for line, problem in problems
        )
    producers = {
        role.id: tuple(other for other in active if role.id in consumers[other]) for role in roles
    }
    stages = _stages(roles, producers, selected)
    stage_of = {
        role_id: number for number, stage in enumerate(stages, start=1) for role_id in stage
    }

    desired: dict[str, bytes] = {}
    for role in roles:
        desired[_spec_path(role.id)] = _render_spec(
            template,
            role=role,
            goal=goal,
            role_goal=role_goals[role.id],
            producers=producers[role.id],
            root=root,
            base_branch=base_branch,
        )
    commands = _commands(
        manifest=manifest,
        roles=roles,
        stages=stages,
        producers=producers,
        agent=selected,
        root=root,
        runtime_root=runtime_root,
        base_branch=base_branch,
        goal_ref=roster.squad_goal_ref,
    )
    enforcement = {
        "worktree_isolation": _WORKTREE_ISOLATION,
        "file_ownership": _FILE_OWNERSHIP[selected],
        "plan_before_act": _PLAN_BEFORE_ACT,
        "five_seat_cap": _SEAT_CAP,
        "stage_order": _STAGE_ORDER,
    }
    if selected is Provider.CODEX:
        enforcement["sequential_codex_mutation"] = _CODEX_SEQUENTIAL
    dispatch: dict[str, object] = {
        "schema_version": 1,
        "kind": _LEDGER_KIND,
        "squad": {"id": manifest.squad.id, "name": manifest.squad.name},
        "agent": selected.value,
        "project_root": str(root),
        "base_branch": base_branch,
        "stages": [
            {"stage": number, "roles": list(stage)} for number, stage in enumerate(stages, 1)
        ],
        "roles": [
            {
                "id": role.id,
                "stage": stage_of[role.id],
                "worktree": _worktree(role.id),
                "spec_file": _spec_path(role.id),
                "producers": list(producers[role.id]),
                "consumers": list(consumers[role.id]),
                "mutating": is_mutating(role),
            }
            for role in roles
        ],
        "enforcement": {
            name: {"label": label, "detail": detail}
            for name, (label, detail) in enforcement.items()
        },
        "omitted_from_prompts": list(_OMITTED),
        "warnings": [item.to_dict() for item in warnings],
        "commands": commands,
    }
    desired[_GUIDE] = _render_guide(dispatch, selected)
    desired[_IGNORE] = _IGNORE_BODY
    dispatch["files"] = {path: sha256_bytes(content) for path, content in sorted(desired.items())}
    desired[_LEDGER] = pretty_json(dispatch).encode()  # type: ignore[arg-type]

    owned, ledger_state = _load_ledger(root)
    writes: dict[str, bytes] = {}
    deletes: list[str] = []
    preconditions: dict[str, PathState] = {_LEDGER: ledger_state}
    for path, content in sorted(desired.items()):
        state = ledger_state if path == _LEDGER else capture_state(root, path)
        preconditions[path] = state
        if path != _LEDGER and state.kind == "file":
            if path not in owned:
                raise ExportError(f"unowned file collision at {path}")
            if state.sha256 != owned[path]:
                raise ExportError(f"dispatch plan file was modified and cannot be replaced: {path}")
        if state.sha256 != sha256_bytes(content):
            writes[path] = content
    for path, digest in sorted(owned.items()):
        if path in desired:
            continue
        state = capture_state(root, path)
        preconditions[path] = state
        if state.kind == "missing":
            continue
        if state.sha256 != digest:
            raise ExportError(f"dispatch plan file was modified and cannot be deleted: {path}")
        deletes.append(path)

    plan = build_export_plan(
        manifest=manifest,
        target_root=str(root),
        source_sha256=source_hash_from_hashes(
            manifest,
            roster,
            {path: sha256_bytes(content) for path, content in desired.items()},
            None,
        ),
        writes=writes,
        deletes=deletes,
    )
    return PreparedDispatch(
        plan=plan,
        writes=tuple(PreparedWrite(path=path, content=writes[path]) for path in sorted(writes)),
        preconditions=tuple(preconditions[path] for path in sorted(preconditions)),
        warnings=tuple(warnings),
    )


def apply_orca_dispatch(prepared: PreparedDispatch, *, confirmed_plan_id: str) -> ApplyResult:
    """Write only the exact confirmed dispatch plan, with rollback on any failure."""

    rebuilt = build_export_plan(
        manifest=prepared.plan.manifest,
        target_root=prepared.plan.target_root,
        source_sha256=prepared.plan.source_sha256,
        writes=prepared.write_map(),
        deletes=(item.path for item in prepared.plan.deletes),
    )
    if rebuilt != prepared.plan:
        raise ExportError("prepared dispatch bytes do not match the confirmed plan")
    if not hmac.compare_digest(confirmed_plan_id, prepared.plan.plan_id):
        raise ExportError("confirmed plan ID does not match the prepared Orca dispatch plan")
    root = target_path(Destination.PROJECT, Path(prepared.plan.target_root), None)
    assert root is not None
    reject_abandoned_transactions(root)
    assert_preconditions(root, prepared.preconditions)
    writes = prepared.write_map()
    deletes = tuple(item.path for item in prepared.plan.deletes)
    atomic_apply(root, writes, deletes, set(), None)
    return ApplyResult(
        plan_id=prepared.plan.plan_id,
        written=tuple(sorted(writes)),
        deleted=tuple(sorted(deletes)),
    )
