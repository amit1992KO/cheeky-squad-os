"""Provider-neutral contracts for portable cheeky-squad-os exports."""

import sys

# The plugin runs this package with whatever `python3` is on PATH, and stock
# macOS ships 3.9. Checked here, before any import that needs 3.11, so the user
# gets one line instead of an ImportError traceback from deep in the package.
if sys.version_info < (3, 11):  # noqa: UP036
    raise SystemExit(
        "cheeky-squad-os export needs Python 3.11 or newer; this is Python "
        f"{sys.version_info[0]}.{sys.version_info[1]} ({sys.executable}). "
        "Install a newer Python and run the same command with it."
    )

from cheeky_squad_portability.contracts import (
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
from cheeky_squad_portability.errors import ContractError
from cheeky_squad_portability.exporter import (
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
from cheeky_squad_portability.migration import load_roster, migrate_legacy_roster
from cheeky_squad_portability.namespace import (
    provider_dispatch_skill_id,
    provider_namespace,
    provider_role_id,
    provider_role_skill_id,
)
from cheeky_squad_portability.plan import (
    DeleteOperation,
    ExportPlan,
    WriteOperation,
    build_export_plan,
)

__all__ = [
    "MAX_ACTIVE_ROLES",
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
