"""Read-only HTTP MCP client to sync live MT5 M1 bars directly into data/*_M1.csv."""

from __future__ import annotations

import calendar
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from market_behavior_lab.config import load_config
from market_behavior_lab.signals import UNIVERSE_11

DEFAULT_MT5_MCP_URL = "http://127.0.0.1:22346/mcp"
DEFAULT_SYMBOL_ALIASES: dict[str, str] = {"BTCUSD": "#BTCUSD", "ETHUSD": "#ETHUSD"}


def _load_dotenv(dotenv_path: Path = Path(".env")) -> dict[str, str]:
    """Parse simple KEY=VALUE pairs from a local .env file if present."""
    vals: dict[str, str] = {}
    if not dotenv_path.exists():
        return vals
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        vals[key.strip()] = val.strip().strip('"').strip("'")
    return vals


def resolve_mt5_mcp_credentials(
    url: str | None = None,
    token: str | None = None,
    config_path: Path | None = None,
    dotenv_path: Path = Path(".env"),
) -> tuple[str, dict[str, str]]:
    """Resolve MT5 MCP URL and auth headers from args, env, .env, or project YAML config."""
    dotenv = _load_dotenv(dotenv_path)
    resolved_url = (
        url or os.environ.get("MT5_MCP_URL") or dotenv.get("MT5_MCP_URL") or DEFAULT_MT5_MCP_URL
    )
    env_token = token or os.environ.get("MT5_MCP_TOKEN") or dotenv.get("MT5_MCP_TOKEN")
    if env_token:
        auth = env_token if env_token.startswith("Bearer ") else f"Bearer {env_token}"
        return resolved_url, {"Authorization": auth}

    try:
        cfg = load_config(config_path)
        resolved_url = url or os.environ.get("MT5_MCP_URL") or cfg.mt5_mcp.url
        if cfg.mt5_mcp.token:
            tok = cfg.mt5_mcp.token
            auth = tok if tok.startswith("Bearer ") else f"Bearer {tok}"
            return resolved_url, {"Authorization": auth}
    except Exception:
        pass

    return resolved_url, {}


@dataclass
class MT5McpClient:
    """Stateless-per-run JSON-RPC client for the local MT5 HTTP MCP server."""

    url: str = DEFAULT_MT5_MCP_URL
    headers: dict[str, str] | None = None
    timeout: float = 20.0
    _session_id: str | None = None
    _req_id: int = 0

    def __post_init__(self) -> None:
        if self.headers is None:
            resolved_url, resolved_headers = resolve_mt5_mcp_credentials(url=self.url)
            self.url = resolved_url
            self.headers = resolved_headers

    def _post(self, payload: dict[str, Any]) -> tuple[str | None, dict[str, Any]]:
        hdrs = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            **(self.headers or {}),
        }
        if self._session_id:
            hdrs["Mcp-Session-Id"] = self._session_id
        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers=hdrs,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            sid = resp.headers.get("Mcp-Session-Id") or self._session_id
            raw = resp.read().decode("utf-8")
            parsed = json.loads(raw) if raw.strip() else {}
            return sid, parsed

    def initialize(self) -> str | None:
        self._req_id += 1
        sid, _ = self._post(
            {
                "jsonrpc": "2.0",
                "id": self._req_id,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "market-behavior-lab", "version": "0.1.0"},
                },
            }
        )
        self._session_id = sid
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return sid

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not self._session_id:
            self.initialize()
        self._req_id += 1
        try:
            _, res = self._post(
                {
                    "jsonrpc": "2.0",
                    "id": self._req_id,
                    "method": "tools/call",
                    "params": {"name": name, "arguments": arguments},
                }
            )
        except urllib.error.HTTPError as exc:
            if exc.code in (400, 404):
                self._session_id = None
                self.initialize()
                self._req_id += 1
                _, res = self._post(
                    {
                        "jsonrpc": "2.0",
                        "id": self._req_id,
                        "method": "tools/call",
                        "params": {"name": name, "arguments": arguments},
                    }
                )
            else:
                raise
        result = res.get("result", {})
        if result.get("isError"):
            raise RuntimeError(f"MT5 MCP tool {name} failed: {result}")
        content = result.get("content", [])
        if not content:
            return {}
        text = str(content[0].get("text", "")).strip()
        if not text:
            return {}
        return json.loads(text)

    def get_time_information(self) -> dict[str, Any]:
        return self.call_tool("get_time_information", {})

    def add_marketwatch_symbol(self, symbol: str, show: bool = True) -> dict[str, Any]:
        return self.call_tool("add_marketwatch_symbol", {"symbol": symbol, "show": show})

    def get_chart_history(
        self,
        symbol: str,
        period: str,
        datetime_from: str,
        datetime_to: str,
        limit: int = 100_000,
    ) -> dict[str, Any]:
        return self.call_tool(
            "get_chart_history",
            {
                "symbol": symbol,
                "period": period,
                "datetime_from": datetime_from,
                "datetime_to": datetime_to,
                "limit": limit,
            },
        )


def _iso_to_broker_epoch(ts_str: str) -> int:
    """Convert MT5 naive ISO timestamp to Unix-epoch seconds matching ExportBars.mq5."""
    dt = datetime.fromisoformat(ts_str.replace("Z", ""))
    return int(calendar.timegm(dt.timetuple()))


def _fetch_history_with_fallback(
    cli: Any,
    sym: str,
    from_iso: str,
    to_iso: str,
    aliases: dict[str, str],
) -> tuple[str, dict[str, Any]]:
    """Fetch M1 history, trying MarketWatch add and broker alias (e.g. #BTCUSD) on not found."""
    candidates = [sym]
    alias = aliases.get(sym)
    if alias and alias not in candidates:
        candidates.append(alias)
    elif not sym.startswith("#") and f"#{sym}" not in candidates:
        candidates.append(f"#{sym}")

    last_exc: Exception | None = None
    for cand in candidates:
        try:
            return cand, cli.get_chart_history(cand, "M1", from_iso, to_iso, limit=100_000)
        except RuntimeError as exc:
            last_exc = exc
            if "symbol not found" in str(exc).lower() and hasattr(cli, "add_marketwatch_symbol"):
                try:
                    cli.add_marketwatch_symbol(cand, show=True)
                    return cand, cli.get_chart_history(cand, "M1", from_iso, to_iso, limit=100_000)
                except RuntimeError as exc2:
                    last_exc = exc2
                    continue
            raise
    if last_exc is not None:
        raise last_exc
    return sym, {}


def sync_m1_csvs(
    symbols: list[str] | None = None,
    data_dir: Path = Path("data"),
    client: MT5McpClient | Any | None = None,
    lookback_days: int = 3,
    symbol_aliases: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Incrementally sync M1 bars from live MT5 MCP into `data/<SYM>_M1.csv`."""
    syms = symbols or list(UNIVERSE_11)
    aliases = symbol_aliases if symbol_aliases is not None else dict(DEFAULT_SYMBOL_ALIASES)
    cli = client or MT5McpClient()
    cli.initialize()

    time_info = cli.get_time_information()
    srv_str = time_info.get("trade_server_last_known_time") or time_info.get("utc_time")
    if not srv_str:
        srv_dt = datetime.now(UTC).replace(tzinfo=None)
    else:
        srv_dt = datetime.fromisoformat(srv_str.replace("Z", ""))
    srv_dt_str = srv_dt.strftime("%Y-%m-%dT%H:%M:%S")
    current_minute_floor = (int(_iso_to_broker_epoch(srv_dt_str)) // 60) * 60
    to_iso = (srv_dt + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S")

    results: dict[str, Any] = {}
    total_added = 0

    for sym in syms:
        csv_path = data_dir / f"{sym}_M1.csv"
        existing_df: pd.DataFrame | None = None
        last_epoch = 0

        if csv_path.exists():
            existing_df = pd.read_csv(csv_path)
            if not existing_df.empty:
                last_epoch = int(existing_df["time"].max())
                from_dt = datetime.fromtimestamp(last_epoch, tz=UTC).replace(tzinfo=None)
                # 5-minute overlap to ensure the last incomplete bar is updated cleanly
                from_iso = (from_dt - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S")
            else:
                from_iso = (srv_dt - timedelta(days=lookback_days)).strftime("%Y-%m-%dT%H:%M:%S")
        else:
            from_iso = (srv_dt - timedelta(days=lookback_days)).strftime("%Y-%m-%dT%H:%M:%S")

        try:
            broker_sym, resp = _fetch_history_with_fallback(cli, sym, from_iso, to_iso, aliases)
            history = resp.get("history", [])
            if not history:
                results[sym] = {
                    "ok": True,
                    "broker_symbol": broker_sym,
                    "added_rows": 0,
                    "last_time": from_iso,
                }
                continue

            new_rows = []
            for bar in history:
                bar_epoch = _iso_to_broker_epoch(bar["time"])
                if bar_epoch >= current_minute_floor:
                    continue
                new_rows.append(
                    {
                        "time": bar_epoch,
                        "open": float(bar["open"]),
                        "high": float(bar["high"]),
                        "low": float(bar["low"]),
                        "close": float(bar["close"]),
                        "tick_volume": int(bar.get("tick_volume", 0)),
                        "spread": int(bar.get("spread", 0)),
                    }
                )
            if not new_rows:
                results[sym] = {
                    "ok": True,
                    "broker_symbol": broker_sym,
                    "added_rows": 0,
                    "last_time": from_iso,
                }
                continue
            new_df = pd.DataFrame(new_rows)
            if existing_df is not None and not existing_df.empty:
                merged = pd.concat([existing_df, new_df], ignore_index=True)
                merged = merged.drop_duplicates(subset=["time"], keep="last").sort_values("time")
                added = max(0, len(merged) - len(existing_df))
            else:
                merged = new_df.drop_duplicates(subset=["time"], keep="last").sort_values("time")
                added = len(merged)

            tmp_path = csv_path.with_suffix(".csv.tmp")
            merged.to_csv(tmp_path, index=False)
            tmp_path.replace(csv_path)
            total_added += added

            last_ts = int(merged["time"].max())
            last_iso = datetime.fromtimestamp(last_ts, tz=UTC).strftime("%Y-%m-%dT%H:%M:%S")
            results[sym] = {"ok": True, "added_rows": added, "last_time": last_iso}
        except Exception as exc:
            results[sym] = {"ok": False, "added_rows": 0, "error": str(exc)}

    return {
        "server_time": srv_dt.strftime("%Y-%m-%dT%H:%M:%S"),
        "total_added_rows": total_added,
        "symbols": results,
    }
