//+------------------------------------------------------------------+
//| XauPucuk_IDR.mq5 — Intrabar Wick-Bounce Pucuk Scalper (IDR)      |
//| Fast In / Fast Out on M1, M5, M15 (tick-by-tick intrabar entry)  |
//| Enters at BB/Swing extreme + real-time bounce, Micro-TP in IDR   |
//+------------------------------------------------------------------+
#property copyright "xau-quant"
#property version   "1.00"
#property strict

#include <Trade\Trade.mqh>

//--- Input: IDR Account & Fast Exit
input group "=== IDR Account & Fast Exit ==="
input double   InpLot             = 0.01;     // Fixed lot size
input double   InpTP_IDR          = 35000.0;  // Fast Micro-TP in IDR (e.g. 30K-50K)
input double   InpSL_IDR          = 75000.0;  // Safety SL in IDR
input bool     InpUseBE           = true;     // Enable quick Breakeven
input double   InpBE_Trigger_IDR  = 22000.0;  // Move SL to BE+Lock at X IDR
input double   InpBE_Lock_IDR     = 5000.0;   // Profit locked at BE (IDR)
input bool     InpUseDynTrail     = true;     // Enable dynamic trail after BE
input double   InpTrail_Dist_IDR  = 18000.0;  // Dynamic trail distance (IDR)
input double   InpDailyTarget_IDR = 1000000.0;// Daily target (IDR)
input bool     InpStopAtTarget    = false;    // Pause new entries after target hit
input double   InpDailyMaxLoss_IDR= 300000.0; // Daily max loss guard (IDR, 0=off)
input int      InpMaxTotalPos     = 3;        // Max simultaneous open positions
input int      InpMaxSpread       = 450;      // Max spread (points)
input int      InpSlippage        = 40;       // Slippage (points)

//--- Input: Intrabar Pucuk Detection (M1 / M5 / M15)
input group "=== Intrabar Pucuk Engines ==="
input bool     InpEnableM1        = true;     // Enable M1 Pucuk
input bool     InpEnableM5        = true;     // Enable M5 Pucuk
input bool     InpEnableM15       = true;     // Enable M15 Pucuk
input int      InpM1_Magic        = 92001;    // M1 Magic
input int      InpM5_Magic        = 92005;    // M5 Magic
input int      InpM15_Magic       = 92015;    // M15 Magic

input group "=== Pucuk Wick-Bounce & Guard ==="
input int      InpBB_Period       = 20;       // Bollinger Bands period
input double   InpBB_Dev          = 2.0;      // Bollinger Bands deviation
input int      InpRSI_Period      = 7;        // Fast RSI period (intrabar)
input double   InpRSI_Oversold    = 35.0;     // Max RSI for BUY pucuk
input double   InpRSI_Overbought  = 65.0;     // Min RSI for SELL pucuk
input int      InpBounce_Pts      = 35;       // Min bounce from candle Low/High (points)
input int      InpMaxChase_Pts    = 140;      // Max distance from Low/High (points, stay near tip!)
input bool     InpUseADX_Guard    = true;     // Block counter-trend during extreme breakout
input int      InpADX_Period      = 14;       // ADX period
input double   InpMaxADX          = 35.0;     // Max ADX allowed for mean-reversion
input int      InpCooldownSec     = 45;       // Cooldown seconds between entries per TF

//--- Input: Visual
input group "=== Dashboard ==="
input bool     InpShowDashboard   = true;
input color    InpDashBg          = C'16,22,34';
input color    InpDashText        = clrWhiteSmoke;
input int      InpDashX           = 16;
input int      InpDashY           = 26;

//--- Engine slot
struct PucukSlot
{
   string            label;
   ENUM_TIMEFRAMES   tf;
   bool              enabled;
   int               magic;
   int               h_bb;
   int               h_rsi;
   int               h_adx;
   datetime          last_entry_time;
   datetime          last_bar_traded;
};

#define PUCUK_SLOTS 3
PucukSlot g_slots[PUCUK_SLOTS];

CTrade   trade;
double   g_day_start_bal = 0;
datetime g_day_date = 0;
string   g_prefix = "XPK_";

//+------------------------------------------------------------------+
void InitSlot(int idx, string lbl, ENUM_TIMEFRAMES tf, bool en, int magic)
{
   g_slots[idx].label           = lbl;
   g_slots[idx].tf              = tf;
   g_slots[idx].enabled         = en;
   g_slots[idx].magic           = magic;
   g_slots[idx].h_bb            = INVALID_HANDLE;
   g_slots[idx].h_rsi           = INVALID_HANDLE;
   g_slots[idx].h_adx           = INVALID_HANDLE;
   g_slots[idx].last_entry_time = 0;
   g_slots[idx].last_bar_traded = 0;
}

//+------------------------------------------------------------------+
int OnInit()
{
   if(!MQLInfoInteger(MQL_TESTER) && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
   {
      Alert("WARNING: DEMO only!");
      return INIT_FAILED;
   }

   trade.SetDeviationInPoints(InpSlippage);
   trade.SetTypeFilling(ORDER_FILLING_FOK);

   InitSlot(0, "M15", PERIOD_M15, InpEnableM15, InpM15_Magic);
   InitSlot(1, "M5",  PERIOD_M5,  InpEnableM5,  InpM5_Magic);
   InitSlot(2, "M1",  PERIOD_M1,  InpEnableM1,  InpM1_Magic);

   for(int i = 0; i < PUCUK_SLOTS; i++)
   {
      if(!g_slots[i].enabled) continue;
      ENUM_TIMEFRAMES tf = g_slots[i].tf;
      g_slots[i].h_bb  = iBands(_Symbol, tf, InpBB_Period, 0, InpBB_Dev, PRICE_CLOSE);
      g_slots[i].h_rsi = iRSI(_Symbol, tf, InpRSI_Period, PRICE_CLOSE);
      g_slots[i].h_adx = iADX(_Symbol, tf, InpADX_Period);

      if(g_slots[i].h_bb == INVALID_HANDLE || g_slots[i].h_rsi == INVALID_HANDLE || g_slots[i].h_adx == INVALID_HANDLE)
         return INIT_FAILED;
   }

   return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   CleanupDash();
   for(int i = 0; i < PUCUK_SLOTS; i++)
   {
      if(g_slots[i].h_bb  != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_bb);
      if(g_slots[i].h_rsi != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_rsi);
      if(g_slots[i].h_adx != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_adx);
   }
}

//+------------------------------------------------------------------+
double PriceDistForIDR(double idr_amount, double lot)
{
   double tick_val  = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   double tick_size = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   if(tick_val <= 0 || tick_size <= 0 || lot <= 0) return 0;
   double val_per_price = (tick_val / tick_size) * lot;
   if(val_per_price <= 0) return 0;
   return idr_amount / val_per_price;
}

//+------------------------------------------------------------------+
void ManageFastExit(const PucukSlot &s)
{
   double point     = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double stops_pts = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL);
   double min_stop  = MathMax(stops_pts, 1.0) * point;

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != s.magic) continue;

      ulong ticket    = PositionGetInteger(POSITION_TICKET);
      double open_px  = PositionGetDouble(POSITION_PRICE_OPEN);
      double cur_sl   = PositionGetDouble(POSITION_SL);
      double cur_tp   = PositionGetDouble(POSITION_TP);
      double vol      = PositionGetDouble(POSITION_VOLUME);
      long type       = PositionGetInteger(POSITION_TYPE);

      double profit_idr = PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP);
      double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
      double target_sl = cur_sl;

      if(InpUseBE && profit_idr >= InpBE_Trigger_IDR)
      {
         double lock_dist = PriceDistForIDR(InpBE_Lock_IDR, vol);
         if(type == POSITION_TYPE_BUY)
         {
            double be_sl = NormalizeDouble(open_px + lock_dist, _Digits);
            if(be_sl <= bid - min_stop && be_sl > target_sl + point) target_sl = be_sl;
         }
         else
         {
            double be_sl = NormalizeDouble(open_px - lock_dist, _Digits);
            if(be_sl >= ask + min_stop && (target_sl == 0 || be_sl < target_sl - point)) target_sl = be_sl;
         }
      }

      if(InpUseDynTrail && profit_idr >= InpBE_Trigger_IDR)
      {
         double trail_dist = MathMax(PriceDistForIDR(InpTrail_Dist_IDR, vol), min_stop);
         if(type == POSITION_TYPE_BUY)
         {
            double tr_sl = NormalizeDouble(bid - trail_dist, _Digits);
            if(tr_sl <= bid - min_stop && tr_sl > target_sl + point) target_sl = tr_sl;
         }
         else
         {
            double tr_sl = NormalizeDouble(ask + trail_dist, _Digits);
            if(tr_sl >= ask + min_stop && (target_sl == 0 || tr_sl < target_sl - point)) target_sl = tr_sl;
         }
      }

      if(MathAbs(target_sl - cur_sl) >= point)
         trade.PositionModify(ticket, target_sl, cur_tp);
   }
}

//+------------------------------------------------------------------+
int CountSlotPos(int magic)
{
   int c = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
      if(PositionGetSymbol(i) == _Symbol && PositionGetInteger(POSITION_MAGIC) == magic) c++;
   return c;
}

int CountAllPos()
{
   int c = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      long m = PositionGetInteger(POSITION_MAGIC);
      if(m == InpM1_Magic || m == InpM5_Magic || m == InpM15_Magic) c++;
   }
   return c;
}

//+------------------------------------------------------------------+
// Intrabar Pucuk Signal: checks live bar[0] extreme + real-time bounce
int CheckIntrabarPucuk(const PucukSlot &s)
{
   double bb_u[], bb_l[], rsi[], adx[];
   double hi[], lo[];
   ArraySetAsSeries(bb_u, true); ArraySetAsSeries(bb_l, true);
   ArraySetAsSeries(rsi, true);  ArraySetAsSeries(adx, true);
   ArraySetAsSeries(hi, true);   ArraySetAsSeries(lo, true);

   if(CopyBuffer(s.h_bb,  1, 0, 2, bb_u) < 2) return 0;
   if(CopyBuffer(s.h_bb,  2, 0, 2, bb_l) < 2) return 0;
   if(CopyBuffer(s.h_rsi, 0, 0, 2, rsi)  < 2) return 0;
   if(InpUseADX_Guard && CopyBuffer(s.h_adx, 0, 0, 2, adx) < 2) return 0;

   if(CopyHigh(_Symbol, s.tf, 0, 3, hi) < 3) return 0;
   if(CopyLow(_Symbol,  s.tf, 0, 3, lo) < 3) return 0;

   if(InpUseADX_Guard && adx[0] > InpMaxADX) return 0;

   double bid   = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double ask   = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);

   double bounce_dist = InpBounce_Pts * point;
   double chase_limit = InpMaxChase_Pts * point;

   // BUY Pucuk Bawah: bar[0] pierced BB Lower or prev Low, RSI oversold, now bouncing up near Low[0]
   double dist_from_lo = bid - lo[0];
   if((lo[0] <= bb_l[0] || lo[0] < lo[1]) &&
      rsi[0] <= InpRSI_Oversold &&
      dist_from_lo >= bounce_dist &&
      dist_from_lo <= chase_limit)
      return 1;

   // SELL Pucuk Atas: bar[0] pierced BB Upper or prev High, RSI overbought, now bouncing down near High[0]
   double dist_from_hi = hi[0] - ask;
   if((hi[0] >= bb_u[0] || hi[0] > hi[1]) &&
      rsi[0] >= InpRSI_Overbought &&
      dist_from_hi >= bounce_dist &&
      dist_from_hi <= chase_limit)
      return -1;

   return 0;
}

//+------------------------------------------------------------------+
void ProcessSlot(PucukSlot &s)
{
   if(!s.enabled) return;

   trade.SetExpertMagicNumber(s.magic);
   ManageFastExit(s);

   if(CountAllPos() >= InpMaxTotalPos) return;
   if(CountSlotPos(s.magic) >= 1) return;

   datetime bar0 = iTime(_Symbol, s.tf, 0);
   if(bar0 == s.last_bar_traded) return; // max 1 entry per candle per TF
   if(InpCooldownSec > 0 && TimeCurrent() - s.last_entry_time < InpCooldownSec) return;

   int sig = CheckIntrabarPucuk(s);
   if(sig == 0) return;

   double point    = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double min_stop = MathMax((double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL), 1.0) * point;
   double sl_dist  = MathMax(PriceDistForIDR(InpSL_IDR, InpLot), min_stop * 2.0);
   double tp_dist  = MathMax(PriceDistForIDR(InpTP_IDR, InpLot), min_stop * 2.0);

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   string comment = "XPK " + s.label;

   if(sig > 0)
   {
      double sl = NormalizeDouble(ask - sl_dist, _Digits);
      double tp = NormalizeDouble(ask + tp_dist, _Digits);
      if(trade.Buy(InpLot, _Symbol, ask, sl, tp, comment))
      {
         s.last_entry_time = TimeCurrent();
         s.last_bar_traded = bar0;
      }
   }
   else
   {
      double sl = NormalizeDouble(bid + sl_dist, _Digits);
      double tp = NormalizeDouble(bid - tp_dist, _Digits);
      if(trade.Sell(InpLot, _Symbol, bid, sl, tp, comment))
      {
         s.last_entry_time = TimeCurrent();
         s.last_bar_traded = bar0;
      }
   }
}

//+------------------------------------------------------------------+
void UpdateDayBalance()
{
   MqlDateTime dt;
   TimeCurrent(dt);
   datetime today = StringToTime(StringFormat("%04d.%02d.%02d", dt.year, dt.mon, dt.day));
   if(g_day_date != today)
   {
      g_day_start_bal = AccountInfoDouble(ACCOUNT_BALANCE);
      g_day_date = today;
   }
}

double DailyPnL_IDR()
{
   UpdateDayBalance();
   return (AccountInfoDouble(ACCOUNT_EQUITY) - g_day_start_bal);
}

void DashRow(string key, string text, int row, int fontSize, color clr)
{
   string name = g_prefix + key;
   ObjectDelete(0, name);
   if(!ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0)) return;
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_ANCHOR, ANCHOR_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, InpDashX + 12);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, InpDashY + 10 + row * 20);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, fontSize);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetString(0, name, OBJPROP_FONT, "Consolas");
   ObjectSetString(0, name, OBJPROP_TEXT, text);
}

void UpdateDashboard()
{
   if(!InpShowDashboard || MQLInfoInteger(MQL_TESTER)) return;
   double pnl = DailyPnL_IDR();

   string bg = g_prefix + "BG";
   ObjectDelete(0, bg);
   if(ObjectCreate(0, bg, OBJ_RECTANGLE_LABEL, 0, 0, 0))
   {
      ObjectSetInteger(0, bg, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, bg, OBJPROP_XDISTANCE, InpDashX);
      ObjectSetInteger(0, bg, OBJPROP_YDISTANCE, InpDashY);
      ObjectSetInteger(0, bg, OBJPROP_XSIZE, 370);
      ObjectSetInteger(0, bg, OBJPROP_YSIZE, 110);
      ObjectSetInteger(0, bg, OBJPROP_BGCOLOR, InpDashBg);
      ObjectSetInteger(0, bg, OBJPROP_COLOR, C'45,65,90');
      ObjectSetInteger(0, bg, OBJPROP_BORDER_TYPE, BORDER_FLAT);
   }

   int r = 0;
   DashRow("R0", "XauPucuk IDR v1.0 (M1/M5/M15)", r++, 10, clrDeepSkyBlue);
   DashRow("R1", StringFormat("Day P/L: %+.0f / Target %.0f IDR", pnl, InpDailyTarget_IDR), r++, 9, pnl >= 0 ? clrLimeGreen : clrTomato);
   DashRow("R2", StringFormat("Pos: %d/%d  TP: %.0fK  SL: %.0fK  Spd: %d", CountAllPos(), InpMaxTotalPos, InpTP_IDR/1000.0, InpSL_IDR/1000.0, (int)SymbolInfoInteger(_Symbol, SYMBOL_SPREAD)), r++, 9, InpDashText);
   ChartRedraw(0);
}

void CleanupDash()
{
   for(int i = ObjectsTotal(0) - 1; i >= 0; i--)
   {
      string name = ObjectName(0, i);
      if(StringFind(name, g_prefix) == 0) ObjectDelete(0, name);
   }
}

//+------------------------------------------------------------------+
void OnTick()
{
   UpdateDashboard();

   double pnl = DailyPnL_IDR();
   if(InpDailyMaxLoss_IDR > 0 && pnl <= -InpDailyMaxLoss_IDR) return;
   if(InpStopAtTarget && InpDailyTarget_IDR > 0 && pnl >= InpDailyTarget_IDR) return;
   if(SymbolInfoInteger(_Symbol, SYMBOL_SPREAD) > InpMaxSpread) return;

   for(int i = 0; i < PUCUK_SLOTS; i++)
      ProcessSlot(g_slots[i]);
}

//+------------------------------------------------------------------+
double OnTester()
{
   double profit = TesterStatistics(STAT_PROFIT);
   double pf     = TesterStatistics(STAT_PROFIT_FACTOR);
   double rf     = TesterStatistics(STAT_RECOVERY_FACTOR);
   double trades = TesterStatistics(STAT_TRADES);
   double dd     = TesterStatistics(STAT_EQUITY_DDREL_PERCENT);
   if(profit <= 0 || trades < 500 || dd <= 0 || dd > 50.0) return 0;
   return pf * MathMax(rf, 0.1) * MathSqrt(MathMin(trades, 10000.0)) / (dd / 10.0);
}
//+------------------------------------------------------------------+
