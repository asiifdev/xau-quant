//+------------------------------------------------------------------+
//| XauSniper_Pullback.mq5 — Small-Account Pullback Sniper v1.0      |
//| Strategy: Max-H4 Trend + Pullback to Value Zone + Candle Reversal|
//| Anti-Chasing + Local ATR SL + Hard Max-Loss-$ Cap per Trade      |
//| Runs M5 + M15 engines in a single EA (attach once to XAUUSD)     |
//+------------------------------------------------------------------+
#property copyright "xau-quant"
#property version   "1.00"
#property strict

#include <Trade\Trade.mqh>

//--- Input: Account & Risk Protection (Small-Account Friendly)
input group "=== Small-Account Risk & Protection ==="
input double   InpFixedLot       = 0.01;     // Fixed lot (0 = auto by BalanceStep)
input double   InpBalanceStepUSD = 500.0;    // Auto-lot: +0.01 per X USD balance
input double   InpMaxSL_USD      = 6.0;      // Hard max SL risk per 0.01 lot in USD (0=off)
input int      InpGlobalMaxPos   = 2;        // Max simultaneous positions total
input double   InpMaxDailyLossPct= 15.0;     // Max daily loss % (0=off)
input int      InpMaxSpread      = 450;      // Max spread (points)
input int      InpSlippage       = 40;       // Slippage (points)
input bool     InpFridayClose    = true;     // Close all before weekend
input int      InpFridayHour     = 20;       // Friday close hour (server)

//--- Input: Engines
input group "=== Timeframe Engines ==="
input bool     InpEnableM5       = true;     // Enable M5 Pullback Sniper
input bool     InpEnableM15      = true;     // Enable M15 Pullback Sniper
input int      InpM5_Magic       = 89005;    // M5 Magic number
input int      InpM15_Magic      = 89015;    // M15 Magic number

//--- Input: HTF Trend (Max H4 — No D1 Veto)
input group "=== HTF Trend (Max H4) ==="
input int      InpH4_EMA_Fast    = 21;       // H4 Fast EMA
input int      InpH4_EMA_Slow    = 50;       // H4 Slow EMA
input int      InpH1_EMA_Fast    = 8;        // H1 Fast EMA
input int      InpH1_EMA_Slow    = 21;       // H1 Slow EMA
input int      InpM15_EMA_Fast   = 8;        // M15 Fast EMA
input int      InpM15_EMA_Slow   = 21;       // M15 Slow EMA
input int      InpMinHTF_Agree   = 2;        // Min HTF agreement (of H4/H1/M15, 2 or 3)
input bool     InpRequireH4      = true;     // Require H4 trend not against direction

//--- Input: Pullback & Anti-Chasing Entry
input group "=== Pullback Sniper Entry ==="
input int      InpValueEMA       = 21;       // Pullback Value Zone EMA
input int      InpFastEMA        = 8;        // Trigger Fast EMA
input int      InpBB_Period      = 20;       // Bollinger Bands period
input double   InpBB_Dev         = 2.0;      // Bollinger Bands deviation
input int      InpRSI_Period     = 14;       // RSI period
input double   InpRSI_MaxBuy     = 58.0;     // Anti-chase: max RSI allowed for BUY
input double   InpRSI_MinSell    = 42.0;     // Anti-chase: min RSI allowed for SELL
input int      InpStoch_K        = 14;       // Stoch K
input int      InpStoch_D        = 3;        // Stoch D
input int      InpStoch_Slow     = 3;        // Stoch Slow
input double   InpStoch_BuyDip   = 45.0;     // Stoch must dip <= X (bar 1 or 2) for BUY
input double   InpStoch_SellPeak = 55.0;     // Stoch must peak >= X (bar 1 or 2) for SELL
input double   InpMinWickRatio   = 0.30;     // Min rejection wick ratio (0=any color candle)
input bool     InpUseLimitPullback = false;  // Use limit order at slight pullback
input double   InpLimitOffsetATR = 0.20;     // Limit offset × local ATR
input int      InpLimitExpBars   = 3;        // Limit expiration (bars)

//--- Input: Local ATR SL / TP / Trailing
input group "=== SL / TP / Trade Management ==="
input int      InpATR_Period     = 14;       // Local ATR period
input double   InpSL_ATR_Mult    = 1.2;      // SL × local ATR
input double   InpTP_RR_Mult     = 2.5;      // TP = SL × R:R multiplier
input bool     InpUseBreakeven   = true;     // Enable Breakeven
input double   InpBE_Trigger_RR  = 0.8;      // Move to BE when profit >= X × SL
input double   InpBE_Lock_RR     = 0.10;     // Lock profit = X × SL
input bool     InpUseTrail       = true;     // Enable Trailing Stop
input double   InpTrail_Start_RR = 1.2;      // Start trail when profit >= X × SL
input double   InpTrail_Dist_ATR = 0.8;      // Trail distance × local ATR
input int      InpMinBarsBetween = 2;        // Min bars between entries per TF

//--- Input: Visual
input group "=== Dashboard ==="
input bool     InpShowDashboard  = true;
input color    InpDashBg         = C'18,24,36';
input color    InpDashText       = clrWhiteSmoke;
input int      InpDashX          = 16;
input int      InpDashY          = 26;

//--- Slot structure
struct SniperSlot
{
   string            label;
   ENUM_TIMEFRAMES   tf;
   bool              enabled;
   int               magic;
   int               h_ema_fast;
   int               h_ema_val;
   int               h_bb;
   int               h_rsi;
   int               h_stoch;
   int               h_atr;
   datetime          last_bar_time;
   datetime          last_entry_time;
   datetime          last_debug;
};

#define SNIPER_SLOTS 2
SniperSlot g_slots[SNIPER_SLOTS];

//--- Shared HTF handles (Max H4)
CTrade   trade;
int      h_h4_fast, h_h4_slow;
int      h_h1_fast, h_h1_slow;
int      h_m15_fast, h_m15_slow;

double   g_day_start_balance = 0;
datetime g_day_start_date = 0;
string   g_dash_prefix = "XSP_";

//+------------------------------------------------------------------+
void InitSlot(int idx, string lbl, ENUM_TIMEFRAMES tf, bool en, int magic)
{
   g_slots[idx].label           = lbl;
   g_slots[idx].tf              = tf;
   g_slots[idx].enabled         = en;
   g_slots[idx].magic           = magic;
   g_slots[idx].h_ema_fast      = INVALID_HANDLE;
   g_slots[idx].h_ema_val       = INVALID_HANDLE;
   g_slots[idx].h_bb            = INVALID_HANDLE;
   g_slots[idx].h_rsi           = INVALID_HANDLE;
   g_slots[idx].h_stoch         = INVALID_HANDLE;
   g_slots[idx].h_atr           = INVALID_HANDLE;
   g_slots[idx].last_bar_time   = 0;
   g_slots[idx].last_entry_time = 0;
   g_slots[idx].last_debug      = 0;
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

   h_h4_fast  = iMA(_Symbol, PERIOD_H4,  InpH4_EMA_Fast,  0, MODE_EMA, PRICE_CLOSE);
   h_h4_slow  = iMA(_Symbol, PERIOD_H4,  InpH4_EMA_Slow,  0, MODE_EMA, PRICE_CLOSE);
   h_h1_fast  = iMA(_Symbol, PERIOD_H1,  InpH1_EMA_Fast,  0, MODE_EMA, PRICE_CLOSE);
   h_h1_slow  = iMA(_Symbol, PERIOD_H1,  InpH1_EMA_Slow,  0, MODE_EMA, PRICE_CLOSE);
   h_m15_fast = iMA(_Symbol, PERIOD_M15, InpM15_EMA_Fast, 0, MODE_EMA, PRICE_CLOSE);
   h_m15_slow = iMA(_Symbol, PERIOD_M15, InpM15_EMA_Slow, 0, MODE_EMA, PRICE_CLOSE);

   if(h_h4_fast == INVALID_HANDLE || h_h4_slow == INVALID_HANDLE ||
      h_h1_fast == INVALID_HANDLE || h_h1_slow == INVALID_HANDLE ||
      h_m15_fast == INVALID_HANDLE || h_m15_slow == INVALID_HANDLE)
      return INIT_FAILED;

   InitSlot(0, "M15", PERIOD_M15, InpEnableM15, InpM15_Magic);
   InitSlot(1, "M5",  PERIOD_M5,  InpEnableM5,  InpM5_Magic);

   for(int i = 0; i < SNIPER_SLOTS; i++)
   {
      if(!g_slots[i].enabled) continue;
      ENUM_TIMEFRAMES tf = g_slots[i].tf;
      g_slots[i].h_ema_fast = iMA(_Symbol, tf, InpFastEMA,  0, MODE_EMA, PRICE_CLOSE);
      g_slots[i].h_ema_val  = iMA(_Symbol, tf, InpValueEMA, 0, MODE_EMA, PRICE_CLOSE);
      g_slots[i].h_bb       = iBands(_Symbol, tf, InpBB_Period, 0, InpBB_Dev, PRICE_CLOSE);
      g_slots[i].h_rsi      = iRSI(_Symbol, tf, InpRSI_Period, PRICE_CLOSE);
      g_slots[i].h_stoch    = iStochastic(_Symbol, tf, InpStoch_K, InpStoch_D, InpStoch_Slow, MODE_SMA, STO_LOWHIGH);
      g_slots[i].h_atr      = iATR(_Symbol, tf, InpATR_Period);

      if(g_slots[i].h_ema_fast == INVALID_HANDLE || g_slots[i].h_ema_val == INVALID_HANDLE ||
         g_slots[i].h_bb == INVALID_HANDLE || g_slots[i].h_rsi == INVALID_HANDLE ||
         g_slots[i].h_stoch == INVALID_HANDLE || g_slots[i].h_atr == INVALID_HANDLE)
         return INIT_FAILED;
   }

   return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   CleanupDashboard();
   IndicatorRelease(h_h4_fast);  IndicatorRelease(h_h4_slow);
   IndicatorRelease(h_h1_fast);  IndicatorRelease(h_h1_slow);
   IndicatorRelease(h_m15_fast); IndicatorRelease(h_m15_slow);

   for(int i = 0; i < SNIPER_SLOTS; i++)
   {
      if(g_slots[i].h_ema_fast != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_ema_fast);
      if(g_slots[i].h_ema_val  != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_ema_val);
      if(g_slots[i].h_bb       != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_bb);
      if(g_slots[i].h_rsi      != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_rsi);
      if(g_slots[i].h_stoch    != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_stoch);
      if(g_slots[i].h_atr      != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_atr);
   }
}

//+------------------------------------------------------------------+
int ReadEMATrend(int fast_h, int slow_h)
{
   double f[], s[];
   ArraySetAsSeries(f, true); ArraySetAsSeries(s, true);
   if(CopyBuffer(fast_h, 0, 0, 2, f) < 2) return 0;
   if(CopyBuffer(slow_h, 0, 0, 2, s) < 2) return 0;
   if(f[0] > s[0]) return 1;
   if(f[0] < s[0]) return -1;
   return 0;
}

//+------------------------------------------------------------------+
// Max H4 HTF Trend (No D1 veto)
int GetHTFTrend()
{
   int h4  = ReadEMATrend(h_h4_fast, h_h4_slow);
   int h1  = ReadEMATrend(h_h1_fast, h_h1_slow);
   int m15 = ReadEMATrend(h_m15_fast, h_m15_slow);

   int bull = (h4 > 0 ? 1 : 0) + (h1 > 0 ? 1 : 0) + (m15 > 0 ? 1 : 0);
   int bear = (h4 < 0 ? 1 : 0) + (h1 < 0 ? 1 : 0) + (m15 < 0 ? 1 : 0);

   if(bull >= InpMinHTF_Agree && (!InpRequireH4 || h4 > 0)) return 1;
   if(bear >= InpMinHTF_Agree && (!InpRequireH4 || h4 < 0)) return -1;
   return 0;
}

//+------------------------------------------------------------------+
double GetLocalATR(const SniperSlot &s)
{
   double atr[];
   ArraySetAsSeries(atr, true);
   if(CopyBuffer(s.h_atr, 0, 1, 2, atr) < 1) return 0;
   return atr[0];
}

//+------------------------------------------------------------------+
// Pullback + Anti-Chasing + Rejection Candle Signal
int CheckPullbackSignal(const SniperSlot &s, int htf_dir)
{
   if(htf_dir == 0) return 0;

   double ema_f[], ema_v[], bb_up[], bb_mid[], bb_lo[], rsi[], sk[];
   double op[], hi[], lo[], cl[];

   ArraySetAsSeries(ema_f, true); ArraySetAsSeries(ema_v, true);
   ArraySetAsSeries(bb_up, true); ArraySetAsSeries(bb_mid, true); ArraySetAsSeries(bb_lo, true);
   ArraySetAsSeries(rsi, true);   ArraySetAsSeries(sk, true);
   ArraySetAsSeries(op, true);    ArraySetAsSeries(hi, true);
   ArraySetAsSeries(lo, true);    ArraySetAsSeries(cl, true);

   if(CopyBuffer(s.h_ema_fast, 0, 0, 4, ema_f) < 4) return 0;
   if(CopyBuffer(s.h_ema_val,  0, 0, 4, ema_v) < 4) return 0;
   if(CopyBuffer(s.h_bb, 1, 0, 4, bb_up) < 4)  return 0;
   if(CopyBuffer(s.h_bb, 0, 0, 4, bb_mid) < 4) return 0;
   if(CopyBuffer(s.h_bb, 2, 0, 4, bb_lo) < 4)  return 0;
   if(CopyBuffer(s.h_rsi, 0, 0, 4, rsi) < 4)   return 0;
   if(CopyBuffer(s.h_stoch, 0, 0, 4, sk) < 4)  return 0;

   if(CopyOpen(_Symbol, s.tf, 0, 4, op) < 4)  return 0;
   if(CopyHigh(_Symbol, s.tf, 0, 4, hi) < 4)  return 0;
   if(CopyLow(_Symbol,  s.tf, 0, 4, lo) < 4)  return 0;
   if(CopyClose(_Symbol,s.tf, 0, 4, cl) < 4)  return 0;

   double range1 = hi[1] - lo[1];
   if(range1 <= _Point) return 0;

   if(htf_dir > 0)
   {
      // 1. Anti-chasing: do NOT buy when overbought or above BB upper
      if(rsi[1] > InpRSI_MaxBuy) return 0;
      if(cl[1] >= bb_up[1]) return 0;

      // 2. Pullback to Value Zone: bar[1] or bar[2] touched EMA21 or BB_Mid
      bool touched_value = (lo[1] <= ema_v[1] || lo[2] <= ema_v[2] ||
                            lo[1] <= bb_mid[1] || lo[2] <= bb_mid[2]);
      if(!touched_value) return 0;

      // 3. Stoch dip & turn up
      bool stoch_ok = (sk[1] <= InpStoch_BuyDip || sk[2] <= InpStoch_BuyDip) && (sk[1] > sk[2]);
      if(!stoch_ok) return 0;

      // 4. Bullish rejection / reversal candle on bar[1]
      bool bull_candle = (cl[1] > op[1]);
      double lower_wick = MathMin(op[1], cl[1]) - lo[1];
      bool wick_ok = (lower_wick / range1 >= InpMinWickRatio);
      bool engulf_or_ema = (cl[1] > ema_f[1]) || (cl[1] > hi[2]);
      if(bull_candle && (wick_ok || engulf_or_ema)) return 1;
   }
   else
   {
      // 1. Anti-chasing: do NOT sell when oversold or below BB lower
      if(rsi[1] < InpRSI_MinSell) return 0;
      if(cl[1] <= bb_lo[1]) return 0;

      // 2. Pullback to Value Zone: bar[1] or bar[2] touched EMA21 or BB_Mid
      bool touched_value = (hi[1] >= ema_v[1] || hi[2] >= ema_v[2] ||
                            hi[1] >= bb_mid[1] || hi[2] >= bb_mid[2]);
      if(!touched_value) return 0;

      // 3. Stoch peak & turn down
      bool stoch_ok = (sk[1] >= InpStoch_SellPeak || sk[2] >= InpStoch_SellPeak) && (sk[1] < sk[2]);
      if(!stoch_ok) return 0;

      // 4. Bearish rejection / reversal candle on bar[1]
      bool bear_candle = (cl[1] < op[1]);
      double upper_wick = hi[1] - MathMax(op[1], cl[1]);
      bool wick_ok = (upper_wick / range1 >= InpMinWickRatio);
      bool engulf_or_ema = (cl[1] < ema_f[1]) || (cl[1] < lo[2]);
      if(bear_candle && (wick_ok || engulf_or_ema)) return -1;
   }

   return 0;
}

//+------------------------------------------------------------------+
double BalanceInUSD()
{
   double bal = AccountInfoDouble(ACCOUNT_BALANCE);
   string ccy = AccountInfoString(ACCOUNT_CURRENCY);
   if(ccy == "USD" || ccy == "USC" || ccy == "CENT") return bal;
   if(ccy == "IDR") return bal / 16000.0;
   if(ccy == "EUR") return bal * 1.08;
   if(ccy == "GBP") return bal * 1.27;
   return bal;
}

double CalcLot()
{
   double lot = InpFixedLot;
   if(lot <= 0 && InpBalanceStepUSD > 0)
      lot = MathFloor(BalanceInUSD() / InpBalanceStepUSD) * 0.01;

   double min_lot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double max_lot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   double step    = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);

   lot = MathMax(lot, min_lot);
   lot = MathMin(lot, max_lot);
   lot = MathFloor(lot / step) * step;
   return NormalizeDouble(lot, 2);
}

//+------------------------------------------------------------------+
int CountSlotPositions(int magic)
{
   int c = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
      if(PositionGetSymbol(i) == _Symbol && PositionGetInteger(POSITION_MAGIC) == magic) c++;
   return c;
}

int CountSlotOrders(int magic)
{
   int c = 0;
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong t = OrderGetTicket(i);
      if(t > 0 && OrderGetString(ORDER_SYMBOL) == _Symbol && OrderGetInteger(ORDER_MAGIC) == magic) c++;
   }
   return c;
}

int CountAllSniperPositions()
{
   int c = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      long m = PositionGetInteger(POSITION_MAGIC);
      if(m == InpM5_Magic || m == InpM15_Magic) c++;
   }
   return c;
}

void CloseAllSniperPositions()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      long m = PositionGetInteger(POSITION_MAGIC);
      if(m == InpM5_Magic || m == InpM15_Magic)
         trade.PositionClose(PositionGetInteger(POSITION_TICKET));
   }
}

void UpdateDayBalance()
{
   MqlDateTime dt;
   TimeCurrent(dt);
   datetime today = StringToTime(StringFormat("%04d.%02d.%02d", dt.year, dt.mon, dt.day));
   if(g_day_start_date != today)
   {
      g_day_start_balance = AccountInfoDouble(ACCOUNT_BALANCE);
      g_day_start_date = today;
   }
}

bool DailyLossExceeded()
{
   if(InpMaxDailyLossPct <= 0) return false;
   UpdateDayBalance();
   if(g_day_start_balance <= 0) return false;
   double eq = AccountInfoDouble(ACCOUNT_EQUITY);
   double loss_pct = (g_day_start_balance - eq) / g_day_start_balance * 100.0;
   return (loss_pct >= InpMaxDailyLossPct);
}

//+------------------------------------------------------------------+
void ManageTrailing(const SniperSlot &s, double local_atr)
{
   double point     = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double stops_pts = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL);
   double min_stop  = MathMax(stops_pts, 1.0) * point;
   double trail_dist= MathMax(local_atr * InpTrail_Dist_ATR, min_stop);

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != s.magic) continue;

      ulong ticket    = PositionGetInteger(POSITION_TICKET);
      double open_px  = PositionGetDouble(POSITION_PRICE_OPEN);
      double cur_sl   = PositionGetDouble(POSITION_SL);
      double cur_tp   = PositionGetDouble(POSITION_TP);
      long type       = PositionGetInteger(POSITION_TYPE);

      double sl_dist = MathAbs(open_px - cur_sl);
      if(cur_sl <= 0 || sl_dist <= point) sl_dist = local_atr * InpSL_ATR_Mult;

      double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
      double profit_dist = (type == POSITION_TYPE_BUY) ? (bid - open_px) : (open_px - ask);
      double target_sl = cur_sl;

      // 1. Breakeven
      if(InpUseBreakeven && profit_dist >= sl_dist * InpBE_Trigger_RR)
      {
         double lock = sl_dist * InpBE_Lock_RR;
         if(type == POSITION_TYPE_BUY)
         {
            double be_sl = NormalizeDouble(open_px + lock, _Digits);
            if(be_sl <= bid - min_stop && be_sl > target_sl + point) target_sl = be_sl;
         }
         else
         {
            double be_sl = NormalizeDouble(open_px - lock, _Digits);
            if(be_sl >= ask + min_stop && (target_sl == 0 || be_sl < target_sl - point)) target_sl = be_sl;
         }
      }

      // 2. Trailing Stop
      if(InpUseTrail && profit_dist >= sl_dist * InpTrail_Start_RR)
      {
         if(type == POSITION_TYPE_BUY)
         {
            double new_sl = NormalizeDouble(bid - trail_dist, _Digits);
            if(new_sl <= bid - min_stop && new_sl > target_sl + point) target_sl = new_sl;
         }
         else
         {
            double new_sl = NormalizeDouble(ask + trail_dist, _Digits);
            if(new_sl >= ask + min_stop && (target_sl == 0 || new_sl < target_sl - point)) target_sl = new_sl;
         }
      }

      if(MathAbs(target_sl - cur_sl) >= point)
         trade.PositionModify(ticket, target_sl, cur_tp);
   }
}

//+------------------------------------------------------------------+
void ProcessSlot(SniperSlot &s, int htf_dir)
{
   if(!s.enabled) return;

   double local_atr = GetLocalATR(s);
   if(local_atr <= 0) return;

   trade.SetExpertMagicNumber(s.magic);
   ManageTrailing(s, local_atr);

   // Only evaluate new entries on new bar of this TF
   datetime bar_time = iTime(_Symbol, s.tf, 0);
   if(bar_time == s.last_bar_time) return;
   s.last_bar_time = bar_time;

   if(CountAllSniperPositions() >= InpGlobalMaxPos) return;
   if(CountSlotPositions(s.magic) + CountSlotOrders(s.magic) >= 1) return;

   int psec = PeriodSeconds(s.tf);
   if(InpMinBarsBetween > 0 && psec > 0 && TimeCurrent() - s.last_entry_time < InpMinBarsBetween * psec)
      return;

   int sig = CheckPullbackSignal(s, htf_dir);
   if(sig == 0) return;

   double point    = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double min_stop = MathMax((double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL), 1.0) * point;
   double sl_dist  = MathMax(local_atr * InpSL_ATR_Mult, min_stop * 2.0);

   // Hard USD risk cap per 0.01 lot (e.g., $6 = max ~6.00 price move on XAUUSD)
   if(InpMaxSL_USD > 0)
   {
      double tick_val  = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
      double tick_size = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
      if(tick_val > 0 && tick_size > 0)
      {
         double usd_per_price_001 = (tick_val / tick_size) * 0.01;
         double max_sl_price = InpMaxSL_USD / usd_per_price_001;
         if(sl_dist > max_sl_price) sl_dist = MathMax(max_sl_price, min_stop * 2.0);
      }
   }

   double tp_dist = sl_dist * InpTP_RR_Mult;
   double lot     = CalcLot();
   double ask     = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid     = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   string comment = "XSP " + s.label;

   ENUM_ORDER_TYPE_TIME exp_type = (InpLimitExpBars > 0) ? ORDER_TIME_SPECIFIED : ORDER_TIME_GTC;
   datetime exp_time = (InpLimitExpBars > 0) ? (TimeCurrent() + InpLimitExpBars * psec) : 0;
   double lim_off = MathMax(local_atr * InpLimitOffsetATR, min_stop);

   if(sig > 0)
   {
      if(InpUseLimitPullback)
      {
         double px = NormalizeDouble(ask - lim_off, _Digits);
         double sl = NormalizeDouble(px - sl_dist, _Digits);
         double tp = NormalizeDouble(px + tp_dist, _Digits);
         if(trade.BuyLimit(lot, px, _Symbol, sl, tp, exp_type, exp_time, comment))
            s.last_entry_time = TimeCurrent();
      }
      else
      {
         double sl = NormalizeDouble(ask - sl_dist, _Digits);
         double tp = NormalizeDouble(ask + tp_dist, _Digits);
         if(trade.Buy(lot, _Symbol, ask, sl, tp, comment))
            s.last_entry_time = TimeCurrent();
      }
   }
   else
   {
      if(InpUseLimitPullback)
      {
         double px = NormalizeDouble(bid + lim_off, _Digits);
         double sl = NormalizeDouble(px + sl_dist, _Digits);
         double tp = NormalizeDouble(px - tp_dist, _Digits);
         if(trade.SellLimit(lot, px, _Symbol, sl, tp, exp_type, exp_time, comment))
            s.last_entry_time = TimeCurrent();
      }
      else
      {
         double sl = NormalizeDouble(bid + sl_dist, _Digits);
         double tp = NormalizeDouble(bid - tp_dist, _Digits);
         if(trade.Sell(lot, _Symbol, bid, sl, tp, comment))
            s.last_entry_time = TimeCurrent();
      }
   }
}

//+------------------------------------------------------------------+
void DashRow(string key, string text, int row, int fontSize, color clr)
{
   string name = g_dash_prefix + key;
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

void UpdateDashboard(int htf_dir)
{
   if(!InpShowDashboard || MQLInfoInteger(MQL_TESTER)) return;
   UpdateDayBalance();

   string bg = g_dash_prefix + "BG";
   ObjectDelete(0, bg);
   if(ObjectCreate(0, bg, OBJ_RECTANGLE_LABEL, 0, 0, 0))
   {
      ObjectSetInteger(0, bg, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, bg, OBJPROP_XDISTANCE, InpDashX);
      ObjectSetInteger(0, bg, OBJPROP_YDISTANCE, InpDashY);
      ObjectSetInteger(0, bg, OBJPROP_XSIZE, 360);
      ObjectSetInteger(0, bg, OBJPROP_YSIZE, 145);
      ObjectSetInteger(0, bg, OBJPROP_BGCOLOR, InpDashBg);
      ObjectSetInteger(0, bg, OBJPROP_COLOR, C'45,65,90');
      ObjectSetInteger(0, bg, OBJPROP_BORDER_TYPE, BORDER_FLAT);
   }

   int r = 0;
   DashRow("R0", "XauSniper Pullback v1.0 (Max H4)", r++, 10, clrDeepSkyBlue);
   DashRow("R1", StringFormat("Bal %.2f  Eq %.2f %s", AccountInfoDouble(ACCOUNT_BALANCE), AccountInfoDouble(ACCOUNT_EQUITY), AccountInfoString(ACCOUNT_CURRENCY)), r++, 9, InpDashText);
   string htf_s = htf_dir > 0 ? "BULL" : (htf_dir < 0 ? "BEAR" : "FLAT");
   DashRow("R2", StringFormat("HTF(H4/H1/M15): %s   Pos: %d/%d", htf_s, CountAllSniperPositions(), InpGlobalMaxPos), r++, 9, htf_dir != 0 ? clrLimeGreen : clrSilver);
   DashRow("R3", StringFormat("M15: %s (Pos %d) | M5: %s (Pos %d)", InpEnableM15 ? "ON" : "OFF", CountSlotPositions(InpM15_Magic), InpEnableM5 ? "ON" : "OFF", CountSlotPositions(InpM5_Magic)), r++, 9, InpDashText);
   DashRow("R4", StringFormat("Spd: %d/%d  MaxSL: $%.1f", (int)SymbolInfoInteger(_Symbol, SYMBOL_SPREAD), InpMaxSpread, InpMaxSL_USD), r++, 9, clrSilver);
   ChartRedraw(0);
}

void CleanupDashboard()
{
   int total = ObjectsTotal(0);
   for(int i = total - 1; i >= 0; i--)
   {
      string name = ObjectName(0, i);
      if(StringFind(name, g_dash_prefix) == 0) ObjectDelete(0, name);
   }
}

//+------------------------------------------------------------------+
void OnTick()
{
   int htf_dir = GetHTFTrend();
   UpdateDashboard(htf_dir);

   MqlDateTime dt;
   TimeCurrent(dt);
   if(InpFridayClose && dt.day_of_week == 5 && dt.hour >= InpFridayHour)
   {
      CloseAllSniperPositions();
      return;
   }

   if(DailyLossExceeded()) return;
   if(SymbolInfoInteger(_Symbol, SYMBOL_SPREAD) > InpMaxSpread) return;

   for(int i = 0; i < SNIPER_SLOTS; i++)
      ProcessSlot(g_slots[i], htf_dir);
}

//+------------------------------------------------------------------+
double OnTester()
{
   double profit = TesterStatistics(STAT_PROFIT);
   double pf     = TesterStatistics(STAT_PROFIT_FACTOR);
   double rf     = TesterStatistics(STAT_RECOVERY_FACTOR);
   double trades = TesterStatistics(STAT_TRADES);
   double dd     = TesterStatistics(STAT_EQUITY_DDREL_PERCENT);
   if(profit <= 0 || trades < 30 || dd <= 0 || dd > 45.0) return 0;
   return pf * MathMax(rf, 0.1) * MathSqrt(MathMin(trades, 3000.0)) / (dd / 10.0);
}
//+------------------------------------------------------------------+
