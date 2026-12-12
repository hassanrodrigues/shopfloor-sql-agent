"""Tools the SQL generator can call while writing a query: describe_table and sample_values.

Both only reach tables that agent_ro can read (the index's list) and run as agent_ro.
"""

from typing import Any

from agent import db
from agent.index import SchemaIndex

TOOLS: list[dict[str, Any]] = [
    {
        "name": "describe_table",
        "description": "Mostra as colunas de uma tabela, com tipos, chaves e exemplos de valores.",
        "input_schema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "Nome da tabela."}},
            "required": ["name"],
        },
    },
    {
        "name": "sample_values",
        "description": "Mostra até 10 valores distintos de uma coluna, para saber como filtrar.",
        "input_schema": {
            "type": "object",
            "properties": {
                "table": {"type": "string", "description": "Nome da tabela."},
                "column": {"type": "string", "description": "Nome da coluna."},
            },
            "required": ["table", "column"],
        },
    },
]


def run_tool(index: SchemaIndex, database: str, name: str, args: dict[str, Any]) -> str:
    """Run one tool call and return the text the model will read."""
    table_name = args.get("name") if name == "describe_table" else args.get("table")
    table = index.tables.get(str(table_name))
    if table is None:
        return f"A tabela {table_name!r} não existe. Tabelas: {', '.join(sorted(index.tables))}."
    if name == "describe_table":
        return index.describe(table.name)
    if name != "sample_values":
        return f"Ferramenta desconhecida: {name}."
    column = table.column(str(args.get("column")))
    if column is None:
        names = ", ".join(c.name for c in table.columns)
        return f"A coluna {args.get('column')!r} não existe em {table.name}. Colunas: {names}."
    with db.connect(database) as conn:
        values = db.sample_values(conn, table.name, column.name, limit=10)
    return ", ".join(values) or "(sem valores)"
