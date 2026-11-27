#!/usr/bin/env python3
"""
Integrated Live Next-Candle Engine + mt5-mac Runner (XAUUSD, #BTCUSD, & All Forex).

Default:
  .venv/bin/python tools/live_next_candle_mt5.py

What it does:
  1. Auto-patches `mt5-mac` Wine path (`wine` vs `wine64`) and connects to MT5.
  2. Discovers XAUUSD, #BTCUSD, and all 28 G8 Major/Cross Forex pairs from MT5
     (use `--include-exotics` for all 60 broker Forex pairs).
  3. Loads cached NextCandleEngine models from `models/next_candle_live/`, or
     auto-trains from `data/*_M1.csv` / live `mt5.copy_rates_from_pos(..., 30000)`
     and caches them.
  4. Polls every 10s, prints live next-candle predictions sorted by confidence.
  5. Hard-locked to DEMO accounts; dry-run monitor only.
"""

from __future__ import annotations

import os

# Prevent macOS ARM64 dual-libomp segfault between PyTorch, LightGBM, and XGBoost
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

import argparse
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

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
CACHE_DIR = ROOT / "models" / "next_candle_live"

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
    """Return {canonical_name: broker_symbol} for XAUUSD, BTCUSD, and Forex."""
    sym_map: dict[str, str] = {}
    xau = resolve_symbol(["XAUUSD", "XAUUSDm", "GOLD"])
    if xau:
        sym_map["XAUUSD"] = xau
    btc = resolve_symbol(["#BTCUSD", "BTCUSD", "BTCUSDm"])
    if btc:
        sym_map["BTCUSD"] = btc

    all_syms = mt5.symbols_get() or ()
    for s in all_syms:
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


def load_or_train_engine(
    symbol: str,
    broker_sym: str,
    other_sym: str,
    other_broker_sym: str,
    tf_name: str,
) -> NextCandleEngine:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    meta_path = CACHE_DIR / f"{symbol}_{tf_name}_meta.pkl"
    dl_path = CACHE_DIR / f"{symbol}_{tf_name}_dl.pt"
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

    print(f"[train] Building {symbol} ({broker_sym}) {tf_name} on {device}...")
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
    print(f"[train] {symbol} {tf_name} val_auc_ens={metrics['val_auc_ens']:.4f}")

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


def run_once(
    engines: dict[str, NextCandleEngine],
    sym_map: dict[str, str],
    ref_map: dict[str, str],
    tf_name: str,
    min_edge: float,
) -> None:
    mt5_tf = TF_MAP[tf_name][0]
    dfs: dict[str, pd.DataFrame] = {}
    for sym, bsym in sym_map.items():
        try:
            dfs[sym] = fetch_mt5_df(bsym, mt5_tf, n_bars=600)
        except Exception:
            continue

    preds = []
    for sym, eng in engines.items():
        other = ref_map[sym]
        if sym not in dfs or other not in dfs:
            continue
        bsym = sym_map[sym]
        info = mt5.symbol_info(bsym)
        if info is None:
            continue
        p = eng.predict_latest(
            dfs[sym].iloc[:-1],
            dfs[other].iloc[:-1],
            symbol=sym,
            timeframe=tf_name,
            point=float(info.point),
            min_edge=min_edge,
        )
        preds.append((bsym, p))

    preds.sort(key=lambda item: item[1].confidence, reverse=True)
    ts = time.strftime("%H:%M:%S")
    print(f"\n--- Live Next-Candle [{tf_name}] @ {ts} ({len(preds)} pairs) ---")
    for bsym, p in preds:
        print(
            f"  {p.symbol:7s} ({bsym:7s}) | dir={p.direction:7s} | "
            f"P(UP)={p.prob_up:.3f} P(DN)={p.prob_down:.3f} conf={p.confidence:.3f} | "
            f"LGB={p.prob_lgb:.3f} XGB={p.prob_xgb:.3f} DL={p.prob_dl:.3f}"
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tf", default="M15", choices=["M1", "M5", "M15"])
    parser.add_argument("--min-edge", type=float, default=0.05)
    parser.add_argument("--poll-seconds", type=int, default=10)
    parser.add_argument("--include-exotics", action="store_true")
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
            f"equity={acc.equity:,.2f} {acc.currency}"
        )

        sym_map = discover_universe(include_exotics=args.include_exotics)
        print(f"Discovered {len(sym_map)} symbols: {', '.join(sym_map.keys())}")

        ref_map: dict[str, str] = {}
        engines: dict[str, NextCandleEngine] = {}
        for sym, bsym in sym_map.items():
            if sym == "XAUUSD":
                other = "BTCUSD" if "BTCUSD" in sym_map else "EURUSD"
            elif sym == "BTCUSD":
                other = "XAUUSD" if "XAUUSD" in sym_map else "EURUSD"
            elif sym == "EURUSD":
                other = "XAUUSD" if "XAUUSD" in sym_map else "GBPUSD"
            else:
                other = "EURUSD" if "EURUSD" in sym_map else "XAUUSD"
            ref_map[sym] = other
            engines[sym] = load_or_train_engine(sym, bsym, other, sym_map[other], args.tf)

        if args.once:
            run_once(engines, sym_map, ref_map, args.tf, args.min_edge)
            return

        print(
            f"Live Next-Candle monitor aktif ({args.tf}, {len(engines)} pairs, "
            f"poll={args.poll_seconds}s). Ctrl+C untuk berhenti."
        )
        while True:
            run_once(engines, sym_map, ref_map, args.tf, args.min_edge)
            time.sleep(args.poll_seconds)
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
