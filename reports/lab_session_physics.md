# Session Physics & Day-of-Week Anomaly Lab (5-Year M1)

## Methodology & Cost Model
- **Symbols**: XAUUSD, GER40, USA100, USA500, BTCUSD, EURUSD, USDJPY
- **Splits (Server Time UTC+2)**: `IS < 2024-01-01`, `VALID 2024-01-01..2025-06-30`, `HOLDOUT >= 2025-07-01`.
- **Sessions**: `Asia` (`01:00..08:59`), `London` (`09:00..14:59`), `NY` (`15:00..21:59`), `Overnight` (`22:00 D .. 08:59 D+1`).
- **R-Normalization**: Causal `ATR14_D1` (shifted by 1 completed trading day).
- **Costs**: Actual entry bar `spread * point * 1.15` (15% slippage) + overnight swap when crossing `00:00` server time (`FX/Metals`: `swap * point`; `Indices/Crypto`: `swap% / 360 * entry_px`).

### Instrument Specs
| symbol | point | swap_long | swap_short | swap_model |
| --- | --- | --- | --- | --- |
| XAUUSD | 0.01000 | -73.56 | 0.00 | points |
| GER40 | 0.01000 | -4.18 | 0.00 | interest_%_pa |
| USA100 | 0.01000 | -5.83 | 0.00 | interest_%_pa |
| USA500 | 0.01000 | -1.58 | 0.00 | interest_%_pa |
| BTCUSD | 0.00100 | -8.00 | -4.00 | interest_%_pa |
| EURUSD | 0.00001 | -7.90 | 0.00 | points |
| USDJPY | 0.00100 | 0.00 | -24.50 | points |

## Test A — Unconditional Session Drift (Long & Short)

### Summary: Cells with Positive Net R Across IS, VALID, and HOLDOUT
| symbol | session | dir | n_IS | net_r_IS | net_bps_IS | t_stat_IS | n_VALID | net_r_VALID | net_bps_VALID | t_stat_VALID | n_HOLDOUT | net_r_HOLDOUT | net_bps_HOLDOUT | t_stat_HOLDOUT |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| XAUUSD | Asia | Long | 526 | +0.0043 | +0.01 | +0.42 | 386 | +0.0266 | +3.17 | +1.75 | 363 | +0.0275 | +3.76 | +1.32 |
| USA500 | Overnight | Long | 405 | +0.0016 | +0.87 | +0.11 | 293 | +0.0110 | +2.54 | +0.49 | 282 | +0.0069 | +1.00 | +0.34 |

### Full Test A Table (All Symbols x Sessions x Directions x Splits)
| symbol | session | dir | split | n | gross_r | net_r | gross_bps | net_bps | t_stat | p_val |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| XAUUSD | Asia | Long | IS | 526 | +0.0251 | +0.0043 | +2.63 | +0.01 | +0.42 | 0.6751 |
| XAUUSD | Asia | Long | VALID | 386 | +0.0386 | +0.0266 | +4.80 | +3.17 | +1.75 | 0.0816 |
| XAUUSD | Asia | Long | HOLDOUT | 363 | +0.0332 | +0.0275 | +4.87 | +3.76 | +1.32 | 0.1872 |
| XAUUSD | Asia | Short | IS | 526 | -0.0251 | -0.0459 | -2.63 | -5.25 | -4.40 | 0.0000 |
| XAUUSD | Asia | Short | VALID | 386 | -0.0386 | -0.0506 | -4.80 | -6.43 | -3.32 | 0.0010 |
| XAUUSD | Asia | Short | HOLDOUT | 363 | -0.0332 | -0.0389 | -4.87 | -5.98 | -1.87 | 0.0630 |
| XAUUSD | London | Long | IS | 526 | +0.0004 | -0.0117 | -0.09 | -1.60 | -0.91 | 0.3656 |
| XAUUSD | London | Long | VALID | 386 | +0.0287 | +0.0186 | +3.76 | +2.39 | +1.26 | 0.2079 |
| XAUUSD | London | Long | HOLDOUT | 363 | +0.0164 | +0.0116 | +4.10 | +3.16 | +0.75 | 0.4520 |
| XAUUSD | London | Short | IS | 526 | -0.0004 | -0.0126 | +0.09 | -1.43 | -0.97 | 0.3311 |
| XAUUSD | London | Short | VALID | 386 | -0.0287 | -0.0388 | -3.76 | -5.12 | -2.64 | 0.0087 |
| XAUUSD | London | Short | HOLDOUT | 363 | -0.0164 | -0.0212 | -4.10 | -5.05 | -1.37 | 0.1713 |
| XAUUSD | NY | Long | IS | 526 | +0.0005 | -0.0103 | +1.13 | -0.20 | -0.42 | 0.6724 |
| XAUUSD | NY | Long | VALID | 386 | +0.0049 | -0.0049 | +0.70 | -0.61 | -0.20 | 0.8402 |
| XAUUSD | NY | Long | HOLDOUT | 363 | -0.0200 | -0.0247 | -7.67 | -8.60 | -1.03 | 0.3032 |
| XAUUSD | NY | Short | IS | 526 | -0.0005 | -0.0113 | -1.13 | -2.47 | -0.46 | 0.6437 |
| XAUUSD | NY | Short | VALID | 386 | -0.0049 | -0.0146 | -0.70 | -2.02 | -0.61 | 0.5449 |
| XAUUSD | NY | Short | HOLDOUT | 363 | +0.0200 | +0.0153 | +7.67 | +6.75 | +0.64 | 0.5240 |
| XAUUSD | Overnight | Long | IS | 405 | +0.0307 | -0.0122 | +3.45 | -1.91 | -0.94 | 0.3489 |
| XAUUSD | Overnight | Long | VALID | 295 | +0.0642 | +0.0330 | +7.93 | +3.71 | +1.76 | 0.0786 |
| XAUUSD | Overnight | Long | HOLDOUT | 281 | +0.0331 | +0.0193 | +7.84 | +5.15 | +0.79 | 0.4329 |
| XAUUSD | Overnight | Short | IS | 405 | -0.0307 | -0.0420 | -3.45 | -4.86 | -3.21 | 0.0014 |
| XAUUSD | Overnight | Short | VALID | 295 | -0.0642 | -0.0742 | -7.93 | -9.28 | -3.95 | 0.0001 |
| XAUUSD | Overnight | Short | HOLDOUT | 281 | -0.0331 | -0.0377 | -7.84 | -8.76 | -1.54 | 0.1250 |
| GER40 | Asia | Long | IS | 63 | +0.0021 | -0.0145 | +2.13 | -1.00 | -0.41 | 0.6810 |
| GER40 | Asia | Long | VALID | 6 | NaN | NaN | NaN | NaN | NaN | NaN |
| GER40 | Asia | Long | HOLDOUT | 358 | -0.0051 | -0.0213 | -1.13 | -3.32 | -2.00 | 0.0457 |
| GER40 | Asia | Short | IS | 63 | -0.0021 | -0.0188 | -2.13 | -5.26 | -0.54 | 0.5941 |
| GER40 | Asia | Short | VALID | 6 | NaN | NaN | NaN | NaN | NaN | NaN |
| GER40 | Asia | Short | HOLDOUT | 358 | +0.0051 | -0.0110 | +1.13 | -1.05 | -1.04 | 0.2996 |
| GER40 | London | Long | IS | 522 | +0.0003 | -0.0051 | +1.33 | +0.51 | -0.26 | 0.7954 |
| GER40 | London | Long | VALID | 379 | +0.0431 | +0.0376 | +3.46 | +2.77 | +1.60 | 0.1100 |
| GER40 | London | Long | HOLDOUT | 358 | +0.0121 | +0.0074 | +3.61 | +2.96 | +0.32 | 0.7529 |
| GER40 | London | Short | IS | 522 | -0.0003 | -0.0056 | -1.33 | -2.15 | -0.29 | 0.7745 |
| GER40 | London | Short | VALID | 379 | -0.0431 | -0.0487 | -3.46 | -4.15 | -2.08 | 0.0383 |
| GER40 | London | Short | HOLDOUT | 358 | -0.0121 | -0.0169 | -3.61 | -4.25 | -0.72 | 0.4701 |
| GER40 | NY | Long | IS | 522 | +0.0218 | +0.0169 | +2.08 | +1.33 | +0.89 | 0.3724 |
| GER40 | NY | Long | VALID | 379 | +0.0165 | +0.0115 | +5.47 | +4.87 | +0.49 | 0.6253 |
| GER40 | NY | Long | HOLDOUT | 358 | -0.0036 | -0.0079 | -1.03 | -1.59 | -0.36 | 0.7204 |
| GER40 | NY | Short | IS | 522 | -0.0218 | -0.0266 | -2.08 | -2.83 | -1.41 | 0.1600 |
| GER40 | NY | Short | VALID | 379 | -0.0165 | -0.0215 | -5.47 | -6.06 | -0.92 | 0.3597 |
| GER40 | NY | Short | HOLDOUT | 358 | +0.0036 | -0.0006 | +1.03 | +0.46 | -0.03 | 0.9769 |
| GER40 | Overnight | Long | IS | 49 | -0.0511 | -0.0620 | -7.90 | -9.90 | -1.03 | 0.3087 |
| GER40 | Overnight | Long | VALID | 5 | NaN | NaN | NaN | NaN | NaN | NaN |
| GER40 | Overnight | Long | HOLDOUT | 283 | -0.0087 | -0.0218 | -0.57 | -2.29 | -1.32 | 0.1887 |
| GER40 | Overnight | Short | IS | 49 | +0.0511 | +0.0466 | +7.90 | +7.05 | +0.77 | 0.4422 |
| GER40 | Overnight | Short | VALID | 5 | NaN | NaN | NaN | NaN | NaN | NaN |
| GER40 | Overnight | Short | HOLDOUT | 283 | +0.0087 | +0.0045 | +0.57 | +0.00 | +0.27 | 0.7869 |
| USA100 | Asia | Long | IS | 526 | +0.0018 | -0.0071 | +0.73 | -1.30 | -0.91 | 0.3624 |
| USA100 | Asia | Long | VALID | 386 | +0.0257 | +0.0190 | +4.24 | +3.15 | +1.56 | 0.1185 |
| USA100 | Asia | Long | HOLDOUT | 364 | +0.0140 | +0.0082 | +2.31 | +1.39 | +0.57 | 0.5668 |
| USA100 | Asia | Short | IS | 526 | -0.0018 | -0.0106 | -0.73 | -2.75 | -1.37 | 0.1716 |
| USA100 | Asia | Short | VALID | 386 | -0.0257 | -0.0323 | -4.24 | -5.32 | -2.66 | 0.0081 |
| USA100 | Asia | Short | HOLDOUT | 364 | -0.0140 | -0.0198 | -2.31 | -3.24 | -1.37 | 0.1707 |
| USA100 | London | Long | IS | 527 | -0.0020 | -0.0085 | -0.43 | -1.87 | -0.85 | 0.3981 |
| USA100 | London | Long | VALID | 386 | +0.0106 | +0.0051 | +1.85 | +0.93 | +0.44 | 0.6587 |
| USA100 | London | Long | HOLDOUT | 363 | +0.0138 | +0.0085 | +2.41 | +1.57 | +0.65 | 0.5144 |
| USA100 | London | Short | IS | 527 | +0.0020 | -0.0046 | +0.43 | -1.00 | -0.45 | 0.6497 |
| USA100 | London | Short | VALID | 386 | -0.0106 | -0.0161 | -1.85 | -2.76 | -1.40 | 0.1622 |
| USA100 | London | Short | HOLDOUT | 363 | -0.0138 | -0.0190 | -2.41 | -3.25 | -1.45 | 0.1469 |
| USA100 | NY | Long | IS | 527 | +0.0170 | +0.0107 | +1.91 | +0.52 | +0.45 | 0.6510 |
| USA100 | NY | Long | VALID | 386 | -0.0036 | -0.0089 | +2.68 | +1.81 | -0.30 | 0.7644 |
| USA100 | NY | Long | HOLDOUT | 364 | -0.0103 | -0.0155 | -2.07 | -2.91 | -0.54 | 0.5870 |
| USA100 | NY | Short | IS | 527 | -0.0170 | -0.0232 | -1.91 | -3.31 | -0.98 | 0.3278 |
| USA100 | NY | Short | VALID | 386 | +0.0036 | -0.0016 | -2.68 | -3.56 | -0.05 | 0.9562 |
| USA100 | NY | Short | HOLDOUT | 364 | +0.0103 | +0.0051 | +2.07 | +1.24 | +0.18 | 0.8592 |
| USA100 | Overnight | Long | IS | 405 | +0.0076 | -0.0065 | +1.84 | -1.17 | -0.45 | 0.6533 |
| USA100 | Overnight | Long | VALID | 293 | +0.0288 | +0.0136 | +5.70 | +3.21 | +0.66 | 0.5068 |
| USA100 | Overnight | Long | HOLDOUT | 282 | +0.0287 | +0.0134 | +4.15 | +1.70 | +0.63 | 0.5321 |
| USA100 | Overnight | Short | IS | 405 | -0.0076 | -0.0138 | -1.84 | -3.23 | -0.96 | 0.3372 |
| USA100 | Overnight | Short | VALID | 293 | -0.0288 | -0.0340 | -5.70 | -6.57 | -1.66 | 0.0986 |
| USA100 | Overnight | Short | HOLDOUT | 282 | -0.0287 | -0.0338 | -4.15 | -4.98 | -1.57 | 0.1172 |
| USA500 | Asia | Long | IS | 526 | +0.0052 | -0.0037 | +0.82 | -0.43 | -0.44 | 0.6576 |
| USA500 | Asia | Long | VALID | 386 | +0.0253 | +0.0127 | +3.29 | +1.88 | +1.08 | 0.2810 |
| USA500 | Asia | Long | HOLDOUT | 364 | +0.0102 | +0.0024 | +1.55 | +0.68 | +0.17 | 0.8632 |
| USA500 | Asia | Short | IS | 526 | -0.0052 | -0.0141 | -0.82 | -2.08 | -1.69 | 0.0919 |
| USA500 | Asia | Short | VALID | 386 | -0.0253 | -0.0380 | -3.29 | -4.71 | -3.23 | 0.0013 |
| USA500 | Asia | Short | HOLDOUT | 364 | -0.0102 | -0.0180 | -1.55 | -2.42 | -1.32 | 0.1875 |
| USA500 | London | Long | IS | 527 | -0.0035 | -0.0107 | -0.19 | -1.21 | -0.96 | 0.3375 |
| USA500 | London | Long | VALID | 386 | +0.0119 | +0.0033 | +1.30 | +0.30 | +0.26 | 0.7926 |
| USA500 | London | Long | HOLDOUT | 363 | +0.0200 | +0.0125 | +2.58 | +1.75 | +0.95 | 0.3426 |
| USA500 | London | Short | IS | 527 | +0.0035 | -0.0036 | +0.19 | -0.84 | -0.32 | 0.7463 |
| USA500 | London | Short | VALID | 386 | -0.0119 | -0.0205 | -1.30 | -2.31 | -1.65 | 0.1003 |
| USA500 | London | Short | HOLDOUT | 363 | -0.0200 | -0.0275 | -2.58 | -3.41 | -2.09 | 0.0369 |
| USA500 | NY | Long | IS | 527 | +0.0089 | +0.0029 | +0.35 | -0.56 | +0.12 | 0.9015 |
| USA500 | NY | Long | VALID | 386 | +0.0046 | -0.0031 | +3.26 | +2.36 | -0.10 | 0.9168 |
| USA500 | NY | Long | HOLDOUT | 364 | -0.0053 | -0.0127 | -0.38 | -1.20 | -0.43 | 0.6672 |
| USA500 | NY | Short | IS | 527 | -0.0089 | -0.0150 | -0.35 | -1.26 | -0.64 | 0.5222 |
| USA500 | NY | Short | VALID | 386 | -0.0046 | -0.0122 | -3.26 | -4.17 | -0.41 | 0.6810 |
| USA500 | NY | Short | HOLDOUT | 364 | +0.0053 | -0.0022 | +0.38 | -0.45 | -0.07 | 0.9416 |
| USA500 | Overnight | Long | IS | 405 | +0.0105 | +0.0016 | +2.21 | +0.87 | +0.11 | 0.9146 |
| USA500 | Overnight | Long | VALID | 293 | +0.0223 | +0.0110 | +3.88 | +2.54 | +0.49 | 0.6210 |
| USA500 | Overnight | Long | HOLDOUT | 282 | +0.0182 | +0.0069 | +2.26 | +1.00 | +0.34 | 0.7354 |
| USA500 | Overnight | Short | IS | 405 | -0.0105 | -0.0165 | -2.21 | -3.11 | -1.10 | 0.2707 |
| USA500 | Overnight | Short | VALID | 293 | -0.0223 | -0.0299 | -3.88 | -4.78 | -1.35 | 0.1779 |
| USA500 | Overnight | Short | HOLDOUT | 282 | -0.0182 | -0.0256 | -2.26 | -3.08 | -1.26 | 0.2082 |
| BTCUSD | Asia | Long | IS | 752 | +0.0007 | -0.0029 | -4.41 | -5.78 | -0.23 | 0.8207 |
| BTCUSD | Asia | Long | VALID | 547 | +0.0109 | -0.0006 | +3.53 | -0.53 | -0.04 | 0.9679 |
| BTCUSD | Asia | Long | HOLDOUT | 513 | -0.0150 | -0.0530 | -6.65 | -18.06 | -3.50 | 0.0005 |
| BTCUSD | Asia | Short | IS | 752 | -0.0007 | -0.0043 | +4.41 | +3.04 | -0.34 | 0.7345 |
| BTCUSD | Asia | Short | VALID | 547 | -0.0109 | -0.0224 | -3.53 | -7.60 | -1.50 | 0.1339 |
| BTCUSD | Asia | Short | HOLDOUT | 513 | +0.0150 | -0.0231 | +6.65 | -4.76 | -1.52 | 0.1290 |
| BTCUSD | London | Long | IS | 750 | +0.0099 | +0.0063 | +4.63 | +3.27 | +0.65 | 0.5166 |
| BTCUSD | London | Long | VALID | 547 | +0.0181 | +0.0084 | +7.07 | +3.61 | +0.72 | 0.4723 |
| BTCUSD | London | Long | HOLDOUT | 512 | +0.0069 | -0.0209 | +2.24 | -6.14 | -1.74 | 0.0818 |
| BTCUSD | London | Short | IS | 750 | -0.0099 | -0.0135 | -4.63 | -6.00 | -1.39 | 0.1638 |
| BTCUSD | London | Short | VALID | 547 | -0.0181 | -0.0278 | -7.07 | -10.54 | -2.37 | 0.0179 |
| BTCUSD | London | Short | HOLDOUT | 512 | -0.0069 | -0.0346 | -2.24 | -10.62 | -2.89 | 0.0040 |
| BTCUSD | NY | Long | IS | 751 | -0.0069 | -0.0105 | -5.76 | -7.13 | -0.59 | 0.5532 |
| BTCUSD | NY | Long | VALID | 547 | +0.0044 | -0.0051 | +2.61 | -0.80 | -0.25 | 0.8034 |
| BTCUSD | NY | Long | HOLDOUT | 512 | -0.0249 | -0.0513 | -9.54 | -17.51 | -2.40 | 0.0168 |
| BTCUSD | NY | Short | IS | 751 | +0.0069 | +0.0033 | +5.76 | +4.40 | +0.19 | 0.8529 |
| BTCUSD | NY | Short | VALID | 547 | -0.0044 | -0.0139 | -2.61 | -6.02 | -0.67 | 0.5003 |
| BTCUSD | NY | Short | HOLDOUT | 512 | +0.0249 | -0.0016 | +9.54 | +1.56 | -0.07 | 0.9424 |
| BTCUSD | Overnight | Long | IS | 751 | +0.0162 | +0.0065 | +3.14 | -0.43 | +0.37 | 0.7110 |
| BTCUSD | Overnight | Long | VALID | 547 | +0.0319 | +0.0164 | +11.10 | +5.48 | +0.91 | 0.3645 |
| BTCUSD | Overnight | Long | HOLDOUT | 511 | +0.0023 | -0.0316 | -1.71 | -11.92 | -1.72 | 0.0853 |
| BTCUSD | Overnight | Short | IS | 751 | -0.0162 | -0.0229 | -3.14 | -5.60 | -1.30 | 0.1929 |
| BTCUSD | Overnight | Short | VALID | 547 | -0.0319 | -0.0443 | -11.10 | -15.60 | -2.46 | 0.0143 |
| BTCUSD | Overnight | Short | HOLDOUT | 511 | -0.0023 | -0.0325 | +1.71 | -7.38 | -1.77 | 0.0780 |
| EURUSD | Asia | Long | IS | 530 | +0.0120 | -0.0122 | +1.14 | -0.77 | -1.37 | 0.1711 |
| EURUSD | Asia | Long | VALID | 388 | +0.0252 | -0.0200 | +2.46 | -0.43 | -1.32 | 0.1862 |
| EURUSD | Asia | Long | HOLDOUT | 364 | +0.0249 | -0.0308 | +1.31 | -1.74 | -2.27 | 0.0237 |
| EURUSD | Asia | Short | IS | 530 | -0.0120 | -0.0361 | -1.14 | -3.05 | -4.09 | 0.0000 |
| EURUSD | Asia | Short | VALID | 388 | -0.0252 | -0.0704 | -2.46 | -5.34 | -4.66 | 0.0000 |
| EURUSD | Asia | Short | HOLDOUT | 364 | -0.0249 | -0.0806 | -1.31 | -4.36 | -5.86 | 0.0000 |
| EURUSD | London | Long | IS | 530 | -0.0195 | -0.0369 | -1.62 | -3.02 | -2.30 | 0.0219 |
| EURUSD | London | Long | VALID | 388 | -0.0043 | -0.0312 | -0.25 | -1.94 | -1.72 | 0.0857 |
| EURUSD | London | Long | HOLDOUT | 364 | -0.0296 | -0.0591 | -1.72 | -3.33 | -3.25 | 0.0013 |
| EURUSD | London | Short | IS | 530 | +0.0195 | +0.0021 | +1.62 | +0.23 | +0.13 | 0.8937 |
| EURUSD | London | Short | VALID | 388 | +0.0043 | -0.0226 | +0.25 | -1.44 | -1.24 | 0.2141 |
| EURUSD | London | Short | HOLDOUT | 364 | +0.0296 | +0.0000 | +1.72 | +0.11 | +0.00 | 0.9997 |
| EURUSD | NY | Long | IS | 530 | +0.0147 | -0.0023 | +1.51 | +0.15 | -0.10 | 0.9181 |
| EURUSD | NY | Long | VALID | 388 | +0.0107 | -0.0156 | +0.64 | -1.01 | -0.64 | 0.5254 |
| EURUSD | NY | Long | HOLDOUT | 364 | -0.0091 | -0.0391 | -0.19 | -1.83 | -1.65 | 0.1005 |
| EURUSD | NY | Short | IS | 530 | -0.0147 | -0.0317 | -1.51 | -2.88 | -1.43 | 0.1531 |
| EURUSD | NY | Short | VALID | 388 | -0.0107 | -0.0371 | -0.64 | -2.29 | -1.51 | 0.1316 |
| EURUSD | NY | Short | HOLDOUT | 364 | +0.0091 | -0.0208 | +0.19 | -1.44 | -0.88 | 0.3799 |
| EURUSD | Overnight | Long | IS | 423 | +0.0046 | -0.0217 | +0.64 | -1.47 | -2.04 | 0.0424 |
| EURUSD | Overnight | Long | VALID | 308 | -0.0006 | -0.0392 | +0.23 | -2.18 | -2.10 | 0.0361 |
| EURUSD | Overnight | Long | HOLDOUT | 288 | -0.0008 | -0.0433 | +0.08 | -2.24 | -2.78 | 0.0058 |
| EURUSD | Overnight | Short | IS | 423 | -0.0046 | -0.0216 | -0.64 | -2.01 | -2.03 | 0.0432 |
| EURUSD | Overnight | Short | VALID | 308 | +0.0006 | -0.0262 | -0.23 | -1.92 | -1.41 | 0.1590 |
| EURUSD | Overnight | Short | HOLDOUT | 288 | +0.0008 | -0.0293 | -0.08 | -1.73 | -1.88 | 0.0611 |
| USDJPY | Asia | Long | IS | 530 | +0.0354 | +0.0091 | +2.24 | -0.03 | +0.61 | 0.5409 |
| USDJPY | Asia | Long | VALID | 388 | +0.0168 | -0.0140 | +0.76 | -2.01 | -0.72 | 0.4717 |
| USDJPY | Asia | Long | HOLDOUT | 364 | +0.0298 | -0.0106 | +1.97 | -0.73 | -0.58 | 0.5601 |
| USDJPY | Asia | Short | IS | 530 | -0.0354 | -0.0618 | -2.24 | -4.51 | -4.11 | 0.0000 |
| USDJPY | Asia | Short | VALID | 388 | -0.0168 | -0.0476 | -0.76 | -3.53 | -2.45 | 0.0149 |
| USDJPY | Asia | Short | HOLDOUT | 364 | -0.0298 | -0.0702 | -1.97 | -4.67 | -3.85 | 0.0001 |
| USDJPY | London | Long | IS | 530 | +0.0091 | -0.0087 | +0.63 | -0.91 | -0.57 | 0.5668 |
| USDJPY | London | Long | VALID | 388 | +0.0141 | -0.0045 | +1.48 | -0.17 | -0.26 | 0.7933 |
| USDJPY | London | Long | HOLDOUT | 364 | +0.0073 | -0.0189 | +1.51 | -0.20 | -0.83 | 0.4054 |
| USDJPY | London | Short | IS | 530 | -0.0091 | -0.0269 | -0.63 | -2.16 | -1.78 | 0.0756 |
| USDJPY | London | Short | VALID | 388 | -0.0141 | -0.0327 | -1.48 | -3.14 | -1.89 | 0.0597 |
| USDJPY | London | Short | HOLDOUT | 364 | -0.0073 | -0.0336 | -1.51 | -3.22 | -1.49 | 0.1382 |
| USDJPY | NY | Long | IS | 530 | +0.0136 | -0.0037 | +1.30 | -0.20 | -0.17 | 0.8655 |
| USDJPY | NY | Long | VALID | 388 | +0.0117 | -0.0061 | +0.86 | -0.72 | -0.27 | 0.7846 |
| USDJPY | NY | Long | HOLDOUT | 364 | +0.0069 | -0.0192 | +0.64 | -1.06 | -0.70 | 0.4825 |
| USDJPY | NY | Short | IS | 530 | -0.0136 | -0.0310 | -1.30 | -2.80 | -1.42 | 0.1563 |
| USDJPY | NY | Short | VALID | 388 | -0.0117 | -0.0295 | -0.86 | -2.45 | -1.31 | 0.1895 |
| USDJPY | NY | Short | HOLDOUT | 364 | -0.0069 | -0.0329 | -0.64 | -2.34 | -1.20 | 0.2292 |
| USDJPY | Overnight | Long | IS | 423 | +0.0191 | +0.0017 | +0.62 | -0.87 | +0.09 | 0.9247 |
| USDJPY | Overnight | Long | VALID | 308 | -0.0029 | -0.0212 | -0.16 | -1.79 | -0.88 | 0.3803 |
| USDJPY | Overnight | Long | HOLDOUT | 288 | +0.0035 | -0.0232 | +0.16 | -1.57 | -0.99 | 0.3230 |
| USDJPY | Overnight | Short | IS | 423 | -0.0191 | -0.0576 | -0.62 | -3.94 | -3.10 | 0.0020 |
| USDJPY | Overnight | Short | VALID | 308 | +0.0029 | -0.0339 | +0.16 | -3.10 | -1.41 | 0.1605 |
| USDJPY | Overnight | Short | HOLDOUT | 288 | -0.0035 | -0.0545 | -0.16 | -3.47 | -2.32 | 0.0210 |

## Test B — Session-to-Session Physics (|Prior Session| > IS p75)

### Transitions with Positive Net R Across IS, VALID, and HOLDOUT
| symbol | transition | mode | p75_is_r | n_IS | net_r_IS | t_stat_IS | n_VALID | net_r_VALID | t_stat_VALID | n_HOLDOUT | net_r_HOLDOUT | t_stat_HOLDOUT |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GER40 | NY->NextAsiaLon | Continue | 0.445 | 104 | +0.0815 | +1.84 | 86 | +0.0125 | +0.23 | 75 | +0.0866 | +1.57 |
| EURUSD | London->NY | Fade | 0.391 | 133 | +0.0167 | +0.38 | 81 | +0.0087 | +0.16 | 90 | +0.0091 | +0.18 |
| USA100 | London->NY | Continue | 0.240 | 132 | +0.0161 | +0.36 | 80 | +0.0795 | +1.11 | 95 | +0.0512 | +0.91 |
| XAUUSD | NY->NextAsiaLon | Fade | 0.560 | 105 | +0.0051 | +0.14 | 50 | +0.0185 | +0.30 | 46 | +0.0133 | +0.15 |

### Full Test B Table
| symbol | transition | p75_is_r | mode | split | n | gross_r | net_r | gross_bps | net_bps | t_stat | p_val |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| XAUUSD | Asia->London | 0.256 | Continue | IS | 132 | -0.0179 | -0.0304 | -2.51 | -4.03 | -0.95 | 0.3455 |
| XAUUSD | Asia->London | 0.256 | Continue | VALID | 132 | +0.0254 | +0.0160 | +4.82 | +3.51 | +0.61 | 0.5410 |
| XAUUSD | Asia->London | 0.256 | Continue | HOLDOUT | 155 | -0.0004 | -0.0053 | -3.12 | -4.08 | -0.19 | 0.8481 |
| XAUUSD | Asia->London | 0.256 | Fade | IS | 132 | +0.0179 | +0.0055 | +2.51 | +1.00 | +0.17 | 0.8654 |
| XAUUSD | Asia->London | 0.256 | Fade | VALID | 132 | -0.0254 | -0.0348 | -4.82 | -6.13 | -1.33 | 0.1852 |
| XAUUSD | Asia->London | 0.256 | Fade | HOLDOUT | 155 | +0.0004 | -0.0045 | +3.12 | +2.16 | -0.16 | 0.8710 |
| XAUUSD | London->NY | 0.301 | Continue | IS | 132 | -0.0010 | -0.0117 | -0.08 | -1.38 | -0.20 | 0.8400 |
| XAUUSD | London->NY | 0.301 | Continue | VALID | 99 | +0.0295 | +0.0191 | +4.52 | +3.18 | +0.41 | 0.6820 |
| XAUUSD | London->NY | 0.301 | Continue | HOLDOUT | 78 | +0.0704 | +0.0654 | +13.57 | +12.63 | +1.11 | 0.2707 |
| XAUUSD | London->NY | 0.301 | Fade | IS | 132 | +0.0010 | -0.0097 | +0.08 | -1.22 | -0.17 | 0.8665 |
| XAUUSD | London->NY | 0.301 | Fade | VALID | 99 | -0.0295 | -0.0398 | -4.52 | -5.87 | -0.85 | 0.3952 |
| XAUUSD | London->NY | 0.301 | Fade | HOLDOUT | 78 | -0.0704 | -0.0753 | -13.57 | -14.50 | -1.28 | 0.2051 |
| XAUUSD | NY->NextAsiaLon | 0.560 | Continue | IS | 105 | -0.0258 | -0.0465 | -3.38 | -5.92 | -1.28 | 0.2041 |
| XAUUSD | NY->NextAsiaLon | 0.560 | Continue | VALID | 50 | -0.0304 | -0.0423 | -6.33 | -7.95 | -0.70 | 0.4875 |
| XAUUSD | NY->NextAsiaLon | 0.560 | Continue | HOLDOUT | 46 | -0.0194 | -0.0255 | -7.22 | -8.34 | -0.29 | 0.7723 |
| XAUUSD | NY->NextAsiaLon | 0.560 | Fade | IS | 105 | +0.0258 | +0.0051 | +3.38 | +0.84 | +0.14 | 0.8884 |
| XAUUSD | NY->NextAsiaLon | 0.560 | Fade | VALID | 50 | +0.0304 | +0.0185 | +6.33 | +4.70 | +0.30 | 0.7621 |
| XAUUSD | NY->NextAsiaLon | 0.560 | Fade | HOLDOUT | 46 | +0.0194 | +0.0133 | +7.22 | +6.11 | +0.15 | 0.8799 |
| GER40 | Asia->London | 0.284 | Continue | IS | 16 | -0.1628 | -0.1677 | -44.65 | -45.51 | -1.33 | 0.2022 |
| GER40 | Asia->London | 0.284 | Continue | VALID | 1 | NaN | NaN | NaN | NaN | NaN | NaN |
| GER40 | Asia->London | 0.284 | Continue | HOLDOUT | 44 | +0.0223 | +0.0175 | -4.50 | -5.13 | +0.18 | 0.8554 |
| GER40 | Asia->London | 0.284 | Fade | IS | 16 | +0.1628 | +0.1580 | +44.65 | +43.80 | +1.26 | 0.2284 |
| GER40 | Asia->London | 0.284 | Fade | VALID | 1 | NaN | NaN | NaN | NaN | NaN | NaN |
| GER40 | Asia->London | 0.284 | Fade | HOLDOUT | 44 | -0.0223 | -0.0271 | +4.50 | +3.86 | -0.28 | 0.7781 |
| GER40 | London->NY | 0.462 | Continue | IS | 131 | -0.0151 | -0.0201 | -0.94 | -1.69 | -0.51 | 0.6131 |
| GER40 | London->NY | 0.462 | Continue | VALID | 111 | -0.0399 | -0.0451 | -4.78 | -5.38 | -1.06 | 0.2914 |
| GER40 | London->NY | 0.462 | Continue | HOLDOUT | 86 | +0.0872 | +0.0828 | +11.60 | +11.03 | +1.57 | 0.1201 |
| GER40 | London->NY | 0.462 | Fade | IS | 131 | +0.0151 | +0.0101 | +0.94 | +0.19 | +0.25 | 0.7992 |
| GER40 | London->NY | 0.462 | Fade | VALID | 111 | +0.0399 | +0.0347 | +4.78 | +4.18 | +0.81 | 0.4169 |
| GER40 | London->NY | 0.462 | Fade | HOLDOUT | 86 | -0.0872 | -0.0916 | -11.60 | -12.17 | -1.74 | 0.0862 |
| GER40 | NY->NextAsiaLon | 0.445 | Continue | IS | 104 | +0.0880 | +0.0815 | +10.32 | +9.20 | +1.84 | 0.0690 |
| GER40 | NY->NextAsiaLon | 0.445 | Continue | VALID | 86 | +0.0182 | +0.0125 | +2.81 | +2.07 | +0.23 | 0.8204 |
| GER40 | NY->NextAsiaLon | 0.445 | Continue | HOLDOUT | 75 | +0.1020 | +0.0866 | +15.12 | +13.01 | +1.57 | 0.1203 |
| GER40 | NY->NextAsiaLon | 0.445 | Fade | IS | 104 | -0.0880 | -0.0945 | -10.32 | -11.44 | -2.13 | 0.0359 |
| GER40 | NY->NextAsiaLon | 0.445 | Fade | VALID | 86 | -0.0182 | -0.0239 | -2.81 | -3.54 | -0.44 | 0.6630 |
| GER40 | NY->NextAsiaLon | 0.445 | Fade | HOLDOUT | 75 | -0.1020 | -0.1175 | -15.12 | -17.22 | -2.13 | 0.0361 |
| USA100 | Asia->London | 0.182 | Continue | IS | 132 | -0.0362 | -0.0424 | -6.42 | -7.86 | -1.80 | 0.0740 |
| USA100 | Asia->London | 0.182 | Continue | VALID | 120 | +0.0163 | +0.0108 | +1.69 | +0.78 | +0.48 | 0.6353 |
| USA100 | Asia->London | 0.182 | Continue | HOLDOUT | 170 | -0.0013 | -0.0064 | -0.49 | -1.32 | -0.32 | 0.7506 |
| USA100 | Asia->London | 0.182 | Fade | IS | 132 | +0.0362 | +0.0299 | +6.42 | +4.98 | +1.27 | 0.2070 |
| USA100 | Asia->London | 0.182 | Fade | VALID | 120 | -0.0163 | -0.0218 | -1.69 | -2.61 | -0.96 | 0.3406 |
| USA100 | Asia->London | 0.182 | Fade | HOLDOUT | 170 | +0.0013 | -0.0038 | +0.49 | -0.34 | -0.19 | 0.8507 |
| USA100 | London->NY | 0.240 | Continue | IS | 132 | +0.0222 | +0.0161 | +7.13 | +5.75 | +0.36 | 0.7179 |
| USA100 | London->NY | 0.240 | Continue | VALID | 80 | +0.0849 | +0.0795 | +13.45 | +12.57 | +1.11 | 0.2715 |
| USA100 | London->NY | 0.240 | Continue | HOLDOUT | 95 | +0.0565 | +0.0512 | +12.02 | +11.18 | +0.91 | 0.3642 |
| USA100 | London->NY | 0.240 | Fade | IS | 132 | -0.0222 | -0.0284 | -7.13 | -8.51 | -0.64 | 0.5232 |
| USA100 | London->NY | 0.240 | Fade | VALID | 80 | -0.0849 | -0.0903 | -13.45 | -14.33 | -1.26 | 0.2120 |
| USA100 | London->NY | 0.240 | Fade | HOLDOUT | 95 | -0.0565 | -0.0619 | -12.02 | -12.86 | -1.10 | 0.2724 |
| USA100 | NY->NextAsiaLon | 0.585 | Continue | IS | 105 | +0.0799 | +0.0712 | +18.41 | +16.45 | +2.59 | 0.0111 |
| USA100 | NY->NextAsiaLon | 0.585 | Continue | VALID | 76 | +0.0037 | -0.0028 | +2.05 | +0.98 | -0.08 | 0.9340 |
| USA100 | NY->NextAsiaLon | 0.585 | Continue | HOLDOUT | 69 | +0.1110 | +0.1052 | +17.43 | +16.48 | +2.23 | 0.0290 |
| USA100 | NY->NextAsiaLon | 0.585 | Fade | IS | 105 | -0.0799 | -0.0887 | -18.41 | -20.36 | -3.23 | 0.0017 |
| USA100 | NY->NextAsiaLon | 0.585 | Fade | VALID | 76 | -0.0037 | -0.0103 | -2.05 | -3.12 | -0.30 | 0.7648 |
| USA100 | NY->NextAsiaLon | 0.585 | Fade | HOLDOUT | 69 | -0.1110 | -0.1169 | -17.43 | -18.38 | -2.48 | 0.0157 |
| USA500 | Asia->London | 0.189 | Continue | IS | 132 | -0.0476 | -0.0537 | -7.05 | -7.98 | -2.04 | 0.0437 |
| USA500 | Asia->London | 0.189 | Continue | VALID | 101 | +0.0253 | +0.0172 | +2.97 | +2.00 | +0.64 | 0.5235 |
| USA500 | Asia->London | 0.189 | Continue | HOLDOUT | 148 | -0.0358 | -0.0432 | -4.25 | -5.08 | -1.89 | 0.0609 |
| USA500 | Asia->London | 0.189 | Fade | IS | 132 | +0.0476 | +0.0414 | +7.05 | +6.12 | +1.57 | 0.1195 |
| USA500 | Asia->London | 0.189 | Fade | VALID | 101 | -0.0253 | -0.0335 | -2.97 | -3.94 | -1.25 | 0.2154 |
| USA500 | Asia->London | 0.189 | Fade | HOLDOUT | 148 | +0.0358 | +0.0283 | +4.25 | +3.42 | +1.23 | 0.2191 |
| USA500 | London->NY | 0.255 | Continue | IS | 132 | +0.0207 | +0.0147 | +6.98 | +6.09 | +0.33 | 0.7437 |
| USA500 | London->NY | 0.255 | Continue | VALID | 86 | -0.0241 | -0.0323 | -1.67 | -2.59 | -0.44 | 0.6589 |
| USA500 | London->NY | 0.255 | Continue | HOLDOUT | 84 | +0.1050 | +0.0975 | +12.20 | +11.38 | +1.60 | 0.1134 |
| USA500 | London->NY | 0.255 | Fade | IS | 132 | -0.0207 | -0.0266 | -6.98 | -7.88 | -0.59 | 0.5552 |
| USA500 | London->NY | 0.255 | Fade | VALID | 86 | +0.0241 | +0.0159 | +1.67 | +0.76 | +0.22 | 0.8271 |
| USA500 | London->NY | 0.255 | Fade | HOLDOUT | 84 | -0.1050 | -0.1125 | -12.20 | -13.03 | -1.85 | 0.0686 |
| USA500 | NY->NextAsiaLon | 0.552 | Continue | IS | 105 | +0.0702 | +0.0613 | +13.73 | +12.46 | +2.12 | 0.0366 |
| USA500 | NY->NextAsiaLon | 0.552 | Continue | VALID | 82 | -0.0098 | -0.0237 | +0.79 | -0.74 | -0.50 | 0.6171 |
| USA500 | NY->NextAsiaLon | 0.552 | Continue | HOLDOUT | 72 | +0.0519 | +0.0438 | +7.36 | +6.48 | +0.99 | 0.3255 |
| USA500 | NY->NextAsiaLon | 0.552 | Fade | IS | 105 | -0.0702 | -0.0791 | -13.73 | -15.01 | -2.76 | 0.0068 |
| USA500 | NY->NextAsiaLon | 0.552 | Fade | VALID | 82 | +0.0098 | -0.0041 | -0.79 | -2.31 | -0.09 | 0.9314 |
| USA500 | NY->NextAsiaLon | 0.552 | Fade | HOLDOUT | 72 | -0.0519 | -0.0600 | -7.36 | -8.24 | -1.36 | 0.1791 |
| BTCUSD | Asia->London | 0.254 | Continue | IS | 188 | -0.0003 | -0.0039 | -4.57 | -5.94 | -0.19 | 0.8471 |
| BTCUSD | Asia->London | 0.254 | Continue | VALID | 170 | +0.0052 | -0.0053 | -3.46 | -7.24 | -0.24 | 0.8114 |
| BTCUSD | Asia->London | 0.254 | Continue | HOLDOUT | 167 | +0.0187 | -0.0095 | +7.42 | -1.19 | -0.42 | 0.6758 |
| BTCUSD | Asia->London | 0.254 | Fade | IS | 188 | +0.0003 | -0.0033 | +4.57 | +3.20 | -0.16 | 0.8714 |
| BTCUSD | Asia->London | 0.254 | Fade | VALID | 170 | -0.0052 | -0.0158 | +3.46 | -0.31 | -0.71 | 0.4788 |
| BTCUSD | Asia->London | 0.254 | Fade | HOLDOUT | 167 | -0.0187 | -0.0469 | -7.42 | -16.02 | -2.07 | 0.0400 |
| BTCUSD | London->NY | 0.234 | Continue | IS | 188 | -0.0538 | -0.0573 | -24.99 | -26.28 | -1.28 | 0.2011 |
| BTCUSD | London->NY | 0.234 | Continue | VALID | 152 | +0.0391 | +0.0291 | +12.61 | +9.11 | +0.68 | 0.4948 |
| BTCUSD | London->NY | 0.234 | Continue | HOLDOUT | 148 | +0.0883 | +0.0604 | +21.70 | +13.63 | +1.24 | 0.2165 |
| BTCUSD | London->NY | 0.234 | Fade | IS | 188 | +0.0538 | +0.0503 | +24.99 | +23.70 | +1.12 | 0.2621 |
| BTCUSD | London->NY | 0.234 | Fade | VALID | 152 | -0.0391 | -0.0492 | -12.61 | -16.10 | -1.16 | 0.2488 |
| BTCUSD | London->NY | 0.234 | Fade | HOLDOUT | 148 | -0.0883 | -0.1163 | -21.70 | -29.78 | -2.38 | 0.0186 |
| BTCUSD | NY->NextAsiaLon | 0.415 | Continue | IS | 188 | +0.0495 | +0.0458 | +8.45 | +7.08 | +1.25 | 0.2133 |
| BTCUSD | NY->NextAsiaLon | 0.415 | Continue | VALID | 166 | +0.0099 | -0.0017 | +6.02 | +1.94 | -0.04 | 0.9689 |
| BTCUSD | NY->NextAsiaLon | 0.415 | Continue | HOLDOUT | 153 | +0.0022 | -0.0361 | +1.69 | -9.62 | -0.99 | 0.3215 |
| BTCUSD | NY->NextAsiaLon | 0.415 | Fade | IS | 188 | -0.0495 | -0.0531 | -8.45 | -9.82 | -1.44 | 0.1507 |
| BTCUSD | NY->NextAsiaLon | 0.415 | Fade | VALID | 166 | -0.0099 | -0.0215 | -6.02 | -10.09 | -0.51 | 0.6142 |
| BTCUSD | NY->NextAsiaLon | 0.415 | Fade | HOLDOUT | 153 | -0.0022 | -0.0405 | -1.69 | -12.99 | -1.10 | 0.2723 |
| EURUSD | Asia->London | 0.228 | Continue | IS | 133 | -0.0350 | -0.0518 | -3.43 | -4.80 | -1.61 | 0.1101 |
| EURUSD | Asia->London | 0.228 | Continue | VALID | 107 | -0.0213 | -0.0467 | -0.91 | -2.60 | -1.25 | 0.2133 |
| EURUSD | Asia->London | 0.228 | Continue | HOLDOUT | 107 | -0.0162 | -0.0459 | -1.56 | -3.17 | -1.17 | 0.2444 |
| EURUSD | Asia->London | 0.228 | Fade | IS | 133 | +0.0350 | +0.0183 | +3.43 | +2.06 | +0.57 | 0.5713 |
| EURUSD | Asia->London | 0.228 | Fade | VALID | 107 | +0.0213 | -0.0042 | +0.91 | -0.79 | -0.11 | 0.9107 |
| EURUSD | Asia->London | 0.228 | Fade | HOLDOUT | 107 | +0.0162 | -0.0135 | +1.56 | -0.05 | -0.34 | 0.7319 |
| EURUSD | London->NY | 0.391 | Continue | IS | 133 | -0.0334 | -0.0502 | -3.00 | -4.35 | -1.14 | 0.2569 |
| EURUSD | London->NY | 0.391 | Continue | VALID | 81 | -0.0367 | -0.0646 | -2.10 | -3.75 | -1.18 | 0.2432 |
| EURUSD | London->NY | 0.391 | Continue | HOLDOUT | 90 | -0.0392 | -0.0693 | -1.75 | -3.38 | -1.37 | 0.1736 |
| EURUSD | London->NY | 0.391 | Fade | IS | 133 | +0.0334 | +0.0167 | +3.00 | +1.65 | +0.38 | 0.7046 |
| EURUSD | London->NY | 0.391 | Fade | VALID | 81 | +0.0367 | +0.0087 | +2.10 | +0.46 | +0.16 | 0.8743 |
| EURUSD | London->NY | 0.391 | Fade | HOLDOUT | 90 | +0.0392 | +0.0091 | +1.75 | +0.13 | +0.18 | 0.8571 |
| EURUSD | NY->NextAsiaLon | 0.471 | Continue | IS | 106 | -0.0445 | -0.0676 | -4.02 | -5.82 | -1.73 | 0.0857 |
| EURUSD | NY->NextAsiaLon | 0.471 | Continue | VALID | 77 | -0.0106 | -0.0562 | +0.74 | -2.07 | -0.67 | 0.5025 |
| EURUSD | NY->NextAsiaLon | 0.471 | Continue | HOLDOUT | 65 | +0.0176 | -0.0354 | +0.46 | -2.62 | -0.71 | 0.4819 |
| EURUSD | NY->NextAsiaLon | 0.471 | Fade | IS | 106 | +0.0445 | +0.0214 | +4.02 | +2.21 | +0.55 | 0.5834 |
| EURUSD | NY->NextAsiaLon | 0.471 | Fade | VALID | 77 | +0.0106 | -0.0350 | -0.74 | -3.54 | -0.42 | 0.6735 |
| EURUSD | NY->NextAsiaLon | 0.471 | Fade | HOLDOUT | 65 | -0.0176 | -0.0706 | -0.46 | -3.53 | -1.41 | 0.1629 |
| USDJPY | Asia->London | 0.324 | Continue | IS | 133 | +0.0203 | +0.0013 | +1.04 | -0.48 | +0.03 | 0.9743 |
| USDJPY | Asia->London | 0.324 | Continue | VALID | 114 | +0.0222 | +0.0036 | +0.49 | -1.20 | +0.10 | 0.9203 |
| USDJPY | Asia->London | 0.324 | Continue | HOLDOUT | 108 | -0.0243 | -0.0496 | -1.47 | -3.16 | -0.77 | 0.4409 |
| USDJPY | Asia->London | 0.324 | Fade | IS | 133 | -0.0203 | -0.0393 | -1.04 | -2.56 | -1.00 | 0.3183 |
| USDJPY | Asia->London | 0.324 | Fade | VALID | 114 | -0.0222 | -0.0408 | -0.49 | -2.17 | -1.12 | 0.2642 |
| USDJPY | Asia->London | 0.324 | Fade | HOLDOUT | 108 | +0.0243 | -0.0010 | +1.47 | -0.21 | -0.02 | 0.9878 |
| USDJPY | London->NY | 0.325 | Continue | IS | 133 | -0.0301 | -0.0482 | -2.26 | -3.75 | -0.97 | 0.3334 |
| USDJPY | London->NY | 0.325 | Continue | VALID | 102 | +0.0027 | -0.0154 | +0.95 | -0.65 | -0.37 | 0.7123 |
| USDJPY | London->NY | 0.325 | Continue | HOLDOUT | 90 | +0.1447 | +0.1189 | +6.53 | +4.84 | +1.34 | 0.1835 |
| USDJPY | London->NY | 0.325 | Fade | IS | 133 | +0.0301 | +0.0119 | +2.26 | +0.77 | +0.24 | 0.8104 |
| USDJPY | London->NY | 0.325 | Fade | VALID | 102 | -0.0027 | -0.0208 | -0.95 | -2.55 | -0.50 | 0.6180 |
| USDJPY | London->NY | 0.325 | Fade | HOLDOUT | 90 | -0.1447 | -0.1705 | -6.53 | -8.22 | -1.92 | 0.0586 |
| USDJPY | NY->NextAsiaLon | 0.465 | Continue | IS | 106 | +0.0511 | +0.0265 | +6.59 | +4.50 | +0.42 | 0.6722 |
| USDJPY | NY->NextAsiaLon | 0.465 | Continue | VALID | 70 | -0.0237 | -0.0524 | -2.22 | -4.85 | -0.70 | 0.4845 |
| USDJPY | NY->NextAsiaLon | 0.465 | Continue | HOLDOUT | 53 | -0.0268 | -0.0681 | +0.68 | -2.01 | -0.52 | 0.6065 |
| USDJPY | NY->NextAsiaLon | 0.465 | Fade | IS | 106 | -0.0511 | -0.0758 | -6.59 | -8.68 | -1.21 | 0.2272 |
| USDJPY | NY->NextAsiaLon | 0.465 | Fade | VALID | 70 | +0.0237 | -0.0051 | +2.22 | -0.41 | -0.07 | 0.9452 |
| USDJPY | NY->NextAsiaLon | 0.465 | Fade | HOLDOUT | 53 | +0.0268 | -0.0146 | -0.68 | -3.36 | -0.11 | 0.9117 |

## Test C — Day-of-Week x Session Anomalies
- Total `(symbol, dow, session, dir)` cells tested on IS: **266**
- Bonferroni threshold (`0.05 / 266`): **`0.000188`**
- Cells surviving Bonferroni on IS (`net_r > 0` & `p_IS < alpha_bonf`): **0**

No `(symbol, dow, session, dir)` cell survived Bonferroni correction on IS.

### Top 15 IS Cells by Net t-stat (Regardless of Bonferroni)
| symbol | dow | session | dir | is_n | is_gross_r | is_net_r | is_net_bps | is_t | is_p | val_n | val_net_r | val_net_bps | val_t | val_p | hold_n | hold_net_r | hold_net_bps | hold_t | hold_p |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| USDJPY | Mon | Asia | Long | 104 | +0.1074 | +0.0764 | +6.67 | +2.57 | 0.011664 | 78 | -0.0550 | -8.90 | -1.29 | 0.2021 | 73 | +0.0165 | +0.83 | +0.39 | 0.6982 |
| EURUSD | Fri | London | Short | 107 | +0.0949 | +0.0775 | +7.52 | +2.46 | 0.015639 | 78 | -0.0785 | -4.85 | -2.28 | 0.0257 | 73 | -0.0210 | -1.15 | -0.63 | 0.5294 |
| XAUUSD | Fri | Asia | Long | 104 | +0.0683 | +0.0466 | +4.58 | +2.25 | 0.026449 | 76 | +0.0504 | +6.76 | +1.40 | 0.1665 | 72 | -0.0251 | -5.46 | -0.58 | 0.5640 |
| EURUSD | Wed | NY | Long | 106 | +0.1232 | +0.1064 | +8.52 | +2.25 | 0.026568 | 76 | +0.0349 | +0.63 | +0.52 | 0.6066 | 73 | -0.0888 | -5.02 | -1.46 | 0.1492 |
| USA100 | Mon | NY | Long | 103 | +0.0753 | +0.0691 | +10.12 | +1.89 | 0.060956 | 78 | +0.0564 | +8.96 | +1.04 | 0.3037 | 73 | +0.1444 | +23.98 | +2.50 | 0.0148 |
| XAUUSD | Tue | Asia | Long | 106 | +0.0583 | +0.0382 | +5.25 | +1.66 | 0.099406 | 78 | +0.0343 | +3.56 | +1.14 | 0.2576 | 74 | +0.0038 | -3.64 | +0.10 | 0.9204 |
| USA500 | Mon | Overnight | Long | 91 | +0.0522 | +0.0434 | +7.57 | +1.64 | 0.104478 | 71 | +0.0182 | +5.03 | +0.57 | 0.5729 | 68 | -0.0656 | -7.83 | -1.83 | 0.0720 |
| BTCUSD | Mon | Overnight | Long | 107 | +0.0851 | +0.0754 | +39.26 | +1.55 | 0.123974 | 79 | +0.0393 | +11.61 | +0.75 | 0.4554 | 73 | -0.1593 | -50.80 | -3.61 | 0.0006 |
| XAUUSD | Mon | NY | Short | 103 | +0.0756 | +0.0651 | +7.85 | +1.54 | 0.126643 | 78 | +0.0238 | +1.36 | +0.50 | 0.6184 | 73 | +0.0246 | +8.68 | +0.51 | 0.6084 |
| USA500 | Wed | Asia | Long | 106 | +0.0337 | +0.0249 | +4.65 | +1.53 | 0.130237 | 76 | -0.0037 | -0.95 | -0.12 | 0.9012 | 73 | +0.0414 | +7.20 | +1.63 | 0.1068 |
| BTCUSD | Tue | London | Long | 107 | +0.0449 | +0.0415 | +16.57 | +1.38 | 0.171592 | 78 | -0.0473 | -18.72 | -1.54 | 0.1276 | 74 | -0.0297 | -10.50 | -1.09 | 0.2790 |
| USA500 | Fri | Asia | Long | 105 | +0.0300 | +0.0212 | +3.60 | +1.36 | 0.176907 | 76 | -0.0031 | +0.91 | -0.13 | 0.9007 | 73 | -0.0063 | -1.82 | -0.21 | 0.8349 |
| BTCUSD | Wed | London | Long | 107 | +0.0485 | +0.0450 | +15.77 | +1.32 | 0.188653 | 78 | -0.0087 | +0.11 | -0.19 | 0.8505 | 73 | +0.0232 | +2.28 | +0.70 | 0.4864 |
| USA100 | Mon | Overnight | Long | 91 | +0.0436 | +0.0298 | +7.65 | +1.30 | 0.198351 | 71 | +0.0213 | +6.35 | +0.72 | 0.4709 | 68 | -0.0717 | -12.76 | -1.90 | 0.0613 |
| BTCUSD | Thu | Overnight | Short | 107 | +0.0789 | +0.0724 | +15.76 | +1.29 | 0.199141 | 78 | -0.0420 | -21.48 | -0.83 | 0.4091 | 73 | -0.0647 | -17.77 | -1.03 | 0.3064 |

