from __future__ import annotations


def normalize_edge(left: str, right: str) -> tuple[str, str]:
    """Return an undirected normalized edge representation."""
    return (left, right) if left <= right else (right, left)


def node_path_to_edges(path: tuple[str, ...]) -> tuple[tuple[str, str], ...]:
    """Convert a node path into a sequence of undirected edges."""
    return tuple(
        normalize_edge(left, right) for left, right in zip(path, path[1:], strict=False)
    )


def paths_overlap(path_one: tuple[str, ...], path_two: tuple[str, ...]) -> bool:
    """Return whether two routed measurement paths share a physical edge."""
    return bool(set(node_path_to_edges(path_one)) & set(node_path_to_edges(path_two)))
