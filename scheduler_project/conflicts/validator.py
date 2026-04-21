from __future__ import annotations

from itertools import combinations

from models.schedule import Schedule
from schedulers.feasibility import SchedulerContext, regulation_allows_for_bin


class ScheduleValidationError(ValueError):
    """Raised when a produced schedule violates feasibility constraints."""


def validate_schedule(schedule: Schedule, context: SchedulerContext) -> list[str]:
    """Return a list of validation messages for the schedule."""
    messages: list[str] = []

    for current_bin in schedule.bins:
        if current_bin.duration > current_bin.bin_size:
            messages.append(
                f"{schedule.algorithm_name} {current_bin.id} exceeds bin size "
                f"{current_bin.bin_size} with duration {current_bin.duration}."
            )

        if current_bin.end_time - current_bin.start_time != current_bin.duration:
            messages.append(
                f"{schedule.algorithm_name} {current_bin.id} timing does not match duration."
            )

        if not regulation_allows_for_bin(current_bin, context.tools, context.regulation):
            messages.append(
                f"{schedule.algorithm_name} {current_bin.id} violates MLA or resource caps."
            )

        for left_task, right_task in combinations(current_bin.tasks, 2):
            if right_task.tool in context.tool_conflict_graph.get(left_task.tool, set()):
                messages.append(
                    f"{schedule.algorithm_name} {current_bin.id} contains tool conflict "
                    f"between {left_task.id} and {right_task.id}."
                )

            if right_task.id in context.link_conflict_graph.get(left_task.id, set()):
                messages.append(
                    f"{schedule.algorithm_name} {current_bin.id} contains link conflict "
                    f"between {left_task.id} and {right_task.id}."
                )

        for scheduled_task in schedule.tasks_for_bin(current_bin.index):
            if scheduled_task.start_time != current_bin.start_time:
                messages.append(
                    f"{schedule.algorithm_name} task {scheduled_task.task_id} has inconsistent start time."
                )
            if scheduled_task.finish_time != (
                current_bin.start_time + scheduled_task.execution_time
            ):
                messages.append(
                    f"{schedule.algorithm_name} task {scheduled_task.task_id} has inconsistent finish time."
                )
            if scheduled_task.finish_time > current_bin.end_time:
                messages.append(
                    f"{schedule.algorithm_name} task {scheduled_task.task_id} exceeds its bin end time."
                )

    return messages


def assert_schedule_valid(schedule: Schedule, context: SchedulerContext) -> None:
    """Raise an exception if the schedule violates any validation rule."""
    messages = validate_schedule(schedule, context)
    schedule.validation_messages[:] = messages
    if messages:
        raise ScheduleValidationError("\n".join(messages))
