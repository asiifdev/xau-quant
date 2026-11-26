# Consolidated Phase 1 Audit Summary (Pre-Phase 2 Gate)

**Baseline Commit:** `4a760469c71d2664758c3540b6b2156962adb768` (`main`)  
**Status:** Phase 1 Read-Only Audits Complete — **Phase 2 Remediation Held Pending Review**  
**Source Reports (Ordered):**
1. [ADAPTIVE_HYBRID_V2_AUDIT.md](file:///Users/a/projects/xau-quant/docs/ADAPTIVE_HYBRID_V2_AUDIT.md)
2. [PAPER_MONITORING_AUDIT.md](file:///Users/a/projects/xau-quant/docs/PAPER_MONITORING_AUDIT.md)
3. [PROVENANCE_AND_DATA_SYNC_AUDIT.md](file:///Users/a/projects/xau-quant/docs/PROVENANCE_AND_DATA_SYNC_AUDIT.md)
4. [lab_adaptive_hybrid_v2.md](file:///Users/a/projects/xau-quant/reports/lab_adaptive_hybrid_v2.md)

*(Note: Exploratory [lab_xau_kalman_adaptive.md](file:///Users/a/projects/xau-quant/reports/lab_xau_kalman_adaptive.md) and [lab_xau_tickclock_wide.md](file:///Users/a/projects/xau-quant/reports/lab_xau_tickclock_wide.md) are kept strictly separate and did not touch or alter V2.)*

---

## 1. Classified Findings Registry

| Finding ID | Category | Severity | Evidence (`file:line`) | Reproduction & Impact | Confidence | Recommended Action |
|---|---|---|---|---|---|---|
| **AUD-001** | **Confirmed defect** | **P0** | `src/market_behavior_lab/adaptive_signals.py:33-34,113` | Strategy named `adaptive_hybrid` (2-sleeve) shared identity with 3-sleeve `1.91` Sharpe report. Revalidated as `Adaptive_Hybrid_V2_D1_H1`: IS `+1.45`, VALID `+1.26`, HOLDOUT `+2.04` (`3x` `+1.39`). | High | Rename strategy id/label to `adaptive_hybrid_v2` (`Adaptive_Hybrid_V2_D1_H1`) and preserve 3-sleeve report separately. |
| **AUD-002** | **Confirmed defect** | **P0** | `src/market_behavior_lab/adaptive_signals.py:318-323,371-379` & `paper_monitor.py:212-267` | Sleeve allocation (`D1=0.2127, H1=0.7873`) vs `actual_gross_exposure=0.2127` hides `78.73%` idle capital; `paper_monitor` attributed `-5.137e-05` (`78.7%` of loss) to `S3` despite `0.0` deployed exposure. | High | Emit `intended_sleeve_weights`, `eligible_sleeve_weights`, `actual_deployed_sleeve_exposure`, `blocked_sleeve_weights`, `idle_capital`, and per-sleeve `risk_gate_reason`. |
| **AUD-003** | **Confirmed defect** | **P0** | `src/market_behavior_lab/adaptive_signals.py:51-57,497` & `signals.py` | Ledger logs only `git rev-parse --short HEAD` (`4a76046`); `signals.py` logs none; neither records `git_dirty`, `git_diff_hash`, `config_hash`, `dataset_fingerprint`, or `engine_version`. | High | Add full provenance block to every new paper-ledger record; keep original 6 records untouched. |
| **AUD-004** | **Confirmed defect** | **P0** | `src/market_behavior_lab/paper_monitor.py:204-267` | Same-date duplicate records (`Rec 5 -> Rec 6` on `2026-11-26`) charge transaction costs twice, charge on full `abs(w)` instead of turnover `|w_t - w_{t-1}|`, and `stale_symbols` unions old Records 1–4 with current disk state (`11` instead of `0`). | High | Deduplicate ledger by latest record per `bar_date` for daily PnL, compute cost on turnover, and separate historical vs current stale counts. |
| **AUD-005** | **Confirmed defect** | **P1** | `src/market_behavior_lab/signals.py:94` | IEEE 754 `1.2 * 1.5 == 1.7999999999999998 < 1.8` falsely blocked `USA100` (`spread=1.8, med=1.5`) in all 6 records (`spread_blocked_count=18`, `0` logged to `rejected_signals`). | High | Add `1e-9` float tolerance (`spread <= mult * med + 1e-9`) and log `SpreadGate`-blocked non-zero sleeve signals. |
| **AUD-006** | **Confirmed defect** | **P1** | `src/market_behavior_lab/paper_monitor.py:273-276,286-308` | `Signal Match (Exp vs Obs)` is tautological; `execution_summary` uses `1 bps` notional slippage (`2.52` on `GER40` = `227%` of spread) instead of `15%` of spread and treats MT5 Bid `close` as Mid. | High | Fix `Signal Match` to compare against recomputed causal signal or mark as `schema_consistent`, and align slippage model (`15%` of spread) + explicit Bid/Ask side. |
| **AUD-007** | **Confirmed defect** | **P1** | `src/market_behavior_lab/mt5_bridge.py:215,244` & `cli.py` | `sync_m1_csvs` sets `to_iso = srv_dt + 1h` without filtering the currently forming M1 bar (evidenced by `tick_volume=1..2` tail rows), and `cli.py` ignores `MT5McpConfig.symbol_aliases`. | High | Drop the forming minute (`time >= current_server_minute_floor`) in `sync_m1_csvs` and pass `load_config().mt5_mcp.symbol_aliases` from `cli.py`. |
| **AUD-008** | **Methodology weakness** | **P1** | `tools/exp_adaptive_hybrid_v2.py` | `S3_Donch48_USA100_H1` retains `v14` HOLDOUT-selection bias (`VALID` Sh `+0.61` vs `HOLDOUT` Sh `+1.71`), and `1x/3x` backtests still omit broker commissions & gap-through SL/TP slippage. | High | Document `HOLDOUT` as multi-use validation; require `>= 4-week` virgin forward paper test before any demo EA. |
| **AUD-009** | **Data limitation** | **P2** | `data/*_M1.csv` & `data/paper_ledger.jsonl` | Only `6` paper records (`2` active dates) exist so far; MT5 `mbl sync` syncs M1 OHLC (not tick-level `CopyTicksRange`), and `EURUSD/USDJPY` vs `USA100` have different market-close timestamps (`19:59` vs `00:27`). | High | Continue paper observation after Phase 2 fixes; keep `mbl sync` (M1) and `MBL_TickBackfill` (ticks) strictly separated. |
| **AUD-010** | **Enhancement opportunity** | **P2** | `src/market_behavior_lab/paper_monitor.py` | Add structured breakdown of `rejected_signals` by `symbol`, `reason`, `date`, and `sleeve` in `mbl monitor` Rich/JSON output. | Medium | Include `rejected_breakdown` table/dict in `paper_monitor.py` during Phase 2. |

---

## 2. Conflicting Findings & Unresolved Questions
- **Conflicting Findings:** None across the 3 subagents (`v2-revalidation-head`, `monitoring-audit-head`, `provenance-sync-audit-head` all converged on `4a76046` data & code). Note that `V2` HOLDOUT Sharpe (`+2.04`) is higher than `3-sleeve` (`+1.89` on same dataset), whereas `V2` IS (`+1.45` vs `+1.66`) and VALID (`+1.26` vs `+1.85`) are lower — confirming `S1_Cont_BTCUSD_H1` helped IS/VALID but hurt HOLDOUT & `3x` cost resilience (`+1.39` vs `+0.90`).
- **Unresolved Questions:**
  1. In `paper_monitor.py`, should `slippage_bps` default to `15%` of spread (matching backtests) or remain configurable with `1.0 bps` stress-test option? *(Recommendation: default to `slippage_spread_frac=0.15` for parity with backtest, keep `--slippage-bps` override).*
  2. For `AUD-005` (`USA100` spread `1.8` vs `1.5`), should `SpreadGate` use `<= mult * med + 1e-9`? *(Yes — prevents IEEE 754 false blocking).*

---

## 3. Exact Files Requiring Changes in Phase 2 (After Approval)
1. `src/market_behavior_lab/signals.py` — `SpreadGate` `1e-9` float tolerance + provenance helper (`git_sha`, `git_dirty`, `git_diff_hash`, `config_hash`, `dataset_fingerprint`, `engine_version`).
2. `src/market_behavior_lab/adaptive_signals.py` — `adaptive_hybrid_v2` identity, `intended/eligible/deployed/blocked/idle_capital` fields, `risk_gate_reason`, full provenance block.
3. `src/market_behavior_lab/paper_monitor.py` — same-date deduplication, turnover-based cost, zero-exposure sleeve attribution fix, `rejected_breakdown`, current vs historical stale separation, Bid/Ask + slippage parity.
4. `src/market_behavior_lab/mt5_bridge.py` & `cli.py` — filter incomplete forming M1 bar (`time < current_minute_floor`), pass `symbol_aliases` from config, update `mbl signal`/`mbl monitor` CLI tables.
5. `tests/test_adaptive_signals.py` & `tests/test_mt5_bridge.py` — regression tests for all confirmed P0/P1 defects (`AUD-001`..`AUD-007`).

**Expected Impact on Existing Research Results:** Zero impact on historical `v1`–`v15` or `V2` backtest numbers (`tools/exp_adaptive_hybrid_v2.py` already uses the fixed `% p.a.` swap and produces `IS +1.45 / VALID +1.26 / HOLDOUT +2.04`). The 6 existing records in `data/paper_ledger.jsonl` will be preserved untouched.
