# XAUUSD & BTCUSD M15 Walk-Forward + Calibrated ML/DL Report

- **Device**: `mps` | **Runtime**: `2001.3s`
- **Protocol**: 11 quarterly walk-forward folds (`2024-01 .. 2026-11`), `24m` train + `3m` `IS_VAL` (early stop + Isotonic calibration + causal quantile thresholds)
- **Features**: 35+ M15 microstructure & cross-asset + 5 causal `H1`/`H4` HTF trend/channel features
- **Triple-Barrier**: `SL = 1.5 * ATR14`, `TP = 3.0 * ATR14`, `MaxHold = 16` M15 bars (4h), net spread + 15% slippage

## 1. Walk-Forward OOS AUC Summary

| Symbol | Dir | Model | N_VALID_WF | N_HOLDOUT_WF | WF VALID AUC | WF HOLDOUT AUC |
|---|---|---|---:|---:|---:|---:|
| XAUUSD | Long | LightGBM | 32,302 | 30,379 | 0.5405 | 0.5458 |
| XAUUSD | Long | XGBoost | 32,302 | 30,379 | 0.5364 | 0.5421 |
| XAUUSD | Long | GBDT_Ens | 32,302 | 30,379 | 0.5404 | 0.5456 |
| XAUUSD | Long | DL_TCN_BiGRU | 32,302 | 30,379 | 0.5233 | 0.5452 |
| XAUUSD | Long | Hybrid_DL_GBDT | 32,302 | 30,379 | 0.5302 | 0.5520 |
| XAUUSD | Short | LightGBM | 32,302 | 30,379 | 0.5195 | 0.5280 |
| XAUUSD | Short | XGBoost | 32,302 | 30,379 | 0.5130 | 0.5214 |
| XAUUSD | Short | GBDT_Ens | 32,302 | 30,379 | 0.5173 | 0.5282 |
| XAUUSD | Short | DL_TCN_BiGRU | 32,302 | 30,379 | 0.5060 | 0.5041 |
| XAUUSD | Short | Hybrid_DL_GBDT | 32,302 | 30,379 | 0.5088 | 0.5105 |
| BTCUSD | Long | LightGBM | 34,347 | 33,985 | 0.5444 | 0.5420 |
| BTCUSD | Long | XGBoost | 34,347 | 33,985 | 0.5475 | 0.5440 |
| BTCUSD | Long | GBDT_Ens | 34,347 | 33,985 | 0.5467 | 0.5442 |
| BTCUSD | Long | DL_TCN_BiGRU | 34,347 | 33,985 | 0.5431 | 0.5301 |
| BTCUSD | Long | Hybrid_DL_GBDT | 34,347 | 33,985 | 0.5487 | 0.5376 |
| BTCUSD | Short | LightGBM | 34,347 | 33,985 | 0.5298 | 0.5144 |
| BTCUSD | Short | XGBoost | 34,347 | 33,985 | 0.5286 | 0.5177 |
| BTCUSD | Short | GBDT_Ens | 34,347 | 33,985 | 0.5314 | 0.5188 |
| BTCUSD | Short | DL_TCN_BiGRU | 34,347 | 33,985 | 0.5199 | 0.5186 |
| BTCUSD | Short | Hybrid_DL_GBDT | 34,347 | 33,985 | 0.5224 | 0.5200 |

## 2. BH-FDR Survivors (`VALID_WF N >= 50`, `q < 0.10`, `VAL ExpR > 0`)

- **Eligible Configs**: `140`
- **BH-FDR Survivors (`q < 0.10`)**: `0`
- **Survivors Positive in HOLDOUT_WF**: `0`

| Symbol | Dir | Model | Rule | q_VAL | VALID_WF (N / WR / PF / ExpR / t) | HOLDOUT_WF (N / WR / PF / ExpR / t / DD_R) |
|---|---|---|---|---:|---|---|
| *None* | - | - | - | - | - | - |

## 3. Top 15 Configs by VALID_WF t-stat (`N >= 50`)

| Symbol | Dir | Model | Rule | q_VAL | VALID_WF (N / WR / PF / ExpR / t) | HOLDOUT_WF (N / WR / PF / ExpR / t / DD_R) |
|---|---|---|---|---:|---|---|
| BTCUSD | Long | DL_TCN_BiGRU | Top_5pct | 0.1506 | 320 / 52.2% / 1.32 / +0.134R / +2.16 | 267 / 41.6% / 0.77 / -0.117R / -1.83 / 33.0R |
| BTCUSD | Long | Hybrid_DL_GBDT | Cal_0.46 | 0.1722 | 1168 / 47.4% / 1.15 / +0.071R / +2.06 | 370 / 38.1% / 0.68 / -0.183R / -3.30 / 71.0R |
| BTCUSD | Long | DL_TCN_BiGRU | Cal_0.46 | 0.3916 | 883 / 47.5% / 1.13 / +0.061R / +1.54 | 324 / 39.5% / 0.66 / -0.197R / -3.35 / 63.8R |
| BTCUSD | Short | DL_TCN_BiGRU | Cal_0.46 | 0.4595 | 425 / 43.8% / 1.17 / +0.084R / +1.44 | 206 / 37.4% / 0.59 / -0.251R / -3.34 / 52.8R |
| BTCUSD | Short | Hybrid_DL_GBDT | Cal_0.46 | 0.4791 | 578 / 43.8% / 1.14 / +0.069R / +1.39 | 299 / 39.1% / 0.71 / -0.166R / -2.61 / 59.6R |
| BTCUSD | Long | DL_TCN_BiGRU | Cal_0.42 | 0.5753 | 1795 / 45.0% / 1.06 / +0.033R / +1.17 | 672 / 42.0% / 0.75 / -0.145R / -3.35 / 105.1R |
| BTCUSD | Long | DL_TCN_BiGRU | Top_9pct | 0.6093 | 577 / 48.7% / 1.11 / +0.053R / +1.12 | 507 / 41.8% / 0.72 / -0.155R / -3.32 / 80.4R |
| BTCUSD | Long | Hybrid_DL_GBDT | Top_5pct | 0.6486 | 308 / 50.3% / 1.13 / +0.060R / +0.97 | 296 / 39.9% / 0.67 / -0.175R / -3.07 / 53.0R |
| XAUUSD | Long | DL_TCN_BiGRU | Top_5pct | 0.6486 | 223 / 49.3% / 1.16 / +0.068R / +0.97 | 245 / 43.3% / 0.96 / -0.021R / -0.30 / 17.6R |
| XAUUSD | Long | Hybrid_DL_GBDT | Top_15pct | 0.6486 | 688 / 46.7% / 1.09 / +0.040R / +0.96 | 735 / 42.6% / 0.87 / -0.064R / -1.60 / 66.7R |
| XAUUSD | Long | LightGBM | Top_9pct | 0.6642 | 651 / 49.0% / 1.08 / +0.038R / +0.91 | 527 / 45.2% / 1.00 / +0.000R / +0.01 / 40.5R |
| XAUUSD | Long | Hybrid_DL_GBDT | Top_19pct | 0.6642 | 879 / 47.0% / 1.07 / +0.034R / +0.91 | 952 / 43.6% / 0.95 / -0.026R / -0.74 / 59.7R |
| BTCUSD | Short | DL_TCN_BiGRU | Cal_0.42 | 0.6760 | 1010 / 42.8% / 1.06 / +0.032R / +0.85 | 851 / 35.5% / 0.63 / -0.252R / -6.21 / 220.9R |
| XAUUSD | Long | Hybrid_DL_GBDT | Top_5pct | 0.6760 | 265 / 50.6% / 1.13 / +0.052R / +0.84 | 248 / 42.7% / 0.81 / -0.089R / -1.39 / 27.3R |
| XAUUSD | Long | DL_TCN_BiGRU | Top_19pct | 0.6760 | 869 / 46.7% / 1.07 / +0.032R / +0.84 | 983 / 40.6% / 0.86 / -0.077R / -2.18 / 89.8R |
