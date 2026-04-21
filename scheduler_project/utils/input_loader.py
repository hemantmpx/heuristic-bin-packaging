from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config import (
    DEFAULT_EXPERIMENT_BIN_SIZES,
    DEFAULT_EXPERIMENT_MLA_VALUES,
    DEFAULT_GENERATED_TASK_CHANNEL_COST_FACTOR_RANGE,
    DEFAULT_GENERATED_TASK_COUNT,
    DEFAULT_GENERATED_TASK_CPU_COST_FACTOR_RANGE,
    DEFAULT_GENERATED_TASK_DURATIONS,
    DEFAULT_LINK_CONFLICT_MODE,
    DEFAULT_TOPOLOGY,
)
from models.regulation import RegulationProfile
from models.scenario import (
    ConflictScenario,
    ExperimentConfig,
    LinkConflictPolicy,
    SchedulingScenario,
    TaskGenerationConfig,
    ToolConflictPolicy,
)
from models.server import Server
from models.task import Task
from models.tool import Tool
from topology.graph_model import GraphTopology
from utils.task_generation import generate_tasks


def load_scenario(
    input_file: Path,
    topology_file: Path | None = None,
    *,
    task_count_override: int | None = None,
    task_seed_override: int | None = None,
) -> SchedulingScenario:
    """Load the full scheduling scenario from JSON or YAML input files."""
    payload = load_serialized_file(input_file)
    topology_payload = (
        load_serialized_file(topology_file)
        if topology_file is not None
        else {"topologies": payload.get("topologies", [])}
    )

    servers = {server.id: server for server in _parse_servers(payload)}
    tools = {tool.name: tool for tool in _parse_tools(payload)}
    topologies = _parse_topologies(topology_payload, servers=set(servers))
    task_generation = _parse_task_generation_config(payload.get("task_generation", {}))
    task_generation = _apply_task_generation_overrides(
        task_generation,
        task_count_override=task_count_override,
        task_seed_override=task_seed_override,
    )
    tasks, task_source = _resolve_tasks(
        payload,
        servers=servers,
        tools=tools,
        topologies=topologies,
        task_generation=task_generation,
    )

    tool_conflicts = payload.get("tool_conflicts", {})
    link_conflicts = payload.get("link_conflicts", {})
    experiments = payload.get("experiments", {})
    default_tool_conflict_policy = _parse_tool_conflict_policy(tool_conflicts)
    conflict_scenarios, default_conflict_scenario_name = _parse_conflict_scenarios(
        tool_conflicts,
        default_tool_conflict_policy,
    )

    default_topology = str(payload.get("default_topology", DEFAULT_TOPOLOGY))
    if default_topology not in topologies:
        raise ValueError(f"Default topology '{default_topology}' is not defined.")

    experiment_conflict_scenarios = [
        str(value)
        for value in experiments.get(
            "conflict_scenarios",
            list(conflict_scenarios),
        )
    ]
    undefined_scenarios = sorted(
        set(experiment_conflict_scenarios) - set(conflict_scenarios)
    )
    if undefined_scenarios:
        raise ValueError(
            f"Experiment conflict scenarios are undefined: {undefined_scenarios}"
        )

    return SchedulingScenario(
        servers=servers,
        tools=tools,
        tasks=tasks,
        topologies=topologies,
        default_topology_name=default_topology,
        tool_conflict_policy=default_tool_conflict_policy,
        conflict_scenarios=conflict_scenarios,
        default_conflict_scenario_name=default_conflict_scenario_name,
        link_conflict_policy=LinkConflictPolicy(
            mode=str(link_conflicts.get("mode", DEFAULT_LINK_CONFLICT_MODE)),
            explicit_pairs={
                frozenset({str(left), str(right)})
                for left, right in link_conflicts.get("explicit_pairs", [])
            },
            merge_explicit=bool(link_conflicts.get("merge_explicit", True)),
        ),
        regulation=RegulationProfile.from_dict(payload.get("mla", {})),
        task_generation=task_generation,
        experiments=ExperimentConfig(
            bin_sizes=[
                int(value)
                for value in experiments.get("bin_sizes", DEFAULT_EXPERIMENT_BIN_SIZES)
            ],
            mla_values=[
                int(value)
                for value in experiments.get("mla_values", DEFAULT_EXPERIMENT_MLA_VALUES)
            ],
            topology_names=[
                str(value) for value in experiments.get("topologies", list(topologies))
            ],
            link_conflict_modes=[
                str(value)
                for value in experiments.get(
                    "link_conflict_modes",
                    [str(link_conflicts.get("mode", DEFAULT_LINK_CONFLICT_MODE))],
                )
            ],
            conflict_scenarios=experiment_conflict_scenarios,
        ),
        task_source=task_source,
    )


def load_serialized_file(path: Path) -> dict[str, Any]:
    """Load a JSON or YAML structured file."""
    suffix = path.suffix.lower()
    contents = path.read_text(encoding="utf-8")
    if suffix == ".json":
        return json.loads(contents)
    if suffix in {".yaml", ".yml"}:
        try:
            import yaml
        except ImportError as exc:
            raise SystemExit(
                "PyYAML is required to load YAML files. Install it with 'python3 -m pip install pyyaml'."
            ) from exc
        return yaml.safe_load(contents)
    raise ValueError(f"Unsupported input format '{path.suffix}'.")


def _parse_servers(payload: dict[str, Any]) -> list[Server]:
    """Parse servers from the input payload."""
    return [Server.from_dict(item) for item in payload["servers"]]


def _parse_tools(payload: dict[str, Any]) -> list[Tool]:
    """Parse tools from the input payload."""
    return [Tool.from_dict(item) for item in payload["tools"]]


def _parse_tasks(
    payload: dict[str, Any],
    *,
    servers: set[str],
    tools: set[str],
) -> list[Task]:
    """Parse tasks and validate referenced servers and tools."""
    tasks = [Task.from_dict(item) for item in payload["tasks"]]
    for task in tasks:
        if task.source not in servers or task.destination not in servers:
            raise ValueError(
                f"Task '{task.id}' references unknown server {task.source}->{task.destination}."
            )
        if task.tool not in tools:
            raise ValueError(f"Task '{task.id}' references unknown tool '{task.tool}'.")
    return tasks


def _resolve_tasks(
    payload: dict[str, Any],
    *,
    servers: dict[str, Server],
    tools: dict[str, Tool],
    topologies: dict[str, GraphTopology],
    task_generation: TaskGenerationConfig,
) -> tuple[list[Task], str]:
    """Return either the input task list or a generated replacement set."""
    if task_generation.enabled:
        tasks = generate_tasks(
            count=task_generation.count,
            server_ids=sorted(servers),
            tools=tools,
            topologies=topologies,
            seed=task_generation.seed,
            execution_time_choices=task_generation.execution_time_choices,
            cpu_cost_factor_range=task_generation.cpu_cost_factor_range,
            channel_cost_factor_range=task_generation.channel_cost_factor_range,
            id_prefix=task_generation.id_prefix,
        )
        return tasks, "generated"

    tasks = _parse_tasks(payload, servers=set(servers), tools=set(tools))
    return tasks, "input"


def _parse_topologies(
    payload: dict[str, Any],
    *,
    servers: set[str],
) -> dict[str, GraphTopology]:
    """Parse topologies and validate their node sets."""
    topologies = {
        topology.name: topology
        for topology in (
            GraphTopology.from_dict(item) for item in payload.get("topologies", [])
        )
    }
    for topology in topologies.values():
        if not set(topology.nodes).issubset(servers):
            raise ValueError(
                f"Topology '{topology.name}' references unknown servers: "
                f"{sorted(set(topology.nodes) - servers)}"
            )
    return topologies


def _parse_tool_conflict_policy(payload: dict[str, Any]) -> ToolConflictPolicy:
    """Parse one tool conflict policy block."""
    return ToolConflictPolicy(
        manual_graph={
            tool_name: set(conflicts)
            for tool_name, conflicts in payload.get("manual", {}).items()
        },
        derive_from_properties=bool(payload.get("derive_from_properties", True)),
        merge_strategy=str(payload.get("merge_strategy", "union")),
        strictness=str(payload.get("strictness", "full")),
    )


def _parse_task_generation_config(payload: dict[str, Any]) -> TaskGenerationConfig:
    """Parse the optional synthetic-task generation block."""
    execution_time_choices = payload.get("execution_time_choices")
    execution_time_range = payload.get("execution_time_range")
    cpu_cost_factor_range = payload.get(
        "cpu_cost_factor_range",
        list(DEFAULT_GENERATED_TASK_CPU_COST_FACTOR_RANGE),
    )
    channel_cost_factor_range = payload.get(
        "channel_cost_factor_range",
        list(DEFAULT_GENERATED_TASK_CHANNEL_COST_FACTOR_RANGE),
    )
    if len(cpu_cost_factor_range) != 2:
        raise ValueError(
            "task_generation.cpu_cost_factor_range must contain [min, max]."
        )
    if len(channel_cost_factor_range) != 2:
        raise ValueError(
            "task_generation.channel_cost_factor_range must contain [min, max]."
        )
    if execution_time_choices is not None:
        parsed_execution_time_choices = tuple(int(value) for value in execution_time_choices)
        if not parsed_execution_time_choices:
            raise ValueError(
                "task_generation.execution_time_choices must contain at least one value."
            )
    elif execution_time_range is not None:
        if len(execution_time_range) != 2:
            raise ValueError(
                "task_generation.execution_time_range must contain [min, max]."
            )
        minimum = int(execution_time_range[0])
        maximum = int(execution_time_range[1])
        if minimum > maximum:
            raise ValueError(
                "task_generation.execution_time_range minimum cannot exceed the maximum."
            )
        parsed_execution_time_choices = tuple(range(minimum, maximum + 1))
    else:
        parsed_execution_time_choices = tuple(DEFAULT_GENERATED_TASK_DURATIONS)

    return TaskGenerationConfig(
        enabled=bool(payload.get("enabled", False)),
        count=int(payload.get("count", DEFAULT_GENERATED_TASK_COUNT)),
        seed=int(payload["seed"]) if payload.get("seed") is not None else None,
        execution_time_choices=parsed_execution_time_choices,
        cpu_cost_factor_range=(
            float(cpu_cost_factor_range[0]),
            float(cpu_cost_factor_range[1]),
        ),
        channel_cost_factor_range=(
            float(channel_cost_factor_range[0]),
            float(channel_cost_factor_range[1]),
        ),
        id_prefix=str(payload.get("id_prefix", "task")),
    )


def _apply_task_generation_overrides(
    task_generation: TaskGenerationConfig,
    *,
    task_count_override: int | None,
    task_seed_override: int | None,
) -> TaskGenerationConfig:
    """Apply CLI-driven task generation overrides without changing scheduler logic."""
    if task_count_override is None and task_seed_override is None:
        return task_generation

    return TaskGenerationConfig(
        enabled=True if task_count_override is not None else task_generation.enabled,
        count=task_count_override if task_count_override is not None else task_generation.count,
        seed=task_seed_override if task_seed_override is not None else task_generation.seed,
        execution_time_choices=task_generation.execution_time_choices,
        cpu_cost_factor_range=task_generation.cpu_cost_factor_range,
        channel_cost_factor_range=task_generation.channel_cost_factor_range,
        id_prefix=task_generation.id_prefix,
    )


def _parse_conflict_scenarios(
    payload: dict[str, Any],
    default_policy: ToolConflictPolicy,
) -> tuple[dict[str, ConflictScenario], str]:
    """Parse named conflict scenarios, with backward-compatible fallback behavior."""
    scenario_payloads = payload.get("scenarios", [])
    conflict_scenarios: dict[str, ConflictScenario] = {}

    for scenario_payload in scenario_payloads:
        scenario_name = str(scenario_payload["name"])
        conflict_scenarios[scenario_name] = ConflictScenario(
            name=scenario_name,
            description=str(scenario_payload.get("description", "")),
            tool_conflict_policy=_parse_tool_conflict_policy(scenario_payload),
        )

    default_name = str(payload.get("default_scenario", "default"))
    if not conflict_scenarios:
        conflict_scenarios[default_name] = ConflictScenario(
            name=default_name,
            description="Default conflict configuration",
            tool_conflict_policy=default_policy,
        )

    if default_name not in conflict_scenarios:
        raise ValueError(f"Default conflict scenario '{default_name}' is not defined.")

    return conflict_scenarios, default_name
