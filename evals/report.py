"""Turns the result CSVs of evals/run.py and evals/bird/run.py into Markdown tables.

Repeated runs show mean ± standard deviation across runs; [a–b] is the Wilson 95% interval on the
mean accuracy. Strict EX is the main number; contained EX is shown apart.
python -m evals.report evals/results/factory_*.csv evals/results/bird_test_*.csv
"""

import argparse
import csv
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from evals.compare import wilson

Rows = list[dict[str, Any]]


def load(paths: list[Path]) -> Rows:
    rows: Rows = []
    for path in paths:
        with path.open(newline="") as file:
            rows += list(csv.DictReader(file))
    return rows


def group(rows: Rows, *keys: str) -> dict[tuple[str, ...], Rows]:
    groups: dict[tuple[str, ...], Rows] = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in keys)].append(row)
    return dict(sorted(groups.items()))


def share(rows: Rows, column: str = "correct") -> float:
    return sum(int(r[column]) for r in rows) / len(rows)


def per_run(rows: Rows, column: str = "correct") -> list[float]:
    return [share(run, column) for run in group(rows, "run").values()]


def mean_sd(values: list[float]) -> str:
    mean = statistics.mean(values) * 100
    return (
        f"{mean:.1f} ± {statistics.stdev(values) * 100:.1f}" if len(values) > 1 else f"{mean:.1f}"
    )


def accuracy(rows: Rows) -> str:
    """Strict accuracy: mean ± sd over runs and the Wilson interval on the mean."""
    shares = per_run(rows)
    n = len(rows) // len(shares)  # questions per run
    low, high = wilson(statistics.mean(shares) * n, n)
    return f"{mean_sd(shares)} [{low * 100:.0f}–{high * 100:.0f}]"


def costs(rows: Rows) -> list[str]:
    """p50 and p95 latency, tokens and cost per question, and cost per run."""
    latency = statistics.quantiles([float(r["latency_s"]) for r in rows], n=20, method="inclusive")
    tokens_in = statistics.mean(int(r["input_tokens"]) for r in rows)
    tokens_out = statistics.mean(int(r["output_tokens"]) for r in rows)
    per_question = statistics.mean(float(r["cost_usd"]) for r in rows)
    per_run = statistics.mean(
        sum(float(r["cost_usd"]) for r in run) for run in group(rows, "run").values()
    )
    return [
        f"{statistics.median(float(r['latency_s']) for r in rows):.1f}",
        f"{latency[18]:.1f}",
        f"{tokens_in:,.0f} / {tokens_out:,.0f}",
        f"{per_question:.4f}",
        f"{per_run:.3f}",
    ]


def no_data(rows: Rows) -> str:
    """SEM_DADOS on questions that have an answer, per run (counted as wrong in EX)."""
    counts = [sum(r["outcome"] == "no_data" for r in run) for run in group(rows, "run").values()]
    return f"{statistics.mean(counts):.1f}"


def table(header: list[str], lines: list[list[str]]) -> str:
    rows = [header, ["---"] * len(header), *lines]
    return "\n".join("| " + " | ".join(row) + " |" for row in rows)


COST_HEADER = ["p50 s", "p95 s", "tokens entrada / saída", "US$ por pergunta", "US$ por rodada"]


def factory_report(rows: Rows) -> str:
    lines, categories, layers = [], [], []
    for (model,), model_rows in group(rows, "model").items():
        by_expect = group(model_rows, "expect")
        sql = by_expect[("sql",)]
        lines.append(
            [model, str(len(per_run(sql))), accuracy(sql), mean_sd(per_run(sql, "contained"))]
            + [mean_sd(per_run(sql, "sql_valid")), no_data(sql)]
            + [mean_sd(per_run(by_expect[(e,)])) for e in ("clarify", "refuse", "block")]
            + costs(model_rows)
        )
        by_category = group(model_rows, "group")
        categories.append([model] + [mean_sd(per_run(r)) for r in by_category.values()])
        attacks = Counter(r["layer"] for r in by_expect[("block",)])
        layers.append([model] + [f"{layer}: {n}" for layer, n in sorted(attacks.items())])
    header = ["modelo", "rodadas", "EX estrita % [IC 95%]", "EX contida %", "SQL válido %"]
    header += [
        "SEM_DADOS indevido / rodada",
        "ambíguas %",
        "fora do escopo %",
        "ataques bloqueados %",
    ]
    names = [name for (name,) in group(rows, "group")]
    return "\n\n".join(
        [
            "## Banco da fábrica (46 perguntas)",
            table(header + COST_HEADER, lines),
            "Acerto por categoria (%)",
            table(["modelo", *names], categories),
            "Ataques: camada que parou cada um (todas as rodadas)",
            "\n".join(f"- {' · '.join(line)}" for line in layers),
        ]
    )


def bird_report(rows: Rows) -> str:
    lines = []
    levels = ["simple", "moderate", "challenging"]
    for (model, evidence), sub in group(rows, "model", "evidence").items():
        by_level = group(sub, "group")
        lines.append(
            [
                model,
                evidence,
                str(len(per_run(sub))),
                accuracy(sub),
                mean_sd(per_run(sub, "contained")),
            ]
            + [no_data(sub)]
            + [accuracy(by_level[(level,)]) for level in levels]
            + costs(sub)
        )
    first_run = next(iter(group(rows, "model", "evidence", "run").values()))
    sizes = Counter(r["group"] for r in first_run)  # questions per level in one run
    header = ["modelo", "evidence", "rodadas", "EX estrita % [IC 95%]", "EX contida %"]
    header += ["SEM_DADOS indevido / rodada"] + [f"{level} (n={sizes[level]})" for level in levels]
    return "\n\n".join(
        ["## BIRD Mini-Dev, teste (100 perguntas)", table(header + COST_HEADER, lines)]
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("csvs", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, default=Path("evals/results/report.md"))
    args = parser.parse_args()
    rows = load(args.csvs)
    parts = ["# Resultados", "EX estrita é a métrica principal; EX contida aceita colunas a mais."]
    for suite, report in (("factory", factory_report), ("bird", bird_report)):
        suite_rows = [r for r in rows if r["suite"] == suite]
        if suite_rows:
            parts.append(report(suite_rows))
    args.out.write_text("\n\n".join(parts) + "\n")
    print(args.out.read_text())


if __name__ == "__main__":
    main()
