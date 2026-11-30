"""Generate the synthetic SMT factory dataset and load it into Postgres.

Deterministic: the same seed always gives the same rows. Every run executes db/init.sql
first, so the tables are dropped and recreated. Hidden patterns and dirty data are
documented in data/README.md.

    uv run python data/generate.py
"""

import os
import random
from dataclasses import fields, replace
from datetime import datetime, timedelta
from operator import attrgetter
from pathlib import Path
from typing import Any

import factory
import psycopg
from dotenv import load_dotenv
from factory import END, START, Board, Dataset, Defect, DowntimeEvent, Machine, Product, WorkOrder
from psycopg import sql

ROOT = Path(__file__).resolve().parent.parent
SEED = 42


def shift_of(ts: datetime) -> str:
    if 6 <= ts.hour < 14:
        return "A"
    if 14 <= ts.hour < 22:
        return "B"
    return "C"


def weighted_choice(rng: random.Random, weights: dict[str, int]) -> str:
    """Pick one key of a {option: weight} dictionary."""
    return rng.choices(list(weights), list(weights.values()))[0]


def component_ref(rng: random.Random, defect_type: str) -> str | None:
    if rng.random() < factory.UNREADABLE_REF_RATE:
        return None
    prefix = rng.choice(factory.REF_PREFIXES[defect_type])
    return prefix + str(rng.choices(factory.REF_NUMBERS, factory.REF_WEIGHTS)[0])


class LineSimulator:
    """Walks one line through the 90 days. Each step either stops the line or makes a board."""

    def __init__(self, rng: random.Random, line_id: int, data: Dataset) -> None:
        self.rng = rng
        self.line_id = line_id
        self.data = data
        self.machines = [m for m in factory.MACHINES if m.line_id == line_id]
        self.spi = self.first_machine("spi")
        self.aoi = self.first_machine("aoi")

        self.now = START
        self.work_order: WorkOrder  # both set by start_work_order
        self.product: Product
        self.boards_in_order = 0
        self.boards_in_line = 0
        self.oven_needs_fix = line_id == factory.REFLOW_LINE
        self.next_failure = {m: START + self.time_to_failure(m) for m in self.machines}
        # one machine per day, at 10:00, every week
        self.next_maintenance = {
            m: START + timedelta(days=day, hours=4) for day, m in enumerate(self.machines)
        }
        # every line ends the period with a stop that is still open
        self.final_stop_at = END - timedelta(minutes=rng.randint(30, 180))

    def first_machine(self, machine_type: str) -> Machine:
        return next(m for m in self.machines if m.machine_type == machine_type)

    def time_to_failure(self, machine: Machine) -> timedelta:
        mtbf = factory.MTBF_HOURS[machine.machine_type]
        if machine.machine_id == factory.BAD_PNP:
            mtbf = factory.BAD_PNP_MTBF_HOURS
        return timedelta(hours=self.rng.expovariate(1 / mtbf))

    # --- Main loop ---

    def run(self) -> None:
        self.start_work_order()
        while self.now < END:
            self.step()
        self.plan_next_work_order()

    def step(self) -> None:
        if self.now >= self.final_stop_at:
            self.final_stop()
        elif self.boards_in_order == self.work_order.planned_qty:
            self.close_work_order()
            self.start_work_order()
        elif min(self.next_maintenance.values()) <= self.now:
            self.do_maintenance()
        elif min(self.next_failure.values()) <= self.now:
            self.handle_failure()
        elif self.oven_needs_fix and self.now >= factory.REFLOW_WEEK_END:
            self.fix_oven()
        else:
            self.produce_board()

    # --- Stops: each one moves the clock forward ---

    def stop(
        self, machine_id: str, reason: str, planned: bool = False, minutes: float | None = None
    ) -> None:
        if minutes is None:
            minutes = factory.TYPICAL_STOP_MINUTES[reason] * self.rng.lognormvariate(0, 0.5)
        note = self.operator_note(reason)
        end = self.now + timedelta(seconds=round(minutes * 60))
        self.data.downtime_events.append(
            DowntimeEvent(
                event_id=0,  # numbered at the end
                machine_id=machine_id,
                start_ts=self.now,
                end_ts=end if end <= END else None,  # still open when the data ends
                reason_code=reason,
                planned=planned,
                operator_notes=note,
            )
        )
        self.now = end

    def operator_note(self, reason: str) -> str | None:
        if self.rng.random() >= factory.NOTE_RATE:
            return None
        n = self.line_id
        return self.rng.choice(factory.OPERATOR_NOTES[reason]).format(
            line=self.rng.choice([f"L{n}", f"Linha {n}", f"line_0{n}", f"linha{n}"]),
            slot=self.rng.randint(1, 60),
            nozzle=self.rng.randint(1, 8),
            zone=self.rng.randint(1, 10),
            model=self.product.pcb_model,
        )

    def do_maintenance(self) -> None:
        machine = min(self.next_maintenance, key=self.next_maintenance.__getitem__)
        self.stop(machine.machine_id, "PM", planned=True)
        self.next_maintenance[machine] += timedelta(days=7)

    def handle_failure(self) -> None:
        machine = min(self.next_failure, key=self.next_failure.__getitem__)
        reason = weighted_choice(self.rng, factory.FAILURE_REASONS[machine.machine_type])
        self.stop(machine.machine_id, reason)
        self.next_failure[machine] = self.now + self.time_to_failure(machine)

    def fix_oven(self) -> None:
        self.stop(factory.REFLOW_OVEN, "PROFILE_ADJ")
        self.oven_needs_fix = False

    def final_stop(self) -> None:
        machine = self.rng.choice(self.machines)
        minutes_left = (END - self.now).total_seconds() / 60
        self.stop(machine.machine_id, "OTHER", minutes=minutes_left + 240)

    # --- Work orders ---

    def close_work_order(self) -> None:
        self.work_order.end_ts = self.data.boards[-1].produced_ts
        self.work_order.status = "closed"

    def start_work_order(self) -> None:
        products = factory.LINE_PRODUCTS[self.line_id]
        self.product = self.find_product(self.rng.choice(products))
        self.stop(self.first_machine("pick_and_place").machine_id, "SETUP", planned=True)
        self.work_order = self.add_work_order(
            self.product.product_id, self.random_qty(), self.now, "in_progress"
        )
        self.boards_in_order = 0

    def plan_next_work_order(self) -> None:
        """Order already released by planning, not started yet."""
        product_id = self.rng.choice(factory.LINE_PRODUCTS[self.line_id])
        qty = self.random_qty()
        self.add_work_order(
            product_id, qty, END + timedelta(hours=self.rng.randint(2, 30)), "planned"
        )

    def add_work_order(
        self, product_id: int, planned_qty: int, start_ts: datetime, status: str
    ) -> WorkOrder:
        work_order = WorkOrder(
            wo_id=f"{self.line_id}-{len(self.data.work_orders)}",  # renumbered at the end
            product_id=product_id,
            line_id=self.line_id,
            planned_qty=planned_qty,
            start_ts=start_ts,
            end_ts=None,
            status=status,
        )
        self.data.work_orders.append(work_order)
        return work_order

    def find_product(self, product_id: int) -> Product:
        return next(p for p in factory.PRODUCTS if p.product_id == product_id)

    def random_qty(self) -> int:
        return self.rng.randint(25, 90) * 10

    # --- Boards and defects ---

    def produce_board(self) -> None:
        cycle_time = self.product.ideal_cycle_time_s * self.rng.uniform(1.05, 1.35)
        self.now += timedelta(seconds=round(cycle_time))
        if self.now >= END:
            return
        self.boards_in_order += 1
        self.boards_in_line += 1
        serial = f"SN{self.line_id}{self.boards_in_line:06d}"
        defects = self.real_defects(serial) + self.oven_defects(serial) + self.false_calls(serial)
        first_pass = not any(d.confirmed for d in defects)
        self.data.defects.extend(defects)
        self.data.boards.append(
            Board(
                board_serial=serial,
                wo_id=self.work_order.wo_id,
                produced_ts=self.now,
                shift=shift_of(self.now),
                first_pass=first_pass,
                final_status=self.final_status(first_pass),
            )
        )

    def final_status(self, first_pass: bool) -> str:
        if first_pass:
            return "ok"
        return "scrapped" if self.rng.random() < factory.SCRAP_RATE else "reworked"

    def real_defects(self, serial: str) -> list[Defect]:
        rate = factory.BASE_DEFECT_RATE + (
            self.product.components_per_board / 1000 * factory.DEFECT_RATE_PER_1000_COMPONENTS
        )
        if shift_of(self.now) == "C":
            rate *= factory.SHIFT_C_DEFECT_FACTOR
        if self.rng.random() >= rate:
            return []
        # most failed boards have one defect, a few have two or three
        count = 1 + (self.rng.random() < 0.25) + (self.rng.random() < 0.05)
        return [self.real_defect(serial) for _ in range(count)]

    def real_defect(self, serial: str) -> Defect:
        defect_type = weighted_choice(self.rng, factory.DEFECT_WEIGHTS)
        seen_by_spi = (
            defect_type in factory.PASTE_DEFECTS and self.rng.random() < factory.SPI_CATCH_RATE
        )
        return self.defect(serial, self.spi if seen_by_spi else self.aoi, defect_type, True)

    def oven_defects(self, serial: str) -> list[Defect]:
        """Line 2, reflow week: bridges form in the oven, so only the AOI sees them."""
        drifting = (
            self.line_id == factory.REFLOW_LINE
            and factory.REFLOW_WEEK_START <= self.now < factory.REFLOW_WEEK_END
        )
        if drifting and self.rng.random() < factory.REFLOW_BRIDGE_RATE:
            return [self.defect(serial, self.aoi, "solder_bridge", True)]
        return []

    def false_calls(self, serial: str) -> list[Defect]:
        found = []
        aoi_rate = factory.AOI_FALSE_CALL_RATE
        if self.aoi.machine_id == factory.NOISY_AOI:
            aoi_rate = factory.NOISY_AOI_FALSE_CALL_RATE
        if self.rng.random() < aoi_rate:
            defect_type = weighted_choice(self.rng, factory.DEFECT_WEIGHTS)
            found.append(self.defect(serial, self.aoi, defect_type, False))
        if self.rng.random() < factory.SPI_FALSE_CALL_RATE:
            defect_type = self.rng.choice(factory.PASTE_DEFECTS)
            found.append(self.defect(serial, self.spi, defect_type, False))
        return found

    def defect(self, serial: str, station: Machine, defect_type: str, confirmed: bool) -> Defect:
        # the SPI inspects minutes before the board leaves the line, the AOI right before
        earliest, latest = (240, 540) if station == self.spi else (30, 120)
        seconds_before = self.rng.randint(earliest, latest)
        return Defect(
            defect_id=0,  # numbered at the end
            board_serial=serial,
            machine_id=station.machine_id,
            defect_type=defect_type,
            component_ref=component_ref(self.rng, defect_type),
            detected_ts=self.now - timedelta(seconds=seconds_before),
            confirmed=confirmed,
        )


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


def main() -> None:
    load_dotenv(ROOT / ".env")
    data = build_dataset()
    tables = {f.name: getattr(data, f.name) for f in fields(data)}
    with psycopg.connect(  # one transaction: all or nothing
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname="factory",
        user="factory_admin",
        password=os.environ["FACTORY_ADMIN_PASSWORD"],
    ) as conn:
        conn.execute((ROOT / "db" / "init.sql").read_text())
        conn.execute(
            sql.SQL("ALTER ROLE agent_ro PASSWORD {}").format(os.environ["AGENT_RO_PASSWORD"])
        )
        for table, rows in tables.items():
            copy_rows(conn, table, rows)
            print(f"{table:<17} {len(rows):>7,}")
    print(f"{'total':<17} {sum(len(rows) for rows in tables.values()):>7,}")


if __name__ == "__main__":
    main()
