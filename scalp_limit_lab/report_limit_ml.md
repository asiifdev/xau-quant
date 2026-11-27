# M5 Aggressive Limit-Order Scalp ML Report

## 1. Experiment Design (Zero-Lookahead)

- **Pairs**: `XAUUSD`, `EURUSD`, `USDJPY`, `GER40`, `USA100` (M1 resampled to M5).
- **Active Hours & SpreadGate**: `09:00..21:00` server time; `entry_spread <= 1.25 * rolling_20d_med_spread_shifted_1 + 1e-9`.
- **Splits**: `IS (< 2024-01-01)`, `VALID (2024-01-01 .. 2025-06-30)`, `HOLDOUT (>= 2025-07-01)`.
- **Limit Execution & Triple-Barrier**: `Long` = `open[t+1] - 0.25 * ATR14[t]`, `Short` = `open[t+1] + 0.25 * ATR14[t]`, valid `[t+1, t+2]`; upon fill: `SL = 1.2 * ATR14[t]`, `TP = 1.2 * ATR14[t]`, `MaxHold = 6` M5 bars (30 min), conservative SL-first, non-overlapping.
- **Models & Features**: Separate Long & Short `HistGradientBoostingClassifier` (`HGB`) and `LogisticRegression` (`LogReg`) trained on `IS` filled orders using 13 causal features (`ret_1, ret_3, ret_6, body_atr, upper_wick_atr, lower_wick_atr, ema9_21_diff_atr, rsi5, zscore20, atr_ratio_6_24, spread_ratio, hour_sin, hour_cos`).
- **VALID Calibration & BH-FDR**: Thresholds `[0.52, 0.55, 0.58, 0.62]` with `N_filled >= 100`, cost tiers `Net_Limit_Tight` (`0.10 * spread_px`) and `Net_Limit_CFD` (`0.25 * spread_px`), BH-FDR (`q < 0.10`).

## 2. Classification Quality (Filled Orders AUC)

| Symbol | Dir | Model | N_IS_Fill | IS Base WR | IS AUC | N_VAL_Fill | VAL AUC | N_HO_Fill | HO AUC |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| XAUUSD | Long | HGB | 53448 | 48.1% | 0.5836 | 41565 | 0.5019 | 39108 | 0.5130 |
| XAUUSD | Long | LogReg | 53448 | 48.1% | 0.5092 | 41565 | 0.5018 | 39108 | 0.5027 |
| XAUUSD | Short | HGB | 53378 | 48.6% | 0.5469 | 41836 | 0.4949 | 38938 | 0.4980 |
| XAUUSD | Short | LogReg | 53378 | 48.6% | 0.5094 | 41836 | 0.5064 | 38938 | 0.5083 |
| EURUSD | Long | HGB | 57997 | 47.7% | 0.5468 | 41744 | 0.5096 | 39897 | 0.5082 |
| EURUSD | Long | LogReg | 57997 | 47.7% | 0.5122 | 41744 | 0.5030 | 39897 | 0.5106 |
| EURUSD | Short | HGB | 57840 | 48.4% | 0.5661 | 41621 | 0.5121 | 39035 | 0.5117 |
| EURUSD | Short | LogReg | 57840 | 48.4% | 0.5121 | 41621 | 0.5136 | 39035 | 0.5080 |
| USDJPY | Long | HGB | 56749 | 48.8% | 0.5630 | 40216 | 0.5108 | 36850 | 0.5175 |
| USDJPY | Long | LogReg | 56749 | 48.8% | 0.5153 | 40216 | 0.5068 | 36850 | 0.5150 |
| USDJPY | Short | HGB | 57663 | 47.1% | 0.5815 | 41122 | 0.5093 | 37428 | 0.5055 |
| USDJPY | Short | LogReg | 57663 | 47.1% | 0.5131 | 41122 | 0.5062 | 37428 | 0.5032 |
| GER40 | Long | HGB | 56097 | 49.4% | 0.5598 | 38838 | 0.5090 | 38715 | 0.5088 |
| GER40 | Long | LogReg | 56097 | 49.4% | 0.5123 | 38838 | 0.5035 | 38715 | 0.5032 |
| GER40 | Short | HGB | 56882 | 47.7% | 0.5471 | 39876 | 0.5001 | 38720 | 0.5112 |
| GER40 | Short | LogReg | 56882 | 47.7% | 0.5136 | 39876 | 0.5025 | 38720 | 0.5095 |
| USA100 | Long | HGB | 58474 | 48.9% | 0.5525 | 41025 | 0.5181 | 39536 | 0.5108 |
| USA100 | Long | LogReg | 58474 | 48.9% | 0.5218 | 41025 | 0.5065 | 39536 | 0.5062 |
| USA100 | Short | HGB | 58496 | 47.6% | 0.5299 | 41305 | 0.5024 | 39731 | 0.5065 |
| USA100 | Short | LogReg | 58496 | 47.6% | 0.5137 | 41305 | 0.5011 | 39731 | 0.5013 |

## 3. VALID BH-FDR Summary (`N_filled >= 100`, `q < 0.10`)

| Tier | Total Tested | Eligible (N>=100) | VALID Pos ExpR | BH-FDR Pass (q<0.10) | HOLDOUT Pos ExpR (of Pass) |
|---|---:|---:|---:|---:|---:|
| `Net_Limit_Tight` | 80 | 13 | 4 | 0 | 0 |
| `Net_Limit_CFD` | 80 | 13 | 2 | 0 | 0 |

## 4. `Net_Limit_Tight` Results

No `(symbol, direction, model, threshold)` passed BH-FDR (`q < 0.10`) with `N_filled >= 100` on `VALID`.

### Top 10 VALID Candidates (`Net_Limit_Tight`, `N_filled >= 100`)

| Symbol | Dir | Model | Thr | VAL N | VAL Fill | VAL WR | VAL PF | VAL ExpR | VAL t | VAL p | BH q |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| XAUUSD | Long | HGB | 0.55 | 235 | 75.6% | 54.0% | 1.10 | +0.0389 | +0.67 | 0.5030 | 0.9547 |
| USDJPY | Long | HGB | 0.52 | 1183 | 71.6% | 51.3% | 1.04 | +0.0140 | +0.56 | 0.5750 | 0.9547 |
| GER40 | Long | LogReg | 0.52 | 170 | 68.3% | 51.2% | 1.06 | +0.0249 | +0.35 | 0.7248 | 0.9547 |
| EURUSD | Long | HGB | 0.52 | 304 | 72.7% | 52.0% | 1.04 | +0.0156 | +0.29 | 0.7687 | 0.9547 |
| GER40 | Long | HGB | 0.52 | 1046 | 71.0% | 51.5% | 0.99 | -0.0035 | -0.13 | 0.8966 | 0.9547 |
| EURUSD | Short | HGB | 0.52 | 286 | 70.3% | 50.7% | 0.97 | -0.0150 | -0.28 | 0.7817 | 0.9547 |
| USA100 | Long | HGB | 0.52 | 1036 | 75.9% | 49.9% | 0.98 | -0.0086 | -0.31 | 0.7529 | 0.9547 |
| USA100 | Long | LogReg | 0.52 | 676 | 69.1% | 50.3% | 0.96 | -0.0191 | -0.56 | 0.5784 | 0.9547 |
| USDJPY | Long | LogReg | 0.52 | 344 | 76.3% | 50.0% | 0.92 | -0.0342 | -0.70 | 0.4841 | 0.9547 |
| GER40 | Short | HGB | 0.52 | 190 | 72.0% | 47.9% | 0.89 | -0.0477 | -0.75 | 0.4543 | 0.9547 |

## 4. `Net_Limit_CFD` Results

No `(symbol, direction, model, threshold)` passed BH-FDR (`q < 0.10`) with `N_filled >= 100` on `VALID`.

### Top 10 VALID Candidates (`Net_Limit_CFD`, `N_filled >= 100`)

| Symbol | Dir | Model | Thr | VAL N | VAL Fill | VAL WR | VAL PF | VAL ExpR | VAL t | VAL p | BH q |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| XAUUSD | Long | HGB | 0.55 | 235 | 75.6% | 54.0% | 1.06 | +0.0256 | +0.44 | 0.6592 | 0.9899 |
| GER40 | Long | LogReg | 0.52 | 170 | 68.3% | 51.2% | 1.04 | +0.0153 | +0.22 | 0.8287 | 0.9899 |
| EURUSD | Long | HGB | 0.52 | 304 | 72.7% | 51.6% | 0.95 | -0.0232 | -0.44 | 0.6629 | 0.9899 |
| GER40 | Long | HGB | 0.52 | 1046 | 71.0% | 51.2% | 0.97 | -0.0138 | -0.51 | 0.6111 | 0.9899 |
| USA100 | Long | HGB | 0.52 | 1036 | 75.9% | 49.9% | 0.96 | -0.0169 | -0.62 | 0.5367 | 0.9899 |
| USDJPY | Long | HGB | 0.52 | 1183 | 71.6% | 50.5% | 0.95 | -0.0192 | -0.77 | 0.4433 | 0.9899 |
| USA100 | Long | LogReg | 0.52 | 676 | 69.1% | 50.1% | 0.94 | -0.0268 | -0.78 | 0.4364 | 0.9899 |
| GER40 | Short | HGB | 0.52 | 190 | 72.0% | 47.9% | 0.87 | -0.0546 | -0.86 | 0.3917 | 0.9899 |
| EURUSD | Short | HGB | 0.52 | 286 | 70.3% | 50.3% | 0.88 | -0.0567 | -1.04 | 0.2974 | 0.9899 |
| USDJPY | Long | LogReg | 0.52 | 344 | 76.3% | 49.4% | 0.85 | -0.0672 | -1.37 | 0.1709 | 0.9899 |

## 5. Diagnosis & Next Methodology

- **Out-of-Sample Discriminative Power**: Mean VALID AUC = `0.5060`, Mean HOLDOUT AUC = `0.5080` across the 20 `(symbol, direction, model)` classifiers.
- **BH-FDR Survivors**: `Net_Limit_Tight` = `0` passing configs; `Net_Limit_CFD` = `0` passing configs.
- **Diagnosis**: M5 OHLCV bar-level microstructure features alone cannot overcome the adverse-selection penalty inherent in passive limit fills (`open[t+1] - 0.25*ATR14`) combined with symmetric `1.2*ATR` barriers and spread costs. When price pulls back to fill the limit order, it disproportionately fills on bars continuing against the trade rather than mean-reverting.
- **Next Methodology**: (1) Test **asymmetric / volatility-conditioned limit offsets** (e.g., `0.50*ATR` only after extreme M1 exhaustion spikes or session-open liquidity sweeps) instead of unconditional every-bar limit placement; (2) Move to **M1 / tick-level order-flow imbalance** (tick volume burst, spread compression velocity) rather than M5 OHLCV aggregates; or (3) Focus on **higher timeframe (M15/H1) directional/session structures** where signal-to-spread ratio is 3x-5x larger than M5 scalping.
