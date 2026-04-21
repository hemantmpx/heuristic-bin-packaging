from __future__ import annotations

from statistics import fmean

from models.schedule import Schedule


def average_bin_utilization(schedule: Schedule) -> float:
    """Return the mean per-bin duration fraction."""
    if not schedule.bins:
        return 0.0
    return fmean(current_bin.utilization for current_bin in schedule.bins)


def average_concurrency(schedule: Schedule) -> float:
    """Return the mean number of concurrent tasks per bin."""
    if not schedule.bins:
        return 0.0
    return fmean(len(current_bin.tasks) for current_bin in schedule.bins)


def max_concurrency(schedule: Schedule) -> int:
    """Return the maximum number of tasks assigned to any bin."""
    return max((len(current_bin.tasks) for current_bin in schedule.bins), default=0)


def average_bin_fill_ratio(schedule: Schedule, max_concurrent_jobs: int) -> float:
    """Return the mean proportion of the MLA concurrency budget used by each bin."""
    if not schedule.bins or max_concurrent_jobs <= 0:
        return 0.0
    return fmean(len(current_bin.tasks) / max_concurrent_jobs for current_bin in schedule.bins)
