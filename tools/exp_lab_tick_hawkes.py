#!/usr/bin/env python3
"""Lab Tick & Hawkes Microstructure Experiments (Tests 2A, 2B, 2C).

Reads real MT5 tick Parquet data from data/lake/ticks/**/*.parquet for XAUUSD and GER40.
Uses strict chronological per-symbol split by hours:
  - First 60% of hours = IS
  - Next 20% of hours  = VALID
  - Last 20% of hours  = HOLDOUT

All thresholds/quantiles are fit strictly on IS and evaluated on IS, VALID, HOLDOUT.
Net expectancy is evaluated against actual observed median tick spread (ask - bid).
Outputs report to reports/lab_tick_hawkes.md.
"""

from __future__ import annotations

import datetime as dt
import math
from pathlib import Path

import duckdb
import numpy as np
import polars as pl
from scipy import stats

TICKS_GLOB = "data/lake/ticks/**/*.parquet"
REPORT_PATH = Path("reports/lab_tick_hawkes.md")
ROLLOVER_GAP_MS = 60_000

SYMBOLS = ("XAUUSD", "GER40")
TICK_BAR_SIZES = {"XAUUSD": 500, "GER40": 200}
EXCLUDED_HOURS = {
    "XAUUSD": {23},
    "GER40": {3, 4, 5, 6, 7, 8},
}
SPLITS = ("IS", "VALID", "HOLDOUT")


def load_symbol_ticks(con: duckdb.DuckDBPyConnection, symbol: str) -> pl.DataFrame:
    """Load and chronologically sort valid ticks for a symbol."""
    arrow_tbl = con.execute(
        f"""
        SELECT
            CAST(source_date AS VARCHAR) AS source_date,
            batch_row_number,
            time_msc,
            bid,
            ask
        FROM read_parquet('{TICKS_GLOB}', hive_partitioning=true)
        WHERE symbol = ?
          AND bid IS NOT NULL
          AND ask IS NOT NULL
          AND bid > 0
          AND ask > 0
          AND ask >= bid
        """,
        [symbol],
    ).to_arrow_table()
    df = pl.from_arrow(arrow_tbl).sort(["time_msc", "batch_row_number"])
    return df.with_columns(
        [
            ((pl.col("bid") + pl.col("ask")) / 2.0).alias("mid"),
            (pl.col("ask") - pl.col("bid")).alias("spread"),
            (pl.col("time_msc") // 3_600_000).alias("hour_id"),
            (pl.col("time_msc") // 60_000).alias("min_id"),
        ]
    )


def assign_hour_splits(df: pl.DataFrame) -> tuple[pl.DataFrame, dict[str, set[int]], dict]:
    """Split unique hours chronologically into 60% IS, 20% VALID, 20% HOLDOUT."""
    hours = sorted(df.get_column("hour_id").unique().to_list())
    n_h = len(hours)
    n_is = int(round(0.60 * n_h))
    n_val = int(round(0.20 * n_h))
    is_hours = set(hours[:n_is])
    val_hours = set(hours[n_is : n_is + n_val])
    hold_hours = set(hours[n_is + n_val :])

    split_map = {"IS": is_hours, "VALID": val_hours, "HOLDOUT": hold_hours}

    df = df.with_columns(
        pl.when(pl.col("hour_id").is_in(list(is_hours)))
        .then(pl.lit("IS"))
        .when(pl.col("hour_id").is_in(list(val_hours)))
        .then(pl.lit("VALID"))
        .otherwise(pl.lit("HOLDOUT"))
        .alias("split")
    )

    def _fmt_h(h_id: int) -> str:
        return dt.datetime.fromtimestamp(h_id * 3600, tz=dt.UTC).strftime("%Y-%m-%d %H:%M")

    meta = {
        "n_hours": n_h,
        "is_hours": len(is_hours),
        "valid_hours": len(val_hours),
        "holdout_hours": len(hold_hours),
        "is_range": (_fmt_h(min(is_hours)), _fmt_h(max(is_hours) + 1)),
        "valid_range": (_fmt_h(min(val_hours)), _fmt_h(max(val_hours) + 1)),
        "holdout_range": (_fmt_h(min(hold_hours)), _fmt_h(max(hold_hours) + 1)),
    }
    return df, split_map, meta


def compute_distribution_stats(
    rets: np.ndarray,
    is_contiguous_prev: np.ndarray,
) -> dict[str, float | int]:
    """Compute skew, excess kurtosis, lag-1 autocorrelation, and VR(4) on contiguous returns."""
    n = len(rets)
    if n < 20:
        return {
            "n": n,
            "mean": float("nan"),
            "std": float("nan"),
            "skew": float("nan"),
            "kurt": float("nan"),
            "rho1": float("nan"),
            "vr4": float("nan"),
        }

    skew = float(stats.skew(rets, bias=False))
    kurt = float(stats.kurtosis(rets, fisher=True, bias=False))
    mean_r = float(np.mean(rets))
    std_r = float(np.std(rets, ddof=1))

    # Lag-1 autocorrelation only across contiguous bar pairs
    mask1 = is_contiguous_prev[1:]
    r0 = rets[:-1][mask1]
    r1 = rets[1:][mask1]
    rho1 = float(np.corrcoef(r0, r1)[0, 1]) if len(r0) > 10 else float("nan")

    # Variance Ratio VR(4): Var(4-bar return) / (4 * Var(1-bar return))
    # Only include 4-bar windows where bars t-2, t-1, t are all contiguous to their predecessors
    if n >= 4:
        mask4 = is_contiguous_prev[3:] & is_contiguous_prev[2:-1] & is_contiguous_prev[1:-2]
        r4 = rets[3:] + rets[2:-1] + rets[1:-2] + rets[:-3]
        r4_valid = r4[mask4]
        var1 = float(np.var(rets, ddof=1))
        var4 = float(np.var(r4_valid, ddof=1)) if len(r4_valid) > 10 else float("nan")
        vr4 = float(var4 / (4.0 * var1)) if var1 > 0 and not math.isnan(var4) else float("nan")
    else:
        vr4 = float("nan")

    return {
        "n": n,
        "mean": mean_r,
        "std": std_r,
        "skew": skew,
        "kurt": kurt,
        "rho1": rho1,
        "vr4": vr4,
    }


def run_test_2a(df: pl.DataFrame, symbol: str) -> dict:
    """Test 2A: Event-time Tick-Clock vs 1-Minute Wall-Clock return distributions."""
    bar_size = TICK_BAR_SIZES[symbol]
    time_msc = df.get_column("time_msc").to_numpy()
    mid = df.get_column("mid").to_numpy()
    splits = df.get_column("split").to_numpy()

    # Segment on rollover gaps > 60s
    gaps = np.diff(time_msc, prepend=time_msc[0])
    seg_ids = np.cumsum(gaps > ROLLOVER_GAP_MS)

    # Build fixed-count tick bars within each contiguous segment
    tick_bar_close = []
    tick_bar_split = []
    tick_bar_contig = []
    tick_bar_dur_s = []

    _, seg_starts, seg_counts = np.unique(seg_ids, return_index=True, return_counts=True)
    for start_idx, count in zip(seg_starts, seg_counts, strict=True):
        n_bars = count // bar_size
        if n_bars == 0:
            continue
        end_idx = start_idx + n_bars * bar_size
        seg_mid = mid[start_idx:end_idx].reshape(n_bars, bar_size)
        seg_t = time_msc[start_idx:end_idx].reshape(n_bars, bar_size)
        seg_s = splits[start_idx:end_idx].reshape(n_bars, bar_size)

        tick_bar_close.append(seg_mid[:, -1])
        tick_bar_split.append(seg_s[:, -1])
        tick_bar_dur_s.append((seg_t[:, -1] - seg_t[:, 0]) / 1000.0)
        contig = np.ones(n_bars, dtype=bool)
        contig[0] = False  # first bar of segment is not contiguous with previous segment
        tick_bar_contig.append(contig)

    tb_close = np.concatenate(tick_bar_close)
    tb_split = np.concatenate(tick_bar_split)
    tb_contig = np.concatenate(tick_bar_contig)
    tb_dur_s = np.concatenate(tick_bar_dur_s)

    tb_ret = np.zeros_like(tb_close)
    tb_ret[1:] = np.log(tb_close[1:] / tb_close[:-1])

    # Keep only valid returns (where bar i is contiguous with bar i-1)
    tick_results: dict[str, dict] = {}
    for sp in SPLITS:
        mask = (tb_split == sp) & tb_contig
        # For lag-1 and VR4 inside split, we pass contiguous flag among selected split bars
        idx = np.where(mask)[0]
        if len(idx) > 1:
            idx_contig = np.zeros(len(idx), dtype=bool)
            idx_contig[1:] = (idx[1:] - idx[:-1] == 1) & tb_contig[idx[1:]]
            st = compute_distribution_stats(tb_ret[idx], idx_contig)
            st["med_dur_s"] = float(np.median(tb_dur_s[idx]))
        else:
            st = compute_distribution_stats(np.array([]), np.array([], dtype=bool))
            st["med_dur_s"] = float("nan")
        tick_results[sp] = st

    # 1-Minute Wall-Clock Bars
    m1 = (
        df.group_by("min_id", maintain_order=True)
        .agg(
            [
                pl.col("mid").last().alias("close_mid"),
                pl.col("split").last().alias("split"),
            ]
        )
        .sort("min_id")
    )
    m1_id = m1.get_column("min_id").to_numpy()
    m1_close = m1.get_column("close_mid").to_numpy()
    m1_split = m1.get_column("split").to_numpy()

    m1_contig = np.zeros(len(m1_id), dtype=bool)
    m1_contig[1:] = (m1_id[1:] - m1_id[:-1]) == 1
    m1_ret = np.zeros_like(m1_close)
    m1_ret[1:] = np.log(m1_close[1:] / m1_close[:-1])

    wall_results: dict[str, dict] = {}
    for sp in SPLITS:
        mask = (m1_split == sp) & m1_contig
        idx = np.where(mask)[0]
        if len(idx) > 1:
            idx_contig = np.zeros(len(idx), dtype=bool)
            idx_contig[1:] = (idx[1:] - idx[:-1] == 1) & m1_contig[idx[1:]]
            st = compute_distribution_stats(m1_ret[idx], idx_contig)
            st["med_dur_s"] = 60.0
        else:
            st = compute_distribution_stats(np.array([]), np.array([], dtype=bool))
            st["med_dur_s"] = 60.0
        wall_results[sp] = st

    return {
        "bar_size": bar_size,
        "tick_clock": tick_results,
        "wall_clock": wall_results,
    }


def _eval_directional_array(gross_follow: np.ndarray, spread: float) -> dict:
    """Evaluate follow vs fade gross/net expectancy and t-stats."""
    n = len(gross_follow)
    if n < 5:
        return {
            "n": n,
            "follow_gross": float("nan"),
            "fade_gross": float("nan"),
            "follow_net": float("nan"),
            "fade_net": float("nan"),
            "t_follow_gross": float("nan"),
            "t_follow_net": float("nan"),
            "t_fade_net": float("nan"),
            "follow_wr": float("nan"),
            "fade_wr": float("nan"),
        }
    fg_mean = float(np.mean(gross_follow))
    std = float(np.std(gross_follow, ddof=1))
    se = std / math.sqrt(n) if std > 0 else float("nan")
    follow_net = fg_mean - spread
    fade_net = -fg_mean - spread
    return {
        "n": n,
        "follow_gross": fg_mean,
        "fade_gross": -fg_mean,
        "follow_net": follow_net,
        "fade_net": fade_net,
        "t_follow_gross": fg_mean / se if se > 0 else float("nan"),
        "t_follow_net": follow_net / se if se > 0 else float("nan"),
        "t_fade_net": fade_net / se if se > 0 else float("nan"),
        "follow_wr": float(np.mean(gross_follow > 0)),
        "fade_wr": float(np.mean(gross_follow < 0)),
    }


def run_test_2b(df: pl.DataFrame, symbol: str, med_spread: float) -> dict:
    """Test 2B: Liquidity Absorption Anomaly (Tick Burst + Pinned Price) on 1m active windows."""
    excl = sorted(EXCLUDED_HOURS[symbol])

    m1_all = (
        df.group_by("min_id", maintain_order=True)
        .agg(
            [
                pl.len().alias("tick_count"),
                pl.col("mid").first().alias("mid_start"),
                pl.col("mid").last().alias("mid_end"),
                pl.col("split").last().alias("split"),
            ]
        )
        .sort("min_id")
        .with_columns(
            [
                ((pl.col("min_id") // 60) % 24).alias("tod_hour"),
                (pl.col("mid_end") - pl.col("mid_start")).alias("micro_move"),
                (pl.col("mid_end") - pl.col("mid_start")).abs().alias("abs_move"),
            ]
        )
        .with_columns(
            (pl.col("tick_count") / (pl.col("abs_move") + 0.01)).alias("absorption")
        )
    )

    # Map min_id -> mid_end for exact +1m and +5m forward lookup
    fwd_map = m1_all.select(["min_id", "mid_end"])
    m1_with_fwd = (
        m1_all.join(
            fwd_map.select(
                [(pl.col("min_id") - 1).alias("min_id"), pl.col("mid_end").alias("mid_end_1m")]
            ),
            on="min_id",
            how="left",
        )
        .join(
            fwd_map.select(
                [(pl.col("min_id") - 5).alias("min_id"), pl.col("mid_end").alias("mid_end_5m")]
            ),
            on="min_id",
            how="left",
        )
        .filter(~pl.col("tod_hour").is_in(excl))
    )

    is_active = m1_with_fwd.filter(pl.col("split") == "IS")
    is_p80_ticks = float(is_active.get_column("tick_count").quantile(0.80, interpolation="linear"))
    is_p90_abs = float(is_active.get_column("absorption").quantile(0.90, interpolation="linear"))

    flagged = m1_with_fwd.filter(
        (pl.col("tick_count") > is_p80_ticks) & (pl.col("absorption") > is_p90_abs)
    )

    results: dict[int, dict[str, dict]] = {1: {}, 5: {}}
    zero_move_counts: dict[str, int] = {}

    for sp in SPLITS:
        sp_df = flagged.filter(pl.col("split") == sp)
        zero_move_counts[sp] = int(sp_df.filter(pl.col("micro_move") == 0.0).height)
        nz_df = sp_df.filter(pl.col("micro_move") != 0.0)

        for h, col_name in ((1, "mid_end_1m"), (5, "mid_end_5m")):
            valid_h = nz_df.filter(pl.col(col_name).is_not_null())
            if valid_h.height > 0:
                sign = np.where(valid_h.get_column("micro_move").to_numpy() > 0, 1.0, -1.0)
                fwd_move = (
                    valid_h.get_column(col_name).to_numpy()
                    - valid_h.get_column("mid_end").to_numpy()
                )
                gross_follow = sign * fwd_move
            else:
                gross_follow = np.array([], dtype=float)
            results[h][sp] = _eval_directional_array(gross_follow, med_spread)

    return {
        "is_p80_ticks": is_p80_ticks,
        "is_p90_abs": is_p90_abs,
        "total_active_1m": m1_with_fwd.height,
        "total_signals": flagged.height,
        "zero_move_counts": zero_move_counts,
        "horizons": results,
    }


def _non_overlapping_indices(
    mask: np.ndarray,
    seg_id: np.ndarray,
    cooldown_bins: int,
) -> np.ndarray:
    """Select regime-entry indices separated by at least cooldown_bins within the same segment."""
    selected = []
    last_idx = -cooldown_bins - 1
    last_seg = -1
    n = len(mask)
    for i in range(n):
        if not mask[i]:
            continue
        if seg_id[i] != last_seg or (i - last_idx) >= cooldown_bins:
            # Trigger on regime entry or after cooldown
            is_entry = i == 0 or not mask[i - 1] or seg_id[i] != seg_id[i - 1]
            if is_entry or (i - last_idx) >= cooldown_bins:
                selected.append(i)
                last_idx = i
                last_seg = int(seg_id[i])
    return np.array(selected, dtype=int)


def run_test_2c(df: pl.DataFrame, symbol: str, med_spread: float) -> dict:
    """Test 2C: Hawkes-like 10s intensity transition (Sustained Burst vs Burst -> Cool-down)."""
    excl = EXCLUDED_HOURS[symbol]
    dt_sec = 10.0
    alpha_fast = 1.0 - math.exp(-dt_sec / 30.0)
    alpha_slow = 1.0 - math.exp(-dt_sec / 300.0)

    # Aggregate to 10-second bins
    b10 = (
        df.with_columns((pl.col("time_msc") // 10_000).alias("bin_10s"))
        .group_by("bin_10s", maintain_order=True)
        .agg(
            [
                pl.len().alias("tick_count"),
                pl.col("mid").last().alias("mid_end"),
                pl.col("split").last().alias("split"),
            ]
        )
        .sort("bin_10s")
        .with_columns(((pl.col("bin_10s") // 360) % 24).alias("tod_hour"))
        .filter(~pl.col("tod_hour").is_in(sorted(excl)))
    )

    bin_ids = b10.get_column("bin_10s").to_numpy()
    counts = b10.get_column("tick_count").to_numpy()
    mids = b10.get_column("mid_end").to_numpy()
    b_splits = b10.get_column("split").to_numpy()

    # Build uniform 10s grid within contiguous active segments (gap <= 60s = 6 bins)
    grid_bin = []
    grid_lambda = []
    grid_mid = []
    grid_split = []
    grid_seg = []

    seg_counter = 0
    n_raw = len(bin_ids)
    i = 0
    while i < n_raw:
        # Start a new contiguous segment
        j = i + 1
        while j < n_raw and (bin_ids[j] - bin_ids[j - 1]) <= 6:
            j += 1

        b_start = int(bin_ids[i])
        b_end = int(bin_ids[j - 1])
        length = b_end - b_start + 1

        seg_lam = np.zeros(length, dtype=float)
        seg_mid = np.full(length, np.nan, dtype=float)
        seg_sp = np.empty(length, dtype=object)

        for k in range(i, j):
            pos = int(bin_ids[k]) - b_start
            seg_lam[pos] = float(counts[k])
            seg_mid[pos] = float(mids[k])
            seg_sp[pos] = b_splits[k]

        # Forward-fill mid and split inside contiguous active segment (max gap <= 50s)
        for p in range(1, length):
            if math.isnan(seg_mid[p]):
                seg_mid[p] = seg_mid[p - 1]
                seg_sp[p] = seg_sp[p - 1]

        grid_bin.append(np.arange(b_start, b_end + 1, dtype=np.int64))
        grid_lambda.append(seg_lam)
        grid_mid.append(seg_mid)
        grid_split.append(seg_sp)
        grid_seg.append(np.full(length, seg_counter, dtype=np.int64))

        seg_counter += 1
        i = j

    g_lam = np.concatenate(grid_lambda)
    g_mid = np.concatenate(grid_mid)
    g_split = np.concatenate(grid_split)
    g_seg = np.concatenate(grid_seg)
    n_grid = len(g_lam)

    # Compute causal EMAs per contiguous segment
    lam_fast = np.zeros(n_grid, dtype=float)
    lam_slow = np.zeros(n_grid, dtype=float)
    max_fast_prev60 = np.zeros(n_grid, dtype=float)
    prior_move_30s = np.full(n_grid, np.nan, dtype=float)
    fwd_1m = np.full(n_grid, np.nan, dtype=float)
    fwd_5m = np.full(n_grid, np.nan, dtype=float)

    _, seg_starts, seg_lens = np.unique(g_seg, return_index=True, return_counts=True)
    for s0, slen in zip(seg_starts, seg_lens, strict=True):
        s1 = s0 + slen
        lam_fast[s0] = g_lam[s0]
        lam_slow[s0] = g_lam[s0]
        for p in range(s0 + 1, s1):
            lam_fast[p] = alpha_fast * g_lam[p] + (1.0 - alpha_fast) * lam_fast[p - 1]
            lam_slow[p] = alpha_slow * g_lam[p] + (1.0 - alpha_slow) * lam_slow[p - 1]

        # Rolling max of lam_fast over [t-6, t-1] (past 60s)
        for p in range(s0 + 1, s1):
            w0 = max(s0, p - 6)
            max_fast_prev60[p] = float(np.max(lam_fast[w0:p]))

        # Prior 30s move (3 bins) and forward 1m (6 bins) / 5m (30 bins) moves
        if slen > 3:
            prior_move_30s[s0 + 3 : s1] = g_mid[s0 + 3 : s1] - g_mid[s0 : s1 - 3]
        if slen > 6:
            fwd_1m[s0 : s1 - 6] = g_mid[s0 + 6 : s1] - g_mid[s0 : s1 - 6]
        if slen > 30:
            fwd_5m[s0 : s1 - 30] = g_mid[s0 + 30 : s1] - g_mid[s0 : s1 - 30]

    ratio = lam_fast / (lam_slow + 1e-9)

    # Fit IS thresholds strictly on IS bins
    is_mask = g_split == "IS"
    is_p80_fast = float(np.quantile(lam_fast[is_mask], 0.80))
    is_p80_slow = float(np.quantile(lam_slow[is_mask], 0.80))

    sustained_mask = (lam_fast > is_p80_fast) & (ratio > 1.10)
    cooldown_mask = (max_fast_prev60 > is_p80_fast) & (lam_slow > is_p80_slow) & (ratio < 0.90)

    regimes = {
        "Sustained Burst": sustained_mask,
        "Burst -> Cool-down": cooldown_mask,
    }

    out: dict[str, dict] = {
        "is_p80_fast": is_p80_fast,
        "is_p80_slow": is_p80_slow,
        "n_grid_10s": n_grid,
        "regimes": {},
    }

    for rname, rmask in regimes.items():
        out["regimes"][rname] = {1: {}, 5: {}}
        for h, fwd_arr, cooldown_bins in ((1, fwd_1m, 6), (5, fwd_5m, 30)):
            valid_base = (
                rmask
                & (~np.isnan(prior_move_30s))
                & (prior_move_30s != 0.0)
                & (~np.isnan(fwd_arr))
            )
            for sp in SPLITS:
                sp_mask = valid_base & (g_split == sp)
                idx = _non_overlapping_indices(sp_mask, g_seg, cooldown_bins)
                if len(idx) > 0:
                    sign = np.where(prior_move_30s[idx] > 0, 1.0, -1.0)
                    gross_cont = sign * fwd_arr[idx]
                else:
                    gross_cont = np.array([], dtype=float)
                out["regimes"][rname][h][sp] = _eval_directional_array(gross_cont, med_spread)

    return out


def format_report(all_results: dict[str, dict]) -> str:
    """Render exact observed numbers into reports/lab_tick_hawkes.md."""
    lines: list[str] = [
        "# Lab Report: Tick-Clock, Liquidity Absorption & Hawkes Intensity Regimes",
        "",
        "## 1. Dataset & Chronological Split Summary",
        "",
        "| Symbol | Valid Ticks | Median Spread | Hours (IS / VALID / HOLDOUT) | "
        "IS Window | VALID Window | HOLDOUT Window |",
        "|---|---:|---:|---:|---|---|---|",
    ]

    for sym in SYMBOLS:
        r = all_results[sym]
        m = r["split_meta"]
        lines.append(
            f"| {sym} | {r['n_ticks']:,} | {r['med_spread']:.4f} | "
            f"{m['is_hours']} / {m['valid_hours']} / {m['holdout_hours']} ({m['n_hours']}h) | "
            f"{m['is_range'][0]}..{m['is_range'][1]} | "
            f"{m['valid_range'][0]}..{m['valid_range'][1]} | "
            f"{m['holdout_range'][0]}..{m['holdout_range'][1]} |"
        )

    lines.extend(["", "## 2. Test 2A — Event-Time Tick-Clock vs 1-Minute Wall-Clock Bars", ""])
    for sym in SYMBOLS:
        t2a = all_results[sym]["2a"]
        lines.extend(
            [
                f"### {sym} (`{t2a['bar_size']} ticks/bar` vs `1m Wall-Clock`)",
                "",
                "| Clock | Split | N Returns | Med Dur (s) | Std (log-ret) | "
                "Skew | Excess Kurtosis | Lag-1 `rho1` | `VR(4)` |",
                "|---|---|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for clock_label, key in (("Tick-Clock", "tick_clock"), ("1m Wall-Clock", "wall_clock")):
            for sp in SPLITS:
                s = t2a[key][sp]
                lines.append(
                    f"| {clock_label} | {sp} | {s['n']:,} | {s['med_dur_s']:.1f} | "
                    f"{s['std']:.6f} | {s['skew']:.4f} | {s['kurt']:.4f} | "
                    f"{s['rho1']:.4f} | {s['vr4']:.4f} |"
                )
        lines.append("")

    lines.extend(
        ["## 3. Test 2B — Liquidity Absorption Anomaly (`Tick Burst + Pinned Price`)", ""]
    )
    for sym in SYMBOLS:
        t2b = all_results[sym]["2b"]
        med_sp = all_results[sym]["med_spread"]
        excl_str = ", ".join(f"{h:02d}" for h in sorted(EXCLUDED_HOURS[sym]))
        zm = t2b["zero_move_counts"]
        lines.extend(
            [
                f"### {sym} (Excluded hours: `{excl_str}`, "
                f"`IS_p80_ticks={t2b['is_p80_ticks']:.1f}`, "
                f"`IS_p90_abs={t2b['is_p90_abs']:.2f}`, `med_spread={med_sp:.2f}`)",
                "",
                f"- Active 1m windows: {t2b['total_active_1m']:,}; "
                f"High-Absorption Burst signals: {t2b['total_signals']:,} "
                f"(zero-move `micro_move==0` excluded from directional test: "
                f"IS={zm['IS']}, VALID={zm['VALID']}, HOLDOUT={zm['HOLDOUT']})",
                "",
                "| Horizon | Split | N | Follow Gross | Fade Gross | Follow Net | Fade Net | "
                "t-stat (Gross Follow) | t-stat (Net Follow) | t-stat (Net Fade) | Fade WR |",
                "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for h in (1, 5):
            for sp in SPLITS:
                s = t2b["horizons"][h][sp]
                lines.append(
                    f"| {h}m | {sp} | {s['n']:,} | "
                    f"{s['follow_gross']:+.4f} | {s['fade_gross']:+.4f} | "
                    f"{s['follow_net']:+.4f} | {s['fade_net']:+.4f} | "
                    f"{s['t_follow_gross']:+.2f} | {s['t_follow_net']:+.2f} | "
                    f"{s['t_fade_net']:+.2f} | {s['fade_wr']*100:.1f}% |"
                )
        lines.append("")

    lines.extend(
        [
            "## 4. Test 2C — Hawkes-like Intensity Transition "
            "(`Sustained Burst` vs `Burst -> Cool-down`)",
            "",
            "Evaluated on non-overlapping regime-entry events (cooldown = horizon `1m` or `5m`), "
            "conditioning on non-zero prior 30s micro-move (`mid_t - mid_{t-30s}`).",
            "",
        ]
    )
    for sym in SYMBOLS:
        t2c = all_results[sym]["2c"]
        med_sp = all_results[sym]["med_spread"]
        lines.extend(
            [
                f"### {sym} (`IS_p80_fast={t2c['is_p80_fast']:.2f}`, "
                f"`IS_p80_slow={t2c['is_p80_slow']:.2f}`, `med_spread={med_sp:.2f}`)",
                "",
                "| Regime | Horizon | Split | N (Non-Ovlp) | Cont Gross | Rev Gross | "
                "Cont Net | Rev Net | t-stat (Gross Cont) | t-stat (Net Cont) | "
                "t-stat (Net Rev) | Cont WR |",
                "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for rname in ("Sustained Burst", "Burst -> Cool-down"):
            for h in (1, 5):
                for sp in SPLITS:
                    s = t2c["regimes"][rname][h][sp]
                    lines.append(
                        f"| {rname} | {h}m | {sp} | {s['n']:,} | "
                        f"{s['follow_gross']:+.4f} | {s['fade_gross']:+.4f} | "
                        f"{s['follow_net']:+.4f} | {s['fade_net']:+.4f} | "
                        f"{s['t_follow_gross']:+.2f} | {s['t_follow_net']:+.2f} | "
                        f"{s['t_fade_net']:+.2f} | {s['follow_wr']*100:.1f}% |"
                    )
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    con = duckdb.connect()
    all_results: dict[str, dict] = {}

    for sym in SYMBOLS:
        df = load_symbol_ticks(con, sym)
        df, _, split_meta = assign_hour_splits(df)
        med_spread = float(df.get_column("spread").median())

        res_2a = run_test_2a(df, sym)
        res_2b = run_test_2b(df, sym, med_spread)
        res_2c = run_test_2c(df, sym, med_spread)

        all_results[sym] = {
            "n_ticks": df.height,
            "med_spread": med_spread,
            "split_meta": split_meta,
            "2a": res_2a,
            "2b": res_2b,
            "2c": res_2c,
        }

    report_md = format_report(all_results)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report_md, encoding="utf-8")
    print(report_md)


if __name__ == "__main__":
    main()
