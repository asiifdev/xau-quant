# Independent Adversarial Review: `Adaptive_Hybrid_D1_H1` (Track 4)

**Target System:** `Adaptive_Hybrid_D1_H1` (`FXCapped_LO_Top2_VT10` + `S3_Donch48_USA100_H1` + `S1_Cont_BTCUSD_H1`)  
**Baseline Commit:** `f7b344f` (`/Users/a/projects/xau-quant`)  
**Review Mode:** Independent Adversarial Falsification (Zero modifications to `src/`, `mql5/`, or `tools/`)  
**Overall Verdict:** **REJECT** (`Adaptive_Hybrid_D1_H1` as specified) / **CONDITIONAL PASS** for a remediated D1-core paper engine (`FXCapped_LO_Top2` + strict IS+VALID-only guardrails)

---

## Executive Summary

`Adaptive_Hybrid_D1_H1` reports a headline HOLDOUT Sharpe of **`+1.911`** (`+12.57%` CAGR, `-2.94%` MaxDD) over `357` trading days (`2025-07-01` to `2026-11-24`), compared to **`+1.413`** for `FXCapped_LO_Top2_VT10` alone. Our adversarial audit across seven independent dimensions falsifies the claim that `Adaptive_Hybrid_D1_H1` represents a validated `1.91` Sharpe system:

1. **Post-HOLDOUT Selection Bias Explains 100% of the Lift:** `S3_Donch48_USA100_H1` was ranked **#14 / 48** on `IS+VALID` (`+0.836` Sharpe; `VALID_p = 0.4349`), yet was selected after `tools/exp_multi_atr_convexity.py:493-503` conditioned on `HOLDOUT > 0`, where it happened to rank **#1 / 48** (`+1.644`). Replacing the two H1 sleeves with *any* `IS+VALID`-only top-2 rule collapses `Adaptive_Hybrid_D1_H1` HOLDOUT Sharpe from **`+1.911`** to **`+1.006 – +1.431`** (at or below `FXCapped_LO_Top2` alone).
2. **Swap Accounting Bug & Extreme-Vol Cost Fragility:** `tools/exp_cross_sectional.py:160-161` applies a point-based swap formula to `% p.a.` CFDs (`contract_size = 1.0`), underestimating `BTCUSD` swap by **`1,677.9x`** and `USA100`/`GER40` by **`50x`**. Fixing this drops `FXCapped_LO_Top2` HOLDOUT Sharpe from `+1.413` to **`+1.310`** and Hybrid from `+1.911` to **`+1.854`**. Worse, under `3x–5x` shock-bar slippage (`|r_1bar| > 2.5 ATR14`), `S1_Cont_BTCUSD_H1` collapses to **`-0.063` (3x) / `-0.828` (5x)** HOLDOUT Sharpe, pulling `Adaptive_Hybrid_D1_H1` down to **`+1.397` (3x) / `+0.890` (5x)**.
3. **Statistical Insignificance & Extreme Trade Concentration:** Stationary block bootstrap (`L = 1..40`) shows `Adaptive_Hybrid_D1_H1` fails to beat `FXCapped_LO_Top2` significantly (`p_pair(<= FXCapped) = 14.6%–29.2%`). Deflated Sharpe Ratio across `48` tested configs is **`0.5048`**. In HOLDOUT, `S1_Cont_BTCUSD_H1` (`N=69`, `p=0.3917`) derives **`70.4%`** of its total return from **1 trade** (`+6.89R / +9.79R`) and turns negative (`-3.69R`, PF `0.87`) without its Top 3 trades.
4. **Universe & Concentration Fragility:** Removing `USDJPY` collapses `FXCapped_LO_Top2` IS Sharpe from `+1.140` to **`+0.180`**. InvVol allocates **`69.3%`** of hybrid weight to the two single-asset H1 sleeves (`38.2%` BTCUSD, `31.1%` USA100), and all three sleeves are in drawdown simultaneously on **`60.5%`** (`216/357`) of HOLDOUT days.

---

## 1. Data Snooping & Selection Bias (CRITICAL)

### 1.1 Post-HOLDOUT Conditioning in `exp_multi_atr_convexity.py`
In `tools/exp_multi_atr_convexity.py:493-503` (and `reports/lab_multi_atr_convexity.md:84-98`), all `48` configurations (`3` setups × `2` variants × `4` symbols × `2` timeframes) were filtered for *"Cross-Split Positive Survivors (`IS > 0`, `VALID > 0`, `HOLDOUT > 0`, `N >= 10`)"*, explicitly conditioning sleeve selection on `HOLDOUT`.

Evaluating all `48` configs through the exact `simulate_convexity_with_mtm` + `align_bar_r_to_daily` + `calc_metrics_ext` pipeline at `1x` cost:

| Sleeve | IS Sharpe (`N`) | VALID Sharpe (`N`) | IS+VAL Combined | Rank (IS+VAL) | Rank (`min(IS,VAL)`) | HOLDOUT Sharpe (`N`) | Rank (HOLDOUT) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`S3_Donch48_USA100_H1`** | `+1.014` (`180`) | `+0.611` (`115`) | `+0.836` | **#14 / 48** | **#11 / 48** | **`+1.644`** (`88`) | **#1 / 48** |
| **`S1_Cont_BTCUSD_H1`** | `+1.152` (`143`) | `+1.682` (`84`) | `+1.336` | **#2 / 48** | **#1 / 48** | `+0.715` (`69`) | **#4 / 48** |

Top 5 by `IS+VALID` Combined Sharpe:
1. `S2_Trail2.0_BTCUSD_H1`: `ISV=+1.625` (`IS=+0.973`, `VAL=+2.407`, `HO=+0.536`, HOLDOUT rank `#12`)
2. `S1_Cont_BTCUSD_H1`: `ISV=+1.336` (`IS=+1.152`, `VAL=+1.682`, `HO=+0.715`, HOLDOUT rank `#4`)
3. `S3_Donch20_GER40_H4`: `ISV=+1.116` (`IS=+1.031`, `VAL=+1.235`, `HO=+0.369`, HOLDOUT rank `#14`)
4. `S1_Cont_USA100_H1`: `ISV=+1.105` (`IS=+1.092`, `VAL=+1.120`, `HO=+0.754`, HOLDOUT rank `#3`)
5. `S3_Donch20_USA100_H1`: `ISV=+1.095` (`IS=+0.979`, `VAL=+1.225`, `HO=+0.803`, HOLDOUT rank `#2`)

### 1.2 Marginal Sharpe Decomposition of `Adaptive_Hybrid_D1_H1` (`1x` Cost)
| Configuration | IS Sh | VALID Sh | HOLDOUT Sh | HOLDOUT CAGR | HOLDOUT Vol | HOLDOUT MaxDD |
|---|---:|---:|---:|---:|---:|---:|
| `FXCapped_LO_Top2_VT10` (raw) | `+1.140` | `+1.512` | **`+1.413`** | `+16.35%` | `11.16%` | `-9.07%` |
| `FXCapped` only (1-sleeve InvVol) | `+1.150` | `+1.437` | **`+1.348`** | `+13.28%` | `9.59%` | `-8.47%` |
| `FXCapped + S3_Donch48_USA100_H1` | `+1.520` | `+1.348` | **`+2.068`** | `+17.51%` | `7.96%` | `-3.71%` |
| `FXCapped + S1_Cont_BTCUSD_H1` | `+1.524` | `+2.132` | **`+1.233`** | `+9.09%` | `7.27%` | `-3.92%` |
| `S3_Donch48 + S1_Cont_BTCUSD` | `+1.334` | `+1.458` | **`+1.569`** | `+12.13%` | `7.48%` | `-2.70%` |
| **`Full Adaptive_Hybrid_D1_H1`** | `+1.713` | `+1.920` | **`+1.911`** | `+12.57%` | `6.30%` | `-2.94%` |

- Adding `S1_Cont_BTCUSD_H1` to `FXCapped_LO_Top2` **reduces** HOLDOUT Sharpe from `+1.413` to **`+1.233`** (`-0.180`).
- Adding `S1_Cont_BTCUSD_H1` to `FXCapped + S3_Donch48` **dilutes** HOLDOUT Sharpe from `+2.068` to **`+1.911`** (`-0.157`).
- **100% of the HOLDOUT Sharpe gain above `FXCapped_LO_Top2` (`1.413 -> 1.911`) comes from the #1 HOLDOUT-snooped sleeve `S3_Donch48_USA100_H1`.**

### 1.3 Replacing H1 Sleeves with Strict `IS+VALID`-Only Top Picks
| Sleeve Selection Rule (`IS+VALID` Only) | IS Sh | VALID Sh | HOLDOUT Sh | HOLDOUT CAGR | HOLDOUT MaxDD |
|---|---:|---:|---:|---:|---:|
| **Original (Post-HOLDOUT)** (`S3_Donch48_USA100_H1` + `S1_Cont_BTCUSD_H1`) | `+1.713` | `+1.920` | **`+1.911`** | `+12.57%` | `-2.94%` |
| **Top 2 `IS+VALID`** (`S2_Trail2.0_BTCUSD_H1` + `S1_Cont_BTCUSD_H1`) | `+1.680` | `+2.686` | **`+1.006`** | `+7.40%` | `-4.16%` |
| **Top 2 `min(IS, VALID)`** (`S1_Cont_BTCUSD_H1` + `S1_Cont_USA100_H1`) | `+1.680` | `+2.135` | **`+1.431`** | `+9.10%` | `-3.46%` |
| **Top 2 Distinct Symbols `IS+VALID`** (`S2_Trail2.0_BTCUSD_H1` + `S3_Donch20_GER40_H4`) | `+1.708` | `+3.065` | **`+1.057`** | `+5.30%` | `-3.31%` |
| **Top 1 S1 + Top 1 S3 `IS+VALID`** (`S1_Cont_BTCUSD_H1` + `S3_Donch20_GER40_H4`) | `+1.668` | `+2.562` | **`+1.109`** | `+5.48%` | `-2.73%` |

Without `S3_Donch48_USA100_H1`, HOLDOUT Sharpe falls from **`+1.911`** to **`+1.006 – +1.431`**. Additionally, in `tools/exp_adaptive_dispersion.py:96-148`, `FXCapped_LO_Top2_VT10` (`max_fx=1`) underperformed `Baseline_LO_Top2_VT10` on `IS+VALID` (`1.313` vs `1.371`) while outperforming on `HOLDOUT` (`1.413` vs `1.209`).

---

## 2. Lookahead & Leakage Audit

Line-by-line inspection of `tools/exp_adaptive_dispersion.py`, `tools/exp_multi_atr_convexity.py`, `tools/exp_cross_sectional.py`, `tools/audit_cross_sectional_deep.py`, and `tools/audit_multi_strategy_portfolio.py`:

- **D1/H1 Bar Boundary & Cross-Asset Alignment (CLEAN / CAUSAL):**
  - `exp_cross_sectional.py:118-138` resamples M1 (`00:00–23:59` server time) to `1D` and takes `close_raw.dropna().index` (`1,272` synchronous days).
  - `audit_cross_sectional_deep.py:72-95` applies `w_tgt[t - 1]` (decided at `close[D_{t-1}]`) to `ret[t]`.
  - `audit_multi_strategy_portfolio.py:504-524` (`align_bar_r_to_daily`) maps H1 bars on `D_t` (`00:00–23:00`) via `np.searchsorted(..., side="left")`, rolling weekend `BTCUSD` bars forward onto Monday `D_t`. Both D1 and H1 returns at `D_t` represent returns realized during `D_t`.
  - `exp_adaptive_dispersion.py:291-301` (`build_invvol_capped_hybrid`) computes sleeve inverse-vol weights from `r_arr[t - vol_win : t]` (strictly `< t`) applied to `r_arr[t]`.
- **Rolling, `.shift()`, & Intra-Bar Execution (CLEAN / CAUSAL):**
  - `exp_multi_atr_convexity.py:109-132`: `donch_hi/lo` use `bars["high/low"].shift(1).rolling(20/48).max/min()`; `atr14/96` are causal; `simulate_trades` (`lines 185-254`) and `simulate_convexity_with_mtm` (`lines 200-289`) enter at `opens[t+1]` and check SL before TP and trailing-stop updates.
  - `exp_adaptive_dispersion.py:171-173`: dispersion quantiles (`ar_quantile=0.85`) are frozen strictly on `splits_d1["IS"]`.
- **Minor Non-Causal Fallback (Low Impact):**
  - `exp_multi_atr_convexity.py:135-137`: zero-spread fallback uses full-sample `pos_spr.median()`. Affects `104 / 43,746` bars in `BTCUSD H1` (`med_all=3924.0` vs `med_is=2424.0`, which is conservative) and `7 / 29,415` bars in `USA100 H1` (`med_all=180.0` vs `med_is=180.0`, zero impact).

---

## 3. Survivorship & Universe Bias

The 11-asset universe (`XAUUSD`, `XAGUSD`, `EURUSD`, `USDJPY`, `GBPJPY`, `GER40`, `USA100`, `USA500`, `USOIL.S`, `BTCUSD`, `ETHUSD`) consists exclusively of active `HFMarketsGlobal-Demo4` CFDs with strong 2022–2026 secular trends. Leave-one-out (LOO) sensitivity at `1x` cost:

| Removed Asset | `FXCapped` IS Sh | `FXCapped` VAL Sh | `FXCapped` HO Sh | `FXCapped` HO MaxDD | `Hybrid` IS Sh | `Hybrid` VAL Sh | `Hybrid` HO Sh | `Hybrid` HO MaxDD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`NONE (Full 11)`** | `+1.140` | `+1.512` | **`+1.413`** | `-9.07%` | `+1.713` | `+1.920` | **`+1.911`** | `-2.94%` |
| `-XAUUSD` | `+1.359` | `+1.232` | `+1.295` | `-8.66%` | `+1.827` | `+1.791` | `+1.797` | `-2.94%` |
| **`-XAGUSD`** | `+1.689` | `+1.657` | **`+0.933`** | `-8.25%` | `+1.941` | `+1.994` | **`+1.632`** | `-2.94%` |
| `-EURUSD` | `+1.370` | `+1.283` | `+1.713` | `-8.03%` | `+1.829` | `+1.813` | `+2.069` | `-2.90%` |
| **`-USDJPY`** | **`+0.180`** | `+1.389` | **`+1.061`** | **`-12.62%`** | **`+1.290`** | `+1.852` | `+1.757` | `-3.93%` |
| `-GBPJPY` | `+1.328` | `+1.446` | `+1.623` | `-8.88%` | `+1.775` | `+1.907` | `+2.021` | `-2.88%` |
| `-GER40` | `+0.939` | `+1.308` | `+1.808` | `-7.82%` | `+1.617` | `+1.805` | `+2.072` | `-3.01%` |
| `-USA100` | `+1.032` | `+1.249` | `+1.410` | `-10.37%` | `+1.688` | `+1.789` | `+1.873` | `-2.91%` |
| `-USA500` | `+1.060` | `+1.358` | `+1.304` | `-9.29%` | `+1.688` | `+1.841` | `+1.847` | `-3.01%` |
| `-USOIL.S` | `+1.125` | `+1.696` | `+1.568` | `-9.52%` | `+1.749` | `+2.022` | `+2.080` | `-2.90%` |
| `-BTCUSD` | `+0.803` | `+1.651` | `+1.473` | `-9.07%` | `+1.556` | `+1.990` | `+1.968` | `-3.07%` |
| `-ETHUSD` | `+1.014` | `+1.518` | `+1.354` | `-9.07%` | `+1.641` | `+1.919` | `+1.933` | `-2.81%` |

- **Severe `USDJPY` Dependency:** Removing `USDJPY` collapses `FXCapped_LO_Top2` IS Sharpe from `+1.140` to **`+0.180`** (`+1.33%` CAGR, `-14.92%` MaxDD) and HOLDOUT Sharpe to **`+1.061`** (`-12.62%` MaxDD).
- **HOLDOUT `XAGUSD` Dependency:** Removing `XAGUSD` drops `FXCapped_LO_Top2` HOLDOUT Sharpe from `+1.413` to **`+0.933`** (`+8.94%` CAGR).

---

## 4. Cost, Commission, Gap & CFD Assumptions

### 4.1 Accounting Bugs & Omissions
1. **D1 Swap Formula Bug (`tools/exp_cross_sectional.py:160-161`):** Computes `swap_long_frac = sp.swap_long * sp.point / close_df[sym]` for all symbols. However, `GER40`, `USA100`, `USA500`, `BTCUSD`, and `ETHUSD` have `contract_size = 1.0` where MT5 swaps are `% p.a.` (as correctly modeled in `exp_multi_atr_convexity.py:151-153`), not points:
   - `BTCUSD` (`swap_long=-8.0`): underestimated by **`1,677.9x`** (`-0.000013%/day` vs `-0.021918%/day`).
   - `ETHUSD` (`-8.0`): **`64.0x`** underestimate; `USA100` (`-5.83`): **`50.2x`**; `GER40` (`-4.18`): **`50.0x`**; `USA500` (`-1.58`): **`14.4x`**.
   - **Impact of Fixing D1 Swap (`1x` cost):** `FXCapped_LO_Top2` drops to IS `+1.031`, VALID `+1.385`, HOLDOUT **`+1.310`**; `Adaptive_Hybrid_D1_H1` drops to IS `+1.660`, VALID `+1.854`, HOLDOUT **`+1.854`**.
2. **H1 `cost_mult` Bug (`tools/audit_multi_strategy_portfolio.py:252,257`):** `simulate_convexity_with_mtm` scales `cost_px` by `cost_mult` but **omits** `cost_mult` on `swap_px`.
3. **Zero Commissions, No Triple-Wednesday Swap, & Uncharged Hybrid Rebalance Turnover:** Neither D1 nor H1 charges broker commissions or 3x Wednesday swaps, and `build_invvol_capped_hybrid` (`exp_adaptive_dispersion.py:291-306`) rebalances sleeve weights daily with zero turnover cost.

### 4.2 Global Cost Multiplier & Extreme-Vol Shock-Bar Slippage Stress
**Global Cost Multiplier (`1.0x` to `3.0x`):**
| Strategy | `1.0x` (IS / VAL / HO) | `1.5x` (IS / VAL / HO) | `2.0x` (IS / VAL / HO) | `3.0x` (IS / VAL / HO) |
|---|---|---|---|---|
| `FXCapped_LO_Top2` | `+1.140 / +1.512 / +1.413` | `+0.947 / +1.335 / +1.289` | `+0.753 / +1.157 / +1.165` | `+0.367 / +0.804 / +0.915` |
| `S3_Donch48_USA100_H1` | `+1.014 / +0.611 / +1.644` | `+0.922 / +0.541 / +1.583` | `+0.829 / +0.470 / +1.523` | `+0.643 / +0.328 / +1.401` |
| `S1_Cont_BTCUSD_H1` | `+1.152 / +1.682 / +0.715` | `+1.122 / +1.601 / +0.521` | `+1.093 / +1.519 / +0.327` | `+1.034 / +1.353 / -0.063` |
| `Adaptive_Hybrid_D1_H1` | `+1.713 / +1.920 / +1.911` | `+1.554 / +1.737 / +1.695` | `+1.394 / +1.552 / +1.476` | `+1.073 / +1.181 / +1.034` |

**Extreme-Vol Shock-Bar Slippage (`|r_1bar| > 2.5 ATR14`, Mode A: signal, entry, or exit bar is a shock bar):**
- Hits **`296 / 296`** trades of `S1_Cont_BTCUSD_H1` (every entry is a `> 2.5 ATR` shock bar) and `105 / 383` trades of `S3_Donch48_USA100_H1`.
- **`S1_Cont_BTCUSD_H1` HOLDOUT Sharpe:** `1x`: `+0.715` → `2x`: `+0.327` → `3x`: **`-0.063`** → `4x`: **`-0.449`** → `5x`: **`-0.828`** (`-8.23%` CAGR).
- **`S3_Donch48_USA100_H1` HOLDOUT Sharpe:** `1x`: `+1.644` → `3x`: `+1.570` → `5x`: `+1.495`.
- **`Adaptive_Hybrid_D1_H1` HOLDOUT Sharpe:** `1x`: `+1.911` → `2x`: `+1.655` → `3x`: **`+1.397`** → `4x`: **`+1.141`** → `5x`: **`+0.890`** (`+5.47%` CAGR).
- *(Under Mode B, stressing only entry/exit bars — `22/296` S1 trades, `49/383` S3 trades — Hybrid HOLDOUT Sharpe moves from `+1.911` to `+1.848` at 3x and `+1.782` at 5x.)*

### 4.3 `BTCUSD` CFD Weekend & Swap Mechanics
`BTCUSD` trades **24/7** in `data/BTCUSD_M1.csv` (`43,746` H1 bars; `28.60%` Sat/Sun; `0` missing weekend hours; `12` gaps `> 1h`, max `23.0h`). Weekend H1 returns roll forward to Monday D1 via `searchsorted(..., side="left")`, and H1 overnight swaps (`-8% p.a.` long, `-4% p.a.` short) are charged per UTC midnight crossed.

---

## 5. Bootstrap, Multiple Testing & Sample-Size Assumptions

### 5.1 Stationary Block Bootstrap Sensitivity (`1,000` paths, `seed=42`, `N=357` HOLDOUT days)
| Strategy | `L=1` 95% CI (`p<=0`) | `L=10` 95% CI (`p<=0`) | `L=20` 95% CI (`p<=0`) | `L=40` 95% CI (`p<=0`) | `p_pair(<=FX)` (`L=1 / 10 / 40`) |
|---|---|---|---|---|---|
| `Adaptive_Hybrid_D1_H1` | `[+0.38, +3.31]` (`0.010`) | `[+0.40, +3.37]` (`0.008`) | `[+0.54, +3.34]` (`0.004`) | `[+0.55, +3.29]` (`0.003`) | `0.277 / 0.222 / 0.146` |
| `FXCapped_LO_Top2` | `[-0.22, +3.16]` (`0.054`) | `[-0.26, +3.23]` (`0.050`) | `[-0.33, +3.11]` (`0.056`) | `[-0.44, +3.09]` (`0.061`) | — |
| `S3_Donch48_USA100_H1` | `[+0.15, +2.95]` (`0.015`) | `[+0.21, +3.00]` (`0.015`) | `[+0.34, +2.81]` (`0.010`) | `[+0.57, +2.70]` (`0.004`) | `0.442 / 0.400 / 0.398` |
| `S1_Cont_BTCUSD_H1` | `[-1.05, +2.13]` (`0.197`) | `[-0.73, +1.86]` (`0.158`) | `[-0.56, +1.67]` (`0.124`) | `[-0.31, +1.58]` (`0.077`) | `0.761 / 0.748 / 0.776` |

`Adaptive_Hybrid_D1_H1` fails to outperform `FXCapped_LO_Top2` with statistical significance (`~22–28%` probability of underperforming `FXCapped` at `L=1..10`, confirmed at `23.4%–26.7%` in a `10,000`-path check).

### 5.2 Deflated Sharpe Ratio (DSR) & Trade-Level Concentration
- **HOLDOUT DSR (`T=357d`, `48` total / `24` H1 configs):**
  - `Adaptive_Hybrid_D1_H1` (`SR=+1.911`, `skew=+1.61`, `ex_kurt=+8.43`): `PSR(0)=0.9933`, **`DSR(N=24)=0.6247`**, **`DSR(N=48)=0.5048`**.
  - `S3_Donch48_USA100_H1` (`SR=+1.644`): `DSR(N=24)=0.4883`, `DSR(N=48)=0.3641`.
  - `S1_Cont_BTCUSD_H1` (`SR=+0.715`, `ex_kurt=+51.00`): `DSR(N=24)=0.1037`, `DSR(N=48)=0.0577`.
- **Trade Counts & Top-N PnL Concentration (`1x` Cost):**
  - **`S1_Cont_BTCUSD_H1` HOLDOUT (`N=69`, `WR=55.1%`, `PF=1.34`, `Tot=+9.79R`, `t=+0.86`, `p=0.3917`):** **Top 1 trade = `+6.89R` (`70.4%`)**, Top 3 = `+13.48R` (`137.7%`), Top 5 = `+17.48R` (`178.6%`). Excluding Top 3: **`Tot=-3.69R`, `PF=0.87`**.
  - **`S3_Donch48_USA100_H1` HOLDOUT (`N=88`, `WR=43.2%`, `PF=1.72`, `Tot=+24.47R`, `t=+1.75`, `p=0.0835`):** Top 1 = `+6.50R` (`26.6%`), Top 3 = `+15.31R` (`62.6%`), **Top 5 = `+22.45R` (`91.7%`)**. In `VALID` (`N=115`, `p=0.4349`), Top 3 = `115.0%` (`ExTop3 PF=0.97`).

---

## 6. Portfolio Correlation, Drawdown Overlap & Concentration

- **Sparsity & Correlations (HOLDOUT `N=357d`):**
  - Zero-return days: `S3` = **`66.4%`**, `S1` = **`78.2%`**, `FXCapped` = `0.0%`.
  - Full HOLDOUT Pearson correlations: `corr(FXCapped, S3) = +0.1005`, `corr(FXCapped, S1) = +0.0076`, `corr(S3, S1) = +0.0222`.
  - **Tail Correlation Spike:** On `FXCapped` worst `10%` days (`n=36`), `corr(FXCapped, S1)` rises to **`+0.1829`** and `corr(S3, S1)` rises to **`+0.2018`**.
- **Drawdown Overlap & Unrecovered Episode:**
  - `P(S3 in DD | FX in DD) = 80.7%` (`247/306d`); `P(S1 in DD | FX in DD) = 81.4%` (`249/306d`).
  - **All 3 sleeves in drawdown simultaneously:** **`216 / 357` days (`60.5%` of HOLDOUT)**.
  - `Adaptive_Hybrid_D1_H1` HOLDOUT `MaxDD = -2.94%` (`2026-09-24` to `2026-11-23`) is **unrecovered** at sample end (`MaxUW=72d`, `%UW=80.7%`), driven `-2.20%` by `FXCapped`, `-0.52%` by `S1_BTCUSD`, and `-0.25%` by `S3_USA100`.
- **Weight & Double-Counting Concentration:**
  - Average InvVol sleeve weights on HOLDOUT: `FXCapped = 0.307`, `S3_USA100 = 0.311`, `S1_BTCUSD = 0.382` (**`69.3%`** in two single-asset H1 sleeves).
  - `FXCapped_LO_Top2` simultaneously holds `USA100` on **`33.3%`** of `S3_USA100` active days and `BTCUSD` on **`5.1%`** of `S1_BTCUSD` active days.

---

## 7. Verdict & Mandatory Guardrails for Track 2 & Track 3

### Verdict
- **`REJECT`** `Adaptive_Hybrid_D1_H1` as currently specified (`FXCapped_LO_Top2` + `S3_Donch48_USA100_H1` + `S1_Cont_BTCUSD_H1`). It fails Track 4 verification on post-HOLDOUT selection bias (100% of lift from a `#14/48` IS+VALID sleeve), extreme-vol slippage fragility (`S1` turns negative at `3x`), D1 swap accounting (`1,678x` `BTCUSD` underestimate), and statistical insignificance (`DSR=0.50`, `70.4%` single-trade dependency).
- **`CONDITIONAL PASS`** for Track 2 (`src/market_behavior_lab/adaptive_signals.py`, `mbl signal --strategy adaptive_hybrid`) and Track 3 paper monitoring **ONLY IF** the architecture is remediated to a D1-first engine with the mandatory guardrails below.

### Mandatory Engineering & Risk Guardrails Before Track 2 / Track 3
1. **Drop `S1_Cont_BTCUSD_H1` (Mandatory):** Do not deploy `S1_Cont_BTCUSD_H1` in `adaptive_signals.py`. It fails `3x` shock-bar slippage (`-0.063` HOLDOUT Sharpe), depends on 1 trade for `70.4%` of HOLDOUT PnL, and dilutes `FXCapped_LO_Top2` (`1.413 -> 1.233`).
2. **Enforce Strict `IS+VALID`-Only Sleeve Governance:** Any H1 sleeve included in `adaptive_hybrid` must be frozen on `IS+VALID` metrics only (zero `HOLDOUT` filtering). Until a causal H1 sleeve passes `IS+VALID` selection + `3x` shock-bar slippage + DSR, default `adaptive_hybrid` to `FXCapped_LO_Top2` core (or cap H1 sleeves at `<= 25–30%` combined weight, never `69.3%`).
3. **Fix Swap & Cost Accounting in Research & Paper Engine:**
   - Apply `% p.a.` swap (`price * (swap_pct / 100.0) / 365.0`) for all `contract_size == 1.0` CFDs (`GER40`, `USA100`, `USA500`, `BTCUSD`, `ETHUSD`), model triple-Wednesday swaps, and deduct hybrid rebalance turnover costs.
   - Apply `cost_mult` to `swap_px` in `simulate_convexity_with_mtm` and use causal IS-only spread medians for zero-spread fallbacks.
4. **Cross-Sleeve Exposure & Double-Counting Guardrail:** In `adaptive_signals.py`, enforce a symbol-level net-weight cap so `FXCapped_LO_Top2` + any H1 sleeve cannot silently stack double exposure in `USA100` (`33.3%` overlap) or `BTCUSD`.
5. **Track 3 Paper Monitoring Gates (`>= 4–8` Weeks Untouched Forward Ledger):**
   - Log modeled spread vs realized execution spread on every `mbl signal` run, flagging `|r_1bar| > 2.5 ATR14` shock bars separately.
   - Log modeled overnight swap vs broker statement swap daily.
   - Monitor `USDJPY` and `XAGUSD` attribution share; halt/review if single-asset PnL concentration exceeds `50%` or drawdown exceeds `1.5x` IS/VALID MaxDD.
