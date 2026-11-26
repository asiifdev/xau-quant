# Tick-Burst Convexity & Execution Microstructure Report

## 1. Data & Layer 1 Gate Parameters (Fit Strictly on IS)

| Symbol | Total Ticks | Hours (IS/VAL/HOLD) | IS Range (UTC) | VAL Range (UTC) | HOLD Range (UTC) | IS Med Spread | Spread Gate (<=1.2x) | IS Pass% | IS p90 (60s) | IS p95 (60s) |
|---|---:|---:|---|---|---|---:|---:|---:|---:|---:|
| XAUUSD | 3,217,225 | 69/23/23 | 2026-11-19 01:00..2026-11-24 00:00 | 2026-11-24 01:00..2026-11-25 00:00 | 2026-11-25 01:00..2026-11-26 00:00 | 0.3600 | 0.4320 | 100.0% | 820.0 | 888.0 |
| GER40 | 847,650 | 60/20/20 | 2026-11-19 03:00..2026-11-23 23:00 | 2026-11-24 03:00..2026-11-24 23:00 | 2026-11-25 03:00..2026-11-25 23:00 | 1.1100 | 1.3320 | 72.4% | 302.0 | 350.0 |

Execution rules: Long enters at `ask`, exits at `bid`; Short enters at `bid`, exits at `ask`. 
Minimum 5m cooldown between triggers, non-overlapping trades.

## 2. Strategy Results Across IS / VALID / HOLDOUT

| Symbol | Gate | Strategy | Split | N | WinRate | PF | Net Exp (Price) | Net Exp (R) | t-stat | p-value |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| XAUUSD | p90 | A_Momentum_5m | IS | 78 | 23.08% | 0.389 | -0.28692 | -0.5313R | -2.567 | 0.01218 |
| XAUUSD | p90 | A_Momentum_5m | VALID | 20 | 15.00% | 0.084 | -0.38300 | -0.7093R | -4.461 | 0.0002682 |
| XAUUSD | p90 | A_Momentum_5m | HOLDOUT | 50 | 10.00% | 0.166 | -0.47860 | -0.8863R | -5.593 | 9.835e-07 |
| XAUUSD | p90 | A_Momentum_10m | IS | 78 | 23.08% | 0.389 | -0.28692 | -0.5313R | -2.567 | 0.01218 |
| XAUUSD | p90 | A_Momentum_10m | VALID | 20 | 15.00% | 0.084 | -0.38300 | -0.7093R | -4.461 | 0.0002682 |
| XAUUSD | p90 | A_Momentum_10m | HOLDOUT | 50 | 10.00% | 0.166 | -0.47860 | -0.8863R | -5.593 | 9.835e-07 |
| XAUUSD | p90 | B_Fade_5m | IS | 78 | 24.36% | 0.402 | -0.36756 | -0.5105R | -4.061 | 0.0001164 |
| XAUUSD | p90 | B_Fade_5m | VALID | 20 | 25.00% | 0.381 | -0.39500 | -0.5486R | -2.151 | 0.04457 |
| XAUUSD | p90 | B_Fade_5m | HOLDOUT | 50 | 38.00% | 0.806 | -0.09760 | -0.1356R | -0.740 | 0.4631 |
| XAUUSD | p90 | C_OCO_Straddle_5m | IS | 78 | 20.51% | 0.516 | -0.20628 | -0.3820R | -1.745 | 0.08499 |
| XAUUSD | p90 | C_OCO_Straddle_5m | VALID | 20 | 15.00% | 0.198 | -0.32550 | -0.6028R | -3.363 | 0.003265 |
| XAUUSD | p90 | C_OCO_Straddle_5m | HOLDOUT | 50 | 26.00% | 0.591 | -0.15480 | -0.2867R | -1.621 | 0.1113 |
| XAUUSD | p95 | A_Momentum_5m | IS | 43 | 30.23% | 0.651 | -0.14512 | -0.2687R | -1.069 | 0.2913 |
| XAUUSD | p95 | A_Momentum_5m | VALID | 12 | 25.00% | 0.684 | -0.13000 | -0.2407R | -0.512 | 0.619 |
| XAUUSD | p95 | A_Momentum_5m | HOLDOUT | 31 | 12.90% | 0.363 | -0.32677 | -0.6051R | -2.458 | 0.01997 |
| XAUUSD | p95 | A_Momentum_10m | IS | 43 | 30.23% | 0.651 | -0.14512 | -0.2687R | -1.069 | 0.2913 |
| XAUUSD | p95 | A_Momentum_10m | VALID | 12 | 25.00% | 0.684 | -0.13000 | -0.2407R | -0.512 | 0.619 |
| XAUUSD | p95 | A_Momentum_10m | HOLDOUT | 31 | 12.90% | 0.363 | -0.32677 | -0.6051R | -2.458 | 0.01997 |
| XAUUSD | p95 | B_Fade_5m | IS | 43 | 30.23% | 0.527 | -0.26558 | -0.3689R | -2.081 | 0.04355 |
| XAUUSD | p95 | B_Fade_5m | VALID | 12 | 33.33% | 0.594 | -0.22583 | -0.3137R | -0.865 | 0.4055 |
| XAUUSD | p95 | B_Fade_5m | HOLDOUT | 31 | 32.26% | 0.563 | -0.24161 | -0.3356R | -1.581 | 0.1245 |
| XAUUSD | p95 | C_OCO_Straddle_5m | IS | 43 | 34.88% | 0.976 | -0.00767 | -0.0142R | -0.060 | 0.9521 |
| XAUUSD | p95 | C_OCO_Straddle_5m | VALID | 12 | 33.33% | 0.977 | -0.00750 | -0.0139R | -0.032 | 0.9752 |
| XAUUSD | p95 | C_OCO_Straddle_5m | HOLDOUT | 31 | 22.58% | 0.401 | -0.30355 | -0.5621R | -2.260 | 0.03121 |
| GER40 | p90 | A_Momentum_5m | IS | 60 | 10.00% | 0.172 | -1.39000 | -0.8348R | -6.068 | 9.983e-08 |
| GER40 | p90 | A_Momentum_5m | VALID | 18 | 0.00% | 0.000 | -1.82111 | -1.0938R | -8.982 | 7.285e-08 |
| GER40 | p90 | A_Momentum_5m | HOLDOUT | 29 | 6.90% | 0.059 | -1.53759 | -0.9235R | -7.827 | 1.588e-08 |
| GER40 | p90 | A_Momentum_10m | IS | 60 | 10.00% | 0.172 | -1.39000 | -0.8348R | -6.068 | 9.983e-08 |
| GER40 | p90 | A_Momentum_10m | VALID | 18 | 0.00% | 0.000 | -1.82111 | -1.0938R | -8.982 | 7.285e-08 |
| GER40 | p90 | A_Momentum_10m | HOLDOUT | 29 | 6.90% | 0.059 | -1.53759 | -0.9235R | -7.827 | 1.588e-08 |
| GER40 | p90 | B_Fade_5m | IS | 60 | 26.67% | 0.365 | -1.50000 | -0.6757R | -3.991 | 0.0001845 |
| GER40 | p90 | B_Fade_5m | VALID | 18 | 38.89% | 0.664 | -0.65444 | -0.2948R | -0.837 | 0.414 |
| GER40 | p90 | B_Fade_5m | HOLDOUT | 29 | 17.24% | 0.209 | -2.02034 | -0.9101R | -4.548 | 9.522e-05 |
| GER40 | p90 | C_OCO_Straddle_5m | IS | 60 | 6.67% | 0.095 | -1.62000 | -0.9730R | -9.149 | 6.458e-13 |
| GER40 | p90 | C_OCO_Straddle_5m | VALID | 18 | 5.56% | 0.126 | -1.88778 | -1.1338R | -4.538 | 0.0002911 |
| GER40 | p90 | C_OCO_Straddle_5m | HOLDOUT | 30 | 3.33% | 0.015 | -2.01000 | -1.2072R | -12.810 | 1.824e-13 |
| GER40 | p95 | A_Momentum_5m | IS | 30 | 10.00% | 0.190 | -1.47333 | -0.8849R | -4.108 | 0.0002979 |
| GER40 | p95 | A_Momentum_5m | VALID | 7 | 14.29% | 0.079 | -1.48143 | -0.8897R | -3.531 | 0.01236 |
| GER40 | p95 | A_Momentum_5m | HOLDOUT | 12 | 16.67% | 1.081 | +0.12333 | +0.0741R | +0.078 | 0.9392 |
| GER40 | p95 | A_Momentum_10m | IS | 30 | 10.00% | 0.190 | -1.47333 | -0.8849R | -4.108 | 0.0002979 |
| GER40 | p95 | A_Momentum_10m | VALID | 7 | 14.29% | 0.079 | -1.48143 | -0.8897R | -3.531 | 0.01236 |
| GER40 | p95 | A_Momentum_10m | HOLDOUT | 12 | 16.67% | 1.081 | +0.12333 | +0.0741R | +0.078 | 0.9392 |
| GER40 | p95 | B_Fade_5m | IS | 30 | 36.67% | 0.533 | -0.97000 | -0.4369R | -1.688 | 0.1021 |
| GER40 | p95 | B_Fade_5m | VALID | 7 | 42.86% | 0.720 | -0.48143 | -0.2169R | -0.403 | 0.7006 |
| GER40 | p95 | B_Fade_5m | HOLDOUT | 12 | 25.00% | 0.287 | -1.79333 | -0.8078R | -2.097 | 0.05989 |
| GER40 | p95 | C_OCO_Straddle_5m | IS | 30 | 6.67% | 0.091 | -1.76667 | -1.0611R | -6.893 | 1.423e-07 |
| GER40 | p95 | C_OCO_Straddle_5m | VALID | 7 | 0.00% | 0.000 | -1.79571 | -1.0785R | -4.788 | 0.003039 |
| GER40 | p95 | C_OCO_Straddle_5m | HOLDOUT | 12 | 16.67% | 0.869 | -0.21000 | -0.1261R | -0.141 | 0.8903 |

## 3. Strategy C (OCO Straddle) Fill Rates

| Symbol | Gate | Split | Triggers | Filled | Fill Rate |
|---|---|---|---:|---:|---:|
| XAUUSD | p90 | IS | 78 | 78 | 100.0% |
| XAUUSD | p90 | VALID | 20 | 20 | 100.0% |
| XAUUSD | p90 | HOLDOUT | 50 | 50 | 100.0% |
| XAUUSD | p95 | IS | 43 | 43 | 100.0% |
| XAUUSD | p95 | VALID | 12 | 12 | 100.0% |
| XAUUSD | p95 | HOLDOUT | 31 | 31 | 100.0% |
| GER40 | p90 | IS | 60 | 60 | 100.0% |
| GER40 | p90 | VALID | 18 | 18 | 100.0% |
| GER40 | p90 | HOLDOUT | 30 | 30 | 100.0% |
| GER40 | p95 | IS | 30 | 30 | 100.0% |
| GER40 | p95 | VALID | 7 | 7 | 100.0% |
| GER40 | p95 | HOLDOUT | 12 | 12 | 100.0% |
