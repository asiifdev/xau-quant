#!/usr/bin/env python3
"""
XAUUSD & BTCUSD Multi-Timeframe (M1 / M5 / M15) ML + DL Research & Training Lab.

Zero-lookahead chronological splits:
  - IS_TRAIN : < 2023-07-01
  - IS_VAL   : 2023-07-01 .. 2023-12-31  (used ONLY for early stopping)
  - VALID    : 2024-01-01 .. 2025-06-30  (threshold calibration & BH-FDR)
  - HOLDOUT  : >= 2025-07-01             (untouched final OOS evaluation)

Models per (symbol, timeframe, direction):
  1. LightGBM (hist, early stopping on IS_VAL)
  2. XGBoost (hist, early stopping on IS_VAL)
  3. GBDT Ensemble (0.5 * LGBM + 0.5 * XGB)
  4. PyTorch DL: Multi-Scale TCN + BiGRU + Temporal Attention (seq_len=48, MPS/CPU)
  5. Hybrid Ensemble (0.5 * DL + 0.5 * GBDT)
"""

from __future__ import annotations

import argparse
import math
import time
from dataclasses import dataclass
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
import polars as pl
import torch
import torch.nn as nn
import xgboost as xgb
from scipy import stats
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import RobustScaler

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
MODELS_DIR = ROOT / "models" / "xau_btc_mldl"
REPORT_PATH = ROOT / "reports" / "lab_xau_btc_mldl_m1_m5_m15.md"

IS_VAL_START = pd.Timestamp("2023-07-01", tz="UTC")
VALID_START = pd.Timestamp("2024-01-01", tz="UTC")
HOLDOUT_START = pd.Timestamp("2025-07-01", tz="UTC")

SYMBOLS = ["XAUUSD", "BTCUSD"]
TIMEFRAMES = {
    "M15": {"rule": "15m", "max_hold": 16, "sl_atr": 1.5, "tp_atr": 3.0, "seq_len": 48},
    "M5": {"rule": "5m", "max_hold": 18, "sl_atr": 1.5, "tp_atr": 3.0, "seq_len": 48},
    "M1": {"rule": None, "max_hold": 24, "sl_atr": 1.5, "tp_atr": 3.0, "seq_len": 48},
}


def get_device() -> torch.device:
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def load_spec(symbol: str) -> dict[str, float]:
    spec_path = DATA_DIR / f"{symbol}_spec.csv"
    df = pd.read_csv(spec_path)
    kv = dict(zip(df["key"], df["value"], strict=False))
    return {
        "point": float(kv["point"]),
        "swap_long": float(kv.get("swap_long", 0.0)),
        "swap_short": float(kv.get("swap_short", 0.0)),
    }


def load_m1_polars(symbol: str) -> pl.DataFrame:
    path = DATA_DIR / f"{symbol}_M1.csv"
    df = pl.read_csv(path)
    df = df.with_columns(
        pl.from_epoch("time", time_unit="s").dt.replace_time_zone("UTC").alias("dt")
    ).sort("dt")
    return df


def resample_ohlcv(df_m1: pl.DataFrame, rule: str | None) -> pd.DataFrame:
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


def build_features(
    df: pd.DataFrame,
    other_df: pd.DataFrame,
    point: float,
    symbol: str,
) -> tuple[pd.DataFrame, list[str]]:
    """Build strictly causal microstructure, regime, and cross-asset features."""
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64)
    spr_pts = df["spread"].to_numpy(dtype=np.float64)
    spr_px = spr_pts * point

    s_close = pd.Series(c)
    s_high = pd.Series(h)
    s_low = pd.Series(l)
    s_vol = pd.Series(v)
    s_spr = pd.Series(spr_px)

    prev_c = s_close.shift(1)
    tr = pd.concat(
        [
            s_high - s_low,
            (s_high - prev_c).abs(),
            (s_low - prev_c).abs(),
        ],
        axis=1,
    ).max(axis=1)
    atr14 = tr.rolling(14, min_periods=14).mean()
    atr6 = tr.rolling(6, min_periods=6).mean()
    atr24 = tr.rolling(24, min_periods=24).mean()
    atr96 = tr.rolling(96, min_periods=96).mean()

    eps = 1e-12
    feat = pd.DataFrame(index=df.index)

    # 1. Multi-horizon ATR-normalized returns
    log_c = np.log(np.maximum(c, eps))
    s_log_c = pd.Series(log_c)
    for k in (1, 2, 3, 5, 10, 20, 40):
        feat[f"ret_{k}_atr"] = (s_close - s_close.shift(k)) / (atr14 + eps)
        feat[f"logret_{k}"] = s_log_c.diff(k)

    # 2. Candle microstructure
    bar_rng = s_high - s_low
    feat["body_atr"] = (s_close - pd.Series(o)) / (atr14 + eps)
    feat["abs_body_atr"] = feat["body_atr"].abs()
    feat["range_atr"] = bar_rng / (atr14 + eps)
    feat["upper_wick_atr"] = (s_high - np.maximum(o, c)) / (atr14 + eps)
    feat["lower_wick_atr"] = (np.minimum(o, c) - s_low) / (atr14 + eps)
    feat["clv"] = (2.0 * s_close - s_high - s_low) / (bar_rng + eps)

    # 3. Volatility & regime
    r1 = s_log_c.diff(1)
    rv10 = r1.rolling(10, min_periods=10).std()
    rv20 = r1.rolling(20, min_periods=20).std()
    rv60 = r1.rolling(60, min_periods=60).std()
    feat["atr14_pct"] = atr14 / (s_close + eps)
    feat["atr_ratio_6_24"] = atr6 / (atr24 + eps)
    feat["atr_ratio_14_96"] = atr14 / (atr96 + eps)
    feat["rv20"] = rv20
    feat["rv_ratio_10_60"] = rv10 / (rv60 + eps)
    hl_log = np.log(np.maximum(s_high / (s_low + eps), 1.0 + eps))
    feat["parkinson_20"] = np.sqrt((hl_log**2).rolling(20, min_periods=20).mean() / (4.0 * math.log(2.0)))

    # 4. Volume & spread microstructure
    v_mean20 = s_vol.rolling(20, min_periods=20).mean()
    v_std20 = s_vol.rolling(20, min_periods=20).std()
    feat["vol_z20"] = (s_vol - v_mean20) / (v_std20 + eps)
    feat["vol_ratio_5_30"] = s_vol.rolling(5, min_periods=5).mean() / (s_vol.rolling(30, min_periods=30).mean() + eps)

    # Causal median spread (fast polars rolling_median, shifted by 1)
    spr_med = pd.Series(
        pl.Series(spr_px).rolling_median(window_size=500, min_samples=50).to_numpy()
    ).shift(1)
    spr_std = s_spr.rolling(500, min_periods=50).std().shift(1)
    feat["spread_ratio"] = s_spr / (spr_med + eps)
    feat["spread_z"] = (s_spr - spr_med) / (spr_std + eps)
    feat["spread_atr"] = s_spr / (atr14 + eps)

    # 5. Trend & mean-reversion structure
    ema9 = s_close.ewm(span=9, adjust=False).mean()
    ema21 = s_close.ewm(span=21, adjust=False).mean()
    ema55 = s_close.ewm(span=55, adjust=False).mean()
    feat["ema9_21_atr"] = (ema9 - ema21) / (atr14 + eps)
    feat["ema21_55_atr"] = (ema21 - ema55) / (atr14 + eps)
    feat["close_ema21_atr"] = (s_close - ema21) / (atr14 + eps)

    m20 = s_close.rolling(20, min_periods=20).mean()
    sd20 = s_close.rolling(20, min_periods=20).std()
    m60 = s_close.rolling(60, min_periods=60).mean()
    sd60 = s_close.rolling(60, min_periods=60).std()
    feat["zscore_20"] = (s_close - m20) / (sd20 + eps)
    feat["zscore_60"] = (s_close - m60) / (sd60 + eps)

    hi20 = s_high.rolling(20, min_periods=20).max()
    lo20 = s_low.rolling(20, min_periods=20).min()
    hi60 = s_high.rolling(60, min_periods=60).max()
    lo60 = s_low.rolling(60, min_periods=60).min()
    feat["donch_pos_20"] = (s_close - lo20) / (hi20 - lo20 + eps)
    feat["donch_pos_60"] = (s_close - lo60) / (hi60 - lo60 + eps)

    # 6. Cross-asset features (strictly aligned at <= dt)
    other_sub = other_df[["dt", "close"]].rename(columns={"close": "o_close"}).sort_values("dt")
    merged = pd.merge_asof(df[["dt"]], other_sub, on="dt", direction="backward")
    o_c = merged["o_close"]
    o_log = np.log(np.maximum(o_c, eps))
    o_r1 = o_log.diff(1)
    feat["other_ret_1"] = o_r1
    feat["other_ret_5"] = o_log.diff(5)
    feat["other_ret_20"] = o_log.diff(20)
    o_rv10 = o_r1.rolling(10, min_periods=10).std()
    o_rv60 = o_r1.rolling(60, min_periods=60).std()
    feat["other_rv_ratio"] = o_rv10 / (o_rv60 + eps)
    feat["cross_corr_30"] = r1.rolling(30, min_periods=30).corr(o_r1)

    # 7. Cyclical time
    hours = df["dt"].dt.hour.to_numpy(dtype=np.float64) + df["dt"].dt.minute.to_numpy(dtype=np.float64) / 60.0
    dow = df["dt"].dt.day_of_week.to_numpy(dtype=np.float64)
    feat["hour_sin"] = np.sin(2.0 * np.pi * hours / 24.0)
    feat["hour_cos"] = np.cos(2.0 * np.pi * hours / 24.0)
    feat["dow_sin"] = np.sin(2.0 * np.pi * dow / 7.0)
    feat["dow_cos"] = np.cos(2.0 * np.pi * dow / 7.0)

    # Auxiliary columns (not fed as model features)
    feat["_atr14"] = atr14
    feat["_spread_px"] = spr_px
    feat["_spread_ok"] = (s_spr <= 1.25 * spr_med.fillna(s_spr * 2.0)).astype(np.int8)
    if symbol == "XAUUSD":
        hr = df["dt"].dt.hour
        feat["_session_ok"] = ((hr >= 2) & (hr <= 22)).astype(np.int8)
    else:
        feat["_session_ok"] = 1

    feature_cols = [col for col in feat.columns if not col.startswith("_")]
    return feat, feature_cols


def compute_triple_barrier_outcomes(
    df: pd.DataFrame,
    atr14: np.ndarray,
    spread_px: np.ndarray,
    sl_mult: float,
    tp_mult: float,
    max_hold: int,
    slip_frac: float = 0.15,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Vectorized conservative SL-first triple-barrier simulation.
    Entry at open[t+1] using ATR14[t] and spread_px[t+1].
    Returns: (net_r_long, net_r_short, exit_idx)
    """
    n = len(df)
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)

    net_r_long = np.full(n, np.nan, dtype=np.float32)
    net_r_short = np.full(n, np.nan, dtype=np.float32)
    exit_idx = np.full(n, -1, dtype=np.int32)

    m = n - max_hold - 2
    if m <= 100:
        return net_r_long, net_r_short, exit_idx

    # Windows of shape (m, max_hold) starting at t+1
    h_win = np.lib.stride_tricks.sliding_window_view(h[1 : m + max_hold], max_hold)
    l_win = np.lib.stride_tricks.sliding_window_view(l[1 : m + max_hold], max_hold)

    idx = np.arange(m)
    atr = atr14[:m]
    valid = np.isfinite(atr) & (atr > 0.0)
    valid[:100] = False

    entry_px = o[1 : m + 1]
    sl_dist = sl_mult * atr
    tp_dist = tp_mult * atr
    rr_tp = tp_dist / np.where(valid, sl_dist, 1.0)
    cost_r = (spread_px[1 : m + 1] * (1.0 + slip_frac)) / np.where(valid, sl_dist, 1.0)

    # Long
    sl_l = (entry_px - sl_dist)[:, None]
    tp_l = (entry_px + tp_dist)[:, None]
    hit_sl_l = l_win <= sl_l
    hit_tp_l = h_win >= tp_l
    any_sl_l = hit_sl_l.any(axis=1)
    any_tp_l = hit_tp_l.any(axis=1)
    first_sl_l = np.where(any_sl_l, np.argmax(hit_sl_l, axis=1), max_hold)
    first_tp_l = np.where(any_tp_l, np.argmax(hit_tp_l, axis=1), max_hold)

    sl_first_l = any_sl_l & (first_sl_l <= first_tp_l)
    tp_first_l = any_tp_l & (first_tp_l < first_sl_l)
    close_end = c[1 + max_hold - 1 : m + max_hold]
    timeout_r_l = (close_end - entry_px) / np.where(valid, sl_dist, 1.0)
    res_l = np.where(sl_first_l, -1.0, np.where(tp_first_l, rr_tp, timeout_r_l)) - cost_r
    ex_bar_l = np.where(sl_first_l, first_sl_l, np.where(tp_first_l, first_tp_l, max_hold - 1))

    # Short
    sl_s = (entry_px + sl_dist)[:, None]
    tp_s = (entry_px - tp_dist)[:, None]
    hit_sl_s = h_win >= sl_s
    hit_tp_s = l_win <= tp_s
    any_sl_s = hit_sl_s.any(axis=1)
    any_tp_s = hit_tp_s.any(axis=1)
    first_sl_s = np.where(any_sl_s, np.argmax(hit_sl_s, axis=1), max_hold)
    first_tp_s = np.where(any_tp_s, np.argmax(hit_tp_s, axis=1), max_hold)

    sl_first_s = any_sl_s & (first_sl_s <= first_tp_s)
    tp_first_s = any_tp_s & (first_tp_s < first_sl_s)
    timeout_r_s = (entry_px - close_end) / np.where(valid, sl_dist, 1.0)
    res_s = np.where(sl_first_s, -1.0, np.where(tp_first_s, rr_tp, timeout_r_s)) - cost_r

    net_r_long[idx[valid]] = res_l[valid].astype(np.float32)
    net_r_short[idx[valid]] = res_s[valid].astype(np.float32)
    exit_idx[idx[valid]] = (idx[valid] + 1 + ex_bar_l[valid]).astype(np.int32)
    return net_r_long, net_r_short, exit_idx


class MultiScaleTCNBiGRU(nn.Module):
    """Multi-scale dilated TCN + 2-layer BiGRU + Temporal Attention."""

    def __init__(self, n_features: int, hidden_dim: int = 64, dropout: float = 0.25):
        super().__init__()
        self.in_proj = nn.Sequential(
            nn.Conv1d(n_features, hidden_dim, kernel_size=3, padding=1),
            nn.GELU(),
        )
        self.tcn1 = nn.Sequential(
            nn.Conv1d(hidden_dim, hidden_dim, kernel_size=3, padding=1, dilation=1),
            nn.GELU(),
            nn.Dropout(dropout),
        )
        self.tcn2 = nn.Sequential(
            nn.Conv1d(hidden_dim, hidden_dim, kernel_size=3, padding=2, dilation=2),
            nn.GELU(),
            nn.Dropout(dropout),
        )
        self.tcn4 = nn.Sequential(
            nn.Conv1d(hidden_dim, hidden_dim, kernel_size=3, padding=4, dilation=4),
            nn.GELU(),
            nn.Dropout(dropout),
        )
        self.norm = nn.LayerNorm(hidden_dim)
        self.gru = nn.GRU(
            hidden_dim,
            hidden_dim,
            num_layers=2,
            batch_first=True,
            bidirectional=True,
            dropout=dropout,
        )
        self.attn = nn.Linear(hidden_dim * 2, 1)
        self.head = nn.Sequential(
            nn.Linear(hidden_dim * 4, hidden_dim),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: (B, L, F)
        z = self.in_proj(x.transpose(1, 2))
        z = z + self.tcn1(z) + self.tcn2(z) + self.tcn4(z)
        z = self.norm(z.transpose(1, 2))
        gru_out, _ = self.gru(z)  # (B, L, 2*H)
        attn_w = torch.softmax(self.attn(gru_out), dim=1)
        ctx = (gru_out * attn_w).sum(dim=1)
        last = gru_out[:, -1, :]
        feat = torch.cat([ctx, last], dim=1)
        return self.head(feat).squeeze(-1)


def _iter_seq_batches(
    X_all: np.ndarray,
    indices: np.ndarray,
    y: np.ndarray | None,
    seq_len: int,
    batch_size: int,
    shuffle: bool,
    rng: np.random.Generator | None = None,
):
    n = len(indices)
    order = rng.permutation(n) if (shuffle and rng is not None) else np.arange(n)
    offsets = np.arange(-seq_len + 1, 1, dtype=np.int64)[None, :]
    for start in range(0, n, batch_size):
        sl = order[start : start + batch_size]
        b_idx = indices[sl][:, None] + offsets
        bx = torch.from_numpy(X_all[b_idx])
        if y is not None:
            by = torch.from_numpy(y[sl])
            yield bx, by
        else:
            yield bx


def train_dl_model(
    X_all: np.ndarray,
    tr_idx: np.ndarray,
    y_tr: np.ndarray,
    va_idx: np.ndarray,
    y_va: np.ndarray,
    eval_idx: np.ndarray,
    seq_len: int,
    device: torch.device,
    epochs: int = 12,
    batch_size: int = 1024,
) -> tuple[np.ndarray, dict[str, torch.Tensor]]:
    pos_rate = float(np.mean(y_tr))
    pos_w = min(max((1.0 - pos_rate) / max(pos_rate, 1e-4), 0.5), 5.0)
    rng = np.random.default_rng(42)

    model = MultiScaleTCNBiGRU(X_all.shape[1], hidden_dim=64, dropout=0.25).to(device)
    criterion = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([pos_w], device=device))
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-3)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)

    best_auc = -1.0
    best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    patience = 3
    bad_epochs = 0

    for _ep in range(epochs):
        model.train()
        for bx, by in _iter_seq_batches(X_all, tr_idx, y_tr, seq_len, batch_size, True, rng):
            bx = bx.to(device)
            by = by.to(device)
            optimizer.zero_grad(set_to_none=True)
            logits = model(bx)
            loss = criterion(logits, by)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
        scheduler.step()

        # Validate on IS_VAL
        model.eval()
        va_preds = []
        with torch.no_grad():
            for bx in _iter_seq_batches(X_all, va_idx, None, seq_len, batch_size * 2, False):
                bx = bx.to(device)
                va_preds.append(torch.sigmoid(model(bx)).cpu().numpy())
        va_p = np.concatenate(va_preds)
        va_auc = roc_auc_score(y_va, va_p) if len(np.unique(y_va)) > 1 else 0.5
        if va_auc > best_auc + 1e-4:
            best_auc = va_auc
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            bad_epochs = 0
        else:
            bad_epochs += 1
            if bad_epochs >= patience:
                break

    model.load_state_dict({k: v.to(device) for k, v in best_state.items()})
    model.eval()
    preds = []
    with torch.no_grad():
        for bx in _iter_seq_batches(X_all, eval_idx, None, seq_len, batch_size * 2, False):
            bx = bx.to(device)
            preds.append(torch.sigmoid(model(bx)).cpu().numpy())
    return np.concatenate(preds), best_state


@dataclass
class EvalStats:
    n: int
    wr: float
    pf: float
    expr: float
    t_stat: float
    p_val: float
    max_dd: float
    total_r: float


def simulate_non_overlapping(
    idx: np.ndarray,
    probs: np.ndarray,
    net_r: np.ndarray,
    exit_idx: np.ndarray,
    thr: float,
) -> EvalStats:
    selected = idx[probs >= thr]
    trades_r: list[float] = []
    next_free = -1
    for t in selected:
        if t <= next_free:
            continue
        r = float(net_r[t])
        if not np.isfinite(r):
            continue
        trades_r.append(r)
        next_free = int(exit_idx[t])

    n = len(trades_r)
    if n == 0:
        return EvalStats(0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    arr = np.asarray(trades_r, dtype=np.float64)
    wr = float(np.mean(arr > 0))
    wins = float(np.sum(arr[arr > 0]))
    losses = float(-np.sum(arr[arr < 0]))
    pf = wins / losses if losses > 1e-9 else (99.0 if wins > 0 else 0.0)
    expr = float(np.mean(arr))
    std = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    t_stat = expr / (std / math.sqrt(n)) if (n > 1 and std > 1e-9) else 0.0
    p_val = float(2.0 * (1.0 - stats.t.cdf(abs(t_stat), df=max(n - 1, 1)))) if n > 1 else 1.0
    eq = np.cumsum(arr)
    peak = np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:]
    max_dd = float(np.max(peak - eq))
    return EvalStats(n, wr, pf, expr, t_stat, p_val, max_dd, float(np.sum(arr)))


def bh_fdr(pvals: list[float]) -> list[float]:
    m = len(pvals)
    if m == 0:
        return []
    order = np.argsort(pvals)
    ranked = np.asarray(pvals, dtype=np.float64)[order]
    q = np.empty(m, dtype=np.float64)
    prev = 1.0
    for i in range(m - 1, -1, -1):
        val = min(prev, ranked[i] * m / (i + 1))
        q[i] = val
        prev = val
    out = np.empty(m, dtype=np.float64)
    out[order] = q
    return out.tolist()


def run_experiment(max_m1_train: int = 250_000) -> None:
    t0 = time.time()
    device = get_device()
    print(f"Using device: {device} | CPU cores: {torch.get_num_threads()}")
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    raw_m1 = {sym: load_m1_polars(sym) for sym in SYMBOLS}
    specs = {sym: load_spec(sym) for sym in SYMBOLS}

    all_rows: list[dict] = []
    auc_rows: list[dict] = []

    for tf_name, tf_cfg in TIMEFRAMES.items():
        rule = tf_cfg["rule"]
        dfs = {sym: resample_ohlcv(raw_m1[sym], rule) for sym in SYMBOLS}

        for sym in SYMBOLS:
            other_sym = "BTCUSD" if sym == "XAUUSD" else "XAUUSD"
            df = dfs[sym]
            other_df = dfs[other_sym]

            print(f"\n=== [{sym} {tf_name}] bars={len(df):,} ===")
            t_s = time.time()
            feat_df, feat_cols = build_features(df, other_df, specs[sym]["point"], sym)

            atr14 = feat_df["_atr14"].to_numpy(dtype=np.float64)
            spread_px = feat_df["_spread_px"].to_numpy(dtype=np.float64)
            net_r_l, net_r_s, exit_idx = compute_triple_barrier_outcomes(
                df,
                atr14,
                spread_px,
                sl_mult=tf_cfg["sl_atr"],
                tp_mult=tf_cfg["tp_atr"],
                max_hold=tf_cfg["max_hold"],
            )
            print(f"  [prep] features+barriers in {time.time() - t_s:.1f}s")

            dt = df["dt"]
            X_raw = feat_df[feat_cols].to_numpy(dtype=np.float32)
            valid_mask = (
                np.all(np.isfinite(X_raw), axis=1)
                & (feat_df["_spread_ok"].to_numpy() == 1)
                & (feat_df["_session_ok"].to_numpy() == 1)
                & np.isfinite(net_r_l)
                & np.isfinite(net_r_s)
            )
            # Ensure sequence window has finite rows
            seq_len = tf_cfg["seq_len"]
            valid_mask[: seq_len + 100] = False

            # Replace any remaining nan in X_raw (only before index 100) with 0 for scaler
            X_clean = np.nan_to_num(X_raw, nan=0.0, posinf=0.0, neginf=0.0)

            is_tr_mask = valid_mask & (dt < IS_VAL_START).to_numpy()
            is_va_mask = valid_mask & (dt >= IS_VAL_START).to_numpy() & (dt < VALID_START).to_numpy()
            val_mask = valid_mask & (dt >= VALID_START).to_numpy() & (dt < HOLDOUT_START).to_numpy()
            ho_mask = valid_mask & (dt >= HOLDOUT_START).to_numpy()

            tr_idx = np.where(is_tr_mask)[0]
            if len(tr_idx) > max_m1_train:
                tr_idx = tr_idx[-max_m1_train:]
            va_idx = np.where(is_va_mask)[0]
            val_idx = np.where(val_mask)[0]
            ho_idx = np.where(ho_mask)[0]
            eval_idx = np.concatenate([val_idx, ho_idx])
            n_val = len(val_idx)

            # Fit scaler ONLY on IS_TRAIN
            scaler = RobustScaler()
            scaler.fit(X_clean[tr_idx])
            X_scaled = np.clip(scaler.transform(X_clean), -8.0, 8.0).astype(np.float32)

            for direction, net_r in [("Long", net_r_l), ("Short", net_r_s)]:
                y_all = (net_r > 0.0).astype(np.float32)
                y_tr = y_all[tr_idx]
                y_va = y_all[va_idx]
                y_val = y_all[val_idx]
                y_ho = y_all[ho_idx]

                # 1. LightGBM
                lgbm = lgb.LGBMClassifier(
                    n_estimators=800,
                    learning_rate=0.03,
                    num_leaves=31,
                    max_depth=5,
                    min_child_samples=100,
                    subsample=0.8,
                    subsample_freq=1,
                    colsample_bytree=0.8,
                    reg_alpha=1.0,
                    reg_lambda=5.0,
                    n_jobs=-1,
                    random_state=42,
                    verbose=-1,
                )
                lgbm.fit(
                    X_clean[tr_idx],
                    y_tr,
                    eval_X=X_clean[va_idx],
                    eval_y=y_va,
                    callbacks=[lgb.early_stopping(50, verbose=False)],
                )
                p_lgb_eval = lgbm.predict_proba(X_clean[eval_idx])[:, 1]

                # 2. XGBoost
                xgb_clf = xgb.XGBClassifier(
                    n_estimators=800,
                    learning_rate=0.03,
                    max_depth=5,
                    subsample=0.8,
                    colsample_bytree=0.8,
                    reg_alpha=1.0,
                    reg_lambda=5.0,
                    tree_method="hist",
                    eval_metric="auc",
                    early_stopping_rounds=50,
                    n_jobs=-1,
                    random_state=42,
                )
                xgb_clf.fit(
                    X_clean[tr_idx],
                    y_tr,
                    eval_set=[(X_clean[va_idx], y_va)],
                    verbose=False,
                )
                p_xgb_eval = xgb_clf.predict_proba(X_clean[eval_idx])[:, 1]
                p_gbdt_eval = 0.5 * p_lgb_eval + 0.5 * p_xgb_eval

                # 3. PyTorch Multi-Scale TCN + BiGRU + Attention
                p_dl_eval, best_dl_state = train_dl_model(
                    X_scaled,
                    tr_idx,
                    y_tr,
                    va_idx,
                    y_va,
                    eval_idx,
                    seq_len=seq_len,
                    device=device,
                    epochs=10 if tf_name == "M1" else 14,
                    batch_size=512,
                )
                p_hyb_eval = 0.5 * p_dl_eval + 0.5 * p_gbdt_eval

                model_preds = {
                    "LightGBM": p_lgb_eval,
                    "XGBoost": p_xgb_eval,
                    "GBDT_Ens": p_gbdt_eval,
                    "DL_TCN_BiGRU": p_dl_eval,
                    "Hybrid_DL_GBDT": p_hyb_eval,
                }

                for mname, p_eval in model_preds.items():
                    p_val = p_eval[:n_val]
                    p_ho = p_eval[n_val:]
                    val_auc = roc_auc_score(y_val, p_val) if len(np.unique(y_val)) > 1 else 0.5
                    ho_auc = roc_auc_score(y_ho, p_ho) if len(np.unique(y_ho)) > 1 else 0.5
                    auc_rows.append(
                        {
                            "symbol": sym,
                            "tf": tf_name,
                            "dir": direction,
                            "model": mname,
                            "n_tr": len(tr_idx),
                            "n_val": len(val_idx),
                            "n_ho": len(ho_idx),
                            "val_auc": val_auc,
                            "ho_auc": ho_auc,
                        }
                    )
                    print(f"  {direction:5s} | {mname:15s} | VAL AUC={val_auc:.4f} | HO AUC={ho_auc:.4f}")

                    for thr in (0.45, 0.50, 0.55, 0.60, 0.65):
                        st_val = simulate_non_overlapping(val_idx, p_val, net_r, exit_idx, thr)
                        st_ho = simulate_non_overlapping(ho_idx, p_ho, net_r, exit_idx, thr)
                        all_rows.append(
                            {
                                "symbol": sym,
                                "tf": tf_name,
                                "dir": direction,
                                "model": mname,
                                "thr": thr,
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

                # Save artifacts for best model inspection / reuse
                tag = f"{sym}_{tf_name}_{direction}"
                lgbm.booster_.save_model(str(MODELS_DIR / f"{tag}_lgb.txt"))
                xgb_clf.save_model(str(MODELS_DIR / f"{tag}_xgb.json"))
                torch.save(best_dl_state, MODELS_DIR / f"{tag}_tcn_bigru.pt")

    res_df = pd.DataFrame(all_rows)
    elig = res_df[res_df["val_n"] >= 50].copy()
    elig["q_val"] = bh_fdr(elig["val_p"].tolist())

    # Write markdown report
    elapsed = time.time() - t0
    lines: list[str] = [
        "# XAUUSD & BTCUSD (M1 / M5 / M15) ML + Deep Learning Lab Report",
        "",
        f"- **Device**: `{device}` | **Runtime**: `{elapsed:.1f}s`",
        "- **Symbols**: `XAUUSD`, `BTCUSD` (`#BTCUSD`)",
        "- **Timeframes**: `M1` (`MaxHold=24`), `M5` (`MaxHold=18`), `M15` (`MaxHold=16`)",
        "- **Triple-Barrier**: `SL = 1.5 * ATR14`, `TP = 3.0 * ATR14` (conservative SL-first, entry `open[t+1]`, net spread + 15% slippage)",
        "- **Strict Splits**: `IS_TRAIN (< 2023-07-01)` | `IS_VAL (2023-07..2023-12)` | `VALID (2024-01..2025-06)` | `HOLDOUT (>= 2025-07)`",
        "- **Models**: `LightGBM`, `XGBoost`, `GBDT_Ens`, `DL_TCN_BiGRU` (Multi-Scale TCN + 2L BiGRU + Attention, `seq_len=48`), `Hybrid_DL_GBDT`",
        "",
        "## 1. Out-of-Sample AUC Summary",
        "",
        "| Symbol | TF | Dir | Model | N_Train | N_VALID | N_HOLDOUT | VAL AUC | HO AUC |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in auc_rows:
        lines.append(
            f"| {r['symbol']} | {r['tf']} | {r['dir']} | {r['model']} | {r['n_tr']:,} | {r['n_val']:,} | {r['n_ho']:,} | {r['val_auc']:.4f} | {r['ho_auc']:.4f} |"
        )

    surv = elig[(elig["q_val"] < 0.10) & (elig["val_expr"] > 0)].sort_values("val_t", ascending=False)
    ho_pass = surv[surv["ho_expr"] > 0]
    lines.extend(
        [
            "",
            "## 2. BH-FDR Survivors (`VALID N >= 50`, `q < 0.10`, `VAL ExpR > 0`)",
            "",
            f"- **Total Eligible Configs**: `{len(elig)}`",
            f"- **BH-FDR Survivors (`q < 0.10`)**: `{len(surv)}`",
            f"- **Survivors Positive in HOLDOUT**: `{len(ho_pass)}`",
            "",
            "| Symbol | TF | Dir | Model | Thr | q_VAL | VAL (N / WR / PF / ExpR / t) | HOLDOUT (N / WR / PF / ExpR / t / DD_R) |",
            "|---|---|---|---|---:|---:|---|---|",
        ]
    )
    if len(surv) == 0:
        lines.append("| *None* | - | - | - | - | - | - | - |")
    else:
        for _, r in surv.head(25).iterrows():
            lines.append(
                f"| {r['symbol']} | {r['tf']} | {r['dir']} | {r['model']} | {r['thr']:.2f} | {r['q_val']:.4f} | "
                f"{int(r['val_n'])} / {r['val_wr']*100:.1f}% / {r['val_pf']:.2f} / {r['val_expr']:+.3f}R / {r['val_t']:+.2f} | "
                f"{int(r['ho_n'])} / {r['ho_wr']*100:.1f}% / {r['ho_pf']:.2f} / {r['ho_expr']:+.3f}R / {r['ho_t']:+.2f} / {r['ho_dd']:.1f}R |"
            )

    top15 = elig.sort_values("val_t", ascending=False).head(15)
    lines.extend(
        [
            "",
            "## 3. Top 15 Configs by VALID t-stat (`N >= 50`)",
            "",
            "| Symbol | TF | Dir | Model | Thr | q_VAL | VAL (N / WR / PF / ExpR / t) | HOLDOUT (N / WR / PF / ExpR / t / DD_R) |",
            "|---|---|---|---|---:|---:|---|---|",
        ]
    )
    for _, r in top15.iterrows():
        lines.append(
            f"| {r['symbol']} | {r['tf']} | {r['dir']} | {r['model']} | {r['thr']:.2f} | {r['q_val']:.4f} | "
            f"{int(r['val_n'])} / {r['val_wr']*100:.1f}% / {r['val_pf']:.2f} / {r['val_expr']:+.3f}R / {r['val_t']:+.2f} | "
            f"{int(r['ho_n'])} / {r['ho_wr']*100:.1f}% / {r['ho_pf']:.2f} / {r['ho_expr']:+.3f}R / {r['ho_t']:+.2f} / {r['ho_dd']:.1f}R |"
        )

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nReport saved to {REPORT_PATH} in {elapsed:.1f}s")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-m1-train", type=int, default=250_000)
    args = parser.parse_args()
    run_experiment(max_m1_train=args.max_m1_train)


if __name__ == "__main__":
    main()
