#!/usr/bin/env python3
"""
Aggressive Limit-Order Scalping Grid Lab (M1 & M5 across 11 MT5 pairs).

Tests 4 Aggressive Limit-Order Engines with strictly causal indicators,
active liquid hours, and Adaptive Rolling SpreadGate:
  1. Fade_Shock_Limit      (expiry=2, SL=1.2*ATR14, TP=1.0*ATR14, MaxHold=6)
  2. Micro_Pullback_Limit  (expiry=2, SL=1.2*ATR14, TP=1.2*ATR14, MaxHold=8)
  3. Range_Edge_Limit      (expiry=2, SL=1.5*ATR14, TP=1.0*ATR14, MaxHold=8)
  4. Breakout_Retest_Limit (expiry=3, SL=1.2*ATR14, TP=1.5*ATR14, MaxHold=10)

Cost tiers:
  - Gross           : 0 cost
  - Net_Limit_Tight : 0.10 * spread_px[fill_bar]
  - Net_Limit_CFD   : 0.25 * spread_px[fill_bar]

Splits:
  - IS      : < 2024-01-01
  - VALID   : 2024-01-01 .. 2025-06-30
  - HOLDOUT : >= 2025-07-01

Multiple testing:
  - BH-FDR on VALID (N >= 100) per cost tier (q < 0.05 and q < 0.10) before HOLDOUT.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUT_DIR = Path(__file__).resolve().parent
REPORT_PATH = OUT_DIR / "report_limit_grid.md"

SYMBOLS = [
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

TIMEFRAMES: list[tuple[str, str | None, int]] = [
    ("M1", None, 60),
    ("M5", "5min", 300),
]

IS_END = np.datetime64("2024-01-01T00:00:00")
VALID_END = np.datetime64("2025-07-01T00:00:00")

ROLL_SPREAD_WINDOW = "20D"
ROLL_SPREAD_MULT = 1.25
SPREAD_EPS = 1e-9

COST_TIERS: list[tuple[str, float]] = [
    ("Gross", 0.0),
    ("Net_Limit_Tight", 0.10),
    ("Net_Limit_CFD", 0.25),
]
MIN_VALID_N = 100


@dataclass(frozen=True)
class EngineSpec:
    name: str
    expiry: int
    sl_mult: float
    tp_mult: float
    max_hold: int


ENGINES: list[EngineSpec] = [
    EngineSpec("Fade_Shock_Limit", expiry=2, sl_mult=1.2, tp_mult=1.0, max_hold=6),
    EngineSpec("Micro_Pullback_Limit", expiry=2, sl_mult=1.2, tp_mult=1.2, max_hold=8),
    EngineSpec("Range_Edge_Limit", expiry=2, sl_mult=1.5, tp_mult=1.0, max_hold=8),
    EngineSpec("Breakout_Retest_Limit", expiry=3, sl_mult=1.2, tp_mult=1.5, max_hold=10),
]


@dataclass
class TFData:
    symbol: str
    tf: str
    bar_sec: int
    point: float
    dt: np.ndarray
    ts_sec: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    spread_px: np.ndarray
    active_mask: np.ndarray
    spread_ok: np.ndarray
    atr14: np.ndarray
    atr14_prev: np.ndarray
    ema9: np.ndarray
    ema21: np.ndarray
    zscore20: np.ndarray
    hi10: np.ndarray
    lo10: np.ndarray
    active_days: dict[str, int]


def _build_tf_data(
    symbol: str,
    tf: str,
    bar_sec: int,
    point: float,
    bars: pd.DataFrame,
) -> TFData:
    """Compute strictly causal indicators and Adaptive Rolling SpreadGate."""
    dt_pd = bars.index
    dt = dt_pd.to_numpy(dtype="datetime64[s]")
    ts_sec = dt_pd.as_unit("s").asi8.astype(np.int64)
    hour = dt_pd.hour.to_numpy(dtype=np.int32)

    o = bars["open"].to_numpy(dtype=np.float64)
    h = bars["high"].to_numpy(dtype=np.float64)
    lo = bars["low"].to_numpy(dtype=np.float64)
    c = bars["close"].to_numpy(dtype=np.float64)
    spr_px = bars["spread"].to_numpy(dtype=np.float64) * point

    pc = np.empty_like(c)
    pc[0] = c[0]
    pc[1:] = c[:-1]
    tr = np.maximum(h - lo, np.maximum(np.abs(h - pc), np.abs(lo - pc)))
    atr14 = pd.Series(tr).rolling(14, min_periods=14).mean().to_numpy(dtype=np.float64)
    atr14_prev = np.empty_like(atr14)
    atr14_prev[0] = np.nan
    atr14_prev[1:] = atr14[:-1]

    c_s = pd.Series(c)
    ema9 = c_s.ewm(span=9, adjust=False, min_periods=9).mean().to_numpy(dtype=np.float64)
    ema21 = c_s.ewm(span=21, adjust=False, min_periods=21).mean().to_numpy(dtype=np.float64)

    sma20 = c_s.rolling(20, min_periods=20).mean().to_numpy(dtype=np.float64)
    std20 = c_s.rolling(20, min_periods=20).std(ddof=1).to_numpy(dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        zscore20 = np.where(std20 > 1e-12, (c - sma20) / std20, np.nan)

    hi10 = pd.Series(h).shift(1).rolling(10, min_periods=10).max().to_numpy(dtype=np.float64)
    lo10 = pd.Series(lo).shift(1).rolling(10, min_periods=10).min().to_numpy(dtype=np.float64)

    if symbol in CRYPTO_SYMBOLS:
        active_mask = np.ones(len(c), dtype=bool)
    else:
        active_mask = (hour >= 9) & (hour < 21)

    act_spr_s = pd.Series(np.where(active_mask, spr_px, np.nan), index=dt_pd)
    roll_med = (
        act_spr_s.rolling(ROLL_SPREAD_WINDOW, min_periods=20)
        .median()
        .ffill()
        .shift(1)
        .to_numpy(dtype=np.float64)
    )
    spread_ok = np.isfinite(roll_med) & (spr_px <= (ROLL_SPREAD_MULT * roll_med + SPREAD_EPS))

    dates = dt.astype("datetime64[D]")
    split_masks = _split_masks(dt)
    active_days = {
        sp: max(int(len(np.unique(dates[active_mask & m]))), 1)
        for sp, m in split_masks.items()
    }

    return TFData(
        symbol=symbol,
        tf=tf,
        bar_sec=bar_sec,
        point=point,
        dt=dt,
        ts_sec=ts_sec,
        open=o,
        high=h,
        low=lo,
        close=c,
        spread_px=spr_px,
        active_mask=active_mask,
        spread_ok=spread_ok,
        atr14=atr14,
        atr14_prev=atr14_prev,
        ema9=ema9,
        ema21=ema21,
        zscore20=zscore20,
        hi10=hi10,
        lo10=lo10,
        active_days=active_days,
    )


def load_symbol_tfs(sym: str) -> dict[str, TFData]:
    """Load M1 + spec CSV and build M1 and M5 TFData."""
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
    for tf_name, rule, bsec in TIMEFRAMES:
        if rule is None:
            bars = df[["open", "high", "low", "close", "spread"]]
        else:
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
        out[tf_name] = _build_tf_data(sym, tf_name, bsec, point, bars)
    return out


def generate_engine_signals(
    d: TFData,
) -> dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Return (sig_idx, sig_dir, limit_px) arrays for each of the 4 engines."""
    c = d.close
    o = d.open
    atr = d.atr14
    atr_prev = d.atr14_prev
    valid_atr = np.isfinite(atr) & (atr > 0.0)

    out: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}

    # 1. Fade_Shock_Limit: |close[t] - open[t]| > 1.8 * ATR14[t-1]
    body = c - o
    fade_cond = (
        valid_atr
        & np.isfinite(atr_prev)
        & (atr_prev > 0.0)
        & (np.abs(body) > 1.8 * atr_prev)
    )
    fade_idx = np.flatnonzero(fade_cond)
    fade_sign = np.where(body[fade_idx] > 0.0, 1, -1).astype(np.int8)
    fade_dir = (-fade_sign).astype(np.int8)
    fade_lim = c[fade_idx] + fade_sign * (0.25 * atr[fade_idx])
    out["Fade_Shock_Limit"] = (fade_idx, fade_dir, fade_lim)

    # 2. Micro_Pullback_Limit: EMA9 > EMA21 & close > EMA9 (long), < (short)
    e9, e21 = d.ema9, d.ema21
    valid_ema = valid_atr & np.isfinite(e9) & np.isfinite(e21)
    mp_long = valid_ema & (e9 > e21) & (c > e9)
    mp_short = valid_ema & (e9 < e21) & (c < e9)
    mp_cond = mp_long | mp_short
    mp_idx = np.flatnonzero(mp_cond)
    mp_dir = np.where(mp_long[mp_idx], 1, -1).astype(np.int8)
    mp_lim = c[mp_idx] - mp_dir * (0.30 * atr[mp_idx])
    out["Micro_Pullback_Limit"] = (mp_idx, mp_dir, mp_lim)

    # 3. Range_Edge_Limit: ZScore20 > 1.8 (short) or < -1.8 (long)
    z = d.zscore20
    valid_z = valid_atr & np.isfinite(z)
    re_short = valid_z & (z > 1.8)
    re_long = valid_z & (z < -1.8)
    re_cond = re_short | re_long
    re_idx = np.flatnonzero(re_cond)
    re_dir = np.where(re_long[re_idx], 1, -1).astype(np.int8)
    re_lim = c[re_idx] - re_dir * (0.20 * atr[re_idx])
    out["Range_Edge_Limit"] = (re_idx, re_dir, re_lim)

    # 4. Breakout_Retest_Limit: close > hi10 (long) or < lo10 (short)
    hi10, lo10 = d.hi10, d.lo10
    valid_bo = valid_atr & np.isfinite(hi10) & np.isfinite(lo10)
    bo_long = valid_bo & (c > hi10)
    bo_short = valid_bo & (c < lo10)
    bo_cond = bo_long | bo_short
    bo_idx = np.flatnonzero(bo_cond)
    bo_dir = np.where(bo_long[bo_idx], 1, -1).astype(np.int8)
    bo_lim = np.where(bo_dir > 0, hi10[bo_idx], lo10[bo_idx])
    out["Breakout_Retest_Limit"] = (bo_idx, bo_dir, bo_lim)

    return out


def simulate_limit_engine(
    sig_idx: np.ndarray,
    sig_dir: np.ndarray,
    sig_lim: np.ndarray,
    d: TFData,
    eng: EngineSpec,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Simulate non-overlapping limit orders with conservative SL-first exit."""
    n = len(d.close)
    o = d.open
    h = d.high
    lo = d.low
    c = d.close
    ts = d.ts_sec
    dt = d.dt
    spr_px = d.spread_px
    atr_arr = d.atr14
    gate_ok = d.active_mask & d.spread_ok
    bar_sec = d.bar_sec

    expiry = eng.expiry
    sl_mult = eng.sl_mult
    tp_mult = eng.tp_mult
    hold_bars = eng.max_hold
    limit_end_pad = expiry + hold_bars

    elig_dt: list[np.datetime64] = []
    out_dt: list[np.datetime64] = []
    out_gpnl: list[float] = []
    out_sl: list[float] = []
    out_spr: list[float] = []

    free_bar = 0
    n_sig = len(sig_idx)

    for k in range(n_sig):
        t = int(sig_idx[k])
        if t < free_bar:
            continue
        p_idx = t + 1
        if p_idx + limit_end_pad >= n:
            break
        if ts[p_idx] - ts[t] != bar_sec:
            continue
        if not gate_ok[p_idx]:
            continue

        atr_val = float(atr_arr[t])
        direction = int(sig_dir[k])
        limit_px = float(sig_lim[k])

        elig_dt.append(dt[p_idx])

        filled = False
        fill_idx = -1
        entry_px = 0.0
        gapped_in = False

        for m in range(p_idx, p_idx + expiry):
            if m > p_idx:
                if ts[m] - ts[m - 1] != bar_sec or not gate_ok[m]:
                    break
            om = float(o[m])
            if direction > 0:
                if om <= limit_px:
                    filled = True
                    fill_idx = m
                    entry_px = om
                    gapped_in = True
                    break
                if float(lo[m]) <= limit_px:
                    filled = True
                    fill_idx = m
                    entry_px = limit_px
                    gapped_in = False
                    break
            else:
                if om >= limit_px:
                    filled = True
                    fill_idx = m
                    entry_px = om
                    gapped_in = True
                    break
                if float(h[m]) >= limit_px:
                    filled = True
                    fill_idx = m
                    entry_px = limit_px
                    gapped_in = False
                    break

        if not filled:
            free_bar = p_idx + expiry
            continue

        sl_dist = sl_mult * atr_val
        tp_dist = tp_mult * atr_val
        sl_px = entry_px - direction * sl_dist
        tp_px = entry_px + direction * tp_dist

        exit_idx = fill_idx
        exit_px = 0.0
        exited = False

        # Conservative SL-first check on fill bar
        if direction > 0:
            if float(lo[fill_idx]) <= sl_px:
                exit_px = sl_px
                exited = True
            elif gapped_in and float(h[fill_idx]) >= tp_px:
                exit_px = tp_px
                exited = True
        else:
            if float(h[fill_idx]) >= sl_px:
                exit_px = sl_px
                exited = True
            elif gapped_in and float(lo[fill_idx]) <= tp_px:
                exit_px = tp_px
                exited = True

        if not exited:
            end_idx = min(fill_idx + hold_bars, n - 1)
            exit_idx = end_idx
            exit_px = float(c[end_idx])
            for j in range(fill_idx + 1, end_idx + 1):
                oj = float(o[j])
                if direction > 0:
                    if oj <= sl_px:
                        exit_px = oj
                        exit_idx = j
                        break
                    if float(lo[j]) <= sl_px:
                        exit_px = sl_px
                        exit_idx = j
                        break
                    if oj >= tp_px:
                        exit_px = oj
                        exit_idx = j
                        break
                    if float(h[j]) >= tp_px:
                        exit_px = tp_px
                        exit_idx = j
                        break
                else:
                    if oj >= sl_px:
                        exit_px = oj
                        exit_idx = j
                        break
                    if float(h[j]) >= sl_px:
                        exit_px = sl_px
                        exit_idx = j
                        break
                    if oj <= tp_px:
                        exit_px = oj
                        exit_idx = j
                        break
                    if float(lo[j]) <= tp_px:
                        exit_px = tp_px
                        exit_idx = j
                        break

        gpnl = direction * (exit_px - entry_px)
        out_dt.append(dt[fill_idx])
        out_gpnl.append(gpnl)
        out_sl.append(sl_dist)
        out_spr.append(float(spr_px[fill_idx]))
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


def _split_masks(dt_arr: np.ndarray) -> dict[str, np.ndarray]:
    return {
        "IS": dt_arr < IS_END,
        "VALID": (dt_arr >= IS_END) & (dt_arr < VALID_END),
        "HOLDOUT": dt_arr >= VALID_END,
    }


def calc_stats(
    pnl: np.ndarray,
    sl_dist: np.ndarray,
    n_elig: int,
    n_days: int,
) -> dict[str, float]:
    """Compute N, Fill Rate, Trades/Day, WR, PF, ExpR, t-stat, p_val, p_pos."""
    n = int(len(pnl))
    fill_rate = (n / n_elig) if n_elig > 0 else float("nan")
    tpd = (n / n_days) if n_days > 0 else float("nan")
    if n == 0:
        return {
            "n": 0,
            "n_elig": n_elig,
            "fill_rate": fill_rate,
            "tpd": tpd,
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
        "n_elig": n_elig,
        "fill_rate": fill_rate,
        "tpd": tpd,
        "wr": wr,
        "pf": pf,
        "exp_r": exp_r,
        "t_stat": t_stat,
        "p_val": p_val,
        "p_pos": p_pos,
    }


def apply_bh_fdr(records: list[dict], tier: str) -> None:
    """Apply Benjamini-Hochberg FDR on VALID one-sided p_pos for N >= 100 in `tier`."""
    tier_recs = [
        r
        for r in records
        if r["tier"] == tier
        and r["VALID"]["n"] >= MIN_VALID_N
        and np.isfinite(r["VALID"]["p_pos"])
    ]
    for r in records:
        if r["tier"] == tier:
            r["valid_bh_q"] = float("nan")
            r["fdr_05"] = False
            r["fdr_10"] = False

    m = len(tier_recs)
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


def _fmt(val: float, fmt_str: str) -> str:
    if not np.isfinite(val):
        return "-"
    return format(val, fmt_str)


def fmt_st(st: dict[str, float]) -> str:
    n = int(st["n"])
    if n == 0:
        return "0 / - / - / - / - / - / - / -"
    return (
        f"{n} / {_fmt(st['fill_rate'] * 100.0, '.1f')}% / {_fmt(st['tpd'], '.2f')} / "
        f"{_fmt(st['wr'] * 100.0, '.1f')}% / {_fmt(st['pf'], '.2f')} / "
        f"{_fmt(st['exp_r'], '+.4f')} / {_fmt(st['t_stat'], '+.2f')} / {_fmt(st['p_val'], '.2e')}"
    )


def write_report(records: list[dict], elapsed_sec: float) -> None:
    """Write full markdown report to scalp_limit_lab/report_limit_grid.md."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    hdr_split = (
        "| Symbol | TF | Engine | q_VALID | "
        "IS (N / Fill% / Tr/d / WR / PF / ExpR / t / p) | "
        "VALID (N / Fill% / Tr/d / WR / PF / ExpR / t / p) | "
        "HOLDOUT (N / Fill% / Tr/d / WR / PF / ExpR / t / p) |"
    )
    lines: list[str] = [
        "# Aggressive Limit-Order Scalping Grid Lab (M1 & M5)",
        "",
        "## 1. Experiment Design (Zero-Lookahead)",
        (
            "- **Pairs (11)**: `XAUUSD, XAGUSD, EURUSD, USDJPY, GBPJPY, "
            "GER40, USA100, USA500, USOIL.S, BTCUSD, ETHUSD`"
        ),
        "- **Timeframes**: `M1` (60s) and `M5` (300s, resampled `left`/`left`)",
        (
            "- **Hours**: Non-crypto `09:00..21:00` server time; "
            "Crypto (`BTCUSD, ETHUSD`) `00:00..23:59`"
        ),
        (
            "- **SpreadGate**: Strictly causal "
            "`spread_px <= 1.25 * rolling_20d_med_spread_shifted_1 + 1e-9`"
        ),
        (
            "- **Splits**: `IS (< 2024-01-01)`, "
            "`VALID (2024-01-01 .. 2025-06-30)`, `HOLDOUT (>= 2025-07-01)`"
        ),
        "- **Engines**:",
        (
            "  1. `Fade_Shock_Limit`: `|close[t]-open[t]| > 1.8*ATR14[t-1]`, "
            "limit at `close[t]+sign*0.25*ATR14[t]`, valid 2 bars, `SL=1.2`, `TP=1.0`, `MaxHold=6`"
        ),
        (
            "  2. `Micro_Pullback_Limit`: `EMA9 > EMA21 & close > EMA9` (or `<`), "
            "limit at `close[t]-dir*0.30*ATR14[t]`, valid 2 bars, `SL=1.2`, `TP=1.2`, `MaxHold=8`"
        ),
        (
            "  3. `Range_Edge_Limit`: `ZScore20 > 1.8` (short) or `< -1.8` (long), "
            "limit at `close[t]-dir*0.20*ATR14[t]`, valid 2 bars, `SL=1.5`, `TP=1.0`, `MaxHold=8`"
        ),
        (
            "  4. `Breakout_Retest_Limit`: `close[t] > hi10` (or `< lo10`), "
            "limit at `hi10`/`lo10`, valid 3 bars, `SL=1.2`, `TP=1.5`, `MaxHold=10`"
        ),
        (
            "- **Fill & Exit**: Gap-through fills at `open[k]`, else `limit_px`. "
            "Conservative SL-first intrabar ordering."
        ),
        (
            "- **Cost Tiers**: `Gross` (0), `Net_Limit_Tight` (`0.10 * spread_px[fill_bar]`), "
            "`Net_Limit_CFD` (`0.25 * spread_px[fill_bar]`)"
        ),
        (
            f"- **Multiple Testing**: BH-FDR on `VALID` (`N >= {MIN_VALID_N}`) per tier "
            f"(`q < 0.05` and `q < 0.10`). Runtime: `{elapsed_sec:.1f}s`."
        ),
        "",
        "## 2. BH-FDR Summary (VALID N >= 100)",
        "",
        (
            "| Cost Tier | Total Tested | VALID N>=100 | VALID ExpR>0 | "
            "FDR q<0.10 | FDR q<0.05 | Holdout ExpR>0 (q<0.10) | Holdout ExpR>0 (q<0.05) |"
        ),
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for tier_name, _ in COST_TIERS:
        t_recs = [r for r in records if r["tier"] == tier_name]
        n100 = [r for r in t_recs if r["VALID"]["n"] >= MIN_VALID_N]
        pos_v = [
            r
            for r in n100
            if np.isfinite(r["VALID"]["exp_r"]) and r["VALID"]["exp_r"] > 0.0
        ]
        fdr10 = [r for r in n100 if r["fdr_10"]]
        fdr05 = [r for r in n100 if r["fdr_05"]]
        ho10 = [
            r
            for r in fdr10
            if np.isfinite(r["HOLDOUT"]["exp_r"]) and r["HOLDOUT"]["exp_r"] > 0.0
        ]
        ho05 = [
            r
            for r in fdr05
            if np.isfinite(r["HOLDOUT"]["exp_r"]) and r["HOLDOUT"]["exp_r"] > 0.0
        ]
        lines.append(
            f"| {tier_name} | {len(t_recs)} | {len(n100)} | {len(pos_v)} | "
            f"{len(fdr10)} | {len(fdr05)} | {len(ho10)}/{len(fdr10)} | {len(ho05)}/{len(fdr05)} |"
        )

    for tier_name, _ in COST_TIERS:
        lines.extend(
            [
                "",
                f"## 3. BH-FDR Survivors (`q < 0.10`) — {tier_name}",
                "",
                hdr_split,
                "|---|---|---|---:|---|---|---|",
            ]
        )
        surv = [r for r in records if r["tier"] == tier_name and r["fdr_10"]]
        surv.sort(key=lambda r: (r["valid_bh_q"], -r["VALID"]["exp_r"]))
        if not surv:
            lines.append("| *None* | - | - | - | - | - | - |")
        else:
            for r in surv:
                lines.append(
                    f"| {r['symbol']} | {r['tf']} | {r['engine']} | "
                    f"{_fmt(r['valid_bh_q'], '.4f')} | "
                    f"{fmt_st(r['IS'])} | {fmt_st(r['VALID'])} | {fmt_st(r['HOLDOUT'])} |"
                )

    lines.extend(
        [
            "",
            "## 4. Top 15 Setups on `Net_Limit_CFD` by VALID `t-stat` (N >= 100)",
            "",
            hdr_split,
            "|---|---|---|---:|---|---|---|",
        ]
    )
    cfd_n100 = [
        r
        for r in records
        if r["tier"] == "Net_Limit_CFD"
        and r["VALID"]["n"] >= MIN_VALID_N
        and np.isfinite(r["VALID"]["t_stat"])
    ]
    cfd_n100.sort(key=lambda r: -r["VALID"]["t_stat"])
    for r in cfd_n100[:15]:
        lines.append(
            f"| {r['symbol']} | {r['tf']} | {r['engine']} | "
            f"{_fmt(r['valid_bh_q'], '.4f')} | "
            f"{fmt_st(r['IS'])} | {fmt_st(r['VALID'])} | {fmt_st(r['HOLDOUT'])} |"
        )

    lines.extend(
        [
            "",
            "## 5. Engine & Timeframe Breakdown (VALID N >= 100)",
            "",
            (
                "| Tier | TF | Engine | Setups | VALID ExpR>0 | "
                "Mean VALID ExpR | Mean Fill% | Mean Tr/d | FDR q<0.10 |"
            ),
            "|---|---|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for tier_name, _ in COST_TIERS:
        for tf_name, _, _ in TIMEFRAMES:
            for eng in ENGINES:
                sub = [
                    r
                    for r in records
                    if r["tier"] == tier_name
                    and r["tf"] == tf_name
                    and r["engine"] == eng.name
                    and r["VALID"]["n"] >= MIN_VALID_N
                ]
                if not sub:
                    continue
                pos_cnt = sum(1 for r in sub if r["VALID"]["exp_r"] > 0.0)
                mean_expr = float(np.mean([r["VALID"]["exp_r"] for r in sub]))
                mean_fill = float(np.mean([r["VALID"]["fill_rate"] * 100.0 for r in sub]))
                mean_tpd = float(np.mean([r["VALID"]["tpd"] for r in sub]))
                fdr_cnt = sum(1 for r in sub if r["fdr_10"])
                lines.append(
                    f"| {tier_name} | {tf_name} | {eng.name} | {len(sub)} | {pos_cnt} | "
                    f"{mean_expr:+.4f} | {mean_fill:.1f}% | {mean_tpd:.2f} | {fdr_cnt} |"
                )

    gross_fdr05 = sum(1 for r in records if r["tier"] == "Gross" and r["fdr_05"])
    tight_fdr05 = sum(1 for r in records if r["tier"] == "Net_Limit_Tight" and r["fdr_05"])
    cfd_fdr05 = sum(1 for r in records if r["tier"] == "Net_Limit_CFD" and r["fdr_05"])
    cfd_ho_pos = sum(
        1
        for r in records
        if r["tier"] == "Net_Limit_CFD"
        and r["fdr_10"]
        and np.isfinite(r["HOLDOUT"]["exp_r"])
        and r["HOLDOUT"]["exp_r"] > 0.0
    )

    lines.extend(
        [
            "",
            "## 6. Diagnosis & Next Methodology",
            "",
            (
                f"- **Gross vs Net Attrition**: `Gross` produced **{gross_fdr05}** "
                f"BH-FDR (`q < 0.05`) survivors, `Net_Limit_Tight` (`0.10x` spread) "
                f"produced **{tight_fdr05}**, and `Net_Limit_CFD` (`0.25x` spread) "
                f"produced **{cfd_fdr05}** (with **{cfd_ho_pos}** `q < 0.10` survivors "
                "remaining positive in `HOLDOUT`)."
            ),
            (
                "- **Adverse Selection on Limit Fills**: Passive limit orders on M1/M5 "
                "naturally suffer adverse selection (the orders that fill are "
                "disproportionately the ones where price keeps moving through the level). "
                "Conservative SL-first intrabar ordering on the fill bar captures this "
                "realistically."
            ),
            "- **Next Methodology**:",
            (
                "  1. Filter surviving engines by **volatility/compression regime** "
                "(e.g., `ATR6/ATR24` or session-specific liquidity windows like "
                "London/NY overlap) rather than full 12h/24h windows."
            ),
            (
                "  2. Replace fixed symmetric/tight `TP=1.0..1.5*ATR14` with **BE_Trail** "
                "(`BE @ +1.0*ATR -> +0.1*ATR`, `TP=3.0*ATR`) on the surviving "
                "`(symbol, tf, engine)` pairs to capture tail winners."
            ),
            (
                "  3. Test **multi-bar confirmation** or **microstructure spread-shrink** "
                "filters before placing limit orders to reduce adverse-selection fills."
            ),
        ]
    )

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    t_start = time.time()
    records: list[dict] = []

    for sym in SYMBOLS:
        t0 = time.time()
        tfs = load_symbol_tfs(sym)
        for tf_name, _, _ in TIMEFRAMES:
            d = tfs[tf_name]
            sigs = generate_engine_signals(d)
            for eng in ENGINES:
                s_idx, s_dir, s_lim = sigs[eng.name]
                edt, gpnl, sl_arr, spr_arr, elig_dt = simulate_limit_engine(
                    s_idx, s_dir, s_lim, d, eng
                )
                f_masks = _split_masks(edt)
                e_masks = _split_masks(elig_dt)

                for tier_name, cost_mult in COST_TIERS:
                    rec: dict[str, object] = {
                        "symbol": sym,
                        "tf": tf_name,
                        "engine": eng.name,
                        "tier": tier_name,
                    }
                    for sp_name in ("IS", "VALID", "HOLDOUT"):
                        fm = f_masks[sp_name]
                        em = e_masks[sp_name]
                        pnl_sub = gpnl[fm] - cost_mult * spr_arr[fm]
                        rec[sp_name] = calc_stats(
                            pnl_sub,
                            sl_arr[fm],
                            n_elig=int(np.sum(em)),
                            n_days=d.active_days[sp_name],
                        )
                    records.append(rec)
        print(f"[{sym}] done in {time.time() - t0:.2f}s", flush=True)

    for tier_name, _ in COST_TIERS:
        apply_bh_fdr(records, tier_name)

    elapsed = time.time() - t_start
    write_report(records, elapsed)

    print(f"\nCompleted {len(records)} records in {elapsed:.1f}s -> {REPORT_PATH}")
    for tier_name, _ in COST_TIERS:
        fdr05 = [r for r in records if r["tier"] == tier_name and r["fdr_05"]]
        fdr10 = [r for r in records if r["tier"] == tier_name and r["fdr_10"]]
        ho05 = [
            r
            for r in fdr05
            if np.isfinite(r["HOLDOUT"]["exp_r"]) and r["HOLDOUT"]["exp_r"] > 0.0
        ]
        ho10 = [
            r
            for r in fdr10
            if np.isfinite(r["HOLDOUT"]["exp_r"]) and r["HOLDOUT"]["exp_r"] > 0.0
        ]
        print(
            f"  {tier_name:16s}: q<0.05={len(fdr05):2d} (HO>0: {len(ho05):2d}) | "
            f"q<0.10={len(fdr10):2d} (HO>0: {len(ho10):2d})"
        )


if __name__ == "__main__":
    main()
