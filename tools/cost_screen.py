#!/usr/bin/env python3
"""Rasio biaya/gerak harga per simbol. Usage: python3 tools/cost_screen.py SYM1 SYM2 ...   (butuh data/<SYM>_M1.csv dan data/<SYM>_spec.csv)"""
import sys, numpy as np, pandas as pd
SLIP_FRAC = 0.15           # asumsi slippage = 15% dari spread (XAU: 0.05/0.30)
print(f"{'simbol':<9}{'bar M1':>9}{'harga':>10}{'spread med':>12}{'sprd/harga':>11}{'ATR M5':>9}{'ATR M15':>9}{'biaya/ATR M5':>13}{'biaya/ATR M15':>14}{'biaya/ATR H1':>13}")
for s in sys.argv[1:]:
    try:
        sp=pd.read_csv(f"data/{s}_spec.csv").set_index("key").value; pt=float(sp["point"])
        m=pd.read_csv(f"data/{s}_M1.csv"); m["time"]=pd.to_datetime(m.time,unit="s"); m=m.drop_duplicates("time").set_index("time").sort_index()
    except Exception as e: print(s,"ERR",e); continue
    m=m[m.index>=m.index.max()-pd.Timedelta(days=730)]            # 2 tahun terakhir (spread realistis)
    spr=m.spread[m.spread>0].median()*pt; cost=spr*(1+SLIP_FRAC); px=m.close.median(); out=[]
    for rule in ("5min","15min","1h"):
        x=m.resample(rule).agg({"high":"max","low":"min","close":"last"}).dropna(); pc=x.close.shift()
        tr=pd.concat([x.high-x.low,(x.high-pc).abs(),(x.low-pc).abs()],axis=1).max(axis=1).rolling(14).mean().median(); out.append(tr)
    print(f"{s:<9}{len(m):>9}{px:>10.2f}{spr:>12.4g}{spr/px:>11.3%}{out[0]:>9.4g}{out[1]:>9.4g}{cost/out[0]:>13.2f}{cost/out[1]:>14.2f}{cost/out[2]:>13.2f}")
