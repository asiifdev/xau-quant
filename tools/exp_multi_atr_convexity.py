#!/usr/bin/env python3
"""Multi-ATR Asymmetric Payoff & Regime-Transition Convexity Experiments.

Tests three wide-stop, multi-ATR convexity setups across XAUUSD, GER40, USA100, BTCUSD
at H1 and H4 (5 years resampled from data/*_M1.csv + data/*_spec.csv):
  - Setup 1: Extreme Tail Shock (|r_1bar| > 2.5 ATR14) — Continuation & Fade
             SL=2.0 ATR, Trail=1.5 ATR (act +1.5 ATR), MaxHold=24b (H1) / 12b (H4)
  - Setup 2: Causal Volatility Regime Switch (EWMA_fast/EWMA_slow > 1.35 from < 0.90)
             SL=2.0 ATR, TP=5.0 ATR & Trail=2.0 ATR variants, MaxHold=48h
  - Setup 3: Asymmetric Donchian (20-bar & 48-bar) + Vol-Compression (ATR14/ATR96 < 0.85)
             SL=2.0 ATR, Trail=2.0 ATR, MaxHold=72h

Strict chronological split:
  - IS:      time < 2024-01-01
  - VALID:   2024-01-01 <= time < 2025-07-01
  - HOLDOUT: time >= 2025-07-01

Execution costs:
  - Actual bar spread (median M1 spread in bar * point) + 15% slippage
  - Overnight swap per UTC midnight crossed (swap_long / swap_short from *_spec.csv)

Outputs:
  - reports/lab_multi_atr_convexity.md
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
REPORT_PATH = ROOT / "reports" / "lab_multi_atr_convexity.md"

SYMBOLS = ("XAUUSD", "GER40", "USA100", "BTCUSD")
TIMEFRAMES = ("H1", "H4")
TF_RULES = {"H1": "1h", "H4": "4h"}
TF_HOURS = {"H1": 1, "H4": 4}

IS_END = pd.Timestamp("2024-01-01")
VALID_END = pd.Timestamp("2025-07-01")
SLIP_FRAC = 0.15


@dataclass(frozen=True)
class SymbolSpec:
    """Instrument specification loaded from *_spec.csv."""

    symbol: str
    point: float
    contract_size: float
    swap_long: float
    swap_short: float


@dataclass(frozen=True)
class TradeMetrics:
    """Summary statistics for a list of trade net_r outcomes."""

    n: int
    win_rate: float
    pf: float
    net_expr: float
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


def load_bars(sym: str, spec: SymbolSpec) -> dict[str, pd.DataFrame]:
    """Load M1 CSV once and resample to H1 and H4 with causal features."""
    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "tick_volume", "spread"],
    )
    df["time"] = pd.to_datetime(df["time"], unit="s")
    df = df.drop_duplicates("time").set_index("time").sort_index()

    out: dict[str, pd.DataFrame] = {}
    for tf, rule in TF_RULES.items():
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
        bars["atr96"] = tr.rolling(96).mean()
        bars["r_1bar"] = bars["close"] - pc
        bars["log_ret"] = np.log(bars["close"] / pc)

        ewma_fast = bars["log_ret"].ewm(span=12, adjust=False).std()
        ewma_slow = bars["log_ret"].ewm(span=72, adjust=False).std()
        bars["vol_ratio"] = ewma_fast / ewma_slow.replace(0.0, np.nan)

        bars["donch_hi_20"] = bars["high"].shift(1).rolling(20).max()
        bars["donch_lo_20"] = bars["low"].shift(1).rolling(20).min()
        bars["donch_hi_48"] = bars["high"].shift(1).rolling(48).max()
        bars["donch_lo_48"] = bars["low"].shift(1).rolling(48).min()

        # Fallback spread for any zero/NaN bar spread
        pos_spr = bars.loc[bars["spread"] > 0, "spread"]
        med_spr = float(pos_spr.median()) if len(pos_spr) > 0 else 0.0
        spr_pts = bars["spread"].where(bars["spread"] > 0, med_spr).fillna(med_spr)
        bars["spread_px"] = spr_pts * spec.point

        out[tf] = bars
    return out


def compute_daily_swap_px(spec: SymbolSpec, direction: int, entry_px: float) -> float:
    """Compute overnight swap in price units per day held (negative = cost).

    - XAUUSD (contract_size=100): MT5 points mode -> swap * point.
    - Index/Crypto CFDs (contract_size=1): MT5 interest % p.a. mode -> entry_px * (swap/100) / 365.
    """
    swap_val = spec.swap_long if direction > 0 else spec.swap_short
    if spec.contract_size >= 50.0:
        return swap_val * spec.point
    return entry_px * (swap_val / 100.0) / 365.0


def simulate_trades(
    bars: pd.DataFrame,
    signals: np.ndarray,
    spec: SymbolSpec,
    sl_atr: float,
    tp_atr: float | None,
    trail_atr: float | None,
    trail_act_atr: float,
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
        trail_active = trail_atr is not None and trail_act_atr <= 0.0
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

            # Update best excursion and trailing stop for subsequent bars
            if sig > 0:
                if hi > best_px:
                    best_px = hi
                if trail_atr is not None:
                    if not trail_active and (best_px - entry_px) >= trail_act_atr * atr:
                        trail_active = True
                    if trail_active:
                        cand_sl = best_px - trail_atr * atr
                        if cand_sl > sl_px:
                            sl_px = cand_sl
            else:
                if lo < best_px:
                    best_px = lo
                if trail_atr is not None:
                    if not trail_active and (entry_px - best_px) >= trail_act_atr * atr:
                        trail_active = True
                    if trail_active:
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

        # Non-overlapping: advance past exit bar
        t = exit_idx + 1

    return trades


def compute_metrics(r_vals: list[float]) -> TradeMetrics:
    """Compute N, WinRate, PF, Net ExpR, MaxDD (in R), t-stat, and p-value."""
    n = len(r_vals)
    if n == 0:
        return TradeMetrics(0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)

    arr = np.asarray(r_vals, dtype=np.float64)
    win_rate = float(np.mean(arr > 0.0) * 100.0)
    gross_win = float(np.sum(arr[arr > 0.0]))
    gross_loss = float(np.abs(np.sum(arr[arr < 0.0])))
    if gross_loss > 1e-12:
        pf = gross_win / gross_loss
    elif gross_win > 0.0:
        pf = math.inf
    else:
        pf = 0.0

    net_expr = float(np.mean(arr))
    cum = np.cumsum(arr)
    peak = np.maximum.accumulate(np.insert(cum, 0, 0.0))[1:]
    dd = peak - cum
    max_dd = float(np.max(dd)) if len(dd) > 0 else 0.0

    if n >= 2 and float(np.std(arr, ddof=1)) > 1e-12:
        t_res = stats.ttest_1samp(arr, 0.0)
        t_stat = float(t_res.statistic)
        p_value = float(t_res.pvalue)
    else:
        t_stat = 0.0
        p_value = 1.0

    return TradeMetrics(n, win_rate, pf, net_expr, max_dd, t_stat, p_value)


def split_metrics(trades: list[tuple[pd.Timestamp, float]]) -> dict[str, TradeMetrics]:
    """Bucket trades into IS, VALID, HOLDOUT by entry timestamp."""
    buckets: dict[str, list[float]] = {"IS": [], "VALID": [], "HOLDOUT": []}
    for ts, r_val in trades:
        if ts < IS_END:
            buckets["IS"].append(r_val)
        elif ts < VALID_END:
            buckets["VALID"].append(r_val)
        else:
            buckets["HOLDOUT"].append(r_val)
    return {k: compute_metrics(v) for k, v in buckets.items()}


def build_signals_setup1(bars: pd.DataFrame, fade: bool) -> np.ndarray:
    """Setup 1: |r_1bar| > 2.5 * ATR14 (Continuation or Fade)."""
    r1 = bars["r_1bar"].to_numpy()
    atr = bars["atr14"].to_numpy()
    cond = np.isfinite(r1) & np.isfinite(atr) & (atr > 0.0) & (np.abs(r1) > 2.5 * atr)
    sig = np.where(cond, np.sign(r1), 0).astype(np.int8)
    return (-sig) if fade else sig


def build_signals_setup2(bars: pd.DataFrame) -> np.ndarray:
    """Setup 2: Causal vol regime switch (EWMA_fast/EWMA_slow crosses > 1.35 from < 0.90)."""
    ratio = bars["vol_ratio"].to_numpy()
    close = bars["close"].to_numpy()
    open_ = bars["open"].to_numpy()
    r1 = bars["r_1bar"].to_numpy()

    n = len(bars)
    sig = np.zeros(n, dtype=np.int8)
    was_low = False
    for i in range(n):
        vr = ratio[i]
        if not np.isfinite(vr):
            continue
        if vr < 0.90:
            was_low = True
        elif was_low and vr > 1.35:
            was_low = False
            body = close[i] - open_[i]
            d = int(np.sign(body)) if body != 0.0 else int(np.sign(r1[i]))
            sig[i] = d
    return sig


def build_signals_setup3(bars: pd.DataFrame, lookback: int) -> np.ndarray:
    """Setup 3: Donchian breakout (20 or 48) + Vol-Compression (ATR14 / ATR96 < 0.85)."""
    hi_col = f"donch_hi_{lookback}"
    lo_col = f"donch_lo_{lookback}"
    close = bars["close"].to_numpy()
    hi = bars[hi_col].to_numpy()
    lo = bars[lo_col].to_numpy()
    atr14 = bars["atr14"].to_numpy()
    atr96 = bars["atr96"].to_numpy()

    comp = (
        np.isfinite(atr14)
        & np.isfinite(atr96)
        & (atr96 > 0.0)
        & ((atr14 / atr96) < 0.85)
    )
    long_sig = comp & np.isfinite(hi) & (close > hi)
    short_sig = comp & np.isfinite(lo) & (close < lo)
    sig = np.zeros(len(bars), dtype=np.int8)
    sig[long_sig] = 1
    sig[short_sig] = -1
    return sig


def fmt_pf(pf: float) -> str:
    """Format profit factor."""
    if math.isinf(pf):
        return "inf"
    return f"{pf:.2f}"


def fmt_row(
    setup_name: str,
    sym: str,
    tf: str,
    sm: dict[str, TradeMetrics],
) -> str:
    """Format one markdown table row across IS, VALID, HOLDOUT."""
    parts = [f"| {setup_name} | {sym} | {tf}"]
    for sp in ("IS", "VALID", "HOLDOUT"):
        m = sm[sp]
        parts.append(
            f" {m.n} | {m.win_rate:.1f}% | {fmt_pf(m.pf)} | {m.net_expr:+.3f} "
            f"| {m.max_dd:.1f} | {m.t_stat:+.2f} | {m.p_value:.4f}"
        )
    return " |".join(parts) + " |"


def run_all() -> None:
    """Run all 3 setups across 4 symbols and 2 timeframes and save markdown report."""
    specs = {sym: load_spec(sym) for sym in SYMBOLS}
    all_bars = {sym: load_bars(sym, specs[sym]) for sym in SYMBOLS}

    # Verify cost/risk ratio summary
    cost_lines = [
        "## Execution & Cost Model Summary",
        "",
        "| Symbol | TF | Bars | Med Spread | Med 2*ATR14 "
        "| Cost / 2*ATR | Daily Swap L / S (px) |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for sym in SYMBOLS:
        sp = specs[sym]
        for tf in TIMEFRAMES:
            b = all_bars[sym][tf]
            med_spr = float(b["spread_px"].median())
            med_2atr = float((2.0 * b["atr14"]).median())
            cost_pct = (med_spr * (1.0 + SLIP_FRAC) / med_2atr * 100.0) if med_2atr > 0 else 0.0
            med_px = float(b["close"].median())
            sw_l = compute_daily_swap_px(sp, 1, med_px)
            sw_s = compute_daily_swap_px(sp, -1, med_px)
            cost_lines.append(
                f"| {sym} | {tf} | {len(b)} | {med_spr:.4f} | {med_2atr:.4f} "
                f"| {cost_pct:.2f}% | {sw_l:+.4f} / {sw_s:+.4f} |"
            )

    table_header = (
        "| Variant | Sym | TF "
        "| IS N | IS WR | IS PF | IS ExpR | IS MaxDD | IS t | IS p "
        "| VAL N | VAL WR | VAL PF | VAL ExpR | VAL MaxDD | VAL t | VAL p "
        "| HOLD N | HOLD WR | HOLD PF | HOLD ExpR | HOLD MaxDD | HOLD t | HOLD p |"
    )
    table_sep = "|---|---|---|" + "---:|" * 21

    setup_sections: list[tuple[str, list[str]]] = []

    # Setup 1
    s1_rows = [table_header, table_sep]
    # Setup 2
    s2_rows = [table_header, table_sep]
    # Setup 3
    s3_rows = [table_header, table_sep]

    all_results: list[tuple[str, str, str, dict[str, TradeMetrics]]] = []

    for sym in SYMBOLS:
        sp = specs[sym]
        for tf in TIMEFRAMES:
            bars = all_bars[sym][tf]
            tf_h = TF_HOURS[tf]

            # Setup 1: Continuation & Fade
            s1_max_hold = 24 if tf == "H1" else 12
            for label, fade in (("Cont", False), ("Fade", True)):
                sig = build_signals_setup1(bars, fade=fade)
                trades = simulate_trades(
                    bars, sig, sp, sl_atr=2.0, tp_atr=None,
                    trail_atr=1.5, trail_act_atr=1.5, max_hold_bars=s1_max_hold,
                )
                sm = split_metrics(trades)
                s1_rows.append(fmt_row(label, sym, tf, sm))
                all_results.append((f"S1_{label}", sym, tf, sm))

            # Setup 2: Regime Switch (TP=5.0 ATR vs Trail=2.0 ATR)
            s2_max_hold = 48 // tf_h
            sig2 = build_signals_setup2(bars)
            for label, tp_v, tr_v in (("TP5.0", 5.0, None), ("Trail2.0", None, 2.0)):
                trades = simulate_trades(
                    bars, sig2, sp, sl_atr=2.0, tp_atr=tp_v,
                    trail_atr=tr_v, trail_act_atr=0.0, max_hold_bars=s2_max_hold,
                )
                sm = split_metrics(trades)
                s2_rows.append(fmt_row(label, sym, tf, sm))
                all_results.append((f"S2_{label}", sym, tf, sm))

            # Setup 3: Donchian 20 & 48 + Vol Compression
            s3_max_hold = 72 // tf_h
            for lb in (20, 48):
                sig3 = build_signals_setup3(bars, lookback=lb)
                trades = simulate_trades(
                    bars, sig3, sp, sl_atr=2.0, tp_atr=None,
                    trail_atr=2.0, trail_act_atr=0.0, max_hold_bars=s3_max_hold,
                )
                sm = split_metrics(trades)
                s3_rows.append(fmt_row(f"Donch{lb}", sym, tf, sm))
                all_results.append((f"S3_Donch{lb}", sym, tf, sm))

    setup_sections.append(
        ("## Setup 1: Extreme Tail Shock (`|r_1bar| > 2.5 ATR14`)", s1_rows)
    )
    setup_sections.append(
        (
            "## Setup 2: Causal Vol Regime Switch "
            "(`EWMA_fast/EWMA_slow` > 1.35 from < 0.90)",
            s2_rows,
        )
    )
    setup_sections.append(
        (
            "## Setup 3: Asymmetric Donchian + Vol-Compression (`ATR14/ATR96 < 0.85`)",
            s3_rows,
        )
    )

    # Identify candidates passing IS > 0, VALID > 0, HOLDOUT > 0 with N >= 10 in each
    survivors = [
        (name, sym, tf, sm)
        for name, sym, tf, sm in all_results
        if sm["IS"].n >= 10
        and sm["VALID"].n >= 10
        and sm["HOLDOUT"].n >= 10
        and sm["IS"].net_expr > 0
        and sm["VALID"].net_expr > 0
        and sm["HOLDOUT"].net_expr > 0
    ]

    lines = [
        "# Multi-ATR Asymmetric Payoff & Regime-Transition Convexity Lab",
        "",
        "- **Universe:** `XAUUSD`, `GER40`, `USA100`, `BTCUSD` at `H1` and `H4` "
        "(5 years from `data/*_M1.csv` + `data/*_spec.csv`).",
        "- **Splits:** `IS < 2024-01-01` | `VALID 2024-01-01..2025-06-30` | "
        "`HOLDOUT >= 2025-07-01`.",
        "- **Execution:** Signal at bar `t` close -> entry at `open[t+1]`; "
        "conservative intra-bar SL checked before TP/trail; non-overlapping.",
        "- **Costs:** Bar median spread + `15%` slippage + overnight swap "
        "(`XAUUSD`: `swap*point`; `GER40/USA100/BTCUSD`: `entry_px*(swap/100)/365`).",
        "",
        *cost_lines,
        "",
    ]

    for title, rows in setup_sections:
        lines.append(title)
        lines.append("")
        lines.extend(rows)
        lines.append("")

    lines.append(
        "## Cross-Split Positive Survivors "
        "(`IS > 0`, `VALID > 0`, `HOLDOUT > 0`, `N >= 10`)"
    )
    lines.append("")
    if survivors:
        lines.append(table_header)
        lines.append(table_sep)
        for name, sym, tf, sm in survivors:
            lines.append(fmt_row(name, sym, tf, sm))
    else:
        lines.append(
            "_No variant achieved positive Net ExpR across all three splits with N >= 10._"
        )
    lines.append("")

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(
        f"Saved report to {REPORT_PATH} "
        f"({len(all_results)} configs tested; {len(survivors)} cross-split survivors)."
    )


if __name__ == "__main__":
    run_all()
