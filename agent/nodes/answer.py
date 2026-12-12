"""Node 7, answer: replies in Portuguese using only the returned rows, and shows the SQL used.

Empty results and failures get a fixed message, without calling the model.
"""

import json

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.runtime import Runtime

from agent.prompts import render
from agent.state import Context, State

MAX_ROWS_IN_PROMPT = 100


def answer(state: State, runtime: Runtime[Context]) -> State:
    if not state.get("sql_ok"):
        error = state.get("feedback", "erro desconhecido")
        text = f"Não consegui montar uma consulta válida para essa pergunta. Último erro: {error}"
        return {"answer": text, "error": error, "path": ["answer"]}
    if not state.get("rows"):
        text = "A consulta não retornou nenhuma linha, então não há dados para responder."
        return {"answer": with_sql(text, state), "path": ["answer"]}
    messages = [SystemMessage(render("answer")), HumanMessage(result_text(state))]
    message, call = runtime.context.llm.ask("answer", messages)
    return {"answer": with_sql(message.text, state), "path": ["answer"], "llm_calls": [call]}


def result_text(state: State) -> str:
    rows = state["rows"]
    shown = rows[:MAX_ROWS_IN_PROMPT]
    note = f" (mostrando as primeiras {len(shown)})" if len(rows) > len(shown) else ""
    lines = [json.dumps(state["columns"], ensure_ascii=False)]
    lines += [json.dumps(row, ensure_ascii=False) for row in shown]
    return (
        f"Pergunta: {state['question']}\n\nConsulta executada:\n```sql\n{state['sql']}\n```\n\n"
        f"Resultado: {len(rows)} linhas{note}. Primeira linha = nomes das colunas.\n"
        + "\n".join(lines)
    )


def with_sql(text: str, state: State) -> str:
    warning = ""
    if state.get("reviewer_approved") is False:
        warning = "\n\nAtenção: o revisor não aprovou esta consulta depois de 2 correções."
    return f"{text.strip()}{warning}\n\nSQL usado:\n```sql\n{state['sql']}\n```"
