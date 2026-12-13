-- ============================================================================
-- AUTONOMOUS ERP: SUPABASE POSTGRESQL SCHEMA
-- Run this in your Supabase Dashboard -> SQL Editor -> Click "Run"
-- ============================================================================

-- 1. Persistent Ledger Balance (single-row state table)
CREATE TABLE IF NOT EXISTS public.ledger_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    balance DOUBLE PRECISION NOT NULL DEFAULT 10000.0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO public.ledger_state (id, balance)
VALUES (1, 10000.0)
ON CONFLICT (id) DO NOTHING;

-- 2. Pending Purchase Orders awaiting Human-in-the-Loop approval
CREATE TABLE IF NOT EXISTS public.pending_pos (
    thread_id TEXT PRIMARY KEY,
    item_name TEXT NOT NULL,
    draft_po_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. ERP Workflow Execution & Financial Audit History
CREATE TABLE IF NOT EXISTS public.erp_runs (
    id BIGSERIAL PRIMARY KEY,
    thread_id TEXT NOT NULL,
    item_name TEXT NOT NULL,
    status TEXT NOT NULL,
    po_approved BOOLEAN NOT NULL DEFAULT TRUE,
    total_cost DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    recommended_price DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    ledger_balance_after DOUBLE PRECISION NOT NULL,
    draft_po_json JSONB,
    messages_json JSONB DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_erp_runs_created_at ON public.erp_runs (created_at DESC);

-- Enable Row Level Security (backend connects via SUPABASE_SERVICE_ROLE_KEY)
ALTER TABLE public.ledger_state ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pending_pos ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.erp_runs ENABLE ROW LEVEL SECURITY;

-- Grant explicit privileges to service_role (required on newer Supabase projects)
GRANT USAGE ON SCHEMA public TO service_role;
GRANT ALL PRIVILEGES ON TABLE public.ledger_state TO service_role;
GRANT ALL PRIVILEGES ON TABLE public.pending_pos TO service_role;
GRANT ALL PRIVILEGES ON TABLE public.erp_runs TO service_role;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO service_role;
