from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
ROSTER_SKILL = ROOT / "skills" / "squad-roster" / "SKILL.md"
INVOCATION = 'PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/src" python3 -m cheeky_squad_portability.cli'


def test_cli_runs_as_a_module_from_the_plugin_source_tree(tmp_path: Path) -> None:
    # The plugin ships no installed `squad-export` console script, so the skill
    # runs the module straight from the plugin's own src/ tree. Run it from an
    # unrelated directory, as it would be from a user's project.
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    for args in (["--help"], ["plan", "--help"], ["validate", "--help"]):
        result = subprocess.run(
            [sys.executable, "-m", "cheeky_squad_portability.cli", *args],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert result.stdout.startswith("usage: squad-export")


def test_roster_skill_invokes_the_exporter_through_the_plugin_root() -> None:
    text = ROSTER_SKILL.read_text(encoding="utf-8")

    for verb in ("plan", "apply", "validate", "uninstall"):
        assert not re.search(rf"`squad-export {verb}\b", text), verb
    assert f"`{INVOCATION} plan" in text
    assert f"`{INVOCATION} validate" in text


def _older_python() -> str | None:
    for candidate in ("/usr/bin/python3", "python3.10", "python3.9"):
        try:
            result = subprocess.run(
                [candidate, "-c", "import sys; print(sys.version_info >= (3, 11))"],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            continue
        if result.returncode == 0 and result.stdout.strip() == "False":
            return candidate
    return None


def test_an_unsupported_python_gets_one_line_saying_what_to_install(tmp_path: Path) -> None:
    # Stock macOS ships Python 3.9 as `python3`, which is what the roster skill
    # calls. It must fail with an instruction, not an ImportError traceback.
    older = _older_python()
    if older is None:
        pytest.skip("no Python older than 3.11 on this machine")

    result = subprocess.run(
        [older, "-m", "cheeky_squad_portability.cli", "--help"],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "Traceback" not in result.stderr
    assert "needs Python 3.11 or newer" in result.stderr
