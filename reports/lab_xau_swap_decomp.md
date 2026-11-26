# Swap-Aware Directional & Intraday-Only Decomposition: XAUUSD Kalman Momentum

## 1. Experiment Setup
- **Model:** `Pair2_MULTI` (`log(XAUUSD) ~ alpha_t + b1_t log(XAGUSD) + b2_t log(EURUSD) + b3_t log(USDJPY)`)
- **Filter:** Strictly causal 1-step-ahead Adaptive-R Kalman (`alpha=0.10`), `(Q*, R*)` calibrated via marginal log-likelihood strictly on `IS (<2024-01-01)` after `60`-bar warmup.
- **Signal & Exits:** Momentum (`|z_t| > 2.0` -> enter next bar open), `SL = 2.0 ATR14`, `Trail = 2.0 ATR14`, `MaxHold = 48h` (`48` bars on `H1`, `12` bars on `H4`).
- **Transaction Costs & Swap:** Actual bar spread + `15%` slippage; `XAUUSD` overnight swap (`contract_size=100`, `point=0.01`): Long `-73.56 pts/night` (`-0.7356 px/night`), Short `0.00 pts/night` (`+0.0000 px/night`).
- **Intraday-Only Rule (`Intraday_FlatBeforeRollover`):** No entries at or after `21:00` server time; any open trade is force-closed at `21:00` server time (using M1 bar precision when an `H4` `20:00` bar straddles `21:00`), guaranteeing `n_nights = 0`, `swap = 0`, and zero overnight rollover/gap exposure.
- **Chronological Splits:** `IS (<2024-01-01)`, `VALID (2024-01-01..2025-06-30)`, `HOLDOUT (>=2025-07-01)`.

## 2. Kalman Calibration Summary (IS-Only)
| TF | Bars | Q* | R* | LL (IS) | std(z) IS / VAL / HOLD |
|---|---:|---|---|---:|---|
| H1 | 29478 | `1e-08` | `1e-06` | 64242.9 | 0.83 / 0.86 / 0.90 |
| H4 | 7732 | `1e-07` | `1e-06` | 14948.5 | 0.69 / 0.72 / 0.79 |

## 3. H1 Decomposition: Net (With Swap) vs Gross (0 Swap)
| Variant | Cost Mode | IS N | IS WR% | IS PF | IS ExpR | IS DD | IS t (p) | VAL N | VAL WR% | VAL PF | VAL ExpR | VAL DD | VAL t (p) | HOLD N | HOLD WR% | HOLD PF | HOLD ExpR | HOLD DD | HOLD t (p) |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|
| Both_Overnight | Net | 261 | 36.4% | 0.80 | -0.082 | 34.3 | -1.31 (0.191) | 161 | 37.9% | 1.17 | +0.067 | 16.2 | +0.76 (0.450) | 170 | 35.3% | 1.00 | +0.002 | 12.2 | +0.02 (0.983) |
| Both_Overnight | Gross_0Swap | 261 | 37.2% | 0.86 | -0.059 | 31.0 | -0.94 (0.350) | 161 | 37.9% | 1.22 | +0.083 | 15.4 | +0.92 (0.358) | 170 | 35.3% | 1.02 | +0.010 | 12.0 | +0.12 (0.902) |
| Long_Only | Net | 148 | 33.1% | 0.68 | -0.150 | 30.2 | -1.74 (0.084) | 79 | 40.5% | 1.51 | +0.176 | 8.3 | +1.32 (0.191) | 82 | 41.5% | 1.50 | +0.174 | 5.3 | +1.37 (0.176) |
| Long_Only | Gross_0Swap | 148 | 35.1% | 0.75 | -0.110 | 27.2 | -1.25 (0.212) | 79 | 40.5% | 1.62 | +0.208 | 7.8 | +1.52 (0.131) | 82 | 41.5% | 1.56 | +0.190 | 5.2 | +1.49 (0.141) |
| Short_Only | Net | 116 | 39.7% | 1.07 | +0.027 | 9.3 | +0.25 (0.802) | 84 | 34.5% | 0.94 | -0.025 | 13.0 | -0.21 (0.833) | 90 | 28.9% | 0.64 | -0.159 | 19.7 | -1.75 (0.084) |
| Short_Only | Gross_0Swap | 116 | 39.7% | 1.07 | +0.027 | 9.3 | +0.25 (0.802) | 84 | 34.5% | 0.94 | -0.025 | 13.0 | -0.21 (0.833) | 90 | 28.9% | 0.64 | -0.159 | 19.7 | -1.75 (0.084) |
| Intraday_FlatBeforeRollover | Net | 258 | 40.7% | 0.98 | -0.007 | 21.9 | -0.12 (0.907) | 160 | 40.6% | 1.04 | +0.012 | 14.6 | +0.16 (0.873) | 168 | 38.7% | 0.96 | -0.013 | 8.3 | -0.20 (0.843) |
| Intraday_FlatBeforeRollover | Gross_0Swap | 258 | 40.7% | 0.98 | -0.007 | 21.9 | -0.12 (0.907) | 160 | 40.6% | 1.04 | +0.012 | 14.6 | +0.16 (0.873) | 168 | 38.7% | 0.96 | -0.013 | 8.3 | -0.20 (0.843) |

## 3. H4 Decomposition: Net (With Swap) vs Gross (0 Swap)
| Variant | Cost Mode | IS N | IS WR% | IS PF | IS ExpR | IS DD | IS t (p) | VAL N | VAL WR% | VAL PF | VAL ExpR | VAL DD | VAL t (p) | HOLD N | HOLD WR% | HOLD PF | HOLD ExpR | HOLD DD | HOLD t (p) |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|
| Both_Overnight | Net | 42 | 35.7% | 1.17 | +0.060 | 4.6 | +0.36 (0.723) | 35 | 34.3% | 1.01 | +0.003 | 6.2 | +0.02 (0.984) | 38 | 50.0% | 1.95 | +0.243 | 3.4 | +1.41 (0.167) |
| Both_Overnight | Gross_0Swap | 42 | 38.1% | 1.26 | +0.088 | 4.5 | +0.52 (0.608) | 35 | 34.3% | 1.08 | +0.032 | 5.6 | +0.19 (0.850) | 38 | 50.0% | 2.00 | +0.254 | 3.4 | +1.46 (0.153) |
| Long_Only | Net | 21 | 38.1% | 0.84 | -0.060 | 3.8 | -0.29 (0.778) | 19 | 36.8% | 1.20 | +0.077 | 3.8 | +0.33 (0.744) | 19 | 47.4% | 2.17 | +0.264 | 2.2 | +1.13 (0.274) |
| Long_Only | Gross_0Swap | 21 | 42.9% | 0.99 | -0.004 | 3.2 | -0.02 (0.985) | 19 | 36.8% | 1.37 | +0.130 | 3.5 | +0.55 (0.590) | 19 | 47.4% | 2.28 | +0.285 | 2.2 | +1.20 (0.246) |
| Short_Only | Net | 22 | 31.8% | 1.41 | +0.142 | 2.6 | +0.55 (0.591) | 16 | 31.2% | 0.81 | -0.085 | 4.7 | -0.35 (0.730) | 19 | 52.6% | 1.78 | +0.222 | 2.3 | +0.86 (0.403) |
| Short_Only | Gross_0Swap | 22 | 31.8% | 1.41 | +0.142 | 2.6 | +0.55 (0.591) | 16 | 31.2% | 0.81 | -0.085 | 4.7 | -0.35 (0.730) | 19 | 52.6% | 1.78 | +0.222 | 2.3 | +0.86 (0.403) |
| Intraday_FlatBeforeRollover | Net | 45 | 40.0% | 0.62 | -0.075 | 4.5 | -1.12 (0.269) | 36 | 44.4% | 0.62 | -0.079 | 5.0 | -1.02 (0.313) | 41 | 51.2% | 1.51 | +0.066 | 1.9 | +0.70 (0.488) |
| Intraday_FlatBeforeRollover | Gross_0Swap | 45 | 40.0% | 0.62 | -0.075 | 4.5 | -1.12 (0.269) | 36 | 44.4% | 0.62 | -0.079 | 5.0 | -1.02 (0.313) | 41 | 51.2% | 1.51 | +0.066 | 1.9 | +0.70 (0.488) |

## 4. Exact Overnight Swap Drag Quantification (`-73.56 pts/night` Long / `0.0` Short)
| TF | Variant | IS Swap Drag (R) | VAL Swap Drag (R) | HOLD Swap Drag (R) | Total Swap Drag (R) | Avg Nights Held (All) | % Overnight Trades (All) | Net vs Gross ExpR Diff (IS / VAL / HOLD) |
|---|---|---:|---:|---:|---:|---:|---:|---|
| H1 | Both_Overnight | -6.04 | -2.54 | -1.37 | -9.95 | 0.62 | 40.0% | -0.023 / -0.016 / -0.008 |
| H1 | Long_Only | -5.99 | -2.54 | -1.39 | -9.92 | 0.62 | 39.5% | -0.040 / -0.032 / -0.017 |
| H1 | Short_Only | +0.00 | +0.00 | +0.00 | +0.00 | 0.62 | 40.3% | +0.000 / +0.000 / +0.000 |
| H1 | Intraday_FlatBeforeRollover | +0.00 | +0.00 | +0.00 | +0.00 | 0.00 | 0.0% | +0.000 / +0.000 / +0.000 |
| H4 | Both_Overnight | -1.17 | -1.01 | -0.40 | -2.57 | 1.80 | 83.5% | -0.028 / -0.029 / -0.011 |
| H4 | Long_Only | -1.17 | -1.01 | -0.40 | -2.57 | 1.73 | 76.3% | -0.056 / -0.053 / -0.021 |
| H4 | Short_Only | +0.00 | +0.00 | +0.00 | +0.00 | 1.91 | 91.2% | +0.000 / +0.000 / +0.000 |
| H4 | Intraday_FlatBeforeRollover | +0.00 | +0.00 | +0.00 | +0.00 | 0.00 | 0.0% | +0.000 / +0.000 / +0.000 |

## 5. Diagnosis
1. **Exact Swap Drag (`-0.7356 px/night` Long, `0.0` Short):** On `H4 Both_Overnight`, overnight swap costs `-2.57R` total (`IS -1.17R`, `VAL -1.01R`, `HOLD -0.40R`), reducing `Both_Overnight` ExpR from `+0.088 / +0.032 / +0.254` (Gross) to `+0.060 / +0.003 / +0.243` (Net). On `H4 Long_Only`, swap removes `-2.57R` (`Gross ExpR -0.004 / +0.130 / +0.285` -> `Net ExpR -0.060 / +0.077 / +0.264`).
2. **Directional Asymmetry (`Long_Only` vs `Short_Only`):** On `H4`, `Long_Only (Net)` achieves `IS -0.060 (PF 0.84)`, `VAL +0.077 (PF 1.20)`, `HOLD +0.264 (PF 2.17, t=+1.13, p=0.274)`, whereas `Short_Only` yields `IS +0.142`, `VAL -0.085`, `HOLD +0.222 (t=+0.86, p=0.403)`. On `H1`, `Long_Only (Net)` yields `IS -0.150`, `VAL +0.176`, `HOLD +0.174` (vs Gross `-0.110 / +0.208 / +0.190`), while `Short_Only` yields `IS +0.027`, `VAL -0.025`, `HOLD -0.159`.
3. **Intraday-Only (`Intraday_FlatBeforeRollover`):** Force-closing at `21:00` server time eliminates `100%` of overnight swap (`0.00R`) and rollover gap exposure, but truncates multi-bar momentum trends: `H4 Intraday_FlatBeforeRollover` yields `IS -0.075 (PF 0.62, N=45)`, `VAL -0.079 (PF 0.62, N=36)`, `HOLD +0.066 (PF 1.51, N=41, p=0.488)`; `H1 Intraday_FlatBeforeRollover` yields `IS -0.007`, `VAL +0.012`, `HOLD -0.013` (vs `H1 Both_Overnight Net` `-0.082 / +0.067 / +0.002`).

## 6. Next Methodology / Hypothesis
- **Hypothesis:** Because `XAUUSD` Long carries `-73.56 pts/night` (`-0.7356 px/night`) while `Short` carries `0.0` swap, and `Intraday_FlatBeforeRollover` cuts off multi-day `H4` trend winners prematurely, a **Swap-Aware Asymmetric Hold/Exit** rule—where `Short` trades are allowed full `48h` overnight trailing (`0` swap), while `Long` trades are flattened before `21:00` only if unrealized PnL is below `+0.5R` (free-roll / house-money overnight filter)—will preserve multi-day Long winners while eliminating swap drag on marginal Long holds.
- **Validation Plan:** Test this asymmetric overnight-gate (`Long` overnight only if `unrealized_r >= threshold` at `21:00` server time, `Short` unconstrained) strictly out-of-sample across `IS / VALID / HOLDOUT` with `N`, `PF`, `ExpR`, `t-stat`, and `p-value`.
