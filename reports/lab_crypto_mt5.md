# Crypto MT5 5-Year Quantitative Research Lab (`BTCUSD` & `ETHUSD`)

## Experimental Setup
- **Data**: `data/BTCUSD_M1.csv` & `data/ETHUSD_M1.csv` (24/7 MT5 CFD feeds, ~5 years: 2021-11-26 to 2026-11-27).
  - `H4`: 10955 bars | `D1`: 1828 bars.
- **Strict Chronological Split** (NO HOLDOUT tuning):
  - `IS`: `< 2024-01-01`
  - `VALID`: `2024-01-01 .. 2025-06-30`
  - `HOLDOUT`: `>= 2025-07-01`
- **MT5 CFD Cost Model**:
  - Actual bar median spread + `15%` slippage (`spread_px * 1.15`).
  - Exact MT5 `% p.a.` overnight swap: `-8.0%` p.a. long, `-4.0%` p.a. short (`365` days/year).
- **CAGR / MaxDD% Convention for Trade Strategies**: `1%` equity risk per `1R` (`RISK_PER_TRADE = 0.01`); `Sharpe` is annualized (`365` for D1, `2190` for H4) from bar-level realized equity returns.

---

## 1. Crypto-1: Causal Adaptive-R Kalman Pair (`BTCUSD ~ ETHUSD`, `alpha=0.10`, `|z_t|>2.0`)
Pair trades use equal-ATR-risk legs (`0.5` BTC + `0.5` ETH) with `SL=2.0 ATR14`, `Trail=2.0 ATR14`, `MaxHold=12` bars (`48h`) on H4 and `10` bars (`10d`) on D1.

| Strategy | Split | N | WR% | PF | ExpR | Sharpe | CAGR% | MaxDD% | t-stat | p-val |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C1_H4_Pair_MeanRev | IS | 35 | 48.6 | 0.52 | -0.100 | -0.91 | -1.67 | 4.19 | -1.34 | 0.1896 |
| C1_H4_Pair_MeanRev | VALID | 26 | 30.8 | 0.26 | -0.338 | -1.93 | -5.73 | 10.06 | -2.62 | 0.0148 |
| C1_H4_Pair_MeanRev | HOLDOUT | 8 | 62.5 | 1.78 | +0.107 | +0.53 | +0.60 | 0.67 | +0.60 | 0.5670 |
| C1_H4_Pair_Momentum | IS | 35 | 45.7 | 0.45 | -0.107 | -1.09 | -1.79 | 4.12 | -1.61 | 0.1166 |
| C1_H4_Pair_Momentum | VALID | 26 | 42.3 | 0.58 | -0.146 | -0.90 | -2.55 | 5.66 | -1.11 | 0.2774 |
| C1_H4_Pair_Momentum | HOLDOUT | 9 | 33.3 | 0.31 | -0.220 | -1.06 | -1.40 | 2.66 | -1.31 | 0.2260 |
| C1_H4_BTC_Momentum | IS | 36 | 44.4 | 1.54 | +0.193 | +0.62 | +3.23 | 4.18 | +0.89 | 0.3792 |
| C1_H4_BTC_Momentum | VALID | 28 | 32.1 | 1.05 | +0.021 | +0.08 | +0.26 | 5.83 | +0.09 | 0.9264 |
| C1_H4_BTC_Momentum | HOLDOUT | 9 | 55.6 | 0.73 | -0.092 | -0.34 | -0.60 | 2.28 | -0.38 | 0.7118 |
| C1_D1_Pair_MeanRev | IS | 14 | 50.0 | 0.99 | -0.001 | -0.01 | -0.02 | 1.03 | -0.01 | 0.9938 |
| C1_D1_Pair_MeanRev | VALID | 12 | 33.3 | 0.52 | -0.135 | -0.69 | -1.09 | 2.15 | -0.84 | 0.4198 |
| C1_D1_Pair_MeanRev | HOLDOUT | 7 | 85.7 | 1.36 | +0.053 | +0.25 | +0.26 | 1.02 | +0.27 | 0.7952 |
| C1_D1_Pair_Momentum | IS | 15 | 40.0 | 0.23 | -0.206 | -1.20 | -1.47 | 3.06 | -1.88 | 0.0817 |
| C1_D1_Pair_Momentum | VALID | 12 | 50.0 | 0.53 | -0.088 | -0.69 | -0.71 | 1.92 | -0.83 | 0.4236 |
| C1_D1_Pair_Momentum | HOLDOUT | 7 | 14.3 | 0.28 | -0.294 | -1.03 | -1.46 | 2.81 | -1.28 | 0.2487 |
| C1_D1_BTC_Momentum | IS | 17 | 52.9 | 1.50 | +0.186 | +0.40 | +1.45 | 4.38 | +0.56 | 0.5803 |
| C1_D1_BTC_Momentum | VALID | 12 | 41.7 | 0.65 | -0.102 | -0.51 | -0.82 | 3.20 | -0.61 | 0.5524 |
| C1_D1_BTC_Momentum | HOLDOUT | 7 | 42.9 | 0.98 | -0.011 | -0.02 | -0.09 | 2.01 | -0.02 | 0.9816 |

---

## 2. Crypto-2: Weekend (`Sat-Sun`) vs Weekday (`Mon-Fri`) Regime Physics (`H4`)
Compares `Donch20` breakout and `|z20| > 1.5` mean-reversion (`SL=2.0 ATR14`, `Trail=2.0 ATR14`, `MaxHold=72h`) gated by entry day.

| Strategy | Split | N | WR% | PF | ExpR | Sharpe | CAGR% | MaxDD% | t-stat | p-val |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C2_BTCUSD_Donch20_All | IS | 184 | 39.7 | 1.25 | +0.096 | +0.76 | +8.10 | 7.04 | +1.10 | 0.2717 |
| C2_BTCUSD_Donch20_All | VALID | 149 | 47.7 | 1.33 | +0.108 | +1.05 | +10.73 | 6.56 | +1.29 | 0.1976 |
| C2_BTCUSD_Donch20_All | HOLDOUT | 137 | 37.2 | 0.98 | -0.009 | -0.08 | -1.40 | 13.08 | -0.09 | 0.9245 |
| C2_BTCUSD_Donch20_Weekend | IS | 32 | 56.2 | 2.43 | +0.361 | +1.12 | +5.54 | 3.56 | +1.67 | 0.1059 |
| C2_BTCUSD_Donch20_Weekend | VALID | 27 | 55.6 | 1.79 | +0.246 | +0.85 | +4.39 | 1.82 | +1.05 | 0.3054 |
| C2_BTCUSD_Donch20_Weekend | HOLDOUT | 22 | 45.5 | 1.82 | +0.234 | +0.94 | +3.64 | 2.46 | +1.13 | 0.2725 |
| C2_BTCUSD_Donch20_Weekday | IS | 169 | 39.1 | 1.24 | +0.093 | +0.71 | +7.20 | 6.72 | +1.03 | 0.3058 |
| C2_BTCUSD_Donch20_Weekday | VALID | 138 | 44.9 | 1.13 | +0.046 | +0.47 | +3.89 | 8.53 | +0.57 | 0.5689 |
| C2_BTCUSD_Donch20_Weekday | HOLDOUT | 128 | 35.9 | 0.93 | -0.029 | -0.26 | -3.15 | 13.83 | -0.30 | 0.7622 |
| C2_BTCUSD_MR_z20_1.5_All | IS | 320 | 38.8 | 1.10 | +0.041 | +0.42 | +5.04 | 15.76 | +0.65 | 0.5136 |
| C2_BTCUSD_MR_z20_1.5_All | VALID | 253 | 34.0 | 0.88 | -0.051 | -0.70 | -9.60 | 24.73 | -0.80 | 0.4244 |
| C2_BTCUSD_MR_z20_1.5_All | HOLDOUT | 243 | 37.9 | 0.83 | -0.071 | -0.94 | -11.01 | 20.19 | -1.25 | 0.2142 |
| C2_BTCUSD_MR_z20_1.5_Weekend | IS | 63 | 31.7 | 0.74 | -0.113 | -0.80 | -4.14 | 14.79 | -0.94 | 0.3529 |
| C2_BTCUSD_MR_z20_1.5_Weekend | VALID | 52 | 30.8 | 0.71 | -0.125 | -0.56 | -3.47 | 10.72 | -0.90 | 0.3712 |
| C2_BTCUSD_MR_z20_1.5_Weekend | HOLDOUT | 48 | 37.5 | 0.65 | -0.132 | -1.07 | -4.48 | 8.53 | -1.28 | 0.2072 |
| C2_BTCUSD_MR_z20_1.5_Weekday | IS | 293 | 39.2 | 1.07 | +0.029 | +0.27 | +2.77 | 13.64 | +0.44 | 0.6636 |
| C2_BTCUSD_MR_z20_1.5_Weekday | VALID | 228 | 34.6 | 0.88 | -0.051 | -0.68 | -8.79 | 21.65 | -0.75 | 0.4526 |
| C2_BTCUSD_MR_z20_1.5_Weekday | HOLDOUT | 224 | 38.8 | 0.91 | -0.037 | -0.39 | -5.05 | 12.47 | -0.60 | 0.5471 |
| C2_ETHUSD_Donch20_All | IS | 193 | 35.8 | 1.03 | +0.011 | +0.10 | +0.47 | 9.15 | +0.14 | 0.8891 |
| C2_ETHUSD_Donch20_All | VALID | 145 | 37.9 | 1.14 | +0.052 | +0.45 | +4.54 | 6.76 | +0.55 | 0.5802 |
| C2_ETHUSD_Donch20_All | HOLDOUT | 127 | 37.8 | 1.03 | +0.013 | +0.11 | +0.59 | 16.09 | +0.13 | 0.8985 |
| C2_ETHUSD_Donch20_Weekend | IS | 42 | 47.6 | 1.21 | +0.070 | +0.34 | +1.33 | 3.67 | +0.49 | 0.6250 |
| C2_ETHUSD_Donch20_Weekend | VALID | 35 | 37.1 | 1.22 | +0.091 | +0.36 | +1.98 | 3.73 | +0.43 | 0.6685 |
| C2_ETHUSD_Donch20_Weekend | HOLDOUT | 26 | 30.8 | 0.35 | -0.259 | -1.72 | -4.71 | 7.70 | -2.19 | 0.0382 |
| C2_ETHUSD_Donch20_Weekday | IS | 173 | 36.4 | 1.06 | +0.022 | +0.19 | +1.37 | 9.84 | +0.27 | 0.7838 |
| C2_ETHUSD_Donch20_Weekday | VALID | 129 | 38.0 | 1.16 | +0.061 | +0.49 | +4.77 | 4.79 | +0.60 | 0.5487 |
| C2_ETHUSD_Donch20_Weekday | HOLDOUT | 118 | 37.3 | 1.08 | +0.032 | +0.25 | +2.13 | 13.69 | +0.29 | 0.7702 |
| C2_ETHUSD_MR_z20_1.5_All | IS | 329 | 37.1 | 0.95 | -0.021 | -0.26 | -3.99 | 24.70 | -0.38 | 0.7031 |
| C2_ETHUSD_MR_z20_1.5_All | VALID | 249 | 38.6 | 0.91 | -0.036 | -0.43 | -6.64 | 27.90 | -0.53 | 0.5999 |
| C2_ETHUSD_MR_z20_1.5_All | HOLDOUT | 227 | 35.2 | 0.79 | -0.087 | -1.18 | -13.69 | 23.09 | -1.40 | 0.1633 |
| C2_ETHUSD_MR_z20_1.5_Weekend | IS | 82 | 31.7 | 0.57 | -0.177 | -1.36 | -6.80 | 16.05 | -2.01 | 0.0480 |
| C2_ETHUSD_MR_z20_1.5_Weekend | VALID | 55 | 36.4 | 0.91 | -0.036 | -0.26 | -1.46 | 6.64 | -0.31 | 0.7545 |
| C2_ETHUSD_MR_z20_1.5_Weekend | HOLDOUT | 53 | 32.1 | 0.88 | -0.044 | -0.31 | -1.78 | 6.03 | -0.36 | 0.7173 |
| C2_ETHUSD_MR_z20_1.5_Weekday | IS | 293 | 38.9 | 1.03 | +0.013 | +0.15 | +1.11 | 17.09 | +0.22 | 0.8272 |
| C2_ETHUSD_MR_z20_1.5_Weekday | VALID | 219 | 37.9 | 0.86 | -0.054 | -0.63 | -8.38 | 25.85 | -0.77 | 0.4408 |
| C2_ETHUSD_MR_z20_1.5_Weekday | HOLDOUT | 203 | 36.9 | 0.80 | -0.084 | -1.07 | -11.98 | 20.94 | -1.27 | 0.2044 |

---

## 3. Crypto-3: Wide-ATR Trend (`Donch20` & `Donch48`) with `ATR14/ATR96 < 0.85` Compression (`D1` & `H4`)
`SL=2.0 ATR14`, `Trail=2.0 ATR14`, `MaxHold=10d (D1) / 72h (H4)`.

| Strategy | Split | N | WR% | PF | ExpR | Sharpe | CAGR% | MaxDD% | t-stat | p-val |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C3_D1_BTCUSD_Donch20_Base | IS | 31 | 38.7 | 1.40 | +0.151 | +0.35 | +2.06 | 4.96 | +0.51 | 0.6172 |
| C3_D1_BTCUSD_Donch20_Base | VALID | 31 | 35.5 | 0.85 | -0.067 | -0.30 | -1.47 | 4.85 | -0.36 | 0.7217 |
| C3_D1_BTCUSD_Donch20_Base | HOLDOUT | 28 | 32.1 | 1.24 | +0.100 | +0.35 | +1.84 | 4.75 | +0.41 | 0.6827 |
| C3_D1_BTCUSD_Donch20_Comp | IS | 10 | 40.0 | 2.51 | +0.547 | +0.46 | +2.49 | 2.03 | +0.65 | 0.5315 |
| C3_D1_BTCUSD_Donch20_Comp | VALID | 9 | 66.7 | 5.19 | +0.472 | +1.01 | +2.84 | 0.69 | +1.28 | 0.2365 |
| C3_D1_BTCUSD_Donch20_Comp | HOLDOUT | 13 | 38.5 | 2.31 | +0.472 | +0.90 | +4.32 | 2.78 | +1.08 | 0.3023 |
| C3_D1_BTCUSD_Donch48_Base | IS | 20 | 45.0 | 1.21 | +0.070 | +0.22 | +0.62 | 2.79 | +0.31 | 0.7611 |
| C3_D1_BTCUSD_Donch48_Base | VALID | 19 | 36.8 | 0.84 | -0.063 | -0.25 | -0.84 | 3.50 | -0.30 | 0.7699 |
| C3_D1_BTCUSD_Donch48_Base | HOLDOUT | 14 | 57.1 | 3.37 | +0.593 | +1.34 | +5.95 | 1.45 | +1.69 | 0.1149 |
| C3_D1_BTCUSD_Donch48_Comp | IS | 5 | 20.0 | 1.04 | +0.024 | +0.03 | +0.03 | 1.99 | +0.03 | 0.9749 |
| C3_D1_BTCUSD_Donch48_Comp | VALID | 6 | 66.7 | 2.68 | +0.193 | +0.77 | +0.77 | 0.69 | +0.93 | 0.3947 |
| C3_D1_BTCUSD_Donch48_Comp | HOLDOUT | 6 | 50.0 | 4.29 | +0.812 | +1.02 | +3.45 | 1.47 | +1.28 | 0.2569 |
| C3_D1_ETHUSD_Donch20_Base | IS | 32 | 34.4 | 0.94 | -0.025 | -0.09 | -0.48 | 6.56 | -0.13 | 0.9011 |
| C3_D1_ETHUSD_Donch20_Base | VALID | 27 | 37.0 | 0.99 | -0.002 | -0.01 | -0.12 | 3.80 | -0.01 | 0.9908 |
| C3_D1_ETHUSD_Donch20_Base | HOLDOUT | 25 | 36.0 | 1.56 | +0.200 | +0.67 | +3.46 | 4.41 | +0.79 | 0.4389 |
| C3_D1_ETHUSD_Donch20_Comp | IS | 10 | 40.0 | 2.15 | +0.387 | +0.54 | +1.80 | 2.59 | +0.76 | 0.4670 |
| C3_D1_ETHUSD_Donch20_Comp | VALID | 9 | 44.4 | 1.49 | +0.133 | +0.41 | +0.78 | 1.64 | +0.49 | 0.6401 |
| C3_D1_ETHUSD_Donch20_Comp | HOLDOUT | 9 | 55.6 | 4.55 | +0.925 | +1.27 | +5.97 | 2.19 | +1.65 | 0.1377 |
| C3_D1_ETHUSD_Donch48_Base | IS | 19 | 31.6 | 0.97 | -0.011 | -0.03 | -0.15 | 4.39 | -0.04 | 0.9648 |
| C3_D1_ETHUSD_Donch48_Base | VALID | 16 | 43.8 | 1.71 | +0.194 | +0.77 | +2.06 | 1.87 | +0.94 | 0.3629 |
| C3_D1_ETHUSD_Donch48_Base | HOLDOUT | 14 | 42.9 | 2.36 | +0.494 | +1.05 | +4.91 | 2.78 | +1.27 | 0.2273 |
| C3_D1_ETHUSD_Donch48_Comp | IS | 4 | 50.0 | 5.64 | +0.837 | +0.79 | +1.59 | 0.41 | +1.21 | 0.3129 |
| C3_D1_ETHUSD_Donch48_Comp | VALID | 4 | 25.0 | 1.15 | +0.041 | +0.10 | +0.10 | 1.08 | +0.10 | 0.9256 |
| C3_D1_ETHUSD_Donch48_Comp | HOLDOUT | 3 | 66.7 | 4.86 | +0.931 | +0.91 | +1.97 | 0.72 | +1.12 | 0.3788 |
| C3_H4_BTCUSD_Donch20_Base | IS | 184 | 39.7 | 1.25 | +0.096 | +0.76 | +8.10 | 7.04 | +1.10 | 0.2717 |
| C3_H4_BTCUSD_Donch20_Base | VALID | 149 | 47.7 | 1.33 | +0.108 | +1.05 | +10.73 | 6.56 | +1.29 | 0.1976 |
| C3_H4_BTCUSD_Donch20_Base | HOLDOUT | 137 | 37.2 | 0.98 | -0.009 | -0.08 | -1.40 | 13.08 | -0.09 | 0.9245 |
| C3_H4_BTCUSD_Donch20_Comp | IS | 65 | 36.9 | 0.81 | -0.075 | -0.49 | -2.41 | 7.62 | -0.70 | 0.4844 |
| C3_H4_BTCUSD_Donch20_Comp | VALID | 61 | 55.7 | 1.82 | +0.254 | +1.43 | +10.61 | 4.30 | +1.79 | 0.0791 |
| C3_H4_BTCUSD_Donch20_Comp | HOLDOUT | 48 | 29.2 | 0.59 | -0.167 | -1.19 | -5.65 | 10.20 | -1.43 | 0.1596 |
| C3_H4_BTCUSD_Donch48_Base | IS | 99 | 44.4 | 1.59 | +0.213 | +1.16 | +10.18 | 4.97 | +1.70 | 0.0924 |
| C3_H4_BTCUSD_Donch48_Base | VALID | 94 | 37.2 | 1.02 | +0.008 | +0.06 | +0.19 | 6.41 | +0.08 | 0.9389 |
| C3_H4_BTCUSD_Donch48_Base | HOLDOUT | 75 | 41.3 | 1.46 | +0.165 | +0.95 | +8.73 | 8.04 | +1.13 | 0.2607 |
| C3_H4_BTCUSD_Donch48_Comp | IS | 22 | 40.9 | 0.73 | -0.120 | -0.44 | -1.29 | 3.92 | -0.63 | 0.5325 |
| C3_H4_BTCUSD_Donch48_Comp | VALID | 29 | 51.7 | 2.02 | +0.296 | +1.15 | +5.76 | 2.01 | +1.44 | 0.1615 |
| C3_H4_BTCUSD_Donch48_Comp | HOLDOUT | 14 | 35.7 | 0.79 | -0.086 | -0.31 | -0.89 | 3.79 | -0.36 | 0.7277 |
| C3_H4_ETHUSD_Donch20_Base | IS | 193 | 35.8 | 1.03 | +0.011 | +0.10 | +0.47 | 9.15 | +0.14 | 0.8891 |
| C3_H4_ETHUSD_Donch20_Base | VALID | 145 | 37.9 | 1.14 | +0.052 | +0.45 | +4.54 | 6.76 | +0.55 | 0.5802 |
| C3_H4_ETHUSD_Donch20_Base | HOLDOUT | 127 | 37.8 | 1.03 | +0.013 | +0.11 | +0.59 | 16.09 | +0.13 | 0.8985 |
| C3_H4_ETHUSD_Donch20_Comp | IS | 75 | 29.3 | 0.76 | -0.096 | -0.64 | -3.50 | 13.50 | -0.92 | 0.3588 |
| C3_H4_ETHUSD_Donch20_Comp | VALID | 56 | 35.7 | 1.00 | -0.002 | -0.01 | -0.24 | 7.37 | -0.01 | 0.9890 |
| C3_H4_ETHUSD_Donch20_Comp | HOLDOUT | 38 | 31.6 | 0.56 | -0.220 | -1.09 | -5.91 | 9.42 | -1.31 | 0.1982 |
| C3_H4_ETHUSD_Donch48_Base | IS | 108 | 39.8 | 1.33 | +0.117 | +0.74 | +5.88 | 4.58 | +1.07 | 0.2850 |
| C3_H4_ETHUSD_Donch48_Base | VALID | 88 | 44.3 | 1.31 | +0.111 | +0.73 | +6.30 | 5.41 | +0.89 | 0.3741 |
| C3_H4_ETHUSD_Donch48_Base | HOLDOUT | 72 | 43.1 | 1.50 | +0.191 | +1.06 | +9.78 | 11.58 | +1.26 | 0.2120 |
| C3_H4_ETHUSD_Donch48_Comp | IS | 33 | 30.3 | 0.52 | -0.207 | -1.02 | -3.25 | 11.31 | -1.50 | 0.1422 |
| C3_H4_ETHUSD_Donch48_Comp | VALID | 22 | 54.5 | 1.73 | +0.203 | +0.83 | +2.96 | 3.38 | +1.02 | 0.3208 |
| C3_H4_ETHUSD_Donch48_Comp | HOLDOUT | 11 | 27.3 | 0.58 | -0.237 | -0.63 | -1.88 | 4.43 | -0.73 | 0.4821 |

---

## 4. Crypto-4: `BTC` vs `ETH` Relative Momentum Rotation + Cash Filter (`D1` & `H4`)
Holds stronger of `BTCUSD` or `ETHUSD` by `20d` vol-normalized momentum at `10%` vol target (`1.0x` cap) ONLY when `mom_20d > 0`, else `100%` cash. `bps/bar` shows mean net bps/bar; `N` shows rebalance events.

| Strategy | Split | N | WR% | PF | bps/bar | Sharpe | CAGR% | MaxDD% | t-stat | p-val |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C4_D1_Rot_VT10 | IS | 450 | 44.0 | 1.05 | +0.508 | +0.22 | +1.51 | 12.08 | +0.32 | 0.7489 |
| C4_D1_Rot_VT10 | VALID | 364 | 45.1 | 1.19 | +2.086 | +0.89 | +7.52 | 8.45 | +1.09 | 0.2743 |
| C4_D1_Rot_VT10 | HOLDOUT | 310 | 46.5 | 1.12 | +1.272 | +0.54 | +4.37 | 9.85 | +0.64 | 0.5206 |
| C4_D1_BTC_BH | IS | 1 | 49.8 | 0.99 | -1.017 | -0.07 | -17.55 | 75.21 | -0.10 | 0.9230 |
| C4_D1_BTC_BH | VALID | 0 | 52.3 | 1.21 | +18.034 | +1.34 | +71.31 | 29.48 | +1.64 | 0.1013 |
| C4_D1_BTC_BH | HOLDOUT | 0 | 50.3 | 0.87 | -10.935 | -0.95 | -38.66 | 56.93 | -1.12 | 0.2622 |
| C4_D1_EW_BH | IS | 765 | 50.1 | 0.98 | -2.108 | -0.13 | -22.94 | 76.01 | -0.18 | 0.8536 |
| C4_D1_EW_BH | VALID | 547 | 51.7 | 1.12 | +12.002 | +0.78 | +32.56 | 49.27 | +0.96 | 0.3392 |
| C4_D1_EW_BH | HOLDOUT | 515 | 50.1 | 0.92 | -7.582 | -0.53 | -33.69 | 62.85 | -0.63 | 0.5260 |
| C4_H4_Rot_VT10 | IS | 2543 | 47.7 | 1.03 | +0.121 | +0.34 | +2.39 | 10.27 | +0.50 | 0.6186 |
| C4_H4_Rot_VT10 | VALID | 2059 | 49.5 | 1.09 | +0.399 | +1.10 | +8.79 | 9.18 | +1.35 | 0.1772 |
| C4_H4_Rot_VT10 | HOLDOUT | 1762 | 48.2 | 1.05 | +0.184 | +0.50 | +3.77 | 12.63 | +0.59 | 0.5561 |
| C4_H4_BTC_BH | IS | 1 | 49.2 | 0.99 | -0.362 | -0.14 | -20.80 | 75.37 | -0.21 | 0.8364 |
| C4_H4_BTC_BH | VALID | 0 | 51.5 | 1.09 | +3.023 | +1.33 | +71.30 | 31.45 | +1.63 | 0.1035 |
| C4_H4_BTC_BH | HOLDOUT | 0 | 49.7 | 0.94 | -1.808 | -0.92 | -38.70 | 59.36 | -1.09 | 0.2766 |
| C4_H4_EW_BH | IS | 4586 | 50.0 | 0.99 | -0.541 | -0.19 | -26.26 | 76.47 | -0.28 | 0.7787 |
| C4_H4_EW_BH | VALID | 3281 | 52.1 | 1.05 | +2.006 | +0.78 | +32.30 | 50.36 | +0.95 | 0.3405 |
| C4_H4_EW_BH | HOLDOUT | 3082 | 50.0 | 0.96 | -1.295 | -0.55 | -33.95 | 64.78 | -0.66 | 0.5107 |

---

## 5. 3x Execution Cost Stress Test (IS + VALID Survivors)

| Strategy | Split | N | WR% | PF | ExpR/bps | Sharpe | CAGR% | MaxDD% | t-stat | p-val |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C1_H4_BTC_Momentum_3xCost | IS | 36 | 41.7 | 1.51 | +0.185 | +0.59 | +3.09 | 4.24 | +0.86 | 0.3981 |
| C1_H4_BTC_Momentum_3xCost | VALID | 28 | 32.1 | 0.96 | -0.019 | -0.07 | -0.48 | 5.91 | -0.09 | 0.9306 |
| C1_H4_BTC_Momentum_3xCost | HOLDOUT | 9 | 55.6 | 0.63 | -0.136 | -0.50 | -0.88 | 2.44 | -0.57 | 0.5869 |
| C2_BTCUSD_Donch20_All_3xCost | IS | 184 | 39.1 | 1.22 | +0.086 | +0.68 | +7.17 | 7.50 | +0.99 | 0.3240 |
| C2_BTCUSD_Donch20_All_3xCost | VALID | 149 | 45.6 | 1.22 | +0.076 | +0.75 | +7.33 | 8.47 | +0.91 | 0.3620 |
| C2_BTCUSD_Donch20_All_3xCost | HOLDOUT | 137 | 35.0 | 0.81 | -0.082 | -0.75 | -8.18 | 19.45 | -0.89 | 0.3767 |
| C2_BTCUSD_Donch20_Weekend_3xCost | IS | 32 | 56.2 | 2.37 | +0.351 | +1.09 | +5.38 | 3.67 | +1.62 | 0.1148 |
| C2_BTCUSD_Donch20_Weekend_3xCost | VALID | 27 | 51.9 | 1.69 | +0.221 | +0.77 | +3.93 | 2.20 | +0.94 | 0.3542 |
| C2_BTCUSD_Donch20_Weekend_3xCost | HOLDOUT | 22 | 45.5 | 1.53 | +0.167 | +0.68 | +2.57 | 2.76 | +0.81 | 0.4295 |
| C2_BTCUSD_Donch20_Weekday_3xCost | IS | 169 | 38.5 | 1.21 | +0.083 | +0.63 | +6.33 | 7.00 | +0.92 | 0.3611 |
| C2_BTCUSD_Donch20_Weekday_3xCost | VALID | 138 | 43.5 | 1.04 | +0.014 | +0.15 | +0.92 | 10.80 | +0.18 | 0.8589 |
| C2_BTCUSD_Donch20_Weekday_3xCost | HOLDOUT | 128 | 33.6 | 0.77 | -0.104 | -0.90 | -9.48 | 20.11 | -1.07 | 0.2879 |
| C2_ETHUSD_Donch20_All_3xCost | IS | 193 | 35.2 | 0.96 | -0.018 | -0.17 | -2.13 | 10.61 | -0.24 | 0.8111 |
| C2_ETHUSD_Donch20_All_3xCost | VALID | 145 | 35.9 | 0.99 | -0.003 | -0.03 | -0.89 | 9.58 | -0.03 | 0.9752 |
| C2_ETHUSD_Donch20_All_3xCost | HOLDOUT | 127 | 33.1 | 0.75 | -0.133 | -1.08 | -11.84 | 27.39 | -1.28 | 0.2029 |
| C2_ETHUSD_Donch20_Weekend_3xCost | IS | 42 | 47.6 | 1.11 | +0.038 | +0.19 | +0.69 | 4.00 | +0.27 | 0.7897 |
| C2_ETHUSD_Donch20_Weekend_3xCost | VALID | 35 | 37.1 | 1.10 | +0.044 | +0.17 | +0.86 | 4.70 | +0.21 | 0.8360 |
| C2_ETHUSD_Donch20_Weekend_3xCost | HOLDOUT | 26 | 23.1 | 0.22 | -0.388 | -2.26 | -6.96 | 10.00 | -3.10 | 0.0048 |
| C2_ETHUSD_Donch20_Weekday_3xCost | IS | 173 | 35.3 | 0.98 | -0.006 | -0.05 | -0.93 | 10.77 | -0.07 | 0.9410 |
| C2_ETHUSD_Donch20_Weekday_3xCost | VALID | 129 | 35.7 | 1.01 | +0.006 | +0.05 | -0.05 | 7.26 | +0.06 | 0.9542 |
| C2_ETHUSD_Donch20_Weekday_3xCost | HOLDOUT | 118 | 33.1 | 0.79 | -0.111 | -0.85 | -9.42 | 23.31 | -1.01 | 0.3155 |
| C3_D1_BTCUSD_Donch20_Comp_3xCost | IS | 10 | 40.0 | 2.49 | +0.542 | +0.46 | +2.46 | 2.04 | +0.65 | 0.5350 |
| C3_D1_BTCUSD_Donch20_Comp_3xCost | VALID | 9 | 66.7 | 4.95 | +0.458 | +0.98 | +2.75 | 0.69 | +1.24 | 0.2504 |
| C3_D1_BTCUSD_Donch20_Comp_3xCost | HOLDOUT | 13 | 38.5 | 2.15 | +0.437 | +0.84 | +3.99 | 2.91 | +1.00 | 0.3378 |
| C3_D1_BTCUSD_Donch48_Comp_3xCost | IS | 5 | 20.0 | 1.03 | +0.020 | +0.02 | +0.02 | 2.00 | +0.03 | 0.9798 |
| C3_D1_BTCUSD_Donch48_Comp_3xCost | VALID | 6 | 66.7 | 2.54 | +0.178 | +0.73 | +0.71 | 0.69 | +0.88 | 0.4213 |
| C3_D1_BTCUSD_Donch48_Comp_3xCost | HOLDOUT | 6 | 50.0 | 3.95 | +0.776 | +0.99 | +3.30 | 1.57 | +1.23 | 0.2743 |
| C3_D1_ETHUSD_Donch20_Comp_3xCost | IS | 10 | 40.0 | 2.10 | +0.376 | +0.52 | +1.75 | 2.64 | +0.74 | 0.4789 |
| C3_D1_ETHUSD_Donch20_Comp_3xCost | VALID | 9 | 44.4 | 1.40 | +0.113 | +0.35 | +0.66 | 1.67 | +0.41 | 0.6900 |
| C3_D1_ETHUSD_Donch20_Comp_3xCost | HOLDOUT | 9 | 55.6 | 4.04 | +0.863 | +1.21 | +5.55 | 2.34 | +1.54 | 0.1617 |
| C3_H4_BTCUSD_Donch20_Base_3xCost | IS | 184 | 39.1 | 1.22 | +0.086 | +0.68 | +7.17 | 7.50 | +0.99 | 0.3240 |
| C3_H4_BTCUSD_Donch20_Base_3xCost | VALID | 149 | 45.6 | 1.22 | +0.076 | +0.75 | +7.33 | 8.47 | +0.91 | 0.3620 |
| C3_H4_BTCUSD_Donch20_Base_3xCost | HOLDOUT | 137 | 35.0 | 0.81 | -0.082 | -0.75 | -8.18 | 19.45 | -0.89 | 0.3767 |
| C3_H4_BTCUSD_Donch48_Base_3xCost | IS | 99 | 43.4 | 1.56 | +0.204 | +1.11 | +9.70 | 5.06 | +1.63 | 0.1070 |
| C3_H4_BTCUSD_Donch48_Base_3xCost | VALID | 94 | 36.2 | 0.95 | -0.020 | -0.16 | -1.60 | 6.50 | -0.19 | 0.8485 |
| C3_H4_BTCUSD_Donch48_Base_3xCost | HOLDOUT | 75 | 38.7 | 1.24 | +0.096 | +0.56 | +4.83 | 10.68 | +0.66 | 0.5104 |
| C3_H4_ETHUSD_Donch20_Base_3xCost | IS | 193 | 35.2 | 0.96 | -0.018 | -0.17 | -2.13 | 10.61 | -0.24 | 0.8111 |
| C3_H4_ETHUSD_Donch20_Base_3xCost | VALID | 145 | 35.9 | 0.99 | -0.003 | -0.03 | -0.89 | 9.58 | -0.03 | 0.9752 |
| C3_H4_ETHUSD_Donch20_Base_3xCost | HOLDOUT | 127 | 33.1 | 0.75 | -0.133 | -1.08 | -11.84 | 27.39 | -1.28 | 0.2029 |
| C3_H4_ETHUSD_Donch48_Base_3xCost | IS | 108 | 38.9 | 1.25 | +0.090 | +0.57 | +4.42 | 4.68 | +0.83 | 0.4096 |
| C3_H4_ETHUSD_Donch48_Base_3xCost | VALID | 88 | 43.2 | 1.17 | +0.065 | +0.44 | +3.52 | 5.59 | +0.53 | 0.5960 |
| C3_H4_ETHUSD_Donch48_Base_3xCost | HOLDOUT | 72 | 40.3 | 1.14 | +0.065 | +0.36 | +2.97 | 14.82 | +0.43 | 0.6682 |
| C4_D1_Rot_VT10_3xCost | IS | 450 | 43.8 | 1.04 | +0.391 | +0.17 | +1.08 | 12.47 | +0.25 | 0.8054 |
| C4_D1_Rot_VT10_3xCost | VALID | 364 | 44.8 | 1.16 | +1.837 | +0.79 | +6.55 | 8.54 | +0.96 | 0.3359 |
| C4_D1_Rot_VT10_3xCost | HOLDOUT | 310 | 45.5 | 1.05 | +0.525 | +0.22 | +1.56 | 11.59 | +0.27 | 0.7907 |
| C4_H4_Rot_VT10_3xCost | IS | 2543 | 47.6 | 1.02 | +0.078 | +0.22 | +1.42 | 11.07 | +0.32 | 0.7491 |
| C4_H4_Rot_VT10_3xCost | VALID | 2059 | 49.3 | 1.07 | +0.318 | +0.88 | +6.87 | 9.34 | +1.07 | 0.2825 |
| C4_H4_Rot_VT10_3xCost | HOLDOUT | 1762 | 47.0 | 0.98 | -0.102 | -0.28 | -2.54 | 16.60 | -0.33 | 0.7440 |

---

## Diagnosis & Next Methodology/Hypothesis

### Diagnosis
1. **MT5 Crypto CFD Costs & Swap Structural Reality**:
   - Buy-and-hold on MT5 Crypto CFDs suffers both extreme drawdowns (`BTC_BH` MaxDD `75.21%` in IS, `56.93%` in HOLDOUT) and `-8.0% p.a.` long swap drag (`C4_D1_BTC_BH` IS `CAGR=-17.55%`, HOLDOUT `CAGR=-38.66%`).
   - High-turnover H4 strategies suffer from wide variable MT5 spreads (BTC median `3924` pts, p95 `77424` pts; ETH median `780` pts, p95 `4860` pts): `C4_H4_Rot_VT10` survives `1x` cost (`HOLDOUT Sharpe=+0.50`) but flips negative at `3x` cost (`HOLDOUT Sharpe=-0.28`), whereas `C4_D1_Rot_VT10` survives `3x` cost across all 3 splits (`Sharpe = +0.17, +0.79, +0.22`).
2. **Crypto-1 (Adaptive-R Kalman Pair)**:
   - Both Pair Mean-Reversion (`H4 ExpR = -0.100, -0.338, +0.107`) and Pair Momentum (`H4 ExpR = -0.107, -0.146, -0.220`) fail to generate consistent edge. Paying two-leg spread + `-8%/-4%` swap on a cointegration/trend spread with `48h`/`10d` max hold does not overcome transaction friction.
3. **Crypto-2 (Weekend vs Weekday Regime Physics on H4)**:
   - Short-term H4 mean-reversion (`|z20| > 1.5`) fails across both assets and regimes.
   - Weekend `Donch20` breakout on `BTCUSD` (`C2_BTCUSD_Donch20_Weekend`) is positive in every split (`ExpR = +0.361, +0.246, +0.234`; `Sharpe = +1.12, +0.85, +0.94`) and survives `3x` cost (`ExpR = +0.351, +0.221, +0.167`), while `Weekday` degrades in HOLDOUT (`ExpR = -0.029`). However, `ETHUSD` Weekend `Donch20` fails in HOLDOUT (`ExpR = -0.259, p=0.0382`), indicating the weekend breakout effect is not symmetric across both coins.
4. **Crypto-3 (Wide-ATR Trend + Compression)**:
   - `D1` compression (`ATR14/ATR96 < 0.85`) + `Donch20` (`C3_D1_BTCUSD_Donch20_Comp` and `C3_D1_ETHUSD_Donch20_Comp`) is positive across all 3 splits and survives `3x` cost (`BTC ExpR = +0.542, +0.458, +0.437`; `ETH ExpR = +0.376, +0.113, +0.863`), but sample size is small (`N=9..13` per split, `p > 0.13`).
   - On `H4`, `ATR14/ATR96 < 0.85` hurts performance, whereas unfiltered `C3_H4_ETHUSD_Donch48_Base` stays positive in all 3 splits (`ExpR = +0.117, +0.111, +0.191`) and survives `3x` cost (`ExpR = +0.090, +0.065, +0.065`).
5. **Crypto-4 (`BTC` vs `ETH` Relative Momentum Rotation + Cash Filter)**:
   - `C4_D1_Rot_VT10` achieves positive `Sharpe` (`+0.22, +0.89, +0.54`) and `CAGR` (`+1.51%, +7.52%, +4.37%`) with `MaxDD <= 12.08%` across all splits, surviving `3x` cost (`Sharpe = +0.17, +0.79, +0.22`) while cutting `BTC_BH` drawdown by ~6x.
   - Statistical caveat: None of the individual strategies reach `p < 0.05` in HOLDOUT on a standalone basis, reflecting the ~1.4-year HOLDOUT window and high crypto volatility.

### Next Methodology / Hypothesis
1. **D1 Low-Turnover Ensemble (`C4_D1_Rot_VT10` + `C3_D1_BTCUSD_Donch20_Comp` + `C3_D1_ETHUSD_Donch20_Comp`)**:
   - Combine the `D1` cash-filtered momentum rotation (`C4_D1_Rot_VT10`) with `D1` compressed Donchian breakouts (`C3_D1_*_Donch20_Comp`) via causal inverse-volatility / ERC weighting to test whether combining conditional trend-breakout + momentum rotation improves `Sharpe` and `t-stat` without increasing turnover.
2. **H4 Rebalance Hysteresis / Buffer for `C4_H4_Rot_VT10`**:
   - Test a deadband/hysteresis band (e.g., only rebalance when `|w_target - w_current| > 0.15` or weekly/D1-signal on H4 execution) to eliminate the `1,762` H4 micro-rebalances that caused `C4_H4_Rot_VT10` to fail `3x` cost in HOLDOUT.
3. **Asymmetric Long/Short or Long-Only Swap-Aware Trend**:
   - Given `-8.0% p.a.` long swap vs `-4.0% p.a.` short swap, test whether `D1` `Donch20_Comp` / `Donch48` benefits from a causal regime filter (e.g. `close > SMA(100)` for longs, `close < SMA(100)` for shorts) and wider `MaxHold` (`20d-30d`) on `D1` where trends persist longer than `10d`.

