from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from analysis.metrics import (
    average_bin_fill_ratio,
    average_bin_utilization,
    average_concurrency,
    max_concurrency,
)
from conflicts.link_conflicts import build_link_conflict_graph
from conflicts.tool_conflicts import build_tool_conflict_graph
from conflicts.validator import ScheduleValidationError, assert_schedule_valid
from models.scenario import ConflictScenario, SchedulingScenario
from schedulers.feasibility import SchedulerContext
from schedulers.heuristic_bin_packing import schedule_heuristic_bin_packing
from schedulers.round_robin import schedule_round_robin


@dataclass(frozen=True, slots=True)
class ExperimentResult:
    """Stores the metrics for one experimental configuration."""

    conflict_scenario: str
    topology: str
    link_conflict_mode: str
    mla: int
    bin_size: int
    algorithm: str
    cycle_time: int | None
    num_bins: int | None
    packing_efficiency: float | None
    average_bin_utilization: float | None
    average_bin_fill_ratio: float | None
    average_concurrency: float | None
    max_concurrency: int | None
    placement_attempts: int | None
    feasible_placements: int | None
    placement_rejections: int | None
    conflict_rejections: int | None
    bin_size_rejections: int | None
    mla_rejections: int | None
    resource_rejections: int | None
    bottleneck_type: str
    valid_schedule: bool
    notes: str = ""


def run_experiments(scenario: SchedulingScenario) -> list[ExperimentResult]:
    """Run the configured experiment sweep over topologies, MLA values, and bin sizes."""
    results: list[ExperimentResult] = []
    for conflict_scenario_name in scenario.experiments.conflict_scenarios:
        conflict_scenario = scenario.conflict_scenarios[conflict_scenario_name]
        tool_conflict_graph = build_tool_conflict_graph(
            tools=scenario.tools,
            manual_conflicts=conflict_scenario.tool_conflict_policy.manual_graph,
            derive_from_properties=conflict_scenario.tool_conflict_policy.derive_from_properties,
            merge_strategy=conflict_scenario.tool_conflict_policy.merge_strategy,
            strictness=conflict_scenario.tool_conflict_policy.strictness,
        )

        for topology_name in scenario.experiments.topology_names:
            topology = scenario.topologies[topology_name]
            for link_mode in scenario.experiments.link_conflict_modes:
                link_conflict_graph = build_link_conflict_graph(
                    tasks=scenario.tasks,
                    topology=topology,
                    mode=link_mode,
                    explicit_pairs=scenario.link_conflict_policy.explicit_pairs,
                    merge_explicit=scenario.link_conflict_policy.merge_explicit,
                )
                for mla_value in scenario.experiments.mla_values:
                    regulation = scenario.regulation.with_overrides(
                        max_concurrent_jobs=mla_value
                    )
                    context = SchedulerContext(
                        tools=scenario.tools,
                        regulation=regulation,
                        tool_conflict_graph=tool_conflict_graph,
                        link_conflict_graph=link_conflict_graph,
                        conflict_scenario_name=conflict_scenario_name,
                        debug=False,
                    )
                    for bin_size in scenario.experiments.bin_sizes:
                        round_robin_result = _evaluate_schedule(
                            scenario=scenario,
                            conflict_scenario=conflict_scenario,
                            topology_name=topology_name,
                            link_mode=link_mode,
                            mla_value=mla_value,
                            bin_size=bin_size,
                            context=context,
                            algorithm="Round Robin",
                        )
                        results.append(round_robin_result)

                        heuristic_result = _evaluate_schedule(
                            scenario=scenario,
                            conflict_scenario=conflict_scenario,
                            topology_name=topology_name,
                            link_mode=link_mode,
                            mla_value=mla_value,
                            bin_size=bin_size,
                            context=context,
                            algorithm="Heuristic Bin Packing",
                        )
                        results.append(heuristic_result)

    return _annotate_experiment_results(results)


def save_results_csv(results: list[ExperimentResult], output_file: Path) -> None:
    """Persist experiment results to CSV."""
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with output_file.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=[
                "conflict_scenario",
                "topology",
                "link_conflict_mode",
                "mla",
                "bin_size",
                "algorithm",
                "cycle_time",
                "num_bins",
                "packing_efficiency",
                "average_bin_utilization",
                "average_bin_fill_ratio",
                "average_concurrency",
                "max_concurrency",
                "placement_attempts",
                "feasible_placements",
                "placement_rejections",
                "conflict_rejections",
                "bin_size_rejections",
                "mla_rejections",
                "resource_rejections",
                "bottleneck_type",
                "valid_schedule",
                "notes",
            ],
        )
        writer.writeheader()
        for result in results:
            writer.writerow(asdict(result))


def _evaluate_schedule(
    *,
    scenario: SchedulingScenario,
    conflict_scenario: ConflictScenario,
    topology_name: str,
    link_mode: str,
    mla_value: int,
    bin_size: int,
    context: SchedulerContext,
    algorithm: str,
) -> ExperimentResult:
    """Run one schedule and convert it into experiment metrics."""
    topology = scenario.topologies[topology_name]
    scheduler = (
        schedule_round_robin
        if algorithm == "Round Robin"
        else schedule_heuristic_bin_packing
    )

    try:
        schedule = scheduler(
            tasks=scenario.tasks,
            bin_size=bin_size,
            topology=topology,
            context=context,
        )
        assert_schedule_valid(schedule, context)
    except (ValueError, ScheduleValidationError) as error:
        return ExperimentResult(
            conflict_scenario=conflict_scenario.name,
            topology=topology_name,
            link_conflict_mode=link_mode,
            mla=mla_value,
            bin_size=bin_size,
            algorithm=algorithm,
            cycle_time=None,
            num_bins=None,
            packing_efficiency=None,
            average_bin_utilization=None,
            average_bin_fill_ratio=None,
            average_concurrency=None,
            max_concurrency=None,
            placement_attempts=None,
            feasible_placements=None,
            placement_rejections=None,
            conflict_rejections=None,
            bin_size_rejections=None,
            mla_rejections=None,
            resource_rejections=None,
            bottleneck_type=_infer_failure_bottleneck(str(error)),
            valid_schedule=False,
            notes=str(error),
        )

    placement_stats = schedule.placement_stats
    return ExperimentResult(
        conflict_scenario=conflict_scenario.name,
        topology=topology_name,
        link_conflict_mode=link_mode,
        mla=mla_value,
        bin_size=bin_size,
        algorithm=algorithm,
        cycle_time=schedule.cycle_time,
        num_bins=schedule.num_bins,
        packing_efficiency=None,
        average_bin_utilization=round(average_bin_utilization(schedule), 4),
        average_bin_fill_ratio=round(
            average_bin_fill_ratio(schedule, context.regulation.max_concurrent_jobs),
            4,
        ),
        average_concurrency=round(average_concurrency(schedule), 4),
        max_concurrency=max_concurrency(schedule),
        placement_attempts=placement_stats.placement_attempts,
        feasible_placements=placement_stats.feasible_placements,
        placement_rejections=placement_stats.placement_rejections,
        conflict_rejections=placement_stats.conflict_rejections,
        bin_size_rejections=placement_stats.bin_size_rejections,
        mla_rejections=placement_stats.mla_rejections,
        resource_rejections=placement_stats.resource_rejections,
        bottleneck_type="unknown",
        valid_schedule=True,
        notes="",
    )


def _annotate_experiment_results(
    results: list[ExperimentResult],
) -> list[ExperimentResult]:
    """Add packing efficiency and bottleneck classification after the sweep."""
    baseline_cycle_times: dict[tuple[str, str, str, int, int], int] = {}
    for result in results:
        if result.algorithm == "Round Robin" and result.cycle_time is not None:
            baseline_cycle_times[
                (
                    result.conflict_scenario,
                    result.topology,
                    result.link_conflict_mode,
                    result.mla,
                    result.bin_size,
                )
            ] = result.cycle_time

    grouped_results: dict[tuple[str, str, str, int, str], list[ExperimentResult]] = defaultdict(list)
    for result in results:
        grouped_results[
            (
                result.conflict_scenario,
                result.topology,
                result.link_conflict_mode,
                result.mla,
                result.algorithm,
            )
        ].append(result)

    future_best_cycles: dict[tuple[str, str, str, int, str, int], int | None] = {}
    for group_key, group_results in grouped_results.items():
        sorted_group = sorted(group_results, key=lambda current: current.bin_size, reverse=True)
        best_cycle_time: int | None = None
        for result in sorted_group:
            if result.cycle_time is not None:
                if best_cycle_time is None:
                    best_cycle_time = result.cycle_time
                else:
                    best_cycle_time = min(best_cycle_time, result.cycle_time)
            future_best_cycles[group_key + (result.bin_size,)] = best_cycle_time

    annotated_results: list[ExperimentResult] = []
    for result in results:
        baseline_cycle_time = baseline_cycle_times.get(
            (
                result.conflict_scenario,
                result.topology,
                result.link_conflict_mode,
                result.mla,
                result.bin_size,
            )
        )
        packing_efficiency = _compute_packing_efficiency(result.cycle_time, baseline_cycle_time)
        future_best_cycle = future_best_cycles.get(
            (
                result.conflict_scenario,
                result.topology,
                result.link_conflict_mode,
                result.mla,
                result.algorithm,
                result.bin_size,
            )
        )

        annotated_result = replace(
            result,
            packing_efficiency=packing_efficiency,
            bottleneck_type=_classify_bottleneck(result, future_best_cycle),
        )

        if (
            baseline_cycle_time is not None
            and annotated_result.cycle_time is not None
            and annotated_result.algorithm == "Heuristic Bin Packing"
            and annotated_result.cycle_time > baseline_cycle_time
        ):
            annotated_result = replace(
                annotated_result,
                valid_schedule=False,
                notes=(
                    f"{annotated_result.notes}; heuristic exceeded sequential baseline"
                ).strip("; "),
            )

        annotated_results.append(annotated_result)

    return annotated_results


def _compute_packing_efficiency(
    cycle_time: int | None,
    baseline_cycle_time: int | None,
) -> float | None:
    """Return the cycle-time ratio against the sequential baseline."""
    if cycle_time is None or baseline_cycle_time in (None, 0):
        return None
    return round(cycle_time / baseline_cycle_time, 4)


def _classify_bottleneck(
    result: ExperimentResult,
    future_best_cycle: int | None,
) -> str:
    """Classify whether conflicts, regulation, or bin size dominate the result."""
    if not result.valid_schedule:
        return _infer_failure_bottleneck(result.notes)

    if (
        result.cycle_time is not None
        and future_best_cycle is not None
        and result.cycle_time > future_best_cycle
        and (result.bin_size_rejections or 0) > 0
    ):
        return "bin-size-dominated"

    if (result.bin_size_rejections or 0) > 0 and (result.conflict_rejections or 0) == 0:
        return "bin-size-dominated"

    if (result.conflict_rejections or 0) > 0 and (result.bin_size_rejections or 0) == 0:
        return "conflict-dominated"

    if (result.mla_rejections or 0) > 0 or (result.resource_rejections or 0) > 0:
        if (result.bin_size_rejections or 0) == 0:
            return "regulation-dominated"

    if (
        result.cycle_time is not None
        and future_best_cycle is not None
        and result.cycle_time > future_best_cycle
    ):
        return "mixed"

    if (result.placement_rejections or 0) == 0:
        return "unconstrained"

    return "mixed"


def _infer_failure_bottleneck(notes: str) -> str:
    """Infer the bottleneck type for infeasible configurations."""
    lowered = notes.lower()
    if "bin size" in lowered:
        return "bin-size-dominated"
    if "conflict" in lowered:
        return "conflict-dominated"
    if "mla" in lowered or "resource" in lowered:
        return "regulation-dominated"
    return "infeasible"
