# Remediation Plan — `market-behavior-lab` (`xau-quant`)

**Date:** 2026-11-27  
**Reference:** [ENGINEERING_AUDIT.md](ENGINEERING_AUDIT.md)

---

## Phase 1 — P0 Fixes (Immediate, Backward-Compatible, Raw-Preserving)

| ID | Target File(s) | Action | Verification |
|---|---|---|---|
| **P0-1** | `mql5/MBL_TickIncremental.mq5` | Emit `"source_time_basis": "unknown"` and `"server_utc_offset_minutes": null` (matching `MBL_TickBackfill.mq5`). Remove hardcoded `120` offset. | Inspect compiled `.mq5` & Wine `metaeditor64.exe` compile (0 errors, 0 warnings). |
| **P0-2** | `mql5/MBL_TickIncremental.mq5` | Check return values of `FileWriteString`, `FileMove(csv_tmp -> csv_path)`, `FileOpen(man_tmp)`, manifest `FileWriteString`, and `FileMove(man_tmp -> man_path)` **before** updating `g_cursor_msc` and calling `SaveCursor()`. Log error and return early on any failure. | Code review + Wine compile. |
| **P0-3** | `mql5/MBL_TickIncremental.mq5` | Validate `InpPollSeconds >= 1` and `InpOverlapMs >= 0` in `OnInit()`, returning `INIT_PARAMETERS_INCORRECT` if invalid. Check `EventSetTimer` return value. | Code review + Wine compile. |
| **P0-4** | `src/market_behavior_lab/config.py`, `configs/local.example.yaml` | Align `StorageConfig.partition_by` default to `["broker_server", "symbol", "source_date"]`. | Unit test in `tests/test_audit_regression.py`. |
| **P0-5** | `src/market_behavior_lab/config.py` | Add `broker_timezone: str | None = None` (validated IANA timezone via `zoneinfo.ZoneInfo`, e.g. `"Europe/Athens"`) to `TimeConfig` alongside `server_utc_offset_minutes`. | DST boundary tests (`UTC+2` winter vs `UTC+3` summer) in `tests/test_audit_regression.py`. |
| **P0-6** | `src/market_behavior_lab/datasets.py` (new) | Implement occurrence-aware overlap reconciliation over `data/lake/ticks/` Parquet files without modifying raw files: preserve intra-batch identical ticks via `(time_msc, bid, ask, last, volume, flags, occ_rank)` while reconciling cross-batch overlaps (keeping canonical/latest batch occurrence). Provide DST-aware UTC timestamp resolution. | Regression tests in `tests/test_audit_regression.py`. |

---

## Phase 2 — P1 Fixes (Next Sprint)

1. **`mql5/MBL_TickBackfill.mq5`:** Validate `InpChunkMinutes >= 1` in `OnStart()`; check `FileWriteString`, `FileMove`, and manifest handle before advancing `cur_msc`.
2. **`mql5/MBL_TickIncremental.mq5`:** Log `GetLastError()` when `CopyTicksRange` returns `< 0`.
3. **`src/market_behavior_lab/ingestion.py`:** Wrap `pl.read_csv` and `normalize_and_annotate` in `try/except` so malformed CSVs are quarantined rather than aborting batch discovery.
4. **Derived Bar Builder & Bid/Ask Execution Simulator:** Add tick-to-bar aggregation over `datasets.py` reconciled ticks and explicit bid/ask spread + slippage execution modeling.

---

## Phase 3 — P2 Hardening

1. **`src/market_behavior_lab/portfolio.py`:** Apply `vol_target` consistently when `method="equal_weight"` if `vol_target is not None`.
2. **`src/market_behavior_lab/doctor.py`:** Report disk usage for `cfg.paths.lake_dir` (when configured) in addition to CWD.
3. **`src/market_behavior_lab/ingestion.py`:** Respect `cfg.storage.partition_by` or validate supported partition keys.
