# xau-quant: XAUUSD research -> ONNX -> MT5 EA
Broker terminal: HFMarketsGlobal-Demo4 (MT5 macOS/Wine). Fokus XAUUSD.

## Langkah 1: ekspor data
1. Salin `mql5/ExportBars.mq5` ke `MQL5/Scripts/` terminal, buka MetaEditor, compile (F7).
2. Di MT5 jalankan script (Navigator > Scripts > ExportBars), InpSymbol=XAUUSD, TF=M1, Years=3.
   Hasil: `MQL5/Files/XAUUSD_M1.csv` dan `XAUUSD_spec.csv`.
3. Unggah keduanya ke Google Drive `MyDrive/xau/`.

## Langkah 2: riset di Colab
Unggah `notebooks/01_xauusd_research.ipynb`, jalankan semua sel. Regenerasi ipynb dari .py:
`python3 tools/build_ipynb.py notebooks/01_xauusd_research.py notebooks/01_xauusd_research.ipynb`

## Gerbang lolos sebelum lanjut ke EA
PF > 1.3, expectancy > 0.1R, maxDD < 15%, mayoritas fold OOS positif, lalu forward test demo >= 4 minggu.
Catatan: waktu data = server time broker; EA live harus memakai server time yang sama untuk fitur `hour`/`dow`.

## Ekspor data (satu kali jalan)
- `ExportBars` : InpSymbols=XAUUSD,EURUSD,USDJPY, M1, 5 tahun -> `<SYM>_M1.csv` + `<SYM>_spec.csv`
- `ExportCalendar` : kalender ekonomi USD/EUR/JPY/GBP/CNY (importance >= moderate) -> `calendar.csv`
Salin hasil dari `MQL5/Files/` ke `data/` (atau ke Google Drive untuk Colab).

## Riset
- `notebooks/01_xauusd_research.py` : baseline M5 (tanpa edge)
- `notebooks/02_xauusd_v2.py` : kandidat breakout/fade + meta-label M15 (tanpa edge)
- `tools/event_study.py` : reaksi emas terhadap rilis data USD (butuh calendar.csv). Hasil ringkas di `RESULTS.md`.
