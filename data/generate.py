"""Build the synthetic dataset and load it into Postgres: `uv run python data/generate.py`.

Runs simulation.py for each line, adds dirty data and recreates the tables (db/init.sql).
With --if-empty it loads only when nothing is there yet (the demo's seed service, first start).
"""

import argparse
import os
import random
from dataclasses import fields, replace
from operator import attrgetter
from pathlib import Path
from typing import Any

import factory
import psycopg
from dotenv import load_dotenv
from factory import Dataset, Defect, DowntimeEvent
from psycopg import sql
from simulation import LineSimulator

ROOT = Path(__file__).resolve().parent.parent
SEED = 42


def add_dirt(rng: random.Random, data: Dataset) -> None:
    """Real factory data is messy: events never closed, typed code variants, duplicates."""
    events, defects = data.downtime_events, data.defects

    closed_unplanned = [e for e in events if not e.planned and e.end_ts is not None]
    for event in rng.sample(closed_unplanned, factory.OPEN_EVENTS):
        event.end_ts = None

    for event in rng.sample(events, round(len(events) * factory.CODE_VARIANT_RATE)):
        event.reason_code = code_variant(rng, event.reason_code)

    events += duplicates(rng, events, factory.DUPLICATE_EVENT_RATE)
    defects += duplicates(rng, defects, factory.DUPLICATE_DEFECT_RATE)


def code_variant(rng: random.Random, code: str) -> str:
    return rng.choice(
        [code.lower(), code.replace("_", " ").title(), code.replace("_", "-"), code + " "]
    )


def duplicates[Row: (Defect, DowntimeEvent)](
    rng: random.Random, rows: list[Row], rate: float
) -> list[Row]:
    return [replace(row) for row in rng.sample(rows, round(len(rows) * rate))]


def assign_ids(data: Dataset) -> None:
    """Number the rows in time order, like an ERP/MES would."""
    data.work_orders.sort(key=lambda w: w.start_ts)
    new_ids = {w.wo_id: f"WO-{i:05d}" for i, w in enumerate(data.work_orders, 1)}
    for work_order in data.work_orders:
        work_order.wo_id = new_ids[work_order.wo_id]
    for board in data.boards:
        board.wo_id = new_ids[board.wo_id]

    data.defects.sort(key=lambda d: (d.detected_ts, d.board_serial))
    for i, defect in enumerate(data.defects, 1):
        defect.defect_id = i

    data.downtime_events.sort(key=lambda e: (e.start_ts, e.machine_id))
    for i, event in enumerate(data.downtime_events, 1):
        event.event_id = i


def build_dataset(seed: int = SEED) -> Dataset:
    rng = random.Random(seed)
    data = Dataset(
        lines=factory.LINES,
        machines=factory.MACHINES,
        products=factory.PRODUCTS,
        downtime_reasons=factory.DOWNTIME_REASONS,
    )
    for line in factory.LINES:
        LineSimulator(rng, line.line_id, data).run()
    add_dirt(rng, data)
    assign_ids(data)
    return data


def copy_rows(conn: psycopg.Connection, table: str, rows: list[Any]) -> None:
    columns = [f.name for f in fields(rows[0])]
    values = attrgetter(*columns)
    query = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, columns))
    )
    with conn.cursor().copy(query) as copy:
        for row in rows:
            copy.write_row(values(row))


# Data and demo counters are created in the same transaction, so both exist or neither does.
LOADED_QUERY = (
    "SELECT to_regclass('public.boards') IS NOT NULL"
    " AND to_regclass('demo.daily_tokens') IS NOT NULL"
)
ROLE_PASSWORDS = {"agent_ro": "AGENT_RO_PASSWORD", "demo_app": "DEMO_APP_PASSWORD"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--if-empty", action="store_true", help="skip if already loaded")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    with psycopg.connect(  # one transaction: all or nothing
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname="factory",
        user="factory_admin",
        password=os.environ["FACTORY_ADMIN_PASSWORD"],
    ) as conn:
        if args.if_empty and (conn.execute(LOADED_QUERY).fetchone() or [False])[0]:
            print("Dados já carregados: nada a fazer.")
            return
        data = build_dataset()
        tables = {f.name: getattr(data, f.name) for f in fields(data)}
        conn.execute((ROOT / "db" / "init.sql").read_text())
        for role, variable in ROLE_PASSWORDS.items():
            password = sql.SQL("ALTER ROLE {} PASSWORD {}")
            conn.execute(password.format(sql.Identifier(role), os.environ[variable]))
        for table, rows in tables.items():
            copy_rows(conn, table, rows)
            print(f"{table:<17} {len(rows):>7,}")
    print(f"{'total':<17} {sum(len(rows) for rows in tables.values()):>7,}")


if __name__ == "__main__":
    main()
