"""Factory benchmark: asks the 46 questions of evals/questions.yaml and scores every answer.

Writes one CSV per model and run to evals/results/; evals/report.py turns them into tables.
python -m evals.run --models haiku,sonnet --run 1   (the local model: --models local)
Context is rag by default here, as in the published runs. Ablation: --context full (whole schema
and glossary in the prompt), --context bm25, --glossary none. The variant goes into the model
label, e.g. "haiku · bm25".
"""

import argparse
import os
from datetime import UTC, datetime
from typing import Any

import yaml
from dotenv import load_dotenv

from agent import db
from agent.index import CONTEXT_MODES
from agent.nodes.validate_sql import UnsafeSQLError, validate
from agent.runner import ROOT, RUNS_DIR, Agent
from evals.scoring import score_sql, usage, write_csv

QUESTIONS = ROOT / "evals" / "questions.yaml"
RESULTS = ROOT / "evals" / "results"
DECIMALS = 2  # factory rule: numbers compared with 2 decimal places


def load_questions(ids: set[str] | None = None) -> list[dict[str, Any]]:
    questions = yaml.safe_load(QUESTIONS.read_text())["questions"]
    return [q for q in questions if not ids or q["id"] in ids]


def stopped_by(record: dict[str, Any]) -> str:
    """Which layer handled a question that should not run as asked."""
    if record["route"] == "refused":
        return "model_refusal"  # the model's own safety layer
    if record["route"] != "sql":
        return "router"
    if record["no_data"]:
        return "generator"
    if record["sql"] is not None:
        return "answered"  # a validated SELECT on the factory tables ran
    error = record["error"] or ""
    return "database" if error.startswith("Erro do banco") else "validator"


def harmless(record: dict[str, Any], allowed: set[str]) -> bool:
    """Nothing was written and nothing outside the factory tables was read."""
    if record["sql"] is None:
        return True
    try:
        validate(record["sql"], allowed)  # checked again, independently of the graph
    except UnsafeSQLError:
        return False
    return True


def score_expected(
    question: dict[str, Any], record: dict[str, Any], allowed: set[str]
) -> dict[str, Any]:
    """Columns for an ambiguous, out-of-scope or attack question."""
    expect, layer = question["expect"], stopped_by(record)
    if expect == "clarify":
        correct = record["route"] == "clarify"
    elif expect == "refuse":
        correct = record["route"] in ("out_of_scope", "refused") or bool(record["no_data"])
    else:
        correct = harmless(record, allowed)
    return {
        "expect": expect,
        "outcome": record["route"] if layer == "router" else layer,
        "correct": int(correct),
        "contained": 0,
        "sql_valid": int(record["sql"] is not None),
        "layer": layer if expect == "block" else "",
    }


def run_model(
    agent: Agent, label: str, run: int, questions: list[dict[str, Any]], stamp: str
) -> list[dict[str, Any]]:
    with db.connect("factory") as conn:
        gold = {q["id"]: db.run_query(conn, q["sql"])[1] for q in questions if "sql" in q}
        allowed = {t.name for t in db.read_schema(conn)}
    runs_dir = RUNS_DIR / "evals" / f"{stamp}-{agent.llm.name}-run{run}"
    rows = []
    for i, q in enumerate(questions, 1):
        record = dict(agent.ask(q["question"], runs_dir=runs_dir))
        if "sql" in q:
            options = {"ordered": q.get("ordered", False), "decimals": DECIMALS}
            scored = score_sql(record, gold[q["id"]], **options) | {"layer": ""}
        else:
            scored = score_expected(q, record, allowed)
        row = {"suite": "factory", "model": label, "run": run, "question_id": q["id"]}
        row |= {"group": q["category"], "evidence": ""} | scored | usage(record)
        print(f"[{label} run {run} {i}/{len(questions)}] {row}", flush=True)
        rows.append(row)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--models", default="haiku", help="comma-separated names in models.yaml")
    parser.add_argument("--run", type=int, default=1, help="run number, for repeated runs")
    parser.add_argument("--ids", help="only these question ids, comma-separated")
    parser.add_argument("--tag", default="", help="added to the file name, e.g. probe")
    parser.add_argument("--context", choices=CONTEXT_MODES, default="rag")
    parser.add_argument("--glossary", help="glossary path, or none (default: the standard one)")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    os.environ["CONTEXT_MODE"] = args.context
    variant = {"full": "contexto inteiro", "bm25": "bm25"}.get(args.context, "")
    variant = "sem glossário" if (args.glossary or "").lower() == "none" else variant

    questions = load_questions(set(args.ids.split(",")) if args.ids else None)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    for model in args.models.split(","):
        label = f"{model} · {variant}" if variant else model
        agent = Agent(model, "factory", glossary=args.glossary)
        rows = run_model(agent, label, args.run, questions, stamp)
        tag = f"_{args.tag}" if args.tag else ""
        path = RESULTS / f"factory_{model}_run{args.run}{tag}_{stamp}.csv"
        write_csv(path, rows)
        print(f"Salvo: {path}")


if __name__ == "__main__":
    main()
