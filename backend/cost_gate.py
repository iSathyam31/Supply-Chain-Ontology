"""Cost-plan extraction and approval logic."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CostEstimate:
    """Estimated scan size and whether execution is allowed."""

    estimated: bool
    bytes_scanned: int | None
    approved: bool
    error: str | None = None

    @property
    def gigabytes(self) -> float | None:
        if self.bytes_scanned is None:
            return None
        return self.bytes_scanned / (1024 ** 3)


def estimate_from_plan(plan: Any, threshold_bytes: int) -> CostEstimate:
    """Find a bytes-assigned value in an EXPLAIN JSON plan.

    Snowflake plan shapes can vary by release, so this walks nested objects
    and accepts common bytesAssigned spellings without trusting a missing size.
    """
    bytes_scanned = _find_bytes(plan)
    if bytes_scanned is None:
        return CostEstimate(False, None, False, "No scan byte estimate found in plan.")
    return CostEstimate(True, bytes_scanned, bytes_scanned <= threshold_bytes)


def _find_bytes(value: Any) -> int | None:
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).replace("_", "").lower()
            if normalized in {"bytesassigned", "bytesassignedtotal"}:
                try:
                    return int(child)
                except (TypeError, ValueError):
                    continue
            result = _find_bytes(child)
            if result is not None:
                return result
    elif isinstance(value, list):
        for child in value:
            result = _find_bytes(child)
            if result is not None:
                return result
    return None