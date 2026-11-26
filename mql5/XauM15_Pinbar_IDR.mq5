//+------------------------------------------------------------------+
//| XauM15_Pinbar_IDR.mq5 — Data-Driven M15 Pinbar Scalper (IDR)     |
//| Based on 526k M1 bar HFM XAUUSD study: M15 Wick>=55% + Peak Hrs  |
//| Native IDR, 0.01 lot, Leverage 1:1000                            |
//+------------------------------------------------------------------+
#property copyright "xau-quant"
#property version   "1.00"
#property strict

#include <Trade\Trade.mqh>

//--- Input: IDR Account & Risk
input group "=== IDR Account & Exit ==="
input double   InpLot             = 0.01;     // Fixed lot
input double   InpSL_IDR          = 120000.0; // Initial SL in IDR
input double   InpTP_IDR          = 140000.0; // Initial TP in IDR (0=time-stop only)
input int      InpHoldBars        = 3;        // Time-stop exit after N M15 bars (0=off)
input bool     InpUseBE           = true;     // Enable Breakeven
input double   InpBE_Trigger_IDR  = 60000.0;  // BE trigger (IDR)
input double   InpBE_Lock_IDR     = 15000.0;  // BE profit lock (IDR)
input int      InpMaxPos          = 2;        // Max simultaneous positions
input int      InpMagic           = 93015;    // Magic number
input int      InpMaxSpread       = 450;      // Max spread (points)
input int      InpSlippage        = 40;       // Slippage (points)

//--- Input: M15 Pinbar & Session
input group "=== M15 Pinbar & Session Filter ==="
input double   InpMinWickRatio    = 0.55;     // Min wick / range ratio (0.45-0.65)
input double   InpMinRange_ATR    = 1.2;      // Min bar range >= X * ATR(M15,14)
input bool     InpUseEMAFilter    = false;    // Require EMA(21/50) trend alignment
input int      InpSessionMode     = 0;        // 0=All Hours, 1=Peak(03-04 & 15-18 Srv), 2=London+NY(08-18 Srv)
input bool     InpFridayClose     = true;     // Close all Friday evening
input int      InpFridayHour      = 20;       // Friday close hour (server)

//--- Input: Visual
input group "=== Dashboard ==="
input bool     InpShowDashboard   = true;
input int      InpDashX           = 16;
input int      InpDashY           = 26;

CTrade   trade;
int      h_atr = INVALID_HANDLE;
int      h_ema_fast = INVALID_HANDLE;
int      h_ema_slow = INVALID_HANDLE;
datetime g_last_bar = 0;
string   g_prefix = "XMP15_";

//+------------------------------------------------------------------+
int OnInit()
{
   if(!MQLInfoInteger(MQL_TESTER) && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
   {
      Alert("WARNING: DEMO only!");
      return INIT_FAILED;
   }

   trade.SetExpertMagicNumber(InpMagic);
   trade.SetDeviationInPoints(InpSlippage);
   trade.SetTypeFilling(ORDER_FILLING_FOK);

   h_atr      = iATR(_Symbol, PERIOD_M15, 14);
   h_ema_fast = iMA(_Symbol, PERIOD_M15, 21, 0, MODE_EMA, PRICE_CLOSE);
   h_ema_slow = iMA(_Symbol, PERIOD_M15, 50, 0, MODE_EMA, PRICE_CLOSE);

   if(h_atr == INVALID_HANDLE || h_ema_fast == INVALID_HANDLE || h_ema_slow == INVALID_HANDLE)
      return INIT_FAILED;

   return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   for(int i = ObjectsTotal(0) - 1; i >= 0; i--)
   {
      string name = ObjectName(0, i);
      if(StringFind(name, g_prefix) == 0) ObjectDelete(0, name);
   }
   IndicatorRelease(h_atr);
   IndicatorRelease(h_ema_fast);
   IndicatorRelease(h_ema_slow);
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
bool InAllowedSession()
{
   if(InpSessionMode == 0) return true;
   MqlDateTime dt;
   TimeCurrent(dt);
   int h = dt.hour;
   if(InpSessionMode == 1)
      return ((h >= 3 && h <= 4) || (h >= 15 && h <= 18)); // 08-10 WIB & 20-24 WIB
   if(InpSessionMode == 2)
      return (h >= 8 && h <= 18); // London + NY
   return true;
}

//+------------------------------------------------------------------+
int CountMyPos()
{
   int c = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
      if(PositionGetSymbol(i) == _Symbol && PositionGetInteger(POSITION_MAGIC) == InpMagic) c++;
   return c;
}

void CloseAllMyPos()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
      if(PositionGetSymbol(i) == _Symbol && PositionGetInteger(POSITION_MAGIC) == InpMagic)
         trade.PositionClose(PositionGetInteger(POSITION_TICKET));
}

//+------------------------------------------------------------------+
void ManagePositions()
{
   double point     = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double stops_pts = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL);
   double min_stop  = MathMax(stops_pts, 1.0) * point;
   int    psec      = PeriodSeconds(PERIOD_M15);

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;

      ulong ticket    = PositionGetInteger(POSITION_TICKET);
      datetime op_tm  = (datetime)PositionGetInteger(POSITION_TIME);
      double open_px  = PositionGetDouble(POSITION_PRICE_OPEN);
      double cur_sl   = PositionGetDouble(POSITION_SL);
      double cur_tp   = PositionGetDouble(POSITION_TP);
      double vol      = PositionGetDouble(POSITION_VOLUME);
      long type       = PositionGetInteger(POSITION_TYPE);

      if(InpHoldBars > 0 && psec > 0 && (TimeCurrent() - op_tm) >= InpHoldBars * psec)
      {
         trade.PositionClose(ticket);
         continue;
      }

      if(InpUseBE)
      {
         double profit_idr = PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP);
         if(profit_idr >= InpBE_Trigger_IDR)
         {
            double lock_dist = PriceDistForIDR(InpBE_Lock_IDR, vol);
            double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
            double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
            double target_sl = cur_sl;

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

            if(MathAbs(target_sl - cur_sl) >= point)
               trade.PositionModify(ticket, target_sl, cur_tp);
         }
      }
   }
}

//+------------------------------------------------------------------+
void OnTick()
{
   MqlDateTime dt;
   TimeCurrent(dt);
   if(InpFridayClose && dt.day_of_week == 5 && dt.hour >= InpFridayHour)
   {
      CloseAllMyPos();
      return;
   }

   ManagePositions();

   datetime bar0 = iTime(_Symbol, PERIOD_M15, 0);
   if(bar0 == g_last_bar) return;
   g_last_bar = bar0;

   if(!InAllowedSession()) return;
   if(SymbolInfoInteger(_Symbol, SYMBOL_SPREAD) > InpMaxSpread) return;
   if(CountMyPos() >= InpMaxPos) return;

   double atr[], ef[], es[], op[], hi[], lo[], cl[];
   ArraySetAsSeries(atr, true); ArraySetAsSeries(ef, true); ArraySetAsSeries(es, true);
   ArraySetAsSeries(op, true);  ArraySetAsSeries(hi, true); ArraySetAsSeries(lo, true); ArraySetAsSeries(cl, true);

   if(CopyBuffer(h_atr, 0, 1, 2, atr) < 1) return;
   if(CopyBuffer(h_ema_fast, 0, 1, 2, ef) < 1) return;
   if(CopyBuffer(h_ema_slow, 0, 1, 2, es) < 1) return;
   if(CopyOpen(_Symbol,  PERIOD_M15, 1, 2, op) < 1) return;
   if(CopyHigh(_Symbol,  PERIOD_M15, 1, 2, hi) < 1) return;
   if(CopyLow(_Symbol,   PERIOD_M15, 1, 2, lo) < 1) return;
   if(CopyClose(_Symbol, PERIOD_M15, 1, 2, cl) < 1) return;

   double rng = hi[0] - lo[0];
   if(rng <= _Point || atr[0] <= 0) return;
   if(rng < InpMinRange_ATR * atr[0]) return;

   double uw = hi[0] - MathMax(op[0], cl[0]);
   double lw = MathMin(op[0], cl[0]) - lo[0];

   int sig = 0;
   if(lw / rng >= InpMinWickRatio) sig = 1;
   else if(uw / rng >= InpMinWickRatio) sig = -1;

   if(sig == 0) return;
   if(InpUseEMAFilter)
   {
      if(sig > 0 && ef[0] <= es[0]) return;
      if(sig < 0 && ef[0] >= es[0]) return;
   }

   double point    = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double min_stop = MathMax((double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL), 1.0) * point;
   double sl_dist  = (InpSL_IDR > 0) ? MathMax(PriceDistForIDR(InpSL_IDR, InpLot), min_stop * 2.0) : 0;
   double tp_dist  = (InpTP_IDR > 0) ? MathMax(PriceDistForIDR(InpTP_IDR, InpLot), min_stop * 2.0) : 0;

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);

   if(sig > 0)
   {
      double sl = (sl_dist > 0) ? NormalizeDouble(ask - sl_dist, _Digits) : 0;
      double tp = (tp_dist > 0) ? NormalizeDouble(ask + tp_dist, _Digits) : 0;
      trade.Buy(InpLot, _Symbol, ask, sl, tp, "XMP15 BUY");
   }
   else
   {
      double sl = (sl_dist > 0) ? NormalizeDouble(bid + sl_dist, _Digits) : 0;
      double tp = (tp_dist > 0) ? NormalizeDouble(bid - tp_dist, _Digits) : 0;
      trade.Sell(InpLot, _Symbol, bid, sl, tp, "XMP15 SELL");
   }
}

//+------------------------------------------------------------------+
double OnTester()
{
   double profit = TesterStatistics(STAT_PROFIT);
   double pf     = TesterStatistics(STAT_PROFIT_FACTOR);
   double rf     = TesterStatistics(STAT_RECOVERY_FACTOR);
   double trades = TesterStatistics(STAT_TRADES);
   double dd     = TesterStatistics(STAT_EQUITY_DDREL_PERCENT);
   if(profit <= 0 || trades < 100 || dd <= 0 || dd > 45.0) return 0;
   return pf * MathMax(rf, 0.1) * MathSqrt(MathMin(trades, 3000.0)) / (dd / 10.0);
}
//+------------------------------------------------------------------+
