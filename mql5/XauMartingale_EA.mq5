//+------------------------------------------------------------------+
//| XauMartingale_EA.mq5 — MTF Momentum Scalper v10                |
//| v10: Auto-preset per TF, per-indicator toggle, no session filter|
//| D1(50/200) veto, H4(21/50), H1/M15(8/21), ATR(H1) for sizing  |
//| Optimized presets: M1, M15, M30, H1 from v9h genetic results   |
//+------------------------------------------------------------------+
#property copyright "xau-quant"
#property version   "10.00"
#property strict

#include <Trade\Trade.mqh>

//--- Input: User-configurable
input int      InpMagic          = 0;        // Magic (0=auto: M1→88001 M15→88015 M30→88030 H1→88060)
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
input bool     InpEnable_M1      = true;     // Enable M1 preset
input bool     InpEnable_M15     = false;    // Enable M15 preset
input bool     InpEnable_M30     = false;    // Enable M30 preset
input bool     InpEnable_H1      = false;    // Enable H1 preset

//--- Input: Dashboard & Visual
input bool     InpShowDashboard  = true;
input bool     InpShowTradeLevels = true;
input color    InpDashBg         = C'19,28,42';
input color    InpDashText       = clrWhiteSmoke;
input int      InpDashX          = 16;
input int      InpDashY          = 26;

//--- TF Preset struct (populated in OnInit from optimization results)
struct TFPreset
{
   // Indicator toggles
   bool  use_rsi;
   bool  use_stoch;
   bool  use_cci;
   bool  use_bb;
   // Indicator params
   int   rsi_buy;
   int   rsi_sell;
   int   stoch_buy;
   int   stoch_sell;
   int   cci_buy;
   int   cci_sell;
   // Signal requirements
   int   min_htf;
   int   min_entry;
   // SL/TP
   double sl_atr;
   double tp_atr;
   // Trail
   double trail_atr;
   double trail_dist;
   // Breakeven
   double be_atr;
   double be_lock;
   // Risk
   int   risk_preset;
   double max_daily_loss;
   int   max_orders;
   int   min_bars_between;
   // Magic
   int   magic;
};

#define NUM_TF 4
ENUM_TIMEFRAMES TF_LIST[NUM_TF] = {PERIOD_M1, PERIOD_M15, PERIOD_M30, PERIOD_H1};
string          TF_NAME[NUM_TF] = {"M1", "M15", "M30", "H1"};
TFPreset        P_ALL[NUM_TF];   // All presets
int             g_active_tf = -1; // Index of preset being processed

// Per-TF indicator handles
int  h_rsi_tf[NUM_TF], h_stoch_tf[NUM_TF], h_bb_tf[NUM_TF], h_cci_tf[NUM_TF];

//--- Internal constants (not user inputs — hardcoded from optimization)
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
bool     InpUseTrail     = true;
bool     InpBreakeven    = true;
double   InpBE_ATR_Mult;
double   InpBE_Lock_ATR;
bool     InpSteppedTrail = true;
bool     InpSignalTrail  = true;
double   InpPartialClose_ATR = 0.0;
double   InpPartialPct   = 50.0;
double   InpLot          = 0.0;
double   InpPercent      = 0.01;
double   InpBalanceStep  = 300.0;
bool     InpRecovery     = false;
double   InpMultiplier   = 2.0;
int      InpMaxLevel     = 4;
// Session filters OFF by default in v10
bool     InpSessionFilter  = false;
bool     InpAsianRange     = false;
int      InpAsianStartUTC  = 0;
int      InpAsianEndUTC    = 6;
int      InpBrokerUTCOff   = 2;
bool     InpSweepFilter    = false;
int      InpSweepLookback  = 12;
int      InpSwingStrength  = 3;
bool     InpChoppyFilter   = false;
double   InpMinEfficiency  = 0.15;
int      InpEffLookback    = 12;
bool     InpNewsFilter     = false;
int      InpNewsBefore     = 30;
int      InpNewsAfter      = 30;
bool     InpNewsHigh       = true;
bool     InpNewsMedium     = false;
bool     InpShowAsianLines = false;
color    InpAsianHighClr   = clrDarkOrange;
color    InpAsianLowClr    = clrDeepSkyBlue;

//--- Alias variables filled from preset in OnInit
bool     InpUseRSI, InpUseStoch, InpUseCCI, InpUseBB;
int      InpRSI_Buy, InpRSI_Sell, InpStoch_Buy, InpStoch_Sell;
int      InpCCI_Buy, InpCCI_Sell;
int      InpMinHTF, InpMinEntry;
double   InpSL_ATR_Mult, InpTP_ATR_Mult;
double   InpTrail_ATR_Mult, InpTrailDist_ATR;
int      InpRiskPreset;
double   InpMaxDailyLoss;
int      InpMaxOrders;
int      InpMinBarsBetween;
int      InpMagic_Active;  // actual magic used

//+------------------------------------------------------------------+
//| Load optimized preset for current chart timeframe                |
//+------------------------------------------------------------------+
void LoadAllPresets()
{
   // M1: score 27.67, PF 1.16, DD 5.09%, 2377 trades (v9h, no session filter)
   P_ALL[0].use_rsi=true;  P_ALL[0].use_stoch=true;  P_ALL[0].use_cci=true;  P_ALL[0].use_bb=true;
   P_ALL[0].rsi_buy=65;    P_ALL[0].rsi_sell=35;
   P_ALL[0].stoch_buy=40;  P_ALL[0].stoch_sell=30;
   P_ALL[0].cci_buy=0;     P_ALL[0].cci_sell=0;
   P_ALL[0].min_htf=2;     P_ALL[0].min_entry=2;
   P_ALL[0].sl_atr=2.0;    P_ALL[0].tp_atr=3.0;
   P_ALL[0].trail_atr=0.5; P_ALL[0].trail_dist=0.3;
   P_ALL[0].be_atr=0.3;   P_ALL[0].be_lock=0.05;
   P_ALL[0].risk_preset=7; P_ALL[0].max_daily_loss=6.0;
   P_ALL[0].max_orders=1;  P_ALL[0].min_bars_between=2;
   P_ALL[0].magic=88001;

   // M15: score 59.92, PF 1.135, DD 9.66%, 2768 trades (v9h, no session filter)
   // Stochastic dominant, RSI barely matters
   P_ALL[1].use_rsi=false; P_ALL[1].use_stoch=true;  P_ALL[1].use_cci=false; P_ALL[1].use_bb=true;
   P_ALL[1].rsi_buy=60;    P_ALL[1].rsi_sell=40;
   P_ALL[1].stoch_buy=60;  P_ALL[1].stoch_sell=40;
   P_ALL[1].cci_buy=0;     P_ALL[1].cci_sell=0;
   P_ALL[1].min_htf=2;     P_ALL[1].min_entry=2;
   P_ALL[1].sl_atr=0.5;    P_ALL[1].tp_atr=3.5;
   P_ALL[1].trail_atr=0.5; P_ALL[1].trail_dist=0.3;
   P_ALL[1].be_atr=0.3;   P_ALL[1].be_lock=0.05;
   P_ALL[1].risk_preset=7; P_ALL[1].max_daily_loss=3.0;
   P_ALL[1].max_orders=1;  P_ALL[1].min_bars_between=1;
   P_ALL[1].magic=88015;

   // M30: score 27.34, PF 1.118, DD 20.1%, 2416 trades (v9h, no session filter)
   P_ALL[2].use_rsi=true;  P_ALL[2].use_stoch=true;  P_ALL[2].use_cci=true;  P_ALL[2].use_bb=true;
   P_ALL[2].rsi_buy=65;    P_ALL[2].rsi_sell=45;
   P_ALL[2].stoch_buy=50;  P_ALL[2].stoch_sell=40;
   P_ALL[2].cci_buy=0;     P_ALL[2].cci_sell=0;
   P_ALL[2].min_htf=1;     P_ALL[2].min_entry=3;
   P_ALL[2].sl_atr=1.0;    P_ALL[2].tp_atr=3.5;
   P_ALL[2].trail_atr=0.5; P_ALL[2].trail_dist=0.5;
   P_ALL[2].be_atr=0.3;   P_ALL[2].be_lock=0.05;
   P_ALL[2].risk_preset=6; P_ALL[2].max_daily_loss=6.0;
   P_ALL[2].max_orders=3;  P_ALL[2].min_bars_between=1;
   P_ALL[2].magic=88030;

   // H1: score 197.23, PF 5.96, DD 1.68%, 31 trades (v9i, WITH session filter)
   // RSI dominant, Stochastic barely matters
   P_ALL[3].use_rsi=true;  P_ALL[3].use_stoch=false; P_ALL[3].use_cci=false; P_ALL[3].use_bb=false;
   P_ALL[3].rsi_buy=65;    P_ALL[3].rsi_sell=40;
   P_ALL[3].stoch_buy=40;  P_ALL[3].stoch_sell=50;
   P_ALL[3].cci_buy=0;     P_ALL[3].cci_sell=0;
   P_ALL[3].min_htf=3;     P_ALL[3].min_entry=1;
   P_ALL[3].sl_atr=1.0;    P_ALL[3].tp_atr=2.5;
   P_ALL[3].trail_atr=0.5; P_ALL[3].trail_dist=0.7;
   P_ALL[3].be_atr=0.3;   P_ALL[3].be_lock=0.05;
   P_ALL[3].risk_preset=7; P_ALL[3].max_daily_loss=6.0;
   P_ALL[3].max_orders=1;  P_ALL[3].min_bars_between=3;
   P_ALL[3].magic=88060;
}

void ActivatePreset(int idx)
{
   g_active_tf = idx;
   InpUseRSI       = P_ALL[idx].use_rsi;
   InpUseStoch     = P_ALL[idx].use_stoch;
   InpUseCCI       = P_ALL[idx].use_cci;
   InpUseBB        = P_ALL[idx].use_bb;
   InpRSI_Buy      = P_ALL[idx].rsi_buy;
   InpRSI_Sell     = P_ALL[idx].rsi_sell;
   InpStoch_Buy    = P_ALL[idx].stoch_buy;
   InpStoch_Sell   = P_ALL[idx].stoch_sell;
   InpCCI_Buy      = P_ALL[idx].cci_buy;
   InpCCI_Sell     = P_ALL[idx].cci_sell;
   InpMinHTF       = P_ALL[idx].min_htf;
   InpMinEntry     = P_ALL[idx].min_entry;
   InpSL_ATR_Mult  = P_ALL[idx].sl_atr;
   InpTP_ATR_Mult  = P_ALL[idx].tp_atr;
   InpTrail_ATR_Mult = P_ALL[idx].trail_atr;
   InpTrailDist_ATR  = P_ALL[idx].trail_dist;
   InpBE_ATR_Mult  = P_ALL[idx].be_atr;
   InpBE_Lock_ATR  = P_ALL[idx].be_lock;
   InpRiskPreset   = P_ALL[idx].risk_preset;
   InpMaxDailyLoss = P_ALL[idx].max_daily_loss;
   InpMaxOrders    = P_ALL[idx].max_orders;
   InpMinBarsBetween = P_ALL[idx].min_bars_between;
   InpMagic_Active = P_ALL[idx].magic;

   // Swap entry indicator handles to this TF's handles
   h_rsi   = h_rsi_tf[idx];
   h_stoch = h_stoch_tf[idx];
   h_bb    = h_bb_tf[idx];
   h_cci   = h_cci_tf[idx];
}

//--- Globals
CTrade         trade;

int            h_d1_ema_fast, h_d1_ema_slow;
int            h_h4_ema_fast, h_h4_ema_slow;
int            h_h1_ema_fast, h_h1_ema_slow, h_h1_rsi;
int            h_m15_ema_fast, h_m15_ema_slow;
int            h_rsi, h_stoch, h_bb, h_cci;
int            h_atr;         // H1 ATR for SL/TP sizing

int            g_recovery_level = 0;
datetime       g_last_entry_time = 0;
double         g_day_start_balance = 0;
datetime       g_day_start_date = 0;

// Session liquidity globals
double         g_asian_high = 0;
double         g_asian_low = 0;
bool           g_asian_valid = false;
int            g_asian_day = 0;

//+------------------------------------------------------------------+
// Per-TF last entry time tracking
datetime g_last_entry_tf[NUM_TF];

int OnInit()
{
   if(!MQLInfoInteger(MQL_TESTER) && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
   {
      Alert("WARNING: DEMO only!");
      return INIT_FAILED;
   }

   // Load all TF presets
   LoadAllPresets();

   trade.SetDeviationInPoints(InpSlippage);
   trade.SetTypeFilling(ORDER_FILLING_FOK);

   // HTF filter handles (shared across all presets)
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

   // Entry indicator handles — one set per TF
   for(int i = 0; i < NUM_TF; i++)
   {
      h_rsi_tf[i]   = iRSI(_Symbol, TF_LIST[i], InpRSI_Period, PRICE_CLOSE);
      h_stoch_tf[i] = iStochastic(_Symbol, TF_LIST[i], InpStoch_K, InpStoch_D, InpStoch_Slow, MODE_SMA, STO_LOWHIGH);
      h_bb_tf[i]    = iBands(_Symbol, TF_LIST[i], InpBB_Period, 0, InpBB_Dev, PRICE_CLOSE);
      h_cci_tf[i]   = iCCI(_Symbol, TF_LIST[i], InpCCI_Period, PRICE_TYPICAL);
      g_last_entry_tf[i] = 0;

      if(h_rsi_tf[i] == INVALID_HANDLE || h_stoch_tf[i] == INVALID_HANDLE ||
         h_bb_tf[i] == INVALID_HANDLE || h_cci_tf[i] == INVALID_HANDLE)
         return INIT_FAILED;
   }

   // Activate first preset so globals are populated
   ActivatePreset(0);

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
   for(int i = 0; i < NUM_TF; i++)
   {
      IndicatorRelease(h_rsi_tf[i]);
      IndicatorRelease(h_stoch_tf[i]);
      IndicatorRelease(h_bb_tf[i]);
      IndicatorRelease(h_cci_tf[i]);
   }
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
   // Original logic: D1 sets direction, lower TFs confirm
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
   if(currency == "USD") return balance;

   // Try direct conversion: e.g. USDIDR, USDJPY
   string pair = "USD" + currency;
   double rate = 0;
   if(SymbolInfoDouble(pair, SYMBOL_BID, rate) && rate > 0)
      return balance / rate;

   // Try inverse: e.g. EURUSD → currency=EUR
   pair = currency + "USD";
   if(SymbolInfoDouble(pair, SYMBOL_BID, rate) && rate > 0)
      return balance * rate;

   // Fallback: estimate common currencies
   if(currency == "IDR") return balance / 16000.0;
   if(currency == "JPY") return balance / 150.0;
   if(currency == "EUR") return balance * 1.08;
   if(currency == "GBP") return balance * 1.27;

   return balance; // assume USD if unknown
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
// Session liquidity functions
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
   if(mins >= 7 * 60 && mins < 16 * 60) mask |= 2;   // London approx
   if(mins >= 12 * 60 && mins < 21 * 60) mask |= 4;   // NY approx
   return mask;
}

bool IsGoodSession()
{
   if(!InpSessionFilter) return true;
   int mask = GetSessionMask();
   return (mask & 6) != 0;  // London or NY must be active
}

int SessionQuality()
{
   int mask = GetSessionMask();
   if((mask & 2) != 0 && (mask & 4) != 0) return 3; // London+NY overlap = best
   if((mask & 4) != 0) return 2;                      // NY
   if((mask & 2) != 0) return 2;                      // London
   if((mask & 1) != 0) return 1;                      // Asia
   return 0;                                           // off-session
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
   if(!InpSweepFilter) return true;  // disabled = always pass

   double highs[], lows[], opens[], closes[];
   int bars = InpSweepLookback + InpSwingStrength * 2 + 10;
   ENUM_TIMEFRAMES atf = g_active_tf >= 0 ? TF_LIST[g_active_tf] : PERIOD_CURRENT;
   int actual = MathMin(Bars(_Symbol, atf), bars);
   if(CopyHigh(_Symbol, atf, 1, actual, highs) < actual) return true;
   if(CopyLow(_Symbol, atf, 1, actual, lows) < actual) return true;
   if(CopyOpen(_Symbol, atf, 1, actual, opens) < actual) return true;
   if(CopyClose(_Symbol, atf, 1, actual, closes) < actual) return true;
   ArraySetAsSeries(highs, true);
   ArraySetAsSeries(lows, true);
   ArraySetAsSeries(opens, true);
   ArraySetAsSeries(closes, true);

   for(int i = 0; i < InpSweepLookback && i < actual - InpSwingStrength * 2 - 2; i++)
   {
      if(direction > 0) // bullish sweep: price dips below swing low then closes above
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
      else // bearish sweep: price spikes above swing high then closes below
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
   ENUM_TIMEFRAMES atf = g_active_tf >= 0 ? TF_LIST[g_active_tf] : PERIOD_CURRENT;
   if(CopyClose(_Symbol, atf, 1, need, closes) < need) return 1.0;
   ArraySetAsSeries(closes, true);

   double traveled = 0;
   for(int i = 0; i < InpEffLookback; i++)
      traveled += MathAbs(closes[i] - closes[i+1]);

   if(traveled < _Point * 0.01) return 0;
   return MathAbs(closes[0] - closes[InpEffLookback]) / traveled;
}

//+------------------------------------------------------------------+
void ManageTrailing()
{
   double atr_val = GetATRValue();
   if(atr_val <= 0) return;

   double trail_start = atr_val * InpTrail_ATR_Mult;
   double trail_dist  = atr_val * InpTrailDist_ATR;
   double be_trigger  = atr_val * InpBE_ATR_Mult;
   double be_lock     = atr_val * InpBE_Lock_ATR;
   double partial_trigger = atr_val * InpPartialClose_ATR;

   // Signal-aware: get current market state once
   int mtf_dir = 0;
   int entry_str = 0;
   if(InpSignalTrail)
   {
      mtf_dir = GetMTFDirection();
      if(mtf_dir != 0)
         entry_str = CountEntrySignals(mtf_dir);
   }

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic_Active) continue;

      ulong ticket = PositionGetInteger(POSITION_TICKET);
      double open_price = PositionGetDouble(POSITION_PRICE_OPEN);
      double cur_sl = PositionGetDouble(POSITION_SL);
      double cur_tp = PositionGetDouble(POSITION_TP);
      double volume = PositionGetDouble(POSITION_VOLUME);
      long type = PositionGetInteger(POSITION_TYPE);
      double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);

      double price_now, profit;
      if(type == POSITION_TYPE_BUY)
      {
         price_now = SymbolInfoDouble(_Symbol, SYMBOL_BID);
         profit = price_now - open_price;
      }
      else
      {
         price_now = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
         profit = open_price - price_now;
      }

      // --- Signal-aware: close if MTF flipped against position
      if(InpSignalTrail && profit > 0)
      {
         bool signal_against = false;
         if(type == POSITION_TYPE_BUY && mtf_dir < 0) signal_against = true;
         if(type == POSITION_TYPE_SELL && mtf_dir > 0) signal_against = true;

         if(signal_against)
         {
            trade.PositionClose(ticket);
            continue;
         }
      }

      // --- Partial close: close half at X×ATR profit
      if(InpPartialClose_ATR > 0 && partial_trigger > 0 && profit >= partial_trigger)
      {
         double partial_vol = NormalizeDouble(volume * InpPartialPct / 100.0, 2);
         double min_lot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
         if(partial_vol >= min_lot && volume - partial_vol >= min_lot)
            trade.PositionClosePartial(ticket, partial_vol);
      }

      // --- Breakeven: move SL to entry ASAP (0.3×ATR ≈ $4.5 profit)
      if(InpBreakeven && profit >= be_trigger && be_trigger > 0)
      {
         double be_sl;
         if(type == POSITION_TYPE_BUY)
            be_sl = NormalizeDouble(open_price + be_lock, _Digits);
         else
            be_sl = NormalizeDouble(open_price - be_lock, _Digits);

         bool should_move = false;
         if(type == POSITION_TYPE_BUY && cur_sl < be_sl)
            should_move = true;
         else if(type == POSITION_TYPE_SELL && (cur_sl > be_sl || cur_sl == 0))
            should_move = true;

         if(should_move && profit < trail_start)
            trade.PositionModify(ticket, be_sl, cur_tp);
      }

      // --- Trailing stop (signal-aware + stepped tightening)
      if(InpUseTrail && profit >= trail_start)
      {
         double effective_dist = trail_dist;

         // Signal-aware trail distance
         if(InpSignalTrail)
         {
            bool pos_is_buy = (type == POSITION_TYPE_BUY);
            bool signal_supports = (pos_is_buy && mtf_dir > 0) || (!pos_is_buy && mtf_dir < 0);
            bool signal_neutral = (mtf_dir == 0);

            if(signal_supports && entry_str >= InpMinEntry)
               effective_dist = trail_dist * 1.2;    // signal strong: give room to run
            else if(signal_supports && entry_str >= 2)
               effective_dist = trail_dist;           // signal ok: normal trail
            else if(signal_neutral)
               effective_dist = atr_val * 0.15;       // signal gone: very tight, lock profit
            // signal_against already closed above
         }

         // Stepped trailing: tighter as profit grows (overrides if tighter)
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

         double new_sl;
         if(type == POSITION_TYPE_BUY)
         {
            new_sl = NormalizeDouble(price_now - effective_dist, _Digits);
            if(new_sl > cur_sl + point)
               trade.PositionModify(ticket, new_sl, cur_tp);
         }
         else
         {
            new_sl = NormalizeDouble(price_now + effective_dist, _Digits);
            if(new_sl < cur_sl - point || cur_sl == 0)
               trade.PositionModify(ticket, new_sl, cur_tp);
         }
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
      if(HistoryDealGetInteger(ticket, DEAL_MAGIC) != InpMagic_Active) continue;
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
         PositionGetInteger(POSITION_MAGIC) == InpMagic_Active)
         count++;
   }
   return count;
}

//+------------------------------------------------------------------+
void CountDirections(int &buys, int &sells)
{
   buys = 0; sells = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic_Active) continue;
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
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic_Active) continue;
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
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic_Active) continue;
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
// Dashboard & Chart Overlay
//+------------------------------------------------------------------+
string g_dash_prefix = "XM9_";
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

   // Clean old trade level objects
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
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic_Active) continue;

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

   int total_rows = 4 + NUM_TF + 4;  // title + bal + pnl + sep + 4 TF rows + sep + global + atr + spread
   DashBG(total_rows);

   int r = 0;
   color cW = InpDashText;
   color cD = C'120,130,145';
   color cSep = C'50,65,85';

   // Row 0: Title
   DashRow("R0", "XauMartingale v10   Multi-TF", r++, 11, clrDeepSkyBlue);

   // Row 1: Balance / Equity
   double bal = AccountInfoDouble(ACCOUNT_BALANCE);
   double eq  = AccountInfoDouble(ACCOUNT_EQUITY);
   string ccy = AccountInfoString(ACCOUNT_CURRENCY);
   DashRow("R1", StringFormat("Bal %-10s  Eq %s %s",
      DoubleToString(bal, 0), DoubleToString(eq, 0), ccy), r++, 10, cW);

   // Row 2: P/L + Risk
   double pnl = eq - g_day_start_balance;
   double pct = g_day_start_balance > 0 ? pnl / g_day_start_balance * 100.0 : 0;
   bool g_hit = GlobalLossExceeded();
   string risk = g_hit ? "CIRCUIT!" : "OK";
   color r2clr = g_hit ? clrRed : (pnl >= 0 ? C'80,200,120' : clrTomato);
   DashRow("R2", StringFormat("P/L %+.0f (%+.2f%%)  Risk: %s", pnl, pct, risk), r++, 10, r2clr);

   // Row 3: separator
   DashRow("R3", "--------------------------------------", r++, 8, cSep);

   // Per-TF status rows
   int dir = GetMTFDirection();
   for(int t = 0; t < NUM_TF; t++)
   {
      ActivatePreset(t);
      int pos = CountMyPositions();
      int sig = dir != 0 ? CountEntrySignals(dir) : 0;
      int min_req = MathMin(InpMinEntry, CountEnabledIndicators());

      string dir_s = dir > 0 ? "BUY " : (dir < 0 ? "SELL" : "FLAT");
      string ind_s = "";
      if(P_ALL[t].use_rsi) ind_s += "R";
      if(P_ALL[t].use_stoch) ind_s += "S";
      if(P_ALL[t].use_cci) ind_s += "C";
      if(P_ALL[t].use_bb) ind_s += "B";

      color tclr = pos > 0 ? clrLimeGreen : (sig >= min_req && dir != 0 ? clrGoldenrod : cD);
      DashRow("T" + IntegerToString(t),
         StringFormat("%-3s [%s] %s  Sig %d/%d  Pos %d/%d",
            TF_NAME[t], ind_s, dir_s, sig, min_req, pos, InpMaxOrders),
         r++, 10, tclr);
   }

   // Row separator
   DashRow("R6", "--------------------------------------", r++, 8, cSep);

   // Global positions + spread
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
   // Global operations (run once per tick, before TF loop)
   UpdateAsianRange();
   UpdateDashboard();
   DrawAsianLines();
   DrawTradeLevels();

   MqlDateTime dt;
   TimeCurrent(dt);

   // Friday close: close ALL TF positions
   if(InpFridayClose && dt.day_of_week == 5 && dt.hour >= InpFridayHour)
   {
      for(int t = 0; t < NUM_TF; t++)
      {
         ActivatePreset(t);
         trade.SetExpertMagicNumber(InpMagic_Active);
         CloseAllPositions();
      }
      return;
   }

   if(!InTradingSession()) return;

   // Global circuit breaker: close ALL sibling positions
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

   // ATR shared across all TFs (from H1)
   double atr_val = GetATRValue();
   if(atr_val <= 0) return;

   // Loop all 4 TF presets
   bool tf_enabled[NUM_TF];
   tf_enabled[0] = InpEnable_M1;
   tf_enabled[1] = InpEnable_M15;
   tf_enabled[2] = InpEnable_M30;
   tf_enabled[3] = InpEnable_H1;

   // Debug: print once per hour to avoid spam
   static datetime s_last_debug = 0;
   bool do_debug = (TimeCurrent() - s_last_debug >= 3600);

   for(int t = 0; t < NUM_TF; t++)
   {
      if(!tf_enabled[t]) continue;
      ActivatePreset(t);
      trade.SetExpertMagicNumber(InpMagic_Active);

      // Per-TF trailing
      ManageTrailing();
      UpdateRecoveryLevel();

      // Per-TF daily loss check
      if(DailyLossExceeded()) { if(do_debug) { Print(TF_NAME[t], " BLOCKED: DailyLoss"); s_last_debug = TimeCurrent(); } continue; }

      // Per-TF order limit
      if(CountMyPositions() >= InpMaxOrders)
      {
         if(do_debug)
         {
            // Show stuck position details
            for(int p = PositionsTotal() - 1; p >= 0; p--)
            {
               if(PositionGetSymbol(p) != _Symbol) continue;
               if(PositionGetInteger(POSITION_MAGIC) != InpMagic_Active) continue;
               double pos_open  = PositionGetDouble(POSITION_PRICE_OPEN);
               double pos_sl    = PositionGetDouble(POSITION_SL);
               double pos_tp    = PositionGetDouble(POSITION_TP);
               double pos_vol   = PositionGetDouble(POSITION_VOLUME);
               double pos_pnl   = PositionGetDouble(POSITION_PROFIT);
               long   pos_type  = PositionGetInteger(POSITION_TYPE);
               datetime pos_time = (datetime)PositionGetInteger(POSITION_TIME);
               Print(TF_NAME[t], " POS: ", (pos_type==POSITION_TYPE_BUY?"BUY":"SELL"),
                     " open=", pos_open, " SL=", pos_sl, " TP=", pos_tp,
                     " vol=", pos_vol, " pnl=", pos_pnl,
                     " opened=", TimeToString(pos_time),
                     " age_hrs=", (int)((TimeCurrent()-pos_time)/3600));
            }
            Print(TF_NAME[t], " BLOCKED: MaxOrders ", CountMyPositions(), "/", InpMaxOrders,
                  " bid=", SymbolInfoDouble(_Symbol, SYMBOL_BID));
            s_last_debug = TimeCurrent();
         }
         continue;
      }

      // Per-TF min bars between entries
      if(InpMinBarsBetween > 0)
      {
         int period_sec = PeriodSeconds(TF_LIST[t]);
         if(period_sec > 0 && TimeCurrent() - g_last_entry_tf[t] < InpMinBarsBetween * period_sec)
         { if(do_debug) Print(TF_NAME[t], " BLOCKED: MinBars"); continue; }
      }

      if(IsNewsTime()) { if(do_debug) Print(TF_NAME[t], " BLOCKED: News"); continue; }
      if(!IsGoodSession()) { if(do_debug) Print(TF_NAME[t], " BLOCKED: Session"); continue; }
      if(InpChoppyFilter && EfficiencyRatio() < InpMinEfficiency) { if(do_debug) Print(TF_NAME[t], " BLOCKED: Choppy"); continue; }

      int direction = GetMTFDirection();
      if(direction == 0)
      {
         if(do_debug)
         {
            int d1 = ReadEMATrend(h_d1_ema_fast, h_d1_ema_slow);
            int h4 = ReadEMATrend(h_h4_ema_fast, h_h4_ema_slow);
            int h1 = ReadEMATrend(h_h1_ema_fast, h_h1_ema_slow);
            int m15 = ReadEMATrend(h_m15_ema_fast, h_m15_ema_slow);
            Print(TF_NAME[t], " BLOCKED: MTFDir=0 D1=", d1, " H4=", h4, " H1=", h1, " M15=", m15, " need=", InpMinHTF);
            s_last_debug = TimeCurrent();
         }
         continue;
      }

      int entry_signals = CountEntrySignals(direction);
      int min_req = MathMin(InpMinEntry, CountEnabledIndicators());
      if(min_req < 1) continue;
      if(entry_signals < min_req)
      {
         if(do_debug)
         {
            Print(TF_NAME[t], " BLOCKED: Signals=", entry_signals, "/", min_req, " dir=", direction);
            s_last_debug = TimeCurrent();
         }
         continue;
      }

      if(!DetectRecentSweep(direction)) continue;

      ENUM_SYMBOL_TRADE_MODE trade_mode = (ENUM_SYMBOL_TRADE_MODE)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_MODE);
      if(trade_mode != SYMBOL_TRADE_MODE_FULL) continue;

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

      if(direction > 0 && sell_count > 0) continue;
      if(direction < 0 && buy_count > 0) continue;

      double lot = CalcLot();
      double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
      double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      string comment = StringFormat("XM10 %s", TF_NAME[t]);

      if(direction > 0 && !InpOnlySell)
      {
         double sl = NormalizeDouble(ask - sl_dist, _Digits);
         double tp = NormalizeDouble(ask + tp_dist, _Digits);
         if(trade.Buy(lot, _Symbol, ask, sl, tp, comment))
         {
            Print(TF_NAME[t], " OPEN BUY: ask=", ask, " SL=", sl, " TP=", tp, " lot=", lot,
                  " sl_dist=", sl_dist, " tp_dist=", tp_dist, " atr=", atr_val);
            g_last_entry_tf[t] = TimeCurrent();
         }
         else
            Print(TF_NAME[t], " BUY FAILED: ", trade.ResultRetcodeDescription());
      }
      else if(direction < 0 && !InpOnlyBuy)
      {
         double sl = NormalizeDouble(bid + sl_dist, _Digits);
         double tp = NormalizeDouble(bid - tp_dist, _Digits);
         if(trade.Sell(lot, _Symbol, bid, sl, tp, comment))
         {
            Print(TF_NAME[t], " OPEN SELL: bid=", bid, " SL=", sl, " TP=", tp, " lot=", lot,
                  " sl_dist=", sl_dist, " tp_dist=", tp_dist, " atr=", atr_val);
            g_last_entry_tf[t] = TimeCurrent();
         }
         else
            Print(TF_NAME[t], " SELL FAILED: ", trade.ResultRetcodeDescription());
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
