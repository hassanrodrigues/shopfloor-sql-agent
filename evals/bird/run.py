"""Execution accuracy (EX) of the agent on the BIRD Mini-Dev dev or test questions (splits.json).

Each question runs twice, with and without BIRD's evidence. Run after evals.bird.download:
python -m evals.bird.run --split dev --model haiku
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
from evals.bird.download import DATA, REVISION, ROOT
from evals.bird.splits import split_questions
from evals.compare import same_result

RESULTS = ROOT / "evals" / "results"


def build_agents(model: str) -> dict[str, Agent]:
    """One agent per BIRD database, seeing only its tables: the 11 share the `bird` database."""
    tables = {t.name: t for t in read_tables("bird")}
    schemas = json.loads((DATA / "schemas.json").read_text())
    agents = {}
    for db_id, ddl in schemas.items():
        index = SchemaIndex([tables[name] for name in re.findall(r'CREATE TABLE "(\w+)"', ddl)])
        agents[db_id] = Agent(model, "bird", index=index)
    return agents


def outcome(record: dict[str, Any], gold_rows: list[list[Any]]) -> str:
    if record["route"] != "sql":
        return "no_sql"  # the router asked for clarification or refused
    if record["no_data"]:
        return "no_data"  # the generator said the data does not exist: wrong, every question has an answer
    if record["sql"] is None:
        return "sql_error"  # no SQL passed validation and ran
    return "correct" if same_result(record["rows"], gold_rows) else "wrong_result"


def run(model: str, questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    with db.connect("bird") as conn:
        gold = {q["question_id"]: db.run_query(conn, q["SQL"])[1] for q in questions}
    agents = build_agents(model)
    results = []
    for evidence in (True, False):
        for i, q in enumerate(questions, 1):
            hint = q["evidence"] if evidence else None
            record = agents[q["db_id"]].ask(q["question"], hint=hint, runs_dir=None)
            result = {
                "question_id": q["question_id"],
                "db_id": q["db_id"],
                "difficulty": q["difficulty"],
                "evidence": evidence,
                "outcome": outcome(dict(record), gold[q["question_id"]]),
                "gold_rows": len(gold[q["question_id"]]),
                **{
                    k: record[k] for k in ("input_tokens", "output_tokens", "cost_usd", "latency_s")
                },
            }
            print(
                f"[{'com' if evidence else 'sem'} evidence {i}/{len(questions)}] {result}",
                flush=True,
            )
            results.append(result | {"record": record, "gold_sql": q["SQL"]})
    return results


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    summary = {}
    for evidence in (True, False):
        rows = [r for r in results if r["evidence"] == evidence]
        outcomes = [r["outcome"] for r in rows]
        summary["with_evidence" if evidence else "without_evidence"] = {
            "ex": round(outcomes.count("correct") / len(rows), 4),
            "outcomes": {o: outcomes.count(o) for o in sorted(set(outcomes))},
            "cost_usd": round(sum(r["cost_usd"] for r in rows), 4),
            "mean_latency_s": round(sum(r["latency_s"] for r in rows) / len(rows), 2),
        }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--model", default="haiku")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")

    questions = split_questions(args.split)
    results = run(args.model, questions)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    # Questions, SQL and rows are BIRD data (CC BY-SA): the full details stay out of git.
    (DATA / "runs").mkdir(exist_ok=True)
    details = DATA / "runs" / f"{stamp}-{args.model}.json"
    details.write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str) + "\n")
    summary = {
        "created_at": stamp,
        "dataset_revision": REVISION,
        "model": args.model,
        "split": args.split,
        **summarize(results),
        "questions": [
            {k: v for k, v in r.items() if k not in ("record", "gold_sql")} for r in results
        ],
    }
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"bird_{args.split}_{args.model}_{stamp}.json"
    out.write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps({k: summary[k] for k in ("with_evidence", "without_evidence")}, indent=1))
    print(f"Resumo: {out}\nDetalhes (fora do git): {details}")


if __name__ == "__main__":
    main()
