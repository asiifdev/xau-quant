"""Typed configuration and path management for market-behavior-lab."""

from __future__ import annotations

from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import BaseModel, Field, field_validator


class ProjectConfig(BaseModel):
    name: str = "market-behavior-lab"
    vendor: str = "PT Asiifdev Digital Agency (ASIIFDEV)"
    homepage: str = "https://asiifdev.com"
    environment: str = "local"


class PathsConfig(BaseModel):
    mt5_export_dir: Path
    raw_dir: Path = Path("./data/raw")
    lake_dir: Path = Path("./data/lake")
    metadata_dir: Path = Path("./data/metadata")
    reports_dir: Path = Path("./reports")

    @field_validator(
        "mt5_export_dir", "raw_dir", "lake_dir", "metadata_dir", "reports_dir", mode="before"
    )
    @classmethod
    def _expand_path(cls, v: str | Path) -> Path:
        return Path(v).expanduser()


class CollectionConfig(BaseModel):
    symbols: list[str] = Field(default_factory=lambda: ["XAUUSD", "BTCUSD"])
    mode: Literal["historical_only", "incremental_only", "historical_and_incremental"] = (
        "historical_and_incremental"
    )
    poll_interval_ms: int = Field(default=1000, ge=100)
    overlap_ms: int = Field(default=5000, ge=0)
    chunk_minutes: int = Field(default=60, ge=1, le=1440)
    max_rows_per_batch: int = Field(default=100_000, ge=100)
    disk_warning_percent: int = Field(default=75, ge=10, le=98)
    disk_stop_percent: int = Field(default=90, ge=20, le=99)


class TimeConfig(BaseModel):
    source_time_basis: Literal["unknown", "broker_server_time", "utc"] = "unknown"
    server_utc_offset_minutes: int | None = None
    broker_timezone: str | None = None
    normalize_to_utc: bool = False

    @field_validator("broker_timezone")
    @classmethod
    def _validate_broker_timezone(cls, v: str | None) -> str | None:
        if v is not None:
            try:
                ZoneInfo(v)
            except ZoneInfoNotFoundError as exc:
                raise ValueError(f"Unknown IANA timezone: {v}") from exc
        return v


class StorageConfig(BaseModel):
    parquet_compression: Literal["zstd", "snappy", "lz4", "uncompressed"] = "zstd"
    preserve_raw_files: bool = True
    partition_by: list[str] = Field(
        default_factory=lambda: ["broker_server", "symbol", "source_date"]
    )


class MT5McpConfig(BaseModel):
    url: str = "http://127.0.0.1:22346/mcp"
    token: str | None = None
    symbol_aliases: dict[str, str] = Field(
        default_factory=lambda: {"BTCUSD": "#BTCUSD", "ETHUSD": "#ETHUSD"}
    )


class MBLConfig(BaseModel):
    project: ProjectConfig = Field(default_factory=ProjectConfig)
    paths: PathsConfig
    collection: CollectionConfig = Field(default_factory=CollectionConfig)
    time: TimeConfig = Field(default_factory=TimeConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    mt5_mcp: MT5McpConfig = Field(default_factory=MT5McpConfig)


def discover_mt5_common_dir() -> Path | None:
    """Locate MT5 FILE_COMMON directory under macOS Wine if present."""
    wine_root = (
        Path.home()
        / "Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/users"
    )
    if not wine_root.exists():
        return None
    for candidate in wine_root.glob("*/AppData/Roaming/MetaQuotes/Terminal/Common/Files"):
        if candidate.is_dir():
            return candidate
    return None


def load_config(config_path: Path | None = None) -> MBLConfig:
    """Load and validate YAML config, falling back to configs/local.example.yaml."""
    if config_path is None:
        local = Path("configs/local.yaml")
        example = Path("configs/local.example.yaml")
        config_path = local if local.exists() else example
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    return MBLConfig.model_validate(data)
