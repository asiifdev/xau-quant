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
- `tools/audit_cross_sectional_deep.py` + `reports/audit_cross_sectional_deep.md`: Deep benchmark (`EW`, `RiskParity`, single-asset `VolTgt10`), 120-cell parameter plateau (`94.2%` HOLDOUT > 0), and `1x/2x/3x` cost stress-test (`D1 LO_Top2_VolTgt10` holds `+0.70` Sharpe at `3x`; `H4` demoted).
- `tools/audit_multi_strategy_portfolio.py` + `reports/audit_multi_strategy_portfolio.md`: 5-strategy orthogonal integration, `calendar.csv` `+/-15m` USD news-blackout & rollover gates, `1x/2x/3x` cost stress-test, and 1,000-path Stationary Block Bootstrap (`EqualWeight` HOLDOUT Sharpe `+2.28`, P05 `+1.14`; `InvVol_10VT` `+2.14`, P05 `+1.09`).
- `src/market_behavior_lab/portfolio.py` + `tests/test_portfolio.py`: Reusable zero-lookahead cross-sectional & multi-strategy portfolio engine (`10 passed`, `ruff check src tests` clean).
- `reports/MASTER_RESEARCH_REPORT.md`: Complete `v1`–`v15` research synthesis and 4-week demo forward-test roadmap.

## Next
- Execute `>= 4 weeks` demo forward test on `HFMarketsGlobal-Demo4` (`UTC+2`) logging live spread, slippage, and swap against `1x/2x` modeled bands.
