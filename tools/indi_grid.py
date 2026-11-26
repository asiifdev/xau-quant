#!/usr/bin/env python3
"""Pencarian konfigurasi RSI/MACD/EMA dengan pemisahan IS/OOS (replika XauIndi_EA, M15). Usage: python3 tools/indi_grid.py [data_dir]"""
import sys, itertools, numpy as np, pandas as pd
from numba import njit
D = sys.argv[1] if len(sys.argv) > 1 else "data"
POINT, SLIP = 0.01, 0.05; MAX_DAY=4; MAX_SPR=45
IS_END = pd.Timestamp("2024-07-01")
m = pd.read_csv(f"{D}/XAUUSD_M1.csv"); m["time"]=pd.to_datetime(m.time,unit="s"); m=m.drop_duplicates("time").set_index("time").sort_index()
x = m.resample("15min").agg({"open":"first","high":"max","low":"min","close":"last","spread":"mean"}).dropna()
c = x.close
def rsi(n):
    d=c.diff(); up=d.clip(lower=0).ewm(alpha=1/n,adjust=False).mean(); dn=(-d.clip(upper=0)).ewm(alpha=1/n,adjust=False).mean(); return 100-100/(1+up/(dn+1e-12))
def macd(f,s,g):
    mm=c.ewm(span=f,adjust=False).mean()-c.ewm(span=s,adjust=False).mean(); return mm, mm.rolling(g).mean()   # MT5: signal = SMA
pc=c.shift(); tr=pd.concat([x.high-x.low,(x.high-pc).abs(),(x.low-pc).abs()],axis=1).max(axis=1); atr=tr.rolling(14).mean().values
o,h,l = x.open.values,x.high.values,x.low.values; cl=c.values; spr=x.spread.values; hour=x.index.hour.values
day=(x.index.year*400+x.index.dayofyear).values; tsec=x.index.values; n=len(x)
is_mask = x.index.values < np.datetime64(IS_END)
EMA={p:c.ewm(span=p,adjust=False).mean().values for p in (50,100,200)}
RSI={p:rsi(p).values for p in (7,14,21)}
MAC={k:tuple(v.values for v in macd(*k)) for k in ((12,26,9),(8,17,9),(5,35,5))}

def cross_up(a,b):  # a[i-1]<=b[i-1] & a[i]>b[i]
    r=np.zeros(n,bool); r[1:]=(a[:-1]<=b[:-1])&(a[1:]>b[1:]); return r
def cross_dn(a,b):
    r=np.zeros(n,bool); r[1:]=(a[:-1]>=b[:-1])&(a[1:]<b[1:]); return r
def signal(mode,trend,tema,rp,os_,mk):
    if mode==0:
        r=RSI[rp]; L=cross_up(r,np.full(n,float(os_))); S=cross_dn(r,np.full(n,float(100-os_)))
    elif mode==1:
        mm,ms=MAC[mk]; L=cross_up(mm,ms); S=cross_dn(mm,ms)
    else:
        r=RSI[rp]; mm,ms=MAC[mk]; L=cross_up(r,np.full(n,50.0))&((mm-ms)>0); S=cross_dn(r,np.full(n,50.0))&((mm-ms)<0)
    s=np.zeros(n,np.int8); s[L]=1; s[S]=-1
    if trend: e=EMA[tema]; s[(s>0)&(cl<e)]=0; s[(s<0)&(cl>e)]=0
    return s

@njit(cache=True)
def sim(sig,o,h,l,atr,spr,hour,day,h0,h1,slm,tpm,hold):
    n=len(o); ei=[]; R=[]; free=-1; cur=-1; cnt=0
    for i in range(300,n-hold-3):
        if day[i+1]!=cur: cur=day[i+1]; cnt=0
        if i+1<=free or cnt>=MAX_DAY or sig[i]==0: continue
        a=atr[i]
        if not (a>0): continue
        hr=hour[i+1]
        if hr<h0 or hr>=h1 or spr[i+1]>MAX_SPR: continue
        side=sig[i]; e=o[i+1]; sl=e-side*slm*a; tp=e+side*tpm*a; res=0.0; done=False; jx=i+1+hold
        for j in range(i+1,i+1+hold):
            hs=(l[j]<=sl) if side>0 else (h[j]>=sl); ht=(h[j]>=tp) if side>0 else (l[j]<=tp)
            if hs: res=-slm*a; jx=j; done=True; break
            if ht: res=tpm*a; jx=j; done=True; break
        if not done: res=side*(o[i+1+hold]-e)
        cost=spr[i+1]*POINT+SLIP
        ei.append(i+1); R.append((res-cost)/(slm*a)); free=jx; cnt+=1
    return np.array(ei),np.array(R)

def seg(ei,R,mask):
    r=R[mask[ei]] if len(ei) else R
    if len(r)<2: return len(r),0.0,0.0,0.0
    t=r.mean()/(r.std()+1e-12)*np.sqrt(len(r)); gp,gl=r[r>0].sum(),-r[r<0].sum(); return len(r),r.mean(),t,gp/max(gl,1e-9)

rows=[]
sigp=[(0,rp,os_,None) for rp in (7,14,21) for os_ in (30,25,20)]+[(1,None,None,mk) for mk in MAC]+[(2,rp,None,mk) for rp in (7,14,21) for mk in MAC]
for (mode,rp,os_,mk) in sigp:
  for trend,tema in [(False,0)]+[(True,t) for t in (50,100,200)]:
    s=signal(mode,trend,tema,rp,os_,mk)
    for slm,tpm,hold,(h0,h1) in itertools.product((1.0,1.5,2.0),(1.0,2.0,3.0),(24,48),((8,21),(10,20))):
        ei,R=sim(s,o,h,l,atr,spr,hour,day,h0,h1,slm,tpm,hold)
        if len(ei)<50: continue
        nI,eI,tI,pI=seg(ei,R,is_mask); nO,eO,tO,pO=seg(ei,R,~is_mask)
        rows.append(dict(mode=mode,rsi=rp,os=os_,macd=mk,trend=tema if trend else 0,sl=slm,tp=tpm,hold=hold,sess=f"{h0}-{h1}",nI=nI,eI=eI,tI=tI,pfI=pI,nO=nO,eO=eO,tO=tO,pfO=pO))
G=pd.DataFrame(rows); G=G[(G.nI>=150)&(G.nO>=100)].reset_index(drop=True)
print(f"konfigurasi diuji: {len(rows)}  lolos syarat sampel (IS>=150, OOS>=100 trade): {len(G)}")
print(f"IS: sampai {IS_END.date()}  |  OOS: sesudahnya (tidak dipakai untuk memilih)\n")
top=G.sort_values("tI",ascending=False).head(10)
print("10 konfigurasi TERBAIK di in-sample (urut t-stat IS) dan nasibnya di OOS:")
print(top[["mode","rsi","os","macd","trend","sl","tp","hold","sess","nI","eI","tI","pfI","nO","eO","tO","pfO"]].round(3).to_string(index=False))
print("\nStatistik keseluruhan:")
print(f"  OOS: median expR semua konfigurasi = {G.eO.median():+.3f}R, % konfigurasi PF>1 = {(G.pfO>1).mean():.1%}, % dengan t>2 = {(G.tO>2).mean():.1%}")
print(f"  IS : % konfigurasi dengan t>2 = {(G.tI>2).mean():.1%} (di acak murni diharapkan ~2.3%)")
print(f"  Korelasi peringkat expR IS vs OOS (Spearman) = {G.eI.corr(G.eO,method='spearman'):+.3f}  (0 = optimasi tidak menggeneralisasi)")
w=G[G.tI>2]; print(f"  Konfigurasi 'pemenang IS' (t>2): {len(w)} | median expR OOS mereka = {w.eO.median():+.3f}R | % PF>1 di OOS = {(w.pfO>1).mean():.1%}")
G.to_csv("data/indi_grid_results.csv",index=False)
