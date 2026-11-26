# `Adaptive_Hybrid_V2_D1_H1` Revalidation & Audit

**Strategy:** `Adaptive_Hybrid_V2_D1_H1` (`D1_FXCapped_LO_Top2` + `S3_Donch48_USA100_H1`, **excluding** `S1_Cont_BTCUSD_H1`)  
**Revalidation Script:** [`tools/exp_adaptive_hybrid_v2.py`](../tools/exp_adaptive_hybrid_v2.py)  
**Lab Report:** [`reports/lab_adaptive_hybrid_v2.md`](../reports/lab_adaptive_hybrid_v2.md)  
**Git Commit:** `4a76046`  
**Audit Date:** `2026-11-27`

---

## 1. Provenance, Data Sync & Cost Model Verification

- **Dataset Range (`mbl sync`):** `2021-11-26` to `2026-11-26` (`11` assets, `1,274` total D1 bars, `1,209` post-`65d`-warmup evaluation days). Compared to the earlier `2026-11-24` snapshot (`1,272` D1 bars, `357d` HOLDOUT), the synced dataset adds `2` D1 bars (`2026-11-25` and `2026-11-26`).
- **Chronological Splits (Zero Lookahead):**
  - `IS (< 2024-01-01)`: `471d` (`2022-03-01` .. `2023-12-29`)
  - `VALID (2024-01-01 .. 2025-06-30)`: `379d` (`2024-01-02` .. `2025-06-30`)
  - `HOLDOUT (>= 2025-07-01)`: `359d` (`2025-07-01` .. `2026-11-26`)
- **Fixed `% p.a.` Swap Accounting:**
  - Verified in `tools/exp_cross_sectional.py` (`contract_size < 50.0` -> `(swap / 100.0) / 365.0`) and `tools/exp_multi_atr_convexity.py` (`compute_daily_swap_px`).
  - Under the fixed swap model, `D1_FXCapped_LO_Top2` records `+1.03` (IS), `+1.38` (VALID), and `+1.31` (HOLDOUT) `1x` Sharpe (vs `+1.14 / +1.51 / +1.41` in the pre-fix `reports/lab_adaptive_dispersion.md` snapshot).
- **Strict `1.0x` Gross Leverage Cap:**
  - Verified across all `1,274` D1 bars (`0` days `> 1.0`, `max = 1.000000`).
  - During `IS` and `VALID`, gross sleeve weight is `1.000000x` on every day; during `HOLDOUT`, the causal `10%` target-vol cap (`scale = min(1.0, 0.10 / port_vol)`) actively de-levers on `>5%` of days (`min = 0.868538`, `p05 = 0.981349`, `median = 1.000000`).

---

## 2. Executive Performance & Comparison (`V2` 2-Sleeve vs `3-Sleeve`)

### 2.1 `Adaptive_Hybrid_V2_D1_H1` Headline Metrics (`1x` & `3x` Costs)

| Split | `1x` Sharpe | Sortino | CAGR | MaxDD | Calmar | Turn/Day | `3x` Sharpe | `3x` CAGR | `3x` MaxDD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `IS` (`471d`) | **+1.45** | +2.65 | +11.84% | -5.98% | +1.98 | 17.9% | **+0.51** | +3.81% | -7.25% |
| `VALID` (`379d`) | **+1.26** | +2.22 | +10.57% | -5.32% | +1.99 | 18.4% | **+0.42** | +3.15% | -7.39% |
| `HOLDOUT` (`359d`) | **+2.04** | +3.77 | +17.24% | -3.83% | +4.50 | 16.8% | **+1.39** | +11.31% | -5.86% |

### 2.2 Quantifying the Effect of Excluding `S1_Cont_BTCUSD_H1`

Comparing `Adaptive_Hybrid_V2_D1_H1` (2-sleeve) against `Adaptive_Hybrid_D1_H1_3Sleeve` on the **exact same synced dataset and fixed swap model**:
- **IS:** `1x` Sharpe changes from `+1.66` to **`+1.45`** (`-0.21`); `3x` Sharpe changes from `+0.91` to **`+0.51`**.
- **VALID:** `1x` Sharpe changes from `+1.85` to **`+1.26`** (`-0.59`); `3x` Sharpe changes from `+0.98` to **`+0.42`**.
- **HOLDOUT:** `1x` Sharpe **improves** from `+1.89` to **`+2.04`** (`+0.15`), CAGR rises from `+12.42%` to **`+17.24%`**, and `3x` cost Sharpe **improves** from `+0.90` to **`+1.39`** (`+0.49`), with a modest MaxDD increase from `-3.04%` to **`-3.83%`**.

Comparing against the **preserved historical 3-sleeve baseline** in `reports/lab_adaptive_dispersion.md` (`1.71` IS, `1.92` VALID, `1.91` HOLDOUT):
- The combined effect of (1) fixing `% p.a.` swap accounting, (2) syncing through `2026-11-26`, and (3) excluding `S1_Cont_BTCUSD_H1` shifts `1x` Sharpe by `-0.26` (IS), `-0.66` (VALID), and **`+0.13`** (HOLDOUT: `+1.91` -> **`+2.04`**), while `3x` HOLDOUT Sharpe improves from `+1.03` to **`+1.39`**.
- **Diagnosis:** `S1_Cont_BTCUSD_H1` contributed strong `IS` (`+1.15`) and `VALID` (`+1.68`) returns, but degraded sharply in `HOLDOUT` (`+0.71` at `1x`, **`-0.06`** at `3x` cost). Removing it eliminates crypto overnight swap/slippage fragility and improves `HOLDOUT` `3x`-cost resilience by `+0.49` Sharpe.

---

## 3. Sleeve Attribution & Diversification

- **Balanced InvVol Weights (`1x` Cost):**
  - `IS`: `D1_FXCapped_LO_Top2` `0.555` vs `S3_Donch48_USA100_H1` `0.445` (corr `-0.018`).
  - `VALID`: `D1_FXCapped_LO_Top2` `0.527` vs `S3_Donch48_USA100_H1` `0.473` (corr `+0.037`).
  - `HOLDOUT`: `D1_FXCapped_LO_Top2` `0.491` vs `S3_Donch48_USA100_H1` `0.505` (corr `+0.100`).
- **Return & Variance Contribution:**
  - `IS`: `D1` `48.4%` return / `46.0%` variance; `S3` `51.6%` return / `54.0%` variance.
  - `VALID`: `D1` `65.1%` return / `47.3%` variance; `S3` `34.9%` return / `52.7%` variance.
  - `HOLDOUT`: `D1` `39.6%` return / `45.7%` variance; `S3` `60.4%` return / `54.3%` variance.
- Neither sleeve dominates portfolio variance (`45.7%–47.3%` D1 vs `52.7%–54.3%` S3), and near-zero cross-sleeve correlation (`-0.018` to `+0.100`) lifts `V2` HOLDOUT Sharpe (`+2.04`) above both standalone sleeves (`+1.31` D1, `+1.71` S3).

---

## 4. HOLDOUT Bootstrap & Temporal Stability

- **Stationary & Moving-Block Bootstrap (`L = 5, 10, 20, 40`, `1,000` paths, `seed=42`, `1x` Cost):**
  - Across all 8 bootstrap configurations, median Sharpe (`P50`) ranges from **`+1.96` to `+2.40`**, `5th`-percentile Sharpe (`P05`) remains strictly positive (**`+0.63` to `+1.06`**), and `P(Sharpe > 0)` is **`99.0%` to `100.0%`**.
  - At `L=10d` Stationary Bootstrap, `V2` achieves `Sh P05/P50/P95 = +0.70 / +2.00 / +3.23` vs `3-Sleeve` `+0.64 / +1.87 / +3.02` and standalone `D1_FXCapped_LO_Top2` `-0.14 / +1.28 / +2.73`.
- **Per-Year Stability (`2022–2026`, Post-Warmup, `1x` Cost):**
  - Every calendar year is positive: `2022` (`+1.17` Sh, `+9.92%` CAGR), `2023` (`+1.71` Sh, `+13.50%` CAGR), `2024` (`+1.41` Sh, `+12.80%` CAGR), `2025` (`+2.19` Sh, `+16.89%` CAGR), `2026` (`+1.37` Sh, `+11.50%` CAGR).
- **Causal 20d Realized Volatility Terciles:**
  - `Low Vol (<= 6.30%)`: `+2.35` Sh (`-3.98%` MaxDD); `Mid Vol (6.30%–8.29%)`: `+0.95` Sh (`-4.39%` MaxDD); `High Vol (> 8.29%)`: `+1.44` Sh (`-6.01%` MaxDD).

---

## 5. Audit Verdict & Caveats

- **Verification Status:** **PASS** on independent 2-sleeve revalidation (`tools/exp_adaptive_hybrid_v2.py` passes `ruff check` with zero warnings and reproduces all metrics under fixed `% p.a.` swap and `1.0x` gross leverage cap).
- **Remaining Research Caveat (from Track 4 Adversarial Review):** While excluding `S1_Cont_BTCUSD_H1` resolves BTC overnight swap/slippage fragility and improves HOLDOUT `1x` (`+2.04`) and `3x` (`+1.39`) Sharpe, `S3_Donch48_USA100_H1` still exhibits lower `VALID` Sharpe (`+0.61`) than `HOLDOUT` (`+1.71`). Live paper monitoring should continue tracking `V2` against standalone `D1_FXCapped_LO_Top2` (`--disable-h1-s3` fallback).
