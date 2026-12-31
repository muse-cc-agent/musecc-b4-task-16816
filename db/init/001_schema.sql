CREATE TABLE IF NOT EXISTS risk_events (
    txn_id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    amount_minor BIGINT NOT NULL,
    currency CHAR(3) NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL,
    risk_score NUMERIC(5, 4) NOT NULL,
    risk_band TEXT NOT NULL,
    signals JSONB NOT NULL DEFAULT '[]'::jsonb,
    device_id TEXT,
    ip TEXT,
    merchant_id TEXT,
    idempotency_key CHAR(32) NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS risk_events_occurred_idx
    ON risk_events (occurred_at, txn_id);
CREATE INDEX IF NOT EXISTS risk_events_band_idx
    ON risk_events (risk_band);
CREATE INDEX IF NOT EXISTS risk_events_account_idx
    ON risk_events (account_id);
CREATE TABLE IF NOT EXISTS migration_runs (
    id BIGSERIAL PRIMARY KEY,
    summary JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
