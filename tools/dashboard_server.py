#!/usr/bin/env python3
"""
Real-Time MT5 Dual-Model Trading Dashboard Server (FastAPI + WebSocket + SQLite).

Run:
  .venv/bin/python tools/dashboard_server.py
Then open:
  http://127.0.0.1:8787
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

import asyncio
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import mt5_mac as mt5
import numpy as np
import pandas as pd
import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from live_next_candle_mt5 import (
    MAGIC,
    TF_MAP,
    TRADE_ACTION_SLTP,
    calc_safe_lots,
    discover_universe,
    fetch_mt5_df,
    load_or_train_entry,
    load_or_train_om,
    normalize_price,
    patch_mt5_mac_wine,
    send_order_auto_fill,
)

from market_behavior_lab.dashboard_db import DashboardStore
from market_behavior_lab.next_candle import NextCandleEngine, NextCandlePrediction
from market_behavior_lab.order_management import (
    OrderManagementEngine,
    OrderPlan,
    compute_trailing_sl,
)

ROOT = Path(__file__).resolve().parents[1]
UI_PATH = ROOT / "tools" / "dashboard_ui.html"
DB_PATH = ROOT / "data" / "mbl_dashboard.db"


class LiveEngineState:
    def __init__(self) -> None:
        self.store = DashboardStore(DB_PATH)
        self.lock = threading.Lock()
        self.mt5_lock = threading.Lock()
        self.sym_map: dict[str, str] = {}
        self.ref_map: dict[str, str] = {}
        self.entry_engines: dict[str, NextCandleEngine] = {}
        self.om_engines: dict[str, OrderManagementEngine] = {}
        self.bars_cache: dict[str, pd.DataFrame] = {}
        self.preds_cache: dict[str, NextCandlePrediction] = {}
        self.plans_cache: dict[str, OrderPlan] = {}
        self.active_plans: dict[int, OrderPlan] = {}
        self.last_bar_traded: dict[str, pd.Timestamp] = {}
        self.modify_backoff: dict[int, float] = {}
        self.last_bars_refresh: float = 0.0
        self.snapshot: dict[str, Any] = {}
        self.stop_event = threading.Event()


STATE = LiveEngineState()


def _utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _refresh_bars_and_models(cfg: dict[str, Any]) -> None:
    tf_name = cfg["tf"]
    mt5_tf = TF_MAP[tf_name][0]
    min_conf = int(cfg.get("min_confidence", round(float(cfg["min_edge"]) * 200)))
    min_edge = min_conf / 200.0

    fresh_bars: dict[str, pd.DataFrame] = {}
    with STATE.mt5_lock:
        for sym, bsym in STATE.sym_map.items():
            try:
                fresh_bars[sym] = fetch_mt5_df(bsym, mt5_tf, n_bars=550)
            except Exception:
                continue
    STATE.bars_cache.update(fresh_bars)

    for sym, eng in STATE.entry_engines.items():
        other = STATE.ref_map[sym]
        if sym not in STATE.bars_cache or other not in STATE.bars_cache:
            continue
        df_s = STATE.bars_cache[sym].copy()
        df_o = STATE.bars_cache[other].copy()
        if len(df_s) < 420 or len(df_o) < 420:
            continue
        bsym = STATE.sym_map[sym]
        other_bsym = STATE.sym_map[other]
        with STATE.mt5_lock:
            info = mt5.symbol_info(bsym)
            tick = mt5.symbol_info_tick(bsym)
            other_tick = mt5.symbol_info_tick(other_bsym)
        if info is None:
            continue
        # Update active candle with latest live tick so confidence & ghost candle react in real time
        if tick is not None:
            px = float(tick.bid)
            df_s.iloc[-1, df_s.columns.get_loc("close")] = px
            df_s.iloc[-1, df_s.columns.get_loc("high")] = max(float(df_s["high"].iloc[-1]), px)
            df_s.iloc[-1, df_s.columns.get_loc("low")] = min(float(df_s["low"].iloc[-1]), px)
        if other_tick is not None:
            opx = float(other_tick.bid)
            df_o.iloc[-1, df_o.columns.get_loc("close")] = opx
            df_o.iloc[-1, df_o.columns.get_loc("high")] = max(float(df_o["high"].iloc[-1]), opx)
            df_o.iloc[-1, df_o.columns.get_loc("low")] = min(float(df_o["low"].iloc[-1]), opx)

        pred = eng.predict_latest(
            df_s,
            df_o,
            symbol=sym,
            timeframe=tf_name,
            point=float(info.point),
            min_edge=min_edge,
        )
        STATE.preds_cache[sym] = pred
        if pred.direction in ("UP", "DOWN"):
            STATE.plans_cache[sym] = STATE.om_engines[sym].predict_plan(
                df_s,
                df_o,
                symbol=sym,
                point=float(info.point),
                direction=pred.direction,
            )


def _bars_worker() -> None:
    while not STATE.stop_event.is_set():
        cfg = STATE.store.get_config()
        try:
            _refresh_bars_and_models(cfg)
        except Exception:
            pass
        time.sleep(2.0)


def _tick_worker() -> None:
    while not STATE.stop_event.is_set():
        cfg = STATE.store.get_config()

        with STATE.mt5_lock:
            acc = mt5.account_info()
            positions = mt5.positions_get() or ()

        rev_map = {bsym: sym for sym, bsym in STATE.sym_map.items()}
        owned_counts: dict[str, int] = {}
        pos_list: list[dict[str, Any]] = []

        # Per-tick Model 2 Break-Even & Trailing Stop management
        for pos in positions:
            if pos.magic != MAGIC:
                continue
            owned_counts[pos.symbol] = owned_counts.get(pos.symbol, 0) + 1
            pos_list.append(
                {
                    "ticket": pos.ticket,
                    "symbol": pos.symbol,
                    "type": "BUY" if pos.type == mt5.POSITION_TYPE_BUY else "SELL",
                    "volume": pos.volume,
                    "price_open": pos.price_open,
                    "sl": pos.sl,
                    "tp": pos.tp,
                    "profit": round(pos.profit, 2),
                }
            )
            sym = rev_map.get(pos.symbol)
            if sym and sym in STATE.bars_cache and STATE.ref_map[sym] in STATE.bars_cache:
                with STATE.mt5_lock:
                    info = mt5.symbol_info(pos.symbol)
                    tick = mt5.symbol_info_tick(pos.symbol)
                if info and tick:
                    is_buy = pos.type == mt5.POSITION_TYPE_BUY
                    plan = STATE.active_plans.get(pos.ticket)
                    if plan is None:
                        plan = STATE.om_engines[sym].predict_plan(
                            STATE.bars_cache[sym].iloc[:-1],
                            STATE.bars_cache[STATE.ref_map[sym]].iloc[:-1],
                            symbol=sym,
                            point=float(info.point),
                            direction="UP" if is_buy else "DOWN",
                        )
                        STATE.active_plans[pos.ticket] = plan
                    dfc = STATE.bars_cache[sym].iloc[:-1]
                    h, low_s = dfc["high"], dfc["low"]
                    pc = dfc["close"].shift(1)
                    tr = pd.concat([h - low_s, (h - pc).abs(), (low_s - pc).abs()], axis=1).max(
                        axis=1
                    )
                    atr = float(tr.rolling(14, min_periods=14).mean().iloc[-1])
                    new_sl = compute_trailing_sl(
                        is_buy,
                        pos.price_open,
                        pos.sl,
                        tick.bid,
                        tick.ask,
                        atr,
                        plan,
                        float(info.point),
                    )
                    if new_sl is not None and time.time() >= STATE.modify_backoff.get(
                        pos.ticket, 0.0
                    ):
                        norm_sl = normalize_price(new_sl, info.digits, info.tick_size)
                        with STATE.mt5_lock:
                            res = mt5.order_send(
                                {
                                    # NOTE: mt5_mac.TRADE_ACTION_SLTP (=2) is wrong; real MT5 = 6
                                    "action": TRADE_ACTION_SLTP,
                                    "position": pos.ticket,
                                    "symbol": pos.symbol,
                                    "sl": norm_sl,
                                    "tp": pos.tp,
                                }
                            )
                        if res.retcode == 10009:
                            STATE.modify_backoff.pop(pos.ticket, None)
                            STATE.store.log_event(
                                _utc_now(),
                                "modify_sl",
                                pos.symbol,
                                {"ticket": pos.ticket, "new_sl": norm_sl, "ret": res.retcode},
                            )
                        else:
                            # Back off 30s per ticket and log the failure only once per backoff
                            STATE.modify_backoff[pos.ticket] = time.time() + 30.0
                            STATE.store.log_event(
                                _utc_now(),
                                "modify_fail",
                                pos.symbol,
                                {
                                    "ticket": pos.ticket,
                                    "new_sl": norm_sl,
                                    "ret": res.retcode,
                                    "comment": getattr(res, "comment", ""),
                                },
                            )

        # Build live Market Watch ticks + live candle update
        # Use BTCUSD tick time as live server-clock reference (24/7) to detect closed markets
        ref_tick_time = 0
        btc_bsym = STATE.sym_map.get("BTCUSD")
        if btc_bsym:
            with STATE.mt5_lock:
                bt = mt5.symbol_info_tick(btc_bsym)
            if bt is not None:
                ref_tick_time = bt.time

        mw_rows: list[dict[str, Any]] = []
        for sym, bsym in STATE.sym_map.items():
            with STATE.mt5_lock:
                tick = mt5.symbol_info_tick(bsym)
                info = mt5.symbol_info(bsym)
            if tick is None or info is None:
                continue
            is_crypto = bsym.startswith("#")
            market_open = is_crypto or (ref_tick_time == 0 or abs(ref_tick_time - tick.time) <= 300)
            pred = STATE.preds_cache.get(sym)
            last_candle = None
            ghost_candle = None
            if sym in STATE.bars_cache and len(STATE.bars_cache[sym]) > 0:
                row = STATE.bars_cache[sym].iloc[-1]
                cur_px = tick.bid
                last_ts = int((row["dt"] - pd.Timestamp("1970-01-01", tz="UTC")).total_seconds())
                last_candle = {
                    "time": last_ts,
                    "open": float(row["open"]),
                    "high": max(float(row["high"]), cur_px),
                    "low": min(float(row["low"]), cur_px),
                    "close": float(cur_px),
                }
                if pred is not None:
                    tf_sec = {"M1": 60, "M5": 300, "M15": 900}[cfg["tf"]]
                    dfc_g = STATE.bars_cache[sym].iloc[:-1]
                    hg, lg = dfc_g["high"], dfc_g["low"]
                    pcg = dfc_g["close"].shift(1)
                    trg = pd.concat([hg - lg, (hg - pcg).abs(), (lg - pcg).abs()], axis=1).max(
                        axis=1
                    )
                    atrg = float(trg.rolling(14, min_periods=14).mean().iloc[-1])
                    if np.isfinite(atrg) and atrg > 0:
                        sign = 1.0 if pred.prob_up >= 0.5 else -1.0
                        body = atrg * (0.25 + 0.65 * pred.confidence)
                        g_open = float(cur_px)
                        g_close = g_open + sign * body
                        g_hi = max(g_open, g_close) + 0.25 * atrg
                        g_lo = min(g_open, g_close) - 0.25 * atrg
                        ghost_candle = {
                            "time": last_ts + tf_sec,
                            "open": round(g_open, info.digits),
                            "high": round(g_hi, info.digits),
                            "low": round(g_lo, info.digits),
                            "close": round(g_close, info.digits),
                            "conf": pred.confidence,
                            "is_up": sign > 0,
                        }
            mw_rows.append(
                {
                    "symbol": sym,
                    "broker_symbol": bsym,
                    "category": (
                        "CRYPTO" if is_crypto else ("METAL" if sym == "XAUUSD" else "FOREX")
                    ),
                    "market_open": market_open,
                    "bid": round(tick.bid, info.digits),
                    "ask": round(tick.ask, info.digits),
                    "spr": info.spread,
                    "direction": pred.direction if pred else "NEUTRAL",
                    "prob_up": pred.prob_up if pred else 0.5,
                    "prob_dn": pred.prob_down if pred else 0.5,
                    "conf": pred.confidence if pred else 0.0,
                    "prob_lgb": pred.prob_lgb if pred else 0.5,
                    "prob_xgb": pred.prob_xgb if pred else 0.5,
                    "prob_dl": pred.prob_dl if pred else 0.5,
                    "last_candle": last_candle,
                    "ghost_candle": ghost_candle,
                }
            )

        # Sort OPEN markets first, then by highest confidence
        mw_rows.sort(key=lambda r: (r["market_open"], r["conf"]), reverse=True)

        # Auto-trade entries on closed bar signals (only OPEN markets)
        max_per_sym = int(cfg.get("max_per_symbol", 1))
        if cfg["auto_trade_enabled"] and len(pos_list) < int(cfg["max_positions"]):
            for r in mw_rows:
                if len(pos_list) >= int(cfg["max_positions"]):
                    break
                if not r["market_open"]:
                    continue
                sym = r["symbol"]
                bsym = r["broker_symbol"]
                if (
                    r["direction"] == "NEUTRAL"
                    or owned_counts.get(bsym, 0) >= max_per_sym
                    or sym not in STATE.bars_cache
                ):
                    continue
                dfc = STATE.bars_cache[sym].iloc[:-1]
                bar_ts = dfc["dt"].iloc[-1]
                if STATE.last_bar_traded.get(sym) == bar_ts:
                    continue
                spread_mult = float(cfg["spread_mult"])
                med_spr = float(dfc["spread"].iloc[-500:].median())
                if spread_mult > 0 and med_spr > 0 and float(r["spr"]) > spread_mult * med_spr:
                    STATE.store.log_event(
                        _utc_now(),
                        "skip_spread",
                        bsym,
                        {"spr": r["spr"], "med": round(med_spr, 1)},
                    )
                    STATE.last_bar_traded[sym] = bar_ts
                    continue

                with STATE.mt5_lock:
                    info = mt5.symbol_info(bsym)
                    tick = mt5.symbol_info_tick(bsym)
                if info is None or tick is None:
                    continue
                h, low_s = dfc["high"], dfc["low"]
                pc = dfc["close"].shift(1)
                tr = pd.concat([h - low_s, (h - pc).abs(), (low_s - pc).abs()], axis=1).max(axis=1)
                atr = float(tr.rolling(14, min_periods=14).mean().iloc[-1])
                if not np.isfinite(atr) or atr <= 0:
                    continue

                plan = STATE.plans_cache.get(sym) or STATE.om_engines[sym].predict_plan(
                    dfc,
                    STATE.bars_cache[STATE.ref_map[sym]].iloc[:-1],
                    symbol=sym,
                    point=float(info.point),
                    direction=r["direction"],
                )
                is_buy = r["direction"] == "UP"
                entry_px = tick.ask if is_buy else tick.bid
                stops_lvl = getattr(info, "stops_level", 0) or 0
                min_stop = max(
                    float(stops_lvl) * float(info.point) * 1.2,
                    2.0 * float(info.spread) * float(info.point),
                )
                sl_dist = max(plan.sl_atr_mult * atr, min_stop)
                tp_dist = max(plan.tp_atr_mult * atr, min_stop * 1.5)
                sl_px = normalize_price(
                    entry_px - sl_dist if is_buy else entry_px + sl_dist,
                    info.digits,
                    info.tick_size or info.point,
                )
                tp_px = normalize_price(
                    entry_px + tp_dist if is_buy else entry_px - tp_dist,
                    info.digits,
                    info.tick_size or info.point,
                )
                with STATE.mt5_lock:
                    lots = calc_safe_lots(
                        bsym, sl_dist, float(cfg["risk_pct"]), float(cfg["max_lots"])
                    )
                    res = send_order_auto_fill(
                        {
                            "action": mt5.TRADE_ACTION_DEAL,
                            "symbol": bsym,
                            "volume": lots,
                            "type": mt5.ORDER_TYPE_BUY if is_buy else mt5.ORDER_TYPE_SELL,
                            "price": entry_px,
                            "sl": sl_px,
                            "tp": tp_px,
                            "deviation": 30,
                            "magic": MAGIC,
                            "comment": f"MBL_UI_{cfg['tf']}",
                            "type_time": mt5.ORDER_TIME_GTC,
                        },
                        getattr(info, "filling_mode", 0),
                    )
                STATE.last_bar_traded[sym] = bar_ts
                STATE.store.log_event(
                    _utc_now(),
                    "entry",
                    bsym,
                    {
                        "dir": r["direction"],
                        "lots": lots,
                        "sl": sl_px,
                        "tp": tp_px,
                        "ret": res.retcode,
                    },
                )
                if res.retcode == 10009:
                    owned_counts[bsym] = owned_counts.get(bsym, 0) + 1

        floating_pnl = sum(float(p["profit"]) for p in pos_list)
        realized_pnl = 0.0
        try:
            now_sec = int(time.time())
            with STATE.mt5_lock:
                deals = mt5.history_deals_get(now_sec - 7 * 86400, now_sec + 86400) or ()
            for d in deals:
                if getattr(d, "magic", 0) == MAGIC and getattr(d, "entry", 0) == 1:
                    realized_pnl += (
                        float(getattr(d, "profit", 0.0) or 0.0)
                        + float(getattr(d, "swap", 0.0) or 0.0)
                        + float(getattr(d, "commission", 0.0) or 0.0)
                    )
        except Exception:
            pass

        with STATE.lock:
            STATE.snapshot = {
                "account": {
                    "login": acc.login if acc else 0,
                    "balance": acc.balance if acc else 0.0,
                    "equity": acc.equity if acc else 0.0,
                    "floating_pnl": round(floating_pnl, 2),
                    "realized_pnl": round(realized_pnl, 2),
                    "currency": acc.currency if acc else "IDR",
                },
                "config": cfg,
                "market_watch": mw_rows,
                "positions": pos_list,
                "events": STATE.store.recent_events(30),
            }
        time.sleep(max(0.2, int(cfg["tick_poll_ms"]) / 1000.0))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    patch_mt5_mac_wine()
    if not mt5.initialize(path=r"C:\Program Files\MetaTrader 5\terminal64.exe"):
        raise RuntimeError(f"mt5.initialize() failed: {mt5.last_error()}")
    acc = mt5.account_info()
    if acc is None or acc.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
        mt5.shutdown()
        raise RuntimeError("SAFETY ABORT: Hanya diizinkan untuk akun DEMO.")

    cfg = STATE.store.get_config()
    STATE.sym_map = discover_universe(include_exotics=False)
    for sym, bsym in STATE.sym_map.items():
        if sym == "XAUUSD":
            other = "BTCUSD" if "BTCUSD" in STATE.sym_map else "EURUSD"
        elif sym == "BTCUSD":
            other = "XAUUSD" if "XAUUSD" in STATE.sym_map else "EURUSD"
        elif bsym.startswith("#"):
            other = "BTCUSD" if "BTCUSD" in STATE.sym_map else "XAUUSD"
        elif sym == "EURUSD":
            other = "XAUUSD" if "XAUUSD" in STATE.sym_map else "GBPUSD"
        else:
            other = "EURUSD" if "EURUSD" in STATE.sym_map else "XAUUSD"
        STATE.ref_map[sym] = other
        STATE.entry_engines[sym] = load_or_train_entry(
            sym, bsym, other, STATE.sym_map[other], cfg["tf"]
        )
        STATE.om_engines[sym] = load_or_train_om(sym, bsym, other, STATE.sym_map[other], cfg["tf"])

    t_bars = threading.Thread(target=_bars_worker, daemon=True)
    t_tick = threading.Thread(target=_tick_worker, daemon=True)
    t_bars.start()
    t_tick.start()
    try:
        yield
    finally:
        STATE.stop_event.set()
        t_bars.join(timeout=2.0)
        t_tick.join(timeout=2.0)
        mt5.shutdown()


app = FastAPI(title="MBL Dual-Model MT5 Dashboard", lifespan=lifespan)


@app.get("/", response_class=HTMLResponse)
def get_ui() -> str:
    return UI_PATH.read_text(encoding="utf-8")


@app.get("/api/config")
def get_config() -> dict[str, Any]:
    return STATE.store.get_config()


@app.post("/api/config")
def update_config(payload: dict[str, Any]) -> dict[str, Any]:
    return STATE.store.update_config(payload)


@app.get("/api/chart/{symbol}")
def get_chart(symbol: str) -> dict[str, Any]:
    if symbol not in STATE.bars_cache:
        raise HTTPException(status_code=404, detail="Symbol bars not ready")
    df = STATE.bars_cache[symbol].copy()
    bsym = STATE.sym_map[symbol]
    with STATE.mt5_lock:
        info = mt5.symbol_info(bsym)
    digits = info.digits if info else 5

    c = df["close"]
    ema9 = c.ewm(span=9, adjust=False).mean()
    ema21 = c.ewm(span=21, adjust=False).mean()
    ema84 = c.ewm(span=84, adjust=False).mean()
    don_hi = df["high"].rolling(20, min_periods=20).max()
    don_lo = df["low"].rolling(20, min_periods=20).min()

    tail = df.iloc[-220:]
    epoch = pd.Timestamp("1970-01-01", tz="UTC")
    ts_list = (tail["dt"] - epoch).dt.total_seconds().astype(int).tolist()

    def _line(s: pd.Series) -> list[dict[str, Any]]:
        vals = s.iloc[-220:].tolist()
        return [
            {"time": t, "value": float(v)}
            for t, v in zip(ts_list, vals, strict=False)
            if np.isfinite(v)
        ]

    candles = [
        {
            "time": t,
            "open": float(r["open"]),
            "high": float(r["high"]),
            "low": float(r["low"]),
            "close": float(r["close"]),
        }
        for t, (_, r) in zip(ts_list, tail.iterrows(), strict=False)
    ]

    om_lines = []
    plan_text = "OM: -"
    h, low_s = df["high"], df["low"]
    pc = df["close"].shift(1)
    tr = pd.concat([h - low_s, (h - pc).abs(), (low_s - pc).abs()], axis=1).max(axis=1)
    atr = float(tr.rolling(14, min_periods=14).mean().iloc[-1])

    with STATE.mt5_lock:
        sym_positions = [
            p for p in (mt5.positions_get(bsym) or ()) if getattr(p, "magic", 0) == MAGIC
        ]

    if sym_positions:
        pos0 = sym_positions[0]
        is_buy = pos0.type == mt5.POSITION_TYPE_BUY
        pos_plan = STATE.active_plans.get(pos0.ticket) or STATE.plans_cache.get(symbol)
        be_trig = pos_plan.be_trigger_atr if pos_plan else 1.5
        be_px = pos0.price_open + be_trig * atr if is_buy else pos0.price_open - be_trig * atr
        om_lines.append(
            {
                "price": round(pos0.price_open, digits),
                "color": "#38bdf8",
                "dashed": True,
                "title": f"Pos Entry ({'BUY' if is_buy else 'SELL'})",
            }
        )
        if pos0.sl > 0:
            om_lines.append(
                {
                    "price": round(pos0.sl, digits),
                    "color": "#ef4444",
                    "dashed": False,
                    "title": "Pos SL",
                }
            )
        if pos0.tp > 0:
            om_lines.append(
                {
                    "price": round(pos0.tp, digits),
                    "color": "#10b981",
                    "dashed": False,
                    "title": "Pos TP",
                }
            )
        om_lines.append(
            {
                "price": round(be_px, digits),
                "color": "#f59e0b",
                "dashed": True,
                "title": f"BE Trigger ({be_trig}x)",
            }
        )
        if pos_plan:
            plan_text = (
                f"OM: SL={pos_plan.sl_atr_mult}x TP={pos_plan.tp_atr_mult}x "
                f"BE@{pos_plan.be_trigger_atr}x Trail={pos_plan.trail_atr_mult}x"
            )
    else:
        plan = STATE.plans_cache.get(symbol)
        if plan is not None and np.isfinite(atr) and atr > 0:
            px = float(df["close"].iloc[-1])
            pred = STATE.preds_cache.get(symbol)
            is_buy = (pred.prob_up >= 0.5) if pred else True
            sl_px = px - plan.sl_atr_mult * atr if is_buy else px + plan.sl_atr_mult * atr
            tp_px = px + plan.tp_atr_mult * atr if is_buy else px - plan.tp_atr_mult * atr
            be_px = px + plan.be_trigger_atr * atr if is_buy else px - plan.be_trigger_atr * atr
            om_lines = [
                {
                    "price": round(sl_px, digits),
                    "color": "#ef4444",
                    "dashed": False,
                    "title": f"Model2 SL ({plan.sl_atr_mult}x)",
                },
                {
                    "price": round(tp_px, digits),
                    "color": "#10b981",
                    "dashed": False,
                    "title": f"Model2 TP ({plan.tp_atr_mult}x)",
                },
                {
                    "price": round(be_px, digits),
                    "color": "#f59e0b",
                    "dashed": True,
                    "title": f"BE Trigger ({plan.be_trigger_atr}x)",
                },
            ]
            plan_text = (
                f"OM: SL={plan.sl_atr_mult}x TP={plan.tp_atr_mult}x "
                f"BE@{plan.be_trigger_atr}x Trail={plan.trail_atr_mult}x"
            )

    return {
        "symbol": symbol,
        "digits": digits,
        "candles": candles,
        "ema9": _line(ema9),
        "ema21": _line(ema21),
        "ema84": _line(ema84),
        "don_hi": _line(don_hi),
        "don_lo": _line(don_lo),
        "om_lines": om_lines,
        "plan_text": plan_text,
    }


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    try:
        while True:
            with STATE.lock:
                snap = dict(STATE.snapshot)
            if snap:
                await ws.send_json(snap)
            cfg = STATE.store.get_config()
            await asyncio.sleep(max(0.25, int(cfg["tick_poll_ms"]) / 1000.0))
    except WebSocketDisconnect:
        return


def main() -> None:
    uvicorn.run(app, host="127.0.0.1", port=8787, log_level="warning")


if __name__ == "__main__":
    main()
