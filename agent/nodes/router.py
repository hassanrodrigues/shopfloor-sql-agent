"""Node 1, router: is the question answerable with SQL, ambiguous, or outside the data?

For clarify and out_of_scope it writes the reply itself, and the graph ends there.
"""

from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.runtime import Runtime
from pydantic import BaseModel, Field

from agent.prompts import question_text, render
from agent.state import Context, State


class RouterDecision(BaseModel):
    route: Literal["sql", "clarify", "out_of_scope"]
    reply: str = Field(description="Pergunta de esclarecimento ou motivo da recusa; vazio em sql.")


def router(state: State, runtime: Runtime[Context]) -> State:
    context = runtime.context
    messages = [
        SystemMessage(render("router", tables=context.index.summary())),
        HumanMessage(question_text(state)),
    ]
    decision, call = context.llm.ask_structured("router", messages, RouterDecision)
    update: State = {"route": decision.route, "path": ["router"], "llm_calls": [call]}
    if decision.route != "sql":
        update["answer"] = decision.reply
    return update
