"""Execution accuracy (EX): the agent's result counts as right when it has the same rows as the gold.

Same rule as the official BIRD evaluator: rows compared as sets, so row order and repeats don't
matter, but column order and values do.
"""

import json
from typing import Any


def same_result(predicted: list[list[Any]], gold: list[list[Any]]) -> bool:
    return as_set(predicted) == as_set(gold)


def as_set(rows: list[list[Any]]) -> set[tuple[Any, ...]]:
    # Lists and dicts (array_agg, json) can't go in a set: compare them as JSON text.
    return {
        tuple(json.dumps(v, sort_keys=True) if isinstance(v, list | dict) else v for v in row)
        for row in rows
    }
