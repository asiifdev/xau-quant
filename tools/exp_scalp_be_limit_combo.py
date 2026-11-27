#!/usr/bin/env python3
"""
Lab E: BE_Trail Exit Management + ECN / Limit_Pullback Execution Combo Lab.

Combines the two strongest structural findings from Labs A/B/C:
  1. BE_Trail exit management:
       - SL = 1.5 * ATR14
       - Move SL to Entry + 0.1 * ATR14 once +1.0 * ATR14 is reached
       - TP = 3.0 * ATR14
       - Conservative SL-first intrabar ordering
  2. Execution Modes:
       - Market_Std_1.0x  : open[t+1], cost = 1.15 * spread_px[entry_bar]
       - Market_ECN_0.35x : open[t+1], cost = 0.35 * spread_px[entry_bar] + 0.15 * IS_med_spread_px
       - Limit_Pullback   : limit at open[t+1] - dir * 0.25 * ATR14[t], valid [t+1, t+2],
                            cost = 0.20 * spread_px[fill_bar], reporting fill rate %

Scope:
  - Symbols: GER40, USA100, GBPJPY, USA500
  - Timeframes: M5 (MaxHold=12), M15 (MaxHold=8), H1 (MaxHold=8)
  - Sessions (broker server time):
      - GER40, GBPJPY  : London_Open (09..13), NY_Overlap (14..18), Full_Liquid (09..21)
      - USA100, USA500 : NY_Open (15..19), Full_Liquid (09..21)
  - Signals: Trend24_Pullback, Impulse_2ATR_Follow, Range_Breakout_6, Donch20_Pullback1
  - Gate: Strictly causal Adaptive Rolling SpreadGate:
      entry_spread <= 1.25 * rolling_20d_med_spread_shifted_1 + 1e-9
  - Splits: IS < 2024-01-01 | VALID 2024-01-01..2025-06-30 | HOLDOUT >= 2025-07-01
  - Multiple testing: BH-FDR (q < 0.05 and q < 0.10) on VALID (N >= 30) per execution tier,
    then evaluate HOLDOUT once.

Outputs:
  - reports/lab_scalp_be_limit_combo.md
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "lab_scalp_be_limit_combo.md"

SYMBOLS = ["GER40", "USA100", "GBPJPY", "USA500"]

TIMEFRAMES: list[tuple[str, str, int, int]] = [
    ("M5", "5min", 300, 12),
    ("M15", "15min", 900, 8),
    ("H1", "1h", 3600, 8),
]

SESSION_WINDOWS: dict[str, list[tuple[str, int, int]]] = {
    "GER40": [("London_Open", 9, 13), ("NY_Overlap", 14, 18), ("Full_Liquid", 9, 21)],
    "GBPJPY": [("London_Open", 9, 13), ("NY_Overlap", 14, 18), ("Full_Liquid", 9, 21)],
    "USA100": [("NY_Open", 15, 19), ("Full_Liquid", 9, 21)],
    "USA500": [("NY_Open", 15, 19), ("Full_Liquid", 9, 21)],
}

IS_END = np.datetime64("2024-01-01T00:00:00")
VALID_END = np.datetime64("2025-07-01T00:00:00")

SL_MULT = 1.5
BE_TRIG = 1.0
BE_LOCK = 0.1
TP_BE = 3.0

ROLL_SPREAD_WINDOW = "20D"
ROLL_SPREAD_MULT = 1.25
SPREAD_EPS = 1e-9

STD_COST_MULT = 1.15
ECN_SPREAD_MULT = 0.35
ECN_COMM_IS_MULT = 0.15
LIMIT_COST_MULT = 0.20
LIMIT_PULLBACK_ATR = 0.25
LIMIT_VALID_BARS = 2

EXEC_TIERS = ["Market_Std_1.0x", "Market_ECN_0.35x", "Limit_Pullback"]
MIN_VALID_N = 30


@dataclass
class TFData:
    symbol: str
    tf: str
    bar_sec: int
    max_hold: int
    point: float
    is_med_spread_px: float
    dt: np.ndarray
    ts_sec: np.ndarray
    hour: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    spread_px: np.ndarray
    roll_med_spread_px: np.ndarray
    spread_ok: np.ndarray
    active_mask: np.ndarray
    contig_prev: np.ndarray
    diff_bar: np.ndarray
    atr6: np.ndarray
    atr14: np.ndarray
    atr24: np.ndarray
    comp: np.ndarray
    ema24: np.ndarray
    hi6: np.ndarray
    lo6: np.ndarray
    donch_hi_20_prev: np.ndarray
    donch_lo_20_prev: np.ndarray
    is_comp_p25: float


def _build_tf_data(
    symbol: str,
    tf: str,
    bar_sec: int,
    max_hold: int,
    point: float,
    bars: pd.DataFrame,
) -> TFData:
    """Compute causal indicators, SpreadGate, and IS thresholds on resampled bars."""
    dt_pd = bars.index
    dt = dt_pd.to_numpy(dtype="datetime64[s]")
    ts_sec = dt_pd.as_unit("s").asi8.astype(np.int64)
    hour = dt_pd.hour.to_numpy(dtype=np.int32)

    o = bars["open"].to_numpy(dtype=np.float64)
    h = bars["high"].to_numpy(dtype=np.float64)
    lo = bars["low"].to_numpy(dtype=np.float64)
    c = bars["close"].to_numpy(dtype=np.float64)
    spr_px = bars["spread"].to_numpy(dtype=np.float64) * point

    n = len(c)
    contig_prev = np.zeros(n, dtype=bool)
    contig_prev[1:] = (ts_sec[1:] - ts_sec[:-1]) == bar_sec

    diff_bar = np.full(n, np.nan, dtype=np.float64)
    diff_bar[1:] = np.where(contig_prev[1:], c[1:] - c[:-1], np.nan)

    pc = np.empty_like(c)
    pc[0] = c[0]
    pc[1:] = c[:-1]
    tr = np.maximum(h - lo, np.maximum(np.abs(h - pc), np.abs(lo - pc)))
    tr_s = pd.Series(tr)
    atr6 = tr_s.rolling(6, min_periods=6).mean().to_numpy(dtype=np.float64)
    atr14 = tr_s.rolling(14, min_periods=14).mean().to_numpy(dtype=np.float64)
    atr24 = tr_s.rolling(24, min_periods=24).mean().to_numpy(dtype=np.float64)

    with np.errstate(divide="ignore", invalid="ignore"):
        comp = np.where(atr24 > 0.0, atr6 / atr24, np.nan)

    ema24 = (
        pd.Series(c).ewm(span=24, adjust=False, min_periods=24).mean().to_numpy(dtype=np.float64)
    )
    hi6 = pd.Series(h).shift(1).rolling(6, min_periods=6).max().to_numpy(dtype=np.float64)
    lo6 = pd.Series(lo).shift(1).rolling(6, min_periods=6).min().to_numpy(dtype=np.float64)

    # 20-bar Donchian prior to bar t-1 (shifted by 2 at bar t)
    donch_hi_20_prev = (
        pd.Series(h).shift(2).rolling(20, min_periods=20).max().to_numpy(dtype=np.float64)
    )
    donch_lo_20_prev = (
        pd.Series(lo).shift(2).rolling(20, min_periods=20).min().to_numpy(dtype=np.float64)
    )

    active_mask = (hour >= 9) & (hour < 21)
    is_mask = dt < IS_END

    is_act_spr = spr_px[is_mask & active_mask]
    is_med_spread_px = float(np.nanmedian(is_act_spr)) if len(is_act_spr) > 0 else float("nan")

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

    is_comp_vals = comp[is_mask & active_mask]
    is_comp_vals = is_comp_vals[np.isfinite(is_comp_vals)]
    is_comp_p25 = float(np.percentile(is_comp_vals, 25)) if len(is_comp_vals) > 0 else 0.85

    return TFData(
        symbol=symbol,
        tf=tf,
        bar_sec=bar_sec,
        max_hold=max_hold,
        point=point,
        is_med_spread_px=is_med_spread_px,
        dt=dt,
        ts_sec=ts_sec,
        hour=hour,
        open=o,
        high=h,
        low=lo,
        close=c,
        spread_px=spr_px,
        roll_med_spread_px=roll_med,
        spread_ok=spread_ok,
        active_mask=active_mask,
        contig_prev=contig_prev,
        diff_bar=diff_bar,
        atr6=atr6,
        atr14=atr14,
        atr24=atr24,
        comp=comp,
        ema24=ema24,
        hi6=hi6,
        lo6=lo6,
        donch_hi_20_prev=donch_hi_20_prev,
        donch_lo_20_prev=donch_lo_20_prev,
        is_comp_p25=is_comp_p25,
    )


def load_symbol_tfs(sym: str) -> dict[str, TFData]:
    """Load M1 + spec CSV and resample to M5, M15, H1."""
    sp = pd.read_csv(DATA_DIR / f"{sym}_spec.csv").set_index("key")["value"]
    point = float(sp["point"])

    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "spread"],
    )
    df = df.drop_duplicates("time").sort_values("time").reset_index(drop=True)
    df["dt"] = pd.to_datetime(df["time"], unit="s")
    df = df.set_index("dt")

    out: dict[str, TFData] = {}
    for tf_name, rule, bsec, mhold in TIMEFRAMES:
        bars = (
            df.resample(rule, label="left", closed="left")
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
        out[tf_name] = _build_tf_data(sym, tf_name, bsec, mhold, point, bars)
    return out


def generate_signals(d: TFData) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Generate the 4 causal signal sets on TFData."""
    valid_atr = d.contig_prev & np.isfinite(d.diff_bar) & np.isfinite(d.atr14) & (d.atr14 > 0.0)

    # 1. Trend24_Pullback
    valid_t24 = valid_atr & np.isfinite(d.ema24)
    long_pb = valid_t24 & (d.close > d.ema24) & (d.diff_bar < 0.0)
    short_pb = valid_t24 & (d.close < d.ema24) & (d.diff_bar > 0.0)
    pb_idx = np.flatnonzero(long_pb | short_pb)
    pb_dir = np.where(long_pb[pb_idx], 1, -1).astype(np.int32)

    # 2. Impulse_2ATR_Follow
    imp_mask = valid_atr & (np.abs(d.diff_bar) > 2.0 * d.atr14)
    imp_idx = np.flatnonzero(imp_mask)
    imp_dir = np.sign(d.diff_bar[imp_idx]).astype(np.int32)

    # 3. Range_Breakout_6
    valid_rb = (
        valid_atr
        & np.isfinite(d.comp)
        & (d.comp < d.is_comp_p25)
        & np.isfinite(d.hi6)
        & np.isfinite(d.lo6)
    )
    long_rb = valid_rb & (d.close > d.hi6)
    short_rb = valid_rb & (d.close < d.lo6)
    rb_idx = np.flatnonzero(long_rb | short_rb)
    rb_dir = np.where(long_rb[rb_idx], 1, -1).astype(np.int32)

    # 4. Donch20_Pullback1
    n = len(d.close)
    close_prev = np.full(n, np.nan, dtype=np.float64)
    close_prev[1:] = d.close[:-1]
    valid_dp = (
        valid_atr
        & np.isfinite(d.donch_hi_20_prev)
        & np.isfinite(d.donch_lo_20_prev)
        & np.isfinite(close_prev)
    )
    long_dp = valid_dp & (close_prev > d.donch_hi_20_prev) & (d.close < close_prev)
    short_dp = valid_dp & (close_prev < d.donch_lo_20_prev) & (d.close > close_prev)
    dp_idx = np.flatnonzero(long_dp | short_dp)
    dp_dir = np.where(long_dp[dp_idx], 1, -1).astype(np.int32)

    return {
        "Trend24_Pullback": (pb_idx, pb_dir),
        "Impulse_2ATR_Follow": (imp_idx, imp_dir),
        "Range_Breakout_6": (rb_idx, rb_dir),
        "Donch20_Pullback1": (dp_idx, dp_dir),
    }


def _run_be_trail_loop(
    d: TFData,
    fill_idx: int,
    entry_px: float,
    direction: int,
    atr_val: float,
    check_tp_on_fill: bool,
) -> tuple[float, int]:
    """
    Execute BE_Trail exit loop from `fill_idx` for `d.max_hold` bars.

    Conservative SL-first intrabar ordering:
      - SL checked first on every bar j >= fill_idx.
      - TP & BE_Trail trigger checked on j > fill_idx (or on fill_idx if check_tp_on_fill).
      - Once +1.0*ATR14 reached, SL moves to Entry + 0.1*ATR14 for subsequent bars j+1..
    """
    o_unused = d.open  # noqa: F841
    h = d.high
    lo = d.low
    c = d.close
    ts = d.ts_sec
    bar_sec = d.bar_sec
    hold_bars = d.max_hold

    sl_dist = SL_MULT * atr_val
    sl_px = entry_px - direction * sl_dist
    tp_px = entry_px + direction * (TP_BE * atr_val)
    be_trig_px = entry_px + direction * (BE_TRIG * atr_val)
    be_sl_px = entry_px + direction * (BE_LOCK * atr_val)
    be_active = False

    gpnl = 0.0
    exit_idx = fill_idx + hold_bars - 1
    done = False

    for j in range(fill_idx, fill_idx + hold_bars):
        if j > fill_idx and ts[j] - ts[j - 1] > bar_sec:
            gpnl = direction * (c[j - 1] - entry_px)
            exit_idx = j - 1
            done = True
            break

        # Conservative SL-first check against currently active SL
        hit_sl = (lo[j] <= sl_px) if direction > 0 else (h[j] >= sl_px)
        if hit_sl:
            gpnl = direction * (sl_px - entry_px)
            exit_idx = j
            done = True
            break

        if j > fill_idx or check_tp_on_fill:
            hit_tp = (h[j] >= tp_px) if direction > 0 else (lo[j] <= tp_px)
            if hit_tp:
                gpnl = TP_BE * atr_val
                exit_idx = j
                done = True
                break

            if not be_active:
                hit_trig = (h[j] >= be_trig_px) if direction > 0 else (lo[j] <= be_trig_px)
                if hit_trig:
                    be_active = True
                    sl_px = be_sl_px

    if not done:
        gpnl = direction * (c[exit_idx] - entry_px)

    return gpnl, exit_idx


def simulate_market_be_trail(
    sig_indices: np.ndarray,
    sig_dirs: np.ndarray,
    d: TFData,
    hour_start: int,
    hour_end: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Simulate non-overlapping market trades at open[t+1] with BE_Trail & SpreadGate."""
    n = len(d.close)
    o = d.open
    ts = d.ts_sec
    spr_px = d.spread_px
    atr_arr = d.atr14
    dt = d.dt
    session_ok = (d.hour >= hour_start) & (d.hour < hour_end)
    spr_ok = d.spread_ok
    bar_sec = d.bar_sec
    hold_bars = d.max_hold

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
        if not (session_ok[entry_idx] and spr_ok[entry_idx]):
            continue
        atr_val = atr_arr[t]
        if not (np.isfinite(atr_val) and atr_val > 0.0):
            continue

        direction = int(sig_dirs[k])
        entry_px = o[entry_idx]
        gpnl, exit_idx = _run_be_trail_loop(
            d, entry_idx, entry_px, direction, atr_val, check_tp_on_fill=True
        )

        out_dt.append(dt[entry_idx])
        out_gpnl.append(gpnl)
        out_sl.append(SL_MULT * atr_val)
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


def simulate_limit_be_trail(
    sig_indices: np.ndarray,
    sig_dirs: np.ndarray,
    d: TFData,
    hour_start: int,
    hour_end: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Simulate passive Limit_Pullback orders with BE_Trail & SpreadGate:
      - Limit at open[t+1] - dir * 0.25 * ATR14[t], valid [t+1, t+2].
      - Gap-through fill at open[m] if favorable, else limit_px.
      - Conservative intrabar ordering on fill bar: SL checked on fill bar;
        TP & BE_Trail trigger checked on j > fill_bar (or on fill_bar if gapped_in).
    """
    n = len(d.close)
    o = d.open
    h = d.high
    lo = d.low
    ts = d.ts_sec
    spr_px = d.spread_px
    atr_arr = d.atr14
    dt = d.dt
    session_ok = (d.hour >= hour_start) & (d.hour < hour_end)
    spr_ok = d.spread_ok
    bar_sec = d.bar_sec
    hold_bars = d.max_hold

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
        if not (session_ok[p_idx] and spr_ok[p_idx]):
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
                if not (session_ok[m] and spr_ok[m]):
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

        gpnl, exit_idx = _run_be_trail_loop(
            d, fill_idx, entry_px, direction, atr_val, check_tp_on_fill=gapped_in
        )

        out_dt.append(dt[fill_idx])
        out_gpnl.append(gpnl)
        out_sl.append(SL_MULT * atr_val)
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
    """Compute N, WR, PF, ExpR, t-stat, two-sided p_val, and one-sided p_pos."""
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


def evaluate_setup(
    symbol: str,
    tf: str,
    session_name: str,
    signal_name: str,
    sig_idx: np.ndarray,
    sig_dirs: np.ndarray,
    d: TFData,
    hs: int,
    he: int,
) -> list[dict]:
    """Run Market (Std, ECN) and Limit_Pullback with BE_Trail for one setup."""
    edt_m, gpnl_m, sl_m, spr_m = simulate_market_be_trail(sig_idx, sig_dirs, d, hs, he)
    edt_l, gpnl_l, sl_l, spr_l, elig_l = simulate_limit_be_trail(sig_idx, sig_dirs, d, hs, he)

    ecn_comm = ECN_COMM_IS_MULT * d.is_med_spread_px
    m_masks = _split_masks(edt_m)
    l_masks = _split_masks(edt_l)
    elig_masks = _split_masks(elig_l)

    rows: list[dict] = []

    market_tiers = [
        ("Market_Std_1.0x", lambda g, s: g - STD_COST_MULT * s),
        ("Market_ECN_0.35x", lambda g, s: g - (ECN_SPREAD_MULT * s + ecn_comm)),
    ]
    for tier_name, cost_fn in market_tiers:
        rec: dict[str, object] = {
            "symbol": symbol,
            "tf": tf,
            "hold_bars": d.max_hold,
            "session": session_name,
            "signal": signal_name,
            "tier": tier_name,
        }
        for sp_name, mask in m_masks.items():
            pnl_sub = cost_fn(gpnl_m[mask], spr_m[mask])
            st = calc_stats(pnl_sub, sl_m[mask])
            st["fill_rate"] = 1.0 if st["n"] > 0 else float("nan")
            st["n_elig"] = st["n"]
            rec[sp_name] = st
            rec[f"{sp_name}_gross"] = calc_stats(gpnl_m[mask], sl_m[mask])
        rec["survivor_n30"] = all(
            rec[sp]["n"] >= MIN_VALID_N
            and np.isfinite(rec[sp]["exp_r"])
            and rec[sp]["exp_r"] > 0.0
            for sp in ("IS", "VALID", "HOLDOUT")
        )
        rows.append(rec)

    rec_l: dict[str, object] = {
        "symbol": symbol,
        "tf": tf,
        "hold_bars": d.max_hold,
        "session": session_name,
        "signal": signal_name,
        "tier": "Limit_Pullback",
    }
    for sp_name, mask in l_masks.items():
        pnl_sub = gpnl_l[mask] - LIMIT_COST_MULT * spr_l[mask]
        st = calc_stats(pnl_sub, sl_l[mask])
        n_elig = int(np.sum(elig_masks[sp_name]))
        st["fill_rate"] = (st["n"] / n_elig) if n_elig > 0 else float("nan")
        st["n_elig"] = n_elig
        rec_l[sp_name] = st
        rec_l[f"{sp_name}_gross"] = calc_stats(gpnl_l[mask], sl_l[mask])
    rec_l["survivor_n30"] = all(
        rec_l[sp]["n"] >= MIN_VALID_N
        and np.isfinite(rec_l[sp]["exp_r"])
        and rec_l[sp]["exp_r"] > 0.0
        for sp in ("IS", "VALID", "HOLDOUT")
    )
    rows.append(rec_l)

    return rows


def apply_bh_fdr(records: list[dict], tier: str) -> None:
    """Apply Benjamini-Hochberg FDR on VALID one-sided p_pos for N >= 30 in `tier`."""
    tier_recs = [
        r
        for r in records
        if r["tier"] == tier and r["VALID"]["n"] >= MIN_VALID_N and np.isfinite(r["VALID"]["p_pos"])
    ]
    m = len(tier_recs)
    for r in records:
        if r["tier"] == tier:
            r["valid_bh_q"] = float("nan")
            r["fdr_05"] = False
            r["fdr_10"] = False

    if m == 0:
        return

    pvals = np.array([r["VALID"]["p_pos"] for r in tier_recs], dtype=np.float64)
    order = np.argsort(pvals)
    sorted_p = pvals[order]
    ranks = np.arange(1, m + 1, dtype=np.float64)
    q_raw = sorted_p * m / ranks
    q_adj = np.minimum.accumulate(q_raw[::-1])[::-1]
    q_adj = np.clip(q_adj, 0.0, 1.0)

    for rank_i, orig_idx in enumerate(order):
        q_val = float(q_adj[rank_i])
        rec = tier_recs[orig_idx]
        rec["valid_bh_q"] = q_val
        rec["fdr_05"] = bool(q_val < 0.05 and rec["VALID"]["exp_r"] > 0.0)
        rec["fdr_10"] = bool(q_val < 0.10 and rec["VALID"]["exp_r"] > 0.0)


def fmt_st(st: dict[str, float], include_fill: bool = False) -> str:
    n = int(st["n"])
    if n == 0:
        return "0 | - | - | - | - | -" + (" | -" if include_fill else "")
    pf_s = f"{st['pf']:.2f}" if np.isfinite(st["pf"]) else "inf"
    base = (
        f"{n} | {st['wr'] * 100:.1f}% | {pf_s} | {st['exp_r']:+.4f}R | "
        f"{st['t_stat']:+.2f} | {st['p_val']:.4g}"
    )
    if include_fill:
        fr = st.get("fill_rate", float("nan"))
        fr_s = f"{fr * 100:.1f}%" if np.isfinite(fr) else "-"
        return f"{base} | {fr_s}"
    return base


def write_report(data_map: dict[tuple[str, str], TFData], records: list[dict]) -> None:
    lines: list[str] = []
    lines.append("# Lab E: BE_Trail + ECN / Limit_Pullback Combo Study")
    lines.append("")
    lines.append("## 1. Experiment Design & Data Diagnostics")
    lines.append("- **Symbols**: `GER40`, `USA100`, `GBPJPY`, `USA500`")
    lines.append(
        "- **Timeframes**: `M5` (`MaxHold=12` / 60m), `M15` (`MaxHold=8` / 120m), "
        "`H1` (`MaxHold=8` / 8h)"
    )
    lines.append("- **Sessions (Broker Server Time)**:")
    lines.append(
        "  - `GER40`, `GBPJPY`: `London_Open` (`09..13`), "
        "`NY_Overlap` (`14..18`), `Full_Liquid` (`09..21`)"
    )
    lines.append("  - `USA100`, `USA500`: `NY_Open` (`15..19`), `Full_Liquid` (`09..21`)")
    lines.append(
        "- **Signals**: `Trend24_Pullback`, `Impulse_2ATR_Follow`, "
        "`Range_Breakout_6`, `Donch20_Pullback1`"
    )
    lines.append(
        "- **Exit Management (`BE_Trail`)**: `SL = 1.5*ATR14`, move SL to `Entry + 0.1*ATR14` "
        "once `+1.0*ATR14` reached, `TP = 3.0*ATR14` (conservative SL-first intrabar ordering)"
    )
    lines.append("- **Execution Modes**:")
    lines.append("  - `Market_Std_1.0x`: `open[t+1]`, cost = `1.15 * spread_px[entry_bar]`")
    lines.append(
        "  - `Market_ECN_0.35x`: `open[t+1]`, cost = "
        "`0.35 * spread_px[entry_bar] + 0.15 * IS_med_spread_px`"
    )
    lines.append(
        "  - `Limit_Pullback`: limit at `open[t+1] - dir * 0.25 * ATR14[t]` valid `[t+1, t+2]`, "
        "cost = `0.20 * spread_px[fill_bar]`"
    )
    lines.append(
        "- **Causal SpreadGate**: `entry_spread <= 1.25 * rolling_20d_med_spread_shifted_1 + 1e-9`"
    )
    lines.append(
        "- **Splits**: `IS < 2024-01-01` | `VALID 2024-01-01..2025-06-30` | "
        "`HOLDOUT >= 2025-07-01`"
    )
    lines.append(
        "- **Multiple Testing**: BH-FDR (`q < 0.05` and `q < 0.10`) on `VALID` one-sided "
        "`p_pos` (`N >= 30`) within each execution tier, then `HOLDOUT` evaluated once."
    )
    lines.append("")

    lines.append("### Data & SpreadGate Diagnostics")
    lines.append(
        "| Symbol | TF | Bars | Point | IS Med Spread (px) | IS Comp p25 | "
        "SpreadGate Pass (09..21: IS / VA / HO) |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---|")
    for sym in SYMBOLS:
        for tf_name, _, _, _ in TIMEFRAMES:
            d = data_map[(sym, tf_name)]
            is_m = (d.dt < IS_END) & d.active_mask
            va_m = (d.dt >= IS_END) & (d.dt < VALID_END) & d.active_mask
            ho_m = (d.dt >= VALID_END) & d.active_mask
            p_is = float(np.mean(d.spread_ok[is_m]) * 100.0)
            p_va = float(np.mean(d.spread_ok[va_m]) * 100.0)
            p_ho = float(np.mean(d.spread_ok[ho_m]) * 100.0)
            lines.append(
                f"| {sym} | {tf_name} | {len(d.close):,} | {d.point:.5f} | "
                f"{d.is_med_spread_px:.5f} | {d.is_comp_p25:.3f} | "
                f"{p_is:.1f}% / {p_va:.1f}% / {p_ho:.1f}% |"
            )
    lines.append("")

    # Section 2: Tier Summary & BH-FDR Funnel
    lines.append("## 2. Execution Tier Summary & BH-FDR Funnel (120 Setups per Tier)")
    lines.append(
        "| Execution Tier | Total Setups | VALID N>=30 | VALID ExpR>0 | "
        "BH-FDR q<0.10 | BH-FDR q<0.05 | Cross-Split Survivors (IS/VA/HO > 0, N>=30) | "
        "FDR q<0.10 + HO>0 (N>=30) | FDR q<0.05 + HO>0 (N>=30) |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for tier in EXEC_TIERS:
        t_recs = [r for r in records if r["tier"] == tier]
        n_v30 = sum(1 for r in t_recs if r["VALID"]["n"] >= MIN_VALID_N)
        n_vpos = sum(
            1
            for r in t_recs
            if r["VALID"]["n"] >= MIN_VALID_N and r["VALID"]["exp_r"] > 0.0
        )
        n_q10 = sum(1 for r in t_recs if r["fdr_10"])
        n_q05 = sum(1 for r in t_recs if r["fdr_05"])
        n_surv = sum(1 for r in t_recs if r["survivor_n30"])
        n_q10_ho = sum(
            1
            for r in t_recs
            if r["fdr_10"]
            and r["HOLDOUT"]["n"] >= MIN_VALID_N
            and np.isfinite(r["HOLDOUT"]["exp_r"])
            and r["HOLDOUT"]["exp_r"] > 0.0
        )
        n_q05_ho = sum(
            1
            for r in t_recs
            if r["fdr_05"]
            and r["HOLDOUT"]["n"] >= MIN_VALID_N
            and np.isfinite(r["HOLDOUT"]["exp_r"])
            and r["HOLDOUT"]["exp_r"] > 0.0
        )
        lines.append(
            f"| {tier} | {len(t_recs)} | {n_v30} | {n_vpos} | {n_q10} | {n_q05} | "
            f"{n_surv} | {n_q10_ho} | {n_q05_ho} |"
        )
    lines.append("")

    # Section 3: BH-FDR Survivors (q < 0.10) & HOLDOUT Evaluation
    fdr10_all = [r for r in records if r["fdr_10"]]
    fdr10_all.sort(
        key=lambda x: (x["valid_bh_q"], -x["VALID"]["exp_r"])
    )
    lines.append("## 3. VALID BH-FDR (`q < 0.10`) Candidates & HOLDOUT Evaluation")
    if not fdr10_all:
        lines.append("_No setups passed BH-FDR `q < 0.10` on VALID (N >= 30)._")
    else:
        lines.append(
            "| Tier | Symbol | TF | Session | Signal | q_VALID | "
            "IS N | IS ExpR | VALID N | VALID WR | VALID PF | VALID ExpR | VALID Fill% | "
            "HOLDOUT N | HOLDOUT WR | HOLDOUT PF | HOLDOUT ExpR | HOLDOUT t | HOLDOUT Fill% |"
        )
        lines.append(
            "|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
        )
        for r in fdr10_all:
            is_s = r["IS"]
            va_s = r["VALID"]
            ho_s = r["HOLDOUT"]
            v_pf = f"{va_s['pf']:.2f}" if np.isfinite(va_s["pf"]) else "inf"
            h_pf = f"{ho_s['pf']:.2f}" if np.isfinite(ho_s["pf"]) else "inf"
            v_fr = f"{va_s['fill_rate'] * 100:.1f}%" if np.isfinite(va_s["fill_rate"]) else "-"
            h_fr = f"{ho_s['fill_rate'] * 100:.1f}%" if np.isfinite(ho_s["fill_rate"]) else "-"
            h_exp = f"{ho_s['exp_r']:+.4f}R" if np.isfinite(ho_s["exp_r"]) else "-"
            h_t = f"{ho_s['t_stat']:+.2f}" if np.isfinite(ho_s["t_stat"]) else "-"
            h_wr = f"{ho_s['wr'] * 100:.1f}%" if np.isfinite(ho_s["wr"]) else "-"
            lines.append(
                f"| {r['tier']} | {r['symbol']} | {r['tf']} | {r['session']} | {r['signal']} | "
                f"{r['valid_bh_q']:.4g} | {is_s['n']} | {is_s['exp_r']:+.4f}R | "
                f"{va_s['n']} | {va_s['wr'] * 100:.1f}% | {v_pf} | "
                f"{va_s['exp_r']:+.4f}R | {v_fr} | "
                f"{ho_s['n']} | {h_wr} | {h_pf} | {h_exp} | {h_t} | {h_fr} |"
            )
    lines.append("")

    # Section 4: Cross-Split Survivors (IS/VALID/HOLDOUT ExpR > 0, N >= 30 in all 3)
    surv_all = [r for r in records if r["survivor_n30"]]
    surv_all.sort(
        key=lambda x: min(x["IS"]["exp_r"], x["VALID"]["exp_r"], x["HOLDOUT"]["exp_r"]),
        reverse=True,
    )
    lines.append(
        "## 4. Cross-Split Survivors (`IS`, `VALID`, `HOLDOUT` all `ExpR > 0` and `N >= 30`)"
    )
    if not surv_all:
        lines.append("_No setups achieved positive ExpR with N >= 30 across all 3 splits._")
    else:
        lines.append(
            "| Tier | Symbol | TF | Session | Signal | q_VALID | Split | "
            "N | WR | PF | ExpR | t-stat | p-val | Fill% |"
        )
        lines.append("|---|---|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|")
        for r in surv_all:
            for sp in ("IS", "VALID", "HOLDOUT"):
                qv = (
                    f"{r['valid_bh_q']:.4g}"
                    if (sp == "VALID" and np.isfinite(r["valid_bh_q"]))
                    else "-"
                )
                st_str = fmt_st(r[sp], include_fill=True)
                lines.append(
                    f"| {r['tier']} | {r['symbol']} | {r['tf']} | {r['session']} | "
                    f"{r['signal']} | {qv} | {sp} | {st_str} |"
                )
    lines.append("")

    # Section 5: Top 15 by VALID ExpR per Execution Tier (N >= 30 in VALID & HOLDOUT)
    lines.append(
        "## 5. Top 10 Setups per Execution Tier (by `VALID ExpR`, `N >= 30` in VALID & HOLDOUT)"
    )
    for tier in EXEC_TIERS:
        lines.append(f"### {tier}")
        cand = [
            r
            for r in records
            if r["tier"] == tier
            and r["VALID"]["n"] >= MIN_VALID_N
            and r["HOLDOUT"]["n"] >= MIN_VALID_N
        ]
        cand.sort(key=lambda x: x["VALID"]["exp_r"], reverse=True)
        lines.append(
            "| Rank | Symbol | TF | Session | Signal | IS ExpR (N) | "
            "VALID ExpR (N, WR, PF) | q_VALID | HOLDOUT ExpR (N, WR, PF, t) | Fill% (VA/HO) |"
        )
        lines.append("|---:|---|---|---|---|---|---|---:|---|---|")
        for idx, r in enumerate(cand[:10], 1):
            is_s = r["IS"]
            va_s = r["VALID"]
            ho_s = r["HOLDOUT"]
            is_str = f"{is_s['exp_r']:+.4f}R ({is_s['n']})" if is_s["n"] > 0 else "0"
            v_pf = f"{va_s['pf']:.2f}" if np.isfinite(va_s["pf"]) else "inf"
            h_pf = f"{ho_s['pf']:.2f}" if np.isfinite(ho_s["pf"]) else "inf"
            va_str = f"{va_s['exp_r']:+.4f}R ({va_s['n']}, {va_s['wr']*100:.1f}%, {v_pf})"
            ho_str = (
                f"{ho_s['exp_r']:+.4f}R ({ho_s['n']}, {ho_s['wr']*100:.1f}%, "
                f"{h_pf}, {ho_s['t_stat']:+.2f})"
            )
            qv = f"{r['valid_bh_q']:.4g}" if np.isfinite(r["valid_bh_q"]) else "-"
            v_fr = f"{va_s['fill_rate']*100:.1f}%" if np.isfinite(va_s["fill_rate"]) else "-"
            h_fr = f"{ho_s['fill_rate']*100:.1f}%" if np.isfinite(ho_s["fill_rate"]) else "-"
            lines.append(
                f"| {idx} | {r['symbol']} | {r['tf']} | {r['session']} | {r['signal']} | "
                f"{is_str} | {va_str} | {qv} | {ho_str} | {v_fr} / {h_fr} |"
            )
        lines.append("")

    # Section 6: Timeframe & Execution Mode Aggregation
    lines.append(
        "## 6. Mean ExpR by Timeframe & Execution Tier (`VALID N >= 30 & HOLDOUT N >= 30`)"
    )
    lines.append(
        "| TF | Tier | Setups | Mean IS ExpR | Mean VALID ExpR | Mean HOLDOUT ExpR | "
        "Mean Fill% (VA/HO) |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---|")
    for tf_name, _, _, _ in TIMEFRAMES:
        for tier in EXEC_TIERS:
            sub = [
                r
                for r in records
                if r["tf"] == tf_name
                and r["tier"] == tier
                and r["VALID"]["n"] >= MIN_VALID_N
                and r["HOLDOUT"]["n"] >= MIN_VALID_N
                and r["IS"]["n"] >= MIN_VALID_N
            ]
            if not sub:
                continue
            m_is = float(np.mean([r["IS"]["exp_r"] for r in sub]))
            m_va = float(np.mean([r["VALID"]["exp_r"] for r in sub]))
            m_ho = float(np.mean([r["HOLDOUT"]["exp_r"] for r in sub]))
            f_va = float(np.mean([r["VALID"]["fill_rate"] for r in sub]) * 100.0)
            f_ho = float(np.mean([r["HOLDOUT"]["fill_rate"] for r in sub]) * 100.0)
            lines.append(
                f"| {tf_name} | {tier} | {len(sub)} | {m_is:+.4f}R | "
                f"{m_va:+.4f}R | {m_ho:+.4f}R | {f_va:.1f}% / {f_ho:.1f}% |"
            )
    lines.append("")

    # Section 7: Diagnosis & Next Methodology
    lines.append("## 7. Diagnosis & Next Methodology")
    lines.append("### Diagnosis")
    for tier in EXEC_TIERS:
        t_recs = [r for r in records if r["tier"] == tier]
        surv = [r for r in t_recs if r["survivor_n30"]]
        q10_ho = [
            r
            for r in t_recs
            if r["fdr_10"]
            and r["HOLDOUT"]["n"] >= MIN_VALID_N
            and r["HOLDOUT"]["exp_r"] > 0.0
        ]
        q05_ho = [
            r
            for r in t_recs
            if r["fdr_05"]
            and r["HOLDOUT"]["n"] >= MIN_VALID_N
            and r["HOLDOUT"]["exp_r"] > 0.0
        ]
        cand_ho = [
            r
            for r in t_recs
            if r["VALID"]["n"] >= MIN_VALID_N and r["HOLDOUT"]["n"] >= MIN_VALID_N
        ]
        best_r = max(cand_ho, key=lambda x: x["HOLDOUT"]["exp_r"]) if cand_ho else None
        best_desc = (
            f"`{best_r['symbol']} {best_r['tf']} {best_r['session']} {best_r['signal']}` "
            f"(HO={best_r['HOLDOUT']['exp_r']:+.4f}R, N={best_r['HOLDOUT']['n']}, "
            f"VA={best_r['VALID']['exp_r']:+.4f}R, q={best_r['valid_bh_q']:.4g})"
            if best_r
            else "None"
        )
        lines.append(
            f"- **{tier}**: {len(surv)} cross-split survivors (`IS/VA/HO > 0, N>=30`), "
            f"{len(q10_ho)} passed BH-FDR `q<0.10` + `HO>0`, "
            f"{len(q05_ho)} passed `q<0.05` + `HO>0`. "
            f"Best HOLDOUT: {best_desc}."
        )

    lines.append("")
    lines.append("### Next Methodology")
    lines.append(
        "1. **Portfolio / Multi-Setup Walk-Forward Validation**: For any setup passing "
        "`q < 0.10` with positive `HOLDOUT`, run year-by-year stability, trade-concentration "
        "(ex-Top3), and 2x-spread/slippage stress tests before considering live deployment."
    )
    lines.append(
        "2. **Tick-Level / M1 Intrabar Fill Audit on Limit_Pullback**: Because `Limit_Pullback` "
        "on `M15`/`H1` relies on bar-level `low <= limit_px` (long) or `high >= limit_px` (short) "
        "with conservative SL-first ordering, verify exact fill timing and spread at fill using "
        "1-minute (`M1`) bars inside the `[t+1, t+2]` window."
    )
    lines.append(
        "3. **Higher-Timeframe Swing Focus**: Compare `M5`/`M15` scalping against `H1`/`H4` "
        "swing setups where spread drag is < 0.03R per trade."
    )
    lines.append("")

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    print("Loading M1 data and resampling to M5, M15, H1 for 4 symbols...")
    data_map: dict[tuple[str, str], TFData] = {}
    for sym in SYMBOLS:
        tf_dict = load_symbol_tfs(sym)
        for tf_name, d in tf_dict.items():
            data_map[(sym, tf_name)] = d
        print(
            f"  {sym}: M5={len(tf_dict['M5'].close):,}, "
            f"M15={len(tf_dict['M15'].close):,}, H1={len(tf_dict['H1'].close):,}, "
            f"point={tf_dict['M5'].point}"
        )

    records: list[dict] = []
    for sym in SYMBOLS:
        for tf_name, _, _, _ in TIMEFRAMES:
            d = data_map[(sym, tf_name)]
            signals = generate_signals(d)
            for sess_name, hs, he in SESSION_WINDOWS[sym]:
                for sig_name, (sig_idx, sig_dirs) in signals.items():
                    recs = evaluate_setup(
                        sym, tf_name, sess_name, sig_name, sig_idx, sig_dirs, d, hs, he
                    )
                    records.extend(recs)

    for tier in EXEC_TIERS:
        apply_bh_fdr(records, tier)

    write_report(data_map, records)
    print(f"Wrote report to {REPORT_PATH}")

    for tier in EXEC_TIERS:
        t_recs = [r for r in records if r["tier"] == tier]
        n_q10 = sum(1 for r in t_recs if r["fdr_10"])
        n_q05 = sum(1 for r in t_recs if r["fdr_05"])
        n_surv = sum(1 for r in t_recs if r["survivor_n30"])
        n_q10_ho = sum(
            1
            for r in t_recs
            if r["fdr_10"] and r["HOLDOUT"]["n"] >= MIN_VALID_N and r["HOLDOUT"]["exp_r"] > 0.0
        )
        print(
            f"  [{tier}] total={len(t_recs)}, q<0.10={n_q10}, q<0.05={n_q05}, "
            f"cross_split_surv={n_surv}, q<0.10+HO>0={n_q10_ho}"
        )


if __name__ == "__main__":
    main()
