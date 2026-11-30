"""What the synthetic factory looks like: table rows, machines, products and tuning numbers.

No logic here. The simulation that uses these values is in generate.py.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

# --- Table rows (one class per table, fields named after the columns in db/init.sql) ---


@dataclass
class Line:
    line_id: int
    name: str
    area: str


@dataclass(frozen=True)  # frozen: machines are used as dictionary keys
class Machine:
    machine_id: str
    line_id: int
    machine_type: str
    model: str
    install_date: date | None


@dataclass
class Product:
    product_id: int
    pcb_model: str
    segment: str
    components_per_board: int
    ideal_cycle_time_s: int


@dataclass
class DowntimeReason:
    reason_code: str
    description_pt: str
    category: str


@dataclass
class WorkOrder:
    wo_id: str
    product_id: int
    line_id: int
    planned_qty: int
    start_ts: datetime
    end_ts: datetime | None
    status: str


@dataclass
class Board:
    board_serial: str
    wo_id: str
    produced_ts: datetime
    shift: str
    first_pass: bool
    final_status: str


@dataclass
class Defect:
    defect_id: int
    board_serial: str
    machine_id: str
    defect_type: str
    component_ref: str | None
    detected_ts: datetime
    confirmed: bool


@dataclass
class DowntimeEvent:
    event_id: int
    machine_id: str
    start_ts: datetime
    end_ts: datetime | None
    reason_code: str
    planned: bool
    operator_notes: str | None


@dataclass
class Dataset:
    """All rows. One field per table, in an order that respects the foreign keys."""

    lines: list[Line]
    machines: list[Machine]
    products: list[Product]
    downtime_reasons: list[DowntimeReason]
    work_orders: list[WorkOrder] = field(default_factory=list)
    boards: list[Board] = field(default_factory=list)
    defects: list[Defect] = field(default_factory=list)
    downtime_events: list[DowntimeEvent] = field(default_factory=list)


# --- Period ---

START = datetime(2026, 8, 3, 6, 0)  # Monday, start of shift A
END = START + timedelta(days=90)  # 2026-11-01 06:00, end of the last shift C

# --- Hidden patterns (see data/README.md) ---

REFLOW_LINE = 2
REFLOW_OVEN = "Linha2-FORNO"
REFLOW_WEEK_START = datetime(2026, 9, 14, 6)
REFLOW_WEEK_END = datetime(2026, 9, 21, 6)
REFLOW_BRIDGE_RATE = 0.06  # extra solder bridges per board while the oven drifts
BAD_PNP = "line_03_pnp_b"  # pick-and-place with frequent unplanned stops
BAD_PNP_MTBF_HOURS = 3
NOISY_AOI = "L1-AOI"  # old AOI with many false calls
NOISY_AOI_FALSE_CALL_RATE = 0.12
SHIFT_C_DEFECT_FACTOR = 1.4

# --- Rates ---

AOI_FALSE_CALL_RATE = 0.025  # per board
SPI_FALSE_CALL_RATE = 0.01
SPI_CATCH_RATE = 0.4  # share of the paste defects caught before the oven
BASE_DEFECT_RATE = 0.04  # chance that a board has real defects...
DEFECT_RATE_PER_1000_COMPONENTS = 0.015  # ...plus this much per 1000 components
SCRAP_RATE = 0.12  # share of the failed boards that cannot be reworked
NOTE_RATE = 0.6  # share of the stops with an operator note
UNREADABLE_REF_RATE = 0.02
OPEN_EVENTS = 4  # stops that the operators forgot to close
CODE_VARIANT_RATE = 0.04
DUPLICATE_EVENT_RATE = 0.02
DUPLICATE_DEFECT_RATE = 0.01

# --- Lines, machines and products ---

LINES = [
    Line(1, "Linha SMT 1", "Prédio A"),
    Line(2, "Linha SMT 2", "Prédio A"),
    Line(3, "Linha SMT 3", "Prédio B"),
]

# Each line was set up by a different team, so machine ids follow different conventions.
MACHINES = [
    Machine("L1-PRN", 1, "printer", "SP-700", date(2019, 3, 11)),
    Machine("L1-SPI", 1, "spi", "SPI-3D-200", date(2019, 3, 11)),
    Machine("L1-PNP1", 1, "pick_and_place", "PNP-X40", date(2019, 3, 18)),
    Machine("L1-PNP2", 1, "pick_and_place", "PNP-X40", date(2019, 3, 18)),
    Machine("L1-RFL", 1, "reflow", "RF-10Z", date(2019, 4, 1)),
    Machine("L1-AOI", 1, "aoi", "AOI-V5", None),
    Machine("Linha2-PRINTER", 2, "printer", "SP-700", date(2021, 6, 7)),
    Machine("Linha2-SPI", 2, "spi", "SPI-3D-200", date(2021, 6, 7)),
    Machine("Linha2-PP01", 2, "pick_and_place", "PNP-X60", date(2021, 6, 14)),
    Machine("Linha2-PP02", 2, "pick_and_place", "PNP-X60", date(2021, 6, 14)),
    Machine("Linha2-FORNO", 2, "reflow", "RF-10Z", date(2021, 6, 21)),
    Machine("Linha2-AOI", 2, "aoi", "AOI-V7", date(2021, 6, 21)),
    Machine("line_03_printer", 3, "printer", "SP-900", date(2024, 2, 5)),
    Machine("line_03_spi", 3, "spi", "SPI-3D-300", None),
    Machine("line_03_pnp_a", 3, "pick_and_place", "PNP-X60", date(2024, 2, 12)),
    Machine("line_03_pnp_b", 3, "pick_and_place", "PNP-X40", date(2024, 2, 12)),
    Machine("line_03_reflow", 3, "reflow", "RF-12Z", date(2024, 2, 19)),
    Machine("line_03_aoi", 3, "aoi", "AOI-V7", date(2024, 2, 19)),
]

PRODUCTS = [
    Product(1, "TLC-4410", "telecom", 1850, 330),
    Product(2, "TLC-5120", "telecom", 2200, 380),
    Product(3, "TLC-2300", "telecom", 950, 230),
    Product(4, "AUT-ECU7", "automotive", 1200, 270),
    Product(5, "AUT-BMS2", "automotive", 780, 210),
    Product(6, "AUT-CAM1", "automotive", 640, 190),
    Product(7, "IND-PLC3", "industrial", 1100, 250),
    Product(8, "IND-DRV5", "industrial", 520, 180),
]
LINE_PRODUCTS = {1: [1, 2, 3, 7], 2: [4, 5, 6, 7], 3: [3, 5, 6, 8]}  # line_id: product_ids

# --- Stops ---

DOWNTIME_REASONS = [
    DowntimeReason("FEEDER_JAM", "Feeder travado", "equipamento"),
    DowntimeReason("PICKUP_ERROR", "Falha de pega de componente", "equipamento"),
    DowntimeReason("NOZZLE_ERROR", "Bico (nozzle) danificado ou sujo", "equipamento"),
    DowntimeReason("NO_MATERIAL", "Falta de componente na linha", "material"),
    DowntimeReason("STENCIL_CLEAN", "Limpeza de estêncil fora do ciclo", "processo"),
    DowntimeReason("PASTE_EMPTY", "Falta de pasta de solda", "material"),
    DowntimeReason("CONVEYOR_JAM", "Placa presa na esteira", "equipamento"),
    DowntimeReason("TEMP_ALARM", "Alarme de temperatura do forno", "equipamento"),
    DowntimeReason("CAMERA_CALIB", "Calibração de câmera", "equipamento"),
    DowntimeReason("PROFILE_ADJ", "Ajuste do perfil térmico do forno", "processo"),
    DowntimeReason("OTHER", "Outros / não informado", "outros"),
    DowntimeReason("PM", "Manutenção preventiva", "manutenção planejada"),
    DowntimeReason("SETUP", "Troca de modelo (setup)", "setup"),
]

TYPICAL_STOP_MINUTES = {
    "FEEDER_JAM": 12,
    "PICKUP_ERROR": 8,
    "NOZZLE_ERROR": 20,
    "NO_MATERIAL": 35,
    "STENCIL_CLEAN": 10,
    "PASTE_EMPTY": 15,
    "CONVEYOR_JAM": 10,
    "TEMP_ALARM": 45,
    "CAMERA_CALIB": 25,
    "PROFILE_ADJ": 90,
    "OTHER": 20,
    "PM": 100,
    "SETUP": 45,
}

MTBF_HOURS = {"printer": 24, "spi": 48, "pick_and_place": 15, "reflow": 96, "aoi": 36}

# machine_type: {reason_code: weight}
FAILURE_REASONS = {
    "printer": {"STENCIL_CLEAN": 4, "PASTE_EMPTY": 3, "CONVEYOR_JAM": 1},
    "spi": {"CAMERA_CALIB": 3, "CONVEYOR_JAM": 1},
    "pick_and_place": {"FEEDER_JAM": 4, "PICKUP_ERROR": 3, "NOZZLE_ERROR": 2, "NO_MATERIAL": 2},
    "reflow": {"TEMP_ALARM": 3, "CONVEYOR_JAM": 1},
    "aoi": {"CAMERA_CALIB": 2, "CONVEYOR_JAM": 1, "OTHER": 1},
}

OPERATOR_NOTES = {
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

# --- Defects ---

DEFECT_WEIGHTS = {
    "missing_component": 22,
    "tombstone": 12,
    "solder_bridge": 18,
    "insufficient_solder": 22,
    "misalignment": 18,
    "wrong_polarity": 8,
}
PASTE_DEFECTS = ["insufficient_solder", "solder_bridge", "misalignment"]  # SPI can see these

# Which components each defect type can hit (R = resistor, C = capacitor, U = IC...)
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
