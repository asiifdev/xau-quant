"""Track 3 — Forward Paper Validation & Monitoring Report Engine.

Reads the JSONL paper ledger (`data/paper_ledger.jsonl`) and latest market bars/quotes
to produce structured monitoring diagnostics (JSON + Rich table via `mbl monitor`).
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from market_behavior_lab.signals import UNIVERSE_11, _load_spec_point, athens_to_utc


def load_paper_ledger(
    ledger_path: Path = Path("data/paper_ledger.jsonl"),
    strategy: str | None = None,
) -> list[dict[str, Any]]:
    """Load JSONL paper ledger records, optionally filtered by `strategy`."""
    if not ledger_path.exists():
        raise FileNotFoundError(f"Paper ledger not found: {ledger_path}")

    records: list[dict[str, Any]] = []
    with ledger_path.open("r", encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh, start=1):
            text = raw.strip()
            if not text:
                continue
            try:
                rec = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON in {ledger_path} line {line_no}: {exc}") from exc
            if strategy is None or rec.get("strategy") == strategy:
                records.append(rec)
    return records


def _load_available_d1_quotes(
    data_dir: Path,
    symbols: Sequence[str] = UNIVERSE_11,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, pd.Timestamp], list[str]]:
    """Load available D1 close & spread series from `*_M1.csv`, tolerating missing symbols."""
    closes: dict[str, pd.Series] = {}
    spreads: dict[str, pd.Series] = {}
    latest_ts: dict[str, pd.Timestamp] = {}
    missing: list[str] = []

    for sym in symbols:
        m1_path = data_dir / f"{sym}_M1.csv"
        spec_path = data_dir / f"{sym}_spec.csv"
        if not m1_path.exists() or not spec_path.exists():
            missing.append(sym)
            continue
        point = _load_spec_point(spec_path)
        df = pd.read_csv(m1_path, usecols=["time", "close", "spread"])
        if df.empty:
            missing.append(sym)
            continue
        df["time"] = pd.to_datetime(df["time"], unit="s")
        df = df.drop_duplicates("time").set_index("time").sort_index()
        latest_ts[sym] = pd.Timestamp(df.index[-1])

        res_close = df["close"].resample("1D").last().dropna()
        res_spread = (df["spread"] * point).resample("1D").median().reindex(res_close.index)
        pos_spr = res_spread.where(res_spread > 0.0)
        causal_med = pos_spr.expanding(min_periods=1).median().fillna(0.0)
        closes[sym] = res_close
        spreads[sym] = res_spread.where(res_spread > 0.0, causal_med)

    if not closes:
        return pd.DataFrame(), pd.DataFrame(), latest_ts, missing

    close_df = pd.DataFrame(closes).sort_index().ffill()
    spread_df = pd.DataFrame(spreads).sort_index().ffill()
    return close_df, spread_df, latest_ts, missing


def _extract_weights(record: dict[str, Any]) -> dict[str, float]:
    raw = record.get("target_weights") or record.get("weights") or {}
    return {str(k): float(v) for k, v in raw.items()}


def _price_for_date(
    prices: pd.DataFrame,
    bar_date: str | None,
    sym: str,
    fallback: float | None = None,
) -> float | None:
    if sym not in prices.columns or prices.empty:
        return fallback
    if bar_date:
        ts = pd.Timestamp(bar_date)
        eligible = prices.loc[prices.index <= ts, sym].dropna()
        if not eligible.empty:
            val = float(eligible.iloc[-1])
            return val if np.isfinite(val) else fallback
    val = float(prices[sym].dropna().iloc[-1]) if not prices[sym].dropna().empty else np.nan
    return val if np.isfinite(val) else fallback


def build_monitoring_report(
    ledger_path: Path = Path("data/paper_ledger.jsonl"),
    data_dir: Path = Path("data"),
    prices: pd.DataFrame | None = None,
    spreads: pd.DataFrame | None = None,
    latest_bar_ts_by_symbol: dict[str, pd.Timestamp] | None = None,
    strategy: str | None = None,
    max_bar_age_hours: float = 72.0,
    slippage_spread_frac: float = 0.15,
    slippage_bps: float | None = None,
    reference_utc: pd.Timestamp | None = None,
) -> dict[str, Any]:
    """Compute structured Track 3 paper monitoring report from JSONL ledger and market quotes."""
    records = load_paper_ledger(ledger_path=ledger_path, strategy=strategy)

    missing_market: list[str] = []
    loaded_from_disk = prices is None
    if prices is None:
        prices, loaded_spreads, loaded_ts, missing_market = _load_available_d1_quotes(
            data_dir=data_dir, symbols=UNIVERSE_11
        )
        if spreads is None:
            spreads = loaded_spreads
        if latest_bar_ts_by_symbol is None:
            latest_bar_ts_by_symbol = loaded_ts
    elif latest_bar_ts_by_symbol is None and not prices.empty:
        latest_bar_ts_by_symbol = {str(c): pd.Timestamp(prices.index[-1]) for c in prices.columns}

    if reference_utc is not None:
        ref_utc = athens_to_utc(pd.Timestamp(reference_utc))
    elif loaded_from_disk:
        ref_utc = pd.Timestamp.now("UTC")
    elif not prices.empty:
        ref_utc = athens_to_utc(pd.Timestamp(prices.index[-1]))
    else:
        ref_utc = pd.Timestamp.now("UTC")

    stale_market: list[str] = []
    if latest_bar_ts_by_symbol:
        for sym, ts in latest_bar_ts_by_symbol.items():
            age_h = (ref_utc - athens_to_utc(pd.Timestamp(ts))).total_seconds() / 3600.0
            if age_h > max_bar_age_hours:
                stale_market.append(sym)

    if not records:
        return {
            "execution_mode": "paper_only",
            "live_order_submitted": False,
            "ledger_path": str(ledger_path),
            "n_records": 0,
            "strategy": strategy or "none",
            "latest_bar_date": None,
            "latest_market_date": (
                pd.Timestamp(prices.index[-1]).strftime("%Y-%m-%d") if not prices.empty else None
            ),
            "expected_vs_observed": {
                "expected_selected_symbols": [],
                "observed_selected_symbols": [],
                "schema_consistent": True,
                "signal_match": True,
                "sleeve_weights": {},
            },
            "execution_summary": [],
            "pnl_and_risk": {
                "daily_pnl": [],
                "latest_daily_pnl": 0.0,
                "cumulative_pnl": 0.0,
                "current_drawdown": 0.0,
                "max_drawdown": 0.0,
                "gross_exposure": 0.0,
                "net_exposure": 0.0,
            },
            "sleeve_attribution": {
                "sleeves": {},
                "asset_attribution": {},
                "max_single_asset_share": 0.0,
            },
            "rejections_and_data_quality": {
                "total_rejected_signals": 0,
                "rejection_reason_counts": {},
                "rejected_breakdown": {
                    "by_symbol": {},
                    "by_reason": {},
                    "by_date": {},
                    "by_sleeve": {},
                },
                "recent_rejections": [],
                "news_blocked_count": 0,
                "spread_blocked_count": 0,
                "stale_data_count": len(stale_market),
                "stale_symbols": sorted(stale_market),
                "current_stale_symbols": sorted(stale_market),
                "historical_stale_events": [],
                "missing_data_count": len(missing_market),
                "missing_symbols": sorted(missing_market),
            },
        }

    # Deduplicate ledger records by keeping the latest record per bar_date (AUD-004)
    dedup_by_date: dict[str, dict[str, Any]] = {}
    for idx, rec in enumerate(records):
        bd = str(rec.get("bar_date") or f"__no_date_{idx}")
        dedup_by_date[bd] = rec
    eval_records = list(dedup_by_date.values())

    # Compute daily & cumulative PnL, drawdown, and attribution across deduplicated records
    daily_pnl: list[dict[str, Any]] = []
    asset_pnl: dict[str, float] = {}
    sleeve_pnl: dict[str, float] = {}
    equity = 1.0
    peak_equity = 1.0
    max_dd = 0.0
    prev_weights: dict[str, float] = {}

    for i in range(len(eval_records)):
        rec = eval_records[i]
        w_cur = _extract_weights(rec)
        cur_date = rec.get("bar_date")
        next_rec = eval_records[i + 1] if i + 1 < len(eval_records) else None
        next_date = next_rec.get("bar_date") if next_rec is not None else None

        # Only compute return if there is a next record or newer market bar
        if next_rec is None and (
            prices.empty or (cur_date and pd.Timestamp(prices.index[-1]) <= pd.Timestamp(cur_date))
        ):
            continue

        gross_ret = 0.0
        cost_ret = 0.0
        rec_prices = rec.get("latest_prices") or {}
        rec_spreads = rec.get("current_spreads") or {}

        for sym, w in w_cur.items():
            if abs(w) <= 1e-12:
                continue
            p0 = _price_for_date(prices, cur_date, sym, fallback=rec_prices.get(sym))
            p1 = _price_for_date(prices, next_date, sym, fallback=None)
            if p0 is None or p1 is None or p0 <= 0.0:
                continue
            sym_ret = (p1 / p0) - 1.0
            contrib = w * sym_ret
            gross_ret += contrib
            asset_pnl[sym] = asset_pnl.get(sym, 0.0) + contrib

        for sym in sorted(set(w_cur.keys()) | set(prev_weights.keys())):
            dw = abs(w_cur.get(sym, 0.0) - prev_weights.get(sym, 0.0))
            if dw <= 1e-12:
                continue
            p0 = _price_for_date(prices, cur_date, sym, fallback=rec_prices.get(sym))
            if p0 is None or p0 <= 0.0:
                continue
            spr_px = rec_spreads.get(sym)
            if (
                spr_px is None
                and spreads is not None
                and sym in spreads.columns
                and not spreads.empty
            ):
                spr_px = float(spreads[sym].iloc[-1])
            spr_cost = (float(spr_px) / p0) * 0.5 if spr_px is not None else 0.0
            if slippage_bps is not None:
                slip_cost = float(slippage_bps) / 10000.0
            else:
                slip_cost = (
                    ((float(spr_px) / p0) * float(slippage_spread_frac))
                    if spr_px is not None
                    else 0.0
                )
            cost_ret += dw * (spr_cost + slip_cost)

        prev_weights = dict(w_cur)

        net_ret = gross_ret - cost_ret
        equity *= 1.0 + net_ret
        peak_equity = max(peak_equity, equity)
        dd = (equity / peak_equity) - 1.0
        max_dd = min(max_dd, dd)

        # Attribute period return strictly using actual_deployed_sleeve_exposure (AUD-004)
        if "actual_deployed_sleeve_exposure" in rec:
            sw = rec["actual_deployed_sleeve_exposure"] or {}
        else:
            sw = rec.get("sleeve_weights") or {str(rec.get("strategy", "default")): 1.0}
        sw_sum = sum(abs(float(v)) for v in sw.values())
        if sw_sum > 1e-12:
            for sl_name, sl_w in sw.items():
                sleeve_pnl[sl_name] = sleeve_pnl.get(sl_name, 0.0) + net_ret * (
                    abs(float(sl_w)) / sw_sum
                )

        daily_pnl.append(
            {
                "bar_date": next_date
                or (
                    pd.Timestamp(prices.index[-1]).strftime("%Y-%m-%d")
                    if not prices.empty
                    else cur_date
                ),
                "gross_ret": round(gross_ret, 8),
                "cost": round(cost_ret, 8),
                "net_ret": round(net_ret, 8),
                "equity": round(equity, 8),
                "drawdown": round(dd, 8),
            }
        )

    latest = eval_records[-1]
    latest_weights = _extract_weights(latest)
    latest_gross = float(sum(abs(v) for v in latest_weights.values()))
    latest_net = float(sum(latest_weights.values()))
    observed_selected = sorted([sym for sym, w in latest_weights.items() if abs(w) > 1e-12])
    expected_selected = sorted(
        [str(s) for s in (latest.get("selected_symbols") or observed_selected)]
    )

    # Execution summary on latest record vs latest market quotes
    exec_summary: list[dict[str, Any]] = []
    rec_prices = latest.get("latest_prices") or {}
    rec_spreads = latest.get("current_spreads") or {}
    for sym in sorted(set(latest_weights.keys()) | set(observed_selected)):
        w = latest_weights.get(sym, 0.0)
        if abs(w) <= 1e-12:
            continue
        tgt_px = rec_prices.get(sym)
        if tgt_px is None:
            tgt_px = _price_for_date(prices, latest.get("bar_date"), sym)
        mkt_px = _price_for_date(prices, None, sym, fallback=tgt_px)
        spr = rec_spreads.get(sym)
        if spr is None and spreads is not None and sym in spreads.columns and not spreads.empty:
            spr = float(spreads[sym].iloc[-1])
        spr_val = float(spr) if spr is not None else 0.0
        if slippage_bps is not None:
            slip_px = (
                float(mkt_px) * (float(slippage_bps) / 10000.0) if mkt_px is not None else 0.0
            )
        else:
            slip_px = spr_val * float(slippage_spread_frac)
        if mkt_px is not None:
            if w > 0:
                # Long entry at Ask = Bid + spread (+ slippage)
                sim_exec_px = float(mkt_px) + spr_val + slip_px
            else:
                # Short entry at Bid (- slippage)
                sim_exec_px = float(mkt_px) - slip_px
        else:
            sim_exec_px = None
        exec_summary.append(
            {
                "symbol": sym,
                "target_weight": round(w, 8),
                "target_price": round(float(tgt_px), 6) if tgt_px is not None else None,
                "simulated_exec_price": round(sim_exec_px, 6) if sim_exec_px is not None else None,
                "spread": round(float(spr), 6) if spr is not None else None,
                "slippage_est": round(slip_px, 6),
            }
        )

    # Rejection & data quality aggregation
    reason_counts: Counter[str] = Counter()
    by_symbol: Counter[str] = Counter()
    by_reason: Counter[str] = Counter()
    by_date: Counter[str] = Counter()
    by_sleeve: Counter[str] = Counter()
    all_rejections: list[dict[str, Any]] = []
    news_blocked_count = 0
    spread_blocked_count = 0
    ledger_stale: set[str] = set()
    ledger_missing: set[str] = set()

    for rec in records:
        rec_date = str(rec.get("bar_date") or "unknown")
        if rec.get("news_blocked"):
            news_blocked_count += 1
        spread_blocked_count += len(rec.get("spread_blocked_symbols") or [])
        for sym in rec.get("stale_symbols") or []:
            ledger_stale.add(str(sym))
        for sym in rec.get("missing_symbols") or []:
            ledger_missing.add(str(sym))
        for rej in rec.get("rejected_signals") or []:
            reason = str(rej.get("reason", "unknown"))
            sym_name = str(rej.get("symbol", "unknown"))
            sleeve_name = str(rej.get("sleeve", "unknown"))
            rej_date = str(rej.get("date") or rec_date)
            reason_counts[reason] += 1
            by_symbol[sym_name] += 1
            by_reason[reason] += 1
            by_date[rej_date] += 1
            by_sleeve[sleeve_name] += 1
            all_rejections.append(rej)

    current_stale_symbols = sorted(stale_market)
    historical_stale_events = sorted(ledger_stale)
    combined_missing = sorted(ledger_missing | set(missing_market))

    tot_asset_pnl = sum(abs(v) for v in asset_pnl.values())
    max_asset_share = (
        max(abs(v) for v in asset_pnl.values()) / tot_asset_pnl if tot_asset_pnl > 1e-12 else 0.0
    )
    latest_sw = latest.get("sleeve_weights") or {str(latest.get("strategy", "default")): 1.0}
    latest_deployed = latest.get("actual_deployed_sleeve_exposure") or latest_sw
    sleeves_out = {
        sl: {
            "latest_weight": round(float(latest_sw.get(sl, 0.0)), 8),
            "latest_deployed_exposure": round(float(latest_deployed.get(sl, 0.0)), 8),
            "attributed_pnl": round(float(sleeve_pnl.get(sl, 0.0)), 8),
        }
        for sl in sorted(
            set(latest_sw.keys()) | set(latest_deployed.keys()) | set(sleeve_pnl.keys())
        )
    }

    latest_dd = daily_pnl[-1]["drawdown"] if daily_pnl else 0.0
    latest_daily = daily_pnl[-1]["net_ret"] if daily_pnl else 0.0

    return {
        "execution_mode": "paper_only",
        "live_order_submitted": False,
        "ledger_path": str(ledger_path),
        "n_records": len(records),
        "n_unique_dates": len(eval_records),
        "strategy": str(latest.get("strategy", "unknown")),
        "latest_bar_date": latest.get("bar_date"),
        "latest_as_of_utc": latest.get("as_of_utc"),
        "latest_market_date": (
            pd.Timestamp(prices.index[-1]).strftime("%Y-%m-%d") if not prices.empty else None
        ),
        "expected_vs_observed": {
            "expected_selected_symbols": expected_selected,
            "observed_selected_symbols": observed_selected,
            "schema_consistent": expected_selected == observed_selected,
            "signal_match": expected_selected == observed_selected,
            "sleeve_weights": latest_sw,
        },
        "execution_summary": exec_summary,
        "pnl_and_risk": {
            "daily_pnl": daily_pnl,
            "latest_daily_pnl": round(latest_daily, 8),
            "cumulative_pnl": round(equity - 1.0, 8),
            "current_drawdown": round(latest_dd, 8),
            "max_drawdown": round(max_dd, 8),
            "gross_exposure": round(latest_gross, 8),
            "net_exposure": round(latest_net, 8),
        },
        "sleeve_attribution": {
            "sleeves": sleeves_out,
            "asset_attribution": {k: round(v, 8) for k, v in sorted(asset_pnl.items())},
            "max_single_asset_share": round(max_asset_share, 8),
        },
        "rejections_and_data_quality": {
            "total_rejected_signals": len(all_rejections),
            "rejection_reason_counts": dict(reason_counts),
            "rejected_breakdown": {
                "by_symbol": dict(by_symbol),
                "by_reason": dict(by_reason),
                "by_date": dict(by_date),
                "by_sleeve": dict(by_sleeve),
            },
            "recent_rejections": all_rejections[-10:],
            "news_blocked_count": news_blocked_count,
            "spread_blocked_count": spread_blocked_count,
            "stale_data_count": len(current_stale_symbols),
            "stale_symbols": current_stale_symbols,
            "current_stale_symbols": current_stale_symbols,
            "historical_stale_events": historical_stale_events,
            "missing_data_count": len(combined_missing),
            "missing_symbols": combined_missing,
        },
    }
