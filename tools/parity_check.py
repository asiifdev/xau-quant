#!/usr/bin/env python3
"""Uji paritas: sinyal EA (DumpSignals.mq5 -> XauTrend_signals_XAUUSD.csv) vs riset Python (notebooks/03).
Usage: python3 tools/parity_check.py [data_dir]   (CSV dump harus ada di data_dir)"""
import sys, numpy as np, pandas as pd
D = sys.argv[1] if len(sys.argv) > 1 else "data"
m = pd.read_csv(f"{D}/XAUUSD_M1.csv"); m["time"] = pd.to_datetime(m.time, unit="s")
m = m.drop_duplicates("time").set_index("time").sort_index()
x = m.groupby(m.index.floor("D")).close.last(); x = x[x.index.dayofweek < 5]
sig = sum(np.sign(x / x.shift(L) - 1) for L in (20, 60, 120)) / 3
vol = x.pct_change().ewm(span=20).std() * np.sqrt(252)
py = pd.DataFrame({"sig_py": sig, "vol_py": vol, "close_py": x})
ea = pd.read_csv(f"{D}/XauTrend_signals_XAUUSD.csv"); ea["date"] = pd.to_datetime(ea.date_next_bar)
ea = ea.set_index("date")[["close_used", "sig", "vol"]].rename(columns={"sig": "sig_ea", "vol": "vol_ea"})
j = py.join(ea, how="inner").dropna()
j = j[j.index >= j.index.min() + pd.Timedelta(days=0)]
print(f"baris dibandingkan: {len(j)}  {j.index.min().date()} -> {j.index.max().date()}")
print(f"close sama (|selisih|<0.05): {(abs(j.close_py-j.close_used)<0.05).mean():.1%}")
print(f"sinyal sama persis: {(j.sig_py.round(4)==j.sig_ea.round(4)).mean():.1%}")
rel = (j.vol_py - j.vol_ea).abs() / j.vol_py
print(f"vol: median selisih relatif={rel.median():.2e}  p99={rel.quantile(.99):.2e}")
bad = j[(j.sig_py.round(4) != j.sig_ea.round(4))]
print("contoh ketidakcocokan sinyal:\n", bad.head(5).to_string() if len(bad) else "(tidak ada)")
ok = (j.sig_py.round(4) == j.sig_ea.round(4)).mean() > 0.98 and rel.quantile(.99) < 0.01
print("\nHASIL PARITAS:", "LOLOS" if ok else "GAGAL - jangan pasang EA sebelum dibereskan")
