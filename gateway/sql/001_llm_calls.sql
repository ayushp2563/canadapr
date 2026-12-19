CREATE TABLE IF NOT EXISTS llm_calls (
  id BIGSERIAL PRIMARY KEY,
  app TEXT NOT NULL,
  provider TEXT NOT NULL DEFAULT 'primary',
  model TEXT NOT NULL,
  input_tokens INTEGER NOT NULL,
  output_tokens INTEGER NOT NULL,
  latency_ms INTEGER NOT NULL,
  estimated_cost_usd NUMERIC(16, 8),
  cache_status TEXT NOT NULL,
  status_code INTEGER NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Existing local DBs created before fallback landed.
ALTER TABLE llm_calls
  ADD COLUMN IF NOT EXISTS provider TEXT NOT NULL DEFAULT 'primary';

CREATE INDEX IF NOT EXISTS llm_calls_created_at_idx ON llm_calls (created_at);
CREATE INDEX IF NOT EXISTS llm_calls_app_idx ON llm_calls (app);
