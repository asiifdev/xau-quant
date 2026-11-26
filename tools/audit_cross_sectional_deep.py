#!/usr/bin/env python3
"""
Phase 1A — Deep Stress-Test & Benchmark Audit of v14 Cross-Sectional Survivors.

Evaluates:
  1. Strict Benchmark Comparison on IS, VALID, HOLDOUT (1x cost):
     - D1 LO_Top2_VolTgt10 (exact v14 spec)
     - H4 LO_Top2_VolTgt10_PosMom (exact v14 spec)
     - Equal-Weight 11-Asset B&H (Daily, Weekly, and 10% Vol-Targeted)
     - Inverse-Vol Risk Parity (all 11 assets, 10% vol target, causal 20d vol)
     - Single-Asset Vol-Targeted B&H (10% vol target) for XAUUSD, USA100, BTCUSD
  2. Full Parameter Plateau Grid (120 cells, Zero Lookahead) on H4:
     - K in [1,2,3,4] x lookback_days in [10,15,20,30,45,60] x rebal_hours in [4,12,24,48,72]
     - Evaluated for both Unconstrained (LO_VolTgt10) and PosMom filter (LO_VolTgt10_PosMom)
  3. Transaction Cost & Swap Stress-Test (1x, 2x, 3x) on IS, VALID, HOLDOUT
  4. Attribution & Correlation Diagnostic for Honest Verdict

Outputs:
  - reports/audit_cross_sectional_deep.md
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import exp_cross_sectional as ecs  # noqa: E402

REPORT_PATH = ROOT / "reports" / "audit_cross_sectional_deep.md"


def simulate_portfolio_ext(
    uni: ecs.UniverseData,
    target_weights: pd.DataFrame,
    cost_mult: float = 1.0,
    rebal_every_n_bars: int = 1,
    rebal_offset: int = 0,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """
    Zero-lookahead portfolio simulator with configurable cost multiplier and rebalance cadence.
      - Target weight decided at close[t-1] is executed at t ONLY on rebalance bars
        ((t - 1 - rebal_offset) % rebal_every_n_bars == 0) AND when asset is open.
      - On non-rebalance bars (or closed-market bars), drifted weights are held with 0 turnover.
      - Spread+Slippage = cost_mult * 0.5 * spread_frac[t] * (1 + SLIP_FRAC) * |dw|.
      - Swap = cost_mult * dt_days[t] * (pos_w * sw_l[t-1] + neg_w * sw_s[t-1]).
    """
    n_bars, n_assets = uni.close.shape
    w_tgt = target_weights.to_numpy(dtype=float)
    ret = uni.ret.to_numpy(dtype=float)
    spr = uni.spread_frac.to_numpy(dtype=float)
    sw_l = uni.swap_long_frac.to_numpy(dtype=float)
    sw_s = uni.swap_short_frac.to_numpy(dtype=float)
    is_open = uni.is_open.to_numpy(dtype=bool)
    dt = uni.dt_days.to_numpy(dtype=float)

    gross_ret = np.zeros(n_bars, dtype=float)
    net_ret = np.zeros(n_bars, dtype=float)
    turnover = np.zeros(n_bars, dtype=float)

    w_prev_drifted = np.zeros(n_assets, dtype=float)

    for t in range(1, n_bars):
        is_rebal_bar = ((t - 1 - rebal_offset) % rebal_every_n_bars) == 0
        if is_rebal_bar:
            desired = w_tgt[t - 1]
            open_now = is_open[t]
            w_new = np.where(open_now, desired, w_prev_drifted)
        else:
            w_new = w_prev_drifted

        dw = np.abs(w_new - w_prev_drifted)
        to_bar = float(np.sum(dw))
        turnover[t] = to_bar

        tc = cost_mult * float(np.sum(dw * 0.5 * spr[t] * (1.0 + ecs.SLIP_FRAC)))

        pos_w = np.maximum(w_new, 0.0)
        neg_w = np.maximum(-w_new, 0.0)
        swap_pnl = cost_mult * float(dt[t] * np.sum(pos_w * sw_l[t - 1] + neg_w * sw_s[t - 1]))

        g_r = float(np.sum(w_new * ret[t]))
        n_r = g_r - tc + swap_pnl

        gross_ret[t] = g_r
        net_ret[t] = n_r

        denom = 1.0 + g_r
        if abs(denom) > 1e-8:
            w_prev_drifted = w_new * (1.0 + ret[t]) / denom
        else:
            w_prev_drifted = np.zeros(n_assets, dtype=float)

    idx = uni.close.index
    return (
        pd.Series(gross_ret, index=idx),
        pd.Series(net_ret, index=idx),
        pd.Series(turnover, index=idx),
    )


def calc_metrics_ext(
    rets: pd.Series,
    turnover: pd.Series,
    ann_factor: int,
    bars_per_day: int,
) -> dict[str, float]:
    """Compute Sharpe, CAGR, MaxDD, Sortino, Calmar, AnnVol, Daily Turnover, WinRate, t-stat."""
    r = rets.to_numpy(dtype=float)
    to = turnover.to_numpy(dtype=float)
    n = len(r)
    if n < 10:
        return {
            k: np.nan
            for k in [
                "sharpe",
                "cagr",
                "maxdd",
                "sortino",
                "calmar",
                "ann_vol",
                "turnover_day",
                "winrate",
                "tstat",
            ]
        }

    mean_r = float(np.mean(r))
    std_r = float(np.std(r, ddof=1))
    ann_vol = std_r * float(np.sqrt(ann_factor))
    sharpe = (mean_r / std_r * float(np.sqrt(ann_factor))) if std_r > 1e-12 else 0.0
    tstat = (mean_r / (std_r / float(np.sqrt(n)))) if std_r > 1e-12 else 0.0

    downside = np.minimum(r, 0.0)
    down_std = float(np.sqrt(np.mean(downside * downside)))
    sortino = (mean_r / down_std * float(np.sqrt(ann_factor))) if down_std > 1e-12 else 0.0

    eq = np.cumprod(1.0 + r)
    total_mult = float(eq[-1])
    cagr = (total_mult ** (ann_factor / n) - 1.0) if total_mult > 0 else -1.0

    peak = np.maximum.accumulate(eq)
    dd = eq / peak - 1.0
    maxdd = float(np.min(dd))
    calmar = (cagr / abs(maxdd)) if abs(maxdd) > 1e-12 else 0.0

    active = r[np.abs(r) > 1e-12]
    winrate = float(np.mean(active > 0)) if len(active) > 0 else 0.0
    turnover_day = float(np.mean(to) * bars_per_day)

    return {
        "sharpe": sharpe,
        "cagr": cagr,
        "maxdd": maxdd,
        "sortino": sortino,
        "calmar": calmar,
        "ann_vol": ann_vol,
        "turnover_day": turnover_day,
        "winrate": winrate,
        "tstat": tstat,
    }


def build_equal_weight_weights(
    uni: ecs.UniverseData,
    vol_target: float | None = None,
    vol_win: int = 20,
) -> pd.DataFrame:
    """Equal-weight 1/N across all 11 assets, optionally causally vol-targeted (cap=1.0)."""
    n_bars, n_assets = uni.close.shape
    w_base = np.full(n_assets, 1.0 / n_assets, dtype=float)
    w_arr = np.tile(w_base, (n_bars, 1))

    if vol_target is not None:
        r_arr = uni.ret.to_numpy(dtype=float)
        port_ret = r_arr @ w_base
        w_scaled = np.zeros_like(w_arr)
        for t in range(vol_win, n_bars):
            pv = float(np.std(port_ret[t - vol_win + 1 : t + 1], ddof=1) * np.sqrt(uni.ann_factor))
            scale = min(1.0, vol_target / pv) if pv > 1e-8 else 1.0
            w_scaled[t] = w_base * scale
        w_arr = w_scaled

    return pd.DataFrame(w_arr, index=uni.close.index, columns=uni.close.columns)


def build_risk_parity_weights(
    uni: ecs.UniverseData,
    vol_ann: pd.DataFrame,
    target_vol: float = 0.10,
    vol_win: int = 20,
) -> pd.DataFrame:
    """Inverse-vol Risk Parity across all 11 assets with causal portfolio vol target (cap=1.0)."""
    n_bars, n_assets = uni.close.shape
    v_arr = vol_ann.to_numpy(dtype=float)
    r_arr = uni.ret.to_numpy(dtype=float)
    w_arr = np.zeros((n_bars, n_assets), dtype=float)

    for t in range(vol_win, n_bars):
        row_v = v_arr[t]
        valid = np.isfinite(row_v) & (row_v > 1e-8)
        if np.sum(valid) == 0:
            continue
        inv_v = np.zeros(n_assets, dtype=float)
        inv_v[valid] = 1.0 / row_v[valid]
        w_base = inv_v / np.sum(inv_v)

        port_hist = r_arr[t - vol_win + 1 : t + 1] @ w_base
        port_vol = float(np.std(port_hist, ddof=1) * np.sqrt(uni.ann_factor))
        scale = min(1.0, target_vol / port_vol) if port_vol > 1e-8 else 1.0
        w_arr[t] = w_base * scale

    return pd.DataFrame(w_arr, index=uni.close.index, columns=uni.close.columns)


def build_single_asset_vol_target_weights(
    uni: ecs.UniverseData,
    symbol: str,
    vol_ann: pd.DataFrame,
    target_vol: float = 0.10,
    vol_win: int = 20,
) -> pd.DataFrame:
    """Single-asset Buy & Hold with causal 10% vol target (cap=1.0)."""
    n_bars, n_assets = uni.close.shape
    col_idx = ecs.SYMBOLS.index(symbol)
    v_arr = vol_ann[symbol].to_numpy(dtype=float)
    w_arr = np.zeros((n_bars, n_assets), dtype=float)

    for t in range(vol_win, n_bars):
        av = v_arr[t]
        if not np.isfinite(av) or av <= 1e-8:
            continue
        scale = min(1.0, target_vol / av)
        w_arr[t, col_idx] = scale

    return pd.DataFrame(w_arr, index=uni.close.index, columns=uni.close.columns)


def get_splits(uni: ecs.UniverseData) -> tuple[pd.DatetimeIndex, dict[str, pd.DatetimeIndex]]:
    """Exact v14 warmup (65d) and chronological splits."""
    warmup = 65 * uni.bars_per_day
    eval_idx = uni.close.index[warmup:]
    splits = {
        "IS": eval_idx[eval_idx < ecs.IS_END],
        "VALID": eval_idx[(eval_idx >= ecs.IS_END) & (eval_idx < ecs.VALID_END)],
        "HOLDOUT": eval_idx[eval_idx >= ecs.VALID_END],
    }
    return eval_idx, splits


def eval_strategy(
    name: str,
    freq: str,
    uni: ecs.UniverseData,
    w_tgt: pd.DataFrame,
    splits: dict[str, pd.DatetimeIndex],
    cost_mult: float = 1.0,
    rebal_every_n_bars: int = 1,
) -> tuple[dict[str, dict[str, float]], pd.Series]:
    """Simulate and compute metrics across IS, VALID, HOLDOUT."""
    _, n_ret, to = simulate_portfolio_ext(
        uni,
        w_tgt,
        cost_mult=cost_mult,
        rebal_every_n_bars=rebal_every_n_bars,
    )
    out: dict[str, dict[str, float]] = {}
    for sp_name, sp_idx in splits.items():
        out[sp_name] = calc_metrics_ext(
            n_ret.loc[sp_idx], to.loc[sp_idx], uni.ann_factor, uni.bars_per_day
        )
    return out, n_ret


def main() -> None:
    print("Loading D1 and H4 universes...")
    uni_d1 = ecs.load_universe("D1")
    uni_h4 = ecs.load_universe("H4")

    _, splits_d1 = get_splits(uni_d1)
    _, splits_h4 = get_splits(uni_h4)

    vol_win_d1 = 20 * uni_d1.bars_per_day
    vol_ann_d1 = uni_d1.ret.rolling(vol_win_d1).std(ddof=1) * np.sqrt(uni_d1.ann_factor)
    factors_d1 = ecs.compute_factors(uni_d1)

    vol_win_h4 = 20 * uni_h4.bars_per_day
    vol_ann_h4 = uni_h4.ret.rolling(vol_win_h4).std(ddof=1) * np.sqrt(uni_h4.ann_factor)
    factors_h4 = ecs.compute_factors(uni_h4)

    # ------------------------------------------------------------------
    # 1. Strict Benchmark Comparison (1x cost)
    # ------------------------------------------------------------------
    print("Running Section 1: Strict Benchmark Comparison...")
    w_d1_lo_top2 = ecs.build_long_only_vol_target_weights(
        mom_score=factors_d1["CS_Mom_20d"],
        ret_df=uni_d1.ret,
        vol_ann=vol_ann_d1,
        top_k=2,
        target_vol=0.10,
        require_pos_mom=False,
        vol_win=vol_win_d1,
        ann_factor=uni_d1.ann_factor,
    )
    w_d1_lo_top2_pm = ecs.build_long_only_vol_target_weights(
        mom_score=factors_d1["CS_Mom_20d"],
        ret_df=uni_d1.ret,
        vol_ann=vol_ann_d1,
        top_k=2,
        target_vol=0.10,
        require_pos_mom=True,
        vol_win=vol_win_d1,
        ann_factor=uni_d1.ann_factor,
    )
    w_h4_lo_top2 = ecs.build_long_only_vol_target_weights(
        mom_score=factors_h4["CS_Mom_20d"],
        ret_df=uni_h4.ret,
        vol_ann=vol_ann_h4,
        top_k=2,
        target_vol=0.10,
        require_pos_mom=False,
        vol_win=vol_win_h4,
        ann_factor=uni_h4.ann_factor,
    )
    w_h4_lo_top2_pm = ecs.build_long_only_vol_target_weights(
        mom_score=factors_h4["CS_Mom_20d"],
        ret_df=uni_h4.ret,
        vol_ann=vol_ann_h4,
        top_k=2,
        target_vol=0.10,
        require_pos_mom=True,
        vol_win=vol_win_h4,
        ann_factor=uni_h4.ann_factor,
    )

    w_d1_ew = build_equal_weight_weights(uni_d1, vol_target=None)
    w_d1_ew_vt10 = build_equal_weight_weights(uni_d1, vol_target=0.10, vol_win=vol_win_d1)
    w_d1_rp = build_risk_parity_weights(uni_d1, vol_ann_d1, target_vol=0.10, vol_win=vol_win_d1)
    w_h4_rp = build_risk_parity_weights(uni_h4, vol_ann_h4, target_vol=0.10, vol_win=vol_win_h4)

    w_d1_xau = build_single_asset_vol_target_weights(uni_d1, "XAUUSD", vol_ann_d1, 0.10, vol_win_d1)
    w_d1_nq = build_single_asset_vol_target_weights(uni_d1, "USA100", vol_ann_d1, 0.10, vol_win_d1)
    w_d1_btc = build_single_asset_vol_target_weights(uni_d1, "BTCUSD", vol_ann_d1, 0.10, vol_win_d1)

    bench_specs = [
        ("D1 `LO_Top2_VolTgt10` (v14)", "D1", uni_d1, w_d1_lo_top2, splits_d1, 1),
        ("H4 `LO_Top2_VolTgt10_PosMom` (v14)", "H4", uni_h4, w_h4_lo_top2_pm, splits_h4, 1),
        ("D1 `EW_11Asset_BH_Daily` (Unlevered)", "D1", uni_d1, w_d1_ew, splits_d1, 1),
        ("D1 `EW_11Asset_BH_Weekly` (Unlevered)", "D1", uni_d1, w_d1_ew, splits_d1, 5),
        ("D1 `EW_11Asset_VolTgt10` (Daily)", "D1", uni_d1, w_d1_ew_vt10, splits_d1, 1),
        ("D1 `RiskParity_11Asset_VolTgt10`", "D1", uni_d1, w_d1_rp, splits_d1, 1),
        ("H4 `RiskParity_11Asset_VolTgt10`", "H4", uni_h4, w_h4_rp, splits_h4, 1),
        ("D1 `XAUUSD_BH_VolTgt10`", "D1", uni_d1, w_d1_xau, splits_d1, 1),
        ("D1 `USA100_BH_VolTgt10`", "D1", uni_d1, w_d1_nq, splits_d1, 1),
        ("D1 `BTCUSD_BH_VolTgt10`", "D1", uni_d1, w_d1_btc, splits_d1, 1),
    ]

    bench_results: list[dict] = []
    daily_rets_map: dict[str, pd.Series] = {}
    for label, freq, uni, w_tgt, sp, reb in bench_specs:
        res_sp, n_ret = eval_strategy(
            label, freq, uni, w_tgt, sp, cost_mult=1.0, rebal_every_n_bars=reb
        )
        bench_results.append({"label": label, "freq": freq, "splits": res_sp})
        if freq == "D1":
            daily_rets_map[label] = n_ret

    ew_daily_ho_sh = bench_results[2]["splits"]["HOLDOUT"]["sharpe"]
    ew_weekly_ho_sh = bench_results[3]["splits"]["HOLDOUT"]["sharpe"]
    rp_d1_ho_sh = bench_results[5]["splits"]["HOLDOUT"]["sharpe"]

    # ------------------------------------------------------------------
    # 2. Full Parameter Plateau Grid (120 cells on H4, Zero Lookahead)
    # ------------------------------------------------------------------
    print("Running Section 2: Parameter Plateau Grid (120 cells x 2 variants)...")
    k_list = [1, 2, 3, 4]
    lb_list = [10, 15, 20, 30, 45, 60]
    reb_hours_list = [4, 12, 24, 48, 72]

    log_ret_h4 = np.log1p(uni_h4.ret)
    vol_20d_h4 = log_ret_h4.rolling(20 * uni_h4.bars_per_day).std(ddof=1).clip(lower=1e-8)

    mom_scores_h4: dict[int, pd.DataFrame] = {}
    for lb in lb_list:
        n_lb = lb * uni_h4.bars_per_day
        mom_scores_h4[lb] = log_ret_h4.rolling(n_lb).sum() / (vol_20d_h4 * np.sqrt(n_lb))

    grid_rows: list[dict] = []
    for req_pm, variant in [(False, "Unconstrained"), (True, "PosMom")]:
        for k in k_list:
            for lb in lb_list:
                w_tgt = ecs.build_long_only_vol_target_weights(
                    mom_score=mom_scores_h4[lb],
                    ret_df=uni_h4.ret,
                    vol_ann=vol_ann_h4,
                    top_k=k,
                    target_vol=0.10,
                    require_pos_mom=req_pm,
                    vol_win=vol_win_h4,
                    ann_factor=uni_h4.ann_factor,
                )
                for rh in reb_hours_list:
                    reb_bars = rh // 4
                    res_sp, _ = eval_strategy(
                        f"{variant}_K{k}_LB{lb}_R{rh}h",
                        "H4",
                        uni_h4,
                        w_tgt,
                        splits_h4,
                        cost_mult=1.0,
                        rebal_every_n_bars=reb_bars,
                    )
                    grid_rows.append(
                        {
                            "variant": variant,
                            "k": k,
                            "lb": lb,
                            "rebal_h": rh,
                            "is_sh": res_sp["IS"]["sharpe"],
                            "va_sh": res_sp["VALID"]["sharpe"],
                            "ho_sh": res_sp["HOLDOUT"]["sharpe"],
                            "ho_cagr": res_sp["HOLDOUT"]["cagr"],
                            "ho_mdd": res_sp["HOLDOUT"]["maxdd"],
                        }
                    )
    grid_df = pd.DataFrame(grid_rows)

    # ------------------------------------------------------------------
    # 3. Transaction Cost & Swap Stress-Test (1x, 2x, 3x)
    # ------------------------------------------------------------------
    print("Running Section 3: Cost & Swap Stress-Test (1x, 2x, 3x)...")
    stress_specs = [
        ("D1 `LO_Top2_VolTgt10`", uni_d1, w_d1_lo_top2, splits_d1),
        ("D1 `LO_Top2_VolTgt10_PosMom`", uni_d1, w_d1_lo_top2_pm, splits_d1),
        ("H4 `LO_Top2_VolTgt10`", uni_h4, w_h4_lo_top2, splits_h4),
        ("H4 `LO_Top2_VolTgt10_PosMom`", uni_h4, w_h4_lo_top2_pm, splits_h4),
        ("D1 `RiskParity_11Asset_VolTgt10`", uni_d1, w_d1_rp, splits_d1),
        ("D1 `EW_11Asset_BH_Daily`", uni_d1, w_d1_ew, splits_d1),
    ]
    stress_rows: list[dict] = []
    for label, uni, w_tgt, sp in stress_specs:
        for cm in [1.0, 2.0, 3.0]:
            res_sp, _ = eval_strategy(
                label, uni.freq, uni, w_tgt, sp, cost_mult=cm, rebal_every_n_bars=1
            )
            stress_rows.append({"label": label, "mult": cm, "splits": res_sp})

    # ------------------------------------------------------------------
    # 4. Attribution & Correlation Diagnostic
    # ------------------------------------------------------------------
    print("Computing Attribution & Correlation Diagnostics...")
    # Average held weight per asset in IS, VALID, HOLDOUT for D1 LO_Top2 and H4 LO_Top2_PM
    attr_d1 = {}
    for sp_name, sp_idx in splits_d1.items():
        # Weight decided at t-1 is held at t; shift(1) aligns with return bar t
        w_held = w_d1_lo_top2.shift(1).loc[sp_idx]
        attr_d1[sp_name] = w_held.mean(axis=0)

    attr_h4 = {}
    for sp_name, sp_idx in splits_h4.items():
        w_held = w_h4_lo_top2_pm.shift(1).loc[sp_idx]
        attr_h4[sp_name] = w_held.mean(axis=0)

    # Daily return correlations in VALID and HOLDOUT
    corr_df = pd.DataFrame(
        {
            "D1_LO_Top2": daily_rets_map["D1 `LO_Top2_VolTgt10` (v14)"],
            "D1_RiskParity": daily_rets_map["D1 `RiskParity_11Asset_VolTgt10`"],
            "D1_EW_VolTgt10": daily_rets_map["D1 `EW_11Asset_VolTgt10` (Daily)"],
            "D1_XAUUSD_VT10": daily_rets_map["D1 `XAUUSD_BH_VolTgt10`"],
            "D1_USA100_VT10": daily_rets_map["D1 `USA100_BH_VolTgt10`"],
            "D1_BTCUSD_VT10": daily_rets_map["D1 `BTCUSD_BH_VolTgt10`"],
        }
    )

    # ------------------------------------------------------------------
    # Format Report
    # ------------------------------------------------------------------
    lines: list[str] = []
    lines.append("# Phase 1A: Deep Stress-Test & Benchmark Audit of v14 Cross-Sectional Survivors")
    lines.append("")
    lines.append("## Methodology & Audit Controls")
    lines.append(
        "- **Universe (11 assets):** `XAUUSD, XAGUSD, EURUSD, USDJPY, GBPJPY, "
        "GER40, USA100, USA500, USOIL.S, BTCUSD, ETHUSD`."
    )
    lines.append(
        f"- **Chronological Splits (Zero Lookahead):** `IS < 2024-01-01` "
        f"({len(splits_d1['IS'])} D1 / {len(splits_h4['IS'])} H4 bars), "
        f"`VALID 2024-01-01..2025-06-30` "
        f"({len(splits_d1['VALID'])} D1 / {len(splits_h4['VALID'])} H4 bars), "
        f"`HOLDOUT >= 2025-07-01` "
        f"({len(splits_d1['HOLDOUT'])} D1 / {len(splits_h4['HOLDOUT'])} H4 bars)."
    )
    lines.append(
        f"- **Date Range Evaluated:** `{splits_d1['IS'][0].strftime('%Y-%m-%d')}` to "
        f"`{splits_d1['HOLDOUT'][-1].strftime('%Y-%m-%d')}` (after 65-day warmup)."
    )
    lines.append(
        "- **Cost Model (1x):** Half-spread + 15% slippage "
        "(`0.5 * spread_eff * point / close * 1.15 * |dw|`) + overnight swap "
        "(`dt_days * (w+ * swap_long + w- * swap_short) * point / close`)."
    )
    lines.append(
        "- **Sortino Definition:** Annualized "
        "`mean(r) / sqrt(mean(min(r, 0)^2)) * sqrt(ann_factor)`."
    )
    lines.append("")

    # Section 1
    lines.append("## 1. Strict Benchmark Comparison (Net of 1x Spread + Slippage + Swap)")
    lines.append("")
    lines.append(
        "| Strategy / Benchmark | Split | Net Sharpe | CAGR | MaxDD | "
        "Sortino | Calmar | Ann Vol | Turn/Day |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for b in bench_results:
        for sp_name in ["IS", "VALID", "HOLDOUT"]:
            m = b["splits"][sp_name]
            lines.append(
                f"| {b['label']} | {sp_name} | **{m['sharpe']:+.2f}** | {m['cagr']*100:+.2f}% | "
                f"{m['maxdd']*100:.2f}% | {m['sortino']:+.2f} | {m['calmar']:+.2f} | "
                f"{m['ann_vol']*100:.2f}% | {m['turnover_day']*100:.1f}% |"
            )
    lines.append("")

    # Section 2
    lines.append("## 2. Full Parameter Plateau Grid (120 Cells, H4 Universe, Zero Lookahead)")
    lines.append("")
    lines.append(
        "Grid: `K in [1, 2, 3, 4]` x `lookback_days in [10, 15, 20, 30, 45, 60]` x "
        "`rebal_hours in [4, 12, 24, 48, 72]` (120 cells per variant; vol window fixed at 20d)."
    )
    lines.append("")
    lines.append(
        f"| Variant | Cells | % HO Sh > 0 | % Beat EW Daily (`{ew_daily_ho_sh:+.2f}`) | "
        f"% Beat EW Weekly (`{ew_weekly_ho_sh:+.2f}`) | "
        f"% Beat RiskParity (`{rp_d1_ho_sh:+.2f}`) | HO Sh Median | HO Sh IQR | "
        "HO Sh Min..Max | VALID Sh Median |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for variant in ["Unconstrained", "PosMom"]:
        sub = grid_df[grid_df["variant"] == variant]
        n_cells = len(sub)
        pct_pos = (sub["ho_sh"] > 0).mean() * 100.0
        pct_ew_d = (sub["ho_sh"] > ew_daily_ho_sh).mean() * 100.0
        pct_ew_w = (sub["ho_sh"] > ew_weekly_ho_sh).mean() * 100.0
        pct_rp = (sub["ho_sh"] > rp_d1_ho_sh).mean() * 100.0
        q25, q50, q75 = np.percentile(sub["ho_sh"], [25, 50, 75])
        s_min, s_max = sub["ho_sh"].min(), sub["ho_sh"].max()
        va_med = sub["va_sh"].median()
        lines.append(
            f"| `LO_VolTgt10` ({variant}) | {n_cells} | {pct_pos:.1f}% | {pct_ew_d:.1f}% | "
            f"{pct_ew_w:.1f}% | {pct_rp:.1f}% | **{q50:+.2f}** | [{q25:+.2f}, {q75:+.2f}] | "
            f"[{s_min:+.2f}, {s_max:+.2f}] | {va_med:+.2f} |"
        )
    lines.append("")

    for variant in ["Unconstrained", "PosMom"]:
        for rh in [24, 4]:
            lines.append(
                f"### HOLDOUT Net Sharpe Heatmap: `LO_VolTgt10` ({variant}), `rebal={rh}h`"
            )
            lines.append("")
            sub = grid_df[(grid_df["variant"] == variant) & (grid_df["rebal_h"] == rh)]
            piv = sub.pivot(index="k", columns="lb", values="ho_sh")
            header = "| K \\ Lookback | " + " | ".join(f"{lb}d" for lb in lb_list) + " |"
            sep = "|---|" + "|".join("---:" for _ in lb_list) + "|"
            lines.append(header)
            lines.append(sep)
            for k in k_list:
                row_vals = " | ".join(f"{piv.loc[k, lb]:+.2f}" for lb in lb_list)
                lines.append(f"| K={k} | {row_vals} |")
            lines.append("")

    # Section 3
    lines.append("## 3. Transaction Cost & Swap Stress-Test (1x, 2x, 3x)")
    lines.append("")
    lines.append(
        "| Strategy | Cost Mult | IS Sh | IS CAGR | IS MaxDD | VALID Sh | VALID CAGR | "
        "VALID MaxDD | HOLDOUT Sh | HOLDOUT CAGR | HOLDOUT MaxDD |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in stress_rows:
        s_is = row["splits"]["IS"]
        s_va = row["splits"]["VALID"]
        s_ho = row["splits"]["HOLDOUT"]
        lines.append(
            f"| {row['label']} | {row['mult']:.0f}x | "
            f"{s_is['sharpe']:+.2f} | {s_is['cagr']*100:+.2f}% | {s_is['maxdd']*100:.2f}% | "
            f"{s_va['sharpe']:+.2f} | {s_va['cagr']*100:+.2f}% | {s_va['maxdd']*100:.2f}% | "
            f"**{s_ho['sharpe']:+.2f}** | {s_ho['cagr']*100:+.2f}% | {s_ho['maxdd']*100:.2f}% |"
        )
    lines.append("")

    # Section 4: Attribution & Correlation
    lines.append("## 4. Portfolio Attribution & Correlation Diagnostic")
    lines.append("")
    lines.append("### Average Held Weight (%) by Asset")
    lines.append("")
    lines.append(
        "| Asset | D1 `LO_Top2` IS | D1 `LO_Top2` VALID | D1 `LO_Top2` HOLDOUT | "
        "H4 `LO_Top2_PM` IS | H4 `LO_Top2_PM` VALID | H4 `LO_Top2_PM` HOLDOUT |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for sym in ecs.SYMBOLS:
        lines.append(
            f"| `{sym}` | {attr_d1['IS'][sym]*100:.1f}% | "
            f"{attr_d1['VALID'][sym]*100:.1f}% | {attr_d1['HOLDOUT'][sym]*100:.1f}% | "
            f"{attr_h4['IS'][sym]*100:.1f}% | {attr_h4['VALID'][sym]*100:.1f}% | "
            f"{attr_h4['HOLDOUT'][sym]*100:.1f}% |"
        )
    d1_sum = [attr_d1[sp].sum() * 100 for sp in ["IS", "VALID", "HOLDOUT"]]
    h4_sum = [attr_h4[sp].sum() * 100 for sp in ["IS", "VALID", "HOLDOUT"]]
    lines.append(
        f"| **Total Invested (rest Cash)** | **{d1_sum[0]:.1f}%** | **{d1_sum[1]:.1f}%** | "
        f"**{d1_sum[2]:.1f}%** | **{h4_sum[0]:.1f}%** | **{h4_sum[1]:.1f}%** | "
        f"**{h4_sum[2]:.1f}%** |"
    )
    lines.append("")

    lines.append("### Daily Net Return Correlation (`D1 LO_Top2_VolTgt10` vs Benchmarks)")
    lines.append("")
    lines.append("| Benchmark | IS Corr | VALID Corr | HOLDOUT Corr |")
    lines.append("|---|---:|---:|---:|")
    bench_cols = [
        "D1_RiskParity",
        "D1_EW_VolTgt10",
        "D1_XAUUSD_VT10",
        "D1_USA100_VT10",
        "D1_BTCUSD_VT10",
    ]
    for col in bench_cols:
        c_is = corr_df.loc[splits_d1["IS"], ["D1_LO_Top2", col]].corr().iloc[0, 1]
        c_va = corr_df.loc[splits_d1["VALID"], ["D1_LO_Top2", col]].corr().iloc[0, 1]
        c_ho = corr_df.loc[splits_d1["HOLDOUT"], ["D1_LO_Top2", col]].corr().iloc[0, 1]
        lines.append(f"| `{col}` | {c_is:+.3f} | {c_va:+.3f} | {c_ho:+.3f} |")
    lines.append("")

    report_text = "\n".join(lines)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report_text, encoding="utf-8")
    print(f"Saved report to {REPORT_PATH}")


if __name__ == "__main__":
    main()
