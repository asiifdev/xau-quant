# Swap-Aware Asymmetric Overnight Gate: XAUUSD Kalman Momentum

## 1. Experiment Setup
- **Model:** `Pair2_MULTI` (`log(XAUUSD) ~ alpha_t + b1_t log(XAGUSD) + b2_t log(EURUSD) + b3_t log(USDJPY)`)
- **Filter:** Strictly causal 1-step-ahead Adaptive-R Kalman (`alpha=0.10`), `(Q*, R*)` calibrated via marginal log-likelihood strictly on `IS (<2024-01-01)` after `60`-bar warmup.
- **Signal & Exits:** Momentum (`|z_t| > 2.0` -> enter next bar open), `SL = 2.0 ATR14`, `Trail = 2.0 ATR14`, `MaxHold = 48h` (`48` bars on `H1`, `12` bars on `H4`).
- **Transaction Costs & Swap:** Actual bar spread + `15%` slippage; `XAUUSD` overnight swap (`contract_size=100`, `point=0.01`): Long `-0.7356 px/night`, Short `+0.0000 px/night`.
- **Asymmetric Overnight Gate Rule:**
  - `Short` trades (`0.0` overnight swap) run the full `48h` trailing stop without forced `21:00` flattening.
  - `Long` trades (`-0.7356 px/night` swap) are checked at `21:00` server time (using M1 precision on `H4` `20:00` bars): if unrealized PnL (net of entry spread+slippage, in R) `< thr_R`, flatten at `21:00`; if `>= thr_R`, keep trailing overnight (`thr_R in [0.00, 0.25, 0.50, 1.00]`).
- **Chronological Splits:** `IS (<2024-01-01)`, `VALID (2024-01-01..2025-06-30)`, `HOLDOUT (>=2025-07-01)`.

## 2. Kalman Calibration Summary (IS-Only)
| TF | Bars | Q* | R* | LL (IS) | std(z) IS / VAL / HOLD |
|---|---:|---|---|---:|---|
| H1 | 29479 | `1e-08` | `1e-06` | 64242.9 | 0.83 / 0.86 / 0.90 |
| H4 | 7733 | `1e-07` | `1e-06` | 14948.5 | 0.69 / 0.72 / 0.79 |

## 3. H1 Comparison: Both_Overnight vs Swap-Aware Gate (Net)
| Variant | IS N | IS WR% | IS PF | IS ExpR | IS DD | IS t (p) | VAL N | VAL WR% | VAL PF | VAL ExpR | VAL DD | VAL t (p) | HOLD N | HOLD WR% | HOLD PF | HOLD ExpR | HOLD DD | HOLD t (p) |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|
| Both_Overnight | 261 | 36.4% | 0.80 | -0.082 | 34.3 | -1.31 (0.191) | 161 | 37.9% | 1.17 | +0.067 | 16.2 | +0.76 (0.450) | 170 | 35.3% | 1.00 | +0.002 | 12.2 | +0.02 (0.983) |
| Gate_Long_thr0.00R | 263 | 35.0% | 0.85 | -0.055 | 29.5 | -0.91 (0.362) | 163 | 34.4% | 1.08 | +0.031 | 16.4 | +0.37 (0.710) | 174 | 31.6% | 0.91 | -0.033 | 14.6 | -0.44 (0.658) |
| Gate_Long_thr0.25R | 263 | 36.9% | 0.88 | -0.044 | 27.0 | -0.73 (0.466) | 163 | 36.2% | 1.13 | +0.050 | 15.8 | +0.59 (0.554) | 176 | 33.5% | 0.88 | -0.045 | 14.6 | -0.63 (0.526) |
| Gate_Long_thr0.50R | 264 | 38.6% | 0.90 | -0.038 | 27.3 | -0.62 (0.534) | 163 | 38.0% | 1.16 | +0.060 | 14.9 | +0.71 (0.476) | 176 | 34.1% | 0.89 | -0.043 | 14.2 | -0.61 (0.543) |
| Gate_Long_thr1.00R | 266 | 38.7% | 0.94 | -0.024 | 25.4 | -0.39 (0.696) | 165 | 38.2% | 1.12 | +0.043 | 17.0 | +0.53 (0.597) | 176 | 34.7% | 0.90 | -0.035 | 13.3 | -0.50 (0.615) |

## 3. H4 Comparison: Both_Overnight vs Swap-Aware Gate (Net)
| Variant | IS N | IS WR% | IS PF | IS ExpR | IS DD | IS t (p) | VAL N | VAL WR% | VAL PF | VAL ExpR | VAL DD | VAL t (p) | HOLD N | HOLD WR% | HOLD PF | HOLD ExpR | HOLD DD | HOLD t (p) |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|
| Both_Overnight | 42 | 35.7% | 1.17 | +0.060 | 4.6 | +0.36 (0.723) | 35 | 34.3% | 1.01 | +0.003 | 6.2 | +0.02 (0.984) | 38 | 50.0% | 1.95 | +0.243 | 3.4 | +1.41 (0.167) |
| Gate_Long_thr0.00R | 44 | 27.3% | 1.23 | +0.066 | 4.0 | +0.43 (0.671) | 35 | 20.0% | 0.55 | -0.174 | 7.6 | -1.42 (0.164) | 38 | 42.1% | 1.94 | +0.210 | 2.7 | +1.27 (0.211) |
| Gate_Long_thr0.25R | 45 | 28.9% | 0.91 | -0.028 | 5.3 | -0.20 (0.841) | 35 | 31.4% | 0.53 | -0.159 | 7.5 | -1.38 (0.176) | 39 | 48.7% | 1.82 | +0.173 | 3.5 | +1.10 (0.278) |
| Gate_Long_thr0.50R | 45 | 31.1% | 0.93 | -0.022 | 4.8 | -0.16 (0.874) | 35 | 34.3% | 0.57 | -0.142 | 7.5 | -1.23 (0.227) | 40 | 50.0% | 1.34 | +0.071 | 3.5 | +0.55 (0.583) |
| Gate_Long_thr1.00R | 45 | 33.3% | 1.01 | +0.003 | 4.3 | +0.02 (0.983) | 35 | 34.3% | 0.57 | -0.142 | 7.5 | -1.23 (0.227) | 40 | 50.0% | 1.40 | +0.082 | 3.1 | +0.64 (0.528) |

## 4. SwapR Saved & Overnight Exposure vs Both_Overnight Baseline
| TF | Variant | IS SwapR | IS Saved | VAL SwapR | VAL Saved | HOLD SwapR | HOLD Saved | Total SwapR | Total Saved | Long Gated (N) | % Overnight (All) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 | Both_Overnight | -6.04 | +0.00 | -2.54 | +0.00 | -1.37 | +0.00 | -9.95 | +0.00 | 0 | 40.0% |
| H1 | Gate_Long_thr0.00R | -4.06 | +1.98 | -1.79 | +0.75 | -0.78 | +0.59 | -6.63 | +3.33 | 52 | 33.3% |
| H1 | Gate_Long_thr0.25R | -3.65 | +2.39 | -1.55 | +0.99 | -0.72 | +0.65 | -5.92 | +4.03 | 66 | 31.4% |
| H1 | Gate_Long_thr0.50R | -2.75 | +3.29 | -1.19 | +1.35 | -0.47 | +0.91 | -4.41 | +5.55 | 84 | 28.5% |
| H1 | Gate_Long_thr1.00R | -1.18 | +4.86 | -0.85 | +1.69 | -0.38 | +0.99 | -2.41 | +7.54 | 103 | 24.9% |
| H4 | Both_Overnight | -1.17 | +0.00 | -1.01 | +0.00 | -0.40 | +0.00 | -2.57 | +0.00 | 0 | 83.5% |
| H4 | Gate_Long_thr0.00R | -0.56 | +0.60 | -0.37 | +0.64 | -0.17 | +0.23 | -1.10 | +1.47 | 28 | 61.5% |
| H4 | Gate_Long_thr0.25R | -0.25 | +0.92 | -0.05 | +0.96 | -0.09 | +0.31 | -0.38 | +2.19 | 39 | 50.4% |
| H4 | Gate_Long_thr0.50R | -0.16 | +1.00 | +0.00 | +1.01 | -0.01 | +0.39 | -0.18 | +2.40 | 46 | 45.8% |
| H4 | Gate_Long_thr1.00R | +0.00 | +1.17 | +0.00 | +1.01 | +0.00 | +0.40 | +0.00 | +2.57 | 48 | 43.3% |

## 5. Long-Only Attribution (Effect of 21:00 Gate on Long Trades)
| TF | Variant | IS N | IS WR% | IS PF | IS ExpR | IS DD | IS t (p) | VAL N | VAL WR% | VAL PF | VAL ExpR | VAL DD | VAL t (p) | HOLD N | HOLD WR% | HOLD PF | HOLD ExpR | HOLD DD | HOLD t (p) |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|
| H1 | Both_Overnight | 146 | 33.6% | 0.69 | -0.143 | 28.9 | -1.64 (0.103) | 79 | 40.5% | 1.51 | +0.176 | 8.3 | +1.32 (0.191) | 81 | 42.0% | 1.51 | +0.178 | 5.2 | +1.38 (0.171) |
| H1 | Gate_Long_thr0.00R | 148 | 31.1% | 0.76 | -0.095 | 24.0 | -1.15 (0.254) | 81 | 33.3% | 1.30 | +0.101 | 8.5 | +0.84 (0.404) | 85 | 34.1% | 1.31 | +0.099 | 6.5 | +0.86 (0.392) |
| H1 | Gate_Long_thr0.25R | 148 | 34.5% | 0.80 | -0.075 | 22.4 | -0.91 (0.365) | 81 | 37.0% | 1.36 | +0.116 | 7.9 | +0.97 (0.337) | 86 | 38.4% | 1.25 | +0.074 | 6.2 | +0.69 (0.492) |
| H1 | Gate_Long_thr0.50R | 149 | 37.6% | 0.83 | -0.064 | 23.0 | -0.77 (0.443) | 81 | 40.7% | 1.44 | +0.136 | 7.9 | +1.15 (0.255) | 86 | 39.5% | 1.26 | +0.078 | 6.2 | +0.73 (0.465) |
| H1 | Gate_Long_thr1.00R | 151 | 37.7% | 0.90 | -0.039 | 21.3 | -0.47 (0.642) | 82 | 41.5% | 1.36 | +0.109 | 7.9 | +0.97 (0.335) | 86 | 40.7% | 1.31 | +0.093 | 6.2 | +0.87 (0.387) |
| H4 | Both_Overnight | 21 | 38.1% | 0.84 | -0.060 | 3.8 | -0.29 (0.778) | 19 | 36.8% | 1.20 | +0.077 | 3.8 | +0.33 (0.744) | 19 | 47.4% | 2.17 | +0.264 | 2.2 | +1.13 (0.274) |
| H4 | Gate_Long_thr0.00R | 22 | 22.7% | 0.96 | -0.010 | 3.0 | -0.06 (0.954) | 19 | 10.5% | 0.26 | -0.250 | 4.7 | -2.39 (0.028) | 19 | 31.6% | 2.22 | +0.197 | 1.5 | +0.94 (0.360) |
| H4 | Gate_Long_thr0.25R | 23 | 26.1% | 0.30 | -0.190 | 4.8 | -2.01 (0.057) | 19 | 31.6% | 0.13 | -0.222 | 4.2 | -3.13 (0.006) | 20 | 45.0% | 1.87 | +0.127 | 1.5 | +0.67 (0.511) |
| H4 | Gate_Long_thr0.50R | 23 | 30.4% | 0.33 | -0.178 | 4.6 | -1.96 (0.063) | 19 | 36.8% | 0.20 | -0.191 | 4.0 | -2.53 (0.021) | 21 | 47.6% | 0.53 | -0.066 | 1.5 | -0.99 (0.332) |
| H4 | Gate_Long_thr1.00R | 23 | 34.8% | 0.50 | -0.130 | 4.1 | -1.26 (0.222) | 19 | 36.8% | 0.20 | -0.191 | 4.0 | -2.53 (0.021) | 21 | 47.6% | 0.68 | -0.044 | 1.4 | -0.60 (0.555) |

## 6. Diagnosis
1. **H4 Gate Impact:** Baseline `H4 Both_Overnight` achieves `IS ExpR=+0.060 (PF 1.17, t=+0.36, p=0.723)`, `VAL ExpR=+0.003 (PF 1.01, t=+0.02, p=0.984)`, `HOLD ExpR=+0.243 (PF 1.95, t=+1.41, p=0.167)`. The top H4 gated variant by OOS (VALID+HOLDOUT) ExpR is `Gate_Long_thr0.00R`, yielding `IS ExpR=+0.066 (PF 1.23, t=+0.43, p=0.671)`, `VAL ExpR=-0.174 (PF 0.55, t=-1.42, p=0.164)`, `HOLD ExpR=+0.210 (PF 1.94, t=+1.27, p=0.211)`, saving `+1.47R` of overnight swap across all splits.
2. **H1 Gate Impact:** Baseline `H1 Both_Overnight` achieves `IS ExpR=-0.082 (PF 0.80, t=-1.31, p=0.191)`, `VAL ExpR=+0.067 (PF 1.17, t=+0.76, p=0.450)`, `HOLD ExpR=+0.002 (PF 1.00, t=+0.02, p=0.983)`. The top H1 gated variant by OOS (VALID+HOLDOUT) ExpR is `Gate_Long_thr0.50R`, yielding `IS ExpR=-0.038 (PF 0.90, t=-0.62, p=0.534)`, `VAL ExpR=+0.060 (PF 1.16, t=+0.71, p=0.476)`, `HOLD ExpR=-0.043 (PF 0.89, t=-0.61, p=0.543)`, saving `+5.55R` of overnight swap across all splits.
3. **Mechanism Check (Why the Gate Hurts OOS):** In Section 5 (`Long-Only Attribution`), `H4 Both_Overnight` Longs earn `VAL ExpR=+0.077 (PF 1.20)` and `HOLD ExpR=+0.264 (PF 2.17)`, whereas gating at `21:00` collapses `H4` Longs to `VAL ExpR=-0.250..-0.191 (p=0.006..0.028)` and `HOLD ExpR=-0.066` at `thr_R=0.50R`. Similarly on `H1`, gating improves `IS ExpR` (`-0.082` -> `-0.024` at `thr_R=1.00R`) but degrades both `VAL` (`+0.067` -> `+0.031..+0.060`) and `HOLD` (`+0.002` -> `-0.033..-0.045`). Saving `+1.47R..+2.57R` (`H4`) or `+3.33R..+7.54R` (`H1`) in swap does not compensate for truncating slow-developing Long winners at `21:00` before overnight continuation.

## 7. Next Methodology / Hypothesis
- **Hypothesis:** If `thr_R` truncation at `21:00` clips Longs that entered late in the US session (e.g., `16:00..20:00` server time) before they have time to reach `+thr_R`, conditioning the `21:00` gate on **minimum trade age** (only gate Longs held `>= 4h` at `21:00`, or skip Long entries in `18:00..20:59` before rollover) will avoid premature flat-outs while still eliminating swap on stale/losing Longs.
- **Validation Plan:** Test age-conditioned or pre-rollover entry-filtered `21:00` Long gating strictly out-of-sample on `IS / VALID / HOLDOUT` with `N`, `PF`, `ExpR`, `t-stat`, `p-value`, and `SwapR` saved.

