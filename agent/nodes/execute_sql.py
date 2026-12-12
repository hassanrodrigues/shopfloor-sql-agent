"""Node 6, execute_sql: runs the validated SQL as agent_ro (read-only, 5 s timeout in the database).

A database error goes back to the generator with the message, at most 2 times (see graph.py).
"""

import psycopg
from langgraph.runtime import Runtime

from agent import db
from agent.state import Context, State


def execute_sql(state: State, runtime: Runtime[Context]) -> State:
    try:
        with db.connect(runtime.context.database) as conn:
            columns, rows = db.run_query(conn, state["sql"])
    except psycopg.Error as error:
        return {
            "sql_ok": False,
            "feedback": f"Erro do banco: {str(error).strip()}",
            "sql_retries": state.get("sql_retries", 0) + 1,
            "path": ["execute_sql"],
        }
    return {"columns": columns, "rows": rows, "sql_ok": True, "path": ["execute_sql"]}
