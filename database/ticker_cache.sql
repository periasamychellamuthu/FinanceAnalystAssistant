-- Ticker lookup cache owned by the ticker-fetching tool.
-- Cache only successful company-name to ticker mappings; do not cache news or sentiment.

CREATE TABLE IF NOT EXISTS ticker_lookup_cache (
    id BIGSERIAL PRIMARY KEY,
    normalized_company_name TEXT NOT NULL,
    ticker TEXT NOT NULL,
    company_name TEXT,
    source TEXT NOT NULL,
    resolved_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS ticker_lookup_cache_normalized_company_name_idx
    ON ticker_lookup_cache (normalized_company_name);

CREATE INDEX IF NOT EXISTS ticker_lookup_cache_expires_at_idx
    ON ticker_lookup_cache (expires_at);
