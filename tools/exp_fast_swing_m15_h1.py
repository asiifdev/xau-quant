#!/usr/bin/env python3
"""
M15 & H1 Fast-Swing / Intraday Scalping Research Lab (11 MT5 Pairs).

Universe (11 MT5 pairs):
  XAUUSD, XAGUSD, EURUSD, USDJPY, GBPJPY, GER40, USA100, USA500, USOIL.S, BTCUSD, ETHUSD

Strict chronological split (broker server time):
  - IS:      < 2024-01-01
  - VALID:   2024-01-01 .. 2025-06-30
  - HOLDOUT: >= 2025-07-01 (checked once after VALID BH-FDR selection)

Filters:
  - Active liquid hours: 09:00..21:00 server time (indices/FX/metals/oil), 00:00..23:59 (crypto)
  - Adaptive Rolling SpreadGate: strictly causal
      entry_spread <= 1.25 * rolling_20d_med_spread + 1e-9 (shifted 1 bar)

Execution & Exits:
  - Resampled M1 -> M15 (900s) and H1 (3600s), left-labeled; entry spread = first M1 bar spread
  - Entry at t+1 open (contiguous bar)
  - SL = 1.5 * ATR14[t], TP = 2.5 * ATR14[t], MaxHold = 8 bars (2h on M15, 8h on H1)
  - Conservative intrabar SL-first ordering, non-overlapping per setup
  - Explicit overnight swap from *_spec.csv (triple Wednesday swap)

Cost Tiers:
  - Gross:   0 cost
  - Net_ECN: 0.35 * entry_spread_px * 1.15 + swap_px
  - Net_Std: 1.00 * entry_spread_px * 1.15 + swap_px

Signal Families:
  1. Breakout_Pullback: 20-bar Donchian breakout at t-1 followed by 1-bar pullback at t (M15, H1)
  2. Shock_3ATR_Fade & Shock_3ATR_Follow: |r_1bar| > 3.0 * ATR14[t-1] (M15, H1)
  3. CrossAsset_LeadLag: USA500 or BTCUSD |r_1bar| > IS_p95 Fade/Follow (M15)

Multiple-Testing Control:
  - Benjamini-Hochberg FDR (q < 0.10) on VALID (N >= 30), then check HOLDOUT once.

Outputs:
  - reports/lab_fast_swing_m15_h1.md
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "lab_fast_swing_m15_h1.md"

ALL_SYMBOLS = [
    "XAUUSD",
    "XAGUSD",
    "EURUSD",
    "USDJPY",
    "GBPJPY",
    "GER40",
    "USA100",
    "USA500",
    "USOIL.S",
    "BTCUSD",
    "ETHUSD",
]
CRYPTO_SYMBOLS = {"BTCUSD", "ETHUSD"}
LEADERS = ["USA500", "BTCUSD"]

TIMEFRAMES = [
    ("M15", "15min", 900),
    ("H1", "1h", 3600),
]

IS_END = np.datetime64("2024-01-01T00:00:00")
VALID_END = np.datetime64("2025-07-01T00:00:00")

SL_MULT = 1.5
TP_MULT = 2.5
MAX_HOLD_BARS = 8
SLIP_MULT = 1.15
ECN_FRAC = 0.35
FDR_Q = 0.10
MIN_VALID_N = 30


@dataclass
class SymbolTFData:
    symbol: str
    tf: str
    bar_sec: int
    point: float
    swap_long: float
    swap_short: float
    dt: np.ndarray
    ts_sec: np.ndarray
    day_num: np.ndarray
    dow: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    spread: np.ndarray
    contig_prev: np.ndarray
    r_1bar: np.ndarray
    diff_1bar: np.ndarray
    atr14: np.ndarray
    donch_hi_20_prev: np.ndarray
    donch_lo_20_prev: np.ndarray
    active_hour: np.ndarray
    is_mask: np.ndarray
    roll20d_med_spread: np.ndarray
    spread_ok: np.ndarray


def load_raw_m1(sym: str) -> tuple[pd.DataFrame, float, float, float]:
    """Load raw M1 DataFrame (indexed by dt) and spec metadata once per symbol."""
    sp = pd.read_csv(DATA_DIR / f"{sym}_spec.csv").set_index("key")["value"]
    point = float(sp["point"])
    swap_long = float(sp.get("swap_long", 0.0))
    swap_short = float(sp.get("swap_short", 0.0))

    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "spread"],
    )
    df = df.drop_duplicates("time").sort_values("time").reset_index(drop=True)
    df["dt"] = pd.to_datetime(df["time"], unit="s")
    df = df.set_index("dt")[["open", "high", "low", "close", "spread"]]
    return df, point, swap_long, swap_short


def resample_tf(
    sym: str,
    raw_df: pd.DataFrame,
    point: float,
    swap_long: float,
    swap_short: float,
    tf_name: str,
    rule: str,
    bar_sec: int,
) -> SymbolTFData:
    """Resample M1 DataFrame to target timeframe and compute causal indicators/gates."""
    bars = (
        raw_df.resample(rule, label="left", closed="left")
        .agg(
            {
                "open": "first",
                "high": "max",
                "low": "min",
                "close": "last",
                "spread": "first",
            }
        )
        .dropna()
    )

    dt_pd = bars.index
    dt = dt_pd.to_numpy(dtype="datetime64[s]")
    ts_sec = dt_pd.as_unit("s").asi8.astype(np.int64)
    day_num = (ts_sec // 86400).astype(np.int64)
    dow = dt_pd.dayofweek.to_numpy(dtype=np.int32)

    o = bars["open"].to_numpy(dtype=np.float64)
    h = bars["high"].to_numpy(dtype=np.float64)
    lo = bars["low"].to_numpy(dtype=np.float64)
    c = bars["close"].to_numpy(dtype=np.float64)
    spr = bars["spread"].to_numpy(dtype=np.float64)

    n = len(c)
    contig_prev = np.zeros(n, dtype=bool)
    contig_prev[1:] = (ts_sec[1:] - ts_sec[:-1]) == bar_sec

    r_1bar = np.full(n, np.nan, dtype=np.float64)
    diff_1bar = np.full(n, np.nan, dtype=np.float64)
    r_1bar[1:] = np.where(contig_prev[1:] & (c[:-1] > 0.0), (c[1:] - c[:-1]) / c[:-1], np.nan)
    diff_1bar[1:] = np.where(contig_prev[1:], c[1:] - c[:-1], np.nan)

    pc = np.empty_like(c)
    pc[0] = c[0]
    pc[1:] = c[:-1]
    tr = np.maximum(h - lo, np.maximum(np.abs(h - pc), np.abs(lo - pc)))
    atr14 = pd.Series(tr).rolling(14, min_periods=14).mean().to_numpy(dtype=np.float64)

    # 20-bar Donchian prior to bar t-1 (shifted by 2 at bar t)
    donch_hi_20_prev = (
        pd.Series(h).shift(2).rolling(20, min_periods=20).max().to_numpy(dtype=np.float64)
    )
    donch_lo_20_prev = (
        pd.Series(lo).shift(2).rolling(20, min_periods=20).min().to_numpy(dtype=np.float64)
    )

    hour = dt_pd.hour.to_numpy(dtype=np.int32)
    if sym in CRYPTO_SYMBOLS:
        active_hour = np.ones(n, dtype=bool)
    else:
        active_hour = (hour >= 9) & (hour < 21)

    is_mask = dt < IS_END

    # Strictly causal Adaptive Rolling SpreadGate:
    # rolling 20-day median spread shifted 1 bar
    roll20d_med_spread = (
        bars["spread"].rolling("20D", min_periods=20).median().shift(1).to_numpy(dtype=np.float64)
    )
    spread_ok = np.isfinite(roll20d_med_spread) & (spr <= (1.25 * roll20d_med_spread + 1e-9))

    return SymbolTFData(
        symbol=sym,
        tf=tf_name,
        bar_sec=bar_sec,
        point=point,
        swap_long=swap_long,
        swap_short=swap_short,
        dt=dt,
        ts_sec=ts_sec,
        day_num=day_num,
        dow=dow,
        open=o,
        high=h,
        low=lo,
        close=c,
        spread=spr,
        contig_prev=contig_prev,
        r_1bar=r_1bar,
        diff_1bar=diff_1bar,
        atr14=atr14,
        donch_hi_20_prev=donch_hi_20_prev,
        donch_lo_20_prev=donch_lo_20_prev,
        active_hour=active_hour,
        is_mask=is_mask,
        roll20d_med_spread=roll20d_med_spread,
        spread_ok=spread_ok,
    )


def compute_swap_px(
    entry_idx: int,
    exit_idx: int,
    direction: int,
    data: SymbolTFData,
) -> float:
    """Compute overnight swap in price units (triple Wednesday swap)."""
    d_in = int(data.day_num[entry_idx])
    d_out = int(data.day_num[exit_idx])
    n_days = d_out - d_in
    if n_days <= 0:
        return 0.0
    swap_pts = data.swap_long if direction > 0 else data.swap_short
    if swap_pts == 0.0:
        return 0.0
    dow_in = int(data.dow[entry_idx])
    nights = 0
    for off in range(n_days):
        cur_dow = (dow_in + off) % 7
        nights += 3 if cur_dow == 2 else 1
    return nights * swap_pts * data.point


def simulate_trades(
    sig_indices: np.ndarray,
    sig_dirs: np.ndarray,
    data: SymbolTFData,
    hold_bars: int = MAX_HOLD_BARS,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Simulate non-overlapping trades entered at open[t+1].

    Returns (entry_dt, gross_pnl_px, sl_dist_px, entry_spread_px, swap_px).
    """
    n = len(data.close)
    o = data.open
    h = data.high
    lo = data.low
    c = data.close
    ts = data.ts_sec
    spr = data.spread
    pt = data.point
    dt = data.dt
    atr_arr = data.atr14
    active = data.active_hour
    spr_ok = data.spread_ok
    bsec = data.bar_sec

    out_dt = []
    out_gpnl = []
    out_sl = []
    out_spr_px = []
    out_swap_px = []

    free_bar = 0
    for k in range(len(sig_indices)):
        t = int(sig_indices[k])
        if t < free_bar:
            continue
        entry_idx = t + 1
        if entry_idx + hold_bars >= n:
            continue
        if ts[entry_idx] - ts[t] != bsec:
            continue
        if not (active[entry_idx] and spr_ok[entry_idx]):
            continue
        atr = atr_arr[t]
        if not (np.isfinite(atr) and atr > 0.0):
            continue

        d = int(sig_dirs[k])
        entry_px = o[entry_idx]
        sl_dist = SL_MULT * atr
        sl_px = entry_px - d * sl_dist
        tp_px = entry_px + d * (TP_MULT * atr)

        gpnl = 0.0
        exit_idx = entry_idx + hold_bars - 1
        done = False

        for j in range(entry_idx, entry_idx + hold_bars):
            if j > entry_idx and ts[j] - ts[j - 1] > bsec:
                gpnl = d * (c[j - 1] - entry_px)
                exit_idx = j - 1
                done = True
                break
            hit_sl = (lo[j] <= sl_px) if d > 0 else (h[j] >= sl_px)
            if hit_sl:
                gpnl = -sl_dist
                exit_idx = j
                done = True
                break
            hit_tp = (h[j] >= tp_px) if d > 0 else (lo[j] <= tp_px)
            if hit_tp:
                gpnl = TP_MULT * atr
                exit_idx = j
                done = True
                break

        if not done:
            gpnl = d * (c[exit_idx] - entry_px)

        sw_px = compute_swap_px(entry_idx, exit_idx, d, data)

        out_dt.append(dt[entry_idx])
        out_gpnl.append(gpnl)
        out_sl.append(sl_dist)
        out_spr_px.append(spr[entry_idx] * pt)
        out_swap_px.append(sw_px)
        free_bar = exit_idx + 1

    if not out_dt:
        empty_dt = np.array([], dtype="datetime64[s]")
        empty_f = np.array([], dtype=np.float64)
        return empty_dt, empty_f, empty_f, empty_f, empty_f

    return (
        np.array(out_dt, dtype="datetime64[s]"),
        np.array(out_gpnl, dtype=np.float64),
        np.array(out_sl, dtype=np.float64),
        np.array(out_spr_px, dtype=np.float64),
        np.array(out_swap_px, dtype=np.float64),
    )


def calc_metrics(pnl: np.ndarray, sl_dist: np.ndarray) -> dict[str, float | int]:
    """Compute N, WR, PF, ExpR, t-stat, and two-sided p-value on R-multiples."""
    n = int(len(pnl))
    if n == 0:
        return {
            "n": 0,
            "wr": float("nan"),
            "pf": float("nan"),
            "exp_r": float("nan"),
            "t_stat": float("nan"),
            "p_val": float("nan"),
        }
    r_vals = pnl / sl_dist
    wr = float(np.mean(pnl > 0.0))
    gp = float(np.sum(pnl[pnl > 0.0]))
    gl = float(-np.sum(pnl[pnl < 0.0]))
    pf = gp / gl if gl > 1e-12 else (float("inf") if gp > 0.0 else 0.0)
    exp_r = float(np.mean(r_vals))

    if n >= 2:
        sd = float(np.std(r_vals, ddof=1))
        if sd > 1e-12:
            t_stat = float(exp_r / (sd / np.sqrt(n)))
            p_val = float(2.0 * stats.t.sf(abs(t_stat), df=n - 1))
        else:
            t_stat = 0.0
            p_val = 1.0
    else:
        t_stat = float("nan")
        p_val = float("nan")

    return {
        "n": n,
        "wr": wr,
        "pf": pf,
        "exp_r": exp_r,
        "t_stat": t_stat,
        "p_val": p_val,
    }


def evaluate_setup(
    family: str,
    setup: str,
    symbol: str,
    tf: str,
    entry_dt: np.ndarray,
    gpnl: np.ndarray,
    sl_dist: np.ndarray,
    spr_px: np.ndarray,
    swap_px: np.ndarray,
) -> dict:
    """Evaluate Gross, Net_ECN (0.35x + 15% slip + swap), and Net_Std (1.0x + 15% slip + swap)."""
    splits = {
        "IS": entry_dt < IS_END,
        "VALID": (entry_dt >= IS_END) & (entry_dt < VALID_END),
        "HOLDOUT": entry_dt >= VALID_END,
    }
    res: dict[str, object] = {
        "family": family,
        "setup": setup,
        "symbol": symbol,
        "tf": tf,
    }
    for split_name, mask in splits.items():
        g_sub = gpnl[mask]
        sl_sub = sl_dist[mask]
        spr_sub = spr_px[mask]
        sw_sub = swap_px[mask]

        ecn_sub = g_sub - (ECN_FRAC * SLIP_MULT * spr_sub) + sw_sub
        std_sub = g_sub - (SLIP_MULT * spr_sub) + sw_sub

        res[f"{split_name}_Gross"] = calc_metrics(g_sub, sl_sub)
        res[f"{split_name}_Net_ECN"] = calc_metrics(ecn_sub, sl_sub)
        res[f"{split_name}_Net_Std"] = calc_metrics(std_sub, sl_sub)

        if len(g_sub) > 0:
            res[f"{split_name}_spr_r"] = float(np.mean((SLIP_MULT * spr_sub) / sl_sub))
            res[f"{split_name}_swap_r"] = float(np.mean(sw_sub / sl_sub))
            res[f"{split_name}_overnight_pct"] = float(np.mean(sw_sub != 0.0) * 100.0)
        else:
            res[f"{split_name}_spr_r"] = float("nan")
            res[f"{split_name}_swap_r"] = float("nan")
            res[f"{split_name}_overnight_pct"] = float("nan")

    res["surv_ecn"] = all(
        np.isfinite(res[f"{sp}_Net_ECN"]["exp_r"]) and res[f"{sp}_Net_ECN"]["exp_r"] > 0.0
        for sp in ("IS", "VALID", "HOLDOUT")
    )
    res["surv_std"] = all(
        np.isfinite(res[f"{sp}_Net_Std"]["exp_r"]) and res[f"{sp}_Net_Std"]["exp_r"] > 0.0
        for sp in ("IS", "VALID", "HOLDOUT")
    )
    return res


def apply_bh_fdr(results: list[dict], cost_key: str, q_thresh: float = FDR_Q) -> None:
    """Apply Benjamini-Hochberg FDR on VALID (N >= MIN_VALID_N) for a cost tier."""
    eligible = [
        r
        for r in results
        if r[f"VALID_{cost_key}"]["n"] >= MIN_VALID_N
        and np.isfinite(r[f"VALID_{cost_key}"]["p_val"])
    ]
    for r in results:
        r[f"fdr_q_{cost_key}"] = float("nan")
        r[f"fdr_pass_{cost_key}"] = False

    m = len(eligible)
    if m == 0:
        return

    pvals = np.array([r[f"VALID_{cost_key}"]["p_val"] for r in eligible], dtype=np.float64)
    order = np.argsort(pvals)
    sorted_p = pvals[order]
    ranks = np.arange(1, m + 1, dtype=np.float64)
    raw_q = sorted_p * m / ranks
    bh_q = np.minimum.accumulate(raw_q[::-1])[::-1]
    bh_q = np.minimum(bh_q, 1.0)

    for rank_idx, orig_idx in enumerate(order):
        r = eligible[orig_idx]
        q_val = float(bh_q[rank_idx])
        r[f"fdr_q_{cost_key}"] = q_val
        exp_r = r[f"VALID_{cost_key}"]["exp_r"]
        r[f"fdr_pass_{cost_key}"] = bool(q_val < q_thresh and np.isfinite(exp_r) and exp_r > 0.0)


def run_family1_breakout_pullback(data_map: dict[tuple[str, str], SymbolTFData]) -> list[dict]:
    """Family 1: 20-bar Donchian breakout at t-1 followed by 1-bar pullback at t (M15, H1)."""
    results: list[dict] = []
    for sym in ALL_SYMBOLS:
        for tf_name, _, bsec in TIMEFRAMES:
            d = data_map[(sym, tf_name)]
            n = len(d.close)
            contig_t1 = np.zeros(n, dtype=bool)
            contig_t1[1:] = (d.ts_sec[1:] - d.ts_sec[:-1]) == bsec

            close_prev = np.full(n, np.nan, dtype=np.float64)
            close_prev[1:] = d.close[:-1]

            valid = (
                contig_t1
                & np.isfinite(d.donch_hi_20_prev)
                & np.isfinite(d.donch_lo_20_prev)
                & np.isfinite(close_prev)
            )
            long_sig = valid & (close_prev > d.donch_hi_20_prev) & (d.close < close_prev)
            short_sig = valid & (close_prev < d.donch_lo_20_prev) & (d.close > close_prev)

            sig_mask = long_sig | short_sig
            sig_idx = np.flatnonzero(sig_mask)
            sig_dirs = np.where(long_sig[sig_idx], 1, -1).astype(np.int32)

            edt, gpnl, sl_d, spr_px, sw_px = simulate_trades(sig_idx, sig_dirs, d, MAX_HOLD_BARS)
            setup_name = f"{sym} {tf_name} Donch20+Pullback1"
            results.append(
                evaluate_setup(
                    "F1_Breakout_Pullback",
                    setup_name,
                    sym,
                    tf_name,
                    edt,
                    gpnl,
                    sl_d,
                    spr_px,
                    sw_px,
                )
            )
    return results


def run_family2_shock_3atr(data_map: dict[tuple[str, str], SymbolTFData]) -> list[dict]:
    """Family 2: Shock_3ATR_Fade & Shock_3ATR_Follow (|r_1bar| > 3.0 * ATR14[t-1]) (M15, H1)."""
    results: list[dict] = []
    for sym in ALL_SYMBOLS:
        for tf_name, _, _ in TIMEFRAMES:
            d = data_map[(sym, tf_name)]
            n = len(d.close)
            atr_prev = np.full(n, np.nan, dtype=np.float64)
            atr_prev[1:] = d.atr14[:-1]

            valid = (
                d.contig_prev
                & np.isfinite(d.diff_1bar)
                & np.isfinite(atr_prev)
                & (atr_prev > 0.0)
                & (np.abs(d.diff_1bar) > 3.0 * atr_prev)
            )
            sig_idx = np.flatnonzero(valid)
            raw_signs = np.sign(d.diff_1bar[sig_idx]).astype(np.int32)

            for mode, mult in [("Follow", 1), ("Fade", -1)]:
                dirs = raw_signs * mult
                edt, gpnl, sl_d, spr_px, sw_px = simulate_trades(sig_idx, dirs, d, MAX_HOLD_BARS)
                setup_name = f"{sym} {tf_name} Shock3ATR_{mode}"
                results.append(
                    evaluate_setup(
                        f"F2_Shock_3ATR_{mode}",
                        setup_name,
                        sym,
                        tf_name,
                        edt,
                        gpnl,
                        sl_d,
                        spr_px,
                        sw_px,
                    )
                )
    return results


def run_family3_cross_asset(
    data_map: dict[tuple[str, str], SymbolTFData],
) -> tuple[list[dict], list[str]]:
    """Family 3: CrossAsset_LeadLag (USA500 or BTCUSD |r_1bar| > IS_p95 Fade/Follow on M15)."""
    results: list[dict] = []
    notes: list[str] = []

    for leader_sym in LEADERS:
        ldr = data_map[(leader_sym, "M15")]
        is_abs_r = np.abs(ldr.r_1bar[ldr.is_mask & ldr.active_hour])
        is_abs_r = is_abs_r[np.isfinite(is_abs_r)]
        is_p95 = float(np.percentile(is_abs_r, 95))
        notes.append(
            f"Leader `{leader_sym}` M15 `IS_p95(|r_1bar|)` = `{is_p95:.6f}` ({is_p95 * 100:.4f}%)"
        )

        sig_mask = ldr.active_hour & np.isfinite(ldr.r_1bar) & (np.abs(ldr.r_1bar) > is_p95)
        sig_ts = ldr.ts_sec[sig_mask]
        sig_signs = np.sign(ldr.r_1bar[sig_mask]).astype(np.int32)

        for target_sym in ALL_SYMBOLS:
            if target_sym == leader_sym:
                continue
            tgt = data_map[(target_sym, "M15")]
            pos = np.searchsorted(tgt.ts_sec, sig_ts)
            clipped = np.minimum(pos, len(tgt.ts_sec) - 1)
            valid = (pos < len(tgt.ts_sec)) & (tgt.ts_sec[clipped] == sig_ts)
            tgt_idx = pos[valid]
            tgt_signs = sig_signs[valid]

            for mode, mult in [("Follow", 1), ("Fade", -1)]:
                dirs = tgt_signs * mult
                edt, gpnl, sl_d, spr_px, sw_px = simulate_trades(
                    tgt_idx, dirs, tgt, MAX_HOLD_BARS
                )
                setup_name = f"{leader_sym}->{target_sym} M15 {mode}"
                results.append(
                    evaluate_setup(
                        "F3_CrossAsset_LeadLag",
                        setup_name,
                        target_sym,
                        "M15",
                        edt,
                        gpnl,
                        sl_d,
                        spr_px,
                        sw_px,
                    )
                )
    return results, notes


def fmt_m(m: dict[str, float | int]) -> str:
    """Format (N, WR, PF, ExpR, t, p) for markdown tables."""
    n = m["n"]
    if n == 0:
        return "0 | - | - | - | - | -"
    pf_s = f"{m['pf']:.2f}" if np.isfinite(m["pf"]) else "inf"
    return (
        f"{n} | {m['wr'] * 100:.1f}% | {pf_s} | {m['exp_r']:+.4f} | "
        f"{m['t_stat']:+.2f} | {m['p_val']:.4f}"
    )


def build_report(
    data_map: dict[tuple[str, str], SymbolTFData],
    all_results: list[dict],
    f3_notes: list[str],
) -> str:
    """Build full markdown report with summary, FDR checks, family tables, and diagnosis."""
    lines: list[str] = []
    lines.append("# M15 & H1 Fast-Swing / Intraday Scalping Research Report")
    lines.append("")
    lines.append("## 1. Experiment Design & Universe")
    lines.append(
        "- **Data**: 11 MT5 pairs (`*_M1.csv` + `*_spec.csv`) resampled to **M15** "
        "(`15min`, `900s`) and **H1** (`1h`, `3600s`), left-labeled; "
        "entry spread = first M1 bar spread of entry bar."
    )
    lines.append(
        "- **Splits**: `IS` (`< 2024-01-01`), `VALID` (`2024-01-01 .. 2025-06-30`), "
        "`HOLDOUT` (`>= 2025-07-01`)."
    )
    lines.append(
        "- **Adaptive Rolling SpreadGate**: Strictly causal "
        "`entry_spread <= 1.25 * rolling_20d_med_spread + 1e-9` (shifted 1 bar)."
    )
    lines.append(
        "- **Active Hours**: `09:00..21:00` server time for indices/FX/metals/oil; "
        "`00:00..23:59` for `BTCUSD`, `ETHUSD`."
    )
    lines.append(
        "- **Execution & Risk**: Market entry at `t+1` open (contiguous bar), "
        "`SL = 1.5 * ATR14[t]`, `TP = 2.5 * ATR14[t]`, `MaxHold = 8 bars` "
        "(`2h` on M15, `8h` on H1), conservative SL-first intrabar ordering, "
        "non-overlapping per setup."
    )
    lines.append(
        "- **Cost Tiers**: `Gross` (`0`), `Net_ECN` (`0.35x` spread + `15%` slip + "
        "overnight swap), `Net_Std` (`1.0x` spread + `15%` slip + overnight swap "
        "from `*_spec.csv`, triple Wednesday)."
    )
    lines.append(
        f"- **Multiple-Testing Control**: Benjamini-Hochberg FDR (`q < {FDR_Q:.2f}`) applied on "
        f"`VALID` (`N >= {MIN_VALID_N}`), then checked once on `HOLDOUT`."
    )
    lines.append("")

    lines.append("### Universe & Adaptive Rolling SpreadGate Pass Rates")
    lines.append(
        "| Symbol | TF | Point | Bars | Active Hours | Med Roll20d Spr (IS/VAL/HO pts) | "
        "Gate Pass (IS / VAL / HO) |"
    )
    lines.append("|---|---|---:|---:|---|---|---|")
    for sym in ALL_SYMBOLS:
        for tf_name, _, _ in TIMEFRAMES:
            d = data_map[(sym, tf_name)]
            hrs = "00:00..23:59" if sym in CRYPTO_SYMBOLS else "09:00..21:00"
            va_m = (d.dt >= IS_END) & (d.dt < VALID_END)
            ho_m = d.dt >= VALID_END
            p_is = float(np.mean(d.spread_ok[d.is_mask & d.active_hour]) * 100.0)
            p_va = float(np.mean(d.spread_ok[va_m & d.active_hour]) * 100.0)
            p_ho = float(np.mean(d.spread_ok[ho_m & d.active_hour]) * 100.0)
            s_is = float(np.nanmedian(d.roll20d_med_spread[d.is_mask & d.active_hour]))
            s_va = float(np.nanmedian(d.roll20d_med_spread[va_m & d.active_hour]))
            s_ho = float(np.nanmedian(d.roll20d_med_spread[ho_m & d.active_hour]))
            lines.append(
                f"| {sym} | {tf_name} | {d.point:.6f} | {len(d.close):,} | {hrs} | "
                f"{s_is:.1f} / {s_va:.1f} / {s_ho:.1f} | "
                f"{p_is:.1f}% / {p_va:.1f}% / {p_ho:.1f}% |"
            )
    lines.append("")
    lines.append("**IS Signal Thresholds**:")
    for note in f3_notes:
        lines.append(f"- {note}")
    lines.append("")

    # Section 2: BH-FDR & HOLDOUT Check
    fdr_std = [r for r in all_results if r["fdr_pass_Net_Std"]]
    fdr_ecn = [r for r in all_results if r["fdr_pass_Net_ECN"]]
    surv_std = [r for r in all_results if r["surv_std"]]
    surv_ecn = [r for r in all_results if r["surv_ecn"]]

    lines.append("## 2. Benjamini-Hochberg FDR (`q < 0.10` on VALID `N >= 30`) & HOLDOUT Check")
    lines.append(
        f"- Total setups evaluated: **{len(all_results)}** | "
        f"`Net_Std` BH-FDR pass on VALID: **{len(fdr_std)}** | "
        f"`Net_ECN` BH-FDR pass on VALID: **{len(fdr_ecn)}**"
    )
    lines.append(
        f"- Cross-split `ExpR > 0` (IS, VALID, HOLDOUT): "
        f"`Net_Std` = **{len(surv_std)}** | `Net_ECN` = **{len(surv_ecn)}**"
    )
    lines.append("")

    for label, subset, cost_key in [
        ("Net_Std BH-FDR (`q < 0.10` on VALID)", fdr_std, "Net_Std"),
        ("Net_ECN BH-FDR (`q < 0.10` on VALID)", fdr_ecn, "Net_ECN"),
    ]:
        lines.append(f"### {label}")
        if subset:
            lines.append(
                "| Family | Setup | VALID q | Split | N | WR | PF | ExpR | t-stat | p-value | "
                "SprCost(R) | Swap(R) |"
            )
            lines.append("|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
            for r in sorted(subset, key=lambda x: x[f"fdr_q_{cost_key}"]):
                qv = r[f"fdr_q_{cost_key}"]
                for sp in ("IS", "VALID", "HOLDOUT"):
                    m_str = fmt_m(r[f"{sp}_{cost_key}"])
                    spr_r = r[f"{sp}_spr_r"]
                    sw_r = r[f"{sp}_swap_r"]
                    spr_s = f"{spr_r:.4f}" if np.isfinite(spr_r) else "-"
                    sw_s = f"{sw_r:+.4f}" if np.isfinite(sw_r) else "-"
                    lines.append(
                        f"| {r['family']} | {r['setup']} | {qv:.4f} | {sp} | {m_str} | "
                        f"{spr_s} | {sw_s} |"
                    )
        else:
            lines.append(f"No setup passed BH-FDR (`q < {FDR_Q:.2f}`) on VALID for `{cost_key}`.")
        lines.append("")

    if surv_std or surv_ecn:
        lines.append("### Cross-Split Survivors (`ExpR > 0` in IS, VALID, HOLDOUT)")
        lines.append(
            "| Family | Setup | Tier | Split | N | WR | PF | ExpR | t-stat | p-value |"
        )
        lines.append("|---|---|---|---|---:|---:|---:|---:|---:|---:|")
        seen = set()
        for r in surv_std + surv_ecn:
            key = (r["family"], r["setup"])
            if key in seen:
                continue
            seen.add(key)
            for tier in ("Net_Std", "Net_ECN"):
                if r["surv_std"] and tier == "Net_Std" or r["surv_ecn"] and tier == "Net_ECN":
                    for sp in ("IS", "VALID", "HOLDOUT"):
                        lines.append(
                            f"| {r['family']} | {r['setup']} | {tier} | {sp} | "
                            f"{fmt_m(r[f'{sp}_{tier}'])} |"
                        )
        lines.append("")

    # Section 3-5: Full Family Tables
    family_sections = [
        (
            ["F1_Breakout_Pullback"],
            "3. Family 1: Breakout_Pullback (20-Bar Donchian + 1-Bar Pullback, M15 & H1)",
        ),
        (
            ["F2_Shock_3ATR_Follow", "F2_Shock_3ATR_Fade"],
            "4. Family 2: Shock_3ATR_Follow & Shock_3ATR_Fade "
            "(|r_1bar| > 3.0 * ATR14[t-1], M15 & H1)",
        ),
        (
            ["F3_CrossAsset_LeadLag"],
            "5. Family 3: CrossAsset_LeadLag (USA500 / BTCUSD |r_1bar| > IS_p95, M15)",
        ),
    ]

    for fam_keys, title in family_sections:
        fam_rows = [r for r in all_results if r["family"] in fam_keys]
        lines.append(f"## {title}")
        lines.append(
            "| Setup | Split | Cost | N | WR | PF | ExpR | t-stat | p-value | VALID q |"
        )
        lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
        for r in fam_rows:
            for sp in ("IS", "VALID", "HOLDOUT"):
                for cost in ("Gross", "Net_ECN", "Net_Std"):
                    m_str = fmt_m(r[f"{sp}_{cost}"])
                    if cost in ("Net_ECN", "Net_Std") and sp == "VALID":
                        qv = r[f"fdr_q_{cost}"]
                        q_s = f"{qv:.4f}" if np.isfinite(qv) else "-"
                    else:
                        q_s = "-"
                    lines.append(f"| {r['setup']} | {sp} | {cost} | {m_str} | {q_s} |")
        lines.append("")

    # Section 6: Diagnosis & Next Methodology
    n30_all = [
        r
        for r in all_results
        if r["IS_Net_Std"]["n"] >= MIN_VALID_N
        and r["VALID_Net_Std"]["n"] >= MIN_VALID_N
        and r["HOLDOUT_Net_Std"]["n"] >= MIN_VALID_N
    ]
    gross_3split = [
        r
        for r in n30_all
        if all(
            np.isfinite(r[f"{sp}_Gross"]["exp_r"]) and r[f"{sp}_Gross"]["exp_r"] > 0.0
            for sp in ("IS", "VALID", "HOLDOUT")
        )
    ]

    def _best_by(rows: list[dict], split: str, cost: str) -> dict | None:
        valid_rows = [r for r in rows if np.isfinite(r[f"{split}_{cost}"]["exp_r"])]
        if not valid_rows:
            return None
        return max(valid_rows, key=lambda x: x[f"{split}_{cost}"]["exp_r"])

    best_ho_std = _best_by(n30_all, "HOLDOUT", "Net_Std")
    best_ho_ecn = _best_by(n30_all, "HOLDOUT", "Net_ECN")
    best_ho_gross = _best_by(n30_all, "HOLDOUT", "Gross")

    # Average spread drag in R-units across M15 vs H1
    m15_spr_r = [
        r["VALID_spr_r"]
        for r in all_results
        if r["tf"] == "M15" and np.isfinite(r["VALID_spr_r"])
    ]
    h1_spr_r = [
        r["VALID_spr_r"]
        for r in all_results
        if r["tf"] == "H1" and np.isfinite(r["VALID_spr_r"])
    ]
    m15_sw_r = [
        r["VALID_swap_r"]
        for r in all_results
        if r["tf"] == "M15" and np.isfinite(r["VALID_swap_r"])
    ]
    h1_sw_r = [
        r["VALID_swap_r"]
        for r in all_results
        if r["tf"] == "H1" and np.isfinite(r["VALID_swap_r"])
    ]

    lines.append("## 6. Diagnosis & Next Methodology")
    lines.append(
        f"- **Summary Counts**: Across **{len(all_results)}** setups (**{len(n30_all)}** with "
        f"`N >= {MIN_VALID_N}` in all 3 splits), **{len(gross_3split)}** achieved `Gross ExpR > 0` "
        f"in all 3 splits, **{len(surv_ecn)}** survived `Net_ECN` (`0.35x` spread + `15%` slip "
        f"+ swap), and **{len(surv_std)}** survived `Net_Std` (`1.0x` spread + `15%` slip + swap)."
    )
    lines.append(
        f"- **BH-FDR (`q < {FDR_Q:.2f}` on VALID `N >= {MIN_VALID_N}`)**: "
        f"**{len(fdr_std)}** setups passed under `Net_Std` and **{len(fdr_ecn)}** passed "
        f"under `Net_ECN`."
    )
    if m15_spr_r and h1_spr_r:
        lines.append(
            f"- **Spread & Swap Drag in R-Units (VALID)**: Mean `Net_Std` spread+slip cost was "
            f"`{np.mean(m15_spr_r):.4f} R` on `M15` vs `{np.mean(h1_spr_r):.4f} R` on `H1`; "
            f"mean overnight swap impact was `{np.mean(m15_sw_r):+.4f} R` on `M15` vs "
            f"`{np.mean(h1_sw_r):+.4f} R` on `H1`."
        )
    if best_ho_gross is not None:
        m = best_ho_gross["HOLDOUT_Gross"]
        lines.append(
            f"- **Best HOLDOUT Gross (`N >= {MIN_VALID_N}`)**: `{best_ho_gross['setup']}` "
            f"(`ExpR = {m['exp_r']:+.4f}`, `N = {m['n']}`, `t = {m['t_stat']:+.2f}`, "
            f"`p = {m['p_val']:.4f}`)."
        )
    if best_ho_ecn is not None:
        m = best_ho_ecn["HOLDOUT_Net_ECN"]
        lines.append(
            f"- **Best HOLDOUT Net_ECN (`N >= {MIN_VALID_N}`)**: `{best_ho_ecn['setup']}` "
            f"(`ExpR = {m['exp_r']:+.4f}`, `N = {m['n']}`, `t = {m['t_stat']:+.2f}`, "
            f"`p = {m['p_val']:.4f}`)."
        )
    if best_ho_std is not None:
        m = best_ho_std["HOLDOUT_Net_Std"]
        lines.append(
            f"- **Best HOLDOUT Net_Std (`N >= {MIN_VALID_N}`)**: `{best_ho_std['setup']}` "
            f"(`ExpR = {m['exp_r']:+.4f}`, `N = {m['n']}`, `t = {m['t_stat']:+.2f}`, "
            f"`p = {m['p_val']:.4f}`)."
        )
    lines.append(
        "- **Next Methodology**: "
        "(1) Any setup passing BH-FDR on `VALID` and holding positive `ExpR` on `HOLDOUT` "
        "should be validated with M1-tick/intrabar path fidelity and session-conditioned "
        "filtering; (2) if `Net_Std` remains negative while `Net_ECN` or `Gross` is positive, "
        "test limit-order pullback entries (`open[t+1] - k * spread`) or shift to `H4/D1` "
        "swing horizons where spread-to-ATR drops below `0.03 R`; (3) avoid unconditioned "
        "`Breakout_Pullback` / `Shock_3ATR` / `CrossAsset_LeadLag` rules on symbols where "
        "spread drag exceeds gross edge."
    )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    print("Loading 11 MT5 M1 datasets and resampling to M15 & H1...")
    data_map: dict[tuple[str, str], SymbolTFData] = {}
    for sym in ALL_SYMBOLS:
        raw_df, pt, sw_l, sw_s = load_raw_m1(sym)
        for tf_name, rule, bsec in TIMEFRAMES:
            d = resample_tf(sym, raw_df, pt, sw_l, sw_s, tf_name, rule, bsec)
            data_map[(sym, tf_name)] = d
            va_m = (d.dt >= IS_END) & (d.dt < VALID_END)
            ho_m = d.dt >= VALID_END
            p_va = float(np.mean(d.spread_ok[va_m & d.active_hour]) * 100.0)
            p_ho = float(np.mean(d.spread_ok[ho_m & d.active_hour]) * 100.0)
            print(
                f"  {sym:8s} {tf_name:3s}: {len(d.close):6d} bars | "
                f"AdaptiveGate pass VAL={p_va:.1f}% HO={p_ho:.1f}%"
            )

    print("Running Family 1: Breakout_Pullback (M15, H1)...")
    f1_res = run_family1_breakout_pullback(data_map)
    print(f"  {len(f1_res)} setups evaluated.")

    print("Running Family 2: Shock_3ATR_Follow & Shock_3ATR_Fade (M15, H1)...")
    f2_res = run_family2_shock_3atr(data_map)
    print(f"  {len(f2_res)} setups evaluated.")

    print("Running Family 3: CrossAsset_LeadLag (M15)...")
    f3_res, f3_notes = run_family3_cross_asset(data_map)
    print(f"  {len(f3_res)} setups evaluated.")

    all_results = f1_res + f2_res + f3_res
    apply_bh_fdr(all_results, "Net_Std", FDR_Q)
    apply_bh_fdr(all_results, "Net_ECN", FDR_Q)

    fdr_std = [r for r in all_results if r["fdr_pass_Net_Std"]]
    fdr_ecn = [r for r in all_results if r["fdr_pass_Net_ECN"]]
    surv_std = [r for r in all_results if r["surv_std"]]
    surv_ecn = [r for r in all_results if r["surv_ecn"]]

    print(
        f"Total setups: {len(all_results)} | "
        f"BH-FDR VALID (q<{FDR_Q}) Net_Std={len(fdr_std)}, Net_ECN={len(fdr_ecn)} | "
        f"3-Split Survivors Net_Std={len(surv_std)}, Net_ECN={len(surv_ecn)}"
    )

    for label, group, key in [
        ("BH-FDR Net_Std", fdr_std, "Net_Std"),
        ("BH-FDR Net_ECN", fdr_ecn, "Net_ECN"),
    ]:
        for r in group:
            va = r[f"VALID_{key}"]
            ho = r[f"HOLDOUT_{key}"]
            print(
                f"  [{label}] {r['setup']} | q={r[f'fdr_q_{key}']:.4f} | "
                f"VALID={va['exp_r']:+.4f} (N={va['n']}, p={va['p_val']:.4f}) | "
                f"HOLDOUT={ho['exp_r']:+.4f} (N={ho['n']}, p={ho['p_val']:.4f})"
            )

    report_text = build_report(data_map, all_results, f3_notes)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report_text, encoding="utf-8")
    print(f"Wrote report to {REPORT_PATH}")


if __name__ == "__main__":
    main()
