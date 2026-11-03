"""Constrained policy selection. All monetary values are USD."""

import ctypes as c
import math
import os
import re
from functools import lru_cache

from .schema import Message, Options, Route, Task


def classify(text: str) -> Task:
    if re.search(
        r"\b(def|function|python|javascript|rust|sql|typescript|write code|scrivi codice|debug|programming)\b|```",
        text,
        re.I,
    ):
        return "code"
    if re.search(r"\d\s*[-+*/×]\s*\d", text):
        return "math"
    if re.search(r"\b(what|where|when|who|qual[eiu]?|chi|dove|quando)\b", text, re.I):
        return "lookup"
    return "general"


def tokens(text: str) -> int:
    # Offline proxy for ranking. Real providers report their own tokenizer counts.
    return (len(text.encode()) + 2) // 3


def prompt_size(messages: list[Message]) -> int:
    return 3 + sum(5 + tokens(m.content) for m in messages)


def price(r: Route, prompt: int, output: int) -> float:
    return (r.input_per_m * prompt + r.output_per_m * output) / 1e6


@lru_cache
def native(path: str):
    fn = c.CDLL(path).select_route
    fn.argtypes = [c.POINTER(c.c_double), c.c_size_t, c.c_double, c.c_double, c.c_double]
    fn.restype = c.c_int
    return fn


Row = tuple[float, float, float, float]


def select(rows: list[Row], o: Options) -> int:
    budget = math.inf if o.budget_usd is None else o.budget_usd
    deadline = o.latency_ms or math.inf
    if path := os.getenv("NEXUS_SELECTOR"):
        arr = (c.c_double * (4 * len(rows)))(*(v for row in rows for v in row))
        return native(path)(arr, len(rows), o.quality, budget, deadline)
    return min(
        (
            i
            for i, (loss, q, cost, ms) in enumerate(rows)
            if all(math.isfinite(x) and x >= 0 for x in rows[i])
            and q >= o.quality
            and cost <= budget
            and ms <= deadline
        ),
        key=lambda i: rows[i][0],
        default=-1,
    )
