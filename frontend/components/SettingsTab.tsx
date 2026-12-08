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
        <h3 className="table-title-bold" style={{ marginBottom: 12 }}>Active Strategy (Locked — Amendment A3)</h3>
        <div style={{ fontSize: 13, lineHeight: 1.7, color: 'var(--text-secondary)' }}>
          <div><strong>Strategy:</strong> <code>S06_gem_plus_gold</code> (Global Dual Momentum + Gold)</div>
          <div><strong>Risk-On Universe (5 slots):</strong> SPY, QQQ, EFA, EEM, GLD (auto-switches to ASX / UCITS ≥ US$60k NLV on rebalance)</div>
          <div><strong>Safe-Haven Fallback:</strong> IEF (&gt; 200d SMA) else BIL</div>
          <div><strong>Rules:</strong> Monthly rebalance · Top 2 passing (12m &gt; cash hurdle &amp; close &gt; 200d SMA) at 50% each · 5% no-trade band · DrawdownBreaker L1 15% / L2 25% / L3 40%</div>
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
