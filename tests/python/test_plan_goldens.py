"""Characterization goldens for the complete planned write set of real exports.

Each fixture under ``tests/fixtures/plans/`` records, for one provider selection and
one destination, every planned write path with the SHA-256 of its bytes and its
executable bit. The Claude and Codex fixtures were generated once from the engine as
it stood before the provider adapter registry; the Hermes and OpenClaw fixtures once
when those adapters were added. Each was reviewed and committed.

Never regenerate them to make a failing test pass. A mismatch means the engine now
plans a different path or different bytes than it did: treat that as a regression in
the code, not in the fixture.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from squad_portability.adapters import (
    compile_claude_agents,
    compile_claude_plugin,
    compile_codex_agents,
    compile_codex_plugin,
    compile_codex_skills,
)
from squad_portability.contracts import Destination, Provider, SquadManifest
from squad_portability.exporter import ProviderCompilers, plan_export
from squad_portability.migration import load_roster

ROOT = Path(__file__).parents[2]
PORTABLE = ROOT / "tests" / "fixtures" / "portable"
GOLDENS = ROOT / "tests" / "fixtures" / "plans"

LICENSE = b"MIT License\n\nGolden plan fixture license.\n"
# A small, fixed vendored runtime: the goldens must not move when an unrelated
# lifecycle skill or hook in this repository is edited.
RUNTIME: dict[str, bytes] = {
    "LICENSE": LICENSE,
    "commands/squad-workflow.md": b"# Squad workflow\n\nRun the packaged squad.\n",
    "hooks/permission-request.sh": b"#!/bin/sh\nexit 0\n",
    "hooks/session-start.sh": b"#!/bin/sh\nexit 0\n",
    "hooks/user-prompt-submit.sh": b"#!/bin/sh\nexit 0\n",
    "skills/squad-roster/SKILL.md": b"---\nname: squad-roster\n---\n\n# Roster\n",
    "skills/squad-roster/scripts/export.sh": b"#!/bin/sh\necho export\n",
    "templates/role-plan.md": b"# Role plan\n\nList the artifacts you will change.\n",
}
EXECUTABLES = frozenset(path for path in RUNTIME if path.endswith(".sh"))

PROVIDER_SELECTIONS: dict[str, tuple[Provider, ...]] = {
    "claude": (Provider.CLAUDE,),
    "codex": (Provider.CODEX,),
    "claude-codex": (Provider.CLAUDE, Provider.CODEX),
    "hermes": (Provider.HERMES,),
    "openclaw": (Provider.OPENCLAW,),
    "all-four": (Provider.CLAUDE, Provider.CODEX, Provider.HERMES, Provider.OPENCLAW),
}
# Claude and Codex export to every destination, and ``ProviderCompilers`` can
# rebuild their adapters from bare compile functions.
COMPILER_COMBINATIONS = [
    (selection, destination)
    for selection in ("claude", "codex", "claude-codex")
    for destination in (
        Destination.SESSION,
        Destination.PROJECT,
        Destination.USER,
        Destination.PLUGIN,
    )
]
# Hermes supports project and user; OpenClaw, and so all four together, only user.
COMBINATIONS = [
    *COMPILER_COMBINATIONS,
    ("hermes", Destination.PROJECT),
    ("hermes", Destination.USER),
    ("openclaw", Destination.USER),
    ("all-four", Destination.USER),
]


def golden_path(selection: str, destination: Destination) -> Path:
    return GOLDENS / f"{selection}-{destination.value}.json"


def _manifest(providers: tuple[Provider, ...], destination: Destination) -> SquadManifest:
    raw = json.loads((PORTABLE / "manifest-v2.json").read_text(encoding="utf-8"))
    raw["destination"] = destination.value
    raw["providers"] = [provider.value for provider in providers]
    hook_capable = [item for item in providers if item in {Provider.CLAUDE, Provider.CODEX}]
    raw["runtime_owner"] = hook_capable[0].value if hook_capable else "none"
    return SquadManifest.from_dict(raw)


def _real_compilers() -> ProviderCompilers:
    return ProviderCompilers(
        claude_agents=compile_claude_agents,
        claude_plugin=compile_claude_plugin,
        codex_agents=compile_codex_agents,
        codex_skills=compile_codex_skills,
        codex_plugin=compile_codex_plugin,
    )


def _target(destination: Destination, work: Path) -> tuple[Path | None, Path | None]:
    """Return ``(target_root, home)`` for a fresh, empty target of ``destination``."""

    home = work / "home"
    home.mkdir(parents=True)
    if destination is Destination.SESSION:
        return None, None
    if destination is Destination.USER:
        return home, home
    target = work / "target"
    target.mkdir()
    if destination is Destination.PROJECT:
        subprocess.run(["git", "init", "-q", str(target)], check=True)
    return target, home


def plan_summary(
    selection: str,
    destination: Destination,
    work: Path,
    **plan_options: object,
) -> dict[str, object]:
    """Plan a real export into a fresh target under ``work`` and summarize it."""

    providers = PROVIDER_SELECTIONS[selection]
    target_root, home = _target(destination, work)
    plugin = destination is Destination.PLUGIN
    prepared = plan_export(
        manifest=_manifest(providers, destination),
        roster=load_roster(json.loads((PORTABLE / "roster-v2.json").read_text())),
        target_root=target_root,
        home=home,
        source_root=PORTABLE,
        vendored_files=RUNTIME if plugin else {},
        executable_paths=EXECUTABLES if plugin else (),
        license_bytes=LICENSE,
        **plan_options,  # type: ignore[arg-type]
    )
    prompt = prepared.session_prompt
    return {
        "providers": [provider.value for provider in providers],
        "destination": destination.value,
        "session_prompt_sha256": (
            None if prompt is None else hashlib.sha256(prompt.encode()).hexdigest()
        ),
        "writes": [
            {
                "path": item.path,
                "sha256": hashlib.sha256(item.content).hexdigest(),
                "executable": item.executable,
            }
            for item in prepared.writes
        ],
        "deletes": [item.path for item in prepared.plan.deletes],
    }


@pytest.mark.parametrize(
    ("selection", "destination"),
    COMPILER_COMBINATIONS,
    ids=[f"{selection}-{destination.value}" for selection, destination in COMPILER_COMBINATIONS],
)
def test_fresh_export_plan_matches_its_golden(
    tmp_path: Path, selection: str, destination: Destination
) -> None:
    expected = json.loads(golden_path(selection, destination).read_text(encoding="utf-8"))

    actual = plan_summary(selection, destination, tmp_path, compilers=_real_compilers())

    assert actual == expected


@pytest.mark.parametrize(
    ("selection", "destination"),
    COMBINATIONS,
    ids=[f"{selection}-{destination.value}" for selection, destination in COMBINATIONS],
)
def test_default_adapter_registry_plans_the_same_golden(
    tmp_path: Path, selection: str, destination: Destination
) -> None:
    expected = json.loads(golden_path(selection, destination).read_text(encoding="utf-8"))

    assert plan_summary(selection, destination, tmp_path) == expected


def test_every_combination_has_a_golden_and_no_golden_is_orphaned() -> None:
    expected = {golden_path(selection, destination).name for selection, destination in COMBINATIONS}

    assert {path.name for path in GOLDENS.glob("*.json")} == expected
