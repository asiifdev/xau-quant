# Exogenous Macro & Derivatives Lab (`lab_exogenous`)

Strict chronological splits (`IS` 60% / `VALID` 20% / `HOLDOUT` 20%), zero lookahead.

## 1. Data Ingestion Summary (`data/exogenous/`)
- **BTCUSDT Funding Rate**: 471 aligned 8h observations (2026-06-23 00:00 .. 2026-11-26 16:00 UTC)
- **BTCUSDT OI & Taker Ratio (1h)**: 475 aligned 1h observations (2026-11-07 02:00 .. 2026-11-26 20:00 UTC)
- **ETHUSDT Funding Rate**: 471 aligned 8h observations (2026-06-23 00:00 .. 2026-11-26 16:00 UTC)
- **ETHUSDT OI & Taker Ratio (1h)**: 475 aligned 1h observations (2026-11-07 02:00 .. 2026-11-26 20:00 UTC)
- **XAUUSD D1 Aligned**: 1269 trading days (2021-12-27 .. 2026-11-24), median spread = 1.10 bps + 1.0 bps slippage = 2.10 bps RT
- **H1_LondonOpen(09h)**: 1269 session bars, median spread+slip = 2.10 bps RT
- **H1_NYOpen(15h)**: 1269 session bars, median spread+slip = 2.04 bps RT

---

## 2. Test 3A — Crypto Derivatives Positioning (`BTCUSDT` / `ETHUSDT`)
- Costs: Maker `4.0 bps` RT (`0.02%`/side), Taker `8.0 bps` RT (`0.04%`/side).

| Symbol | Signal | Horizon | Split | N_obs | N_trades | Hit(Maker)% | Gross(bps) | Net_Maker(bps) | Net_Taker(bps) | t(Maker) | p(Maker) | p(Taker) |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | FundingZ_Contra(|z|>1.5) | 1h | IS | 282 | 40 | 37.5% | -6.15 | -10.15 | -14.15 | -2.11 | 0.0414 | 0.0055 |
| BTCUSDT | FundingZ_Contra(|z|>1.5) | 1h | VALID | 94 | 23 | 34.8% | -5.81 | -9.81 | -13.81 | -1.30 | 0.2062 | 0.0803 |
| BTCUSDT | FundingZ_Contra(|z|>1.5) | 1h | HOLDOUT | 95 | 17 | 52.9% | +0.09 | -3.91 | -7.91 | -0.48 | 0.6343 | 0.3411 |
| BTCUSDT | FundingZ_Mom(|z|>1.5) | 1h | IS | 282 | 40 | 45.0% | +6.15 | +2.15 | -1.85 | +0.45 | 0.6574 | 0.7031 |
| BTCUSDT | FundingZ_Mom(|z|>1.5) | 1h | VALID | 94 | 23 | 34.8% | +5.81 | +1.81 | -2.19 | +0.24 | 0.8122 | 0.7741 |
| BTCUSDT | FundingZ_Mom(|z|>1.5) | 1h | HOLDOUT | 95 | 17 | 41.2% | -0.09 | -4.09 | -8.09 | -0.51 | 0.6187 | 0.3304 |
| BTCUSDT | FundingZ_Contra(|z|>1.5) | 4h | IS | 282 | 40 | 32.5% | -9.34 | -13.34 | -17.34 | -1.42 | 0.1625 | 0.0718 |
| BTCUSDT | FundingZ_Contra(|z|>1.5) | 4h | VALID | 94 | 23 | 39.1% | -4.11 | -8.11 | -12.11 | -0.49 | 0.6280 | 0.4708 |
| BTCUSDT | FundingZ_Contra(|z|>1.5) | 4h | HOLDOUT | 95 | 17 | 58.8% | +4.49 | +0.49 | -3.51 | +0.01 | 0.9897 | 0.9253 |
| BTCUSDT | FundingZ_Mom(|z|>1.5) | 4h | IS | 282 | 40 | 62.5% | +9.34 | +5.34 | +1.34 | +0.57 | 0.5718 | 0.8867 |
| BTCUSDT | FundingZ_Mom(|z|>1.5) | 4h | VALID | 94 | 23 | 52.2% | +4.11 | +0.11 | -3.89 | +0.01 | 0.9947 | 0.8159 |
| BTCUSDT | FundingZ_Mom(|z|>1.5) | 4h | HOLDOUT | 95 | 17 | 41.2% | -4.49 | -8.49 | -12.49 | -0.23 | 0.8210 | 0.7394 |
| BTCUSDT | FundingZ_Contra(|z|>1.5) | 8h | IS | 282 | 40 | 37.5% | -22.10 | -26.10 | -30.10 | -1.79 | 0.0812 | 0.0456 |
| BTCUSDT | FundingZ_Contra(|z|>1.5) | 8h | VALID | 94 | 23 | 60.9% | +3.04 | -0.96 | -4.96 | -0.05 | 0.9633 | 0.8117 |
| BTCUSDT | FundingZ_Contra(|z|>1.5) | 8h | HOLDOUT | 94 | 17 | 35.3% | -16.80 | -20.80 | -24.80 | -0.51 | 0.6189 | 0.5538 |
| BTCUSDT | FundingZ_Mom(|z|>1.5) | 8h | IS | 282 | 40 | 55.0% | +22.10 | +18.10 | +14.10 | +1.24 | 0.2218 | 0.3395 |
| BTCUSDT | FundingZ_Mom(|z|>1.5) | 8h | VALID | 94 | 23 | 39.1% | -3.04 | -7.04 | -11.04 | -0.34 | 0.7352 | 0.5966 |
| BTCUSDT | FundingZ_Mom(|z|>1.5) | 8h | HOLDOUT | 94 | 17 | 52.9% | +16.80 | +12.80 | +8.80 | +0.31 | 0.7590 | 0.8328 |
| BTCUSDT | OI_Surge_Mom(oi_z>1.5) | 1h | IS | 285 | 20 | 45.0% | -9.05 | -13.05 | -17.05 | -0.78 | 0.4445 | 0.3204 |
| BTCUSDT | OI_Surge_Mom(oi_z>1.5) | 1h | VALID | 95 | 5 | 40.0% | +10.94 | +6.94 | +2.94 | +0.25 | 0.8177 | 0.9219 |
| BTCUSDT | OI_Surge_Mom(oi_z>1.5) | 1h | HOLDOUT | 95 | 9 | 22.2% | -35.58 | -39.58 | -43.58 | -2.42 | 0.0417 | 0.0285 |
| BTCUSDT | TakerZ_Mom(|z|>1.5) | 1h | IS | 285 | 32 | 40.6% | +1.63 | -2.37 | -6.37 | -0.49 | 0.6252 | 0.1944 |
| BTCUSDT | TakerZ_Mom(|z|>1.5) | 1h | VALID | 95 | 16 | 50.0% | +41.49 | +37.49 | +33.49 | +1.43 | 0.1738 | 0.2215 |
| BTCUSDT | TakerZ_Mom(|z|>1.5) | 1h | HOLDOUT | 95 | 10 | 40.0% | -32.95 | -36.95 | -40.95 | -2.00 | 0.0768 | 0.0541 |
| BTCUSDT | TakerZ_Contra(|z|>1.5) | 1h | IS | 285 | 32 | 40.6% | -1.63 | -5.63 | -9.63 | -1.17 | 0.2498 | 0.0537 |
| BTCUSDT | TakerZ_Contra(|z|>1.5) | 1h | VALID | 95 | 16 | 31.2% | -41.49 | -45.49 | -49.49 | -1.73 | 0.1037 | 0.0789 |
| BTCUSDT | TakerZ_Contra(|z|>1.5) | 1h | HOLDOUT | 95 | 10 | 50.0% | +32.95 | +28.95 | +24.95 | +1.57 | 0.1519 | 0.2103 |
| BTCUSDT | OI_Surge_Mom(oi_z>1.5) | 4h | IS | 285 | 20 | 35.0% | -27.17 | -31.17 | -35.17 | -1.35 | 0.1915 | 0.1429 |
| BTCUSDT | OI_Surge_Mom(oi_z>1.5) | 4h | VALID | 95 | 5 | 40.0% | +42.91 | +38.91 | +34.91 | +0.50 | 0.6434 | 0.6770 |
| BTCUSDT | OI_Surge_Mom(oi_z>1.5) | 4h | HOLDOUT | 92 | 9 | 33.3% | -61.41 | -65.41 | -69.41 | -1.25 | 0.2450 | 0.2197 |
| BTCUSDT | TakerZ_Mom(|z|>1.5) | 4h | IS | 285 | 32 | 43.8% | -3.15 | -7.15 | -11.15 | -0.50 | 0.6175 | 0.4374 |
| BTCUSDT | TakerZ_Mom(|z|>1.5) | 4h | VALID | 95 | 16 | 68.8% | +59.59 | +55.59 | +51.59 | +2.38 | 0.0311 | 0.0432 |
| BTCUSDT | TakerZ_Mom(|z|>1.5) | 4h | HOLDOUT | 92 | 9 | 44.4% | -60.20 | -64.20 | -68.20 | -1.63 | 0.1412 | 0.1211 |
| BTCUSDT | TakerZ_Contra(|z|>1.5) | 4h | IS | 285 | 32 | 43.8% | +3.15 | -0.85 | -4.85 | -0.06 | 0.9524 | 0.7343 |
| BTCUSDT | TakerZ_Contra(|z|>1.5) | 4h | VALID | 95 | 16 | 31.2% | -59.59 | -63.59 | -67.59 | -2.72 | 0.0158 | 0.0112 |
| BTCUSDT | TakerZ_Contra(|z|>1.5) | 4h | HOLDOUT | 92 | 9 | 55.6% | +60.20 | +56.20 | +52.20 | +1.43 | 0.1909 | 0.2210 |
| BTCUSDT | OI_Surge_Mom(oi_z>1.5) | 8h | IS | 285 | 20 | 40.0% | -23.68 | -27.68 | -31.68 | -0.78 | 0.4434 | 0.3815 |
| BTCUSDT | OI_Surge_Mom(oi_z>1.5) | 8h | VALID | 95 | 5 | 80.0% | +101.25 | +97.25 | +93.25 | +1.47 | 0.2154 | 0.2313 |
| BTCUSDT | OI_Surge_Mom(oi_z>1.5) | 8h | HOLDOUT | 88 | 8 | 37.5% | -85.40 | -89.40 | -93.40 | -1.16 | 0.2833 | 0.2641 |
| BTCUSDT | TakerZ_Mom(|z|>1.5) | 8h | IS | 285 | 32 | 34.4% | -27.90 | -31.90 | -35.90 | -2.04 | 0.0502 | 0.0288 |
| BTCUSDT | TakerZ_Mom(|z|>1.5) | 8h | VALID | 95 | 16 | 75.0% | +68.24 | +64.24 | +60.24 | +1.21 | 0.2459 | 0.2753 |
| BTCUSDT | TakerZ_Mom(|z|>1.5) | 8h | HOLDOUT | 88 | 9 | 44.4% | -69.23 | -73.23 | -77.23 | -1.56 | 0.1567 | 0.1379 |
| BTCUSDT | TakerZ_Contra(|z|>1.5) | 8h | IS | 285 | 32 | 62.5% | +27.90 | +23.90 | +19.90 | +1.53 | 0.1370 | 0.2131 |
| BTCUSDT | TakerZ_Contra(|z|>1.5) | 8h | VALID | 95 | 16 | 25.0% | -68.24 | -72.24 | -76.24 | -1.36 | 0.1946 | 0.1724 |
| BTCUSDT | TakerZ_Contra(|z|>1.5) | 8h | HOLDOUT | 88 | 9 | 55.6% | +69.23 | +65.23 | +61.23 | +1.39 | 0.2014 | 0.2276 |
| ETHUSDT | FundingZ_Contra(|z|>1.5) | 1h | IS | 282 | 45 | 51.1% | +12.76 | +8.76 | +4.76 | +1.13 | 0.2637 | 0.5416 |
| ETHUSDT | FundingZ_Contra(|z|>1.5) | 1h | VALID | 94 | 7 | 42.9% | -18.90 | -22.90 | -26.90 | -1.81 | 0.1204 | 0.0777 |
| ETHUSDT | FundingZ_Contra(|z|>1.5) | 1h | HOLDOUT | 95 | 11 | 36.4% | -16.29 | -20.29 | -24.29 | -1.38 | 0.1964 | 0.1285 |
| ETHUSDT | FundingZ_Mom(|z|>1.5) | 1h | IS | 282 | 45 | 37.8% | -12.76 | -16.76 | -20.76 | -2.17 | 0.0358 | 0.0102 |
| ETHUSDT | FundingZ_Mom(|z|>1.5) | 1h | VALID | 94 | 7 | 57.1% | +18.90 | +14.90 | +10.90 | +1.18 | 0.2836 | 0.4221 |
| ETHUSDT | FundingZ_Mom(|z|>1.5) | 1h | HOLDOUT | 95 | 11 | 54.5% | +16.29 | +12.29 | +8.29 | +0.84 | 0.4213 | 0.5841 |
| ETHUSDT | FundingZ_Contra(|z|>1.5) | 4h | IS | 282 | 45 | 46.7% | -7.21 | -11.21 | -15.21 | -0.63 | 0.5334 | 0.3989 |
| ETHUSDT | FundingZ_Contra(|z|>1.5) | 4h | VALID | 94 | 7 | 57.1% | +1.39 | -2.61 | -6.61 | -0.08 | 0.9397 | 0.8484 |
| ETHUSDT | FundingZ_Contra(|z|>1.5) | 4h | HOLDOUT | 95 | 11 | 63.6% | +26.59 | +22.59 | +18.59 | +0.41 | 0.6910 | 0.7432 |
| ETHUSDT | FundingZ_Mom(|z|>1.5) | 4h | IS | 282 | 45 | 48.9% | +7.21 | +3.21 | -0.79 | +0.18 | 0.8582 | 0.9648 |
| ETHUSDT | FundingZ_Mom(|z|>1.5) | 4h | VALID | 94 | 7 | 28.6% | -1.39 | -5.39 | -9.39 | -0.16 | 0.8761 | 0.7864 |
| ETHUSDT | FundingZ_Mom(|z|>1.5) | 4h | HOLDOUT | 95 | 11 | 27.3% | -26.59 | -30.59 | -34.59 | -0.55 | 0.5917 | 0.5450 |
| ETHUSDT | FundingZ_Contra(|z|>1.5) | 8h | IS | 282 | 45 | 46.7% | -44.49 | -48.49 | -52.49 | -1.66 | 0.1036 | 0.0788 |
| ETHUSDT | FundingZ_Contra(|z|>1.5) | 8h | VALID | 94 | 7 | 42.9% | +8.02 | +4.02 | +0.02 | +0.09 | 0.9345 | 0.9996 |
| ETHUSDT | FundingZ_Contra(|z|>1.5) | 8h | HOLDOUT | 94 | 11 | 72.7% | +50.65 | +46.65 | +42.65 | +1.22 | 0.2508 | 0.2911 |
| ETHUSDT | FundingZ_Mom(|z|>1.5) | 8h | IS | 282 | 45 | 48.9% | +44.49 | +40.49 | +36.49 | +1.39 | 0.1721 | 0.2176 |
| ETHUSDT | FundingZ_Mom(|z|>1.5) | 8h | VALID | 94 | 7 | 57.1% | -8.02 | -12.02 | -16.02 | -0.26 | 0.8066 | 0.7447 |
| ETHUSDT | FundingZ_Mom(|z|>1.5) | 8h | HOLDOUT | 94 | 11 | 27.3% | -50.65 | -54.65 | -58.65 | -1.43 | 0.1837 | 0.1564 |
| ETHUSDT | OI_Surge_Mom(oi_z>1.5) | 1h | IS | 285 | 12 | 50.0% | -36.83 | -40.83 | -44.83 | -1.69 | 0.1198 | 0.0911 |
| ETHUSDT | OI_Surge_Mom(oi_z>1.5) | 1h | VALID | 95 | 3 | 33.3% | -20.78 | -24.78 | -28.78 | -1.56 | 0.2593 | 0.2118 |
| ETHUSDT | OI_Surge_Mom(oi_z>1.5) | 1h | HOLDOUT | 95 | 2 | 0.0% | +0.00 | +0.00 | +0.00 | +0.00 | 1.0000 | 1.0000 |
| ETHUSDT | TakerZ_Mom(|z|>1.5) | 1h | IS | 285 | 30 | 40.0% | -10.69 | -14.69 | -18.69 | -1.90 | 0.0675 | 0.0222 |
| ETHUSDT | TakerZ_Mom(|z|>1.5) | 1h | VALID | 95 | 25 | 36.0% | +3.83 | -0.17 | -4.17 | -0.01 | 0.9892 | 0.7439 |
| ETHUSDT | TakerZ_Mom(|z|>1.5) | 1h | HOLDOUT | 95 | 8 | 25.0% | -28.35 | -32.35 | -36.35 | -1.38 | 0.2115 | 0.1662 |
| ETHUSDT | TakerZ_Contra(|z|>1.5) | 1h | IS | 285 | 30 | 53.3% | +10.69 | +6.69 | +2.69 | +0.87 | 0.3941 | 0.7305 |
| ETHUSDT | TakerZ_Contra(|z|>1.5) | 1h | VALID | 95 | 25 | 52.0% | -3.83 | -7.83 | -11.83 | -0.62 | 0.5413 | 0.3583 |
| ETHUSDT | TakerZ_Contra(|z|>1.5) | 1h | HOLDOUT | 95 | 8 | 62.5% | +28.35 | +24.35 | +20.35 | +1.04 | 0.3350 | 0.4157 |
| ETHUSDT | OI_Surge_Mom(oi_z>1.5) | 4h | IS | 285 | 12 | 33.3% | -33.26 | -37.26 | -41.26 | -0.99 | 0.3417 | 0.2947 |
| ETHUSDT | OI_Surge_Mom(oi_z>1.5) | 4h | VALID | 95 | 3 | 33.3% | -1.09 | -5.09 | -9.09 | -0.34 | 0.7651 | 0.6039 |
| ETHUSDT | OI_Surge_Mom(oi_z>1.5) | 4h | HOLDOUT | 92 | 2 | 0.0% | +0.00 | +0.00 | +0.00 | +0.00 | 1.0000 | 1.0000 |
| ETHUSDT | TakerZ_Mom(|z|>1.5) | 4h | IS | 285 | 30 | 46.7% | +14.17 | +10.17 | +6.17 | +0.45 | 0.6544 | 0.7858 |
| ETHUSDT | TakerZ_Mom(|z|>1.5) | 4h | VALID | 95 | 25 | 52.0% | +56.75 | +52.75 | +48.75 | +1.35 | 0.1884 | 0.2229 |
| ETHUSDT | TakerZ_Mom(|z|>1.5) | 4h | HOLDOUT | 92 | 7 | 28.6% | -78.49 | -82.49 | -86.49 | -1.48 | 0.1902 | 0.1725 |
| ETHUSDT | TakerZ_Contra(|z|>1.5) | 4h | IS | 285 | 30 | 43.3% | -14.17 | -18.17 | -22.17 | -0.81 | 0.4255 | 0.3322 |
| ETHUSDT | TakerZ_Contra(|z|>1.5) | 4h | VALID | 95 | 25 | 40.0% | -56.75 | -60.75 | -64.75 | -1.56 | 0.1321 | 0.1096 |
| ETHUSDT | TakerZ_Contra(|z|>1.5) | 4h | HOLDOUT | 92 | 7 | 71.4% | +78.49 | +74.49 | +70.49 | +1.33 | 0.2308 | 0.2539 |
| ETHUSDT | OI_Surge_Mom(oi_z>1.5) | 8h | IS | 285 | 12 | 41.7% | -14.62 | -18.62 | -22.62 | -0.33 | 0.7487 | 0.6975 |
| ETHUSDT | OI_Surge_Mom(oi_z>1.5) | 8h | VALID | 95 | 3 | 33.3% | +34.62 | +30.62 | +26.62 | +0.56 | 0.6313 | 0.6740 |
| ETHUSDT | OI_Surge_Mom(oi_z>1.5) | 8h | HOLDOUT | 88 | 2 | 0.0% | +0.00 | +0.00 | +0.00 | +0.00 | 1.0000 | 1.0000 |
| ETHUSDT | TakerZ_Mom(|z|>1.5) | 8h | IS | 285 | 30 | 53.3% | -6.65 | -10.65 | -14.65 | -0.40 | 0.6929 | 0.5875 |
| ETHUSDT | TakerZ_Mom(|z|>1.5) | 8h | VALID | 95 | 25 | 60.0% | +61.96 | +57.96 | +53.96 | +1.11 | 0.2784 | 0.3121 |
| ETHUSDT | TakerZ_Mom(|z|>1.5) | 8h | HOLDOUT | 88 | 7 | 0.0% | -101.73 | -105.73 | -109.73 | -1.61 | 0.1580 | 0.1453 |
| ETHUSDT | TakerZ_Contra(|z|>1.5) | 8h | IS | 285 | 30 | 33.3% | +6.65 | +2.65 | -1.35 | +0.10 | 0.9216 | 0.9601 |
| ETHUSDT | TakerZ_Contra(|z|>1.5) | 8h | VALID | 95 | 25 | 36.0% | -61.96 | -65.96 | -69.96 | -1.26 | 0.2190 | 0.1932 |
| ETHUSDT | TakerZ_Contra(|z|>1.5) | 8h | HOLDOUT | 88 | 7 | 85.7% | +101.73 | +97.73 | +93.73 | +1.49 | 0.1867 | 0.2028 |

---

## 3. Test 3B — Macro State Conditioning on `XAUUSD` (`DXY`, `US10Y`, `VIX`, `GC=F`)
- Costs: Actual bar median spread + `1.0 bps` RT slippage.
- Causality: All macro closes (`t-1`) strictly precede `XAUUSD` trading day `t`.

| Timeframe | Signal | Split | N_obs | N_trades | Hit(Net)% | Gross(bps) | Net(bps) | t-stat | p-val | Sharpe/tr | CumNet(%) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| D1 (O->C) | DXY_Inverse(|z|>1.0) | IS | 761 | 247 | 47.4% | -10.29 | -12.51 | -2.08 | 0.0388 | -0.132 | -30.91% |
| D1 (O->C) | DXY_Inverse(|z|>1.0) | VALID | 254 | 60 | 41.7% | -15.19 | -17.17 | -1.21 | 0.2300 | -0.157 | -10.30% |
| D1 (O->C) | DXY_Inverse(|z|>1.0) | HOLDOUT | 254 | 72 | 54.2% | +21.08 | +19.30 | +0.93 | 0.3560 | +0.109 | +13.90% |
| D1 (O->C) | US10Y_Inverse(|z|>1.0) | IS | 761 | 235 | 41.3% | -12.23 | -14.47 | -2.39 | 0.0178 | -0.156 | -34.00% |
| D1 (O->C) | US10Y_Inverse(|z|>1.0) | VALID | 254 | 64 | 39.1% | -21.76 | -23.75 | -1.60 | 0.1136 | -0.201 | -15.20% |
| D1 (O->C) | US10Y_Inverse(|z|>1.0) | HOLDOUT | 254 | 77 | 50.6% | +1.73 | -0.05 | -0.00 | 0.9979 | -0.000 | -0.04% |
| D1 (O->C) | VIX_SafeHaven(|z|>1.0) | IS | 761 | 194 | 49.0% | +2.56 | +0.33 | +0.05 | 0.9630 | +0.003 | +0.64% |
| D1 (O->C) | VIX_SafeHaven(|z|>1.0) | VALID | 254 | 48 | 50.0% | +4.16 | +2.18 | +0.09 | 0.9271 | +0.013 | +1.05% |
| D1 (O->C) | VIX_SafeHaven(|z|>1.0) | HOLDOUT | 254 | 62 | 48.4% | -8.30 | -10.09 | -0.47 | 0.6373 | -0.060 | -6.25% |
| D1 (O->C) | GCF_Basis_Conv(|z|>1.5) | IS | 761 | 101 | 38.6% | -13.34 | -15.55 | -1.57 | 0.1205 | -0.156 | -15.71% |
| D1 (O->C) | GCF_Basis_Conv(|z|>1.5) | VALID | 254 | 44 | 50.0% | -19.78 | -21.72 | -1.00 | 0.3232 | -0.151 | -9.56% |
| D1 (O->C) | GCF_Basis_Conv(|z|>1.5) | HOLDOUT | 254 | 22 | 63.6% | +72.60 | +70.81 | +1.13 | 0.2728 | +0.240 | +15.58% |
| D1 (O->C) | Macro_DXY+10Y_Comp(|z|>0.5) | IS | 761 | 220 | 46.8% | -4.62 | -6.85 | -1.12 | 0.2658 | -0.075 | -15.08% |
| D1 (O->C) | Macro_DXY+10Y_Comp(|z|>0.5) | VALID | 254 | 75 | 40.0% | -12.05 | -14.00 | -1.19 | 0.2378 | -0.137 | -10.50% |
| D1 (O->C) | Macro_DXY+10Y_Comp(|z|>0.5) | HOLDOUT | 254 | 75 | 46.7% | -11.10 | -12.89 | -0.73 | 0.4663 | -0.085 | -9.67% |
| H1_LondonOpen(09h) | DXY_Inverse(|z|>1.0) | IS | 761 | 247 | 48.2% | +0.30 | -1.95 | -1.70 | 0.0912 | -0.108 | -4.81% |
| H1_LondonOpen(09h) | DXY_Inverse(|z|>1.0) | VALID | 254 | 60 | 41.7% | +1.62 | -0.31 | -0.13 | 0.8935 | -0.017 | -0.18% |
| H1_LondonOpen(09h) | DXY_Inverse(|z|>1.0) | HOLDOUT | 254 | 72 | 56.9% | +2.17 | +0.39 | +0.09 | 0.9266 | +0.011 | +0.28% |
| H1_LondonOpen(09h) | Macro_DXY+10Y_Comp(|z|>0.5) | IS | 761 | 220 | 47.3% | +0.90 | -1.35 | -1.15 | 0.2506 | -0.078 | -2.96% |
| H1_LondonOpen(09h) | Macro_DXY+10Y_Comp(|z|>0.5) | VALID | 254 | 75 | 46.7% | +1.78 | -0.11 | -0.05 | 0.9581 | -0.006 | -0.08% |
| H1_LondonOpen(09h) | Macro_DXY+10Y_Comp(|z|>0.5) | HOLDOUT | 254 | 75 | 48.0% | +0.72 | -1.07 | -0.33 | 0.7418 | -0.038 | -0.80% |
| H1_LondonOpen(09h) | GCF_Basis_Conv(|z|>1.5) | IS | 761 | 101 | 46.5% | -0.09 | -2.33 | -1.22 | 0.2252 | -0.121 | -2.35% |
| H1_LondonOpen(09h) | GCF_Basis_Conv(|z|>1.5) | VALID | 254 | 44 | 50.0% | -4.09 | -5.99 | -1.70 | 0.0963 | -0.256 | -2.64% |
| H1_LondonOpen(09h) | GCF_Basis_Conv(|z|>1.5) | HOLDOUT | 254 | 22 | 40.9% | -13.37 | -15.17 | -1.52 | 0.1423 | -0.325 | -3.34% |
| H1_NYOpen(15h) | DXY_Inverse(|z|>1.0) | IS | 761 | 247 | 48.6% | -2.02 | -4.17 | -1.80 | 0.0726 | -0.115 | -10.29% |
| H1_NYOpen(15h) | DXY_Inverse(|z|>1.0) | VALID | 254 | 60 | 43.3% | -5.04 | -7.00 | -1.48 | 0.1437 | -0.191 | -4.20% |
| H1_NYOpen(15h) | DXY_Inverse(|z|>1.0) | HOLDOUT | 254 | 72 | 44.4% | -3.89 | -5.67 | -0.81 | 0.4213 | -0.095 | -4.08% |
| H1_NYOpen(15h) | Macro_DXY+10Y_Comp(|z|>0.5) | IS | 761 | 220 | 52.3% | +1.91 | -0.25 | -0.12 | 0.9061 | -0.008 | -0.56% |
| H1_NYOpen(15h) | Macro_DXY+10Y_Comp(|z|>0.5) | VALID | 254 | 75 | 49.3% | +0.36 | -1.58 | -0.48 | 0.6327 | -0.055 | -1.19% |
| H1_NYOpen(15h) | Macro_DXY+10Y_Comp(|z|>0.5) | HOLDOUT | 254 | 75 | 48.0% | -5.00 | -6.78 | -1.14 | 0.2589 | -0.131 | -5.09% |
| H1_NYOpen(15h) | GCF_Basis_Conv(|z|>1.5) | IS | 761 | 101 | 36.6% | -8.01 | -10.18 | -2.69 | 0.0084 | -0.268 | -10.28% |
| H1_NYOpen(15h) | GCF_Basis_Conv(|z|>1.5) | VALID | 254 | 44 | 45.5% | -6.06 | -7.99 | -1.61 | 0.1142 | -0.243 | -3.52% |
| H1_NYOpen(15h) | GCF_Basis_Conv(|z|>1.5) | HOLDOUT | 254 | 22 | 59.1% | +24.90 | +23.10 | +1.67 | 0.1096 | +0.356 | +5.08% |

---

## 4. OOS Gate Summary (VALID > 0 & HOLDOUT > 0 & p < 0.05)
- **0** signals passed both VALID > 0 and HOLDOUT > 0 with p < 0.05 net of costs.
