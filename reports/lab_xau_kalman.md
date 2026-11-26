# XAUUSD Causal Kalman Filter Innovation Lab

## 1. Experimental Setup & Anti-Lookahead Protocol
- **Asset Traded:** `XAUUSD` (`contract_size = 100.0`, `point = 0.01`, `swap_long = -73.56 pts/day`, `swap_short = 0.0 pts/day`).
- **Chronological Splits:**
  - `IS`: `< 2024-01-01`
  - `VALID`: `2024-01-01 .. 2025-06-30`
  - `HOLDOUT`: `>= 2025-07-01`
- **Causal Kalman Filter:** Random-walk state transition $\theta_t = \theta_{t-1} + w_t$ with step-by-step 1-step-ahead innovation $e_t = y_t - x_t^\top \hat{\theta}_{t|t-1}$, prediction variance $S_t = x_t^\top P_{t|t-1} x_t + R$, and standardized innovation $z_t = e_t / \sqrt{S_t}$. Process noise $Q = q I_d$ and observation noise $R = r$ calibrated by maximizing causal marginal log-likelihood strictly on `IS`.
- **Exogenous Alignment:** `Pair3_GCF_D1` uses `yahoo_GCF_1d.parquet` merged via `pd.merge_asof(..., direction='backward', allow_exact_matches=False)` so only strictly prior `GC=F` daily closes (`t-1` or earlier) are visible.
- **Execution & Costs:** Signal at bar `t` enters at `open[t+1]`, non-overlapping. Wide stops: `SL = 2.0 ATR14`, `TP = 4.0 ATR14` or `Trail = 2.0 ATR14`, `MaxHold = 48h` (48 bars H1, 12 bars H4, 2 bars D1). Costs: actual bar median spread + `15%` slippage + overnight swap per UTC midnight crossed.

## 2. Kalman Calibration & Innovation Diagnostics (IS-Calibrated)

| Pair | TF | N (IS/VAL/HOLD) | Q* | R* | LL (IS) | std(z) IS/VAL/HOLD | |z|>2 % (IS/VAL/HOLD) | Final Beta |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Pair1_XAG | H1 | 12323/8810/8345 | `1e-07` | `1e-06` | 64000.1 | 0.74/0.88/1.10 | 2.2%/3.5%/5.5% | `[6.6675, 0.4058]` |
| Pair1_XAG | H4 | 3225/2316/2191 | `1e-06` | `1e-06` | 14335.1 | 0.62/0.70/0.84 | 1.1%/1.9%/3.4% | `[6.6642, 0.4067]` |
| Pair1_XAG | D1 | 527/386/366 | `1e-06` | `1e-05` | 1845.8 | 1.11/1.47/1.63 | 6.6%/13.7%/18.9% | `[6.5921, 0.4266]` |
| Pair2_MULTI | H1 | 12323/8810/8345 | `1e-08` | `1e-06` | 64242.9 | 0.96/1.20/1.61 | 4.6%/8.0%/14.0% | `[7.7467, 0.4161, 0.2559, -0.225]` |
| Pair2_MULTI | H4 | 3225/2316/2191 | `1e-07` | `1e-06` | 14948.5 | 0.93/1.11/1.48 | 4.3%/7.1%/12.5% | `[7.657, 0.4093, 0.2281, -0.2018]` |
| Pair2_MULTI | D1 | 527/386/366 | `1e-06` | `1e-06` | 1880.6 | 0.89/1.12/1.34 | 3.4%/7.3%/10.9% | `[7.2187, 0.3914, 0.2577, -0.1028]` |
| Pair3_GCF_D1 | D1 | 527/386/366 | `1e-06` | `1e-05` | 1591.6 | 1.11/1.21/1.78 | 7.6%/8.5%/21.0% | `[5.9623, 0.2714]` |

## 3. Strategy Results (Net of Spread + 15% Slippage + Swap)

| Pair | TF | Mode | Exit | IS N | IS WR% | IS PF | IS ExpR | IS DD(R) | VAL N | VAL WR% | VAL PF | VAL ExpR | VAL DD(R) | HOLD N | HOLD WR% | HOLD PF | HOLD ExpR | HOLD DD(R) | HOLD t-stat (p) |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| Pair1_XAG | H1 | MeanRev | TP4 | 156 | 29.5% | 0.66 | -0.245 | 41.8 | 139 | 35.3% | 0.82 | -0.118 | 25.5 | 189 | 34.9% | 1.01 | +0.005 | 23.5 | +0.05 (0.960) |
| Pair1_XAG | H1 | MeanRev | Trail2 | 182 | 33.0% | 0.80 | -0.083 | 23.0 | 172 | 39.0% | 0.93 | -0.028 | 14.6 | 233 | 35.6% | 0.93 | -0.029 | 30.4 | -0.43 (0.669) |
| Pair1_XAG | H1 | Momentum | TP4 | 160 | 31.2% | 0.77 | -0.162 | 37.5 | 144 | 36.8% | 0.98 | -0.010 | 14.6 | 181 | 39.8% | 1.10 | +0.058 | 11.6 | +0.57 (0.568) |
| Pair1_XAG | H1 | Momentum | Trail2 | 181 | 38.1% | 0.92 | -0.030 | 20.7 | 176 | 33.5% | 0.89 | -0.043 | 22.9 | 236 | 33.1% | 0.89 | -0.047 | 21.7 | -0.71 (0.476) |
| Pair1_XAG | H4 | MeanRev | TP4 | 28 | 50.0% | 0.84 | -0.073 | 3.4 | 31 | 45.2% | 1.40 | +0.162 | 3.3 | 42 | 38.1% | 0.68 | -0.168 | 9.6 | -1.07 (0.289) |
| Pair1_XAG | H4 | MeanRev | Trail2 | 29 | 48.3% | 0.79 | -0.076 | 4.1 | 32 | 31.2% | 0.79 | -0.066 | 3.4 | 45 | 31.1% | 0.76 | -0.101 | 7.7 | -0.66 (0.515) |
| Pair1_XAG | H4 | Momentum | TP4 | 27 | 29.6% | 0.68 | -0.172 | 7.2 | 30 | 60.0% | 2.13 | +0.324 | 4.4 | 42 | 38.1% | 0.90 | -0.048 | 5.7 | -0.28 (0.785) |
| Pair1_XAG | H4 | Momentum | Trail2 | 27 | 25.9% | 0.94 | -0.023 | 4.5 | 29 | 44.8% | 1.63 | +0.186 | 3.0 | 43 | 48.8% | 1.80 | +0.211 | 3.3 | +1.26 (0.213) |
| Pair1_XAG | D1 | MeanRev | TP4 | 27 | 55.6% | 0.90 | -0.023 | 3.3 | 32 | 59.4% | 1.00 | -0.001 | 1.6 | 44 | 43.2% | 0.88 | -0.030 | 3.8 | -0.32 (0.754) |
| Pair1_XAG | D1 | MeanRev | Trail2 | 27 | 55.6% | 0.93 | -0.015 | 3.1 | 32 | 59.4% | 0.96 | -0.009 | 1.5 | 44 | 43.2% | 0.74 | -0.062 | 3.6 | -0.75 (0.456) |
| Pair1_XAG | D1 | Momentum | TP4 | 26 | 30.8% | 0.58 | -0.102 | 3.6 | 33 | 39.4% | 0.79 | -0.050 | 4.1 | 45 | 55.6% | 1.19 | +0.041 | 4.3 | +0.44 (0.662) |
| Pair1_XAG | D1 | Momentum | Trail2 | 26 | 34.6% | 0.61 | -0.088 | 3.4 | 33 | 39.4% | 0.75 | -0.062 | 4.5 | 45 | 55.6% | 1.22 | +0.046 | 4.1 | +0.50 (0.619) |
| Pair2_MULTI | H1 | MeanRev | TP4 | 249 | 35.3% | 0.88 | -0.078 | 33.3 | 241 | 30.3% | 0.70 | -0.212 | 56.3 | 282 | 37.2% | 1.07 | +0.045 | 33.0 | +0.55 (0.580) |
| Pair2_MULTI | H1 | MeanRev | Trail2 | 287 | 31.0% | 0.83 | -0.075 | 33.9 | 303 | 34.0% | 0.88 | -0.048 | 22.4 | 374 | 39.6% | 1.14 | +0.052 | 19.5 | +0.90 (0.367) |
| Pair2_MULTI | H1 | Momentum | TP4 | 242 | 31.0% | 0.74 | -0.187 | 51.2 | 241 | 36.5% | 1.03 | +0.019 | 25.4 | 298 | 33.2% | 0.83 | -0.110 | 51.7 | -1.45 (0.149) |
| Pair2_MULTI | H1 | Momentum | Trail2 | 299 | 34.1% | 0.80 | -0.081 | 40.9 | 279 | 40.5% | 1.24 | +0.091 | 11.1 | 384 | 35.4% | 0.98 | -0.007 | 26.1 | -0.13 (0.894) |
| Pair2_MULTI | H4 | MeanRev | TP4 | 84 | 50.0% | 1.11 | +0.049 | 9.0 | 87 | 37.9% | 0.75 | -0.136 | 15.5 | 107 | 41.1% | 0.68 | -0.159 | 20.6 | -1.70 (0.091) |
| Pair2_MULTI | H4 | MeanRev | Trail2 | 91 | 44.0% | 1.12 | +0.041 | 7.8 | 94 | 27.7% | 0.59 | -0.183 | 19.1 | 126 | 37.3% | 0.68 | -0.126 | 18.9 | -1.64 (0.104) |
| Pair2_MULTI | H4 | Momentum | TP4 | 90 | 40.0% | 0.77 | -0.113 | 20.3 | 82 | 51.2% | 1.30 | +0.122 | 5.1 | 107 | 46.7% | 1.36 | +0.152 | 7.8 | +1.38 (0.170) |
| Pair2_MULTI | H4 | Momentum | Trail2 | 94 | 38.3% | 0.85 | -0.059 | 13.5 | 86 | 44.2% | 1.23 | +0.075 | 6.5 | 114 | 44.7% | 1.64 | +0.199 | 4.2 | +2.03 (0.044) |
| Pair2_MULTI | D1 | MeanRev | TP4 | 15 | 53.3% | 0.56 | -0.098 | 1.6 | 19 | 57.9% | 1.05 | +0.009 | 2.1 | 33 | 39.4% | 0.94 | -0.016 | 3.2 | -0.14 (0.889) |
| Pair2_MULTI | D1 | MeanRev | Trail2 | 15 | 53.3% | 0.56 | -0.098 | 1.6 | 19 | 57.9% | 1.07 | +0.015 | 2.0 | 33 | 39.4% | 0.75 | -0.062 | 3.1 | -0.67 (0.505) |
| Pair2_MULTI | D1 | Momentum | TP4 | 14 | 21.4% | 0.36 | -0.142 | 2.0 | 20 | 40.0% | 0.65 | -0.083 | 2.9 | 33 | 54.5% | 1.05 | +0.013 | 4.7 | +0.11 (0.909) |
| Pair2_MULTI | D1 | Momentum | Trail2 | 14 | 28.6% | 0.40 | -0.124 | 1.7 | 20 | 40.0% | 0.60 | -0.102 | 3.3 | 33 | 54.5% | 1.08 | +0.019 | 4.6 | +0.18 (0.859) |
| Pair3_GCF_D1 | D1 | MeanRev | TP4 | 29 | 48.3% | 0.81 | -0.039 | 2.3 | 24 | 41.7% | 0.47 | -0.109 | 3.8 | 53 | 47.2% | 0.89 | -0.020 | 4.0 | -0.30 (0.762) |
| Pair3_GCF_D1 | D1 | MeanRev | Trail2 | 29 | 48.3% | 0.83 | -0.035 | 2.2 | 24 | 41.7% | 0.48 | -0.105 | 3.7 | 53 | 47.2% | 0.91 | -0.015 | 4.0 | -0.24 (0.810) |
| Pair3_GCF_D1 | D1 | Momentum | TP4 | 29 | 41.4% | 0.63 | -0.084 | 2.8 | 24 | 58.3% | 1.99 | +0.102 | 1.0 | 52 | 48.1% | 1.01 | +0.002 | 3.7 | +0.03 (0.979) |
| Pair3_GCF_D1 | D1 | Momentum | Trail2 | 29 | 41.4% | 0.66 | -0.076 | 2.7 | 24 | 58.3% | 1.99 | +0.102 | 1.0 | 52 | 50.0% | 0.86 | -0.024 | 3.3 | -0.39 (0.699) |

## 4. Diagnosis
- **Survivors passing both VALID (`N>=10`, `ExpR>0`) and HOLDOUT (`N>=5`, `ExpR>0`):** 4 of 28 tested configurations.
- **Top HOLDOUT configuration (`N>=5`):** `Pair1_XAG H4 Momentum Trail2` with IS `ExpR=-0.023` (`PF=0.94`, `N=27`), VALID `ExpR=+0.186` (`PF=1.63`, `N=29`), HOLDOUT `ExpR=+0.211` (`PF=1.80`, `N=43`, `t=+1.26`, `p=0.213`).
- **Innovation Calibration:** Check `std(z)` across IS/VALID/HOLDOUT in Section 2. When `std(z)` drifts above 1.0 in VALID/HOLDOUT (e.g., during the 2024-2026 gold bull regime), static IS-calibrated `(Q, R)` underestimates innovation variance, inflating `|z_t|` trigger frequency.
- **Mean-Reversion vs Momentum:** Compare `MeanRev` vs `Momentum` across H1, H4, and D1 to verify whether Kalman residual spikes represent transient cointegration dislocations (mean-reverting) or structural gold trend breakouts.

## 5. Next Methodology / Hypothesis
1. **Adaptive Observation Noise / GARCH-Kalman:** Replace static IS-frozen `R` with a causal EWMA variance estimator on `e_t^2` (or `R_t = alpha * e_{t-1}^2 + (1-alpha) * R_{t-1}`) so `S_t` adapts to high-volatility gold regimes in VALID/HOLDOUT without lookahead.
2. **Cointegration Velocity Filter:** Condition entries on `|z_t| > 2.0` combined with Kalman slope stability (`|Delta beta_t|`) or macro regime gating (e.g., DXY/US10Y) to avoid fading structural regime shifts.
