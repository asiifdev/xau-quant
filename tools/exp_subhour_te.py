#!/usr/bin/env python3
"""
EXP-SUBHOUR-TE: Symbolic Transfer Entropy (M5 & M1) and Conditional OOS Evaluation.

Symbols: XAUUSD, XAGUSD, EURUSD, USDJPY, GBPJPY, GER40, USA100, USA500, BTCUSD, ETHUSD
Splits:
  - IS:      < 2024-01-01
  - VALID:   2024-01-01 .. 2025-06-30
  - HOLDOUT: >= 2025-07-01

Outputs:
  - reports/exp_subhour_te.md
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
REPORT_PATH = ROOT / "reports" / "exp_subhour_te.md"

SYMBOLS = [
    "XAUUSD",
    "XAGUSD",
    "EURUSD",
    "USDJPY",
    "GBPJPY",
    "GER40",
    "USA100",
    "USA500",
    "BTCUSD",
    "ETHUSD",
]

IS_END = int(pd.Timestamp("2024-01-01").timestamp())
VALID_END = int(pd.Timestamp("2025-07-01").timestamp())

SLIP_FRAC = 0.15
N_PERM = 5000
TOP_K = 12
BONF_ALPHA = 0.05 / (len(SYMBOLS) * (len(SYMBOLS) - 1))
STATE_LABELS = {0: "Down(0)", 1: "Flat(1)", 2: "Up(2)"}


@dataclass
class BarData:
    time: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    spread_px: np.ndarray
    is_cont: np.ndarray
    ret: np.ndarray
    atr14_prev: np.ndarray
    state: np.ndarray
    q33: float
    q67: float


def _build_bar_data(
    t: np.ndarray,
    o: np.ndarray,
    h: np.ndarray,
    low: np.ndarray,
    c: np.ndarray,
    spr_px: np.ndarray,
    dt: int,
) -> BarData:
    n = len(t)
    is_cont = np.zeros(n, dtype=bool)
    is_cont[1:] = (t[1:] - t[:-1]) == dt

    ret = np.full(n, np.nan, dtype=np.float64)
    if n > 1:
        ret_vals = np.full(n - 1, np.nan, dtype=np.float64)
        mask_r = is_cont[1:] & (c[:-1] > 0) & (c[1:] > 0)
        ret_vals[mask_r] = np.log(c[1:][mask_r] / c[:-1][mask_r])
        ret[1:] = ret_vals

    tr = h - low
    if n > 1:
        tr_cont = np.maximum(
            h[1:] - low[1:],
            np.maximum(np.abs(h[1:] - c[:-1]), np.abs(low[1:] - c[:-1])),
        )
        tr[1:] = np.where(is_cont[1:], tr_cont, h[1:] - low[1:])

    atr14 = pd.Series(tr).rolling(14, min_periods=14).mean().to_numpy()
    atr14_prev = np.empty(n, dtype=np.float64)
    atr14_prev[0] = np.nan
    atr14_prev[1:] = atr14[:-1]

    # Discretize returns strictly using IS terciles
    is_mask = (t < IS_END) & np.isfinite(ret)
    q33, q67 = np.quantile(ret[is_mask], [1.0 / 3.0, 2.0 / 3.0])

    state = np.full(n, -1, dtype=np.int8)
    fin = np.isfinite(ret)
    state[fin] = 1
    state[fin & (ret <= q33)] = 0
    state[fin & (ret > q67)] = 2

    # Fallback for zero/negative spread using IS median positive spread
    is_pos_spr = (t < IS_END) & (spr_px > 0) & np.isfinite(spr_px)
    med_spr = float(np.median(spr_px[is_pos_spr]))
    spr_clean = np.where((spr_px > 0) & np.isfinite(spr_px), spr_px, med_spr)

    return BarData(
        time=t,
        open=o,
        high=h,
        low=low,
        close=c,
        spread_px=spr_clean,
        is_cont=is_cont,
        ret=ret,
        atr14_prev=atr14_prev,
        state=state,
        q33=float(q33),
        q67=float(q67),
    )


def load_symbol(sym: str) -> tuple[BarData, BarData]:
    spec = pd.read_csv(DATA_DIR / f"{sym}_spec.csv").set_index("key")["value"]
    pt = float(spec["point"])

    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "spread"],
    )
    df = df.drop_duplicates("time").sort_values("time").reset_index(drop=True)

    t1 = df["time"].to_numpy(dtype=np.int64)
    o1 = df["open"].to_numpy(dtype=np.float64)
    h1 = df["high"].to_numpy(dtype=np.float64)
    l1 = df["low"].to_numpy(dtype=np.float64)
    c1 = df["close"].to_numpy(dtype=np.float64)
    s1 = df["spread"].to_numpy(dtype=np.float64) * pt
    m1_data = _build_bar_data(t1, o1, h1, l1, c1, s1, dt=60)

    # Resample to M5 using 300s epoch buckets
    df["t5"] = (t1 // 300) * 300
    df["spr_px"] = s1
    m5_df = (
        df.groupby("t5", sort=True)
        .agg(
            open=("open", "first"),
            high=("high", "max"),
            low=("low", "min"),
            close=("close", "last"),
            spread_px=("spr_px", "first"),
        )
        .reset_index()
    )
    m5_data = _build_bar_data(
        m5_df["t5"].to_numpy(dtype=np.int64),
        m5_df["open"].to_numpy(dtype=np.float64),
        m5_df["high"].to_numpy(dtype=np.float64),
        m5_df["low"].to_numpy(dtype=np.float64),
        m5_df["close"].to_numpy(dtype=np.float64),
        m5_df["spread_px"].to_numpy(dtype=np.float64),
        dt=300,
    )
    return m1_data, m5_data


def te_from_counts(counts_9x3: np.ndarray) -> float:
    """Compute Transfer Entropy TE(X -> Y) in bits from (9, 3) table [(y_t, y_prev), x_prev]."""
    n_tot = float(counts_9x3.sum())
    if n_tot <= 0:
        return 0.0
    c3 = counts_9x3.reshape(3, 3, 3).astype(np.float64)
    p_yyx = c3 / n_tot
    p_yy = p_yyx.sum(axis=2, keepdims=True)
    p_yx = p_yyx.sum(axis=0, keepdims=True)
    p_y = p_yyx.sum(axis=(0, 2), keepdims=True)

    mask = p_yyx > 0
    num = p_yyx[mask] * np.broadcast_to(p_y, p_yyx.shape)[mask]
    den = (
        np.broadcast_to(p_yy, p_yyx.shape)[mask]
        * np.broadcast_to(p_yx, p_yyx.shape)[mask]
    )
    return float(np.sum(p_yyx[mask] * np.log2(num / den)))


def permutation_te_pvalue(
    counts_9x3: np.ndarray,
    te_obs: float,
    n_perm: int,
    rng: np.random.Generator,
) -> float:
    """
    Exact permutation p-value via sequential multivariate hypergeometric draws.
    Permuting X_{t-1} while holding (Y_t, Y_{t-1}) fixed preserves both marginal
    distributions and Y's auto-transition structure.
    """
    row_sums = counts_9x3.sum(axis=1)  # shape (9,)
    col_sums = counts_9x3.sum(axis=0)  # shape (3,)
    n_tot = int(row_sums.sum())

    rem_x0 = np.full(n_perm, int(col_sums[0]), dtype=np.int64)
    rem_x1 = np.full(n_perm, int(col_sums[1]), dtype=np.int64)
    rem_x2 = np.full(n_perm, int(col_sums[2]), dtype=np.int64)
    rem_n = n_tot

    perm_counts = np.zeros((n_perm, 9, 3), dtype=np.int64)
    for r in range(8):
        nr = int(row_sums[r])
        if nr == 0:
            continue
        k0 = rng.hypergeometric(rem_x0, rem_n - rem_x0, nr)
        # Draw k1 from remaining (x1, x2) pool
        # When nr - k0 == 0 or rem_x1 == 0, k1 = 0
        k1 = np.zeros(n_perm, dtype=np.int64)
        valid1 = (nr - k0 > 0) & (rem_x1 > 0) & (rem_x2 > 0)
        if np.any(valid1):
            k1[valid1] = rng.hypergeometric(rem_x1[valid1], rem_x2[valid1], nr - k0[valid1])
        only_x1 = (nr - k0 > 0) & (rem_x1 > 0) & (rem_x2 == 0)
        if np.any(only_x1):
            k1[only_x1] = nr - k0[only_x1]
        k2 = nr - k0 - k1

        perm_counts[:, r, 0] = k0
        perm_counts[:, r, 1] = k1
        perm_counts[:, r, 2] = k2

        rem_x0 -= k0
        rem_x1 -= k1
        rem_x2 -= k2
        rem_n -= nr

    perm_counts[:, 8, 0] = rem_x0
    perm_counts[:, 8, 1] = rem_x1
    perm_counts[:, 8, 2] = rem_x2

    # Vectorized TE across all n_perm tables
    c3 = perm_counts.reshape(n_perm, 3, 3, 3).astype(np.float64)
    p_yyx = c3 / float(n_tot)
    p_yy = p_yyx.sum(axis=3, keepdims=True)
    p_yx = p_yyx.sum(axis=1, keepdims=True)
    p_y = p_yyx.sum(axis=(1, 3), keepdims=True)

    ratio = np.ones_like(p_yyx)
    pos = p_yyx > 0
    num = p_yyx * p_y
    den = p_yy * p_yx
    ratio[pos] = num[pos] / den[pos]
    te_perm = np.sum(np.where(pos, p_yyx * np.log2(ratio), 0.0), axis=(1, 2, 3))

    exceed = int(np.sum(te_perm >= te_obs - 1e-15))
    return float((exceed + 1) / (n_perm + 1))


def align_pair(x: BarData, y: BarData, dt: int) -> dict[str, np.ndarray]:
    """
    Align leader X and target Y on common timestamps t where:
      - X has consecutive bars at t-2, t-1, t
      - Y has consecutive bars at t-2, t-1, t
    """
    _, ix, iy = np.intersect1d(x.time, y.time, assume_unique=True, return_indices=True)

    # Require t-1 -> t consecutive on both X and Y, and valid states at t-1 and t
    valid = (
        x.is_cont[ix]
        & y.is_cont[iy]
        & (ix >= 2)
        & (iy >= 2)
        & (x.state[ix - 1] >= 0)
        & (y.state[iy - 1] >= 0)
        & (y.state[iy] >= 0)
    )
    ix = ix[valid]
    iy = iy[valid]

    t = y.time[iy]
    y_t = y.state[iy]
    y_prev = y.state[iy - 1]
    x_prev = x.state[ix - 1]

    # 3-bar hold validity on Y: t, t+1, t+2 consecutive
    n_y = len(y.time)
    has_3bar = (iy + 2 < n_y) & (y.time[np.minimum(iy + 2, n_y - 1)] == t + 2 * dt)

    close_3bar = np.where(has_3bar, y.close[np.minimum(iy + 2, n_y - 1)], np.nan)

    return {
        "time": t,
        "y_t": y_t,
        "y_prev": y_prev,
        "x_prev": x_prev,
        "open": y.open[iy],
        "close_1": y.close[iy],
        "close_3": close_3bar,
        "has_3bar": has_3bar,
        "atr": y.atr14_prev[iy],
        "cost": y.spread_px[iy] * (1.0 + SLIP_FRAC),
    }


def eval_net_r(net_r: np.ndarray) -> dict[str, float]:
    n = len(net_r)
    if n < 2:
        return {
            "n": n,
            "exp_r": np.nan,
            "wr": np.nan,
            "pf": np.nan,
            "t": np.nan,
            "p": np.nan,
        }
    exp_r = float(np.mean(net_r))
    wr = float(np.mean(net_r > 0) * 100.0)
    wins = float(np.sum(net_r[net_r > 0]))
    losses = float(np.abs(np.sum(net_r[net_r < 0])))
    pf = wins / losses if losses > 0 else np.inf
    t_stat, p_val = stats.ttest_1samp(net_r, 0.0)
    return {
        "n": n,
        "exp_r": exp_r,
        "wr": wr,
        "pf": float(pf),
        "t": float(t_stat),
        "p": float(p_val),
    }


def run_timeframe(
    tf_name: str,
    bars: dict[str, BarData],
    dt: int,
    rng: np.random.Generator,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    te_rows = []
    pair_cache: dict[tuple[str, str], dict[str, np.ndarray]] = {}

    for sym_x in SYMBOLS:
        for sym_y in SYMBOLS:
            if sym_x == sym_y:
                continue
            aligned = align_pair(bars[sym_x], bars[sym_y], dt)
            t = aligned["time"]
            is_mask = t < IS_END

            y_t_is = aligned["y_t"][is_mask]
            y_p_is = aligned["y_prev"][is_mask]
            x_p_is = aligned["x_prev"][is_mask]

            idx_9x3 = (y_t_is * 3 + y_p_is) * 3 + x_p_is
            counts_9x3 = np.bincount(idx_9x3, minlength=27).reshape(9, 3)

            te_obs = te_from_counts(counts_9x3)
            p_perm = permutation_te_pvalue(counts_9x3, te_obs, N_PERM, rng)

            te_rows.append(
                {
                    "tf": tf_name,
                    "leader": sym_x,
                    "target": sym_y,
                    "n_is": int(is_mask.sum()),
                    "te_bits": te_obs,
                    "p_perm": p_perm,
                    "bonf_sig": p_perm < BONF_ALPHA,
                }
            )
            pair_cache[(sym_x, sym_y)] = aligned

    te_df = (
        pd.DataFrame(te_rows)
        .sort_values("te_bits", ascending=False)
        .reset_index(drop=True)
    )
    te_df["rank"] = np.arange(1, len(te_df) + 1)

    # Evaluate Top 12 pairs conditionally OOS
    oos_rows = []
    top_pairs = te_df.head(TOP_K)
    for _, row in top_pairs.iterrows():
        sym_x = row["leader"]
        sym_y = row["target"]
        al = pair_cache[(sym_x, sym_y)]
        t = al["time"]
        atr = al["atr"]
        valid_atr = np.isfinite(atr) & (atr > 0)

        is_mask = (t < IS_END) & valid_atr
        val_mask = (t >= IS_END) & (t < VALID_END) & valid_atr
        hold_mask = (t >= VALID_END) & valid_atr

        # Select strongest conditional cell (x_prev, y_prev) -> direction strictly on IS
        # using 1-bar gross R t-statistic
        gross_1_is = (al["close_1"][is_mask] - al["open"][is_mask]) / atr[is_mask]
        xp_is = al["x_prev"][is_mask]
        yp_is = al["y_prev"][is_mask]

        best_abs_t = -1.0
        best_x, best_y, best_dir = 0, 0, 1
        for x_val in (0, 1, 2):
            for y_val in (0, 1, 2):
                cell_m = (xp_is == x_val) & (yp_is == y_val)
                if np.sum(cell_m) < 30:
                    continue
                vals = gross_1_is[cell_m]
                t_c, _ = stats.ttest_1samp(vals, 0.0)
                if np.isfinite(t_c) and abs(t_c) > best_abs_t:
                    best_abs_t = abs(t_c)
                    best_x = x_val
                    best_y = y_val
                    best_dir = 1 if t_c >= 0 else -1

        cell_all = (al["x_prev"] == best_x) & (al["y_prev"] == best_y)
        dir_str = "LONG" if best_dir == 1 else "SHORT"
        rule_str = f"X={STATE_LABELS[best_x]}, Y={STATE_LABELS[best_y]} -> {dir_str}"

        for hold_bars in (1, 3):
            if hold_bars == 1:
                exit_px = al["close_1"]
                h_ok = np.ones(len(t), dtype=bool)
            else:
                exit_px = al["close_3"]
                h_ok = al["has_3bar"]

            for split_name, sp_mask in (
                ("IS", is_mask),
                ("VALID", val_mask),
                ("HOLDOUT", hold_mask),
            ):
                m = sp_mask & cell_all & h_ok & np.isfinite(exit_px)
                net_r = (
                    best_dir * (exit_px[m] - al["open"][m]) / atr[m]
                    - al["cost"][m] / atr[m]
                )
                stats_dict = eval_net_r(net_r)
                oos_rows.append(
                    {
                        "tf": tf_name,
                        "rank": int(row["rank"]),
                        "leader": sym_x,
                        "target": sym_y,
                        "te_bits": float(row["te_bits"]),
                        "rule": rule_str,
                        "hold_bars": hold_bars,
                        "split": split_name,
                        **stats_dict,
                    }
                )

    oos_df = pd.DataFrame(oos_rows)
    return te_df, oos_df


def format_report(
    te_m5: pd.DataFrame,
    oos_m5: pd.DataFrame,
    te_m1: pd.DataFrame,
    oos_m1: pd.DataFrame,
    elapsed_s: float,
) -> str:
    lines: list[str] = [
        "# Sub-Hour Symbolic Transfer Entropy (M5 & M1) & Conditional OOS Audit",
        "",
        f"- **Symbols (10, 90 directed pairs):** {', '.join(SYMBOLS)}",
        "- **Splits:** IS `< 2024-01-01` | VALID `2024-01-01..2025-06-30` | "
        "HOLDOUT `>= 2025-07-01`",
        "- **Continuity:** Strictly continuous bars (`t-2, t-1, t` consecutive on both leader "
        "and target; `t..t+2` consecutive for 3-bar hold).",
        "- **Discretization:** 3-state symbolic returns (`Down(0), Flat(1), Up(2)`) "
        "using strictly IS terciles.",
        f"- **Permutation Test:** {N_PERM} exact hypergeometric permutations on IS; "
        f"Bonferroni `alpha = 0.05 / 90 = {BONF_ALPHA:.6f}`.",
        "- **Cost Model:** Actual bar entry spread (`spread[t] * point`) + 15% slippage, "
        "normalized by `ATR14[t-1]`.",
        f"- **Runtime:** {elapsed_s:.1f}s",
        "",
    ]

    for tf_name, te_df, oos_df in (
        ("M5", te_m5, oos_m5),
        ("M1", te_m1, oos_m1),
    ):
        n_sig = int(te_df["bonf_sig"].sum())
        lines.extend(
            [
                f"## {tf_name}: Symbolic Transfer Entropy (Top 20 of 90 Directed Pairs on IS)",
                "",
                f"Bonferroni-significant pairs (`p < {BONF_ALPHA:.6f}`): **{n_sig} / 90**",
                "",
                "| Rank | Leader -> Target | N (IS) | TE (bits) | TE (mbits) | "
                "Perm p-val | Bonf Sig |",
                "|---:|---|---:|---:|---:|---:|:---:|",
            ]
        )
        for _, r in te_df.head(20).iterrows():
            sig_str = "YES" if r["bonf_sig"] else "no"
            lines.append(
                f"| {int(r['rank'])} | {r['leader']} -> {r['target']} | {int(r['n_is']):,} | "
                f"{r['te_bits']:.6f} | {r['te_bits']*1000:.4f} | {r['p_perm']:.6f} | {sig_str} |"
            )
        lines.append("")

        for hold_b in (1, 3):
            lines.extend(
                [
                    f"### {tf_name} Top 12 Conditional Rules — {hold_b}-Bar Hold "
                    "(Net of Actual Spread + 15% Slippage)",
                    "",
                    "| Rank | Pair | IS Rule | Split | N | Net expR | WR (%) | "
                    "PF | t-stat | p-val |",
                    "|---:|---|---|---|---:|---:|---:|---:|---:|---:|",
                ]
            )
            sub = oos_df[oos_df["hold_bars"] == hold_b]
            for _, r in sub.iterrows():
                pf_str = f"{r['pf']:.3f}" if np.isfinite(r["pf"]) else "inf"
                lines.append(
                    f"| {int(r['rank'])} | {r['leader']}->{r['target']} | "
                    f"{r['rule']} | {r['split']} | "
                    f"{int(r['n']):,} | {r['exp_r']:+.4f} | {r['wr']:.2f}% | {pf_str} | "
                    f"{r['t']:+.2f} | {r['p']:.4g} |"
                )
            lines.append("")

        # Compact OOS summary for VALID & HOLDOUT
        lines.extend(
            [
                f"### {tf_name} Summary: Positive Net Expectancy in VALID & HOLDOUT",
                "",
                "| Hold | Pair | Rule | VALID N | VALID expR (t) | HOLDOUT N | HOLDOUT expR (t) |",
                "|---:|---|---|---:|---:|---:|---:|",
            ]
        )
        for hold_b in (1, 3):
            sub_h = oos_df[oos_df["hold_bars"] == hold_b]
            for rank_i in sorted(sub_h["rank"].unique()):
                g = sub_h[sub_h["rank"] == rank_i].set_index("split")
                v = g.loc["VALID"]
                h = g.loc["HOLDOUT"]
                if v["exp_r"] > 0 or h["exp_r"] > 0:
                    lines.append(
                        f"| {hold_b} | {v['leader']}->{v['target']} | {v['rule']} | "
                        f"{int(v['n']):,} | {v['exp_r']:+.4f} ({v['t']:+.2f}) | "
                        f"{int(h['n']):,} | {h['exp_r']:+.4f} ({h['t']:+.2f}) |"
                    )
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    t0 = time.perf_counter()
    rng = np.random.default_rng(42)

    m1_bars: dict[str, BarData] = {}
    m5_bars: dict[str, BarData] = {}
    for sym in SYMBOLS:
        print(f"Loading {sym}...", flush=True)
        m1_d, m5_d = load_symbol(sym)
        m1_bars[sym] = m1_d
        m5_bars[sym] = m5_d

    print("Running M5 Transfer Entropy & Conditional OOS...", flush=True)
    te_m5, oos_m5 = run_timeframe("M5", m5_bars, dt=300, rng=rng)

    print("Running M1 Transfer Entropy & Conditional OOS...", flush=True)
    te_m1, oos_m1 = run_timeframe("M1", m1_bars, dt=60, rng=rng)

    elapsed = time.perf_counter() - t0
    report = format_report(te_m5, oos_m5, te_m1, oos_m1, elapsed)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report, encoding="utf-8")
    print(f"Saved report to {REPORT_PATH} in {elapsed:.1f}s")


if __name__ == "__main__":
    main()
