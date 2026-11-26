# Lab Report: Tick-Clock, Liquidity Absorption & Hawkes Intensity Regimes

## 1. Dataset & Chronological Split Summary

| Symbol | Valid Ticks | Median Spread | Hours (IS / VALID / HOLDOUT) | IS Window | VALID Window | HOLDOUT Window |
|---|---:|---:|---:|---|---|---|
| XAUUSD | 3,217,225 | 0.3600 | 69 / 23 / 23 (115h) | 2026-11-19 01:00..2026-11-24 00:00 | 2026-11-24 01:00..2026-11-25 00:00 | 2026-11-25 01:00..2026-11-26 00:00 |
| GER40 | 847,650 | 1.1100 | 60 / 20 / 20 (100h) | 2026-11-19 03:00..2026-11-23 23:00 | 2026-11-24 03:00..2026-11-24 23:00 | 2026-11-25 03:00..2026-11-25 23:00 |

## 2. Test 2A — Event-Time Tick-Clock vs 1-Minute Wall-Clock Bars

### XAUUSD (`500 ticks/bar` vs `1m Wall-Clock`)

| Clock | Split | N Returns | Med Dur (s) | Std (log-ret) | Skew | Excess Kurtosis | Lag-1 `rho1` | `VR(4)` |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Tick-Clock | IS | 3,752 | 56.5 | 0.000635 | 0.6031 | 6.0946 | 0.0210 | 1.0228 |
| Tick-Clock | VALID | 1,263 | 59.0 | 0.000511 | 0.1511 | 0.5985 | -0.0114 | 0.9355 |
| Tick-Clock | HOLDOUT | 1,411 | 49.6 | 0.000687 | -0.1563 | 2.3934 | -0.0530 | 0.8951 |
| 1m Wall-Clock | IS | 4,135 | 60.0 | 0.000602 | 0.6063 | 6.1572 | 0.0270 | 1.0469 |
| 1m Wall-Clock | VALID | 1,378 | 60.0 | 0.000480 | -0.1647 | 3.4000 | 0.0219 | 1.0032 |
| 1m Wall-Clock | HOLDOUT | 1,361 | 60.0 | 0.000667 | -0.3395 | 4.7116 | 0.0123 | 0.9785 |

### GER40 (`200 ticks/bar` vs `1m Wall-Clock`)

| Clock | Split | N Returns | Med Dur (s) | Std (log-ret) | Skew | Excess Kurtosis | Lag-1 `rho1` | `VR(4)` |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Tick-Clock | IS | 2,412 | 75.9 | 0.000448 | 0.2837 | 1.7396 | -0.0239 | 0.9936 |
| Tick-Clock | VALID | 844 | 77.3 | 0.000416 | -0.2834 | 2.3881 | -0.0538 | 0.9680 |
| Tick-Clock | HOLDOUT | 973 | 66.3 | 0.000444 | -0.1041 | 1.0769 | -0.0037 | 0.9660 |
| 1m Wall-Clock | IS | 3,504 | 60.0 | 0.000362 | 0.5867 | 7.5740 | 0.0344 | 1.0509 |
| 1m Wall-Clock | VALID | 1,168 | 60.0 | 0.000334 | -0.0532 | 1.7121 | 0.0595 | 1.0923 |
| 1m Wall-Clock | HOLDOUT | 1,151 | 60.0 | 0.000404 | 0.2936 | 1.6859 | 0.0308 | 1.0031 |

## 3. Test 2B — Liquidity Absorption Anomaly (`Tick Burst + Pinned Price`)

### XAUUSD (Excluded hours: `23`, `IS_p80_ticks=646.0`, `IS_p90_abs=1971.86`, `med_spread=0.36`)

- Active 1m windows: 6,584; High-Absorption Burst signals: 139 (zero-move `micro_move==0` excluded from directional test: IS=1, VALID=0, HOLDOUT=0)

| Horizon | Split | N | Follow Gross | Fade Gross | Follow Net | Fade Net | t-stat (Gross Follow) | t-stat (Net Follow) | t-stat (Net Fade) | Fade WR |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1m | IS | 76 | +0.2575 | -0.2575 | -0.1025 | -0.6175 | +0.65 | -0.26 | -1.55 | 47.4% |
| 1m | VALID | 35 | -0.2071 | +0.2071 | -0.5671 | -0.1529 | -0.53 | -1.44 | -0.39 | 62.9% |
| 1m | HOLDOUT | 27 | -0.5119 | +0.5119 | -0.8719 | +0.1519 | -0.98 | -1.66 | +0.29 | 55.6% |
| 5m | IS | 76 | +0.4625 | -0.4625 | +0.1025 | -0.8225 | +0.63 | +0.14 | -1.12 | 46.1% |
| 5m | VALID | 35 | -0.3274 | +0.3274 | -0.6874 | -0.0326 | -0.30 | -0.63 | -0.03 | 37.1% |
| 5m | HOLDOUT | 26 | +0.1388 | -0.1388 | -0.2212 | -0.4988 | +0.11 | -0.17 | -0.38 | 53.8% |

### GER40 (Excluded hours: `03, 04, 05, 06, 07, 08`, `IS_p80_ticks=210.0`, `IS_p90_abs=107.92`, `med_spread=1.11`)

- Active 1m windows: 4,179; High-Absorption Burst signals: 115 (zero-move `micro_move==0` excluded from directional test: IS=14, VALID=4, HOLDOUT=2)

| Horizon | Split | N | Follow Gross | Fade Gross | Follow Net | Fade Net | t-stat (Gross Follow) | t-stat (Net Follow) | t-stat (Net Fade) | Fade WR |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1m | IS | 54 | +0.8167 | -0.8167 | -0.2933 | -1.9267 | +0.47 | -0.17 | -1.12 | 42.6% |
| 1m | VALID | 14 | -0.8571 | +0.8571 | -1.9671 | -0.2529 | -0.36 | -0.82 | -0.11 | 50.0% |
| 1m | HOLDOUT | 27 | -3.1111 | +3.1111 | -4.2211 | +2.0011 | -1.07 | -1.45 | +0.69 | 51.9% |
| 5m | IS | 53 | +2.2396 | -2.2396 | +1.1296 | -3.3496 | +0.53 | +0.27 | -0.80 | 49.1% |
| 5m | VALID | 14 | +11.9643 | -11.9643 | +10.8543 | -13.0743 | +1.56 | +1.42 | -1.71 | 42.9% |
| 5m | HOLDOUT | 27 | -5.9259 | +5.9259 | -7.0359 | +4.8159 | -0.80 | -0.94 | +0.65 | 48.1% |

## 4. Test 2C — Hawkes-like Intensity Transition (`Sustained Burst` vs `Burst -> Cool-down`)

Evaluated on non-overlapping regime-entry events (cooldown = horizon `1m` or `5m`), conditioning on non-zero prior 30s micro-move (`mid_t - mid_{t-30s}`).

### XAUUSD (`IS_p80_fast=107.54`, `IS_p80_slow=105.65`, `med_spread=0.36`)

| Regime | Horizon | Split | N (Non-Ovlp) | Cont Gross | Rev Gross | Cont Net | Rev Net | t-stat (Gross Cont) | t-stat (Net Cont) | t-stat (Net Rev) | Cont WR |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Sustained Burst | 1m | IS | 297 | +0.1772 | -0.1772 | -0.1828 | -0.5372 | +0.89 | -0.92 | -2.70 | 51.2% |
| Sustained Burst | 1m | VALID | 84 | +0.0483 | -0.0483 | -0.3117 | -0.4083 | +0.15 | -0.99 | -1.30 | 42.9% |
| Sustained Burst | 1m | HOLDOUT | 110 | -0.8118 | +0.8118 | -1.1718 | +0.4518 | -2.49 | -3.59 | +1.38 | 41.8% |
| Sustained Burst | 5m | IS | 125 | +0.0726 | -0.0726 | -0.2874 | -0.4326 | +0.11 | -0.43 | -0.65 | 44.0% |
| Sustained Burst | 5m | VALID | 35 | -0.4680 | +0.4680 | -0.8280 | +0.1080 | -0.58 | -1.03 | +0.13 | 48.6% |
| Sustained Burst | 5m | HOLDOUT | 48 | -1.0033 | +1.0033 | -1.3633 | +0.6433 | -1.10 | -1.50 | +0.71 | 43.8% |
| Burst -> Cool-down | 1m | IS | 109 | +0.2502 | -0.2502 | -0.1098 | -0.6102 | +0.82 | -0.36 | -1.99 | 55.0% |
| Burst -> Cool-down | 1m | VALID | 39 | +0.4387 | -0.4387 | +0.0787 | -0.7987 | +1.30 | +0.23 | -2.36 | 56.4% |
| Burst -> Cool-down | 1m | HOLDOUT | 61 | +0.3763 | -0.3763 | +0.0163 | -0.7363 | +1.06 | +0.05 | -2.06 | 57.4% |
| Burst -> Cool-down | 5m | IS | 67 | +0.5493 | -0.5493 | +0.1893 | -0.9093 | +0.68 | +0.23 | -1.12 | 59.7% |
| Burst -> Cool-down | 5m | VALID | 18 | -0.3011 | +0.3011 | -0.6611 | -0.0589 | -0.29 | -0.64 | -0.06 | 44.4% |
| Burst -> Cool-down | 5m | HOLDOUT | 35 | +0.9167 | -0.9167 | +0.5567 | -1.2767 | +0.82 | +0.50 | -1.15 | 60.0% |

### GER40 (`IS_p80_fast=34.83`, `IS_p80_slow=34.81`, `med_spread=1.11`)

| Regime | Horizon | Split | N (Non-Ovlp) | Cont Gross | Rev Gross | Cont Net | Rev Net | t-stat (Gross Cont) | t-stat (Net Cont) | t-stat (Net Rev) | Cont WR |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Sustained Burst | 1m | IS | 262 | +0.3286 | -0.3286 | -0.7814 | -1.4386 | +0.35 | -0.83 | -1.53 | 46.9% |
| Sustained Burst | 1m | VALID | 83 | +1.4096 | -1.4096 | +0.2996 | -2.5196 | +0.99 | +0.21 | -1.76 | 49.4% |
| Sustained Burst | 1m | HOLDOUT | 134 | -0.3246 | +0.3246 | -1.4346 | -0.7854 | -0.25 | -1.11 | -0.61 | 47.8% |
| Sustained Burst | 5m | IS | 99 | +0.3727 | -0.3727 | -0.7373 | -1.4827 | +0.11 | -0.22 | -0.44 | 43.4% |
| Sustained Burst | 5m | VALID | 33 | +4.3182 | -4.3182 | +3.2082 | -5.4282 | +1.15 | +0.85 | -1.44 | 63.6% |
| Sustained Burst | 5m | HOLDOUT | 49 | +6.3367 | -6.3367 | +5.2267 | -7.4467 | +1.41 | +1.17 | -1.66 | 59.2% |
| Burst -> Cool-down | 1m | IS | 168 | -0.1935 | +0.1935 | -1.3035 | -0.9165 | -0.21 | -1.39 | -0.98 | 46.4% |
| Burst -> Cool-down | 1m | VALID | 55 | -1.2182 | +1.2182 | -2.3282 | +0.1082 | -0.67 | -1.28 | +0.06 | 45.5% |
| Burst -> Cool-down | 1m | HOLDOUT | 88 | -1.6136 | +1.6136 | -2.7236 | +0.5036 | -1.15 | -1.93 | +0.36 | 44.3% |
| Burst -> Cool-down | 5m | IS | 66 | -2.9803 | +2.9803 | -4.0903 | +1.8703 | -0.85 | -1.17 | +0.53 | 43.9% |
| Burst -> Cool-down | 5m | VALID | 21 | -6.7143 | +6.7143 | -7.8243 | +5.6043 | -0.99 | -1.15 | +0.82 | 42.9% |
| Burst -> Cool-down | 5m | HOLDOUT | 36 | +8.2500 | -8.2500 | +7.1400 | -9.3600 | +2.00 | +1.73 | -2.27 | 61.1% |
