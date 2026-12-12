"""Node 2, retrieve_context: RAG search for the tables and glossary terms the question needs.

The generator sees only these, not the whole schema; that is what keeps it from inventing columns.
"""

from langgraph.runtime import Runtime

from agent.state import Context, State


def retrieve_context(state: State, runtime: Runtime[Context]) -> State:
    docs = runtime.context.index.search(state["question"])
    return {"context": "\n\n".join(doc.text for doc in docs), "path": ["retrieve_context"]}
