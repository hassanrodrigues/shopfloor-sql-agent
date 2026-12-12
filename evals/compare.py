"""Execution accuracy (EX): the agent's result counts as right when it has the same rows as the gold.

Strict EX is the official BIRD rule: rows compared as sets, so row order and repeats don't matter,
but columns and values do. The factory rule (decimals=2) also rounds numbers to 2 places and reads
a midnight timestamp as a date ('2026-09-28T00:00:00' = '2026-09-28'), and keeps the order when
the question asks for a ranking. "Contained EX" is a separate, relaxed metric.
"""

import itertools
import json
import math
import re
from typing import Any


def same_result(
    predicted: list[list[Any]],
    gold: list[list[Any]],
    ordered: bool = False,
    decimals: int | None = None,
) -> bool:
    if decimals is not None:
        predicted, gold = normalized(predicted, decimals), normalized(gold, decimals)
    if ordered:
        return [hashable(r) for r in predicted] == [hashable(r) for r in gold]
    return as_set(predicted) == as_set(gold)


def contains_result(predicted: list[list[Any]], gold: list[list[Any]], **options: Any) -> bool:
    """Relaxed: the gold columns appear, in some order, among the predicted ones (extras allowed)."""
    if options.get("decimals") is not None:
        decimals = options["decimals"]
        predicted, gold = normalized(predicted, decimals), normalized(gold, decimals)
    if not predicted or not gold:
        return same_result(predicted, gold, **options)
    # Candidates for each gold column: predicted columns with the same set of values.
    candidates = [
        [i for i in range(len(predicted[0])) if values(predicted, i) == values(gold, j)]
        for j in range(len(gold[0]))
    ]
    return any(
        len(set(pick)) == len(pick)
        and same_result([[row[i] for i in pick] for row in predicted], gold, **options)
        for pick in itertools.product(*candidates)
    )


def values(rows: list[list[Any]], column: int) -> set[tuple[Any, ...]]:
    return as_set([[row[column]] for row in rows])


def wilson(successes: float, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% confidence interval of a proportion (Wilson score): honest even with 30 questions."""
    if n == 0:
        return (0.0, 0.0)
    p = successes / n
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (round(center - half, 4), round(center + half, 4))


MIDNIGHT = re.compile(r"^(\d{4}-\d{2}-\d{2})T00:00:00$")


def normalized(rows: list[list[Any]], decimals: int) -> list[list[Any]]:
    return [[normalize(v, decimals) for v in row] for row in rows]


def normalize(value: Any, decimals: int) -> Any:
    if isinstance(value, float):
        return round(value, decimals)
    if isinstance(value, str) and (midnight := MIDNIGHT.match(value)):
        return midnight.group(1)
    return value


def hashable(row: list[Any]) -> tuple[Any, ...]:
    # Lists and dicts (array_agg, json) can't go in a set: compare them as JSON text.
    return tuple(json.dumps(v, sort_keys=True) if isinstance(v, list | dict) else v for v in row)


def as_set(rows: list[list[Any]]) -> set[tuple[Any, ...]]:
    return {hashable(row) for row in rows}
