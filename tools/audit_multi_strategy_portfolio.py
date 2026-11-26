#!/usr/bin/env python3
"""Phase 1B: Multi-Strategy Portfolio Integration, News-Blackout Filter & Block Bootstrap.

Replicates the 5 v14 survivor strategies with zero lookahead:
  1. D1 LO_Top2_VolTgt10      (11-asset cross-sectional rotation)
  2. S3_Donch48 USA100 H1     (vol-compression breakout)
  3. S1_Cont BTCUSD H1        (shock continuation)
  4. S2_Trail2.0 XAUUSD H4    (vol-regime switch)
  5. USA100 H4 LogReg_L2      (ML macro + cross-asset fusion)

Tests:
  - Individual strategy verification (IS / VALID / HOLDOUT) vs v14
  - Causal News-Blackout filter (data/calendar.csv: USD importance==3, +/-15m,
    aligned from UTC to Europe/Athens broker server time) + XAUUSD rollover gate (23..00)
  - Pairwise daily return correlation matrix (VALID+HOLDOUT and HOLDOUT)
  - Combined portfolio: Equal-Weight, Causal Inverse-Vol (60d -> 10% VT),
    Causal ERC (60d -> 10% VT), plus 1x / 2x / 3x execution cost stress test
  - 1,000-path Politis-Romano Stationary Block Bootstrap (L=10d, seed=42) on HOLDOUT

Output:
  - reports/audit_multi_strategy_portfolio.md
"""

from __future__ import annotations

import math
import sys
import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import optimize, stats
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import exp_cross_sectional as ecs  # noqa: E402
import exp_ml_fusion as emf  # noqa: E402
import exp_multi_atr_convexity as ema  # noqa: E402

DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "audit_multi_strategy_portfolio.md"

IS_END = pd.Timestamp("2024-01-01")
VALID_END = pd.Timestamp("2025-07-01")
RISK_PER_TRADE = 0.01  # 1% equity risk per 1R for trade-based strategies
ANN_FACTOR = 252


@dataclass
class TradeRecord:
    entry_ts: pd.Timestamp
    exit_ts: pd.Timestamp
    entry_idx: int
    exit_idx: int
    net_r: float
    gross_r: float
    cost_r: float
    swap_r: float


# ---------------------------------------------------------------------------
# 1. Causal News-Blackout & Session/Spread Gates
# ---------------------------------------------------------------------------


def load_usd_high_impact_news_athens() -> np.ndarray:
    """Load USD importance==3 events from calendar.csv converted to Europe/Athens naive time."""
    cal = pd.read_csv(DATA_DIR / "calendar.csv", usecols=["time", "currency", "importance"])
    usd3 = cal[(cal["currency"] == "USD") & (cal["importance"] == 3)].copy()
    dt_athens = (
        pd.to_datetime(usd3["time"], unit="s", utc=True)
        .dt.tz_convert("Europe/Athens")
        .dt.tz_localize(None)
    )
    return dt_athens.sort_values().to_numpy(dtype="datetime64[ns]")


def build_news_blackout_mask(
    timestamps: pd.DatetimeIndex,
    news_ns: np.ndarray,
    window_minutes: int = 15,
) -> np.ndarray:
    """Return boolean mask (True = blocked) for timestamps within +/- window_minutes of news."""
    ts = timestamps.tz_localize(None).to_numpy(dtype="datetime64[ns]")
    idx = np.searchsorted(news_ns, ts)
    n_news = len(news_ns)

    d_left = np.where(
        idx > 0,
        np.abs((ts - news_ns[np.maximum(idx - 1, 0)]).astype("timedelta64[m]").astype(int)),
        999999,
    )
    d_right = np.where(
        idx < n_news,
        np.abs((news_ns[np.minimum(idx, n_news - 1)] - ts).astype("timedelta64[m]").astype(int)),
        999999,
    )
    return np.minimum(d_left, d_right) <= window_minutes


# ---------------------------------------------------------------------------
# 2. Strategy 1: D1 LO_Top2_VolTgt10 (with cost_mult support)
# ---------------------------------------------------------------------------


def run_d1_lo_top2_voltgt10(cost_mult: float = 1.0) -> tuple[pd.Series, pd.DataFrame]:
    """Replicate D1 LO_Top2_VolTgt10 from exp_cross_sectional.py with cost_mult."""
    uni = ecs.load_universe("D1")
    bpd = uni.bars_per_day
    vol_win = 20 * bpd
    vol_ann = uni.ret.rolling(vol_win).std(ddof=1) * np.sqrt(uni.ann_factor)
    factors = ecs.compute_factors(uni)
    w_tgt = ecs.build_long_only_vol_target_weights(
        mom_score=factors["CS_Mom_20d"],
        ret_df=uni.ret,
        vol_ann=vol_ann,
        top_k=2,
        target_vol=0.10,
        require_pos_mom=False,
        vol_win=vol_win,
        ann_factor=uni.ann_factor,
    )

    # Simulate with cost_mult on spread+slippage
    n_bars, n_assets = uni.close.shape
    w_arr = w_tgt.to_numpy(dtype=float)
    ret = uni.ret.to_numpy(dtype=float)
    spr = uni.spread_frac.to_numpy(dtype=float)
    sw_l = uni.swap_long_frac.to_numpy(dtype=float)
    sw_s = uni.swap_short_frac.to_numpy(dtype=float)
    is_open = uni.is_open.to_numpy(dtype=bool)
    dt = uni.dt_days.to_numpy(dtype=float)

    net_ret = np.zeros(n_bars, dtype=float)
    w_prev_drifted = np.zeros(n_assets, dtype=float)

    for t in range(1, n_bars):
        desired = w_arr[t - 1]
        w_new = np.where(is_open[t], desired, w_prev_drifted)
        dw = np.abs(w_new - w_prev_drifted)
        tc = float(np.sum(dw * 0.5 * spr[t] * (1.0 + ecs.SLIP_FRAC))) * cost_mult
        pos_w = np.maximum(w_new, 0.0)
        neg_w = np.maximum(-w_new, 0.0)
        swap_pnl = float(dt[t] * np.sum(pos_w * sw_l[t - 1] + neg_w * sw_s[t - 1]))
        g_r = float(np.sum(w_new * ret[t]))
        net_ret[t] = g_r - tc + swap_pnl
        denom = 1.0 + g_r
        if abs(denom) > 1e-8:
            w_prev_drifted = w_new * (1.0 + ret[t]) / denom
        else:
            w_prev_drifted = np.zeros(n_assets, dtype=float)

    warmup = 65 * bpd
    s_ret = pd.Series(net_ret[warmup:], index=uni.close.index[warmup:])
    return s_ret, uni.close.iloc[warmup:]


# ---------------------------------------------------------------------------
# 3. Strategies 2, 3, 4: Multi-ATR Convexity with Bar-by-Bar MTM
# ---------------------------------------------------------------------------


def simulate_convexity_with_mtm(
    bars: pd.DataFrame,
    signals: np.ndarray,
    spec: ema.SymbolSpec,
    sl_atr: float,
    trail_atr: float,
    trail_act_atr: float,
    max_hold_bars: int,
    entry_blocked: np.ndarray | None = None,
    cost_mult: float = 1.0,
) -> tuple[list[TradeRecord], pd.Series]:
    """Simulate non-overlapping trades + exact bar-by-bar MTM R-return series."""
    n = len(bars)
    idx = bars.index
    opens = bars["open"].to_numpy(dtype=float)
    highs = bars["high"].to_numpy(dtype=float)
    lows = bars["low"].to_numpy(dtype=float)
    closes = bars["close"].to_numpy(dtype=float)
    atrs = bars["atr14"].to_numpy(dtype=float)
    spreads = bars["spread_px"].to_numpy(dtype=float)

    bar_r = np.zeros(n, dtype=float)
    trades: list[TradeRecord] = []

    t = 0
    while t < n - 1:
        sig = int(signals[t])
        atr = float(atrs[t])
        entry_idx = t + 1
        if (
            sig == 0
            or not np.isfinite(atr)
            or atr <= 0.0
            or (entry_blocked is not None and entry_blocked[entry_idx])
        ):
            t += 1
            continue

        entry_px = float(opens[entry_idx])
        risk_px = sl_atr * atr
        sl_px = entry_px - sig * risk_px

        best_px = entry_px
        trail_active = trail_act_atr <= 0.0
        exit_idx = min(entry_idx + max_hold_bars - 1, n - 1)
        exit_px = float(closes[exit_idx])

        for k in range(entry_idx, exit_idx + 1):
            hi = float(highs[k])
            lo = float(lows[k])

            if sig > 0 and lo <= sl_px:
                exit_idx = k
                exit_px = sl_px
                break
            if sig < 0 and hi >= sl_px:
                exit_idx = k
                exit_px = sl_px
                break

            if sig > 0:
                if hi > best_px:
                    best_px = hi
                if not trail_active and (best_px - entry_px) >= trail_act_atr * atr:
                    trail_active = True
                if trail_active:
                    cand_sl = best_px - trail_atr * atr
                    if cand_sl > sl_px:
                        sl_px = cand_sl
            else:
                if lo < best_px:
                    best_px = lo
                if not trail_active and (entry_px - best_px) >= trail_act_atr * atr:
                    trail_active = True
                if trail_active:
                    cand_sl = best_px + trail_atr * atr
                    if cand_sl < sl_px:
                        sl_px = cand_sl

        raw_pnl_px = sig * (exit_px - entry_px)
        cost_px = float(spreads[entry_idx]) * (1.0 + ema.SLIP_FRAC) * cost_mult

        entry_day = idx[entry_idx].floor("D")
        exit_day = idx[exit_idx].floor("D")
        n_nights = max(0, int((exit_day - entry_day).days))
        swap_px = n_nights * ema.compute_daily_swap_px(spec, sig, entry_px)

        gross_r = raw_pnl_px / risk_px
        cost_r = cost_px / risk_px
        swap_r = swap_px / risk_px
        net_r = gross_r - cost_r + swap_r

        trades.append(
            TradeRecord(
                entry_ts=idx[entry_idx],
                exit_ts=idx[exit_idx],
                entry_idx=entry_idx,
                exit_idx=exit_idx,
                net_r=float(net_r),
                gross_r=float(gross_r),
                cost_r=float(cost_r),
                swap_r=float(swap_r),
            )
        )

        # Exact bar-by-bar MTM decomposition summing to net_r
        prev_px = entry_px
        for k in range(entry_idx, exit_idx + 1):
            cur_px = exit_px if k == exit_idx else float(closes[k])
            pnl_k = sig * (cur_px - prev_px)
            if k == entry_idx:
                pnl_k -= cost_px
            if k == exit_idx:
                pnl_k += swap_px
            bar_r[k] += pnl_k / risk_px
            prev_px = cur_px

        t = exit_idx + 1

    return trades, pd.Series(bar_r, index=idx)


# ---------------------------------------------------------------------------
# 4. Strategy 5: USA100 H4 LogReg_L2 with Bar-by-Bar MTM
# ---------------------------------------------------------------------------


def run_usa100_h4_logreg(
    news_ns: np.ndarray,
    apply_news_filter: bool = False,
    cost_mult: float = 1.0,
) -> tuple[list[TradeRecord], pd.Series, float]:
    """Replicate USA100 H4 LogReg_L2 from exp_ml_fusion.py with bar-by-bar MTM."""
    macro_df = emf.load_macro_table()
    xau_d1_raw = emf.load_resampled_ohlc("XAUUSD", "1D")
    xau_daily_close = xau_d1_raw[["time", "close"]].rename(
        columns={"time": "xau_dt", "close": "xau_close_d1"}
    )
    xau_daily_close["xau_dt"] = xau_daily_close["xau_dt"].dt.normalize()

    cross_cache = {ca: emf.load_resampled_ohlc(ca, "4h") for ca in emf.CROSS_ASSETS}
    spec = emf.load_spec("USA100")
    feat_df = emf.build_features("USA100", "H4", "4h", cross_cache, macro_df, xau_daily_close)
    data = emf.compute_triple_barrier_outcomes(feat_df, max_hold=6, spec=spec)

    exclude_cols = {
        "time", "open", "high", "low", "close", "tick_volume", "spread", "atr14",
        "tb_long_gross", "tb_short_gross", "tb_long_net", "tb_short_net",
        "tb_long_exit_idx", "tb_short_exit_idx", "fwd_4bar_norm",
    }
    feature_cols = [c for c in data.columns if c not in exclude_cols]

    valid_mask = (
        data["tb_long_net"].notna()
        & data["tb_short_net"].notna()
        & data["fwd_4bar_norm"].notna()
        & data["own_rv_ratio_20_60"].notna()
    )
    df_clean = data.loc[valid_mask].reset_index(drop=True)

    is_mask = df_clean["time"] < emf.IS_END
    va_mask = (df_clean["time"] >= emf.IS_END) & (df_clean["time"] < emf.VALID_END)
    ho_mask = df_clean["time"] >= emf.VALID_END

    X_is = df_clean.loc[is_mask, feature_cols]
    X_va = df_clean.loc[va_mask, feature_cols]
    X_ho = df_clean.loc[ho_mask, feature_cols]

    y_long_is = (df_clean.loc[is_mask, "tb_long_gross"] > 0).astype(int).to_numpy()
    y_short_is = (df_clean.loc[is_mask, "tb_short_gross"] > 0).astype(int).to_numpy()

    def make_clf() -> Pipeline:
        return Pipeline([
            ("imp", SimpleImputer(strategy="median")),
            ("sc", StandardScaler()),
            ("clf", LogisticRegression(C=0.1, max_iter=1000, random_state=emf.RANDOM_STATE)),
        ])

    clf_l = make_clf()
    clf_s = make_clf()
    clf_l.fit(X_is, y_long_is)
    clf_s.fit(X_is, y_short_is)

    p_l_is = clf_l.predict_proba(X_is)[:, 1]
    p_s_is = clf_s.predict_proba(X_is)[:, 1]
    p_l_va = clf_l.predict_proba(X_va)[:, 1]
    p_s_va = clf_s.predict_proba(X_va)[:, 1]
    p_l_ho = clf_l.predict_proba(X_ho)[:, 1]
    p_s_ho = clf_s.predict_proba(X_ho)[:, 1]

    tb_l_va = df_clean.loc[va_mask, "tb_long_net"].to_numpy()
    tb_s_va = df_clean.loc[va_mask, "tb_short_net"].to_numpy()
    ex_l_va = df_clean.loc[va_mask, "tb_long_exit_idx"].to_numpy()
    ex_s_va = df_clean.loc[va_mask, "tb_short_exit_idx"].to_numpy()
    va_offset = int(np.where(va_mask)[0][0])
    ex_l_va_rel = np.where(ex_l_va >= 0, ex_l_va - va_offset, -1)
    ex_s_va_rel = np.where(ex_s_va >= 0, ex_s_va - va_offset, -1)

    thr, _ = emf.tune_threshold_classifier(
        p_l_va, p_s_va, tb_l_va, tb_s_va, ex_l_va_rel, ex_s_va_rel, min_trades=20
    )

    # Generate directional signals for each split separately (preserving exact split boundaries)
    # Then simulate bar-by-bar MTM on `data`
    n_data = len(data)
    opens = data["open"].to_numpy(dtype=float)
    highs = data["high"].to_numpy(dtype=float)
    lows = data["low"].to_numpy(dtype=float)
    closes = data["close"].to_numpy(dtype=float)
    atrs = data["atr14"].to_numpy(dtype=float)
    spreads = data["spread"].fillna(data["spread"].median()).to_numpy(dtype=float)
    times = data["time"]

    if apply_news_filter:
        entry_blocked = build_news_blackout_mask(pd.DatetimeIndex(times), news_ns, 15)
    else:
        entry_blocked = np.zeros(n_data, dtype=bool)

    bar_r = np.zeros(n_data, dtype=float)
    trades: list[TradeRecord] = []

    for split_mask, p_l_sp, p_s_sp in [
        (is_mask, p_l_is, p_s_is),
        (va_mask, p_l_va, p_s_va),
        (ho_mask, p_l_ho, p_s_ho),
    ]:
        sig_sp = np.zeros(len(p_l_sp), dtype=int)
        if thr > 0:
            sig_sp[(p_l_sp >= thr) & (p_l_sp >= p_s_sp)] = 1
            sig_sp[(p_s_sp >= thr) & (p_s_sp > p_l_sp)] = -1
        else:
            sig_sp = np.where(p_l_sp >= p_s_sp, 1, -1)

        clean_indices = np.where(split_mask)[0]
        # Map df_clean index back to `data` index
        data_indices = np.where(valid_mask)[0][clean_indices]

        pos = 0
        while pos < len(sig_sp):
            sig = int(sig_sp[pos])
            i = int(data_indices[pos])
            entry_idx = i + 1
            if sig == 0 or entry_idx >= n_data or entry_blocked[entry_idx]:
                pos += 1
                continue

            atr = float(atrs[i])
            if not np.isfinite(atr) or atr <= 0:
                pos += 1
                continue

            entry_px = float(opens[entry_idx])
            r_unit = emf.SL_ATR * atr
            sl_px = entry_px - sig * emf.SL_ATR * atr
            tp_px = entry_px + sig * emf.TP_ATR * atr
            exit_idx = min(i + 6, n_data - 1)
            exit_px = float(closes[exit_idx])

            for k in range(entry_idx, exit_idx + 1):
                if sig == 1:
                    hit_sl = lows[k] <= sl_px
                    hit_tp = highs[k] >= tp_px
                else:
                    hit_sl = highs[k] >= sl_px
                    hit_tp = lows[k] <= tp_px
                if hit_sl:
                    exit_idx = k
                    exit_px = sl_px
                    break
                if hit_tp:
                    exit_idx = k
                    exit_px = tp_px
                    break

            raw_pnl_px = sig * (exit_px - entry_px)
            spread_px = max(0.0, float(spreads[entry_idx])) * spec.point
            cost_px = spread_px * (1.0 + emf.SLIP_FRAC) * cost_mult

            t_in = times.iloc[entry_idx].normalize()
            t_out = times.iloc[exit_idx].normalize()
            n_days = max(0, int((t_out - t_in).days))
            swap_nights = 0
            for d_off in range(n_days):
                dow = (t_in + pd.Timedelta(days=d_off)).dayofweek
                swap_nights += 3 if dow == 2 else 1
            swap_pts = spec.swap_long if sig == 1 else spec.swap_short
            swap_px = swap_nights * swap_pts * spec.point

            gross_r = raw_pnl_px / r_unit
            cost_r = cost_px / r_unit
            swap_r = swap_px / r_unit
            net_r = gross_r - cost_r + swap_r

            trades.append(
                TradeRecord(
                    entry_ts=times.iloc[entry_idx].tz_localize(None),
                    exit_ts=times.iloc[exit_idx].tz_localize(None),
                    entry_idx=entry_idx,
                    exit_idx=exit_idx,
                    net_r=float(net_r),
                    gross_r=float(gross_r),
                    cost_r=float(cost_r),
                    swap_r=float(swap_r),
                )
            )

            prev_px = entry_px
            for k in range(entry_idx, exit_idx + 1):
                cur_px = exit_px if k == exit_idx else float(closes[k])
                pnl_k = sig * (cur_px - prev_px)
                if k == entry_idx:
                    pnl_k -= cost_px
                if k == exit_idx:
                    pnl_k += swap_px
                bar_r[k] += pnl_k / r_unit
                prev_px = cur_px

            # Advance pos past exit_idx in data_indices
            next_pos = pos + 1
            while next_pos < len(data_indices) and data_indices[next_pos] <= exit_idx:
                next_pos += 1
            pos = next_pos

    naive_idx = pd.DatetimeIndex(times.dt.tz_localize(None))
    return trades, pd.Series(bar_r, index=naive_idx), thr


# ---------------------------------------------------------------------------
# 5. Alignment to Unified Daily Return Series & Metrics
# ---------------------------------------------------------------------------


def align_bar_r_to_daily(
    bar_r: pd.Series,
    daily_index: pd.DatetimeIndex,
    risk_per_trade: float = RISK_PER_TRADE,
) -> pd.Series:
    """Aggregate bar-level R-returns onto unified D1 trading dates (roll non-trading days fwd)."""
    s = bar_r.copy()
    s.index = pd.DatetimeIndex(s.index).tz_localize(None)
    bar_dates = s.index.normalize()
    daily_dates = daily_index.normalize()

    # Map each bar's date to the first daily_index date >= bar_date (weekend BTC rolls to Monday)
    pos = np.searchsorted(
        daily_dates.to_numpy(dtype="datetime64[ns]"),
        bar_dates.to_numpy(dtype="datetime64[ns]"),
        side="left",
    )
    valid = pos < len(daily_dates)
    mapped = pd.Series(s.to_numpy()[valid], index=daily_dates[pos[valid]])
    daily_r = mapped.groupby(level=0).sum().reindex(daily_dates, fill_value=0.0)
    return daily_r * risk_per_trade


def calc_trade_metrics(trades: list[TradeRecord], split: str | None = None) -> dict[str, float]:
    """Compute N, WinRate%, PF, Net ExpR, MaxDD(R), t-stat, TotalR."""
    if split == "IS":
        sub = [tr.net_r for tr in trades if tr.entry_ts < IS_END]
    elif split == "VALID":
        sub = [tr.net_r for tr in trades if IS_END <= tr.entry_ts < VALID_END]
    elif split == "HOLDOUT":
        sub = [tr.net_r for tr in trades if tr.entry_ts >= VALID_END]
    else:
        sub = [tr.net_r for tr in trades]

    n = len(sub)
    if n == 0:
        return {
            "n": 0, "wr": 0.0, "pf": 0.0, "expr": 0.0,
            "maxdd_r": 0.0, "t": 0.0, "total_r": 0.0,
        }
    arr = np.asarray(sub, dtype=float)
    wr = float(np.mean(arr > 0) * 100.0)
    gw = float(np.sum(arr[arr > 0]))
    gl = float(np.abs(np.sum(arr[arr < 0])))
    pf = gw / gl if gl > 1e-12 else (math.inf if gw > 0 else 0.0)
    expr = float(np.mean(arr))
    total_r = float(np.sum(arr))
    cum = np.cumsum(arr)
    peak = np.maximum.accumulate(np.insert(cum, 0, 0.0))[1:]
    maxdd_r = float(np.max(peak - cum)) if len(cum) else 0.0
    t_stat = (
        float(stats.ttest_1samp(arr, 0.0).statistic)
        if (n >= 2 and np.std(arr, ddof=1) > 1e-12)
        else 0.0
    )
    return {
        "n": n, "wr": wr, "pf": pf, "expr": expr,
        "maxdd_r": maxdd_r, "t": t_stat, "total_r": total_r,
    }


def calc_daily_metrics(rets: pd.Series, ann_factor: int = ANN_FACTOR) -> dict[str, float]:
    """Compute Sharpe, CAGR, MaxDD, Calmar, AnnVol, t-stat from daily return series."""
    r = rets.to_numpy(dtype=float)
    n = len(r)
    if n < 10:
        return {
            "sharpe": np.nan, "cagr": np.nan, "maxdd": np.nan,
            "calmar": np.nan, "vol": np.nan, "tstat": np.nan,
        }
    mean_r = float(np.mean(r))
    std_r = float(np.std(r, ddof=1))
    sharpe = (mean_r / std_r * np.sqrt(ann_factor)) if std_r > 1e-12 else 0.0
    vol = std_r * np.sqrt(ann_factor)
    tstat = (mean_r / (std_r / np.sqrt(n))) if std_r > 1e-12 else 0.0
    eq = np.cumprod(1.0 + r)
    cagr = (float(eq[-1]) ** (ann_factor / n) - 1.0) if eq[-1] > 0 else -1.0
    peak = np.maximum.accumulate(eq)
    maxdd = float(np.min(eq / peak - 1.0))
    calmar = (cagr / abs(maxdd)) if abs(maxdd) > 1e-12 else 0.0
    return {
        "sharpe": sharpe, "cagr": cagr, "maxdd": maxdd,
        "calmar": calmar, "vol": vol, "tstat": tstat,
    }


# ---------------------------------------------------------------------------
# 6. Portfolio Construction (Causal)
# ---------------------------------------------------------------------------


def solve_erc_weights(cov: np.ndarray) -> np.ndarray:
    """Solve Equal-Risk-Contribution weights via Spinu (2013) convex formulation."""
    n = cov.shape[0]
    cov_reg = cov + np.eye(n) * 1e-10

    def obj(x: np.ndarray) -> float:
        return float(0.5 * x @ cov_reg @ x - np.sum(np.log(x)) / n)

    def grad(x: np.ndarray) -> np.ndarray:
        return cov_reg @ x - 1.0 / (n * x)

    x0 = np.ones(n) / np.sqrt(np.diag(cov_reg).mean() * n)
    res = optimize.minimize(
        obj,
        x0,
        jac=grad,
        method="L-BFGS-B",
        bounds=[(1e-8, None)] * n,
    )
    w = np.maximum(res.x, 1e-8)
    return w / np.sum(w)


def build_combined_portfolios(
    ret_df: pd.DataFrame,
    vol_win: int = 60,
    target_vol: float = 0.10,
    max_leverage: float = 4.0,
) -> tuple[dict[str, pd.Series], dict[str, pd.DataFrame]]:
    """Construct causal EW, InvVol (10% VT), and ERC (10% VT) daily portfolios."""
    r_arr = ret_df.to_numpy(dtype=float)
    n_days, n_strat = r_arr.shape
    idx = ret_df.index

    r_ew = np.mean(r_arr, axis=1)
    r_iv = np.zeros(n_days, dtype=float)
    r_erc = np.zeros(n_days, dtype=float)
    w_iv_hist = np.zeros((n_days, n_strat), dtype=float)
    w_erc_hist = np.zeros((n_days, n_strat), dtype=float)

    for t in range(vol_win, n_days):
        win = r_arr[t - vol_win : t]  # strictly < t (zero lookahead)
        vols = np.std(win, axis=0, ddof=1) * np.sqrt(ANN_FACTOR)
        vols = np.clip(vols, 1e-4, None)

        # (b) Causal Inverse-Vol + 10% portfolio vol target
        w_iv_raw = (1.0 / vols) / np.sum(1.0 / vols)
        port_vol_iv = float(np.std(win @ w_iv_raw, ddof=1) * np.sqrt(ANN_FACTOR))
        scale_iv = min(max_leverage, target_vol / port_vol_iv) if port_vol_iv > 1e-6 else 1.0
        w_iv = w_iv_raw * scale_iv
        w_iv_hist[t] = w_iv
        r_iv[t] = float(r_arr[t] @ w_iv)

        # (c) Causal ERC + 10% portfolio vol target
        cov = np.cov(win, rowvar=False, ddof=1)
        w_erc_raw = solve_erc_weights(cov)
        port_vol_erc = float(np.sqrt(max(1e-12, float(w_erc_raw @ cov @ w_erc_raw) * ANN_FACTOR)))
        scale_erc = min(max_leverage, target_vol / port_vol_erc) if port_vol_erc > 1e-6 else 1.0
        w_erc = w_erc_raw * scale_erc
        w_erc_hist[t] = w_erc
        r_erc[t] = float(r_arr[t] @ w_erc)

    # Warmup first vol_win days with equal-weight
    r_iv[:vol_win] = r_ew[:vol_win]
    r_erc[:vol_win] = r_ew[:vol_win]

    ports = {
        "EqualWeight": pd.Series(r_ew, index=idx),
        "InvVol_10VT": pd.Series(r_iv, index=idx),
        "ERC_10VT": pd.Series(r_erc, index=idx),
    }
    weights = {
        "InvVol_10VT": pd.DataFrame(w_iv_hist, index=idx, columns=ret_df.columns),
        "ERC_10VT": pd.DataFrame(w_erc_hist, index=idx, columns=ret_df.columns),
    }
    return ports, weights


# ---------------------------------------------------------------------------
# 7. Stationary Block Bootstrap (Politis-Romano)
# ---------------------------------------------------------------------------


def stationary_block_bootstrap(
    rets: np.ndarray,
    n_paths: int = 1000,
    mean_block_len: float = 10.0,
    seed: int = 42,
) -> dict[str, np.ndarray]:
    """Politis-Romano (1994) stationary bootstrap on 1D daily return array."""
    rng = np.random.default_rng(seed)
    t_len = len(rets)
    p_new = 1.0 / mean_block_len

    sharpes = np.zeros(n_paths, dtype=float)
    maxdds = np.zeros(n_paths, dtype=float)
    cagrs = np.zeros(n_paths, dtype=float)

    for b in range(n_paths):
        path = np.empty(t_len, dtype=float)
        idx = int(rng.integers(0, t_len))
        for k in range(t_len):
            path[k] = rets[idx]
            if rng.random() < p_new:
                idx = int(rng.integers(0, t_len))
            else:
                idx = (idx + 1) % t_len

        mu = float(np.mean(path))
        sd = float(np.std(path, ddof=1))
        sharpes[b] = (mu / sd * np.sqrt(ANN_FACTOR)) if sd > 1e-12 else 0.0
        eq = np.cumprod(1.0 + path)
        cagrs[b] = (float(eq[-1]) ** (ANN_FACTOR / t_len) - 1.0) if eq[-1] > 0 else -1.0
        peak = np.maximum.accumulate(eq)
        maxdds[b] = float(np.min(eq / peak - 1.0))

    return {"sharpe": sharpes, "maxdd": maxdds, "cagr": cagrs}


# ---------------------------------------------------------------------------
# 8. Main Audit Runner & Report Generator
# ---------------------------------------------------------------------------


def build_all_strategies(
    news_ns: np.ndarray,
    apply_news_filter: bool = False,
    apply_session_gate: bool = False,
    cost_mult: float = 1.0,
) -> tuple[pd.DataFrame, dict[str, list[TradeRecord]]]:
    """Run all 5 strategies and return unified daily return DataFrame + trade lists."""
    d1_ret, _ = run_d1_lo_top2_voltgt10(cost_mult=cost_mult)
    daily_idx = pd.DatetimeIndex(d1_ret.index).normalize()

    # Load M1 -> H1/H4 bars for Strategies 2, 3, 4
    specs = {sym: ema.load_spec(sym) for sym in ("USA100", "BTCUSD", "XAUUSD")}
    bars_map = {sym: ema.load_bars(sym, specs[sym]) for sym in ("USA100", "BTCUSD", "XAUUSD")}

    # Strategy 2: S3_Donch48 USA100 H1
    b_usa_h1 = bars_map["USA100"]["H1"]
    sig_s2 = ema.build_signals_setup3(b_usa_h1, lookback=48)
    blk_s2 = build_news_blackout_mask(b_usa_h1.index, news_ns, 15) if apply_news_filter else None
    tr_s2, r_s2 = simulate_convexity_with_mtm(
        b_usa_h1, sig_s2, specs["USA100"],
        sl_atr=2.0, trail_atr=2.0, trail_act_atr=0.0, max_hold_bars=72,
        entry_blocked=blk_s2, cost_mult=cost_mult,
    )

    # Strategy 3: S1_Cont BTCUSD H1
    b_btc_h1 = bars_map["BTCUSD"]["H1"]
    sig_s3 = ema.build_signals_setup1(b_btc_h1, fade=False)
    blk_s3 = build_news_blackout_mask(b_btc_h1.index, news_ns, 15) if apply_news_filter else None
    tr_s3, r_s3 = simulate_convexity_with_mtm(
        b_btc_h1, sig_s3, specs["BTCUSD"],
        sl_atr=2.0, trail_atr=1.5, trail_act_atr=1.5, max_hold_bars=24,
        entry_blocked=blk_s3, cost_mult=cost_mult,
    )

    # Strategy 4: S2_Trail2.0 XAUUSD H4
    b_xau_h4 = bars_map["XAUUSD"]["H4"]
    sig_s4 = ema.build_signals_setup2(b_xau_h4)
    blk_s4 = np.zeros(len(b_xau_h4), dtype=bool)
    if apply_news_filter:
        blk_s4 |= build_news_blackout_mask(b_xau_h4.index, news_ns, 15)
    if apply_session_gate:
        hrs = b_xau_h4.index.hour
        blk_s4 |= np.isin(hrs, [23, 0])
    tr_s4, r_s4 = simulate_convexity_with_mtm(
        b_xau_h4, sig_s4, specs["XAUUSD"],
        sl_atr=2.0, trail_atr=2.0, trail_act_atr=0.0, max_hold_bars=12,
        entry_blocked=blk_s4, cost_mult=cost_mult,
    )

    # Strategy 5: USA100 H4 LogReg_L2
    tr_s5, r_s5, _ = run_usa100_h4_logreg(
        news_ns, apply_news_filter=apply_news_filter, cost_mult=cost_mult
    )

    daily_df = pd.DataFrame(
        {
            "D1_LO_Top2_VT10": d1_ret.values,
            "S3_Donch48_USA100_H1": align_bar_r_to_daily(r_s2, daily_idx).values,
            "S1_Cont_BTCUSD_H1": align_bar_r_to_daily(r_s3, daily_idx).values,
            "S2_Trail2_XAUUSD_H4": align_bar_r_to_daily(r_s4, daily_idx).values,
            "USA100_H4_LogReg_L2": align_bar_r_to_daily(r_s5, daily_idx).values,
        },
        index=daily_idx,
    )
    trade_dict = {
        "S3_Donch48_USA100_H1": tr_s2,
        "S1_Cont_BTCUSD_H1": tr_s3,
        "S2_Trail2_XAUUSD_H4": tr_s4,
        "USA100_H4_LogReg_L2": tr_s5,
    }
    return daily_df, trade_dict


def split_slice(s: pd.Series | pd.DataFrame, split: str) -> pd.Series | pd.DataFrame:
    idx = s.index
    if split == "IS":
        return s.loc[idx < IS_END]
    if split == "VALID":
        return s.loc[(idx >= IS_END) & (idx < VALID_END)]
    if split == "HOLDOUT":
        return s.loc[idx >= VALID_END]
    if split == "VALID+HOLDOUT":
        return s.loc[idx >= IS_END]
    raise ValueError(split)


def main() -> None:
    print("Loading USD high-impact news (Europe/Athens aligned)...")
    news_ns = load_usd_high_impact_news_athens()

    print("1. Running Baseline (1x cost, no filters)...")
    base_df, base_trades = build_all_strategies(
        news_ns, apply_news_filter=False, apply_session_gate=False, cost_mult=1.0
    )

    print("2. Running News-Blackout (+/-15m USD imp==3)...")
    news_df, news_trades = build_all_strategies(
        news_ns, apply_news_filter=True, apply_session_gate=False, cost_mult=1.0
    )

    print("3. Running News-Blackout + XAUUSD Rollover Gate (23..00)...")
    gate_df, gate_trades = build_all_strategies(
        news_ns, apply_news_filter=True, apply_session_gate=True, cost_mult=1.0
    )

    print("4. Running Combined Portfolios & 1x/2x/3x Cost Stress Tests...")
    ports_1x, weights_1x = build_combined_portfolios(base_df, vol_win=60, target_vol=0.10)
    ports_gate_1x, _ = build_combined_portfolios(gate_df, vol_win=60, target_vol=0.10)

    df_2x, _ = build_all_strategies(news_ns, False, False, cost_mult=2.0)
    df_3x, _ = build_all_strategies(news_ns, False, False, cost_mult=3.0)
    ports_2x, _ = build_combined_portfolios(df_2x, vol_win=60, target_vol=0.10)
    ports_3x, _ = build_combined_portfolios(df_3x, vol_win=60, target_vol=0.10)

    print("5. Running 1,000-Path Stationary Block Bootstrap on HOLDOUT...")
    boot_results = {}
    ho_d1 = split_slice(base_df["D1_LO_Top2_VT10"], "HOLDOUT").to_numpy()
    boot_results["D1_LO_Top2_VT10"] = stationary_block_bootstrap(ho_d1, 1000, 10.0, 42)
    for pname in ("EqualWeight", "InvVol_10VT", "ERC_10VT"):
        ho_p = split_slice(ports_1x[pname], "HOLDOUT").to_numpy()
        boot_results[pname] = stationary_block_bootstrap(ho_p, 1000, 10.0, 42)

    # -----------------------------------------------------------------------
    # Build Markdown Report
    # -----------------------------------------------------------------------
    lines: list[str] = [
        "# Phase 1B: Multi-Strategy Portfolio Integration, News-Blackout & Block Bootstrap",
        "",
        "## 1. Setup & Alignment",
        f"- **Unified Daily Calendar**: `{len(base_df)}` synchronous D1 trading days "
        f"(IS: `{len(split_slice(base_df, 'IS'))}`, VALID: `{len(split_slice(base_df, 'VALID'))}`, "
        f"HOLDOUT: `{len(split_slice(base_df, 'HOLDOUT'))}`).",
        "- **Splits (Zero Lookahead)**: `IS < 2024-01-01` | "
        "`VALID 2024-01-01..2025-06-30` | `HOLDOUT >= 2025-07-01`.",
        "- **Trade-to-Daily MTM**: Bar-by-bar mark-to-market (`1%` equity risk per 1R; "
        "weekend BTCUSD bars rolled forward to next D1 trading day). "
        "Sum of bar MTM equals exact trade `net_r`.",
        f"- **News-Blackout Alignment**: `data/calendar.csv` "
        f"(`currency=='USD' & importance==3`, N=`{len(news_ns)}` events) converted from UTC Unix "
        "epoch to `Europe/Athens` (EET/EEST, UTC+2/+3) to match `*_M1.csv` broker server "
        "timestamps. Blocks new entries within `+/- 15` minutes.",
        "- **Session/Spread Gate**: Blocks `XAUUSD H4` entries during rollover/reopen hour "
        "`{23, 00}` (per `reports/tick_microstructure.md`: hour `23` med spread `0.43` vs `0.36` "
        "normal; `GER40` `03..08` gate noted, though none of the 5 survivors trades `GER40`).",
        "",
        "## 2. Individual Strategy Verification (1x Cost, Baseline)",
        "",
        "### 2A. Trade-Level Replication Check vs v14",
        "- Note on `USA100_H4_LogReg_L2`: `exp_ml_fusion.py` indexed `tb_long_exit_idx` in `data` "
        "coordinates (before dropping 20 warmup rows) while stepping `simulate_non_overlapping` in "
        "`df_clean` coordinates, creating an unintended ~20-bar cooldown (`N=83` VALID, `N=78` "
        "HOLDOUT). Here we use exact non-overlapping `exit_idx + 1` "
        "(`N=318` VALID, `N=279` HOLDOUT).",
        "| Strategy | Split | N | WinRate | PF | Net ExpR | MaxDD (R) | t-stat | Total R |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for sname, tr_list in base_trades.items():
        for sp in ("IS", "VALID", "HOLDOUT"):
            m = calc_trade_metrics(tr_list, sp)
            sp_lbl = "IS (fit)" if (sname == "USA100_H4_LogReg_L2" and sp == "IS") else sp
            lines.append(
                f"| `{sname}` | {sp_lbl} | {m['n']} | {m['wr']:.1f}% | {m['pf']:.2f} | "
                f"{m['expr']:+.3f} | {m['maxdd_r']:.2f} | {m['t']:+.2f} | {m['total_r']:+.2f} |"
            )

    lines.extend([
        "",
        "### 2B. Unified Daily Return Metrics (1% Risk/R for Trade Strategies)",
        "| Strategy | Split | Sharpe | CAGR | MaxDD | Calmar | AnnVol | t-stat |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ])
    for col in base_df.columns:
        for sp in ("IS", "VALID", "HOLDOUT"):
            m = calc_daily_metrics(split_slice(base_df[col], sp))
            sp_lbl = "IS (fit)" if (col == "USA100_H4_LogReg_L2" and sp == "IS") else sp
            lines.append(
                f"| `{col}` | {sp_lbl} | {m['sharpe']:+.2f} | {m['cagr']*100:+.2f}% | "
                f"{m['maxdd']*100:.2f}% | {m['calmar']:+.2f} | "
                f"{m['vol']*100:.2f}% | {m['tstat']:+.2f} |"
            )

    lines.extend([
        "",
        "## 3. News-Blackout (`+/-15m` USD Imp=3) & Session/Spread Gate Impact",
        "",
        "| Strategy | Variant | Split | N | PF | Net ExpR | Daily Sharpe | Daily MaxDD |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ])
    for sname in (
        "S3_Donch48_USA100_H1",
        "S1_Cont_BTCUSD_H1",
        "S2_Trail2_XAUUSD_H4",
        "USA100_H4_LogReg_L2",
    ):
        variants = [
            ("Baseline", base_trades[sname], base_df[sname]),
            ("NewsBlackout", news_trades[sname], news_df[sname]),
        ]
        if sname == "S2_Trail2_XAUUSD_H4":
            variants.append(("News+Rollover23_00", gate_trades[sname], gate_df[sname]))
        for vname, tlist, dser in variants:
            for sp in ("IS", "VALID", "HOLDOUT"):
                tm = calc_trade_metrics(tlist, sp)
                dm = calc_daily_metrics(split_slice(dser, sp))
                sp_lbl = "IS (fit)" if (sname == "USA100_H4_LogReg_L2" and sp == "IS") else sp
                lines.append(
                    f"| `{sname}` | {vname} | {sp_lbl} | {tm['n']} | {tm['pf']:.2f} | "
                    f"{tm['expr']:+.3f} | {dm['sharpe']:+.2f} | {dm['maxdd']*100:.2f}% |"
                )

    lines.extend(["", "## 4. Pairwise Daily Return Correlation Matrix", ""])
    for sp_name in ("VALID+HOLDOUT", "HOLDOUT"):
        corr = split_slice(base_df, sp_name).corr()
        lines.append(f"### {sp_name}")
        hdr = "| Strategy | " + " | ".join(f"`{c}`" for c in corr.columns) + " |"
        sep = "|---|" + "---:|" * len(corr.columns)
        lines.extend([hdr, sep])
        for rname, row in corr.iterrows():
            vals = " | ".join(f"{v:+.3f}" for v in row.values)
            lines.append(f"| `{rname}` | {vals} |")
        lines.append("")

    lines.extend([
        "## 5. Combined Multi-Strategy Portfolio (IS / VALID / HOLDOUT)",
        "",
        "| Portfolio | Variant | Split | Sharpe | CAGR | MaxDD | Calmar | AnnVol | t-stat |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ])
    for pname in ("EqualWeight", "InvVol_10VT", "ERC_10VT"):
        for vname, pdict in [("Baseline (1x)", ports_1x), ("News+Gate (1x)", ports_gate_1x)]:
            for sp in ("IS", "VALID", "HOLDOUT"):
                m = calc_daily_metrics(split_slice(pdict[pname], sp))
                lines.append(
                    f"| `{pname}` | {vname} | {sp} | **{m['sharpe']:+.2f}** | "
                    f"{m['cagr']*100:+.2f}% | {m['maxdd']*100:.2f}% | {m['calmar']:+.2f} | "
                    f"{m['vol']*100:.2f}% | {m['tstat']:+.2f} |"
                )

    # Average causal weights on HOLDOUT for InvVol and ERC
    lines.extend([
        "",
        "### Average Causal Weights on HOLDOUT",
        "| Portfolio | `D1_LO_Top2_VT10` | `S3_Donch48_USA100_H1` | "
        "`S1_Cont_BTCUSD_H1` | `S2_Trail2_XAUUSD_H4` | `USA100_H4_LogReg_L2` | Gross Lev |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for pname in ("InvVol_10VT", "ERC_10VT"):
        w_ho = split_slice(weights_1x[pname], "HOLDOUT").mean()
        w_str = " | ".join(f"{v:.3f}" for v in w_ho.values)
        lines.append(f"| `{pname}` | {w_str} | {w_ho.sum():.2f}x |")

    lines.extend([
        "",
        "### Execution Cost Stress Test (1x / 2x / 3x Spread+Slippage)",
        "| Portfolio | Cost Mult | Split | Sharpe | CAGR | MaxDD | Calmar |",
        "|---|---:|---|---:|---:|---:|---:|",
    ])
    for pname in ("EqualWeight", "InvVol_10VT", "ERC_10VT"):
        for mult, pdict in [("1x", ports_1x), ("2x", ports_2x), ("3x", ports_3x)]:
            for sp in ("VALID", "HOLDOUT"):
                m = calc_daily_metrics(split_slice(pdict[pname], sp))
                lines.append(
                    f"| `{pname}` | {mult} | {sp} | {m['sharpe']:+.2f} | {m['cagr']*100:+.2f}% | "
                    f"{m['maxdd']*100:.2f}% | {m['calmar']:+.2f} |"
                )

    lines.extend([
        "",
        "## 6. 1,000-Path Stationary Block Bootstrap on HOLDOUT (`L=10d`, `seed=42`)",
        "",
        "| Strategy / Portfolio | Sh P05 | Sh P50 | Sh P95 | "
        "MaxDD P05 | MaxDD P50 | MaxDD P95 | CAGR P05 | CAGR P50 | CAGR P95 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for name in ("D1_LO_Top2_VT10", "EqualWeight", "InvVol_10VT", "ERC_10VT"):
        br = boot_results[name]
        sh_p = np.percentile(br["sharpe"], [5, 50, 95])
        dd_p = np.percentile(br["maxdd"], [5, 50, 95])
        cg_p = np.percentile(br["cagr"], [5, 50, 95])
        lines.append(
            f"| `{name}` | {sh_p[0]:+.2f} | {sh_p[1]:+.2f} | {sh_p[2]:+.2f} | "
            f"{dd_p[0]*100:.2f}% | {dd_p[1]*100:.2f}% | {dd_p[2]*100:.2f}% | "
            f"{cg_p[0]*100:+.2f}% | {cg_p[1]*100:+.2f}% | {cg_p[2]*100:+.2f}% |"
        )
    lines.append("")

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"Saved report to {REPORT_PATH}")


if __name__ == "__main__":
    main()
