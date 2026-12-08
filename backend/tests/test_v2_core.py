"""Unit tests for the V2 core: breaker, tiers, universe switch, data validation, FRED, provider chain, strategy."""
import os
import sys
from datetime import date

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from strategy import universe_map as um
from strategy.breaker import DrawdownBreaker
from strategy.data_providers import MarketDataProvider, ProviderChain
from strategy.data_validation import validate_for_rebalance
from strategy.fred_provider import FredProvider, get_cash_hurdle
from strategy.strategy_base import DataView, PortfolioState
from strategy.tiered_strategy import TieredTrendStrategy
from strategy.tiers import select_tier


# ---------------- breaker ----------------
def test_breaker_escalates_monotonically_and_flattens():
    b = DrawdownBreaker()
    assert b.update("d1", 100, True).level == 0
    assert b.update("d2", 84, True).level == 1       # 16% dd
    assert b.update("d3", 74, True).level == 2       # 26% dd
    m = b.update("d4", 59, True)                     # 41% from hard peak
    assert m.level == 3 and m.flatten and m.halted
    assert b.update("d5", 200, True).level == 3      # never auto-resumes


def test_breaker_deescalates_after_cooloff_and_trend_only():
    b = DrawdownBreaker(cooloff_days=3)
    b.update(0, 100, True)
    assert b.update(1, 84, True).level == 1
    for i in range(2, 5):
        assert b.update(i, 84, False).level == 1     # trend not confirmed: stays
    assert b.update(5, 84, True).level == 0          # cool-off done + trend ok
    assert b.rebased_peak == 84
    assert b.events[-1]["kind"] == "deescalate"


def test_breaker_state_roundtrip_and_bad_input():
    b = DrawdownBreaker()
    b.update(0, 100, True); b.update(1, 80, True)
    b2 = DrawdownBreaker(state=b.to_dict())
    assert b2.level == 1 and b2.hard_peak == 100
    assert b2.update(2, float("nan"), True).level == 1
    assert b2.update(3, -5, True).level == 1


# ---------------- tiers ----------------
def test_tier_selection():
    assert select_tier(5_000).tier == 1 and not select_tier(5_000).sleeve_c_enabled
    t = select_tier(60_000)
    assert t.tier == 2 and t.sleeve_c_enabled and not t.sleeve_d_enabled
    assert select_tier(120_000).sleeve_d_enabled
    with pytest.raises(ValueError):
        select_tier(0)


# ---------------- universe switch ----------------
ok_all = lambda inst: True


def test_universe_stays_us_below_threshold():
    d = um.choose_domain(59_000, um.US, True, verify_tradability=ok_all)
    assert d.domain == um.US and not d.changed


def test_universe_switch_only_on_rebalance_day():
    assert not um.choose_domain(65_000, um.US, False, verify_tradability=ok_all).changed
    d = um.choose_domain(65_000, um.US, True, verify_tradability=ok_all)
    assert d.changed and d.domain == um.ASX


def test_universe_switch_blocked_when_untradable_or_unverified():
    d = um.choose_domain(65_000, um.US, True, verify_tradability=lambda i: i.symbol != "NDQ")
    assert d.domain == um.US and d.alert
    d2 = um.choose_domain(65_000, um.US, True)
    assert d2.domain == um.US and d2.alert


def test_universe_hysteresis():
    assert um.choose_domain(57_000, um.ASX, True, verify_tradability=ok_all).domain == um.ASX
    assert um.choose_domain(53_000, um.ASX, True, verify_tradability=ok_all).domain == um.US


# ---------------- data validation ----------------
def _bars(last="2026-01-05", closes=(100.0, 101.0)):
    idx = pd.to_datetime([pd.Timestamp(last) - pd.Timedelta(days=len(closes) - 1 - i) for i in range(len(closes))])
    return pd.DataFrame({"Close": list(closes)}, index=idx)


def test_validation_passes_clean_data():
    r = validate_for_rebalance({"SPY": _bars()}, ["SPY"], date(2026, 1, 5), {"SPY": 101.2})
    assert r.ok


@pytest.mark.parametrize("bars,exp,cross,frag", [
    ({}, date(2026, 1, 5), None, "no bars"),
    ({"SPY": _bars(last="2026-01-02")}, date(2026, 1, 5), None, "expected"),
    ({"SPY": _bars(closes=(100.0, 0.0))}, date(2026, 1, 5), None, "zero"),
    ({"SPY": _bars(closes=(100.0, 150.0))}, date(2026, 1, 5), None, "uncorroborated"),
    ({"SPY": _bars()}, date(2026, 1, 5), {"SPY": 90.0}, "cross-source"),
])
def test_validation_fails_closed(bars, exp, cross, frag):
    r = validate_for_rebalance(bars, ["SPY"], exp, cross)
    assert not r.ok and any(frag in f for f in r.failures)


def test_validation_corroborated_move_allowed():
    r = validate_for_rebalance({"SPY": _bars(closes=(100.0, 150.0))}, ["SPY"], date(2026, 1, 5), corroborated_moves={"SPY"})
    assert r.ok


# ---------------- FRED ----------------
def test_fred_no_key_never_calls_network(monkeypatch):
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    called = []
    f = FredProvider(http_get=lambda *a, **k: called.append(1))
    assert f.latest_tbill_rate() is None and not called


def test_fred_parses_and_caches(monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "k")
    calls = []

    def get(url, params):
        calls.append(params)
        return {"observations": [{"date": "2026-01-01", "value": "."}, {"date": "2026-01-02", "value": "4.5"}]}
    f = FredProvider(http_get=get)
    assert f.latest_tbill_rate() == pytest.approx(0.045)
    f.latest_tbill_rate()
    assert len(calls) == 1


def test_fred_down_falls_back_to_etf_and_does_not_leak_key(monkeypatch, caplog):
    monkeypatch.setenv("FRED_API_KEY", "SECRETKEY")

    def boom(url, params):
        raise RuntimeError(f"failed {params['api_key']}")
    closes = np.linspace(100, 104, 300)
    bil = pd.DataFrame({"Close": closes})
    rate, src = get_cash_hurdle({"BIL": bil}, FredProvider(http_get=boom))
    assert src == "etf:BIL/SGOV" and rate == pytest.approx(closes[-1] / closes[-253] - 1)
    assert "SECRETKEY" not in caplog.text


def test_cash_hurdle_none_available(monkeypatch):
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    assert get_cash_hurdle({}) == (0.0, "none")


# ---------------- provider chain ----------------
class _P(MarketDataProvider):
    def __init__(self, name, df, configured=True):
        self.name, self._df, self._c, self.calls = name, df, configured, 0

    def is_configured(self):
        return self._c

    def fetch_daily_bars(self, ticker, lookback_days=365):
        self.calls += 1
        return None if self._df is None else {"df": self._df, "provider": self.name, "adjusted": True}


def test_provider_chain_order_and_fallback():
    df = _bars()
    ps = {"ibkr": _P("ibkr", None), "yfinance": _P("yfinance", df), "alpaca": _P("alpaca", df), "tiingo": _P("tiingo", df)}
    chain = ProviderChain(ps)
    assert chain.chains["daily_bars"] == ["ibkr", "yfinance", "alpaca", "tiingo"]
    assert "eodhd" not in chain.chains["daily_bars"]
    rec = chain.get_daily_bars("SPY")
    assert rec["provider"] == "yfinance" and ps["ibkr"].calls == 1 and ps["alpaca"].calls == 0


def test_provider_chain_skips_unconfigured_and_returns_none_when_all_fail():
    ps = {"ibkr": _P("ibkr", _bars(), configured=False), "yfinance": _P("yfinance", None),
          "alpaca": _P("alpaca", None), "tiingo": _P("tiingo", None, configured=False)}
    chain = ProviderChain(ps)
    assert chain.get_daily_bars("QQQ") is None and ps["ibkr"].calls == 0


# ---------------- strategy smoke ----------------
def _series(n=400, drift=0.0005, seed=0, start=100.0, end="2025-07-01"):
    rng = np.random.default_rng(seed)
    r = rng.normal(drift, 0.004, n)
    c = start * np.cumprod(1 + r)
    idx = pd.bdate_range(end=end, periods=n)
    return pd.DataFrame({"Open": c, "High": c * 1.005, "Low": c * 0.995, "Close": c, "Volume": 1e6}, index=idx)


def _view(drifts, as_of=None):
    syms = {s.symbol: d for s, d in [(um.UNIVERSE_MAP[k][um.US], v) for k, v in drifts.items()]}
    bars = {s: _series(drift=d, seed=i) for i, (s, d) in enumerate(syms.items())}
    as_of = as_of or max(df.index[-1] for df in bars.values())
    return DataView(bars, as_of)


ALL_UP = {k: 0.0008 for k in ["EQ_US_LARGE", "EQ_NASDAQ", "EQ_TECH", "EQ_INTL", "EQ_EM", "GOLD", "BOND_INT"]} | {"TBILL": 0.0001}


def _ps(equity=5000.0, positions=None):
    return PortfolioState(as_of=date(2025, 7, 1), cash=equity, equity=equity, positions=positions or {})


def test_strategy_rebalance_day_allocates_sleeves_and_sums_to_one():
    dv = _view(ALL_UP)
    idx = dv.history("SPY").index
    assert idx[-1].month != idx[-2].month
    t = TieredTrendStrategy().generate_targets(dv.as_of, dv, _ps())
    w = t.target_weights
    assert sum(w.values()) == pytest.approx(1.0)
    growth = sum(v for s, v in w.items() if s in {"SPY", "QQQ", "XLK", "EFA", "EEM"})
    assert growth <= 0.75 + 1e-9
    assert sum(1 for s in w if s in {"SPY", "QQQ", "XLK", "EFA", "EEM"}) <= 3
    assert "QLD" not in w                      # leverage ships disabled
    assert all(v >= 0 for v in w.values())
    assert w.get("GLD", 0) <= 0.125 + 1e-9 and w.get("IEF", 0) <= 0.125 + 1e-9
    assert all(s in t.reasons for s in w)      # every weight traceable to a rule
    assert all(t.stop_prices[s] > 0 for s in t.stop_prices) and "BIL" not in t.stop_prices


def test_strategy_downtrend_goes_to_tbill():
    down = {k: -0.001 for k in ALL_UP} | {"TBILL": 0.0001}
    dv = _view(down)
    w = TieredTrendStrategy().generate_targets(dv.as_of, dv, _ps()).target_weights
    assert w == {"BIL": pytest.approx(1.0)}


def test_strategy_l2_breaker_means_no_growth_and_l3_flattens():
    dv = _view(ALL_UP)
    s = TieredTrendStrategy()
    s.breaker.update("x", 10_000, True)
    t = s.generate_targets(dv.as_of, dv, _ps(equity=7_000))   # 30% dd -> L2
    assert s.breaker.level == 2
    assert not any(k in t.target_weights for k in ["SPY", "QQQ", "XLK", "EFA", "EEM"])
    t3 = s.generate_targets(dv.as_of, dv, _ps(equity=5_000))  # 50% dd -> L3
    assert t3.target_weights == {} and s.breaker.level == 3


def test_strategy_mid_month_exit_by_rule_when_trend_breaks_and_no_new_buys():
    dv = _view(ALL_UP)
    # shift as_of one bar earlier => same month as previous bar => non-rebalance day
    as_of = dv.history("SPY").index[-2]
    dv2 = DataView({s: dv.history(s) for s in dv.symbols()}, as_of)
    spy_px = float(dv2.history("SPY")["Close"].iloc[-1])
    t = TieredTrendStrategy().generate_targets(as_of, dv2, _ps(5000, {"SPY": 10}))
    assert t.target_weights.get("SPY", 0) == pytest.approx(10 * spy_px / 5000)  # held, not resized
    assert "QQQ" not in t.target_weights                                         # no new buys mid-month
