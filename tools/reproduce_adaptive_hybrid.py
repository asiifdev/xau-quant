#!/usr/bin/env python3
"""
Track 1: Independent Research Reproducibility & Deep Audit for Adaptive_Hybrid_D1_H1.

Reads raw datasets and existing modules (without modifying any existing src/, mql5/,
or tools/exp_*.py files) to verify:
  1. Exact provenance: Git SHA, Python & package versions, 11 M1 + spec CSV fingerprints.
  2. Clean reproduction of IS / VALID / HOLDOUT metrics at 1x and 3x costs for
     Baseline_LO_Top2_VT10, FXCapped_LO_Top2_VT10, DispersionScaled_LO_Top2, and
     Adaptive_Hybrid_D1_H1.
  3. 1.0x gross leverage cap verification at every timestamp (distribution across all
     1,207 post-warmup days and all 1,272 D1 bars).
  4. Contract spec & cost model audit from data/*_spec.csv.
  5. Extended HOLDOUT robustness: Stationary Block Bootstrap & Moving-Block Bootstrap
     for L in [5, 10, 20, 40] (1,000 paths each, seed=42).
  6. Per-year (2022-2026) and per-volatility-regime (causal 20d realized vol terciles)
     Sharpe, CAGR, and MaxDD for Adaptive_Hybrid_D1_H1.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import platform
import subprocess
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = ROOT / "tools"
DATA_DIR = ROOT / "data"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import audit_cross_sectional_deep as acsd  # noqa: E402
import audit_multi_strategy_portfolio as amsp  # noqa: E402
import exp_adaptive_dispersion as ead  # noqa: E402
import exp_cross_sectional as ecs  # noqa: E402

ANN_FACTOR = 252
BOOTSTRAP_PATHS = 1000
BOOTSTRAP_SEED = 42
BLOCK_LENGTHS = (5, 10, 20, 40)
PACKAGES = ("numpy", "pandas", "polars", "scipy", "scikit-learn", "pydantic")


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def count_csv_data_rows(path: Path) -> int:
    """Count data rows (excluding header) in a CSV file."""
    with path.open("rb") as f:
        lines = sum(1 for _ in f)
    return max(0, lines - 1)


def get_git_sha() -> tuple[str, str]:
    """Return (short_sha, full_sha)."""
    short = subprocess.check_output(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True
    ).strip()
    full = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    return short, full


def print_provenance() -> None:
    """Print exact Git SHA, Python & package versions, and dataset fingerprints."""
    short_sha, full_sha = get_git_sha()
    print("=== 1. PROVENANCE & ENVIRONMENT ===")
    print(f"git_short_sha: {short_sha}")
    print(f"git_full_sha:  {full_sha}")
    print(f"python_version: {platform.python_version()} ({sys.executable})")
    print(f"platform: {platform.platform()}")
    for pkg in PACKAGES:
        try:
            ver = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            ver = "NOT_INSTALLED"
        print(f"pkg {pkg:14s}: {ver}")

    print("\n=== 2. DATASET FINGERPRINTS (11 M1 CSVs + 11 SPEC CSVs) ===")
    total_m1_rows = 0
    for sym in ecs.SYMBOLS:
        m1_path = DATA_DIR / f"{sym}_M1.csv"
        spec_path = DATA_DIR / f"{sym}_spec.csv"

        m1_sha = sha256_file(m1_path)
        m1_size = m1_path.stat().st_size
        df_t = pd.read_csv(m1_path, usecols=["time"])
        n_rows = len(df_t)
        total_m1_rows += n_rows
        t_min = pd.to_datetime(int(df_t["time"].min()), unit="s", utc=True)
        t_max = pd.to_datetime(int(df_t["time"].max()), unit="s", utc=True)

        sp_sha = sha256_file(spec_path)
        sp_size = spec_path.stat().st_size
        sp_rows = count_csv_data_rows(spec_path)

        print(
            f"{sym:8s} | M1: sha256={m1_sha[:16]}... size={m1_size:10d} rows={n_rows:8d} "
            f"range={t_min:%Y-%m-%d %H:%M}..{t_max:%Y-%m-%d %H:%M} UTC | "
            f"SPEC: sha256={sp_sha[:16]}... size={sp_size:3d} rows={sp_rows:2d}"
        )
    print(f"Total M1 rows across 11 symbols: {total_m1_rows:,d}")


def print_contract_specs() -> None:
    """Print contract specification table for all 11 symbols."""
    print("\n=== 3. CONTRACT SPECIFICATIONS (data/*_spec.csv) ===")
    keys = [
        "point",
        "digits",
        "contract_size",
        "tick_value",
        "tick_size",
        "swap_long",
        "swap_short",
        "swap_mode",
        "gmt_offset_now_sec",
    ]
    header = f"{'Symbol':8s} | " + " | ".join(f"{k:>12s}" for k in keys)
    print(header)
    print("-" * len(header))
    for sym in ecs.SYMBOLS:
        sp = pd.read_csv(DATA_DIR / f"{sym}_spec.csv").set_index("key")["value"]
        vals = " | ".join(f"{str(sp.get(k, 'N/A')):>12s}" for k in keys)
        print(f"{sym:8s} | {vals}")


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
        return {"n": float(n), "sharpe": np.nan, "cagr": np.nan, "maxdd": np.nan, "ann_vol": np.nan}
    mu = float(np.mean(r))
    sd = float(np.std(r, ddof=1))
    sharpe = (mu / sd * np.sqrt(ANN_FACTOR)) if sd > 1e-12 else 0.0
    ann_vol = sd * np.sqrt(ANN_FACTOR)
    eq = np.cumprod(1.0 + r)
    cagr = (float(eq[-1]) ** (ANN_FACTOR / n) - 1.0) if eq[-1] > 0 else -1.0
    peak = np.maximum.accumulate(eq)
    maxdd = float(np.min(eq / peak - 1.0))
    return {"n": float(n), "sharpe": sharpe, "cagr": cagr, "maxdd": maxdd, "ann_vol": ann_vol}


def run_reproduction() -> None:
    """Reproduce Adaptive_Hybrid_D1_H1 and run all audits."""
    print("\n=== 4. CLEAN REPRODUCTION (IS / VALID / HOLDOUT, 1x & 3x COSTS) ===")
    uni_d1 = ecs.load_universe("D1")
    eval_idx, splits_d1 = acsd.get_splits(uni_d1)
    print(
        f"D1 total bars: {len(uni_d1.close)} ({uni_d1.close.index[0].date()} .. "
        f"{uni_d1.close.index[-1].date()}) | post-warmup eval_idx: {len(eval_idx)} "
        f"({eval_idx[0].date()} .. {eval_idx[-1].date()})"
    )
    for sp, idx in splits_d1.items():
        print(f"  {sp:8s}: {len(idx):4d}d ({idx[0].date()} .. {idx[-1].date()})")

    vol_win_d1 = 20 * uni_d1.bars_per_day
    vol_ann_d1 = uni_d1.ret.rolling(vol_win_d1).std(ddof=1) * np.sqrt(uni_d1.ann_factor)
    factors_d1 = ecs.compute_factors(uni_d1)
    mom_20d = factors_d1["CS_Mom_20d"]

    ar_60d = ead.compute_absorption_ratio(uni_d1.ret, window=60, n_components=2)
    disp_20d = ead.compute_return_dispersion(mom_20d)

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
    w_dispscaled, calib_info = ead.build_dispersion_scaled_lo_weights(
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
    print(f"IS-Frozen Calibration: {calib_info}")

    d1_variants = {
        "Baseline_LO_Top2_VT10": w_base,
        "FXCapped_LO_Top2_VT10": w_fxcapped,
        "DispersionScaled_LO_Top2": w_dispscaled,
    }
    variant_names = [
        "Baseline_LO_Top2_VT10",
        "FXCapped_LO_Top2_VT10",
        "DispersionScaled_LO_Top2",
        "Adaptive_Hybrid_D1_H1",
    ]

    all_rets: dict[tuple[str, float], pd.Series] = {}
    all_metrics: dict[tuple[str, float], dict[str, dict[str, float]]] = {}
    d1_turnovers: dict[str, pd.Series] = {}
    hyb_weights_1x: pd.DataFrame | None = None

    for cost_mult in (1.0, 3.0):
        for name, w_df in d1_variants.items():
            _, n_ret, to = acsd.simulate_portfolio_ext(uni_d1, w_df, cost_mult=cost_mult)
            if cost_mult == 1.0:
                d1_turnovers[name] = to
            all_rets[(name, cost_mult)] = n_ret
            all_metrics[(name, cost_mult)] = {
                sp: acsd.calc_metrics_ext(n_ret.loc[idx], to.loc[idx], ANN_FACTOR, 1)
                for sp, idx in splits_d1.items()
            }

        s3_daily, s1_daily = ead.run_h1_sleeves(uni_d1.close.index, cost_mult=cost_mult)
        sleeve_df = pd.DataFrame(
            {
                "FXCapped_LO_Top2": all_rets[("FXCapped_LO_Top2_VT10", cost_mult)],
                "S3_Donch48_USA100_H1": s3_daily,
                "S1_Cont_BTCUSD_H1": s1_daily,
            },
            index=uni_d1.close.index,
        )
        hyb_ret, hyb_to, hyb_w = ead.build_invvol_capped_hybrid(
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
            sp: acsd.calc_metrics_ext(hyb_ret.loc[idx], hyb_to.loc[idx], ANN_FACTOR, 1)
            for sp, idx in splits_d1.items()
        }

    assert hyb_weights_1x is not None

    print(
        "\nVariant                  | Split   | 1x Sh | Sortino |  CAGR   |  MaxDD  | "
        "Calmar | Turn/d | 3x Sh | 3x CAGR | 3x MaxDD"
    )
    print("-" * 112)
    for name in variant_names:
        for sp in ("IS", "VALID", "HOLDOUT"):
            m1 = all_metrics[(name, 1.0)][sp]
            m3 = all_metrics[(name, 3.0)][sp]
            print(
                f"{name:24s} | {sp:7s} | {m1['sharpe']:+5.2f} | {m1['sortino']:+7.2f} | "
                f"{m1['cagr']*100:+6.2f}% | {m1['maxdd']*100:+6.2f}% | {m1['calmar']:+6.2f} | "
                f"{m1['turnover_day']*100:5.1f}% | {m3['sharpe']:+5.2f} | "
                f"{m3['cagr']*100:+6.2f}% | {m3['maxdd']*100:+6.2f}%"
            )

    print("\n=== 5. GROSS LEVERAGE DISTRIBUTION AUDIT (1.0x CAP CHECK) ===")
    gross_all = hyb_weights_1x.sum(axis=1)
    gross_eval = gross_all.loc[eval_idx]
    for label, s in [
        ("Adaptive_Hybrid (1207 eval_idx)", gross_eval),
        ("Adaptive_Hybrid (1272 all D1 bars)", gross_all),
        ("Adaptive_Hybrid IS (471d)", gross_all.loc[splits_d1["IS"]]),
        ("Adaptive_Hybrid VALID (379d)", gross_all.loc[splits_d1["VALID"]]),
        ("Adaptive_Hybrid HOLDOUT (357d)", gross_all.loc[splits_d1["HOLDOUT"]]),
        ("FXCapped_LO_Top2_VT10 target w (1207 eval_idx)", w_fxcapped.loc[eval_idx].sum(axis=1)),
    ]:
        q = np.quantile(s.to_numpy(dtype=float), [0.0, 0.05, 0.50, 0.95, 0.99, 1.0])
        n_gt_1 = int(np.sum(s.to_numpy(dtype=float) > 1.0 + 1e-12))
        print(
            f"{label:48s} | min={q[0]:.6f} p05={q[1]:.6f} med={q[2]:.6f} "
            f"p95={q[3]:.6f} p99={q[4]:.6f} max={q[5]:.6f} | >1.0: {n_gt_1}"
        )

    print(
        "\n=== 6. EXTENDED HOLDOUT BOOTSTRAP (Stationary vs Moving-Block, 1000 paths, seed=42) ==="
    )
    ho_rets = (
        all_rets[("Adaptive_Hybrid_D1_H1", 1.0)].loc[splits_d1["HOLDOUT"]].to_numpy(dtype=float)
    )
    print(
        "Method     |  L | Sh P05 | Sh P50 | Sh P95 | "
        "MaxDD P05 | MaxDD P50 | MaxDD P95 | CAGR P05 | CAGR P50 | CAGR P95"
    )
    print("-" * 112)
    for b_len in BLOCK_LENGTHS:
        sb = amsp.stationary_block_bootstrap(
            ho_rets, n_paths=BOOTSTRAP_PATHS, mean_block_len=float(b_len), seed=BOOTSTRAP_SEED
        )
        mb = moving_block_bootstrap(
            ho_rets, n_paths=BOOTSTRAP_PATHS, block_len=b_len, seed=BOOTSTRAP_SEED
        )
        for mname, res in [("Stationary", sb), ("MovingBlk ", mb)]:
            sp05, sp50, sp95 = np.percentile(res["sharpe"], [5, 50, 95])
            dp05, dp50, dp95 = np.percentile(res["maxdd"], [5, 50, 95])
            cp05, cp50, cp95 = np.percentile(res["cagr"], [5, 50, 95])
            print(
                f"{mname:10s} | {b_len:2d} | {sp05:+6.2f} | {sp50:+6.2f} | {sp95:+6.2f} | "
                f"{dp05*100:+8.2f}% | {dp50*100:+8.2f}% | {dp95*100:+8.2f}% | "
                f"{cp05*100:+7.2f}% | {cp50*100:+7.2f}% | {cp95*100:+7.2f}%"
            )

    print("\n=== 7. PER-YEAR BREAKDOWN (Adaptive_Hybrid_D1_H1, 1x Cost, Post-Warmup) ===")
    hyb_eval_ret = all_rets[("Adaptive_Hybrid_D1_H1", 1.0)].loc[eval_idx]
    print("Year | Days | Ann Sharpe |   CAGR   |  MaxDD   | Ann Vol")
    print("-" * 58)
    for yr in sorted(hyb_eval_ret.index.year.unique()):
        sub = hyb_eval_ret[hyb_eval_ret.index.year == yr]
        st = calc_series_stats(sub)
        print(
            f"{yr:4d} | {int(st['n']):4d} | {st['sharpe']:+10.2f} | {st['cagr']*100:+7.2f}% | "
            f"{st['maxdd']*100:+7.2f}% | {st['ann_vol']*100:6.2f}%"
        )

    print(
        "\n=== 8. PER-VOLATILITY-REGIME BREAKDOWN (Causal 20d Realized Vol Terciles, 1x Cost) ==="
    )
    full_hyb_ret = all_rets[("Adaptive_Hybrid_D1_H1", 1.0)]
    rvol_20d_causal = (
        full_hyb_ret.shift(1).rolling(20).std(ddof=1) * np.sqrt(ANN_FACTOR)
    ).loc[eval_idx]
    t33, t67 = np.nanquantile(rvol_20d_causal.to_numpy(dtype=float), [1.0 / 3.0, 2.0 / 3.0])
    print(
        f"Causal 20d Realized Vol Tercile Cutoffs (1207 eval_idx): "
        f"P33={t33*100:.2f}%, P67={t67*100:.2f}%"
    )
    regimes = [
        (f"Low Vol  (<= {t33*100:.2f}%)", rvol_20d_causal <= t33),
        (
            f"Mid Vol  ({t33*100:.2f}%-{t67*100:.2f}%)",
            (rvol_20d_causal > t33) & (rvol_20d_causal <= t67),
        ),
        (f"High Vol (> {t67*100:.2f}%)", rvol_20d_causal > t67),
    ]
    print("Regime                   | Days | Ann Sharpe |   CAGR   |  MaxDD   | Ann Vol")
    print("-" * 78)
    for label, mask in regimes:
        st = calc_series_stats(hyb_eval_ret.loc[mask])
        print(
            f"{label:24s} | {int(st['n']):4d} | {st['sharpe']:+10.2f} | {st['cagr']*100:+7.2f}% | "
            f"{st['maxdd']*100:+7.2f}% | {st['ann_vol']*100:6.2f}%"
        )


def main() -> None:
    print_provenance()
    print_contract_specs()
    run_reproduction()


if __name__ == "__main__":
    main()
