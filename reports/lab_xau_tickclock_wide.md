# XAUUSD Tick-Clock Wide-ATR & Spectral Entropy / Vol-of-Vol Report

## Experimental Setup & Cost Model
- **Symbol:** `XAUUSD` (`point=0.01`, `contract_size=100.0`, `swap_long=-0.7356 px/night`, `swap_short=+0.0000 px/night`)
- **Slippage:** `+15%` of entry spread
- **Part A:** Reconciled MT5 ticks via `load_reconciled_ticks` -> Tick-Clock Bars (`2,000` & `5,000` ticks/bar, breaking on `>60s` rollover gaps), `60% IS / 20% VALID / 20% HOLDOUT`, executed on actual `ask`/`bid` quotes (`SL = 2.0 ATR_tick`, `Trail = 2.0 ATR_tick`, `MaxHold = 48 bars`).
- **Part B:** 5-Year `XAUUSD` (`H1` & `H4`, resampled from `XAUUSD_M1.csv`), `IS (<2024-01-01)`, `VALID (2024-01-01..2025-06-30)`, `HOLDOUT (>=2025-07-01)`, thresholds fit strictly on `IS` (`SL = 2.0 ATR14`, `Trail = 2.0 ATR14`, `MaxHold = 72b H1 / 36b H4`).

---

## Part A — Tick-Clock Wide-ATR on Real MT5 Ticks
- **Reconciled Ticks:** `6,908,931` ticks (`2026-11-05 01:00:00.375000+00:00` to `2026-11-25 23:58:59.845000+00:00`), median tick spread = `$0.3600`
- **2,000 ticks/bar:** `3,446` bars across `16` contiguous segments (IS `2068`, VALID `689`, HOLDOUT `689`), median bar duration = `309.2s`, median `ATR_tick` = `$6.04`
- **5,000 ticks/bar:** `1,374` bars across `16` contiguous segments (IS `824`, VALID `275`, HOLDOUT `275`), median bar duration = `767.2s`, median `ATR_tick` = `$9.59`

| Bar Size | Setup | IS N | IS WR | IS PF | IS ExpR | IS MaxDD | VALID N | VALID ExpR | VALID PF | HOLD N | HOLD ExpR | HOLD PF | HOLD t | HOLD p |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2,000 | Donchian 10-bar | 115 | 36.5% | 1.08 | +0.025 | 11.80 | 41 | +0.067 | 1.20 | 38 | -0.050 | 0.88 | -0.29 | 0.7743 |
| 2,000 | Donchian 20-bar | 92 | 31.5% | 0.88 | -0.046 | 11.83 | 33 | -0.011 | 0.97 | 31 | -0.025 | 0.94 | -0.14 | 0.8909 |
| 2,000 | MomCont |r|>2.0 ATR | 11 | 36.4% | 1.27 | +0.091 | 2.28 | 5 | +0.285 | 1.86 | 3 | -0.394 | 0.39 | -0.69 | 0.5595 |
| 5,000 | Donchian 10-bar | 48 | 43.8% | 1.06 | +0.022 | 6.28 | 13 | +0.445 | 3.01 | 17 | +0.068 | 1.17 | +0.25 | 0.8057 |
| 5,000 | Donchian 20-bar | 41 | 36.6% | 0.97 | -0.009 | 5.36 | 11 | +0.472 | 3.12 | 16 | -0.111 | 0.78 | -0.38 | 0.7077 |
| 5,000 | MomCont |r|>2.0 ATR | 5 | 20.0% | 0.09 | -0.344 | 1.89 | 5 | +0.550 | 6.47 | 1 | +1.527 | inf | +0.00 | 1.0000 |

---

## Part B — Spectral Entropy & Vol-of-Vol Conditioning (5-Year XAUUSD H1 & H4)
- **H1:** `29,491` bars (`2021-11-26 01:00:00` to `2026-11-26 21:00:00`), median spread = `$0.29`, `IS_p25(SpecEnt64) = 0.8710`, `IS_p50(SpecEnt64) = 0.8892`, `IS_p50(VoV) = 0.3099`
- **H4:** `7,745` bars (`2021-11-26 00:00:00` to `2026-11-26 20:00:00`), median spread = `$0.30`, `IS_p25(SpecEnt64) = 0.8639`, `IS_p50(SpecEnt64) = 0.8839`, `IS_p50(VoV) = 0.2508`

| TF | Setup | IS N | IS WR | IS PF | IS ExpR | IS MaxDD | VALID N | VALID ExpR | VALID PF | HOLD N | HOLD ExpR | HOLD PF | HOLD t | HOLD p |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 | Donch20 (All) | 523 | 33.8% | 0.82 | -0.078 | 58.04 | 371 | -0.003 | 0.99 | 340 | +0.058 | 1.16 | +1.00 | 0.3175 |
| H1 | Donch48 (All) | 332 | 33.4% | 0.74 | -0.108 | 57.26 | 224 | +0.047 | 1.12 | 232 | +0.068 | 1.18 | +0.98 | 0.3287 |
| H1 | MR |z20|>1.5 (All) | 767 | 35.7% | 0.87 | -0.055 | 45.18 | 565 | -0.003 | 0.99 | 515 | -0.031 | 0.92 | -0.66 | 0.5117 |
| H1 | LowEnt(<p25) + Donch20 | 170 | 23.5% | 0.52 | -0.242 | 47.68 | 129 | +0.125 | 1.37 | 118 | -0.109 | 0.73 | -1.39 | 0.1679 |
| H1 | LowEnt(<p25) + Donch48 | 106 | 25.5% | 0.55 | -0.225 | 27.35 | 77 | +0.200 | 1.61 | 79 | -0.097 | 0.77 | -0.97 | 0.3346 |
| H1 | LowEnt(<p25) + MR(|z20|>1.5) | 288 | 36.8% | 0.98 | -0.007 | 15.68 | 242 | -0.115 | 0.72 | 197 | -0.008 | 0.98 | -0.11 | 0.9130 |
| H1 | LowEnt + LowVoV + Donch20 | 96 | 24.0% | 0.56 | -0.203 | 24.82 | 95 | +0.026 | 1.08 | 93 | -0.102 | 0.74 | -1.16 | 0.2476 |
| H1 | LowEnt + HighVoV + Donch20 | 88 | 23.9% | 0.54 | -0.249 | 28.85 | 49 | +0.261 | 1.72 | 31 | -0.105 | 0.74 | -0.70 | 0.4892 |
| H1 | LowEnt + LowVoV + Donch48 | 58 | 29.3% | 0.77 | -0.103 | 13.72 | 61 | +0.039 | 1.12 | 64 | -0.085 | 0.80 | -0.75 | 0.4537 |
| H1 | LowEnt + HighVoV + Donch48 | 57 | 22.8% | 0.49 | -0.279 | 19.26 | 28 | +0.389 | 2.14 | 20 | -0.162 | 0.62 | -0.93 | 0.3663 |
| H1 | LowEnt + LowVoV + MR | 165 | 37.0% | 1.07 | +0.027 | 12.62 | 167 | -0.071 | 0.82 | 154 | -0.095 | 0.77 | -1.18 | 0.2411 |
| H1 | LowEnt + HighVoV + MR | 160 | 37.5% | 0.94 | -0.021 | 13.15 | 95 | -0.049 | 0.89 | 62 | +0.364 | 2.14 | +1.93 | 0.0578 |
| H4 | Donch20 (All) | 141 | 31.2% | 0.77 | -0.100 | 24.38 | 96 | +0.058 | 1.15 | 87 | +0.306 | 2.06 | +2.43 | 0.0172 |
| H4 | Donch48 (All) | 107 | 32.7% | 0.74 | -0.104 | 18.06 | 71 | -0.037 | 0.90 | 55 | +0.358 | 2.19 | +2.11 | 0.0396 |
| H4 | MR |z20|>1.5 (All) | 212 | 33.0% | 0.89 | -0.045 | 23.31 | 150 | +0.114 | 1.31 | 144 | -0.029 | 0.93 | -0.33 | 0.7395 |
| H4 | LowEnt(<p25) + Donch20 | 47 | 38.3% | 0.94 | -0.026 | 6.69 | 29 | +0.018 | 1.05 | 31 | +0.351 | 2.30 | +1.61 | 0.1170 |
| H4 | LowEnt(<p25) + Donch48 | 31 | 32.3% | 0.67 | -0.148 | 6.26 | 24 | -0.049 | 0.89 | 22 | +0.577 | 3.43 | +2.02 | 0.0563 |
| H4 | LowEnt(<p25) + MR(|z20|>1.5) | 81 | 29.6% | 0.88 | -0.049 | 13.76 | 47 | +0.311 | 2.02 | 64 | -0.268 | 0.43 | -2.60 | 0.0116 |
| H4 | LowEnt + LowVoV + Donch20 | 24 | 33.3% | 0.40 | -0.276 | 7.82 | 20 | +0.057 | 1.14 | 19 | +0.538 | 4.25 | +2.00 | 0.0607 |
| H4 | LowEnt + HighVoV + Donch20 | 25 | 48.0% | 1.88 | +0.296 | 3.23 | 10 | +0.184 | 1.61 | 15 | +0.066 | 1.16 | +0.22 | 0.8312 |
| H4 | LowEnt + LowVoV + Donch48 | 17 | 23.5% | 0.29 | -0.372 | 7.53 | 16 | +0.045 | 1.10 | 15 | +0.708 | 5.70 | +2.17 | 0.0473 |
| H4 | LowEnt + HighVoV + Donch48 | 16 | 50.0% | 1.76 | +0.235 | 1.84 | 9 | +0.063 | 1.19 | 10 | +0.243 | 1.65 | +0.57 | 0.5852 |
| H4 | LowEnt + LowVoV + MR | 46 | 28.3% | 0.75 | -0.104 | 10.26 | 36 | -0.007 | 0.98 | 44 | -0.293 | 0.40 | -2.72 | 0.0093 |
| H4 | LowEnt + HighVoV + MR | 42 | 33.3% | 1.18 | +0.077 | 5.11 | 16 | +0.732 | 3.84 | 31 | -0.062 | 0.83 | -0.35 | 0.7316 |

---

## Diagnosis
- **Part A (Tick-Clock Wide-ATR):** `1/6` configurations achieved positive `Net ExpR` across all three splits (IS, VALID, HOLDOUT) on 1 week of reconciled ticks (`6,908,931` ticks). Because `2,000` and `5,000` tick-clock bars yield only `3446` and `1374` total bars over 7 calendar days, OOS sample sizes (VALID/HOLDOUT) are small and sensitive to single-week regime swings.
- **Part B (Spectral Entropy & Vol-of-Vol on 5Y H1/H4):** `2/24` configurations achieved positive `Net ExpR` across all three splits (IS, VALID, HOLDOUT). Low Shannon Spectral Entropy (`< IS_p25`) isolates periods where the 64-bar return spectrum deviates from white noise toward structured/periodic/trending dynamics, while Vol-of-Vol (`VoV`) separates stable low-entropy regimes from regime-transition bursts.

## Next Methodology / Hypothesis
- **Hypothesis 1 (Tick-Clock Sample Extension):** Accumulate at least 1–3 months of MT5 tick Parquet data so `2,000`-tick and `5,000`-tick bars yield `>1,000` OOS trades before drawing statistical conclusions on tick-clock Donchian/Momentum.
- **Hypothesis 2 (Spectral Band-Power Ratio & Cross-Asset Confirmation):** Instead of total Shannon Spectral Entropy alone, test the **Low-Frequency Power Ratio** (power in periods `>= 16 bars` / total power) plus **VoV** conditioning across `XAUUSD`, `EURUSD`, and `USA100` to separate trending low-entropy regimes from mean-reverting periodic oscillations.
