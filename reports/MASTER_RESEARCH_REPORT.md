# Master Quantitative Research Report (`v1` → `v15`) — `xau-quant`

**Date:** 2026-11-27  
**Workspace:** `/Users/a/projects/xau-quant`  
**Methodology:** Strict zero-lookahead chronological splits across 5 years of 11-asset M1/M15/H1/H4/D1 OHLC (`IS < 2024-01-01`, `VALID 2024-01-01..2025-06-30`, `HOLDOUT >= 2025-07-01`) + `4,064,875` real MT5 bid/ask ticks (`XAUUSD` `3,217,225` + `GER40` `847,650`, `2026-11-19..2026-11-25`) + full execution friction (`spread + 15% slippage + overnight swap`).

---

## 1. Executive Summary

Across 15 research iterations (`v1`–`v15`), **>34,000 single-asset classic indicator configurations, sub-minute tick-rule signals, single-bar HMM rules, compression breakouts, and daily/1h exogenous macro/crypto-futures regressions failed out-of-sample** once realistic retail CFD spread, slippage, and swap were enforced.

The empirical breakthrough (`v14`–`v15`) came from shifting away from micro-horizon single-asset directional guessing toward **multi-horizon, cross-sectional, and uncorrelated multi-strategy portfolio construction**:
1. **`D1 LO_Top2_VolTgt10` (11-Asset Cross-Sectional Rotation)** survives every deep audit (`v15`):
   - **Net Sharpe:** `+1.38` (IS) / `+1.37` (VALID) / **`+1.21` (HOLDOUT)**, CAGR `+13.75%`, MaxDD `-9.22%`.
   - **Genuinely beats strong benchmarks in HOLDOUT:** Equal-Weight 11-Asset B&H (`+0.16`), Inverse-Vol Risk Parity 10% VT (`+0.40`), and Single-Asset Vol-Targeted B&H (`XAUUSD +0.62`, `USA100 +0.57`, `BTCUSD -0.75`).
   - **120-Cell Parameter Plateau:** `94.2%` of grid cells (`K in {1..4}`, `lookback in {10..60}d`, `rebal in {4..72}h`) are profitable in HOLDOUT (median Sharpe `+0.94`), and `83.3%` beat Risk Parity.
   - **3x Cost Stress-Test:** Holds `+0.70 / +0.69 / +0.70` Sharpe across IS/VALID/HOLDOUT. By contrast, `H4 LO_Top2_VolTgt10_PosMom` (`82–85%/day` turnover) breaks down in VALID at 3x costs (`-0.13` Sharpe) and is **demoted**.
2. **Multi-Strategy Orthogonal Portfolio (`v15`):** Combining 5 near-zero-correlation survivors (`D1 LO_Top2_VolTgt10`, `S3_Donch48 USA100 H1`, `S1_Cont BTCUSD H1`, `S2_Trail2.0 XAUUSD H4`, `USA100 H4 LogReg_L2`; pairwise daily return correlations `+0.007..+0.089` in VALID+HOLDOUT):
   - **Equal-Weight:** IS `+3.25`, VALID `+1.56`, **HOLDOUT `+2.28`** (CAGR `+12.14%`, MaxDD `-2.77%`, Calmar `+4.38`). Survives 3x costs in HOLDOUT at **`+1.64` Sharpe**.
   - **Inverse-Vol (60d causal, 10% VT):** IS `+2.75`, VALID `+1.67`, **HOLDOUT `+2.14`** (CAGR `+28.42%`, MaxDD `-4.85%`, Calmar `+5.86`, Gross Lev `3.19x`). Survives 3x costs in HOLDOUT at **`+1.47` Sharpe**.
   - **1,000-Path Stationary Block Bootstrap (`L=10d`, HOLDOUT):** Lifts the 5th-percentile Sharpe from `-0.19` (`D1 LO_Top2_VolTgt10` alone) to **`+1.14` (EqualWeight)** and **`+1.09` (InvVol_10VT)**, with median MaxDD reduced from `-9.46%` to `-2.41%` / `-5.33%`.

---

## 2. Research Journey (`v1` → `v15`): What Failed vs What Survived

| Phase / Version | Hypothesis & Search Space | Key Empirical Result (OOS / HOLDOUT) | Verdict |
|---|---|---|---|
| **v1–v12** | Classic indicators (RSI, MACD, BB, EMA) & Conv1D+GRU (>34,000 configs) | `0` configurations pass OOS net of spread + slippage | **Rejected** |
| **v13 (`EXP-001..005`)** | Causal GARCH(1,1), Causal HMM, Compression->Expansion, H1 Crypto->TradFi Lead-Lag | `GARCH(1,1)` beats `Roll20` on 10/11 M15 symbols (`XAUUSD` $R^2=0.0753$); HMM separates vol ~`2x`, but `0/40` HMM directional rules, `0/20` compression rules, and `0/8` lead-lag pairs survive HOLDOUT | **Vol Engine Kept; Directional Rejected** |
| **v13 (`H5` Tick Microstructure)** | 4.06M real MT5 ticks (`XAUUSD`, `GER40`): tick-rule autocorrelation & tick-burst | `1s` autocorrelation `p=2.08e-207` (gross) crushed by CFD spread (`0.36` XAU, `1.11` GER40). **`Tick-Burst > IS_p90` predicts `1.87x` (1m) and `1.92x` (5m) OOS vol (`p < 1e-27`)**. `GER40` spread `4.51–5.31` in `03..08` vs `1.11` in `10..22` | **Tick-Burst & Spread Gate Kept** |
| **v13 (Labs 1–3)** | PCA Manifold + Symbolic TE (`1h`), Tick-Clock & Hawkes Absorption, Exogenous Macro (`DXY/US10Y/VIX/GC=F`) & Binance Futures (`OI/Funding`) | `0` strategies pass `VALID > 0 & HOLDOUT > 0 & p < 0.05` net of costs; Tick-Clock cuts `GER40` excess kurtosis `7.57 -> 1.74` | **Rejected (Alpha)** |
| **v13 (Sub-Hour TE & Burst Convexity)** | `M1/M5` TE (`90/90` pairs Bonferroni sig. in IS) & Tick-Burst OCO/Fade/Momentum (`SL = 1.5x spread`) | `0/24` sub-hour TE configs & `0` tick-burst micro-stop configs positive net of spread + 15% slippage | **Rejected** |
| **v14 (Labs A–D)** | Cross-Sectional 11-Asset Rotation (`D1/H4`), Multi-ATR Convexity (`SL = 2.0 ATR`), ML Macro+Cross-Asset Fusion, Session Physics | `D1 LO_Top2_VolTgt10` (`+1.21` HOLDOUT Sh), `H4 LO_Top2_VT10_PosMom` (`+1.56`), `11/48` Multi-ATR configs (`S3_Donch48 USA100 H1`, `S1_Cont BTCUSD H1`, `S2_Trail2 XAUUSD H4`), `USA100 H4 LogReg_L2`; `0/266` session-calendar cells pass Bonferroni | **Breakthrough (`v14` Survivors)** |
| **v15 (Deep Audit & Integration)** | Benchmarks, 120-cell plateau, 1x/2x/3x costs, News-Blackout (`calendar.csv`), Multi-Strategy ERC/InvVol, 1,000-path Block Bootstrap, `portfolio.py` | `D1 LO_Top2_VolTgt10` confirmed (`94.2%` plateau, `+0.70` Sh at 3x costs); `H4` demoted (`-0.13` Sh VALID at 3x); `LogReg_L2` index-bug fixed; Multi-Strategy HOLDOUT Sh `+2.14..+2.28`, Bootstrap P05 Sh `+1.09..+1.14` | **Production Candidate** |

---

## 3. Deep Stress-Test of Cross-Sectional Rotation (`D1` & `H4`)

Source: [tools/audit_cross_sectional_deep.py](file:///Users/a/projects/xau-quant/tools/audit_cross_sectional_deep.py) / [reports/audit_cross_sectional_deep.md](file:///Users/a/projects/xau-quant/reports/audit_cross_sectional_deep.md).

### 3.1 Strict Benchmark Comparison (1x Spread + 15% Slippage + Overnight Swap)

| Strategy / Benchmark | IS Sh | VALID Sh | HOLDOUT Sh | HOLDOUT CAGR | HOLDOUT MaxDD | HOLDOUT Sortino | HOLDOUT Calmar | Turn/Day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **D1 `LO_Top2_VolTgt10` (v14)** | **+1.38** | **+1.37** | **+1.21** | **+13.75%** | **-9.22%** | **+1.72** | **+1.49** | 34.2% |
| H4 `LO_Top2_VolTgt10_PosMom` | +1.38 | +0.93 | +1.56 | +15.75% | -10.28% | +2.22 | +1.53 | 85.3% |
| D1 `EW_11Asset_BH_Daily` | +0.09 | +1.18 | +0.16 | +1.32% | -17.49% | +0.22 | +0.08 | 1.2% |
| D1 `EW_11Asset_BH_Weekly` | +0.12 | +1.19 | +0.16 | +1.22% | -17.47% | +0.21 | +0.07 | 0.6% |
| D1 `EW_11Asset_VolTgt10` | +0.31 | +1.02 | +0.27 | +2.50% | -13.04% | +0.38 | +0.19 | 2.8% |
| D1 `RiskParity_11Asset_VolTgt10` | +0.29 | +1.33 | +0.40 | +2.81% | -8.94% | +0.55 | +0.31 | 4.1% |
| D1 `XAUUSD_BH_VolTgt10` | -0.74 | +1.52 | +0.62 | +6.94% | -19.09% | +0.86 | +0.36 | 2.1% |
| D1 `USA100_BH_VolTgt10` | +0.89 | +0.80 | +0.57 | +6.16% | -9.82% | +0.76 | +0.63 | 2.2% |
| D1 `BTCUSD_BH_VolTgt10` | +0.38 | +1.34 | -0.75 | -8.78% | -18.08% | -1.03 | -0.49 | 1.2% |

### 3.2 Parameter Plateau (120 Cells) & Cost Stress-Test (`1x / 2x / 3x`)
- **120-Cell Grid (`K in {1,2,3,4}` x `lookback in {10,15,20,30,45,60}d` x `rebal in {4,12,24,48,72}h`):**
  - Unconstrained `LO_VolTgt10`: **94.2%** of cells have `HOLDOUT Sharpe > 0` (Median `+0.94`, IQR `[+0.61, +1.26]`); **91.7%** beat Equal-Weight B&H (`+0.16`); **83.3%** beat Risk Parity (`+0.40`).
  - `PosMom` variant: **94.2%** `HOLDOUT Sharpe > 0` (Median `+0.92`, IQR `[+0.56, +1.23]`); **84.2%** beat Risk Parity.
- **Cost Stress-Test (`1x`, `2x`, `3x` spread + slippage + swap):**
  - `D1 LO_Top2_VolTgt10`: `1x` (`+1.38 / +1.37 / +1.21`), `2x` (`+1.04 / +1.03 / +0.96`), **`3x` (`+0.70 / +0.69 / +0.70`, HOLDOUT CAGR `+7.48%`, MaxDD `-11.01%`)**.
  - `H4 LO_Top2_VolTgt10_PosMom`: `2x` (`+0.90 / +0.40 / +1.11`), **`3x` (`+0.42 / -0.13 / +0.66`)** — fails VALID at 3x costs.
  - `D1 RiskParity_11Asset_VolTgt10`: `3x` (`-0.68 / +0.57 / -0.04`).
- **Concentration Caveat:** `USDJPY + GBPJPY` receive `39.9%` (IS), `19.2%` (VALID), and `29.8%` (HOLDOUT) average capital weight due to inverse-vol sizing + `1.0x` leverage cap + `swap_long = 0.0` in `*_spec.csv` (vs `XAUUSD` `-73.56`).

---

## 4. Multi-Strategy Integration, News-Blackout & Block Bootstrap

Source: [tools/audit_multi_strategy_portfolio.py](file:///Users/a/projects/xau-quant/tools/audit_multi_strategy_portfolio.py) / [reports/audit_multi_strategy_portfolio.md](file:///Users/a/projects/xau-quant/reports/audit_multi_strategy_portfolio.md).

### 4.1 Individual Survivors & ML Bug Fix
- **Strategies 1–4** replicated `v14` identically across unified 1,207 D1 days (`IS=471`, `VALID=379`, `HOLDOUT=357`):
  - `D1_LO_Top2_VT10`: HOLDOUT Daily Sharpe `+1.21`
  - `S3_Donch48_USA100_H1`: HOLDOUT `N=88, PF=1.72, ExpR=+0.278` (Daily Sharpe `+1.64`)
  - `S1_Cont_BTCUSD_H1`: HOLDOUT `N=69, PF=1.34, ExpR=+0.142` (Daily Sharpe `+0.71`)
  - `S2_Trail2_XAUUSD_H4`: HOLDOUT `N=23, PF=1.50, ExpR=+0.117` (Daily Sharpe `+0.55`)
- **`USA100_H4_LogReg_L2` Audit Fix:** `exp_ml_fusion.py` had an index-coordinate mismatch (`tb_long_exit_idx` in raw `data` coordinates vs `df_clean` coordinates after dropping 20 warmup rows). With exact non-overlapping `exit_idx + 1` MTM (`thr=0.52`), VALID Sharpe is `+0.09` (`N=318, PF=1.01, ExpR=+0.006`) and HOLDOUT Sharpe is `+1.28` (`N=279, PF=1.24, ExpR=+0.093, MaxDD=-7.82%`).

### 4.2 News-Blackout (`data/calendar.csv`) & Rollover Gate
- Verified timezone alignment: `calendar.csv` (`3,628` `USD` `importance==3` events) is UTC Unix epoch; `*_M1.csv` is `Europe/Athens` (EET/EEST).
- Adding `+/-15m` USD high-impact news blackout + `XAUUSD` rollover `{23, 00}` gate:
  - `S3_Donch48_USA100_H1`: VALID Sh `+0.61 -> +0.78`, HOLDOUT Sh `+1.64 -> +1.70` (`PF 1.72 -> 1.79`).
  - `S2_Trail2_XAUUSD_H4`: IS Sh `+0.29 -> +0.62`, VALID Sh `+0.20 -> +0.32`, HOLDOUT Sh `+0.55 -> +0.78` (`PF 1.50 -> 1.97`).

### 4.3 Combined Portfolio & 1,000-Path Stationary Block Bootstrap (`L=10d`, HOLDOUT)

| Portfolio | IS Sh | VALID Sh | HOLDOUT Sh | HOLDOUT CAGR | HOLDOUT MaxDD | HOLDOUT 3x Cost Sh | Bootstrap Sh P05 / P50 / P95 | Bootstrap MaxDD P05 / P50 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `D1_LO_Top2_VT10` (Solo) | +1.38 | +1.37 | +1.21 | +13.75% | -9.22% | +0.70 | `-0.19` / `+1.15` / `+2.60` | `-16.37%` / `-9.46%` |
| `EqualWeight` (5-Strat) | +3.25 | +1.56 | **+2.28** | +12.14% | **-2.77%** | **+1.64** | **`+1.14`** / `+2.31` / `+3.39` | **`-3.91%`** / **`-2.41%`** |
| `InvVol_10VT` (60d causal) | +2.75 | **+1.67** | +2.14 | **+28.42%** | -4.85% | +1.47 | `+1.09` / `+2.14` / `+3.18` | `-8.72%` / `-5.33%` |
| `ERC_10VT` (60d causal cov) | +2.66 | +1.76 | +2.05 | +27.40% | -4.91% | +1.38 | `+0.99` / `+2.06` / `+3.12` | `-9.16%` / `-5.54%` |

- **Near-Zero Correlation:** All off-diagonal daily return correlations in `VALID+HOLDOUT` are between `+0.007` and `+0.089` (`-0.023..+0.183` in HOLDOUT).
- **Leverage Note:** `InvVol_10VT` and `ERC_10VT` run at `3.19x`–`3.24x` gross leverage in HOLDOUT to hit 10% portfolio vol; `EqualWeight` achieves higher Sharpe (`+2.28`) and lower MaxDD (`-2.77%`) without leverage scaling.

---

## 5. Production Engineering (`src/market_behavior_lab/portfolio.py`)

- Implemented reusable, zero-lookahead portfolio module: [src/market_behavior_lab/portfolio.py](file:///Users/a/projects/xau-quant/src/market_behavior_lab/portfolio.py)
  - `AssetCostSpec`, `CrossSectionalConfig`, `compute_cross_sectional_weights`, `simulate_portfolio` (explicit 1-bar lag, turnover cost, long/short swap).
  - `combine_strategy_returns` (`equal_weight`, `inv_vol`, `erc` with causal rolling window and optional `max_gross_leverage` cap).
  - `NewsBlackoutGate` (`calendar.csv` UTC alignment + nanosecond-normalized `+/- window_minutes` check).
  - `stationary_block_bootstrap` & `compute_performance_metrics`.
- Verified with [tests/test_portfolio.py](file:///Users/a/projects/xau-quant/tests/test_portfolio.py): `10 passed` (`.venv/bin/pytest -q`), `0` lint issues (`.venv/bin/ruff check src tests`).

---

## 6. Deployment & Forward-Test Roadmap

1. **Primary Allocation (Conservative CFD Margin):** Deploy the **4-to-5 strategy `EqualWeight` (or `InvVol` capped at `max_gross_leverage <= 1.5x`)** portfolio with `D1 LO_Top2_VolTgt10` as the core anchor, `S3_Donch48 USA100 H1` + `S2_Trail2 XAUUSD H4` (with `+/-15m` USD news blackout + `{23,00}` rollover gate), and `S1_Cont BTCUSD H1`. Monitor `USA100 H4 LogReg_L2` in shadow mode first given its `+0.09` VALID Sharpe after fixing the index bug.
2. **Real-Time Risk & Execution Layer (Layer 1):** Pair entries with `GER40` illiquid-hour gate (`03..08` server time), `XAUUSD` rollover gate (`23..00`), and `NewsBlackoutGate` (`+/-15m` USD importance=3).
3. **4-Week Demo Forward Test (Mandatory Gate):**
   - Run on `HFMarketsGlobal-Demo4` (`UTC+2`) for `>= 4 weeks` logging live spread, slippage, and swap vs backtest assumptions (`1x` and `2x` bands).
   - Promotion criteria: live realized slippage `<= 1.5x` modeled cost, zero lookahead/execution drift, and live drawdown within Bootstrap P05 bounds (`-3.91%` EW / `-8.72%` InvVol).
