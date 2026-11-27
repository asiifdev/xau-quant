#!/usr/bin/env python3
"""
Walk-Forward + Isotonic-Calibrated + Multi-TF (M15 + H1/H4 context) ML & DL Lab
for XAUUSD and BTCUSD.

Protocol (Zero-Lookahead):
  - 11 quarterly walk-forward folds from 2024-01-01 to 2026-11-26:
      IS_TRAIN = [T - 27m, T - 3m)
      IS_VAL   = [T - 3m, T)        -> early stopping, Isotonic calibration, quantile thresholds
      OOS_TEST = [T, T + 3m)        -> strictly out-of-sample evaluation
  - Aggregated OOS trades are evaluated on:
      VALID_WF   (2024-01-01 .. 2025-06-30)
      HOLDOUT_WF (>= 2025-07-01)
"""

from __future__ import annotations

import argparse
import math
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
import torch
import xgboost as xgb
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import RobustScaler

from exp_xau_btc_mldl import (
    HOLDOUT_START,
    SYMBOLS,
    VALID_START,
    bh_fdr,
    build_features,
    compute_triple_barrier_outcomes,
    get_device,
    load_m1_polars,
    load_spec,
    resample_ohlcv,
    simulate_non_overlapping,
    train_dl_model,
)

ROOT = Path(__file__).resolve().parents[1]
REPORT_PATH = ROOT / "reports" / "lab_xau_btc_m15_walkforward.md"


def add_htf_context(df: pd.DataFrame, feat_df: pd.DataFrame, feat_cols: list[str]) -> list[str]:
    """Add causal H1/H4 multi-timeframe context directly from M15 bars."""
    c = df["close"]
    h = df["high"]
    l = df["low"]
    atr14 = feat_df["_atr14"]
    eps = 1e-12

    ema_h1 = c.ewm(span=84, adjust=False).mean()   # ~21h (EMA21 on H1)
    ema_h4 = c.ewm(span=336, adjust=False).mean()  # ~3.5d (EMA21 on H4)
    feat_df["htf_close_ema_h1"] = (c - ema_h1) / (atr14 + eps)
    feat_df["htf_close_ema_h4"] = (c - ema_h4) / (atr14 + eps)
    feat_df["htf_ema_slope_h1"] = (ema_h1 - ema_h1.shift(4)) / (atr14 + eps)
    feat_df["htf_ema_slope_h4"] = (ema_h4 - ema_h4.shift(16)) / (atr14 + eps)

    hi192 = h.rolling(192, min_periods=192).max()  # 48h
    lo192 = l.rolling(192, min_periods=192).min()
    feat_df["htf_donch_48h"] = (c - lo192) / (hi192 - lo192 + eps)

    new_cols = [
        "htf_close_ema_h1",
        "htf_close_ema_h4",
        "htf_ema_slope_h1",
        "htf_ema_slope_h4",
        "htf_donch_48h",
    ]
    return feat_cols + new_cols


def run_walkforward() -> None:
    t0 = time.time()
    device = get_device()
    print(f"Walk-Forward M15 ML+DL | device={device}")

    raw_m1 = {sym: load_m1_polars(sym) for sym in SYMBOLS}
    specs = {sym: load_spec(sym) for sym in SYMBOLS}
    dfs = {sym: resample_ohlcv(raw_m1[sym], "15m") for sym in SYMBOLS}

    fold_starts = pd.date_range("2024-01-01", "2026-10-01", freq="3MS", tz="UTC")
    quantiles = (0.80, 0.85, 0.90, 0.95)
    models_list = ["LightGBM", "XGBoost", "GBDT_Ens", "DL_TCN_BiGRU", "Hybrid_DL_GBDT"]

    summary_rows: list[dict] = []
    auc_summary: list[dict] = []

    for sym in SYMBOLS:
        other_sym = "BTCUSD" if sym == "XAUUSD" else "XAUUSD"
        df = dfs[sym]
        other_df = dfs[other_sym]

        feat_df, feat_cols = build_features(df, other_df, specs[sym]["point"], sym)
        feat_cols = add_htf_context(df, feat_df, feat_cols)

        atr14 = feat_df["_atr14"].to_numpy(dtype=np.float64)
        spread_px = feat_df["_spread_px"].to_numpy(dtype=np.float64)
        net_r_l, net_r_s, exit_idx = compute_triple_barrier_outcomes(
            df,
            atr14,
            spread_px,
            sl_mult=1.5,
            tp_mult=3.0,
            max_hold=16,
        )

        dt = df["dt"]
        X_raw = feat_df[feat_cols].to_numpy(dtype=np.float32)
        valid_mask = (
            np.all(np.isfinite(X_raw), axis=1)
            & (feat_df["_spread_ok"].to_numpy() == 1)
            & (feat_df["_session_ok"].to_numpy() == 1)
            & np.isfinite(net_r_l)
            & np.isfinite(net_r_s)
        )
        seq_len = 48
        valid_mask[: seq_len + 200] = False
        X_clean = np.nan_to_num(X_raw, nan=0.0, posinf=0.0, neginf=0.0)

        for direction, net_r in [("Long", net_r_l), ("Short", net_r_s)]:
            print(f"\n=== [{sym} M15 {direction}] Walk-Forward ({len(fold_starts)} folds) ===")
            y_all = (net_r > 0.0).astype(np.float32)

            # Store OOS predictions & causal thresholds per model
            oos_idx_parts: list[np.ndarray] = []
            oos_probs_raw: dict[str, list[np.ndarray]] = {m: [] for m in models_list}
            oos_probs_cal: dict[str, list[np.ndarray]] = {m: [] for m in models_list}
            oos_q_flags: dict[tuple[str, float], list[np.ndarray]] = {
                (m, q): [] for m in models_list for q in quantiles
            }

            for f_i, t_test in enumerate(fold_starts):
                t_val = t_test - pd.DateOffset(months=3)
                t_tr_start = t_test - pd.DateOffset(months=27)
                t_test_end = t_test + pd.DateOffset(months=3)

                tr_mask = valid_mask & (dt >= t_tr_start).to_numpy() & (dt < t_val).to_numpy()
                va_mask = valid_mask & (dt >= t_val).to_numpy() & (dt < t_test).to_numpy()
                te_mask = valid_mask & (dt >= t_test).to_numpy() & (dt < t_test_end).to_numpy()

                tr_idx = np.where(tr_mask)[0]
                va_idx = np.where(va_mask)[0]
                te_idx = np.where(te_mask)[0]
                if len(tr_idx) < 2000 or len(va_idx) < 500 or len(te_idx) < 100:
                    continue

                scaler = RobustScaler()
                scaler.fit(X_clean[tr_idx])
                X_scaled = np.clip(scaler.transform(X_clean), -8.0, 8.0).astype(np.float32)

                y_tr = y_all[tr_idx]
                y_va = y_all[va_idx]
                eval_cat = np.concatenate([va_idx, te_idx])
                n_va = len(va_idx)

                lgbm = lgb.LGBMClassifier(
                    n_estimators=700,
                    learning_rate=0.03,
                    num_leaves=31,
                    max_depth=5,
                    min_child_samples=80,
                    subsample=0.8,
                    subsample_freq=1,
                    colsample_bytree=0.8,
                    reg_alpha=1.0,
                    reg_lambda=5.0,
                    n_jobs=-1,
                    random_state=42 + f_i,
                    verbose=-1,
                )
                lgbm.fit(
                    X_clean[tr_idx],
                    y_tr,
                    eval_X=X_clean[va_idx],
                    eval_y=y_va,
                    callbacks=[lgb.early_stopping(40, verbose=False)],
                )
                p_lgb = lgbm.predict_proba(X_clean[eval_cat])[:, 1]

                xgb_clf = xgb.XGBClassifier(
                    n_estimators=700,
                    learning_rate=0.03,
                    max_depth=5,
                    subsample=0.8,
                    colsample_bytree=0.8,
                    reg_alpha=1.0,
                    reg_lambda=5.0,
                    tree_method="hist",
                    eval_metric="auc",
                    early_stopping_rounds=40,
                    n_jobs=-1,
                    random_state=42 + f_i,
                )
                xgb_clf.fit(
                    X_clean[tr_idx],
                    y_tr,
                    eval_set=[(X_clean[va_idx], y_va)],
                    verbose=False,
                )
                p_xgb = xgb_clf.predict_proba(X_clean[eval_cat])[:, 1]
                p_gbdt = 0.5 * p_lgb + 0.5 * p_xgb

                p_dl, _ = train_dl_model(
                    X_scaled,
                    tr_idx,
                    y_tr,
                    va_idx,
                    y_va,
                    eval_cat,
                    seq_len=seq_len,
                    device=device,
                    epochs=12,
                    batch_size=1024,
                )
                p_hyb = 0.5 * p_dl + 0.5 * p_gbdt

                preds_map = {
                    "LightGBM": p_lgb,
                    "XGBoost": p_xgb,
                    "GBDT_Ens": p_gbdt,
                    "DL_TCN_BiGRU": p_dl,
                    "Hybrid_DL_GBDT": p_hyb,
                }

                oos_idx_parts.append(te_idx)
                for m in models_list:
                    p_va_m = preds_map[m][:n_va]
                    p_te_m = preds_map[m][n_va:]
                    iso = IsotonicRegression(out_of_bounds="clip")
                    iso.fit(p_va_m, y_va)
                    p_te_cal = iso.transform(p_te_m)

                    oos_probs_raw[m].append(p_te_m)
                    oos_probs_cal[m].append(p_te_cal)
                    for q in quantiles:
                        thr_q = float(np.quantile(p_va_m, q))
                        oos_q_flags[(m, q)].append((p_te_m >= thr_q).astype(np.float32))

                print(f"  Fold {f_i+1:02d} ({t_test.strftime('%Y-%m')}): tr={len(tr_idx):,} va={len(va_idx):,} te={len(te_idx):,}")

            agg_idx = np.concatenate(oos_idx_parts)
            agg_dt = dt.iloc[agg_idx]
            is_val_wf = (agg_dt >= VALID_START).to_numpy() & (agg_dt < HOLDOUT_START).to_numpy()
            is_ho_wf = (agg_dt >= HOLDOUT_START).to_numpy()

            val_idx = agg_idx[is_val_wf]
            ho_idx = agg_idx[is_ho_wf]
            y_val = y_all[val_idx]
            y_ho = y_all[ho_idx]

            for m in models_list:
                p_raw = np.concatenate(oos_probs_raw[m])
                val_auc = roc_auc_score(y_val, p_raw[is_val_wf]) if len(np.unique(y_val)) > 1 else 0.5
                ho_auc = roc_auc_score(y_ho, p_raw[is_ho_wf]) if len(np.unique(y_ho)) > 1 else 0.5
                auc_summary.append(
                    {
                        "symbol": sym,
                        "dir": direction,
                        "model": m,
                        "n_val": len(val_idx),
                        "n_ho": len(ho_idx),
                        "val_auc": val_auc,
                        "ho_auc": ho_auc,
                    }
                )
                print(f"  >> {m:15s} | WF VALID AUC={val_auc:.4f} | WF HOLDOUT AUC={ho_auc:.4f}")

                for q in quantiles:
                    flags = np.concatenate(oos_q_flags[(m, q)])
                    st_val = simulate_non_overlapping(val_idx, flags[is_val_wf], net_r, exit_idx, 0.5)
                    st_ho = simulate_non_overlapping(ho_idx, flags[is_ho_wf], net_r, exit_idx, 0.5)
                    summary_rows.append(
                        {
                            "symbol": sym,
                            "dir": direction,
                            "model": m,
                            "rule": f"Top_{int((1-q)*100)}pct",
                            "val_n": st_val.n,
                            "val_wr": st_val.wr,
                            "val_pf": st_val.pf,
                            "val_expr": st_val.expr,
                            "val_t": st_val.t_stat,
                            "val_p": st_val.p_val,
                            "val_dd": st_val.max_dd,
                            "ho_n": st_ho.n,
                            "ho_wr": st_ho.wr,
                            "ho_pf": st_ho.pf,
                            "ho_expr": st_ho.expr,
                            "ho_t": st_ho.t_stat,
                            "ho_p": st_ho.p_val,
                            "ho_dd": st_ho.max_dd,
                        }
                    )

                p_cal = np.concatenate(oos_probs_cal[m])
                for thr in (0.38, 0.42, 0.46):
                    st_val = simulate_non_overlapping(val_idx, p_cal[is_val_wf], net_r, exit_idx, thr)
                    st_ho = simulate_non_overlapping(ho_idx, p_cal[is_ho_wf], net_r, exit_idx, thr)
                    summary_rows.append(
                        {
                            "symbol": sym,
                            "dir": direction,
                            "model": m,
                            "rule": f"Cal_{thr:.2f}",
                            "val_n": st_val.n,
                            "val_wr": st_val.wr,
                            "val_pf": st_val.pf,
                            "val_expr": st_val.expr,
                            "val_t": st_val.t_stat,
                            "val_p": st_val.p_val,
                            "val_dd": st_val.max_dd,
                            "ho_n": st_ho.n,
                            "ho_wr": st_ho.wr,
                            "ho_pf": st_ho.pf,
                            "ho_expr": st_ho.expr,
                            "ho_t": st_ho.t_stat,
                            "ho_p": st_ho.p_val,
                            "ho_dd": st_ho.max_dd,
                        }
                    )

    res_df = pd.DataFrame(summary_rows)
    elig = res_df[res_df["val_n"] >= 50].copy()
    elig["q_val"] = bh_fdr(elig["val_p"].tolist())

    elapsed = time.time() - t0
    lines = [
        "# XAUUSD & BTCUSD M15 Walk-Forward + Calibrated ML/DL Report",
        "",
        f"- **Device**: `{device}` | **Runtime**: `{elapsed:.1f}s`",
        "- **Protocol**: 11 quarterly walk-forward folds (`2024-01 .. 2026-11`), `24m` train + `3m` `IS_VAL` (early stop + Isotonic calibration + causal quantile thresholds)",
        "- **Features**: 35+ M15 microstructure & cross-asset + 5 causal `H1`/`H4` HTF trend/channel features",
        "- **Triple-Barrier**: `SL = 1.5 * ATR14`, `TP = 3.0 * ATR14`, `MaxHold = 16` M15 bars (4h), net spread + 15% slippage",
        "",
        "## 1. Walk-Forward OOS AUC Summary",
        "",
        "| Symbol | Dir | Model | N_VALID_WF | N_HOLDOUT_WF | WF VALID AUC | WF HOLDOUT AUC |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for r in auc_summary:
        lines.append(
            f"| {r['symbol']} | {r['dir']} | {r['model']} | {r['n_val']:,} | {r['n_ho']:,} | {r['val_auc']:.4f} | {r['ho_auc']:.4f} |"
        )

    surv = elig[(elig["q_val"] < 0.10) & (elig["val_expr"] > 0)].sort_values("val_t", ascending=False)
    ho_pass = surv[surv["ho_expr"] > 0]
    lines.extend(
        [
            "",
            "## 2. BH-FDR Survivors (`VALID_WF N >= 50`, `q < 0.10`, `VAL ExpR > 0`)",
            "",
            f"- **Eligible Configs**: `{len(elig)}`",
            f"- **BH-FDR Survivors (`q < 0.10`)**: `{len(surv)}`",
            f"- **Survivors Positive in HOLDOUT_WF**: `{len(ho_pass)}`",
            "",
            "| Symbol | Dir | Model | Rule | q_VAL | VALID_WF (N / WR / PF / ExpR / t) | HOLDOUT_WF (N / WR / PF / ExpR / t / DD_R) |",
            "|---|---|---|---|---:|---|---|",
        ]
    )
    if len(surv) == 0:
        lines.append("| *None* | - | - | - | - | - | - |")
    else:
        for _, r in surv.head(25).iterrows():
            lines.append(
                f"| {r['symbol']} | {r['dir']} | {r['model']} | {r['rule']} | {r['q_val']:.4f} | "
                f"{int(r['val_n'])} / {r['val_wr']*100:.1f}% / {r['val_pf']:.2f} / {r['val_expr']:+.3f}R / {r['val_t']:+.2f} | "
                f"{int(r['ho_n'])} / {r['ho_wr']*100:.1f}% / {r['ho_pf']:.2f} / {r['ho_expr']:+.3f}R / {r['ho_t']:+.2f} / {r['ho_dd']:.1f}R |"
            )

    top15 = elig.sort_values("val_t", ascending=False).head(15)
    lines.extend(
        [
            "",
            "## 3. Top 15 Configs by VALID_WF t-stat (`N >= 50`)",
            "",
            "| Symbol | Dir | Model | Rule | q_VAL | VALID_WF (N / WR / PF / ExpR / t) | HOLDOUT_WF (N / WR / PF / ExpR / t / DD_R) |",
            "|---|---|---|---|---:|---|---|",
        ]
    )
    for _, r in top15.iterrows():
        lines.append(
            f"| {r['symbol']} | {r['dir']} | {r['model']} | {r['rule']} | {r['q_val']:.4f} | "
            f"{int(r['val_n'])} / {r['val_wr']*100:.1f}% / {r['val_pf']:.2f} / {r['val_expr']:+.3f}R / {r['val_t']:+.2f} | "
            f"{int(r['ho_n'])} / {r['ho_wr']*100:.1f}% / {r['ho_pf']:.2f} / {r['ho_expr']:+.3f}R / {r['ho_t']:+.2f} / {r['ho_dd']:.1f}R |"
        )

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nReport saved to {REPORT_PATH} in {elapsed:.1f}s")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.parse_args()
    run_walkforward()


if __name__ == "__main__":
    main()
