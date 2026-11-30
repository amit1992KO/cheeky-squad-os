"""The Orca dispatch plan: a reviewable artifact, generated under plan-ID confirmation.

Orca is a dispatch layer, not a provider (docs/adr/0006-orca-as-dispatch-plan.md).
These tests drive the public seam only: ``plan_orca_dispatch``/``apply_orca_dispatch``
and the ``squad-export orca-dispatch`` CLI verb.

The expected write set for the canonical two-role fixture is checked in under
``tests/fixtures/orca/expected/``. The role specs reuse the squad-spawn prompt template
verbatim, so that golden moves when the template in ``skills/squad-spawn/SKILL.md``
changes. That is the reuse working: review the diff, then update the golden.
"""

from __future__ import annotations

import hashlib
import json
import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

from squad_portability.cli import run_cli
from squad_portability.contracts import Provider, Role, SquadManifest
from squad_portability.errors import ContractError, ExportError
from squad_portability.migration import load_roster
from squad_portability.orca import (
    DISPATCH_DIR,
    apply_orca_dispatch,
    plan_orca_dispatch,
)

ROOT = Path(__file__).parents[2]
PORTABLE = ROOT / "tests" / "fixtures" / "portable"
ORCA_FIXTURE = ROOT / "tests" / "fixtures" / "orca"
EXPECTED = ORCA_FIXTURE / "expected"
SPAWN = ROOT / "skills" / "squad-spawn" / "scripts" / "spawn.sh"


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def _project(tmp_path: Path, *, name: str = "project", branch: str = "main") -> Path:
    root = tmp_path / name
    shutil.copytree(ORCA_FIXTURE / "project", root)
    shutil.copy(PORTABLE / "manifest-v2.json", root / ".squad" / "manifest.json")
    shutil.copy(PORTABLE / "roster-v2.json", root / ".squad" / "roster.json")
    _git(root, "init", "-q", "-b", branch)
    return root.resolve()


def _manifest(root: Path) -> SquadManifest:
    return SquadManifest.from_dict(json.loads((root / ".squad" / "manifest.json").read_text()))


def _roster_dict(root: Path) -> dict:
    return json.loads((root / ".squad" / "roster.json").read_text())


def _save_roster(root: Path, roster: dict) -> None:
    (root / ".squad" / "roster.json").write_text(json.dumps(roster, indent=2) + "\n")


def _plan(root: Path, **kwargs: object):
    return plan_orca_dispatch(
        manifest=_manifest(root),
        roster=load_roster(_roster_dict(root)),
        target_root=root,
        runtime_root=ROOT,
        **kwargs,
    )


def _dispatch(prepared) -> dict:
    return json.loads(prepared.write_map()[f"{DISPATCH_DIR}/dispatch.json"])


def _normalized(content: bytes, root: Path) -> str:
    return (
        content.decode()
        .replace(shlex.quote(str(root)), "<PROJECT_ROOT>")
        .replace(str(root), "<PROJECT_ROOT>")
        .replace(shlex.quote(str(ROOT)), "<RUNTIME_ROOT>")
        .replace(str(ROOT), "<RUNTIME_ROOT>")
    )


IGNORE_FILE = (
    "# Managed by squad-os. This plan holds absolute paths from one machine;\n"
    "# regenerate it with `squad-export orca-dispatch` instead of committing it.\n"
    "*\n"
)


def test_an_applied_plan_is_ignored_by_git(tmp_path: Path) -> None:
    root = _project(tmp_path)
    prepared = _plan(root)
    apply_orca_dispatch(prepared, confirmed_plan_id=prepared.plan.plan_id)

    status = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert DISPATCH_DIR not in status
    assert str(root) in (root / DISPATCH_DIR / "DISPATCH.md").read_text()


def test_canonical_two_role_plan_matches_the_checked_in_golden(tmp_path: Path) -> None:
    root = _project(tmp_path)

    writes = _plan(root).write_map()

    expected = {
        f"{DISPATCH_DIR}/{path.relative_to(EXPECTED).as_posix()}": path.read_text()
        for path in sorted(EXPECTED.rglob("*"))
        if path.is_file()
    }
    # Kept as a literal: a real .gitignore in the fixture directory would ignore the
    # fixtures themselves.
    expected[f"{DISPATCH_DIR}/.gitignore"] = IGNORE_FILE
    assert sorted(writes) == sorted(expected)
    for path, content in writes.items():
        # dispatch.json carries content hashes of the files whose text depends on
        # the project root, so it is compared structurally below instead.
        if path.endswith("dispatch.json"):
            continue
        assert _normalized(content, root) == expected[path], path

    plan = json.loads(_normalized(writes[f"{DISPATCH_DIR}/dispatch.json"], root))
    golden = json.loads(expected[f"{DISPATCH_DIR}/dispatch.json"])
    plan.pop("files")
    golden.pop("files")
    assert plan == golden


def test_plan_starts_each_active_role_as_a_worker_in_its_own_worktree(tmp_path: Path) -> None:
    root = _project(tmp_path)

    dispatch = _dispatch(_plan(root))

    assert dispatch["agent"] == "claude"
    assert dispatch["base_branch"] == "main"
    assert [stage["roles"] for stage in dispatch["stages"]] == [
        ["evidence-reader"],
        ["report-writer"],
    ]
    by_id = {role["id"]: role for role in dispatch["roles"]}
    assert by_id["evidence-reader"]["worktree"] == "squad-evidence-reader"
    assert by_id["report-writer"]["producers"] == ["evidence-reader"]
    assert by_id["evidence-reader"]["consumers"] == ["report-writer"]


def test_every_role_spec_is_self_contained(tmp_path: Path) -> None:
    root = _project(tmp_path)

    spec = _plan(root).write_map()[f"{DISPATCH_DIR}/specs/worker-report-writer.md"].decode()

    goal = (root / ".squad" / "goal.md").read_text()
    role_goal = (root / ".squad" / "role-goal-report-writer.md").read_text()
    assert goal in spec
    assert role_goal in spec
    assert "- reports/final/**" in spec
    assert "# Step 0 — publish your engagement record (hard rule #11)" in spec
    assert ".squad/role-comm-report-writer--<consumer>.md" in spec
    # A worktree checkout may lack untracked onboarded skills: absolute paths only.
    skill = root / ".squad/skills/report-writer/citation-formatter/SKILL.md"
    assert f"citation-formatter — knowledge — {skill} — " in spec


def test_specs_reuse_the_squad_spawn_template_text_verbatim(tmp_path: Path) -> None:
    root = _project(tmp_path)
    skill = (ROOT / "skills" / "squad-spawn" / "SKILL.md").read_text()
    template = skill.split("## Build the spawn prompt (per role)", 1)[1].split("```", 2)[1]
    step0 = template.split("# Step 0", 1)[1].split("# Your stop conditions", 1)[0]
    closing = template[template.index("Read .squad/goal.md and") :].rstrip()

    spec = _plan(root).write_map()[f"{DISPATCH_DIR}/specs/worker-evidence-reader.md"].decode()

    assert ("# Step 0" + step0).replace("<role.name>", "evidence-reader") in spec
    assert closing.replace("<role.name>", "evidence-reader") in spec


def test_a_missing_template_section_fails_closed(tmp_path: Path) -> None:
    root = _project(tmp_path)
    runtime = tmp_path / "runtime"
    (runtime / "skills" / "squad-spawn").mkdir(parents=True)
    (runtime / "skills" / "squad-spawn" / "SKILL.md").write_text("# squad-spawn\n")

    with pytest.raises(ExportError, match="squad-spawn"):
        plan_orca_dispatch(
            manifest=_manifest(root),
            roster=load_roster(_roster_dict(root)),
            target_root=root,
            runtime_root=runtime,
        )


def test_inactive_roles_are_not_dispatched(tmp_path: Path) -> None:
    root = _project(tmp_path)
    roster = _roster_dict(root)
    roster["roles"][1]["active"] = False
    _save_roster(root, roster)

    prepared = _plan(root)

    assert f"{DISPATCH_DIR}/specs/worker-report-writer.md" not in prepared.write_map()
    dispatch = _dispatch(prepared)
    assert [role["id"] for role in dispatch["roles"]] == ["evidence-reader"]
    assert "report-writer" not in json.dumps(dispatch["commands"])


def test_a_producer_precedes_its_consumer_whatever_the_roster_order(tmp_path: Path) -> None:
    root = _project(tmp_path)
    roster = _roster_dict(root)
    roster["roles"].reverse()
    _save_roster(root, roster)

    dispatch = _dispatch(_plan(root))

    assert [stage["roles"] for stage in dispatch["stages"]] == [
        ["evidence-reader"],
        ["report-writer"],
    ]
    starts = [
        command["role"] for command in dispatch["commands"] if command["kind"] == "start-worker"
    ]
    assert starts == ["evidence-reader", "report-writer"]


def test_roles_without_a_declared_hand_off_share_one_stage(tmp_path: Path) -> None:
    root = _project(tmp_path)
    goal = root / ".squad" / "role-goal-evidence-reader.md"
    goal.write_text(goal.read_text().replace("- report-writer: the cited", "- user: the cited"))

    dispatch = _dispatch(_plan(root))

    assert [stage["roles"] for stage in dispatch["stages"]] == [
        ["evidence-reader", "report-writer"]
    ]


READER_GOAL = ".squad/role-goal-evidence-reader.md"
READER_HAND_OFF = "- report-writer: the cited findings in `reports/evidence/findings.md`"


def _edit_reader_goal(root: Path, old: str, new: str) -> None:
    goal = root / READER_GOAL
    text = goal.read_text()
    assert old in text
    goal.write_text(text.replace(old, new))


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (READER_HAND_OFF, "- The **report-writer** consumes the cited findings"),
        (READER_HAND_OFF, "- **report-writer** — the cited findings"),
        (READER_HAND_OFF, "- `report-writer` reads `reports/evidence/findings.md`"),
        (READER_HAND_OFF, "* _report-writer_ builds the final report from them"),
        (READER_HAND_OFF, "1. Findings go to Report-Writer, who cites them."),
        (READER_HAND_OFF, "The findings go to the report-writer role."),
        ("## Hand-offs\n", "## Hand-offs (outputs)\n"),
        ("## Hand-offs\n", "## Handoffs\n"),
        ("## Hand-offs\n", "### Hand-offs:\n"),
    ],
)
def test_a_prose_hand_off_orders_the_consumer_after_its_producer(
    tmp_path: Path, old: str, new: str
) -> None:
    # Running a consumer beside its producer is the dangerous direction: it starts
    # before the producer's deliverables are merged. The bullet shape must not matter.
    root = _project(tmp_path)
    _edit_reader_goal(root, old, new)

    prepared = _plan(root)
    dispatch = _dispatch(prepared)

    assert [stage["roles"] for stage in dispatch["stages"]] == [
        ["evidence-reader"],
        ["report-writer"],
    ]
    assert dispatch["warnings"] == []
    assert prepared.warnings == ()


def test_a_role_id_inside_a_longer_name_is_not_a_hand_off(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _edit_reader_goal(root, READER_HAND_OFF, "- report-writer-2: a role this squad lacks")

    dispatch = _dispatch(_plan(root))

    assert [stage["roles"] for stage in dispatch["stages"]] == [
        ["evidence-reader", "report-writer"]
    ]
    assert "`report-writer-2`" in dispatch["warnings"][0]["problem"]


def _warnings_everywhere(
    root: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> list[dict]:
    """The plan's warnings, checked to be identical in every place a person looks."""

    prepared = _plan(root)
    warnings = [item.to_dict() for item in prepared.warnings]
    writes = prepared.write_map()
    assert _dispatch(prepared)["warnings"] == warnings
    guide = writes[f"{DISPATCH_DIR}/DISPATCH.md"].decode()
    top = guide.split("## Stages", 1)[0]
    assert "## Warnings" in top
    for item in warnings:
        assert item["problem"] in top
        assert item["line"] in top
    plan_file = tmp_path / "preview.json"
    assert _cli(root, "--plan-file", str(plan_file)) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["warnings"] == warnings
    for item in warnings:
        assert item["problem"] in captured.err
    # A plan with warnings can still be applied: a note with no consumer is legitimate.
    plan_id = json.loads(captured.out)["plan_id"]
    assert _cli(root, "--plan-file", str(plan_file), "--confirm-plan-id", plan_id) == 0
    assert (root / DISPATCH_DIR / "DISPATCH.md").is_file()
    return warnings


@pytest.mark.parametrize(
    ("new", "problem"),
    [
        ("- the report writer: the cited findings", "names no active role"),
        ("- reviewer: the cited findings", "`reviewer`, which is not a role in the roster"),
        ("- evidence-reader: my own notes", "names only this role"),
    ],
)
def test_a_hand_off_line_that_orders_nothing_is_a_warning_everywhere(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], new: str, problem: str
) -> None:
    root = _project(tmp_path)
    _edit_reader_goal(root, READER_HAND_OFF, new)

    warnings = _warnings_everywhere(root, capsys, tmp_path)

    assert warnings == [
        {
            "role": "evidence-reader",
            "role_goal": READER_GOAL,
            "line": new,
            "problem": warnings[0]["problem"],
        }
    ]
    assert problem in warnings[0]["problem"]


def test_a_hand_off_to_an_inactive_role_is_a_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path)
    roster = _roster_dict(root)
    roster["roles"][1]["active"] = False
    _save_roster(root, roster)

    warnings = _warnings_everywhere(root, capsys, tmp_path)

    assert [item["line"] for item in warnings] == [READER_HAND_OFF]
    assert "inactive role `report-writer`" in warnings[0]["problem"]


def test_a_role_goal_without_a_hand_off_section_is_a_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path)
    _edit_reader_goal(root, "## Hand-offs\n", "## Consumers\n")

    warnings = _warnings_everywhere(root, capsys, tmp_path)

    assert [(item["role"], item["line"]) for item in warnings] == [("evidence-reader", "")]
    assert "no hand-off section" in warnings[0]["problem"]


def test_user_and_none_end_a_chain_without_a_warning(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _edit_reader_goal(root, READER_HAND_OFF, "- none\n- **User**: a summary")

    prepared = _plan(root)

    assert prepared.warnings == ()
    guide = prepared.write_map()[f"{DISPATCH_DIR}/DISPATCH.md"].decode()
    assert "## Warnings" not in guide


def test_codex_workers_never_mutate_in_parallel(tmp_path: Path) -> None:
    root = _project(tmp_path)
    for goal in (root / ".squad").glob("role-goal-*.md"):
        goal.write_text(goal.read_text().replace("- report-writer:", "- user:"))
    roster = _roster_dict(root)
    roster["roles"][0]["capabilities"].append("filesystem.write")
    _save_roster(root, roster)

    dispatch = _dispatch(_plan(root, agent=Provider.CODEX))

    assert [stage["roles"] for stage in dispatch["stages"]] == [
        ["evidence-reader"],
        ["report-writer"],
    ]
    assert dispatch["agent"] == "codex"


def test_a_hand_off_cycle_is_rejected(tmp_path: Path) -> None:
    root = _project(tmp_path)
    goal = root / ".squad" / "role-goal-report-writer.md"
    goal.write_text(goal.read_text().replace("- user: the final report", "- evidence-reader: x"))

    with pytest.raises(ExportError, match="cycle"):
        _plan(root)


def test_more_than_five_active_roles_are_refused(tmp_path: Path) -> None:
    root = _project(tmp_path)
    roster = _roster_dict(root)
    template = roster["roles"][0]
    roster["roles"] = [
        {**template, "id": f"reader-{index}", "goal_ref": f".squad/role-goal-reader-{index}.md"}
        for index in range(6)
    ]
    for index in range(6):
        shutil.copy(
            root / ".squad" / "role-goal-report-writer.md",
            root / ".squad" / f"role-goal-reader-{index}.md",
        )
    _save_roster(root, roster)

    with pytest.raises(ExportError, match="at most 5"):
        _plan(root)


def test_the_agent_must_be_a_selected_provider(tmp_path: Path) -> None:
    root = _project(tmp_path)
    manifest = json.loads((root / ".squad" / "manifest.json").read_text())
    manifest["providers"] = ["claude"]
    (root / ".squad" / "manifest.json").write_text(json.dumps(manifest))

    with pytest.raises(ExportError, match="codex"):
        _plan(root, agent=Provider.CODEX)


def test_a_role_without_its_goal_file_is_refused(tmp_path: Path) -> None:
    root = _project(tmp_path)
    (root / ".squad" / "role-goal-report-writer.md").unlink()

    with pytest.raises(ExportError, match="report-writer"):
        _plan(root)


def test_a_detached_head_is_refused(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _git(
        root,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@e",
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "x",
    )
    _git(root, "checkout", "-q", "--detach")

    with pytest.raises(ExportError, match="branch"):
        _plan(root)


def test_the_roster_schema_rejects_a_shell_significant_role_id() -> None:
    with pytest.raises(ContractError, match="kebab-case"):
        Role.from_dict(
            {
                "id": "x;touch pwned",
                "purpose": "p",
                "description": "d",
                "file_ownership": {"include": ["a/**"]},
                "capabilities": ["filesystem.read"],
                "reasoning": {"profile": "fast"},
            },
            "role",
        )


_LOOKUP = re.compile(
    r"\$\(orca worktree show --worktree name:squad-[a-z0-9-]+ --json "
    r"\| jq -r \.result\.worktree\.(?:path|branch)\)"
)
_BARE_SAFE = re.compile(r"[A-Za-z0-9_@%+=:,./-]+")


def _assert_only_lookups_expand(line: str) -> None:
    """Every character bash could expand is single-quoted, except worktree lookups.

    shlex alone cannot tell ``'$(x)'`` from ``"$(x)"``; bash runs only the second.
    So this walks the quoting: single-quoted text is inert; double-quoted text must be
    a worktree lookup (role IDs are kebab-case by contract) or hold nothing bash
    expands; bare text may hold only shlex.quote's safe characters and the operators
    the plan uses as whole words.
    """

    bare: list[str] = []
    index = 0
    while index < len(line):
        char = line[index]
        if char in "'\"":
            end = line.index(char, index + 1)
            quoted = line[index + 1 : end]
            if char == '"':
                assert _LOOKUP.fullmatch(quoted) or not set(quoted) & set("$`\\!"), line
            bare.append(" ")
            index = end + 1
            continue
        bare.append(char)
        index += 1
    spaced = "".join(bare)
    for operator in ("&&", "|", ";", ">"):
        spaced = spaced.replace(operator, " ")
    for word in spaced.split():
        assert word in {"{", "}"} or _BARE_SAFE.fullmatch(word), (word, line)


def _argvs(line: str) -> list[list[str]]:
    """The simple commands on one line, each as the argument vector shlex parses."""

    lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    commands: list[list[str]] = [[]]
    for token in lexer:
        if token in {"|", "&&", ";"}:
            commands.append([])
        elif token not in {"{", "}"}:
            commands[-1].append(token)
    return [argv for argv in commands if argv]


def _lookup(role: str, field: str) -> str:
    return (
        f"$(orca worktree show --worktree name:squad-{role} --json "
        f"| jq -r .result.worktree.{field})"
    )


def test_every_guide_command_parses_to_its_intended_argv_with_hostile_names(
    tmp_path: Path,
) -> None:
    # Contract-valid but hostile: Git admits `$`, `;`, quotes and parentheses in a
    # branch name, a directory admits nearly anything (here also a leading dash and
    # glob characters), and a squad name and an ownership glob are free text. Every
    # command line a person pastes from DISPATCH.md must parse to exactly the argument
    # vector intended, with no extra words, and run only orca, git or bash on the two
    # shipped scripts (plus cd, cat on a spec, and jq inside a worktree lookup).
    # Nothing here executes a generated line.
    hostile = '-n [x]* it\'s a $(touch PWNED) `id` "q" dir'
    branch = "feat/$(touch${IFS}PWNED);`touch${IFS}PWNED`'q'\"x\""
    root = _project(tmp_path, name=hostile, branch=branch)
    runtime = tmp_path / f"runtime {hostile}"
    (runtime / "skills" / "squad-spawn").mkdir(parents=True)
    shutil.copy(ROOT / "skills" / "squad-spawn" / "SKILL.md", runtime / "skills" / "squad-spawn")
    manifest = json.loads((root / ".squad" / "manifest.json").read_text())
    manifest["squad"]["name"] = "-rf * $(touch PWNED) `id` 'q' \"x\""
    (root / ".squad" / "manifest.json").write_text(json.dumps(manifest))
    roster = _roster_dict(root)
    roster["roles"][0]["file_ownership"]["include"] = ["reports/$(touch PWNED)/`id`/**"]
    _save_roster(root, roster)

    prepared = plan_orca_dispatch(
        manifest=_manifest(root),
        roster=load_roster(roster),
        target_root=root,
        runtime_root=runtime,
    )
    dispatch = _dispatch(prepared)
    guide = prepared.write_map()[f"{DISPATCH_DIR}/DISPATCH.md"].decode()
    lines = [
        line
        for block in re.findall(r"^```sh\n(.*?)\n```$", guide, flags=re.DOTALL | re.MULTILINE)
        for line in block.splitlines()
    ]
    assert lines == [command["shell"] for command in dispatch["commands"]]

    spawn = str(runtime / "skills/squad-spawn/scripts/spawn.sh")
    squad = manifest["squad"]

    def start(role: str, spec: str) -> list[str]:
        return [
            "orca",
            "orchestration",
            "worker-start",
            "--environment",
            "local",
            "--spec-file",
            spec,
            "--worktree",
            "new-child",
            "--name",
            f"squad-{role}",
            "--display-name",
            f"squad-{role}",
            "--base-branch",
            branch,
            "--agent",
            "claude",
            "--task-title",
            f"squad {role}",
        ]

    stages = {item["stage"]: item["roles"] for item in dispatch["stages"]}
    producers = {item["id"]: item["producers"] for item in dispatch["roles"]}
    expected = {
        "enter-project": lambda _: [["cd", str(root)]],
        "check-agent": lambda _: [["orca", "agent", "installed", "--json"]],
        "provision": lambda _: [
            [
                "bash",
                str(runtime / "skills/squad-env/scripts/provision.sh"),
                ".squad/roster.json",
                ".squad/goal.md",
            ]
        ],
        "create-run": lambda _: [
            [
                "orca",
                "orchestration",
                "run-create",
                "--environment",
                "local",
                "--objective",
                f"Squad OS squad {squad['name']} ({squad['id']})",
            ]
        ],
        "start-worker": lambda command: (
            [
                ["bash", spawn, "handoffs", command["role"], ">", "/dev/null"],
                ["cat", f"{DISPATCH_DIR}/specs/worker-{command['role']}.md"],
                ["bash", spawn, "handoffs", command["role"]],
                start(command["role"], "-"),
            ]
            if producers[command["role"]]
            else [start(command["role"], f"{DISPATCH_DIR}/specs/worker-{command['role']}.md")]
        ),
        "check-stage": lambda _: [["orca", "orchestration", "task-list", "--environment", "local"]],
        "collect": lambda command: [
            ["bash", spawn, "collect", ".squad/roster.json"]
            + [
                word
                for role in stages[command["stage"]]
                for word in ("--from", f"{role}={_lookup(role, 'path')}")
            ]
        ],
        "merge": lambda command: [
            ["git", "merge", "--no-ff", "--", _lookup(command["role"], "branch")]
        ],
    }

    programs: set[str] = set()
    for command in dispatch["commands"]:
        line = command["shell"]
        _assert_only_lookups_expand(line)
        argvs = _argvs(line)
        assert argvs == expected[command["kind"]](command), line
        for argv in argvs:
            programs.add(argv[0])
            for word in argv:
                for lookup in _LOOKUP.findall(word):
                    role = lookup.split("name:squad-", 1)[1].split(" ", 1)[0]
                    field = lookup.rsplit(".", 1)[1].rstrip(")")
                    assert _argvs(lookup[2:-1]) == [
                        ["orca", "worktree", "show", "--worktree", f"name:squad-{role}", "--json"],
                        ["jq", "-r", f".result.worktree.{field}"],
                    ]
    assert programs == {"cd", "orca", "bash", "cat", "git"}
    assert {"collect", "merge", "start-worker"} <= {item["kind"] for item in dispatch["commands"]}
    assert "reports/$(touch PWNED)" not in json.dumps(dispatch["commands"])
    assert not list(tmp_path.rglob("PWNED"))


def test_nothing_is_written_before_confirmation(tmp_path: Path) -> None:
    root = _project(tmp_path)

    prepared = _plan(root)
    with pytest.raises(ExportError, match="plan ID"):
        apply_orca_dispatch(prepared, confirmed_plan_id="0" * 64)

    assert not (root / ".squad" / "dispatch").exists()
    assert prepared.plan.writes


def test_apply_writes_exactly_the_planned_files(tmp_path: Path) -> None:
    root = _project(tmp_path)
    prepared = _plan(root)

    result = apply_orca_dispatch(prepared, confirmed_plan_id=prepared.plan.plan_id)

    written = sorted(
        path.relative_to(root).as_posix()
        for path in (root / ".squad" / "dispatch").rglob("*")
        if path.is_file()
    )
    assert written == sorted(item.path for item in prepared.plan.writes)
    assert list(result.written) == written
    assert _plan(root).plan.writes == ()


def test_re_planning_replaces_owned_files_and_removes_a_dropped_role(tmp_path: Path) -> None:
    root = _project(tmp_path)
    first = _plan(root)
    apply_orca_dispatch(first, confirmed_plan_id=first.plan.plan_id)
    roster = _roster_dict(root)
    roster["roles"][1]["active"] = False
    _save_roster(root, roster)

    second = _plan(root)
    apply_orca_dispatch(second, confirmed_plan_id=second.plan.plan_id)

    assert [item.path for item in second.plan.deletes] == [
        f"{DISPATCH_DIR}/specs/worker-report-writer.md"
    ]
    assert not (root / DISPATCH_DIR / "specs" / "worker-report-writer.md").exists()


def test_an_unowned_or_edited_file_in_the_plan_directory_fails_closed(tmp_path: Path) -> None:
    root = _project(tmp_path)
    target = root / DISPATCH_DIR / "DISPATCH.md"
    target.parent.mkdir(parents=True)
    target.write_text("someone else's notes\n")

    with pytest.raises(ExportError, match="collision"):
        _plan(root)

    target.unlink()
    prepared = _plan(root)
    apply_orca_dispatch(prepared, confirmed_plan_id=prepared.plan.plan_id)
    target.write_text("edited after apply\n")

    with pytest.raises(ExportError, match="modified"):
        _plan(root)


@pytest.mark.parametrize(
    "path",
    [
        "NOTES.md",
        "specs/notes.md",
        "specs/worker-Bad_Role.md",
        "specs/worker-report-writer.md.bak",
        "specs/extra/worker-report-writer.md",
        "dispatch.json",
    ],
)
def test_a_forged_ledger_cannot_make_a_re_plan_delete_a_human_file(
    tmp_path: Path, path: str
) -> None:
    # dispatch.json is read back from disk, so it is untrusted. The directory's
    # .gitignore is `*`: a file the plan deletes there cannot be recovered from Git.
    root = _project(tmp_path)
    prepared = _plan(root)
    apply_orca_dispatch(prepared, confirmed_plan_id=prepared.plan.plan_id)
    ledger_path = root / DISPATCH_DIR / "dispatch.json"
    human_file = root / DISPATCH_DIR / path
    if path != "dispatch.json":
        human_file.parent.mkdir(parents=True, exist_ok=True)
        human_file.write_text("a human's notes\n")
    ledger = json.loads(ledger_path.read_text())
    ledger["files"][f"{DISPATCH_DIR}/{path}"] = hashlib.sha256(human_file.read_bytes()).hexdigest()
    ledger_path.write_text(json.dumps(ledger))

    with pytest.raises(ExportError, match="ledger"):
        _plan(root)

    assert human_file.is_file()


def _cli(root: Path, *extra: str) -> int:
    return run_cli(
        [
            "orca-dispatch",
            "--manifest",
            str(root / ".squad" / "manifest.json"),
            "--roster",
            str(root / ".squad" / "roster.json"),
            "--target",
            str(root),
            "--runtime-root",
            str(ROOT),
            *extra,
        ]
    )


def test_cli_previews_then_applies_only_the_confirmed_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path)
    plan_file = tmp_path / "plan.json"

    assert _cli(root, "--plan-file", str(plan_file)) == 0
    plan = json.loads(capsys.readouterr().out)
    assert not (root / ".squad" / "dispatch").exists()

    assert _cli(root, "--plan-file", str(plan_file), "--confirm-plan-id", plan["plan_id"]) == 0
    assert (root / DISPATCH_DIR / "DISPATCH.md").is_file()


def test_cli_rejects_the_plan_when_the_roster_changes_before_apply(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path)
    plan_file = tmp_path / "plan.json"
    assert _cli(root, "--plan-file", str(plan_file)) == 0
    plan_id = json.loads(capsys.readouterr().out)["plan_id"]
    roster = _roster_dict(root)
    roster["roles"][0]["purpose"] = "Read source material and produce uncited findings"
    _save_roster(root, roster)

    status = _cli(root, "--plan-file", str(plan_file), "--confirm-plan-id", plan_id)

    assert status == 2
    assert "does not match" in capsys.readouterr().err
    assert not (root / ".squad" / "dispatch").exists()


def test_cli_apply_requires_the_reviewed_plan_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path)

    assert _cli(root, "--confirm-plan-id", "0" * 64) == 2
    assert "--plan-file" in capsys.readouterr().err


def test_a_worker_agent_orca_cannot_launch_is_refused(tmp_path: Path) -> None:
    # Orca starts Claude Code or Codex sessions. Hermes Agent and OpenClaw are export
    # targets, not Orca worker agents, and a manifest that selects only those has no
    # runtime owner to default to.
    root = _project(tmp_path)
    raw = json.loads((root / ".squad" / "manifest.json").read_text())
    raw.update(providers=["claude", "hermes"], runtime_owner="claude")
    (root / ".squad" / "manifest.json").write_text(json.dumps(raw))
    with pytest.raises(ExportError, match="Orca workers run claude or codex"):
        _plan(root, agent=Provider.HERMES)

    raw.update(providers=["hermes"], runtime_owner="none")
    (root / ".squad" / "manifest.json").write_text(json.dumps(raw))
    with pytest.raises(ExportError, match="Orca workers run claude or codex"):
        _plan(root)
