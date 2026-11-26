#!/usr/bin/env python3
"""
Deep Market Behavior Experiments:
  - EXP-002b: GARCH(1,1) OOS QLIKE & R2 vs Rolling-20 baseline
  - EXP-003:  Causal 3-state Gaussian HMM Regime Detection (fit IS, causal forward filter OOS)
  - EXP-004:  Conditional Price Structure (Wick-to-Body Rejection, Compression Breakout) IS vs OOS
  - EXP-005b: Audit of BTCUSD(t-1) -> USA100/USA500/GER40(t) H1 (Continuous vs Gap + Net Expectancy)

Outputs:
  - reports/deep_behavior_report.md
"""
from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from arch import arch_model
from hmmlearn.hmm import GaussianHMM
from scipy import stats

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "deep_behavior_report.md"

SPLIT_DATE = pd.Timestamp("2024-07-01")
SLIP_FRAC = 0.15


def load_bars(sym: str, rule: str = "1h") -> tuple[pd.DataFrame, float]:
    spec = pd.read_csv(DATA_DIR / f"{sym}_spec.csv").set_index("key")["value"]
    pt = float(spec["point"])
    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "tick_volume", "spread"],
    )
    df["time"] = pd.to_datetime(df["time"], unit="s")
    df = df.drop_duplicates("time").set_index("time").sort_index()
    res = (
        df.resample(rule)
        .agg(
            {
                "open": "first",
                "high": "max",
                "low": "min",
                "close": "last",
                "tick_volume": "sum",
                "spread": "median",
            }
        )
        .dropna(subset=["open", "close"])
    )
    res["ret"] = np.log(res["close"] / res["close"].shift(1))
    pc = res["close"].shift(1)
    tr = pd.concat(
        [res["high"] - res["low"], (res["high"] - pc).abs(), (res["low"] - pc).abs()],
        axis=1,
    ).max(axis=1)
    res["atr14"] = tr.rolling(14).mean()

    recent = res[res.index >= res.index.max() - pd.Timedelta(days=730)]
    spr_med = recent.loc[recent["spread"] > 0, "spread"].median() * pt
    cost = spr_med * (1.0 + SLIP_FRAC)
    return res, cost


def exp002b_garch_oos(bars: dict[str, pd.DataFrame]) -> list[str]:
    lines = [
        "## EXP-002b: GARCH(1,1) OOS Volatility Forecast vs Rolling-20 Baseline (H1)",
        "",
        "| Sym | GARCH a+b | OOS R2 GARCH | OOS R2 Roll20 | OOS QLIKE GARCH | OOS QLIKE Roll20 | GARCH Wins? |",
        "|---|---:|---:|---:|---:|---:|:---:|",
    ]
    for sym, df in bars.items():
        r = df["ret"].dropna()
        r_pct = r * 100.0
        r_is = r_pct[r_pct.index < SPLIT_DATE]
        r_oos = r_pct[r_pct.index >= SPLIT_DATE]

        am = arch_model(r_pct, vol="Garch", p=1, q=1, dist="normal")
        res_is = am.fit(last_obs=r_is.index[-1], disp="off")
        ab = float(res_is.params.get("alpha[1]", 0.0) + res_is.params.get("beta[1]", 0.0))

        # Apply fixed IS parameters across full sample (1-step ahead without future param leakage)
        res_fixed = am.fix(res_is.params)
        cond_var = (res_fixed.conditional_volatility / 100.0) ** 2
        pred_garch = cond_var.reindex(r_oos.index)
        pred_roll = (r.rolling(20).std() ** 2).shift(1).reindex(r_oos.index)
        realized = (r_oos / 100.0) ** 2

        valid = pred_garch.notna() & pred_roll.notna() & (pred_garch > 1e-12) & (pred_roll > 1e-12)
        y = np.maximum(realized[valid].to_numpy(), 1e-12)
        pg = pred_garch[valid].to_numpy()
        pr = pred_roll[valid].to_numpy()

        r2_g = float(np.corrcoef(pg, y)[0, 1] ** 2)
        r2_r = float(np.corrcoef(pr, y)[0, 1] ** 2)
        # QLIKE = mean(y/sigma2 - log(y/sigma2) - 1) -> lower is better
        ql_g = float(np.mean(y / pg - np.log(y / pg) - 1.0))
        ql_r = float(np.mean(y / pr - np.log(y / pr) - 1.0))
        wins = "YES" if (ql_g < ql_r and r2_g > r2_r) else ("QLIKE" if ql_g < ql_r else "no")
        lines.append(
            f"| {sym} | {ab:.3f} | {r2_g:.4f} | {r2_r:.4f} | {ql_g:.4f} | {ql_r:.4f} | {wins} |"
        )
    lines.append("")
    return lines


def causal_hmm_filter(model: GaussianHMM, X: np.ndarray) -> np.ndarray:
    """Causal forward filtering P(S_t | X_1..X_t) with zero future look-ahead."""
    log_lik = model._compute_log_likelihood(X)
    log_start = np.log(np.clip(model.startprob_, 1e-12, 1.0))
    log_trans = np.log(np.clip(model.transmat_, 1e-12, 1.0))

    n, k = log_lik.shape
    post = np.zeros((n, k), dtype=np.float64)

    log_alpha = log_start + log_lik[0]
    log_alpha -= np.max(log_alpha)
    p = np.exp(log_alpha)
    post[0] = p / p.sum()

    for t in range(1, n):
        # log(sum_i alpha_{t-1, i} * trans_{i, j})
        prev_log = np.log(np.clip(post[t - 1], 1e-12, 1.0))[:, None] + log_trans
        m = np.max(prev_log, axis=0)
        pred_log = m + np.log(np.sum(np.exp(prev_log - m), axis=0))
        log_alpha = pred_log + log_lik[t]
        log_alpha -= np.max(log_alpha)
        p = np.exp(log_alpha)
        post[t] = p / p.sum()
    return post


def exp003_hmm_regimes(bars: dict[str, pd.DataFrame]) -> list[str]:
    lines = [
        "## EXP-003: Causal 3-State Gaussian HMM Regime Detection (H1, Fit IS -> Causal Filter OOS)",
        "",
        "| Sym | State (sorted by vol) | OOS % Time | Avg Dur (h) | OOS AnnVol | OOS rho1 | Mean |ret|/ATR |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for sym, df in bars.items():
        r = df["ret"]
        vol_short = r.rolling(12).std()
        vol_long = r.rolling(72).std()
        feat = pd.DataFrame(
            {
                "abs_ret": r.abs() / (vol_long + 1e-9),
                "vol_ratio": vol_short / (vol_long + 1e-9),
                "range_atr": (df["high"] - df["low"]) / (df["atr14"] + 1e-9),
            },
            index=df.index,
        ).dropna()

        feat_is = feat[feat.index < SPLIT_DATE]
        feat_oos = feat[feat.index >= SPLIT_DATE]
        mu = feat_is.mean()
        sd = feat_is.std().replace(0, 1.0)
        X_is = ((feat_is - mu) / sd).to_numpy()
        X_oos = ((feat_oos - mu) / sd).to_numpy()

        hmm = GaussianHMM(n_components=3, covariance_type="diag", n_iter=200, random_state=42)
        hmm.fit(X_is)

        # Sort states by IS volatility (feature 0 + 1 mean)
        state_score = hmm.means_[:, 0] + hmm.means_[:, 1]
        order = np.argsort(state_score)
        inv_order = {int(orig): rank for rank, orig in enumerate(order)}
        labels = ["LOW_VOL", "MID_VOL", "HIGH_VOL"]

        post_oos = causal_hmm_filter(hmm, X_oos)
        raw_states = np.argmax(post_oos, axis=1)
        states = np.array([inv_order[int(s)] for s in raw_states])

        r_oos = r.reindex(feat_oos.index)
        atr_oos = df["atr14"].reindex(feat_oos.index)
        px_oos = df["close"].reindex(feat_oos.index)
        next_r = r_oos.shift(-1)

        for s_idx, s_name in enumerate(labels):
            mask = states == s_idx
            pct = float(mask.mean() * 100.0)
            # Avg run length
            runs = np.diff(np.where(np.concatenate(([False], mask, [False])))[0])[::2]
            avg_dur = float(runs.mean()) if len(runs) > 0 else 0.0
            sub_r = r_oos[mask]
            ann_vol = float(sub_r.std() * np.sqrt(24 * 252)) if len(sub_r) > 10 else np.nan
            # Conditional autocorrelation: corr(r_t, r_{t+1} | S_t = s)
            valid = mask & r_oos.notna().to_numpy() & next_r.notna().to_numpy()
            rho1 = (
                float(np.corrcoef(r_oos[valid], next_r[valid])[0, 1])
                if valid.sum() > 30
                else np.nan
            )
            mag = float((sub_r.abs() * px_oos[mask] / atr_oos[mask]).mean()) if len(sub_r) > 10 else np.nan
            lines.append(
                f"| {sym} | {s_name} | {pct:.1f}% | {avg_dur:.1f} | {ann_vol:.1%} | {rho1:+.3f} | {mag:.2f} |"
            )
    lines.append("")
    return lines


def _eval_signals(df: pd.DataFrame, sig: pd.Series, cost: float, hold: int = 4) -> tuple[int, float, float, float]:
    """Evaluate directional signal (+1/-1) entering at next bar open, holding `hold` bars."""
    # Entry at bar t+1 open, exit at bar t+hold close
    entry = df["open"].shift(-1)
    exit_px = df["close"].shift(-hold)
    atr = df["atr14"]
    valid = (sig != 0) & entry.notna() & exit_px.notna() & (atr > 0)
    if valid.sum() < 20:
        return int(valid.sum()), np.nan, np.nan, np.nan
    pnl_r = sig[valid] * (exit_px[valid] - entry[valid]) / atr[valid] - (cost / atr[valid])
    arr = pnl_r.to_numpy()
    mean_r = float(np.mean(arr))
    t_stat = float(mean_r / (np.std(arr, ddof=1) / np.sqrt(len(arr)))) if np.std(arr) > 0 else 0.0
    wr = float((arr > 0).mean() * 100.0)
    return int(len(arr)), mean_r, t_stat, wr


def exp004_structure(bars: dict[str, pd.DataFrame], costs: dict[str, float]) -> list[str]:
    lines = [
        "## EXP-004: Conditional Price Structure (H1, Cost-Aware 4h Hold, IS vs OOS)",
        "",
        "| Sym | Pattern | N (IS/OOS) | Net expR IS (t) | Net expR OOS (t) | WR OOS |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for sym, df in bars.items():
        cost = costs[sym]
        rng = (df["high"] - df["low"]).replace(0, np.nan)
        body = (df["close"] - df["open"]).abs()
        upper_wick = df["high"] - df[["open", "close"]].max(axis=1)
        lower_wick = df[["open", "close"]].min(axis=1) - df["low"]

        # 1. Pinbar / Wick Rejection (wick >= 60% of range, body <= 25% of range, range >= 0.8 ATR)
        bull_pin = (lower_wick / rng >= 0.60) & (body / rng <= 0.25) & (rng >= 0.8 * df["atr14"])
        bear_pin = (upper_wick / rng >= 0.60) & (body / rng <= 0.25) & (rng >= 0.8 * df["atr14"])
        sig_pin = pd.Series(0, index=df.index)
        sig_pin[bull_pin] = 1
        sig_pin[bear_pin] = -1

        # 2. Compression -> Breakout (ATR6/ATR48 < 0.70 and close breaks 12-bar high/low)
        tr_atr6 = rng.rolling(6).mean()
        tr_atr48 = rng.rolling(48).mean()
        comp = (tr_atr6 / tr_atr48) < 0.70
        hi12 = df["high"].shift(1).rolling(12).max()
        lo12 = df["low"].shift(1).rolling(12).min()
        sig_brk = pd.Series(0, index=df.index)
        sig_brk[comp & (df["close"] > hi12)] = 1
        sig_brk[comp & (df["close"] < lo12)] = -1

        # 3. Compression -> Fade Breakout (mean reversion on false breakout)
        sig_fade = -sig_brk

        df_is = df[df.index < SPLIT_DATE]
        df_oos = df[df.index >= SPLIT_DATE]
        for name, sig in [("WickReject", sig_pin), ("CompBreakout", sig_brk), ("CompFade", sig_fade)]:
            n_is, r_is, t_is, _ = _eval_signals(df_is, sig.reindex(df_is.index), cost)
            n_oos, r_oos, t_oos, wr_oos = _eval_signals(df_oos, sig.reindex(df_oos.index), cost)
            lines.append(
                f"| {sym} | {name} | {n_is}/{n_oos} | {r_is:+.3f} ({t_is:+.2f}) | {r_oos:+.3f} ({t_oos:+.2f}) | {wr_oos:.1f}% |"
            )
    lines.append("")
    return lines


def exp005b_leadlag_audit(bars: dict[str, pd.DataFrame], costs: dict[str, float]) -> list[str]:
    lines = [
        "## EXP-005b: Audit of BTCUSD(t-1) -> Equity Indices(t) on H1 (Continuous vs Gap Bars)",
        "",
        "| Target | Subset | N (IS/OOS) | Corr IS (p) | Corr OOS (p) | OOS Net expR (1h) | OOS t-stat |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    btc = bars["BTCUSD"]
    for tgt_sym in ["USA100", "USA500", "GER40"]:
        tgt = bars[tgt_sym]
        # Align target bars with BTC cumulative return since target's previous bar!
        # Wait: first check exact 1h continuous vs gap (>1h)
        tgt_dt = tgt.index.to_series().diff().dt.total_seconds() / 3600.0
        # For continuous 1h bars: BTC return at t-1h
        btc_ret_1h = btc["ret"].reindex(tgt.index - pd.Timedelta(hours=1))
        btc_ret_1h.index = tgt.index

        # Also compute BTC cumulative return over the exact closed gap [prev_tgt_time, tgt_time - 1h]
        prev_t = tgt.index.to_series().shift(1)
        btc_log_close = np.log(btc["close"])
        btc_at_open_window = btc_log_close.reindex(tgt.index, method="ffill")
        btc_at_prev = btc_log_close.reindex(prev_t, method="ffill")
        btc_at_prev.index = tgt.index
        btc_gap_ret = btc_at_open_window - btc_at_prev

        cost = costs[tgt_sym]
        for label, mask_fn, sig_series in [
            ("Continuous (dt==1h)", lambda d: d == 1.0, btc_ret_1h),
            ("Gap/Open (dt>1h)", lambda d: d > 1.0, btc_gap_ret),
        ]:
            valid_mask = mask_fn(tgt_dt) & sig_series.notna() & tgt["ret"].notna()
            is_m = valid_mask & (tgt.index < SPLIT_DATE)
            oos_m = valid_mask & (tgt.index >= SPLIT_DATE)

            r_is, p_is = stats.pearsonr(sig_series[is_m], tgt["ret"][is_m])
            r_oos, p_oos = stats.pearsonr(sig_series[oos_m], tgt["ret"][oos_m])

            # Tradeable check on OOS: enter at tgt open (bar t open), exit at bar t close
            # Only trade when |signal| > 0.5%
            trade_m = oos_m & (sig_series.abs() > 0.005) & (tgt["atr14"] > 0)
            if trade_m.sum() >= 10:
                dir_ = np.sign(sig_series[trade_m])
                pnl_r = (
                    dir_ * (tgt["close"][trade_m] - tgt["open"][trade_m]) / tgt["atr14"][trade_m]
                    - cost / tgt["atr14"][trade_m]
                )
                exp_r = float(pnl_r.mean())
                t_val = float(exp_r / (pnl_r.std(ddof=1) / np.sqrt(len(pnl_r))))
            else:
                exp_r, t_val = np.nan, np.nan

            lines.append(
                f"| {tgt_sym} | {label} | {int(is_m.sum())}/{int(oos_m.sum())} | "
                f"{r_is:+.4f} ({p_is:.1e}) | {r_oos:+.4f} ({p_oos:.1e}) | "
                f"{exp_r:+.3f} (n={int(trade_m.sum())}) | {t_val:+.2f} |"
            )
    lines.append("")
    return lines


def main() -> None:
    syms = ["XAUUSD", "BTCUSD", "GER40", "USA100", "USA500", "EURUSD"]
    bars: dict[str, pd.DataFrame] = {}
    costs: dict[str, float] = {}
    for s in syms:
        print(f"Loading {s} H1...")
        b, c = load_bars(s, "1h")
        bars[s] = b
        costs[s] = c

    lines = [
        "# Deep Market Behavior Report (EXP-002b, EXP-003, EXP-004, EXP-005b)",
        "",
        f"Chronological split: **IS** `< {SPLIT_DATE.date()}` | **OOS** `>= {SPLIT_DATE.date()}`.",
        "Semua model (GARCH, HMM) di-fit **hanya di IS** dan dievaluasi secara kausal di **OOS**.",
        "",
    ]
    lines.extend(exp002b_garch_oos(bars))
    lines.extend(exp003_hmm_regimes(bars))
    lines.extend(exp004_structure(bars, costs))
    lines.extend(exp005b_leadlag_audit(bars, costs))

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"Saved {REPORT_PATH}")


if __name__ == "__main__":
    main()
