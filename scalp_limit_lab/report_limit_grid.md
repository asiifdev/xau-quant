# Aggressive Limit-Order Scalping Grid Lab (M1 & M5)

## 1. Experiment Design (Zero-Lookahead)
- **Pairs (11)**: `XAUUSD, XAGUSD, EURUSD, USDJPY, GBPJPY, GER40, USA100, USA500, USOIL.S, BTCUSD, ETHUSD`
- **Timeframes**: `M1` (60s) and `M5` (300s, resampled `left`/`left`)
- **Hours**: Non-crypto `09:00..21:00` server time; Crypto (`BTCUSD, ETHUSD`) `00:00..23:59`
- **SpreadGate**: Strictly causal `spread_px <= 1.25 * rolling_20d_med_spread_shifted_1 + 1e-9`
- **Splits**: `IS (< 2024-01-01)`, `VALID (2024-01-01 .. 2025-06-30)`, `HOLDOUT (>= 2025-07-01)`
- **Engines**:
  1. `Fade_Shock_Limit`: `|close[t]-open[t]| > 1.8*ATR14[t-1]`, limit at `close[t]+sign*0.25*ATR14[t]`, valid 2 bars, `SL=1.2`, `TP=1.0`, `MaxHold=6`
  2. `Micro_Pullback_Limit`: `EMA9 > EMA21 & close > EMA9` (or `<`), limit at `close[t]-dir*0.30*ATR14[t]`, valid 2 bars, `SL=1.2`, `TP=1.2`, `MaxHold=8`
  3. `Range_Edge_Limit`: `ZScore20 > 1.8` (short) or `< -1.8` (long), limit at `close[t]-dir*0.20*ATR14[t]`, valid 2 bars, `SL=1.5`, `TP=1.0`, `MaxHold=8`
  4. `Breakout_Retest_Limit`: `close[t] > hi10` (or `< lo10`), limit at `hi10`/`lo10`, valid 3 bars, `SL=1.2`, `TP=1.5`, `MaxHold=10`
- **Fill & Exit**: Gap-through fills at `open[k]`, else `limit_px`. Conservative SL-first intrabar ordering.
- **Cost Tiers**: `Gross` (0), `Net_Limit_Tight` (`0.10 * spread_px[fill_bar]`), `Net_Limit_CFD` (`0.25 * spread_px[fill_bar]`)
- **Multiple Testing**: BH-FDR on `VALID` (`N >= 100`) per tier (`q < 0.05` and `q < 0.10`). Runtime: `28.7s`.

## 2. BH-FDR Summary (VALID N >= 100)

| Cost Tier | Total Tested | VALID N>=100 | VALID ExpR>0 | FDR q<0.10 | FDR q<0.05 | Holdout ExpR>0 (q<0.10) | Holdout ExpR>0 (q<0.05) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Gross | 88 | 88 | 9 | 0 | 0 | 0/0 | 0/0 |
| Net_Limit_Tight | 88 | 88 | 3 | 0 | 0 | 0/0 | 0/0 |
| Net_Limit_CFD | 88 | 88 | 2 | 0 | 0 | 0/0 | 0/0 |

## 3. BH-FDR Survivors (`q < 0.10`) — Gross

| Symbol | TF | Engine | q_VALID | IS (N / Fill% / Tr/d / WR / PF / ExpR / t / p) | VALID (N / Fill% / Tr/d / WR / PF / ExpR / t / p) | HOLDOUT (N / Fill% / Tr/d / WR / PF / ExpR / t / p) |
|---|---|---|---:|---|---|---|
| *None* | - | - | - | - | - | - |

## 3. BH-FDR Survivors (`q < 0.10`) — Net_Limit_Tight

| Symbol | TF | Engine | q_VALID | IS (N / Fill% / Tr/d / WR / PF / ExpR / t / p) | VALID (N / Fill% / Tr/d / WR / PF / ExpR / t / p) | HOLDOUT (N / Fill% / Tr/d / WR / PF / ExpR / t / p) |
|---|---|---|---:|---|---|---|
| *None* | - | - | - | - | - | - |

## 3. BH-FDR Survivors (`q < 0.10`) — Net_Limit_CFD

| Symbol | TF | Engine | q_VALID | IS (N / Fill% / Tr/d / WR / PF / ExpR / t / p) | VALID (N / Fill% / Tr/d / WR / PF / ExpR / t / p) | HOLDOUT (N / Fill% / Tr/d / WR / PF / ExpR / t / p) |
|---|---|---|---:|---|---|---|
| *None* | - | - | - | - | - | - |

## 4. Top 15 Setups on `Net_Limit_CFD` by VALID `t-stat` (N >= 100)

| Symbol | TF | Engine | q_VALID | IS (N / Fill% / Tr/d / WR / PF / ExpR / t / p) | VALID (N / Fill% / Tr/d / WR / PF / ExpR / t / p) | HOLDOUT (N / Fill% / Tr/d / WR / PF / ExpR / t / p) |
|---|---|---|---:|---|---|---|
| GER40 | M5 | Breakout_Retest_Limit | 1.0000 | 4737 / 69.4% / 8.84 / 45.3% / 0.97 / -0.0112 / -0.72 / 4.71e-01 | 3316 / 69.9% / 8.75 / 46.1% / 0.99 / +0.0083 / +0.44 / 6.62e-01 | 3352 / 72.3% / 9.29 / 45.1% / 0.98 / -0.0071 / -0.38 / 7.03e-01 |
| GER40 | M5 | Fade_Shock_Limit | 1.0000 | 1083 / 80.2% / 2.02 / 50.6% / 0.92 / -0.0372 / -1.26 / 2.07e-01 | 679 / 80.5% / 1.79 / 53.2% / 1.05 / +0.0043 / +0.12 / 9.08e-01 | 715 / 81.2% / 1.98 / 53.3% / 1.00 / +0.0190 / +0.52 / 6.01e-01 |
| USA500 | M5 | Breakout_Retest_Limit | 1.0000 | 5074 / 71.2% / 9.38 / 44.8% / 0.94 / -0.0292 / -1.89 / 5.83e-02 | 3713 / 73.1% / 9.62 / 44.9% / 0.97 / -0.0245 / -1.35 / 1.77e-01 | 3408 / 73.0% / 9.29 / 44.7% / 0.97 / -0.0367 / -1.95 / 5.14e-02 |
| GER40 | M1 | Breakout_Retest_Limit | 1.0000 | 24189 / 70.3% / 45.13 / 45.0% / 0.93 / -0.0260 / -3.69 / 2.21e-04 | 16742 / 69.6% / 44.17 / 45.6% / 0.96 / -0.0164 / -1.93 / 5.41e-02 | 16572 / 70.3% / 45.91 / 44.6% / 0.95 / -0.0317 / -3.72 / 1.97e-04 |
| XAUUSD | M5 | Breakout_Retest_Limit | 1.0000 | 4694 / 71.5% / 8.69 / 44.1% / 0.92 / -0.0523 / -3.33 / 8.82e-04 | 3542 / 72.5% / 9.18 / 44.7% / 0.90 / -0.0427 / -2.35 / 1.87e-02 | 3193 / 72.5% / 8.72 / 44.3% / 0.97 / -0.0407 / -2.15 / 3.14e-02 |
| XAUUSD | M5 | Fade_Shock_Limit | 1.0000 | 1104 / 78.4% / 2.04 / 47.6% / 0.79 / -0.1085 / -3.70 / 2.25e-04 | 671 / 81.0% / 1.74 / 47.8% / 0.81 / -0.1048 / -2.85 / 4.48e-03 | 670 / 84.1% / 1.83 / 52.4% / 0.98 / -0.0034 / -0.09 / 9.27e-01 |
| GER40 | M5 | Range_Edge_Limit | 1.0000 | 4389 / 81.1% / 8.19 / 55.8% / 0.93 / -0.0345 / -2.82 / 4.84e-03 | 3018 / 79.9% / 7.96 / 55.5% / 0.90 / -0.0441 / -2.88 / 3.96e-03 | 3126 / 81.9% / 8.66 / 56.7% / 0.96 / -0.0186 / -1.27 / 2.03e-01 |
| GER40 | M5 | Micro_Pullback_Limit | 1.0000 | 10166 / 71.3% / 18.97 / 48.4% / 0.94 / -0.0300 / -3.10 / 1.91e-03 | 7090 / 71.6% / 18.71 / 48.6% / 0.96 / -0.0348 / -3.01 / 2.63e-03 | 7077 / 71.8% / 19.60 / 48.7% / 0.98 / -0.0302 / -2.60 / 9.33e-03 |
| GBPJPY | M5 | Fade_Shock_Limit | 1.0000 | 852 / 76.3% / 1.57 / 51.8% / 0.89 / -0.0710 / -2.23 / 2.58e-02 | 574 / 80.4% / 1.48 / 49.1% / 0.77 / -0.1188 / -3.06 / 2.35e-03 | 329 / 75.1% / 0.90 / 52.9% / 0.99 / -0.0297 / -0.48 / 6.30e-01 |
| USA500 | M5 | Fade_Shock_Limit | 1.0000 | 1439 / 82.3% / 2.66 / 49.3% / 0.88 / -0.0604 / -2.33 / 2.00e-02 | 1032 / 80.5% / 2.67 / 48.4% / 0.90 / -0.0940 / -3.11 / 1.94e-03 | 952 / 84.0% / 2.59 / 52.3% / 0.97 / -0.0135 / -0.42 / 6.74e-01 |
| USA100 | M5 | Micro_Pullback_Limit | 1.0000 | 10966 / 73.6% / 20.27 / 47.3% / 0.88 / -0.0642 / -6.79 / 1.22e-11 | 7776 / 74.0% / 20.15 / 48.1% / 0.95 / -0.0397 / -3.47 / 5.32e-04 | 7312 / 72.9% / 19.92 / 48.1% / 0.95 / -0.0408 / -3.53 / 4.12e-04 |
| USA100 | M5 | Fade_Shock_Limit | 1.0000 | 1482 / 84.2% / 2.74 / 48.9% / 0.87 / -0.0600 / -2.12 / 3.41e-02 | 1033 / 84.1% / 2.68 / 47.0% / 0.88 / -0.1075 / -3.48 / 5.16e-04 | 943 / 84.0% / 2.57 / 49.4% / 0.98 / -0.0356 / -1.03 / 3.03e-01 |
| USA100 | M5 | Breakout_Retest_Limit | 1.0000 | 5153 / 70.2% / 9.52 / 42.6% / 0.87 / -0.0733 / -4.84 / 1.32e-06 | 3658 / 71.4% / 9.48 / 42.9% / 0.93 / -0.0630 / -3.50 / 4.69e-04 | 3502 / 73.2% / 9.54 / 44.5% / 0.94 / -0.0378 / -2.06 / 3.97e-02 |
| XAUUSD | M5 | Micro_Pullback_Limit | 1.0000 | 10374 / 72.1% / 19.21 / 48.4% / 0.92 / -0.0525 / -5.42 / 5.98e-08 | 7659 / 72.9% / 19.84 / 49.1% / 0.94 / -0.0396 / -3.57 / 3.59e-04 | 7078 / 73.3% / 19.34 / 47.8% / 0.93 / -0.0477 / -4.15 / 3.34e-05 |
| USA100 | M5 | Range_Edge_Limit | 1.0000 | 5169 / 82.5% / 9.55 / 55.6% / 0.92 / -0.0452 / -3.79 / 1.51e-04 | 3647 / 83.8% / 9.45 / 55.1% / 0.89 / -0.0507 / -3.64 / 2.75e-04 | 3404 / 83.6% / 9.28 / 56.1% / 0.99 / -0.0261 / -1.81 / 7.07e-02 |

## 5. Engine & Timeframe Breakdown (VALID N >= 100)

| Tier | TF | Engine | Setups | VALID ExpR>0 | Mean VALID ExpR | Mean Fill% | Mean Tr/d | FDR q<0.10 |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Gross | M1 | Fade_Shock_Limit | 11 | 0 | -0.0699 | 75.2% | 14.47 | 0 |
| Gross | M1 | Micro_Pullback_Limit | 11 | 0 | -0.0652 | 70.8% | 112.53 | 0 |
| Gross | M1 | Range_Edge_Limit | 11 | 0 | -0.0418 | 77.8% | 46.60 | 0 |
| Gross | M1 | Breakout_Retest_Limit | 11 | 3 | -0.0339 | 69.2% | 52.32 | 0 |
| Gross | M5 | Fade_Shock_Limit | 11 | 2 | -0.0556 | 80.4% | 2.50 | 0 |
| Gross | M5 | Micro_Pullback_Limit | 11 | 0 | -0.0242 | 72.9% | 22.74 | 0 |
| Gross | M5 | Range_Edge_Limit | 11 | 1 | -0.0220 | 80.7% | 9.97 | 0 |
| Gross | M5 | Breakout_Retest_Limit | 11 | 3 | -0.0140 | 72.2% | 10.52 | 0 |
| Net_Limit_Tight | M1 | Fade_Shock_Limit | 11 | 0 | -0.1539 | 75.2% | 14.47 | 0 |
| Net_Limit_Tight | M1 | Micro_Pullback_Limit | 11 | 0 | -0.1429 | 70.8% | 112.53 | 0 |
| Net_Limit_Tight | M1 | Range_Edge_Limit | 11 | 0 | -0.1036 | 77.8% | 46.60 | 0 |
| Net_Limit_Tight | M1 | Breakout_Retest_Limit | 11 | 1 | -0.1099 | 69.2% | 52.32 | 0 |
| Net_Limit_Tight | M5 | Fade_Shock_Limit | 11 | 1 | -0.0875 | 80.4% | 2.50 | 0 |
| Net_Limit_Tight | M5 | Micro_Pullback_Limit | 11 | 0 | -0.0556 | 72.9% | 22.74 | 0 |
| Net_Limit_Tight | M5 | Range_Edge_Limit | 11 | 0 | -0.0474 | 80.7% | 9.97 | 0 |
| Net_Limit_Tight | M5 | Breakout_Retest_Limit | 11 | 1 | -0.0455 | 72.2% | 10.52 | 0 |
| Net_Limit_CFD | M1 | Fade_Shock_Limit | 11 | 0 | -0.2798 | 75.2% | 14.47 | 0 |
| Net_Limit_CFD | M1 | Micro_Pullback_Limit | 11 | 0 | -0.2594 | 70.8% | 112.53 | 0 |
| Net_Limit_CFD | M1 | Range_Edge_Limit | 11 | 0 | -0.1963 | 77.8% | 46.60 | 0 |
| Net_Limit_CFD | M1 | Breakout_Retest_Limit | 11 | 0 | -0.2240 | 69.2% | 52.32 | 0 |
| Net_Limit_CFD | M5 | Fade_Shock_Limit | 11 | 1 | -0.1354 | 80.4% | 2.50 | 0 |
| Net_Limit_CFD | M5 | Micro_Pullback_Limit | 11 | 0 | -0.1028 | 72.9% | 22.74 | 0 |
| Net_Limit_CFD | M5 | Range_Edge_Limit | 11 | 0 | -0.0853 | 80.7% | 9.97 | 0 |
| Net_Limit_CFD | M5 | Breakout_Retest_Limit | 11 | 1 | -0.0928 | 72.2% | 10.52 | 0 |

## 6. Diagnosis & Next Methodology

- **Gross vs Net Attrition**: `Gross` produced **0** BH-FDR (`q < 0.05`) survivors, `Net_Limit_Tight` (`0.10x` spread) produced **0**, and `Net_Limit_CFD` (`0.25x` spread) produced **0** (with **0** `q < 0.10` survivors remaining positive in `HOLDOUT`).
- **Adverse Selection on Limit Fills**: Passive limit orders on M1/M5 naturally suffer adverse selection (the orders that fill are disproportionately the ones where price keeps moving through the level). Conservative SL-first intrabar ordering on the fill bar captures this realistically.
- **Next Methodology**:
  1. Filter surviving engines by **volatility/compression regime** (e.g., `ATR6/ATR24` or session-specific liquidity windows like London/NY overlap) rather than full 12h/24h windows.
  2. Replace fixed symmetric/tight `TP=1.0..1.5*ATR14` with **BE_Trail** (`BE @ +1.0*ATR -> +0.1*ATR`, `TP=3.0*ATR`) on the surviving `(symbol, tf, engine)` pairs to capture tail winners.
  3. Test **multi-bar confirmation** or **microstructure spread-shrink** filters before placing limit orders to reduce adverse-selection fills.
