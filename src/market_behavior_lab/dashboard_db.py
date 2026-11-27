"""SQLite-backed configuration and trade-history store with in-memory write-through cache."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
    "tf": "M15",
    "min_confidence": 20,
    "min_edge": 0.10,
    "risk_pct": 0.25,
    "max_lots": 0.20,
    "max_positions": 5,
    "max_per_symbol": 1,
    "spread_mult": 1.25,
    "tick_poll_ms": 500,
    "auto_trade_enabled": True,
}


class DashboardStore:
    """Thread-safe SQLite store with in-memory cache for fast dashboard reads."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._cache: dict[str, Any] | None = None
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS app_config (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS trade_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_utc TEXT NOT NULL,
                    event TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            for k, v in DEFAULT_CONFIG.items():
                conn.execute(
                    "INSERT OR IGNORE INTO app_config (key, value_json) VALUES (?, ?)",
                    (k, json.dumps(v)),
                )
            conn.commit()

    def get_config(self) -> dict[str, Any]:
        with self._lock:
            if self._cache is not None:
                return dict(self._cache)
            with self._connect() as conn:
                rows = conn.execute("SELECT key, value_json FROM app_config").fetchall()
            cfg = dict(DEFAULT_CONFIG)
            for k, vj in rows:
                if k in cfg:
                    cfg[k] = json.loads(vj)
            self._cache = cfg
            return dict(cfg)

    def update_config(self, updates: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            current = self._cache if self._cache is not None else self.get_config_unlocked()
            new_cfg = dict(current)
            for k, v in updates.items():
                if k not in DEFAULT_CONFIG:
                    continue
                if k in ("max_positions", "max_per_symbol", "tick_poll_ms", "min_confidence"):
                    new_cfg[k] = int(v)
                    if k == "min_confidence":
                        new_cfg["min_edge"] = round(int(v) / 200.0, 4)
                elif k == "auto_trade_enabled":
                    new_cfg[k] = bool(v)
                elif k == "tf":
                    if v in ("M1", "M5", "M15"):
                        new_cfg[k] = str(v)
                else:
                    new_cfg[k] = float(v)
            with self._connect() as conn:
                for k, v in new_cfg.items():
                    conn.execute(
                        "INSERT OR REPLACE INTO app_config (key, value_json) VALUES (?, ?)",
                        (k, json.dumps(v)),
                    )
                conn.commit()
            self._cache = new_cfg
            return dict(new_cfg)

    def get_config_unlocked(self) -> dict[str, Any]:
        with self._connect() as conn:
            rows = conn.execute("SELECT key, value_json FROM app_config").fetchall()
        cfg = dict(DEFAULT_CONFIG)
        for k, vj in rows:
            if k in cfg:
                cfg[k] = json.loads(vj)
        self._cache = cfg
        return dict(cfg)

    def log_event(self, ts_utc: str, event: str, symbol: str, payload: dict[str, Any]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO trade_events (ts_utc, event, symbol, payload_json) "
                "VALUES (?, ?, ?, ?)",
                (ts_utc, event, symbol, json.dumps(payload)),
            )
            conn.commit()

    def recent_events(self, limit: int = 40) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT ts_utc, event, symbol, payload_json FROM trade_events "
                "ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out = []
        for ts_utc, ev, sym, pjson in rows:
            out.append({"ts_utc": ts_utc, "event": ev, "symbol": sym, "payload": json.loads(pjson)})
        return out
