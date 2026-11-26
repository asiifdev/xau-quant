# Research Synthesis v1 — Market Behavior Lab (`xau-quant`)

**Tanggal:** 2026-11-27  
**Workspace:** `/Users/a/projects/xau-quant`  
**Sumber Data Terverifikasi:**
1. **5-Year M1/M15/H1 OHLC (`data/*_M1.csv`):** 11 instrumen (`IS < 2024-01-01`, `VALID 2024-01-01..2025-06-30`, `HOLDOUT >= 2025-07-01`).
2. **Real MT5 Tick Parquet (`data/lake/ticks/**/*.parquet`):** `4.064.875` ticks (`XAUUSD`: `3.217.225` ticks; `GER40`: `847.650` ticks; 5 hari bursa `2026-11-19..2026-11-25`, `0` crossed/locked/non-monotonic quotes).

---

## 1. Status Pipeline Data (P0 Terverifikasi End-to-End)
- **Collectors MQL5:** `MBL_TickBackfill.mq5` dan `MBL_TickIncremental.mq5` keduanya telah dilengkapi `ComputeFileSha256()` (`CRYPT_HASH_SHA256`), format `created_at_utc` ISO-8601, dan atomic `.manifest.json` (`mbl_batch_manifest_v1`), ter-compile `0 errors, 0 warnings`.
- **Konfigurasi Waktu:** Server `HFMarketsGlobal-Demo4` terverifikasi berada di `UTC+2` (`server_utc_offset_minutes: 120` di `configs/local.yaml`).
- **Ingestion:** `.venv/bin/mbl ingest` memproses 336 batch (312 committed baru + 24 skipped existing), `0` quarantined, `0` errors.

---

## 2. Apa yang Terbukti NYATA vs Apa yang Gagal (Bukan Asumsi)

### A. Hipotesis Arah yang Gugur (0 Strategi Lolos OOS + Biaya)
| Eksperimen | Ruang Uji | Hasil OOS / HOLDOUT | Kesimpulan Empiris |
|---|---|---|---|
| **v9–v12** (Indikator klasik) | >34.000 konfig (RSI, MACD, BB, EMA) | **0** lolos gerbang | Tidak ada edge di indikator klasik |
| **EXP-005** (H1 Crypto → TradFi Lead-Lag) | 8 pasangan Bonferroni (`BTC/ETH → USA100/500/GER40/GBPJPY`) | `Net R (O→C)` HOLDOUT **negatif di 8/8 pasangan** (`-0.0083 R` s/d `-0.6502 R`) | Efek tampak hanya berasal dari *reopen gap* & meluruh di HOLDOUT |
| **EXP-003** (Causal HMM 1-bar rule) | 40 aturan (K=2 & K=3, 5 simbol) | **0 / 40** positif di VALID & HOLDOUT | Regime HMM tidak memprediksi arah 1-bar |
| **EXP-004** (Compression → Expansion) | 20 aturan (`ATR(6)/ATR(48) < IS_q20`) | **0 / 20** lolos Bonferroni | Breakout pasca-kompresi gagal di HOLDOUT |
| **H5** (Tick-rule / Micro-return `1s–300s`) | 4,06 juta tick (`XAUUSD` + `GER40`) | `p = 2.08e-207` (XAU 1s) & `1.26e-111` (GER40 1s) **gross**, namun net `-0.278` s/d `-1.095` | 100% dimakan oleh spread CFD (`0.36` XAU, `1.11` GER40) |

### B. Perilaku Pasar yang Terbukti Konsisten & Replicable OOS
1. **Volatility Clustering (`EXP-002`):**
   - `GARCH(1,1)` kausal 1-step-ahead menghasilkan OOS $R^2 > 0$ di semua simbol, dan mengalahkan `Roll20` pada **10/11 simbol di M15** (mis. `XAUUSD` `0.0753` vs `0.0705`, `XAGUSD` `0.0818` vs `0.0731`, `BTCUSD` `0.0703` vs `0.0442`, `USA100` `0.0691` vs `0.0360`).
2. **Causal HMM Volatility Separation (`EXP-003`):**
   - State HMM kausal memisahkan rezim volatilitas dengan rasio ~`2x` secara konsisten hingga HOLDOUT (`XAUUSD` `0.161%` vs `0.333%`; `GER40` `0.166%` vs `0.379%`).
3. **Tick-Burst Volatility Precursor (`H5`):**
   - Ketika intensitas kedatangan tick melewati persentil-90 in-sample (`ticks/min > IS_p90`), volatilitas `1m` dan `5m` ke depan di OOS melonjak **`1.87x` (1m)** dan **`1.92x` (5m)** secara identik di kedua aset:
     - `XAUUSD`: `1m` `p = 7.65e-28`, `5m` `p = 2.26e-35`
     - `GER40`: `1m` `p = 8.66e-28`, `5m` `p = 1.59e-30`
4. **Execution Cost & Session Structure (`H5`):**
   - `GER40` spread melebar drastis di jam server `03..08` (`median = 4.51–5.31`) dibanding jam aktif `10..22` (`median = 1.11`).
   - `XAUUSD` spread stabil di `0.36` pada jam `01..22`, melebar di jam `23` (`0.43`).

---

## 3. Metodologi Acuan Pasti yang Direkomendasikan (Berbasis Bukti)

Karena **sinyal arah berbasis OHLC tunggal + spread CFD ritel telah teruji negatif secara menyeluruh**, trobosan yang valid secara ilmiah adalah memisahkan sistem menjadi **2 lapisan tegas**:

1. **Lapisan 1 — Adaptive Volatility, Regime & Execution Engine (Sudah Terbukti):**
   - **Volatility State:** `GARCH(1,1)` M15 + `Causal HMM` H1 + **Tick-Burst Detector (`ticks/min > p90`)** untuk mendeteksi ekspansi volatilitas real-time (`1.87x–1.92x`) sebelum bar OHLC selesai terbentuk.
   - **Execution Gate:** Blokir eksekusi saat spread > `1.2x median` (otomatis menyaring jam Asia `GER40` `03..08` dan rollover `XAUUSD` `23..00`) + *news blackout* `v3`.
   - **Kegunaan langsung:** Dynamic position sizing, adaptive stop/TP scaling, dan *false-breakout / illiquid-hour protection*.

2. **Lapisan 2 — Sumber Informasi Eksogen untuk Directional Edge (Tahap Riset Berikutnya):**
   - Menguji fitur **di luar OHLC broker CFD**, karena di sanalah informasi *positioning* & *lead-lag* riil berada:
     - **Track Alpha-1 (Crypto Derivatives):** Binance Futures *funding rate*, *open interest*, *taker buy/sell volume*, dan *basis* terhadap spot (`BTCUSDT` / `ETHUSDT`) dengan biaya *maker/taker* exchange (bukan spread CFD).
     - **Track Alpha-2 (Cross-Venue Gold / Macro):** Perbandingan harga *live* `XAUUSD` CFD vs futures/proxy makro (`DXY`, `US10Y`, atau *cross-broker* tick lead-lag) di atas Lapisan 1.


---

## 4. Hasil 3 Lab Out-of-the-Box (Paralel)

| Lab / Paradigma | Skrip & Laporan | Temuan Struktural Nyata | Hasil Gate OOS / HOLDOUT (Net Biaya) |
|---|---|---|---|
| **Lab 1: Manifold (PCA) & Symbolic Transfer Entropy** | [exp_lab_manifold.py](file:///Users/a/projects/xau-quant/tools/exp_lab_manifold.py) / [lab_manifold.md](file:///Users/a/projects/xau-quant/reports/lab_manifold.md) | `PCA(3)` menjelaskan `68.0%` varians 11 aset; `TE` menemukan aliran informasi kuat `BTC/ETH -> GER40/USA500/USA100` (`Z = 57..108`) yang masih positif di `VALID` (`+0.07..+0.095 R`) | **0 lolos HOLDOUT** (`>= 2025-07`): PCA residual negatif, dan sinyal `TE` `1h` meluruh di HOLDOUT (`BTCUSD->GER40` `+0.0519 R, p=0.209`; lainnya `-0.03..-0.055 R`) |
| **Lab 2: Tick-Clock & Liquidity Absorption** | [exp_lab_tick_hawkes.py](file:///Users/a/projects/xau-quant/tools/exp_lab_tick_hawkes.py) / [lab_tick_hawkes.md](file:///Users/a/projects/xau-quant/reports/lab_tick_hawkes.md) | **Tick-Clock** menurunkan *excess kurtosis* secara bersih (mis. `GER40` IS `7.57 -> 1.74`) | **0 lolos HOLDOUT** setelah spread riil (`0.36` XAUUSD, `1.11` GER40) baik di *Absorption Burst* maupun transisi intensitas `10s` |
| **Lab 3: Exogenous Macro & Binance Futures** | [exp_lab_exogenous.py](file:///Users/a/projects/xau-quant/tools/exp_lab_exogenous.py) / [lab_exogenous.md](file:///Users/a/projects/xau-quant/reports/lab_exogenous.md) | Mengunduh `4.500` bar 1h + `funding/OI/taker` Binance Futures serta `5 tahun` `DXY/US10Y/VIX/GC=F` | **0 lolos gate** (`VALID > 0 & HOLDOUT > 0 & p < 0.05`) di `BTCUSDT/ETHUSDT` (biaya maker/taker) maupun `XAUUSD` (`D1/H1`) |

### Implikasi Nyata dari Seluruh Laboratorium
1. **Bukti Empiris Terkuat yang Tidak Terbantahkan:** Yang secara konsisten bertahan hingga `HOLDOUT` dan `OOS` lintas instrumen bukanlah prediksi arah 1-bar/harian, melainkan **prediktabilitas fase volatilitas & aktivitas** (`GARCH(1,1)` M15 `R² = 0.0753`, `Causal HMM` pemisahan `2x`, `Tick-Clock` normalisasi kurtosis, dan `Tick-Burst > p90` yang memicu `1.87x–1.92x` volatilitas `1m/5m` pada `p < 1e-27`).
2. **Kenapa `TE` `BTC -> Indeks` sukses di `IS` & `VALID` lalu meluruh di `HOLDOUT` (`>= 2025-07`)?** Efek *lead-lag* 1 jam sudah ter-arbitrase ke skala **menit/detik** (sub-hour), sedangkan *macro* harian (`t-1`) sudah masuk ke harga pembukaan sebelum ritel bisa masuk.
3. **Arah Riset Lanjutan yang Paling Masuk Akal:**
   - **Sub-hour / M1 Cross-Asset Transfer Entropy** (menguji apakah `BTCUSD` / `GC=F` memimpin `XAUUSD` / `USA100` / `GER40` di skala `1m–5m` bukan `1h`), **atau**
   - **Volatility-Convexity / Asymmetric Payoff Architecture** yang dibangun langsung di atas *Tick-Burst + GARCH + HMM + Spread Gate* (memprediksi *kapan* ekspansi terjadi dan mengelola *tail-payoff*, bukan menebak arah di pasar sepi).


---

## 5. Uji Lanjutan: Sub-Hour TE (`M1/M5`) & Tick-Burst Convexity (`Bid/Ask`)

- **Sub-Hour Transfer Entropy (`M1/M5`, [exp_subhour_te.py](file:///Users/a/projects/xau-quant/tools/exp_subhour_te.py) / [exp_subhour_te.md](file:///Users/a/projects/xau-quant/reports/exp_subhour_te.md)):**
  - `90 / 90` pasangan signifikan Bonferroni (`p = 0.000200`) di `IS` pada `M5` (`USA100 -> USA500` `7.02 mbits`) maupun `M1` (`USA500 -> USA100` `8.32 mbits`).
  - Namun **0 / 12** pasangan teratas di `M5` dan **0 / 12** di `M1` menghasilkan `Net expR > 0` setelah spread + 15% slippage (`1-bar` dan `3-bar` hold) di `IS`, `VALID`, maupun `HOLDOUT` (mis. `USA500->USA100` HOLDOUT `-0.1097 R` M5 / `-0.2558 R` M1).
- **Tick-Burst Convexity (`4.06M` ticks `bid/ask` riil, [exp_tick_burst_convexity.py](file:///Users/a/projects/xau-quant/tools/exp_tick_burst_convexity.py) / [exp_tick_burst_convexity.md](file:///Users/a/projects/xau-quant/reports/exp_tick_burst_convexity.md)):**
  - Dengan `SL = 1.5x median spread` (`0.36` XAUUSD, `1.11` GER40), seluruh variasi (`A_Momentum`, `B_Fade`, `C_OCO_Straddle`) pada gate `p90` & `p95` menghasilkan *net expectancy* negatif di `IS/VALID/HOLDOUT` (terkena *whipsaw* di dalam *noise* `~0.5x spread` setelah biaya masuk).


---

## 6. Terobosan Out-of-the-Box (Lab A–D: Multi-Horizon, Cross-Sectional & ML Macro Fusion)

Ketika riset keluar dari *micro-stops* dan *single-asset 1-bar* menuju **Multi-Asset Cross-Sectional Rotation**, **Multi-ATR Tail Convexity**, dan **Macro+Cross-Asset ML Fusion** (seluruhnya dengan split `IS < 2024-01`, `VALID 2024-01..2025-06`, `HOLDOUT >= 2025-07` + spread + 15% slippage + *overnight swap*):

1. **PEMENANG UTAMA — `D1` & `H4` 11-Asset Cross-Sectional Rotation ([exp_cross_sectional.py](file:///Users/a/projects/xau-quant/tools/exp_cross_sectional.py) / [lab_cross_sectional.md](file:///Users/a/projects/xau-quant/reports/lab_cross_sectional.md)):**
   - **`D1 LO_Top2_VolTgt10`** (Long-Only Top-2 *volatility-adjusted momentum* di antara 11 aset, target volatilitas 10%):
     - **IS:** Net Sharpe **`+1.38`**, CAGR `+13.63%`, MaxDD `-5.70%`
     - **VALID:** Net Sharpe **`+1.37`**, CAGR `+14.78%`, MaxDD `-7.89%`
     - **HOLDOUT:** Net Sharpe **`+1.21`**, CAGR `+13.75%`, MaxDD `-9.22%`
   - **`H4 LO_Top2_VolTgt10_PosMom`:** Net Sharpe **`+1.38` (IS) / `+0.93` (VALID) / `+1.56` (HOLDOUT)**, HOLDOUT CAGR `+15.75%`, MaxDD `-10.28%`.
2. **Multi-ATR Tail Convexity (`SL = 2.0 ATR`, [exp_multi_atr_convexity.py](file:///Users/a/projects/xau-quant/tools/exp_multi_atr_convexity.py) / [lab_multi_atr_convexity.md](file:///Users/a/projects/xau-quant/reports/lab_multi_atr_convexity.md)):**
   - **11 / 48** konfigurasi positif konsisten di **ketiga split (`IS > 0, VALID > 0, HOLDOUT > 0`)**:
     - `S3_Donch48 USA100 H1` (kompresi `ATR14/ATR96 < 0.85` + breakout 48h): HOLDOUT `N=88, PF=1.72, ExpR=+0.278, MaxDD=3.9R, t=+1.75`
     - `S1_Cont BTCUSD H1` (kelanjutan shock `|r| > 2.5 ATR`): IS `+0.209 R`, VALID `+0.275 R`, HOLDOUT `+0.142 R`
     - `S2_Trail2.0 XAUUSD H4` (transisi rezim volatilitas): IS `+0.061 R`, VALID `+0.046 R`, HOLDOUT `+0.117 R (PF=1.50, MaxDD=2.2R)`
3. **Non-Linear ML Macro + Cross-Asset Fusion ([exp_ml_fusion.py](file:///Users/a/projects/xau-quant/tools/exp_ml_fusion.py) / [lab_ml_fusion.md](file:///Users/a/projects/xau-quant/reports/lab_ml_fusion.md)):**
   - `USA100 H4 LogReg_L2`: HOLDOUT `N=78, WR=56.4%, PF=1.84, Net ExpR=+0.303, MaxDD=4.42R, t=+2.37 (+23.62 R)`.
   - `USA100 D1 HistGB`: HOLDOUT `N=14, WR=64.3%, PF=4.07, Net ExpR=+0.506, MaxDD=1.01R, t=+2.00`.
   - `GER40 H4 Ridge`: HOLDOUT `N=83, PF=1.39, Net ExpR=+0.158, t=+1.24`.
4. **Session & Calendar Physics ([exp_session_physics.py](file:///Users/a/projects/xau-quant/tools/exp_session_physics.py) / [lab_session_physics.md](file:///Users/a/projects/xau-quant/reports/lab_session_physics.md)):**
   - `0 / 266` sel *Day-of-Week × Session* lolos Bonferroni — aturan kalender sesi tunggal bukan edge mandiri.
