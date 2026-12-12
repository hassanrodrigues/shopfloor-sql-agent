"""Execution accuracy (EX) of the agent on the BIRD Mini-Dev dev or test questions (splits.json).

Strict EX, the official rule. Writes one CSV per run to evals/results/ (ids and scores only; the
BIRD text stays in evals/bird/data/). Run after evals.bird.download:
python -m evals.bird.run --split test --model haiku --evidence both --run 1
"""

import argparse
import json
import re
from datetime import UTC, datetime
from typing import Any

from dotenv import load_dotenv

from agent import db
from agent.index import SchemaIndex, read_tables
from agent.runner import Agent
from evals.bird.download import DATA, ROOT
from evals.bird.splits import split_questions
from evals.scoring import score_sql, usage, write_csv

RESULTS = ROOT / "evals" / "results"
EVIDENCE = {"both": [True, False], "with": [True], "without": [False]}


def build_agents(model: str) -> dict[str, Agent]:
    """One agent per BIRD database, seeing only its tables: the 11 share the `bird` database."""
    tables = {t.name: t for t in read_tables("bird")}
    schemas = json.loads((DATA / "schemas.json").read_text())
    agents = {}
    for db_id, ddl in schemas.items():
        index = SchemaIndex([tables[name] for name in re.findall(r'CREATE TABLE "(\w+)"', ddl)])
        agents[db_id] = Agent(model, "bird", index=index)
    return agents


def run(
    model: str, run: int, questions: list[dict[str, Any]], modes: list[bool]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return the CSV rows and the full details (BIRD data, kept out of git)."""
    with db.connect("bird") as conn:
        gold = {q["question_id"]: db.run_query(conn, q["SQL"])[1] for q in questions}
    agents = build_agents(model)
    rows, details = [], []
    for evidence in modes:
        for i, q in enumerate(questions, 1):
            hint = q["evidence"] if evidence else None
            record = dict(agents[q["db_id"]].ask(q["question"], hint=hint, runs_dir=None))
            row = {"suite": "bird", "model": model, "run": run, "question_id": q["question_id"]}
            row |= {"group": q["difficulty"], "evidence": "with" if evidence else "without"}
            row |= score_sql(record, gold[q["question_id"]]) | {"layer": ""} | usage(record)
            print(f"[{row['evidence']} evidence {i}/{len(questions)}] {row}", flush=True)
            rows.append(row)
            details.append(row | {"record": record, "gold_sql": q["SQL"]})
    return rows, details


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--model", default="haiku")
    parser.add_argument("--evidence", choices=list(EVIDENCE), default="both")
    parser.add_argument("--run", type=int, default=1, help="run number, for repeated runs")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")

    questions = split_questions(args.split)
    rows, details = run(args.model, args.run, questions, EVIDENCE[args.evidence])
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    name = f"bird_{args.split}_{args.model}_{args.evidence}_run{args.run}_{stamp}"
    write_csv(RESULTS / f"{name}.csv", rows)
    # Questions, SQL and rows are BIRD data (CC BY-SA): the full details stay out of git.
    (DATA / "runs").mkdir(exist_ok=True)
    (DATA / "runs" / f"{name}.json").write_text(
        json.dumps(details, ensure_ascii=False, indent=1, default=str) + "\n"
    )
    print(f"Salvo: {RESULTS / name}.csv")


if __name__ == "__main__":
    main()
