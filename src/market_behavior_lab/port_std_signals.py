"""Live-ready causal signal engine for the 3-sleeve `Port_Std_Only` portfolio.

Sleeves:
1. `Crypto_Weekend` (`BTCUSD`, H4): Fri >=20:00 - Sun 23:59 UTC, Donchian 20 breakout,
   SL=2.0*ATR14, TP=4.0*ATR14, BE=1.0*ATR14, Trail=2.0*ATR14, MaxHold=18 bars.
2. `GER40_M5_Std` (`GER40`, M5): 14:00..18:00 server time, causal rolling 20d SpreadGate
   (<= 1.25 * roll_med), |r_1bar| > 2.0*ATR14 follow, SL=1.5*ATR14, BE=+0.1*ATR14 at +1.0*ATR14,
   TP=3.0*ATR14, MaxHold=12 bars.
3. `GER40_H1_Std` (`GER40`, H1): 09:00..21:00 server time, causal rolling 20d SpreadGate
   (<= 1.25 * roll_med), 20-bar Donchian breakout + 1-bar pullback, SL=1.5*ATR14,
   TP=2.5*ATR14, MaxHold=8 bars.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from market_behavior_lab.signals import collect_provenance


@dataclass(frozen=True)
class PortStdConfig:
    """Configuration for the 3-sleeve `Port_Std_Only` signal engine."""

    risk_per_trade_pct: float = 0.005
    atr_period: int = 14
    donch_period: int = 20
    spread_mult: float = 1.25
    spread_lookback_days: int = 20
    spread_min_periods: int = 20
    comment_prefix: str = "MBL_PSTD"


@dataclass(frozen=True)
class SleeveSignal:
    """Evaluated signal and exit parameters for a single `Port_Std` sleeve."""

    sleeve: str
    symbol: str
    tf: str
    bar_time: str | None
    entry_time: str | None
    direction: int
    active: bool
    in_window: bool
    spread_ok: bool
    current_spread: float | None
    rolling_median_spread: float | None
    atr14: float | None
    close: float | None
    sl_atr_mult: float
    tp_atr_mult: float
    be_trig_atr: float
    be_lock_atr: float
    trail_atr_mult: float
    max_hold_bars: int
    reason: str
    entry_type: str = "MARKET"
    limit_offset_atr: float = 0.0
    limit_expiry_bars: int = 0


def load_m1_csv(m1_path: Path, utc: bool = False) -> pd.DataFrame:
    """Load an MT5 exported `*_M1.csv` file indexed by timestamp."""
    if not m1_path.exists():
        raise FileNotFoundError(f"Missing M1 data file: {m1_path}")
    df = pd.read_csv(
        m1_path,
        usecols=["time", "open", "high", "low", "close", "spread"],
    )
    df = df.drop_duplicates("time").sort_values("time").reset_index(drop=True)
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=utc)
    return df.set_index("time").sort_index()


def resample_m1_ohlc(
    m1: pd.DataFrame,
    rule: str,
    spread_agg: str = "first",
) -> pd.DataFrame:
    """Resample M1 OHLC + spread to target timeframe (`5min`, `1h`, `4h`)."""
    if m1.empty:
        return pd.DataFrame(columns=["open", "high", "low", "close", "spread"])
    bars = (
        m1.resample(rule, label="left", closed="left")
        .agg(
            {
                "open": "first",
                "high": "max",
                "low": "min",
                "close": "last",
                "spread": spread_agg,
            }
        )
        .dropna(subset=["open", "close"])
    )
    return bars


def compute_atr(bars: pd.DataFrame, period: int = 14) -> pd.Series:
    """Compute causal simple moving average True Range (`ATR(period)`)."""
    pc = bars["close"].shift(1)
    tr = pd.concat(
        [
            bars["high"] - bars["low"],
            (bars["high"] - pc).abs(),
            (bars["low"] - pc).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.rolling(period, min_periods=period).mean()


def compute_causal_spread_gate(
    bars: pd.DataFrame,
    mult: float = 1.25,
    lookback_days: int = 20,
    min_periods: int = 20,
) -> tuple[pd.Series, pd.Series]:
    """Strictly causal rolling `lookback_days` median spread gate shifted by 1 bar."""
    if bars.empty:
        empty_bool = pd.Series(dtype=bool, index=bars.index)
        empty_flt = pd.Series(dtype=float, index=bars.index)
        return empty_bool, empty_flt
    roll_med = (
        bars["spread"]
        .rolling(f"{lookback_days}D", min_periods=min_periods)
        .median()
        .shift(1)
    )
    spread_ok = np.isfinite(roll_med) & (bars["spread"] <= (mult * roll_med + 1e-9))
    return spread_ok.fillna(False), roll_med


def is_crypto_weekend_utc(ts: pd.Timestamp) -> bool:
    """Return True if UTC timestamp is in Fri >=20:00 through Sun 23:59 UTC."""
    ts_utc = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    dow = int(ts_utc.day_of_week)
    hour = int(ts_utc.hour)
    return dow >= 5 or (dow == 4 and hour >= 20)


def _clean_float(val: Any) -> float | None:
    try:
        f = float(val)
        return round(f, 8) if np.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def evaluate_crypto_weekend_h4(
    h4_bars: pd.DataFrame,
    cfg: PortStdConfig = PortStdConfig(),
) -> SleeveSignal:
    """Evaluate `Crypto_Weekend` (`BTCUSD` H4 `C2_FriNight_Weekend`) on latest bar."""
    base_params = {
        "sleeve": "Crypto_Weekend",
        "symbol": "BTCUSD",
        "tf": "H4",
        "sl_atr_mult": 2.0,
        "tp_atr_mult": 4.0,
        "be_trig_atr": 1.0,
        "be_lock_atr": 0.0,
        "trail_atr_mult": 2.0,
        "max_hold_bars": 18,
    }
    min_bars = max(cfg.donch_period + 1, cfg.atr_period)
    if len(h4_bars) < min_bars:
        return SleeveSignal(
            **base_params,
            bar_time=None,
            entry_time=None,
            direction=0,
            active=False,
            in_window=False,
            spread_ok=True,
            current_spread=None,
            rolling_median_spread=None,
            atr14=None,
            close=None,
            reason="insufficient_data",
        )

    bars = h4_bars.sort_index()
    atr14 = compute_atr(bars, cfg.atr_period)
    donch_hi = bars["high"].shift(1).rolling(cfg.donch_period, min_periods=cfg.donch_period).max()
    donch_lo = bars["low"].shift(1).rolling(cfg.donch_period, min_periods=cfg.donch_period).min()

    last_ts = pd.Timestamp(bars.index[-1])
    entry_ts = last_ts + pd.Timedelta(hours=4)
    in_win = is_crypto_weekend_utc(entry_ts)

    cl = float(bars["close"].iloc[-1])
    hi = float(donch_hi.iloc[-1])
    lo = float(donch_lo.iloc[-1])
    atr_val = float(atr14.iloc[-1])

    raw_dir = 0
    if np.isfinite(atr_val) and atr_val > 0.0 and np.isfinite(hi) and np.isfinite(lo):
        if cl > hi:
            raw_dir = 1
        elif cl < lo:
            raw_dir = -1

    active = raw_dir != 0 and in_win
    if raw_dir == 0:
        reason = "no_signal"
    elif not in_win:
        reason = "outside_window"
    else:
        reason = "signal_long" if raw_dir > 0 else "signal_short"

    return SleeveSignal(
        **base_params,
        bar_time=last_ts.isoformat(),
        entry_time=entry_ts.isoformat(),
        direction=raw_dir if active else 0,
        active=active,
        in_window=in_win,
        spread_ok=True,
        current_spread=_clean_float(bars["spread"].iloc[-1]) if "spread" in bars else None,
        rolling_median_spread=None,
        atr14=_clean_float(atr_val),
        close=_clean_float(cl),
        reason=reason,
    )


def evaluate_ger40_m5_std(
    m5_bars: pd.DataFrame,
    cfg: PortStdConfig = PortStdConfig(),
) -> SleeveSignal:
    """Evaluate `GER40_M5_Std` (`GER40` M5 `NY_Overlap BE_Trail Impulse_2ATR_Follow`)."""
    base_params = {
        "sleeve": "GER40_M5_Std",
        "symbol": "GER40",
        "tf": "M5",
        "sl_atr_mult": 1.5,
        "tp_atr_mult": 3.0,
        "be_trig_atr": 1.0,
        "be_lock_atr": 0.1,
        "trail_atr_mult": 0.0,
        "max_hold_bars": 12,
    }
    min_bars = max(cfg.atr_period + 1, cfg.spread_min_periods + 1)
    if len(m5_bars) < min_bars:
        return SleeveSignal(
            **base_params,
            bar_time=None,
            entry_time=None,
            direction=0,
            active=False,
            in_window=False,
            spread_ok=False,
            current_spread=None,
            rolling_median_spread=None,
            atr14=None,
            close=None,
            reason="insufficient_data",
        )

    bars = m5_bars.sort_index()
    atr14 = compute_atr(bars, cfg.atr_period)
    spread_ok_s, roll_med_s = compute_causal_spread_gate(
        bars,
        mult=cfg.spread_mult,
        lookback_days=cfg.spread_lookback_days,
        min_periods=cfg.spread_min_periods,
    )

    last_ts = pd.Timestamp(bars.index[-1])
    prev_ts = pd.Timestamp(bars.index[-2])
    entry_ts = last_ts + pd.Timedelta(minutes=5)
    contig_prev = int((last_ts - prev_ts).total_seconds()) == 300
    in_win = 14 <= int(entry_ts.hour) < 18
    spr_ok = bool(spread_ok_s.iloc[-1])

    cl = float(bars["close"].iloc[-1])
    prev_cl = float(bars["close"].iloc[-2])
    diff_1bar = cl - prev_cl
    atr_val = float(atr14.iloc[-1])

    raw_dir = 0
    if contig_prev and np.isfinite(atr_val) and atr_val > 0.0 and abs(diff_1bar) > 2.0 * atr_val:
        raw_dir = 1 if diff_1bar > 0.0 else -1

    active = raw_dir != 0 and in_win and spr_ok
    if raw_dir == 0:
        reason = "no_signal"
    elif not in_win:
        reason = "outside_window"
    elif not spr_ok:
        reason = "spread_blocked"
    else:
        reason = "signal_long" if raw_dir > 0 else "signal_short"

    return SleeveSignal(
        **base_params,
        bar_time=last_ts.isoformat(),
        entry_time=entry_ts.isoformat(),
        direction=raw_dir if active else 0,
        active=active,
        in_window=in_win,
        spread_ok=spr_ok,
        current_spread=_clean_float(bars["spread"].iloc[-1]),
        rolling_median_spread=_clean_float(roll_med_s.iloc[-1]),
        atr14=_clean_float(atr_val),
        close=_clean_float(cl),
        reason=reason,
    )


def _evaluate_ger40_h1_pullback(
    h1_bars: pd.DataFrame,
    cfg: PortStdConfig,
    base_params: dict[str, Any],
) -> SleeveSignal:
    """Shared causal evaluator for GER40 H1 Donchian-20 + 1-bar pullback sleeves."""
    min_bars = max(cfg.donch_period + 2, cfg.atr_period, cfg.spread_min_periods + 1)
    if len(h1_bars) < min_bars:
        return SleeveSignal(
            **base_params,
            bar_time=None,
            entry_time=None,
            direction=0,
            active=False,
            in_window=False,
            spread_ok=False,
            current_spread=None,
            rolling_median_spread=None,
            atr14=None,
            close=None,
            reason="insufficient_data",
        )

    bars = h1_bars.sort_index()
    atr14 = compute_atr(bars, cfg.atr_period)
    spread_ok_s, roll_med_s = compute_causal_spread_gate(
        bars,
        mult=cfg.spread_mult,
        lookback_days=cfg.spread_lookback_days,
        min_periods=cfg.spread_min_periods,
    )
    donch_hi_prev = (
        bars["high"].shift(2).rolling(cfg.donch_period, min_periods=cfg.donch_period).max()
    )
    donch_lo_prev = (
        bars["low"].shift(2).rolling(cfg.donch_period, min_periods=cfg.donch_period).min()
    )

    last_ts = pd.Timestamp(bars.index[-1])
    prev_ts = pd.Timestamp(bars.index[-2])
    entry_ts = last_ts + pd.Timedelta(hours=1)
    contig_prev = int((last_ts - prev_ts).total_seconds()) == 3600
    in_win = 9 <= int(entry_ts.hour) < 21
    spr_ok = bool(spread_ok_s.iloc[-1])

    cl = float(bars["close"].iloc[-1])
    prev_cl = float(bars["close"].iloc[-2])
    hi_prev = float(donch_hi_prev.iloc[-1])
    lo_prev = float(donch_lo_prev.iloc[-1])
    atr_val = float(atr14.iloc[-1])

    raw_dir = 0
    if (
        contig_prev
        and np.isfinite(atr_val)
        and atr_val > 0.0
        and np.isfinite(hi_prev)
        and np.isfinite(lo_prev)
    ):
        if prev_cl > hi_prev and cl < prev_cl:
            raw_dir = 1
        elif prev_cl < lo_prev and cl > prev_cl:
            raw_dir = -1

    active = raw_dir != 0 and in_win and spr_ok
    if raw_dir == 0:
        reason = "no_signal"
    elif not in_win:
        reason = "outside_window"
    elif not spr_ok:
        reason = "spread_blocked"
    else:
        reason = "signal_long" if raw_dir > 0 else "signal_short"

    return SleeveSignal(
        **base_params,
        bar_time=last_ts.isoformat(),
        entry_time=entry_ts.isoformat(),
        direction=raw_dir if active else 0,
        active=active,
        in_window=in_win,
        spread_ok=spr_ok,
        current_spread=_clean_float(bars["spread"].iloc[-1]),
        rolling_median_spread=_clean_float(roll_med_s.iloc[-1]),
        atr14=_clean_float(atr_val),
        close=_clean_float(cl),
        reason=reason,
    )


def evaluate_ger40_h1_std(
    h1_bars: pd.DataFrame,
    cfg: PortStdConfig = PortStdConfig(),
) -> SleeveSignal:
    """Evaluate `GER40_H1_Std` (`GER40` H1 `Full_Liquid Donch20+Pullback1`)."""
    base_params: dict[str, Any] = {
        "sleeve": "GER40_H1_Std",
        "symbol": "GER40",
        "tf": "H1",
        "sl_atr_mult": 1.5,
        "tp_atr_mult": 2.5,
        "be_trig_atr": 0.0,
        "be_lock_atr": 0.0,
        "trail_atr_mult": 0.0,
        "max_hold_bars": 8,
        "entry_type": "MARKET",
        "limit_offset_atr": 0.0,
        "limit_expiry_bars": 0,
    }
    return _evaluate_ger40_h1_pullback(h1_bars, cfg=cfg, base_params=base_params)


def evaluate_ger40_h1_limit(
    h1_bars: pd.DataFrame,
    cfg: PortStdConfig = PortStdConfig(),
) -> SleeveSignal:
    """Evaluate `GER40_H1_Limit` (`GER40` H1 `BE_Trail` + `Limit_Pullback` 0.25*ATR14)."""
    base_params: dict[str, Any] = {
        "sleeve": "GER40_H1_Limit",
        "symbol": "GER40",
        "tf": "H1",
        "sl_atr_mult": 1.5,
        "tp_atr_mult": 3.0,
        "be_trig_atr": 1.0,
        "be_lock_atr": 0.1,
        "trail_atr_mult": 0.0,
        "max_hold_bars": 8,
        "entry_type": "LIMIT",
        "limit_offset_atr": 0.25,
        "limit_expiry_bars": 2,
    }
    return _evaluate_ger40_h1_pullback(h1_bars, cfg=cfg, base_params=base_params)


def generate_port_std_signals(
    data_dir: Path = Path("data"),
    cfg: PortStdConfig = PortStdConfig(),
    ledger_path: Path | None = None,
    write_ledger: bool = False,
    strategy: str = "port_std_only",
) -> dict[str, Any]:
    """Load MT5 exported M1 CSVs and evaluate `port_std_only` or `port_std_v2` sleeves."""
    strat_norm = strategy.strip().lower()
    if strat_norm not in {"port_std_only", "port_std", "port_std_v2"}:
        raise ValueError(
            f"Unsupported strategy '{strategy}'. Expected 'port_std_only' or 'port_std_v2'."
        )
    canon_strategy = "port_std_v2" if strat_norm == "port_std_v2" else "port_std_only"

    btc_m1 = load_m1_csv(data_dir / "BTCUSD_M1.csv", utc=True)
    ger_m1 = load_m1_csv(data_dir / "GER40_M1.csv", utc=False)

    btc_h4 = resample_m1_ohlc(btc_m1, "4h", spread_agg="median")
    ger_m5 = resample_m1_ohlc(ger_m1, "5min", spread_agg="first")
    ger_h1 = resample_m1_ohlc(ger_m1, "1h", spread_agg="first")

    s_crypto = evaluate_crypto_weekend_h4(btc_h4, cfg=cfg)
    s_ger_m5 = evaluate_ger40_m5_std(ger_m5, cfg=cfg)
    s_ger_h1 = (
        evaluate_ger40_h1_limit(ger_h1, cfg=cfg)
        if canon_strategy == "port_std_v2"
        else evaluate_ger40_h1_std(ger_h1, cfg=cfg)
    )
    sleeves = [s_crypto, s_ger_m5, s_ger_h1]

    latest_prices: dict[str, float] = {}
    if s_crypto.close is not None:
        latest_prices["BTCUSD"] = s_crypto.close
    if s_ger_m5.close is not None:
        latest_prices["GER40"] = s_ger_m5.close
    elif s_ger_h1.close is not None:
        latest_prices["GER40"] = s_ger_h1.close

    # Optional EURUSD price for GER40 USD notional / risk conversion
    eurusd_path = data_dir / "EURUSD_M1.csv"
    if eurusd_path.exists():
        eur_m1 = load_m1_csv(eurusd_path, utc=False)
        if not eur_m1.empty:
            latest_prices["EURUSD"] = float(eur_m1["close"].iloc[-1])

    now_utc = datetime.now(UTC)
    record: dict[str, Any] = {
        "strategy": canon_strategy,
        "execution_mode": "paper_only",
        "live_order_submitted": False,
        "bar_date": now_utc.strftime("%Y-%m-%d"),
        "generated_at_utc": now_utc.isoformat(),
        "active_sleeves": [s.sleeve for s in sleeves if s.active],
        "sleeves": [asdict(s) for s in sleeves],
        "latest_prices": latest_prices,
        "provenance": collect_provenance(data_dir=data_dir),
        "config": asdict(cfg),
    }

    if write_ledger and ledger_path is not None:
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with ledger_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, sort_keys=True) + "\n")

    return record


def generate_port_std_v2_signals(
    data_dir: Path = Path("data"),
    cfg: PortStdConfig = PortStdConfig(),
    ledger_path: Path | None = None,
    write_ledger: bool = False,
) -> dict[str, Any]:
    """Convenience wrapper evaluating `port_std_v2` (with `GER40_H1_Limit`)."""
    return generate_port_std_signals(
        data_dir=data_dir,
        cfg=cfg,
        ledger_path=ledger_path,
        write_ledger=write_ledger,
        strategy="port_std_v2",
    )
