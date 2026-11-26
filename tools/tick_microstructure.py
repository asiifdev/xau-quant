#!/usr/bin/env python3
"""H5 Tick Microstructure Discovery across all symbols/dates in data/lake/ticks/**/*.parquet."""

from __future__ import annotations

import datetime as dt
import glob
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import polars as pl
from scipy import stats

TICKS_GLOB = "data/lake/ticks/**/*.parquet"
REPORT_PATH = Path("reports/tick_microstructure.md")
GRID_SECONDS = [1, 5, 30, 60, 300]
ROLLOVER_GAP_MS = 60_000
COST_SCREEN_SLIP_FRAC = 0.15


def load_symbols(con: duckdb.DuckDBPyConnection) -> list[str]:
    rows = con.execute(
        f"""
        SELECT DISTINCT symbol
        FROM read_parquet('{TICKS_GLOB}', hive_partitioning=true)
        ORDER BY symbol
        """
    ).fetchall()
    return [r[0] for r in rows]


def load_symbol_ticks(con: duckdb.DuckDBPyConnection, symbol: str) -> pl.DataFrame:
    arrow_tbl = con.execute(
        f"""
        SELECT
            symbol,
            CAST(source_date AS VARCHAR) AS source_date,
            source_file,
            batch_row_number,
            time_msc,
            bid,
            ask
        FROM read_parquet('{TICKS_GLOB}', hive_partitioning=true)
        WHERE symbol = ?
        """,
        [symbol],
    ).to_arrow_table()
    return pl.from_arrow(arrow_tbl)


def compute_symbol_summary(df: pl.DataFrame, symbol: str) -> tuple[dict, pl.DataFrame]:
    total_ticks = df.height

    # Non-monotonic count in raw file/batch order
    raw_ordered = df.sort(["source_file", "batch_row_number"])
    non_monotonic = int(
        raw_ordered.select((pl.col("time_msc").diff() < 0).sum()).item() or 0
    )

    # Sort chronologically for quote & microstructure analysis
    sdf = df.sort(["time_msc", "batch_row_number"])

    invalid_px = int(
        sdf.filter(
            pl.col("bid").is_null()
            | pl.col("ask").is_null()
            | (pl.col("bid") <= 0)
            | (pl.col("ask") <= 0)
        ).height
    )
    crossed = int(sdf.filter(pl.col("ask") < pl.col("bid")).height)
    locked = int(sdf.filter(pl.col("ask") == pl.col("bid")).height)

    valid = sdf.filter(
        pl.col("bid").is_not_null()
        & pl.col("ask").is_not_null()
        & (pl.col("bid") > 0)
        & (pl.col("ask") > 0)
        & (pl.col("ask") >= pl.col("bid"))
    ).with_columns(
        [
            (pl.col("ask") - pl.col("bid")).alias("spread"),
            ((pl.col("bid") + pl.col("ask")) / 2.0).alias("mid"),
        ]
    )

    spread_stats = valid.select(
        [
            pl.col("spread").min().alias("min_spread"),
            pl.col("spread").median().alias("med_spread"),
            pl.col("spread").quantile(0.95, interpolation="linear").alias("p95_spread"),
            pl.col("spread").max().alias("max_spread"),
            pl.col("spread").mean().alias("mean_spread"),
        ]
    ).to_dicts()[0]

    dates = sorted(df.get_column("source_date").unique().to_list())
    min_msc = int(sdf.get_column("time_msc").min())
    max_msc = int(sdf.get_column("time_msc").max())
    min_dt = dt.datetime.fromtimestamp(min_msc / 1000.0, tz=dt.UTC)
    max_dt = dt.datetime.fromtimestamp(max_msc / 1000.0, tz=dt.UTC)

    summary = {
        "symbol": symbol,
        "total_ticks": total_ticks,
        "valid_ticks": valid.height,
        "n_dates": len(dates),
        "min_date": dates[0],
        "max_date": dates[-1],
        "min_dt": min_dt.strftime("%Y-%m-%d %H:%M:%S"),
        "max_dt": max_dt.strftime("%Y-%m-%d %H:%M:%S"),
        "min_spread": float(spread_stats["min_spread"]),
        "med_spread": float(spread_stats["med_spread"]),
        "p95_spread": float(spread_stats["p95_spread"]),
        "max_spread": float(spread_stats["max_spread"]),
        "mean_spread": float(spread_stats["mean_spread"]),
        "crossed": crossed,
        "locked": locked,
        "invalid_px": invalid_px,
        "non_monotonic": non_monotonic,
    }
    return summary, valid


def compute_hourly_microstructure(valid: pl.DataFrame) -> pl.DataFrame:
    with_hour = valid.with_columns(
        [
            ((pl.col("time_msc") // 3_600_000) % 24).cast(pl.Int32).alias("hour"),
            (pl.col("time_msc") // 60_000).alias("minute_bucket"),
        ]
    )
    hourly = (
        with_hour.group_by("hour")
        .agg(
            [
                pl.len().alias("ticks"),
                pl.col("minute_bucket").n_unique().alias("active_mins"),
                pl.col("spread").median().alias("med_spread"),
                pl.col("spread").quantile(0.95, interpolation="linear").alias("p95_spread"),
            ]
        )
        .with_columns((pl.col("ticks") / pl.col("active_mins")).alias("ticks_per_min"))
        .sort("hour")
    )
    return hourly


def compute_grid_autocorr(valid: pl.DataFrame, med_spread: float) -> list[dict]:
    t_ms = valid.get_column("time_msc").to_numpy()
    mid = valid.get_column("mid").to_numpy()

    # Segment boundaries where gap > ROLLOVER_GAP_MS
    gaps = np.diff(t_ms, prepend=t_ms[0])
    seg_starts = np.where(gaps > ROLLOVER_GAP_MS)[0]
    bounds = np.concatenate(([0], seg_starts, [len(t_ms)]))

    results = []
    for dt_sec in GRID_SECONDS:
        dt_ms = dt_sec * 1000
        ret_curr_list = []
        ret_prev_list = []

        for i in range(len(bounds) - 1):
            s_idx, e_idx = bounds[i], bounds[i + 1]
            seg_t = t_ms[s_idx:e_idx]
            seg_m = mid[s_idx:e_idx]
            if len(seg_t) < 2:
                continue

            g_start = ((seg_t[0] + dt_ms - 1) // dt_ms) * dt_ms
            g_end = (seg_t[-1] // dt_ms) * dt_ms
            if g_end - g_start < 2 * dt_ms:
                continue

            grid_t = np.arange(g_start, g_end + dt_ms, dt_ms, dtype=np.int64)
            # Last tick at or before each grid timestamp (asof backward)
            idx = np.searchsorted(seg_t, grid_t, side="right") - 1
            grid_mid = seg_m[idx]
            rets = np.diff(grid_mid)
            if len(rets) < 2:
                continue

            ret_prev_list.append(rets[:-1])
            ret_curr_list.append(rets[1:])

        if not ret_curr_list:
            results.append(
                {
                    "dt_sec": dt_sec,
                    "n_pairs": 0,
                    "rho1_ret": np.nan,
                    "t_ret": np.nan,
                    "p_ret": np.nan,
                    "rho1_sign": np.nan,
                    "t_sign": np.nan,
                    "p_sign": np.nan,
                    "rule": "N/A",
                    "n_trades": 0,
                    "gross_exp": np.nan,
                    "med_spread": med_spread,
                    "net_exp": np.nan,
                }
            )
            continue

        r_prev = np.concatenate(ret_prev_list)
        r_curr = np.concatenate(ret_curr_list)
        n = len(r_curr)

        rho1_ret, t_ret, p_ret = _pearson_lag1(r_prev, r_curr)

        s_prev = np.sign(r_prev)
        s_curr = np.sign(r_curr)
        rho1_sign, t_sign, p_sign = _pearson_lag1(s_prev, s_curr)

        # Naive 1-step rule based on sign of rho1_ret
        if np.isnan(rho1_ret) or rho1_ret == 0:
            rule = "FLAT"
            n_trades = 0
            gross_exp = np.nan
            net_exp = np.nan
        else:
            direction = -1.0 if rho1_ret < 0 else 1.0
            rule = "MR" if rho1_ret < 0 else "MOM"
            nonzero = r_prev != 0
            n_trades = int(np.sum(nonzero))
            if n_trades > 0:
                pnl_gross = direction * np.sign(r_prev[nonzero]) * r_curr[nonzero]
                gross_exp = float(np.mean(pnl_gross))
                net_exp = gross_exp - med_spread
            else:
                gross_exp = np.nan
                net_exp = np.nan

        results.append(
            {
                "dt_sec": dt_sec,
                "n_pairs": n,
                "rho1_ret": rho1_ret,
                "t_ret": t_ret,
                "p_ret": p_ret,
                "rho1_sign": rho1_sign,
                "t_sign": t_sign,
                "p_sign": p_sign,
                "rule": rule,
                "n_trades": n_trades,
                "gross_exp": gross_exp,
                "med_spread": med_spread,
                "net_exp": net_exp,
            }
        )
    return results


def _pearson_lag1(x: np.ndarray, y: np.ndarray) -> tuple[float, float, float]:
    n = len(x)
    if n < 3 or np.std(x) == 0 or np.std(y) == 0:
        return np.nan, np.nan, np.nan
    rho = float(np.corrcoef(x, y)[0, 1])
    if abs(rho) >= 1.0:
        return rho, np.inf * np.sign(rho), 0.0
    t_stat = float(rho * np.sqrt((n - 2) / (1.0 - rho * rho)))
    p_val = float(2.0 * stats.t.sf(abs(t_stat), df=n - 2))
    return rho, t_stat, p_val


def compute_precursors_is_oos(valid: pl.DataFrame) -> dict:
    # Build 1-minute bars with segment tracking
    bars = (
        valid.with_columns(
            [
                (pl.col("time_msc") // 60_000).alias("min_idx"),
                (pl.col("time_msc") // 3_600_000).alias("hour_idx"),
            ]
        )
        .group_by("min_idx")
        .agg(
            [
                pl.len().alias("ticks_per_min"),
                pl.col("spread").median().alias("med_spread"),
                pl.col("mid").last().alias("mid_close"),
                pl.col("hour_idx").first().alias("hour_idx"),
            ]
        )
        .sort("min_idx")
    )

    # Forward 1m and 5m realized volatility (require exact consecutive minutes, no gap)
    bars = bars.with_columns(
        [
            pl.col("min_idx").shift(-1).alias("min_idx_p1"),
            pl.col("mid_close").shift(-1).alias("mid_p1"),
            pl.col("min_idx").shift(-5).alias("min_idx_p5"),
            pl.col("mid_close").shift(-5).alias("mid_p5"),
        ]
    ).with_columns(
        [
            pl.when(pl.col("min_idx_p1") == pl.col("min_idx") + 1)
            .then((pl.col("mid_p1") - pl.col("mid_close")).abs())
            .otherwise(None)
            .alias("rv_1m"),
            pl.when(pl.col("min_idx_p5") == pl.col("min_idx") + 5)
            .then((pl.col("mid_p5") - pl.col("mid_close")).abs())
            .otherwise(None)
            .alias("rv_5m"),
        ]
    )

    hours = sorted(bars.get_column("hour_idx").unique().to_list())
    n_hours = len(hours)
    split_idx = max(1, int(0.7 * n_hours))
    is_hours = set(hours[:split_idx])
    oos_hours = set(hours[split_idx:])

    is_df = bars.filter(pl.col("hour_idx").is_in(is_hours))
    oos_df = bars.filter(pl.col("hour_idx").is_in(oos_hours))

    ticks_p90 = float(is_df.get_column("ticks_per_min").quantile(0.90, interpolation="linear"))
    spread_p90 = float(is_df.get_column("med_spread").quantile(0.90, interpolation="linear"))

    tests = []
    for feat_name, col_name, thresh in [
        ("Tick-Burst (ticks/min > IS_p90)", "ticks_per_min", ticks_p90),
        ("Spread-Spike (med_spread > IS_p90)", "med_spread", spread_p90),
    ]:
        for horizon, rv_col in [("1m", "rv_1m"), ("5m", "rv_5m")]:
            sub = oos_df.filter(pl.col(rv_col).is_not_null())
            high = sub.filter(pl.col(col_name) > thresh).get_column(rv_col).to_numpy()
            norm = sub.filter(pl.col(col_name) <= thresh).get_column(rv_col).to_numpy()

            n_high = len(high)
            n_norm = len(norm)
            mean_high = float(np.mean(high)) if n_high > 0 else np.nan
            mean_norm = float(np.mean(norm)) if n_norm > 0 else np.nan
            ratio = (
                mean_high / mean_norm
                if (n_high > 0 and n_norm > 0 and mean_norm > 0)
                else np.nan
            )

            if n_high >= 5 and n_norm >= 5:
                _, t_p = stats.ttest_ind(high, norm, equal_var=False)
                _, mw_p = stats.mannwhitneyu(high, norm, alternative="two-sided")
                t_pval, mw_pval = float(t_p), float(mw_p)
            else:
                t_pval, mw_pval = np.nan, np.nan

            tests.append(
                {
                    "feature": feat_name,
                    "horizon": horizon,
                    "threshold": thresh,
                    "n_high": n_high,
                    "n_norm": n_norm,
                    "mean_high": mean_high,
                    "mean_norm": mean_norm,
                    "ratio": ratio,
                    "t_pval": t_pval,
                    "mw_pval": mw_pval,
                }
            )

    return {
        "n_hours_total": n_hours,
        "n_hours_is": len(is_hours),
        "n_hours_oos": len(oos_hours),
        "n_bars_is": is_df.height,
        "n_bars_oos": oos_df.height,
        "ticks_p90": ticks_p90,
        "spread_p90": spread_p90,
        "tests": tests,
    }


def compute_cost_reality(symbol: str, tick_med: float, tick_p95: float) -> dict:
    m1_path = Path(f"data/{symbol}_M1.csv")
    spec_path = Path(f"data/{symbol}_spec.csv")
    if not m1_path.exists() or not spec_path.exists():
        return {
            "symbol": symbol,
            "has_cost_screen": False,
            "tick_med": tick_med,
            "tick_p95": tick_p95,
        }

    sp = pd.read_csv(spec_path).set_index("key")["value"]
    pt = float(sp["point"])
    m = pd.read_csv(m1_path)
    m["time"] = pd.to_datetime(m["time"], unit="s")
    m = m.drop_duplicates("time").set_index("time").sort_index()
    m = m[m.index >= m.index.max() - pd.Timedelta(days=730)]
    m1_med_spr = float(m["spread"][m["spread"] > 0].median() * pt)
    cs_cost = m1_med_spr * (1.0 + COST_SCREEN_SLIP_FRAC)
    tick_cost_with_slip = tick_med * (1.0 + COST_SCREEN_SLIP_FRAC)

    return {
        "symbol": symbol,
        "has_cost_screen": True,
        "m1_med_spr": m1_med_spr,
        "cs_assumed_cost": cs_cost,
        "tick_med": tick_med,
        "tick_p95": tick_p95,
        "tick_cost_with_slip": tick_cost_with_slip,
        "med_diff_pct": (tick_med - m1_med_spr) / m1_med_spr * 100.0,
        "p95_vs_cs_cost_pct": (tick_p95 - cs_cost) / cs_cost * 100.0,
    }


def _fmt(val: float, decimals: int = 4) -> str:
    if val is None or (isinstance(val, float) and (np.isnan(val) or np.isinf(val))):
        return "N/A"
    return f"{val:.{decimals}f}"


def _fmt_p(val: float) -> str:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return "N/A"
    if val < 1e-4:
        return f"{val:.2e}"
    return f"{val:.4f}"


def format_report(all_results: list[dict]) -> str:
    now_str = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines: list[str] = [
        "# H5 Tick Microstructure Discovery Report",
        "",
        f"Generated: {now_str}",
        f"Source: `{TICKS_GLOB}`",
        "",
    ]

    # 1. Per-symbol summary
    lines.extend(
        [
            "## 1. Per-Symbol Summary",
            "",
            "| Symbol | Total Ticks | Dates | Broker Time Range | Min Spr | Med Spr "
            "| P95 Spr | Max Spr | Crossed | Locked | Non-Mono |",
            "|---|---:|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for res in all_results:
        s = res["summary"]
        date_str = (
            f"{s['n_dates']} ({s['min_date']})"
            if s["min_date"] == s["max_date"]
            else f"{s['n_dates']} ({s['min_date']}..{s['max_date']})"
        )
        lines.append(
            f"| {s['symbol']} | {s['total_ticks']:,} | {date_str} | "
            f"{s['min_dt']}..{s['max_dt']} | "
            f"{s['min_spread']:.4f} | {s['med_spread']:.4f} | "
            f"{s['p95_spread']:.4f} | {s['max_spread']:.4f} | "
            f"{s['crossed']:,} | {s['locked']:,} | {s['non_monotonic']:,} |"
        )
    lines.append("")

    for res in all_results:
        sym = res["summary"]["symbol"]
        lines.append("---")
        lines.append(f"## Symbol: {sym}")
        lines.append("")

        # 2. Hourly/Session Microstructure
        lines.extend(
            [
                f"### 2. Hourly/Session Microstructure ({sym})",
                "",
                "| Broker Hour | Ticks | Active Mins | Ticks/Min | Med Spread | P95 Spread |",
                "|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for row in res["hourly"].iter_rows(named=True):
            lines.append(
                f"| {row['hour']:02d} | {row['ticks']:,} | {row['active_mins']:,} | "
                f"{row['ticks_per_min']:.1f} | {row['med_spread']:.4f} | "
                f"{row['p95_spread']:.4f} |"
            )
        lines.append("")

        # 3. Return & Tick-Rule Autocorrelation
        lines.extend(
            [
                f"### 3. Return & Tick-Rule Autocorrelation ({sym})",
                "",
                "Grid resampling uses forward-fill within active sessions "
                "(excluding >60s gaps). Net expectancy subtracts actual median "
                "tick spread (`1.0x med_spread`) per round-trip.",
                "",
                "| Grid | N Pairs | rho1(ret) | t(ret) | p(ret) | rho1(sign) "
                "| t(sign) | p(sign) | Rule | N Trades | Gross Exp | Med Spr | Net Exp |",
                "|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|",
            ]
        )
        for g in res["autocorr"]:
            lines.append(
                f"| {g['dt_sec']}s | {g['n_pairs']:,} | "
                f"{_fmt(g['rho1_ret'], 5)} | {_fmt(g['t_ret'], 2)} | {_fmt_p(g['p_ret'])} | "
                f"{_fmt(g['rho1_sign'], 5)} | {_fmt(g['t_sign'], 2)} | {_fmt_p(g['p_sign'])} | "
                f"{g['rule']} | {g['n_trades']:,} | "
                f"{_fmt(g['gross_exp'], 5)} | {g['med_spread']:.4f} | {_fmt(g['net_exp'], 5)} |"
            )
        lines.append("")

        # 4. Tick-Burst & Spread-Spike Precursors (Causal IS vs OOS)
        p = res["precursors"]
        lines.extend(
            [
                f"### 4. Tick-Burst & Spread-Spike Precursors — Causal IS vs OOS ({sym})",
                "",
                f"- Chronological split by broker hours: **IS = {p['n_hours_is']}h** "
                f"({p['n_bars_is']:,} 1m bars), **OOS = {p['n_hours_oos']}h** "
                f"({p['n_bars_oos']:,} 1m bars).",
                f"- IS 90th percentile thresholds: `ticks/min > {p['ticks_p90']:.1f}`, "
                f"`med_spread > {p['spread_p90']:.4f}`.",
                "",
                "| Precursor | Horizon | OOS N(High) | OOS N(Norm) | Mean abs(ret) High "
                "| Mean abs(ret) Norm | Ratio (H/N) | Welch t p-val | Mann-Whitney p-val |",
                "|---|---|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for t in p["tests"]:
            lines.append(
                f"| {t['feature']} | {t['horizon']} | {t['n_high']:,} | {t['n_norm']:,} | "
                f"{_fmt(t['mean_high'], 4)} | {_fmt(t['mean_norm'], 4)} | {_fmt(t['ratio'], 2)}x | "
                f"{_fmt_p(t['t_pval'])} | {_fmt_p(t['mw_pval'])} |"
            )
        lines.append("")

        # 5. Execution Cost Reality Check
        c = res["cost_reality"]
        lines.extend([f"### 5. Execution Cost Reality Check ({sym})", ""])
        if c["has_cost_screen"]:
            lines.extend(
                [
                    "| Metric | Value | Notes |",
                    "|---|---:|---|",
                    f"| `cost_screen.py` M1 median spread | {c['m1_med_spr']:.4f} "
                    "| Last 730d M1 CSV |",
                    f"| `cost_screen.py` total cost (`1.15x` M1 spr) | {c['cs_assumed_cost']:.4f} "
                    f"| `SLIP_FRAC = {COST_SCREEN_SLIP_FRAC}` |",
                    f"| Observed tick median spread | {c['tick_med']:.4f} "
                    f"| `{c['med_diff_pct']:+.1f}%` vs M1 median |",
                    f"| Observed tick p95 spread | {c['tick_p95']:.4f} "
                    f"| `{c['p95_vs_cs_cost_pct']:+.1f}%` vs `cost_screen` total |",
                    f"| Tick median + 15% slip | {c['tick_cost_with_slip']:.4f} "
                    "| Equivalent `1.15x` tick spread |",
                ]
            )
        else:
            lines.append(
                f"- `data/{sym}_M1.csv` or `data/{sym}_spec.csv` not found. "
                f"Observed tick median spread = {c['tick_med']:.4f}, "
                f"p95 spread = {c['tick_p95']:.4f}."
            )
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    parquet_files = glob.glob(TICKS_GLOB, recursive=True)
    if not parquet_files:
        raise SystemExit(f"No parquet files found matching {TICKS_GLOB}")

    con = duckdb.connect()
    symbols = load_symbols(con)
    all_results = []

    for sym in symbols:
        df = load_symbol_ticks(con, sym)
        summary, valid = compute_symbol_summary(df, sym)
        hourly = compute_hourly_microstructure(valid)
        autocorr = compute_grid_autocorr(valid, summary["med_spread"])
        precursors = compute_precursors_is_oos(valid)
        cost_reality = compute_cost_reality(sym, summary["med_spread"], summary["p95_spread"])
        all_results.append(
            {
                "summary": summary,
                "hourly": hourly,
                "autocorr": autocorr,
                "precursors": precursors,
                "cost_reality": cost_reality,
            }
        )

    report = format_report(all_results)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report, encoding="utf-8")
    print(report)
    print(f"\n[Saved report to {REPORT_PATH}]")


if __name__ == "__main__":
    main()
