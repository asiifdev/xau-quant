"""Causal Kalman Filter Cointegration & Residual Innovation Lab for XAUUSD.

Models XAUUSD log-price against exogenous FX/commodity factors using a strictly
causal 1-step-ahead Kalman filter (random-walk state transition, Q/R calibrated
via marginal log-likelihood on IS only):
  - Pair 1 (H1, H4, D1): log(XAUUSD) ~ alpha_t + beta_t * log(XAGUSD)
  - Pair 2 (H1, H4, D1): log(XAUUSD) ~ alpha_t + b1_t * log(XAGUSD)
                                        + b2_t * log(EURUSD) + b3_t * log(USDJPY)
  - Pair 3 (D1 only):    log(XAUUSD) ~ alpha_t + beta_t * log(GC=F_{t-1})

Evaluates Mean-Reversion (fade |z_t| > 2.0) and Momentum/Breakout (follow |z_t| > 2.0)
with wide stops (SL = 2.0 ATR14, TP = 4.0 ATR14 or Trail = 2.0 ATR14, MaxHold = 48h),
net of actual bar spread + 15% slippage + contract_size-aware overnight swap across:
  - IS:      < 2024-01-01
  - VALID:   2024-01-01 .. 2025-06-30
  - HOLDOUT: >= 2025-07-01

Writes report to reports/lab_xau_kalman.md.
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
EXO_DIR = DATA_DIR / "exogenous"
REPORT_PATH = ROOT / "reports" / "lab_xau_kalman.md"

SYMBOLS = ("XAUUSD", "XAGUSD", "EURUSD", "USDJPY")
TF_RULES: dict[str, tuple[str, int]] = {
    "H1": ("1h", 48),
    "H4": ("4h", 12),
    "D1": ("1D", 2),
}

IS_END = pd.Timestamp("2024-01-01", tz="UTC")
VALID_END = pd.Timestamp("2025-07-01", tz="UTC")

SLIP_FRAC = 0.15
Z_THRESH = 2.0
SL_ATR = 2.0
TP_ATR = 4.0
TRAIL_ATR = 2.0


@dataclass(frozen=True)
class SymbolSpec:
    """Instrument specification loaded from *_spec.csv."""

    symbol: str
    point: float
    contract_size: float
    swap_long: float
    swap_short: float


@dataclass(frozen=True)
class KalmanResult:
    """Outputs of a strictly causal Kalman filter pass."""

    e: np.ndarray
    s: np.ndarray
    z: np.ndarray
    beta_hist: np.ndarray
    log_lik_is: float
    q_opt: float
    r_opt: float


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


def load_resampled_bars(sym: str, spec: SymbolSpec) -> dict[str, pd.DataFrame]:
    """Load M1 CSV once and resample to H1, H4, and D1 with causal ATR14 and spread."""
    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "tick_volume", "spread"],
    )
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    df = df.drop_duplicates("time").set_index("time").sort_index()

    out: dict[str, pd.DataFrame] = {}
    for tf, (rule, _) in TF_RULES.items():
        bars = (
            df.resample(rule)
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

        pos_spr = bars.loc[bars["spread"] > 0, "spread"]
        med_spr = float(pos_spr.median()) if len(pos_spr) > 0 else 0.0
        spr_pts = bars["spread"].where(bars["spread"] > 0, med_spr).fillna(med_spr)
        bars["spread_px"] = spr_pts * spec.point
        out[tf] = bars
    return out


def load_gcf_daily() -> pd.DataFrame:
    """Load Yahoo Finance GC=F daily bars sorted by trade_date (UTC midnight)."""
    gcf = pd.read_parquet(EXO_DIR / "yahoo_GCF_1d.parquet")
    gcf["date_utc"] = pd.to_datetime(gcf["trade_date"], utc=True)
    gcf = gcf.drop_duplicates("date_utc").sort_values("date_utc").reset_index(drop=True)
    return gcf[["date_utc", "close"]].rename(columns={"close": "gcf_close"})


def compute_daily_swap_px(spec: SymbolSpec, direction: int, entry_px: float) -> float:
    """Compute overnight swap in price units per day held (negative = cost)."""
    swap_val = spec.swap_long if direction > 0 else spec.swap_short
    if spec.contract_size >= 50.0:
        return swap_val * spec.point
    return entry_px * (swap_val / 100.0) / 365.0


def run_kalman_pass(
    y: np.ndarray,
    x: np.ndarray,
    q: float,
    r: float,
    theta0: np.ndarray,
    p0_scale: float = 0.05,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Run strictly causal step-by-step Kalman filter from t=0 to n-1.

    State transition: theta_t = theta_{t-1} + w_t,  w_t ~ N(0, Q), Q = q * I_d
    Observation:      y_t = x_t^T theta_t + v_t,    v_t ~ N(0, R), R = r
    """
    n, d = x.shape
    theta = theta0.astype(np.float64).copy()
    p_mat = np.eye(d, dtype=np.float64) * p0_scale
    q_mat = np.eye(d, dtype=np.float64) * q
    eye_d = np.eye(d, dtype=np.float64)

    e_arr = np.empty(n, dtype=np.float64)
    s_arr = np.empty(n, dtype=np.float64)
    z_arr = np.empty(n, dtype=np.float64)
    beta_hist = np.empty((n, d), dtype=np.float64)

    for t in range(n):
        xt = x[t]
        # 1. Predict (a priori)
        p_pred = p_mat + q_mat
        y_pred = float(xt @ theta)

        # 2. Causal 1-step-ahead innovation & variance
        e_t = float(y[t]) - y_pred
        s_t = float(xt @ p_pred @ xt) + r
        s_t = max(s_t, 1e-12)
        z_t = e_t / math.sqrt(s_t)

        e_arr[t] = e_t
        s_arr[t] = s_t
        z_arr[t] = z_t

        # 3. Update (a posteriori, Joseph form for numerical stability)
        k_t = (p_pred @ xt) / s_t
        theta = theta + k_t * e_t
        ikx = eye_d - np.outer(k_t, xt)
        p_mat = ikx @ p_pred @ ikx.T + r * np.outer(k_t, k_t)
        beta_hist[t] = theta

    return e_arr, s_arr, z_arr, beta_hist


def fit_kalman_is(
    y: np.ndarray,
    x: np.ndarray,
    is_mask: np.ndarray,
    warmup: int,
) -> KalmanResult:
    """Calibrate (Q, R) via marginal log-likelihood strictly on IS (< 2024-01-01)."""
    # Initial state theta0 estimated from the first `warmup` bars strictly inside IS
    n_init = min(warmup, int(np.sum(is_mask)))
    x_init = x[:n_init]
    y_init = y[:n_init]
    theta0, _, _, _ = np.linalg.lstsq(x_init, y_init, rcond=None)

    q_grid = [1e-8, 1e-7, 1e-6, 1e-5, 1e-4, 1e-3]
    r_grid = [1e-6, 1e-5, 1e-4, 1e-3, 1e-2]

    best_ll = -np.inf
    best_q = q_grid[2]
    best_r = r_grid[2]

    eval_mask = is_mask.copy()
    eval_mask[:warmup] = False

    y_is = y[is_mask]
    x_is = x[is_mask]
    eval_sub = eval_mask[is_mask]

    for q_val in q_grid:
        for r_val in r_grid:
            e_is, s_is, _, _ = run_kalman_pass(y_is, x_is, q_val, r_val, theta0)
            e_ev = e_is[eval_sub]
            s_ev = s_is[eval_sub]
            ll = float(-0.5 * np.sum(np.log(2.0 * math.pi * s_ev) + (e_ev * e_ev) / s_ev))
            if ll > best_ll:
                best_ll = ll
                best_q = q_val
                best_r = r_val

    # Run full causal pass with frozen IS-calibrated (best_q, best_r)
    e_all, s_all, z_all, beta_all = run_kalman_pass(y, x, best_q, best_r, theta0)
    return KalmanResult(
        e=e_all,
        s=s_all,
        z=z_all,
        beta_hist=beta_all,
        log_lik_is=best_ll,
        q_opt=best_q,
        r_opt=best_r,
    )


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

            # Conservative intra-bar check: SL checked before TP or trailing update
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


def build_pair_dataset(
    bars_map: dict[str, dict[str, pd.DataFrame]],
    gcf_df: pd.DataFrame,
    pair_name: str,
    tf: str,
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Align XAUUSD bars with factor close prices causally and return (bars, y, X)."""
    xau = bars_map["XAUUSD"][tf].copy()

    if pair_name == "Pair1_XAG":
        xag = bars_map["XAGUSD"][tf][["close"]].rename(columns={"close": "xag_close"})
        merged = xau.join(xag, how="inner").dropna(subset=["atr14", "close", "xag_close"])
        y = np.log(merged["close"].to_numpy(dtype=np.float64))
        x_mat = np.column_stack(
            [
                np.ones(len(merged), dtype=np.float64),
                np.log(merged["xag_close"].to_numpy(dtype=np.float64)),
            ]
        )
        return merged, y, x_mat

    if pair_name == "Pair2_MULTI":
        xag = bars_map["XAGUSD"][tf][["close"]].rename(columns={"close": "xag_close"})
        eur = bars_map["EURUSD"][tf][["close"]].rename(columns={"close": "eur_close"})
        jpy = bars_map["USDJPY"][tf][["close"]].rename(columns={"close": "jpy_close"})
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

    if pair_name == "Pair3_GCF_D1":
        # Strictly t-1 GC=F: allow_exact_matches=False ensures date_utc < bar_date
        xau_reset = xau.reset_index().rename(columns={"time": "bar_time"})
        xau_reset = xau_reset.sort_values("bar_time")
        merged_df = pd.merge_asof(
            xau_reset,
            gcf_df.sort_values("date_utc"),
            left_on="bar_time",
            right_on="date_utc",
            direction="backward",
            allow_exact_matches=False,
        )
        merged_df = merged_df.set_index("bar_time").dropna(subset=["atr14", "close", "gcf_close"])
        y = np.log(merged_df["close"].to_numpy(dtype=np.float64))
        x_mat = np.column_stack(
            [
                np.ones(len(merged_df), dtype=np.float64),
                np.log(merged_df["gcf_close"].to_numpy(dtype=np.float64)),
            ]
        )
        return merged_df, y, x_mat

    raise ValueError(f"Unknown pair_name: {pair_name}")


def main() -> None:
    print("Loading specs and resampling M1 -> H1, H4, D1...")
    specs = {sym: load_spec(sym) for sym in SYMBOLS}
    bars_map = {sym: load_resampled_bars(sym, specs[sym]) for sym in SYMBOLS}
    gcf_df = load_gcf_daily()
    xau_spec = specs["XAUUSD"]

    experiments: list[tuple[str, str]] = [
        ("Pair1_XAG", "H1"),
        ("Pair1_XAG", "H4"),
        ("Pair1_XAG", "D1"),
        ("Pair2_MULTI", "H1"),
        ("Pair2_MULTI", "H4"),
        ("Pair2_MULTI", "D1"),
        ("Pair3_GCF_D1", "D1"),
    ]

    calib_rows: list[dict[str, object]] = []
    strat_rows: list[dict[str, object]] = []

    for pair_name, tf in experiments:
        _, max_hold_bars = TF_RULES[tf]
        warmup = 30 if tf == "D1" else 60
        merged, y, x_mat = build_pair_dataset(bars_map, gcf_df, pair_name, tf)
        idx = merged.index
        is_mask = np.asarray(idx < IS_END, dtype=bool)
        val_mask = np.asarray((idx >= IS_END) & (idx < VALID_END), dtype=bool)
        hold_mask = np.asarray(idx >= VALID_END, dtype=bool)

        kf = fit_kalman_is(y, x_mat, is_mask, warmup=warmup)

        z_is = kf.z[is_mask][warmup:]
        z_val = kf.z[val_mask]
        z_hold = kf.z[hold_mask]

        calib_rows.append(
            {
                "pair": pair_name,
                "tf": tf,
                "n_is": int(np.sum(is_mask)),
                "n_val": int(np.sum(val_mask)),
                "n_hold": int(np.sum(hold_mask)),
                "q_opt": kf.q_opt,
                "r_opt": kf.r_opt,
                "ll_is": kf.log_lik_is,
                "z_std_is": float(np.std(z_is)) if len(z_is) > 0 else 0.0,
                "z_std_val": float(np.std(z_val)) if len(z_val) > 0 else 0.0,
                "z_std_hold": float(np.std(z_hold)) if len(z_hold) > 0 else 0.0,
                "pct_gt2_is": float(np.mean(np.abs(z_is) > Z_THRESH) * 100.0),
                "pct_gt2_val": float(np.mean(np.abs(z_val) > Z_THRESH) * 100.0),
                "pct_gt2_hold": float(np.mean(np.abs(z_hold) > Z_THRESH) * 100.0),
                "beta_last": np.round(kf.beta_hist[-1], 4).tolist(),
            }
        )

        # Build signals (zero out warmup bars inside IS)
        sig_mr = np.zeros(len(merged), dtype=np.int8)
        sig_mom = np.zeros(len(merged), dtype=np.int8)

        mr_long = kf.z < -Z_THRESH
        mr_short = kf.z > Z_THRESH
        sig_mr[mr_long] = 1
        sig_mr[mr_short] = -1
        sig_mr[:warmup] = 0

        sig_mom[kf.z > Z_THRESH] = 1
        sig_mom[kf.z < -Z_THRESH] = -1
        sig_mom[:warmup] = 0

        configs = [
            ("MeanRev", "TP4", sig_mr, TP_ATR, None),
            ("MeanRev", "Trail2", sig_mr, None, TRAIL_ATR),
            ("Momentum", "TP4", sig_mom, TP_ATR, None),
            ("Momentum", "Trail2", sig_mom, None, TRAIL_ATR),
        ]

        for mode, exit_name, sig_arr, tp_v, trail_v in configs:
            trades = simulate_trades(
                merged,
                sig_arr,
                xau_spec,
                sl_atr=SL_ATR,
                tp_atr=tp_v,
                trail_atr=trail_v,
                max_hold_bars=max_hold_bars,
            )
            sm = split_trade_metrics(trades)
            strat_rows.append(
                {
                    "pair": pair_name,
                    "tf": tf,
                    "mode": mode,
                    "exit": exit_name,
                    "IS": sm["IS"],
                    "VALID": sm["VALID"],
                    "HOLDOUT": sm["HOLDOUT"],
                }
            )

    # Print summary to stdout
    print("\n=== KALMAN CALIBRATION (IS ONLY) ===")
    for row in calib_rows:
        print(
            f"{row['pair']:12s} {row['tf']:3s} | Q={row['q_opt']:.0e} R={row['r_opt']:.0e} "
            f"| LL_IS={row['ll_is']:.1f} | std(z) IS/V/H="
            f"{row['z_std_is']:.2f}/{row['z_std_val']:.2f}/{row['z_std_hold']:.2f} "
            f"| |z|>2(%)={row['pct_gt2_is']:.1f}/{row['pct_gt2_val']:.1f}/{row['pct_gt2_hold']:.1f}"
        )

    print("\n=== STRATEGY RESULTS (IS / VALID / HOLDOUT) ===")
    for r in strat_rows:
        m_is: TradeMetrics = r["IS"]  # type: ignore[assignment]
        m_val: TradeMetrics = r["VALID"]  # type: ignore[assignment]
        m_h: TradeMetrics = r["HOLDOUT"]  # type: ignore[assignment]
        print(
            f"{r['pair']:12s} {r['tf']:3s} {r['mode']:8s} {r['exit']:6s} | "
            f"IS: N={m_is.n:3d} PF={m_is.pf:5.2f} ExpR={m_is.net_expr:+6.3f} | "
            f"VAL: N={m_val.n:3d} PF={m_val.pf:5.2f} ExpR={m_val.net_expr:+6.3f} | "
            f"HOLD: N={m_h.n:3d} PF={m_h.pf:5.2f} ExpR={m_h.net_expr:+6.3f}"
        )

    write_report(calib_rows, strat_rows)
    print(f"\nReport written to {REPORT_PATH}")


def write_report(
    calib_rows: list[dict[str, object]],
    strat_rows: list[dict[str, object]],
) -> None:
    """Write full markdown report to reports/lab_xau_kalman.md."""
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = [
        "# XAUUSD Causal Kalman Filter Innovation Lab",
        "",
        "## 1. Experimental Setup & Anti-Lookahead Protocol",
        "- **Asset Traded:** `XAUUSD` (`contract_size = 100.0`, `point = 0.01`, "
        "`swap_long = -73.56 pts/day`, `swap_short = 0.0 pts/day`).",
        "- **Chronological Splits:**",
        "  - `IS`: `< 2024-01-01`",
        "  - `VALID`: `2024-01-01 .. 2025-06-30`",
        "  - `HOLDOUT`: `>= 2025-07-01`",
        "- **Causal Kalman Filter:** Random-walk state transition "
        "$\\theta_t = \\theta_{t-1} + w_t$ "
        "with step-by-step 1-step-ahead innovation "
        "$e_t = y_t - x_t^\\top \\hat{\\theta}_{t|t-1}$, "
        "prediction variance $S_t = x_t^\\top P_{t|t-1} x_t + R$, and standardized "
        "innovation $z_t = e_t / \\sqrt{S_t}$. Process noise $Q = q I_d$ and "
        "observation noise $R = r$ calibrated by maximizing causal marginal "
        "log-likelihood strictly on `IS`.",
        "- **Exogenous Alignment:** `Pair3_GCF_D1` uses `yahoo_GCF_1d.parquet` merged "
        "via `pd.merge_asof(..., direction='backward', allow_exact_matches=False)` "
        "so only strictly prior `GC=F` daily closes (`t-1` or earlier) are visible.",
        "- **Execution & Costs:** Signal at bar `t` enters at `open[t+1]`, "
        "non-overlapping. Wide stops: `SL = 2.0 ATR14`, `TP = 4.0 ATR14` or "
        "`Trail = 2.0 ATR14`, `MaxHold = 48h` (48 bars H1, 12 bars H4, 2 bars D1). "
        "Costs: actual bar median spread + `15%` slippage + overnight swap per "
        "UTC midnight crossed.",
        "",
        "## 2. Kalman Calibration & Innovation Diagnostics (IS-Calibrated)",
        "",
        "| Pair | TF | N (IS/VAL/HOLD) | Q* | R* | LL (IS) | "
        "std(z) IS/VAL/HOLD | |z|>2 % (IS/VAL/HOLD) | Final Beta |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]

    for row in calib_rows:
        lines.append(
            f"| {row['pair']} | {row['tf']} | "
            f"{row['n_is']}/{row['n_val']}/{row['n_hold']} | "
            f"`{row['q_opt']:.0e}` | `{row['r_opt']:.0e}` | "
            f"{row['ll_is']:.1f} | "
            f"{row['z_std_is']:.2f}/{row['z_std_val']:.2f}/{row['z_std_hold']:.2f} | "
            f"{row['pct_gt2_is']:.1f}%/{row['pct_gt2_val']:.1f}%/{row['pct_gt2_hold']:.1f}% | "
            f"`{row['beta_last']}` |"
        )

    lines.extend(
        [
            "",
            "## 3. Strategy Results (Net of Spread + 15% Slippage + Swap)",
            "",
            "| Pair | TF | Mode | Exit | IS N | IS WR% | IS PF | IS ExpR | IS DD(R) | "
            "VAL N | VAL WR% | VAL PF | VAL ExpR | VAL DD(R) | "
            "HOLD N | HOLD WR% | HOLD PF | HOLD ExpR | HOLD DD(R) | HOLD t-stat (p) |",
            "| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | "
            "---: | ---: | ---: | ---: | ---: | "
            "---: | ---: | ---: | ---: | ---: | :--- |",
        ]
    )

    for r in strat_rows:
        m_is: TradeMetrics = r["IS"]  # type: ignore[assignment]
        m_val: TradeMetrics = r["VALID"]  # type: ignore[assignment]
        m_h: TradeMetrics = r["HOLDOUT"]  # type: ignore[assignment]
        lines.append(
            f"| {r['pair']} | {r['tf']} | {r['mode']} | {r['exit']} | "
            f"{m_is.n} | {m_is.win_rate:.1f}% | {m_is.pf:.2f} | "
            f"{m_is.net_expr:+.3f} | {m_is.max_dd:.1f} | "
            f"{m_val.n} | {m_val.win_rate:.1f}% | {m_val.pf:.2f} | "
            f"{m_val.net_expr:+.3f} | {m_val.max_dd:.1f} | "
            f"{m_h.n} | {m_h.win_rate:.1f}% | {m_h.pf:.2f} | "
            f"{m_h.net_expr:+.3f} | {m_h.max_dd:.1f} | "
            f"{m_h.t_stat:+.2f} ({m_h.p_value:.3f}) |"
        )

    # Identify best HOLDOUT / VALID configurations for data-driven diagnosis
    valid_pass = [
        r
        for r in strat_rows
        if r["VALID"].n >= 10  # type: ignore[attr-defined]
        and r["VALID"].net_expr > 0  # type: ignore[attr-defined]
        and r["HOLDOUT"].n >= 5  # type: ignore[attr-defined]
        and r["HOLDOUT"].net_expr > 0  # type: ignore[attr-defined]
    ]
    best_hold = max(
        [r for r in strat_rows if r["HOLDOUT"].n >= 5],  # type: ignore[attr-defined]
        key=lambda r: r["HOLDOUT"].net_expr,  # type: ignore[attr-defined]
    )
    bh_is: TradeMetrics = best_hold["IS"]  # type: ignore[assignment]
    bh_val: TradeMetrics = best_hold["VALID"]  # type: ignore[assignment]
    bh_h: TradeMetrics = best_hold["HOLDOUT"]  # type: ignore[assignment]

    lines.extend(
        [
            "",
            "## 4. Diagnosis",
            "- **Survivors passing both VALID (`N>=10`, `ExpR>0`) and "
            "HOLDOUT (`N>=5`, `ExpR>0`):** "
            f"{len(valid_pass)} of {len(strat_rows)} tested configurations.",
            f"- **Top HOLDOUT configuration (`N>=5`):** `{best_hold['pair']} {best_hold['tf']} "
            f"{best_hold['mode']} {best_hold['exit']}` with IS "
            f"`ExpR={bh_is.net_expr:+.3f}` (`PF={bh_is.pf:.2f}`, `N={bh_is.n}`), "
            f"VALID `ExpR={bh_val.net_expr:+.3f}` (`PF={bh_val.pf:.2f}`, `N={bh_val.n}`), "
            f"HOLDOUT `ExpR={bh_h.net_expr:+.3f}` (`PF={bh_h.pf:.2f}`, `N={bh_h.n}`, "
            f"`t={bh_h.t_stat:+.2f}`, `p={bh_h.p_value:.3f}`).",
            "- **Innovation Calibration:** Check `std(z)` across IS/VALID/HOLDOUT in "
            "Section 2. When `std(z)` drifts above 1.0 in VALID/HOLDOUT (e.g., during the "
            "2024-2026 gold bull regime), static IS-calibrated `(Q, R)` underestimates "
            "innovation variance, inflating `|z_t|` trigger frequency.",
            "- **Mean-Reversion vs Momentum:** Compare `MeanRev` vs `Momentum` across H1, "
            "H4, and D1 to verify whether Kalman residual spikes represent transient "
            "cointegration dislocations (mean-reverting) or structural gold trend breakouts.",
            "",
            "## 5. Next Methodology / Hypothesis",
            "1. **Adaptive Observation Noise / GARCH-Kalman:** Replace static IS-frozen "
            "`R` with a causal EWMA variance estimator on `e_t^2` (or "
            "`R_t = alpha * e_{t-1}^2 + (1-alpha) * R_{t-1}`) so `S_t` adapts to "
            "high-volatility gold regimes in VALID/HOLDOUT without lookahead.",
            "2. **Cointegration Velocity Filter:** Condition entries on `|z_t| > 2.0` "
            "combined with Kalman slope stability (`|Delta beta_t|`) or macro regime "
            "gating (e.g., DXY/US10Y) to avoid fading structural regime shifts.",
        ]
    )

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
