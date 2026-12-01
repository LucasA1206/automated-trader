import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from strategy.candidates import (
    S1TrendDualMomentumStrategy,
    S2SectorFactorRotationStrategy,
    S3SlowStockMomentumStrategy,
    S4ControlLegacyLongHold,
)
from strategy.harness import verify_truncation_invariance
from strategy.strategy_base import PortfolioState


def _synth_bars(n: int = 320, drift: float = 0.0008, seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2020-01-02", periods=n, freq="B")
    rets = drift + rng.normal(0.0, 0.01, size=n)
    closes = 100.0 * np.cumprod(1.0 + rets)
    return pd.DataFrame(
        {
            "Open": closes * 0.998,
            "High": closes * 1.01,
            "Low": closes * 0.99,
            "Close": closes,
            "Volume": np.full(n, 2_000_000.0),
        },
        index=dates,
    )


class TestPhase2Candidates(unittest.TestCase):
    def setUp(self):
        self.bars = {
            "SPY": _synth_bars(320, drift=0.0010, seed=1),
            "EFA": _synth_bars(320, drift=0.0006, seed=2),
            "IEF": _synth_bars(320, drift=0.0002, seed=3),
            "GLD": _synth_bars(320, drift=0.0005, seed=4),
            "DBC": _synth_bars(320, drift=-0.0002, seed=5),
            "VNQ": _synth_bars(320, drift=0.0004, seed=6),
            "BIL": _synth_bars(320, drift=0.0001, seed=7),
            "XLK": _synth_bars(320, drift=0.0012, seed=8),
            "XLF": _synth_bars(320, drift=0.0008, seed=9),
            "XLE": _synth_bars(320, drift=-0.0004, seed=10),
            "AAPL": _synth_bars(320, drift=0.0015, seed=11),
            "MSFT": _synth_bars(320, drift=0.0011, seed=12),
        }
        self.as_of = self.bars["SPY"].index[280]
        self.ps = PortfolioState(as_of=self.as_of.date(), cash=5400.0, equity=5400.0)

    def test_s1_s2_s3_s4_truncation_invariance(self):
        for strat in (
            S1TrendDualMomentumStrategy(),
            S2SectorFactorRotationStrategy(top_n=2),
            S3SlowStockMomentumStrategy(top_n=2),
            S4ControlLegacyLongHold(use_atr_stop=True),
        ):
            self.assertTrue(
                verify_truncation_invariance(strat, self.bars, self.as_of, self.ps),
                f"Truncation invariance failed for {strat.name}",
            )

    def test_s2_respects_inception_date(self):
        # XLC only starts after as_of -> must not appear in targets
        future_bars = dict(self.bars)
        xlc = _synth_bars(320, drift=0.002, seed=99)
        future_bars["XLC"] = xlc.iloc[290:]  # starts AFTER self.as_of
        strat = S2SectorFactorRotationStrategy(top_n=2)
        from strategy.strategy_base import DataView
        tgt = strat.generate_targets(self.as_of, DataView(future_bars, self.as_of), self.ps)
        self.assertNotIn("XLC", tgt.target_weights)


if __name__ == "__main__":
    unittest.main()
