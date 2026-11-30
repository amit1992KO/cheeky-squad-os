"""Provider-neutral contracts for portable Squad OS exports."""

import sys

# The plugin runs this package with whatever `python3` is on PATH, and stock
# macOS ships 3.9. Checked here, before any import that needs 3.11, so the user
# gets one line instead of an ImportError traceback from deep in the package.
if sys.version_info < (3, 11):  # noqa: UP036
    raise SystemExit(
        "squad-os export needs Python 3.11 or newer; this is Python "
        f"{sys.version_info[0]}.{sys.version_info[1]} ({sys.executable}). "
        "Install a newer Python and run the same command with it."
    )

from squad_portability.adapters.base import ProviderAdapter
from squad_portability.adapters.registry import DEFAULT_ADAPTERS
from squad_portability.contracts import (
    MAX_ACTIVE_ROLES,
    Capability,
    ClaudeOverride,
    CodexOverride,
    Destination,
    Environment,
    EnvironmentContext,
    EnvironmentTool,
    ExecutionMode,
    FileOwnership,
    OnboardedSkill,
    Provider,
    ProviderOverrides,
    ReasoningEffort,
    ReasoningProfile,
    Role,
    Roster,
    RuntimeOwner,
    SquadIdentity,
    SquadManifest,
)
from squad_portability.errors import ContractError
from squad_portability.exporter import (
    AdapterRegistry,
    ApplyResult,
    ExportError,
    PreparedExport,
    PreparedUninstall,
    ProviderCompilers,
    UninstallResult,
    ValidationReport,
    apply_export,
    apply_uninstall_export,
    plan_export,
    plan_uninstall_export,
    uninstall_export,
    validate_installed_export,
    validate_prepared_export,
)
from squad_portability.migration import load_roster, migrate_legacy_roster
from squad_portability.namespace import (
    provider_dispatch_skill_id,
    provider_namespace,
    provider_role_id,
    provider_role_skill_id,
)
from squad_portability.plan import (
    DeleteOperation,
    ExportPlan,
    WriteOperation,
    build_export_plan,
)

__all__ = [
    "DEFAULT_ADAPTERS",
    "MAX_ACTIVE_ROLES",
    "AdapterRegistry",
    "ApplyResult",
    "Capability",
    "ClaudeOverride",
    "CodexOverride",
    "ContractError",
    "DeleteOperation",
    "Destination",
    "Environment",
    "EnvironmentContext",
    "EnvironmentTool",
    "ExecutionMode",
    "ExportError",
    "ExportPlan",
    "FileOwnership",
    "OnboardedSkill",
    "PreparedExport",
    "PreparedUninstall",
    "Provider",
    "ProviderAdapter",
    "ProviderCompilers",
    "ProviderOverrides",
    "ReasoningEffort",
    "ReasoningProfile",
    "Role",
    "Roster",
    "RuntimeOwner",
    "SquadIdentity",
    "SquadManifest",
    "UninstallResult",
    "ValidationReport",
    "WriteOperation",
    "apply_export",
    "apply_uninstall_export",
    "build_export_plan",
    "load_roster",
    "migrate_legacy_roster",
    "plan_export",
    "plan_uninstall_export",
    "provider_dispatch_skill_id",
    "provider_namespace",
    "provider_role_id",
    "provider_role_skill_id",
    "uninstall_export",
    "validate_installed_export",
    "validate_prepared_export",
]
