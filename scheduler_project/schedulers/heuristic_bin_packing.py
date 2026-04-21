from __future__ import annotations

from collections.abc import Sequence

from models.schedule import PlacementStats, Schedule
from models.schedule_bin import ScheduleBin
from models.task import Task
from schedulers.feasibility import SchedulerContext, evaluate_placement
from topology.graph_model import GraphTopology


def schedule_heuristic_bin_packing(
    *,
    tasks: Sequence[Task],
    bin_size: int,
    topology: GraphTopology,
    context: SchedulerContext,
) -> Schedule:
    """Schedule tasks using first-fit decreasing with research-specific feasibility."""
    bins: list[ScheduleBin] = []
    ordered_tasks = sorted(tasks, key=lambda task: (-task.execution_time, task.id))
    placement_stats = PlacementStats()

    for task in ordered_tasks:
        placed = False
        for current_bin in bins:
            decision = evaluate_placement(task, current_bin, context)
            placement_stats.record_attempt(
                allowed=decision.allowed,
                reason=decision.reason,
            )
            if decision.allowed:
                current_bin.tasks.append(task)
                placed = True
                break

        if placed:
            continue

        new_bin = ScheduleBin(index=len(bins) + 1, bin_size=bin_size)
        decision = evaluate_placement(task, new_bin, context)
        placement_stats.record_attempt(allowed=decision.allowed, reason=decision.reason)
        if not decision.allowed:
            raise ValueError(
                f"Heuristic Bin Packing cannot place task '{task.id}' in bin size {bin_size}."
            )
        new_bin.tasks.append(task)
        bins.append(new_bin)

    return Schedule.from_bins(
        "Heuristic Bin Packing",
        bins,
        topology,
        placement_stats=placement_stats,
        conflict_scenario=context.conflict_scenario_name,
    )
