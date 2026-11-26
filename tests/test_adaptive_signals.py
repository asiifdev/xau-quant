"""Unit & integration tests for Track 2 (AdaptiveHybridSignalEngine) & Track 3 (paper_monitor)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from typer.testing import CliRunner

from market_behavior_lab.adaptive_signals import (
    SLEEVE_D1,
    SLEEVE_H1_S3,
    AdaptiveHybridConfig,
    AdaptiveHybridSignalEngine,
)
from market_behavior_lab.cli import app
from market_behavior_lab.paper_monitor import build_monitoring_report
from market_behavior_lab.signals import UNIVERSE_11, SpreadGate

runner = CliRunner()


def _synthetic_d1(n_days: int = 80, seed: int = 11) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2025-05-01", periods=n_days, freq="B")
    rets = rng.normal(0.0003, 0.009, size=(n_days, len(UNIVERSE_11)))
    prices = 100.0 * np.exp(np.cumsum(rets, axis=0))
    spreads = np.full((n_days, len(UNIVERSE_11)), 0.02, dtype=float)
    return (
        pd.DataFrame(prices, index=idx, columns=list(UNIVERSE_11)),
        pd.DataFrame(spreads, index=idx, columns=list(UNIVERSE_11)),
    )


def _synthetic_h1_breakout(end_date: pd.Timestamp, n_bars: int = 160) -> pd.DataFrame:
    """Create H1 bars where ATR14/ATR96 < 0.85 and final bar breaks above 48h Donchian high."""
    idx = pd.date_range(end=end_date, periods=n_bars, freq="1h")
    # High volatility in first 100 bars, compressed low volatility in last 60 bars, then breakout
    opens = np.full(n_bars, 100.0)
    highs = np.full(n_bars, 102.0)
    lows = np.full(n_bars, 98.0)
    closes = np.full(n_bars, 100.0)

    # Compressed zone (low range -> ATR14 << ATR96)
    opens[100:] = 100.0
    highs[100:] = 100.2
    lows[100:] = 99.8
    closes[100:] = 100.0

    # Final bar breaks above 48h high (100.2) while ATR14/ATR96 remains < 0.85
    opens[-1] = 100.1
    highs[-1] = 100.6
    lows[-1] = 100.0
    closes[-1] = 100.5

    return pd.DataFrame(
        {
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "spread_px": np.full(n_bars, 0.02),
        },
        index=idx,
    )


def test_spread_gate_shift1_causality() -> None:
    idx = pd.date_range("2025-06-01", periods=25, freq="B")
    spreads = pd.DataFrame({"XAUUSD": np.full(25, 0.10)}, index=idx)
    # Massive spike on final bar: must NOT contaminate its own rolling median baseline
    spreads.iloc[-1, 0] = 100.0

    sg = SpreadGate(max_spread_mult=1.2, lookback=20)
    med = sg.rolling_median(spreads)
    blk = sg.is_blocked_df(spreads)

    assert np.isnan(med.iloc[0, 0])
    assert bool(blk.iloc[0, 0]) is False
    assert np.isclose(med.iloc[-1, 0], 0.10)
    assert bool(blk.iloc[-1, 0]) is True


def test_s1_excluded_and_caps_enforced(tmp_path: Path) -> None:
    prices, spreads = _synthetic_d1(n_days=90, seed=3)
    # Make USA100 rally strongly so D1 FXCapped_LO_Top2 selects USA100 with high weight
    t = np.arange(len(prices), dtype=float)
    prices["USA100"] = 100.0 * np.exp(0.008 * t)
    h1_bars = _synthetic_h1_breakout(end_date=prices.index[-1] + pd.Timedelta(hours=22))

    cfg = AdaptiveHybridConfig(max_leverage=1.0, max_symbol_weight=0.60)
    engine = AdaptiveHybridSignalEngine(cfg)
    rec = engine.generate(
        prices=prices,
        spreads=spreads,
        h1_bars=h1_bars,
        as_of_athens=pd.Timestamp(prices.index[-1]) + pd.Timedelta(hours=22),
        calendar_path=tmp_path / "missing_cal.csv",
    )

    assert rec["strategy"] == "adaptive_hybrid_v2"
    assert rec["strategy_display"] == "Adaptive_Hybrid_V2_D1_H1"
    assert rec["execution_mode"] == "paper_only"
    assert rec["live_order_submitted"] is False
    assert "S1_Cont_BTCUSD_H1" in rec["excluded_sleeves"]
    assert "S1_Cont_BTCUSD_H1" not in rec["sleeve_weights"]
    assert SLEEVE_D1 in rec["sleeve_weights"]
    assert SLEEVE_H1_S3 in rec["sleeve_weights"]
    assert rec["h1_s3_signal"] == 1
    assert abs(rec["target_weights"]["USA100"]) <= 0.60 + 1e-8
    assert rec["gross_leverage"] <= 1.0 + 1e-8


def test_stale_and_missing_data_rejection(tmp_path: Path) -> None:
    prices, spreads = _synthetic_d1(n_days=70, seed=9)
    # Drop ETHUSD to simulate missing market data
    prices_missing = prices.drop(columns=["ETHUSD"])
    spreads_missing = spreads.drop(columns=["ETHUSD"])

    last_ts = pd.Timestamp(prices.index[-1]) + pd.Timedelta(hours=22)
    ts_by_sym = {str(c): last_ts for c in prices_missing.columns}
    # Make XAUUSD 96 hours older than reference_utc (> max_bar_age_hours=48)
    ts_by_sym["XAUUSD"] = last_ts - pd.Timedelta(hours=96)

    cfg = AdaptiveHybridConfig(max_bar_age_hours=48.0, enable_h1_s3=False)
    rec = AdaptiveHybridSignalEngine(cfg).generate(
        prices=prices_missing,
        spreads=spreads_missing,
        latest_bar_ts_by_symbol=ts_by_sym,
        as_of_athens=last_ts,
        reference_utc=last_ts,
        calendar_path=tmp_path / "missing_cal.csv",
    )

    assert "XAUUSD" in rec["stale_symbols"]
    assert "ETHUSD" in rec["missing_symbols"]
    assert rec["target_weights"]["XAUUSD"] == 0.0
    reasons = {r["symbol"]: r["reason"] for r in rec["rejected_signals"]}
    assert reasons.get("XAUUSD") == "stale_data"
    assert reasons.get("ETHUSD") == "missing_data"


def test_jsonl_provenance_and_paper_monitor(tmp_path: Path) -> None:
    prices, spreads = _synthetic_d1(n_days=80, seed=17)
    # Create a clear gain on day -2 -> -1, then a drop on day -1 -> 0
    prices.iloc[-2] = prices.iloc[-3] * 1.03
    prices.iloc[-1] = prices.iloc[-2] * 0.96

    ledger_path = tmp_path / "paper_ledger.jsonl"
    cfg = AdaptiveHybridConfig(enable_h1_s3=False)
    engine = AdaptiveHybridSignalEngine(cfg)

    for end_idx in (-2, -1, None):
        p_slice = prices.iloc[:end_idx] if end_idx is not None else prices
        s_slice = spreads.iloc[:end_idx] if end_idx is not None else spreads
        rec = engine.generate(
            prices=p_slice,
            spreads=s_slice,
            as_of_athens=pd.Timestamp(p_slice.index[-1]) + pd.Timedelta(hours=22),
            calendar_path=tmp_path / "missing_cal.csv",
            ledger_path=ledger_path,
            write_ledger=True,
        )
        assert rec["git_sha"]
        assert rec["strategy"] == "adaptive_hybrid_v2"
        assert rec["strategy_display"] == "Adaptive_Hybrid_V2_D1_H1"
        assert rec["execution_mode"] == "paper_only"
        assert rec["live_order_submitted"] is False

    report = build_monitoring_report(
        ledger_path=ledger_path,
        prices=prices,
        spreads=spreads,
        max_bar_age_hours=72.0,
    )
    assert report["n_records"] == 3
    assert report["strategy"] == "adaptive_hybrid_v2"
    assert report["execution_mode"] == "paper_only"
    assert report["live_order_submitted"] is False
    assert len(report["pnl_and_risk"]["daily_pnl"]) == 2
    assert report["pnl_and_risk"]["max_drawdown"] <= 0.0
    assert report["pnl_and_risk"]["gross_exposure"] <= 1.0 + 1e-8
    assert SLEEVE_D1 in report["sleeve_attribution"]["sleeves"]
    assert report["rejections_and_data_quality"]["stale_data_count"] == 0


def _write_fixture_m1_universe(data_dir: Path, n_days: int = 80) -> None:
    rng = np.random.default_rng(77)
    days = pd.date_range("2025-06-01 22:00:00", periods=n_days, freq="1D")
    epochs = (days.asi8 // 10**9).astype(int)

    for sym in UNIVERSE_11:
        rets = rng.normal(0.0005, 0.008, size=n_days)
        closes = 100.0 * np.exp(np.cumsum(rets))
        pd.DataFrame(
            {
                "time": epochs,
                "open": closes,
                "high": closes * 1.001,
                "low": closes * 0.999,
                "close": closes,
                "tick_volume": 100,
                "spread": 20,
            }
        ).to_csv(data_dir / f"{sym}_M1.csv", index=False)
        pd.DataFrame([{"key": "point", "value": "0.00100000"}]).to_csv(
            data_dir / f"{sym}_spec.csv", index=False
        )

    pd.DataFrame([{"time": int(epochs[0]) - 86400, "currency": "USD", "importance": 3}]).to_csv(
        data_dir / "calendar.csv", index=False
    )


def test_cli_adaptive_hybrid_and_monitor(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    _write_fixture_m1_universe(data_dir, n_days=80)
    ledger_path = tmp_path / "paper_ledger.jsonl"

    dry_res = runner.invoke(
        app,
        [
            "signal",
            "--strategy",
            "adaptive_hybrid",
            "--data-dir",
            str(data_dir),
            "--output",
            str(ledger_path),
            "--dry-run",
            "--json",
        ],
    )
    assert dry_res.exit_code == 0, dry_res.output
    payload = json.loads(dry_res.output)
    assert payload["strategy"] == "adaptive_hybrid_v2"
    assert payload["execution_mode"] == "paper_only"
    assert payload["live_order_submitted"] is False
    assert "S1_Cont_BTCUSD_H1" not in payload["sleeve_weights"]
    assert payload["gross_leverage"] <= 1.0 + 1e-8
    assert not ledger_path.exists()

    # Unknown strategy must fail, never silently substitute d1_top2
    bad_res = runner.invoke(app, ["signal", "--strategy", "nonexistent_strat"])
    assert bad_res.exit_code != 0

    # Write ledger then run mbl monitor --help and mbl monitor --json
    mon_help = runner.invoke(app, ["monitor", "--help"])
    assert mon_help.exit_code == 0
    assert "--ledger" in mon_help.output

    write_res = runner.invoke(
        app,
        [
            "signal",
            "--strategy",
            "adaptive_hybrid",
            "--data-dir",
            str(data_dir),
            "--output",
            str(ledger_path),
            "--json",
        ],
    )
    assert write_res.exit_code == 0, write_res.output

    mon_res = runner.invoke(
        app,
        [
            "monitor",
            "--ledger",
            str(ledger_path),
            "--data-dir",
            str(data_dir),
            "--json",
        ],
    )
    assert mon_res.exit_code == 0, mon_res.output
    mon_payload = json.loads(mon_res.output)
    assert mon_payload["n_records"] == 1
    assert mon_payload["strategy"] == "adaptive_hybrid_v2"
    assert mon_payload["execution_mode"] == "paper_only"
    assert mon_payload["live_order_submitted"] is False


def test_aud001_002_003_005_adaptive_exposure_provenance_and_spread_logging(
    tmp_path: Path,
) -> None:
    """AUD-001/002/003/005: intended vs deployed vs idle_capital, provenance, spread rejection."""
    prices, spreads = _synthetic_d1(n_days=90, seed=11)
    # Flat H1 (no compression breakout)
    h1_bars = _synthetic_h1_breakout(end_date=prices.index[-1] + pd.Timedelta(hours=22))
    h1_bars["high"] = h1_bars["close"] + 1.0
    h1_bars["low"] = h1_bars["close"] - 1.0

    # Force a news blackout AND a SpreadGate block on XAUUSD simultaneously (AUD-005)
    as_of_athens = pd.Timestamp(prices.index[-1]) + pd.Timedelta(hours=22)
    cal_path = tmp_path / "calendar.csv"
    from market_behavior_lab.signals import athens_to_utc

    as_of_utc = athens_to_utc(as_of_athens)
    pd.DataFrame(
        [{"time": int(as_of_utc.timestamp()), "currency": "USD", "importance": 3}]
    ).to_csv(cal_path, index=False)

    spreads_blk = spreads.copy()
    spreads_blk.loc[spreads_blk.index[-1], "XAUUSD"] = (
        spreads_blk["XAUUSD"].iloc[:-1].median() * 3.0
    )

    engine = AdaptiveHybridSignalEngine(AdaptiveHybridConfig())
    rec = engine.generate(
        prices=prices,
        spreads=spreads_blk,
        h1_bars=h1_bars,
        as_of_athens=as_of_athens,
        calendar_path=cal_path,
        data_dir=tmp_path,
    )

    assert rec["strategy"] == "adaptive_hybrid_v2"
    assert rec["strategy_display"] == "Adaptive_Hybrid_V2_D1_H1"
    assert "git_dirty" in rec and isinstance(rec["git_dirty"], bool)
    assert "config_hash" in rec
    assert "dataset_fingerprint" in rec
    assert rec["engine_version"] == "0.1.0"
    assert "signal_generated_at_utc" in rec

    # Under news blackout, deployed is 0, idle_capital == 1.0
    assert rec["gross_leverage"] == 0.0
    assert rec["idle_capital"] == 1.0
    assert rec["actual_deployed_sleeve_exposure"][SLEEVE_D1] == 0.0
    assert rec["actual_deployed_sleeve_exposure"][SLEEVE_H1_S3] == 0.0
    assert rec["blocked_sleeve_weights"][SLEEVE_D1] == rec["intended_sleeve_weights"][SLEEVE_D1]
    assert rec["risk_gate_reason"][SLEEVE_D1] == "news_blackout"

    # AUD-005: SpreadGate-blocked XAUUSD must appear in rejected_signals even when target_w was 0.0
    reasons = {(r["symbol"], r["reason"]) for r in rec["rejected_signals"]}
    assert ("XAUUSD", "spread_gate") in reasons

    # Now without news blackout: check intended vs deployed vs idle_capital invariant
    rec_open = engine.generate(
        prices=prices,
        spreads=spreads,
        h1_bars=h1_bars,
        as_of_athens=as_of_athens,
        calendar_path=tmp_path / "missing_cal.csv",
        data_dir=tmp_path,
    )
    assert abs(rec_open["idle_capital"] - max(0.0, 1.0 - rec_open["gross_leverage"])) < 1e-6
    assert set(rec_open["intended_sleeve_weights"]) == {SLEEVE_D1, SLEEVE_H1_S3}
    assert set(rec_open["eligible_sleeve_weights"]) == {SLEEVE_D1, SLEEVE_H1_S3}
    assert set(rec_open["actual_deployed_sleeve_exposure"]) == {SLEEVE_D1, SLEEVE_H1_S3}


def test_aud004_006_010_monitor_dedup_turnover_zero_sleeve_and_breakdown(
    tmp_path: Path,
) -> None:
    """AUD-004/006/010: dedup, turnover cost, 0-exposure sleeve PnL=0, Ask/Bid, breakdown."""
    idx = pd.date_range("2026-01-01", periods=4, freq="1D")
    prices = pd.DataFrame(
        {
            "XAUUSD": [100.0, 102.0, 104.0, 106.0],
            "USA100": [200.0, 200.0, 200.0, 200.0],
        },
        index=idx,
    )
    spreads = pd.DataFrame(
        {
            "XAUUSD": [0.20, 0.20, 0.20, 0.20],
            "USA100": [0.50, 0.50, 0.50, 0.50],
        },
        index=idx,
    )

    ledger_path = tmp_path / "ledger.jsonl"
    # Two records on 2026-01-01 (latest should win), then same weights on 2026-01-02 (0 turnover)
    records = [
        {
            "strategy": "adaptive_hybrid_v2",
            "bar_date": "2026-01-01",
            "as_of_utc": "2026-01-01T20:00:00+00:00",
            "target_weights": {"XAUUSD": 0.1, "USA100": 0.0},
            "selected_symbols": ["XAUUSD"],
            "sleeve_weights": {SLEEVE_D1: 0.5, SLEEVE_H1_S3: 0.5},
            "actual_deployed_sleeve_exposure": {SLEEVE_D1: 0.1, SLEEVE_H1_S3: 0.0},
            "latest_prices": {"XAUUSD": 100.0, "USA100": 200.0},
            "current_spreads": {"XAUUSD": 0.20, "USA100": 0.50},
            "stale_symbols": ["EURUSD"],
            "rejected_signals": [
                {"symbol": "EURUSD", "sleeve": "ALL", "reason": "stale_data", "detail": "old"},
            ],
        },
        {
            "strategy": "adaptive_hybrid_v2",
            "bar_date": "2026-01-01",
            "as_of_utc": "2026-01-01T21:00:00+00:00",
            "target_weights": {"XAUUSD": 0.5, "USA100": 0.0},
            "selected_symbols": ["XAUUSD"],
            "sleeve_weights": {SLEEVE_D1: 0.5, SLEEVE_H1_S3: 0.5},
            "actual_deployed_sleeve_exposure": {SLEEVE_D1: 0.5, SLEEVE_H1_S3: 0.0},
            "latest_prices": {"XAUUSD": 100.0, "USA100": 200.0},
            "current_spreads": {"XAUUSD": 0.20, "USA100": 0.50},
            "stale_symbols": [],
            "rejected_signals": [
                {
                    "symbol": "USDJPY",
                    "sleeve": SLEEVE_D1,
                    "reason": "spread_gate",
                    "detail": "wide",
                },
            ],
        },
        {
            "strategy": "adaptive_hybrid_v2",
            "bar_date": "2026-01-02",
            "as_of_utc": "2026-01-02T21:00:00+00:00",
            "target_weights": {"XAUUSD": 0.5, "USA100": 0.0},
            "selected_symbols": ["XAUUSD"],
            "sleeve_weights": {SLEEVE_D1: 0.5, SLEEVE_H1_S3: 0.5},
            "actual_deployed_sleeve_exposure": {SLEEVE_D1: 0.5, SLEEVE_H1_S3: 0.0},
            "latest_prices": {"XAUUSD": 102.0, "USA100": 200.0},
            "current_spreads": {"XAUUSD": 0.20, "USA100": 0.50},
            "stale_symbols": [],
            "rejected_signals": [],
        },
    ]
    ledger_path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

    report = build_monitoring_report(
        ledger_path=ledger_path,
        prices=prices,
        spreads=spreads,
        max_bar_age_hours=72.0,
    )

    # Deduplicated: 2 unique dates -> 2 daily_pnl entries (2026-01-01->02 and 2026-01-02->04)
    assert report["n_unique_dates"] == 2
    assert len(report["pnl_and_risk"]["daily_pnl"]) == 2
    # Period 1 entered XAUUSD=0.5 (dw=0.5 -> cost > 0), Period 2 held XAUUSD=0.5 (dw=0 -> cost == 0)
    assert report["pnl_and_risk"]["daily_pnl"][0]["cost"] > 0.0
    assert report["pnl_and_risk"]["daily_pnl"][1]["cost"] == 0.0

    # Zero-exposure H1 sleeve must have exactly 0.0 attributed PnL
    sleeves = report["sleeve_attribution"]["sleeves"]
    assert sleeves[SLEEVE_H1_S3]["attributed_pnl"] == 0.0
    assert sleeves[SLEEVE_D1]["attributed_pnl"] > 0.0

    # AUD-006: Long entry at Ask = Bid + spread + 0.15*spread = 106.0 + 0.20 + 0.03 = 106.23
    ex_row = report["execution_summary"][0]
    assert abs(ex_row["simulated_exec_price"] - 106.23) < 1e-5
    assert report["expected_vs_observed"]["schema_consistent"] is True

    # AUD-004: historical_stale_events vs current_stale_symbols
    dq = report["rejections_and_data_quality"]
    assert dq["current_stale_symbols"] == []
    assert dq["historical_stale_events"] == ["EURUSD"]

    # AUD-010: rejected_breakdown
    rb = dq["rejected_breakdown"]
    assert rb["by_symbol"] == {"EURUSD": 1, "USDJPY": 1}
    assert rb["by_reason"] == {"stale_data": 1, "spread_gate": 1}
    assert rb["by_date"] == {"2026-01-01": 2}
    assert rb["by_sleeve"] == {"ALL": 1, SLEEVE_D1: 1}
