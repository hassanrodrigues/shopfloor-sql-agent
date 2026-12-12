"""Node 2, retrieve_context: RAG search for the tables and glossary terms the question needs.

The generator sees only these, not the whole schema; that is what keeps it from inventing columns.
"""

from langgraph.runtime import Runtime

from agent.state import Context, State


def retrieve_context(state: State, runtime: Runtime[Context]) -> State:
    index = runtime.context.index
    query = f"{state['question']} {state.get('hint', '')}".strip()  # a hint often names columns
    docs = index.search(query)
    context = "\n\n".join(doc.text for doc in docs)
    # Only names for the rest: enough to call describe_table before concluding there is no data.
    others = sorted(set(index.tables) - {d.name for d in docs if d.kind == "table"})
    if others:
        context += f"\n\nOutras tabelas do banco (veja com describe_table): {', '.join(others)}"
    return {"context": context, "path": ["retrieve_context"]}
