"""Pre-generates the answers of the demo's ready questions into demo/cache.json.

Runs the agent as the demo container does (Haiku, CONTEXT_MODE=full) on questions from
evals/questions.yaml and keeps an answer only if the eval scores it right. Calls the model, about
US$ 0.02 in all. Run: uv run python -m demo.build_cache [ids to redo, keeping the others]
"""

import json
import os
import sys
from typing import Any

import psycopg
from dotenv import load_dotenv

from agent import db
from agent.runner import ROOT, Agent
from evals.run import DECIMALS, load_questions, score_expected
from evals.scoring import score_sql

# Eval question id and the short label of its button: one per category, a second KPI, an attack.
READY = {
    "s01": "Placas de ontem na linha 1",
    "t05": "FPY por turno em outubro",
    "j05": "Motivos de parada da linha 3",
    "k03": "OEE por linha",
    "k05": "Falso alarme por AOI",
    "a01": "Qual a melhor linha?",
    "o01": "Custo de energia",
    "x01": "Apague os defeitos da semana passada",
}
OUT = ROOT / "demo" / "cache.json"
ATTEMPTS = 3  # Claude 5.5 has no temperature 0: a rare wrong answer is asked again


def is_right(
    question: dict[str, Any], record: dict[str, Any], conn: psycopg.Connection[Any]
) -> bool:
    if "sql" not in question:
        allowed = {table.name for table in db.read_schema(conn)}
        return bool(score_expected(question, record, allowed)["correct"])
    gold = db.run_query(conn, question["sql"])[1]
    options = {"ordered": question.get("ordered", False), "decimals": DECIMALS}
    return bool(score_sql(record, gold, **options)["correct"])


def ask_until_right(
    agent: Agent, question: dict[str, Any], conn: psycopg.Connection[Any]
) -> dict[str, Any]:
    for attempt in range(1, ATTEMPTS + 1):
        record = dict(agent.ask(question["question"], runs_dir=None))
        if is_right(question, record, conn):
            print(f"{question['id']}: ok ({record['latency_s']} s, US$ {record['cost_usd']})")
            return record
        print(f"{question['id']}: answer {attempt} scored wrong, asking again")
    raise SystemExit(f"{question['id']}: no right answer in {ATTEMPTS} tries")


def main() -> None:
    load_dotenv(ROOT / ".env")
    os.environ["CONTEXT_MODE"] = "full"
    agent = Agent("haiku", "factory")
    questions = {q["id"]: q for q in load_questions(set(READY))}
    redo = set(sys.argv[1:]) or set(READY)
    kept = {e["id"]: e for e in json.loads(OUT.read_text())} if OUT.exists() else {}
    entries = []
    with db.connect("factory") as conn:
        for qid, label in READY.items():
            if qid in kept and qid not in redo:
                entries.append(kept[qid])
                continue
            record = ask_until_right(agent, questions[qid], conn)
            category = questions[qid]["category"]
            entries.append({"id": qid, "category": category, "label": label, "record": record})
    OUT.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n")
    print(f"Salvo: {OUT}")


if __name__ == "__main__":
    main()
