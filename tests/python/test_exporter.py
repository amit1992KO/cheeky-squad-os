from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Mapping
from dataclasses import FrozenInstanceError, dataclass, field, replace
from pathlib import Path

import pytest

from squad_portability.adapters import AdapterRegistry, ClaudeAdapter, CodexAdapter
from squad_portability.cli import run_cli
from squad_portability.contracts import Destination, Provider, Roster, SquadManifest
from squad_portability.exporter import (
    ExportError,
    ProviderCompilers,
    apply_export,
    apply_uninstall_export,
    plan_export,
    plan_uninstall_export,
    squad_namespace,
    validate_installed_export,
    validate_prepared_export,
)
from squad_portability.layout import ArtifactLayout, OwnedRoot
from squad_portability.migration import load_roster
from squad_portability.receipt import ExportReceipt, ReceiptFile
from squad_portability.runtime import collect_runtime_files

ROOT = Path(__file__).parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "portable"


def load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def roster() -> Roster:
    return load_roster(load_json(FIXTURES / "roster-v2.json"))


def manifest(
    destination: Destination,
    providers: tuple[Provider, ...] = (Provider.CLAUDE, Provider.CODEX),
) -> SquadManifest:
    raw = load_json(FIXTURES / "manifest-v2.json")
    assert isinstance(raw, dict)
    raw["destination"] = destination.value
    raw["providers"] = [provider.value for provider in providers]
    if Provider.CLAUDE not in providers:
        raw["runtime_owner"] = Provider.CODEX.value
    return SquadManifest.from_dict(raw)


def claude_agents(squad: SquadManifest, _roster: Roster) -> dict[str, bytes]:
    namespace = squad_namespace(squad.squad.id)
    return {
        f"agents/{namespace}--evidence-reader.md": (
            f"---\nname: {namespace}--evidence-reader\n"
            "description: Read evidence\n---\nRead only.\n"
        ).encode()
    }


def claude_agent_bytes(name: str, version: str) -> bytes:
    return (
        f"---\nname: {name}\ndescription: Read evidence\n---\nInstructions {version}.\n"
    ).encode()


def codex_agents(squad: SquadManifest, _roster: Roster) -> dict[str, bytes]:
    namespace = squad_namespace(squad.squad.id)
    return {
        f"agents/{namespace}--evidence-reader.toml": (
            f'name = "{namespace}--evidence-reader"\n'
            'description = "Read evidence"\n'
            'developer_instructions = "Read only."\n'
        ).encode()
    }


def codex_skills(squad: SquadManifest, _roster: Roster) -> dict[str, bytes]:
    namespace = squad_namespace(squad.squad.id)
    return {
        f"skills/{namespace}-squad-dispatch/SKILL.md": (
            b"# Dispatch\n\nRun mutating roles sequentially.\n"
        )
    }


def claude_plugin(squad: SquadManifest, _roster: Roster, _runtime: object) -> dict[str, bytes]:
    namespace = squad_namespace(squad.squad.id)
    plugin = {
        "name": namespace,
        "description": "Portable squad",
        "version": squad.export_version,
    }
    return {
        ".claude-plugin/plugin.json": (json.dumps(plugin, sort_keys=True) + "\n").encode(),
        f"agents/{namespace}--evidence-reader.md": (
            f"---\nname: {namespace}--evidence-reader\ndescription: Read evidence\n---\nRead.\n"
        ).encode(),
        "runtime/claude-dispatch.md": b"Vendored Claude runtime.\n",
    }


def codex_plugin(squad: SquadManifest, _roster: Roster, _runtime: object) -> dict[str, bytes]:
    namespace = squad_namespace(squad.squad.id)
    plugin = {
        "name": namespace,
        "description": "Portable squad",
        "version": squad.export_version,
    }
    manifest_bytes = (json.dumps(plugin, sort_keys=True) + "\n").encode()
    marketplace = {
        "name": namespace,
        "plugins": [
            {
                "name": namespace,
                "source": {"source": "local", "path": f"./plugins/{namespace}"},
            }
        ],
    }
    return {
        ".agents/plugins/marketplace.json": (
            json.dumps(marketplace, sort_keys=True) + "\n"
        ).encode(),
        ".codex-plugin/plugin.json": manifest_bytes,
        f"skills/{namespace}-squad-dispatch/SKILL.md": (
            b"# Dispatch\n\nUse vendored, prompt-baked roles sequentially for mutations.\n"
        ),
        f"plugins/{namespace}/.codex-plugin/plugin.json": manifest_bytes,
        "runtime/codex-dispatch.md": b"Vendored Codex runtime.\n",
    }


@pytest.fixture
def compilers() -> ProviderCompilers:
    return ProviderCompilers(
        claude_agents=claude_agents,
        claude_plugin=claude_plugin,
        codex_agents=codex_agents,
        codex_skills=codex_skills,
        codex_plugin=codex_plugin,
    )


def repository(tmp_path: Path) -> Path:
    target = tmp_path / "project"
    target.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(target)], check=True)
    return target


def test_project_plan_is_deterministic_confirmed_and_validated(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    target = repository(tmp_path)
    arguments = {
        "manifest": manifest(Destination.PROJECT),
        "roster": roster(),
        "compilers": compilers,
        "target_root": target,
    }

    first = plan_export(**arguments)
    second = plan_export(**arguments)

    assert first == second
    assert first.plan.plan_id == second.plan.plan_id
    assert {item.path for item in first.plan.writes} >= {
        ".squad/exports/acme-dportability-hdemo/manifest.json",
        ".squad/exports/acme-dportability-hdemo/roster.json",
        ".squad/exports/acme-dportability-hdemo/export-receipt.json",
    }
    assert not (target / ".squad").exists()
    with pytest.raises(ExportError, match="plan ID"):
        apply_export(first, confirmed_plan_id="0" * 64)

    result = apply_export(first, confirmed_plan_id=first.plan.plan_id)
    report = validate_installed_export(
        target_root=target,
        destination=Destination.PROJECT,
        squad_id=first.plan.manifest.squad.id,
    )

    assert result.written == tuple(sorted(item.path for item in first.plan.writes))
    assert len(report.checked_files) == len(first.plan.writes) - 1
    assert plan_export(**arguments).plan.writes == ()


def test_session_prompt_bakes_roles_without_calling_compilers_or_writing(
    tmp_path: Path,
) -> None:
    called = False

    def forbidden(_manifest: SquadManifest, _roster: Roster) -> dict[str, bytes]:
        nonlocal called
        called = True
        raise AssertionError("session must not compile discovery files")

    prepared = plan_export(
        manifest=manifest(Destination.SESSION),
        roster=roster(),
        compilers=ProviderCompilers(
            claude_agents=forbidden,
            codex_agents=forbidden,
        ),
    )
    result = apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)

    assert prepared.plan.writes == ()
    assert prepared.plan.deletes == ()
    assert prepared.preconditions == ()
    assert called is False
    assert "session only" in result.session_prompt
    assert "report-writer" in result.session_prompt
    assert list(tmp_path.iterdir()) == []


def test_user_requires_global_confirmation_and_namespaces_every_artifact(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    prepared = plan_export(
        manifest=manifest(Destination.USER),
        roster=roster(),
        compilers=compilers,
        target_root=fake_home,
        home=fake_home,
    )
    namespace = squad_namespace(prepared.plan.manifest.squad.id)

    assert all(
        namespace in path
        for path in (
            item.path
            for item in prepared.plan.writes
            if item.path.startswith((".claude/", ".codex/", ".squad/"))
        )
    )
    with pytest.raises(ExportError, match="global-write confirmation"):
        apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)
    apply_export(
        prepared,
        confirmed_plan_id=prepared.plan.plan_id,
        global_write_confirmed=True,
    )
    validate_installed_export(
        target_root=fake_home,
        home=fake_home,
        destination=Destination.USER,
        squad_id=prepared.plan.manifest.squad.id,
    )


def test_user_rejects_unnamespaced_provider_output(tmp_path: Path) -> None:
    fake_home = tmp_path / "home"
    fake_home.mkdir()

    with pytest.raises(ExportError, match="not namespaced"):
        plan_export(
            manifest=manifest(Destination.USER, (Provider.CLAUDE,)),
            roster=roster(),
            target_root=fake_home,
            home=fake_home,
            compilers=ProviderCompilers(
                claude_agents=lambda _manifest, _roster: {"agents/reader.md": b"# Reader\n"}
            ),
        )


def test_plugin_is_self_contained_and_generation_stops_before_installation(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    target = tmp_path / "portable-plugin"
    target.mkdir()
    prepared = plan_export(
        manifest=manifest(Destination.PLUGIN),
        roster=roster(),
        compilers=compilers,
        target_root=target,
        home=tmp_path / "unused-home",
        vendored_files={"shared/scripts/dispatch.sh": b"#!/bin/sh\nexit 0\n"},
        executable_paths={"shared/scripts/dispatch.sh"},
    )
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)

    expected = {
        ".agents/plugins/marketplace.json",
        ".claude-plugin/plugin.json",
        ".codex-plugin/plugin.json",
        ".squad/manifest.json",
        ".squad/roster.json",
        "shared/manifest.json",
        "shared/roster.json",
        "ACTIVATION.md",
        "LICENSE",
    }
    assert expected <= {item.path for item in prepared.plan.writes}
    assert (target / "shared/scripts/dispatch.sh").stat().st_mode & 0o111
    assert not (tmp_path / "unused-home").exists()
    assert b"does not require the squad generator" in (target / "ACTIVATION.md").read_bytes()
    activation = (target / "ACTIVATION.md").read_text()
    assert 'codex plugin marketplace add "$(pwd -P)"' in activation
    assert "codex plugin add acme-dportability-hdemo@acme-dportability-hdemo" in activation
    validate_installed_export(
        target_root=target,
        destination=Destination.PLUGIN,
        squad_id=prepared.plan.manifest.squad.id,
        home=tmp_path / "unused-home",
    )


@pytest.mark.parametrize(
    "unsafe_path",
    [
        "../escape.txt",
        "/absolute.txt",
        ".env",
        ".envlocal",
        ".env.production",
        ".squad/partner.md",
        ".squad/workspaces/role/private.md",
        "secrets/token.txt",
        "engagement-records/live.json",
    ],
)
def test_export_rejects_traversal_and_private_state(tmp_path: Path, unsafe_path: str) -> None:
    target = repository(tmp_path)

    with pytest.raises(ExportError):
        plan_export(
            manifest=manifest(Destination.PROJECT, (Provider.CLAUDE,)),
            roster=roster(),
            target_root=target,
            compilers=ProviderCompilers(
                claude_agents=lambda squad, _roster: {
                    f"agents/{squad_namespace(squad.squad.id)}--reader.md": b"# Read\n",
                    unsafe_path: b"private",
                }
            ),
        )


def test_export_rejects_unowned_collision_and_symlink_escape(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    target = repository(tmp_path)
    source_manifest = target / ".squad/manifest.json"
    source_manifest.parent.mkdir()
    source_manifest.write_text("live authoring source", encoding="utf-8")
    plan_export(
        manifest=manifest(Destination.PROJECT),
        roster=roster(),
        compilers=compilers,
        target_root=target,
    )

    collision = target / ".claude/agents/acme-dportability-hdemo--evidence-reader.md"
    collision.parent.mkdir(parents=True)
    collision.write_text("user-owned", encoding="utf-8")

    with pytest.raises(ExportError, match="unowned file collision"):
        plan_export(
            manifest=manifest(Destination.PROJECT),
            roster=roster(),
            compilers=compilers,
            target_root=target,
        )

    collision.unlink()
    collision.parent.rmdir()
    collision.parent.parent.rmdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (target / ".claude").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ExportError, match="symlink"):
        plan_export(
            manifest=manifest(Destination.PROJECT),
            roster=roster(),
            compilers=compilers,
            target_root=target,
        )
    assert list(outside.iterdir()) == []


def test_project_and_plugin_reject_home_and_root_targets(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    home = repository(tmp_path)
    with pytest.raises(ExportError, match="home directory"):
        plan_export(
            manifest=manifest(Destination.PROJECT),
            roster=roster(),
            compilers=compilers,
            target_root=home,
            home=home,
        )
    with pytest.raises(ExportError, match="filesystem roots"):
        plan_export(
            manifest=manifest(Destination.PLUGIN),
            roster=roster(),
            compilers=compilers,
            target_root=Path("/"),
            home=home,
        )


def test_reexport_only_updates_and_deletes_unmodified_receipt_owned_files(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    target = repository(tmp_path)
    first = plan_export(
        manifest=manifest(Destination.PROJECT, (Provider.CLAUDE,)),
        roster=roster(),
        compilers=ProviderCompilers(
            claude_agents=lambda squad, _roster: {
                f"agents/{squad_namespace(squad.squad.id)}--reader.md": claude_agent_bytes(
                    f"{squad_namespace(squad.squad.id)}--reader", "v1"
                ),
                f"agents/{squad_namespace(squad.squad.id)}--old.md": claude_agent_bytes(
                    f"{squad_namespace(squad.squad.id)}--old", "old"
                ),
            }
        ),
        target_root=target,
    )
    apply_export(first, confirmed_plan_id=first.plan.plan_id)
    namespace = squad_namespace(first.plan.manifest.squad.id)
    changed_path = f".claude/agents/{namespace}--reader.md"
    old_path = f".claude/agents/{namespace}--old.md"
    second = plan_export(
        manifest=first.plan.manifest,
        roster=roster(),
        compilers=ProviderCompilers(
            claude_agents=lambda _manifest, _roster: {
                f"agents/{namespace}--reader.md": claude_agent_bytes(f"{namespace}--reader", "v2")
            }
        ),
        target_root=target,
    )

    assert changed_path in {item.path for item in second.plan.writes}
    assert old_path in {item.path for item in second.plan.deletes}
    apply_export(second, confirmed_plan_id=second.plan.plan_id)
    assert (target / changed_path).read_bytes() == claude_agent_bytes(f"{namespace}--reader", "v2")
    assert not (target / old_path).exists()

    (target / changed_path).write_bytes(b"owner edit\n")
    with pytest.raises(ExportError, match="modified"):
        plan_export(
            manifest=first.plan.manifest,
            roster=roster(),
            compilers=ProviderCompilers(
                claude_agents=lambda _manifest, _roster: {
                    f"agents/{namespace}--reader.md": claude_agent_bytes(
                        f"{namespace}--reader", "v3"
                    )
                }
            ),
            target_root=target,
        )


def test_reexport_stops_when_a_modified_owned_file_is_no_longer_generated(
    tmp_path: Path,
) -> None:
    target = repository(tmp_path)

    def agents(*names: str) -> ProviderCompilers:
        return ProviderCompilers(
            claude_agents=lambda squad, _roster: {
                f"agents/{squad_namespace(squad.squad.id)}--{name}.md": claude_agent_bytes(
                    f"{squad_namespace(squad.squad.id)}--{name}", "v1"
                )
                for name in names
            }
        )

    first = plan_export(
        manifest=manifest(Destination.PROJECT, (Provider.CLAUDE,)),
        roster=roster(),
        compilers=agents("reader", "retired"),
        target_root=target,
    )
    apply_export(first, confirmed_plan_id=first.plan.plan_id)
    namespace = squad_namespace(first.plan.manifest.squad.id)
    retired_path = f".claude/agents/{namespace}--retired.md"
    (target / retired_path).write_bytes(b"owner edit\n")

    with pytest.raises(ExportError, match=r"modified.*--retired\.md"):
        plan_export(
            manifest=first.plan.manifest,
            roster=roster(),
            compilers=agents("reader"),
            target_root=target,
        )
    assert (target / retired_path).read_bytes() == b"owner edit\n"


def test_apply_rechecks_preview_and_rolls_back_on_interruption(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    target = repository(tmp_path)
    prepared = plan_export(
        manifest=manifest(Destination.PROJECT),
        roster=roster(),
        compilers=compilers,
        target_root=target,
    )

    def interrupt(event: str, _path: str) -> None:
        if event == "written":
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        apply_export(
            prepared,
            confirmed_plan_id=prepared.plan.plan_id,
            fault_hook=interrupt,
        )
    assert not any(path.is_file() for path in target.rglob("*") if ".git" not in path.parts)

    changed = target / next(item.path for item in prepared.writes if item.path.endswith(".md"))
    changed.parent.mkdir(parents=True, exist_ok=True)
    changed.write_text("appeared after preview\n", encoding="utf-8")
    with pytest.raises(ExportError, match="filesystem changed"):
        apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)


def test_apply_defensively_rejects_hand_built_root_and_symlink_targets(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    target = repository(tmp_path)
    prepared = plan_export(
        manifest=manifest(Destination.PROJECT),
        roster=roster(),
        compilers=compilers,
        target_root=target,
    )
    root_plan = replace(prepared.plan, target_root="/")
    unsafe = replace(prepared, plan=root_plan)
    with pytest.raises(ExportError, match="filesystem roots"):
        apply_export(unsafe, confirmed_plan_id=root_plan.plan_id)

    real_target = tmp_path / "real-project"
    target.rename(real_target)
    target.symlink_to(real_target, target_is_directory=True)
    with pytest.raises(ExportError, match="symlink"):
        apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)


def test_uninstall_preserves_modified_files_and_keeps_reduced_receipt(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    target = repository(tmp_path)
    prepared = plan_export(
        manifest=manifest(Destination.PROJECT),
        roster=roster(),
        compilers=compilers,
        target_root=target,
    )
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)
    modified = next(
        item.path for item in prepared.writes if item.path.endswith("evidence-reader.md")
    )
    (target / modified).write_text("human modification\n", encoding="utf-8")

    uninstall = plan_uninstall_export(
        target_root=target,
        destination=Destination.PROJECT,
        squad_id=prepared.plan.manifest.squad.id,
    )
    with pytest.raises(ExportError, match="plan ID"):
        apply_uninstall_export(uninstall, confirmed_plan_id="wrong-plan")
    result = apply_uninstall_export(
        uninstall,
        confirmed_plan_id=uninstall.plan.plan_id,
    )
    receipt_path = target / ".squad/exports/acme-dportability-hdemo/export-receipt.json"
    reduced = ExportReceipt.from_bytes(receipt_path.read_bytes())

    assert result.preserved_modified == (modified,)
    assert result.receipt_retained is True
    assert [item.path for item in reduced.files] == [modified]
    assert (target / modified).read_text(encoding="utf-8") == "human modification\n"
    assert not any(path.is_file() for path in (target / ".codex").rglob("*"))


def test_user_uninstall_requires_separate_global_write_confirmation(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    prepared = plan_export(
        manifest=manifest(Destination.USER),
        roster=roster(),
        compilers=compilers,
        target_root=fake_home,
        home=fake_home,
    )
    apply_export(
        prepared,
        confirmed_plan_id=prepared.plan.plan_id,
        global_write_confirmed=True,
    )
    uninstall = plan_uninstall_export(
        target_root=fake_home,
        destination=Destination.USER,
        squad_id=prepared.plan.manifest.squad.id,
        home=fake_home,
    )

    with pytest.raises(ExportError, match="global-write confirmation"):
        apply_uninstall_export(uninstall, confirmed_plan_id=uninstall.plan.plan_id)
    result = apply_uninstall_export(
        uninstall,
        confirmed_plan_id=uninstall.plan.plan_id,
        global_write_confirmed=True,
    )

    assert result.receipt_retained is False
    assert not any(path.is_file() for path in fake_home.rglob("*"))


def claim_in_receipt(receipt_path: Path, target: Path, relative: str) -> None:
    """Hand-edit a receipt so it also claims an existing file it never generated."""

    receipt = ExportReceipt.from_bytes(receipt_path.read_bytes())
    claimed = ReceiptFile(
        path=relative,
        sha256=hashlib.sha256((target / relative).read_bytes()).hexdigest(),
    )
    files = tuple(sorted((*receipt.files, claimed), key=lambda item: item.path))
    receipt_path.write_bytes(replace(receipt, files=files).to_bytes())


def test_user_receipt_cannot_authorize_files_outside_the_squad_namespace(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    prepared = plan_export(
        manifest=manifest(Destination.USER),
        roster=roster(),
        compilers=compilers,
        target_root=fake_home,
        home=fake_home,
    )
    apply_export(
        prepared,
        confirmed_plan_id=prepared.plan.plan_id,
        global_write_confirmed=True,
    )
    (fake_home / ".zshrc").write_text("export PATH=/usr/bin\n", encoding="utf-8")
    namespace = squad_namespace(prepared.plan.manifest.squad.id)
    claim_in_receipt(fake_home / f".squad/receipts/{namespace}.json", fake_home, ".zshrc")

    with pytest.raises(ExportError, match=r"not namespaced.*\.zshrc"):
        plan_uninstall_export(
            target_root=fake_home,
            destination=Destination.USER,
            squad_id=prepared.plan.manifest.squad.id,
            home=fake_home,
        )
    assert (fake_home / ".zshrc").is_file()


def test_project_receipt_cannot_authorize_files_outside_the_squad_namespace(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    target = repository(tmp_path)
    prepared = plan_export(
        manifest=manifest(Destination.PROJECT),
        roster=roster(),
        compilers=compilers,
        target_root=target,
    )
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)
    (target / "src").mkdir()
    (target / "src/app.py").write_text("print('owner code')\n", encoding="utf-8")
    assert prepared.receipt_path is not None
    claim_in_receipt(target / prepared.receipt_path, target, "src/app.py")

    with pytest.raises(ExportError, match=r"not namespaced.*src/app\.py"):
        plan_uninstall_export(
            target_root=target,
            destination=Destination.PROJECT,
            squad_id=prepared.plan.manifest.squad.id,
        )
    with pytest.raises(ExportError, match=r"not namespaced.*src/app\.py"):
        plan_export(
            manifest=prepared.plan.manifest,
            roster=roster(),
            compilers=compilers,
            target_root=target,
        )
    assert (target / "src/app.py").is_file()


@pytest.mark.parametrize(
    "unowned",
    [
        "notes.md",
        "docs/notes.md",
        "roles/notes.md",
        "plugins/{namespace}/notes.md",
        # A squad's live state shares the snapshot's directory name.
        ".squad/goal.md",
        ".squad/verification.md",
        ".squad/role-goal-reader.md",
    ],
)
def test_plugin_receipt_cannot_authorize_files_outside_the_plugin_layout(
    tmp_path: Path, compilers: ProviderCompilers, unowned: str
) -> None:
    target = tmp_path / "portable-plugin"
    target.mkdir()
    unused_home = tmp_path / "unused-home"
    prepared = plan_export(
        manifest=manifest(Destination.PLUGIN),
        roster=roster(),
        compilers=compilers,
        target_root=target,
        home=unused_home,
    )
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)
    claimed = unowned.format(namespace=squad_namespace(prepared.plan.manifest.squad.id))
    (target / claimed).parent.mkdir(parents=True, exist_ok=True)
    (target / claimed).write_text("The owner's own notes.\n", encoding="utf-8")
    assert prepared.receipt_path is not None
    claim_in_receipt(target / prepared.receipt_path, target, claimed)

    with pytest.raises(ExportError, match=rf"not namespaced.*{claimed}"):
        plan_uninstall_export(
            target_root=target,
            destination=Destination.PLUGIN,
            squad_id=prepared.plan.manifest.squad.id,
            home=unused_home,
        )
    with pytest.raises(ExportError, match=rf"not namespaced.*{claimed}"):
        plan_export(
            manifest=prepared.plan.manifest,
            roster=roster(),
            compilers=compilers,
            target_root=target,
            home=unused_home,
        )
    assert (target / claimed).is_file()


@pytest.mark.parametrize(
    "providers",
    [(Provider.CLAUDE,), (Provider.CODEX,), (Provider.CLAUDE, Provider.CODEX)],
    ids=["claude", "codex", "claude-codex"],
)
def test_real_plugin_receipt_validates_and_uninstalls_cleanly(
    tmp_path: Path, providers: tuple[Provider, ...]
) -> None:
    target = tmp_path / "portable-plugin"
    target.mkdir()
    unused_home = tmp_path / "unused-home"
    runtime = collect_runtime_files(ROOT)
    arguments = {
        "manifest": manifest(Destination.PLUGIN, providers),
        "roster": roster(),
        "target_root": target,
        "home": unused_home,
        "vendored_files": runtime,
        "executable_paths": {path for path in runtime if path.endswith(".sh")},
        "license_bytes": runtime["LICENSE"],
    }
    prepared = plan_export(**arguments)
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)
    squad_id = prepared.plan.manifest.squad.id

    validate_installed_export(
        target_root=target, destination=Destination.PLUGIN, squad_id=squad_id, home=unused_home
    )
    assert plan_export(**arguments).plan.writes == ()
    uninstall = plan_uninstall_export(
        target_root=target, destination=Destination.PLUGIN, squad_id=squad_id, home=unused_home
    )
    result = apply_uninstall_export(uninstall, confirmed_plan_id=uninstall.plan.plan_id)

    assert result.preserved_modified == ()
    assert result.receipt_retained is False
    assert not any(path.is_file() for path in target.rglob("*"))


@dataclass(frozen=True)
class CodexWithoutRootManifest:
    """The Codex adapter as it compiled plugins before the root plugin.json."""

    inner: CodexAdapter = field(default_factory=CodexAdapter)

    @property
    def provider(self) -> Provider:
        return self.inner.provider

    def supports(self, destination: Destination) -> bool:
        return self.inner.supports(destination)

    def compile(
        self, manifest: SquadManifest, roster: Roster, runtime_files: Mapping[str, bytes]
    ) -> Mapping[str, bytes]:
        compiled = self.inner.compile(manifest, roster, runtime_files)
        return {
            path: content
            for path, content in compiled.items()
            if not (path == "plugin.json" or path.endswith("/plugin.json"))
            or "/.codex-plugin/" in f"/{path}"
        }

    def layout(self, destination: Destination, namespace: str) -> ArtifactLayout:
        return self.inner.layout(destination, namespace)

    def validate(self, manifest: SquadManifest, files: Mapping[str, bytes]) -> None:
        self.inner.validate(manifest, files)

    def activation_notes(self, manifest: SquadManifest) -> str:
        return self.inner.activation_notes(manifest)


def test_a_codex_plugin_exported_before_the_root_manifest_stays_maintainable(
    tmp_path: Path,
) -> None:
    target = tmp_path / "portable-plugin"
    target.mkdir()
    unused_home = tmp_path / "unused-home"
    runtime = {"LICENSE": b"MIT\n"}
    arguments = {
        "manifest": manifest(Destination.PLUGIN, (Provider.CODEX,)),
        "roster": roster(),
        "target_root": target,
        "home": unused_home,
        "vendored_files": runtime,
        "license_bytes": runtime["LICENSE"],
    }
    older = plan_export(
        **arguments, adapters=AdapterRegistry((ClaudeAdapter(), CodexWithoutRootManifest()))
    )
    assert not any(
        item.path.endswith("plugin.json") and ".codex-plugin" not in item.path
        for item in older.writes
    )
    apply_export(older, confirmed_plan_id=older.plan.plan_id)
    squad_id = older.plan.manifest.squad.id
    namespace = squad_namespace(squad_id)

    validate_installed_export(
        target_root=target, destination=Destination.PLUGIN, squad_id=squad_id, home=unused_home
    )
    reexport = plan_export(**arguments)
    written = {item.path for item in reexport.writes}
    assert {"plugin.json", f"plugins/{namespace}/plugin.json"} <= written
    assert reexport.plan.deletes == ()
    apply_export(reexport, confirmed_plan_id=reexport.plan.plan_id)
    validate_installed_export(
        target_root=target, destination=Destination.PLUGIN, squad_id=squad_id, home=unused_home
    )

    uninstall = plan_uninstall_export(
        target_root=target, destination=Destination.PLUGIN, squad_id=squad_id, home=unused_home
    )
    result = apply_uninstall_export(uninstall, confirmed_plan_id=uninstall.plan.plan_id)

    assert result.preserved_modified == ()
    assert not any(path.is_file() for path in target.rglob("*"))


def test_receipt_cannot_claim_a_squad_whose_namespace_extends_its_own(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    target = repository(tmp_path)
    prepared = plan_export(
        manifest=manifest(Destination.PROJECT),
        roster=roster(),
        compilers=compilers,
        target_root=target,
    )
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)
    namespace = squad_namespace(prepared.plan.manifest.squad.id)
    # A squad whose ID is this one's plus "-two" gets the namespace "<ns>-htwo".
    neighbour = f".agents/skills/{namespace}-htwo-role-reader/SKILL.md"
    (target / neighbour).parent.mkdir(parents=True)
    (target / neighbour).write_text("# Another squad's skill\n", encoding="utf-8")
    assert prepared.receipt_path is not None
    claim_in_receipt(target / prepared.receipt_path, target, neighbour)

    with pytest.raises(ExportError, match="not namespaced"):
        plan_uninstall_export(
            target_root=target,
            destination=Destination.PROJECT,
            squad_id=prepared.plan.manifest.squad.id,
        )
    assert (target / neighbour).is_file()


@pytest.mark.parametrize(
    "unwritten_root",
    [
        ".claude/skills/{namespace}--reader/SKILL.md",
        ".codex/skills/{namespace}-role-reader/SKILL.md",
    ],
)
def test_receipt_cannot_claim_a_provider_root_no_export_writes(
    tmp_path: Path, compilers: ProviderCompilers, unwritten_root: str
) -> None:
    target = repository(tmp_path)
    prepared = plan_export(
        manifest=manifest(Destination.PROJECT),
        roster=roster(),
        compilers=compilers,
        target_root=target,
    )
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)
    claimed = unwritten_root.format(namespace=squad_namespace(prepared.plan.manifest.squad.id))
    (target / claimed).parent.mkdir(parents=True)
    (target / claimed).write_text("# The owner's own skill\n", encoding="utf-8")
    assert prepared.receipt_path is not None
    claim_in_receipt(target / prepared.receipt_path, target, claimed)

    with pytest.raises(ExportError, match="not namespaced"):
        plan_uninstall_export(
            target_root=target,
            destination=Destination.PROJECT,
            squad_id=prepared.plan.manifest.squad.id,
        )
    assert (target / claimed).is_file()


@pytest.mark.parametrize(
    "providers",
    [(Provider.CLAUDE,), (Provider.CODEX,), (Provider.CLAUDE, Provider.CODEX)],
    ids=["claude", "codex", "claude-codex"],
)
def test_vendored_skills_and_templates_may_carry_author_placeholders(
    tmp_path: Path, providers: tuple[Provider, ...]
) -> None:
    # Lifecycle skills and templates are copied verbatim from the caller's runtime,
    # so a placeholder in them is content, wherever each provider vendors them.
    runtime = {
        "LICENSE": b"MIT\n",
        "skills/squad-role/SKILL.md": b"---\nname: squad-role\n---\n\nFill {{role_id}}.\n",
        "templates/role-plan.md": b"# Plan for {{role_id}}\n",
        **{
            f"hooks/{name}.sh": b"#!/bin/sh\n"
            for name in ("session-start", "user-prompt-submit", "permission-request")
        },
    }
    target = tmp_path / "portable-plugin"
    target.mkdir()

    prepared = plan_export(
        manifest=manifest(Destination.PLUGIN, providers),
        roster=roster(),
        target_root=target,
        home=tmp_path / "unused-home",
        vendored_files=runtime,
        license_bytes=runtime["LICENSE"],
    )

    vendored = [item.path for item in prepared.writes if b"{{role_id}}" in item.content]
    assert "shared/runtime/templates/role-plan.md" in vendored
    if Provider.CLAUDE in providers:
        assert "templates/role-plan.md" in vendored
    if Provider.CODEX in providers:
        assert "runtime/skills/squad-role/SKILL.md" in vendored


@dataclass(frozen=True)
class VendoringCodex:
    """A Codex adapter that also vendors files under a directory of its own."""

    extra: Mapping[str, bytes]
    authored: tuple[str, ...]
    owned: tuple[OwnedRoot, ...] = (OwnedRoot("vendor/"),)
    inner: CodexAdapter = field(default_factory=CodexAdapter)
    provider: Provider = Provider.CODEX

    def supports(self, destination: Destination) -> bool:
        return self.inner.supports(destination)

    def compile(
        self, squad: SquadManifest, squad_roster: Roster, runtime_files: Mapping[str, bytes]
    ) -> dict[str, bytes]:
        return {**self.inner.compile(squad, squad_roster, runtime_files), **self.extra}

    def layout(self, destination: Destination, namespace: str) -> ArtifactLayout:
        return self.inner.layout(destination, namespace) | ArtifactLayout(
            roots=self.owned, authored=self.authored
        )

    def validate(self, squad: SquadManifest, files: Mapping[str, bytes]) -> None:
        self.inner.validate(squad, files)

    def activation_notes(self, squad: SquadManifest) -> str:
        return self.inner.activation_notes(squad)


def _plan_with(tmp_path: Path, adapter: VendoringCodex) -> None:
    target = tmp_path / "portable-plugin"
    target.mkdir(exist_ok=True)
    plan_export(
        manifest=manifest(Destination.PLUGIN, (Provider.CODEX,)),
        roster=roster(),
        target_root=target,
        home=tmp_path / "unused-home",
        vendored_files={"LICENSE": b"MIT\n"},
        license_bytes=b"MIT\n",
        adapters=AdapterRegistry((ClaudeAdapter(), adapter)),
    )


def test_an_adapter_layout_names_its_authored_directories(tmp_path: Path) -> None:
    # Which files are vendored verbatim is part of an adapter's layout, not a path
    # rule in the engine: a directory the layout marks authored may hold author
    # placeholders, and the same text anywhere else is unfinished generation.
    placeholder = b"# {{role_id}}\n"
    _plan_with(
        tmp_path,
        VendoringCodex(
            extra={"vendor/skills/x/SKILL.md": placeholder}, authored=("vendor/skills/",)
        ),
    )

    with pytest.raises(ExportError, match=r"unresolved placeholder.*vendor/notes\.md"):
        _plan_with(
            tmp_path,
            VendoringCodex(extra={"vendor/notes.md": placeholder}, authored=("vendor/skills/",)),
        )


def test_an_authored_directory_never_widens_ownership(tmp_path: Path) -> None:
    adapter = VendoringCodex(
        extra={"vendor/skills/x/SKILL.md": b"# skill\n"}, authored=("vendor/",), owned=()
    )

    with pytest.raises(ExportError, match=r"not namespaced.*vendor/skills/x/SKILL\.md"):
        _plan_with(tmp_path, adapter)
    assert not ArtifactLayout(authored=("vendor/",)).owns("vendor/skills/x/SKILL.md")


def test_a_namespaced_root_inside_an_authored_directory_stays_generated() -> None:
    # A dual-provider plugin vendors Claude lifecycle skills under skills/, where
    # Codex also writes this squad's generated skills; those are never authored.
    layout = ArtifactLayout(
        roots=(OwnedRoot("skills/"), OwnedRoot("skills/", ("acme-role-",))),
        authored=("skills/",),
    )

    assert layout.is_authored("skills/squad-role/SKILL.md")
    assert not layout.is_authored("skills/acme-role-reader/SKILL.md")
    assert not layout.is_authored("agents/acme--reader.md")


def test_validate_detects_hash_tampering_and_placeholders(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    target = repository(tmp_path)
    prepared = plan_export(
        manifest=manifest(Destination.PROJECT),
        roster=roster(),
        compilers=compilers,
        target_root=target,
    )
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)
    tampered = next(item.path for item in prepared.writes if item.path.endswith(".toml"))
    (target / tampered).write_text("tampered", encoding="utf-8")
    with pytest.raises(ExportError, match="does not match"):
        validate_installed_export(
            target_root=target,
            destination=Destination.PROJECT,
            squad_id=prepared.plan.manifest.squad.id,
        )

    fresh = repository(tmp_path / "other")
    with pytest.raises(ExportError, match="placeholder"):
        plan_export(
            manifest=manifest(Destination.PROJECT, (Provider.CLAUDE,)),
            roster=roster(),
            target_root=fresh,
            compilers=ProviderCompilers(
                claude_agents=lambda squad, _roster: {
                    f"agents/{squad_namespace(squad.squad.id)}--reader.md": (
                        b"{{ROLE_INSTRUCTIONS}}\n"
                    )
                }
            ),
        )


def test_provider_and_engine_owned_collisions_fail_safely(tmp_path: Path) -> None:
    target = tmp_path / "plugin"
    target.mkdir()

    def colliding_plugin(
        squad: SquadManifest, _roster: Roster, _runtime: object
    ) -> dict[str, bytes]:
        return {
            ".claude-plugin/plugin.json": json.dumps(
                {"name": squad_namespace(squad.squad.id)}
            ).encode(),
            ".squad/manifest.json": b"{}\n",
        }

    with pytest.raises(ExportError, match="engine-owned"):
        plan_export(
            manifest=manifest(Destination.PLUGIN, (Provider.CLAUDE,)),
            roster=roster(),
            target_root=target,
            compilers=ProviderCompilers(claude_plugin=colliding_plugin),
        )


def test_a_selected_provider_without_a_registered_adapter_fails_closed(tmp_path: Path) -> None:
    target = repository(tmp_path)
    claude_only = AdapterRegistry((ClaudeAdapter(agents=claude_agents),))

    with pytest.raises(ExportError, match=r"no adapter .*codex.*project"):
        plan_export(
            manifest=manifest(Destination.PROJECT),
            roster=roster(),
            target_root=target,
            adapters=claude_only,
        )
    assert list(target.iterdir()) == [target / ".git"]


def test_an_adapter_asked_for_a_destination_it_cannot_compile_fails_closed(
    tmp_path: Path,
) -> None:
    target = tmp_path / "plugin"
    target.mkdir()

    with pytest.raises(ExportError, match=r"claude adapter cannot compile plugin"):
        plan_export(
            manifest=manifest(Destination.PLUGIN, (Provider.CLAUDE,)),
            roster=roster(),
            target_root=target,
            compilers=ProviderCompilers(claude_agents=claude_agents),
        )


def test_registry_holds_one_adapter_per_provider_and_one_injection_path(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    with pytest.raises(ExportError, match="one adapter per provider"):
        AdapterRegistry((ClaudeAdapter(), ClaudeAdapter()))
    with pytest.raises(ExportError, match="not both"):
        plan_export(
            manifest=manifest(Destination.PROJECT),
            roster=roster(),
            target_root=repository(tmp_path),
            compilers=compilers,
            adapters=AdapterRegistry((ClaudeAdapter(), CodexAdapter())),
        )


def test_reexport_without_a_provider_removes_that_providers_files(tmp_path: Path) -> None:
    # Why receipt ownership spans every registered adapter, not just the selected
    # ones: the old receipt still owns Codex files after Codex is deselected.
    target = repository(tmp_path)
    both = plan_export(manifest=manifest(Destination.PROJECT), roster=roster(), target_root=target)
    apply_export(both, confirmed_plan_id=both.plan.plan_id)
    codex_files = [
        item.path for item in both.writes if item.path.startswith((".codex/", ".agents/"))
    ]
    assert codex_files

    claude_only = plan_export(
        manifest=manifest(Destination.PROJECT, (Provider.CLAUDE,)),
        roster=roster(),
        target_root=target,
    )
    assert sorted(item.path for item in claude_only.plan.deletes) == sorted(codex_files)
    apply_export(claude_only, confirmed_plan_id=claude_only.plan.plan_id)

    assert not any((target / path).exists() for path in codex_files)
    validate_installed_export(
        target_root=target,
        destination=Destination.PROJECT,
        squad_id=claude_only.plan.manifest.squad.id,
    )


@dataclass(frozen=True)
class RelocatedCodex:
    """A Codex adapter that discovers its agents from another directory."""

    inner: CodexAdapter = field(default_factory=CodexAdapter)
    provider: Provider = Provider.CODEX

    def supports(self, destination: Destination) -> bool:
        return self.inner.supports(destination)

    def compile(
        self, squad: SquadManifest, squad_roster: Roster, runtime_files: Mapping[str, bytes]
    ) -> dict[str, bytes]:
        compiled = self.inner.compile(squad, squad_roster, runtime_files)
        return {
            path.replace(".codex/agents/", ".codex/custom/"): content
            for path, content in compiled.items()
        }

    def layout(self, destination: Destination, namespace: str) -> ArtifactLayout:
        return ArtifactLayout(
            roots=(
                OwnedRoot(".codex/custom/", (f"{namespace}--",)),
                OwnedRoot(".agents/skills/", (f"{namespace}-role-",)),
            )
        )

    def validate(self, squad: SquadManifest, files: Mapping[str, bytes]) -> None:
        return None

    def activation_notes(self, squad: SquadManifest) -> str:
        return ""


def test_an_export_made_with_a_custom_registry_validates_and_uninstalls_with_it(
    tmp_path: Path,
) -> None:
    target = repository(tmp_path)
    registry = AdapterRegistry((ClaudeAdapter(), RelocatedCodex()))
    prepared = plan_export(
        manifest=manifest(Destination.PROJECT),
        roster=roster(),
        target_root=target,
        adapters=registry,
    )
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)
    relocated = [item.path for item in prepared.writes if item.path.startswith(".codex/custom/")]
    assert relocated
    squad_id = prepared.plan.manifest.squad.id

    validate_installed_export(
        target_root=target, destination=Destination.PROJECT, squad_id=squad_id, adapters=registry
    )
    uninstall = plan_uninstall_export(
        target_root=target, destination=Destination.PROJECT, squad_id=squad_id, adapters=registry
    )
    apply_uninstall_export(uninstall, confirmed_plan_id=uninstall.plan.plan_id)
    assert not any((target / path).exists() for path in relocated)

    # The built-in registry does not know that directory, so it refuses the receipt
    # rather than guess at ownership.
    reapplied = plan_export(
        manifest=manifest(Destination.PROJECT),
        roster=roster(),
        target_root=target,
        adapters=registry,
    )
    apply_export(reapplied, confirmed_plan_id=reapplied.plan.plan_id)
    with pytest.raises(ExportError, match=r"not namespaced.*\.codex/custom/"):
        plan_uninstall_export(
            target_root=target, destination=Destination.PROJECT, squad_id=squad_id
        )


def test_prepared_contracts_are_frozen(tmp_path: Path, compilers: ProviderCompilers) -> None:
    target = repository(tmp_path)
    prepared = plan_export(
        manifest=manifest(Destination.PROJECT),
        roster=roster(),
        compilers=compilers,
        target_root=target,
    )
    validate_prepared_export(prepared)
    with pytest.raises(FrozenInstanceError):
        prepared.receipt_path = "other.json"  # type: ignore[misc]


def test_cli_plan_and_apply_compare_saved_preview(
    tmp_path: Path, compilers: ProviderCompilers, capsys: pytest.CaptureFixture[str]
) -> None:
    target = repository(tmp_path)
    manifest_path = tmp_path / "manifest.json"
    roster_path = tmp_path / "roster.json"
    plan_path = tmp_path / "plan.json"
    manifest_path.write_text(json.dumps(manifest(Destination.PROJECT).to_dict()), encoding="utf-8")
    roster_path.write_text(json.dumps(roster().to_dict()), encoding="utf-8")
    common = [
        "--manifest",
        str(manifest_path),
        "--roster",
        str(roster_path),
        "--target",
        str(target),
        "--plan-file",
        str(plan_path),
    ]
    print_only = common[:-2]
    assert run_cli(["plan", *print_only], compilers=compilers) == 0
    assert not plan_path.exists()
    assert run_cli(["plan", *common], compilers=compilers) == 0
    plan_id = json.loads(plan_path.read_text(encoding="utf-8"))["plan_id"]
    assert run_cli(["apply", *common, "--confirm-plan-id", plan_id], compilers=compilers) == 0
    assert (target / ".squad/exports/acme-dportability-hdemo/export-receipt.json").exists()
    assert "plan_id" in capsys.readouterr().out


def test_cli_infers_source_root_for_canonical_squad_context(
    tmp_path: Path, compilers: ProviderCompilers
) -> None:
    target = repository(tmp_path)
    squad_dir = target / ".squad"
    squad_dir.mkdir()
    manifest_path = squad_dir / "manifest.json"
    roster_path = squad_dir / "roster.json"
    manifest_path.write_text(json.dumps(manifest(Destination.PROJECT).to_dict()), encoding="utf-8")
    roster_path.write_text(json.dumps(roster().to_dict()), encoding="utf-8")
    (squad_dir / "goal.md").write_text("# Canonical squad goal\n", encoding="utf-8")
    for role in roster().roles:
        (squad_dir / f"role-goal-{role.id}.md").write_text(
            f"# Canonical goal for {role.id}\n", encoding="utf-8"
        )
    plan_path = tmp_path / "context-plan.json"
    common = [
        "--manifest",
        str(manifest_path),
        "--roster",
        str(roster_path),
        "--target",
        str(target),
        "--plan-file",
        str(plan_path),
    ]

    assert run_cli(["plan", *common], compilers=compilers) == 0
    plan_id = json.loads(plan_path.read_text(encoding="utf-8"))["plan_id"]
    assert run_cli(["apply", *common, "--confirm-plan-id", plan_id], compilers=compilers) == 0

    context_root = target / ".squad/exports/acme-dportability-hdemo/context"
    assert (context_root / "squad-goal.md").read_text(encoding="utf-8") == (
        "# Canonical squad goal\n"
    )
    assert (
        json.loads((context_root / "index.json").read_text(encoding="utf-8"))["squad_goal"][
            "status"
        ]
        == "included"
    )


def test_cli_uninstall_requires_saved_exact_preview(
    tmp_path: Path, compilers: ProviderCompilers, capsys: pytest.CaptureFixture[str]
) -> None:
    target = repository(tmp_path)
    prepared = plan_export(
        manifest=manifest(Destination.PROJECT),
        roster=roster(),
        compilers=compilers,
        target_root=target,
    )
    apply_export(prepared, confirmed_plan_id=prepared.plan.plan_id)
    plan_path = tmp_path / "uninstall-plan.json"
    common = [
        "--target",
        str(target),
        "--destination",
        Destination.PROJECT.value,
        "--squad-id",
        prepared.plan.manifest.squad.id,
        "--plan-file",
        str(plan_path),
    ]

    assert run_cli(["uninstall", *common]) == 0
    saved = json.loads(plan_path.read_text(encoding="utf-8"))
    assert saved["deletes"]
    assert run_cli(["uninstall", *common, "--confirm-plan-id", "wrong-plan"]) == 2
    assert "plan ID" in capsys.readouterr().err
    assert run_cli(["uninstall", *common, "--confirm-plan-id", saved["plan_id"]]) == 0
    assert not (target / ".squad/exports/acme-dportability-hdemo/export-receipt.json").exists()
