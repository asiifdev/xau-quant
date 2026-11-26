# Provenance & MT5 Data Synchronization Audit (P0 & P1)

**Workspace:** `/Users/a/projects/xau-quant`  
**Audit Date:** 2026-11-26  
**Scope:** Read-only audit of `src/`, `mql5/`, `configs/`, and `data/` covering:
- **Priority 0 (P0):** Working tree state, cryptographic hashes, dataset fingerprints, and signal-engine provenance logging (`adaptive_signals.py`, `signals.py`).
- **Priority 1 (P1):** MT5 synchronization bridge (`src/market_behavior_lab/mt5_bridge.py`) vs MQL5 exporters (`ExportBars.mq5`, `MBL_TickBackfill.mq5`, `MBL_TickIncremental.mq5`) and downstream signal ingestion (`cli.py`, `signals.py`, `adaptive_signals.py`).

---

## 1. Priority 0 — Working Tree & Provenance Audit

### 1.1 Git Working Tree State

Observed via `git rev-parse HEAD`, `git status --short`, and `git diff | shasum -a 256`:

- **HEAD Commit SHA:** `4a760469c71d2664758c3540b6b2156962adb768`
- **`git diff` SHA-256:** `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty diff / 0 bytes; 0 modified tracked files)
- **Modified Tracked Files:** None (`0` files)
- **Untracked Non-Ignored Files (`4` files from `git status --short`):**
  - `?? reports/lab_xau_kalman.md`
  - `?? reports/lab_xau_tickclock_wide.md`
  - `?? tools/exp_xau_kalman.py`
  - `?? tools/exp_xau_tickclock_wide.py`
- **Git-Ignored Local Paths (`.gitignore`):** `data/`, `configs/local.yaml`, `.env`, `.venv/`, `.DS_Store`, `__pycache__/`, `*.pyc`.

### 1.2 Configuration & Dataset SHA-256 Fingerprints

Observed via `shasum -a 256`:

#### Configurations
| File | SHA-256 |
| --- | --- |
| `configs/local.example.yaml` | `e7b27ae0be57009accdd828e75efbbe529e4a90d62230173a8278245ad856183` |
| `configs/local.yaml` | `1b18ec197813d971a46a64959a620ff939acb34c98355272ba6203c96db78b2e` |

#### M1 OHLCV Datasets (`data/*_M1.csv`)
| File | SHA-256 |
| --- | --- |
| `data/BTCUSD_M1.csv` | `fdc6eeee2e99b73c0a947b6c33c0a0d7e12f335e7ea0dc8af9e1b20d88df77bb` |
| `data/ETHUSD_M1.csv` | `0e647300bba9188c3ee65e785fe2d30cddbfbb4c07dfc480eaf1d6589c90f288` |
| `data/EURUSD_M1.csv` | `579d6a68360ef5864c90ef205f945008f8f6de715c4701bad801876476ba59bc` |
| `data/GBPJPY_M1.csv` | `9409c5d8bb058823801dc55d62b895d7fa839fe3fae2eea2b64b38c0cfbfeff3` |
| `data/GER40_M1.csv` | `efad96c2bb1e0f279a50dca2f0e87f4dfff1ba4eba5b85fa772dbee2c56efa16` |
| `data/USA100_M1.csv` | `df8009a5fd1de6d9a1e318d897eb05cfcc7d3c787ff07c14af9faa914f04cb5c` |
| `data/USA500_M1.csv` | `99b61b6282b513dff2030fe15e25da0e9f5852e38f017ae693759d2ff83b5106` |
| `data/USDJPY_M1.csv` | `095ad44b28071ce7a90be006f39485f9c4be1190dbc381c423e383a77a3b7f84` |
| `data/USOIL.S_M1.csv` | `f2165b39af8c29cb343cf7f578be2be517fb33c91299a9ffe9f1342df6a8a9d3` |
| `data/XAGUSD_M1.csv` | `32c7a410a34512b6dd3f35bf81c2dfeffd40858fef1620da472fef0d9a5893a7` |
| `data/XAUUSD_M1.csv` | `6909eace28639e135fc60ae6ed58b9568fbab6db79e7430552a941ef9d2417c9` |

#### Symbol Specifications (`data/*_spec.csv`) & Auxiliary Files
| File | SHA-256 |
| --- | --- |
| `data/BTCUSD_spec.csv` | `0ea5ef7e2c3888b0875c8159abedc5205cf5c5e614882e842dc9a657c1d242aa` |
| `data/ETHUSD_spec.csv` | `9cf1881f8d7564e222ca3379d6c56ae71da82c5144409fa760216cca208c957e` |
| `data/EURUSD_spec.csv` | `efbbac0d60a08d714ab726a984431eb0ea9abf40dea25040f3d1ad83f0058969` |
| `data/GBPJPY_spec.csv` | `3d6d5bb63e97baeb92667553532941dce150d8e847ce99d94bfcc5a53c946304` |
| `data/GER40_spec.csv` | `b1de0b31cc50707f09dd04b23d30beeeb3692b8a52ea612baadfc7e2d17b85e0` |
| `data/USA100_spec.csv` | `4584675020b19a1b9be9b772f266a934b9de6a9c09221b18405e46765770b10f` |
| `data/USA500_spec.csv` | `5d7573e6f1d3e8ec35af6d58a8910c503a4de7d942635a821c116d4d6b70ff5f` |
| `data/USDJPY_spec.csv` | `2b05c37c1a5c087d516ec8432febfa65059f84bd974200d1cc8c06054705902e` |
| `data/USOIL.S_spec.csv` | `612d5ade504077b3fa09f8f4b410dfdd6da496de6f804b6077cbbd2882198e69` |
| `data/XAGUSD_spec.csv` | `a049bbc7eed041760ddbddc04858d24613dcad53bdbcd8496d9d267ff300f7f7` |
| `data/XAUUSD_spec.csv` | `6ddb357b23092a0e46950b950b9fe41cf3544a300c43665099a1292b2c3d50c5` |
| `data/calendar.csv` | `f7b21b6062dd6db988e449d490b780bb616975eef98fe739c205bab136be54ac` |
| `data/paper_ledger.jsonl` | `d413b20a67db27fcef918d9e38d1ea2bd8b1f5331d3c5a24d4c7e55cd305389b` |

### 1.3 Provenance Logging Audit (`adaptive_signals.py` & `signals.py`)

| Field | `adaptive_signals.py` | `signals.py` | Gap / Finding |
| --- | --- | --- | --- |
| `git_sha` | **Present** (`get_git_sha` at L66–80, logged at L506 via `git rev-parse --short HEAD`) | **Missing** | `signals.py` (`generate_paper_signals`, L322–342) does not log `git_sha` at all. `cli.py` L162 guards with `if "git_sha" in record:`. |
| `git_dirty` | **Missing** | **Missing** | Neither engine checks `git status --porcelain` to flag uncommitted or untracked changes. |
| `git_diff_hash` | **Missing** | **Missing** | Neither engine computes a SHA-256 of `git diff` / `git diff HEAD`, so modified working trees share the same `git_sha` as clean commits. |
| `config_hash` | **Missing** | **Missing** | Both log raw `config` dict (`asdict(cfg)`), but neither emits a deterministic SHA-256 of the canonicalized strategy config (nor of `configs/local.yaml` when loaded). |
| `dataset_fingerprint` | **Missing** | **Missing** | Neither engine hashes the input `*_M1.csv`, `*_spec.csv`, and `calendar.csv` files (or row-count/max-timestamp summary + SHA-256) used to compute the signal. |
| `engine_version` | **Missing** | **Missing** | `market_behavior_lab.__version__` (`"0.1.0"` in `src/market_behavior_lab/__init__.py`) is never recorded in ledger entries. |

---

## 2. Priority 1 — MT5 Synchronization Audit (`src/market_behavior_lab/mt5_bridge.py`)

### 2.1 Scope Clarification: M1 OHLC History vs. Tick-Level History

- **`mbl sync`** (`src/market_behavior_lab/cli.py` L321–356 -> `sync_m1_csvs`) synchronizes **M1 chart OHLC history** (`time, open, high, low, close, tick_volume, spread`) via `MT5McpClient.get_chart_history(cand, "M1", from_iso, to_iso, limit=100_000)` (`mt5_bridge.py` L166–183, L210, L216) and writes to `data/<SYM>_M1.csv`.
- **`mbl sync` does NOT synchronize tick-level history.** Tick-level history (`mt5_tick_v1` schema with `time_msc`, `bid`, `ask`, `last`, `volume`, `flags`) is exported separately by the MQL5 scripts `mql5/MBL_TickBackfill.mq5` and `mql5/MBL_TickIncremental.mq5` using `CopyTicksRange(...)` into `FILE_COMMON/market_behavior_lab/`, which is then ingested to Parquet by `mbl ingest` (`src/market_behavior_lab/ingestion.py`).

### 2.2 Detailed Audit of `sync_m1_csvs` (`mt5_bridge.py` L226–315)

1. **Broker Server Timestamp Interpretation (`_iso_to_broker_epoch` vs. `ExportBars.mq5`):**
   - `mql5/ExportBars.mq5` (L4, L78) writes `(long)r[i].time` directly as integer seconds in **broker server time** (e.g., `Europe/Athens`; `data/XAUUSD_spec.csv` reports `gmt_offset_now_sec,7200`).
   - `mt5_bridge.py` `_iso_to_broker_epoch(ts_str)` (L186–189) strips `"Z"` (`ts_str.replace("Z", "")`), parses via `datetime.fromisoformat(...)`, and converts using `calendar.timegm(dt.timetuple())`.
   - **Behavior:** Because `calendar.timegm` interprets a naive `timetuple()` as UTC without shifting, it produces broker-server-epoch integers matching `ExportBars.mq5` *only if* `get_chart_history` returns naive ISO timestamps in broker server time.
   - **Risk:** If the MT5 MCP endpoint returns UTC ISO strings (with `"Z"` or `+00:00`), `replace("Z", "")` silently strips the UTC indicator (and `+00:00` would remain tz-aware in `fromisoformat`, though `timetuple()` drops `tzinfo`!), writing UTC epoch seconds into a CSV whose existing rows and downstream readers (`signals.py` `athens_to_utc`) assume `Europe/Athens` broker server time. Additionally, `srv_dt` (L240–244) falls back to `time_info.get("utc_time")` or `datetime.now(UTC).replace(tzinfo=None)` if `trade_server_last_known_time` is missing, which mixes UTC and broker-server time in `to_iso` / fallback `from_iso`.

2. **5-Minute Overlap (`keep="last"`):**
   - L259–261: Computes `from_dt` from `existing_df["time"].max()` and subtracts `timedelta(minutes=5)`.
   - L294: `merged = merged.drop_duplicates(subset=["time"], keep="last").sort_values("time")`.
   - Overwrites any previously stored rows in the last 5-minute window with the newly fetched bars.

3. **Duplicate / Revised Candle Behavior:**
   - Revised OHLC/volume/spread values within the 5-minute overlap are cleanly replaced via `keep="last"`, and the CSV is written atomically via `csv_path.with_suffix(".csv.tmp")` -> `tmp_path.replace(csv_path)` (L300–302).
   - **Minor accounting bug:** `added = max(0, len(merged) - len(existing_df))` (L295) reports net row count growth rather than distinguishing new bars from revised bars (and if `existing_df` contained pre-existing duplicate timestamps, `added` undercounts new bars).

4. **Incomplete Current M1 Bar Handling (CRITICAL):**
   - `sync_m1_csvs` sets `to_iso = (srv_dt + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S")` (L245) and does **not** filter out the currently forming (unclosed) M1 bar.
   - **Observed empirical evidence in `data/*_M1.csv` tails:**
     - `data/XAUUSD_M1.csv`: last row `1795728600,3566.63,3566.63,3566.62,3566.62,2,36` (`tick_volume=2`)
     - `data/XAGUSD_M1.csv`: last row `1795728600,41.496,41.496,41.496,41.496,1,100` (`tick_volume=1`)
     - `data/USA500_M1.csv`: last row `1795723200,7225.4,7225.4,7225.4,7225.4,1,50` (`tick_volume=1`)
   - **Downstream impact:** When `mbl signal --sync-mt5` (`cli.py` L119–120) or `mbl signal` runs, `load_d1_universe_from_m1` (`signals.py` L189–190) resamples all rows via `.resample("1D").last()` and `load_h1_bars_from_m1` (`adaptive_signals.py` L157–169) resamples via `.resample("1h").agg(...)`. Neither filters out unclosed M1 bars (nor unclosed H1/D1 bars). Consequently, `mbl signal --sync-mt5` reads and scores on the incomplete forming minute bar before minute close.

5. **`symbol_aliases` (`#BTCUSD`, `#ETHUSD`):**
   - `DEFAULT_SYMBOL_ALIASES: dict[str, str] = {"BTCUSD": "#BTCUSD", "ETHUSD": "#ETHUSD"}` (`mt5_bridge.py` L21) matches `MT5McpConfig.symbol_aliases` (`config.py` L76–78).
   - `_fetch_history_with_fallback` (L192–223) tries `[sym]`, then `aliases.get(sym)` (e.g., `#BTCUSD`), or `f"#{sym}"`. On `"symbol not found"`, it calls `add_marketwatch_symbol(cand, show=True)` and retries.
   - **Config wiring gap:** `cli.py` calls `sync_m1_csvs(data_dir=data_dir)` (L120, L246, L338) without passing `load_config().mt5_mcp.symbol_aliases`, so custom aliases in `configs/local.yaml` are ignored by CLI commands.
   - **Reporting inconsistency:** `results[sym]` includes `"broker_symbol": broker_sym` when `history` is empty (L273), but omits `"broker_symbol"` when bars are added (L307).

---

## 3. Phase 2 Remediation Specifications

### P0 Remediation Spec — Full Provenance & Fingerprinting
1. **Shared Provenance Helper (`src/market_behavior_lab/provenance.py` or in `signals.py`):**
   - `git_sha`: `git rev-parse HEAD` (full 40-char SHA, or short + full).
   - `git_dirty`: `bool(subprocess.check_output(["git", "status", "--porcelain"]).strip())`.
   - `git_diff_hash`: SHA-256 of `git diff HEAD` bytes (matches `e3b0c442...` when clean).
   - `engine_version`: `market_behavior_lab.__version__`.
   - `config_hash`: SHA-256 of canonical JSON (`json.dumps(asdict(cfg), sort_keys=True)`) plus `configs/local.yaml` SHA-256 if loaded.
   - `dataset_fingerprint`: Deterministic SHA-256 over sorted `(filename, sha256, n_rows, max_time)` tuples for all `*_M1.csv`, `*_spec.csv`, and `calendar.csv` inputs actually read.
2. **Wire into both `AdaptiveHybridSignalEngine.generate` (`adaptive_signals.py`) and `generate_paper_signals` (`signals.py`)**, and display `git_dirty` / `engine_version` in `mbl signal` CLI output.

### P1 Remediation Spec — MT5 Sync Integrity & Bar-Closure Guard
1. **Exclude Incomplete Current M1 Bar in `sync_m1_csvs`:**
   - Compute `current_minute_floor_epoch = (srv_epoch // 60) * 60` from `trade_server_last_known_time`.
   - Drop any bar from `history` where `_iso_to_broker_epoch(bar["time"]) >= current_minute_floor_epoch` before merging into `*_M1.csv` (or gate behind an explicit `include_forming_bar: bool = False` flag).
   - Clamp `to_iso` to `current_minute_floor` rather than `srv_dt + timedelta(hours=1)`.
2. **Strict Timestamp Basis Validation:**
   - Require `trade_server_last_known_time` from `get_time_information()` (do not silently fall back to `utc_time` / `datetime.now(UTC)` when writing broker-server-time epochs, or convert explicitly using `server_utc_offset_minutes` / `Europe/Athens`).
   - Reject or explicitly convert any `bar["time"]` string containing `"Z"` or an explicit UTC offset so UTC and broker-server epochs can never be mixed in `*_M1.csv`.
3. **Wire `MT5McpConfig.symbol_aliases` in `cli.py`:**
   - Pass `symbol_aliases=load_config().mt5_mcp.symbol_aliases` from `cli.py` (`sync`, `signal --sync-mt5`, `monitor --sync-mt5`) into `sync_m1_csvs`, and include `"broker_symbol": broker_sym` and `"revised_rows"` in `results[sym]`.
