# Engineering Audit — `market-behavior-lab` (`xau-quant`)

**Audit Date:** 2026-11-27  
**Scope:** `src/market_behavior_lab/` (`config.py`, `schema.py`, `ingestion.py`, `portfolio.py`, `doctor.py`, `cli.py`), `mql5/` (`MBL_TickBackfill.mq5`, `MBL_TickIncremental.mq5`), `configs/local.example.yaml`, `tests/`  
**Baseline:** `pytest -q` (10 passed), `ruff check src tests` (All checks passed)

---

## 1. Executive Summary

The repository has a solid foundational design for immutable raw tick archiving, SHA-256 manifest verification, non-destructive quality flagging, and causal bar-level portfolio simulation. However, the audit confirmed **6 P0 defects** (critical data integrity, time-basis corruption, and overlap double-counting risks) and several P1/P2 issues across the MQL5 collectors and Python ingestion/configuration layers.

| Severity | Count | Summary |
|---|---:|---|
| **P0** | 6 | Hardcoded UTC+2 offset in MQL5 incremental collector; unchecked file/move return values before cursor advance; missing `OnInit()` parameter validation; `StorageConfig.partition_by` mismatch; missing DST-aware timezone config; missing occurrence-aware overlap reconciliation layer |
| **P1** | 4 | Unchecked file/move return values & missing `InpChunkMinutes` validation in `MBL_TickBackfill.mq5`; silent `CopyTicksRange` error swallowing in `MBL_TickIncremental.mq5`; unhandled `pl.read_csv` exceptions in `ingestion.py`; static offset in `schema.py` without DST resolution |
| **P2** | 3 | `combine_strategy_returns(..., method="equal_weight")` skips `vol_target`; `doctor.py` checks `cwd` disk usage instead of data lake path; `ingestion.py` ignores `cfg.storage.partition_by` |

---

## 2. Confirmed Defects (with Exact `file:line` Citations)

### P0 — Critical Defects

1. **P0-1: Hardcoded broker UTC offset and unverified time basis in `MBL_TickIncremental.mq5`**  
   - **Location:** `mql5/MBL_TickIncremental.mq5:157-158`  
   - **Evidence:**  
     ```mql5
     "  \"source_time_basis\": \"broker_server_time\",\n"
     "  \"server_utc_offset_minutes\": 120,\n"
     ```
   - **Impact:** Hardcoding `120` (UTC+2) corrupts UTC timestamps by +1 hour during summer DST (UTC+3, e.g., `Europe/Athens` / EET-EEST) and is inconsistent with `mql5/MBL_TickBackfill.mq5:132-133`, which emits `"source_time_basis": "unknown"` and `"server_utc_offset_minutes": null`. Because `schema.py:104-111` trusts `manifest.source_time_basis` and `manifest.server_utc_offset_minutes`, summer ticks get permanently wrong `event_time_utc` values.

2. **P0-2: Collector cursor advances even when CSV/manifest writes or `FileMove` fail**  
   - **Location:** `mql5/MBL_TickIncremental.mq5:112-128`, `138-174`  
   - **Evidence:**  
     - `FileWriteString` (lines 112, 124) and `FileMove(csv_tmp, FILE_COMMON, csv_path, FILE_COMMON | FILE_REWRITE)` (line 128) return values are not checked.
     - `int mh = FileOpen(man_tmp, ...); if(mh != INVALID_HANDLE) { ... FileWriteString(mh, mjson); ... FileMove(...); }` (lines 138-171) silently skips manifest creation if `mh == INVALID_HANDLE` and ignores `FileWriteString`/`FileMove` failures.
     - Lines 173-174 unconditionally execute `g_cursor_msc = last_msc; SaveCursor(g_cursor_msc);`.
   - **Impact:** Any transient disk error, permission issue, or file lock causes silent data loss: the cursor advances past `last_msc` and the missed tick window is never re-polled.

3. **P0-3: Missing input validation in `MBL_TickIncremental.mq5` `OnInit()`**  
   - **Location:** `mql5/MBL_TickIncremental.mq5:13-14`, `74-81`  
   - **Evidence:** `InpPollSeconds` and `InpOverlapMs` are passed directly to `EventSetTimer(InpPollSeconds)` (line 78) and `MathMax(0, g_cursor_msc - InpOverlapMs)` (line 95) without validation.
   - **Impact:** `InpPollSeconds < 1` breaks `EventSetTimer`; `InpOverlapMs < 0` shifts `from_msc` forward past `g_cursor_msc`, silently skipping ticks.

4. **P0-4: `StorageConfig.partition_by` default disagrees with `ingestion.py` Parquet layout**  
   - **Location:** `src/market_behavior_lab/config.py:56-58` and `configs/local.example.yaml:35-38` vs `src/market_behavior_lab/ingestion.py:166-174`  
   - **Evidence:** `config.py:57` specifies `["broker_server", "symbol", "event_date"]`, whereas `ingestion.py:166-174` writes partitions under `broker_server=.../symbol=.../source_date=...` (or `event_date_utc=...`).
   - **Impact:** Downstream consumers relying on `cfg.storage.partition_by` fail to locate Parquet partitions.

5. **P0-5: No DST-aware timezone configuration in `TimeConfig`**  
   - **Location:** `src/market_behavior_lab/config.py:47-50`  
   - **Evidence:** `TimeConfig` only supports a static `server_utc_offset_minutes: int | None = None` with no IANA timezone name (e.g., `broker_timezone: str | None = None`).
   - **Impact:** Cannot accurately convert broker server timestamps across winter (UTC+2) and summer (UTC+3) DST boundaries.

6. **P0-6: Missing derived dataset layer for occurrence-aware overlap reconciliation**  
   - **Location:** `src/market_behavior_lab/ingestion.py:72-203` (raw ingestion only; no `datasets.py`)  
   - **Evidence:** `MBL_TickIncremental.mq5:95` uses `InpOverlapMs = 5000` (5s overlap between consecutive polls). `ingestion.py` correctly preserves all raw ticks per batch, but there is no derived query/reconciliation layer.
   - **Impact:** Reading `data/lake/ticks/` directly double-counts ticks in every 5-second overlap window, while naive `unique()` deduplication would erroneously drop legitimate identical ticks that occurred within the same batch.

---

### P1 — High-Priority Defects

1. **P1-1: `MBL_TickBackfill.mq5` unchecked writes/moves and unvalidated `InpChunkMinutes`**  
   - **Location:** `mql5/MBL_TickBackfill.mq5:46-50`, `86-103`, `113-150`  
   - **Impact:** `InpChunkMinutes <= 0` causes an infinite loop (`step_msc <= 0`); `FileWriteString` / `FileMove` / `mh == INVALID_HANDLE` failures are ignored while `cur_msc` advances.

2. **P1-2: `MBL_TickIncremental.mq5` swallows `CopyTicksRange` API errors**  
   - **Location:** `mql5/MBL_TickIncremental.mq5:101-102`  
   - **Evidence:** `if(copied <= 0) return;` treats `copied == -1` (error) the same as `copied == 0` without logging `GetLastError()`.

3. **P1-3: Unhandled `pl.read_csv` parse errors in `ingestion.py`**  
   - **Location:** `src/market_behavior_lab/ingestion.py:127-131`  
   - **Impact:** If a CSV has valid SHA-256 but malformed schema/dtypes, `pl.read_csv` raises an uncaught exception and aborts the entire `ingest_all_batches` run instead of quarantining the batch.

4. **P1-4: Static `server_utc_offset_minutes` in `schema.py` without DST awareness**  
   - **Location:** `src/market_behavior_lab/schema.py:104-111`  
   - **Impact:** Fixed integer offset cannot handle DST transitions for multi-month datasets; DST-aware resolution should be handled in the derived dataset layer using `zoneinfo.ZoneInfo`.

---

### P2 — Minor Issues / Hardening

1. **P2-1:** `src/market_behavior_lab/portfolio.py:282-304` — `combine_strategy_returns(..., method="equal_weight")` bypasses the `vol_target` scaling block because `vol_target` is nested inside the `else:` branch.
2. **P2-2:** `src/market_behavior_lab/doctor.py:40` — `shutil.disk_usage(Path.cwd())` checks CWD rather than `cfg.paths.lake_dir` / `raw_dir`.
3. **P2-3:** `src/market_behavior_lab/ingestion.py:166-174` — `cfg.storage.partition_by` is not consulted when constructing Parquet partition paths.

---

## 3. Verified Non-Issues

- **Interrupted `.tmp` files in `ingestion.py`:** `ingestion.py:94-97` and `110` properly ignore `*.manifest.json.tmp` and `*.csv.tmp` files so incomplete collector writes are never ingested.
- **Intra-batch identical tick preservation in `schema.py`:** `schema.py:87` attaches `batch_row_number` and `normalize_and_annotate` performs no row drops or deduplication.
- **SHA-256 & row-count quarantine in `ingestion.py`:** `ingestion.py:115-139` verifies SHA-256 and `row_count`, quarantining mismatches without deleting raw files.
- **Causality in `portfolio.py`:**
  - `compute_cross_sectional_weights` (`portfolio.py:110-156`) uses only `prices[:i+1]` at bar `i`.
  - `simulate_portfolio` (`portfolio.py:172`) enforces an explicit 1-bar lag (`held_w = aligned_w.shift(1).fillna(0.0)`).
  - `combine_strategy_returns` (`portfolio.py:286`) slices `returns_df.iloc[start:t]` strictly before `t`.
  - `NewsBlackoutGate` (`portfolio.py:352-374`) uses exact UTC nanosecond binary search (`np.searchsorted`).
