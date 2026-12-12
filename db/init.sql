-- Synthetic SMT factory schema.
-- Run by data/generate.py as factory_admin on every load: it drops and recreates the factory
-- tables (the demo counters at the end are kept).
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

-- Descriptions in Portuguese: the agent's RAG index reads them to find the right tables.
COMMENT ON TABLE lines IS 'Linhas de montagem SMT da fábrica.';
COMMENT ON TABLE machines IS 'Máquinas de cada linha: impressora de pasta, SPI, pick-and-place, forno de refusão e AOI.';
COMMENT ON TABLE products IS 'Modelos de placa eletrônica produzidos, com segmento, componentes por placa e tempo de ciclo ideal.';
COMMENT ON TABLE work_orders IS 'Ordens de produção: qual produto, em qual linha, quantidade planejada, início e fim.';
COMMENT ON TABLE boards IS 'Placas produzidas, uma linha por placa: horário, turno, se passou de primeira e o status final.';
COMMENT ON TABLE defects IS 'Defeitos apontados pelo SPI ou pela AOI em cada placa, confirmados ou falso alarme.';
COMMENT ON TABLE downtime_events IS 'Paradas de máquina: início, fim, motivo, se foi planejada e anotações do operador.';
COMMENT ON TABLE downtime_reasons IS 'Catálogo de motivos de parada, com descrição em português e categoria.';
COMMENT ON COLUMN machines.machine_id IS 'Código da máquina; cada linha usa um padrão diferente, então filtre a linha por line_id.';
COMMENT ON COLUMN products.ideal_cycle_time_s IS 'Tempo de ciclo ideal por placa, em segundos.';
COMMENT ON COLUMN boards.shift IS 'Turno: A (06-14h), B (14-22h), C (22-06h, atravessa a meia-noite).';
COMMENT ON COLUMN boards.first_pass IS 'Verdadeiro se a placa não teve nenhum defeito confirmado (base do FPY).';
COMMENT ON COLUMN boards.final_status IS 'ok, reworked (retrabalhada) ou scrapped (refugada).';
COMMENT ON COLUMN defects.machine_id IS 'Estação que detectou o defeito (SPI ou AOI).';
COMMENT ON COLUMN defects.component_ref IS 'Referência do componente na placa, como R12 ou C5.';
COMMENT ON COLUMN defects.confirmed IS 'Falso = falso alarme: o operador não confirmou o defeito.';
COMMENT ON COLUMN downtime_events.end_ts IS 'Fim da parada; nulo quando a parada está em aberto.';
COMMENT ON COLUMN downtime_events.reason_code IS 'Código digitado no MES, com variações de escrita; normalize antes de juntar com downtime_reasons.';
COMMENT ON COLUMN downtime_events.planned IS 'Verdadeiro para paradas planejadas (setup, preventiva).';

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

-- Usage counters of the public demo (demo/limits.py), written by demo_app. They survive reloads,
-- and agent_ro has no USAGE on this schema, so it can neither read nor write them.
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'demo_app') THEN
        CREATE ROLE demo_app LOGIN;
    END IF;
END
$$;

GRANT CONNECT ON DATABASE factory TO demo_app;
CREATE SCHEMA IF NOT EXISTS demo;
REVOKE ALL ON SCHEMA demo FROM PUBLIC;
GRANT USAGE ON SCHEMA demo TO demo_app;

CREATE TABLE IF NOT EXISTS demo.questions (  -- one row per free question, kept for one day
    ip       text NOT NULL,
    asked_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS questions_ip_asked_at ON demo.questions (ip, asked_at);

CREATE TABLE IF NOT EXISTS demo.daily_tokens (  -- input + output tokens spent per day
    day    date PRIMARY KEY,
    tokens bigint NOT NULL
);

GRANT SELECT, INSERT, DELETE ON demo.questions TO demo_app;
GRANT SELECT, INSERT, UPDATE ON demo.daily_tokens TO demo_app;
