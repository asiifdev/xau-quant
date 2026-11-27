#!/usr/bin/env python3
"""
Safe mt5-mac diagnostic & IDR-aware lot-sizing helper.

Demonstrates:
  1. Connecting to MetaTrader 5 for macOS via `mt5_mac`
  2. Reading account currency & symbol specs for XAUUSD and #BTCUSD/BTCUSD
  3. Computing risk-based lots safely via `order_calc_profit` + hard `max_lots` cap
     (prevents the HFM IDR Demo `tick_value` un-converted bug on CFD indices).
"""

from __future__ import annotations

import argparse
import math
import os

import mt5_mac as mt5
import mt5_mac.backend as _mt5_backend
import mt5_mac.bootstrap as _mt5_bootstrap


def _patch_wine_bin() -> None:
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


def calc_safe_risk_lots(
    symbol: str,
    sl_distance_price: float,
    risk_pct: float = 0.5,
    max_lots: float = 1.0,
) -> float:
    acc = mt5.account_info()
    sym = mt5.symbol_info(symbol)
    tick = mt5.symbol_info_tick(symbol)
    if acc is None or sym is None or tick is None:
        raise RuntimeError(f"Missing MT5 info for {symbol}")

    vmin = sym.volume_min if sym.volume_min > 0 else 0.01
    vmax = min(sym.volume_max if sym.volume_max > 0 else max_lots, max_lots)
    step = sym.volume_step if sym.volume_step > 0 else 0.01

    if acc.equity <= 0 or sl_distance_price <= 0:
        return vmin

    risk_money = acc.equity * (risk_pct / 100.0)
    # Use order_calc_profit for exact account-currency PnL of 1.0 lot
    profit_1lot = mt5.order_calc_profit(
        mt5.ORDER_TYPE_BUY,
        symbol,
        1.0,
        tick.ask,
        tick.ask + sl_distance_price,
    )
    if profit_1lot is None or profit_1lot <= 0:
        # Safe fallback: never blow up to vmax
        return vmin

    # Sanity guard for IDR accounts where broker returns unconverted quote currency
    if acc.currency == "IDR" and profit_1lot < 100.0:
        print(
            f"[WARN] {symbol}: profit_1lot={profit_1lot:.4f} too small for IDR account; "
            f"clamping to vmin={vmin}"
        )
        return vmin

    raw_lots = risk_money / profit_1lot
    lots = math.floor(raw_lots / step) * step
    lots = max(vmin, min(vmax, lots))
    return round(lots, 2)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--risk-pct", type=float, default=0.5)
    parser.add_argument("--max-lots", type=float, default=1.0)
    args = parser.parse_args()

    _patch_wine_bin()
    if not mt5.initialize(path=r"C:\Program Files\MetaTrader 5\terminal64.exe"):
        raise SystemExit(f"mt5.initialize() failed: {mt5.last_error()}")

    try:
        acc = mt5.account_info()
        print(
            f"Connected: login={acc.login} server={acc.server} "
            f"currency={acc.currency} balance={acc.balance:,.2f} equity={acc.equity:,.2f}"
        )
        for label, cands in [
            ("XAUUSD", ["XAUUSD", "XAUUSDm", "GOLD"]),
            ("BTCUSD", ["#BTCUSD", "BTCUSD", "BTCUSDm"]),
        ]:
            sym = resolve_symbol(cands)
            if sym is None:
                print(f"  {label}: NOT FOUND")
                continue
            info = mt5.symbol_info(sym)
            tick = mt5.symbol_info_tick(sym)
            sample_sl = info.point * 500.0
            lots = calc_safe_risk_lots(sym, sample_sl, args.risk_pct, args.max_lots)
            print(
                f"  {sym}: bid={tick.bid} ask={tick.ask} spread={info.spread} "
                f"tick_val={info.trade_tick_value} | safe_lots(500pt SL)={lots}"
            )
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
