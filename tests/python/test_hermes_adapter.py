from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from squad_portability.adapters import HermesAdapter, compile_codex_skills, compile_hermes_skills
from squad_portability.cli import run_cli
from squad_portability.contracts import Destination, Roster, SquadManifest
from squad_portability.errors import ContractError, ExportError
from squad_portability.exporter import (
    apply_export,
    apply_uninstall_export,
    plan_export,
    plan_uninstall_export,
    validate_installed_export,
)
from squad_portability.receipt import ExportReceipt, ReceiptFile

ROOT = Path(__file__).parents[2]
PORTABLE = ROOT / "tests" / "fixtures" / "portable"
HERMES_FIXTURES = ROOT / "tests" / "fixtures" / "providers" / "hermes"
NAMESPACE = "acme-dportability-hdemo"
LEAD = f"{NAMESPACE}-squad-lead"
READER_SEAT = f"{NAMESPACE}-seat-evidence-hreader"
WRITER_SEAT = f"{NAMESPACE}-seat-report-hwriter"


def contracts(
    destination: Destination = Destination.PROJECT,
    providers: tuple[str, ...] = ("hermes",),
    runtime_owner: str = "none",
) -> tuple[SquadManifest, Roster]:
    raw = json.loads((PORTABLE / "manifest-v2.json").read_text(encoding="utf-8"))
    raw.update(destination=destination.value, providers=list(providers))
    raw["runtime_owner"] = runtime_owner
    roster = Roster.from_dict(json.loads((PORTABLE / "roster-v2.json").read_text()))
    return SquadManifest.from_dict(raw), roster


def repository(tmp_path: Path) -> Path:
    target = tmp_path / "project"
    target.mkdir()
    subprocess.run(["git", "init", "-q", str(target)], check=True)
    return target


def test_project_skills_match_their_goldens() -> None:
    manifest, roster = contracts()

    skills = compile_hermes_skills(manifest, roster)

    assert set(skills) == {
        f"skills/{READER_SEAT}/SKILL.md",
        f"skills/{WRITER_SEAT}/SKILL.md",
        f"skills/{LEAD}/SKILL.md",
        f"skills/{LEAD}/references/ACTIVATION.md",
    }
    for path, content in skills.items():
        assert content == (HERMES_FIXTURES / path).read_bytes(), path


def test_adapter_mounts_skills_under_hermes_skills() -> None:
    manifest, roster = contracts()

    rendered = HermesAdapter().compile(manifest, roster, {})

    assert set(rendered) == {f".hermes/{path}" for path in compile_hermes_skills(manifest, roster)}


def test_user_skills_read_the_home_snapshot_and_need_no_trust_step() -> None:
    manifest, roster = contracts(Destination.USER)

    skills = compile_hermes_skills(manifest, roster)
    lead = skills[f"skills/{LEAD}/SKILL.md"].decode()
    activation = skills[f"skills/{LEAD}/references/ACTIVATION.md"].decode()

    assert f"${{HOME}}/.squad/squads/{NAMESPACE}/context/index.json" in lead
    assert "~/.hermes/skills/" in activation
    assert "hermes skills trust" not in activation


def test_project_activation_names_the_trust_step_and_no_shared_file_is_written() -> None:
    manifest, roster = contracts()

    rendered = HermesAdapter().compile(manifest, roster, {})
    activation = rendered[f".hermes/skills/{LEAD}/references/ACTIVATION.md"].decode()

    assert "hermes skills trust" in activation
    assert HermesAdapter().activation_notes(manifest).startswith("\n## Hermes Agent\n")
    assert all(path.startswith(f".hermes/skills/{NAMESPACE}-") for path in rendered)


def test_seat_skill_names_never_collide_with_codex_role_skills() -> None:
    # Hermes reads a project's .agents/skills (Codex) in the same tier as
    # .hermes/skills and refuses two different skills sharing a name.
    manifest, roster = contracts(providers=("codex", "hermes"), runtime_owner="codex")

    codex_names = {path.split("/")[1] for path in compile_codex_skills(manifest, roster)}
    hermes_names = {path.split("/")[1] for path in compile_hermes_skills(manifest, roster)}

    assert codex_names
    assert codex_names.isdisjoint(hermes_names)


def test_every_role_is_dispatched_with_its_mode_and_honest_limits() -> None:
    manifest, roster = contracts()

    lead = compile_hermes_skills(manifest, roster)[f"skills/{LEAD}/SKILL.md"].decode()

    assert f"## {NAMESPACE}--evidence-reader (read-only)" in lead
    assert f"## {NAMESPACE}--report-writer (mutating, sequential)" in lead
    assert "`delegate_task`" in lead
    assert "per-role tools and models are not enforced" in lead
    assert "not mechanically enforced" in lead


def test_compiling_without_hermes_selected_fails() -> None:
    manifest, roster = contracts(providers=("codex",), runtime_owner="codex")

    with pytest.raises(ContractError, match="must select hermes"):
        compile_hermes_skills(manifest, roster)


def test_the_plugin_destination_fails_with_the_registry_error(tmp_path: Path) -> None:
    # Hermes packages are Python plugins; a skills-only squad has no package to target.
    manifest, roster = contracts(Destination.PLUGIN)
    target = tmp_path / "portable-plugin"
    target.mkdir()

    assert HermesAdapter().supports(Destination.PLUGIN) is False
    with pytest.raises(ExportError, match="the hermes adapter cannot compile plugin exports"):
        plan_export(manifest=manifest, roster=roster, target_root=target, home=tmp_path / "h")


def test_a_session_export_never_consults_the_adapter() -> None:
    # Like Codex, Hermes compiles nothing for a session: the engine's prompt is the export.
    manifest, roster = contracts(Destination.SESSION)

    prepared = plan_export(manifest=manifest, roster=roster)

    assert HermesAdapter().supports(Destination.SESSION) is False
    assert prepared.plan.writes == ()
    assert prepared.session_prompt is not None


def test_validate_rejects_a_skill_whose_name_does_not_match_its_directory() -> None:
    manifest, roster = contracts()
    rendered = dict(HermesAdapter().compile(manifest, roster, {}))
    path = f".hermes/skills/{READER_SEAT}/SKILL.md"
    rendered[path] = rendered[path].replace(f"name: {READER_SEAT}".encode(), b"name: other")

    with pytest.raises(ExportError, match="does not match its directory"):
        HermesAdapter().validate(manifest, rendered)


def test_project_round_trip_leaves_a_neighbouring_skill_alone(tmp_path: Path) -> None:
    target = repository(tmp_path)
    neighbour = target / ".hermes/skills/house-style/SKILL.md"
    neighbour.parent.mkdir(parents=True)
    neighbour.write_text("---\nname: house-style\ndescription: Ours\n---\n", encoding="utf-8")
    manifest, roster = contracts()
    arguments = {"manifest": manifest, "roster": roster, "target_root": target}

    prepared = plan_export(**arguments)
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)
    validate_installed_export(
        target_root=target, destination=Destination.PROJECT, squad_id=manifest.squad.id
    )
    written = {item.path for item in prepared.plan.writes}

    assert f".hermes/skills/{LEAD}/SKILL.md" in written
    assert plan_export(**arguments).plan.writes == ()

    uninstall = plan_uninstall_export(
        target_root=target, destination=Destination.PROJECT, squad_id=manifest.squad.id
    )
    result = apply_uninstall_export(uninstall, confirmed_plan_id=uninstall.plan.plan_id)

    assert set(result.deleted) == written
    assert result.receipt_retained is False
    assert neighbour.is_file()
    assert [path for path in target.rglob("*") if path.is_file() and ".git" not in path.parts] == [
        neighbour
    ]


def test_user_round_trip_needs_global_confirmation(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    manifest, roster = contracts(Destination.USER)
    prepared = plan_export(manifest=manifest, roster=roster, target_root=home, home=home)

    with pytest.raises(ExportError, match="global-write confirmation"):
        apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id, global_write_confirmed=True)

    assert (home / f".hermes/skills/{LEAD}/SKILL.md").is_file()
    uninstall = plan_uninstall_export(
        target_root=home, destination=Destination.USER, squad_id=manifest.squad.id, home=home
    )
    apply_uninstall_export(
        uninstall, confirmed_plan_id=uninstall.plan.plan_id, global_write_confirmed=True
    )
    assert not any(path.is_file() for path in home.rglob("*"))


@pytest.mark.parametrize(
    "claimed",
    [
        ".hermes/config.yaml",
        ".hermes/skills/house-style/SKILL.md",
        f".hermes/skills/{NAMESPACE}-htwo-seat-reader/SKILL.md",
        f".hermes/skills/{NAMESPACE}-role-reader/SKILL.md",
        # A file a human or an agent adds beside a generated skill is not the export's.
        f".hermes/skills/{NAMESPACE}-squad-lead/references/learned.md",
        f".hermes/skills/{READER_SEAT}/notes.md",
        f".hermes/skills/{READER_SEAT}/references/ACTIVATION.md",
    ],
)
def test_a_receipt_claiming_a_path_outside_the_hermes_layout_is_rejected(
    tmp_path: Path, claimed: str
) -> None:
    target = repository(tmp_path)
    manifest, roster = contracts()
    prepared = plan_export(manifest=manifest, roster=roster, target_root=target)
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)
    (target / claimed).parent.mkdir(parents=True, exist_ok=True)
    (target / claimed).write_text("The owner's own file.\n", encoding="utf-8")
    assert prepared.receipt_path is not None
    receipt_path = target / prepared.receipt_path
    receipt = ExportReceipt.from_bytes(receipt_path.read_bytes())
    forged = ReceiptFile(
        path=claimed, sha256=hashlib.sha256((target / claimed).read_bytes()).hexdigest()
    )
    files = tuple(sorted((*receipt.files, forged), key=lambda item: item.path))
    receipt_path.write_bytes(replace(receipt, files=files).to_bytes())

    with pytest.raises(ExportError, match="not namespaced"):
        plan_uninstall_export(
            target_root=target, destination=Destination.PROJECT, squad_id=manifest.squad.id
        )
    assert (target / claimed).is_file()


@pytest.mark.parametrize("owner", ["hermes", "openclaw"])
def test_the_cli_rejects_a_runtime_owner_without_lifecycle_hooks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], owner: str
) -> None:
    raw = json.loads((PORTABLE / "manifest-v2.json").read_text(encoding="utf-8"))
    raw.update(destination="user", providers=["claude", "hermes", "openclaw"], runtime_owner=owner)
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(raw), encoding="utf-8")

    status = run_cli(
        [
            "plan",
            "--manifest",
            str(manifest_path),
            "--roster",
            str(PORTABLE / "roster-v2.json"),
            "--target",
            str(tmp_path / "home"),
            "--home",
            str(tmp_path / "home"),
        ]
    )

    assert status != 0
    assert f"runtime_owner cannot be {owner}" in capsys.readouterr().err
