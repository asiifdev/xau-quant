//+------------------------------------------------------------------+
//| XauScalp_EA.mq5 - breakout scalper M5 XAUUSD (EKSPERIMEN, DEMO)   |
//| Aturan tetap, ditetapkan sebelum backtest. Belum terbukti edge.   |
//| Pasang di chart XAUUSD M5.                                        |
//+------------------------------------------------------------------+
#property strict
#property version "1.00"
#include <Trade\Trade.mqh>

enum ENUM_SPROFILE { SP_CONSERVATIVE, SP_BALANCED, SP_AGGRESSIVE, SP_CUSTOM };
input ENUM_SPROFILE InpProfile   = SP_AGGRESSIVE; // preset risiko per trade (0.25% / 0.5% / 1.0%)
input double InpRiskPct      = 1.0;     // [CUSTOM] risiko per trade, % equity
input int    InpRangeBars    = 48;      // range breakout = 48 bar M5 (4 jam)
input double InpBufferATR    = 0.10;    // close harus melewati range +/- 0.10 ATR
input double InpSL_ATR       = 1.0;     // SL = 1.0 x ATR(14,M5)
input double InpTP_ATR       = 1.5;     // TP = 1.5 x ATR
input int    InpMaxHoldBars  = 24;      // time-stop 24 bar (2 jam)
input int    InpStartHour    = 10;      // jam server mulai (London open ~10:00)
input int    InpEndHour      = 20;      // jam server berhenti membuka posisi baru
input double InpMinATR       = 1.2;     // USD, lewati pasar mati
input int    InpMaxSpread    = 45;      // point
input int    InpMaxTradesDay = 6;
input int    InpNewsMinutes  = 20;      // blackout +/- menit sekitar rilis USD berdampak tinggi (0 = off)
input double InpMaxDailyLoss = 0.05;    // flatten + stop sehari
input double InpMaxDD        = 0.30;    // flatten + stop permanen
input double InpMaxLots      = 5.0;
input long   InpMagic        = 88002;
input bool   InpAllowTrading = true;

CTrade trade; string sym; int hATR = INVALID_HANDLE;
datetime g_lastBar = 0, g_day = 0; double g_peak = 0, g_dayEq = 0, g_risk;
int g_tradesToday = 0; bool g_halt = false, g_dayHalt = false;

void LogRow(const string what, const double v1 = 0, const double v2 = 0)
{
   int h = FileOpen("XauScalp_log.csv", FILE_READ | FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(h == INVALID_HANDLE) return;
   if(FileSize(h) == 0) FileWrite(h, "time", "event", "v1", "v2", "equity", "spread");
   FileSeek(h, 0, SEEK_END);
   FileWrite(h, TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS), what, DoubleToString(v1, 2), DoubleToString(v2, 2),
             DoubleToString(AccountInfoDouble(ACCOUNT_EQUITY), 2), (long)SymbolInfoInteger(sym, SYMBOL_SPREAD));
   FileClose(h);
}

int OnInit()
{
   sym = _Symbol;
   g_risk = InpRiskPct / 100.0;
   if(InpProfile == SP_CONSERVATIVE) g_risk = 0.0025;
   if(InpProfile == SP_BALANCED)     g_risk = 0.005;
   if(InpProfile == SP_AGGRESSIVE)   g_risk = 0.01;
   if(Period() != PERIOD_M5) Print("PERINGATAN: EA dirancang untuk chart M5.");
   trade.SetExpertMagicNumber(InpMagic); trade.SetDeviationInPoints(30); trade.SetTypeFillingBySymbol(sym);
   hATR = iATR(sym, PERIOD_M5, 14);
   g_peak = AccountInfoDouble(ACCOUNT_EQUITY); g_dayEq = g_peak;
   PrintFormat("XauScalp init: risk/trade=%.2f%% trading=%s", g_risk * 100, InpAllowTrading ? "ON" : "DRY");
   if(AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_REAL) Print("PERINGATAN: akun REAL. EA ini eksperimen, jangan dipakai live.");
   return INIT_SUCCEEDED;
}
void OnDeinit(const int reason) { if(hATR != INVALID_HANDLE) IndicatorRelease(hATR); }

bool HavePos(datetime &openTime)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong t = PositionGetTicket(i);
      if(t == 0 || PositionGetString(POSITION_SYMBOL) != sym || PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      openTime = (datetime)PositionGetInteger(POSITION_TIME); return true;
   }
   return false;
}
void CloseAll()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong t = PositionGetTicket(i);
      if(t == 0 || PositionGetString(POSITION_SYMBOL) != sym || PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      trade.PositionClose(t);
   }
}
// true bila ada rilis USD berdampak tinggi dalam +/- InpNewsMinutes (jika API kalender tak tersedia -> false)
bool NewsBlackout()
{
   if(InpNewsMinutes <= 0) return false;
   datetime now = TimeTradeServer();
   MqlCalendarValue v[];
   int n = CalendarValueHistory(v, now - InpNewsMinutes * 60, now + InpNewsMinutes * 60, NULL, "USD");
   if(n <= 0) return false;
   for(int i = 0; i < n; i++)
   {
      MqlCalendarEvent ev;
      if(CalendarEventById(v[i].event_id, ev) && ev.importance == CALENDAR_IMPORTANCE_HIGH) return true;
   }
   return false;
}

void RiskChecks()
{
   double eq = AccountInfoDouble(ACCOUNT_EQUITY); if(eq > g_peak) g_peak = eq;
   MqlDateTime d; TimeToStruct(TimeCurrent(), d); datetime day = StringToTime(StringFormat("%04d.%02d.%02d", d.year, d.mon, d.day));
   if(day != g_day) { g_day = day; g_dayEq = eq; g_dayHalt = false; g_tradesToday = 0; }
   if(!g_halt && (g_peak - eq) / g_peak > InpMaxDD) { CloseAll(); g_halt = true; LogRow("HALT_MAXDD"); Print("KILL-SWITCH drawdown."); }
   if(!g_dayHalt && eq < g_dayEq * (1.0 - InpMaxDailyLoss)) { CloseAll(); g_dayHalt = true; LogRow("HALT_DAY"); }
}

void OnTick()
{
   RiskChecks(); if(g_halt) return;
   datetime bar = iTime(sym, PERIOD_M5, 0);
   if(bar == g_lastBar) return;                 // hanya satu evaluasi per bar M5 baru
   g_lastBar = bar;

   datetime ot;
   if(HavePos(ot))                              // time-stop
   {
      if(TimeCurrent() - ot >= InpMaxHoldBars * 300) { CloseAll(); LogRow("TIMESTOP"); }
      return;
   }
   if(g_dayHalt || !InpAllowTrading || g_tradesToday >= InpMaxTradesDay) return;
   MqlDateTime t; TimeToStruct(TimeCurrent(), t);
   if(t.hour < InpStartHour || t.hour >= InpEndHour) return;
   if((long)SymbolInfoInteger(sym, SYMBOL_SPREAD) > InpMaxSpread) return;

   double atrv[]; ArraySetAsSeries(atrv, true);
   if(CopyBuffer(hATR, 0, 1, 1, atrv) != 1) return; double atr = atrv[0];
   if(atr < InpMinATR) return;
   MqlRates r[]; ArraySetAsSeries(r, true);
   if(CopyRates(sym, PERIOD_M5, 1, InpRangeBars + 2, r) < InpRangeBars + 2) return;   // r[0] = bar terakhir selesai
   double hh = -DBL_MAX, ll = DBL_MAX;
   for(int i = 1; i <= InpRangeBars; i++) { hh = MathMax(hh, r[i].high); ll = MathMin(ll, r[i].low); }
   int dir = 0;
   if(r[0].close > hh + InpBufferATR * atr && r[1].close <= hh + InpBufferATR * atr) dir = 1;
   if(r[0].close < ll - InpBufferATR * atr && r[1].close >= ll - InpBufferATR * atr) dir = -1;
   if(dir == 0) return;
   if(NewsBlackout()) { LogRow("NEWS_SKIP"); return; }

   double ask = SymbolInfoDouble(sym, SYMBOL_ASK), bid = SymbolInfoDouble(sym, SYMBOL_BID);
   double entry = (dir > 0) ? ask : bid;
   double slDist = InpSL_ATR * atr, tpDist = InpTP_ATR * atr;
   double tsz = SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_SIZE), tval = SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_VALUE);
   double riskMoney = AccountInfoDouble(ACCOUNT_EQUITY) * g_risk;
   double lots = riskMoney / (slDist / tsz * tval);
   double step = SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP), minl = SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN);
   lots = MathFloor(lots / step + 1e-9) * step;
   if(lots < minl) { LogRow("SKIP_MINLOT", lots, minl); return; }   // jangan melebihi risiko yang ditetapkan
   lots = MathMin(lots, MathMin(InpMaxLots, SymbolInfoDouble(sym, SYMBOL_VOLUME_MAX)));
   int dg = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
   double sl = NormalizeDouble((dir > 0) ? entry - slDist : entry + slDist, dg);
   double tp = NormalizeDouble((dir > 0) ? entry + tpDist : entry - tpDist, dg);
   bool ok = (dir > 0) ? trade.Buy(lots, sym, 0, sl, tp, "XauScalp") : trade.Sell(lots, sym, 0, sl, tp, "XauScalp");
   if(ok) { g_tradesToday++; LogRow(dir > 0 ? "BUY" : "SELL", lots, atr); }
   else PrintFormat("Order fail ret=%u %s", trade.ResultRetcode(), trade.ResultRetcodeDescription());
}
