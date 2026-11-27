from __future__ import annotations

import numpy as np
import pandas as pd
import torch

from market_behavior_lab.next_candle import (
    NextCandleEngine,
    build_next_candle_features,
    evaluate_next_candle_preds,
)


def _make_synth_df(n: int = 800, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dt = pd.date_range("2025-01-01", periods=n, freq="15min", tz="UTC")
    close = 2000.0 + np.cumsum(rng.normal(0.0, 1.5, size=n))
    open_ = np.roll(close, 1)
    open_[0] = close[0]
    high = np.maximum(open_, close) + np.abs(rng.normal(0.5, 0.5, size=n))
    low = np.minimum(open_, close) - np.abs(rng.normal(0.5, 0.5, size=n))
    vol = rng.integers(50, 500, size=n)
    spread = rng.integers(25, 45, size=n)
    return pd.DataFrame(
        {
            "dt": dt,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "tick_volume": vol,
            "spread": spread,
        }
    )


def test_next_candle_engine_fit_and_predict() -> None:
    df = _make_synth_df(900, seed=7)
    other = _make_synth_df(900, seed=13)
    feat_df, feat_cols = build_next_candle_features(df, other, point=0.01, symbol="XAUUSD")
    assert len(feat_cols) == 52

    X_raw = feat_df[feat_cols].to_numpy(dtype=np.float32)
    X_clean = np.nan_to_num(X_raw, nan=0.0, posinf=0.0, neginf=0.0)
    next_c = df["close"].shift(-1).fillna(df["close"])
    next_o = df["open"].shift(-1).fillna(df["open"])
    y_up = (next_c > next_o).to_numpy(dtype=np.float32)

    tr_idx = np.arange(400, 700, dtype=np.int64)
    va_idx = np.arange(700, 820, dtype=np.int64)
    te_idx = np.arange(820, 895, dtype=np.int64)

    engine = NextCandleEngine(seq_len=16, device=torch.device("cpu"))
    metrics = engine.fit(
        X_clean, y_up, tr_idx, va_idx, feat_cols, epochs=2, batch_size=64, n_jobs=1
    )
    assert "val_auc_ens" in metrics

    p_lgb, p_xgb, p_dl, p_ens = engine.predict_batch(X_clean, te_idx)
    assert p_ens.shape == (len(te_idx),)
    assert np.all((p_ens >= 0.0) & (p_ens <= 1.0))

    pred = engine.predict_latest(df, other, symbol="XAUUSD", timeframe="M15", point=0.01)
    assert pred.direction in {"UP", "DOWN", "NEUTRAL"}
    assert 0.0 <= pred.prob_up <= 1.0

    ev = evaluate_next_candle_preds(
        p_ens,
        np.full(len(te_idx), 0.2),
        np.full(len(te_idx), 0.05),
        y_up[te_idx],
        conf_thr=0.50,
    )
    assert ev["n"] == len(te_idx)
