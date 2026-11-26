#!/usr/bin/env python3
"""Pencarian besar konfigurasi indikator agresif (M5/M15) dengan 3 segmen: TRAIN / VALID / HOLDOUT (holdout disentuh sekali).
Gerbang (ditetapkan sebelum melihat hasil): t_valid >= t_bonferroni(N konfigurasi) DAN trade total >= 1500 DAN holdout expR > 0 dengan t_holdout >= 2.
Usage: python3 tools/mega_search.py [data_dir] [n_configs]"""
import sys, itertools, numpy as np, pandas as pd
from math import sqrt, log
from numba import njit
D="data"; SYM=sys.argv[1]; NCFG = int(sys.argv[2]) if len(sys.argv) > 2 else 12000
SLIPF=0.15
PT=float(pd.read_csv(f"{D}/{SYM}_spec.csv").set_index("key").value["point"])
T1, T2 = np.datetime64("2024-01-01"), np.datetime64("2025-07-01")   # train < T1 <= valid < T2 <= holdout
rng = np.random.default_rng(11)
m = pd.read_csv(f"{D}/{SYM}_M1.csv"); m["time"]=pd.to_datetime(m.time,unit="s"); m=m.drop_duplicates("time").set_index("time").sort_index()

class TFData:
    def __init__(s, rule):
        x=m.resample(rule).agg({"open":"first","high":"max","low":"min","close":"last","spread":"mean"}).dropna(); s.x=x; c=x.close; s.c=c
        pc=c.shift(); tr=pd.concat([x.high-x.low,(x.high-pc).abs(),(x.low-pc).abs()],axis=1).max(axis=1); s.atr=tr.rolling(14).mean().values
        s.o,s.h,s.l,s.cl,s.spr=(x[k].values.astype(np.float64) for k in ("open","high","low","close","spread")); s.hour=x.index.hour.values
        s.day=(x.index.year*400+x.index.dayofyear).values; s.n=len(x); tv=x.index.values
        s.seg=np.where(tv<T1,0,np.where(tv<T2,1,2)).astype(np.int8)
        s.cache={}
    def ind(s,key,fn):
        if key not in s.cache: s.cache[key]=fn()
        return s.cache[key]
    def ema(s,p): return s.ind(("ema",p),lambda: s.c.ewm(span=p,adjust=False).mean().values)
    def rsi(s,n):
        def f():
            d=s.c.diff(); up=d.clip(lower=0).ewm(alpha=1/n,adjust=False).mean(); dn=(-d.clip(upper=0)).ewm(alpha=1/n,adjust=False).mean(); return (100-100/(1+up/(dn+1e-12))).values
        return s.ind(("rsi",n),f)
    def macd(s,f_,s_,g):
        def f():
            mm=s.c.ewm(span=f_,adjust=False).mean()-s.c.ewm(span=s_,adjust=False).mean(); return mm.values, mm.rolling(g).mean().values
        return s.ind(("macd",f_,s_,g),f)
    def bb(s,p,k):
        def f():
            ma=s.c.rolling(p).mean(); sd=s.c.rolling(p).std(); return (ma-k*sd).values,(ma+k*sd).values
        return s.ind(("bb",p,k),f)
def cu(a,b):
    r=np.zeros(len(a),bool); r[1:]=(a[:-1]<=b[:-1])&(a[1:]>b[1:]); return r
def cd(a,b):
    r=np.zeros(len(a),bool); r[1:]=(a[:-1]>=b[:-1])&(a[1:]<b[1:]); return r

@njit(cache=True)
def sim(sig,o,h,l,atr,spr,hour,day,seg,h0,h1,slm,tpm,hold,maxday,pt,maxspr):
    n=len(o); ei=[]; R=[]; free=-1; cur=-1; cnt=0
    for i in range(300,n-hold-3):
        if day[i+1]!=cur: cur=day[i+1]; cnt=0
        if i+1<=free or cnt>=maxday or sig[i]==0: continue
        a=atr[i]
        if not (a>0): continue
        hr=hour[i+1]
        if hr<h0 or hr>=h1 or spr[i+1]>maxspr: continue
        side=sig[i]; e=o[i+1]; sl=e-side*slm*a; tp=e+side*tpm*a; res=0.0; done=False; jx=i+1+hold
        for j in range(i+1,i+1+hold):
            hs=(l[j]<=sl) if side>0 else (h[j]>=sl); ht=(h[j]>=tp) if side>0 else (l[j]<=tp)
            if hs: res=-slm*a; jx=j; done=True; break
            if ht: res=tpm*a; jx=j; done=True; break
        if not done: res=side*(o[i+1+hold]-e)
        ei.append(seg[i+1]); R.append((res-(spr[i+1]*pt*1.15))/(slm*a)); free=jx; cnt+=1
    return np.array(ei,dtype=np.int8),np.array(R)

def stat(R):
    if len(R)<10: return len(R),0.0,0.0,0.0
    t=R.mean()/(R.std()+1e-12)*sqrt(len(R)); gp,gl=R[R>0].sum(),-R[R<0].sum(); return len(R),R.mean(),t,gp/max(gl,1e-9)

TFS={"M5":TFData("5min"),"M15":TFData("15min")}
MAXSPR=float(2*m.spread[m.index>=m.index.max()-pd.Timedelta(days=730)].replace(0,np.nan).median())
print(SYM,"point",PT,"maxspr(points)",MAXSPR)
def make_signal(tf,mode,p):
    d=TFS[tf]; n=d.n
    if mode==0: r=d.rsi(p["rsi"]); L=cu(r,np.full(n,float(p["os"]))); S=cd(r,np.full(n,100.0-p["os"]))
    elif mode==1: a,b=d.macd(*p["macd"]); L=cu(a,b); S=cd(a,b)
    elif mode==2: r=d.rsi(p["rsi"]); a,b=d.macd(*p["macd"]); L=cu(r,np.full(n,50.0))&((a-b)>0); S=cd(r,np.full(n,50.0))&((a-b)<0)
    elif mode==3: lo,up=d.bb(p["bbp"],p["bbk"]); L=cu(d.cl,lo); S=cd(d.cl,up)               # mean reversion: kembali masuk band
    else: f=d.ema(p["ef"]); s_=d.ema(p["es"]); L=cu(f,s_); S=cd(f,s_)
    sg=np.zeros(n,np.int8); sg[L]=1; sg[S]=-1
    if p["trend"]: e=d.ema(p["trend"]); sg[(sg>0)&(d.cl<e)]=0; sg[(sg<0)&(d.cl>e)]=0
    return sg

def sample():
    tf=rng.choice(["M5","M15"]); mode=int(rng.integers(0,5)); p={}
    p["rsi"]=int(rng.choice([5,7,10,14,21])); p["os"]=int(rng.choice([15,20,25,30,35]))
    p["macd"]=[(12,26,9),(8,17,9),(5,35,5),(6,13,5),(19,39,9)][int(rng.integers(0,5))]
    p["bbp"]=int(rng.choice([14,20,30,50])); p["bbk"]=float(rng.choice([1.5,2.0,2.5,3.0]))
    p["ef"]=int(rng.choice([5,8,12,20])); p["es"]=int(rng.choice([21,34,55,100]))
    p["trend"]=int(rng.choice([0,0,50,100,200]))
    ex=dict(slm=float(rng.choice([0.5,0.75,1.0,1.5,2.0,3.0])),tpm=float(rng.choice([0.5,0.75,1.0,1.5,2.0,3.0,4.0])),
            hold=int(rng.choice([6,12,24,48,96])),sess=[(0,24),(8,21),(10,20),(13,20),(16,23),(10,18)][int(rng.integers(0,6))],maxday=int(rng.choice([4,8,12,20])))
    return tf,mode,p,ex

rows=[]; seen=set()
for k in range(NCFG):
    tf,mode,p,ex=sample(); key=(tf,mode,tuple(sorted((a,str(b)) for a,b in p.items() if (mode==0 and a in("rsi","os","trend")) or (mode==1 and a in("macd","trend")) or (mode==2 and a in("rsi","macd","trend")) or (mode==3 and a in("bbp","bbk","trend")) or (mode==4 and a in("ef","es","trend")))),tuple(ex.values()))
    if key in seen: continue
    seen.add(key); d=TFS[tf]
    if mode==4 and p["ef"]>=p["es"]: continue
    sg=make_signal(tf,mode,p); ei,R=sim(sg,d.o,d.h,d.l,d.atr,d.spr,d.hour,d.day,d.seg,ex["sess"][0],ex["sess"][1],ex["slm"],ex["tpm"],ex["hold"],ex["maxday"],PT,MAXSPR)
    if len(R)<300: continue
    s0,s1,s2=stat(R[ei==0]),stat(R[ei==1]),stat(R[ei==2])
    rows.append(dict(tf=tf,mode=mode,rsi=p["rsi"],os=p["os"],macd=str(p["macd"]),bb=f"{p['bbp']}/{p['bbk']}",ef=p["ef"],es=p["es"],trend=p["trend"],sl=ex["slm"],tp=ex["tpm"],hold=ex["hold"],sess=f"{ex['sess'][0]}-{ex['sess'][1]}",maxday=ex["maxday"],
        nT=s0[0],eT=s0[1],tT=s0[2],nV=s1[0],eV=s1[1],tV=s1[2],pfV=s1[3],nH=s2[0],eH=s2[1],tH=s2[2],pfH=s2[3],ntot=len(R)))
G=pd.DataFrame(rows); G=G[(G.nV>=150)&(G.nH>=100)].reset_index(drop=True); N=len(G)
tb=sqrt(2*log(max(N,2))); print(SYM,f"| konfigurasi diuji={len(rows)} lolos syarat sampel={N} | t maksimum yang DIHARAPKAN dari kebetulan murni (Bonferroni) ~ {tb:.2f}")
print(f"TRAIN<2024-01, VALID 2024-01..2025-06, HOLDOUT 2025-07..2026-11 (disentuh sekali)\n")
cols=["tf","mode","rsi","os","macd","bb","ef","es","trend","sl","tp","hold","sess","maxday","ntot","eT","tT","eV","tV","pfV","nH","eH","tH","pfH"]
print("TOP-10 menurut t VALID (seleksi memakai train+valid saja), nasib di HOLDOUT:")
top=G.assign(sel=G.tV+G.tT).sort_values("sel",ascending=False).head(10); print(top[cols].round(3).to_string(index=False))
print("\nStatistik:")
print(f"  % konfigurasi t_valid>2: {(G.tV>2).mean():.2%} | t_valid>{tb:.1f} (gerbang): {(G.tV>tb).sum()} konfigurasi | t_holdout>2: {(G.tH>2).mean():.2%}")
print(f"  median expR: train {G.eT.median():+.3f} valid {G.eV.median():+.3f} holdout {G.eH.median():+.3f} | % PF>1 holdout: {(G.pfH>1).mean():.1%}")
print(f"  Spearman expR valid vs holdout: {G.eV.corr(G.eH,method='spearman'):+.3f}")
sel=G[(G.tT+G.tV)>=np.quantile(G.tT+G.tV,0.99)]; print(f"  Top-1% menurut train+valid ({len(sel)} konfig): median expR holdout = {sel.eH.median():+.3f}, % PF>1 holdout = {(sel.pfH>1).mean():.1%}")
agg=G[G.ntot>=1500]; print(f"  Konfigurasi 'agresif' (>=1500 trade): {len(agg)} | median expR holdout {agg.eH.median():+.3f} | % PF>1 holdout {(agg.pfH>1).mean():.1%} | lolos gerbang: {((agg.tV>tb)&(agg.eH>0)&(agg.tH>=2)).sum()}")
print(f"  LOLOS GERBANG LENGKAP: {((G.tV>tb)&(G.ntot>=1500)&(G.eH>0)&(G.tH>=2)).sum()}")
G.to_csv(f"data/mega_{SYM}.csv",index=False)
