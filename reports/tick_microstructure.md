# H5 Tick Microstructure Discovery Report

Generated: 2026-11-26 21:03:24 UTC
Source: `data/lake/ticks/**/*.parquet`

## 1. Per-Symbol Summary

| Symbol | Total Ticks | Dates | Broker Time Range | Min Spr | Med Spr | P95 Spr | Max Spr | Crossed | Locked | Non-Mono |
|---|---:|---|---|---:|---:|---:|---:|---:|---:|---:|
| GER40 | 847,650 | 5 (2026-11-19..2026-11-25) | 2026-11-19 03:30:00..2026-11-25 22:58:59 | 1.1100 | 1.1100 | 5.3100 | 9.0000 | 0 | 0 | 0 |
| XAUUSD | 3,217,225 | 5 (2026-11-19..2026-11-25) | 2026-11-19 01:00:00..2026-11-25 23:58:59 | 0.3400 | 0.3600 | 0.3600 | 0.5100 | 0 | 0 | 0 |

---
## Symbol: GER40

### 2. Hourly/Session Microstructure (GER40)

| Broker Hour | Ticks | Active Mins | Ticks/Min | Med Spread | P95 Spread |
|---:|---:|---:|---:|---:|---:|
| 03 | 23,406 | 150 | 156.0 | 5.3100 | 6.1100 |
| 04 | 44,210 | 300 | 147.4 | 4.5100 | 6.1100 |
| 05 | 37,468 | 300 | 124.9 | 4.5100 | 6.1100 |
| 06 | 27,677 | 300 | 92.3 | 4.5100 | 5.7000 |
| 07 | 34,000 | 300 | 113.3 | 4.5100 | 5.3100 |
| 08 | 34,401 | 300 | 114.7 | 4.5100 | 5.3100 |
| 09 | 54,164 | 300 | 180.5 | 2.3100 | 2.3100 |
| 10 | 52,169 | 300 | 173.9 | 1.1100 | 1.1100 |
| 11 | 36,656 | 300 | 122.2 | 1.1100 | 1.1100 |
| 12 | 27,774 | 300 | 92.6 | 1.1100 | 1.1100 |
| 13 | 24,829 | 300 | 82.8 | 1.1100 | 1.1100 |
| 14 | 29,753 | 300 | 99.2 | 1.1100 | 1.1100 |
| 15 | 41,630 | 300 | 138.8 | 1.1100 | 1.1100 |
| 16 | 65,563 | 300 | 218.5 | 1.1100 | 1.1100 |
| 17 | 69,200 | 284 | 243.7 | 1.1100 | 1.1100 |
| 18 | 57,856 | 300 | 192.9 | 1.1100 | 1.1100 |
| 19 | 58,799 | 300 | 196.0 | 1.1100 | 1.1100 |
| 20 | 43,141 | 300 | 143.8 | 1.1100 | 1.1100 |
| 21 | 40,674 | 300 | 135.6 | 1.1100 | 1.1100 |
| 22 | 44,280 | 295 | 150.1 | 1.1100 | 1.1100 |

### 3. Return & Tick-Rule Autocorrelation (GER40)

Grid resampling uses forward-fill within active sessions (excluding >60s gaps). Net expectancy subtracts actual median tick spread (`1.0x med_spread`) per round-trip.

| Grid | N Pairs | rho1(ret) | t(ret) | p(ret) | rho1(sign) | t(sign) | p(sign) | Rule | N Trades | Gross Exp | Med Spr | Net Exp |
|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|
| 1s | 349,671 | -0.03795 | -22.46 | 1.26e-111 | -0.07595 | -45.04 | 0.00e+00 | MR | 184,033 | 0.08145 | 1.1100 | -1.02855 |
| 5s | 69,921 | 0.01485 | 3.93 | 8.58e-05 | -0.01389 | -3.67 | 0.0002 | MOM | 54,674 | 0.01513 | 1.1100 | -1.09487 |
| 30s | 11,640 | 0.01787 | 1.93 | 0.0539 | 0.00114 | 0.12 | 0.9023 | MOM | 10,714 | 0.10086 | 1.1100 | -1.00914 |
| 60s | 5,811 | 0.03835 | 2.92 | 0.0035 | 0.02726 | 2.08 | 0.0377 | MOM | 5,483 | 0.21770 | 1.1100 | -0.89230 |
| 300s | 1,150 | -0.00563 | -0.19 | 0.8487 | -0.01968 | -0.67 | 0.5049 | MR | 1,120 | 0.11672 | 1.1100 | -0.99328 |

### 4. Tick-Burst & Spread-Spike Precursors — Causal IS vs OOS (GER40)

- Chronological split by broker hours: **IS = 70h** (4,077 1m bars), **OOS = 30h** (1,752 1m bars).
- IS 90th percentile thresholds: `ticks/min > 236.0`, `med_spread > 5.3100`.

| Precursor | Horizon | OOS N(High) | OOS N(Norm) | Mean abs(ret) High | Mean abs(ret) Norm | Ratio (H/N) | Welch t p-val | Mann-Whitney p-val |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Tick-Burst (ticks/min > IS_p90) | 1m | 300 | 1,449 | 11.7373 | 6.2914 | 1.87x | 2.83e-22 | 8.66e-28 |
| Tick-Burst (ticks/min > IS_p90) | 5m | 297 | 1,440 | 27.0902 | 14.1136 | 1.92x | 2.39e-24 | 1.59e-30 |
| Spread-Spike (med_spread > IS_p90) | 1m | 44 | 1,705 | 3.5005 | 7.3216 | 0.48x | 3.36e-10 | 3.18e-05 |
| Spread-Spike (med_spread > IS_p90) | 5m | 44 | 1,693 | 6.7506 | 16.5815 | 0.41x | 4.00e-16 | 8.68e-07 |

### 5. Execution Cost Reality Check (GER40)

| Metric | Value | Notes |
|---|---:|---|
| `cost_screen.py` M1 median spread | 1.2000 | Last 730d M1 CSV |
| `cost_screen.py` total cost (`1.15x` M1 spr) | 1.3800 | `SLIP_FRAC = 0.15` |
| Observed tick median spread | 1.1100 | `-7.5%` vs M1 median |
| Observed tick p95 spread | 5.3100 | `+284.8%` vs `cost_screen` total |
| Tick median + 15% slip | 1.2765 | Equivalent `1.15x` tick spread |

---
## Symbol: XAUUSD

### 2. Hourly/Session Microstructure (XAUUSD)

| Broker Hour | Ticks | Active Mins | Ticks/Min | Med Spread | P95 Spread |
|---:|---:|---:|---:|---:|---:|
| 01 | 91,244 | 300 | 304.1 | 0.3600 | 0.4300 |
| 02 | 131,287 | 300 | 437.6 | 0.3600 | 0.3600 |
| 03 | 201,957 | 300 | 673.2 | 0.3600 | 0.3600 |
| 04 | 153,848 | 300 | 512.8 | 0.3600 | 0.3600 |
| 05 | 130,218 | 300 | 434.1 | 0.3600 | 0.3600 |
| 06 | 78,989 | 300 | 263.3 | 0.3600 | 0.3600 |
| 07 | 141,730 | 300 | 472.4 | 0.3600 | 0.3600 |
| 08 | 131,337 | 300 | 437.8 | 0.3600 | 0.3600 |
| 09 | 108,143 | 300 | 360.5 | 0.3600 | 0.3600 |
| 10 | 120,629 | 300 | 402.1 | 0.3600 | 0.3600 |
| 11 | 104,116 | 300 | 347.1 | 0.3600 | 0.3600 |
| 12 | 92,034 | 300 | 306.8 | 0.3600 | 0.3600 |
| 13 | 86,511 | 300 | 288.4 | 0.3600 | 0.3600 |
| 14 | 112,120 | 300 | 373.7 | 0.3600 | 0.3600 |
| 15 | 173,563 | 300 | 578.5 | 0.3600 | 0.3600 |
| 16 | 213,439 | 300 | 711.5 | 0.3600 | 0.3600 |
| 17 | 215,483 | 284 | 758.7 | 0.3600 | 0.3600 |
| 18 | 190,572 | 300 | 635.2 | 0.3600 | 0.3600 |
| 19 | 180,968 | 300 | 603.2 | 0.3600 | 0.3600 |
| 20 | 155,107 | 300 | 517.0 | 0.3600 | 0.3600 |
| 21 | 153,044 | 300 | 510.1 | 0.3600 | 0.3600 |
| 22 | 171,118 | 300 | 570.4 | 0.3600 | 0.3600 |
| 23 | 79,768 | 296 | 269.5 | 0.4300 | 0.4300 |

### 3. Return & Tick-Rule Autocorrelation (XAUUSD)

Grid resampling uses forward-fill within active sessions (excluding >60s gaps). Net expectancy subtracts actual median tick spread (`1.0x med_spread`) per round-trip.

| Grid | N Pairs | rho1(ret) | t(ret) | p(ret) | rho1(sign) | t(sign) | p(sign) | Rule | N Trades | Gross Exp | Med Spr | Net Exp |
|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|
| 1s | 412,665 | 0.04781 | 30.75 | 2.08e-207 | 0.04325 | 27.81 | 4.58e-170 | MOM | 386,631 | 0.01151 | 0.3600 | -0.34849 |
| 5s | 82,521 | 0.01882 | 5.41 | 6.44e-08 | -0.00532 | -1.53 | 0.1267 | MOM | 81,499 | 0.00549 | 0.3600 | -0.35451 |
| 30s | 13,741 | 0.00802 | 0.94 | 0.3469 | -0.02520 | -2.96 | 0.0031 | MOM | 13,697 | 0.00803 | 0.3600 | -0.35197 |
| 60s | 6,862 | 0.02478 | 2.05 | 0.0401 | -0.01032 | -0.85 | 0.3929 | MOM | 6,846 | 0.02417 | 0.3600 | -0.33583 |
| 300s | 1,360 | 0.00958 | 0.35 | 0.7240 | 0.02431 | 0.90 | 0.3703 | MOM | 1,360 | 0.08188 | 0.3600 | -0.27812 |

### 4. Tick-Burst & Spread-Spike Precursors — Causal IS vs OOS (XAUUSD)

- Chronological split by broker hours: **IS = 80h** (4,798 1m bars), **OOS = 35h** (2,082 1m bars).
- IS 90th percentile thresholds: `ticks/min > 734.0`, `med_spread > 0.3600`.

| Precursor | Horizon | OOS N(High) | OOS N(Norm) | Mean abs(ret) High | Mean abs(ret) Norm | Ratio (H/N) | Welch t p-val | Mann-Whitney p-val |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Tick-Burst (ticks/min > IS_p90) | 1m | 341 | 1,738 | 2.5160 | 1.3425 | 1.87x | 1.08e-20 | 7.65e-28 |
| Tick-Burst (ticks/min > IS_p90) | 5m | 337 | 1,730 | 5.7847 | 3.0156 | 1.92x | 8.67e-27 | 2.26e-35 |
| Spread-Spike (med_spread > IS_p90) | 1m | 130 | 1,949 | 1.1208 | 1.5626 | 0.72x | 5.79e-05 | 5.33e-05 |
| Spread-Spike (med_spread > IS_p90) | 5m | 122 | 1,945 | 2.6046 | 3.5211 | 0.74x | 0.0015 | 2.51e-05 |

### 5. Execution Cost Reality Check (XAUUSD)

| Metric | Value | Notes |
|---|---:|---|
| `cost_screen.py` M1 median spread | 0.3400 | Last 730d M1 CSV |
| `cost_screen.py` total cost (`1.15x` M1 spr) | 0.3910 | `SLIP_FRAC = 0.15` |
| Observed tick median spread | 0.3600 | `+5.9%` vs M1 median |
| Observed tick p95 spread | 0.3600 | `-7.9%` vs `cost_screen` total |
| Tick median + 15% slip | 0.4140 | Equivalent `1.15x` tick spread |
