# Independent Adversarial Audit: Crypto MT5 Survivors

Audited strategies from `reports/lab_crypto_mt5.md`:
- `C2_BTCUSD_Donch20_Weekend` (`H4`, Sat-Sun entries)
- `C3_H4_ETHUSD_Donch48_Base` (`H4`)
- `C4_D1_Rot_VT10` (`D1`)

---

## 1. Per-Year Breakdown (2022–2026)

| Strategy | Year | N | Sharpe | CAGR% | MaxDD% | ExpR / bps |
|---|---|---:|---:|---:|---:|---:|
| C2_BTCUSD_Donch20_Weekend | 2022 | 20 | +0.62 | +2.68 | 3.56 | +0.137 |
| C2_BTCUSD_Donch20_Weekend | 2023 | 11 | +1.21 | +5.31 | 0.99 | +0.477 |
| C2_BTCUSD_Donch20_Weekend | 2024 | 18 | +0.79 | +4.00 | 1.58 | +0.226 |
| C2_BTCUSD_Donch20_Weekend | 2025 | 15 | +1.16 | +5.66 | 1.82 | +0.375 |
| C2_BTCUSD_Donch20_Weekend | 2026 | 16 | +0.64 | +2.27 | 2.46 | +0.131 |
| C3_H4_ETHUSD_Donch48_Base | 2022 | 56 | +1.02 | +8.04 | 4.58 | +0.143 |
| C3_H4_ETHUSD_Donch48_Base | 2023 | 49 | +0.63 | +5.25 | 4.14 | +0.112 |
| C3_H4_ETHUSD_Donch48_Base | 2024 | 62 | +0.18 | +1.00 | 5.41 | +0.020 |
| C3_H4_ETHUSD_Donch48_Base | 2025 | 51 | +2.06 | +25.65 | 4.71 | +0.460 |
| C3_H4_ETHUSD_Donch48_Base | 2026 | 47 | -0.16 | -1.69 | 9.39 | -0.026 |
| C4_D1_Rot_VT10 | 2022 | 180 | -1.48 | -10.43 | 10.90 | -2.945 |
| C4_D1_Rot_VT10 | 2023 | 265 | +1.66 | +16.73 | 6.87 | +4.365 |
| C4_D1_Rot_VT10 | 2024 | 257 | +1.40 | +12.81 | 8.45 | +3.410 |
| C4_D1_Rot_VT10 | 2025 | 218 | +0.32 | +2.34 | 6.08 | +0.726 |
| C4_D1_Rot_VT10 | 2026 | 199 | +0.37 | +2.80 | 5.99 | +0.854 |

---

## 2. Stationary & Moving-Block Bootstrap on HOLDOUT (`>= 2025-07-01`)
`1000` paths, `seed=42`, block lengths `L = 5, 10, 20, 40` days (`L * 6` bars on H4, `L` bars on D1).

| Strategy | Method | L (days) | P(Sharpe>0) | Sharpe p05 | Sharpe p50 | Sharpe p95 | CAGR% p05 | CAGR% p50 | CAGR% p95 | MaxDD% p50 | MaxDD% p95 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C2_BTCUSD_Donch20_Weekend | Stationary | 5 | 0.878 | -0.48 | +0.95 | +1.94 | -1.61 | +3.51 | +9.07 | 2.31 | 4.87 |
| C2_BTCUSD_Donch20_Weekend | Stationary | 10 | 0.892 | -0.36 | +0.92 | +1.91 | -1.16 | +3.52 | +8.84 | 2.29 | 4.71 |
| C2_BTCUSD_Donch20_Weekend | Stationary | 20 | 0.916 | -0.22 | +0.95 | +1.87 | -0.76 | +3.63 | +8.43 | 2.17 | 4.41 |
| C2_BTCUSD_Donch20_Weekend | Stationary | 40 | 0.928 | -0.14 | +0.95 | +1.78 | -0.51 | +3.52 | +7.87 | 2.22 | 4.28 |
| C2_BTCUSD_Donch20_Weekend | MovingBlock | 5 | 0.872 | -0.48 | +0.97 | +1.95 | -1.45 | +3.59 | +8.98 | 2.34 | 5.22 |
| C2_BTCUSD_Donch20_Weekend | MovingBlock | 10 | 0.899 | -0.30 | +0.96 | +1.94 | -0.91 | +3.51 | +8.57 | 2.28 | 4.72 |
| C2_BTCUSD_Donch20_Weekend | MovingBlock | 20 | 0.899 | -0.30 | +0.94 | +1.89 | -0.93 | +3.54 | +8.61 | 2.30 | 4.70 |
| C2_BTCUSD_Donch20_Weekend | MovingBlock | 40 | 0.898 | -0.37 | +0.93 | +1.92 | -1.17 | +3.54 | +8.59 | 2.30 | 4.67 |
| C3_H4_ETHUSD_Donch48_Base | Stationary | 5 | 0.887 | -0.37 | +1.09 | +2.26 | -3.14 | +10.23 | +26.38 | 6.55 | 12.88 |
| C3_H4_ETHUSD_Donch48_Base | Stationary | 10 | 0.875 | -0.56 | +1.05 | +2.27 | -4.60 | +9.52 | +26.84 | 6.83 | 13.87 |
| C3_H4_ETHUSD_Donch48_Base | Stationary | 20 | 0.850 | -0.71 | +1.04 | +2.36 | -5.38 | +9.51 | +26.65 | 7.43 | 15.04 |
| C3_H4_ETHUSD_Donch48_Base | Stationary | 40 | 0.835 | -0.72 | +1.03 | +2.36 | -5.93 | +9.37 | +27.47 | 8.14 | 16.82 |
| C3_H4_ETHUSD_Donch48_Base | MovingBlock | 5 | 0.914 | -0.25 | +1.07 | +2.17 | -2.19 | +9.78 | +25.57 | 6.17 | 11.95 |
| C3_H4_ETHUSD_Donch48_Base | MovingBlock | 10 | 0.888 | -0.38 | +1.08 | +2.19 | -3.26 | +9.76 | +25.42 | 6.38 | 12.93 |
| C3_H4_ETHUSD_Donch48_Base | MovingBlock | 20 | 0.864 | -0.48 | +1.07 | +2.31 | -3.94 | +9.83 | +27.17 | 6.86 | 13.47 |
| C3_H4_ETHUSD_Donch48_Base | MovingBlock | 40 | 0.850 | -0.67 | +1.07 | +2.32 | -5.45 | +9.99 | +26.05 | 7.52 | 16.53 |
| C4_D1_Rot_VT10 | Stationary | 5 | 0.726 | -0.81 | +0.52 | +1.84 | -6.76 | +4.11 | +16.96 | 8.13 | 15.17 |
| C4_D1_Rot_VT10 | Stationary | 10 | 0.731 | -0.84 | +0.52 | +1.79 | -6.73 | +4.14 | +17.19 | 7.83 | 15.51 |
| C4_D1_Rot_VT10 | Stationary | 20 | 0.748 | -0.83 | +0.53 | +1.82 | -6.62 | +4.33 | +17.62 | 7.55 | 14.38 |
| C4_D1_Rot_VT10 | Stationary | 40 | 0.736 | -0.87 | +0.51 | +1.74 | -6.81 | +4.02 | +16.57 | 7.55 | 13.72 |
| C4_D1_Rot_VT10 | MovingBlock | 5 | 0.722 | -0.97 | +0.51 | +1.99 | -7.79 | +4.01 | +19.17 | 8.32 | 16.05 |
| C4_D1_Rot_VT10 | MovingBlock | 10 | 0.732 | -0.88 | +0.47 | +1.89 | -7.10 | +3.76 | +17.98 | 8.02 | 15.90 |
| C4_D1_Rot_VT10 | MovingBlock | 20 | 0.740 | -0.81 | +0.50 | +1.80 | -6.17 | +3.99 | +17.38 | 7.64 | 13.78 |
| C4_D1_Rot_VT10 | MovingBlock | 40 | 0.718 | -0.87 | +0.47 | +1.82 | -6.98 | +3.75 | +18.15 | 7.79 | 14.32 |

---

## 3. Shock / Gap-Through SL Slippage Stress (HOLDOUT) & Deflated Sharpe Ratio (DSR)

### 3A. Gap-Through SL + 1x/2x/3x/5x Spread+Slippage Stress (HOLDOUT)
| Strategy | Stress | N | Gap-SL Hits | WR% | PF | ExpR/bps | Sharpe | CAGR% | MaxDD% |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C2_BTCUSD_Donch20_Weekend | 1x_GapSL | 22 | 6 | 45.5 | 1.48 | +0.139 | +0.64 | +2.14 | 2.54 |
| C2_BTCUSD_Donch20_Weekend | 2x_GapSL | 22 | 6 | 45.5 | 1.29 | +0.091 | +0.42 | +1.38 | 2.76 |
| C2_BTCUSD_Donch20_Weekend | 3x_GapSL | 22 | 6 | 40.9 | 1.13 | +0.043 | +0.20 | +0.62 | 2.98 |
| C2_BTCUSD_Donch20_Weekend | 5x_GapSL | 22 | 6 | 40.9 | 0.87 | -0.053 | -0.25 | -0.88 | 3.42 |
| C3_H4_ETHUSD_Donch48_Base | 1x_GapSL | 72 | 19 | 43.1 | 1.30 | +0.120 | +0.71 | +5.93 | 13.03 |
| C3_H4_ETHUSD_Donch48_Base | 2x_GapSL | 72 | 19 | 40.3 | 1.06 | +0.028 | +0.16 | +1.06 | 15.51 |
| C3_H4_ETHUSD_Donch48_Base | 3x_GapSL | 72 | 19 | 38.9 | 0.88 | -0.064 | -0.38 | -3.60 | 17.92 |
| C3_H4_ETHUSD_Donch48_Base | 5x_GapSL | 72 | 19 | 29.2 | 0.62 | -0.249 | -1.42 | -12.29 | 24.83 |
| C4_D1_Rot_VT10 | 1x_Cost | 310 | 0 | 46.5 | 1.12 | +1.272 | +0.54 | +4.37 | 9.85 |
| C4_D1_Rot_VT10 | 2x_Cost | 310 | 0 | 45.5 | 1.08 | +0.898 | +0.38 | +2.96 | 10.73 |
| C4_D1_Rot_VT10 | 3x_Cost | 310 | 0 | 45.5 | 1.05 | +0.525 | +0.22 | +1.56 | 11.59 |
| C4_D1_Rot_VT10 | 5x_Cost | 310 | 0 | 44.8 | 0.98 | -0.223 | -0.09 | -1.17 | 13.55 |

### 3B. Deflated Sharpe Ratio (DSR) across `N=40` MT5 Trials (HOLDOUT)
| Strategy | T_bars | SR_ann | Skew | Kurt | SR*_emp_ann | DSR_emp | SR*_H0_ann | DSR_H0 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C2_BTCUSD_Donch20_Weekend | 3084 | +0.94 | +14.07 | 375.65 | +1.82 | 0.1151 | +1.85 | 0.1091 |
| C3_H4_ETHUSD_Donch48_Base | 3084 | +1.06 | +11.43 | 210.84 | +1.82 | 0.1502 | +1.85 | 0.1431 |
| C4_D1_Rot_VT10 | 515 | +0.54 | +0.96 | 11.93 | +1.82 | 0.0618 | +1.84 | 0.0588 |

---

## 4. Top-N Trade Concentration (HOLDOUT `>= 2025-07-01`)

### 4A. Discrete-Trade Strategies (`C2` & `C3`)
| Strategy | N_HOLDOUT | Total R | Top-1 R | Top-1 % | Top-3 R | Top-3 % | Sharpe ex-Top1 | ExpR ex-Top1 | Sharpe ex-Top3 | ExpR ex-Top3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C2_BTCUSD_Donch20_Weekend | 22 | +5.139 | +2.174 | 42.3% | +5.671 | 110.3% | +0.62 | +0.141 | -0.14 | -0.028 |
| C3_H4_ETHUSD_Donch48_Base | 72 | +13.730 | +4.232 | 30.8% | +11.268 | 82.1% | +0.79 | +0.134 | +0.24 | +0.036 |

### 4B. Daily Portfolio Strategy (`C4_D1_Rot_VT10` Best-Day Concentration)
| Strategy | N_Days | Total Sum Ret% | Top-1 Day% | Top-1 Share% | Top-3 Days% | Top-3 Share% | Sharpe ex-Top1 | Sharpe ex-Top3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C4_D1_Rot_VT10 | 515 | +6.55% | +3.18% | 48.5% | +7.13% | 108.8% | +0.29 | -0.05 |

---

## 5. Independent Adversarial Verdicts

| Strategy | Verdict | Key Audit Evidence |
|---|---|---|
| `C2_BTCUSD_Donch20_Weekend` | **CONDITIONAL PASS** | Positive in all 5 years (`2022–2026` Sharpe `+0.62` to `+1.21`, MaxDD `<= 3.56%`), bootstrap `P(Sharpe>0) = 0.872–0.928`, survives `3x_GapSL` (`Sharpe=+0.20`). Caveats: `DSR_emp = 0.1151` (`N=40`), `6/22` HOLDOUT gap-SL hits cut `1x` Sharpe from `+0.94` to `+0.64`, Top-3 trades = `110.3%` of HOLDOUT R (`ex-Top3 Sharpe=-0.14`), and ETH Weekend Donch20 failed. |
| `C3_H4_ETHUSD_Donch48_Base` | **REJECT** | Fails `3x_GapSL` (`Sharpe=-0.38, ExpR=-0.064, PF=0.88, MaxDD=17.92%`) due to `19/72` gap-through SL hits; negative in `2026` (`Sharpe=-0.16, CAGR=-1.69%, MaxDD=9.39%`); `DSR_emp = 0.1502`; Top-3 trades = `82.1%` of HOLDOUT R. |
| `C4_D1_Rot_VT10` | **REJECT** | Weakest bootstrap (`P(Sharpe>0) = 0.718–0.748`), lowest `DSR_emp = 0.0618` (`SR_ann=+0.54` vs `SR*_emp=+1.82`), negative in `2022` (`Sharpe=-1.48, CAGR=-10.43%`), weak in `2025–2026` (`Sharpe=+0.32, +0.37`), and `108.8%` of HOLDOUT return from Top-3 days (`ex-Top3 Sharpe=-0.05`). |
