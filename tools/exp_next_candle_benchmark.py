#!/usr/bin/env python3
"""
Benchmark the Next-Candle Prediction Engine (`market_behavior_lab.next_candle`)
across XAUUSD and BTCUSD on M15, M5, and M1.

Evaluates:
  - Raw next-candle ROC-AUC & Accuracy
  - Confidence-filtered Accuracy (|P - 0.5| thresholds: >=0.00, >=0.03, >=0.06, >=0.10)
  - Gross next-candle return (in ATR) vs Net return after spread + 15% slippage
"""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd
import polars as pl
from sklearn.metrics import accuracy_score, roc_auc_score

from market_behavior_lab.next_candle import (
    NextCandleEngine,
    build_next_candle_features,
    evaluate_next_candle_preds,
    get_device,
)

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "lab_next_candle_engine.md"

SYMBOLS = ["XAUUSD", "BTCUSD"]
TIMEFRAMES = {"M15": "15m", "M5": "5m", "M1": None}

IS_VAL_START = pd.Timestamp("2023-07-01", tz="UTC")
VALID_START = pd.Timestamp("2024-01-01", tz="UTC")
HOLDOUT_START = pd.Timestamp("2025-07-01", tz="UTC")


def load_m1(symbol: str) -> pl.DataFrame:
    df = pl.read_csv(DATA_DIR / f"{symbol}_M1.csv")
    return df.with_columns(
        pl.from_epoch("time", time_unit="s").dt.replace_time_zone("UTC").alias("dt")
    ).sort("dt")


def load_point(symbol: str) -> float:
    df = pd.read_csv(DATA_DIR / f"{symbol}_spec.csv")
    kv = dict(zip(df["key"], df["value"], strict=False))
    return float(kv["point"])


def resample(df_m1: pl.DataFrame, rule: str | None) -> pd.DataFrame:
    if rule is None:
        out = df_m1.to_pandas()
    else:
        out = (
            df_m1.group_by_dynamic("dt", every=rule, closed="left", label="left")
            .agg(
                [
                    pl.col("open").first(),
                    pl.col("high").max(),
                    pl.col("low").min(),
                    pl.col("close").last(),
                    pl.col("tick_volume").sum(),
                    pl.col("spread").median(),
                ]
            )
            .sort("dt")
            .to_pandas()
        )
    out["dt"] = pd.to_datetime(out["dt"], utc=True)
    return out.reset_index(drop=True)


def main() -> None:
    t0 = time.time()
    device = get_device()
    print(f"Next-Candle Engine Benchmark | device={device}")

    raw = {s: load_m1(s) for s in SYMBOLS}
    points = {s: load_point(s) for s in SYMBOLS}

    auc_rows: list[dict] = []
    conf_rows: list[dict] = []

    for tf_name, rule in TIMEFRAMES.items():
        dfs = {s: resample(raw[s], rule) for s in SYMBOLS}
        for sym in SYMBOLS:
            other_sym = "BTCUSD" if sym == "XAUUSD" else "XAUUSD"
            df = dfs[sym]
            other_df = dfs[other_sym]

            feat_df, feat_cols = build_next_candle_features(df, other_df, points[sym], sym)
            atr14 = feat_df["_atr14"].to_numpy(dtype=np.float64)
            spr_px = feat_df["_spread_px"].to_numpy(dtype=np.float64)

            o_next = df["open"].shift(-1).to_numpy(dtype=np.float64)
            c_next = df["close"].shift(-1).to_numpy(dtype=np.float64)
            next_diff = c_next - o_next
            valid_atr = np.isfinite(atr14) & (atr14 > 0.0)
            next_ret_atr = np.divide(
                next_diff, atr14, out=np.full_like(atr14, np.nan), where=valid_atr
            )
            spr_atr = np.divide(spr_px, atr14, out=np.full_like(atr14, np.nan), where=valid_atr)
            y_up = (next_diff > 0).astype(np.float32)

            X_raw = feat_df[feat_cols].to_numpy(dtype=np.float32)
            valid = (
                np.all(np.isfinite(X_raw), axis=1)
                & (feat_df["_spread_ok"].to_numpy() == 1)
                & (feat_df["_session_ok"].to_numpy() == 1)
                & np.isfinite(next_ret_atr)
                & (next_diff != 0.0)
            )
            valid[:400] = False
            valid[-2:] = False
            X_clean = np.nan_to_num(X_raw, nan=0.0, posinf=0.0, neginf=0.0)

            dt = df["dt"]
            tr_idx = np.where(valid & (dt < IS_VAL_START).to_numpy())[0]
            if len(tr_idx) > 120_000:
                tr_idx = tr_idx[-120_000:]
            va_idx = np.where(
                valid & (dt >= IS_VAL_START).to_numpy() & (dt < VALID_START).to_numpy()
            )[0]
            val_idx = np.where(
                valid & (dt >= VALID_START).to_numpy() & (dt < HOLDOUT_START).to_numpy()
            )[0]
            ho_idx = np.where(valid & (dt >= HOLDOUT_START).to_numpy())[0]

            engine = NextCandleEngine(seq_len=48, device=device)
            engine.fit(
                X_clean,
                y_up,
                tr_idx,
                va_idx,
                feat_cols,
                epochs=8 if tf_name == "M1" else 12,
                batch_size=1024,
            )

            for split_name, idx in [("VALID", val_idx), ("HOLDOUT", ho_idx)]:
                p_lgb, p_xgb, p_dl, p_ens = engine.predict_batch(X_clean, idx)
                yt = y_up[idx]
                for mname, probs in [
                    ("LightGBM", p_lgb),
                    ("XGBoost", p_xgb),
                    ("DL_TCN_BiGRU", p_dl),
                    ("Ensemble_All", p_ens),
                ]:
                    auc = roc_auc_score(yt, probs)
                    acc = accuracy_score(yt, (probs >= 0.5).astype(np.float32))
                    auc_rows.append(
                        {
                            "symbol": sym,
                            "tf": tf_name,
                            "split": split_name,
                            "model": mname,
                            "n": len(idx),
                            "auc": auc,
                            "acc": acc,
                        }
                    )
                for thr in (0.50, 0.53, 0.56, 0.60):
                    ev = evaluate_next_candle_preds(p_ens, next_ret_atr[idx], spr_atr[idx], yt, thr)
                    conf_rows.append(
                        {
                            "symbol": sym,
                            "tf": tf_name,
                            "split": split_name,
                            "thr": thr,
                            **ev,
                        }
                    )
            print(
                f"[{sym} {tf_name}] VAL Ens AUC={auc_rows[-5]['auc']:.4f} "
                f"Acc={auc_rows[-5]['acc'] * 100:.2f}% | "
                f"HO Ens AUC={auc_rows[-1]['auc']:.4f} Acc={auc_rows[-1]['acc'] * 100:.2f}%"
            )

    elapsed = time.time() - t0
    lines = [
        "# Next-Candle Prediction Engine Benchmark (`XAUUSD` & `BTCUSD`)",
        "",
        f"- **Device**: `{device}` | **Runtime**: `{elapsed:.1f}s`",
        "- **Target**: Next candle direction (`close[t+1] > open[t+1]`)",
        "- **Engine**: `NextCandleEngine` (`LightGBM + XGBoost + PyTorch MultiScaleTCNBiGRU`)",
        "- **Splits**: `IS_TRAIN (< 2023-07)` | `IS_VAL (2023-07..12)` | "
        "`VALID (2024-01..2025-06)` | `HOLDOUT (>= 2025-07)`",
        "",
        "## 1. Next-Candle AUC & Accuracy (`VALID` vs `HOLDOUT`)",
        "",
        "| Symbol | TF | Split | Model | N | AUC | Accuracy |",
        "|---|---|---|---|---:|---:|---:|",
    ]
    for r in auc_rows:
        lines.append(
            f"| {r['symbol']} | {r['tf']} | {r['split']} | {r['model']} | "
            f"{r['n']:,} | {r['auc']:.4f} | {r['acc'] * 100:.2f}% |"
        )

    lines.extend(
        [
            "",
            "## 2. Ensemble Confidence Filter (`Gross` vs `Net` after Spread+Slippage, in ATR)",
            "",
            "| Symbol | TF | Split | Prob Thr | N | Accuracy | Gross (ATR) | Net (ATR) |",
            "|---|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    for r in conf_rows:
        lines.append(
            f"| {r['symbol']} | {r['tf']} | {r['split']} | {r['thr']:.2f} | "
            f"{r['n']:,} | {r['acc'] * 100:.2f}% | "
            f"{r['gross_atr']:+.4f} | {r['net_atr']:+.4f} |"
        )

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nReport saved to {REPORT_PATH} in {elapsed:.1f}s")


if __name__ == "__main__":
    main()
