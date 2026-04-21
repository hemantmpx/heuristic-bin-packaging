from __future__ import annotations

import random
from collections.abc import Mapping, Sequence

from models.task import Task
from models.tool import Tool
from topology.graph_model import GraphTopology


def generate_tasks(
    *,
    count: int,
    server_ids: Sequence[str],
    tools: Mapping[str, Tool],
    topologies: Mapping[str, GraphTopology],
    seed: int | None = None,
    execution_time_choices: Sequence[int] = (5, 10, 20),
    cpu_cost_factor_range: tuple[float, float] = (0.75, 1.25),
    channel_cost_factor_range: tuple[float, float] = (0.75, 1.25),
    id_prefix: str = "task",
) -> list[Task]:
    """Generate a synthetic task set that is valid across the loaded topologies.

    Research-faithful prototype assumption:
    generated tasks should remain schedulable inputs, so endpoint pairs are drawn only
    from source/destination combinations that have a valid routed path in every loaded
    topology participating in the scenario.
    """
    if count <= 0:
        raise ValueError("Generated task count must be positive.")
    if not execution_time_choices:
        raise ValueError("At least one execution time choice is required.")
    if any(execution_time <= 0 for execution_time in execution_time_choices):
        raise ValueError("Execution times must be positive.")
    if cpu_cost_factor_range[0] < 0 or channel_cost_factor_range[0] < 0:
        raise ValueError("Task resource cost factors must be non-negative.")
    if cpu_cost_factor_range[0] > cpu_cost_factor_range[1]:
        raise ValueError("CPU cost factor range cannot be inverted.")
    if channel_cost_factor_range[0] > channel_cost_factor_range[1]:
        raise ValueError("Channel cost factor range cannot be inverted.")
    if len(server_ids) < 2:
        raise ValueError("At least two servers are required to generate tasks.")
    if not tools:
        raise ValueError("At least one tool is required to generate tasks.")

    feasible_pairs = _build_feasible_endpoint_pairs(server_ids, topologies)
    if not feasible_pairs:
        raise ValueError("No source/destination pairs are routable across the loaded topologies.")

    rng = random.Random(seed)
    tool_names = sorted(tools)
    tool_cycle = tool_names[:]
    rng.shuffle(tool_cycle)
    normalized_execution_time_choices = tuple(sorted(set(execution_time_choices)))

    tasks: list[Task] = []
    for index in range(count):
        if index % len(tool_cycle) == 0:
            rng.shuffle(tool_cycle)

        source, destination = rng.choice(feasible_pairs)
        tool_name = tool_cycle[index % len(tool_cycle)]
        tool = tools[tool_name]
        execution_time = rng.choice(normalized_execution_time_choices)
        tasks.append(
            Task(
                id=f"{id_prefix}{index + 1}",
                source=source,
                destination=destination,
                tool=tool_name,
                execution_time=execution_time,
                cpu_cost=_sample_task_resource_cost(
                    base_cost=tool.cpu_cost,
                    factor_range=cpu_cost_factor_range,
                    rng=rng,
                ),
                channel_cost=_sample_task_resource_cost(
                    base_cost=tool.channel_cost,
                    factor_range=channel_cost_factor_range,
                    rng=rng,
                ),
            )
        )

    return tasks


def _build_feasible_endpoint_pairs(
    server_ids: Sequence[str],
    topologies: Mapping[str, GraphTopology],
) -> list[tuple[str, str]]:
    """Return endpoint pairs that are connected in every loaded topology."""
    feasible_pairs: list[tuple[str, str]] = []
    for source in server_ids:
        for destination in server_ids:
            if source == destination:
                continue
            if _is_pair_routable_in_all_topologies(source, destination, topologies):
                feasible_pairs.append((source, destination))
    return feasible_pairs


def _is_pair_routable_in_all_topologies(
    source: str,
    destination: str,
    topologies: Mapping[str, GraphTopology],
) -> bool:
    """Return whether an endpoint pair has a valid route in every topology."""
    for topology in topologies.values():
        try:
            topology.shortest_path(source, destination)
        except ValueError:
            return False
    return True


def _sample_task_resource_cost(
    *,
    base_cost: float,
    factor_range: tuple[float, float],
    rng: random.Random,
) -> float:
    """Return one task-level resource cost by varying the tool baseline."""
    return round(base_cost * rng.uniform(*factor_range), 2)
