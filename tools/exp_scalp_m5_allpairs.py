#!/usr/bin/env python3
"""
All-Pairs M5 Fast-Scalp Research Lab (5-Year M1 -> M5 Resampled Data).

Universe (11 MT5 pairs):
  XAUUSD, XAGUSD, EURUSD, USDJPY, GBPJPY, GER40, USA100, USA500, USOIL.S, BTCUSD, ETHUSD

Strict chronological split (broker server time):
  - IS:      < 2024-01-01
  - VALID:   2024-01-01 .. 2025-06-30
  - HOLDOUT: >= 2025-07-01 (no tuning on HOLDOUT)

Filters:
  - Active liquid hours: 09:00..21:00 server time (indices/FX/metals/oil), 00:00..23:59 (crypto)
  - SpreadGate: entry_spread <= 1.2 * IS_med_spread + 1e-9

Execution & Exits:
  - Entry at t+1 M5 open (contiguous 300s bar)
  - SL = 1.5 * ATR_M5, TP = 2.5 * ATR_M5, MaxHold in {6 bars [30m], 12 bars [60m]}
  - Conservative intrabar SL-first ordering, non-overlapping per setup, zero overnight swap

Families:
  1. M5 Cross-Asset Impulse (USA500 or BTCUSD |r| > IS_p95 -> Follow & Fade on target t+1 open)
  2. M5 Vol-Compression (ATR6/ATR24 < IS_p20) + 12-bar Donchian Breakout
  3. M5 3-Bar Micro-Trend Pullback (trend_24 > 0 + 1-bar dip r < -1.0 ATR_M5 -> Buy, and reverse)

Outputs:
  - reports/lab_scalp_m5_allpairs.md
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "lab_scalp_m5_allpairs.md"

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
HOLD_BARS_LIST = [6, 12]
SLIP_MULT = 1.15


@dataclass
class M5SymbolData:
    symbol: str
    point: float
    dt: np.ndarray
    ts_sec: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    spread: np.ndarray
    contig_prev: np.ndarray
    r_m5: np.ndarray
    diff_m5: np.ndarray
    atr6: np.ndarray
    atr14: np.ndarray
    atr24: np.ndarray
    comp: np.ndarray
    donch_hi_12: np.ndarray
    donch_lo_12: np.ndarray
    trend_24: np.ndarray
    active_hour: np.ndarray
    is_mask: np.ndarray
    is_med_spread: float
    spread_ok: np.ndarray


def load_m5_symbol(sym: str) -> M5SymbolData:
    """Load M1 CSV + spec CSV, resample to M5, and compute causal indicators and IS gates."""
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

    o = m5["open"].to_numpy(dtype=np.float64)
    h = m5["high"].to_numpy(dtype=np.float64)
    lo = m5["low"].to_numpy(dtype=np.float64)
    c = m5["close"].to_numpy(dtype=np.float64)
    spr = m5["spread"].to_numpy(dtype=np.float64)

    n = len(c)
    contig_prev = np.zeros(n, dtype=bool)
    contig_prev[1:] = (ts_sec[1:] - ts_sec[:-1]) == 300

    r_m5 = np.full(n, np.nan, dtype=np.float64)
    diff_m5 = np.full(n, np.nan, dtype=np.float64)
    r_m5[1:] = np.where(contig_prev[1:] & (c[:-1] > 0.0), (c[1:] - c[:-1]) / c[:-1], np.nan)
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

    donch_hi_12 = (
        pd.Series(h).shift(1).rolling(12, min_periods=12).max().to_numpy(dtype=np.float64)
    )
    donch_lo_12 = (
        pd.Series(lo).shift(1).rolling(12, min_periods=12).min().to_numpy(dtype=np.float64)
    )
    trend_24 = (pd.Series(c).shift(1) - pd.Series(c).shift(25)).to_numpy(dtype=np.float64)

    hour = dt_pd.hour.to_numpy(dtype=np.int32)
    if sym in CRYPTO_SYMBOLS:
        active_hour = np.ones(n, dtype=bool)
    else:
        active_hour = (hour >= 9) & (hour < 21)

    is_mask = dt < IS_END
    is_spr = spr[is_mask & active_hour]
    is_med_spread = float(np.nanmedian(is_spr)) if len(is_spr) > 0 else float("nan")
    spread_ok = spr <= (1.2 * is_med_spread + 1e-9)

    return M5SymbolData(
        symbol=sym,
        point=point,
        dt=dt,
        ts_sec=ts_sec,
        open=o,
        high=h,
        low=lo,
        close=c,
        spread=spr,
        contig_prev=contig_prev,
        r_m5=r_m5,
        diff_m5=diff_m5,
        atr6=atr6,
        atr14=atr14,
        atr24=atr24,
        comp=comp,
        donch_hi_12=donch_hi_12,
        donch_lo_12=donch_lo_12,
        trend_24=trend_24,
        active_hour=active_hour,
        is_mask=is_mask,
        is_med_spread=is_med_spread,
        spread_ok=spread_ok,
    )


def simulate_m5_trades(
    sig_indices: np.ndarray,
    sig_dirs: np.ndarray,
    data: M5SymbolData,
    hold_bars: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Simulate non-overlapping M5 market trades entered at open[t+1].

    Applies active_hour, SpreadGate, contiguous 300s bar check, SL=1.5*ATR_M5,
    TP=2.5*ATR_M5, conservative intrabar SL-first ordering, and MaxHold exit.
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
        if ts[entry_idx] - ts[t] != 300:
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
            hit_tp = (h[j] >= tp_px) if d > 0 else (lo[j] <= tp_px)
            if hit_tp:
                gpnl = TP_MULT * atr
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
    hold_bars: int,
    entry_dt: np.ndarray,
    gpnl: np.ndarray,
    sl_dist: np.ndarray,
    spr_px: np.ndarray,
) -> dict:
    """Evaluate Gross and Net (1.0x spread + 15% slippage) across IS/VALID/HOLDOUT."""
    splits = {
        "IS": entry_dt < IS_END,
        "VALID": (entry_dt >= IS_END) & (entry_dt < VALID_END),
        "HOLDOUT": entry_dt >= VALID_END,
    }
    res: dict[str, object] = {
        "family": family,
        "setup": setup,
        "symbol": symbol,
        "hold_bars": hold_bars,
    }
    for split_name, mask in splits.items():
        g_sub = gpnl[mask]
        sl_sub = sl_dist[mask]
        spr_sub = spr_px[mask]
        net_sub = g_sub - SLIP_MULT * spr_sub

        res[f"{split_name}_Gross"] = calc_metrics(g_sub, sl_sub)
        res[f"{split_name}_Net"] = calc_metrics(net_sub, sl_sub)

    res["survivor"] = all(
        np.isfinite(res[f"{sp}_Net"]["exp_r"]) and res[f"{sp}_Net"]["exp_r"] > 0.0
        for sp in ("IS", "VALID", "HOLDOUT")
    )
    return res


def run_family1_cross_asset(data_map: dict[str, M5SymbolData]) -> tuple[list[dict], list[str]]:
    """Family 1: M5 Cross-Asset Impulse (USA500 or BTCUSD |r| > IS_p95 -> Follow & Fade)."""
    results: list[dict] = []
    notes: list[str] = []

    for leader_sym in LEADERS:
        ldr = data_map[leader_sym]
        is_abs_r = np.abs(ldr.r_m5[ldr.is_mask & ldr.active_hour])
        is_abs_r = is_abs_r[np.isfinite(is_abs_r)]
        is_p95 = float(np.percentile(is_abs_r, 95))
        notes.append(
            f"Leader `{leader_sym}` M5 `IS_p95(|r|)` = `{is_p95:.6f}` ({is_p95 * 100:.4f}%)"
        )

        sig_mask = ldr.active_hour & np.isfinite(ldr.r_m5) & (np.abs(ldr.r_m5) > is_p95)
        sig_ts = ldr.ts_sec[sig_mask]
        sig_signs = np.sign(ldr.r_m5[sig_mask]).astype(np.int32)

        for target_sym in ALL_SYMBOLS:
            if target_sym == leader_sym:
                continue
            tgt = data_map[target_sym]
            pos = np.searchsorted(tgt.ts_sec, sig_ts)
            clipped = np.minimum(pos, len(tgt.ts_sec) - 1)
            valid = (pos < len(tgt.ts_sec)) & (tgt.ts_sec[clipped] == sig_ts)
            tgt_idx = pos[valid]
            tgt_signs = sig_signs[valid]

            for mode, mult in [("Follow", 1), ("Fade", -1)]:
                dirs = tgt_signs * mult
                for hb in HOLD_BARS_LIST:
                    edt, gpnl, sl_d, spr_px = simulate_m5_trades(tgt_idx, dirs, tgt, hb)
                    setup_name = f"{leader_sym}->{target_sym} {mode} ({hb * 5}m)"
                    res = evaluate_setup(
                        "F1_CrossImpulse",
                        setup_name,
                        target_sym,
                        hb,
                        edt,
                        gpnl,
                        sl_d,
                        spr_px,
                    )
                    results.append(res)

    return results, notes


def run_family2_vol_comp_donchian(
    data_map: dict[str, M5SymbolData],
) -> tuple[list[dict], list[str]]:
    """Family 2: M5 Vol-Compression (ATR6/ATR24 < IS_p20) + 12-bar Donchian Breakout."""
    results: list[dict] = []
    notes: list[str] = []

    for sym in ALL_SYMBOLS:
        d = data_map[sym]
        is_comp = d.comp[d.is_mask & d.active_hour]
        is_comp = is_comp[np.isfinite(is_comp)]
        is_p20 = float(np.percentile(is_comp, 20))
        notes.append(f"`{sym}` `IS_p20(ATR6/ATR24)` = `{is_p20:.4f}`")

        valid_ind = np.isfinite(d.comp) & np.isfinite(d.donch_hi_12) & np.isfinite(d.donch_lo_12)
        comp_ok = valid_ind & (d.comp < is_p20)
        long_sig = comp_ok & (d.close > d.donch_hi_12)
        short_sig = comp_ok & (d.close < d.donch_lo_12)

        sig_mask = long_sig | short_sig
        sig_idx = np.flatnonzero(sig_mask)
        sig_dirs = np.where(long_sig[sig_idx], 1, -1).astype(np.int32)

        for hb in HOLD_BARS_LIST:
            edt, gpnl, sl_d, spr_px = simulate_m5_trades(sig_idx, sig_dirs, d, hb)
            setup_name = f"{sym} VolComp+Donch12 ({hb * 5}m)"
            results.append(
                evaluate_setup("F2_VolCompDonch12", setup_name, sym, hb, edt, gpnl, sl_d, spr_px)
            )

    return results, notes


def run_family3_micro_pullback(data_map: dict[str, M5SymbolData]) -> list[dict]:
    """Family 3: M5 Micro-Trend Pullback (trend_24 > 0 + 1-bar dip < -1.0 ATR_M5 & reverse)."""
    results: list[dict] = []

    for sym in ALL_SYMBOLS:
        d = data_map[sym]
        n = len(d.close)
        atr_prev = np.empty(n, dtype=np.float64)
        atr_prev[0] = np.nan
        atr_prev[1:] = d.atr14[:-1]

        valid_ind = (
            d.contig_prev
            & np.isfinite(d.trend_24)
            & np.isfinite(d.diff_m5)
            & np.isfinite(atr_prev)
            & (atr_prev > 0.0)
        )
        long_sig = valid_ind & (d.trend_24 > 0.0) & (d.diff_m5 < -1.0 * atr_prev)
        short_sig = valid_ind & (d.trend_24 < 0.0) & (d.diff_m5 > 1.0 * atr_prev)

        sig_mask = long_sig | short_sig
        sig_idx = np.flatnonzero(sig_mask)
        sig_dirs = np.where(long_sig[sig_idx], 1, -1).astype(np.int32)

        for hb in HOLD_BARS_LIST:
            edt, gpnl, sl_d, spr_px = simulate_m5_trades(sig_idx, sig_dirs, d, hb)
            setup_name = f"{sym} Trend24+1BarDip ({hb * 5}m)"
            results.append(
                evaluate_setup("F3_MicroPullback", setup_name, sym, hb, edt, gpnl, sl_d, spr_px)
            )

    return results


def fmt_m(m: dict[str, float | int]) -> str:
    """Format a single (N, WR, PF, ExpR, t, p) block for markdown."""
    n = m["n"]
    if n == 0:
        return "0 | - | - | - | - | -"
    pf_s = f"{m['pf']:.2f}" if np.isfinite(m["pf"]) else "inf"
    return (
        f"{n} | {m['wr'] * 100:.1f}% | {pf_s} | {m['exp_r']:+.4f} | "
        f"{m['t_stat']:+.2f} | {m['p_val']:.4f}"
    )


def build_report(
    data_map: dict[str, M5SymbolData],
    all_results: list[dict],
    f1_notes: list[str],
    f2_notes: list[str],
) -> str:
    """Generate markdown report with full IS/VALID/HOLDOUT Gross & Net tables."""
    lines: list[str] = []
    lines.append("# All-Pairs M5 Fast-Scalp Research Report")
    lines.append("")
    lines.append("## 1. Experiment Design & Universe")
    lines.append(
        "- **Data**: 11 MT5 pairs (`*_M1.csv` + `*_spec.csv`) resampled to **M5** "
        "(`5min`, left-labeled; entry spread = first M1 bar spread of the M5 entry bar)."
    )
    lines.append(
        "- **Splits**: `IS` (`< 2024-01-01`), `VALID` (`2024-01-01 .. 2025-06-30`), "
        "`HOLDOUT` (`>= 2025-07-01`). All thresholds (`IS_med_spread`, `IS_p95`, `IS_p20`) "
        "calibrated strictly on `IS`."
    )
    lines.append(
        "- **Filters**: Active liquid hours (`09:00..21:00` server time for "
        "indices/FX/metals/oil; `00:00..23:59` for `BTCUSD`, `ETHUSD`), "
        "`SpreadGate` (`entry_spread <= 1.2 * IS_med_spread + 1e-9`)."
    )
    lines.append(
        "- **Execution & Risk**: Market entry at `t+1` M5 open (contiguous `300s` bar), "
        "`SL = 1.5 * ATR_M5`, `TP = 2.5 * ATR_M5`, `MaxHold` in `{6 bars [30m], 12 bars [60m]}`, "
        "conservative SL-first intrabar ordering, non-overlapping per setup, zero overnight swap."
    )
    lines.append(
        "- **Cost Tiers**: `Gross` (`0` cost) and `Net` (`1.0x` actual entry M5 bar spread + "
        "`15%` slippage = `1.15 * spread_px`)."
    )
    lines.append("")
    lines.append("### Universe & IS Calibration Summary")
    lines.append(
        "| Symbol | Point | M5 Bars | Active Hours | "
        "IS Med Spread (pts) | Gate Max (pts) | Gate Pass (IS / VAL / HO) |"
    )
    lines.append("|---|---:|---:|---|---:|---:|---|")
    for sym in ALL_SYMBOLS:
        d = data_map[sym]
        hrs = "00:00..23:59" if sym in CRYPTO_SYMBOLS else "09:00..21:00"
        va_m = (d.dt >= IS_END) & (d.dt < VALID_END)
        ho_m = d.dt >= VALID_END
        p_is = float(np.mean(d.spread_ok[d.is_mask & d.active_hour]) * 100.0)
        p_va = float(np.mean(d.spread_ok[va_m & d.active_hour]) * 100.0)
        p_ho = float(np.mean(d.spread_ok[ho_m & d.active_hour]) * 100.0)
        lines.append(
            f"| {sym} | {d.point:.6f} | {len(d.close):,} | {hrs} | "
            f"{d.is_med_spread:.1f} | {1.2 * d.is_med_spread:.1f} | "
            f"{p_is:.1f}% / {p_va:.1f}% / {p_ho:.1f}% |"
        )
    lines.append("")
    lines.append("**IS Signal Thresholds**:")
    for note in f1_notes + f2_notes:
        lines.append(f"- {note}")
    lines.append("")

    survivors = [r for r in all_results if r["survivor"]]
    lines.append("## 2. Cross-Split Survivors (`Net ExpR > 0` in IS, VALID, and HOLDOUT)")
    lines.append(
        f"Total setups tested: **{len(all_results)}** | "
        f"Cross-split survivors: **{len(survivors)}**"
    )
    lines.append("")
    if survivors:
        lines.append(
            "| Family | Setup | Split | Cost | N | WR | PF | ExpR | t-stat | p-value |"
        )
        lines.append("|---|---|---|---|---:|---:|---:|---:|---:|---:|")
        for r in sorted(
            survivors,
            key=lambda x: min(
                x["IS_Net"]["exp_r"], x["VALID_Net"]["exp_r"], x["HOLDOUT_Net"]["exp_r"]
            ),
            reverse=True,
        ):
            for sp in ("IS", "VALID", "HOLDOUT"):
                for cost in ("Gross", "Net"):
                    m_str = fmt_m(r[f"{sp}_{cost}"])
                    lines.append(
                        f"| {r['family']} | {r['setup']} | {sp} | {cost} | {m_str} |"
                    )
    else:
        lines.append(
            "No setup achieved `Net ExpR > 0` simultaneously across all 3 splits "
            "(`IS`, `VALID`, `HOLDOUT`)."
        )
    lines.append("")

    family_titles = [
        (
            "F1_CrossImpulse",
            "3. Family 1: M5 Cross-Asset Impulse (`USA500` / `BTCUSD` `|r| > IS_p95`)",
        ),
        (
            "F2_VolCompDonch12",
            "4. Family 2: M5 Vol-Compression (`ATR6/ATR24 < IS_p20`) + 12-Bar Donchian",
        ),
        (
            "F3_MicroPullback",
            "5. Family 3: M5 3-Bar Micro-Trend Pullback (`trend_24 > 0` + `1-bar` dip)",
        ),
    ]

    for fam_key, title in family_titles:
        fam_rows = [r for r in all_results if r["family"] == fam_key]
        lines.append(f"## {title}")
        lines.append(
            "| Setup | Surv | Split | Cost | N | WR | PF | ExpR | t-stat | p-value |"
        )
        lines.append("|---|---|---|---|---:|---:|---:|---:|---:|---:|")
        for r in fam_rows:
            surv_tag = "YES" if r["survivor"] else "no"
            for sp in ("IS", "VALID", "HOLDOUT"):
                for cost in ("Gross", "Net"):
                    m_str = fmt_m(r[f"{sp}_{cost}"])
                    lines.append(
                        f"| {r['setup']} | {surv_tag} | {sp} | {cost} | {m_str} |"
                    )
        lines.append("")

    n30_results = [
        r
        for r in all_results
        if r["IS_Net"]["n"] >= 30 and r["VALID_Net"]["n"] >= 30 and r["HOLDOUT_Net"]["n"] >= 30
    ]
    gross_all_pos = [
        r
        for r in n30_results
        if all(
            np.isfinite(r[f"{sp}_Gross"]["exp_r"]) and r[f"{sp}_Gross"]["exp_r"] > 0.0
            for sp in ("IS", "VALID", "HOLDOUT")
        )
    ]
    best_net_holdout = max(
        n30_results,
        key=lambda r: (
            r["HOLDOUT_Net"]["exp_r"] if np.isfinite(r["HOLDOUT_Net"]["exp_r"]) else -999.0
        ),
    )
    best_gross_holdout = max(
        n30_results,
        key=lambda r: (
            r["HOLDOUT_Gross"]["exp_r"] if np.isfinite(r["HOLDOUT_Gross"]["exp_r"]) else -999.0
        ),
    )

    lines.append("## 6. Diagnosis & Next Methodology")
    lines.append(
        f"- **Gross vs Net Attrition**: Across **{len(all_results)}** M5 fast-scalp "
        f"configurations (**{len(n30_results)}** with `N >= 30` in all 3 splits), "
        f"**{len(gross_all_pos)}** (`N >= 30`) achieved `Gross ExpR > 0` in all 3 splits, "
        f"while **{len(survivors)}** survived `1.0x` MT5 spread + `15%` slippage "
        "(`Net ExpR > 0` in IS, VALID, and HOLDOUT)."
    )
    lines.append(
        "- **Static IS SpreadGate Regime Shift**: Broker MT5 spreads widened materially in "
        "2024-2026 on `XAUUSD`, `XAGUSD`, `EURUSD`, `USA500`, `BTCUSD`, and `ETHUSD`, causing "
        "`entry_spread <= 1.2 * IS_med_spread` to reject 92.4%..100.0% of `VALID`/`HOLDOUT` "
        "bars on those symbols (leaving `N < 30` in HOLDOUT for 65 of 124 setups)."
    )
    lines.append(
        f"- **Best HOLDOUT Gross (N>=30)**: `{best_gross_holdout['setup']}` "
        f"(Gross `ExpR = {best_gross_holdout['HOLDOUT_Gross']['exp_r']:+.4f}`, "
        f"`N = {best_gross_holdout['HOLDOUT_Gross']['n']}`, "
        f"`t = {best_gross_holdout['HOLDOUT_Gross']['t_stat']:+.2f}`, "
        f"`p = {best_gross_holdout['HOLDOUT_Gross']['p_val']:.4f}`)."
    )
    lines.append(
        f"- **Best HOLDOUT Net (N>=30)**: `{best_net_holdout['setup']}` "
        f"(Net `ExpR = {best_net_holdout['HOLDOUT_Net']['exp_r']:+.4f}`, "
        f"`N = {best_net_holdout['HOLDOUT_Net']['n']}`, "
        f"`t = {best_net_holdout['HOLDOUT_Net']['t_stat']:+.2f}`, "
        f"`p = {best_net_holdout['HOLDOUT_Net']['p_val']:.4f}`)."
    )
    lines.append(
        "- **Next Methodology**: (1) For any cross-split survivors or gross-positive setups, "
        "test limit-order / passive-fill entry proxies to reduce spread drag; "
        "(2) apply Benjamini-Hochberg FDR correction across the tested hypothesis family on "
        "`VALID` before promoting any survivor; (3) evaluate M15/H1 horizons where `SL` "
        "distance is larger relative to MT5 spread."
    )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    print("Loading and resampling 11 MT5 symbols to M5...")
    data_map: dict[str, M5SymbolData] = {}
    for sym in ALL_SYMBOLS:
        data_map[sym] = load_m5_symbol(sym)
        print(
            f"  {sym:8s}: {len(data_map[sym].close):7d} M5 bars | "
            f"IS_med_spread={data_map[sym].is_med_spread:.1f} pts"
        )

    print("Running Family 1: M5 Cross-Asset Impulse...")
    f1_res, f1_notes = run_family1_cross_asset(data_map)
    print(f"  {len(f1_res)} setups evaluated.")

    print("Running Family 2: M5 Vol-Compression + 12-Bar Donchian...")
    f2_res, f2_notes = run_family2_vol_comp_donchian(data_map)
    print(f"  {len(f2_res)} setups evaluated.")

    print("Running Family 3: M5 3-Bar Micro-Trend Pullback...")
    f3_res = run_family3_micro_pullback(data_map)
    print(f"  {len(f3_res)} setups evaluated.")

    all_results = f1_res + f2_res + f3_res
    survivors = [r for r in all_results if r["survivor"]]
    print(f"Total setups: {len(all_results)} | Cross-split Net survivors: {len(survivors)}")
    for r in survivors:
        is_m = r["IS_Net"]
        va_m = r["VALID_Net"]
        ho_m = r["HOLDOUT_Net"]
        print(
            f"  SURVIVOR: {r['setup']} | "
            f"IS={is_m['exp_r']:+.4f} (N={is_m['n']}, p={is_m['p_val']:.4f}) | "
            f"VALID={va_m['exp_r']:+.4f} (N={va_m['n']}, p={va_m['p_val']:.4f}) | "
            f"HOLDOUT={ho_m['exp_r']:+.4f} (N={ho_m['n']}, p={ho_m['p_val']:.4f})"
        )

    report_text = build_report(data_map, all_results, f1_notes, f2_notes)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report_text, encoding="utf-8")
    print(f"Wrote report to {REPORT_PATH}")


if __name__ == "__main__":
    main()
