# Deep Market Behavior Report (EXP-002b, EXP-003, EXP-004, EXP-005b)

Chronological split: **IS** `< 2024-07-01` | **OOS** `>= 2024-07-01`.
Semua model (GARCH, HMM) di-fit **hanya di IS** dan dievaluasi secara kausal di **OOS**.

## EXP-002b: GARCH(1,1) OOS Volatility Forecast vs Rolling-20 Baseline (H1)

| Sym | GARCH a+b | OOS R2 GARCH | OOS R2 Roll20 | OOS QLIKE GARCH | OOS QLIKE Roll20 | GARCH Wins? |
|---|---:|---:|---:|---:|---:|:---:|
| XAUUSD | 0.694 | 0.0343 | 0.0739 | 2.0285 | 1.9884 | no |
| BTCUSD | 0.992 | 0.0548 | 0.0404 | 1.8488 | 2.0532 | YES |
| GER40 | 0.980 | 0.0187 | 0.0158 | 1.9064 | 1.9897 | YES |
| USA100 | 0.982 | 0.0152 | 0.0229 | 2.0716 | 2.4427 | QLIKE |
| USA500 | 1.000 | 0.0184 | 0.0246 | 2.0986 | 2.4153 | QLIKE |
| EURUSD | 0.915 | 0.0146 | 0.0180 | 1.9441 | 2.2442 | QLIKE |

## EXP-003: Causal 3-State Gaussian HMM Regime Detection (H1, Fit IS -> Causal Filter OOS)

| Sym | State (sorted by vol) | OOS % Time | Avg Dur (h) | OOS AnnVol | OOS rho1 | Mean |ret|/ATR |
|---|---|---:|---:|---:|---:|---:|
| XAUUSD | LOW_VOL | 36.6% | 2.9 | 13.4% | +0.012 | 0.42 |
| XAUUSD | MID_VOL | 42.4% | 2.2 | 12.1% | -0.049 | 0.27 |
| XAUUSD | HIGH_VOL | 21.0% | 4.8 | 42.8% | -0.022 | 1.08 |
| BTCUSD | LOW_VOL | 44.9% | 2.2 | 12.0% | -0.010 | 0.20 |
| BTCUSD | MID_VOL | 44.2% | 2.3 | 32.5% | -0.026 | 0.55 |
| BTCUSD | HIGH_VOL | 10.9% | 9.5 | 92.7% | -0.008 | 1.42 |
| GER40 | LOW_VOL | 36.4% | 2.6 | 12.3% | +0.055 | 0.40 |
| GER40 | MID_VOL | 43.6% | 2.2 | 10.3% | +0.006 | 0.30 |
| GER40 | HIGH_VOL | 20.0% | 4.9 | 39.0% | -0.035 | 1.18 |
| USA100 | LOW_VOL | 33.4% | 3.0 | 12.0% | +0.013 | 0.43 |
| USA100 | MID_VOL | 36.8% | 2.6 | 8.6% | +0.008 | 0.21 |
| USA100 | HIGH_VOL | 29.8% | 3.2 | 38.1% | +0.014 | 1.00 |
| USA500 | LOW_VOL | 36.2% | 2.6 | 9.9% | -0.007 | 0.47 |
| USA500 | MID_VOL | 35.3% | 2.9 | 6.0% | +0.038 | 0.20 |
| USA500 | HIGH_VOL | 28.5% | 3.4 | 28.2% | +0.011 | 0.99 |
| EURUSD | LOW_VOL | 39.6% | 2.4 | 4.5% | -0.010 | 0.45 |
| EURUSD | MID_VOL | 37.0% | 2.7 | 3.2% | -0.006 | 0.23 |
| EURUSD | HIGH_VOL | 23.4% | 4.4 | 12.5% | -0.033 | 0.99 |

## EXP-004: Conditional Price Structure (H1, Cost-Aware 4h Hold, IS vs OOS)

| Sym | Pattern | N (IS/OOS) | Net expR IS (t) | Net expR OOS (t) | WR OOS |
|---|---|---:|---:|---:|---:|
| XAUUSD | WickReject | 1016/941 | -0.121 (-1.81) | +0.023 (+0.44) | 50.5% |
| XAUUSD | CompBreakout | 271/182 | +0.040 (+0.39) | +0.156 (+1.49) | 49.5% |
| XAUUSD | CompFade | 271/182 | -0.268 (-2.63) | -0.257 (-2.45) | 47.3% |
| BTCUSD | WickReject | 1584/1427 | -0.492 (-10.02) | -0.211 (-4.70) | 44.3% |
| BTCUSD | CompBreakout | 249/406 | -0.667 (-5.40) | -0.270 (-3.10) | 40.1% |
| BTCUSD | CompFade | 249/406 | -0.567 (-4.94) | -0.221 (-2.55) | 44.6% |
| GER40 | WickReject | 655/747 | +0.102 (+1.80) | -0.022 (-0.37) | 49.1% |
| GER40 | CompBreakout | 158/264 | +0.061 (+0.56) | +0.033 (+0.34) | 51.1% |
| GER40 | CompFade | 158/264 | -0.124 (-1.14) | -0.082 (-0.84) | 47.7% |
| USA100 | WickReject | 969/974 | +0.034 (+0.38) | -0.068 (-0.85) | 48.0% |
| USA100 | CompBreakout | 519/471 | +0.215 (+2.13) | -0.080 (-0.73) | 50.1% |
| USA100 | CompFade | 519/471 | -0.340 (-3.36) | -0.007 (-0.06) | 48.0% |
| USA500 | WickReject | 1018/1020 | -0.025 (-0.28) | -0.189 (-2.46) | 49.2% |
| USA500 | CompBreakout | 506/487 | +0.260 (+2.46) | +0.042 (+0.40) | 50.3% |
| USA500 | CompFade | 506/487 | -0.414 (-3.92) | -0.165 (-1.56) | 46.4% |
| EURUSD | WickReject | 1054/1060 | -0.255 (-3.47) | -0.125 (-2.03) | 44.3% |
| EURUSD | CompBreakout | 503/288 | -0.344 (-3.74) | -0.137 (-1.35) | 44.4% |
| EURUSD | CompFade | 503/288 | -0.013 (-0.14) | -0.277 (-2.74) | 44.4% |

## EXP-005b: Audit of BTCUSD(t-1) -> Equity Indices(t) on H1 (Continuous vs Gap Bars)

| Target | Subset | N (IS/OOS) | Corr IS (p) | Corr OOS (p) | OOS Net expR (1h) | OOS t-stat |
|---|---|---:|---:|---:|---:|---:|
| USA100 | Continuous (dt==1h) | 14545/13544 | +0.2667 (2.4e-235) | +0.0862 (9.6e-24) | +0.074 (n=3097) | +4.66 |
| USA100 | Gap/Open (dt>1h) | 670/629 | +0.3201 (2.0e-17) | +0.4707 (5.3e-36) | +0.106 (n=245) | +3.00 |
| USA500 | Continuous (dt==1h) | 14547/13545 | +0.2686 (8.4e-239) | +0.0784 (6.3e-20) | +0.060 (n=3098) | +3.78 |
| USA500 | Gap/Open (dt>1h) | 669/631 | +0.3126 (1.3e-16) | +0.4719 (2.6e-36) | +0.068 (n=245) | +2.00 |
| GER40 | Continuous (dt==1h) | 9001/10127 | +0.2382 (2.8e-116) | +0.0418 (2.6e-05) | +0.027 (n=2394) | +1.94 |
| GER40 | Gap/Open (dt>1h) | 662/613 | +0.3189 (4.1e-17) | +0.5091 (9.7e-42) | +0.002 (n=372) | +0.10 |
