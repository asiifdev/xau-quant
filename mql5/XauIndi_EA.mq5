//+------------------------------------------------------------------+
//| XauIndi_EA.mq5 - EA indikator (RSI / MACD / EMA) yang bisa dioptimasi|
//| EKSPERIMEN, AKUN DEMO. Semua parameter bisa diubah di Strategy Tester|
//+------------------------------------------------------------------+
#property strict
#property version "1.00"
#include <Trade\Trade.mqh>

input int    InpMode        = 0;      // 0=RSI cross keluar oversold/overbought, 1=MACD cross, 2=RSI melewati 50 + MACD hist searah
input bool   InpUseTrend    = true;   // hanya searah EMA tren
input int    InpTrendEMA    = 200;    // periode EMA tren
input int    InpRSI         = 14;
input int    InpRsiOS       = 30;     // oversold (mode 0)
input int    InpRsiOB       = 70;     // overbought (mode 0)
input int    InpMacdFast    = 12;
input int    InpMacdSlow    = 26;
input int    InpMacdSig     = 9;
input int    InpATR         = 14;
input double InpSL_ATR      = 1.5;
input double InpTP_ATR      = 2.0;
input int    InpMaxHold     = 48;     // bar, time-stop
input int    InpStartHour   = 8;      // jam server
input int    InpEndHour     = 21;
input int    InpMaxSpread   = 45;     // point
input double InpMinATR      = 0.0;    // USD, 0 = off
input int    InpMaxTradesDay= 4;
input double InpRiskPct     = 0.5;    // % equity per trade
input double InpMaxDailyLoss= 0.05;
input double InpMaxDD       = 0.30;
input long   InpMagic       = 88003;

CTrade trade; string sym; ENUM_TIMEFRAMES tf;
int hRSI, hMACD, hEMA, hATR; datetime g_lastBar = 0, g_day = 0;
double g_peak = 0, g_dayEq = 0; int g_tradesToday = 0; bool g_halt = false, g_dayHalt = false;

int OnInit()
{
   sym = _Symbol; tf = (ENUM_TIMEFRAMES)Period();
   hRSI = iRSI(sym, tf, InpRSI, PRICE_CLOSE); hMACD = iMACD(sym, tf, InpMacdFast, InpMacdSlow, InpMacdSig, PRICE_CLOSE);
   hEMA = iMA(sym, tf, InpTrendEMA, 0, MODE_EMA, PRICE_CLOSE); hATR = iATR(sym, tf, InpATR);
   if(hRSI == INVALID_HANDLE || hMACD == INVALID_HANDLE || hEMA == INVALID_HANDLE || hATR == INVALID_HANDLE) return INIT_FAILED;
   if(InpMacdFast >= InpMacdSlow) return INIT_PARAMETERS_INCORRECT;       // kombinasi tidak valid (dilewati optimizer)
   trade.SetExpertMagicNumber(InpMagic); trade.SetDeviationInPoints(30); trade.SetTypeFillingBySymbol(sym);
   g_peak = AccountInfoDouble(ACCOUNT_EQUITY); g_dayEq = g_peak;
   return INIT_SUCCEEDED;
}
void OnDeinit(const int r) { IndicatorRelease(hRSI); IndicatorRelease(hMACD); IndicatorRelease(hEMA); IndicatorRelease(hATR); }

bool Get(const int h, const int buf, const int shift, const int n, double &arr[])
{ ArraySetAsSeries(arr, true); return CopyBuffer(h, buf, shift, n, arr) == n; }

bool HavePos(datetime &ot)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   { ulong t = PositionGetTicket(i);
     if(t == 0 || PositionGetString(POSITION_SYMBOL) != sym || PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
     ot = (datetime)PositionGetInteger(POSITION_TIME); return true; }
   return false;
}
void CloseAll()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   { ulong t = PositionGetTicket(i);
     if(t == 0 || PositionGetString(POSITION_SYMBOL) != sym || PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
     trade.PositionClose(t); }
}
void RiskChecks()
{
   double eq = AccountInfoDouble(ACCOUNT_EQUITY); if(eq > g_peak) g_peak = eq;
   MqlDateTime d; TimeToStruct(TimeCurrent(), d); datetime day = StringToTime(StringFormat("%04d.%02d.%02d", d.year, d.mon, d.day));
   if(day != g_day) { g_day = day; g_dayEq = eq; g_dayHalt = false; g_tradesToday = 0; }
   if(!g_halt && (g_peak - eq) / g_peak > InpMaxDD) { CloseAll(); g_halt = true; }
   if(!g_dayHalt && eq < g_dayEq * (1.0 - InpMaxDailyLoss)) { CloseAll(); g_dayHalt = true; }
}

// +1 buy, -1 sell, 0 none. Semua sinyal dari bar yang sudah selesai (shift 1) dibanding shift 2.
int Signal(const double price)
{
   double ema[], rsi[], mm[], ms[];
   if(!Get(hEMA, 0, 1, 1, ema) || !Get(hRSI, 0, 1, 3, rsi) || !Get(hMACD, 0, 1, 3, mm) || !Get(hMACD, 1, 1, 3, ms)) return 0;
   int sig = 0;
   if(InpMode == 0)
   {
      if(rsi[1] <= InpRsiOS && rsi[0] > InpRsiOS) sig = 1;
      if(rsi[1] >= InpRsiOB && rsi[0] < InpRsiOB) sig = -1;
   }
   else if(InpMode == 1)
   {
      if(mm[1] <= ms[1] && mm[0] > ms[0]) sig = 1;
      if(mm[1] >= ms[1] && mm[0] < ms[0]) sig = -1;
   }
   else
   {
      double h0 = mm[0] - ms[0];
      if(rsi[1] <= 50 && rsi[0] > 50 && h0 > 0) sig = 1;
      if(rsi[1] >= 50 && rsi[0] < 50 && h0 < 0) sig = -1;
   }
   if(sig != 0 && InpUseTrend)
   {
      double cl[]; ArraySetAsSeries(cl, true); if(CopyClose(sym, tf, 1, 1, cl) != 1) return 0;
      if(sig > 0 && cl[0] < ema[0]) sig = 0;
      if(sig < 0 && cl[0] > ema[0]) sig = 0;
   }
   return sig;
}

void OnTick()
{
   RiskChecks(); if(g_halt) return;
   datetime bar = iTime(sym, tf, 0); if(bar == g_lastBar) return; g_lastBar = bar;
   datetime ot;
   if(HavePos(ot)) { if(TimeCurrent() - ot >= (long)InpMaxHold * PeriodSeconds(tf)) CloseAll(); return; }
   if(g_dayHalt || g_tradesToday >= InpMaxTradesDay) return;
   MqlDateTime t; TimeToStruct(TimeCurrent(), t); if(t.hour < InpStartHour || t.hour >= InpEndHour) return;
   if((long)SymbolInfoInteger(sym, SYMBOL_SPREAD) > InpMaxSpread) return;
   double atrv[]; if(!Get(hATR, 0, 1, 1, atrv)) return; double atr = atrv[0];
   if(atr < InpMinATR || atr <= 0) return;
   int dir = Signal(0); if(dir == 0) return;
   double ask = SymbolInfoDouble(sym, SYMBOL_ASK), bid = SymbolInfoDouble(sym, SYMBOL_BID), entry = (dir > 0) ? ask : bid;
   double slD = InpSL_ATR * atr, tpD = InpTP_ATR * atr;
   double tsz = SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_SIZE), tval = SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_VALUE);
   double lots = AccountInfoDouble(ACCOUNT_EQUITY) * InpRiskPct / 100.0 / (slD / tsz * tval);
   double step = SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP), minl = SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN);
   lots = MathFloor(lots / step + 1e-9) * step; if(lots < minl) return;
   lots = MathMin(lots, SymbolInfoDouble(sym, SYMBOL_VOLUME_MAX));
   int dg = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
   double sl = NormalizeDouble((dir > 0) ? entry - slD : entry + slD, dg), tp = NormalizeDouble((dir > 0) ? entry + tpD : entry - tpD, dg);
   bool ok = (dir > 0) ? trade.Buy(lots, sym, 0, sl, tp, "XauIndi") : trade.Sell(lots, sym, 0, sl, tp, "XauIndi");
   if(ok) g_tradesToday++;
}
//+------------------------------------------------------------------+
//| OnTester: kriteria optimasi kustom = expectancy-ish, hukum DD & trade sedikit |
//+------------------------------------------------------------------+
double OnTester()
{
   double trades = TesterStatistics(STAT_TRADES);
   if(trades < 150) return 0.0;                                  // abaikan konfigurasi dengan sampel kecil
   double pf = TesterStatistics(STAT_PROFIT_FACTOR), dd = TesterStatistics(STAT_EQUITY_DDREL_PERCENT);
   double np = TesterStatistics(STAT_PROFIT);
   if(np <= 0) return 0.0;
   return pf * MathSqrt(trades) / MathMax(dd, 1.0);
}
