from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Mapping

from topology.path_utils import normalize_edge


@dataclass(slots=True)
class GraphTopology:
    """Represents a measurement-cluster topology and routing model."""

    name: str
    kind: str
    nodes: tuple[str, ...]
    edges: tuple[tuple[str, str], ...] = ()
    routing: str = "shortest_path"
    adjacency: dict[str, set[str]] = field(init=False, repr=False)
    edge_set: set[tuple[str, str]] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        """Build adjacency maps and validate the topology."""
        if self.kind not in {"full_mesh", "tree", "hybrid"}:
            raise ValueError(f"Unsupported topology kind '{self.kind}'.")

        if self.kind == "full_mesh":
            effective_edges = [
                normalize_edge(left, right)
                for index, left in enumerate(self.nodes)
                for right in self.nodes[index + 1 :]
            ]
        else:
            effective_edges = [normalize_edge(left, right) for left, right in self.edges]

        self.edge_set = set(effective_edges)
        self.adjacency = {node: set() for node in self.nodes}
        for left, right in self.edge_set:
            if left not in self.adjacency or right not in self.adjacency:
                raise ValueError(
                    f"Topology '{self.name}' references unknown node edge {left}-{right}."
                )
            self.adjacency[left].add(right)
            self.adjacency[right].add(left)

        if self.kind == "tree" and len(self.edge_set) != max(len(self.nodes) - 1, 0):
            raise ValueError(
                f"Topology '{self.name}' is marked as tree but edge count is invalid."
            )

    def shortest_path(self, source: str, destination: str) -> tuple[str, ...]:
        """Return the shortest unweighted path between source and destination."""
        if source not in self.adjacency or destination not in self.adjacency:
            raise ValueError(
                f"Unknown node in topology '{self.name}': {source} -> {destination}."
            )

        if source == destination:
            return (source,)

        frontier: deque[tuple[str, tuple[str, ...]]] = deque([(source, (source,))])
        visited = {source}

        while frontier:
            current_node, current_path = frontier.popleft()
            for neighbor in sorted(self.adjacency[current_node]):
                if neighbor in visited:
                    continue
                next_path = current_path + (neighbor,)
                if neighbor == destination:
                    return next_path
                visited.add(neighbor)
                frontier.append((neighbor, next_path))

        raise ValueError(
            f"No path exists in topology '{self.name}' between {source} and {destination}."
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "GraphTopology":
        """Create a topology object from structured input data."""
        return cls(
            name=str(data["name"]),
            kind=str(data["kind"]),
            nodes=tuple(str(node) for node in data["nodes"]),
            edges=tuple((str(left), str(right)) for left, right in data.get("edges", [])),
            routing=str(data.get("routing", "shortest_path")),
        )
