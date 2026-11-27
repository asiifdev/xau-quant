# Next-Candle Prediction Engine Benchmark (`XAUUSD` & `BTCUSD`)

- **Device**: `mps` | **Runtime**: `835.7s`
- **Target**: Next candle direction (`close[t+1] > open[t+1]`)
- **Engine**: `NextCandleEngine` (`LightGBM + XGBoost + PyTorch MultiScaleTCNBiGRU`)
- **Splits**: `IS_TRAIN (< 2023-07)` | `IS_VAL (2023-07..12)` | `VALID (2024-01..2025-06)` | `HOLDOUT (>= 2025-07)`

## 1. Next-Candle AUC & Accuracy (`VALID` vs `HOLDOUT`)

| Symbol | TF | Split | Model | N | AUC | Accuracy |
|---|---|---|---|---:|---:|---:|
| XAUUSD | M15 | VALID | LightGBM | 32,221 | 0.5163 | 50.95% |
| XAUUSD | M15 | VALID | XGBoost | 32,221 | 0.5158 | 51.09% |
| XAUUSD | M15 | VALID | DL_TCN_BiGRU | 32,221 | 0.5191 | 51.24% |
| XAUUSD | M15 | VALID | Ensemble_All | 32,221 | 0.5195 | 51.19% |
| XAUUSD | M15 | HOLDOUT | LightGBM | 30,360 | 0.5168 | 51.28% |
| XAUUSD | M15 | HOLDOUT | XGBoost | 30,360 | 0.5151 | 50.59% |
| XAUUSD | M15 | HOLDOUT | DL_TCN_BiGRU | 30,360 | 0.5124 | 50.82% |
| XAUUSD | M15 | HOLDOUT | Ensemble_All | 30,360 | 0.5159 | 51.10% |
| BTCUSD | M15 | VALID | LightGBM | 34,336 | 0.5439 | 53.07% |
| BTCUSD | M15 | VALID | XGBoost | 34,336 | 0.5435 | 52.87% |
| BTCUSD | M15 | VALID | DL_TCN_BiGRU | 34,336 | 0.5451 | 53.02% |
| BTCUSD | M15 | VALID | Ensemble_All | 34,336 | 0.5457 | 53.09% |
| BTCUSD | M15 | HOLDOUT | LightGBM | 33,999 | 0.5307 | 51.97% |
| BTCUSD | M15 | HOLDOUT | XGBoost | 33,999 | 0.5298 | 52.05% |
| BTCUSD | M15 | HOLDOUT | DL_TCN_BiGRU | 33,999 | 0.5299 | 51.70% |
| BTCUSD | M15 | HOLDOUT | Ensemble_All | 33,999 | 0.5310 | 52.04% |
| XAUUSD | M5 | VALID | LightGBM | 96,419 | 0.5094 | 50.49% |
| XAUUSD | M5 | VALID | XGBoost | 96,419 | 0.5090 | 50.09% |
| XAUUSD | M5 | VALID | DL_TCN_BiGRU | 96,419 | 0.5099 | 50.83% |
| XAUUSD | M5 | VALID | Ensemble_All | 96,419 | 0.5113 | 50.88% |
| XAUUSD | M5 | HOLDOUT | LightGBM | 91,178 | 0.5129 | 50.87% |
| XAUUSD | M5 | HOLDOUT | XGBoost | 91,178 | 0.5082 | 50.66% |
| XAUUSD | M5 | HOLDOUT | DL_TCN_BiGRU | 91,178 | 0.5134 | 50.84% |
| XAUUSD | M5 | HOLDOUT | Ensemble_All | 91,178 | 0.5142 | 50.92% |
| BTCUSD | M5 | VALID | LightGBM | 96,172 | 0.5202 | 51.20% |
| BTCUSD | M5 | VALID | XGBoost | 96,172 | 0.5208 | 51.30% |
| BTCUSD | M5 | VALID | DL_TCN_BiGRU | 96,172 | 0.5211 | 51.31% |
| BTCUSD | M5 | VALID | Ensemble_All | 96,172 | 0.5216 | 51.25% |
| BTCUSD | M5 | HOLDOUT | LightGBM | 97,648 | 0.5207 | 51.36% |
| BTCUSD | M5 | HOLDOUT | XGBoost | 97,648 | 0.5205 | 51.21% |
| BTCUSD | M5 | HOLDOUT | DL_TCN_BiGRU | 97,648 | 0.5200 | 51.24% |
| BTCUSD | M5 | HOLDOUT | Ensemble_All | 97,648 | 0.5212 | 51.39% |
| XAUUSD | M1 | VALID | LightGBM | 478,097 | 0.5056 | 50.15% |
| XAUUSD | M1 | VALID | XGBoost | 478,097 | 0.5054 | 50.11% |
| XAUUSD | M1 | VALID | DL_TCN_BiGRU | 478,097 | 0.5055 | 50.11% |
| XAUUSD | M1 | VALID | Ensemble_All | 478,097 | 0.5059 | 50.15% |
| XAUUSD | M1 | HOLDOUT | LightGBM | 454,953 | 0.5064 | 50.42% |
| XAUUSD | M1 | HOLDOUT | XGBoost | 454,953 | 0.5071 | 50.44% |
| XAUUSD | M1 | HOLDOUT | DL_TCN_BiGRU | 454,953 | 0.5079 | 50.51% |
| XAUUSD | M1 | HOLDOUT | Ensemble_All | 454,953 | 0.5082 | 50.56% |
| BTCUSD | M1 | VALID | LightGBM | 458,177 | 0.5136 | 50.80% |
| BTCUSD | M1 | VALID | XGBoost | 458,177 | 0.5149 | 50.96% |
| BTCUSD | M1 | VALID | DL_TCN_BiGRU | 458,177 | 0.5093 | 50.57% |
| BTCUSD | M1 | VALID | Ensemble_All | 458,177 | 0.5139 | 50.82% |
| BTCUSD | M1 | HOLDOUT | LightGBM | 478,394 | 0.5129 | 50.84% |
| BTCUSD | M1 | HOLDOUT | XGBoost | 478,394 | 0.5118 | 50.78% |
| BTCUSD | M1 | HOLDOUT | DL_TCN_BiGRU | 478,394 | 0.5060 | 50.59% |
| BTCUSD | M1 | HOLDOUT | Ensemble_All | 478,394 | 0.5125 | 50.84% |

## 2. Ensemble Confidence Filter (`Gross` vs `Net` after Spread+Slippage, in ATR)

| Symbol | TF | Split | Prob Thr | N | Accuracy | Gross (ATR) | Net (ATR) |
|---|---|---|---:|---:|---:|---:|---:|
| XAUUSD | M15 | VALID | 0.50 | 32,221 | 51.19% | +0.0043 | -0.1206 |
| XAUUSD | M15 | VALID | 0.53 | 8,307 | 52.80% | +0.0223 | -0.1022 |
| XAUUSD | M15 | VALID | 0.56 | 400 | 54.75% | +0.0328 | -0.0770 |
| XAUUSD | M15 | VALID | 0.60 | 0 | 0.00% | +0.0000 | +0.0000 |
| XAUUSD | M15 | HOLDOUT | 0.50 | 30,360 | 51.10% | +0.0062 | -0.0488 |
| XAUUSD | M15 | HOLDOUT | 0.53 | 6,791 | 52.78% | +0.0105 | -0.0464 |
| XAUUSD | M15 | HOLDOUT | 0.56 | 251 | 47.01% | -0.0979 | -0.1459 |
| XAUUSD | M15 | HOLDOUT | 0.60 | 0 | 0.00% | +0.0000 | +0.0000 |
| BTCUSD | M15 | VALID | 0.50 | 34,336 | 53.09% | +0.0096 | -0.1109 |
| BTCUSD | M15 | VALID | 0.53 | 21,022 | 54.60% | +0.0165 | -0.1036 |
| BTCUSD | M15 | VALID | 0.56 | 10,445 | 56.58% | +0.0282 | -0.0944 |
| BTCUSD | M15 | VALID | 0.60 | 1,991 | 60.42% | +0.0646 | -0.0494 |
| BTCUSD | M15 | HOLDOUT | 0.50 | 33,999 | 52.04% | +0.0058 | -0.2912 |
| BTCUSD | M15 | HOLDOUT | 0.53 | 20,120 | 53.02% | +0.0120 | -0.2883 |
| BTCUSD | M15 | HOLDOUT | 0.56 | 9,662 | 54.27% | +0.0212 | -0.2879 |
| BTCUSD | M15 | HOLDOUT | 0.60 | 1,554 | 56.11% | +0.0372 | -0.2959 |
| XAUUSD | M5 | VALID | 0.50 | 96,419 | 50.88% | -0.0005 | -0.2294 |
| XAUUSD | M5 | VALID | 0.53 | 2,411 | 54.00% | +0.0011 | -0.1944 |
| XAUUSD | M5 | VALID | 0.56 | 0 | 0.00% | +0.0000 | +0.0000 |
| XAUUSD | M5 | VALID | 0.60 | 0 | 0.00% | +0.0000 | +0.0000 |
| XAUUSD | M5 | HOLDOUT | 0.50 | 91,178 | 50.92% | +0.0005 | -0.0999 |
| XAUUSD | M5 | HOLDOUT | 0.53 | 2,505 | 53.81% | +0.0183 | -0.0730 |
| XAUUSD | M5 | HOLDOUT | 0.56 | 0 | 0.00% | +0.0000 | +0.0000 |
| XAUUSD | M5 | HOLDOUT | 0.60 | 0 | 0.00% | +0.0000 | +0.0000 |
| BTCUSD | M5 | VALID | 0.50 | 96,172 | 51.25% | -0.0027 | -0.2332 |
| BTCUSD | M5 | VALID | 0.53 | 52,987 | 52.31% | -0.0001 | -0.2421 |
| BTCUSD | M5 | VALID | 0.56 | 21,713 | 54.24% | +0.0093 | -0.2491 |
| BTCUSD | M5 | VALID | 0.60 | 1,708 | 56.32% | +0.0132 | -0.3347 |
| BTCUSD | M5 | HOLDOUT | 0.50 | 97,648 | 51.39% | +0.0033 | -0.5411 |
| BTCUSD | M5 | HOLDOUT | 0.53 | 55,193 | 52.07% | +0.0053 | -0.5443 |
| BTCUSD | M5 | HOLDOUT | 0.56 | 23,389 | 53.35% | +0.0124 | -0.5542 |
| BTCUSD | M5 | HOLDOUT | 0.60 | 2,260 | 55.00% | +0.0314 | -0.6587 |
| XAUUSD | M1 | VALID | 0.50 | 478,097 | 50.15% | +0.0007 | -0.5622 |
| XAUUSD | M1 | VALID | 0.53 | 3,538 | 55.06% | +0.0581 | -0.5878 |
| XAUUSD | M1 | VALID | 0.56 | 1 | 0.00% | -1.1109 | -1.7308 |
| XAUUSD | M1 | VALID | 0.60 | 0 | 0.00% | +0.0000 | +0.0000 |
| XAUUSD | M1 | HOLDOUT | 0.50 | 454,953 | 50.56% | +0.0022 | -0.2411 |
| XAUUSD | M1 | HOLDOUT | 0.53 | 2,574 | 53.69% | +0.0178 | -0.2259 |
| XAUUSD | M1 | HOLDOUT | 0.56 | 0 | 0.00% | +0.0000 | +0.0000 |
| XAUUSD | M1 | HOLDOUT | 0.60 | 0 | 0.00% | +0.0000 | +0.0000 |
| BTCUSD | M1 | VALID | 0.50 | 458,177 | 50.82% | +0.0021 | -0.6305 |
| BTCUSD | M1 | VALID | 0.53 | 174,239 | 51.83% | +0.0088 | -0.5184 |
| BTCUSD | M1 | VALID | 0.56 | 45,828 | 53.37% | +0.0261 | -0.2944 |
| BTCUSD | M1 | VALID | 0.60 | 6,353 | 55.74% | +0.0736 | -0.1567 |
| BTCUSD | M1 | HOLDOUT | 0.50 | 478,394 | 50.84% | +0.0051 | -1.4911 |
| BTCUSD | M1 | HOLDOUT | 0.53 | 147,297 | 51.83% | +0.0082 | -1.3612 |
| BTCUSD | M1 | HOLDOUT | 0.56 | 24,886 | 53.86% | +0.0236 | -1.1045 |
| BTCUSD | M1 | HOLDOUT | 0.60 | 2,240 | 56.03% | +0.0503 | -0.9337 |
