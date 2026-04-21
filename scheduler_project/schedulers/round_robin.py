from __future__ import annotations

from collections.abc import Sequence

from models.schedule import PlacementStats, Schedule
from models.schedule_bin import ScheduleBin
from models.task import Task
from schedulers.feasibility import SchedulerContext, evaluate_placement
from topology.graph_model import GraphTopology


def schedule_round_robin(
    *,
    tasks: Sequence[Task],
    bin_size: int,
    topology: GraphTopology,
    context: SchedulerContext,
) -> Schedule:
    """Schedule tasks sequentially with one task per bin."""
    sequential_context = context.with_regulation(
        context.regulation.with_overrides(max_concurrent_jobs=1)
    )
    bins: list[ScheduleBin] = []
    placement_stats = PlacementStats()

    for index, task in enumerate(tasks, start=1):
        current_bin = ScheduleBin(index=index, bin_size=bin_size)
        decision = evaluate_placement(task, current_bin, sequential_context)
        placement_stats.record_attempt(allowed=decision.allowed, reason=decision.reason)
        if not decision.allowed:
            raise ValueError(
                f"Round Robin cannot place task '{task.id}' in bin size {bin_size}."
            )
        current_bin.tasks.append(task)
        bins.append(current_bin)

    return Schedule.from_bins(
        "Round Robin",
        bins,
        topology,
        placement_stats=placement_stats,
        conflict_scenario=sequential_context.conflict_scenario_name,
    )
