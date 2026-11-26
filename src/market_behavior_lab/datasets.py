"""Derived dataset layer: occurrence-aware overlap reconciliation and DST-aware UTC resolution.

Raw Parquet files under `data/lake/ticks/` are NEVER modified or deleted.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

from market_behavior_lab.config import TimeConfig

TICK_VALUE_COLUMNS = ["bid", "ask", "last", "volume", "volume_real", "flags"]


def reconcile_tick_overlaps(df: pl.DataFrame) -> pl.DataFrame:
    """Reconcile cross-batch overlapping ticks while preserving identical intra-batch ticks.

    Each tick within a batch receives an `intra_batch_occ_rank` (1, 2, ...) over
    `(broker_server, symbol, batch_id, time_msc, bid, ask, last, volume, flags)` ordered
    by `batch_row_number`. Cross-batch duplicates sharing the same
    `(broker_server, symbol, time_msc, bid, ask, last, volume, flags, intra_batch_occ_rank)`
    are reconciled by keeping the latest canonical batch (ordered by `ingested_at_utc`,
    `batch_id`, `batch_row_number`).
    """
    if df.height == 0:
        if "intra_batch_occ_rank" in df.columns:
            return df
        return df.with_columns(pl.lit(None).cast(pl.UInt32).alias("intra_batch_occ_rank"))

    time_col = "event_time_msc" if "event_time_msc" in df.columns else "time_msc"
    work = df
    added_row_num = False
    if "batch_row_number" not in work.columns:
        work = work.with_row_index(name="batch_row_number", offset=1)
        added_row_num = True

    group_cols = [
        c
        for c in ["broker_server", "symbol", "batch_id", time_col, *TICK_VALUE_COLUMNS]
        if c in work.columns
    ]
    work = work.with_columns(
        (pl.int_range(pl.len()).over(group_cols, order_by="batch_row_number") + 1)
        .cast(pl.UInt32)
        .alias("intra_batch_occ_rank")
    )

    order_cols = [
        c for c in ["ingested_at_utc", "batch_id", "batch_row_number"] if c in work.columns
    ]
    if order_cols:
        work = work.sort(order_cols)

    dedup_subset = [
        c
        for c in ["broker_server", "symbol", time_col, *TICK_VALUE_COLUMNS, "intra_batch_occ_rank"]
        if c in work.columns
    ]
    reconciled = work.unique(subset=dedup_subset, keep="last", maintain_order=False)

    final_sort = [
        c
        for c in ["broker_server", "symbol", time_col, "intra_batch_occ_rank", "batch_row_number"]
        if c in reconciled.columns
    ]
    if final_sort:
        reconciled = reconciled.sort(final_sort)

    if added_row_num:
        reconciled = reconciled.drop("batch_row_number")

    return reconciled


def resolve_event_time_utc(df: pl.DataFrame, time_cfg: TimeConfig) -> pl.DataFrame:
    """Resolve `event_time_utc` using DST-aware `broker_timezone` or configured offset."""
    if df.height == 0:
        return df

    time_col = "event_time_msc" if "event_time_msc" in df.columns else "time_msc"
    if time_cfg.broker_timezone is not None:
        out = df.with_columns(
            pl.from_epoch(pl.col(time_col), time_unit="ms")
            .dt.replace_time_zone(
                time_cfg.broker_timezone,
                ambiguous="earliest",
                non_existent="null",
            )
            .dt.convert_time_zone("UTC")
            .cast(pl.Datetime("ns", "UTC"))
            .alias("event_time_utc")
        )
    elif time_cfg.source_time_basis == "utc":
        out = df.with_columns(
            pl.from_epoch(pl.col(time_col), time_unit="ms")
            .dt.replace_time_zone("UTC")
            .cast(pl.Datetime("ns", "UTC"))
            .alias("event_time_utc")
        )
    elif (
        time_cfg.source_time_basis == "broker_server_time"
        and time_cfg.server_utc_offset_minutes is not None
    ):
        offset_ms = int(time_cfg.server_utc_offset_minutes) * 60_000
        out = df.with_columns(
            pl.from_epoch(pl.col(time_col) - offset_ms, time_unit="ms")
            .dt.replace_time_zone("UTC")
            .cast(pl.Datetime("ns", "UTC"))
            .alias("event_time_utc")
        )
    else:
        return df

    if "quality_flags" in out.columns:
        out = out.with_columns(
            pl.when(pl.col("event_time_utc").is_not_null())
            .then(pl.col("quality_flags").list.set_difference(pl.lit(["timestamp_offset_unknown"])))
            .otherwise(
                pl.col("quality_flags").list.set_union(pl.lit(["timestamp_offset_unknown"]))
            )
            .alias("quality_flags")
        )
    return out


def load_reconciled_ticks(
    lake_dir: Path,
    symbol: str | None = None,
    broker_server: str | None = None,
    time_cfg: TimeConfig | None = None,
) -> pl.DataFrame:
    """Load raw Parquet ticks from `lake_dir/ticks`, reconcile overlaps, and resolve UTC."""
    ticks_root = lake_dir / "ticks"
    if not ticks_root.exists():
        return pl.DataFrame()

    pq_files = sorted(ticks_root.rglob("*.parquet"))
    if not pq_files:
        return pl.DataFrame()

    frames: list[pl.DataFrame] = []
    for path in pq_files:
        df_part = pl.read_parquet(path)
        if broker_server is not None and "broker_server" in df_part.columns:
            df_part = df_part.filter(pl.col("broker_server") == broker_server)
        if symbol is not None and "symbol" in df_part.columns:
            df_part = df_part.filter(pl.col("symbol") == symbol)
        if df_part.height > 0:
            frames.append(df_part)

    if not frames:
        return pl.DataFrame()

    combined = pl.concat(frames, how="vertical_relaxed")
    reconciled = reconcile_tick_overlaps(combined)
    if time_cfg is not None:
        reconciled = resolve_event_time_utc(reconciled, time_cfg)
    return reconciled
