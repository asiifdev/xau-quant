#!/usr/bin/env python3
"""
Extreme Intraday Shock & Exhaustion-Streak Scalping Lab (M1 & M5, 11 MT5 Pairs).

Universe (11 MT5 pairs):
  Non-crypto (active hours 09:00..21:00 server time):
    XAUUSD, XAGUSD, EURUSD, USDJPY, GBPJPY, GER40, USA100, USA500, USOIL.S
  Crypto (24/7):
    BTCUSD, ETHUSD

Strict chronological split (broker server time = UTC+2):
  - IS:      < 2024-01-01
  - VALID:   2024-01-01 .. 2025-06-30
  - HOLDOUT: >= 2025-07-01 (no tuning on HOLDOUT)

Execution & Cost Model:
  - SpreadGate: entry bar spread_px <= 1.2 * IS_med + 1e-9 (IS_med fit strictly on IS)
  - Gross: 0 cost
  - Net: 1.0x actual entry bar spread_px * 1.15 (15% slippage)
  - SL = 1.5 * ATR14[t], TP = 2.0 * ATR14[t], MaxHold = 6 bars (6m on M1, 30m on M5)
  - Conservative intrabar SL-before-TP ordering, non-overlapping trades per setup

Signal Families:
  1. Single-Bar Shock: |r_1bar[t]| > 3.0 * ATR14[t-1] and > 4.0 * ATR14[t-1] (Fade & Follow)
  2. Multi-Bar Exhaustion Streak: >= 4 consecutive same-direction contiguous bars with
     |cum_move| > 3.0 * ATR14[t - streak_len] (Fade & Follow)

Outputs report to reports/lab_scalp_extremes.md.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "lab_scalp_extremes.md"

IS_END = np.datetime64("2024-01-01T00:00:00")
VALID_END = np.datetime64("2025-07-01T00:00:00")

SLIP_MULT = 1.15
SPREAD_GATE_MULT = 1.20
SPREAD_GATE_EPS = 1e-9

SL_MULT = 1.5
TP_MULT = 2.0
MAX_HOLD_BARS = 6
ATR_PERIOD = 14

NON_CRYPTO_SYMBOLS = [
    "XAUUSD",
    "XAGUSD",
    "EURUSD",
    "USDJPY",
    "GBPJPY",
    "GER40",
    "USA100",
    "USA500",
    "USOIL.S",
]
CRYPTO_SYMBOLS = ["BTCUSD", "ETHUSD"]
ALL_SYMBOLS = NON_CRYPTO_SYMBOLS + CRYPTO_SYMBOLS


@dataclass
class TFData:
    symbol: str
    tf: str
    bar_sec: int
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
    atr: np.ndarray
    contig_prev: np.ndarray
    active_mask: np.ndarray


def _build_tf_data(
    symbol: str,
    tf: str,
    bar_sec: int,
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

    contig_prev = np.zeros(len(ts_sec), dtype=bool)
    contig_prev[1:] = (ts_sec[1:] - ts_sec[:-1]) == bar_sec

    pc = np.empty_like(c)
    pc[0] = c[0]
    pc[1:] = c[:-1]
    tr = np.maximum(h - lo, np.maximum(np.abs(h - pc), np.abs(lo - pc)))
    atr = (
        pd.Series(tr)
        .rolling(ATR_PERIOD, min_periods=ATR_PERIOD)
        .mean()
        .to_numpy(dtype=np.float64)
    )

    if is_crypto:
        active_mask = np.ones(len(ts_sec), dtype=bool)
    else:
        hour = dt_pd.hour.to_numpy(dtype=np.int32)
        active_mask = (hour >= 9) & (hour < 21)

    is_mask = dt < IS_END
    is_med_spread_px = float(np.median(spr_px[is_mask]))

    return TFData(
        symbol=symbol,
        tf=tf,
        bar_sec=bar_sec,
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
        atr=atr,
        contig_prev=contig_prev,
        active_mask=active_mask,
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

    m1_data = _build_tf_data(sym, "M1", 60, point, is_crypto, df)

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
    m5_data = _build_tf_data(sym, "M5", 300, point, is_crypto, m5_df)

    return m1_data, m5_data


def detect_single_bar_shocks(
    d: TFData,
    atr_thresh: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Return (sig_indices, shock_dirs) for |r_1bar[t]| > atr_thresh * ATR14[t-1]."""
    n = len(d.close)
    r_1bar = np.zeros(n, dtype=np.float64)
    r_1bar[1:] = d.close[1:] - d.close[:-1]

    pre_atr = np.full(n, np.nan, dtype=np.float64)
    pre_atr[1:] = d.atr[:-1]

    valid = (
        d.contig_prev
        & d.active_mask
        & np.isfinite(pre_atr)
        & (pre_atr > 0.0)
        & np.isfinite(d.atr)
        & (d.atr > 0.0)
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
    atr = d.atr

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
                cum_move = abs(c[t] - c[start_idx])
                if cum_move > atr_thresh * pre_atr:
                    sig_list.append(t)
                    dir_list.append(cur_dir)

    return np.array(sig_list, dtype=np.int64), np.array(dir_list, dtype=np.int32)


def simulate_trades(
    sig_indices: np.ndarray,
    trade_dirs: np.ndarray,
    d: TFData,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Simulate non-overlapping market trades at open[t+1] with SpreadGate.

    Returns (entry_dt, gross_pnl, sl_dist, entry_spread_px).
    """
    n = len(d.close)
    o = d.open
    h = d.high
    lo = d.low
    c = d.close
    ts = d.ts_sec
    spr_px = d.spread_px
    atr_arr = d.atr
    dt = d.dt
    bar_sec = d.bar_sec
    max_gap_sec = 5 * bar_sec
    max_spread = SPREAD_GATE_MULT * d.is_med_spread_px + SPREAD_GATE_EPS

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
        if entry_idx + MAX_HOLD_BARS >= n:
            continue
        if ts[entry_idx] - ts[t] != bar_sec:
            continue
        if spr_px[entry_idx] > max_spread:
            continue

        atr_val = atr_arr[t]
        if not (np.isfinite(atr_val) and atr_val > 0.0):
            continue

        direction = int(trade_dirs[k])
        entry_px = o[entry_idx]
        sl_dist = SL_MULT * atr_val
        tp_dist = TP_MULT * atr_val
        sl_px = entry_px - direction * sl_dist
        tp_px = entry_px + direction * tp_dist

        gpnl = 0.0
        exit_idx = entry_idx + MAX_HOLD_BARS - 1
        done = False

        for j in range(entry_idx, entry_idx + MAX_HOLD_BARS):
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


def calc_stats(pnl: np.ndarray, sl_dist: np.ndarray) -> dict[str, float]:
    """Compute N, WR, PF, ExpR, t-stat, p-value."""
    n = len(pnl)
    if n == 0:
        return {
            "n": 0,
            "wr": float("nan"),
            "pf": float("nan"),
            "exp_r": float("nan"),
            "t_stat": float("nan"),
            "p_val": float("nan"),
        }

    r_arr = pnl / sl_dist
    wr = float(np.mean(pnl > 0.0))
    gp = float(np.sum(pnl[pnl > 0.0]))
    gl = float(-np.sum(pnl[pnl < 0.0]))
    pf = gp / gl if gl > 1e-12 else (float("inf") if gp > 0.0 else 0.0)
    exp_r = float(np.mean(r_arr))

    if n >= 2 and float(np.std(r_arr, ddof=1)) > 1e-12:
        t_res = stats.ttest_1samp(r_arr, 0.0)
        t_stat = float(t_res.statistic)
        p_val = float(t_res.pvalue)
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
    symbol: str,
    tf: str,
    family: str,
    mode: str,
    entry_dt: np.ndarray,
    gpnl: np.ndarray,
    sl_dist: np.ndarray,
    spr_px: np.ndarray,
) -> list[dict]:
    """Evaluate Gross and Net across IS / VALID / HOLDOUT."""
    splits = {
        "IS": entry_dt < IS_END,
        "VALID": (entry_dt >= IS_END) & (entry_dt < VALID_END),
        "HOLDOUT": entry_dt >= VALID_END,
    }
    rows: list[dict] = []
    for split_name, mask in splits.items():
        g_sub = gpnl[mask]
        sl_sub = sl_dist[mask]
        spr_sub = spr_px[mask]
        net_sub = g_sub - SLIP_MULT * spr_sub

        for cost_tier, pnl_arr in [("Gross", g_sub), ("Net", net_sub)]:
            st = calc_stats(pnl_arr, sl_sub)
            rows.append(
                {
                    "symbol": symbol,
                    "tf": tf,
                    "family": family,
                    "mode": mode,
                    "split": split_name,
                    "cost": cost_tier,
                    **st,
                }
            )
    return rows


def _fmt_num(val: float, fmt: str) -> str:
    if not np.isfinite(val):
        return "-" if np.isnan(val) else "inf"
    return format(val, fmt)


def _fmt_p(val: float) -> str:
    if not np.isfinite(val):
        return "-"
    if val < 1e-4:
        return f"{val:.1e}"
    return f"{val:.4f}"


def build_report(df: pd.DataFrame, meta_rows: list[dict]) -> str:
    """Render markdown report to reports/lab_scalp_extremes.md."""
    lines: list[str] = [
        "# Lab: Extreme Intraday Shocks & Multi-Bar Exhaustion Streaks (M1 & M5)",
        "",
        "## Methodology & Execution Spec",
        "- **Universe (11 MT5 pairs)**: "
        "Non-crypto (`XAUUSD, XAGUSD, EURUSD, USDJPY, GBPJPY, GER40, USA100, USA500, USOIL.S`, "
        "active hours `09:00..21:00` server time) + Crypto (`BTCUSD, ETHUSD`, 24/7).",
        "- **Chronological Split**: `IS (< 2024-01-01)`, `VALID (2024-01-01..2025-06-30)`, "
        "`HOLDOUT (>= 2025-07-01)`.",
        "- **SpreadGate**: Entry bar `spread_px <= 1.2 * IS_med + 1e-9` "
        "(`IS_med` fit strictly on IS).",
        "- **Cost Tiers**: `Gross` (0 cost) vs `Net` (`1.0x` actual entry bar spread "
        "+ 15% slippage).",
        "- **Trade Params**: Market entry at `open[t+1]`, `SL = 1.5 * ATR14[t]`, "
        "`TP = 2.0 * ATR14[t]`, `MaxHold = 6 bars` (`6m` on M1, `30m` on M5), "
        "conservative intrabar SL-before-TP, non-overlapping per setup.",
        "- **Families**:",
        "  1. `Shock_3ATR`: `|r_1bar[t]| > 3.0 * ATR14[t-1]` (Fade & Follow).",
        "  2. `Shock_4ATR`: `|r_1bar[t]| > 4.0 * ATR14[t-1]` (Fade & Follow).",
        "  3. `Streak4_3ATR`: `>= 4` consecutive contiguous same-direction bars with "
        "`|cum_move| > 3.0 * ATR14[t - streak_len]` (Fade & Follow).",
        "",
        "## Dataset & SpreadGate Summary",
        "",
        "| Symbol | TF | Bars (IS / VALID / HOLDOUT) | Point | IS_med Spread (px) | "
        "SpreadGate Cap (1.2x) | Gate Pass % (IS / VALID / HOLDOUT) |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for m in meta_rows:
        lines.append(
            f"| {m['symbol']} | {m['tf']} | {m['n_is']:,} / {m['n_val']:,} / {m['n_hold']:,} "
            f"| {m['point']:g} | {m['is_med']:.5f} | {m['gate_cap']:.5f} "
            f"| {m['pass_is']:.1f}% / {m['pass_val']:.1f}% / {m['pass_hold']:.1f}% |"
        )

    # Identify cross-split net survivors
    net_df = df[df["cost"] == "Net"].copy()
    piv = net_df.pivot_table(
        index=["symbol", "tf", "family", "mode"],
        columns="split",
        values=["n", "wr", "pf", "exp_r", "t_stat", "p_val"],
    )

    survivors: list[dict] = []
    strict_survivors: list[dict] = []
    for idx in piv.index:
        n_is = int(piv.loc[idx, ("n", "IS")]) if ("n", "IS") in piv.columns else 0
        n_va = int(piv.loc[idx, ("n", "VALID")]) if ("n", "VALID") in piv.columns else 0
        n_ho = int(piv.loc[idx, ("n", "HOLDOUT")]) if ("n", "HOLDOUT") in piv.columns else 0
        er_is = float(piv.loc[idx, ("exp_r", "IS")])
        er_va = float(piv.loc[idx, ("exp_r", "VALID")])
        er_ho = float(piv.loc[idx, ("exp_r", "HOLDOUT")])
        if min(n_is, n_va, n_ho) >= 1 and er_is > 0.0 and er_va > 0.0 and er_ho > 0.0:
            row_info = {
                "symbol": idx[0],
                "tf": idx[1],
                "family": idx[2],
                "mode": idx[3],
                "n_is": n_is,
                "n_va": n_va,
                "n_ho": n_ho,
                "er_is": er_is,
                "er_va": er_va,
                "er_ho": er_ho,
                "pf_is": float(piv.loc[idx, ("pf", "IS")]),
                "pf_va": float(piv.loc[idx, ("pf", "VALID")]),
                "pf_ho": float(piv.loc[idx, ("pf", "HOLDOUT")]),
                "p_is": float(piv.loc[idx, ("p_val", "IS")]),
                "p_va": float(piv.loc[idx, ("p_val", "VALID")]),
                "p_ho": float(piv.loc[idx, ("p_val", "HOLDOUT")]),
            }
            survivors.append(row_info)
            if (
                min(n_is, n_va, n_ho) >= 10
                and max(row_info["p_is"], row_info["p_va"], row_info["p_ho"]) < 0.05
            ):
                strict_survivors.append(row_info)

    lines.extend(
        [
            "",
            "## Cross-Split Net Survivors (`Net ExpR > 0` in IS, VALID, and HOLDOUT)",
            "",
            f"- Total setups evaluated: **{len(piv)}** "
            "(`11 pairs x 2 TFs x 3 families x 2 modes`).",
            f"- Setups with `Net ExpR > 0` across all 3 splits (`N >= 1` per split): "
            f"**{len(survivors)}**.",
            f"- Strict survivors (`N >= 10` per split AND `p < 0.05` in all 3 splits): "
            f"**{len(strict_survivors)}**.",
            "",
        ]
    )

    if survivors:
        lines.extend(
            [
                "| Symbol | TF | Family | Mode | N (IS/VAL/HLD) | Net PF (IS/VAL/HLD) | "
                "Net ExpR (IS/VAL/HLD) | Net p-val (IS/VAL/HLD) |",
                "|---|---|---|---|---:|---|---|---|",
            ]
        )
        for s in survivors:
            lines.append(
                f"| {s['symbol']} | {s['tf']} | {s['family']} | {s['mode']} "
                f"| {s['n_is']}/{s['n_va']}/{s['n_ho']} "
                f"| {_fmt_num(s['pf_is'], '.2f')}/{_fmt_num(s['pf_va'], '.2f')}/"
                f"{_fmt_num(s['pf_ho'], '.2f')} "
                f"| {_fmt_num(s['er_is'], '+.4f')}/{_fmt_num(s['er_va'], '+.4f')}/"
                f"{_fmt_num(s['er_ho'], '+.4f')} "
                f"| {_fmt_p(s['p_is'])}/{_fmt_p(s['p_va'])}/{_fmt_p(s['p_ho'])} |"
            )
    else:
        lines.append("_No setup achieved positive Net ExpR across all three splits._")

    # Gross vs Net summary across all setups
    lines.extend(["", "## Full Results by Timeframe & Family", ""])

    for tf in ("M1", "M5"):
        for fam in ("Shock_3ATR", "Shock_4ATR", "Streak4_3ATR"):
            sub = df[(df["tf"] == tf) & (df["family"] == fam)]
            lines.extend(
                [
                    f"### {tf} — {fam}",
                    "",
                    "| Symbol | Mode | Cost | Split | N | WR | PF | ExpR | t-stat | p-val |",
                    "|---|---|---|---|---:|---:|---:|---:|---:|---:|",
                ]
            )
            for _, r in sub.iterrows():
                lines.append(
                    f"| {r['symbol']} | {r['mode']} | {r['cost']} | {r['split']} "
                    f"| {int(r['n'])} | {_fmt_num(r['wr'] * 100.0, '.1f')}% "
                    f"| {_fmt_num(r['pf'], '.2f')} | {_fmt_num(r['exp_r'], '+.4f')} "
                    f"| {_fmt_num(r['t_stat'], '+.2f')} | {_fmt_p(r['p_val'])} |"
                )
            lines.append("")

    # Compute aggregate diagnostic stats for Diagnosis & Next Methodology
    gross_pos = (
        df[df["cost"] == "Gross"]
        .pivot_table(
            index=["symbol", "tf", "family", "mode"],
            columns="split",
            values="exp_r",
        )
    )
    n_gross_all_pos = int(
        (
            (gross_pos["IS"] > 0)
            & (gross_pos["VALID"] > 0)
            & (gross_pos["HOLDOUT"] > 0)
        ).sum()
    )
    med_gross_expr = float(df[df["cost"] == "Gross"]["exp_r"].median())
    med_net_expr = float(df[df["cost"] == "Net"]["exp_r"].median())

    lines.extend(
        [
            "## Diagnosis & Next Methodology",
            f"- **Gross vs Net Attrition**: Across all {len(piv)} setups and 3 splits, "
            f"median Gross `ExpR` is `{med_gross_expr:+.4f}` and median Net `ExpR` is "
            f"`{med_net_expr:+.4f}`. "
            f"{n_gross_all_pos} setups have `Gross ExpR > 0` across all 3 splits, while "
            f"{len(survivors)} setups survive `1.0x` MT5 spread + 15% slippage across all 3 splits "
            f"({len(strict_survivors)} with `N >= 10` and `p < 0.05` in every split).",
            "- **Interpretation**: Extreme `3.0-4.0 ATR` M1/M5 shocks and `4+`-bar exhaustion "
            "streaks test whether volatility-scaled tails generate enough gross excursion to "
            "overcome standard MT5 spread + slippage on market orders. Where gross edge exists "
            "but net turns negative, execution friction (`1.15 * spread` relative to `1.5 * ATR`) "
            "is the binding constraint.",
            "- **Next Methodology**: For any gross-positive / net-marginal setups (or cross-split "
            "net survivors), test (1) passive limit-order entry at pullback/touch to convert half "
            "the spread, (2) ECN/raw-spread tier (`0.35x` spread) feasibility, and (3) portfolio "
            "aggregation across uncorrelated pairs/sessions rather than single-pair M1 "
            "market orders.",
            "",
        ]
    )

    return "\n".join(lines)


def main() -> None:
    all_rows: list[dict] = []
    meta_rows: list[dict] = []

    for sym in ALL_SYMBOLS:
        m1_d, m5_d = load_symbol_m1_m5(sym)
        for d in (m1_d, m5_d):
            is_m = d.dt < IS_END
            va_m = (d.dt >= IS_END) & (d.dt < VALID_END)
            ho_m = d.dt >= VALID_END
            cap = SPREAD_GATE_MULT * d.is_med_spread_px + SPREAD_GATE_EPS
            gate_ok = d.spread_px <= cap
            meta_rows.append(
                {
                    "symbol": sym,
                    "tf": d.tf,
                    "n_is": int(np.sum(is_m)),
                    "n_val": int(np.sum(va_m)),
                    "n_hold": int(np.sum(ho_m)),
                    "point": d.point,
                    "is_med": d.is_med_spread_px,
                    "gate_cap": cap,
                    "pass_is": float(np.mean(gate_ok[is_m]) * 100.0) if np.any(is_m) else 0.0,
                    "pass_val": float(np.mean(gate_ok[va_m]) * 100.0) if np.any(va_m) else 0.0,
                    "pass_hold": float(np.mean(gate_ok[ho_m]) * 100.0) if np.any(ho_m) else 0.0,
                }
            )

            # 1. Single-Bar Shocks (> 3.0 ATR and > 4.0 ATR)
            for thresh, fam_name in [(3.0, "Shock_3ATR"), (4.0, "Shock_4ATR")]:
                sig_idx, shock_dirs = detect_single_bar_shocks(d, thresh)
                for mode_name, dir_mult in [("Fade", -1), ("Follow", 1)]:
                    dt_e, gpnl, sl_d, spr_p = simulate_trades(
                        sig_idx, shock_dirs * dir_mult, d
                    )
                    all_rows.extend(
                        evaluate_setup(sym, d.tf, fam_name, mode_name, dt_e, gpnl, sl_d, spr_p)
                    )

            # 2. Multi-Bar Exhaustion Streak (4+ bars, > 3.0 ATR)
            sig_idx, streak_dirs = detect_exhaustion_streaks(d, min_streak=4, atr_thresh=3.0)
            for mode_name, dir_mult in [("Fade", -1), ("Follow", 1)]:
                dt_e, gpnl, sl_d, spr_p = simulate_trades(
                    sig_idx, streak_dirs * dir_mult, d
                )
                all_rows.extend(
                    evaluate_setup(sym, d.tf, "Streak4_3ATR", mode_name, dt_e, gpnl, sl_d, spr_p)
                )

    df = pd.DataFrame(all_rows)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    report_text = build_report(df, meta_rows)
    REPORT_PATH.write_text(report_text, encoding="utf-8")
    print(f"Wrote {REPORT_PATH} ({len(df)} rows)")


if __name__ == "__main__":
    main()
