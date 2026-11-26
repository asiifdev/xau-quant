#!/usr/bin/env python3
"""
Manifold & Information-Theoretic Discovery Lab:
  - Test 1A: Multi-Asset Eigenmode Residuals (Causal PCA, 11 assets)
  - Test 1B: Non-Linear Symbolic Transfer Entropy (T_{X->Y}, lag=1h, 3-state terciles)

Strict chronological split (zero lookahead):
  - IS:      < 2024-01-01
  - VALID:   2024-01-01 .. 2025-06-30
  - HOLDOUT: >= 2025-07-01

Outputs:
  - Console summary
  - reports/lab_manifold.md
"""
from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "lab_manifold.md"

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

TEST_1A_TARGETS = ["XAUUSD", "XAGUSD", "EURUSD", "USDJPY", "GER40", "USA100"]

N_PCA_COMPONENTS = 3
ROLL_RESID_SUM_WINDOW = 24
ROLL_Z_WINDOW = 240
ROLL_Z_MIN_PERIODS = 72
Z_THRESH = 2.0

N_TE_PERMS = 3000
RNG_SEED = 42


def load_h1_symbol(sym: str) -> pd.DataFrame:
    """Load M1 CSV + spec, deduplicate timestamps, resample to H1, compute causal cost."""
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
    res = df.resample("1h").agg(agg).dropna(subset=["open", "close"])
    res["is_1h"] = res.index.to_series().diff() == pd.Timedelta(hours=1)
    res["ret"] = np.log(res["close"] / res["close"].shift(1))

    pc = res["close"].shift(1)
    tr = pd.concat(
        [res["high"] - res["low"], (res["high"] - pc).abs(), (res["low"] - pc).abs()],
        axis=1,
    ).max(axis=1)
    res["atr14"] = tr.rolling(14).mean()

    # Causal spread fallback from IS median positive spread
    is_mask = res.index < IS_END
    is_pos_spr = res.loc[is_mask & (res["spread"] > 0), "spread"]
    is_med_spr = float(is_pos_spr.median()) if len(is_pos_spr) > 0 else 0.0
    res["spread_eff"] = np.where(res["spread"] > 0, res["spread"], is_med_spr)
    res["cost_px"] = res["spread_eff"] * pt * (1.0 + SLIP_FRAC)

    # Precompute forward 1h and 4h executable returns in R (entry t+1 open, exit t+h close)
    # Require consecutive 1h bar at t+1 for clean execution without gap distortion
    next_is_1h = res["is_1h"].shift(-1).fillna(False)
    res["next_is_1h"] = next_is_1h
    res["fwd_1h_oc_r"] = (res["close"].shift(-1) - res["open"].shift(-1)) / res["atr14"]
    res["fwd_4h_oc_r"] = (res["close"].shift(-4) - res["open"].shift(-1)) / res["atr14"]
    res["cost_r_next"] = res["cost_px"].shift(-1) / res["atr14"]
    return res


def split_masks(idx: pd.DatetimeIndex) -> dict[str, np.ndarray]:
    """Return boolean masks for IS, VALID, HOLDOUT."""
    return {
        "IS": np.asarray(idx < IS_END),
        "VALID": np.asarray((idx >= IS_END) & (idx < VALID_END)),
        "HOLDOUT": np.asarray(idx >= VALID_END),
    }


def trade_stats(net_r: np.ndarray) -> dict[str, float | int]:
    """Compute trade count, win rate, mean net R, t-stat, p-value."""
    arr = net_r[np.isfinite(net_r)]
    n = int(len(arr))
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
# Test 1A: Multi-Asset Eigenmode Residuals (Causal PCA)
# ---------------------------------------------------------------------------
def run_test_1a(h1_data: dict[str, pd.DataFrame]) -> tuple[dict, list[dict]]:
    """Fit causal 3-factor PCA on IS continuous returns, test MR & Mom on residuals."""
    cont_rets = {}
    for sym in SYMBOLS:
        df = h1_data[sym]
        s = df.loc[df["is_1h"] & df["ret"].notna(), "ret"]
        cont_rets[sym] = s

    # Inner-join synchronous continuous active hours across all 11 assets
    ret_mat = pd.DataFrame(cont_rets).dropna().sort_index()
    masks = split_masks(ret_mat.index)

    scaler = StandardScaler()
    x_is = scaler.fit_transform(ret_mat.loc[masks["IS"]].to_numpy())
    pca = PCA(n_components=N_PCA_COMPONENTS, random_state=RNG_SEED)
    pca.fit(x_is)

    # Project all splits strictly using IS-fitted scaler & PCA
    x_all = scaler.transform(ret_mat.to_numpy())
    scores_all = pca.transform(x_all)
    x_hat_all = pca.inverse_transform(scores_all)
    r_hat_all = scaler.inverse_transform(x_hat_all)
    resid_all = ret_mat.to_numpy() - r_hat_all

    resid_df = pd.DataFrame(resid_all, index=ret_mat.index, columns=SYMBOLS)

    # Causal rolling 24h cumulative residual and causal rolling z-score
    cum_resid = resid_df.rolling(ROLL_RESID_SUM_WINDOW, min_periods=ROLL_RESID_SUM_WINDOW).sum()
    roll_mean = cum_resid.rolling(ROLL_Z_WINDOW, min_periods=ROLL_Z_MIN_PERIODS).mean()
    roll_std = cum_resid.rolling(ROLL_Z_WINDOW, min_periods=ROLL_Z_MIN_PERIODS).std()
    z_df = (cum_resid - roll_mean) / roll_std.replace(0.0, np.nan)

    pca_meta = {
        "n_aligned_is": int(masks["IS"].sum()),
        "n_aligned_valid": int(masks["VALID"].sum()),
        "n_aligned_holdout": int(masks["HOLDOUT"].sum()),
        "explained_variance_ratio": [float(v) for v in pca.explained_variance_ratio_],
        "total_explained_var": float(np.sum(pca.explained_variance_ratio_)),
        "components": pca.components_,
    }

    rows: list[dict] = []
    # Bonferroni across 6 targets * 2 styles * 2 holds = 24 tests
    n_tests_1a = len(TEST_1A_TARGETS) * 2 * 2
    bonf_alpha_1a = 0.05 / n_tests_1a

    for sym in TEST_1A_TARGETS:
        sym_df = h1_data[sym]
        z_series = z_df[sym].dropna()
        joined = sym_df.loc[
            z_series.index,
            ["fwd_1h_oc_r", "fwd_4h_oc_r", "cost_r_next", "next_is_1h"],
        ].copy()
        joined["z"] = z_series
        joined = joined[joined["next_is_1h"]].dropna()

        j_masks = split_masks(joined.index)
        z_vals = joined["z"].to_numpy()

        for style in ["MeanReversion", "Momentum"]:
            if style == "MeanReversion":
                sig_dir = np.where(z_vals < -Z_THRESH, 1.0, np.where(z_vals > Z_THRESH, -1.0, 0.0))
            else:
                sig_dir = np.where(z_vals > Z_THRESH, 1.0, np.where(z_vals < -Z_THRESH, -1.0, 0.0))

            active = sig_dir != 0.0
            for hold in ["1h", "4h"]:
                fwd_col = "fwd_1h_oc_r" if hold == "1h" else "fwd_4h_oc_r"
                net_r_all = sig_dir * joined[fwd_col].to_numpy() - joined["cost_r_next"].to_numpy()

                for split_name, smask in j_masks.items():
                    m = smask & active
                    st = trade_stats(net_r_all[m])
                    p_val = st["p"]
                    bonf_pass = bool(np.isfinite(p_val) and p_val < bonf_alpha_1a)
                    rows.append(
                        {
                            "sym": sym,
                            "style": style,
                            "hold": hold,
                            "split": split_name,
                            "n": st["n"],
                            "wr": st["wr"],
                            "mean_r": st["mean_r"],
                            "t": st["t"],
                            "p": p_val,
                            "bonf_pass": bonf_pass,
                        }
                    )

    pca_meta["bonf_alpha"] = bonf_alpha_1a
    pca_meta["n_tests"] = n_tests_1a
    return pca_meta, rows


# ---------------------------------------------------------------------------
# Test 1B: Non-Linear Symbolic Transfer Entropy (lag=1h, 3 states)
# ---------------------------------------------------------------------------
def discretize_terciles_is(
    h1_data: dict[str, pd.DataFrame],
) -> tuple[dict[str, pd.Series], dict[str, tuple[float, float]]]:
    """Discretize continuous H1 returns into 3 states (0=Down, 1=Flat, 2=Up) using IS terciles."""
    states: dict[str, pd.Series] = {}
    thresholds: dict[str, tuple[float, float]] = {}

    for sym in SYMBOLS:
        df = h1_data[sym]
        cont = df["is_1h"] & df["ret"].notna()
        is_rets = df.loc[cont & (df.index < IS_END), "ret"].to_numpy()
        q33, q67 = np.quantile(is_rets, [1.0 / 3.0, 2.0 / 3.0])
        thresholds[sym] = (float(q33), float(q67))

        r = df.loc[cont, "ret"]
        st = pd.Series(
            np.where(r <= q33, 0, np.where(r <= q67, 1, 2)),
            index=r.index,
            dtype=np.int64,
        )
        states[sym] = st

    return states, thresholds


def compute_te_3state(y_t: np.ndarray, y_prev: np.ndarray, x_prev: np.ndarray) -> float:
    """
    Compute symbolic Transfer Entropy I(Y_t ; X_{t-1} | Y_{t-1}) in bits.
    Inputs are integer arrays in {0, 1, 2}.
    """
    n = len(y_t)
    if n == 0:
        return 0.0

    # Joint (y_t, y_prev, x_prev) -> 27 bins
    idx_3 = (y_t * 9) + (y_prev * 3) + x_prev
    c_3 = np.bincount(idx_3, minlength=27).astype(np.float64)

    # Marginals from 3D counts
    c_3_mat = c_3.reshape(3, 3, 3)  # [y_t, y_prev, x_prev]
    c_yx = c_3_mat.sum(axis=0)  # [y_prev, x_prev]
    c_yy = c_3_mat.sum(axis=2)  # [y_t, y_prev]
    c_y = c_yy.sum(axis=0)  # [y_prev]

    # TE = sum P(yt, yp, xp) * log2( (c(yt, yp, xp) * c(yp)) / (c(yp, xp) * c(yt, yp)) )
    nz = c_3_mat > 0
    num = c_3_mat * c_y[None, :, None]
    den = c_yx[None, :, :] * c_yy[:, :, None]
    ratio = np.ones_like(c_3_mat)
    ratio[nz] = num[nz] / den[nz]
    te = float(np.sum((c_3_mat[nz] / n) * np.log2(ratio[nz])))
    return max(0.0, te)


def run_test_1b(
    h1_data: dict[str, pd.DataFrame],
) -> tuple[dict, list[dict], list[dict]]:
    """Compute symbolic TE on IS with permutation test, then test top Bonferroni rules OOS."""
    states, thresholds = discretize_terciles_is(h1_data)
    rng = np.random.default_rng(RNG_SEED)

    n_pairs = len(SYMBOLS) * (len(SYMBOLS) - 1)
    bonf_alpha_te = 0.05 / n_pairs

    te_rows: list[dict] = []
    pair_cache: dict[tuple[str, str], pd.DataFrame] = {}

    for src in SYMBOLS:
        x_s = states[src]
        # Shift X_{t-1} forward to timestamp t
        x_shifted = pd.Series(
            x_s.to_numpy(), index=x_s.index + pd.Timedelta(hours=1), name="x_prev"
        )

        for tgt in SYMBOLS:
            if src == tgt:
                continue
            y_s = states[tgt]
            y_prev_s = pd.Series(
                y_s.to_numpy(), index=y_s.index + pd.Timedelta(hours=1), name="y_prev"
            )

            # Inner join ensures Y_t, Y_{t-1}, X_{t-1} are all continuous 1h bars with no gaps
            df_pair = pd.concat([y_s.rename("y_t"), y_prev_s, x_shifted], axis=1).dropna()
            df_pair = df_pair.astype(np.int64)
            pair_cache[(src, tgt)] = df_pair

            is_df = df_pair.loc[df_pair.index < IS_END]
            y_t = is_df["y_t"].to_numpy()
            y_prev = is_df["y_prev"].to_numpy()
            x_prev = is_df["x_prev"].to_numpy()

            te_obs = compute_te_3state(y_t, y_prev, x_prev)

            # Shuffled-source permutation test on IS
            perm_ge = 0
            perm_vals = np.empty(N_TE_PERMS, dtype=np.float64)
            x_perm = x_prev.copy()
            for k in range(N_TE_PERMS):
                rng.shuffle(x_perm)
                te_p = compute_te_3state(y_t, y_prev, x_perm)
                perm_vals[k] = te_p
                if te_p >= te_obs:
                    perm_ge += 1

            p_perm = float((perm_ge + 1) / (N_TE_PERMS + 1))
            perm_mean = float(np.mean(perm_vals))
            perm_std = float(np.std(perm_vals, ddof=1))
            z_te = (te_obs - perm_mean) / perm_std if perm_std > 0 else np.nan

            te_rows.append(
                {
                    "src": src,
                    "tgt": tgt,
                    "n_is": int(len(is_df)),
                    "te_bits": te_obs,
                    "perm_mean": perm_mean,
                    "z_te": float(z_te),
                    "p_perm": p_perm,
                    "bonf_pass": bool(p_perm < bonf_alpha_te),
                }
            )

    te_rows.sort(key=lambda r: r["te_bits"], reverse=True)
    bonf_pairs = [r for r in te_rows if r["bonf_pass"]]
    top_pairs = bonf_pairs[:15]  # Evaluate up to top 15 Bonferroni-passing pairs

    rule_rows: list[dict] = []
    for pr in top_pairs:
        src = pr["src"]
        tgt = pr["tgt"]
        df_pair = pair_cache[(src, tgt)]
        tgt_h1 = h1_data[tgt]

        # Align with target bar t execution: enter at bar t open, exit at bar t close
        # ATR normalization uses atr14 at t-1 (strictly causal prior to bar t open)
        exec_df = df_pair.join(
            tgt_h1[["open", "close", "cost_px", "atr14"]],
            how="inner",
        )
        exec_df["atr_prev"] = tgt_h1["atr14"].shift(1).reindex(exec_df.index)
        exec_df["bar_1h_oc_r"] = (exec_df["close"] - exec_df["open"]) / exec_df["atr_prev"]
        exec_df["cost_r"] = exec_df["cost_px"] / exec_df["atr_prev"]
        exec_df = exec_df.dropna(subset=["bar_1h_oc_r", "cost_r", "atr_prev"])

        masks = split_masks(exec_df.index)
        is_exec = exec_df.loc[masks["IS"]]

        # Find best directional conditional state (x_prev, y_prev) -> Up(2) or Down(0) on IS
        base_up_is = float((is_exec["y_t"] == 2).mean())
        base_dn_is = float((is_exec["y_t"] == 0).mean())

        best_rule = None
        best_z_lift = -1.0
        for x_st in [0, 1, 2]:
            for y_st in [0, 1, 2]:
                sub = is_exec[(is_exec["x_prev"] == x_st) & (is_exec["y_prev"] == y_st)]
                n_sub = len(sub)
                if n_sub < 50:
                    continue
                p_up = float((sub["y_t"] == 2).mean())
                p_dn = float((sub["y_t"] == 0).mean())

                se_up = np.sqrt(base_up_is * (1.0 - base_up_is) / n_sub)
                se_dn = np.sqrt(base_dn_is * (1.0 - base_dn_is) / n_sub)
                z_up = (p_up - base_up_is) / se_up if se_up > 0 else 0.0
                z_dn = (p_dn - base_dn_is) / se_dn if se_dn > 0 else 0.0

                if z_up >= z_dn and z_up > best_z_lift:
                    best_z_lift = z_up
                    best_rule = (x_st, y_st, 1.0, 2, base_up_is)
                elif z_dn > z_up and z_dn > best_z_lift:
                    best_z_lift = z_dn
                    best_rule = (x_st, y_st, -1.0, 0, base_dn_is)

        if best_rule is None:
            continue

        x_st, y_st, direction, target_sym_state, _ = best_rule
        state_names = {0: "Dn", 1: "Fl", 2: "Up"}
        rule_label = (
            f"X={state_names[x_st]},Y_prev={state_names[y_st]}->"
            f"{'Long' if direction > 0 else 'Short'}"
        )

        cond_mask = (
            (exec_df["x_prev"].to_numpy() == x_st) & (exec_df["y_prev"].to_numpy() == y_st)
        )
        net_r_all = (
            direction * exec_df["bar_1h_oc_r"].to_numpy() - exec_df["cost_r"].to_numpy()
        )
        is_target_dir = (exec_df["y_t"].to_numpy() == target_sym_state)

        for split_name, smask in masks.items():
            m_all = smask
            m_cond = smask & cond_mask
            base_rate = float(np.mean(is_target_dir[m_all])) if m_all.sum() > 0 else np.nan
            cond_rate = float(np.mean(is_target_dir[m_cond])) if m_cond.sum() > 0 else np.nan
            lift = cond_rate - base_rate if np.isfinite(cond_rate) else np.nan

            st = trade_stats(net_r_all[m_cond])
            rule_rows.append(
                {
                    "pair": f"{src}->{tgt}",
                    "te_bits": pr["te_bits"],
                    "p_perm_is": pr["p_perm"],
                    "rule": rule_label,
                    "split": split_name,
                    "n": st["n"],
                    "cond_rate": cond_rate,
                    "base_rate": base_rate,
                    "lift": lift,
                    "wr": st["wr"],
                    "mean_r": st["mean_r"],
                    "t": st["t"],
                    "p": st["p"],
                }
            )

    te_meta = {
        "n_pairs": n_pairs,
        "n_perms": N_TE_PERMS,
        "bonf_alpha": bonf_alpha_te,
        "n_bonf_pass": len(bonf_pairs),
        "thresholds": thresholds,
    }
    return te_meta, te_rows, rule_rows


# ---------------------------------------------------------------------------
# Report Generation
# ---------------------------------------------------------------------------
def _fmt(val: float, spec: str = ".4f") -> str:
    if val is None or not np.isfinite(val):
        return "NaN"
    return f"{val:{spec}}"


def format_report(
    pca_meta: dict,
    rows_1a: list[dict],
    te_meta: dict,
    te_rows: list[dict],
    rule_rows: list[dict],
) -> str:
    """Build markdown report for reports/lab_manifold.md."""
    lines = [
        "# Manifold & Information-Theoretic Discovery Lab Report",
        "",
        "Strict chronological splits (zero lookahead):",
        "- `IS`: `< 2024-01-01`",
        "- `VALID`: `2024-01-01 .. 2025-06-30`",
        "- `HOLDOUT`: `>= 2025-07-01`",
        "",
        "Cost model: median M1 spread per H1 bar (with IS median positive spread fallback) "
        "+ **15% slippage**, normalized by causal `ATR(14)` (`cost_r = cost_px / atr14`).",
        "",
        "---",
        "",
        "## Test 1A — Multi-Asset Eigenmode Residuals (Causal PCA, 11 Assets)",
        "",
        f"- **Aligned continuous H1 bars**: IS = `{pca_meta['n_aligned_is']}`, "
        f"VALID = `{pca_meta['n_aligned_valid']}`, HOLDOUT = `{pca_meta['n_aligned_holdout']}`",
        f"- **IS PCA Explained Variance Ratio (PC1..PC3)**: "
        f"`{[round(v, 4) for v in pca_meta['explained_variance_ratio']]}` "
        f"(Total = `{pca_meta['total_explained_var']:.4f}`)",
        "- **Signal**: 24h rolling cumulative residual `Z_{i,t}` (causal 240h rolling z-score, "
        "`|Z| > 2.0`), executed at `t+1` open over `1h` and `4h` holds.",
        f"- **Bonferroni threshold** ({pca_meta['n_tests']} tests): "
        f"`p < {pca_meta['bonf_alpha']:.6f}`",
        "",
        "| Symbol | Style | Hold | Split | N | WR | Net E[R] | t-stat | p-value | Bonf |",
        "| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | :---: |",
    ]

    for r in rows_1a:
        bonf_str = "PASS" if r["bonf_pass"] else "-"
        lines.append(
            f"| {r['sym']} | {r['style']} | {r['hold']} | {r['split']} | "
            f"{r['n']} | {_fmt(r['wr'], '.3f')} | {_fmt(r['mean_r'], '.4f')} | "
            f"{_fmt(r['t'], '.2f')} | {_fmt(r['p'], '.2e')} | {bonf_str} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## Test 1B — Non-Linear Symbolic Transfer Entropy (`T_{X->Y}`, lag=1h)",
            "",
            "- **Discretization**: 3 states (`Down`, `Flat`, `Up`) via IS terciles on "
            "continuous H1 returns.",
            f"- **Pairs tested**: `{te_meta['n_pairs']}` directed pairs on continuous 1h bars "
            "(no reopen gaps).",
            f"- **Permutation test**: `{te_meta['n_perms']}` shuffled-source permutations on IS; "
            f"Bonferroni `p < {te_meta['bonf_alpha']:.6f}`.",
            f"- **Pairs passing Bonferroni on IS**: `{te_meta['n_bonf_pass']}` / "
            f"`{te_meta['n_pairs']}`",
            "",
            "### Top 20 Directed Pairs by IS Transfer Entropy (bits)",
            "",
            "| Rank | Source -> Target | N_IS | TE (bits) | Perm Mean | Z_TE | "
            "p_perm (IS) | Bonf |",
            "| ---: | :--- | ---: | ---: | ---: | ---: | ---: | :---: |",
        ]
    )

    for idx, r in enumerate(te_rows[:20], start=1):
        bonf_str = "PASS" if r["bonf_pass"] else "-"
        lines.append(
            f"| {idx} | {r['src']} -> {r['tgt']} | {r['n_is']} | {_fmt(r['te_bits'], '.6f')} | "
            f"{_fmt(r['perm_mean'], '.6f')} | {_fmt(r['z_te'], '.2f')} | "
            f"{_fmt(r['p_perm'], '.2e')} | {bonf_str} |"
        )

    lines.extend(
        [
            "",
            "### Conditional Directional Rules for Top Bonferroni Pairs "
            "(Net of Spread + 15% Slippage)",
            "",
            "| Pair | Rule (IS-selected) | Split | N | P(Dir\\|Cond) | Base Rate | "
            "Lift | WR | Net E[R] | t-stat | p-value |",
            "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )

    for r in rule_rows:
        lines.append(
            f"| {r['pair']} | {r['rule']} | {r['split']} | {r['n']} | "
            f"{_fmt(r['cond_rate'], '.3f')} | {_fmt(r['base_rate'], '.3f')} | "
            f"{_fmt(r['lift'], '+.3f')} | {_fmt(r['wr'], '.3f')} | "
            f"{_fmt(r['mean_r'], '.4f')} | {_fmt(r['t'], '.2f')} | {_fmt(r['p'], '.2e')} |"
        )

    lines.append("")
    return "\n".join(lines)


def main() -> None:
    print("Loading 11-asset H1 dataset from M1 + spec CSVs...")
    h1_data = {sym: load_h1_symbol(sym) for sym in SYMBOLS}

    print("Running Test 1A: Multi-Asset Eigenmode Residuals (Causal PCA)...")
    pca_meta, rows_1a = run_test_1a(h1_data)
    print(
        f"  Aligned bars: IS={pca_meta['n_aligned_is']}, "
        f"VALID={pca_meta['n_aligned_valid']}, HOLDOUT={pca_meta['n_aligned_holdout']}"
    )
    print(
        f"  PCA EVR: {[round(v, 4) for v in pca_meta['explained_variance_ratio']]} "
        f"(total={pca_meta['total_explained_var']:.4f})"
    )

    bonf_1a = [r for r in rows_1a if r["bonf_pass"]]
    print(f"  Test 1A Bonferroni-passing rows (all splits): {len(bonf_1a)}")
    for r in bonf_1a:
        print(
            f"    {r['sym']} {r['style']} {r['hold']} [{r['split']}]: "
            f"N={r['n']}, E[R]={r['mean_r']:.4f}, t={r['t']:.2f}, p={r['p']:.2e}"
        )

    print("Running Test 1B: Non-Linear Symbolic Transfer Entropy (3000 perms)...")
    te_meta, te_rows, rule_rows = run_test_1b(h1_data)
    print(
        f"  TE Bonferroni passing pairs on IS: {te_meta['n_bonf_pass']} / {te_meta['n_pairs']} "
        f"(alpha={te_meta['bonf_alpha']:.6f})"
    )
    for r in te_rows[:10]:
        print(
            f"    {r['src']}->{r['tgt']}: TE={r['te_bits']:.6f} bits, "
            f"Z={r['z_te']:.2f}, p_perm={r['p_perm']:.2e}, bonf={r['bonf_pass']}"
        )

    print("  Conditional rules OOS (VALID & HOLDOUT):")
    for r in rule_rows:
        if r["split"] in ("VALID", "HOLDOUT"):
            print(
                f"    {r['pair']} ({r['rule']}) [{r['split']}]: "
                f"N={r['n']}, lift={r['lift']:+.3f}, E[R]={r['mean_r']:.4f}, "
                f"t={r['t']:.2f}, p={r['p']:.2e}"
            )

    report_md = format_report(pca_meta, rows_1a, te_meta, te_rows, rule_rows)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report_md, encoding="utf-8")
    print(f"Saved report to {REPORT_PATH}")


if __name__ == "__main__":
    main()
