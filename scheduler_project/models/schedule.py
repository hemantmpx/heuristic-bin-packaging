from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from models.schedule_bin import ScheduleBin

if TYPE_CHECKING:
    from topology.graph_model import GraphTopology


@dataclass(frozen=True, slots=True)
class ScheduledTask:
    """Represents a task with assigned start and finish times."""

    task_id: str
    source: str
    destination: str
    tool: str
    execution_time: int
    path: tuple[str, ...]
    bin_index: int
    start_time: int
    finish_time: int


@dataclass(slots=True)
class PlacementStats:
    """Aggregates scheduling attempts and rejection reasons."""

    placement_attempts: int = 0
    feasible_placements: int = 0
    placement_rejections: int = 0
    bin_size_rejections: int = 0
    tool_conflict_rejections: int = 0
    link_conflict_rejections: int = 0
    mla_rejections: int = 0
    resource_rejections: int = 0

    @property
    def conflict_rejections(self) -> int:
        """Return the combined number of tool and link conflict rejections."""
        return self.tool_conflict_rejections + self.link_conflict_rejections

    def record_attempt(self, *, allowed: bool, reason: str) -> None:
        """Record one placement attempt and classify its outcome."""
        self.placement_attempts += 1
        if allowed:
            self.feasible_placements += 1
            return

        self.placement_rejections += 1
        if reason == "bin_size":
            self.bin_size_rejections += 1
        elif reason == "tool_conflict":
            self.tool_conflict_rejections += 1
        elif reason == "link_conflict":
            self.link_conflict_rejections += 1
        elif reason == "mla":
            self.mla_rejections += 1
        elif reason == "resource_limit":
            self.resource_rejections += 1


@dataclass(slots=True)
class Schedule:
    """Represents a complete schedule for one algorithm."""

    algorithm_name: str
    bins: list[ScheduleBin]
    scheduled_tasks: list[ScheduledTask] = field(default_factory=list)
    validation_messages: list[str] = field(default_factory=list)
    placement_stats: PlacementStats = field(default_factory=PlacementStats)
    conflict_scenario: str = "default"

    @property
    def cycle_time(self) -> int:
        """Return the cycle time for the schedule."""
        return sum(current_bin.duration for current_bin in self.bins)

    @property
    def num_bins(self) -> int:
        """Return the number of bins used in the schedule."""
        return len(self.bins)

    def tasks_for_bin(self, bin_index: int) -> list[ScheduledTask]:
        """Return the scheduled tasks assigned to a specific bin."""
        return [
            scheduled_task
            for scheduled_task in self.scheduled_tasks
            if scheduled_task.bin_index == bin_index
        ]

    @classmethod
    def from_bins(
        cls,
        algorithm_name: str,
        bins: list[ScheduleBin],
        topology: "GraphTopology",
        *,
        placement_stats: PlacementStats | None = None,
        conflict_scenario: str = "default",
    ) -> "Schedule":
        """Create a timed schedule from sequentially ordered bins."""
        timed_tasks: list[ScheduledTask] = []
        current_time = 0

        for current_bin in bins:
            current_bin.assign_timing(current_time)
            for task in current_bin.tasks:
                path = topology.shortest_path(task.source, task.destination)
                timed_tasks.append(
                    ScheduledTask(
                        task_id=task.id,
                        source=task.source,
                        destination=task.destination,
                        tool=task.tool,
                        execution_time=task.execution_time,
                        path=path,
                        bin_index=current_bin.index,
                        start_time=current_bin.start_time,
                        finish_time=current_bin.start_time + task.execution_time,
                    )
                )
            current_time = current_bin.end_time

        return cls(
            algorithm_name=algorithm_name,
            bins=bins,
            scheduled_tasks=timed_tasks,
            placement_stats=placement_stats or PlacementStats(),
            conflict_scenario=conflict_scenario,
        )
