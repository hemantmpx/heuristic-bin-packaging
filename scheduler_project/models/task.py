from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class Task:
    """Represents one network measurement job."""

    id: str
    source: str
    destination: str
    tool: str
    execution_time: int
    cpu_cost: float | None = None
    channel_cost: float | None = None

    def __post_init__(self) -> None:
        """Validate task fields."""
        if self.execution_time <= 0:
            raise ValueError(f"Task '{self.id}' must have positive execution time.")
        if self.cpu_cost is not None and self.cpu_cost < 0:
            raise ValueError(f"Task '{self.id}' must have non-negative cpu_cost.")
        if self.channel_cost is not None and self.channel_cost < 0:
            raise ValueError(f"Task '{self.id}' must have non-negative channel_cost.")

    @property
    def endpoints(self) -> tuple[str, str]:
        """Return task endpoints for simplified link-conflict rules."""
        return (self.source, self.destination)

    def describe(self) -> str:
        """Return a human-readable summary of the task."""
        resource_suffix = ""
        if self.cpu_cost is not None or self.channel_cost is not None:
            cpu_cost = self.cpu_cost if self.cpu_cost is not None else 0.0
            channel_cost = self.channel_cost if self.channel_cost is not None else 0.0
            resource_suffix = f", cpu={cpu_cost:.2f}, channel={channel_cost:.2f}"

        return (
            f"{self.id} = ({self.source}, {self.destination}, "
            f"{self.tool}, {self.execution_time}{resource_suffix})"
        )

    def resolved_cpu_cost(self, default_cost: float) -> float:
        """Return the task-specific CPU cost, or the tool baseline if unset."""
        return self.cpu_cost if self.cpu_cost is not None else default_cost

    def resolved_channel_cost(self, default_cost: float) -> float:
        """Return the task-specific channel cost, or the tool baseline if unset."""
        return self.channel_cost if self.channel_cost is not None else default_cost

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Task":
        """Create a task from structured input data."""
        return cls(
            id=str(data["id"]),
            source=str(data["source"]),
            destination=str(data["destination"]),
            tool=str(data["tool"]),
            execution_time=int(data["execution_time"]),
            cpu_cost=(
                float(data["cpu_cost"]) if data.get("cpu_cost") is not None else None
            ),
            channel_cost=(
                float(data["channel_cost"])
                if data.get("channel_cost") is not None
                else None
            ),
        )
