'use client';

import { useState, useEffect, useCallback } from 'react';
import { AuthFetchFn, TradingMode } from '@/lib/types';

export default function SettingsTab({
  onModeChange,
  authFetch,
}: {
  onModeChange?: (mode: TradingMode) => void;
  authFetch: AuthFetchFn;
}) {
  const [tradingMode, setTradingMode] = useState<TradingMode>('paper');
  const [traderEnabled, setTraderEnabled] = useState(true);
  const [liveTradingEnabled, setLiveTradingEnabled] = useState(false);
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadSettings = useCallback(async () => {
    try {
      const res = await authFetch('/api/settings');
      if (!res.ok) return;
      const data = await res.json();
      if (data.trading_mode === 'live' || data.trading_mode === 'paper') {
        setTradingMode(data.trading_mode);
      }
      if (data.trader_enabled !== undefined) {
        setTraderEnabled(data.trader_enabled === 'true');
      }
      if (data.live_trading_enabled !== undefined) {
        setLiveTradingEnabled(data.live_trading_enabled === 'true');
      }
    } catch {
      // ignore offline
    }
  }, [authFetch]);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  const handleSave = async () => {
    setSaving(true);
    setStatusMsg(null);
    try {
      const res = await authFetch('/api/settings', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          trading_mode: tradingMode,
          trader_enabled: traderEnabled ? 'true' : 'false',
          live_trading_enabled: liveTradingEnabled ? 'true' : 'false',
        }),
      });
      if (res.ok) {
        setStatusMsg('Settings saved.');
        if (onModeChange) onModeChange(tradingMode);
      } else {
        const err = await res.json();
        setStatusMsg(`Save failed: ${err.detail || 'Error'}`);
      }
    } catch {
      setStatusMsg('Network error saving settings.');
    } finally {
      setSaving(false);
    }
  };

  const handleKillSwitch = async () => {
    if (!window.confirm('KILL SWITCH: Cancel all open orders, flatten all positions, and halt automated trading?')) return;
    setSaving(true);
    setStatusMsg(null);
    try {
      const res = await authFetch('/api/kill-switch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reason: 'Settings kill switch flatten & halt' }),
      });
      const json = await res.json();
      if (res.ok) {
        setTraderEnabled(false);
        setStatusMsg(`Kill switch activated (${json.cancelled_orders ?? 0} orders cancelled, bot halted).`);
      } else {
        setStatusMsg(`Kill switch failed: ${json.detail || 'Error'}`);
      }
    } catch {
      setStatusMsg('Network error activating kill switch.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <div className="page-title-block">
        <h1 className="page-title-heading">Settings</h1>
        <p className="page-title-subtitle">Operational controls for S06_gem_plus_gold.</p>
      </div>

      {statusMsg && (
        <div className="theme-card" style={{ marginBottom: 16, fontSize: 13, color: '#10b981' }}>
          {statusMsg}
        </div>
      )}

      <div className="theme-card" style={{ marginBottom: 20 }}>
        <h3 className="table-title-bold" style={{ marginBottom: 12 }}>Dual Paper Testing Strategies ($50,000 USD Virtual Equity Each)</h3>
        <div style={{ fontSize: 13, lineHeight: 1.7, color: 'var(--text-secondary)' }}>
          <div><strong>Strategy 1 (`trader_skill_weekly`):</strong> Weekly NASDAQ pre-open scan (Mon 08:30 ET) + restored 5-minute exit monitor (09:00–15:55 ET).</div>
          <div><strong>Strategy 2 (`tauric_agents`):</strong> TauricResearch/TradingAgents (`TAURIC_API_KEY` backend-only) running Mon/Thu 09:45 ET with a 90% credit-budget circuit breaker.</div>
          <div><strong>Live Account:</strong> Independent live IBKR screen, unaffected by paper virtual balances.</div>
        </div>
      </div>

      <div className="theme-card" style={{ marginBottom: 20 }}>
        <h3 className="table-title-bold" style={{ marginBottom: 12 }}>Execution Mode &amp; Guardrails</h3>

        <div className="setting-toggle-row">
          <div>
            <div className="setting-row-title">Trading mode</div>
            <div className="setting-row-desc">Paper mode (DU* account) runs for 8 weeks / ≥2 rebalances before automatic live promotion.</div>
          </div>
          <select
            value={tradingMode}
            onChange={(e) => setTradingMode(e.target.value as TradingMode)}
            style={{ padding: '6px 10px', borderRadius: 8, border: '1px solid var(--border)', fontSize: 13 }}
          >
            <option value="paper">Paper (DU*)</option>
            <option value="live">Live (U*)</option>
          </select>
        </div>

        <div className="setting-toggle-row">
          <div>
            <div className="setting-row-title">Automated trading enabled</div>
            <div className="setting-row-desc">Master switch for scheduled 09:35 ET execution and daily reconciliation.</div>
          </div>
          <label className="toggle-switch">
            <input type="checkbox" checked={traderEnabled} onChange={(e) => setTraderEnabled(e.target.checked)} />
            <span className="toggle-slider" />
          </label>
        </div>

        <div className="setting-toggle-row">
          <div>
            <div className="setting-row-title">Live trading master switch</div>
            <div className="setting-row-desc">Required when trading_mode is live (automatically enabled upon passing all 6 promotion gates).</div>
          </div>
          <label className="toggle-switch">
            <input type="checkbox" checked={liveTradingEnabled} onChange={(e) => setLiveTradingEnabled(e.target.checked)} />
            <span className="toggle-slider" />
          </label>
        </div>

        <div style={{ display: 'flex', gap: 12, marginTop: 16 }}>
          <button onClick={handleSave} disabled={saving} className="btn-primary" style={{ padding: '8px 16px', fontSize: 13 }}>
            {saving ? 'Saving…' : 'Save Settings'}
          </button>
          <button
            onClick={handleKillSwitch}
            disabled={saving}
            style={{ padding: '8px 16px', fontSize: 13, fontWeight: 700, borderRadius: 8, border: 'none', cursor: 'pointer', background: '#dc2626', color: '#ffffff' }}
          >
            Kill Switch (Flatten &amp; Halt)
          </button>
        </div>
      </div>
    </div>
  );
}
