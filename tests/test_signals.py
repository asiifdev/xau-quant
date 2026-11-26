"""Unit tests for market_behavior_lab.signals (causality, gates, caps, ledger, CLI)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from typer.testing import CliRunner

from market_behavior_lab.cli import app
from market_behavior_lab.portfolio import CrossSectionalConfig, compute_cross_sectional_weights
from market_behavior_lab.signals import (
    UNIVERSE_11,
    SignalEngineConfig,
    SpreadGate,
    generate_paper_signals,
)

runner = CliRunner()


def _synthetic_universe(
    n_days: int = 60, seed: int = 42
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2025-05-01", periods=n_days, freq="B")
    rets = rng.normal(0.0004, 0.01, size=(n_days, len(UNIVERSE_11)))
    prices = 100.0 * np.exp(np.cumsum(rets, axis=0))
    spreads = np.full((n_days, len(UNIVERSE_11)), 0.02, dtype=float)
    return (
        pd.DataFrame(prices, index=idx, columns=list(UNIVERSE_11)),
        pd.DataFrame(spreads, index=idx, columns=list(UNIVERSE_11)),
    )


def test_zero_lookahead_perturbation(tmp_path: Path) -> None:
    prices, spreads = _synthetic_universe(n_days=70, seed=7)
    t0 = 45

    # Perturb all future bars strictly after t0 - 1
    prices_pert = prices.copy()
    spreads_pert = spreads.copy()
    prices_pert.iloc[t0:] = prices_pert.iloc[t0:] * 3.0
    spreads_pert.iloc[t0:] = spreads_pert.iloc[t0:] * 10.0

    cs_cfg = CrossSectionalConfig(top_k=2, mom_lookback=20, vol_lookback=20, vol_target=0.10)
    w_orig = compute_cross_sectional_weights(prices, cs_cfg)
    w_pert = compute_cross_sectional_weights(prices_pert, cs_cfg)
    pd.testing.assert_frame_equal(w_orig.iloc[:t0], w_pert.iloc[:t0])

    sg = SpreadGate(max_spread_mult=1.2, lookback=20)
    blk_orig = sg.is_blocked_df(spreads)
    blk_pert = sg.is_blocked_df(spreads_pert)
    pd.testing.assert_frame_equal(blk_orig.iloc[:t0], blk_pert.iloc[:t0])

    # End-to-end signal at bar t0 - 1 is identical regardless of future bars
    sig_orig = generate_paper_signals(
        prices=prices.iloc[:t0],
        spreads=spreads.iloc[:t0],
        as_of_athens=pd.Timestamp("2025-07-02 22:00:00"),
        calendar_path=tmp_path / "missing_calendar.csv",
    )
    sig_from_pert = generate_paper_signals(
        prices=prices_pert.iloc[:t0],
        spreads=spreads_pert.iloc[:t0],
        as_of_athens=pd.Timestamp("2025-07-02 22:00:00"),
        calendar_path=tmp_path / "missing_calendar.csv",
    )
    sig_orig["provenance"].pop("signal_generated_at_utc", None)
    sig_from_pert["provenance"].pop("signal_generated_at_utc", None)
    assert sig_orig == sig_from_pert


def test_news_blackout_gate_athens_alignment(tmp_path: Path) -> None:
    prices, spreads = _synthetic_universe(n_days=50, seed=13)
    cal_path = tmp_path / "calendar.csv"
    # Event 1: 2025-07-03 12:30:00 UTC == 2025-07-03 15:30:00 Europe/Athens (EEST, UTC+3)
    event_utc = pd.Timestamp("2025-07-03 12:30:00", tz="UTC")
    # Event 2: EUR importance=3 (should be ignored for USD filter)
    other_utc = pd.Timestamp("2025-07-03 14:00:00", tz="UTC")
    pd.DataFrame(
        [
            {"time": int(event_utc.timestamp()), "currency": "USD", "importance": 3},
            {"time": int(other_utc.timestamp()), "currency": "EUR", "importance": 3},
        ]
    ).to_csv(cal_path, index=False)

    # 10 minutes after USD importance==3 event in Athens time -> blocked
    sig_blocked = generate_paper_signals(
        prices=prices,
        spreads=spreads,
        as_of_athens=pd.Timestamp("2025-07-03 15:40:00"),
        calendar_path=cal_path,
    )
    assert sig_blocked["news_blocked"] is True
    assert sig_blocked["gross_leverage"] == 0.0
    assert sig_blocked["selected_symbols"] == []
    assert all(w == 0.0 for w in sig_blocked["weights"].values())

    # At EUR event (17:00 Athens) -> NOT blocked by USD filter
    sig_clear = generate_paper_signals(
        prices=prices,
        spreads=spreads,
        as_of_athens=pd.Timestamp("2025-07-03 17:00:00"),
        calendar_path=cal_path,
    )
    assert sig_clear["news_blocked"] is False
    assert sig_clear["gross_leverage"] > 0.0


def test_spread_gate_blocks_wide_spreads(tmp_path: Path) -> None:
    prices, spreads = _synthetic_universe(n_days=50, seed=21)
    # Identify which symbol would be selected without spread blocking
    baseline = generate_paper_signals(
        prices=prices,
        spreads=spreads,
        as_of_athens=pd.Timestamp("2025-07-02 22:00:00"),
        calendar_path=tmp_path / "missing_calendar.csv",
    )
    assert len(baseline["selected_symbols"]) >= 1
    top_sym = baseline["selected_symbols"][0]

    # Spike latest spread on top_sym to 1.5x rolling median (> 1.2x)
    spreads_wide = spreads.copy()
    spreads_wide.iloc[-1, spreads_wide.columns.get_loc(top_sym)] = 0.030

    sig_wide = generate_paper_signals(
        prices=prices,
        spreads=spreads_wide,
        as_of_athens=pd.Timestamp("2025-07-02 22:00:00"),
        calendar_path=tmp_path / "missing_calendar.csv",
    )
    assert top_sym in sig_wide["spread_blocked_symbols"]
    assert sig_wide["weights"][top_sym] == 0.0

    # Set latest spread to 1.1x rolling median (<= 1.2x) -> allowed
    spreads_ok = spreads.copy()
    spreads_ok.iloc[-1, spreads_ok.columns.get_loc(top_sym)] = 0.022
    sig_ok = generate_paper_signals(
        prices=prices,
        spreads=spreads_ok,
        as_of_athens=pd.Timestamp("2025-07-02 22:00:00"),
        calendar_path=tmp_path / "missing_calendar.csv",
    )
    assert top_sym not in sig_ok["spread_blocked_symbols"]
    assert sig_ok["weights"][top_sym] > 0.0


def test_gross_leverage_and_max_fx_weight_cap(tmp_path: Path) -> None:
    idx = pd.date_range("2025-05-01", periods=40, freq="B")
    data = {sym: np.full(40, 100.0) for sym in UNIVERSE_11}
    # Make two FX pairs rally smoothly with low volatility so they dominate top-2
    t = np.arange(40, dtype=float)
    data["EURUSD"] = 1.10 + 0.002 * t + 0.0005 * np.sin(t)
    data["USDJPY"] = 150.0 + 0.25 * t + 0.05 * np.cos(t)
    prices = pd.DataFrame(data, index=idx)
    spreads = pd.DataFrame(0.01, index=idx, columns=list(UNIVERSE_11))

    cfg = SignalEngineConfig(max_leverage=1.0, max_fx_weight=0.40)
    sig = generate_paper_signals(
        prices=prices,
        spreads=spreads,
        as_of_athens=pd.Timestamp("2025-06-25 22:00:00"),
        calendar_path=tmp_path / "missing_calendar.csv",
        config=cfg,
    )
    fx_weight = sum(abs(sig["weights"][s]) for s in ("EURUSD", "USDJPY", "GBPJPY"))
    assert fx_weight <= 0.40 + 1e-8
    assert sig["gross_leverage"] <= 1.0 + 1e-8


def test_paper_ledger_writer_no_live_orders(tmp_path: Path) -> None:
    prices, spreads = _synthetic_universe(n_days=40, seed=5)
    ledger_path = tmp_path / "paper_ledger.jsonl"

    sig = generate_paper_signals(
        prices=prices,
        spreads=spreads,
        as_of_athens=pd.Timestamp("2025-06-25 22:00:00"),
        calendar_path=tmp_path / "missing_calendar.csv",
        ledger_path=ledger_path,
        write_ledger=True,
    )
    assert sig["execution_mode"] == "paper_only"
    assert sig["live_order_submitted"] is False
    assert ledger_path.exists()
    lines = ledger_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    assert "provenance" in sig
    assert json.loads(lines[0]) == sig


def test_spread_gate_ieee754_boundary() -> None:
    """AUD-005: 1.8 <= 1.2 * 1.5 must be allowed despite IEEE-754 1.7999999999999998."""
    sg = SpreadGate(max_spread_mult=1.2, lookback=20)
    assert sg.is_allowed(1.8, 1.5) is True
    assert sg.is_allowed(1.8001, 1.5) is False

    idx = pd.date_range("2025-01-01", periods=5, freq="1D")
    df = pd.DataFrame({"XAUUSD": [1.5, 1.5, 1.5, 1.5, 1.8]}, index=idx)
    blocked = sg.is_blocked_df(df)
    assert bool(blocked["XAUUSD"].iloc[-1]) is False


def test_collect_provenance_fields(tmp_path: Path) -> None:
    """AUD-003: collect_provenance returns git, config_hash, dataset_fingerprint, engine_version."""
    from market_behavior_lab.signals import collect_provenance

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "XAUUSD_M1.csv").write_text("time,open,high,low,close,tick_volume,spread\n")
    (data_dir / "XAUUSD_spec.csv").write_text("key,value\npoint,0.01\n")
    cfg_path = tmp_path / "test_cfg.yaml"
    cfg_path.write_text("project:\n  name: test\n")

    prov = collect_provenance(data_dir=data_dir, config_path=cfg_path)
    assert isinstance(prov["git_sha"], str) and prov["git_sha"]
    assert isinstance(prov["git_dirty"], bool)
    if prov["git_dirty"]:
        assert prov["git_diff_hash"] is None or len(prov["git_diff_hash"]) == 64
    else:
        assert prov["git_diff_hash"] is None
    assert isinstance(prov["config_hash"], str) and len(prov["config_hash"]) == 64
    assert isinstance(prov["dataset_fingerprint"], str) and len(prov["dataset_fingerprint"]) == 64
    assert prov["engine_version"] == "0.1.0"
    assert isinstance(prov["signal_generated_at_utc"], str) and prov["signal_generated_at_utc"]


def _write_fixture_m1_universe(data_dir: Path, n_days: int = 35) -> None:
    rng = np.random.default_rng(123)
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

    pd.DataFrame(
        [{"time": int(epochs[0]) - 86400, "currency": "USD", "importance": 3}]
    ).to_csv(data_dir / "calendar.csv", index=False)


def test_cli_signal_help_and_dry_run(tmp_path: Path) -> None:
    help_res = runner.invoke(app, ["signal", "--help"])
    assert help_res.exit_code == 0
    assert "--dry-run" in help_res.output
    assert "--output" in help_res.output

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    _write_fixture_m1_universe(data_dir, n_days=35)
    ledger_path = tmp_path / "paper_ledger.jsonl"

    dry_res = runner.invoke(
        app,
        [
            "signal",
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
    assert payload["strategy"] == "D1_LO_Top2_VolTgt10"
    assert payload["execution_mode"] == "paper_only"
    assert payload["live_order_submitted"] is False
    assert payload["gross_leverage"] <= 1.0 + 1e-8
    assert not ledger_path.exists()

    write_res = runner.invoke(
        app,
        [
            "signal",
            "--data-dir",
            str(data_dir),
            "--output",
            str(ledger_path),
            "--json",
        ],
    )
    assert write_res.exit_code == 0, write_res.output
    assert ledger_path.exists()
    assert len(ledger_path.read_text(encoding="utf-8").strip().splitlines()) == 1
