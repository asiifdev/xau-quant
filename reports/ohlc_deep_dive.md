# OHLC Deep-Dive Report (EXP-005 Audit, EXP-003 Causal HMM, EXP-004 Compression->Expansion)

Chronological splits (zero lookahead): `IS < 2024-01-01` | `VALID 2024-01-01..2025-06-30` | `HOLDOUT >= 2025-07-01`.
Cost model: `spread_eff * point * 1.15 / ATR14` (15% slippage).

---
## 1. EXP-005 Audit: H1 Cross-Asset Lead-Lag (Continuous vs Reopen/Gap Hours)

Bonferroni threshold for 8 pairs x 2 regimes = 16 tests: `alpha = 0.05 / 16 = 0.003125` (per-regime 8 tests: `0.00625`).
`Net R (O->C)` is executable at target bar `t` open; `Net R (C->C)` includes overnight/weekend gap on reopen bars.

| Pair | Regime | Split | N | Lag-1 Corr | Corr p-val | Net R (O->C) | t (O->C) | p (O->C) | Net R (C->C) |
|------|--------|-------|---|------------|------------|--------------|----------|----------|--------------|
| BTCUSD->USA100 | Continuous | IS | 11736 | +0.2779 | 3.62e-207 | +0.1309 | +14.62 | 5.74e-48 | +0.1310 |
| BTCUSD->USA100 | Continuous | VALID | 8403 | +0.1566 | 2.69e-47 | +0.0763 | +7.40 | 1.50e-13 | +0.0769 |
| BTCUSD->USA100 | Continuous | HOLDOUT | 7927 | +0.0270 | 1.64e-02 | -0.0083 | -0.86 | 3.89e-01 | -0.0084 |
| BTCUSD->USA100 | Reopen/Gap | IS | 539 | +0.1662 | 1.06e-04 | +0.0183 | +1.09 | 2.78e-01 | +0.0415 |
| BTCUSD->USA100 | Reopen/Gap | VALID | 387 | +0.1332 | 8.68e-03 | +0.0307 | +1.22 | 2.24e-01 | +0.0594 |
| BTCUSD->USA100 | Reopen/Gap | HOLDOUT | 369 | +0.2105 | 4.58e-05 | -0.0216 | -0.78 | 4.37e-01 | +0.0724 |
| BTCUSD->USA500 | Continuous | IS | 11740 | +0.2788 | 1.61e-208 | +0.1323 | +15.24 | 6.29e-52 | +0.1329 |
| BTCUSD->USA500 | Continuous | VALID | 8401 | +0.1380 | 5.32e-37 | +0.0487 | +4.62 | 3.96e-06 | +0.0498 |
| BTCUSD->USA500 | Continuous | HOLDOUT | 7928 | +0.0326 | 3.71e-03 | -0.0266 | -2.77 | 5.66e-03 | -0.0267 |
| BTCUSD->USA500 | Reopen/Gap | IS | 537 | +0.1333 | 1.96e-03 | +0.0156 | +0.98 | 3.29e-01 | +0.0440 |
| BTCUSD->USA500 | Reopen/Gap | VALID | 388 | +0.1299 | 1.05e-02 | +0.0190 | +0.79 | 4.30e-01 | +0.0352 |
| BTCUSD->USA500 | Reopen/Gap | HOLDOUT | 371 | +0.2357 | 4.43e-06 | -0.0341 | -1.27 | 2.03e-01 | +0.0637 |
| BTCUSD->GER40 | Continuous | IS | 7347 | +0.2538 | 2.27e-108 | +0.1005 | +12.68 | 1.83e-36 | +0.1008 |
| BTCUSD->GER40 | Continuous | VALID | 4962 | +0.0958 | 1.33e-11 | +0.0342 | +3.47 | 5.30e-04 | +0.0338 |
| BTCUSD->GER40 | Continuous | HOLDOUT | 6802 | +0.0066 | 5.84e-01 | -0.0259 | -2.88 | 4.04e-03 | -0.0253 |
| BTCUSD->GER40 | Reopen/Gap | IS | 535 | +0.2242 | 1.61e-07 | +0.0492 | +2.11 | 3.53e-02 | +0.1534 |
| BTCUSD->GER40 | Reopen/Gap | VALID | 379 | +0.0899 | 8.06e-02 | +0.0093 | +0.29 | 7.74e-01 | +0.1345 |
| BTCUSD->GER40 | Reopen/Gap | HOLDOUT | 360 | +0.1600 | 2.33e-03 | -0.0691 | -4.17 | 3.88e-05 | +0.0574 |
| BTCUSD->GBPJPY | Continuous | IS | 12877 | +0.0858 | 1.81e-22 | -0.0924 | -14.00 | 3.09e-44 | -0.0926 |
| BTCUSD->GBPJPY | Continuous | VALID | 9217 | +0.0576 | 3.21e-08 | -0.1115 | -13.87 | 2.48e-43 | -0.1118 |
| BTCUSD->GBPJPY | Continuous | HOLDOUT | 8656 | -0.0117 | 2.77e-01 | -0.1913 | -24.39 | 3.67e-127 | -0.1916 |
| BTCUSD->GBPJPY | Reopen/Gap | IS | 109 | +0.1414 | 1.43e-01 | -0.6928 | -11.68 | 6.98e-21 | -0.6134 |
| BTCUSD->GBPJPY | Reopen/Gap | VALID | 81 | +0.1914 | 8.70e-02 | -0.4120 | -6.58 | 4.52e-09 | -0.3150 |
| BTCUSD->GBPJPY | Reopen/Gap | HOLDOUT | 75 | +0.0778 | 5.07e-01 | -0.6502 | -6.54 | 7.04e-09 | -0.3081 |
| ETHUSD->USA100 | Continuous | IS | 11736 | +0.2793 | 2.75e-209 | +0.1119 | +12.46 | 2.09e-35 | +0.1120 |
| ETHUSD->USA100 | Continuous | VALID | 8400 | +0.1207 | 1.19e-28 | +0.0653 | +6.33 | 2.58e-10 | +0.0656 |
| ETHUSD->USA100 | Continuous | HOLDOUT | 7925 | +0.0232 | 3.90e-02 | -0.0221 | -2.28 | 2.24e-02 | -0.0220 |
| ETHUSD->USA100 | Reopen/Gap | IS | 539 | +0.1681 | 8.77e-05 | +0.0013 | +0.08 | 9.39e-01 | +0.0121 |
| ETHUSD->USA100 | Reopen/Gap | VALID | 385 | +0.1435 | 4.79e-03 | +0.0226 | +0.89 | 3.72e-01 | +0.1013 |
| ETHUSD->USA100 | Reopen/Gap | HOLDOUT | 368 | +0.1554 | 2.79e-03 | -0.0382 | -1.38 | 1.70e-01 | +0.0715 |
| ETHUSD->USA500 | Continuous | IS | 11740 | +0.2781 | 1.65e-207 | +0.1149 | +13.18 | 2.26e-39 | +0.1154 |
| ETHUSD->USA500 | Continuous | VALID | 8398 | +0.1048 | 5.94e-22 | +0.0442 | +4.19 | 2.76e-05 | +0.0447 |
| ETHUSD->USA500 | Continuous | HOLDOUT | 7926 | +0.0315 | 5.05e-03 | -0.0377 | -3.92 | 8.93e-05 | -0.0377 |
| ETHUSD->USA500 | Reopen/Gap | IS | 537 | +0.1394 | 1.20e-03 | -0.0020 | -0.12 | 9.02e-01 | +0.0143 |
| ETHUSD->USA500 | Reopen/Gap | VALID | 386 | +0.1298 | 1.07e-02 | +0.0151 | +0.63 | 5.31e-01 | +0.0785 |
| ETHUSD->USA500 | Reopen/Gap | HOLDOUT | 370 | +0.1669 | 1.27e-03 | -0.0543 | -2.03 | 4.33e-02 | +0.0568 |
| ETHUSD->GER40 | Continuous | IS | 7348 | +0.2496 | 8.95e-105 | +0.0955 | +12.03 | 4.85e-33 | +0.0959 |
| ETHUSD->GER40 | Continuous | VALID | 4959 | +0.0678 | 1.79e-06 | +0.0324 | +3.29 | 9.94e-04 | +0.0321 |
| ETHUSD->GER40 | Continuous | HOLDOUT | 6801 | +0.0058 | 6.32e-01 | -0.0387 | -4.30 | 1.76e-05 | -0.0382 |
| ETHUSD->GER40 | Reopen/Gap | IS | 534 | +0.2097 | 1.01e-06 | +0.0068 | +0.29 | 7.73e-01 | +0.1710 |
| ETHUSD->GER40 | Reopen/Gap | VALID | 379 | +0.0895 | 8.18e-02 | +0.0429 | +1.33 | 1.83e-01 | +0.0399 |
| ETHUSD->GER40 | Reopen/Gap | HOLDOUT | 359 | +0.1663 | 1.57e-03 | -0.0888 | -5.32 | 1.84e-07 | +0.0480 |
| ETHUSD->GBPJPY | Continuous | IS | 12877 | +0.0814 | 2.25e-20 | -0.0959 | -14.53 | 1.89e-47 | -0.0959 |
| ETHUSD->GBPJPY | Continuous | VALID | 9212 | +0.0514 | 7.98e-07 | -0.1136 | -14.14 | 6.32e-45 | -0.1140 |
| ETHUSD->GBPJPY | Continuous | HOLDOUT | 8653 | -0.0064 | 5.50e-01 | -0.1889 | -24.10 | 3.11e-124 | -0.1883 |
| ETHUSD->GBPJPY | Reopen/Gap | IS | 109 | +0.1103 | 2.54e-01 | -0.7169 | -12.92 | 1.17e-23 | -0.6976 |
| ETHUSD->GBPJPY | Reopen/Gap | VALID | 81 | +0.4127 | 1.29e-04 | -0.4536 | -7.51 | 7.28e-11 | -0.1945 |
| ETHUSD->GBPJPY | Reopen/Gap | HOLDOUT | 75 | +0.0438 | 7.09e-01 | -0.6290 | -6.29 | 2.01e-08 | -0.4336 |

---
## 2. EXP-003: Causal HMM Regime Detection (H1)

Features: `log_ret`, `realized_vol_20`, `range/ATR14` (standardized on IS only). Models fit on IS only; decoded strictly causally via forward-only filtering `P(S_t | X_{1:t})`.

### 2.1 State Occupancy, Return & Volatility Separation

| Sym | K | State | Split | Occ % | Mean Ret (bps) | RVol20 (%) |
|-----|---|-------|-------|-------|----------------|------------|
| XAUUSD | 2 | 0 | IS | 67.8% | +0.02 | 0.137% |
| XAUUSD | 2 | 1 | IS | 32.2% | +0.31 | 0.228% |
| XAUUSD | 2 | 0 | VALID | 62.0% | +0.91 | 0.145% |
| XAUUSD | 2 | 1 | VALID | 38.0% | -0.08 | 0.252% |
| XAUUSD | 2 | 0 | HOLDOUT | 26.1% | +0.52 | 0.161% |
| XAUUSD | 2 | 1 | HOLDOUT | 73.9% | -0.07 | 0.333% |
| XAUUSD | 3 | 0 | IS | 45.7% | +6.76 | 0.134% |
| XAUUSD | 3 | 1 | IS | 29.9% | -11.01 | 0.141% |
| XAUUSD | 3 | 2 | IS | 24.4% | +1.32 | 0.258% |
| XAUUSD | 3 | 0 | VALID | 42.6% | +8.15 | 0.143% |
| XAUUSD | 3 | 1 | VALID | 26.4% | -11.31 | 0.149% |
| XAUUSD | 3 | 2 | VALID | 31.0% | +0.18 | 0.277% |
| XAUUSD | 3 | 0 | HOLDOUT | 16.3% | +10.35 | 0.158% |
| XAUUSD | 3 | 1 | HOLDOUT | 12.5% | -12.65 | 0.163% |
| XAUUSD | 3 | 2 | HOLDOUT | 71.2% | -0.02 | 0.340% |
| GER40 | 2 | 0 | IS | 61.8% | +0.12 | 0.187% |
| GER40 | 2 | 1 | IS | 38.2% | +0.10 | 0.412% |
| GER40 | 2 | 0 | VALID | 81.1% | +0.91 | 0.174% |
| GER40 | 2 | 1 | VALID | 18.9% | -0.38 | 0.437% |
| GER40 | 2 | 0 | HOLDOUT | 84.7% | -0.13 | 0.166% |
| GER40 | 2 | 1 | HOLDOUT | 15.3% | +1.17 | 0.379% |
| GER40 | 3 | 0 | IS | 35.9% | +0.21 | 0.152% |
| GER40 | 3 | 1 | IS | 35.4% | -0.09 | 0.250% |
| GER40 | 3 | 2 | IS | 28.6% | +0.24 | 0.452% |
| GER40 | 3 | 0 | VALID | 55.8% | +1.19 | 0.148% |
| GER40 | 3 | 1 | VALID | 31.4% | +0.75 | 0.245% |
| GER40 | 3 | 2 | VALID | 12.8% | -1.80 | 0.506% |
| GER40 | 3 | 0 | HOLDOUT | 64.4% | +0.16 | 0.146% |
| GER40 | 3 | 1 | HOLDOUT | 25.2% | -0.54 | 0.242% |
| GER40 | 3 | 2 | HOLDOUT | 10.4% | +1.01 | 0.419% |
| USA100 | 2 | 0 | IS | 56.9% | +1.09 | 0.225% |
| USA100 | 2 | 1 | IS | 43.1% | -1.35 | 0.393% |
| USA100 | 2 | 0 | VALID | 71.1% | +1.14 | 0.194% |
| USA100 | 2 | 1 | VALID | 28.9% | -1.63 | 0.338% |
| USA100 | 2 | 0 | HOLDOUT | 73.3% | +0.97 | 0.195% |
| USA100 | 2 | 1 | HOLDOUT | 26.7% | -2.02 | 0.334% |
| USA100 | 3 | 0 | IS | 31.4% | +0.42 | 0.205% |
| USA100 | 3 | 1 | IS | 47.3% | +1.13 | 0.300% |
| USA100 | 3 | 2 | IS | 21.3% | -2.94 | 0.429% |
| USA100 | 3 | 0 | VALID | 44.8% | +0.75 | 0.179% |
| USA100 | 3 | 1 | VALID | 41.2% | +1.06 | 0.245% |
| USA100 | 3 | 2 | VALID | 14.0% | -3.11 | 0.388% |
| USA100 | 3 | 0 | HOLDOUT | 44.5% | +0.77 | 0.174% |
| USA100 | 3 | 1 | HOLDOUT | 43.1% | +0.47 | 0.251% |
| USA100 | 3 | 2 | HOLDOUT | 12.4% | -2.98 | 0.374% |
| BTCUSD | 2 | 0 | IS | 70.0% | +0.57 | 0.380% |
| BTCUSD | 2 | 1 | IS | 30.0% | -1.77 | 0.767% |
| BTCUSD | 2 | 0 | VALID | 71.1% | +1.17 | 0.399% |
| BTCUSD | 2 | 1 | VALID | 28.9% | -0.43 | 0.708% |
| BTCUSD | 2 | 0 | HOLDOUT | 80.0% | +0.06 | 0.349% |
| BTCUSD | 2 | 1 | HOLDOUT | 20.0% | -2.60 | 0.585% |
| BTCUSD | 3 | 0 | IS | 38.2% | -0.03 | 0.246% |
| BTCUSD | 3 | 1 | IS | 41.4% | +0.65 | 0.550% |
| BTCUSD | 3 | 2 | IS | 20.5% | -1.90 | 0.852% |
| BTCUSD | 3 | 0 | VALID | 34.5% | +0.30 | 0.268% |
| BTCUSD | 3 | 1 | VALID | 46.8% | +1.62 | 0.536% |
| BTCUSD | 3 | 2 | VALID | 18.8% | -0.83 | 0.775% |
| BTCUSD | 3 | 0 | HOLDOUT | 50.7% | -0.24 | 0.250% |
| BTCUSD | 3 | 1 | HOLDOUT | 36.6% | +0.14 | 0.515% |
| BTCUSD | 3 | 2 | HOLDOUT | 12.7% | -3.16 | 0.637% |
| EURUSD | 2 | 0 | IS | 65.7% | -0.15 | 0.085% |
| EURUSD | 2 | 1 | IS | 34.3% | +0.24 | 0.150% |
| EURUSD | 2 | 0 | VALID | 80.3% | +0.05 | 0.071% |
| EURUSD | 2 | 1 | VALID | 19.7% | +0.15 | 0.137% |
| EURUSD | 2 | 0 | HOLDOUT | 89.4% | -0.22 | 0.065% |
| EURUSD | 2 | 1 | HOLDOUT | 10.6% | +1.10 | 0.114% |
| EURUSD | 3 | 0 | IS | 35.3% | -0.07 | 0.076% |
| EURUSD | 3 | 1 | IS | 39.4% | -0.01 | 0.095% |
| EURUSD | 3 | 2 | IS | 25.4% | +0.03 | 0.169% |
| EURUSD | 3 | 0 | VALID | 44.1% | +0.17 | 0.065% |
| EURUSD | 3 | 1 | VALID | 43.4% | +0.01 | 0.081% |
| EURUSD | 3 | 2 | VALID | 12.4% | -0.06 | 0.167% |
| EURUSD | 3 | 0 | HOLDOUT | 51.7% | -0.14 | 0.060% |
| EURUSD | 3 | 1 | HOLDOUT | 42.9% | -0.03 | 0.073% |
| EURUSD | 3 | 2 | HOLDOUT | 5.4% | +0.09 | 0.147% |

### 2.2 Regime-Conditioned 1-Bar Strategies (VALID & HOLDOUT)

Bonferroni threshold for 5 symbols x 2 K x 4 rules = 40 tests: `alpha = 0.05 / 40 = 0.00125`.

| Sym | K | Rule | Split | N | Win Rate | Net R | t-stat | p-val |
|-----|---|------|-------|---|----------|-------|--------|-------|
| XAUUSD | 2 | LowVol_MR | VALID | 5448 | 44.3% | -0.0698 | -6.70 | 2.26e-11 |
| XAUUSD | 2 | LowVol_MR | HOLDOUT | 2162 | 49.7% | -0.0128 | -0.77 | 4.41e-01 |
| XAUUSD | 2 | LowVol_MOM | VALID | 5448 | 44.5% | -0.0624 | -5.99 | 2.19e-09 |
| XAUUSD | 2 | LowVol_MOM | HOLDOUT | 2162 | 43.7% | -0.0647 | -3.89 | 1.01e-04 |
| XAUUSD | 2 | HighVol_MR | VALID | 3349 | 47.5% | -0.0404 | -2.98 | 2.92e-03 |
| XAUUSD | 2 | HighVol_MR | HOLDOUT | 6133 | 48.5% | -0.0232 | -2.54 | 1.10e-02 |
| XAUUSD | 2 | HighVol_MOM | VALID | 3349 | 46.1% | -0.0449 | -3.32 | 9.18e-04 |
| XAUUSD | 2 | HighVol_MOM | HOLDOUT | 6133 | 48.2% | -0.0201 | -2.21 | 2.74e-02 |
| XAUUSD | 3 | LowVol_MR | VALID | 3737 | 41.8% | -0.0932 | -7.44 | 1.21e-13 |
| XAUUSD | 3 | LowVol_MR | HOLDOUT | 1350 | 47.3% | -0.0635 | -2.84 | 4.55e-03 |
| XAUUSD | 3 | LowVol_MOM | VALID | 3737 | 46.6% | -0.0403 | -3.22 | 1.30e-03 |
| XAUUSD | 3 | LowVol_MOM | HOLDOUT | 1350 | 46.3% | -0.0152 | -0.68 | 4.96e-01 |
| XAUUSD | 3 | HighVol_MR | VALID | 2730 | 47.6% | -0.0293 | -2.12 | 3.45e-02 |
| XAUUSD | 3 | HighVol_MR | HOLDOUT | 5905 | 49.0% | -0.0152 | -1.68 | 9.29e-02 |
| XAUUSD | 3 | HighVol_MOM | VALID | 2730 | 45.8% | -0.0474 | -3.42 | 6.37e-04 |
| XAUUSD | 3 | HighVol_MOM | HOLDOUT | 5905 | 47.8% | -0.0268 | -2.97 | 2.95e-03 |
| GER40 | 2 | LowVol_MR | VALID | 4275 | 47.7% | -0.0348 | -3.25 | 1.15e-03 |
| GER40 | 2 | LowVol_MR | HOLDOUT | 6010 | 44.6% | -0.0528 | -5.53 | 3.33e-08 |
| GER40 | 2 | LowVol_MOM | VALID | 4275 | 48.2% | -0.0118 | -1.11 | 2.69e-01 |
| GER40 | 2 | LowVol_MOM | HOLDOUT | 6010 | 45.7% | -0.0337 | -3.52 | 4.31e-04 |
| GER40 | 2 | HighVol_MR | VALID | 1006 | 50.3% | -0.0394 | -1.87 | 6.21e-02 |
| GER40 | 2 | HighVol_MR | HOLDOUT | 1087 | 47.8% | -0.0172 | -0.87 | 3.84e-01 |
| GER40 | 2 | HighVol_MOM | VALID | 1006 | 47.3% | +0.0107 | +0.51 | 6.11e-01 |
| GER40 | 2 | HighVol_MOM | HOLDOUT | 1087 | 46.9% | -0.0328 | -1.67 | 9.62e-02 |
| GER40 | 3 | LowVol_MR | VALID | 2934 | 48.2% | -0.0330 | -2.48 | 1.34e-02 |
| GER40 | 3 | LowVol_MR | HOLDOUT | 4564 | 44.9% | -0.0443 | -4.00 | 6.38e-05 |
| GER40 | 3 | LowVol_MOM | VALID | 2934 | 47.4% | -0.0168 | -1.26 | 2.08e-01 |
| GER40 | 3 | LowVol_MOM | HOLDOUT | 4564 | 44.7% | -0.0479 | -4.32 | 1.56e-05 |
| GER40 | 3 | HighVol_MR | VALID | 678 | 50.6% | -0.0406 | -1.56 | 1.19e-01 |
| GER40 | 3 | HighVol_MR | HOLDOUT | 740 | 47.3% | -0.0214 | -0.85 | 3.94e-01 |
| GER40 | 3 | HighVol_MOM | VALID | 678 | 46.9% | +0.0145 | +0.56 | 5.78e-01 |
| GER40 | 3 | HighVol_MOM | HOLDOUT | 740 | 47.6% | -0.0256 | -1.02 | 3.08e-01 |
| USA100 | 2 | LowVol_MR | VALID | 6221 | 48.0% | -0.0375 | -3.59 | 3.36e-04 |
| USA100 | 2 | LowVol_MR | HOLDOUT | 6064 | 46.8% | -0.0326 | -3.36 | 7.86e-04 |
| USA100 | 2 | LowVol_MOM | VALID | 6221 | 45.0% | -0.0363 | -3.48 | 5.06e-04 |
| USA100 | 2 | LowVol_MOM | HOLDOUT | 6064 | 47.2% | -0.0362 | -3.73 | 1.94e-04 |
| USA100 | 2 | HighVol_MR | VALID | 2537 | 48.8% | -0.0545 | -2.35 | 1.90e-02 |
| USA100 | 2 | HighVol_MR | HOLDOUT | 2211 | 47.6% | -0.0326 | -1.43 | 1.52e-01 |
| USA100 | 2 | HighVol_MOM | VALID | 2537 | 48.4% | -0.0024 | -0.10 | 9.18e-01 |
| USA100 | 2 | HighVol_MOM | HOLDOUT | 2211 | 49.8% | -0.0166 | -0.73 | 4.66e-01 |
| USA100 | 3 | LowVol_MR | VALID | 3911 | 46.5% | -0.0334 | -3.12 | 1.81e-03 |
| USA100 | 3 | LowVol_MR | HOLDOUT | 3680 | 46.5% | -0.0272 | -2.49 | 1.27e-02 |
| USA100 | 3 | LowVol_MOM | VALID | 3911 | 45.1% | -0.0408 | -3.81 | 1.41e-04 |
| USA100 | 3 | LowVol_MOM | HOLDOUT | 3680 | 46.5% | -0.0462 | -4.23 | 2.44e-05 |
| USA100 | 3 | HighVol_MR | VALID | 1233 | 50.1% | -0.0466 | -1.26 | 2.07e-01 |
| USA100 | 3 | HighVol_MR | HOLDOUT | 1028 | 48.8% | -0.0216 | -0.58 | 5.63e-01 |
| USA100 | 3 | HighVol_MOM | VALID | 1233 | 47.6% | -0.0099 | -0.27 | 7.88e-01 |
| USA100 | 3 | HighVol_MOM | HOLDOUT | 1028 | 48.8% | -0.0272 | -0.73 | 4.66e-01 |
| BTCUSD | 2 | LowVol_MR | VALID | 9328 | 47.0% | -0.0572 | -7.76 | 9.42e-15 |
| BTCUSD | 2 | LowVol_MR | HOLDOUT | 9823 | 38.0% | -0.1804 | -24.51 | 8.72e-129 |
| BTCUSD | 2 | LowVol_MOM | VALID | 9328 | 43.5% | -0.0766 | -10.46 | 1.91e-25 |
| BTCUSD | 2 | LowVol_MOM | HOLDOUT | 9823 | 34.9% | -0.1834 | -24.98 | 1.34e-133 |
| BTCUSD | 2 | HighVol_MR | VALID | 3793 | 52.0% | -0.0203 | -1.50 | 1.34e-01 |
| BTCUSD | 2 | HighVol_MR | HOLDOUT | 2457 | 44.0% | -0.1511 | -8.31 | 1.62e-16 |
| BTCUSD | 2 | HighVol_MOM | VALID | 3793 | 42.6% | -0.0638 | -4.72 | 2.45e-06 |
| BTCUSD | 2 | HighVol_MOM | HOLDOUT | 2457 | 41.0% | -0.1042 | -5.76 | 9.23e-09 |
| BTCUSD | 3 | LowVol_MR | VALID | 4520 | 45.7% | -0.1002 | -8.47 | 3.35e-17 |
| BTCUSD | 3 | LowVol_MR | HOLDOUT | 6231 | 36.4% | -0.2214 | -21.97 | 3.95e-103 |
| BTCUSD | 3 | LowVol_MOM | VALID | 4520 | 41.9% | -0.0910 | -7.75 | 1.15e-14 |
| BTCUSD | 3 | LowVol_MOM | HOLDOUT | 6231 | 33.4% | -0.2193 | -21.85 | 4.52e-102 |
| BTCUSD | 3 | HighVol_MR | VALID | 2464 | 52.2% | -0.0195 | -1.11 | 2.67e-01 |
| BTCUSD | 3 | HighVol_MR | HOLDOUT | 1560 | 44.9% | -0.1436 | -5.91 | 4.30e-09 |
| BTCUSD | 3 | HighVol_MOM | VALID | 2464 | 42.9% | -0.0594 | -3.40 | 6.88e-04 |
| BTCUSD | 3 | HighVol_MOM | HOLDOUT | 1560 | 41.2% | -0.0979 | -4.05 | 5.43e-05 |
| EURUSD | 2 | LowVol_MR | VALID | 7424 | 36.3% | -0.1678 | -17.02 | 9.80e-64 |
| EURUSD | 2 | LowVol_MR | HOLDOUT | 7741 | 36.1% | -0.1795 | -20.33 | 1.61e-89 |
| EURUSD | 2 | LowVol_MOM | VALID | 7424 | 33.6% | -0.2097 | -21.18 | 9.60e-97 |
| EURUSD | 2 | LowVol_MOM | HOLDOUT | 7741 | 35.2% | -0.2059 | -23.25 | 1.15e-115 |
| EURUSD | 2 | HighVol_MR | VALID | 1832 | 43.3% | -0.1085 | -5.35 | 9.69e-08 |
| EURUSD | 2 | HighVol_MR | HOLDOUT | 927 | 41.9% | -0.1471 | -5.55 | 3.79e-08 |
| EURUSD | 2 | HighVol_MOM | VALID | 1832 | 41.2% | -0.1358 | -6.68 | 3.13e-11 |
| EURUSD | 2 | HighVol_MOM | HOLDOUT | 927 | 42.0% | -0.1170 | -4.43 | 1.07e-05 |
| EURUSD | 3 | LowVol_MR | VALID | 4094 | 41.2% | -0.1626 | -9.33 | 1.69e-20 |
| EURUSD | 3 | LowVol_MR | HOLDOUT | 4495 | 39.6% | -0.1813 | -12.95 | 1.14e-37 |
| EURUSD | 3 | LowVol_MOM | VALID | 4094 | 39.3% | -0.2116 | -12.14 | 2.49e-33 |
| EURUSD | 3 | LowVol_MOM | HOLDOUT | 4495 | 38.7% | -0.1949 | -13.92 | 3.67e-43 |
| EURUSD | 3 | HighVol_MR | VALID | 1153 | 42.2% | -0.0990 | -4.61 | 4.47e-06 |
| EURUSD | 3 | HighVol_MR | HOLDOUT | 472 | 42.2% | -0.0929 | -2.78 | 5.62e-03 |
| EURUSD | 3 | HighVol_MOM | VALID | 1153 | 41.8% | -0.1021 | -4.73 | 2.48e-06 |
| EURUSD | 3 | HighVol_MOM | HOLDOUT | 472 | 41.5% | -0.1214 | -3.63 | 3.20e-04 |

---
## 3. EXP-004: Price Structure Compression -> Expansion (H1 & M15)

Compression: `ATR(6)/ATR(48) < IS_q20` (strictly IS 20th percentile). Expansion target: 4-bar `|close[t+4] - close[t]| / ATR14`.

### 3.1 Volatility Expansion Test

| TF | Sym | Split | IS_q20 | N_comp | Exp4 (Comp) | Exp4 (Non) | Ratio | MW p-val |
|----|-----|-------|--------|--------|-------------|------------|-------|----------|
| H1 | XAUUSD | IS | 0.672 | 2458 | 0.963 | 1.152 | 0.836 | 1.56e-02 |
| H1 | XAUUSD | VALID | 0.672 | 1434 | 1.029 | 1.112 | 0.926 | 1.70e-01 |
| H1 | XAUUSD | HOLDOUT | 0.672 | 810 | 1.188 | 1.067 | 1.114 | 8.45e-04 |
| H1 | GER40 | IS | 0.785 | 1573 | 1.222 | 1.069 | 1.143 | 3.53e-06 |
| H1 | GER40 | VALID | 0.785 | 1117 | 1.288 | 1.088 | 1.183 | 4.59e-07 |
| H1 | GER40 | HOLDOUT | 0.785 | 2004 | 1.152 | 1.123 | 1.027 | 2.46e-01 |
| H1 | USA100 | IS | 0.562 | 2456 | 1.028 | 1.352 | 0.761 | 8.58e-09 |
| H1 | USA100 | VALID | 0.562 | 1664 | 1.149 | 1.289 | 0.892 | 4.74e-02 |
| H1 | USA100 | HOLDOUT | 0.562 | 988 | 1.178 | 1.197 | 0.985 | 4.75e-02 |
| H1 | BTCUSD | IS | 0.659 | 3659 | 0.961 | 1.024 | 0.938 | 5.01e-03 |
| H1 | BTCUSD | VALID | 0.659 | 2773 | 1.029 | 1.039 | 0.990 | 8.93e-02 |
| H1 | BTCUSD | HOLDOUT | 0.659 | 2354 | 1.017 | 1.067 | 0.953 | 3.66e-03 |
| H1 | EURUSD | IS | 0.615 | 2598 | 1.044 | 1.193 | 0.875 | 3.01e-01 |
| H1 | EURUSD | VALID | 0.615 | 1669 | 1.083 | 1.144 | 0.947 | 7.76e-01 |
| H1 | EURUSD | HOLDOUT | 0.615 | 969 | 1.008 | 1.102 | 0.915 | 4.64e-01 |
| M15 | XAUUSD | IS | 0.614 | 9829 | 1.027 | 1.090 | 0.943 | 2.42e-06 |
| M15 | XAUUSD | VALID | 0.614 | 5876 | 1.073 | 1.083 | 0.991 | 9.92e-04 |
| M15 | XAUUSD | HOLDOUT | 0.614 | 3531 | 1.156 | 1.062 | 1.089 | 1.81e-05 |
| M15 | GER40 | IS | 0.691 | 6293 | 1.376 | 1.121 | 1.227 | 3.16e-03 |
| M15 | GER40 | VALID | 0.691 | 4137 | 1.429 | 1.117 | 1.279 | 1.34e-01 |
| M15 | GER40 | HOLDOUT | 0.691 | 7842 | 1.156 | 1.137 | 1.016 | 2.60e-08 |
| M15 | USA100 | IS | 0.469 | 9841 | 0.918 | 1.214 | 0.756 | 9.24e-86 |
| M15 | USA100 | VALID | 0.469 | 6380 | 0.918 | 1.195 | 0.768 | 3.09e-47 |
| M15 | USA100 | HOLDOUT | 0.469 | 2595 | 0.983 | 1.133 | 0.867 | 6.46e-06 |
| M15 | BTCUSD | IS | 0.669 | 14659 | 1.011 | 1.027 | 0.985 | 2.32e-02 |
| M15 | BTCUSD | VALID | 0.669 | 9374 | 1.004 | 1.043 | 0.963 | 2.25e-02 |
| M15 | BTCUSD | HOLDOUT | 0.669 | 8669 | 1.043 | 1.078 | 0.967 | 3.25e-01 |
| M15 | EURUSD | IS | 0.580 | 10420 | 0.981 | 1.122 | 0.875 | 2.36e-36 |
| M15 | EURUSD | VALID | 0.580 | 6902 | 0.995 | 1.124 | 0.885 | 4.44e-23 |
| M15 | EURUSD | HOLDOUT | 0.580 | 4894 | 1.042 | 1.074 | 0.970 | 2.68e-05 |

### 3.2 Compressed 4-Bar Breakout Net Expectancy

Bonferroni threshold for 5 symbols x 2 TFs x 2 rules = 20 tests: `alpha = 0.05 / 20 = 0.0025`.

| TF | Sym | Rule | Split | N | Win Rate | Net R | t-stat | p-val |
|----|-----|------|-------|---|----------|-------|--------|-------|
| H1 | XAUUSD | Comp_Trend6 | IS | 2458 | 46.3% | -0.0836 | -3.00 | 2.73e-03 |
| H1 | XAUUSD | Comp_Donch6 | IS | 656 | 46.6% | -0.1283 | -2.02 | 4.41e-02 |
| H1 | XAUUSD | Comp_Trend6 | VALID | 1434 | 47.7% | +0.0087 | +0.23 | 8.21e-01 |
| H1 | XAUUSD | Comp_Donch6 | VALID | 439 | 48.7% | +0.0417 | +0.58 | 5.63e-01 |
| H1 | XAUUSD | Comp_Trend6 | HOLDOUT | 810 | 48.5% | -0.0709 | -1.25 | 2.12e-01 |
| H1 | XAUUSD | Comp_Donch6 | HOLDOUT | 235 | 52.3% | +0.0200 | +0.21 | 8.35e-01 |
| H1 | GER40 | Comp_Trend6 | IS | 1568 | 49.7% | -0.0345 | -0.87 | 3.85e-01 |
| H1 | GER40 | Comp_Donch6 | IS | 474 | 47.5% | -0.0547 | -0.80 | 4.21e-01 |
| H1 | GER40 | Comp_Trend6 | VALID | 1115 | 50.9% | +0.0594 | +1.20 | 2.31e-01 |
| H1 | GER40 | Comp_Donch6 | VALID | 377 | 50.1% | +0.0556 | +0.71 | 4.80e-01 |
| H1 | GER40 | Comp_Trend6 | HOLDOUT | 2001 | 47.9% | -0.1030 | -2.95 | 3.23e-03 |
| H1 | GER40 | Comp_Donch6 | HOLDOUT | 575 | 46.1% | -0.0961 | -1.27 | 2.05e-01 |
| H1 | USA100 | Comp_Trend6 | IS | 2450 | 48.8% | +0.0354 | +1.04 | 3.01e-01 |
| H1 | USA100 | Comp_Donch6 | IS | 678 | 53.2% | +0.1884 | +2.47 | 1.37e-02 |
| H1 | USA100 | Comp_Trend6 | VALID | 1660 | 48.4% | +0.0007 | +0.02 | 9.88e-01 |
| H1 | USA100 | Comp_Donch6 | VALID | 491 | 52.7% | +0.2053 | +2.25 | 2.50e-02 |
| H1 | USA100 | Comp_Trend6 | HOLDOUT | 988 | 50.1% | -0.0908 | -1.51 | 1.31e-01 |
| H1 | USA100 | Comp_Donch6 | HOLDOUT | 262 | 51.5% | -0.2158 | -1.57 | 1.18e-01 |
| H1 | BTCUSD | Comp_Trend6 | IS | 3655 | 42.5% | -0.0698 | -2.74 | 6.09e-03 |
| H1 | BTCUSD | Comp_Donch6 | IS | 651 | 37.9% | -0.1598 | -2.14 | 3.31e-02 |
| H1 | BTCUSD | Comp_Trend6 | VALID | 2773 | 45.5% | -0.0806 | -2.68 | 7.31e-03 |
| H1 | BTCUSD | Comp_Donch6 | VALID | 612 | 42.3% | -0.0513 | -0.67 | 5.06e-01 |
| H1 | BTCUSD | Comp_Trend6 | HOLDOUT | 2354 | 39.6% | -0.1544 | -4.85 | 1.28e-06 |
| H1 | BTCUSD | Comp_Donch6 | HOLDOUT | 470 | 42.1% | -0.1397 | -1.69 | 9.22e-02 |
| H1 | EURUSD | Comp_Trend6 | IS | 2589 | 44.0% | -0.2095 | -7.05 | 2.36e-12 |
| H1 | EURUSD | Comp_Donch6 | IS | 751 | 41.8% | -0.2075 | -3.17 | 1.61e-03 |
| H1 | EURUSD | Comp_Trend6 | VALID | 1662 | 39.2% | -0.2587 | -6.62 | 4.69e-11 |
| H1 | EURUSD | Comp_Donch6 | VALID | 431 | 44.5% | -0.1578 | -1.57 | 1.18e-01 |
| H1 | EURUSD | Comp_Trend6 | HOLDOUT | 961 | 43.7% | -0.1976 | -4.40 | 1.19e-05 |
| H1 | EURUSD | Comp_Donch6 | HOLDOUT | 252 | 45.2% | -0.2227 | -2.29 | 2.29e-02 |
| M15 | XAUUSD | Comp_Trend6 | IS | 9800 | 39.4% | -0.2604 | -17.05 | 3.14e-64 |
| M15 | XAUUSD | Comp_Donch6 | IS | 2240 | 41.4% | -0.2457 | -6.55 | 7.02e-11 |
| M15 | XAUUSD | Comp_Trend6 | VALID | 5863 | 42.1% | -0.2072 | -9.85 | 1.05e-22 |
| M15 | XAUUSD | Comp_Donch6 | VALID | 1385 | 40.1% | -0.2558 | -5.19 | 2.38e-07 |
| M15 | XAUUSD | Comp_Trend6 | HOLDOUT | 3531 | 46.5% | -0.0915 | -3.31 | 9.51e-04 |
| M15 | XAUUSD | Comp_Donch6 | HOLDOUT | 916 | 44.8% | -0.0593 | -0.93 | 3.54e-01 |
| M15 | GER40 | Comp_Trend6 | IS | 6215 | 46.9% | -0.0778 | -2.84 | 4.46e-03 |
| M15 | GER40 | Comp_Donch6 | IS | 1662 | 46.7% | -0.0942 | -1.54 | 1.25e-01 |
| M15 | GER40 | Comp_Trend6 | VALID | 4066 | 47.3% | +0.0114 | +0.32 | 7.48e-01 |
| M15 | GER40 | Comp_Donch6 | VALID | 992 | 50.0% | +0.1712 | +2.14 | 3.24e-02 |
| M15 | GER40 | Comp_Trend6 | HOLDOUT | 7762 | 43.9% | -0.1409 | -7.13 | 1.07e-12 |
| M15 | GER40 | Comp_Donch6 | HOLDOUT | 1825 | 42.7% | -0.2116 | -4.58 | 4.96e-06 |
| M15 | USA100 | Comp_Trend6 | IS | 9770 | 41.0% | -0.2042 | -15.39 | 8.10e-53 |
| M15 | USA100 | Comp_Donch6 | IS | 2137 | 41.3% | -0.2313 | -7.33 | 3.20e-13 |
| M15 | USA100 | Comp_Trend6 | VALID | 6348 | 45.1% | -0.1144 | -6.75 | 1.57e-11 |
| M15 | USA100 | Comp_Donch6 | VALID | 1457 | 42.6% | -0.1772 | -3.98 | 7.12e-05 |
| M15 | USA100 | Comp_Trend6 | HOLDOUT | 2588 | 45.9% | -0.1239 | -4.54 | 5.86e-06 |
| M15 | USA100 | Comp_Donch6 | HOLDOUT | 650 | 45.5% | -0.0877 | -1.49 | 1.35e-01 |
| M15 | BTCUSD | Comp_Trend6 | IS | 14644 | 44.2% | -0.1219 | -9.36 | 8.91e-21 |
| M15 | BTCUSD | Comp_Donch6 | IS | 3340 | 38.2% | -0.1712 | -5.10 | 3.65e-07 |
| M15 | BTCUSD | Comp_Trend6 | VALID | 9371 | 43.7% | -0.1477 | -9.65 | 6.21e-22 |
| M15 | BTCUSD | Comp_Donch6 | VALID | 2343 | 40.9% | -0.1369 | -3.90 | 9.87e-05 |
| M15 | BTCUSD | Comp_Trend6 | HOLDOUT | 8669 | 31.7% | -0.5531 | -32.96 | 1.36e-224 |
| M15 | BTCUSD | Comp_Donch6 | HOLDOUT | 2094 | 31.8% | -0.5516 | -13.24 | 1.67e-38 |
| M15 | EURUSD | Comp_Trend6 | IS | 10329 | 30.7% | -0.5715 | -38.64 | 3.26e-305 |
| M15 | EURUSD | Comp_Donch6 | IS | 2301 | 33.5% | -0.5453 | -14.72 | 6.45e-47 |
| M15 | EURUSD | Comp_Trend6 | VALID | 6843 | 24.4% | -0.8278 | -42.94 | 0.00e+00 |
| M15 | EURUSD | Comp_Donch6 | VALID | 1534 | 26.1% | -0.9189 | -18.52 | 3.12e-69 |
| M15 | EURUSD | Comp_Trend6 | HOLDOUT | 4839 | 26.6% | -0.8323 | -35.02 | 1.00e-239 |
| M15 | EURUSD | Comp_Donch6 | HOLDOUT | 1153 | 31.8% | -0.8047 | -14.70 | 6.13e-45 |
