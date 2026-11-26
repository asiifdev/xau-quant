"""Unit tests for the demo-only MT5 executor (`mbl demo-exec`)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from typer.testing import CliRunner

from market_behavior_lab.cli import app
from market_behavior_lab.demo_executor import (
    DemoExecConfig,
    run_demo_rebalance,
    verify_demo_account,
)


class _FakeDemoClient:
    def __init__(self, acct_type: str = "demo", positions: list[dict[str, Any]] | None = None):
        self.acct_type = acct_type
        self.positions = positions or []
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def initialize(self) -> str:
        return "sid"

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((name, arguments))
        if name == "get_trading_account_info":
            return {
                "account": {
                    "login": "235385896",
                    "server": "HFMarketsGlobal-Demo4",
                    "type": self.acct_type,
                    "read_only": False,
                },
                "terminal": {"mcp_trade_allowed": True},
            }
        if name == "get_trading_open_positions":
            return {"positions": self.positions, "orders": []}
        if name == "trade_send_market_order":
            return {"ok": True, "order": 123456}
        if name == "trade_close_single_position":
            return {"ok": True}
        return {}


def test_verify_demo_account_blocks_real_account() -> None:
    real_cli = _FakeDemoClient(acct_type="real")
    with pytest.raises(RuntimeError, match="not 'demo'"):
        verify_demo_account(real_cli)


def test_demo_rebalance_ignores_other_ea_positions_and_dry_run_sends_no_orders(
    monkeypatch: Any,
    tmp_path: Path,
) -> None:
    # Create minimal spec for USDJPY
    pd.DataFrame(
        [
            {"key": "contract_size", "value": "100000.0"},
            {"key": "volume_min", "value": "0.01"},
            {"key": "volume_step", "value": "0.01"},
            {"key": "volume_max", "value": "50.0"},
        ]
    ).to_csv(tmp_path / "USDJPY_spec.csv", index=False)

    fake_signal = {
        "strategy": "adaptive_hybrid_v2",
        "git_sha": "abc1234",
        "git_dirty": False,
        "bar_date": "2026-11-26",
        "news_blocked": False,
        "gross_leverage": 0.20,
        "idle_capital": 0.80,
        "target_weights": {"USDJPY": 0.20},
        "latest_prices": {"USDJPY": 159.0},
    }
    monkeypatch.setattr(
        "market_behavior_lab.demo_executor.AdaptiveHybridSignalEngine.generate",
        lambda *a, **kw: fake_signal,
    )

    other_ea_pos = [
        {
            "position_id": "517648898",
            "action": "sell",
            "symbol": "XAUUSD",
            "volume": 0.45,
            "comment": "XM10 M1",
        }
    ]
    cli = _FakeDemoClient(acct_type="demo", positions=other_ea_pos)
    out = run_demo_rebalance(
        data_dir=tmp_path,
        exec_cfg=DemoExecConfig(capital_usd=10_000.0),
        client=cli,
        execute=False,
    )
    assert out["account_type"] == "demo"
    assert out["ignored_non_mbl_positions"] == 1
    assert out["actions"][0]["symbol"] == "USDJPY"
    assert out["actions"][0]["action"] == "dry_run_buy"
    assert out["actions"][0]["target_lots"] == 0.02
    assert not any(c[0] == "trade_send_market_order" for c in cli.calls)


def test_cli_demo_exec_help() -> None:
    runner = CliRunner()
    res = runner.invoke(app, ["demo-exec", "--help"])
    assert res.exit_code == 0
    assert "DEMO-ONLY" in res.stdout


def test_demo_rebalance_continues_when_one_symbol_rejected(
    monkeypatch: Any,
    tmp_path: Path,
) -> None:
    pd.DataFrame(
        [
            {"key": "contract_size", "value": "100000.0"},
            {"key": "volume_min", "value": "0.01"},
            {"key": "volume_step", "value": "0.01"},
            {"key": "volume_max", "value": "50.0"},
        ]
    ).to_csv(tmp_path / "USDJPY_spec.csv", index=False)
    pd.DataFrame(
        [
            {"key": "contract_size", "value": "1.0"},
            {"key": "volume_min", "value": "0.01"},
            {"key": "volume_step", "value": "0.01"},
            {"key": "volume_max", "value": "50.0"},
        ]
    ).to_csv(tmp_path / "GER40_spec.csv", index=False)

    fake_signal = {
        "strategy": "adaptive_hybrid_v2",
        "git_sha": "abc1234",
        "git_dirty": False,
        "bar_date": "2026-11-26",
        "news_blocked": False,
        "gross_leverage": 0.21,
        "idle_capital": 0.79,
        "target_weights": {"GER40": 0.04, "USDJPY": 0.17},
        "latest_prices": {"GER40": 25000.0, "USDJPY": 159.0},
    }
    monkeypatch.setattr(
        "market_behavior_lab.demo_executor.AdaptiveHybridSignalEngine.generate",
        lambda *a, **kw: fake_signal,
    )

    class _PartialRejectClient(_FakeDemoClient):
        def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
            if name == "trade_send_market_order" and arguments.get("symbol") == "GER40":
                raise RuntimeError("trading is not permitted")
            return super().call_tool(name, arguments)

    cli = _PartialRejectClient(acct_type="demo")
    out = run_demo_rebalance(
        data_dir=tmp_path,
        ledger_path=tmp_path / "demo.jsonl",
        exec_cfg=DemoExecConfig(capital_usd=10_000.0),
        client=cli,
        execute=True,
    )
    by_sym = {a["symbol"]: a for a in out["actions"]}
    assert by_sym["GER40"]["action"] == "order_rejected"
    assert by_sym["GER40"]["executed"] is False
    assert by_sym["USDJPY"]["action"] == "buy"
    assert by_sym["USDJPY"]["executed"] is True


def test_emit_mt5_targets_file_writes_atomic_csv(
    monkeypatch: Any,
    tmp_path: Path,
) -> None:
    from market_behavior_lab.demo_executor import emit_mt5_targets_file

    pd.DataFrame(
        [
            {"key": "contract_size", "value": "100000.0"},
            {"key": "volume_min", "value": "0.01"},
            {"key": "volume_step", "value": "0.01"},
            {"key": "volume_max", "value": "50.0"},
        ]
    ).to_csv(tmp_path / "USDJPY_spec.csv", index=False)

    fake_signal = {
        "strategy": "adaptive_hybrid_v2",
        "bar_date": "2026-11-26",
        "news_blocked": False,
        "target_weights": {"USDJPY": 0.20},
        "latest_prices": {"USDJPY": 159.0},
    }
    monkeypatch.setattr(
        "market_behavior_lab.demo_executor.AdaptiveHybridSignalEngine.generate",
        lambda *a, **kw: fake_signal,
    )

    out_csv = tmp_path / "mbl_v2_targets.csv"
    res = emit_mt5_targets_file(
        data_dir=tmp_path,
        targets_path=out_csv,
        exec_cfg=DemoExecConfig(capital_usd=10_000.0),
    )
    assert out_csv.exists()
    assert len(res["active_targets"]) == 1
    df = pd.read_csv(out_csv)
    assert df.loc[0, "symbol"] == "USDJPY"
    assert float(df.loc[0, "target_lots"]) == 0.02
