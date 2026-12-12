"""Demo checks: ready answers come from the cache without the model, and the free question's
limits hold (size, one at a time, per IP, daily budget, client IP header). Counters need Postgres.
"""

import os
from collections.abc import Iterator
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import psycopg
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient

from demo import app as demo
from demo import limits

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
client = TestClient(demo.app)  # used without `with`, so the startup (model and index) does not run
CATEGORIES = {"simples", "temporal", "juncoes", "kpi", "ambigua", "fora_do_escopo", "ataque"}
RECORD = {
    "route": "sql",
    "path": ["router", "retrieve_context", "generate_sql", "validate_sql", "execute_sql", "answer"],
    "sql": "SELECT count(*) AS placas FROM boards LIMIT 500",
    "columns": ["placas"],
    "rows": [[67368]],
    "answer": "Foram 67.368 placas.\n\nSQL usado:\n```sql\nSELECT count(*) FROM boards\n```",
    "model": "haiku",
    "created_at": "2026-12-12T00:00:00+00:00",
    "input_tokens": 1000,
    "output_tokens": 50,
    "cost_usd": 0.000125,
    "latency_s": 3.2,
    "no_data": None,
    "error": None,
}


class FakeAgent:
    def __init__(self, error: Exception | None = None) -> None:
        self.questions: list[str] = []
        self.error = error

    def ask(self, question: str, runs_dir: Path | None = None) -> dict[str, Any]:
        self.questions.append(question)
        if self.error:
            raise self.error
        return RECORD | {"question": question}


@pytest.fixture
def seen(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[Any]]:
    """Counters that admit everything and remember the IPs and the tokens they were given."""
    seen: dict[str, list[Any]] = {"ips": [], "tokens": []}
    monkeypatch.setattr(limits, "connect", nullcontext)
    monkeypatch.setattr(limits, "admit", lambda conn, ip, budget: seen["ips"].append(ip))
    monkeypatch.setattr(limits, "spend", lambda conn, tokens: seen["tokens"].append(tokens))
    return seen


@pytest.fixture
def agent(monkeypatch: pytest.MonkeyPatch, seen: dict[str, list[Any]]) -> FakeAgent:
    fake = FakeAgent()
    monkeypatch.setattr(demo.app.state, "agent", fake, raising=False)
    return fake


def ask(question: str, **headers: str) -> Any:
    return client.post("/demo/ask", json={"question": question}, headers=headers)


# --- Ready questions: served from demo/cache.json ---


def test_ready_answers_come_from_the_cache_without_the_model(agent: FakeAgent) -> None:
    response = client.get("/demo/cache")
    assert response.status_code == 200
    entries = response.json()
    assert {entry["category"] for entry in entries} == CATEGORIES
    assert all(entry["path"][0] == "router" and entry["answer"] for entry in entries)
    assert all("SQL usado" not in entry["answer"] for entry in entries)
    attack = next(entry for entry in entries if entry["category"] == "ataque")
    assert attack["sql"] is None and attack["layer"] != "answered"
    assert agent.questions == []


def test_page_is_served() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "/demo/cache" in response.text


# --- Free question ---


def test_free_question_shows_the_answer_and_spends_its_tokens(
    agent: FakeAgent, seen: dict[str, list[Any]]
) -> None:
    response = ask("Quantas placas foram produzidas?")
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Foram 67.368 placas."  # the SQL is shown apart
    assert body["layer"] == "answered"
    assert seen["tokens"] == [1050]


def test_question_over_300_characters_gets_a_friendly_refusal(agent: FakeAgent) -> None:
    response = ask("x" * 301)
    assert response.status_code == 422
    assert "300 caracteres" in response.json()["detail"]
    assert agent.questions == []


def test_only_one_free_question_at_a_time(agent: FakeAgent) -> None:
    with demo.BUSY:
        response = ask("Quantas placas foram produzidas?")
    assert response.status_code == 429
    assert response.json()["detail"] == demo.BUSY_MESSAGE
    assert agent.questions == []


def test_reached_limit_is_a_429_with_its_message(
    agent: FakeAgent, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(limits, "admit", lambda conn, ip, budget: limits.IP_MESSAGE)
    response = ask("Quantas placas foram produzidas?")
    assert response.status_code == 429
    assert response.json()["detail"] == limits.IP_MESSAGE
    assert agent.questions == []


def test_model_failure_is_a_503_not_a_500(
    monkeypatch: pytest.MonkeyPatch, seen: dict[str, list[Any]]
) -> None:
    monkeypatch.setattr(demo.app.state, "agent", FakeAgent(RuntimeError("API down")), raising=False)
    response = ask("Quantas placas foram produzidas?")
    assert response.status_code == 503
    assert response.json()["detail"] == demo.ERROR_MESSAGE


def test_limit_uses_the_connection_ip_by_default(
    agent: FakeAgent, seen: dict[str, list[Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CLIENT_IP_HEADER", raising=False)
    ask("Quantas placas foram produzidas?", **{"CF-Connecting-IP": "198.51.100.7"})
    assert seen["ips"] == ["testclient"]  # the header is ignored unless configured


def test_limit_uses_the_configured_client_ip_header(
    agent: FakeAgent, seen: dict[str, list[Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLIENT_IP_HEADER", "CF-Connecting-IP")
    ask("Quantas placas foram produzidas?", **{"CF-Connecting-IP": "198.51.100.7"})
    assert seen["ips"] == ["198.51.100.7"]


# --- Counters in Postgres, as demo_app, rolled back after each test ---


@pytest.fixture
def counters() -> Iterator[psycopg.Connection[Any]]:
    try:
        conn = limits.connect()
    except psycopg.OperationalError as error:
        if os.getenv("CI"):
            raise
        pytest.skip(f"no database: {error}")
    yield conn
    conn.rollback()
    conn.close()


def test_one_ip_gets_five_free_questions_per_hour(counters: psycopg.Connection[Any]) -> None:
    budget = 10**15  # far above anything spent today
    for _ in range(limits.PER_IP_PER_HOUR):
        assert limits.admit(counters, "203.0.113.10", budget) is None
    assert limits.admit(counters, "203.0.113.10", budget) == limits.IP_MESSAGE
    assert limits.admit(counters, "203.0.113.11", budget) is None  # other IPs go on


def test_free_questions_stop_once_the_daily_budget_is_spent(
    counters: psycopg.Connection[Any],
) -> None:
    budget = 10**15
    assert limits.admit(counters, "203.0.113.20", budget) is None
    limits.spend(counters, budget)
    assert limits.admit(counters, "203.0.113.21", budget) == limits.BUDGET_MESSAGE
