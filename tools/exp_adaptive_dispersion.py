#!/usr/bin/env python3
"""
Adaptive Dispersion & Eigenmode Absorption Ratio Lab (D1 + H1 Hybrid).

Follows docs/CHARTER.md:
  1. Causal Market State Representations on 11-asset D1 universe:
     - AR_60d: Rolling 60-day Eigenmode Absorption Ratio (fraction of total variance
       explained by top-2 eigenvalues of the 11-asset correlation matrix).
     - Disp_20d: Cross-sectional std of 20-day vol-normalized returns (CS_Mom_20d).
  2. Variants evaluated against D1 LO_Top2_VolTgt10 baseline across IS, VALID, HOLDOUT
     at 1x and 3x costs (spread + 15% slippage + swap):
     - Baseline_LO_Top2_VT10
     - FXCapped_LO_Top2_VT10 (max 1 FX pair in Top-2)
     - DispersionScaled_LO_Top2 (smooth 6%-12% VT via causal Disp_20d IS-percentile,
       and 0.5x de-leverage when AR_60d > IS_p85)
     - Adaptive_Hybrid_D1_H1 (causal 60d InvVol combining FXCapped_LO_Top2 +
       S3_Donch48_USA100_H1 + S1_Cont_BTCUSD_H1 with 1.0x gross leverage cap)
  3. 1,000-path Politis-Romano Stationary Block Bootstrap (L=10d, seed=42) on HOLDOUT.

Outputs:
  - reports/lab_adaptive_dispersion.md
"""
from __future__ import annotations

import subprocess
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

import audit_cross_sectional_deep as acsd  # noqa: E402
import audit_multi_strategy_portfolio as amsp  # noqa: E402
import exp_cross_sectional as ecs  # noqa: E402
import exp_multi_atr_convexity as ema  # noqa: E402

REPORT_PATH = ROOT / "reports" / "lab_adaptive_dispersion.md"
FX_SYMBOLS = {"EURUSD", "USDJPY", "GBPJPY"}
BOOTSTRAP_PATHS = 1000
BOOTSTRAP_BLOCK_LEN = 10.0
BOOTSTRAP_SEED = 42


def get_git_sha() -> str:
    """Return short git commit SHA for provenance."""
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        return out.strip()
    except Exception:
        return "unknown"


def compute_absorption_ratio(
    ret_df: pd.DataFrame,
    window: int = 60,
    n_components: int = 2,
) -> pd.Series:
    """Causal rolling fraction of total variance explained by top-k correlation eigenvalues."""
    r_arr = ret_df.to_numpy(dtype=float)
    n_bars = len(r_arr)
    ar = np.full(n_bars, np.nan, dtype=float)

    for t in range(window - 1, n_bars):
        win = r_arr[t - window + 1 : t + 1]
        std = np.std(win, axis=0, ddof=1)
        if np.any(std <= 1e-12):
            continue
        corr = np.corrcoef(win, rowvar=False)
        eigvals = np.linalg.eigvalsh(corr)
        eigvals = np.maximum(eigvals, 0.0)
        tot = float(np.sum(eigvals))
        if tot > 1e-12:
            ar[t] = float(np.sum(eigvals[-n_components:]) / tot)

    return pd.Series(ar, index=ret_df.index, name="AR_60d")


def compute_return_dispersion(mom_20d: pd.DataFrame) -> pd.Series:
    """Causal cross-sectional std of 20-day vol-normalized returns."""
    return mom_20d.std(axis=1, ddof=1).rename("Disp_20d")


def build_fx_capped_lo_weights(
    mom_score: pd.DataFrame,
    ret_df: pd.DataFrame,
    vol_ann: pd.DataFrame,
    top_k: int = 2,
    max_fx: int = 1,
    target_vol: float = 0.10,
    vol_win: int = 20,
    ann_factor: int = 252,
) -> pd.DataFrame:
    """Long-Only Top-K inverse-vol weighted with max_fx cap and causal 10% vol target (cap=1.0)."""
    s_arr = mom_score.to_numpy(dtype=float)
    v_arr = vol_ann.to_numpy(dtype=float)
    r_arr = ret_df.to_numpy(dtype=float)
    w_arr = np.zeros_like(s_arr)
    is_fx = np.array([sym in FX_SYMBOLS for sym in mom_score.columns], dtype=bool)

    for t in range(vol_win, len(mom_score)):
        row_s = s_arr[t]
        row_v = v_arr[t]
        valid = np.isfinite(row_s) & np.isfinite(row_v) & (row_v > 1e-8)
        if np.sum(valid) < top_k:
            continue
        idx_valid = np.where(valid)[0]
        # Descending order of momentum score
        order_desc = idx_valid[np.argsort(row_s[idx_valid])[::-1]]

        chosen: list[int] = []
        fx_count = 0
        for idx in order_desc:
            if is_fx[idx]:
                if fx_count >= max_fx:
                    continue
                fx_count += 1
            chosen.append(int(idx))
            if len(chosen) == top_k:
                break

        if not chosen:
            continue

        top_idx = np.array(chosen, dtype=int)
        slot_frac = len(top_idx) / float(top_k)
        inv_v = 1.0 / row_v[top_idx]
        w_base = np.zeros(len(mom_score.columns), dtype=float)
        w_base[top_idx] = slot_frac * inv_v / np.sum(inv_v)

        port_hist = r_arr[t - vol_win + 1 : t + 1] @ w_base
        port_vol = float(np.std(port_hist, ddof=1) * np.sqrt(ann_factor))
        scale = min(1.0, target_vol / port_vol) if port_vol > 1e-8 else 1.0
        w_arr[t] = w_base * scale

    return pd.DataFrame(w_arr, index=mom_score.index, columns=mom_score.columns)


def build_dispersion_scaled_lo_weights(
    mom_score: pd.DataFrame,
    ret_df: pd.DataFrame,
    vol_ann: pd.DataFrame,
    ar_60d: pd.Series,
    disp_20d: pd.Series,
    is_eval_idx: pd.DatetimeIndex,
    top_k: int = 2,
    vt_low: float = 0.06,
    vt_high: float = 0.12,
    ar_quantile: float = 0.85,
    ar_deleverage: float = 0.5,
    vol_win: int = 20,
    ann_factor: int = 252,
) -> tuple[pd.DataFrame, dict[str, float]]:
    """
    Long-Only Top-2 with:
      - Smooth vol target in [vt_low, vt_high] from causal Disp_20d IS-percentile.
      - 0.5x de-leverage when AR_60d > IS_p85 (thresholds frozen strictly on IS).
    """
    disp_is = disp_20d.loc[is_eval_idx].dropna().to_numpy(dtype=float)
    ar_is = ar_60d.loc[is_eval_idx].dropna().to_numpy(dtype=float)
    ar_thresh = float(np.quantile(ar_is, ar_quantile))

    s_arr = mom_score.to_numpy(dtype=float)
    v_arr = vol_ann.to_numpy(dtype=float)
    r_arr = ret_df.to_numpy(dtype=float)
    ar_arr = ar_60d.to_numpy(dtype=float)
    disp_arr = disp_20d.to_numpy(dtype=float)
    w_arr = np.zeros_like(s_arr)

    for t in range(vol_win, len(mom_score)):
        row_s = s_arr[t]
        row_v = v_arr[t]
        valid = np.isfinite(row_s) & np.isfinite(row_v) & (row_v > 1e-8)
        if np.sum(valid) < top_k:
            continue

        idx_valid = np.where(valid)[0]
        order = idx_valid[np.argsort(row_s[idx_valid])]
        top_idx = order[-top_k:]

        inv_v = 1.0 / row_v[top_idx]
        w_base = np.zeros(len(mom_score.columns), dtype=float)
        w_base[top_idx] = inv_v / np.sum(inv_v)

        # Causal dispersion percentile relative to frozen IS distribution
        d_val = disp_arr[t]
        if np.isfinite(d_val):
            p_disp = float(np.mean(disp_is <= d_val))
        else:
            p_disp = 0.5
        vt_t = vt_low + (vt_high - vt_low) * p_disp

        port_hist = r_arr[t - vol_win + 1 : t + 1] @ w_base
        port_vol = float(np.std(port_hist, ddof=1) * np.sqrt(ann_factor))
        scale = min(1.0, vt_t / port_vol) if port_vol > 1e-8 else 1.0

        # Causal systemic fragility de-leverage
        ar_val = ar_arr[t]
        if np.isfinite(ar_val) and ar_val > ar_thresh:
            scale *= ar_deleverage

        w_arr[t] = w_base * scale

    calib_info = {
        "ar_is_p85": ar_thresh,
        "disp_is_p10": float(np.quantile(disp_is, 0.10)),
        "disp_is_p50": float(np.quantile(disp_is, 0.50)),
        "disp_is_p90": float(np.quantile(disp_is, 0.90)),
    }
    return pd.DataFrame(w_arr, index=mom_score.index, columns=mom_score.columns), calib_info


def run_h1_sleeves(
    daily_idx: pd.DatetimeIndex,
    cost_mult: float = 1.0,
) -> tuple[pd.Series, pd.Series]:
    """Run S3_Donch48_USA100_H1 and S1_Cont_BTCUSD_H1 aligned to unified daily index."""
    specs = {sym: ema.load_spec(sym) for sym in ("USA100", "BTCUSD")}
    bars_map = {sym: ema.load_bars(sym, specs[sym]) for sym in ("USA100", "BTCUSD")}

    b_usa_h1 = bars_map["USA100"]["H1"]
    sig_s3 = ema.build_signals_setup3(b_usa_h1, lookback=48)
    _, r_s3 = amsp.simulate_convexity_with_mtm(
        b_usa_h1,
        sig_s3,
        specs["USA100"],
        sl_atr=2.0,
        trail_atr=2.0,
        trail_act_atr=0.0,
        max_hold_bars=72,
        entry_blocked=None,
        cost_mult=cost_mult,
    )

    b_btc_h1 = bars_map["BTCUSD"]["H1"]
    sig_s1 = ema.build_signals_setup1(b_btc_h1, fade=False)
    _, r_s1 = amsp.simulate_convexity_with_mtm(
        b_btc_h1,
        sig_s1,
        specs["BTCUSD"],
        sl_atr=2.0,
        trail_atr=1.5,
        trail_act_atr=1.5,
        max_hold_bars=24,
        entry_blocked=None,
        cost_mult=cost_mult,
    )

    s3_daily = amsp.align_bar_r_to_daily(r_s3, daily_idx)
    s1_daily = amsp.align_bar_r_to_daily(r_s1, daily_idx)
    return s3_daily, s1_daily


def build_invvol_capped_hybrid(
    sleeve_df: pd.DataFrame,
    d1_turnover: pd.Series,
    vol_win: int = 60,
    target_vol: float = 0.10,
    max_leverage: float = 1.0,
) -> tuple[pd.Series, pd.Series, pd.DataFrame]:
    """
    Combine sleeves using strictly causal 60d InvVol with 1.0x gross leverage cap.
    Returns (daily_ret, daily_turnover, weights_df).
    """
    r_arr = sleeve_df.to_numpy(dtype=float)
    n_days, n_strat = r_arr.shape
    idx = sleeve_df.index

    r_hyb = np.zeros(n_days, dtype=float)
    w_hist = np.zeros((n_days, n_strat), dtype=float)
    to_hyb = np.zeros(n_days, dtype=float)

    # Warmup first vol_win days with equal-weight (1/3 each, gross=1.0)
    w_ew = np.full(n_strat, 1.0 / n_strat, dtype=float)
    for t in range(vol_win):
        w_hist[t] = w_ew
        r_hyb[t] = float(r_arr[t] @ w_ew)

    for t in range(vol_win, n_days):
        win = r_arr[t - vol_win : t]  # strictly < t
        vols = np.std(win, axis=0, ddof=1) * np.sqrt(amsp.ANN_FACTOR)
        vols = np.clip(vols, 1e-4, None)

        w_raw = (1.0 / vols) / np.sum(1.0 / vols)
        port_vol = float(np.std(win @ w_raw, ddof=1) * np.sqrt(amsp.ANN_FACTOR))
        scale = min(max_leverage, target_vol / port_vol) if port_vol > 1e-6 else 1.0
        w_t = w_raw * scale
        w_hist[t] = w_t
        r_hyb[t] = float(r_arr[t] @ w_t)

        # Daily sleeve rebalance turnover + weighted D1 underlying turnover
        rebal_to = float(np.sum(np.abs(w_t - w_hist[t - 1])))
        to_hyb[t] = rebal_to + float(w_t[0] * d1_turnover.iloc[t])

    w_df = pd.DataFrame(w_hist, index=idx, columns=sleeve_df.columns)
    return pd.Series(r_hyb, index=idx), pd.Series(to_hyb, index=idx), w_df


def regime_diagnostics_is_valid(
    base_ret: pd.Series,
    ar_60d: pd.Series,
    disp_20d: pd.Series,
    splits: dict[str, pd.DatetimeIndex],
    ar_is_p85: float,
) -> list[dict[str, object]]:
    """Observe Baseline_LO_Top2_VT10 performance by AR_60d and Disp_20d on IS & VALID."""
    rows: list[dict[str, object]] = []
    disp_is_med = float(disp_20d.loc[splits["IS"]].median())

    for sp in ("IS", "VALID"):
        idx = splits[sp]
        r_sp = base_ret.loc[idx]
        ar_sp = ar_60d.loc[idx]
        dp_sp = disp_20d.loc[idx]

        masks = [
            ("AR_60d <= IS_p85 (Normal)", ar_sp <= ar_is_p85),
            ("AR_60d > IS_p85 (Fragile)", ar_sp > ar_is_p85),
            ("Disp_20d <= IS_med (Compressed)", dp_sp <= disp_is_med),
            ("Disp_20d > IS_med (Dispersed)", dp_sp > disp_is_med),
        ]
        for label, mask in masks:
            sub = r_sp.loc[mask]
            n = len(sub)
            if n < 5:
                sh = np.nan
                ann_ret = np.nan
                ann_vol = np.nan
            else:
                mu = float(sub.mean())
                sd = float(sub.std(ddof=1))
                sh = (mu / sd * np.sqrt(252)) if sd > 1e-12 else 0.0
                ann_ret = mu * 252
                ann_vol = sd * np.sqrt(252)
            rows.append(
                {
                    "split": sp,
                    "regime": label,
                    "n_days": n,
                    "sharpe": sh,
                    "ann_ret": ann_ret,
                    "ann_vol": ann_vol,
                }
            )
    return rows


def pct_fmt(x: float) -> str:
    return f"{x * 100:+.2f}%" if np.isfinite(x) else "N/A"


def pct_abs_fmt(x: float) -> str:
    return f"{x * 100:.1f}%" if np.isfinite(x) else "N/A"


def num_fmt(x: float) -> str:
    return f"{x:+.2f}" if np.isfinite(x) else "N/A"


def main() -> None:
    print("1. Loading 11-asset D1 universe...")
    uni_d1 = ecs.load_universe("D1")
    _, splits_d1 = acsd.get_splits(uni_d1)

    vol_win_d1 = 20 * uni_d1.bars_per_day
    vol_ann_d1 = uni_d1.ret.rolling(vol_win_d1).std(ddof=1) * np.sqrt(uni_d1.ann_factor)
    factors_d1 = ecs.compute_factors(uni_d1)
    mom_20d = factors_d1["CS_Mom_20d"]

    print("2. Computing causal market state representations (AR_60d, Disp_20d)...")
    ar_60d = compute_absorption_ratio(uni_d1.ret, window=60, n_components=2)
    disp_20d = compute_return_dispersion(mom_20d)

    print("3. Building D1 target weight matrices...")
    w_base = ecs.build_long_only_vol_target_weights(
        mom_20d,
        uni_d1.ret,
        vol_ann_d1,
        top_k=2,
        target_vol=0.10,
        require_pos_mom=False,
        vol_win=vol_win_d1,
        ann_factor=uni_d1.ann_factor,
    )
    w_fxcapped = build_fx_capped_lo_weights(
        mom_20d,
        uni_d1.ret,
        vol_ann_d1,
        top_k=2,
        max_fx=1,
        target_vol=0.10,
        vol_win=vol_win_d1,
        ann_factor=uni_d1.ann_factor,
    )
    w_dispscaled, calib_info = build_dispersion_scaled_lo_weights(
        mom_20d,
        uni_d1.ret,
        vol_ann_d1,
        ar_60d=ar_60d,
        disp_20d=disp_20d,
        is_eval_idx=splits_d1["IS"],
        top_k=2,
        vt_low=0.06,
        vt_high=0.12,
        ar_quantile=0.85,
        ar_deleverage=0.5,
        vol_win=vol_win_d1,
        ann_factor=uni_d1.ann_factor,
    )

    print("4. Simulating D1 variants and H1 sleeves at 1x and 3x costs...")
    d1_variants = {
        "Baseline_LO_Top2_VT10": w_base,
        "FXCapped_LO_Top2_VT10": w_fxcapped,
        "DispersionScaled_LO_Top2": w_dispscaled,
    }

    all_metrics: dict[tuple[str, float], dict[str, dict[str, float]]] = {}
    all_rets: dict[tuple[str, float], pd.Series] = {}
    d1_turnovers: dict[str, pd.Series] = {}

    for cost_mult in (1.0, 3.0):
        for name, w_df in d1_variants.items():
            _, n_ret, to = acsd.simulate_portfolio_ext(uni_d1, w_df, cost_mult=cost_mult)
            if cost_mult == 1.0:
                d1_turnovers[name] = to
            all_rets[(name, cost_mult)] = n_ret
            all_metrics[(name, cost_mult)] = {
                sp: acsd.calc_metrics_ext(n_ret.loc[idx], to.loc[idx], 252, 1)
                for sp, idx in splits_d1.items()
            }

        # Hybrid sleeves at matching cost_mult
        s3_daily, s1_daily = run_h1_sleeves(uni_d1.close.index, cost_mult=cost_mult)
        fx_ret = all_rets[("FXCapped_LO_Top2_VT10", cost_mult)]
        sleeve_df = pd.DataFrame(
            {
                "FXCapped_LO_Top2": fx_ret,
                "S3_Donch48_USA100_H1": s3_daily,
                "S1_Cont_BTCUSD_H1": s1_daily,
            },
            index=uni_d1.close.index,
        )
        hyb_ret, hyb_to, hyb_w = build_invvol_capped_hybrid(
            sleeve_df,
            d1_turnover=d1_turnovers["FXCapped_LO_Top2_VT10"],
            vol_win=60,
            target_vol=0.10,
            max_leverage=1.0,
        )
        if cost_mult == 1.0:
            hyb_weights_1x = hyb_w
        all_rets[("Adaptive_Hybrid_D1_H1", cost_mult)] = hyb_ret
        all_metrics[("Adaptive_Hybrid_D1_H1", cost_mult)] = {
            sp: acsd.calc_metrics_ext(hyb_ret.loc[idx], hyb_to.loc[idx], 252, 1)
            for sp, idx in splits_d1.items()
        }

    # Observe IS & VALID regime diagnostics
    regime_rows = regime_diagnostics_is_valid(
        all_rets[("Baseline_LO_Top2_VT10", 1.0)],
        ar_60d,
        disp_20d,
        splits_d1,
        ar_is_p85=calib_info["ar_is_p85"],
    )

    print("5. Running 1,000-path Stationary Block Bootstrap on HOLDOUT...")
    ho_idx = splits_d1["HOLDOUT"]
    variant_names = [
        "Baseline_LO_Top2_VT10",
        "FXCapped_LO_Top2_VT10",
        "DispersionScaled_LO_Top2",
        "Adaptive_Hybrid_D1_H1",
    ]
    boot_results: dict[str, dict[str, np.ndarray]] = {}
    for name in variant_names:
        r_ho = all_rets[(name, 1.0)].loc[ho_idx].to_numpy(dtype=float)
        boot_results[name] = amsp.stationary_block_bootstrap(
            r_ho,
            n_paths=BOOTSTRAP_PATHS,
            mean_block_len=BOOTSTRAP_BLOCK_LEN,
            seed=BOOTSTRAP_SEED,
        )

    # FX exposure attribution check
    fx_cols = ["EURUSD", "USDJPY", "GBPJPY"]
    jpy_cols = ["USDJPY", "GBPJPY"]

    # Build Markdown report
    git_sha = get_git_sha()
    lines: list[str] = [
        "# Adaptive Dispersion & Eigenmode Absorption Ratio Lab (`D1` + `H1` Hybrid)",
        "",
        "## Provenance & Methodology",
        f"- **Git Commit:** `{git_sha}`",
        (
            f"- **Data Range:** `{uni_d1.close.index[0].date()}` to "
            f"`{uni_d1.close.index[-1].date()}` (`11` assets, `1207` D1 bars after `65d` warmup)"
        ),
        (
            "- **Chronological Splits (Zero Lookahead):** `IS < 2024-01-01` (`471d`), "
            "`VALID 2024-01-01..2025-06-30` (`379d`), `HOLDOUT >= 2025-07-01` (`357d`)"
        ),
        (
            "- **Cost Model (`1x`):** Half-spread + `15%` slippage + overnight swap "
            "(`data/*_spec.csv`); `3x` scales spread, slippage, and swap terms by `3.0`."
        ),
        (
            f"- **IS-Frozen Regime Calibration (`< 2024-01-01`):** "
            f"`AR_60d IS_p85 = {calib_info['ar_is_p85']:.4f}`, "
            f"`Disp_20d IS_p10/p50/p90 = {calib_info['disp_is_p10']:.3f} / "
            f"{calib_info['disp_is_p50']:.3f} / {calib_info['disp_is_p90']:.3f}`"
        ),
        "",
        "## 1. Observe & Invent (`IS` & `VALID` Only — Zero HOLDOUT Peeking)",
        "",
        "### Market State Representations",
        (
            "- **Eigenmode Absorption Ratio (`AR_60d`):** Rolling 60-day fraction of total "
            "variance explained by top-2 eigenvalues of the 11-asset correlation matrix "
            "(high `AR_60d` = crowded macro synchronization / systemic fragility)."
        ),
        (
            "- **Cross-Asset Return Dispersion (`Disp_20d`):** Cross-sectional std of 20-day "
            "vol-normalized returns (`CS_Mom_20d`). High dispersion = rich cross-sectional "
            "alpha separation; low dispersion = compressed noise."
        ),
        "",
        "### `Baseline_LO_Top2_VT10` Regime Conditioning (`IS` & `VALID`)",
        "| Split | Regime | Days | Ann Sharpe | Ann Ret | Ann Vol |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for row in regime_rows:
        lines.append(
            f"| {row['split']} | {row['regime']} | {row['n_days']} | "
            f"{num_fmt(float(row['sharpe']))} | {pct_fmt(float(row['ann_ret']))} | "
            f"{pct_abs_fmt(float(row['ann_vol']))} |"
        )

    lines.extend(
        [
            "",
            "### FX / JPY Carry Concentration Check (`Average Held Weight %`)",
            (
                "| Variant | Split | `USDJPY + GBPJPY` | "
                "All FX (`EURUSD+USDJPY+GBPJPY`) | Total Invested |"
            ),
            "|---|---|---:|---:|---:|",
        ]
    )
    for name in ("Baseline_LO_Top2_VT10", "FXCapped_LO_Top2_VT10", "DispersionScaled_LO_Top2"):
        w_df = d1_variants[name]
        for sp in ("IS", "VALID", "HOLDOUT"):
            w_sp = w_df.loc[splits_d1[sp]]
            jpy_w = float(w_sp[jpy_cols].sum(axis=1).mean())
            fx_w = float(w_sp[fx_cols].sum(axis=1).mean())
            tot_w = float(w_sp.sum(axis=1).mean())
            lines.append(
                f"| `{name}` | {sp} | {pct_abs_fmt(jpy_w)} | "
                f"{pct_abs_fmt(fx_w)} | {pct_abs_fmt(tot_w)} |"
            )

    lines.extend(
        [
            "",
            "## 2. Full Variant Comparison (`IS` / `VALID` / `HOLDOUT`, `1x` & `3x` Costs)",
            "",
            (
                "| Variant | Split | `1x` Sharpe | Sortino | CAGR | MaxDD | "
                "Calmar | Turn/Day | `3x` Sharpe | `3x` CAGR | `3x` MaxDD |"
            ),
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for name in variant_names:
        for sp in ("IS", "VALID", "HOLDOUT"):
            m1 = all_metrics[(name, 1.0)][sp]
            m3 = all_metrics[(name, 3.0)][sp]
            lines.append(
                f"| `{name}` | {sp} | **{num_fmt(m1['sharpe'])}** | {num_fmt(m1['sortino'])} | "
                f"{pct_fmt(m1['cagr'])} | {pct_fmt(m1['maxdd'])} | {num_fmt(m1['calmar'])} | "
                f"{pct_abs_fmt(m1['turnover_day'])} | **{num_fmt(m3['sharpe'])}** | "
                f"{pct_fmt(m3['cagr'])} | {pct_fmt(m3['maxdd'])} |"
            )

    lines.extend(
        [
            "",
            "### `Adaptive_Hybrid_D1_H1` Average Causal Sleeve Weights (1.0x Gross Cap)",
            (
                "| Split | `FXCapped_LO_Top2` | `S3_Donch48_USA100_H1` | "
                "`S1_Cont_BTCUSD_H1` | Gross Leverage |"
            ),
            "|---|---:|---:|---:|---:|",
        ]
    )
    for sp in ("IS", "VALID", "HOLDOUT"):
        w_sp = hyb_weights_1x.loc[splits_d1[sp]]
        w0 = float(w_sp["FXCapped_LO_Top2"].mean())
        w1 = float(w_sp["S3_Donch48_USA100_H1"].mean())
        w2 = float(w_sp["S1_Cont_BTCUSD_H1"].mean())
        lines.append(f"| {sp} | {w0:.3f} | {w1:.3f} | {w2:.3f} | {w0 + w1 + w2:.2f}x |")

    lines.extend(
        [
            "",
            (
                "## 3. `1,000-Path` Stationary Block Bootstrap on `HOLDOUT` "
                "(`L=10d`, `seed=42`, `1x` Cost)"
            ),
            "",
            (
                "| Variant | Sh P05 | Sh P50 | Sh P95 | MaxDD P05 | MaxDD P50 | "
                "MaxDD P95 | CAGR P05 | CAGR P50 | CAGR P95 |"
            ),
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for name in variant_names:
        b = boot_results[name]
        sh_p05, sh_p50, sh_p95 = np.percentile(b["sharpe"], [5, 50, 95])
        dd_p05, dd_p50, dd_p95 = np.percentile(b["maxdd"], [5, 50, 95])
        cg_p05, cg_p50, cg_p95 = np.percentile(b["cagr"], [5, 50, 95])
        lines.append(
            f"| `{name}` | {num_fmt(sh_p05)} | **{num_fmt(sh_p50)}** | {num_fmt(sh_p95)} | "
            f"{pct_fmt(dd_p05)} | {pct_fmt(dd_p50)} | {pct_fmt(dd_p95)} | "
            f"{pct_fmt(cg_p05)} | {pct_fmt(cg_p50)} | {pct_fmt(cg_p95)} |"
        )

    lines.append("")
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"Report written to {REPORT_PATH}")


if __name__ == "__main__":
    main()
