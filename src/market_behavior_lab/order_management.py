"""Model 2: Separate ML/DL Order Management Engine (SL, TP, Break-Even, Trailing Stop).

Predicts forward Maximum Adverse Excursion (MAE) and Maximum Favorable Excursion (MFE)
in ATR14 units using an ensemble of LightGBM Regressor + PyTorch Residual MLP (MPS/CPU),
then derives dynamic SL, TP, Break-Even trigger/lock, and Trailing Stop parameters.
"""

from __future__ import annotations

from dataclasses import dataclass

import lightgbm as lgb
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.preprocessing import RobustScaler

from market_behavior_lab.next_candle import build_next_candle_features, get_device


@dataclass
class OrderPlan:
    sl_atr_mult: float
    tp_atr_mult: float
    be_trigger_atr: float
    be_lock_atr: float
    trail_atr_mult: float
    pred_mae_atr: float
    pred_mfe_atr: float


class ExcursionMLP(nn.Module):
    """Residual MLP predicting (MAE_atr, MFE_atr) from causal market-state features."""

    def __init__(self, n_features: int, hidden: int = 128, dropout: float = 0.2):
        super().__init__()
        self.in_layer = nn.Sequential(
            nn.Linear(n_features, hidden),
            nn.LayerNorm(hidden),
            nn.GELU(),
        )
        self.block1 = nn.Sequential(
            nn.Linear(hidden, hidden),
            nn.LayerNorm(hidden),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden, hidden),
        )
        self.block2 = nn.Sequential(
            nn.Linear(hidden, hidden),
            nn.LayerNorm(hidden),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden, hidden),
        )
        self.head = nn.Sequential(
            nn.GELU(),
            nn.Linear(hidden, 2),
            nn.Softplus(),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = self.in_layer(x)
        h = h + self.block1(h)
        h = h + self.block2(h)
        return self.head(h)


def compute_forward_excursions(
    df: pd.DataFrame,
    atr14: np.ndarray,
    horizon: int = 16,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute causal-aligned forward MAE and MFE (in ATR14) for Long and Short."""
    n = len(df)
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    low_arr = df["low"].to_numpy(dtype=np.float64)

    mae_l = np.full(n, np.nan, dtype=np.float32)
    mfe_l = np.full(n, np.nan, dtype=np.float32)
    mae_s = np.full(n, np.nan, dtype=np.float32)
    mfe_s = np.full(n, np.nan, dtype=np.float32)

    m = n - horizon - 2
    if m <= 100:
        return mae_l, mfe_l, mae_s, mfe_s

    h_win = np.lib.stride_tricks.sliding_window_view(h[1 : m + horizon], horizon)
    l_win = np.lib.stride_tricks.sliding_window_view(low_arr[1 : m + horizon], horizon)

    atr = atr14[:m]
    valid = np.isfinite(atr) & (atr > 0.0)
    valid[:100] = False
    safe_atr = np.where(valid, atr, 1.0)

    entry = o[1 : m + 1]
    max_h = np.max(h_win, axis=1)
    min_l = np.min(l_win, axis=1)

    idx = np.arange(m)[valid]
    mae_l[idx] = np.clip((entry[valid] - min_l[valid]) / safe_atr[valid], 0.0, 8.0).astype(
        np.float32
    )
    mfe_l[idx] = np.clip((max_h[valid] - entry[valid]) / safe_atr[valid], 0.0, 10.0).astype(
        np.float32
    )
    mae_s[idx] = np.clip((max_h[valid] - entry[valid]) / safe_atr[valid], 0.0, 8.0).astype(
        np.float32
    )
    mfe_s[idx] = np.clip((entry[valid] - min_l[valid]) / safe_atr[valid], 0.0, 10.0).astype(
        np.float32
    )
    return mae_l, mfe_l, mae_s, mfe_s


class OrderManagementEngine:
    """Separate ML+DL engine predicting dynamic SL, TP, Break-Even, and Trailing Stop."""

    def __init__(self, device: torch.device | None = None):
        self.device = device or get_device()
        self.scaler: RobustScaler | None = None
        self.lgb_mae_l: lgb.LGBMRegressor | None = None
        self.lgb_mfe_l: lgb.LGBMRegressor | None = None
        self.lgb_mae_s: lgb.LGBMRegressor | None = None
        self.lgb_mfe_s: lgb.LGBMRegressor | None = None
        self.dl_long: ExcursionMLP | None = None
        self.dl_short: ExcursionMLP | None = None
        self.feature_cols: list[str] = []

    def _fit_side(
        self,
        X_clean: np.ndarray,
        X_scaled: np.ndarray,
        y_mae: np.ndarray,
        y_mfe: np.ndarray,
        tr_idx: np.ndarray,
        va_idx: np.ndarray,
        epochs: int,
        seed: int,
    ) -> tuple[lgb.LGBMRegressor, lgb.LGBMRegressor, ExcursionMLP]:
        reg_mae = lgb.LGBMRegressor(
            n_estimators=400,
            learning_rate=0.03,
            num_leaves=31,
            max_depth=5,
            min_child_samples=60,
            subsample=0.8,
            colsample_bytree=0.8,
            n_jobs=1,
            random_state=seed,
            verbose=-1,
        )
        reg_mae.fit(
            X_clean[tr_idx],
            y_mae[tr_idx],
            eval_X=X_clean[va_idx],
            eval_y=y_mae[va_idx],
            callbacks=[lgb.early_stopping(30, verbose=False)],
        )

        reg_mfe = lgb.LGBMRegressor(
            n_estimators=400,
            learning_rate=0.03,
            num_leaves=31,
            max_depth=5,
            min_child_samples=60,
            subsample=0.8,
            colsample_bytree=0.8,
            n_jobs=1,
            random_state=seed + 1,
            verbose=-1,
        )
        reg_mfe.fit(
            X_clean[tr_idx],
            y_mfe[tr_idx],
            eval_X=X_clean[va_idx],
            eval_y=y_mfe[va_idx],
            callbacks=[lgb.early_stopping(30, verbose=False)],
        )

        torch.manual_seed(seed)
        model = ExcursionMLP(X_clean.shape[1], hidden=128, dropout=0.2).to(self.device)
        opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-3)
        loss_fn = nn.HuberLoss(delta=1.0)
        y_tr = np.stack([y_mae[tr_idx], y_mfe[tr_idx]], axis=1).astype(np.float32)
        y_va = np.stack([y_mae[va_idx], y_mfe[va_idx]], axis=1).astype(np.float32)

        rng = np.random.default_rng(seed)
        batch_size = 1024
        best_loss = float("inf")
        best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        x_va_t = torch.from_numpy(X_scaled[va_idx]).to(self.device)
        y_va_t = torch.from_numpy(y_va).to(self.device)

        for _ in range(epochs):
            model.train()
            order = rng.permutation(len(tr_idx))
            for s in range(0, len(tr_idx), batch_size):
                sl = order[s : s + batch_size]
                bx = torch.from_numpy(X_scaled[tr_idx[sl]]).to(self.device)
                by = torch.from_numpy(y_tr[sl]).to(self.device)
                opt.zero_grad(set_to_none=True)
                loss = loss_fn(model(bx), by)
                loss.backward()
                opt.step()

            model.eval()
            with torch.no_grad():
                vloss = float(loss_fn(model(x_va_t), y_va_t).item())
            if vloss < best_loss:
                best_loss = vloss
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

        model.load_state_dict({k: v.to(self.device) for k, v in best_state.items()})
        model.eval()
        return reg_mae, reg_mfe, model

    def fit(
        self,
        df: pd.DataFrame,
        other_df: pd.DataFrame,
        point: float,
        symbol: str,
        horizon: int = 16,
        epochs: int = 10,
        seed: int = 101,
    ) -> None:
        feat_df, feat_cols = build_next_candle_features(df, other_df, point, symbol)
        self.feature_cols = feat_cols
        atr14 = feat_df["_atr14"].to_numpy(dtype=np.float64)
        mae_l, mfe_l, mae_s, mfe_s = compute_forward_excursions(df, atr14, horizon=horizon)

        raw = feat_df[feat_cols].to_numpy(dtype=np.float32)
        X_clean = np.nan_to_num(raw, nan=0.0, posinf=0.0, neginf=0.0)
        valid = (
            np.all(np.isfinite(raw), axis=1)
            & np.isfinite(mae_l)
            & np.isfinite(mfe_l)
            & np.isfinite(mae_s)
            & np.isfinite(mfe_s)
        )
        valid[:400] = False
        idx = np.where(valid)[0]
        if len(idx) > 120_000:
            idx = idx[-120_000:]
        split = int(len(idx) * 0.85)
        tr_idx, va_idx = idx[:split], idx[split:]

        self.scaler = RobustScaler()
        self.scaler.fit(X_clean[tr_idx])
        X_scaled = np.clip(self.scaler.transform(X_clean), -8.0, 8.0).astype(np.float32)

        self.lgb_mae_l, self.lgb_mfe_l, self.dl_long = self._fit_side(
            X_clean, X_scaled, mae_l, mfe_l, tr_idx, va_idx, epochs, seed
        )
        self.lgb_mae_s, self.lgb_mfe_s, self.dl_short = self._fit_side(
            X_clean, X_scaled, mae_s, mfe_s, tr_idx, va_idx, epochs, seed + 10
        )

    def predict_plan(
        self,
        df: pd.DataFrame,
        other_df: pd.DataFrame,
        symbol: str,
        point: float,
        direction: str,
    ) -> OrderPlan:
        if self.scaler is None or self.dl_long is None or self.dl_short is None:
            raise RuntimeError("OrderManagementEngine must be fitted first")
        feat_df, _ = build_next_candle_features(df, other_df, point, symbol)
        x_last = np.nan_to_num(
            feat_df[self.feature_cols].iloc[-1:].to_numpy(dtype=np.float32),
            nan=0.0,
            posinf=0.0,
            neginf=0.0,
        )
        x_sc = np.clip(self.scaler.transform(x_last), -8.0, 8.0).astype(np.float32)

        is_long = direction == "UP"
        reg_mae = self.lgb_mae_l if is_long else self.lgb_mae_s
        reg_mfe = self.lgb_mfe_l if is_long else self.lgb_mfe_s
        dl_net = self.dl_long if is_long else self.dl_short
        assert reg_mae is not None and reg_mfe is not None

        lgb_mae = float(reg_mae.predict(x_last)[0])
        lgb_mfe = float(reg_mfe.predict(x_last)[0])
        with torch.no_grad():
            dl_out = dl_net(torch.from_numpy(x_sc).to(self.device)).cpu().numpy()[0]
        pred_mae = 0.5 * lgb_mae + 0.5 * float(dl_out[0])
        pred_mfe = 0.5 * lgb_mfe + 0.5 * float(dl_out[1])

        sl_mult = float(np.clip(1.15 * pred_mae, 1.0, 2.5))
        tp_mult = float(np.clip(max(1.15 * pred_mfe, 1.8 * sl_mult), 2.0, 4.5))
        be_trig = float(np.clip(0.50 * tp_mult, 0.8, 1.5))
        be_lock = 0.10
        trail_mult = float(np.clip(0.85 * sl_mult, 0.9, 2.0))

        return OrderPlan(
            sl_atr_mult=round(sl_mult, 2),
            tp_atr_mult=round(tp_mult, 2),
            be_trigger_atr=round(be_trig, 2),
            be_lock_atr=be_lock,
            trail_atr_mult=round(trail_mult, 2),
            pred_mae_atr=round(pred_mae, 3),
            pred_mfe_atr=round(pred_mfe, 3),
        )


def compute_trailing_sl(
    is_buy: bool,
    entry_price: float,
    cur_sl: float,
    bid: float,
    ask: float,
    atr: float,
    plan: OrderPlan,
    point: float,
) -> float | None:
    """Compute updated SL for Break-Even and Trailing Stop (monotonic only)."""
    if atr <= 0.0:
        return None
    min_step = max(point * 10.0, 0.05 * atr)
    new_sl = cur_sl

    if is_buy:
        profit = bid - entry_price
        if profit >= plan.be_trigger_atr * atr:
            be_sl = entry_price + plan.be_lock_atr * atr
            if new_sl <= 0.0 or be_sl > new_sl + min_step:
                new_sl = be_sl
            trail_sl = bid - plan.trail_atr_mult * atr
            if new_sl <= 0.0 or trail_sl > new_sl + min_step:
                new_sl = trail_sl
        if new_sl > 0.0 and (cur_sl <= 0.0 or new_sl > cur_sl + min_step) and new_sl < bid:
            return new_sl
        return None

    profit = entry_price - ask
    if profit >= plan.be_trigger_atr * atr:
        be_sl = entry_price - plan.be_lock_atr * atr
        if new_sl <= 0.0 or be_sl < new_sl - min_step:
            new_sl = be_sl
        trail_sl = ask + plan.trail_atr_mult * atr
        if new_sl <= 0.0 or trail_sl < new_sl - min_step:
            new_sl = trail_sl
    if new_sl > 0.0 and (cur_sl <= 0.0 or new_sl < cur_sl - min_step) and new_sl > ask:
        return new_sl
    return None
