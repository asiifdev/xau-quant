#!/usr/bin/env python3
"""
OHLC Deep-Dive Experiments (Track 2):
  - EXP-005 Audit: H1 Cross-Asset Lead-Lag (Continuous vs Reopen/Gap Hours)
  - EXP-003: Causal HMM Regime Detection (2-state & 3-state GaussianHMM, H1)
  - EXP-004: Compression -> Expansion (ATR(6)/ATR(48) < IS_q20, H1 & M15)

Strict chronological split (zero lookahead):
  - IS:      < 2024-01-01
  - VALID:   2024-01-01 .. 2025-06-30
  - HOLDOUT: >= 2025-07-01

Outputs:
  - Console summary
  - reports/ohlc_deep_dive.md
"""
from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from hmmlearn.hmm import GaussianHMM
from scipy import stats
from scipy.special import logsumexp
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "ohlc_deep_dive.md"

IS_END = pd.Timestamp("2024-01-01")
VALID_END = pd.Timestamp("2025-07-01")
SLIP_FRAC = 0.15

LEAD_LAG_PAIRS = [
    ("BTCUSD", "USA100"),
    ("BTCUSD", "USA500"),
    ("BTCUSD", "GER40"),
    ("BTCUSD", "GBPJPY"),
    ("ETHUSD", "USA100"),
    ("ETHUSD", "USA500"),
    ("ETHUSD", "GER40"),
    ("ETHUSD", "GBPJPY"),
]

CORE_SYMBOLS = ["XAUUSD", "GER40", "USA100", "BTCUSD", "EURUSD"]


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
    res["atr6"] = tr.rolling(6).mean()
    res["atr14"] = tr.rolling(14).mean()
    res["atr48"] = tr.rolling(48).mean()
    res["rvol20"] = res["ret"].rolling(20).std()
    res["range_atr14"] = (res["high"] - res["low"]) / res["atr14"]

    # Causal spread fallback from IS median positive spread
    is_mask = res.index < IS_END
    is_pos_spr = res.loc[is_mask & (res["spread"] > 0), "spread"]
    is_med_spr = float(is_pos_spr.median()) if len(is_pos_spr) > 0 else 0.0
    res["spread_eff"] = np.where(res["spread"] > 0, res["spread"], is_med_spr)
    res["cost_px"] = res["spread_eff"] * pt * (1.0 + SLIP_FRAC)
    return res, pt


def split_masks(idx: pd.DatetimeIndex) -> dict[str, np.ndarray]:
    """Return boolean masks for IS, VALID, HOLDOUT."""
    return {
        "IS": np.asarray(idx < IS_END),
        "VALID": np.asarray((idx >= IS_END) & (idx < VALID_END)),
        "HOLDOUT": np.asarray(idx >= VALID_END),
    }


def trade_stats(net_r: np.ndarray) -> dict:
    """Compute trade count, win rate, mean net R, t-stat, p-value."""
    arr = net_r[np.isfinite(net_r)]
    n = len(arr)
    if n < 5:
        return {"n": n, "wr": np.nan, "mean_r": np.nan, "t": np.nan, "p": np.nan}
    mean_r = float(np.mean(arr))
    std_r = float(np.std(arr, ddof=1))
    wr = float(np.mean(arr > 0))
    if std_r <= 0:
        return {"n": n, "wr": wr, "mean_r": mean_r, "t": np.nan, "p": np.nan}
    t_stat = mean_r / (std_r / np.sqrt(n))
    p_val = float(2.0 * stats.t.sf(abs(t_stat), df=n - 1))
    return {"n": n, "wr": wr, "mean_r": mean_r, "t": float(t_stat), "p": p_val}


# ---------------------------------------------------------------------------
# EXP-005 Audit: Cross-Asset Lead-Lag (Continuous vs Reopen/Gap Hours)
# ---------------------------------------------------------------------------
def run_exp005_audit(h1_data: dict[str, pd.DataFrame]) -> list[dict]:
    """Audit the 8 Bonferroni-passing crypto -> TradFi H1 lead-lag pairs."""
    rows = []
    for src, tgt in LEAD_LAG_PAIRS:
        src_df = h1_data[src].copy()
        tgt_df = h1_data[tgt].copy()

        # Check whether each bar is a true 1-hour consecutive bar (no >1h gap)
        src_is_1h = src_df.index.to_series().diff() == pd.Timedelta(hours=1)
        tgt_is_1h = tgt_df.index.to_series().diff() == pd.Timedelta(hours=1)

        # Shift leader bar at (t - 1h) forward to timestamp t
        src_shifted = pd.DataFrame(
            {
                "src_ret_lag1": src_df["ret"].to_numpy(),
                "src_is_1h": src_is_1h.to_numpy(),
            },
            index=src_df.index + pd.Timedelta(hours=1),
        )

        merged = tgt_df[
            ["open", "close", "ret", "atr14", "cost_px"]
        ].join(src_shifted, how="inner")
        merged["tgt_is_1h"] = tgt_is_1h.reindex(merged.index).fillna(False)
        merged["atr_prev"] = merged["atr14"].shift(1)
        merged["close_prev"] = merged["close"].shift(1)
        merged["cost_r"] = merged["cost_px"] / merged["atr_prev"]

        # Executable at bar t open: dir = sign(src_ret[t-1h]), exit at bar t close
        direction = np.sign(merged["src_ret_lag1"])
        merged["net_r_oc"] = (
            direction * (merged["close"] - merged["open"]) / merged["atr_prev"]
            - merged["cost_r"]
        )
        # Theoretical close-to-close (includes overnight/weekend gap on reopen bars)
        merged["net_r_c2c"] = (
            direction * (merged["close"] - merged["close_prev"]) / merged["atr_prev"]
            - merged["cost_r"]
        )

        merged = merged.dropna(
            subset=["ret", "src_ret_lag1", "atr_prev", "net_r_oc", "net_r_c2c"]
        )
        merged = merged[merged["src_ret_lag1"] != 0]

        cont_mask = (merged["tgt_is_1h"]) & (merged["src_is_1h"])
        gap_mask = ~merged["tgt_is_1h"]

        masks = split_masks(merged.index)
        regimes = [
            ("Continuous", cont_mask.to_numpy()),
            ("Reopen/Gap", gap_mask.to_numpy()),
        ]
        for regime_name, rmask in regimes:
            for split_name, smask in masks.items():
                sub = merged[rmask & smask]
                if len(sub) < 10:
                    rows.append(
                        {
                            "pair": f"{src}->{tgt}",
                            "regime": regime_name,
                            "split": split_name,
                            "n": len(sub),
                            "corr": np.nan,
                            "corr_p": np.nan,
                            "net_r_oc": np.nan,
                            "t_oc": np.nan,
                            "p_oc": np.nan,
                            "net_r_c2c": np.nan,
                        }
                    )
                    continue
                r_val, p_val = stats.pearsonr(sub["src_ret_lag1"], sub["ret"])
                st_oc = trade_stats(sub["net_r_oc"].to_numpy())
                st_c2c = trade_stats(sub["net_r_c2c"].to_numpy())
                rows.append(
                    {
                        "pair": f"{src}->{tgt}",
                        "regime": regime_name,
                        "split": split_name,
                        "n": len(sub),
                        "corr": float(r_val),
                        "corr_p": float(p_val),
                        "net_r_oc": st_oc["mean_r"],
                        "t_oc": st_oc["t"],
                        "p_oc": st_oc["p"],
                        "net_r_c2c": st_c2c["mean_r"],
                    }
                )
    return rows


# ---------------------------------------------------------------------------
# EXP-003: Causal HMM Regime Detection (H1)
# ---------------------------------------------------------------------------
def causal_forward_filter(model: GaussianHMM, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """
    Strictly causal forward-only HMM filtering: P(S_t | X_{1:t}).
    Never uses future observations X_{t+1:T}.
    """
    log_emiss = model._compute_log_likelihood(x)
    t_len, k = log_emiss.shape
    log_start = np.log(np.clip(model.startprob_, 1e-12, 1.0))
    log_trans = np.log(np.clip(model.transmat_, 1e-12, 1.0))

    log_alpha = np.empty((t_len, k), dtype=np.float64)
    log_alpha[0] = log_start + log_emiss[0]
    log_alpha[0] -= logsumexp(log_alpha[0])

    for t in range(1, t_len):
        # log sum_i alpha_{t-1}(i) * A_{ij}
        pred = logsumexp(log_alpha[t - 1][:, None] + log_trans, axis=0)
        log_alpha[t] = pred + log_emiss[t]
        log_alpha[t] -= logsumexp(log_alpha[t])

    probs = np.exp(log_alpha)
    states = np.argmax(probs, axis=1)
    return states, probs


def run_exp003_hmm(h1_data: dict[str, pd.DataFrame]) -> tuple[list[dict], list[dict]]:
    """Fit 2-state and 3-state GaussianHMM on IS, decode causally across all splits."""
    state_rows = []
    strat_rows = []

    for sym in CORE_SYMBOLS:
        df = h1_data[sym].copy()
        df["next_open"] = df["open"].shift(-1)
        df["next_close"] = df["close"].shift(-1)
        df["next_cost_px"] = df["cost_px"].shift(-1)
        df = df.dropna(
            subset=[
                "ret", "rvol20", "range_atr14", "atr14",
                "next_open", "next_close", "next_cost_px",
            ]
        )

        feats = df[["ret", "rvol20", "range_atr14"]].to_numpy()
        masks = split_masks(df.index)
        x_is_raw = feats[masks["IS"]]

        scaler = StandardScaler()
        scaler.fit(x_is_raw)
        x_all = scaler.transform(feats)
        x_is = x_all[masks["IS"]]

        # Next-bar 1h open-to-close return in R (entry at t+1 open, exit at t+1 close)
        ret_sign = np.sign(df["ret"].to_numpy())
        next_oc_r = ((df["next_close"] - df["next_open"]) / df["atr14"]).to_numpy()
        next_cost_r = (df["next_cost_px"] / df["atr14"]).to_numpy()

        for n_states in [2, 3]:
            hmm = GaussianHMM(
                n_components=n_states,
                covariance_type="full",
                n_iter=200,
                random_state=42,
            )
            hmm.fit(x_is)

            # Causal forward pass on entire timeline (each t uses only <= t)
            raw_states, _ = causal_forward_filter(hmm, x_all)

            # Relabel states by IS mean realized_vol_20 ascending (0=LowVol .. K-1=HighVol)
            is_rvol = df["rvol20"].to_numpy()[masks["IS"]]
            is_raw_st = raw_states[masks["IS"]]
            state_vols = [
                (s, float(np.mean(is_rvol[is_raw_st == s])) if np.any(is_raw_st == s) else 0.0)
                for s in range(n_states)
            ]
            order = [s for s, _ in sorted(state_vols, key=lambda z: z[1])]
            remap = {old: new for new, old in enumerate(order)}
            states = np.array([remap[s] for s in raw_states], dtype=int)

            # Collect state statistics per split
            for split_name, smask in masks.items():
                st_sp = states[smask]
                ret_sp = df["ret"].to_numpy()[smask]
                rvol_sp = df["rvol20"].to_numpy()[smask]
                n_sp = len(st_sp)
                for s in range(n_states):
                    m = st_sp == s
                    occ = float(np.mean(m) * 100.0) if n_sp > 0 else np.nan
                    mean_bps = float(np.mean(ret_sp[m]) * 1e4) if np.any(m) else np.nan
                    vol_pct = float(np.mean(rvol_sp[m]) * 100.0) if np.any(m) else np.nan
                    state_rows.append(
                        {
                            "sym": sym,
                            "k": n_states,
                            "split": split_name,
                            "state": s,
                            "occ_pct": occ,
                            "mean_bps": mean_bps,
                            "rvol20_pct": vol_pct,
                        }
                    )

            # Regime-conditioned strategies (signal at t, execute at t+1 open -> t+1 close)
            rules = [
                ("LowVol_MR", (states == 0), -ret_sign),
                ("LowVol_MOM", (states == 0), ret_sign),
                ("HighVol_MR", (states == n_states - 1), -ret_sign),
                ("HighVol_MOM", (states == n_states - 1), ret_sign),
            ]
            for rule_name, cond_mask, sig_dir in rules:
                for split_name, smask in masks.items():
                    active = cond_mask & smask & (sig_dir != 0)
                    net_r = sig_dir[active] * next_oc_r[active] - next_cost_r[active]
                    st = trade_stats(net_r)
                    strat_rows.append(
                        {
                            "sym": sym,
                            "k": n_states,
                            "rule": rule_name,
                            "split": split_name,
                            **st,
                        }
                    )

    return state_rows, strat_rows


# ---------------------------------------------------------------------------
# EXP-004: Compression -> Expansion (H1 & M15)
# ---------------------------------------------------------------------------
def run_exp004_compression(
    data_by_tf: dict[str, dict[str, pd.DataFrame]],
) -> tuple[list[dict], list[dict]]:
    """Test ATR(6)/ATR(48) < IS_q20 volatility expansion and 4-bar breakout expectancy."""
    vol_rows = []
    brk_rows = []

    for tf in ["H1", "M15"]:
        for sym in CORE_SYMBOLS:
            df = data_by_tf[tf][sym].copy()
            df["comp_ratio"] = df["atr6"] / df["atr48"]
            # Forward 4-bar absolute move in ATR14 units: |close[t+4] - close[t]| / atr14[t]
            df["fwd_exp4"] = (df["close"].shift(-4) - df["close"]).abs() / df["atr14"]

            # Causal breakout signals
            # Rule A (Trend Cont): compressed at t, dir = sign(close[t] - close[t-6]),
            # enter at t+1 open, exit at t+4 close
            df["dir_trend6"] = np.sign(df["close"] - df["close"].shift(6))
            df["fwd_4_oc_r"] = (df["close"].shift(-4) - df["open"].shift(-1)) / df["atr14"]
            df["cost_r_next"] = df["cost_px"].shift(-1) / df["atr14"]

            # Rule B (Next-Bar Donchian-6 Breakout): compressed at t,
            # bar t+1 closes outside [t-5..t] high/low, enter at t+2 open, exit at t+5 close
            hi6 = df["high"].rolling(6).max()
            lo6 = df["low"].rolling(6).min()
            next_close = df["close"].shift(-1)
            df["donch_dir_t1"] = np.where(
                next_close > hi6, 1.0, np.where(next_close < lo6, -1.0, 0.0)
            )
            df["fwd_4_donch_r"] = (df["close"].shift(-5) - df["open"].shift(-2)) / df["atr14"]
            df["cost_r_t2"] = df["cost_px"].shift(-2) / df["atr14"]

            df = df.dropna(
                subset=[
                    "comp_ratio", "fwd_exp4", "fwd_4_oc_r",
                    "cost_r_next", "fwd_4_donch_r", "cost_r_t2",
                ]
            )
            masks = split_masks(df.index)

            # Strictly IS 20th percentile threshold
            is_q20 = float(df.loc[masks["IS"], "comp_ratio"].quantile(0.20))
            is_comp = (df["comp_ratio"] < is_q20).to_numpy()

            for split_name, smask in masks.items():
                exp_comp = df.loc[smask & is_comp, "fwd_exp4"].to_numpy()
                exp_non = df.loc[smask & (~is_comp), "fwd_exp4"].to_numpy()
                if len(exp_comp) >= 10 and len(exp_non) >= 10:
                    m_comp = float(np.mean(exp_comp))
                    m_non = float(np.mean(exp_non))
                    ratio = m_comp / m_non if m_non > 0 else np.nan
                    _, mw_p = stats.mannwhitneyu(exp_comp, exp_non, alternative="two-sided")
                    vol_rows.append(
                        {
                            "tf": tf,
                            "sym": sym,
                            "split": split_name,
                            "is_q20": is_q20,
                            "n_comp": len(exp_comp),
                            "exp4_comp": m_comp,
                            "exp4_non": m_non,
                            "ratio": ratio,
                            "mw_p": float(mw_p),
                        }
                    )

                # Breakout Rule A: Trend6
                m_a = smask & is_comp & (df["dir_trend6"].to_numpy() != 0)
                net_a = (
                    df["dir_trend6"].to_numpy()[m_a] * df["fwd_4_oc_r"].to_numpy()[m_a]
                    - df["cost_r_next"].to_numpy()[m_a]
                )
                st_a = trade_stats(net_a)
                brk_rows.append(
                    {"tf": tf, "sym": sym, "rule": "Comp_Trend6", "split": split_name, **st_a}
                )

                # Breakout Rule B: Next-Bar Donchian6
                m_b = smask & is_comp & (df["donch_dir_t1"].to_numpy() != 0)
                net_b = (
                    df["donch_dir_t1"].to_numpy()[m_b] * df["fwd_4_donch_r"].to_numpy()[m_b]
                    - df["cost_r_t2"].to_numpy()[m_b]
                )
                st_b = trade_stats(net_b)
                brk_rows.append(
                    {"tf": tf, "sym": sym, "rule": "Comp_Donch6", "split": split_name, **st_b}
                )

    return vol_rows, brk_rows


def format_report(
    exp005_rows: list[dict],
    hmm_state_rows: list[dict],
    hmm_strat_rows: list[dict],
    comp_vol_rows: list[dict],
    comp_brk_rows: list[dict],
) -> str:
    """Build markdown report for reports/ohlc_deep_dive.md."""
    lines = [
        "# OHLC Deep-Dive Report (EXP-005 Audit, EXP-003 Causal HMM, EXP-004 Compression)",
        "",
        "Chronological splits (zero lookahead): `IS < 2024-01-01` | "
        "`VALID 2024-01-01..2025-06-30` | `HOLDOUT >= 2025-07-01`.",
        "Cost model: `spread_eff * point * 1.15 / ATR14` (15% slippage).",
        "",
        "---",
        "## 1. EXP-005 Audit: H1 Cross-Asset Lead-Lag (Continuous vs Reopen/Gap Hours)",
        "",
        "Bonferroni threshold for 8 pairs x 2 regimes = 16 tests: "
        "`alpha = 0.05 / 16 = 0.003125` (per-regime 8 tests: `0.00625`).",
        "`Net R (O->C)` is executable at target bar `t` open; "
        "`Net R (C->C)` includes overnight/weekend gap on reopen bars.",
        "",
        "| Pair | Regime | Split | N | Lag-1 Corr | Corr p-val "
        "| Net R (O->C) | t (O->C) | p (O->C) | Net R (C->C) |",
        "|------|--------|-------|---|------------|------------"
        "|--------------|----------|----------|--------------|",
    ]
    for r in exp005_rows:
        lines.append(
            f"| {r['pair']} | {r['regime']} | {r['split']} | {r['n']} | "
            f"{r['corr']:+.4f} | {r['corr_p']:.2e} | {r['net_r_oc']:+.4f} | "
            f"{r['t_oc']:+.2f} | {r['p_oc']:.2e} | {r['net_r_c2c']:+.4f} |"
        )

    lines.extend(
        [
            "",
            "---",
            "## 2. EXP-003: Causal HMM Regime Detection (H1)",
            "",
            "Features: `log_ret`, `realized_vol_20`, `range/ATR14` (standardized on IS only). "
            "Models fit on IS only; decoded strictly causally via "
            "forward-only filtering `P(S_t | X_{1:t})`.",
            "",
            "### 2.1 State Occupancy, Return & Volatility Separation",
            "",
            "| Sym | K | State | Split | Occ % | Mean Ret (bps) | RVol20 (%) |",
            "|-----|---|-------|-------|-------|----------------|------------|",
        ]
    )
    for r in hmm_state_rows:
        lines.append(
            f"| {r['sym']} | {r['k']} | {r['state']} | {r['split']} | "
            f"{r['occ_pct']:.1f}% | {r['mean_bps']:+.2f} | {r['rvol20_pct']:.3f}% |"
        )

    lines.extend(
        [
            "",
            "### 2.2 Regime-Conditioned 1-Bar Strategies (VALID & HOLDOUT)",
            "",
            "Bonferroni threshold for 5 symbols x 2 K x 4 rules = 40 tests: "
            "`alpha = 0.05 / 40 = 0.00125`.",
            "",
            "| Sym | K | Rule | Split | N | Win Rate | Net R | t-stat | p-val |",
            "|-----|---|------|-------|---|----------|-------|--------|-------|",
        ]
    )
    for r in hmm_strat_rows:
        if r["split"] in ("VALID", "HOLDOUT"):
            lines.append(
                f"| {r['sym']} | {r['k']} | {r['rule']} | {r['split']} | "
                f"{r['n']} | {r['wr']*100:.1f}% | {r['mean_r']:+.4f} "
                f"| {r['t']:+.2f} | {r['p']:.2e} |"
            )

    lines.extend(
        [
            "",
            "---",
            "## 3. EXP-004: Price Structure Compression -> Expansion (H1 & M15)",
            "",
            "Compression: `ATR(6)/ATR(48) < IS_q20` (strictly IS 20th percentile). "
            "Expansion target: 4-bar `|close[t+4] - close[t]| / ATR14`.",
            "",
            "### 3.1 Volatility Expansion Test",
            "",
            "| TF | Sym | Split | IS_q20 | N_comp | Exp4 (Comp) | Exp4 (Non) | Ratio | MW p-val |",
            "|----|-----|-------|--------|--------|-------------|------------|-------|----------|",
        ]
    )
    for r in comp_vol_rows:
        lines.append(
            f"| {r['tf']} | {r['sym']} | {r['split']} | {r['is_q20']:.3f} | {r['n_comp']} | "
            f"{r['exp4_comp']:.3f} | {r['exp4_non']:.3f} | {r['ratio']:.3f} | {r['mw_p']:.2e} |"
        )

    lines.extend(
        [
            "",
            "### 3.2 Compressed 4-Bar Breakout Net Expectancy",
            "",
            "Bonferroni threshold for 5 symbols x 2 TFs x 2 rules = 20 tests: "
            "`alpha = 0.05 / 20 = 0.0025`.",
            "",
            "| TF | Sym | Rule | Split | N | Win Rate | Net R | t-stat | p-val |",
            "|----|-----|------|-------|---|----------|-------|--------|-------|",
        ]
    )
    for r in comp_brk_rows:
        lines.append(
            f"| {r['tf']} | {r['sym']} | {r['rule']} | {r['split']} | "
            f"{r['n']} | {r['wr']*100:.1f}% | {r['mean_r']:+.4f} | {r['t']:+.2f} | {r['p']:.2e} |"
        )

    return "\n".join(lines) + "\n"


def main() -> None:
    print("Loading H1 datasets...")
    h1_syms = sorted(
        set(CORE_SYMBOLS + [p[0] for p in LEAD_LAG_PAIRS] + [p[1] for p in LEAD_LAG_PAIRS])
    )
    h1_data: dict[str, pd.DataFrame] = {}
    for sym in h1_syms:
        df, _ = load_resampled(sym, "1h")
        h1_data[sym] = df
        print(f"  H1 {sym:8s}: {len(df)} bars")

    print("Loading M15 datasets...")
    m15_data: dict[str, pd.DataFrame] = {}
    for sym in CORE_SYMBOLS:
        df, _ = load_resampled(sym, "15min")
        m15_data[sym] = df
        print(f"  M15 {sym:7s}: {len(df)} bars")

    print("Running EXP-005 Audit...")
    exp005_rows = run_exp005_audit(h1_data)

    print("Running EXP-003 Causal HMM...")
    hmm_state_rows, hmm_strat_rows = run_exp003_hmm(h1_data)

    print("Running EXP-004 Compression -> Expansion...")
    comp_vol_rows, comp_brk_rows = run_exp004_compression({"H1": h1_data, "M15": m15_data})

    report_md = format_report(
        exp005_rows, hmm_state_rows, hmm_strat_rows, comp_vol_rows, comp_brk_rows
    )
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report_md)
    print(f"Saved report -> {REPORT_PATH}")

    # Console highlights
    print("\n=== EXP-005 HOLDOUT Highlights ===")
    for r in exp005_rows:
        if r["split"] == "HOLDOUT":
            print(
                f"  {r['pair']:16s} {r['regime']:10s} n={r['n']:4d} "
                f"corr={r['corr']:+.4f} (p={r['corr_p']:.1e}) "
                f"NetR_OC={r['net_r_oc']:+.4f} NetR_C2C={r['net_r_c2c']:+.4f}"
            )

    print("\n=== EXP-003 Positive VALID & HOLDOUT HMM Rules ===")
    df_hmm = pd.DataFrame(hmm_strat_rows)
    piv = df_hmm.pivot_table(index=["sym", "k", "rule"], columns="split", values="mean_r")
    pos_hmm = piv[(piv["VALID"] > 0) & (piv["HOLDOUT"] > 0)]
    print(pos_hmm if len(pos_hmm) > 0 else "  None with positive Net R in both VALID and HOLDOUT.")

    print("\n=== EXP-004 Positive VALID & HOLDOUT Breakout Rules ===")
    df_brk = pd.DataFrame(comp_brk_rows)
    piv_b = df_brk.pivot_table(index=["tf", "sym", "rule"], columns="split", values="mean_r")
    pos_brk = piv_b[(piv_b["VALID"] > 0) & (piv_b["HOLDOUT"] > 0)]
    print(pos_brk if len(pos_brk) > 0 else "  None with positive Net R in both VALID and HOLDOUT.")


if __name__ == "__main__":
    main()
