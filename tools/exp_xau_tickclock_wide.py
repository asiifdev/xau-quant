#!/usr/bin/env python3
"""XAUUSD Tick-Clock Wide-ATR & Spectral Entropy / Vol-of-Vol Conditioning Experiments.

Part A — Tick-Clock Wide-ATR on Real MT5 Ticks (data/lake/ticks/**/symbol=XAUUSD/**/*.parquet):
  - Loads reconciled XAUUSD ticks via market_behavior_lab.datasets.load_reconciled_ticks.
  - Aggregates into Tick-Clock Bars (2,000 ticks/bar and 5,000 ticks/bar), excluding
    rollover gaps > 60s (bars never straddle a > 60s gap; incomplete trailing bars dropped).
  - Chronological split: 60% IS / 20% VALID / 20% HOLDOUT.
  - Tests Donchian 10-bar, Donchian 20-bar, and Momentum Continuation (|r_1bar| > 2.0 ATR_tick)
    with SL = 2.0 ATR_tick, Trail = 2.0 ATR_tick, executed on actual ask/bid quotes +
    15% slippage + overnight swap.

Part B — Spectral Entropy & Vol-of-Vol Conditioning on 5-Year XAUUSD (H1 & H4):
  - Resamples data/XAUUSD_M1.csv to H1 and H4 (~5 years).
  - Computes rolling causal Shannon Spectral Entropy (FFT power spectrum of last 64 bars'
    log-returns, normalized to [0, 1]) and Vol-of-Vol (std(rvol_10) / mean(rvol_10) over 20 bars).
  - Strict chronological split: IS (<2024-01-01), VALID (2024-01-01..2025-06-30),
    HOLDOUT (>=2025-07-01).
  - Fits thresholds strictly on IS (IS_p25 for Spectral Entropy, IS_p50 for VoV).
  - Tests Donch20, Donch48, and Mean-Reversion (|z20| > 1.5 fade) conditioned on Low Spectral
    Entropy (< IS_p25) and VoV regimes with SL = 2.0 ATR, Trail = 2.0 ATR, including spread +
    15% slippage + overnight swap.

Outputs:
  - reports/lab_xau_tickclock_wide.md
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import polars as pl
from scipy import stats

from market_behavior_lab.datasets import load_reconciled_ticks

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
LAKE_DIR = DATA_DIR / "lake"
REPORT_PATH = ROOT / "reports" / "lab_xau_tickclock_wide.md"

ROLLOVER_GAP_MS = 60_000
SLIP_FRAC = 0.15
SPLITS = ("IS", "VALID", "HOLDOUT")

IS_END = pd.Timestamp("2024-01-01")
VALID_END = pd.Timestamp("2025-07-01")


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


def compute_daily_swap_px(spec: SymbolSpec, direction: int, entry_px: float) -> float:
    """Compute overnight swap in price units per day held (negative = cost)."""
    swap_val = spec.swap_long if direction > 0 else spec.swap_short
    if spec.contract_size >= 50.0:
        return swap_val * spec.point
    return entry_px * (swap_val / 100.0) / 365.0


def compute_metrics(r_vals: list[float]) -> TradeMetrics:
    """Compute N, WinRate, PF, Net ExpR, MaxDD (in R), t-stat, and p-value."""
    n = len(r_vals)
    if n == 0:
        return TradeMetrics(0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)

    arr = np.asarray(r_vals, dtype=np.float64)
    wins = arr[arr > 0.0]
    losses = arr[arr < 0.0]
    win_rate = float(len(wins) / n)
    gross_win = float(wins.sum()) if len(wins) > 0 else 0.0
    gross_loss = float(np.abs(losses.sum())) if len(losses) > 0 else 0.0
    if gross_loss > 0.0:
        pf = gross_win / gross_loss
    elif gross_win > 0.0:
        pf = float("inf")
    else:
        pf = 0.0

    net_expr = float(arr.mean())
    eq = np.cumsum(arr)
    peak = np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:]
    dd = peak - eq
    max_dd = float(np.max(dd)) if len(dd) > 0 else 0.0

    if n >= 2:
        sd = float(arr.std(ddof=1))
        if sd > 1e-12:
            t_stat = net_expr / (sd / math.sqrt(n))
            p_value = float(2.0 * stats.t.sf(abs(t_stat), df=n - 1))
        else:
            t_stat = 0.0
            p_value = 1.0
    else:
        t_stat = 0.0
        p_value = 1.0

    return TradeMetrics(n, win_rate, pf, net_expr, max_dd, t_stat, p_value)


def fmt_pf(pf: float) -> str:
    """Format profit factor."""
    return "inf" if math.isinf(pf) else f"{pf:.2f}"


# ---------------------------------------------------------------------------
# PART A: Tick-Clock Bars on Real MT5 Ticks
# ---------------------------------------------------------------------------


def build_tick_clock_bars(ticks: pl.DataFrame, ticks_per_bar: int) -> pd.DataFrame:
    """Aggregate reconciled ticks into fixed tick-count bars, breaking on >60s gaps."""
    sort_cols = [
        c for c in ("time_msc", "intra_batch_occ_rank", "batch_row_number") if c in ticks.columns
    ]
    df = (
        ticks.filter(
            pl.col("time_msc").is_not_null()
            & pl.col("bid").is_not_null()
            & pl.col("ask").is_not_null()
            & (pl.col("bid") > 0.0)
            & (pl.col("ask") > 0.0)
            & (pl.col("ask") >= pl.col("bid"))
        )
        .sort(sort_cols)
        .with_columns(
            [
                ((pl.col("bid") + pl.col("ask")) / 2.0).alias("mid"),
                (pl.col("ask") - pl.col("bid")).alias("spread"),
                (pl.col("time_msc") - pl.col("time_msc").shift(1)).fill_null(0).alias("dt_ms"),
            ]
        )
        .with_columns((pl.col("dt_ms") > ROLLOVER_GAP_MS).cast(pl.Int64).cum_sum().alias("seg_id"))
        .with_columns((pl.int_range(pl.len()).over("seg_id") // ticks_per_bar).alias("seg_bar_idx"))
    )

    bars_pl = (
        df.group_by(["seg_id", "seg_bar_idx"], maintain_order=True)
        .agg(
            [
                pl.len().alias("n_ticks"),
                pl.col("time_msc").first().alias("start_ms"),
                pl.col("time_msc").last().alias("end_ms"),
                pl.col("bid").first().alias("bid_open"),
                pl.col("bid").max().alias("bid_high"),
                pl.col("bid").min().alias("bid_low"),
                pl.col("bid").last().alias("bid_close"),
                pl.col("ask").first().alias("ask_open"),
                pl.col("ask").max().alias("ask_high"),
                pl.col("ask").min().alias("ask_low"),
                pl.col("ask").last().alias("ask_close"),
                pl.col("mid").first().alias("mid_open"),
                pl.col("mid").max().alias("mid_high"),
                pl.col("mid").min().alias("mid_low"),
                pl.col("mid").last().alias("mid_close"),
                pl.col("spread").median().alias("spread_median"),
            ]
        )
        .filter(pl.col("n_ticks") == ticks_per_bar)
        .sort(["start_ms", "end_ms"])
    )

    bars = bars_pl.to_pandas()
    bars["start_dt"] = pd.to_datetime(bars["start_ms"], unit="ms", utc=True)
    bars["end_dt"] = pd.to_datetime(bars["end_ms"], unit="ms", utc=True)

    # Causal features on mid prices
    pc = bars["mid_close"].shift(1)
    tr = pd.concat(
        [
            bars["mid_high"] - bars["mid_low"],
            (bars["mid_high"] - pc).abs(),
            (bars["mid_low"] - pc).abs(),
        ],
        axis=1,
    ).max(axis=1)
    bars["atr_tick"] = tr.rolling(14).mean()
    bars["r_1bar"] = bars["mid_close"] - pc
    bars["donch_hi_10"] = bars["mid_high"].shift(1).rolling(10).max()
    bars["donch_lo_10"] = bars["mid_low"].shift(1).rolling(10).min()
    bars["donch_hi_20"] = bars["mid_high"].shift(1).rolling(20).max()
    bars["donch_lo_20"] = bars["mid_low"].shift(1).rolling(20).min()

    # Chronological 60% IS / 20% VALID / 20% HOLDOUT split
    n = len(bars)
    n_is = int(round(0.60 * n))
    n_val = int(round(0.20 * n))
    splits = np.empty(n, dtype=object)
    splits[:n_is] = "IS"
    splits[n_is : n_is + n_val] = "VALID"
    splits[n_is + n_val :] = "HOLDOUT"
    bars["split"] = splits
    return bars


def simulate_tick_clock_trades(
    bars: pd.DataFrame,
    signals: np.ndarray,
    spec: SymbolSpec,
    sl_atr: float = 2.0,
    trail_atr: float = 2.0,
    max_hold_bars: int = 48,
) -> list[tuple[str, float]]:
    """Simulate non-overlapping tick-clock trades on actual ask/bid quotes + 15% slippage + swap."""
    n = len(bars)
    seg_ids = bars["seg_id"].to_numpy()
    start_dts = bars["start_dt"].to_numpy()
    end_dts = bars["end_dt"].to_numpy()

    bid_open = bars["bid_open"].to_numpy()
    bid_high = bars["bid_high"].to_numpy()
    bid_low = bars["bid_low"].to_numpy()
    bid_close = bars["bid_close"].to_numpy()

    ask_open = bars["ask_open"].to_numpy()
    ask_high = bars["ask_high"].to_numpy()
    ask_low = bars["ask_low"].to_numpy()
    ask_close = bars["ask_close"].to_numpy()

    atrs = bars["atr_tick"].to_numpy()
    splits = bars["split"].to_numpy()

    trades: list[tuple[str, float]] = []
    t = 0
    while t < n - 1:
        sig = int(signals[t])
        atr = float(atrs[t])
        if sig == 0 or not np.isfinite(atr) or atr <= 0.0:
            t += 1
            continue

        entry_idx = t + 1
        # Do not enter across a >60s rollover gap
        if seg_ids[entry_idx] != seg_ids[t]:
            t += 1
            continue

        entry_spread = float(ask_open[entry_idx] - bid_open[entry_idx])
        slip_px = SLIP_FRAC * max(0.0, entry_spread)

        if sig > 0:
            entry_px = float(ask_open[entry_idx]) + slip_px
            exit_px = float(bid_close[entry_idx])
        else:
            entry_px = float(bid_open[entry_idx]) - slip_px
            exit_px = float(ask_close[entry_idx])

        risk_px = sl_atr * atr
        sl_px = entry_px - sig * risk_px
        best_px = entry_px

        max_k = min(entry_idx + max_hold_bars - 1, n - 1)
        exit_idx = max_k

        for k in range(entry_idx, max_k + 1):
            # If a rollover gap occurs mid-trade, close at previous bar's close
            if k > entry_idx and seg_ids[k] != seg_ids[entry_idx]:
                exit_idx = k - 1
                exit_px = float(bid_close[exit_idx]) if sig > 0 else float(ask_close[exit_idx])
                break

            if sig > 0:
                if float(bid_open[k]) <= sl_px:
                    exit_idx = k
                    exit_px = float(bid_open[k])
                    break
                if float(bid_low[k]) <= sl_px:
                    exit_idx = k
                    exit_px = sl_px
                    break
                if float(bid_high[k]) > best_px:
                    best_px = float(bid_high[k])
                cand_sl = best_px - trail_atr * atr
                if cand_sl > sl_px:
                    sl_px = cand_sl
            else:
                if float(ask_open[k]) >= sl_px:
                    exit_idx = k
                    exit_px = float(ask_open[k])
                    break
                if float(ask_high[k]) >= sl_px:
                    exit_idx = k
                    exit_px = sl_px
                    break
                if float(ask_low[k]) < best_px:
                    best_px = float(ask_low[k])
                cand_sl = best_px + trail_atr * atr
                if cand_sl < sl_px:
                    sl_px = cand_sl
        else:
            exit_idx = max_k
            exit_px = float(bid_close[exit_idx]) if sig > 0 else float(ask_close[exit_idx])

        raw_pnl_px = sig * (exit_px - entry_px)
        entry_day = pd.Timestamp(start_dts[entry_idx]).floor("D")
        exit_day = pd.Timestamp(end_dts[exit_idx]).floor("D")
        n_nights = max(0, int((exit_day - entry_day).days))
        swap_px = n_nights * compute_daily_swap_px(spec, sig, entry_px)

        net_r = (raw_pnl_px + swap_px) / risk_px
        trades.append((str(splits[entry_idx]), float(net_r)))
        t = exit_idx + 1

    return trades


def run_part_a(spec: SymbolSpec) -> tuple[dict, list[dict]]:
    """Run Part A tick-clock experiments on reconciled XAUUSD ticks."""
    ticks = load_reconciled_ticks(LAKE_DIR, symbol="XAUUSD")
    total_ticks = ticks.height
    med_spread = float(
        ticks.filter((pl.col("bid") > 0) & (pl.col("ask") >= pl.col("bid")))
        .select((pl.col("ask") - pl.col("bid")).median())
        .item()
    )
    min_dt = pd.to_datetime(ticks["time_msc"].min(), unit="ms", utc=True)
    max_dt = pd.to_datetime(ticks["time_msc"].max(), unit="ms", utc=True)

    meta = {
        "total_ticks": total_ticks,
        "min_dt": str(min_dt),
        "max_dt": str(max_dt),
        "med_spread": med_spread,
        "bar_stats": {},
    }

    rows: list[dict] = []
    for bar_size in (2000, 5000):
        bars = build_tick_clock_bars(ticks, bar_size)
        n_bars = len(bars)
        n_segs = int(bars["seg_id"].nunique())
        split_counts = {s: int((bars["split"] == s).sum()) for s in SPLITS}
        med_dur_s = float((bars["end_ms"] - bars["start_ms"]).median() / 1000.0)
        med_atr = float(bars["atr_tick"].median())
        meta["bar_stats"][bar_size] = {
            "n_bars": n_bars,
            "n_segs": n_segs,
            "split_counts": split_counts,
            "med_dur_s": med_dur_s,
            "med_atr": med_atr,
        }

        sig_donch10 = np.where(
            bars["mid_close"] > bars["donch_hi_10"],
            1,
            np.where(bars["mid_close"] < bars["donch_lo_10"], -1, 0),
        )
        sig_donch20 = np.where(
            bars["mid_close"] > bars["donch_hi_20"],
            1,
            np.where(bars["mid_close"] < bars["donch_lo_20"], -1, 0),
        )
        sig_mom20 = np.where(
            bars["r_1bar"] > 2.0 * bars["atr_tick"],
            1,
            np.where(bars["r_1bar"] < -2.0 * bars["atr_tick"], -1, 0),
        )

        setups = [
            ("Donchian 10-bar", sig_donch10),
            ("Donchian 20-bar", sig_donch20),
            ("MomCont |r|>2.0 ATR", sig_mom20),
        ]
        for setup_name, sigs in setups:
            trades = simulate_tick_clock_trades(
                bars, sigs, spec, sl_atr=2.0, trail_atr=2.0, max_hold_bars=48
            )
            by_split: dict[str, TradeMetrics] = {}
            for sp in SPLITS:
                r_vals = [r for s, r in trades if s == sp]
                by_split[sp] = compute_metrics(r_vals)
            rows.append(
                {
                    "bar_size": bar_size,
                    "setup": setup_name,
                    "metrics": by_split,
                }
            )

    return meta, rows


# ---------------------------------------------------------------------------
# PART B: Spectral Entropy & Vol-of-Vol Conditioning on 5-Year XAUUSD (H1 & H4)
# ---------------------------------------------------------------------------


def rolling_spectral_entropy(log_ret: np.ndarray, window: int = 64) -> np.ndarray:
    """Compute causal rolling normalized Shannon Spectral Entropy over `window` bars."""
    n = len(log_ret)
    out = np.full(n, np.nan, dtype=np.float64)
    for i in range(window - 1, n):
        seg = log_ret[i - window + 1 : i + 1]
        if not np.all(np.isfinite(seg)):
            continue
        x = seg - seg.mean()
        fft_vals = np.fft.rfft(x)[1:]  # exclude DC bin
        power = np.abs(fft_vals) ** 2
        total = float(power.sum())
        if total <= 0.0:
            continue
        p = power / total
        pos = p > 0.0
        ent = -float(np.sum(p[pos] * np.log(p[pos]))) / math.log(len(p))
        out[i] = ent
    return out


def load_5y_xau_bars(spec: SymbolSpec) -> dict[str, pd.DataFrame]:
    """Load XAUUSD_M1.csv and resample to H1 and H4 with Spectral Entropy & VoV."""
    df = pd.read_csv(
        DATA_DIR / "XAUUSD_M1.csv",
        usecols=["time", "open", "high", "low", "close", "tick_volume", "spread"],
    )
    df["time"] = pd.to_datetime(df["time"], unit="s")
    df = df.drop_duplicates("time").set_index("time").sort_index()

    out: dict[str, pd.DataFrame] = {}
    for tf, rule in (("H1", "1h"), ("H4", "4h")):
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
        bars["log_ret"] = np.log(bars["close"] / pc)

        # Spectral Entropy (64-bar FFT)
        bars["spec_ent_64"] = rolling_spectral_entropy(bars["log_ret"].to_numpy(), window=64)

        # Vol-of-Vol: std(rvol_10) / mean(rvol_10) over rolling 20 bars
        rvol_10 = bars["log_ret"].rolling(10).std()
        rvol_mean = rvol_10.rolling(20).mean()
        rvol_std = rvol_10.rolling(20).std()
        bars["vov"] = rvol_std / rvol_mean.replace(0.0, np.nan)

        # Donchian 20 & 48
        bars["donch_hi_20"] = bars["high"].shift(1).rolling(20).max()
        bars["donch_lo_20"] = bars["low"].shift(1).rolling(20).min()
        bars["donch_hi_48"] = bars["high"].shift(1).rolling(48).max()
        bars["donch_lo_48"] = bars["low"].shift(1).rolling(48).min()

        # Mean-reversion Z-score (20-bar)
        sma20 = bars["close"].rolling(20).mean()
        std20 = bars["close"].rolling(20).std().replace(0.0, np.nan)
        bars["z20"] = (bars["close"] - sma20) / std20

        # Spread in price units
        pos_spr = bars.loc[bars["spread"] > 0, "spread"]
        med_spr = float(pos_spr.median()) if len(pos_spr) > 0 else 0.0
        spr_pts = bars["spread"].where(bars["spread"] > 0, med_spr).fillna(med_spr)
        bars["spread_px"] = spr_pts * spec.point

        out[tf] = bars
    return out


def simulate_ohlc_trades(
    bars: pd.DataFrame,
    signals: np.ndarray,
    spec: SymbolSpec,
    sl_atr: float = 2.0,
    trail_atr: float = 2.0,
    max_hold_bars: int = 72,
) -> list[tuple[pd.Timestamp, float]]:
    """Simulate non-overlapping OHLC trades causally: signal at bar t -> entry at open[t+1]."""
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
        best_px = entry_px

        exit_idx = min(entry_idx + max_hold_bars - 1, n - 1)
        exit_px = float(closes[exit_idx])

        for k in range(entry_idx, exit_idx + 1):
            hi = float(highs[k])
            lo = float(lows[k])

            if sig > 0 and lo <= sl_px:
                exit_idx = k
                exit_px = sl_px
                break
            if sig < 0 and hi >= sl_px:
                exit_idx = k
                exit_px = sl_px
                break

            if sig > 0:
                if hi > best_px:
                    best_px = hi
                cand_sl = best_px - trail_atr * atr
                if cand_sl > sl_px:
                    sl_px = cand_sl
            else:
                if lo < best_px:
                    best_px = lo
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
        t = exit_idx + 1

    return trades


def split_ohlc_trades(trades: list[tuple[pd.Timestamp, float]]) -> dict[str, TradeMetrics]:
    """Bucket trades into IS, VALID, HOLDOUT by entry timestamp."""
    buckets: dict[str, list[float]] = {s: [] for s in SPLITS}
    for ts, r_val in trades:
        if ts < IS_END:
            buckets["IS"].append(r_val)
        elif ts < VALID_END:
            buckets["VALID"].append(r_val)
        else:
            buckets["HOLDOUT"].append(r_val)
    return {s: compute_metrics(buckets[s]) for s in SPLITS}


def run_part_b(spec: SymbolSpec) -> tuple[dict, list[dict]]:
    """Run Part B Spectral Entropy & Vol-of-Vol conditioning on 5-year XAUUSD H1 & H4."""
    bars_map = load_5y_xau_bars(spec)
    meta: dict = {}
    rows: list[dict] = []

    for tf in ("H1", "H4"):
        bars = bars_map[tf]
        is_mask = bars.index < IS_END
        ent_is_p25 = float(bars.loc[is_mask, "spec_ent_64"].quantile(0.25))
        ent_is_p50 = float(bars.loc[is_mask, "spec_ent_64"].quantile(0.50))
        vov_is_p50 = float(bars.loc[is_mask, "vov"].quantile(0.50))

        meta[tf] = {
            "n_bars": len(bars),
            "start": str(bars.index.min()),
            "end": str(bars.index.max()),
            "ent_is_p25": ent_is_p25,
            "ent_is_p50": ent_is_p50,
            "vov_is_p50": vov_is_p50,
            "med_spread_px": float(bars["spread_px"].median()),
        }

        low_ent = (bars["spec_ent_64"] < ent_is_p25).to_numpy()
        low_vov = (bars["vov"] < vov_is_p50).to_numpy()
        high_vov = (bars["vov"] >= vov_is_p50).to_numpy()

        raw_d20 = np.where(
            bars["close"] > bars["donch_hi_20"],
            1,
            np.where(bars["close"] < bars["donch_lo_20"], -1, 0),
        )
        raw_d48 = np.where(
            bars["close"] > bars["donch_hi_48"],
            1,
            np.where(bars["close"] < bars["donch_lo_48"], -1, 0),
        )
        # Mean-reversion: fade 20-bar Z-score extremes (|z20| > 1.5)
        raw_mr = np.where(
            bars["z20"] < -1.5,
            1,
            np.where(bars["z20"] > 1.5, -1, 0),
        )

        max_hold = 72 if tf == "H1" else 36  # 72h on H1, 144h on H4

        configs = [
            ("Donch20 (All)", raw_d20),
            ("Donch48 (All)", raw_d48),
            ("MR |z20|>1.5 (All)", raw_mr),
            ("LowEnt(<p25) + Donch20", np.where(low_ent, raw_d20, 0)),
            ("LowEnt(<p25) + Donch48", np.where(low_ent, raw_d48, 0)),
            ("LowEnt(<p25) + MR(|z20|>1.5)", np.where(low_ent, raw_mr, 0)),
            ("LowEnt + LowVoV + Donch20", np.where(low_ent & low_vov, raw_d20, 0)),
            ("LowEnt + HighVoV + Donch20", np.where(low_ent & high_vov, raw_d20, 0)),
            ("LowEnt + LowVoV + Donch48", np.where(low_ent & low_vov, raw_d48, 0)),
            ("LowEnt + HighVoV + Donch48", np.where(low_ent & high_vov, raw_d48, 0)),
            ("LowEnt + LowVoV + MR", np.where(low_ent & low_vov, raw_mr, 0)),
            ("LowEnt + HighVoV + MR", np.where(low_ent & high_vov, raw_mr, 0)),
        ]

        for name, sigs in configs:
            trades = simulate_ohlc_trades(
                bars, sigs, spec, sl_atr=2.0, trail_atr=2.0, max_hold_bars=max_hold
            )
            rows.append(
                {
                    "tf": tf,
                    "setup": name,
                    "metrics": split_ohlc_trades(trades),
                }
            )

    return meta, rows


# ---------------------------------------------------------------------------
# Report Generation
# ---------------------------------------------------------------------------


def build_report(
    spec: SymbolSpec,
    part_a_meta: dict,
    part_a_rows: list[dict],
    part_b_meta: dict,
    part_b_rows: list[dict],
) -> str:
    """Render full markdown report with exact observed numbers."""
    swap_l = compute_daily_swap_px(spec, 1, 2500.0)
    swap_s = compute_daily_swap_px(spec, -1, 2500.0)

    lines: list[str] = [
        "# XAUUSD Tick-Clock Wide-ATR & Spectral Entropy / Vol-of-Vol Report",
        "",
        "## Experimental Setup & Cost Model",
        f"- **Symbol:** `XAUUSD` (`point={spec.point}`, `contract_size={spec.contract_size}`, "
        f"`swap_long={swap_l:+.4f} px/night`, `swap_short={swap_s:+.4f} px/night`)",
        f"- **Slippage:** `+{SLIP_FRAC * 100:.0f}%` of entry spread",
        "- **Part A:** Reconciled MT5 ticks via `load_reconciled_ticks` -> Tick-Clock Bars "
        "(`2,000` & `5,000` ticks/bar, breaking on `>60s` rollover gaps), "
        "`60% IS / 20% VALID / 20% HOLDOUT`, executed on actual `ask`/`bid` quotes "
        "(`SL = 2.0 ATR_tick`, `Trail = 2.0 ATR_tick`, `MaxHold = 48 bars`).",
        "- **Part B:** 5-Year `XAUUSD` (`H1` & `H4`, resampled from `XAUUSD_M1.csv`), "
        "`IS (<2024-01-01)`, `VALID (2024-01-01..2025-06-30)`, `HOLDOUT (>=2025-07-01)`, "
        "thresholds fit strictly on `IS` "
        "(`SL = 2.0 ATR14`, `Trail = 2.0 ATR14`, `MaxHold = 72b H1 / 36b H4`).",
        "",
        "---",
        "",
        "## Part A — Tick-Clock Wide-ATR on Real MT5 Ticks",
        f"- **Reconciled Ticks:** `{part_a_meta['total_ticks']:,}` ticks "
        f"(`{part_a_meta['min_dt']}` to `{part_a_meta['max_dt']}`), "
        f"median tick spread = `${part_a_meta['med_spread']:.4f}`",
    ]

    for bsz, st in part_a_meta["bar_stats"].items():
        sc = st["split_counts"]
        lines.append(
            f"- **{bsz:,} ticks/bar:** `{st['n_bars']:,}` bars across `{st['n_segs']}` "
            f"contiguous segments (IS `{sc['IS']}`, VALID `{sc['VALID']}`, "
            f"HOLDOUT `{sc['HOLDOUT']}`), median bar duration = `{st['med_dur_s']:.1f}s`, "
            f"median `ATR_tick` = `${st['med_atr']:.2f}`"
        )

    hdr_a = (
        "| Bar Size | Setup | IS N | IS WR | IS PF | IS ExpR | IS MaxDD | "
        "VALID N | VALID ExpR | VALID PF | HOLD N | HOLD ExpR | HOLD PF | HOLD t | HOLD p |"
    )
    sep_a = (
        "|---:|---|---:|---:|---:|---:|---:|"
        "---:|---:|---:|---:|---:|---:|---:|---:|"
    )
    lines.extend(["", hdr_a, sep_a])

    for r in part_a_rows:
        m_is = r["metrics"]["IS"]
        m_va = r["metrics"]["VALID"]
        m_ho = r["metrics"]["HOLDOUT"]
        lines.append(
            f"| {r['bar_size']:,} | {r['setup']} | "
            f"{m_is.n} | {m_is.win_rate * 100:.1f}% | {fmt_pf(m_is.pf)} | "
            f"{m_is.net_expr:+.3f} | {m_is.max_dd:.2f} | "
            f"{m_va.n} | {m_va.net_expr:+.3f} | {fmt_pf(m_va.pf)} | "
            f"{m_ho.n} | {m_ho.net_expr:+.3f} | {fmt_pf(m_ho.pf)} | "
            f"{m_ho.t_stat:+.2f} | {m_ho.p_value:.4f} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## Part B — Spectral Entropy & Vol-of-Vol Conditioning (5-Year XAUUSD H1 & H4)",
        ]
    )

    for tf, st in part_b_meta.items():
        lines.append(
            f"- **{tf}:** `{st['n_bars']:,}` bars (`{st['start']}` to `{st['end']}`), "
            f"median spread = `${st['med_spread_px']:.2f}`, "
            f"`IS_p25(SpecEnt64) = {st['ent_is_p25']:.4f}`, "
            f"`IS_p50(SpecEnt64) = {st['ent_is_p50']:.4f}`, "
            f"`IS_p50(VoV) = {st['vov_is_p50']:.4f}`"
        )

    hdr_b = (
        "| TF | Setup | IS N | IS WR | IS PF | IS ExpR | IS MaxDD | "
        "VALID N | VALID ExpR | VALID PF | HOLD N | HOLD ExpR | HOLD PF | HOLD t | HOLD p |"
    )
    sep_b = (
        "|---|---|---:|---:|---:|---:|---:|"
        "---:|---:|---:|---:|---:|---:|---:|---:|"
    )
    lines.extend(["", hdr_b, sep_b])

    for r in part_b_rows:
        m_is = r["metrics"]["IS"]
        m_va = r["metrics"]["VALID"]
        m_ho = r["metrics"]["HOLDOUT"]
        lines.append(
            f"| {r['tf']} | {r['setup']} | "
            f"{m_is.n} | {m_is.win_rate * 100:.1f}% | {fmt_pf(m_is.pf)} | "
            f"{m_is.net_expr:+.3f} | {m_is.max_dd:.2f} | "
            f"{m_va.n} | {m_va.net_expr:+.3f} | {fmt_pf(m_va.pf)} | "
            f"{m_ho.n} | {m_ho.net_expr:+.3f} | {fmt_pf(m_ho.pf)} | "
            f"{m_ho.t_stat:+.2f} | {m_ho.p_value:.4f} |"
        )

    all_pos_b = [
        r
        for r in part_b_rows
        if r["metrics"]["IS"].net_expr > 0
        and r["metrics"]["VALID"].net_expr > 0
        and r["metrics"]["HOLDOUT"].net_expr > 0
    ]
    all_pos_a = [
        r
        for r in part_a_rows
        if r["metrics"]["IS"].net_expr > 0
        and r["metrics"]["VALID"].net_expr > 0
        and r["metrics"]["HOLDOUT"].net_expr > 0
    ]

    n_b2000 = part_a_meta["bar_stats"][2000]["n_bars"]
    n_b5000 = part_a_meta["bar_stats"][5000]["n_bars"]

    lines.extend(
        [
            "",
            "---",
            "",
            "## Diagnosis",
            f"- **Part A (Tick-Clock Wide-ATR):** `{len(all_pos_a)}/{len(part_a_rows)}` "
            "configurations achieved positive `Net ExpR` across all three splits "
            f"(IS, VALID, HOLDOUT) on 1 week of reconciled ticks "
            f"(`{part_a_meta['total_ticks']:,}` ticks). Because `2,000` and `5,000` "
            f"tick-clock bars yield only `{n_b2000}` and `{n_b5000}` total bars over "
            "7 calendar days, OOS sample sizes (VALID/HOLDOUT) are small and sensitive "
            "to single-week regime swings.",
            f"- **Part B (Spectral Entropy & Vol-of-Vol on 5Y H1/H4):** "
            f"`{len(all_pos_b)}/{len(part_b_rows)}` configurations achieved positive "
            "`Net ExpR` across all three splits (IS, VALID, HOLDOUT). Low Shannon "
            "Spectral Entropy (`< IS_p25`) isolates periods where the 64-bar return "
            "spectrum deviates from white noise toward structured/periodic/trending "
            "dynamics, while Vol-of-Vol (`VoV`) separates stable low-entropy regimes "
            "from regime-transition bursts.",
            "",
            "## Next Methodology / Hypothesis",
            "- **Hypothesis 1 (Tick-Clock Sample Extension):** Accumulate at least 1–3 "
            "months of MT5 tick Parquet data so `2,000`-tick and `5,000`-tick bars "
            "yield `>1,000` OOS trades before drawing statistical conclusions on "
            "tick-clock Donchian/Momentum.",
            "- **Hypothesis 2 (Spectral Band-Power Ratio & Cross-Asset Confirmation):** "
            "Instead of total Shannon Spectral Entropy alone, test the **Low-Frequency "
            "Power Ratio** (power in periods `>= 16 bars` / total power) plus **VoV** "
            "conditioning across `XAUUSD`, `EURUSD`, and `USA100` to separate trending "
            "low-entropy regimes from mean-reverting periodic oscillations.",
            "",
        ]
    )

    return "\n".join(lines)


def main() -> None:
    """Run Part A and Part B and save report."""
    spec = load_spec("XAUUSD")
    part_a_meta, part_a_rows = run_part_a(spec)
    part_b_meta, part_b_rows = run_part_b(spec)

    report = build_report(spec, part_a_meta, part_a_rows, part_b_meta, part_b_rows)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report, encoding="utf-8")
    print(f"Saved report to {REPORT_PATH}")
    print(report)


if __name__ == "__main__":
    main()
