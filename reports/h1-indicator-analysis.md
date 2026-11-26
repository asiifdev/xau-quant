# XauMartingale v9h — Indicator Parameter Analysis per TF

**Purpose:** Identify which indicators matter most per TF from optimization data, to inform per-TF indicator selection in v9i redesign.

---

## 1. Parameter Importance (Variance Ratio)

Higher = more impact on the custom score (PF × √trades / DD).

### H1 (5,619 results)

| Rank | Parameter | Variance Ratio | Impact |
|------|-----------|---------------|--------|
| 1 | **InpRSI_Buy** | 0.4615 | ██████████ Dominant |
| 2 | **InpMinEntry** | 0.3386 | ███████ High |
| 3 | **InpMinHTF** | 0.3237 | ███████ High |
| 4 | InpSL_ATR_Mult | 0.2785 | ██████ High |
| 5 | InpMinBarsBetween | 0.2661 | █████ High |
| 6 | InpRiskPreset | 0.2416 | █████ Medium |
| 7 | InpTrail_ATR_Mult | 0.1262 | ███ Medium |
| 8 | InpMaxOrders | 0.0951 | ██ Low |
| 9 | **InpStoch_Buy** | 0.0872 | ██ Low |
| 10 | **InpStoch_Sell** | 0.0866 | ██ Low |
| 11 | InpTrailDist_ATR | 0.0601 | █ Low |
| 12 | **InpRSI_Sell** | 0.0288 | ▪ Minimal |
| 13 | InpTP_ATR_Mult | 0.0160 | ▪ Minimal |
| 14 | InpMaxDailyLoss | 0.0039 | ▪ Negligible |

### M15 (4,455 results)

| Rank | Parameter | Variance Ratio | Impact |
|------|-----------|---------------|--------|
| 1 | InpMinBarsBetween | 0.3774 | ████████ Dominant |
| 2 | InpMaxOrders | 0.3117 | ██████ High |
| 3 | InpTrailDist_ATR | 0.3075 | ██████ High |
| 4 | InpTrail_ATR_Mult | 0.2939 | ██████ High |
| 5 | **InpMinHTF** | 0.2811 | ██████ High |
| 6 | InpSL_ATR_Mult | 0.2273 | █████ High |
| 7 | InpRiskPreset | 0.2220 | █████ Medium |
| 8 | **InpStoch_Buy** | 0.1556 | ███ Medium |
| 9 | InpTP_ATR_Mult | 0.1357 | ███ Medium |
| 10 | **InpMinEntry** | 0.0696 | █ Low |
| 11 | **InpRSI_Sell** | 0.0539 | █ Low |
| 12 | InpMaxDailyLoss | 0.0506 | █ Low |
| 13 | **InpRSI_Buy** | 0.0443 | ▪ Minimal |
| 14 | **InpStoch_Sell** | 0.0411 | ▪ Minimal |

---

## 2. Top 100 Results — Locked Parameters

Parameters where top 100 results ALL use the same value (100% convergence):

### H1 Top 100

| Parameter | Locked Value | Meaning |
|-----------|-------------|---------|
| InpRSI_Buy | **65** | RSI buy threshold locked |
| InpMinHTF | **3** | All TFs must agree |
| InpMinEntry | **4** | All 4 signals required |
| InpSL_ATR_Mult | **1.0** | SL = 1× ATR |
| InpTrail_ATR_Mult | **0.5** | Trail starts at 0.5× ATR |
| InpTrailDist_ATR | **0.7** | Trail distance 0.7× ATR |
| InpRiskPreset | **7** | $2500 per step |
| InpMaxOrders | **1** | Single order only |
| InpMinBarsBetween | **3** | 3 bars minimum gap |

**Variable in top 100:** RSI_Sell (40/45), Stoch_Buy (50/40), Stoch_Sell (40/50), TP_ATR (2.5-5.0), MaxDailyLoss (3-8)

### M15 Top 100

| Parameter | Locked Value | Meaning |
|-----------|-------------|---------|
| **InpStoch_Buy** | **60** | Stoch buy = 60 (not RSI!) |
| InpMinHTF | **2** | 2 TFs must agree |
| InpSL_ATR_Mult | **0.5** | Tight SL = 0.5× ATR |
| InpTrail_ATR_Mult | **0.5** | Trail starts at 0.5× ATR |
| InpTrailDist_ATR | **0.3** | Tight trail distance |
| InpRiskPreset | **7** | $2500 per step |
| InpMaxOrders | **1** | Single order only |
| InpMinBarsBetween | **1** | Rapid re-entry allowed |

**Variable in top 100:** RSI_Buy (60/55), RSI_Sell (40/35/50/45), Stoch_Sell (40/50/30), MinEntry (4/3), TP_ATR (3.0-5.0), MaxDailyLoss (3-8)

---

## 3. Key Findings — Indicator Differentiation

### H1: RSI is king

- **RSI_Buy** has highest variance ratio (0.46) — dominates the score
- RSI_Buy=65 is in 100% of top 100 results (avg score 92.26 vs 13.91 for value 55)
- Stochastic has LOW impact (variance ratio ~0.09)
- **H1 is fundamentally an RSI strategy** — Stochastic adds almost nothing

### M15: Stochastic matters more than RSI

- **Stoch_Buy** locked at 60 in 100% of top 100 (variance ratio 0.16)
- **RSI_Buy** has lowest indicator variance ratio (0.04) — barely matters!
- M15 is driven by **trade management** (MinBarsBetween, MaxOrders, Trail) more than entry indicators
- **M15 is a trail/management strategy** — entry indicators are secondary, Stochastic slightly more important than RSI

### Both TFs share

- MaxOrders = 1 (single position)
- RiskPreset = 7 ($2500 step)
- Trail_ATR = 0.5
- MaxDailyLoss doesn't matter (negligible variance ratio on both)

### Critical difference

| Aspect | M15 | H1 |
|--------|-----|-----|
| **Primary indicator** | Stochastic (Buy=60) | RSI (Buy=65) |
| **RSI importance** | Minimal (0.04) | Dominant (0.46) |
| **Stoch importance** | Medium (0.16) | Low (0.09) |
| **Entry strictness** | MinEntry=3-4, MinHTF=2 | MinEntry=4, MinHTF=3 |
| **SL tightness** | 0.5× ATR (very tight) | 1.0× ATR (moderate) |
| **Re-entry speed** | MinBars=1 (fast) | MinBars=3 (slow) |
| **What drives score** | Trade management | Entry quality (RSI) |

---

## 4. Recommendation for v9i Multi-TF

Add `InpUseRSI`, `InpUseStoch`, `InpUseCCI`, `InpUseBB` toggles, then deploy:

| TF | Recommended Indicators | Rationale |
|----|----------------------|-----------|
| M15 | **Stochastic + BB** (disable RSI, CCI) | RSI barely matters; Stoch is the key signal; BB adds mean-reversion context for rapid M15 entries |
| H1 | **RSI only** (disable Stoch, CCI, BB) | RSI dominates; Stoch adds noise; ultra-selective entry driven by RSI quality |
| M30 | **(needs analysis — no XML available)** | Likely between M15 and H1 character |

This would create genuinely uncorrelated signals between TFs.

---

*Analysis from v9h optimization XML reports, 2026-11-26*
