from __future__ import annotations

from collections.abc import Mapping, Sequence

from models.tool import Tool


def _normalize_graph(raw_graph: Mapping[str, Sequence[str]]) -> dict[str, set[str]]:
    """Return a symmetric adjacency map from any mapping-like input."""
    normalized: dict[str, set[str]] = {}
    for tool_name, conflicts in raw_graph.items():
        normalized.setdefault(tool_name, set())
        for conflicting_tool in conflicts:
            normalized[tool_name].add(conflicting_tool)
            normalized.setdefault(conflicting_tool, set()).add(tool_name)
    return normalized


def derive_tool_conflict_graph(tools: Mapping[str, Tool]) -> dict[str, set[str]]:
    """Derive conflicts from tool resource profiles.

    Research-faithful assumption:
    - two CPU-intensive tools conflict
    - two channel-intensive tools conflict
    - a tool conflicts with itself only when strict mutual exclusion is requested
    """
    graph = {tool_name: set() for tool_name in tools}
    tool_list = list(tools.values())

    for index, left_tool in enumerate(tool_list):
        if left_tool.strict_mutual_exclusion:
            graph[left_tool.name].add(left_tool.name)

        for right_tool in tool_list[index + 1 :]:
            cpu_conflict = left_tool.cpu_intensive and right_tool.cpu_intensive
            channel_conflict = (
                left_tool.channel_intensive and right_tool.channel_intensive
            )
            if cpu_conflict or channel_conflict:
                graph[left_tool.name].add(right_tool.name)
                graph[right_tool.name].add(left_tool.name)

    return graph


def build_tool_conflict_graph(
    tools: Mapping[str, Tool],
    manual_conflicts: Mapping[str, Sequence[str]] | None = None,
    *,
    derive_from_properties: bool = True,
    merge_strategy: str = "union",
    strictness: str = "full",
) -> dict[str, set[str]]:
    """Build the final tool conflict graph.

    Supported merge strategies:
    - union: merge manual and derived conflicts
    - manual_only: use only explicit conflicts
    - derived_only: ignore manual conflicts
    """
    manual_graph = _normalize_graph(manual_conflicts or {})
    derived_graph = derive_tool_conflict_graph(tools) if derive_from_properties else {
        tool_name: set() for tool_name in tools
    }

    if merge_strategy == "manual_only":
        base_graph = {tool_name: set() for tool_name in tools}
        for tool_name, conflicts in manual_graph.items():
            base_graph.setdefault(tool_name, set()).update(conflicts)
        return apply_conflict_strictness(base_graph, strictness)

    if merge_strategy == "derived_only":
        return apply_conflict_strictness(derived_graph, strictness)

    if merge_strategy != "union":
        raise ValueError(f"Unsupported merge strategy '{merge_strategy}'.")

    union_graph = {tool_name: set() for tool_name in tools}
    for graph in (derived_graph, manual_graph):
        for tool_name, conflicts in graph.items():
            union_graph.setdefault(tool_name, set()).update(conflicts)
    return apply_conflict_strictness(union_graph, strictness)


def apply_conflict_strictness(
    graph: Mapping[str, set[str]],
    strictness: str,
) -> dict[str, set[str]]:
    """Apply a strictness policy to an already-built conflict graph.

    Supported strictness values:
    - full: retain all configured conflicts
    - self_only: retain only self-conflicts
    - none: remove all tool conflicts
    """
    normalized = {tool_name: set(conflicts) for tool_name, conflicts in graph.items()}

    if strictness == "full":
        return normalized

    if strictness == "self_only":
        return {
            tool_name: ({tool_name} if tool_name in conflicts else set())
            for tool_name, conflicts in normalized.items()
        }

    if strictness == "none":
        return {tool_name: set() for tool_name in normalized}

    raise ValueError(f"Unsupported conflict strictness '{strictness}'.")
