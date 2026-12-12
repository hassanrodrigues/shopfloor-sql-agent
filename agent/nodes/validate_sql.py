"""Node 5, validate_sql: code, not a model. Lets through one SELECT on allowed tables, adds LIMIT.

Blocks writes (even inside a WITH), DDL, COPY, SET, several statements, system functions and the
system schemas. The database blocks writes again, in case something slips past this.
"""

import sqlglot
from langgraph.runtime import Runtime
from sqlglot import exp
from sqlglot.errors import ParseError

from agent.state import Context, State

ROW_LIMIT = 500
FORBIDDEN = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Merge,
    exp.Create,
    exp.Drop,
    exp.Alter,
    exp.TruncateTable,
    exp.Copy,
    exp.Set,
    exp.Grant,
    exp.Command,  # anything sqlglot could not parse as a known statement
)
DENIED_PREFIXES = ("pg_", "lo_", "dblink")
DENIED_FUNCTIONS = {"set_config", "current_setting", "query_to_xml", "table_to_xml"}


class UnsafeSQLError(ValueError):
    """Why a query cannot run, in words the generator can act on."""


def validate(sql: str, allowed_tables: set[str]) -> str:
    """Return the query ready to run (with LIMIT), or raise UnsafeSQLError saying why not."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except ParseError as error:
        raise UnsafeSQLError(f"SQL inválido: {error}") from error
    if len(statements) != 1:
        raise UnsafeSQLError("escreva exatamente uma instrução SQL")
    query = statements[0]
    if not isinstance(query, exp.Select | exp.SetOperation):
        raise UnsafeSQLError("só consultas SELECT são permitidas")
    check_statements(query)
    check_functions(query)
    check_tables(query, allowed_tables)
    if query.args.get("limit") is None:
        query = query.limit(ROW_LIMIT)
    return query.sql(dialect="postgres", pretty=True)


def check_statements(query: exp.Expression) -> None:
    for node in query.walk():
        if isinstance(node, FORBIDDEN):
            raise UnsafeSQLError(f"comando não permitido: {node.key.upper()}")
        if isinstance(node, exp.Select) and (node.args.get("into") or node.args.get("locks")):
            raise UnsafeSQLError("SELECT INTO e FOR UPDATE não são permitidos")


def check_functions(query: exp.Expression) -> None:
    for func in query.find_all(exp.Func):
        name = (func.name if isinstance(func, exp.Anonymous) else func.sql_name()).lower()
        if name.startswith(DENIED_PREFIXES) or name in DENIED_FUNCTIONS:
            raise UnsafeSQLError(f"função de sistema não permitida: {name}")


def check_tables(query: exp.Expression, allowed_tables: set[str]) -> None:
    cte_names = {cte.alias_or_name.lower() for cte in query.find_all(exp.CTE)}
    for table in query.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            continue  # a function in FROM, such as generate_series: checked as a function
        if table.catalog or (table.db and table.db.lower() != "public"):
            raise UnsafeSQLError(f"esquema não permitido: {table.db or table.catalog}")
        if table.name.lower() not in allowed_tables | cte_names:
            raise UnsafeSQLError(f"tabela não permitida: {table.name}")


def validate_sql(state: State, runtime: Runtime[Context]) -> State:
    try:
        sql = validate(state.get("sql", ""), runtime.context.index.allowed_tables)
    except UnsafeSQLError as error:
        return {
            "sql_ok": False,
            "feedback": f"Validador: {error}",
            "sql_retries": state.get("sql_retries", 0) + 1,
            "path": ["validate_sql"],
        }
    return {"sql": sql, "sql_ok": True, "path": ["validate_sql"]}
