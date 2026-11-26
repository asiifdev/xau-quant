#!/usr/bin/env python3
"""ML Multi-Asset & Exogenous Macro Fusion Experiment (XAUUSD, GER40, USA100 @ H4 & D1).

Strict zero-lookahead pipeline:
- Resamples M1 OHLC + spread for target & 6 cross-assets (XAGUSD, EURUSD, USDJPY, USA500,
  USOIL.S, BTCUSD).
- Aligns Yahoo Finance daily exogenous series (DXY, US10Y, VIX, GC=F) strictly t-1 before bar t.
- Builds numerical state features (returns, realized vol, EWMA vol ratios, rolling correlations,
  bar microstructure, cyclical session/dow sin/cos) -- NO classic RSI/MACD.
- Targets:
    1) Triple-Barrier direction (SL=1.5 ATR14, TP=3.0 ATR14, MaxHold=6 bars H4 / 5 bars D1)
    2) Continuous forward 4-bar volatility-normalized return (Ridge regression)
- Models: HistGradientBoostingClassifier (shallow), LogisticRegression (L2), Ridge.
- Splits: IS < 2024-01-01 | VALID 2024-01-01..2025-06-30 | HOLDOUT >= 2025-07-01.
- Fits strictly on IS, tunes threshold strictly on VALID, evaluates once on HOLDOUT
  net of spread + 15% slippage + overnight swap.
- Outputs report to reports/lab_ml_fusion.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
EXO_DIR = DATA_DIR / "exogenous"
REPORT_PATH = ROOT / "reports" / "lab_ml_fusion.md"

TARGETS = ["XAUUSD", "GER40", "USA100"]
CROSS_ASSETS = ["XAGUSD", "EURUSD", "USDJPY", "USA500", "USOIL.S", "BTCUSD"]
TIMEFRAMES = {
    "H4": {"rule": "4h", "max_hold": 6, "min_trades_valid": 20},
    "D1": {"rule": "1D", "max_hold": 5, "min_trades_valid": 10},
}

IS_END = pd.Timestamp("2024-01-01", tz="UTC")
VALID_END = pd.Timestamp("2025-07-01", tz="UTC")

SL_ATR = 1.5
TP_ATR = 3.0
SLIP_FRAC = 0.15
RANDOM_STATE = 42


@dataclass
class SpecInfo:
    point: float
    swap_long: float
    swap_short: float


@dataclass
class TradeMetrics:
    n_trades: int
    win_rate: float
    pf: float
    net_expr: float
    max_dd: float
    t_stat: float
    total_r: float


def load_spec(symbol: str) -> SpecInfo:
    df = pd.read_csv(DATA_DIR / f"{symbol}_spec.csv").set_index("key")["value"]
    return SpecInfo(
        point=float(df["point"]),
        swap_long=float(df["swap_long"]),
        swap_short=float(df["swap_short"]),
    )


def load_resampled_ohlc(symbol: str, rule: str) -> pd.DataFrame:
    """Load M1 CSV and resample to target timeframe with median spread."""
    df = pd.read_csv(
        DATA_DIR / f"{symbol}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "tick_volume", "spread"],
    )
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    df = df.drop_duplicates("time").set_index("time").sort_index()
    agg = df.resample(rule).agg(
        {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "tick_volume": "sum",
            "spread": "median",
        }
    )
    agg = agg.dropna(subset=["open", "high", "low", "close"]).reset_index()
    return agg


def compute_atr14(df: pd.DataFrame) -> pd.Series:
    pc = df["close"].shift(1)
    tr = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - pc).abs(),
            (df["low"] - pc).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.rolling(14, min_periods=14).mean()


def load_macro_table() -> pd.DataFrame:
    """Load Yahoo daily exogenous files and build daily feature table."""
    files = {
        "dxy": "yahoo_DXY_1d.parquet",
        "tnx": "yahoo_US10Y_1d.parquet",
        "vix": "yahoo_VIX_1d.parquet",
        "gcf": "yahoo_GCF_1d.parquet",
    }
    merged: pd.DataFrame | None = None
    for prefix, fname in files.items():
        sub = pd.read_parquet(EXO_DIR / fname)[["trade_date", "close"]].rename(
            columns={"close": f"{prefix}_close"}
        )
        merged = sub if merged is None else merged.merge(sub, on="trade_date", how="outer")
    assert merged is not None
    merged = merged.sort_values("trade_date").ffill().reset_index(drop=True)

    merged["dxy_ret1d"] = np.log(merged["dxy_close"] / merged["dxy_close"].shift(1))
    merged["dxy_ret5d"] = np.log(merged["dxy_close"] / merged["dxy_close"].shift(5))
    merged["tnx_chg1d"] = merged["tnx_close"].diff(1)
    merged["tnx_chg5d"] = merged["tnx_close"].diff(5)
    merged["vix_level"] = merged["vix_close"]
    merged["vix_chg1d"] = merged["vix_close"].diff(1)
    merged["gcf_ret1d"] = np.log(merged["gcf_close"] / merged["gcf_close"].shift(1))

    for col in ["dxy_ret1d", "tnx_chg1d", "vix_chg1d", "gcf_ret1d"]:
        m = merged[col].rolling(20, min_periods=10).mean()
        s = merged[col].rolling(20, min_periods=10).std(ddof=1).replace(0.0, np.nan)
        merged[f"{col}_z20"] = (merged[col] - m) / s

    merged["macro_dt"] = pd.to_datetime(merged["trade_date"], utc=True)
    return merged


def build_features(
    target_sym: str,
    tf_name: str,
    rule: str,
    cross_cache: dict[str, pd.DataFrame],
    macro_df: pd.DataFrame,
    xau_daily_close: pd.DataFrame,
) -> pd.DataFrame:
    """Build strictly causal feature matrix for target_sym at timeframe tf_name."""
    df = load_resampled_ohlc(target_sym, rule)
    df["atr14"] = compute_atr14(df)
    eps = 1e-9

    # Own-symbol numerical state features (NO classic RSI/MACD)
    lret1 = np.log(df["close"] / df["close"].shift(1))
    df["lret1"] = lret1
    for w in (1, 2, 4, 8, 16):
        df[f"own_ret_{w}"] = np.log(df["close"] / df["close"].shift(w))
    df["own_atr_pct"] = df["atr14"] / df["close"]

    rv6 = lret1.rolling(6, min_periods=4).std(ddof=1)
    rv20 = lret1.rolling(20, min_periods=10).std(ddof=1)
    rv60 = lret1.rolling(60, min_periods=20).std(ddof=1)
    ewma_fast = lret1.ewm(span=6, min_periods=4).std(bias=False)
    ewma_slow = lret1.ewm(span=24, min_periods=10).std(bias=False)

    df["own_rv6"] = rv6
    df["own_rv20"] = rv20
    df["own_rv_ratio_6_20"] = rv6 / (rv20 + eps)
    df["own_rv_ratio_20_60"] = rv20 / (rv60 + eps)
    df["own_ewma_vol_ratio"] = ewma_fast / (ewma_slow + eps)
    df["own_bar_range_atr"] = (df["high"] - df["low"]) / (df["atr14"] + eps)
    df["own_bar_body_atr"] = (df["close"] - df["open"]) / (df["atr14"] + eps)
    df["own_close_loc"] = (df["close"] - df["low"]) / (df["high"] - df["low"] + eps)

    vol_m = df["tick_volume"].rolling(20, min_periods=10).mean()
    vol_s = df["tick_volume"].rolling(20, min_periods=10).std(ddof=1).replace(0.0, np.nan)
    df["own_vol_z20"] = (df["tick_volume"] - vol_m) / vol_s

    # Cyclical session / day-of-week features
    df["dow_sin"] = np.sin(2.0 * np.pi * df["time"].dt.dayofweek / 7.0)
    df["dow_cos"] = np.cos(2.0 * np.pi * df["time"].dt.dayofweek / 7.0)
    if tf_name == "H4":
        df["hour_sin"] = np.sin(2.0 * np.pi * df["time"].dt.hour / 24.0)
        df["hour_cos"] = np.cos(2.0 * np.pi * df["time"].dt.hour / 24.0)

    # Cross-asset numerical state features aligned at exact bar timestamp t
    base = df[["time", "lret1", "own_ret_4"]].copy()
    for ca in CROSS_ASSETS:
        ca_df = cross_cache[ca][["time", "close"]].rename(columns={"close": f"{ca}_close"})
        merged_ca = pd.merge_asof(
            base[["time"]].sort_values("time"),
            ca_df.sort_values("time"),
            on="time",
            direction="backward",
            allow_exact_matches=True,
        )
        ca_c = merged_ca[f"{ca}_close"]
        ca_r1 = np.log(ca_c / ca_c.shift(1))
        ca_r4 = np.log(ca_c / ca_c.shift(4))
        ca_r12 = np.log(ca_c / ca_c.shift(12))
        ca_ewma_f = ca_r1.ewm(span=6, min_periods=4).std(bias=False)
        ca_ewma_s = ca_r1.ewm(span=24, min_periods=10).std(bias=False)

        df[f"{ca}_ret1"] = ca_r1.values
        df[f"{ca}_ret4"] = ca_r4.values
        df[f"{ca}_ret12"] = ca_r12.values
        df[f"{ca}_ewma_ratio"] = (ca_ewma_f / (ca_ewma_s + eps)).values
        df[f"{ca}_corr20"] = lret1.rolling(20, min_periods=10).corr(
            pd.Series(ca_r1.values, index=df.index)
        )
        df[f"{ca}_rel_ret4"] = df["own_ret_4"] - ca_r4.values

    # Strictly t-1 daily macro alignment: macro_dt < bar_date (UTC midnight of bar t)
    df["bar_date"] = df["time"].dt.normalize()
    macro_cols = [
        "macro_dt",
        "dxy_ret1d",
        "dxy_ret5d",
        "tnx_chg1d",
        "tnx_chg5d",
        "vix_level",
        "vix_chg1d",
        "gcf_ret1d",
        "dxy_ret1d_z20",
        "tnx_chg1d_z20",
        "vix_chg1d_z20",
        "gcf_ret1d_z20",
        "gcf_close",
    ]
    df = pd.merge_asof(
        df.sort_values("bar_date"),
        macro_df[macro_cols].sort_values("macro_dt"),
        left_on="bar_date",
        right_on="macro_dt",
        direction="backward",
        allow_exact_matches=False,
    )
    # Also align XAUUSD t-1 daily close for GC=F - XAUUSD basis at t-1
    df = pd.merge_asof(
        df.sort_values("bar_date"),
        xau_daily_close.sort_values("xau_dt"),
        left_on="bar_date",
        right_on="xau_dt",
        direction="backward",
        allow_exact_matches=False,
    )
    df["gcf_xau_basis_t1_bps"] = (
        (df["gcf_close"] - df["xau_close_d1"]) / (df["xau_close_d1"] + eps)
    ) * 10000.0
    df = df.drop(columns=["bar_date", "macro_dt", "xau_dt", "gcf_close", "xau_close_d1", "lret1"])
    df = df.sort_values("time").reset_index(drop=True)
    return df


def compute_triple_barrier_outcomes(
    df: pd.DataFrame,
    max_hold: int,
    spec: SpecInfo,
) -> pd.DataFrame:
    """Compute causal Long & Short Triple-Barrier R-multiples (gross & net) + 4-bar fwd norm ret.

    Decision made at close of bar t; entry at open[t+1] using ATR14[t].
    """
    n = len(df)
    opens = df["open"].to_numpy()
    highs = df["high"].to_numpy()
    lows = df["low"].to_numpy()
    closes = df["close"].to_numpy()
    atrs = df["atr14"].to_numpy()
    spreads = df["spread"].fillna(df["spread"].median()).to_numpy()
    times = df["time"]

    tb_long_gross = np.full(n, np.nan)
    tb_short_gross = np.full(n, np.nan)
    tb_long_net = np.full(n, np.nan)
    tb_short_net = np.full(n, np.nan)
    tb_long_exit_idx = np.full(n, -1, dtype=int)
    tb_short_exit_idx = np.full(n, -1, dtype=int)
    fwd_4bar_norm = np.full(n, np.nan)

    for i in range(n - max_hold - 1):
        atr = atrs[i]
        if not np.isfinite(atr) or atr <= 0:
            continue
        entry_idx = i + 1
        entry_px = opens[entry_idx]
        r_unit = SL_ATR * atr
        if not np.isfinite(entry_px) or r_unit <= 0:
            continue

        # 4-bar forward volatility-normalized return from entry open[t+1] to close[t+4]
        if i + 4 < n:
            fwd_4bar_norm[i] = (closes[i + 4] - entry_px) / atr

        spread_px = max(0.0, spreads[entry_idx]) * spec.point
        cost_spread_r = (spread_px * (1.0 + SLIP_FRAC)) / r_unit

        for direction, gross_arr, net_arr, exit_arr, swap_pts in [
            (1, tb_long_gross, tb_long_net, tb_long_exit_idx, spec.swap_long),
            (-1, tb_short_gross, tb_short_net, tb_short_exit_idx, spec.swap_short),
        ]:
            sl_px = entry_px - direction * SL_ATR * atr
            tp_px = entry_px + direction * TP_ATR * atr
            exit_idx = i + max_hold
            gross_r = direction * (closes[exit_idx] - entry_px) / r_unit

            for k in range(entry_idx, i + max_hold + 1):
                if direction == 1:
                    hit_sl = lows[k] <= sl_px
                    hit_tp = highs[k] >= tp_px
                else:
                    hit_sl = highs[k] >= sl_px
                    hit_tp = lows[k] <= tp_px

                # Conservative: if both SL and TP hit in same bar, SL triggers first
                if hit_sl:
                    gross_r = -1.0
                    exit_idx = k
                    break
                if hit_tp:
                    gross_r = TP_ATR / SL_ATR  # +2.0 R
                    exit_idx = k
                    break

            # Overnight swap count (calendar days crossed, triple swap on Wednesday)
            t_in = times.iloc[entry_idx].normalize()
            t_out = times.iloc[exit_idx].normalize()
            n_days = max(0, int((t_out - t_in).days))
            swap_nights = 0
            if n_days > 0:
                for d_off in range(n_days):
                    dow = (t_in + pd.Timedelta(days=d_off)).dayofweek
                    swap_nights += 3 if dow == 2 else 1
            swap_r = (swap_nights * swap_pts * spec.point) / r_unit

            gross_arr[i] = gross_r
            net_arr[i] = gross_r - cost_spread_r + swap_r
            exit_arr[i] = exit_idx

    out = df.copy()
    out["tb_long_gross"] = tb_long_gross
    out["tb_short_gross"] = tb_short_gross
    out["tb_long_net"] = tb_long_net
    out["tb_short_net"] = tb_short_net
    out["tb_long_exit_idx"] = tb_long_exit_idx
    out["tb_short_exit_idx"] = tb_short_exit_idx
    out["fwd_4bar_norm"] = fwd_4bar_norm
    return out


def simulate_non_overlapping(
    signals: np.ndarray,
    tb_long_net: np.ndarray,
    tb_short_net: np.ndarray,
    exit_long: np.ndarray,
    exit_short: np.ndarray,
) -> TradeMetrics:
    """Simulate non-overlapping trades given directional signals (+1/-1/0)."""
    trade_rs: list[float] = []
    i = 0
    n = len(signals)
    while i < n:
        sig = signals[i]
        if sig == 1 and np.isfinite(tb_long_net[i]) and exit_long[i] > i:
            trade_rs.append(float(tb_long_net[i]))
            i = int(exit_long[i]) + 1
        elif sig == -1 and np.isfinite(tb_short_net[i]) and exit_short[i] > i:
            trade_rs.append(float(tb_short_net[i]))
            i = int(exit_short[i]) + 1
        else:
            i += 1

    if len(trade_rs) == 0:
        return TradeMetrics(0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    arr = np.array(trade_rs, dtype=float)
    wins = arr[arr > 0]
    losses = arr[arr < 0]
    win_rate = float((arr > 0).mean() * 100.0)
    sum_wins = float(wins.sum()) if len(wins) else 0.0
    sum_losses = float(np.abs(losses.sum())) if len(losses) else 0.0
    pf = sum_wins / sum_losses if sum_losses > 0 else (99.9 if sum_wins > 0 else 0.0)
    net_expr = float(arr.mean())
    total_r = float(arr.sum())

    eq = np.cumsum(arr)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))
    dd = peak[1:] - eq
    max_dd = float(dd.max()) if len(dd) else 0.0

    if len(arr) >= 2 and arr.std(ddof=1) > 0:
        t_stat = float(stats.ttest_1samp(arr, 0.0).statistic)
    else:
        t_stat = 0.0

    return TradeMetrics(
        n_trades=len(arr),
        win_rate=win_rate,
        pf=pf,
        net_expr=net_expr,
        max_dd=max_dd,
        t_stat=t_stat,
        total_r=total_r,
    )


def tune_threshold_classifier(
    p_long: np.ndarray,
    p_short: np.ndarray,
    tb_long_net: np.ndarray,
    tb_short_net: np.ndarray,
    exit_long: np.ndarray,
    exit_short: np.ndarray,
    min_trades: int,
) -> tuple[float, TradeMetrics]:
    """Select probability threshold on VALID maximizing t-stat subject to min_trades."""
    best_thr = 0.45
    best_score = -1e9
    best_metrics = TradeMetrics(0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    for thr in [0.35, 0.38, 0.40, 0.42, 0.45, 0.48, 0.50, 0.52, 0.55, 0.58, 0.60]:
        sig = np.zeros(len(p_long), dtype=int)
        long_mask = (p_long >= thr) & (p_long >= p_short)
        short_mask = (p_short >= thr) & (p_short > p_long)
        sig[long_mask] = 1
        sig[short_mask] = -1
        m = simulate_non_overlapping(sig, tb_long_net, tb_short_net, exit_long, exit_short)
        if m.n_trades >= min_trades:
            score = m.t_stat
            if score > best_score:
                best_score = score
                best_thr = thr
                best_metrics = m

    if best_score < -1e8:
        # Fallback if no threshold met min_trades
        sig = np.where(p_long >= p_short, 1, -1)
        best_thr = 0.0
        best_metrics = simulate_non_overlapping(
            sig, tb_long_net, tb_short_net, exit_long, exit_short
        )
    return best_thr, best_metrics


def tune_threshold_ridge(
    y_pred: np.ndarray,
    tb_long_net: np.ndarray,
    tb_short_net: np.ndarray,
    exit_long: np.ndarray,
    exit_short: np.ndarray,
    min_trades: int,
) -> tuple[float, TradeMetrics]:
    """Select score threshold on VALID for Ridge regression."""
    best_thr = 0.10
    best_score = -1e9
    best_metrics = TradeMetrics(0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    for thr in [0.02, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50]:
        sig = np.zeros(len(y_pred), dtype=int)
        sig[y_pred >= thr] = 1
        sig[y_pred <= -thr] = -1
        m = simulate_non_overlapping(sig, tb_long_net, tb_short_net, exit_long, exit_short)
        if m.n_trades >= min_trades:
            if m.t_stat > best_score:
                best_score = m.t_stat
                best_thr = thr
                best_metrics = m

    if best_score < -1e8:
        sig = np.where(y_pred >= 0, 1, -1)
        best_thr = 0.0
        best_metrics = simulate_non_overlapping(
            sig, tb_long_net, tb_short_net, exit_long, exit_short
        )
    return best_thr, best_metrics


def safe_spearman(x: np.ndarray, y: np.ndarray) -> float:
    mask = np.isfinite(x) & np.isfinite(y)
    if mask.sum() < 10 or np.std(x[mask]) == 0 or np.std(y[mask]) == 0:
        return 0.0
    res = stats.spearmanr(x[mask], y[mask])
    val = float(res.statistic)
    return val if np.isfinite(val) else 0.0


def safe_auc(y_true: np.ndarray, y_score: np.ndarray) -> float:
    mask = np.isfinite(y_true) & np.isfinite(y_score)
    if mask.sum() < 10 or len(np.unique(y_true[mask])) < 2:
        return 0.5
    return float(roc_auc_score(y_true[mask], y_score[mask]))


def run_experiment() -> tuple[list[dict], list[dict]]:
    macro_df = load_macro_table()
    xau_d1_raw = load_resampled_ohlc("XAUUSD", "1D")
    xau_daily_close = xau_d1_raw[["time", "close"]].rename(
        columns={"time": "xau_dt", "close": "xau_close_d1"}
    )
    xau_daily_close["xau_dt"] = xau_daily_close["xau_dt"].dt.normalize()

    results_rows: list[dict] = []
    importance_rows: list[dict] = []

    for tf_name, tf_cfg in TIMEFRAMES.items():
        rule = str(tf_cfg["rule"])
        max_hold = int(tf_cfg["max_hold"])
        min_trades_valid = int(tf_cfg["min_trades_valid"])

        cross_cache = {ca: load_resampled_ohlc(ca, rule) for ca in CROSS_ASSETS}

        for sym in TARGETS:
            spec = load_spec(sym)
            feat_df = build_features(sym, tf_name, rule, cross_cache, macro_df, xau_daily_close)
            data = compute_triple_barrier_outcomes(feat_df, max_hold, spec)

            exclude_cols = {
                "time",
                "open",
                "high",
                "low",
                "close",
                "tick_volume",
                "spread",
                "atr14",
                "tb_long_gross",
                "tb_short_gross",
                "tb_long_net",
                "tb_short_net",
                "tb_long_exit_idx",
                "tb_short_exit_idx",
                "fwd_4bar_norm",
            }
            feature_cols = [c for c in data.columns if c not in exclude_cols]

            # Valid target rows (exclude trailing rows without outcomes, and warm-up NaNs)
            valid_mask = (
                data["tb_long_net"].notna()
                & data["tb_short_net"].notna()
                & data["fwd_4bar_norm"].notna()
                & data["own_rv_ratio_20_60"].notna()
            )
            df_clean = data.loc[valid_mask].reset_index(drop=True)

            is_mask = df_clean["time"] < IS_END
            va_mask = (df_clean["time"] >= IS_END) & (df_clean["time"] < VALID_END)
            ho_mask = df_clean["time"] >= VALID_END

            X_is = df_clean.loc[is_mask, feature_cols]
            X_va = df_clean.loc[va_mask, feature_cols]
            X_ho = df_clean.loc[ho_mask, feature_cols]

            y_long_is = (df_clean.loc[is_mask, "tb_long_gross"] > 0).astype(int).to_numpy()
            y_short_is = (df_clean.loc[is_mask, "tb_short_gross"] > 0).astype(int).to_numpy()
            y_long_va = (df_clean.loc[va_mask, "tb_long_gross"] > 0).astype(int).to_numpy()
            y_short_va = (df_clean.loc[va_mask, "tb_short_gross"] > 0).astype(int).to_numpy()
            y_long_ho = (df_clean.loc[ho_mask, "tb_long_gross"] > 0).astype(int).to_numpy()
            y_short_ho = (df_clean.loc[ho_mask, "tb_short_gross"] > 0).astype(int).to_numpy()

            y_reg_is = df_clean.loc[is_mask, "fwd_4bar_norm"].to_numpy()
            y_reg_va = df_clean.loc[va_mask, "fwd_4bar_norm"].to_numpy()
            y_reg_ho = df_clean.loc[ho_mask, "fwd_4bar_norm"].to_numpy()

            tb_l_va = df_clean.loc[va_mask, "tb_long_net"].to_numpy()
            tb_s_va = df_clean.loc[va_mask, "tb_short_net"].to_numpy()
            ex_l_va = df_clean.loc[va_mask, "tb_long_exit_idx"].to_numpy()
            ex_s_va = df_clean.loc[va_mask, "tb_short_exit_idx"].to_numpy()
            # Re-index exit_idx relative to slice start
            va_offset = int(np.where(va_mask)[0][0])
            ex_l_va_rel = np.where(ex_l_va >= 0, ex_l_va - va_offset, -1)
            ex_s_va_rel = np.where(ex_s_va >= 0, ex_s_va - va_offset, -1)

            tb_l_ho = df_clean.loc[ho_mask, "tb_long_net"].to_numpy()
            tb_s_ho = df_clean.loc[ho_mask, "tb_short_net"].to_numpy()
            ex_l_ho = df_clean.loc[ho_mask, "tb_long_exit_idx"].to_numpy()
            ex_s_ho = df_clean.loc[ho_mask, "tb_short_exit_idx"].to_numpy()
            ho_offset = int(np.where(ho_mask)[0][0])
            ex_l_ho_rel = np.where(ex_l_ho >= 0, ex_l_ho - ho_offset, -1)
            ex_s_ho_rel = np.where(ex_s_ho >= 0, ex_s_ho - ho_offset, -1)

            # 1) HistGradientBoostingClassifier (shallow)
            # 2) LogisticRegression (L2)
            clf_factories = {
                "HistGB": lambda: HistGradientBoostingClassifier(
                    max_depth=3,
                    min_samples_leaf=50,
                    l2_regularization=1.0,
                    max_iter=150,
                    learning_rate=0.05,
                    random_state=RANDOM_STATE,
                ),
                "LogReg_L2": lambda: Pipeline(
                    [
                        ("imp", SimpleImputer(strategy="median")),
                        ("sc", StandardScaler()),
                        (
                            "clf",
                            LogisticRegression(C=0.1, max_iter=1000, random_state=RANDOM_STATE),
                        ),
                    ]
                ),
            }

            for m_name, make_clf in clf_factories.items():
                clf_l = make_clf()
                clf_s = make_clf()
                clf_l.fit(X_is, y_long_is)
                clf_s.fit(X_is, y_short_is)

                p_l_va = clf_l.predict_proba(X_va)[:, 1]
                p_s_va = clf_s.predict_proba(X_va)[:, 1]
                p_l_ho = clf_l.predict_proba(X_ho)[:, 1]
                p_s_ho = clf_s.predict_proba(X_ho)[:, 1]

                auc_va = 0.5 * (safe_auc(y_long_va, p_l_va) + safe_auc(y_short_va, p_s_va))
                auc_ho = 0.5 * (safe_auc(y_long_ho, p_l_ho) + safe_auc(y_short_ho, p_s_ho))
                ic_va = safe_spearman(p_l_va - p_s_va, y_reg_va)
                ic_ho = safe_spearman(p_l_ho - p_s_ho, y_reg_ho)

                thr, m_va = tune_threshold_classifier(
                    p_l_va, p_s_va, tb_l_va, tb_s_va, ex_l_va_rel, ex_s_va_rel, min_trades_valid
                )

                sig_ho = np.zeros(len(p_l_ho), dtype=int)
                if thr > 0:
                    sig_ho[(p_l_ho >= thr) & (p_l_ho >= p_s_ho)] = 1
                    sig_ho[(p_s_ho >= thr) & (p_s_ho > p_l_ho)] = -1
                else:
                    sig_ho = np.where(p_l_ho >= p_s_ho, 1, -1)

                m_ho = simulate_non_overlapping(
                    sig_ho, tb_l_ho, tb_s_ho, ex_l_ho_rel, ex_s_ho_rel
                )

                for sp_label, auc_v, ic_v, met in [
                    ("VALID", auc_va, ic_va, m_va),
                    ("HOLDOUT", auc_ho, ic_ho, m_ho),
                ]:
                    results_rows.append(
                        {
                            "symbol": sym,
                            "tf": tf_name,
                            "model": m_name,
                            "split": sp_label,
                            "thr": thr,
                            "auc": auc_v,
                            "rank_ic": ic_v,
                            "n_trades": met.n_trades,
                            "win_rate": met.win_rate,
                            "pf": met.pf,
                            "net_expr": met.net_expr,
                            "max_dd": met.max_dd,
                            "t_stat": met.t_stat,
                            "total_r": met.total_r,
                        }
                    )

                # Permutation importance on VALID (for HistGB and LogReg_L2 Long model)
                perm = permutation_importance(
                    clf_l,
                    X_va,
                    y_long_va,
                    scoring="roc_auc",
                    n_repeats=5,
                    random_state=RANDOM_STATE,
                )
                order = np.argsort(perm.importances_mean)[::-1][:10]
                for rank_i, idx in enumerate(order, start=1):
                    importance_rows.append(
                        {
                            "symbol": sym,
                            "tf": tf_name,
                            "model": m_name,
                            "rank": rank_i,
                            "feature": feature_cols[idx],
                            "importance": float(perm.importances_mean[idx]),
                        }
                    )

            # 3) Ridge Regression on continuous 4-bar vol-normalized return
            ridge = Pipeline(
                [
                    ("imp", SimpleImputer(strategy="median")),
                    ("sc", StandardScaler()),
                    ("reg", Ridge(alpha=100.0, random_state=RANDOM_STATE)),
                ]
            )
            ridge.fit(X_is, y_reg_is)
            pred_va = ridge.predict(X_va)
            pred_ho = ridge.predict(X_ho)

            ic_va_r = safe_spearman(pred_va, y_reg_va)
            ic_ho_r = safe_spearman(pred_ho, y_reg_ho)

            thr_r, m_va_r = tune_threshold_ridge(
                pred_va, tb_l_va, tb_s_va, ex_l_va_rel, ex_s_va_rel, min_trades_valid
            )
            sig_ho_r = np.zeros(len(pred_ho), dtype=int)
            if thr_r > 0:
                sig_ho_r[pred_ho >= thr_r] = 1
                sig_ho_r[pred_ho <= -thr_r] = -1
            else:
                sig_ho_r = np.where(pred_ho >= 0, 1, -1)

            m_ho_r = simulate_non_overlapping(
                sig_ho_r, tb_l_ho, tb_s_ho, ex_l_ho_rel, ex_s_ho_rel
            )

            for sp_label, ic_v, met in [
                ("VALID", ic_va_r, m_va_r),
                ("HOLDOUT", ic_ho_r, m_ho_r),
            ]:
                results_rows.append(
                    {
                        "symbol": sym,
                        "tf": tf_name,
                        "model": "Ridge",
                        "split": sp_label,
                        "thr": thr_r,
                        "auc": float("nan"),
                        "rank_ic": ic_v,
                        "n_trades": met.n_trades,
                        "win_rate": met.win_rate,
                        "pf": met.pf,
                        "net_expr": met.net_expr,
                        "max_dd": met.max_dd,
                        "t_stat": met.t_stat,
                        "total_r": met.total_r,
                    }
                )

            perm_r = permutation_importance(
                ridge,
                X_va,
                y_reg_va,
                scoring="neg_mean_squared_error",
                n_repeats=5,
                random_state=RANDOM_STATE,
            )
            order_r = np.argsort(perm_r.importances_mean)[::-1][:10]
            for rank_i, idx in enumerate(order_r, start=1):
                importance_rows.append(
                    {
                        "symbol": sym,
                        "tf": tf_name,
                        "model": "Ridge",
                        "rank": rank_i,
                        "feature": feature_cols[idx],
                        "importance": float(perm_r.importances_mean[idx]),
                    }
                )

            print(
                f"Done {sym} {tf_name}: IS={int(is_mask.sum())} "
                f"VALID={int(va_mask.sum())} HOLDOUT={int(ho_mask.sum())} "
                f"feats={len(feature_cols)}"
            )

    return results_rows, importance_rows


def write_report(results_rows: list[dict], importance_rows: list[dict]) -> None:
    res_df = pd.DataFrame(results_rows)
    imp_df = pd.DataFrame(importance_rows)

    hdr = (
        "| Symbol | TF | Model | Split | Thr | AUC | Rank IC | N | WinRate% "
        "| PF | Net ExpR | MaxDD (R) | t-stat | Total R |"
    )
    sep = "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
    lines: list[str] = [
        "# ML Multi-Asset & Exogenous Macro Fusion Lab Report",
        "",
        "## Experimental Setup (Zero Lookahead)",
        "- **Targets**: `XAUUSD`, `GER40`, `USA100` at `H4` (MaxHold=6 bars / 24h) "
        "and `D1` (MaxHold=5 bars / 5d)",
        "- **Triple-Barrier**: `SL = 1.5 * ATR14`, `TP = 3.0 * ATR14` "
        "(conservative SL-first on same-bar hit; entry at `open[t+1]`)",
        "- **Regression Target**: Forward 4-bar vol-normalized return "
        "`(close[t+4] - open[t+1]) / ATR14[t]`",
        "- **Features**: Own-symbol realized/EWMA vol ratios, bar microstructure, "
        "cyclical sin/cos; 6 cross-assets (`XAGUSD, EURUSD, USDJPY, USA500, USOIL.S, BTCUSD`); "
        "Yahoo macro (`DXY, US10Y, VIX, GC=F`) aligned strictly `t-1` before bar `t`. "
        "**NO classic RSI/MACD.**",
        "- **Splits**: `IS < 2024-01-01` | `VALID 2024-01-01..2025-06-30` "
        "| `HOLDOUT >= 2025-07-01`",
        "- **Execution Costs**: Actual bar median spread + 15% slippage "
        "+ overnight swap (`_spec.csv`, triple Wednesday swap).",
        "",
        "## OOS Performance Summary (VALID vs HOLDOUT)",
        "",
        hdr,
        sep,
    ]

    for _, r in res_df.iterrows():
        auc_s = f"{r['auc']:.3f}" if np.isfinite(r["auc"]) else "-"
        lines.append(
            f"| {r['symbol']} | {r['tf']} | {r['model']} | {r['split']} | {r['thr']:.2f} | "
            f"{auc_s} | {r['rank_ic']:+.4f} | {int(r['n_trades'])} | {r['win_rate']:.1f}% | "
            f"{r['pf']:.2f} | {r['net_expr']:+.3f} | {r['max_dd']:.2f} | "
            f"{r['t_stat']:+.2f} | {r['total_r']:+.2f} |"
        )

    lines.extend(["", "## Top-10 Permutation Feature Importances on VALID (HistGB)", ""])
    hist_imp = imp_df[imp_df["model"] == "HistGB"]
    for (sym, tf), grp in hist_imp.groupby(["symbol", "tf"], sort=False):
        lines.append(f"### {sym} ({tf})")
        lines.append("| Rank | Feature | Mean AUC Drop |")
        lines.append("|---:|---|---:|")
        for _, ir in grp.iterrows():
            lines.append(f"| {int(ir['rank'])} | `{ir['feature']}` | {ir['importance']:+.5f} |")
        lines.append("")

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    results_rows, importance_rows = run_experiment()
    write_report(results_rows, importance_rows)
    print(f"Saved report to {REPORT_PATH}")


if __name__ == "__main__":
    main()
