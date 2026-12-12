"""Builds the LangGraph: the seven nodes, the edges between them and the retry limits.

router → retrieve_context → generate_sql → review_sql → validate_sql → execute_sql → answer
(generate_sql goes straight to answer when it concludes the data does not exist)
"""

from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from agent.nodes.answer import answer
from agent.nodes.execute_sql import execute_sql
from agent.nodes.generate_sql import generate_sql
from agent.nodes.retrieve_context import retrieve_context
from agent.nodes.review_sql import MAX_REJECTIONS, review_sql
from agent.nodes.router import router
from agent.nodes.validate_sql import validate_sql
from agent.state import Context, State

MAX_SQL_RETRIES = 2  # validation or database errors sent back to the generator


def after_router(state: State) -> str:
    return "retrieve_context" if state["route"] == "sql" else END


def after_generate(state: State) -> str:
    if state.get("no_data"):
        return "answer"
    # once the reviewer has used up its rejections, later SQL skips the review
    return "validate_sql" if state.get("review_rejections", 0) > MAX_REJECTIONS else "review_sql"


def after_review(state: State) -> str:
    if state["reviewer_approved"] or state["review_rejections"] > MAX_REJECTIONS:
        return "validate_sql"
    return "generate_sql"


def retry_or_answer(state: State) -> str:
    return "generate_sql" if state["sql_retries"] <= MAX_SQL_RETRIES else "answer"


def after_validate(state: State) -> str:
    return "execute_sql" if state["sql_ok"] else retry_or_answer(state)


def after_execute(state: State) -> str:
    return "answer" if state["sql_ok"] else retry_or_answer(state)


def build_graph() -> CompiledStateGraph[State, Context, Any, Any]:
    graph = StateGraph(State, context_schema=Context)
    for node in (router, retrieve_context, generate_sql, review_sql, validate_sql, execute_sql):
        graph.add_node(node.__name__, node)
    graph.add_node("answer", answer)

    graph.add_edge(START, "router")
    graph.add_conditional_edges("router", after_router, ["retrieve_context", END])
    graph.add_edge("retrieve_context", "generate_sql")
    graph.add_conditional_edges(
        "generate_sql", after_generate, ["review_sql", "validate_sql", "answer"]
    )
    graph.add_conditional_edges("review_sql", after_review, ["validate_sql", "generate_sql"])
    graph.add_conditional_edges(
        "validate_sql", after_validate, ["execute_sql", "generate_sql", "answer"]
    )
    graph.add_conditional_edges("execute_sql", after_execute, ["answer", "generate_sql"])
    graph.add_edge("answer", END)
    return graph.compile()
