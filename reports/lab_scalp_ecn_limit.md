# ECN & Passive Limit-Pullback Scalping Lab (M1 & M5, 11 MT5 Pairs)

## 1. Methodology & Structural Fixes
- **Universe**: 11 MT5 pairs (`XAUUSD, XAGUSD, EURUSD, USDJPY, GBPJPY, GER40, USA100, USA500, USOIL.S, BTCUSD, ETHUSD`).
- **Chronological Splits**: `IS < 2024-01-01`, `VALID 2024-01-01..2025-06-30`, `HOLDOUT >= 2025-07-01`. Zero tuning on `HOLDOUT`.
- **Fix 1 — Adaptive Rolling SpreadGate (Zero Lookahead)**: `entry_spread <= 1.25 * rolling_20d_med_spread_shifted_1 + 1e-9` (20-day rolling median over active hours, forward-filled across inactive gaps, shifted by 1 bar).
- **Fix 2 — Execution Cost & Fill Tiers** (`SL = 1.5 * ATR14[t]`, `TP = 2.5 * ATR14[t]`, `MaxHold` in `{6, 12}` bars, conservative SL-first):
  - `Gross`: 0 cost (reference baseline).
  - `Market_Std_1.0x`: Market order at `open[t+1]`, cost = `1.15 * spread_px`.
  - `Market_ECN_0.35x`: Market order at `open[t+1]`, cost = `0.35 * spread_px + 0.15 * IS_med_spread_px` (ECN raw spread + round-turn commission proxy).
  - `Limit_Pullback`: Passive limit at `open[t+1] - dir * 0.25 * ATR14[t]` valid for `[t+1, t+2]` (favorable gap-through at `open[k]` else `limit_px`), cost = `0.20 * spread_px[fill_bar]`.
- **Multiple-Testing Control**: Benjamini-Hochberg FDR (`q < 0.10`) applied on `VALID` one-sided positive-expectancy p-values (`p_pos`, `N >= 10`) within each execution tier.

## 2. Adaptive Rolling SpreadGate vs Static IS SpreadGate (Active Hours)
| Symbol | TF | IS Med Spr (px) | ECN Comm (px) | Static Pass (IS / VAL / HO) | Adaptive Pass (IS / VAL / HO) |
|---|---|---:|---:|---|---|
| XAUUSD | M1 | 0.22000 | 0.03300 | 84.8% / 0.2% / 0.1% | 92.8% / 99.9% / 99.0% |
| XAGUSD | M1 | 0.02700 | 0.00405 | 67.2% / 1.1% / 0.0% | 97.9% / 99.8% / 91.8% |
| EURUSD | M1 | 0.00012 | 0.00002 | 95.9% / 0.6% / 0.1% | 99.4% / 99.8% / 99.7% |
| USDJPY | M1 | 0.01700 | 0.00255 | 96.0% / 59.5% / 17.8% | 99.0% / 98.6% / 94.7% |
| GBPJPY | M1 | 0.02700 | 0.00405 | 90.4% / 82.5% / 83.4% | 98.3% / 97.0% / 91.7% |
| GER40 | M1 | 1.10000 | 0.16500 | 99.4% / 99.0% / 99.6% | 99.3% / 97.1% / 99.7% |
| USA100 | M1 | 1.80000 | 0.27000 | 99.2% / 99.8% / 97.6% | 99.2% / 98.0% / 99.6% |
| USA500 | M1 | 0.32000 | 0.04800 | 84.0% / 7.6% / 0.0% | 98.0% / 98.1% / 99.1% |
| USOIL.S | M1 | 0.10000 | 0.01500 | 88.7% / 95.2% / 99.5% | 94.9% / 98.1% / 96.7% |
| BTCUSD | M1 | 2.42400 | 0.36360 | 70.3% / 56.5% / 0.0% | 96.0% / 82.4% / 92.0% |
| ETHUSD | M1 | 0.58000 | 0.08700 | 58.8% / 52.8% / 0.0% | 96.8% / 96.3% / 99.1% |
| XAUUSD | M5 | 0.22000 | 0.03300 | 85.1% / 0.2% / 0.1% | 92.6% / 99.8% / 98.7% |
| XAGUSD | M5 | 0.02700 | 0.00405 | 67.4% / 1.2% / 0.0% | 97.5% / 99.7% / 91.8% |
| EURUSD | M5 | 0.00012 | 0.00002 | 95.9% / 0.6% / 0.0% | 99.4% / 99.8% / 99.6% |
| USDJPY | M5 | 0.01700 | 0.00255 | 95.8% / 60.7% / 17.9% | 98.7% / 98.1% / 94.9% |
| GBPJPY | M5 | 0.02700 | 0.00405 | 90.8% / 82.7% / 83.7% | 98.1% / 96.8% / 91.7% |
| GER40 | M5 | 1.10000 | 0.16500 | 99.1% / 99.0% / 99.6% | 98.8% / 96.9% / 99.7% |
| USA100 | M5 | 1.80000 | 0.27000 | 99.0% / 99.6% / 97.5% | 99.0% / 97.8% / 99.6% |
| USA500 | M5 | 0.32000 | 0.04800 | 83.9% / 7.6% / 0.0% | 97.8% / 97.9% / 99.3% |
| USOIL.S | M5 | 0.10000 | 0.01500 | 88.3% / 94.6% / 99.1% | 94.4% / 97.6% / 96.3% |
| BTCUSD | M5 | 2.42400 | 0.36360 | 70.3% / 56.5% / 0.0% | 96.0% / 82.4% / 91.9% |
| ETHUSD | M5 | 0.58000 | 0.08700 | 58.7% / 52.8% / 0.0% | 96.8% / 96.3% / 99.1% |

## 3. Universe Summary Across 256 Setups
| Execution Tier | Cross-Split Gross/Net Survivors (`ExpR>0` all 3 splits) | Strict Survivors (`N>=10` & `ExpR>0` all 3 splits) | `VALID` BH-FDR Pass (`q<0.10`, `N>=10`) | `VALID` BH Pass & `HOLDOUT ExpR>0` |
|---|---:|---:|---:|---:|
| `Gross` | 65 | 65 | 10 | 8 |
| `Market_Std_1.0x` | 0 | 0 | 0 | 0 |
| `Market_ECN_0.35x` | 2 | 2 | 0 | 0 |
| `Limit_Pullback` | 4 | 4 | 0 | 0 |

## 4. `VALID` BH-FDR Flagged Candidates (`q < 0.10`, `ExpR > 0`, `N >= 10`)
### Tier: `Market_Std_1.0x` (0 flagged on `VALID`)
_No setups passed Benjamini-Hochberg FDR (`q < 0.10`) on `VALID`._

### Tier: `Market_ECN_0.35x` (0 flagged on `VALID`)
_No setups passed Benjamini-Hochberg FDR (`q < 0.10`) on `VALID`._

### Tier: `Limit_Pullback` (0 flagged on `VALID`)
_No setups passed Benjamini-Hochberg FDR (`q < 0.10`) on `VALID`._

## 5. Cross-Split Net Survivors (`ExpR > 0` & `N >= 10` in IS, VALID, HOLDOUT)
### Tier: `Market_Std_1.0x` (0 cross-split survivors)
_No cross-split Net survivors._

### Tier: `Market_ECN_0.35x` (2 cross-split survivors)
| Setup | Family | VALID BH-q | Split | N | WR | PF | ExpR | t-stat | p-val |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|
| GBPJPY M5 E2_Shock_4ATR Follow (6b) | E2_Shock_4ATR | 1.0000 | IS | 79 | 48.1% | 1.15 | +0.1361 | +0.99 | 0.3253 |
| GBPJPY M5 E2_Shock_4ATR Follow (6b) | E2_Shock_4ATR | 1.0000 | VALID | 67 | 46.3% | 0.88 | +0.0211 | +0.16 | 0.8758 |
| GBPJPY M5 E2_Shock_4ATR Follow (6b) | E2_Shock_4ATR | 1.0000 | HOLDOUT | 32 | 59.4% | 1.25 | +0.3290 | +1.59 | 0.1231 |
| USA100 M5 E2_Shock_4ATR Follow (6b) | E2_Shock_4ATR | 1.0000 | IS | 137 | 45.3% | 1.23 | +0.1142 | +1.07 | 0.2875 |
| USA100 M5 E2_Shock_4ATR Follow (6b) | E2_Shock_4ATR | 1.0000 | VALID | 114 | 40.4% | 0.88 | +0.0101 | +0.09 | 0.9310 |
| USA100 M5 E2_Shock_4ATR Follow (6b) | E2_Shock_4ATR | 1.0000 | HOLDOUT | 94 | 44.7% | 1.53 | +0.0900 | +0.70 | 0.4869 |

### Tier: `Limit_Pullback` (4 cross-split survivors)
| Setup | Family | VALID BH-q | Split | N | WR | PF | ExpR | t-stat | p-val | Fill% |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| GBPJPY M5 E2_Shock_4ATR Follow (6b) | E2_Shock_4ATR | 1.0000 | IS | 65 | 47.7% | 1.12 | +0.1359 | +0.90 | 0.3724 | 82.3% |
| GBPJPY M5 E2_Shock_4ATR Follow (6b) | E2_Shock_4ATR | 1.0000 | VALID | 58 | 43.1% | 0.91 | +0.0786 | +0.56 | 0.5806 | 86.6% |
| GBPJPY M5 E2_Shock_4ATR Follow (6b) | E2_Shock_4ATR | 1.0000 | HOLDOUT | 26 | 50.0% | 0.87 | +0.1719 | +0.74 | 0.4666 | 81.2% |
| GBPJPY M5 E1_Shock_3ATR Follow (6b) | E1_Shock_3ATR | 1.0000 | IS | 140 | 44.3% | 1.01 | +0.0306 | +0.31 | 0.7559 | 83.3% |
| GBPJPY M5 E1_Shock_3ATR Follow (6b) | E1_Shock_3ATR | 1.0000 | VALID | 121 | 43.8% | 1.01 | +0.0704 | +0.72 | 0.4749 | 88.3% |
| GBPJPY M5 E1_Shock_3ATR Follow (6b) | E1_Shock_3ATR | 1.0000 | HOLDOUT | 58 | 50.0% | 1.05 | +0.1218 | +0.86 | 0.3936 | 90.6% |
| BTCUSD->USA100 Follow (60m) | F1_CrossImpulse | 0.5478 | IS | 1990 | 45.6% | 1.18 | +0.0540 | +2.07 | 0.0388 | 76.2% |
| BTCUSD->USA100 Follow (60m) | F1_CrossImpulse | 0.5478 | VALID | 1514 | 46.6% | 1.21 | +0.0865 | +2.86 | 0.0043 | 77.8% |
| BTCUSD->USA100 Follow (60m) | F1_CrossImpulse | 0.5478 | HOLDOUT | 1059 | 44.0% | 1.02 | +0.0108 | +0.31 | 0.7543 | 77.1% |
| BTCUSD->GER40 Follow (30m) | F1_CrossImpulse | 1.0000 | IS | 2153 | 47.9% | 1.02 | +0.0098 | +0.49 | 0.6270 | 75.3% |
| BTCUSD->GER40 Follow (30m) | F1_CrossImpulse | 1.0000 | VALID | 1591 | 48.0% | 1.03 | +0.0063 | +0.26 | 0.7924 | 76.1% |
| BTCUSD->GER40 Follow (30m) | F1_CrossImpulse | 1.0000 | HOLDOUT | 1120 | 46.9% | 0.96 | +0.0035 | +0.12 | 0.9015 | 75.8% |

## 6. Cross-Split Gross Survivors (`Gross ExpR > 0` & `N >= 10` all 3 splits: 65 setups) — Tier Comparison
| Setup | Family | Gross (IS/VAL/HO ExpR) | Std_1.0x (IS/VAL/HO ExpR) | ECN_0.35x (IS/VAL/HO ExpR) | Limit_Pullback (IS/VAL/HO ExpR, Fill%) |
|---|---|---|---|---|---|
| XAGUSD M5 E2_Shock_4ATR Fade (6b) | E2_Shock_4ATR | +0.108/+0.212/+0.068 | -0.389/-0.378/-0.324 | -0.108/-0.023/-0.072 | -0.031/+0.017/+0.065 (91%) |
| GBPJPY M1 E2_Shock_4ATR Follow (6b) | E2_Shock_4ATR | +0.056/+0.131/+0.034 | -0.430/-0.428/-0.411 | -0.153/-0.103/-0.152 | -0.126/-0.050/-0.114 (85%) |
| XAUUSD M1 E2_Shock_4ATR Fade (6b) | E2_Shock_4ATR | +0.055/+0.107/+0.005 | -0.175/-0.117/-0.102 | -0.046/+0.017/-0.036 | -0.051/+0.055/-0.134 (81%) |
| GBPJPY M5 E2_Shock_4ATR Follow (6b) | E2_Shock_4ATR | +0.212/+0.100/+0.412 | +0.036/-0.086/+0.212 | +0.136/+0.021/+0.329 | +0.136/+0.079/+0.172 (81%) |
| USA100 M5 E1_Shock_3ATR Follow (6b) | E1_Shock_3ATR | +0.033/+0.099/+0.026 | -0.059/+0.025/-0.041 | -0.009/+0.064/-0.003 | -0.041/-0.084/+0.003 (90%) |
| XAGUSD M1 E1_Shock_3ATR Fade (6b) | E1_Shock_3ATR | +0.106/+0.094/+0.065 | -1.716/-1.696/-0.984 | -0.670/-0.615/-0.308 | -0.301/-0.299/-0.228 (79%) |
| USDJPY M1 E2_Shock_4ATR Follow (6b) | E2_Shock_4ATR | +0.110/+0.080/+0.045 | -0.466/-0.700/-0.723 | -0.139/-0.240/-0.262 | -0.118/-0.213/-0.157 (86%) |
| BTCUSD->XAGUSD Follow (60m) | F1_CrossImpulse | +0.028/+0.077/+0.010 | -0.592/-0.530/-0.287 | -0.235/-0.165/-0.096 | -0.091/-0.053/-0.014 (78%) |
| ETHUSD M5 E2_Shock_4ATR Follow (6b) | E2_Shock_4ATR | +0.007/+0.075/+0.016 | -0.160/-0.190/-0.932 | -0.064/-0.015/-0.287 | -0.161/-0.008/-0.194 (91%) |
| GBPJPY M5 E1_Shock_3ATR Follow (6b) | E1_Shock_3ATR | +0.107/+0.072/+0.218 | -0.089/-0.126/-0.013 | +0.022/-0.012/+0.122 | +0.031/+0.070/+0.122 (91%) |
| BTCUSD->USA500 Follow (60m) | F1_CrossImpulse | +0.104/+0.068/+0.019 | +0.040/-0.028/-0.050 | +0.076/+0.029/-0.008 | +0.095/+0.055/-0.036 (77%) |
| ETHUSD M5 E1_Shock_3ATR Follow (6b) | E1_Shock_3ATR | +0.014/+0.068/+0.050 | -0.179/-0.223/-0.937 | -0.068/-0.030/-0.266 | -0.103/-0.022/-0.169 (88%) |
| BTCUSD->GBPJPY Follow (60m) | F1_CrossImpulse | +0.068/+0.065/+0.004 | -0.141/-0.159/-0.251 | -0.023/-0.030/-0.104 | +0.022/+0.044/-0.046 (76%) |
| XAGUSD M1 E2_Shock_4ATR Fade (6b) | E2_Shock_4ATR | +0.120/+0.060/+0.081 | -1.533/-1.489/-0.872 | -0.584/-0.552/-0.257 | -0.227/-0.314/-0.206 (81%) |
| USA500->XAGUSD Fade (60m) | F1_CrossImpulse | +0.003/+0.059/+0.019 | -0.482/-0.386/-0.230 | -0.204/-0.118/-0.070 | -0.103/+0.001/-0.081 (75%) |
| XAGUSD M5 E1_Shock_3ATR Fade (6b) | E1_Shock_3ATR | +0.135/+0.056/+0.056 | -0.432/-0.559/-0.355 | -0.108/-0.188/-0.092 | -0.102/-0.067/-0.042 (84%) |
| USA500->USDJPY Follow (60m) | F1_CrossImpulse | +0.020/+0.055/+0.050 | -0.174/-0.107/-0.234 | -0.064/-0.011/-0.064 | -0.037/-0.043/-0.008 (77%) |
| BTCUSD M1 E3_Streak4_3ATR Fade (6b) | E3_Streak4_3ATR | +0.063/+0.051/+0.062 | -0.182/-0.468/-1.533 | -0.042/-0.114/-0.433 | -0.126/-0.165/-0.359 (69%) |
| ETHUSD M1 E3_Streak4_3ATR Fade (6b) | E3_Streak4_3ATR | +0.045/+0.050/+0.035 | -0.547/-0.676/-2.701 | -0.203/-0.200/-0.840 | -0.187/-0.169/-0.528 (71%) |
| BTCUSD->USA100 Follow (30m) | F1_CrossImpulse | +0.033/+0.047/+0.033 | -0.041/-0.015/-0.014 | -0.000/+0.018/+0.013 | -0.015/+0.007/-0.016 (76%) |
| BTCUSD->XAGUSD Follow (30m) | F1_CrossImpulse | +0.005/+0.046/+0.044 | -0.610/-0.556/-0.245 | -0.256/-0.194/-0.060 | -0.131/-0.083/-0.008 (77%) |
| USA100 M5 E2_Shock_4ATR Follow (6b) | E2_Shock_4ATR | +0.149/+0.042/+0.117 | +0.072/-0.026/+0.054 | +0.114/+0.010/+0.090 | +0.111/-0.221/+0.070 (87%) |
| USDJPY M1 E3_Streak4_3ATR Fade (6b) | E3_Streak4_3ATR | +0.038/+0.041/+0.020 | -0.548/-0.606/-0.817 | -0.215/-0.225/-0.318 | -0.132/-0.143/-0.175 (71%) |
| XAGUSD M5 E3_Streak4_3ATR Fade (6b) | E3_Streak4_3ATR | +0.005/+0.040/+0.023 | -0.669/-0.622/-0.408 | -0.283/-0.224/-0.134 | -0.131/-0.119/-0.075 (75%) |
| XAUUSD M1 E3_Streak4_3ATR Fade (6b) | E3_Streak4_3ATR | +0.056/+0.036/+0.025 | -0.270/-0.256/-0.121 | -0.085/-0.081/-0.032 | -0.068/-0.061/-0.046 (75%) |
| EURUSD M1 E3_Streak4_3ATR Fade (6b) | E3_Streak4_3ATR | +0.046/+0.035/+0.038 | -0.427/-0.721/-0.762 | -0.157/-0.271/-0.282 | -0.108/-0.158/-0.155 (74%) |
| BTCUSD M5 E3_Streak4_3ATR Fade (6b) | E3_Streak4_3ATR | +0.030/+0.034/+0.031 | -0.042/-0.139/-0.447 | -0.001/-0.021/-0.117 | -0.050/-0.039/-0.121 (74%) |
| USA500->USDJPY Follow (30m) | F1_CrossImpulse | +0.026/+0.034/+0.026 | -0.166/-0.125/-0.258 | -0.057/-0.031/-0.088 | -0.040/+0.006/-0.008 (77%) |
| USA500->BTCUSD Follow (60m) | F1_CrossImpulse | +0.001/+0.032/+0.009 | -0.036/-0.128/-0.201 | -0.014/-0.018/-0.056 | -0.035/-0.047/-0.100 (78%) |
| USA500 M1 E3_Streak4_3ATR Fade (6b) | E3_Streak4_3ATR | +0.036/+0.032/+0.026 | -0.156/-0.230/-0.218 | -0.047/-0.073/-0.069 | -0.031/-0.050/-0.051 (76%) |

## 7. Diagnosis & Next Methodology
- **Adaptive SpreadGate Effect**: Replacing static `1.2 * IS_med` with causal `1.25 * rolling_20d_med` restored `HOLDOUT` sample coverage across previously starved symbols (`XAUUSD`, `XAGUSD`, `EURUSD`, `USA500`, `BTCUSD`, `ETHUSD`), yielding **65** cross-split Gross survivors (`N >= 10` in all 3 splits) across **256** tested setups.
- **Execution Tier & BH-FDR (`q < 0.10` on `VALID`)**: `Market_Std_1.0x`: **0** `VALID` BH-FDR passes (**0** positive in `HOLDOUT`); `Market_ECN_0.35x`: **0** `VALID` BH-FDR passes (**0** positive in `HOLDOUT`); `Limit_Pullback`: **0** `VALID` BH-FDR passes (**0** positive in `HOLDOUT`).
- **Next Methodology**: (1) For any `VALID` BH-FDR + `HOLDOUT` survivors, verify adverse-selection sensitivity on `Limit_Pullback` (tick-level fill vs bar-level low/high touch) and test M15/H1 horizons where `ATR` is 2x-4x larger relative to spread; (2) if zero setups pass BH-FDR + `HOLDOUT` even under `Market_ECN_0.35x` and `Limit_Pullback`, conclude that M1/M5 fixed-ATR triple-barrier scalping on these 6 signal families lacks sufficient gross alpha density and pivot to M15/H1 or conditional ML/regime-filtered execution.
