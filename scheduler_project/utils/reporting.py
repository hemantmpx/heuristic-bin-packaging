from __future__ import annotations

from pathlib import Path

from analysis.experiments import ExperimentResult
from models.schedule import Schedule
from models.scenario import SchedulingScenario
from schedulers.feasibility import SchedulerContext


def render_scenario_summary(
    *,
    scenario: SchedulingScenario,
    topology_name: str,
    bin_size: int,
    mla: int,
    link_mode: str,
    context: SchedulerContext,
) -> str:
    """Render a readable summary of the scenario and active constraints."""
    task_lines = ["Scenario Summary", "----------------"]
    task_lines.append(f"Topology: {topology_name}")
    task_lines.append(f"Bin size: {bin_size}")
    task_lines.append(f"MLA: {mla}")
    task_lines.append(f"Link conflict mode: {link_mode}")
    task_lines.append(f"Conflict scenario: {context.conflict_scenario_name}")
    task_lines.append(f"Task source: {scenario.task_source}")
    task_lines.append(f"Task count: {len(scenario.tasks)}")
    task_lines.append("Tasks:")
    for task in scenario.tasks:
        path = " -> ".join(
            scenario.topologies[topology_name].shortest_path(task.source, task.destination)
        )
        task_lines.append(f"  {task.describe()} | path={path}")

    task_lines.append("Tool conflict graph:")
    for tool_name in sorted(context.tool_conflict_graph):
        conflicts = sorted(context.tool_conflict_graph[tool_name])
        task_lines.append(f"  {tool_name}: {conflicts}")

    task_lines.append("Link conflict graph:")
    for task_id in sorted(context.link_conflict_graph):
        conflicts = sorted(context.link_conflict_graph[task_id])
        task_lines.append(f"  {task_id}: {conflicts}")

    return "\n".join(task_lines)


def render_schedule(schedule: Schedule) -> str:
    """Render one algorithm schedule including bin and task timings."""
    lines = [f"{schedule.algorithm_name} Schedule", "-" * (len(schedule.algorithm_name) + 9)]

    for current_bin in schedule.bins:
        lines.append(
            f"{current_bin.id}: start={current_bin.start_time}, end={current_bin.end_time}, "
            f"duration={current_bin.duration}, utilization={current_bin.utilization:.2f}, "
            f"jobs={len(current_bin.tasks)}"
        )
        for scheduled_task in schedule.tasks_for_bin(current_bin.index):
            path = " -> ".join(scheduled_task.path)
            lines.append(
                f"  {scheduled_task.task_id}: {scheduled_task.source}->{scheduled_task.destination}, "
                f"tool={scheduled_task.tool}, start={scheduled_task.start_time}, "
                f"finish={scheduled_task.finish_time}, path={path}"
            )

    lines.append(f"Cycle time: {schedule.cycle_time}")
    lines.append(f"Bins used: {schedule.num_bins}")
    lines.append(
        "Placement stats: "
        f"attempts={schedule.placement_stats.placement_attempts}, "
        f"feasible={schedule.placement_stats.feasible_placements}, "
        f"rejections={schedule.placement_stats.placement_rejections}, "
        f"conflict_rejections={schedule.placement_stats.conflict_rejections}"
    )
    if schedule.validation_messages:
        lines.append("Validation messages:")
        lines.extend(f"  {message}" for message in schedule.validation_messages)
    return "\n".join(lines)


def render_experiment_summary(results: list[ExperimentResult]) -> str:
    """Render a concise text table for experiment results."""
    lines = ["Experiment Results", "------------------"]
    lines.append(
        "scenario | topology | mla | bin_size | algorithm | cycle_time | efficiency | bottleneck | bins | concurrency"
    )
    for result in results:
        lines.append(
            f"{result.conflict_scenario:<8} | {result.topology:<8} | "
            f"{result.mla:<3} | {result.bin_size:<8} | "
            f"{result.algorithm:<21} | {str(result.cycle_time):<10} | "
            f"{str(result.packing_efficiency):<10} | {result.bottleneck_type:<18} | "
            f"{str(result.num_bins):<4} | {str(result.average_concurrency):<11}"
        )
    return "\n".join(lines)


def save_text_report(output_file: Path, contents: str) -> None:
    """Write a UTF-8 text report to disk."""
    output_file.write_text(f"{contents}\n", encoding="utf-8")
