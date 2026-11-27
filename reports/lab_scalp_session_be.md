# Lab C: Session-Specific Windows + Breakeven/Trailing Management on M5

## 1. Experiment Design & Data Diagnostics
- **Universe**: `USA100`, `GER40`, `GBPJPY`, `USOIL.S`, `XAUUSD` (M1 resampled to M5, 2021-11 .. 2026-11)
- **Splits (Server Time)**: `IS < 2024-01-01` | `VALID: 2024-01-01..2025-06-30` | `HOLDOUT >= 2025-07-01`
- **Adaptive Rolling SpreadGate**: `entry_spread <= 1.25 * rolling_20d_med_spread + 1e-9` (shifted 1 bar, strictly causal)
- **Exit Modes (`MaxHold = 12` bars / 60m, conservative SL-first)**:
  - `Fixed`: `SL = 1.5 * ATR14`, `TP = 2.5 * ATR14`
  - `BE_Trail`: `SL = 1.5 * ATR14`, move SL to `Entry + 0.1 * ATR14` once `+1.0 * ATR14` reached, `TP = 3.0 * ATR14`
- **Cost Models**: `Net_Std = gpnl - 1.15 * spread_px`, `Net_ECN = gpnl - 0.35 * spread_px`
- **Signals**: `Impulse_2ATR_Follow`, `Impulse_2ATR_Fade`, `Trend24_Pullback`, `Range_Breakout_6` (`comp < IS_p25`)

### Data & SpreadGate Pass Rates
| Symbol | Point | M5 Bars | IS Comp p25 | Session 1 (Pass IS/VA/HO) | Session 2 (Pass IS/VA/HO) |
|---|---:|---:|---:|---|---|
| USA100 | 0.01000 | 352,983 | 0.867 | NY_Open [15..19] (98.7%/97.5%/99.8%) | Full_Liquid [09..21] (99.0%/97.9%/99.6%) |
| GER40 | 0.01000 | 242,796 | 0.810 | London_Open [09..13] (98.8%/96.5%/99.3%) | NY_Overlap [14..18] (97.8%/96.9%/100.0%) |
| GBPJPY | 0.00100 | 373,151 | 0.843 | London_Open [09..13] (99.0%/97.9%/93.2%) | NY_Overlap [14..18] (99.1%/97.3%/90.8%) |
| USOIL.S | 0.01000 | 352,807 | 0.876 | NY_Open [15..19] (95.9%/97.9%/89.3%) | Full_Liquid [09..21] (95.9%/97.9%/92.8%) |
| XAUUSD | 0.01000 | 353,188 | 0.834 | NY_Open [15..19] (98.2%/99.8%/98.6%) | Full_Liquid [09..21] (96.6%/99.9%/98.8%) |

## 2. Cross-Split Survivors Summary (N >= 30 in IS, VALID, HOLDOUT)
- Total configurations tested: **80** (5 pairs × 2 sessions × 2 exits × 4 signals)
- `Net_Std` (`1.15x` spread) cross-split survivors: **2** (BH-FDR `q_VALID < 0.05`: **0**)
- `Net_ECN` (`0.35x` spread) cross-split survivors: **4** (BH-FDR `q_VALID < 0.05`: **0**)

### `Net_Std` Cross-Split Survivors
| Symbol | Session | Exit | Signal | Split | Cost | N | WR | PF | ExpR | t-stat | p-val | q_VALID |
|---|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| GER40 | NY_Overlap | BE_Trail | Impulse_2ATR_Follow | IS | Net_Std | 232 | 54.7% | 1.10 | +0.0185R | +0.25 | 0.8065 |
| GER40 | NY_Overlap | BE_Trail | Impulse_2ATR_Follow | VALID | Net_Std | 142 | 58.5% | 1.04 | +0.0418R | +0.44 | 0.6594 | 0.7128 |
| GER40 | NY_Overlap | BE_Trail | Impulse_2ATR_Follow | HOLDOUT | Net_Std | 101 | 55.4% | 1.13 | +0.0440R | +0.40 | 0.6924 |
| GER40 | NY_Overlap | BE_Trail | Range_Breakout_6 | IS | Net_Std | 356 | 49.2% | 0.91 | +0.0055R | +0.10 | 0.919 |
| GER40 | NY_Overlap | BE_Trail | Range_Breakout_6 | VALID | Net_Std | 195 | 52.8% | 1.09 | +0.0621R | +0.78 | 0.436 | 0.4983 |
| GER40 | NY_Overlap | BE_Trail | Range_Breakout_6 | HOLDOUT | Net_Std | 177 | 53.7% | 1.02 | +0.0385R | +0.45 | 0.6541 |

### `Net_ECN` Cross-Split Survivors
| Symbol | Session | Exit | Signal | Split | Cost | N | WR | PF | ExpR | t-stat | p-val | q_VALID |
|---|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| GER40 | NY_Overlap | BE_Trail | Impulse_2ATR_Follow | IS | Net_ECN | 232 | 58.2% | 1.18 | +0.0543R | +0.72 | 0.4717 |
| GER40 | NY_Overlap | BE_Trail | Impulse_2ATR_Follow | VALID | Net_ECN | 142 | 60.6% | 1.11 | +0.0724R | +0.76 | 0.446 | 0.6008 |
| GER40 | NY_Overlap | BE_Trail | Impulse_2ATR_Follow | HOLDOUT | Net_ECN | 101 | 59.4% | 1.20 | +0.0719R | +0.65 | 0.5181 |
| GER40 | NY_Overlap | BE_Trail | Range_Breakout_6 | IS | Net_ECN | 356 | 61.5% | 1.00 | +0.0453R | +0.83 | 0.4053 |
| GER40 | NY_Overlap | BE_Trail | Range_Breakout_6 | VALID | Net_ECN | 195 | 60.5% | 1.16 | +0.0975R | +1.22 | 0.2221 | 0.4556 |
| GER40 | NY_Overlap | BE_Trail | Range_Breakout_6 | HOLDOUT | Net_ECN | 177 | 56.5% | 1.08 | +0.0710R | +0.83 | 0.4093 |
| GER40 | London_Open | BE_Trail | Trend24_Pullback | IS | Net_ECN | 2929 | 58.2% | 1.01 | +0.0074R | +0.39 | 0.6984 |
| GER40 | London_Open | BE_Trail | Trend24_Pullback | VALID | Net_ECN | 2021 | 61.7% | 1.10 | +0.0553R | +2.40 | 0.01627 | 0.07229 |
| GER40 | London_Open | BE_Trail | Trend24_Pullback | HOLDOUT | Net_ECN | 2152 | 61.9% | 1.20 | +0.0632R | +2.79 | 0.005261 |
| USA100 | Full_Liquid | BE_Trail | Impulse_2ATR_Follow | IS | Net_ECN | 813 | 58.9% | 1.09 | +0.0148R | +0.39 | 0.699 |
| USA100 | Full_Liquid | BE_Trail | Impulse_2ATR_Follow | VALID | Net_ECN | 588 | 61.4% | 1.09 | +0.1055R | +2.24 | 0.02516 | 0.09147 |
| USA100 | Full_Liquid | BE_Trail | Impulse_2ATR_Follow | HOLDOUT | Net_ECN | 525 | 57.5% | 1.08 | +0.0059R | +0.12 | 0.9037 |

## 3. Exit Comparison: `Fixed` vs `BE_Trail` (Paired by Symbol/Session/Signal)
| Metric | Fixed Mean ExpR | BE_Trail Mean ExpR | BE_Trail Win Rate (Pairwise) |
|---|---:|---:|---:|
| IS Gross | +0.0128R | +0.0271R | 62.5% (25/40) |
| IS Net_Std | -0.1625R | -0.1482R | 65.0% (26/40) |
| IS Net_ECN | -0.0405R | -0.0263R | 62.5% (25/40) |
| VALID Gross | -0.0041R | +0.0116R | 70.0% (28/40) |
| VALID Net_Std | -0.2285R | -0.2128R | 70.0% (28/40) |
| VALID Net_ECN | -0.0724R | -0.0567R | 70.0% (28/40) |
| HOLDOUT Gross | +0.0088R | +0.0280R | 62.5% (25/40) |
| HOLDOUT Net_Std | -0.1454R | -0.1260R | 62.5% (25/40) |
| HOLDOUT Net_ECN | -0.0382R | -0.0188R | 62.5% (25/40) |

## 4. Top 15 Setups by `VALID Net_ECN ExpR` (N >= 30 in VALID & HOLDOUT)
| Rank | Symbol | Session | Exit | Signal | VALID N | VALID Gross | VALID Net_ECN | q_ECN | VALID Net_Std | HOLDOUT Net_ECN | HOLDOUT Net_Std |
|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | USA100 | Full_Liquid | Fixed | Impulse_2ATR_Follow | 588 | +0.1341R | +0.1101R | 0.117 | +0.0552R | -0.0329R | -0.0853R |
| 2 | USA100 | Full_Liquid | BE_Trail | Impulse_2ATR_Follow | 588 | +0.1296R | +0.1055R | 0.09147 | +0.0507R | +0.0059R | -0.0467R |
| 3 | GER40 | NY_Overlap | BE_Trail | Range_Breakout_6 | 195 | +0.1130R | +0.0975R | 0.4556 | +0.0621R | +0.0710R | +0.0385R |
| 4 | GBPJPY | London_Open | Fixed | Impulse_2ATR_Follow | 131 | +0.1624R | +0.0875R | 0.6008 | -0.0835R | -0.0476R | -0.2373R |
| 5 | GER40 | NY_Overlap | Fixed | Impulse_2ATR_Follow | 140 | +0.0982R | +0.0847R | 0.6008 | +0.0540R | -0.0270R | -0.0550R |
| 6 | GER40 | NY_Overlap | BE_Trail | Impulse_2ATR_Follow | 142 | +0.0858R | +0.0724R | 0.6008 | +0.0418R | +0.0719R | +0.0440R |
| 7 | USA100 | NY_Open | Fixed | Impulse_2ATR_Follow | 320 | +0.0881R | +0.0696R | 0.5554 | +0.0273R | +0.0017R | -0.0409R |
| 8 | GER40 | NY_Overlap | BE_Trail | Impulse_2ATR_Fade | 143 | +0.0808R | +0.0674R | 0.6008 | +0.0367R | -0.0555R | -0.0837R |
| 9 | GBPJPY | London_Open | BE_Trail | Impulse_2ATR_Follow | 131 | +0.1355R | +0.0607R | 0.6807 | -0.1104R | -0.0996R | -0.2883R |
| 10 | GER40 | London_Open | BE_Trail | Trend24_Pullback | 2021 | +0.0695R | +0.0553R | 0.07229 | +0.0230R | +0.0632R | +0.0316R |
| 11 | XAUUSD | NY_Open | BE_Trail | Impulse_2ATR_Follow | 187 | +0.0775R | +0.0485R | 0.6754 | -0.0178R | +0.0024R | -0.0305R |
| 12 | USA100 | NY_Open | BE_Trail | Impulse_2ATR_Follow | 320 | +0.0631R | +0.0445R | 0.6008 | +0.0022R | +0.0557R | +0.0129R |
| 13 | GER40 | NY_Overlap | Fixed | Range_Breakout_6 | 195 | +0.0510R | +0.0354R | 0.7605 | -0.0001R | -0.0447R | -0.0771R |
| 14 | GER40 | London_Open | Fixed | Trend24_Pullback | 1852 | +0.0405R | +0.0262R | 0.5554 | -0.0064R | +0.0342R | +0.0024R |
| 15 | GBPJPY | NY_Overlap | Fixed | Range_Breakout_6 | 252 | +0.0941R | +0.0251R | 0.8127 | -0.1326R | -0.1954R | -0.3848R |

## 5. Full Results by Symbol (IS / VALID / HOLDOUT)
### USA100
| Session | Exit | Signal | Split | N | Gross ExpR | Net_Std ExpR | Net_ECN ExpR | q_VALID_ECN |
|---|---|---|---|---:|---:|---:|---:|---:|
| NY_Open | Fixed | Impulse_2ATR_Follow | IS | 440 | -0.0200R | -0.0918R | -0.0419R | - |
| NY_Open | Fixed | Impulse_2ATR_Follow | VALID | 320 | +0.0881R | +0.0273R | +0.0696R | 0.5554 |
| NY_Open | Fixed | Impulse_2ATR_Follow | HOLDOUT | 315 | +0.0204R | -0.0409R | +0.0017R | - |
| NY_Open | Fixed | Impulse_2ATR_Fade | IS | 435 | -0.0687R | -0.1409R | -0.0907R | - |
| NY_Open | Fixed | Impulse_2ATR_Fade | VALID | 319 | -0.1080R | -0.1695R | -0.1267R | 0.1961 |
| NY_Open | Fixed | Impulse_2ATR_Fade | HOLDOUT | 311 | -0.0032R | -0.0649R | -0.0219R | - |
| NY_Open | Fixed | Trend24_Pullback | IS | 3136 | +0.0187R | -0.0518R | -0.0027R | - |
| NY_Open | Fixed | Trend24_Pullback | VALID | 2140 | +0.0137R | -0.0468R | -0.0047R | 0.8803 |
| NY_Open | Fixed | Trend24_Pullback | HOLDOUT | 2066 | -0.0171R | -0.0751R | -0.0348R | - |
| NY_Open | Fixed | Range_Breakout_6 | IS | 551 | -0.0025R | -0.0637R | -0.0211R | - |
| NY_Open | Fixed | Range_Breakout_6 | VALID | 439 | -0.0999R | -0.1493R | -0.1149R | 0.07811 |
| NY_Open | Fixed | Range_Breakout_6 | HOLDOUT | 443 | +0.0325R | -0.0191R | +0.0168R | - |
| NY_Open | BE_Trail | Impulse_2ATR_Follow | IS | 442 | +0.0095R | -0.0622R | -0.0123R | - |
| NY_Open | BE_Trail | Impulse_2ATR_Follow | VALID | 320 | +0.0631R | +0.0022R | +0.0445R | 0.6008 |
| NY_Open | BE_Trail | Impulse_2ATR_Follow | HOLDOUT | 316 | +0.0744R | +0.0129R | +0.0557R | - |
| NY_Open | BE_Trail | Impulse_2ATR_Fade | IS | 442 | +0.0014R | -0.0705R | -0.0205R | - |
| NY_Open | BE_Trail | Impulse_2ATR_Fade | VALID | 320 | -0.0909R | -0.1521R | -0.1096R | 0.1994 |
| NY_Open | BE_Trail | Impulse_2ATR_Fade | HOLDOUT | 316 | +0.0787R | +0.0173R | +0.0600R | - |
| NY_Open | BE_Trail | Trend24_Pullback | IS | 3348 | +0.0131R | -0.0574R | -0.0083R | - |
| NY_Open | BE_Trail | Trend24_Pullback | VALID | 2314 | +0.0407R | -0.0194R | +0.0224R | 0.543 |
| NY_Open | BE_Trail | Trend24_Pullback | HOLDOUT | 2211 | +0.0167R | -0.0414R | -0.0009R | - |
| NY_Open | BE_Trail | Range_Breakout_6 | IS | 558 | -0.0068R | -0.0680R | -0.0254R | - |
| NY_Open | BE_Trail | Range_Breakout_6 | VALID | 443 | -0.0568R | -0.1066R | -0.0719R | 0.286 |
| NY_Open | BE_Trail | Range_Breakout_6 | HOLDOUT | 449 | +0.0666R | +0.0150R | +0.0509R | - |
| Full_Liquid | Fixed | Impulse_2ATR_Follow | IS | 808 | -0.0070R | -0.1038R | -0.0364R | - |
| Full_Liquid | Fixed | Impulse_2ATR_Follow | VALID | 588 | +0.1341R | +0.0552R | +0.1101R | 0.117 |
| Full_Liquid | Fixed | Impulse_2ATR_Follow | HOLDOUT | 522 | -0.0100R | -0.0853R | -0.0329R | - |
| Full_Liquid | Fixed | Impulse_2ATR_Fade | IS | 803 | -0.0280R | -0.1252R | -0.0576R | - |
| Full_Liquid | Fixed | Impulse_2ATR_Fade | VALID | 592 | -0.1449R | -0.2245R | -0.1691R | 0.00346 |
| Full_Liquid | Fixed | Impulse_2ATR_Fade | HOLDOUT | 520 | +0.0318R | -0.0440R | +0.0087R | - |
| Full_Liquid | Fixed | Trend24_Pullback | IS | 8354 | +0.0175R | -0.0796R | -0.0121R | - |
| Full_Liquid | Fixed | Trend24_Pullback | VALID | 5859 | +0.0190R | -0.0648R | -0.0065R | 0.7605 |
| Full_Liquid | Fixed | Trend24_Pullback | HOLDOUT | 5572 | -0.0079R | -0.0860R | -0.0317R | - |
| Full_Liquid | Fixed | Range_Breakout_6 | IS | 1855 | +0.0035R | -0.0849R | -0.0234R | - |
| Full_Liquid | Fixed | Range_Breakout_6 | VALID | 1368 | -0.0551R | -0.1280R | -0.0773R | 0.03937 |
| Full_Liquid | Fixed | Range_Breakout_6 | HOLDOUT | 1443 | -0.0375R | -0.1112R | -0.0599R | - |
| Full_Liquid | BE_Trail | Impulse_2ATR_Follow | IS | 813 | +0.0442R | -0.0526R | +0.0148R | - |
| Full_Liquid | BE_Trail | Impulse_2ATR_Follow | VALID | 588 | +0.1296R | +0.0507R | +0.1055R | 0.09147 |
| Full_Liquid | BE_Trail | Impulse_2ATR_Follow | HOLDOUT | 525 | +0.0289R | -0.0467R | +0.0059R | - |
| Full_Liquid | BE_Trail | Impulse_2ATR_Fade | IS | 813 | -0.0220R | -0.1189R | -0.0515R | - |
| Full_Liquid | BE_Trail | Impulse_2ATR_Fade | VALID | 595 | -0.1295R | -0.2090R | -0.1537R | 0.002166 |
| Full_Liquid | BE_Trail | Impulse_2ATR_Fade | HOLDOUT | 525 | +0.0586R | -0.0169R | +0.0357R | - |
| Full_Liquid | BE_Trail | Trend24_Pullback | IS | 9165 | +0.0187R | -0.0786R | -0.0109R | - |
| Full_Liquid | BE_Trail | Trend24_Pullback | VALID | 6427 | +0.0291R | -0.0548R | +0.0035R | 0.8357 |
| Full_Liquid | BE_Trail | Trend24_Pullback | HOLDOUT | 6032 | +0.0119R | -0.0661R | -0.0118R | - |
| Full_Liquid | BE_Trail | Range_Breakout_6 | IS | 1902 | -0.0010R | -0.0894R | -0.0279R | - |
| Full_Liquid | BE_Trail | Range_Breakout_6 | VALID | 1397 | -0.0334R | -0.1067R | -0.0557R | 0.125 |
| Full_Liquid | BE_Trail | Range_Breakout_6 | HOLDOUT | 1485 | -0.0044R | -0.0784R | -0.0269R | - |

### GER40
| Session | Exit | Signal | Split | N | Gross ExpR | Net_Std ExpR | Net_ECN ExpR | q_VALID_ECN |
|---|---|---|---|---:|---:|---:|---:|---:|
| London_Open | Fixed | Impulse_2ATR_Follow | IS | 222 | -0.0551R | -0.1062R | -0.0707R | - |
| London_Open | Fixed | Impulse_2ATR_Follow | VALID | 118 | -0.0771R | -0.1262R | -0.0920R | 0.6008 |
| London_Open | Fixed | Impulse_2ATR_Follow | HOLDOUT | 192 | -0.0185R | -0.0715R | -0.0346R | - |
| London_Open | Fixed | Impulse_2ATR_Fade | IS | 226 | +0.0937R | +0.0428R | +0.0782R | - |
| London_Open | Fixed | Impulse_2ATR_Fade | VALID | 116 | -0.1029R | -0.1523R | -0.1179R | 0.5178 |
| London_Open | Fixed | Impulse_2ATR_Fade | HOLDOUT | 192 | -0.0178R | -0.0709R | -0.0340R | - |
| London_Open | Fixed | Trend24_Pullback | IS | 2743 | +0.0016R | -0.0436R | -0.0121R | - |
| London_Open | Fixed | Trend24_Pullback | VALID | 1852 | +0.0405R | -0.0064R | +0.0262R | 0.5554 |
| London_Open | Fixed | Trend24_Pullback | HOLDOUT | 1985 | +0.0482R | +0.0024R | +0.0342R | - |
| London_Open | Fixed | Range_Breakout_6 | IS | 594 | +0.0838R | +0.0391R | +0.0702R | - |
| London_Open | Fixed | Range_Breakout_6 | VALID | 357 | -0.0285R | -0.0721R | -0.0418R | 0.6008 |
| London_Open | Fixed | Range_Breakout_6 | HOLDOUT | 281 | -0.0026R | -0.0431R | -0.0149R | - |
| London_Open | BE_Trail | Impulse_2ATR_Follow | IS | 227 | +0.0048R | -0.0463R | -0.0108R | - |
| London_Open | BE_Trail | Impulse_2ATR_Follow | VALID | 120 | -0.0186R | -0.0674R | -0.0335R | 0.8187 |
| London_Open | BE_Trail | Impulse_2ATR_Follow | HOLDOUT | 193 | -0.0055R | -0.0585R | -0.0216R | - |
| London_Open | BE_Trail | Impulse_2ATR_Fade | IS | 228 | -0.0043R | -0.0552R | -0.0198R | - |
| London_Open | BE_Trail | Impulse_2ATR_Fade | VALID | 117 | -0.0486R | -0.0980R | -0.0636R | 0.6008 |
| London_Open | BE_Trail | Impulse_2ATR_Fade | HOLDOUT | 195 | -0.0417R | -0.0946R | -0.0578R | - |
| London_Open | BE_Trail | Trend24_Pullback | IS | 2929 | +0.0211R | -0.0239R | +0.0074R | - |
| London_Open | BE_Trail | Trend24_Pullback | VALID | 2021 | +0.0695R | +0.0230R | +0.0553R | 0.07229 |
| London_Open | BE_Trail | Trend24_Pullback | HOLDOUT | 2152 | +0.0770R | +0.0316R | +0.0632R | - |
| London_Open | BE_Trail | Range_Breakout_6 | IS | 598 | +0.0583R | +0.0135R | +0.0447R | - |
| London_Open | BE_Trail | Range_Breakout_6 | VALID | 365 | -0.0352R | -0.0790R | -0.0485R | 0.5623 |
| London_Open | BE_Trail | Range_Breakout_6 | HOLDOUT | 285 | +0.0170R | -0.0237R | +0.0046R | - |
| NY_Overlap | Fixed | Impulse_2ATR_Follow | IS | 232 | -0.0163R | -0.0679R | -0.0320R | - |
| NY_Overlap | Fixed | Impulse_2ATR_Follow | VALID | 140 | +0.0982R | +0.0540R | +0.0847R | 0.6008 |
| NY_Overlap | Fixed | Impulse_2ATR_Follow | HOLDOUT | 101 | -0.0147R | -0.0550R | -0.0270R | - |
| NY_Overlap | Fixed | Impulse_2ATR_Fade | IS | 234 | +0.0150R | -0.0365R | -0.0007R | - |
| NY_Overlap | Fixed | Impulse_2ATR_Fade | VALID | 143 | -0.0606R | -0.1047R | -0.0740R | 0.6008 |
| NY_Overlap | Fixed | Impulse_2ATR_Fade | HOLDOUT | 101 | +0.0258R | -0.0149R | +0.0134R | - |
| NY_Overlap | Fixed | Trend24_Pullback | IS | 2920 | +0.0340R | -0.0184R | +0.0181R | - |
| NY_Overlap | Fixed | Trend24_Pullback | VALID | 2009 | -0.0034R | -0.0540R | -0.0188R | 0.6008 |
| NY_Overlap | Fixed | Trend24_Pullback | HOLDOUT | 1936 | +0.0078R | -0.0371R | -0.0059R | - |
| NY_Overlap | Fixed | Range_Breakout_6 | IS | 352 | +0.1038R | +0.0467R | +0.0865R | - |
| NY_Overlap | Fixed | Range_Breakout_6 | VALID | 195 | +0.0510R | -0.0001R | +0.0354R | 0.7605 |
| NY_Overlap | Fixed | Range_Breakout_6 | HOLDOUT | 176 | -0.0306R | -0.0771R | -0.0447R | - |
| NY_Overlap | BE_Trail | Impulse_2ATR_Follow | IS | 232 | +0.0700R | +0.0185R | +0.0543R | - |
| NY_Overlap | BE_Trail | Impulse_2ATR_Follow | VALID | 142 | +0.0858R | +0.0418R | +0.0724R | 0.6008 |
| NY_Overlap | BE_Trail | Impulse_2ATR_Follow | HOLDOUT | 101 | +0.0842R | +0.0440R | +0.0719R | - |
| NY_Overlap | BE_Trail | Impulse_2ATR_Fade | IS | 234 | +0.1200R | +0.0685R | +0.1044R | - |
| NY_Overlap | BE_Trail | Impulse_2ATR_Fade | VALID | 143 | +0.0808R | +0.0367R | +0.0674R | 0.6008 |
| NY_Overlap | BE_Trail | Impulse_2ATR_Fade | HOLDOUT | 102 | -0.0432R | -0.0837R | -0.0555R | - |
| NY_Overlap | BE_Trail | Trend24_Pullback | IS | 3153 | +0.0524R | +0.0001R | +0.0365R | - |
| NY_Overlap | BE_Trail | Trend24_Pullback | VALID | 2201 | +0.0022R | -0.0482R | -0.0132R | 0.6788 |
| NY_Overlap | BE_Trail | Trend24_Pullback | HOLDOUT | 2140 | +0.0195R | -0.0252R | +0.0059R | - |
| NY_Overlap | BE_Trail | Range_Breakout_6 | IS | 356 | +0.0627R | +0.0055R | +0.0453R | - |
| NY_Overlap | BE_Trail | Range_Breakout_6 | VALID | 195 | +0.1130R | +0.0621R | +0.0975R | 0.4556 |
| NY_Overlap | BE_Trail | Range_Breakout_6 | HOLDOUT | 177 | +0.0852R | +0.0385R | +0.0710R | - |

### GBPJPY
| Session | Exit | Signal | Split | N | Gross ExpR | Net_Std ExpR | Net_ECN ExpR | q_VALID_ECN |
|---|---|---|---|---:|---:|---:|---:|---:|
| London_Open | Fixed | Impulse_2ATR_Follow | IS | 231 | +0.1037R | -0.1283R | +0.0331R | - |
| London_Open | Fixed | Impulse_2ATR_Follow | VALID | 131 | +0.1624R | -0.0835R | +0.0875R | 0.6008 |
| London_Open | Fixed | Impulse_2ATR_Follow | HOLDOUT | 67 | +0.0354R | -0.2373R | -0.0476R | - |
| London_Open | Fixed | Impulse_2ATR_Fade | IS | 231 | -0.0155R | -0.2483R | -0.0864R | - |
| London_Open | Fixed | Impulse_2ATR_Fade | VALID | 131 | -0.0795R | -0.3252R | -0.1543R | 0.3213 |
| London_Open | Fixed | Impulse_2ATR_Fade | HOLDOUT | 68 | +0.1233R | -0.1479R | +0.0408R | - |
| London_Open | Fixed | Trend24_Pullback | IS | 2975 | +0.0503R | -0.1825R | -0.0206R | - |
| London_Open | Fixed | Trend24_Pullback | VALID | 2043 | +0.0364R | -0.2068R | -0.0376R | 0.309 |
| London_Open | Fixed | Trend24_Pullback | HOLDOUT | 1822 | +0.0717R | -0.2320R | -0.0207R | - |
| London_Open | Fixed | Range_Breakout_6 | IS | 455 | +0.0104R | -0.1969R | -0.0527R | - |
| London_Open | Fixed | Range_Breakout_6 | VALID | 367 | -0.0233R | -0.2549R | -0.0938R | 0.2331 |
| London_Open | Fixed | Range_Breakout_6 | HOLDOUT | 299 | +0.0671R | -0.2095R | -0.0171R | - |
| London_Open | BE_Trail | Impulse_2ATR_Follow | IS | 228 | +0.1021R | -0.1309R | +0.0312R | - |
| London_Open | BE_Trail | Impulse_2ATR_Follow | VALID | 131 | +0.1355R | -0.1104R | +0.0607R | 0.6807 |
| London_Open | BE_Trail | Impulse_2ATR_Follow | HOLDOUT | 68 | -0.0171R | -0.2883R | -0.0996R | - |
| London_Open | BE_Trail | Impulse_2ATR_Fade | IS | 233 | +0.0593R | -0.1724R | -0.0112R | - |
| London_Open | BE_Trail | Impulse_2ATR_Fade | VALID | 134 | -0.0308R | -0.2748R | -0.1051R | 0.4978 |
| London_Open | BE_Trail | Impulse_2ATR_Fade | HOLDOUT | 68 | +0.1013R | -0.1699R | +0.0188R | - |
| London_Open | BE_Trail | Trend24_Pullback | IS | 3270 | +0.0442R | -0.1886R | -0.0267R | - |
| London_Open | BE_Trail | Trend24_Pullback | VALID | 2244 | +0.0267R | -0.2154R | -0.0470R | 0.1055 |
| London_Open | BE_Trail | Trend24_Pullback | HOLDOUT | 2051 | +0.0114R | -0.2899R | -0.0803R | - |
| London_Open | BE_Trail | Range_Breakout_6 | IS | 467 | -0.0150R | -0.2239R | -0.0786R | - |
| London_Open | BE_Trail | Range_Breakout_6 | VALID | 369 | +0.0024R | -0.2295R | -0.0682R | 0.4086 |
| London_Open | BE_Trail | Range_Breakout_6 | HOLDOUT | 304 | +0.0253R | -0.2521R | -0.0591R | - |
| NY_Overlap | Fixed | Impulse_2ATR_Follow | IS | 165 | -0.0396R | -0.2257R | -0.0962R | - |
| NY_Overlap | Fixed | Impulse_2ATR_Follow | VALID | 147 | -0.0561R | -0.2485R | -0.1147R | 0.4696 |
| NY_Overlap | Fixed | Impulse_2ATR_Follow | HOLDOUT | 65 | +0.2831R | +0.0532R | +0.2131R | - |
| NY_Overlap | Fixed | Impulse_2ATR_Fade | IS | 164 | +0.0129R | -0.1734R | -0.0438R | - |
| NY_Overlap | Fixed | Impulse_2ATR_Fade | VALID | 146 | -0.0316R | -0.2247R | -0.0904R | 0.576 |
| NY_Overlap | Fixed | Impulse_2ATR_Fade | HOLDOUT | 64 | -0.3516R | -0.5819R | -0.4217R | - |
| NY_Overlap | Fixed | Trend24_Pullback | IS | 2914 | -0.0030R | -0.2123R | -0.0667R | - |
| NY_Overlap | Fixed | Trend24_Pullback | VALID | 2090 | -0.0238R | -0.2510R | -0.0929R | 0.001628 |
| NY_Overlap | Fixed | Trend24_Pullback | HOLDOUT | 1836 | +0.0287R | -0.2512R | -0.0565R | - |
| NY_Overlap | Fixed | Range_Breakout_6 | IS | 369 | +0.0106R | -0.2014R | -0.0539R | - |
| NY_Overlap | Fixed | Range_Breakout_6 | VALID | 252 | +0.0941R | -0.1326R | +0.0251R | 0.8127 |
| NY_Overlap | Fixed | Range_Breakout_6 | HOLDOUT | 215 | -0.1125R | -0.3848R | -0.1954R | - |
| NY_Overlap | BE_Trail | Impulse_2ATR_Follow | IS | 165 | -0.0422R | -0.2283R | -0.0988R | - |
| NY_Overlap | BE_Trail | Impulse_2ATR_Follow | VALID | 147 | -0.0432R | -0.2356R | -0.1017R | 0.4696 |
| NY_Overlap | BE_Trail | Impulse_2ATR_Follow | HOLDOUT | 65 | +0.1845R | -0.0455R | +0.1145R | - |
| NY_Overlap | BE_Trail | Impulse_2ATR_Fade | IS | 164 | +0.0273R | -0.1590R | -0.0294R | - |
| NY_Overlap | BE_Trail | Impulse_2ATR_Fade | VALID | 148 | -0.0231R | -0.2150R | -0.0815R | 0.5554 |
| NY_Overlap | BE_Trail | Impulse_2ATR_Fade | HOLDOUT | 65 | -0.1457R | -0.3756R | -0.2156R | - |
| NY_Overlap | BE_Trail | Trend24_Pullback | IS | 3198 | -0.0031R | -0.2122R | -0.0667R | - |
| NY_Overlap | BE_Trail | Trend24_Pullback | VALID | 2267 | -0.0151R | -0.2426R | -0.0843R | 0.0008823 |
| NY_Overlap | BE_Trail | Trend24_Pullback | HOLDOUT | 2026 | +0.0477R | -0.2314R | -0.0372R | - |
| NY_Overlap | BE_Trail | Range_Breakout_6 | IS | 375 | -0.0068R | -0.2172R | -0.0708R | - |
| NY_Overlap | BE_Trail | Range_Breakout_6 | VALID | 255 | +0.0521R | -0.1749R | -0.0170R | 0.8357 |
| NY_Overlap | BE_Trail | Range_Breakout_6 | HOLDOUT | 218 | -0.0890R | -0.3625R | -0.1723R | - |

### USOIL.S
| Session | Exit | Signal | Split | N | Gross ExpR | Net_Std ExpR | Net_ECN ExpR | q_VALID_ECN |
|---|---|---|---|---:|---:|---:|---:|---:|
| NY_Open | Fixed | Impulse_2ATR_Follow | IS | 282 | +0.0657R | -0.3129R | -0.0495R | - |
| NY_Open | Fixed | Impulse_2ATR_Follow | VALID | 177 | +0.1672R | -0.3993R | -0.0052R | 0.9552 |
| NY_Open | Fixed | Impulse_2ATR_Follow | HOLDOUT | 166 | -0.0367R | -0.3894R | -0.1440R | - |
| NY_Open | Fixed | Impulse_2ATR_Fade | IS | 279 | -0.1032R | -0.4833R | -0.2189R | - |
| NY_Open | Fixed | Impulse_2ATR_Fade | VALID | 178 | -0.1609R | -0.7271R | -0.3333R | 0.001628 |
| NY_Open | Fixed | Impulse_2ATR_Fade | HOLDOUT | 162 | +0.1046R | -0.2468R | -0.0024R | - |
| NY_Open | Fixed | Trend24_Pullback | IS | 3001 | +0.0321R | -0.3200R | -0.0751R | - |
| NY_Open | Fixed | Trend24_Pullback | VALID | 2149 | +0.0073R | -0.5519R | -0.1629R | 1.545e-09 |
| NY_Open | Fixed | Trend24_Pullback | HOLDOUT | 1865 | +0.0069R | -0.2874R | -0.0827R | - |
| NY_Open | Fixed | Range_Breakout_6 | IS | 412 | -0.0489R | -0.3733R | -0.1477R | - |
| NY_Open | Fixed | Range_Breakout_6 | VALID | 330 | +0.0158R | -0.4995R | -0.1410R | 0.07743 |
| NY_Open | Fixed | Range_Breakout_6 | HOLDOUT | 376 | +0.0395R | -0.2347R | -0.0439R | - |
| NY_Open | BE_Trail | Impulse_2ATR_Follow | IS | 283 | +0.0773R | -0.3014R | -0.0380R | - |
| NY_Open | BE_Trail | Impulse_2ATR_Follow | VALID | 179 | +0.0157R | -0.5545R | -0.1578R | 0.1528 |
| NY_Open | BE_Trail | Impulse_2ATR_Follow | HOLDOUT | 167 | -0.0434R | -0.3964R | -0.1508R | - |
| NY_Open | BE_Trail | Impulse_2ATR_Fade | IS | 280 | -0.0422R | -0.4229R | -0.1581R | - |
| NY_Open | BE_Trail | Impulse_2ATR_Fade | VALID | 179 | -0.1003R | -0.6669R | -0.2727R | 0.002166 |
| NY_Open | BE_Trail | Impulse_2ATR_Fade | HOLDOUT | 166 | +0.1001R | -0.2522R | -0.0071R | - |
| NY_Open | BE_Trail | Trend24_Pullback | IS | 3233 | +0.0353R | -0.3166R | -0.0718R | - |
| NY_Open | BE_Trail | Trend24_Pullback | VALID | 2327 | +0.0191R | -0.5393R | -0.1509R | 9.302e-11 |
| NY_Open | BE_Trail | Trend24_Pullback | HOLDOUT | 2018 | -0.0042R | -0.2986R | -0.0938R | - |
| NY_Open | BE_Trail | Range_Breakout_6 | IS | 420 | -0.0361R | -0.3599R | -0.1347R | - |
| NY_Open | BE_Trail | Range_Breakout_6 | VALID | 333 | +0.0216R | -0.4924R | -0.1348R | 0.05755 |
| NY_Open | BE_Trail | Range_Breakout_6 | HOLDOUT | 384 | +0.1226R | -0.1510R | +0.0393R | - |
| Full_Liquid | Fixed | Impulse_2ATR_Follow | IS | 677 | +0.0830R | -0.4236R | -0.0712R | - |
| Full_Liquid | Fixed | Impulse_2ATR_Follow | VALID | 499 | +0.1401R | -0.7342R | -0.1260R | 0.09147 |
| Full_Liquid | Fixed | Impulse_2ATR_Follow | HOLDOUT | 436 | -0.0786R | -0.4723R | -0.1984R | - |
| Full_Liquid | Fixed | Impulse_2ATR_Fade | IS | 671 | -0.0883R | -0.5946R | -0.2424R | - |
| Full_Liquid | Fixed | Impulse_2ATR_Fade | VALID | 498 | -0.1072R | -0.9796R | -0.3727R | 2.284e-10 |
| Full_Liquid | Fixed | Impulse_2ATR_Fade | HOLDOUT | 435 | +0.1082R | -0.2858R | -0.0117R | - |
| Full_Liquid | Fixed | Trend24_Pullback | IS | 8063 | +0.0183R | -0.4595R | -0.1271R | - |
| Full_Liquid | Fixed | Trend24_Pullback | VALID | 5856 | +0.0020R | -0.7817R | -0.2365R | 5.528e-52 |
| Full_Liquid | Fixed | Trend24_Pullback | HOLDOUT | 5270 | +0.0086R | -0.3244R | -0.0928R | - |
| Full_Liquid | Fixed | Range_Breakout_6 | IS | 1790 | +0.0078R | -0.4199R | -0.1224R | - |
| Full_Liquid | Fixed | Range_Breakout_6 | VALID | 1341 | -0.0094R | -0.6908R | -0.2168R | 1.578e-11 |
| Full_Liquid | Fixed | Range_Breakout_6 | HOLDOUT | 1303 | +0.0219R | -0.2917R | -0.0735R | - |
| Full_Liquid | BE_Trail | Impulse_2ATR_Follow | IS | 678 | +0.0710R | -0.4359R | -0.0833R | - |
| Full_Liquid | BE_Trail | Impulse_2ATR_Follow | VALID | 504 | +0.1205R | -0.7546R | -0.1458R | 0.02192 |
| Full_Liquid | BE_Trail | Impulse_2ATR_Follow | HOLDOUT | 440 | -0.0510R | -0.4437R | -0.1705R | - |
| Full_Liquid | BE_Trail | Impulse_2ATR_Fade | IS | 675 | -0.0092R | -0.5174R | -0.1639R | - |
| Full_Liquid | BE_Trail | Impulse_2ATR_Fade | VALID | 500 | -0.0170R | -0.8894R | -0.2825R | 1.051e-07 |
| Full_Liquid | BE_Trail | Impulse_2ATR_Fade | HOLDOUT | 440 | +0.1634R | -0.2298R | +0.0437R | - |
| Full_Liquid | BE_Trail | Trend24_Pullback | IS | 8776 | +0.0287R | -0.4487R | -0.1166R | - |
| Full_Liquid | BE_Trail | Trend24_Pullback | VALID | 6381 | +0.0250R | -0.7542R | -0.2121R | 2.807e-55 |
| Full_Liquid | BE_Trail | Trend24_Pullback | HOLDOUT | 5731 | +0.0204R | -0.3112R | -0.0805R | - |
| Full_Liquid | BE_Trail | Range_Breakout_6 | IS | 1858 | +0.0226R | -0.4058R | -0.1078R | - |
| Full_Liquid | BE_Trail | Range_Breakout_6 | VALID | 1387 | +0.0155R | -0.6675R | -0.1924R | 2.183e-11 |
| Full_Liquid | BE_Trail | Range_Breakout_6 | HOLDOUT | 1338 | +0.0676R | -0.2469R | -0.0281R | - |

### XAUUSD
| Session | Exit | Signal | Split | N | Gross ExpR | Net_Std ExpR | Net_ECN ExpR | q_VALID_ECN |
|---|---|---|---|---:|---:|---:|---:|---:|
| NY_Open | Fixed | Impulse_2ATR_Follow | IS | 339 | +0.0372R | -0.0607R | +0.0074R | - |
| NY_Open | Fixed | Impulse_2ATR_Follow | VALID | 186 | +0.0140R | -0.0817R | -0.0151R | 0.8803 |
| NY_Open | Fixed | Impulse_2ATR_Follow | HOLDOUT | 173 | +0.0434R | -0.0039R | +0.0290R | - |
| NY_Open | Fixed | Impulse_2ATR_Fade | IS | 340 | +0.0208R | -0.0778R | -0.0092R | - |
| NY_Open | Fixed | Impulse_2ATR_Fade | VALID | 188 | -0.0455R | -0.1411R | -0.0746R | 0.6008 |
| NY_Open | Fixed | Impulse_2ATR_Fade | HOLDOUT | 174 | -0.0886R | -0.1360R | -0.1031R | - |
| NY_Open | Fixed | Trend24_Pullback | IS | 2947 | +0.0130R | -0.0849R | -0.0168R | - |
| NY_Open | Fixed | Trend24_Pullback | VALID | 2111 | +0.0488R | -0.0426R | +0.0210R | 0.6008 |
| NY_Open | Fixed | Trend24_Pullback | HOLDOUT | 1990 | -0.0073R | -0.0559R | -0.0221R | - |
| NY_Open | Fixed | Range_Breakout_6 | IS | 570 | +0.0685R | -0.0227R | +0.0407R | - |
| NY_Open | Fixed | Range_Breakout_6 | VALID | 366 | -0.0293R | -0.1139R | -0.0551R | 0.5354 |
| NY_Open | Fixed | Range_Breakout_6 | HOLDOUT | 347 | +0.0423R | -0.0036R | +0.0284R | - |
| NY_Open | BE_Trail | Impulse_2ATR_Follow | IS | 341 | +0.0274R | -0.0708R | -0.0025R | - |
| NY_Open | BE_Trail | Impulse_2ATR_Follow | VALID | 187 | +0.0775R | -0.0178R | +0.0485R | 0.6754 |
| NY_Open | BE_Trail | Impulse_2ATR_Follow | HOLDOUT | 173 | +0.0167R | -0.0305R | +0.0024R | - |
| NY_Open | BE_Trail | Impulse_2ATR_Fade | IS | 342 | +0.0610R | -0.0376R | +0.0310R | - |
| NY_Open | BE_Trail | Impulse_2ATR_Fade | VALID | 190 | -0.0707R | -0.1657R | -0.0996R | 0.4086 |
| NY_Open | BE_Trail | Impulse_2ATR_Fade | HOLDOUT | 175 | +0.0417R | -0.0056R | +0.0273R | - |
| NY_Open | BE_Trail | Trend24_Pullback | IS | 3197 | +0.0061R | -0.0919R | -0.0237R | - |
| NY_Open | BE_Trail | Trend24_Pullback | VALID | 2280 | +0.0398R | -0.0513R | +0.0121R | 0.6807 |
| NY_Open | BE_Trail | Trend24_Pullback | HOLDOUT | 2155 | +0.0080R | -0.0403R | -0.0067R | - |
| NY_Open | BE_Trail | Range_Breakout_6 | IS | 579 | +0.0783R | -0.0131R | +0.0505R | - |
| NY_Open | BE_Trail | Range_Breakout_6 | VALID | 371 | +0.0121R | -0.0724R | -0.0136R | 0.8357 |
| NY_Open | BE_Trail | Range_Breakout_6 | HOLDOUT | 359 | +0.0025R | -0.0437R | -0.0115R | - |
| Full_Liquid | Fixed | Impulse_2ATR_Follow | IS | 662 | -0.0260R | -0.1463R | -0.0626R | - |
| Full_Liquid | Fixed | Impulse_2ATR_Follow | VALID | 358 | +0.0139R | -0.0974R | -0.0200R | 0.8238 |
| Full_Liquid | Fixed | Impulse_2ATR_Follow | HOLDOUT | 352 | +0.0081R | -0.0470R | -0.0087R | - |
| Full_Liquid | Fixed | Impulse_2ATR_Fade | IS | 664 | +0.0800R | -0.0406R | +0.0433R | - |
| Full_Liquid | Fixed | Impulse_2ATR_Fade | VALID | 364 | -0.0737R | -0.1848R | -0.1075R | 0.222 |
| Full_Liquid | Fixed | Impulse_2ATR_Fade | HOLDOUT | 354 | +0.0496R | -0.0053R | +0.0329R | - |
| Full_Liquid | Fixed | Trend24_Pullback | IS | 8051 | +0.0073R | -0.1291R | -0.0342R | - |
| Full_Liquid | Fixed | Trend24_Pullback | VALID | 5790 | +0.0258R | -0.0958R | -0.0113R | 0.6008 |
| Full_Liquid | Fixed | Trend24_Pullback | HOLDOUT | 5402 | -0.0267R | -0.0869R | -0.0450R | - |
| Full_Liquid | Fixed | Range_Breakout_6 | IS | 1801 | +0.0409R | -0.0948R | -0.0004R | - |
| Full_Liquid | Fixed | Range_Breakout_6 | VALID | 1252 | -0.0141R | -0.1313R | -0.0498R | 0.234 |
| Full_Liquid | Fixed | Range_Breakout_6 | HOLDOUT | 1264 | +0.0033R | -0.0585R | -0.0155R | - |
| Full_Liquid | BE_Trail | Impulse_2ATR_Follow | IS | 666 | -0.0145R | -0.1351R | -0.0512R | - |
| Full_Liquid | BE_Trail | Impulse_2ATR_Follow | VALID | 361 | +0.0431R | -0.0677R | +0.0093R | 0.8803 |
| Full_Liquid | BE_Trail | Impulse_2ATR_Follow | HOLDOUT | 354 | -0.0016R | -0.0565R | -0.0183R | - |
| Full_Liquid | BE_Trail | Impulse_2ATR_Fade | IS | 671 | +0.1150R | -0.0055R | +0.0783R | - |
| Full_Liquid | BE_Trail | Impulse_2ATR_Fade | VALID | 367 | -0.0580R | -0.1684R | -0.0916R | 0.222 |
| Full_Liquid | BE_Trail | Impulse_2ATR_Fade | HOLDOUT | 357 | +0.0764R | +0.0215R | +0.0597R | - |
| Full_Liquid | BE_Trail | Trend24_Pullback | IS | 8830 | +0.0104R | -0.1266R | -0.0313R | - |
| Full_Liquid | BE_Trail | Trend24_Pullback | VALID | 6366 | +0.0312R | -0.0906R | -0.0059R | 0.7605 |
| Full_Liquid | BE_Trail | Trend24_Pullback | HOLDOUT | 5938 | -0.0286R | -0.0889R | -0.0470R | - |
| Full_Liquid | BE_Trail | Range_Breakout_6 | IS | 1860 | +0.0452R | -0.0911R | +0.0037R | - |
| Full_Liquid | BE_Trail | Range_Breakout_6 | VALID | 1294 | -0.0175R | -0.1351R | -0.0533R | 0.1495 |
| Full_Liquid | BE_Trail | Range_Breakout_6 | HOLDOUT | 1306 | -0.0117R | -0.0735R | -0.0305R | - |

## 6. Diagnosis & Next Methodology
### Diagnosis
- **Gross-Positive vs Net-Positive**: Out of 80 configurations, **20** achieved positive Gross ExpR across all 3 splits (`IS`, `VALID`, `HOLDOUT`), **4** survived `Net_ECN` (`0.35x` spread), and **2** survived `Net_Std` (`1.15x` spread).
- **Best HOLDOUT Net_Std**: `GBPJPY | NY_Overlap | Fixed | Impulse_2ATR_Follow` -> `HOLDOUT Net_Std = +0.0532R` (N=65, `VALID Net_Std = -0.2485R`).
- **Best HOLDOUT Net_ECN**: `GBPJPY | NY_Overlap | Fixed | Impulse_2ATR_Follow` -> `HOLDOUT Net_ECN = +0.2131R` (N=65, `VALID Net_ECN = -0.1147R`, `q_VALID = 0.4696`).
- **Structural Friction**: Standard retail spread+slippage (`1.15x`) remains a severe hurdle on M5 (`ATR14` is small relative to spread on `USA100`/`GER40`/`USOIL.S`/`GBPJPY`/`XAUUSD`), whereas ECN pricing (`0.35x`) materially reduces the cost drag.

### Next Methodology
1. **Limit-Order / Maker Entry**: Replace market-order entry (`1.15x` spread) with passive limit-order entry at pullback/breakout levels to eliminate half-spread crossing and test fill-rate sensitivity.
2. **Higher Timeframe / Larger ATR Denominator**: Move from `M5` (`MaxHold=60m`) to `M15`/`M30` (`MaxHold=2h..4h`) so `1.5 * ATR` is 2–3x larger relative to fixed spread.
3. **Vol-Regime & Event Gating**: Combine `BE_Trail` with volatility-expansion filters (e.g. only trade when `ATR14 > rolling_20d_med_ATR14`) so spread-to-ATR ratio is minimized.

