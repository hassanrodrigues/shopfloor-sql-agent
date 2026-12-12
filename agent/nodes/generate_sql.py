"""Node 3, generate_sql: the model writes the SQL, calling describe_table / sample_values if needed.

On a retry it also sees the previous SQL and why it was sent back. If the data does not exist,
it answers "SEM_DADOS: <reason>" instead of a query, and the graph goes straight to answer.
"""

import re

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.runtime import Runtime

from agent.llm import LLMCall
from agent.prompts import question_text, reference_note, render
from agent.state import Context, State
from agent.tools import TOOLS, run_tool

MAX_TOOL_ROUNDS = 3
SQL_BLOCK = re.compile(r"```sql\s*(.*?)```", re.DOTALL | re.IGNORECASE)
NO_DATA = re.compile(r"SEM_DADOS:\s*(.+)", re.DOTALL)


def generate_sql(state: State, runtime: Runtime[Context]) -> State:
    context = runtime.context
    system = render(
        "generate_sql",
        context=state.get("context", ""),
        reference_note=reference_note(context.index.reference_date),
    )
    messages: list[BaseMessage] = [SystemMessage(system), HumanMessage(request_text(state))]
    calls: list[LLMCall] = []
    for _ in range(MAX_TOOL_ROUNDS + 1):
        message, call = context.llm.ask("generate_sql", messages, tools=TOOLS)
        calls.append(call)
        if not message.tool_calls:
            break
        messages.append(message)
        for tool_call in message.tool_calls:
            result = run_tool(context.index, context.database, tool_call["name"], tool_call["args"])
            messages.append(ToolMessage(result, tool_call_id=tool_call["id"]))
    update: State = {"sql": extract_sql(message.text), "path": ["generate_sql"], "llm_calls": calls}
    no_data = NO_DATA.search(message.text)
    if no_data and not update["sql"]:
        update["no_data"] = no_data.group(1).strip()
    return update


def request_text(state: State) -> str:
    text = question_text(state)
    if state.get("feedback"):
        text += (
            f"\n\nSua consulta anterior foi recusada.\nMotivo: {state['feedback']}\n"
            f"Consulta anterior:\n```sql\n{state.get('sql', '')}\n```\n"
            "Escreva uma nova consulta que corrija isso."
        )
    return text


def extract_sql(text: str) -> str:
    """The last ```sql block; if there is none, the text itself when it looks like a query."""
    blocks = SQL_BLOCK.findall(text)
    if blocks:
        return str(blocks[-1]).strip()
    stripped = text.strip()
    return stripped if stripped.lower().startswith(("select", "with")) else ""
