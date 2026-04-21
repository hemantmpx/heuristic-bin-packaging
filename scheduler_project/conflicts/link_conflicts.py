from __future__ import annotations

from collections.abc import Mapping, Sequence

from models.task import Task
from topology.graph_model import GraphTopology
from topology.path_utils import paths_overlap


def endpoint_sharing_conflict(left_task: Task, right_task: Task) -> bool:
    """Return whether two tasks conflict under the simplified endpoint-sharing rule."""
    left_endpoints = {left_task.source, left_task.destination}
    right_endpoints = {right_task.source, right_task.destination}
    return not left_endpoints.isdisjoint(right_endpoints)


def topology_aware_conflict(
    left_task: Task,
    right_task: Task,
    topology: GraphTopology,
) -> bool:
    """Return whether two tasks share an overlapping routed path.

    Research-defensible assumption:
    path overlap is measured on undirected physical links. If two tasks share at least
    one routed edge, they cannot overlap in the same bin under topology-aware mode.
    """
    left_path = topology.shortest_path(left_task.source, left_task.destination)
    right_path = topology.shortest_path(right_task.source, right_task.destination)
    return paths_overlap(left_path, right_path)


def build_link_conflict_graph(
    tasks: Sequence[Task],
    topology: GraphTopology,
    *,
    mode: str,
    explicit_pairs: set[frozenset[str]] | None = None,
    merge_explicit: bool = True,
) -> dict[str, set[str]]:
    """Build a task-level link conflict graph for the selected topology and mode."""
    explicit_pairs = explicit_pairs or set()
    graph = {task.id: set() for task in tasks}

    for index, left_task in enumerate(tasks):
        for right_task in tasks[index + 1 :]:
            explicit_conflict = frozenset({left_task.id, right_task.id}) in explicit_pairs
            if merge_explicit:
                derived_conflict = _evaluate_conflict(
                    left_task=left_task,
                    right_task=right_task,
                    topology=topology,
                    mode=mode,
                )
                has_conflict = explicit_conflict or derived_conflict
            else:
                has_conflict = explicit_conflict

            if has_conflict:
                graph[left_task.id].add(right_task.id)
                graph[right_task.id].add(left_task.id)

    return graph


def _evaluate_conflict(
    *,
    left_task: Task,
    right_task: Task,
    topology: GraphTopology,
    mode: str,
) -> bool:
    """Evaluate one pair of tasks under the selected link conflict mode."""
    if mode == "endpoint_sharing":
        return endpoint_sharing_conflict(left_task, right_task)
    if mode == "topology_aware":
        return topology_aware_conflict(left_task, right_task, topology)
    raise ValueError(f"Unsupported link conflict mode '{mode}'.")
