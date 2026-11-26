# Adaptive_Hybrid_V2_D1_H1 (2-Sleeve Remediated Strategy) Revalidation Report

## Provenance & Methodology
- **Git Commit:** `4a76046`
- **Script:** `tools/exp_adaptive_hybrid_v2.py`
- **Data Range:** `2021-11-26` to `2026-11-26` (`11` assets, `1274` total D1 bars, `1209` post-`65d`-warmup days)
- **Chronological Splits (Zero Lookahead):** `IS < 2024-01-01` (`471d`: `2022-03-01..2023-12-29`), `VALID 2024-01-01..2025-06-30` (`379d`: `2024-01-02..2025-06-30`), `HOLDOUT >= 2025-07-01` (`359d`: `2025-07-01..2026-11-26`)
- **Strategy Composition (`Adaptive_Hybrid_V2_D1_H1`):** `D1_FXCapped_LO_Top2` + `S3_Donch48_USA100_H1` (**excluding** `S1_Cont_BTCUSD_H1` per Track 4 Adversarial Review).
- **Allocation & Leverage:** Causal 60-day inverse-volatility (`InvVol`) sleeve allocation with `10%` target vol and strict `1.0x` gross leverage cap (`scale = min(1.0, 0.10 / port_vol)`).
- **Cost Model (`1x`):** Half-spread + `15%` slippage + overnight swap (`data/*_spec.csv`) using the fixed `% p.a.` swap formula in `exp_cross_sectional.py` (`contract_size < 50.0` -> `(swap / 100) / 365`); `3x` scales spread, slippage, and swap terms by `3.0`.

## 1. Full Performance Comparison (`IS` / `VALID` / `HOLDOUT`, `1x` & `3x` Costs)

| Strategy | Split | `1x` Sharpe | Sortino | CAGR | MaxDD | Calmar | Turn/Day | `3x` Sharpe | `3x` CAGR | `3x` MaxDD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `D1_FXCapped_LO_Top2` | IS | **+1.03** | +1.57 | +9.96% | -7.95% | +1.25 | 29.4% | **+0.04** | -0.07% | -13.90% |
| `D1_FXCapped_LO_Top2` | VALID | **+1.38** | +2.07 | +14.93% | -7.62% | +1.96 | 32.3% | **+0.42** | +3.98% | -9.34% |
| `D1_FXCapped_LO_Top2` | HOLDOUT | **+1.31** | +1.87 | +14.93% | -9.14% | +1.63 | 31.6% | **+0.60** | +6.25% | -11.84% |
| `S3_Donch48_USA100_H1` | IS | **+1.01** | +2.24 | +12.69% | -6.11% | +2.08 | 0.0% | **+0.64** | +7.56% | -7.76% |
| `S3_Donch48_USA100_H1` | VALID | **+0.61** | +1.37 | +7.09% | -9.12% | +0.78 | 0.0% | **+0.33** | +3.37% | -9.50% |
| `S3_Donch48_USA100_H1` | HOLDOUT | **+1.71** | +3.75 | +19.04% | -4.48% | +4.25 | 0.0% | **+1.47** | +16.02% | -4.64% |
| `S1_Cont_BTCUSD_H1` | IS | **+1.15** | +2.69 | +14.47% | -6.68% | +2.17 | 0.0% | **+1.03** | +12.79% | -7.43% |
| `S1_Cont_BTCUSD_H1` | VALID | **+1.68** | +3.55 | +16.12% | -5.57% | +2.89 | 0.0% | **+1.35** | +12.63% | -6.98% |
| `S1_Cont_BTCUSD_H1` | HOLDOUT | **+0.71** | +1.44 | +6.63% | -4.87% | +1.36 | 0.0% | **-0.06** | -1.05% | -9.86% |
| `Adaptive_Hybrid_V2_D1_H1` | IS | **+1.45** | +2.65 | +11.84% | -5.98% | +1.98 | 17.9% | **+0.51** | +3.81% | -7.25% |
| `Adaptive_Hybrid_V2_D1_H1` | VALID | **+1.26** | +2.22 | +10.57% | -5.32% | +1.99 | 18.4% | **+0.42** | +3.15% | -7.39% |
| `Adaptive_Hybrid_V2_D1_H1` | HOLDOUT | **+2.04** | +3.77 | +17.24% | -3.83% | +4.50 | 16.8% | **+1.39** | +11.31% | -5.86% |
| `Adaptive_Hybrid_D1_H1_3Sleeve` | IS | **+1.66** | +3.63 | +12.94% | -4.63% | +2.80 | 12.9% | **+0.91** | +6.79% | -5.40% |
| `Adaptive_Hybrid_D1_H1_3Sleeve` | VALID | **+1.85** | +3.68 | +12.30% | -3.26% | +3.78 | 12.6% | **+0.98** | +6.19% | -4.56% |
| `Adaptive_Hybrid_D1_H1_3Sleeve` | HOLDOUT | **+1.89** | +3.59 | +12.42% | -3.04% | +4.09 | 11.7% | **+0.90** | +5.54% | -4.36% |

## 2. Side-by-Side Comparison: 2-Sleeve `V2` vs 3-Sleeve `Adaptive_Hybrid_D1_H1`

### A. Pure Exclusion Effect (`S1_Cont_BTCUSD_H1` Removed, Current Dataset & Fixed Swap)
| Split | `V2` (2-Sleeve) `1x` Sh | `3-Sleeve` (Current) `1x` Sh | Delta Sh | `V2` CAGR | `3-Sleeve` CAGR | `V2` MaxDD | `3-Sleeve` MaxDD | `V2` `3x` Sh | `3-Sleeve` `3x` Sh |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IS | **+1.45** | +1.66 | -0.21 | +11.84% | +12.94% | -5.98% | -4.63% | **+0.51** | +0.91 |
| VALID | **+1.26** | +1.85 | -0.59 | +10.57% | +12.30% | -5.32% | -3.26% | **+0.42** | +0.98 |
| HOLDOUT | **+2.04** | +1.89 | +0.15 | +17.24% | +12.42% | -3.83% | -3.04% | **+1.39** | +0.90 |

### B. Vs Preserved Historical 3-Sleeve Baseline (`reports/lab_adaptive_dispersion.md`, `1.91` HOLDOUT Sh)
| Split | `V2` (2-Sleeve, Current) `1x` Sh | Preserved `3-Sleeve` `1x` Sh | Delta Sh | `V2` CAGR | Preserved CAGR | `V2` MaxDD | Preserved MaxDD | `V2` `3x` Sh | Preserved `3x` Sh |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IS | **+1.45** | +1.71 | -0.26 | +11.84% | +13.40% | -5.98% | -4.60% | **+0.51** | +1.07 |
| VALID | **+1.26** | +1.92 | -0.66 | +10.57% | +12.79% | -5.32% | -3.24% | **+0.42** | +1.18 |
| HOLDOUT | **+2.04** | +1.91 | +0.13 | +17.24% | +12.57% | -3.83% | -2.94% | **+1.39** | +1.03 |

## 3. Sleeve Attribution (`Adaptive_Hybrid_V2_D1_H1`, `1x` Cost)

| Split | Sleeve | Avg Weight | Min..Max Weight | Ann Ret Contrib | Cum Ret Contrib | % Total Return | % Portfolio Var | Cross-Sleeve Corr |
|---|---|---:|---|---:|---:|---:|---:|---:|
| IS | `D1_FXCapped_LO_Top2` | 0.555 | 0.411..0.686 | +5.57% | +10.66% | 48.4% | 46.0% | -0.018 |
| IS | `S3_Donch48_USA100_H1` | 0.445 | 0.314..0.589 | +5.94% | +11.39% | 51.6% | 54.0% | -0.018 |
| VALID | `D1_FXCapped_LO_Top2` | 0.527 | 0.314..0.725 | +6.76% | +10.44% | 65.1% | 47.3% | +0.037 |
| VALID | `S3_Donch48_USA100_H1` | 0.473 | 0.275..0.686 | +3.63% | +5.34% | 34.9% | 52.7% | +0.037 |
| HOLDOUT | `D1_FXCapped_LO_Top2` | 0.491 | 0.320..0.669 | +6.42% | +9.37% | 39.6% | 45.7% | +0.100 |
| HOLDOUT | `S3_Donch48_USA100_H1` | 0.505 | 0.331..0.680 | +9.80% | +14.73% | 60.4% | 54.3% | +0.100 |

### `1.0x` Gross Leverage Cap Verification
| Slice | Min | P05 | Median | P95 | Max | Days `> 1.0` |
|---|---:|---:|---:|---:|---:|---:|
| `V2_eval_idx` | 0.868538 | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 0 |
| `V2_all_D1_bars` | 0.868538 | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 0 |
| `V2_IS` | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 0 |
| `V2_VALID` | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 0 |
| `V2_HOLDOUT` | 0.868538 | 0.981349 | 1.000000 | 1.000000 | 1.000000 | 0 |

## 4. HOLDOUT Block Bootstrap (`1,000` Paths, `seed=42`, `1x` Cost)

### A. `Adaptive_Hybrid_V2_D1_H1` Stationary vs Moving-Block (`L = 5, 10, 20, 40` days)
| Method | `L` | Sh P05 | Sh P50 | Sh P95 | MaxDD P05 | MaxDD P50 | MaxDD P95 | CAGR P05 | CAGR P50 | CAGR P95 | `P(Sh > 0)` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Stationary | 5 | +0.67 | **+1.96** | +3.19 | -7.41% | -4.32% | -2.87% | +4.76% | +16.26% | +29.75% | 99.4% |
| MovingBlock | 5 | +0.77 | **+1.96** | +3.19 | -7.84% | -4.55% | -2.79% | +5.58% | +16.49% | +29.40% | 99.7% |
| Stationary | 10 | +0.70 | **+2.00** | +3.23 | -7.46% | -4.13% | -2.78% | +4.92% | +16.65% | +30.55% | 99.7% |
| MovingBlock | 10 | +1.00 | **+2.05** | +3.09 | -6.85% | -4.04% | -2.72% | +7.54% | +17.40% | +29.82% | 99.9% |
| Stationary | 20 | +0.67 | **+2.05** | +3.28 | -6.76% | -4.04% | -2.85% | +4.74% | +17.37% | +31.36% | 99.0% |
| MovingBlock | 20 | +0.81 | **+2.12** | +3.43 | -6.49% | -4.06% | -2.71% | +6.28% | +18.45% | +33.18% | 100.0% |
| Stationary | 40 | +0.63 | **+2.05** | +3.22 | -6.65% | -4.12% | -3.01% | +4.41% | +17.31% | +30.01% | 99.6% |
| MovingBlock | 40 | +1.06 | **+2.40** | +3.56 | -5.53% | -3.54% | -2.64% | +7.98% | +21.13% | +34.79% | 100.0% |

### B. Stationary Block Bootstrap Strategy Comparison (`L = 10d`, `seed=42`, `1x` Cost)
| Strategy | Sh P05 | Sh P50 | Sh P95 | MaxDD P05 | MaxDD P50 | MaxDD P95 | CAGR P05 | CAGR P50 | CAGR P95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `D1_FXCapped_LO_Top2` | -0.14 | **+1.28** | +2.73 | -16.18% | -9.15% | -5.44% | -2.28% | +14.16% | +33.98% |
| `S3_Donch48_USA100_H1` | +0.48 | **+1.66** | +2.83 | -10.24% | -5.78% | -3.73% | +4.17% | +18.06% | +38.15% |
| `Adaptive_Hybrid_V2_D1_H1` | +0.70 | **+2.00** | +3.23 | -7.46% | -4.13% | -2.78% | +4.92% | +16.65% | +30.55% |
| `Adaptive_Hybrid_D1_H1_3Sleeve` | +0.64 | **+1.87** | +3.02 | -5.46% | -3.20% | -2.14% | +3.53% | +12.19% | +21.98% |

## 5. Per-Year & Volatility Regime Stability (`Adaptive_Hybrid_V2_D1_H1`, `1x` Cost, Post-Warmup)

### A. Per-Year Breakdown
| Year | Days | Ann Sharpe | CAGR | MaxDD | Ann Vol |
|---:|---:|---:|---:|---:|---:|
| 2022 | 216 | +1.17 | +9.92% | -5.98% | 8.40% |
| 2023 | 255 | +1.71 | +13.50% | -3.68% | 7.58% |
| 2024 | 254 | +1.41 | +12.80% | -5.32% | 8.80% |
| 2025 | 252 | +2.19 | +16.89% | -3.58% | 7.24% |
| 2026 | 232 | +1.37 | +11.50% | -3.83% | 8.17% |

### B. Causal 20d Realized Volatility Terciles
| Regime | Days | Ann Sharpe | CAGR | MaxDD | Ann Vol |
|---|---:|---:|---:|---:|---:|
| Low Vol (<= 6.30%) | 403 | +2.35 | +19.27% | -3.98% | 7.62% |
| Mid Vol (6.30%-8.29%) | 403 | +0.95 | +7.74% | -4.39% | 8.19% |
| High Vol (> 8.29%) | 403 | +1.44 | +12.32% | -6.01% | 8.28% |
