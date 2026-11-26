#!/usr/bin/env python3
"""
Adaptive_Hybrid_V2_D1_H1: 2-Sleeve Remediated Strategy Revalidation.

Independently computes the exact historical performance of the 2-sleeve remediated
strategy (`Adaptive_Hybrid_V2_D1_H1`):
  - Sleeve 1: `D1_FXCapped_LO_Top2` (11-asset D1 universe, 20d vol-normalized
    momentum, max 1 FX pair in Top-2, inverse-vol sizing, 10% vol target)
  - Sleeve 2: `S3_Donch48_USA100_H1` (ATR14/ATR96 < 0.85 + 48h Donchian breakout)
  - Explicitly EXCLUDES `S1_Cont_BTCUSD_H1` per Track 4 Adversarial Review.

Uses:
  - Fixed `% p.a.` swap in `exp_cross_sectional.py` (`contract_size < 50.0`).
  - Causal 60d InvVol sleeve allocation with strict 1.0x gross leverage cap.
  - Chronological splits: IS (<2024-01-01), VALID (2024-01-01..2025-06-30),
    HOLDOUT (>=2025-07-01).
  - 1x and 3x cost stress tests (spread + 15% slippage + swap).
  - 1,000-path Stationary & Moving-Block Bootstrap (L=5, 10, 20, 40; seed=42) on HOLDOUT.
  - Direct side-by-side comparison vs 3-sleeve `Adaptive_Hybrid_D1_H1` (current & preserved).

Outputs:
  - reports/lab_adaptive_hybrid_v2.md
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
import exp_adaptive_dispersion as ead  # noqa: E402
import exp_cross_sectional as ecs  # noqa: E402

REPORT_PATH = ROOT / "reports" / "lab_adaptive_hybrid_v2.md"
ANN_FACTOR = 252
BOOTSTRAP_PATHS = 1000
BOOTSTRAP_SEED = 42
BLOCK_LENGTHS = (5, 10, 20, 40)

# Preserved 3-sleeve historical metrics from reports/lab_adaptive_dispersion.md (git 3c979fe)
PRESERVED_3SLEEVE = {
    "IS": {
        "sh1": 1.71,
        "sort1": 3.76,
        "cagr1": 0.1340,
        "mdd1": -0.0460,
        "calmar1": 2.92,
        "to1": 0.129,
        "sh3": 1.07,
        "cagr3": 0.0809,
        "mdd3": -0.0530,
    },
    "VALID": {
        "sh1": 1.92,
        "sort1": 3.83,
        "cagr1": 0.1279,
        "mdd1": -0.0324,
        "calmar1": 3.94,
        "to1": 0.126,
        "sh3": 1.18,
        "cagr3": 0.0757,
        "mdd3": -0.0452,
    },
    "HOLDOUT": {
        "sh1": 1.91,
        "sort1": 3.64,
        "cagr1": 0.1257,
        "mdd1": -0.0294,
        "calmar1": 4.27,
        "to1": 0.117,
        "sh3": 1.03,
        "cagr3": 0.0643,
        "mdd3": -0.0375,
    },
}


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


def moving_block_bootstrap(
    rets: np.ndarray,
    n_paths: int = 1000,
    block_len: int = 10,
    seed: int = 42,
) -> dict[str, np.ndarray]:
    """Kunsch (1989) Moving-Block Bootstrap on 1D daily return array."""
    rng = np.random.default_rng(seed)
    t_len = len(rets)
    n_blocks_avail = t_len - block_len + 1
    if n_blocks_avail <= 0:
        raise ValueError(f"block_len={block_len} exceeds series length={t_len}")

    n_draw = int(np.ceil(t_len / block_len))
    sharpes = np.zeros(n_paths, dtype=float)
    maxdds = np.zeros(n_paths, dtype=float)
    cagrs = np.zeros(n_paths, dtype=float)

    for b in range(n_paths):
        starts = rng.integers(0, n_blocks_avail, size=n_draw)
        chunks = [rets[s : s + block_len] for s in starts]
        path = np.concatenate(chunks)[:t_len]

        mu = float(np.mean(path))
        sd = float(np.std(path, ddof=1))
        sharpes[b] = (mu / sd * np.sqrt(ANN_FACTOR)) if sd > 1e-12 else 0.0
        eq = np.cumprod(1.0 + path)
        cagrs[b] = (float(eq[-1]) ** (ANN_FACTOR / t_len) - 1.0) if eq[-1] > 0 else -1.0
        peak = np.maximum.accumulate(eq)
        maxdds[b] = float(np.min(eq / peak - 1.0))

    return {"sharpe": sharpes, "maxdd": maxdds, "cagr": cagrs}


def calc_series_stats(rets: pd.Series) -> dict[str, float]:
    """Compute N, Sharpe, CAGR, MaxDD, AnnVol for a daily return slice."""
    r = rets.to_numpy(dtype=float)
    n = len(r)
    if n < 5:
        return {
            "n": float(n),
            "sharpe": np.nan,
            "cagr": np.nan,
            "maxdd": np.nan,
            "ann_vol": np.nan,
        }
    mu = float(np.mean(r))
    sd = float(np.std(r, ddof=1))
    sharpe = (mu / sd * np.sqrt(ANN_FACTOR)) if sd > 1e-12 else 0.0
    ann_vol = sd * np.sqrt(ANN_FACTOR)
    eq = np.cumprod(1.0 + r)
    cagr = (float(eq[-1]) ** (ANN_FACTOR / n) - 1.0) if eq[-1] > 0 else -1.0
    peak = np.maximum.accumulate(eq)
    maxdd = float(np.min(eq / peak - 1.0))
    return {
        "n": float(n),
        "sharpe": sharpe,
        "cagr": cagr,
        "maxdd": maxdd,
        "ann_vol": ann_vol,
    }


def compute_sleeve_attribution(
    sleeve_df: pd.DataFrame,
    weights_df: pd.DataFrame,
    hyb_ret: pd.Series,
    idx: pd.DatetimeIndex,
) -> dict[str, dict[str, float]]:
    """Compute weight, return contribution, and variance contribution per sleeve."""
    s_sub = sleeve_df.loc[idx]
    w_sub = weights_df.loc[idx]
    p_sub = hyb_ret.loc[idx]

    contrib = w_sub * s_sub
    tot_ret_sum = float(p_sub.sum())
    port_var = float(np.var(p_sub.to_numpy(dtype=float), ddof=1))

    out: dict[str, dict[str, float]] = {}
    for col in sleeve_df.columns:
        c_col = contrib[col]
        ann_contrib = float(c_col.mean() * ANN_FACTOR)
        cum_contrib = float(np.prod(1.0 + c_col.to_numpy(dtype=float)) - 1.0)
        pct_ret = float(c_col.sum() / tot_ret_sum) if abs(tot_ret_sum) > 1e-12 else np.nan
        if port_var > 1e-12:
            cov_p = float(
                np.cov(c_col.to_numpy(dtype=float), p_sub.to_numpy(dtype=float), ddof=1)[0, 1]
            )
            pct_var = cov_p / port_var
        else:
            pct_var = np.nan
        out[col] = {
            "avg_weight": float(w_sub[col].mean()),
            "min_weight": float(w_sub[col].min()),
            "max_weight": float(w_sub[col].max()),
            "ann_ret_contrib": ann_contrib,
            "cum_ret_contrib": cum_contrib,
            "pct_ret_contrib": pct_ret,
            "pct_var_contrib": pct_var,
        }
    return out


def pct_fmt(x: float) -> str:
    return f"{x * 100:+.2f}%" if np.isfinite(x) else "N/A"


def pct_abs_fmt(x: float) -> str:
    return f"{x * 100:.1f}%" if np.isfinite(x) else "N/A"


def num_fmt(x: float) -> str:
    return f"{x:+.2f}" if np.isfinite(x) else "N/A"


def main() -> None:
    print("1. Loading 11-asset D1 universe (with fixed % p.a. swap for contract_size < 50.0)...")
    uni_d1 = ecs.load_universe("D1")
    eval_idx, splits_d1 = acsd.get_splits(uni_d1)

    d1_start = uni_d1.close.index[0].date()
    d1_end = uni_d1.close.index[-1].date()
    print(
        f"D1 total bars: {len(uni_d1.close)} ({d1_start} .. {d1_end}) | "
        f"post-65d-warmup eval_idx: {len(eval_idx)} ({eval_idx[0].date()} .. {eval_idx[-1].date()})"
    )
    for sp, idx in splits_d1.items():
        print(f"  {sp:8s}: {len(idx):4d}d ({idx[0].date()} .. {idx[-1].date()})")

    vol_win_d1 = 20 * uni_d1.bars_per_day
    vol_ann_d1 = uni_d1.ret.rolling(vol_win_d1).std(ddof=1) * np.sqrt(uni_d1.ann_factor)
    factors_d1 = ecs.compute_factors(uni_d1)
    mom_20d = factors_d1["CS_Mom_20d"]

    print("2. Building D1_FXCapped_LO_Top2 target weights...")
    w_fxcapped = ead.build_fx_capped_lo_weights(
        mom_20d,
        uni_d1.ret,
        vol_ann_d1,
        top_k=2,
        max_fx=1,
        target_vol=0.10,
        vol_win=vol_win_d1,
        ann_factor=uni_d1.ann_factor,
    )

    print(
        "3. Simulating D1_FXCapped_LO_Top2, S3_Donch48_USA100_H1, "
        "V2 (2-sleeve), and V1 (3-sleeve)..."
    )
    strategies = [
        "D1_FXCapped_LO_Top2",
        "S3_Donch48_USA100_H1",
        "S1_Cont_BTCUSD_H1",
        "Adaptive_Hybrid_V2_D1_H1",
        "Adaptive_Hybrid_D1_H1_3Sleeve",
    ]

    all_metrics: dict[tuple[str, float], dict[str, dict[str, float]]] = {}
    all_rets: dict[tuple[str, float], pd.Series] = {}
    d1_to_1x: pd.Series | None = None
    v2_weights_1x: pd.DataFrame | None = None
    v1_weights_1x: pd.DataFrame | None = None
    v2_sleeves_1x: pd.DataFrame | None = None

    for cost_mult in (1.0, 3.0):
        _, fx_ret, fx_to = acsd.simulate_portfolio_ext(uni_d1, w_fxcapped, cost_mult=cost_mult)
        if cost_mult == 1.0:
            d1_to_1x = fx_to

        s3_daily, s1_daily = ead.run_h1_sleeves(uni_d1.close.index, cost_mult=cost_mult)

        zero_to = pd.Series(0.0, index=uni_d1.close.index)
        all_rets[("D1_FXCapped_LO_Top2", cost_mult)] = fx_ret
        all_metrics[("D1_FXCapped_LO_Top2", cost_mult)] = {
            sp: acsd.calc_metrics_ext(fx_ret.loc[idx], fx_to.loc[idx], ANN_FACTOR, 1)
            for sp, idx in splits_d1.items()
        }
        all_rets[("S3_Donch48_USA100_H1", cost_mult)] = s3_daily
        all_metrics[("S3_Donch48_USA100_H1", cost_mult)] = {
            sp: acsd.calc_metrics_ext(s3_daily.loc[idx], zero_to.loc[idx], ANN_FACTOR, 1)
            for sp, idx in splits_d1.items()
        }
        all_rets[("S1_Cont_BTCUSD_H1", cost_mult)] = s1_daily
        all_metrics[("S1_Cont_BTCUSD_H1", cost_mult)] = {
            sp: acsd.calc_metrics_ext(s1_daily.loc[idx], zero_to.loc[idx], ANN_FACTOR, 1)
            for sp, idx in splits_d1.items()
        }

        assert d1_to_1x is not None

        # 2-sleeve remediated strategy (Adaptive_Hybrid_V2_D1_H1)
        sleeve_v2_df = pd.DataFrame(
            {
                "D1_FXCapped_LO_Top2": fx_ret,
                "S3_Donch48_USA100_H1": s3_daily,
            },
            index=uni_d1.close.index,
        )
        v2_ret, v2_to, v2_w = ead.build_invvol_capped_hybrid(
            sleeve_v2_df,
            d1_turnover=d1_to_1x,
            vol_win=60,
            target_vol=0.10,
            max_leverage=1.0,
        )
        all_rets[("Adaptive_Hybrid_V2_D1_H1", cost_mult)] = v2_ret
        all_metrics[("Adaptive_Hybrid_V2_D1_H1", cost_mult)] = {
            sp: acsd.calc_metrics_ext(v2_ret.loc[idx], v2_to.loc[idx], ANN_FACTOR, 1)
            for sp, idx in splits_d1.items()
        }

        # 3-sleeve comparison on current dataset & fixed swap
        sleeve_v1_df = pd.DataFrame(
            {
                "D1_FXCapped_LO_Top2": fx_ret,
                "S3_Donch48_USA100_H1": s3_daily,
                "S1_Cont_BTCUSD_H1": s1_daily,
            },
            index=uni_d1.close.index,
        )
        v1_ret, v1_to, v1_w = ead.build_invvol_capped_hybrid(
            sleeve_v1_df,
            d1_turnover=d1_to_1x,
            vol_win=60,
            target_vol=0.10,
            max_leverage=1.0,
        )
        all_rets[("Adaptive_Hybrid_D1_H1_3Sleeve", cost_mult)] = v1_ret
        all_metrics[("Adaptive_Hybrid_D1_H1_3Sleeve", cost_mult)] = {
            sp: acsd.calc_metrics_ext(v1_ret.loc[idx], v1_to.loc[idx], ANN_FACTOR, 1)
            for sp, idx in splits_d1.items()
        }

        if cost_mult == 1.0:
            v2_weights_1x = v2_w
            v1_weights_1x = v1_w
            v2_sleeves_1x = sleeve_v2_df

    assert v2_weights_1x is not None
    assert v1_weights_1x is not None
    assert v2_sleeves_1x is not None

    print("\n=== PERFORMANCE SUMMARY (IS / VALID / HOLDOUT, 1x & 3x COSTS) ===")
    print(
        f"{'Strategy':30s} | {'Split':7s} | {'1x Sh':>6s} | {'Sort':>6s} | {'CAGR':>7s} | "
        f"{'MaxDD':>7s} | {'Calmar':>6s} | {'Turn/d':>6s} | {'3x Sh':>6s} | "
        f"{'3x CAGR':>7s} | {'3x MaxDD':>8s}"
    )
    print("-" * 118)
    for name in strategies:
        for sp in ("IS", "VALID", "HOLDOUT"):
            m1 = all_metrics[(name, 1.0)][sp]
            m3 = all_metrics[(name, 3.0)][sp]
            print(
                f"{name:30s} | {sp:7s} | {m1['sharpe']:+6.2f} | {m1['sortino']:+6.2f} | "
                f"{m1['cagr']*100:+6.2f}% | {m1['maxdd']*100:+6.2f}% | {m1['calmar']:+6.2f} | "
                f"{m1['turnover_day']*100:5.1f}% | {m3['sharpe']:+6.2f} | "
                f"{m3['cagr']*100:+6.2f}% | {m3['maxdd']*100:+7.2f}%"
            )

    print("\n4. Computing sleeve attribution, correlations, and leverage cap checks...")
    attr_by_split: dict[str, dict[str, dict[str, float]]] = {}
    corr_by_split: dict[str, float] = {}
    for sp, idx in splits_d1.items():
        attr_by_split[sp] = compute_sleeve_attribution(
            v2_sleeves_1x,
            v2_weights_1x,
            all_rets[("Adaptive_Hybrid_V2_D1_H1", 1.0)],
            idx,
        )
        corr_by_split[sp] = float(
            v2_sleeves_1x.loc[idx, "D1_FXCapped_LO_Top2"].corr(
                v2_sleeves_1x.loc[idx, "S3_Donch48_USA100_H1"]
            )
        )

    gross_v2_all = v2_weights_1x.sum(axis=1)
    gross_v2_eval = gross_v2_all.loc[eval_idx]
    lev_checks = []
    for label, s in [
        ("V2_eval_idx", gross_v2_eval),
        ("V2_all_D1_bars", gross_v2_all),
        ("V2_IS", gross_v2_all.loc[splits_d1["IS"]]),
        ("V2_VALID", gross_v2_all.loc[splits_d1["VALID"]]),
        ("V2_HOLDOUT", gross_v2_all.loc[splits_d1["HOLDOUT"]]),
    ]:
        arr = s.to_numpy(dtype=float)
        q = np.quantile(arr, [0.0, 0.05, 0.50, 0.95, 1.0])
        n_gt = int(np.sum(arr > 1.0 + 1e-12))
        lev_checks.append(
            {
                "label": label,
                "min": float(q[0]),
                "p05": float(q[1]),
                "med": float(q[2]),
                "p95": float(q[3]),
                "max": float(q[4]),
                "n_gt_1": n_gt,
            }
        )

    print(
        "5. Running Stationary & Moving-Block Bootstrap on HOLDOUT "
        "(L=5,10,20,40; 1000 paths; seed=42)..."
    )
    ho_idx = splits_d1["HOLDOUT"]
    v2_ho_rets = all_rets[("Adaptive_Hybrid_V2_D1_H1", 1.0)].loc[ho_idx].to_numpy(dtype=float)
    boot_v2_rows: list[dict[str, float | str | int]] = []
    for b_len in BLOCK_LENGTHS:
        sb = amsp.stationary_block_bootstrap(
            v2_ho_rets,
            n_paths=BOOTSTRAP_PATHS,
            mean_block_len=float(b_len),
            seed=BOOTSTRAP_SEED,
        )
        mb = moving_block_bootstrap(
            v2_ho_rets,
            n_paths=BOOTSTRAP_PATHS,
            block_len=b_len,
            seed=BOOTSTRAP_SEED,
        )
        for mname, res in (("Stationary", sb), ("MovingBlock", mb)):
            sp05, sp50, sp95 = np.percentile(res["sharpe"], [5, 50, 95])
            dp05, dp50, dp95 = np.percentile(res["maxdd"], [5, 50, 95])
            cp05, cp50, cp95 = np.percentile(res["cagr"], [5, 50, 95])
            boot_v2_rows.append(
                {
                    "method": mname,
                    "L": b_len,
                    "sh_p05": float(sp05),
                    "sh_p50": float(sp50),
                    "sh_p95": float(sp95),
                    "dd_p05": float(dp05),
                    "dd_p50": float(dp50),
                    "dd_p95": float(dp95),
                    "cg_p05": float(cp05),
                    "cg_p50": float(cp50),
                    "cg_p95": float(cp95),
                    "p_sh_gt_0": float(np.mean(res["sharpe"] > 0.0)),
                }
            )

    boot_l10_comp: dict[str, dict[str, np.ndarray]] = {}
    for name in (
        "D1_FXCapped_LO_Top2",
        "S3_Donch48_USA100_H1",
        "Adaptive_Hybrid_V2_D1_H1",
        "Adaptive_Hybrid_D1_H1_3Sleeve",
    ):
        r_ho = all_rets[(name, 1.0)].loc[ho_idx].to_numpy(dtype=float)
        boot_l10_comp[name] = amsp.stationary_block_bootstrap(
            r_ho,
            n_paths=BOOTSTRAP_PATHS,
            mean_block_len=10.0,
            seed=BOOTSTRAP_SEED,
        )

    # Per-year and per-volatility-regime breakdown for V2
    v2_eval_ret = all_rets[("Adaptive_Hybrid_V2_D1_H1", 1.0)].loc[eval_idx]
    yearly_rows: list[dict[str, float | int]] = []
    for yr in sorted(v2_eval_ret.index.year.unique()):
        sub = v2_eval_ret[v2_eval_ret.index.year == yr]
        st = calc_series_stats(sub)
        yearly_rows.append({"year": int(yr), **st})

    full_v2_ret = all_rets[("Adaptive_Hybrid_V2_D1_H1", 1.0)]
    rvol_20d_causal = (
        full_v2_ret.shift(1).rolling(20).std(ddof=1) * np.sqrt(ANN_FACTOR)
    ).loc[eval_idx]
    t33, t67 = np.nanquantile(rvol_20d_causal.to_numpy(dtype=float), [1.0 / 3.0, 2.0 / 3.0])
    reg_defs = [
        (f"Low Vol (<= {t33*100:.2f}%)", rvol_20d_causal <= t33),
        (
            f"Mid Vol ({t33*100:.2f}%-{t67*100:.2f}%)",
            (rvol_20d_causal > t33) & (rvol_20d_causal <= t67),
        ),
        (f"High Vol (> {t67*100:.2f}%)", rvol_20d_causal > t67),
    ]
    regime_rows: list[dict[str, float | str]] = []
    for label, mask in reg_defs:
        st = calc_series_stats(v2_eval_ret.loc[mask])
        regime_rows.append({"regime": label, **st})

    # Write reports/lab_adaptive_hybrid_v2.md
    git_sha = get_git_sha()
    lines: list[str] = [
        "# Adaptive_Hybrid_V2_D1_H1 (2-Sleeve Remediated Strategy) Revalidation Report",
        "",
        "## Provenance & Methodology",
        f"- **Git Commit:** `{git_sha}`",
        "- **Script:** `tools/exp_adaptive_hybrid_v2.py`",
        (
            f"- **Data Range:** `{d1_start}` to `{d1_end}` (`11` assets, "
            f"`{len(uni_d1.close)}` total D1 bars, `{len(eval_idx)}` post-`65d`-warmup days)"
        ),
        (
            "- **Chronological Splits (Zero Lookahead):** "
            f"`IS < 2024-01-01` (`{len(splits_d1['IS'])}d`: "
            f"`{splits_d1['IS'][0].date()}..{splits_d1['IS'][-1].date()}`), "
            f"`VALID 2024-01-01..2025-06-30` (`{len(splits_d1['VALID'])}d`: "
            f"`{splits_d1['VALID'][0].date()}..{splits_d1['VALID'][-1].date()}`), "
            f"`HOLDOUT >= 2025-07-01` (`{len(splits_d1['HOLDOUT'])}d`: "
            f"`{splits_d1['HOLDOUT'][0].date()}..{splits_d1['HOLDOUT'][-1].date()}`)"
        ),
        (
            "- **Strategy Composition (`Adaptive_Hybrid_V2_D1_H1`):** "
            "`D1_FXCapped_LO_Top2` + `S3_Donch48_USA100_H1` "
            "(**excluding** `S1_Cont_BTCUSD_H1` per Track 4 Adversarial Review)."
        ),
        (
            "- **Allocation & Leverage:** Causal 60-day inverse-volatility (`InvVol`) "
            "sleeve allocation with `10%` target vol and strict `1.0x` gross leverage cap "
            "(`scale = min(1.0, 0.10 / port_vol)`)."
        ),
        (
            "- **Cost Model (`1x`):** Half-spread + `15%` slippage + overnight swap "
            "(`data/*_spec.csv`) using the fixed `% p.a.` swap formula in "
            "`exp_cross_sectional.py` (`contract_size < 50.0` -> `(swap / 100) / 365`); "
            "`3x` scales spread, slippage, and swap terms by `3.0`."
        ),
        "",
        "## 1. Full Performance Comparison (`IS` / `VALID` / `HOLDOUT`, `1x` & `3x` Costs)",
        "",
        (
            "| Strategy | Split | `1x` Sharpe | Sortino | CAGR | MaxDD | "
            "Calmar | Turn/Day | `3x` Sharpe | `3x` CAGR | `3x` MaxDD |"
        ),
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in strategies:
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
            "## 2. Side-by-Side Comparison: 2-Sleeve `V2` vs 3-Sleeve `Adaptive_Hybrid_D1_H1`",
            "",
            "### A. Pure Exclusion Effect "
            "(`S1_Cont_BTCUSD_H1` Removed, Current Dataset & Fixed Swap)",
            (
                "| Split | `V2` (2-Sleeve) `1x` Sh | `3-Sleeve` (Current) `1x` Sh | "
                "Delta Sh | `V2` CAGR | `3-Sleeve` CAGR | `V2` MaxDD | `3-Sleeve` MaxDD | "
                "`V2` `3x` Sh | `3-Sleeve` `3x` Sh |"
            ),
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for sp in ("IS", "VALID", "HOLDOUT"):
        v2_1 = all_metrics[("Adaptive_Hybrid_V2_D1_H1", 1.0)][sp]
        v1_1 = all_metrics[("Adaptive_Hybrid_D1_H1_3Sleeve", 1.0)][sp]
        v2_3 = all_metrics[("Adaptive_Hybrid_V2_D1_H1", 3.0)][sp]
        v1_3 = all_metrics[("Adaptive_Hybrid_D1_H1_3Sleeve", 3.0)][sp]
        d_sh = v2_1["sharpe"] - v1_1["sharpe"]
        lines.append(
            f"| {sp} | **{num_fmt(v2_1['sharpe'])}** | {num_fmt(v1_1['sharpe'])} | "
            f"{num_fmt(d_sh)} | {pct_fmt(v2_1['cagr'])} | {pct_fmt(v1_1['cagr'])} | "
            f"{pct_fmt(v2_1['maxdd'])} | {pct_fmt(v1_1['maxdd'])} | "
            f"**{num_fmt(v2_3['sharpe'])}** | {num_fmt(v1_3['sharpe'])} |"
        )

    lines.extend(
        [
            "",
            (
                "### B. Vs Preserved Historical 3-Sleeve Baseline "
                "(`reports/lab_adaptive_dispersion.md`, `1.91` HOLDOUT Sh)"
            ),
            (
                "| Split | `V2` (2-Sleeve, Current) `1x` Sh | Preserved `3-Sleeve` `1x` Sh | "
                "Delta Sh | `V2` CAGR | Preserved CAGR | `V2` MaxDD | Preserved MaxDD | "
                "`V2` `3x` Sh | Preserved `3x` Sh |"
            ),
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for sp in ("IS", "VALID", "HOLDOUT"):
        v2_1 = all_metrics[("Adaptive_Hybrid_V2_D1_H1", 1.0)][sp]
        v2_3 = all_metrics[("Adaptive_Hybrid_V2_D1_H1", 3.0)][sp]
        p = PRESERVED_3SLEEVE[sp]
        d_sh = v2_1["sharpe"] - p["sh1"]
        lines.append(
            f"| {sp} | **{num_fmt(v2_1['sharpe'])}** | {num_fmt(p['sh1'])} | "
            f"{num_fmt(d_sh)} | {pct_fmt(v2_1['cagr'])} | {pct_fmt(p['cagr1'])} | "
            f"{pct_fmt(v2_1['maxdd'])} | {pct_fmt(p['mdd1'])} | "
            f"**{num_fmt(v2_3['sharpe'])}** | {num_fmt(p['sh3'])} |"
        )

    lines.extend(
        [
            "",
            "## 3. Sleeve Attribution (`Adaptive_Hybrid_V2_D1_H1`, `1x` Cost)",
            "",
            (
                "| Split | Sleeve | Avg Weight | Min..Max Weight | Ann Ret Contrib | "
                "Cum Ret Contrib | % Total Return | % Portfolio Var | Cross-Sleeve Corr |"
            ),
            "|---|---|---:|---|---:|---:|---:|---:|---:|",
        ]
    )
    for sp in ("IS", "VALID", "HOLDOUT"):
        for col in ("D1_FXCapped_LO_Top2", "S3_Donch48_USA100_H1"):
            a = attr_by_split[sp][col]
            lines.append(
                f"| {sp} | `{col}` | {a['avg_weight']:.3f} | "
                f"{a['min_weight']:.3f}..{a['max_weight']:.3f} | "
                f"{pct_fmt(a['ann_ret_contrib'])} | {pct_fmt(a['cum_ret_contrib'])} | "
                f"{a['pct_ret_contrib']*100:.1f}% | {a['pct_var_contrib']*100:.1f}% | "
                f"{corr_by_split[sp]:+.3f} |"
            )

    lines.extend(
        [
            "",
            "### `1.0x` Gross Leverage Cap Verification",
            "| Slice | Min | P05 | Median | P95 | Max | Days `> 1.0` |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for lc in lev_checks:
        lines.append(
            f"| `{lc['label']}` | {lc['min']:.6f} | {lc['p05']:.6f} | {lc['med']:.6f} | "
            f"{lc['p95']:.6f} | {lc['max']:.6f} | {lc['n_gt_1']} |"
        )

    lines.extend(
        [
            "",
            "## 4. HOLDOUT Block Bootstrap (`1,000` Paths, `seed=42`, `1x` Cost)",
            "",
            (
                "### A. `Adaptive_Hybrid_V2_D1_H1` Stationary vs Moving-Block "
                "(`L = 5, 10, 20, 40` days)"
            ),
            (
                "| Method | `L` | Sh P05 | Sh P50 | Sh P95 | MaxDD P05 | MaxDD P50 | "
                "MaxDD P95 | CAGR P05 | CAGR P50 | CAGR P95 | `P(Sh > 0)` |"
            ),
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in boot_v2_rows:
        lines.append(
            f"| {row['method']} | {row['L']} | {num_fmt(float(row['sh_p05']))} | "
            f"**{num_fmt(float(row['sh_p50']))}** | {num_fmt(float(row['sh_p95']))} | "
            f"{pct_fmt(float(row['dd_p05']))} | {pct_fmt(float(row['dd_p50']))} | "
            f"{pct_fmt(float(row['dd_p95']))} | {pct_fmt(float(row['cg_p05']))} | "
            f"{pct_fmt(float(row['cg_p50']))} | {pct_fmt(float(row['cg_p95']))} | "
            f"{float(row['p_sh_gt_0'])*100:.1f}% |"
        )

    lines.extend(
        [
            "",
            (
                "### B. Stationary Block Bootstrap Strategy Comparison "
                "(`L = 10d`, `seed=42`, `1x` Cost)"
            ),
            (
                "| Strategy | Sh P05 | Sh P50 | Sh P95 | MaxDD P05 | MaxDD P50 | "
                "MaxDD P95 | CAGR P05 | CAGR P50 | CAGR P95 |"
            ),
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for name in (
        "D1_FXCapped_LO_Top2",
        "S3_Donch48_USA100_H1",
        "Adaptive_Hybrid_V2_D1_H1",
        "Adaptive_Hybrid_D1_H1_3Sleeve",
    ):
        b = boot_l10_comp[name]
        sh_p05, sh_p50, sh_p95 = np.percentile(b["sharpe"], [5, 50, 95])
        dd_p05, dd_p50, dd_p95 = np.percentile(b["maxdd"], [5, 50, 95])
        cg_p05, cg_p50, cg_p95 = np.percentile(b["cagr"], [5, 50, 95])
        lines.append(
            f"| `{name}` | {num_fmt(float(sh_p05))} | **{num_fmt(float(sh_p50))}** | "
            f"{num_fmt(float(sh_p95))} | {pct_fmt(float(dd_p05))} | {pct_fmt(float(dd_p50))} | "
            f"{pct_fmt(float(dd_p95))} | {pct_fmt(float(cg_p05))} | {pct_fmt(float(cg_p50))} | "
            f"{pct_fmt(float(cg_p95))} |"
        )

    lines.extend(
        [
            "",
            (
                "## 5. Per-Year & Volatility Regime Stability "
                "(`Adaptive_Hybrid_V2_D1_H1`, `1x` Cost, Post-Warmup)"
            ),
            "",
            "### A. Per-Year Breakdown",
            "| Year | Days | Ann Sharpe | CAGR | MaxDD | Ann Vol |",
            "|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in yearly_rows:
        lines.append(
            f"| {row['year']} | {int(row['n'])} | {num_fmt(float(row['sharpe']))} | "
            f"{pct_fmt(float(row['cagr']))} | {pct_fmt(float(row['maxdd']))} | "
            f"{float(row['ann_vol'])*100:.2f}% |"
        )

    lines.extend(
        [
            "",
            "### B. Causal 20d Realized Volatility Terciles",
            "| Regime | Days | Ann Sharpe | CAGR | MaxDD | Ann Vol |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for row in regime_rows:
        lines.append(
            f"| {row['regime']} | {int(row['n'])} | {num_fmt(float(row['sharpe']))} | "
            f"{pct_fmt(float(row['cagr']))} | {pct_fmt(float(row['maxdd']))} | "
            f"{float(row['ann_vol'])*100:.2f}% |"
        )

    lines.append("")
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport written to {REPORT_PATH}")


if __name__ == "__main__":
    main()
