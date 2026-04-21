from __future__ import annotations

import argparse
import logging
from pathlib import Path

from analysis.experiments import run_experiments, save_results_csv
from analysis.plotting import plot_experiment_results
from conflicts.link_conflicts import build_link_conflict_graph
from conflicts.tool_conflicts import build_tool_conflict_graph
from conflicts.validator import ScheduleValidationError, assert_schedule_valid
from config import (
    DEFAULT_BIN_SIZE,
    DEFAULT_GENERATED_TASK_COUNT,
    DEFAULT_GRAPH_OUTPUT,
    DEFAULT_INPUT_FILE,
    DEFAULT_MLA,
    DEFAULT_RESULTS_OUTPUT,
    DEFAULT_SCHEDULES_OUTPUT,
    DEFAULT_TOPOLOGIES_FILE,
    LOG_FORMAT,
    OUTPUT_DIR,
)
from schedulers.feasibility import SchedulerContext
from schedulers.heuristic_bin_packing import schedule_heuristic_bin_packing
from schedulers.round_robin import schedule_round_robin
from utils.input_loader import load_scenario
from utils.reporting import (
    render_experiment_summary,
    render_scenario_summary,
    render_schedule,
    save_text_report,
)


LOGGER = logging.getLogger("scheduler_project")


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for the scheduler prototype."""
    parser = argparse.ArgumentParser(
        description="Run the research-faithful network measurement scheduler.",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT_FILE,
        help="Path to the JSON or YAML assignment input file.",
    )
    parser.add_argument(
        "--topologies",
        type=Path,
        default=DEFAULT_TOPOLOGIES_FILE,
        help="Path to the JSON or YAML topology file.",
    )
    parser.add_argument(
        "--topology",
        type=str,
        default=None,
        help="Topology name used for the main printed schedule.",
    )
    parser.add_argument(
        "--bin-size",
        type=int,
        default=DEFAULT_BIN_SIZE,
        help="Bin size for the main printed comparison run.",
    )
    parser.add_argument(
        "--mla",
        type=int,
        default=DEFAULT_MLA,
        help="MLA concurrency limit for the main printed comparison run.",
    )
    parser.add_argument(
        "--link-mode",
        type=str,
        choices=("endpoint_sharing", "topology_aware"),
        default=None,
        help="Link conflict mode for the main printed comparison run.",
    )
    parser.add_argument(
        "--conflict-scenario",
        type=str,
        default=None,
        help="Named tool-conflict scenario for the main printed comparison run.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Print bin-placement rejection reasons during the main comparison run.",
    )
    parser.add_argument(
        "--generate-tasks",
        "--task-count",
        dest="task_count",
        type=int,
        nargs="?",
        const=DEFAULT_GENERATED_TASK_COUNT,
        default=None,
        help=(
            "Generate a synthetic task set. Pass a count explicitly or omit the value "
            f"to use the default of {DEFAULT_GENERATED_TASK_COUNT} tasks."
        ),
    )
    parser.add_argument(
        "--task-seed",
        type=int,
        default=None,
        help="Seed used when generating synthetic tasks.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
        help="Directory where reports, CSVs, and graphs are written.",
    )
    return parser.parse_args()


def configure_logging() -> None:
    """Configure logging for console output."""
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)


def build_scheduler_context(
    scenario,
    topology_name: str,
    mla: int,
    link_mode: str,
    conflict_scenario_name: str,
    *,
    debug: bool = False,
) -> SchedulerContext:
    """Construct the scheduler context for one scenario configuration."""
    conflict_scenario = scenario.conflict_scenarios[conflict_scenario_name]
    regulation = scenario.regulation.with_overrides(max_concurrent_jobs=mla)
    tool_conflict_graph = build_tool_conflict_graph(
        tools=scenario.tools,
        manual_conflicts=conflict_scenario.tool_conflict_policy.manual_graph,
        derive_from_properties=conflict_scenario.tool_conflict_policy.derive_from_properties,
        merge_strategy=conflict_scenario.tool_conflict_policy.merge_strategy,
        strictness=conflict_scenario.tool_conflict_policy.strictness,
    )
    link_conflict_graph = build_link_conflict_graph(
        tasks=scenario.tasks,
        topology=scenario.topologies[topology_name],
        mode=link_mode,
        explicit_pairs=scenario.link_conflict_policy.explicit_pairs,
        merge_explicit=scenario.link_conflict_policy.merge_explicit,
    )
    return SchedulerContext(
        tools=scenario.tools,
        regulation=regulation,
        tool_conflict_graph=tool_conflict_graph,
        link_conflict_graph=link_conflict_graph,
        conflict_scenario_name=conflict_scenario_name,
        debug=debug,
    )


def main() -> None:
    """Run the main scheduler comparison and the experiment suite."""
    args = parse_args()
    configure_logging()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    schedules_output = args.output_dir / DEFAULT_SCHEDULES_OUTPUT.name
    results_output = args.output_dir / DEFAULT_RESULTS_OUTPUT.name
    graph_output = args.output_dir / DEFAULT_GRAPH_OUTPUT.name

    scenario = load_scenario(
        args.input,
        args.topologies,
        task_count_override=args.task_count,
        task_seed_override=args.task_seed,
    )
    topology_name = args.topology or scenario.default_topology_name
    link_mode = args.link_mode or scenario.link_conflict_policy.mode
    conflict_scenario_name = (
        args.conflict_scenario or scenario.default_conflict_scenario_name
    )
    if topology_name not in scenario.topologies:
        raise SystemExit(f"Unknown topology '{topology_name}'.")
    if conflict_scenario_name not in scenario.conflict_scenarios:
        raise SystemExit(f"Unknown conflict scenario '{conflict_scenario_name}'.")

    context = build_scheduler_context(
        scenario=scenario,
        topology_name=topology_name,
        mla=args.mla,
        link_mode=link_mode,
        conflict_scenario_name=conflict_scenario_name,
        debug=args.debug,
    )
    topology = scenario.topologies[topology_name]

    try:
        round_robin_schedule = schedule_round_robin(
            tasks=scenario.tasks,
            bin_size=args.bin_size,
            topology=topology,
            context=context,
        )
        heuristic_schedule = schedule_heuristic_bin_packing(
            tasks=scenario.tasks,
            bin_size=args.bin_size,
            topology=topology,
            context=context,
        )
        assert_schedule_valid(round_robin_schedule, context)
        assert_schedule_valid(heuristic_schedule, context)
    except ScheduleValidationError as error:
        raise SystemExit(str(error)) from error
    except ValueError as error:
        report_sections = [
            render_scenario_summary(
                scenario=scenario,
                topology_name=topology_name,
                bin_size=args.bin_size,
                mla=args.mla,
                link_mode=link_mode,
                context=context,
            ),
            (
                "Requested Schedule\n"
                "------------------\n"
                f"The requested comparison run is infeasible.\nReason: {error}"
            ),
        ]
    else:
        report_sections = [
            render_scenario_summary(
                scenario=scenario,
                topology_name=topology_name,
                bin_size=args.bin_size,
                mla=args.mla,
                link_mode=link_mode,
                context=context,
            ),
            render_schedule(round_robin_schedule),
            render_schedule(heuristic_schedule),
        ]

    schedule_report = "\n\n".join(report_sections)
    LOGGER.info("%s", schedule_report)
    save_text_report(schedules_output, schedule_report)

    experiment_results = run_experiments(scenario)
    LOGGER.info("\n%s", render_experiment_summary(experiment_results))
    save_results_csv(experiment_results, results_output)
    plot_experiment_results(
        experiment_results,
        graph_output,
        default_topology=scenario.default_topology_name,
        default_link_mode=scenario.link_conflict_policy.mode,
        default_mla=scenario.regulation.max_concurrent_jobs,
        default_bin_size=args.bin_size,
        default_conflict_scenario=scenario.default_conflict_scenario_name,
    )
    LOGGER.info("Schedules: %s", schedules_output)
    LOGGER.info("Results CSV: %s", results_output)
    LOGGER.info("Graph: %s", graph_output)


if __name__ == "__main__":
    main()
