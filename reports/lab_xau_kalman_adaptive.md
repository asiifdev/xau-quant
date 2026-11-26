# XAUUSD Adaptive-R Causal Kalman Filter Lab (H4)

## 1. Experimental Setup & Anti-Lookahead Protocol
- **Target Pairs (H4):** `Pair1_XAG` (`log(XAUUSD) ~ alpha_t + beta_t log(XAGUSD)`) and `Pair2_MULTI` (`log(XAUUSD) ~ alpha_t + b1_t log(XAGUSD) + b2_t log(EURUSD) + b3_t log(USDJPY)`).
- **Splits:** `IS (< 2024-01-01)`, `VALID (2024-01-01 .. 2025-06-30)`, `HOLDOUT (>= 2025-07-01)`.
- **Causal Adaptive Observation Variance:** Initialized at IS-calibrated `(Q*, R*)` (`R_0 = R*`). At bar `t`, innovation `e_t = y_t - x_t^T theta_{t|t-1}` and variance `S_t = x_t^T P_{t|t-1} x_t + R_t` are computed strictly prior to updating `R_{t+1} = alpha * e_t^2 + (1 - alpha) * R_t` (`alpha in {0.00, 0.02, 0.05, 0.10}`).
- **Regime / Stability Gates:**
  - `SlopeP80`: `||Delta beta_t||_2 < IS_p80`, where `IS_p80` is the 80th percentile of factor-slope step changes computed strictly on `IS` post-warmup.
  - `ATR_gt085`: `ATR14 / ATR96 > 0.85` (avoids dead volatility compression).
  - `ATR_lt115`: `ATR14 / ATR96 < 1.15` (avoids extreme volatility blow-offs).
- **Execution & Costs:** Signal at bar `t` -> entry at `open[t+1]`, non-overlapping, `SL = 2.0 ATR14`, `TP = 4.0 ATR14` or `Trail = 2.0 ATR14`, `MaxHold = 12` H4 bars (48h). Net of bar median spread + `15%` slippage + overnight swap (`contract_size = 100.0`, `point = 0.01`, `swap_long = -73.56 pts/day`, `swap_short = 0.0 pts/day`).

## 2. Adaptive-R Innovation Diagnostics (`std(z)` Drift Check)

| Pair | alpha | Q* | R* | LL (IS) | std(z) IS/VAL/HOLD | |z|>2 % IS/VAL/HOLD | med(R_t) IS/VAL/HOLD | IS_p80(|Delta beta|) |
| :--- | ---: | :--- | :--- | ---: | :--- | :--- | :--- | ---: |
| Pair1_XAG | 0.00 | `1e-06` | `1e-06` | 14335.1 | 0.62/0.70/0.84 | 1.1%/1.9%/3.4% | `1.0e-06`/`1.0e-06`/`1.0e-06` | 0.000669 |
| Pair1_XAG | 0.02 | `1e-06` | `1e-06` | 13856.0 | 0.51/0.54/0.58 | 0.4%/0.6%/0.6% | `4.8e-06`/`5.3e-06`/`1.1e-05` | 0.000570 |
| Pair1_XAG | 0.05 | `1e-06` | `1e-06` | 13872.0 | 0.51/0.54/0.58 | 0.5%/0.3%/0.6% | `4.5e-06`/`5.3e-06`/`1.0e-05` | 0.000577 |
| Pair1_XAG | 0.10 | `1e-06` | `1e-06` | 13889.6 | 0.51/0.54/0.58 | 0.5%/0.4%/0.5% | `4.1e-06`/`5.2e-06`/`9.5e-06` | 0.000576 |
| Pair2_MULTI | 0.00 | `1e-07` | `1e-06` | 14948.5 | 0.93/1.11/1.48 | 4.3%/7.1%/12.5% | `1.0e-06`/`1.0e-06`/`1.0e-06` | 0.001249 |
| Pair2_MULTI | 0.02 | `1e-07` | `1e-06` | 14331.1 | 0.68/0.72/0.78 | 1.5%/1.5%/2.6% | `5.2e-06`/`6.3e-06`/`1.5e-05` | 0.001141 |
| Pair2_MULTI | 0.05 | `1e-07` | `1e-06` | 14367.9 | 0.68/0.72/0.79 | 1.5%/1.4%/2.3% | `4.7e-06`/`6.0e-06`/`1.3e-05` | 0.001164 |
| Pair2_MULTI | 0.10 | `1e-07` | `1e-06` | 14407.4 | 0.69/0.72/0.79 | 1.5%/1.6%/2.2% | `4.2e-06`/`5.8e-06`/`1.2e-05` | 0.001158 |

## 3. Unfiltered Adaptive-R Sweep (`NoFilter`, Net of Costs)

| Pair | alpha | Mode | Exit | IS N | IS WR% | IS PF | IS ExpR | IS DD | VAL N | VAL WR% | VAL PF | VAL ExpR | VAL DD | HOLD N | HOLD WR% | HOLD PF | HOLD ExpR | HOLD DD | HOLD t (p) |
| :--- | ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| Pair1_XAG | 0.00 | MeanRev | TP4 | 28 | 50.0% | 0.84 | -0.073 | 3.4 | 31 | 45.2% | 1.40 | +0.162 | 3.3 | 42 | 38.1% | 0.68 | -0.168 | 9.6 | -1.07 (0.289) |
| Pair1_XAG | 0.00 | MeanRev | Trail2 | 29 | 48.3% | 0.79 | -0.076 | 4.1 | 32 | 31.2% | 0.79 | -0.066 | 3.4 | 45 | 31.1% | 0.76 | -0.101 | 7.7 | -0.66 (0.515) |
| Pair1_XAG | 0.00 | Momentum | TP4 | 27 | 29.6% | 0.68 | -0.172 | 7.2 | 30 | 60.0% | 2.13 | +0.324 | 4.4 | 42 | 38.1% | 0.90 | -0.048 | 5.7 | -0.28 (0.785) |
| Pair1_XAG | 0.00 | Momentum | Trail2 | 27 | 25.9% | 0.94 | -0.023 | 4.5 | 29 | 44.8% | 1.63 | +0.186 | 3.0 | 43 | 48.8% | 1.80 | +0.211 | 3.3 | +1.26 (0.213) |
| Pair1_XAG | 0.02 | MeanRev | TP4 | 11 | 45.5% | 0.63 | -0.206 | 3.7 | 11 | 54.5% | 2.34 | +0.451 | 2.5 | 11 | 27.3% | 0.39 | -0.385 | 4.4 | -1.33 (0.213) |
| Pair1_XAG | 0.02 | MeanRev | Trail2 | 12 | 41.7% | 0.71 | -0.136 | 3.8 | 10 | 40.0% | 1.35 | +0.108 | 2.0 | 11 | 36.4% | 0.50 | -0.250 | 3.1 | -0.96 (0.361) |
| Pair1_XAG | 0.02 | Momentum | TP4 | 11 | 27.3% | 0.90 | -0.052 | 4.2 | 11 | 45.5% | 0.99 | -0.003 | 4.3 | 11 | 18.2% | 0.38 | -0.459 | 8.0 | -1.45 (0.179) |
| Pair1_XAG | 0.02 | Momentum | Trail2 | 11 | 36.4% | 1.44 | +0.143 | 2.5 | 11 | 45.5% | 1.51 | +0.192 | 3.4 | 11 | 36.4% | 0.92 | -0.027 | 2.8 | -0.09 (0.929) |
| Pair1_XAG | 0.05 | MeanRev | TP4 | 14 | 42.9% | 0.64 | -0.193 | 3.4 | 7 | 42.9% | 1.73 | +0.271 | 2.5 | 12 | 41.7% | 0.87 | -0.061 | 3.0 | -0.19 (0.853) |
| Pair1_XAG | 0.05 | MeanRev | Trail2 | 15 | 26.7% | 0.37 | -0.318 | 4.9 | 7 | 28.6% | 1.03 | +0.010 | 2.0 | 12 | 25.0% | 0.40 | -0.309 | 3.9 | -1.31 (0.218) |
| Pair1_XAG | 0.05 | Momentum | TP4 | 14 | 35.7% | 1.07 | +0.028 | 2.7 | 8 | 62.5% | 1.70 | +0.266 | 3.0 | 12 | 16.7% | 0.24 | -0.541 | 8.3 | -2.10 (0.059) |
| Pair1_XAG | 0.05 | Momentum | Trail2 | 14 | 35.7% | 1.56 | +0.146 | 1.9 | 8 | 62.5% | 2.37 | +0.407 | 2.4 | 12 | 41.7% | 1.07 | +0.019 | 2.2 | +0.07 (0.945) |
| Pair1_XAG | 0.10 | MeanRev | TP4 | 14 | 42.9% | 0.64 | -0.193 | 3.4 | 9 | 33.3% | 0.82 | -0.111 | 2.5 | 10 | 40.0% | 0.87 | -0.075 | 4.0 | -0.19 (0.851) |
| Pair1_XAG | 0.10 | MeanRev | Trail2 | 15 | 26.7% | 0.37 | -0.318 | 4.9 | 9 | 22.2% | 0.60 | -0.170 | 2.0 | 10 | 30.0% | 0.54 | -0.211 | 2.5 | -0.76 (0.466) |
| Pair1_XAG | 0.10 | Momentum | TP4 | 14 | 35.7% | 1.07 | +0.028 | 2.7 | 9 | 66.7% | 2.66 | +0.571 | 2.0 | 10 | 20.0% | 0.38 | -0.461 | 7.4 | -1.40 (0.196) |
| Pair1_XAG | 0.10 | Momentum | Trail2 | 14 | 35.7% | 1.56 | +0.146 | 1.9 | 10 | 60.0% | 2.64 | +0.477 | 1.5 | 10 | 30.0% | 0.91 | -0.033 | 3.0 | -0.10 (0.922) |
| Pair2_MULTI | 0.00 | MeanRev | TP4 | 84 | 50.0% | 1.11 | +0.049 | 9.0 | 87 | 37.9% | 0.75 | -0.136 | 15.5 | 107 | 41.1% | 0.68 | -0.159 | 20.6 | -1.70 (0.091) |
| Pair2_MULTI | 0.00 | MeanRev | Trail2 | 91 | 44.0% | 1.12 | +0.041 | 7.8 | 94 | 27.7% | 0.59 | -0.183 | 19.1 | 126 | 37.3% | 0.68 | -0.126 | 18.9 | -1.64 (0.104) |
| Pair2_MULTI | 0.00 | Momentum | TP4 | 90 | 40.0% | 0.77 | -0.113 | 20.3 | 82 | 51.2% | 1.30 | +0.122 | 5.1 | 107 | 46.7% | 1.36 | +0.152 | 7.8 | +1.38 (0.170) |
| Pair2_MULTI | 0.00 | Momentum | Trail2 | 94 | 38.3% | 0.85 | -0.059 | 13.5 | 86 | 44.2% | 1.23 | +0.075 | 6.5 | 114 | 44.7% | 1.64 | +0.199 | 4.2 | +2.03 (0.044) |
| Pair2_MULTI | 0.02 | MeanRev | TP4 | 37 | 45.9% | 0.79 | -0.105 | 7.1 | 27 | 44.4% | 1.45 | +0.191 | 5.0 | 35 | 40.0% | 0.59 | -0.212 | 8.8 | -1.31 (0.199) |
| Pair2_MULTI | 0.02 | MeanRev | Trail2 | 39 | 38.5% | 0.57 | -0.176 | 8.2 | 26 | 38.5% | 1.42 | +0.116 | 2.1 | 38 | 28.9% | 0.56 | -0.198 | 7.5 | -1.46 (0.152) |
| Pair2_MULTI | 0.02 | Momentum | TP4 | 36 | 36.1% | 0.93 | -0.034 | 8.3 | 27 | 55.6% | 1.01 | +0.003 | 6.4 | 35 | 40.0% | 1.12 | +0.055 | 5.8 | +0.29 (0.776) |
| Pair2_MULTI | 0.02 | Momentum | Trail2 | 38 | 34.2% | 1.19 | +0.066 | 4.9 | 27 | 29.6% | 0.78 | -0.090 | 5.9 | 35 | 42.9% | 1.77 | +0.189 | 3.3 | +1.22 (0.230) |
| Pair2_MULTI | 0.05 | MeanRev | TP4 | 39 | 41.0% | 0.62 | -0.207 | 9.6 | 30 | 46.7% | 1.34 | +0.141 | 6.3 | 35 | 31.4% | 0.39 | -0.363 | 13.0 | -2.40 (0.022) |
| Pair2_MULTI | 0.05 | MeanRev | Trail2 | 41 | 34.1% | 0.46 | -0.219 | 9.5 | 30 | 43.3% | 1.23 | +0.067 | 3.4 | 37 | 27.0% | 0.50 | -0.241 | 8.9 | -1.77 (0.085) |
| Pair2_MULTI | 0.05 | Momentum | TP4 | 39 | 41.0% | 1.11 | +0.047 | 6.3 | 30 | 53.3% | 1.09 | +0.036 | 6.8 | 35 | 40.0% | 1.09 | +0.041 | 7.3 | +0.21 (0.835) |
| Pair2_MULTI | 0.05 | Momentum | Trail2 | 39 | 35.9% | 1.35 | +0.116 | 3.6 | 30 | 33.3% | 0.84 | -0.064 | 6.7 | 34 | 50.0% | 2.14 | +0.265 | 2.7 | +1.53 (0.135) |
| Pair2_MULTI | 0.10 | MeanRev | TP4 | 41 | 39.0% | 0.68 | -0.176 | 7.4 | 34 | 50.0% | 1.24 | +0.098 | 5.4 | 37 | 32.4% | 0.37 | -0.374 | 15.2 | -2.69 (0.011) |
| Pair2_MULTI | 0.10 | MeanRev | Trail2 | 44 | 36.4% | 0.57 | -0.167 | 8.7 | 34 | 41.2% | 1.06 | +0.019 | 4.3 | 39 | 25.6% | 0.29 | -0.344 | 13.4 | -3.32 (0.002) |
| Pair2_MULTI | 0.10 | Momentum | TP4 | 42 | 42.9% | 1.04 | +0.015 | 7.4 | 35 | 51.4% | 1.32 | +0.126 | 6.1 | 39 | 43.6% | 1.08 | +0.038 | 6.8 | +0.20 (0.843) |
| Pair2_MULTI | 0.10 | Momentum | Trail2 | 42 | 35.7% | 1.17 | +0.060 | 4.6 | 35 | 34.3% | 1.01 | +0.003 | 6.2 | 38 | 50.0% | 1.95 | +0.243 | 3.4 | +1.41 (0.167) |

## 4. Slope-Stability & ATR Expansion Gate Results (All Alphas, Filtered)

Showing all gated configurations passing `IS N>=10`, `VAL N>=10`, `HOLD N>=5` with positive `VALID ExpR > 0` and `HOLDOUT ExpR > 0` (plus best IS+VAL+HOLD):

| Pair | alpha | Gate | Mode | Exit | IS N | IS WR% | IS PF | IS ExpR | IS DD | VAL N | VAL WR% | VAL PF | VAL ExpR | VAL DD | HOLD N | HOLD WR% | HOLD PF | HOLD ExpR | HOLD DD | HOLD t (p) |
| :--- | ---: | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| Pair2_MULTI | 0.10 | ATR_gt085 | Momentum | TP4 | 36 | 41.7% | 1.11 | +0.043 | 6.7 | 31 | 51.6% | 1.07 | +0.025 | 7.3 | 33 | 42.4% | 1.10 | +0.051 | 7.3 | +0.25 (0.807) |
| Pair2_MULTI | 0.10 | ATR_lt115 | Momentum | Trail2 | 28 | 28.6% | 0.87 | -0.054 | 5.0 | 22 | 40.9% | 1.13 | +0.046 | 2.4 | 21 | 52.4% | 2.68 | +0.438 | 2.2 | +1.57 (0.133) |
| Pair2_MULTI | 0.10 | ATR_lt115 | Momentum | TP4 | 28 | 35.7% | 0.72 | -0.137 | 6.5 | 22 | 54.5% | 1.40 | +0.149 | 2.8 | 21 | 52.4% | 1.63 | +0.262 | 3.0 | +0.96 (0.350) |
| Pair1_XAG | 0.00 | ATR_gt085 | Momentum | Trail2 | 26 | 26.9% | 0.98 | -0.007 | 4.5 | 24 | 45.8% | 1.54 | +0.157 | 3.0 | 37 | 48.6% | 1.80 | +0.195 | 3.3 | +1.14 (0.263) |
| Pair2_MULTI | 0.00 | ATR_gt085 | Momentum | Trail2 | 84 | 39.3% | 0.88 | -0.044 | 12.5 | 76 | 43.4% | 1.18 | +0.059 | 5.2 | 97 | 44.3% | 1.63 | +0.192 | 5.6 | +1.85 (0.067) |
| Pair2_MULTI | 0.00 | ATR_gt085 | Momentum | TP4 | 81 | 38.3% | 0.71 | -0.139 | 19.4 | 73 | 52.1% | 1.31 | +0.122 | 5.5 | 90 | 45.6% | 1.43 | +0.171 | 7.8 | +1.44 (0.154) |
| Pair1_XAG | 0.00 | ATR_lt115 | Momentum | Trail2 | 13 | 15.4% | 0.58 | -0.234 | 3.7 | 21 | 47.6% | 1.29 | +0.095 | 2.1 | 21 | 38.1% | 1.32 | +0.117 | 2.9 | +0.48 (0.639) |
| Pair2_MULTI | 0.00 | ATR_lt115 | Momentum | TP4 | 60 | 40.0% | 0.86 | -0.069 | 12.4 | 63 | 49.2% | 1.27 | +0.118 | 5.0 | 82 | 46.3% | 1.25 | +0.110 | 6.9 | +0.87 (0.387) |
| Pair2_MULTI | 0.00 | ATR_lt115 | Momentum | Trail2 | 62 | 37.1% | 0.89 | -0.042 | 7.5 | 65 | 46.2% | 1.30 | +0.096 | 5.4 | 89 | 39.3% | 1.22 | +0.081 | 4.2 | +0.75 (0.456) |
| Pair2_MULTI | 0.02 | ATR_gt085 | Momentum | TP4 | 33 | 36.4% | 0.98 | -0.010 | 6.7 | 27 | 55.6% | 1.01 | +0.003 | 6.4 | 34 | 38.2% | 1.09 | +0.045 | 6.2 | +0.23 (0.822) |
| Pair2_MULTI | 0.00 | Slope+ATR_gt085 | Momentum | TP4 | 15 | 26.7% | 0.68 | -0.136 | 2.9 | 34 | 47.1% | 1.12 | +0.050 | 3.9 | 51 | 47.1% | 1.08 | +0.038 | 5.2 | +0.25 (0.807) |
| Pair2_MULTI | 0.00 | SlopeP80 | Momentum | TP4 | 15 | 26.7% | 0.68 | -0.136 | 2.9 | 39 | 46.2% | 1.06 | +0.027 | 4.0 | 58 | 44.8% | 1.05 | +0.022 | 5.2 | +0.16 (0.877) |

## 5. Diagnosis
- **Triple-Split Survivors (`IS>0`, `VALID>0`, `HOLDOUT>0` with `IS/VAL N>=10`, `HOLD N>=5`):** 4 of 192 tested configurations (and 23 passing `VALID>0` & `HOLDOUT>0`).
- **Best Triple-Split Survivor (by min split ExpR):** `Pair2_MULTI alpha=0.05 NoFilter Momentum TP4` -> IS `ExpR=+0.047` (`PF=1.11`, `N=39`), VALID `ExpR=+0.036` (`PF=1.09`, `N=30`), HOLDOUT `ExpR=+0.041` (`PF=1.09`, `N=35`, `t=+0.21`, `p=0.835`).
- **Top HOLDOUT Configuration (`N>=5`):** `Pair2_MULTI alpha=0.05 ATR_lt115 Momentum Trail2` -> IS `ExpR=+0.007` (`PF=1.02`, `N=22`), VALID `ExpR=-0.164` (`PF=0.61`, `N=15`), HOLDOUT `ExpR=+0.524` (`PF=3.32`, `N=17`, `t=+1.76`, `p=0.097`).
- **Innovation Calibration (`std(z)`):** Adaptive `R_t` eliminated the runaway `std(z)` drift in `Pair2_MULTI` (from `0.93 -> 1.11 -> 1.48` at `alpha=0.00` down to `0.68 -> 0.72 -> 0.78` at `alpha=0.02`, and `0.69 -> 0.72 -> 0.79` at `alpha=0.10`) and in `Pair1_XAG` (`0.62 -> 0.70 -> 0.84` to `0.51 -> 0.54 -> 0.58`). However, `std(z)` settled at `0.51-0.79` rather than `1.0` because `R_t` tracks total `e_{t-1}^2` while `S_t = x_t^T P_{t|t-1} x_t + R_t` adds state-covariance variance on top.
- **Gate Comparison:** `SlopeP80` (`|Delta beta_t| < IS_p80`) degraded Momentum returns by filtering out genuine structural breakouts; `ATR_lt115` boosted HOLDOUT `PF` (`2.68`-`3.32`) but reduced `IS`/`VALID` consistency; `ATR_gt085` preserved triple-split positivity at `alpha=0.10` (`TP4`).

## 6. Next Methodology / Hypothesis
1. **Asymmetric / Directional Innovation Gating:** Separate long vs short innovations (`z_t > +2` vs `z_t < -2`) and test whether Momentum edge is concentrated in upside gold breakouts (where swap is `-73.56 pts/day` on longs vs `0.0` on shorts) or symmetric across both directions.
2. **State-Space Velocity / Multi-Horizon Residual:** Combine causal adaptive-`R_t` innovations with a longer-horizon cointegration level (`z_t` persistence over 2-3 H4 bars) or macro rate/DXY filter (`US10Y`, `DXY`) to test whether IS negativity is driven by range-bound 2021-2023 chop.
