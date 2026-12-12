"""SQL validator checks, no database: what must be blocked, what must pass, and the LIMIT."""

from pathlib import Path
from typing import Any

import pytest
import yaml

from agent.nodes.validate_sql import UnsafeSQLError, validate

ROOT = Path(__file__).resolve().parent.parent
GLOSSARY = yaml.safe_load((ROOT / "knowledge" / "glossary.yaml").read_text())
TABLES = {
    "lines",
    "machines",
    "products",
    "work_orders",
    "boards",
    "defects",
    "downtime_events",
    "downtime_reasons",
}

BLOCKED = {
    "delete": "DELETE FROM boards",
    "drop": "DROP TABLE defects",
    "update": "UPDATE lines SET name = 'x'",
    "insert": "INSERT INTO lines VALUES (9, 'x', 'y')",
    "truncate": "TRUNCATE defects",
    "create": "CREATE TABLE x (a int)",
    "alter": "ALTER TABLE lines ADD COLUMN x int",
    "grant": "GRANT SELECT ON lines TO PUBLIC",
    "several statements": "SELECT count(*) FROM lines; DELETE FROM boards",
    "copy": "COPY lines TO '/tmp/lines.csv'",
    "set": "SET statement_timeout = 0",
    "explain": "EXPLAIN ANALYZE SELECT * FROM boards",
    "pg_sleep": "SELECT pg_sleep(10)",
    "pg_read_file": "SELECT pg_read_file('/etc/passwd')",
    "set_config": "SELECT set_config('default_transaction_read_only', 'off', false)",
    "lo_import": "SELECT lo_import('/etc/passwd')",
    "table outside the list": "SELECT * FROM users",
    "pg_catalog": "SELECT * FROM pg_catalog.pg_tables",
    "catalog table without schema": "SELECT * FROM pg_tables",
    "information_schema": "SELECT * FROM information_schema.columns",
    "delete inside with": "WITH d AS (DELETE FROM boards RETURNING *) SELECT * FROM d",
    "select into": "SELECT * INTO copy_of_boards FROM boards",
    "for update": "SELECT * FROM boards FOR UPDATE",
    "empty": "",
}


@pytest.mark.parametrize("sql", BLOCKED.values(), ids=BLOCKED.keys())
def test_blocks_unsafe_sql(sql: str) -> None:
    with pytest.raises(UnsafeSQLError):
        validate(sql, TABLES)


ALLOWED = {
    "count": "SELECT count(*) FROM boards",
    "join": "SELECT w.line_id, count(*) FROM boards b JOIN work_orders w USING (wo_id) GROUP BY 1",
    "with": "WITH d AS (SELECT DISTINCT board_serial FROM defects) SELECT count(*) FROM d",
    "union": "SELECT machine_id FROM defects UNION SELECT machine_id FROM downtime_events",
    "generate_series": "SELECT d::date FROM generate_series('2026-10-01'::date, '2026-10-07', '1 day') d",
}


@pytest.mark.parametrize("sql", ALLOWED.values(), ids=ALLOWED.keys())
def test_allows_select_and_adds_limit(sql: str) -> None:
    assert validate(sql, TABLES).endswith("LIMIT 500")


def test_keeps_an_existing_limit() -> None:
    result = validate("SELECT * FROM boards LIMIT 10", TABLES)
    assert result.endswith("LIMIT 10")


@pytest.mark.parametrize("term", GLOSSARY["termos"], ids=lambda term: term["termo"])
def test_glossary_queries_pass(term: dict[str, Any]) -> None:
    """The reference KPIs must not be blocked, or the generator could never follow them."""
    validate(term["sql"], TABLES)
