from __future__ import annotations

from pathlib import Path

from market_behavior_lab.dashboard_db import DashboardStore


def test_dashboard_store_config_and_events(tmp_path: Path) -> None:
    db_path = tmp_path / "dash.db"
    store = DashboardStore(db_path)
    cfg = store.get_config()
    assert cfg["tick_poll_ms"] == 500
    assert cfg["auto_trade_enabled"] is True

    updated = store.update_config(
        {"risk_pct": 0.5, "auto_trade_enabled": False, "tick_poll_ms": 250}
    )
    assert updated["risk_pct"] == 0.5
    assert updated["auto_trade_enabled"] is False
    assert updated["tick_poll_ms"] == 250

    # Re-open from SQLite to confirm persistence
    store2 = DashboardStore(db_path)
    cfg2 = store2.get_config()
    assert cfg2["risk_pct"] == 0.5
    assert cfg2["tick_poll_ms"] == 250

    store2.log_event("2026-11-28T00:00:00Z", "entry", "BTCUSD", {"lots": 0.05})
    evs = store2.recent_events(10)
    assert len(evs) == 1
    assert evs[0]["symbol"] == "BTCUSD"
