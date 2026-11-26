"""Adversarial-cleared Remediated Adaptive Hybrid Paper Signal Engine (Track 2).

Implements `AdaptiveHybridSignalEngine`:
- Core D1 sleeve: `FXCapped_LO_Top2` (11-asset universe, 20d vol-normalized momentum,
  max 1 FX pair in Top-2, inverse-vol sizing, 10% vol target).
- Optional H1 sleeve: `S3_Donch48_USA100_H1` (ATR14/ATR96 < 0.85 + 48h Donchian breakout).
- Explicitly excludes `S1_Cont_BTCUSD_H1` per Track 4 Adversarial Review.
- Causal 60-day inverse-volatility sleeve allocation with strict 1.0x gross leverage cap
  and cross-sleeve single-symbol cap (max 0.60 on USA100 / any single symbol).
- Integrated SpreadGate (shift(1)), NewsBlackoutGate (Europe/Athens -> UTC), and
  stale-data / missing-data rejection.
- Never submits live orders (`execution_mode="paper_only"`, `live_order_submitted=False`).
"""

from __future__ import annotations

import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from market_behavior_lab.portfolio import NewsBlackoutGate
from market_behavior_lab.signals import (
    UNIVERSE_11,
    SpreadGate,
    _load_spec_point,
    _series_to_clean_dict,
    athens_to_utc,
    collect_provenance,
    load_d1_universe_from_m1,
    write_paper_ledger,
)

FX_SYMBOLS: frozenset[str] = frozenset({"EURUSD", "USDJPY", "GBPJPY"})
SLEEVE_D1: str = "D1_FXCapped_LO_Top2"
SLEEVE_H1_S3: str = "S3_Donch48_USA100_H1"
EXCLUDED_SLEEVES: tuple[str, ...] = ("S1_Cont_BTCUSD_H1",)


@dataclass(frozen=True)
class AdaptiveHybridConfig:
    """Configuration for the remediated Adaptive Hybrid paper signal engine."""

    top_k: int = 2
    max_fx_count: int = 1
    mom_lookback: int = 20
    vol_lookback: int = 20
    vol_target: float = 0.10
    max_leverage: float = 1.0
    max_symbol_weight: float = 0.60
    sleeve_vol_lookback: int = 60
    enable_h1_s3: bool = True
    h1_donch_lookback: int = 48
    h1_atr_fast: int = 14
    h1_atr_slow: int = 96
    h1_comp_ratio: float = 0.85
    periods_per_year: int = 252
    news_window_minutes: int = 15
    max_spread_mult: float = 1.2
    spread_lookback: int = 20
    max_bar_age_hours: float = 72.0
    strategy_name: str = "adaptive_hybrid_v2"
    strategy_display: str = "Adaptive_Hybrid_V2_D1_H1"


def get_git_sha(repo_root: Path | None = None) -> str:
    """Return short git SHA for provenance logging, or 'unknown' if unavailable."""
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(repo_root) if repo_root is not None else None,
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
        sha = res.stdout.strip()
        return sha if sha else "unknown"
    except Exception:
        return "unknown"


def compute_d1_fx_capped_weights(
    prices: pd.DataFrame,
    config: AdaptiveHybridConfig,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Compute causal `FXCapped_LO_Top2` weights, scores, 20d momentum, and annualized vol."""
    rets = prices.pct_change().fillna(0.0)
    ann_factor = np.sqrt(float(config.periods_per_year))
    vol_ann = rets.rolling(config.vol_lookback, min_periods=config.vol_lookback).std() * ann_factor
    mom_20d = prices.pct_change(config.mom_lookback)
    scores = mom_20d / vol_ann.replace(0.0, np.nan)

    s_arr = scores.to_numpy(dtype=float)
    v_arr = vol_ann.to_numpy(dtype=float)
    r_arr = rets.to_numpy(dtype=float)
    w_arr = np.zeros_like(s_arr)
    is_fx = np.array([str(sym) in FX_SYMBOLS for sym in prices.columns], dtype=bool)

    for t in range(config.vol_lookback, len(prices)):
        row_s = s_arr[t]
        row_v = v_arr[t]
        valid = np.isfinite(row_s) & np.isfinite(row_v) & (row_v > 1e-8)
        if int(np.sum(valid)) < config.top_k:
            continue

        idx_valid = np.where(valid)[0]
        order_desc = idx_valid[np.argsort(row_s[idx_valid])[::-1]]

        chosen: list[int] = []
        fx_count = 0
        for idx in order_desc:
            if is_fx[idx]:
                if fx_count >= config.max_fx_count:
                    continue
                fx_count += 1
            chosen.append(int(idx))
            if len(chosen) == config.top_k:
                break

        if not chosen:
            continue

        top_idx = np.array(chosen, dtype=int)
        slot_frac = len(top_idx) / float(config.top_k)
        inv_v = 1.0 / row_v[top_idx]
        w_base = np.zeros(len(prices.columns), dtype=float)
        w_base[top_idx] = slot_frac * inv_v / np.sum(inv_v)

        port_hist = r_arr[t - config.vol_lookback + 1 : t + 1] @ w_base
        port_vol = float(np.std(port_hist, ddof=1) * ann_factor) if len(port_hist) > 1 else 0.0
        scale = min(config.max_leverage, config.vol_target / port_vol) if port_vol > 1e-8 else 1.0
        w_arr[t] = w_base * scale

    weights_df = pd.DataFrame(w_arr, index=prices.index, columns=prices.columns)
    return weights_df, scores, mom_20d, vol_ann


def load_h1_bars_from_m1(
    data_dir: Path = Path("data"),
    symbol: str = "USA100",
) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Load `{symbol}_M1.csv` and `{symbol}_spec.csv` and resample causally to H1 OHLC+spread."""
    m1_path = data_dir / f"{symbol}_M1.csv"
    spec_path = data_dir / f"{symbol}_spec.csv"
    if not m1_path.exists():
        raise FileNotFoundError(f"Missing M1 data file: {m1_path}")
    if not spec_path.exists():
        raise FileNotFoundError(f"Missing spec file: {spec_path}")

    point = _load_spec_point(spec_path)
    df = pd.read_csv(m1_path, usecols=["time", "open", "high", "low", "close", "spread"])
    df["time"] = pd.to_datetime(df["time"], unit="s")
    df = df.drop_duplicates("time").set_index("time").sort_index()
    latest_m1_ts = pd.Timestamp(df.index[-1])

    bars = (
        df.resample("1h")
        .agg(
            {
                "open": "first",
                "high": "max",
                "low": "min",
                "close": "last",
                "spread": "median",
            }
        )
        .dropna(subset=["open", "close"])
    )
    pos_spr = bars["spread"].where(bars["spread"] > 0.0)
    causal_med = pos_spr.expanding(min_periods=1).median().fillna(0.0)
    spr_pts = bars["spread"].where(bars["spread"] > 0.0, causal_med)
    bars["spread_px"] = spr_pts * point
    return bars, latest_m1_ts


def compute_h1_s3_signals(bars: pd.DataFrame, config: AdaptiveHybridConfig) -> pd.DataFrame:
    """Compute causal `S3_Donch48_USA100_H1` signals (ATR14/ATR96 < 0.85 + 48h Donchian)."""
    out = bars.copy()
    pc = out["close"].shift(1)
    tr = pd.concat(
        [
            out["high"] - out["low"],
            (out["high"] - pc).abs(),
            (out["low"] - pc).abs(),
        ],
        axis=1,
    ).max(axis=1)
    out["atr14"] = tr.rolling(config.h1_atr_fast).mean()
    out["atr96"] = tr.rolling(config.h1_atr_slow).mean()
    out["r_1bar"] = out["close"] - pc
    out["donch_hi"] = out["high"].shift(1).rolling(config.h1_donch_lookback).max()
    out["donch_lo"] = out["low"].shift(1).rolling(config.h1_donch_lookback).min()

    atr14 = out["atr14"].to_numpy(dtype=float)
    atr96 = out["atr96"].to_numpy(dtype=float)
    close = out["close"].to_numpy(dtype=float)
    hi = out["donch_hi"].to_numpy(dtype=float)
    lo = out["donch_lo"].to_numpy(dtype=float)
    r1 = out["r_1bar"].to_numpy(dtype=float)

    comp = (
        np.isfinite(atr14)
        & np.isfinite(atr96)
        & (atr96 > 0.0)
        & ((atr14 / atr96) < config.h1_comp_ratio)
    )
    long_sig = comp & np.isfinite(hi) & (close > hi)
    short_sig = comp & np.isfinite(lo) & (close < lo)

    sig = np.zeros(len(out), dtype=np.int8)
    sig[long_sig] = 1
    sig[short_sig] = -1
    out["signal"] = sig
    out["shock_bar"] = (
        np.isfinite(r1) & np.isfinite(atr14) & (atr14 > 0.0) & (np.abs(r1) > 2.5 * atr14)
    )
    return out


def compute_h1_daily_returns(
    h1_with_sig: pd.DataFrame,
    d1_index: pd.DatetimeIndex,
) -> pd.Series:
    """Align causal 1-bar-lagged H1 strategy returns onto `d1_index` for sleeve vol sizing."""
    if h1_with_sig.empty or len(d1_index) == 0:
        return pd.Series(0.0, index=d1_index, dtype=float)

    h1_ret = h1_with_sig["close"].pct_change().fillna(0.0)
    pos_prev = h1_with_sig["signal"].shift(1).fillna(0.0).astype(float)
    strat_h1_ret = (pos_prev * h1_ret).to_numpy(dtype=float)

    d1_ns = d1_index.asi8
    h1_ns = h1_with_sig.index.asi8
    day_pos = np.searchsorted(d1_ns, h1_ns, side="left")

    daily = np.zeros(len(d1_index), dtype=float)
    for k, d_idx in enumerate(day_pos):
        if 0 <= d_idx < len(d1_index):
            daily[d_idx] += strat_h1_ret[k]
    return pd.Series(daily, index=d1_index, dtype=float)


def allocate_invvol_sleeves(
    sleeve_rets: pd.DataFrame,
    vol_lookback: int = 60,
    target_vol: float = 0.10,
    max_leverage: float = 1.0,
    periods_per_year: int = 252,
) -> dict[str, float]:
    """Compute causal inverse-vol sleeve weights with strict `max_leverage` gross cap."""
    cols = [str(c) for c in sleeve_rets.columns]
    n_strat = len(cols)
    if n_strat == 0:
        return {}
    if len(sleeve_rets) < vol_lookback:
        w = min(max_leverage, 1.0) / float(n_strat)
        return {col: w for col in cols}

    win = sleeve_rets.iloc[-vol_lookback:].to_numpy(dtype=float)
    vols = np.std(win, axis=0, ddof=1) * np.sqrt(float(periods_per_year))
    vols = np.clip(vols, 1e-4, None)

    w_raw = (1.0 / vols) / np.sum(1.0 / vols)
    port_vol = float(np.std(win @ w_raw, ddof=1) * np.sqrt(float(periods_per_year)))
    scale = min(max_leverage, target_vol / port_vol) if port_vol > 1e-6 else min(max_leverage, 1.0)
    w_scaled = w_raw * scale

    gross = float(np.sum(np.abs(w_scaled)))
    if gross > max_leverage and gross > 1e-12:
        w_scaled = w_scaled * (max_leverage / gross)

    return {col: float(w_scaled[i]) for i, col in enumerate(cols)}


class AdaptiveHybridSignalEngine:
    """Adversarial-cleared Remediated Adaptive Hybrid Paper Signal Engine."""

    def __init__(self, config: AdaptiveHybridConfig = AdaptiveHybridConfig()) -> None:
        self.config = config

    def generate(
        self,
        prices: pd.DataFrame | None = None,
        spreads: pd.DataFrame | None = None,
        h1_bars: pd.DataFrame | None = None,
        latest_bar_ts_by_symbol: dict[str, pd.Timestamp] | None = None,
        as_of_athens: pd.Timestamp | None = None,
        reference_utc: pd.Timestamp | None = None,
        data_dir: Path = Path("data"),
        calendar_path: Path | None = None,
        ledger_path: Path | None = Path("data/paper_ledger.jsonl"),
        write_ledger: bool = False,
        repo_root: Path | None = None,
    ) -> dict[str, Any]:
        """Generate remediated `adaptive_hybrid` paper signal record and optionally log JSONL."""
        cfg = self.config
        loaded_from_disk = prices is None

        if prices is None:
            prices, loaded_spreads, loaded_ts = load_d1_universe_from_m1(
                data_dir=data_dir, symbols=UNIVERSE_11
            )
            if spreads is None:
                spreads = loaded_spreads
            if as_of_athens is None:
                as_of_athens = loaded_ts
            if latest_bar_ts_by_symbol is None:
                latest_bar_ts_by_symbol = {
                    str(c): pd.Timestamp(prices.index[-1]) for c in prices.columns
                }
        elif as_of_athens is None:
            as_of_athens = pd.Timestamp(prices.index[-1])

        if prices.empty:
            raise ValueError("Cannot generate signals from empty price DataFrame.")

        as_of_utc = athens_to_utc(pd.Timestamp(as_of_athens))
        if reference_utc is not None:
            ref_utc = athens_to_utc(pd.Timestamp(reference_utc))
        elif loaded_from_disk:
            ref_utc = pd.Timestamp.now("UTC")
        else:
            ref_utc = as_of_utc

        rejected_signals: list[dict[str, Any]] = []
        stale_symbols: list[str] = []
        missing_symbols: list[str] = []

        # 1. Missing & stale data checks
        expected_universe = list(dict.fromkeys([*UNIVERSE_11, *[str(c) for c in prices.columns]]))
        for sym in expected_universe:
            if sym not in prices.columns or not np.isfinite(prices[sym].iloc[-1]):
                missing_symbols.append(sym)
                rejected_signals.append(
                    {
                        "symbol": sym,
                        "sleeve": "ALL",
                        "reason": "missing_data",
                        "detail": "missing or NaN latest price",
                    }
                )
                continue
            if latest_bar_ts_by_symbol is not None and sym in latest_bar_ts_by_symbol:
                sym_utc = athens_to_utc(pd.Timestamp(latest_bar_ts_by_symbol[sym]))
                age_hours = (ref_utc - sym_utc).total_seconds() / 3600.0
                if age_hours > cfg.max_bar_age_hours:
                    stale_symbols.append(sym)
                    rejected_signals.append(
                        {
                            "symbol": sym,
                            "sleeve": "ALL",
                            "reason": "stale_data",
                            "detail": (
                                f"bar_age_hours={age_hours:.2f} > max={cfg.max_bar_age_hours:.2f}"
                            ),
                        }
                    )

        # 2. Core D1 sleeve: FXCapped_LO_Top2
        d1_weights_df, scores_df, mom_df, vol_df = compute_d1_fx_capped_weights(prices, cfg)
        w_d1_latest = d1_weights_df.iloc[-1].copy()

        # 3. Optional H1 sleeve: S3_Donch48_USA100_H1 (S1_Cont_BTCUSD_H1 explicitly excluded)
        h1_sig = 0
        h1_shock_bar = False
        h1_available = False
        h1_daily_ret = pd.Series(0.0, index=prices.index, dtype=float)

        if cfg.enable_h1_s3:
            if h1_bars is None and loaded_from_disk:
                try:
                    h1_bars, h1_latest_ts = load_h1_bars_from_m1(data_dir=data_dir, symbol="USA100")
                    h1_age = (ref_utc - athens_to_utc(h1_latest_ts)).total_seconds() / 3600.0
                    if h1_age > cfg.max_bar_age_hours:
                        if "USA100" not in stale_symbols:
                            stale_symbols.append("USA100")
                        rejected_signals.append(
                            {
                                "symbol": "USA100",
                                "sleeve": SLEEVE_H1_S3,
                                "reason": "stale_data",
                                "detail": (
                                    f"h1_age_hours={h1_age:.2f} > max={cfg.max_bar_age_hours:.2f}"
                                ),
                            }
                        )
                        h1_bars = None
                except FileNotFoundError:
                    missing_symbols.append("USA100_H1")
                    rejected_signals.append(
                        {
                            "symbol": "USA100",
                            "sleeve": SLEEVE_H1_S3,
                            "reason": "missing_data",
                            "detail": "USA100_M1.csv missing for H1 sleeve",
                        }
                    )
                    h1_bars = None

            if h1_bars is not None and not h1_bars.empty:
                h1_with_sig = compute_h1_s3_signals(h1_bars, cfg)
                h1_sig = int(h1_with_sig["signal"].iloc[-1])
                h1_shock_bar = bool(h1_with_sig["shock_bar"].iloc[-1])
                h1_daily_ret = compute_h1_daily_returns(h1_with_sig, prices.index)
                h1_available = True

        # 4. Causal 60d inverse-vol sleeve allocation
        d1_daily_ret = (d1_weights_df.shift(1).fillna(0.0) * prices.pct_change().fillna(0.0)).sum(
            axis=1
        )
        if cfg.enable_h1_s3 and h1_available:
            sleeve_rets = pd.DataFrame({SLEEVE_D1: d1_daily_ret, SLEEVE_H1_S3: h1_daily_ret})
            sleeve_weights = allocate_invvol_sleeves(
                sleeve_rets,
                vol_lookback=cfg.sleeve_vol_lookback,
                target_vol=cfg.vol_target,
                max_leverage=cfg.max_leverage,
                periods_per_year=cfg.periods_per_year,
            )
        else:
            sleeve_weights = {SLEEVE_D1: min(cfg.max_leverage, 1.0), SLEEVE_H1_S3: 0.0}

        # 5. Combine sleeve target weights (tracking D1 vs H1 separately for AUD-002 attribution)
        intended_sleeve_weights = {
            k: round(float(v), 8) for k, v in sleeve_weights.items()
        }
        w_d1_raw = (w_d1_latest * sleeve_weights[SLEEVE_D1]).reindex(prices.columns).fillna(0.0)
        w_h1_raw = pd.Series(0.0, index=prices.columns, dtype=float)
        if h1_sig != 0 and "USA100" in w_h1_raw.index:
            w_h1_raw.loc["USA100"] = sleeve_weights[SLEEVE_H1_S3] * float(h1_sig)

        w_d1_post = w_d1_raw.copy()
        w_h1_post = w_h1_raw.copy()

        # Reject stale / missing symbols
        for sym in set(stale_symbols) | set(missing_symbols):
            if sym in w_d1_post.index:
                w_d1_post.loc[sym] = 0.0
                w_h1_post.loc[sym] = 0.0

        # 6. NewsBlackoutGate (Europe/Athens -> UTC)
        resolved_cal = calendar_path if calendar_path is not None else (data_dir / "calendar.csv")
        news_blocked = False
        if resolved_cal.exists():
            news_gate = NewsBlackoutGate.from_calendar_csv(
                resolved_cal,
                currency="USD",
                min_importance=3,
                window_minutes=cfg.news_window_minutes,
            )
            news_blocked = bool(news_gate.is_blocked(pd.DatetimeIndex([as_of_utc]))[0])

        if news_blocked:
            pre_news_w = w_d1_post + w_h1_post
            for sym, val in pre_news_w.items():
                if abs(float(val)) > 1e-12:
                    rejected_signals.append(
                        {
                            "symbol": str(sym),
                            "sleeve": "ALL",
                            "reason": "news_blackout",
                            "detail": f"USD importance=3 within +/-{cfg.news_window_minutes}m",
                        }
                    )
            w_d1_post[:] = 0.0
            w_h1_post[:] = 0.0

        # 7. SpreadGate (strictly causal shift(1) baseline)
        spread_blocked_symbols: list[str] = []
        current_spreads: dict[str, float | None] = {}
        rolling_median_spreads: dict[str, float | None] = {}
        if spreads is not None and not spreads.empty:
            aligned_spreads = spreads.reindex(index=prices.index, columns=prices.columns)
            sg = SpreadGate(max_spread_mult=cfg.max_spread_mult, lookback=cfg.spread_lookback)
            blk_map, current_spreads, rolling_median_spreads = sg.evaluate_latest(aligned_spreads)
            for sym, is_blk in blk_map.items():
                if is_blk:
                    spread_blocked_symbols.append(sym)
                    has_d1 = abs(float(w_d1_raw.get(sym, 0.0))) > 1e-12
                    has_h1 = abs(float(w_h1_raw.get(sym, 0.0))) > 1e-12
                    if has_d1 and has_h1:
                        sleeve_tag = "ALL"
                    elif has_d1:
                        sleeve_tag = SLEEVE_D1
                    elif has_h1:
                        sleeve_tag = SLEEVE_H1_S3
                    else:
                        sleeve_tag = "ALL"
                    rejected_signals.append(
                        {
                            "symbol": sym,
                            "sleeve": sleeve_tag,
                            "reason": "spread_gate",
                            "detail": (
                                f"spread={current_spreads.get(sym)} > "
                                f"{cfg.max_spread_mult}x med={rolling_median_spreads.get(sym)}"
                            ),
                        }
                    )
                    if sym in w_d1_post.index:
                        w_d1_post.loc[sym] = 0.0
                        w_h1_post.loc[sym] = 0.0

        target_w = w_d1_post + w_h1_post

        # 8. Cross-sleeve single-symbol cap (e.g. combined USA100 <= 0.60)
        capped_symbols: list[str] = []
        for sym in target_w.index:
            val = float(target_w.loc[sym])
            if abs(val) > cfg.max_symbol_weight:
                capped_symbols.append(str(sym))
                target_w.loc[sym] = float(np.sign(val) * cfg.max_symbol_weight)

        # 9. Strict 1.0x gross leverage cap
        gross_lev = float(target_w.abs().sum())
        if gross_lev > cfg.max_leverage and gross_lev > 1e-12:
            target_w = target_w * (cfg.max_leverage / gross_lev)
            gross_lev = float(target_w.abs().sum())

        # Compute per-sleeve actual deployed exposure, blocked weights, idle capital, gate reasons
        deployed_d1 = 0.0
        deployed_h1 = 0.0
        for sym in target_w.index:
            pre_abs = abs(float(w_d1_post.loc[sym])) + abs(float(w_h1_post.loc[sym]))
            post_abs = abs(float(target_w.loc[sym]))
            scale = (post_abs / pre_abs) if pre_abs > 1e-12 else 0.0
            deployed_d1 += abs(float(w_d1_post.loc[sym])) * scale
            deployed_h1 += abs(float(w_h1_post.loc[sym])) * scale

        actual_deployed_sleeve_exposure = {
            SLEEVE_D1: round(deployed_d1, 8),
            SLEEVE_H1_S3: round(deployed_h1, 8),
        }
        blocked_sleeve_weights = {
            sl: round(
                max(0.0, intended_sleeve_weights[sl] - actual_deployed_sleeve_exposure[sl]), 8
            )
            for sl in (SLEEVE_D1, SLEEVE_H1_S3)
        }
        idle_capital = round(max(0.0, 1.0 - gross_lev), 8)

        d1_nonzero_syms = {str(s) for s, v in w_d1_raw.items() if abs(float(v)) > 1e-12}
        if deployed_d1 > 1e-12:
            d1_reason = "none"
        elif news_blocked and d1_nonzero_syms:
            d1_reason = "news_blackout"
        elif not d1_nonzero_syms:
            d1_reason = "signal_flat"
        elif d1_nonzero_syms & set(spread_blocked_symbols):
            d1_reason = "spread_gate"
        elif d1_nonzero_syms & set(stale_symbols):
            d1_reason = "stale_data"
        elif d1_nonzero_syms & set(missing_symbols):
            d1_reason = "missing_data"
        else:
            d1_reason = "signal_flat"

        if not cfg.enable_h1_s3:
            h1_reason = "disabled"
        elif deployed_h1 > 1e-12:
            h1_reason = "none"
        elif "USA100" in stale_symbols:
            h1_reason = "stale_data"
        elif "USA100" in missing_symbols or "USA100_H1" in missing_symbols:
            h1_reason = "missing_data"
        elif not h1_available or h1_sig == 0:
            h1_reason = "signal_flat"
        elif news_blocked:
            h1_reason = "news_blackout"
        elif "USA100" in spread_blocked_symbols:
            h1_reason = "spread_gate"
        else:
            h1_reason = "signal_flat"

        risk_gate_reason = {
            SLEEVE_D1: d1_reason,
            SLEEVE_H1_S3: h1_reason,
        }
        gate_blocked_reasons = {
            "news_blackout",
            "spread_gate",
            "stale_data",
            "missing_data",
            "disabled",
        }
        eligible_sleeve_weights = {
            sl: (
                0.0
                if risk_gate_reason[sl] in gate_blocked_reasons
                else intended_sleeve_weights[sl]
            )
            for sl in (SLEEVE_D1, SLEEVE_H1_S3)
        }

        net_exposure = float(target_w.sum())
        selected_symbols = [str(sym) for sym, w in target_w.items() if abs(float(w)) > 1e-12]
        clean_weights = {str(k): round(float(v), 8) for k, v in target_w.items()}
        prov = collect_provenance(data_dir=data_dir, repo_root=repo_root)

        record: dict[str, Any] = {
            **prov,
            "provenance": prov,
            "strategy": cfg.strategy_name,
            "strategy_display": cfg.strategy_display,
            "execution_mode": "paper_only",
            "live_order_submitted": False,
            "excluded_sleeves": list(EXCLUDED_SLEEVES),
            "as_of_athens": pd.Timestamp(as_of_athens).isoformat(),
            "as_of_utc": as_of_utc.isoformat(),
            "bar_date": pd.Timestamp(prices.index[-1]).strftime("%Y-%m-%d"),
            "n_bars": int(len(prices)),
            "universe": [str(c) for c in prices.columns],
            "sleeve_weights": intended_sleeve_weights,
            "intended_sleeve_weights": intended_sleeve_weights,
            "eligible_sleeve_weights": eligible_sleeve_weights,
            "actual_deployed_sleeve_exposure": actual_deployed_sleeve_exposure,
            "blocked_sleeve_weights": blocked_sleeve_weights,
            "idle_capital": idle_capital,
            "risk_gate_reason": risk_gate_reason,
            "target_weights": clean_weights,
            "weights": clean_weights,
            "selected_symbols": selected_symbols,
            "gross_leverage": round(gross_lev, 8),
            "net_exposure": round(net_exposure, 8),
            "capped_symbols": sorted(capped_symbols),
            "news_blocked": news_blocked,
            "spread_blocked_symbols": sorted(spread_blocked_symbols),
            "stale_symbols": sorted(set(stale_symbols)),
            "missing_symbols": sorted(set(missing_symbols)),
            "rejected_signals": rejected_signals,
            "h1_s3_signal": h1_sig,
            "h1_s3_shock_bar": h1_shock_bar,
            "latest_prices": _series_to_clean_dict(prices.iloc[-1]),
            "scores": _series_to_clean_dict(scores_df.iloc[-1]),
            "annualized_vols": _series_to_clean_dict(vol_df.iloc[-1]),
            "momentum_20d": _series_to_clean_dict(mom_df.iloc[-1]),
            "current_spreads": current_spreads,
            "rolling_median_spreads": rolling_median_spreads,
            "config": asdict(cfg),
        }

        if write_ledger and ledger_path is not None:
            write_paper_ledger(record, ledger_path=ledger_path)

        return record
