'use client';

import { useState, useEffect, useCallback } from 'react';
import { AuthFetchFn } from '@/lib/types';

type PaperStrategyId = 'trader_skill_weekly' | 'tauric_agents';

interface VirtualPosition {
  trade_id: number;
  ticker: string;
  shares: number;
  avg_cost: number;
  current_price: number;
  market_value: number;
  pnl: number;
  pnl_pct: number;
  stop_price: number | null;
  take_profit_price: number | null;
  take_profit_2_price: number | null;
  trade_status: string;
  ai_reason: string | null;
}

interface PaperTradeRow {
  id: number;
  ticker: string;
  shares: number;
  buy_price: number | null;
  sell_price: number | null;
  buy_time: string | null;
  sell_time: string | null;
  status: string;
  pnl: number | null;
  fees: number | null;
  ai_reason: string | null;
}

interface TauricCredits {
  data_credits_used: number;
  data_credits_cap: number;
  data_credits_pct: number;
  ai_credits_used: number;
  ai_credits_cap: number;
  ai_credits_pct: number;
  breaker_tripped: boolean;
}

interface VirtualStrategyData {
  strategy_id: PaperStrategyId;
  display_name: string;
  schedule: string;
  starting_equity_usd: number;
  net_liq_usd: number;
  cash_usd: number;
  invested_usd: number;
  open_pnl_usd: number;
  realised_pnl_usd: number;
  total_pnl_usd: number;
  total_pnl_pct: number;
  total_fees_usd: number;
  open_positions_count: number;
  closed_trades_count: number;
  wins: number;
  losses: number;
  win_rate_pct: number | null;
  positions: VirtualPosition[];
  trades: PaperTradeRow[];
  equity_curve: Array<{ date: string; net_liq_usd: number; cash_usd: number }>;
  run_log: Array<Record<string, unknown>>;
  credits?: TauricCredits;
}

interface PaperStrategiesResponse {
  starting_equity_usd: number;
  trader_enabled: boolean;
  kill_switch_halted: boolean;
  usd_aud_rate: number | null;
  strategies: Record<PaperStrategyId, VirtualStrategyData>;
}

const fmtUsd = (n: number) =>
  `$${n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

const fmtSignedUsd = (n: number) => `${n >= 0 ? '+' : '-'}${fmtUsd(Math.abs(n))}`;

export default function PaperPortfolioTab({ authFetch }: { authFetch: AuthFetchFn }) {
  const [activeStrat, setActiveStrat] = useState<PaperStrategyId>('trader_skill_weekly');
  const [payload, setPayload] = useState<PaperStrategiesResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const fetchPaper = useCallback(async () => {
    try {
      const res = await authFetch('/api/paper/strategies');
      if (res.ok) {
        setPayload(await res.json());
      }
    } catch {
      // ignore offline
    } finally {
      setLoading(false);
    }
  }, [authFetch]);

  useEffect(() => {
    fetchPaper();
    const id = setInterval(fetchPaper, 30_000);
    return () => clearInterval(id);
  }, [fetchPaper]);

  const handleRunStrategy = async (sid: PaperStrategyId) => {
    setBusy(true);
    setMsg(null);
    try {
      const res = await authFetch(`/api/paper/strategy/${sid}/run`, { method: 'POST' });
      const json = await res.json();
      setMsg(res.ok ? `Triggered ${sid} run in background.` : `Error: ${json.detail || 'failed'}`);
    } catch {
      setMsg('Network error triggering strategy run.');
    } finally {
      setBusy(false);
    }
  };

  const handleLiquidateLegacyS06 = async () => {
    if (!window.confirm('Sell all legacy S06 positions in the paper IBKR account?')) return;
    setBusy(true);
    setMsg(null);
    try {
      const res = await authFetch('/api/paper/liquidate-legacy-s06', { method: 'POST' });
      const json = await res.json();
      setMsg(
        res.ok
          ? json.status === 'ok'
            ? `Legacy S06 liquidation complete (${json.closed?.length ?? 0} positions closed).`
            : json.message || 'IBKR paper gateway unavailable'
          : `Error: ${json.detail || 'failed'}`,
      );
      await fetchPaper();
    } catch {
      setMsg('Network error during legacy liquidation.');
    } finally {
      setBusy(false);
    }
  };

  const handleResetStrategy = async (sid: PaperStrategyId) => {
    if (!window.confirm(`Reset ${sid} virtual portfolio back to $50,000.00 USD (archives its prior paper trades)?`)) return;
    setBusy(true);
    setMsg(null);
    try {
      const res = await authFetch(`/api/paper/strategy/${sid}/reset`, { method: 'POST' });
      const json = await res.json();
      setMsg(res.ok ? `Reset ${sid} to $50,000.00 USD (archived ${json.archived_trades ?? 0} trade(s)).` : `Reset failed: ${json.detail || 'error'}`);
      await fetchPaper();
    } catch {
      setMsg('Network error resetting strategy.');
    } finally {
      setBusy(false);
    }
  };

  const handleKillSwitch = async () => {
    if (!window.confirm('KILL SWITCH: Cancel all open orders, flatten all positions, and halt automated trading?')) return;
    setBusy(true);
    setMsg(null);
    try {
      const res = await authFetch('/api/kill-switch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reason: 'Paper dashboard kill switch' }),
      });
      const json = await res.json();
      setMsg(res.ok ? `Kill switch activated (${json.cancelled_orders ?? 0} orders cancelled).` : `Error: ${json.detail || 'failed'}`);
      await fetchPaper();
    } catch {
      setMsg('Network error activating kill switch.');
    } finally {
      setBusy(false);
    }
  };

  const handleResetKillSwitch = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const res = await authFetch('/api/kill-switch/reset', { method: 'POST' });
      setMsg(res.ok ? 'Halt cleared — automated paper trading resumed.' : 'Failed to clear halt.');
      await fetchPaper();
    } catch {
      setMsg('Network error clearing halt.');
    } finally {
      setBusy(false);
    }
  };

  const strat = payload?.strategies?.[activeStrat];

  return (
    <div>
      {/* Header & Strategy Sub-Tabs */}
      <div className="theme-card" style={{ marginBottom: 20 }}>
        <div className="table-header-flex" style={{ marginBottom: 14 }}>
          <div>
            <h2 className="table-title-bold" style={{ fontSize: 18 }}>
              Paper Testing Account — Dual Virtual Portfolios ($50,000 USD Each)
            </h2>
            <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 4 }}>
              DB-tracked virtual Net Liq starting at $50,000 USD per strategy · No global IBKR position cap · Shared-ticker isolated exits
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button
              onClick={handleLiquidateLegacyS06}
              disabled={busy}
              className="btn-secondary"
              style={{ padding: '6px 12px', fontSize: 12 }}
            >
              Liquidate Legacy S06
            </button>
            {payload?.kill_switch_halted ? (
              <button onClick={handleResetKillSwitch} disabled={busy} className="btn-primary" style={{ padding: '6px 12px', fontSize: 12 }}>
                Clear Halt &amp; Resume
              </button>
            ) : (
              <button
                onClick={handleKillSwitch}
                disabled={busy}
                style={{ padding: '6px 12px', fontSize: 12, fontWeight: 700, borderRadius: 8, border: 'none', cursor: 'pointer', background: '#dc2626', color: '#fff' }}
              >
                Kill Switch
              </button>
            )}
          </div>
        </div>

        {/* Two Strategy Tabs */}
        <div style={{ display: 'flex', gap: 10, borderTop: '1px solid var(--border-color)', paddingTop: 12, flexWrap: 'wrap' }}>
          {(['trader_skill_weekly', 'tauric_agents'] as PaperStrategyId[]).map((sid) => {
            const s = payload?.strategies?.[sid];
            const isSel = activeStrat === sid;
            return (
              <button
                key={sid}
                onClick={() => setActiveStrat(sid)}
                style={{
                  padding: '10px 16px',
                  borderRadius: 10,
                  cursor: 'pointer',
                  textAlign: 'left',
                  border: isSel ? '2px solid #10b981' : '1px solid var(--border-color)',
                  background: isSel ? 'rgba(16, 185, 129, 0.10)' : 'var(--bg-secondary)',
                  color: 'var(--text-primary)',
                  minWidth: 240,
                }}
              >
                <div style={{ fontWeight: 700, fontSize: 13 }}>
                  {sid === 'trader_skill_weekly' ? 'Strategy 1: Trader-Skill Weekly' : 'Strategy 2: Tauric TradingAgents'}
                </div>
                <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 3 }}>
                  Net Liq: <strong>{s ? fmtUsd(s.net_liq_usd) : '$50,000.00'}</strong>
                  {s && (
                    <span style={{ marginLeft: 8, color: s.total_pnl_usd >= 0 ? '#10b981' : '#ef4444', fontWeight: 600 }}>
                      ({fmtSignedUsd(s.total_pnl_usd)} / {s.total_pnl_pct >= 0 ? '+' : ''}{s.total_pnl_pct.toFixed(2)}%)
                    </span>
                  )}
                </div>
              </button>
            );
          })}
        </div>

        {msg && <div style={{ marginTop: 10, fontSize: 13, color: '#10b981' }}>{msg}</div>}
      </div>

      {/* Selected Strategy Details */}
      {loading || !strat ? (
        <div className="theme-card">Loading paper strategy portfolio…</div>
      ) : (
        <>
          {/* Virtual $50k KPI Strip */}
          <div className="theme-card" style={{ marginBottom: 20 }}>
            <div className="table-header-flex" style={{ marginBottom: 12 }}>
              <div>
                <h3 className="table-title-bold">{strat.display_name}</h3>
                <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 2 }}>{strat.schedule}</div>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button
                  onClick={() => handleResetStrategy(strat.strategy_id)}
                  disabled={busy}
                  className="btn-secondary"
                  style={{ padding: '6px 12px', fontSize: 12 }}
                >
                  Reset to $50k
                </button>
                <button
                  onClick={() => handleRunStrategy(strat.strategy_id)}
                  disabled={busy}
                  className="btn-primary"
                  style={{ padding: '6px 14px', fontSize: 12 }}
                >
                  {busy ? 'Working…' : 'Run Strategy Now'}
                </button>
              </div>
            </div>

            <div className="hero-pnl-metrics-row">
              <div className="hero-metric-item">
                <div className="label">Virtual Net Liq (USD)</div>
                <div className="value">{fmtUsd(strat.net_liq_usd)}</div>
              </div>
              <div className="hero-metric-item">
                <div className="label">Virtual Cash (USD)</div>
                <div className="value">{fmtUsd(strat.cash_usd)}</div>
              </div>
              <div className="hero-metric-item">
                <div className="label">Open P&amp;L</div>
                <div className="value" style={{ color: strat.open_pnl_usd >= 0 ? '#10b981' : '#ef4444' }}>
                  {fmtSignedUsd(strat.open_pnl_usd)}
                </div>
              </div>
              <div className="hero-metric-item">
                <div className="label">Realised P&amp;L</div>
                <div className="value" style={{ color: strat.realised_pnl_usd >= 0 ? '#10b981' : '#ef4444' }}>
                  {fmtSignedUsd(strat.realised_pnl_usd)}
                </div>
              </div>
              <div className="hero-metric-item">
                <div className="label">Fees Paid</div>
                <div className="value">{fmtUsd(strat.total_fees_usd)}</div>
              </div>
              <div className="hero-metric-item">
                <div className="label">Win Rate ({strat.closed_trades_count} closed)</div>
                <div className="value">{strat.win_rate_pct !== null ? `${strat.win_rate_pct}%` : '—'}</div>
              </div>
            </div>

            {/* Strategy 2 Tauric Credit Budget Bar */}
            {strat.credits && (
              <div style={{ marginTop: 14, paddingTop: 12, borderTop: '1px solid var(--border-color)', fontSize: 12 }}>
                <div style={{ fontWeight: 700, marginBottom: 6 }}>
                  Tauric API Credit Budget {strat.credits.breaker_tripped ? '· CIRCUIT BREAKER TRIPPED (≥90%)' : '· Healthy (<90%)'}
                </div>
                <div style={{ display: 'flex', gap: 24, flexWrap: 'wrap' }}>
                  <span>
                    <strong>Data Credits:</strong> {strat.credits.data_credits_used.toFixed(1)} / {strat.credits.data_credits_cap} ({strat.credits.data_credits_pct}%)
                  </span>
                  <span>
                    <strong>AI Credits:</strong> {strat.credits.ai_credits_used.toFixed(1)} / {strat.credits.ai_credits_cap} ({strat.credits.ai_credits_pct}%)
                  </span>
                </div>
              </div>
            )}
          </div>

          {/* Open Positions for This Strategy */}
          <div className="theme-card" style={{ marginBottom: 20 }}>
            <h3 className="table-title-bold" style={{ marginBottom: 12 }}>
              Open Positions ({strat.positions.length})
            </h3>
            {strat.positions.length === 0 ? (
              <div style={{ fontSize: 13, color: 'var(--text-secondary)' }}>No open positions for {strat.display_name}.</div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table className="data-table" style={{ width: '100%', fontSize: 12 }}>
                  <thead>
                    <tr>
                      <th>Ticker</th>
                      <th>Shares</th>
                      <th>Avg Cost</th>
                      <th>Last</th>
                      <th>Mkt Value</th>
                      <th>Open P&amp;L</th>
                      <th>Stop</th>
                      <th>TP1 / TP2</th>
                      <th>Thesis / Reasoning</th>
                    </tr>
                  </thead>
                  <tbody>
                    {strat.positions.map((p) => (
                      <tr key={p.trade_id}>
                        <td><strong>{p.ticker}</strong></td>
                        <td>{p.shares}</td>
                        <td>{fmtUsd(p.avg_cost)}</td>
                        <td>{fmtUsd(p.current_price)}</td>
                        <td>{fmtUsd(p.market_value)}</td>
                        <td style={{ color: p.pnl >= 0 ? '#10b981' : '#ef4444', fontWeight: 600 }}>
                          {fmtSignedUsd(p.pnl)} ({p.pnl_pct >= 0 ? '+' : ''}{p.pnl_pct.toFixed(2)}%)
                        </td>
                        <td>{p.stop_price ? fmtUsd(p.stop_price) : '—'}</td>
                        <td>
                          {p.take_profit_price ? fmtUsd(p.take_profit_price) : '—'}
                          {p.take_profit_2_price ? ` / ${fmtUsd(p.take_profit_2_price)}` : ''}
                        </td>
                        <td style={{ maxWidth: 260, whiteSpace: 'normal' }}>{p.ai_reason || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Recent Trades for This Strategy */}
          <div className="theme-card">
            <h3 className="table-title-bold" style={{ marginBottom: 12 }}>
              Recent Trades ({strat.trades.length})
            </h3>
            {strat.trades.length === 0 ? (
              <div style={{ fontSize: 13, color: 'var(--text-secondary)' }}>No trades recorded yet for {strat.display_name}.</div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table className="data-table" style={{ width: '100%', fontSize: 12 }}>
                  <thead>
                    <tr>
                      <th>Ticker</th>
                      <th>Status</th>
                      <th>Shares</th>
                      <th>Buy</th>
                      <th>Sell</th>
                      <th>Realised P&amp;L</th>
                      <th>Fees</th>
                    </tr>
                  </thead>
                  <tbody>
                    {strat.trades.slice(0, 20).map((t) => (
                      <tr key={t.id}>
                        <td><strong>{t.ticker}</strong></td>
                        <td>{t.status}</td>
                        <td>{t.shares}</td>
                        <td>{t.buy_price ? fmtUsd(t.buy_price) : '—'}</td>
                        <td>{t.sell_price ? fmtUsd(t.sell_price) : '—'}</td>
                        <td style={{ color: (t.pnl ?? 0) >= 0 ? '#10b981' : '#ef4444' }}>
                          {t.pnl !== null ? fmtSignedUsd(t.pnl) : '—'}
                        </td>
                        <td>{t.fees !== null ? fmtUsd(t.fees) : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
