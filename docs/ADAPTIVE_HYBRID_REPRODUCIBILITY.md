# Track 1: `Adaptive_Hybrid_D1_H1` Research Reproducibility & Deep Audit

**Reproduction Script:** [`tools/reproduce_adaptive_hybrid.py`](../tools/reproduce_adaptive_hybrid.py)  
**Target Baseline:** [`tools/exp_adaptive_dispersion.py`](../tools/exp_adaptive_dispersion.py) & [`reports/lab_adaptive_dispersion.md`](../reports/lab_adaptive_dispersion.md)  
**Audit Date:** `2026-11-27`

---

## 1. Exact Provenance & Environment

- **Git Commit:** `f7b344f` (`f7b344f294f06ee3a6f425f67abfd49fdc48d80e`)
  - *Note:* `reports/lab_adaptive_dispersion.md` records `3c979fe` because it was generated prior to the final `f7b344f` commit.
- **Python:** `3.11.15` (`/Users/a/projects/xau-quant/.venv/bin/python`)
- **Platform:** `macOS-27.0.1-arm64-arm-64bit`
- **Package Versions:**
  - `numpy`: `2.4.6`
  - `pandas`: `3.1.1`
  - `polars`: `2.2.0`
  - `scipy`: `1.17.1`
  - `scikit-learn`: `1.9.1`
  - `pydantic`: `2.14.4`
- **Random Seed:** `42` (bootstrap `np.random.default_rng(42)`)
- **Evaluation Splits (`1,272` total D1 bars `2021-11-26`..`2026-11-24`; `1,207` post-`65d`-warmup evaluation days):**
  - `IS`: `471d` (`2022-03-01` .. `2023-12-29`)
  - `VALID`: `379d` (`2024-01-02` .. `2025-06-30`)
  - `HOLDOUT`: `357d` (`2025-07-01` .. `2026-11-24`)
- **IS-Frozen Regime Calibration (`< 2024-01-01`):**
  - `ar_is_p85 = 0.6669922569555546` (`0.6670`)
  - `disp_is_p10 / p50 / p90 = 0.60966 / 0.87427 / 1.20761` (`0.610 / 0.874 / 1.208`)

### Dataset Fingerprints (`11 *_M1.csv` + `11 *_spec.csv`, Total M1 Rows: `20,758,644`)

| Symbol | `*_M1.csv` SHA-256 | Size (bytes) | M1 Rows | UTC Date Range | `*_spec.csv` SHA-256 | Spec Size |
|---|---|---:|---:|---|---|---:|
| `XAUUSD` | `f3d275b76b17362a99855689304a9c9a205819816fb7d691e672da51198b8b23` | `88,354,590` | `1,762,810` | `2021-11-26 01:00` .. `2026-11-24 23:56` | `6ddb357b23092a0e469506850b9fe41cf3544a300c43665099a1292b2c3d50c5` | `277` |
| `XAGUSD` | `481854be7d4d3843a931c480e4e129d02b12fce93b9e96d6378da7e71a26536f` | `80,753,804` | `1,756,270` | `2021-11-26 01:43` .. `2026-11-25 01:42` | `a049bbc7eed041760ddbddc04858d24613dcad53bdbcd8496d9d267ff300f7f7` | `279` |
| `EURUSD` | `fa4b79d41197a03b7e5844a1e0d3eb287e85675d107a491629037a4fcfa9598d` | `94,926,144` | `1,852,545` | `2021-11-25 23:57` .. `2026-11-24 23:56` | `efbbac0d60a08d714ab726a984431eb0ea9abf40dea25040f3d1ad83f0058969` | `279` |
| `USDJPY` | `43b6dccc336bba538df5f9c503b695ceab5370b02f6c8f583820fa3fb27da1d7` | `92,081,537` | `1,851,303` | `2021-11-25 23:58` .. `2026-11-24 23:57` | `2b05c37c1a5c087d516ec8432febfa65059f84bd974200d1cc8c06054705902e` | `280` |
| `GBPJPY` | `b7b78be4fdad9ec664b39ace62333c49d929c7448b37de005dac49915f269a77` | `92,900,181` | `1,857,319` | `2021-11-26 01:43` .. `2026-11-25 01:42` | `3d6d5bb63e97baeb92667553532941dce150d8e847ce99d94bfcc5a53c946304` | `280` |
| `GER40` | `aff28aed8685f9cd20910c07e6a21b8d4bdc8cfc5f1a49dcbb24beca13173600` | `65,930,597` | `1,203,713` | `2021-11-26 09:00` .. `2026-11-24 22:58` | `b1de0b31cc50707f09dd04b23d30beeeb3692b8a52ea612baadfc7e2d17b85e0` | `270` |
| `USA100` | `2200a6e808dcf5f7e80feb908fbf48a7c1a2682462253449bf326319fe1d22a0` | `91,433,852` | `1,760,703` | `2021-11-26 01:43` .. `2026-11-25 01:42` | `4584675020b19a1b9be9b772f266a934b9de6a9c09221b18405e46765770b10f` | `270` |
| `USA500` | `05a41f6b1f7970cb7fbc22908df1760d506023744e17b5d1f06eb23e726f858b` | `85,491,075` | `1,736,531` | `2021-11-26 01:43` .. `2026-11-25 01:42` | `5d7573e6f1d3e8ec35af6d58a8910c503a4de7d942635a821c116d4d6b70ff5f` | `270` |
| `USOIL.S` | `0b9434175db0002ed48f51ea50729993457f66dff95e9e0cf25031dbecadfc2f` | `71,864,167` | `1,739,178` | `2021-11-26 01:43` .. `2026-11-25 01:42` | `612d5ade504077b3fa09f8f4b410dfdd6da496de6f804b6077cbbd2882198e69` | `274` |
| `BTCUSD` | `807af71a5b10b46fe523eb244d746c4f321c8baa5af5769ca8ad41dcf6311464` | `158,640,031` | `2,619,250` | `2021-11-26 01:41` .. `2026-11-25 01:40` | `0ea5ef7e2c3888b0875c8159abedc5205cf5c5e614882e842dc9a657c1d242aa` | `272` |
| `ETHUSD` | `eca1b6c27a053be52481406fafa4c4ce6f24d0a4ab0fb92cf78373424a24f6e7` | `144,883,819` | `2,619,022` | `2021-11-26 01:43` .. `2026-11-25 01:42` | `9cf1881f8d7564e222ca3379d6c56ae71da82c5144409fa760216cca208c957e` | `272` |

*(Each `*_spec.csv` contains 13 data rows; all share `server=HFMarketsGlobal-Demo4`, `account_currency=IDR`, `gmt_offset_now_sec=7200`.)*

---

## 2. Clean Reproduction of `reports/lab_adaptive_dispersion.md`

All metrics across `IS`, `VALID`, and `HOLDOUT` at both `1x` and `3x` costs match `reports/lab_adaptive_dispersion.md` identically:

| Variant | Split | `1x` Sharpe | Sortino | CAGR | MaxDD | Calmar | Turn/Day | `3x` Sharpe | `3x` CAGR | `3x` MaxDD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `Baseline_LO_Top2_VT10` | IS | +1.38 | +2.15 | +13.63% | -5.70% | +2.39 | 30.4% | +0.70 | +6.54% | -8.52% |
| `Baseline_LO_Top2_VT10` | VALID | +1.37 | +2.02 | +14.78% | -7.89% | +1.87 | 33.0% | +0.69 | +6.91% | -9.25% |
| `Baseline_LO_Top2_VT10` | HOLDOUT | +1.21 | +1.72 | +13.75% | -9.22% | +1.49 | 34.2% | +0.70 | +7.48% | -11.01% |
| `FXCapped_LO_Top2_VT10` | IS | +1.14 | +1.74 | +11.13% | -7.91% | +1.41 | 29.4% | +0.37 | +3.14% | -11.30% |
| `FXCapped_LO_Top2_VT10` | VALID | +1.51 | +2.27 | +16.48% | -7.43% | +2.22 | 32.3% | +0.80 | +8.24% | -8.78% |
| `FXCapped_LO_Top2_VT10` | HOLDOUT | +1.41 | +2.03 | +16.35% | -9.07% | +1.80 | 31.8% | +0.91 | +10.02% | -10.33% |
| `DispersionScaled_LO_Top2` | IS | +1.34 | +2.10 | +11.83% | -5.45% | +2.17 | 27.7% | +0.74 | +6.21% | -7.65% |
| `DispersionScaled_LO_Top2` | VALID | +0.85 | +1.17 | +7.96% | -8.16% | +0.98 | 29.7% | +0.19 | +1.42% | -9.48% |
| `DispersionScaled_LO_Top2` | HOLDOUT | +0.92 | +1.25 | +9.85% | -10.06% | +0.98 | 32.3% | +0.43 | +4.12% | -12.50% |
| `Adaptive_Hybrid_D1_H1` | IS | +1.71 | +3.76 | +13.40% | -4.60% | +2.92 | 12.9% | +1.07 | +8.09% | -5.30% |
| `Adaptive_Hybrid_D1_H1` | VALID | +1.92 | +3.83 | +12.79% | -3.24% | +3.94 | 12.6% | +1.18 | +7.57% | -4.52% |
| `Adaptive_Hybrid_D1_H1` | HOLDOUT | +1.91 | +3.64 | +12.57% | -2.94% | +4.27 | 11.7% | +1.03 | +6.43% | -3.75% |

---

## 3. Deep Technical & Execution Audits

### A. D1-to-H1 Return Alignment & Sleeve Execution Timing (Zero Lookahead Verified)
1. **D1 Sleeve (`FXCapped_LO_Top2_VT10`):**
   - `ecs.load_universe("D1")` (`tools/exp_cross_sectional.py:94-152`) resamples `*_M1.csv` to `1D` (`last`) and keeps synchronous trading days (`close_raw.dropna().index`); zero/NaN spread fallback uses strictly `IS` median (`< 2024-01-01`).
   - `build_fx_capped_lo_weights` (`tools/exp_adaptive_dispersion.py:96-148`) computes `w_arr[t]` from `CS_Mom_20d[t]`, `vol_ann[t]`, and `r_arr[t-19:t+1] @ w_base`.
   - `acsd.simulate_portfolio_ext` (`tools/audit_cross_sectional_deep.py:72-96`) strictly executes `desired = w_tgt[t-1]` against `ret[t]`. **Zero lookahead.**
2. **H1 Sleeves (`S3_Donch48_USA100_H1`, `S1_Cont_BTCUSD_H1`):**
   - `ema.load_bars` (`tools/exp_multi_atr_convexity.py:86-141`) resamples `*_M1.csv` to `1h`; `donch_hi_48` / `donch_lo_48` use `shift(1).rolling(48)`.
   - `amsp.simulate_convexity_with_mtm` (`tools/audit_multi_strategy_portfolio.py:172-291`) evaluates `signals[t]` at bar `t` close, enters at `opens[t+1]`, checks intra-bar SL **before** updating `best_px` / trailing SL, and books bar-by-bar MTM (`bar_r`) summing identically to `net_r`.
   - **Minor Code-Level Caveat:** `ema.load_bars:135-137` uses full-sample `pos_spr.median()` as fallback when `spread <= 0`. This affects `7 / 29,415` (`0.02%`) `USA100` H1 bars and `104 / 43,746` (`0.24%`) `BTCUSD` H1 bars.
3. **H1-to-D1 Aggregation & Hybrid Combiner:**
   - Both D1 and H1 series share the same naive broker server clock (`Europe/Athens`). `amsp.align_bar_r_to_daily` (`tools/audit_multi_strategy_portfolio.py:504-524`) uses `np.searchsorted(daily_dates, bar_dates, side="left")`, summing weekday H1 bars onto their matching D1 date and rolling weekend `BTCUSD` H1 bars forward causally to Monday's D1 bar, scaled by `risk_per_trade = 0.01`.
   - `build_invvol_capped_hybrid` (`tools/exp_adaptive_dispersion.py:266-308`) uses `win = r_arr[t - 60 : t]` (strictly `< t`) for 60-day inverse-vol weighting, scales by `min(1.0, 0.10 / port_vol)`, and multiplies against `r_arr[t]`. **Zero lookahead.**

### B. `1.0x` Gross Leverage Cap Verification at Every Timestamp

| Series / Slice | Min | P05 | Median | P95 | P99 | Max | Days `> 1.0` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `Adaptive_Hybrid_D1_H1` (`1,207` eval days) | `1.000000` | `1.000000` | `1.000000` | `1.000000` | `1.000000` | `1.000000` | `0` |
| `Adaptive_Hybrid_D1_H1` (`1,272` all D1 bars) | `1.000000` | `1.000000` | `1.000000` | `1.000000` | `1.000000` | `1.000000` | `0` |
| `Adaptive_Hybrid_D1_H1` (`IS` `471d`) | `1.000000` | `1.000000` | `1.000000` | `1.000000` | `1.000000` | `1.000000` | `0` |
| `Adaptive_Hybrid_D1_H1` (`VALID` `379d`) | `1.000000` | `1.000000` | `1.000000` | `1.000000` | `1.000000` | `1.000000` | `0` |
| `Adaptive_Hybrid_D1_H1` (`HOLDOUT` `357d`) | `1.000000` | `1.000000` | `1.000000` | `1.000000` | `1.000000` | `1.000000` | `0` |
| `FXCapped_LO_Top2_VT10` target `w` (`1,207d`) | `0.135332` | `0.272650` | `0.933753` | `1.000000` | `1.000000` | `1.000000` | `0` |

Because the 3-sleeve InvVol portfolio's 60d realized volatility is consistently below the `10%` target, `scale = min(1.0, 0.10 / port_vol)` evaluates to `1.0` on every single day, keeping gross sleeve leverage pinned at `1.000000x` with zero breaches.

### C. Contract Specifications & Cost Model Gaps (`data/*_spec.csv`)

| Symbol | `point` | `digits` | `contract_size` | `tick_value` | `tick_size` | `swap_long` | `swap_short` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `XAUUSD` | `0.01000000` | `2` | `100.00` | `18187.53899` | `0.01000000` | `-73.5600` | `0.0000` |
| `XAGUSD` | `0.00100000` | `3` | `1000.00` | `18226.09101` | `0.00100000` | `-26.0000` | `0.0000` |
| `EURUSD` | `0.00001000` | `5` | `100000.00` | `18187.53899` | `0.00001000` | `-7.9000` | `0.0000` |
| `USDJPY` | `0.00100000` | `3` | `100000.00` | `11418.88231` | `0.00100000` | `0.0000` | `-24.5000` |
| `GBPJPY` | `0.00100000` | `3` | `100000.00` | `11441.72197` | `0.00100000` | `0.0000` | `-32.8000` |
| `GER40` | `0.01000000` | `2` | `1.00` | `0.01000` | `0.01000000` | `-4.1800` | `0.0000` |
| `USA100` | `0.01000000` | `2` | `1.00` | `0.10000` | `0.10000000` | `-5.8300` | `0.0000` |
| `USA500` | `0.01000000` | `2` | `1.00` | `0.10000` | `0.01000000` | `-1.5800` | `0.0000` |
| `USOIL.S` | `0.01000000` | `2` | `100.00` | `1.00000` | `0.01000000` | `0.0000` | `-16.0000` |
| `BTCUSD` | `0.00100000` | `3` | `1.00` | `18.22609` | `0.00100000` | `-8.0000` | `-4.0000` |
| `ETHUSD` | `0.00100000` | `3` | `1.00` | `18.22609` | `0.00100000` | `-8.0000` | `-4.0000` |

**Modeled vs. Missing Cost Components:**
- **Broker Commissions:** **Missing** (no per-lot or fixed commission in any `tools/*.py` simulator; only bar-median spread + static slippage + swap).
- **Extreme-Vol Slippage:** **Missing** (static `SLIP_FRAC = 0.15`; `cost_mult=3.0` scales static spread+slippage+swap uniformly rather than conditioning on volatility/liquidity spikes).
- **Overnight Gap Execution:** **Not modeled on SL/TP exits** (`simulate_convexity_with_mtm` fills at exact `sl_px`/`tp_px` rather than `opens[k]` when a bar gaps through a stop).
- **`BTCUSD` CFD vs. Spot Differences:** `BTCUSD_spec.csv` is an HFMarketsGlobal-Demo4 CFD (`contract_size=1.0`, `swap_long=-8.0`, `swap_short=-4.0`) with 24/7 bars (`373,581` Sat + `373,522` Sun M1 rows). Notably, `exp_cross_sectional.py` (`load_universe`) applies `swap_pts * point / close` (near zero) to `BTCUSD`, whereas `exp_multi_atr_convexity.py` (`compute_daily_swap_px`) branches on `contract_size < 50.0` and applies `-8%` p.a. long / `-4%` p.a. short (`n_nights` without triple-Wednesday swap).

---

## 4. Extended Robustness & Bootstrap (`Adaptive_Hybrid_D1_H1`, `1x` Cost)

### A. `HOLDOUT` (`357d`) Bootstrap Comparison (`1,000` Paths, `seed=42`)

| Method | `L` | Sh P05 | Sh P50 | Sh P95 | MaxDD P05 | MaxDD P50 | MaxDD P95 | CAGR P05 | CAGR P50 | CAGR P95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `Stationary` | 5 | +0.66 | +1.86 | +2.95 | -6.12% | -3.43% | -2.16% | +3.82% | +12.07% | +21.28% |
| `MovingBlk` | 5 | +0.78 | +1.96 | +3.08 | -5.97% | -3.47% | -2.21% | +4.60% | +12.84% | +22.50% |
| `Stationary` | 10 | +0.68 | +1.90 | +3.09 | -5.57% | -3.20% | -2.08% | +3.99% | +12.49% | +22.20% |
| `MovingBlk` | 10 | +0.97 | +1.99 | +3.05 | -5.13% | -3.05% | -2.03% | +5.86% | +13.13% | +21.56% |
| `Stationary` | 20 | +0.70 | +1.89 | +3.09 | -5.35% | -3.24% | -2.26% | +3.91% | +12.36% | +21.66% |
| `MovingBlk` | 20 | +0.90 | +2.09 | +3.22 | -4.90% | -3.02% | -2.03% | +5.43% | +14.04% | +23.60% |
| `Stationary` | 40 | +0.71 | +1.91 | +3.09 | -5.25% | -3.32% | -2.26% | +4.30% | +12.43% | +21.87% |
| `MovingBlk` | 40 | +1.19 | +2.26 | +3.41 | -4.08% | -2.67% | -2.03% | +7.36% | +15.46% | +25.30% |

### B. Per-Year Breakdown (`2022–2026`, `1,207` Post-Warmup Days)

| Year | Days | Ann Sharpe | CAGR | MaxDD | Ann Vol |
|---|---:|---:|---:|---:|---:|
| `2022` | 216 | +1.51 | +12.49% | -4.60% | 8.02% |
| `2023` | 255 | +1.92 | +14.17% | -3.40% | 7.05% |
| `2024` | 254 | +2.41 | +17.09% | -2.67% | 6.64% |
| `2025` | 252 | +1.96 | +12.17% | -3.24% | 5.94% |
| `2026` | 230 | +1.31 | +8.55% | -2.94% | 6.42% |

### C. Per-Volatility-Regime Breakdown (Causal `shift(1)` 20d Realized Vol Terciles)

Cutoffs across `1,207` post-warmup days: `P33 = 5.04%`, `P67 = 6.95%`.

| Regime | Days | Ann Sharpe | CAGR | MaxDD | Ann Vol |
|---|---:|---:|---:|---:|---:|
| `Low Vol  (<= 5.04%)` | 403 | +1.73 | +13.05% | -2.67% | 7.23% |
| `Mid Vol  (5.04%-6.95%)` | 402 | +1.98 | +15.50% | -3.81% | 7.43% |
| `High Vol (> 6.95%)` | 402 | +1.78 | +10.40% | -2.52% | 5.64% |

---

## 5. `HOLDOUT` Selection Bias & Leakage Trace (`v14` -> `v15` -> `Adaptive_Hybrid_D1_H1`)

- **Parameter & Calibration Level (Clean):** Inside `exp_adaptive_dispersion.py`, `AR_60d` (`IS_p85 = 0.6670`) and `Disp_20d` percentiles are strictly frozen on `IS < 2024-01-01`, `regime_diagnostics_is_valid` inspects only `IS` and `VALID`, and `FXCapped` (`max_fx=1`) + `max_leverage=1.0` address structural risk caveats from `v15` (`MASTER_RESEARCH_REPORT.md:66, 98`).
- **Sleeve-Selection Level (`HOLDOUT` Previously Observed):** The 3 underlying sleeves were inherited from `v14`/`v15` reports that explicitly filtered survivors using `HOLDOUT` thresholds:
  - `D1 LO_Top2_VolTgt10` came from `reports/lab_cross_sectional.md:108-115` (`Cross-Split Survivors (Net Sharpe > 0.5 in IS, VALID, and HOLDOUT)`), though it was also #1 in `IS` (`+1.38`) and `VALID` (`+1.37`) with a broad 120-cell plateau (`94.2%` `HOLDOUT Sharpe > 0` in `reports/audit_cross_sectional_deep.md:49-61`).
  - `S3_Donch48_USA100_H1` and `S1_Cont_BTCUSD_H1` came from `reports/lab_multi_atr_convexity.md:84-98` (`Cross-Split Positive Survivors (IS > 0, VALID > 0, HOLDOUT > 0, N >= 10)`). Notably, `S3_Donch48_USA100_H1` had weaker `VALID` (`t=+0.78, p=0.4349, ExpR=+0.100`) than `S3_Donch20_USA100_H1` (`t=+1.60, p=0.1108, ExpR=+0.162`), but stronger `HOLDOUT` (`ExpR=+0.278` vs `+0.092`).
- **Conclusion:** Execution and alignment code are free of lookahead, and `Adaptive_Hybrid_D1_H1` reproduces identically across all splits, years, vol regimes, and bootstrap block lengths. However, `HOLDOUT >= 2025-07-01` in `lab_adaptive_dispersion.md` is a **multi-use validation check** rather than a virgin out-of-sample test because the 3 sleeves were pre-selected with knowledge of `v14`/`v15` `HOLDOUT` outcomes.
