"""Node 7, answer: replies in Portuguese using only the returned rows, and shows the SQL used.

Failures and "no data" get a fixed message without the model; empty results still go to the model, so a
relative period ("ontem") is spelled out even when nothing was found.
"""

import json

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.runtime import Runtime

from agent.prompts import reference_note, render
from agent.state import Context, State

MAX_ROWS_IN_PROMPT = 100


def answer(state: State, runtime: Runtime[Context]) -> State:
    if state.get("no_data"):
        text = f"Não encontrei no banco os dados para responder: {state['no_data']}"
        return {"answer": text, "path": ["answer"]}
    if not state.get("sql_ok"):
        error = state.get("feedback", "erro desconhecido")
        text = f"Não consegui montar uma consulta válida para essa pergunta. Último erro: {error}"
        return {"answer": text, "error": error, "path": ["answer"]}
    note = reference_note(runtime.context.index.reference_date)
    messages = [
        SystemMessage(render("answer", reference_note=note)),
        HumanMessage(result_text(state)),
    ]
    message, call = runtime.context.llm.ask("answer", messages)
    return {"answer": with_sql(message.text, state), "path": ["answer"], "llm_calls": [call]}


def result_text(state: State) -> str:
    rows = state.get("rows", [])
    shown = rows[:MAX_ROWS_IN_PROMPT]
    note = f" (mostrando as primeiras {len(shown)})" if len(rows) > len(shown) else ""
    lines = [json.dumps(state.get("columns", []), ensure_ascii=False)]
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
