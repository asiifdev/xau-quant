"""Unit tests for the MT5 HTTP MCP live bridge (`mbl sync`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from typer.testing import CliRunner

from market_behavior_lab.cli import app
from market_behavior_lab.mt5_bridge import _iso_to_broker_epoch, sync_m1_csvs


class _FakeMT5Client:
    def __init__(self, bars_by_sym: dict[str, list[dict[str, Any]]]) -> None:
        self.bars_by_sym = bars_by_sym
        self.initialized = False

    def initialize(self) -> str:
        self.initialized = True
        return "fake-sid"

    def get_time_information(self) -> dict[str, Any]:
        return {"trade_server_last_known_time": "2026-11-27T00:05:00"}

    def get_chart_history(
        self,
        symbol: str,
        period: str,
        datetime_from: str,
        datetime_to: str,
        limit: int = 100_000,
    ) -> dict[str, Any]:
        assert period == "M1"
        return {"ok": True, "symbol": symbol, "history": self.bars_by_sym.get(symbol, [])}


def test_iso_to_broker_epoch_matches_exportbars() -> None:
    # 2026-11-26T21:25:00 -> 1795728300
    assert _iso_to_broker_epoch("2026-11-26T21:25:00") == 1795728300


def test_sync_m1_csvs_incremental_dedup_and_append(tmp_path: Path) -> None:
    csv_path = tmp_path / "XAUUSD_M1.csv"
    t0 = _iso_to_broker_epoch("2026-11-26T21:24:00")
    t1 = _iso_to_broker_epoch("2026-11-26T21:25:00")
    pd.DataFrame(
        [
            {
                "time": t0,
                "open": 3565.0,
                "high": 3565.5,
                "low": 3564.9,
                "close": 3565.4,
                "tick_volume": 30,
                "spread": 34,
            },
            {
                "time": t1,
                "open": 3565.4,
                "high": 3565.6,
                "low": 3565.3,
                "close": 3565.5,
                "tick_volume": 20,
                "spread": 34,
            },
        ]
    ).to_csv(csv_path, index=False)

    fake_client = _FakeMT5Client(
        {
            "XAUUSD": [
                # Duplicate t1 (should update without duplicating)
                {
                    "time": "2026-11-26T21:25:00",
                    "open": 3565.4,
                    "high": 3565.9,
                    "low": 3565.3,
                    "close": 3565.7,
                    "tick_volume": 37,
                    "spread": 34,
                },
                # Brand new bar t2
                {
                    "time": "2026-11-26T21:26:00",
                    "open": 3565.7,
                    "high": 3566.0,
                    "low": 3565.6,
                    "close": 3565.8,
                    "tick_volume": 40,
                    "spread": 34,
                },
            ]
        }
    )

    summary = sync_m1_csvs(symbols=["XAUUSD"], data_dir=tmp_path, client=fake_client)
    assert fake_client.initialized is True
    assert summary["total_added_rows"] == 1
    assert summary["symbols"]["XAUUSD"]["ok"] is True
    assert summary["symbols"]["XAUUSD"]["added_rows"] == 1

    out_df = pd.read_csv(csv_path)
    assert len(out_df) == 3
    assert list(out_df["time"]) == sorted(out_df["time"])
    # Updated close on t1
    assert float(out_df.loc[out_df["time"] == t1, "close"].iloc[0]) == 3565.7


def test_cli_sync_help_and_json(monkeypatch: Any, tmp_path: Path) -> None:
    runner = CliRunner()
    res_help = runner.invoke(app, ["sync", "--help"])
    assert res_help.exit_code == 0
    assert "MT5" in res_help.stdout

    fake_client = _FakeMT5Client(
        {
            "XAUUSD": [
                {
                    "time": "2026-11-26T21:25:00",
                    "open": 3565.5,
                    "high": 3565.9,
                    "low": 3565.3,
                    "close": 3565.7,
                    "tick_volume": 37,
                    "spread": 34,
                }
            ]
        }
    )
    monkeypatch.setattr("market_behavior_lab.mt5_bridge.MT5McpClient", lambda: fake_client)
    res = runner.invoke(
        app,
        ["sync", "--symbols", "XAUUSD", "--data-dir", str(tmp_path), "--json"],
    )
    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    assert payload["total_added_rows"] == 1


def test_sync_falls_back_to_hash_prefix_for_crypto(tmp_path: Path) -> None:
    class _HashCryptoClient(_FakeMT5Client):
        def get_chart_history(
            self,
            symbol: str,
            period: str,
            datetime_from: str,
            datetime_to: str,
            limit: int = 100_000,
        ) -> dict[str, Any]:
            if symbol == "BTCUSD":
                raise RuntimeError("MT5 MCP tool get_chart_history failed: symbol not found")
            return super().get_chart_history(symbol, period, datetime_from, datetime_to, limit)

        def add_marketwatch_symbol(self, symbol: str, show: bool = True) -> dict[str, Any]:
            if symbol == "BTCUSD":
                raise RuntimeError("MT5 MCP tool add_marketwatch_symbol failed: symbol not found")
            return {}

    fake = _HashCryptoClient(
        {
            "#BTCUSD": [
                {
                    "time": "2026-11-26T21:25:00",
                    "open": 95000.0,
                    "high": 95100.0,
                    "low": 94950.0,
                    "close": 95050.0,
                    "tick_volume": 50,
                    "spread": 3900,
                }
            ]
        }
    )
    summary = sync_m1_csvs(symbols=["BTCUSD"], data_dir=tmp_path, client=fake)
    assert summary["symbols"]["BTCUSD"]["ok"] is True
    assert summary["symbols"]["BTCUSD"]["added_rows"] == 1
    assert (tmp_path / "BTCUSD_M1.csv").exists()


def test_sync_m1_csvs_excludes_unclosed_forming_bar(tmp_path: Path) -> None:
    """AUD-007: Exclude bars with time >= current_minute_floor so forming M1 bars are skipped."""

    class _MidMinuteClient(_FakeMT5Client):
        def get_time_information(self) -> dict[str, Any]:
            return {"trade_server_last_known_time": "2026-11-27T00:05:25"}

    t_closed = _iso_to_broker_epoch("2026-11-27T00:04:00")
    fake = _MidMinuteClient(
        {
            "XAUUSD": [
                {
                    "time": "2026-11-27T00:04:00",
                    "open": 3565.0,
                    "high": 3565.5,
                    "low": 3564.9,
                    "close": 3565.4,
                    "tick_volume": 30,
                    "spread": 34,
                },
                {
                    "time": "2026-11-27T00:05:00",
                    "open": 3565.4,
                    "high": 3566.0,
                    "low": 3565.3,
                    "close": 3565.9,
                    "tick_volume": 12,
                    "spread": 34,
                },
            ]
        }
    )
    summary = sync_m1_csvs(symbols=["XAUUSD"], data_dir=tmp_path, client=fake)
    assert summary["symbols"]["XAUUSD"]["ok"] is True
    assert summary["symbols"]["XAUUSD"]["added_rows"] == 1
    out_df = pd.read_csv(tmp_path / "XAUUSD_M1.csv")
    assert list(out_df["time"]) == [t_closed]
