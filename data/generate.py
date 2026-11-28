"""Generate the synthetic SMT factory dataset and load it into Postgres.

Deterministic: the same seed always gives the same rows. Every run executes db/init.sql
first, so the tables are dropped and recreated. Hidden patterns and dirty data are
documented in data/README.md.

    uv run python data/generate.py
"""

import os
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg import sql

ROOT = Path(__file__).resolve().parent.parent
SEED = 42
START = datetime(2026, 8, 3, 6, 0)  # Monday, start of shift A
END = START + timedelta(days=90)  # 2026-11-01 06:00, end of the last shift C

# Hidden patterns (see data/README.md)
REFLOW_WEEK = (datetime(2026, 9, 14, 6), datetime(2026, 9, 21, 6))  # line 2 oven drifting
BAD_PNP = "line_03_pnp_b"  # pick-and-place with frequent unplanned stops
NOISY_AOI = "L1-AOI"  # old AOI with many false calls
SHIFT_C_DEFECT_FACTOR = 1.4

LINES = [
    (1, "Linha SMT 1", "Prédio A"),
    (2, "Linha SMT 2", "Prédio A"),
    (3, "Linha SMT 3", "Prédio B"),
]

# Each line was set up by a different team, so machine ids follow different conventions.
# (machine_id, line_id, machine_type, model, install_date)
MACHINES = [
    ("L1-PRN", 1, "printer", "SP-700", date(2019, 3, 11)),
    ("L1-SPI", 1, "spi", "SPI-3D-200", date(2019, 3, 11)),
    ("L1-PNP1", 1, "pick_and_place", "PNP-X40", date(2019, 3, 18)),
    ("L1-PNP2", 1, "pick_and_place", "PNP-X40", date(2019, 3, 18)),
    ("L1-RFL", 1, "reflow", "RF-10Z", date(2019, 4, 1)),
    ("L1-AOI", 1, "aoi", "AOI-V5", None),
    ("Linha2-PRINTER", 2, "printer", "SP-700", date(2021, 6, 7)),
    ("Linha2-SPI", 2, "spi", "SPI-3D-200", date(2021, 6, 7)),
    ("Linha2-PP01", 2, "pick_and_place", "PNP-X60", date(2021, 6, 14)),
    ("Linha2-PP02", 2, "pick_and_place", "PNP-X60", date(2021, 6, 14)),
    ("Linha2-FORNO", 2, "reflow", "RF-10Z", date(2021, 6, 21)),
    ("Linha2-AOI", 2, "aoi", "AOI-V7", date(2021, 6, 21)),
    ("line_03_printer", 3, "printer", "SP-900", date(2024, 2, 5)),
    ("line_03_spi", 3, "spi", "SPI-3D-300", None),
    ("line_03_pnp_a", 3, "pick_and_place", "PNP-X60", date(2024, 2, 12)),
    ("line_03_pnp_b", 3, "pick_and_place", "PNP-X40", date(2024, 2, 12)),  # moved from line 1
    ("line_03_reflow", 3, "reflow", "RF-12Z", date(2024, 2, 19)),
    ("line_03_aoi", 3, "aoi", "AOI-V7", date(2024, 2, 19)),
]

# (product_id, pcb_model, segment, components_per_board, ideal_cycle_time_s)
PRODUCTS = [
    (1, "TLC-4410", "telecom", 1850, 330),
    (2, "TLC-5120", "telecom", 2200, 380),
    (3, "TLC-2300", "telecom", 950, 230),
    (4, "AUT-ECU7", "automotive", 1200, 270),
    (5, "AUT-BMS2", "automotive", 780, 210),
    (6, "AUT-CAM1", "automotive", 640, 190),
    (7, "IND-PLC3", "industrial", 1100, 250),
    (8, "IND-DRV5", "industrial", 520, 180),
]
LINE_PRODUCTS = {1: [1, 2, 3, 7], 2: [4, 5, 6, 7], 3: [3, 5, 6, 8]}

# reason_code: (description_pt, category, mean duration in minutes)
REASONS = {
    "FEEDER_JAM": ("Feeder travado", "equipamento", 12),
    "PICKUP_ERROR": ("Falha de pega de componente", "equipamento", 8),
    "NOZZLE_ERROR": ("Bico (nozzle) danificado ou sujo", "equipamento", 20),
    "NO_MATERIAL": ("Falta de componente na linha", "material", 35),
    "STENCIL_CLEAN": ("Limpeza de estêncil fora do ciclo", "processo", 10),
    "PASTE_EMPTY": ("Falta de pasta de solda", "material", 15),
    "CONVEYOR_JAM": ("Placa presa na esteira", "equipamento", 10),
    "TEMP_ALARM": ("Alarme de temperatura do forno", "equipamento", 45),
    "CAMERA_CALIB": ("Calibração de câmera", "equipamento", 25),
    "PROFILE_ADJ": ("Ajuste do perfil térmico do forno", "processo", 90),
    "OTHER": ("Outros / não informado", "outros", 20),
    "PM": ("Manutenção preventiva", "manutenção planejada", 100),
    "SETUP": ("Troca de modelo (setup)", "setup", 45),
}

# Unplanned stops per machine type: (mean hours between failures, [(reason, weight)])
FAILURES = {
    "printer": (24, [("STENCIL_CLEAN", 4), ("PASTE_EMPTY", 3), ("CONVEYOR_JAM", 1)]),
    "spi": (48, [("CAMERA_CALIB", 3), ("CONVEYOR_JAM", 1)]),
    "pick_and_place": (
        15,
        [("FEEDER_JAM", 4), ("PICKUP_ERROR", 3), ("NOZZLE_ERROR", 2), ("NO_MATERIAL", 2)],
    ),
    "reflow": (96, [("TEMP_ALARM", 3), ("CONVEYOR_JAM", 1)]),
    "aoi": (36, [("CAMERA_CALIB", 2), ("CONVEYOR_JAM", 1), ("OTHER", 1)]),
}

NOTES = {
    "FEEDER_JAM": [
        "feeder {slot} travando de novo",
        "feeder travado na {line}, limpo e liberado",
        "troquei o feeder do slot {slot}",
    ],
    "PICKUP_ERROR": [
        "muita perda de pega, bico {nozzle}",
        "pick up error direto, ajustei o vacuo",
        "perda de componente 0402 na {line}",
    ],
    "NOZZLE_ERROR": ["bico {nozzle} quebrado, trocado", "nozzle sujo, feita limpeza"],
    "NO_MATERIAL": [
        "aguardando material do almox",
        "faltou rolo, esperando reposição",
        "sem componente p/ {model}",
    ],
    "STENCIL_CLEAN": ["limpeza de estencil fora do ciclo", "estencil sujo, limpeza manual"],
    "PASTE_EMPTY": ["acabou a pasta", "pasta acabou, esperando pote novo da geladeira"],
    "CONVEYOR_JAM": ["placa enroscou na esteira", "esteira travou na entrada da {line}"],
    "TEMP_ALARM": [
        "alarme de temperatura zona {zone}",
        "forno fora da faixa, aguardando estabilizar",
    ],
    "CAMERA_CALIB": ["recalibrei a camera", "camera desalinhada na {line}, calibrado"],
    "PROFILE_ADJ": [
        "muita ponte de solda na AOI essa semana, perfil do forno da {line} recalibrado"
    ],
    "OTHER": ["parada sem motivo informado", "ver com supervisor", "??"],
    "PM": ["PM semanal ok", "preventiva conforme plano", "PM - troca de filtros"],
    "SETUP": [
        "setup p/ {model}",
        "troca de modelo {model} na {line}",
        "setup demorou, faltou feeder",
    ],
}

DEFECT_WEIGHTS = {
    "missing_component": 22,
    "tombstone": 12,
    "solder_bridge": 18,
    "insufficient_solder": 22,
    "misalignment": 18,
    "wrong_polarity": 8,
}
PASTE_DEFECTS = ["insufficient_solder", "solder_bridge", "misalignment"]  # SPI can see these
REF_PREFIXES = {
    "missing_component": "RCUDLQ",
    "tombstone": "RC",
    "solder_bridge": "UJ",
    "insufficient_solder": "RCUJ",
    "misalignment": "RCUQ",
    "wrong_polarity": "DCU",
}
REF_NUMBERS = range(1, 121)
REF_WEIGHTS = [n**-0.7 for n in REF_NUMBERS]  # low reference numbers show up more often


def shift_of(ts):
    return "A" if 6 <= ts.hour < 14 else "B" if 14 <= ts.hour < 22 else "C"


def component_ref(rng, defect_type):
    if rng.random() < 0.02:
        return None  # unreadable on the inspection image
    return rng.choice(REF_PREFIXES[defect_type]) + str(rng.choices(REF_NUMBERS, REF_WEIGHTS)[0])


def board_defects(rng, serial, line_id, product, ts):
    """Defect rows found on one board: real defects plus SPI/AOI false calls."""
    spi = next(m[0] for m in MACHINES if m[1] == line_id and m[2] == "spi")
    aoi = next(m[0] for m in MACHINES if m[1] == line_id and m[2] == "aoi")

    def defect(station, defect_type, confirmed):
        before = rng.randint(240, 540) if station == spi else rng.randint(30, 120)
        return [
            serial,
            station,
            defect_type,
            component_ref(rng, defect_type),
            ts - timedelta(seconds=before),
            confirmed,
        ]

    found = []
    p = 0.04 + product[3] / 1000 * 0.015  # more components, more chances to fail
    if shift_of(ts) == "C":
        p *= SHIFT_C_DEFECT_FACTOR
    if rng.random() < p:
        for _ in range(1 + (rng.random() < 0.25) + (rng.random() < 0.05)):
            dtype = rng.choices(list(DEFECT_WEIGHTS), list(DEFECT_WEIGHTS.values()))[0]
            station = spi if dtype in PASTE_DEFECTS and rng.random() < 0.4 else aoi
            found.append(defect(station, dtype, True))
    if line_id == 2 and REFLOW_WEEK[0] <= ts < REFLOW_WEEK[1] and rng.random() < 0.06:
        found.append(defect(aoi, "solder_bridge", True))  # bridges form in the oven: AOI only
    if rng.random() < (0.12 if aoi == NOISY_AOI else 0.025):
        dtype = rng.choices(list(DEFECT_WEIGHTS), list(DEFECT_WEIGHTS.values()))[0]
        found.append(defect(aoi, dtype, False))
    if rng.random() < 0.01:
        found.append(defect(spi, rng.choice(PASTE_DEFECTS), False))
    return found


def simulate_line(rng, line_id, data):
    """Walk one line through the 90 days: setups, preventive maintenance, failures, boards."""
    machines = [m for m in MACHINES if m[1] == line_id]
    labels = [f"L{line_id}", f"Linha {line_id}", f"line_0{line_id}", f"linha{line_id}"]
    setup_machine = next(m[0] for m in machines if m[2] == "pick_and_place")
    t = START
    model = None

    def mtbf_hours(machine, at):
        hours = 3 if machine[0] == BAD_PNP else FAILURES[machine[2]][0]
        if machine[0] == "Linha2-FORNO" and REFLOW_WEEK[0] <= at < REFLOW_WEEK[1]:
            hours /= 8
        return hours

    def stop(machine_id, reason, planned, minutes=None):
        nonlocal t
        minutes = minutes or REASONS[reason][2] * rng.lognormvariate(0, 0.5)
        note = None
        if rng.random() < 0.6:
            note = rng.choice(NOTES[reason]).format(
                line=rng.choice(labels),
                slot=rng.randint(1, 60),
                nozzle=rng.randint(1, 8),
                zone=rng.randint(1, 10),
                model=model,
            )
        end = t + timedelta(seconds=round(minutes * 60))
        data["downtime_events"].append(
            [machine_id, t, end if end <= END else None, reason, planned, note]
        )
        t = end

    next_fail = {m[0]: t + timedelta(hours=rng.expovariate(1 / mtbf_hours(m, t))) for m in machines}
    next_pm = {m[0]: START + timedelta(days=i, hours=4) for i, m in enumerate(machines)}
    open_stop_at = END - timedelta(minutes=rng.randint(30, 180))  # each line ends with a stop
    reflow_fixed = line_id != 2
    wo, made, board_seq = None, 0, 0

    while t < END:
        if t >= open_stop_at:
            stop(
                rng.choice(machines)[0],
                "OTHER",
                False,
                minutes=(END - t).total_seconds() / 60 + 240,
            )
        elif wo is None or made == wo[3]:
            if wo:
                wo[5], wo[6] = data["boards"][-1][2], "closed"
            product = PRODUCTS[rng.choice(LINE_PRODUCTS[line_id]) - 1]
            model = product[1]
            stop(setup_machine, "SETUP", True)
            wo = [
                (line_id, len(data["work_orders"])),
                product[0],
                line_id,
                rng.randint(25, 90) * 10,
                t,
                None,
                "in_progress",
            ]
            data["work_orders"].append(wo)
            made = 0
        elif min(next_pm.values()) <= t:
            machine_id = min(next_pm, key=next_pm.get)
            stop(machine_id, "PM", True)
            next_pm[machine_id] += timedelta(days=7)
        elif min(next_fail.values()) <= t:
            machine = next(m for m in machines if m[0] == min(next_fail, key=next_fail.get))
            reasons, weights = zip(*FAILURES[machine[2]][1])
            stop(machine[0], rng.choices(reasons, weights)[0], False)
            next_fail[machine[0]] = t + timedelta(hours=rng.expovariate(1 / mtbf_hours(machine, t)))
        elif not reflow_fixed and t >= REFLOW_WEEK[1]:
            stop("Linha2-FORNO", "PROFILE_ADJ", False)
            reflow_fixed = True
        else:
            t += timedelta(seconds=round(product[4] * rng.uniform(1.05, 1.35)))
            if t >= END:
                break
            board_seq += 1
            serial = f"SN{line_id}{board_seq:06d}"
            defects = board_defects(rng, serial, line_id, product, t)
            first_pass = not any(d[5] for d in defects)
            final = "ok" if first_pass else "scrapped" if rng.random() < 0.12 else "reworked"
            data["boards"].append([serial, wo[0], t, shift_of(t), first_pass, final])
            data["defects"].extend(defects)
            made += 1

    # next order already released by planning, not started yet
    data["work_orders"].append(
        [
            (line_id, len(data["work_orders"])),
            rng.choice(LINE_PRODUCTS[line_id]),
            line_id,
            rng.randint(25, 90) * 10,
            END + timedelta(hours=rng.randint(2, 30)),
            None,
            "planned",
        ]
    )


def add_dirt(rng, data):
    """Real factory data is messy: duplicates, typed code variants, events never closed."""
    events = data["downtime_events"]
    closed_unplanned = [e for e in events if not e[4] and e[2] is not None]
    for event in rng.sample(closed_unplanned, 4):
        event[2] = None  # operator never closed it
    for event in rng.sample(events, round(len(events) * 0.04)):
        code = event[3]
        event[3] = rng.choice(
            [code.lower(), code.replace("_", " ").title(), code.replace("_", "-"), code + " "]
        )
    events += [list(e) for e in rng.sample(events, round(len(events) * 0.02))]
    defects = data["defects"]
    defects += [list(d) for d in rng.sample(defects, round(len(defects) * 0.01))]  # double scan


def build_dataset(seed=SEED):
    rng = random.Random(seed)
    data = {
        "lines": LINES,
        "machines": MACHINES,
        "products": PRODUCTS,
        "downtime_reasons": [(code, desc, cat) for code, (desc, cat, _) in REASONS.items()],
        "work_orders": [],
        "boards": [],
        "defects": [],
        "downtime_events": [],
    }
    for line_id, _, _ in LINES:
        simulate_line(rng, line_id, data)
    add_dirt(rng, data)

    # ERP-style order numbers, sequential by start time
    data["work_orders"].sort(key=lambda w: w[4])
    wo_ids = {}
    for i, wo in enumerate(data["work_orders"], 1):
        wo_ids[wo[0]] = wo[0] = f"WO-{i:05d}"
    for board in data["boards"]:
        board[1] = wo_ids[board[1]]

    data["defects"].sort(key=lambda d: (d[4], d[0]))
    data["defects"] = [[i, *d] for i, d in enumerate(data["defects"], 1)]
    data["downtime_events"].sort(key=lambda e: (e[1], e[0]))
    data["downtime_events"] = [[i, *e] for i, e in enumerate(data["downtime_events"], 1)]
    return data


def main():
    load_dotenv(ROOT / ".env")
    data = build_dataset()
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
        for table, rows in data.items():
            with conn.cursor().copy(
                sql.SQL("COPY {} FROM STDIN").format(sql.Identifier(table))
            ) as copy:
                for row in rows:
                    copy.write_row(row)
    for table, rows in data.items():
        print(f"{table:<17} {len(rows):>7,}")
    print(f"{'total':<17} {sum(len(r) for r in data.values()):>7,}")


if __name__ == "__main__":
    main()
