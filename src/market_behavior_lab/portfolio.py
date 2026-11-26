"""Production-grade causal portfolio, cross-sectional rotation, and risk-allocation engine.

All weight calculations are strictly causal: target weights computed from data up to bar `t`
are held over bar `t + 1` (implemented via explicit 1-bar lag in `simulate_portfolio`).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from scipy.optimize import minimize


@dataclass(frozen=True)
class AssetCostSpec:
    """Per-asset execution cost and overnight swap specification.

    Attributes:
        spread_bps: Full bid-ask spread in basis points (1 bps = 1e-4).
        slippage_frac: Extra slippage as a fraction of spread (default 0.15 = 15%).
        swap_long_annual: Annualized financing/swap rate for long positions (e.g. -0.02 = -2%/yr).
        swap_short_annual: Annualized financing/swap rate for short positions.
    """

    spread_bps: float = 0.0
    slippage_frac: float = 0.15
    swap_long_annual: float = 0.0
    swap_short_annual: float = 0.0

    @property
    def one_way_cost_rate(self) -> float:
        """One-way entry/exit cost as a decimal fraction of notional."""
        return 0.5 * (self.spread_bps * 1e-4) * (1.0 + self.slippage_frac)


@dataclass(frozen=True)
class CrossSectionalConfig:
    """Configuration for causal cross-sectional momentum & volatility-targeted rotation."""

    top_k: int = 2
    mom_lookback: int = 20
    vol_lookback: int = 20
    vol_target: float = 0.10
    max_leverage: float = 1.0
    long_only: bool = True
    positive_mom_only: bool = False
    periods_per_year: int = 252


@dataclass(frozen=True)
class PerformanceMetrics:
    """Summary performance statistics for a return series."""

    sharpe: float
    cagr: float
    max_dd: float
    sortino: float
    calmar: float
    ann_vol: float
    total_return: float
    n_periods: int


def compute_performance_metrics(
    returns: pd.Series | np.ndarray,
    periods_per_year: int = 252,
) -> PerformanceMetrics:
    """Compute Sharpe, CAGR, MaxDD, Sortino, Calmar, and AnnVol from simple returns."""
    arr = np.asarray(returns, dtype=float)
    arr = arr[np.isfinite(arr)]
    n = len(arr)
    if n == 0:
        return PerformanceMetrics(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0)

    mean_r = float(np.mean(arr))
    std_r = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    ann_vol = std_r * np.sqrt(periods_per_year)
    sharpe = (mean_r / std_r * np.sqrt(periods_per_year)) if std_r > 1e-12 else 0.0

    downside = arr[arr < 0.0]
    down_std = float(np.std(downside, ddof=1)) if len(downside) > 1 else 0.0
    sortino = (mean_r / down_std * np.sqrt(periods_per_year)) if down_std > 1e-12 else 0.0

    equity = np.cumprod(1.0 + arr)
    total_return = float(equity[-1] - 1.0)
    years = n / float(periods_per_year)
    cagr = float(equity[-1] ** (1.0 / years) - 1.0) if years > 0 and equity[-1] > 0 else -1.0

    peaks = np.maximum.accumulate(np.concatenate([[1.0], equity]))
    dd = np.concatenate([[1.0], equity]) / peaks - 1.0
    max_dd = float(np.min(dd))
    calmar = float(cagr / abs(max_dd)) if abs(max_dd) > 1e-12 else 0.0

    return PerformanceMetrics(
        sharpe=sharpe,
        cagr=cagr,
        max_dd=max_dd,
        sortino=sortino,
        calmar=calmar,
        ann_vol=ann_vol,
        total_return=total_return,
        n_periods=n,
    )


def compute_cross_sectional_weights(
    prices: pd.DataFrame,
    config: CrossSectionalConfig = CrossSectionalConfig(),
) -> pd.DataFrame:
    """Compute causal target weights at each bar `t` using only `prices[:t+1]`.

    Ranks assets by volatility-adjusted momentum (`mom / vol`), selects `top_k`
    (with optional `positive_mom_only` gate), sizes inversely by asset volatility
    to target `config.vol_target`, and caps gross leverage at `config.max_leverage`.
    """
    if prices.empty:
        return prices.copy()

    rets = prices.pct_change()
    ann_factor = np.sqrt(float(config.periods_per_year))
    vol = rets.rolling(config.vol_lookback, min_periods=config.vol_lookback).std() * ann_factor
    mom = prices.pct_change(config.mom_lookback)
    score = mom / vol.replace(0.0, np.nan)

    weights = pd.DataFrame(0.0, index=prices.index, columns=prices.columns, dtype=float)
    min_warmup = max(config.mom_lookback, config.vol_lookback)

    for i in range(min_warmup, len(prices)):
        row_score = score.iloc[i]
        row_vol = vol.iloc[i]
        row_mom = mom.iloc[i]

        valid = row_score.dropna().index.intersection(row_vol[row_vol > 1e-8].index)
        if config.positive_mom_only:
            valid = valid.intersection(row_mom[row_mom > 0.0].index)
        if len(valid) == 0:
            continue

        ranked = row_score.loc[valid].sort_values(ascending=False)
        selected = ranked.index[: config.top_k]
        if len(selected) == 0:
            continue

        # Equal-risk budget across selected assets: w_i = (vol_target / K) / vol_i
        per_asset_vol_budget = config.vol_target / float(len(selected))
        raw_w = per_asset_vol_budget / row_vol.loc[selected]
        gross = float(raw_w.abs().sum())
        if gross > config.max_leverage and gross > 1e-12:
            raw_w = raw_w * (config.max_leverage / gross)
        weights.loc[prices.index[i], selected] = raw_w.values

    return weights


def simulate_portfolio(
    prices: pd.DataFrame,
    target_weights: pd.DataFrame,
    cost_specs: dict[str, AssetCostSpec] | None = None,
    cost_multiplier: float = 1.0,
    periods_per_year: int = 252,
) -> pd.DataFrame:
    """Simulate portfolio returns with strict 1-bar execution lag (zero lookahead).

    Target weights decided at the close of bar `t - 1` are held over bar `t`.
    Transaction costs are charged on `|w[t-1] - w[t-2]|` and swap on `w[t-1]`.
    """
    aligned_w = target_weights.reindex(index=prices.index, columns=prices.columns).fillna(0.0)
    held_w = aligned_w.shift(1).fillna(0.0)
    prev_w = held_w.shift(1).fillna(0.0)
    turnover = (held_w - prev_w).abs()

    asset_rets = prices.pct_change().fillna(0.0)
    gross_ret = (held_w * asset_rets).sum(axis=1)

    specs = cost_specs or {}
    one_way_rates = np.array(
        [
            specs.get(col, AssetCostSpec()).one_way_cost_rate * cost_multiplier
            for col in prices.columns
        ],
        dtype=float,
    )
    tx_cost = (turnover.values * one_way_rates[None, :]).sum(axis=1)

    swap_long_daily = np.array(
        [
            specs.get(col, AssetCostSpec()).swap_long_annual
            * cost_multiplier
            / float(periods_per_year)
            for col in prices.columns
        ],
        dtype=float,
    )
    swap_short_daily = np.array(
        [
            specs.get(col, AssetCostSpec()).swap_short_annual
            * cost_multiplier
            / float(periods_per_year)
            for col in prices.columns
        ],
        dtype=float,
    )
    w_arr = held_w.values
    long_pos = np.clip(w_arr, 0.0, None)
    short_pos = np.clip(-w_arr, 0.0, None)
    # Positive swap_annual means credit, negative means cost; subtract net financing impact
    swap_pnl = (long_pos * swap_long_daily[None, :] + short_pos * swap_short_daily[None, :]).sum(
        axis=1
    )

    net_ret = gross_ret.values - tx_cost + swap_pnl
    return pd.DataFrame(
        {
            "gross_ret": gross_ret.values,
            "tx_cost": tx_cost,
            "swap_pnl": swap_pnl,
            "net_ret": net_ret,
            "turnover": turnover.sum(axis=1).values,
            "gross_leverage": held_w.abs().sum(axis=1).values,
        },
        index=prices.index,
    )


def _solve_erc_weights(cov: np.ndarray) -> np.ndarray:
    """Solve for Equal Risk Contribution weights given a positive-semidefinite covariance matrix."""
    n = cov.shape[0]
    if n == 0:
        return np.array([], dtype=float)
    w0 = np.full(n, 1.0 / n, dtype=float)
    cov_reg = cov + np.eye(n) * 1e-10

    def objective(w: np.ndarray) -> float:
        port_var = float(w @ cov_reg @ w)
        if port_var <= 1e-16:
            return 0.0
        mrc = cov_reg @ w
        rc = w * mrc
        target = port_var / float(n)
        return float(np.sum((rc - target) ** 2))

    res = minimize(
        objective,
        w0,
        method="SLSQP",
        bounds=[(1e-4, 1.0)] * n,
        constraints=[{"type": "eq", "fun": lambda w: np.sum(w) - 1.0}],
        options={"ftol": 1e-12, "maxiter": 200},
    )
    if res.success and np.all(np.isfinite(res.x)):
        w = np.clip(res.x, 0.0, None)
        s = float(np.sum(w))
        return w / s if s > 1e-12 else w0
    return w0


def combine_strategy_returns(
    returns_df: pd.DataFrame,
    method: Literal["equal_weight", "inv_vol", "erc"] = "inv_vol",
    lookback: int = 60,
    vol_target: float | None = 0.10,
    max_gross_leverage: float | None = None,
    periods_per_year: int = 252,
) -> pd.DataFrame:
    """Combine multiple strategy return streams causally (zero lookahead).

    Weights at day `t` are computed strictly from `returns_df.iloc[t-lookback : t]`
    and applied to `returns_df.iloc[t]`.
    """
    n_rows, n_cols = returns_df.shape
    if n_rows == 0 or n_cols == 0:
        return pd.DataFrame(columns=["net_ret", "gross_leverage"], index=returns_df.index)

    ann_factor = np.sqrt(float(periods_per_year))
    weights = np.zeros((n_rows, n_cols), dtype=float)

    for t in range(n_rows):
        if method == "equal_weight":
            w = np.full(n_cols, 1.0 / n_cols, dtype=float)
        else:
            start = max(0, t - lookback)
            hist = returns_df.iloc[start:t]
            if len(hist) < max(10, lookback // 3):
                w = np.full(n_cols, 1.0 / n_cols, dtype=float)
            elif method == "inv_vol":
                vols = hist.std(ddof=1).values * ann_factor
                vols = np.where(vols > 1e-8, vols, 1e-8)
                inv = 1.0 / vols
                w = inv / np.sum(inv)
            elif method == "erc":
                cov = hist.cov().values * float(periods_per_year)
                w = _solve_erc_weights(cov)
            else:
                raise ValueError(f"Unknown combination method: {method}")

            if vol_target is not None and len(hist) >= max(10, lookback // 3):
                port_hist = hist.values @ w
                port_vol = float(np.std(port_hist, ddof=1) * ann_factor)
                if port_vol > 1e-8:
                    w = w * (vol_target / port_vol)

        if max_gross_leverage is not None:
            gross = float(np.sum(np.abs(w)))
            if gross > max_gross_leverage and gross > 1e-12:
                w = w * (max_gross_leverage / gross)

        weights[t] = w

    port_ret = (returns_df.fillna(0.0).values * weights).sum(axis=1)
    gross_lev = np.abs(weights).sum(axis=1)
    return pd.DataFrame(
        {"net_ret": port_ret, "gross_leverage": gross_lev},
        index=returns_df.index,
    )


class NewsBlackoutGate:
    """Causal economic-calendar blackout gate for high-impact USD news events."""

    def __init__(
        self,
        event_times_utc: pd.DatetimeIndex,
        window_minutes: int = 15,
    ) -> None:
        """Initialize with sorted UTC event timestamps and symmetric window in minutes."""
        ts = (
            event_times_utc.tz_localize("UTC")
            if event_times_utc.tz is None
            else event_times_utc.tz_convert("UTC")
        )
        self.event_ns = np.sort(ts.as_unit("ns").asi8)
        self.window_ns = int(window_minutes) * 60 * 1_000_000_000

    @classmethod
    def from_calendar_csv(
        cls,
        calendar_path: str | Path,
        currency: str = "USD",
        min_importance: int = 3,
        window_minutes: int = 15,
    ) -> NewsBlackoutGate:
        """Load MT5 calendar CSV (`time` in Unix epoch UTC) and build blackout gate."""
        df = pd.read_csv(calendar_path)
        mask = (df["currency"] == currency) & (df["importance"] >= min_importance)
        events = pd.to_datetime(df.loc[mask, "time"], unit="s", utc=True)
        return cls(pd.DatetimeIndex(events), window_minutes=window_minutes)

    def is_blocked(self, timestamps_utc: pd.DatetimeIndex) -> np.ndarray:
        """Return boolean array where True indicates timestamp falls inside +/- window."""
        if len(self.event_ns) == 0 or len(timestamps_utc) == 0:
            return np.zeros(len(timestamps_utc), dtype=bool)
        ts_utc = (
            timestamps_utc.tz_localize("UTC")
            if timestamps_utc.tz is None
            else timestamps_utc.tz_convert("UTC")
        )
        ts_ns = ts_utc.as_unit("ns").asi8
        idx = np.searchsorted(self.event_ns, ts_ns)
        blocked = np.zeros(len(ts_ns), dtype=bool)
        right_valid = idx < len(self.event_ns)
        if np.any(right_valid):
            blocked[right_valid] |= (self.event_ns[idx[right_valid]] - ts_ns[right_valid]) <= (
                self.window_ns
            )
        left_valid = idx > 0
        if np.any(left_valid):
            blocked[left_valid] |= (ts_ns[left_valid] - self.event_ns[idx[left_valid] - 1]) <= (
                self.window_ns
            )
        return blocked


def stationary_block_bootstrap(
    returns: pd.Series | np.ndarray,
    n_paths: int = 1000,
    mean_block_len: int = 10,
    seed: int = 42,
    periods_per_year: int = 252,
) -> dict[str, dict[str, float]]:
    """Run Politis-Romano stationary block bootstrap and return P05/P50/P95 metrics."""
    arr = np.asarray(returns, dtype=float)
    arr = arr[np.isfinite(arr)]
    n = len(arr)
    if n == 0:
        empty = {"p05": 0.0, "p50": 0.0, "p95": 0.0}
        return {"sharpe": empty, "max_dd": empty, "cagr": empty}

    rng = np.random.default_rng(seed)
    p_stop = 1.0 / float(max(1, mean_block_len))

    sharpes = np.empty(n_paths, dtype=float)
    max_dds = np.empty(n_paths, dtype=float)
    cagrs = np.empty(n_paths, dtype=float)

    for k in range(n_paths):
        path = np.empty(n, dtype=float)
        idx = int(rng.integers(0, n))
        for t in range(n):
            path[t] = arr[idx]
            if rng.random() < p_stop:
                idx = int(rng.integers(0, n))
            else:
                idx = (idx + 1) % n
        m = compute_performance_metrics(path, periods_per_year=periods_per_year)
        sharpes[k] = m.sharpe
        max_dds[k] = m.max_dd
        cagrs[k] = m.cagr

    def pcts(x: np.ndarray) -> dict[str, float]:
        return {
            "p05": float(np.percentile(x, 5)),
            "p50": float(np.percentile(x, 50)),
            "p95": float(np.percentile(x, 95)),
        }

    return {"sharpe": pcts(sharpes), "max_dd": pcts(max_dds), "cagr": pcts(cagrs)}
