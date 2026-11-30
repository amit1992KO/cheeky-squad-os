"""Errors reported at portability boundaries."""


class ContractError(ValueError):
    """An input does not conform to a portable squad contract."""


class ExportError(RuntimeError):
    """An export cannot be planned, applied, validated, or removed safely."""
