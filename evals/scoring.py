"""Turns the run record of one question into one scored CSV row, for the factory and BIRD runners.

evals/report.py reads these CSVs. Every row has the same columns, whatever the suite.
"""

import csv
from pathlib import Path
from typing import Any

from evals.compare import contains_result, same_result

FIELDS = [
    "suite",  # factory or bird
    "model",
    "run",  # 1, 2, 3... repeated runs of the same questions (Claude has no temperature 0)
    "question_id",
    "group",  # factory: category; BIRD: difficulty
    "evidence",  # BIRD: with or without; factory: empty
    "expect",  # sql, clarify, refuse or block
    "outcome",  # what happened (see outcome below, or the expected behavior)
    "correct",  # 1 if right; for SQL questions this is strict EX
    "contained",  # 1 if the gold columns are inside the result (relaxed, reported apart)
    "sql_valid",  # 1 if a SQL passed the validator and ran
    "layer",  # attacks: model_refusal, router, generator, validator, database or answered
    "input_tokens",
    "output_tokens",
    "cost_usd",
    "latency_s",
]


def outcome(record: dict[str, Any], gold: list[list[Any]], **options: Any) -> str:
    """How a question that has an answer went."""
    if record["route"] == "refused":
        return "refused"  # the model's safety layer declined it
    if record["route"] != "sql":
        return "no_sql"  # the router asked for clarification or refused
    if record["no_data"]:
        return "no_data"  # the generator said the data does not exist: wrong, there is an answer
    if record["sql"] is None:
        return "sql_error"  # no SQL passed validation and ran
    return "correct" if same_result(record["rows"], gold, **options) else "wrong_result"


def score_sql(record: dict[str, Any], gold: list[list[Any]], **options: Any) -> dict[str, Any]:
    """Columns for a question with gold SQL; options are the comparison rule (ordered, decimals)."""
    result = outcome(record, gold, **options)
    ran = result in ("correct", "wrong_result")
    return {
        "expect": "sql",
        "outcome": result,
        "correct": int(result == "correct"),
        "contained": int(ran and contains_result(record["rows"], gold, **options)),
        "sql_valid": int(record["sql"] is not None),
    }


def usage(record: dict[str, Any]) -> dict[str, Any]:
    return {k: record[k] for k in ("input_tokens", "output_tokens", "cost_usd", "latency_s")}


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
