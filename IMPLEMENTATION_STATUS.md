# IMPLEMENTATION_STATUS.md

## Completed (P0 Foundation + Initial Research)
- `pyproject.toml` & editable install (`mbl` CLI via Typer, no Windows `MetaTrader5` PyPI dependency).
- `src/market_behavior_lab/config.py`: Pydantic v2 config & macOS Wine `FILE_COMMON` auto-discovery.
- `src/market_behavior_lab/doctor.py`: `mbl doctor` (OS, arm64, disk, MT5 `FILE_COMMON`, packages).
- `src/market_behavior_lab/schema.py`: `mt5_tick_v1` & `mbl_batch_manifest_v1` validation, non-destructive quality flags (`crossed_quote`, `locked_quote`, `non_monotonic_timestamp`, `timestamp_offset_unknown`).
- `src/market_behavior_lab/ingestion.py`: SHA-256 verification, quarantine on mismatch, immutable raw archive, SQLite batch registry (idempotent), ZSTD Parquet writer.
- `tests/test_p0.py` & `tests/fixtures/`: synthetic fixture tests (identical intra-batch ticks preserved, DuckDB queryable).
- `mql5/MBL_TickBackfill.mq5` & `mql5/MBL_TickIncremental.mq5`: read-only `CopyTicksRange` collectors (UNVERIFIED until compiled & run in MT5 terminal).
- `tools/behavior_discovery.py` + `reports/behavior_discovery_report.md`: EXP-001, EXP-002, EXP-005 on 11 instruments (M15/H1).

## Blocked / Pending User Verification
- Compiling `mql5/MBL_TickBackfill.mq5` and `mql5/MBL_TickIncremental.mq5` in MetaEditor and running a 1-day XAUUSD test export to `FILE_COMMON/market_behavior_lab`.
- Note: MQL5 `MBL_TickBackfill.mq5` writes `"sha256": "PENDING_COMPUTE"` unless `CryptEncode(CRYPT_HASH_SHA256)` is added or Python computes/verifies sidecar checksum.

## Next
- Deepen behavioral experiments (`EXP-002` GARCH OOS fix, `EXP-003` HMM Regime Detection, `EXP-004` Price Structure, `EXP-005` Gap vs Continuous Lead-Lag audit) on the 5-year dataset.
