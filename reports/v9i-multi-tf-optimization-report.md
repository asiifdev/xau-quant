# XauMartingale EA v9i — Multi-TF Optimization Report

**Date:** 2026-11-26
**Symbol:** XAUUSD | **Account:** HFMarketsGlobal-Demo4 | **Deposit:** $10,000 | **Leverage:** 1:500
**Period:** 2025-06-01 to 2026-11-25 | **Model:** M1 OHLC
**EA Version:** v9h (optimization), v9i (session liquidity + global risk — pending optimization)

---

## 1. Optimization Results — All Timeframes

| Metric | M1 (best) | M15 (best) | M30 (best) | H1 (best) |
|--------|-----------|------------|------------|-----------|
| **Custom Score** | 27.67 | **59.92** | 27.34 | 197.23 |
| **Profit** | $1,209 | **$7,029** | $11,521 | $1,239 |
| **Profit Factor** | 1.16 | 1.135 | 1.118 | **5.96** |
| **Max DD (equity)** | 5.09% | 9.66% | 20.1% | **1.68%** |
| **Sharpe Ratio** | — | 4.31 | 2.41 | **29.28** |
| **Recovery Factor** | — | 4.46 | 2.86 | **7.16** |
| **Trades** | 2,377 | **2,768** | 2,416 | 31 |
| **Win Rate** | — | 52.1% | **67.7%** | — |
| **Balance Min** | — | $9,731 | $9,830 | ~$9,832 |
| **Status** | ✅ Good | ✅ **Best volume** | ✅ Good | ✅ **Best quality** |

### Analysis:
- **H1 has the highest score (197.23)** — incredible PF (5.96), lowest DD (1.68%), best Sharpe (29.28)
- **BUT only 31 trades in 18 months** — very selective, ~2 trades/month. High quality but low frequency.
- **M15 remains best all-rounder** — good score (59.92) with high trade count (2,768) = reliable statistical significance.
- **H1 is the perfect complement** to M15 — catches only the highest-conviction setups that other TFs miss.

---

## 2. Optimized Parameters by Timeframe

| Parameter | M1 Optimized | M15 Optimized | M30 Optimized | H1 Optimized |
|-----------|-------------|---------------|---------------|--------------|
| RSI Buy | 65 | **60** | 65 | 65 |
| RSI Sell | 35 | **40** | 45 | 40 |
| Stoch Buy | 40 | **60** | 50 | 40 |
| Stoch Sell | 30 | **40** | 40 | 50 |
| MinHTF | 2 | **2** | 1 | **3** |
| MinEntry | 2 | **4** | 3 | **4** |
| SL ATR× | 2.0 | **0.5** | 1.0 | 1.0 |
| TP ATR× | 3.0 | **3.5** | 3.5 | 2.5 |
| Trail ATR× | 0.5 | **0.5** | 0.5 | 0.5 |
| TrailDist ATR× | 0.3 | **0.3** | 0.5 | 0.7 |
| RiskPreset | 7 ($2500) | **7 ($2500)** | 6 ($2000) | 7 ($2500) |
| MaxDailyLoss | 6% | **3%** | 6% | 6% |
| MaxOrders | 1 | **1** | 3 | 1 |
| MinBarsBetween | 2 | **1** | 1 | **3** |

### Key Insights

1. **H1 is the strictest** — MinHTF=3 (all TFs must agree) + MinEntry=4 (all signals required) + MinBarsBetween=3. This explains only 31 trades in 18 months.
2. **H1 has highest PF (5.96)** — wins are ~6× bigger than losses. Ultra-selective = ultra-quality.
3. **M15 tightest SL** — 0.5×ATR (≈$7.50) gives R:R of 7:1. H1 uses 1.0×ATR SL with 2.5×ATR TP (R:R 2.5:1).
4. **H1 widest trail distance (0.7×ATR)** — gives H1 trades room to breathe on higher timeframe.
5. **All TFs prefer single order** — M1, M15, and H1 optimized to MaxOrders=1. Only M30 allows 3.
6. **Conservative lot sizing** — All TFs converged on RiskPreset 7 ($2500 per 0.01 lot step), except M30 at 6.

---

## 3. Multi-TF Deployment Plan

### Magic Number Assignment

| Chart | TF | Magic | Params Source |
|-------|-----|-------|---------------|
| 1 | M1 | 88001 | M1 optimized |
| 2 | M15 | 88015 | M15 optimized |
| 3 | M30 | 88030 | M30 optimized |
| 4 | H1 | 88060 | H1 optimized (PF 5.96, 31 trades) |

### Global Risk Parameters (v9i)

| Parameter | Value | Purpose |
|-----------|-------|---------|
| InpGlobalMaxLoss | 10.0% | Circuit breaker: close ALL positions if equity drops 10% |
| InpGlobalMaxPos | 6 | Max total positions across all 4 TFs |
| InpMagicBase | 88000 | Detects sibling EAs (magic 88000-88099) |

### Safety Chain
```
Per-TF daily loss (3-6%) → prevents one TF from blowing up
Global circuit breaker (10%) → emergency close ALL if total equity drops
Per-TF max orders (1-3) → limits individual TF exposure
Global max positions (6) → caps total market exposure
```

### Expected Characteristics (Multi-TF Combined)

- **Trade frequency:** ~8-12 trades/day across 4 TFs
- **Max simultaneous positions:** 6 (capped globally)
- **Max daily drawdown:** 10% hard limit (circuit breaker)
- **Diversity:** Different TFs catch different market moves
  - M1: quick scalps, tight SL ($7.50), high frequency
  - M15: balanced swing + scalp, tightest R:R (7:1)
  - M30: wider swing trades, highest win rate (67.7%)
  - H1: ultra-selective sniper (PF 5.96, ~2 trades/month, 1.68% DD)

---

## 4. v9h → v9i Changes

### Session Liquidity Features (from Gold Session Liquidity Free indicator)

| Feature | Purpose |
|---------|---------|
| Session Filter | Only trade during London/NY sessions |
| Asian Range | Track Asia session High/Low as liquidity zones |
| Liquidity Sweep | Require closed-bar sweep+reclaim before entry |
| Choppy Filter | Skip ranging markets using efficiency ratio |
| Session Quality | Trade comment shows session quality score |

### Global Risk Management (Multi-TF Safety)

| Feature | Purpose |
|---------|---------|
| Global Daily Loss | Circuit breaker closes ALL sibling positions at 10% DD |
| Global Max Positions | Cap total positions across all TF EAs to 6 |
| Magic Base Detection | Auto-detect sibling EAs by magic range 88000-88099 |

---

## 5. Pending

- [x] H1 optimization — DONE (score 197.23, PF 5.96, 31 trades, DD 1.68%)
- [ ] Compile v9i in MetaEditor
- [ ] Verification backtests with optimized params on each TF (v9i code)
- [ ] Deploy 4 charts with different magic numbers on demo
- [ ] Monitor 1-2 weeks before considering live

---

*Report generated by Claude Code — XauMartingale EA v9i multi-TF optimization session*
