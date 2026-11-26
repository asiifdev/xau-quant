"""P0 tests for config, doctor, schema, checksum validation, ingestion, and DuckDB query."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import duckdb
import polars as pl
import yaml
from typer.testing import CliRunner

from market_behavior_lab.cli import app
from market_behavior_lab.config import MBLConfig, load_config
from market_behavior_lab.ingestion import ingest_all_batches, sha256_file

FIXTURES = Path(__file__).parent / "fixtures"
runner = CliRunner()


def _stage_fixture(tmp_path: Path) -> MBLConfig:
    export_dir = tmp_path / "mt5_export"
    export_dir.mkdir(parents=True, exist_ok=True)
    csv_dst = export_dir / "batch-001.csv"
    shutil.copy2(FIXTURES / "batch-001.csv", csv_dst)

    manifest = json.loads((FIXTURES / "batch-001.manifest.json").read_text(encoding="utf-8"))
    manifest["sha256"] = sha256_file(csv_dst)
    (export_dir / "batch-001.manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )

    cfg_path = tmp_path / "local.yaml"
    cfg_data = {
        "paths": {
            "mt5_export_dir": str(export_dir),
            "raw_dir": str(tmp_path / "raw"),
            "lake_dir": str(tmp_path / "lake"),
            "metadata_dir": str(tmp_path / "metadata"),
            "reports_dir": str(tmp_path / "reports"),
        }
    }
    cfg_path.write_text(yaml.safe_dump(cfg_data), encoding="utf-8")
    return load_config(cfg_path)


def test_doctor_cli() -> None:
    res = runner.invoke(app, ["doctor", "--json"])
    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    assert payload["official_metatrader5_pypi_installed"] is False
    assert "polars" in payload["packages"]


def test_ingest_preserves_identical_ticks_and_is_idempotent(tmp_path: Path) -> None:
    cfg = _stage_fixture(tmp_path)
    s1 = ingest_all_batches(cfg)
    assert s1["discovered"] == 1
    assert s1["committed"] == 1
    assert s1["rows_ingested"] == 4  # identical intra-batch ticks must NOT be dropped

    # Idempotent re-run
    s2 = ingest_all_batches(cfg)
    assert s2["committed"] == 0
    assert s2["skipped_existing"] == 1

    # Query Parquet with DuckDB and check quality flags
    pq_files = list((tmp_path / "lake").rglob("*.parquet"))
    assert len(pq_files) == 1
    df = pl.read_parquet(pq_files[0])
    assert df.height == 4
    assert df["event_time_utc"].null_count() == 4  # unknown offset stays null

    flags_list = df["quality_flags"].to_list()
    assert "locked_quote" in flags_list[2]
    assert "crossed_quote" in flags_list[3]
    assert "non_monotonic_timestamp" in flags_list[3]

    con = duckdb.connect()
    cnt = con.execute(f"SELECT COUNT(*) FROM read_parquet('{pq_files[0]}')").fetchone()[0]
    assert cnt == 4


def test_checksum_mismatch_quarantines_batch(tmp_path: Path) -> None:
    cfg = _stage_fixture(tmp_path)
    # Corrupt CSV after manifest was written
    csv_file = cfg.paths.mt5_export_dir / "batch-001.csv"
    csv_file.write_text(csv_file.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    s = ingest_all_batches(cfg)
    assert s["committed"] == 0
    assert s["quarantined"] == 1


def test_ingest_incremental_poll_manifest_with_offset(tmp_path: Path) -> None:
    cfg = _stage_fixture(tmp_path)
    man_path = cfg.paths.mt5_export_dir / "batch-001.manifest.json"
    manifest = json.loads(man_path.read_text(encoding="utf-8"))
    manifest["capture_mode"] = "incremental_poll"
    manifest["source_time_basis"] = "broker_server_time"
    manifest["server_utc_offset_minutes"] = 120
    man_path.write_text(json.dumps(manifest), encoding="utf-8")

    s = ingest_all_batches(cfg)
    assert s["discovered"] == 1
    assert s["committed"] == 1
    assert s["rows_ingested"] == 4

    pq_files = list((tmp_path / "lake").rglob("*.parquet"))
    assert len(pq_files) == 1
    df = pl.read_parquet(pq_files[0])
    assert df["event_time_utc"].null_count() == 0


def test_config_loads_server_utc_offset_120(tmp_path: Path) -> None:
    cfg_path = tmp_path / "local.yaml"
    cfg_data = {
        "paths": {
            "mt5_export_dir": str(tmp_path / "mt5_export"),
            "raw_dir": str(tmp_path / "raw"),
            "lake_dir": str(tmp_path / "lake"),
            "metadata_dir": str(tmp_path / "metadata"),
            "reports_dir": str(tmp_path / "reports"),
        },
        "time": {
            "source_time_basis": "broker_server_time",
            "server_utc_offset_minutes": 120,
            "normalize_to_utc": False,
        },
    }
    cfg_path.write_text(yaml.safe_dump(cfg_data), encoding="utf-8")
    cfg = load_config(cfg_path)
    assert cfg.time.source_time_basis == "broker_server_time"
    assert cfg.time.server_utc_offset_minutes == 120
