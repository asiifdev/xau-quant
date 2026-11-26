"""Batch discovery, SHA-256 verification, immutable raw archiving, and Parquet ingestion."""

from __future__ import annotations

import hashlib
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import polars as pl

from market_behavior_lab.config import MBLConfig
from market_behavior_lab.schema import (
    RAW_POLARS_SCHEMA,
    BatchManifest,
    normalize_and_annotate,
)


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _init_registry(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS batches (
            batch_id TEXT PRIMARY KEY,
            broker_server TEXT NOT NULL,
            symbol TEXT NOT NULL,
            source_sha256 TEXT NOT NULL,
            row_count INTEGER NOT NULL,
            first_tick_time_msc INTEGER,
            last_tick_time_msc INTEGER,
            ingested_at_utc TEXT NOT NULL,
            status TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def _is_batch_committed(conn: sqlite3.Connection, batch_id: str, source_sha256: str) -> bool:
    cur = conn.execute(
        "SELECT source_sha256, status FROM batches WHERE batch_id = ?",
        (batch_id,),
    )
    row = cur.fetchone()
    if row is None:
        return False
    return row[0] == source_sha256 and row[1] == "committed"


def _quarantine(src: Path, quarantine_dir: Path, reason: str) -> None:
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    dest = quarantine_dir / src.name
    if not dest.exists():
        shutil.copy2(src, dest)
    (quarantine_dir / f"{src.name}.reason.txt").write_text(reason, encoding="utf-8")


def ingest_all_batches(cfg: MBLConfig, dry_run: bool = False) -> dict[str, Any]:
    """Discover completed manifests in mt5_export_dir, validate, archive, and write Parquet."""
    export_dir = cfg.paths.mt5_export_dir
    raw_dir = cfg.paths.raw_dir
    lake_dir = cfg.paths.lake_dir
    quarantine_dir = cfg.paths.metadata_dir / "quarantine"
    conn = _init_registry(cfg.paths.metadata_dir / "registry.sqlite")

    summary: dict[str, Any] = {
        "discovered": 0,
        "committed": 0,
        "skipped_existing": 0,
        "quarantined": 0,
        "rows_ingested": 0,
        "errors": [],
    }

    if not export_dir.exists():
        summary["errors"].append(f"mt5_export_dir does not exist: {export_dir}")
        conn.close()
        return summary

    manifest_paths = sorted(export_dir.glob("*.manifest.json"))
    for mpath in manifest_paths:
        if mpath.name.endswith(".tmp"):
            continue
        summary["discovered"] += 1
        try:
            manifest = BatchManifest.model_validate_json(mpath.read_text(encoding="utf-8"))
        except Exception as exc:
            summary["quarantined"] += 1
            _quarantine(mpath, quarantine_dir, f"invalid_manifest: {exc}")
            continue

        if manifest.status != "complete":
            continue

        csv_path = mpath.parent / manifest.file_name
        if not csv_path.exists() or csv_path.name.endswith(".tmp"):
            summary["quarantined"] += 1
            _quarantine(mpath, quarantine_dir, f"missing_csv: {manifest.file_name}")
            continue

        actual_sha = sha256_file(csv_path)
        if actual_sha != manifest.sha256:
            summary["quarantined"] += 1
            _quarantine(
                csv_path, quarantine_dir, f"sha256_mismatch: {actual_sha} != {manifest.sha256}"
            )
            continue

        if _is_batch_committed(conn, manifest.batch_id, actual_sha):
            summary["skipped_existing"] += 1
            continue

        df_raw = pl.read_csv(
            csv_path,
            schema_overrides=RAW_POLARS_SCHEMA,
            null_values=["", "NA", "null"],
        )
        if df_raw.height != manifest.row_count:
            summary["quarantined"] += 1
            _quarantine(
                csv_path,
                quarantine_dir,
                f"row_count_mismatch: {df_raw.height} != {manifest.row_count}",
            )
            continue

        if dry_run:
            summary["committed"] += 1
            summary["rows_ingested"] += df_raw.height
            continue

        # Archive raw CSV + manifest immutably
        arch_dir = raw_dir / manifest.broker_server / manifest.symbol
        arch_dir.mkdir(parents=True, exist_ok=True)
        if cfg.storage.preserve_raw_files:
            for src_file in (csv_path, mpath):
                dst_file = arch_dir / src_file.name
                if not dst_file.exists():
                    shutil.copy2(src_file, dst_file)

        now_utc = datetime.now(UTC)
        df_norm = normalize_and_annotate(
            df_raw,
            source_file=str(arch_dir / csv_path.name),
            source_sha256=actual_sha,
            source_time_basis=manifest.source_time_basis,
            server_utc_offset_minutes=manifest.server_utc_offset_minutes,
            ingested_at_utc=now_utc,
        )

        # Partition by broker_server / symbol / date (explicitly labeled if UTC unknown)
        date_prefix = "event_date_utc" if manifest.source_time_basis == "utc" else "source_date"
        for (date_val,), part_df in df_norm.partition_by("source_date", as_dict=True).items():
            part_dir = (
                lake_dir
                / "ticks"
                / f"broker_server={manifest.broker_server}"
                / f"symbol={manifest.symbol}"
                / f"{date_prefix}={date_val}"
            )
            part_dir.mkdir(parents=True, exist_ok=True)
            out_pq = part_dir / f"{manifest.batch_id}.parquet"
            part_df.write_parquet(out_pq, compression=cfg.storage.parquet_compression)

        conn.execute(
            """
            INSERT OR REPLACE INTO batches
            (batch_id, broker_server, symbol, source_sha256, row_count,
             first_tick_time_msc, last_tick_time_msc, ingested_at_utc, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                manifest.batch_id,
                manifest.broker_server,
                manifest.symbol,
                actual_sha,
                df_raw.height,
                manifest.first_tick_time_msc,
                manifest.last_tick_time_msc,
                now_utc.isoformat(),
                "committed",
            ),
        )
        conn.commit()
        summary["committed"] += 1
        summary["rows_ingested"] += df_raw.height

    conn.close()
    return summary
