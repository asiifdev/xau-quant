# M5 Fast-Scalp ML Experiment (`exp_scalp_ml_m5`)

## Setup
- **Targets**: `GER40, USA100, XAUUSD, USA500, EURUSD` @ M5 (resampled from M1)
- **Active Hours**: `09:00..21:00` broker server time (`09 <= hour < 21`)
- **Splits**: `IS (< 2024-01-01)`, `VALID (2024-01-01 .. 2025-06-30)`, `HOLDOUT (>= 2025-07-01)`
- **Triple-Barrier**: `SL = 1.5 * ATR_M5`, `TP = 2.5 * ATR_M5` (`+1.667R`), `MaxHold = 9 bars (45m)`, entry at `open[t+1]`, conservative SL-first
- **Costs**: `1.0x` actual entry M5 median spread + `15%` slippage (`1.15 * spread * point / (1.5 * ATR)`)
- **Models**: `HistGradientBoostingClassifier(max_depth=3, min_samples_leaf=100, l2_regularization=1.0)` and `LogisticRegression(L2)`
- **VALID Gate**: `thr in [0.55, 0.60, 0.65, 0.70]` maximizing `t-stat` subject to `N_VALID >= 100` & `Net ExpR > 0`

## Sample Counts (Active M5 Bars)
| Symbol | IS Bars | VALID Bars | HOLDOUT Bars |
|---|---:|---:|---:|
| GER40 | 77,131 | 54,576 | 51,842 |
| USA100 | 77,602 | 55,386 | 52,417 |
| XAUUSD | 77,640 | 55,544 | 52,517 |
| USA500 | 77,594 | 55,384 | 52,412 |
| EURUSD | 78,312 | 55,872 | 52,697 |

## Main Results (VALID Gate & HOLDOUT Evaluation)
| Symbol | Model | Gate | Thr | VALID AUC | VALID N | VALID WR% | VALID PF | VALID Net ExpR | VALID t-stat | VALID p-val | HOLDOUT AUC | HOLDOUT N | HOLDOUT WR% | HOLDOUT PF | HOLDOUT Net ExpR | HOLDOUT t-stat | HOLDOUT p-val |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GER40 | HGBC | FAIL | - | 0.5208 | 0 | - | - | - | - | - | 0.5220 | 0 | - | - | - | - | - |
| GER40 | LogReg | FAIL | - | 0.5073 | 0 | - | - | - | - | - | 0.5105 | 0 | - | - | - | - | - |
| USA100 | HGBC | PASS | 0.55 | 0.5238 | 282 | 48.6% | 1.00 | +0.0010 | +0.02 | 0.9866 | 0.5178 | 425 | 46.8% | 0.95 | -0.0252 | -0.50 | 0.6147 |
| USA100 | LogReg | FAIL | - | 0.5148 | 0 | - | - | - | - | - | 0.5150 | 0 | - | - | - | - | - |
| XAUUSD | HGBC | PASS | 0.55 | 0.5197 | 183 | 45.9% | 1.03 | +0.0101 | +0.14 | 0.8869 | 0.5179 | 342 | 46.8% | 0.97 | -0.0113 | -0.24 | 0.8138 |
| XAUUSD | LogReg | FAIL | - | 0.5197 | 0 | - | - | - | - | - | 0.5168 | 0 | - | - | - | - | - |
| USA500 | HGBC | FAIL | - | 0.5251 | 0 | - | - | - | - | - | 0.5224 | 0 | - | - | - | - | - |
| USA500 | LogReg | FAIL | - | 0.5102 | 0 | - | - | - | - | - | 0.5144 | 0 | - | - | - | - | - |
| EURUSD | HGBC | FAIL | - | 0.5218 | 0 | - | - | - | - | - | 0.5156 | 0 | - | - | - | - | - |
| EURUSD | LogReg | FAIL | - | 0.5192 | 0 | - | - | - | - | - | 0.5157 | 0 | - | - | - | - | - |

## VALID Threshold Sweep (`thr in [0.55, 0.60, 0.65, 0.70]`)
| Symbol | Model | Thr | N | WR% | PF | Net ExpR | t-stat | p-val | Gate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| GER40 | HGBC | 0.55 | 47 | 51.1% | 1.24 | +0.0887 | +0.62 | 0.5414 | FAIL |
| GER40 | HGBC | 0.60 | 21 | 33.3% | 0.29 | -0.3720 | -2.36 | 0.0284 | FAIL |
| GER40 | HGBC | 0.65 | 12 | 50.0% | 1.07 | +0.0233 | +0.09 | 0.9314 | FAIL |
| GER40 | HGBC | 0.70 | 6 | 33.3% | 0.73 | -0.1208 | -0.29 | 0.78 | FAIL |
| GER40 | LogReg | 0.55 | 64 | 48.4% | 1.32 | +0.1255 | +0.95 | 0.3455 | FAIL |
| GER40 | LogReg | 0.60 | 20 | 25.0% | 0.37 | -0.3887 | -2.02 | 0.05746 | FAIL |
| GER40 | LogReg | 0.65 | 11 | 27.3% | 0.25 | -0.5105 | -2.14 | 0.05779 | FAIL |
| GER40 | LogReg | 0.70 | 9 | 33.3% | 0.34 | -0.3906 | -1.41 | 0.1965 | FAIL |
| USA100 | HGBC | 0.55 | 282 | 48.6% | 1.00 | +0.0010 | +0.02 | 0.9866 | PASS |
| USA100 | HGBC | 0.60 | 16 | 37.5% | 0.50 | -0.2997 | -1.26 | 0.2274 | FAIL |
| USA100 | HGBC | 0.65 | 3 | 66.7% | 2.50 | +0.5069 | +0.64 | 0.5883 | FAIL |
| USA100 | HGBC | 0.70 | 1 | 100.0% | 99.90 | +0.8806 | +0.00 | 1 | FAIL |
| USA100 | LogReg | 0.55 | 8 | 75.0% | 1.84 | +0.2342 | +0.67 | 0.5256 | FAIL |
| USA100 | LogReg | 0.60 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |
| USA100 | LogReg | 0.65 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |
| USA100 | LogReg | 0.70 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |
| XAUUSD | HGBC | 0.55 | 183 | 45.9% | 1.03 | +0.0101 | +0.14 | 0.8869 | PASS |
| XAUUSD | HGBC | 0.60 | 15 | 46.7% | 0.61 | -0.1262 | -0.70 | 0.4926 | FAIL |
| XAUUSD | HGBC | 0.65 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |
| XAUUSD | HGBC | 0.70 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |
| XAUUSD | LogReg | 0.55 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |
| XAUUSD | LogReg | 0.60 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |
| XAUUSD | LogReg | 0.65 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |
| XAUUSD | LogReg | 0.70 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |
| USA500 | HGBC | 0.55 | 46 | 47.8% | 1.11 | +0.0487 | +0.32 | 0.753 | FAIL |
| USA500 | HGBC | 0.60 | 19 | 52.6% | 1.21 | +0.0917 | +0.37 | 0.7131 | FAIL |
| USA500 | HGBC | 0.65 | 11 | 54.5% | 1.71 | +0.2906 | +0.80 | 0.4423 | FAIL |
| USA500 | HGBC | 0.70 | 3 | 33.3% | 0.69 | -0.2272 | -0.26 | 0.8214 | FAIL |
| USA500 | LogReg | 0.55 | 1 | 100.0% | 99.90 | +1.1515 | +0.00 | 1 | FAIL |
| USA500 | LogReg | 0.60 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |
| USA500 | LogReg | 0.65 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |
| USA500 | LogReg | 0.70 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |
| EURUSD | HGBC | 0.55 | 178 | 37.1% | 0.53 | -0.2691 | -3.84 | 0.0001737 | FAIL |
| EURUSD | HGBC | 0.60 | 35 | 31.4% | 0.35 | -0.3883 | -2.75 | 0.009482 | FAIL |
| EURUSD | HGBC | 0.65 | 3 | 66.7% | 0.46 | -0.1974 | -0.42 | 0.7149 | FAIL |
| EURUSD | HGBC | 0.70 | 1 | 0.0% | 0.00 | -0.6633 | +0.00 | 1 | FAIL |
| EURUSD | LogReg | 0.55 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |
| EURUSD | LogReg | 0.60 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |
| EURUSD | LogReg | 0.65 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |
| EURUSD | LogReg | 0.70 | 0 | 0.0% | 0.00 | +0.0000 | +0.00 | 1 | FAIL |

## Top-10 Permutation Importances (HGBC on VALID, ROC-AUC Drop)
### GER40
| Rank | Feature | Mean AUC Drop | Long AUC Drop | Short AUC Drop |
|---:|---|---:|---:|---:|
| 1 | `hour_cos` | +0.00866 | +0.01577 | +0.00155 |
| 2 | `hour_sin` | +0.00696 | +0.01156 | +0.00236 |
| 3 | `vol_ratio_6_24` | +0.00096 | +0.00263 | -0.00072 |
| 4 | `tick_vol_z` | +0.00088 | -0.00039 | +0.00216 |
| 5 | `ret_6` | +0.00055 | +0.00079 | +0.00030 |
| 6 | `close_loc` | +0.00049 | -0.00006 | +0.00103 |
| 7 | `ret_1` | +0.00045 | -0.00005 | +0.00095 |
| 8 | `ret_12` | +0.00044 | +0.00072 | +0.00016 |
| 9 | `spread_ratio` | +0.00042 | +0.00034 | +0.00049 |
| 10 | `cross_USA500_ret1_lag1` | +0.00041 | +0.00022 | +0.00061 |

### USA100
| Rank | Feature | Mean AUC Drop | Long AUC Drop | Short AUC Drop |
|---:|---|---:|---:|---:|
| 1 | `hour_cos` | +0.01283 | +0.01584 | +0.00982 |
| 2 | `hour_sin` | +0.00587 | +0.00476 | +0.00699 |
| 3 | `ret_12` | +0.00315 | +0.00224 | +0.00406 |
| 4 | `tick_vol_z` | +0.00130 | +0.00092 | +0.00169 |
| 5 | `ret_3` | +0.00089 | +0.00173 | +0.00004 |
| 6 | `ret_6` | +0.00065 | +0.00158 | -0.00028 |
| 7 | `ret_1` | +0.00048 | +0.00057 | +0.00040 |
| 8 | `cross_USA500_ret1_lag1` | +0.00041 | +0.00050 | +0.00031 |
| 9 | `vol_ratio_6_24` | +0.00019 | +0.00096 | -0.00057 |
| 10 | `range_atr` | +0.00019 | -0.00016 | +0.00054 |

### XAUUSD
| Rank | Feature | Mean AUC Drop | Long AUC Drop | Short AUC Drop |
|---:|---|---:|---:|---:|
| 1 | `hour_cos` | +0.00773 | +0.01292 | +0.00254 |
| 2 | `hour_sin` | +0.00499 | +0.00794 | +0.00203 |
| 3 | `tick_vol_z` | +0.00278 | +0.00436 | +0.00119 |
| 4 | `vol_ratio_12_48` | +0.00166 | +0.00253 | +0.00078 |
| 5 | `ret_12` | +0.00139 | +0.00246 | +0.00033 |
| 6 | `ret_6` | +0.00136 | +0.00178 | +0.00094 |
| 7 | `vol_ratio_6_24` | +0.00100 | +0.00163 | +0.00037 |
| 8 | `cross_XAUUSD_ret1_lag1` | +0.00088 | +0.00085 | +0.00091 |
| 9 | `range_atr` | +0.00083 | +0.00038 | +0.00128 |
| 10 | `ret_1` | +0.00066 | +0.00063 | +0.00069 |

### USA500
| Rank | Feature | Mean AUC Drop | Long AUC Drop | Short AUC Drop |
|---:|---|---:|---:|---:|
| 1 | `hour_cos` | +0.01245 | +0.01671 | +0.00818 |
| 2 | `hour_sin` | +0.00590 | +0.00199 | +0.00982 |
| 3 | `ret_12` | +0.00442 | +0.00257 | +0.00626 |
| 4 | `range_atr` | +0.00181 | +0.00127 | +0.00235 |
| 5 | `ret_1` | +0.00083 | +0.00030 | +0.00137 |
| 6 | `ret_6` | +0.00069 | +0.00035 | +0.00103 |
| 7 | `tick_vol_z` | +0.00060 | +0.00036 | +0.00083 |
| 8 | `ret_3` | +0.00059 | +0.00076 | +0.00042 |
| 9 | `cross_BTCUSD_ret1_lag1` | +0.00049 | +0.00015 | +0.00082 |
| 10 | `vol_ratio_12_48` | +0.00038 | +0.00105 | -0.00029 |

### EURUSD
| Rank | Feature | Mean AUC Drop | Long AUC Drop | Short AUC Drop |
|---:|---|---:|---:|---:|
| 1 | `hour_cos` | +0.00887 | +0.01400 | +0.00374 |
| 2 | `hour_sin` | +0.00638 | +0.00224 | +0.01052 |
| 3 | `tick_vol_z` | +0.00352 | +0.00309 | +0.00395 |
| 4 | `ret_6` | +0.00181 | +0.00184 | +0.00178 |
| 5 | `vol_ratio_12_48` | +0.00109 | +0.00146 | +0.00073 |
| 6 | `ret_12` | +0.00103 | +0.00030 | +0.00176 |
| 7 | `range_atr` | +0.00083 | +0.00068 | +0.00099 |
| 8 | `cross_BTCUSD_ret1_lag1` | +0.00077 | +0.00059 | +0.00096 |
| 9 | `vol_ratio_6_24` | +0.00075 | +0.00063 | +0.00087 |
| 10 | `ret_1` | +0.00051 | +0.00036 | +0.00065 |

## Diagnosis & Next Methodology
- **Summary**: 2 / 10 (symbol, model) pairs passed the VALID gate (`N_VALID >= 100` & `Net ExpR > 0`), and 0 / 2 passing pairs remained positive on HOLDOUT.
- **Discriminative Power vs Cost**: Observed VALID mean AUC ranged from 0.5073 to 0.5251 (HOLDOUT: 0.5105 to 0.5224). At M5 with `1.0x` actual spread + `15%` slippage against `1.5 * ATR_M5` risk units, high-conviction probability thresholds (`>= 0.55`) must overcome both weak directional separability and spread-to-ATR drag.
- **Next Methodology**: (1) Test limit/pullback entry execution or tighter spread regimes (`spread_ratio < 1.0` during peak London/NY overlap), (2) test M15/H1 horizons where `ATR` is larger relative to spread, or (3) apply ML gating on pre-screened structural setups (e.g., session-open breakouts or cross-asset impulse shocks) rather than unconditional M5 bars.
