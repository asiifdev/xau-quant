"""Crypto MT5 5-Year Quantitative Research Lab (BTCUSD & ETHUSD).

Strict chronological split (NO HOLDOUT tuning):
  - IS:      < 2024-01-01
  - VALID:   2024-01-01 .. 2025-06-30
  - HOLDOUT: >= 2025-07-01

Exact MT5 CFD cost model:
  - Actual bar median spread (in price/frac units) + 15% slippage
  - Exact % p.a. overnight swap (-8.0% long, -4.0% short per calendar day)

Hypotheses tested:
  1. Crypto-1: Causal Adaptive-R Kalman Pair (BTCUSD ~ ETHUSD) on H4 & D1
     (alpha=0.10, |z_t| > 2.0, SL=2.0 ATR14, Trail=2.0 ATR14; MeanRev & Momentum)
  2. Crypto-2: Weekend (Sat-Sun) vs Weekday (Mon-Fri) Regime Physics on H4
     (Donch20 breakout & |z20| > 1.5 mean-reversion on BTCUSD & ETHUSD)
  3. Crypto-3: Wide-ATR Trend Donch20 & Donch48 with ATR14/ATR96 < 0.85 Compression
     on D1 & H4 (SL=2.0 ATR14, Trail=2.0 ATR14, MaxHold=10d/72h)
  4. Crypto-4: BTC vs ETH Relative Momentum Rotation + Cash Filter on D1 & H4
     (20d vol-normalized momentum, 10% vol target, 1.0x cap, cash if mom_20d <= 0)
     vs BTCUSD B&H and EW BTC+ETH B&H.

Outputs:
  - reports/lab_crypto_mt5.md
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "lab_crypto_mt5.md"

SYMBOLS = ("BTCUSD", "ETHUSD")
IS_END = pd.Timestamp("2024-01-01", tz="UTC")
VALID_END = pd.Timestamp("2025-07-01", tz="UTC")

SLIP_FRAC = 0.15
RISK_PER_TRADE = 0.01  # 1% equity risk per 1R for CAGR / MaxDD(%) mapping
ANN_DAYS = 365.0  # Crypto trades 24/7


@dataclass(frozen=True)
class SymbolSpec:
    """Instrument specification loaded from *_spec.csv."""

    symbol: str
    point: float
    contract_size: float
    swap_long: float
    swap_short: float


@dataclass(frozen=True)
class TradeOutcome:
    """Single simulated trade record."""

    entry_ts: pd.Timestamp
    exit_ts: pd.Timestamp
    entry_idx: int
    exit_idx: int
    direction: int
    net_r: float
    gross_r: float
    cost_r: float
    swap_r: float


@dataclass(frozen=True)
class EvalMetrics:
    """Unified evaluation metrics across splits."""

    n: int
    wr: float
    pf: float
    expr: float
    sharpe: float
    cagr: float
    maxdd_pct: float
    maxdd_r: float
    t_stat: float
    p_value: float


def load_spec(sym: str) -> SymbolSpec:
    """Load instrument spec from data/{sym}_spec.csv."""
    raw = pd.read_csv(DATA_DIR / f"{sym}_spec.csv").set_index("key")["value"]
    return SymbolSpec(
        symbol=sym,
        point=float(raw["point"]),
        contract_size=float(raw["contract_size"]),
        swap_long=float(raw["swap_long"]),
        swap_short=float(raw["swap_short"]),
    )


def load_m1(sym: str) -> pd.DataFrame:
    """Load M1 CSV with UTC timestamps."""
    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "tick_volume", "spread"],
    )
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    return df.drop_duplicates("time").set_index("time").sort_index()


def resample_bars(m1: pd.DataFrame, rule: str, spec: SymbolSpec) -> pd.DataFrame:
    """Resample M1 data to H4/D1 with causal ATR14, ATR96, Donchian, z20, spread_px."""
    bars = (
        m1.resample(rule)
        .agg(
            {
                "open": "first",
                "high": "max",
                "low": "min",
                "close": "last",
                "tick_volume": "sum",
                "spread": "median",
            }
        )
        .dropna(subset=["open", "close"])
    )
    pc = bars["close"].shift(1)
    tr = pd.concat(
        [
            bars["high"] - bars["low"],
            (bars["high"] - pc).abs(),
            (bars["low"] - pc).abs(),
        ],
        axis=1,
    ).max(axis=1)
    bars["atr14"] = tr.rolling(14).mean()
    bars["atr96"] = tr.rolling(96).mean()
    bars["atr_ratio"] = bars["atr14"] / bars["atr96"]

    bars["donch20_hi"] = bars["high"].shift(1).rolling(20).max()
    bars["donch20_lo"] = bars["low"].shift(1).rolling(20).min()
    bars["donch48_hi"] = bars["high"].shift(1).rolling(48).max()
    bars["donch48_lo"] = bars["low"].shift(1).rolling(48).min()

    ma20 = bars["close"].rolling(20).mean()
    sd20 = bars["close"].rolling(20).std(ddof=1).clip(lower=1e-12)
    bars["z20"] = (bars["close"] - ma20) / sd20

    # Causal spread fallback from IS median positive spread
    is_mask = bars.index < IS_END
    is_pos = bars.loc[is_mask & (bars["spread"] > 0), "spread"]
    med_spr = float(is_pos.median()) if len(is_pos) > 0 else 0.0
    spr_pts = bars["spread"].where(bars["spread"] > 0, med_spr).fillna(med_spr)
    bars["spread_px"] = spr_pts * spec.point
    return bars


def compute_daily_swap_px(spec: SymbolSpec, direction: int, entry_px: float) -> float:
    """Compute overnight swap in price units per calendar day held (negative = cost)."""
    swap_val = spec.swap_long if direction > 0 else spec.swap_short
    if spec.contract_size >= 50.0:
        return swap_val * spec.point
    return entry_px * (swap_val / 100.0) / ANN_DAYS


def simulate_trades(
    bars: pd.DataFrame,
    signals: np.ndarray,
    spec: SymbolSpec,
    sl_atr: float = 2.0,
    trail_atr: float | None = 2.0,
    max_hold_bars: int = 18,
    cost_mult: float = 1.0,
    entry_day_filter: str | None = None,
) -> list[TradeOutcome]:
    """Simulate non-overlapping trades causally: signal at bar t -> entry at open[t+1]."""
    n = len(bars)
    idx = bars.index
    opens = bars["open"].to_numpy(dtype=np.float64)
    highs = bars["high"].to_numpy(dtype=np.float64)
    lows = bars["low"].to_numpy(dtype=np.float64)
    closes = bars["close"].to_numpy(dtype=np.float64)
    atrs = bars["atr14"].to_numpy(dtype=np.float64)
    spreads = bars["spread_px"].to_numpy(dtype=np.float64)
    dow = idx.day_of_week.to_numpy()

    trades: list[TradeOutcome] = []
    t = 0
    while t < n - 1:
        sig = int(signals[t])
        atr = float(atrs[t])
        if sig == 0 or not np.isfinite(atr) or atr <= 0.0:
            t += 1
            continue

        entry_idx = t + 1
        if entry_day_filter == "weekend" and dow[entry_idx] < 5:
            t += 1
            continue
        if entry_day_filter == "weekday" and dow[entry_idx] >= 5:
            t += 1
            continue

        entry_px = float(opens[entry_idx])
        risk_px = sl_atr * atr
        sl_px = entry_px - sig * risk_px

        best_px = entry_px
        exit_idx = min(entry_idx + max_hold_bars - 1, n - 1)
        exit_px = float(closes[exit_idx])

        for k in range(entry_idx, exit_idx + 1):
            hi = float(highs[k])
            lo = float(lows[k])

            if sig > 0 and lo <= sl_px:
                exit_idx = k
                exit_px = sl_px
                break
            if sig < 0 and hi >= sl_px:
                exit_idx = k
                exit_px = sl_px
                break

            if trail_atr is not None:
                if sig > 0:
                    if hi > best_px:
                        best_px = hi
                    cand_sl = best_px - trail_atr * atr
                    if cand_sl > sl_px:
                        sl_px = cand_sl
                else:
                    if lo < best_px:
                        best_px = lo
                    cand_sl = best_px + trail_atr * atr
                    if cand_sl < sl_px:
                        sl_px = cand_sl

        raw_pnl_px = sig * (exit_px - entry_px)
        cost_px = float(spreads[entry_idx]) * (1.0 + SLIP_FRAC) * cost_mult

        entry_day = idx[entry_idx].floor("D")
        exit_day = idx[exit_idx].floor("D")
        n_nights = max(0, int((exit_day - entry_day).days))
        swap_px = n_nights * compute_daily_swap_px(spec, sig, entry_px)

        gross_r = raw_pnl_px / risk_px
        cost_r = cost_px / risk_px
        swap_r = swap_px / risk_px
        net_r = gross_r - cost_r + swap_r

        trades.append(
            TradeOutcome(
                entry_ts=idx[entry_idx],
                exit_ts=idx[exit_idx],
                entry_idx=entry_idx,
                exit_idx=exit_idx,
                direction=sig,
                net_r=float(net_r),
                gross_r=float(gross_r),
                cost_r=float(cost_r),
                swap_r=float(swap_r),
            )
        )
        t = exit_idx + 1

    return trades


def compute_trade_split_metrics(
    trades: list[TradeOutcome],
    bars_index: pd.DatetimeIndex,
    ann_factor: float,
) -> dict[str, EvalMetrics]:
    """Compute N, WR, PF, ExpR, Sharpe, CAGR, MaxDD, t-stat, p-value per split."""
    splits = {
        "IS": (None, IS_END),
        "VALID": (IS_END, VALID_END),
        "HOLDOUT": (VALID_END, None),
    }
    out: dict[str, EvalMetrics] = {}

    # Map realized trade R onto exit_idx bar returns for time-consistent Sharpe/CAGR
    bar_r = np.zeros(len(bars_index), dtype=np.float64)
    for tr in trades:
        bar_r[tr.exit_idx] += tr.net_r * RISK_PER_TRADE
    bar_series = pd.Series(bar_r, index=bars_index)

    for name, (start, end) in splits.items():
        if start is None:
            sub_trades = [tr for tr in trades if tr.entry_ts < end]
            sub_bars = bar_series.loc[bar_series.index < end]
        elif end is None:
            sub_trades = [tr for tr in trades if tr.entry_ts >= start]
            sub_bars = bar_series.loc[bar_series.index >= start]
        else:
            sub_trades = [tr for tr in trades if start <= tr.entry_ts < end]
            sub_bars = bar_series.loc[(bar_series.index >= start) & (bar_series.index < end)]

        n = len(sub_trades)
        if n == 0:
            out[name] = EvalMetrics(0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
            continue

        arr = np.asarray([tr.net_r for tr in sub_trades], dtype=np.float64)
        wr = float(np.mean(arr > 0.0) * 100.0)
        gw = float(np.sum(arr[arr > 0.0]))
        gl = float(np.abs(np.sum(arr[arr < 0.0])))
        pf = gw / gl if gl > 1e-12 else (99.99 if gw > 0.0 else 0.0)
        expr = float(np.mean(arr))

        eq_r = np.cumsum(arr)
        peak_r = np.maximum.accumulate(np.insert(eq_r, 0, 0.0))[1:]
        maxdd_r = float(np.max(peak_r - eq_r))

        if n >= 2 and float(np.std(arr, ddof=1)) > 1e-12:
            t_st, p_vl = stats.ttest_1samp(arr, 0.0)
            t_stat = float(t_st)
            p_value = float(p_vl)
        else:
            t_stat, p_value = 0.0, 1.0

        br = sub_bars.to_numpy(dtype=np.float64)
        b_mean = float(np.mean(br))
        b_std = float(np.std(br, ddof=1))
        sharpe = (b_mean / b_std * math.sqrt(ann_factor)) if b_std > 1e-12 else 0.0

        eq_pct = np.cumprod(1.0 + np.clip(br, -0.99, 10.0))
        years = max(len(br) / ann_factor, 1e-6)
        cagr = float((eq_pct[-1] ** (1.0 / years) - 1.0) * 100.0) if eq_pct[-1] > 0 else -100.0
        peak_pct = np.maximum.accumulate(np.insert(eq_pct, 0, 1.0))[1:]
        maxdd_pct = float(np.max((peak_pct - eq_pct) / peak_pct) * 100.0)

        out[name] = EvalMetrics(
            n=n,
            wr=wr,
            pf=pf,
            expr=expr,
            sharpe=sharpe,
            cagr=cagr,
            maxdd_pct=maxdd_pct,
            maxdd_r=maxdd_r,
            t_stat=t_stat,
            p_value=p_value,
        )
    return out


# ---------------------------------------------------------------------------
# Crypto-1: Causal Adaptive-R Kalman Pair (BTCUSD ~ ETHUSD)
# ---------------------------------------------------------------------------


def run_adaptive_kalman_pass(
    y: np.ndarray,
    x: np.ndarray,
    q: float,
    r_init: float,
    theta0: np.ndarray,
    alpha: float = 0.10,
    p0_scale: float = 0.05,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Run strictly causal step-by-step Kalman filter with adaptive R_t."""
    n, d = x.shape
    theta = theta0.astype(np.float64).copy()
    p_mat = np.eye(d, dtype=np.float64) * p0_scale
    q_mat = np.eye(d, dtype=np.float64) * q
    eye_d = np.eye(d, dtype=np.float64)

    e_arr = np.empty(n, dtype=np.float64)
    s_arr = np.empty(n, dtype=np.float64)
    z_arr = np.empty(n, dtype=np.float64)

    r_t = max(float(r_init), 1e-12)
    for t in range(n):
        xt = x[t]
        p_pred = p_mat + q_mat
        y_pred = float(xt @ theta)

        e_t = float(y[t]) - y_pred
        s_t = max(float(xt @ p_pred @ xt) + r_t, 1e-12)
        z_t = e_t / math.sqrt(s_t)

        e_arr[t] = e_t
        s_arr[t] = s_t
        z_arr[t] = z_t

        k_t = (p_pred @ xt) / s_t
        theta = theta + k_t * e_t
        ikx = eye_d - np.outer(k_t, xt)
        p_mat = ikx @ p_pred @ ikx.T + r_t * np.outer(k_t, k_t)

        if alpha > 0.0:
            r_t = max(alpha * (e_t * e_t) + (1.0 - alpha) * r_t, 1e-12)

    return e_arr, s_arr, z_arr


def calibrate_is_qr(
    y: np.ndarray,
    x: np.ndarray,
    is_mask: np.ndarray,
    warmup: int,
) -> tuple[float, float, np.ndarray]:
    """Calibrate static (Q*, R*) and theta0 strictly on IS (< 2024-01-01)."""
    n_init = min(warmup, int(np.sum(is_mask)))
    theta0, _, _, _ = np.linalg.lstsq(x[:n_init], y[:n_init], rcond=None)

    q_grid = [1e-8, 1e-7, 1e-6, 1e-5, 1e-4, 1e-3]
    r_grid = [1e-6, 1e-5, 1e-4, 1e-3, 1e-2]

    y_is = y[is_mask]
    x_is = x[is_mask]
    best_ll = -np.inf
    best_q = q_grid[2]
    best_r = r_grid[2]

    for q_val in q_grid:
        for r_val in r_grid:
            e_is, s_is, _ = run_adaptive_kalman_pass(y_is, x_is, q_val, r_val, theta0, alpha=0.0)
            e_ev = e_is[warmup:]
            s_ev = s_is[warmup:]
            ll = float(-0.5 * np.sum(np.log(2.0 * math.pi * s_ev) + (e_ev * e_ev) / s_ev))
            if ll > best_ll:
                best_ll = ll
                best_q = q_val
                best_r = r_val

    return best_q, best_r, theta0


def simulate_pair_trades(
    btc: pd.DataFrame,
    eth: pd.DataFrame,
    signals: np.ndarray,
    btc_spec: SymbolSpec,
    eth_spec: SymbolSpec,
    sl_atr: float = 2.0,
    trail_atr: float = 2.0,
    max_hold_bars: int = 12,
    cost_mult: float = 1.0,
) -> list[TradeOutcome]:
    """Simulate equal-ATR-risk pair trades (sig=+1: Long BTC + Short ETH; sig=-1: vice versa).

    Stops/trailing are evaluated on the combined pair R-curve at each bar close
    (with intrabar worst-case SL check from leg high/low) and exact MT5 CFD
    costs + overnight swap are deducted on both legs.
    """
    n = len(btc)
    idx = btc.index
    b_o = btc["open"].to_numpy(dtype=np.float64)
    b_h = btc["high"].to_numpy(dtype=np.float64)
    b_l = btc["low"].to_numpy(dtype=np.float64)
    b_c = btc["close"].to_numpy(dtype=np.float64)
    b_atr = btc["atr14"].to_numpy(dtype=np.float64)
    b_spr = btc["spread_px"].to_numpy(dtype=np.float64)

    e_o = eth["open"].to_numpy(dtype=np.float64)
    e_h = eth["high"].to_numpy(dtype=np.float64)
    e_l = eth["low"].to_numpy(dtype=np.float64)
    e_c = eth["close"].to_numpy(dtype=np.float64)
    e_atr = eth["atr14"].to_numpy(dtype=np.float64)
    e_spr = eth["spread_px"].to_numpy(dtype=np.float64)

    trades: list[TradeOutcome] = []
    t = 0
    while t < n - 1:
        sig = int(signals[t])
        atr_b = float(b_atr[t])
        atr_e = float(e_atr[t])
        if sig == 0 or not np.isfinite(atr_b) or not np.isfinite(atr_e) or atr_b <= 0 or atr_e <= 0:
            t += 1
            continue

        entry_idx = t + 1
        eb = float(b_o[entry_idx])
        ee = float(e_o[entry_idx])
        risk_b = sl_atr * atr_b
        risk_e = sl_atr * atr_e

        # Trail threshold in R units (1.0 R = SL at -1.0 R, Trail = 2.0 ATR / 2.0 ATR = 1.0 R)
        trail_r = trail_atr / sl_atr
        sl_r = -1.0
        best_r = 0.0

        exit_idx = min(entry_idx + max_hold_bars - 1, n - 1)
        exit_r = 0.5 * (
            sig * (float(b_c[exit_idx]) - eb) / risk_b
            - sig * (float(e_c[exit_idx]) - ee) / risk_e
        )

        for k in range(entry_idx, exit_idx + 1):
            # Conservative intrabar worst-case check
            worst_b = (float(b_l[k]) - eb) if sig > 0 else (eb - float(b_h[k]))
            worst_e = (ee - float(e_h[k])) if sig > 0 else (float(e_l[k]) - ee)
            worst_r = 0.5 * (worst_b / risk_b + worst_e / risk_e)
            if worst_r <= sl_r:
                exit_idx = k
                exit_r = sl_r
                break

            close_r = 0.5 * (
                sig * (float(b_c[k]) - eb) / risk_b
                - sig * (float(e_c[k]) - ee) / risk_e
            )
            if close_r > best_r:
                best_r = close_r
            cand_sl = best_r - trail_r
            if cand_sl > sl_r:
                sl_r = cand_sl
            exit_r = close_r

        cost_r = 0.5 * (
            float(b_spr[entry_idx]) * (1.0 + SLIP_FRAC) * cost_mult / risk_b
            + float(e_spr[entry_idx]) * (1.0 + SLIP_FRAC) * cost_mult / risk_e
        )
        n_nights = max(0, int((idx[exit_idx].floor("D") - idx[entry_idx].floor("D")).days))
        swap_b = n_nights * compute_daily_swap_px(btc_spec, sig, eb) / risk_b
        swap_e = n_nights * compute_daily_swap_px(eth_spec, -sig, ee) / risk_e
        swap_r = 0.5 * (swap_b + swap_e)
        net_r = exit_r - cost_r + swap_r

        trades.append(
            TradeOutcome(
                entry_ts=idx[entry_idx],
                exit_ts=idx[exit_idx],
                entry_idx=entry_idx,
                exit_idx=exit_idx,
                direction=sig,
                net_r=float(net_r),
                gross_r=float(exit_r),
                cost_r=float(cost_r),
                swap_r=float(swap_r),
            )
        )
        t = exit_idx + 1

    return trades


def run_crypto1_kalman(
    btc_bars: pd.DataFrame,
    eth_bars: pd.DataFrame,
    btc_spec: SymbolSpec,
    eth_spec: SymbolSpec,
    tf_name: str,
    max_hold: int,
    ann_factor: float,
    cost_mult: float = 1.0,
) -> dict[str, dict[str, EvalMetrics]]:
    """Run Crypto-1 Causal Adaptive-R Kalman Pair (BTCUSD ~ ETHUSD)."""
    common = btc_bars.index.intersection(eth_bars.index)
    btc = btc_bars.loc[common].copy()
    eth = eth_bars.loc[common].copy()

    y = np.log(btc["close"].to_numpy(dtype=np.float64))
    x = np.column_stack([np.ones(len(btc)), np.log(eth["close"].to_numpy(dtype=np.float64))])
    is_mask = np.asarray(btc.index < IS_END, dtype=bool)
    warmup = 60

    q_opt, r_opt, theta0 = calibrate_is_qr(y, x, is_mask, warmup=warmup)
    _, _, z = run_adaptive_kalman_pass(y, x, q_opt, r_opt, theta0, alpha=0.10)
    z[:warmup] = 0.0

    sig_mr_pair = np.where(z > 2.0, -1, np.where(z < -2.0, 1, 0))
    sig_mom = np.where(z > 2.0, 1, np.where(z < -2.0, -1, 0))

    tr_mr_pair = simulate_pair_trades(
        btc, eth, sig_mr_pair, btc_spec, eth_spec,
        sl_atr=2.0, trail_atr=2.0, max_hold_bars=max_hold, cost_mult=cost_mult,
    )
    tr_mom_pair = simulate_pair_trades(
        btc, eth, sig_mom, btc_spec, eth_spec,
        sl_atr=2.0, trail_atr=2.0, max_hold_bars=max_hold, cost_mult=cost_mult,
    )
    tr_mom_btc = simulate_trades(
        btc, sig_mom, btc_spec,
        sl_atr=2.0, trail_atr=2.0, max_hold_bars=max_hold, cost_mult=cost_mult,
    )

    return {
        f"C1_{tf_name}_Pair_MeanRev": compute_trade_split_metrics(
            tr_mr_pair, btc.index, ann_factor
        ),
        f"C1_{tf_name}_Pair_Momentum": compute_trade_split_metrics(
            tr_mom_pair, btc.index, ann_factor
        ),
        f"C1_{tf_name}_BTC_Momentum": compute_trade_split_metrics(
            tr_mom_btc, btc.index, ann_factor
        ),
    }


# ---------------------------------------------------------------------------
# Crypto-2 & Crypto-3: Breakout / Mean-Reversion & Compression Filters
# ---------------------------------------------------------------------------


def make_donch_signals(bars: pd.DataFrame, period: int, comp_filter: bool = False) -> np.ndarray:
    """Build causal Donchian breakout signals with optional ATR14/ATR96 < 0.85 gate."""
    hi = bars[f"donch{period}_hi"].to_numpy(dtype=np.float64)
    lo = bars[f"donch{period}_lo"].to_numpy(dtype=np.float64)
    cl = bars["close"].to_numpy(dtype=np.float64)
    sig = np.where(cl > hi, 1, np.where(cl < lo, -1, 0))
    if comp_filter:
        ratio = bars["atr_ratio"].to_numpy(dtype=np.float64)
        valid_comp = np.isfinite(ratio) & (ratio < 0.85)
        sig = np.where(valid_comp, sig, 0)
    return sig


def make_z20_mr_signals(bars: pd.DataFrame, thresh: float = 1.5) -> np.ndarray:
    """Build causal |z20| > thresh mean-reversion signals."""
    z = bars["z20"].to_numpy(dtype=np.float64)
    return np.where(z > thresh, -1, np.where(z < -thresh, 1, 0))


# ---------------------------------------------------------------------------
# Crypto-4: BTC vs ETH Relative Momentum Rotation + Cash Filter
# ---------------------------------------------------------------------------


def run_crypto4_rotation(
    btc_bars: pd.DataFrame,
    eth_bars: pd.DataFrame,
    btc_spec: SymbolSpec,
    eth_spec: SymbolSpec,
    bars_per_day: int,
    cost_mult: float = 1.0,
) -> dict[str, dict[str, EvalMetrics]]:
    """Run Crypto-4 Relative Momentum Rotation + Cash Filter vs B&H benchmarks."""
    common = btc_bars.index.intersection(eth_bars.index)
    close_df = pd.DataFrame(
        {"BTCUSD": btc_bars.loc[common, "close"], "ETHUSD": eth_bars.loc[common, "close"]}
    )
    spread_df = pd.DataFrame(
        {
            "BTCUSD": btc_bars.loc[common, "spread_px"],
            "ETHUSD": eth_bars.loc[common, "spread_px"],
        }
    )
    ret_df = close_df.pct_change().fillna(0.0)
    log_ret = np.log1p(ret_df)

    ann_factor = ANN_DAYS * bars_per_day
    n_20d = 20 * bars_per_day
    vol_20d = log_ret.rolling(n_20d).std(ddof=1).clip(lower=1e-8)
    mom_20d = log_ret.rolling(n_20d).sum() / (vol_20d * math.sqrt(n_20d))
    ann_vol = vol_20d * math.sqrt(ann_factor)

    # Target weights decided at bar t close (executed at t+1)
    w_rot = pd.DataFrame(0.0, index=common, columns=["BTCUSD", "ETHUSD"])
    m_arr = mom_20d.to_numpy(dtype=np.float64)
    v_arr = ann_vol.to_numpy(dtype=np.float64)
    w_arr = np.zeros_like(m_arr)

    for t in range(n_20d, len(common)):
        mb, me = m_arr[t, 0], m_arr[t, 1]
        vb, ve = v_arr[t, 0], v_arr[t, 1]
        if not (np.isfinite(mb) and np.isfinite(me) and np.isfinite(vb) and np.isfinite(ve)):
            continue
        winner = 0 if mb >= me else 1
        win_m = mb if winner == 0 else me
        win_v = vb if winner == 0 else ve
        if win_m > 0.0 and win_v > 1e-8:
            w_arr[t, winner] = min(1.0, 0.10 / win_v)

    w_rot.iloc[:, :] = w_arr

    w_btc_bh = pd.DataFrame(0.0, index=common, columns=["BTCUSD", "ETHUSD"])
    w_btc_bh["BTCUSD"] = 1.0

    w_ew_bh = pd.DataFrame(0.5, index=common, columns=["BTCUSD", "ETHUSD"])

    # Exact cost arrays
    spr_frac = spread_df / close_df
    sw_l = pd.DataFrame(
        {
            "BTCUSD": (btc_spec.swap_long / 100.0) / ANN_DAYS,
            "ETHUSD": (eth_spec.swap_long / 100.0) / ANN_DAYS,
        },
        index=common,
    )
    sw_s = pd.DataFrame(
        {
            "BTCUSD": (btc_spec.swap_short / 100.0) / ANN_DAYS,
            "ETHUSD": (eth_spec.swap_short / 100.0) / ANN_DAYS,
        },
        index=common,
    )
    dt_days = (
        common.to_series().diff().dt.total_seconds().fillna(86400.0 / bars_per_day) / 86400.0
    ).to_numpy(dtype=np.float64)

    def sim_weights(w_tgt_df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
        w_tgt = w_tgt_df.to_numpy(dtype=np.float64)
        ret = ret_df.to_numpy(dtype=np.float64)
        spr = spr_frac.to_numpy(dtype=np.float64)
        swl = sw_l.to_numpy(dtype=np.float64)
        sws = sw_s.to_numpy(dtype=np.float64)

        net_ret = np.zeros(len(common), dtype=np.float64)
        to_arr = np.zeros(len(common), dtype=np.float64)
        w_prev = np.zeros(2, dtype=np.float64)

        for t in range(1, len(common)):
            w_new = w_tgt[t - 1]
            dw = np.abs(w_new - w_prev)
            to_arr[t] = float(np.sum(dw))
            tc = float(np.sum(dw * 0.5 * spr[t] * (1.0 + SLIP_FRAC) * cost_mult))
            pos_w = np.maximum(w_new, 0.0)
            neg_w = np.maximum(-w_new, 0.0)
            swap_pnl = float(dt_days[t] * np.sum(pos_w * swl[t - 1] + neg_w * sws[t - 1]))
            g_r = float(np.sum(w_new * ret[t]))
            net_ret[t] = g_r - tc + swap_pnl

            denom = 1.0 + g_r
            if abs(denom) > 1e-8:
                w_prev = w_new * (1.0 + ret[t]) / denom
            else:
                w_prev = np.zeros(2, dtype=np.float64)

        return pd.Series(net_ret, index=common), pd.Series(to_arr, index=common)

    def eval_portfolio(net_s: pd.Series, to_s: pd.Series) -> dict[str, EvalMetrics]:
        splits = {
            "IS": (None, IS_END),
            "VALID": (IS_END, VALID_END),
            "HOLDOUT": (VALID_END, None),
        }
        res: dict[str, EvalMetrics] = {}
        for name, (start, end) in splits.items():
            if start is None:
                sub = net_s.loc[net_s.index < end]
                sub_to = to_s.loc[to_s.index < end]
            elif end is None:
                sub = net_s.loc[net_s.index >= start]
                sub_to = to_s.loc[to_s.index >= start]
            else:
                sub = net_s.loc[(net_s.index >= start) & (net_s.index < end)]
                sub_to = to_s.loc[(to_s.index >= start) & (to_s.index < end)]

            r = sub.to_numpy(dtype=np.float64)
            n_bars = len(r)
            if n_bars < 2:
                res[name] = EvalMetrics(0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
                continue

            active = r[np.abs(r) > 1e-12]
            n_rebal = int(np.sum(sub_to.to_numpy(dtype=np.float64) > 1e-6))
            wr = float(np.mean(active > 0.0) * 100.0) if len(active) > 0 else 0.0
            gw = float(np.sum(r[r > 0.0]))
            gl = float(np.abs(np.sum(r[r < 0.0])))
            pf = gw / gl if gl > 1e-12 else (99.99 if gw > 0.0 else 0.0)

            mean_r = float(np.mean(r))
            std_r = float(np.std(r, ddof=1))
            sharpe = (mean_r / std_r * math.sqrt(ann_factor)) if std_r > 1e-12 else 0.0
            if std_r > 1e-12:
                t_st, p_vl = stats.ttest_1samp(r, 0.0)
                t_stat, p_val = float(t_st), float(p_vl)
            else:
                t_stat, p_val = 0.0, 1.0

            eq = np.cumprod(1.0 + np.clip(r, -0.99, 10.0))
            years = max(n_bars / ann_factor, 1e-6)
            cagr = float((eq[-1] ** (1.0 / years) - 1.0) * 100.0) if eq[-1] > 0 else -100.0
            peak = np.maximum.accumulate(np.insert(eq, 0, 1.0))[1:]
            maxdd = float(np.max((peak - eq) / peak) * 100.0)

            res[name] = EvalMetrics(
                n=n_rebal,
                wr=wr,
                pf=pf,
                expr=mean_r * 10000.0,  # bps per bar
                sharpe=sharpe,
                cagr=cagr,
                maxdd_pct=maxdd,
                maxdd_r=0.0,
                t_stat=t_stat,
                p_value=p_val,
            )
        return res

    tf_tag = "D1" if bars_per_day == 1 else "H4"
    net_rot, to_rot = sim_weights(w_rot)
    net_btc, to_btc = sim_weights(w_btc_bh)
    net_ew, to_ew = sim_weights(w_ew_bh)

    return {
        f"C4_{tf_tag}_Rot_VT10": eval_portfolio(net_rot, to_rot),
        f"C4_{tf_tag}_BTC_BH": eval_portfolio(net_btc, to_btc),
        f"C4_{tf_tag}_EW_BH": eval_portfolio(net_ew, to_ew),
    }


# ---------------------------------------------------------------------------
# Reporting Helpers
# ---------------------------------------------------------------------------


def format_metrics_table(
    rows: list[tuple[str, dict[str, EvalMetrics]]],
    expr_label: str = "ExpR",
) -> list[str]:
    """Render markdown table of IS / VALID / HOLDOUT metrics."""
    hdr = (
        f"| Strategy | Split | N | WR% | PF | {expr_label} "
        "| Sharpe | CAGR% | MaxDD% | t-stat | p-val |"
    )
    lines = [
        hdr,
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, sp_dict in rows:
        for split in ("IS", "VALID", "HOLDOUT"):
            m = sp_dict[split]
            lines.append(
                f"| {name} | {split} | {m.n} | {m.wr:.1f} | {m.pf:.2f} | "
                f"{m.expr:+.3f} | {m.sharpe:+.2f} | {m.cagr:+.2f} | "
                f"{m.maxdd_pct:.2f} | {m.t_stat:+.2f} | {m.p_value:.4f} |"
            )
    return lines


def is_survivor(sp_dict: dict[str, EvalMetrics], min_trades: int = 10) -> bool:
    """Identify strategies with positive IS and VALID performance."""
    m_is = sp_dict["IS"]
    m_val = sp_dict["VALID"]
    if m_is.n < min_trades or m_val.n < min_trades:
        return False
    return (m_is.sharpe > 0.0 and m_val.sharpe > 0.0) or (m_is.expr > 0.0 and m_val.expr > 0.0)


def main() -> None:
    """Run all 4 Crypto MT5 experiments and write reports/lab_crypto_mt5.md."""
    print("Loading BTCUSD & ETHUSD M1 data and specs...")
    specs = {s: load_spec(s) for s in SYMBOLS}
    m1_data = {s: load_m1(s) for s in SYMBOLS}

    h4_bars = {s: resample_bars(m1_data[s], "4h", specs[s]) for s in SYMBOLS}
    d1_bars = {s: resample_bars(m1_data[s], "1D", specs[s]) for s in SYMBOLS}

    print(
        f"H4 bars: BTC={len(h4_bars['BTCUSD'])}, ETH={len(h4_bars['ETHUSD'])} | "
        f"D1 bars: BTC={len(d1_bars['BTCUSD'])}, ETH={len(d1_bars['ETHUSD'])}"
    )

    # 1. Crypto-1: Kalman Pair
    print("Running Crypto-1 (Causal Adaptive-R Kalman Pair)...")
    c1_h4 = run_crypto1_kalman(
        h4_bars["BTCUSD"], h4_bars["ETHUSD"], specs["BTCUSD"], specs["ETHUSD"],
        tf_name="H4", max_hold=12, ann_factor=ANN_DAYS * 6,
    )
    c1_d1 = run_crypto1_kalman(
        d1_bars["BTCUSD"], d1_bars["ETHUSD"], specs["BTCUSD"], specs["ETHUSD"],
        tf_name="D1", max_hold=10, ann_factor=ANN_DAYS,
    )
    c1_rows = list(c1_h4.items()) + list(c1_d1.items())

    # 2. Crypto-2: Weekend vs Weekday Regime Physics on H4
    print("Running Crypto-2 (Weekend vs Weekday Regime Physics on H4)...")
    c2_rows: list[tuple[str, dict[str, EvalMetrics]]] = []
    for sym in SYMBOLS:
        bars = h4_bars[sym]
        spec = specs[sym]
        sig_donch = make_donch_signals(bars, 20, comp_filter=False)
        sig_mr = make_z20_mr_signals(bars, thresh=1.5)
        for strat_name, sig in [("Donch20", sig_donch), ("MR_z20_1.5", sig_mr)]:
            for reg_name, day_flt in [
                ("All", None),
                ("Weekend", "weekend"),
                ("Weekday", "weekday"),
            ]:
                tr = simulate_trades(
                    bars, sig, spec,
                    sl_atr=2.0, trail_atr=2.0, max_hold_bars=18,
                    entry_day_filter=day_flt,
                )
                c2_rows.append(
                    (f"C2_{sym}_{strat_name}_{reg_name}",
                     compute_trade_split_metrics(tr, bars.index, ANN_DAYS * 6))
                )

    # 3. Crypto-3: Wide-ATR Trend Donch20 & Donch48 + Compression on D1 & H4
    print("Running Crypto-3 (Wide-ATR Donch20/48 + Compression on D1 & H4)...")
    c3_rows: list[tuple[str, dict[str, EvalMetrics]]] = []
    for tf_name, tf_bars, max_hold, ann_f in [
        ("D1", d1_bars, 10, ANN_DAYS),
        ("H4", h4_bars, 18, ANN_DAYS * 6),
    ]:
        for sym in SYMBOLS:
            bars = tf_bars[sym]
            spec = specs[sym]
            for period in (20, 48):
                for comp in (False, True):
                    tag = "Comp" if comp else "Base"
                    sig = make_donch_signals(bars, period, comp_filter=comp)
                    tr = simulate_trades(
                        bars, sig, spec, sl_atr=2.0, trail_atr=2.0, max_hold_bars=max_hold
                    )
                    c3_rows.append(
                        (f"C3_{tf_name}_{sym}_Donch{period}_{tag}",
                         compute_trade_split_metrics(tr, bars.index, ann_f))
                    )

    # 4. Crypto-4: Relative Momentum Rotation + Cash Filter on D1 & H4
    print("Running Crypto-4 (Relative Momentum Rotation + Cash Filter)...")
    c4_d1 = run_crypto4_rotation(
        d1_bars["BTCUSD"], d1_bars["ETHUSD"], specs["BTCUSD"], specs["ETHUSD"], bars_per_day=1
    )
    c4_h4 = run_crypto4_rotation(
        h4_bars["BTCUSD"], h4_bars["ETHUSD"], specs["BTCUSD"], specs["ETHUSD"], bars_per_day=6
    )
    c4_rows = list(c4_d1.items()) + list(c4_h4.items())

    # 5. 3x Cost Stress Test for any IS+VALID survivor
    print("Checking 3x Cost Stress Test for IS+VALID survivors...")
    cost3x_rows: list[tuple[str, dict[str, EvalMetrics]]] = []

    for name, sp_dict in c1_rows:
        if is_survivor(sp_dict, min_trades=10):
            tf_name = "H4" if "_H4_" in name else "D1"
            tb = h4_bars if tf_name == "H4" else d1_bars
            mh = 12 if tf_name == "H4" else 10
            af = ANN_DAYS * 6 if tf_name == "H4" else ANN_DAYS
            res_3x = run_crypto1_kalman(
                tb["BTCUSD"], tb["ETHUSD"], specs["BTCUSD"], specs["ETHUSD"],
                tf_name=tf_name, max_hold=mh, ann_factor=af, cost_mult=3.0,
            )
            cost3x_rows.append((f"{name}_3xCost", res_3x[name]))

    for name, sp_dict in c2_rows:
        if is_survivor(sp_dict, min_trades=10):
            parts = name.split("_")
            sym = parts[1]
            reg = parts[-1].lower()
            day_flt = None if reg == "all" else reg
            sig = (
                make_donch_signals(h4_bars[sym], 20, False)
                if "Donch20" in name
                else make_z20_mr_signals(h4_bars[sym], 1.5)
            )
            tr3 = simulate_trades(
                h4_bars[sym], sig, specs[sym],
                sl_atr=2.0, trail_atr=2.0, max_hold_bars=18,
                cost_mult=3.0, entry_day_filter=day_flt,
            )
            m3 = compute_trade_split_metrics(tr3, h4_bars[sym].index, ANN_DAYS * 6)
            cost3x_rows.append((f"{name}_3xCost", m3))

    for name, sp_dict in c3_rows:
        min_tr = 5 if "_D1_" in name else 10
        if is_survivor(sp_dict, min_trades=min_tr):
            parts = name.split("_")
            tf_name, sym = parts[1], parts[2]
            period = 20 if "Donch20" in name else 48
            comp = "Comp" in name
            bars = d1_bars[sym] if tf_name == "D1" else h4_bars[sym]
            mh = 10 if tf_name == "D1" else 18
            af = ANN_DAYS if tf_name == "D1" else ANN_DAYS * 6
            sig = make_donch_signals(bars, period, comp_filter=comp)
            tr3 = simulate_trades(
                bars, sig, specs[sym], sl_atr=2.0, trail_atr=2.0, max_hold_bars=mh, cost_mult=3.0
            )
            cost3x_rows.append(
                (f"{name}_3xCost", compute_trade_split_metrics(tr3, bars.index, af))
            )

    for name, sp_dict in c4_rows:
        if "Rot_VT10" in name and is_survivor(sp_dict, min_trades=5):
            bpd = 1 if "_D1_" in name else 6
            tb = d1_bars if bpd == 1 else h4_bars
            res3 = run_crypto4_rotation(
                tb["BTCUSD"], tb["ETHUSD"], specs["BTCUSD"], specs["ETHUSD"],
                bars_per_day=bpd, cost_mult=3.0,
            )
            cost3x_rows.append((f"{name}_3xCost", res3[name]))

    # Build report
    report: list[str] = [
        "# Crypto MT5 5-Year Quantitative Research Lab (`BTCUSD` & `ETHUSD`)",
        "",
        "## Experimental Setup",
        (
            "- **Data**: `data/BTCUSD_M1.csv` & `data/ETHUSD_M1.csv` "
            "(24/7 MT5 CFD feeds, ~5 years: 2021-11-26 to 2026-11-27)."
        ),
        f"  - `H4`: {len(h4_bars['BTCUSD'])} bars | `D1`: {len(d1_bars['BTCUSD'])} bars.",
        "- **Strict Chronological Split** (NO HOLDOUT tuning):",
        "  - `IS`: `< 2024-01-01`",
        "  - `VALID`: `2024-01-01 .. 2025-06-30`",
        "  - `HOLDOUT`: `>= 2025-07-01`",
        "- **MT5 CFD Cost Model**:",
        "  - Actual bar median spread + `15%` slippage (`spread_px * 1.15`).",
        (
            "  - Exact MT5 `% p.a.` overnight swap: "
            "`-8.0%` p.a. long, `-4.0%` p.a. short (`365` days/year)."
        ),
        (
            "- **CAGR / MaxDD% Convention for Trade Strategies**: `1%` equity risk per `1R` "
            "(`RISK_PER_TRADE = 0.01`); `Sharpe` is annualized (`365` for D1, `2190` for H4) "
            "from bar-level realized equity returns."
        ),
        "",
        "---",
        "",
        (
            "## 1. Crypto-1: Causal Adaptive-R Kalman Pair "
            "(`BTCUSD ~ ETHUSD`, `alpha=0.10`, `|z_t|>2.0`)"
        ),
        (
            "Pair trades use equal-ATR-risk legs (`0.5` BTC + `0.5` ETH) with "
            "`SL=2.0 ATR14`, `Trail=2.0 ATR14`, `MaxHold=12` bars (`48h`) on H4 "
            "and `10` bars (`10d`) on D1."
        ),
        "",
        *format_metrics_table(c1_rows, expr_label="ExpR"),
        "",
        "---",
        "",
        "## 2. Crypto-2: Weekend (`Sat-Sun`) vs Weekday (`Mon-Fri`) Regime Physics (`H4`)",
        (
            "Compares `Donch20` breakout and `|z20| > 1.5` mean-reversion "
            "(`SL=2.0 ATR14`, `Trail=2.0 ATR14`, `MaxHold=72h`) gated by entry day."
        ),
        "",
        *format_metrics_table(c2_rows, expr_label="ExpR"),
        "",
        "---",
        "",
        (
            "## 3. Crypto-3: Wide-ATR Trend (`Donch20` & `Donch48`) with "
            "`ATR14/ATR96 < 0.85` Compression (`D1` & `H4`)"
        ),
        "`SL=2.0 ATR14`, `Trail=2.0 ATR14`, `MaxHold=10d (D1) / 72h (H4)`.",
        "",
        *format_metrics_table(c3_rows, expr_label="ExpR"),
        "",
        "---",
        "",
        "## 4. Crypto-4: `BTC` vs `ETH` Relative Momentum Rotation + Cash Filter (`D1` & `H4`)",
        (
            "Holds stronger of `BTCUSD` or `ETHUSD` by `20d` vol-normalized momentum "
            "at `10%` vol target (`1.0x` cap) ONLY when `mom_20d > 0`, else `100%` cash. "
            "`bps/bar` shows mean net bps/bar; `N` shows rebalance events."
        ),
        "",
        *format_metrics_table(c4_rows, expr_label="bps/bar"),
        "",
        "---",
        "",
        "## 5. 3x Execution Cost Stress Test (IS + VALID Survivors)",
    ]

    if cost3x_rows:
        report.extend(["", *format_metrics_table(cost3x_rows, expr_label="ExpR/bps")])
    else:
        report.append("- No strategy passed both `IS` and `VALID` positive-performance criteria.")

    report.extend(["", "---", "", "## Diagnosis & Next Methodology/Hypothesis", ""])
    REPORT_PATH.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"Saved report to {REPORT_PATH}")


if __name__ == "__main__":
    main()
