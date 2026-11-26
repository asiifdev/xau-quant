#!/usr/bin/env python3
"""
Market Behavior Discovery (EXP-001, EXP-002, EXP-005)
Multi-asset empirical analysis on M15 and H1 resampled from data/<SYM>_M1.csv.

Outputs:
  - Console summary
  - reports/behavior_discovery_report.md
"""
from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from arch import arch_model
from scipy import stats
from statsmodels.stats.diagnostic import acorr_ljungbox

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "behavior_discovery_report.md"

SYMBOLS = [
    "XAUUSD",
    "XAGUSD",
    "BTCUSD",
    "ETHUSD",
    "EURUSD",
    "USDJPY",
    "GBPJPY",
    "GER40",
    "USA100",
    "USA500",
    "USOIL.S",
]

SPLIT_DATE = pd.Timestamp("2024-07-01")
SLIP_FRAC = 0.15


def load_resampled(sym: str, rule: str) -> tuple[pd.DataFrame, float]:
    """Load M1 CSV + spec, deduplicate timestamps, and resample to `rule`."""
    spec = pd.read_csv(DATA_DIR / f"{sym}_spec.csv").set_index("key")["value"]
    pt = float(spec["point"])

    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "tick_volume", "spread"],
    )
    df["time"] = pd.to_datetime(df["time"], unit="s")
    df = df.drop_duplicates("time").set_index("time").sort_index()

    agg = {
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "tick_volume": "sum",
        "spread": "median",
    }
    res = df.resample(rule).agg(agg).dropna(subset=["open", "close"])
    res["ret"] = np.log(res["close"] / res["close"].shift(1))
    pc = res["close"].shift(1)
    tr = pd.concat(
        [res["high"] - res["low"], (res["high"] - pc).abs(), (res["low"] - pc).abs()],
        axis=1,
    ).max(axis=1)
    res["atr14"] = tr.rolling(14).mean()
    return res, pt


def variance_ratio(ret: np.ndarray, q: int) -> tuple[float, float]:
    """Lo-MacKinlay heteroscedasticity-robust Variance Ratio test."""
    n = len(ret)
    if n < q * 10:
        return np.nan, np.nan
    mu = np.mean(ret)
    r = ret - mu
    var1 = np.sum(r**2) / (n - 1)
    if var1 <= 0:
        return np.nan, np.nan

    # Overlapping q-period returns
    rq = np.convolve(r, np.ones(q), mode="valid")
    m = q * (n - q + 1) * (1.0 - q / n)
    varq = np.sum(rq**2) / m
    vr = varq / var1

    # Heteroscedasticity-robust asymptotic variance
    delta = np.zeros(q - 1)
    denom = (np.sum(r**2)) ** 2
    for k in range(1, q):
        num = np.sum((r[k:] ** 2) * (r[:-k] ** 2))
        delta[k - 1] = n * num / denom
    theta = sum((2.0 * (q - k) / q) ** 2 * delta[k - 1] for k in range(1, q))
    z = (vr - 1.0) / np.sqrt(theta) if theta > 0 else np.nan
    return float(vr), float(z)


def hurst_aggvar(log_px: np.ndarray) -> float:
    """Estimate Hurst exponent via aggregated variance scaling of returns."""
    r = np.diff(log_px)
    lags = [2, 4, 8, 16, 32, 64]
    vars_ = []
    valid_lags = []
    for k in lags:
        if len(r) < k * 20:
            continue
        m = (len(r) // k) * k
        agg = r[:m].reshape(-1, k).sum(axis=1)
        v = np.var(agg, ddof=1)
        if v > 0:
            vars_.append(np.log(v))
            valid_lags.append(np.log(k))
    if len(valid_lags) < 3:
        return np.nan
    slope, _ = np.polyfit(valid_lags, vars_, 1)
    return float(slope / 2.0)


def analyze_exp001(df: pd.DataFrame, pt: float) -> dict:
    """EXP-001: Distribution, stationarity, persistence, IS vs OOS."""
    r_all = df["ret"].dropna()
    r_is = r_all[r_all.index < SPLIT_DATE]
    r_oos = r_all[r_all.index >= SPLIT_DATE]

    # Cost/ATR on recent 2 years (realistic spreads)
    recent = df[df.index >= df.index.max() - pd.Timedelta(days=730)]
    spr_med = recent.loc[recent["spread"] > 0, "spread"].median() * pt
    cost = spr_med * (1.0 + SLIP_FRAC)
    atr_med = recent["atr14"].median()
    cost_atr = cost / atr_med if atr_med > 0 else np.nan

    arr = r_all.to_numpy()
    skew = float(stats.skew(arr))
    kurt = float(stats.kurtosis(arr))  # excess kurtosis
    lb = acorr_ljungbox(arr, lags=[10], return_df=True)
    lb_p = float(lb["lb_pvalue"].iloc[0])

    rho1_is = float(r_is.autocorr(lag=1)) if len(r_is) > 100 else np.nan
    rho1_oos = float(r_oos.autocorr(lag=1)) if len(r_oos) > 100 else np.nan

    vr4_is, z4_is = variance_ratio(r_is.to_numpy(), 4)
    vr4_oos, z4_oos = variance_ratio(r_oos.to_numpy(), 4)
    vr16_all, z16_all = variance_ratio(arr, 16)
    h = hurst_aggvar(np.log(df["close"].to_numpy()))

    return {
        "bars": len(df),
        "cost_atr": cost_atr,
        "skew": skew,
        "kurt": kurt,
        "lb_p10": lb_p,
        "rho1_is": rho1_is,
        "rho1_oos": rho1_oos,
        "vr4_is": vr4_is,
        "z4_is": z4_is,
        "vr4_oos": vr4_oos,
        "z4_oos": z4_oos,
        "vr16_all": vr16_all,
        "z16_all": z16_all,
        "hurst": h,
    }


def analyze_exp002(df: pd.DataFrame) -> dict:
    """EXP-002: Volatility clustering (ARCH/GARCH) & session volatility."""
    r = df["ret"].dropna()
    r2 = r**2
    lb2 = acorr_ljungbox(r2.to_numpy(), lags=[10], return_df=True)
    lb2_p = float(lb2["lb_pvalue"].iloc[0])

    # Fit GARCH(1,1) on IS, evaluate 1-step variance forecast vs rolling-20 on OOS
    r_pct = r * 100.0
    r_is = r_pct[r_pct.index < SPLIT_DATE]
    r_oos = r_pct[r_pct.index >= SPLIT_DATE]

    garch_persist = np.nan
    r2_garch_oos = np.nan
    r2_roll_oos = np.nan
    if len(r_is) > 500 and len(r_oos) > 200:
        try:
            am = arch_model(r_pct, vol="Garch", p=1, q=1, dist="normal")
            res = am.fit(last_obs=r_is.index[-1], disp="off")
            params = res.params
            garch_persist = float(params.get("alpha[1]", 0.0) + params.get("beta[1]", 0.0))

            # Causal 1-step-ahead variance forecast on OOS using IS-fitted parameters
            fcast = res.forecast(horizon=1, start=r_is.index[-1], reindex=False)
            cond_var = fcast.variance["h.1"] / 10000.0
            # Align to OOS: forecast made at t-1 predicts realized r_t^2
            pred_garch = cond_var.shift(1).reindex(r_oos.index)
            roll_var = (r.rolling(20).std() ** 2).shift(1).reindex(r_oos.index)
            realized = (r_oos / 100.0) ** 2

            valid = pred_garch.notna() & roll_var.notna() & realized.notna()
            if valid.sum() > 100:
                y = realized[valid].to_numpy()
                r2_garch_oos = float(np.corrcoef(pred_garch[valid].to_numpy(), y)[0, 1] ** 2)
                r2_roll_oos = float(np.corrcoef(roll_var[valid].to_numpy(), y)[0, 1] ** 2)
        except Exception:
            pass

    # Session volatility ratio (max hourly vol / min hourly vol)
    tmp = pd.DataFrame({"abs_r": r.abs(), "hour": r.index.hour})
    hourly_vol = tmp.groupby("hour")["abs_r"].mean()
    peak_hr = int(hourly_vol.idxmax())
    trough_hr = int(hourly_vol.idxmin())
    vol_ratio_hr = float(hourly_vol.max() / hourly_vol.min()) if hourly_vol.min() > 0 else np.nan

    return {
        "lb2_p10": lb2_p,
        "garch_ab": garch_persist,
        "r2_garch_oos": r2_garch_oos,
        "r2_roll_oos": r2_roll_oos,
        "peak_hr": peak_hr,
        "trough_hr": trough_hr,
        "vol_ratio_hr": vol_ratio_hr,
    }


def analyze_exp005(returns_dict: dict[str, pd.Series]) -> pd.DataFrame:
    """EXP-005: Cross-asset contemporaneous & lag-1 predictive correlation (IS vs OOS)."""
    df = pd.DataFrame(returns_dict).dropna(how="all")
    is_df = df[df.index < SPLIT_DATE]
    oos_df = df[df.index >= SPLIT_DATE]

    rows = []
    syms = list(returns_dict.keys())
    n_tests = len(syms) * (len(syms) - 1)
    alpha_bonf = 0.05 / max(n_tests, 1)

    for src in syms:
        for tgt in syms:
            if src == tgt:
                continue
            # Lag-1: src at t-1 predicts tgt at t
            pair_is = pd.concat([is_df[src].shift(1), is_df[tgt]], axis=1).dropna()
            pair_oos = pd.concat([oos_df[src].shift(1), oos_df[tgt]], axis=1).dropna()
            if len(pair_is) < 500 or len(pair_oos) < 500:
                continue
            r_is, p_is = stats.pearsonr(pair_is.iloc[:, 0], pair_is.iloc[:, 1])
            r_oos, p_oos = stats.pearsonr(pair_oos.iloc[:, 0], pair_oos.iloc[:, 1])
            contemp = float(df[src].corr(df[tgt]))
            same_sign = (r_is * r_oos) > 0
            sig_both = (p_is < alpha_bonf) and (p_oos < alpha_bonf) and same_sign
            rows.append(
                {
                    "leader": src,
                    "target": tgt,
                    "contemp_corr": contemp,
                    "lag1_is": float(r_is),
                    "p_is": float(p_is),
                    "lag1_oos": float(r_oos),
                    "p_oos": float(p_oos),
                    "n_oos": len(pair_oos),
                    "sig_bonf_both": sig_both,
                }
            )
    out = pd.DataFrame(rows)
    if not out.empty:
        out["abs_oos"] = out["lag1_oos"].abs()
        out = out.sort_values(["sig_bonf_both", "abs_oos"], ascending=[False, False]).drop(
            columns=["abs_oos"]
        )
    return out


def main() -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = [
        "# Market Behavior Discovery Report (EXP-001, EXP-002, EXP-005)",
        "",
        f"Split kronologis: **IS** `< {SPLIT_DATE.date()}` | **OOS** `>= {SPLIT_DATE.date()}`.",
        "Sumber data: `data/<SYM>_M1.csv` (timestamp broker server time), "
        "di-resample bersih ke `M15` dan `H1`.",
        "",
    ]

    for tf_label, rule in [("H1", "1h"), ("M15", "15min")]:
        print(f"\n=== Running {tf_label} ===")
        exp1_rows = []
        exp2_rows = []
        ret_map: dict[str, pd.Series] = {}

        for sym in SYMBOLS:
            df, pt = load_resampled(sym, rule)
            ret_map[sym] = df["ret"]
            e1 = analyze_exp001(df, pt)
            e2 = analyze_exp002(df)
            exp1_rows.append({"sym": sym, **e1})
            exp2_rows.append({"sym": sym, **e2})
            print(
                f"  {sym:<8} bars={e1['bars']:>6} cost/ATR={e1['cost_atr']:.2f} "
                f"VR4(IS/OOS)={e1['vr4_is']:.3f}/{e1['vr4_oos']:.3f} "
                f"z4(IS/OOS)={e1['z4_is']:+.2f}/{e1['z4_oos']:+.2f} "
                f"H={e1['hurst']:.3f} GARCH(a+b)={e2['garch_ab']:.3f}"
            )

        df1 = pd.DataFrame(exp1_rows)
        df2 = pd.DataFrame(exp2_rows)
        df5 = analyze_exp005(ret_map)

        lines.append(f"## Timeframe: {tf_label}")
        lines.append("")
        lines.append("### EXP-001: Return Distribution, Persistence & Mean Reversion")
        lines.append("")
        lines.append(
            "| Sym | Bars | Cost/ATR | Skew | ExKurt | rho1 (IS/OOS) "
            "| VR4 (IS/OOS) | z4 (IS/OOS) | VR16 (z16) | Hurst |"
        )
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for _, r in df1.iterrows():
            lines.append(
                f"| {r['sym']} | {int(r['bars'])} | {r['cost_atr']:.2f} "
                f"| {r['skew']:+.2f} | {r['kurt']:.1f} | "
                f"{r['rho1_is']:+.3f}/{r['rho1_oos']:+.3f} | "
                f"{r['vr4_is']:.3f}/{r['vr4_oos']:.3f} | "
                f"{r['z4_is']:+.2f}/{r['z4_oos']:+.2f} | "
                f"{r['vr16_all']:.3f} ({r['z16_all']:+.2f}) | {r['hurst']:.3f} |"
            )
        lines.append("")

        lines.append("### EXP-002: Volatility Clustering & Hourly Seasonality")
        lines.append("")
        lines.append(
            "| Sym | LB(r^2) p-val | GARCH(1,1) a+b | OOS R2 GARCH "
            "| OOS R2 Roll20 | Peak Hr (server) | Trough Hr | Peak/Trough Vol |"
        )
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
        for _, r in df2.iterrows():
            lines.append(
                f"| {r['sym']} | {r['lb2_p10']:.2e} | {r['garch_ab']:.3f} | "
                f"{r['r2_garch_oos']:.4f} | {r['r2_roll_oos']:.4f} | "
                f"{int(r['peak_hr']):02d}:00 | {int(r['trough_hr']):02d}:00 "
                f"| {r['vol_ratio_hr']:.2f}x |"
            )
        lines.append("")

        lines.append("### EXP-005: Cross-Asset Lag-1 Lead-Lag (Top 12 by |OOS corr|)")
        lines.append("")
        n_sig = int(df5["sig_bonf_both"].sum()) if not df5.empty else 0
        lines.append(
            f"Pasangan lolos Bonferroni (p < 0.05/N di IS & OOS, tanda konsisten): "
            f"**{n_sig}** / {len(df5)}."
        )
        lines.append("")
        lines.append(
            "| Leader (t-1) -> Target (t) | Contemp | Lag1 IS (p) "
            "| Lag1 OOS (p) | N OOS | Lolos Bonf |"
        )
        lines.append("|---|---:|---:|---:|---:|:---:|")
        for _, r in df5.head(12).iterrows():
            lines.append(
                f"| {r['leader']} -> {r['target']} | {r['contemp_corr']:+.3f} | "
                f"{r['lag1_is']:+.4f} ({r['p_is']:.1e}) "
                f"| {r['lag1_oos']:+.4f} ({r['p_oos']:.1e}) | "
                f"{int(r['n_oos'])} | {'YES' if r['sig_bonf_both'] else 'no'} |"
            )
        lines.append("")

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport saved to {REPORT_PATH}")


if __name__ == "__main__":
    main()
