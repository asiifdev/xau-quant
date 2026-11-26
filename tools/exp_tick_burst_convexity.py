#!/usr/bin/env python3
"""Tick-Burst Convexity & Execution Microstructure Experiments.

Tests three exact tick-by-tick execution strategies on real MT5 bid/ask quotes
(data/lake/ticks/**/*.parquet) for XAUUSD and GER40:
  - Layer 1 Execution Gate:
      * Spread Gate: ask - bid <= 1.2 * IS_median_spread
      * Tick-Burst Trigger: 60s rolling tick_count > IS_p90 (and > IS_p95)
      * Minimum cooldown of 5 minutes between triggers (non-overlapping trades)
  - Strategy A: Directional Momentum Breakout (SL=1.5*med_sp, Trail=1.5*med_sp, Hold=5m & 10m)
  - Strategy B: Fade / Mean-Reversion after Burst (SL=2.0*med_sp, TP=2.5*med_sp, Hold=5m)
  - Strategy C: Symmetric Convexity / OCO Straddle Proxy
      (+/-1.0*med_sp, SL=1.5*med_sp, Trail=1.5*med_sp, Hold=5m)

Strict chronological per-symbol split by hours:
  - First 60% of hours = IS
  - Next 20% of hours  = VALID
  - Last 20% of hours  = HOLDOUT

All thresholds (IS_median_spread, IS_p90, IS_p95) are fit strictly on IS.
Longs enter at ask and exit at bid; shorts enter at bid and exit at ask.
Outputs report to reports/exp_tick_burst_convexity.md.
"""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
import polars as pl
from scipy import stats

TICKS_GLOB = "data/lake/ticks/**/*.parquet"
REPORT_PATH = Path("reports/exp_tick_burst_convexity.md")
SYMBOLS = ("XAUUSD", "GER40")
SPLITS = ("IS", "VALID", "HOLDOUT")

COOLDOWN_MS = 300_000
BURST_WINDOW_MS = 60_000
SPREAD_GATE_MULT = 1.2
MIN_MOVE_SPREAD_MULT = 0.5


@dataclass(frozen=True)
class TradeResult:
    """Single executed trade outcome."""

    split: str
    trigger_idx: int
    exit_idx: int
    direction: int  # +1 long, -1 short
    entry_price: float
    exit_price: float
    pnl_price: float
    pnl_r: float
    exit_reason: str


@dataclass(frozen=True)
class SymbolData:
    """Precomputed arrays and IS thresholds for one symbol."""

    symbol: str
    time_msc: np.ndarray
    bid: np.ndarray
    ask: np.ndarray
    mid: np.ndarray
    spread: np.ndarray
    tick_count_60s: np.ndarray
    mid_move_60s: np.ndarray
    split_arr: np.ndarray  # integer 0=IS, 1=VALID, 2=HOLDOUT
    is_med_spread: float
    is_p90_tc: float
    is_p95_tc: float
    meta: dict


def load_symbol_data(con: duckdb.DuckDBPyConnection, symbol: str) -> SymbolData:
    """Load ticks, compute rolling 60s features, and assign chronological hour splits."""
    arrow_tbl = con.sql(
        f"""
        SELECT
            batch_row_number,
            time_msc,
            bid,
            ask
        FROM read_parquet('{TICKS_GLOB}', hive_partitioning=true)
        WHERE symbol = '{symbol}'
          AND bid IS NOT NULL
          AND ask IS NOT NULL
          AND bid > 0
          AND ask > 0
          AND ask >= bid
        """
    ).to_arrow_table()
    df = pl.from_arrow(arrow_tbl).sort(["time_msc", "batch_row_number"])

    time_msc = df.get_column("time_msc").to_numpy()
    bid = df.get_column("bid").to_numpy()
    ask = df.get_column("ask").to_numpy()
    mid = 0.5 * (bid + ask)
    spread = ask - bid

    hour_id = time_msc // 3_600_000
    unique_hours = np.unique(hour_id)
    n_h = len(unique_hours)
    n_is = int(round(0.60 * n_h))
    n_val = int(round(0.20 * n_h))

    is_end_hour = unique_hours[n_is - 1]
    val_end_hour = unique_hours[n_is + n_val - 1]

    split_arr = np.where(
        hour_id <= is_end_hour,
        0,
        np.where(hour_id <= val_end_hour, 1, 2),
    )

    is_mask = split_arr == 0
    is_med_spread = float(np.median(spread[is_mask]))

    # 60s rolling tick count and net mid-move over [t - 60s, t]
    left_idx = np.searchsorted(time_msc, time_msc - BURST_WINDOW_MS, side="left")
    tick_count_60s = np.arange(len(time_msc), dtype=np.int64) - left_idx + 1
    mid_move_60s = mid - mid[left_idx]

    is_p90_tc = float(np.percentile(tick_count_60s[is_mask], 90))
    is_p95_tc = float(np.percentile(tick_count_60s[is_mask], 95))

    def _fmt_h(h_val: int) -> str:
        return dt.datetime.fromtimestamp(int(h_val) * 3600, tz=dt.UTC).strftime(
            "%Y-%m-%d %H:%M"
        )

    meta = {
        "n_ticks": len(time_msc),
        "n_hours": n_h,
        "is_hours": n_is,
        "valid_hours": n_val,
        "holdout_hours": n_h - n_is - n_val,
        "is_range": (_fmt_h(unique_hours[0]), _fmt_h(is_end_hour + 1)),
        "valid_range": (_fmt_h(unique_hours[n_is]), _fmt_h(val_end_hour + 1)),
        "holdout_range": (_fmt_h(unique_hours[n_is + n_val]), _fmt_h(unique_hours[-1] + 1)),
        "spread_gate_pass_is_pct": float(
            np.mean(spread[is_mask] <= SPREAD_GATE_MULT * is_med_spread) * 100.0
        ),
    }

    return SymbolData(
        symbol=symbol,
        time_msc=time_msc,
        bid=bid,
        ask=ask,
        mid=mid,
        spread=spread,
        tick_count_60s=tick_count_60s,
        mid_move_60s=mid_move_60s,
        split_arr=split_arr,
        is_med_spread=is_med_spread,
        is_p90_tc=is_p90_tc,
        is_p95_tc=is_p95_tc,
        meta=meta,
    )


def _simulate_trailing_exit(
    data: SymbolData,
    entry_idx: int,
    direction: int,
    entry_price: float,
    sl_dist: float,
    trail_dist: float,
    max_hold_ms: int,
) -> tuple[int, float, str]:
    """Simulate exact tick-by-tick SL + trailing stop + max hold exit."""
    n = len(data.time_msc)
    t_entry = data.time_msc[entry_idx]
    t_deadline = t_entry + max_hold_ms
    time_msc = data.time_msc
    bid = data.bid
    ask = data.ask

    if direction == 1:
        stop_price = entry_price - sl_dist
        best_bid = bid[entry_idx]
        for k in range(entry_idx + 1, n):
            b = bid[k]
            if b <= stop_price:
                reason = "TRAIL" if stop_price > entry_price - sl_dist else "SL"
                return k, float(b), reason
            if time_msc[k] >= t_deadline:
                return k, float(b), "TIME"
            if b > best_bid:
                best_bid = b
                cand = best_bid - trail_dist
                if cand > stop_price:
                    stop_price = cand
        return n - 1, float(bid[-1]), "EOD"

    stop_price = entry_price + sl_dist
    best_ask = ask[entry_idx]
    for k in range(entry_idx + 1, n):
        a = ask[k]
        if a >= stop_price:
            reason = "TRAIL" if stop_price < entry_price + sl_dist else "SL"
            return k, float(a), reason
        if time_msc[k] >= t_deadline:
            return k, float(a), "TIME"
        if a < best_ask:
            best_ask = a
            cand = best_ask + trail_dist
            if cand < stop_price:
                stop_price = cand
    return n - 1, float(ask[-1]), "EOD"


def _simulate_fixed_sl_tp_exit(
    data: SymbolData,
    entry_idx: int,
    direction: int,
    entry_price: float,
    sl_dist: float,
    tp_dist: float,
    max_hold_ms: int,
) -> tuple[int, float, str]:
    """Simulate exact tick-by-tick fixed SL + TP + max hold exit."""
    n = len(data.time_msc)
    t_deadline = data.time_msc[entry_idx] + max_hold_ms
    time_msc = data.time_msc
    bid = data.bid
    ask = data.ask

    if direction == 1:
        stop_price = entry_price - sl_dist
        tp_price = entry_price + tp_dist
        for k in range(entry_idx + 1, n):
            b = bid[k]
            if b <= stop_price:
                return k, float(b), "SL"
            if b >= tp_price:
                return k, float(b), "TP"
            if time_msc[k] >= t_deadline:
                return k, float(b), "TIME"
        return n - 1, float(bid[-1]), "EOD"

    stop_price = entry_price + sl_dist
    tp_price = entry_price - tp_dist
    for k in range(entry_idx + 1, n):
        a = ask[k]
        if a >= stop_price:
            return k, float(a), "SL"
        if a <= tp_price:
            return k, float(a), "TP"
        if time_msc[k] >= t_deadline:
            return k, float(a), "TIME"
    return n - 1, float(ask[-1]), "EOD"


def run_strategy_a(
    data: SymbolData,
    tc_thresh: float,
    max_hold_ms: int,
) -> list[TradeResult]:
    """Strategy A: Directional Momentum Breakout on tick burst."""
    med_sp = data.is_med_spread
    max_sp = SPREAD_GATE_MULT * med_sp
    min_move = MIN_MOVE_SPREAD_MULT * med_sp
    sl_dist = 1.5 * med_sp
    trail_dist = 1.5 * med_sp

    cand_mask = (
        (data.spread <= max_sp)
        & (data.tick_count_60s > tc_thresh)
        & (np.abs(data.mid_move_60s) > min_move)
    )
    cand_indices = np.flatnonzero(cand_mask)

    trades: list[TradeResult] = []
    next_eligible_time = -1
    last_exit_idx = -1

    for idx in cand_indices:
        if idx <= last_exit_idx:
            continue
        t_trig = int(data.time_msc[idx])
        if t_trig < next_eligible_time:
            continue

        direction = 1 if data.mid_move_60s[idx] > 0.0 else -1
        entry_price = float(data.ask[idx] if direction == 1 else data.bid[idx])

        exit_idx, exit_price, reason = _simulate_trailing_exit(
            data, idx, direction, entry_price, sl_dist, trail_dist, max_hold_ms
        )
        pnl_price = (
            exit_price - entry_price if direction == 1 else entry_price - exit_price
        )
        pnl_r = pnl_price / sl_dist

        trades.append(
            TradeResult(
                split=SPLITS[int(data.split_arr[idx])],
                trigger_idx=int(idx),
                exit_idx=int(exit_idx),
                direction=direction,
                entry_price=entry_price,
                exit_price=exit_price,
                pnl_price=pnl_price,
                pnl_r=pnl_r,
                exit_reason=reason,
            )
        )
        last_exit_idx = exit_idx
        next_eligible_time = max(t_trig + COOLDOWN_MS, int(data.time_msc[exit_idx]))

    return trades


def run_strategy_b(
    data: SymbolData,
    tc_thresh: float,
    max_hold_ms: int = 300_000,
) -> list[TradeResult]:
    """Strategy B: Fade / Mean-Reversion after tick burst."""
    med_sp = data.is_med_spread
    max_sp = SPREAD_GATE_MULT * med_sp
    min_move = MIN_MOVE_SPREAD_MULT * med_sp
    sl_dist = 2.0 * med_sp
    tp_dist = 2.5 * med_sp

    cand_mask = (
        (data.spread <= max_sp)
        & (data.tick_count_60s > tc_thresh)
        & (np.abs(data.mid_move_60s) > min_move)
    )
    cand_indices = np.flatnonzero(cand_mask)

    trades: list[TradeResult] = []
    next_eligible_time = -1
    last_exit_idx = -1

    for idx in cand_indices:
        if idx <= last_exit_idx:
            continue
        t_trig = int(data.time_msc[idx])
        if t_trig < next_eligible_time:
            continue

        # Opposite to 60s net mid-move
        direction = -1 if data.mid_move_60s[idx] > 0.0 else 1
        entry_price = float(data.ask[idx] if direction == 1 else data.bid[idx])

        exit_idx, exit_price, reason = _simulate_fixed_sl_tp_exit(
            data, idx, direction, entry_price, sl_dist, tp_dist, max_hold_ms
        )
        pnl_price = (
            exit_price - entry_price if direction == 1 else entry_price - exit_price
        )
        pnl_r = pnl_price / sl_dist

        trades.append(
            TradeResult(
                split=SPLITS[int(data.split_arr[idx])],
                trigger_idx=int(idx),
                exit_idx=int(exit_idx),
                direction=direction,
                entry_price=entry_price,
                exit_price=exit_price,
                pnl_price=pnl_price,
                pnl_r=pnl_r,
                exit_reason=reason,
            )
        )
        last_exit_idx = exit_idx
        next_eligible_time = max(t_trig + COOLDOWN_MS, int(data.time_msc[exit_idx]))

    return trades


def run_strategy_c(
    data: SymbolData,
    tc_thresh: float,
    max_hold_ms: int = 300_000,
) -> tuple[list[TradeResult], dict[str, int]]:
    """Strategy C: Symmetric Convexity / Volatility Straddle OCO Proxy."""
    med_sp = data.is_med_spread
    max_sp = SPREAD_GATE_MULT * med_sp
    bracket_dist = 1.0 * med_sp
    sl_dist = 1.5 * med_sp
    trail_dist = 1.5 * med_sp

    cand_mask = (data.spread <= max_sp) & (data.tick_count_60s > tc_thresh)
    cand_indices = np.flatnonzero(cand_mask)

    n = len(data.time_msc)
    time_msc = data.time_msc
    bid = data.bid
    ask = data.ask

    trades: list[TradeResult] = []
    trigger_counts = {s: 0 for s in SPLITS}
    next_eligible_time = -1
    last_exit_idx = -1

    for idx in cand_indices:
        if idx <= last_exit_idx:
            continue
        t_trig = int(time_msc[idx])
        if t_trig < next_eligible_time:
            continue

        split_name = SPLITS[int(data.split_arr[idx])]
        trigger_counts[split_name] += 1

        mid_0 = float(data.mid[idx])
        buy_level = mid_0 + bracket_dist
        sell_level = mid_0 - bracket_dist
        t_oco_deadline = t_trig + max_hold_ms

        fill_idx = -1
        direction = 0
        entry_price = 0.0
        for k in range(idx + 1, n):
            if time_msc[k] >= t_oco_deadline:
                break
            a = ask[k]
            b = bid[k]
            hit_buy = a >= buy_level
            hit_sell = b <= sell_level
            if hit_buy and not hit_sell:
                fill_idx = k
                direction = 1
                entry_price = float(a)
                break
            if hit_sell and not hit_buy:
                fill_idx = k
                direction = -1
                entry_price = float(b)
                break
            if hit_buy and hit_sell:
                # Both breached on a single wide-spread tick; pick closer side
                if (a - buy_level) <= (sell_level - b):
                    fill_idx = k
                    direction = 1
                    entry_price = float(a)
                else:
                    fill_idx = k
                    direction = -1
                    entry_price = float(b)
                break

        if fill_idx == -1:
            # OCO expired unfilled within 5m
            next_eligible_time = t_trig + COOLDOWN_MS
            continue

        exit_idx, exit_price, reason = _simulate_trailing_exit(
            data, fill_idx, direction, entry_price, sl_dist, trail_dist, max_hold_ms
        )
        pnl_price = (
            exit_price - entry_price if direction == 1 else entry_price - exit_price
        )
        pnl_r = pnl_price / sl_dist

        trades.append(
            TradeResult(
                split=split_name,
                trigger_idx=int(idx),
                exit_idx=int(exit_idx),
                direction=direction,
                entry_price=entry_price,
                exit_price=exit_price,
                pnl_price=pnl_price,
                pnl_r=pnl_r,
                exit_reason=reason,
            )
        )
        last_exit_idx = exit_idx
        next_eligible_time = max(t_trig + COOLDOWN_MS, int(time_msc[exit_idx]))

    return trades, trigger_counts


def compute_metrics(trades: list[TradeResult], split: str) -> dict[str, float | int]:
    """Compute N, WinRate, ProfitFactor, Net Expectancy (price & R), t-stat, p-value."""
    sub = [tr for tr in trades if tr.split == split]
    n = len(sub)
    if n == 0:
        return {
            "n": 0,
            "win_rate": float("nan"),
            "pf": float("nan"),
            "exp_price": float("nan"),
            "exp_r": float("nan"),
            "t_stat": float("nan"),
            "p_value": float("nan"),
        }

    pnl_p = np.array([tr.pnl_price for tr in sub], dtype=np.float64)
    pnl_r = np.array([tr.pnl_r for tr in sub], dtype=np.float64)

    wins = pnl_p > 0.0
    win_rate = float(np.mean(wins) * 100.0)

    gross_win = float(np.sum(pnl_p[pnl_p > 0.0]))
    gross_loss = float(np.abs(np.sum(pnl_p[pnl_p < 0.0])))
    if gross_loss > 0.0:
        pf = gross_win / gross_loss
    elif gross_win > 0.0:
        pf = float("inf")
    else:
        pf = 0.0

    exp_price = float(np.mean(pnl_p))
    exp_r = float(np.mean(pnl_r))

    if n >= 2 and np.std(pnl_r, ddof=1) > 0.0:
        t_res = stats.ttest_1samp(pnl_r, 0.0)
        t_stat = float(t_res.statistic)
        p_value = float(t_res.pvalue)
    else:
        t_stat = float("nan")
        p_value = float("nan")

    return {
        "n": n,
        "win_rate": win_rate,
        "pf": pf,
        "exp_price": exp_price,
        "exp_r": exp_r,
        "t_stat": t_stat,
        "p_value": p_value,
    }


def _fmt_num(val: float, fmt: str) -> str:
    if math.isnan(val):
        return "NaN"
    if math.isinf(val):
        return "inf"
    return format(val, fmt)


def build_report(
    all_data: dict[str, SymbolData],
    results: list[tuple[str, str, str, dict[str, dict[str, float | int]]]],
    oco_fills: list[tuple[str, str, dict[str, int], dict[str, int]]],
) -> str:
    """Render full markdown report."""
    lines: list[str] = [
        "# Tick-Burst Convexity & Execution Microstructure Report",
        "",
        "## 1. Data & Layer 1 Gate Parameters (Fit Strictly on IS)",
        "",
        (
            "| Symbol | Total Ticks | Hours (IS/VAL/HOLD) | IS Range (UTC) | VAL Range (UTC) "
            "| HOLD Range (UTC) | IS Med Spread | Spread Gate (<=1.2x) | IS Pass% "
            "| IS p90 (60s) | IS p95 (60s) |"
        ),
        "|---|---:|---:|---|---|---|---:|---:|---:|---:|---:|",
    ]

    for sym in SYMBOLS:
        d = all_data[sym]
        m = d.meta
        lines.append(
            f"| {sym} | {m['n_ticks']:,} | {m['is_hours']}/{m['valid_hours']}/{m['holdout_hours']} "
            f"| {m['is_range'][0]}..{m['is_range'][1]} "
            f"| {m['valid_range'][0]}..{m['valid_range'][1]} "
            f"| {m['holdout_range'][0]}..{m['holdout_range'][1]} "
            f"| {d.is_med_spread:.4f} | {SPREAD_GATE_MULT * d.is_med_spread:.4f} "
            f"| {m['spread_gate_pass_is_pct']:.1f}% | {d.is_p90_tc:.1f} | {d.is_p95_tc:.1f} |"
        )

    lines.extend(
        [
            "",
            (
                "Execution rules: Long enters at `ask`, exits at `bid`; "
                "Short enters at `bid`, exits at `ask`. "
            ),
            "Minimum 5m cooldown between triggers, non-overlapping trades.",
            "",
            "## 2. Strategy Results Across IS / VALID / HOLDOUT",
            "",
            (
                "| Symbol | Gate | Strategy | Split | N | WinRate | PF "
                "| Net Exp (Price) | Net Exp (R) | t-stat | p-value |"
            ),
            "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )

    for sym, gate_label, strat_label, split_metrics in results:
        for sp in SPLITS:
            mt = split_metrics[sp]
            lines.append(
                f"| {sym} | {gate_label} | {strat_label} | {sp} "
                f"| {mt['n']} "
                f"| {_fmt_num(mt['win_rate'], '.2f')}% "
                f"| {_fmt_num(mt['pf'], '.3f')} "
                f"| {_fmt_num(mt['exp_price'], '+.5f')} "
                f"| {_fmt_num(mt['exp_r'], '+.4f')}R "
                f"| {_fmt_num(mt['t_stat'], '+.3f')} "
                f"| {_fmt_num(mt['p_value'], '.4g')} |"
            )

    lines.extend(
        [
            "",
            "## 3. Strategy C (OCO Straddle) Fill Rates",
            "",
            "| Symbol | Gate | Split | Triggers | Filled | Fill Rate |",
            "|---|---|---|---:|---:|---:|",
        ]
    )
    for sym, gate_label, trig_cnt, fill_cnt in oco_fills:
        for sp in SPLITS:
            tr_c = trig_cnt[sp]
            fl_c = fill_cnt[sp]
            rate = (100.0 * fl_c / tr_c) if tr_c > 0 else float("nan")
            lines.append(
                f"| {sym} | {gate_label} | {sp} | {tr_c} | {fl_c} | {_fmt_num(rate, '.1f')}% |"
            )

    lines.append("")
    return "\n".join(lines)


def main() -> None:
    """Run all tick-burst convexity experiments and write report."""
    con = duckdb.connect()
    all_data: dict[str, SymbolData] = {}
    for sym in SYMBOLS:
        print(f"Loading {sym}...")
        all_data[sym] = load_symbol_data(con, sym)

    results: list[tuple[str, str, str, dict[str, dict[str, float | int]]]] = []
    oco_fills: list[tuple[str, str, dict[str, int], dict[str, int]]] = []

    for sym in SYMBOLS:
        d = all_data[sym]
        gates = [("p90", d.is_p90_tc), ("p95", d.is_p95_tc)]
        for gate_label, tc_thresh in gates:
            # Strategy A (5m & 10m)
            for hold_min, hold_ms in ((5, 300_000), (10, 600_000)):
                trades_a = run_strategy_a(d, tc_thresh, hold_ms)
                sm_a = {sp: compute_metrics(trades_a, sp) for sp in SPLITS}
                results.append((sym, gate_label, f"A_Momentum_{hold_min}m", sm_a))

            # Strategy B (5m)
            trades_b = run_strategy_b(d, tc_thresh, 300_000)
            sm_b = {sp: compute_metrics(trades_b, sp) for sp in SPLITS}
            results.append((sym, gate_label, "B_Fade_5m", sm_b))

            # Strategy C (OCO 5m)
            trades_c, trig_c = run_strategy_c(d, tc_thresh, 300_000)
            sm_c = {sp: compute_metrics(trades_c, sp) for sp in SPLITS}
            results.append((sym, gate_label, "C_OCO_Straddle_5m", sm_c))
            fill_c = {sp: int(sm_c[sp]["n"]) for sp in SPLITS}
            oco_fills.append((sym, gate_label, trig_c, fill_c))

    report_text = build_report(all_data, results, oco_fills)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report_text, encoding="utf-8")
    print(f"\nReport written to {REPORT_PATH}\n")
    print(report_text)


if __name__ == "__main__":
    main()
