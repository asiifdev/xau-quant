# IMPLEMENTATION_STATUS.md

## Completed (P0 Foundation + Tick Pipeline + Empirical Deep-Dive)
- `pyproject.toml` & editable install (`mbl` CLI via Typer, no Windows `MetaTrader5` PyPI dependency).
- `src/market_behavior_lab/config.py` & `configs/local.yaml`: Pydantic v2 config, macOS Wine `FILE_COMMON` auto-discovery, `source_time_basis: "broker_server_time"`, `server_utc_offset_minutes: 120` (`HFMarketsGlobal-Demo4` UTC+2).
- `src/market_behavior_lab/doctor.py`: `mbl doctor` (OS, arm64, disk, MT5 `FILE_COMMON`, packages).
- `src/market_behavior_lab/schema.py` & `ingestion.py`: `mt5_tick_v1` & `mbl_batch_manifest_v1` validation, SHA-256 verification, quarantine on mismatch, immutable raw archive, SQLite batch registry (idempotent), ZSTD Parquet writer.
- `mql5/MBL_TickBackfill.mq5` & `mql5/MBL_TickIncremental.mq5`: Both equipped with `ComputeFileSha256` (`CRYPT_HASH_SHA256`), ISO-8601 `created_at_utc`, and atomic `.manifest.json` emission; both compiled (`0 errors, 0 warnings`) in MT5 Wine.
- **End-to-End Tick Verification:** 7-day (`2026-11-19..2026-11-26`) `XAUUSD` & `GER40` tick backfill executed via MT5 MCP and ingested via `mbl ingest`: `4,064,875` total ticks in `data/lake/ticks/` (`3,217,225` XAUUSD, `847,650` GER40), `0` quarantined, `0` crossed/locked/non-monotonic quotes.
- `tests/test_p0.py`: `5 passed` (including `incremental_poll` manifest and `server_utc_offset_minutes: 120`).
- `tools/behavior_discovery.py` + `reports/behavior_discovery_report.md`: Fixed `EXP-002` causal 1-step-ahead `GARCH(1,1)` OOS $R^2$ (`0.0753` M15 XAUUSD, outperforms `Roll20` on 10/11 symbols).
- `tools/exp_ohlc_deep_dive.py` + `reports/ohlc_deep_dive.md`: Completed `EXP-005` gap/cost audit (`0/8` executable O->C in HOLDOUT), `EXP-003` Causal HMM (`0/40` directional rules survive VALID+HOLDOUT; ~2x volatility separation), and `EXP-004` compression->expansion (`0/20` pass Bonferroni).
- `tools/tick_microstructure.py` + `reports/tick_microstructure.md`: Completed `H5` tick microstructure discovery on 4.06M ticks (`Tick-Burst > IS_p90` predicts `1.87x` 1m and `1.92x` 5m OOS volatility at `p < 1e-27`; sub-minute tick-rule autocorrelation crushed by spread).
- `reports/research_synthesis_v1.md`: Consolidated empirical findings and next-stage architecture.

## Next
- Build **Layer 1 (Adaptive Volatility, Regime & Execution Engine)** combining `GARCH(1,1)` + `Causal HMM` + `Tick-Burst Detector` + `Session Spread Gate`.
- Test **Layer 2 (Exogenous Alpha Sources)** outside single-broker OHLC: Binance Futures positioning (`funding rate`, `open interest`, `taker flow`) and/or cross-venue macro/futures lead-lag.
