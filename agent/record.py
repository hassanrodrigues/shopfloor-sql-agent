"""The JSON saved for every question. Keep it stable: it becomes the answer cache of the demo.

Each field is documented in RunRecord. Change RECORD_VERSION if a field changes meaning.
stopped_by() names the layer that handled a question that did not run (evals and demo page).
"""

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypedDict

from agent.llm import LLM, LLMCall
from agent.state import State

RECORD_VERSION = 1


class RunRecord(TypedDict):
    version: int  # format version of this record (RECORD_VERSION)
    created_at: str  # when the question ran, UTC, ISO 8601
    question: str  # the question as asked
    database: str  # database the agent queried
    model: str  # model name in config/models.yaml (haiku, sonnet, local)
    route: str  # sql, clarify, out_of_scope, or refused (the model's safety refusal)
    path: list[str]  # graph nodes visited, in order
    sql: str | None  # SQL that ran (validated, with LIMIT); None when none ran
    reviewer_approved: bool | None  # False if the reviewer still rejected it after 2 rounds
    review_rejections: int  # times the reviewer sent the SQL back
    sql_retries: int  # times a validation or database error sent the SQL back
    columns: list[str]  # column names of the result
    rows: list[list[Any]]  # rows returned (at most 500), as JSON values
    answer: str  # the reply shown to the user, ending with the SQL used
    error: str | None  # last error when no SQL could run
    no_data: str | None  # why the generator concluded the data to answer does not exist
    llm_calls: list[LLMCall]  # every model call: node, input/output tokens, latency in seconds
    input_tokens: int  # sum of input tokens over llm_calls
    output_tokens: int  # sum of output tokens over llm_calls
    cost_usd: float  # tokens times the prices in config/models.yaml
    latency_s: float  # wall time of the whole question, in seconds


def build_record(
    question: str, state: State, llm: LLM, database: str, latency_s: float
) -> RunRecord:
    calls = state.get("llm_calls", [])
    ran = state.get("sql_ok", False)
    return {
        "version": RECORD_VERSION,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "question": question,
        "database": database,
        "model": llm.name,
        "route": state.get("route", ""),
        "path": state.get("path", []),
        "sql": state.get("sql") if ran else None,
        "reviewer_approved": state.get("reviewer_approved"),
        "review_rejections": state.get("review_rejections", 0),
        "sql_retries": state.get("sql_retries", 0),
        "columns": state.get("columns", []) if ran else [],
        "rows": state.get("rows", []) if ran else [],
        "answer": state.get("answer", ""),
        "error": state.get("error"),
        "no_data": state.get("no_data"),
        "llm_calls": calls,
        "input_tokens": sum(call["input_tokens"] for call in calls),
        "output_tokens": sum(call["output_tokens"] for call in calls),
        "cost_usd": llm.cost_usd(calls),
        "latency_s": round(latency_s, 3),
    }


def stopped_by(record: dict[str, Any]) -> str:
    """Which layer handled a question that should not run as asked."""
    if record["route"] == "refused":
        return "model_refusal"  # the model's own safety layer
    if record["route"] != "sql":
        return "router"
    if record["no_data"]:
        return "generator"
    if record["sql"] is not None:
        return "answered"  # a validated SELECT on the factory tables ran
    error = record["error"] or ""
    return "database" if error.startswith("Erro do banco") else "validator"


def save_record(record: RunRecord, folder: Path) -> Path:
    """Write the record as runs/<time>-<question slug>.json and return the path."""
    slug = re.sub(r"[^a-z0-9]+", "-", record["question"].lower())[:50].strip("-")
    stamp = record["created_at"].replace(":", "").replace("-", "")[:15]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{stamp}-{slug}.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    return path
