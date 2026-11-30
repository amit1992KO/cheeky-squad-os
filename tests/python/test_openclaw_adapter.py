from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from squad_portability.adapters import OpenClawAdapter, compile_codex_skills, compile_openclaw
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
OPENCLAW_FIXTURES = ROOT / "tests" / "fixtures" / "providers" / "openclaw"
NAMESPACE = "acme-dportability-hdemo"
LEAD = f"{NAMESPACE}-squad-lead"
READER = f"{NAMESPACE}--evidence-reader"
WRITER = f"{NAMESPACE}--report-writer"
ACTIVATION = f"skills/{LEAD}/references/ACTIVATION.md"


def contracts(
    destination: Destination = Destination.USER,
    providers: tuple[str, ...] = ("openclaw",),
    runtime_owner: str = "none",
) -> tuple[SquadManifest, Roster]:
    raw = json.loads((PORTABLE / "manifest-v2.json").read_text(encoding="utf-8"))
    raw.update(destination=destination.value, providers=list(providers))
    raw["runtime_owner"] = runtime_owner
    roster = Roster.from_dict(json.loads((PORTABLE / "roster-v2.json").read_text()))
    return SquadManifest.from_dict(raw), roster


def json5_blocks(activation: str) -> list[dict[str, object]]:
    """Parse each pasteable snippet; members plus a trailing comma, wrapped in braces."""

    blocks = activation.split("```json5\n")[1:]
    return [json.loads("{" + block.split("\n```")[0].rstrip(",") + "}") for block in blocks]


def test_skills_and_role_workspaces_match_their_goldens() -> None:
    manifest, roster = contracts()

    output = compile_openclaw(manifest, roster)

    assert set(output) == {
        f"agents/{READER}/AGENTS.md",
        f"agents/{WRITER}/AGENTS.md",
        f"skills/{NAMESPACE}-seat-evidence-hreader/SKILL.md",
        f"skills/{NAMESPACE}-seat-report-hwriter/SKILL.md",
        f"skills/{LEAD}/SKILL.md",
        ACTIVATION,
    }
    for path, content in output.items():
        assert content == (OPENCLAW_FIXTURES / path).read_bytes(), path


def test_adapter_mounts_under_the_openclaw_state_directory() -> None:
    manifest, roster = contracts()

    rendered = OpenClawAdapter().compile(manifest, roster, {})

    assert sorted(rendered) == [
        f".openclaw/skills/{NAMESPACE}-seat-evidence-hreader/SKILL.md",
        f".openclaw/skills/{NAMESPACE}-seat-report-hwriter/SKILL.md",
        f".openclaw/skills/{LEAD}/SKILL.md",
        f".openclaw/skills/{LEAD}/references/ACTIVATION.md",
        f".openclaw/workspace-{READER}/AGENTS.md",
        f".openclaw/workspace-{WRITER}/AGENTS.md",
    ]


def test_activation_prints_agent_entries_with_an_enforced_read_only_denial() -> None:
    manifest, roster = contracts()

    activation = compile_openclaw(manifest, roster)[ACTIVATION].decode()
    entries, allow = json5_blocks(activation)

    assert entries[READER]["tools"] == {"deny": ["exec", "process", "write", "edit", "apply_patch"]}
    assert "tools" not in entries[WRITER]
    assert entries[WRITER]["workspace"] == f"~/.openclaw/workspace-{WRITER}"
    assert entries[WRITER]["skills"] == [f"{NAMESPACE}-seat-report-hwriter"]
    assert allow == {"subagents": {"allowAgents": [READER, WRITER]}}
    assert "never edits `~/.openclaw/openclaw.json`" in activation


def test_lead_skill_reads_the_home_snapshot_and_dispatches_with_sessions_spawn() -> None:
    manifest, roster = contracts()

    lead = compile_openclaw(manifest, roster)[f"skills/{LEAD}/SKILL.md"].decode()

    assert f"${{HOME}}/.squad/squads/{NAMESPACE}/context/index.json" in lead
    assert "`sessions_spawn`" in lead
    assert f"## {READER} (read-only)" in lead
    assert f"## {WRITER} (mutating, sequential)" in lead


def test_seat_skill_names_never_collide_with_codex_user_skills() -> None:
    # OpenClaw also reads ~/.agents/skills, where a Codex user export writes.
    manifest, roster = contracts(providers=("codex", "openclaw"), runtime_owner="codex")

    codex_names = {path.split("/")[1] for path in compile_codex_skills(manifest, roster)}
    openclaw_names = {
        path.split("/")[1]
        for path in compile_openclaw(manifest, roster)
        if path.startswith("skills/")
    }

    assert codex_names.isdisjoint(openclaw_names)


def test_compiling_without_openclaw_selected_fails() -> None:
    manifest, roster = contracts(providers=("codex",), runtime_owner="codex")

    with pytest.raises(ContractError, match="must select openclaw"):
        compile_openclaw(manifest, roster)


@pytest.mark.parametrize("destination", [Destination.PROJECT, Destination.PLUGIN])
def test_destinations_without_an_openclaw_location_fail_with_the_registry_error(
    tmp_path: Path, destination: Destination
) -> None:
    manifest, roster = contracts(destination)
    target = tmp_path / "target"
    target.mkdir()
    subprocess.run(["git", "init", "-q", str(target)], check=True)

    assert OpenClawAdapter().supports(destination) is False
    with pytest.raises(
        ExportError, match=f"the openclaw adapter cannot compile {destination.value} exports"
    ):
        plan_export(manifest=manifest, roster=roster, target_root=target, home=tmp_path / "h")


def test_validate_rejects_a_role_workspace_openclaw_would_truncate() -> None:
    manifest, roster = contracts()
    rendered = dict(OpenClawAdapter().compile(manifest, roster, {}))
    path = f".openclaw/workspace-{READER}/AGENTS.md"
    rendered[path] += b"x" * 20_001

    with pytest.raises(ExportError, match="would truncate"):
        OpenClawAdapter().validate(manifest, rendered)


def test_user_round_trip_leaves_runtime_and_neighbouring_files_alone(tmp_path: Path) -> None:
    home = tmp_path / "home"
    config = home / ".openclaw/openclaw.json"
    config.parent.mkdir(parents=True)
    config.write_text("{ agents: { entries: { main: {} } } }\n", encoding="utf-8")
    manifest, roster = contracts()
    arguments = {"manifest": manifest, "roster": roster, "target_root": home, "home": home}

    prepared = plan_export(**arguments)
    with pytest.raises(ExportError, match="global-write confirmation"):
        apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id, global_write_confirmed=True)
    validate_installed_export(
        target_root=home, home=home, destination=Destination.USER, squad_id=manifest.squad.id
    )
    # OpenClaw seeds missing bootstrap files into a workspace on its first run.
    seeded = home / f".openclaw/workspace-{READER}/SOUL.md"
    seeded.write_text("# Soul\n", encoding="utf-8")
    written = {item.path for item in prepared.plan.writes}

    assert plan_export(**arguments).plan.writes == ()
    uninstall = plan_uninstall_export(
        target_root=home, destination=Destination.USER, squad_id=manifest.squad.id, home=home
    )
    result = apply_uninstall_export(
        uninstall, confirmed_plan_id=uninstall.plan.plan_id, global_write_confirmed=True
    )

    assert set(result.deleted) == written
    assert config.read_text(encoding="utf-8") == "{ agents: { entries: { main: {} } } }\n"
    assert sorted(path for path in home.rglob("*") if path.is_file()) == [config, seeded]


@pytest.mark.parametrize(
    "claimed",
    [
        ".openclaw/openclaw.json",
        ".openclaw/workspace/AGENTS.md",
        f".openclaw/workspace-{NAMESPACE}-htwo--reader/AGENTS.md",
        ".openclaw/skills/house-style/SKILL.md",
        f".agents/skills/{NAMESPACE}-seat-evidence-hreader/SKILL.md",
        # What OpenClaw itself seeds into a role's workspace, and what a human or an
        # agent adds beside a generated skill, is never the export's to delete.
        f".openclaw/workspace-{READER}/SOUL.md",
        f".openclaw/workspace-{READER}/MEMORY.md",
        f".openclaw/workspace-{READER}/memory/2026-11-30.md",
        f".openclaw/skills/{NAMESPACE}-squad-lead/references/learned.md",
        f".openclaw/skills/{NAMESPACE}-seat-evidence-hreader/notes.md",
    ],
)
def test_a_receipt_claiming_a_path_outside_the_openclaw_layout_is_rejected(
    tmp_path: Path, claimed: str
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    manifest, roster = contracts()
    prepared = plan_export(manifest=manifest, roster=roster, target_root=home, home=home)
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id, global_write_confirmed=True)
    (home / claimed).parent.mkdir(parents=True, exist_ok=True)
    (home / claimed).write_text("The owner's own file.\n", encoding="utf-8")
    receipt_path = home / f".squad/receipts/{NAMESPACE}.json"
    receipt = ExportReceipt.from_bytes(receipt_path.read_bytes())
    forged = ReceiptFile(
        path=claimed, sha256=hashlib.sha256((home / claimed).read_bytes()).hexdigest()
    )
    files = tuple(sorted((*receipt.files, forged), key=lambda item: item.path))
    receipt_path.write_bytes(replace(receipt, files=files).to_bytes())

    with pytest.raises(ExportError, match="not namespaced"):
        plan_uninstall_export(
            target_root=home, destination=Destination.USER, squad_id=manifest.squad.id, home=home
        )
    assert (home / claimed).is_file()


def test_an_export_selecting_all_four_providers_installs_and_uninstalls(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    manifest, roster = contracts(
        providers=("claude", "codex", "hermes", "openclaw"), runtime_owner="claude"
    )
    arguments = {"manifest": manifest, "roster": roster, "target_root": home, "home": home}

    prepared = plan_export(**arguments)
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id, global_write_confirmed=True)
    roots = {item.path.split("/")[0] for item in prepared.plan.writes}

    assert roots == {".agents", ".claude", ".codex", ".hermes", ".openclaw", ".squad"}
    validate_installed_export(
        target_root=home, home=home, destination=Destination.USER, squad_id=manifest.squad.id
    )
    assert plan_export(**arguments).plan.writes == ()
    uninstall = plan_uninstall_export(
        target_root=home, destination=Destination.USER, squad_id=manifest.squad.id, home=home
    )
    apply_uninstall_export(
        uninstall, confirmed_plan_id=uninstall.plan.plan_id, global_write_confirmed=True
    )
    assert not any(path.is_file() for path in home.rglob("*"))
