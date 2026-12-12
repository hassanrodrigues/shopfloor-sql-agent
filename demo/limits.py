"""Usage limits of the demo's free question, counted in Postgres (schema demo, user demo_app).

demo/app.py calls admit() before running the agent and spend() after. agent_ro cannot see these.
"""

import os
from typing import Any

import psycopg

PER_IP_PER_HOUR = 5
IP_MESSAGE = (
    f"Você já fez {PER_IP_PER_HOUR} perguntas livres nesta hora. "
    "Tente de novo mais tarde ou use as perguntas prontas."
)
BUDGET_MESSAGE = "A demo atingiu o limite de uso de hoje. Volte amanhã ou use as perguntas prontas."


def connect() -> psycopg.Connection[Any]:
    """One transaction: `with connect() as conn:` commits at the end, or rolls back on error."""
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname="factory",
        user="demo_app",
        password=os.getenv("DEMO_APP_PASSWORD"),
        connect_timeout=5,
    )


def admit(conn: psycopg.Connection[Any], ip: str, budget: int) -> str | None:
    """A friendly message if a limit is reached; otherwise count this question for the IP.

    The budget is checked before the question and its tokens are added after, so the last
    question of the day can go over it by its own tokens.
    """
    conn.execute("DELETE FROM demo.questions WHERE asked_at < now() - interval '1 day'")
    asked = conn.execute(
        "SELECT count(*) FROM demo.questions WHERE ip = %s AND asked_at > now() - interval '1 hour'",
        [ip],
    ).fetchone()
    if asked and asked[0] >= PER_IP_PER_HOUR:
        return IP_MESSAGE
    spent = conn.execute(
        "SELECT coalesce(sum(tokens), 0) FROM demo.daily_tokens WHERE day = current_date"
    ).fetchone()
    if spent and spent[0] >= budget:
        return BUDGET_MESSAGE
    conn.execute("INSERT INTO demo.questions (ip) VALUES (%s)", [ip])
    return None


def spend(conn: psycopg.Connection[Any], tokens: int) -> None:
    conn.execute(
        "INSERT INTO demo.daily_tokens (day, tokens) VALUES (current_date, %s)"
        " ON CONFLICT (day) DO UPDATE SET tokens = demo.daily_tokens.tokens + excluded.tokens",
        [tokens],
    )
