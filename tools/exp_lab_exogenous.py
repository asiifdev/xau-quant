"""Exogenous Numerical Macro & Derivatives Experiment Lab (Test 3A & Test 3B).

Fetches public historical numerical series into data/exogenous/:
  - Binance Futures (BTCUSDT, ETHUSDT): 1h klines, fundingRate, openInterestHist,
    takerlongshortRatio.
  - Yahoo Finance Daily (5y): DX-Y.NYB, ^TNX, ^VIX, GC=F.

Runs strict chronological 60% IS / 20% VALID / 20% HOLDOUT experiments with zero
lookahead bias and realistic execution costs, and writes reports/lab_exogenous.md.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
EXO_DIR = ROOT / "data" / "exogenous"
XAU_M1_PATH = ROOT / "data" / "XAUUSD_M1.csv"
REPORT_PATH = ROOT / "reports" / "lab_exogenous.md"

BINANCE_BASE = "https://fapi.binance.com"
YAHOO_BASE = "https://query1.finance.yahoo.com/v8/finance/chart"

# Execution cost assumptions
MAKER_RT_BPS = 4.0  # 0.02% per side = 4 bps round-trip
TAKER_RT_BPS = 8.0  # 0.04% per side = 8 bps round-trip
XAU_SLIPPAGE_RT_BPS = 1.0  # 0.5 bps per side slippage on top of actual bar spread

HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}


def _fetch_json(url: str, timeout: int = 20) -> dict | list:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


# ---------------------------------------------------------------------------
# 1. Data Fetching & Persistence (data/exogenous/)
# ---------------------------------------------------------------------------


def fetch_binance_klines(symbol: str, interval: str = "1h", total_bars: int = 4500) -> pd.DataFrame:
    """Paginate Binance Futures klines backwards to get `total_bars` 1h candles."""
    out_path = EXO_DIR / f"binance_{symbol}_{interval}_klines.parquet"
    all_rows: list[list] = []
    end_ms: int | None = None
    while len(all_rows) < total_bars:
        limit = min(1500, total_bars - len(all_rows))
        url = f"{BINANCE_BASE}/fapi/v1/klines?symbol={symbol}&interval={interval}&limit={limit}"
        if end_ms is not None:
            url += f"&endTime={end_ms}"
        batch = _fetch_json(url)
        if not batch:
            break
        all_rows = batch + all_rows
        end_ms = int(batch[0][0]) - 1
        if len(batch) < limit:
            break
        time.sleep(0.1)

    cols = [
        "open_time",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "close_time",
        "quote_volume",
        "trades",
        "taker_buy_base",
        "taker_buy_quote",
        "ignore",
    ]
    df = pd.DataFrame(all_rows, columns=cols)
    df["timestamp"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    for col in ["open", "high", "low", "close", "volume", "quote_volume", "taker_buy_base"]:
        df[col] = df[col].astype(float)
    df = df.drop_duplicates(subset=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
    df.to_parquet(out_path, index=False)
    return df


def fetch_binance_funding(symbol: str, limit: int = 1000) -> pd.DataFrame:
    """Fetch Binance Futures funding rate history."""
    out_path = EXO_DIR / f"binance_{symbol}_funding.parquet"
    url = f"{BINANCE_BASE}/fapi/v1/fundingRate?symbol={symbol}&limit={limit}"
    raw = _fetch_json(url)
    df = pd.DataFrame(raw)
    df["timestamp"] = pd.to_datetime(df["fundingTime"], unit="ms", utc=True).dt.floor("h")
    df["funding_rate"] = df["fundingRate"].astype(float)
    df["mark_price"] = pd.to_numeric(df.get("markPrice"), errors="coerce")
    df = (
        df[["timestamp", "funding_rate", "mark_price"]]
        .drop_duplicates(subset=["timestamp"])
        .sort_values("timestamp")
        .reset_index(drop=True)
    )
    df.to_parquet(out_path, index=False)
    return df


def fetch_binance_oi(symbol: str, period: str = "1h", limit: int = 500) -> pd.DataFrame:
    """Fetch Binance Futures Open Interest history (max ~21 days at 1h)."""
    out_path = EXO_DIR / f"binance_{symbol}_oi_{period}.parquet"
    url = (
        f"{BINANCE_BASE}/futures/data/openInterestHist"
        f"?symbol={symbol}&period={period}&limit={limit}"
    )
    raw = _fetch_json(url)
    df = pd.DataFrame(raw)
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True).dt.floor("h")
    df["oi_contracts"] = df["sumOpenInterest"].astype(float)
    df["oi_value_usd"] = df["sumOpenInterestValue"].astype(float)
    df = (
        df[["timestamp", "oi_contracts", "oi_value_usd"]]
        .drop_duplicates(subset=["timestamp"])
        .sort_values("timestamp")
        .reset_index(drop=True)
    )
    df.to_parquet(out_path, index=False)
    return df


def fetch_binance_taker_ratio(symbol: str, period: str = "1h", limit: int = 500) -> pd.DataFrame:
    """Fetch Binance Futures Taker Buy/Sell Volume Ratio."""
    out_path = EXO_DIR / f"binance_{symbol}_taker_{period}.parquet"
    url = (
        f"{BINANCE_BASE}/futures/data/takerlongshortRatio"
        f"?symbol={symbol}&period={period}&limit={limit}"
    )
    raw = _fetch_json(url)
    df = pd.DataFrame(raw)
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True).dt.floor("h")
    df["taker_buy_sell_ratio"] = df["buySellRatio"].astype(float)
    df["taker_buy_vol"] = df["buyVol"].astype(float)
    df["taker_sell_vol"] = df["sellVol"].astype(float)
    df = (
        df[["timestamp", "taker_buy_sell_ratio", "taker_buy_vol", "taker_sell_vol"]]
        .drop_duplicates(subset=["timestamp"])
        .sort_values("timestamp")
        .reset_index(drop=True)
    )
    df.to_parquet(out_path, index=False)
    return df


def fetch_yahoo_daily(symbol: str, slug: str, start_date: str = "2021-11-01") -> pd.DataFrame:
    """Fetch 5-year daily OHLCV from Yahoo Finance v8 chart JSON API."""
    out_path = EXO_DIR / f"yahoo_{slug}_1d.parquet"
    p1 = int(pd.Timestamp(start_date, tz="UTC").timestamp())
    p2 = int(pd.Timestamp.now(tz="UTC").timestamp()) + 86400
    q = urllib.parse.quote(symbol)
    url = f"{YAHOO_BASE}/{q}?period1={p1}&period2={p2}&interval=1d"
    data = _fetch_json(url)
    res = data["chart"]["result"][0]
    ts = res["timestamp"]
    quote = res["indicators"]["quote"][0]
    df = pd.DataFrame(
        {
            "timestamp_utc": pd.to_datetime(ts, unit="s", utc=True),
            "open": quote["open"],
            "high": quote["high"],
            "low": quote["low"],
            "close": quote["close"],
            "volume": quote.get("volume"),
        }
    )
    # Normalize to trading calendar date in exchange local time before converting to date
    tz_name = res["meta"].get("exchangeTimezoneName", "America/New_York")
    df["trade_date"] = df["timestamp_utc"].dt.tz_convert(tz_name).dt.strftime("%Y-%m-%d")
    df = df.dropna(subset=["close"]).drop_duplicates(subset=["trade_date"])
    df = df.sort_values("trade_date").reset_index(drop=True)
    df.to_parquet(out_path, index=False)
    return df


# ---------------------------------------------------------------------------
# 2. Evaluation Utilities
# ---------------------------------------------------------------------------


@dataclass
class EvalStats:
    split: str
    n_obs: int
    n_trades: int
    hit_rate_net: float
    mean_gross_bps: float
    mean_net_bps: float
    t_stat_net: float
    p_val_net: float
    sharpe_per_trade: float
    cum_net_pct: float


def _chrono_splits(n: int) -> dict[str, slice]:
    i1 = int(n * 0.60)
    i2 = int(n * 0.80)
    return {"IS": slice(0, i1), "VALID": slice(i1, i2), "HOLDOUT": slice(i2, n)}


def _eval_signal(
    gross_bps: pd.Series,
    signal: pd.Series,
    cost_rt_bps: float,
    split_name: str,
) -> EvalStats:
    """Evaluate directional signal (+1 / -1 / 0) against gross_bps with round-trip cost."""
    valid = gross_bps.notna() & signal.notna()
    g = gross_bps[valid]
    s = signal[valid]
    active = s != 0
    n_obs = len(g)
    n_trades = int(active.sum())
    if n_trades < 3:
        return EvalStats(split_name, n_obs, n_trades, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0)

    trade_gross = s[active] * g[active]
    trade_net = trade_gross - cost_rt_bps
    mean_g = float(trade_gross.mean())
    mean_n = float(trade_net.mean())
    std_n = float(trade_net.std(ddof=1))
    hit_n = float((trade_net > 0).mean()) * 100.0
    if std_n > 0:
        t_stat, p_val = stats.ttest_1samp(trade_net.values, 0.0)
        sharpe = mean_n / std_n
    else:
        t_stat, p_val, sharpe = 0.0, 1.0, 0.0
    cum_pct = float(trade_net.sum()) / 100.0
    return EvalStats(
        split=split_name,
        n_obs=n_obs,
        n_trades=n_trades,
        hit_rate_net=hit_n,
        mean_gross_bps=mean_g,
        mean_net_bps=mean_n,
        t_stat_net=float(t_stat),
        p_val_net=float(p_val),
        sharpe_per_trade=sharpe,
        cum_net_pct=cum_pct,
    )


def _eval_signal_var_cost(
    gross_bps: pd.Series,
    signal: pd.Series,
    cost_rt_bps: pd.Series,
    split_name: str,
) -> EvalStats:
    """Evaluate directional signal with per-bar variable round-trip cost (bps)."""
    valid = gross_bps.notna() & signal.notna() & cost_rt_bps.notna()
    g = gross_bps[valid]
    s = signal[valid]
    c = cost_rt_bps[valid]
    active = s != 0
    n_obs = len(g)
    n_trades = int(active.sum())
    if n_trades < 3:
        return EvalStats(split_name, n_obs, n_trades, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0)

    trade_gross = s[active] * g[active]
    trade_net = trade_gross - c[active]
    mean_g = float(trade_gross.mean())
    mean_n = float(trade_net.mean())
    std_n = float(trade_net.std(ddof=1))
    hit_n = float((trade_net > 0).mean()) * 100.0
    if std_n > 0:
        t_stat, p_val = stats.ttest_1samp(trade_net.values, 0.0)
        sharpe = mean_n / std_n
    else:
        t_stat, p_val, sharpe = 0.0, 1.0, 0.0
    cum_pct = float(trade_net.sum()) / 100.0
    return EvalStats(
        split=split_name,
        n_obs=n_obs,
        n_trades=n_trades,
        hit_rate_net=hit_n,
        mean_gross_bps=mean_g,
        mean_net_bps=mean_n,
        t_stat_net=float(t_stat),
        p_val_net=float(p_val),
        sharpe_per_trade=sharpe,
        cum_net_pct=cum_pct,
    )


# ---------------------------------------------------------------------------
# 3. Test 3A: Crypto Derivatives Positioning (BTCUSDT / ETHUSDT)
# ---------------------------------------------------------------------------


def run_test_3a(
    klines_map: dict[str, pd.DataFrame],
    funding_map: dict[str, pd.DataFrame],
    oi_map: dict[str, pd.DataFrame],
    taker_map: dict[str, pd.DataFrame],
) -> tuple[list[dict], list[str]]:
    """Run Test 3A across BTCUSDT and ETHUSDT with strict chronological splits."""
    rows: list[dict] = []
    notes: list[str] = []

    for sym in ["BTCUSDT", "ETHUSDT"]:
        kl = klines_map[sym].copy().set_index("timestamp").sort_index()
        # Forward returns in bps from close[t] to close[t+h] (non-overlapping or causal entry)
        for h in [1, 4, 8]:
            kl[f"fwd_{h}h_bps"] = (kl["close"].shift(-h) / kl["close"] - 1.0) * 10000.0

        # --- Part 1: Funding Rate (8h cadence, ~166 days) ---
        fr = funding_map[sym].copy().set_index("timestamp").sort_index()
        # Causal rolling z-score over past 90 funding intervals (~30 days), min 30
        roll_mean = fr["funding_rate"].rolling(90, min_periods=30).mean()
        roll_std = fr["funding_rate"].rolling(90, min_periods=30).std(ddof=1)
        fr["fr_z"] = (fr["funding_rate"] - roll_mean) / roll_std.replace(0.0, np.nan)

        # Join klines forward returns at exact funding timestamp (funding settled at t)
        fr_joined = fr.join(kl[["close", "fwd_1h_bps", "fwd_4h_bps", "fwd_8h_bps"]], how="inner")
        fr_joined = fr_joined.dropna(subset=["fr_z"]).reset_index()

        notes.append(
            f"- **{sym} Funding Rate**: {len(fr_joined)} aligned 8h observations "
            f"({fr_joined['timestamp'].min().strftime('%Y-%m-%d %H:%M')} .. "
            f"{fr_joined['timestamp'].max().strftime('%Y-%m-%d %H:%M')} UTC)"
        )

        # Contrarian (crowded long -> short, crowded short -> long) & Momentum
        sig_fr_contra = pd.Series(0, index=fr_joined.index)
        sig_fr_contra[fr_joined["fr_z"] > 1.5] = -1
        sig_fr_contra[fr_joined["fr_z"] < -1.5] = 1

        sig_fr_mom = -sig_fr_contra

        splits_fr = _chrono_splits(len(fr_joined))
        for h in [1, 4, 8]:
            col = f"fwd_{h}h_bps"
            for label, sig in [
                ("FundingZ_Contra(|z|>1.5)", sig_fr_contra),
                ("FundingZ_Mom(|z|>1.5)", sig_fr_mom),
            ]:
                for sp_name, sp_slice in splits_fr.items():
                    sub_g = fr_joined[col].iloc[sp_slice]
                    sub_s = sig.iloc[sp_slice]
                    st_maker = _eval_signal(sub_g, sub_s, MAKER_RT_BPS, sp_name)
                    st_taker = _eval_signal(sub_g, sub_s, TAKER_RT_BPS, sp_name)
                    rows.append(
                        {
                            "symbol": sym,
                            "signal": label,
                            "horizon": f"{h}h",
                            "split": sp_name,
                            "n_obs": st_maker.n_obs,
                            "n_trades": st_maker.n_trades,
                            "hit_maker_pct": st_maker.hit_rate_net,
                            "gross_bps": st_maker.mean_gross_bps,
                            "net_maker_bps": st_maker.mean_net_bps,
                            "net_taker_bps": st_taker.mean_net_bps,
                            "t_maker": st_maker.t_stat_net,
                            "p_maker": st_maker.p_val_net,
                            "t_taker": st_taker.t_stat_net,
                            "p_taker": st_taker.p_val_net,
                        }
                    )

        # --- Part 2: OI_pct_change & Taker Buy/Sell Ratio (1h cadence, ~21 days) ---
        oi = oi_map[sym].copy().set_index("timestamp").sort_index()
        tk = taker_map[sym].copy().set_index("timestamp").sort_index()
        hourly = kl[["close", "fwd_1h_bps", "fwd_4h_bps", "fwd_8h_bps"]].join(
            oi[["oi_contracts", "oi_value_usd"]], how="inner"
        )
        hourly = hourly.join(tk[["taker_buy_sell_ratio"]], how="inner").sort_index()
        hourly["oi_pct"] = hourly["oi_contracts"].pct_change()
        hourly["ret_1h"] = hourly["close"].pct_change()

        # Causal 72h rolling z-score (3 days)
        oi_m = hourly["oi_pct"].rolling(72, min_periods=24).mean()
        oi_s = hourly["oi_pct"].rolling(72, min_periods=24).std(ddof=1)
        hourly["oi_z"] = (hourly["oi_pct"] - oi_m) / oi_s.replace(0.0, np.nan)

        tk_m = hourly["taker_buy_sell_ratio"].rolling(72, min_periods=24).mean()
        tk_s = hourly["taker_buy_sell_ratio"].rolling(72, min_periods=24).std(ddof=1)
        hourly["tk_z"] = (hourly["taker_buy_sell_ratio"] - tk_m) / tk_s.replace(0.0, np.nan)

        hourly = hourly.dropna(subset=["oi_z", "tk_z"]).reset_index()
        notes.append(
            f"- **{sym} OI & Taker Ratio (1h)**: {len(hourly)} aligned 1h observations "
            f"({hourly['timestamp'].min().strftime('%Y-%m-%d %H:%M')} .. "
            f"{hourly['timestamp'].max().strftime('%Y-%m-%d %H:%M')} UTC)"
        )

        # Signals:
        # 1) OI surge + price direction (trend continuation vs fade)
        sig_oi_mom = pd.Series(0, index=hourly.index)
        sig_oi_mom[(hourly["oi_z"] > 1.5) & (hourly["ret_1h"] > 0)] = 1
        sig_oi_mom[(hourly["oi_z"] > 1.5) & (hourly["ret_1h"] < 0)] = -1

        # 2) Taker ratio extreme momentum & contrarian
        sig_tk_mom = pd.Series(0, index=hourly.index)
        sig_tk_mom[hourly["tk_z"] > 1.5] = 1
        sig_tk_mom[hourly["tk_z"] < -1.5] = -1
        sig_tk_contra = -sig_tk_mom

        splits_hr = _chrono_splits(len(hourly))
        for h in [1, 4, 8]:
            col = f"fwd_{h}h_bps"
            for label, sig in [
                ("OI_Surge_Mom(oi_z>1.5)", sig_oi_mom),
                ("TakerZ_Mom(|z|>1.5)", sig_tk_mom),
                ("TakerZ_Contra(|z|>1.5)", sig_tk_contra),
            ]:
                for sp_name, sp_slice in splits_hr.items():
                    sub_g = hourly[col].iloc[sp_slice]
                    sub_s = sig.iloc[sp_slice]
                    st_maker = _eval_signal(sub_g, sub_s, MAKER_RT_BPS, sp_name)
                    st_taker = _eval_signal(sub_g, sub_s, TAKER_RT_BPS, sp_name)
                    rows.append(
                        {
                            "symbol": sym,
                            "signal": label,
                            "horizon": f"{h}h",
                            "split": sp_name,
                            "n_obs": st_maker.n_obs,
                            "n_trades": st_maker.n_trades,
                            "hit_maker_pct": st_maker.hit_rate_net,
                            "gross_bps": st_maker.mean_gross_bps,
                            "net_maker_bps": st_maker.mean_net_bps,
                            "net_taker_bps": st_taker.mean_net_bps,
                            "t_maker": st_maker.t_stat_net,
                            "p_maker": st_maker.p_val_net,
                            "t_taker": st_taker.t_stat_net,
                            "p_taker": st_taker.p_val_net,
                        }
                    )

    return rows, notes


# ---------------------------------------------------------------------------
# 4. Test 3B: Macro State Conditioning on XAUUSD (DXY, US10Y, VIX, GC=F)
# ---------------------------------------------------------------------------


def load_xauusd_daily_and_sessions() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load XAUUSD_M1.csv and resample cleanly to Daily (server day) and H1."""
    m1 = pd.read_csv(
        XAU_M1_PATH,
        usecols=["time", "open", "high", "low", "close", "tick_volume", "spread"],
    )
    m1["dt"] = pd.to_datetime(m1["time"], unit="s", utc=True)
    # Server time is UTC+2/UTC+3 EET; rollover gap is at 00:00 server time.
    m1["server_date"] = m1["dt"].dt.strftime("%Y-%m-%d")
    m1["server_hour"] = m1["dt"].dt.hour

    # Daily bars: avoid 00:xx and 23:xx rollover for clean entry/exit, also compute full day
    clean_m1 = m1[(m1["server_hour"] >= 1) & (m1["server_hour"] <= 22)]
    d1 = (
        clean_m1.groupby("server_date", as_index=False)
        .agg(
            open=("open", "first"),
            high=("high", "max"),
            low=("low", "min"),
            close=("close", "last"),
            spread_pts_median=("spread", "median"),
            spread_pts_open=("spread", "first"),
            n_m1=("close", "count"),
        )
        .sort_values("server_date")
        .reset_index(drop=True)
    )
    # Require at least 600 M1 bars for a valid trading day (excludes partial Sunday/holiday stubs)
    d1 = d1[d1["n_m1"] >= 600].reset_index(drop=True)
    d1["ret_oc_bps"] = (d1["close"] / d1["open"] - 1.0) * 10000.0
    # Spread in bps: spread_pts * 0.01 / open * 10000
    d1["spread_bps"] = (d1["spread_pts_median"] * 0.01 / d1["open"]) * 10000.0
    d1["cost_rt_bps"] = d1["spread_bps"] + XAU_SLIPPAGE_RT_BPS

    # H1 bars for session analysis (London Open = server hour 09..12, NY Open = server hour 15..18)
    m1["hour_ts"] = m1["dt"].dt.floor("h")
    h1 = (
        m1.groupby("hour_ts", as_index=False)
        .agg(
            server_date=("server_date", "first"),
            server_hour=("server_hour", "first"),
            open=("open", "first"),
            high=("high", "max"),
            low=("low", "min"),
            close=("close", "last"),
            spread_pts_median=("spread", "median"),
        )
        .sort_values("hour_ts")
        .reset_index(drop=True)
    )
    h1["ret_1h_bps"] = (h1["close"] / h1["open"] - 1.0) * 10000.0
    h1["spread_bps"] = (h1["spread_pts_median"] * 0.01 / h1["open"]) * 10000.0
    h1["cost_rt_bps"] = h1["spread_bps"] + XAU_SLIPPAGE_RT_BPS

    return d1, h1


def run_test_3b(macro_map: dict[str, pd.DataFrame]) -> tuple[list[dict], list[str]]:
    """Run Test 3B: Causal t-1 macro state conditioning on XAUUSD D1 & H1 sessions."""
    d1, h1 = load_xauusd_daily_and_sessions()
    notes: list[str] = []

    # Build strictly causal macro table indexed by trade_date
    # For each macro series, compute 1-day pct_change (or diff for yields/VIX)
    dxy = macro_map["DXY"][["trade_date", "close"]].rename(columns={"close": "dxy_close"})
    tnx = macro_map["US10Y"][["trade_date", "close"]].rename(columns={"close": "tnx_close"})
    vix = macro_map["VIX"][["trade_date", "close"]].rename(columns={"close": "vix_close"})
    gcf = macro_map["GCF"][["trade_date", "close"]].rename(columns={"close": "gcf_close"})

    macro = dxy.merge(tnx, on="trade_date", how="outer")
    macro = macro.merge(vix, on="trade_date", how="outer")
    macro = macro.merge(gcf, on="trade_date", how="outer")
    macro = macro.sort_values("trade_date").ffill().reset_index(drop=True)

    macro["dxy_ret1d"] = macro["dxy_close"].pct_change()
    macro["tnx_chg1d"] = macro["tnx_close"].diff()
    macro["vix_chg1d"] = macro["vix_close"].diff()
    macro["gcf_ret1d"] = macro["gcf_close"].pct_change()
    macro["macro_dt"] = pd.to_datetime(macro["trade_date"])

    # Causal merge_asof: for XAUUSD trading day D, allow ONLY macro_date < D
    d1["xau_dt"] = pd.to_datetime(d1["server_date"])
    d1_aligned = pd.merge_asof(
        d1.sort_values("xau_dt"),
        macro.sort_values("macro_dt"),
        left_on="xau_dt",
        right_on="macro_dt",
        direction="backward",
        allow_exact_matches=False,
    )

    # Also align previous day's XAUUSD close (t-1) for GC=F - XAUUSD basis at t-1
    d1_aligned["xau_close_t1"] = d1_aligned["close"].shift(1)
    d1_aligned["basis_t1_bps"] = (
        (d1_aligned["gcf_close"] - d1_aligned["xau_close_t1"]) / d1_aligned["xau_close_t1"]
    ) * 10000.0
    d1_aligned["basis_chg_bps"] = d1_aligned["basis_t1_bps"].diff()
    # Causal 60-day rolling z-score of basis_t1_bps & macro changes
    for col, zcol in [
        ("dxy_ret1d", "dxy_z"),
        ("tnx_chg1d", "tnx_z"),
        ("vix_chg1d", "vix_z"),
        ("basis_t1_bps", "basis_z"),
    ]:
        m = d1_aligned[col].rolling(60, min_periods=20).mean()
        s = d1_aligned[col].rolling(60, min_periods=20).std(ddof=1)
        d1_aligned[zcol] = (d1_aligned[col] - m) / s.replace(0.0, np.nan)

    d1_clean = d1_aligned.dropna(subset=["dxy_z", "tnx_z", "vix_z", "basis_z"]).reset_index(
        drop=True
    )
    notes.append(
        f"- **XAUUSD D1 Aligned**: {len(d1_clean)} trading days "
        f"({d1_clean['server_date'].min()} .. {d1_clean['server_date'].max()}), "
        f"median spread = {d1_clean['spread_bps'].median():.2f} bps + "
        f"{XAU_SLIPPAGE_RT_BPS:.1f} bps slippage = "
        f"{d1_clean['cost_rt_bps'].median():.2f} bps RT"
    )

    # Define causal D1 signals (theory-driven + opposite sign check):
    # 1. DXY_Inverse: DXY up yesterday (z>1.0) -> short XAU; DXY down (z<-1.0) -> long XAU
    sig_dxy_inv = pd.Series(0, index=d1_clean.index)
    sig_dxy_inv[d1_clean["dxy_z"] > 1.0] = -1
    sig_dxy_inv[d1_clean["dxy_z"] < -1.0] = 1

    # 2. US10Y_Inverse: Yield up yesterday (tnx_z > 1.0) -> short XAU; yield down -> long XAU
    sig_tnx_inv = pd.Series(0, index=d1_clean.index)
    sig_tnx_inv[d1_clean["tnx_z"] > 1.0] = -1
    sig_tnx_inv[d1_clean["tnx_z"] < -1.0] = 1

    # 3. VIX_SafeHaven: VIX spike yesterday (z>1.0) -> long XAU; VIX crush (z<-1.0) -> short XAU
    sig_vix_long = pd.Series(0, index=d1_clean.index)
    sig_vix_long[d1_clean["vix_z"] > 1.0] = 1
    sig_vix_long[d1_clean["vix_z"] < -1.0] = -1

    # 4. GCF_XAU_Basis_MR: GC=F rich vs XAUUSD at t-1 (basis_z > 1.5) -> long XAUUSD (catch up)
    sig_basis_conv = pd.Series(0, index=d1_clean.index)
    sig_basis_conv[d1_clean["basis_z"] > 1.5] = 1
    sig_basis_conv[d1_clean["basis_z"] < -1.5] = -1

    # 5. Composite Macro Risk-Off / Dollar-Weakness: DXY_z < -0.5 & TNX_z < -0.5 -> long
    sig_macro_comp = pd.Series(0, index=d1_clean.index)
    sig_macro_comp[(d1_clean["dxy_z"] < -0.5) & (d1_clean["tnx_z"] < -0.5)] = 1
    sig_macro_comp[(d1_clean["dxy_z"] > 0.5) & (d1_clean["tnx_z"] > 0.5)] = -1

    rows: list[dict] = []
    splits_d1 = _chrono_splits(len(d1_clean))
    d1_signals = [
        ("DXY_Inverse(|z|>1.0)", sig_dxy_inv),
        ("US10Y_Inverse(|z|>1.0)", sig_tnx_inv),
        ("VIX_SafeHaven(|z|>1.0)", sig_vix_long),
        ("GCF_Basis_Conv(|z|>1.5)", sig_basis_conv),
        ("Macro_DXY+10Y_Comp(|z|>0.5)", sig_macro_comp),
    ]
    for label, sig in d1_signals:
        for sp_name, sp_slice in splits_d1.items():
            st = _eval_signal_var_cost(
                d1_clean["ret_oc_bps"].iloc[sp_slice],
                sig.iloc[sp_slice],
                d1_clean["cost_rt_bps"].iloc[sp_slice],
                sp_name,
            )
            rows.append(
                {
                    "timeframe": "D1 (O->C)",
                    "signal": label,
                    "split": sp_name,
                    "n_obs": st.n_obs,
                    "n_trades": st.n_trades,
                    "hit_net_pct": st.hit_rate_net,
                    "gross_bps": st.mean_gross_bps,
                    "net_bps": st.mean_net_bps,
                    "t_stat": st.t_stat_net,
                    "p_val": st.p_val_net,
                    "sharpe": st.sharpe_per_trade,
                    "cum_net_pct": st.cum_net_pct,
                }
            )

    # --- H1 Next-Session Conditioning (London Open 09:00 server, NY Open 15:00 server) ---
    # Merge causal t-1 daily macro state onto H1 session open bars
    macro_cols = [
        "server_date",
        "dxy_z",
        "tnx_z",
        "vix_z",
        "basis_z",
    ]
    h1_merged = h1.merge(d1_clean[macro_cols], on="server_date", how="inner")
    for sess_name, hr_val in [("H1_LondonOpen(09h)", 9), ("H1_NYOpen(15h)", 15)]:
        sess = h1_merged[h1_merged["server_hour"] == hr_val].sort_values("hour_ts").reset_index(
            drop=True
        )
        notes.append(
            f"- **{sess_name}**: {len(sess)} session bars, "
            f"median spread+slip = {sess['cost_rt_bps'].median():.2f} bps RT"
        )
        s_dxy = pd.Series(0, index=sess.index)
        s_dxy[sess["dxy_z"] > 1.0] = -1
        s_dxy[sess["dxy_z"] < -1.0] = 1

        s_comp = pd.Series(0, index=sess.index)
        s_comp[(sess["dxy_z"] < -0.5) & (sess["tnx_z"] < -0.5)] = 1
        s_comp[(sess["dxy_z"] > 0.5) & (sess["tnx_z"] > 0.5)] = -1

        s_basis = pd.Series(0, index=sess.index)
        s_basis[sess["basis_z"] > 1.5] = 1
        s_basis[sess["basis_z"] < -1.5] = -1

        splits_s = _chrono_splits(len(sess))
        for label, sig in [
            ("DXY_Inverse(|z|>1.0)", s_dxy),
            ("Macro_DXY+10Y_Comp(|z|>0.5)", s_comp),
            ("GCF_Basis_Conv(|z|>1.5)", s_basis),
        ]:
            for sp_name, sp_slice in splits_s.items():
                st = _eval_signal_var_cost(
                    sess["ret_1h_bps"].iloc[sp_slice],
                    sig.iloc[sp_slice],
                    sess["cost_rt_bps"].iloc[sp_slice],
                    sp_name,
                )
                rows.append(
                    {
                        "timeframe": sess_name,
                        "signal": label,
                        "split": sp_name,
                        "n_obs": st.n_obs,
                        "n_trades": st.n_trades,
                        "hit_net_pct": st.hit_rate_net,
                        "gross_bps": st.mean_gross_bps,
                        "net_bps": st.mean_net_bps,
                        "t_stat": st.t_stat_net,
                        "p_val": st.p_val_net,
                        "sharpe": st.sharpe_per_trade,
                        "cum_net_pct": st.cum_net_pct,
                    }
                )

    return rows, notes


# ---------------------------------------------------------------------------
# 5. Report Writer & Main
# ---------------------------------------------------------------------------


def write_report(
    notes_3a: list[str],
    rows_3a: list[dict],
    notes_3b: list[str],
    rows_3b: list[dict],
) -> None:
    df3a = pd.DataFrame(rows_3a)
    df3b = pd.DataFrame(rows_3b)

    lines: list[str] = [
        "# Exogenous Macro & Derivatives Lab (`lab_exogenous`)",
        "",
        "Strict chronological splits (`IS` 60% / `VALID` 20% / `HOLDOUT` 20%), zero lookahead.",
        "",
        "## 1. Data Ingestion Summary (`data/exogenous/`)",
        *notes_3a,
        *notes_3b,
        "",
        "---",
        "",
        "## 2. Test 3A — Crypto Derivatives Positioning (`BTCUSDT` / `ETHUSDT`)",
        f"- Costs: Maker `{MAKER_RT_BPS:.1f} bps` RT (`0.02%`/side), "
        f"Taker `{TAKER_RT_BPS:.1f} bps` RT (`0.04%`/side).",
        "",
        "| Symbol | Signal | Horizon | Split | N_obs | N_trades | Hit(Maker)% | "
        "Gross(bps) | Net_Maker(bps) | Net_Taker(bps) | t(Maker) | p(Maker) | p(Taker) |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for _, r in df3a.iterrows():
        lines.append(
            f"| {r['symbol']} | {r['signal']} | {r['horizon']} | {r['split']} | "
            f"{r['n_obs']} | {r['n_trades']} | {r['hit_maker_pct']:.1f}% | "
            f"{r['gross_bps']:+.2f} | {r['net_maker_bps']:+.2f} | {r['net_taker_bps']:+.2f} | "
            f"{r['t_maker']:+.2f} | {r['p_maker']:.4f} | {r['p_taker']:.4f} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 3. Test 3B — Macro State Conditioning on `XAUUSD` (`DXY`, `US10Y`, `VIX`, `GC=F`)",
            f"- Costs: Actual bar median spread + `{XAU_SLIPPAGE_RT_BPS:.1f} bps` RT slippage.",
            "- Causality: All macro closes (`t-1`) strictly precede `XAUUSD` trading day `t`.",
            "",
            "| Timeframe | Signal | Split | N_obs | N_trades | Hit(Net)% | "
            "Gross(bps) | Net(bps) | t-stat | p-val | Sharpe/tr | CumNet(%) |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for _, r in df3b.iterrows():
        lines.append(
            f"| {r['timeframe']} | {r['signal']} | {r['split']} | "
            f"{r['n_obs']} | {r['n_trades']} | {r['hit_net_pct']:.1f}% | "
            f"{r['gross_bps']:+.2f} | {r['net_bps']:+.2f} | "
            f"{r['t_stat']:+.2f} | {r['p_val']:.4f} | {r['sharpe']:+.3f} | "
            f"{r['cum_net_pct']:+.2f}% |"
        )

    # Summary of HOLDOUT survivors (positive net & p < 0.05 in both VALID & HOLDOUT)
    surv_3a = []
    for (sym, sig, hor), grp in df3a.groupby(["symbol", "signal", "horizon"]):
        v = grp[grp["split"] == "VALID"]
        h = grp[grp["split"] == "HOLDOUT"]
        if not v.empty and not h.empty:
            if (
                v["net_maker_bps"].iloc[0] > 0
                and h["net_maker_bps"].iloc[0] > 0
                and h["p_maker"].iloc[0] < 0.05
            ):
                surv_3a.append(
                    f"- **3A**: `{sym}` `{sig}` `{hor}` — VALID "
                    f"`{v['net_maker_bps'].iloc[0]:+.2f}` bps, HOLDOUT "
                    f"`{h['net_maker_bps'].iloc[0]:+.2f}` bps (p={h['p_maker'].iloc[0]:.4f})"
                )

    surv_3b = []
    for (tf, sig), grp in df3b.groupby(["timeframe", "signal"]):
        v = grp[grp["split"] == "VALID"]
        h = grp[grp["split"] == "HOLDOUT"]
        if not v.empty and not h.empty:
            if v["net_bps"].iloc[0] > 0 and h["net_bps"].iloc[0] > 0 and h["p_val"].iloc[0] < 0.05:
                surv_3b.append(
                    f"- **3B**: `{tf}` `{sig}` — VALID `{v['net_bps'].iloc[0]:+.2f}` bps, "
                    f"HOLDOUT `{h['net_bps'].iloc[0]:+.2f}` bps (p={h['p_val'].iloc[0]:.4f})"
                )

    lines.extend(["", "---", "", "## 4. OOS Gate Summary (VALID > 0 & HOLDOUT > 0 & p < 0.05)"])
    if surv_3a or surv_3b:
        lines.extend(surv_3a + surv_3b)
    else:
        lines.append(
            "- **0** signals passed both VALID > 0 and HOLDOUT > 0 with p < 0.05 net of costs."
        )

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    EXO_DIR.mkdir(parents=True, exist_ok=True)

    print("Fetching Binance Futures data...")
    klines_map: dict[str, pd.DataFrame] = {}
    funding_map: dict[str, pd.DataFrame] = {}
    oi_map: dict[str, pd.DataFrame] = {}
    taker_map: dict[str, pd.DataFrame] = {}
    for sym in ["BTCUSDT", "ETHUSDT"]:
        klines_map[sym] = fetch_binance_klines(sym, "1h", total_bars=4500)
        funding_map[sym] = fetch_binance_funding(sym, limit=1000)
        oi_map[sym] = fetch_binance_oi(sym, "1h", limit=500)
        taker_map[sym] = fetch_binance_taker_ratio(sym, "1h", limit=500)
        print(
            f"  {sym}: klines={len(klines_map[sym])}, funding={len(funding_map[sym])}, "
            f"oi={len(oi_map[sym])}, taker={len(taker_map[sym])}"
        )

    print("Fetching Yahoo Finance 5y daily macro data...")
    macro_map: dict[str, pd.DataFrame] = {}
    for slug, ysym in [
        ("DXY", "DX-Y.NYB"),
        ("US10Y", "^TNX"),
        ("VIX", "^VIX"),
        ("GCF", "GC=F"),
    ]:
        macro_map[slug] = fetch_yahoo_daily(ysym, slug, start_date="2021-11-01")
        print(f"  {slug} ({ysym}): rows={len(macro_map[slug])}")

    print("Running Test 3A (Crypto Derivatives)...")
    rows_3a, notes_3a = run_test_3a(klines_map, funding_map, oi_map, taker_map)

    print("Running Test 3B (Macro State Conditioning on XAUUSD)...")
    rows_3b, notes_3b = run_test_3b(macro_map)

    write_report(notes_3a, rows_3a, notes_3b, rows_3b)
    print(f"Report written to {REPORT_PATH}")


if __name__ == "__main__":
    main()
