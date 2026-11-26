# Manifold & Information-Theoretic Discovery Lab Report

Strict chronological splits (zero lookahead):
- `IS`: `< 2024-01-01`
- `VALID`: `2024-01-01 .. 2025-06-30`
- `HOLDOUT`: `>= 2025-07-01`

Cost model: median M1 spread per H1 bar (with IS median positive spread fallback) + **15% slippage**, normalized by causal `ATR(14)` (`cost_r = cost_px / atr14`).

---

## Test 1A — Multi-Asset Eigenmode Residuals (Causal PCA, 11 Assets)

- **Aligned continuous H1 bars**: IS = `7300`, VALID = `4926`, HOLDOUT = `6747`
- **IS PCA Explained Variance Ratio (PC1..PC3)**: `[0.3359, 0.1925, 0.1515]` (Total = `0.6799`)
- **Signal**: 24h rolling cumulative residual `Z_{i,t}` (causal 240h rolling z-score, `|Z| > 2.0`), executed at `t+1` open over `1h` and `4h` holds.
- **Bonferroni threshold** (24 tests): `p < 0.002083`

| Symbol | Style | Hold | Split | N | WR | Net E[R] | t-stat | p-value | Bonf |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | :---: |
| XAUUSD | MeanReversion | 1h | IS | 500 | 0.452 | -0.0535 | -1.24 | 2.14e-01 | - |
| XAUUSD | MeanReversion | 1h | VALID | 342 | 0.482 | -0.0386 | -0.90 | 3.66e-01 | - |
| XAUUSD | MeanReversion | 1h | HOLDOUT | 557 | 0.467 | -0.0368 | -1.19 | 2.35e-01 | - |
| XAUUSD | MeanReversion | 4h | IS | 500 | 0.520 | 0.0576 | 0.59 | 5.55e-01 | - |
| XAUUSD | MeanReversion | 4h | VALID | 342 | 0.497 | 0.0145 | 0.15 | 8.78e-01 | - |
| XAUUSD | MeanReversion | 4h | HOLDOUT | 557 | 0.492 | -0.0125 | -0.21 | 8.33e-01 | - |
| XAUUSD | Momentum | 1h | IS | 500 | 0.456 | -0.0600 | -1.40 | 1.62e-01 | - |
| XAUUSD | Momentum | 1h | VALID | 342 | 0.468 | -0.0546 | -1.28 | 2.01e-01 | - |
| XAUUSD | Momentum | 1h | HOLDOUT | 557 | 0.499 | -0.0049 | -0.16 | 8.75e-01 | - |
| XAUUSD | Momentum | 4h | IS | 500 | 0.436 | -0.1711 | -1.76 | 7.96e-02 | - |
| XAUUSD | Momentum | 4h | VALID | 342 | 0.465 | -0.1077 | -1.15 | 2.53e-01 | - |
| XAUUSD | Momentum | 4h | HOLDOUT | 557 | 0.485 | -0.0292 | -0.49 | 6.23e-01 | - |
| XAGUSD | MeanReversion | 1h | IS | 449 | 0.301 | -0.3572 | -8.27 | 1.55e-15 | PASS |
| XAGUSD | MeanReversion | 1h | VALID | 337 | 0.285 | -0.3418 | -7.93 | 3.34e-14 | PASS |
| XAGUSD | MeanReversion | 1h | HOLDOUT | 460 | 0.404 | -0.1205 | -3.72 | 2.21e-04 | PASS |
| XAGUSD | MeanReversion | 4h | IS | 449 | 0.361 | -0.3993 | -4.69 | 3.68e-06 | PASS |
| XAGUSD | MeanReversion | 4h | VALID | 337 | 0.371 | -0.4873 | -5.37 | 1.47e-07 | PASS |
| XAGUSD | MeanReversion | 4h | HOLDOUT | 460 | 0.452 | -0.0752 | -1.12 | 2.64e-01 | - |
| XAGUSD | Momentum | 1h | IS | 449 | 0.354 | -0.2279 | -5.32 | 1.68e-07 | PASS |
| XAGUSD | Momentum | 1h | VALID | 337 | 0.312 | -0.1893 | -4.38 | 1.61e-05 | PASS |
| XAGUSD | Momentum | 1h | HOLDOUT | 460 | 0.367 | -0.1935 | -5.97 | 4.66e-09 | PASS |
| XAGUSD | Momentum | 4h | IS | 449 | 0.439 | -0.1859 | -2.19 | 2.93e-02 | - |
| XAGUSD | Momentum | 4h | VALID | 337 | 0.430 | -0.0439 | -0.48 | 6.31e-01 | - |
| XAGUSD | Momentum | 4h | HOLDOUT | 460 | 0.393 | -0.2388 | -3.56 | 4.11e-04 | PASS |
| EURUSD | MeanReversion | 1h | IS | 462 | 0.426 | -0.0879 | -2.28 | 2.31e-02 | - |
| EURUSD | MeanReversion | 1h | VALID | 369 | 0.415 | -0.1751 | -4.24 | 2.88e-05 | PASS |
| EURUSD | MeanReversion | 1h | HOLDOUT | 454 | 0.401 | -0.1586 | -4.64 | 4.55e-06 | PASS |
| EURUSD | MeanReversion | 4h | IS | 462 | 0.487 | 0.0333 | 0.42 | 6.73e-01 | - |
| EURUSD | MeanReversion | 4h | VALID | 369 | 0.455 | -0.1046 | -1.33 | 1.85e-01 | - |
| EURUSD | MeanReversion | 4h | HOLDOUT | 454 | 0.458 | -0.1888 | -2.76 | 5.98e-03 | - |
| EURUSD | Momentum | 1h | IS | 462 | 0.465 | -0.0866 | -2.23 | 2.61e-02 | - |
| EURUSD | Momentum | 1h | VALID | 369 | 0.382 | -0.1232 | -2.99 | 3.01e-03 | - |
| EURUSD | Momentum | 1h | HOLDOUT | 454 | 0.370 | -0.1501 | -4.36 | 1.58e-05 | PASS |
| EURUSD | Momentum | 4h | IS | 462 | 0.435 | -0.2078 | -2.63 | 8.87e-03 | - |
| EURUSD | Momentum | 4h | VALID | 369 | 0.434 | -0.1938 | -2.46 | 1.43e-02 | - |
| EURUSD | Momentum | 4h | HOLDOUT | 454 | 0.416 | -0.1198 | -1.74 | 8.17e-02 | - |
| USDJPY | MeanReversion | 1h | IS | 523 | 0.459 | -0.0462 | -1.35 | 1.78e-01 | - |
| USDJPY | MeanReversion | 1h | VALID | 324 | 0.410 | -0.0947 | -2.75 | 6.35e-03 | - |
| USDJPY | MeanReversion | 1h | HOLDOUT | 501 | 0.389 | -0.1313 | -2.97 | 3.12e-03 | - |
| USDJPY | MeanReversion | 4h | IS | 523 | 0.499 | -0.0226 | -0.30 | 7.61e-01 | - |
| USDJPY | MeanReversion | 4h | VALID | 324 | 0.478 | -0.0117 | -0.17 | 8.64e-01 | - |
| USDJPY | MeanReversion | 4h | HOLDOUT | 501 | 0.425 | -0.1674 | -1.97 | 4.89e-02 | - |
| USDJPY | Momentum | 1h | IS | 523 | 0.392 | -0.1386 | -4.06 | 5.62e-05 | PASS |
| USDJPY | Momentum | 1h | VALID | 324 | 0.426 | -0.1000 | -2.86 | 4.55e-03 | - |
| USDJPY | Momentum | 1h | HOLDOUT | 501 | 0.429 | -0.1179 | -2.66 | 8.10e-03 | - |
| USDJPY | Momentum | 4h | IS | 523 | 0.415 | -0.1622 | -2.20 | 2.80e-02 | - |
| USDJPY | Momentum | 4h | VALID | 324 | 0.444 | -0.1830 | -2.63 | 8.87e-03 | - |
| USDJPY | Momentum | 4h | HOLDOUT | 501 | 0.475 | -0.0818 | -0.96 | 3.35e-01 | - |
| GER40 | MeanReversion | 1h | IS | 504 | 0.488 | -0.0185 | -0.66 | 5.08e-01 | - |
| GER40 | MeanReversion | 1h | VALID | 312 | 0.516 | 0.0080 | 0.24 | 8.14e-01 | - |
| GER40 | MeanReversion | 1h | HOLDOUT | 415 | 0.429 | -0.1113 | -2.52 | 1.22e-02 | - |
| GER40 | MeanReversion | 4h | IS | 504 | 0.470 | -0.0140 | -0.23 | 8.18e-01 | - |
| GER40 | MeanReversion | 4h | VALID | 312 | 0.510 | -0.0547 | -0.83 | 4.08e-01 | - |
| GER40 | MeanReversion | 4h | HOLDOUT | 415 | 0.448 | -0.1765 | -2.01 | 4.55e-02 | - |
| GER40 | Momentum | 1h | IS | 504 | 0.468 | -0.0227 | -0.81 | 4.16e-01 | - |
| GER40 | Momentum | 1h | VALID | 312 | 0.458 | -0.0515 | -1.52 | 1.31e-01 | - |
| GER40 | Momentum | 1h | HOLDOUT | 415 | 0.511 | 0.0591 | 1.34 | 1.82e-01 | - |
| GER40 | Momentum | 4h | IS | 504 | 0.516 | -0.0272 | -0.45 | 6.54e-01 | - |
| GER40 | Momentum | 4h | VALID | 312 | 0.471 | 0.0112 | 0.17 | 8.65e-01 | - |
| GER40 | Momentum | 4h | HOLDOUT | 415 | 0.537 | 0.1243 | 1.42 | 1.57e-01 | - |
| USA100 | MeanReversion | 1h | IS | 444 | 0.441 | -0.1044 | -2.19 | 2.87e-02 | - |
| USA100 | MeanReversion | 1h | VALID | 386 | 0.469 | -0.0369 | -0.69 | 4.89e-01 | - |
| USA100 | MeanReversion | 1h | HOLDOUT | 441 | 0.515 | 0.0337 | 0.77 | 4.41e-01 | - |
| USA100 | MeanReversion | 4h | IS | 444 | 0.399 | -0.3905 | -3.92 | 1.03e-04 | PASS |
| USA100 | MeanReversion | 4h | VALID | 386 | 0.443 | -0.0905 | -0.73 | 4.66e-01 | - |
| USA100 | MeanReversion | 4h | HOLDOUT | 441 | 0.501 | 0.1966 | 1.76 | 7.90e-02 | - |
| USA100 | Momentum | 1h | IS | 444 | 0.509 | 0.0264 | 0.55 | 5.80e-01 | - |
| USA100 | Momentum | 1h | VALID | 386 | 0.477 | -0.0292 | -0.55 | 5.84e-01 | - |
| USA100 | Momentum | 1h | HOLDOUT | 441 | 0.433 | -0.0929 | -2.12 | 3.44e-02 | - |
| USA100 | Momentum | 4h | IS | 444 | 0.568 | 0.3126 | 3.14 | 1.81e-03 | PASS |
| USA100 | Momentum | 4h | VALID | 386 | 0.547 | 0.0244 | 0.20 | 8.44e-01 | - |
| USA100 | Momentum | 4h | HOLDOUT | 441 | 0.488 | -0.2558 | -2.29 | 2.26e-02 | - |

---

## Test 1B — Non-Linear Symbolic Transfer Entropy (`T_{X->Y}`, lag=1h)

- **Discretization**: 3 states (`Down`, `Flat`, `Up`) via IS terciles on continuous H1 returns.
- **Pairs tested**: `110` directed pairs on continuous 1h bars (no reopen gaps).
- **Permutation test**: `3000` shuffled-source permutations on IS; Bonferroni `p < 0.000455`.
- **Pairs passing Bonferroni on IS**: `68` / `110`

### Top 20 Directed Pairs by IS Transfer Entropy (bits)

| Rank | Source -> Target | N_IS | TE (bits) | Perm Mean | Z_TE | p_perm (IS) | Bonf |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | BTCUSD -> GER40 | 6828 | 0.035280 | 0.001261 | 65.61 | 3.33e-04 | PASS |
| 2 | BTCUSD -> USA500 | 11220 | 0.034786 | 0.000766 | 108.51 | 3.33e-04 | PASS |
| 3 | BTCUSD -> USA100 | 11216 | 0.034672 | 0.000771 | 106.23 | 3.33e-04 | PASS |
| 4 | ETHUSD -> USA500 | 11220 | 0.031420 | 0.000765 | 97.29 | 3.33e-04 | PASS |
| 5 | ETHUSD -> GER40 | 6828 | 0.031122 | 0.001265 | 57.26 | 3.33e-04 | PASS |
| 6 | ETHUSD -> USA100 | 11216 | 0.030805 | 0.000766 | 96.56 | 3.33e-04 | PASS |
| 7 | BTCUSD -> EURUSD | 12785 | 0.009691 | 0.000675 | 32.06 | 3.33e-04 | PASS |
| 8 | USA100 -> USOIL.S | 11239 | 0.008560 | 0.000768 | 24.15 | 3.33e-04 | PASS |
| 9 | ETHUSD -> EURUSD | 12785 | 0.008468 | 0.000675 | 28.55 | 3.33e-04 | PASS |
| 10 | ETHUSD -> XAGUSD | 11232 | 0.008419 | 0.000770 | 24.41 | 3.33e-04 | PASS |
| 11 | BTCUSD -> XAGUSD | 11232 | 0.008189 | 0.000771 | 23.27 | 3.33e-04 | PASS |
| 12 | USA100 -> USA500 | 11244 | 0.007408 | 0.000785 | 20.94 | 3.33e-04 | PASS |
| 13 | USA500 -> USOIL.S | 11239 | 0.007024 | 0.000769 | 19.70 | 3.33e-04 | PASS |
| 14 | GER40 -> GBPJPY | 7370 | 0.006701 | 0.001175 | 11.50 | 3.33e-04 | PASS |
| 15 | BTCUSD -> GBPJPY | 12785 | 0.006572 | 0.000679 | 21.35 | 3.33e-04 | PASS |
| 16 | USOIL.S -> USA100 | 11226 | 0.006429 | 0.000772 | 18.05 | 3.33e-04 | PASS |
| 17 | EURUSD -> USA500 | 11244 | 0.006425 | 0.000772 | 17.98 | 3.33e-04 | PASS |
| 18 | XAUUSD -> USA500 | 11230 | 0.006421 | 0.000767 | 17.99 | 3.33e-04 | PASS |
| 19 | ETHUSD -> XAUUSD | 11231 | 0.006319 | 0.000771 | 17.81 | 3.33e-04 | PASS |
| 20 | USDJPY -> EURUSD | 12817 | 0.006312 | 0.000670 | 21.11 | 3.33e-04 | PASS |

### Conditional Directional Rules for Top Bonferroni Pairs (Net of Spread + 15% Slippage)

| Pair | Rule (IS-selected) | Split | N | P(Dir\|Cond) | Base Rate | Lift | WR | Net E[R] | t-stat | p-value |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BTCUSD->GER40 | X=Dn,Y_prev=Up->Short | IS | 724 | 0.489 | 0.328 | +0.161 | 0.602 | 0.1745 | 7.03 | 4.75e-12 |
| BTCUSD->GER40 | X=Dn,Y_prev=Up->Short | VALID | 418 | 0.373 | 0.281 | +0.092 | 0.548 | 0.0951 | 2.90 | 3.99e-03 |
| BTCUSD->GER40 | X=Dn,Y_prev=Up->Short | HOLDOUT | 420 | 0.357 | 0.301 | +0.056 | 0.488 | 0.0519 | 1.26 | 2.09e-01 |
| BTCUSD->USA500 | X=Up,Y_prev=Dn->Long | IS | 1149 | 0.521 | 0.338 | +0.183 | 0.632 | 0.2485 | 8.66 | 1.56e-17 |
| BTCUSD->USA500 | X=Up,Y_prev=Dn->Long | VALID | 739 | 0.390 | 0.283 | +0.107 | 0.566 | 0.0930 | 2.32 | 2.05e-02 |
| BTCUSD->USA500 | X=Up,Y_prev=Dn->Long | HOLDOUT | 387 | 0.354 | 0.286 | +0.068 | 0.517 | -0.0422 | -0.90 | 3.68e-01 |
| BTCUSD->USA100 | X=Dn,Y_prev=Dn->Short | IS | 1631 | 0.485 | 0.336 | +0.148 | 0.565 | 0.1963 | 7.46 | 1.43e-13 |
| BTCUSD->USA100 | X=Dn,Y_prev=Dn->Short | VALID | 1067 | 0.380 | 0.285 | +0.094 | 0.486 | 0.0948 | 2.75 | 6.02e-03 |
| BTCUSD->USA100 | X=Dn,Y_prev=Dn->Short | HOLDOUT | 1398 | 0.351 | 0.307 | +0.044 | 0.468 | -0.0338 | -1.34 | 1.81e-01 |
| ETHUSD->USA500 | X=Up,Y_prev=Dn->Long | IS | 1121 | 0.515 | 0.338 | +0.177 | 0.639 | 0.2365 | 8.17 | 8.46e-16 |
| ETHUSD->USA500 | X=Up,Y_prev=Dn->Long | VALID | 732 | 0.380 | 0.283 | +0.097 | 0.556 | 0.0830 | 2.07 | 3.85e-02 |
| ETHUSD->USA500 | X=Up,Y_prev=Dn->Long | HOLDOUT | 391 | 0.340 | 0.286 | +0.054 | 0.501 | -0.0551 | -1.18 | 2.40e-01 |
| ETHUSD->GER40 | X=Up,Y_prev=Dn->Long | IS | 706 | 0.480 | 0.330 | +0.150 | 0.633 | 0.1657 | 6.98 | 6.73e-12 |
| ETHUSD->GER40 | X=Up,Y_prev=Dn->Long | VALID | 438 | 0.379 | 0.299 | +0.080 | 0.562 | 0.0707 | 2.12 | 3.46e-02 |
| ETHUSD->GER40 | X=Up,Y_prev=Dn->Long | HOLDOUT | 430 | 0.307 | 0.283 | +0.024 | 0.456 | -0.0542 | -1.28 | 2.00e-01 |
| ETHUSD->USA100 | X=Dn,Y_prev=Dn->Short | IS | 1609 | 0.487 | 0.336 | +0.151 | 0.569 | 0.1867 | 6.93 | 6.21e-12 |
| ETHUSD->USA100 | X=Dn,Y_prev=Dn->Short | VALID | 1080 | 0.376 | 0.285 | +0.091 | 0.485 | 0.0903 | 2.58 | 9.88e-03 |
| ETHUSD->USA100 | X=Dn,Y_prev=Dn->Short | HOLDOUT | 1420 | 0.358 | 0.307 | +0.051 | 0.475 | 0.0001 | 0.00 | 9.96e-01 |
| BTCUSD->EURUSD | X=Dn,Y_prev=Up->Short | IS | 1478 | 0.445 | 0.334 | +0.111 | 0.526 | 0.0683 | 2.97 | 3.01e-03 |
| BTCUSD->EURUSD | X=Dn,Y_prev=Up->Short | VALID | 951 | 0.328 | 0.284 | +0.044 | 0.401 | -0.1135 | -3.59 | 3.54e-04 |
| BTCUSD->EURUSD | X=Dn,Y_prev=Up->Short | HOLDOUT | 765 | 0.294 | 0.281 | +0.014 | 0.390 | -0.1778 | -6.53 | 1.17e-10 |
| USA100->USOIL.S | X=Dn,Y_prev=Dn->Long | IS | 1632 | 0.393 | 0.340 | +0.053 | 0.383 | -0.2021 | -9.29 | 4.73e-20 |
| USA100->USOIL.S | X=Dn,Y_prev=Dn->Long | VALID | 811 | 0.340 | 0.301 | +0.040 | 0.302 | -0.3834 | -11.48 | 2.32e-28 |
| USA100->USOIL.S | X=Dn,Y_prev=Dn->Long | HOLDOUT | 664 | 0.363 | 0.353 | +0.010 | 0.387 | -0.1722 | -5.49 | 5.87e-08 |
| ETHUSD->EURUSD | X=Up,Y_prev=Dn->Long | IS | 1394 | 0.434 | 0.332 | +0.102 | 0.490 | 0.0421 | 1.86 | 6.31e-02 |
| ETHUSD->EURUSD | X=Up,Y_prev=Dn->Long | VALID | 955 | 0.340 | 0.294 | +0.046 | 0.412 | -0.1374 | -5.01 | 6.51e-07 |
| ETHUSD->EURUSD | X=Up,Y_prev=Dn->Long | HOLDOUT | 772 | 0.310 | 0.275 | +0.034 | 0.378 | -0.1193 | -3.32 | 9.26e-04 |
| ETHUSD->XAGUSD | X=Dn,Y_prev=Up->Short | IS | 1289 | 0.426 | 0.340 | +0.085 | 0.357 | -0.1940 | -7.33 | 4.15e-13 |
| ETHUSD->XAGUSD | X=Dn,Y_prev=Up->Short | VALID | 1004 | 0.339 | 0.317 | +0.021 | 0.293 | -0.2740 | -10.20 | 2.58e-23 |
| ETHUSD->XAGUSD | X=Dn,Y_prev=Up->Short | HOLDOUT | 816 | 0.373 | 0.374 | -0.001 | 0.365 | -0.1914 | -7.39 | 3.63e-13 |
| BTCUSD->XAGUSD | X=Dn,Y_prev=Up->Short | IS | 1314 | 0.435 | 0.340 | +0.095 | 0.365 | -0.1838 | -6.94 | 6.26e-12 |
| BTCUSD->XAGUSD | X=Dn,Y_prev=Up->Short | VALID | 1029 | 0.353 | 0.317 | +0.036 | 0.299 | -0.2574 | -10.12 | 5.14e-23 |
| BTCUSD->XAGUSD | X=Dn,Y_prev=Up->Short | HOLDOUT | 835 | 0.371 | 0.374 | -0.003 | 0.370 | -0.1869 | -7.69 | 4.13e-14 |
| USA100->USA500 | X=Dn,Y_prev=Dn->Short | IS | 3265 | 0.378 | 0.336 | +0.042 | 0.468 | -0.0116 | -0.67 | 5.02e-01 |
| USA100->USA500 | X=Dn,Y_prev=Dn->Short | VALID | 1908 | 0.327 | 0.284 | +0.043 | 0.431 | -0.0523 | -2.13 | 3.35e-02 |
| USA100->USA500 | X=Dn,Y_prev=Dn->Short | HOLDOUT | 1922 | 0.347 | 0.298 | +0.049 | 0.459 | -0.0269 | -1.23 | 2.20e-01 |
| USA500->USOIL.S | X=Dn,Y_prev=Dn->Long | IS | 1743 | 0.384 | 0.340 | +0.044 | 0.375 | -0.2220 | -10.19 | 1.00e-23 |
| USA500->USOIL.S | X=Dn,Y_prev=Dn->Long | VALID | 849 | 0.344 | 0.301 | +0.043 | 0.305 | -0.3770 | -11.07 | 1.11e-26 |
| USA500->USOIL.S | X=Dn,Y_prev=Dn->Long | HOLDOUT | 613 | 0.364 | 0.353 | +0.010 | 0.383 | -0.1870 | -5.10 | 4.45e-07 |
| GER40->GBPJPY | X=Up,Y_prev=Dn->Long | IS | 594 | 0.418 | 0.342 | +0.075 | 0.468 | -0.0904 | -2.43 | 1.56e-02 |
| GER40->GBPJPY | X=Up,Y_prev=Dn->Long | VALID | 337 | 0.377 | 0.324 | +0.053 | 0.460 | -0.0799 | -1.85 | 6.56e-02 |
| GER40->GBPJPY | X=Up,Y_prev=Dn->Long | HOLDOUT | 422 | 0.322 | 0.261 | +0.061 | 0.455 | -0.1405 | -2.94 | 3.47e-03 |
| BTCUSD->GBPJPY | X=Up,Y_prev=Dn->Long | IS | 1432 | 0.433 | 0.331 | +0.102 | 0.492 | -0.0245 | -1.06 | 2.88e-01 |
| BTCUSD->GBPJPY | X=Up,Y_prev=Dn->Long | VALID | 1024 | 0.362 | 0.311 | +0.052 | 0.451 | -0.0725 | -2.86 | 4.26e-03 |
| BTCUSD->GBPJPY | X=Up,Y_prev=Dn->Long | HOLDOUT | 689 | 0.298 | 0.257 | +0.040 | 0.435 | -0.2012 | -5.25 | 2.04e-07 |
