# Paper Monitoring & Exposure/Capital Audit (Priority 0 & Priority 1)

**Scope:** Read-only audit of `src/market_behavior_lab/adaptive_signals.py`, `src/market_behavior_lab/paper_monitor.py`, `src/market_behavior_lab/signals.py`, `src/market_behavior_lab/cli.py`, and all 6 records in `data/paper_ledger.jsonl` (as of `2026-11-26T22:40:26Z`).

---

## Executive Summary & Confirmed Defects

| ID | Severity | Area | Confirmed Defect | Code / Data Citation |
|---|---|---|---|---|
| **D1** | **P0** | Exposure / Capital | `S3_Donch48_USA100_H1` receives `0.7872808` (`78.73%`) intended sleeve weight while deploying `0.0` exposure (`h1_s3_signal=0` and `USA100` `SpreadGate`-blocked), leaving `78.73%` capital idle (`gross_exposure = 0.2127192`) with no monitoring visibility into intended vs. eligible vs. deployed vs. blocked sleeve weights. | `adaptive_signals.py:412-429, 465-485`; `paper_ledger.jsonl` Rec 5–6 |
| **D2** | **P0** | Sleeve Attribution | `paper_monitor.py` attributes `net_ret` proportionally to intended `sleeve_weights` (`0.2127` vs `0.7873`) instead of actual deployed sleeve PnL. Consequently, `S3_Donch48_USA100_H1` (0 exposure) is attributed `-5.137e-05` (`78.73%` of `-6.525e-05` cumulative PnL) while `D1_FXCapped_LO_Top2` is attributed only `-1.388e-05` (`21.27%`). | `paper_monitor.py:244-251, 338-345` |
| **D3** | **P0** | Daily PnL & Cost | `paper_monitor.py` iterates over raw ledger rows without deduplicating `bar_date` (`2026-11-24` x4, `2026-11-26` x2) and charges `abs(w) * (spr_cost + slip_frac)` on **100% of gross weight every step** instead of turnover `|w_t - w_{t-1}|`. Rec 5 -> Rec 6 (same `bar_date=2026-11-26`) charges `cost = 3.43e-05` for a zero-time step, then Rec 6 -> `2026-11-27` charges `3.43e-05` again. | `paper_monitor.py:204-237` |
| **D4** | **P1** | Data Quality / Rejections | `paper_monitor.py` unions `stale_symbols` across all historical records (`2026-11-24` x4), reporting `stale_data_count = 11` and `total_rejected_signals = 44` even though Rec 5–6 have `stale_symbols = []`, `rejected_signals = []`, and all 11 symbols on disk are `0.16h–4.69h` old. | `paper_monitor.py:318-332, 382-392` |
| **D5** | **P1** | Rejection Logging & SpreadGate | `adaptive_signals.py` only logs `spread_gate` to `rejected_signals` if `abs(target_w[sym]) > 1e-12`, silently omitting `SpreadGate` blocks (`USA100`, `USOIL.S`, `XAGUSD` across all 6 records = `18` blocks). Furthermore, `SpreadGate` blocks `USA100` (`spread=1.8`, `med=1.5`) because IEEE 754 `1.2 * 1.5 == 1.7999999999999998 < 1.8`. | `adaptive_signals.py:469-485`; `signals.py:94` |
| **D6** | **P1** | Signal Match Check | `Signal Match (Exp vs Obs)` compares `selected_symbols` vs non-zero keys of `target_weights` **from the same ledger record** (`records[-1]`), a tautological check that ignores weights, directions, and independent signal recomputation. | `paper_monitor.py:273-276, 361-366`; `cli.py:269` |
| **D7** | **P1** | Execution / Bid-Ask / Slippage | `execution_summary` uses latest market price (`2026-11-27` for `USDJPY = 159.225` vs `target_price = 159.222`) instead of signal-bar price, treats MT5 Bid `close` as Mid (`±0.5*spread`), and applies flat `1 bps` notional slippage (`2.522594` on `GER40` = `227.3%` of full `1.11` spread). | `paper_monitor.py:286-308` |

---

## 1. Breakdown of `data/paper_ledger.jsonl` (All 6 Records)

### 1.1 Record-by-Record Inventory

| Rec | `bar_date` | `as_of_athens` | `as_of_utc` | `h1_s3_signal` | `selected_symbols` | `gross_leverage` | `stale_symbols` | `spread_blocked_symbols` | `rejected_signals` |
|---:|---|---|---|---:|---|---:|---:|---:|---:|
| 1 | `2026-11-24` | `2026-11-24T22:58:00` | `2026-11-24T20:58:00+00:00` | `0` | `[]` | `0.0` | `11` | `['USA100', 'USOIL.S', 'XAGUSD']` | `11` (`stale_data`) |
| 2 | `2026-11-24` | `2026-11-24T22:58:00` | `2026-11-24T20:58:00+00:00` | `0` | `[]` | `0.0` | `11` | `['USA100', 'USOIL.S', 'XAGUSD']` | `11` (`stale_data`) |
| 3 | `2026-11-24` | `2026-11-24T22:58:00` | `2026-11-24T20:58:00+00:00` | `0` | `[]` | `0.0` | `11` | `['USA100', 'USOIL.S', 'XAGUSD']` | `11` (`stale_data`) |
| 4 | `2026-11-24` | `2026-11-24T22:58:00` | `2026-11-24T20:58:00+00:00` | `0` | `[]` | `0.0` | `11` | `['USA100', 'USOIL.S', 'XAGUSD']` | `11` (`stale_data`) |
| 5 | `2026-11-26` | `2026-11-26T19:59:00` | `2026-11-26T17:59:00+00:00` | `0` | `['USDJPY', 'GER40']` | `0.2127192` | `0` | `['USA100', 'USOIL.S', 'XAGUSD']` | `0` |
| 6 | `2026-11-26` | `2026-11-26T19:59:00` | `2026-11-26T17:59:00+00:00` | `0` | `['USDJPY', 'GER40']` | `0.2127192` | `0` | `['USA100', 'USOIL.S', 'XAGUSD']` | `0` |

### 1.2 Exact Breakdown of `rejected_signals` (`44` Total) & `stale_symbols` (`11` Total)

In `build_monitoring_report()` (`paper_monitor.py:318-332, 382-392`):

- **`total_rejected_signals = 44`**:
  - **By `reason`:** `{"stale_data": 44}` (`100%`).
  - **By `sleeve`:** `{"ALL": 44}` (`100%`).
  - **By `date` (`bar_date`):** `2026-11-24`: `44` (11 per record across Records 1–4); `2026-11-26`: `0` (Records 5–6).
  - **By `symbol` (4 events each, 1 per record on `2026-11-24`):** `XAUUSD` (4), `XAGUSD` (4), `EURUSD` (4), `USDJPY` (4), `GBPJPY` (4), `GER40` (4), `USA100` (4), `USA500` (4), `USOIL.S` (4), `BTCUSD` (4), `ETHUSD` (4).
  - **Details:** `bar_age_hours=72.26 > max=72.00` (Rec 1), `72.38` (Rec 2), `72.39` (Rec 3), `72.41` (Rec 4).
- **`stale_symbols = 11`**:
  - `['BTCUSD', 'ETHUSD', 'EURUSD', 'GBPJPY', 'GER40', 'USA100', 'USA500', 'USDJPY', 'USOIL.S', 'XAGUSD', 'XAUUSD']`.
  - **Root cause:** `paper_monitor.py:322-323, 331` computes `combined_stale = sorted(ledger_stale | set(stale_market))` where `ledger_stale` accumulates `rec["stale_symbols"]` across **all** historical records. As of `2026-11-26T22:40:26Z`, `stale_market` is **empty** (all 11 symbols on disk have `age_h` between `0.16h` and `4.69h`, well below `72.0h`), and Records 5–6 both have `stale_symbols: []`.
- **`spread_blocked_count = 18`** (`3` symbols x `6` records):
  - `USA100`, `USOIL.S`, and `XAGUSD` appear in `spread_blocked_symbols` in all 6 records, yet contribute **0** entries to `rejected_signals` because `adaptive_signals.py:472` guards `rejected_signals.append(...)` with `if abs(float(target_w.get(sym, 0.0))) > 1e-12`.

---

## 2. Intended vs. Eligible vs. Deployed Exposure (Priority 0)

### 2.1 Why `D1=0.2127, USA100_H1=0.7873` Produced `gross_exposure = 0.2127192`

In Records 5 and 6 (`bar_date = 2026-11-26`, `as_of_utc = 2026-11-26T17:59:00+00:00`):

1. **Sleeve Capital Allocation (`adaptive_signals.py:412-420`):**
   `allocate_invvol_sleeves` computes 60-day inverse-volatility weights across the two sleeves:
   - `D1_FXCapped_LO_Top2`: **`0.2127192`** (`21.27%`)
   - `S3_Donch48_USA100_H1`: **`0.7872808`** (`78.73%`)
   - Sum of intended sleeve weights = `1.0000000`.
2. **`D1_FXCapped_LO_Top2` Sleeve Execution (`adaptive_signals.py:83-136, 425`):**
   - `compute_d1_fx_capped_weights` selects Top-2 (`USDJPY` score `0.18250337`, `GER40` score `-0.12329038`) with raw D1 weights `USDJPY = 0.833256`, `GER40 = 0.166744` (sum = `1.0`).
   - Scaled by `sleeve_weights[D1] = 0.2127192`:
     - `USDJPY`: `0.17724948`
     - `GER40`: `0.03546972`
     - Deployed D1 exposure = **`0.2127192`**.
3. **`S3_Donch48_USA100_H1` Sleeve Execution (`adaptive_signals.py:177-218, 426-429, 465-485`):**
   - On `2026-11-26 19:00:00` (latest M1 `19:59:00`), `USA100` H1 has `atr14 = 103.20`, `atr96 = 211.24` (`atr14/atr96 = 0.488545 < 0.85`), `close = 26184.2` inside `[donch_lo=24987.9, donch_hi=26460.0]`, so `h1_s3_signal = 0` (flat).
   - Simultaneously, `USA100` is in `spread_blocked_symbols`: `current_spread = 1.8`, `rolling_median_spread = 1.5`. In `signals.py:94`, `spreads > (1.2 * med)` evaluates `1.8 > 1.7999999999999998` (`True` due to IEEE 754 float64 representation of `1.2 * 1.5`).
   - Deployed `S3_Donch48_USA100_H1` exposure = **`0.0`**.
4. **Resulting Portfolio Exposure:**
   - `gross_exposure = 0.2127192`, `net_exposure = 0.2127192`.
   - **`idle_capital = 1.0 - 0.2127192 = 0.7872808` (`78.73%` cash)** because unused/blocked `S3_Donch48_USA100_H1` budget is neither reallocated nor surfaced separately from `sleeve_weights`.

### 2.2 Required New Monitoring & Ledger Fields

To separate capital intent from risk-gate eligibility and actual deployment, add the following fields to `adaptive_signals.py` ledger output and `paper_monitor.py` report:

| Field | Type | Definition / Example (for Rec 6) |
|---|---|---|
| `intended_sleeve_weights` | `dict[str, float]` | Raw allocator weights before signal/gate filtering: `{"D1_FXCapped_LO_Top2": 0.2127192, "S3_Donch48_USA100_H1": 0.7872808}` |
| `eligible_sleeve_weights` | `dict[str, float]` | Intended weight for sleeves passing all data/news/spread gates (0 if sleeve's traded symbols are gated): `{"D1_FXCapped_LO_Top2": 0.2127192, "S3_Donch48_USA100_H1": 0.0}` |
| `actual_deployed_sleeve_exposure` | `dict[str, float]` | Sum of `abs(final_target_weight)` attributable to each sleeve: `{"D1_FXCapped_LO_Top2": 0.2127192, "S3_Donch48_USA100_H1": 0.0}` |
| `blocked_sleeve_weights` | `dict[str, float]` | `intended_sleeve_weights[s] - eligible_sleeve_weights[s]` per sleeve: `{"D1_FXCapped_LO_Top2": 0.0, "S3_Donch48_USA100_H1": 0.7872808}` |
| `idle_capital` | `float` | `max(0.0, max_leverage - gross_exposure)` (or `1.0 - gross_exposure` at 1.0x cap): `0.7872808` |
| `risk_gate_reason` | `dict[str, str \| None]` | Per-sleeve primary gate/flat reason (`"spread_gate"`, `"news_blackout"`, `"stale_data"`, `"missing_data"`, `"no_signal"`, or `null`): `{"D1_FXCapped_LO_Top2": null, "S3_Donch48_USA100_H1": "spread_gate+no_signal"}` |

---

## 3. Line-by-Line Audit of `paper_monitor.py` (Priority 1)

### 3.1 `Signal Match (Exp vs Obs)` (`paper_monitor.py:273-276, 361-366`; `cli.py:269`)

- **Current implementation:**
  - `observed_selected = sorted([sym for sym, w in latest_weights.items() if abs(w) > 1e-12])` (`line 273`)
  - `expected_selected = sorted([str(s) for s in (latest.get("selected_symbols") or observed_selected)])` (`lines 274-276`)
  - `signal_match = (expected_selected == observed_selected)` (`line 364`)
- **Defect:** This is a **tautological intra-record consistency check** comparing two fields (`selected_symbols` vs. non-zero keys of `target_weights`) written by the same function (`AdaptiveHybridSignalEngine.generate`) in the same JSON line. It does not verify weights, Long/Short sign, sleeve-level signals, or independent recomputation from market bars.

### 3.2 `target_price` vs `simulated_exec_price`, `spread`, and `slippage_est` (`paper_monitor.py:279-308`)

Observed output from `build_monitoring_report()` on Record 6:

| Symbol | `target_weight` | `target_price` (`latest_prices`) | `mkt_px` (`_price_for_date(None)`) | `spread` | `half_spr` | `slippage_est` (`1 bps`) | `simulated_exec_price` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `GER40` | `0.03546972` | `25225.94` | `25225.94` (`2026-11-26`) | `1.11` | `0.555` | `2.522594` | `25229.017594` |
| `USDJPY` | `0.17724948` | `159.222` | `159.225` (`2026-11-27`) | `0.022` | `0.011` | `0.015922` | `159.251923` |

Confirmed issues in `lines 286-308`:
1. **Signal-bar vs. latest-bar price mismatch (`line 289`):** `mkt_px = _price_for_date(prices, None, sym, fallback=tgt_px)` pulls the latest available bar (`2026-11-27` for `USDJPY = 159.225`) rather than the signal bar (`2026-11-26 = 159.222`), mixing `+0.003` market drift into `simulated_exec_price`.
2. **Bid/Ask side handling (`lines 293-298`):** `sim_exec_px = mkt_px + direction * (half_spr + slip_px)` assumes `mkt_px` is a **Mid** price. However, MT5 `*_M1.csv` `close` prices are **Bid** prices (`ask = bid + spread`). Treating Bid as Mid undercharges Long entries by `0.5 * spread` (`bid + 0.5*spread` instead of `bid + spread = ask`) and overcharges Short entries by `0.5 * spread` (`bid - 0.5*spread` instead of `bid`).
3. **Slippage scaling (`line 202, 294`):** `slip_frac = 1.0 / 10000.0` (`1 bps` of notional) is not double-counted with `half_spr`, **but** it is mis-scaled relative to instrument spread:
   - `GER40`: `spread = 1.11` (`0.44 bps`), whereas `slippage_est = 2.522594` (`1.00 bps`) is **`227.3%` of full spread** (`454.5%` of half-spread). By contrast, `15%` of spread is `0.1665` (`0.066 bps`).
   - `USDJPY`: `spread = 0.022` (`1.38 bps`), whereas `slippage_est = 0.0159225` (`1.00 bps`) is **`72.4%` of full spread** (`144.7%` of half-spread). `15%` of spread is `0.0033` (`0.21 bps`).

### 3.3 Daily PnL & Sleeve Attribution (`paper_monitor.py:196-267, 338-345`)

Observed `daily_pnl` has 6 rows (`cumulative_pnl = -6.525e-05`, `equity = 0.99993475`):
- Rows 1–3 (`2026-11-24` x3) and Row 4 (`2026-11-24` -> `2026-11-26`): `gross_ret = 0.0, cost = 0.0, net_ret = 0.0` (Rec 1–4 had `0` weights).
- Row 5 (`Rec 5 2026-11-26` -> `Rec 6 2026-11-26`): `gross_ret = 0.0`, **`cost = 3.43e-05`**, `net_ret = -3.43e-05`.
- Row 6 (`Rec 6 2026-11-26` -> `Market 2026-11-27`): `gross_ret = 3.34e-06` (from `USDJPY` `159.222 -> 159.225` * `0.17724948`), **`cost = 3.43e-05`**, `net_ret = -3.096e-05`.

Confirmed defects:
1. **Duplicate `bar_date` records & non-turnover cost charging (`lines 204-237`):** The loop does not deduplicate records by `bar_date` (charging `3.43e-05` on the zero-duration `Rec 5 -> Rec 6` step) and charges `abs(w) * (spr_cost + slip_frac)` on total holding weight rather than turnover `abs(w_cur - w_prev)`.
2. **Corrupted sleeve attribution (`lines 244-251`):** `sleeve_pnl` splits `net_ret` by intended `sleeve_weights` (`0.2127192` vs `0.7872808`), attributing `-5.137e-05` to `S3_Donch48_USA100_H1` (which held `0.0` exposure) and `-1.388e-05` to `D1_FXCapped_LO_Top2`.
3. **Asynchronous `ffill()` (`lines 79-80`):** `_load_available_d1_quotes` forward-fills `GER40` onto `2026-11-27` (yielding `0.0` return) while `USDJPY` marks to a `2026-11-27 00:30` partial bar.

---

## 4. Concrete Phase 2 Remediation Specs

1. **Exposure & Sleeve Accounting (`adaptive_signals.py` & `paper_monitor.py`):**
   - Emit `intended_sleeve_weights`, `eligible_sleeve_weights`, `actual_deployed_sleeve_exposure`, `blocked_sleeve_weights`, `idle_capital`, and per-sleeve `risk_gate_reason` in every ledger record and monitoring report.
   - Attribute `sleeve_pnl` directly from each sleeve's actual deployed symbol weights (`w_sleeve_i * sym_ret - turnover_cost_sleeve_i`), never from intended `sleeve_weights`.
2. **Ledger Deduplication & Turnover-Based Costing (`paper_monitor.py`):**
   - Deduplicate ledger records by `bar_date` (keep latest `as_of_utc` per `bar_date`) before computing `daily_pnl`.
   - Charge transaction costs on **weight turnover** `abs(w_t[sym] - w_{t-1}[sym])` rather than `abs(w_t[sym])`.
3. **SpreadGate & Rejection Logging (`signals.py` & `adaptive_signals.py`):**
   - Fix IEEE 754 boundary in `SpreadGate.is_blocked_df` (`spreads > (self.max_spread_mult * med) + 1e-12` or `np.round(..., 12)`).
   - Log `spread_gate` rejections for any active/candidate sleeve symbol (including H1 `USA100` when `S3_Donch48_USA100_H1` is enabled), and in `paper_monitor.py` report **latest-record** `stale_symbols` / `rejected_signals` separately from **historical cumulative** counts.
4. **Execution, Bid/Ask & Signal Match (`paper_monitor.py`):**
   - Model MT5 Bid prices explicitly (`Long entry = bid + spread + slip`, `Long exit = bid - slip`, `Short entry = bid - slip`, `Short exit = bid + spread + slip`) and anchor `simulated_exec_price` to the signal-bar price (`tgt_px`) rather than future bars.
   - Parameterize slippage as `max(min_slip, slip_spread_frac * spread)` (e.g., `0.15 * spread`) instead of flat `1 bps` notional across FX and equity indices.
   - Replace tautological `Signal Match` with a comparison against recomputed `AdaptiveHybridSignalEngine` targets (or explicit schema/checksum validation).
