import os
import sys
import unittest
from datetime import date

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from strategy.harness import (
    HarnessEngine,
    block_bootstrap_daily_returns,
    bootstrap_trades_compounded,
    detect_price_outliers,
    evaluate_bar_stop_and_target,
    verify_truncation_invariance,
)
from strategy.sector_map import build_sector_map, validate_sector_coverage
from strategy.strategy_base import DataView, PortfolioState, TargetPortfolio, ibkr_fixed_commission


class DummyMomentumStrategy:
    name = "dummy_mom"

    def generate_targets(self, as_of: pd.Timestamp, data_view: DataView, portfolio_state: PortfolioState) -> TargetPortfolio:
        weights = {}
        stops = {}
        reasons = {}
        for sym in data_view.symbols():
            hist = data_view.history(sym)
            if len(hist) >= 2 and float(hist["Close"].iloc[-1]) > float(hist["Close"].iloc[-2]):
                weights[sym] = 0.5
                stops[sym] = round(float(hist["Close"].iloc[-1]) * 0.90, 2)
                reasons[sym] = "up_day"
        return TargetPortfolio(as_of=as_of.date(), target_weights=weights, stop_prices=stops, reasons=reasons)


class TestPhase1Harness(unittest.TestCase):
    def _make_bars(self, prices: list[float], opens: list[float] | None = None, lows: list[float] | None = None, highs: list[float] | None = None):
        dates = pd.date_range("2024-01-02", periods=len(prices), freq="B")
        o = opens or prices
        l = lows or [p * 0.99 for p in prices]
        h = highs or [p * 1.01 for p in prices]
        return pd.DataFrame({"Open": o, "High": h, "Low": l, "Close": prices, "Volume": [1_000_000] * len(prices)}, index=dates)

    def test_gap_aware_stop_and_same_bar_ambiguity(self):
        # 1. Normal stop hit inside bar (open=100, low=94, stop=95)
        r1 = evaluate_bar_stop_and_target(100.0, 102.0, 94.0, stop_price=95.0, target_price=105.0, stop_slippage_pct=0.10)
        self.assertTrue(r1.triggered)
        self.assertFalse(r1.is_gap)
        self.assertEqual(r1.reason, "stop_loss")
        self.assertAlmostEqual(r1.fill_price, 95.0 * 0.999, places=3)

        # 2. Gap-down below stop (open=88, stop=95) -> fills at open * (1 - gap_slip)
        r2 = evaluate_bar_stop_and_target(88.0, 96.0, 87.0, stop_price=95.0, target_price=95.5, gap_stop_slippage_pct=0.25)
        self.assertTrue(r2.triggered)
        self.assertTrue(r2.is_gap)
        self.assertEqual(r2.reason, "stop_gap_down")
        self.assertAlmostEqual(r2.fill_price, 88.0 * 0.9975, places=3)

        # 3. Same-bar ambiguity: both stop (95) and target (105) inside bar -> stop wins
        r3 = evaluate_bar_stop_and_target(100.0, 106.0, 94.0, stop_price=95.0, target_price=105.0, stop_slippage_pct=0.0)
        self.assertEqual(r3.reason, "stop_loss")

    def test_sector_map_etf_sic_and_loud_failure(self):
        smap = build_sector_map(["SPY", "XLK", "UNKNOWN1", "UNKNOWN2"], sic_codes={"UNKNOWN1": 7372})
        self.assertEqual(smap["SPY"], "ETF:US_Equity")
        self.assertEqual(smap["XLK"], "ETF:Sector_Technology")
        self.assertEqual(smap["UNKNOWN1"], "Technology")
        self.assertEqual(smap["UNKNOWN2"], "Unknown")
        with self.assertRaises(ValueError):
            validate_sector_coverage(["SPY", "XLK", "UNKNOWN1", "UNKNOWN2"], smap, max_unknown_pct=2.0)

    def test_truncation_invariance_and_live_backtest_parity(self):
        bars = {"SPY": self._make_bars([100, 101, 102, 95, 96]), "QQQ": self._make_bars([200, 198, 205, 210, 209])}
        strat = DummyMomentumStrategy()
        as_of = bars["SPY"].index[2]
        ps = PortfolioState(as_of=as_of.date(), cash=5400.0, equity=5400.0)
        self.assertTrue(verify_truncation_invariance(strat, bars, as_of, ps))

        # Live path call vs harness call parity
        dv = DataView(bars, as_of=as_of)
        live_target = strat.generate_targets(as_of, dv, ps)
        eng = HarnessEngine(initial_capital=5400.0, slippage_pct=0.0)
        res = eng.run(strat, bars, bars["SPY"].index, rebalance_dates={bars["SPY"].index[3]})
        buys = res["trades_df"][res["trades_df"]["action"] == "BUY"]["ticker"].tolist()
        self.assertEqual(set(buys), set(live_target.target_weights.keys()))

    def test_fixed_capital_vs_compounding_and_whole_share_flag(self):
        # Single stock costing $3,000/share -> 50% of $5,400 = $2,700 -> unimplementable whole-share
        bars = {"EXPENSIVE": self._make_bars([3000.0, 3050.0, 3100.0, 3150.0])}
        strat = DummyMomentumStrategy()
        eng_fixed = HarnessEngine(initial_capital=5400.0, fixed_capital_mode=True)
        res = eng_fixed.run(strat, bars, bars["SPY"].index if "SPY" in bars else bars["EXPENSIVE"].index, rebalance_dates={bars["EXPENSIVE"].index[2]})
        self.assertEqual(res["unimplementable_rebalances"], 1)
        self.assertEqual(ibkr_fixed_commission(10, 100.0), 1.0)
        self.assertEqual(ibkr_fixed_commission(1000, 50.0), 5.0)

    def test_monte_carlo_unshuffled_reproduces_actual_equity_exactly(self):
        daily_rets = np.array([0.01, -0.02, 0.015, -0.005, 0.02, -0.03])
        expected_eq = round(float(5400.0 * np.prod(1.0 + daily_rets)), 2)
        df_daily = block_bootstrap_daily_returns(daily_rets, initial_capital=5400.0, shuffle=False)
        self.assertEqual(df_daily["final_equity"].iloc[0], expected_eq)

        trade_rets_pct = np.array([2.5, -1.2, 3.0, -4.0, 1.1])
        expected_tr_eq = round(float(5400.0 * np.prod(1.0 + trade_rets_pct / 100.0)), 2)
        df_tr = bootstrap_trades_compounded(trade_rets_pct, initial_capital=5400.0, shuffle=False)
        self.assertEqual(df_tr["final_equity"].iloc[0], expected_tr_eq)

    def test_price_outlier_detector(self):
        bars = self._make_bars([100.0, 101.0, 210.0, 212.0])
        hits = detect_price_outliers(bars, max_single_bar_jump_pct=50.0)
        self.assertEqual(len(hits), 1)
        self.assertGreater(hits[0]["jump_pct"], 100.0)


if __name__ == "__main__":
    unittest.main()
