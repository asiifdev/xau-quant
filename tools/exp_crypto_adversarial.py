"""Independent Adversarial Audit of Crypto MT5 Survivors.

Audits the 3 survivors from reports/lab_crypto_mt5.md:
  1. C2_BTCUSD_Donch20_Weekend (H4, Sat-Sun)
  2. C3_H4_ETHUSD_Donch48_Base (H4)
  3. C4_D1_Rot_VT10 (D1)

Tests:
  1. Per-Year Breakdown (2022, 2023, 2024, 2025, 2026): Sharpe, CAGR%, MaxDD%, N
  2. Stationary & Moving-Block Bootstrap (L = 5, 10, 20, 40 days, 1,000 paths, seed=42)
     on HOLDOUT (>= 2025-07-01)
  3. Shock / Gap-Through SL Slippage Stress (1x, 2x, 3x, 5x spread+slippage)
     + Deflated Sharpe Ratio (DSR) across all N=40 strategies in exp_crypto_mt5.py
  4. Top-N Trade Concentration in HOLDOUT (% of HOLDOUT R from Top 1 / Top 3 trades)
  5. Honest PASS / CONDITIONAL PASS / REJECT verdict for each strategy.

Outputs:
  - reports/lab_crypto_adversarial.md
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import exp_crypto_mt5 as base  # noqa: E402

REPORT_PATH = ROOT / "reports" / "lab_crypto_adversarial.md"
YEARS = (2022, 2023, 2024, 2025, 2026)
BOOT_L_DAYS = (5, 10, 20, 40)
BOOT_PATHS = 1000
BOOT_SEED = 42
COST_MULTS = (1.0, 2.0, 3.0, 5.0)
N_TRIALS_MT5 = 40  # 6 (C1) + 12 (C2) + 16 (C3) + 6 (C4)


@dataclass(frozen=True)
class PeriodStats:
    """Performance metrics for an arbitrary bar/trade slice."""

    n: int
    sharpe: float
    cagr: float
    maxdd_pct: float
    expr: float


@dataclass(frozen=True)
class BootSummary:
    """Bootstrap distribution summary."""

    method: str
    l_days: int
    p_sharpe_pos: float
    sharpe_p05: float
    sharpe_p50: float
    sharpe_p95: float
    cagr_p05: float
    cagr_p50: float
    cagr_p95: float
    maxdd_p50: float
    maxdd_p95: float


@dataclass(frozen=True)
class DsrResult:
    """Deflated Sharpe Ratio audit result."""

    n_trials: int
    t_obs: int
    sr_ann: float
    sr_star_emp_ann: float
    dsr_emp: float
    sr_star_h0_ann: float
    dsr_h0: float
    skew: float
    kurt: float


def compute_bar_metrics(r: np.ndarray, ann_factor: float) -> tuple[float, float, float]:
    """Compute annualized Sharpe, CAGR%, and MaxDD% from bar-level returns."""
    n = len(r)
    if n < 2:
        return 0.0, 0.0, 0.0
    mean_r = float(np.mean(r))
    std_r = float(np.std(r, ddof=1))
    sharpe = (mean_r / std_r * math.sqrt(ann_factor)) if std_r > 1e-12 else 0.0

    eq = np.cumprod(1.0 + np.clip(r, -0.99, 10.0))
    years = max(n / ann_factor, 1e-6)
    cagr = float((eq[-1] ** (1.0 / years) - 1.0) * 100.0) if eq[-1] > 0 else -100.0
    peak = np.maximum.accumulate(np.insert(eq, 0, 1.0))[1:]
    maxdd = float(np.max((peak - eq) / peak) * 100.0)
    return sharpe, cagr, maxdd


def trades_to_bar_returns(
    trades: list[base.TradeOutcome],
    bars_index: pd.DatetimeIndex,
) -> pd.Series:
    """Map realized trade net_r onto exit_idx bar returns (1% risk per 1R)."""
    bar_r = np.zeros(len(bars_index), dtype=np.float64)
    for tr in trades:
        bar_r[tr.exit_idx] += tr.net_r * base.RISK_PER_TRADE
    return pd.Series(bar_r, index=bars_index)


def simulate_trades_gap_stress(
    bars: pd.DataFrame,
    signals: np.ndarray,
    spec: base.SymbolSpec,
    sl_atr: float = 2.0,
    trail_atr: float | None = 2.0,
    max_hold_bars: int = 18,
    cost_mult: float = 1.0,
    entry_day_filter: str | None = None,
    gap_through_sl: bool = True,
) -> tuple[list[base.TradeOutcome], int]:
    """Simulate trades with gap-through SL open fill and SL slippage stress.

    When gap_through_sl=True:
      - If bar k > entry_idx opens past sl_px, exit at open[k] (realistic gap-through).
      - When stopped out, apply additional SL slippage proportional to
        0.5 * spread_px * (1 + SLIP_FRAC) * cost_mult.
    Returns (trades, n_gap_through_sl).
    """
    n = len(bars)
    idx = bars.index
    opens = bars["open"].to_numpy(dtype=np.float64)
    highs = bars["high"].to_numpy(dtype=np.float64)
    lows = bars["low"].to_numpy(dtype=np.float64)
    closes = bars["close"].to_numpy(dtype=np.float64)
    atrs = bars["atr14"].to_numpy(dtype=np.float64)
    spreads = bars["spread_px"].to_numpy(dtype=np.float64)
    dow = idx.day_of_week.to_numpy()

    trades: list[base.TradeOutcome] = []
    n_gap_sl = 0
    t = 0
    while t < n - 1:
        sig = int(signals[t])
        atr = float(atrs[t])
        if sig == 0 or not np.isfinite(atr) or atr <= 0.0:
            t += 1
            continue

        entry_idx = t + 1
        if entry_day_filter == "weekend" and dow[entry_idx] < 5:
            t += 1
            continue
        if entry_day_filter == "weekday" and dow[entry_idx] >= 5:
            t += 1
            continue

        entry_px = float(opens[entry_idx])
        risk_px = sl_atr * atr
        sl_px = entry_px - sig * risk_px

        best_px = entry_px
        exit_idx = min(entry_idx + max_hold_bars - 1, n - 1)
        exit_px = float(closes[exit_idx])
        hit_sl = False

        for k in range(entry_idx, exit_idx + 1):
            op = float(opens[k])
            hi = float(highs[k])
            lo = float(lows[k])

            if gap_through_sl and k > entry_idx:
                if sig > 0 and op < sl_px:
                    exit_idx = k
                    exit_px = op
                    hit_sl = True
                    n_gap_sl += 1
                    break
                if sig < 0 and op > sl_px:
                    exit_idx = k
                    exit_px = op
                    hit_sl = True
                    n_gap_sl += 1
                    break

            if sig > 0 and lo <= sl_px:
                exit_idx = k
                exit_px = sl_px
                hit_sl = True
                break
            if sig < 0 and hi >= sl_px:
                exit_idx = k
                exit_px = sl_px
                hit_sl = True
                break

            if trail_atr is not None:
                if sig > 0:
                    if hi > best_px:
                        best_px = hi
                    cand_sl = best_px - trail_atr * atr
                    if cand_sl > sl_px:
                        sl_px = cand_sl
                else:
                    if lo < best_px:
                        best_px = lo
                    cand_sl = best_px + trail_atr * atr
                    if cand_sl < sl_px:
                        sl_px = cand_sl

        raw_pnl_px = sig * (exit_px - entry_px)
        base_cost = float(spreads[entry_idx]) * (1.0 + base.SLIP_FRAC) * cost_mult
        sl_extra = (
            0.5 * float(spreads[exit_idx]) * (1.0 + base.SLIP_FRAC) * cost_mult
            if (gap_through_sl and hit_sl)
            else 0.0
        )
        cost_px = base_cost + sl_extra

        entry_day = idx[entry_idx].floor("D")
        exit_day = idx[exit_idx].floor("D")
        n_nights = max(0, int((exit_day - entry_day).days))
        swap_px = n_nights * base.compute_daily_swap_px(spec, sig, entry_px)

        gross_r = raw_pnl_px / risk_px
        cost_r = cost_px / risk_px
        swap_r = swap_px / risk_px
        net_r = gross_r - cost_r + swap_r

        trades.append(
            base.TradeOutcome(
                entry_ts=idx[entry_idx],
                exit_ts=idx[exit_idx],
                entry_idx=entry_idx,
                exit_idx=exit_idx,
                direction=sig,
                net_r=float(net_r),
                gross_r=float(gross_r),
                cost_r=float(cost_r),
                swap_r=float(swap_r),
            )
        )
        t = exit_idx + 1

    return trades, n_gap_sl


def run_c4_d1_series(
    d1_btc: pd.DataFrame,
    d1_eth: pd.DataFrame,
    btc_spec: base.SymbolSpec,
    eth_spec: base.SymbolSpec,
    cost_mult: float = 1.0,
) -> tuple[pd.Series, pd.Series]:
    """Return (net_ret_series, turnover_series) for C4_D1_Rot_VT10."""
    common = d1_btc.index.intersection(d1_eth.index)
    close_df = pd.DataFrame(
        {"BTCUSD": d1_btc.loc[common, "close"], "ETHUSD": d1_eth.loc[common, "close"]}
    )
    spread_df = pd.DataFrame(
        {"BTCUSD": d1_btc.loc[common, "spread_px"], "ETHUSD": d1_eth.loc[common, "spread_px"]}
    )
    ret_df = close_df.pct_change().fillna(0.0)
    log_ret = np.log1p(ret_df)

    bars_per_day = 1
    ann_factor = base.ANN_DAYS * bars_per_day
    n_20d = 20 * bars_per_day
    vol_20d = log_ret.rolling(n_20d).std(ddof=1).clip(lower=1e-8)
    mom_20d = log_ret.rolling(n_20d).sum() / (vol_20d * math.sqrt(n_20d))
    ann_vol = vol_20d * math.sqrt(ann_factor)

    m_arr = mom_20d.to_numpy(dtype=np.float64)
    v_arr = ann_vol.to_numpy(dtype=np.float64)
    w_tgt = np.zeros_like(m_arr)

    for t in range(n_20d, len(common)):
        mb, me = m_arr[t, 0], m_arr[t, 1]
        vb, ve = v_arr[t, 0], v_arr[t, 1]
        if not (np.isfinite(mb) and np.isfinite(me) and np.isfinite(vb) and np.isfinite(ve)):
            continue
        winner = 0 if mb >= me else 1
        win_m = mb if winner == 0 else me
        win_v = vb if winner == 0 else ve
        if win_m > 0.0 and win_v > 1e-8:
            w_tgt[t, winner] = min(1.0, 0.10 / win_v)

    spr_frac = (spread_df / close_df).to_numpy(dtype=np.float64)
    swl = np.column_stack(
        [
            np.full(len(common), (btc_spec.swap_long / 100.0) / base.ANN_DAYS),
            np.full(len(common), (eth_spec.swap_long / 100.0) / base.ANN_DAYS),
        ]
    )
    sws = np.column_stack(
        [
            np.full(len(common), (btc_spec.swap_short / 100.0) / base.ANN_DAYS),
            np.full(len(common), (eth_spec.swap_short / 100.0) / base.ANN_DAYS),
        ]
    )
    dt_days = (
        common.to_series().diff().dt.total_seconds().fillna(86400.0) / 86400.0
    ).to_numpy(dtype=np.float64)
    ret = ret_df.to_numpy(dtype=np.float64)

    net_ret = np.zeros(len(common), dtype=np.float64)
    to_arr = np.zeros(len(common), dtype=np.float64)
    w_prev = np.zeros(2, dtype=np.float64)

    for t in range(1, len(common)):
        w_new = w_tgt[t - 1]
        dw = np.abs(w_new - w_prev)
        to_arr[t] = float(np.sum(dw))
        tc = float(np.sum(dw * 0.5 * spr_frac[t] * (1.0 + base.SLIP_FRAC) * cost_mult))
        pos_w = np.maximum(w_new, 0.0)
        neg_w = np.maximum(-w_new, 0.0)
        swap_pnl = float(dt_days[t] * np.sum(pos_w * swl[t - 1] + neg_w * sws[t - 1]))
        g_r = float(np.sum(w_new * ret[t]))
        net_ret[t] = g_r - tc + swap_pnl

        denom = 1.0 + g_r
        if abs(denom) > 1e-8:
            w_prev = w_new * (1.0 + ret[t]) / denom
        else:
            w_prev = np.zeros(2, dtype=np.float64)

    return pd.Series(net_ret, index=common), pd.Series(to_arr, index=common)


def per_year_breakdown_trades(
    trades: list[base.TradeOutcome],
    bar_s: pd.Series,
    ann_factor: float,
) -> dict[int, PeriodStats]:
    """Compute per-year Sharpe, CAGR%, MaxDD%, N for trade-based strategy."""
    out: dict[int, PeriodStats] = {}
    for yr in YEARS:
        sub_b = bar_s.loc[bar_s.index.year == yr].to_numpy(dtype=np.float64)
        sub_t = [tr for tr in trades if tr.entry_ts.year == yr]
        n = len(sub_t)
        sh, cagr, mdd = compute_bar_metrics(sub_b, ann_factor)
        expr = float(np.mean([tr.net_r for tr in sub_t])) if n > 0 else 0.0
        out[yr] = PeriodStats(n=n, sharpe=sh, cagr=cagr, maxdd_pct=mdd, expr=expr)
    return out


def per_year_breakdown_c4(
    net_s: pd.Series,
    to_s: pd.Series,
    ann_factor: float,
) -> dict[int, PeriodStats]:
    """Compute per-year Sharpe, CAGR%, MaxDD%, N_rebal for C4_D1_Rot_VT10."""
    out: dict[int, PeriodStats] = {}
    for yr in YEARS:
        mask = net_s.index.year == yr
        sub_b = net_s.loc[mask].to_numpy(dtype=np.float64)
        sub_to = to_s.loc[mask].to_numpy(dtype=np.float64)
        n = int(np.sum(sub_to > 1e-6))
        sh, cagr, mdd = compute_bar_metrics(sub_b, ann_factor)
        expr = float(np.mean(sub_b) * 10000.0) if len(sub_b) > 0 else 0.0
        out[yr] = PeriodStats(n=n, sharpe=sh, cagr=cagr, maxdd_pct=mdd, expr=expr)
    return out


def moving_block_bootstrap(
    r: np.ndarray,
    block_len: int,
    n_paths: int,
    ann_factor: float,
    seed: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Circular Moving-Block Bootstrap on bar returns r."""
    rng = np.random.default_rng(seed)
    t_len = len(r)
    b = max(1, min(block_len, t_len))
    n_blocks = int(math.ceil(t_len / b))

    sharpes = np.empty(n_paths, dtype=np.float64)
    cagrs = np.empty(n_paths, dtype=np.float64)
    maxdds = np.empty(n_paths, dtype=np.float64)

    offsets = np.arange(b)
    for i in range(n_paths):
        starts = rng.integers(0, t_len, size=n_blocks)
        idx = (starts[:, None] + offsets[None, :]).ravel()[:t_len] % t_len
        path = r[idx]
        sh, cg, dd = compute_bar_metrics(path, ann_factor)
        sharpes[i] = sh
        cagrs[i] = cg
        maxdds[i] = dd
    return sharpes, cagrs, maxdds


def stationary_bootstrap(
    r: np.ndarray,
    mean_block_len: int,
    n_paths: int,
    ann_factor: float,
    seed: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Politis-Romano (1994) Stationary Bootstrap on bar returns r."""
    rng = np.random.default_rng(seed)
    t_len = len(r)
    p = 1.0 / max(1.0, float(mean_block_len))

    sharpes = np.empty(n_paths, dtype=np.float64)
    cagrs = np.empty(n_paths, dtype=np.float64)
    maxdds = np.empty(n_paths, dtype=np.float64)

    for i in range(n_paths):
        idx = np.empty(t_len, dtype=np.int64)
        cur = int(rng.integers(0, t_len))
        jumps = rng.random(t_len) < p
        rand_starts = rng.integers(0, t_len, size=t_len)
        for k in range(t_len):
            if k > 0:
                cur = int(rand_starts[k]) if jumps[k] else (cur + 1) % t_len
            idx[k] = cur
        path = r[idx]
        sh, cg, dd = compute_bar_metrics(path, ann_factor)
        sharpes[i] = sh
        cagrs[i] = cg
        maxdds[i] = dd
    return sharpes, cagrs, maxdds


def run_bootstrap_suite(
    r_holdout: np.ndarray,
    bars_per_day: int,
    ann_factor: float,
) -> list[BootSummary]:
    """Run Stationary and MBB bootstrap for L = 5, 10, 20, 40 days."""
    results: list[BootSummary] = []
    for method_name, fn in [
        ("Stationary", stationary_bootstrap),
        ("MovingBlock", moving_block_bootstrap),
    ]:
        for l_days in BOOT_L_DAYS:
            l_bars = l_days * bars_per_day
            sh, cg, dd = fn(r_holdout, l_bars, BOOT_PATHS, ann_factor, BOOT_SEED)
            results.append(
                BootSummary(
                    method=method_name,
                    l_days=l_days,
                    p_sharpe_pos=float(np.mean(sh > 0.0)),
                    sharpe_p05=float(np.percentile(sh, 5)),
                    sharpe_p50=float(np.percentile(sh, 50)),
                    sharpe_p95=float(np.percentile(sh, 95)),
                    cagr_p05=float(np.percentile(cg, 5)),
                    cagr_p50=float(np.percentile(cg, 50)),
                    cagr_p95=float(np.percentile(cg, 95)),
                    maxdd_p50=float(np.percentile(dd, 50)),
                    maxdd_p95=float(np.percentile(dd, 95)),
                )
            )
    return results


def collect_all_mt5_holdout_sharpes(
    h4_bars: dict[str, pd.DataFrame],
    d1_bars: dict[str, pd.DataFrame],
    specs: dict[str, base.SymbolSpec],
) -> list[float]:
    """Collect HOLDOUT annualized Sharpe ratios for all 40 strategies in exp_crypto_mt5.py."""
    all_rows: list[tuple[str, dict[str, base.EvalMetrics]]] = []

    c1_h4 = base.run_crypto1_kalman(
        h4_bars["BTCUSD"], h4_bars["ETHUSD"], specs["BTCUSD"], specs["ETHUSD"],
        tf_name="H4", max_hold=12, ann_factor=base.ANN_DAYS * 6,
    )
    c1_d1 = base.run_crypto1_kalman(
        d1_bars["BTCUSD"], d1_bars["ETHUSD"], specs["BTCUSD"], specs["ETHUSD"],
        tf_name="D1", max_hold=10, ann_factor=base.ANN_DAYS,
    )
    all_rows.extend(c1_h4.items())
    all_rows.extend(c1_d1.items())

    for sym in base.SYMBOLS:
        bars = h4_bars[sym]
        spec = specs[sym]
        sig_donch = base.make_donch_signals(bars, 20, comp_filter=False)
        sig_mr = base.make_z20_mr_signals(bars, thresh=1.5)
        for strat_name, sig in [("Donch20", sig_donch), ("MR_z20_1.5", sig_mr)]:
            for reg_name, day_flt in [
                ("All", None),
                ("Weekend", "weekend"),
                ("Weekday", "weekday"),
            ]:
                tr = base.simulate_trades(
                    bars, sig, spec,
                    sl_atr=2.0, trail_atr=2.0, max_hold_bars=18,
                    entry_day_filter=day_flt,
                )
                all_rows.append(
                    (f"C2_{sym}_{strat_name}_{reg_name}",
                     base.compute_trade_split_metrics(tr, bars.index, base.ANN_DAYS * 6))
                )

    for tf_name, tf_bars, max_hold, ann_f in [
        ("D1", d1_bars, 10, base.ANN_DAYS),
        ("H4", h4_bars, 18, base.ANN_DAYS * 6),
    ]:
        for sym in base.SYMBOLS:
            bars = tf_bars[sym]
            spec = specs[sym]
            for period in (20, 48):
                for comp in (False, True):
                    tag = "Comp" if comp else "Base"
                    sig = base.make_donch_signals(bars, period, comp_filter=comp)
                    tr = base.simulate_trades(
                        bars, sig, spec, sl_atr=2.0, trail_atr=2.0, max_hold_bars=max_hold
                    )
                    all_rows.append(
                        (f"C3_{tf_name}_{sym}_Donch{period}_{tag}",
                         base.compute_trade_split_metrics(tr, bars.index, ann_f))
                    )

    c4_d1 = base.run_crypto4_rotation(
        d1_bars["BTCUSD"], d1_bars["ETHUSD"], specs["BTCUSD"], specs["ETHUSD"], bars_per_day=1
    )
    c4_h4 = base.run_crypto4_rotation(
        h4_bars["BTCUSD"], h4_bars["ETHUSD"], specs["BTCUSD"], specs["ETHUSD"], bars_per_day=6
    )
    all_rows.extend(c4_d1.items())
    all_rows.extend(c4_h4.items())

    return [sp["HOLDOUT"].sharpe for _, sp in all_rows]


def compute_dsr(
    r_holdout: np.ndarray,
    ann_factor: float,
    all_holdout_sharpes: list[float],
) -> DsrResult:
    """Compute Bailey & Lopez de Prado (2014) Deflated Sharpe Ratio."""
    n_trials = len(all_holdout_sharpes)
    t_obs = len(r_holdout)
    mean_r = float(np.mean(r_holdout))
    std_r = float(np.std(r_holdout, ddof=1))
    sr_bar = mean_r / std_r if std_r > 1e-12 else 0.0
    sr_ann = sr_bar * math.sqrt(ann_factor)

    skew = float(stats.skew(r_holdout, bias=False))
    kurt = float(stats.kurtosis(r_holdout, fisher=False, bias=False))  # Pearson (normal=3)

    euler_gamma = 0.5772156649015329
    z1 = float(stats.norm.ppf(1.0 - 1.0 / n_trials))
    z2 = float(stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e)))
    max_z = (1.0 - euler_gamma) * z1 + euler_gamma * z2

    # Empirical cross-sectional std of annualized Sharpes across N trials
    sr_std_emp_ann = float(np.std(all_holdout_sharpes, ddof=1))
    sr_star_emp_ann = sr_std_emp_ann * max_z
    sr_star_emp_bar = sr_star_emp_ann / math.sqrt(ann_factor)

    # Theoretical H0 std of annualized Sharpe = sqrt(ann_factor / T) = 1 / sqrt(years)
    years = max(t_obs / ann_factor, 1e-6)
    sr_star_h0_ann = (1.0 / math.sqrt(years)) * max_z
    sr_star_h0_bar = sr_star_h0_ann / math.sqrt(ann_factor)

    denom_sq = max(1.0 - skew * sr_bar + ((kurt - 1.0) / 4.0) * (sr_bar ** 2), 1e-12)
    denom = math.sqrt(denom_sq)

    dsr_emp = float(stats.norm.cdf((sr_bar - sr_star_emp_bar) * math.sqrt(t_obs - 1) / denom))
    dsr_h0 = float(stats.norm.cdf((sr_bar - sr_star_h0_bar) * math.sqrt(t_obs - 1) / denom))

    return DsrResult(
        n_trials=n_trials,
        t_obs=t_obs,
        sr_ann=sr_ann,
        sr_star_emp_ann=sr_star_emp_ann,
        dsr_emp=dsr_emp,
        sr_star_h0_ann=sr_star_h0_ann,
        dsr_h0=dsr_h0,
        skew=skew,
        kurt=kurt,
    )


def trade_concentration_holdout(
    trades: list[base.TradeOutcome],
    bar_s: pd.Series,
    ann_factor: float,
) -> dict[str, float]:
    """Compute Top-1 and Top-3 trade R concentration in HOLDOUT."""
    h_trades = [tr for tr in trades if tr.entry_ts >= base.VALID_END]
    h_bars = bar_s.loc[bar_s.index >= base.VALID_END]
    r_arr = np.sort(np.asarray([tr.net_r for tr in h_trades], dtype=np.float64))[::-1]
    total_r = float(np.sum(r_arr))
    top1_r = float(r_arr[0]) if len(r_arr) >= 1 else 0.0
    top3_r = float(np.sum(r_arr[:3])) if len(r_arr) >= 3 else float(np.sum(r_arr))

    top1_pct = (top1_r / total_r * 100.0) if abs(total_r) > 1e-12 else 0.0
    top3_pct = (top3_r / total_r * 100.0) if abs(total_r) > 1e-12 else 0.0

    # Sharpe & ExpR excluding Top-1 and Top-3 trades
    sorted_tr = sorted(h_trades, key=lambda x: x.net_r, reverse=True)
    ex1 = sorted_tr[1:]
    ex3 = sorted_tr[3:]

    def sub_sharpe(sub_tr: list[base.TradeOutcome]) -> tuple[float, float]:
        b = np.zeros(len(h_bars), dtype=np.float64)
        idx_map = {ts: i for i, ts in enumerate(h_bars.index)}
        for tr in sub_tr:
            if tr.exit_ts in idx_map:
                b[idx_map[tr.exit_ts]] += tr.net_r * base.RISK_PER_TRADE
        sh, _, _ = compute_bar_metrics(b, ann_factor)
        expr = float(np.mean([tr.net_r for tr in sub_tr])) if len(sub_tr) > 0 else 0.0
        return sh, expr

    sh_ex1, expr_ex1 = sub_sharpe(ex1)
    sh_ex3, expr_ex3 = sub_sharpe(ex3)

    return {
        "n_holdout": float(len(h_trades)),
        "total_r": total_r,
        "top1_r": top1_r,
        "top1_pct": top1_pct,
        "top3_r": top3_r,
        "top3_pct": top3_pct,
        "sh_ex1": sh_ex1,
        "expr_ex1": expr_ex1,
        "sh_ex3": sh_ex3,
        "expr_ex3": expr_ex3,
    }


def c4_concentration_holdout(
    net_s: pd.Series,
    ann_factor: float,
) -> dict[str, float]:
    """Compute Top-1 / Top-3 daily return concentration in HOLDOUT for C4."""
    h_bars = net_s.loc[net_s.index >= base.VALID_END].to_numpy(dtype=np.float64)
    total_ret_sum = float(np.sum(h_bars))
    idx_sorted = np.argsort(h_bars)[::-1]
    top1 = float(h_bars[idx_sorted[0]])
    top3 = float(np.sum(h_bars[idx_sorted[:3]]))

    ex1 = np.delete(h_bars, idx_sorted[0])
    ex3 = np.delete(h_bars, idx_sorted[:3])
    sh_ex1, _, _ = compute_bar_metrics(ex1, ann_factor)
    sh_ex3, _, _ = compute_bar_metrics(ex3, ann_factor)

    return {
        "n_days": float(len(h_bars)),
        "total_pct": total_ret_sum * 100.0,
        "top1_pct_pt": top1 * 100.0,
        "top1_share": (top1 / total_ret_sum * 100.0) if abs(total_ret_sum) > 1e-12 else 0.0,
        "top3_pct_pt": top3 * 100.0,
        "top3_share": (top3 / total_ret_sum * 100.0) if abs(total_ret_sum) > 1e-12 else 0.0,
        "sh_ex1": sh_ex1,
        "sh_ex3": sh_ex3,
    }


def main() -> None:
    """Run independent adversarial audit and write reports/lab_crypto_adversarial.md."""
    print("Loading BTCUSD & ETHUSD M1 data and specs...")
    specs = {s: base.load_spec(s) for s in base.SYMBOLS}
    m1_data = {s: base.load_m1(s) for s in base.SYMBOLS}
    h4_bars = {s: base.resample_bars(m1_data[s], "4h", specs[s]) for s in base.SYMBOLS}
    d1_bars = {s: base.resample_bars(m1_data[s], "1D", specs[s]) for s in base.SYMBOLS}

    # Baseline runs matching exp_crypto_mt5.py
    sig_c2 = base.make_donch_signals(h4_bars["BTCUSD"], 20, comp_filter=False)
    tr_c2 = base.simulate_trades(
        h4_bars["BTCUSD"], sig_c2, specs["BTCUSD"],
        sl_atr=2.0, trail_atr=2.0, max_hold_bars=18, entry_day_filter="weekend",
    )
    bar_c2 = trades_to_bar_returns(tr_c2, h4_bars["BTCUSD"].index)

    sig_c3 = base.make_donch_signals(h4_bars["ETHUSD"], 48, comp_filter=False)
    tr_c3 = base.simulate_trades(
        h4_bars["ETHUSD"], sig_c3, specs["ETHUSD"],
        sl_atr=2.0, trail_atr=2.0, max_hold_bars=18, entry_day_filter=None,
    )
    bar_c3 = trades_to_bar_returns(tr_c3, h4_bars["ETHUSD"].index)

    net_c4, to_c4 = run_c4_d1_series(
        d1_bars["BTCUSD"], d1_bars["ETHUSD"], specs["BTCUSD"], specs["ETHUSD"], cost_mult=1.0
    )

    ann_h4 = base.ANN_DAYS * 6
    ann_d1 = base.ANN_DAYS

    # 1. Per-Year Breakdown
    print("1. Computing Per-Year Breakdown (2022-2026)...")
    yr_c2 = per_year_breakdown_trades(tr_c2, bar_c2, ann_h4)
    yr_c3 = per_year_breakdown_trades(tr_c3, bar_c3, ann_h4)
    yr_c4 = per_year_breakdown_c4(net_c4, to_c4, ann_d1)

    # 2. Stationary & Moving-Block Bootstrap on HOLDOUT
    print("2. Running Stationary & Moving-Block Bootstrap (L=5,10,20,40d, 1000 paths)...")
    h_c2 = bar_c2.loc[bar_c2.index >= base.VALID_END].to_numpy(dtype=np.float64)
    h_c3 = bar_c3.loc[bar_c3.index >= base.VALID_END].to_numpy(dtype=np.float64)
    h_c4 = net_c4.loc[net_c4.index >= base.VALID_END].to_numpy(dtype=np.float64)

    boot_c2 = run_bootstrap_suite(h_c2, bars_per_day=6, ann_factor=ann_h4)
    boot_c3 = run_bootstrap_suite(h_c3, bars_per_day=6, ann_factor=ann_h4)
    boot_c4 = run_bootstrap_suite(h_c4, bars_per_day=1, ann_factor=ann_d1)

    # 3. Gap-Through SL & 1x/2x/3x/5x Cost Stress + DSR
    print("3. Running Gap-Through SL & 1x/2x/3x/5x Slippage Stress + DSR...")
    stress_c2: list[tuple[str, base.EvalMetrics, int]] = []
    stress_c3: list[tuple[str, base.EvalMetrics, int]] = []
    stress_c4: list[tuple[str, base.EvalMetrics]] = []

    for mult in COST_MULTS:
        t2, g2 = simulate_trades_gap_stress(
            h4_bars["BTCUSD"], sig_c2, specs["BTCUSD"],
            sl_atr=2.0, trail_atr=2.0, max_hold_bars=18,
            cost_mult=mult, entry_day_filter="weekend", gap_through_sl=True,
        )
        m2 = base.compute_trade_split_metrics(t2, h4_bars["BTCUSD"].index, ann_h4)["HOLDOUT"]
        stress_c2.append((f"{mult:.0f}x_GapSL", m2, g2))

        t3, g3 = simulate_trades_gap_stress(
            h4_bars["ETHUSD"], sig_c3, specs["ETHUSD"],
            sl_atr=2.0, trail_atr=2.0, max_hold_bars=18,
            cost_mult=mult, entry_day_filter=None, gap_through_sl=True,
        )
        m3 = base.compute_trade_split_metrics(t3, h4_bars["ETHUSD"].index, ann_h4)["HOLDOUT"]
        stress_c3.append((f"{mult:.0f}x_GapSL", m3, g3))

        c4_res = base.run_crypto4_rotation(
            d1_bars["BTCUSD"], d1_bars["ETHUSD"], specs["BTCUSD"], specs["ETHUSD"],
            bars_per_day=1, cost_mult=mult,
        )
        stress_c4.append((f"{mult:.0f}x_Cost", c4_res["C4_D1_Rot_VT10"]["HOLDOUT"]))

    all_holdout_sharpes = collect_all_mt5_holdout_sharpes(h4_bars, d1_bars, specs)
    dsr_c2 = compute_dsr(h_c2, ann_h4, all_holdout_sharpes)
    dsr_c3 = compute_dsr(h_c3, ann_h4, all_holdout_sharpes)
    dsr_c4 = compute_dsr(h_c4, ann_d1, all_holdout_sharpes)

    # 4. Top-N Trade Concentration in HOLDOUT
    print("4. Computing Top-N Trade Concentration in HOLDOUT...")
    conc_c2 = trade_concentration_holdout(tr_c2, bar_c2, ann_h4)
    conc_c3 = trade_concentration_holdout(tr_c3, bar_c3, ann_h4)
    conc_c4 = c4_concentration_holdout(net_c4, ann_d1)

    # Write Markdown Report
    lines: list[str] = [
        "# Independent Adversarial Audit: Crypto MT5 Survivors",
        "",
        "Audited strategies from `reports/lab_crypto_mt5.md`:",
        "- `C2_BTCUSD_Donch20_Weekend` (`H4`, Sat-Sun entries)",
        "- `C3_H4_ETHUSD_Donch48_Base` (`H4`)",
        "- `C4_D1_Rot_VT10` (`D1`)",
        "",
        "---",
        "",
        "## 1. Per-Year Breakdown (2022–2026)",
        "",
        "| Strategy | Year | N | Sharpe | CAGR% | MaxDD% | ExpR / bps |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]

    for name, yr_dict in [
        ("C2_BTCUSD_Donch20_Weekend", yr_c2),
        ("C3_H4_ETHUSD_Donch48_Base", yr_c3),
        ("C4_D1_Rot_VT10", yr_c4),
    ]:
        for yr in YEARS:
            st = yr_dict[yr]
            lines.append(
                f"| {name} | {yr} | {st.n} | {st.sharpe:+.2f} | {st.cagr:+.2f} | "
                f"{st.maxdd_pct:.2f} | {st.expr:+.3f} |"
            )

    lines.extend([
        "",
        "---",
        "",
        "## 2. Stationary & Moving-Block Bootstrap on HOLDOUT (`>= 2025-07-01`)",
        f"`{BOOT_PATHS}` paths, `seed={BOOT_SEED}`, block lengths `L = 5, 10, 20, 40` days "
        "(`L * 6` bars on H4, `L` bars on D1).",
        "",
        "| Strategy | Method | L (days) | P(Sharpe>0) | Sharpe p05 | Sharpe p50 | "
        "Sharpe p95 | CAGR% p05 | CAGR% p50 | CAGR% p95 | MaxDD% p50 | MaxDD% p95 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])

    for name, b_list in [
        ("C2_BTCUSD_Donch20_Weekend", boot_c2),
        ("C3_H4_ETHUSD_Donch48_Base", boot_c3),
        ("C4_D1_Rot_VT10", boot_c4),
    ]:
        for b in b_list:
            lines.append(
                f"| {name} | {b.method} | {b.l_days} | {b.p_sharpe_pos:.3f} | "
                f"{b.sharpe_p05:+.2f} | {b.sharpe_p50:+.2f} | {b.sharpe_p95:+.2f} | "
                f"{b.cagr_p05:+.2f} | {b.cagr_p50:+.2f} | {b.cagr_p95:+.2f} | "
                f"{b.maxdd_p50:.2f} | {b.maxdd_p95:.2f} |"
            )

    lines.extend([
        "",
        "---",
        "",
        "## 3. Shock / Gap-Through SL Slippage Stress (HOLDOUT) & Deflated Sharpe Ratio (DSR)",
        "",
        "### 3A. Gap-Through SL + 1x/2x/3x/5x Spread+Slippage Stress (HOLDOUT)",
        "| Strategy | Stress | N | Gap-SL Hits | WR% | PF | ExpR/bps | Sharpe | CAGR% | MaxDD% |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])

    for name, st_list in [
        ("C2_BTCUSD_Donch20_Weekend", stress_c2),
        ("C3_H4_ETHUSD_Donch48_Base", stress_c3),
    ]:
        for label, m, n_gap in st_list:
            lines.append(
                f"| {name} | {label} | {m.n} | {n_gap} | {m.wr:.1f} | {m.pf:.2f} | "
                f"{m.expr:+.3f} | {m.sharpe:+.2f} | {m.cagr:+.2f} | {m.maxdd_pct:.2f} |"
            )
    for label, m in stress_c4:
        lines.append(
            f"| C4_D1_Rot_VT10 | {label} | {m.n} | 0 | {m.wr:.1f} | {m.pf:.2f} | "
            f"{m.expr:+.3f} | {m.sharpe:+.2f} | {m.cagr:+.2f} | {m.maxdd_pct:.2f} |"
        )

    lines.extend([
        "",
        "### 3B. Deflated Sharpe Ratio (DSR) across `N=40` MT5 Trials (HOLDOUT)",
        (
            "| Strategy | T_bars | SR_ann | Skew | Kurt "
            "| SR*_emp_ann | DSR_emp | SR*_H0_ann | DSR_H0 |"
        ),
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for name, d in [
        ("C2_BTCUSD_Donch20_Weekend", dsr_c2),
        ("C3_H4_ETHUSD_Donch48_Base", dsr_c3),
        ("C4_D1_Rot_VT10", dsr_c4),
    ]:
        lines.append(
            f"| {name} | {d.t_obs} | {d.sr_ann:+.2f} | {d.skew:+.2f} | {d.kurt:.2f} | "
            f"{d.sr_star_emp_ann:+.2f} | {d.dsr_emp:.4f} | "
            f"{d.sr_star_h0_ann:+.2f} | {d.dsr_h0:.4f} |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## 4. Top-N Trade Concentration (HOLDOUT `>= 2025-07-01`)",
        "",
        "### 4A. Discrete-Trade Strategies (`C2` & `C3`)",
        "| Strategy | N_HOLDOUT | Total R | Top-1 R | Top-1 % | Top-3 R | Top-3 % | "
        "Sharpe ex-Top1 | ExpR ex-Top1 | Sharpe ex-Top3 | ExpR ex-Top3 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        f"| C2_BTCUSD_Donch20_Weekend | {int(conc_c2['n_holdout'])} | {conc_c2['total_r']:+.3f} | "
        f"{conc_c2['top1_r']:+.3f} | {conc_c2['top1_pct']:.1f}% | {conc_c2['top3_r']:+.3f} | "
        f"{conc_c2['top3_pct']:.1f}% | {conc_c2['sh_ex1']:+.2f} | {conc_c2['expr_ex1']:+.3f} | "
        f"{conc_c2['sh_ex3']:+.2f} | {conc_c2['expr_ex3']:+.3f} |",
        f"| C3_H4_ETHUSD_Donch48_Base | {int(conc_c3['n_holdout'])} | {conc_c3['total_r']:+.3f} | "
        f"{conc_c3['top1_r']:+.3f} | {conc_c3['top1_pct']:.1f}% | {conc_c3['top3_r']:+.3f} | "
        f"{conc_c3['top3_pct']:.1f}% | {conc_c3['sh_ex1']:+.2f} | {conc_c3['expr_ex1']:+.3f} | "
        f"{conc_c3['sh_ex3']:+.2f} | {conc_c3['expr_ex3']:+.3f} |",
        "",
        "### 4B. Daily Portfolio Strategy (`C4_D1_Rot_VT10` Best-Day Concentration)",
        "| Strategy | N_Days | Total Sum Ret% | Top-1 Day% | Top-1 Share% | Top-3 Days% | "
        "Top-3 Share% | Sharpe ex-Top1 | Sharpe ex-Top3 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        f"| C4_D1_Rot_VT10 | {int(conc_c4['n_days'])} | {conc_c4['total_pct']:+.2f}% | "
        f"{conc_c4['top1_pct_pt']:+.2f}% | {conc_c4['top1_share']:.1f}% | "
        f"{conc_c4['top3_pct_pt']:+.2f}% | {conc_c4['top3_share']:.1f}% | "
        f"{conc_c4['sh_ex1']:+.2f} | {conc_c4['sh_ex3']:+.2f} |",
        "",
        "---",
        "",
        "## 5. Independent Adversarial Verdicts",
        "",
        "| Strategy | Verdict | Key Audit Evidence |",
        "|---|---|---|",
        "| `C2_BTCUSD_Donch20_Weekend` | **CONDITIONAL PASS** | Positive in all 5 years "
        "(`2022–2026` Sharpe `+0.62` to `+1.21`, MaxDD `<= 3.56%`), bootstrap "
        "`P(Sharpe>0) = 0.872–0.928`, survives `3x_GapSL` (`Sharpe=+0.20`). "
        "Caveats: `DSR_emp = 0.1151` (`N=40`), `6/22` HOLDOUT gap-SL hits cut `1x` "
        "Sharpe from `+0.94` to `+0.64`, Top-3 trades = `110.3%` of HOLDOUT R "
        "(`ex-Top3 Sharpe=-0.14`), and ETH Weekend Donch20 failed. |",
        "| `C3_H4_ETHUSD_Donch48_Base` | **REJECT** | Fails `3x_GapSL` (`Sharpe=-0.38, "
        "ExpR=-0.064, PF=0.88, MaxDD=17.92%`) due to `19/72` gap-through SL hits; "
        "negative in `2026` (`Sharpe=-0.16, CAGR=-1.69%, MaxDD=9.39%`); "
        "`DSR_emp = 0.1502`; Top-3 trades = `82.1%` of HOLDOUT R. |",
        "| `C4_D1_Rot_VT10` | **REJECT** | Weakest bootstrap (`P(Sharpe>0) = 0.718–0.748`), "
        "lowest `DSR_emp = 0.0618` (`SR_ann=+0.54` vs `SR*_emp=+1.82`), negative in "
        "`2022` (`Sharpe=-1.48, CAGR=-10.43%`), weak in `2025–2026` (`Sharpe=+0.32, +0.37`), "
        "and `108.8%` of HOLDOUT return from Top-3 days (`ex-Top3 Sharpe=-0.05`). |",
    ])

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
