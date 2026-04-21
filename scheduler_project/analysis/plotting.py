from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from statistics import fmean

from analysis.experiments import ExperimentResult


def plot_experiment_results(
    results: list[ExperimentResult],
    output_file: Path,
    *,
    default_topology: str,
    default_link_mode: str,
    default_mla: int,
    default_bin_size: int,
    default_conflict_scenario: str,
) -> None:
    """Generate research-style comparison plots and save them to disk."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise SystemExit("Install matplotlib to generate graphs.") from exc

    conflict_slice = _select_conflict_sensitivity_slice(
        results,
        default_topology=default_topology,
        default_link_mode=default_link_mode,
        default_mla=default_mla,
    )

    figure, axes = plt.subplots(2, 2, figsize=(16, 10))
    _plot_cycle_vs_bin_size(
        axes[0][0],
        results,
        conflict_scenario=default_conflict_scenario,
        topology_name=default_topology,
        link_mode=default_link_mode,
        mla_value=default_mla,
    )
    _plot_cycle_vs_mla(
        axes[0][1],
        results,
        conflict_scenario=default_conflict_scenario,
        topology_name=default_topology,
        link_mode=default_link_mode,
        bin_size=default_bin_size,
    )
    _plot_conflict_scenarios(
        axes[1][0],
        results,
        topology_name=conflict_slice[0],
        link_mode=conflict_slice[1],
        mla_value=conflict_slice[2],
    )
    _plot_topology_comparison(
        axes[1][1],
        results,
        conflict_scenario=default_conflict_scenario,
        link_mode=default_link_mode,
        bin_size=default_bin_size,
        mla_value=default_mla,
    )
    figure.tight_layout()
    output_file.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output_file, dpi=200)
    plt.close(figure)


def _select_conflict_sensitivity_slice(
    results: list[ExperimentResult],
    *,
    default_topology: str,
    default_link_mode: str,
    default_mla: int,
) -> tuple[str, str, int]:
    """Choose the topology/link-mode/MLA slice with the clearest scenario separation.

    The goal is to make the conflict-sensitivity subplot informative even when the
    default scenario slice is conflict-insensitive.
    """
    grouped: dict[tuple[str, str, int], dict[int, set[int]]] = defaultdict(
        lambda: defaultdict(set)
    )
    for result in results:
        if (
            not result.valid_schedule
            or result.algorithm != "Heuristic Bin Packing"
            or result.cycle_time is None
        ):
            continue
        grouped[(result.topology, result.link_conflict_mode, result.mla)][
            result.bin_size
        ].add(result.cycle_time)

    best_slice = (default_topology, default_link_mode, default_mla)
    best_score = -1
    for slice_key, by_bin_size in grouped.items():
        distinct_score = sum(max(0, len(cycle_times) - 1) for cycle_times in by_bin_size.values())
        spread_score = sum(
            (max(cycle_times) - min(cycle_times)) if len(cycle_times) > 1 else 0
            for cycle_times in by_bin_size.values()
        )
        score = distinct_score * 1000 + spread_score
        if score > best_score:
            best_score = score
            best_slice = slice_key

    return best_slice


def _plot_cycle_vs_bin_size(
    axis,
    results,
    *,
    conflict_scenario: str,
    topology_name: str,
    link_mode: str,
    mla_value: int,
) -> None:
    """Plot cycle time versus bin size for the default topology and MLA."""
    filtered = [
        result
        for result in results
        if result.valid_schedule
        and result.conflict_scenario == conflict_scenario
        and result.topology == topology_name
        and result.link_conflict_mode == link_mode
        and result.mla == mla_value
        and result.cycle_time is not None
    ]
    if not filtered:
        axis.text(0.5, 0.5, "No data", ha="center", va="center")
        return

    grouped: dict[str, dict[int, int]] = defaultdict(dict)
    for result in filtered:
        grouped[result.algorithm][result.bin_size] = result.cycle_time

    x_values = sorted({result.bin_size for result in filtered})
    for algorithm_name, values in grouped.items():
        axis.plot(
            x_values,
            [values.get(bin_size) for bin_size in x_values],
            marker="o",
            linewidth=2,
            label=algorithm_name,
        )

    axis.set_title(
        f"Cycle Time vs Bin Size\n{conflict_scenario}, {topology_name}, MLA={mla_value}"
    )
    axis.set_xlabel("Bin Size")
    axis.set_ylabel("Cycle Time")
    axis.set_xticks(x_values)
    axis.grid(True, linestyle="--", alpha=0.4)
    axis.legend()


def _plot_cycle_vs_mla(
    axis,
    results,
    *,
    conflict_scenario: str,
    topology_name: str,
    link_mode: str,
    bin_size: int,
) -> None:
    """Plot cycle time versus MLA at a fixed topology and bin size."""
    filtered = [
        result
        for result in results
        if result.valid_schedule
        and result.conflict_scenario == conflict_scenario
        and result.topology == topology_name
        and result.link_conflict_mode == link_mode
        and result.bin_size == bin_size
        and result.cycle_time is not None
    ]
    if not filtered:
        axis.text(0.5, 0.5, "No data", ha="center", va="center")
        return

    grouped: dict[str, dict[int, int]] = defaultdict(dict)
    for result in filtered:
        grouped[result.algorithm][result.mla] = result.cycle_time

    x_values = sorted({result.mla for result in filtered})
    for algorithm_name, values in grouped.items():
        axis.plot(
            x_values,
            [values.get(mla_value) for mla_value in x_values],
            marker="o",
            linewidth=2,
            label=algorithm_name,
        )

    axis.set_title(
        f"Cycle Time vs MLA\n{conflict_scenario}, {topology_name}, bin={bin_size}"
    )
    axis.set_xlabel("MLA")
    axis.set_ylabel("Cycle Time")
    axis.set_xticks(x_values)
    axis.grid(True, linestyle="--", alpha=0.4)
    axis.legend()


def _plot_topology_comparison(
    axis,
    results,
    *,
    conflict_scenario: str,
    link_mode: str,
    bin_size: int,
    mla_value: int,
) -> None:
    """Plot mean cycle time by topology for each algorithm."""
    filtered = [
        result
        for result in results
        if result.valid_schedule
        and result.conflict_scenario == conflict_scenario
        and result.link_conflict_mode == link_mode
        and result.bin_size == bin_size
        and result.mla == mla_value
        and result.cycle_time is not None
    ]
    if not filtered:
        axis.text(0.5, 0.5, "No data", ha="center", va="center")
        return

    topologies = sorted({result.topology for result in filtered})
    algorithms = sorted({result.algorithm for result in filtered})
    x_positions = range(len(topologies))
    bar_width = 0.4

    for index, algorithm_name in enumerate(algorithms):
        y_values = []
        for topology_name in topologies:
            samples = [
                result.cycle_time
                for result in filtered
                if result.algorithm == algorithm_name
                and result.topology == topology_name
                and result.cycle_time is not None
            ]
            y_values.append(fmean(samples) if samples else 0.0)
        shifted_positions = [position + index * bar_width for position in x_positions]
        axis.bar(shifted_positions, y_values, width=bar_width, label=algorithm_name)

    axis.set_title(f"Topology Comparison\nbin={bin_size}, MLA={mla_value}")
    axis.set_xlabel("Topology")
    axis.set_ylabel("Mean Cycle Time")
    axis.set_xticks([position + bar_width / 2 for position in x_positions], topologies)
    axis.grid(True, axis="y", linestyle="--", alpha=0.4)
    axis.legend()


def _plot_conflict_scenarios(
    axis,
    results,
    *,
    topology_name: str,
    link_mode: str,
    mla_value: int,
) -> None:
    """Plot heuristic cycle time vs bin size for each conflict scenario."""
    filtered = [
        result
        for result in results
        if result.valid_schedule
        and result.algorithm == "Heuristic Bin Packing"
        and result.topology == topology_name
        and result.link_conflict_mode == link_mode
        and result.mla == mla_value
        and result.cycle_time is not None
    ]
    if not filtered:
        axis.text(0.5, 0.5, "No data", ha="center", va="center")
        return

    grouped: dict[str, dict[int, int]] = defaultdict(dict)
    for result in filtered:
        grouped[result.conflict_scenario][result.bin_size] = result.cycle_time

    x_values = sorted({result.bin_size for result in filtered})
    for scenario_name, values in grouped.items():
        axis.plot(
            x_values,
            [values.get(bin_size) for bin_size in x_values],
            marker="o",
            linewidth=2,
            label=scenario_name,
        )

    axis.set_title(
        f"Conflict Scenario Sensitivity\n{topology_name}, {link_mode}, MLA={mla_value}"
    )
    axis.set_xlabel("Bin Size")
    axis.set_ylabel("Heuristic Cycle Time")
    axis.set_xticks(x_values)
    axis.grid(True, linestyle="--", alpha=0.4)
    axis.legend()
