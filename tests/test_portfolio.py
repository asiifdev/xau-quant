"""Unit tests for market_behavior_lab.portfolio (causality, costs, swap, determinism)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from market_behavior_lab.portfolio import (
    AssetCostSpec,
    CrossSectionalConfig,
    NewsBlackoutGate,
    combine_strategy_returns,
    compute_cross_sectional_weights,
    compute_performance_metrics,
    simulate_portfolio,
    stationary_block_bootstrap,
)


def _synthetic_prices(n_days: int = 120, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2024-01-01", periods=n_days, freq="B", tz="UTC")
    rets = rng.normal(0.0005, 0.01, size=(n_days, 4))
    prices = 100.0 * np.exp(np.cumsum(rets, axis=0))
    return pd.DataFrame(prices, index=idx, columns=["XAUUSD", "USA100", "BTCUSD", "USDJPY"])


def test_cross_sectional_zero_lookahead() -> None:
    prices = _synthetic_prices(100, seed=11)
    cfg = CrossSectionalConfig(top_k=2, mom_lookback=10, vol_lookback=10, vol_target=0.10)
    w_full = compute_cross_sectional_weights(prices, cfg)

    # Perturb prices strictly after t0 = 50
    t0 = 50
    prices_perturbed = prices.copy()
    prices_perturbed.iloc[t0:] = prices_perturbed.iloc[t0:] * 1.5
    w_pert = compute_cross_sectional_weights(prices_perturbed, cfg)

    # Weights up to t0 - 1 must be bit-for-bit identical
    pd.testing.assert_frame_equal(w_full.iloc[:t0], w_pert.iloc[:t0])

    # Simulation at bar t0 must also be identical when prices at t0+1..end change
    sim_full = simulate_portfolio(prices, w_full)
    prices_pert2 = prices.copy()
    prices_pert2.iloc[t0 + 1 :] = prices_pert2.iloc[t0 + 1 :] * 0.5
    w_pert2 = compute_cross_sectional_weights(prices_pert2, cfg)
    sim_pert2 = simulate_portfolio(prices_pert2, w_pert2)
    pd.testing.assert_frame_equal(sim_full.iloc[: t0 + 1], sim_pert2.iloc[: t0 + 1])


def test_cost_and_swap_accounting() -> None:
    idx = pd.date_range("2025-01-01", periods=4, freq="D", tz="UTC")
    # Flat prices => 0 gross return, isolates tx_cost and swap_pnl
    prices = pd.DataFrame({"A": [100.0, 100.0, 100.0, 100.0]}, index=idx)
    target_w = pd.DataFrame({"A": [1.0, 1.0, 0.0, 0.0]}, index=idx)
    specs = {
        "A": AssetCostSpec(
            spread_bps=20.0,  # 20 bps full spread -> 10 bps one-way * 1.15 = 11.5 bps
            slippage_frac=0.15,
            swap_long_annual=-0.252,  # -0.001 per day at 252 days/yr
            swap_short_annual=0.0,
        )
    }

    sim_1x = simulate_portfolio(prices, target_w, cost_specs=specs, cost_multiplier=1.0)
    sim_2x = simulate_portfolio(prices, target_w, cost_specs=specs, cost_multiplier=2.0)

    # Bar 0: held_w=0. Bar 1: held_w=1 (turnover=1). Bar 2: held_w=1 (turnover=0).
    # Bar 3: held_w=0 (turnover=1).
    expected_one_way = 0.5 * (20.0 * 1e-4) * 1.15
    assert sim_1x["tx_cost"].iloc[0] == pytest.approx(0.0)
    assert sim_1x["tx_cost"].iloc[1] == pytest.approx(expected_one_way)
    assert sim_1x["tx_cost"].iloc[2] == pytest.approx(0.0)
    assert sim_1x["tx_cost"].iloc[3] == pytest.approx(expected_one_way)

    assert sim_1x["swap_pnl"].iloc[1] == pytest.approx(-0.001)
    assert sim_1x["swap_pnl"].iloc[2] == pytest.approx(-0.001)
    assert sim_1x["swap_pnl"].iloc[3] == pytest.approx(0.0)

    # 2x cost multiplier doubles both tx_cost and swap_pnl magnitude
    np.testing.assert_allclose(sim_2x["tx_cost"].values, 2.0 * sim_1x["tx_cost"].values)
    np.testing.assert_allclose(sim_2x["swap_pnl"].values, 2.0 * sim_1x["swap_pnl"].values)


def test_combine_strategy_returns_causality_and_methods() -> None:
    rng = np.random.default_rng(99)
    idx = pd.date_range("2024-01-01", periods=150, freq="B", tz="UTC")
    rets = pd.DataFrame(
        rng.normal(0.0004, 0.008, size=(150, 3)),
        index=idx,
        columns=["S1", "S2", "S3"],
    )

    for method in ("equal_weight", "inv_vol", "erc"):
        comb_full = combine_strategy_returns(
            rets, method=method, lookback=40, vol_target=0.10, max_gross_leverage=2.0
        )
        assert (comb_full["gross_leverage"] <= 2.0 + 1e-9).all()

        rets_pert = rets.copy()
        rets_pert.iloc[90:] = rets_pert.iloc[90:] * -3.0
        comb_pert = combine_strategy_returns(
            rets_pert, method=method, lookback=40, vol_target=0.10, max_gross_leverage=2.0
        )
        pd.testing.assert_frame_equal(comb_full.iloc[:90], comb_pert.iloc[:90])


def test_news_blackout_gate() -> None:
    events = pd.DatetimeIndex(["2025-05-02 12:30:00+00:00"])
    gate = NewsBlackoutGate(events, window_minutes=15)
    probes = pd.DatetimeIndex(
        [
            "2025-05-02 12:14:00+00:00",  # outside (-16m)
            "2025-05-02 12:15:00+00:00",  # inside (-15m)
            "2025-05-02 12:30:00+00:00",  # exact event
            "2025-05-02 12:45:00+00:00",  # inside (+15m)
            "2025-05-02 12:46:00+00:00",  # outside (+16m)
        ]
    )
    assert gate.is_blocked(probes).tolist() == [False, True, True, True, False]


def test_stationary_block_bootstrap_determinism() -> None:
    rng = np.random.default_rng(123)
    rets = rng.normal(0.001, 0.01, size=252)
    b1 = stationary_block_bootstrap(rets, n_paths=200, mean_block_len=10, seed=42)
    b2 = stationary_block_bootstrap(rets, n_paths=200, mean_block_len=10, seed=42)
    assert b1 == b2
    assert b1["sharpe"]["p05"] <= b1["sharpe"]["p50"] <= b1["sharpe"]["p95"]
    m = compute_performance_metrics(rets)
    assert np.isfinite(m.sharpe) and np.isfinite(m.calmar)


def test_bid_ask_long_and_short_execution_with_entry_exit_slippage() -> None:
    """Verify long and short positions both pay entry & exit spread + slippage costs."""
    idx = pd.date_range("2025-02-01", periods=6, freq="D", tz="UTC")
    prices = pd.DataFrame(
        {"XAUUSD": [2000.0, 2000.0, 2020.0, 2020.0, 2000.0, 2000.0]},
        index=idx,
    )
    # Bar 0: signal +1 (held bar 1, 2); Bar 2: signal 0 (exit at bar 3);
    # Bar 3: signal -1 (held bar 4); Bar 4: signal 0 (exit at bar 5)
    target_w = pd.DataFrame({"XAUUSD": [1.0, 1.0, 0.0, -1.0, 0.0, 0.0]}, index=idx)
    specs = {
        "XAUUSD": AssetCostSpec(
            spread_bps=10.0,  # 5 bps half-spread
            slippage_frac=0.20,  # +20% of half-spread -> 6 bps one-way
            swap_long_annual=0.0,
            swap_short_annual=0.0,
        )
    }

    sim = simulate_portfolio(prices, target_w, cost_specs=specs, cost_multiplier=1.0)
    expected_one_way = 0.5 * (10.0 * 1e-4) * 1.20  # 0.0006

    # Bar 1: enter long (turnover=1) -> pay entry spread + slippage
    assert sim["tx_cost"].iloc[1] == pytest.approx(expected_one_way)
    assert sim["gross_ret"].iloc[1] == pytest.approx(0.0)
    assert sim["net_ret"].iloc[1] == pytest.approx(-expected_one_way)

    # Bar 2: hold long over 2000 -> 2020 (+1% gross)
    assert sim["tx_cost"].iloc[2] == pytest.approx(0.0)
    assert sim["gross_ret"].iloc[2] == pytest.approx(0.01)
    assert sim["net_ret"].iloc[2] == pytest.approx(0.01)

    # Bar 3: exit long (turnover=1) -> pay exit spread + slippage
    assert sim["tx_cost"].iloc[3] == pytest.approx(expected_one_way)
    assert sim["gross_ret"].iloc[3] == pytest.approx(0.0)
    assert sim["net_ret"].iloc[3] == pytest.approx(-expected_one_way)

    # Bar 4: enter short (turnover=1) and capture drop 2020 -> 2000
    expected_short_gross = -(2000.0 - 2020.0) / 2020.0
    assert sim["tx_cost"].iloc[4] == pytest.approx(expected_one_way)
    assert sim["gross_ret"].iloc[4] == pytest.approx(expected_short_gross)
    assert sim["net_ret"].iloc[4] == pytest.approx(expected_short_gross - expected_one_way)

    # Bar 5: exit short (turnover=1) -> pay exit spread + slippage
    assert sim["tx_cost"].iloc[5] == pytest.approx(expected_one_way)
    assert sim["gross_ret"].iloc[5] == pytest.approx(0.0)
    assert sim["net_ret"].iloc[5] == pytest.approx(-expected_one_way)


def test_leverage_and_margin_constraints() -> None:
    """Verify gross leverage never exceeds configured max_leverage / margin cap."""
    prices = _synthetic_prices(80, seed=21)
    # Very high vol_target=2.0 would demand > 1.0x leverage without margin cap
    cfg = CrossSectionalConfig(
        top_k=3,
        mom_lookback=10,
        vol_lookback=10,
        vol_target=2.0,
        max_leverage=0.75,
    )
    weights = compute_cross_sectional_weights(prices, cfg)
    gross = weights.abs().sum(axis=1)
    assert (gross <= 0.75 + 1e-9).all()

    sim = simulate_portfolio(prices, weights)
    assert (sim["gross_leverage"] <= 0.75 + 1e-9).all()

