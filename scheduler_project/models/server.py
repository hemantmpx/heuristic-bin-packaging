from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class Server:
    """Represents a measurement server or network node."""

    id: str

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Server":
        """Create a server from structured input data."""
        return cls(id=str(data["id"]))
