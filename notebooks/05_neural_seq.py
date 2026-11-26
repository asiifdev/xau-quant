# %% [markdown]
# # v7: Jaringan saraf sekuensial (Conv1D + GRU) untuk XAUUSD M5, walk-forward
# "Berpikir realtime" = di setiap bar M5 baru, model membaca 96 bar terakhir (XAU + EURUSD + USDJPY) dan mengeluarkan
# P(long menang) dan P(short menang) pada skema SL 1.0 ATR / TP 1.5 ATR setelah biaya. Dilatih ulang tiap kuartal (adaptif).
# Gerbang: hanya dipasang jika AUC OOS > 0.53 stabil dan PF OOS > 1.2. Selain itu = tidak ada sinyal.

# %%
# Colab: !pip -q install numba pyarrow scikit-learn   (torch sudah ada)
import os, json, numpy as np, pandas as pd, torch, torch.nn as nn
from numba import njit
from sklearn.metrics import roc_auc_score
DATA = "data"                        # Colab: "/content/drive/MyDrive/xau"
FAST = os.environ.get("FAST") == "1" # uji cepat lokal
TF="5min"; WIN=96; HZN=24; ATR_N=14; TP_ATR=1.5; SL_ATR=1.0
POINT={"XAUUSD":0.01}; SLIP=0.05; MARGIN=0.03
TRAIN_M, VAL_M, TEST_M = 24, 2, 3
EPOCHS = 2 if FAST else 8; BATCH=512; LR=2e-3
dev = "cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu")
torch.manual_seed(7); np.random.seed(7); print("device:", dev)

def load(sym):
    d=pd.read_csv(f"{DATA}/{sym}_M1.csv"); d["time"]=pd.to_datetime(d.time,unit="s")
    d=d.drop_duplicates("time").set_index("time").sort_index()
    return d.resample(TF).agg({"open":"first","high":"max","low":"min","close":"last","tick_volume":"sum","spread":"mean"}).dropna()
def atr(d,n=ATR_N):
    pc=d.close.shift(); tr=pd.concat([d.high-d.low,(d.high-pc).abs(),(d.low-pc).abs()],axis=1).max(axis=1); return tr.ewm(alpha=1/n,adjust=False).mean()
X,E,J=load("XAUUSD"),load("EURUSD"),load("USDJPY")
if FAST: X=X.iloc[-120000:]
X["atr"]=atr(X); print(X.shape, X.index.min(), "->", X.index.max())

# %% [markdown]
# ## Fitur per bar (semua dari bar yang sudah selesai) dan label triple-barrier

# %%
F=pd.DataFrame(index=X.index)
F["r1"]=np.log(X.close/X.close.shift())/ (X.atr/X.close)
F["rng"]=(X.high-X.low)/X.atr; F["body"]=(X.close-X.open)/X.atr
F["up"]=(X.high-X[["open","close"]].max(axis=1))/X.atr; F["dn"]=(X[["open","close"]].min(axis=1)-X.low)/X.atr
F["vol"]=np.log1p(X.tick_volume/X.tick_volume.rolling(288).mean()); F["spr"]=X.spread/50.0
F["atrr"]=X.atr/X.atr.rolling(288).mean()
for nm,A in (("eu",E),("jp",J)):
    a=A.reindex(X.index).ffill(limit=6); aa=atr(a.ffill()); F[f"{nm}_r"]=np.log(a.close/a.close.shift())/(aa/a.close)
h=X.index.hour+X.index.minute/60; F["hs"]=np.sin(2*np.pi*h/24); F["hc"]=np.cos(2*np.pi*h/24)
F["ds"]=np.sin(2*np.pi*X.index.dayofweek/5); F["dc"]=np.cos(2*np.pi*X.index.dayofweek/5)
F=F.replace([np.inf,-np.inf],np.nan).clip(-10,10); NF=F.shape[1]

@njit(cache=True)
def barrier(o,h,l,c,atrv,side,tp_m,sl_m,horizon,cost):
    n=len(c); pnl=np.full(n,np.nan); ex=np.full(n,-1,np.int64)
    for i in range(n-horizon-2):
        a=atrv[i]
        if not (a>0): continue
        e=o[i+1]; tp=e+side*tp_m*a; sl=e-side*sl_m*a; res=np.nan; jx=-1
        for j in range(i+1,i+1+horizon):
            hs=(l[j]<=sl) if side>0 else (h[j]>=sl); ht=(h[j]>=tp) if side>0 else (l[j]<=tp)
            if hs: res=-sl_m*a; jx=j; break
            if ht: res=tp_m*a; jx=j; break
        if jx<0: jx=i+horizon; res=side*(c[jx]-e)
        pnl[i]=res-cost[i+1]; ex[i]=jx
    return pnl,ex
o,hh,ll,cc=(X[k].values.astype(np.float64) for k in ("open","high","low","close"))
cost=X.spread.values*POINT["XAUUSD"]+SLIP
pL,eL=barrier(o,hh,ll,cc,X.atr.values,1,TP_ATR,SL_ATR,HZN,cost); pS,eS=barrier(o,hh,ll,cc,X.atr.values,-1,TP_ATR,SL_ATR,HZN,cost)
Y=np.stack([(pL>0),(pS>0)],1).astype(np.float32); valid=~(np.isnan(pL)|np.isnan(pS)|F.isna().any(axis=1).values)
valid[:WIN+300]=False
cost_R=np.nanmedian(cost)/(SL_ATR*np.nanmedian(X.atr.values)); p_be=(SL_ATR+cost_R*SL_ATR)/(TP_ATR+SL_ATR)
print(f"fitur={NF}  sampel valid={valid.sum()}  base WR L/S={Y[valid].mean(0).round(3)}  biaya={cost_R:.3f}R  p_impas={p_be:.3f}")

# %% [markdown]
# ## Model: Conv1D -> GRU -> 2 kepala (long/short)

# %%
class Net(nn.Module):
    def __init__(s,nf):
        super().__init__()
        s.conv=nn.Sequential(nn.Conv1d(nf,32,5,padding=2),nn.GELU(),nn.Conv1d(32,32,5,padding=4,dilation=2),nn.GELU())
        s.gru=nn.GRU(32,64,batch_first=True); s.drop=nn.Dropout(0.3); s.head=nn.Linear(64,2)
    def forward(s,x):                       # x: (B,WIN,NF)
        z=s.conv(x.transpose(1,2)).transpose(1,2); _,hN=s.gru(z); return s.head(s.drop(hN[-1]))
def batches(Fn,idx,Y,bs,shuffle):
    order=np.random.permutation(len(idx)) if shuffle else np.arange(len(idx))
    for k in range(0,len(order),bs):
        b=idx[order[k:k+bs]]; xb=np.stack([Fn[i-WIN+1:i+1] for i in b])
        yield torch.from_numpy(xb).to(dev), torch.from_numpy(Y[b]).to(dev), b
def predict(m,Fn,idx):
    m.eval(); out=[]
    with torch.no_grad():
        for xb,_,_ in batches(Fn,idx,Y,2048,False): out.append(torch.sigmoid(m(xb)).cpu().numpy())
    return np.concatenate(out)
def fit(Fn,tr,va):
    m=Net(NF).to(dev); opt=torch.optim.AdamW(m.parameters(),lr=LR,weight_decay=1e-2); lossf=nn.BCEWithLogitsLoss()
    best,bs_,bad=1e9,None,0
    for ep in range(EPOCHS):
        m.train()
        for xb,yb,_ in batches(Fn,tr,Y,BATCH,True):
            opt.zero_grad(); l=lossf(m(xb),yb); l.backward(); nn.utils.clip_grad_norm_(m.parameters(),1.0); opt.step()
        p=predict(m,Fn,va); vl=float(lossf(torch.logit(torch.tensor(p).clamp(1e-4,1-1e-4)),torch.tensor(Y[va])))
        print(f"   ep{ep} val_loss={vl:.4f}"); 
        if vl<best-1e-4: best,bs_,bad=vl,{k:v.clone() for k,v in m.state_dict().items()},0
        else:
            bad+=1
            if bad>=2: break
    m.load_state_dict(bs_); return m

# %% [markdown]
# ## Walk-forward: latih 24 bulan, validasi 2 bulan (early stopping), uji 3 bulan, geser 3 bulan

# %%
mo=(X.index.year*12+X.index.month).values; m0,m1=mo.min(),mo.max()
start=m0+(8 if FAST else TRAIN_M+VAL_M); trades=[]; aucs=[]; last=None; folds=0
while start+TEST_M-1<=m1+2 and (not FAST or folds<1):
    te_m=(mo>=start)&(mo<start+TEST_M); va_m=(mo>=start-VAL_M)&(mo<start); tr_m=(mo>=start-VAL_M-(6 if FAST else TRAIN_M))&(mo<start-VAL_M)
    ids=np.where(valid)[0]; te=ids[te_m[ids]]; va=ids[va_m[ids]]; tr=ids[tr_m[ids]]
    tr=tr[tr<(va.min()-HZN)] if len(va) else tr           # embargo
    if len(te)>200 and len(tr)>2000 and len(va)>500:
        mu=F.values[tr].mean(0); sd=F.values[tr].std(0)+1e-6                       # normalisasi HANYA dari data latih
        Fn=((F.values-mu)/sd).astype(np.float32); Fn=np.nan_to_num(Fn)
        print(f"fold start={start}: train={len(tr)} val={len(va)} test={len(te)}")
        m=fit(Fn,tr,va); P=predict(m,Fn,te); last=(m,mu,sd)
        a=[roc_auc_score(Y[te][:,k],P[:,k]) for k in (0,1)]; aucs.append(a); print(f"   AUC OOS long={a[0]:.4f} short={a[1]:.4f}")
        free=-1
        for n_,i in enumerate(te):
            if i<=free: continue
            k=0 if P[n_,0]>=P[n_,1] else 1
            if P[n_,k]>=p_be+MARGIN:
                p_=pL[i] if k==0 else pS[i]; ex=eL[i] if k==0 else eS[i]
                trades.append(dict(t=X.index[i],side=1 if k==0 else -1,pnl=p_,R=p_/(SL_ATR*X.atr.values[i]),fold=start,p=P[n_,k])); free=int(ex)
    start+=TEST_M; folds+=1
T=pd.DataFrame(trades); A=np.array(aucs)
print("\nAUC OOS rata-rata  long=%.4f short=%.4f | fold>0.53: %d/%d"%(A[:,0].mean(),A[:,1].mean(),((A>0.53).any(1)).sum(),len(A)))
if len(T):
    gp,gl=T.pnl[T.pnl>0].sum(),-T.pnl[T.pnl<0].sum(); eq=(1+0.005*T.R).cumprod(); dd=(eq/eq.cummax()-1).min()
    print(f"OOS: n={len(T)} WR={(T.pnl>0).mean():.1%} PF={gp/max(gl,1e-9):.2f} expR={T.R.mean():.3f} maxDD={dd:.1%} (risiko 0.5%/trade)")
else: print("Tidak ada trade di atas ambang (sinyal terlalu lemah).")

# %% [markdown]
# ## Ekspor ONNX (hanya jika lolos gerbang)

# %%
if last is not None and not FAST:
    m,mu,sd=last; m.eval().cpu()
    torch.onnx.export(m,torch.zeros(1,WIN,NF),"xau_seq.onnx",input_names=["x"],output_names=["logits"],opset_version=17)
    json.dump({"win":WIN,"features":list(F.columns),"mu":mu.tolist(),"sd":sd.tolist(),"p_breakeven":float(p_be),"margin":MARGIN,"sl_atr":SL_ATR,"tp_atr":TP_ATR},open("xau_seq_norm.json","w"))
    print("ONNX + norm tersimpan (BELUM dipasang: tunggu gerbang lolos)")
