#!/usr/bin/env python3
"""M5 Fast-Scalp ML Experiment on the 5 Lowest-Cost MT5 Pairs.

Targets: GER40, USA100, XAUUSD, USA500, EURUSD at M5 (resampled from M1).
Splits (broker server time = UTC+2):
  - IS:      < 2024-01-01
  - VALID:   2024-01-01 .. 2025-06-30
  - HOLDOUT: >= 2025-07-01 (evaluated ONCE)

Strict zero-lookahead pipeline:
  - Causal M5 features during active hours 09:00..21:00 (09 <= hour < 21).
  - Cross-asset M5 lag-1 returns (USA500, EURUSD, XAUUSD, BTCUSD).
  - Triple-Barrier target: SL = 1.5 * ATR_M5, TP = 2.5 * ATR_M5, MaxHold = 9 bars (45m),
    entry at open[t+1], conservative SL-first.
  - Models: HistGradientBoostingClassifier (max_depth=3, min_samples_leaf=100,
    l2_regularization=1.0) and LogisticRegression (L2).
  - Threshold tuning on VALID: thr in [0.55, 0.60, 0.65, 0.70] requiring N_VALID >= 100
    and Net ExpR > 0, net of 1.0x actual entry bar spread + 15% slippage.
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
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "lab_scalp_ml_m5.md"

TARGETS = ["GER40", "USA100", "XAUUSD", "USA500", "EURUSD"]
CROSS_ASSETS = ["USA500", "EURUSD", "XAUUSD", "BTCUSD"]

IS_END = pd.Timestamp("2024-01-01", tz="UTC")
VALID_END = pd.Timestamp("2025-07-01", tz="UTC")

SL_ATR = 1.5
TP_ATR = 2.5
MAX_HOLD = 9
SLIP_FRAC = 0.15
ACTIVE_START_HOUR = 9
ACTIVE_END_HOUR = 21
THRESHOLDS = [0.55, 0.60, 0.65, 0.70]
MIN_TRADES_VALID = 100
RANDOM_STATE = 42


@dataclass
class TradeMetrics:
    n_trades: int
    win_rate: float
    pf: float
    net_expr: float
    t_stat: float
    p_value: float
    total_r: float
    max_dd: float


def load_point(symbol: str) -> float:
    df = pd.read_csv(DATA_DIR / f"{symbol}_spec.csv").set_index("key")["value"]
    return float(df["point"])


def load_m5_ohlc(symbol: str) -> pd.DataFrame:
    """Load M1 CSV and resample strictly to M5 OHLCV + median spread."""
    df = pd.read_csv(
        DATA_DIR / f"{symbol}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "tick_volume", "spread"],
    )
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    df = df.drop_duplicates("time").set_index("time").sort_index()
    agg = df.resample("5min", label="left", closed="left").agg(
        {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "tick_volume": "sum",
            "spread": "median",
        }
    )
    return agg.dropna(subset=["open", "high", "low", "close"]).reset_index()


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


def build_features(
    sym: str,
    m5_cache: dict[str, pd.DataFrame],
    cross_lag_cache: dict[str, pd.DataFrame],
) -> pd.DataFrame:
    """Build strictly causal M5 features on full M5 series before hour filtering."""
    df = m5_cache[sym].copy()
    eps = 1e-12

    df["atr14"] = compute_atr14(df)

    # Own-symbol multi-horizon returns (1, 2, 3, 6, 12 M5 bars)
    for k in [1, 2, 3, 6, 12]:
        df[f"ret_{k}"] = df["close"] / (df["close"].shift(k) + eps) - 1.0

    # Realized vol ratios
    vol_6 = df["ret_1"].rolling(6, min_periods=6).std()
    vol_12 = df["ret_1"].rolling(12, min_periods=12).std()
    vol_24 = df["ret_1"].rolling(24, min_periods=24).std()
    vol_48 = df["ret_1"].rolling(48, min_periods=48).std()
    df["vol_ratio_6_24"] = vol_6 / (vol_24 + eps)
    df["vol_ratio_12_48"] = vol_12 / (vol_48 + eps)

    # Bar range / ATR
    df["range_atr"] = (df["high"] - df["low"]) / (df["atr14"] + eps)

    # Close location (close - low) / (high - low)
    bar_range = df["high"] - df["low"]
    df["close_loc"] = np.where(bar_range > 0, (df["close"] - df["low"]) / (bar_range + eps), 0.5)

    # Tick volume causal z-score (48-bar = 4h rolling window)
    tv_mean = df["tick_volume"].rolling(48, min_periods=24).mean()
    tv_std = df["tick_volume"].rolling(48, min_periods=24).std()
    df["tick_vol_z"] = (df["tick_volume"] - tv_mean) / (tv_std + eps)

    # Spread / rolling median spread (288-bar = 24h causal window)
    med_spread = df["spread"].rolling(288, min_periods=24).median()
    df["spread_ratio"] = df["spread"] / (med_spread + eps)

    # Cyclical hour sin/cos
    hour_frac = df["time"].dt.hour + df["time"].dt.minute / 60.0
    df["hour_sin"] = np.sin(2.0 * np.pi * hour_frac / 24.0)
    df["hour_cos"] = np.cos(2.0 * np.pi * hour_frac / 24.0)

    # Cross-asset M5 lag-1 returns
    df = df.sort_values("time").reset_index(drop=True)
    for ca in CROSS_ASSETS:
        ca_df = cross_lag_cache[ca]
        df = pd.merge_asof(
            df,
            ca_df,
            on="time",
            direction="backward",
            tolerance=pd.Timedelta("15min"),
            allow_exact_matches=True,
        )

    return df


def compute_triple_barrier(df: pd.DataFrame, point: float) -> pd.DataFrame:
    """Compute causal Long & Short Triple-Barrier outcomes (SL=1.5 ATR, TP=2.5 ATR, MaxHold=9).

    Decision at close[t], entry at open[t+1], conservative SL-first.
    Stores exit_time (int64 seconds) for exact non-overlapping simulation after filtering.
    """
    n = len(df)
    opens = df["open"].to_numpy()
    highs = df["high"].to_numpy()
    lows = df["low"].to_numpy()
    closes = df["close"].to_numpy()
    atrs = df["atr14"].to_numpy()
    spreads = df["spread"].fillna(df["spread"].median()).to_numpy()
    ts_sec = df["time"].astype("int64").to_numpy() // 10**9

    tb_long_gross = np.full(n, np.nan)
    tb_short_gross = np.full(n, np.nan)
    tb_long_net = np.full(n, np.nan)
    tb_short_net = np.full(n, np.nan)
    tb_long_exit_ts = np.full(n, -1, dtype=np.int64)
    tb_short_exit_ts = np.full(n, -1, dtype=np.int64)

    tp_r_mult = TP_ATR / SL_ATR

    for i in range(n - MAX_HOLD - 1):
        atr = atrs[i]
        if not np.isfinite(atr) or atr <= 0:
            continue

        entry_idx = i + 1
        # Require contiguous or near-contiguous entry bar (<= 15m gap)
        if ts_sec[entry_idx] - ts_sec[i] > 900:
            continue

        entry_px = opens[entry_idx]
        r_unit = SL_ATR * atr
        if not np.isfinite(entry_px) or r_unit <= 0:
            continue

        spread_px = max(0.0, spreads[entry_idx]) * point
        cost_r = (spread_px * (1.0 + SLIP_FRAC)) / r_unit

        for direction, gross_arr, net_arr, exit_ts_arr in [
            (1, tb_long_gross, tb_long_net, tb_long_exit_ts),
            (-1, tb_short_gross, tb_short_net, tb_short_exit_ts),
        ]:
            sl_px = entry_px - direction * SL_ATR * atr
            tp_px = entry_px + direction * TP_ATR * atr
            exit_idx = i + MAX_HOLD
            gross_r = direction * (closes[exit_idx] - entry_px) / r_unit

            for k in range(entry_idx, i + MAX_HOLD + 1):
                if direction == 1:
                    hit_sl = lows[k] <= sl_px
                    hit_tp = highs[k] >= tp_px
                else:
                    hit_sl = highs[k] >= sl_px
                    hit_tp = lows[k] <= tp_px

                if hit_sl:
                    gross_r = -1.0
                    exit_idx = k
                    break
                if hit_tp:
                    gross_r = tp_r_mult
                    exit_idx = k
                    break

            gross_arr[i] = gross_r
            net_arr[i] = gross_r - cost_r
            exit_ts_arr[i] = ts_sec[exit_idx]

    out = df.copy()
    out["ts_sec"] = ts_sec
    out["tb_long_gross"] = tb_long_gross
    out["tb_short_gross"] = tb_short_gross
    out["tb_long_net"] = tb_long_net
    out["tb_short_net"] = tb_short_net
    out["tb_long_exit_ts"] = tb_long_exit_ts
    out["tb_short_exit_ts"] = tb_short_exit_ts
    return out


def simulate_non_overlapping(
    signals: np.ndarray,
    ts_sec: np.ndarray,
    tb_long_net: np.ndarray,
    tb_short_net: np.ndarray,
    exit_ts_long: np.ndarray,
    exit_ts_short: np.ndarray,
) -> TradeMetrics:
    """Simulate non-overlapping trades using exact exit timestamps."""
    trade_rs: list[float] = []
    next_allowed_ts = -1

    for i in range(len(signals)):
        if ts_sec[i] < next_allowed_ts:
            continue
        sig = signals[i]
        if sig == 1 and np.isfinite(tb_long_net[i]) and exit_ts_long[i] > ts_sec[i]:
            trade_rs.append(float(tb_long_net[i]))
            next_allowed_ts = int(exit_ts_long[i])
        elif sig == -1 and np.isfinite(tb_short_net[i]) and exit_ts_short[i] > ts_sec[i]:
            trade_rs.append(float(tb_short_net[i]))
            next_allowed_ts = int(exit_ts_short[i])

    if len(trade_rs) == 0:
        return TradeMetrics(0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0)

    arr = np.array(trade_rs, dtype=np.float64)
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
    max_dd = float((peak[1:] - eq).max()) if len(eq) else 0.0

    if len(arr) >= 2 and arr.std(ddof=1) > 0:
        res = stats.ttest_1samp(arr, 0.0)
        t_stat = float(res.statistic)
        p_value = float(res.pvalue)
    else:
        t_stat = 0.0
        p_value = 1.0

    return TradeMetrics(
        n_trades=len(arr),
        win_rate=win_rate,
        pf=pf,
        net_expr=net_expr,
        t_stat=t_stat,
        p_value=p_value,
        total_r=total_r,
        max_dd=max_dd,
    )


def build_signals(p_long: np.ndarray, p_short: np.ndarray, thr: float) -> np.ndarray:
    sig = np.zeros(len(p_long), dtype=np.int8)
    long_mask = (p_long >= thr) & (p_long >= p_short)
    short_mask = (p_short >= thr) & (p_short > p_long)
    sig[long_mask] = 1
    sig[short_mask] = -1
    return sig


def safe_auc(y_true: np.ndarray, y_score: np.ndarray) -> float:
    mask = np.isfinite(y_true) & np.isfinite(y_score)
    if mask.sum() < 10 or len(np.unique(y_true[mask])) < 2:
        return 0.5
    return float(roc_auc_score(y_true[mask], y_score[mask]))


def make_model(model_name: str):
    if model_name == "HGBC":
        return HistGradientBoostingClassifier(
            max_depth=3,
            min_samples_leaf=100,
            l2_regularization=1.0,
            random_state=RANDOM_STATE,
        )
    if model_name == "LogReg":
        return Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(C=1.0, max_iter=1000, random_state=RANDOM_STATE)),
            ]
        )
    raise ValueError(f"Unknown model_name: {model_name}")


def run_experiment() -> tuple[list[dict], list[dict], list[dict]]:
    m5_cache = {sym: load_m5_ohlc(sym) for sym in sorted(set(TARGETS + CROSS_ASSETS))}
    cross_lag_cache: dict[str, pd.DataFrame] = {}
    eps = 1e-12
    for ca in CROSS_ASSETS:
        cdf = m5_cache[ca][["time", "close"]].copy()
        cdf[f"cross_{ca}_ret1_lag1"] = (cdf["close"] / (cdf["close"].shift(1) + eps) - 1.0).shift(1)
        cross_lag_cache[ca] = cdf[["time", f"cross_{ca}_ret1_lag1"]].sort_values("time")

    feature_cols = [
        "ret_1",
        "ret_2",
        "ret_3",
        "ret_6",
        "ret_12",
        "vol_ratio_6_24",
        "vol_ratio_12_48",
        "range_atr",
        "close_loc",
        "tick_vol_z",
        "spread_ratio",
        "hour_sin",
        "hour_cos",
    ] + [f"cross_{ca}_ret1_lag1" for ca in CROSS_ASSETS]

    summary_rows: list[dict] = []
    sweep_rows: list[dict] = []
    importance_rows: list[dict] = []

    for sym in TARGETS:
        point = load_point(sym)
        feat_df = build_features(sym, m5_cache, cross_lag_cache)
        data = compute_triple_barrier(feat_df, point)

        # Active hours 09:00..21:00 and valid targets/features
        hours = data["time"].dt.hour
        active_mask = (hours >= ACTIVE_START_HOUR) & (hours < ACTIVE_END_HOUR)
        valid_mask = (
            active_mask
            & data["tb_long_net"].notna()
            & data["tb_short_net"].notna()
            & data["vol_ratio_12_48"].notna()
            & data["spread_ratio"].notna()
        )
        df_clean = data.loc[valid_mask].reset_index(drop=True)

        is_mask = df_clean["time"] < IS_END
        va_mask = (df_clean["time"] >= IS_END) & (df_clean["time"] < VALID_END)
        ho_mask = df_clean["time"] >= VALID_END

        X_is = df_clean.loc[is_mask, feature_cols]
        X_va = df_clean.loc[va_mask, feature_cols]
        X_ho = df_clean.loc[ho_mask, feature_cols]

        y_l_is = (df_clean.loc[is_mask, "tb_long_gross"] > 0).astype(int).to_numpy()
        y_s_is = (df_clean.loc[is_mask, "tb_short_gross"] > 0).astype(int).to_numpy()
        y_l_va = (df_clean.loc[va_mask, "tb_long_gross"] > 0).astype(int).to_numpy()
        y_s_va = (df_clean.loc[va_mask, "tb_short_gross"] > 0).astype(int).to_numpy()
        y_l_ho = (df_clean.loc[ho_mask, "tb_long_gross"] > 0).astype(int).to_numpy()
        y_s_ho = (df_clean.loc[ho_mask, "tb_short_gross"] > 0).astype(int).to_numpy()

        ts_va = df_clean.loc[va_mask, "ts_sec"].to_numpy()
        tb_l_va = df_clean.loc[va_mask, "tb_long_net"].to_numpy()
        tb_s_va = df_clean.loc[va_mask, "tb_short_net"].to_numpy()
        ex_l_va = df_clean.loc[va_mask, "tb_long_exit_ts"].to_numpy()
        ex_s_va = df_clean.loc[va_mask, "tb_short_exit_ts"].to_numpy()

        ts_ho = df_clean.loc[ho_mask, "ts_sec"].to_numpy()
        tb_l_ho = df_clean.loc[ho_mask, "tb_long_net"].to_numpy()
        tb_s_ho = df_clean.loc[ho_mask, "tb_short_net"].to_numpy()
        ex_l_ho = df_clean.loc[ho_mask, "tb_long_exit_ts"].to_numpy()
        ex_s_ho = df_clean.loc[ho_mask, "tb_short_exit_ts"].to_numpy()

        for model_name in ["HGBC", "LogReg"]:
            clf_l = make_model(model_name)
            clf_s = make_model(model_name)
            clf_l.fit(X_is, y_l_is)
            clf_s.fit(X_is, y_s_is)

            p_l_va = clf_l.predict_proba(X_va)[:, 1]
            p_s_va = clf_s.predict_proba(X_va)[:, 1]
            auc_l_va = safe_auc(y_l_va, p_l_va)
            auc_s_va = safe_auc(y_s_va, p_s_va)
            auc_va = 0.5 * (auc_l_va + auc_s_va)

            p_l_ho = clf_l.predict_proba(X_ho)[:, 1]
            p_s_ho = clf_s.predict_proba(X_ho)[:, 1]
            auc_l_ho = safe_auc(y_l_ho, p_l_ho)
            auc_s_ho = safe_auc(y_s_ho, p_s_ho)
            auc_ho = 0.5 * (auc_l_ho + auc_s_ho)

            best_thr: float | None = None
            best_t = -1e9
            best_va_m: TradeMetrics | None = None

            for thr in THRESHOLDS:
                sig_va = build_signals(p_l_va, p_s_va, thr)
                m_va = simulate_non_overlapping(
                    sig_va, ts_va, tb_l_va, tb_s_va, ex_l_va, ex_s_va
                )
                passed = (m_va.n_trades >= MIN_TRADES_VALID) and (m_va.net_expr > 0.0)
                sweep_rows.append(
                    {
                        "symbol": sym,
                        "model": model_name,
                        "thr": thr,
                        "n_va": m_va.n_trades,
                        "wr_va": m_va.win_rate,
                        "pf_va": m_va.pf,
                        "expr_va": m_va.net_expr,
                        "t_va": m_va.t_stat,
                        "p_va": m_va.p_value,
                        "passed": passed,
                    }
                )
                if passed and m_va.t_stat > best_t:
                    best_t = m_va.t_stat
                    best_thr = thr
                    best_va_m = m_va

            if best_thr is not None and best_va_m is not None:
                sig_ho = build_signals(p_l_ho, p_s_ho, best_thr)
                ho_m = simulate_non_overlapping(
                    sig_ho, ts_ho, tb_l_ho, tb_s_ho, ex_l_ho, ex_s_ho
                )
                gate = "PASS"
                thr_str = f"{best_thr:.2f}"
                va_m = best_va_m
            else:
                gate = "FAIL"
                thr_str = "-"
                va_m = TradeMetrics(0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0)
                ho_m = TradeMetrics(0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0)

            summary_rows.append(
                {
                    "symbol": sym,
                    "model": model_name,
                    "gate": gate,
                    "thr": thr_str,
                    "auc_va": auc_va,
                    "auc_l_va": auc_l_va,
                    "auc_s_va": auc_s_va,
                    "n_va": va_m.n_trades,
                    "wr_va": va_m.win_rate,
                    "pf_va": va_m.pf,
                    "expr_va": va_m.net_expr,
                    "t_va": va_m.t_stat,
                    "p_va": va_m.p_value,
                    "auc_ho": auc_ho,
                    "auc_l_ho": auc_l_ho,
                    "auc_s_ho": auc_s_ho,
                    "n_ho": ho_m.n_trades,
                    "wr_ho": ho_m.win_rate,
                    "pf_ho": ho_m.pf,
                    "expr_ho": ho_m.net_expr,
                    "t_ho": ho_m.t_stat,
                    "p_ho": ho_m.p_value,
                    "n_is": int(is_mask.sum()),
                    "n_va_bars": int(va_mask.sum()),
                    "n_ho_bars": int(ho_mask.sum()),
                }
            )

            # Permutation importance on VALID for HGBC
            if model_name == "HGBC":
                perm_l = permutation_importance(
                    clf_l,
                    X_va,
                    y_l_va,
                    scoring="roc_auc",
                    n_repeats=5,
                    random_state=RANDOM_STATE,
                    n_jobs=-1,
                )
                perm_s = permutation_importance(
                    clf_s,
                    X_va,
                    y_s_va,
                    scoring="roc_auc",
                    n_repeats=5,
                    random_state=RANDOM_STATE,
                    n_jobs=-1,
                )
                mean_imp = 0.5 * (perm_l.importances_mean + perm_s.importances_mean)
                order = np.argsort(mean_imp)[::-1][:10]
                for rank, idx in enumerate(order, start=1):
                    importance_rows.append(
                        {
                            "symbol": sym,
                            "rank": rank,
                            "feature": feature_cols[idx],
                            "imp_mean": float(mean_imp[idx]),
                            "imp_long": float(perm_l.importances_mean[idx]),
                            "imp_short": float(perm_s.importances_mean[idx]),
                        }
                    )

    return summary_rows, sweep_rows, importance_rows


def write_report(
    summary_rows: list[dict],
    sweep_rows: list[dict],
    importance_rows: list[dict],
) -> None:
    lines: list[str] = []
    lines.append("# M5 Fast-Scalp ML Experiment (`exp_scalp_ml_m5`)")
    lines.append("")
    lines.append("## Setup")
    lines.append("- **Targets**: `GER40, USA100, XAUUSD, USA500, EURUSD` @ M5 (resampled from M1)")
    lines.append("- **Active Hours**: `09:00..21:00` broker server time (`09 <= hour < 21`)")
    lines.append(
        "- **Splits**: `IS (< 2024-01-01)`, `VALID (2024-01-01 .. 2025-06-30)`, "
        "`HOLDOUT (>= 2025-07-01)`"
    )
    lines.append(
        "- **Triple-Barrier**: `SL = 1.5 * ATR_M5`, `TP = 2.5 * ATR_M5` (`+1.667R`), "
        "`MaxHold = 9 bars (45m)`, entry at `open[t+1]`, conservative SL-first"
    )
    lines.append(
        "- **Costs**: `1.0x` actual entry M5 median spread + `15%` slippage "
        "(`1.15 * spread * point / (1.5 * ATR)`)"
    )
    lines.append(
        "- **Models**: `HistGradientBoostingClassifier(max_depth=3, min_samples_leaf=100, "
        "l2_regularization=1.0)` and `LogisticRegression(L2)`"
    )
    lines.append(
        "- **VALID Gate**: `thr in [0.55, 0.60, 0.65, 0.70]` maximizing `t-stat` "
        "subject to `N_VALID >= 100` & `Net ExpR > 0`"
    )
    lines.append("")

    # Dataset sizes
    lines.append("## Sample Counts (Active M5 Bars)")
    lines.append("| Symbol | IS Bars | VALID Bars | HOLDOUT Bars |")
    lines.append("|---|---:|---:|---:|")
    seen = set()
    for r in summary_rows:
        if r["symbol"] in seen:
            continue
        seen.add(r["symbol"])
        lines.append(
            f"| {r['symbol']} | {r['n_is']:,} | {r['n_va_bars']:,} | {r['n_ho_bars']:,} |"
        )
    lines.append("")

    # Main summary
    lines.append("## Main Results (VALID Gate & HOLDOUT Evaluation)")
    lines.append(
        "| Symbol | Model | Gate | Thr | VALID AUC | VALID N | VALID WR% | VALID PF | "
        "VALID Net ExpR | VALID t-stat | VALID p-val | HOLDOUT AUC | HOLDOUT N | "
        "HOLDOUT WR% | HOLDOUT PF | HOLDOUT Net ExpR | HOLDOUT t-stat | HOLDOUT p-val |"
    )
    lines.append(
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
    )
    for r in summary_rows:
        if r["gate"] == "PASS":
            lines.append(
                f"| {r['symbol']} | {r['model']} | PASS | {r['thr']} | "
                f"{r['auc_va']:.4f} | {r['n_va']} | {r['wr_va']:.1f}% | {r['pf_va']:.2f} | "
                f"{r['expr_va']:+.4f} | {r['t_va']:+.2f} | {r['p_va']:.4g} | "
                f"{r['auc_ho']:.4f} | {r['n_ho']} | {r['wr_ho']:.1f}% | {r['pf_ho']:.2f} | "
                f"{r['expr_ho']:+.4f} | {r['t_ho']:+.2f} | {r['p_ho']:.4g} |"
            )
        else:
            lines.append(
                f"| {r['symbol']} | {r['model']} | FAIL | - | "
                f"{r['auc_va']:.4f} | 0 | - | - | - | - | - | "
                f"{r['auc_ho']:.4f} | 0 | - | - | - | - | - |"
            )
    lines.append("")

    # VALID threshold sweep
    lines.append("## VALID Threshold Sweep (`thr in [0.55, 0.60, 0.65, 0.70]`)")
    lines.append("| Symbol | Model | Thr | N | WR% | PF | Net ExpR | t-stat | p-val | Gate |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for s in sweep_rows:
        g = "PASS" if s["passed"] else "FAIL"
        lines.append(
            f"| {s['symbol']} | {s['model']} | {s['thr']:.2f} | {s['n_va']} | "
            f"{s['wr_va']:.1f}% | {s['pf_va']:.2f} | {s['expr_va']:+.4f} | "
            f"{s['t_va']:+.2f} | {s['p_va']:.4g} | {g} |"
        )
    lines.append("")

    # Top-10 permutation importances
    lines.append("## Top-10 Permutation Importances (HGBC on VALID, ROC-AUC Drop)")
    for sym in TARGETS:
        lines.append(f"### {sym}")
        lines.append("| Rank | Feature | Mean AUC Drop | Long AUC Drop | Short AUC Drop |")
        lines.append("|---:|---|---:|---:|---:|")
        for imp in [x for x in importance_rows if x["symbol"] == sym]:
            lines.append(
                f"| {imp['rank']} | `{imp['feature']}` | {imp['imp_mean']:+.5f} | "
                f"{imp['imp_long']:+.5f} | {imp['imp_short']:+.5f} |"
            )
        lines.append("")

    # Diagnosis & Next Methodology
    n_pass = sum(1 for r in summary_rows if r["gate"] == "PASS")
    n_ho_pos = sum(1 for r in summary_rows if r["gate"] == "PASS" and r["expr_ho"] > 0)
    va_aucs = [r["auc_va"] for r in summary_rows]
    ho_aucs = [r["auc_ho"] for r in summary_rows]
    lines.append("## Diagnosis & Next Methodology")
    lines.append(
        f"- **Summary**: {n_pass} / {len(summary_rows)} (symbol, model) pairs passed the "
        f"VALID gate (`N_VALID >= 100` & `Net ExpR > 0`), and {n_ho_pos} / {n_pass} "
        f"passing pairs remained positive on HOLDOUT."
    )
    lines.append(
        f"- **Discriminative Power vs Cost**: Observed VALID mean AUC ranged from "
        f"{min(va_aucs):.4f} to {max(va_aucs):.4f} (HOLDOUT: {min(ho_aucs):.4f} to "
        f"{max(ho_aucs):.4f}). At M5 with `1.0x` actual spread + `15%` slippage against "
        f"`1.5 * ATR_M5` risk units, high-conviction probability thresholds (`>= 0.55`) "
        f"must overcome both weak directional separability and spread-to-ATR drag."
    )
    lines.append(
        "- **Next Methodology**: (1) Test limit/pullback entry execution or tighter "
        "spread regimes (`spread_ratio < 1.0` during peak London/NY overlap), (2) test "
        "M15/H1 horizons where `ATR` is larger relative to spread, or (3) apply ML "
        "gating on pre-screened structural setups (e.g., session-open breakouts or "
        "cross-asset impulse shocks) rather than unconditional M5 bars."
    )
    lines.append("")

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    summary_rows, sweep_rows, importance_rows = run_experiment()
    write_report(summary_rows, sweep_rows, importance_rows)
    print(f"Wrote report to {REPORT_PATH}")
    for r in summary_rows:
        print(
            f"{r['symbol']:6s} {r['model']:6s} gate={r['gate']:4s} thr={r['thr']:>4s} "
            f"VA(AUC={r['auc_va']:.4f}, N={r['n_va']}, "
            f"ExpR={r['expr_va']:+.4f}, t={r['t_va']:+.2f}) "
            f"HO(AUC={r['auc_ho']:.4f}, N={r['n_ho']}, "
            f"ExpR={r['expr_ho']:+.4f}, t={r['t_ho']:+.2f})"
        )


if __name__ == "__main__":
    main()
