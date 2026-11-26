# %% [markdown]
# # XAUUSD research v1: triple-barrier + LightGBM + walk-forward
# Tujuan: mengukur apakah ada edge NYATA (setelah spread) secara out-of-sample. Bukan mencari angka bagus.
# Data: `XAUUSD_M1.csv` dari `mql5/ExportBars.mq5` (waktu = SERVER TIME broker, dipakai apa adanya agar konsisten dengan EA live).

# %%
# !pip -q install lightgbm numba pyarrow
import numpy as np, pandas as pd, lightgbm as lgb
from numba import njit

# ---- CONFIG (ubah di sini) ----
CSV_PATH   = "/content/drive/MyDrive/xau/XAUUSD_M1.csv"   # hasil ExportBars.mq5
POINT      = 0.01        # XAUUSD HFM: 0.01 (lihat XAUUSD_spec.csv)
RESAMPLE   = "5min"      # bar kerja model
ATR_N      = 14
TP_ATR     = 1.5         # take profit = 1.5 ATR
SL_ATR     = 1.0         # stop loss   = 1.0 ATR
HORIZON    = 48          # bar maks (5 mnt x 48 = 4 jam)
COMMISSION = 0.0         # USD/oz round-trip. HFM Pro/Zero: isi sesuai akun
EXTRA_SLIP = 0.05        # USD/oz slippage buffer per trade
THRESH     = 0.55        # ambang probabilitas masuk
RISK_PER_TRADE = 0.005   # 0.5% equity per trade (simulasi)
TEST_MONTHS, MIN_TRAIN_MONTHS = 2, 12

# %%
# from google.colab import drive; drive.mount('/content/drive')
raw = pd.read_csv(CSV_PATH)
raw["time"] = pd.to_datetime(raw["time"], unit="s")
raw = raw.drop_duplicates("time").set_index("time").sort_index()
agg = {"open":"first","high":"max","low":"min","close":"last","tick_volume":"sum","spread":"mean"}
df = raw.resample(RESAMPLE).agg(agg).dropna()
print(df.shape, df.index.min(), "->", df.index.max())

# %% [markdown]
# ## Fitur (hanya memakai informasi sampai bar t, ditutup)

# %%
def atr(d, n):
    pc = d.close.shift()
    tr = pd.concat([d.high-d.low, (d.high-pc).abs(), (d.low-pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False).mean()

def rsi(c, n=14):
    d = c.diff(); up = d.clip(lower=0).ewm(alpha=1/n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    return 100 - 100/(1 + up/(dn+1e-12))

f = pd.DataFrame(index=df.index)
df["atr"] = atr(df, ATR_N)
f["atr_pct"]   = df.atr / df.close
f["atr_ratio"] = df.atr / df.atr.rolling(288).mean()           # volatilitas relatif vs ~1 hari
for k in (1, 3, 6, 12, 48):
    f[f"ret_{k}"] = (df.close / df.close.shift(k) - 1) / f.atr_pct
for n in (20, 50, 200):
    f[f"dist_ema{n}"] = (df.close - df.close.ewm(span=n, adjust=False).mean()) / df.atr
f["rsi14"]     = rsi(df.close)
f["range_rel"] = (df.high - df.low) / df.atr
f["body_rel"]  = (df.close - df.open) / df.atr
f["upwick"]    = (df.high - df[["open","close"]].max(axis=1)) / df.atr
f["dnwick"]    = (df[["open","close"]].min(axis=1) - df.low) / df.atr
f["spread_pt"] = df.spread
f["hour"]      = df.index.hour                                  # server time
f["dow"]       = df.index.dayofweek
f["hh_48"]     = (df.close - df.high.rolling(48).max()) / df.atr
f["ll_48"]     = (df.close - df.low.rolling(48).min()) / df.atr
f = f.replace([np.inf, -np.inf], np.nan)

# %% [markdown]
# ## Label triple-barrier (masuk di OPEN bar berikutnya, biaya sudah dihitung)

# %%
@njit(cache=True)
def barrier(o, h, l, c, atrv, side, tp_m, sl_m, horizon, cost):
    """return pnl (USD/oz), exit_idx. side=+1 long / -1 short. Entry di open[i+1].
    Jika TP dan SL tersentuh di bar yang sama -> dianggap SL (konservatif)."""
    n = len(c)
    pnl = np.full(n, np.nan); ex = np.full(n, -1, np.int64)
    for i in range(n - horizon - 2):
        a = atrv[i]
        if not (a > 0): continue
        e = o[i+1]
        tp = e + side*tp_m*a; sl = e - side*sl_m*a
        res = np.nan; j_exit = -1
        for j in range(i+1, i+1+horizon):
            hit_sl = (l[j] <= sl) if side > 0 else (h[j] >= sl)
            hit_tp = (h[j] >= tp) if side > 0 else (l[j] <= tp)
            if hit_sl: res = -sl_m*a; j_exit = j; break
            if hit_tp: res = tp_m*a;  j_exit = j; break
        if j_exit < 0:
            j_exit = i + horizon; res = side*(c[j_exit] - e)
        pnl[i] = res - cost[i+1]; ex[i] = j_exit
    return pnl, ex

o,h,l,c = (df[k].values.astype(np.float64) for k in ("open","high","low","close"))
cost = df.spread.values * POINT + COMMISSION + EXTRA_SLIP      # biaya per trade (USD/oz)
pnl_L, ex_L = barrier(o,h,l,c, df.atr.values, +1, TP_ATR, SL_ATR, HORIZON, cost)
pnl_S, ex_S = barrier(o,h,l,c, df.atr.values, -1, TP_ATR, SL_ATR, HORIZON, cost)
df["pnl_L"], df["ex_L"], df["pnl_S"], df["ex_S"] = pnl_L, ex_L, pnl_S, ex_S
df["dpos"] = np.arange(len(df))
df["y_L"] = (df.pnl_L > 0).astype(float).where(df.pnl_L.notna())
df["y_S"] = (df.pnl_S > 0).astype(float).where(df.pnl_S.notna())
base = df[["y_L","y_S"]].mean()
print("base win-rate long/short:", base.round(3).to_dict(),
      "| break-even WR ~", round(SL_ATR/(TP_ATR+SL_ATR), 3), "(sebelum biaya)")

# %% [markdown]
# ## Walk-forward (expanding window, embargo = HORIZON bar) + backtest satu posisi sekaligus

# %%
FEATS = list(f.columns)
data = f.join(df[["y_L","y_S","pnl_L","pnl_S","ex_L","ex_S","atr","dpos"]]).dropna(subset=FEATS+["y_L","y_S"])
PARAMS = dict(objective="binary", learning_rate=0.03, num_leaves=15, min_data_in_leaf=500,
              feature_fraction=0.7, bagging_fraction=0.7, bagging_freq=1,
              lambda_l2=10.0, verbose=-1, seed=7)

def months(idx): return idx.year*12 + idx.month
mo = months(data.index); m0, m1 = mo.min(), mo.max()
trades = []
start = m0 + MIN_TRAIN_MONTHS
while start <= m1:
    tr_mask = (mo < start)
    te_mask = (mo >= start) & (mo < start + TEST_MONTHS)
    tr = data[tr_mask].iloc[:-HORIZON]          # embargo: buang HORIZON bar terakhir train
    te = data[te_mask]
    if len(te) and len(tr) > 5000:
        mL = lgb.train(PARAMS, lgb.Dataset(tr[FEATS], tr.y_L), 300)
        mS = lgb.train(PARAMS, lgb.Dataset(tr[FEATS], tr.y_S), 300)
        pL, pS = mL.predict(te[FEATS]), mS.predict(te[FEATS])
        free_until = -1                          # posisi bar (ruang indeks df) saat posisi terakhir tertutup
        for k, (ts, row) in enumerate(te.iterrows()):
            if row.dpos <= free_until: continue
            side = 0
            if pL[k] >= THRESH and pL[k] >= pS[k]: side = 1
            elif pS[k] >= THRESH: side = -1
            if side == 0: continue
            p = row.pnl_L if side > 0 else row.pnl_S
            free_until = int(row.ex_L if side > 0 else row.ex_S)
            trades.append(dict(time=ts, side=side, pnl=p, sl_dist=SL_ATR*row.atr,
                               fold=start, prob=pL[k] if side > 0 else pS[k]))
    start += TEST_MONTHS

T = pd.DataFrame(trades)
print("trades:", len(T))

# %% [markdown]
# ## Hasil out-of-sample (setelah biaya)

# %%
def report(T):
    if T.empty: print("Tidak ada trade. Turunkan THRESH atau cek data."); return
    T = T.copy(); T["R"] = T.pnl / T.sl_dist
    gp, gl = T.pnl[T.pnl > 0].sum(), -T.pnl[T.pnl < 0].sum()
    eq = (1 + RISK_PER_TRADE*T.R).cumprod()
    dd = (eq/eq.cummax() - 1).min()
    print(f"trades={len(T)}  winrate={(T.pnl>0).mean():.1%}  PF={gp/max(gl,1e-9):.2f}  "
          f"expectancy={T.R.mean():.3f}R  maxDD={dd:.1%}  final_equity(x)={eq.iloc[-1]:.2f}")
    print(T.groupby("fold").apply(lambda g: pd.Series({
        "n": len(g), "wr": (g.pnl>0).mean(), "R_sum": g.R.sum(),
        "PF": g.pnl[g.pnl>0].sum()/max(-g.pnl[g.pnl<0].sum(),1e-9)})).round(2))
    return eq
eq = report(T)
if eq is not None:
    import matplotlib.pyplot as plt
    plt.figure(figsize=(10,3)); plt.plot(T.time, eq.values); plt.title("Equity OOS (risk 0.5%/trade)"); plt.show()

# %% [markdown]
# ### Cara membaca hasil
# * Lolos kalau: PF > 1.3, expectancy > 0.1R, maxDD < 15%, dan **mayoritas fold** positif (bukan satu fold yang menyumbang semuanya).
# * Kalau gagal: JANGAN langsung menambah model rumit. Ubah TP/SL, horizon, atau fitur, lalu uji ulang di data yang tidak dipakai saat tuning.
