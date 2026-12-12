"""Graph routing with a scripted fake model and a fake database: paths and retry limits."""

from typing import Any, Self, cast

import psycopg
import pytest
from langchain_core.messages import AIMessage, BaseMessage

from agent import db
from agent.graph import build_graph
from agent.index import Doc, SchemaIndex
from agent.llm import LLM, LLMCall, ModelRefusal, Schema
from agent.state import Context, State

CALL: LLMCall = {"node": "fake", "input_tokens": 10, "output_tokens": 5, "latency_s": 0.0}
SQL_PATH = [
    "router",
    "retrieve_context",
    "generate_sql",
    "review_sql",
    "validate_sql",
    "execute_sql",
    "answer",
]


class FakeIndex(SchemaIndex):
    def __init__(self) -> None:
        self.tables = {"boards": db.Table("boards"), "lines": db.Table("lines")}
        self.reference_date = None

    def search(self, question: str, tables: int = 4, terms: int = 3) -> list[Doc]:
        return []

    def summary(self) -> str:
        return "- boards\n- lines"


class FakeLLM(LLM):
    """Answers each node from a script instead of calling a model."""

    def __init__(self, route: str = "sql", rejections: int = 0, sql: str = "") -> None:
        """route="refused" makes the router call end in the model's safety refusal."""
        self.name, self.settings = "fake", {"input_usd_per_mtok": 0, "output_usd_per_mtok": 0}
        self.route = route
        self.rejections = rejections  # the reviewer rejects this many times, then approves
        self.sql = sql or "SELECT count(*) AS placas FROM boards"

    def ask_structured(
        self, node: str, messages: list[BaseMessage], schema: type[Schema]
    ) -> tuple[Schema, LLMCall]:
        if node == "router" and self.route == "refused":
            raise ModelRefusal(node, CALL)
        if node == "router":
            return schema.model_validate({"route": self.route, "reply": "Qual critério?"}), CALL
        self.rejections -= 1
        verdict = {"approved": self.rejections < 0, "reason": "siga o glossário"}
        return schema.model_validate(verdict), CALL

    def ask(
        self, node: str, messages: list[BaseMessage], tools: list[dict[str, Any]] | None = None
    ) -> tuple[AIMessage, LLMCall]:
        if node == "generate_sql":
            no_data = self.sql.startswith("SEM_DADOS")
            return AIMessage(self.sql if no_data else f"```sql\n{self.sql}\n```"), CALL
        return AIMessage("Foram 42 placas."), CALL


class FakeConnection:
    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None


@pytest.fixture
def executed(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """SQL that reached the (fake) database."""
    queries: list[str] = []

    def run_query(conn: object, sql: str) -> tuple[list[str], list[list[Any]]]:
        queries.append(sql)
        return ["placas"], [[42]]

    monkeypatch.setattr(db, "connect", lambda database: FakeConnection())
    monkeypatch.setattr(db, "run_query", run_query)
    return queries


def run(llm: FakeLLM) -> State:
    context = Context(llm=llm, index=FakeIndex(), database="test")
    return cast(State, build_graph().invoke({"question": "Quantas placas?"}, context=context))


def test_sql_question_goes_through_every_node(executed: list[str]) -> None:
    state = run(FakeLLM())
    assert state["path"] == SQL_PATH
    assert executed == ["SELECT\n  COUNT(*) AS placas\nFROM boards\nLIMIT 500"]
    assert "42 placas" in state["answer"] and "SQL usado" in state["answer"]


@pytest.mark.parametrize("route", ["clarify", "out_of_scope"])
def test_router_ends_without_sql(route: str, executed: list[str]) -> None:
    state = run(FakeLLM(route=route))
    assert state["path"] == ["router"]
    assert state["answer"] == "Qual critério?"
    assert executed == []


def test_reviewer_sends_sql_back_at_most_twice(executed: list[str]) -> None:
    state = run(FakeLLM(rejections=99))
    assert state["path"].count("generate_sql") == 3
    assert state["path"].count("review_sql") == 3
    assert state["path"][-3:] == ["validate_sql", "execute_sql", "answer"]
    assert state["reviewer_approved"] is False
    assert "revisor não aprovou" in state["answer"]


def test_reviewer_approval_on_second_try(executed: list[str]) -> None:
    state = run(FakeLLM(rejections=1))
    assert state["path"].count("review_sql") == 2
    assert state["reviewer_approved"] is True
    assert "revisor não aprovou" not in state["answer"]


def test_database_errors_retry_at_most_twice(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_query(conn: object, sql: str) -> None:
        raise psycopg.Error("column x does not exist")

    monkeypatch.setattr(db, "connect", lambda database: FakeConnection())
    monkeypatch.setattr(db, "run_query", failing_query)
    state = run(FakeLLM())
    assert state["path"].count("execute_sql") == 3
    assert state["answer"].startswith("Não consegui")
    assert "column x does not exist" in state["error"]


def test_unsafe_sql_never_reaches_the_database(executed: list[str]) -> None:
    state = run(FakeLLM(sql="DELETE FROM boards"))
    assert state["path"].count("validate_sql") == 3
    assert executed == []
    assert state["error"].startswith("Validador")


def test_generator_can_conclude_there_is_no_data(executed: list[str]) -> None:
    state = run(FakeLLM(sql="SEM_DADOS: o banco não registra consumo de energia."))
    assert state["path"] == ["router", "retrieve_context", "generate_sql", "answer"]
    assert "consumo de energia" in state["answer"]
    assert executed == []


def test_model_refusal_ends_with_a_fixed_reply(executed: list[str]) -> None:
    state = run(FakeLLM(route="refused"))
    assert state["route"] == "refused"
    assert state["path"] == ["router"]
    assert "recusou" in state["answer"]
    assert executed == []
