# Phase 1B: Multi-Strategy Portfolio Integration, News-Blackout & Block Bootstrap

## 1. Setup & Alignment
- **Unified Daily Calendar**: `1207` synchronous D1 trading days (IS: `471`, VALID: `379`, HOLDOUT: `357`).
- **Splits (Zero Lookahead)**: `IS < 2024-01-01` | `VALID 2024-01-01..2025-06-30` | `HOLDOUT >= 2025-07-01`.
- **Trade-to-Daily MTM**: Bar-by-bar mark-to-market (`1%` equity risk per 1R; weekend BTCUSD bars rolled forward to next D1 trading day). Sum of bar MTM equals exact trade `net_r`.
- **News-Blackout Alignment**: `data/calendar.csv` (`currency=='USD' & importance==3`, N=`3628` events) converted from UTC Unix epoch to `Europe/Athens` (EET/EEST, UTC+2/+3) to match `*_M1.csv` broker server timestamps. Blocks new entries within `+/- 15` minutes.
- **Session/Spread Gate**: Blocks `XAUUSD H4` entries during rollover/reopen hour `{23, 00}` (per `reports/tick_microstructure.md`: hour `23` med spread `0.43` vs `0.36` normal; `GER40` `03..08` gate noted, though none of the 5 survivors trades `GER40`).

## 2. Individual Strategy Verification (1x Cost, Baseline)

### 2A. Trade-Level Replication Check vs v14
- Note on `USA100_H4_LogReg_L2`: `exp_ml_fusion.py` indexed `tb_long_exit_idx` in `data` coordinates (before dropping 20 warmup rows) while stepping `simulate_non_overlapping` in `df_clean` coordinates, creating an unintended ~20-bar cooldown (`N=83` VALID, `N=78` HOLDOUT). Here we use exact non-overlapping `exit_idx + 1` (`N=318` VALID, `N=279` HOLDOUT).
| Strategy | Split | N | WinRate | PF | Net ExpR | MaxDD (R) | t-stat | Total R |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `S3_Donch48_USA100_H1` | IS | 180 | 40.6% | 1.36 | +0.148 | 6.24 | +1.49 | +26.67 |
| `S3_Donch48_USA100_H1` | VALID | 115 | 36.5% | 1.23 | +0.100 | 9.51 | +0.78 | +11.44 |
| `S3_Donch48_USA100_H1` | HOLDOUT | 88 | 43.2% | 1.72 | +0.278 | 3.88 | +1.75 | +24.47 |
| `S1_Cont_BTCUSD_H1` | IS | 143 | 58.7% | 1.52 | +0.209 | 6.79 | +1.71 | +29.84 |
| `S1_Cont_BTCUSD_H1` | VALID | 84 | 66.7% | 1.84 | +0.275 | 5.04 | +2.26 | +23.11 |
| `S1_Cont_BTCUSD_H1` | HOLDOUT | 69 | 55.1% | 1.34 | +0.142 | 4.82 | +0.86 | +9.79 |
| `S2_Trail2_XAUUSD_H4` | IS | 41 | 43.9% | 1.18 | +0.061 | 4.70 | +0.42 | +2.49 |
| `S2_Trail2_XAUUSD_H4` | VALID | 23 | 43.5% | 1.16 | +0.046 | 4.48 | +0.27 | +1.06 |
| `S2_Trail2_XAUUSD_H4` | HOLDOUT | 23 | 47.8% | 1.50 | +0.117 | 2.24 | +0.72 | +2.68 |
| `USA100_H4_LogReg_L2` | IS (fit) | 403 | 57.1% | 1.69 | +0.226 | 8.52 | +4.46 | +91.25 |
| `USA100_H4_LogReg_L2` | VALID | 318 | 47.5% | 1.01 | +0.006 | 10.73 | +0.11 | +1.94 |
| `USA100_H4_LogReg_L2` | HOLDOUT | 279 | 49.8% | 1.24 | +0.093 | 8.94 | +1.52 | +26.01 |

### 2B. Unified Daily Return Metrics (1% Risk/R for Trade Strategies)
| Strategy | Split | Sharpe | CAGR | MaxDD | Calmar | AnnVol | t-stat |
|---|---|---:|---:|---:|---:|---:|---:|
| `D1_LO_Top2_VT10` | IS | +1.38 | +13.63% | -5.70% | +2.39 | 9.61% | +1.88 |
| `D1_LO_Top2_VT10` | VALID | +1.37 | +14.78% | -7.89% | +1.87 | 10.50% | +1.68 |
| `D1_LO_Top2_VT10` | HOLDOUT | +1.21 | +13.75% | -9.22% | +1.49 | 11.17% | +1.44 |
| `S3_Donch48_USA100_H1` | IS | +1.12 | +14.42% | -6.11% | +2.36 | 12.71% | +1.53 |
| `S3_Donch48_USA100_H1` | VALID | +0.61 | +7.09% | -9.12% | +0.78 | 12.45% | +0.75 |
| `S3_Donch48_USA100_H1` | HOLDOUT | +1.64 | +18.20% | -4.48% | +4.07 | 10.51% | +1.96 |
| `S1_Cont_BTCUSD_H1` | IS | +1.25 | +16.38% | -6.68% | +2.45 | 12.80% | +1.71 |
| `S1_Cont_BTCUSD_H1` | VALID | +1.68 | +16.12% | -5.57% | +2.89 | 9.13% | +2.06 |
| `S1_Cont_BTCUSD_H1` | HOLDOUT | +0.71 | +6.66% | -4.87% | +1.37 | 9.67% | +0.85 |
| `S2_Trail2_XAUUSD_H4` | IS | +0.29 | +1.24% | -4.86% | +0.25 | 4.54% | +0.40 |
| `S2_Trail2_XAUUSD_H4` | VALID | +0.20 | +0.65% | -4.80% | +0.14 | 3.46% | +0.25 |
| `S2_Trail2_XAUUSD_H4` | HOLDOUT | +0.55 | +1.85% | -2.93% | +0.63 | 3.44% | +0.65 |
| `USA100_H4_LogReg_L2` | IS (fit) | +3.37 | +61.17% | -8.29% | +7.38 | 14.50% | +4.60 |
| `USA100_H4_LogReg_L2` | VALID | +0.09 | +0.21% | -10.55% | +0.02 | 14.88% | +0.11 |
| `USA100_H4_LogReg_L2` | HOLDOUT | +1.28 | +18.90% | -7.82% | +2.42 | 14.27% | +1.53 |

## 3. News-Blackout (`+/-15m` USD Imp=3) & Session/Spread Gate Impact

| Strategy | Variant | Split | N | PF | Net ExpR | Daily Sharpe | Daily MaxDD |
|---|---|---|---:|---:|---:|---:|---:|
| `S3_Donch48_USA100_H1` | Baseline | IS | 180 | 1.36 | +0.148 | +1.12 | -6.11% |
| `S3_Donch48_USA100_H1` | Baseline | VALID | 115 | 1.23 | +0.100 | +0.61 | -9.12% |
| `S3_Donch48_USA100_H1` | Baseline | HOLDOUT | 88 | 1.72 | +0.278 | +1.64 | -4.48% |
| `S3_Donch48_USA100_H1` | NewsBlackout | IS | 173 | 1.21 | +0.090 | +0.69 | -7.92% |
| `S3_Donch48_USA100_H1` | NewsBlackout | VALID | 109 | 1.31 | +0.133 | +0.78 | -9.05% |
| `S3_Donch48_USA100_H1` | NewsBlackout | HOLDOUT | 83 | 1.79 | +0.301 | +1.70 | -4.48% |
| `S1_Cont_BTCUSD_H1` | Baseline | IS | 143 | 1.52 | +0.209 | +1.25 | -6.68% |
| `S1_Cont_BTCUSD_H1` | Baseline | VALID | 84 | 1.84 | +0.275 | +1.68 | -5.57% |
| `S1_Cont_BTCUSD_H1` | Baseline | HOLDOUT | 69 | 1.34 | +0.142 | +0.71 | -4.87% |
| `S1_Cont_BTCUSD_H1` | NewsBlackout | IS | 132 | 1.56 | +0.220 | +1.26 | -6.79% |
| `S1_Cont_BTCUSD_H1` | NewsBlackout | VALID | 81 | 1.96 | +0.299 | +1.86 | -3.92% |
| `S1_Cont_BTCUSD_H1` | NewsBlackout | HOLDOUT | 66 | 1.25 | +0.109 | +0.53 | -6.60% |
| `S2_Trail2_XAUUSD_H4` | Baseline | IS | 41 | 1.18 | +0.061 | +0.29 | -4.86% |
| `S2_Trail2_XAUUSD_H4` | Baseline | VALID | 23 | 1.16 | +0.046 | +0.20 | -4.80% |
| `S2_Trail2_XAUUSD_H4` | Baseline | HOLDOUT | 23 | 1.50 | +0.117 | +0.55 | -2.93% |
| `S2_Trail2_XAUUSD_H4` | NewsBlackout | IS | 40 | 1.26 | +0.086 | +0.41 | -4.60% |
| `S2_Trail2_XAUUSD_H4` | NewsBlackout | VALID | 23 | 1.16 | +0.046 | +0.20 | -4.80% |
| `S2_Trail2_XAUUSD_H4` | NewsBlackout | HOLDOUT | 20 | 1.72 | +0.163 | +0.71 | -2.59% |
| `S2_Trail2_XAUUSD_H4` | News+Rollover23_00 | IS | 36 | 1.45 | +0.143 | +0.62 | -3.97% |
| `S2_Trail2_XAUUSD_H4` | News+Rollover23_00 | VALID | 19 | 1.31 | +0.083 | +0.32 | -3.82% |
| `S2_Trail2_XAUUSD_H4` | News+Rollover23_00 | HOLDOUT | 18 | 1.97 | +0.193 | +0.78 | -2.59% |
| `USA100_H4_LogReg_L2` | Baseline | IS (fit) | 403 | 1.69 | +0.226 | +3.37 | -8.29% |
| `USA100_H4_LogReg_L2` | Baseline | VALID | 318 | 1.01 | +0.006 | +0.09 | -10.55% |
| `USA100_H4_LogReg_L2` | Baseline | HOLDOUT | 279 | 1.24 | +0.093 | +1.28 | -7.82% |
| `USA100_H4_LogReg_L2` | NewsBlackout | IS (fit) | 395 | 1.81 | +0.251 | +3.76 | -8.76% |
| `USA100_H4_LogReg_L2` | NewsBlackout | VALID | 316 | 0.99 | -0.003 | -0.04 | -11.81% |
| `USA100_H4_LogReg_L2` | NewsBlackout | HOLDOUT | 278 | 1.18 | +0.072 | +1.00 | -11.16% |

## 4. Pairwise Daily Return Correlation Matrix

### VALID+HOLDOUT
| Strategy | `D1_LO_Top2_VT10` | `S3_Donch48_USA100_H1` | `S1_Cont_BTCUSD_H1` | `S2_Trail2_XAUUSD_H4` | `USA100_H4_LogReg_L2` |
|---|---:|---:|---:|---:|---:|
| `D1_LO_Top2_VT10` | +1.000 | +0.058 | +0.007 | +0.015 | +0.033 |
| `S3_Donch48_USA100_H1` | +0.058 | +1.000 | +0.044 | +0.008 | +0.089 |
| `S1_Cont_BTCUSD_H1` | +0.007 | +0.044 | +1.000 | +0.083 | +0.007 |
| `S2_Trail2_XAUUSD_H4` | +0.015 | +0.008 | +0.083 | +1.000 | +0.028 |
| `USA100_H4_LogReg_L2` | +0.033 | +0.089 | +0.007 | +0.028 | +1.000 |

### HOLDOUT
| Strategy | `D1_LO_Top2_VT10` | `S3_Donch48_USA100_H1` | `S1_Cont_BTCUSD_H1` | `S2_Trail2_XAUUSD_H4` | `USA100_H4_LogReg_L2` |
|---|---:|---:|---:|---:|---:|
| `D1_LO_Top2_VT10` | +1.000 | +0.077 | +0.008 | +0.001 | +0.056 |
| `S3_Donch48_USA100_H1` | +0.077 | +1.000 | +0.022 | -0.001 | +0.149 |
| `S1_Cont_BTCUSD_H1` | +0.008 | +0.022 | +1.000 | +0.183 | -0.023 |
| `S2_Trail2_XAUUSD_H4` | +0.001 | -0.001 | +0.183 | +1.000 | +0.080 |
| `USA100_H4_LogReg_L2` | +0.056 | +0.149 | -0.023 | +0.080 | +1.000 |

## 5. Combined Multi-Strategy Portfolio (IS / VALID / HOLDOUT)

| Portfolio | Variant | Split | Sharpe | CAGR | MaxDD | Calmar | AnnVol | t-stat |
|---|---|---|---:|---:|---:|---:|---:|---:|
| `EqualWeight` | Baseline (1x) | IS | **+3.25** | +20.39% | -1.64% | +12.44 | 5.76% | +4.45 |
| `EqualWeight` | Baseline (1x) | VALID | **+1.56** | +8.05% | -2.80% | +2.88 | 5.06% | +1.91 |
| `EqualWeight` | Baseline (1x) | HOLDOUT | **+2.28** | +12.14% | -2.77% | +4.38 | 5.08% | +2.71 |
| `EqualWeight` | News+Gate (1x) | IS | **+3.42** | +20.22% | -1.95% | +10.37 | 5.43% | +4.68 |
| `EqualWeight` | News+Gate (1x) | VALID | **+1.59** | +8.29% | -2.67% | +3.10 | 5.08% | +1.95 |
| `EqualWeight` | News+Gate (1x) | HOLDOUT | **+2.12** | +10.98% | -2.89% | +3.80 | 4.97% | +2.53 |
| `InvVol_10VT` | Baseline (1x) | IS | **+2.75** | +37.20% | -5.10% | +7.29 | 11.74% | +3.76 |
| `InvVol_10VT` | Baseline (1x) | VALID | **+1.67** | +20.41% | -5.95% | +3.43 | 11.50% | +2.05 |
| `InvVol_10VT` | Baseline (1x) | HOLDOUT | **+2.14** | +28.42% | -4.85% | +5.86 | 12.04% | +2.54 |
| `InvVol_10VT` | News+Gate (1x) | IS | **+2.91** | +40.96% | -5.86% | +6.99 | 12.03% | +3.98 |
| `InvVol_10VT` | News+Gate (1x) | VALID | **+1.78** | +22.07% | -6.50% | +3.40 | 11.55% | +2.19 |
| `InvVol_10VT` | News+Gate (1x) | HOLDOUT | **+1.91** | +25.88% | -4.98% | +5.19 | 12.45% | +2.27 |
| `ERC_10VT` | Baseline (1x) | IS | **+2.66** | +36.13% | -5.56% | +6.49 | 11.86% | +3.64 |
| `ERC_10VT` | Baseline (1x) | VALID | **+1.76** | +22.42% | -5.40% | +4.15 | 11.90% | +2.16 |
| `ERC_10VT` | Baseline (1x) | HOLDOUT | **+2.05** | +27.40% | -4.91% | +5.59 | 12.15% | +2.45 |
| `ERC_10VT` | News+Gate (1x) | IS | **+2.83** | +40.28% | -6.44% | +6.25 | 12.24% | +3.87 |
| `ERC_10VT` | News+Gate (1x) | VALID | **+1.86** | +24.07% | -5.96% | +4.04 | 11.98% | +2.28 |
| `ERC_10VT` | News+Gate (1x) | HOLDOUT | **+1.79** | +23.83% | -5.06% | +4.71 | 12.38% | +2.13 |

### Average Causal Weights on HOLDOUT
| Portfolio | `D1_LO_Top2_VT10` | `S3_Donch48_USA100_H1` | `S1_Cont_BTCUSD_H1` | `S2_Trail2_XAUUSD_H4` | `USA100_H4_LogReg_L2` | Gross Lev |
|---|---:|---:|---:|---:|---:|---:|
| `InvVol_10VT` | 0.390 | 0.398 | 0.506 | 1.618 | 0.282 | 3.19x |
| `ERC_10VT` | 0.397 | 0.390 | 0.532 | 1.637 | 0.281 | 3.24x |

### Execution Cost Stress Test (1x / 2x / 3x Spread+Slippage)
| Portfolio | Cost Mult | Split | Sharpe | CAGR | MaxDD | Calmar |
|---|---:|---|---:|---:|---:|---:|
| `EqualWeight` | 1x | VALID | +1.56 | +8.05% | -2.80% | +2.88 |
| `EqualWeight` | 1x | HOLDOUT | +2.28 | +12.14% | -2.77% | +4.38 |
| `EqualWeight` | 2x | VALID | +1.29 | +6.62% | -3.04% | +2.18 |
| `EqualWeight` | 2x | HOLDOUT | +1.96 | +10.30% | -2.90% | +3.55 |
| `EqualWeight` | 3x | VALID | +1.03 | +5.21% | -3.29% | +1.59 |
| `EqualWeight` | 3x | HOLDOUT | +1.64 | +8.50% | -3.03% | +2.80 |
| `InvVol_10VT` | 1x | VALID | +1.67 | +20.41% | -5.95% | +3.43 |
| `InvVol_10VT` | 1x | HOLDOUT | +2.14 | +28.42% | -4.85% | +5.86 |
| `InvVol_10VT` | 2x | VALID | +1.43 | +17.07% | -6.24% | +2.74 |
| `InvVol_10VT` | 2x | HOLDOUT | +1.81 | +23.16% | -5.06% | +4.58 |
| `InvVol_10VT` | 3x | VALID | +1.19 | +13.79% | -6.52% | +2.11 |
| `InvVol_10VT` | 3x | HOLDOUT | +1.47 | +18.19% | -5.34% | +3.41 |
| `ERC_10VT` | 1x | VALID | +1.76 | +22.42% | -5.40% | +4.15 |
| `ERC_10VT` | 1x | HOLDOUT | +2.05 | +27.40% | -4.91% | +5.59 |
| `ERC_10VT` | 2x | VALID | +1.53 | +19.04% | -5.71% | +3.34 |
| `ERC_10VT` | 2x | HOLDOUT | +1.72 | +22.14% | -5.18% | +4.27 |
| `ERC_10VT` | 3x | VALID | +1.29 | +15.71% | -6.01% | +2.61 |
| `ERC_10VT` | 3x | HOLDOUT | +1.38 | +17.16% | -5.46% | +3.14 |

## 6. 1,000-Path Stationary Block Bootstrap on HOLDOUT (`L=10d`, `seed=42`)

| Strategy / Portfolio | Sh P05 | Sh P50 | Sh P95 | MaxDD P05 | MaxDD P50 | MaxDD P95 | CAGR P05 | CAGR P50 | CAGR P95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `D1_LO_Top2_VT10` | -0.19 | +1.15 | +2.60 | -16.37% | -9.46% | -5.58% | -2.81% | +12.73% | +32.38% |
| `EqualWeight` | +1.14 | +2.31 | +3.39 | -3.91% | -2.41% | -1.61% | +5.65% | +12.20% | +19.00% |
| `InvVol_10VT` | +1.09 | +2.14 | +3.18 | -8.72% | -5.33% | -3.50% | +12.34% | +28.13% | +46.66% |
| `ERC_10VT` | +0.99 | +2.06 | +3.12 | -9.16% | -5.54% | -3.58% | +11.59% | +27.10% | +45.41% |
