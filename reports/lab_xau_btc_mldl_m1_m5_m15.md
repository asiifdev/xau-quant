# XAUUSD & BTCUSD (M1 / M5 / M15) ML + Deep Learning Lab Report

- **Device**: `mps` | **Runtime**: `1957.2s`
- **Symbols**: `XAUUSD`, `BTCUSD` (`#BTCUSD`)
- **Timeframes**: `M1` (`MaxHold=24`), `M5` (`MaxHold=18`), `M15` (`MaxHold=16`)
- **Triple-Barrier**: `SL = 1.5 * ATR14`, `TP = 3.0 * ATR14` (conservative SL-first, entry `open[t+1]`, net spread + 15% slippage)
- **Strict Splits**: `IS_TRAIN (< 2023-07-01)` | `IS_VAL (2023-07..2023-12)` | `VALID (2024-01..2025-06)` | `HOLDOUT (>= 2025-07)`
- **Models**: `LightGBM`, `XGBoost`, `GBDT_Ens`, `DL_TCN_BiGRU` (Multi-Scale TCN + 2L BiGRU + Attention, `seq_len=48`), `Hybrid_DL_GBDT`

## 1. Out-of-Sample AUC Summary

| Symbol | TF | Dir | Model | N_Train | N_VALID | N_HOLDOUT | VAL AUC | HO AUC |
|---|---|---|---:|---:|---:|---:|---:|---:|
| XAUUSD | M15 | Long | LightGBM | 31,027 | 32,302 | 30,379 | 0.5457 | 0.5442 |
| XAUUSD | M15 | Long | XGBoost | 31,027 | 32,302 | 30,379 | 0.5478 | 0.5376 |
| XAUUSD | M15 | Long | GBDT_Ens | 31,027 | 32,302 | 30,379 | 0.5481 | 0.5438 |
| XAUUSD | M15 | Long | DL_TCN_BiGRU | 31,027 | 32,302 | 30,379 | 0.5151 | 0.5033 |
| XAUUSD | M15 | Long | Hybrid_DL_GBDT | 31,027 | 32,302 | 30,379 | 0.5183 | 0.5065 |
| XAUUSD | M15 | Short | LightGBM | 31,027 | 32,302 | 30,379 | 0.5130 | 0.5158 |
| XAUUSD | M15 | Short | XGBoost | 31,027 | 32,302 | 30,379 | 0.5135 | 0.5177 |
| XAUUSD | M15 | Short | GBDT_Ens | 31,027 | 32,302 | 30,379 | 0.5137 | 0.5172 |
| XAUUSD | M15 | Short | DL_TCN_BiGRU | 31,027 | 32,302 | 30,379 | 0.5128 | 0.5185 |
| XAUUSD | M15 | Short | Hybrid_DL_GBDT | 31,027 | 32,302 | 30,379 | 0.5143 | 0.5187 |
| BTCUSD | M15 | Long | LightGBM | 40,766 | 34,347 | 33,985 | 0.5427 | 0.5484 |
| BTCUSD | M15 | Long | XGBoost | 40,766 | 34,347 | 33,985 | 0.5419 | 0.5478 |
| BTCUSD | M15 | Long | GBDT_Ens | 40,766 | 34,347 | 33,985 | 0.5436 | 0.5494 |
| BTCUSD | M15 | Long | DL_TCN_BiGRU | 40,766 | 34,347 | 33,985 | 0.5363 | 0.5308 |
| BTCUSD | M15 | Long | Hybrid_DL_GBDT | 40,766 | 34,347 | 33,985 | 0.5418 | 0.5388 |
| BTCUSD | M15 | Short | LightGBM | 40,766 | 34,347 | 33,985 | 0.5355 | 0.5064 |
| BTCUSD | M15 | Short | XGBoost | 40,766 | 34,347 | 33,985 | 0.5365 | 0.5080 |
| BTCUSD | M15 | Short | GBDT_Ens | 40,766 | 34,347 | 33,985 | 0.5366 | 0.5070 |
| BTCUSD | M15 | Short | DL_TCN_BiGRU | 40,766 | 34,347 | 33,985 | 0.5321 | 0.5142 |
| BTCUSD | M15 | Short | Hybrid_DL_GBDT | 40,766 | 34,347 | 33,985 | 0.5380 | 0.5135 |
| XAUUSD | M5 | Long | LightGBM | 92,252 | 96,817 | 91,350 | 0.5302 | 0.5183 |
| XAUUSD | M5 | Long | XGBoost | 92,252 | 96,817 | 91,350 | 0.5303 | 0.5154 |
| XAUUSD | M5 | Long | GBDT_Ens | 92,252 | 96,817 | 91,350 | 0.5307 | 0.5168 |
| XAUUSD | M5 | Long | DL_TCN_BiGRU | 92,252 | 96,817 | 91,350 | 0.5257 | 0.5115 |
| XAUUSD | M5 | Long | Hybrid_DL_GBDT | 92,252 | 96,817 | 91,350 | 0.5299 | 0.5154 |
| XAUUSD | M5 | Short | LightGBM | 92,252 | 96,817 | 91,350 | 0.5191 | 0.5074 |
| XAUUSD | M5 | Short | XGBoost | 92,252 | 96,817 | 91,350 | 0.5187 | 0.5102 |
| XAUUSD | M5 | Short | GBDT_Ens | 92,252 | 96,817 | 91,350 | 0.5191 | 0.5087 |
| XAUUSD | M5 | Short | DL_TCN_BiGRU | 92,252 | 96,817 | 91,350 | 0.5212 | 0.5169 |
| XAUUSD | M5 | Short | Hybrid_DL_GBDT | 92,252 | 96,817 | 91,350 | 0.5224 | 0.5151 |
| BTCUSD | M5 | Long | LightGBM | 118,411 | 96,249 | 97,657 | 0.5160 | 0.5268 |
| BTCUSD | M5 | Long | XGBoost | 118,411 | 96,249 | 97,657 | 0.5114 | 0.5259 |
| BTCUSD | M5 | Long | GBDT_Ens | 118,411 | 96,249 | 97,657 | 0.5140 | 0.5269 |
| BTCUSD | M5 | Long | DL_TCN_BiGRU | 118,411 | 96,249 | 97,657 | 0.5150 | 0.5264 |
| BTCUSD | M5 | Long | Hybrid_DL_GBDT | 118,411 | 96,249 | 97,657 | 0.5168 | 0.5283 |
| BTCUSD | M5 | Short | LightGBM | 118,411 | 96,249 | 97,657 | 0.5249 | 0.5074 |
| BTCUSD | M5 | Short | XGBoost | 118,411 | 96,249 | 97,657 | 0.5257 | 0.5083 |
| BTCUSD | M5 | Short | GBDT_Ens | 118,411 | 96,249 | 97,657 | 0.5260 | 0.5081 |
| BTCUSD | M5 | Short | DL_TCN_BiGRU | 118,411 | 96,249 | 97,657 | 0.5299 | 0.5126 |
| BTCUSD | M5 | Short | Hybrid_DL_GBDT | 118,411 | 96,249 | 97,657 | 0.5327 | 0.5131 |
| XAUUSD | M1 | Long | LightGBM | 120,000 | 483,782 | 456,879 | 0.5050 | 0.5078 |
| XAUUSD | M1 | Long | XGBoost | 120,000 | 483,782 | 456,879 | 0.5023 | 0.5070 |
| XAUUSD | M1 | Long | GBDT_Ens | 120,000 | 483,782 | 456,879 | 0.5046 | 0.5080 |
| XAUUSD | M1 | Long | DL_TCN_BiGRU | 120,000 | 483,782 | 456,879 | 0.5060 | 0.5046 |
| XAUUSD | M1 | Long | Hybrid_DL_GBDT | 120,000 | 483,782 | 456,879 | 0.5063 | 0.5059 |
| XAUUSD | M1 | Short | LightGBM | 120,000 | 483,782 | 456,879 | 0.5128 | 0.5070 |
| XAUUSD | M1 | Short | XGBoost | 120,000 | 483,782 | 456,879 | 0.5126 | 0.5069 |
| XAUUSD | M1 | Short | GBDT_Ens | 120,000 | 483,782 | 456,879 | 0.5132 | 0.5072 |
| XAUUSD | M1 | Short | DL_TCN_BiGRU | 120,000 | 483,782 | 456,879 | 0.5041 | 0.5047 |
| XAUUSD | M1 | Short | Hybrid_DL_GBDT | 120,000 | 483,782 | 456,879 | 0.5073 | 0.5063 |
| BTCUSD | M1 | Long | LightGBM | 120,000 | 461,310 | 479,871 | 0.5121 | 0.5005 |
| BTCUSD | M1 | Long | XGBoost | 120,000 | 461,310 | 479,871 | 0.5115 | 0.5005 |
| BTCUSD | M1 | Long | GBDT_Ens | 120,000 | 461,310 | 479,871 | 0.5120 | 0.5005 |
| BTCUSD | M1 | Long | DL_TCN_BiGRU | 120,000 | 461,310 | 479,871 | 0.5198 | 0.5119 |
| BTCUSD | M1 | Long | Hybrid_DL_GBDT | 120,000 | 461,310 | 479,871 | 0.5205 | 0.5104 |
| BTCUSD | M1 | Short | LightGBM | 120,000 | 461,310 | 479,871 | 0.5094 | 0.5097 |
| BTCUSD | M1 | Short | XGBoost | 120,000 | 461,310 | 479,871 | 0.5033 | 0.5108 |
| BTCUSD | M1 | Short | GBDT_Ens | 120,000 | 461,310 | 479,871 | 0.5051 | 0.5110 |
| BTCUSD | M1 | Short | DL_TCN_BiGRU | 120,000 | 461,310 | 479,871 | 0.4993 | 0.4979 |
| BTCUSD | M1 | Short | Hybrid_DL_GBDT | 120,000 | 461,310 | 479,871 | 0.5002 | 0.5007 |

## 2. BH-FDR Survivors (`VALID N >= 50`, `q < 0.10`, `VAL ExpR > 0`)

- **Total Eligible Configs**: `160`
- **BH-FDR Survivors (`q < 0.10`)**: `0`
- **Survivors Positive in HOLDOUT**: `0`

| Symbol | TF | Dir | Model | Thr | q_VAL | VAL (N / WR / PF / ExpR / t) | HOLDOUT (N / WR / PF / ExpR / t / DD_R) |
|---|---|---|---|---:|---:|---|---|
| *None* | - | - | - | - | - | - | - |

## 3. Top 15 Configs by VALID t-stat (`N >= 50`)

| Symbol | TF | Dir | Model | Thr | q_VAL | VAL (N / WR / PF / ExpR / t) | HOLDOUT (N / WR / PF / ExpR / t / DD_R) |
|---|---|---|---|---:|---:|---|---|
| BTCUSD | M15 | Long | LightGBM | 0.50 | 0.1334 | 239 / 53.6% / 1.31 / +0.132R / +1.82 | 273 / 41.8% / 0.72 / -0.149R / -2.34 / 42.3R |
| XAUUSD | M5 | Long | Hybrid_DL_GBDT | 0.55 | 0.2482 | 515 / 49.5% / 1.16 / +0.075R / +1.49 | 784 / 38.6% / 0.80 / -0.118R / -2.87 / 105.9R |
| XAUUSD | M15 | Long | Hybrid_DL_GBDT | 0.65 | 0.3540 | 356 / 50.6% / 1.16 / +0.074R / +1.24 | 774 / 41.3% / 0.89 / -0.057R / -1.41 / 50.4R |
| XAUUSD | M5 | Long | LightGBM | 0.45 | 0.4080 | 442 / 47.7% / 1.13 / +0.061R / +1.14 | 753 / 40.2% / 0.82 / -0.099R / -2.44 / 104.0R |
| BTCUSD | M15 | Short | DL_TCN_BiGRU | 0.65 | 0.4278 | 693 / 44.3% / 1.10 / +0.049R / +1.09 | 174 / 37.4% / 0.60 / -0.283R / -3.10 / 58.1R |
| BTCUSD | M5 | Short | Hybrid_DL_GBDT | 0.60 | 0.4434 | 277 / 45.1% / 1.16 / +0.074R / +1.04 | 25 / 20.0% / 0.37 / -0.528R / -2.40 / 13.2R |
| XAUUSD | M5 | Long | GBDT_Ens | 0.50 | 0.5051 | 148 / 51.4% / 1.19 / +0.083R / +0.93 | 336 / 42.9% / 0.83 / -0.084R / -1.44 / 41.7R |
| XAUUSD | M5 | Long | XGBoost | 0.50 | 0.5051 | 315 / 46.7% / 1.12 / +0.059R / +0.92 | 715 / 41.5% / 0.89 / -0.058R / -1.38 / 62.1R |
| XAUUSD | M15 | Long | Hybrid_DL_GBDT | 0.60 | 0.5242 | 742 / 46.6% / 1.08 / +0.038R / +0.88 | 1261 / 40.0% / 0.87 / -0.072R / -2.19 / 92.6R |
| BTCUSD | M5 | Short | XGBoost | 0.55 | 0.5522 | 201 / 45.3% / 1.14 / +0.070R / +0.84 | 14 / 42.9% / 0.90 / -0.062R / -0.17 / 3.4R |
| XAUUSD | M15 | Long | Hybrid_DL_GBDT | 0.50 | 0.5575 | 1472 / 44.1% / 1.05 / +0.026R / +0.82 | 2006 / 38.9% / 0.89 / -0.061R / -2.25 / 158.9R |
| XAUUSD | M5 | Long | XGBoost | 0.55 | 0.5601 | 83 / 48.2% / 1.23 / +0.104R / +0.82 | 227 / 42.3% / 0.85 / -0.074R / -1.07 / 25.0R |
| BTCUSD | M15 | Long | DL_TCN_BiGRU | 0.65 | 0.5630 | 130 / 50.0% / 1.17 / +0.082R / +0.81 | 318 / 44.3% / 0.85 / -0.076R / -1.24 / 29.5R |
| XAUUSD | M15 | Long | DL_TCN_BiGRU | 0.65 | 0.5901 | 1364 / 43.9% / 1.05 / +0.025R / +0.76 | 1893 / 38.2% / 0.88 / -0.072R / -2.59 / 150.1R |
| BTCUSD | M15 | Long | DL_TCN_BiGRU | 0.55 | 0.5901 | 666 / 47.7% / 1.07 / +0.034R / +0.76 | 1137 / 40.0% / 0.72 / -0.171R / -5.04 / 204.4R |
