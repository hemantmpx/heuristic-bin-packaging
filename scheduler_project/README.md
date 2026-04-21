# Scheduler Project

## Overview

This project is a research-oriented prototype for scheduling network measurement tasks into concurrent time bins. It refactors the earlier assignment script into an explicit scheduling model with:

- topology-aware path routing
- explicit tool conflict graphs
- explicit link conflict graphs
- MLA as a real concurrency/regulation constraint
- timed schedule output with bin start/end plus per-task start/finish times
- experiment sweeps across bin sizes, MLA values, topologies, and link-conflict modes

The implementation follows the assignment prompt and research-grounded semantics as closely as practical in a local workstation prototype.

This version also supports scenario-driven conflict modification, experiment sweeps across multiple conflict regimes, and debug logging that exposes why candidate placements are rejected.

It also supports dynamic task generation so larger workloads can be tested without rewriting the input task list by hand.

## Research Alignment and Assumptions

The source paper was not available as a local file in the workspace, so the implementation is aligned to the detailed prompt and uses these explicit assumptions where papers of this type are often abstract:

1. A bin is a concurrent window, not a sequential capacity bucket.
2. Bin feasibility uses `max(current_bin_duration, new_task.execution_time) <= bin_size`, not the sum of durations.
3. Bin duration is the maximum execution time among tasks assigned to that bin.
4. Cycle time is the sum of all bin durations.
5. All tasks in the same bin start at the bin start time by default.
6. Topology-aware link conflict is based on routed path edge overlap on the supplied topology graph.
7. Endpoint-sharing link conflict remains available as a simplified mode for assignment-style comparisons.
8. Tool conflicts are the union of manual conflict input and conflicts derived from tool resource profiles unless configured otherwise.

## Project Structure

```text
scheduler_project/
├── main.py
├── config.py
├── models/
│   ├── server.py
│   ├── tool.py
│   ├── task.py
│   ├── regulation.py
│   ├── schedule_bin.py
│   ├── schedule.py
│   └── scenario.py
├── topology/
│   ├── graph_model.py
│   └── path_utils.py
├── conflicts/
│   ├── tool_conflicts.py
│   ├── link_conflicts.py
│   └── validator.py
├── schedulers/
│   ├── feasibility.py
│   ├── round_robin.py
│   └── heuristic_bin_packing.py
├── analysis/
│   ├── experiments.py
│   ├── metrics.py
│   └── plotting.py
├── utils/
│   ├── input_loader.py
│   ├── reporting.py
│   └── task_generation.py
├── data/
│   ├── sample_assignment.json
│   └── sample_topologies.json
├── outputs/
└── README.md
```

## Domain Model

- `Server`: measurement node identifier
- `Tool`: resource profile for conflict derivation and optional MLA budgeting
- `Task`: measurement job with source, destination, tool, and execution time
- `ScheduleBin`: concurrent bin window with start/end timing
- `Schedule`: timed result with per-task start and finish times

The default sample tasks match the assignment:

- `τ1 = (S1, S2, Pathchar, 20)`
- `τ2 = (S2, S3, Iperf, 10)`
- `τ3 = (S3, S5, H323Beacon, 20)`
- `τ4 = (S5, S1, Iperf, 10)`

Synthetic task generation is also supported for larger runs. Generated tasks:

- draw source and destination nodes from the loaded servers
- choose tools from the configured tool set
- use execution times from a configurable discrete set, defaulting to `5`, `10`, and `20`
- carry task-specific CPU and channel costs derived from the tool baseline profile
- remain valid across the loaded topologies so the existing scheduler can consume them unchanged

## Conflict Modeling

### Tool Conflict Graph

Tool conflicts are explicit adjacency sets. The implementation supports:

- manual conflict graph input
- derived conflicts from tool properties
- merge strategies: `union`, `manual_only`, `derived_only`

Default derived rule:

- two CPU-intensive tools conflict
- two channel-intensive tools conflict
- a tool conflicts with itself only if `strict_mutual_exclusion` is set

Conflict behavior is not hardcoded in the schedulers. It is supplied through input/config and resolved into a graph before scheduling.

Supported tool-conflict scenario controls:

- `manual`: explicit adjacency mapping
- `derive_from_properties`: whether resource-profile conflicts are generated automatically
- `merge_strategy`: `union`, `manual_only`, `derived_only`
- `strictness`: `full`, `self_only`, `none`

This makes it easy to run the same workload under:

- strict conflict scenarios
- relaxed conflict scenarios
- minimal/self-conflict-only scenarios

### Link Conflict Graph

Two modes are implemented:

- `endpoint_sharing`: tasks conflict if they share any endpoint
- `topology_aware`: tasks conflict if their routed paths overlap on at least one physical edge

Supported topology kinds:

- `full_mesh`
- `tree`
- `hybrid`

Explicit task-pair link conflicts can also be injected from input.

## MLA Modeling

MLA is implemented as a real regulation profile:

- baseline: `max_concurrent_jobs`
- optional extended caps: `max_cpu_load`, `max_channel_load`

`MLA = 1` reduces to sequential behavior. Higher MLA values allow additional concurrency only when tasks remain conflict-free and resource caps are respected.

## Algorithms

### Round Robin

Sequential baseline:

- preserves input order
- places one task in each bin
- computes start and finish times in the same report format as the heuristic

### Heuristic Bin Packing

Research-style first-fit decreasing:

1. sort tasks by decreasing execution time
2. scan existing bins in order
3. place the task in the first feasible bin
4. otherwise create a new bin

Feasibility requires:

- no tool conflict
- no link conflict
- MLA compliance
- concurrent bin duration must remain within `bin_size`

## Cycle Time

```text
bin_duration = max(task.execution_time for task in bin)
cycle_time = sum(bin_duration for bin in schedule)
```

## How to Run

From the repository root:

```bash
python3 scheduler_project/main.py
```

From the project directory:

```bash
python3 main.py
```

Useful options:

```bash
python3 main.py --bin-size 20 --mla 2 --topology tree --link-mode topology_aware
python3 main.py --input data/sample_assignment.json --topologies data/sample_topologies.json
python3 main.py --conflict-scenario relaxed
python3 main.py --conflict-scenario minimal --debug
python3 main.py --generate-tasks 20 --bin-size 50
python3 main.py --generate-tasks 40 --task-seed 11 --bin-size 50
```

If `--generate-tasks` is provided without a value, the default generated task count is `40`.

JSON is supported out of the box. YAML input is also supported if `PyYAML` is installed:

```bash
python3 -m pip install pyyaml
```

## Outputs

Running the program writes:

- `outputs/schedules.txt`
- `outputs/results.csv`
- `outputs/graphs.png`

The schedule report includes:

- bin index
- bin start and end
- bin duration
- task assignments
- task start and finish times
- routed path for each task

The experiment CSV includes:

- conflict scenario
- topology
- link conflict mode
- MLA value
- bin size
- algorithm
- cycle time
- packing efficiency
- average bin fill ratio
- number of bins
- average bin utilization
- average concurrency
- max concurrency
- placement attempts and rejections
- bottleneck classification
- validation status

## Experiments

The default experiment sweep runs:

- bin sizes: `10, 20, 30, 40, 50, 60`
- MLA values: `1, 2, 3`
- topologies: `full_mesh`, `tree`, `hybrid`
- link modes: `endpoint_sharing`, `topology_aware`
- conflict scenarios: `strict`, `relaxed`, `minimal`
- algorithms: `Round Robin`, `Heuristic Bin Packing`

The experiment runner computes additional research-facing diagnostics:

- `packing_efficiency = heuristic_cycle_time / round_robin_cycle_time`
- `bottleneck_type`, such as `conflict-dominated`, `bin-size-dominated`, or `regulation-dominated`
- placement attempt statistics, including conflict and bin-size rejections
- concurrency statistics, including average and max concurrency achieved

If larger bin sizes do not improve the schedule, that is reflected in the bottleneck classification so the report can distinguish conflict-limited behavior from true bin-size-limited behavior.

## Dynamic Task Generation

The scheduler can load tasks directly from the input file or generate them dynamically.

CLI-driven generation:

```bash
python3 main.py --generate-tasks 10 --bin-size 50
python3 main.py --generate-tasks 20 --task-seed 3 --bin-size 50
python3 main.py --generate-tasks 40 --bin-size 50
```

Config-driven generation:

```json
{
  "task_generation": {
    "enabled": true,
    "count": 40,
    "seed": 7,
    "execution_time_choices": [20, 10, 5],
    "cpu_cost_factor_range": [0.75, 1.25],
    "channel_cost_factor_range": [0.75, 1.25],
    "id_prefix": "τ"
  }
}
```

When generation is enabled:

- the task count scales automatically from the supplied number
- source and destination endpoints are selected from routable node pairs
- tool selection is distributed across the configured tools
- execution times are drawn from the configured range
- each task gets explicit CPU and channel costs by varying the selected tool's baseline resource profile
- the scheduler, conflict builder, experiments, and plots run on the generated tasks without any scheduler-specific code changes

## Validation

Every produced schedule is checked for:

- tool conflicts inside bins
- link conflicts inside bins
- MLA or resource-cap violations
- bin-duration overflow
- inconsistent start/finish times
- heuristic cycle time exceeding the sequential baseline

## Conflict Scenario Configuration

Conflict scenarios live in the input file under `tool_conflicts.scenarios`. Example:

```json
{
  "tool_conflicts": {
    "default_scenario": "strict",
    "scenarios": [
      {
        "name": "strict",
        "manual": { "Iperf": ["H323Beacon", "Pathchar"] },
        "derive_from_properties": true,
        "merge_strategy": "union",
        "strictness": "full"
      },
      {
        "name": "minimal",
        "manual": { "Iperf": ["Iperf"] },
        "derive_from_properties": false,
        "merge_strategy": "manual_only",
        "strictness": "self_only"
      }
    ]
  }
}
```

The experiment block can then select which scenarios to sweep:

```json
{
  "experiments": {
    "conflict_scenarios": ["strict", "relaxed", "minimal"]
  }
}
```

## Debug Logging

Use `--debug` on the main comparison run to print placement rejection reasons from the feasibility layer. Rejections are classified explicitly, for example:

- `tool_conflict`
- `link_conflict`
- `mla`
- `resource_limit`
- `bin_size`

This is useful when writing the report because it shows whether a schedule is being constrained primarily by conflicts, regulation, or bin-size limits.
