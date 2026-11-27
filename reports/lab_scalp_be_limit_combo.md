# Lab E: BE_Trail + ECN / Limit_Pullback Combo Study

## 1. Experiment Design & Data Diagnostics
- **Symbols**: `GER40`, `USA100`, `GBPJPY`, `USA500`
- **Timeframes**: `M5` (`MaxHold=12` / 60m), `M15` (`MaxHold=8` / 120m), `H1` (`MaxHold=8` / 8h)
- **Sessions (Broker Server Time)**:
  - `GER40`, `GBPJPY`: `London_Open` (`09..13`), `NY_Overlap` (`14..18`), `Full_Liquid` (`09..21`)
  - `USA100`, `USA500`: `NY_Open` (`15..19`), `Full_Liquid` (`09..21`)
- **Signals**: `Trend24_Pullback`, `Impulse_2ATR_Follow`, `Range_Breakout_6`, `Donch20_Pullback1`
- **Exit Management (`BE_Trail`)**: `SL = 1.5*ATR14`, move SL to `Entry + 0.1*ATR14` once `+1.0*ATR14` reached, `TP = 3.0*ATR14` (conservative SL-first intrabar ordering)
- **Execution Modes**:
  - `Market_Std_1.0x`: `open[t+1]`, cost = `1.15 * spread_px[entry_bar]`
  - `Market_ECN_0.35x`: `open[t+1]`, cost = `0.35 * spread_px[entry_bar] + 0.15 * IS_med_spread_px`
  - `Limit_Pullback`: limit at `open[t+1] - dir * 0.25 * ATR14[t]` valid `[t+1, t+2]`, cost = `0.20 * spread_px[fill_bar]`
- **Causal SpreadGate**: `entry_spread <= 1.25 * rolling_20d_med_spread_shifted_1 + 1e-9`
- **Splits**: `IS < 2024-01-01` | `VALID 2024-01-01..2025-06-30` | `HOLDOUT >= 2025-07-01`
- **Multiple Testing**: BH-FDR (`q < 0.05` and `q < 0.10`) on `VALID` one-sided `p_pos` (`N >= 30`) within each execution tier, then `HOLDOUT` evaluated once.

### Data & SpreadGate Diagnostics
| Symbol | TF | Bars | Point | IS Med Spread (px) | IS Comp p25 | SpreadGate Pass (09..21: IS / VA / HO) |
|---|---|---:|---:|---:|---:|---|
| GER40 | M5 | 242,796 | 0.01000 | 1.10000 | 0.810 | 98.8% / 96.9% / 99.7% |
| GER40 | M15 | 80,953 | 0.01000 | 1.10000 | 0.804 | 97.1% / 96.3% / 99.6% |
| GER40 | H1 | 20,457 | 0.01000 | 1.10000 | 0.869 | 95.7% / 95.4% / 98.8% |
| USA100 | M5 | 352,983 | 0.01000 | 1.80000 | 0.867 | 99.0% / 97.8% / 99.6% |
| USA100 | M15 | 117,698 | 0.01000 | 1.80000 | 0.970 | 98.2% / 97.2% / 99.5% |
| USA100 | H1 | 29,457 | 0.01000 | 1.80000 | 0.649 | 97.4% / 96.8% / 99.5% |
| GBPJPY | M5 | 373,151 | 0.00100 | 0.02700 | 0.843 | 98.1% / 96.8% / 91.7% |
| GBPJPY | M15 | 124,435 | 0.00100 | 0.02700 | 0.866 | 97.6% / 95.7% / 91.2% |
| GBPJPY | H1 | 31,117 | 0.00100 | 0.02700 | 0.974 | 96.4% / 95.3% / 88.3% |
| USA500 | M5 | 352,879 | 0.01000 | 0.32000 | 0.870 | 97.8% / 97.9% / 99.3% |
| USA500 | M15 | 117,696 | 0.01000 | 0.32000 | 0.968 | 97.1% / 97.3% / 99.4% |
| USA500 | H1 | 29,462 | 0.01000 | 0.32000 | 0.668 | 96.4% / 96.8% / 99.7% |

## 2. Execution Tier Summary & BH-FDR Funnel (120 Setups per Tier)
| Execution Tier | Total Setups | VALID N>=30 | VALID ExpR>0 | BH-FDR q<0.10 | BH-FDR q<0.05 | Cross-Split Survivors (IS/VA/HO > 0, N>=30) | FDR q<0.10 + HO>0 (N>=30) | FDR q<0.05 + HO>0 (N>=30) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Market_Std_1.0x | 120 | 115 | 35 | 0 | 0 | 12 | 0 | 0 |
| Market_ECN_0.35x | 120 | 115 | 48 | 0 | 0 | 28 | 0 | 0 |
| Limit_Pullback | 120 | 115 | 42 | 0 | 0 | 16 | 0 | 0 |

## 3. VALID BH-FDR (`q < 0.10`) Candidates & HOLDOUT Evaluation
_No setups passed BH-FDR `q < 0.10` on VALID (N >= 30)._

## 4. Cross-Split Survivors (`IS`, `VALID`, `HOLDOUT` all `ExpR > 0` and `N >= 30`)
| Tier | Symbol | TF | Session | Signal | q_VALID | Split | N | WR | PF | ExpR | t-stat | p-val | Fill% |
|---|---|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| Market_ECN_0.35x | USA500 | H1 | NY_Open | Impulse_2ATR_Follow | - | IS | 204 | 56.4% | 1.29 | +0.1563R | +1.80 | 0.07299 | 100.0% |
| Market_ECN_0.35x | USA500 | H1 | NY_Open | Impulse_2ATR_Follow | 0.7133 | VALID | 141 | 65.2% | 1.51 | +0.1249R | +1.34 | 0.1838 | 100.0% |
| Market_ECN_0.35x | USA500 | H1 | NY_Open | Impulse_2ATR_Follow | - | HOLDOUT | 129 | 58.1% | 1.34 | +0.1246R | +1.21 | 0.2294 | 100.0% |
| Market_Std_1.0x | USA500 | H1 | NY_Open | Impulse_2ATR_Follow | - | IS | 204 | 56.4% | 1.26 | +0.1390R | +1.60 | 0.1105 | 100.0% |
| Market_Std_1.0x | USA500 | H1 | NY_Open | Impulse_2ATR_Follow | 1 | VALID | 141 | 63.8% | 1.44 | +0.1016R | +1.09 | 0.2795 | 100.0% |
| Market_Std_1.0x | USA500 | H1 | NY_Open | Impulse_2ATR_Follow | - | HOLDOUT | 129 | 57.4% | 1.29 | +0.1028R | +1.00 | 0.3209 | 100.0% |
| Market_ECN_0.35x | GER40 | H1 | NY_Overlap | Donch20_Pullback1 | - | IS | 112 | 60.7% | 1.09 | +0.0689R | +0.75 | 0.4545 | 100.0% |
| Market_ECN_0.35x | GER40 | H1 | NY_Overlap | Donch20_Pullback1 | 0.9899 | VALID | 88 | 56.8% | 0.97 | +0.0770R | +0.77 | 0.446 | 100.0% |
| Market_ECN_0.35x | GER40 | H1 | NY_Overlap | Donch20_Pullback1 | - | HOLDOUT | 87 | 71.3% | 1.93 | +0.2496R | +2.26 | 0.02608 | 100.0% |
| Market_Std_1.0x | GER40 | H1 | NY_Overlap | Donch20_Pullback1 | - | IS | 112 | 60.7% | 1.07 | +0.0616R | +0.67 | 0.5035 | 100.0% |
| Market_Std_1.0x | GER40 | H1 | NY_Overlap | Donch20_Pullback1 | 1 | VALID | 88 | 56.8% | 0.96 | +0.0697R | +0.69 | 0.4904 | 100.0% |
| Market_Std_1.0x | GER40 | H1 | NY_Overlap | Donch20_Pullback1 | - | HOLDOUT | 87 | 71.3% | 1.90 | +0.2411R | +2.19 | 0.03149 | 100.0% |
| Limit_Pullback | GBPJPY | M15 | London_Open | Impulse_2ATR_Follow | - | IS | 151 | 61.6% | 1.39 | +0.0940R | +1.04 | 0.3019 | 85.3% |
| Limit_Pullback | GBPJPY | M15 | London_Open | Impulse_2ATR_Follow | 0.9946 | VALID | 83 | 60.2% | 1.42 | +0.1221R | +0.98 | 0.3285 | 86.5% |
| Limit_Pullback | GBPJPY | M15 | London_Open | Impulse_2ATR_Follow | - | HOLDOUT | 63 | 63.5% | 1.09 | +0.0615R | +0.46 | 0.6498 | 87.5% |
| Market_ECN_0.35x | USA100 | H1 | NY_Open | Impulse_2ATR_Follow | - | IS | 239 | 53.6% | 1.08 | +0.0573R | +0.74 | 0.4583 | 100.0% |
| Market_ECN_0.35x | USA100 | H1 | NY_Open | Impulse_2ATR_Follow | 0.9899 | VALID | 162 | 59.9% | 1.37 | +0.0667R | +0.75 | 0.4561 | 100.0% |
| Market_ECN_0.35x | USA100 | H1 | NY_Open | Impulse_2ATR_Follow | - | HOLDOUT | 144 | 58.3% | 1.68 | +0.1937R | +1.97 | 0.05117 | 100.0% |
| Market_ECN_0.35x | GER40 | H1 | Full_Liquid | Donch20_Pullback1 | - | IS | 332 | 62.0% | 1.07 | +0.0534R | +1.12 | 0.2623 | 100.0% |
| Market_ECN_0.35x | GER40 | H1 | Full_Liquid | Donch20_Pullback1 | 0.5364 | VALID | 232 | 62.1% | 1.19 | +0.1101R | +1.80 | 0.07278 | 100.0% |
| Market_ECN_0.35x | GER40 | H1 | Full_Liquid | Donch20_Pullback1 | - | HOLDOUT | 273 | 64.8% | 1.44 | +0.1367R | +2.37 | 0.01871 | 100.0% |
| Limit_Pullback | USA500 | H1 | NY_Open | Impulse_2ATR_Follow | - | IS | 175 | 48.0% | 1.11 | +0.0907R | +0.93 | 0.3524 | 87.1% |
| Limit_Pullback | USA500 | H1 | NY_Open | Impulse_2ATR_Follow | 0.9946 | VALID | 124 | 51.6% | 1.11 | +0.0468R | +0.43 | 0.6693 | 89.9% |
| Limit_Pullback | USA500 | H1 | NY_Open | Impulse_2ATR_Follow | - | HOLDOUT | 110 | 57.3% | 1.60 | +0.2551R | +2.10 | 0.0376 | 87.3% |
| Market_ECN_0.35x | GER40 | M5 | NY_Overlap | Impulse_2ATR_Follow | - | IS | 233 | 58.4% | 1.17 | +0.0467R | +0.62 | 0.5344 | 100.0% |
| Market_ECN_0.35x | GER40 | M5 | NY_Overlap | Impulse_2ATR_Follow | 0.9899 | VALID | 142 | 60.6% | 1.10 | +0.0657R | +0.69 | 0.4893 | 100.0% |
| Market_ECN_0.35x | GER40 | M5 | NY_Overlap | Impulse_2ATR_Follow | - | HOLDOUT | 101 | 59.4% | 1.19 | +0.0672R | +0.61 | 0.5461 | 100.0% |
| Market_Std_1.0x | GER40 | H1 | Full_Liquid | Donch20_Pullback1 | - | IS | 332 | 61.7% | 1.04 | +0.0460R | +0.97 | 0.3337 | 100.0% |
| Market_Std_1.0x | GER40 | H1 | Full_Liquid | Donch20_Pullback1 | 1 | VALID | 232 | 61.6% | 1.17 | +0.1025R | +1.68 | 0.0946 | 100.0% |
| Market_Std_1.0x | GER40 | H1 | Full_Liquid | Donch20_Pullback1 | - | HOLDOUT | 273 | 64.8% | 1.41 | +0.1278R | +2.21 | 0.0278 | 100.0% |
| Market_ECN_0.35x | GER40 | H1 | Full_Liquid | Trend24_Pullback | - | IS | 855 | 60.9% | 1.08 | +0.0449R | +1.50 | 0.1351 | 100.0% |
| Market_ECN_0.35x | GER40 | H1 | Full_Liquid | Trend24_Pullback | 0.5364 | VALID | 573 | 58.6% | 1.05 | +0.0624R | +1.66 | 0.09771 | 100.0% |
| Market_ECN_0.35x | GER40 | H1 | Full_Liquid | Trend24_Pullback | - | HOLDOUT | 752 | 58.6% | 1.13 | +0.0524R | +1.47 | 0.1429 | 100.0% |
| Market_ECN_0.35x | USA500 | M15 | NY_Open | Impulse_2ATR_Follow | - | IS | 283 | 58.7% | 1.10 | +0.0648R | +0.94 | 0.3456 | 100.0% |
| Market_ECN_0.35x | USA500 | M15 | NY_Open | Impulse_2ATR_Follow | 0.9899 | VALID | 196 | 58.7% | 1.21 | +0.0445R | +0.55 | 0.5854 | 100.0% |
| Market_ECN_0.35x | USA500 | M15 | NY_Open | Impulse_2ATR_Follow | - | HOLDOUT | 219 | 61.6% | 1.21 | +0.0704R | +0.93 | 0.3539 | 100.0% |
| Limit_Pullback | GBPJPY | H1 | London_Open | Range_Breakout_6 | - | IS | 248 | 56.0% | 1.09 | +0.0437R | +0.60 | 0.5484 | 85.5% |
| Limit_Pullback | GBPJPY | H1 | London_Open | Range_Breakout_6 | 0.9946 | VALID | 135 | 59.3% | 1.27 | +0.0972R | +0.97 | 0.3314 | 79.4% |
| Limit_Pullback | GBPJPY | H1 | London_Open | Range_Breakout_6 | - | HOLDOUT | 123 | 62.6% | 1.06 | +0.0677R | +0.73 | 0.4666 | 79.9% |
| Limit_Pullback | GER40 | H1 | NY_Overlap | Donch20_Pullback1 | - | IS | 89 | 55.1% | 1.03 | +0.0404R | +0.39 | 0.6962 | 79.5% |
| Limit_Pullback | GER40 | H1 | NY_Overlap | Donch20_Pullback1 | 0.9946 | VALID | 74 | 55.4% | 1.34 | +0.1834R | +1.67 | 0.1 | 83.1% |
| Limit_Pullback | GER40 | H1 | NY_Overlap | Donch20_Pullback1 | - | HOLDOUT | 68 | 66.2% | 1.97 | +0.3032R | +2.22 | 0.02997 | 79.1% |
| Market_Std_1.0x | USA100 | H1 | NY_Open | Impulse_2ATR_Follow | - | IS | 239 | 53.6% | 1.05 | +0.0404R | +0.52 | 0.6009 | 100.0% |
| Market_Std_1.0x | USA100 | H1 | NY_Open | Impulse_2ATR_Follow | 1 | VALID | 162 | 59.3% | 1.34 | +0.0527R | +0.59 | 0.5566 | 100.0% |
| Market_Std_1.0x | USA100 | H1 | NY_Open | Impulse_2ATR_Follow | - | HOLDOUT | 144 | 58.3% | 1.64 | +0.1807R | +1.83 | 0.06878 | 100.0% |
| Market_Std_1.0x | GER40 | H1 | Full_Liquid | Trend24_Pullback | - | IS | 855 | 60.7% | 1.06 | +0.0372R | +1.24 | 0.2155 | 100.0% |
| Market_Std_1.0x | GER40 | H1 | Full_Liquid | Trend24_Pullback | 1 | VALID | 573 | 58.3% | 1.03 | +0.0548R | +1.46 | 0.1457 | 100.0% |
| Market_Std_1.0x | GER40 | H1 | Full_Liquid | Trend24_Pullback | - | HOLDOUT | 752 | 58.6% | 1.11 | +0.0435R | +1.22 | 0.2243 | 100.0% |
| Market_ECN_0.35x | USA500 | H1 | Full_Liquid | Impulse_2ATR_Follow | - | IS | 262 | 56.1% | 1.18 | +0.1033R | +1.40 | 0.1624 | 100.0% |
| Market_ECN_0.35x | USA500 | H1 | Full_Liquid | Impulse_2ATR_Follow | 1 | VALID | 184 | 59.8% | 1.12 | +0.0366R | +0.45 | 0.6548 | 100.0% |
| Market_ECN_0.35x | USA500 | H1 | Full_Liquid | Impulse_2ATR_Follow | - | HOLDOUT | 154 | 57.8% | 1.31 | +0.0994R | +1.08 | 0.2802 | 100.0% |
| Market_ECN_0.35x | GER40 | M5 | NY_Overlap | Range_Breakout_6 | - | IS | 357 | 61.6% | 0.98 | +0.0365R | +0.67 | 0.5009 | 100.0% |
| Market_ECN_0.35x | GER40 | M5 | NY_Overlap | Range_Breakout_6 | 0.7183 | VALID | 195 | 60.5% | 1.14 | +0.0900R | +1.13 | 0.2599 | 100.0% |
| Market_ECN_0.35x | GER40 | M5 | NY_Overlap | Range_Breakout_6 | - | HOLDOUT | 177 | 56.5% | 1.07 | +0.0654R | +0.76 | 0.4467 | 100.0% |
| Market_ECN_0.35x | GER40 | M5 | London_Open | Donch20_Pullback1 | - | IS | 1264 | 59.7% | 1.05 | +0.0358R | +1.21 | 0.2283 | 100.0% |
| Market_ECN_0.35x | GER40 | M5 | London_Open | Donch20_Pullback1 | 0.7183 | VALID | 870 | 60.1% | 1.07 | +0.0462R | +1.27 | 0.2046 | 100.0% |
| Market_ECN_0.35x | GER40 | M5 | London_Open | Donch20_Pullback1 | - | HOLDOUT | 979 | 61.3% | 1.15 | +0.0535R | +1.58 | 0.114 | 100.0% |
| Limit_Pullback | GER40 | H1 | Full_Liquid | Donch20_Pullback1 | - | IS | 247 | 59.5% | 0.98 | +0.0355R | +0.61 | 0.5398 | 70.8% |
| Limit_Pullback | GER40 | H1 | Full_Liquid | Donch20_Pullback1 | 0.7361 | VALID | 186 | 60.8% | 1.37 | +0.1536R | +2.25 | 0.0256 | 77.2% |
| Limit_Pullback | GER40 | H1 | Full_Liquid | Donch20_Pullback1 | - | HOLDOUT | 212 | 60.8% | 1.70 | +0.2099R | +2.91 | 0.004 | 76.3% |
| Market_ECN_0.35x | USA100 | H1 | Full_Liquid | Impulse_2ATR_Follow | - | IS | 292 | 54.5% | 1.03 | +0.0234R | +0.35 | 0.7284 | 100.0% |
| Market_ECN_0.35x | USA100 | H1 | Full_Liquid | Impulse_2ATR_Follow | 1 | VALID | 196 | 57.7% | 1.24 | +0.0397R | +0.49 | 0.6238 | 100.0% |
| Market_ECN_0.35x | USA100 | H1 | Full_Liquid | Impulse_2ATR_Follow | - | HOLDOUT | 159 | 59.7% | 1.76 | +0.2260R | +2.42 | 0.01678 | 100.0% |
| Market_ECN_0.35x | USA500 | M15 | Full_Liquid | Impulse_2ATR_Follow | - | IS | 536 | 57.3% | 1.05 | +0.0282R | +0.58 | 0.5621 | 100.0% |
| Market_ECN_0.35x | USA500 | M15 | Full_Liquid | Impulse_2ATR_Follow | 1 | VALID | 372 | 55.4% | 1.26 | +0.0231R | +0.39 | 0.6932 | 100.0% |
| Market_ECN_0.35x | USA500 | M15 | Full_Liquid | Impulse_2ATR_Follow | - | HOLDOUT | 326 | 59.8% | 1.08 | +0.0583R | +0.95 | 0.3448 | 100.0% |
| Market_ECN_0.35x | USA500 | M15 | NY_Open | Range_Breakout_6 | - | IS | 208 | 59.1% | 0.93 | +0.0481R | +0.61 | 0.5399 | 100.0% |
| Market_ECN_0.35x | USA500 | M15 | NY_Open | Range_Breakout_6 | 0.9899 | VALID | 111 | 63.1% | 1.47 | +0.0618R | +0.62 | 0.5344 | 100.0% |
| Market_ECN_0.35x | USA500 | M15 | NY_Open | Range_Breakout_6 | - | HOLDOUT | 103 | 58.3% | 0.97 | +0.0196R | +0.18 | 0.8576 | 100.0% |
| Limit_Pullback | GBPJPY | M15 | London_Open | Donch20_Pullback1 | - | IS | 481 | 56.1% | 1.04 | +0.0196R | +0.41 | 0.6855 | 76.0% |
| Limit_Pullback | GBPJPY | M15 | London_Open | Donch20_Pullback1 | 0.9946 | VALID | 324 | 58.3% | 1.08 | +0.0761R | +1.34 | 0.1813 | 79.6% |
| Limit_Pullback | GBPJPY | M15 | London_Open | Donch20_Pullback1 | - | HOLDOUT | 270 | 61.9% | 1.45 | +0.1599R | +2.50 | 0.013 | 74.8% |
| Market_Std_1.0x | GER40 | M5 | NY_Overlap | Impulse_2ATR_Follow | - | IS | 233 | 54.9% | 1.10 | +0.0185R | +0.25 | 0.8054 | 100.0% |
| Market_Std_1.0x | GER40 | M5 | NY_Overlap | Impulse_2ATR_Follow | 1 | VALID | 142 | 58.5% | 1.04 | +0.0418R | +0.44 | 0.6594 | 100.0% |
| Market_Std_1.0x | GER40 | M5 | NY_Overlap | Impulse_2ATR_Follow | - | HOLDOUT | 101 | 55.4% | 1.13 | +0.0440R | +0.40 | 0.6924 | 100.0% |
| Limit_Pullback | USA500 | H1 | Full_Liquid | Impulse_2ATR_Follow | - | IS | 219 | 49.3% | 1.08 | +0.0672R | +0.80 | 0.4268 | 85.9% |
| Limit_Pullback | USA500 | H1 | Full_Liquid | Impulse_2ATR_Follow | 0.9946 | VALID | 161 | 51.6% | 1.06 | +0.0183R | +0.20 | 0.8452 | 89.9% |
| Limit_Pullback | USA500 | H1 | Full_Liquid | Impulse_2ATR_Follow | - | HOLDOUT | 133 | 57.1% | 1.52 | +0.2010R | +1.90 | 0.06014 | 88.1% |
| Market_ECN_0.35x | GER40 | M5 | Full_Liquid | Impulse_2ATR_Follow | - | IS | 535 | 59.1% | 1.18 | +0.0369R | +0.76 | 0.4469 | 100.0% |
| Market_ECN_0.35x | GER40 | M5 | Full_Liquid | Impulse_2ATR_Follow | 1 | VALID | 330 | 58.5% | 1.08 | +0.0206R | +0.34 | 0.736 | 100.0% |
| Market_ECN_0.35x | GER40 | M5 | Full_Liquid | Impulse_2ATR_Follow | - | HOLDOUT | 360 | 56.7% | 1.15 | +0.0179R | +0.30 | 0.7631 | 100.0% |
| Market_ECN_0.35x | GER40 | M15 | Full_Liquid | Range_Breakout_6 | - | IS | 649 | 55.5% | 0.98 | +0.0185R | +0.52 | 0.6028 | 100.0% |
| Market_ECN_0.35x | GER40 | M15 | Full_Liquid | Range_Breakout_6 | 0.7183 | VALID | 429 | 57.3% | 1.14 | +0.0510R | +1.13 | 0.2597 | 100.0% |
| Market_ECN_0.35x | GER40 | M15 | Full_Liquid | Range_Breakout_6 | - | HOLDOUT | 345 | 57.7% | 1.00 | +0.0167R | +0.36 | 0.7158 | 100.0% |
| Market_ECN_0.35x | USA100 | M15 | NY_Open | Impulse_2ATR_Follow | - | IS | 336 | 58.6% | 1.02 | +0.0165R | +0.27 | 0.7847 | 100.0% |
| Market_ECN_0.35x | USA100 | M15 | NY_Open | Impulse_2ATR_Follow | 0.7183 | VALID | 241 | 59.8% | 1.17 | +0.0854R | +1.15 | 0.252 | 100.0% |
| Market_ECN_0.35x | USA100 | M15 | NY_Open | Impulse_2ATR_Follow | - | HOLDOUT | 245 | 62.0% | 1.27 | +0.1260R | +1.72 | 0.08665 | 100.0% |
| Limit_Pullback | GER40 | H1 | Full_Liquid | Trend24_Pullback | - | IS | 668 | 58.1% | 0.99 | +0.0161R | +0.48 | 0.6342 | 73.2% |
| Limit_Pullback | GER40 | H1 | Full_Liquid | Trend24_Pullback | 0.9946 | VALID | 461 | 57.3% | 1.06 | +0.0440R | +1.05 | 0.2933 | 72.6% |
| Limit_Pullback | GER40 | H1 | Full_Liquid | Trend24_Pullback | - | HOLDOUT | 585 | 56.2% | 1.15 | +0.0716R | +1.69 | 0.09224 | 78.8% |
| Limit_Pullback | GBPJPY | H1 | Full_Liquid | Range_Breakout_6 | - | IS | 290 | 54.5% | 0.99 | +0.0140R | +0.21 | 0.8317 | 84.1% |
| Limit_Pullback | GBPJPY | H1 | Full_Liquid | Range_Breakout_6 | 0.9946 | VALID | 184 | 60.9% | 1.22 | +0.0841R | +1.06 | 0.2907 | 79.7% |
| Limit_Pullback | GBPJPY | H1 | Full_Liquid | Range_Breakout_6 | - | HOLDOUT | 162 | 58.6% | 1.04 | +0.0535R | +0.68 | 0.4988 | 82.2% |
| Limit_Pullback | GBPJPY | M15 | Full_Liquid | Impulse_2ATR_Follow | - | IS | 222 | 61.3% | 1.40 | +0.1131R | +1.54 | 0.1258 | 86.0% |
| Limit_Pullback | GBPJPY | M15 | Full_Liquid | Impulse_2ATR_Follow | 0.9946 | VALID | 159 | 57.9% | 1.15 | +0.0632R | +0.72 | 0.4735 | 84.1% |
| Limit_Pullback | GBPJPY | M15 | Full_Liquid | Impulse_2ATR_Follow | - | HOLDOUT | 114 | 56.1% | 1.00 | +0.0139R | +0.14 | 0.888 | 86.4% |
| Market_ECN_0.35x | GBPJPY | M15 | London_Open | Donch20_Pullback1 | - | IS | 619 | 48.0% | 1.12 | +0.0253R | +0.61 | 0.5416 | 100.0% |
| Market_ECN_0.35x | GBPJPY | M15 | London_Open | Donch20_Pullback1 | 1 | VALID | 394 | 47.0% | 0.89 | +0.0137R | +0.28 | 0.7804 | 100.0% |
| Market_ECN_0.35x | GBPJPY | M15 | London_Open | Donch20_Pullback1 | - | HOLDOUT | 352 | 36.6% | 1.08 | +0.0214R | +0.40 | 0.6921 | 100.0% |
| Market_Std_1.0x | USA500 | H1 | Full_Liquid | Impulse_2ATR_Follow | - | IS | 262 | 56.1% | 1.14 | +0.0865R | +1.17 | 0.2412 | 100.0% |
| Market_Std_1.0x | USA500 | H1 | Full_Liquid | Impulse_2ATR_Follow | 1 | VALID | 184 | 58.7% | 1.07 | +0.0136R | +0.17 | 0.8683 | 100.0% |
| Market_Std_1.0x | USA500 | H1 | Full_Liquid | Impulse_2ATR_Follow | - | HOLDOUT | 154 | 57.1% | 1.26 | +0.0786R | +0.86 | 0.3929 | 100.0% |
| Limit_Pullback | USA100 | H1 | Full_Liquid | Trend24_Pullback | - | IS | 922 | 54.9% | 1.02 | +0.0242R | +0.67 | 0.505 | 81.7% |
| Limit_Pullback | USA100 | H1 | Full_Liquid | Trend24_Pullback | 0.9946 | VALID | 635 | 54.2% | 0.96 | +0.0127R | +0.29 | 0.7714 | 80.8% |
| Limit_Pullback | USA100 | H1 | Full_Liquid | Trend24_Pullback | - | HOLDOUT | 605 | 57.0% | 1.13 | +0.0756R | +1.71 | 0.08811 | 78.9% |
| Market_Std_1.0x | GER40 | M5 | London_Open | Donch20_Pullback1 | - | IS | 1264 | 55.8% | 1.00 | +0.0118R | +0.40 | 0.692 | 100.0% |
| Market_Std_1.0x | GER40 | M5 | London_Open | Donch20_Pullback1 | 1 | VALID | 870 | 54.7% | 1.01 | +0.0200R | +0.55 | 0.5825 | 100.0% |
| Market_Std_1.0x | GER40 | M5 | London_Open | Donch20_Pullback1 | - | HOLDOUT | 979 | 56.7% | 1.09 | +0.0277R | +0.82 | 0.4136 | 100.0% |
| Market_ECN_0.35x | GER40 | M15 | London_Open | Trend24_Pullback | - | IS | 1271 | 57.7% | 0.99 | +0.0113R | +0.41 | 0.685 | 100.0% |
| Market_ECN_0.35x | GER40 | M15 | London_Open | Trend24_Pullback | 0.151 | VALID | 870 | 61.3% | 1.15 | +0.1043R | +3.02 | 0.002626 | 100.0% |
| Market_ECN_0.35x | GER40 | M15 | London_Open | Trend24_Pullback | - | HOLDOUT | 987 | 60.2% | 1.18 | +0.0475R | +1.44 | 0.1512 | 100.0% |
| Market_ECN_0.35x | GBPJPY | H1 | London_Open | Range_Breakout_6 | - | IS | 291 | 59.1% | 1.06 | +0.0107R | +0.17 | 0.8662 | 100.0% |
| Market_ECN_0.35x | GBPJPY | H1 | London_Open | Range_Breakout_6 | 0.9899 | VALID | 171 | 59.6% | 1.11 | +0.0476R | +0.58 | 0.5605 | 100.0% |
| Market_ECN_0.35x | GBPJPY | H1 | London_Open | Range_Breakout_6 | - | HOLDOUT | 152 | 60.5% | 0.99 | +0.0354R | +0.42 | 0.6721 | 100.0% |
| Limit_Pullback | USA100 | M15 | NY_Open | Impulse_2ATR_Follow | - | IS | 290 | 53.4% | 1.24 | +0.0873R | +1.21 | 0.2286 | 87.1% |
| Limit_Pullback | USA100 | M15 | NY_Open | Impulse_2ATR_Follow | 0.9946 | VALID | 192 | 49.5% | 1.13 | +0.0096R | +0.11 | 0.9138 | 81.4% |
| Limit_Pullback | USA100 | M15 | NY_Open | Impulse_2ATR_Follow | - | HOLDOUT | 211 | 54.5% | 1.29 | +0.0988R | +1.18 | 0.2405 | 87.9% |
| Market_Std_1.0x | USA500 | M15 | NY_Open | Impulse_2ATR_Follow | - | IS | 283 | 52.7% | 1.05 | +0.0391R | +0.57 | 0.5689 | 100.0% |
| Market_Std_1.0x | USA500 | M15 | NY_Open | Impulse_2ATR_Follow | 1 | VALID | 196 | 50.5% | 1.14 | +0.0081R | +0.10 | 0.9211 | 100.0% |
| Market_Std_1.0x | USA500 | M15 | NY_Open | Impulse_2ATR_Follow | - | HOLDOUT | 219 | 53.0% | 1.13 | +0.0374R | +0.49 | 0.6222 | 100.0% |
| Market_ECN_0.35x | GER40 | M15 | Full_Liquid | Trend24_Pullback | - | IS | 3269 | 57.4% | 1.00 | +0.0077R | +0.47 | 0.6373 | 100.0% |
| Market_ECN_0.35x | GER40 | M15 | Full_Liquid | Trend24_Pullback | 0.4913 | VALID | 2255 | 57.7% | 1.07 | +0.0407R | +2.01 | 0.04473 | 100.0% |
| Market_ECN_0.35x | GER40 | M15 | Full_Liquid | Trend24_Pullback | - | HOLDOUT | 2343 | 58.4% | 1.07 | +0.0302R | +1.52 | 0.1275 | 100.0% |
| Market_Std_1.0x | USA100 | H1 | Full_Liquid | Impulse_2ATR_Follow | - | IS | 292 | 54.5% | 0.99 | +0.0066R | +0.10 | 0.9215 | 100.0% |
| Market_Std_1.0x | USA100 | H1 | Full_Liquid | Impulse_2ATR_Follow | 1 | VALID | 196 | 57.1% | 1.21 | +0.0258R | +0.32 | 0.7501 | 100.0% |
| Market_Std_1.0x | USA100 | H1 | Full_Liquid | Impulse_2ATR_Follow | - | HOLDOUT | 159 | 59.7% | 1.72 | +0.2130R | +2.28 | 0.02412 | 100.0% |
| Market_ECN_0.35x | GER40 | M5 | Full_Liquid | Donch20_Pullback1 | - | IS | 3518 | 59.1% | 0.99 | +0.0058R | +0.34 | 0.7374 | 100.0% |
| Market_ECN_0.35x | GER40 | M5 | Full_Liquid | Donch20_Pullback1 | 0.7133 | VALID | 2375 | 60.3% | 1.09 | +0.0290R | +1.36 | 0.1747 | 100.0% |
| Market_ECN_0.35x | GER40 | M5 | Full_Liquid | Donch20_Pullback1 | - | HOLDOUT | 2445 | 59.2% | 1.02 | +0.0067R | +0.32 | 0.7459 | 100.0% |
| Market_ECN_0.35x | USA100 | M15 | Full_Liquid | Impulse_2ATR_Follow | - | IS | 565 | 56.8% | 0.99 | +0.0056R | +0.12 | 0.9041 | 100.0% |
| Market_ECN_0.35x | USA100 | M15 | Full_Liquid | Impulse_2ATR_Follow | 0.7133 | VALID | 405 | 58.3% | 1.32 | +0.0754R | +1.32 | 0.1861 | 100.0% |
| Market_ECN_0.35x | USA100 | M15 | Full_Liquid | Impulse_2ATR_Follow | - | HOLDOUT | 336 | 58.0% | 1.11 | +0.0591R | +0.95 | 0.3427 | 100.0% |
| Market_Std_1.0x | GER40 | M5 | NY_Overlap | Range_Breakout_6 | - | IS | 357 | 49.3% | 0.91 | +0.0056R | +0.10 | 0.9178 | 100.0% |
| Market_Std_1.0x | GER40 | M5 | NY_Overlap | Range_Breakout_6 | 1 | VALID | 195 | 52.8% | 1.09 | +0.0621R | +0.78 | 0.436 | 100.0% |
| Market_Std_1.0x | GER40 | M5 | NY_Overlap | Range_Breakout_6 | - | HOLDOUT | 177 | 53.7% | 1.02 | +0.0385R | +0.45 | 0.6541 | 100.0% |
| Market_ECN_0.35x | GER40 | H1 | London_Open | Trend24_Pullback | - | IS | 342 | 63.5% | 1.01 | +0.0571R | +1.10 | 0.2706 | 100.0% |
| Market_ECN_0.35x | GER40 | H1 | London_Open | Trend24_Pullback | 0.5478 | VALID | 225 | 61.3% | 1.24 | +0.1074R | +1.59 | 0.1143 | 100.0% |
| Market_ECN_0.35x | GER40 | H1 | London_Open | Trend24_Pullback | - | HOLDOUT | 308 | 58.4% | 0.98 | +0.0048R | +0.08 | 0.9385 | 100.0% |
| Market_ECN_0.35x | GER40 | H1 | Full_Liquid | Impulse_2ATR_Follow | - | IS | 64 | 60.9% | 1.13 | +0.1019R | +0.78 | 0.4361 | 100.0% |
| Market_ECN_0.35x | GER40 | H1 | Full_Liquid | Impulse_2ATR_Follow | 1 | VALID | 40 | 65.0% | 0.96 | +0.0047R | +0.03 | 0.975 | 100.0% |
| Market_ECN_0.35x | GER40 | H1 | Full_Liquid | Impulse_2ATR_Follow | - | HOLDOUT | 95 | 62.1% | 1.22 | +0.0712R | +0.69 | 0.4921 | 100.0% |
| Limit_Pullback | GER40 | M5 | Full_Liquid | Donch20_Pullback1 | - | IS | 2868 | 57.5% | 1.00 | +0.0037R | +0.19 | 0.8488 | 75.3% |
| Limit_Pullback | GER40 | M5 | Full_Liquid | Donch20_Pullback1 | 0.9946 | VALID | 1924 | 57.7% | 1.02 | +0.0155R | +0.65 | 0.5188 | 75.0% |
| Limit_Pullback | GER40 | M5 | Full_Liquid | Donch20_Pullback1 | - | HOLDOUT | 2059 | 59.6% | 1.08 | +0.0368R | +1.59 | 0.1112 | 79.1% |
| Limit_Pullback | GBPJPY | M15 | London_Open | Trend24_Pullback | - | IS | 1113 | 56.3% | 1.02 | +0.0133R | +0.42 | 0.674 | 77.2% |
| Limit_Pullback | GBPJPY | M15 | London_Open | Trend24_Pullback | 0.9946 | VALID | 796 | 55.8% | 0.92 | +0.0143R | +0.40 | 0.6913 | 79.9% |
| Limit_Pullback | GBPJPY | M15 | London_Open | Trend24_Pullback | - | HOLDOUT | 717 | 55.2% | 1.01 | +0.0028R | +0.07 | 0.9415 | 77.3% |
| Limit_Pullback | GER40 | H1 | London_Open | Donch20_Pullback1 | - | IS | 80 | 60.0% | 0.74 | +0.0011R | +0.01 | 0.9923 | 72.7% |
| Limit_Pullback | GER40 | H1 | London_Open | Donch20_Pullback1 | 0.9946 | VALID | 66 | 60.6% | 1.05 | +0.0360R | +0.30 | 0.7683 | 74.2% |
| Limit_Pullback | GER40 | H1 | London_Open | Donch20_Pullback1 | - | HOLDOUT | 75 | 60.0% | 1.47 | +0.1511R | +1.17 | 0.2439 | 84.3% |
| Market_Std_1.0x | GER40 | M15 | Full_Liquid | Range_Breakout_6 | - | IS | 649 | 54.9% | 0.94 | +0.0023R | +0.06 | 0.9486 | 100.0% |
| Market_Std_1.0x | GER40 | M15 | Full_Liquid | Range_Breakout_6 | 1 | VALID | 429 | 56.6% | 1.10 | +0.0344R | +0.76 | 0.4479 | 100.0% |
| Market_Std_1.0x | GER40 | M15 | Full_Liquid | Range_Breakout_6 | - | HOLDOUT | 345 | 57.4% | 0.96 | +0.0010R | +0.02 | 0.982 | 100.0% |
| Market_ECN_0.35x | USA500 | H1 | Full_Liquid | Range_Breakout_6 | - | IS | 333 | 57.1% | 1.03 | +0.0030R | +0.05 | 0.9604 | 100.0% |
| Market_ECN_0.35x | USA500 | H1 | Full_Liquid | Range_Breakout_6 | 1 | VALID | 268 | 56.3% | 1.11 | +0.0249R | +0.37 | 0.7121 | 100.0% |
| Market_ECN_0.35x | USA500 | H1 | Full_Liquid | Range_Breakout_6 | - | HOLDOUT | 188 | 55.9% | 1.02 | +0.0010R | +0.01 | 0.9894 | 100.0% |
| Market_ECN_0.35x | GBPJPY | M15 | NY_Overlap | Impulse_2ATR_Follow | - | IS | 64 | 54.7% | 1.37 | +0.1220R | +0.90 | 0.3694 | 100.0% |
| Market_ECN_0.35x | GBPJPY | M15 | NY_Overlap | Impulse_2ATR_Follow | 1 | VALID | 84 | 54.8% | 0.90 | +0.0003R | +0.00 | 0.9978 | 100.0% |
| Market_ECN_0.35x | GBPJPY | M15 | NY_Overlap | Impulse_2ATR_Follow | - | HOLDOUT | 43 | 53.5% | 1.22 | +0.0953R | +0.57 | 0.5694 | 100.0% |
| Limit_Pullback | GER40 | M15 | Full_Liquid | Range_Breakout_6 | - | IS | 473 | 55.0% | 0.95 | +0.0157R | +0.36 | 0.719 | 68.7% |
| Limit_Pullback | GER40 | M15 | Full_Liquid | Range_Breakout_6 | 0.9946 | VALID | 310 | 53.9% | 0.97 | +0.0003R | +0.01 | 0.9954 | 69.2% |
| Limit_Pullback | GER40 | M15 | Full_Liquid | Range_Breakout_6 | - | HOLDOUT | 256 | 57.0% | 1.03 | +0.0277R | +0.51 | 0.6086 | 69.8% |
| Market_ECN_0.35x | GER40 | M5 | London_Open | Trend24_Pullback | - | IS | 2932 | 58.1% | 1.00 | +0.0001R | +0.01 | 0.9947 | 100.0% |
| Market_ECN_0.35x | GER40 | M5 | London_Open | Trend24_Pullback | 0.4913 | VALID | 2021 | 61.7% | 1.09 | +0.0484R | +2.10 | 0.03548 | 100.0% |
| Market_ECN_0.35x | GER40 | M5 | London_Open | Trend24_Pullback | - | HOLDOUT | 2152 | 61.9% | 1.19 | +0.0578R | +2.56 | 0.01068 | 100.0% |
| Market_ECN_0.35x | GER40 | M15 | NY_Overlap | Range_Breakout_6 | - | IS | 355 | 55.5% | 0.88 | +0.0028R | +0.05 | 0.9579 | 100.0% |
| Market_ECN_0.35x | GER40 | M15 | NY_Overlap | Range_Breakout_6 | 0.9899 | VALID | 203 | 57.6% | 1.09 | +0.0464R | +0.63 | 0.5304 | 100.0% |
| Market_ECN_0.35x | GER40 | M15 | NY_Overlap | Range_Breakout_6 | - | HOLDOUT | 171 | 59.6% | 0.91 | +0.0001R | +0.00 | 0.999 | 100.0% |

## 5. Top 10 Setups per Execution Tier (by `VALID ExpR`, `N >= 30` in VALID & HOLDOUT)
### Market_Std_1.0x
| Rank | Symbol | TF | Session | Signal | IS ExpR (N) | VALID ExpR (N, WR, PF) | q_VALID | HOLDOUT ExpR (N, WR, PF, t) | Fill% (VA/HO) |
|---:|---|---|---|---|---|---|---:|---|---|
| 1 | GER40 | H1 | London_Open | Range_Breakout_6 | -0.1066R (137) | +0.1794R (84, 66.7%, 1.42) | 1 | -0.1187R (223, 53.4%, 0.73, -1.68) | 100.0% / 100.0% |
| 2 | GBPJPY | H1 | Full_Liquid | Impulse_2ATR_Follow | -0.1259R (109) | +0.1646R (88, 46.6%, 1.53) | 1 | -0.1650R (62, 27.4%, 0.74, -1.27) | 100.0% / 100.0% |
| 3 | GER40 | H1 | Full_Liquid | Range_Breakout_6 | -0.1075R (225) | +0.1418R (147, 63.3%, 1.07) | 1 | -0.1139R (238, 53.4%, 0.76, -1.69) | 100.0% / 100.0% |
| 4 | GER40 | M15 | London_Open | Donch20_Pullback1 | -0.0764R (574) | +0.1232R (416, 61.3%, 1.11) | 0.492 | +0.0273R (496, 58.1%, 1.11, +0.57) | 100.0% / 100.0% |
| 5 | GER40 | H1 | Full_Liquid | Donch20_Pullback1 | +0.0460R (332) | +0.1025R (232, 61.6%, 1.17) | 1 | +0.1278R (273, 64.8%, 1.41, +2.21) | 100.0% / 100.0% |
| 6 | USA500 | H1 | NY_Open | Impulse_2ATR_Follow | +0.1390R (204) | +0.1016R (141, 63.8%, 1.44) | 1 | +0.1028R (129, 57.4%, 1.29, +1.00) | 100.0% / 100.0% |
| 7 | USA100 | H1 | Full_Liquid | Range_Breakout_6 | +0.0504R (338) | +0.1005R (248, 60.1%, 1.31) | 1 | -0.0562R (157, 59.2%, 0.90, -0.72) | 100.0% / 100.0% |
| 8 | GER40 | H1 | London_Open | Trend24_Pullback | +0.0491R (342) | +0.0998R (225, 60.9%, 1.22) | 1 | -0.0049R (308, 58.4%, 0.96, -0.08) | 100.0% / 100.0% |
| 9 | GER40 | M15 | London_Open | Trend24_Pullback | -0.0050R (1271) | +0.0872R (870, 60.3%, 1.10) | 0.492 | +0.0284R (987, 58.1%, 1.13, +0.86) | 100.0% / 100.0% |
| 10 | GBPJPY | H1 | London_Open | Impulse_2ATR_Follow | -0.2541R (70) | +0.0787R (54, 37.0%, 1.36) | 1 | -0.2938R (40, 17.5%, 0.49, -1.92) | 100.0% / 100.0% |

### Market_ECN_0.35x
| Rank | Symbol | TF | Session | Signal | IS ExpR (N) | VALID ExpR (N, WR, PF) | q_VALID | HOLDOUT ExpR (N, WR, PF, t) | Fill% (VA/HO) |
|---:|---|---|---|---|---|---|---:|---|---|
| 1 | GBPJPY | H1 | Full_Liquid | Impulse_2ATR_Follow | -0.0842R (109) | +0.2117R (88, 59.1%, 1.67) | 0.5364 | -0.1121R (62, 51.6%, 0.83, -0.87) | 100.0% / 100.0% |
| 2 | GER40 | H1 | London_Open | Range_Breakout_6 | -0.0986R (137) | +0.1876R (84, 66.7%, 1.45) | 0.5364 | -0.1087R (223, 53.4%, 0.75, -1.54) | 100.0% / 100.0% |
| 3 | GER40 | H1 | Full_Liquid | Range_Breakout_6 | -0.0996R (225) | +0.1498R (147, 63.3%, 1.09) | 0.4913 | -0.1041R (238, 53.4%, 0.78, -1.54) | 100.0% / 100.0% |
| 4 | GER40 | M15 | London_Open | Donch20_Pullback1 | -0.0604R (574) | +0.1408R (416, 61.8%, 1.15) | 0.1898 | +0.0458R (496, 58.9%, 1.15, +0.96) | 100.0% / 100.0% |
| 5 | GBPJPY | H1 | London_Open | Impulse_2ATR_Follow | -0.2091R (70) | +0.1282R (54, 57.4%, 1.50) | 0.9899 | -0.2355R (40, 47.5%, 0.56, -1.54) | 100.0% / 100.0% |
| 6 | USA500 | H1 | NY_Open | Impulse_2ATR_Follow | +0.1563R (204) | +0.1249R (141, 65.2%, 1.51) | 0.7133 | +0.1246R (129, 58.1%, 1.34, +1.21) | 100.0% / 100.0% |
| 7 | USA100 | H1 | Full_Liquid | Range_Breakout_6 | +0.0682R (338) | +0.1154R (248, 61.7%, 1.34) | 0.5364 | -0.0416R (157, 59.2%, 0.92, -0.53) | 100.0% / 100.0% |
| 8 | GER40 | H1 | Full_Liquid | Donch20_Pullback1 | +0.0534R (332) | +0.1101R (232, 62.1%, 1.19) | 0.5364 | +0.1367R (273, 64.8%, 1.44, +2.37) | 100.0% / 100.0% |
| 9 | GER40 | H1 | London_Open | Trend24_Pullback | +0.0571R (342) | +0.1074R (225, 61.3%, 1.24) | 0.5478 | +0.0048R (308, 58.4%, 0.98, +0.08) | 100.0% / 100.0% |
| 10 | GER40 | M15 | London_Open | Trend24_Pullback | +0.0113R (1271) | +0.1043R (870, 61.3%, 1.15) | 0.151 | +0.0475R (987, 60.2%, 1.18, +1.44) | 100.0% / 100.0% |

### Limit_Pullback
| Rank | Symbol | TF | Session | Signal | IS ExpR (N) | VALID ExpR (N, WR, PF) | q_VALID | HOLDOUT ExpR (N, WR, PF, t) | Fill% (VA/HO) |
|---:|---|---|---|---|---|---|---:|---|---|
| 1 | GER40 | H1 | NY_Overlap | Donch20_Pullback1 | +0.0404R (89) | +0.1834R (74, 55.4%, 1.34) | 0.9946 | +0.3032R (68, 66.2%, 1.97, +2.22) | 83.1% / 79.1% |
| 2 | GER40 | H1 | Full_Liquid | Donch20_Pullback1 | +0.0355R (247) | +0.1536R (186, 60.8%, 1.37) | 0.7361 | +0.2099R (212, 60.8%, 1.70, +2.91) | 77.2% / 76.3% |
| 3 | GER40 | M15 | London_Open | Donch20_Pullback1 | -0.1188R (449) | +0.1359R (318, 58.8%, 1.16) | 0.7361 | -0.0049R (413, 55.2%, 1.05, -0.09) | 74.3% / 80.5% |
| 4 | GBPJPY | M15 | London_Open | Impulse_2ATR_Follow | +0.0940R (151) | +0.1221R (83, 60.2%, 1.42) | 0.9946 | +0.0615R (63, 63.5%, 1.09, +0.46) | 86.5% / 87.5% |
| 5 | GBPJPY | H1 | London_Open | Range_Breakout_6 | +0.0437R (248) | +0.0972R (135, 59.3%, 1.27) | 0.9946 | +0.0677R (123, 62.6%, 1.06, +0.73) | 79.4% / 79.9% |
| 6 | USA100 | H1 | Full_Liquid | Range_Breakout_6 | +0.0171R (273) | +0.0934R (195, 59.5%, 1.25) | 0.9946 | -0.0294R (122, 56.6%, 0.84, -0.30) | 76.5% / 72.6% |
| 7 | USA100 | M5 | Full_Liquid | Impulse_2ATR_Follow | -0.0056R (683) | +0.0845R (489, 57.1%, 0.96) | 0.9946 | +0.0035R (444, 52.5%, 1.10, +0.06) | 83.6% / 86.2% |
| 8 | GBPJPY | H1 | Full_Liquid | Range_Breakout_6 | +0.0140R (290) | +0.0841R (184, 60.9%, 1.22) | 0.9946 | +0.0535R (162, 58.6%, 1.04, +0.68) | 79.7% / 82.2% |
| 9 | GER40 | M15 | London_Open | Trend24_Pullback | -0.0339R (1020) | +0.0780R (708, 56.4%, 1.07) | 0.7433 | +0.0036R (803, 56.2%, 1.05, +0.10) | 77.2% / 81.5% |
| 10 | USA500 | M15 | NY_Open | Range_Breakout_6 | -0.0031R (177) | +0.0762R (95, 61.1%, 1.66) | 0.9946 | +0.0524R (86, 57.0%, 1.16, +0.43) | 85.6% / 82.7% |

## 6. Mean ExpR by Timeframe & Execution Tier (`VALID N >= 30 & HOLDOUT N >= 30`)
| TF | Tier | Setups | Mean IS ExpR | Mean VALID ExpR | Mean HOLDOUT ExpR | Mean Fill% (VA/HO) |
|---|---|---:|---:|---:|---:|---|
| M5 | Market_Std_1.0x | 40 | -0.0919R | -0.0951R | -0.0985R | 100.0% / 100.0% |
| M5 | Market_ECN_0.35x | 40 | -0.0291R | -0.0271R | -0.0235R | 100.0% / 100.0% |
| M5 | Limit_Pullback | 40 | -0.0123R | -0.0197R | -0.0079R | 78.3% / 79.1% |
| M15 | Market_Std_1.0x | 39 | -0.0514R | -0.0588R | -0.0480R | 100.0% / 100.0% |
| M15 | Market_ECN_0.35x | 39 | -0.0099R | -0.0140R | +0.0014R | 100.0% / 100.0% |
| M15 | Limit_Pullback | 39 | -0.0111R | -0.0235R | +0.0248R | 80.0% / 80.7% |
| H1 | Market_Std_1.0x | 34 | -0.0085R | +0.0006R | -0.0072R | 100.0% / 100.0% |
| H1 | Market_ECN_0.35x | 34 | +0.0153R | +0.0260R | +0.0215R | 100.0% / 100.0% |
| H1 | Limit_Pullback | 33 | -0.0029R | -0.0015R | +0.0467R | 80.4% / 82.9% |

## 7. Diagnosis & Next Methodology
### Diagnosis
- **Market_Std_1.0x**: 12 cross-split survivors (`IS/VA/HO > 0, N>=30`), 0 passed BH-FDR `q<0.10` + `HO>0`, 0 passed `q<0.05` + `HO>0`. Best HOLDOUT: `USA500 H1 NY_Open Donch20_Pullback1` (HO=+0.2579R, N=94, VA=-0.1944R, q=1).
- **Market_ECN_0.35x**: 28 cross-split survivors (`IS/VA/HO > 0, N>=30`), 0 passed BH-FDR `q<0.10` + `HO>0`, 0 passed `q<0.05` + `HO>0`. Best HOLDOUT: `USA500 H1 NY_Open Donch20_Pullback1` (HO=+0.2771R, N=94, VA=-0.1705R, q=1).
- **Limit_Pullback**: 16 cross-split survivors (`IS/VA/HO > 0, N>=30`), 0 passed BH-FDR `q<0.10` + `HO>0`, 0 passed `q<0.05` + `HO>0`. Best HOLDOUT: `GER40 H1 NY_Overlap Donch20_Pullback1` (HO=+0.3032R, N=68, VA=+0.1834R, q=0.9946).

### Next Methodology
1. **Portfolio / Multi-Setup Walk-Forward Validation**: For any setup passing `q < 0.10` with positive `HOLDOUT`, run year-by-year stability, trade-concentration (ex-Top3), and 2x-spread/slippage stress tests before considering live deployment.
2. **Tick-Level / M1 Intrabar Fill Audit on Limit_Pullback**: Because `Limit_Pullback` on `M15`/`H1` relies on bar-level `low <= limit_px` (long) or `high >= limit_px` (short) with conservative SL-first ordering, verify exact fill timing and spread at fill using 1-minute (`M1`) bars inside the `[t+1, t+2]` window.
3. **Higher-Timeframe Swing Focus**: Compare `M5`/`M15` scalping against `H1`/`H4` swing setups where spread drag is < 0.03R per trade.

