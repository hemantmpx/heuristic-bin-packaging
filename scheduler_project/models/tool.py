from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class Tool:
    """Represents a measurement tool and its contention profile."""

    name: str
    cpu_intensive: bool = False
    channel_intensive: bool = False
    strict_mutual_exclusion: bool = False
    cpu_cost: float = 0.0
    channel_cost: float = 0.0

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Tool":
        """Create a tool from structured input data."""
        cpu_intensive = bool(data.get("cpu_intensive", False))
        channel_intensive = bool(data.get("channel_intensive", False))
        return cls(
            name=str(data["name"]),
            cpu_intensive=cpu_intensive,
            channel_intensive=channel_intensive,
            strict_mutual_exclusion=bool(data.get("strict_mutual_exclusion", False)),
            cpu_cost=float(data.get("cpu_cost", 1.0 if cpu_intensive else 0.0)),
            channel_cost=float(
                data.get("channel_cost", 1.0 if channel_intensive else 0.0)
            ),
        )
