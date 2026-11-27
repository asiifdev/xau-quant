"""Demo-only MT5 execution bridge for `adaptive_hybrid_v2` (hard-locked to `type == 'demo'`)."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from market_behavior_lab.adaptive_signals import (
    AdaptiveHybridConfig,
    AdaptiveHybridSignalEngine,
)
from market_behavior_lab.config import discover_mt5_common_dir
from market_behavior_lab.mt5_bridge import DEFAULT_SYMBOL_ALIASES, MT5McpClient
from market_behavior_lab.port_std_signals import PortStdConfig, generate_port_std_signals

MBL_COMMENT_PREFIX = "MBL_V2"


@dataclass
class DemoExecConfig:
    capital_usd: float = 10_000.0
    max_leverage: float = 1.0
    max_lot_per_symbol: float = 2.0
    min_lot_delta: float = 0.01
    comment_prefix: str = MBL_COMMENT_PREFIX
    require_demo_account: bool = True


def _load_symbol_lot_specs(data_dir: Path, symbol: str) -> dict[str, float]:
    spec_path = data_dir / f"{symbol}_spec.csv"
    if not spec_path.exists():
        return {"contract_size": 100.0, "volume_min": 0.01, "volume_step": 0.01, "volume_max": 50.0}
    df = pd.read_csv(spec_path).set_index("key")["value"]
    return {
        "contract_size": float(df.get("contract_size", 100.0)),
        "volume_min": float(df.get("volume_min", 0.01)),
        "volume_step": float(df.get("volume_step", 0.01)),
        "volume_max": float(df.get("volume_max", 50.0)),
    }


def _round_lot(raw_lots: float, step: float, vmin: float, vmax: float, cap: float) -> float:
    if raw_lots <= 0.0 or step <= 0.0:
        return 0.0
    steps = math.floor((raw_lots + 1e-12) / step)
    rounded = round(steps * step, 4)
    if rounded < vmin:
        return 0.0
    return min(rounded, vmax, cap)


def _approx_usd_notional_per_lot(
    symbol: str,
    price: float,
    contract_size: float,
    prices: dict[str, float],
) -> float:
    if price <= 0.0 or contract_size <= 0.0:
        return 0.0
    # Quote currency in USD (e.g., XAUUSD, XAGUSD, EURUSD, USA100, USOIL.S, BTCUSD, ETHUSD)
    if symbol.endswith("USD") or symbol in {"USA100", "USA500", "USOIL.S"}:
        return price * contract_size
    # Quote currency in JPY (USDJPY, GBPJPY)
    if symbol.endswith("JPY"):
        usdjpy = prices.get("USDJPY", price if symbol == "USDJPY" else 155.0)
        return (price * contract_size) / max(usdjpy, 1.0)
    # Quote currency in EUR (GER40)
    if symbol == "GER40":
        eurusd = prices.get("EURUSD", 1.05)
        return price * contract_size * eurusd
    return price * contract_size


def verify_demo_account(client: MT5McpClient | Any) -> dict[str, Any]:
    """Verify connected MT5 account is strictly `demo` and MCP trading is allowed."""
    info = client.call_tool("get_trading_account_info", {})
    acct = info.get("account", {})
    term = info.get("terminal", {})
    acct_type = str(acct.get("type", "")).strip().lower()
    if acct_type != "demo":
        raise RuntimeError(
            f"SAFETY ABORT: MT5 account type is '{acct_type}', not 'demo'. "
            "Demo executor refuses to run on non-demo accounts."
        )
    if acct.get("read_only") is True:
        raise RuntimeError("SAFETY ABORT: MT5 account is read_only=True.")
    if term.get("mcp_trade_allowed") is False:
        raise RuntimeError("SAFETY ABORT: MT5 terminal has mcp_trade_allowed=False.")
    return info


def run_demo_rebalance(
    data_dir: Path = Path("data"),
    calendar_path: Path | None = None,
    ledger_path: Path = Path("data/demo_exec_ledger.jsonl"),
    exec_cfg: DemoExecConfig | None = None,
    ah_cfg: AdaptiveHybridConfig | None = None,
    client: MT5McpClient | Any | None = None,
    execute: bool = False,
    symbol_aliases: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Compute `adaptive_hybrid_v2` targets and optionally rebalance MBL_V2 demo positions."""
    cfg = exec_cfg or DemoExecConfig()
    cli = client or MT5McpClient()
    cli.initialize()

    acct_info = verify_demo_account(cli)
    acct = acct_info.get("account", {})

    engine = AdaptiveHybridSignalEngine(ah_cfg or AdaptiveHybridConfig())
    signal_rec = engine.generate(
        data_dir=data_dir,
        calendar_path=calendar_path,
        write_ledger=False,
    )

    pos_resp = cli.call_tool("get_trading_open_positions", {})
    all_positions = pos_resp.get("positions", [])
    aliases = symbol_aliases if symbol_aliases is not None else dict(DEFAULT_SYMBOL_ALIASES)
    rev_aliases = {v: k for k, v in aliases.items()}

    # Only inspect positions owned by MBL_V2; leave all other EAs (e.g. XM10 M1) untouched.
    mbl_positions: dict[str, list[dict[str, Any]]] = {}
    ignored_other_positions = 0
    for pos in all_positions:
        comment = str(pos.get("comment", ""))
        if not comment.startswith(cfg.comment_prefix):
            ignored_other_positions += 1
            continue
        raw_sym = str(pos.get("symbol", ""))
        canon_sym = rev_aliases.get(raw_sym, raw_sym.lstrip("#"))
        mbl_positions.setdefault(canon_sym, []).append(pos)

    prices = {
        sym: float(px)
        for sym, px in signal_rec.get("latest_prices", {}).items()
        if px is not None
    }
    target_weights = signal_rec["target_weights"]
    actions: list[dict[str, Any]] = []

    if signal_rec["news_blocked"]:
        actions.append({"symbol": "ALL", "action": "skip", "reason": "news_blackout"})
    else:
        for sym, weight in sorted(target_weights.items()):
            current_lots = sum(
                float(p.get("volume", 0.0)) * (1.0 if p.get("action") == "buy" else -1.0)
                for p in mbl_positions.get(sym, [])
            )
            px = prices.get(sym, 0.0)
            specs = _load_symbol_lot_specs(data_dir, sym)
            usd_per_lot = _approx_usd_notional_per_lot(
                sym, px, specs["contract_size"], prices
            )
            target_notional = float(weight) * cfg.capital_usd
            raw_target_lots = target_notional / usd_per_lot if usd_per_lot > 0.0 else 0.0
            target_lots = _round_lot(
                raw_target_lots,
                specs["volume_step"],
                specs["volume_min"],
                specs["volume_max"],
                cfg.max_lot_per_symbol,
            )
            delta_lots = round(target_lots - current_lots, 4)
            if abs(delta_lots) < cfg.min_lot_delta:
                continue

            broker_sym = aliases.get(sym, sym)
            action_entry: dict[str, Any] = {
                "symbol": sym,
                "broker_symbol": broker_sym,
                "target_weight": round(float(weight), 6),
                "current_lots": round(current_lots, 4),
                "target_lots": round(target_lots, 4),
                "delta_lots": delta_lots,
                "executed": False,
                "result": None,
            }

            if execute:
                try:
                    if target_lots == 0.0 and sym in mbl_positions:
                        # Close owned MBL_V2 positions for this symbol
                        close_results = []
                        for pos in mbl_positions[sym]:
                            res = cli.call_tool(
                                "trade_close_single_position",
                                {"position_id": str(pos["position_id"])},
                            )
                            close_results.append(res)
                        action_entry["action"] = "close_mbl_positions"
                        action_entry["executed"] = True
                        action_entry["result"] = close_results
                    elif delta_lots > 0:
                        res = cli.call_tool(
                            "trade_send_market_order",
                            {
                                "symbol": broker_sym,
                                "type": "buy",
                                "volume": abs(delta_lots),
                                "comment": f"{cfg.comment_prefix}_{signal_rec['bar_date']}",
                            },
                        )
                        action_entry["action"] = "buy"
                        action_entry["executed"] = True
                        action_entry["result"] = res
                    elif delta_lots < 0 and current_lots > 0:
                        # Hedging account: partial close/reduce handled explicitly rather than sell
                        action_entry["action"] = "reduce_or_rebalance_skipped"
                        action_entry["reason"] = "hedging_account_close_required"
                except RuntimeError as exc:
                    action_entry["action"] = "order_rejected"
                    action_entry["executed"] = False
                    action_entry["error"] = str(exc)
            else:
                action_entry["action"] = (
                    "dry_run_close"
                    if target_lots == 0.0
                    else ("dry_run_buy" if delta_lots > 0 else "dry_run_reduce")
                )

            actions.append(action_entry)

    out = {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "account_login": acct.get("login"),
        "account_server": acct.get("server"),
        "account_type": acct.get("type"),
        "execute": execute,
        "strategy": signal_rec["strategy"],
        "git_sha": signal_rec.get("git_sha"),
        "git_dirty": signal_rec.get("git_dirty"),
        "bar_date": signal_rec["bar_date"],
        "gross_leverage": signal_rec["gross_leverage"],
        "idle_capital": signal_rec["idle_capital"],
        "ignored_non_mbl_positions": ignored_other_positions,
        "actions": actions,
    }
    if execute:
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with ledger_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(out) + "\n")
    return out


def emit_mt5_targets_file(
    data_dir: Path = Path("data"),
    calendar_path: Path | None = None,
    targets_path: Path | None = None,
    exec_cfg: DemoExecConfig | None = None,
    ah_cfg: AdaptiveHybridConfig | None = None,
    symbol_aliases: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Compute `adaptive_hybrid_v2` target lots and write atomic CSV for MBL_DemoExecutor.mq5."""
    cfg = exec_cfg or DemoExecConfig()
    engine = AdaptiveHybridSignalEngine(ah_cfg or AdaptiveHybridConfig())
    signal_rec = engine.generate(
        data_dir=data_dir,
        calendar_path=calendar_path,
        write_ledger=False,
    )
    aliases = symbol_aliases if symbol_aliases is not None else dict(DEFAULT_SYMBOL_ALIASES)

    if targets_path is None:
        common = discover_mt5_common_dir()
        if common is None:
            raise FileNotFoundError("Could not discover MT5 FILE_COMMON directory.")
        targets_path = common / "market_behavior_lab" / "mbl_v2_targets.csv"

    prices = {
        sym: float(px)
        for sym, px in signal_rec.get("latest_prices", {}).items()
        if px is not None
    }
    rows: list[dict[str, Any]] = []
    if not signal_rec["news_blocked"]:
        for sym, weight in sorted(signal_rec["target_weights"].items()):
            px = prices.get(sym, 0.0)
            specs = _load_symbol_lot_specs(data_dir, sym)
            usd_per_lot = _approx_usd_notional_per_lot(
                sym, px, specs["contract_size"], prices
            )
            raw_lots = (float(weight) * cfg.capital_usd) / usd_per_lot if usd_per_lot > 0 else 0.0
            tgt_lots = _round_lot(
                raw_lots,
                specs["volume_step"],
                specs["volume_min"],
                specs["volume_max"],
                cfg.max_lot_per_symbol,
            )
            broker_sym = aliases.get(sym, sym)
            tf = "H1" if sym == "USA100" and weight > 0 else "D1"
            rows.append(
                {
                    "bar_date": signal_rec["bar_date"],
                    "symbol": sym,
                    "broker_symbol": broker_sym,
                    "target_lots": round(float(tgt_lots), 4),
                    "tf": tf,
                    "comment": f"{cfg.comment_prefix}_{signal_rec['bar_date']}",
                }
            )

    targets_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = targets_path.with_suffix(".csv.tmp")
    pd.DataFrame(rows).to_csv(tmp_path, index=False)
    tmp_path.replace(targets_path)

    return {
        "targets_path": str(targets_path),
        "bar_date": signal_rec["bar_date"],
        "strategy": signal_rec["strategy"],
        "news_blocked": signal_rec["news_blocked"],
        "active_targets": [r for r in rows if r["target_lots"] > 0],
    }


def _compute_risk_based_lots(
    risk_usd: float,
    sl_dist_px: float,
    symbol: str,
    specs: dict[str, float],
    prices: dict[str, float],
    max_lot: float,
) -> float:
    """Size position in lots so 1 SL hit equals approximately `risk_usd`."""
    px = prices.get(symbol, 0.0)
    if risk_usd <= 0.0 or sl_dist_px <= 0.0 or px <= 0.0:
        return 0.0
    usd_per_lot = _approx_usd_notional_per_lot(symbol, px, specs["contract_size"], prices)
    if usd_per_lot <= 0.0:
        return 0.0
    usd_per_px_per_lot = usd_per_lot / px
    raw_lots = risk_usd / (sl_dist_px * usd_per_px_per_lot)
    return _round_lot(
        raw_lots,
        specs["volume_step"],
        specs["volume_min"],
        specs["volume_max"],
        max_lot,
    )


def emit_port_std_targets_file(
    data_dir: Path = Path("data"),
    targets_path: Path | None = None,
    exec_cfg: DemoExecConfig | None = None,
    port_cfg: PortStdConfig | None = None,
    symbol_aliases: dict[str, str] | None = None,
    strategy: str = "port_std_only",
) -> dict[str, Any]:
    """Compute `Port_Std_Only` / `Port_Std_v2` sleeve targets and write atomic CSV."""
    cfg = exec_cfg or DemoExecConfig()
    p_cfg = port_cfg or PortStdConfig()
    signal_rec = generate_port_std_signals(
        data_dir=data_dir,
        cfg=p_cfg,
        write_ledger=False,
        strategy=strategy,
    )
    aliases = symbol_aliases if symbol_aliases is not None else dict(DEFAULT_SYMBOL_ALIASES)

    if targets_path is None:
        common = discover_mt5_common_dir()
        if common is None:
            raise FileNotFoundError("Could not discover MT5 FILE_COMMON directory.")
        targets_path = common / "market_behavior_lab" / "mbl_port_std_targets.csv"

    prices = {
        sym: float(px)
        for sym, px in signal_rec.get("latest_prices", {}).items()
        if px is not None
    }
    risk_usd = cfg.capital_usd * p_cfg.risk_per_trade_pct
    rows: list[dict[str, Any]] = []

    for slv in signal_rec["sleeves"]:
        sym = str(slv["symbol"])
        broker_sym = aliases.get(sym, sym)
        direction = int(slv["direction"])
        atr14 = slv.get("atr14")
        signed_lots = 0.0
        if slv["active"] and direction != 0 and atr14 is not None and float(atr14) > 0.0:
            specs = _load_symbol_lot_specs(data_dir, sym)
            sl_dist = float(slv["sl_atr_mult"]) * float(atr14)
            abs_lots = _compute_risk_based_lots(
                risk_usd=risk_usd,
                sl_dist_px=sl_dist,
                symbol=sym,
                specs=specs,
                prices=prices,
                max_lot=cfg.max_lot_per_symbol,
            )
            signed_lots = round(direction * abs_lots, 4)

        bar_tag = (slv.get("bar_time") or signal_rec["bar_date"]).replace(":", "").replace("+", "_")
        rows.append(
            {
                "bar_date": str(slv.get("bar_time") or signal_rec["bar_date"]),
                "symbol": sym,
                "broker_symbol": broker_sym,
                "target_lots": signed_lots,
                "tf": str(slv["tf"]),
                "comment": f"{p_cfg.comment_prefix}_{slv['sleeve']}_{bar_tag[:16]}",
                "sl_atr_mult": float(slv["sl_atr_mult"]),
                "tp_atr_mult": float(slv["tp_atr_mult"]),
                "be_trig_atr": float(slv["be_trig_atr"]),
                "be_lock_atr": float(slv["be_lock_atr"]),
                "trail_atr_mult": float(slv["trail_atr_mult"]),
                "max_hold_bars": int(slv["max_hold_bars"]),
                "sleeve": str(slv["sleeve"]),
                "entry_type": str(slv.get("entry_type", "MARKET")),
                "limit_offset_atr": float(slv.get("limit_offset_atr", 0.0)),
                "limit_expiry_bars": int(slv.get("limit_expiry_bars", 0)),
            }
        )

    targets_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = targets_path.with_suffix(".csv.tmp")
    pd.DataFrame(rows).to_csv(tmp_path, index=False)
    tmp_path.replace(targets_path)

    return {
        "targets_path": str(targets_path),
        "bar_date": signal_rec["bar_date"],
        "strategy": signal_rec["strategy"],
        "active_targets": [r for r in rows if r["target_lots"] != 0.0],
        "sleeves": signal_rec["sleeves"],
    }
