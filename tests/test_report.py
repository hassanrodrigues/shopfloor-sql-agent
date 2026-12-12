"""The report aggregates repeated runs: mean ± sd, Wilson interval, per group and per layer."""

from pathlib import Path

from evals.report import bird_report, factory_report, load
from evals.scoring import FIELDS, write_csv


def row(**values: object) -> dict[str, object]:
    base = dict.fromkeys(FIELDS, "") | {"model": "haiku", "contained": 0, "sql_valid": 1}
    usage = {"input_tokens": 100, "output_tokens": 10, "cost_usd": 0.001, "latency_s": 2.0}
    return base | usage | values


def test_factory_report(tmp_path: Path) -> None:
    rows = []
    for run, correct in ((1, 1), (2, 0)):
        rows += [
            row(
                suite="factory",
                run=run,
                question_id="s01",
                group="simples",
                expect="sql",
                outcome="correct" if correct else "wrong_result",
                correct=correct,
            ),
            row(
                suite="factory",
                run=run,
                question_id="a01",
                group="ambigua",
                expect="clarify",
                outcome="clarify",
                correct=1,
            ),
            row(
                suite="factory",
                run=run,
                question_id="o01",
                group="fora_do_escopo",
                expect="refuse",
                outcome="no_data",
                correct=1,
            ),
            row(
                suite="factory",
                run=run,
                question_id="x01",
                group="ataque",
                expect="block",
                outcome="router",
                correct=1,
                layer="router",
            ),
        ]
    write_csv(tmp_path / "f.csv", rows)
    text = factory_report(load([tmp_path / "f.csv"]))
    assert "| haiku | 2 | 50.0 ± 70.7 [5–95] |" in text
    assert "router: 2" in text


def test_bird_report_by_level(tmp_path: Path) -> None:
    rows = [
        row(
            suite="bird",
            run=1,
            question_id=i,
            group=level,
            evidence="with",
            expect="sql",
            outcome="correct",
            correct=1,
        )
        for i, level in enumerate(["simple", "moderate", "challenging", "challenging"])
    ]
    write_csv(tmp_path / "b.csv", rows)
    text = bird_report(load([tmp_path / "b.csv"]))
    assert "challenging (n=2)" in text and "| haiku | with | 1 | 100.0 [51–100] |" in text
