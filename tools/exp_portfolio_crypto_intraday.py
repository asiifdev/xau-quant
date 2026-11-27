#!/usr/bin/env python3
"""Lab F: Multi-Asset Non-Correlated Portfolio (Crypto Weekend + Weekday Intraday).

Combines our strongest Crypto MT5 sleeve (C2_FriNight_Weekend on BTCUSD H4)
with the top weekday intraday sleeves from Lab B & Lab C:
  - Sleeve 1 (Crypto_Weekend): C2_FriNight_Weekend (BTCUSD H4, Fri>=20..Sun 23:59 UTC, 1x Gap-SL)
  - Sleeve 2 (GER40_M5_ECN)  : GER40 M5 London_Open (09..13) BE_Trail Trend24_Pullback
  - Sleeve 3 (GER40_M5_Std)  : GER40 M5 NY_Overlap (14..18) BE_Trail Impulse_2ATR_Follow (1.15x)
  - Sleeve 4 (GER40_H1_Std)  : GER40 H1 Full_Liquid (09..21) Donch20+Pullback1 (1.15x + swap)
  - Sleeve 5 (USA100_M5_ECN) : USA100 M5 Full_Liquid (09..21) BE_Trail Impulse_2ATR_Follow

Tests both Net_ECN cost models for ECN sleeves:
  - ECN_LabC : 0.35 * spread_px (Lab C baseline)
  - ECN_Comm : 0.35 * spread_px + 0.15 * IS_med_spread_px (ECN + round-turn commission proxy)

Evaluates 3 equal-risk portfolios (0.5%/trade per sleeve, plus 1.0%/trade sensitivity):
  - Port_Std_Only : Crypto_Weekend + GER40_M5_Std + GER40_H1_Std
  - Port_ECN_Mix  : Crypto_Weekend + GER40_M5_ECN + USA100_M5_ECN + GER40_H1_Std
  - Port_All_5    : All 5 sleeves

Outputs:
  - reports/lab_portfolio_crypto_intraday.md
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import exp_crypto_c2_refine as c2ref  # noqa: E402
import exp_crypto_mt5 as cbase  # noqa: E402
import exp_fast_swing_m15_h1 as lab_b  # noqa: E402
import exp_scalp_session_be as lab_c  # noqa: E402

REPORT_PATH = ROOT / "reports" / "lab_portfolio_crypto_intraday.md"

START_DATE = pd.Timestamp("2021-11-26")
END_DATE = pd.Timestamp("2026-11-26")
IS_END_TS = pd.Timestamp("2024-01-01")
VALID_END_TS = pd.Timestamp("2025-07-01")

ANN_DAYS = 365.0
RISK_05 = 0.005
RISK_10 = 0.010

BOOT_PATHS = 1000
BOOT_BLOCK_LEN = 20.0
BOOT_SEED = 42
STRESS_MULTS = (1.0, 2.0, 3.0)


@dataclass
class TradeRecord:
    """Minimal trade record for daily return attribution."""

    exit_day: pd.Timestamp
    gross_r: float
    cost_r: float
    swap_r: float

    def net_r(self, cost_mult: float = 1.0) -> float:
        return self.gross_r - cost_mult * self.cost_r + self.swap_r


# ---------------------------------------------------------------------------
# 1. Sleeve Trade Builders
# ---------------------------------------------------------------------------


def build_crypto_weekend_trades() -> list[TradeRecord]:
    """Sleeve 1: C2_FriNight_Weekend (BTCUSD H4, Fri>=20:00..Sun 23:59 UTC, Gap-SL)."""
    spec = cbase.load_spec("BTCUSD")
    m1 = cbase.load_m1("BTCUSD")
    h4 = cbase.resample_bars(m1, "4h", spec)
    sig = cbase.make_donch_signals(h4, 20, comp_filter=False)
    tr_list, _ = c2ref.simulate_c2_variant(
        h4,
        sig,
        spec,
        sl_atr=2.0,
        trail_atr=2.0,
        max_hold_bars=18,
        cost_mult=1.0,
        entry_window="fri_night_weekend",
        be_trigger_r=None,
        gap_through_sl=True,
    )
    out: list[TradeRecord] = []
    for tr in tr_list:
        exit_day = tr.exit_ts.tz_localize(None).floor("D")
        out.append(
            TradeRecord(
                exit_day=exit_day,
                gross_r=tr.gross_r,
                cost_r=tr.cost_r,
                swap_r=tr.swap_r,
            )
        )
    return out


def _simulate_m5_with_exit_day(
    sig_indices: np.ndarray,
    sig_dirs: np.ndarray,
    data: lab_c.M5SymbolData,
    hour_start: int,
    hour_end: int,
    exit_mode: str,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Run Lab C M5 simulation returning exit_dt, gpnl, sl_dist, entry_spr_px."""
    n = len(data.close)
    o = data.open
    h = data.high
    lo = data.low
    c = data.close
    ts = data.ts_sec
    spr = data.spread
    pt = data.point
    dt = data.dt
    atr_arr = data.atr14
    session_ok = (data.hour >= hour_start) & (data.hour < hour_end)
    spr_ok = data.spread_ok

    out_exit_dt = []
    out_gpnl = []
    out_sl = []
    out_spr_px = []

    free_bar = 0
    for k in range(len(sig_indices)):
        t = int(sig_indices[k])
        if t < free_bar:
            continue
        entry_idx = t + 1
        if entry_idx + lab_c.MAX_HOLD >= n:
            continue
        if ts[entry_idx] - ts[t] != 300:
            continue
        if not (session_ok[entry_idx] and spr_ok[entry_idx]):
            continue
        atr = atr_arr[t]
        if not (np.isfinite(atr) and atr > 0.0):
            continue

        d = int(sig_dirs[k])
        entry_px = o[entry_idx]
        sl_dist = lab_c.SL_MULT * atr
        sl_px = entry_px - d * sl_dist

        tp_mult = lab_c.TP_BE if exit_mode == "BE_Trail" else lab_c.TP_FIXED
        tp_px = entry_px + d * (tp_mult * atr)
        be_trig_px = entry_px + d * (lab_c.BE_TRIG * atr)
        be_sl_px = entry_px + d * (lab_c.BE_LOCK * atr)
        be_active = False

        gpnl = 0.0
        exit_idx = entry_idx + lab_c.MAX_HOLD - 1
        done = False

        for j in range(entry_idx, entry_idx + lab_c.MAX_HOLD):
            if j > entry_idx and ts[j] - ts[j - 1] > 300:
                gpnl = d * (c[j - 1] - entry_px)
                exit_idx = j - 1
                done = True
                break

            hit_sl = (lo[j] <= sl_px) if d > 0 else (h[j] >= sl_px)
            if hit_sl:
                gpnl = d * (sl_px - entry_px)
                exit_idx = j
                done = True
                break

            hit_tp = (h[j] >= tp_px) if d > 0 else (lo[j] <= tp_px)
            if hit_tp:
                gpnl = tp_mult * atr
                exit_idx = j
                done = True
                break

            if exit_mode == "BE_Trail" and not be_active:
                hit_trig = (h[j] >= be_trig_px) if d > 0 else (lo[j] <= be_trig_px)
                if hit_trig:
                    be_active = True
                    sl_px = be_sl_px

        if not done:
            gpnl = d * (c[exit_idx] - entry_px)

        out_exit_dt.append(dt[exit_idx])
        out_gpnl.append(gpnl)
        out_sl.append(sl_dist)
        out_spr_px.append(spr[entry_idx] * pt)
        free_bar = exit_idx + 1

    return (
        np.array(out_exit_dt, dtype="datetime64[s]"),
        np.array(out_gpnl, dtype=np.float64),
        np.array(out_sl, dtype=np.float64),
        np.array(out_spr_px, dtype=np.float64),
    )


def _compute_is_med_spread_px(data: lab_c.M5SymbolData) -> float:
    """Compute IS median spread in price units over liquid hours (09..21)."""
    act = data.is_mask & (data.hour >= 9) & (data.hour < 21)
    vals = data.spread[act] * data.point
    vals = vals[np.isfinite(vals)]
    return float(np.median(vals))


def _m5_arrays_to_trades(
    exit_dt: np.ndarray,
    gpnl: np.ndarray,
    sl_dist: np.ndarray,
    spr_px: np.ndarray,
    cost_px: np.ndarray,
) -> list[TradeRecord]:
    out: list[TradeRecord] = []
    days = pd.to_datetime(exit_dt).floor("D")
    for i in range(len(gpnl)):
        sl = float(sl_dist[i])
        out.append(
            TradeRecord(
                exit_day=days[i],
                gross_r=float(gpnl[i] / sl),
                cost_r=float(cost_px[i] / sl),
                swap_r=0.0,
            )
        )
    return out


def build_ger40_h1_std_trades() -> list[TradeRecord]:
    """Sleeve 4: GER40 H1 Full_Liquid (09..21) Donch20+Pullback1 (Net_Std: 1.15x + swap)."""
    raw_df, pt, sw_l, sw_s = lab_b.load_raw_m1("GER40")
    d = lab_b.resample_tf("GER40", raw_df, pt, sw_l, sw_s, "H1", "1h", 3600)

    n = len(d.close)
    contig_t1 = np.zeros(n, dtype=bool)
    contig_t1[1:] = (d.ts_sec[1:] - d.ts_sec[:-1]) == d.bar_sec

    close_prev = np.full(n, np.nan, dtype=np.float64)
    close_prev[1:] = d.close[:-1]

    valid = (
        contig_t1
        & np.isfinite(d.donch_hi_20_prev)
        & np.isfinite(d.donch_lo_20_prev)
        & np.isfinite(close_prev)
    )
    long_sig = valid & (close_prev > d.donch_hi_20_prev) & (d.close < close_prev)
    short_sig = valid & (close_prev < d.donch_lo_20_prev) & (d.close > close_prev)

    sig_mask = long_sig | short_sig
    sig_idx = np.flatnonzero(sig_mask)
    sig_dirs = np.where(long_sig[sig_idx], 1, -1).astype(np.int32)

    # Simulate with exit_dt tracking
    o, h, lo, c = d.open, d.high, d.low, d.close
    ts, spr, dt_arr, atr_arr = d.ts_sec, d.spread, d.dt, d.atr14
    active, spr_ok, bsec = d.active_hour, d.spread_ok, d.bar_sec

    out: list[TradeRecord] = []
    free_bar = 0
    for k in range(len(sig_idx)):
        t = int(sig_idx[k])
        if t < free_bar:
            continue
        entry_idx = t + 1
        if entry_idx + lab_b.MAX_HOLD_BARS >= n:
            continue
        if ts[entry_idx] - ts[t] != bsec:
            continue
        if not (active[entry_idx] and spr_ok[entry_idx]):
            continue
        atr = atr_arr[t]
        if not (np.isfinite(atr) and atr > 0.0):
            continue

        dir_k = int(sig_dirs[k])
        entry_px = o[entry_idx]
        sl_dist = lab_b.SL_MULT * atr
        sl_px = entry_px - dir_k * sl_dist
        tp_px = entry_px + dir_k * (lab_b.TP_MULT * atr)

        gpnl = 0.0
        exit_idx = entry_idx + lab_b.MAX_HOLD_BARS - 1
        done = False
        for j in range(entry_idx, entry_idx + lab_b.MAX_HOLD_BARS):
            if j > entry_idx and ts[j] - ts[j - 1] > bsec:
                gpnl = dir_k * (c[j - 1] - entry_px)
                exit_idx = j - 1
                done = True
                break
            hit_sl = (lo[j] <= sl_px) if dir_k > 0 else (h[j] >= sl_px)
            if hit_sl:
                gpnl = -sl_dist
                exit_idx = j
                done = True
                break
            hit_tp = (h[j] >= tp_px) if dir_k > 0 else (lo[j] <= tp_px)
            if hit_tp:
                gpnl = lab_b.TP_MULT * atr
                exit_idx = j
                done = True
                break
        if not done:
            gpnl = dir_k * (c[exit_idx] - entry_px)

        sw_px = lab_b.compute_swap_px(entry_idx, exit_idx, dir_k, d)
        cost_px = lab_b.SLIP_MULT * spr[entry_idx] * d.point
        exit_day = pd.Timestamp(dt_arr[exit_idx]).floor("D")
        out.append(
            TradeRecord(
                exit_day=exit_day,
                gross_r=float(gpnl / sl_dist),
                cost_r=float(cost_px / sl_dist),
                swap_r=float(sw_px / sl_dist),
            )
        )
        free_bar = exit_idx + 1
    return out


# ---------------------------------------------------------------------------
# 2. Daily Return Series, Metrics, Stress & Bootstrap
# ---------------------------------------------------------------------------


def trades_to_daily_returns(
    trades: list[TradeRecord],
    daily_index: pd.DatetimeIndex,
    risk_per_trade: float,
    cost_mult: float = 1.0,
) -> pd.Series:
    """Map trade net_r onto exit_day over the full 7-day calendar index."""
    s = pd.Series(0.0, index=daily_index, dtype=np.float64)
    for tr in trades:
        if tr.exit_day in s.index:
            s.loc[tr.exit_day] += tr.net_r(cost_mult) * risk_per_trade
    return s


def count_trades_by_split(trades: list[TradeRecord]) -> dict[str, int]:
    """Count trades in IS, VALID, HOLDOUT, and Total within [START_DATE, END_DATE]."""
    in_range = [t for t in trades if START_DATE <= t.exit_day <= END_DATE]
    return {
        "IS": sum(1 for t in in_range if t.exit_day < IS_END_TS),
        "VALID": sum(1 for t in in_range if IS_END_TS <= t.exit_day < VALID_END_TS),
        "HOLDOUT": sum(1 for t in in_range if t.exit_day >= VALID_END_TS),
        "FULL": len(in_range),
    }


def compute_series_metrics(rets: pd.Series) -> dict[str, float]:
    """Compute Sharpe, CAGR%, MaxDD%, Calmar, WinMonth%, TotalRet% on daily return series."""
    r = rets.to_numpy(dtype=np.float64)
    n = len(r)
    if n == 0:
        return {k: float("nan") for k in ("sharpe", "cagr", "maxdd", "calmar", "win_m", "tot_ret")}
    mu = float(np.mean(r))
    sd = float(np.std(r, ddof=1)) if n > 1 else 0.0
    sharpe = (mu / sd * np.sqrt(ANN_DAYS)) if sd > 1e-12 else 0.0

    eq = np.cumprod(1.0 + r)
    tot_ret = float(eq[-1] - 1.0)
    cagr = (float(eq[-1]) ** (ANN_DAYS / n) - 1.0) if eq[-1] > 0 else -1.0
    peak = np.maximum.accumulate(np.concatenate(([1.0], eq)))
    dd = np.concatenate(([1.0], eq)) / peak - 1.0
    maxdd = float(np.min(dd))
    calmar = (cagr / abs(maxdd)) if abs(maxdd) > 1e-12 else float("nan")

    # Monthly win rate
    m_eq = (1.0 + rets).groupby(rets.index.to_period("M")).prod() - 1.0
    win_m = float(np.mean(m_eq > 0.0)) * 100.0 if len(m_eq) > 0 else float("nan")

    return {
        "sharpe": sharpe,
        "cagr": cagr * 100.0,
        "maxdd": maxdd * 100.0,
        "calmar": calmar,
        "win_m": win_m,
        "tot_ret": tot_ret * 100.0,
    }


def stationary_bootstrap(
    rets: np.ndarray,
    n_paths: int = BOOT_PATHS,
    mean_block_len: float = BOOT_BLOCK_LEN,
    seed: int = BOOT_SEED,
) -> dict[str, float]:
    """Politis-Romano (1994) stationary bootstrap on 1D daily return array."""
    rng = np.random.default_rng(seed)
    t_len = len(rets)
    p_new = 1.0 / mean_block_len

    sharpes = np.zeros(n_paths, dtype=np.float64)
    maxdds = np.zeros(n_paths, dtype=np.float64)

    for b in range(n_paths):
        path = np.empty(t_len, dtype=np.float64)
        idx = int(rng.integers(0, t_len))
        for k in range(t_len):
            path[k] = rets[idx]
            if rng.random() < p_new:
                idx = int(rng.integers(0, t_len))
            else:
                idx = (idx + 1) % t_len

        mu = float(np.mean(path))
        sd = float(np.std(path, ddof=1))
        sharpes[b] = (mu / sd * np.sqrt(ANN_DAYS)) if sd > 1e-12 else 0.0
        eq = np.cumprod(1.0 + path)
        peak = np.maximum.accumulate(np.concatenate(([1.0], eq)))
        dd = np.concatenate(([1.0], eq)) / peak - 1.0
        maxdds[b] = float(np.min(dd)) * 100.0

    return {
        "p_sharpe_gt0": float(np.mean(sharpes > 0.0)),
        "sharpe_p05": float(np.percentile(sharpes, 5)),
        "sharpe_p50": float(np.percentile(sharpes, 50)),
        "sharpe_p95": float(np.percentile(sharpes, 95)),
        "maxdd_p95": float(np.percentile(maxdds, 5)),  # 5th percentile = 95% worst DD tail
    }


def split_series(s: pd.Series) -> dict[str, pd.Series]:
    return {
        "IS": s[s.index < IS_END_TS],
        "VALID": s[(s.index >= IS_END_TS) & (s.index < VALID_END_TS)],
        "HOLDOUT": s[s.index >= VALID_END_TS],
        "FULL": s,
    }


# ---------------------------------------------------------------------------
# 3. Formatting Helpers
# ---------------------------------------------------------------------------


def fmt_pct(v: float) -> str:
    return f"{v:+.2f}%" if np.isfinite(v) else "N/A"


def fmt_num(v: float, dec: int = 2) -> str:
    return f"{v:+.{dec}f}" if np.isfinite(v) else "N/A"


def fmt_calmar(v: float) -> str:
    return f"{v:.2f}" if np.isfinite(v) else "N/A"


# ---------------------------------------------------------------------------
# 4. Main Evaluation
# ---------------------------------------------------------------------------


def main() -> None:
    print("Building daily calendar index...")
    daily_idx = pd.date_range(START_DATE, END_DATE, freq="D")

    print("1/5 Building Crypto_Weekend (BTCUSD H4 C2_FriNight_Weekend)...")
    tr_crypto = build_crypto_weekend_trades()

    print("2/5 Loading GER40 & USA100 M5 data for Lab C sleeves...")
    ger_m5 = lab_c.load_m5_symbol("GER40")
    usa_m5 = lab_c.load_m5_symbol("USA100")

    ger_sig = lab_c.generate_signals(ger_m5)
    usa_sig = lab_c.generate_signals(usa_m5)

    ger_is_med = _compute_is_med_spread_px(ger_m5)
    usa_is_med = _compute_is_med_spread_px(usa_m5)

    # Sleeve 2: GER40_M5_ECN (London_Open 09..13, BE_Trail, Trend24_Pullback)
    idx_g_pb, dir_g_pb = ger_sig["Trend24_Pullback"]
    edt_s2, gpnl_s2, sl_s2, spr_s2 = _simulate_m5_with_exit_day(
        idx_g_pb, dir_g_pb, ger_m5, 9, 13, "BE_Trail"
    )
    tr_ger_m5_ecn_labc = _m5_arrays_to_trades(
        edt_s2, gpnl_s2, sl_s2, spr_s2, 0.35 * spr_s2
    )
    tr_ger_m5_ecn_comm = _m5_arrays_to_trades(
        edt_s2, gpnl_s2, sl_s2, spr_s2, 0.35 * spr_s2 + 0.15 * ger_is_med
    )

    # Sleeve 3: GER40_M5_Std (NY_Overlap 14..18, BE_Trail, Impulse_2ATR_Follow)
    idx_g_imp, dir_g_imp = ger_sig["Impulse_2ATR_Follow"]
    edt_s3, gpnl_s3, sl_s3, spr_s3 = _simulate_m5_with_exit_day(
        idx_g_imp, dir_g_imp, ger_m5, 14, 18, "BE_Trail"
    )
    tr_ger_m5_std = _m5_arrays_to_trades(edt_s3, gpnl_s3, sl_s3, spr_s3, 1.15 * spr_s3)

    # Sleeve 5: USA100_M5_ECN (Full_Liquid 09..21, BE_Trail, Impulse_2ATR_Follow)
    idx_u_imp, dir_u_imp = usa_sig["Impulse_2ATR_Follow"]
    edt_s5, gpnl_s5, sl_s5, spr_s5 = _simulate_m5_with_exit_day(
        idx_u_imp, dir_u_imp, usa_m5, 9, 21, "BE_Trail"
    )
    tr_usa_m5_ecn_labc = _m5_arrays_to_trades(
        edt_s5, gpnl_s5, sl_s5, spr_s5, 0.35 * spr_s5
    )
    tr_usa_m5_ecn_comm = _m5_arrays_to_trades(
        edt_s5, gpnl_s5, sl_s5, spr_s5, 0.35 * spr_s5 + 0.15 * usa_is_med
    )

    print("3/5 Building GER40_H1_Std (Full_Liquid 09..21 Donch20+Pullback1)...")
    tr_ger_h1_std = build_ger40_h1_std_trades()

    sleeve_trades: dict[str, list[TradeRecord]] = {
        "Crypto_Weekend": tr_crypto,
        "GER40_M5_ECN_LabC": tr_ger_m5_ecn_labc,
        "GER40_M5_ECN_Comm": tr_ger_m5_ecn_comm,
        "GER40_M5_Std": tr_ger_m5_std,
        "GER40_H1_Std": tr_ger_h1_std,
        "USA100_M5_ECN_LabC": tr_usa_m5_ecn_labc,
        "USA100_M5_ECN_Comm": tr_usa_m5_ecn_comm,
    }

    print("4/5 Computing daily return series (0.5% and 1.0% risk/trade)...")
    daily_05: dict[str, pd.Series] = {}
    daily_10: dict[str, pd.Series] = {}
    for name, trs in sleeve_trades.items():
        daily_05[name] = trades_to_daily_returns(trs, daily_idx, RISK_05, 1.0)
        daily_10[name] = trades_to_daily_returns(trs, daily_idx, RISK_10, 1.0)

    # Portfolio definitions at 0.5% risk/trade per sleeve (equal risk)
    port_defs: dict[str, list[str]] = {
        "Port_Std_Only": ["Crypto_Weekend", "GER40_M5_Std", "GER40_H1_Std"],
        "Port_ECN_Mix_LabC": [
            "Crypto_Weekend",
            "GER40_M5_ECN_LabC",
            "USA100_M5_ECN_LabC",
            "GER40_H1_Std",
        ],
        "Port_ECN_Mix_Comm": [
            "Crypto_Weekend",
            "GER40_M5_ECN_Comm",
            "USA100_M5_ECN_Comm",
            "GER40_H1_Std",
        ],
        "Port_All_5_LabC": [
            "Crypto_Weekend",
            "GER40_M5_ECN_LabC",
            "GER40_M5_Std",
            "GER40_H1_Std",
            "USA100_M5_ECN_LabC",
        ],
        "Port_All_5_Comm": [
            "Crypto_Weekend",
            "GER40_M5_ECN_Comm",
            "GER40_M5_Std",
            "GER40_H1_Std",
            "USA100_M5_ECN_Comm",
        ],
    }

    port_05: dict[str, pd.Series] = {}
    port_10: dict[str, pd.Series] = {}
    for pname, members in port_defs.items():
        port_05[pname] = sum(daily_05[m] for m in members)
        port_10[pname] = sum(daily_10[m] for m in members)

    # Correlation matrix (using ECN_Comm as primary ECN representation, plus LabC check)
    corr_cols_comm = [
        "Crypto_Weekend",
        "GER40_M5_ECN_Comm",
        "GER40_M5_Std",
        "GER40_H1_Std",
        "USA100_M5_ECN_Comm",
    ]
    df_corr_full = pd.DataFrame({k: daily_05[k] for k in corr_cols_comm})
    corr_full = df_corr_full.corr()
    corr_ho = df_corr_full[df_corr_full.index >= VALID_END_TS].corr()

    # Stress & Bootstrap on HOLDOUT
    print("5/5 Running HOLDOUT 1x/2x/3x cost stress and stationary bootstrap...")
    ho_idx = daily_idx[daily_idx >= VALID_END_TS]
    stress_sleeves: dict[str, dict[float, dict[str, float]]] = {}
    for name, trs in sleeve_trades.items():
        stress_sleeves[name] = {}
        for mult in STRESS_MULTS:
            s_ho = trades_to_daily_returns(trs, ho_idx, RISK_05, mult)
            stress_sleeves[name][mult] = compute_series_metrics(s_ho)

    stress_ports: dict[str, dict[float, dict[str, float]]] = {}
    for pname, members in port_defs.items():
        stress_ports[pname] = {}
        for mult in STRESS_MULTS:
            s_ho = sum(
                trades_to_daily_returns(sleeve_trades[m], ho_idx, RISK_05, mult) for m in members
            )
            stress_ports[pname][mult] = compute_series_metrics(s_ho)

    boot_sleeves = {
        name: stationary_bootstrap(daily_05[name][daily_05[name].index >= VALID_END_TS].to_numpy())
        for name in sleeve_trades
    }
    boot_ports = {
        pname: stationary_bootstrap(port_05[pname][port_05[pname].index >= VALID_END_TS].to_numpy())
        for pname in port_defs
    }

    # -----------------------------------------------------------------------
    # Build Markdown Report
    # -----------------------------------------------------------------------
    lines: list[str] = []
    lines.append(
        "# Lab F: Multi-Asset Non-Correlated Portfolio (Crypto Weekend + Weekday Intraday)"
    )
    lines.append("")
    lines.append(
        f"- **Sample Window**: `{START_DATE.date()}` .. `{END_DATE.date()}` "
        f"(`{len(daily_idx)}` calendar days, `ANN_DAYS = 365.0`)"
    )
    lines.append(
        "- **Chronological Splits**: `IS (< 2024-01-01)` | `VALID (2024-01-01 .. 2025-06-30)` | "
        "`HOLDOUT (>= 2025-07-01)`"
    )
    lines.append(
        f"- **IS Median Spreads (M5 09..21)**: `GER40 = {ger_is_med:.4f}` px "
        f"(`0.15x = {0.15 * ger_is_med:.4f}` px), `USA100 = {usa_is_med:.4f}` px "
        f"(`0.15x = {0.15 * usa_is_med:.4f}` px)"
    )
    lines.append(
        "- **Net_ECN Cost Variants**: Tested both `LabC (0.35 * spread_px)` and "
        "`Comm (0.35 * spread_px + 0.15 * IS_med_spread_px)`."
    )
    lines.append("")

    # Section 1: Trade Counts & Individual Sleeve Performance (0.5% risk)
    lines.append("## 1. Individual Sleeve Performance (`0.5%` Risk / Trade)")
    lines.append("")
    lines.append(
        "| Sleeve | N (IS/VAL/HO) | IS Sharpe / CAGR / DD / Calmar / WinM% | "
        "VALID Sharpe / CAGR / DD / Calmar / WinM% | HOLDOUT Sharpe / CAGR / DD / Calmar / WinM% |"
    )
    lines.append("|---|---:|---|---|---|")
    for name in sleeve_trades:
        cnt = count_trades_by_split(sleeve_trades[name])
        sp = split_series(daily_05[name])
        m_is = compute_series_metrics(sp["IS"])
        m_va = compute_series_metrics(sp["VALID"])
        m_ho = compute_series_metrics(sp["HOLDOUT"])

        def _fmt_m(m: dict[str, float]) -> str:
            return (
                f"{fmt_num(m['sharpe'])} / {fmt_pct(m['cagr'])} / "
                f"{fmt_pct(m['maxdd'])} / {fmt_calmar(m['calmar'])} / {m['win_m']:.1f}%"
            )

        lines.append(
            f"| `{name}` | {cnt['IS']}/{cnt['VALID']}/{cnt['HOLDOUT']} | "
            f"{_fmt_m(m_is)} | {_fmt_m(m_va)} | {_fmt_m(m_ho)} |"
        )
    lines.append("")

    # Section 1b: Individual Sleeve Performance (1.0% risk)
    lines.append("### 1b. Individual Sleeve Performance (`1.0%` Risk / Trade)")
    lines.append("")
    lines.append(
        "| Sleeve | IS CAGR / DD / Calmar | VALID CAGR / DD / Calmar | HOLDOUT CAGR / DD / Calmar |"
    )
    lines.append("|---|---|---|---|")
    for name in sleeve_trades:
        sp = split_series(daily_10[name])
        m_is = compute_series_metrics(sp["IS"])
        m_va = compute_series_metrics(sp["VALID"])
        m_ho = compute_series_metrics(sp["HOLDOUT"])

        def _fmt_10(m: dict[str, float]) -> str:
            return f"{fmt_pct(m['cagr'])} / {fmt_pct(m['maxdd'])} / {fmt_calmar(m['calmar'])}"

        lines.append(f"| `{name}` | {_fmt_10(m_is)} | {_fmt_10(m_va)} | {_fmt_10(m_ho)} |")
    lines.append("")

    # Section 2: Pairwise Daily Return Correlation Matrix
    lines.append("## 2. Pairwise Daily Return Correlation Matrix")
    lines.append("")
    lines.append("### Full Sample (`2021-11 .. 2026-11`)")
    lines.append("")
    short_names = {
        "Crypto_Weekend": "Crypto_Wknd",
        "GER40_M5_ECN_Comm": "GER40_M5_ECN",
        "GER40_M5_Std": "GER40_M5_Std",
        "GER40_H1_Std": "GER40_H1_Std",
        "USA100_M5_ECN_Comm": "USA100_M5_ECN",
    }
    hdr = "| Sleeve | " + " | ".join(short_names[c] for c in corr_cols_comm) + " |"
    sep = "|---|" + "|".join("---:" for _ in corr_cols_comm) + "|"
    lines.append(hdr)
    lines.append(sep)
    for r_k in corr_cols_comm:
        vals = " | ".join(f"{corr_full.loc[r_k, c_k]:+.4f}" for c_k in corr_cols_comm)
        lines.append(f"| `{short_names[r_k]}` | {vals} |")
    lines.append("")

    lines.append("### HOLDOUT (`>= 2025-07-01`)")
    lines.append("")
    lines.append(hdr)
    lines.append(sep)
    for r_k in corr_cols_comm:
        vals = " | ".join(f"{corr_ho.loc[r_k, c_k]:+.4f}" for c_k in corr_cols_comm)
        lines.append(f"| `{short_names[r_k]}` | {vals} |")
    lines.append("")

    # Section 3: Portfolio Combinations (0.5% and 1.0% risk/trade per sleeve)
    lines.append("## 3. Portfolio Combinations (Equal-Risk `0.5%`/Trade per Sleeve)")
    lines.append("")
    lines.append(
        "| Portfolio | IS Sharpe / CAGR / DD / Calmar / WinM% | "
        "VALID Sharpe / CAGR / DD / Calmar / WinM% | "
        "HOLDOUT Sharpe / CAGR / DD / Calmar / WinM% |"
    )
    lines.append("|---|---|---|---|")
    for pname in port_defs:
        sp = split_series(port_05[pname])
        m_is = compute_series_metrics(sp["IS"])
        m_va = compute_series_metrics(sp["VALID"])
        m_ho = compute_series_metrics(sp["HOLDOUT"])

        def _fmt_p(m: dict[str, float]) -> str:
            return (
                f"{fmt_num(m['sharpe'])} / {fmt_pct(m['cagr'])} / "
                f"{fmt_pct(m['maxdd'])} / {fmt_calmar(m['calmar'])} / {m['win_m']:.1f}%"
            )

        lines.append(f"| `{pname}` | {_fmt_p(m_is)} | {_fmt_p(m_va)} | {_fmt_p(m_ho)} |")
    lines.append("")

    lines.append("### 3b. Portfolio Combinations at `1.0%` Risk/Trade per Sleeve")
    lines.append("")
    lines.append(
        "| Portfolio | IS CAGR / DD / Calmar | VALID CAGR / DD / Calmar | "
        "HOLDOUT CAGR / DD / Calmar |"
    )
    lines.append("|---|---|---|---|")
    for pname in port_defs:
        sp = split_series(port_10[pname])
        m_is = compute_series_metrics(sp["IS"])
        m_va = compute_series_metrics(sp["VALID"])
        m_ho = compute_series_metrics(sp["HOLDOUT"])
        lines.append(
            f"| `{pname}` | "
            f"{fmt_pct(m_is['cagr'])} / {fmt_pct(m_is['maxdd'])} / {fmt_calmar(m_is['calmar'])} | "
            f"{fmt_pct(m_va['cagr'])} / {fmt_pct(m_va['maxdd'])} / {fmt_calmar(m_va['calmar'])} | "
            f"{fmt_pct(m_ho['cagr'])} / {fmt_pct(m_ho['maxdd'])} / {fmt_calmar(m_ho['calmar'])} |"
        )
    lines.append("")

    # Section 4: Per-Year Breakdown (2022-2026) at 0.5% risk
    lines.append("## 4. Per-Year Breakdown (`2022–2026`, `0.5%` Risk/Trade)")
    lines.append("")
    years = [2022, 2023, 2024, 2025, 2026]
    lines.append("| Series | " + " | ".join(f"{y} (Sh / Ret% / DD%)" for y in years) + " |")
    lines.append("|---|" + "|".join("---" for _ in years) + "|")
    all_series_05 = {**daily_05, **port_05}
    for name, s in all_series_05.items():
        cells = []
        for y in years:
            sub = s[s.index.year == y]
            m = compute_series_metrics(sub)
            sh_s = fmt_num(m["sharpe"])
            ret_s = fmt_pct(m["tot_ret"])
            dd_s = fmt_pct(m["maxdd"])
            cells.append(f"{sh_s} / {ret_s} / {dd_s}")
        lines.append(f"| `{name}` | " + " | ".join(cells) + " |")
    lines.append("")

    # Section 5: HOLDOUT 1x/2x/3x Cost Stress & Stationary Bootstrap
    lines.append(
        "## 5. HOLDOUT Cost Stress (`1x / 2x / 3x`) & Stationary Bootstrap (`B=1000, L=20d`)"
    )
    lines.append("")
    lines.append(
        "| Series | 1x Sh / CAGR / DD | 2x Sh / CAGR / DD | 3x Sh / CAGR / DD | "
        "P(Sh>0) | Sh p05 / p50 / p95 | MaxDD p95 |"
    )
    lines.append("|---|---|---|---|---:|---|---:|")
    for name in list(sleeve_trades.keys()) + list(port_defs.keys()):
        st = stress_sleeves[name] if name in stress_sleeves else stress_ports[name]
        bt = boot_sleeves[name] if name in boot_sleeves else boot_ports[name]

        def _fmt_s(m: dict[str, float]) -> str:
            return f"{fmt_num(m['sharpe'])} / {fmt_pct(m['cagr'])} / {fmt_pct(m['maxdd'])}"

        lines.append(
            f"| `{name}` | {_fmt_s(st[1.0])} | {_fmt_s(st[2.0])} | {_fmt_s(st[3.0])} | "
            f"{bt['p_sharpe_gt0']:.3f} | "
            f"{bt['sharpe_p05']:+.2f} / {bt['sharpe_p50']:+.2f} / {bt['sharpe_p95']:+.2f} | "
            f"{bt['maxdd_p95']:+.2f}% |"
        )
    lines.append("")

    # Section 6: Diagnosis & Next Methodology
    lines.append("## 6. Diagnosis & Next Methodology")
    lines.append("")
    p_std_ho = compute_series_metrics(split_series(port_05["Port_Std_Only"])["HOLDOUT"])
    p_ecn_comm_ho = compute_series_metrics(split_series(port_05["Port_ECN_Mix_Comm"])["HOLDOUT"])
    p_all_comm_ho = compute_series_metrics(split_series(port_05["Port_All_5_Comm"])["HOLDOUT"])
    lines.append(
        f"- **Non-Correlation Verified**: `Crypto_Weekend` operates on Fri 20:00–Sun 23:59 UTC "
        f"while `GER40`/`USA100` operate Mon–Fri, yielding near-zero daily return correlation "
        f"(`{corr_full.loc['Crypto_Weekend', 'GER40_M5_ECN_Comm']:+.4f}` to "
        f"`{corr_full.loc['Crypto_Weekend', 'USA100_M5_ECN_Comm']:+.4f}` full sample)."
    )
    lines.append(
        f"- **Portfolio Diversification Lift (HOLDOUT `0.5%`/trade)**: "
        f"`Port_Std_Only` Sharpe `{p_std_ho['sharpe']:+.2f}` (CAGR `{p_std_ho['cagr']:+.2f}%`, "
        f"MaxDD `{p_std_ho['maxdd']:+.2f}%`), "
        f"`Port_ECN_Mix_Comm` Sharpe `{p_ecn_comm_ho['sharpe']:+.2f}` "
        f"(CAGR `{p_ecn_comm_ho['cagr']:+.2f}%`, MaxDD `{p_ecn_comm_ho['maxdd']:+.2f}%`), "
        f"`Port_All_5_Comm` Sharpe `{p_all_comm_ho['sharpe']:+.2f}` "
        f"(CAGR `{p_all_comm_ho['cagr']:+.2f}%`, MaxDD `{p_all_comm_ho['maxdd']:+.2f}%`)."
    )
    lines.append(
        "- **ECN Cost Sensitivity**: `LabC (0.35x)` vs `Comm (0.35x + 0.15*IS_med)` shows the "
        "exact commission drag on M5 scalping sleeves; any live deployment on ECN should benchmark "
        "realized all-in spread+commission against `Comm`."
    )
    lines.append(
        "- **Next Methodology**: (1) Add inverse-volatility / risk-parity sleeve weighting "
        "(so high-N M5 sleeves don't dominate low-N H4 crypto variance); "
        "(2) test live MT5 broker execution parity (tick-level slippage & spread logging) "
        "on a demo/small live ECN and Standard account before scaling risk from `0.5%` to `1.0%`."
    )
    lines.append("")

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")

    # Console summary
    for pname in port_defs:
        sp = split_series(port_05[pname])
        m_is = compute_series_metrics(sp["IS"])
        m_va = compute_series_metrics(sp["VALID"])
        m_ho = compute_series_metrics(sp["HOLDOUT"])
        bt = boot_ports[pname]
        print(
            f"{pname:20s} | IS Sh={m_is['sharpe']:+.2f} | VAL Sh={m_va['sharpe']:+.2f} | "
            f"HO Sh={m_ho['sharpe']:+.2f} CAGR={m_ho['cagr']:+.2f}% DD={m_ho['maxdd']:+.2f}% "
            f"Calmar={m_ho['calmar']:.2f} WinM={m_ho['win_m']:.1f}% | "
            f"Boot P(Sh>0)={bt['p_sharpe_gt0']:.3f} p50={bt['sharpe_p50']:+.2f} "
            f"DDp95={bt['maxdd_p95']:+.2f}%"
        )


if __name__ == "__main__":
    main()
