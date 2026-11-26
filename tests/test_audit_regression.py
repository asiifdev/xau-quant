"""Regression tests for engineering audit P0 fixes and data-integrity invariants."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import polars as pl
import pytest
import yaml

from market_behavior_lab.config import MBLConfig, TimeConfig, load_config
from market_behavior_lab.datasets import (
    load_reconciled_ticks,
    reconcile_tick_overlaps,
    resolve_event_time_utc,
)
from market_behavior_lab.ingestion import ingest_all_batches, sha256_file
from market_behavior_lab.portfolio import (
    CrossSectionalConfig,
    compute_cross_sectional_weights,
    simulate_portfolio,
)
from market_behavior_lab.schema import RAW_TICK_COLUMNS


def _make_config(tmp_path: Path, time_cfg: dict | None = None) -> MBLConfig:
    export_dir = tmp_path / "mt5_export"
    export_dir.mkdir(parents=True, exist_ok=True)
    cfg_data = {
        "paths": {
            "mt5_export_dir": str(export_dir),
            "raw_dir": str(tmp_path / "raw"),
            "lake_dir": str(tmp_path / "lake"),
            "metadata_dir": str(tmp_path / "metadata"),
            "reports_dir": str(tmp_path / "reports"),
        },
        "time": time_cfg or {"source_time_basis": "unknown", "server_utc_offset_minutes": None},
    }
    cfg_path = tmp_path / "local.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg_data), encoding="utf-8")
    return load_config(cfg_path)


def _write_batch(
    export_dir: Path,
    batch_id: str,
    rows: list[tuple[int, float, float, float, int, float, int]],
    capture_mode: str = "incremental_poll",
    created_at_utc: str = "2026-11-26T00:00:00Z",
) -> tuple[Path, Path]:
    csv_name = f"{batch_id}.csv"
    csv_path = export_dir / csv_name
    lines = [",".join(RAW_TICK_COLUMNS)]
    for time_msc, bid, ask, last, vol, vol_real, flags in rows:
        sec = time_msc // 1000
        lines.append(
            f"mt5_tick_v1,{batch_id},Broker-Demo,XAUUSD,{sec},{time_msc},"
            f"{bid:.8f},{ask:.8f},{last:.8f},{vol},{vol_real:.8f},{flags},0.1.0"
        )
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    manifest = {
        "manifest_schema": "mbl_batch_manifest_v1",
        "batch_id": batch_id,
        "collector_version": "0.1.0",
        "terminal_build": "4620",
        "broker_server": "Broker-Demo",
        "symbol": "XAUUSD",
        "requested_from_msc": rows[0][0],
        "requested_to_msc": rows[-1][0],
        "first_tick_time_msc": rows[0][0],
        "last_tick_time_msc": rows[-1][0],
        "row_count": len(rows),
        "file_name": csv_name,
        "sha256": sha256_file(csv_path),
        "capture_mode": capture_mode,
        "source_time_basis": "unknown",
        "server_utc_offset_minutes": None,
        "created_at_utc": created_at_utc,
        "status": "complete",
    }
    man_path = export_dir / f"{batch_id}.manifest.json"
    man_path.write_text(json.dumps(manifest), encoding="utf-8")
    return csv_path, man_path


def test_config_partition_by_aligned_and_timezone_validated(tmp_path: Path) -> None:
    cfg = _make_config(tmp_path, {"broker_timezone": "Europe/Athens"})
    assert cfg.storage.partition_by == ["broker_server", "symbol", "source_date"]
    assert cfg.time.broker_timezone == "Europe/Athens"

    with pytest.raises(ValueError, match="Unknown IANA timezone"):
        TimeConfig(broker_timezone="Invalid/Not_A_Zone")


def test_duplicate_timestamps_with_different_quotes_preserved(tmp_path: Path) -> None:
    cfg = _make_config(tmp_path)
    t0 = 1764115200000
    _write_batch(
        cfg.paths.mt5_export_dir,
        "batch_diff_quotes",
        [
            (t0, 2650.10, 2650.30, 0.0, 0, 0.0, 6),
            (t0, 2650.15, 2650.35, 0.0, 0, 0.0, 6),
            (t0, 2650.20, 2650.40, 0.0, 0, 0.0, 6),
        ],
    )
    summary = ingest_all_batches(cfg)
    assert summary["committed"] == 1
    assert summary["rows_ingested"] == 3

    reconciled = load_reconciled_ticks(cfg.paths.lake_dir, symbol="XAUUSD")
    assert reconciled.height == 3
    assert reconciled["bid"].to_list() == [2650.10, 2650.15, 2650.20]


def test_identical_ticks_in_overlapping_batches_reconciled_without_dropping_intra_batch(
    tmp_path: Path,
) -> None:
    cfg = _make_config(tmp_path)
    t0 = 1764115200000
    t1 = t0 + 1000
    t2 = t0 + 2000

    # Batch 1: two identical ticks at t0 (intra-batch) + one tick at t1
    _write_batch(
        cfg.paths.mt5_export_dir,
        "inc_001",
        [
            (t0, 2650.00, 2650.20, 0.0, 0, 0.0, 6),
            (t0, 2650.00, 2650.20, 0.0, 0, 0.0, 6),
            (t1, 2650.10, 2650.30, 0.0, 0, 0.0, 6),
        ],
    )
    s1 = ingest_all_batches(cfg)
    assert s1["committed"] == 1

    # Batch 2 (5s overlap): repeats the two identical ticks at t0 + t1, plus new tick at t2
    _write_batch(
        cfg.paths.mt5_export_dir,
        "inc_002",
        [
            (t0, 2650.00, 2650.20, 0.0, 0, 0.0, 6),
            (t0, 2650.00, 2650.20, 0.0, 0, 0.0, 6),
            (t1, 2650.10, 2650.30, 0.0, 0, 0.0, 6),
            (t2, 2650.25, 2650.45, 0.0, 0, 0.0, 6),
        ],
    )
    s2 = ingest_all_batches(cfg)
    assert s2["committed"] == 1

    # Raw Parquet files must remain untouched (3 + 4 = 7 raw rows)
    raw_pq = list((cfg.paths.lake_dir / "ticks").rglob("*.parquet"))
    assert len(raw_pq) == 2
    raw_total = sum(pl.read_parquet(p).height for p in raw_pq)
    assert raw_total == 7

    # Derived reconciled view: 2 intra-batch identical ticks at t0 + 1 at t1 + 1 at t2 = 4 rows
    reconciled = load_reconciled_ticks(cfg.paths.lake_dir, symbol="XAUUSD")
    assert reconciled.height == 4
    assert reconciled["event_time_msc"].to_list() == [t0, t0, t1, t2]
    assert reconciled["intra_batch_occ_rank"].to_list() == [1, 2, 1, 1]
    assert reconciled["batch_id"].to_list() == ["inc_002", "inc_002", "inc_002", "inc_002"]


def test_reconcile_tick_overlaps_empty_df() -> None:
    empty = pl.DataFrame(
        schema={
            "broker_server": pl.String,
            "symbol": pl.String,
            "batch_id": pl.String,
            "event_time_msc": pl.Int64,
            "bid": pl.Float64,
            "ask": pl.Float64,
            "last": pl.Float64,
            "volume": pl.Int64,
            "flags": pl.UInt32,
        }
    )
    out = reconcile_tick_overlaps(empty)
    assert out.height == 0
    assert "intra_batch_occ_rank" in out.columns


def test_interrupted_tmp_files_ignored_by_ingest(tmp_path: Path) -> None:
    cfg = _make_config(tmp_path)
    export_dir = cfg.paths.mt5_export_dir

    # Simulate interrupted collector writes (.csv.tmp and .manifest.json.tmp)
    (export_dir / "inc_partial.csv.tmp").write_text("partial,data\n", encoding="utf-8")
    (export_dir / "inc_partial.manifest.json.tmp").write_text('{"broken": ', encoding="utf-8")

    summary = ingest_all_batches(cfg)
    assert summary["discovered"] == 0
    assert summary["committed"] == 0
    assert summary["quarantined"] == 0


def test_corrupted_manifest_and_sha256_mismatch_quarantined_raw_preserved(tmp_path: Path) -> None:
    cfg = _make_config(tmp_path)
    export_dir = cfg.paths.mt5_export_dir

    # 1) Corrupted JSON manifest
    bad_man = export_dir / "bad_json.manifest.json"
    bad_man.write_text("{not valid json", encoding="utf-8")

    # 2) Valid manifest + tampered CSV (SHA-256 mismatch)
    csv_path, man_path = _write_batch(
        export_dir,
        "tampered_001",
        [(1764115200000, 2650.0, 2650.2, 0.0, 0, 0.0, 6)],
    )
    original_csv = csv_path.read_text(encoding="utf-8")
    csv_path.write_text(original_csv + "#corrupt\n", encoding="utf-8")

    summary = ingest_all_batches(cfg)
    assert summary["discovered"] == 2
    assert summary["committed"] == 0
    assert summary["quarantined"] == 2

    quarantine_dir = cfg.paths.metadata_dir / "quarantine"
    assert (quarantine_dir / "bad_json.manifest.json.reason.txt").exists()
    assert (quarantine_dir / "tampered_001.csv.reason.txt").exists()
    # Original source files in export_dir are preserved (quarantine copies, does not delete)
    assert bad_man.exists()
    assert csv_path.exists()
    assert man_path.exists()


def test_timezone_and_dst_boundaries_europe_athens(tmp_path: Path) -> None:
    cfg = _make_config(tmp_path, {"broker_timezone": "Europe/Athens"})

    # Winter (EET = UTC+2): 2026-03-29 00:30:00 wall-clock -> 2026-03-28 22:30:00 UTC
    winter_wall_ms = int(datetime(2026, 3, 29, 0, 30, 0, tzinfo=UTC).timestamp() * 1000)
    # Summer (EEST = UTC+3): 2026-03-29 04:30:00 wall-clock -> 2026-03-29 01:30:00 UTC
    summer_wall_ms = int(datetime(2026, 3, 29, 4, 30, 0, tzinfo=UTC).timestamp() * 1000)
    # Autumn fall-back back to Winter (EET = UTC+2): 2026-10-25 05:30:00 -> 2026-10-25 03:30:00 UTC
    autumn_wall_ms = int(datetime(2026, 10, 25, 5, 30, 0, tzinfo=UTC).timestamp() * 1000)

    df = pl.DataFrame(
        {
            "event_time_msc": [winter_wall_ms, summer_wall_ms, autumn_wall_ms],
            "event_time_utc": [None, None, None],
            "quality_flags": [
                ["timestamp_offset_unknown"],
                ["timestamp_offset_unknown"],
                ["timestamp_offset_unknown"],
            ],
        }
    ).with_columns(pl.col("event_time_utc").cast(pl.Datetime("ns", "UTC")))

    resolved = resolve_event_time_utc(df, cfg.time)
    utcs = resolved["event_time_utc"].to_list()
    assert utcs[0] == datetime(2026, 3, 28, 22, 30, 0, tzinfo=UTC)
    assert utcs[1] == datetime(2026, 3, 29, 1, 30, 0, tzinfo=UTC)
    assert utcs[2] == datetime(2026, 10, 25, 3, 30, 0, tzinfo=UTC)
    assert all("timestamp_offset_unknown" not in f for f in resolved["quality_flags"].to_list())


def test_missing_data_and_market_gaps_in_portfolio() -> None:
    idx = pd.date_range("2025-01-01", periods=30, freq="B", tz="UTC")
    rng = np.random.default_rng(7)
    prices = pd.DataFrame(
        {
            "XAUUSD": 2600.0 + np.cumsum(rng.normal(0.5, 2.0, size=30)),
            "BTCUSD": 90000.0 + np.cumsum(rng.normal(10.0, 200.0, size=30)),
        },
        index=idx,
    )
    # Inject a multi-day market gap (NaNs) in BTCUSD
    prices.iloc[10:15, 1] = np.nan

    cfg = CrossSectionalConfig(top_k=2, mom_lookback=5, vol_lookback=5, max_leverage=1.0)
    weights = compute_cross_sectional_weights(prices, cfg)
    assert np.isfinite(weights.values).all()
    assert (weights.abs().sum(axis=1) <= 1.0 + 1e-9).all()

    sim = simulate_portfolio(prices, weights)
    assert np.isfinite(sim["net_ret"].values).all()


def test_reconcile_distinguishes_volume_real() -> None:
    df = pl.DataFrame(
        {
            "broker_server": ["Srv", "Srv"],
            "symbol": ["XAUUSD", "XAUUSD"],
            "batch_id": ["b1", "b2"],
            "batch_row_number": [1, 1],
            "event_time_msc": [1764115200000, 1764115200000],
            "bid": [2650.0, 2650.0],
            "ask": [2650.2, 2650.2],
            "last": [0.0, 0.0],
            "volume": [1, 1],
            "volume_real": [1.0, 2.5],
            "flags": [6, 6],
            "ingested_at_utc": [
                datetime(2026, 11, 26, 0, 0, 1, tzinfo=UTC),
                datetime(2026, 11, 26, 0, 0, 2, tzinfo=UTC),
            ],
        }
    )
    out = reconcile_tick_overlaps(df)
    assert out.height == 2
    assert sorted(out["volume_real"].to_list()) == [1.0, 2.5]
