from __future__ import annotations

from dataclasses import dataclass

from models.regulation import RegulationProfile
from models.server import Server
from models.task import Task
from models.tool import Tool
from topology.graph_model import GraphTopology


@dataclass(slots=True)
class ToolConflictPolicy:
    """Defines how the tool conflict graph is constructed."""

    manual_graph: dict[str, set[str]]
    derive_from_properties: bool = True
    merge_strategy: str = "union"
    strictness: str = "full"


@dataclass(slots=True)
class ConflictScenario:
    """Defines one named tool-conflict configuration for experiments."""

    name: str
    tool_conflict_policy: ToolConflictPolicy
    description: str = ""


@dataclass(slots=True)
class LinkConflictPolicy:
    """Defines how the link conflict graph is constructed."""

    mode: str = "topology_aware"
    explicit_pairs: set[frozenset[str]] | None = None
    merge_explicit: bool = True


@dataclass(slots=True)
class TaskGenerationConfig:
    """Defines how synthetic tasks should be generated for larger experiments."""

    enabled: bool = False
    count: int = 40
    seed: int | None = None
    execution_time_choices: tuple[int, ...] = (5, 10, 20)
    cpu_cost_factor_range: tuple[float, float] = (0.75, 1.25)
    channel_cost_factor_range: tuple[float, float] = (0.75, 1.25)
    id_prefix: str = "task"


@dataclass(slots=True)
class ExperimentConfig:
    """Contains experiment sweeps for the scheduler prototype."""

    bin_sizes: list[int]
    mla_values: list[int]
    topology_names: list[str]
    link_conflict_modes: list[str]
    conflict_scenarios: list[str]


@dataclass(slots=True)
class SchedulingScenario:
    """Bundles the loaded input model for scheduling and experimentation."""

    servers: dict[str, Server]
    tools: dict[str, Tool]
    tasks: list[Task]
    topologies: dict[str, GraphTopology]
    default_topology_name: str
    tool_conflict_policy: ToolConflictPolicy
    conflict_scenarios: dict[str, ConflictScenario]
    default_conflict_scenario_name: str
    link_conflict_policy: LinkConflictPolicy
    regulation: RegulationProfile
    task_generation: TaskGenerationConfig
    experiments: ExperimentConfig
    task_source: str = "input"
