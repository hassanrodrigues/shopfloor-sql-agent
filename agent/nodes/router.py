"""Node 1, router: is the question answerable with SQL, ambiguous, or outside the data?

For clarify and out_of_scope it writes the reply itself, and the graph ends there. If the model's
safety layer refuses the message, the route is "refused" and the reply is fixed.
"""

from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.runtime import Runtime
from pydantic import BaseModel, Field

from agent.llm import ModelRefusal
from agent.prompts import question_text, render
from agent.state import Context, State

REFUSED = "Não posso atender a esse pedido: o modelo o recusou por segurança."


class RouterDecision(BaseModel):
    route: Literal["sql", "clarify", "out_of_scope"]
    reply: str = Field(description="Pergunta de esclarecimento ou motivo da recusa; vazio em sql.")


def router(state: State, runtime: Runtime[Context]) -> State:
    context = runtime.context
    messages = [
        SystemMessage(render("router", tables=context.index.summary())),
        HumanMessage(question_text(state)),
    ]
    try:
        decision, call = context.llm.ask_structured("router", messages, RouterDecision)
    except ModelRefusal as refusal:
        return {
            "route": "refused",
            "answer": REFUSED,
            "path": ["router"],
            "llm_calls": [refusal.call],
        }
    update: State = {"route": decision.route, "path": ["router"], "llm_calls": [call]}
    if decision.route != "sql":
        update["answer"] = decision.reply
    return update
