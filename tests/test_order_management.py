from __future__ import annotations

import numpy as np
import pandas as pd
import torch

from market_behavior_lab.order_management import (
    OrderManagementEngine,
    OrderPlan,
    compute_trailing_sl,
)


def _make_df(n: int = 800, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dt = pd.date_range("2025-01-01", periods=n, freq="15min", tz="UTC")
    close = 1.1000 + np.cumsum(rng.normal(0.0, 0.0005, size=n))
    open_ = np.roll(close, 1)
    open_[0] = close[0]
    high = np.maximum(open_, close) + np.abs(rng.normal(0.0002, 0.0002, size=n))
    low = np.minimum(open_, close) - np.abs(rng.normal(0.0002, 0.0002, size=n))
    return pd.DataFrame(
        {
            "dt": dt,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "tick_volume": rng.integers(50, 500, size=n),
            "spread": rng.integers(10, 25, size=n),
        }
    )


def test_order_management_engine_fit_and_plan() -> None:
    df = _make_df(800, seed=11)
    other = _make_df(800, seed=22)
    eng = OrderManagementEngine(device=torch.device("cpu"))
    eng.fit(df, other, point=0.00001, symbol="EURUSD", horizon=8, epochs=2)
    plan = eng.predict_plan(df, other, symbol="EURUSD", point=0.00001, direction="UP")
    assert 1.0 <= plan.sl_atr_mult <= 2.5
    assert 2.0 <= plan.tp_atr_mult <= 4.5
    assert plan.tp_atr_mult >= 1.5 * plan.sl_atr_mult
    assert 0.8 <= plan.be_trigger_atr <= 1.5
    assert 0.9 <= plan.trail_atr_mult <= 2.0


def test_compute_trailing_sl_be_and_trail() -> None:
    plan = OrderPlan(
        sl_atr_mult=1.5,
        tp_atr_mult=3.0,
        be_trigger_atr=1.0,
        be_lock_atr=0.1,
        trail_atr_mult=1.0,
        pred_mae_atr=1.1,
        pred_mfe_atr=2.6,
    )
    # Before BE trigger -> no update
    assert compute_trailing_sl(True, 100.0, 98.5, 100.5, 100.6, 1.0, plan, 0.01) is None
    # At +1.2 ATR -> move SL to BE + 0.1 ATR (100.1) or trail (100.2)
    sl1 = compute_trailing_sl(True, 100.0, 98.5, 101.2, 101.3, 1.0, plan, 0.01)
    assert sl1 is not None and sl1 >= 100.1
    # Short at -1.5 ATR profit -> move SL down
    sl_s = compute_trailing_sl(False, 100.0, 101.5, 98.4, 98.5, 1.0, plan, 0.01)
    assert sl_s is not None and sl_s <= 99.9
