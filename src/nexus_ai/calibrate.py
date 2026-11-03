"""Fit conservative per-task quality priors and median route latency from labeled trials."""

import math
from statistics import median

from pydantic import Field

from .schema import Name, Policy, Record, Task


class Trial(Record):
    task: Task
    route: Name
    correct: bool
    ms: float = Field(gt=0, le=3600000)


def lower_bound(wins: int, n: int, z: float = 1.96) -> float:
    """Lower endpoint of the two-sided Wilson score interval for Bernoulli data."""
    if not n:
        return 0
    p = wins / n
    return max(
        0,
        (p + z * z / (2 * n) - z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n))
        / (1 + z * z / n),
    )


def fit(policy: Policy, trials: list[Trial]) -> Policy:
    result = policy.model_copy(deep=True)
    for route in result.routes:
        rows = [t for t in trials if t.route == route.name]
        if not rows:
            raise ValueError(f"no calibration data for {route.name}")
        route.latency_ms = max(1, round(median(t.ms for t in rows)))
        for task in ("general", "lookup", "math", "code"):
            group = [t for t in rows if t.task == task]
            route.quality[task] = lower_bound(sum(t.correct for t in group), len(group))
    return result
