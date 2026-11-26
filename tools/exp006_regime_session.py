#!/usr/bin/env python3
"""
EXP-006: Regime-, Session-, and Shock-Conditioned Market Behavior (H1)
Tests whether pooling hours/regimes hid real conditional edges:
  - H6a: Session-specific lag-1 autocorrelation & Asian-range Breakout vs Fade at London/NY open
  - H6b: Causal HMM Regime-conditioned Momentum vs Mean-Reversion
  - H6c: Non-news Large-Shock (> 2.5 ATR) Continuation vs Reversal (1h & 4h)

All evaluated on IS (< 2024-07-01), OOS (>= 2024-07-01), and Recent (2025-01+) after cost/ATR.
"""
from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from hmmlearn.hmm import GaussianHMM

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "exp006_regime_session.md"

SPLIT_OOS = pd.Timestamp("2024-07-01")
SPLIT_REC = pd.Timestamp("2025-01-01")
SLIP_FRAC = 0.15
SYMS = ["XAUUSD", "GER40", "USA100", "EURUSD", "BTCUSD"]


def load_h1(sym: str) -> tuple[pd.DataFrame, float]:
    spec = pd.read_csv(DATA_DIR / f"{sym}_spec.csv").set_index("key")["value"]
    pt = float(spec["point"])
    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "spread"],
    )
    df["time"] = pd.to_datetime(df["time"], unit="s")
    df = df.drop_duplicates("time").set_index("time").sort_index()
    h1 = (
        df.resample("1h")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last", "spread": "median"})
        .dropna(subset=["open", "close"])
    )
    h1["ret"] = np.log(h1["close"] / h1["close"].shift(1))
    pc = h1["close"].shift(1)
    tr = pd.concat(
        [h1["high"] - h1["low"], (h1["high"] - pc).abs(), (h1["low"] - pc).abs()],
        axis=1,
    ).max(axis=1)
    h1["atr14"] = tr.rolling(14).mean()
    recent = h1[h1.index >= h1.index.max() - pd.Timedelta(days=730)]
    cost = float(recent.loc[recent["spread"] > 0, "spread"].median() * pt * (1.0 + SLIP_FRAC))
    return h1, cost


def eval_trade_series(
    df: pd.DataFrame, sig: pd.Series, cost: float, hold: int = 1
) -> dict[str, tuple[int, float, float]]:
    """Return {period_name: (n, net_expR, t_stat)} for IS, OOS, and 2025+."""
    entry = df["open"].shift(-1)
    exit_px = df["close"].shift(-hold)
    atr = df["atr14"]
    valid = (sig != 0) & entry.notna() & exit_px.notna() & (atr > 0)
    pnl_r = sig[valid] * (exit_px[valid] - entry[valid]) / atr[valid] - (cost / atr[valid])

    out = {}
    for label, mask in [
        ("IS", pnl_r.index < SPLIT_OOS),
        ("OOS", pnl_r.index >= SPLIT_OOS),
        ("2025+", pnl_r.index >= SPLIT_REC),
    ]:
        arr = pnl_r[mask].to_numpy()
        if len(arr) < 20:
            out[label] = (len(arr), np.nan, np.nan)
        else:
            m = float(arr.mean())
            sd = float(arr.std(ddof=1))
            t = m / (sd / np.sqrt(len(arr))) if sd > 0 else 0.0
            out[label] = (len(arr), m, float(t))
    return out


def causal_hmm_states(df: pd.DataFrame) -> pd.Series:
    r = df["ret"]
    vol_s = r.rolling(12).std()
    vol_l = r.rolling(72).std()
    feat = pd.DataFrame(
        {
            "abs_r": r.abs() / (vol_l + 1e-9),
            "vol_rat": vol_s / (vol_l + 1e-9),
            "rng_atr": (df["high"] - df["low"]) / (df["atr14"] + 1e-9),
        },
        index=df.index,
    ).dropna()
    f_is = feat[feat.index < SPLIT_OOS]
    mu, sd = f_is.mean(), f_is.std().replace(0, 1.0)
    X_is = ((f_is - mu) / sd).to_numpy()
    X_all = ((feat - mu) / sd).to_numpy()

    hmm = GaussianHMM(n_components=3, covariance_type="diag", n_iter=200, random_state=42)
    hmm.fit(X_is)
    order = np.argsort(hmm.means_[:, 0] + hmm.means_[:, 1])
    inv = {int(o): rk for rk, o in enumerate(order)}

    # Causal forward filter across all rows
    log_lik = hmm._compute_log_likelihood(X_all)
    log_start = np.log(np.clip(hmm.startprob_, 1e-12, 1.0))
    log_trans = np.log(np.clip(hmm.transmat_, 1e-12, 1.0))
    n, k = log_lik.shape
    post = np.zeros((n, k), dtype=np.float64)
    la = log_start + log_lik[0]
    la -= np.max(la)
    p = np.exp(la)
    post[0] = p / p.sum()
    for t in range(1, n):
        pl = np.log(np.clip(post[t - 1], 1e-12, 1.0))[:, None] + log_trans
        m = np.max(pl, axis=0)
        la = m + np.log(np.sum(np.exp(pl - m), axis=0)) + log_lik[t]
        la -= np.max(la)
        p = np.exp(la)
        post[t] = p / p.sum()

    states = pd.Series([inv[int(s)] for s in np.argmax(post, axis=1)], index=feat.index)
    return states.reindex(df.index)


def main() -> None:
    lines = [
        "# EXP-006: Regime-, Session-, & Shock-Conditioned Market Behavior (H1)",
        "",
        "Split: **IS** `< 2024-07-01` | **OOS** `>= 2024-07-01` | **2025+** `>= 2025-01-01` (semua net setelah spread + slippage).",
        "",
        "| Sym | Hypothesis | Hold | IS expR (t) | OOS expR (t) | 2025+ expR (t) | N OOS |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]

    for sym in SYMS:
        print(f"Running EXP-006 on {sym}...")
        df, cost = load_h1(sym)
        hr = df.index.hour
        states = causal_hmm_states(df)

        # H6a-1: Asian session (00-07 server) fade vs momentum
        asian = (hr >= 0) & (hr <= 7)
        sig_asian_fade = pd.Series(0, index=df.index)
        big_bar = (df["close"] - df["open"]).abs() > 0.8 * df["atr14"]
        sig_asian_fade[asian & big_bar] = -np.sign(df["close"] - df["open"])[asian & big_bar]

        # H6a-2: London/NY active hours (09-18 server) momentum continuation after strong bar
        active = (hr >= 9) & (hr <= 18)
        sig_active_mom = pd.Series(0, index=df.index)
        sig_active_mom[active & big_bar] = np.sign(df["close"] - df["open"])[active & big_bar]

        # H6b-1: LOW_VOL (state 0) momentum continuation
        sig_lowvol_mom = pd.Series(0, index=df.index)
        sig_lowvol_mom[(states == 0) & big_bar] = np.sign(df["close"] - df["open"])[
            (states == 0) & big_bar
        ]

        # H6b-2: HIGH_VOL (state 2) mean-reversion fade
        sig_highvol_fade = pd.Series(0, index=df.index)
        sig_highvol_fade[(states == 2) & big_bar] = -np.sign(df["close"] - df["open"])[
            (states == 2) & big_bar
        ]

        # H6c: Large shock (> 2.5 ATR move) fade vs follow (4h hold)
        shock = (df["close"] - df["open"]).abs() > 2.5 * df["atr14"]
        sig_shock_fade = pd.Series(0, index=df.index)
        sig_shock_fade[shock] = -np.sign(df["close"] - df["open"])[shock]
        sig_shock_follow = -sig_shock_fade

        # H6d: London open (09:00 server) breakout of Asian range (00-08 server)
        df_date = df.index.date
        asian_mask = (hr >= 0) & (hr <= 8)
        asian_hi = df.loc[asian_mask].groupby(df.index[asian_mask].date)["high"].max()
        asian_lo = df.loc[asian_mask].groupby(df.index[asian_mask].date)["low"].min()
        day_hi = pd.Series(df_date, index=df.index).map(asian_hi)
        day_lo = pd.Series(df_date, index=df.index).map(asian_lo)
        lon_win = (hr >= 9) & (hr <= 12)
        sig_lon_brk = pd.Series(0, index=df.index)
        sig_lon_brk[lon_win & (df["close"] > day_hi)] = 1
        sig_lon_brk[lon_win & (df["close"] < day_lo)] = -1
        # Keep only first breakout per day
        first_per_day = sig_lon_brk.ne(0) & ~sig_lon_brk.ne(0).groupby(df_date).cumsum().gt(1)
        sig_lon_brk = sig_lon_brk.where(first_per_day, 0)

        tests = [
            ("H6a AsianFade", sig_asian_fade, 1),
            ("H6a ActiveMom", sig_active_mom, 1),
            ("H6b LowVolMom", sig_lowvol_mom, 2),
            ("H6b HighVolFade", sig_highvol_fade, 2),
            ("H6c ShockFade(>2.5ATR)", sig_shock_fade, 4),
            ("H6c ShockFollow(>2.5ATR)", sig_shock_follow, 4),
            ("H6d LondonBrkFirst", sig_lon_brk, 4),
        ]

        for name, sig, hold in tests:
            res = eval_trade_series(df, sig, cost, hold=hold)
            n_is, r_is, t_is = res["IS"]
            n_oos, r_oos, t_oos = res["OOS"]
            n_rec, r_rec, t_rec = res["2025+"]
            lines.append(
                f"| {sym} | {name} | {hold}h | "
                f"{r_is:+.3f} ({t_is:+.2f}) | {r_oos:+.3f} ({t_oos:+.2f}) | "
                f"{r_rec:+.3f} ({t_rec:+.2f}) | {n_oos} |"
            )

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"Saved {REPORT_PATH}")


if __name__ == "__main__":
    main()
