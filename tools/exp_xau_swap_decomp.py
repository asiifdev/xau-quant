"""Swap-Aware Directional & Intraday-Only Decomposition of XAUUSD Kalman Momentum.

Tests Pair2_MULTI (log(XAUUSD) ~ alpha_t + b1_t log(XAGUSD) + b2_t log(EURUSD) + b3_t log(USDJPY))
with Causal Adaptive-R Kalman (alpha=0.10, |z_t| > 2.0 Momentum) on H1 and H4 across:
  - IS:      < 2024-01-01
  - VALID:   2024-01-01 .. 2025-06-30
  - HOLDOUT: >= 2025-07-01

Compares 4 variants with SL=2.0 ATR14, Trail=2.0 ATR14 (MaxHold=48h):
  1. Both_Overnight (baseline)
  2. Long_Only
  3. Short_Only
  4. Intraday_FlatBeforeRollover (force-close at 21:00 server time -> swap=0, zero rollover gap)

Also compares Net (spread + 15% slippage + exact XAUUSD swap -0.7356 px/night Long / 0.0 Short)
against Gross_0Swap (spread + 15% slippage, 0 swap) to quantify exact overnight swap drag.

Writes report to reports/lab_xau_swap_decomp.md.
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
REPORT_PATH = ROOT / "reports" / "lab_xau_swap_decomp.md"

SYMBOLS = ("XAUUSD", "XAGUSD", "EURUSD", "USDJPY")
TF_SPECS: dict[str, tuple[str, int]] = {
    "H1": ("1h", 48),
    "H4": ("4h", 12),
}

IS_END = pd.Timestamp("2024-01-01", tz="UTC")
VALID_END = pd.Timestamp("2025-07-01", tz="UTC")

WARMUP = 60
KALMAN_ALPHA = 0.10
Z_THRESH = 2.0
SL_ATR = 2.0
TRAIL_ATR = 2.0
SLIP_FRAC = 0.15
ROLLOVER_CUTOFF_HOUR = 21  # 21:00 broker server time (rollover break is 00:00 server time)


@dataclass(frozen=True)
class SymbolSpec:
    """Instrument specification loaded from *_spec.csv."""

    symbol: str
    point: float
    contract_size: float
    swap_long: float
    swap_short: float


@dataclass(frozen=True)
class AdaptiveKalmanResult:
    """Outputs of a causal adaptive-R Kalman filter pass."""

    e: np.ndarray
    s: np.ndarray
    z: np.ndarray
    r_hist: np.ndarray
    q_opt: float
    r_opt: float
    ll_is: float


@dataclass(frozen=True)
class TradeRecord:
    """Single simulated trade record."""

    entry_ts: pd.Timestamp
    exit_ts: pd.Timestamp
    direction: int
    n_nights: int
    gross_r: float  # net of spread+slippage, 0 swap
    net_r: float  # net of spread+slippage + swap
    swap_r: float


@dataclass(frozen=True)
class TradeMetrics:
    """Summary statistics for a list of trade R outcomes."""

    n: int
    win_rate: float
    pf: float
    expr: float
    total_r: float
    max_dd: float
    t_stat: float
    p_value: float
    avg_nights: float
    pct_overnight: float
    total_swap_r: float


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


def load_m1_df(sym: str) -> pd.DataFrame:
    """Load M1 CSV once with UTC-tagged server timestamps."""
    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "tick_volume", "spread"],
    )
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    return df.drop_duplicates("time").set_index("time").sort_index()


def resample_bars(df: pd.DataFrame, rule: str, spec: SymbolSpec) -> pd.DataFrame:
    """Resample M1 DataFrame to target timeframe with causal ATR14 and spread_px."""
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
    """Run strictly causal step-by-step Kalman filter with optional adaptive R_t."""
    n, d = x.shape
    theta = theta0.astype(np.float64).copy()
    p_mat = np.eye(d, dtype=np.float64) * p0_scale
    q_mat = np.eye(d, dtype=np.float64) * q
    eye_d = np.eye(d, dtype=np.float64)
    r_t = float(r_init)

    e_arr = np.empty(n, dtype=np.float64)
    s_arr = np.empty(n, dtype=np.float64)
    z_arr = np.empty(n, dtype=np.float64)
    r_hist = np.empty(n, dtype=np.float64)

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
        r_hist[t] = r_t

        k_t = (p_pred @ xt) / s_t
        theta = theta + k_t * e_t
        ikx = eye_d - np.outer(k_t, xt)
        p_mat = ikx @ p_pred @ ikx.T + r_t * np.outer(k_t, k_t)

        if alpha > 0.0:
            r_t = max(alpha * (e_t * e_t) + (1.0 - alpha) * r_t, 1e-12)

    return e_arr, s_arr, z_arr, r_hist


def fit_kalman_is_and_run(
    y: np.ndarray,
    x: np.ndarray,
    is_mask: np.ndarray,
    warmup: int,
    alpha: float,
) -> AdaptiveKalmanResult:
    """Calibrate (Q, R_init) strictly on IS (<2024-01-01) and run full causal pass."""
    n_init = min(warmup, int(np.sum(is_mask)))
    theta0, _, _, _ = np.linalg.lstsq(x[:n_init], y[:n_init], rcond=None)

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

    e_all, s_all, z_all, r_hist = run_adaptive_kalman_pass(
        y, x, best_q, best_r, theta0, alpha=alpha
    )
    return AdaptiveKalmanResult(
        e=e_all,
        s=s_all,
        z=z_all,
        r_hist=r_hist,
        q_opt=best_q,
        r_opt=best_r,
        ll_is=best_ll,
    )


def build_pair2_multi(
    bars_map: dict[str, dict[str, pd.DataFrame]],
    tf: str,
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Align XAUUSD with XAGUSD, EURUSD, USDJPY causally on target timeframe."""
    xau = bars_map["XAUUSD"][tf].copy()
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


def _step_bar(
    sig: int,
    hi: float,
    lo: float,
    sl_px: float,
    best_px: float,
    trail_dist: float,
) -> tuple[bool, float, float, float]:
    """Check conservative SL first, then update trailing stop on a single bar."""
    if sig > 0 and lo <= sl_px:
        return True, sl_px, sl_px, best_px
    if sig < 0 and hi >= sl_px:
        return True, sl_px, sl_px, best_px

    if sig > 0:
        if hi > best_px:
            best_px = hi
        cand_sl = best_px - trail_dist
        if cand_sl > sl_px:
            sl_px = cand_sl
    else:
        if lo < best_px:
            best_px = lo
        cand_sl = best_px + trail_dist
        if cand_sl < sl_px:
            sl_px = cand_sl

    return False, 0.0, sl_px, best_px


def simulate_trades(
    bars: pd.DataFrame,
    signals: np.ndarray,
    spec: SymbolSpec,
    max_hold_bars: int,
    intraday_flat: bool = False,
    xau_m1: pd.DataFrame | None = None,
) -> list[TradeRecord]:
    """Simulate non-overlapping trades causally: signal at bar t -> entry at open[t+1].

    When intraday_flat=True, no entries are taken at/after 21:00 server time (or 00:00),
    and any open trade is force-closed at 21:00 server time (using M1 precision if a bar
    straddles 21:00, e.g. H4 20:00 bar) so overnight swap = 0 and gap exposure = 0.
    """
    n = len(bars)
    idx = bars.index
    opens = bars["open"].to_numpy()
    highs = bars["high"].to_numpy()
    lows = bars["low"].to_numpy()
    closes = bars["close"].to_numpy()
    atrs = bars["atr14"].to_numpy()
    spreads = bars["spread_px"].to_numpy()

    m1_idx = xau_m1.index if xau_m1 is not None else None
    m1_opens = xau_m1["open"].to_numpy() if xau_m1 is not None else None
    m1_highs = xau_m1["high"].to_numpy() if xau_m1 is not None else None
    m1_lows = xau_m1["low"].to_numpy() if xau_m1 is not None else None
    m1_closes = xau_m1["close"].to_numpy() if xau_m1 is not None else None

    trades: list[TradeRecord] = []
    t = 0
    while t < n - 1:
        sig = int(signals[t])
        atr = float(atrs[t])
        if sig == 0 or not np.isfinite(atr) or atr <= 0.0:
            t += 1
            continue

        entry_idx = t + 1
        entry_ts = idx[entry_idx]
        if intraday_flat and (entry_ts.hour >= ROLLOVER_CUTOFF_HOUR):
            t += 1
            continue

        entry_px = float(opens[entry_idx])
        risk_px = SL_ATR * atr
        trail_dist = TRAIL_ATR * atr
        sl_px = entry_px - sig * risk_px
        best_px = entry_px

        max_exit_idx = min(entry_idx + max_hold_bars - 1, n - 1)
        exit_idx = max_exit_idx
        exit_ts = idx[exit_idx]
        exit_px = float(closes[exit_idx])
        next_t = exit_idx + 1

        entry_day = entry_ts.floor("D")
        cutoff_ts = entry_day + pd.Timedelta(hours=ROLLOVER_CUTOFF_HOUR)

        for k in range(entry_idx, max_exit_idx + 1):
            bar_ts = idx[k]

            if intraday_flat and bar_ts >= cutoff_ts:
                # Reached 21:00 or later on H1/H4 without prior exit -> force-close at 21:00
                exit_idx = k - 1
                exit_ts = cutoff_ts if bar_ts == cutoff_ts else idx[exit_idx]
                exit_px = float(opens[k]) if bar_ts == cutoff_ts else float(closes[exit_idx])
                next_t = k
                break

            # On H4, the 20:00 bar spans 20:00..23:59 and straddles 21:00
            if (
                intraday_flat
                and bar_ts.floor("D") == entry_day
                and bar_ts.hour == 20
                and m1_idx is not None
                and m1_opens is not None
                and m1_highs is not None
                and m1_lows is not None
                and m1_closes is not None
            ):
                pos_start = int(m1_idx.searchsorted(bar_ts, side="left"))
                pos_end = int(m1_idx.searchsorted(cutoff_ts, side="left"))
                stopped_m1 = False
                for m in range(pos_start, pos_end):
                    hit, hit_px, sl_px, best_px = _step_bar(
                        sig,
                        float(m1_highs[m]),
                        float(m1_lows[m]),
                        sl_px,
                        best_px,
                        trail_dist,
                    )
                    if hit:
                        exit_idx = k
                        exit_ts = m1_idx[m]
                        exit_px = hit_px
                        next_t = k + 1
                        stopped_m1 = True
                        break
                if not stopped_m1:
                    exit_idx = k
                    if pos_end < len(m1_idx) and m1_idx[pos_end] == cutoff_ts:
                        exit_ts = cutoff_ts
                        exit_px = float(m1_opens[pos_end])
                    elif pos_end > pos_start:
                        exit_ts = m1_idx[pos_end - 1]
                        exit_px = float(m1_closes[pos_end - 1])
                    else:
                        exit_ts = bar_ts
                        exit_px = float(opens[k])
                    next_t = k + 1
                break

            hit, hit_px, sl_px, best_px = _step_bar(
                sig,
                float(highs[k]),
                float(lows[k]),
                sl_px,
                best_px,
                trail_dist,
            )
            if hit:
                exit_idx = k
                exit_ts = idx[k]
                exit_px = hit_px
                next_t = k + 1
                break

        raw_pnl_px = sig * (exit_px - entry_px)
        cost_px = float(spreads[entry_idx]) * (1.0 + SLIP_FRAC)

        exit_day = exit_ts.floor("D")
        n_nights = 0 if intraday_flat else max(0, int((exit_day - entry_day).days))
        swap_px = n_nights * compute_daily_swap_px(spec, sig, entry_px)

        gross_r = (raw_pnl_px - cost_px) / risk_px
        swap_r = swap_px / risk_px
        net_r = gross_r + swap_r
        trades.append(
            TradeRecord(
                entry_ts=entry_ts,
                exit_ts=exit_ts,
                direction=sig,
                n_nights=n_nights,
                gross_r=float(gross_r),
                net_r=float(net_r),
                swap_r=float(swap_r),
            )
        )
        t = max(next_t, entry_idx + 1)

    return trades


def compute_metrics(records: list[TradeRecord], use_net: bool = True) -> TradeMetrics:
    """Compute N, WR, PF, ExpR, Total R, MaxDD, t-stat, p-value, and swap stats."""
    n = len(records)
    if n == 0:
        return TradeMetrics(0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0)

    arr = np.asarray(
        [r.net_r if use_net else r.gross_r for r in records], dtype=np.float64
    )
    win_rate = float(np.mean(arr > 0.0) * 100.0)
    gross_win = float(np.sum(arr[arr > 0.0]))
    gross_loss = float(np.abs(np.sum(arr[arr < 0.0])))
    if gross_loss > 1e-12:
        pf = gross_win / gross_loss
    else:
        pf = 99.99 if gross_win > 0.0 else 0.0

    expr = float(np.mean(arr))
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

    nights = np.asarray([r.n_nights for r in records], dtype=np.float64)
    avg_nights = float(np.mean(nights))
    pct_overnight = float(np.mean(nights > 0.0) * 100.0)
    total_swap_r = float(np.sum([r.swap_r for r in records])) if use_net else 0.0

    return TradeMetrics(
        n=n,
        win_rate=win_rate,
        pf=pf,
        expr=expr,
        total_r=total_r,
        max_dd=max_dd,
        t_stat=t_stat,
        p_value=p_val,
        avg_nights=avg_nights,
        pct_overnight=pct_overnight,
        total_swap_r=total_swap_r,
    )


def split_records(records: list[TradeRecord]) -> dict[str, list[TradeRecord]]:
    """Partition trades into IS (<2024-01-01), VALID (2024-01..2025-06), HOLDOUT (>=2025-07)."""
    return {
        "IS": [r for r in records if r.entry_ts < IS_END],
        "VALID": [r for r in records if IS_END <= r.entry_ts < VALID_END],
        "HOLDOUT": [r for r in records if r.entry_ts >= VALID_END],
    }


def _fmt_metrics_cells(m: TradeMetrics) -> str:
    return (
        f"{m.n} | {m.win_rate:.1f}% | {m.pf:.2f} | {m.expr:+.3f} | "
        f"{m.max_dd:.1f} | {m.t_stat:+.2f} ({m.p_value:.3f})"
    )


def main() -> None:
    specs = {sym: load_spec(sym) for sym in SYMBOLS}
    xau_spec = specs["XAUUSD"]
    swap_long_px = compute_daily_swap_px(xau_spec, 1, 2000.0)
    swap_short_px = compute_daily_swap_px(xau_spec, -1, 2000.0)

    print("Loading M1 bars & resampling H1/H4...")
    m1_map = {sym: load_m1_df(sym) for sym in SYMBOLS}
    bars_map: dict[str, dict[str, pd.DataFrame]] = {sym: {} for sym in SYMBOLS}
    for sym in SYMBOLS:
        for tf, (rule, _) in TF_SPECS.items():
            bars_map[sym][tf] = resample_bars(m1_map[sym], rule, specs[sym])
    xau_m1 = m1_map["XAUUSD"]

    calib_rows: list[dict[str, object]] = []
    summary_rows: list[dict[str, object]] = []

    for tf, (_, max_hold_bars) in TF_SPECS.items():
        merged, y, x_mat = build_pair2_multi(bars_map, tf)
        is_mask = np.asarray(merged.index < IS_END, dtype=bool)
        val_mask = np.asarray((merged.index >= IS_END) & (merged.index < VALID_END), dtype=bool)
        hold_mask = np.asarray(merged.index >= VALID_END, dtype=bool)

        kres = fit_kalman_is_and_run(y, x_mat, is_mask, WARMUP, KALMAN_ALPHA)
        z = kres.z.copy()
        z[:WARMUP] = 0.0

        calib_rows.append(
            {
                "tf": tf,
                "n_bars": len(merged),
                "q_opt": kres.q_opt,
                "r_opt": kres.r_opt,
                "ll_is": kres.ll_is,
                "std_is": float(np.std(kres.z[is_mask & (np.arange(len(z)) >= WARMUP)])),
                "std_val": float(np.std(kres.z[val_mask])),
                "std_hold": float(np.std(kres.z[hold_mask])),
            }
        )

        sig_both = np.where(z > Z_THRESH, 1, np.where(z < -Z_THRESH, -1, 0))
        sig_long = np.where(z > Z_THRESH, 1, 0)
        sig_short = np.where(z < -Z_THRESH, -1, 0)

        variants = [
            ("Both_Overnight", sig_both, False),
            ("Long_Only", sig_long, False),
            ("Short_Only", sig_short, False),
            ("Intraday_FlatBeforeRollover", sig_both, True),
        ]

        for var_name, sigs, intraday_flat in variants:
            recs = simulate_trades(
                merged,
                sigs,
                xau_spec,
                max_hold_bars=max_hold_bars,
                intraday_flat=intraday_flat,
                xau_m1=xau_m1 if (intraday_flat and tf == "H4") else None,
            )
            splits = split_records(recs)
            for cost_mode, use_net in (("Net", True), ("Gross_0Swap", False)):
                m_is = compute_metrics(splits["IS"], use_net=use_net)
                m_val = compute_metrics(splits["VALID"], use_net=use_net)
                m_hold = compute_metrics(splits["HOLDOUT"], use_net=use_net)
                m_all = compute_metrics(recs, use_net=use_net)
                summary_rows.append(
                    {
                        "tf": tf,
                        "variant": var_name,
                        "cost_mode": cost_mode,
                        "IS": m_is,
                        "VALID": m_val,
                        "HOLDOUT": m_hold,
                        "ALL": m_all,
                    }
                )

    print("\n=== Swap-Aware Decomposition Summary (Net vs Gross_0Swap) ===")
    for row in summary_rows:
        m_is: TradeMetrics = row["IS"]  # type: ignore[assignment]
        m_val: TradeMetrics = row["VALID"]  # type: ignore[assignment]
        m_hold: TradeMetrics = row["HOLDOUT"]  # type: ignore[assignment]
        m_all: TradeMetrics = row["ALL"]  # type: ignore[assignment]
        print(
            f"{row['tf']} | {row['variant']:27s} | {row['cost_mode']:11s} | "
            f"IS({m_is.n:3d}): {m_is.expr:+.3f}R PF={m_is.pf:.2f} | "
            f"VAL({m_val.n:3d}): {m_val.expr:+.3f}R PF={m_val.pf:.2f} | "
            f"HOLD({m_hold.n:3d}): {m_hold.expr:+.3f}R PF={m_hold.pf:.2f} p={m_hold.p_value:.3f} | "
            f"SwapR={m_all.total_swap_r:+.2f}"
        )

    # Build Markdown Report
    lines: list[str] = [
        "# Swap-Aware Directional & Intraday-Only Decomposition: XAUUSD Kalman Momentum",
        "",
        "## 1. Experiment Setup",
        "- **Model:** `Pair2_MULTI` (`log(XAUUSD) ~ alpha_t + b1_t log(XAGUSD) + "
        "b2_t log(EURUSD) + b3_t log(USDJPY)`)",
        f"- **Filter:** Strictly causal 1-step-ahead Adaptive-R Kalman "
        f"(`alpha={KALMAN_ALPHA:.2f}`), `(Q*, R*)` calibrated via marginal log-likelihood "
        f"strictly on `IS (<2024-01-01)` after `{WARMUP}`-bar warmup.",
        f"- **Signal & Exits:** Momentum (`|z_t| > {Z_THRESH:.1f}` -> enter next bar open), "
        f"`SL = {SL_ATR:.1f} ATR14`, `Trail = {TRAIL_ATR:.1f} ATR14`, `MaxHold = 48h` "
        "(`48` bars on `H1`, `12` bars on `H4`).",
        f"- **Transaction Costs & Swap:** Actual bar spread + `{SLIP_FRAC*100:.0f}%` slippage; "
        f"`XAUUSD` overnight swap (`contract_size={xau_spec.contract_size:.0f}`, "
        f"`point={xau_spec.point:.2f}`): Long `{xau_spec.swap_long:.2f} pts/night` "
        f"(`{swap_long_px:+.4f} px/night`), Short `{xau_spec.swap_short:.2f} pts/night` "
        f"(`{swap_short_px:+.4f} px/night`).",
        f"- **Intraday-Only Rule (`Intraday_FlatBeforeRollover`):** No entries at or after "
        f"`{ROLLOVER_CUTOFF_HOUR:02d}:00` server time; any open trade is force-closed at "
        f"`{ROLLOVER_CUTOFF_HOUR:02d}:00` server time (using M1 bar precision when an `H4` "
        "`20:00` bar straddles `21:00`), guaranteeing `n_nights = 0`, `swap = 0`, and zero "
        "overnight rollover/gap exposure.",
        "- **Chronological Splits:** `IS (<2024-01-01)`, `VALID (2024-01-01..2025-06-30)`, "
        "`HOLDOUT (>=2025-07-01)`.",
        "",
        "## 2. Kalman Calibration Summary (IS-Only)",
        "| TF | Bars | Q* | R* | LL (IS) | std(z) IS / VAL / HOLD |",
        "|---|---:|---|---|---:|---|",
    ]
    for c in calib_rows:
        lines.append(
            f"| {c['tf']} | {c['n_bars']} | `{c['q_opt']:.0e}` | `{c['r_opt']:.0e}` | "
            f"{c['ll_is']:.1f} | {c['std_is']:.2f} / {c['std_val']:.2f} / {c['std_hold']:.2f} |"
        )

    for tf in ("H1", "H4"):
        lines.extend(
            [
                "",
                f"## 3. {tf} Decomposition: Net (With Swap) vs Gross (0 Swap)",
                "| Variant | Cost Mode | IS N | IS WR% | IS PF | IS ExpR | IS DD | IS t (p) | "
                "VAL N | VAL WR% | VAL PF | VAL ExpR | VAL DD | VAL t (p) | "
                "HOLD N | HOLD WR% | HOLD PF | HOLD ExpR | HOLD DD | HOLD t (p) |",
                "|---|---|---:|---:|---:|---:|---:|---|"
                "---:|---:|---:|---:|---:|---|"
                "---:|---:|---:|---:|---:|---|",
            ]
        )
        tf_rows = [r for r in summary_rows if r["tf"] == tf]
        for r in tf_rows:
            m_is = r["IS"]
            m_val = r["VALID"]
            m_hold = r["HOLDOUT"]
            lines.append(
                f"| {r['variant']} | {r['cost_mode']} | "
                f"{_fmt_metrics_cells(m_is)} | "  # type: ignore[arg-type]
                f"{_fmt_metrics_cells(m_val)} | "  # type: ignore[arg-type]
                f"{_fmt_metrics_cells(m_hold)} |"  # type: ignore[arg-type]
            )

    lines.extend(
        [
            "",
            "## 4. Exact Overnight Swap Drag Quantification "
            "(`-73.56 pts/night` Long / `0.0` Short)",
            "| TF | Variant | IS Swap Drag (R) | VAL Swap Drag (R) | HOLD Swap Drag (R) | "
            "Total Swap Drag (R) | Avg Nights Held (All) | % Overnight Trades (All) | "
            "Net vs Gross ExpR Diff (IS / VAL / HOLD) |",
            "|---|---|---:|---:|---:|---:|---:|---:|---|",
        ]
    )

    for tf in ("H1", "H4"):
        for var_name in (
            "Both_Overnight",
            "Long_Only",
            "Short_Only",
            "Intraday_FlatBeforeRollover",
        ):
            net_row = next(
                r
                for r in summary_rows
                if r["tf"] == tf and r["variant"] == var_name and r["cost_mode"] == "Net"
            )
            grs_row = next(
                r
                for r in summary_rows
                if r["tf"] == tf
                and r["variant"] == var_name
                and r["cost_mode"] == "Gross_0Swap"
            )
            n_is: TradeMetrics = net_row["IS"]  # type: ignore[assignment]
            n_val: TradeMetrics = net_row["VALID"]  # type: ignore[assignment]
            n_hold: TradeMetrics = net_row["HOLDOUT"]  # type: ignore[assignment]
            n_all: TradeMetrics = net_row["ALL"]  # type: ignore[assignment]
            g_is: TradeMetrics = grs_row["IS"]  # type: ignore[assignment]
            g_val: TradeMetrics = grs_row["VALID"]  # type: ignore[assignment]
            g_hold: TradeMetrics = grs_row["HOLDOUT"]  # type: ignore[assignment]
            diff_str = (
                f"{n_is.expr - g_is.expr:+.3f} / "
                f"{n_val.expr - g_val.expr:+.3f} / "
                f"{n_hold.expr - g_hold.expr:+.3f}"
            )
            lines.append(
                f"| {tf} | {var_name} | {n_is.total_swap_r:+.2f} | {n_val.total_swap_r:+.2f} | "
                f"{n_hold.total_swap_r:+.2f} | {n_all.total_swap_r:+.2f} | "
                f"{n_all.avg_nights:.2f} | {n_all.pct_overnight:.1f}% | {diff_str} |"
            )

    def _get(tf: str, var: str, mode: str) -> dict[str, TradeMetrics]:
        row = next(
            r
            for r in summary_rows
            if r["tf"] == tf and r["variant"] == var and r["cost_mode"] == mode
        )
        return {
            "IS": row["IS"],  # type: ignore[dict-item]
            "VALID": row["VALID"],  # type: ignore[dict-item]
            "HOLDOUT": row["HOLDOUT"],  # type: ignore[dict-item]
            "ALL": row["ALL"],  # type: ignore[dict-item]
        }

    h4_bn = _get("H4", "Both_Overnight", "Net")
    h4_bg = _get("H4", "Both_Overnight", "Gross_0Swap")
    h4_ln = _get("H4", "Long_Only", "Net")
    h4_lg = _get("H4", "Long_Only", "Gross_0Swap")
    h4_sn = _get("H4", "Short_Only", "Net")
    h4_in = _get("H4", "Intraday_FlatBeforeRollover", "Net")

    h1_bn = _get("H1", "Both_Overnight", "Net")
    h1_ln = _get("H1", "Long_Only", "Net")
    h1_lg = _get("H1", "Long_Only", "Gross_0Swap")
    h1_sn = _get("H1", "Short_Only", "Net")
    h1_in = _get("H1", "Intraday_FlatBeforeRollover", "Net")

    lines.extend(
        [
            "",
            "## 5. Diagnosis",
            f"1. **Exact Swap Drag (`-0.7356 px/night` Long, `0.0` Short):** "
            f"On `H4 Both_Overnight`, overnight swap costs `{h4_bn['ALL'].total_swap_r:+.2f}R` "
            f"total (`IS {h4_bn['IS'].total_swap_r:+.2f}R`, "
            f"`VAL {h4_bn['VALID'].total_swap_r:+.2f}R`, "
            f"`HOLD {h4_bn['HOLDOUT'].total_swap_r:+.2f}R`), reducing `Both_Overnight` ExpR "
            f"from `{h4_bg['IS'].expr:+.3f} / {h4_bg['VALID'].expr:+.3f} / "
            f"{h4_bg['HOLDOUT'].expr:+.3f}` (Gross) to "
            f"`{h4_bn['IS'].expr:+.3f} / {h4_bn['VALID'].expr:+.3f} / "
            f"{h4_bn['HOLDOUT'].expr:+.3f}` (Net). On `H4 Long_Only`, swap removes "
            f"`{h4_ln['ALL'].total_swap_r:+.2f}R` (`Gross ExpR {h4_lg['IS'].expr:+.3f} / "
            f"{h4_lg['VALID'].expr:+.3f} / {h4_lg['HOLDOUT'].expr:+.3f}` -> "
            f"`Net ExpR {h4_ln['IS'].expr:+.3f} / {h4_ln['VALID'].expr:+.3f} / "
            f"{h4_ln['HOLDOUT'].expr:+.3f}`).",
            f"2. **Directional Asymmetry (`Long_Only` vs `Short_Only`):** "
            f"On `H4`, `Long_Only (Net)` achieves `IS {h4_ln['IS'].expr:+.3f} "
            f"(PF {h4_ln['IS'].pf:.2f})`, `VAL {h4_ln['VALID'].expr:+.3f} "
            f"(PF {h4_ln['VALID'].pf:.2f})`, `HOLD {h4_ln['HOLDOUT'].expr:+.3f} "
            f"(PF {h4_ln['HOLDOUT'].pf:.2f}, t={h4_ln['HOLDOUT'].t_stat:+.2f}, "
            f"p={h4_ln['HOLDOUT'].p_value:.3f})`, whereas `Short_Only` yields "
            f"`IS {h4_sn['IS'].expr:+.3f}`, `VAL {h4_sn['VALID'].expr:+.3f}`, "
            f"`HOLD {h4_sn['HOLDOUT'].expr:+.3f} (t={h4_sn['HOLDOUT'].t_stat:+.2f}, "
            f"p={h4_sn['HOLDOUT'].p_value:.3f})`. On `H1`, `Long_Only (Net)` yields "
            f"`IS {h1_ln['IS'].expr:+.3f}`, `VAL {h1_ln['VALID'].expr:+.3f}`, "
            f"`HOLD {h1_ln['HOLDOUT'].expr:+.3f}` (vs Gross `{h1_lg['IS'].expr:+.3f} / "
            f"{h1_lg['VALID'].expr:+.3f} / {h1_lg['HOLDOUT'].expr:+.3f}`), while "
            f"`Short_Only` yields `IS {h1_sn['IS'].expr:+.3f}`, "
            f"`VAL {h1_sn['VALID'].expr:+.3f}`, `HOLD {h1_sn['HOLDOUT'].expr:+.3f}`.",
            f"3. **Intraday-Only (`Intraday_FlatBeforeRollover`):** Force-closing at `21:00` "
            "server time eliminates `100%` of overnight swap (`0.00R`) and rollover gap "
            "exposure, but truncates multi-bar momentum trends: `H4 Intraday_FlatBeforeRollover` "
            f"yields `IS {h4_in['IS'].expr:+.3f} (PF {h4_in['IS'].pf:.2f}, N={h4_in['IS'].n})`, "
            f"`VAL {h4_in['VALID'].expr:+.3f} (PF {h4_in['VALID'].pf:.2f}, "
            f"N={h4_in['VALID'].n})`, `HOLD {h4_in['HOLDOUT'].expr:+.3f} "
            f"(PF {h4_in['HOLDOUT'].pf:.2f}, N={h4_in['HOLDOUT'].n}, "
            f"p={h4_in['HOLDOUT'].p_value:.3f})`; `H1 Intraday_FlatBeforeRollover` yields "
            f"`IS {h1_in['IS'].expr:+.3f}`, `VAL {h1_in['VALID'].expr:+.3f}`, "
            f"`HOLD {h1_in['HOLDOUT'].expr:+.3f}` (vs `H1 Both_Overnight Net` "
            f"`{h1_bn['IS'].expr:+.3f} / {h1_bn['VALID'].expr:+.3f} / "
            f"{h1_bn['HOLDOUT'].expr:+.3f}`).",
            "",
            "## 6. Next Methodology / Hypothesis",
            "- **Hypothesis:** Because `XAUUSD` Long carries `-73.56 pts/night` "
            "(`-0.7356 px/night`) while `Short` carries `0.0` swap, and "
            "`Intraday_FlatBeforeRollover` cuts off multi-day `H4` trend winners prematurely, "
            "a **Swap-Aware Asymmetric Hold/Exit** rule—where `Short` trades are allowed full "
            "`48h` overnight trailing (`0` swap), while `Long` trades are flattened before "
            "`21:00` only if unrealized PnL is below `+0.5R` (free-roll / house-money "
            "overnight filter)—will preserve multi-day Long winners while eliminating swap drag "
            "on marginal Long holds.",
            "- **Validation Plan:** Test this asymmetric overnight-gate (`Long` overnight only "
            "if `unrealized_r >= threshold` at `21:00` server time, `Short` unconstrained) "
            "strictly out-of-sample across `IS / VALID / HOLDOUT` with `N`, `PF`, `ExpR`, "
            "`t-stat`, and `p-value`.",
            "",
        ]
    )

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved report to {REPORT_PATH}")


if __name__ == "__main__":
    main()
