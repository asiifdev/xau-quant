#!/usr/bin/env python3
"""M5 Aggressive Limit-Order Scalp ML Experiment (Top 5 Liquid Pairs).

Tests whether ML (HistGradientBoostingClassifier & LogisticRegression) can predict
profitable Aggressive Limit-Order Scalps on M5 (resampled from M1) for:
  XAUUSD, EURUSD, USDJPY, GER40, USA100

Strict zero-lookahead rules:
  - Resample data/*_M1.csv to M5 (label="left", closed="left").
  - Active hours: 09:00..21:00 server time (9 <= hour < 21).
  - Causal Adaptive Rolling SpreadGate:
      entry_spread <= 1.25 * rolling_20d_med_spread_shifted_1 + 1e-9
  - Splits:
      IS      <  2024-01-01
      VALID   2024-01-01 .. 2025-06-30
      HOLDOUT >= 2025-07-01
  - Limit-Order Label & Execution:
      Long  = Limit at open[t+1] - 0.25 * ATR14[t], valid [t+1, t+2]
      Short = Limit at open[t+1] + 0.25 * ATR14[t], valid [t+1, t+2]
      Triple-barrier upon fill: SL = 1.2 * ATR14[t], TP = 1.2 * ATR14[t],
      MaxHold = 6 M5 bars (30 min), conservative SL-first.
  - Separate Long & Short classifiers trained on IS using 13 causal features.
  - VALID calibration: sweep thresholds [0.52, 0.55, 0.58, 0.62], require
    N_filled >= 100, non-overlapping trades, Net_Limit_Tight (0.10 * spread_px)
    and Net_Limit_CFD (0.25 * spread_px), BH-FDR (q < 0.10), then evaluate
    passing models once on HOLDOUT.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
LAB_DIR = Path(__file__).resolve().parent
REPORT_PATH = LAB_DIR / "report_limit_ml.md"

SYMBOLS = ["XAUUSD", "EURUSD", "USDJPY", "GER40", "USA100"]

IS_END = np.datetime64("2024-01-01T00:00:00")
VALID_END = np.datetime64("2025-07-01T00:00:00")

BAR_SEC = 300
MAX_GAP_SEC = 300
ATR_PERIOD = 14
ROLL_SPREAD_WINDOW = "20D"
ROLL_SPREAD_MULT = 1.25
SPREAD_EPS = 1e-9

LIMIT_PULLBACK_ATR = 0.25
LIMIT_VALID_BARS = 2  # [t+1, t+2]
SL_MULT = 1.2
TP_MULT = 1.2
MAX_HOLD = 6

THRESHOLDS = [0.52, 0.55, 0.58, 0.62]
MIN_VALID_FILLED = 100
FDR_Q = 0.10
RANDOM_STATE = 42

COST_TIERS = {
    "Net_Limit_Tight": 0.10,
    "Net_Limit_CFD": 0.25,
}

FEATURE_COLS = [
    "ret_1",
    "ret_3",
    "ret_6",
    "body_atr",
    "upper_wick_atr",
    "lower_wick_atr",
    "ema9_21_diff_atr",
    "rsi5",
    "zscore20",
    "atr_ratio_6_24",
    "spread_ratio",
    "hour_sin",
    "hour_cos",
]


@dataclass
class SymbolM5:
    symbol: str
    point: float
    is_med_spread_px: float
    dt: np.ndarray
    ts_sec: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    spread_px: np.ndarray
    roll_med_spread_px: np.ndarray
    spread_ok: np.ndarray
    active_mask: np.ndarray
    atr14: np.ndarray
    features: np.ndarray


def _compute_rsi(close: pd.Series, period: int = 5) -> np.ndarray:
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    rs = avg_gain / (avg_loss + 1e-12)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return rsi.to_numpy(dtype=np.float64)


def load_symbol_m5(sym: str) -> SymbolM5:
    """Load M1 + spec CSV, resample strictly to M5, compute causal features & SpreadGate."""
    sp = pd.read_csv(DATA_DIR / f"{sym}_spec.csv").set_index("key")["value"]
    point = float(sp["point"])

    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "spread"],
    )
    df = df.drop_duplicates("time").sort_values("time").reset_index(drop=True)
    df["dt"] = pd.to_datetime(df["time"], unit="s")
    df = df.set_index("dt")

    m5 = (
        df.resample("5min", label="left", closed="left")
        .agg(
            {
                "open": "first",
                "high": "max",
                "low": "min",
                "close": "last",
                "spread": "first",
            }
        )
        .dropna()
    )
    m5["ts_sec"] = m5.index.astype("datetime64[s]").astype(np.int64)
    dt_pd = m5.index
    dt = dt_pd.to_numpy(dtype="datetime64[s]")

    o = m5["open"].to_numpy(dtype=np.float64)
    h = m5["high"].to_numpy(dtype=np.float64)
    lo = m5["low"].to_numpy(dtype=np.float64)
    c = m5["close"].to_numpy(dtype=np.float64)
    ts_sec = m5["ts_sec"].to_numpy(dtype=np.int64)
    spr_px = m5["spread"].to_numpy(dtype=np.float64) * point

    eps = 1e-12

    # Active hours: 09:00..21:00 server time
    hour = dt_pd.hour.to_numpy(dtype=np.int32)
    active_mask = (hour >= 9) & (hour < 21)

    is_mask = dt < IS_END
    is_act_spr = spr_px[is_mask & active_mask]
    is_med_spread_px = float(np.nanmedian(is_act_spr)) if len(is_act_spr) > 0 else float("nan")

    # Strictly causal 20-day rolling median spread on active hours, shifted by 1 bar
    act_spr_s = pd.Series(np.where(active_mask, spr_px, np.nan), index=dt_pd)
    roll_med = (
        act_spr_s.rolling(ROLL_SPREAD_WINDOW, min_periods=20)
        .median()
        .ffill()
        .shift(1)
        .to_numpy(dtype=np.float64)
    )
    spread_ok = np.isfinite(roll_med) & (spr_px <= (ROLL_SPREAD_MULT * roll_med + SPREAD_EPS))

    # ATRs
    pc = np.empty_like(c)
    pc[0] = c[0]
    pc[1:] = c[:-1]
    tr = np.maximum(h - lo, np.maximum(np.abs(h - pc), np.abs(lo - pc)))
    tr_s = pd.Series(tr)
    atr6 = tr_s.rolling(6, min_periods=6).mean().to_numpy(dtype=np.float64)
    atr14 = tr_s.rolling(ATR_PERIOD, min_periods=ATR_PERIOD).mean().to_numpy(dtype=np.float64)
    atr24 = tr_s.rolling(24, min_periods=24).mean().to_numpy(dtype=np.float64)

    # 13 causal microstructure features at bar t
    c_s = pd.Series(c)
    ret_1 = (c_s / (c_s.shift(1) + eps) - 1.0).to_numpy(dtype=np.float64)
    ret_3 = (c_s / (c_s.shift(3) + eps) - 1.0).to_numpy(dtype=np.float64)
    ret_6 = (c_s / (c_s.shift(6) + eps) - 1.0).to_numpy(dtype=np.float64)

    body_atr = (c - o) / (atr14 + eps)
    upper_wick_atr = (h - np.maximum(o, c)) / (atr14 + eps)
    lower_wick_atr = (np.minimum(o, c) - lo) / (atr14 + eps)

    ema9 = c_s.ewm(span=9, adjust=False, min_periods=9).mean().to_numpy(dtype=np.float64)
    ema21 = c_s.ewm(span=21, adjust=False, min_periods=21).mean().to_numpy(dtype=np.float64)
    ema9_21_diff_atr = (ema9 - ema21) / (atr14 + eps)

    rsi5 = _compute_rsi(c_s, period=5)

    sma20 = c_s.rolling(20, min_periods=20).mean().to_numpy(dtype=np.float64)
    std20 = c_s.rolling(20, min_periods=20).std().to_numpy(dtype=np.float64)
    zscore20 = (c - sma20) / (std20 + eps)

    atr_ratio_6_24 = atr6 / (atr24 + eps)
    spread_ratio = spr_px / (roll_med + eps)

    hour_frac = (
        dt_pd.hour.to_numpy(dtype=np.float64)
        + dt_pd.minute.to_numpy(dtype=np.float64) / 60.0
    )
    hour_sin = np.sin(2.0 * np.pi * hour_frac / 24.0)
    hour_cos = np.cos(2.0 * np.pi * hour_frac / 24.0)

    features = np.column_stack(
        [
            ret_1,
            ret_3,
            ret_6,
            body_atr,
            upper_wick_atr,
            lower_wick_atr,
            ema9_21_diff_atr,
            rsi5,
            zscore20,
            atr_ratio_6_24,
            spread_ratio,
            hour_sin,
            hour_cos,
        ]
    )

    # Zero out feature rows where ATR14 is invalid
    bad_atr = ~np.isfinite(atr14) | (atr14 <= 0.0)
    features[bad_atr, :] = np.nan

    return SymbolM5(
        symbol=sym,
        point=point,
        is_med_spread_px=is_med_spread_px,
        dt=dt,
        ts_sec=ts_sec,
        open=o,
        high=h,
        low=lo,
        close=c,
        spread_px=spr_px,
        roll_med_spread_px=roll_med,
        spread_ok=spread_ok,
        active_mask=active_mask,
        atr14=atr14,
        features=features,
    )


def _simulate_single_limit(
    t: int,
    direction: int,
    d: SymbolM5,
) -> tuple[bool, int, float, float, float, int]:
    """Simulate one limit order placed at t+1 for direction (+1 or -1).

    Returns (filled, fill_idx, gpnl, sl_dist, fill_spread_px, next_free_bar).
    """
    o = d.open
    h = d.high
    lo = d.low
    c = d.close
    ts = d.ts_sec
    spr_px = d.spread_px
    atr_val = d.atr14[t]
    active = d.active_mask
    spr_ok = d.spread_ok

    p_idx = t + 1
    limit_px = o[p_idx] - direction * (LIMIT_PULLBACK_ATR * atr_val)

    filled = False
    fill_idx = -1
    entry_px = 0.0
    gapped_in = False

    for m in range(p_idx, p_idx + LIMIT_VALID_BARS):
        if m > p_idx:
            if ts[m] - ts[m - 1] != BAR_SEC:
                break
            if not (active[m] and spr_ok[m]):
                break
        if direction > 0:
            if o[m] <= limit_px:
                filled = True
                fill_idx = m
                entry_px = o[m]
                gapped_in = True
                break
            if lo[m] <= limit_px:
                filled = True
                fill_idx = m
                entry_px = limit_px
                gapped_in = False
                break
        else:
            if o[m] >= limit_px:
                filled = True
                fill_idx = m
                entry_px = o[m]
                gapped_in = True
                break
            if h[m] >= limit_px:
                filled = True
                fill_idx = m
                entry_px = limit_px
                gapped_in = False
                break

    if not filled:
        return False, -1, 0.0, 0.0, 0.0, p_idx + LIMIT_VALID_BARS

    sl_dist = SL_MULT * atr_val
    tp_dist = TP_MULT * atr_val
    sl_px = entry_px - direction * sl_dist
    tp_px = entry_px + direction * tp_dist

    gpnl = 0.0
    exit_idx = fill_idx + MAX_HOLD - 1
    done = False

    for j in range(fill_idx, fill_idx + MAX_HOLD):
        if j > fill_idx and ts[j] - ts[j - 1] > MAX_GAP_SEC:
            gpnl = direction * (c[j - 1] - entry_px)
            exit_idx = j - 1
            done = True
            break
        hit_sl = (lo[j] <= sl_px) if direction > 0 else (h[j] >= sl_px)
        if hit_sl:
            gpnl = -sl_dist
            exit_idx = j
            done = True
            break
        if j > fill_idx or gapped_in:
            hit_tp = (h[j] >= tp_px) if direction > 0 else (lo[j] <= tp_px)
            if hit_tp:
                gpnl = tp_dist
                exit_idx = j
                done = True
                break

    if not done:
        gpnl = direction * (c[exit_idx] - entry_px)

    return True, fill_idx, gpnl, sl_dist, spr_px[fill_idx], exit_idx + 1


def precompute_eligible_and_labels(
    d: SymbolM5,
    direction: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Find all eligible signal bars t and compute per-bar fill & gross PnL outcome.

    Returns:
      eligible_mask: bool array of length n (True at bars t eligible to place order at t+1)
      filled_arr: bool array of length n
      gpnl_arr: float64 array of length n (gross PnL if filled)
    """
    n = len(d.close)
    ts = d.ts_sec
    active = d.active_mask
    spr_ok = d.spread_ok
    atr14 = d.atr14
    feats = d.features

    eligible_mask = np.zeros(n, dtype=bool)
    filled_arr = np.zeros(n, dtype=bool)
    gpnl_arr = np.zeros(n, dtype=np.float64)

    feat_finite = np.all(np.isfinite(feats), axis=1)
    max_t = n - LIMIT_VALID_BARS - MAX_HOLD - 1

    for t in range(30, max_t):
        p_idx = t + 1
        if ts[p_idx] - ts[t] != BAR_SEC:
            continue
        if not (active[t] and active[p_idx] and spr_ok[p_idx]):
            continue
        if not (np.isfinite(atr14[t]) and atr14[t] > 0.0):
            continue
        if not feat_finite[t]:
            continue

        eligible_mask[t] = True
        filled, _, gpnl, _, _, _ = _simulate_single_limit(t, direction, d)
        if filled:
            filled_arr[t] = True
            gpnl_arr[t] = gpnl

    return eligible_mask, filled_arr, gpnl_arr


def simulate_non_overlapping(
    d: SymbolM5,
    direction: int,
    sig_indices: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Simulate non-overlapping limit orders for sorted signal indices.

    Returns (fill_dt, gpnl, sl_dist, fill_spread_px, elig_dt).
    """
    elig_dt: list[np.datetime64] = []
    out_dt: list[np.datetime64] = []
    out_gpnl: list[float] = []
    out_sl: list[float] = []
    out_spr: list[float] = []

    dt = d.dt
    free_bar = 0

    for k in range(len(sig_indices)):
        t = int(sig_indices[k])
        if t < free_bar:
            continue
        elig_dt.append(dt[t + 1])
        filled, fill_idx, gpnl, sl_dist, fill_spr, next_free = _simulate_single_limit(
            t, direction, d
        )
        free_bar = next_free
        if filled:
            out_dt.append(dt[fill_idx])
            out_gpnl.append(gpnl)
            out_sl.append(sl_dist)
            out_spr.append(fill_spr)

    return (
        np.array(out_dt, dtype="datetime64[s]"),
        np.array(out_gpnl, dtype=np.float64),
        np.array(out_sl, dtype=np.float64),
        np.array(out_spr, dtype=np.float64),
        np.array(elig_dt, dtype="datetime64[s]"),
    )


def calc_stats(pnl: np.ndarray, sl_dist: np.ndarray, n_elig: int) -> dict[str, float]:
    n = len(pnl)
    fill_rate = (n / n_elig) if n_elig > 0 else float("nan")
    if n == 0:
        return {
            "n": 0,
            "n_elig": n_elig,
            "fill_rate": fill_rate,
            "wr": float("nan"),
            "pf": float("nan"),
            "exp_r": float("nan"),
            "t_stat": float("nan"),
            "p_val": float("nan"),
            "p_pos": float("nan"),
            "total_r": 0.0,
            "max_dd": 0.0,
        }

    r = pnl / sl_dist
    wr = float(np.mean(r > 0.0))
    gp = float(np.sum(r[r > 0.0]))
    gl = float(-np.sum(r[r < 0.0]))
    pf = (gp / gl) if gl > 0.0 else (float("inf") if gp > 0.0 else 0.0)
    exp_r = float(np.mean(r))
    total_r = float(np.sum(r))

    eq = np.cumsum(r)
    peak = np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:]
    max_dd = float(np.max(peak - eq)) if len(eq) > 0 else 0.0

    if n >= 2:
        std_r = float(np.std(r, ddof=1))
        if std_r > 0.0:
            t_stat = exp_r / (std_r / np.sqrt(n))
            p_val = float(2.0 * stats.t.sf(abs(t_stat), df=n - 1))
            p_pos = float(stats.t.sf(t_stat, df=n - 1))
        else:
            t_stat = 0.0
            p_val = 1.0
            p_pos = 0.5
    else:
        t_stat = float("nan")
        p_val = float("nan")
        p_pos = float("nan")

    return {
        "n": n,
        "n_elig": n_elig,
        "fill_rate": fill_rate,
        "wr": wr,
        "pf": pf,
        "exp_r": exp_r,
        "t_stat": t_stat,
        "p_val": p_val,
        "p_pos": p_pos,
        "total_r": total_r,
        "max_dd": max_dd,
    }


def make_models() -> dict[str, object]:
    return {
        "HGB": HistGradientBoostingClassifier(
            max_depth=3,
            learning_rate=0.05,
            max_iter=200,
            min_samples_leaf=100,
            l2_regularization=1.0,
            random_state=RANDOM_STATE,
        ),
        "LogReg": Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(C=0.1, max_iter=1000, random_state=RANDOM_STATE)),
            ]
        ),
    }


def apply_bh_fdr(records: list[dict], tier: str) -> None:
    """Apply Benjamini-Hochberg FDR on VALID one-sided p_pos for N_filled >= 100."""
    tier_recs = [
        r
        for r in records
        if r["tier"] == tier
        and np.isfinite(r["VALID"]["p_pos"])
        and r["VALID"]["n"] >= MIN_VALID_FILLED
    ]
    m = len(tier_recs)
    for r in records:
        if r["tier"] == tier:
            r["valid_bh_q"] = float("nan")
            r["valid_fdr_pass"] = False

    if m == 0:
        return

    pvals = np.array([r["VALID"]["p_pos"] for r in tier_recs], dtype=np.float64)
    order = np.argsort(pvals)
    sorted_p = pvals[order]
    ranks = np.arange(1, m + 1, dtype=np.float64)
    q_raw = sorted_p * m / ranks
    q_adj = np.minimum.accumulate(q_raw[::-1])[::-1]
    q_adj = np.clip(q_adj, 0.0, 1.0)

    for rank_i, orig_idx in enumerate(order):
        q_val = float(q_adj[rank_i])
        rec = tier_recs[orig_idx]
        rec["valid_bh_q"] = q_val
        rec["valid_fdr_pass"] = bool(q_val < FDR_Q and rec["VALID"]["exp_r"] > 0.0)


def fmt_st(st: dict[str, float]) -> str:
    n = int(st["n"])
    if n == 0:
        return "0 | - | - | - | - | - | -"
    pf_s = f"{st['pf']:.2f}" if np.isfinite(st["pf"]) else "inf"
    fr_s = f"{st['fill_rate'] * 100:.1f}%" if np.isfinite(st["fill_rate"]) else "-"
    return (
        f"{n} | {fr_s} | {st['wr'] * 100:.1f}% | {pf_s} | "
        f"{st['exp_r']:+.4f} | {st['t_stat']:+.2f} | {st['p_val']:.4f}"
    )


def run_experiment() -> None:
    all_records: list[dict] = []
    auc_records: list[dict] = []

    for sym in SYMBOLS:
        print(f"Loading {sym} M1 -> M5...")
        d = load_symbol_m5(sym)
        is_dt = d.dt < IS_END
        val_dt = (d.dt >= IS_END) & (d.dt < VALID_END)
        ho_dt = d.dt >= VALID_END

        for dir_name, direction in [("Long", 1), ("Short", -1)]:
            elig_mask, filled_arr, gpnl_arr = precompute_eligible_and_labels(d, direction)

            # Train on IS filled orders: y = 1 if gross triple-barrier PnL > 0 else 0
            train_mask = elig_mask & is_dt & filled_arr
            X_train = d.features[train_mask]
            y_train = (gpnl_arr[train_mask] > 0.0).astype(np.int32)

            val_eval_mask = elig_mask & val_dt
            ho_eval_mask = elig_mask & ho_dt

            val_indices = np.flatnonzero(val_eval_mask)
            ho_indices = np.flatnonzero(ho_eval_mask)

            val_filled_mask = val_eval_mask & filled_arr
            ho_filled_mask = ho_eval_mask & filled_arr

            X_val_all = d.features[val_indices]
            X_ho_all = d.features[ho_indices]

            models = make_models()
            for model_name, model in models.items():
                model.fit(X_train, y_train)

                p_train = model.predict_proba(X_train)[:, 1]
                p_val_all = model.predict_proba(X_val_all)[:, 1]
                p_ho_all = model.predict_proba(X_ho_all)[:, 1]

                # AUC on filled orders (classification quality)
                is_auc = float(roc_auc_score(y_train, p_train))
                y_val_fill = (gpnl_arr[val_filled_mask] > 0.0).astype(np.int32)
                p_val_fill = model.predict_proba(d.features[val_filled_mask])[:, 1]
                val_auc = (
                    float(roc_auc_score(y_val_fill, p_val_fill))
                    if len(np.unique(y_val_fill)) > 1
                    else float("nan")
                )
                y_ho_fill = (gpnl_arr[ho_filled_mask] > 0.0).astype(np.int32)
                p_ho_fill = model.predict_proba(d.features[ho_filled_mask])[:, 1]
                ho_auc = (
                    float(roc_auc_score(y_ho_fill, p_ho_fill))
                    if len(np.unique(y_ho_fill)) > 1
                    else float("nan")
                )

                auc_records.append(
                    {
                        "symbol": sym,
                        "direction": dir_name,
                        "model": model_name,
                        "n_is_fill": int(len(y_train)),
                        "is_wr": float(np.mean(y_train)),
                        "is_auc": is_auc,
                        "n_val_fill": int(len(y_val_fill)),
                        "val_auc": val_auc,
                        "n_ho_fill": int(len(y_ho_fill)),
                        "ho_auc": ho_auc,
                    }
                )

                for thr in THRESHOLDS:
                    val_sig = val_indices[p_val_all >= thr]
                    ho_sig = ho_indices[p_ho_all >= thr]

                    _, v_gpnl, v_sl, v_spr, v_elig = simulate_non_overlapping(
                        d, direction, val_sig
                    )
                    _, h_gpnl, h_sl, h_spr, h_elig = simulate_non_overlapping(
                        d, direction, ho_sig
                    )

                    for tier_name, cost_mult in COST_TIERS.items():
                        v_pnl = v_gpnl - cost_mult * v_spr
                        h_pnl = h_gpnl - cost_mult * h_spr
                        st_val = calc_stats(v_pnl, v_sl, len(v_elig))
                        st_ho = calc_stats(h_pnl, h_sl, len(h_elig))

                        all_records.append(
                            {
                                "symbol": sym,
                                "direction": dir_name,
                                "model": model_name,
                                "threshold": thr,
                                "tier": tier_name,
                                "VALID": st_val,
                                "HOLDOUT": st_ho,
                            }
                        )

    for tier_name in COST_TIERS:
        apply_bh_fdr(all_records, tier_name)

    write_report(all_records, auc_records)
    print(f"Done. Report written to {REPORT_PATH}")


def write_report(all_records: list[dict], auc_records: list[dict]) -> None:
    lines: list[str] = []
    lines.append("# M5 Aggressive Limit-Order Scalp ML Report")
    lines.append("")
    lines.append("## 1. Experiment Design (Zero-Lookahead)")
    lines.append("")
    lines.append(
        "- **Pairs**: `XAUUSD`, `EURUSD`, `USDJPY`, `GER40`, `USA100` (M1 resampled to M5)."
    )
    lines.append("- **Active Hours & SpreadGate**: `09:00..21:00` server time; "
                 "`entry_spread <= 1.25 * rolling_20d_med_spread_shifted_1 + 1e-9`.")
    lines.append("- **Splits**: `IS (< 2024-01-01)`, `VALID (2024-01-01 .. 2025-06-30)`, "
                 "`HOLDOUT (>= 2025-07-01)`.")
    lines.append("- **Limit Execution & Triple-Barrier**: "
                 "`Long` = `open[t+1] - 0.25 * ATR14[t]`, "
                 "`Short` = `open[t+1] + 0.25 * ATR14[t]`, valid `[t+1, t+2]`; "
                 "upon fill: `SL = 1.2 * ATR14[t]`, `TP = 1.2 * ATR14[t]`, `MaxHold = 6` M5 bars "
                 "(30 min), conservative SL-first, non-overlapping.")
    lines.append("- **Models & Features**: Separate Long & Short `HistGradientBoostingClassifier` "
                 "(`HGB`) and `LogisticRegression` (`LogReg`) trained on `IS` filled orders "
                 "using 13 causal features (`ret_1, ret_3, ret_6, body_atr, upper_wick_atr, "
                 "lower_wick_atr, ema9_21_diff_atr, rsi5, zscore20, atr_ratio_6_24, "
                 "spread_ratio, hour_sin, hour_cos`).")
    lines.append("- **VALID Calibration & BH-FDR**: Thresholds `[0.52, 0.55, 0.58, 0.62]` with "
                 "`N_filled >= 100`, cost tiers `Net_Limit_Tight` (`0.10 * spread_px`) and "
                 "`Net_Limit_CFD` (`0.25 * spread_px`), BH-FDR (`q < 0.10`).")
    lines.append("")

    # Section 2: Classification AUC Summary
    lines.append("## 2. Classification Quality (Filled Orders AUC)")
    lines.append("")
    lines.append("| Symbol | Dir | Model | N_IS_Fill | IS Base WR | IS AUC | N_VAL_Fill | "
                 "VAL AUC | N_HO_Fill | HO AUC |")
    lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for r in auc_records:
        lines.append(
            f"| {r['symbol']} | {r['direction']} | {r['model']} | {r['n_is_fill']} | "
            f"{r['is_wr'] * 100:.1f}% | {r['is_auc']:.4f} | {r['n_val_fill']} | "
            f"{r['val_auc']:.4f} | {r['n_ho_fill']} | {r['ho_auc']:.4f} |"
        )
    lines.append("")

    # Section 3: BH-FDR Summary by Tier
    lines.append("## 3. VALID BH-FDR Summary (`N_filled >= 100`, `q < 0.10`)")
    lines.append("")
    lines.append("| Tier | Total Tested | Eligible (N>=100) | VALID Pos ExpR | "
                 "BH-FDR Pass (q<0.10) | HOLDOUT Pos ExpR (of Pass) |")
    lines.append("|---|---:|---:|---:|---:|---:|")

    for tier_name in COST_TIERS:
        t_recs = [r for r in all_records if r["tier"] == tier_name]
        elig = [r for r in t_recs if r["VALID"]["n"] >= MIN_VALID_FILLED]
        pos_val = [r for r in elig if r["VALID"]["exp_r"] > 0.0]
        fdr_pass = [r for r in elig if r["valid_fdr_pass"]]
        ho_pos = [
            r
            for r in fdr_pass
            if np.isfinite(r["HOLDOUT"]["exp_r"]) and r["HOLDOUT"]["exp_r"] > 0.0
        ]
        lines.append(
            f"| `{tier_name}` | {len(t_recs)} | {len(elig)} | {len(pos_val)} | "
            f"{len(fdr_pass)} | {len(ho_pos)} |"
        )
    lines.append("")

    # Section 4: Passing Models on VALID & HOLDOUT (or Top VALID Candidates if none pass)
    for tier_name in COST_TIERS:
        t_recs = [
            r for r in all_records if r["tier"] == tier_name and r["VALID"]["n"] >= MIN_VALID_FILLED
        ]
        fdr_pass = [r for r in t_recs if r["valid_fdr_pass"]]
        lines.append(f"## 4. `{tier_name}` Results")
        lines.append("")
        if fdr_pass:
            lines.append("### BH-FDR Passing Models (Evaluated Once on HOLDOUT)")
            lines.append("")
            lines.append("| Symbol | Dir | Model | Thr | VAL N | VAL Fill | VAL WR | VAL PF | "
                         "VAL ExpR | VAL t | VAL p | BH q | HO N | HO Fill | HO WR | HO PF | "
                         "HO ExpR | HO t | HO p |")
            lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
                         "---:|---:|---:|---:|---:|---:|---:|")
            for r in sorted(fdr_pass, key=lambda x: x["VALID"]["exp_r"], reverse=True):
                lines.append(
                    f"| {r['symbol']} | {r['direction']} | {r['model']} | {r['threshold']:.2f} | "
                    f"{fmt_st(r['VALID'])} | {r['valid_bh_q']:.4f} | {fmt_st(r['HOLDOUT'])} |"
                )
            lines.append("")
        else:
            lines.append("No `(symbol, direction, model, threshold)` passed BH-FDR (`q < 0.10`) "
                         "with `N_filled >= 100` on `VALID`.")
            lines.append("")

        # Top 10 VALID by t-stat (diagnostic)
        top_val = sorted(
            t_recs,
            key=lambda x: x["VALID"]["t_stat"] if np.isfinite(x["VALID"]["t_stat"]) else -999.0,
            reverse=True,
        )[:10]
        lines.append(f"### Top 10 VALID Candidates (`{tier_name}`, `N_filled >= 100`)")
        lines.append("")
        lines.append("| Symbol | Dir | Model | Thr | VAL N | VAL Fill | VAL WR | VAL PF | "
                     "VAL ExpR | VAL t | VAL p | BH q |")
        lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for r in top_val:
            q_s = f"{r['valid_bh_q']:.4f}" if np.isfinite(r["valid_bh_q"]) else "-"
            lines.append(
                f"| {r['symbol']} | {r['direction']} | {r['model']} | {r['threshold']:.2f} | "
                f"{fmt_st(r['VALID'])} | {q_s} |"
            )
        lines.append("")

    # Section 5: Diagnosis & Next Methodology
    lines.append("## 5. Diagnosis & Next Methodology")
    lines.append("")
    tight_pass = [
        r for r in all_records if r["tier"] == "Net_Limit_Tight" and r["valid_fdr_pass"]
    ]
    cfd_pass = [
        r for r in all_records if r["tier"] == "Net_Limit_CFD" and r["valid_fdr_pass"]
    ]
    mean_val_auc = float(np.nanmean([r["val_auc"] for r in auc_records]))
    mean_ho_auc = float(np.nanmean([r["ho_auc"] for r in auc_records]))

    lines.append(
        f"- **Out-of-Sample Discriminative Power**: Mean VALID AUC = `{mean_val_auc:.4f}`, "
        f"Mean HOLDOUT AUC = `{mean_ho_auc:.4f}` across the 20 `(symbol, direction, model)` "
        f"classifiers."
    )
    lines.append(
        f"- **BH-FDR Survivors**: `Net_Limit_Tight` = `{len(tight_pass)}` passing configs; "
        f"`Net_Limit_CFD` = `{len(cfd_pass)}` passing configs."
    )
    if len(tight_pass) == 0 and len(cfd_pass) == 0:
        lines.append(
            "- **Diagnosis**: M5 OHLCV bar-level microstructure features alone cannot overcome "
            "the adverse-selection penalty inherent in passive limit fills "
            "(`open[t+1] - 0.25*ATR14`) combined with symmetric `1.2*ATR` barriers and spread "
            "costs. When price pulls back to fill the limit order, it disproportionately fills "
            "on bars continuing against the trade rather than mean-reverting."
        )
        lines.append(
            "- **Next Methodology**: "
            "(1) Test **asymmetric / volatility-conditioned limit offsets** (e.g., `0.50*ATR` only "
            "after extreme M1 exhaustion spikes or session-open liquidity sweeps) instead of "
            "unconditional every-bar limit placement; "
            "(2) Move to **M1 / tick-level order-flow imbalance** (tick volume burst, spread "
            "compression velocity) rather than M5 OHLCV aggregates; or "
            "(3) Focus on **higher timeframe (M15/H1) directional/session structures** where "
            "signal-to-spread ratio is 3x-5x larger than M5 scalping."
        )
    else:
        lines.append(
            "- **Diagnosis**: Specific `(symbol, direction, model, threshold)` combinations "
            "survived BH-FDR on VALID. Verify whether HOLDOUT preserves positive `ExpR` and "
            "check sensitivity to cost tier (`Tight` vs `CFD`) before any live deployment."
        )
        lines.append(
            "- **Next Methodology**: For any HOLDOUT-positive survivors, run walk-forward "
            "retraining (rolling 18-month IS), inspect feature permutation importance, and "
            "validate with M1 intrabar tick-sequence fill simulation."
        )
    lines.append("")

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    run_experiment()
