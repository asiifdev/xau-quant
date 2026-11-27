"""Next-candle prediction engine for XAUUSD and BTCUSD (M1 / M5 / M15 / H1).

Provides:
- Causal multi-scale, microstructure, cross-asset, and HTF feature builder
- MultiScaleTCNBiGRU (PyTorch MPS/CPU) + LightGBM + XGBoost ensemble
- Walk-forward OOS evaluation for next-candle direction & net return
- Live `predict_next_candle()` inference API
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
import polars as pl
import torch
import torch.nn as nn
import xgboost as xgb
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import RobustScaler


def get_device() -> torch.device:
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def build_next_candle_features(
    df: pd.DataFrame,
    other_df: pd.DataFrame,
    point: float,
    symbol: str,
) -> tuple[pd.DataFrame, list[str]]:
    """Build strictly causal microstructure, cross-asset, and HTF features."""
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    low_arr = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64)
    spr_px = df["spread"].to_numpy(dtype=np.float64) * point

    s_close = pd.Series(c)
    s_high = pd.Series(h)
    s_low = pd.Series(low_arr)
    s_vol = pd.Series(v)
    s_spr = pd.Series(spr_px)

    prev_c = s_close.shift(1)
    tr = pd.concat(
        [s_high - s_low, (s_high - prev_c).abs(), (s_low - prev_c).abs()],
        axis=1,
    ).max(axis=1)
    atr14 = tr.rolling(14, min_periods=14).mean()
    atr6 = tr.rolling(6, min_periods=6).mean()
    atr24 = tr.rolling(24, min_periods=24).mean()
    atr96 = tr.rolling(96, min_periods=96).mean()

    eps = 1e-12
    feat = pd.DataFrame(index=df.index)

    log_c = np.log(np.maximum(c, eps))
    s_log_c = pd.Series(log_c)
    for k in (1, 2, 3, 5, 10, 20, 40):
        feat[f"ret_{k}_atr"] = (s_close - s_close.shift(k)) / (atr14 + eps)
        feat[f"logret_{k}"] = s_log_c.diff(k)

    bar_rng = s_high - s_low
    feat["body_atr"] = (s_close - pd.Series(o)) / (atr14 + eps)
    feat["abs_body_atr"] = feat["body_atr"].abs()
    feat["range_atr"] = bar_rng / (atr14 + eps)
    feat["upper_wick_atr"] = (s_high - np.maximum(o, c)) / (atr14 + eps)
    feat["lower_wick_atr"] = (np.minimum(o, c) - s_low) / (atr14 + eps)
    feat["clv"] = (2.0 * s_close - s_high - s_low) / (bar_rng + eps)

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
    feat["parkinson_20"] = np.sqrt(
        (hl_log**2).rolling(20, min_periods=20).mean() / (4.0 * math.log(2.0))
    )

    v_mean20 = s_vol.rolling(20, min_periods=20).mean()
    v_std20 = s_vol.rolling(20, min_periods=20).std()
    feat["vol_z20"] = (s_vol - v_mean20) / (v_std20 + eps)
    feat["vol_ratio_5_30"] = s_vol.rolling(5, min_periods=5).mean() / (
        s_vol.rolling(30, min_periods=30).mean() + eps
    )

    spr_med = pd.Series(
        pl.Series(spr_px).rolling_median(window_size=500, min_samples=50).to_numpy()
    ).shift(1)
    spr_std = s_spr.rolling(500, min_periods=50).std().shift(1)
    feat["spread_ratio"] = s_spr / (spr_med + eps)
    feat["spread_z"] = (s_spr - spr_med) / (spr_std + eps)
    feat["spread_atr"] = s_spr / (atr14 + eps)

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

    # Causal HTF trend/channel context
    ema_h1 = s_close.ewm(span=84, adjust=False).mean()
    ema_h4 = s_close.ewm(span=336, adjust=False).mean()
    feat["htf_close_ema_h1"] = (s_close - ema_h1) / (atr14 + eps)
    feat["htf_close_ema_h4"] = (s_close - ema_h4) / (atr14 + eps)
    feat["htf_ema_slope_h1"] = (ema_h1 - ema_h1.shift(4)) / (atr14 + eps)
    feat["htf_ema_slope_h4"] = (ema_h4 - ema_h4.shift(16)) / (atr14 + eps)
    hi192 = s_high.rolling(192, min_periods=192).max()
    lo192 = s_low.rolling(192, min_periods=192).min()
    feat["htf_donch_48h"] = (s_close - lo192) / (hi192 - lo192 + eps)

    # Cross-asset features
    other_sub = other_df[["dt", "close"]].rename(columns={"close": "o_close"}).sort_values("dt")
    merged = pd.merge_asof(df[["dt"]], other_sub, on="dt", direction="backward")
    o_log = np.log(np.maximum(merged["o_close"], eps))
    o_r1 = o_log.diff(1)
    feat["other_ret_1"] = o_r1
    feat["other_ret_5"] = o_log.diff(5)
    feat["other_ret_20"] = o_log.diff(20)
    o_rv10 = o_r1.rolling(10, min_periods=10).std()
    o_rv60 = o_r1.rolling(60, min_periods=60).std()
    feat["other_rv_ratio"] = o_rv10 / (o_rv60 + eps)
    feat["cross_corr_30"] = r1.rolling(30, min_periods=30).corr(o_r1)

    # Cyclical time
    hours = (
        df["dt"].dt.hour.to_numpy(dtype=np.float64)
        + df["dt"].dt.minute.to_numpy(dtype=np.float64) / 60.0
    )
    dow = df["dt"].dt.day_of_week.to_numpy(dtype=np.float64)
    feat["hour_sin"] = np.sin(2.0 * np.pi * hours / 24.0)
    feat["hour_cos"] = np.cos(2.0 * np.pi * hours / 24.0)
    feat["dow_sin"] = np.sin(2.0 * np.pi * dow / 7.0)
    feat["dow_cos"] = np.cos(2.0 * np.pi * dow / 7.0)

    feat["_atr14"] = atr14
    feat["_spread_px"] = spr_px
    feat["_spread_ok"] = (s_spr <= 1.25 * spr_med.fillna(s_spr * 2.0)).astype(np.int8)
    if symbol == "XAUUSD":
        hr = df["dt"].dt.hour
        feat["_session_ok"] = ((hr >= 2) & (hr <= 22)).astype(np.int8)
    else:
        feat["_session_ok"] = 1

    feat_cols = [col for col in feat.columns if not col.startswith("_")]
    return feat, feat_cols


class MultiScaleTCNBiGRU(nn.Module):
    """Multi-scale dilated TCN + 2-layer BiGRU + Temporal Attention for sequence classification."""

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
        z = self.in_proj(x.transpose(1, 2))
        z = z + self.tcn1(z) + self.tcn2(z) + self.tcn4(z)
        z = self.norm(z.transpose(1, 2))
        gru_out, _ = self.gru(z)
        attn_w = torch.softmax(self.attn(gru_out), dim=1)
        ctx = (gru_out * attn_w).sum(dim=1)
        last = gru_out[:, -1, :]
        return self.head(torch.cat([ctx, last], dim=1)).squeeze(-1)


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
            yield bx, torch.from_numpy(y[sl])
        else:
            yield bx


@dataclass
class NextCandlePrediction:
    symbol: str
    timeframe: str
    prob_up: float
    prob_down: float
    direction: str  # "UP" | "DOWN" | "NEUTRAL"
    confidence: float
    prob_lgb: float
    prob_xgb: float
    prob_dl: float


class NextCandleEngine:
    """Walk-forward ensemble engine predicting next-candle direction (close[t+1] > open[t+1])."""

    def __init__(self, seq_len: int = 48, device: torch.device | None = None):
        self.seq_len = seq_len
        self.device = device or get_device()
        self.scaler: RobustScaler | None = None
        self.lgbm: lgb.LGBMClassifier | None = None
        self.xgb_clf: xgb.XGBClassifier | None = None
        self.dl_model: MultiScaleTCNBiGRU | None = None
        self.feature_cols: list[str] = []

    def fit(
        self,
        X_clean: np.ndarray,
        y_up: np.ndarray,
        tr_idx: np.ndarray,
        va_idx: np.ndarray,
        feature_cols: list[str],
        epochs: int = 10,
        batch_size: int = 1024,
        seed: int = 42,
        n_jobs: int = 1,
    ) -> dict[str, float]:
        self.feature_cols = feature_cols
        self.scaler = RobustScaler()
        self.scaler.fit(X_clean[tr_idx])
        X_scaled = np.clip(self.scaler.transform(X_clean), -8.0, 8.0).astype(np.float32)

        y_tr = y_up[tr_idx]
        y_va = y_up[va_idx]

        self.lgbm = lgb.LGBMClassifier(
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
            n_jobs=n_jobs,
            random_state=seed,
            verbose=-1,
        )
        self.lgbm.fit(
            X_clean[tr_idx],
            y_tr,
            eval_X=X_clean[va_idx],
            eval_y=y_va,
            callbacks=[lgb.early_stopping(40, verbose=False)],
        )

        self.xgb_clf = xgb.XGBClassifier(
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
            n_jobs=n_jobs,
            random_state=seed,
        )
        self.xgb_clf.fit(
            X_clean[tr_idx],
            y_tr,
            eval_set=[(X_clean[va_idx], y_va)],
            verbose=False,
        )

        # PyTorch DL
        torch.manual_seed(seed)
        rng = np.random.default_rng(seed)
        model = MultiScaleTCNBiGRU(X_clean.shape[1], hidden_dim=64, dropout=0.25).to(self.device)
        criterion = nn.BCEWithLogitsLoss()
        optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-3)
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)

        best_auc = -1.0
        best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        bad_epochs = 0

        for _ in range(epochs):
            model.train()
            for bx, by in _iter_seq_batches(
                X_scaled, tr_idx, y_tr, self.seq_len, batch_size, True, rng
            ):
                bx, by = bx.to(self.device), by.to(self.device)
                optimizer.zero_grad(set_to_none=True)
                loss = criterion(model(bx), by)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()
            scheduler.step()

            model.eval()
            va_preds = []
            with torch.no_grad():
                for bx in _iter_seq_batches(
                    X_scaled, va_idx, None, self.seq_len, batch_size * 2, False
                ):
                    va_preds.append(torch.sigmoid(model(bx.to(self.device))).cpu().numpy())
            va_p = np.concatenate(va_preds)
            va_auc = roc_auc_score(y_va, va_p) if len(np.unique(y_va)) > 1 else 0.5
            if va_auc > best_auc + 1e-4:
                best_auc = va_auc
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
                bad_epochs = 0
            else:
                bad_epochs += 1
                if bad_epochs >= 3:
                    break

        model.load_state_dict({k: v.to(self.device) for k, v in best_state.items()})
        model.eval()
        self.dl_model = model

        p_va_lgb, p_va_xgb, p_va_dl, p_va_ens = self.predict_batch(X_clean, va_idx, batch_size * 2)
        has_two = len(np.unique(y_va)) > 1
        return {
            "val_auc_lgb": float(roc_auc_score(y_va, p_va_lgb)) if has_two else 0.5,
            "val_auc_xgb": float(roc_auc_score(y_va, p_va_xgb)) if has_two else 0.5,
            "val_auc_dl": float(roc_auc_score(y_va, p_va_dl)) if has_two else 0.5,
            "val_auc_ens": float(roc_auc_score(y_va, p_va_ens)) if has_two else 0.5,
        }

    def predict_batch(
        self,
        X_clean: np.ndarray,
        indices: np.ndarray,
        batch_size: int = 2048,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        if any(x is None for x in (self.scaler, self.lgbm, self.xgb_clf, self.dl_model)):
            raise RuntimeError("NextCandleEngine must be fitted before predict_batch()")
        X_scaled = np.clip(self.scaler.transform(X_clean), -8.0, 8.0).astype(np.float32)
        p_lgb = self.lgbm.predict_proba(X_clean[indices])[:, 1]
        p_xgb = self.xgb_clf.predict_proba(X_clean[indices])[:, 1]
        preds_dl = []
        self.dl_model.eval()
        with torch.no_grad():
            for bx in _iter_seq_batches(X_scaled, indices, None, self.seq_len, batch_size, False):
                preds_dl.append(torch.sigmoid(self.dl_model(bx.to(self.device))).cpu().numpy())
        p_dl = np.concatenate(preds_dl)
        p_ens = (p_lgb + p_xgb + p_dl) / 3.0
        return p_lgb, p_xgb, p_dl, p_ens

    def predict_latest(
        self,
        df: pd.DataFrame,
        other_df: pd.DataFrame,
        symbol: str,
        timeframe: str,
        point: float,
        min_edge: float = 0.03,
    ) -> NextCandlePrediction:
        feat_df, feat_cols = build_next_candle_features(df, other_df, point, symbol)
        X_raw = feat_df[feat_cols].to_numpy(dtype=np.float32)
        X_clean = np.nan_to_num(X_raw, nan=0.0, posinf=0.0, neginf=0.0)
        last_idx = np.array([len(X_clean) - 1], dtype=np.int64)
        p_lgb, p_xgb, p_dl, p_ens = self.predict_batch(X_clean, last_idx, batch_size=1)
        p_up = float(p_ens[0])
        p_dn = 1.0 - p_up
        conf = abs(p_up - 0.5) * 2.0
        if p_up >= 0.5 + min_edge:
            direction = "UP"
        elif p_up <= 0.5 - min_edge:
            direction = "DOWN"
        else:
            direction = "NEUTRAL"
        return NextCandlePrediction(
            symbol=symbol,
            timeframe=timeframe,
            prob_up=p_up,
            prob_down=p_dn,
            direction=direction,
            confidence=conf,
            prob_lgb=float(p_lgb[0]),
            prob_xgb=float(p_xgb[0]),
            prob_dl=float(p_dl[0]),
        )


def evaluate_next_candle_preds(
    probs_up: np.ndarray,
    next_ret_atr: np.ndarray,
    spread_atr: np.ndarray,
    y_up: np.ndarray,
    conf_thr: float,
) -> dict[str, Any]:
    """Evaluate directional accuracy, gross ATR return, and net ATR return after spread."""
    up_mask = probs_up >= conf_thr
    dn_mask = probs_up <= (1.0 - conf_thr)
    mask = up_mask | dn_mask
    n = int(np.sum(mask))
    if n == 0:
        return {"n": 0, "acc": 0.0, "gross_atr": 0.0, "net_atr": 0.0}
    pred_dir = np.where(up_mask[mask], 1.0, -1.0)
    true_up = y_up[mask] == 1.0
    acc = float(np.mean((pred_dir > 0) == true_up))
    gross = pred_dir * next_ret_atr[mask]
    net = gross - spread_atr[mask] * 1.15
    return {
        "n": n,
        "acc": acc,
        "gross_atr": float(np.mean(gross)),
        "net_atr": float(np.mean(net)),
    }
