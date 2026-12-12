"""Typed state that flows through the graph, and the context every node can use.

Nodes return only the keys they change; `path` and `llm_calls` accumulate across nodes.
"""

import operator
from dataclasses import dataclass
from typing import Annotated, Any, TypedDict

from agent.index import SchemaIndex
from agent.llm import LLM, LLMCall


class State(TypedDict, total=False):
    question: str
    hint: str  # optional note that comes with the question (BIRD's "evidence")
    route: str  # sql, clarify, out_of_scope, or refused (the model's safety refusal)
    context: str  # tables, columns and glossary entries retrieved for the question
    sql: str  # latest SQL; after validate_sql, the safe version that runs
    no_data: str  # the generator's reason when the data to answer does not exist
    feedback: str  # why the last SQL went back to the generator (reviewer, validator, database)
    reviewer_approved: bool
    review_rejections: int
    sql_ok: bool  # result of the last validation or execution
    sql_retries: int  # times a validation or database error sent the SQL back
    columns: list[str]
    rows: list[list[Any]]
    answer: str
    error: str  # last error, when no SQL could run
    path: Annotated[list[str], operator.add]
    llm_calls: Annotated[list[LLMCall], operator.add]


@dataclass
class Context:
    """Shared by all nodes during a run: the model, the RAG index and the database name."""

    llm: LLM
    index: SchemaIndex
    database: str
