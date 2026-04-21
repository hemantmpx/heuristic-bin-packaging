from __future__ import annotations

from dataclasses import dataclass, field

from models.task import Task


@dataclass(slots=True)
class ScheduleBin:
    """Represents one concurrent time window within a schedule cycle."""

    index: int
    bin_size: int
    tasks: list[Task] = field(default_factory=list)
    start_time: int = 0
    end_time: int = 0

    @property
    def id(self) -> str:
        """Return a stable bin identifier."""
        return f"Bin-{self.index}"

    @property
    def duration(self) -> int:
        """Return the concurrent duration of the bin."""
        return max((task.execution_time for task in self.tasks), default=0)

    @property
    def utilization(self) -> float:
        """Return how much of the bin window is actually used."""
        if self.bin_size == 0:
            return 0.0
        return self.duration / self.bin_size

    def projected_duration(self, task: Task) -> int:
        """Return the duration if the task were added to the bin."""
        return max(self.duration, task.execution_time)

    def assign_timing(self, start_time: int) -> None:
        """Assign start and end times once the schedule order is fixed."""
        self.start_time = start_time
        self.end_time = start_time + self.duration
