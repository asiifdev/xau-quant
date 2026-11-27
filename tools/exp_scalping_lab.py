#!/usr/bin/env python3
"""
Fast-In, Fast-Out M1/M5 Scalping Lab (5-Year M1 Data).

Universe: GER40, USA100, XAUUSD, EURUSD (plus leaders USA500, XAGUSD).
Strict chronological split (broker server time = UTC+2):
  - IS:      < 2024-01-01
  - VALID:   2024-01-01 .. 2025-06-30
  - HOLDOUT: >= 2025-07-01 (no tuning on HOLDOUT)

Families tested (holds 3m..15m, non-overlapping per setup):
  1. Scalp-1: M1 Cross-Asset Impulse Lead-Lag
     - USA500 |r_1m| > IS_p95 -> USA100 & GER40 at t+1 open (Follow & Fade; 3m, 5m, 15m)
     - XAGUSD / EURUSD |r_1m| > IS_p95 -> XAUUSD at t+1 open (Follow & Fade; 3m, 5m, 15m)
  2. Scalp-2: M1 Shock Pullback / Limit-Entry Proxy
     - |r_1m| > IS_p98 during 09:00..21:00 -> 1-bar limit at 0.5*ATR_M1 pullback
       (fills only if next M1 bar touches limit; 1.5*ATR_M1 TP or 5m time-exit)
  3. Scalp-3: M1 Session-Open Micro-Momentum
     - London Open (09:00..09:15) for GER40/XAUUSD; NY Cash Open (16:30..16:45) for USA100/XAUUSD
     - 1m close breakout of first 5m range -> enter t+1 open (5m or 10m hold)

Cost tiers reported for every setup across IS / VALID / HOLDOUT:
  - Gross: 0 cost
  - ECN/Raw Proxy: 0.35 * actual entry bar spread * point * 1.15 (15% slippage)
  - Standard MT5: 1.00 * actual entry bar spread * point * 1.15 (15% slippage)
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "lab_scalping.md"

IS_END = np.datetime64("2024-01-01T00:00:00")
VALID_END = np.datetime64("2025-07-01T00:00:00")
SLIP_MULT = 1.15
ECN_SPREAD_FRAC = 0.35

ALL_SYMBOLS = ["GER40", "USA100", "XAUUSD", "EURUSD", "USA500", "XAGUSD"]
SCALP2_SYMBOLS = ["GER40", "USA100", "XAUUSD", "EURUSD"]


@dataclass
class SymbolData:
    symbol: str
    point: float
    dt: np.ndarray        # datetime64[s]
    ts_sec: np.ndarray    # int64 epoch seconds
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    spread: np.ndarray    # in MT5 points
    r_1m: np.ndarray      # simple 1m return (NaN if non-contiguous)
    contig_prev: np.ndarray  # True if ts_sec[i] - ts_sec[i-1] == 60
    atr_m1: np.ndarray    # 14-bar SMA of M1 True Range
    atr_m5: np.ndarray    # causal 14-bar SMA of M5 True Range (shifted 1 M5 bar)
    hour: np.ndarray
    minute: np.ndarray
    date_int: np.ndarray  # YYYYMMDD


def load_symbol(sym: str) -> SymbolData:
    """Load M1 CSV + spec CSV and compute causal M1/M5 ATRs."""
    sp = pd.read_csv(DATA_DIR / f"{sym}_spec.csv").set_index("key")["value"]
    point = float(sp["point"])

    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "spread"],
    )
    df = df.drop_duplicates("time").sort_values("time").reset_index(drop=True)

    ts_sec = df["time"].to_numpy(dtype=np.int64)
    dt_pd = pd.to_datetime(ts_sec, unit="s")
    dt = dt_pd.to_numpy(dtype="datetime64[s]")

    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    lo = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    spr = df["spread"].to_numpy(dtype=np.float64)

    # Contiguous 1m check & 1m return
    contig_prev = np.zeros(len(ts_sec), dtype=bool)
    contig_prev[1:] = (ts_sec[1:] - ts_sec[:-1]) == 60
    r_1m = np.full(len(ts_sec), np.nan, dtype=np.float64)
    valid_r = contig_prev & (c[:-1] if False else True)
    r_1m[1:] = np.where(valid_r[1:], (c[1:] - c[:-1]) / c[:-1], np.nan)

    # M1 ATR14 (SMA of True Range, matching MT5 iATR)
    pc = np.empty_like(c)
    pc[0] = c[0]
    pc[1:] = c[:-1]
    tr_m1 = np.maximum(h - lo, np.maximum(np.abs(h - pc), np.abs(lo - pc)))
    atr_m1 = pd.Series(tr_m1).rolling(14, min_periods=14).mean().to_numpy(dtype=np.float64)

    # Causal M5 ATR14: resample to 5min, shift by 1 M5 bar, map to M1 via floor('5min')
    m1_idx = pd.DatetimeIndex(dt_pd)
    m5 = (
        pd.DataFrame({"high": h, "low": lo, "close": c}, index=m1_idx)
        .resample("5min", label="left", closed="left")
        .agg({"high": "max", "low": "min", "close": "last"})
        .dropna()
    )
    m5_pc = m5["close"].shift(1)
    m5_tr = pd.concat(
        [
            m5["high"] - m5["low"],
            (m5["high"] - m5_pc).abs(),
            (m5["low"] - m5_pc).abs(),
        ],
        axis=1,
    ).max(axis=1)
    m5_atr_prev = m5_tr.rolling(14, min_periods=14).mean().shift(1)
    m1_bucket = m1_idx.floor("5min")
    atr_m5 = m5_atr_prev.reindex(m1_bucket).to_numpy(dtype=np.float64)

    hour = dt_pd.hour.to_numpy(dtype=np.int32)
    minute = dt_pd.minute.to_numpy(dtype=np.int32)
    date_int = (
        dt_pd.year.to_numpy(dtype=np.int32) * 10000
        + dt_pd.month.to_numpy(dtype=np.int32) * 100
        + dt_pd.day.to_numpy(dtype=np.int32)
    )

    return SymbolData(
        symbol=sym,
        point=point,
        dt=dt,
        ts_sec=ts_sec,
        open=o,
        high=h,
        low=lo,
        close=c,
        spread=spr,
        r_1m=r_1m,
        contig_prev=contig_prev,
        atr_m1=atr_m1,
        atr_m5=atr_m5,
        hour=hour,
        minute=minute,
        date_int=date_int,
    )


def simulate_market_trades(
    sig_indices: np.ndarray,
    sig_dirs: np.ndarray,
    data: SymbolData,
    atr_arr: np.ndarray,
    sl_mult: float,
    tp_mult: float | None,
    hold_bars: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Simulate non-overlapping market trades entered at open[t+1].

    Returns (entry_dt, gross_pnl, sl_dist, spread_px) for executed trades.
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

    out_dt = []
    out_gpnl = []
    out_sl = []
    out_spr_px = []

    free_bar = 0
    for k in range(len(sig_indices)):
        t = int(sig_indices[k])
        if t < free_bar:
            continue
        entry_idx = t + 1
        if entry_idx + hold_bars >= n:
            continue
        # Require entry bar to be immediately 1m after signal bar
        if ts[entry_idx] - ts[t] != 60:
            continue
        atr = atr_arr[t]
        if not (np.isfinite(atr) and atr > 0.0):
            continue

        d = int(sig_dirs[k])
        entry_px = o[entry_idx]
        sl_dist = sl_mult * atr
        sl_px = entry_px - d * sl_dist
        tp_px = entry_px + d * (tp_mult * atr) if tp_mult is not None else 0.0

        gpnl = 0.0
        exit_idx = entry_idx + hold_bars - 1
        done = False

        for j in range(entry_idx, entry_idx + hold_bars):
            # If there is a multi-minute gap (> 5 min), exit at previous bar close
            if j > entry_idx and ts[j] - ts[j - 1] > 300:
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
            if tp_mult is not None:
                hit_tp = (h[j] >= tp_px) if d > 0 else (lo[j] <= tp_px)
                if hit_tp:
                    gpnl = tp_mult * atr
                    exit_idx = j
                    done = True
                    break

        if not done:
            gpnl = d * (c[exit_idx] - entry_px)

        out_dt.append(dt[entry_idx])
        out_gpnl.append(gpnl)
        out_sl.append(sl_dist)
        out_spr_px.append(spr[entry_idx] * pt)
        free_bar = exit_idx + 1

    if not out_dt:
        empty_dt = np.array([], dtype="datetime64[s]")
        empty_f = np.array([], dtype=np.float64)
        return empty_dt, empty_f, empty_f, empty_f

    return (
        np.array(out_dt, dtype="datetime64[s]"),
        np.array(out_gpnl, dtype=np.float64),
        np.array(out_sl, dtype=np.float64),
        np.array(out_spr_px, dtype=np.float64),
    )


def simulate_limit_pullback_trades(
    sig_indices: np.ndarray,
    sig_dirs: np.ndarray,
    data: SymbolData,
    pullback_mult: float,
    sl_mult: float,
    tp_mult: float | None,
    hold_bars: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Simulate 1-bar limit pullback entries on bar t+1.

    For d > 0 (buy pullback): limit_px = close[t] - pullback_mult * atr_m1[t].
    Fills only if low[t+1] <= limit_px (for d < 0: high[t+1] >= limit_px).
    Conservative intrabar guard on fill bar t+1: check SL on t+1, allow TP from t+2.
    """
    n = len(data.close)
    h = data.high
    lo = data.low
    c = data.close
    ts = data.ts_sec
    spr = data.spread
    pt = data.point
    dt = data.dt
    atr_arr = data.atr_m1

    out_dt = []
    out_gpnl = []
    out_sl = []
    out_spr_px = []

    free_bar = 0
    for k in range(len(sig_indices)):
        t = int(sig_indices[k])
        if t < free_bar:
            continue
        fill_idx = t + 1
        if fill_idx + hold_bars >= n:
            continue
        if ts[fill_idx] - ts[t] != 60:
            continue
        atr = atr_arr[t]
        if not (np.isfinite(atr) and atr > 0.0):
            continue

        d = int(sig_dirs[k])
        limit_px = c[t] - d * (pullback_mult * atr)

        # Check if 1-bar limit fills on fill_idx
        filled = (lo[fill_idx] <= limit_px) if d > 0 else (h[fill_idx] >= limit_px)
        if not filled:
            continue

        sl_dist = sl_mult * atr
        sl_px = limit_px - d * sl_dist
        tp_px = limit_px + d * (tp_mult * atr) if tp_mult is not None else 0.0

        gpnl = 0.0
        exit_idx = fill_idx + hold_bars - 1
        done = False

        for j in range(fill_idx, fill_idx + hold_bars):
            if j > fill_idx and ts[j] - ts[j - 1] > 300:
                gpnl = d * (c[j - 1] - limit_px)
                exit_idx = j - 1
                done = True
                break
            hit_sl = (lo[j] <= sl_px) if d > 0 else (h[j] >= sl_px)
            if hit_sl:
                gpnl = -sl_dist
                exit_idx = j
                done = True
                break
            # Only allow TP from j > fill_idx so we don't assume favorable tick order on fill bar
            if tp_mult is not None and j > fill_idx:
                hit_tp = (h[j] >= tp_px) if d > 0 else (lo[j] <= tp_px)
                if hit_tp:
                    gpnl = tp_mult * atr
                    exit_idx = j
                    done = True
                    break

        if not done:
            gpnl = d * (c[exit_idx] - limit_px)

        out_dt.append(dt[fill_idx])
        out_gpnl.append(gpnl)
        out_sl.append(sl_dist)
        out_spr_px.append(spr[fill_idx] * pt)
        free_bar = exit_idx + 1

    if not out_dt:
        empty_dt = np.array([], dtype="datetime64[s]")
        empty_f = np.array([], dtype=np.float64)
        return empty_dt, empty_f, empty_f, empty_f

    return (
        np.array(out_dt, dtype="datetime64[s]"),
        np.array(out_gpnl, dtype=np.float64),
        np.array(out_sl, dtype=np.float64),
        np.array(out_spr_px, dtype=np.float64),
    )


def calc_metrics(pnl: np.ndarray, sl_dist: np.ndarray) -> tuple[int, float, float, float]:
    """Return (N, WR, PF, ExpR) for a trade array."""
    n = len(pnl)
    if n == 0:
        return 0, float("nan"), float("nan"), float("nan")
    wr = float(np.mean(pnl > 0.0))
    gp = float(np.sum(pnl[pnl > 0.0]))
    gl = float(-np.sum(pnl[pnl < 0.0]))
    pf = gp / gl if gl > 1e-12 else (float("inf") if gp > 0 else 0.0)
    exp_r = float(np.mean(pnl / sl_dist))
    return n, wr, pf, exp_r


def evaluate_trades(
    family: str,
    setup: str,
    entry_dt: np.ndarray,
    gpnl: np.ndarray,
    sl_dist: np.ndarray,
    spr_px: np.ndarray,
) -> list[dict]:
    """Compute metrics across IS/VALID/HOLDOUT and Gross/ECN/Standard cost tiers."""
    splits = {
        "IS": entry_dt < IS_END,
        "VALID": (entry_dt >= IS_END) & (entry_dt < VALID_END),
        "HOLDOUT": entry_dt >= VALID_END,
    }
    costs = {
        "Gross": 0.0,
        "ECN": ECN_SPREAD_FRAC * SLIP_MULT,
        "Std": 1.0 * SLIP_MULT,
    }
    rows = []
    for split_name, mask in splits.items():
        g_sub = gpnl[mask]
        sl_sub = sl_dist[mask]
        spr_sub = spr_px[mask]
        for cost_name, mult in costs.items():
            net_sub = g_sub - mult * spr_sub
            n, wr, pf, exp_r = calc_metrics(net_sub, sl_sub)
            rows.append(
                {
                    "family": family,
                    "setup": setup,
                    "split": split_name,
                    "cost": cost_name,
                    "n": n,
                    "wr": wr,
                    "pf": pf,
                    "exp_r": exp_r,
                }
            )
    return rows


def run_scalp1(data_map: dict[str, SymbolData]) -> tuple[list[dict], list[str]]:
    """Scalp-1: M1 Cross-Asset Impulse Lead-Lag."""
    pairs = [
        ("USA500", "USA100"),
        ("USA500", "GER40"),
        ("XAGUSD", "XAUUSD"),
        ("EURUSD", "XAUUSD"),
    ]
    rows: list[dict] = []
    notes: list[str] = []

    for leader_sym, follower_sym in pairs:
        ldr = data_map[leader_sym]
        flw = data_map[follower_sym]

        # Align leader onto follower timestamps
        ldr_idx_map = pd.Series(np.arange(len(ldr.ts_sec)), index=ldr.ts_sec)
        mapped = ldr_idx_map.reindex(flw.ts_sec).to_numpy()
        has_ldr = np.isfinite(mapped)
        ldr_pos = np.where(has_ldr, mapped, 0).astype(np.int64)

        ldr_r = np.where(has_ldr, ldr.r_1m[ldr_pos], np.nan)
        ldr_contig = np.where(has_ldr, ldr.contig_prev[ldr_pos], False)

        # IS_p95 threshold strictly on leader IS contiguous bars
        is_mask_ldr = (ldr.dt < IS_END) & ldr.contig_prev & np.isfinite(ldr.r_1m)
        p95 = float(np.percentile(np.abs(ldr.r_1m[is_mask_ldr]), 95))
        notes.append(
            f"{leader_sym}->{follower_sym}: {leader_sym} IS_p95(|r_1m|) = {p95 * 10000:.2f} bps"
        )

        sig_mask = ldr_contig & np.isfinite(ldr_r) & (np.abs(ldr_r) > p95)
        sig_indices = np.flatnonzero(sig_mask)
        base_dirs = np.sign(ldr_r[sig_indices]).astype(np.int32)

        for mode_name, dir_mult in [("Follow", 1), ("Fade", -1)]:
            dirs = base_dirs * dir_mult
            for hold in (3, 5, 15):
                for sl_m, tp_m, exit_lbl in [
                    (1.0, 1.5, "SL1.0_TP1.5"),
                    (1.0, None, "SL1.0_Time"),
                    (1.5, None, "SL1.5_Time"),
                ]:
                    dt_e, gpnl, sl_d, spr_p = simulate_market_trades(
                        sig_indices, dirs, flw, flw.atr_m5, sl_m, tp_m, hold
                    )
                    setup_name = f"{leader_sym}->{follower_sym} {mode_name} {hold}m {exit_lbl}"
                    rows.extend(evaluate_trades("Scalp-1", setup_name, dt_e, gpnl, sl_d, spr_p))

    return rows, notes


def run_scalp2(data_map: dict[str, SymbolData]) -> tuple[list[dict], list[str]]:
    """Scalp-2: M1 Shock Pullback / Limit-Entry Proxy (09:00..21:00)."""
    rows: list[dict] = []
    notes: list[str] = []

    for sym in SCALP2_SYMBOLS:
        d = data_map[sym]
        liq_mask = (d.hour >= 9) & (d.hour < 21) & d.contig_prev & np.isfinite(d.r_1m)
        is_liq_mask = liq_mask & (d.dt < IS_END)
        p98 = float(np.percentile(np.abs(d.r_1m[is_liq_mask]), 98))
        notes.append(f"{sym}: IS_p98(|r_1m|, 09..21h) = {p98 * 10000:.2f} bps")

        sig_mask = liq_mask & (np.abs(d.r_1m) > p98)
        sig_indices = np.flatnonzero(sig_mask)
        shock_dirs = np.sign(d.r_1m[sig_indices]).astype(np.int32)

        # Pullback limit in shock direction (buy dip after up shock, sell bounce after down shock)
        for sl_m, tp_m, exit_lbl in [
            (1.0, 1.5, "SL1.0_TP1.5_5m"),
            (1.0, None, "SL1.0_Time_5m"),
            (1.5, 1.5, "SL1.5_TP1.5_5m"),
        ]:
            dt_e, gpnl, sl_d, spr_p = simulate_limit_pullback_trades(
                sig_indices, shock_dirs, d, 0.5, sl_m, tp_m, 5
            )
            setup_name = f"{sym} LimitPB0.5 {exit_lbl}"
            rows.extend(evaluate_trades("Scalp-2", setup_name, dt_e, gpnl, sl_d, spr_p))

    return rows, notes


def find_session_open_breakouts(
    d: SymbolData, open_hour: int, open_min: int
) -> tuple[np.ndarray, np.ndarray]:
    """
    Find first 1m close breakout of first 5m range within a 15m session open window.

    Example: open_hour=9, open_min=0 -> 5m range is 09:00..09:04; breakout window 09:05..09:14.
    """
    min_of_day = d.hour * 60 + d.minute
    start_m = open_hour * 60 + open_min
    range_end_m = start_m + 5
    win_end_m = start_m + 15

    in_win = (min_of_day >= start_m) & (min_of_day < win_end_m)
    win_idx = np.flatnonzero(in_win)
    if len(win_idx) == 0:
        return np.array([], dtype=np.int64), np.array([], dtype=np.int32)

    dates = d.date_int[win_idx]
    mods = min_of_day[win_idx]
    h = d.high[win_idx]
    lo = d.low[win_idx]
    c = d.close[win_idx]

    sig_indices = []
    sig_dirs = []

    # Iterate over unique dates in window
    split_pts = np.flatnonzero(dates[1:] != dates[:-1]) + 1
    starts = np.concatenate(([0], split_pts))
    ends = np.concatenate((split_pts, [len(win_idx)]))

    for s, e in zip(starts, ends, strict=True):
        day_mods = mods[s:e]
        rng_mask = day_mods < range_end_m
        brk_mask = day_mods >= range_end_m
        if np.sum(rng_mask) < 3 or not np.any(brk_mask):
            continue
        rng_h = np.max(h[s:e][rng_mask])
        rng_l = np.min(lo[s:e][rng_mask])

        brk_pos = np.flatnonzero(brk_mask)
        for p in brk_pos:
            px = c[s + p]
            if px > rng_h:
                sig_indices.append(int(win_idx[s + p]))
                sig_dirs.append(1)
                break
            if px < rng_l:
                sig_indices.append(int(win_idx[s + p]))
                sig_dirs.append(-1)
                break

    return np.array(sig_indices, dtype=np.int64), np.array(sig_dirs, dtype=np.int32)


def run_scalp3(data_map: dict[str, SymbolData]) -> list[dict]:
    """Scalp-3: M1 Session-Open Micro-Momentum."""
    configs = [
        ("GER40", "LondonOpen", 9, 0),
        ("XAUUSD", "LondonOpen", 9, 0),
        ("USA100", "NYOpen", 16, 30),
        ("XAUUSD", "NYOpen", 16, 30),
    ]
    rows: list[dict] = []

    for sym, sess_lbl, oh, om in configs:
        d = data_map[sym]
        sig_indices, sig_dirs = find_session_open_breakouts(d, oh, om)
        for hold in (5, 10):
            for sl_m, tp_m, exit_lbl in [
                (1.0, 1.5, "SL1.0_TP1.5"),
                (1.0, None, "SL1.0_Time"),
                (1.5, None, "SL1.5_Time"),
            ]:
                dt_e, gpnl, sl_d, spr_p = simulate_market_trades(
                    sig_indices, sig_dirs, d, d.atr_m5, sl_m, tp_m, hold
                )
                setup_name = f"{sym} {sess_lbl} {hold}m {exit_lbl}"
                rows.extend(evaluate_trades("Scalp-3", setup_name, dt_e, gpnl, sl_d, spr_p))

    return rows


def format_pivot_table(df_fam: pd.DataFrame) -> list[str]:
    """Format a family DataFrame into a markdown table with IS/VALID/HOLDOUT x Gross/ECN/Std."""
    lines = [
        "| Setup | Split | N | Gross WR / PF / ExpR | ECN(0.35x) WR / PF / ExpR | "
        "Std(1.0x) WR / PF / ExpR |",
        "|---|---|---:|---|---|---|",
    ]
    setups = list(dict.fromkeys(df_fam["setup"].tolist()))
    for setup in setups:
        sub_s = df_fam[df_fam["setup"] == setup]
        for sp in ("IS", "VALID", "HOLDOUT"):
            sub_sp = sub_s[sub_s["split"] == sp].set_index("cost")
            n = int(sub_sp.loc["Gross", "n"])
            cells = []
            for cst in ("Gross", "ECN", "Std"):
                r = sub_sp.loc[cst]
                if n == 0 or np.isnan(r["wr"]):
                    cells.append("N/A")
                else:
                    cells.append(f"{r['wr'] * 100:.1f}% / {r['pf']:.2f} / {r['exp_r']:+.3f}")
            lines.append(
                f"| `{setup}` | {sp} | {n} | {cells[0]} | {cells[1]} | {cells[2]} |"
            )
    return lines


def build_report(
    all_rows: list[dict],
    s1_notes: list[str],
    s2_notes: list[str],
) -> str:
    """Build markdown report string."""
    df = pd.DataFrame(all_rows)

    # Identify setups with positive ExpR across all 3 splits at ECN or Std
    piv = df.pivot(index=["family", "setup", "cost"], columns="split", values="exp_r")
    piv_n = df.pivot(index=["family", "setup", "cost"], columns="split", values="n")

    ecn_survivors = piv.xs("ECN", level="cost")
    ecn_pass = ecn_survivors[
        (ecn_survivors["IS"] > 0)
        & (ecn_survivors["VALID"] > 0)
        & (ecn_survivors["HOLDOUT"] > 0)
    ]

    std_survivors = piv.xs("Std", level="cost")
    std_pass = std_survivors[
        (std_survivors["IS"] > 0)
        & (std_survivors["VALID"] > 0)
        & (std_survivors["HOLDOUT"] > 0)
    ]

    gross_survivors = piv.xs("Gross", level="cost")
    gross_pass = gross_survivors[
        (gross_survivors["IS"] > 0)
        & (gross_survivors["VALID"] > 0)
        & (gross_survivors["HOLDOUT"] > 0)
    ]

    lines = [
        "# Fast-In, Fast-Out M1/M5 Scalping Lab",
        "",
        "## Methodology & Cost Model",
        "- **Universe**: `GER40`, `USA100`, `XAUUSD`, `EURUSD` (plus leaders `USA500`, `XAGUSD`).",
        "- **Splits (Server Time UTC+2)**: `IS (< 2024-01-01)`, "
        "`VALID (2024-01-01 .. 2025-06-30)`, `HOLDOUT (>= 2025-07-01)`.",
        "- **No HOLDOUT tuning**: All percentile thresholds (`IS_p95`, `IS_p98`) "
        "calibrated strictly on `IS`.",
        "- **ATR Definitions**: `ATR_M1` = 14-bar SMA of M1 True Range; "
        "`ATR_M5` = causal 14-bar SMA of 5m True Range (shifted by 1 completed M5 bar).",
        "- **Execution**: Non-overlapping trades per setup; conservative intrabar SL-first "
        "check; contiguous 1m bar checks.",
        "- **Cost Tiers** (using actual entry bar `spread * point` + 15% slippage):",
        "  - **Gross**: `0` cost",
        "  - **ECN/Raw Proxy**: `0.35 * spread * point * 1.15`",
        "  - **Standard MT5**: `1.00 * spread * point * 1.15`",
        "",
        "## Cross-Split Survival Summary (ExpR > 0 in IS, VALID, and HOLDOUT)",
        f"- **Total Setups Tested**: **{df['setup'].nunique()}**",
        f"- **Gross Survivors (0 cost)**: **{len(gross_pass)}**",
        f"- **ECN/Raw Survivors (0.35x spread + 15% slip)**: **{len(ecn_pass)}**",
        f"- **Standard MT5 Survivors (1.0x spread + 15% slip)**: **{len(std_pass)}**",
        "",
    ]

    if len(ecn_pass) > 0:
        lines.append("### ECN/Raw Survivors Table")
        lines.append(
            "| Family | Setup | IS N / ExpR | VALID N / ExpR | HOLDOUT N / ExpR |"
        )
        lines.append("|---|---|---|---|---|")
        for (fam, setup), r in ecn_pass.iterrows():
            n_row = piv_n.loc[(fam, setup, "ECN")]
            lines.append(
                f"| {fam} | `{setup}` | {int(n_row['IS'])} / {r['IS']:+.3f} | "
                f"{int(n_row['VALID'])} / {r['VALID']:+.3f} | "
                f"{int(n_row['HOLDOUT'])} / {r['HOLDOUT']:+.3f} |"
            )
        lines.append("")

    if len(std_pass) > 0:
        lines.append("### Standard MT5 Survivors Table")
        lines.append(
            "| Family | Setup | IS N / ExpR | VALID N / ExpR | HOLDOUT N / ExpR |"
        )
        lines.append("|---|---|---|---|---|")
        for (fam, setup), r in std_pass.iterrows():
            n_row = piv_n.loc[(fam, setup, "Std")]
            lines.append(
                f"| {fam} | `{setup}` | {int(n_row['IS'])} / {r['IS']:+.3f} | "
                f"{int(n_row['VALID'])} / {r['VALID']:+.3f} | "
                f"{int(n_row['HOLDOUT'])} / {r['HOLDOUT']:+.3f} |"
            )
        lines.append("")

    lines.extend(["## Scalp-1: M1 Cross-Asset Impulse Lead-Lag", ""])
    lines.extend([f"- {n}" for n in s1_notes])
    lines.append("")
    lines.extend(format_pivot_table(df[df["family"] == "Scalp-1"]))
    lines.append("")

    lines.extend(["## Scalp-2: M1 Shock Pullback / Limit-Entry Proxy (09:00..21:00)", ""])
    lines.extend([f"- {n}" for n in s2_notes])
    lines.append("")
    lines.extend(format_pivot_table(df[df["family"] == "Scalp-2"]))
    lines.append("")

    lines.extend(["## Scalp-3: M1 Session-Open Micro-Momentum", ""])
    lines.extend(format_pivot_table(df[df["family"] == "Scalp-3"]))
    lines.append("")

    # Top gross setups for diagnosis
    top_gross = gross_survivors.sort_values("HOLDOUT", ascending=False).head(5)
    lines.extend(
        [
            "## Diagnosis & Next Methodology",
            f"- **Gross vs Net Gap**: Out of {df['setup'].nunique()} setups, "
            f"{len(gross_pass)} show positive Gross ExpR across all 3 splits, "
            f"{len(ecn_pass)} survive ECN/Raw (0.35x spread + 15% slip), and "
            f"{len(std_pass)} survive Standard MT5 spread (1.0x spread + 15% slip).",
            "- **Top Gross Setups (IS / VALID / HOLDOUT ExpR)**:",
        ]
    )
    for (fam, setup), r in top_gross.iterrows():
        std_r = std_survivors.loc[(fam, setup)]
        ecn_r = ecn_survivors.loc[(fam, setup)]
        lines.append(
            f"  - `{setup}` ({fam}): Gross=({r['IS']:+.3f}, {r['VALID']:+.3f}, "
            f"{r['HOLDOUT']:+.3f}) | ECN=({ecn_r['IS']:+.3f}, {ecn_r['VALID']:+.3f}, "
            f"{ecn_r['HOLDOUT']:+.3f}) | Std=({std_r['IS']:+.3f}, {std_r['VALID']:+.3f}, "
            f"{std_r['HOLDOUT']:+.3f})"
        )
    lines.extend(
        [
            "- **Microstructure Bottleneck**: On 3m-15m M1/M5 holds, Standard MT5 spreads "
            "(~30 pts on XAUUSD, ~120 pts on GER40, ~180 pts on USA100, ~16 pts on EURUSD) "
            "consume a large fraction of `1.0 * ATR_M5` or `1.0 * ATR_M1`, turning marginal "
            "gross edges negative under market-order execution.",
            "- **Next Methodology**:",
            "  1. Focus strictly on setups that survive **ECN/Raw** (`0.35x` spread) with "
            "limit-order / passive execution (zero-spread or maker rebate proxy) or higher "
            "signal selectivity (`IS_p99` / multi-bar exhaustion).",
            "  2. Test whether **ECN/Raw** survivors hold up on tick-level (`tick` or `M1` "
            "spread-filtered `spread <= IS_p50`) regimes where effective spread-to-ATR ratio "
            "is minimized (e.g., high-volatility NY/London overlap).",
        ]
    )

    return "\n".join(lines) + "\n"


def main() -> None:
    print("Loading M1 datasets...")
    data_map: dict[str, SymbolData] = {}
    for sym in ALL_SYMBOLS:
        data_map[sym] = load_symbol(sym)
        print(f"  {sym}: {len(data_map[sym].ts_sec):,} bars")

    print("Running Scalp-1 (Cross-Asset Lead-Lag)...")
    s1_rows, s1_notes = run_scalp1(data_map)
    print(f"  Scalp-1 rows: {len(s1_rows)}")

    print("Running Scalp-2 (M1 Shock Pullback Limit)...")
    s2_rows, s2_notes = run_scalp2(data_map)
    print(f"  Scalp-2 rows: {len(s2_rows)}")

    print("Running Scalp-3 (Session-Open Micro-Momentum)...")
    s3_rows = run_scalp3(data_map)
    print(f"  Scalp-3 rows: {len(s3_rows)}")

    all_rows = s1_rows + s2_rows + s3_rows
    report_text = build_report(all_rows, s1_notes, s2_notes)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report_text, encoding="utf-8")
    print(f"Saved report to {REPORT_PATH}")


if __name__ == "__main__":
    main()
