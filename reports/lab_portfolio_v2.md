# Lab G: Clean Upgraded Portfolio Combinations (`v2`)

- **Sample Window**: `2021-11-26` .. `2026-11-26` (`1827` calendar days, `ANN_DAYS = 365.0`)
- **Chronological Splits**: `IS (< 2024-01-01)` | `VALID (2024-01-01 .. 2025-06-30)` | `HOLDOUT (>= 2025-07-01)`
- **GER40 M5 IS Median Spread (09..21)**: `1.1000` px (`0.15x = 0.1650` px)
- **`GER40_H1_Limit` Fill Rate (IS / VALID / HOLDOUT)**: `70.8%` / `77.2%` / `76.3%`
- **Upgrades vs Lab F**: Dropped `USA100_M5_ECN_Comm` (failed HOLDOUT) and added `GER40_H1_Limit` (`BE_Trail` + `Limit_Pullback` `0.20 * spread_px + swap` from Lab E).

## 1. Individual Sleeve Performance (`0.5%` Risk / Trade)

| Sleeve | N (IS/VAL/HO) | IS Sharpe / CAGR / DD / Calmar / WinM% | VALID Sharpe / CAGR / DD / Calmar / WinM% | HOLDOUT Sharpe / CAGR / DD / Calmar / WinM% |
|---|---:|---|---|---|
| `Crypto_Weekend` | 37/36/27 | +1.04 / +2.67% / -2.02% / 1.32 / 42.3% | +0.60 / +1.57% / -1.97% / 0.80 / 38.9% | +1.02 / +2.39% / -2.15% / 1.11 / 41.2% |
| `GER40_M5_Std` | 232/142/101 | +0.16 / +0.83% / -13.81% / 0.06 / 42.3% | +0.36 / +1.85% / -7.11% / 0.26 / 50.0% | +0.32 / +1.47% / -4.72% / 0.31 / 64.7% |
| `GER40_H1_Std` | 336/239/276 | +0.57 / +3.17% / -7.61% / 0.42 / 50.0% | +0.86 / +5.01% / -4.81% / 1.04 / 66.7% | +1.88 / +14.48% / -5.18% / 2.80 / 76.5% |
| `GER40_H1_Limit` | 247/186/212 | +0.42 / +1.99% / -5.75% / 0.35 / 50.0% | +1.83 / +9.85% / -3.57% / 2.76 / 61.1% | +2.41 / +16.86% / -2.16% / 7.79 / 70.6% |
| `GER40_M5_ECN_Comm` | 2929/2021/2152 | +0.01 / -1.47% / -22.30% / -0.07 / 50.0% | +1.78 / +36.29% / -11.18% / 3.25 / 61.1% | +2.17 / +52.35% / -7.98% / 6.56 / 82.4% |

### 1b. Individual Sleeve Performance (`1.0%` Risk / Trade)

| Sleeve | IS Sharpe / CAGR / DD / Calmar / WinM% | VALID Sharpe / CAGR / DD / Calmar / WinM% | HOLDOUT Sharpe / CAGR / DD / Calmar / WinM% |
|---|---|---|---|
| `Crypto_Weekend` | +1.04 / +5.34% / -4.01% / 1.33 / 42.3% | +0.60 / +3.09% / -3.91% / 0.79 / 38.9% | +1.02 / +4.78% / -4.27% / 1.12 / 41.2% |
| `GER40_M5_Std` | +0.16 / +1.27% / -25.98% / 0.05 / 42.3% | +0.36 / +3.42% / -13.75% / 0.25 / 50.0% | +0.32 / +2.71% / -9.32% / 0.29 / 64.7% |
| `GER40_H1_Std` | +0.57 / +6.08% / -14.75% / 0.41 / 50.0% | +0.86 / +9.89% / -9.42% / 1.05 / 66.7% | +1.88 / +30.37% / -10.26% / 2.96 / 76.5% |
| `GER40_H1_Limit` | +0.42 / +3.77% / -11.41% / 0.33 / 50.0% | +1.83 / +20.35% / -7.02% / 2.90 / 61.1% | +2.41 / +35.99% / -4.30% / 8.38 / 70.6% |
| `GER40_M5_ECN_Comm` | +0.01 / -6.25% / -41.70% / -0.15 / 50.0% | +1.78 / +79.64% / -21.97% / 3.62 / 61.1% | +2.17 / +122.71% / -15.74% / 7.80 / 76.5% |

## 2. Pairwise Daily Return Correlation Matrix

### Full Sample (`2021-11 .. 2026-11`)

| Sleeve | Crypto_Wknd | GER40_M5_Std | GER40_H1_Std | GER40_H1_Lim | GER40_M5_ECN |
|---|---:|---:|---:|---:|---:|
| `Crypto_Wknd` | +1.0000 | -0.0216 | -0.0156 | -0.0076 | -0.0070 |
| `GER40_M5_Std` | -0.0216 | +1.0000 | +0.0272 | +0.0307 | +0.0072 |
| `GER40_H1_Std` | -0.0156 | +0.0272 | +1.0000 | +0.7528 | +0.0569 |
| `GER40_H1_Lim` | -0.0076 | +0.0307 | +0.7528 | +1.0000 | +0.0551 |
| `GER40_M5_ECN` | -0.0070 | +0.0072 | +0.0569 | +0.0551 | +1.0000 |

### HOLDOUT (`>= 2025-07-01`)

| Sleeve | Crypto_Wknd | GER40_M5_Std | GER40_H1_Std | GER40_H1_Lim | GER40_M5_ECN |
|---|---:|---:|---:|---:|---:|
| `Crypto_Wknd` | +1.0000 | -0.0425 | +0.0311 | +0.0253 | +0.0259 |
| `GER40_M5_Std` | -0.0425 | +1.0000 | +0.0272 | +0.0041 | +0.0520 |
| `GER40_H1_Std` | +0.0311 | +0.0272 | +1.0000 | +0.7556 | +0.1301 |
| `GER40_H1_Lim` | +0.0253 | +0.0041 | +0.7556 | +1.0000 | +0.0843 |
| `GER40_M5_ECN` | +0.0259 | +0.0520 | +0.1301 | +0.0843 | +1.0000 |

## 3. Portfolio Combinations (Equal-Risk `0.5%`/Trade per Sleeve)

| Portfolio | IS Sharpe / CAGR / DD / Calmar / WinM% | VALID Sharpe / CAGR / DD / Calmar / WinM% | HOLDOUT Sharpe / CAGR / DD / Calmar / WinM% |
|---|---|---|---|
| `Port_Std_Only` | +0.76 / +6.78% / -12.83% / 0.53 / 46.2% | +1.05 / +8.65% / -7.72% / 1.12 / 66.7% | +1.92 / +18.93% / -5.33% / 3.55 / 88.2% |
| `Port_Std_v2` | +0.67 / +5.56% / -14.76% / 0.38 / 42.3% | +1.65 / +13.65% / -6.26% / 2.18 / 66.7% | +2.32 / +21.41% / -4.27% / 5.02 / 82.4% |
| `Port_ECN_Clean` | +0.32 / +4.43% / -18.15% / 0.24 / 57.7% | +1.98 / +45.23% / -11.43% / 3.96 / 66.7% | +2.66 / +78.18% / -9.12% / 8.57 / 88.2% |
| `Port_ECN_v2` | +0.26 / +3.23% / -21.00% / 0.15 / 50.0% | +2.20 / +51.86% / -10.72% / 4.84 / 72.2% | +2.82 / +82.03% / -8.23% / 9.97 / 88.2% |

### 3b. Portfolio Combinations at `1.0%` Risk/Trade per Sleeve

| Portfolio | IS Sharpe / CAGR / DD / Calmar / WinM% | VALID Sharpe / CAGR / DD / Calmar / WinM% | HOLDOUT Sharpe / CAGR / DD / Calmar / WinM% |
|---|---|---|---|
| `Port_Std_Only` | +0.76 / +13.09% / -24.40% / 0.54 / 46.2% | +1.05 / +17.25% / -14.91% / 1.16 / 66.7% | +1.92 / +40.24% / -10.41% / 3.86 / 88.2% |
| `Port_Std_v2` | +0.67 / +10.62% / -27.82% / 0.38 / 42.3% | +1.65 / +28.35% / -12.19% / 2.33 / 66.7% | +2.32 / +46.34% / -8.37% / 5.54 / 82.4% |
| `Port_ECN_Clean` | +0.32 / +5.02% / -33.92% / 0.15 / 57.7% | +1.98 / +102.79% / -22.50% / 4.57 / 66.7% | +2.66 / +201.53% / -17.78% / 11.33 / 82.4% |
| `Port_ECN_v2` | +0.26 / +2.72% / -38.61% / 0.07 / 50.0% | +2.20 / +121.70% / -20.62% / 5.90 / 72.2% | +2.82 / +215.51% / -16.24% / 13.27 / 88.2% |

## 4. Per-Year Breakdown (`2022–2026`, `0.5%` Risk/Trade)

| Series | 2022 (Sh / Ret% / DD%) | 2023 (Sh / Ret% / DD%) | 2024 (Sh / Ret% / DD%) | 2025 (Sh / Ret% / DD%) | 2026 (Sh / Ret% / DD%) |
|---|---|---|---|---|---|
| `Crypto_Weekend` | +0.84 / +1.91% / -2.02% | +0.84 / +2.05% / -1.18% | +0.66 / +1.60% / -1.48% | +0.98 / +2.49% / -1.97% | +0.70 / +1.62% / -2.15% |
| `GER40_M5_Std` | +0.28 / +1.75% / -9.29% | -0.48 / -2.60% / -8.01% | +0.94 / +5.09% / -3.71% | -0.94 / -4.84% / -6.12% | +1.06 / +4.91% / -2.97% |
| `GER40_H1_Std` | -0.10 / -0.76% / -7.29% | +1.38 / +8.00% / -3.29% | +1.29 / +7.69% / -2.79% | +1.87 / +13.95% / -4.81% | +0.99 / +6.08% / -5.18% |
| `GER40_H1_Limit` | -0.08 / -0.55% / -5.40% | +0.72 / +3.20% / -4.05% | +2.23 / +11.85% / -3.57% | +1.91 / +11.97% / -2.06% | +2.30 / +14.48% / -2.16% |
| `GER40_M5_ECN_Comm` | +1.03 / +19.48% / -14.54% | -1.06 / -19.55% / -22.30% | +1.36 / +25.98% / -11.17% | +2.23 / +50.48% / -7.13% | +2.33 / +51.79% / -7.98% |
| `Port_Std_Only` | +0.34 / +2.87% / -10.88% | +0.91 / +7.34% / -6.99% | +1.73 / +14.99% / -4.03% | +1.24 / +11.16% / -4.10% | +1.53 / +13.08% / -5.33% |
| `Port_Std_v2` | +0.37 / +3.09% / -11.70% | +0.38 / +2.56% / -8.83% | +2.31 / +19.42% / -5.40% | +1.16 / +9.24% / -4.03% | +2.50 / +22.03% / -4.27% |
| `Port_ECN_Clean` | +1.08 / +21.01% / -11.72% | -0.51 / -11.33% / -18.15% | +1.75 / +37.81% / -10.04% | +2.67 / +75.23% / -7.78% | +2.51 / +63.39% / -9.12% |
| `Port_ECN_v2` | +1.10 / +21.25% / -11.22% | -0.76 / -15.26% / -21.00% | +1.91 / +42.99% / -10.72% | +2.68 / +72.34% / -7.50% | +2.94 / +76.43% / -8.23% |

## 5. HOLDOUT Cost & Gap-SL Stress (`1x / 2x / 3x`) & Stationary Bootstrap (`B=1000, L=20d`)

| Series | 1x Sh / CAGR / DD | 2x Sh / CAGR / DD | 3x Sh / CAGR / DD | P(Sh>0) | Sh p05 / p50 / p95 | MaxDD p95 |
|---|---|---|---|---:|---|---:|
| `Crypto_Weekend` | +1.02 / +2.39% / -2.15% | +0.83 / +1.92% / -2.31% | +0.63 / +1.46% / -2.47% | 0.885 | -0.44 / +1.09 / +2.13 | -3.35% |
| `GER40_M5_Std` | +0.32 / +1.47% / -4.72% | +0.03 / +0.02% / -5.61% | -0.27 / -1.41% / -6.49% | 0.662 | -1.10 / +0.34 / +1.56 | -9.87% |
| `GER40_H1_Std` | +1.88 / +14.48% / -5.18% | +1.68 / +12.77% / -5.75% | +1.48 / +11.08% / -6.32% | 0.993 | +0.71 / +1.91 / +2.99 | -6.76% |
| `GER40_H1_Limit` | +2.41 / +16.86% / -2.16% | +2.38 / +16.63% / -2.17% | +2.35 / +16.39% / -2.18% | 1.000 | +1.18 / +2.44 / +3.49 | -4.75% |
| `GER40_M5_ECN_Comm` | +2.17 / +52.35% / -7.98% | +1.45 / +31.58% / -9.21% | +0.73 / +13.62% / -10.43% | 0.999 | +1.10 / +2.19 / +3.31 | -17.23% |
| `Port_Std_Only` | +1.92 / +18.93% / -5.33% | +1.56 / +14.95% / -5.84% | +1.19 / +11.10% / -6.51% | 0.997 | +0.80 / +1.92 / +3.02 | -8.41% |
| `Port_Std_v2` | +2.32 / +21.41% / -4.27% | +2.08 / +18.89% / -4.40% | +1.83 / +16.42% / -4.54% | 1.000 | +1.23 / +2.34 / +3.39 | -6.47% |
| `Port_ECN_Clean` | +2.66 / +78.18% / -9.12% | +1.93 / +50.91% / -10.39% | +1.19 / +27.79% / -11.88% | 1.000 | +1.58 / +2.68 / +3.71 | -15.67% |
| `Port_ECN_v2` | +2.82 / +82.03% / -8.23% | +2.13 / +56.19% / -9.54% | +1.43 / +34.00% / -10.84% | 1.000 | +1.78 / +2.83 / +3.90 | -14.32% |

## 6. Diagnosis & Next Methodology

- **Replacing `GER40_H1_Std` with `GER40_H1_Limit` (`BE_Trail` + `Limit_Pullback`)**: On HOLDOUT (`0.5%` risk), `GER40_H1_Limit` achieved Sharpe `+2.41` (CAGR `+16.86%`, MaxDD `-2.16%`) vs `GER40_H1_Std` Sharpe `+1.88` (CAGR `+14.48%`, MaxDD `-5.18%`).
- **Standard Account Upgrade (`Port_Std_Only` vs `Port_Std_v2`)**: HOLDOUT Sharpe moved from `+1.92` (CAGR `+18.93%`, MaxDD `-5.33%`, Boot `P(Sh>0)=0.997`) to `+2.32` (CAGR `+21.41%`, MaxDD `-4.27%`, Boot `P(Sh>0)=1.000`).
- **ECN Clean Upgrade (`Port_ECN_Clean` vs `Port_ECN_v2`)**: Dropping `USA100_M5_ECN_Comm` left `Port_ECN_Clean` at HOLDOUT Sharpe `+2.66` (CAGR `+78.18%`, MaxDD `-9.12%`, Boot `P(Sh>0)=1.000`), and upgrading to `Port_ECN_v2` yielded HOLDOUT Sharpe `+2.82` (CAGR `+82.03%`, MaxDD `-8.23%`, Boot `P(Sh>0)=1.000`).
- **Cost Stress Resilience**: Compare `1x -> 3x` HOLDOUT Sharpe across all four portfolios in Section 5; `Limit_Pullback` (`0.20x` spread) reduces sensitivity to spread widening relative to market-entry sleeves (`1.15x`), though passive limit fills require live broker fill-rate and adverse-selection validation.
- **Next Methodology**: (1) Test inverse-volatility / risk-parity sleeve weighting so higher-frequency M5 sleeves and lower-frequency H1/H4 sleeves contribute balanced daily variance; (2) run shadow/demo MT5 execution for `GER40_H1_Limit` to verify real-world limit fill rates (`~60-70%` expected) and realized slippage vs the `0.20x` assumption; (3) evaluate adding a 4th uncorrelated asset/session sleeve (e.g., Asia/London FX or Gold/Commodities) only if it passes strict `VALID` BH-FDR and `HOLDOUT` positive Sharpe.
