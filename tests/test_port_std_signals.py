"""Unit tests for the 3-sleeve `Port_Std_Only` signal engine and MT5 target emitter."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from typer.testing import CliRunner

from market_behavior_lab.cli import app
from market_behavior_lab.demo_executor import DemoExecConfig, emit_port_std_targets_file
from market_behavior_lab.port_std_signals import (
    PortStdConfig,
    evaluate_crypto_weekend_h4,
    evaluate_ger40_h1_limit,
    evaluate_ger40_h1_std,
    evaluate_ger40_m5_std,
    generate_port_std_signals,
    generate_port_std_v2_signals,
)


def _make_h4_bars(start_utc: str, n_bars: int, base_px: float = 90_000.0) -> pd.DataFrame:
    idx = pd.date_range(start_utc, periods=n_bars, freq="4h", tz="UTC")
    closes = np.full(n_bars, base_px, dtype=float)
    return pd.DataFrame(
        {
            "open": closes - 50.0,
            "high": closes + 100.0,
            "low": closes - 100.0,
            "close": closes,
            "spread": np.full(n_bars, 300.0),
        },
        index=idx,
    )


def _make_m5_bars(start: str, n_bars: int, base_px: float = 20_000.0) -> pd.DataFrame:
    idx = pd.date_range(start, periods=n_bars, freq="5min")
    closes = np.full(n_bars, base_px, dtype=float)
    return pd.DataFrame(
        {
            "open": closes - 2.0,
            "high": closes + 5.0,
            "low": closes - 5.0,
            "close": closes,
            "spread": np.full(n_bars, 10.0),
        },
        index=idx,
    )


def _make_h1_bars(start: str, n_bars: int, base_px: float = 20_000.0) -> pd.DataFrame:
    idx = pd.date_range(start, periods=n_bars, freq="1h")
    closes = np.full(n_bars, base_px, dtype=float)
    return pd.DataFrame(
        {
            "open": closes - 5.0,
            "high": closes + 10.0,
            "low": closes - 10.0,
            "close": closes,
            "spread": np.full(n_bars, 10.0),
        },
        index=idx,
    )


def test_crypto_weekend_h4_breakout_and_window() -> None:
    # 25 bars ending at 2026-11-27 16:00 UTC (Friday) -> entry_ts is 2026-11-27 20:00 UTC
    bars = _make_h4_bars("2026-11-23 16:00:00", 25)
    assert bars.index[-1] == pd.Timestamp("2026-11-27 16:00:00+00:00")

    # Trigger Donchian 20 long breakout on final bar
    bars.iloc[-1, bars.columns.get_loc("close")] = 90_500.0
    bars.iloc[-1, bars.columns.get_loc("high")] = 90_600.0

    sig = evaluate_crypto_weekend_h4(bars)
    assert sig.active is True
    assert sig.in_window is True
    assert sig.direction == 1
    assert sig.reason == "signal_long"
    assert sig.sl_atr_mult == 2.0
    assert sig.tp_atr_mult == 4.0
    assert sig.be_trig_atr == 1.0
    assert sig.trail_atr_mult == 2.0
    assert sig.max_hold_bars == 18

    # Outside weekend window (Monday 12:00 UTC -> entry 16:00 UTC)
    weekday_bars = _make_h4_bars("2026-11-19 12:00:00", 25)
    weekday_bars.iloc[-1, weekday_bars.columns.get_loc("close")] = 90_500.0
    weekday_bars.iloc[-1, weekday_bars.columns.get_loc("high")] = 90_600.0
    sig_wk = evaluate_crypto_weekend_h4(weekday_bars)
    assert sig_wk.active is False
    assert sig_wk.in_window is False
    assert sig_wk.direction == 0
    assert sig_wk.reason == "outside_window"


def test_ger40_m5_std_impulse_session_and_causal_spread_gate() -> None:
    # 30 bars ending at 14:25 -> entry_ts is 14:30 (inside 14:00..18:00)
    bars = _make_m5_bars("2026-11-26 12:00:00", 30)
    assert bars.index[-1].hour == 14 and bars.index[-1].minute == 25

    # Normal ATR14 ~ 10.0; make final bar impulse -30.0 (|r_1bar| > 2.0 * ATR14) -> short follow
    bars.iloc[-1, bars.columns.get_loc("close")] = 19_970.0
    bars.iloc[-1, bars.columns.get_loc("low")] = 19_968.0

    sig = evaluate_ger40_m5_std(bars)
    assert sig.active is True
    assert sig.in_window is True
    assert sig.spread_ok is True
    assert sig.direction == -1
    assert sig.reason == "signal_short"
    assert sig.sl_atr_mult == 1.5
    assert sig.tp_atr_mult == 3.0
    assert sig.be_trig_atr == 1.0
    assert sig.be_lock_atr == 0.1
    assert sig.max_hold_bars == 12

    # Causal SpreadGate block: current spread 13.0 > 1.25 * 10.0 = 12.5
    bars_wide = bars.copy()
    bars_wide.iloc[-1, bars_wide.columns.get_loc("spread")] = 13.0
    sig_blk = evaluate_ger40_m5_std(bars_wide)
    assert sig_blk.active is False
    assert sig_blk.spread_ok is False
    assert sig_blk.rolling_median_spread == 10.0
    assert sig_blk.reason == "spread_blocked"

    # Outside 14:00..18:00 window (10:25 -> entry 10:30)
    bars_off = _make_m5_bars("2026-11-26 08:00:00", 30)
    bars_off.iloc[-1, bars_off.columns.get_loc("close")] = 20_030.0
    bars_off.iloc[-1, bars_off.columns.get_loc("high")] = 20_032.0
    sig_off = evaluate_ger40_m5_std(bars_off)
    assert sig_off.active is False
    assert sig_off.in_window is False
    assert sig_off.reason == "outside_window"


def test_ger40_h1_std_donch20_pullback1_and_spread_gate() -> None:
    # 30 bars ending at 14:00 -> entry_ts is 15:00 (inside 09:00..21:00)
    bars = _make_h1_bars("2026-11-25 09:00:00", 30)
    assert bars.index[-1].hour == 14

    # Bar t-1 breaks above 20-bar Donchian high (20_010), bar t pulls back below close[t-1]
    bars.iloc[-2, bars.columns.get_loc("close")] = 20_050.0
    bars.iloc[-2, bars.columns.get_loc("high")] = 20_055.0
    bars.iloc[-1, bars.columns.get_loc("close")] = 20_030.0

    sig = evaluate_ger40_h1_std(bars)
    assert sig.active is True
    assert sig.in_window is True
    assert sig.spread_ok is True
    assert sig.direction == 1
    assert sig.reason == "signal_long"
    assert sig.sl_atr_mult == 1.5
    assert sig.tp_atr_mult == 2.5
    assert sig.max_hold_bars == 8

    # Outside 09:00..21:00 window (21:00 -> entry 22:00)
    bars_off = _make_h1_bars("2026-11-25 16:00:00", 30)
    assert bars_off.index[-1].hour == 21
    bars_off.iloc[-2, bars_off.columns.get_loc("close")] = 20_050.0
    bars_off.iloc[-2, bars_off.columns.get_loc("high")] = 20_055.0
    bars_off.iloc[-1, bars_off.columns.get_loc("close")] = 20_030.0
    sig_off = evaluate_ger40_h1_std(bars_off)
    assert sig_off.active is False
    assert sig_off.in_window is False
    assert sig_off.reason == "outside_window"


def test_generate_and_emit_port_std_targets_end_to_end(tmp_path: Path) -> None:
    # Build synthetic BTCUSD_M1.csv (25 H4 bars = 6000 mins) ending Fri 16:00..19:59 UTC
    btc_idx = pd.date_range("2026-11-23 16:00:00", periods=6000, freq="1min", tz="UTC")
    btc_close = np.full(len(btc_idx), 90_000.0)
    # Breakout in final H4 bar (last 240 mins)
    btc_close[-240:] = 90_500.0
    pd.DataFrame(
        {
            "time": btc_idx.as_unit("s").asi8,
            "open": btc_close - 10.0,
            "high": btc_close + 20.0,
            "low": btc_close - 20.0,
            "close": btc_close,
            "tick_volume": np.ones(len(btc_idx), dtype=int),
            "spread": np.full(len(btc_idx), 300),
        }
    ).to_csv(tmp_path / "BTCUSD_M1.csv", index=False)

    # Build synthetic GER40_M1.csv (30 H1 bars = 1800 mins) ending at 14:59
    ger_idx = pd.date_range("2026-11-25 09:00:00", periods=1800, freq="1min")
    ger_close = np.full(len(ger_idx), 20_000.0)
    # H1 Donchian breakout on bar t-1 (13:00..13:59) + pullback on bar t (14:00..14:59)
    ger_close[-120:-60] = 20_050.0
    ger_close[-60:] = 20_030.0
    pd.DataFrame(
        {
            "time": ger_idx.as_unit("s").asi8,
            "open": ger_close - 2.0,
            "high": ger_close + 5.0,
            "low": ger_close - 5.0,
            "close": ger_close,
            "tick_volume": np.ones(len(ger_idx), dtype=int),
            "spread": np.full(len(ger_idx), 10),
        }
    ).to_csv(tmp_path / "GER40_M1.csv", index=False)

    for sym, cs in [("BTCUSD", "1.0"), ("GER40", "1.0")]:
        pd.DataFrame(
            [
                {"key": "contract_size", "value": cs},
                {"key": "volume_min", "value": "0.01"},
                {"key": "volume_step", "value": "0.01"},
                {"key": "volume_max", "value": "50.0"},
            ]
        ).to_csv(tmp_path / f"{sym}_spec.csv", index=False)

    rec = generate_port_std_signals(data_dir=tmp_path, cfg=PortStdConfig())
    assert rec["strategy"] == "port_std_only"
    assert rec["live_order_submitted"] is False
    assert "Crypto_Weekend" in rec["active_sleeves"]
    assert "GER40_H1_Std" in rec["active_sleeves"]

    out_csv = tmp_path / "mbl_port_std_targets.csv"
    emitted = emit_port_std_targets_file(
        data_dir=tmp_path,
        targets_path=out_csv,
        exec_cfg=DemoExecConfig(capital_usd=10_000.0),
    )
    assert out_csv.exists()
    df = pd.read_csv(out_csv)
    assert len(df) == 3
    assert set(df["sleeve"]) == {"Crypto_Weekend", "GER40_M5_Std", "GER40_H1_Std"}
    assert "max_hold_bars" in df.columns
    assert "tp_atr_mult" in df.columns
    assert len(emitted["active_targets"]) >= 2

    # Verify CLI integration
    runner = CliRunner()
    res = runner.invoke(
        app,
        [
            "signal",
            "--strategy",
            "port_std_only",
            "--data-dir",
            str(tmp_path),
            "--dry-run",
            "--json",
        ],
    )
    assert res.exit_code == 0
    assert "port_std_only" in res.stdout


def test_ger40_h1_limit_params_and_port_std_v2_16col_csv(tmp_path: Path) -> None:
    bars = _make_h1_bars("2026-11-25 09:00:00", 30)
    assert bars.index[-1].hour == 14
    bars.iloc[-2, bars.columns.get_loc("close")] = 20_050.0
    bars.iloc[-2, bars.columns.get_loc("high")] = 20_055.0
    bars.iloc[-1, bars.columns.get_loc("close")] = 20_030.0

    sig = evaluate_ger40_h1_limit(bars)
    assert sig.sleeve == "GER40_H1_Limit"
    assert sig.active is True
    assert sig.direction == 1
    assert sig.entry_type == "LIMIT"
    assert sig.limit_offset_atr == 0.25
    assert sig.limit_expiry_bars == 2
    assert sig.sl_atr_mult == 1.5
    assert sig.tp_atr_mult == 3.0
    assert sig.be_trig_atr == 1.0
    assert sig.be_lock_atr == 0.1
    assert sig.max_hold_bars == 8

    # End-to-end port_std_v2 generation & 16-col CSV emission
    btc_idx = pd.date_range("2026-11-23 16:00:00", periods=6000, freq="1min", tz="UTC")
    btc_close = np.full(len(btc_idx), 90_000.0)
    btc_close[-240:] = 90_500.0
    pd.DataFrame(
        {
            "time": btc_idx.as_unit("s").asi8,
            "open": btc_close - 10.0,
            "high": btc_close + 20.0,
            "low": btc_close - 20.0,
            "close": btc_close,
            "tick_volume": np.ones(len(btc_idx), dtype=int),
            "spread": np.full(len(btc_idx), 300),
        }
    ).to_csv(tmp_path / "BTCUSD_M1.csv", index=False)

    ger_idx = pd.date_range("2026-11-25 09:00:00", periods=1800, freq="1min")
    ger_close = np.full(len(ger_idx), 20_000.0)
    ger_close[-120:-60] = 20_050.0
    ger_close[-60:] = 20_030.0
    pd.DataFrame(
        {
            "time": ger_idx.as_unit("s").asi8,
            "open": ger_close - 2.0,
            "high": ger_close + 5.0,
            "low": ger_close - 5.0,
            "close": ger_close,
            "tick_volume": np.ones(len(ger_idx), dtype=int),
            "spread": np.full(len(ger_idx), 10),
        }
    ).to_csv(tmp_path / "GER40_M1.csv", index=False)

    for sym, cs in [("BTCUSD", "1.0"), ("GER40", "1.0")]:
        pd.DataFrame(
            [
                {"key": "contract_size", "value": cs},
                {"key": "volume_min", "value": "0.01"},
                {"key": "volume_step", "value": "0.01"},
                {"key": "volume_max", "value": "50.0"},
            ]
        ).to_csv(tmp_path / f"{sym}_spec.csv", index=False)

    rec_v2 = generate_port_std_v2_signals(data_dir=tmp_path, cfg=PortStdConfig())
    assert rec_v2["strategy"] == "port_std_v2"
    assert "GER40_H1_Limit" in rec_v2["active_sleeves"]
    assert "GER40_H1_Std" not in rec_v2["active_sleeves"]

    out_csv = tmp_path / "mbl_port_std_v2_targets.csv"
    emitted = emit_port_std_targets_file(
        data_dir=tmp_path,
        targets_path=out_csv,
        exec_cfg=DemoExecConfig(capital_usd=10_000.0),
        strategy="port_std_v2",
    )
    assert emitted["strategy"] == "port_std_v2"
    df = pd.read_csv(out_csv)
    assert len(df.columns) == 16
    assert set(df["sleeve"]) == {"Crypto_Weekend", "GER40_M5_Std", "GER40_H1_Limit"}
    lim_row = df[df["sleeve"] == "GER40_H1_Limit"].iloc[0]
    assert lim_row["entry_type"] == "LIMIT"
    assert float(lim_row["limit_offset_atr"]) == 0.25
    assert int(lim_row["limit_expiry_bars"]) == 2
    assert float(lim_row["target_lots"]) > 0.0

    mkt_row = df[df["sleeve"] == "Crypto_Weekend"].iloc[0]
    assert mkt_row["entry_type"] == "MARKET"
    assert float(mkt_row["limit_offset_atr"]) == 0.0
    assert int(mkt_row["limit_expiry_bars"]) == 0

    runner = CliRunner()
    res = runner.invoke(
        app,
        [
            "signal",
            "--strategy",
            "port_std_v2",
            "--data-dir",
            str(tmp_path),
            "--dry-run",
            "--json",
        ],
    )
    assert res.exit_code == 0
    assert "port_std_v2" in res.stdout

    res_exec = runner.invoke(
        app,
        [
            "demo-exec",
            "--strategy",
            "port_std_v2",
            "--data-dir",
            str(tmp_path),
            "--emit-mt5-file",
            "--json",
        ],
    )
    # demo-exec --emit-mt5-file without explicit targets_path uses MT5 FILE_COMMON if present
    assert res_exec.exit_code in {0, 1}
