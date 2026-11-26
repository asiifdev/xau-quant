# xau-quant — Market Behavior Lab (`mbl`)

Open-source quantitative market behavior discovery & MetaTrader 5 tick-ingestion framework.  
Built to test market hypotheses **empirically**—with strict chronological splits (`IS / VALID / HOLDOUT`), multiple-testing corrections (Bonferroni / permutation), and realistic execution costs (`spread + slippage`)—rather than curve-fitting classic indicators.

---

## Core Principle & Charter

> **Explore beyond what is known. Discover what has not yet been understood. Prove what can actually work. Build what can create real-world value.**

`xau-quant` is the **R&D engine** designed to discover, invent, validate, and transform new market intelligence into adaptive, economically viable automated trading systems.  
See [docs/CHARTER.md](docs/CHARTER.md) for the full project constitution, Autonomous Discovery Loop, and Research vs Trading success criteria.

---

## Repository Structure

```text
xau-quant/
├── configs/
│   └── local.example.yaml          # Config template (copy to configs/local.yaml)
├── mql5/
│   ├── MBL_TickBackfill.mq5        # Read-only historical CopyTicksRange -> CSV + SHA-256 manifest
│   ├── MBL_TickIncremental.mq5     # Read-only timer-polled incremental tick collector + manifest
│   ├── ExportBars.mq5              # Legacy M1 OHLC + symbol spec exporter
│   └── ExportCalendar.mq5          # MT5 economic calendar exporter
├── src/market_behavior_lab/        # Core `mbl` Python package
│   ├── cli.py                      # Typer CLI (`mbl doctor`, `mbl ingest`)
│   ├── config.py                   # Pydantic v2 config & Wine FILE_COMMON discovery
│   ├── doctor.py                   # Environment, disk & MT5 path diagnostics
│   ├── schema.py                   # `mt5_tick_v1` & `mbl_batch_manifest_v1` validation + quality flags
│   ├── ingestion.py                # SHA-256 verification, quarantine, SQLite registry & ZSTD Parquet lake
│   └── portfolio.py                # Zero-lookahead cross-sectional, multi-strategy ERC/InvVol & bootstrap engine
├── tools/                          # Reproducible empirical research scripts
│   ├── behavior_discovery.py       # EXP-001, EXP-002 (GARCH OOS), EXP-005 (Lead-Lag)
│   ├── exp_ohlc_deep_dive.py       # EXP-003 (Causal HMM), EXP-004 (Compression), EXP-005 gap/cost audit
│   ├── tick_microstructure.py      # H5: Tick arrival intensity, spread dynamics & tick-burst precursors
│   ├── exp_lab_manifold.py         # Multi-asset PCA eigenmode residuals & Symbolic Transfer Entropy
│   ├── exp_lab_tick_hawkes.py      # Event-time Tick-Clock, liquidity absorption & Hawkes intensity
│   ├── exp_lab_exogenous.py        # Exogenous macro (DXY, US10Y, VIX, GC=F) & Binance Futures OI/Funding
│   └── ...                         # Legacy search/audit tools (`mega_search.py`, `cost_screen.py`, etc.)
├── reports/                        # Generated empirical research reports (Markdown)
├── tests/                          # Automated unit & fixture tests (`pytest`)
├── RESULTS.md                      # Chronological log of experiments v1–v13
└── IMPLEMENTATION_STATUS.md        # Current engineering & research status
```

---

## Quickstart (Local Research Environment)

Requires **Python 3.11+** (tested on macOS ARM64 with `uv`):

```bash
uv venv .venv --python 3.11
source .venv/bin/activate
pip install -e ".[dev]"

# Verify environment & MT5 FILE_COMMON path
mbl doctor

# Run unit tests & linter
pytest -q
ruff check src tests
```

### Live MT5 Bridge (`mbl sync` & Paper Signals)
To sync M1 bars directly from your local MT5 HTTP MCP server without manual `ExportBars`:
1. In `configs/local.yaml` (gitignored), set `mt5_mcp.url` (default `http://127.0.0.1:22346/mcp`) and `mt5_mcp.token`, **or** copy `.env.example` to `.env` and set `MT5_MCP_TOKEN`.
2. Run:
   ```bash
   mbl sync
   mbl signal --strategy adaptive_hybrid
   mbl monitor
   ```
   Or combine sync + signal in one command: `mbl signal --strategy adaptive_hybrid --sync-mt5`.

### MT5 Tick Ingestion Pipeline (`MBL_TickBackfill` → `mbl ingest`)
1. Copy `configs/local.example.yaml` to `configs/local.yaml` and set `mt5_export_dir` + `server_utc_offset_minutes` (e.g. `120` for `UTC+2`).
2. Compile `mql5/MBL_TickBackfill.mq5` (and/or `mql5/MBL_TickIncremental.mq5`) in MetaEditor. Both scripts are **read-only** (`CopyTicksRange` only, no trading functions) and emit atomic CSV + `.manifest.json` with `CRYPT_HASH_SHA256`.
3. Run `MBL_TickBackfill` in MT5, then ingest into ZSTD-compressed Parquet:
   ```bash
   mbl ingest
   ```
   Batches are verified by SHA-256, tracked idempotently in SQLite (`data/metadata/`), and partitioned under `data/lake/ticks/broker_server=.../symbol=.../source_date=.../`.

---

## Key Empirical Findings & Lessons Learned

All experiments below were evaluated out-of-sample with zero lookahead bias and realistic execution costs. See [research_synthesis_v1.md](reports/research_synthesis_v1.md) and [RESULTS.md](RESULTS.md) for full tables.

### 1. What Failed OOS (After Spread + Slippage)
- **Classic Indicators (`v1–v12`):** >34,000 configurations across RSI, MACD, Bollinger, EMA, and Conv1D+GRU across 11 instruments → **0 passed** OOS gates.
- **H1 Cross-Asset Lead-Lag (`EXP-005` / `lab_manifold.md`):** Symbolic Transfer Entropy shows strong `BTC/ETH → USA100/USA500/GER40` information flow in `IS` and `VALID` (`+0.071..+0.095 R`), **but decays in `HOLDOUT >= 2025-07`** (and overnight/weekend reopen gaps are uncapturable at open).
- **Causal HMM 1-Bar Rules (`EXP-003`) & Compression Breakouts (`EXP-004`):** `0/40` HMM rules and `0/20` compression-breakout rules survived `VALID + HOLDOUT`.
- **Sub-Minute Tick-Rule / Absorption (`H5` / `lab_tick_hawkes.md`):** `1s`–`5s` autocorrelation is statistically real (`p = 2.08e-207` on 3.21M `XAUUSD` ticks), **but 100% crushed by retail CFD spread** (`0.36` XAUUSD, `1.11` GER40).
- **Daily Macro (`t-1` DXY, US10Y, VIX, GC=F) & 1h/8h Binance Futures Positioning (`lab_exogenous.md`):** `0` signals passed `VALID > 0 & HOLDOUT > 0 & p < 0.05`.

### 2. What Is Proven & Replicable Out-of-Sample
- **Tick-Burst Volatility Precursor (`tick_microstructure.md`):** On `4,064,875` real ticks (`XAUUSD` + `GER40`), when `ticks/min > IS_p90`, future `1m` and `5m` realized volatility jumps **`1.87x` (1m)** and **`1.92x` (5m)** in OOS (`p < 1e-27` on both instruments).
- **GARCH(1,1) Volatility Forecasting (`behavior_discovery_report.md`):** Causal 1-step-ahead `GARCH(1,1)` outperforms `Roll20` on **10/11 instruments** at M15 (e.g. `XAUUSD` OOS $R^2 = 0.0753$).
- **Tick-Clock Normalization (`lab_tick_hawkes.md`):** Fixed tick-count bars cleanly reduce excess kurtosis compared to wall-clock 1m bars (e.g. `GER40` IS kurtosis `7.57 → 1.74`).
- **Session Spread Asymmetry (`tick_microstructure.md`):** `GER40` median spread widens to `4.51–5.31` during server hours `03..08` vs `1.11` during `10..22`.

---

## Validation Gates (Before Any Live / EA Deployment)
1. Strict chronological split: `IS` / `VALID` / `HOLDOUT` (touched once).
2. Multiple-testing correction (Bonferroni or permutation p-value).
3. Positive net expectancy after observed `spread + slippage` (`PF > 1.3`, `expR > 0.1R`, `maxDD < 15%`).
4. Forward demo test `>= 4 weeks` with matching broker server time.

---

## Reports Index
- [reports/MASTER_RESEARCH_REPORT.md](reports/MASTER_RESEARCH_REPORT.md) — **Master Synthesis (`v1` → `v15`)**: benchmarks, plateau, bootstrap & deployment roadmap
- [reports/audit_cross_sectional_deep.md](reports/audit_cross_sectional_deep.md) — Deep benchmark, 120-cell plateau & `1x/2x/3x` cost stress-test of `D1/H4` rotation
- [reports/audit_multi_strategy_portfolio.md](reports/audit_multi_strategy_portfolio.md) — 5-strategy integration, news-blackout gate & 1,000-path block bootstrap
- [reports/research_synthesis_v1.md](reports/research_synthesis_v1.md) — Consolidated synthesis & 2-layer architecture
- [reports/behavior_discovery_report.md](reports/behavior_discovery_report.md) — EXP-001, EXP-002 (GARCH OOS), EXP-005
- [reports/ohlc_deep_dive.md](reports/ohlc_deep_dive.md) — EXP-003 (Causal HMM), EXP-004, EXP-005 gap/cost audit
- [reports/tick_microstructure.md](reports/tick_microstructure.md) — H5 tick-level microstructure on 4.06M ticks
- [reports/lab_manifold.md](reports/lab_manifold.md) — Multi-asset PCA & Symbolic Transfer Entropy
- [reports/lab_tick_hawkes.md](reports/lab_tick_hawkes.md) — Event-time Tick-Clock, absorption & Hawkes intensity
- [reports/lab_exogenous.md](reports/lab_exogenous.md) — Macro (`DXY/US10Y/VIX/GC=F`) & Binance Futures positioning
- [reports/exp_subhour_te.md](reports/exp_subhour_te.md) — Sub-hour M1/M5 cross-asset Transfer Entropy
- [reports/exp_tick_burst_convexity.md](reports/exp_tick_burst_convexity.md) — Tick-burst convexity & OCO straddle on real bid/ask ticks
- [reports/lab_session_physics.md](reports/lab_session_physics.md) — Session-clock, overnight drift & Day-of-Week anomalies
- [reports/lab_cross_sectional.md](reports/lab_cross_sectional.md) — 11-asset cross-sectional factor & Top-2 vol-targeted rotation (`D1/H4`)
- [reports/lab_ml_fusion.md](reports/lab_ml_fusion.md) — Non-linear ML (`HistGB/LogReg/Ridge`) with macro + cross-asset features
- [reports/lab_multi_atr_convexity.md](reports/lab_multi_atr_convexity.md) — Multi-ATR (`2.0 ATR` SL) regime & tail-shock convexity (`H1/H4`)
- [reports/lab_adaptive_dispersion.md](reports/lab_adaptive_dispersion.md) — Eigenmode dispersion, `FXCapped_LO_Top2` & `1.0x`-capped hybrid
- [docs/ADAPTIVE_HYBRID_REPRODUCIBILITY.md](docs/ADAPTIVE_HYBRID_REPRODUCIBILITY.md) — Clean reproduction, `L=5..40` bootstrap & per-year/regime audit
- [docs/ADAPTIVE_HYBRID_ADVERSARIAL_REVIEW.md](docs/ADAPTIVE_HYBRID_ADVERSARIAL_REVIEW.md) — Independent adversarial review & remediation verdict
- [docs/ADAPTIVE_HYBRID_V2_AUDIT.md](docs/ADAPTIVE_HYBRID_V2_AUDIT.md) & [reports/lab_adaptive_hybrid_v2.md](reports/lab_adaptive_hybrid_v2.md) — 2-sleeve `Adaptive_Hybrid_V2_D1_H1` revalidation (`1x/3x` costs & `L=5..40` bootstrap)
- [docs/PAPER_MONITORING_AUDIT.md](docs/PAPER_MONITORING_AUDIT.md) & [docs/PROVENANCE_AND_DATA_SYNC_AUDIT.md](docs/PROVENANCE_AND_DATA_SYNC_AUDIT.md) — Paper monitoring, slippage, provenance & MT5 sync audits
- [docs/CONSOLIDATED_AUDIT_SUMMARY.md](docs/CONSOLIDATED_AUDIT_SUMMARY.md) — Consolidated Phase 1 audit findings (`AUD-001`..`AUD-010`)
- [reports/lab_xau_kalman.md](reports/lab_xau_kalman.md) & [reports/lab_xau_kalman_adaptive.md](reports/lab_xau_kalman_adaptive.md) — Causal Kalman & Adaptive-R EWMA state-space experiments on `XAUUSD`
- [reports/lab_xau_tickclock_wide.md](reports/lab_xau_tickclock_wide.md) & [reports/lab_xau_spectral_kalman.md](reports/lab_xau_spectral_kalman.md) — `6.91M` tick-clock wide-ATR & spectral power ratio experiments on `XAUUSD`

---

## Legacy Colab / OHLC Export Workflow
- `ExportBars.mq5`: `InpSymbols=XAUUSD,EURUSD,USDJPY`, `M1`, 5 years → `<SYM>_M1.csv` + `<SYM>_spec.csv`
- `ExportCalendar.mq5`: economic calendar (`importance >= moderate`) → `calendar.csv`
- `notebooks/01_xauusd_research.py`, `notebooks/02_xauusd_v2.py`, `tools/event_study.py`
