#!/usr/bin/env python3
"""Event study: reaksi XAUUSD terhadap rilis data ekonomi USD (calendar.csv dari ExportCalendar.mq5).

Aturan arah FIXED (tidak di-fit): impact_type dari kalender MT5 menyatakan apakah rilis 'positif untuk USD'.
USD positif -> emas turun, USD negatif -> emas naik. Jadi hasil di sini bukan hasil optimisasi.
Usage: python3 tools/event_study.py [data_dir]
"""
import sys, numpy as np, pandas as pd
D = sys.argv[1] if len(sys.argv) > 1 else "data"
POINT, SLIP = 0.01, 0.05

m = pd.read_csv(f"{D}/XAUUSD_M1.csv"); m["time"] = pd.to_datetime(m.time, unit="s")
m = m.drop_duplicates("time").set_index("time").sort_index()
O, SP = m.open, m.spread
cal = pd.read_csv(f"{D}/calendar.csv"); cal["t"] = pd.to_datetime(cal.time, unit="s")
print(f"calendar rows={len(cal)}  {cal.t.min()} -> {cal.t.max()}  currencies={cal.currency.value_counts().to_dict()}")

def px(ts):      # harga open menit ts (NaN jika tidak ada bar)
    return O.reindex(ts).to_numpy()

# baseline volatilitas: |gerak 15 menit| di hari biasa (dipakai untuk 'vol multiple')
base15 = (O.shift(-15) - O).abs().dropna()
base15_med = base15.median()

usd = cal[(cal.currency == "USD") & (cal.importance == 3)].copy()
usd = usd.dropna(subset=["actual", "forecast"]).sort_values("t")
usd = usd[usd.t >= m.index.min() + pd.Timedelta(days=1)]
print(f"USD high-importance events with actual+forecast: {len(usd)}")

# 1) zona waktu: kalender MT5 = UTC; server broker FX = New York + 7 jam (GMT+2 musim dingin, GMT+3 saat DST AS).
#    Konversi memakai aturan DST (bukan offset tetap), lalu dicek residual offset: harus terbaik di 0.
ny = usd.t.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None)
usd["t_srv"] = ny + pd.Timedelta(hours=7)
print("\n[1] Cek zona waktu (residual offset jam terhadap konversi UTC->server NY+7; harus terbaik di +0h):")
best = (-1.0, 0)
for off in range(-3, 4):
    t0 = usd.t_srv + pd.Timedelta(hours=off)
    mv = np.abs(px(t0 + pd.Timedelta(minutes=5)) - px(t0 - pd.Timedelta(minutes=1)))
    s = np.nanmean(mv) / base15_med * (3 / 15) ** 0.5
    print(f"  off={off:+d}h  spike={s:5.2f}x"); best = max(best, (s, off))
OFF = 0
print(f"  -> residual terbaik: {best[1]:+d}h (spike {best[0]:.2f}x); dipakai offset 0 jika residual = 0")
if best[1] != 0: print("  !! PERINGATAN: konversi waktu belum cocok dengan data harga, hasil tidak valid")
usd["t0"] = usd.t_srv.dt.floor("min")

# 2) fitur event
usd = usd.sort_values("t0")
usd["surprise"] = usd.actual - usd.forecast
usd["sd"] = usd.groupby("event_id").surprise.transform(lambda s: s.shift().expanding(8).std())
usd["z"] = usd.surprise / usd.sd                                   # hanya info masa lalu
usd["gdir"] = usd.impact.map({1: -1, 2: 1}).fillna(0)              # arah emas dari impact flag
print("\nimpact flag terisi:", (usd.gdir != 0).mean().round(3))

# 3) reaksi: gerak dari sebelum rilis (t0) ke t0+k menit, dalam $/oz, searah emas
rows = []
for k in (1, 5, 15, 60):
    usd[f"ret{k}"] = px(usd.t0 + pd.Timedelta(minutes=k)) - px(usd.t0)
usd["spread_t1"] = SP.reindex(usd.t0 + pd.Timedelta(minutes=1)).to_numpy()
usd["spread_base"] = SP.median()
print(f"\n[2] Spread median normal={SP.median():.0f}pt, 1 menit setelah rilis median={usd.spread_t1.median():.0f}pt "
      f"(p90={usd.spread_t1.quantile(.9):.0f})")
print(f"    vol multiple |gerak 15m| setelah rilis vs hari biasa: {usd.ret15.abs().median()/base15_med:.2f}x (median)")

# 4) strategi event tetap: masuk di t0+2m searah gdir, tahan H menit. Biaya = spread aktual saat masuk + slip
print("\n[3] Strategi tetap 'ikuti arah impact': entry t0+2m, hold H menit (net per oz, setelah biaya)")
usd["entry"] = px(usd.t0 + pd.Timedelta(minutes=2)); usd["spr_e"] = SP.reindex(usd.t0 + pd.Timedelta(minutes=2)).to_numpy()
tr = usd[(usd.gdir != 0)].copy()
for H in (5, 15, 30, 60):
    ex = px(tr.t0 + pd.Timedelta(minutes=2 + H))
    pnl = tr.gdir * (ex - tr.entry) - tr.spr_e * POINT - SLIP
    p = pnl.dropna(); t = p.mean() / (p.std() / np.sqrt(len(p))) if len(p) > 2 else np.nan
    print(f"  H={H:>2}m  n={len(p):>4}  mean=${p.mean():+.3f}/oz  WR={(p>0).mean():.1%}  t={t:+.2f}  total=${p.sum():+.1f}")
H = 15; tr["pnl"] = tr.gdir * (px(tr.t0 + pd.Timedelta(minutes=2 + H)) - tr.entry) - tr.spr_e * POINT - SLIP
tr = tr.dropna(subset=["pnl"])

print("\n[4] Per tahun (H=15m):")
print(tr.groupby(tr.t0.dt.year).pnl.agg(n="count", mean="mean", wr=lambda s: (s > 0).mean(), total="sum").round(3).to_string())
print("\n[5] Per jenis event (n>=15, H=15m):")
g = tr.groupby("name").pnl.agg(n="count", mean="mean", wr=lambda s: (s > 0).mean(), total="sum")
print(g[g.n >= 15].sort_values("total", ascending=False).round(3).head(12).to_string())

print("\n[6] Reaksi tergantung ukuran kejutan |z| (H=15m): kejutan besar harus lebih kuat kalau ada efek nyata")
tr2 = tr.dropna(subset=["z"]).copy(); tr2["bucket"] = pd.qcut(tr2.z.abs(), 3, labels=["kecil", "sedang", "besar"])
print(tr2.groupby("bucket", observed=True).pnl.agg(n="count", mean="mean", wr=lambda s: (s > 0).mean()).round(3).to_string())
print("\nCatatan: beberapa H diuji (multiple testing); H=15m ditetapkan di awal sebagai utama. Perlu t > 3 dan stabil lintas tahun.")
