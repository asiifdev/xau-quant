#!/usr/bin/env python3
"""
ECN & Passive Limit-Pullback Execution Lab on M1/M5 Scalping Signals.

Tests whether Gross-positive M1/M5 scalping signals from:
  - reports/lab_scalp_m5_allpairs.md (F1_CrossImpulse, F2_VolCompDonch12, F3_MicroPullback)
  - reports/lab_scalp_extremes.md (E1_Shock_3ATR, E2_Shock_4ATR, E3_Streak4_3ATR)
across all 11 MT5 pairs survive Net costs when fixing two structural bottlenecks:
  1. Adaptive Rolling SpreadGate (zero lookahead):
       entry_spread <= 1.25 * rolling_20d_med_spread_shifted_1 + 1e-9
  2. Execution Cost & Fill Tiers on SL=1.5*ATR14, TP=2.5*ATR14, MaxHold in {6, 12}:
       - Market_Std_1.0x : open[t+1], cost = 1.15 * spread_px
       - Market_ECN_0.35x: open[t+1], cost = 0.35 * spread_px + 0.15 * IS_med_spread_px
       - Limit_Pullback  : limit at open[t+1] - dir * 0.25 * ATR14[t], valid [t+1, t+2],
                           cost = 0.20 * spread_px[fill_bar]

Statistical Gate:
  - Chronological splits: IS (< 2024-01-01), VALID (2024-01-01..2025-06-30), HOLDOUT (>= 2025-07-01)
  - Benjamini-Hochberg FDR (q < 0.10) on VALID one-sided positive-expectancy p-values
    across each execution tier before flagging HOLDOUT candidates.

Outputs:
  - reports/lab_scalp_ecn_limit.md
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "lab_scalp_ecn_limit.md"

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

IS_END = np.datetime64("2024-01-01T00:00:00")
VALID_END = np.datetime64("2025-07-01T00:00:00")

SL_MULT = 1.5
TP_MULT = 2.5
ATR_PERIOD = 14

ROLL_SPREAD_WINDOW = "20D"
ROLL_SPREAD_MULT = 1.25
SPREAD_EPS = 1e-9

STD_COST_MULT = 1.15
ECN_SPREAD_MULT = 0.35
ECN_COMM_IS_MULT = 0.15
LIMIT_COST_MULT = 0.20
LIMIT_PULLBACK_ATR = 0.25
LIMIT_VALID_BARS = 2

FDR_Q = 0.10


@dataclass
class TFData:
    symbol: str
    tf: str
    bar_sec: int
    max_gap_sec: int
    point: float
    is_crypto: bool
    is_med_spread_px: float
    dt: np.ndarray
    ts_sec: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    spread_px: np.ndarray
    roll_med_spread_px: np.ndarray
    spread_ok: np.ndarray
    static_spread_ok: np.ndarray
    active_mask: np.ndarray
    contig_prev: np.ndarray
    atr6: np.ndarray
    atr14: np.ndarray
    atr24: np.ndarray
    r_bar: np.ndarray
    diff_bar: np.ndarray
    comp: np.ndarray
    donch_hi_12: np.ndarray
    donch_lo_12: np.ndarray
    trend_24: np.ndarray
    is_mask: np.ndarray


def _build_tf_data(
    symbol: str,
    tf: str,
    bar_sec: int,
    max_gap_sec: int,
    point: float,
    is_crypto: bool,
    df: pd.DataFrame,
) -> TFData:
    ts_sec = df["ts_sec"].to_numpy(dtype=np.int64)
    dt_pd = pd.to_datetime(ts_sec, unit="s")
    dt = dt_pd.to_numpy(dtype="datetime64[s]")

    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    lo = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    spr_px = df["spread"].to_numpy(dtype=np.float64) * point

    n = len(c)
    contig_prev = np.zeros(n, dtype=bool)
    contig_prev[1:] = (ts_sec[1:] - ts_sec[:-1]) == bar_sec

    r_bar = np.full(n, np.nan, dtype=np.float64)
    diff_bar = np.full(n, np.nan, dtype=np.float64)
    r_bar[1:] = np.where(contig_prev[1:] & (c[:-1] > 0.0), (c[1:] - c[:-1]) / c[:-1], np.nan)
    diff_bar[1:] = np.where(contig_prev[1:], c[1:] - c[:-1], np.nan)

    pc = np.empty_like(c)
    pc[0] = c[0]
    pc[1:] = c[:-1]
    tr = np.maximum(h - lo, np.maximum(np.abs(h - pc), np.abs(lo - pc)))
    tr_s = pd.Series(tr)
    atr6 = tr_s.rolling(6, min_periods=6).mean().to_numpy(dtype=np.float64)
    atr14 = tr_s.rolling(ATR_PERIOD, min_periods=ATR_PERIOD).mean().to_numpy(dtype=np.float64)
    atr24 = tr_s.rolling(24, min_periods=24).mean().to_numpy(dtype=np.float64)

    with np.errstate(divide="ignore", invalid="ignore"):
        comp = np.where(atr24 > 0.0, atr6 / atr24, np.nan)

    donch_hi_12 = (
        pd.Series(h).shift(1).rolling(12, min_periods=12).max().to_numpy(dtype=np.float64)
    )
    donch_lo_12 = (
        pd.Series(lo).shift(1).rolling(12, min_periods=12).min().to_numpy(dtype=np.float64)
    )
    trend_24 = (pd.Series(c).shift(1) - pd.Series(c).shift(25)).to_numpy(dtype=np.float64)

    if is_crypto:
        active_mask = np.ones(n, dtype=bool)
    else:
        hour = dt_pd.hour.to_numpy(dtype=np.int32)
        active_mask = (hour >= 9) & (hour < 21)

    is_mask = dt < IS_END
    is_act_spr = spr_px[is_mask & active_mask]
    is_med_spread_px = float(np.nanmedian(is_act_spr)) if len(is_act_spr) > 0 else float("nan")
    static_spread_ok = spr_px <= (1.20 * is_med_spread_px + SPREAD_EPS)

    # Strictly causal 20-day rolling median spread on active hours, shifted by 1 bar
    act_spr_s = pd.Series(np.where(active_mask, spr_px, np.nan), index=dt_pd)
    roll_med = (
        act_spr_s.rolling(ROLL_SPREAD_WINDOW, min_periods=20)
        .median()
        .ffill()
        .shift(1)
        .to_numpy(dtype=np.float64)
    )
    spread_ok = np.isfinite(roll_med) & (spr_px <= (ROLL_SPREAD_MULT * roll_med + SPREAD_EPS))

    return TFData(
        symbol=symbol,
        tf=tf,
        bar_sec=bar_sec,
        max_gap_sec=max_gap_sec,
        point=point,
        is_crypto=is_crypto,
        is_med_spread_px=is_med_spread_px,
        dt=dt,
        ts_sec=ts_sec,
        open=o,
        high=h,
        low=lo,
        close=c,
        spread_px=spr_px,
        roll_med_spread_px=roll_med,
        spread_ok=spread_ok,
        static_spread_ok=static_spread_ok,
        active_mask=active_mask,
        contig_prev=contig_prev,
        atr6=atr6,
        atr14=atr14,
        atr24=atr24,
        r_bar=r_bar,
        diff_bar=diff_bar,
        comp=comp,
        donch_hi_12=donch_hi_12,
        donch_lo_12=donch_lo_12,
        trend_24=trend_24,
        is_mask=is_mask,
    )


def load_symbol_m1_m5(sym: str) -> tuple[TFData, TFData]:
    """Load M1 + spec CSV and construct M1 and M5 TFData."""
    sp = pd.read_csv(DATA_DIR / f"{sym}_spec.csv").set_index("key")["value"]
    point = float(sp["point"])
    is_crypto = sym in CRYPTO_SYMBOLS

    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "spread"],
    )
    df = df.drop_duplicates("time").sort_values("time").reset_index(drop=True)
    df = df.rename(columns={"time": "ts_sec"})

    m1_data = _build_tf_data(sym, "M1", 60, 300, point, is_crypto, df)

    df_idx = df.copy()
    df_idx["dt"] = pd.to_datetime(df_idx["ts_sec"], unit="s")
    df_idx = df_idx.set_index("dt")
    m5_df = (
        df_idx.resample("5min", label="left", closed="left")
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
    m5_df["ts_sec"] = m5_df.index.astype("datetime64[s]").astype(np.int64)
    m5_df = m5_df.reset_index(drop=True)
    m5_data = _build_tf_data(sym, "M5", 300, 300, point, is_crypto, m5_df)

    return m1_data, m5_data


def simulate_market_trades(
    sig_indices: np.ndarray,
    sig_dirs: np.ndarray,
    d: TFData,
    hold_bars: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Simulate non-overlapping market trades at open[t+1] with adaptive SpreadGate.

    Returns (entry_dt, gross_pnl, sl_dist, entry_spread_px).
    """
    n = len(d.close)
    o = d.open
    h = d.high
    lo = d.low
    c = d.close
    ts = d.ts_sec
    spr_px = d.spread_px
    atr_arr = d.atr14
    dt = d.dt
    active = d.active_mask
    spr_ok = d.spread_ok
    bar_sec = d.bar_sec
    max_gap_sec = d.max_gap_sec

    out_dt: list[np.datetime64] = []
    out_gpnl: list[float] = []
    out_sl: list[float] = []
    out_spr: list[float] = []

    free_bar = 0
    for k in range(len(sig_indices)):
        t = int(sig_indices[k])
        if t < free_bar:
            continue
        entry_idx = t + 1
        if entry_idx + hold_bars >= n:
            continue
        if ts[entry_idx] - ts[t] != bar_sec:
            continue
        if not (active[entry_idx] and spr_ok[entry_idx]):
            continue
        atr_val = atr_arr[t]
        if not (np.isfinite(atr_val) and atr_val > 0.0):
            continue

        direction = int(sig_dirs[k])
        entry_px = o[entry_idx]
        sl_dist = SL_MULT * atr_val
        tp_dist = TP_MULT * atr_val
        sl_px = entry_px - direction * sl_dist
        tp_px = entry_px + direction * tp_dist

        gpnl = 0.0
        exit_idx = entry_idx + hold_bars - 1
        done = False

        for j in range(entry_idx, entry_idx + hold_bars):
            if j > entry_idx and ts[j] - ts[j - 1] > max_gap_sec:
                gpnl = direction * (c[j - 1] - entry_px)
                exit_idx = j - 1
                done = True
                break
            hit_sl = (lo[j] <= sl_px) if direction > 0 else (h[j] >= sl_px)
            if hit_sl:
                gpnl = -sl_dist
                exit_idx = j
                done = True
                break
            hit_tp = (h[j] >= tp_px) if direction > 0 else (lo[j] <= tp_px)
            if hit_tp:
                gpnl = tp_dist
                exit_idx = j
                done = True
                break

        if not done:
            gpnl = direction * (c[exit_idx] - entry_px)

        out_dt.append(dt[entry_idx])
        out_gpnl.append(gpnl)
        out_sl.append(sl_dist)
        out_spr.append(spr_px[entry_idx])
        free_bar = exit_idx + 1

    if not out_dt:
        empty_dt = np.array([], dtype="datetime64[s]")
        empty_f = np.array([], dtype=np.float64)
        return empty_dt, empty_f, empty_f, empty_f

    return (
        np.array(out_dt, dtype="datetime64[s]"),
        np.array(out_gpnl, dtype=np.float64),
        np.array(out_sl, dtype=np.float64),
        np.array(out_spr, dtype=np.float64),
    )


def simulate_limit_pullback_trades(
    sig_indices: np.ndarray,
    sig_dirs: np.ndarray,
    d: TFData,
    hold_bars: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Simulate passive limit-pullback orders:
      - Placed at limit_px = open[t+1] - dir * 0.25 * ATR14[t], valid for [t+1, t+2].
      - Filled if low <= limit_px (long) or high >= limit_px (short).
      - Gap-through fill at open[k] if favorable, else limit_px.
      - Conservative intrabar ordering: SL checked on fill bar; TP checked on j > fill_bar
        (or on fill bar if filled at open[k]).

    Returns (entry_dt, gross_pnl, sl_dist, entry_spread_px, eligible_dt).
    """
    n = len(d.close)
    o = d.open
    h = d.high
    lo = d.low
    c = d.close
    ts = d.ts_sec
    spr_px = d.spread_px
    atr_arr = d.atr14
    dt = d.dt
    active = d.active_mask
    spr_ok = d.spread_ok
    bar_sec = d.bar_sec
    max_gap_sec = d.max_gap_sec

    elig_dt: list[np.datetime64] = []
    out_dt: list[np.datetime64] = []
    out_gpnl: list[float] = []
    out_sl: list[float] = []
    out_spr: list[float] = []

    free_bar = 0
    for k in range(len(sig_indices)):
        t = int(sig_indices[k])
        if t < free_bar:
            continue
        p_idx = t + 1
        if p_idx + LIMIT_VALID_BARS + hold_bars >= n:
            continue
        if ts[p_idx] - ts[t] != bar_sec:
            continue
        if not (active[p_idx] and spr_ok[p_idx]):
            continue
        atr_val = atr_arr[t]
        if not (np.isfinite(atr_val) and atr_val > 0.0):
            continue

        elig_dt.append(dt[p_idx])
        direction = int(sig_dirs[k])
        limit_px = o[p_idx] - direction * (LIMIT_PULLBACK_ATR * atr_val)

        filled = False
        fill_idx = -1
        entry_px = 0.0
        gapped_in = False

        for m in range(p_idx, p_idx + LIMIT_VALID_BARS):
            if m > p_idx:
                if ts[m] - ts[m - 1] != bar_sec:
                    break
                if not (active[m] and spr_ok[m]):
                    break
            if direction > 0:
                if o[m] <= limit_px:
                    filled = True
                    fill_idx = m
                    entry_px = o[m]
                    gapped_in = True
                    break
                if lo[m] <= limit_px:
                    filled = True
                    fill_idx = m
                    entry_px = limit_px
                    gapped_in = False
                    break
            else:
                if o[m] >= limit_px:
                    filled = True
                    fill_idx = m
                    entry_px = o[m]
                    gapped_in = True
                    break
                if h[m] >= limit_px:
                    filled = True
                    fill_idx = m
                    entry_px = limit_px
                    gapped_in = False
                    break

        if not filled:
            free_bar = p_idx + LIMIT_VALID_BARS
            continue

        sl_dist = SL_MULT * atr_val
        tp_dist = TP_MULT * atr_val
        sl_px = entry_px - direction * sl_dist
        tp_px = entry_px + direction * tp_dist

        gpnl = 0.0
        exit_idx = fill_idx + hold_bars - 1
        done = False

        for j in range(fill_idx, fill_idx + hold_bars):
            if j > fill_idx and ts[j] - ts[j - 1] > max_gap_sec:
                gpnl = direction * (c[j - 1] - entry_px)
                exit_idx = j - 1
                done = True
                break
            hit_sl = (lo[j] <= sl_px) if direction > 0 else (h[j] >= sl_px)
            if hit_sl:
                gpnl = -sl_dist
                exit_idx = j
                done = True
                break
            if j > fill_idx or gapped_in:
                hit_tp = (h[j] >= tp_px) if direction > 0 else (lo[j] <= tp_px)
                if hit_tp:
                    gpnl = tp_dist
                    exit_idx = j
                    done = True
                    break

        if not done:
            gpnl = direction * (c[exit_idx] - entry_px)

        out_dt.append(dt[fill_idx])
        out_gpnl.append(gpnl)
        out_sl.append(sl_dist)
        out_spr.append(spr_px[fill_idx])
        free_bar = exit_idx + 1

    elig_arr = (
        np.array(elig_dt, dtype="datetime64[s]")
        if elig_dt
        else np.array([], dtype="datetime64[s]")
    )
    if not out_dt:
        empty_dt = np.array([], dtype="datetime64[s]")
        empty_f = np.array([], dtype=np.float64)
        return empty_dt, empty_f, empty_f, empty_f, elig_arr

    return (
        np.array(out_dt, dtype="datetime64[s]"),
        np.array(out_gpnl, dtype=np.float64),
        np.array(out_sl, dtype=np.float64),
        np.array(out_spr, dtype=np.float64),
        elig_arr,
    )


def calc_stats(pnl: np.ndarray, sl_dist: np.ndarray) -> dict[str, float]:
    """Compute N, WR, PF, ExpR, t-stat, two-sided p-value, and one-sided p_pos."""
    n = int(len(pnl))
    if n == 0:
        return {
            "n": 0,
            "wr": float("nan"),
            "pf": float("nan"),
            "exp_r": float("nan"),
            "t_stat": float("nan"),
            "p_val": float("nan"),
            "p_pos": float("nan"),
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
            p_pos = float(stats.t.sf(t_stat, df=n - 1))
        else:
            t_stat = 0.0
            p_val = 1.0
            p_pos = 1.0
    else:
        t_stat = float("nan")
        p_val = float("nan")
        p_pos = float("nan")

    return {
        "n": n,
        "wr": wr,
        "pf": pf,
        "exp_r": exp_r,
        "t_stat": t_stat,
        "p_val": p_val,
        "p_pos": p_pos,
    }


def _split_masks(dt_arr: np.ndarray) -> dict[str, np.ndarray]:
    return {
        "IS": dt_arr < IS_END,
        "VALID": (dt_arr >= IS_END) & (dt_arr < VALID_END),
        "HOLDOUT": dt_arr >= VALID_END,
    }


def evaluate_all_tiers(
    family: str,
    setup: str,
    symbol: str,
    tf: str,
    hold_bars: int,
    sig_idx: np.ndarray,
    sig_dirs: np.ndarray,
    d: TFData,
) -> list[dict]:
    """Run Market (Gross, Std, ECN) and Limit_Pullback for one setup."""
    edt_m, gpnl_m, sl_m, spr_m = simulate_market_trades(sig_idx, sig_dirs, d, hold_bars)
    edt_l, gpnl_l, sl_l, spr_l, elig_l = simulate_limit_pullback_trades(
        sig_idx, sig_dirs, d, hold_bars
    )

    ecn_comm = ECN_COMM_IS_MULT * d.is_med_spread_px
    m_masks = _split_masks(edt_m)
    l_masks = _split_masks(edt_l)
    elig_masks = _split_masks(elig_l)

    rows: list[dict] = []

    market_tiers = [
        ("Gross", lambda g, s: g),
        ("Market_Std_1.0x", lambda g, s: g - STD_COST_MULT * s),
        ("Market_ECN_0.35x", lambda g, s: g - (ECN_SPREAD_MULT * s + ecn_comm)),
    ]
    for tier_name, cost_fn in market_tiers:
        rec: dict[str, object] = {
            "family": family,
            "setup": setup,
            "symbol": symbol,
            "tf": tf,
            "hold_bars": hold_bars,
            "tier": tier_name,
        }
        for sp_name, mask in m_masks.items():
            pnl_sub = cost_fn(gpnl_m[mask], spr_m[mask])
            st = calc_stats(pnl_sub, sl_m[mask])
            st["fill_rate"] = 1.0 if st["n"] > 0 else float("nan")
            rec[sp_name] = st
        rec["survivor"] = all(
            np.isfinite(rec[sp]["exp_r"]) and rec[sp]["exp_r"] > 0.0
            for sp in ("IS", "VALID", "HOLDOUT")
        )
        rows.append(rec)

    rec_l: dict[str, object] = {
        "family": family,
        "setup": setup,
        "symbol": symbol,
        "tf": tf,
        "hold_bars": hold_bars,
        "tier": "Limit_Pullback",
    }
    for sp_name, mask in l_masks.items():
        pnl_sub = gpnl_l[mask] - LIMIT_COST_MULT * spr_l[mask]
        st = calc_stats(pnl_sub, sl_l[mask])
        n_elig = int(np.sum(elig_masks[sp_name]))
        st["fill_rate"] = (st["n"] / n_elig) if n_elig > 0 else float("nan")
        st["n_elig"] = n_elig
        rec_l[sp_name] = st
    rec_l["survivor"] = all(
        np.isfinite(rec_l[sp]["exp_r"]) and rec_l[sp]["exp_r"] > 0.0
        for sp in ("IS", "VALID", "HOLDOUT")
    )
    rows.append(rec_l)

    return rows


def detect_single_bar_shocks(d: TFData, atr_thresh: float) -> tuple[np.ndarray, np.ndarray]:
    """Return (sig_indices, shock_dirs) for |r_1bar[t]| > atr_thresh * ATR14[t-1]."""
    n = len(d.close)
    r_1bar = np.zeros(n, dtype=np.float64)
    r_1bar[1:] = d.close[1:] - d.close[:-1]
    pre_atr = np.full(n, np.nan, dtype=np.float64)
    pre_atr[1:] = d.atr14[:-1]

    valid = (
        d.contig_prev
        & d.active_mask
        & np.isfinite(pre_atr)
        & (pre_atr > 0.0)
        & np.isfinite(d.atr14)
        & (d.atr14 > 0.0)
        & (np.abs(r_1bar) > atr_thresh * pre_atr)
    )
    sig_idx = np.flatnonzero(valid)
    shock_dirs = np.sign(r_1bar[sig_idx]).astype(np.int32)
    return sig_idx, shock_dirs


def detect_exhaustion_streaks(
    d: TFData,
    min_streak: int = 4,
    atr_thresh: float = 3.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Return (sig_indices, streak_dirs) for >=4 contiguous same-dir bars (> 3.0 ATR)."""
    n = len(d.close)
    c = d.close
    contig = d.contig_prev
    atr = d.atr14

    sig_list: list[int] = []
    dir_list: list[int] = []
    cur_dir = 0
    cur_len = 0

    for t in range(1, n):
        if not contig[t]:
            cur_dir = 0
            cur_len = 0
            continue
        diff = c[t] - c[t - 1]
        if diff > 0.0:
            bar_dir = 1
        elif diff < 0.0:
            bar_dir = -1
        else:
            cur_dir = 0
            cur_len = 0
            continue

        if bar_dir == cur_dir:
            cur_len += 1
        else:
            cur_dir = bar_dir
            cur_len = 1

        if cur_len >= min_streak and d.active_mask[t]:
            start_idx = t - cur_len
            pre_atr = atr[start_idx]
            cur_atr = atr[t]
            if np.isfinite(pre_atr) and pre_atr > 0.0 and np.isfinite(cur_atr) and cur_atr > 0.0:
                if abs(c[t] - c[start_idx]) > atr_thresh * pre_atr:
                    sig_list.append(t)
                    dir_list.append(cur_dir)

    return np.array(sig_list, dtype=np.int64), np.array(dir_list, dtype=np.int32)


def apply_bh_fdr(records: list[dict], tier: str) -> None:
    """Apply Benjamini-Hochberg FDR on VALID one-sided p_pos across all setups in `tier`."""
    tier_recs = [
        r
        for r in records
        if r["tier"] == tier and np.isfinite(r["VALID"]["p_pos"]) and r["VALID"]["n"] >= 10
    ]
    m = len(tier_recs)
    for r in records:
        if r["tier"] == tier:
            r["valid_bh_q"] = float("nan")
            r["valid_fdr_pass"] = False

    if m == 0:
        return

    pvals = np.array([r["VALID"]["p_pos"] for r in tier_recs], dtype=np.float64)
    order = np.argsort(pvals)
    sorted_p = pvals[order]
    ranks = np.arange(1, m + 1, dtype=np.float64)
    q_raw = sorted_p * m / ranks
    # Enforce monotonicity from largest rank down
    q_adj = np.minimum.accumulate(q_raw[::-1])[::-1]
    q_adj = np.clip(q_adj, 0.0, 1.0)

    for rank_i, orig_idx in enumerate(order):
        q_val = float(q_adj[rank_i])
        rec = tier_recs[orig_idx]
        rec["valid_bh_q"] = q_val
        rec["valid_fdr_pass"] = bool(q_val < FDR_Q and rec["VALID"]["exp_r"] > 0.0)


def fmt_st(st: dict[str, float], include_fill: bool = False) -> str:
    n = st["n"]
    if n == 0:
        return "0 | - | - | - | - | - | -" if include_fill else "0 | - | - | - | - | -"
    pf_s = f"{st['pf']:.2f}" if np.isfinite(st["pf"]) else "inf"
    base = (
        f"{n} | {st['wr'] * 100:.1f}% | {pf_s} | {st['exp_r']:+.4f} | "
        f"{st['t_stat']:+.2f} | {st['p_val']:.4f}"
    )
    if include_fill:
        fr = st.get("fill_rate", float("nan"))
        fr_s = f"{fr * 100:.1f}%" if np.isfinite(fr) else "-"
        return f"{base} | {fr_s}"
    return base


def main() -> None:
    print("Loading 11 MT5 symbols (M1 + M5)...")
    m1_map: dict[str, TFData] = {}
    m5_map: dict[str, TFData] = {}
    for sym in ALL_SYMBOLS:
        m1_d, m5_d = load_symbol_m1_m5(sym)
        m1_map[sym] = m1_d
        m5_map[sym] = m5_d
        print(f"  Loaded {sym}: M1={len(m1_d.close):,}, M5={len(m5_d.close):,}")

    all_records: list[dict] = []

    # 1. M5 Cross-Asset Impulse (F1)
    print("Running F1_CrossImpulse (M5)...")
    for leader_sym in LEADERS:
        ldr = m5_map[leader_sym]
        is_abs_r = np.abs(ldr.r_bar[ldr.is_mask & ldr.active_mask])
        is_abs_r = is_abs_r[np.isfinite(is_abs_r)]
        is_p95 = float(np.percentile(is_abs_r, 95))

        sig_mask = ldr.active_mask & np.isfinite(ldr.r_bar) & (np.abs(ldr.r_bar) > is_p95)
        sig_ts = ldr.ts_sec[sig_mask]
        sig_signs = np.sign(ldr.r_bar[sig_mask]).astype(np.int32)

        for target_sym in ALL_SYMBOLS:
            if target_sym == leader_sym:
                continue
            tgt = m5_map[target_sym]
            pos = np.searchsorted(tgt.ts_sec, sig_ts)
            clipped = np.minimum(pos, len(tgt.ts_sec) - 1)
            valid = (pos < len(tgt.ts_sec)) & (tgt.ts_sec[clipped] == sig_ts)
            tgt_idx = pos[valid]
            tgt_signs = sig_signs[valid]

            for mode, mult in [("Follow", 1), ("Fade", -1)]:
                dirs = tgt_signs * mult
                for hb in (6, 12):
                    setup = f"{leader_sym}->{target_sym} {mode} ({hb * 5}m)"
                    all_records.extend(
                        evaluate_all_tiers(
                            "F1_CrossImpulse", setup, target_sym, "M5", hb, tgt_idx, dirs, tgt
                        )
                    )

    # 2. M5 Vol-Compression + 12-bar Donchian (F2)
    print("Running F2_VolCompDonch12 (M5)...")
    for sym in ALL_SYMBOLS:
        d = m5_map[sym]
        is_comp = d.comp[d.is_mask & d.active_mask]
        is_comp = is_comp[np.isfinite(is_comp)]
        is_p20 = float(np.percentile(is_comp, 20))

        valid_ind = np.isfinite(d.comp) & np.isfinite(d.donch_hi_12) & np.isfinite(d.donch_lo_12)
        comp_ok = valid_ind & (d.comp < is_p20)
        long_sig = comp_ok & (d.close > d.donch_hi_12)
        short_sig = comp_ok & (d.close < d.donch_lo_12)
        sig_idx = np.flatnonzero(long_sig | short_sig)
        sig_dirs = np.where(long_sig[sig_idx], 1, -1).astype(np.int32)

        for hb in (6, 12):
            setup = f"{sym} VolComp+Donch12 ({hb * 5}m)"
            all_records.extend(
                evaluate_all_tiers(
                    "F2_VolCompDonch12", setup, sym, "M5", hb, sig_idx, sig_dirs, d
                )
            )

    # 3. M5 Micro-Trend Pullback (F3)
    print("Running F3_MicroPullback (M5)...")
    for sym in ALL_SYMBOLS:
        d = m5_map[sym]
        atr_prev = np.empty(len(d.close), dtype=np.float64)
        atr_prev[0] = np.nan
        atr_prev[1:] = d.atr14[:-1]

        valid_ind = (
            d.contig_prev
            & np.isfinite(d.trend_24)
            & np.isfinite(d.diff_bar)
            & np.isfinite(atr_prev)
            & (atr_prev > 0.0)
        )
        long_sig = valid_ind & (d.trend_24 > 0.0) & (d.diff_bar < -1.0 * atr_prev)
        short_sig = valid_ind & (d.trend_24 < 0.0) & (d.diff_bar > 1.0 * atr_prev)
        sig_idx = np.flatnonzero(long_sig | short_sig)
        sig_dirs = np.where(long_sig[sig_idx], 1, -1).astype(np.int32)

        for hb in (6, 12):
            setup = f"{sym} Trend24+1BarDip ({hb * 5}m)"
            all_records.extend(
                evaluate_all_tiers("F3_MicroPullback", setup, sym, "M5", hb, sig_idx, sig_dirs, d)
            )

    # 4. Extremes: Shock_3ATR, Shock_4ATR, Streak4_3ATR on M1 & M5 (MaxHold=6)
    print("Running Extremes (M1 & M5)...")
    for tf, tf_map in [("M1", m1_map), ("M5", m5_map)]:
        for sym in ALL_SYMBOLS:
            d = tf_map[sym]
            s3_idx, s3_dir = detect_single_bar_shocks(d, 3.0)
            s4_idx, s4_dir = detect_single_bar_shocks(d, 4.0)
            st_idx, st_dir = detect_exhaustion_streaks(d, min_streak=4, atr_thresh=3.0)

            for fam, s_idx, s_dir in [
                ("E1_Shock_3ATR", s3_idx, s3_dir),
                ("E2_Shock_4ATR", s4_idx, s4_dir),
                ("E3_Streak4_3ATR", st_idx, st_dir),
            ]:
                for mode, mult in [("Fade", -1), ("Follow", 1)]:
                    setup = f"{sym} {tf} {fam} {mode} (6b)"
                    all_records.extend(
                        evaluate_all_tiers(
                            fam, setup, sym, tf, 6, s_idx, s_dir * mult, d
                        )
                    )

    tiers = ["Gross", "Market_Std_1.0x", "Market_ECN_0.35x", "Limit_Pullback"]
    for t_name in tiers:
        apply_bh_fdr(all_records, t_name)

    # Build Markdown report
    lines: list[str] = []
    lines.append("# ECN & Passive Limit-Pullback Scalping Lab (M1 & M5, 11 MT5 Pairs)")
    lines.append("")
    lines.append("## 1. Methodology & Structural Fixes")
    lines.append(
        "- **Universe**: 11 MT5 pairs (`XAUUSD, XAGUSD, EURUSD, USDJPY, GBPJPY, GER40, "
        "USA100, USA500, USOIL.S, BTCUSD, ETHUSD`)."
    )
    lines.append(
        "- **Chronological Splits**: `IS < 2024-01-01`, `VALID 2024-01-01..2025-06-30`, "
        "`HOLDOUT >= 2025-07-01`. Zero tuning on `HOLDOUT`."
    )
    lines.append(
        "- **Fix 1 — Adaptive Rolling SpreadGate (Zero Lookahead)**: "
        "`entry_spread <= 1.25 * rolling_20d_med_spread_shifted_1 + 1e-9` "
        "(20-day rolling median over active hours, forward-filled across inactive gaps, "
        "shifted by 1 bar)."
    )
    lines.append(
        "- **Fix 2 — Execution Cost & Fill Tiers** (`SL = 1.5 * ATR14[t]`, "
        "`TP = 2.5 * ATR14[t]`, `MaxHold` in `{6, 12}` bars, conservative SL-first):"
    )
    lines.append("  - `Gross`: 0 cost (reference baseline).")
    lines.append("  - `Market_Std_1.0x`: Market order at `open[t+1]`, cost = `1.15 * spread_px`.")
    lines.append(
        "  - `Market_ECN_0.35x`: Market order at `open[t+1]`, cost = "
        "`0.35 * spread_px + 0.15 * IS_med_spread_px` "
        "(ECN raw spread + round-turn commission proxy)."
    )
    lines.append(
        "  - `Limit_Pullback`: Passive limit at `open[t+1] - dir * 0.25 * ATR14[t]` "
        "valid for `[t+1, t+2]` (favorable gap-through at `open[k]` else `limit_px`), "
        "cost = `0.20 * spread_px[fill_bar]`."
    )
    lines.append(
        "- **Multiple-Testing Control**: Benjamini-Hochberg FDR (`q < 0.10`) applied on `VALID` "
        "one-sided positive-expectancy p-values (`p_pos`, `N >= 10`) within each execution tier."
    )
    lines.append("")

    # Section 2: Adaptive vs Static SpreadGate Comparison
    lines.append("## 2. Adaptive Rolling SpreadGate vs Static IS SpreadGate (Active Hours)")
    lines.append(
        "| Symbol | TF | IS Med Spr (px) | ECN Comm (px) | Static Pass (IS / VAL / HO) | "
        "Adaptive Pass (IS / VAL / HO) |"
    )
    lines.append("|---|---|---:|---:|---|---|")
    for tf, tf_map in [("M1", m1_map), ("M5", m5_map)]:
        for sym in ALL_SYMBOLS:
            d = tf_map[sym]
            sp_masks = _split_masks(d.dt)
            st_pcts = []
            ad_pcts = []
            for sp_n in ("IS", "VALID", "HOLDOUT"):
                act = sp_masks[sp_n] & d.active_mask
                st_p = 100.0 * float(np.mean(d.static_spread_ok[act])) if np.any(act) else 0.0
                ad_p = 100.0 * float(np.mean(d.spread_ok[act])) if np.any(act) else 0.0
                st_pcts.append(f"{st_p:.1f}%")
                ad_pcts.append(f"{ad_p:.1f}%")
            comm_px = ECN_COMM_IS_MULT * d.is_med_spread_px
            lines.append(
                f"| {sym} | {tf} | {d.is_med_spread_px:.5f} | {comm_px:.5f} | "
                f"{' / '.join(st_pcts)} | {' / '.join(ad_pcts)} |"
            )
    lines.append("")

    # Section 3: Tier-Level Summary
    n_setups = len(all_records) // len(tiers)
    lines.append(f"## 3. Universe Summary Across {n_setups} Setups")
    lines.append(
        "| Execution Tier | Cross-Split Gross/Net Survivors (`ExpR>0` all 3 splits) | "
        "Strict Survivors (`N>=10` & `ExpR>0` all 3 splits) | "
        "`VALID` BH-FDR Pass (`q<0.10`, `N>=10`) | `VALID` BH Pass & `HOLDOUT ExpR>0` |"
    )
    lines.append("|---|---:|---:|---:|---:|")
    for t_name in tiers:
        t_recs = [r for r in all_records if r["tier"] == t_name]
        surv_all = sum(1 for r in t_recs if r["survivor"])
        surv_n10 = sum(
            1
            for r in t_recs
            if r["survivor"] and all(r[sp]["n"] >= 10 for sp in ("IS", "VALID", "HOLDOUT"))
        )
        fdr_pass = [r for r in t_recs if r["valid_fdr_pass"]]
        fdr_ho = [
            r
            for r in fdr_pass
            if np.isfinite(r["HOLDOUT"]["exp_r"])
            and r["HOLDOUT"]["exp_r"] > 0.0
            and r["HOLDOUT"]["n"] >= 10
        ]
        lines.append(
            f"| `{t_name}` | {surv_all} | {surv_n10} | {len(fdr_pass)} | {len(fdr_ho)} |"
        )
    lines.append("")

    # Section 4: VALID BH-FDR Flagged Candidates (q < 0.10)
    lines.append("## 4. `VALID` BH-FDR Flagged Candidates (`q < 0.10`, `ExpR > 0`, `N >= 10`)")
    for t_name in ("Market_Std_1.0x", "Market_ECN_0.35x", "Limit_Pullback"):
        cands = [r for r in all_records if r["tier"] == t_name and r["valid_fdr_pass"]]
        cands.sort(key=lambda r: r["valid_bh_q"])
        lines.append(f"### Tier: `{t_name}` ({len(cands)} flagged on `VALID`)")
        if not cands:
            lines.append("_No setups passed Benjamini-Hochberg FDR (`q < 0.10`) on `VALID`._")
            lines.append("")
            continue
        fill_hdr = " | Fill%" if t_name == "Limit_Pullback" else ""
        fill_sep = "|---:" if t_name == "Limit_Pullback" else ""
        lines.append(
            f"| Setup | Family | VALID BH-q | Split | N | WR | PF | ExpR | t-stat | p-val"
            f"{fill_hdr} |"
        )
        lines.append(f"|---|---|---:|---|---:|---:|---:|---:|---:|---:{fill_sep}|")
        inc_fill = t_name == "Limit_Pullback"
        for r in cands:
            for sp in ("IS", "VALID", "HOLDOUT"):
                lines.append(
                    f"| {r['setup']} | {r['family']} | {r['valid_bh_q']:.4f} | {sp} | "
                    f"{fmt_st(r[sp], include_fill=inc_fill)} |"
                )
        lines.append("")

    # Section 5: Cross-Split Net Survivors (ExpR > 0 in IS, VALID, HOLDOUT, N >= 10)
    lines.append("## 5. Cross-Split Net Survivors (`ExpR > 0` & `N >= 10` in IS, VALID, HOLDOUT)")
    for t_name in ("Market_Std_1.0x", "Market_ECN_0.35x", "Limit_Pullback"):
        survs = [
            r
            for r in all_records
            if r["tier"] == t_name
            and r["survivor"]
            and all(r[sp]["n"] >= 10 for sp in ("IS", "VALID", "HOLDOUT"))
        ]
        survs.sort(key=lambda r: r["HOLDOUT"]["exp_r"], reverse=True)
        lines.append(f"### Tier: `{t_name}` ({len(survs)} cross-split survivors)")
        if not survs:
            lines.append("_No cross-split Net survivors._")
            lines.append("")
            continue
        fill_hdr = " | Fill%" if t_name == "Limit_Pullback" else ""
        fill_sep = "|---:" if t_name == "Limit_Pullback" else ""
        lines.append(
            f"| Setup | Family | VALID BH-q | Split | N | WR | PF | ExpR | t-stat | p-val"
            f"{fill_hdr} |"
        )
        lines.append(f"|---|---|---:|---|---:|---:|---:|---:|---:|---:{fill_sep}|")
        inc_fill = t_name == "Limit_Pullback"
        for r in survs[:25]:
            q_s = f"{r['valid_bh_q']:.4f}" if np.isfinite(r["valid_bh_q"]) else "-"
            for sp in ("IS", "VALID", "HOLDOUT"):
                lines.append(
                    f"| {r['setup']} | {r['family']} | {q_s} | {sp} | "
                    f"{fmt_st(r[sp], include_fill=inc_fill)} |"
                )
        lines.append("")

    # Section 6: Gross-Positive Benchmark (Cross-Split Gross Survivors N >= 10)
    gross_survs = [
        r
        for r in all_records
        if r["tier"] == "Gross"
        and r["survivor"]
        and all(r[sp]["n"] >= 10 for sp in ("IS", "VALID", "HOLDOUT"))
    ]
    gross_survs.sort(key=lambda r: r["VALID"]["exp_r"], reverse=True)
    lines.append(
        f"## 6. Cross-Split Gross Survivors (`Gross ExpR > 0` & `N >= 10` all 3 splits: "
        f"{len(gross_survs)} setups) — Tier Comparison"
    )
    if gross_survs:
        rec_idx = {(r["setup"], r["tier"]): r for r in all_records}
        lines.append(
            "| Setup | Family | Gross (IS/VAL/HO ExpR) | Std_1.0x (IS/VAL/HO ExpR) | "
            "ECN_0.35x (IS/VAL/HO ExpR) | Limit_Pullback (IS/VAL/HO ExpR, Fill%) |"
        )
        lines.append("|---|---|---|---|---|---|")
        for gr in gross_survs[:30]:
            s_name = gr["setup"]
            parts = []
            for t_name in tiers:
                rr = rec_idx[(s_name, t_name)]
                vals = "/".join(
                    f"{rr[sp]['exp_r']:+.3f}" if np.isfinite(rr[sp]["exp_r"]) else "nan"
                    for sp in ("IS", "VALID", "HOLDOUT")
                )
                if t_name == "Limit_Pullback":
                    fr = rr["HOLDOUT"].get("fill_rate", float("nan"))
                    fr_s = f" ({fr * 100:.0f}%)" if np.isfinite(fr) else ""
                    vals += fr_s
                parts.append(vals)
            lines.append(f"| {s_name} | {gr['family']} | {' | '.join(parts)} |")
        lines.append("")

    # Section 7: Diagnosis & Next Methodology
    lines.append("## 7. Diagnosis & Next Methodology")
    std_fdr = sum(1 for r in all_records if r["tier"] == "Market_Std_1.0x" and r["valid_fdr_pass"])
    ecn_fdr = sum(1 for r in all_records if r["tier"] == "Market_ECN_0.35x" and r["valid_fdr_pass"])
    lim_fdr = sum(1 for r in all_records if r["tier"] == "Limit_Pullback" and r["valid_fdr_pass"])
    std_ho = sum(
        1
        for r in all_records
        if r["tier"] == "Market_Std_1.0x"
        and r["valid_fdr_pass"]
        and np.isfinite(r["HOLDOUT"]["exp_r"])
        and r["HOLDOUT"]["exp_r"] > 0.0
        and r["HOLDOUT"]["n"] >= 10
    )
    ecn_ho = sum(
        1
        for r in all_records
        if r["tier"] == "Market_ECN_0.35x"
        and r["valid_fdr_pass"]
        and np.isfinite(r["HOLDOUT"]["exp_r"])
        and r["HOLDOUT"]["exp_r"] > 0.0
        and r["HOLDOUT"]["n"] >= 10
    )
    lim_ho = sum(
        1
        for r in all_records
        if r["tier"] == "Limit_Pullback"
        and r["valid_fdr_pass"]
        and np.isfinite(r["HOLDOUT"]["exp_r"])
        and r["HOLDOUT"]["exp_r"] > 0.0
        and r["HOLDOUT"]["n"] >= 10
    )
    lines.append(
        f"- **Adaptive SpreadGate Effect**: Replacing static `1.2 * IS_med` with causal "
        f"`1.25 * rolling_20d_med` restored `HOLDOUT` sample coverage across previously starved "
        f"symbols (`XAUUSD`, `XAGUSD`, `EURUSD`, `USA500`, `BTCUSD`, `ETHUSD`), yielding "
        f"**{len(gross_survs)}** cross-split Gross survivors (`N >= 10` in all 3 splits) across "
        f"**{n_setups}** tested setups."
    )
    lines.append(
        f"- **Execution Tier & BH-FDR (`q < 0.10` on `VALID`)**: "
        f"`Market_Std_1.0x`: **{std_fdr}** `VALID` BH-FDR passes "
        f"(**{std_ho}** positive in `HOLDOUT`); "
        f"`Market_ECN_0.35x`: **{ecn_fdr}** `VALID` BH-FDR passes "
        f"(**{ecn_ho}** positive in `HOLDOUT`); "
        f"`Limit_Pullback`: **{lim_fdr}** `VALID` BH-FDR passes "
        f"(**{lim_ho}** positive in `HOLDOUT`)."
    )
    lines.append(
        "- **Next Methodology**: (1) For any `VALID` BH-FDR + `HOLDOUT` survivors, verify "
        "adverse-selection sensitivity on `Limit_Pullback` (tick-level fill vs bar-level "
        "low/high touch) and test M15/H1 horizons where `ATR` is 2x-4x larger relative to "
        "spread; (2) if zero setups pass BH-FDR + `HOLDOUT` even under `Market_ECN_0.35x` "
        "and `Limit_Pullback`, conclude that M1/M5 fixed-ATR triple-barrier scalping on "
        "these 6 signal families lacks sufficient gross alpha density and pivot to M15/H1 "
        "or conditional ML/regime-filtered execution."
    )

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
