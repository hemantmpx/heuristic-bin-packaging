from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass

from models.regulation import RegulationProfile
from models.schedule_bin import ScheduleBin
from models.task import Task
from models.tool import Tool


LOGGER = logging.getLogger("scheduler_project.scheduler")


@dataclass(frozen=True, slots=True)
class SchedulerContext:
    """Carries shared scheduler constraints and conflict graphs."""

    tools: Mapping[str, Tool]
    regulation: RegulationProfile
    tool_conflict_graph: Mapping[str, set[str]]
    link_conflict_graph: Mapping[str, set[str]]
    conflict_scenario_name: str = "default"
    debug: bool = False

    def with_regulation(self, regulation: RegulationProfile) -> "SchedulerContext":
        """Return a copy with a different regulation profile."""
        return SchedulerContext(
            tools=self.tools,
            regulation=regulation,
            tool_conflict_graph=self.tool_conflict_graph,
            link_conflict_graph=self.link_conflict_graph,
            conflict_scenario_name=self.conflict_scenario_name,
            debug=self.debug,
        )


@dataclass(frozen=True, slots=True)
class PlacementDecision:
    """Describes whether a task can be placed into a candidate bin."""

    allowed: bool
    reason: str = "ok"
    detail: str = ""


def current_cpu_load(schedule_bin: ScheduleBin, tools: Mapping[str, Tool]) -> float:
    """Return the current aggregate CPU load in a bin."""
    return sum(task_cpu_cost(task, tools) for task in schedule_bin.tasks)


def current_channel_load(schedule_bin: ScheduleBin, tools: Mapping[str, Tool]) -> float:
    """Return the current aggregate channel load in a bin."""
    return sum(task_channel_cost(task, tools) for task in schedule_bin.tasks)


def task_cpu_cost(task: Task, tools: Mapping[str, Tool]) -> float:
    """Return the effective CPU cost for one task."""
    return task.resolved_cpu_cost(tools[task.tool].cpu_cost)


def task_channel_cost(task: Task, tools: Mapping[str, Tool]) -> float:
    """Return the effective channel cost for one task."""
    return task.resolved_channel_cost(tools[task.tool].channel_cost)


def regulation_allows_for_bin(
    schedule_bin: ScheduleBin,
    tools: Mapping[str, Tool],
    regulation: RegulationProfile,
) -> bool:
    """Check whether a populated bin respects MLA and resource caps."""
    if len(schedule_bin.tasks) > regulation.max_concurrent_jobs:
        return False

    if regulation.max_cpu_load is not None:
        if current_cpu_load(schedule_bin, tools) > regulation.max_cpu_load:
            return False

    if regulation.max_channel_load is not None:
        if current_channel_load(schedule_bin, tools) > regulation.max_channel_load:
            return False

    return True


def regulation_allows(task: Task, schedule_bin: ScheduleBin, context: SchedulerContext) -> bool:
    """Check whether a task may be added without violating regulation limits."""
    projected_task_count = len(schedule_bin.tasks) + 1
    if projected_task_count > context.regulation.max_concurrent_jobs:
        return False

    projected_cpu = projected_cpu_load(task, schedule_bin, context.tools)
    if context.regulation.max_cpu_load is not None:
        if projected_cpu > context.regulation.max_cpu_load:
            return False

    projected_channel = projected_channel_load(task, schedule_bin, context.tools)
    if context.regulation.max_channel_load is not None:
        if projected_channel > context.regulation.max_channel_load:
            return False

    return True


def evaluate_placement(
    task: Task,
    schedule_bin: ScheduleBin,
    context: SchedulerContext,
) -> PlacementDecision:
    """Return the placement decision together with the first rejection reason."""
    if schedule_bin.projected_duration(task) > schedule_bin.bin_size:
        return _reject(
            context=context,
            task=task,
            schedule_bin=schedule_bin,
            reason="bin_size",
            detail=(
                f"projected_duration={schedule_bin.projected_duration(task)} "
                f"exceeds bin_size={schedule_bin.bin_size}"
            ),
        )

    if not regulation_allows(task, schedule_bin, context):
        return _evaluate_regulation_rejection(task, schedule_bin, context)

    for assigned_task in schedule_bin.tasks:
        if assigned_task.tool in context.tool_conflict_graph.get(task.tool, set()):
            return _reject(
                context=context,
                task=task,
                schedule_bin=schedule_bin,
                reason="tool_conflict",
                detail=f"conflicts with {assigned_task.id} via {task.tool}/{assigned_task.tool}",
            )
        if assigned_task.id in context.link_conflict_graph.get(task.id, set()):
            return _reject(
                context=context,
                task=task,
                schedule_bin=schedule_bin,
                reason="link_conflict",
                detail=f"path overlap with {assigned_task.id}",
            )

    return PlacementDecision(allowed=True)


def _evaluate_regulation_rejection(
    task: Task,
    schedule_bin: ScheduleBin,
    context: SchedulerContext,
) -> PlacementDecision:
    """Return the regulation-specific rejection reason for a candidate placement."""
    projected_task_count = len(schedule_bin.tasks) + 1
    if projected_task_count > context.regulation.max_concurrent_jobs:
        return _reject(
            context=context,
            task=task,
            schedule_bin=schedule_bin,
            reason="mla",
            detail=(
                f"projected_jobs={projected_task_count} exceeds "
                f"mla={context.regulation.max_concurrent_jobs}"
            ),
        )

    projected_cpu = projected_cpu_load(task, schedule_bin, context.tools)
    if context.regulation.max_cpu_load is not None:
        if projected_cpu > context.regulation.max_cpu_load:
            return _reject(
                context=context,
                task=task,
                schedule_bin=schedule_bin,
                reason="resource_limit",
                detail=(
                    f"projected_cpu={projected_cpu:.2f} exceeds "
                    f"max_cpu_load={context.regulation.max_cpu_load:.2f}"
                ),
            )

    projected_channel = projected_channel_load(task, schedule_bin, context.tools)
    if context.regulation.max_channel_load is not None:
        if projected_channel > context.regulation.max_channel_load:
            return _reject(
                context=context,
                task=task,
                schedule_bin=schedule_bin,
                reason="resource_limit",
                detail=(
                    f"projected_channel={projected_channel:.2f} exceeds "
                    f"max_channel_load={context.regulation.max_channel_load:.2f}"
                ),
            )

    return PlacementDecision(allowed=True)


def projected_cpu_load(
    task: Task,
    schedule_bin: ScheduleBin,
    tools: Mapping[str, Tool],
) -> float:
    """Return the projected CPU load after placing a task into a bin."""
    return current_cpu_load(schedule_bin, tools) + task_cpu_cost(task, tools)


def projected_channel_load(
    task: Task,
    schedule_bin: ScheduleBin,
    tools: Mapping[str, Tool],
) -> float:
    """Return the projected channel load after placing a task into a bin."""
    return current_channel_load(schedule_bin, tools) + task_channel_cost(task, tools)


def _reject(
    *,
    context: SchedulerContext,
    task: Task,
    schedule_bin: ScheduleBin,
    reason: str,
    detail: str,
) -> PlacementDecision:
    """Build and optionally log a rejected placement decision."""
    decision = PlacementDecision(allowed=False, reason=reason, detail=detail)
    if context.debug:
        LOGGER.info(
            "Reject task %s from %s under conflict scenario '%s': %s (%s)",
            task.id,
            schedule_bin.id,
            context.conflict_scenario_name,
            reason,
            detail,
        )
    return decision
