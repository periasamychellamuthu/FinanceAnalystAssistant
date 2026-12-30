-- Rebalancing Assistant factual persistence.
-- PostgreSQL is the deterministic source of truth for the latest accepted baseline per client.
-- Analysis, proposal, and audit snapshots are stored here for Slice 4 and may later feed episodic/RAG memory.

CREATE TABLE IF NOT EXISTS rebalancing_static_clients (
    client_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO rebalancing_static_clients (client_id, display_name)
VALUES
    ('client_alpha', 'Client Alpha'),
    ('client_bravo', 'Client Bravo'),
    ('client_charlie', 'Client Charlie'),
    ('client_delta', 'Client Delta'),
    ('client_echo', 'Client Echo')
ON CONFLICT (client_id) DO NOTHING;

CREATE TABLE IF NOT EXISTS rebalancing_client_baselines (
    client_id TEXT PRIMARY KEY REFERENCES rebalancing_static_clients (client_id),
    portfolio_name TEXT NOT NULL,
    baseline_snapshot JSONB NOT NULL,
    assumptions_snapshot JSONB NOT NULL DEFAULT '[]'::jsonb,
    warnings_snapshot JSONB NOT NULL DEFAULT '[]'::jsonb,
    accepted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rebalancing_audit_events (
    id BIGSERIAL PRIMARY KEY,
    client_id TEXT NOT NULL REFERENCES rebalancing_static_clients (client_id),
    event_type TEXT NOT NULL,
    request_id TEXT NOT NULL,
    event_snapshot JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS rebalancing_audit_events_client_created_idx
    ON rebalancing_audit_events (client_id, created_at DESC);

CREATE INDEX IF NOT EXISTS rebalancing_audit_events_type_idx
    ON rebalancing_audit_events (event_type);

-- Planned Investment: one editable draft per client, in the baseline form shape.
-- Cleared whenever the Current Investment baseline is saved.
CREATE TABLE IF NOT EXISTS rebalancing_client_drafts (
    client_id TEXT PRIMARY KEY REFERENCES rebalancing_static_clients (client_id),
    draft_snapshot JSONB NOT NULL,
    latest_analysis JSONB,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
