"""Which adapter compiles each provider's artifacts.

Adding a provider is one adapter module plus one entry in ``DEFAULT_ADAPTERS``.
"""

from __future__ import annotations

from dataclasses import dataclass

from squad_portability.adapters.base import AgentCompiler, PluginCompiler, ProviderAdapter
from squad_portability.adapters.claude import ClaudeAdapter
from squad_portability.adapters.codex import CodexAdapter
from squad_portability.adapters.hermes import HermesAdapter
from squad_portability.adapters.openclaw import OpenClawAdapter
from squad_portability.contracts import Destination, Provider
from squad_portability.errors import ExportError


@dataclass(frozen=True)
class AdapterRegistry:
    """The adapters an export may use: at most one per provider, in provider order."""

    adapters: tuple[ProviderAdapter, ...]

    def __post_init__(self) -> None:
        ordered = tuple(sorted(self.adapters, key=lambda adapter: adapter.provider.value))
        providers = [adapter.provider for adapter in ordered]
        if len(set(providers)) != len(providers):
            raise ExportError("an adapter registry holds at most one adapter per provider")
        object.__setattr__(self, "adapters", ordered)

    def adapter_for(self, provider: Provider, destination: Destination) -> ProviderAdapter:
        """Return the adapter that compiles ``provider`` for ``destination``, or fail closed."""

        adapter = next((item for item in self.adapters if item.provider is provider), None)
        if adapter is None:
            raise ExportError(
                f"no adapter is registered for the {provider.value} provider; "
                f"cannot export to {destination.value}"
            )
        if not adapter.supports(destination):
            raise ExportError(
                f"the {provider.value} adapter cannot compile {destination.value} exports"
            )
        return adapter


DEFAULT_ADAPTERS = AdapterRegistry(
    (ClaudeAdapter(), CodexAdapter(), HermesAdapter(), OpenClawAdapter())
)


@dataclass(frozen=True)
class ProviderCompilers:
    """Compatibility constructor: a Claude and Codex registry from bare compile functions.

    Each field replaces one compile function; a field left ``None`` means that adapter
    cannot compile the destinations it serves. Pass ``adapters=`` an
    ``AdapterRegistry`` instead for anything else.
    """

    claude_agents: AgentCompiler | None = None
    claude_plugin: PluginCompiler | None = None
    codex_agents: AgentCompiler | None = None
    codex_skills: AgentCompiler | None = None
    codex_plugin: PluginCompiler | None = None

    def registry(self) -> AdapterRegistry:
        return AdapterRegistry(
            (
                ClaudeAdapter(agents=self.claude_agents, plugin=self.claude_plugin),
                CodexAdapter(
                    agents=self.codex_agents,
                    skills=self.codex_skills,
                    plugin=self.codex_plugin,
                ),
            )
        )
