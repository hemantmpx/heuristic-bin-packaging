from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class RegulationProfile:
    """Defines MLA and optional resource-budget limits for a bin."""

    mode: str = "count"
    max_concurrent_jobs: int = 1
    max_cpu_load: float | None = None
    max_channel_load: float | None = None

    def __post_init__(self) -> None:
        """Validate regulation settings."""
        if self.max_concurrent_jobs <= 0:
            raise ValueError("MLA max_concurrent_jobs must be positive.")

    def with_overrides(
        self,
        *,
        max_concurrent_jobs: int | None = None,
        mode: str | None = None,
        max_cpu_load: float | None = None,
        max_channel_load: float | None = None,
    ) -> "RegulationProfile":
        """Return a copy with selected fields overridden."""
        return RegulationProfile(
            mode=mode if mode is not None else self.mode,
            max_concurrent_jobs=(
                max_concurrent_jobs
                if max_concurrent_jobs is not None
                else self.max_concurrent_jobs
            ),
            max_cpu_load=max_cpu_load if max_cpu_load is not None else self.max_cpu_load,
            max_channel_load=(
                max_channel_load
                if max_channel_load is not None
                else self.max_channel_load
            ),
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RegulationProfile":
        """Create a regulation profile from structured input data."""
        return cls(
            mode=str(data.get("mode", "count")),
            max_concurrent_jobs=int(data.get("max_concurrent_jobs", 1)),
            max_cpu_load=(
                float(data["max_cpu_load"])
                if data.get("max_cpu_load") is not None
                else None
            ),
            max_channel_load=(
                float(data["max_channel_load"])
                if data.get("max_channel_load") is not None
                else None
            ),
        )
