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
import os
import shlex
import shutil
import stat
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


def _stub_orca(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "orca"
    stub.write_text(
        '#!/bin/sh\nfor arg in "$@"; do printf "%s\\0" "$arg"; done >> "$ORCA_ARGV_LOG"\n'
        'printf "\\n" >> "$ORCA_ARGV_LOG"\n'
    )
    stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
    return bin_dir


def test_hostile_paths_and_branch_names_cannot_break_out_of_a_command(tmp_path: Path) -> None:
    # Git admits `$`, `;`, quotes and parentheses in a branch name, a directory name
    # admits nearly anything, and an ownership glob is free text. None may escape.
    branch = "feat/$(touch${IFS}PWNED);`touch${IFS}PWNED`'q'\"x\""
    root = _project(tmp_path, name="it's a $(touch PWNED) dir", branch=branch)
    roster = _roster_dict(root)
    roster["roles"][0]["file_ownership"]["include"] = ["reports/$(touch PWNED)/`id`/**"]
    _save_roster(root, roster)
    prepared = _plan(root)
    apply_orca_dispatch(prepared, confirmed_plan_id=prepared.plan.plan_id)
    dispatch = _dispatch(prepared)
    log = tmp_path / "argv.log"
    env = {**os.environ, "PATH": f"{_stub_orca(tmp_path)}:{os.environ['PATH']}"}
    env["ORCA_ARGV_LOG"] = str(log)

    for command in dispatch["commands"]:
        if command["kind"] not in {"enter-project", "create-run", "start-worker"}:
            continue
        script = f"{dispatch['commands'][0]['shell']} && {command['shell']}"
        subprocess.run(["bash", "-c", script], cwd=tmp_path, env=env, check=True)

    assert not list(tmp_path.rglob("PWNED"))
    assert "reports/$(touch PWNED)" not in json.dumps(dispatch["commands"])
    calls = [line.split("\0")[:-1] for line in log.read_text().splitlines()]
    starts = [call for call in calls if call[:2] == ["orchestration", "worker-start"]]
    assert len(starts) == 2
    for call in starts:
        assert call[call.index("--base-branch") + 1] == branch
    enter = shlex.split(dispatch["commands"][0]["shell"])
    assert enter == ["cd", str(root)]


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
