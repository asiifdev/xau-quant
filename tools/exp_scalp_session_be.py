#!/usr/bin/env python3
"""
Lab C: Session-Specific Windows + Breakeven/Trailing Management on M5.

Tests whether session-specific peak-liquidity windows + BE_Trail trade management
unlock Net-positive fast scalping on the 5 lowest-spread / highest-gross-edge MT5 pairs:
  USA100, GER40, GBPJPY, USOIL.S, XAUUSD

Strict chronological split (broker server time):
  - IS:      < 2024-01-01
  - VALID:   2024-01-01 .. 2025-06-30
  - HOLDOUT: >= 2025-07-01

Adaptive Rolling SpreadGate (strictly causal):
  - entry_spread <= 1.25 * rolling_20d_med_spread + 1e-9 (shifted 1 bar)

Session Windows (broker server time):
  - GER40, GBPJPY:           London_Open (09:00..13:00) vs NY_Overlap (14:00..18:00)
  - USA100, USOIL.S, XAUUSD: NY_Open (15:00..19:00)     vs Full_Liquid (09:00..21:00)

Exit / Trade Management (MaxHold = 12 bars [60m], conservative intrabar SL-first):
  - Fixed:    SL = 1.5 * ATR14, TP = 2.5 * ATR14
  - BE_Trail: SL = 1.5 * ATR14, move SL to Entry + 0.1 * ATR14 once +1.0 * ATR14 reached,
              TP = 3.0 * ATR14

Signals (evaluated at bar t, entered at t+1 open):
  - Impulse_2ATR_Follow: |c[t] - c[t-1]| > 2.0 * ATR14[t] -> Follow
  - Impulse_2ATR_Fade:   |c[t] - c[t-1]| > 2.0 * ATR14[t] -> Fade
  - Trend24_Pullback:    c[t] > EMA24[t] & diff[t] < 0 -> Long;
                         c[t] < EMA24[t] & diff[t] > 0 -> Short
  - Range_Breakout_6:    ATR6/ATR24 < IS_p25 & break of prior 6-bar high/low

Cost Models:
  - Net_Std: gpnl - 1.15 * spread_px
  - Net_ECN: gpnl - 0.35 * spread_px

Outputs:
  - reports/lab_scalp_session_be.md
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "lab_scalp_session_be.md"

SYMBOLS = ["USA100", "GER40", "GBPJPY", "USOIL.S", "XAUUSD"]

SESSION_WINDOWS: dict[str, list[tuple[str, int, int]]] = {
    "GER40": [("London_Open", 9, 13), ("NY_Overlap", 14, 18)],
    "GBPJPY": [("London_Open", 9, 13), ("NY_Overlap", 14, 18)],
    "USA100": [("NY_Open", 15, 19), ("Full_Liquid", 9, 21)],
    "USOIL.S": [("NY_Open", 15, 19), ("Full_Liquid", 9, 21)],
    "XAUUSD": [("NY_Open", 15, 19), ("Full_Liquid", 9, 21)],
}

IS_END = np.datetime64("2024-01-01T00:00:00")
VALID_END = np.datetime64("2025-07-01T00:00:00")

MAX_HOLD = 12
SL_MULT = 1.5
TP_FIXED = 2.5
BE_TRIG = 1.0
BE_LOCK = 0.1
TP_BE = 3.0

MULT_STD = 1.15
MULT_ECN = 0.35


@dataclass
class M5SymbolData:
    symbol: str
    point: float
    dt: np.ndarray
    ts_sec: np.ndarray
    hour: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    spread: np.ndarray
    roll_med_spread: np.ndarray
    spread_ok: np.ndarray
    contig_prev: np.ndarray
    diff_m5: np.ndarray
    atr6: np.ndarray
    atr14: np.ndarray
    atr24: np.ndarray
    comp: np.ndarray
    ema24: np.ndarray
    hi6: np.ndarray
    lo6: np.ndarray
    is_mask: np.ndarray
    is_comp_p25: float


def load_m5_symbol(sym: str) -> M5SymbolData:
    """Load M1 CSV + spec CSV, resample to M5, and compute causal indicators and SpreadGate."""
    sp = pd.read_csv(DATA_DIR / f"{sym}_spec.csv").set_index("key")["value"]
    point = float(sp["point"])

    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "spread"],
    )
    df = df.drop_duplicates("time").sort_values("time").reset_index(drop=True)
    df["dt"] = pd.to_datetime(df["time"], unit="s")
    df = df.set_index("dt")

    m5 = (
        df.resample("5min", label="left", closed="left")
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

    dt_pd = m5.index
    dt = dt_pd.to_numpy(dtype="datetime64[s]")
    ts_sec = dt_pd.as_unit("s").asi8.astype(np.int64)
    hour = dt_pd.hour.to_numpy(dtype=np.int32)

    o = m5["open"].to_numpy(dtype=np.float64)
    h = m5["high"].to_numpy(dtype=np.float64)
    lo = m5["low"].to_numpy(dtype=np.float64)
    c = m5["close"].to_numpy(dtype=np.float64)
    spr = m5["spread"].to_numpy(dtype=np.float64)

    # Strictly causal 20-day rolling median spread shifted 1 bar
    roll_med = (
        m5["spread"].rolling("20D", min_periods=100).median().shift(1).to_numpy(dtype=np.float64)
    )
    spread_ok = np.isfinite(roll_med) & (spr <= 1.25 * roll_med + 1e-9)

    n = len(c)
    contig_prev = np.zeros(n, dtype=bool)
    contig_prev[1:] = (ts_sec[1:] - ts_sec[:-1]) == 300

    diff_m5 = np.full(n, np.nan, dtype=np.float64)
    diff_m5[1:] = np.where(contig_prev[1:], c[1:] - c[:-1], np.nan)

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

    is_mask = dt < IS_END
    liq_mask = (hour >= 9) & (hour < 21)
    is_comp_vals = comp[is_mask & liq_mask]
    is_comp_vals = is_comp_vals[np.isfinite(is_comp_vals)]
    is_comp_p25 = float(np.percentile(is_comp_vals, 25)) if len(is_comp_vals) > 0 else 0.85

    return M5SymbolData(
        symbol=sym,
        point=point,
        dt=dt,
        ts_sec=ts_sec,
        hour=hour,
        open=o,
        high=h,
        low=lo,
        close=c,
        spread=spr,
        roll_med_spread=roll_med,
        spread_ok=spread_ok,
        contig_prev=contig_prev,
        diff_m5=diff_m5,
        atr6=atr6,
        atr14=atr14,
        atr24=atr24,
        comp=comp,
        ema24=ema24,
        hi6=hi6,
        lo6=lo6,
        is_mask=is_mask,
        is_comp_p25=is_comp_p25,
    )


def simulate_m5_trades(
    sig_indices: np.ndarray,
    sig_dirs: np.ndarray,
    data: M5SymbolData,
    hour_start: int,
    hour_end: int,
    exit_mode: str,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Simulate non-overlapping M5 market trades entered at open[t+1].

    exit_mode:
      - 'Fixed':    SL = 1.5*ATR14, TP = 2.5*ATR14
      - 'BE_Trail': SL = 1.5*ATR14, move SL to Entry + 0.1*ATR14 once +1.0*ATR14 reached,
                    TP = 3.0*ATR14
    Uses conservative intrabar SL-first ordering.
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
    session_ok = (data.hour >= hour_start) & (data.hour < hour_end)
    spr_ok = data.spread_ok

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
        if entry_idx + MAX_HOLD >= n:
            continue
        if ts[entry_idx] - ts[t] != 300:
            continue
        if not (session_ok[entry_idx] and spr_ok[entry_idx]):
            continue
        atr = atr_arr[t]
        if not (np.isfinite(atr) and atr > 0.0):
            continue

        d = int(sig_dirs[k])
        entry_px = o[entry_idx]
        sl_dist = SL_MULT * atr
        sl_px = entry_px - d * sl_dist

        if exit_mode == "Fixed":
            tp_mult = TP_FIXED
        elif exit_mode == "BE_Trail":
            tp_mult = TP_BE
        else:
            raise ValueError(f"Unknown exit_mode: {exit_mode}")

        tp_px = entry_px + d * (tp_mult * atr)
        be_trig_px = entry_px + d * (BE_TRIG * atr)
        be_sl_px = entry_px + d * (BE_LOCK * atr)
        be_active = False

        gpnl = 0.0
        exit_idx = entry_idx + MAX_HOLD - 1
        done = False

        for j in range(entry_idx, entry_idx + MAX_HOLD):
            if j > entry_idx and ts[j] - ts[j - 1] > 300:
                gpnl = d * (c[j - 1] - entry_px)
                exit_idx = j - 1
                done = True
                break

            # Conservative SL-first check against currently active SL
            hit_sl = (lo[j] <= sl_px) if d > 0 else (h[j] >= sl_px)
            if hit_sl:
                gpnl = d * (sl_px - entry_px)
                exit_idx = j
                done = True
                break

            # Check TP
            hit_tp = (h[j] >= tp_px) if d > 0 else (lo[j] <= tp_px)
            if hit_tp:
                gpnl = tp_mult * atr
                exit_idx = j
                done = True
                break

            # For BE_Trail: if +1.0 ATR reached on bar j (and neither SL nor TP hit),
            # tighten SL to Entry + 0.1 ATR for subsequent bars j+1..
            if exit_mode == "BE_Trail" and not be_active:
                hit_trig = (h[j] >= be_trig_px) if d > 0 else (lo[j] <= be_trig_px)
                if hit_trig:
                    be_active = True
                    sl_px = be_sl_px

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


def bh_fdr(p_vals: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg FDR adjustment preserving NaNs."""
    q_vals = np.full_like(p_vals, np.nan, dtype=np.float64)
    valid_idx = np.where(np.isfinite(p_vals))[0]
    m = len(valid_idx)
    if m == 0:
        return q_vals
    p_sub = p_vals[valid_idx]
    order = np.argsort(p_sub)
    ranked_p = p_sub[order]
    raw_q = ranked_p * m / np.arange(1, m + 1, dtype=np.float64)
    # Enforce monotonicity from largest to smallest p-value
    adj_q = np.minimum.accumulate(raw_q[::-1])[::-1]
    adj_q = np.clip(adj_q, 0.0, 1.0)
    q_sub = np.empty_like(adj_q)
    q_sub[order] = adj_q
    q_vals[valid_idx] = q_sub
    return q_vals


def generate_signals(data: M5SymbolData) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Generate the 4 causal signal sets on M5 data."""
    valid_atr = (
        data.contig_prev & np.isfinite(data.diff_m5) & np.isfinite(data.atr14) & (data.atr14 > 0.0)
    )

    # 1 & 2. Impulse_2ATR Follow & Fade
    imp_mask = valid_atr & (np.abs(data.diff_m5) > 2.0 * data.atr14)
    imp_idx = np.where(imp_mask)[0]
    imp_sign = np.sign(data.diff_m5[imp_idx]).astype(np.int32)

    # 3. Trend24_Pullback
    valid_t24 = valid_atr & np.isfinite(data.ema24)
    long_pb = valid_t24 & (data.close > data.ema24) & (data.diff_m5 < 0.0)
    short_pb = valid_t24 & (data.close < data.ema24) & (data.diff_m5 > 0.0)
    pb_mask = long_pb | short_pb
    pb_idx = np.where(pb_mask)[0]
    pb_dir = np.where(long_pb[pb_idx], 1, -1).astype(np.int32)

    # 4. Range_Breakout_6 after ATR6/ATR24 compression
    valid_rb = (
        valid_atr
        & np.isfinite(data.comp)
        & (data.comp < data.is_comp_p25)
        & np.isfinite(data.hi6)
        & np.isfinite(data.lo6)
    )
    long_rb = valid_rb & (data.close > data.hi6)
    short_rb = valid_rb & (data.close < data.lo6)
    rb_mask = long_rb | short_rb
    rb_idx = np.where(rb_mask)[0]
    rb_dir = np.where(long_rb[rb_idx], 1, -1).astype(np.int32)

    return {
        "Impulse_2ATR_Follow": (imp_idx, imp_sign),
        "Impulse_2ATR_Fade": (imp_idx, -imp_sign),
        "Trend24_Pullback": (pb_idx, pb_dir),
        "Range_Breakout_6": (rb_idx, rb_dir),
    }


def evaluate_config(
    symbol: str,
    session_name: str,
    exit_mode: str,
    signal_name: str,
    entry_dt: np.ndarray,
    gpnl: np.ndarray,
    sl_dist: np.ndarray,
    spr_px: np.ndarray,
) -> dict:
    """Evaluate Gross, Net_Std (1.15x), and Net_ECN (0.35x) across IS/VALID/HOLDOUT."""
    splits = {
        "IS": entry_dt < IS_END,
        "VALID": (entry_dt >= IS_END) & (entry_dt < VALID_END),
        "HOLDOUT": entry_dt >= VALID_END,
    }
    res: dict[str, object] = {
        "symbol": symbol,
        "session": session_name,
        "exit_mode": exit_mode,
        "signal": signal_name,
    }
    for sp_name, mask in splits.items():
        g_sub = gpnl[mask]
        sl_sub = sl_dist[mask]
        spr_sub = spr_px[mask]
        res[f"{sp_name}_Gross"] = calc_metrics(g_sub, sl_sub)
        res[f"{sp_name}_Net_Std"] = calc_metrics(g_sub - MULT_STD * spr_sub, sl_sub)
        res[f"{sp_name}_Net_ECN"] = calc_metrics(g_sub - MULT_ECN * spr_sub, sl_sub)

    res["surv_std"] = all(
        res[f"{sp}_Net_Std"]["n"] >= 30
        and np.isfinite(res[f"{sp}_Net_Std"]["exp_r"])
        and res[f"{sp}_Net_Std"]["exp_r"] > 0.0
        for sp in ("IS", "VALID", "HOLDOUT")
    )
    res["surv_ecn"] = all(
        res[f"{sp}_Net_ECN"]["n"] >= 30
        and np.isfinite(res[f"{sp}_Net_ECN"]["exp_r"])
        and res[f"{sp}_Net_ECN"]["exp_r"] > 0.0
        for sp in ("IS", "VALID", "HOLDOUT")
    )
    return res


def fmt_m(m: dict[str, float | int], q_val: float | None = None) -> str:
    if m["n"] == 0:
        base = "0 | - | - | - | - | -"
    else:
        wr_s = f"{m['wr'] * 100:.1f}%"
        pf_s = f"{m['pf']:.2f}" if np.isfinite(m["pf"]) else "inf"
        exp_s = f"{m['exp_r']:+.4f}R"
        t_s = f"{m['t_stat']:+.2f}" if np.isfinite(m["t_stat"]) else "-"
        p_s = f"{m['p_val']:.4g}" if np.isfinite(m["p_val"]) else "-"
        base = f"{m['n']} | {wr_s} | {pf_s} | {exp_s} | {t_s} | {p_s}"
    if q_val is not None:
        q_s = f"{q_val:.4g}" if np.isfinite(q_val) else "-"
        return f"{base} | {q_s}"
    return base


def write_report(data_map: dict[str, M5SymbolData], results: list[dict]) -> None:
    lines: list[str] = []
    lines.append("# Lab C: Session-Specific Windows + Breakeven/Trailing Management on M5")
    lines.append("")
    lines.append("## 1. Experiment Design & Data Diagnostics")
    lines.append(
        "- **Universe**: `USA100`, `GER40`, `GBPJPY`, `USOIL.S`, `XAUUSD` "
        "(M1 resampled to M5, 2021-11 .. 2026-11)"
    )
    lines.append(
        "- **Splits (Server Time)**: `IS < 2024-01-01` | "
        "`VALID: 2024-01-01..2025-06-30` | `HOLDOUT >= 2025-07-01`"
    )
    lines.append(
        "- **Adaptive Rolling SpreadGate**: "
        "`entry_spread <= 1.25 * rolling_20d_med_spread + 1e-9` (shifted 1 bar, strictly causal)"
    )
    lines.append("- **Exit Modes (`MaxHold = 12` bars / 60m, conservative SL-first)**:")
    lines.append("  - `Fixed`: `SL = 1.5 * ATR14`, `TP = 2.5 * ATR14`")
    lines.append(
        "  - `BE_Trail`: `SL = 1.5 * ATR14`, move SL to `Entry + 0.1 * ATR14` "
        "once `+1.0 * ATR14` reached, `TP = 3.0 * ATR14`"
    )
    lines.append(
        "- **Cost Models**: `Net_Std = gpnl - 1.15 * spread_px`, "
        "`Net_ECN = gpnl - 0.35 * spread_px`"
    )
    lines.append(
        "- **Signals**: `Impulse_2ATR_Follow`, `Impulse_2ATR_Fade`, "
        "`Trend24_Pullback`, `Range_Breakout_6` (`comp < IS_p25`)"
    )
    lines.append("")

    lines.append("### Data & SpreadGate Pass Rates")
    lines.append(
        "| Symbol | Point | M5 Bars | IS Comp p25 | "
        "Session 1 (Pass IS/VA/HO) | Session 2 (Pass IS/VA/HO) |"
    )
    lines.append("|---|---:|---:|---:|---|---|")
    for sym in SYMBOLS:
        d = data_map[sym]
        is_m = d.dt < IS_END
        va_m = (d.dt >= IS_END) & (d.dt < VALID_END)
        ho_m = d.dt >= VALID_END
        sess_strs = []
        for s_name, hs, he in SESSION_WINDOWS[sym]:
            sm = (d.hour >= hs) & (d.hour < he)
            p_is = float(np.mean(d.spread_ok[is_m & sm]) * 100.0)
            p_va = float(np.mean(d.spread_ok[va_m & sm]) * 100.0)
            p_ho = float(np.mean(d.spread_ok[ho_m & sm]) * 100.0)
            sess_strs.append(
                f"{s_name} [{hs:02d}..{he:02d}] ({p_is:.1f}%/{p_va:.1f}%/{p_ho:.1f}%)"
            )
        lines.append(
            f"| {sym} | {d.point:.5f} | {len(d.close):,} | {d.is_comp_p25:.3f} | "
            f"{sess_strs[0]} | {sess_strs[1]} |"
        )
    lines.append("")

    surv_std = [r for r in results if r["surv_std"]]
    surv_ecn = [r for r in results if r["surv_ecn"]]
    fdr_std_pass = [
        r for r in surv_std if np.isfinite(r["q_valid_std"]) and r["q_valid_std"] < 0.05
    ]
    fdr_ecn_pass = [
        r for r in surv_ecn if np.isfinite(r["q_valid_ecn"]) and r["q_valid_ecn"] < 0.05
    ]

    lines.append("## 2. Cross-Split Survivors Summary (N >= 30 in IS, VALID, HOLDOUT)")
    lines.append(
        f"- Total configurations tested: **{len(results)}** "
        "(5 pairs × 2 sessions × 2 exits × 4 signals)"
    )
    lines.append(
        f"- `Net_Std` (`1.15x` spread) cross-split survivors: **{len(surv_std)}** "
        f"(BH-FDR `q_VALID < 0.05`: **{len(fdr_std_pass)}**)"
    )
    lines.append(
        f"- `Net_ECN` (`0.35x` spread) cross-split survivors: **{len(surv_ecn)}** "
        f"(BH-FDR `q_VALID < 0.05`: **{len(fdr_ecn_pass)}**)"
    )
    lines.append("")

    if surv_std:
        lines.append("### `Net_Std` Cross-Split Survivors")
        lines.append(
            "| Symbol | Session | Exit | Signal | Split | Cost | N | WR | PF | "
            "ExpR | t-stat | p-val | q_VALID |"
        )
        lines.append("|---|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
        for r in sorted(
            surv_std,
            key=lambda x: min(
                x["IS_Net_Std"]["exp_r"],
                x["VALID_Net_Std"]["exp_r"],
                x["HOLDOUT_Net_Std"]["exp_r"],
            ),
            reverse=True,
        ):
            for sp in ("IS", "VALID", "HOLDOUT"):
                qv = r["q_valid_std"] if sp == "VALID" else None
                m_str = fmt_m(r[f"{sp}_Net_Std"], qv)
                lines.append(
                    f"| {r['symbol']} | {r['session']} | {r['exit_mode']} | "
                    f"{r['signal']} | {sp} | Net_Std | {m_str} |"
                )
        lines.append("")

    if surv_ecn:
        lines.append("### `Net_ECN` Cross-Split Survivors")
        lines.append(
            "| Symbol | Session | Exit | Signal | Split | Cost | N | WR | PF | "
            "ExpR | t-stat | p-val | q_VALID |"
        )
        lines.append("|---|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
        for r in sorted(
            surv_ecn,
            key=lambda x: min(
                x["IS_Net_ECN"]["exp_r"],
                x["VALID_Net_ECN"]["exp_r"],
                x["HOLDOUT_Net_ECN"]["exp_r"],
            ),
            reverse=True,
        ):
            for sp in ("IS", "VALID", "HOLDOUT"):
                qv = r["q_valid_ecn"] if sp == "VALID" else None
                m_str = fmt_m(r[f"{sp}_Net_ECN"], qv)
                lines.append(
                    f"| {r['symbol']} | {r['session']} | {r['exit_mode']} | "
                    f"{r['signal']} | {sp} | Net_ECN | {m_str} |"
                )
        lines.append("")

    # Section 3: Fixed vs BE_Trail paired comparison on VALID & HOLDOUT
    lines.append("## 3. Exit Comparison: `Fixed` vs `BE_Trail` (Paired by Symbol/Session/Signal)")
    lines.append("| Metric | Fixed Mean ExpR | BE_Trail Mean ExpR | BE_Trail Win Rate (Pairwise) |")
    lines.append("|---|---:|---:|---:|")
    by_key: dict[tuple[str, str, str], dict[str, dict]] = {}
    for r in results:
        by_key.setdefault((r["symbol"], r["session"], r["signal"]), {})[r["exit_mode"]] = r

    for sp in ("IS", "VALID", "HOLDOUT"):
        for cost_key in ("Gross", "Net_Std", "Net_ECN"):
            f_vals, b_vals = [], []
            for pair_d in by_key.values():
                fv = pair_d["Fixed"][f"{sp}_{cost_key}"]["exp_r"]
                bv = pair_d["BE_Trail"][f"{sp}_{cost_key}"]["exp_r"]
                if np.isfinite(fv) and np.isfinite(bv):
                    f_vals.append(fv)
                    b_vals.append(bv)
            if f_vals:
                f_arr = np.array(f_vals)
                b_arr = np.array(b_vals)
                win_pct = float(np.mean(b_arr > f_arr) * 100.0)
                n_wins = int(np.sum(b_arr > f_arr))
                lines.append(
                    f"| {sp} {cost_key} | {np.mean(f_arr):+.4f}R | {np.mean(b_arr):+.4f}R | "
                    f"{win_pct:.1f}% ({n_wins}/{len(f_arr)}) |"
                )
    lines.append("")

    # Section 4: Top 15 by VALID Net_ECN ExpR (N >= 30)
    n30_valid = [
        r for r in results if r["VALID_Net_ECN"]["n"] >= 30 and r["HOLDOUT_Net_ECN"]["n"] >= 30
    ]
    top_ecn = sorted(n30_valid, key=lambda x: x["VALID_Net_ECN"]["exp_r"], reverse=True)[:15]
    lines.append("## 4. Top 15 Setups by `VALID Net_ECN ExpR` (N >= 30 in VALID & HOLDOUT)")
    lines.append(
        "| Rank | Symbol | Session | Exit | Signal | VALID N | VALID Gross | "
        "VALID Net_ECN | q_ECN | VALID Net_Std | HOLDOUT Net_ECN | HOLDOUT Net_Std |"
    )
    lines.append("|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for idx, r in enumerate(top_ecn, 1):
        qv = f"{r['q_valid_ecn']:.4g}" if np.isfinite(r["q_valid_ecn"]) else "-"
        lines.append(
            f"| {idx} | {r['symbol']} | {r['session']} | {r['exit_mode']} | {r['signal']} | "
            f"{r['VALID_Net_ECN']['n']} | {r['VALID_Gross']['exp_r']:+.4f}R | "
            f"{r['VALID_Net_ECN']['exp_r']:+.4f}R | {qv} | {r['VALID_Net_Std']['exp_r']:+.4f}R | "
            f"{r['HOLDOUT_Net_ECN']['exp_r']:+.4f}R | {r['HOLDOUT_Net_Std']['exp_r']:+.4f}R |"
        )
    lines.append("")

    # Section 5: Full Results per Symbol
    lines.append("## 5. Full Results by Symbol (IS / VALID / HOLDOUT)")
    for sym in SYMBOLS:
        lines.append(f"### {sym}")
        lines.append(
            "| Session | Exit | Signal | Split | N | "
            "Gross ExpR | Net_Std ExpR | Net_ECN ExpR | q_VALID_ECN |"
        )
        lines.append("|---|---|---|---|---:|---:|---:|---:|---:|")
        sym_rows = [r for r in results if r["symbol"] == sym]
        for r in sym_rows:
            for sp in ("IS", "VALID", "HOLDOUT"):
                g_e = r[f"{sp}_Gross"]["exp_r"]
                s_e = r[f"{sp}_Net_Std"]["exp_r"]
                e_e = r[f"{sp}_Net_ECN"]["exp_r"]
                g_s = f"{g_e:+.4f}R" if np.isfinite(g_e) else "-"
                s_s = f"{s_e:+.4f}R" if np.isfinite(s_e) else "-"
                e_s = f"{e_e:+.4f}R" if np.isfinite(e_e) else "-"
                q_s = (
                    f"{r['q_valid_ecn']:.4g}"
                    if (sp == "VALID" and np.isfinite(r["q_valid_ecn"]))
                    else "-"
                )
                n_sp = r[f"{sp}_Gross"]["n"]
                lines.append(
                    f"| {r['session']} | {r['exit_mode']} | {r['signal']} | "
                    f"{sp} | {n_sp} | {g_s} | {s_s} | {e_s} | {q_s} |"
                )
        lines.append("")

    # Section 6: Diagnosis & Next Methodology
    gross_all_pos = [
        r
        for r in n30_valid
        if r["IS_Gross"]["n"] >= 30
        and all(r[f"{sp}_Gross"]["exp_r"] > 0.0 for sp in ("IS", "VALID", "HOLDOUT"))
    ]
    best_std = max(n30_valid, key=lambda x: x["HOLDOUT_Net_Std"]["exp_r"])
    best_ecn = max(n30_valid, key=lambda x: x["HOLDOUT_Net_ECN"]["exp_r"])

    lines.append("## 6. Diagnosis & Next Methodology")
    lines.append("### Diagnosis")
    lines.append(
        f"- **Gross-Positive vs Net-Positive**: Out of {len(results)} configurations, "
        f"**{len(gross_all_pos)}** achieved positive Gross ExpR across all 3 splits "
        f"(`IS`, `VALID`, `HOLDOUT`), **{len(surv_ecn)}** survived `Net_ECN` (`0.35x` spread), "
        f"and **{len(surv_std)}** survived `Net_Std` (`1.15x` spread)."
    )
    lines.append(
        f"- **Best HOLDOUT Net_Std**: `{best_std['symbol']} | {best_std['session']} | "
        f"{best_std['exit_mode']} | {best_std['signal']}` -> "
        f"`HOLDOUT Net_Std = {best_std['HOLDOUT_Net_Std']['exp_r']:+.4f}R` "
        f"(N={best_std['HOLDOUT_Net_Std']['n']}, "
        f"`VALID Net_Std = {best_std['VALID_Net_Std']['exp_r']:+.4f}R`)."
    )
    lines.append(
        f"- **Best HOLDOUT Net_ECN**: `{best_ecn['symbol']} | {best_ecn['session']} | "
        f"{best_ecn['exit_mode']} | {best_ecn['signal']}` -> "
        f"`HOLDOUT Net_ECN = {best_ecn['HOLDOUT_Net_ECN']['exp_r']:+.4f}R` "
        f"(N={best_ecn['HOLDOUT_Net_ECN']['n']}, "
        f"`VALID Net_ECN = {best_ecn['VALID_Net_ECN']['exp_r']:+.4f}R`, "
        f"`q_VALID = {best_ecn['q_valid_ecn']:.4g}`)."
    )
    lines.append(
        "- **Structural Friction**: Standard retail spread+slippage (`1.15x`) remains a severe "
        "hurdle on M5 (`ATR14` is small relative to spread on `USA100`/`GER40`/`USOIL.S`/"
        "`GBPJPY`/`XAUUSD`), whereas ECN pricing (`0.35x`) materially reduces the cost drag."
    )
    lines.append("")
    lines.append("### Next Methodology")
    lines.append(
        "1. **Limit-Order / Maker Entry**: Replace market-order entry (`1.15x` spread) with "
        "passive limit-order entry at pullback/breakout levels to eliminate half-spread crossing "
        "and test fill-rate sensitivity."
    )
    lines.append(
        "2. **Higher Timeframe / Larger ATR Denominator**: Move from `M5` (`MaxHold=60m`) to "
        "`M15`/`M30` (`MaxHold=2h..4h`) so `1.5 * ATR` is 2–3x larger relative to fixed spread."
    )
    lines.append(
        "3. **Vol-Regime & Event Gating**: Combine `BE_Trail` with volatility-expansion filters "
        "(e.g. only trade when `ATR14 > rolling_20d_med_ATR14`) so spread-to-ATR ratio is "
        "minimized."
    )
    lines.append("")

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    print("Loading and resampling M1 -> M5 for 5 pairs...")
    data_map: dict[str, M5SymbolData] = {}
    for sym in SYMBOLS:
        data_map[sym] = load_m5_symbol(sym)
        print(f"  {sym}: {len(data_map[sym].close):,} M5 bars, point={data_map[sym].point}")

    results: list[dict] = []
    for sym in SYMBOLS:
        d = data_map[sym]
        signals = generate_signals(d)
        for sess_name, hs, he in SESSION_WINDOWS[sym]:
            for exit_mode in ("Fixed", "BE_Trail"):
                for sig_name, (sig_idx, sig_dirs) in signals.items():
                    edt, gpnl, sl_d, spr_px = simulate_m5_trades(
                        sig_idx, sig_dirs, d, hs, he, exit_mode
                    )
                    res = evaluate_config(
                        sym, sess_name, exit_mode, sig_name, edt, gpnl, sl_d, spr_px
                    )
                    results.append(res)

    # Apply BH-FDR on VALID p-values across all 80 configs
    p_std = np.array(
        [r["VALID_Net_Std"]["p_val"] if r["VALID_Net_Std"]["n"] >= 30 else np.nan for r in results],
        dtype=np.float64,
    )
    p_ecn = np.array(
        [r["VALID_Net_ECN"]["p_val"] if r["VALID_Net_ECN"]["n"] >= 30 else np.nan for r in results],
        dtype=np.float64,
    )
    q_std = bh_fdr(p_std)
    q_ecn = bh_fdr(p_ecn)

    for i, r in enumerate(results):
        r["q_valid_std"] = float(q_std[i])
        r["q_valid_ecn"] = float(q_ecn[i])

    write_report(data_map, results)
    print(f"Wrote report to {REPORT_PATH}")

    surv_std = [r for r in results if r["surv_std"]]
    surv_ecn = [r for r in results if r["surv_ecn"]]
    print(f"Total configs: {len(results)}")
    print(f"Net_Std cross-split survivors (N>=30): {len(surv_std)}")
    print(f"Net_ECN cross-split survivors (N>=30): {len(surv_ecn)}")
    for r in surv_ecn:
        print(
            f"  [ECN SURV] {r['symbol']} | {r['session']} | {r['exit_mode']} | {r['signal']} | "
            f"IS={r['IS_Net_ECN']['exp_r']:+.4f}R (N={r['IS_Net_ECN']['n']}) | "
            f"VALID={r['VALID_Net_ECN']['exp_r']:+.4f}R "
            f"(N={r['VALID_Net_ECN']['n']}, q={r['q_valid_ecn']:.4g}) | "
            f"HO={r['HOLDOUT_Net_ECN']['exp_r']:+.4f}R (N={r['HOLDOUT_Net_ECN']['n']})"
        )


if __name__ == "__main__":
    main()
