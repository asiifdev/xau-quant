# Adaptive Dispersion & Eigenmode Absorption Ratio Lab (`D1` + `H1` Hybrid)

## Provenance & Methodology
- **Git Commit:** `3c979fe`
- **Data Range:** `2021-11-26` to `2026-11-24` (`11` assets, `1207` D1 bars after `65d` warmup)
- **Chronological Splits (Zero Lookahead):** `IS < 2024-01-01` (`471d`), `VALID 2024-01-01..2025-06-30` (`379d`), `HOLDOUT >= 2025-07-01` (`357d`)
- **Cost Model (`1x`):** Half-spread + `15%` slippage + overnight swap (`data/*_spec.csv`); `3x` scales spread, slippage, and swap terms by `3.0`.
- **IS-Frozen Regime Calibration (`< 2024-01-01`):** `AR_60d IS_p85 = 0.6670`, `Disp_20d IS_p10/p50/p90 = 0.610 / 0.874 / 1.208`

## 1. Observe & Invent (`IS` & `VALID` Only — Zero HOLDOUT Peeking)

### Market State Representations
- **Eigenmode Absorption Ratio (`AR_60d`):** Rolling 60-day fraction of total variance explained by top-2 eigenvalues of the 11-asset correlation matrix (high `AR_60d` = crowded macro synchronization / systemic fragility).
- **Cross-Asset Return Dispersion (`Disp_20d`):** Cross-sectional std of 20-day vol-normalized returns (`CS_Mom_20d`). High dispersion = rich cross-sectional alpha separation; low dispersion = compressed noise.

### `Baseline_LO_Top2_VT10` Regime Conditioning (`IS` & `VALID`)
| Split | Regime | Days | Ann Sharpe | Ann Ret | Ann Vol |
|---|---|---:|---:|---:|---:|
| IS | AR_60d <= IS_p85 (Normal) | 400 | +1.20 | +11.56% | 9.7% |
| IS | AR_60d > IS_p85 (Fragile) | 71 | +2.42 | +22.71% | 9.4% |
| IS | Disp_20d <= IS_med (Compressed) | 236 | -1.46 | -14.10% | 9.6% |
| IS | Disp_20d > IS_med (Dispersed) | 235 | +4.38 | +40.70% | 9.3% |
| VALID | AR_60d <= IS_p85 (Normal) | 337 | +1.28 | +13.62% | 10.7% |
| VALID | AR_60d > IS_p85 (Fragile) | 42 | +2.17 | +20.14% | 9.3% |
| VALID | Disp_20d <= IS_med (Compressed) | 198 | -0.65 | -6.93% | 10.7% |
| VALID | Disp_20d > IS_med (Dispersed) | 181 | +3.73 | +37.61% | 10.1% |

### FX / JPY Carry Concentration Check (`Average Held Weight %`)
| Variant | Split | `USDJPY + GBPJPY` | All FX (`EURUSD+USDJPY+GBPJPY`) | Total Invested |
|---|---|---:|---:|---:|
| `Baseline_LO_Top2_VT10` | IS | 39.9% | 44.6% | 80.3% |
| `Baseline_LO_Top2_VT10` | VALID | 19.2% | 33.3% | 82.2% |
| `Baseline_LO_Top2_VT10` | HOLDOUT | 30.1% | 36.5% | 79.1% |
| `FXCapped_LO_Top2_VT10` | IS | 33.4% | 38.0% | 79.5% |
| `FXCapped_LO_Top2_VT10` | VALID | 16.6% | 30.6% | 82.3% |
| `FXCapped_LO_Top2_VT10` | HOLDOUT | 28.5% | 35.2% | 78.9% |
| `DispersionScaled_LO_Top2` | IS | 36.5% | 38.9% | 69.4% |
| `DispersionScaled_LO_Top2` | VALID | 18.0% | 30.6% | 73.0% |
| `DispersionScaled_LO_Top2` | HOLDOUT | 26.7% | 32.5% | 71.3% |

## 2. Full Variant Comparison (`IS` / `VALID` / `HOLDOUT`, `1x` & `3x` Costs)

| Variant | Split | `1x` Sharpe | Sortino | CAGR | MaxDD | Calmar | Turn/Day | `3x` Sharpe | `3x` CAGR | `3x` MaxDD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `Baseline_LO_Top2_VT10` | IS | **+1.38** | +2.15 | +13.63% | -5.70% | +2.39 | 30.4% | **+0.70** | +6.54% | -8.52% |
| `Baseline_LO_Top2_VT10` | VALID | **+1.37** | +2.02 | +14.78% | -7.89% | +1.87 | 33.0% | **+0.69** | +6.91% | -9.25% |
| `Baseline_LO_Top2_VT10` | HOLDOUT | **+1.21** | +1.72 | +13.75% | -9.22% | +1.49 | 34.2% | **+0.70** | +7.48% | -11.01% |
| `FXCapped_LO_Top2_VT10` | IS | **+1.14** | +1.74 | +11.13% | -7.91% | +1.41 | 29.4% | **+0.37** | +3.14% | -11.30% |
| `FXCapped_LO_Top2_VT10` | VALID | **+1.51** | +2.27 | +16.48% | -7.43% | +2.22 | 32.3% | **+0.80** | +8.24% | -8.78% |
| `FXCapped_LO_Top2_VT10` | HOLDOUT | **+1.41** | +2.03 | +16.35% | -9.07% | +1.80 | 31.8% | **+0.91** | +10.02% | -10.33% |
| `DispersionScaled_LO_Top2` | IS | **+1.34** | +2.10 | +11.83% | -5.45% | +2.17 | 27.7% | **+0.74** | +6.21% | -7.65% |
| `DispersionScaled_LO_Top2` | VALID | **+0.85** | +1.17 | +7.96% | -8.16% | +0.98 | 29.7% | **+0.19** | +1.42% | -9.48% |
| `DispersionScaled_LO_Top2` | HOLDOUT | **+0.92** | +1.25 | +9.85% | -10.06% | +0.98 | 32.3% | **+0.43** | +4.12% | -12.50% |
| `Adaptive_Hybrid_D1_H1` | IS | **+1.71** | +3.76 | +13.40% | -4.60% | +2.92 | 12.9% | **+1.07** | +8.09% | -5.30% |
| `Adaptive_Hybrid_D1_H1` | VALID | **+1.92** | +3.83 | +12.79% | -3.24% | +3.94 | 12.6% | **+1.18** | +7.57% | -4.52% |
| `Adaptive_Hybrid_D1_H1` | HOLDOUT | **+1.91** | +3.64 | +12.57% | -2.94% | +4.27 | 11.7% | **+1.03** | +6.43% | -3.75% |

### `Adaptive_Hybrid_D1_H1` Average Causal Sleeve Weights (1.0x Gross Cap)
| Split | `FXCapped_LO_Top2` | `S3_Donch48_USA100_H1` | `S1_Cont_BTCUSD_H1` | Gross Leverage |
|---|---:|---:|---:|---:|
| IS | 0.367 | 0.299 | 0.334 | 1.00x |
| VALID | 0.327 | 0.299 | 0.375 | 1.00x |
| HOLDOUT | 0.307 | 0.311 | 0.382 | 1.00x |

## 3. `1,000-Path` Stationary Block Bootstrap on `HOLDOUT` (`L=10d`, `seed=42`, `1x` Cost)

| Variant | Sh P05 | Sh P50 | Sh P95 | MaxDD P05 | MaxDD P50 | MaxDD P95 | CAGR P05 | CAGR P50 | CAGR P95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `Baseline_LO_Top2_VT10` | -0.19 | **+1.15** | +2.60 | -16.37% | -9.46% | -5.58% | -2.81% | +12.73% | +32.38% |
| `FXCapped_LO_Top2_VT10` | +0.01 | **+1.35** | +2.82 | -15.51% | -9.07% | -5.35% | -0.59% | +15.19% | +35.69% |
| `DispersionScaled_LO_Top2` | -0.45 | **+0.85** | +2.26 | -17.69% | -9.89% | -5.70% | -5.50% | +8.87% | +27.03% |
| `Adaptive_Hybrid_D1_H1` | +0.68 | **+1.90** | +3.09 | -5.57% | -3.20% | -2.08% | +3.99% | +12.49% | +22.20% |
