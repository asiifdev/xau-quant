#!/usr/bin/env python3
"""
Cross-Sectional & Portfolio Factor Lab on 11-Asset Universe (D1 & H4):
  1. CS_Mom_20d: 20-day volatility-normalized return rank (Long Top-K, Short Bottom-K)
  2. CS_Mom_5d:  5-day volatility-normalized return rank (Long Top-K, Short Bottom-K)
  3. CS_Rev_3d:  3-day idiosyncratic residual reversal (after causal PC1 removal)
  4. CS_VolOfVol: Low-vol-of-vol minus High-vol-of-vol (20d std of 5d realized vol)
  5. CS_Skew_20d_Pos / CS_Skew_20d_Neg: 20-day return skewness rank (both directions)
  6. LO_Top2_VolTarget (Unconstrained & Mom>0 Cash Filter): Long-Only Top-2 Vol-Targeted Rotation

Universe (11 assets):
  XAUUSD, XAGUSD, EURUSD, USDJPY, GBPJPY, GER40, USA100, USA500, USOIL.S, BTCUSD, ETHUSD

Strict chronological split (zero lookahead):
  - IS:      < 2024-01-01
  - VALID:   2024-01-01 .. 2025-06-30
  - HOLDOUT: >= 2025-07-01

Cost model:
  - Turnover-based half-spread * (1 + 0.15 slippage) per unit of weight traded |dw_i|
  - Daily swap financing from data/*_spec.csv (swap_long / swap_short * point / price * dt_days)

Outputs:
  - Console summary
  - reports/lab_cross_sectional.md
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "lab_cross_sectional.md"

IS_END = pd.Timestamp("2024-01-01")
VALID_END = pd.Timestamp("2025-07-01")
SLIP_FRAC = 0.15

SYMBOLS = [
    "XAUUSD",
    "XAGUSD",
    "EURUSD",
    "USDJPY",
    "GBPJPY",
    "GER40",
    "USA100",
    "USA500",
    "USOIL.S",
    "BTCUSD",
    "ETHUSD",
]


@dataclass(frozen=True)
class AssetSpec:
    symbol: str
    point: float
    contract_size: float
    swap_long: float
    swap_short: float


@dataclass
class UniverseData:
    freq: str
    bars_per_day: int
    ann_factor: int
    close: pd.DataFrame
    ret: pd.DataFrame
    spread_frac: pd.DataFrame
    swap_long_frac: pd.DataFrame
    swap_short_frac: pd.DataFrame
    is_open: pd.DataFrame
    dt_days: pd.Series


def load_spec(sym: str) -> AssetSpec:
    """Load point, contract_size, swap_long, swap_short from *_spec.csv."""
    spec = pd.read_csv(DATA_DIR / f"{sym}_spec.csv").set_index("key")["value"]
    return AssetSpec(
        symbol=sym,
        point=float(spec["point"]),
        contract_size=float(spec["contract_size"]),
        swap_long=float(spec["swap_long"]),
        swap_short=float(spec["swap_short"]),
    )


def load_universe(freq: str) -> UniverseData:
    """Load M1 data for all 11 symbols, resample to D1 or H4, and align."""
    if freq == "D1":
        rule = "1D"
        bars_per_day = 1
        ann_factor = 252
    elif freq == "H4":
        rule = "4h"
        bars_per_day = 6
        ann_factor = 252 * 6
    else:
        raise ValueError(f"Unsupported freq: {freq}")

    specs = {s: load_spec(s) for s in SYMBOLS}
    closes: dict[str, pd.Series] = {}
    spreads: dict[str, pd.Series] = {}

    for sym in SYMBOLS:
        df = pd.read_csv(
            DATA_DIR / f"{sym}_M1.csv",
            usecols=["time", "close", "spread"],
        )
        df["time"] = pd.to_datetime(df["time"], unit="s")
        df = df.drop_duplicates("time").set_index("time").sort_index()
        res_close = df["close"].resample(rule).last().dropna()
        res_spread = df["spread"].resample(rule).median().reindex(res_close.index)

        # Causal spread fallback from IS median positive spread
        is_mask = res_close.index < IS_END
        is_pos = res_spread.loc[is_mask & (res_spread > 0)]
        med_spr = float(is_pos.median()) if len(is_pos) > 0 else 0.0
        res_spread_eff = np.where(res_spread > 0, res_spread, med_spr)

        closes[sym] = res_close
        spreads[sym] = pd.Series(res_spread_eff, index=res_close.index)

    close_raw = pd.DataFrame(closes).sort_index()
    spread_raw = pd.DataFrame(spreads).sort_index()

    if freq == "D1":
        # Synchronous trading days where all 11 assets are open
        valid_idx = close_raw.dropna().index
        close_df = close_raw.loc[valid_idx].copy()
        spread_df = spread_raw.loc[valid_idx].copy()
        is_open_df = pd.DataFrame(True, index=valid_idx, columns=SYMBOLS)
    else:
        # H4: keep bars where at least 8 assets are open (excludes weekend-only crypto bars)
        valid_idx = close_raw[close_raw.notna().sum(axis=1) >= 8].index
        is_open_df = close_raw.loc[valid_idx].notna()
        close_df = close_raw.loc[valid_idx].ffill()
        spread_df = spread_raw.loc[valid_idx].ffill()
        # Drop initial rows before all 11 assets have first observation
        first_valid = close_df.dropna().index
        close_df = close_df.loc[first_valid]
        spread_df = spread_df.loc[first_valid]
        is_open_df = is_open_df.loc[first_valid]

    ret_df = close_df.pct_change().fillna(0.0)

    spread_frac = pd.DataFrame(index=close_df.index, columns=SYMBOLS, dtype=float)
    swap_long_frac = pd.DataFrame(index=close_df.index, columns=SYMBOLS, dtype=float)
    swap_short_frac = pd.DataFrame(index=close_df.index, columns=SYMBOLS, dtype=float)

    for sym in SYMBOLS:
        sp = specs[sym]
        spread_frac[sym] = spread_df[sym] * sp.point / close_df[sym]
        if sp.contract_size >= 50.0:
            swap_long_frac[sym] = sp.swap_long * sp.point / close_df[sym]
            swap_short_frac[sym] = sp.swap_short * sp.point / close_df[sym]
        else:
            # Index/Crypto CFDs (contract_size < 50): MT5 % p.a. swap mode -> (swap / 100) / 365
            swap_long_frac[sym] = (sp.swap_long / 100.0) / 365.0
            swap_short_frac[sym] = (sp.swap_short / 100.0) / 365.0

    # Exact calendar time elapsed between bar t and bar t+1 in days (for swap)
    dt_days = (
        close_df.index.to_series().diff().dt.total_seconds().fillna(86400.0 / bars_per_day)
        / 86400.0
    )

    return UniverseData(
        freq=freq,
        bars_per_day=bars_per_day,
        ann_factor=ann_factor,
        close=close_df,
        ret=ret_df,
        spread_frac=spread_frac,
        swap_long_frac=swap_long_frac,
        swap_short_frac=swap_short_frac,
        is_open=is_open_df,
        dt_days=dt_days,
    )


def compute_pc1_residual_3d(ret_df: pd.DataFrame, n_3d: int, pca_win: int) -> pd.DataFrame:
    """Compute causal 3-day return residual after removing rolling PC1 exposure."""
    ret_3d = (1.0 + ret_df).rolling(n_3d).apply(np.prod, raw=True) - 1.0
    resid = pd.DataFrame(np.nan, index=ret_df.index, columns=ret_df.columns)

    ret_arr = ret_df.to_numpy(dtype=float)
    r3_arr = ret_3d.to_numpy(dtype=float)
    res_arr = np.full_like(r3_arr, np.nan)

    for t in range(max(pca_win, n_3d), len(ret_df)):
        win = ret_arr[t - pca_win + 1 : t + 1]
        std = np.std(win, axis=0, ddof=1)
        if np.any(std <= 1e-12):
            continue
        z_win = (win - np.mean(win, axis=0)) / std
        corr = np.corrcoef(z_win, rowvar=False)
        eigvals, eigvecs = np.linalg.eigh(corr)
        pc1 = eigvecs[:, -1]
        if np.sum(pc1) < 0:
            pc1 = -pc1
        # Cross-sectional projection of 3d returns onto PC1 loading vector
        y = r3_arr[t]
        if np.any(np.isnan(y)):
            continue
        denom = float(np.dot(pc1, pc1))
        beta = float(np.dot(y, pc1)) / denom if denom > 1e-12 else 0.0
        res_arr[t] = y - beta * pc1

    resid.iloc[:, :] = res_arr
    return resid


def compute_factors(uni: UniverseData) -> dict[str, pd.DataFrame]:
    """Compute all 5 cross-sectional factor scores (higher score = more desired long)."""
    bpd = uni.bars_per_day
    n_20d = 20 * bpd
    n_5d = 5 * bpd
    n_3d = 3 * bpd
    pca_win = 60 * bpd

    ret = uni.ret
    log_ret = np.log1p(ret)
    vol_20d = log_ret.rolling(n_20d).std(ddof=1).clip(lower=1e-8)

    # 1. CS_Mom_20d: 20d vol-normalized return
    mom_20d = log_ret.rolling(n_20d).sum() / (vol_20d * np.sqrt(n_20d))

    # 2. CS_Mom_5d: 5d vol-normalized return (normalized by 20d vol for stability)
    mom_5d = log_ret.rolling(n_5d).sum() / (vol_20d * np.sqrt(n_5d))

    # 3. CS_Rev_3d: negative 3d PC1 residual normalized by 20d vol
    resid_3d = compute_pc1_residual_3d(ret, n_3d=n_3d, pca_win=pca_win)
    rev_3d = -resid_3d / (vol_20d * np.sqrt(n_3d))

    # 4. CS_VolOfVol: Low-vol-of-vol minus High-vol-of-vol -> negative 20d std of 5d realized vol
    rv_5d = log_ret.rolling(n_5d).std(ddof=1) * np.sqrt(uni.ann_factor)
    vov_20d = rv_5d.rolling(n_20d).std(ddof=1)
    cs_vov = -vov_20d

    # 5. CS_Skew_20d: 20d return skewness (both positive and negative directions)
    skew_20d = ret.rolling(n_20d).skew()

    return {
        "CS_Mom_20d": mom_20d,
        "CS_Mom_5d": mom_5d,
        "CS_Rev_3d": rev_3d,
        "CS_VolOfVol": cs_vov,
        "CS_Skew_20d_Pos": skew_20d,
        "CS_Skew_20d_Neg": -skew_20d,
    }


def build_ls_weights(
    score: pd.DataFrame,
    vol_ann: pd.DataFrame,
    top_k: int,
) -> pd.DataFrame:
    """Build Long Top-K / Short Bottom-K inverse-vol weighted targets (gross=1.0, net=0.0)."""
    s_arr = score.to_numpy(dtype=float)
    v_arr = vol_ann.to_numpy(dtype=float)
    w_arr = np.zeros_like(s_arr)

    for t in range(len(score)):
        row_s = s_arr[t]
        row_v = v_arr[t]
        valid = np.isfinite(row_s) & np.isfinite(row_v) & (row_v > 1e-8)
        if np.sum(valid) < 2 * top_k:
            continue
        idx_valid = np.where(valid)[0]
        order = idx_valid[np.argsort(row_s[idx_valid])]
        short_idx = order[:top_k]
        long_idx = order[-top_k:]

        inv_v_long = 1.0 / row_v[long_idx]
        inv_v_short = 1.0 / row_v[short_idx]
        w_arr[t, long_idx] = 0.5 * inv_v_long / np.sum(inv_v_long)
        w_arr[t, short_idx] = -0.5 * inv_v_short / np.sum(inv_v_short)

    return pd.DataFrame(w_arr, index=score.index, columns=score.columns)


def build_long_only_vol_target_weights(
    mom_score: pd.DataFrame,
    ret_df: pd.DataFrame,
    vol_ann: pd.DataFrame,
    top_k: int = 2,
    target_vol: float = 0.10,
    require_pos_mom: bool = False,
    vol_win: int = 20,
    ann_factor: int = 252,
) -> pd.DataFrame:
    """Long-Only Top-K inverse-vol weighted with causal portfolio vol targeting (cap=1.0)."""
    s_arr = mom_score.to_numpy(dtype=float)
    v_arr = vol_ann.to_numpy(dtype=float)
    r_arr = ret_df.to_numpy(dtype=float)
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

        if require_pos_mom:
            top_idx = top_idx[row_s[top_idx] > 0.0]
            if len(top_idx) == 0:
                continue

        # Base unscaled weights (slot fraction = len(top_idx) / top_k)
        slot_frac = len(top_idx) / float(top_k)
        inv_v = 1.0 / row_v[top_idx]
        w_base = np.zeros(len(SYMBOLS), dtype=float)
        w_base[top_idx] = slot_frac * inv_v / np.sum(inv_v)

        # Causal portfolio volatility estimate over trailing vol_win bars
        port_hist = r_arr[t - vol_win + 1 : t + 1] @ w_base
        port_vol = float(np.std(port_hist, ddof=1) * np.sqrt(ann_factor))
        if port_vol > 1e-8:
            scale = min(1.0, target_vol / port_vol)
        else:
            scale = 1.0
        w_arr[t] = w_base * scale

    return pd.DataFrame(w_arr, index=mom_score.index, columns=mom_score.columns)


def simulate_portfolio(
    uni: UniverseData,
    target_weights: pd.DataFrame,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """
    Simulate portfolio with zero lookahead:
      - Target weight decided at close[t] is executed for bar t+1 (if asset is open at t+1).
      - Turnover = sum(|w_exec[t+1] - w_drifted[t]|).
      - Spread+Slippage cost = 0.5 * spread_frac[t+1] * (1 + SLIP_FRAC) * |dw|.
      - Swap cost = dt_days[t+1] * (pos_w * swap_long_frac[t] + neg_w * swap_short_frac[t]).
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
        # Signal computed at t-1 close; execute at t if asset is open, else hold drifted weight
        desired = w_tgt[t - 1]
        open_now = is_open[t]
        w_new = np.where(open_now, desired, w_prev_drifted)

        dw = np.abs(w_new - w_prev_drifted)
        to_bar = float(np.sum(dw))
        turnover[t] = to_bar

        # Half-spread per one-way trade + 15% slippage
        tc = float(np.sum(dw * 0.5 * spr[t] * (1.0 + SLIP_FRAC)))

        # Swap cost (note: swap_long / swap_short are <= 0 when cost, > 0 when credit)
        pos_w = np.maximum(w_new, 0.0)
        neg_w = np.maximum(-w_new, 0.0)
        swap_pnl = float(dt[t] * np.sum(pos_w * sw_l[t - 1] + neg_w * sw_s[t - 1]))

        g_r = float(np.sum(w_new * ret[t]))
        n_r = g_r - tc + swap_pnl

        gross_ret[t] = g_r
        net_ret[t] = n_r

        # Drift weights to end of bar t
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


def calc_metrics(
    rets: pd.Series,
    turnover: pd.Series,
    ann_factor: int,
    bars_per_day: int,
) -> dict[str, float]:
    """Compute Sharpe, CAGR, MaxDD, Calmar, Daily Turnover, WinRate, t-stat."""
    r = rets.to_numpy(dtype=float)
    to = turnover.to_numpy(dtype=float)
    n = len(r)
    if n < 10:
        return {
            "sharpe": np.nan,
            "cagr": np.nan,
            "maxdd": np.nan,
            "calmar": np.nan,
            "turnover_day": np.nan,
            "winrate": np.nan,
            "tstat": np.nan,
        }

    mean_r = float(np.mean(r))
    std_r = float(np.std(r, ddof=1))
    sharpe = (mean_r / std_r * np.sqrt(ann_factor)) if std_r > 1e-12 else 0.0
    tstat = (mean_r / (std_r / np.sqrt(n))) if std_r > 1e-12 else 0.0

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
        "calmar": calmar,
        "turnover_day": turnover_day,
        "winrate": winrate,
        "tstat": tstat,
    }


def run_experiments() -> list[dict]:
    """Run all D1 and H4 cross-sectional & rotation experiments."""
    results: list[dict] = []

    for freq in ["D1", "H4"]:
        uni = load_universe(freq)
        bpd = uni.bars_per_day
        vol_win = 20 * bpd
        vol_ann = uni.ret.rolling(vol_win).std(ddof=1) * np.sqrt(uni.ann_factor)
        factors = compute_factors(uni)

        # Warmup mask: only evaluate after longest rolling window (60d + 3d)
        warmup = 65 * bpd
        eval_idx = uni.close.index[warmup:]
        splits = {
            "IS": eval_idx < IS_END,
            "VALID": (eval_idx >= IS_END) & (eval_idx < VALID_END),
            "HOLDOUT": eval_idx >= VALID_END,
        }

        # 1. Cross-sectional L/S factors (K=2 and K=3)
        for k in [2, 3]:
            for fname, fscore in factors.items():
                w_tgt = build_ls_weights(fscore, vol_ann, top_k=k)
                g_ret, n_ret, to = simulate_portfolio(uni, w_tgt)

                for sp_name, sp_mask in splits.items():
                    sub_idx = eval_idx[sp_mask]
                    gm = calc_metrics(g_ret.loc[sub_idx], to.loc[sub_idx], uni.ann_factor, bpd)
                    nm = calc_metrics(n_ret.loc[sub_idx], to.loc[sub_idx], uni.ann_factor, bpd)
                    results.append(
                        {
                            "freq": freq,
                            "strategy": f"{fname}_K{k}",
                            "type": f"L/S K={k}",
                            "split": sp_name,
                            "n_bars": len(sub_idx),
                            "gross": gm,
                            "net": nm,
                        }
                    )

        # 2. Long-Only Top-2 Vol-Targeted Rotation (Unconstrained & Mom>0 Cash Filter)
        for req_pos, sname in [
            (False, "LO_Top2_VolTgt10"),
            (True, "LO_Top2_VolTgt10_PosMom"),
        ]:
            w_tgt = build_long_only_vol_target_weights(
                mom_score=factors["CS_Mom_20d"],
                ret_df=uni.ret,
                vol_ann=vol_ann,
                top_k=2,
                target_vol=0.10,
                require_pos_mom=req_pos,
                vol_win=vol_win,
                ann_factor=uni.ann_factor,
            )
            g_ret, n_ret, to = simulate_portfolio(uni, w_tgt)
            for sp_name, sp_mask in splits.items():
                sub_idx = eval_idx[sp_mask]
                gm = calc_metrics(g_ret.loc[sub_idx], to.loc[sub_idx], uni.ann_factor, bpd)
                nm = calc_metrics(n_ret.loc[sub_idx], to.loc[sub_idx], uni.ann_factor, bpd)
                results.append(
                    {
                        "freq": freq,
                        "strategy": sname,
                        "type": "Long-Only",
                        "split": sp_name,
                        "n_bars": len(sub_idx),
                        "gross": gm,
                        "net": nm,
                    }
                )

    return results


def format_report(results: list[dict]) -> str:
    """Format full markdown report for reports/lab_cross_sectional.md."""
    lines = [
        "# Cross-Sectional & Portfolio Factor Lab (`D1` & `H4`)",
        "",
        "## Experimental Setup",
        "- **Universe (11 assets):** `XAUUSD, XAGUSD, EURUSD, USDJPY, GBPJPY, "
        "GER40, USA100, USA500, USOIL.S, BTCUSD, ETHUSD`",
        "- **Timeframes:** Daily (`D1`, synchronous all-11 open days) and 4-Hourly (`H4`, `>=8` "
        "open assets per bar; closed-market bars freeze weights with zero phantom turnover).",
        "- **Chronological Splits (Zero Lookahead):** `IS < 2024-01-01` | "
        "`VALID 2024-01-01..2025-06-30` | `HOLDOUT >= 2025-07-01`",
        "- **Cost Model:**",
        "  - Turnover-based spread + 15% slippage: "
        "`0.5 * spread_eff * point / close * (1 + 0.15) * |dw_i|` per rebalance.",
        "  - Daily swap financing (`data/*_spec.csv`): "
        "`dt_days * (w+ * swap_long + w- * swap_short) * point / close`.",
        "- **Position Sizing:**",
        "  - L/S Factors (`K=2` and `K=3`): Inverse-20d-volatility weighted, "
        "`+0.50` Long / `-0.50` Short (`1.0x` gross, dollar-neutral).",
        "  - Long-Only Rotation: Top-2 `CS_Mom_20d`, inverse-vol weighted, "
        "10% annualized causal vol-target (capped at `1.0x` leverage, remainder in cash).",
        "",
    ]

    for freq in ["D1", "H4"]:
        lines.append(f"## {freq} Results (Net & Gross)")
        lines.append("")
        lines.append(
            "| Strategy | Split | Gross Sh | Net Sh | Gross CAGR | Net CAGR | "
            "Net MaxDD | Net Calmar | Turn/Day | Net Win% | Net t-stat |"
        )
        lines.append(
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
        )

        sub = [r for r in results if r["freq"] == freq]
        for r in sub:
            g = r["gross"]
            n = r["net"]
            lines.append(
                f"| `{r['strategy']}` | {r['split']} | "
                f"{g['sharpe']:+.2f} | **{n['sharpe']:+.2f}** | "
                f"{g['cagr']*100:+.2f}% | {n['cagr']*100:+.2f}% | "
                f"{n['maxdd']*100:.2f}% | {n['calmar']:+.2f} | "
                f"{n['turnover_day']*100:.1f}% | {n['winrate']*100:.1f}% | "
                f"{n['tstat']:+.2f} |"
            )
        lines.append("")

    # Summary of Holdout survivors (Net Sharpe > 0.5 across IS, VALID, HOLDOUT)
    lines.append("## Cross-Split Survivors (Net Sharpe > 0.5 in IS, VALID, and HOLDOUT)")
    lines.append("")
    by_key: dict[tuple[str, str], dict[str, dict]] = {}
    for r in results:
        by_key.setdefault((r["freq"], r["strategy"]), {})[r["split"]] = r

    survivors = []
    for (freq, strat), sp_map in by_key.items():
        if all(sp in sp_map for sp in ["IS", "VALID", "HOLDOUT"]):
            sh_is = sp_map["IS"]["net"]["sharpe"]
            sh_va = sp_map["VALID"]["net"]["sharpe"]
            sh_ho = sp_map["HOLDOUT"]["net"]["sharpe"]
            if sh_is > 0.5 and sh_va > 0.5 and sh_ho > 0.5:
                survivors.append((freq, strat, sh_is, sh_va, sh_ho, sp_map["HOLDOUT"]["net"]))

    if survivors:
        lines.append(
            "| Freq | Strategy | IS Net Sh | VALID Net Sh | HOLDOUT Net Sh | "
            "HOLDOUT CAGR | HOLDOUT MaxDD | HOLDOUT t-stat |"
        )
        lines.append("|---|---|---:|---:|---:|---:|---:|---:|")
        for freq, strat, s1, s2, s3, ho in survivors:
            lines.append(
                f"| {freq} | `{strat}` | {s1:+.2f} | {s2:+.2f} | **{s3:+.2f}** | "
                f"{ho['cagr']*100:+.2f}% | {ho['maxdd']*100:.2f}% | {ho['tstat']:+.2f} |"
            )
    else:
        lines.append("_No strategy achieved Net Sharpe > 0.50 simultaneously across all 3 splits._")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    results = run_experiments()
    report = format_report(results)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
