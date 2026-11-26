//+------------------------------------------------------------------+
//| XauM_H1.mq5 — MTF Momentum Scalper v10 (H1 Preset)             |
//| H1 optimized: PF 5.96, DD 1.68%, 31 trades/18mo, score 197.23  |
//| D1(50/200) veto, H4(21/50), H1(8/21), M15(8/21), ATR(H1)      |
//+------------------------------------------------------------------+
#property copyright "xau-quant"
#property version   "10.60"
#property strict

#include <Trade\Trade.mqh>

//--- Input: Strategy parameters (H1 optimized defaults)
input int      InpMagic          = 88060;    // Magic number
input double   InpGlobalMaxLoss  = 10.0;     // Global daily loss % all magics (0=off)
input int      InpGlobalMaxPos   = 6;        // Max total positions all XM magics (0=off)
input int      InpMagicBase      = 88000;    // Base magic for sibling detection
input int      InpMaxSpread      = 500;      // Max spread (points)
input int      InpSlippage       = 50;       // Slippage (points)
input bool     InpOnlyBuy        = false;    // Only buy
input bool     InpOnlySell       = false;    // Only sell
input bool     InpCloseOnFlip    = true;     // Close on direction flip
input bool     InpFridayClose    = true;     // Close before weekend
input int      InpFridayHour     = 20;       // Friday close hour

//--- Input: Indicator toggles
input bool     InpUseRSI         = true;     // Use RSI
input bool     InpUseStoch       = true;     // Use Stochastic
input bool     InpUseCCI         = true;     // Use CCI
input bool     InpUseBB          = true;     // Use Bollinger Bands

//--- Input: Indicator levels
input int      InpRSI_Buy        = 65;       // RSI buy threshold
input int      InpRSI_Sell       = 40;       // RSI sell threshold
input int      InpStoch_Buy      = 40;       // Stoch buy threshold
input int      InpStoch_Sell     = 50;       // Stoch sell threshold
input int      InpCCI_Buy        = 0;        // CCI buy threshold
input int      InpCCI_Sell       = 0;        // CCI sell threshold

//--- Input: Signal requirements
input int      InpMinHTF         = 3;        // Min HTF agreements (H4+H1+M15)
input int      InpMinEntry       = 4;        // Min entry signals required

//--- Input: SL/TP (ATR multiples)
input double   InpSL_ATR_Mult    = 1.0;      // SL × ATR
input double   InpTP_ATR_Mult    = 2.5;      // TP × ATR

//--- Input: Trailing (ATR multiples)
input double   InpTrail_ATR_Mult = 0.9;      // Trail start × ATR
input double   InpTrailDist_ATR  = 0.6;      // Trail distance × ATR

//--- Input: Breakeven
input double   InpBE_ATR_Mult    = 0.2;      // BE trigger × ATR
input double   InpBE_Lock_ATR    = 0.05;     // BE lock × ATR

//--- Input: Order Execution (Limit vs Market)
input bool     InpUseLimitOrder     = true;     // Use limit orders (false=market)
input double   InpLimitOffset_ATR   = 0.10;     // Limit pullback offset (X * ATR)
input int      InpLimitExpBars      = 3;        // Limit expiration (bars, 0=GTC)

//--- Input: Dynamic Trade Management (Trail / BE / Dynamic TP)
input bool     InpUseTrail          = true;     // Enable trailing stop
input bool     InpBreakeven         = false;    // Enable dynamic breakeven
input bool     InpSteppedTrail      = true;     // Enable stepped profit tightening
input bool     InpSignalTrail       = true;     // Enable signal-aware trail & flip exit
input bool     InpDynamicTP         = false;    // Enable dynamic TP extension
input double   InpTP_ExtTrigger_ATR = 0.5;      // Extend TP when remaining <= X * ATR
input double   InpTP_ExtStep_ATR    = 1.0;      // Extend TP step (X * ATR)
input double   InpTP_MaxExt_Mult    = 2.0;      // Max TP cap (X * initial TP distance)
input double   InpPartialClose_ATR  = 0.0;      // Partial close trigger (X * ATR, 0=off)
input double   InpPartialPct        = 50.0;     // Partial close %

//--- Input: Risk
input int      InpRiskPreset     = 7;        // Risk preset (1-7: $150-$2500 per 0.01)
input double   InpMaxDailyLoss   = 6.0;      // Max daily loss %
input int      InpMaxOrders      = 1;        // Max simultaneous orders
input int      InpMinBarsBetween = 3;        // Min bars between entries

//--- Input: Dashboard & Visual
input bool     InpShowDashboard  = true;
input bool     InpShowTradeLevels = true;
input color    InpDashBg         = C'19,28,42';
input color    InpDashText       = clrWhiteSmoke;
input int      InpDashX          = 16;
input int      InpDashY          = 26;

//--- Internal constants
int      InpBeginHour    = 0;
int      InpBeginMinute  = 0;
int      InpEndHour      = 23;
int      InpEndMinute    = 59;
int      InpD1_EMA_Fast  = 50;
int      InpD1_EMA_Slow  = 200;
int      InpH4_EMA_Fast  = 21;
int      InpH4_EMA_Slow  = 50;
int      InpH1_EMA_Fast  = 8;
int      InpH1_EMA_Slow  = 21;
int      InpH1_RSI       = 14;
int      InpH1_RSI_Bull  = 50;
int      InpH1_RSI_Bear  = 50;
int      InpM15_EMA_Fast = 8;
int      InpM15_EMA_Slow = 21;
int      InpRSI_Period   = 14;
int      InpStoch_K      = 14;
int      InpStoch_D      = 3;
int      InpStoch_Slow   = 3;
int      InpCCI_Period   = 14;
int      InpBB_Period    = 20;
double   InpBB_Dev       = 2.0;
int      InpATR_Period   = 14;
double   InpLot          = 0.0;
double   InpPercent      = 0.01;
double   InpBalanceStep  = 300.0;
bool     InpRecovery     = false;
double   InpMultiplier   = 2.0;
int      InpMaxLevel     = 4;
bool     InpSessionFilter  = false;
bool     InpAsianRange     = true;
int      InpAsianStartUTC  = 0;
int      InpAsianEndUTC    = 6;
int      InpBrokerUTCOff   = 2;
bool     InpSweepFilter    = true;
int      InpSweepLookback  = 12;
int      InpSwingStrength  = 3;
bool     InpChoppyFilter   = true;
double   InpMinEfficiency  = 0.15;
int      InpEffLookback    = 12;
bool     InpNewsFilter     = true;
int      InpNewsBefore     = 30;
int      InpNewsAfter      = 30;
bool     InpNewsHigh       = true;
bool     InpNewsMedium     = false;
bool     InpShowAsianLines = false;
color    InpAsianHighClr   = clrDarkOrange;
color    InpAsianLowClr    = clrDeepSkyBlue;

//--- Globals
CTrade         trade;

int            h_d1_ema_fast, h_d1_ema_slow;
int            h_h4_ema_fast, h_h4_ema_slow;
int            h_h1_ema_fast, h_h1_ema_slow, h_h1_rsi;
int            h_m15_ema_fast, h_m15_ema_slow;
int            h_rsi, h_stoch, h_bb, h_cci;
int            h_atr;

int            g_recovery_level = 0;
datetime       g_last_entry_time = 0;
double         g_day_start_balance = 0;
datetime       g_day_start_date = 0;

double         g_asian_high = 0;
double         g_asian_low = 0;
bool           g_asian_valid = false;
int            g_asian_day = 0;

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
   trade.SetExpertMagicNumber(InpMagic);

   h_d1_ema_fast  = iMA(_Symbol, PERIOD_D1,  InpD1_EMA_Fast,  0, MODE_EMA, PRICE_CLOSE);
   h_d1_ema_slow  = iMA(_Symbol, PERIOD_D1,  InpD1_EMA_Slow,  0, MODE_EMA, PRICE_CLOSE);
   h_h4_ema_fast  = iMA(_Symbol, PERIOD_H4,  InpH4_EMA_Fast,  0, MODE_EMA, PRICE_CLOSE);
   h_h4_ema_slow  = iMA(_Symbol, PERIOD_H4,  InpH4_EMA_Slow,  0, MODE_EMA, PRICE_CLOSE);
   h_h1_ema_fast  = iMA(_Symbol, PERIOD_H1,  InpH1_EMA_Fast,  0, MODE_EMA, PRICE_CLOSE);
   h_h1_ema_slow  = iMA(_Symbol, PERIOD_H1,  InpH1_EMA_Slow,  0, MODE_EMA, PRICE_CLOSE);
   h_h1_rsi       = iRSI(_Symbol, PERIOD_H1, InpH1_RSI, PRICE_CLOSE);
   h_m15_ema_fast = iMA(_Symbol, PERIOD_M15, InpM15_EMA_Fast, 0, MODE_EMA, PRICE_CLOSE);
   h_m15_ema_slow = iMA(_Symbol, PERIOD_M15, InpM15_EMA_Slow, 0, MODE_EMA, PRICE_CLOSE);
   h_atr          = iATR(_Symbol, PERIOD_H1, InpATR_Period);

   if(h_d1_ema_fast == INVALID_HANDLE || h_d1_ema_slow == INVALID_HANDLE ||
      h_h4_ema_fast == INVALID_HANDLE || h_h4_ema_slow == INVALID_HANDLE ||
      h_h1_ema_fast == INVALID_HANDLE || h_h1_ema_slow == INVALID_HANDLE ||
      h_h1_rsi == INVALID_HANDLE ||
      h_m15_ema_fast == INVALID_HANDLE || h_m15_ema_slow == INVALID_HANDLE ||
      h_atr == INVALID_HANDLE)
      return INIT_FAILED;

   h_rsi   = iRSI(_Symbol, PERIOD_H1, InpRSI_Period, PRICE_CLOSE);
   h_stoch = iStochastic(_Symbol, PERIOD_H1, InpStoch_K, InpStoch_D, InpStoch_Slow, MODE_SMA, STO_LOWHIGH);
   h_bb    = iBands(_Symbol, PERIOD_H1, InpBB_Period, 0, InpBB_Dev, PRICE_CLOSE);
   h_cci   = iCCI(_Symbol, PERIOD_H1, InpCCI_Period, PRICE_TYPICAL);

   if(h_rsi == INVALID_HANDLE || h_stoch == INVALID_HANDLE ||
      h_bb == INVALID_HANDLE || h_cci == INVALID_HANDLE)
      return INIT_FAILED;

   return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   CleanupDashboard();
   IndicatorRelease(h_d1_ema_fast);  IndicatorRelease(h_d1_ema_slow);
   IndicatorRelease(h_h4_ema_fast);  IndicatorRelease(h_h4_ema_slow);
   IndicatorRelease(h_h1_ema_fast);  IndicatorRelease(h_h1_ema_slow);
   IndicatorRelease(h_h1_rsi);
   IndicatorRelease(h_m15_ema_fast); IndicatorRelease(h_m15_ema_slow);
   IndicatorRelease(h_atr);
   IndicatorRelease(h_rsi);
   IndicatorRelease(h_stoch);
   IndicatorRelease(h_bb);
   IndicatorRelease(h_cci);
}

//+------------------------------------------------------------------+
double GetATRValue()
{
   double atr[];
   ArraySetAsSeries(atr, true);
   if(CopyBuffer(h_atr, 0, 0, 2, atr) < 2) return 0;
   return atr[0];
}

//+------------------------------------------------------------------+
bool IsNewsTime()
{
   if(!InpNewsFilter) return false;

   datetime now = TimeCurrent();
   datetime from_time = now - InpNewsBefore * 60;
   datetime to_time   = now + InpNewsAfter * 60;

   MqlCalendarValue values[];
   int count = CalendarValueHistory(values, from_time, to_time);
   if(count <= 0) return false;

   for(int i = 0; i < count; i++)
   {
      MqlCalendarEvent event;
      if(!CalendarEventById(values[i].event_id, event)) continue;
      if(event.time_mode != CALENDAR_TIMEMODE_DATETIME) continue;

      MqlCalendarCountry country;
      if(!CalendarCountryById(event.country_id, country)) continue;

      if(country.currency != "USD" && country.currency != "EUR" &&
         country.currency != "GBP" && country.currency != "CNY")
         continue;

      if(InpNewsHigh && event.importance == CALENDAR_IMPORTANCE_HIGH)
         return true;
      if(InpNewsMedium && event.importance == CALENDAR_IMPORTANCE_MODERATE)
         return true;
   }
   return false;
}

//+------------------------------------------------------------------+
int ReadEMATrend(int fast_handle, int slow_handle)
{
   double fast[], slow[];
   ArraySetAsSeries(fast, true);
   ArraySetAsSeries(slow, true);
   if(CopyBuffer(fast_handle, 0, 0, 2, fast) < 2) return 0;
   if(CopyBuffer(slow_handle, 0, 0, 2, slow) < 2) return 0;
   if(fast[0] > slow[0]) return 1;
   if(fast[0] < slow[0]) return -1;
   return 0;
}

//+------------------------------------------------------------------+
int GetMTFDirection()
{
   int d1_trend = ReadEMATrend(h_d1_ema_fast, h_d1_ema_slow);
   if(d1_trend == 0) return 0;

   int agree_count = 0;

   int h4_trend = ReadEMATrend(h_h4_ema_fast, h_h4_ema_slow);
   if(h4_trend == d1_trend) agree_count++;

   int h1_trend = ReadEMATrend(h_h1_ema_fast, h_h1_ema_slow);
   double h1_rsi[];
   ArraySetAsSeries(h1_rsi, true);
   if(CopyBuffer(h_h1_rsi, 0, 0, 2, h1_rsi) >= 2)
   {
      if(h1_trend == 0)
      {
         if(h1_rsi[0] > InpH1_RSI_Bull) h1_trend = 1;
         if(h1_rsi[0] < InpH1_RSI_Bear) h1_trend = -1;
      }
   }
   if(h1_trend == d1_trend) agree_count++;

   int m15_trend = ReadEMATrend(h_m15_ema_fast, h_m15_ema_slow);
   if(m15_trend == d1_trend) agree_count++;

   if(agree_count >= InpMinHTF) return d1_trend;
   return 0;
}

//+------------------------------------------------------------------+
int CountEntrySignals(int direction)
{
   double rsi[], stoch_k[], stoch_d[];
   double bb_upper[], bb_lower[], bb_mid[], cci[];

   ArraySetAsSeries(rsi, true);
   ArraySetAsSeries(stoch_k, true); ArraySetAsSeries(stoch_d, true);
   ArraySetAsSeries(bb_upper, true); ArraySetAsSeries(bb_lower, true);
   ArraySetAsSeries(bb_mid, true);
   ArraySetAsSeries(cci, true);

   if(InpUseRSI && CopyBuffer(h_rsi, 0, 0, 3, rsi) < 3) return 0;
   if(InpUseStoch && CopyBuffer(h_stoch, 0, 0, 3, stoch_k) < 3) return 0;
   if(InpUseStoch && CopyBuffer(h_stoch, 1, 0, 3, stoch_d) < 3) return 0;
   if(InpUseBB && CopyBuffer(h_bb, 1, 0, 3, bb_upper) < 3) return 0;
   if(InpUseBB && CopyBuffer(h_bb, 2, 0, 3, bb_lower) < 3) return 0;
   if(InpUseBB && CopyBuffer(h_bb, 0, 0, 3, bb_mid) < 3) return 0;
   if(InpUseCCI && CopyBuffer(h_cci, 0, 0, 3, cci) < 3) return 0;

   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   int confirm = 0;

   if(direction > 0)
   {
      if(InpUseRSI && rsi[1] > InpRSI_Buy) confirm++;
      if(InpUseStoch && stoch_k[1] > InpStoch_Buy) confirm++;
      if(InpUseCCI && cci[1] > InpCCI_Buy) confirm++;
      if(InpUseBB && bid > bb_mid[1]) confirm++;
   }
   else
   {
      if(InpUseRSI && rsi[1] < InpRSI_Sell) confirm++;
      if(InpUseStoch && stoch_k[1] < InpStoch_Sell) confirm++;
      if(InpUseCCI && cci[1] < InpCCI_Sell) confirm++;
      if(InpUseBB && bid < bb_mid[1]) confirm++;
   }

   return confirm;
}

int CountEnabledIndicators()
{
   int n = 0;
   if(InpUseRSI) n++;
   if(InpUseStoch) n++;
   if(InpUseCCI) n++;
   if(InpUseBB) n++;
   return n;
}

//+------------------------------------------------------------------+
double BalanceInUSD()
{
   double balance = AccountInfoDouble(ACCOUNT_BALANCE);
   string currency = AccountInfoString(ACCOUNT_CURRENCY);
   if(currency == "USD" || currency == "USC" || currency == "CENT") return balance;
   if(currency == "EUC") return balance * 1.08;

   string pair = "USD" + currency;
   double rate = 0;
   if(SymbolInfoDouble(pair, SYMBOL_BID, rate) && rate > 0)
      return balance / rate;

   pair = currency + "USD";
   if(SymbolInfoDouble(pair, SYMBOL_BID, rate) && rate > 0)
      return balance * rate;

   if(currency == "IDR") return balance / 16000.0;
   if(currency == "JPY") return balance / 150.0;
   if(currency == "EUR") return balance * 1.08;
   if(currency == "GBP") return balance * 1.27;

   return balance;
}

//+------------------------------------------------------------------+
double CalcLot()
{
   double balance_usd = BalanceInUSD();
   double lot = InpLot;

   if(lot <= 0)
   {
      double step_balance = InpBalanceStep;
      if(InpRiskPreset >= 1 && InpRiskPreset <= 7)
      {
         double presets[] = {0, 150, 300, 500, 750, 1000, 2000, 2500};
         step_balance = presets[InpRiskPreset];
      }
      if(step_balance > 0)
         lot = MathFloor(balance_usd / step_balance) * InpPercent;
      if(lot < InpPercent) lot = InpPercent;
   }

   if(InpRecovery && g_recovery_level > 0)
   {
      for(int i = 0; i < g_recovery_level; i++)
         lot *= InpMultiplier;
   }

   double min_lot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double max_lot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   double vol_step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);

   lot = MathMax(lot, min_lot);
   lot = MathMin(lot, max_lot);
   lot = MathFloor(lot / vol_step) * vol_step;

   double margin_needed;
   if(OrderCalcMargin(ORDER_TYPE_BUY, _Symbol, lot, SymbolInfoDouble(_Symbol, SYMBOL_ASK), margin_needed))
   {
      double free = AccountInfoDouble(ACCOUNT_MARGIN_FREE);
      if(margin_needed > free * 0.8)
      {
         lot = min_lot;
         g_recovery_level = 0;
      }
   }
   return NormalizeDouble(lot, 2);
}

//+------------------------------------------------------------------+
bool InTradingSession()
{
   MqlDateTime dt;
   TimeCurrent(dt);

   int cur = dt.hour * 60 + dt.min;
   int beg = InpBeginHour * 60 + InpBeginMinute;
   int end = InpEndHour * 60 + InpEndMinute;

   if(InpFridayClose && dt.day_of_week == 5 && dt.hour >= InpFridayHour)
      return false;

   if(beg <= end)
      return (cur >= beg && cur <= end);
   else
      return (cur >= beg || cur <= end);
}

//+------------------------------------------------------------------+
datetime BrokerToUTC(datetime server_time)
{
   return server_time - InpBrokerUTCOff * 3600;
}

int GetSessionMask()
{
   datetime utc = BrokerToUTC(TimeCurrent());
   MqlDateTime dt;
   TimeToStruct(utc, dt);
   if(dt.day_of_week == 0 || dt.day_of_week == 6) return 0;
   int mins = dt.hour * 60 + dt.min;
   int mask = 0;
   if(mins >= InpAsianStartUTC * 60 && mins < InpAsianEndUTC * 60) mask |= 1;
   if(mins >= 7 * 60 && mins < 16 * 60) mask |= 2;
   if(mins >= 12 * 60 && mins < 21 * 60) mask |= 4;
   return mask;
}

bool IsGoodSession()
{
   if(!InpSessionFilter) return true;
   int mask = GetSessionMask();
   return (mask & 6) != 0;
}

int SessionQuality()
{
   int mask = GetSessionMask();
   if((mask & 2) != 0 && (mask & 4) != 0) return 3;
   if((mask & 4) != 0) return 2;
   if((mask & 2) != 0) return 2;
   if((mask & 1) != 0) return 1;
   return 0;
}

void UpdateAsianRange()
{
   if(!InpAsianRange) return;
   datetime utc = BrokerToUTC(TimeCurrent());
   MqlDateTime dt;
   TimeToStruct(utc, dt);
   int today = dt.year * 1000 + dt.day_of_year;
   int hour = dt.hour;

   if(today == g_asian_day && g_asian_valid) return;
   if(hour < InpAsianEndUTC) { g_asian_valid = false; return; }

   double highs[], lows[];
   datetime times[];
   int bars = Bars(_Symbol, PERIOD_M15);
   int copy = MathMin(bars, 200);
   if(CopyHigh(_Symbol, PERIOD_M15, 0, copy, highs) < copy) return;
   if(CopyLow(_Symbol, PERIOD_M15, 0, copy, lows) < copy) return;
   if(CopyTime(_Symbol, PERIOD_M15, 0, copy, times) < copy) return;
   ArraySetAsSeries(highs, true);
   ArraySetAsSeries(lows, true);
   ArraySetAsSeries(times, true);

   double hi = -DBL_MAX, lo = DBL_MAX;
   int count = 0;
   for(int i = 0; i < copy; i++)
   {
      datetime bar_utc = times[i] - InpBrokerUTCOff * 3600;
      MqlDateTime bdt;
      TimeToStruct(bar_utc, bdt);
      int bday = bdt.year * 1000 + bdt.day_of_year;
      if(bday != today) continue;
      if(bdt.hour >= InpAsianStartUTC && bdt.hour < InpAsianEndUTC)
      {
         hi = MathMax(hi, highs[i]);
         lo = MathMin(lo, lows[i]);
         count++;
      }
   }
   if(count >= 2 && hi > lo)
   {
      g_asian_high = hi;
      g_asian_low = lo;
      g_asian_valid = true;
      g_asian_day = today;
   }
}

bool PriceNearAsianLevel(int direction)
{
   if(!InpAsianRange || !g_asian_valid) return false;
   double atr = GetATRValue();
   if(atr <= 0) return false;
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double threshold = atr * 0.3;

   if(direction > 0 && MathAbs(bid - g_asian_low) < threshold) return true;
   if(direction < 0 && MathAbs(bid - g_asian_high) < threshold) return true;
   return false;
}

bool DetectRecentSweep(int direction)
{
   if(!InpSweepFilter) return true;

   double highs[], lows[], opens[], closes[];
   int bars = InpSweepLookback + InpSwingStrength * 2 + 10;
   int actual = MathMin(Bars(_Symbol, PERIOD_H1), bars);
   if(CopyHigh(_Symbol, PERIOD_H1, 1, actual, highs) < actual) return true;
   if(CopyLow(_Symbol, PERIOD_H1, 1, actual, lows) < actual) return true;
   if(CopyOpen(_Symbol, PERIOD_H1, 1, actual, opens) < actual) return true;
   if(CopyClose(_Symbol, PERIOD_H1, 1, actual, closes) < actual) return true;
   ArraySetAsSeries(highs, true);
   ArraySetAsSeries(lows, true);
   ArraySetAsSeries(opens, true);
   ArraySetAsSeries(closes, true);

   for(int i = 0; i < InpSweepLookback && i < actual - InpSwingStrength * 2 - 2; i++)
   {
      if(direction > 0)
      {
         int pivot_idx = -1;
         for(int j = i + InpSwingStrength + 1; j < actual - InpSwingStrength; j++)
         {
            bool is_pivot = true;
            for(int n = 1; n <= InpSwingStrength; n++)
            {
               if(lows[j] >= lows[j-n] || lows[j] > lows[j+n]) { is_pivot = false; break; }
            }
            if(is_pivot) { pivot_idx = j; break; }
         }
         if(pivot_idx < 0) continue;
         if(lows[i] < lows[pivot_idx] && closes[i] > lows[pivot_idx])
         {
            double wick = MathMin(opens[i], closes[i]) - lows[i];
            double range = highs[i] - lows[i];
            if(range > 0 && wick / range >= 0.20) return true;
         }
      }
      else
      {
         int pivot_idx = -1;
         for(int j = i + InpSwingStrength + 1; j < actual - InpSwingStrength; j++)
         {
            bool is_pivot = true;
            for(int n = 1; n <= InpSwingStrength; n++)
            {
               if(highs[j] <= highs[j-n] || highs[j] < highs[j+n]) { is_pivot = false; break; }
            }
            if(is_pivot) { pivot_idx = j; break; }
         }
         if(pivot_idx < 0) continue;
         if(highs[i] > highs[pivot_idx] && closes[i] < highs[pivot_idx])
         {
            double wick = highs[i] - MathMax(opens[i], closes[i]);
            double range = highs[i] - lows[i];
            if(range > 0 && wick / range >= 0.20) return true;
         }
      }
   }
   return false;
}

double EfficiencyRatio()
{
   if(!InpChoppyFilter) return 1.0;
   double closes[];
   int need = InpEffLookback + 2;
   if(CopyClose(_Symbol, PERIOD_H1, 1, need, closes) < need) return 1.0;
   ArraySetAsSeries(closes, true);

   double traveled = 0;
   for(int i = 0; i < InpEffLookback; i++)
      traveled += MathAbs(closes[i] - closes[i+1]);

   if(traveled < _Point * 0.01) return 0;
   return MathAbs(closes[0] - closes[InpEffLookback]) / traveled;
}

//+------------------------------------------------------------------+
ulong g_partial_done_tickets[];

bool IsPartialDone(ulong ticket)
{
   for(int i = 0; i < ArraySize(g_partial_done_tickets); i++)
      if(g_partial_done_tickets[i] == ticket) return true;
   return false;
}

void MarkPartialDone(ulong ticket)
{
   int n = ArraySize(g_partial_done_tickets);
   if(n > 200)
   {
      for(int i = 0; i < n - 1; i++)
         g_partial_done_tickets[i] = g_partial_done_tickets[i + 1];
      g_partial_done_tickets[n - 1] = ticket;
      return;
   }
   ArrayResize(g_partial_done_tickets, n + 1);
   g_partial_done_tickets[n] = ticket;
}

bool IsPriceFrozen(double price_ref, double level, double freeze_dist)
{
   if(freeze_dist <= 0 || level <= 0) return false;
   return (MathAbs(price_ref - level) <= freeze_dist);
}

void ManageTrailing()
{
   // Fast early-exit: skip all indicator/ATR calls when no position is open for this EA
   bool has_my_pos = false;
   for(int k = PositionsTotal() - 1; k >= 0; k--)
   {
      if(PositionGetSymbol(k) == _Symbol && PositionGetInteger(POSITION_MAGIC) == InpMagic)
      {
         has_my_pos = true;
         break;
      }
   }
   if(!has_my_pos) return;

   double atr_val = GetATRValue();
   if(atr_val <= 0) return;

   double point       = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double stops_pts   = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL);
   double freeze_pts  = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_FREEZE_LEVEL);
   double min_stop    = MathMax(stops_pts, 1.0) * point;
   double freeze_dist = freeze_pts * point;

   double trail_start     = atr_val * InpTrail_ATR_Mult;
   double trail_dist      = atr_val * InpTrailDist_ATR;
   double be_trigger      = atr_val * InpBE_ATR_Mult;
   double be_lock         = atr_val * InpBE_Lock_ATR;
   double partial_trigger = atr_val * InpPartialClose_ATR;

   // Cache MTF direction & entry strength once per M1 bar to keep Strategy Tester fast
   static datetime s_last_mtf_bar = 0;
   static int s_cached_mtf_dir = 0;
   static int s_cached_entry_str = 0;
   if(InpSignalTrail || InpDynamicTP)
   {
      datetime cur_m1 = iTime(_Symbol, PERIOD_M1, 0);
      if(cur_m1 != s_last_mtf_bar)
      {
         s_last_mtf_bar = cur_m1;
         s_cached_mtf_dir = GetMTFDirection();
         s_cached_entry_str = (s_cached_mtf_dir != 0) ? CountEntrySignals(s_cached_mtf_dir) : 0;
      }
   }
   int mtf_dir = s_cached_mtf_dir;
   int entry_str = s_cached_entry_str;

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;

      ulong ticket      = PositionGetInteger(POSITION_TICKET);
      double open_price = PositionGetDouble(POSITION_PRICE_OPEN);
      double cur_sl     = PositionGetDouble(POSITION_SL);
      double cur_tp     = PositionGetDouble(POSITION_TP);
      double volume     = PositionGetDouble(POSITION_VOLUME);
      long type         = PositionGetInteger(POSITION_TYPE);

      double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
      double price_now = (type == POSITION_TYPE_BUY) ? bid : ask;
      double profit    = (type == POSITION_TYPE_BUY) ? (bid - open_price) : (open_price - ask);

      // 1. Signal flip early exit ONLY when DynamicTP is off (avoid premature close when extending TP)
      if(InpSignalTrail && !InpDynamicTP && profit > 0)
      {
         bool signal_against = (type == POSITION_TYPE_BUY && mtf_dir < 0) ||
                               (type == POSITION_TYPE_SELL && mtf_dir > 0);
         if(signal_against)
         {
            if(!IsPriceFrozen(price_now, open_price, freeze_dist))
               trade.PositionClose(ticket);
            continue;
         }
      }

      // 2. Partial close (once per ticket)
      if(InpPartialClose_ATR > 0 && partial_trigger > 0 && profit >= partial_trigger && !IsPartialDone(ticket))
      {
         double min_lot  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
         double lot_step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
         double partial_vol = MathFloor((volume * InpPartialPct / 100.0) / lot_step) * lot_step;
         partial_vol = NormalizeDouble(partial_vol, 2);
         if(partial_vol >= min_lot && (volume - partial_vol) >= min_lot)
         {
            if(trade.PositionClosePartial(ticket, partial_vol))
               MarkPartialDone(ticket);
         }
         else
         {
            MarkPartialDone(ticket);
         }
      }

      double target_sl = cur_sl;
      double target_tp = cur_tp;

      // 3. Dynamic Breakeven
      if(InpBreakeven && be_trigger > 0 && profit >= be_trigger)
      {
         if(type == POSITION_TYPE_BUY)
         {
            double be_sl = NormalizeDouble(open_price + be_lock, _Digits);
            if(be_sl <= bid - min_stop && be_sl > target_sl + point)
               target_sl = be_sl;
         }
         else
         {
            double be_sl = NormalizeDouble(open_price - be_lock, _Digits);
            if(be_sl >= ask + min_stop && (target_sl == 0 || be_sl < target_sl - point))
               target_sl = be_sl;
         }
      }

      // 4. Dynamic Trailing Stop (Stepped + Signal-aware)
      if(InpUseTrail && profit >= trail_start)
      {
         double effective_dist = trail_dist;

         if(InpSignalTrail)
         {
            bool pos_is_buy = (type == POSITION_TYPE_BUY);
            bool signal_supports = (pos_is_buy && mtf_dir > 0) || (!pos_is_buy && mtf_dir < 0);
            bool signal_neutral = (mtf_dir == 0);

            if(signal_supports && entry_str >= InpMinEntry)
               effective_dist = trail_dist * 1.2;
            else if(signal_supports && entry_str >= 2)
               effective_dist = trail_dist;
            else if(signal_neutral)
               effective_dist = atr_val * 0.15;
         }

         if(InpSteppedTrail)
         {
            double profit_in_atr = profit / atr_val;
            double stepped_dist = effective_dist;

            if(profit_in_atr >= 3.0)
               stepped_dist = atr_val * 0.15;
            else if(profit_in_atr >= 2.0)
               stepped_dist = atr_val * 0.25;
            else if(profit_in_atr >= 1.5)
               stepped_dist = trail_dist * 0.6;

            if(stepped_dist < effective_dist)
               effective_dist = stepped_dist;
         }

         effective_dist = MathMax(effective_dist, min_stop);

         if(type == POSITION_TYPE_BUY)
         {
            double new_sl = NormalizeDouble(bid - effective_dist, _Digits);
            if(new_sl <= bid - min_stop && new_sl > target_sl + point)
               target_sl = new_sl;
         }
         else
         {
            double new_sl = NormalizeDouble(ask + effective_dist, _Digits);
            if(new_sl >= ask + min_stop && (target_sl == 0 || new_sl < target_sl - point))
               target_sl = new_sl;
         }
      }

      // 5. SL-Anchored Dynamic TP Extension (ratchets TP with profitable SL + momentum approach)
      if(InpDynamicTP && cur_tp > 0 && InpTP_ExtStep_ATR > 0)
      {
         bool pos_is_buy = (type == POSITION_TYPE_BUY);
         double max_tp_dist = atr_val * InpTP_ATR_Mult * MathMax(InpTP_MaxExt_Mult, 1.0);

         // 5a. SL-anchored TP: when SL is locked in profit, project TP ahead of SL
         bool sl_in_profit = pos_is_buy ? (target_sl > open_price + point) : (target_sl > 0 && target_sl < open_price - point);
         if(sl_in_profit)
         {
            double proj_dist = atr_val * (InpTP_ATR_Mult + InpTP_ExtStep_ATR);
            if(pos_is_buy)
            {
               double anch_tp = NormalizeDouble(target_sl + proj_dist, _Digits);
               double cap_tp  = NormalizeDouble(open_price + max_tp_dist, _Digits);
               if(anch_tp > cap_tp) anch_tp = cap_tp;
               if(anch_tp >= ask + min_stop && anch_tp > target_tp + point)
                  target_tp = anch_tp;
            }
            else
            {
               double anch_tp = NormalizeDouble(target_sl - proj_dist, _Digits);
               double cap_tp  = NormalizeDouble(open_price - max_tp_dist, _Digits);
               if(anch_tp < cap_tp) anch_tp = cap_tp;
               if(anch_tp <= bid - min_stop && anch_tp < target_tp - point)
                  target_tp = anch_tp;
            }
         }

         // 5b. Approach-TP extension when momentum supports & price nears TP
         bool signal_supports = (pos_is_buy && mtf_dir > 0) || (!pos_is_buy && mtf_dir < 0);
         if(signal_supports && entry_str >= 2 && InpTP_ExtTrigger_ATR > 0)
         {
            if(pos_is_buy)
            {
               double rem_tp = target_tp - bid;
               if(rem_tp > 0 && rem_tp <= atr_val * InpTP_ExtTrigger_ATR)
               {
                  double ext_tp = NormalizeDouble(target_tp + atr_val * InpTP_ExtStep_ATR, _Digits);
                  double cap_tp = NormalizeDouble(open_price + max_tp_dist, _Digits);
                  if(ext_tp > cap_tp) ext_tp = cap_tp;
                  if(ext_tp >= ask + min_stop && ext_tp > target_tp + point)
                     target_tp = ext_tp;
               }
            }
            else
            {
               double rem_tp = ask - target_tp;
               if(rem_tp > 0 && rem_tp <= atr_val * InpTP_ExtTrigger_ATR)
               {
                  double ext_tp = NormalizeDouble(target_tp - atr_val * InpTP_ExtStep_ATR, _Digits);
                  double cap_tp = NormalizeDouble(open_price - max_tp_dist, _Digits);
                  if(ext_tp < cap_tp) ext_tp = cap_tp;
                  if(ext_tp <= bid - min_stop && ext_tp < target_tp - point)
                     target_tp = ext_tp;
               }
            }
         }
      }
      // 6. Atomic modify with freeze-level & delta checks
      bool sl_changed = (MathAbs(target_sl - cur_sl) >= point);
      bool tp_changed = (MathAbs(target_tp - cur_tp) >= point);
      if(sl_changed || tp_changed)
      {
         if(sl_changed && IsPriceFrozen(price_now, cur_sl, freeze_dist)) continue;
         if(tp_changed && IsPriceFrozen(price_now, cur_tp, freeze_dist)) continue;
         trade.PositionModify(ticket, target_sl, target_tp);
      }
   }
}

//+------------------------------------------------------------------+
void UpdateRecoveryLevel()
{
   if(!InpRecovery) return;

   static long s_last_deal = 0;

   HistorySelect(TimeCurrent() - 86400 * 2, TimeCurrent());
   int total = HistoryDealsTotal();

   for(int i = total - 1; i >= 0; i--)
   {
      ulong ticket = HistoryDealGetTicket(i);
      if(ticket == 0) continue;
      if(HistoryDealGetInteger(ticket, DEAL_MAGIC) != InpMagic) continue;
      if(HistoryDealGetInteger(ticket, DEAL_ENTRY) != DEAL_ENTRY_OUT) continue;
      if((long)ticket == s_last_deal) break;

      s_last_deal = (long)ticket;
      double profit = HistoryDealGetDouble(ticket, DEAL_PROFIT) +
                      HistoryDealGetDouble(ticket, DEAL_SWAP) +
                      HistoryDealGetDouble(ticket, DEAL_COMMISSION);

      if(profit >= 0)
         g_recovery_level = 0;
      else
         g_recovery_level = MathMin(g_recovery_level + 1, InpMaxLevel);
      break;
   }
}

//+------------------------------------------------------------------+
int CountMyPositions()
{
   int count = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) == _Symbol &&
         PositionGetInteger(POSITION_MAGIC) == InpMagic)
         count++;
   }
   return count;
}

int CountMyPendingOrders()
{
   int count = 0;
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong ticket = OrderGetTicket(i);
      if(ticket == 0) continue;
      if(OrderGetString(ORDER_SYMBOL) == _Symbol &&
         OrderGetInteger(ORDER_MAGIC) == InpMagic)
         count++;
   }
   return count;
}

void CancelPendingDirection(ENUM_ORDER_TYPE otype)
{
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong ticket = OrderGetTicket(i);
      if(ticket == 0) continue;
      if(OrderGetString(ORDER_SYMBOL) != _Symbol) continue;
      if(OrderGetInteger(ORDER_MAGIC) != InpMagic) continue;
      if((ENUM_ORDER_TYPE)OrderGetInteger(ORDER_TYPE) == otype)
         trade.OrderDelete(ticket);
   }
}

//+------------------------------------------------------------------+
void CountDirections(int &buys, int &sells)
{
   buys = 0; sells = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      if(PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY) buys++;
      else sells++;
   }
}

//+------------------------------------------------------------------+
void CloseDirection(long dir)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      if(PositionGetInteger(POSITION_TYPE) != dir) continue;
      trade.PositionClose(PositionGetInteger(POSITION_TICKET));
   }
}

//+------------------------------------------------------------------+
void CloseAllPositions()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      trade.PositionClose(PositionGetInteger(POSITION_TICKET));
   }
}

//+------------------------------------------------------------------+
bool DailyLossExceeded()
{
   if(InpMaxDailyLoss <= 0) return false;

   MqlDateTime dt;
   TimeCurrent(dt);
   datetime today = StringToTime(StringFormat("%04d.%02d.%02d", dt.year, dt.mon, dt.day));

   if(g_day_start_date != today)
   {
      g_day_start_balance = AccountInfoDouble(ACCOUNT_BALANCE);
      g_day_start_date = today;
   }

   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   double loss_pct = (g_day_start_balance - equity) / g_day_start_balance * 100.0;
   return (loss_pct >= InpMaxDailyLoss);
}

//+------------------------------------------------------------------+
bool IsSiblingMagic(long magic)
{
   return (magic >= InpMagicBase && magic < InpMagicBase + 100);
}

//+------------------------------------------------------------------+
int CountGlobalPositions()
{
   int count = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      long magic = PositionGetInteger(POSITION_MAGIC);
      if(IsSiblingMagic(magic)) count++;
   }
   return count;
}

//+------------------------------------------------------------------+
bool GlobalLossExceeded()
{
   if(InpGlobalMaxLoss <= 0) return false;
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   if(g_day_start_balance <= 0) return false;
   double loss_pct = (g_day_start_balance - equity) / g_day_start_balance * 100.0;
   return (loss_pct >= InpGlobalMaxLoss);
}

//+------------------------------------------------------------------+
bool GlobalPositionsFull()
{
   if(InpGlobalMaxPos <= 0) return false;
   return (CountGlobalPositions() >= InpGlobalMaxPos);
}

//+------------------------------------------------------------------+
// Dashboard
//+------------------------------------------------------------------+
string g_dash_prefix = "XMH1_";
bool   g_dash_cleaned = false;

void DashRow(string key, string text, int row, int fontSize, color clr)
{
   string name = g_dash_prefix + key;
   ObjectDelete(0, name);
   if(!ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0)) return;
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_ANCHOR, ANCHOR_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, InpDashX + 14);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, InpDashY + 12 + row * 22);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, fontSize);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, name, OBJPROP_ZORDER, 200);
   ObjectSetString(0, name, OBJPROP_FONT, "Consolas");
   ObjectSetString(0, name, OBJPROP_TEXT, text);
}

void DashBG(int rows)
{
   string name = g_dash_prefix + "BG";
   ObjectDelete(0, name);
   if(!ObjectCreate(0, name, OBJ_RECTANGLE_LABEL, 0, 0, 0)) return;
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, InpDashX);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, InpDashY);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, 400);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, 12 + rows * 22 + 12);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, InpDashBg);
   ObjectSetInteger(0, name, OBJPROP_COLOR, C'40,55,75');
   ObjectSetInteger(0, name, OBJPROP_BORDER_TYPE, BORDER_FLAT);
   ObjectSetInteger(0, name, OBJPROP_BACK, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, name, OBJPROP_ZORDER, 0);
}

void CleanupOldDash()
{
   if(g_dash_cleaned) return;
   int total = ObjectsTotal(0);
   for(int i = total - 1; i >= 0; i--)
   {
      string name = ObjectName(0, i);
      if(StringFind(name, "XM_") == 0)
         ObjectDelete(0, name);
   }
   g_dash_cleaned = true;
}

void DrawAsianLines()
{
   if(!InpShowAsianLines || !g_asian_valid) return;

   string hi_name = g_dash_prefix + "ASIA_H";
   string lo_name = g_dash_prefix + "ASIA_L";

   if(ObjectFind(0, hi_name) < 0)
      ObjectCreate(0, hi_name, OBJ_HLINE, 0, 0, g_asian_high);
   ObjectSetDouble(0, hi_name, OBJPROP_PRICE, g_asian_high);
   ObjectSetInteger(0, hi_name, OBJPROP_COLOR, InpAsianHighClr);
   ObjectSetInteger(0, hi_name, OBJPROP_STYLE, STYLE_DOT);
   ObjectSetInteger(0, hi_name, OBJPROP_WIDTH, 1);
   ObjectSetInteger(0, hi_name, OBJPROP_BACK, true);
   ObjectSetInteger(0, hi_name, OBJPROP_SELECTABLE, false);
   ObjectSetString(0, hi_name, OBJPROP_TEXT, "Asia High " + DoubleToString(g_asian_high, _Digits));

   if(ObjectFind(0, lo_name) < 0)
      ObjectCreate(0, lo_name, OBJ_HLINE, 0, 0, g_asian_low);
   ObjectSetDouble(0, lo_name, OBJPROP_PRICE, g_asian_low);
   ObjectSetInteger(0, lo_name, OBJPROP_COLOR, InpAsianLowClr);
   ObjectSetInteger(0, lo_name, OBJPROP_STYLE, STYLE_DOT);
   ObjectSetInteger(0, lo_name, OBJPROP_WIDTH, 1);
   ObjectSetInteger(0, lo_name, OBJPROP_BACK, true);
   ObjectSetInteger(0, lo_name, OBJPROP_SELECTABLE, false);
   ObjectSetString(0, lo_name, OBJPROP_TEXT, "Asia Low " + DoubleToString(g_asian_low, _Digits));
}

void DrawTradeLevels()
{
   if(!InpShowTradeLevels) return;

   int obj_total = ObjectsTotal(0);
   for(int i = obj_total - 1; i >= 0; i--)
   {
      string name = ObjectName(0, i);
      if(StringFind(name, g_dash_prefix + "TL_") == 0)
         ObjectDelete(0, name);
   }

   int idx = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;

      double open_p = PositionGetDouble(POSITION_PRICE_OPEN);
      double sl = PositionGetDouble(POSITION_SL);
      double tp = PositionGetDouble(POSITION_TP);
      long type = PositionGetInteger(POSITION_TYPE);
      string dir = type == POSITION_TYPE_BUY ? "BUY" : "SELL";
      color dir_clr = type == POSITION_TYPE_BUY ? clrLimeGreen : clrTomato;

      string entry_name = g_dash_prefix + "TL_E" + IntegerToString(idx);
      if(ObjectFind(0, entry_name) < 0)
         ObjectCreate(0, entry_name, OBJ_HLINE, 0, 0, open_p);
      ObjectSetDouble(0, entry_name, OBJPROP_PRICE, open_p);
      ObjectSetInteger(0, entry_name, OBJPROP_COLOR, dir_clr);
      ObjectSetInteger(0, entry_name, OBJPROP_STYLE, STYLE_SOLID);
      ObjectSetInteger(0, entry_name, OBJPROP_WIDTH, 1);
      ObjectSetInteger(0, entry_name, OBJPROP_BACK, true);
      ObjectSetString(0, entry_name, OBJPROP_TEXT, dir + " Entry");

      if(sl > 0)
      {
         string sl_name = g_dash_prefix + "TL_S" + IntegerToString(idx);
         if(ObjectFind(0, sl_name) < 0)
            ObjectCreate(0, sl_name, OBJ_HLINE, 0, 0, sl);
         ObjectSetDouble(0, sl_name, OBJPROP_PRICE, sl);
         ObjectSetInteger(0, sl_name, OBJPROP_COLOR, clrRed);
         ObjectSetInteger(0, sl_name, OBJPROP_STYLE, STYLE_DASH);
         ObjectSetInteger(0, sl_name, OBJPROP_WIDTH, 1);
         ObjectSetInteger(0, sl_name, OBJPROP_BACK, true);
         ObjectSetString(0, sl_name, OBJPROP_TEXT, "SL");
      }

      if(tp > 0)
      {
         string tp_name = g_dash_prefix + "TL_T" + IntegerToString(idx);
         if(ObjectFind(0, tp_name) < 0)
            ObjectCreate(0, tp_name, OBJ_HLINE, 0, 0, tp);
         ObjectSetDouble(0, tp_name, OBJPROP_PRICE, tp);
         ObjectSetInteger(0, tp_name, OBJPROP_COLOR, clrLime);
         ObjectSetInteger(0, tp_name, OBJPROP_STYLE, STYLE_DASH);
         ObjectSetInteger(0, tp_name, OBJPROP_WIDTH, 1);
         ObjectSetInteger(0, tp_name, OBJPROP_BACK, true);
         ObjectSetString(0, tp_name, OBJPROP_TEXT, "TP");
      }
      idx++;
   }
}

void UpdateDashboard()
{
   if(!InpShowDashboard) return;
   CleanupOldDash();

   int total_rows = 8;
   DashBG(total_rows);

   int r = 0;
   color cW = InpDashText;
   color cD = C'120,130,145';
   color cSep = C'50,65,85';

   DashRow("R0", "XauM v10.60   H1 Sniper", r++, 11, clrDeepSkyBlue);

   double bal = AccountInfoDouble(ACCOUNT_BALANCE);
   double eq  = AccountInfoDouble(ACCOUNT_EQUITY);
   string ccy = AccountInfoString(ACCOUNT_CURRENCY);
   DashRow("R1", StringFormat("Bal %-10s  Eq %s %s",
      DoubleToString(bal, 0), DoubleToString(eq, 0), ccy), r++, 10, cW);

   double pnl = eq - g_day_start_balance;
   double pct = g_day_start_balance > 0 ? pnl / g_day_start_balance * 100.0 : 0;
   bool g_hit = GlobalLossExceeded();
   string risk = g_hit ? "CIRCUIT!" : "OK";
   color r2clr = g_hit ? clrRed : (pnl >= 0 ? C'80,200,120' : clrTomato);
   DashRow("R2", StringFormat("P/L %+.0f (%+.2f%%)  Risk: %s", pnl, pct, risk), r++, 10, r2clr);

   DashRow("R3", "--------------------------------------", r++, 8, cSep);

   int dir = GetMTFDirection();
   int pos = CountMyPositions();
   int sig = dir != 0 ? CountEntrySignals(dir) : 0;
   int min_req = MathMin(InpMinEntry, CountEnabledIndicators());

   string dir_s = dir > 0 ? "BUY " : (dir < 0 ? "SELL" : "FLAT");
   string ind_s = "";
   if(InpUseRSI) ind_s += "R";
   if(InpUseStoch) ind_s += "S";
   if(InpUseCCI) ind_s += "C";
   if(InpUseBB) ind_s += "B";

   color tclr = pos > 0 ? clrLimeGreen : (sig >= min_req && dir != 0 ? clrGoldenrod : cD);
   DashRow("T0", StringFormat("H1  [%s] %s  Sig %d/%d  Pos %d/%d",
      ind_s, dir_s, sig, min_req, pos, InpMaxOrders), r++, 10, tclr);

   // MTF detail
   int d1 = ReadEMATrend(h_d1_ema_fast, h_d1_ema_slow);
   int h4 = ReadEMATrend(h_h4_ema_fast, h_h4_ema_slow);
   int h1 = ReadEMATrend(h_h1_ema_fast, h_h1_ema_slow);
   int m15 = ReadEMATrend(h_m15_ema_fast, h_m15_ema_slow);
   DashRow("T1", StringFormat("D1:%s H4:%s H1:%s M15:%s need:%d",
      d1>0?"▲":(d1<0?"▼":"—"), h4>0?"▲":(h4<0?"▼":"—"),
      h1>0?"▲":(h1<0?"▼":"—"), m15>0?"▲":(m15<0?"▼":"—"), InpMinHTF),
      r++, 9, cD);

   DashRow("R6", "--------------------------------------", r++, 8, cSep);

   int gp = CountGlobalPositions();
   long spd = SymbolInfoInteger(_Symbol, SYMBOL_SPREAD);
   double atr = GetATRValue();
   color rgclr = (gp >= InpGlobalMaxPos || spd > InpMaxSpread) ? clrTomato : cD;
   DashRow("R7", StringFormat("Global %d/%d   ATR %.1f   Spd %d",
      gp, InpGlobalMaxPos, atr, (int)spd), r++, 10, rgclr);

   ChartRedraw(0);
}

void CleanupDashboard()
{
   int total = ObjectsTotal(0);
   for(int i = total - 1; i >= 0; i--)
   {
      string name = ObjectName(0, i);
      if(StringFind(name, g_dash_prefix) == 0 || StringFind(name, "XM_") == 0)
         ObjectDelete(0, name);
   }
}

//+------------------------------------------------------------------+
void OnTick()
{
   UpdateAsianRange();
   UpdateDashboard();
   DrawAsianLines();
   DrawTradeLevels();

   MqlDateTime dt;
   TimeCurrent(dt);

   if(InpFridayClose && dt.day_of_week == 5 && dt.hour >= InpFridayHour)
   {
      CloseAllPositions();
      return;
   }

   if(!InTradingSession()) return;

   if(GlobalLossExceeded())
   {
      for(int i = PositionsTotal() - 1; i >= 0; i--)
      {
         if(PositionGetSymbol(i) != _Symbol) continue;
         if(IsSiblingMagic(PositionGetInteger(POSITION_MAGIC)))
            trade.PositionClose(PositionGetInteger(POSITION_TICKET));
      }
      return;
   }

   if(GlobalPositionsFull()) return;

   double spread = SymbolInfoInteger(_Symbol, SYMBOL_SPREAD);
   if(spread > InpMaxSpread) return;

   double atr_val = GetATRValue();
   if(atr_val <= 0) return;

   ManageTrailing();
   UpdateRecoveryLevel();

   static datetime s_last_debug = 0;
   bool do_debug = (TimeCurrent() - s_last_debug >= 3600);

   if(DailyLossExceeded()) { if(do_debug) { Print("H1 BLOCKED: DailyLoss"); s_last_debug = TimeCurrent(); } return; }

   if(CountMyPositions() + CountMyPendingOrders() >= InpMaxOrders)
   {
      if(do_debug)
      {
         for(int p = PositionsTotal() - 1; p >= 0; p--)
         {
            if(PositionGetSymbol(p) != _Symbol) continue;
            if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
            double pos_open  = PositionGetDouble(POSITION_PRICE_OPEN);
            double pos_sl    = PositionGetDouble(POSITION_SL);
            double pos_tp    = PositionGetDouble(POSITION_TP);
            double pos_vol   = PositionGetDouble(POSITION_VOLUME);
            double pos_pnl   = PositionGetDouble(POSITION_PROFIT);
            long   pos_type  = PositionGetInteger(POSITION_TYPE);
            datetime pos_time = (datetime)PositionGetInteger(POSITION_TIME);
            Print("H1 POS: ", (pos_type==POSITION_TYPE_BUY?"BUY":"SELL"),
                  " open=", pos_open, " SL=", pos_sl, " TP=", pos_tp,
                  " vol=", pos_vol, " pnl=", pos_pnl,
                  " opened=", TimeToString(pos_time),
                  " age_hrs=", (int)((TimeCurrent()-pos_time)/3600));
         }
         Print("H1 BLOCKED: MaxOrders ", CountMyPositions(), "/", InpMaxOrders,
               " bid=", SymbolInfoDouble(_Symbol, SYMBOL_BID));
         s_last_debug = TimeCurrent();
      }
      return;
   }

   if(InpMinBarsBetween > 0)
   {
      int period_sec = PeriodSeconds(PERIOD_H1);
      if(period_sec > 0 && TimeCurrent() - g_last_entry_time < InpMinBarsBetween * period_sec)
      { if(do_debug) Print("H1 BLOCKED: MinBars"); return; }
   }

   if(IsNewsTime()) { if(do_debug) Print("H1 BLOCKED: News"); return; }
   if(!IsGoodSession()) { if(do_debug) Print("H1 BLOCKED: Session"); return; }
   if(InpChoppyFilter && EfficiencyRatio() < InpMinEfficiency) { if(do_debug) Print("H1 BLOCKED: Choppy"); return; }

   int direction = GetMTFDirection();
   if(direction == 0)
   {
      if(do_debug)
      {
         int d1 = ReadEMATrend(h_d1_ema_fast, h_d1_ema_slow);
         int h4 = ReadEMATrend(h_h4_ema_fast, h_h4_ema_slow);
         int h1 = ReadEMATrend(h_h1_ema_fast, h_h1_ema_slow);
         int m15 = ReadEMATrend(h_m15_ema_fast, h_m15_ema_slow);
         Print("H1 BLOCKED: MTFDir=0 D1=", d1, " H4=", h4, " H1=", h1, " M15=", m15, " need=", InpMinHTF);
         s_last_debug = TimeCurrent();
      }
      return;
   }

   int entry_signals = CountEntrySignals(direction);
   int min_req = MathMin(InpMinEntry, CountEnabledIndicators());
   if(min_req < 1) return;
   if(entry_signals < min_req)
   {
      if(do_debug)
      {
         Print("H1 BLOCKED: Signals=", entry_signals, "/", min_req, " dir=", direction);
         s_last_debug = TimeCurrent();
      }
      return;
   }

   if(!DetectRecentSweep(direction)) return;

   ENUM_SYMBOL_TRADE_MODE trade_mode = (ENUM_SYMBOL_TRADE_MODE)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_MODE);
   if(trade_mode != SYMBOL_TRADE_MODE_FULL) return;

   double sl_dist = atr_val * InpSL_ATR_Mult;
   double tp_dist = atr_val * InpTP_ATR_Mult;
   bool near_asian = PriceNearAsianLevel(direction);
   if(near_asian) sl_dist *= 0.8;

   int buy_count = 0, sell_count = 0;
   CountDirections(buy_count, sell_count);

   if(InpCloseOnFlip)
   {
      if(direction > 0 && sell_count > 0) CloseDirection(POSITION_TYPE_SELL);
      if(direction < 0 && buy_count > 0) CloseDirection(POSITION_TYPE_BUY);
      CountDirections(buy_count, sell_count);
   }

   if(direction > 0 && sell_count > 0) return;
   if(direction < 0 && buy_count > 0) return;

   double lot = CalcLot();
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double min_stop = MathMax((double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL), 1.0) * point;
   string comment = "XM10 H1";

   if(InpCloseOnFlip)
   {
      if(direction > 0) CancelPendingDirection(ORDER_TYPE_SELL_LIMIT);
      if(direction < 0) CancelPendingDirection(ORDER_TYPE_BUY_LIMIT);
   }

   ENUM_ORDER_TYPE_TIME exp_type = (InpLimitExpBars > 0) ? ORDER_TIME_SPECIFIED : ORDER_TIME_GTC;
   datetime exp_time = (InpLimitExpBars > 0) ? (TimeCurrent() + InpLimitExpBars * PeriodSeconds(PERIOD_H1)) : 0;
   double limit_off = MathMax(atr_val * InpLimitOffset_ATR, min_stop);

   if(direction > 0 && !InpOnlySell)
   {
      if(InpUseLimitOrder)
      {
         double entry_px = NormalizeDouble(ask - limit_off, _Digits);
         double sl = NormalizeDouble(entry_px - sl_dist, _Digits);
         double tp = NormalizeDouble(entry_px + tp_dist, _Digits);
         if(trade.BuyLimit(lot, entry_px, _Symbol, sl, tp, exp_type, exp_time, comment))
         {
            Print("H1 BUY LIMIT: px=", entry_px, " SL=", sl, " TP=", tp, " lot=", lot);
            g_last_entry_time = TimeCurrent();
         }
         else
            Print("H1 BUY LIMIT FAILED: ", trade.ResultRetcodeDescription());
      }
      else
      {
         double sl = NormalizeDouble(ask - sl_dist, _Digits);
         double tp = NormalizeDouble(ask + tp_dist, _Digits);
         if(trade.Buy(lot, _Symbol, ask, sl, tp, comment))
         {
            Print("H1 OPEN BUY: ask=", ask, " SL=", sl, " TP=", tp, " lot=", lot,
                  " sl_dist=", sl_dist, " tp_dist=", tp_dist, " atr=", atr_val);
            g_last_entry_time = TimeCurrent();
         }
         else
            Print("H1 BUY FAILED: ", trade.ResultRetcodeDescription());
      }
   }
   else if(direction < 0 && !InpOnlyBuy)
   {
      if(InpUseLimitOrder)
      {
         double entry_px = NormalizeDouble(bid + limit_off, _Digits);
         double sl = NormalizeDouble(entry_px + sl_dist, _Digits);
         double tp = NormalizeDouble(entry_px - tp_dist, _Digits);
         if(trade.SellLimit(lot, entry_px, _Symbol, sl, tp, exp_type, exp_time, comment))
         {
            Print("H1 SELL LIMIT: px=", entry_px, " SL=", sl, " TP=", tp, " lot=", lot);
            g_last_entry_time = TimeCurrent();
         }
         else
            Print("H1 SELL LIMIT FAILED: ", trade.ResultRetcodeDescription());
      }
      else
      {
         double sl = NormalizeDouble(bid + sl_dist, _Digits);
         double tp = NormalizeDouble(bid - tp_dist, _Digits);
         if(trade.Sell(lot, _Symbol, bid, sl, tp, comment))
         {
            Print("H1 OPEN SELL: bid=", bid, " SL=", sl, " TP=", tp, " lot=", lot,
                  " sl_dist=", sl_dist, " tp_dist=", tp_dist, " atr=", atr_val);
            g_last_entry_time = TimeCurrent();
         }
         else
            Print("H1 SELL FAILED: ", trade.ResultRetcodeDescription());
      }
   }
}

//+------------------------------------------------------------------+
double OnTester()
{
   double pf = TesterStatistics(STAT_PROFIT_FACTOR);
   double trades = TesterStatistics(STAT_TRADES);
   double dd = TesterStatistics(STAT_EQUITY_DDREL_PERCENT);
   if(trades < 10 || dd <= 0) return 0;
   return pf * MathSqrt(trades) / (dd / 10.0);
}
//+------------------------------------------------------------------+
