CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TYPE trade_source AS ENUM ('internal', 'custodian', 'counterparty');
CREATE TYPE match_status AS ENUM ('matched', 'broken', 'unmatched');
CREATE TYPE exception_severity AS ENUM ('low', 'medium', 'high', 'critical');
CREATE TYPE exception_status AS ENUM ('open', 'assigned', 'resolved', 'escalated');
CREATE TYPE ingestion_status AS ENUM ('pending', 'processing', 'completed', 'failed', 'dlq');

CREATE TABLE raw_records (
    record_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    source trade_source NOT NULL,
    batch_id UUID NOT NULL,
    raw_payload JSONB NOT NULL,
    status ingestion_status NOT NULL DEFAULT 'pending',
    error_message TEXT,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE trades (
    trade_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    source trade_source NOT NULL,
    external_trade_id VARCHAR(128) NOT NULL,
    symbol VARCHAR(32) NOT NULL,
    quantity NUMERIC(20, 6) NOT NULL,
    price NUMERIC(20, 6) NOT NULL,
    settlement_date DATE NOT NULL,
    trade_date DATE,
    counterparty VARCHAR(128),
    currency VARCHAR(3) NOT NULL DEFAULT 'USD',
    fee NUMERIC(20, 6),
    raw_record_id UUID REFERENCES raw_records(record_id),
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
) PARTITION BY RANGE (settlement_date);

CREATE TABLE trades_2025_q1 PARTITION OF trades
    FOR VALUES FROM ('2025-01-01') TO ('2025-04-01');
CREATE TABLE trades_2025_q2 PARTITION OF trades
    FOR VALUES FROM ('2025-04-01') TO ('2025-07-01');
CREATE TABLE trades_2025_q3 PARTITION OF trades
    FOR VALUES FROM ('2025-07-01') TO ('2025-10-01');
CREATE TABLE trades_2025_q4 PARTITION OF trades
    FOR VALUES FROM ('2025-10-01') TO ('2026-01-01');
CREATE TABLE trades_2026_q1 PARTITION OF trades
    FOR VALUES FROM ('2026-01-01') TO ('2026-04-01');
CREATE TABLE trades_2026_q2 PARTITION OF trades
    FOR VALUES FROM ('2026-04-01') TO ('2026-07-01');

CREATE TABLE matches (
    match_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    internal_trade_id UUID NOT NULL REFERENCES trades(trade_id),
    external_trade_id UUID NOT NULL REFERENCES trades(trade_id),
    status match_status NOT NULL DEFAULT 'unmatched',
    match_type VARCHAR(64),
    match_score NUMERIC(5, 4) DEFAULT 1.0,
    matched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    settlement_date DATE NOT NULL
) PARTITION BY RANGE (settlement_date);

CREATE TABLE matches_2025_q1 PARTITION OF matches
    FOR VALUES FROM ('2025-01-01') TO ('2025-04-01');
CREATE TABLE matches_2025_q2 PARTITION OF matches
    FOR VALUES FROM ('2025-04-01') TO ('2025-07-01');
CREATE TABLE matches_2025_q3 PARTITION OF matches
    FOR VALUES FROM ('2025-07-01') TO ('2025-10-01');
CREATE TABLE matches_2025_q4 PARTITION OF matches
    FOR VALUES FROM ('2025-10-01') TO ('2026-01-01');
CREATE TABLE matches_2026_q1 PARTITION OF matches
    FOR VALUES FROM ('2026-01-01') TO ('2026-04-01');
CREATE TABLE matches_2026_q2 PARTITION OF matches
    FOR VALUES FROM ('2026-04-01') TO ('2026-07-01');

CREATE TABLE exceptions (
    exception_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    match_id UUID REFERENCES matches(match_id),
    internal_trade_id UUID REFERENCES trades(trade_id),
    external_trade_id UUID REFERENCES trades(trade_id),
    severity exception_severity NOT NULL DEFAULT 'medium',
    reason TEXT NOT NULL,
    status exception_status NOT NULL DEFAULT 'open',
    assigned_to VARCHAR(128),
    resolution_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

CREATE TABLE matching_rules (
    rule_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    counterparty VARCHAR(128),
    source trade_source,
    match_key VARCHAR(64) NOT NULL DEFAULT 'trade_id',
    fallback_keys JSONB NOT NULL DEFAULT '["symbol","quantity","price","settlement_date"]',
    price_tolerance_pct NUMERIC(5, 2) DEFAULT 0.01,
    quantity_tolerance INT DEFAULT 0,
    date_tolerance_days INT DEFAULT 0,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_trades_settlement_symbol_counterparty
    ON trades (settlement_date, symbol, counterparty);
CREATE INDEX idx_matches_status ON matches (status);
CREATE INDEX idx_exceptions_severity ON exceptions (severity);
CREATE INDEX idx_exceptions_assigned_to ON exceptions (assigned_to);
CREATE INDEX idx_exceptions_status ON exceptions (status);
CREATE INDEX idx_raw_records_batch ON raw_records (batch_id);
CREATE INDEX idx_raw_records_status ON raw_records (status);
