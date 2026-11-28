-- Synthetic SMT factory schema.
-- Run by data/generate.py as factory_admin on every load: it drops and recreates all tables.
-- Timestamps are local factory time (no time zone), as most MES exports are.

DROP TABLE IF EXISTS defects, downtime_events, downtime_reasons, boards, work_orders,
    products, machines, lines CASCADE;

CREATE TABLE lines (
    line_id integer PRIMARY KEY,
    name    text NOT NULL,
    area    text NOT NULL
);

CREATE TABLE machines (
    machine_id   text PRIMARY KEY,  -- naming convention differs per line (L1-..., Linha2-..., line_03_...)
    line_id      integer NOT NULL REFERENCES lines,
    machine_type text NOT NULL
        CHECK (machine_type IN ('printer', 'spi', 'pick_and_place', 'reflow', 'aoi')),
    model        text NOT NULL,
    install_date date               -- NULL when unknown
);

CREATE TABLE products (
    product_id           integer PRIMARY KEY,
    pcb_model            text NOT NULL UNIQUE,
    segment              text NOT NULL CHECK (segment IN ('telecom', 'automotive', 'industrial')),
    components_per_board integer NOT NULL,
    ideal_cycle_time_s   integer NOT NULL
);

CREATE TABLE work_orders (
    wo_id       text PRIMARY KEY,
    product_id  integer NOT NULL REFERENCES products,
    line_id     integer NOT NULL REFERENCES lines,
    planned_qty integer NOT NULL,
    start_ts    timestamp NOT NULL,
    end_ts      timestamp,          -- NULL while planned or in progress
    status      text NOT NULL CHECK (status IN ('planned', 'in_progress', 'closed'))
);

CREATE TABLE boards (
    board_serial text PRIMARY KEY,
    wo_id        text NOT NULL REFERENCES work_orders,
    produced_ts  timestamp NOT NULL,
    shift        char(1) NOT NULL CHECK (shift IN ('A', 'B', 'C')),  -- C runs 22:00-06:00
    first_pass   boolean NOT NULL,  -- true = no confirmed defect at SPI/AOI
    final_status text NOT NULL CHECK (final_status IN ('ok', 'reworked', 'scrapped'))
);

CREATE TABLE defects (
    defect_id     integer PRIMARY KEY,
    board_serial  text NOT NULL REFERENCES boards,
    machine_id    text NOT NULL REFERENCES machines,  -- station that detected it (SPI or AOI)
    defect_type   text NOT NULL CHECK (defect_type IN ('missing_component', 'tombstone',
        'solder_bridge', 'insufficient_solder', 'misalignment', 'wrong_polarity')),
    component_ref text,                -- e.g. R12, C5, U3; NULL when unreadable
    detected_ts   timestamp NOT NULL,
    confirmed     boolean NOT NULL     -- false = false call (operator rejected it)
);

CREATE TABLE downtime_reasons (
    reason_code    text PRIMARY KEY,
    description_pt text NOT NULL,
    category       text NOT NULL
);

CREATE TABLE downtime_events (
    event_id       integer PRIMARY KEY,
    machine_id     text NOT NULL REFERENCES machines,
    start_ts       timestamp NOT NULL,
    end_ts         timestamp,          -- NULL = still open or never closed
    reason_code    text NOT NULL,      -- typed by operators, no FK: has variants like 'feeder jam'
    planned        boolean NOT NULL,
    operator_notes text                -- free text
);

CREATE INDEX ON work_orders (line_id, start_ts);
CREATE INDEX ON boards (wo_id);
CREATE INDEX ON boards (produced_ts);
CREATE INDEX ON defects (board_serial);
CREATE INDEX ON defects (machine_id, detected_ts);
CREATE INDEX ON downtime_events (machine_id, start_ts);

-- Read-only role for the agent. Its password is set by data/generate.py from AGENT_RO_PASSWORD.
-- The privileges (SELECT only) are the real guarantee; read-only default and timeout are extra layers.
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agent_ro') THEN
        CREATE ROLE agent_ro LOGIN;
    END IF;
END
$$;

ALTER ROLE agent_ro SET default_transaction_read_only = on;
ALTER ROLE agent_ro SET statement_timeout = '5s';

REVOKE ALL ON DATABASE factory FROM PUBLIC;
GRANT CONNECT ON DATABASE factory TO agent_ro;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO agent_ro;
GRANT SELECT ON lines, machines, products, work_orders, boards, defects,
    downtime_events, downtime_reasons TO agent_ro;
