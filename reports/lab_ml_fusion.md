# ML Multi-Asset & Exogenous Macro Fusion Lab Report

## Experimental Setup (Zero Lookahead)
- **Targets**: `XAUUSD`, `GER40`, `USA100` at `H4` (MaxHold=6 bars / 24h) and `D1` (MaxHold=5 bars / 5d)
- **Triple-Barrier**: `SL = 1.5 * ATR14`, `TP = 3.0 * ATR14` (conservative SL-first on same-bar hit; entry at `open[t+1]`)
- **Regression Target**: Forward 4-bar vol-normalized return `(close[t+4] - open[t+1]) / ATR14[t]`
- **Features**: Own-symbol realized/EWMA vol ratios, bar microstructure, cyclical sin/cos; 6 cross-assets (`XAGUSD, EURUSD, USDJPY, USA500, USOIL.S, BTCUSD`); Yahoo macro (`DXY, US10Y, VIX, GC=F`) aligned strictly `t-1` before bar `t`. **NO classic RSI/MACD.**
- **Splits**: `IS < 2024-01-01` | `VALID 2024-01-01..2025-06-30` | `HOLDOUT >= 2025-07-01`
- **Execution Costs**: Actual bar median spread + 15% slippage + overnight swap (`_spec.csv`, triple Wednesday swap).

## OOS Performance Summary (VALID vs HOLDOUT)

| Symbol | TF | Model | Split | Thr | AUC | Rank IC | N | WinRate% | PF | Net ExpR | MaxDD (R) | t-stat | Total R |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| XAUUSD | H4 | HistGB | VALID | 0.45 | 0.505 | -0.0080 | 89 | 42.7% | 1.31 | +0.119 | 7.74 | +1.05 | +10.55 |
| XAUUSD | H4 | HistGB | HOLDOUT | 0.45 | 0.494 | -0.0410 | 84 | 40.5% | 0.70 | -0.142 | 13.89 | -1.38 | -11.90 |
| XAUUSD | H4 | LogReg_L2 | VALID | 0.60 | 0.506 | +0.0074 | 76 | 52.6% | 1.60 | +0.197 | 3.36 | +1.71 | +14.94 |
| XAUUSD | H4 | LogReg_L2 | HOLDOUT | 0.60 | 0.497 | +0.0117 | 77 | 35.1% | 0.90 | -0.046 | 10.36 | -0.38 | -3.51 |
| XAUUSD | H4 | Ridge | VALID | 0.05 | - | +0.0273 | 90 | 42.2% | 1.15 | +0.057 | 6.94 | +0.53 | +5.12 |
| XAUUSD | H4 | Ridge | HOLDOUT | 0.05 | - | +0.0278 | 83 | 41.0% | 0.97 | -0.013 | 11.36 | -0.13 | -1.06 |
| GER40 | H4 | HistGB | VALID | 0.55 | 0.524 | +0.0444 | 54 | 64.8% | 1.88 | +0.275 | 5.60 | +2.01 | +14.84 |
| GER40 | H4 | HistGB | HOLDOUT | 0.55 | 0.504 | +0.0283 | 75 | 40.0% | 0.82 | -0.079 | 7.68 | -0.72 | -5.95 |
| GER40 | H4 | LogReg_L2 | VALID | 0.48 | 0.521 | +0.0190 | 60 | 48.3% | 1.30 | +0.132 | 4.17 | +0.90 | +7.93 |
| GER40 | H4 | LogReg_L2 | HOLDOUT | 0.48 | 0.524 | +0.0626 | 81 | 50.6% | 1.30 | +0.119 | 3.76 | +1.01 | +9.61 |
| GER40 | H4 | Ridge | VALID | 0.05 | - | +0.0189 | 59 | 64.4% | 2.28 | +0.360 | 2.39 | +2.74 | +21.25 |
| GER40 | H4 | Ridge | HOLDOUT | 0.05 | - | +0.0180 | 83 | 48.2% | 1.39 | +0.158 | 5.14 | +1.24 | +13.10 |
| USA100 | H4 | HistGB | VALID | 0.50 | 0.470 | -0.0398 | 86 | 47.7% | 1.31 | +0.139 | 8.27 | +1.10 | +12.00 |
| USA100 | H4 | HistGB | HOLDOUT | 0.50 | 0.480 | -0.0469 | 81 | 35.8% | 0.66 | -0.186 | 19.88 | -1.67 | -15.06 |
| USA100 | H4 | LogReg_L2 | VALID | 0.52 | 0.499 | +0.0046 | 83 | 50.6% | 1.29 | +0.115 | 3.74 | +0.98 | +9.52 |
| USA100 | H4 | LogReg_L2 | HOLDOUT | 0.52 | 0.509 | +0.0332 | 78 | 56.4% | 1.84 | +0.303 | 4.42 | +2.37 | +23.62 |
| USA100 | H4 | Ridge | VALID | 0.25 | - | -0.0066 | 78 | 46.2% | 1.17 | +0.076 | 8.41 | +0.60 | +5.90 |
| USA100 | H4 | Ridge | HOLDOUT | 0.25 | - | -0.0219 | 78 | 50.0% | 1.21 | +0.090 | 6.39 | +0.73 | +7.02 |
| XAUUSD | D1 | HistGB | VALID | 0.58 | 0.485 | +0.0261 | 15 | 60.0% | 3.00 | +0.342 | 1.42 | +1.51 | +5.13 |
| XAUUSD | D1 | HistGB | HOLDOUT | 0.58 | 0.530 | +0.0198 | 14 | 42.9% | 0.75 | -0.115 | 3.11 | -0.47 | -1.61 |
| XAUUSD | D1 | LogReg_L2 | VALID | 0.50 | 0.568 | +0.1820 | 15 | 60.0% | 1.11 | +0.030 | 1.41 | +0.16 | +0.45 |
| XAUUSD | D1 | LogReg_L2 | HOLDOUT | 0.50 | 0.465 | -0.0020 | 15 | 46.7% | 0.68 | -0.152 | 6.18 | -0.61 | -2.29 |
| XAUUSD | D1 | Ridge | VALID | 0.50 | - | +0.0845 | 14 | 57.1% | 1.38 | +0.104 | 2.02 | +0.50 | +1.46 |
| XAUUSD | D1 | Ridge | HOLDOUT | 0.50 | - | -0.0937 | 13 | 38.5% | 0.57 | -0.221 | 4.69 | -0.93 | -2.87 |
| GER40 | D1 | HistGB | VALID | 0.55 | 0.502 | -0.0182 | 15 | 53.3% | 1.35 | +0.136 | 2.01 | +0.51 | +2.04 |
| GER40 | D1 | HistGB | HOLDOUT | 0.55 | 0.491 | -0.0271 | 14 | 50.0% | 0.57 | -0.166 | 4.61 | -0.88 | -2.33 |
| GER40 | D1 | LogReg_L2 | VALID | 0.55 | 0.599 | +0.1382 | 15 | 53.3% | 1.25 | +0.102 | 2.83 | +0.37 | +1.53 |
| GER40 | D1 | LogReg_L2 | HOLDOUT | 0.55 | 0.518 | +0.0068 | 14 | 50.0% | 0.45 | -0.190 | 3.31 | -1.23 | -2.67 |
| GER40 | D1 | Ridge | VALID | 0.50 | - | +0.0884 | 13 | 69.2% | 2.31 | +0.304 | 1.00 | +1.35 | +3.95 |
| GER40 | D1 | Ridge | HOLDOUT | 0.50 | - | +0.0466 | 13 | 61.5% | 2.29 | +0.333 | 1.71 | +1.18 | +4.33 |
| USA100 | D1 | HistGB | VALID | 0.55 | 0.523 | +0.0270 | 15 | 40.0% | 1.29 | +0.101 | 3.39 | +0.40 | +1.52 |
| USA100 | D1 | HistGB | HOLDOUT | 0.55 | 0.557 | +0.0550 | 14 | 64.3% | 4.07 | +0.506 | 1.01 | +2.00 | +7.08 |
| USA100 | D1 | LogReg_L2 | VALID | 0.60 | 0.548 | +0.0618 | 15 | 53.3% | 2.76 | +0.466 | 1.54 | +1.57 | +6.99 |
| USA100 | D1 | LogReg_L2 | HOLDOUT | 0.60 | 0.554 | +0.0678 | 14 | 42.9% | 0.38 | -0.311 | 6.09 | -1.59 | -4.36 |
| USA100 | D1 | Ridge | VALID | 0.30 | - | +0.0191 | 15 | 40.0% | 0.94 | -0.022 | 3.39 | -0.10 | -0.33 |
| USA100 | D1 | Ridge | HOLDOUT | 0.30 | - | +0.0427 | 14 | 50.0% | 0.82 | -0.057 | 2.40 | -0.31 | -0.79 |

## Top-10 Permutation Feature Importances on VALID (HistGB)

### XAUUSD (H4)
| Rank | Feature | Mean AUC Drop |
|---:|---|---:|
| 1 | `gcf_ret1d` | +0.00673 |
| 2 | `own_ret_8` | +0.00630 |
| 3 | `vix_chg1d` | +0.00538 |
| 4 | `tnx_chg1d_z20` | +0.00533 |
| 5 | `USDJPY_ret12` | +0.00498 |
| 6 | `EURUSD_ret4` | +0.00351 |
| 7 | `own_rv_ratio_20_60` | +0.00324 |
| 8 | `own_rv_ratio_6_20` | +0.00307 |
| 9 | `own_rv20` | +0.00192 |
| 10 | `dxy_ret1d` | +0.00180 |

### GER40 (H4)
| Rank | Feature | Mean AUC Drop |
|---:|---|---:|
| 1 | `tnx_chg5d` | +0.01438 |
| 2 | `own_rv_ratio_20_60` | +0.01118 |
| 3 | `own_rv20` | +0.00842 |
| 4 | `own_rv6` | +0.00602 |
| 5 | `USA500_corr20` | +0.00540 |
| 6 | `USOIL.S_corr20` | +0.00486 |
| 7 | `XAGUSD_rel_ret4` | +0.00434 |
| 8 | `USDJPY_corr20` | +0.00378 |
| 9 | `USOIL.S_ret12` | +0.00357 |
| 10 | `vix_level` | +0.00350 |

### USA100 (H4)
| Rank | Feature | Mean AUC Drop |
|---:|---|---:|
| 1 | `EURUSD_corr20` | +0.01132 |
| 2 | `own_rv_ratio_20_60` | +0.00668 |
| 3 | `dxy_ret5d` | +0.00656 |
| 4 | `gcf_ret1d_z20` | +0.00400 |
| 5 | `own_rv6` | +0.00194 |
| 6 | `gcf_ret1d` | +0.00186 |
| 7 | `USOIL.S_rel_ret4` | +0.00178 |
| 8 | `USDJPY_ret12` | +0.00150 |
| 9 | `USA500_ewma_ratio` | +0.00107 |
| 10 | `dow_sin` | +0.00071 |

### XAUUSD (D1)
| Rank | Feature | Mean AUC Drop |
|---:|---|---:|
| 1 | `XAGUSD_rel_ret4` | +0.00907 |
| 2 | `own_ret_16` | +0.00847 |
| 3 | `USA500_ret1` | +0.00668 |
| 4 | `EURUSD_ret4` | +0.00651 |
| 5 | `own_ret_8` | +0.00506 |
| 6 | `USDJPY_ret12` | +0.00395 |
| 7 | `EURUSD_corr20` | +0.00369 |
| 8 | `USOIL.S_rel_ret4` | +0.00233 |
| 9 | `USA500_ewma_ratio` | +0.00228 |
| 10 | `USA500_corr20` | +0.00191 |

### GER40 (D1)
| Rank | Feature | Mean AUC Drop |
|---:|---|---:|
| 1 | `USDJPY_ret12` | +0.01148 |
| 2 | `BTCUSD_ret12` | +0.00679 |
| 3 | `own_rv_ratio_20_60` | +0.00657 |
| 4 | `USDJPY_corr20` | +0.00518 |
| 5 | `own_bar_range_atr` | +0.00517 |
| 6 | `BTCUSD_rel_ret4` | +0.00468 |
| 7 | `USOIL.S_corr20` | +0.00362 |
| 8 | `own_rv20` | +0.00346 |
| 9 | `EURUSD_ret4` | +0.00325 |
| 10 | `own_ret_16` | +0.00293 |

### USA100 (D1)
| Rank | Feature | Mean AUC Drop |
|---:|---|---:|
| 1 | `USOIL.S_ret12` | +0.03842 |
| 2 | `USDJPY_ret12` | +0.01798 |
| 3 | `EURUSD_corr20` | +0.00608 |
| 4 | `USA500_ewma_ratio` | +0.00500 |
| 5 | `USDJPY_ret4` | +0.00384 |
| 6 | `USOIL.S_ewma_ratio` | +0.00343 |
| 7 | `own_atr_pct` | +0.00205 |
| 8 | `BTCUSD_ret4` | +0.00193 |
| 9 | `USA500_rel_ret4` | +0.00138 |
| 10 | `USA500_ret1` | +0.00101 |
