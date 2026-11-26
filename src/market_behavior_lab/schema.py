"""Raw MT5 tick schema (`mt5_tick_v1`), batch manifest (`mbl_batch_manifest_v1`), and quality flags."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

import polars as pl
from pydantic import BaseModel, Field

RAW_SCHEMA_VERSION = "mt5_tick_v1"
MANIFEST_SCHEMA_VERSION = "mbl_batch_manifest_v1"

RAW_TICK_COLUMNS = [
    "schema_version",
    "batch_id",
    "broker_server",
    "symbol",
    "time",
    "time_msc",
    "bid",
    "ask",
    "last",
    "volume",
    "volume_real",
    "flags",
    "collector_version",
]

RAW_POLARS_SCHEMA: dict[str, pl.DataType] = {
    "schema_version": pl.String,
    "batch_id": pl.String,
    "broker_server": pl.String,
    "symbol": pl.String,
    "time": pl.Int64,
    "time_msc": pl.Int64,
    "bid": pl.Float64,
    "ask": pl.Float64,
    "last": pl.Float64,
    "volume": pl.Int64,
    "volume_real": pl.Float64,
    "flags": pl.UInt32,
    "collector_version": pl.String,
}


class BatchManifest(BaseModel):
    manifest_schema: Literal["mbl_batch_manifest_v1"]
    batch_id: str = Field(min_length=1)
    collector_version: str = Field(min_length=1)
    terminal_build: str = ""
    broker_server: str = Field(min_length=1)
    symbol: str = Field(min_length=1)
    requested_from_msc: int
    requested_to_msc: int
    first_tick_time_msc: int | None = None
    last_tick_time_msc: int | None = None
    row_count: int = Field(ge=0)
    file_name: str = Field(min_length=1)
    sha256: str = Field(min_length=64, max_length=64)
    capture_mode: Literal["historical_backfill", "incremental_poll"]
    source_time_basis: Literal["broker_server_time", "utc", "unknown"] = "unknown"
    server_utc_offset_minutes: int | None = None
    created_at_utc: datetime
    status: Literal["complete", "in_progress", "failed"]


def validate_raw_columns(columns: list[str]) -> None:
    """Verify required columns exist in raw CSV."""
    missing = [c for c in RAW_TICK_COLUMNS if c not in columns]
    if missing:
        raise ValueError(f"Missing required raw tick columns: {missing}")


def normalize_and_annotate(
    df: pl.DataFrame,
    source_file: str,
    source_sha256: str,
    source_time_basis: str,
    server_utc_offset_minutes: int | None,
    ingested_at_utc: datetime,
) -> pl.DataFrame:
    """Normalize raw tick DataFrame without dropping rows or deduplicating intra-batch ticks."""
    validate_raw_columns(df.columns)

    # Preserve original row ordinal within source batch
    out = df.with_row_index(name="batch_row_number", offset=1).with_columns(
        pl.col("time").cast(pl.Int64).alias("source_time_seconds"),
        pl.col("time_msc").cast(pl.Int64).alias("event_time_msc"),
        pl.col("flags").cast(pl.UInt32),
        pl.lit(source_sha256).alias("source_file_sha256"),
        pl.lit(source_file).alias("source_file"),
        pl.lit(ingested_at_utc).cast(pl.Datetime("ns", "UTC")).alias("ingested_at_utc"),
    )

    # Derive event_time_utc ONLY when time basis is verified
    if source_time_basis == "utc":
        out = out.with_columns(
            pl.from_epoch(pl.col("event_time_msc"), time_unit="ms")
            .dt.replace_time_zone("UTC")
            .cast(pl.Datetime("ns", "UTC"))
            .alias("event_time_utc")
        )
    elif source_time_basis == "broker_server_time" and server_utc_offset_minutes is not None:
        offset_ms = int(server_utc_offset_minutes) * 60_000
        out = out.with_columns(
            pl.from_epoch(pl.col("event_time_msc") - offset_ms, time_unit="ms")
            .dt.replace_time_zone("UTC")
            .cast(pl.Datetime("ns", "UTC"))
            .alias("event_time_utc")
        )
    else:
        out = out.with_columns(pl.lit(None).cast(pl.Datetime("ns", "UTC")).alias("event_time_utc"))

    # Source date (used for partitioning when UTC is unverified)
    out = out.with_columns(
        pl.from_epoch(pl.col("event_time_msc"), time_unit="ms")
        .dt.date()
        .cast(pl.String)
        .alias("source_date")
    )

    # Non-destructive quality flags
    prev_msc = pl.col("event_time_msc").shift(1)
    flags_expr = pl.concat_list(
        [
            pl.when(pl.col("bid").is_null()).then(pl.lit("missing_bid")).otherwise(None),
            pl.when(pl.col("ask").is_null()).then(pl.lit("missing_ask")).otherwise(None),
            pl.when(pl.col("bid").is_not_null() & (pl.col("bid") <= 0))
            .then(pl.lit("non_positive_bid"))
            .otherwise(None),
            pl.when(pl.col("ask").is_not_null() & (pl.col("ask") <= 0))
            .then(pl.lit("non_positive_ask"))
            .otherwise(None),
            pl.when(
                pl.col("bid").is_not_null()
                & pl.col("ask").is_not_null()
                & (pl.col("bid") > 0)
                & (pl.col("ask") > 0)
                & (pl.col("bid") > pl.col("ask"))
            )
            .then(pl.lit("crossed_quote"))
            .otherwise(None),
            pl.when(
                pl.col("bid").is_not_null()
                & pl.col("ask").is_not_null()
                & (pl.col("bid") > 0)
                & (pl.col("bid") == pl.col("ask"))
            )
            .then(pl.lit("locked_quote"))
            .otherwise(None),
            pl.when(prev_msc.is_not_null() & (pl.col("event_time_msc") < prev_msc))
            .then(pl.lit("non_monotonic_timestamp"))
            .otherwise(None),
            pl.when(pl.col("event_time_utc").is_null())
            .then(pl.lit("timestamp_offset_unknown"))
            .otherwise(None),
        ]
    ).list.drop_nulls()

    return out.with_columns(flags_expr.alias("quality_flags"))
