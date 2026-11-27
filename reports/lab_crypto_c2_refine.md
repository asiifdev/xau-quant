# C2_BTCUSD_Donch20_Weekend Structural Refinement Lab

Follow-up to `reports/lab_crypto_adversarial.md` (`C2_BTCUSD_Donch20_Weekend` = `CONDITIONAL PASS`).
Pre-registered refinements screened on `IS (<2024-01-01)` and `VALID (2024-01-01..2025-06-30)`
before evaluating on `HOLDOUT (>=2025-07-01)`.

---

## 1. IS & VALID Screening + HOLDOUT Summary (`1x` Baseline Cost, No Gap-SL)

| Variant | TF | Screen (IS+VALID) | Split | N | WR% | PF | ExpR | Sharpe | CAGR% | MaxDD% |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| C2_Base | H4 | PASS | IS | 32 | 56.2 | 2.43 | +0.361 | +1.12 | +5.54 | 3.56 |
| C2_Base | H4 | PASS | VALID | 27 | 55.6 | 1.79 | +0.246 | +0.85 | +4.39 | 1.82 |
| C2_Base | H4 | PASS | HOLDOUT | 22 | 45.5 | 1.82 | +0.234 | +0.94 | +3.64 | 2.46 |
| C2_BE1R | H4 | PASS | IS | 32 | 56.2 | 2.44 | +0.361 | +1.12 | +5.55 | 3.56 |
| C2_BE1R | H4 | PASS | VALID | 27 | 55.6 | 1.80 | +0.250 | +0.87 | +4.47 | 1.82 |
| C2_BE1R | H4 | PASS | HOLDOUT | 22 | 45.5 | 1.82 | +0.234 | +0.94 | +3.64 | 2.46 |
| C2_Trail_Fast | H4 | PASS | IS | 33 | 51.5 | 2.10 | +0.261 | +0.95 | +4.10 | 1.97 |
| C2_Trail_Fast | H4 | PASS | VALID | 28 | 35.7 | 1.10 | +0.030 | +0.14 | +0.49 | 2.67 |
| C2_Trail_Fast | H4 | PASS | HOLDOUT | 22 | 45.5 | 1.62 | +0.161 | +0.72 | +2.48 | 2.79 |
| C2_FriNight_Weekend | H4 | PASS | IS | 37 | 54.1 | 2.22 | +0.347 | +1.07 | +6.15 | 3.98 |
| C2_FriNight_Weekend | H4 | PASS | VALID | 36 | 47.2 | 1.47 | +0.152 | +0.66 | +3.56 | 3.80 |
| C2_FriNight_Weekend | H4 | PASS | HOLDOUT | 27 | 48.1 | 2.27 | +0.349 | +1.20 | +6.75 | 4.16 |
| C2_Intraday_M15_BTC | M15 | FAIL | IS | 852 | 29.2 | 0.63 | -0.166 | -3.09 | -50.00 | 77.05 |
| C2_Intraday_M15_BTC | M15 | FAIL | VALID | 658 | 33.1 | 0.62 | -0.169 | -3.90 | -53.54 | 68.84 |
| C2_Intraday_M15_BTC | M15 | FAIL | HOLDOUT | 611 | 21.8 | 0.44 | -0.357 | -5.83 | -79.51 | 90.68 |
| C2_Intraday_M15_ETH | M15 | FAIL | IS | 849 | 29.2 | 0.66 | -0.161 | -2.76 | -49.14 | 76.68 |
| C2_Intraday_M15_ETH | M15 | FAIL | VALID | 644 | 34.2 | 0.64 | -0.163 | -3.49 | -51.61 | 66.24 |
| C2_Intraday_M15_ETH | M15 | FAIL | HOLDOUT | 560 | 25.4 | 0.35 | -0.500 | -6.59 | -86.94 | 94.90 |

---

## 2. Per-Year Breakdown (2022–2026, `1x` Baseline Cost)

| Variant | Year | N | Sharpe | CAGR% | MaxDD% | ExpR |
|---|---|---:|---:|---:|---:|---:|
| C2_Base | 2022 | 20 | +0.62 | +2.68 | 3.56 | +0.137 |
| C2_Base | 2023 | 11 | +1.21 | +5.31 | 0.99 | +0.477 |
| C2_Base | 2024 | 18 | +0.79 | +4.00 | 1.58 | +0.226 |
| C2_Base | 2025 | 15 | +1.16 | +5.66 | 1.82 | +0.375 |
| C2_Base | 2026 | 16 | +0.64 | +2.27 | 2.46 | +0.131 |
| C2_BE1R | 2022 | 20 | +0.62 | +2.68 | 3.56 | +0.137 |
| C2_BE1R | 2023 | 11 | +1.22 | +5.33 | 0.99 | +0.479 |
| C2_BE1R | 2024 | 18 | +0.81 | +4.11 | 1.58 | +0.232 |
| C2_BE1R | 2025 | 15 | +1.16 | +5.66 | 1.82 | +0.375 |
| C2_BE1R | 2026 | 16 | +0.64 | +2.27 | 2.46 | +0.131 |
| C2_Trail_Fast | 2022 | 20 | +0.68 | +2.54 | 1.97 | +0.129 |
| C2_Trail_Fast | 2023 | 12 | +0.69 | +2.21 | 1.36 | +0.186 |
| C2_Trail_Fast | 2024 | 19 | +0.01 | -0.01 | 2.67 | +0.002 |
| C2_Trail_Fast | 2025 | 15 | +1.03 | +4.91 | 2.32 | +0.327 |
| C2_Trail_Fast | 2026 | 16 | -0.25 | -0.65 | 2.79 | -0.035 |
| C2_FriNight_Weekend | 2022 | 22 | +0.85 | +3.86 | 3.98 | +0.177 |
| C2_FriNight_Weekend | 2023 | 14 | +0.84 | +4.11 | 2.35 | +0.296 |
| C2_FriNight_Weekend | 2024 | 22 | +0.73 | +3.68 | 2.94 | +0.171 |
| C2_FriNight_Weekend | 2025 | 21 | +1.20 | +7.64 | 3.80 | +0.360 |
| C2_FriNight_Weekend | 2026 | 20 | +0.77 | +3.88 | 4.16 | +0.178 |
| C2_Intraday_M15_BTC | 2022 | 393 | -3.99 | -52.70 | 53.40 | -0.186 |
| C2_Intraday_M15_BTC | 2023 | 414 | -2.26 | -44.50 | 47.68 | -0.137 |
| C2_Intraday_M15_BTC | 2024 | 431 | -2.99 | -42.17 | 43.42 | -0.121 |
| C2_Intraday_M15_BTC | 2025 | 446 | -6.30 | -76.79 | 77.52 | -0.320 |
| C2_Intraday_M15_BTC | 2026 | 392 | -5.27 | -78.09 | 78.52 | -0.341 |
| C2_Intraday_M15_ETH | 2022 | 393 | -1.96 | -41.01 | 41.80 | -0.126 |
| C2_Intraday_M15_ETH | 2023 | 417 | -3.63 | -56.21 | 58.18 | -0.193 |
| C2_Intraday_M15_ETH | 2024 | 430 | -1.78 | -30.64 | 31.85 | -0.079 |
| C2_Intraday_M15_ETH | 2025 | 407 | -7.14 | -76.98 | 79.53 | -0.354 |
| C2_Intraday_M15_ETH | 2026 | 367 | -6.53 | -90.40 | 89.35 | -0.562 |

---

## 3. HOLDOUT Gap-Through SL Stress (`1x / 2x / 3x_GapSL`)

| Variant | Stress | N | Gap-SL Hits (HOLDOUT) | WR% | PF | ExpR | Sharpe | CAGR% | MaxDD% |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C2_Base | 1x_GapSL | 22 | 1 | 45.5 | 1.48 | +0.139 | +0.64 | +2.14 | 2.54 |
| C2_Base | 2x_GapSL | 22 | 1 | 45.5 | 1.29 | +0.091 | +0.42 | +1.38 | 2.76 |
| C2_Base | 3x_GapSL | 22 | 1 | 40.9 | 1.13 | +0.043 | +0.20 | +0.62 | 2.98 |
| C2_BE1R | 1x_GapSL | 22 | 1 | 45.5 | 1.48 | +0.139 | +0.64 | +2.14 | 2.54 |
| C2_BE1R | 2x_GapSL | 22 | 1 | 45.5 | 1.29 | +0.091 | +0.42 | +1.38 | 2.76 |
| C2_BE1R | 3x_GapSL | 22 | 1 | 40.9 | 1.13 | +0.043 | +0.20 | +0.62 | 2.98 |
| C2_Trail_Fast | 1x_GapSL | 22 | 2 | 45.5 | 1.16 | +0.043 | +0.24 | +0.64 | 2.98 |
| C2_Trail_Fast | 2x_GapSL | 22 | 2 | 45.5 | 0.98 | -0.007 | -0.04 | -0.14 | 3.54 |
| C2_Trail_Fast | 3x_GapSL | 22 | 2 | 40.9 | 0.83 | -0.057 | -0.31 | -0.92 | 4.10 |
| C2_FriNight_Weekend | 1x_GapSL | 27 | 1 | 48.1 | 1.88 | +0.249 | +1.02 | +4.78 | 4.27 |
| C2_FriNight_Weekend | 2x_GapSL | 27 | 1 | 48.1 | 1.65 | +0.201 | +0.83 | +3.83 | 4.58 |
| C2_FriNight_Weekend | 3x_GapSL | 27 | 1 | 44.4 | 1.46 | +0.154 | +0.63 | +2.88 | 4.90 |
| C2_Intraday_M15_BTC | 1x_GapSL | 611 | 50 | 18.7 | 0.29 | -0.541 | -8.92 | -90.80 | 96.87 |
| C2_Intraday_M15_BTC | 2x_GapSL | 611 | 50 | 12.8 | 0.14 | -1.008 | -12.99 | -98.82 | 99.82 |
| C2_Intraday_M15_BTC | 3x_GapSL | 611 | 50 | 9.5 | 0.08 | -1.474 | -14.80 | -99.85 | 99.99 |
| C2_Intraday_M15_ETH | 1x_GapSL | 560 | 46 | 20.5 | 0.20 | -0.798 | -10.61 | -96.03 | 98.95 |
| C2_Intraday_M15_ETH | 2x_GapSL | 560 | 46 | 10.4 | 0.07 | -1.586 | -14.09 | -99.84 | 99.99 |
| C2_Intraday_M15_ETH | 3x_GapSL | 560 | 46 | 6.1 | 0.03 | -2.374 | -15.19 | -99.99 | 100.00 |

---

## 4. Deflated Sharpe Ratio (DSR) & Top-N Trade Concentration (HOLDOUT)

### 4A. DSR (`N=45` = 40 MT5 + 5 Refinements; `N=40` shown for baseline comparison)
| Variant | T_bars | SR_ann | Skew | Kurt | SR*_emp (N=45) | DSR_emp (N=45) | DSR_H0 (N=45) | DSR_emp (N=40) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C2_Base | 3084 | +0.94 | +14.07 | 375.65 | +3.44 | 0.0003 | 0.0995 | 0.1151 |
| C2_BE1R | 3084 | +0.94 | +14.07 | 375.65 | +3.44 | 0.0003 | 0.0995 | 0.1151 |
| C2_Trail_Fast | 3084 | +0.72 | +18.13 | 547.91 | +3.44 | 0.0001 | 0.0562 | 0.0664 |
| C2_FriNight_Weekend | 3084 | +1.20 | +20.70 | 608.90 | +3.44 | 0.0002 | 0.1397 | 0.1624 |
| C2_Intraday_M15_BTC | 49253 | -5.83 | +22.99 | 1570.65 | +3.44 | 0.0000 | 0.0000 | 0.0000 |
| C2_Intraday_M15_ETH | 49252 | -6.59 | +41.17 | 4923.51 | +3.44 | 0.0000 | 0.0000 | 0.0000 |

### 4B. Top-N Trade Concentration (HOLDOUT `>= 2025-07-01`)
| Variant | N_HOLDOUT | Total R | Top-1 R | Top-1 % | Top-3 R | Top-3 % | Sharpe ex-Top1 | ExpR ex-Top1 | Sharpe ex-Top3 | ExpR ex-Top3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C2_Base | 22 | +5.139 | +2.174 | 42.3% | +5.671 | 110.3% | +0.62 | +0.141 | -0.14 | -0.028 |
| C2_BE1R | 22 | +5.139 | +2.174 | 42.3% | +5.671 | 110.3% | +0.62 | +0.141 | -0.14 | -0.028 |
| C2_Trail_Fast | 22 | +3.537 | +2.424 | 68.5% | +5.517 | 156.0% | +0.28 | +0.053 | -0.67 | -0.104 |
| C2_FriNight_Weekend | 27 | +9.416 | +4.045 | 43.0% | +9.317 | 98.9% | +0.86 | +0.207 | +0.02 | +0.004 |
| C2_Intraday_M15_BTC | 611 | -217.961 | +11.733 | -5.4% | +26.679 | -12.2% | -6.61 | -0.377 | -7.56 | -0.402 |
| C2_Intraday_M15_ETH | 560 | -279.916 | +19.632 | -7.0% | +34.838 | -12.4% | -8.43 | -0.536 | -9.60 | -0.565 |

---

## 5. Diagnosis & Next Methodology

1. **M15 Weekend Scalping (`C2_Intraday_M15_BTC` / `ETH`)**: BTC M15 IS ExpR=`-0.166` / VALID ExpR=`-0.169`; ETH M15 IS ExpR=`-0.161` / VALID ExpR=`-0.163`. High-frequency M15 Donch20 weekend scalping fails IS/VALID under realistic 1.0x MT5 spread+slippage.
2. **BE1R (`C2_BE1R`) & Tighter Trail (`C2_Trail_Fast`)**: HOLDOUT Sharpe changes from `+0.94` (`C2_Base`) to `+0.94` (`C2_BE1R`) and `+0.72` (`C2_Trail_Fast`). Top-3 concentration moves from `110.3%` to `110.3%` (`BE1R`) and `156.0%` (`Trail_Fast`).
3. **Friday Night Extension (`C2_FriNight_Weekend`)**: HOLDOUT N increases from `22` to `27`, Sharpe=`+1.20`, DSR_emp(N=45)=`0.0002` vs `0.0003` (`C2_Base`).
4. **Next Methodology**: Keep `C2` strictly at `H4` (avoid M15 spread drag); if deploying `C2`, treat it as a low-frequency satellite sleeve (`1%` risk per trade, `MaxDD <= 3.6%`) or combine orthogonal weekend/trend sleeves at the portfolio level rather than forcing more trades out of a 2-day/week breakout.
