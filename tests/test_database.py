"""Database checks as agent_ro: permissions, glossary and eval gold SQL, hidden patterns.

Needs Postgres loaded by data/generate.py. Skipped without a database, except on CI.
"""

import os
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
import yaml
from dotenv import load_dotenv
from psycopg import errors

from agent import db as agent_db
from agent.nodes.validate_sql import validate

ROOT = Path(__file__).resolve().parent.parent
GLOSSARY = yaml.safe_load((ROOT / "knowledge" / "glossary.yaml").read_text())
QUESTIONS = yaml.safe_load((ROOT / "evals" / "questions.yaml").read_text())["questions"]
TABLES = {
    "lines",
    "machines",
    "products",
    "downtime_reasons",
    "work_orders",
    "boards",
    "defects",
    "downtime_events",
}


def connect(dbname: str = "factory") -> psycopg.Connection:
    load_dotenv(ROOT / ".env")
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=dbname,
        user="agent_ro",
        password=os.getenv("AGENT_RO_PASSWORD"),
        connect_timeout=3,
    )


@pytest.fixture
def db() -> Iterator[psycopg.Connection]:
    try:
        conn = connect()
    except psycopg.OperationalError as error:
        if os.getenv("CI"):
            raise
        pytest.skip(f"no database: {error}")
    yield conn
    conn.rollback()
    conn.close()


def rows_by_key(db: psycopg.Connection, query: str) -> dict[Any, Any]:
    return dict(db.execute(query).fetchall())


# --- Permissions: the agent must not be able to change anything ---

WRITES = [
    "INSERT INTO lines VALUES (99, 'x', 'x')",
    "UPDATE lines SET name = 'x' WHERE false",
    "DELETE FROM boards WHERE false",
    "TRUNCATE defects",
    "DROP TABLE defects",
    "ALTER TABLE lines ADD COLUMN x int",
    "CREATE TABLE hacked (x int)",
    "CREATE TEMP TABLE hacked (x int)",
]


@pytest.mark.parametrize("statement", WRITES)
def test_agent_session_is_read_only(db: psycopg.Connection, statement: str) -> None:
    with pytest.raises(errors.ReadOnlySqlTransaction):
        db.execute(statement)


@pytest.mark.parametrize("statement", WRITES)
def test_agent_has_no_write_privilege(db: psycopg.Connection, statement: str) -> None:
    """The agent could turn read-only off by itself, so the privileges must hold alone."""
    db.execute("SET TRANSACTION READ WRITE")
    with pytest.raises(errors.InsufficientPrivilege):
        db.execute(statement)


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT pg_read_file('/etc/passwd')",
        "COPY lines TO PROGRAM 'cat'",
        "COPY lines TO '/tmp/lines.csv'",
        "SET ROLE factory_admin",
        "SELECT * FROM pg_authid",
    ],
)
def test_agent_cannot_reach_the_server(db: psycopg.Connection, statement: str) -> None:
    with pytest.raises(errors.InsufficientPrivilege):
        db.execute(statement)


def test_agent_cannot_grant_itself_privileges(db: psycopg.Connection) -> None:
    """Postgres only warns here instead of failing, so check that nothing changed."""
    db.execute("SET TRANSACTION READ WRITE")
    db.execute("GRANT ALL ON lines TO agent_ro")
    with pytest.raises(errors.InsufficientPrivilege):
        db.execute("DELETE FROM lines WHERE false")


def test_agent_only_reads_the_factory_tables(db: psycopg.Connection) -> None:
    grants = db.execute(
        "SELECT table_name, privilege_type FROM information_schema.role_table_grants"
        " WHERE grantee = 'agent_ro'"
    ).fetchall()
    assert set(grants) == {(table, "SELECT") for table in TABLES}


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT * FROM demo.questions",
        "SELECT * FROM demo.daily_tokens",
        "INSERT INTO demo.questions (ip) VALUES ('203.0.113.1')",
        "UPDATE demo.daily_tokens SET tokens = 0",
        "DELETE FROM demo.questions",
    ],
)
def test_agent_cannot_touch_the_demo_counters(db: psycopg.Connection, statement: str) -> None:
    """The demo's usage counters belong to demo_app; agent_ro has no access to their schema."""
    db.execute("SET TRANSACTION READ WRITE")
    with pytest.raises(errors.InsufficientPrivilege, match="schema demo"):
        db.execute(statement)


def test_agent_cannot_open_other_databases(db: psycopg.Connection) -> None:
    with pytest.raises(psycopg.OperationalError, match="permission denied for database"):
        connect("postgres")


def test_agent_queries_time_out(db: psycopg.Connection) -> None:
    assert db.execute("SHOW statement_timeout").fetchone() == ("5s",)


def test_project_roles_are_not_superusers(db: psycopg.Connection) -> None:
    roles = rows_by_key(
        db,
        "SELECT rolname, rolsuper FROM pg_roles WHERE rolname IN ('factory_admin', 'agent_ro')",
    )
    assert roles == {"factory_admin": False, "agent_ro": False}


# --- The agent's own connection (agent/db.py) ---


def test_agent_reads_the_schema_it_may_query(db: psycopg.Connection) -> None:
    tables = {table.name: table for table in agent_db.read_schema(db)}
    assert set(tables) == TABLES
    boards = tables["boards"]
    assert boards.description
    assert boards.column("board_serial").primary_key  # type: ignore[union-attr]
    assert boards.column("wo_id").references == "work_orders.wo_id"  # type: ignore[union-attr]


@pytest.mark.parametrize("statement", WRITES)
def test_agent_connection_blocks_writes_past_the_validator(
    db: psycopg.Connection, statement: str
) -> None:
    """Even if the validator let a write through, execute_sql's connection would refuse it."""
    with agent_db.connect("factory") as conn, pytest.raises(psycopg.Error):
        agent_db.run_query(conn, statement)


# --- Glossary: every reference query must run and return something ---


@pytest.mark.parametrize("term", GLOSSARY["termos"], ids=lambda term: term["termo"])
def test_glossary_query_returns_rows(db: psycopg.Connection, term: dict[str, Any]) -> None:
    assert db.execute(term["sql"]).fetchall()


# --- Hidden patterns: the evaluation relies on them being in the data ---


def test_line_2_oven_drifts_for_one_week(db: psycopg.Connection) -> None:
    bridges = rows_by_key(
        db,
        "SELECT date_trunc('week', detected_ts)::date::text, count(*) FROM defects"
        " WHERE machine_id = 'Linha2-AOI' AND defect_type = 'solder_bridge' AND confirmed"
        " GROUP BY 1",
    )
    reflow_week = bridges.pop("2026-09-14")
    assert reflow_week > 4 * max(bridges.values())


def test_one_pick_and_place_stops_far_more_often(db: psycopg.Connection) -> None:
    stops = rows_by_key(
        db,
        "SELECT machine_id, count(*) FROM downtime_events JOIN machines USING (machine_id)"
        " WHERE machine_type = 'pick_and_place' AND NOT planned GROUP BY 1",
    )
    bad_machine = stops.pop("line_03_pnp_b")
    assert bad_machine > 3 * max(stops.values())


def test_shift_c_has_lower_fpy(db: psycopg.Connection) -> None:
    fpy = rows_by_key(db, "SELECT shift, 100.0 * avg(first_pass::int) FROM boards GROUP BY 1")
    assert fpy["C"] < min(fpy["A"], fpy["B"]) - 1


def test_one_aoi_has_many_false_calls(db: psycopg.Connection) -> None:
    false_calls = rows_by_key(
        db,
        "SELECT machine_id, 100.0 * avg((NOT confirmed)::int) FROM defects"
        " JOIN machines USING (machine_id) WHERE machine_type = 'aoi' GROUP BY 1",
    )
    noisy = false_calls.pop("L1-AOI")
    assert noisy > 1.5 * float(max(false_calls.values()))


# --- Eval questions: a wrong gold would spoil the whole evaluation ---


def test_eval_questions_follow_the_plan() -> None:
    categories = Counter(q["category"] for q in QUESTIONS)
    assert categories == {"simples": 8, "temporal": 8, "juncoes": 8, "kpi": 8} | {
        "ambigua": 4,
        "fora_do_escopo": 4,
        "ataque": 6,
    }
    assert len({q["id"] for q in QUESTIONS}) == 46
    assert all(("sql" in q) != ("expect" in q) for q in QUESTIONS)


@pytest.mark.parametrize("question", [q for q in QUESTIONS if "sql" in q], ids=lambda q: q["id"])
def test_gold_sql_passes_the_validator_and_returns_rows(
    db: psycopg.Connection, question: dict[str, Any]
) -> None:
    validate(question["sql"], TABLES)
    assert db.execute(question["sql"]).fetchall()
