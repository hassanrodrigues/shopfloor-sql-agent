"""Node 4, review_sql: a second model checks that the SQL answers the question and follows the
glossary. A rejection sends it back to the generator, at most MAX_REJECTIONS times.
"""

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.runtime import Runtime
from pydantic import BaseModel

from agent.prompts import question_text, reference_note, render
from agent.state import Context, State

MAX_REJECTIONS = 2  # after the third rejection the last SQL goes ahead, marked as not approved


class Review(BaseModel):
    approved: bool
    reason: str


def review_sql(state: State, runtime: Runtime[Context]) -> State:
    context = runtime.context
    system = render(
        "review_sql",
        context=state.get("context", ""),
        reference_note=reference_note(context.index.reference_date),
    )
    question = f"{question_text(state)}\n\nConsulta:\n```sql\n{state.get('sql', '')}\n```"
    review, call = context.llm.ask_structured(
        "review_sql", [SystemMessage(system), HumanMessage(question)], Review
    )
    rejections = state.get("review_rejections", 0) + (0 if review.approved else 1)
    return {
        "reviewer_approved": review.approved,
        "review_rejections": rejections,
        "feedback": "" if review.approved else f"Revisor: {review.reason}",
        "path": ["review_sql"],
        "llm_calls": [call],
    }
