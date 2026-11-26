"""Causal, deterministic Paper Signal & Risk Engine for D1 LO_Top2_VolTgt10.

Never submits live orders: outputs target weights and diagnostics for paper/signal logging only.
All calculations at bar `t` depend strictly on observations up to and including bar `t`.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from market_behavior_lab.portfolio import (
    CrossSectionalConfig,
    NewsBlackoutGate,
    compute_cross_sectional_weights,
)

BROKER_TIMEZONE = "Europe/Athens"

UNIVERSE_11: tuple[str, ...] = (
    "XAUUSD",
    "XAGUSD",
    "EURUSD",
    "USDJPY",
    "GBPJPY",
    "GER40",
    "USA100",
    "USA500",
    "USOIL.S",
    "BTCUSD",
    "ETHUSD",
)

ASSET_CLASS_MAP: dict[str, str] = {
    "XAUUSD": "METALS",
    "XAGUSD": "METALS",
    "EURUSD": "FX",
    "USDJPY": "FX",
    "GBPJPY": "FX",
    "GER40": "INDICES",
    "USA100": "INDICES",
    "USA500": "INDICES",
    "USOIL.S": "ENERGY",
    "BTCUSD": "CRYPTO",
    "ETHUSD": "CRYPTO",
}


@dataclass(frozen=True)
class SignalEngineConfig:
    """Configuration for the causal D1 LO_Top2_VolTgt10 paper signal & risk engine."""

    top_k: int = 2
    mom_lookback: int = 20
    vol_lookback: int = 20
    vol_target: float = 0.10
    max_leverage: float = 1.0
    long_only: bool = True
    positive_mom_only: bool = False
    periods_per_year: int = 252
    max_fx_weight: float | None = None
    asset_class_caps: dict[str, float] | None = None
    news_window_minutes: int = 15
    max_spread_mult: float = 1.2
    spread_lookback: int = 20


class SpreadGate:
    """Causal spread gate blocking symbols when current spread > mult * rolling median."""

    def __init__(self, max_spread_mult: float = 1.2, lookback: int = 20) -> None:
        if max_spread_mult <= 0:
            raise ValueError(f"max_spread_mult must be positive, got {max_spread_mult}")
        if lookback < 1:
            raise ValueError(f"lookback must be >= 1, got {lookback}")
        self.max_spread_mult = float(max_spread_mult)
        self.lookback = int(lookback)

    def rolling_median(self, spreads: pd.DataFrame) -> pd.DataFrame:
        """Compute strictly causal rolling median spread over prior `lookback` bars."""
        return spreads.shift(1).rolling(self.lookback, min_periods=1).median()

    def is_allowed(self, current_spread: float, med: float | None) -> bool:
        """Return True if current_spread <= max_spread_mult * med + 1e-9 (IEEE-754 safe)."""
        if med is None or not np.isfinite(med) or float(med) <= 0.0:
            return True
        if not np.isfinite(current_spread):
            return True
        return float(current_spread) <= float(self.max_spread_mult) * float(med) + 1e-9

    def is_blocked_df(self, spreads: pd.DataFrame) -> pd.DataFrame:
        """Return boolean DataFrame where True indicates spread exceeds allowed multiple."""
        if spreads.empty:
            return pd.DataFrame(False, index=spreads.index, columns=spreads.columns, dtype=bool)
        med = self.rolling_median(spreads)
        blocked = (med > 0.0) & (spreads > (self.max_spread_mult * med + 1e-9))
        return blocked.fillna(False)

    def evaluate_latest(
        self, spreads: pd.DataFrame
    ) -> tuple[dict[str, bool], dict[str, float | None], dict[str, float | None]]:
        """Evaluate spread gate on the latest bar and return (blocked, current, median)."""
        if spreads.empty:
            return {}, {}, {}
        med_df = self.rolling_median(spreads)
        blocked_df = self.is_blocked_df(spreads)
        last_cur = spreads.iloc[-1]
        last_med = med_df.iloc[-1]
        last_blk = blocked_df.iloc[-1]

        blocked_map = {str(col): bool(last_blk[col]) for col in spreads.columns}
        cur_map = {
            str(col): (float(last_cur[col]) if np.isfinite(last_cur[col]) else None)
            for col in spreads.columns
        }
        med_map = {
            str(col): (float(last_med[col]) if np.isfinite(last_med[col]) else None)
            for col in spreads.columns
        }
        return blocked_map, cur_map, med_map


def athens_to_utc(ts: pd.Timestamp) -> pd.Timestamp:
    """Convert a naive or tz-aware broker timestamp (Europe/Athens) to UTC."""
    if ts.tzinfo is None:
        return ts.tz_localize(
            BROKER_TIMEZONE, ambiguous=True, nonexistent="shift_forward"
        ).tz_convert("UTC")
    return ts.tz_convert("UTC")


def apply_asset_class_caps(
    weights: pd.Series,
    max_fx_weight: float | None = None,
    asset_class_caps: dict[str, float] | None = None,
    asset_class_map: dict[str, str] = ASSET_CLASS_MAP,
) -> pd.Series:
    """Scale down weights within any asset class exceeding its gross weight cap."""
    out = weights.astype(float).copy()
    caps: dict[str, float] = dict(asset_class_caps) if asset_class_caps else {}
    if max_fx_weight is not None:
        caps["FX"] = float(max_fx_weight)

    for asset_cls, cap in caps.items():
        if cap < 0.0:
            raise ValueError(f"Asset class cap for {asset_cls} must be >= 0, got {cap}")
        cls_syms = [s for s in out.index if asset_class_map.get(str(s)) == asset_cls]
        if not cls_syms:
            continue
        cls_gross = float(out.loc[cls_syms].abs().sum())
        if cls_gross > cap and cls_gross > 1e-12:
            out.loc[cls_syms] = out.loc[cls_syms] * (cap / cls_gross)
    return out


def _load_spec_point(spec_path: Path) -> float:
    """Load `point` value from an MT5 `*_spec.csv` file."""
    spec_df = pd.read_csv(spec_path)
    spec_map = dict(zip(spec_df["key"], spec_df["value"], strict=False))
    return float(spec_map["point"])


def load_d1_universe_from_m1(
    data_dir: Path = Path("data"),
    symbols: Sequence[str] = UNIVERSE_11,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Timestamp]:
    """Load local `*_M1.csv` and `*_spec.csv`, resample to synchronous D1 close & spread.

    Returns `(close_df, spread_df, latest_m1_athens_ts)` where `spread_df` is in price units
    (`spread_points * point`) and `latest_m1_athens_ts` is the latest M1 timestamp on the
    final synchronous trading day (in naive `Europe/Athens` broker server time).
    """
    closes: dict[str, pd.Series] = {}
    spreads: dict[str, pd.Series] = {}
    latest_m1_per_sym: list[pd.Timestamp] = []

    for sym in symbols:
        m1_path = data_dir / f"{sym}_M1.csv"
        spec_path = data_dir / f"{sym}_spec.csv"
        if not m1_path.exists():
            raise FileNotFoundError(f"Missing M1 data file: {m1_path}")
        if not spec_path.exists():
            raise FileNotFoundError(f"Missing spec file: {spec_path}")

        point = _load_spec_point(spec_path)
        df = pd.read_csv(m1_path, usecols=["time", "close", "spread"])
        df["time"] = pd.to_datetime(df["time"], unit="s")
        df = df.drop_duplicates("time").set_index("time").sort_index()
        latest_m1_per_sym.append(pd.Timestamp(df.index[-1]))

        res_close = df["close"].resample("1D").last().dropna()
        res_spread = (df["spread"] * point).resample("1D").median().reindex(res_close.index)
        # Causal positive-spread fallback using expanding median of prior positive observations
        pos_spread = res_spread.where(res_spread > 0.0)
        causal_med = pos_spread.expanding(min_periods=1).median().fillna(0.0)
        res_spread_eff = res_spread.where(res_spread > 0.0, causal_med)

        closes[sym] = res_close
        spreads[sym] = res_spread_eff

    close_raw = pd.DataFrame(closes).sort_index()
    spread_raw = pd.DataFrame(spreads).sort_index()
    valid_idx = close_raw.dropna().index
    if len(valid_idx) == 0:
        raise ValueError(f"No synchronous D1 bars found across symbols {list(symbols)}")

    close_df = close_raw.loc[valid_idx].copy()
    spread_df = spread_raw.loc[valid_idx].copy()
    latest_m1_ts = min(latest_m1_per_sym) if latest_m1_per_sym else pd.Timestamp(valid_idx[-1])
    return close_df, spread_df, latest_m1_ts


def _series_to_clean_dict(series: pd.Series) -> dict[str, float | None]:
    return {
        str(k): (round(float(v), 8) if np.isfinite(v) else None)
        for k, v in series.items()
    }


def collect_provenance(
    data_dir: Path,
    config_path: Path | None = None,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Collect git, config, dataset, and engine provenance metadata for auditability."""
    cwd = str(repo_root) if repo_root is not None else None

    git_sha = "unknown"
    try:
        sha_res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
        if sha_res.stdout.strip():
            git_sha = sha_res.stdout.strip()
    except Exception:
        pass

    git_dirty = False
    git_diff_hash: str | None = None
    try:
        status_res = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
        git_dirty = bool(status_res.stdout.strip())
        if git_dirty:
            diff_res = subprocess.run(
                ["git", "diff"],
                cwd=cwd,
                capture_output=True,
                text=True,
                check=True,
                timeout=5,
            )
            if diff_res.stdout:
                git_diff_hash = hashlib.sha256(diff_res.stdout.encode("utf-8")).hexdigest()
    except Exception:
        pass

    base_dir = repo_root if repo_root is not None else Path(".")
    resolved_cfg: Path | None = None
    if config_path is not None and config_path.exists():
        resolved_cfg = config_path
    elif (base_dir / "configs/local.yaml").exists():
        resolved_cfg = base_dir / "configs/local.yaml"
    elif (base_dir / "configs/local.example.yaml").exists():
        resolved_cfg = base_dir / "configs/local.example.yaml"

    config_hash: str | None = None
    if resolved_cfg is not None:
        config_hash = hashlib.sha256(resolved_cfg.read_bytes()).hexdigest()

    fp_hasher = hashlib.sha256()
    if data_dir.exists():
        files = sorted(
            [*data_dir.glob("*_M1.csv"), *data_dir.glob("*_spec.csv")],
            key=lambda p: p.name,
        )
        for p in files:
            st = p.stat()
            header = ""
            try:
                with p.open("r", encoding="utf-8", errors="replace") as fh:
                    header = fh.readline().strip()
            except OSError:
                header = ""
            fp_hasher.update(f"{p.name}:{st.st_size}:{st.st_mtime_ns}:{header}\n".encode())
    dataset_fingerprint = fp_hasher.hexdigest()

    return {
        "git_sha": git_sha,
        "git_dirty": git_dirty,
        "git_diff_hash": git_diff_hash,
        "config_hash": config_hash,
        "dataset_fingerprint": dataset_fingerprint,
        "engine_version": "0.1.0",
        "signal_generated_at_utc": pd.Timestamp.now("UTC").isoformat(),
    }


def write_paper_ledger(
    record: dict[str, Any],
    ledger_path: Path = Path("data/paper_ledger.jsonl"),
) -> Path:
    """Append a single paper-signal record as one JSON line to `ledger_path`."""
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    with ledger_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
    return ledger_path


def generate_paper_signals(
    prices: pd.DataFrame | None = None,
    spreads: pd.DataFrame | None = None,
    as_of_athens: pd.Timestamp | None = None,
    data_dir: Path = Path("data"),
    calendar_path: Path | None = None,
    config: SignalEngineConfig = SignalEngineConfig(),
    ledger_path: Path | None = Path("data/paper_ledger.jsonl"),
    write_ledger: bool = False,
) -> dict[str, Any]:
    """Run the causal D1 LO_Top2_VolTgt10 signal & risk engine and optionally log to JSONL.

    Strictly causal: only observations up to the final bar in `prices` / `spreads` are used.
    Never submits live orders (`execution_mode="paper_only"`, `live_order_submitted=False`).
    """
    if prices is None:
        prices, loaded_spreads, loaded_ts = load_d1_universe_from_m1(
            data_dir=data_dir, symbols=UNIVERSE_11
        )
        if spreads is None:
            spreads = loaded_spreads
        if as_of_athens is None:
            as_of_athens = loaded_ts
    elif as_of_athens is None:
        as_of_athens = pd.Timestamp(prices.index[-1])

    if prices.empty:
        raise ValueError("Cannot generate signals from empty price DataFrame.")

    cs_cfg = CrossSectionalConfig(
        top_k=config.top_k,
        mom_lookback=config.mom_lookback,
        vol_lookback=config.vol_lookback,
        vol_target=config.vol_target,
        max_leverage=config.max_leverage,
        long_only=config.long_only,
        positive_mom_only=config.positive_mom_only,
        periods_per_year=config.periods_per_year,
    )
    weight_df = compute_cross_sectional_weights(prices, cs_cfg)
    target_w = weight_df.iloc[-1].copy()

    # Causal diagnostics at latest bar
    rets = prices.pct_change()
    ann_factor = np.sqrt(float(config.periods_per_year))
    vol_df = rets.rolling(config.vol_lookback, min_periods=config.vol_lookback).std() * ann_factor
    mom_df = prices.pct_change(config.mom_lookback)
    score_df = mom_df / vol_df.replace(0.0, np.nan)

    # Optional FX / asset-class cap (scales down only)
    target_w = apply_asset_class_caps(
        target_w,
        max_fx_weight=config.max_fx_weight,
        asset_class_caps=config.asset_class_caps,
    )

    # NewsBlackoutGate (Europe/Athens broker time -> UTC)
    as_of_utc = athens_to_utc(pd.Timestamp(as_of_athens))
    resolved_cal = calendar_path if calendar_path is not None else (data_dir / "calendar.csv")
    news_blocked = False
    if resolved_cal.exists():
        news_gate = NewsBlackoutGate.from_calendar_csv(
            resolved_cal,
            currency="USD",
            min_importance=3,
            window_minutes=config.news_window_minutes,
        )
        news_blocked = bool(news_gate.is_blocked(pd.DatetimeIndex([as_of_utc]))[0])

    if news_blocked:
        target_w[:] = 0.0

    # SpreadGate (causal rolling median spread)
    spread_blocked_symbols: list[str] = []
    current_spreads: dict[str, float | None] = {}
    rolling_median_spreads: dict[str, float | None] = {}
    if spreads is not None and not spreads.empty:
        aligned_spreads = spreads.reindex(index=prices.index, columns=prices.columns)
        sg = SpreadGate(max_spread_mult=config.max_spread_mult, lookback=config.spread_lookback)
        blk_map, current_spreads, rolling_median_spreads = sg.evaluate_latest(aligned_spreads)
        for sym, is_blk in blk_map.items():
            if is_blk:
                spread_blocked_symbols.append(sym)
                target_w.loc[sym] = 0.0

    # Defensive gross leverage cap <= max_leverage
    gross_lev = float(target_w.abs().sum())
    if gross_lev > config.max_leverage and gross_lev > 1e-12:
        target_w = target_w * (config.max_leverage / gross_lev)
        gross_lev = float(target_w.abs().sum())

    selected_symbols = [str(sym) for sym, w in target_w.items() if float(w) > 0.0]

    record: dict[str, Any] = {
        "strategy": "D1_LO_Top2_VolTgt10",
        "execution_mode": "paper_only",
        "live_order_submitted": False,
        "as_of_athens": pd.Timestamp(as_of_athens).isoformat(),
        "as_of_utc": as_of_utc.isoformat(),
        "bar_date": pd.Timestamp(prices.index[-1]).strftime("%Y-%m-%d"),
        "n_bars": int(len(prices)),
        "universe": [str(c) for c in prices.columns],
        "selected_symbols": selected_symbols,
        "weights": {str(k): round(float(v), 8) for k, v in target_w.items()},
        "gross_leverage": round(gross_lev, 8),
        "news_blocked": news_blocked,
        "spread_blocked_symbols": sorted(spread_blocked_symbols),
        "scores": _series_to_clean_dict(score_df.iloc[-1]),
        "annualized_vols": _series_to_clean_dict(vol_df.iloc[-1]),
        "momentum_20d": _series_to_clean_dict(mom_df.iloc[-1]),
        "current_spreads": current_spreads,
        "rolling_median_spreads": rolling_median_spreads,
        "provenance": collect_provenance(data_dir=data_dir),
        "config": asdict(config),
    }

    if write_ledger and ledger_path is not None:
        write_paper_ledger(record, ledger_path=ledger_path)

    return record
