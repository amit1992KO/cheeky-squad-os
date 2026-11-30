"""Provider adapters: pure compilers plus the registry the export engine consults."""

from squad_portability.adapters.base import ProviderAdapter
from squad_portability.adapters.claude import (
    ClaudeAdapter,
    claude_role_id,
    compile_claude_agents,
    compile_claude_plugin,
)
from squad_portability.adapters.codex import (
    CodexAdapter,
    codex_role_id,
    compile_codex_agents,
    compile_codex_plugin,
    compile_codex_skills,
)
from squad_portability.adapters.hermes import HermesAdapter, compile_hermes_skills
from squad_portability.adapters.openclaw import OpenClawAdapter, compile_openclaw
from squad_portability.adapters.registry import (
    DEFAULT_ADAPTERS,
    AdapterRegistry,
    ProviderCompilers,
)

__all__ = [
    "DEFAULT_ADAPTERS",
    "AdapterRegistry",
    "ClaudeAdapter",
    "CodexAdapter",
    "HermesAdapter",
    "OpenClawAdapter",
    "ProviderAdapter",
    "ProviderCompilers",
    "claude_role_id",
    "codex_role_id",
    "compile_claude_agents",
    "compile_claude_plugin",
    "compile_codex_agents",
    "compile_codex_plugin",
    "compile_codex_skills",
    "compile_hermes_skills",
    "compile_openclaw",
]
