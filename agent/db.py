"""Database access as agent_ro, the read-only user: connect, read the schema, run queries.

Used by the index (schema), the generator's tools and the execute_sql node. Never as an admin.
"""

import os
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

import psycopg
from psycopg import sql

# Tables and columns come from information_schema, which lists only what agent_ro can read:
# that list becomes the allowed tables.
COLUMNS_QUERY = """
SELECT table_name, column_name, data_type
FROM information_schema.columns
WHERE table_schema = 'public'
ORDER BY table_name, ordinal_position
"""

# Keys come from pg_catalog: information_schema hides constraints from users with only SELECT.
KEYS_QUERY = """
SELECT src.relname, src_col.attname, c.contype, dst.relname, dst_col.attname
FROM pg_constraint c
JOIN pg_class src ON src.oid = c.conrelid
JOIN pg_namespace n ON n.oid = src.relnamespace
JOIN LATERAL unnest(c.conkey) WITH ORDINALITY AS k(attnum, i) ON true
JOIN pg_attribute src_col ON src_col.attrelid = c.conrelid AND src_col.attnum = k.attnum
LEFT JOIN pg_class dst ON dst.oid = c.confrelid
LEFT JOIN pg_attribute dst_col ON dst_col.attrelid = c.confrelid AND dst_col.attnum = c.confkey[k.i]
WHERE n.nspname = 'public' AND c.contype IN ('p', 'f')
"""

# Descriptions written with COMMENT ON (db/init.sql). Column is NULL for a table comment.
COMMENTS_QUERY = """
SELECT c.relname, NULL, obj_description(c.oid, 'pg_class')
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind = 'r' AND obj_description(c.oid, 'pg_class') IS NOT NULL
UNION ALL
SELECT c.relname, a.attname, col_description(c.oid, a.attnum)
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
WHERE n.nspname = 'public' AND c.relkind = 'r' AND col_description(c.oid, a.attnum) IS NOT NULL
"""


@dataclass
class Column:
    name: str
    data_type: str
    description: str | None = None
    primary_key: bool = False
    references: str | None = None  # "table.column" for a foreign key
    examples: list[str] = field(default_factory=list)
    format_note: str = ""  # leading zeros or "unknown" stored as '-' or 0 (see format_note)


@dataclass
class Table:
    name: str
    columns: list[Column] = field(default_factory=list)
    description: str | None = None

    def column(self, name: str) -> Column | None:
        return next((c for c in self.columns if c.name == name), None)


def connect(database: str) -> psycopg.Connection[Any]:
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=database,
        user="agent_ro",
        password=os.getenv("AGENT_RO_PASSWORD"),
        connect_timeout=5,
        autocommit=True,
    )


def read_schema(conn: psycopg.Connection[Any]) -> list[Table]:
    tables: dict[str, Table] = {}
    for table, column, data_type in conn.execute(COLUMNS_QUERY):
        tables.setdefault(table, Table(table)).columns.append(Column(column, data_type))

    for table, column, kind, ref_table, ref_column in conn.execute(KEYS_QUERY):
        found = tables[table].column(column) if table in tables else None
        if found and kind == "p":
            found.primary_key = True
        elif found:
            found.references = f"{ref_table}.{ref_column}"

    for table, column, description in conn.execute(COMMENTS_QUERY):
        if table not in tables:
            continue
        target = tables[table].column(column) if column else tables[table]
        if target:
            target.description = description
    return list(tables.values())


# DISTINCT over the first rows only: over a whole big table it hits the 5 s timeout.
SAMPLE_QUERY = """
SELECT DISTINCT {col} FROM (SELECT {col} FROM {table} WHERE {col} IS NOT NULL LIMIT 10000) AS s
LIMIT {n}
"""
MAX_EXAMPLE_CHARS = 100  # some BIRD columns hold whole XML documents


def sample_values(
    conn: psycopg.Connection[Any], table: str, column: str, limit: int = 5
) -> list[str]:
    query = sql.SQL(SAMPLE_QUERY).format(
        col=sql.Identifier(column), table=sql.Identifier(table), n=sql.Literal(limit)
    )
    values = [str(to_json(row[0])) for row in conn.execute(query)]
    return [v if len(v) <= MAX_EXAMPLE_CHARS else v[:MAX_EXAMPLE_CHARS] + "…" for v in values]


# Values that often mean "unknown" instead of NULL, as the prompt shows them: lowercase value.
SENTINELS = {"''": "", "'-'": "-", "0": "0", "'NA'": "na", "'N/A'": "n/a", "'None'": "none"}
SENTINELS |= {"'null'": "null", "'unknown'": "unknown"}
NOTE_QUERY = """
SELECT count(*), count(DISTINCT v), count(*) FILTER (WHERE v IS NULL),
       count(*) FILTER (WHERE v ~ '^0[0-9]+$'), {sentinels}
FROM (SELECT {col}::text AS v FROM {table} LIMIT 10000) AS s
"""
MIN_SHARE = 0.01  # a case must reach 1% of the sampled rows to get a note


def format_note(conn: psycopg.Connection[Any], table: str, column: str) -> str:
    """What the examples may hide: codes with a leading zero, "unknown" stored as '-' or 0."""
    sentinels = sql.SQL(", ").join(
        sql.SQL("count(*) FILTER (WHERE lower(v) = {})").format(sql.Literal(value))
        for value in SENTINELS.values()
    )
    query = sql.SQL(NOTE_QUERY).format(
        sentinels=sentinels, col=sql.Identifier(column), table=sql.Identifier(table)
    )
    total, distinct, nulls, leading_zero, *counts = conn.execute(query).fetchone() or [0, 0, 0, 0]
    if not total:
        return ""
    notes = []
    if leading_zero / total >= MIN_SHARE:
        notes.append("Formato: só dígitos, com zero à esquerda; compare como texto.")
    shares = {
        label: n / total
        for label, n in zip(SENTINELS, counts, strict=True)
        if n / total >= MIN_SHARE and not (label == "0" and distinct <= 2)  # 0 in a flag is a value
    }
    if shares:
        listed = ", ".join(f"{label} em {share:.0%}" for label, share in shares.items())
        notes.append(f"Valores especiais: {listed} das linhas; NULL em {nulls / total:.0%}.")
    return " ".join(notes)


def run_query(conn: psycopg.Connection[Any], query: str) -> tuple[list[str], list[list[Any]]]:
    cursor = conn.execute(query.encode())
    columns = [c.name for c in cursor.description or []]
    return columns, [[to_json(value) for value in row] for row in cursor.fetchall()]


def to_json(value: Any) -> Any:
    """Turn database values into plain JSON values for prompts and run records."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    return value
