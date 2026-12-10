-- Migration 002: Dual-Strategy Paper Testing Sub-Accounts ($50,000 USD virtual equity each)
-- Safe, additive migration (never drops existing trade history).
-- Compatible with PostgreSQL (Railway) and SQLite (local).

ALTER TABLE trades ADD COLUMN strategy_id VARCHAR(40) DEFAULT 'trader_skill_weekly';
ALTER TABLE trades ADD COLUMN take_profit_price FLOAT;
ALTER TABLE trades ADD COLUMN take_profit_2_price FLOAT;

ALTER TABLE pending_exit_intents ADD COLUMN strategy_id VARCHAR(40);
ALTER TABLE pending_exit_intents ADD COLUMN scheduled_for_next_open BOOLEAN DEFAULT FALSE;

ALTER TABLE trade_journal_entries ADD COLUMN strategy_id VARCHAR(40);

CREATE TABLE IF NOT EXISTS strategy_account_snapshots (
    id SERIAL PRIMARY KEY,
    date DATE NOT NULL,
    mode VARCHAR(20) NOT NULL DEFAULT 'paper',
    strategy_id VARCHAR(40) NOT NULL,
    net_liq_usd FLOAT NOT NULL,
    cash_usd FLOAT NOT NULL,
    open_pnl_usd FLOAT NOT NULL DEFAULT 0.0,
    realised_pnl_usd FLOAT NOT NULL DEFAULT 0.0,
    total_fees_usd FLOAT NOT NULL DEFAULT 0.0,
    open_positions_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_strat_snap_date_mode_strat UNIQUE (date, mode, strategy_id)
);

CREATE TABLE IF NOT EXISTS tauric_credit_ledger (
    id SERIAL PRIMARY KEY,
    run_date DATE NOT NULL,
    symbol VARCHAR(20),
    endpoint VARCHAR(120) NOT NULL,
    data_credits FLOAT NOT NULL DEFAULT 0.0,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    ai_credits FLOAT NOT NULL DEFAULT 0.0,
    status VARCHAR(20) NOT NULL DEFAULT 'ok',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
