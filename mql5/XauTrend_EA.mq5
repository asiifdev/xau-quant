//+------------------------------------------------------------------+
//| XauTrend_EA.mq5 - trend D1 vol-targeted, dengan risk layer        |
//| STATUS: kandidat forward-test di AKUN DEMO. Belum terbukti edge.  |
//| Pasang di chart XAUUSD D1. Satu keputusan per bar D1 baru.        |
//+------------------------------------------------------------------+
#property strict
#property version "1.00"
#include <Trade\Trade.mqh>
#include "XauTrendSignal.mqh"

enum ENUM_PROFILE { PROFILE_CONSERVATIVE, PROFILE_BALANCED, PROFILE_AGGRESSIVE, PROFILE_CUSTOM };
input ENUM_PROFILE InpProfile = PROFILE_AGGRESSIVE;  // preset risiko (CUSTOM = pakai nilai di bawah)
input double InpTargetVol    = 0.35;   // [CUSTOM] target volatilitas tahunan akun
input double InpMaxLev       = 6.0;    // [CUSTOM] batas |exposure| / equity
input double InpMaxLots      = 1.0;    // batas lot absolut
input bool   InpMinLotFloor  = false;  // true = paksa lot minimum bila hasil hitung < min lot (LEVERAGE BESAR!)
input double InpBand         = 0.25;   // rebalance bila lot berubah > 25%
input int    InpMaxSpread    = 80;     // point; di atas ini tunda eksekusi
input double InpStopATR      = 5.0;     // [CUSTOM] SL darurat = N x ATR(D1,14); 0 = tanpa SL
input double InpMaxDailyLoss = 0.06;   // [CUSTOM] flatten + berhenti sehari bila equity turun X dari awal hari
input double InpMaxDD        = 0.40;   // [CUSTOM] flatten + berhenti PERMANEN bila DD dari puncak X
input long   InpMagic        = 88001;
input bool   InpAllowTrading = true;   // false = hanya log sinyal (dry run)

CTrade   trade;
string   sym;
int      hATR = INVALID_HANDLE;
datetime g_lastBar = 0, g_dayStart = 0;
double   g_peak = 0, g_dayEq = 0;
double   g_tvol, g_maxLev, g_stopATR, g_maxDay, g_maxDD;
bool     g_halt = false, g_dayHalt = false, g_pending = false;

void Log(const string action, const double sig, const double vol, const double frac, const double lotsT, const double lotsC)
{
   int h = FileOpen("XauTrend_log.csv", FILE_READ | FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(h == INVALID_HANDLE) return;
   if(FileSize(h) == 0) FileWrite(h, "time", "action", "sig", "vol", "frac", "lots_target", "lots_current", "equity", "spread");
   FileSeek(h, 0, SEEK_END);
   FileWrite(h, TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS), action, DoubleToString(sig, 3), DoubleToString(vol, 4),
             DoubleToString(frac, 4), DoubleToString(lotsT, 2), DoubleToString(lotsC, 2),
             DoubleToString(AccountInfoDouble(ACCOUNT_EQUITY), 2), (long)SymbolInfoInteger(sym, SYMBOL_SPREAD));
   FileClose(h);
}

void GetPos(int &dir, double &lots)
{
   dir = 0; lots = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong t = PositionGetTicket(i);
      if(t == 0 || PositionGetString(POSITION_SYMBOL) != sym || PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      double v = PositionGetDouble(POSITION_VOLUME);
      long ty = PositionGetInteger(POSITION_TYPE);
      lots += v; dir = (ty == POSITION_TYPE_BUY) ? 1 : -1;
   }
}

void CloseAll()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong t = PositionGetTicket(i);
      if(t == 0 || PositionGetString(POSITION_SYMBOL) != sym || PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      if(!trade.PositionClose(t)) PrintFormat("Close fail ticket=%I64u ret=%u %s", t, trade.ResultRetcode(), trade.ResultRetcodeDescription());
   }
}

int OnInit()
{
   sym = _Symbol;
   g_tvol = InpTargetVol; g_maxLev = InpMaxLev; g_stopATR = InpStopATR; g_maxDay = InpMaxDailyLoss; g_maxDD = InpMaxDD;
   // profil terukur di backtest D1 XAUUSD 2021-2026 (Sharpe sama ~0.82; risiko berskala): CAGR / maxDD
   if(InpProfile == PROFILE_CONSERVATIVE) { g_tvol = 0.10; g_maxLev = 3;  g_stopATR = 4; g_maxDay = 0.03; g_maxDD = 0.15; } // ~7% / -10%
   if(InpProfile == PROFILE_BALANCED)     { g_tvol = 0.20; g_maxLev = 4;  g_stopATR = 4; g_maxDay = 0.04; g_maxDD = 0.25; } // ~14% / -19%
   if(InpProfile == PROFILE_AGGRESSIVE)   { g_tvol = 0.35; g_maxLev = 6;  g_stopATR = 5; g_maxDay = 0.06; g_maxDD = 0.40; } // ~23% / -33%
   if(Period() != PERIOD_D1) Print("PERINGATAN: EA dirancang untuk chart D1 (sinyal tetap memakai bar D1).");
   trade.SetExpertMagicNumber(InpMagic);
   trade.SetDeviationInPoints(30);
   trade.SetTypeFillingBySymbol(sym);
   hATR = iATR(sym, PERIOD_D1, 14);
   g_peak = AccountInfoDouble(ACCOUNT_EQUITY);
   g_dayEq = g_peak;
   PrintFormat("XauTrend init: %s equity=%.2f %s trading=%s | tvol=%.2f maxLev=%.1f stopATR=%.1f dayLoss=%.0f%% killDD=%.0f%%", sym, g_peak, AccountInfoString(ACCOUNT_CURRENCY), InpAllowTrading ? "ON" : "DRY-RUN", g_tvol, g_maxLev, g_stopATR, g_maxDay*100, g_maxDD*100);
   if(AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
      Print("PERINGATAN: ini BUKAN akun demo. EA ini belum lolos validasi, jangan dipakai live.");
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason) { if(hATR != INVALID_HANDLE) IndicatorRelease(hATR); }

void RiskChecks()
{
   double eq = AccountInfoDouble(ACCOUNT_EQUITY);
   if(eq > g_peak) g_peak = eq;
   datetime d = iTime(sym, PERIOD_D1, 0);
   if(d != g_dayStart) { g_dayStart = d; g_dayEq = eq; g_dayHalt = false; }
   if(!g_halt && g_peak > 0 && (g_peak - eq) / g_peak > g_maxDD)
   { CloseAll(); g_halt = true; Log("HALT_MAXDD", 0, 0, 0, 0, 0); Print("KILL-SWITCH: drawdown melewati batas, EA berhenti permanen."); }
   if(!g_dayHalt && g_dayEq > 0 && eq < g_dayEq * (1.0 - g_maxDay))
   { CloseAll(); g_dayHalt = true; Log("HALT_DAY", 0, 0, 0, 0, 0); Print("Batas rugi harian tercapai, berhenti sampai bar D1 berikutnya."); }
}

// true = selesai (atau tidak ada tindakan); false = tertunda (mis. spread terlalu lebar)
bool Rebalance()
{
   double sig, vol;
   if(!TrendSignalAt(sym, 1, sig, vol)) { Log("NO_DATA", 0, 0, 0, 0, 0); return true; }
   double frac = MathMax(-g_maxLev, MathMin(g_maxLev, sig * g_tvol / vol));

   double price = SymbolInfoDouble(sym, SYMBOL_BID);
   double tsz = SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_SIZE), tval = SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_VALUE);
   double notionalPerLot = price / tsz * tval;                       // nilai 1 lot dalam mata uang akun
   double eq = AccountInfoDouble(ACCOUNT_EQUITY);
   double step = SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP), minl = SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN);
   double maxl = MathMin(SymbolInfoDouble(sym, SYMBOL_VOLUME_MAX), InpMaxLots);

   double lotsT = MathAbs(frac) * eq / notionalPerLot;
   lotsT = MathFloor(lotsT / step + 1e-9) * step;
   if(lotsT < minl)
   {
      if(InpMinLotFloor && MathAbs(frac) > 0.05) lotsT = minl;
      else lotsT = 0;
   }
   lotsT = MathMin(lotsT, maxl);
   int dirT = (lotsT > 0) ? ((frac > 0) ? 1 : -1) : 0;

   int dirC; double lotsC; GetPos(dirC, lotsC);
   bool change = (dirT != dirC) || (dirT != 0 && MathAbs(lotsT - lotsC) > InpBand * lotsC);
   if(!change) { Log("HOLD", sig, vol, frac, dirT * lotsT, dirC * lotsC); return true; }
   if(!InpAllowTrading) { Log("DRYRUN_CHANGE", sig, vol, frac, dirT * lotsT, dirC * lotsC); return true; }
   if((long)SymbolInfoInteger(sym, SYMBOL_SPREAD) > InpMaxSpread) { return false; }

   if(dirT == 0 && MathAbs(frac) > 0.05 && InpMinLotFloor == false)
      Print("INFO: hasil hitung < lot minimum (equity terlalu kecil untuk strategi ini), posisi tidak dibuka.");
   if(dirC != 0) CloseAll();
   if(dirT != 0)
   {
      double sl = 0;
      double atr[]; ArraySetAsSeries(atr, true);
      if(g_stopATR > 0 && CopyBuffer(hATR, 0, 1, 1, atr) == 1)
         sl = (dirT > 0) ? price - g_stopATR * atr[0] : SymbolInfoDouble(sym, SYMBOL_ASK) + g_stopATR * atr[0];
      sl = (sl > 0) ? NormalizeDouble(sl, (int)SymbolInfoInteger(sym, SYMBOL_DIGITS)) : 0;
      bool ok = (dirT > 0) ? trade.Buy(lotsT, sym, 0, sl, 0, "XauTrend") : trade.Sell(lotsT, sym, 0, sl, 0, "XauTrend");
      if(!ok) PrintFormat("Order fail ret=%u %s", trade.ResultRetcode(), trade.ResultRetcodeDescription());
   }
   Log(dirT == 0 ? "FLAT" : (dirT > 0 ? "LONG" : "SHORT"), sig, vol, frac, dirT * lotsT, dirC * lotsC);
   return true;
}

void OnTick()
{
   RiskChecks();
   if(g_halt || g_dayHalt) return;
   datetime bar = iTime(sym, PERIOD_D1, 0);
   if(bar != g_lastBar) { g_lastBar = bar; g_pending = true; }
   if(!g_pending) return;
   if(TimeCurrent() - bar > 6 * 3600) { g_pending = false; Log("SKIP_SPREAD_TIMEOUT", 0, 0, 0, 0, 0); return; }
   if(Rebalance()) g_pending = false;
}
