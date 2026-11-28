#!/usr/bin/env python3
"""
Dual-Model Auto-Trade + Order Management Runner via mt5-mac (Demo-Only).

Separated ML/DL Architecture:
  - Model 1 (Entry): `NextCandleEngine` (LightGBM + XGBoost + PyTorch TCN-BiGRU)
      -> predicts next-candle direction & confidence.
  - Model 2 (Order Management): `OrderManagementEngine` (LightGBM + PyTorch Residual MLP)
      -> predicts forward MAE/MFE to set dynamic SL, TP, Break-Even, and Trailing Stop.

Run:
  .venv/bin/python tools/live_next_candle_mt5.py
"""

from __future__ import annotations

import os

# Prevent macOS ARM64 dual-libomp segfault between PyTorch, LightGBM, and XGBoost
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

import argparse
import json
import math
import pickle
import time
from pathlib import Path

import mt5_mac as mt5
import mt5_mac.backend as _mt5_backend
import mt5_mac.bootstrap as _mt5_bootstrap
import numpy as np
import pandas as pd
import polars as pl
import torch

from market_behavior_lab.next_candle import (
    MultiScaleTCNBiGRU,
    NextCandleEngine,
    build_next_candle_features,
    get_device,
)
from market_behavior_lab.order_management import (
    ExcursionMLP,
    OrderManagementEngine,
    OrderPlan,
    compute_trailing_sl,
)

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
ENTRY_CACHE_DIR = ROOT / "models" / "next_candle_live"
OM_CACHE_DIR = ROOT / "models" / "order_mgmt_live"
TRADE_LOG_PATH = DATA_DIR / "mt5_mac_autotrade.jsonl"

MAGIC = 99005
# mt5_mac.TRADE_ACTION_SLTP is 2 (wrong). Real MetaTrader5 value is 6 -> retcode 10013 otherwise.
TRADE_ACTION_SLTP = 6
G8_CURRENCIES = {"EUR", "GBP", "USD", "JPY", "CHF", "CAD", "AUD", "NZD"}

TF_MAP = {
    "M1": (mt5.TIMEFRAME_M1, None),
    "M5": (mt5.TIMEFRAME_M5, "5m"),
    "M15": (mt5.TIMEFRAME_M15, "15m"),
}


def patch_mt5_mac_wine() -> None:
    if not os.path.exists(_mt5_backend.WINE_BIN):
        alt = "/Applications/MetaTrader 5.app/Contents/SharedSupport/wine/bin/wine"
        if os.path.exists(alt):
            _mt5_backend.WINE_BIN = alt
            _mt5_bootstrap.WINE_BIN = alt


def resolve_symbol(candidates: list[str]) -> str | None:
    for sym in candidates:
        info = mt5.symbol_info(sym)
        if info is not None and mt5.symbol_select(sym, True):
            return sym
    return None


def discover_universe(include_exotics: bool = False) -> dict[str, str]:
    sym_map: dict[str, str] = {}
    xau = resolve_symbol(["XAUUSD", "XAUUSDm", "GOLD"])
    if xau:
        sym_map["XAUUSD"] = xau
    btc = resolve_symbol(["#BTCUSD", "BTCUSD", "BTCUSDm"])
    if btc:
        sym_map["BTCUSD"] = btc

    all_syms = mt5.symbols_get() or ()
    for s in all_syms:
        if "Crypto\\Major" in s.path and s.name.endswith("USD"):
            canon = s.name.lstrip("#")
            if mt5.symbol_select(s.name, True):
                sym_map[canon] = s.name
            continue
        if "Forex" not in s.path:
            continue
        name = s.name
        is_g8 = len(name) >= 6 and name[:3] in G8_CURRENCIES and name[3:6] in G8_CURRENCIES
        if not include_exotics and not is_g8:
            continue
        if mt5.symbol_select(name, True):
            sym_map[name] = name
    return sym_map


def fetch_mt5_df(broker_sym: str, mt5_tf: int, n_bars: int = 800) -> pd.DataFrame:
    rates = mt5.copy_rates_from_pos(broker_sym, mt5_tf, 0, n_bars)
    if rates is None or len(rates) == 0:
        raise RuntimeError(f"copy_rates_from_pos failed for {broker_sym}")
    df = pd.DataFrame(rates)
    df["dt"] = pd.to_datetime(df["time"], unit="s", utc=True)
    cols = ["dt", "open", "high", "low", "close", "tick_volume", "spread"]
    return df[cols].sort_values("dt").reset_index(drop=True)


def _load_csv_tf(symbol: str, rule: str | None) -> pd.DataFrame:
    df_p = (
        pl.read_csv(DATA_DIR / f"{symbol}_M1.csv")
        .with_columns(pl.from_epoch("time", time_unit="s").dt.replace_time_zone("UTC").alias("dt"))
        .sort("dt")
    )
    if rule is None:
        out = df_p.to_pandas()
    else:
        out = (
            df_p.group_by_dynamic("dt", every=rule, closed="left", label="left")
            .agg(
                [
                    pl.col("open").first(),
                    pl.col("high").max(),
                    pl.col("low").min(),
                    pl.col("close").last(),
                    pl.col("tick_volume").sum(),
                    pl.col("spread").median(),
                ]
            )
            .sort("dt")
            .to_pandas()
        )
    out["dt"] = pd.to_datetime(out["dt"], utc=True)
    return out.reset_index(drop=True)


def _load_training_pair(
    symbol: str,
    broker_sym: str,
    other_sym: str,
    other_broker_sym: str,
    tf_name: str,
) -> tuple[pd.DataFrame, pd.DataFrame, float]:
    mt5_tf, rule = TF_MAP[tf_name]
    if (DATA_DIR / f"{symbol}_M1.csv").exists() and (DATA_DIR / f"{other_sym}_M1.csv").exists():
        df = _load_csv_tf(symbol, rule)
        other_df = _load_csv_tf(other_sym, rule)
        spec_df = pd.read_csv(DATA_DIR / f"{symbol}_spec.csv")
        point = float(dict(zip(spec_df["key"], spec_df["value"], strict=False))["point"])
    else:
        df = fetch_mt5_df(broker_sym, mt5_tf, n_bars=30_000)
        other_df = fetch_mt5_df(other_broker_sym, mt5_tf, n_bars=30_000)
        info = mt5.symbol_info(broker_sym)
        point = float(info.point) if info else 0.00001
    return df, other_df, point


def load_or_train_entry(
    symbol: str,
    broker_sym: str,
    other_sym: str,
    other_broker_sym: str,
    tf_name: str,
) -> NextCandleEngine:
    ENTRY_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    meta_path = ENTRY_CACHE_DIR / f"{symbol}_{tf_name}_meta.pkl"
    dl_path = ENTRY_CACHE_DIR / f"{symbol}_{tf_name}_dl.pt"
    device = get_device()

    if meta_path.exists() and dl_path.exists():
        with meta_path.open("rb") as fh:
            meta = pickle.load(fh)
        eng = NextCandleEngine(seq_len=meta["seq_len"], device=device)
        eng.scaler = meta["scaler"]
        eng.lgbm = meta["lgbm"]
        eng.xgb_clf = meta["xgb_clf"]
        eng.feature_cols = meta["feature_cols"]
        model = MultiScaleTCNBiGRU(len(eng.feature_cols), hidden_dim=64, dropout=0.25).to(device)
        model.load_state_dict(torch.load(dl_path, map_location=device, weights_only=True))
        model.eval()
        eng.dl_model = model
        return eng

    print(f"[entry] Training {symbol} ({broker_sym}) {tf_name} on {device}...")
    df, other_df, point = _load_training_pair(
        symbol, broker_sym, other_sym, other_broker_sym, tf_name
    )
    feat_df, feat_cols = build_next_candle_features(df, other_df, point, symbol)
    raw_arr = feat_df[feat_cols].to_numpy(dtype=np.float32)
    X_clean = np.nan_to_num(raw_arr, nan=0.0, posinf=0.0, neginf=0.0)
    y_up = (df["close"].shift(-1) > df["open"].shift(-1)).astype(np.float32).to_numpy()

    valid = np.all(np.isfinite(raw_arr), axis=1)
    valid[:400] = False
    valid[-2:] = False
    idx_all = np.where(valid)[0]
    if len(idx_all) > 150_000:
        idx_all = idx_all[-150_000:]
    split = int(len(idx_all) * 0.85)
    tr_idx, va_idx = idx_all[:split], idx_all[split:]

    eng = NextCandleEngine(seq_len=48, device=device)
    metrics = eng.fit(X_clean, y_up, tr_idx, va_idx, feat_cols, epochs=8, batch_size=1024)
    print(f"[entry] {symbol} {tf_name} val_auc_ens={metrics['val_auc_ens']:.4f}")

    with meta_path.open("wb") as fh:
        pickle.dump(
            {
                "seq_len": eng.seq_len,
                "scaler": eng.scaler,
                "lgbm": eng.lgbm,
                "xgb_clf": eng.xgb_clf,
                "feature_cols": eng.feature_cols,
            },
            fh,
        )
    assert eng.dl_model is not None
    torch.save(eng.dl_model.state_dict(), dl_path)
    return eng


def load_or_train_om(
    symbol: str,
    broker_sym: str,
    other_sym: str,
    other_broker_sym: str,
    tf_name: str,
) -> OrderManagementEngine:
    OM_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    meta_path = OM_CACHE_DIR / f"{symbol}_{tf_name}_om.pkl"
    dl_l_path = OM_CACHE_DIR / f"{symbol}_{tf_name}_om_l.pt"
    dl_s_path = OM_CACHE_DIR / f"{symbol}_{tf_name}_om_s.pt"
    device = get_device()

    if meta_path.exists() and dl_l_path.exists() and dl_s_path.exists():
        with meta_path.open("rb") as fh:
            meta = pickle.load(fh)
        om = OrderManagementEngine(device=device)
        om.scaler = meta["scaler"]
        om.lgb_mae_l = meta["lgb_mae_l"]
        om.lgb_mfe_l = meta["lgb_mfe_l"]
        om.lgb_mae_s = meta["lgb_mae_s"]
        om.lgb_mfe_s = meta["lgb_mfe_s"]
        om.feature_cols = meta["feature_cols"]
        n_f = len(om.feature_cols)
        dl_l = ExcursionMLP(n_f, hidden=128, dropout=0.2).to(device)
        dl_l.load_state_dict(torch.load(dl_l_path, map_location=device, weights_only=True))
        dl_l.eval()
        dl_s = ExcursionMLP(n_f, hidden=128, dropout=0.2).to(device)
        dl_s.load_state_dict(torch.load(dl_s_path, map_location=device, weights_only=True))
        dl_s.eval()
        om.dl_long = dl_l
        om.dl_short = dl_s
        return om

    print(f"[order-mgmt] Training {symbol} ({broker_sym}) {tf_name} on {device}...")
    df, other_df, point = _load_training_pair(
        symbol, broker_sym, other_sym, other_broker_sym, tf_name
    )
    om = OrderManagementEngine(device=device)
    om.fit(df, other_df, point=point, symbol=symbol, horizon=16, epochs=10)

    with meta_path.open("wb") as fh:
        pickle.dump(
            {
                "scaler": om.scaler,
                "lgb_mae_l": om.lgb_mae_l,
                "lgb_mfe_l": om.lgb_mfe_l,
                "lgb_mae_s": om.lgb_mae_s,
                "lgb_mfe_s": om.lgb_mfe_s,
                "feature_cols": om.feature_cols,
            },
            fh,
        )
    assert om.dl_long is not None and om.dl_short is not None
    torch.save(om.dl_long.state_dict(), dl_l_path)
    torch.save(om.dl_short.state_dict(), dl_s_path)
    return om


def normalize_price(price: float, digits: int, tick_size: float | None) -> float:
    if tick_size is not None and tick_size > 0:
        return round(round(price / tick_size) * tick_size, digits)
    return round(price, digits)


def calc_safe_lots(
    broker_sym: str,
    sl_dist: float,
    risk_pct: float,
    max_lots: float,
) -> float:
    acc = mt5.account_info()
    info = mt5.symbol_info(broker_sym)
    if acc is None or info is None:
        return 0.01
    vmin = info.volume_min if (info.volume_min or 0) > 0 else 0.01
    vmax = min(info.volume_max if (info.volume_max or 0) > 0 else max_lots, max_lots)
    step = info.volume_step if (info.volume_step or 0) > 0 else 0.01
    tick_val = info.tick_value or 0.0
    tick_size = info.tick_size or info.point or 0.0
    if acc.equity <= 0 or sl_dist <= 0 or tick_val <= 0 or tick_size <= 0:
        return vmin

    # Guard against unconverted IDR tick_value
    if acc.currency == "IDR" and tick_val < 1.0:
        return vmin

    ticks = sl_dist / tick_size
    loss_1lot = ticks * tick_val
    if loss_1lot <= 0:
        return vmin
    raw_lots = (acc.equity * (risk_pct / 100.0)) / loss_1lot
    lots = math.floor(raw_lots / step) * step
    return round(max(vmin, min(vmax, lots)), 2)


def send_order_auto_fill(req: dict, filling_mode: int | None) -> mt5.MqlTradeResult:
    """Send market order choosing valid filling mode from symbol_info.filling_mode."""
    fm = filling_mode or 0
    order = []
    if fm & 1:
        order.append(mt5.ORDER_FILLING_FOK)
    if fm & 2:
        order.append(mt5.ORDER_FILLING_IOC)
    for fallback in (mt5.ORDER_FILLING_FOK, mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_RETURN):
        if fallback not in order:
            order.append(fallback)
    res = None
    for fill_type in order:
        r_try = dict(req)
        r_try["type_filling"] = fill_type
        res = mt5.order_send(r_try)
        if res is not None and res.retcode != 10030:
            return res
    assert res is not None
    return res


def log_trade_event(event: dict) -> None:
    TRADE_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with TRADE_LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event) + "\n")


def manage_open_positions(
    dfs: dict[str, pd.DataFrame],
    sym_map: dict[str, str],
    active_plans: dict[int, OrderPlan],
    om_engines: dict[str, OrderManagementEngine],
    ref_map: dict[str, str],
) -> tuple[int, set[str]]:
    """Run Model 2 (BE + Trailing Stop) on all MAGIC=99005 open positions."""
    positions = mt5.positions_get() or ()
    rev_map = {bsym: sym for sym, bsym in sym_map.items()}
    owned_syms: set[str] = set()
    owned_count = 0

    for pos in positions:
        if pos.magic != MAGIC:
            continue
        owned_count += 1
        owned_syms.add(pos.symbol)
        sym = rev_map.get(pos.symbol)
        if sym is None or sym not in dfs or ref_map[sym] not in dfs:
            continue

        info = mt5.symbol_info(pos.symbol)
        tick = mt5.symbol_info_tick(pos.symbol)
        if info is None or tick is None:
            continue

        is_buy = pos.type == mt5.POSITION_TYPE_BUY
        direction = "UP" if is_buy else "DOWN"
        plan = active_plans.get(pos.ticket)
        if plan is None:
            plan = om_engines[sym].predict_plan(
                dfs[sym].iloc[:-1],
                dfs[ref_map[sym]].iloc[:-1],
                symbol=sym,
                point=float(info.point),
                direction=direction,
            )
            active_plans[pos.ticket] = plan

        df_closed = dfs[sym].iloc[:-1]
        h = df_closed["high"]
        low_s = df_closed["low"]
        prev_c = df_closed["close"].shift(1)
        tr = pd.concat([h - low_s, (h - prev_c).abs(), (low_s - prev_c).abs()], axis=1).max(axis=1)
        atr = float(tr.rolling(14, min_periods=14).mean().iloc[-1])

        new_sl = compute_trailing_sl(
            is_buy=is_buy,
            entry_price=pos.price_open,
            cur_sl=pos.sl,
            bid=tick.bid,
            ask=tick.ask,
            atr=atr,
            plan=plan,
            point=float(info.point),
        )
        if new_sl is not None:
            norm_sl = normalize_price(new_sl, info.digits, info.tick_size)
            req = {
                "action": TRADE_ACTION_SLTP,
                "position": pos.ticket,
                "symbol": pos.symbol,
                "sl": norm_sl,
                "tp": pos.tp,
            }
            res = send_order_auto_fill(req, getattr(info, "filling_mode", 0))
            print(
                f"  [OM-TRAIL] {pos.symbol} ticket={pos.ticket} SL {pos.sl:.5f} -> {norm_sl:.5f} "
                f"ret={res.retcode}"
            )
            log_trade_event(
                {
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "event": "modify_sl",
                    "symbol": pos.symbol,
                    "ticket": pos.ticket,
                    "new_sl": norm_sl,
                    "retcode": res.retcode,
                }
            )
    return owned_count, owned_syms


def cycle_once(
    entry_engines: dict[str, NextCandleEngine],
    om_engines: dict[str, OrderManagementEngine],
    sym_map: dict[str, str],
    ref_map: dict[str, str],
    last_bar_traded: dict[str, pd.Timestamp],
    active_plans: dict[int, OrderPlan],
    tf_name: str,
    min_edge: float,
    risk_pct: float,
    max_lots: float,
    max_positions: int,
    dry_run: bool,
) -> None:
    mt5_tf = TF_MAP[tf_name][0]
    dfs: dict[str, pd.DataFrame] = {}
    for sym, bsym in sym_map.items():
        try:
            dfs[sym] = fetch_mt5_df(bsym, mt5_tf, n_bars=600)
        except Exception:
            continue

    owned_count, owned_syms = manage_open_positions(dfs, sym_map, active_plans, om_engines, ref_map)

    preds = []
    for sym, eng in entry_engines.items():
        other = ref_map[sym]
        if sym not in dfs or other not in dfs or len(dfs[sym]) < 450:
            continue
        bsym = sym_map[sym]
        info = mt5.symbol_info(bsym)
        if info is None:
            continue
        df_closed = dfs[sym].iloc[:-1]
        other_closed = dfs[other].iloc[:-1]
        p = eng.predict_latest(
            df_closed,
            other_closed,
            symbol=sym,
            timeframe=tf_name,
            point=float(info.point),
            min_edge=min_edge,
        )
        preds.append((bsym, df_closed, other_closed, info, p))

    preds.sort(key=lambda item: item[4].confidence, reverse=True)
    ts = time.strftime("%H:%M:%S")
    print(f"\n--- Live Dual-Model [{tf_name}] @ {ts} | Open={owned_count}/{max_positions} ---")
    for bsym, _, _, _, p in preds[:10]:
        print(
            f"  {p.symbol:7s} ({bsym:7s}) | dir={p.direction:7s} | "
            f"P(UP)={p.prob_up:.3f} P(DN)={p.prob_down:.3f} conf={p.confidence:.3f}"
        )

    if dry_run or owned_count >= max_positions:
        return

    for bsym, df_closed, other_closed, info, p in preds:
        if owned_count >= max_positions:
            break
        if p.direction == "NEUTRAL" or bsym in owned_syms:
            continue
        bar_ts = df_closed["dt"].iloc[-1]
        if last_bar_traded.get(p.symbol) == bar_ts:
            continue

        # Spread gate check
        med_spr = float(df_closed["spread"].iloc[-500:].median())
        if med_spr > 0 and float(info.spread) > 1.25 * med_spr:
            print(f"  [SKIP] {bsym} ({p.direction}) spread={info.spread} > 1.25x med={med_spr:.1f}")
            last_bar_traded[p.symbol] = bar_ts
            continue

        tick = mt5.symbol_info_tick(bsym)
        if tick is None:
            continue

        h = df_closed["high"]
        low_s = df_closed["low"]
        prev_c = df_closed["close"].shift(1)
        tr = pd.concat([h - low_s, (h - prev_c).abs(), (low_s - prev_c).abs()], axis=1).max(axis=1)
        atr = float(tr.rolling(14, min_periods=14).mean().iloc[-1])
        if not np.isfinite(atr) or atr <= 0:
            continue

        # Model 2 determines SL, TP, BE, Trail independently from Model 1
        plan = om_engines[p.symbol].predict_plan(
            df_closed, other_closed, symbol=p.symbol, point=float(info.point), direction=p.direction
        )
        is_buy = p.direction == "UP"
        entry_px = tick.ask if is_buy else tick.bid
        sl_dist = plan.sl_atr_mult * atr
        tp_dist = plan.tp_atr_mult * atr
        sl_px = normalize_price(
            entry_px - sl_dist if is_buy else entry_px + sl_dist,
            info.digits,
            info.tick_size,
        )
        tp_px = normalize_price(
            entry_px + tp_dist if is_buy else entry_px - tp_dist,
            info.digits,
            info.tick_size,
        )
        lots = calc_safe_lots(bsym, sl_dist, risk_pct, max_lots)

        req = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": bsym,
            "volume": lots,
            "type": mt5.ORDER_TYPE_BUY if is_buy else mt5.ORDER_TYPE_SELL,
            "price": entry_px,
            "sl": sl_px,
            "tp": tp_px,
            "deviation": 30,
            "magic": MAGIC,
            "comment": f"MBL_NC_{tf_name}",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        res = send_order_auto_fill(req, getattr(info, "filling_mode", 0))
        last_bar_traded[p.symbol] = bar_ts
        print(
            f"  [ENTRY] {bsym} {'BUY' if is_buy else 'SELL'} {lots:.2f} @ {entry_px:.5f} | "
            f"SL={sl_px:.5f} ({plan.sl_atr_mult}x) TP={tp_px:.5f} ({plan.tp_atr_mult}x) "
            f"BE@{plan.be_trigger_atr}x Trail={plan.trail_atr_mult}x | ret={res.retcode}"
        )
        log_trade_event(
            {
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "event": "entry",
                "symbol": bsym,
                "direction": p.direction,
                "prob_up": p.prob_up,
                "lots": lots,
                "entry": entry_px,
                "sl": sl_px,
                "tp": tp_px,
                "plan": plan.__dict__,
                "retcode": res.retcode,
                "order": res.order,
            }
        )
        if res.retcode == 10009:
            owned_count += 1
            owned_syms.add(bsym)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tf", default="M15", choices=["M1", "M5", "M15"])
    parser.add_argument("--min-edge", type=float, default=0.10)
    parser.add_argument("--risk-pct", type=float, default=0.25)
    parser.add_argument("--max-lots", type=float, default=0.20)
    parser.add_argument("--max-positions", type=int, default=5)
    parser.add_argument("--poll-seconds", type=int, default=10)
    parser.add_argument("--include-exotics", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()

    patch_mt5_mac_wine()
    if not mt5.initialize(path=r"C:\Program Files\MetaTrader 5\terminal64.exe"):
        raise SystemExit(
            f"mt5.initialize() failed: {mt5.last_error()}\n"
            "Pastikan aplikasi MetaTrader 5 sedang terbuka & login ke akun Demo."
        )

    try:
        acc = mt5.account_info()
        if acc.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
            raise SystemExit("SAFETY ABORT: Hanya diizinkan untuk akun DEMO.")
        print(
            f"Connected MT5 Demo: login={acc.login} server={acc.server} "
            f"equity={acc.equity:,.2f} {acc.currency} | "
            f"Mode={'DRY-RUN' if args.dry_run else 'AUTO-TRADE DEMO'}"
        )

        sym_map = discover_universe(include_exotics=args.include_exotics)
        print(f"Discovered {len(sym_map)} symbols")

        ref_map: dict[str, str] = {}
        entry_engines: dict[str, NextCandleEngine] = {}
        om_engines: dict[str, OrderManagementEngine] = {}
        for sym, bsym in sym_map.items():
            if sym == "XAUUSD":
                other = "BTCUSD" if "BTCUSD" in sym_map else "EURUSD"
            elif sym == "BTCUSD":
                other = "XAUUSD" if "XAUUSD" in sym_map else "EURUSD"
            elif bsym.startswith("#"):
                other = "BTCUSD" if "BTCUSD" in sym_map else "XAUUSD"
            elif sym == "EURUSD":
                other = "XAUUSD" if "XAUUSD" in sym_map else "GBPUSD"
            else:
                other = "EURUSD" if "EURUSD" in sym_map else "XAUUSD"
            ref_map[sym] = other
            entry_engines[sym] = load_or_train_entry(sym, bsym, other, sym_map[other], args.tf)
            om_engines[sym] = load_or_train_om(sym, bsym, other, sym_map[other], args.tf)

        last_bar_traded: dict[str, pd.Timestamp] = {}
        active_plans: dict[int, OrderPlan] = {}

        if args.once:
            cycle_once(
                entry_engines,
                om_engines,
                sym_map,
                ref_map,
                last_bar_traded,
                active_plans,
                args.tf,
                args.min_edge,
                args.risk_pct,
                args.max_lots,
                args.max_positions,
                args.dry_run,
            )
            return

        print(
            f"Dual-Model Auto-Trade aktif ({args.tf}, {len(entry_engines)} pairs, "
            f"poll={args.poll_seconds}s, risk={args.risk_pct}%, max_lots={args.max_lots}). "
            "Ctrl+C untuk berhenti."
        )
        while True:
            cycle_once(
                entry_engines,
                om_engines,
                sym_map,
                ref_map,
                last_bar_traded,
                active_plans,
                args.tf,
                args.min_edge,
                args.risk_pct,
                args.max_lots,
                args.max_positions,
                args.dry_run,
            )
            time.sleep(args.poll_seconds)
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
