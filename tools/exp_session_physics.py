#!/usr/bin/env python3
"""
Session Physics & Day-of-Week Anomaly Lab (5-Year M1 Data).

Tests on XAUUSD, GER40, USA100, USA500, BTCUSD, EURUSD, USDJPY:
  - Test A: Unconditional Session Drift (Long & Short) for Asia (01..08),
            London (09..15), NY (15..22), Overnight (22..09)
  - Test B: Session-to-Session Physics (Continuation vs Fade after |r| > IS_p75)
  - Test C: Day-of-Week x Session Anomalies (IS Bonferroni-corrected -> VALID -> HOLDOUT)

Strict chronological split (broker server time = UTC+2):
  - IS:      < 2024-01-01
  - VALID:   2024-01-01 .. 2025-06-30
  - HOLDOUT: >= 2025-07-01

Costs: actual entry bar spread + 15% slippage + overnight swap (when crossing 00:00 server time).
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
REPORT_PATH = ROOT / "reports" / "lab_session_physics.md"

SYMBOLS = ["XAUUSD", "GER40", "USA100", "USA500", "BTCUSD", "EURUSD", "USDJPY"]
FX_METALS = {"XAUUSD", "EURUSD", "USDJPY"}

IS_END = pd.Timestamp("2024-01-01")
VALID_END = pd.Timestamp("2025-07-01")
SLIP_FRAC = 0.15
DOW_NAMES = {0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun"}

SESSIONS = [
    ("Asia", 1, 9, False),       # 01:00 .. 08:59
    ("London", 9, 15, False),    # 09:00 .. 14:59
    ("NY", 15, 22, False),       # 15:00 .. 21:59
    ("Overnight", 22, 9, True),  # 22:00 day D .. 08:59 day D+1 (crosses 00:00)
]


@dataclass(frozen=True)
class SymbolSpec:
    symbol: str
    point: float
    swap_long: float
    swap_short: float
    is_fx_metal: bool


def load_spec(sym: str) -> SymbolSpec:
    sp = pd.read_csv(DATA_DIR / f"{sym}_spec.csv").set_index("key")["value"]
    return SymbolSpec(
        symbol=sym,
        point=float(sp["point"]),
        swap_long=float(sp["swap_long"]),
        swap_short=float(sp["swap_short"]),
        is_fx_metal=sym in FX_METALS,
    )


def compute_swap_cost_px(spec: SymbolSpec, direction: int, entry_px: np.ndarray) -> np.ndarray:
    """Return overnight swap cost in price units (positive = cost, negative = credit)."""
    raw_swap = spec.swap_long if direction == 1 else spec.swap_short
    if spec.is_fx_metal:
        # MT5 swap_mode=Points: swap in points * point
        return np.full_like(entry_px, -raw_swap * spec.point, dtype=float)
    # Indices & Crypto: MT5 swap_mode=Interest (% p.a. / 360 per night)
    return (-raw_swap / 100.0 / 360.0) * entry_px


def load_m1_and_daily_atr(sym: str) -> tuple[pd.DataFrame, pd.Series]:
    """Load M1 CSV (already in broker server time UTC+2) and compute causal D1 ATR14."""
    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "spread"],
    )
    dt = pd.to_datetime(df["time"], unit="s")
    df["dt"] = dt
    df = df.drop_duplicates("dt").sort_values("dt").reset_index(drop=True)
    df["date"] = df["dt"].dt.normalize()
    df["hour"] = df["dt"].dt.hour

    # Daily OHLC & causal ATR14 (shifted by 1 trading day)
    d1 = (
        df.groupby("date", sort=True)
        .agg(
            open=("open", "first"),
            high=("high", "max"),
            low=("low", "min"),
            close=("close", "last"),
            n_bars=("close", "size"),
        )
    )
    # Exclude sparse Sunday-evening partial bars (< 60 mins) for non-crypto
    if sym != "BTCUSD":
        d1 = d1[d1["n_bars"] >= 60]
    pc = d1["close"].shift(1)
    tr = pd.concat(
        [d1["high"] - d1["low"], (d1["high"] - pc).abs(), (d1["low"] - pc).abs()],
        axis=1,
    ).max(axis=1)
    d1["atr14_prev"] = tr.rolling(14).mean().shift(1)
    return df, d1["atr14_prev"]


def build_session_table(
    df: pd.DataFrame, atr14_prev: pd.Series, spec: SymbolSpec
) -> dict[str, pd.DataFrame]:
    """Extract session open/close/spread/atr14_prev for each session type."""
    out: dict[str, pd.DataFrame] = {}

    for sess_name, h_start, h_end, crosses_midnight in SESSIONS:
        if not crosses_midnight:
            sub = df[(df["hour"] >= h_start) & (df["hour"] < h_end)]
            grp = sub.groupby("date", sort=True).agg(
                entry_open=("open", "first"),
                exit_close=("close", "last"),
                entry_spread=("spread", "first"),
                n_bars=("close", "size"),
            )
            grp = grp[grp["n_bars"] >= 30].copy()
            grp["atr14"] = atr14_prev.reindex(grp.index)
            grp = grp.dropna(subset=["atr14"])
            grp = grp[grp["atr14"] > 0]
            grp["dow"] = grp.index.day_of_week
            out[sess_name] = grp
        else:
            # Overnight: [D 22:00..23:59] -> [D+1 00:00..08:59]
            eve = df[df["hour"] >= h_start].groupby("date", sort=True).agg(
                entry_open=("open", "first"),
                entry_spread=("spread", "first"),
                n_eve=("close", "size"),
            )
            morn = df[df["hour"] < h_end].groupby("date", sort=True).agg(
                exit_close=("close", "last"),
                n_morn=("close", "size"),
            )
            # Align entry date D with exit date D + 1 calendar day
            morn_shifted = morn.copy()
            morn_shifted.index = morn_shifted.index - pd.Timedelta(days=1)
            merged = eve.join(morn_shifted, how="inner")
            merged = merged[(merged["n_eve"] >= 10) & (merged["n_morn"] >= 30)].copy()
            merged["atr14"] = atr14_prev.reindex(merged.index)
            merged = merged.dropna(subset=["atr14"])
            merged = merged[merged["atr14"] > 0]
            merged["dow"] = merged.index.day_of_week
            out[sess_name] = merged

    # Also build Asia+London combined (01:00..14:59) for Test B NY -> next-day Asia/London
    sub_al = df[(df["hour"] >= 1) & (df["hour"] < 15)]
    grp_al = sub_al.groupby("date", sort=True).agg(
        entry_open=("open", "first"),
        exit_close=("close", "last"),
        entry_spread=("spread", "first"),
        n_bars=("close", "size"),
    )
    grp_al = grp_al[grp_al["n_bars"] >= 60].copy()
    grp_al["atr14"] = atr14_prev.reindex(grp_al.index)
    grp_al = grp_al.dropna(subset=["atr14"])
    grp_al = grp_al[grp_al["atr14"] > 0]
    out["AsiaLondon"] = grp_al

    return out


def eval_returns(
    tbl: pd.DataFrame,
    spec: SymbolSpec,
    direction: int | np.ndarray,
    crosses_midnight: bool,
) -> pd.DataFrame:
    """Compute per-trade gross/net returns in R and bps."""
    entry_px = tbl["entry_open"].to_numpy(dtype=float)
    exit_px = tbl["exit_close"].to_numpy(dtype=float)
    atr = tbl["atr14"].to_numpy(dtype=float)
    spr_pts = tbl["entry_spread"].to_numpy(dtype=float)
    dir_arr = np.asarray(direction, dtype=float)

    raw_diff = dir_arr * (exit_px - entry_px)
    spread_cost = spr_pts * spec.point * (1.0 + SLIP_FRAC)

    if crosses_midnight:
        if np.ndim(dir_arr) == 0:
            swap_cost = compute_swap_cost_px(spec, int(dir_arr), entry_px)
        else:
            swap_cost = np.where(
                dir_arr > 0,
                compute_swap_cost_px(spec, 1, entry_px),
                compute_swap_cost_px(spec, -1, entry_px),
            )
    else:
        swap_cost = np.zeros_like(entry_px)

    total_cost = spread_cost + swap_cost
    net_diff = raw_diff - total_cost

    res = pd.DataFrame(
        {
            "gross_r": raw_diff / atr,
            "net_r": net_diff / atr,
            "gross_bps": (raw_diff / entry_px) * 10000.0,
            "net_bps": (net_diff / entry_px) * 10000.0,
            "cost_bps": (total_cost / entry_px) * 10000.0,
        },
        index=tbl.index,
    )
    return res


def summarize_split(ret_df: pd.DataFrame, mask: pd.Series) -> dict[str, float]:
    """Compute N, gross/net R & bps, t-stat, p-value on net_r."""
    sub = ret_df[mask]
    n = len(sub)
    if n < 10:
        return {
            "n": n,
            "gross_r": np.nan,
            "net_r": np.nan,
            "gross_bps": np.nan,
            "net_bps": np.nan,
            "t_stat": np.nan,
            "p_val": np.nan,
        }
    arr = sub["net_r"].to_numpy()
    mean_net_r = float(arr.mean())
    sd = float(arr.std(ddof=1))
    if sd > 0:
        t_stat = mean_net_r / (sd / math.sqrt(n))
        p_val = float(2.0 * stats.t.sf(abs(t_stat), df=n - 1))
    else:
        t_stat = 0.0
        p_val = 1.0
    return {
        "n": n,
        "gross_r": float(sub["gross_r"].mean()),
        "net_r": mean_net_r,
        "gross_bps": float(sub["gross_bps"].mean()),
        "net_bps": float(sub["net_bps"].mean()),
        "t_stat": float(t_stat),
        "p_val": p_val,
    }


def split_masks(idx: pd.DatetimeIndex) -> list[tuple[str, pd.Series]]:
    return [
        ("IS", idx < IS_END),
        ("VALID", (idx >= IS_END) & (idx < VALID_END)),
        ("HOLDOUT", idx >= VALID_END),
    ]


def run_test_a(
    all_sessions: dict[str, dict[str, pd.DataFrame]], specs: dict[str, SymbolSpec]
) -> pd.DataFrame:
    rows = []
    for sym in SYMBOLS:
        spec = specs[sym]
        for sess_name, _, _, crosses in SESSIONS:
            tbl = all_sessions[sym][sess_name]
            for dir_label, d_val in [("Long", 1), ("Short", -1)]:
                ret_df = eval_returns(tbl, spec, d_val, crosses)
                for sp_name, mask in split_masks(ret_df.index):
                    st = summarize_split(ret_df, mask)
                    rows.append(
                        {
                            "symbol": sym,
                            "session": sess_name,
                            "dir": dir_label,
                            "split": sp_name,
                            **st,
                        }
                    )
    return pd.DataFrame(rows)


def run_test_b(
    all_sessions: dict[str, dict[str, pd.DataFrame]], specs: dict[str, SymbolSpec]
) -> pd.DataFrame:
    transitions = [
        ("Asia->London", "Asia", "London", 0),
        ("London->NY", "London", "NY", 0),
        ("NY->NextAsiaLon", "NY", "AsiaLondon", 1),
    ]
    rows = []
    for sym in SYMBOLS:
        spec = specs[sym]
        for trans_name, src_sess, dst_sess, day_shift in transitions:
            src = all_sessions[sym][src_sess].copy()
            dst = all_sessions[sym][dst_sess].copy()
            if day_shift > 0:
                dst.index = dst.index - pd.Timedelta(days=day_shift)
            src["src_r"] = (src["exit_close"] - src["entry_open"]) / src["atr14"]
            joined = dst.join(src[["src_r"]], how="inner")

            is_mask = joined.index < IS_END
            p75_is = float(joined.loc[is_mask, "src_r"].abs().quantile(0.75))
            big = joined[joined["src_r"].abs() > p75_is].copy()
            sig_cont = np.sign(big["src_r"].to_numpy())

            for mode_label, mult in [("Continue", 1.0), ("Fade", -1.0)]:
                ret_df = eval_returns(big, spec, sig_cont * mult, crosses_midnight=False)
                for sp_name, mask in split_masks(ret_df.index):
                    st = summarize_split(ret_df, mask)
                    rows.append(
                        {
                            "symbol": sym,
                            "transition": trans_name,
                            "p75_is_r": p75_is,
                            "mode": mode_label,
                            "split": sp_name,
                            **st,
                        }
                    )
    return pd.DataFrame(rows)


def run_test_c(
    all_sessions: dict[str, dict[str, pd.DataFrame]], specs: dict[str, SymbolSpec]
) -> tuple[pd.DataFrame, float, int]:
    cell_rows = []
    for sym in SYMBOLS:
        spec = specs[sym]
        for sess_name, _, _, crosses in SESSIONS:
            tbl = all_sessions[sym][sess_name]
            dows = sorted(tbl["dow"].unique().tolist())
            for dow in dows:
                sub = tbl[tbl["dow"] == dow]
                for dir_label, d_val in [("Long", 1), ("Short", -1)]:
                    ret_df = eval_returns(sub, spec, d_val, crosses)
                    st_is = summarize_split(ret_df, ret_df.index < IS_END)
                    if st_is["n"] < 20:
                        continue
                    st_val = summarize_split(
                        ret_df, (ret_df.index >= IS_END) & (ret_df.index < VALID_END)
                    )
                    st_hold = summarize_split(ret_df, ret_df.index >= VALID_END)
                    cell_rows.append(
                        {
                            "symbol": sym,
                            "dow": DOW_NAMES[dow],
                            "session": sess_name,
                            "dir": dir_label,
                            "is_n": st_is["n"],
                            "is_gross_r": st_is["gross_r"],
                            "is_net_r": st_is["net_r"],
                            "is_net_bps": st_is["net_bps"],
                            "is_t": st_is["t_stat"],
                            "is_p": st_is["p_val"],
                            "val_n": st_val["n"],
                            "val_net_r": st_val["net_r"],
                            "val_net_bps": st_val["net_bps"],
                            "val_t": st_val["t_stat"],
                            "val_p": st_val["p_val"],
                            "hold_n": st_hold["n"],
                            "hold_net_r": st_hold["net_r"],
                            "hold_net_bps": st_hold["net_bps"],
                            "hold_t": st_hold["t_stat"],
                            "hold_p": st_hold["p_val"],
                        }
                    )
    df_c = pd.DataFrame(cell_rows)
    n_tests = len(df_c)
    alpha_bonf = 0.05 / max(n_tests, 1)
    df_c["bonf_sig"] = (df_c["is_p"] < alpha_bonf) & (df_c["is_net_r"] > 0)
    return df_c, alpha_bonf, n_tests


def fmt_df_markdown(df: pd.DataFrame, float_cols: dict[str, str]) -> str:
    cols = list(df.columns)
    lines = [
        "| " + " | ".join(cols) + " |",
        "| " + " | ".join(["---"] * len(cols)) + " |",
    ]
    for _, row in df.iterrows():
        vals = []
        for c in cols:
            v = row[c]
            if c in float_cols:
                vals.append("NaN" if pd.isna(v) else format(float(v), float_cols[c]))
            else:
                vals.append(str(v))
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def write_report(
    df_a: pd.DataFrame,
    df_b: pd.DataFrame,
    df_c: pd.DataFrame,
    alpha_bonf: float,
    n_tests_c: int,
    specs: dict[str, SymbolSpec],
) -> None:
    lines: list[str] = []
    lines.append("# Session Physics & Day-of-Week Anomaly Lab (5-Year M1)")
    lines.append("")
    lines.append("## Methodology & Cost Model")
    lines.append(
        "- **Symbols**: " + ", ".join(SYMBOLS)
    )
    lines.append(
        "- **Splits (Server Time UTC+2)**: `IS < 2024-01-01`, "
        "`VALID 2024-01-01..2025-06-30`, `HOLDOUT >= 2025-07-01`."
    )
    lines.append(
        "- **Sessions**: `Asia` (`01:00..08:59`), `London` (`09:00..14:59`), "
        "`NY` (`15:00..21:59`), `Overnight` (`22:00 D .. 08:59 D+1`)."
    )
    lines.append(
        "- **R-Normalization**: Causal `ATR14_D1` (shifted by 1 completed trading day)."
    )
    lines.append(
        "- **Costs**: Actual entry bar `spread * point * 1.15` (15% slippage) + "
        "overnight swap when crossing `00:00` server time (`FX/Metals`: `swap * point`; "
        "`Indices/Crypto`: `swap% / 360 * entry_px`)."
    )
    lines.append("")
    lines.append("### Instrument Specs")
    spec_rows = [
        {
            "symbol": s,
            "point": specs[s].point,
            "swap_long": specs[s].swap_long,
            "swap_short": specs[s].swap_short,
            "swap_model": "points" if specs[s].is_fx_metal else "interest_%_pa",
        }
        for s in SYMBOLS
    ]
    spec_fmt = {"point": ".5f", "swap_long": ".2f", "swap_short": ".2f"}
    lines.append(fmt_df_markdown(pd.DataFrame(spec_rows), spec_fmt))
    lines.append("")

    # Test A
    lines.append("## Test A — Unconditional Session Drift (Long & Short)")
    lines.append("")
    lines.append("### Summary: Cells with Positive Net R Across IS, VALID, and HOLDOUT")
    piv_a = df_a.pivot(
        index=["symbol", "session", "dir"],
        columns="split",
        values=["n", "gross_r", "net_r", "net_bps", "t_stat", "p_val"],
    )
    piv_a.columns = [f"{m}_{sp}" for m, sp in piv_a.columns]
    piv_a = piv_a.reset_index()
    robust_a = piv_a[
        (piv_a["net_r_IS"] > 0) & (piv_a["net_r_VALID"] > 0) & (piv_a["net_r_HOLDOUT"] > 0)
    ].sort_values("t_stat_IS", ascending=False)
    if len(robust_a) > 0:
        cols_a = [
            "symbol", "session", "dir",
            "n_IS", "net_r_IS", "net_bps_IS", "t_stat_IS",
            "n_VALID", "net_r_VALID", "net_bps_VALID", "t_stat_VALID",
            "n_HOLDOUT", "net_r_HOLDOUT", "net_bps_HOLDOUT", "t_stat_HOLDOUT",
        ]
        lines.append(
            fmt_df_markdown(
                robust_a[cols_a],
                {
                    "n_IS": ".0f", "net_r_IS": "+.4f", "net_bps_IS": "+.2f",
                    "t_stat_IS": "+.2f",
                    "n_VALID": ".0f", "net_r_VALID": "+.4f", "net_bps_VALID": "+.2f",
                    "t_stat_VALID": "+.2f",
                    "n_HOLDOUT": ".0f", "net_r_HOLDOUT": "+.4f", "net_bps_HOLDOUT": "+.2f",
                    "t_stat_HOLDOUT": "+.2f",
                },
            )
        )
    else:
        lines.append("No `(symbol, session, dir)` cell has positive net R across all three splits.")
    lines.append("")
    lines.append("### Full Test A Table (All Symbols x Sessions x Directions x Splits)")
    lines.append(
        fmt_df_markdown(
            df_a,
            {
                "n": ".0f", "gross_r": "+.4f", "net_r": "+.4f",
                "gross_bps": "+.2f", "net_bps": "+.2f", "t_stat": "+.2f", "p_val": ".4f",
            },
        )
    )
    lines.append("")

    # Test B
    lines.append("## Test B — Session-to-Session Physics (|Prior Session| > IS p75)")
    lines.append("")
    piv_b = df_b.pivot(
        index=["symbol", "transition", "mode", "p75_is_r"],
        columns="split",
        values=["n", "gross_r", "net_r", "net_bps", "t_stat", "p_val"],
    )
    piv_b.columns = [f"{m}_{sp}" for m, sp in piv_b.columns]
    piv_b = piv_b.reset_index()
    robust_b = piv_b[
        (piv_b["net_r_IS"] > 0) & (piv_b["net_r_VALID"] > 0) & (piv_b["net_r_HOLDOUT"] > 0)
    ].sort_values("t_stat_IS", ascending=False)
    lines.append("### Transitions with Positive Net R Across IS, VALID, and HOLDOUT")
    if len(robust_b) > 0:
        cols_b = [
            "symbol", "transition", "mode", "p75_is_r",
            "n_IS", "net_r_IS", "t_stat_IS",
            "n_VALID", "net_r_VALID", "t_stat_VALID",
            "n_HOLDOUT", "net_r_HOLDOUT", "t_stat_HOLDOUT",
        ]
        lines.append(
            fmt_df_markdown(
                robust_b[cols_b],
                {
                    "p75_is_r": ".3f",
                    "n_IS": ".0f", "net_r_IS": "+.4f", "t_stat_IS": "+.2f",
                    "n_VALID": ".0f", "net_r_VALID": "+.4f", "t_stat_VALID": "+.2f",
                    "n_HOLDOUT": ".0f", "net_r_HOLDOUT": "+.4f", "t_stat_HOLDOUT": "+.2f",
                },
            )
        )
    else:
        lines.append("No session-to-session transition has positive net R across all three splits.")
    lines.append("")
    lines.append("### Full Test B Table")
    lines.append(
        fmt_df_markdown(
            df_b,
            {
                "p75_is_r": ".3f", "n": ".0f", "gross_r": "+.4f", "net_r": "+.4f",
                "gross_bps": "+.2f", "net_bps": "+.2f", "t_stat": "+.2f", "p_val": ".4f",
            },
        )
    )
    lines.append("")

    # Test C
    lines.append("## Test C — Day-of-Week x Session Anomalies")
    lines.append(
        f"- Total `(symbol, dow, session, dir)` cells tested on IS: **{n_tests_c}**"
    )
    lines.append(f"- Bonferroni threshold (`0.05 / {n_tests_c}`): **`{alpha_bonf:.6f}`**")
    surv = df_c[df_c["bonf_sig"]].sort_values("is_p")
    lines.append(
        f"- Cells surviving Bonferroni on IS (`net_r > 0` & `p_IS < alpha_bonf`): "
        f"**{len(surv)}**"
    )
    lines.append("")
    if len(surv) > 0:
        lines.append("### Bonferroni-Surviving Cells (Evaluated in VALID & HOLDOUT)")
        lines.append(
            fmt_df_markdown(
                surv.drop(columns=["bonf_sig"]),
                {
                    "is_n": ".0f", "is_gross_r": "+.4f", "is_net_r": "+.4f",
                    "is_net_bps": "+.2f", "is_t": "+.2f", "is_p": ".6f",
                    "val_n": ".0f", "val_net_r": "+.4f", "val_net_bps": "+.2f",
                    "val_t": "+.2f", "val_p": ".4f",
                    "hold_n": ".0f", "hold_net_r": "+.4f", "hold_net_bps": "+.2f",
                    "hold_t": "+.2f", "hold_p": ".4f",
                },
            )
        )
    else:
        lines.append("No `(symbol, dow, session, dir)` cell survived Bonferroni correction on IS.")
    lines.append("")
    lines.append("### Top 15 IS Cells by Net t-stat (Regardless of Bonferroni)")
    top15 = df_c.sort_values("is_t", ascending=False).head(15).drop(columns=["bonf_sig"])
    lines.append(
        fmt_df_markdown(
            top15,
            {
                "is_n": ".0f", "is_gross_r": "+.4f", "is_net_r": "+.4f",
                "is_net_bps": "+.2f", "is_t": "+.2f", "is_p": ".6f",
                "val_n": ".0f", "val_net_r": "+.4f", "val_net_bps": "+.2f",
                "val_t": "+.2f", "val_p": ".4f",
                "hold_n": ".0f", "hold_net_r": "+.4f", "hold_net_bps": "+.2f",
                "hold_t": "+.2f", "hold_p": ".4f",
            },
        )
    )
    lines.append("")

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    specs: dict[str, SymbolSpec] = {}
    all_sessions: dict[str, dict[str, pd.DataFrame]] = {}

    for sym in SYMBOLS:
        print(f"Loading {sym}...", flush=True)
        specs[sym] = load_spec(sym)
        df_m1, atr14_prev = load_m1_and_daily_atr(sym)
        all_sessions[sym] = build_session_table(df_m1, atr14_prev, specs[sym])

    print("Running Test A (Unconditional Session Drift)...", flush=True)
    df_a = run_test_a(all_sessions, specs)

    print("Running Test B (Session-to-Session Physics)...", flush=True)
    df_b = run_test_b(all_sessions, specs)

    print("Running Test C (Day-of-Week x Session Anomalies)...", flush=True)
    df_c, alpha_bonf, n_tests_c = run_test_c(all_sessions, specs)

    write_report(df_a, df_b, df_c, alpha_bonf, n_tests_c, specs)
    print(f"\nSaved report to {REPORT_PATH}")

    # Console summary
    piv_a = df_a.pivot(
        index=["symbol", "session", "dir"],
        columns="split",
        values=["n", "net_r", "net_bps", "t_stat"],
    )
    piv_a.columns = [f"{m}_{sp}" for m, sp in piv_a.columns]
    piv_a = piv_a.reset_index()
    rob_a = piv_a[
        (piv_a["net_r_IS"] > 0) & (piv_a["net_r_VALID"] > 0) & (piv_a["net_r_HOLDOUT"] > 0)
    ].sort_values("t_stat_IS", ascending=False)
    print(f"\n=== TEST A: Positive net_R in IS, VALID, HOLDOUT ({len(rob_a)} cells) ===")
    if len(rob_a) > 0:
        print(
            rob_a[
                [
                    "symbol", "session", "dir",
                    "net_r_IS", "t_stat_IS",
                    "net_r_VALID", "t_stat_VALID",
                    "net_r_HOLDOUT", "t_stat_HOLDOUT",
                ]
            ].to_string(index=False)
        )

    piv_b = df_b.pivot(
        index=["symbol", "transition", "mode"],
        columns="split",
        values=["n", "net_r", "t_stat"],
    )
    piv_b.columns = [f"{m}_{sp}" for m, sp in piv_b.columns]
    piv_b = piv_b.reset_index()
    rob_b = piv_b[
        (piv_b["net_r_IS"] > 0) & (piv_b["net_r_VALID"] > 0) & (piv_b["net_r_HOLDOUT"] > 0)
    ].sort_values("t_stat_IS", ascending=False)
    print(f"\n=== TEST B: Positive net_R in IS, VALID, HOLDOUT ({len(rob_b)} transitions) ===")
    if len(rob_b) > 0:
        print(
            rob_b[
                [
                    "symbol", "transition", "mode",
                    "net_r_IS", "t_stat_IS",
                    "net_r_VALID", "t_stat_VALID",
                    "net_r_HOLDOUT", "t_stat_HOLDOUT",
                ]
            ].to_string(index=False)
        )

    surv = df_c[df_c["bonf_sig"]].sort_values("is_p")
    print(
        f"\n=== TEST C: {len(surv)} / {n_tests_c} cells survived Bonferroni "
        f"(alpha={alpha_bonf:.6f}) ==="
    )
    if len(surv) > 0:
        print(
            surv[
                [
                    "symbol", "dow", "session", "dir",
                    "is_n", "is_net_r", "is_t", "is_p",
                    "val_net_r", "val_t", "hold_net_r", "hold_t",
                ]
            ].to_string(index=False)
        )


if __name__ == "__main__":
    main()
