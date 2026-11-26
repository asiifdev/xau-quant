# %% [markdown]
# # v5: validasi trend D1 pada sejarah panjang (2017-2026), aturan SAMA dengan notebooks/03 dan XauTrend_EA
# Spread history lama tercatat 0 -> pakai spread konstan dari data M1 nyata (XAU 30, EUR 16, JPY 20 point). Swap dari spec.

# %%
import numpy as np, pandas as pd
DATA="data"; SYMS=["XAUUSD","EURUSD","USDJPY"]
POINT={"XAUUSD":0.01,"EURUSD":0.00001,"USDJPY":0.001}; SPREAD_PT={"XAUUSD":30,"EURUSD":16,"USDJPY":20}
LOOKBACKS=(20,60,120); VOL_N=20; SLIP_FRAC=0.00002
def spec(sym):
    s=pd.read_csv(f"{DATA}/{sym}_spec.csv").set_index("key").value; return float(s["swap_long"]),float(s["swap_short"])
def daily(sym):
    d=pd.read_csv(f"{DATA}/{sym}_D1.csv"); d["time"]=pd.to_datetime(d.time,unit="s")
    d=d.drop_duplicates("time").set_index("time").sort_index(); d.index=d.index.floor("D")
    return d[d.index.dayofweek<5][["open","close"]]
D={s:daily(s) for s in SYMS}
for s in SYMS: print(s,len(D[s]),D[s].index.min().date(),"->",D[s].index.max().date())

def run(sym,tv=0.10,ml=3.0,long_only=False,cost_on=True,lookbacks=LOOKBACKS):
    x=D[sym]; ret=x.close.pct_change()
    sig=sum(np.sign(x.close/x.close.shift(L)-1) for L in lookbacks)/len(lookbacks)
    if long_only: sig=sig.clip(lower=0)
    vol=ret.ewm(span=VOL_N).std()*np.sqrt(252)
    pos=(sig*tv/vol).clip(-ml,ml).shift(1).fillna(0); r=pos*ret
    if cost_on:
        turn=pos.diff().abs().fillna(0); r=r-turn*(SPREAD_PT[sym]*POINT[sym]/x.close.shift(1)+SLIP_FRAC)
        sl,ss=spec(sym); nights=(x.index.to_series().shift(-1)-x.index.to_series()).dt.days.fillna(1)
        r=r+pd.Series(np.where(pos>0,pos*sl*POINT[sym]/x.close,-pos*ss*POINT[sym]/x.close)*nights,index=x.index)
    return r.fillna(0),ret.fillna(0),pos
def st(r,name,quiet=False):
    eq=(1+r).cumprod(); yrs=len(r)/252; dd=(eq/eq.cummax()-1).min(); cagr=eq.iloc[-1]**(1/yrs)-1
    sh=r.mean()/r.std()*np.sqrt(252)
    if not quiet: print(f"{name:<38} CAGR={cagr:+6.1%} vol={r.std()*np.sqrt(252):5.1%} Sharpe={sh:+5.2f} maxDD={dd:6.1%}")
    return cagr,sh,dd

# %% [markdown]
# ## 1) Seluruh periode, per aset, konservatif

# %%
R={s:run(s) for s in SYMS}
for s in SYMS: st(R[s][0],f"{s} trend L/S"); st(R[s][1],f"{s} buy&hold")
port=pd.concat([R[s][0] for s in SYMS],axis=1).mean(axis=1); print(); st(port,"PORTOFOLIO 3 aset")

# %% [markdown]
# ## 2) XAUUSD per sub-periode dan per tahun (apakah hanya bull market?)

# %%
x=R["XAUUSD"]
for a,b,n in (("2017","2021","2017-2021 (gold sideways -> Covid)"),("2022","2026","2022-2026 (bull)")):
    st(x[0][a:b],f"XAU trend {n}"); st(x[1][a:b],f"XAU buy&hold {n}")
print("\nXAU trend per tahun :",(1+x[0]).groupby(x[0].index.year).prod().sub(1).round(3).to_dict())
print("XAU buy&hold per th :",(1+x[1]).groupby(x[1].index.year).prod().sub(1).round(3).to_dict())
print("XAU long-only trend :",end=" "); st(run("XAUUSD",long_only=True)[0],"")

# %% [markdown]
# ## 3) Profil risiko EA (XAUUSD saja, seluruh periode)

# %%
print(f"\n{'profil':<16}{'tvol':>5}{'maxLev':>7} | {'CAGR':>7} {'Sharpe':>7} {'maxDD':>7} {'Calmar':>7} {'2017-21 CAGR':>13} {'2017-21 DD':>11}")
for name,tv,ml in (("konservatif",0.10,3),("seimbang",0.20,4),("agresif",0.35,6)):
    r=run("XAUUSD",tv,ml)[0]; c,sh,dd=st(r,"",True); c1,_,d1=st(r["2017":"2021"],"",True)
    print(f"{name:<16}{tv:>5.2f}{ml:>7} | {c:>7.1%} {sh:>7.2f} {dd:>7.1%} {c/abs(dd):>7.2f} {c1:>13.1%} {d1:>11.1%}")
