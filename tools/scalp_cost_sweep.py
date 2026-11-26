#!/usr/bin/env python3
"""Replika aturan XauScalp_EA (M5) di Python dan sapu biaya per trade. Usage: python3 tools/scalp_cost_sweep.py [data_dir]"""
import sys, numpy as np, pandas as pd
from numba import njit
D = sys.argv[1] if len(sys.argv) > 1 else "data"
POINT = 0.01; RANGE_N=48; BUF=0.10; SL=1.0; TP=1.5; HOLD=24; H0, H1 = 10, 20; MIN_ATR=1.2; MAX_SPR=45; MAX_DAY=6
START, END = "2025-01-02", "2026-11-24"

m = pd.read_csv(f"{D}/XAUUSD_M1.csv"); m["time"] = pd.to_datetime(m.time, unit="s")
m = m.drop_duplicates("time").set_index("time").sort_index()
x = m.resample("5min").agg({"open":"first","high":"max","low":"min","close":"last","spread":"mean"}).dropna()
pc = x.close.shift(); tr = pd.concat([x.high-x.low,(x.high-pc).abs(),(x.low-pc).abs()],axis=1).max(axis=1)
x["atr"] = tr.rolling(14).mean()                      # iATR MT5 = SMA dari True Range
x["hh"] = x.high.rolling(RANGE_N).max().shift(1); x["ll"] = x.low.rolling(RANGE_N).min().shift(1)   # bar i-1..i-48 (r[1..48])
# news blackout +/-20 menit: kalender MT5 = UTC -> server = New York + 7 jam
cal = pd.read_csv(f"{D}/calendar.csv"); cal["t"] = pd.to_datetime(cal.time, unit="s")
ev = cal[(cal.currency=="USD") & (cal.importance==3)].t
ev = ev.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None) + pd.Timedelta(hours=7)
blk = np.zeros(len(x), bool); idx = x.index
for t in ev.values:
    a = idx.searchsorted(t - np.timedelta64(20,"m")); b = idx.searchsorted(t + np.timedelta64(20,"m"), side="right"); blk[a:b] = True
x = x[(x.index >= START) & (x.index <= END)]; blk = blk[(idx >= START) & (idx <= END)]
o,h,l,c = (x[k].values.astype(np.float64) for k in ("open","high","low","close"))
atr, hh, ll, spr = x.atr.values, x.hh.values, x.ll.values, x.spread.values
hour = x.index.hour.values; day = (x.index.year*400 + x.index.dayofyear).values

@njit(cache=True)
def sim(o,h,l,c,atr,hh,ll,spr,hour,day,blk,cost):
    n=len(c); out_i=[]; out_side=[]; out_pnl=[]; out_atr=[]
    free=-1; cur=-1; cnt=0
    for i in range(RANGE_N+20, n-HOLD-3):
        if day[i+1]!=cur: cur=day[i+1]; cnt=0
        if i+1<=free or cnt>=MAX_DAY: continue
        a=atr[i]
        if not (a>=MIN_ATR): continue
        hr=hour[i+1]
        if hr<H0 or hr>=H1: continue
        if spr[i]>MAX_SPR: continue
        if blk[i+1]: continue
        side=0
        if c[i]>hh[i]+BUF*a: side=1
        elif c[i]<ll[i]-BUF*a: side=-1
        if side==0: continue
        e=o[i+1]; sl=e-side*SL*a; tp=e+side*TP*a; res=0.0; done=False; jx=i+1+HOLD
        for j in range(i+1,i+1+HOLD):
            hs=(l[j]<=sl) if side>0 else (h[j]>=sl); ht=(h[j]>=tp) if side>0 else (l[j]<=tp)
            if hs: res=-SL*a; jx=j; done=True; break
            if ht: res=TP*a; jx=j; done=True; break
        if not done: res=side*(o[i+1+HOLD]-e)
        out_i.append(i); out_side.append(side); out_pnl.append(res-cost); out_atr.append(a); free=jx; cnt+=1
    return np.array(out_i),np.array(out_side),np.array(out_pnl),np.array(out_atr)

def stats(pnl, a, risk):
    R = pnl/(SL*a); gp, gl = pnl[pnl>0].sum(), -pnl[pnl<0].sum(); eq=(1+risk*R).cumprod(); dd=(eq/np.maximum.accumulate(eq)-1).min()
    return len(pnl),(pnl>0).mean(),gp/max(gl,1e-9),R.mean(),eq[-1],dd

print(f"periode {x.index.min()} -> {x.index.max()}  bar={len(x)}  news-blackout bar={blk.sum()}")
print("\nValidasi replika (biaya = spread rata-rata aktual $0.30 + slip $0.05 = $0.35) vs tester MT5 (2029 trade, TP 744 / SL 1267, saldo -36% di risiko 0.25%):")
i,s,p,a = sim(o,h,l,c,atr,hh,ll,spr,hour,day,blk,0.35)
tp_hit=(p+0.35>=TP*a-1e-9).sum(); sl_hit=(p+0.35<=-SL*a+1e-9).sum()
n,wr,pf,er,eq,dd = stats(p,a,0.0025); print(f"  replika: n={n} TP~{tp_hit} SL~{sl_hit} WR={wr:.1%} PF={pf:.2f} expR={er:+.3f} equity(0.25%)={eq:.2f}x maxDD={dd:.1%}")
print("\nSapu biaya per trade (USD/oz, spread+komisi+slippage), periode yang sama:")
print(f"{'biaya':>6} {'n':>5} {'WR':>6} {'PF':>5} {'expR':>7} {'eq@0.25%':>9} {'DD':>7} {'eq@1%':>7} {'DD@1%':>8}")
for cst in (0.0,0.05,0.10,0.15,0.20,0.25,0.30,0.35):
    i,s,p,a = sim(o,h,l,c,atr,hh,ll,spr,hour,day,blk,cst)
    n,wr,pf,er,eq,dd = stats(p,a,0.0025); _,_,_,_,eq1,dd1 = stats(p,a,0.01)
    print(f"{cst:>6.2f} {n:>5} {wr:>6.1%} {pf:>5.2f} {er:>+7.3f} {eq:>8.2f}x {dd:>7.1%} {eq1:>6.2f}x {dd1:>8.1%}")
