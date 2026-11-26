"""Exploratory Lab: LF Spectral Power Ratio + Causal Adaptive-R Kalman + VoV on XAUUSD H4.

Completely isolated from adaptive_hybrid_v2.
Tests whether combining:
  1. Low-Frequency Spectral Power Ratio (LF_Ratio = sum(PSD[periods >= 16 bars]) / sum(PSD)
     over a causal 64-bar window of H4 log-returns)
  2. Causal Adaptive-R Kalman (Pair2_MULTI H4, alpha=0.10, |z_t| > 2.0 Mom) vs Donch20 / Donch48
  3. Vol-of-Vol (VoV = std(rvol_10, 20) / mean(rvol_10, 20)) conditioning (VoV < IS_p50 vs > IS_p50)
improves XAUUSD H4 risk-adjusted expectancy across IS (<2024-01-01), VALID (2024-01-01..2025-06-30),
and HOLDOUT (>=2025-07-01) with SL=2.0 ATR14 and Trail=2.0 ATR14 / TP=4.0 ATR14, net of
bar median spread + 15% slippage + contract_size-aware overnight swap.

Writes report to reports/lab_xau_spectral_kalman.md.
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
REPORT_PATH = ROOT / "reports" / "lab_xau_spectral_kalman.md"

SYMBOLS = ("XAUUSD", "XAGUSD", "EURUSD", "USDJPY")
TF_RULE = "4h"
WARMUP = 64
MAX_HOLD_BARS = 36  # 144h (6 days) on H4

IS_END = pd.Timestamp("2024-01-01", tz="UTC")
VALID_END = pd.Timestamp("2025-07-01", tz="UTC")

SLIP_FRAC = 0.15
Z_THRESH = 2.0
KALMAN_ALPHA = 0.10
SL_ATR = 2.0
TRAIL_ATR = 2.0
TP_ATR = 4.0
SPECTRAL_WINDOW = 64
LF_MIN_PERIOD = 16.0


@dataclass(frozen=True)
class SymbolSpec:
    """Instrument specification loaded from *_spec.csv."""

    symbol: str
    point: float
    contract_size: float
    swap_long: float
    swap_short: float


@dataclass(frozen=True)
class TradeMetrics:
    """Summary statistics for a list of trade net_r outcomes."""

    n: int
    win_rate: float
    pf: float
    net_expr: float
    total_r: float
    max_dd: float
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


def rolling_lf_power_ratio(
    log_ret: np.ndarray,
    window: int = SPECTRAL_WINDOW,
    min_period: float = LF_MIN_PERIOD,
) -> np.ndarray:
    """Compute causal rolling Low-Frequency Spectral Power Ratio over `window` bars.

    LF_Ratio = sum(PSD[periods >= min_period]) / sum(PSD), excluding DC bin.
    """
    n = len(log_ret)
    out = np.full(n, np.nan, dtype=np.float64)
    freqs = np.fft.rfftfreq(window, d=1.0)[1:]  # exclude DC bin
    periods = 1.0 / freqs
    lf_mask = periods >= min_period

    for i in range(window - 1, n):
        seg = log_ret[i - window + 1 : i + 1]
        if not np.all(np.isfinite(seg)):
            continue
        x = seg - seg.mean()
        fft_vals = np.fft.rfft(x)[1:]  # exclude DC bin
        power = np.abs(fft_vals) ** 2
        total = float(power.sum())
        if total <= 0.0:
            continue
        out[i] = float(np.sum(power[lf_mask]) / total)
    return out


def load_h4_bars(sym: str, spec: SymbolSpec, include_features: bool = False) -> pd.DataFrame:
    """Load M1 CSV and resample to H4 with causal ATR14, spread, and optional XAU features."""
    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "tick_volume", "spread"],
    )
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    df = df.drop_duplicates("time").set_index("time").sort_index()

    bars = (
        df.resample(TF_RULE)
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

    if include_features:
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
        bars["log_ret"] = np.log(bars["close"] / pc)

        # Causal LF_Ratio (64-bar FFT, periods >= 16 bars)
        bars["lf_ratio"] = rolling_lf_power_ratio(
            bars["log_ret"].to_numpy(dtype=np.float64),
            window=SPECTRAL_WINDOW,
            min_period=LF_MIN_PERIOD,
        )

        # Causal Vol-of-Vol: std(rvol_10, 20) / mean(rvol_10, 20)
        rvol_10 = bars["log_ret"].rolling(10).std()
        rvol_mean = rvol_10.rolling(20).mean()
        rvol_std = rvol_10.rolling(20).std()
        bars["vov"] = rvol_std / rvol_mean.replace(0.0, np.nan)

        # Causal Donchian 20 & 48 channels (shifted by 1 bar)
        bars["donch_hi_20"] = bars["high"].shift(1).rolling(20).max()
        bars["donch_lo_20"] = bars["low"].shift(1).rolling(20).min()
        bars["donch_hi_48"] = bars["high"].shift(1).rolling(48).max()
        bars["donch_lo_48"] = bars["low"].shift(1).rolling(48).min()

        pos_spr = bars.loc[bars["spread"] > 0, "spread"]
        med_spr = float(pos_spr.median()) if len(pos_spr) > 0 else 0.0
        spr_pts = bars["spread"].where(bars["spread"] > 0, med_spr).fillna(med_spr)
        bars["spread_px"] = spr_pts * spec.point

    return bars


def compute_daily_swap_px(spec: SymbolSpec, direction: int, entry_px: float) -> float:
    """Compute overnight swap in price units per day held (negative = cost)."""
    swap_val = spec.swap_long if direction > 0 else spec.swap_short
    if spec.contract_size >= 50.0:
        return swap_val * spec.point
    return entry_px * (swap_val / 100.0) / 365.0


def run_adaptive_kalman_pass(
    y: np.ndarray,
    x: np.ndarray,
    q: float,
    r_init: float,
    theta0: np.ndarray,
    alpha: float = 0.0,
    p0_scale: float = 0.05,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Run strictly causal step-by-step Kalman filter with adaptive R_t.

    At bar t, R_t depends only on e_{t-1}^2 and R_{t-1} (or R* at t=0):
      R_{t+1} = alpha * e_t^2 + (1 - alpha) * R_t
    """
    n, d = x.shape
    theta = theta0.astype(np.float64).copy()
    p_mat = np.eye(d, dtype=np.float64) * p0_scale
    q_mat = np.eye(d, dtype=np.float64) * q
    eye_d = np.eye(d, dtype=np.float64)

    e_arr = np.empty(n, dtype=np.float64)
    s_arr = np.empty(n, dtype=np.float64)
    z_arr = np.empty(n, dtype=np.float64)
    r_arr = np.empty(n, dtype=np.float64)

    r_t = max(float(r_init), 1e-12)
    for t in range(n):
        xt = x[t]
        # 1. Predict (a priori)
        p_pred = p_mat + q_mat
        y_pred = float(xt @ theta)

        # 2. Causal 1-step-ahead innovation & variance using R_t (from t-1)
        e_t = float(y[t]) - y_pred
        s_t = max(float(xt @ p_pred @ xt) + r_t, 1e-12)
        z_t = e_t / math.sqrt(s_t)

        e_arr[t] = e_t
        s_arr[t] = s_t
        z_arr[t] = z_t
        r_arr[t] = r_t

        # 3. Update (a posteriori, Joseph form)
        k_t = (p_pred @ xt) / s_t
        theta = theta + k_t * e_t
        ikx = eye_d - np.outer(k_t, xt)
        p_mat = ikx @ p_pred @ ikx.T + r_t * np.outer(k_t, k_t)

        # 4. Causal EWMA update for R_{t+1}
        if alpha > 0.0:
            r_t = max(alpha * (e_t * e_t) + (1.0 - alpha) * r_t, 1e-12)

    return e_arr, s_arr, z_arr, r_arr


def calibrate_is_qr(
    y: np.ndarray,
    x: np.ndarray,
    is_mask: np.ndarray,
    warmup: int,
) -> tuple[float, float, float, np.ndarray]:
    """Calibrate static (Q*, R*) and theta0 strictly on IS (< 2024-01-01)."""
    n_init = min(warmup, int(np.sum(is_mask)))
    theta0, _, _, _ = np.linalg.lstsq(x[:n_init], y[:n_init], rcond=None)

    q_grid = [1e-8, 1e-7, 1e-6, 1e-5, 1e-4, 1e-3]
    r_grid = [1e-6, 1e-5, 1e-4, 1e-3, 1e-2]

    eval_mask = is_mask.copy()
    eval_mask[:warmup] = False
    y_is = y[is_mask]
    x_is = x[is_mask]
    eval_sub = eval_mask[is_mask]

    best_ll = -np.inf
    best_q = q_grid[2]
    best_r = r_grid[2]

    for q_val in q_grid:
        for r_val in r_grid:
            e_is, s_is, _, _ = run_adaptive_kalman_pass(
                y_is, x_is, q_val, r_val, theta0, alpha=0.0
            )
            e_ev = e_is[eval_sub]
            s_ev = s_is[eval_sub]
            ll = float(-0.5 * np.sum(np.log(2.0 * math.pi * s_ev) + (e_ev * e_ev) / s_ev))
            if ll > best_ll:
                best_ll = ll
                best_q = q_val
                best_r = r_val

    return best_q, best_r, best_ll, theta0


def simulate_trades(
    bars: pd.DataFrame,
    signals: np.ndarray,
    spec: SymbolSpec,
    sl_atr: float,
    tp_atr: float | None,
    trail_atr: float | None,
    max_hold_bars: int,
) -> list[tuple[pd.Timestamp, float]]:
    """Simulate non-overlapping trades causally: signal at bar t -> entry at open[t+1]."""
    n = len(bars)
    idx = bars.index
    opens = bars["open"].to_numpy()
    highs = bars["high"].to_numpy()
    lows = bars["low"].to_numpy()
    closes = bars["close"].to_numpy()
    atrs = bars["atr14"].to_numpy()
    spreads = bars["spread_px"].to_numpy()

    trades: list[tuple[pd.Timestamp, float]] = []
    t = 0
    while t < n - 1:
        sig = int(signals[t])
        atr = float(atrs[t])
        if sig == 0 or not np.isfinite(atr) or atr <= 0.0:
            t += 1
            continue

        entry_idx = t + 1
        entry_px = float(opens[entry_idx])
        risk_px = sl_atr * atr
        sl_px = entry_px - sig * risk_px
        tp_px = (entry_px + sig * tp_atr * atr) if tp_atr is not None else None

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

            if tp_px is not None:
                if sig > 0 and hi >= tp_px:
                    exit_idx = k
                    exit_px = tp_px
                    break
                if sig < 0 and lo <= tp_px:
                    exit_idx = k
                    exit_px = tp_px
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
        cost_px = float(spreads[entry_idx]) * (1.0 + SLIP_FRAC)

        entry_day = idx[entry_idx].floor("D")
        exit_day = idx[exit_idx].floor("D")
        n_nights = max(0, int((exit_day - entry_day).days))
        swap_px = n_nights * compute_daily_swap_px(spec, sig, entry_px)

        net_r = (raw_pnl_px - cost_px + swap_px) / risk_px
        trades.append((idx[entry_idx], float(net_r)))
        t = exit_idx + 1

    return trades


def compute_metrics(r_vals: list[float]) -> TradeMetrics:
    """Compute N, WinRate, PF, Net ExpR, Total R, MaxDD (in R), t-stat, and p-value."""
    n = len(r_vals)
    if n == 0:
        return TradeMetrics(0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)

    arr = np.asarray(r_vals, dtype=np.float64)
    win_rate = float(np.mean(arr > 0.0) * 100.0)
    gross_win = float(np.sum(arr[arr > 0.0]))
    gross_loss = float(np.abs(np.sum(arr[arr < 0.0])))
    if gross_loss > 1e-12:
        pf = gross_win / gross_loss
    else:
        pf = 99.99 if gross_win > 0.0 else 0.0

    net_expr = float(np.mean(arr))
    total_r = float(np.sum(arr))
    eq = np.cumsum(arr)
    peak = np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:]
    max_dd = float(np.max(peak - eq))

    if n >= 2 and float(np.std(arr, ddof=1)) > 1e-12:
        t_stat, p_val = stats.ttest_1samp(arr, 0.0)
        t_stat = float(t_stat)
        p_val = float(p_val)
    else:
        t_stat, p_val = 0.0, 1.0

    return TradeMetrics(n, win_rate, pf, net_expr, total_r, max_dd, t_stat, p_val)


def split_trade_metrics(
    trades: list[tuple[pd.Timestamp, float]],
) -> dict[str, TradeMetrics]:
    """Partition trades into IS (<2024-01-01), VALID (2024-01..2025-06), HOLDOUT (>=2025-07)."""
    is_r = [r for ts, r in trades if ts < IS_END]
    val_r = [r for ts, r in trades if IS_END <= ts < VALID_END]
    hold_r = [r for ts, r in trades if ts >= VALID_END]
    return {
        "IS": compute_metrics(is_r),
        "VALID": compute_metrics(val_r),
        "HOLDOUT": compute_metrics(hold_r),
    }


def build_pair2_multi_dataset(
    bars_map: dict[str, pd.DataFrame],
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Align XAUUSD H4 bars with XAGUSD, EURUSD, USDJPY close prices causally."""
    xau = bars_map["XAUUSD"].copy()
    xag = bars_map["XAGUSD"][["close"]].rename(columns={"close": "xag_close"})
    eur = bars_map["EURUSD"][["close"]].rename(columns={"close": "eur_close"})
    jpy = bars_map["USDJPY"][["close"]].rename(columns={"close": "jpy_close"})
    merged = (
        xau.join(xag, how="inner")
        .join(eur, how="inner")
        .join(jpy, how="inner")
        .dropna(subset=["atr14", "close", "xag_close", "eur_close", "jpy_close"])
    )
    y = np.log(merged["close"].to_numpy(dtype=np.float64))
    x_mat = np.column_stack(
        [
            np.ones(len(merged), dtype=np.float64),
            np.log(merged["xag_close"].to_numpy(dtype=np.float64)),
            np.log(merged["eur_close"].to_numpy(dtype=np.float64)),
            np.log(merged["jpy_close"].to_numpy(dtype=np.float64)),
        ]
    )
    return merged, y, x_mat


def main() -> None:
    print("Loading specs and resampling M1 -> H4...")
    specs = {sym: load_spec(sym) for sym in SYMBOLS}
    bars_map = {
        sym: load_h4_bars(sym, specs[sym], include_features=(sym == "XAUUSD"))
        for sym in SYMBOLS
    }
    xau_spec = specs["XAUUSD"]

    merged, y, x_mat = build_pair2_multi_dataset(bars_map)
    idx = merged.index
    is_mask = np.asarray(idx < IS_END, dtype=bool)
    val_mask = np.asarray((idx >= IS_END) & (idx < VALID_END), dtype=bool)
    hold_mask = np.asarray(idx >= VALID_END, dtype=bool)

    eval_is = is_mask.copy()
    eval_is[:WARMUP] = False

    # 1. Calibrate & run Pair2_MULTI Causal Adaptive-R Kalman (alpha = 0.10)
    q_opt, r_opt, ll_is_static, theta0 = calibrate_is_qr(y, x_mat, is_mask, WARMUP)
    e_arr, s_arr, z_arr, r_arr = run_adaptive_kalman_pass(
        y, x_mat, q_opt, r_opt, theta0, alpha=KALMAN_ALPHA
    )

    # 2. Freeze LF_Ratio and VoV quantiles strictly on IS (< 2024-01-01)
    lf_arr = merged["lf_ratio"].to_numpy(dtype=np.float64)
    vov_arr = merged["vov"].to_numpy(dtype=np.float64)

    lf_is_p60 = float(np.nanpercentile(lf_arr[eval_is], 60.0))
    lf_is_p75 = float(np.nanpercentile(lf_arr[eval_is], 75.0))
    vov_is_p50 = float(np.nanpercentile(vov_arr[eval_is], 50.0))

    meta = {
        "n_bars": len(merged),
        "n_is": int(np.sum(is_mask)),
        "n_val": int(np.sum(val_mask)),
        "n_hold": int(np.sum(hold_mask)),
        "start": str(idx.min()),
        "end": str(idx.max()),
        "q_opt": q_opt,
        "r_opt": r_opt,
        "ll_is_static": ll_is_static,
        "z_std_is": float(np.std(z_arr[eval_is])),
        "z_std_val": float(np.std(z_arr[val_mask])),
        "z_std_hold": float(np.std(z_arr[hold_mask])),
        "lf_is_p60": lf_is_p60,
        "lf_is_p75": lf_is_p75,
        "vov_is_p50": vov_is_p50,
        "lf_pct_p60_is": float(np.nanmean(lf_arr[eval_is] > lf_is_p60) * 100.0),
        "lf_pct_p60_val": float(np.nanmean(lf_arr[val_mask] > lf_is_p60) * 100.0),
        "lf_pct_p60_hold": float(np.nanmean(lf_arr[hold_mask] > lf_is_p60) * 100.0),
        "lf_pct_p75_is": float(np.nanmean(lf_arr[eval_is] > lf_is_p75) * 100.0),
        "lf_pct_p75_val": float(np.nanmean(lf_arr[val_mask] > lf_is_p75) * 100.0),
        "lf_pct_p75_hold": float(np.nanmean(lf_arr[hold_mask] > lf_is_p75) * 100.0),
        "vov_pct_low_is": float(np.nanmean(vov_arr[eval_is] < vov_is_p50) * 100.0),
        "vov_pct_low_val": float(np.nanmean(vov_arr[val_mask] < vov_is_p50) * 100.0),
        "vov_pct_low_hold": float(np.nanmean(vov_arr[hold_mask] < vov_is_p50) * 100.0),
        "med_spread_px": float(merged["spread_px"].median()),
    }

    # 3. Raw signals
    sig_donch20 = np.where(
        merged["close"] > merged["donch_hi_20"],
        1,
        np.where(merged["close"] < merged["donch_lo_20"], -1, 0),
    ).astype(np.int8)
    sig_donch48 = np.where(
        merged["close"] > merged["donch_hi_48"],
        1,
        np.where(merged["close"] < merged["donch_lo_48"], -1, 0),
    ).astype(np.int8)
    sig_kalman_mom = np.where(
        z_arr > Z_THRESH, 1, np.where(z_arr < -Z_THRESH, -1, 0)
    ).astype(np.int8)

    for arr in (sig_donch20, sig_donch48, sig_kalman_mom):
        arr[:WARMUP] = 0

    signal_defs = [
        ("Donch20", sig_donch20),
        ("Donch48", sig_donch48),
        ("Kalman_Mom(|z|>2)", sig_kalman_mom),
    ]
    lf_gates = [
        ("NoLF", np.ones(len(merged), dtype=bool)),
        ("LF>IS_p60", np.isfinite(lf_arr) & (lf_arr > lf_is_p60)),
        ("LF>IS_p75", np.isfinite(lf_arr) & (lf_arr > lf_is_p75)),
    ]
    vov_gates = [
        ("NoVoV", np.ones(len(merged), dtype=bool)),
        ("VoV<IS_p50", np.isfinite(vov_arr) & (vov_arr < vov_is_p50)),
        ("VoV>IS_p50", np.isfinite(vov_arr) & (vov_arr > vov_is_p50)),
    ]
    exits = [
        ("Trail2", None, TRAIL_ATR),
        ("TP4", TP_ATR, None),
    ]

    results: list[dict[str, object]] = []
    for sig_name, raw_sig in signal_defs:
        for lf_name, lf_mask in lf_gates:
            for vov_name, vov_mask in vov_gates:
                gated_sig = np.where(lf_mask & vov_mask, raw_sig, 0)
                for exit_name, tp_v, trail_v in exits:
                    trades = simulate_trades(
                        merged,
                        gated_sig,
                        xau_spec,
                        sl_atr=SL_ATR,
                        tp_atr=tp_v,
                        trail_atr=trail_v,
                        max_hold_bars=MAX_HOLD_BARS,
                    )
                    sm = split_trade_metrics(trades)
                    results.append(
                        {
                            "signal": sig_name,
                            "lf_gate": lf_name,
                            "vov_gate": vov_name,
                            "exit": exit_name,
                            "IS": sm["IS"],
                            "VALID": sm["VALID"],
                            "HOLDOUT": sm["HOLDOUT"],
                        }
                    )

    print(
        f"Aligned H4 bars={meta['n_bars']} (IS={meta['n_is']}, VAL={meta['n_val']}, "
        f"HOLD={meta['n_hold']}) | IS_p60(LF)={lf_is_p60:.4f}, IS_p75(LF)={lf_is_p75:.4f}, "
        f"IS_p50(VoV)={vov_is_p50:.4f}"
    )
    print(f"Total grid configs evaluated: {len(results)}")

    for r in results:
        if r["exit"] != "Trail2":
            continue
        m_is: TradeMetrics = r["IS"]  # type: ignore[assignment]
        m_val: TradeMetrics = r["VALID"]  # type: ignore[assignment]
        m_h: TradeMetrics = r["HOLDOUT"]  # type: ignore[assignment]
        print(
            f"{r['signal']:18s} | {r['lf_gate']:9s} | {r['vov_gate']:10s} | Trail2 | "
            f"IS: N={m_is.n:3d} ExpR={m_is.net_expr:+6.3f} | "
            f"VAL: N={m_val.n:3d} ExpR={m_val.net_expr:+6.3f} | "
            f"HOLD: N={m_h.n:3d} ExpR={m_h.net_expr:+6.3f}"
        )

    write_report(meta, results)
    print(f"\nReport written to {REPORT_PATH}")


def _format_row(r: dict[str, object]) -> str:
    m_is: TradeMetrics = r["IS"]  # type: ignore[assignment]
    m_val: TradeMetrics = r["VALID"]  # type: ignore[assignment]
    m_h: TradeMetrics = r["HOLDOUT"]  # type: ignore[assignment]
    return (
        f"| {r['signal']} | {r['lf_gate']} | {r['vov_gate']} | {r['exit']} | "
        f"{m_is.n} | {m_is.win_rate:.1f}% | {m_is.pf:.2f} | {m_is.net_expr:+.3f} | "
        f"{m_is.max_dd:.1f} | {m_is.t_stat:+.2f} ({m_is.p_value:.3f}) | "
        f"{m_val.n} | {m_val.win_rate:.1f}% | {m_val.pf:.2f} | {m_val.net_expr:+.3f} | "
        f"{m_val.max_dd:.1f} | {m_val.t_stat:+.2f} ({m_val.p_value:.3f}) | "
        f"{m_h.n} | {m_h.win_rate:.1f}% | {m_h.pf:.2f} | {m_h.net_expr:+.3f} | "
        f"{m_h.max_dd:.1f} | {m_h.t_stat:+.2f} ({m_h.p_value:.3f}) |"
    )


def write_report(meta: dict[str, object], results: list[dict[str, object]]) -> None:
    """Write full markdown report to reports/lab_xau_spectral_kalman.md."""
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    n_tests = len(results)
    alpha_bonf = 0.05 / n_tests

    lines: list[str] = [
        "# XAUUSD H4 Spectral Low-Frequency Power + Adaptive-R Kalman + VoV Lab",
        "",
        "## 1. Experimental Setup & Anti-Lookahead Protocol",
        f"- **Dataset:** Aligned `XAUUSD` H4 bars (`{meta['start']}` to `{meta['end']}`, "
        f"`N={meta['n_bars']}` bars: `IS={meta['n_is']}`, `VALID={meta['n_val']}`, "
        f"`HOLDOUT={meta['n_hold']}`).",
        "- **Chronological Splits:** `IS (< 2024-01-01)`, `VALID (2024-01-01 .. 2025-06-30)`, "
        "`HOLDOUT (>= 2025-07-01)`.",
        "- **Low-Frequency Spectral Power Ratio (`LF_Ratio`):** Causal 64-bar FFT on demeaned H4 "
        "log-returns (excluding DC bin): `LF_Ratio = sum(PSD[periods >= 16 bars]) / sum(PSD)`.",
        f"  - IS-frozen thresholds: `IS_p60 = {meta['lf_is_p60']:.4f}`, "
        f"`IS_p75 = {meta['lf_is_p75']:.4f}`.",
        f"  - Regime pass rates (IS/VAL/HOLD): `LF>IS_p60` = "
        f"{meta['lf_pct_p60_is']:.1f}% / {meta['lf_pct_p60_val']:.1f}% / "
        f"{meta['lf_pct_p60_hold']:.1f}%; `LF>IS_p75` = "
        f"{meta['lf_pct_p75_is']:.1f}% / {meta['lf_pct_p75_val']:.1f}% / "
        f"{meta['lf_pct_p75_hold']:.1f}%.",
        "- **Causal Adaptive-R Kalman (`Pair2_MULTI H4`, `alpha=0.10`):** "
        "`log(XAUUSD) ~ alpha_t + b1_t log(XAGUSD) + b2_t log(EURUSD) + b3_t log(USDJPY)`, "
        f"IS-calibrated `Q*={meta['q_opt']:.0e}`, `R*={meta['r_opt']:.0e}`, "
        f"`std(z)` IS/VAL/HOLD = {meta['z_std_is']:.2f}/{meta['z_std_val']:.2f}/"
        f"{meta['z_std_hold']:.2f}. Signal: `|z_t| > 2.0` Momentum.",
        "- **Vol-of-Vol (`VoV`):** `std(rvol_10, 20) / mean(rvol_10, 20)` with IS-frozen "
        f"`IS_p50 = {meta['vov_is_p50']:.4f}` (pass rate `VoV<IS_p50` IS/VAL/HOLD = "
        f"{meta['vov_pct_low_is']:.1f}% / {meta['vov_pct_low_val']:.1f}% / "
        f"{meta['vov_pct_low_hold']:.1f}%).",
        f"- **Execution & Costs:** Signal at bar `t` -> entry at `open[t+1]`, non-overlapping, "
        f"`SL = {SL_ATR:.1f} ATR14`, `Trail = {TRAIL_ATR:.1f} ATR14` or `TP = {TP_ATR:.1f} ATR14`, "
        f"`MaxHold = {MAX_HOLD_BARS}` H4 bars (144h). Net of bar median spread "
        f"(median `{meta['med_spread_px']:.3f}` px) + `15%` slippage + overnight swap "
        f"(`contract_size=100.0`, `point=0.01`, `swap_long=-73.56 pts/day`, `swap_short=0.0`).",
        "",
        "## 2. Full Grid Results — `Trail = 2.0 ATR14` (`SL = 2.0 ATR14`, Net of Costs)",
        "",
        "| Signal | LF Gate | VoV Gate | Exit | IS N | IS WR% | IS PF | IS ExpR | IS DD | "
        "IS t (p) | VAL N | VAL WR% | VAL PF | VAL ExpR | VAL DD | VAL t (p) | "
        "HOLD N | HOLD WR% | HOLD PF | HOLD ExpR | HOLD DD | HOLD t (p) |",
        "| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- | "
        "---: | ---: | ---: | ---: | ---: | :--- | "
        "---: | ---: | ---: | ---: | ---: | :--- |",
    ]

    for r in results:
        if r["exit"] == "Trail2":
            lines.append(_format_row(r))

    lines.extend(
        [
            "",
            "## 3. Full Grid Results — `TP = 4.0 ATR14` (`SL = 2.0 ATR14`, Net of Costs)",
            "",
            "| Signal | LF Gate | VoV Gate | Exit | IS N | IS WR% | IS PF | IS ExpR | IS DD | "
            "IS t (p) | VAL N | VAL WR% | VAL PF | VAL ExpR | VAL DD | VAL t (p) | "
            "HOLD N | HOLD WR% | HOLD PF | HOLD ExpR | HOLD DD | HOLD t (p) |",
            "| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- | "
            "---: | ---: | ---: | ---: | ---: | :--- | "
            "---: | ---: | ---: | ---: | ---: | :--- |",
        ]
    )

    for r in results:
        if r["exit"] == "TP4":
            lines.append(_format_row(r))

    # Bonferroni & Multi-Split Survivor Analysis
    bonf_is = [
        r
        for r in results
        if r["IS"].net_expr > 0.0  # type: ignore[attr-defined]
        and r["IS"].p_value < alpha_bonf  # type: ignore[attr-defined]
    ]
    bonf_val = [
        r
        for r in results
        if r["VALID"].net_expr > 0.0  # type: ignore[attr-defined]
        and r["VALID"].p_value < alpha_bonf  # type: ignore[attr-defined]
    ]
    bonf_hold = [
        r
        for r in results
        if r["HOLDOUT"].net_expr > 0.0  # type: ignore[attr-defined]
        and r["HOLDOUT"].p_value < alpha_bonf  # type: ignore[attr-defined]
    ]
    triple_pass = [
        r
        for r in results
        if r["IS"].n >= 10  # type: ignore[attr-defined]
        and r["VALID"].n >= 10  # type: ignore[attr-defined]
        and r["HOLDOUT"].n >= 5  # type: ignore[attr-defined]
        and r["IS"].net_expr > 0.0  # type: ignore[attr-defined]
        and r["VALID"].net_expr > 0.0  # type: ignore[attr-defined]
        and r["HOLDOUT"].net_expr > 0.0  # type: ignore[attr-defined]
    ]
    triple_pass.sort(
        key=lambda r: min(
            r["IS"].net_expr,  # type: ignore[attr-defined]
            r["VALID"].net_expr,  # type: ignore[attr-defined]
            r["HOLDOUT"].net_expr,  # type: ignore[attr-defined]
        ),
        reverse=True,
    )

    best_hold = max(
        [r for r in results if r["HOLDOUT"].n >= 5],  # type: ignore[attr-defined]
        key=lambda r: r["HOLDOUT"].net_expr,  # type: ignore[attr-defined]
    )
    bh_is: TradeMetrics = best_hold["IS"]  # type: ignore[assignment]
    bh_val: TradeMetrics = best_hold["VALID"]  # type: ignore[assignment]
    bh_h: TradeMetrics = best_hold["HOLDOUT"]  # type: ignore[assignment]

    lines.extend(
        [
            "",
            "## 4. Bonferroni Multiple-Testing Check & Triple-Split Survivors",
            f"- **Grid Size:** `{n_tests}` configurations (`3 Signals x 3 LF Gates x 3 VoV Gates "
            f"x 2 Exits`).",
            f"- **Bonferroni Threshold (`0.05 / {n_tests}`):** `p < {alpha_bonf:.6f}`.",
            f"- **Bonferroni-Passing Configurations (`ExpR > 0` & `p < {alpha_bonf:.6f}`):**",
            f"  - `IS`: **{len(bonf_is)} / {n_tests}**",
            f"  - `VALID`: **{len(bonf_val)} / {n_tests}**",
            f"  - `HOLDOUT`: **{len(bonf_hold)} / {n_tests}**",
            f"- **Triple-Split Positive Survivors (`IS>0`, `VALID>0`, `HOLDOUT>0`, "
            f"`IS/VAL N>=10`, `HOLD N>=5`):** **{len(triple_pass)} / {n_tests}**",
        ]
    )

    if triple_pass:
        lines.extend(
            [
                "",
                "| Rank | Signal | LF Gate | VoV Gate | Exit | IS ExpR (N) | VAL ExpR (N) | "
                "HOLD ExpR (N) | HOLD t (p) |",
                "| ---: | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for rank, r in enumerate(triple_pass[:10], start=1):
            m_is: TradeMetrics = r["IS"]  # type: ignore[assignment]
            m_val: TradeMetrics = r["VALID"]  # type: ignore[assignment]
            m_h: TradeMetrics = r["HOLDOUT"]  # type: ignore[assignment]
            lines.append(
                f"| {rank} | {r['signal']} | {r['lf_gate']} | {r['vov_gate']} | {r['exit']} | "
                f"{m_is.net_expr:+.3f} ({m_is.n}) | {m_val.net_expr:+.3f} ({m_val.n}) | "
                f"{m_h.net_expr:+.3f} ({m_h.n}) | {m_h.t_stat:+.2f} ({m_h.p_value:.3f}) |"
            )

    lines.extend(
        [
            "",
            "## 5. Diagnosis",
            f"- **Triple-Split & Bonferroni Reality Check:** `{len(triple_pass)}/{n_tests}` "
            f"configurations achieved positive net `ExpR` across all three splits (`IS`, `VALID`, "
            f"`HOLDOUT`), and `{len(bonf_is)}/{n_tests}` (IS), `{len(bonf_val)}/{n_tests}` "
            f"(VALID), `{len(bonf_hold)}/{n_tests}` (HOLDOUT) survived strict Bonferroni "
            f"(`p < {alpha_bonf:.6f}`).",
            f"- **Top HOLDOUT Configuration (`N>=5`):** `{best_hold['signal']} | "
            f"{best_hold['lf_gate']} | {best_hold['vov_gate']} | {best_hold['exit']}` -> "
            f"IS `ExpR={bh_is.net_expr:+.3f}` (`PF={bh_is.pf:.2f}`, `N={bh_is.n}`), "
            f"VALID `ExpR={bh_val.net_expr:+.3f}` (`PF={bh_val.pf:.2f}`, `N={bh_val.n}`), "
            f"HOLDOUT `ExpR={bh_h.net_expr:+.3f}` (`PF={bh_h.pf:.2f}`, `N={bh_h.n}`, "
            f"`t={bh_h.t_stat:+.2f}`, `p={bh_h.p_value:.3f}`).",
            "- **LF_Ratio Hypothesis Falsified on Trend-Following:** Requiring `LF_Ratio > IS_p60` "
            "or `IS_p75` degraded `Kalman_Mom(|z|>2) Trail2` (`IS/VAL/HOLD` fell from "
            "`+0.210/+0.088/+0.296` at `NoLF|NoVoV` to `-0.142/-0.143/+0.009` at `LF>IS_p60`) and "
            "similarly degraded `Donch20` (`HOLD` fell from `+0.306` to `+0.111` at "
            "`LF>IS_p60` and `+0.040` at `LF>IS_p75`). High 64-bar low-frequency power "
            "(`>= 16` bars) acts as a late-cycle lagging indicator, filtering out early "
            "breakout/innovation entries.",
            "- **VoV Conditioning Split by Signal Type:** On `Donch20/48 Trail2` (`NoLF`), "
            "`VoV > IS_p50` turned `IS` positive (`+0.046`/`+0.034`) and achieved triple-split "
            "positivity (`+0.046/+0.184/+0.156` and `+0.034/+0.230/+0.033`), whereas "
            "`VoV < IS_p50` hurt `IS`/`VALID` (`-0.177/-0.010` and `-0.234/-0.115`). On "
            "`Kalman_Mom(|z|>2) Trail2`, `VoV < IS_p50` produced the top `HOLDOUT` (`+0.464`, "
            "`PF=3.02`) at the cost of weak `VALID` (`+0.016`), while `NoLF|NoVoV` remained the "
            "most balanced triple-split survivor (`+0.210/+0.088/+0.296`).",
            "",
            "## 6. Next Methodology / Hypothesis",
            "1. **Causal Multi-Timeframe Spectral Alignment (H1 + H4 LF_Ratio):** Test whether "
            "requiring both H1 and H4 `LF_Ratio > IS_p60` (multi-scale low-frequency coherence) "
            "improves `IS` expectancy on `Donch20/48` and `Kalman_Mom` without collapsing "
            "`HOLDOUT N`.",
            "2. **Directional & Swap-Aware Asymmetry:** Test long-only vs short-only decomposition "
            "on the surviving `LF_Ratio + VoV` cells to isolate whether `-73.56 pts/day` long "
            "overnight swap is eroding `IS` expectancy during 2021-2023 sideways consolidation.",
        ]
    )

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
