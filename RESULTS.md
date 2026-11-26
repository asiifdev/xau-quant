# Hasil riset (data: HFM demo, XAUUSD/EURUSD/USDJPY M1, 2021-11 s/d 2026-11)

| Eksperimen | Setup | Hasil OOS (setelah spread+slippage) |
|---|---|---|
| v1 (data 3 th) | M5, indikator standar, LightGBM long/short, SL 1 ATR | PF 0.88, expR -0.18, AUC 0.50, biaya 0.14R |
| v2 (data 5 th) | M15, kandidat breakout/fade 8 jam, fitur sesi+lintas aset+PDH/PDL, meta-label, SL 1.5 ATR, TP 3 ATR | Baseline breakout PF 1.00, fade PF 0.92; meta-model PF 0.95, expR -0.023, AUC 0.517, maxDD -22%, 826 trade |

Kesimpulan: belum ada edge yang bisa diperdagangkan. Biaya sudah turun ke 0.077R, sinyal masih sangat lemah (AUC 0.517).
Hasil per fold tidak stabil (fold awal positif, 2025-2026 negatif).
Gerbang lolos: PF > 1.3, expR > 0.1R, maxDD < 15%, mayoritas fold positif.

| v3 event study | 2.154 rilis USD importance tinggi (2021-2026), kalender MT5 (UTC -> server NY+7), entry t0+2m searah flag impact, tahan 15m | mean -$0.20/oz, WR 48%, t=-1.3, negatif di 4 dari 6 tahun; kejutan besar tidak bereaksi lebih kuat. Lonjakan vol 3.2x tapi arah tidak terprediksi |

Catatan: bug zona waktu (offset tetap vs DST) ditemukan dan diperbaiki sebelum kesimpulan v3 dibuat. Kalender MT5 = UTC.
Hasil positif per jenis event (mis. NFP +$1.2, n=57) berasal dari ~12 kelompok yang diuji sekaligus; dianggap kebetulan statistik sampai terbukti di data baru.
Kegunaan praktis: jendela rilis menimbulkan gerak 3x normal -> dipakai sebagai news-blackout di risk layer EA.

| v4 trend D1 multi-aset | TSMOM lookback 20/60/120, vol-target 10%, biaya spread+swap HFM, 2021-2026 | Portofolio 3 aset: CAGR +1.3%, Sharpe 0.25, maxDD -6.5% (gross tanpa biaya +3.8%). XAU saja +7.0%/thn Sharpe 0.82 (B&H +14.4% Sharpe 0.81, DD -35%); EURUSD -2.5%, USDJPY -1.0% |

Catatan: hasil XAU didominasi bull market 2025-2026 (+24%, +10%); tidak membuktikan edge. Swap XAU long -73.56 pt/malam (~$0.74/oz) memakan sebagian besar return posisi long.
Langkah validasi berikut: export D1 2016-2026 (InpTF=D1, InpYears=10) untuk menguji rezim 2017-2021 (gold sideways/range).

| v5 validasi jangka panjang | Trend D1 aturan sama, XAU 2017-2026 (EUR/JPY 2016-2026), spread konstan dari M1 + swap | XAU trend CAGR +3.3% Sharpe 0.41 (B&H +11.4% Sharpe 0.73); 2017-2021 CAGR -0.6% Sharpe -0.03; portofolio 3 aset CAGR -0.3% Sharpe -0.02. Profil agresif (tvol 0.35): CAGR 8.2% tapi maxDD -63% |

Kesimpulan v5: hasil v4 (XAU +7%, Sharpe 0.82) adalah artefak bull market 2022-2026. Tidak ada strategi dari riset ini yang lolos gerbang. Agresif = skala risiko, bukan edge (Sharpe konstan antar profil).
Kualitas data: XAUUSD D1/H4 punya timestamp ganda identik di batas potongan mingguan (sudah dibuang, exporter diperbaiki); spread history lama = 0; USDJPY_M15 berhenti 2026-08-14 (tidak lengkap).

| v6 scalper M5 (XauScalp_EA), MT5 Strategy Tester, tick (riil hanya sejak 2026-09-10, sisanya generate dari M1), deposit 10.000 USD | Breakout 4 jam, SL 1.0 ATR, TP 1.5 ATR, time-stop 2 jam, news blackout, spread/ATR filter | Agresif (risiko 1%/trade): -29.6% dalam 6 minggu (144 trade, TP 28%) lalu kill-switch. Diagnostik risiko 0.25% tanpa kill-switch, ±23 bulan (2.029 trade): saldo 6.401 USD (-36%), TP 744 vs SL 1.267 (win-rate ~37%, impas ~48%); tidak ada bulan yang konsisten di atas impas |

Kesimpulan v6: kerugian sistemik, bukan kebetulan. Scalping breakout M5 tidak punya edge setelah biaya. Jangan dipasang live. Tester MT5 jalan via MCP; bentrok port 3001 dengan API Node diatasi dengan memulai agen lebih dulu (run dua kali berurutan), tanpa mengubah service.

| v7 jaringan saraf (Conv1D+GRU, 96 bar M5, XAU+EURUSD+USDJPY, 14 fitur), walk-forward 12 fold (train 24 bln, val 2, test 3), MPS | label triple-barrier SL1.0/TP1.5 ATR setelah biaya (0.205R) | AUC OOS rata-rata long 0.5019 / short 0.5059; fold > 0.53: 0/12 (maks 0.527). Trade OOS 695: WR 40.4%, PF 0.80, expR -0.174, maxDD -46% (risiko 0.5%/trade). Val-loss datar sejak epoch 0 = tidak belajar di atas base rate. Gerbang GAGAL, ONNX tidak diekspor |

Kesimpulan v7: jaringan saraf sekuensial tidak menemukan sinyal di data OHLC+spread+korelasi FX broker ritel. Bukan masalah implementasi: informasinya tidak ada di input.

| v8 sapu biaya scalper M5 (tools/scalp_cost_sweep.py; replika aturan EA, 2025-01..2026-11, news blackout, 1 posisi) | Biaya 0.00 sampai 0.35 USD/oz | Replika cocok dengan tester (2093 vs 2029 trade, equity 0.59x vs 0.64x @0.25%). Biaya 0: PF 0.97, expR -0.008R. Biaya 0.35: PF 0.87, expR -0.101R. Tidak ada tingkat biaya yang membuat untung |

Koreksi: estimasi awal "expectancy sebelum biaya ~ +0.1R" SALAH; sebenarnya ~0R. Akun raw spread tidak menyelamatkan strategi ini; breakout M5 tidak punya edge bruto.

| v9 grid RSI/MACD/EMA (tools/indi_grid.py, replika XauIndi_EA M15, 2.412 konfigurasi, IS 2021-11..2024-06, OOS 2024-07..2026-11) | mode RSI-cross / MACD-cross / RSI50+MACD, filter EMA 50/100/200, SL 1-2 ATR, TP 1-3 ATR, hold 24/48, sesi | IS: tidak ada konfigurasi dengan t>2 (terbaik t=0.76). OOS: median expR -0.062R, hanya 8.4% konfigurasi PF>1, 0% t>2. Korelasi peringkat IS vs OOS = +0.014 (optimasi tidak menggeneralisasi). Top-10 IS (PF 1.05-1.12) jatuh ke PF 0.66-1.01 di OOS |

Kesimpulan v9: kombinasi indikator klasik tidak punya edge; mengubah-ubah konfigurasi hanya mencari noise. EA XauIndi_EA siap dipakai di Strategy Tester MT5 (OnTester kustom: PF*sqrt(n)/DD, n>=150) bila ingin ditinjau.

| v10 optimizer MT5 (genetic, XauIndi_EA XAUUSD M15, back 2021-11..2024-06 / forward 2024-07..2026-11, m1 ohlc, deposit 10k USD, kriteria custom PF*sqrt(n)/DD) | 176 percobaan (data/xi_opt_results.csv, data/xi_opt_report.xml) | Back-stage: hanya 2 dari 176 lolos kriteria (>=150 trade & profit>0); keduanya gagal di forward (Forward Result 0; satu PF 1.04 dg 139 trade, satu PF 0.80). Forward: rata-rata profit -$1.188 (-11.9%) per konfigurasi, 31% profit>0 (semua mode RSI), maks +$1.127. Pemenang forward dipilih memakai data forward = bukan bukti |

Kesimpulan v10: optimizer MT5 mengonfirmasi grid Python (v9): tidak ada konfigurasi yang bagus di in-sample dan out-of-sample sekaligus.

| v11 mega search (tools/mega_search.py): 10.290 konfigurasi acak, M5/M15, 5 keluarga sinyal (RSI cross, MACD cross, RSI50+MACD, Bollinger reversion, EMA cross), filter EMA, SL 0.5-3 / TP 0.5-4 ATR, hold 6-96 bar, sesi, maks 4-20 trade/hari. Segmen: TRAIN <2024-01, VALID 2024-01..2025-06, HOLDOUT 2025-07..2026-11 (sekali) | Gerbang: t_valid > 4.29 (Bonferroni), >=1500 trade, holdout expR>0 & t>=2 | Lolos gerbang: 0. Hanya 0.02% (2 konfig) t_valid>2. Median expR: train -0.159, valid -0.118, holdout -0.067; 5.9% PF>1 di holdout. Top-1% (train+valid) runtuh ke median expR holdout -0.004 (impas). Konfigurasi agresif (>=1500 trade): median expR holdout -0.069, 3.4% PF>1 |

Kesimpulan v11: konfigurasi agresif (banyak trade) justru paling buruk karena biaya per trade. Korelasi valid-holdout +0.6 mencerminkan struktur biaya (banyak trade = rugi lebih besar), bukan keahlian. Hasil terbaik yang bisa dicapai pencarian = impas.

| v12 multi-instrumen (tools/cost_screen.py, tools/mega_search2.py): 8 simbol diekspor (5 th M1) lewat MCP; biaya/ATR M5: GER40 0.08, USA100 0.11, XAUUSD 0.11, USA500 0.17, FX 0.46-0.57, BTC 0.56, XAG 0.76, USOIL.S 0.62, ETH 0.98. Pencarian 12.000 konfigurasi/simbol (protokol v11: TRAIN/VALID/HOLDOUT, gerbang Bonferroni) untuk XAUUSD, GER40, USA100, USA500 | Lolos gerbang: 0 di semua simbol. Holdout median expR: XAUUSD -0.064, GER40 -0.046 (16.6% PF>1), USA100 -0.088, USA500 -0.119. Top-1% train+valid runtuh ke median expR holdout -0.011..+0.005 (impas) |

Kesimpulan v12: biaya murah (indeks) mengurangi kerugian tetapi tidak menciptakan edge. Tidak ada instrumen+indikator yang lolos. GER40 terbaik tetapi hanya mendekati impas.

| v13 Market Behavior Lab (tools/behavior_discovery.py, exp_ohlc_deep_dive.py, tick_microstructure.py, exp_lab_manifold.py, exp_lab_tick_hawkes.py, exp_lab_exogenous.py) | P0 tick pipeline (4.06M ticks XAUUSD+GER40) + EXP-002..005 + H5 tick microstructure + PCA/Transfer Entropy + Tick-Clock/Absorption + Macro (DXY/US10Y/VIX/GC=F) & Binance Futures (OI/Funding/Taker) | Directional alpha OOS+biaya: 0 lolos HOLDOUT (TE BTC->Indeks positif di VALID lalu meluruh di HOLDOUT >= 2025-07; sub-minute tick-rule dimakan spread). Yang terbukti OOS: Tick-Burst > IS_p90 memicu 1.87x (1m) & 1.92x (5m) volatilitas (p < 1e-27), GARCH(1,1) M15 kalahkan Roll20 di 10/11 simbol, Tick-Clock turunkan kurtosis. Ringkasan lengkap di `reports/research_synthesis_v1.md` |

Kesimpulan v13: prediksi arah jangka pendek/harian di OHLC atau tick-rule CFD sudah ter-arbitrase; fondasi yang valid secara empiris adalah Layer 1 (Volatility/Regime/Tick-Burst/Spread Gate) + riset lanjutan pada sub-hour lead-lag (M1/M5) atau volatility-convexity.

| v14 Out-of-the-Box Labs (tools/exp_session_physics.py, exp_cross_sectional.py, exp_ml_fusion.py, exp_multi_atr_convexity.py) | 4 jalur paralel (IS <2024-01, VALID 2024-01..2025-06, HOLDOUT >=2025-07, net spread+slip+swap) | **Lolos konsisten IS/VALID/HOLDOUT:** (1) `D1 LO_Top2_VolTgt10` rotasi 11-aset: Net Sharpe `+1.38 / +1.37 / +1.21` (CAGR `13.6%–14.8%`, MaxDD `-5.7%..-9.2%`); `H4 PosMom` HOLDOUT Net Sharpe `+1.56`; (2) **11/48** setup `Multi-ATR (SL 2.0 ATR)` positif di 3 split (`S3_Donch48 USA100 H1` HOLDOUT PF `1.72, ExpR +0.278`; `S1_Cont BTCUSD H1` `+0.209/+0.275/+0.142 R`; `S2_Trail2.0 XAUUSD H4` HOLDOUT PF `1.50`); (3) `ML Macro Fusion`: `USA100 H4 LogReg_L2` HOLDOUT `PF 1.84, ExpR +0.303, t=+2.37`. Session calendar `0/266` lolos Bonferroni |

Kesimpulan v14: ketika biaya ditekan `< 2%` dari risiko (`SL 2.0 ATR` di H1/H4) dan modal dirotasi lintas-aset (`LO_Top2_VolTgt10` 11 aset) atau digabung fitur makro+cross-asset (`USA100 H4 LogReg_L2`), barulah muncul *survivor* OOS positif yang konsisten setelah seluruh biaya.
