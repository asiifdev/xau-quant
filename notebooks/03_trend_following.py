# %% [markdown]
# # v4: Time-series momentum lintas aset (XAUUSD, EURUSD, USDJPY) di D1, vol-targeting
# Aturan TETAP (tidak di-fit): sinyal = rata-rata sign(return) lookback 20/60/120 hari, ukuran = target_vol / vol realisasi.
# Biaya: spread aktual per perubahan posisi + swap broker per malam. Benchmark: buy&hold.

# %%
import numpy as np, pandas as pd
DATA="data"; SYMS=["XAUUSD","EURUSD","USDJPY"]
POINT={"XAUUSD":0.01,"EURUSD":0.00001,"USDJPY":0.001}
LOOKBACKS=(20,60,120); TARGET_VOL=0.10; VOL_N=20; MAX_LEV=3.0; SLIP_FRAC=0.00002   # slippage 0.2bp per trade

def spec(sym):
    s=pd.read_csv(f"{DATA}/{sym}_spec.csv").set_index("key").value
    return float(s["swap_long"]), float(s["swap_short"])
def daily(sym):
    d=pd.read_csv(f"{DATA}/{sym}_M1.csv"); d["time"]=pd.to_datetime(d.time,unit="s")
    d=d.drop_duplicates("time").set_index("time").sort_index()
    # hari FX = hari server (rollover NY close); bar harian dari menit-menit server-day
    x=d.groupby(d.index.floor("D")).agg(close=("close","last"),open=("open","first"),spread=("spread","mean"))
    return x[x.index.dayofweek<5]
D={s:daily(s) for s in SYMS}
for s in SYMS: print(s,len(D[s]),D[s].index.min().date(),"->",D[s].index.max().date())

# %%
def run(sym, long_only=False, cost_on=True, lookbacks=LOOKBACKS):
    x=D[sym].copy(); ret=x.close.pct_change()
    sig=sum(np.sign(x.close/x.close.shift(L)-1) for L in lookbacks)/len(lookbacks)
    if long_only: sig=sig.clip(lower=0)
    vol=ret.ewm(span=VOL_N).std()*np.sqrt(252)
    pos=(sig*TARGET_VOL/vol).clip(-MAX_LEV,MAX_LEV).shift(1).fillna(0)       # posisi untuk hari t ditentukan dari data t-1
    gross=pos*ret
    cost=pd.Series(0.0,index=x.index)
    if cost_on:
        turn=pos.diff().abs().fillna(0)
        half_spread=(x.spread.shift(1)*POINT[sym])/x.close.shift(1)          # biaya spread penuh per unit notional yang diubah
        cost=turn*(half_spread+SLIP_FRAC)
        sl,ss=spec(sym)
        nights=(x.index.to_series().shift(-1)-x.index.to_series()).dt.days.fillna(1)
        swap_frac=np.where(pos>0, pos*sl*POINT[sym]/x.close, -pos*ss*POINT[sym]/x.close)*nights   # sl/ss negatif = biaya
        cost=cost-pd.Series(swap_frac,index=x.index)                          # swap negatif -> menambah biaya
    return (gross-cost).fillna(0), ret.fillna(0), pos

def stats(r,name):
    eq=(1+r).cumprod(); yrs=len(r)/252; dd=(eq/eq.cummax()-1).min()
    print(f"{name:<34} CAGR={eq.iloc[-1]**(1/yrs)-1:+6.1%}  vol={r.std()*np.sqrt(252):5.1%}  Sharpe={r.mean()/r.std()*np.sqrt(252):+5.2f}  maxDD={dd:6.1%}")
    return eq

# %% [markdown]
# ## Hasil per aset dan portofolio (setelah biaya)

# %%
res={}
for s in SYMS:
    r,b,p=run(s); res[s]=(r,b,p); stats(r,f"{s} trend (L/S)"); stats(b,f"{s} buy&hold")
    print(f"   rata-rata |posisi|={p.abs().mean():.2f}  turnover/thn={p.diff().abs().sum()/ (len(p)/252):.1f}")
port=pd.concat([res[s][0] for s in SYMS],axis=1).mean(axis=1)               # bobot sama
print(); eq=stats(port,"PORTOFOLIO 3 aset (bobot sama)")
print("\nPer tahun (portofolio):"); print((1+port).groupby(port.index.year).prod().sub(1).round(3).to_dict())
print("Per tahun XAU:",(1+res["XAUUSD"][0]).groupby(res["XAUUSD"][0].index.year).prod().sub(1).round(3).to_dict())

# %% [markdown]
# ## Uji ketahanan (parameter ditetapkan di awal, ini hanya cek sensitivitas)

# %%
for lb in ((20,),(60,),(120,),(10,30,90),(40,80,160)):
    r=pd.concat([run(s,lookbacks=lb)[0] for s in SYMS],axis=1).mean(axis=1); stats(r,f"portofolio lookback={lb}")
r0=pd.concat([run(s,cost_on=False)[0] for s in SYMS],axis=1).mean(axis=1); stats(r0,"portofolio TANPA biaya (gross)")
rl=run("XAUUSD",long_only=True)[0]; stats(rl,"XAUUSD long-only trend")
