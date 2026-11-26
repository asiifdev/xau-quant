# Sub-Hour Symbolic Transfer Entropy (M5 & M1) & Conditional OOS Audit

- **Symbols (10, 90 directed pairs):** XAUUSD, XAGUSD, EURUSD, USDJPY, GBPJPY, GER40, USA100, USA500, BTCUSD, ETHUSD
- **Splits:** IS `< 2024-01-01` | VALID `2024-01-01..2025-06-30` | HOLDOUT `>= 2025-07-01`
- **Continuity:** Strictly continuous bars (`t-2, t-1, t` consecutive on both leader and target; `t..t+2` consecutive for 3-bar hold).
- **Discretization:** 3-state symbolic returns (`Down(0), Flat(1), Up(2)`) using strictly IS terciles.
- **Permutation Test:** 5000 exact hypergeometric permutations on IS; Bonferroni `alpha = 0.05 / 90 = 0.000556`.
- **Cost Model:** Actual bar entry spread (`spread[t] * point`) + 15% slippage, normalized by `ATR14[t-1]`.
- **Runtime:** 20.8s

## M5: Symbolic Transfer Entropy (Top 20 of 90 Directed Pairs on IS)

Bonferroni-significant pairs (`p < 0.000556`): **90 / 90**

| Rank | Leader -> Target | N (IS) | TE (bits) | TE (mbits) | Perm p-val | Bonf Sig |
|---:|---|---:|---:|---:|---:|:---:|
| 1 | USA100 -> USA500 | 146,429 | 0.007025 | 7.0249 | 0.000200 | YES |
| 2 | USA500 -> USA100 | 146,429 | 0.006689 | 6.6890 | 0.000200 | YES |
| 3 | BTCUSD -> ETHUSD | 219,856 | 0.005763 | 5.7625 | 0.000200 | YES |
| 4 | XAGUSD -> EURUSD | 146,431 | 0.005568 | 5.5675 | 0.000200 | YES |
| 5 | USDJPY -> GBPJPY | 155,723 | 0.005552 | 5.5523 | 0.000200 | YES |
| 6 | ETHUSD -> BTCUSD | 219,856 | 0.005278 | 5.2783 | 0.000200 | YES |
| 7 | USA500 -> EURUSD | 146,483 | 0.005214 | 5.2142 | 0.000200 | YES |
| 8 | EURUSD -> USA500 | 146,483 | 0.005213 | 5.2130 | 0.000200 | YES |
| 9 | USA100 -> EURUSD | 146,598 | 0.005185 | 5.1846 | 0.000200 | YES |
| 10 | EURUSD -> XAGUSD | 146,431 | 0.005053 | 5.0527 | 0.000200 | YES |
| 11 | EURUSD -> USA100 | 146,598 | 0.004779 | 4.7785 | 0.000200 | YES |
| 12 | EURUSD -> GBPJPY | 155,776 | 0.004777 | 4.7771 | 0.000200 | YES |
| 13 | EURUSD -> XAUUSD | 146,464 | 0.004679 | 4.6791 | 0.000200 | YES |
| 14 | USA100 -> XAGUSD | 146,044 | 0.004567 | 4.5671 | 0.000200 | YES |
| 15 | USA100 -> XAUUSD | 146,086 | 0.004538 | 4.5382 | 0.000200 | YES |
| 16 | XAGUSD -> XAUUSD | 146,417 | 0.004523 | 4.5229 | 0.000200 | YES |
| 17 | XAUUSD -> XAGUSD | 146,417 | 0.004424 | 4.4241 | 0.000200 | YES |
| 18 | GBPJPY -> EURUSD | 155,776 | 0.004390 | 4.3905 | 0.000200 | YES |
| 19 | USA500 -> XAUUSD | 145,983 | 0.004242 | 4.2419 | 0.000200 | YES |
| 20 | XAGUSD -> USA100 | 146,044 | 0.004165 | 4.1653 | 0.000200 | YES |

### M5 Top 12 Conditional Rules — 1-Bar Hold (Net of Actual Spread + 15% Slippage)

| Rank | Pair | IS Rule | Split | N | Net expR | WR (%) | PF | t-stat | p-val |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|
| 1 | USA100->USA500 | X=Up(2), Y=Up(2) -> SHORT | IS | 41,716 | -0.1250 | 42.36% | 0.627 | -33.45 | 4.376e-242 |
| 1 | USA100->USA500 | X=Up(2), Y=Up(2) -> SHORT | VALID | 25,385 | -0.1718 | 39.20% | 0.526 | -35.76 | 2.958e-273 |
| 1 | USA100->USA500 | X=Up(2), Y=Up(2) -> SHORT | HOLDOUT | 24,402 | -0.1526 | 39.34% | 0.559 | -31.84 | 5.963e-218 |
| 2 | USA500->USA100 | X=Up(2), Y=Up(2) -> SHORT | IS | 41,716 | -0.1712 | 39.18% | 0.525 | -45.76 | 0 |
| 2 | USA500->USA100 | X=Up(2), Y=Up(2) -> SHORT | VALID | 25,385 | -0.1191 | 42.07% | 0.632 | -25.42 | 9.141e-141 |
| 2 | USA500->USA100 | X=Up(2), Y=Up(2) -> SHORT | HOLDOUT | 24,402 | -0.1097 | 42.55% | 0.656 | -23.03 | 3.79e-116 |
| 3 | BTCUSD->ETHUSD | X=Flat(1), Y=Down(0) -> LONG | IS | 13,512 | -0.2675 | 35.26% | 0.383 | -39.12 | 0 |
| 3 | BTCUSD->ETHUSD | X=Flat(1), Y=Down(0) -> LONG | VALID | 11,691 | -0.5396 | 27.88% | 0.200 | -62.40 | 0 |
| 3 | BTCUSD->ETHUSD | X=Flat(1), Y=Down(0) -> LONG | HOLDOUT | 11,252 | -1.2538 | 8.39% | 0.027 | -116.33 | 0 |
| 4 | XAGUSD->EURUSD | X=Flat(1), Y=Up(2) -> SHORT | IS | 14,097 | -0.4595 | 26.40% | 0.203 | -69.62 | 0 |
| 4 | XAGUSD->EURUSD | X=Flat(1), Y=Up(2) -> SHORT | VALID | 8,711 | -0.6529 | 18.65% | 0.107 | -74.98 | 0 |
| 4 | XAGUSD->EURUSD | X=Flat(1), Y=Up(2) -> SHORT | HOLDOUT | 5,646 | -0.6595 | 17.32% | 0.100 | -63.25 | 0 |
| 5 | USDJPY->GBPJPY | X=Down(0), Y=Down(0) -> LONG | IS | 29,864 | -0.5271 | 25.53% | 0.175 | -92.27 | 0 |
| 5 | USDJPY->GBPJPY | X=Down(0), Y=Down(0) -> LONG | VALID | 24,295 | -0.4376 | 27.83% | 0.216 | -80.58 | 0 |
| 5 | USDJPY->GBPJPY | X=Down(0), Y=Down(0) -> LONG | HOLDOUT | 15,772 | -0.5920 | 22.17% | 0.133 | -74.82 | 0 |
| 6 | ETHUSD->BTCUSD | X=Flat(1), Y=Up(2) -> SHORT | IS | 13,464 | -0.0530 | 47.49% | 0.823 | -7.75 | 9.538e-15 |
| 6 | ETHUSD->BTCUSD | X=Flat(1), Y=Up(2) -> SHORT | VALID | 10,474 | -0.2031 | 39.69% | 0.512 | -24.86 | 1.302e-132 |
| 6 | ETHUSD->BTCUSD | X=Flat(1), Y=Up(2) -> SHORT | HOLDOUT | 7,867 | -0.7021 | 18.83% | 0.106 | -64.19 | 0 |
| 7 | USA500->EURUSD | X=Down(0), Y=Up(2) -> SHORT | IS | 11,286 | -0.3199 | 32.43% | 0.331 | -41.80 | 0 |
| 7 | USA500->EURUSD | X=Down(0), Y=Up(2) -> SHORT | VALID | 7,745 | -0.4991 | 23.45% | 0.173 | -54.89 | 0 |
| 7 | USA500->EURUSD | X=Down(0), Y=Up(2) -> SHORT | HOLDOUT | 7,142 | -0.5923 | 20.18% | 0.131 | -62.16 | 0 |
| 8 | EURUSD->USA500 | X=Flat(1), Y=Down(0) -> LONG | IS | 13,263 | -0.1554 | 41.79% | 0.573 | -22.59 | 6.479e-111 |
| 8 | EURUSD->USA500 | X=Flat(1), Y=Down(0) -> LONG | VALID | 10,643 | -0.2005 | 40.27% | 0.485 | -24.97 | 8.169e-134 |
| 8 | EURUSD->USA500 | X=Flat(1), Y=Down(0) -> LONG | HOLDOUT | 11,612 | -0.1633 | 39.10% | 0.545 | -24.06 | 7.541e-125 |
| 9 | USA100->EURUSD | X=Down(0), Y=Up(2) -> SHORT | IS | 11,729 | -0.3204 | 32.24% | 0.328 | -43.24 | 0 |
| 9 | USA100->EURUSD | X=Down(0), Y=Up(2) -> SHORT | VALID | 7,972 | -0.4967 | 23.46% | 0.172 | -57.33 | 0 |
| 9 | USA100->EURUSD | X=Down(0), Y=Up(2) -> SHORT | HOLDOUT | 7,460 | -0.5984 | 20.07% | 0.128 | -63.94 | 0 |
| 10 | EURUSD->XAGUSD | X=Flat(1), Y=Up(2) -> SHORT | IS | 12,900 | -1.6216 | 5.14% | 0.013 | -136.24 | 0 |
| 10 | EURUSD->XAGUSD | X=Flat(1), Y=Up(2) -> SHORT | VALID | 13,539 | -1.4755 | 5.01% | 0.015 | -148.94 | 0 |
| 10 | EURUSD->XAGUSD | X=Flat(1), Y=Up(2) -> SHORT | HOLDOUT | 15,751 | -0.7664 | 15.46% | 0.081 | -108.97 | 0 |
| 11 | EURUSD->USA100 | X=Flat(1), Y=Down(0) -> LONG | IS | 13,256 | -0.2006 | 38.27% | 0.478 | -29.47 | 5.539e-185 |
| 11 | EURUSD->USA100 | X=Flat(1), Y=Down(0) -> LONG | VALID | 10,494 | -0.1198 | 45.03% | 0.644 | -15.26 | 4.734e-52 |
| 11 | EURUSD->USA100 | X=Flat(1), Y=Down(0) -> LONG | HOLDOUT | 12,041 | -0.1080 | 43.22% | 0.667 | -16.23 | 1.36e-58 |
| 12 | EURUSD->GBPJPY | X=Flat(1), Y=Up(2) -> SHORT | IS | 15,112 | -0.6807 | 20.01% | 0.111 | -84.37 | 0 |
| 12 | EURUSD->GBPJPY | X=Flat(1), Y=Up(2) -> SHORT | VALID | 12,640 | -0.5350 | 22.52% | 0.158 | -70.23 | 0 |
| 12 | EURUSD->GBPJPY | X=Flat(1), Y=Up(2) -> SHORT | HOLDOUT | 10,005 | -0.6287 | 18.80% | 0.110 | -72.20 | 0 |

### M5 Top 12 Conditional Rules — 3-Bar Hold (Net of Actual Spread + 15% Slippage)

| Rank | Pair | IS Rule | Split | N | Net expR | WR (%) | PF | t-stat | p-val |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|
| 1 | USA100->USA500 | X=Up(2), Y=Up(2) -> SHORT | IS | 41,535 | -0.1171 | 45.06% | 0.779 | -17.85 | 5.65e-71 |
| 1 | USA100->USA500 | X=Up(2), Y=Up(2) -> SHORT | VALID | 25,276 | -0.1739 | 42.54% | 0.686 | -21.25 | 2.425e-99 |
| 1 | USA100->USA500 | X=Up(2), Y=Up(2) -> SHORT | HOLDOUT | 24,312 | -0.1513 | 43.83% | 0.716 | -18.48 | 9.187e-76 |
| 2 | USA500->USA100 | X=Up(2), Y=Up(2) -> SHORT | IS | 41,531 | -0.1680 | 43.00% | 0.697 | -25.62 | 1.166e-143 |
| 2 | USA500->USA100 | X=Up(2), Y=Up(2) -> SHORT | VALID | 25,277 | -0.1212 | 44.29% | 0.765 | -15.07 | 4.414e-51 |
| 2 | USA500->USA100 | X=Up(2), Y=Up(2) -> SHORT | HOLDOUT | 24,311 | -0.1089 | 45.67% | 0.786 | -13.18 | 1.548e-39 |
| 3 | BTCUSD->ETHUSD | X=Flat(1), Y=Down(0) -> LONG | IS | 13,505 | -0.2569 | 41.93% | 0.581 | -21.18 | 5.729e-98 |
| 3 | BTCUSD->ETHUSD | X=Flat(1), Y=Down(0) -> LONG | VALID | 11,680 | -0.5085 | 34.99% | 0.370 | -38.99 | 0 |
| 3 | BTCUSD->ETHUSD | X=Flat(1), Y=Down(0) -> LONG | HOLDOUT | 11,248 | -1.2412 | 17.93% | 0.102 | -83.13 | 0 |
| 4 | XAGUSD->EURUSD | X=Flat(1), Y=Up(2) -> SHORT | IS | 14,095 | -0.4512 | 34.98% | 0.387 | -41.75 | 0 |
| 4 | XAGUSD->EURUSD | X=Flat(1), Y=Up(2) -> SHORT | VALID | 8,700 | -0.6215 | 29.63% | 0.283 | -42.24 | 0 |
| 4 | XAGUSD->EURUSD | X=Flat(1), Y=Up(2) -> SHORT | HOLDOUT | 5,635 | -0.6214 | 29.10% | 0.266 | -36.83 | 3.069e-266 |
| 5 | USDJPY->GBPJPY | X=Down(0), Y=Down(0) -> LONG | IS | 29,806 | -0.5027 | 35.19% | 0.355 | -60.37 | 0 |
| 5 | USDJPY->GBPJPY | X=Down(0), Y=Down(0) -> LONG | VALID | 24,264 | -0.4259 | 36.62% | 0.402 | -48.96 | 0 |
| 5 | USDJPY->GBPJPY | X=Down(0), Y=Down(0) -> LONG | HOLDOUT | 15,746 | -0.5711 | 32.78% | 0.297 | -50.80 | 0 |
| 6 | ETHUSD->BTCUSD | X=Flat(1), Y=Up(2) -> SHORT | IS | 13,458 | -0.0398 | 49.52% | 0.920 | -3.10 | 0.001958 |
| 6 | ETHUSD->BTCUSD | X=Flat(1), Y=Up(2) -> SHORT | VALID | 10,471 | -0.1774 | 44.27% | 0.694 | -13.43 | 9.122e-41 |
| 6 | ETHUSD->BTCUSD | X=Flat(1), Y=Up(2) -> SHORT | HOLDOUT | 7,863 | -0.6716 | 29.91% | 0.264 | -40.22 | 0 |
| 7 | USA500->EURUSD | X=Down(0), Y=Up(2) -> SHORT | IS | 11,274 | -0.2974 | 40.03% | 0.542 | -23.28 | 4.327e-117 |
| 7 | USA500->EURUSD | X=Down(0), Y=Up(2) -> SHORT | VALID | 7,737 | -0.5047 | 33.35% | 0.358 | -31.44 | 2.477e-204 |
| 7 | USA500->EURUSD | X=Down(0), Y=Up(2) -> SHORT | HOLDOUT | 7,125 | -0.5777 | 30.72% | 0.300 | -37.52 | 2.559e-281 |
| 8 | EURUSD->USA500 | X=Flat(1), Y=Down(0) -> LONG | IS | 13,137 | -0.1325 | 45.97% | 0.760 | -10.98 | 6.385e-28 |
| 8 | EURUSD->USA500 | X=Flat(1), Y=Down(0) -> LONG | VALID | 10,523 | -0.2099 | 45.01% | 0.649 | -15.13 | 3.496e-51 |
| 8 | EURUSD->USA500 | X=Flat(1), Y=Down(0) -> LONG | HOLDOUT | 11,521 | -0.1603 | 44.33% | 0.711 | -13.17 | 2.454e-39 |
| 9 | USA100->EURUSD | X=Down(0), Y=Up(2) -> SHORT | IS | 11,714 | -0.3100 | 39.37% | 0.527 | -24.71 | 1.734e-131 |
| 9 | USA100->EURUSD | X=Down(0), Y=Up(2) -> SHORT | VALID | 7,967 | -0.4903 | 33.58% | 0.373 | -30.48 | 4.103e-193 |
| 9 | USA100->EURUSD | X=Down(0), Y=Up(2) -> SHORT | HOLDOUT | 7,447 | -0.5838 | 30.95% | 0.298 | -38.54 | 2.105e-296 |
| 10 | EURUSD->XAGUSD | X=Flat(1), Y=Up(2) -> SHORT | IS | 12,752 | -1.5807 | 13.68% | 0.059 | -104.82 | 0 |
| 10 | EURUSD->XAGUSD | X=Flat(1), Y=Up(2) -> SHORT | VALID | 13,426 | -1.4603 | 13.11% | 0.064 | -109.29 | 0 |
| 10 | EURUSD->XAGUSD | X=Flat(1), Y=Up(2) -> SHORT | HOLDOUT | 15,615 | -0.7501 | 25.68% | 0.215 | -68.47 | 0 |
| 11 | EURUSD->USA100 | X=Flat(1), Y=Down(0) -> LONG | IS | 13,130 | -0.1700 | 44.33% | 0.697 | -14.33 | 3.141e-46 |
| 11 | EURUSD->USA100 | X=Flat(1), Y=Down(0) -> LONG | VALID | 10,384 | -0.1208 | 48.13% | 0.777 | -8.72 | 3.113e-18 |
| 11 | EURUSD->USA100 | X=Flat(1), Y=Down(0) -> LONG | HOLDOUT | 11,947 | -0.1072 | 46.83% | 0.795 | -9.10 | 1.024e-19 |
| 12 | EURUSD->GBPJPY | X=Flat(1), Y=Up(2) -> SHORT | IS | 15,067 | -0.6714 | 29.48% | 0.257 | -58.41 | 0 |
| 12 | EURUSD->GBPJPY | X=Flat(1), Y=Up(2) -> SHORT | VALID | 12,604 | -0.5213 | 31.33% | 0.331 | -44.09 | 0 |
| 12 | EURUSD->GBPJPY | X=Flat(1), Y=Up(2) -> SHORT | HOLDOUT | 9,991 | -0.6183 | 27.62% | 0.255 | -47.80 | 0 |

### M5 Summary: Positive Net Expectancy in VALID & HOLDOUT

| Hold | Pair | Rule | VALID N | VALID expR (t) | HOLDOUT N | HOLDOUT expR (t) |
|---:|---|---|---:|---:|---:|---:|

## M1: Symbolic Transfer Entropy (Top 20 of 90 Directed Pairs on IS)

Bonferroni-significant pairs (`p < 0.000556`): **90 / 90**

| Rank | Leader -> Target | N (IS) | TE (bits) | TE (mbits) | Perm p-val | Bonf Sig |
|---:|---|---:|---:|---:|---:|:---:|
| 1 | USA500 -> USA100 | 704,805 | 0.008322 | 8.3218 | 0.000200 | YES |
| 2 | BTCUSD -> ETHUSD | 1,095,107 | 0.007591 | 7.5907 | 0.000200 | YES |
| 3 | ETHUSD -> BTCUSD | 1,095,107 | 0.006849 | 6.8491 | 0.000200 | YES |
| 4 | USA100 -> EURUSD | 735,119 | 0.005709 | 5.7093 | 0.000200 | YES |
| 5 | EURUSD -> GBPJPY | 763,899 | 0.005579 | 5.5788 | 0.000200 | YES |
| 6 | USDJPY -> GBPJPY | 765,146 | 0.005333 | 5.3333 | 0.000200 | YES |
| 7 | USA500 -> EURUSD | 703,858 | 0.005263 | 5.2628 | 0.000200 | YES |
| 8 | EURUSD -> USA100 | 735,119 | 0.005197 | 5.1965 | 0.000200 | YES |
| 9 | EURUSD -> XAUUSD | 734,832 | 0.004996 | 4.9963 | 0.000200 | YES |
| 10 | EURUSD -> XAGUSD | 726,341 | 0.004785 | 4.7849 | 0.000200 | YES |
| 11 | XAUUSD -> EURUSD | 734,832 | 0.004585 | 4.5846 | 0.000200 | YES |
| 12 | USA100 -> XAUUSD | 733,865 | 0.004539 | 4.5394 | 0.000200 | YES |
| 13 | GBPJPY -> EURUSD | 763,899 | 0.004435 | 4.4350 | 0.000200 | YES |
| 14 | XAGUSD -> EURUSD | 726,341 | 0.004382 | 4.3815 | 0.000200 | YES |
| 15 | XAGUSD -> XAUUSD | 727,407 | 0.004317 | 4.3166 | 0.000200 | YES |
| 16 | EURUSD -> USDJPY | 761,386 | 0.004150 | 4.1498 | 0.000200 | YES |
| 17 | XAUUSD -> XAGUSD | 727,407 | 0.004007 | 4.0069 | 0.000200 | YES |
| 18 | XAUUSD -> USA100 | 733,865 | 0.003983 | 3.9832 | 0.000200 | YES |
| 19 | USA500 -> XAUUSD | 703,213 | 0.003962 | 3.9623 | 0.000200 | YES |
| 20 | EURUSD -> USA500 | 703,858 | 0.003886 | 3.8856 | 0.000200 | YES |

### M1 Top 12 Conditional Rules — 1-Bar Hold (Net of Actual Spread + 15% Slippage)

| Rank | Pair | IS Rule | Split | N | Net expR | WR (%) | PF | t-stat | p-val |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|
| 1 | USA500->USA100 | X=Up(2), Y=Up(2) -> LONG | IS | 199,977 | -0.4251 | 28.50% | 0.243 | -232.40 | 0 |
| 1 | USA500->USA100 | X=Up(2), Y=Up(2) -> LONG | VALID | 124,114 | -0.2622 | 34.19% | 0.381 | -123.50 | 0 |
| 1 | USA500->USA100 | X=Up(2), Y=Up(2) -> LONG | HOLDOUT | 130,387 | -0.2558 | 34.24% | 0.395 | -123.23 | 0 |
| 2 | BTCUSD->ETHUSD | X=Up(2), Y=Flat(1) -> LONG | IS | 68,941 | -0.8626 | 19.14% | 0.107 | -172.75 | 0 |
| 2 | BTCUSD->ETHUSD | X=Up(2), Y=Flat(1) -> LONG | VALID | 50,610 | -1.0668 | 22.63% | 0.101 | -148.83 | 0 |
| 2 | BTCUSD->ETHUSD | X=Up(2), Y=Flat(1) -> LONG | HOLDOUT | 42,206 | -3.9635 | 1.48% | 0.002 | -217.59 | 0 |
| 3 | ETHUSD->BTCUSD | X=Up(2), Y=Flat(1) -> LONG | IS | 68,487 | -0.3263 | 35.20% | 0.409 | -68.21 | 0 |
| 3 | ETHUSD->BTCUSD | X=Up(2), Y=Flat(1) -> LONG | VALID | 61,559 | -1.2423 | 26.57% | 0.126 | -7.89 | 3.082e-15 |
| 3 | ETHUSD->BTCUSD | X=Up(2), Y=Flat(1) -> LONG | HOLDOUT | 59,315 | -2.7655 | 4.59% | 0.009 | -16.09 | 4.053e-58 |
| 4 | USA100->EURUSD | X=Down(0), Y=Up(2) -> SHORT | IS | 59,546 | -0.8618 | 16.29% | 0.078 | -203.44 | 0 |
| 4 | USA100->EURUSD | X=Down(0), Y=Up(2) -> SHORT | VALID | 41,226 | -1.2397 | 8.86% | 0.030 | -220.46 | 0 |
| 4 | USA100->EURUSD | X=Down(0), Y=Up(2) -> SHORT | HOLDOUT | 35,798 | -1.4240 | 5.89% | 0.018 | -245.94 | 0 |
| 5 | EURUSD->GBPJPY | X=Down(0), Y=Up(2) -> SHORT | IS | 63,897 | -1.0791 | 11.36% | 0.043 | -210.38 | 0 |
| 5 | EURUSD->GBPJPY | X=Down(0), Y=Up(2) -> SHORT | VALID | 46,763 | -0.9124 | 12.41% | 0.053 | -199.13 | 0 |
| 5 | EURUSD->GBPJPY | X=Down(0), Y=Up(2) -> SHORT | HOLDOUT | 33,956 | -1.1323 | 7.89% | 0.028 | -192.72 | 0 |
| 6 | USDJPY->GBPJPY | X=Flat(1), Y=Up(2) -> SHORT | IS | 64,909 | -1.4984 | 7.71% | 0.021 | -213.39 | 0 |
| 6 | USDJPY->GBPJPY | X=Flat(1), Y=Up(2) -> SHORT | VALID | 39,815 | -1.3732 | 7.53% | 0.022 | -195.97 | 0 |
| 6 | USDJPY->GBPJPY | X=Flat(1), Y=Up(2) -> SHORT | HOLDOUT | 43,184 | -1.4572 | 4.71% | 0.013 | -215.37 | 0 |
| 7 | USA500->EURUSD | X=Down(0), Y=Up(2) -> SHORT | IS | 56,924 | -0.8499 | 16.41% | 0.080 | -198.00 | 0 |
| 7 | USA500->EURUSD | X=Down(0), Y=Up(2) -> SHORT | VALID | 37,502 | -1.2026 | 9.33% | 0.032 | -206.48 | 0 |
| 7 | USA500->EURUSD | X=Down(0), Y=Up(2) -> SHORT | HOLDOUT | 35,217 | -1.4193 | 5.88% | 0.018 | -244.57 | 0 |
| 8 | EURUSD->USA100 | X=Up(2), Y=Up(2) -> LONG | IS | 117,404 | -0.4215 | 28.64% | 0.246 | -176.14 | 0 |
| 8 | EURUSD->USA100 | X=Up(2), Y=Up(2) -> LONG | VALID | 62,495 | -0.2681 | 34.03% | 0.375 | -91.10 | 0 |
| 8 | EURUSD->USA100 | X=Up(2), Y=Up(2) -> LONG | HOLDOUT | 55,400 | -0.2473 | 34.51% | 0.409 | -76.54 | 0 |
| 9 | EURUSD->XAUUSD | X=Down(0), Y=Flat(1) -> SHORT | IS | 71,383 | -0.8569 | 15.95% | 0.080 | -232.32 | 0 |
| 9 | EURUSD->XAUUSD | X=Down(0), Y=Flat(1) -> SHORT | VALID | 40,568 | -0.6718 | 19.42% | 0.120 | -153.25 | 0 |
| 9 | EURUSD->XAUUSD | X=Down(0), Y=Flat(1) -> SHORT | HOLDOUT | 24,548 | -0.3108 | 31.63% | 0.334 | -62.56 | 0 |
| 10 | EURUSD->XAGUSD | X=Up(2), Y=Flat(1) -> LONG | IS | 71,070 | -4.9144 | 0.55% | 0.001 | -247.30 | 0 |
| 10 | EURUSD->XAGUSD | X=Up(2), Y=Flat(1) -> LONG | VALID | 44,895 | -4.0212 | 0.40% | 0.000 | -259.71 | 0 |
| 10 | EURUSD->XAGUSD | X=Up(2), Y=Flat(1) -> LONG | HOLDOUT | 28,191 | -2.7544 | 2.79% | 0.004 | -192.06 | 0 |
| 11 | XAUUSD->EURUSD | X=Down(0), Y=Flat(1) -> SHORT | IS | 66,341 | -1.4242 | 9.23% | 0.029 | -261.35 | 0 |
| 11 | XAUUSD->EURUSD | X=Down(0), Y=Flat(1) -> SHORT | VALID | 64,122 | -2.2495 | 3.69% | 0.008 | -302.97 | 0 |
| 11 | XAUUSD->EURUSD | X=Down(0), Y=Flat(1) -> SHORT | HOLDOUT | 84,433 | -2.0757 | 2.74% | 0.006 | -423.39 | 0 |
| 12 | USA100->XAUUSD | X=Flat(1), Y=Down(0) -> LONG | IS | 72,240 | -0.7957 | 16.45% | 0.088 | -231.40 | 0 |
| 12 | USA100->XAUUSD | X=Flat(1), Y=Down(0) -> LONG | VALID | 70,298 | -0.5992 | 22.12% | 0.144 | -185.81 | 0 |
| 12 | USA100->XAUUSD | X=Flat(1), Y=Down(0) -> LONG | HOLDOUT | 70,373 | -0.2708 | 34.68% | 0.379 | -93.81 | 0 |

### M1 Top 12 Conditional Rules — 3-Bar Hold (Net of Actual Spread + 15% Slippage)

| Rank | Pair | IS Rule | Split | N | Net expR | WR (%) | PF | t-stat | p-val |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|
| 1 | USA500->USA100 | X=Up(2), Y=Up(2) -> LONG | IS | 199,799 | -0.4359 | 35.55% | 0.411 | -144.69 | 0 |
| 1 | USA500->USA100 | X=Up(2), Y=Up(2) -> LONG | VALID | 123,997 | -0.2639 | 40.84% | 0.566 | -72.85 | 0 |
| 1 | USA500->USA100 | X=Up(2), Y=Up(2) -> LONG | HOLDOUT | 130,268 | -0.2601 | 40.49% | 0.574 | -72.92 | 0 |
| 2 | BTCUSD->ETHUSD | X=Up(2), Y=Flat(1) -> LONG | IS | 68,778 | -0.8723 | 28.42% | 0.249 | -120.18 | 0 |
| 2 | BTCUSD->ETHUSD | X=Up(2), Y=Flat(1) -> LONG | VALID | 50,578 | -1.0828 | 28.47% | 0.205 | -120.79 | 0 |
| 2 | BTCUSD->ETHUSD | X=Up(2), Y=Flat(1) -> LONG | HOLDOUT | 42,200 | -3.9628 | 4.83% | 0.012 | -205.35 | 0 |
| 3 | ETHUSD->BTCUSD | X=Up(2), Y=Flat(1) -> LONG | IS | 68,357 | -0.3227 | 40.92% | 0.599 | -41.67 | 0 |
| 3 | ETHUSD->BTCUSD | X=Up(2), Y=Flat(1) -> LONG | VALID | 61,513 | -1.2196 | 31.54% | 0.231 | -8.91 | 5.158e-19 |
| 3 | ETHUSD->BTCUSD | X=Up(2), Y=Flat(1) -> LONG | HOLDOUT | 59,300 | -2.7679 | 11.95% | 0.043 | -16.08 | 4.664e-58 |
| 4 | USA100->EURUSD | X=Down(0), Y=Up(2) -> SHORT | IS | 59,501 | -0.8538 | 26.99% | 0.209 | -135.15 | 0 |
| 4 | USA100->EURUSD | X=Down(0), Y=Up(2) -> SHORT | VALID | 41,211 | -1.2380 | 19.00% | 0.110 | -153.75 | 0 |
| 4 | USA100->EURUSD | X=Down(0), Y=Up(2) -> SHORT | HOLDOUT | 35,773 | -1.4156 | 15.22% | 0.076 | -170.99 | 0 |
| 5 | EURUSD->GBPJPY | X=Down(0), Y=Up(2) -> SHORT | IS | 63,781 | -1.0660 | 21.37% | 0.135 | -165.54 | 0 |
| 5 | EURUSD->GBPJPY | X=Down(0), Y=Up(2) -> SHORT | VALID | 46,703 | -0.8984 | 23.10% | 0.164 | -137.37 | 0 |
| 5 | EURUSD->GBPJPY | X=Down(0), Y=Up(2) -> SHORT | HOLDOUT | 33,920 | -1.1190 | 17.74% | 0.102 | -142.43 | 0 |
| 6 | USDJPY->GBPJPY | X=Flat(1), Y=Up(2) -> SHORT | IS | 64,675 | -1.4720 | 16.95% | 0.081 | -183.66 | 0 |
| 6 | USDJPY->GBPJPY | X=Flat(1), Y=Up(2) -> SHORT | VALID | 39,771 | -1.3628 | 16.88% | 0.086 | -156.71 | 0 |
| 6 | USDJPY->GBPJPY | X=Flat(1), Y=Up(2) -> SHORT | HOLDOUT | 43,138 | -1.4405 | 13.11% | 0.060 | -176.68 | 0 |
| 7 | USA500->EURUSD | X=Down(0), Y=Up(2) -> SHORT | IS | 56,880 | -0.8390 | 27.26% | 0.215 | -129.80 | 0 |
| 7 | USA500->EURUSD | X=Down(0), Y=Up(2) -> SHORT | VALID | 37,489 | -1.1995 | 19.50% | 0.116 | -144.06 | 0 |
| 7 | USA500->EURUSD | X=Down(0), Y=Up(2) -> SHORT | HOLDOUT | 35,186 | -1.4113 | 15.30% | 0.076 | -171.12 | 0 |
| 8 | EURUSD->USA100 | X=Up(2), Y=Up(2) -> LONG | IS | 117,325 | -0.4316 | 35.74% | 0.415 | -108.95 | 0 |
| 8 | EURUSD->USA100 | X=Up(2), Y=Up(2) -> LONG | VALID | 62,444 | -0.2701 | 40.60% | 0.560 | -52.96 | 0 |
| 8 | EURUSD->USA100 | X=Up(2), Y=Up(2) -> LONG | HOLDOUT | 55,350 | -0.2483 | 40.84% | 0.588 | -45.04 | 0 |
| 9 | EURUSD->XAUUSD | X=Down(0), Y=Flat(1) -> SHORT | IS | 71,222 | -0.8437 | 26.34% | 0.212 | -151.66 | 0 |
| 9 | EURUSD->XAUUSD | X=Down(0), Y=Flat(1) -> SHORT | VALID | 40,485 | -0.6812 | 29.58% | 0.272 | -97.30 | 0 |
| 9 | EURUSD->XAUUSD | X=Down(0), Y=Flat(1) -> SHORT | HOLDOUT | 24,483 | -0.3133 | 38.63% | 0.520 | -37.83 | 1.932e-304 |
| 10 | EURUSD->XAGUSD | X=Up(2), Y=Flat(1) -> LONG | IS | 70,471 | -4.8259 | 2.59% | 0.004 | -247.35 | 0 |
| 10 | EURUSD->XAGUSD | X=Up(2), Y=Flat(1) -> LONG | VALID | 44,619 | -3.9711 | 2.42% | 0.004 | -252.11 | 0 |
| 10 | EURUSD->XAGUSD | X=Up(2), Y=Flat(1) -> LONG | HOLDOUT | 28,113 | -2.7599 | 7.95% | 0.022 | -174.54 | 0 |
| 11 | XAUUSD->EURUSD | X=Down(0), Y=Flat(1) -> SHORT | IS | 66,189 | -1.4045 | 19.30% | 0.106 | -195.06 | 0 |
| 11 | XAUUSD->EURUSD | X=Down(0), Y=Flat(1) -> SHORT | VALID | 64,007 | -2.2272 | 10.39% | 0.039 | -253.01 | 0 |
| 11 | XAUUSD->EURUSD | X=Down(0), Y=Flat(1) -> SHORT | HOLDOUT | 84,258 | -2.0545 | 9.35% | 0.034 | -330.86 | 0 |
| 12 | USA100->XAUUSD | X=Flat(1), Y=Down(0) -> LONG | IS | 72,154 | -0.7715 | 27.29% | 0.228 | -145.06 | 0 |
| 12 | USA100->XAUUSD | X=Flat(1), Y=Down(0) -> LONG | VALID | 70,228 | -0.5882 | 32.33% | 0.314 | -113.08 | 0 |
| 12 | USA100->XAUUSD | X=Flat(1), Y=Down(0) -> LONG | HOLDOUT | 70,295 | -0.2603 | 41.68% | 0.581 | -53.42 | 0 |

### M1 Summary: Positive Net Expectancy in VALID & HOLDOUT

| Hold | Pair | Rule | VALID N | VALID expR (t) | HOLDOUT N | HOLDOUT expR (t) |
|---:|---|---|---:|---:|---:|---:|
