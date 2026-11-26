# %% [markdown]
# # XAUUSD v2: kandidat breakout/fade + meta-labeling, M15, fitur lintas aset
# Hipotesis (dibuat SEBELUM melihat hasil, tidak disetel ke OOS):
# 1. Biaya turun dari 0.14R (M5) menjadi sekitar 0.07R dengan M15 + SL 1.5 ATR.
# 2. Edge ada di konteks (sesi, struktur range, dolar via EURUSD/USDJPY), bukan di indikator mentah.
# 3. Model hanya memilih trade dari kandidat aturan sederhana. Ambang masuk ditetapkan dari matematika break-even, bukan di-tune.

# %%
# !pip -q install lightgbm numba pyarrow scikit-learn
import numpy as np, pandas as pd, lightgbm as lgb
from numba import njit
from sklearn.metrics import roc_auc_score

DATA = "data"                     # Colab: "/content/drive/MyDrive/xau"
TF = "15min"; POINT = {"XAUUSD":0.01, "EURUSD":0.00001, "USDJPY":0.001}
ATR_N=14; TP_ATR=3.0; SL_ATR=1.5; HORIZON=32     # 32 bar M15 = 8 jam
RANGE_N=32                                       # range 8 jam untuk kandidat
SLIP=0.05; COMMISSION=0.0                        # USD/oz
MARGIN=0.03                                      # ambil trade jika p >= p_breakeven + MARGIN
RISK=0.005
MIN_TRAIN_M, TEST_M = 24, 3

# %%
def load(sym):
    d = pd.read_csv(f"{DATA}/{sym}_M1.csv"); d["time"]=pd.to_datetime(d.time,unit="s")
    d = d.drop_duplicates("time").set_index("time").sort_index()
    return d.resample(TF).agg({"open":"first","high":"max","low":"min","close":"last","tick_volume":"sum","spread":"mean"}).dropna()
X, E, J = load("XAUUSD"), load("EURUSD"), load("USDJPY")
df = X.copy(); print(df.shape, df.index.min(), "->", df.index.max())

def atr(d,n):
    pc=d.close.shift(); tr=pd.concat([d.high-d.low,(d.high-pc).abs(),(d.low-pc).abs()],axis=1).max(axis=1)
    return tr.ewm(alpha=1/n,adjust=False).mean()
df["atr"]=atr(df,ATR_N)

# %% [markdown]
# ## Fitur konteks

# %%
f = pd.DataFrame(index=df.index)
f["atr_ratio"]=df.atr/df.atr.rolling(96*5).mean()
f["atr_pct"]=df.atr/df.close
for k in (4,16,96): f[f"ret_{k}"]=(df.close/df.close.shift(k)-1)/f.atr_pct/np.sqrt(k)
f["dist_ema96"]=(df.close-df.close.ewm(span=96,adjust=False).mean())/df.atr
# struktur range & hari sebelumnya
hh=df.high.rolling(RANGE_N).max().shift(1); ll=df.low.rolling(RANGE_N).min().shift(1)
f["range_w"]=(hh-ll)/df.atr
day=df.index.floor("D"); dh=df.groupby(day).high.transform("max"); dl=df.groupby(day).low.transform("min")
pdh=dh.groupby(day).first().shift(1).reindex(day).values; pdl=dl.groupby(day).first().shift(1).reindex(day).values
f["d_pdh"]=(df.close-pdh)/df.atr; f["d_pdl"]=(df.close-pdl)/df.atr
f["brk_size"]=(df.close-df.close.shift())/df.atr
f["body"]=(df.close-df.open)/df.atr
f["hour"]=df.index.hour; f["dow"]=df.index.dayofweek
f["nfp_day"]=((df.index.dayofweek==4)&(df.index.day<=7)).astype(int)
f["spread_pt"]=df.spread; f["vol_rel"]=df.tick_volume/df.tick_volume.rolling(96*5).mean()
# lintas aset (dalam satuan ATR masing-masing)
for name,A in (("eu",E),("jp",J)):
    a=A.reindex(df.index).ffill(limit=4); aa=atr(a.ffill(),ATR_N)
    for k in (4,16,96): f[f"{name}_ret{k}"]=(a.close/a.close.shift(k)-1)/(aa/a.close)/np.sqrt(k)
    f[f"{name}_corr"]=df.close.pct_change().rolling(96).corr(a.close.pct_change())
f=f.replace([np.inf,-np.inf],np.nan)

# %% [markdown]
# ## Kandidat + label triple-barrier (entry open bar berikutnya, biaya sudah dihitung)

# %%
@njit(cache=True)
def barrier(o,h,l,c,atrv,side,tp_m,sl_m,horizon,cost):
    n=len(c); pnl=np.full(n,np.nan); ex=np.full(n,-1,np.int64)
    for i in range(n-horizon-2):
        a=atrv[i]
        if not (a>0): continue
        e=o[i+1]; tp=e+side*tp_m*a; sl=e-side*sl_m*a; res=np.nan; jx=-1
        for j in range(i+1,i+1+horizon):
            hs=(l[j]<=sl) if side>0 else (h[j]>=sl)
            ht=(h[j]>=tp) if side>0 else (l[j]<=tp)
            if hs: res=-sl_m*a; jx=j; break          # SL didahulukan jika satu bar menyentuh keduanya
            if ht: res=tp_m*a; jx=j; break
        if jx<0: jx=i+horizon; res=side*(c[jx]-e)
        pnl[i]=res-cost[i+1]; ex[i]=jx
    return pnl,ex
o,h,l,c=(df[k].values.astype(np.float64) for k in ("open","high","low","close"))
cost=df.spread.values*POINT["XAUUSD"]+COMMISSION+SLIP
pL,eL=barrier(o,h,l,c,df.atr.values,+1,TP_ATR,SL_ATR,HORIZON,cost)
pS,eS=barrier(o,h,l,c,df.atr.values,-1,TP_ATR,SL_ATR,HORIZON,cost)
df["dpos"]=np.arange(len(df))
brkU=(df.close>hh)&(df.close.shift()<=hh.shift()); brkD=(df.close<ll)&(df.close.shift()>=ll.shift())
rows=[]
for cond,bside in ((brkU,1),(brkD,-1)):
    idx=np.where(cond.values)[0]
    for fade in (0,1):
        side=bside*(-1 if fade else 1)
        p=(pL if side>0 else pS)[idx]; e=(eL if side>0 else eS)[idx]
        r=pd.DataFrame({"i":idx,"side":side,"fade":fade,"pnl":p,"ex":e})
        rows.append(r)
C=pd.concat(rows).dropna(subset=["pnl"]).sort_values(["i","fade"]).reset_index(drop=True)
C["time"]=df.index[C.i]; C["atr"]=df.atr.values[C.i]; C["sl_dist"]=SL_ATR*C.atr; C["R"]=C.pnl/C.sl_dist
C["y"]=(C.pnl>0).astype(int)
C=C.join(f.iloc[C.i].reset_index(drop=True))
cost_R=(df.spread.median()*POINT["XAUUSD"]+SLIP)/(SL_ATR*df.atr.median())
print("kandidat:",len(C),"| biaya median:",round(cost_R,3),"R | ATR M15 median $",round(df.atr.median(),2))
print("breakout murni  expR=%.3f  WR=%.3f"%(C[C.fade==0].R.mean(),C[C.fade==0].y.mean()),
      "| fade murni expR=%.3f  WR=%.3f"%(C[C.fade==1].R.mean(),C[C.fade==1].y.mean()))
p_be=(SL_ATR+cost_R*SL_ATR)/(TP_ATR+SL_ATR); print("break-even WR (dgn biaya):",round(p_be,3))

# %% [markdown]
# ## Walk-forward per kuartal (expanding, embargo), satu posisi sekaligus

# %%
FEATS=list(f.columns)+["side","fade"]
PARAMS=dict(objective="binary",learning_rate=0.03,num_leaves=7,min_data_in_leaf=150,feature_fraction=0.7,
            bagging_fraction=0.7,bagging_freq=1,lambda_l2=20.0,verbose=-1,seed=7)
C["m"]=C.time.dt.year*12+C.time.dt.month
m0,m1=C.m.min(),C.m.max(); start=m0+MIN_TRAIN_M; trades=[]; auc=[]; imp=0
while start<=m1:
    tr=C[C.m<start]; te=C[(C.m>=start)&(C.m<start+TEST_M)]
    tr=tr[tr.i<=(te.i.min() if len(te) else 0)-HORIZON-1] if len(te) else tr
    if len(te) and len(tr)>500:
        mdl=lgb.train(PARAMS,lgb.Dataset(tr[FEATS],tr.y),200)
        te=te.assign(p=mdl.predict(te[FEATS])); imp=imp+mdl.feature_importance("gain")
        if te.y.nunique()>1: auc.append(roc_auc_score(te.y,te.p))
        free=-1
        for _,g in te.groupby("i",sort=True):
            if g.i.iloc[0]<=free: continue
            b=g.loc[g.p.idxmax()]
            if b.p>=p_be+MARGIN:
                trades.append(b.to_dict()|{"fold":start}); free=int(b.ex)
    start+=TEST_M
T=pd.DataFrame(trades)
print("AUC OOS rata-rata per fold:",round(np.mean(auc),4),"| folds:",len(auc))

# %%
def report(T,title):
    if T.empty: print(title,": tidak ada trade"); return
    gp,gl=T.pnl[T.pnl>0].sum(),-T.pnl[T.pnl<0].sum(); eq=(1+RISK*T.R).cumprod(); dd=(eq/eq.cummax()-1).min()
    print(f"{title}: n={len(T)} WR={(T.pnl>0).mean():.1%} PF={gp/max(gl,1e-9):.2f} expR={T.R.mean():.3f} maxDD={dd:.1%} equity_x={eq.iloc[-1]:.2f}")
    return eq
base=C[C.m>=m0+MIN_TRAIN_M]
report(base[base.fade==0],"BASELINE breakout semua kandidat (OOS-period)")
report(base[base.fade==1],"BASELINE fade semua kandidat (OOS-period)")
eq=report(T,"META-MODEL")
if len(T):
    print(T.groupby("fold").apply(lambda g:pd.Series({"n":len(g),"wr":(g.pnl>0).mean(),"R_sum":g.R.sum()})).round(2).T.to_string())
    print("per jenis:",T.groupby("fade").R.agg(["count","mean"]).round(3).to_dict())
    print(pd.Series(imp,index=FEATS).sort_values(ascending=False).head(8).div(np.sum(imp)).round(3).to_dict())
