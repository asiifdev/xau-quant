//+------------------------------------------------------------------+
//| XauM_MultiTF.mq5 — Unified Multi-TF Momentum Scalper v10         |
//| Combines M1, M15, M30, H1 engines in a single EA (attach once)   |
//| Shared HTF (D1/H4/H1/M15), ATR(H1), Global Risk & Dashboard      |
//+------------------------------------------------------------------+
#property copyright "xau-quant"
#property version   "10.99"
#property strict

#include <Trade\Trade.mqh>

//--- Input: Global & Shared Settings
input group "=== Global & Shared Risk ==="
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

//--- Input: TF Enable Toggles
input group "=== Timeframe Engines ==="
input bool     InpEnableM1       = true;     // Enable M1 engine
input bool     InpEnableM15      = true;     // Enable M15 engine
input bool     InpEnableM30      = true;     // Enable M30 engine
input bool     InpEnableH1       = true;     // Enable H1 engine

//--- Input: M1 Settings
input group "=== M1 Settings (Magic 88001) ==="
input int      M1_Magic          = 88001;    // M1 Magic number
input bool     M1_UseRSI         = true;     // M1 Use RSI
input bool     M1_UseStoch       = true;     // M1 Use Stochastic
input bool     M1_UseCCI         = true;     // M1 Use CCI
input bool     M1_UseBB          = true;     // M1 Use Bollinger Bands
input int      M1_RSI_Buy        = 65;       // M1 RSI buy threshold
input int      M1_RSI_Sell       = 35;       // M1 RSI sell threshold
input int      M1_Stoch_Buy      = 40;       // M1 Stoch buy threshold
input int      M1_Stoch_Sell     = 30;       // M1 Stoch sell threshold
input int      M1_CCI_Buy        = 0;        // M1 CCI buy threshold
input int      M1_CCI_Sell       = 0;        // M1 CCI sell threshold
input int      M1_MinHTF         = 2;        // M1 Min HTF agreement (of 3)
input int      M1_MinEntry       = 2;        // M1 Min entry signals
input double   M1_SL_ATR         = 2.0;      // M1 SL × ATR
input double   M1_TP_ATR         = 3.0;      // M1 TP × ATR
input double   M1_Trail_ATR      = 0.3;      // M1 Trail start × ATR
input double   M1_TrailDist_ATR  = 0.2;      // M1 Trail distance × ATR
input double   M1_BE_ATR         = 0.2;      // M1 BE trigger × ATR
input double   M1_BE_Lock_ATR    = 0.05;     // M1 BE lock × ATR
input bool     M1_UseLimitOrder  = false;    // M1 Use limit orders
input double   M1_LimitOffset    = 0.10;     // M1 Limit offset × ATR
input int      M1_LimitExpBars   = 3;        // M1 Limit expiration (bars)
input bool     M1_UseTrail       = true;     // M1 Enable trailing stop
input bool     M1_Breakeven      = true;     // M1 Enable breakeven
input bool     M1_SteppedTrail   = true;     // M1 Enable stepped trail
input bool     M1_SignalTrail    = true;     // M1 Enable signal trail
input bool     M1_DynamicTP      = true;     // M1 Enable dynamic TP
input double   M1_TP_ExtTrig     = 0.5;      // M1 TP ext trigger × ATR
input double   M1_TP_ExtStep     = 1.0;      // M1 TP ext step × ATR
input double   M1_TP_MaxMult     = 2.0;      // M1 Max TP cap mult
input int      M1_RiskPreset     = 7;        // M1 Risk preset (1-7)
input double   M1_MaxDailyLoss   = 6.0;      // M1 Max daily loss %
input int      M1_MaxOrders      = 1;        // M1 Max simultaneous orders
input int      M1_MinBarsBetween = 2;        // M1 Min bars between entries

//--- Input: M15 Settings
input group "=== M15 Settings (Magic 88015) ==="
input int      M15_Magic         = 88015;    // M15 Magic number
input bool     M15_UseRSI        = true;     // M15 Use RSI
input bool     M15_UseStoch      = true;     // M15 Use Stochastic
input bool     M15_UseCCI        = true;     // M15 Use CCI
input bool     M15_UseBB         = true;     // M15 Use Bollinger Bands
input int      M15_RSI_Buy       = 60;       // M15 RSI buy threshold
input int      M15_RSI_Sell      = 40;       // M15 RSI sell threshold
input int      M15_Stoch_Buy     = 60;       // M15 Stoch buy threshold
input int      M15_Stoch_Sell    = 40;       // M15 Stoch sell threshold
input int      M15_CCI_Buy       = 0;        // M15 CCI buy threshold
input int      M15_CCI_Sell      = 0;        // M15 CCI sell threshold
input int      M15_MinHTF        = 2;        // M15 Min HTF agreement (of 3)
input int      M15_MinEntry      = 4;        // M15 Min entry signals
input double   M15_SL_ATR        = 0.5;      // M15 SL × ATR
input double   M15_TP_ATR        = 3.5;      // M15 TP × ATR
input double   M15_Trail_ATR     = 0.9;      // M15 Trail start × ATR
input double   M15_TrailDist_ATR = 0.4;      // M15 Trail distance × ATR
input double   M15_BE_ATR        = 0.2;      // M15 BE trigger × ATR
input double   M15_BE_Lock_ATR   = 0.05;     // M15 BE lock × ATR
input bool     M15_UseLimitOrder = false;    // M15 Use limit orders
input double   M15_LimitOffset   = 0.15;     // M15 Limit offset × ATR
input int      M15_LimitExpBars  = 3;        // M15 Limit expiration (bars)
input bool     M15_UseTrail      = true;     // M15 Enable trailing stop
input bool     M15_Breakeven     = false;    // M15 Enable breakeven
input bool     M15_SteppedTrail  = true;     // M15 Enable stepped trail
input bool     M15_SignalTrail   = true;     // M15 Enable signal trail
input bool     M15_DynamicTP     = true;     // M15 Enable dynamic TP
input double   M15_TP_ExtTrig    = 0.5;      // M15 TP ext trigger × ATR
input double   M15_TP_ExtStep    = 1.5;      // M15 TP ext step × ATR
input double   M15_TP_MaxMult    = 2.0;      // M15 Max TP cap mult
input int      M15_RiskPreset    = 7;        // M15 Risk preset (1-7)
input double   M15_MaxDailyLoss  = 3.0;      // M15 Max daily loss %
input int      M15_MaxOrders     = 1;        // M15 Max simultaneous orders
input int      M15_MinBarsBetween= 1;        // M15 Min bars between entries

//--- Input: M30 Settings
input group "=== M30 Settings (Magic 88030) ==="
input int      M30_Magic         = 88030;    // M30 Magic number
input bool     M30_UseRSI        = true;     // M30 Use RSI
input bool     M30_UseStoch      = true;     // M30 Use Stochastic
input bool     M30_UseCCI        = true;     // M30 Use CCI
input bool     M30_UseBB         = true;     // M30 Use Bollinger Bands
input int      M30_RSI_Buy       = 65;       // M30 RSI buy threshold
input int      M30_RSI_Sell      = 45;       // M30 RSI sell threshold
input int      M30_Stoch_Buy     = 50;       // M30 Stoch buy threshold
input int      M30_Stoch_Sell    = 40;       // M30 Stoch sell threshold
input int      M30_CCI_Buy       = 0;        // M30 CCI buy threshold
input int      M30_CCI_Sell      = 0;        // M30 CCI sell threshold
input int      M30_MinHTF        = 1;        // M30 Min HTF agreement (of 3)
input int      M30_MinEntry      = 3;        // M30 Min entry signals
input double   M30_SL_ATR        = 1.0;      // M30 SL × ATR
input double   M30_TP_ATR        = 3.5;      // M30 TP × ATR
input double   M30_Trail_ATR     = 0.9;      // M30 Trail start × ATR
input double   M30_TrailDist_ATR = 0.6;      // M30 Trail distance × ATR
input double   M30_BE_ATR        = 0.6;      // M30 BE trigger × ATR
input double   M30_BE_Lock_ATR   = 0.05;     // M30 BE lock × ATR
input bool     M30_UseLimitOrder = false;    // M30 Use limit orders
input double   M30_LimitOffset   = 0.20;     // M30 Limit offset × ATR
input int      M30_LimitExpBars  = 3;        // M30 Limit expiration (bars)
input bool     M30_UseTrail      = true;     // M30 Enable trailing stop
input bool     M30_Breakeven     = false;    // M30 Enable breakeven
input bool     M30_SteppedTrail  = true;     // M30 Enable stepped trail
input bool     M30_SignalTrail   = true;     // M30 Enable signal trail
input bool     M30_DynamicTP     = true;     // M30 Enable dynamic TP
input double   M30_TP_ExtTrig    = 0.5;      // M30 TP ext trigger × ATR
input double   M30_TP_ExtStep    = 1.5;      // M30 TP ext step × ATR
input double   M30_TP_MaxMult    = 2.0;      // M30 Max TP cap mult
input int      M30_RiskPreset    = 6;        // M30 Risk preset (1-7)
input double   M30_MaxDailyLoss  = 6.0;      // M30 Max daily loss %
input int      M30_MaxOrders     = 1;        // M30 Max simultaneous orders
input int      M30_MinBarsBetween= 1;        // M30 Min bars between entries

//--- Input: H1 Settings
input group "=== H1 Settings (Magic 88060) ==="
input int      H1_Magic          = 88060;    // H1 Magic number
input bool     H1_UseRSI         = true;     // H1 Use RSI
input bool     H1_UseStoch       = true;     // H1 Use Stochastic
input bool     H1_UseCCI         = true;     // H1 Use CCI
input bool     H1_UseBB          = true;     // H1 Use Bollinger Bands
input int      H1_RSI_Buy        = 65;       // H1 RSI buy threshold
input int      H1_RSI_Sell       = 40;       // H1 RSI sell threshold
input int      H1_Stoch_Buy      = 40;       // H1 Stoch buy threshold
input int      H1_Stoch_Sell     = 50;       // H1 Stoch sell threshold
input int      H1_CCI_Buy        = 0;        // H1 CCI buy threshold
input int      H1_CCI_Sell       = 0;        // H1 CCI sell threshold
input int      H1_MinHTF         = 3;        // H1 Min HTF agreement (of 3)
input int      H1_MinEntry       = 4;        // H1 Min entry signals
input double   H1_SL_ATR         = 1.0;      // H1 SL × ATR
input double   H1_TP_ATR         = 2.5;      // H1 TP × ATR
input double   H1_Trail_ATR      = 0.9;      // H1 Trail start × ATR
input double   H1_TrailDist_ATR  = 0.6;      // H1 Trail distance × ATR
input double   H1_BE_ATR         = 0.2;      // H1 BE trigger × ATR
input double   H1_BE_Lock_ATR    = 0.05;     // H1 BE lock × ATR
input bool     H1_UseLimitOrder  = true;     // H1 Use limit orders
input double   H1_LimitOffset    = 0.10;     // H1 Limit offset × ATR
input int      H1_LimitExpBars   = 3;        // H1 Limit expiration (bars)
input bool     H1_UseTrail       = true;     // H1 Enable trailing stop
input bool     H1_Breakeven      = false;    // H1 Enable breakeven
input bool     H1_SteppedTrail   = true;     // H1 Enable stepped trail
input bool     H1_SignalTrail    = true;     // H1 Enable signal trail
input bool     H1_DynamicTP      = false;    // H1 Enable dynamic TP
input double   H1_TP_ExtTrig     = 0.5;      // H1 TP ext trigger × ATR
input double   H1_TP_ExtStep     = 1.0;      // H1 TP ext step × ATR
input double   H1_TP_MaxMult     = 2.0;      // H1 Max TP cap mult
input int      H1_RiskPreset     = 7;        // H1 Risk preset (1-7)
input double   H1_MaxDailyLoss   = 6.0;      // H1 Max daily loss %
input int      H1_MaxOrders      = 1;        // H1 Max simultaneous orders
input int      H1_MinBarsBetween = 3;        // H1 Min bars between entries
input bool     H1_SessionFilter  = false;    // H1 Session filter (London/NY)
input bool     H1_AsianRange     = true;     // H1 Asian range SL boost
input bool     H1_SweepFilter    = true;     // H1 Liquidity sweep filter
input bool     H1_ChoppyFilter   = true;     // H1 Choppy market filter
input bool     H1_NewsFilter     = true;     // H1 News calendar filter

//--- Input: Dashboard & Visual
input group "=== Dashboard & Visual ==="
input bool     InpShowDashboard  = true;
input bool     InpShowTradeLevels= true;
input color    InpDashBg         = C'19,28,42';
input color    InpDashText       = clrWhiteSmoke;
input int      InpDashX          = 16;
input int      InpDashY          = 26;

//--- Internal constants (shared)
int      InpBeginHour      = 0;
int      InpBeginMinute    = 0;
int      InpEndHour        = 23;
int      InpEndMinute      = 59;
int      InpD1_EMA_Fast    = 50;
int      InpD1_EMA_Slow    = 200;
int      InpH4_EMA_Fast    = 21;
int      InpH4_EMA_Slow    = 50;
int      InpH1_EMA_Fast    = 8;
int      InpH1_EMA_Slow    = 21;
int      InpH1_RSI         = 14;
int      InpH1_RSI_Bull    = 50;
int      InpH1_RSI_Bear    = 50;
int      InpM15_EMA_Fast   = 8;
int      InpM15_EMA_Slow   = 21;
int      InpRSI_Period     = 14;
int      InpStoch_K        = 14;
int      InpStoch_D        = 3;
int      InpStoch_Slow     = 3;
int      InpCCI_Period     = 14;
int      InpBB_Period      = 20;
double   InpBB_Dev         = 2.0;
int      InpATR_Period     = 14;
double   InpLot            = 0.0;
double   InpPercent        = 0.01;
double   InpBalanceStep    = 300.0;
bool     InpRecovery       = false;
double   InpMultiplier     = 2.0;
int      InpMaxLevel       = 4;
double   InpPartialClose_ATR = 0.0;
double   InpPartialPct     = 50.0;
int      InpAsianStartUTC  = 0;
int      InpAsianEndUTC    = 6;
int      InpBrokerUTCOff   = 2;
int      InpSweepLookback  = 12;
int      InpSwingStrength  = 3;
double   InpMinEfficiency  = 0.15;
int      InpEffLookback    = 12;
int      InpNewsBefore     = 30;
int      InpNewsAfter      = 30;
bool     InpNewsHigh       = true;
bool     InpNewsMedium     = false;
bool     InpShowAsianLines = false;
color    InpAsianHighClr   = clrDarkOrange;
color    InpAsianLowClr    = clrDeepSkyBlue;

//--- Per-TF Engine Structure
struct TfEngine
{
   // Identity & config
   string            label;
   ENUM_TIMEFRAMES   tf;
   bool              enabled;
   int               magic;
   bool              use_rsi;
   bool              use_stoch;
   bool              use_cci;
   bool              use_bb;
   int               rsi_buy;
   int               rsi_sell;
   int               stoch_buy;
   int               stoch_sell;
   int               cci_buy;
   int               cci_sell;
   int               min_htf;
   int               min_entry;
   double            sl_atr;
   double            tp_atr;
   double            trail_atr;
   double            trail_dist_atr;
   double            be_atr;
   double            be_lock_atr;
   bool              use_limit;
   double            limit_offset;
   int               limit_exp_bars;
   bool              use_trail;
   bool              breakeven;
   bool              stepped_trail;
   bool              signal_trail;
   bool              dynamic_tp;
   double            tp_ext_trig;
   double            tp_ext_step;
   double            tp_max_mult;
   int               risk_preset;
   double            max_daily_loss;
   int               max_orders;
   int               min_bars_between;
   bool              session_filter;
   bool              asian_range;
   bool              sweep_filter;
   bool              choppy_filter;
   bool              news_filter;

   // Indicator handles
   int               h_rsi;
   int               h_stoch;
   int               h_bb;
   int               h_cci;

   // Runtime state
   int               recovery_level;
   long              last_deal;
   datetime          last_entry_time;
   datetime          last_mtf_bar;
   int               cached_mtf_dir;
   int               cached_entry_str;
   datetime          last_debug;
};

#define NUM_TFS 4
// Execution order: H1 -> M30 -> M15 -> M1 (higher-conviction TFs get GlobalMaxPos priority)
TfEngine g_tf[NUM_TFS];

//--- Shared globals
CTrade         trade;
int            h_d1_ema_fast, h_d1_ema_slow;
int            h_h4_ema_fast, h_h4_ema_slow;
int            h_h1_ema_fast, h_h1_ema_slow, h_h1_rsi;
int            h_m15_ema_fast, h_m15_ema_slow;
int            h_atr;

double         g_day_start_balance = 0;
datetime       g_day_start_date = 0;

double         g_asian_high = 0;
double         g_asian_low = 0;
bool           g_asian_valid = false;
int            g_asian_day = 0;

ulong          g_partial_done_tickets[];
string         g_dash_prefix = "XMMTF_";
bool           g_dash_cleaned = false;

//+------------------------------------------------------------------+
void InitSlotConfig(int idx, string lbl, ENUM_TIMEFRAMES tf, bool en, int magic,
                    bool u_rsi, bool u_stoch, bool u_cci, bool u_bb,
                    int r_buy, int r_sell, int s_buy, int s_sell, int c_buy, int c_sell,
                    int min_htf, int min_ent, double sl, double tp,
                    double tr_s, double tr_d, double be_t, double be_l,
                    bool u_lim, double lim_off, int lim_exp,
                    bool u_tr, bool u_be, bool u_step, bool u_sig, bool u_dtp,
                    double dtp_trig, double dtp_step, double dtp_max,
                    int risk_p, double max_dl, int max_ord, int min_bars,
                    bool sess_f, bool asia_f, bool sweep_f, bool choppy_f, bool news_f)
{
   g_tf[idx].label            = lbl;
   g_tf[idx].tf               = tf;
   g_tf[idx].enabled          = en;
   g_tf[idx].magic            = magic;
   g_tf[idx].use_rsi          = u_rsi;
   g_tf[idx].use_stoch        = u_stoch;
   g_tf[idx].use_cci          = u_cci;
   g_tf[idx].use_bb           = u_bb;
   g_tf[idx].rsi_buy          = r_buy;
   g_tf[idx].rsi_sell         = r_sell;
   g_tf[idx].stoch_buy        = s_buy;
   g_tf[idx].stoch_sell       = s_sell;
   g_tf[idx].cci_buy          = c_buy;
   g_tf[idx].cci_sell         = c_sell;
   g_tf[idx].min_htf          = min_htf;
   g_tf[idx].min_entry        = min_ent;
   g_tf[idx].sl_atr           = sl;
   g_tf[idx].tp_atr           = tp;
   g_tf[idx].trail_atr        = tr_s;
   g_tf[idx].trail_dist_atr   = tr_d;
   g_tf[idx].be_atr           = be_t;
   g_tf[idx].be_lock_atr      = be_l;
   g_tf[idx].use_limit        = u_lim;
   g_tf[idx].limit_offset     = lim_off;
   g_tf[idx].limit_exp_bars   = lim_exp;
   g_tf[idx].use_trail        = u_tr;
   g_tf[idx].breakeven        = u_be;
   g_tf[idx].stepped_trail    = u_step;
   g_tf[idx].signal_trail     = u_sig;
   g_tf[idx].dynamic_tp       = u_dtp;
   g_tf[idx].tp_ext_trig      = dtp_trig;
   g_tf[idx].tp_ext_step      = dtp_step;
   g_tf[idx].tp_max_mult      = dtp_max;
   g_tf[idx].risk_preset      = risk_p;
   g_tf[idx].max_daily_loss   = max_dl;
   g_tf[idx].max_orders       = max_ord;
   g_tf[idx].min_bars_between = min_bars;
   g_tf[idx].session_filter   = sess_f;
   g_tf[idx].asian_range      = asia_f;
   g_tf[idx].sweep_filter     = sweep_f;
   g_tf[idx].choppy_filter    = choppy_f;
   g_tf[idx].news_filter      = news_f;

   g_tf[idx].h_rsi            = INVALID_HANDLE;
   g_tf[idx].h_stoch          = INVALID_HANDLE;
   g_tf[idx].h_bb             = INVALID_HANDLE;
   g_tf[idx].h_cci            = INVALID_HANDLE;
   g_tf[idx].recovery_level   = 0;
   g_tf[idx].last_deal        = 0;
   g_tf[idx].last_entry_time  = 0;
   g_tf[idx].last_mtf_bar     = 0;
   g_tf[idx].cached_mtf_dir   = 0;
   g_tf[idx].cached_entry_str = 0;
   g_tf[idx].last_debug       = 0;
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

   // Shared HTF handles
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

   // Slot 0: H1
   InitSlotConfig(0, "H1", PERIOD_H1, InpEnableH1, H1_Magic,
                  H1_UseRSI, H1_UseStoch, H1_UseCCI, H1_UseBB,
                  H1_RSI_Buy, H1_RSI_Sell, H1_Stoch_Buy, H1_Stoch_Sell, H1_CCI_Buy, H1_CCI_Sell,
                  H1_MinHTF, H1_MinEntry, H1_SL_ATR, H1_TP_ATR,
                  H1_Trail_ATR, H1_TrailDist_ATR, H1_BE_ATR, H1_BE_Lock_ATR,
                  H1_UseLimitOrder, H1_LimitOffset, H1_LimitExpBars,
                  H1_UseTrail, H1_Breakeven, H1_SteppedTrail, H1_SignalTrail, H1_DynamicTP,
                  H1_TP_ExtTrig, H1_TP_ExtStep, H1_TP_MaxMult,
                  H1_RiskPreset, H1_MaxDailyLoss, H1_MaxOrders, H1_MinBarsBetween,
                  H1_SessionFilter, H1_AsianRange, H1_SweepFilter, H1_ChoppyFilter, H1_NewsFilter);

   // Slot 1: M30
   InitSlotConfig(1, "M30", PERIOD_M30, InpEnableM30, M30_Magic,
                  M30_UseRSI, M30_UseStoch, M30_UseCCI, M30_UseBB,
                  M30_RSI_Buy, M30_RSI_Sell, M30_Stoch_Buy, M30_Stoch_Sell, M30_CCI_Buy, M30_CCI_Sell,
                  M30_MinHTF, M30_MinEntry, M30_SL_ATR, M30_TP_ATR,
                  M30_Trail_ATR, M30_TrailDist_ATR, M30_BE_ATR, M30_BE_Lock_ATR,
                  M30_UseLimitOrder, M30_LimitOffset, M30_LimitExpBars,
                  M30_UseTrail, M30_Breakeven, M30_SteppedTrail, M30_SignalTrail, M30_DynamicTP,
                  M30_TP_ExtTrig, M30_TP_ExtStep, M30_TP_MaxMult,
                  M30_RiskPreset, M30_MaxDailyLoss, M30_MaxOrders, M30_MinBarsBetween,
                  false, false, false, false, false);

   // Slot 2: M15
   InitSlotConfig(2, "M15", PERIOD_M15, InpEnableM15, M15_Magic,
                  M15_UseRSI, M15_UseStoch, M15_UseCCI, M15_UseBB,
                  M15_RSI_Buy, M15_RSI_Sell, M15_Stoch_Buy, M15_Stoch_Sell, M15_CCI_Buy, M15_CCI_Sell,
                  M15_MinHTF, M15_MinEntry, M15_SL_ATR, M15_TP_ATR,
                  M15_Trail_ATR, M15_TrailDist_ATR, M15_BE_ATR, M15_BE_Lock_ATR,
                  M15_UseLimitOrder, M15_LimitOffset, M15_LimitExpBars,
                  M15_UseTrail, M15_Breakeven, M15_SteppedTrail, M15_SignalTrail, M15_DynamicTP,
                  M15_TP_ExtTrig, M15_TP_ExtStep, M15_TP_MaxMult,
                  M15_RiskPreset, M15_MaxDailyLoss, M15_MaxOrders, M15_MinBarsBetween,
                  false, false, false, false, false);

   // Slot 3: M1
   InitSlotConfig(3, "M1", PERIOD_M1, InpEnableM1, M1_Magic,
                  M1_UseRSI, M1_UseStoch, M1_UseCCI, M1_UseBB,
                  M1_RSI_Buy, M1_RSI_Sell, M1_Stoch_Buy, M1_Stoch_Sell, M1_CCI_Buy, M1_CCI_Sell,
                  M1_MinHTF, M1_MinEntry, M1_SL_ATR, M1_TP_ATR,
                  M1_Trail_ATR, M1_TrailDist_ATR, M1_BE_ATR, M1_BE_Lock_ATR,
                  M1_UseLimitOrder, M1_LimitOffset, M1_LimitExpBars,
                  M1_UseTrail, M1_Breakeven, M1_SteppedTrail, M1_SignalTrail, M1_DynamicTP,
                  M1_TP_ExtTrig, M1_TP_ExtStep, M1_TP_MaxMult,
                  M1_RiskPreset, M1_MaxDailyLoss, M1_MaxOrders, M1_MinBarsBetween,
                  false, false, false, false, false);

   for(int i = 0; i < NUM_TFS; i++)
   {
      if(!g_tf[i].enabled) continue;
      g_tf[i].h_rsi   = iRSI(_Symbol, g_tf[i].tf, InpRSI_Period, PRICE_CLOSE);
      g_tf[i].h_stoch = iStochastic(_Symbol, g_tf[i].tf, InpStoch_K, InpStoch_D, InpStoch_Slow, MODE_SMA, STO_LOWHIGH);
      g_tf[i].h_bb    = iBands(_Symbol, g_tf[i].tf, InpBB_Period, 0, InpBB_Dev, PRICE_CLOSE);
      g_tf[i].h_cci   = iCCI(_Symbol, g_tf[i].tf, InpCCI_Period, PRICE_TYPICAL);

      if(g_tf[i].h_rsi == INVALID_HANDLE || g_tf[i].h_stoch == INVALID_HANDLE ||
         g_tf[i].h_bb == INVALID_HANDLE || g_tf[i].h_cci == INVALID_HANDLE)
         return INIT_FAILED;
   }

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

   for(int i = 0; i < NUM_TFS; i++)
   {
      if(g_tf[i].h_rsi   != INVALID_HANDLE) IndicatorRelease(g_tf[i].h_rsi);
      if(g_tf[i].h_stoch != INVALID_HANDLE) IndicatorRelease(g_tf[i].h_stoch);
      if(g_tf[i].h_bb    != INVALID_HANDLE) IndicatorRelease(g_tf[i].h_bb);
      if(g_tf[i].h_cci   != INVALID_HANDLE) IndicatorRelease(g_tf[i].h_cci);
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
bool IsNewsTime(bool news_filter)
{
   if(!news_filter) return false;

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
int GetMTFDirection(int min_htf)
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

   if(agree_count >= min_htf) return d1_trend;
   return 0;
}

//+------------------------------------------------------------------+
int CountEntrySignals(const TfEngine &s, int direction)
{
   double rsi[], stoch_k[], stoch_d[];
   double bb_upper[], bb_lower[], bb_mid[], cci[];

   ArraySetAsSeries(rsi, true);
   ArraySetAsSeries(stoch_k, true); ArraySetAsSeries(stoch_d, true);
   ArraySetAsSeries(bb_upper, true); ArraySetAsSeries(bb_lower, true);
   ArraySetAsSeries(bb_mid, true);
   ArraySetAsSeries(cci, true);

   if(s.use_rsi && CopyBuffer(s.h_rsi, 0, 0, 3, rsi) < 3) return 0;
   if(s.use_stoch && CopyBuffer(s.h_stoch, 0, 0, 3, stoch_k) < 3) return 0;
   if(s.use_stoch && CopyBuffer(s.h_stoch, 1, 0, 3, stoch_d) < 3) return 0;
   if(s.use_bb && CopyBuffer(s.h_bb, 1, 0, 3, bb_upper) < 3) return 0;
   if(s.use_bb && CopyBuffer(s.h_bb, 2, 0, 3, bb_lower) < 3) return 0;
   if(s.use_bb && CopyBuffer(s.h_bb, 0, 0, 3, bb_mid) < 3) return 0;
   if(s.use_cci && CopyBuffer(s.h_cci, 0, 0, 3, cci) < 3) return 0;

   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   int confirm = 0;

   if(direction > 0)
   {
      if(s.use_rsi && rsi[1] > s.rsi_buy) confirm++;
      if(s.use_stoch && stoch_k[1] > s.stoch_buy) confirm++;
      if(s.use_cci && cci[1] > s.cci_buy) confirm++;
      if(s.use_bb && bid > bb_mid[1]) confirm++;
   }
   else
   {
      if(s.use_rsi && rsi[1] < s.rsi_sell) confirm++;
      if(s.use_stoch && stoch_k[1] < s.stoch_sell) confirm++;
      if(s.use_cci && cci[1] < s.cci_sell) confirm++;
      if(s.use_bb && bid < bb_mid[1]) confirm++;
   }

   return confirm;
}

int CountEnabledIndicators(const TfEngine &s)
{
   int n = 0;
   if(s.use_rsi) n++;
   if(s.use_stoch) n++;
   if(s.use_cci) n++;
   if(s.use_bb) n++;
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
double CalcLot(TfEngine &s)
{
   double balance_usd = BalanceInUSD();
   double lot = InpLot;

   if(lot <= 0)
   {
      double step_balance = InpBalanceStep;
      if(s.risk_preset >= 1 && s.risk_preset <= 7)
      {
         double presets[] = {0, 150, 300, 500, 750, 1000, 2000, 2500};
         step_balance = presets[s.risk_preset];
      }
      if(step_balance > 0)
         lot = MathFloor(balance_usd / step_balance) * InpPercent;
      if(lot < InpPercent) lot = InpPercent;
   }

   if(InpRecovery && s.recovery_level > 0)
   {
      for(int i = 0; i < s.recovery_level; i++)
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
         s.recovery_level = 0;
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

bool IsGoodSession(bool session_filter)
{
   if(!session_filter) return true;
   int mask = GetSessionMask();
   return (mask & 6) != 0;
}

void UpdateAsianRange()
{
   bool any_asian = false;
   for(int i = 0; i < NUM_TFS; i++)
      if(g_tf[i].enabled && g_tf[i].asian_range) { any_asian = true; break; }
   if(!any_asian) return;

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

bool PriceNearAsianLevel(int direction, bool asian_range)
{
   if(!asian_range || !g_asian_valid) return false;
   double atr = GetATRValue();
   if(atr <= 0) return false;
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double threshold = atr * 0.3;

   if(direction > 0 && MathAbs(bid - g_asian_low) < threshold) return true;
   if(direction < 0 && MathAbs(bid - g_asian_high) < threshold) return true;
   return false;
}

bool DetectRecentSweep(ENUM_TIMEFRAMES tf, int direction, bool sweep_filter)
{
   if(!sweep_filter) return true;

   double highs[], lows[], opens[], closes[];
   int bars = InpSweepLookback + InpSwingStrength * 2 + 10;
   int actual = MathMin(Bars(_Symbol, tf), bars);
   if(CopyHigh(_Symbol, tf, 1, actual, highs) < actual) return true;
   if(CopyLow(_Symbol, tf, 1, actual, lows) < actual) return true;
   if(CopyOpen(_Symbol, tf, 1, actual, opens) < actual) return true;
   if(CopyClose(_Symbol, tf, 1, actual, closes) < actual) return true;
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

double EfficiencyRatio(ENUM_TIMEFRAMES tf, bool choppy_filter)
{
   if(!choppy_filter) return 1.0;
   double closes[];
   int need = InpEffLookback + 2;
   if(CopyClose(_Symbol, tf, 1, need, closes) < need) return 1.0;
   ArraySetAsSeries(closes, true);

   double traveled = 0;
   for(int i = 0; i < InpEffLookback; i++)
      traveled += MathAbs(closes[i] - closes[i+1]);

   if(traveled < _Point * 0.01) return 0;
   return MathAbs(closes[0] - closes[InpEffLookback]) / traveled;
}

//+------------------------------------------------------------------+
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

void ManageTrailing(TfEngine &s, double atr_val)
{
   bool has_my_pos = false;
   for(int k = PositionsTotal() - 1; k >= 0; k--)
   {
      if(PositionGetSymbol(k) == _Symbol && PositionGetInteger(POSITION_MAGIC) == s.magic)
      {
         has_my_pos = true;
         break;
      }
   }
   if(!has_my_pos) return;

   double point       = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double stops_pts   = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL);
   double freeze_pts  = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_FREEZE_LEVEL);
   double min_stop    = MathMax(stops_pts, 1.0) * point;
   double freeze_dist = freeze_pts * point;

   double trail_start     = atr_val * s.trail_atr;
   double trail_dist      = atr_val * s.trail_dist_atr;
   double be_trigger      = atr_val * s.be_atr;
   double be_lock         = atr_val * s.be_lock_atr;
   double partial_trigger = atr_val * InpPartialClose_ATR;

   if(s.signal_trail || s.dynamic_tp)
   {
      datetime cur_bar = iTime(_Symbol, s.tf, 0);
      if(cur_bar != s.last_mtf_bar)
      {
         s.last_mtf_bar = cur_bar;
         s.cached_mtf_dir = GetMTFDirection(s.min_htf);
         s.cached_entry_str = (s.cached_mtf_dir != 0) ? CountEntrySignals(s, s.cached_mtf_dir) : 0;
      }
   }
   int mtf_dir = s.cached_mtf_dir;
   int entry_str = s.cached_entry_str;

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != s.magic) continue;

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

      // 1. Signal flip early exit ONLY when DynamicTP is off
      if(s.signal_trail && !s.dynamic_tp && profit > 0)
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
      if(s.breakeven && be_trigger > 0 && profit >= be_trigger)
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
      if(s.use_trail && profit >= trail_start)
      {
         double effective_dist = trail_dist;

         if(s.signal_trail)
         {
            bool pos_is_buy = (type == POSITION_TYPE_BUY);
            bool signal_supports = (pos_is_buy && mtf_dir > 0) || (!pos_is_buy && mtf_dir < 0);
            bool signal_neutral = (mtf_dir == 0);

            if(signal_supports && entry_str >= s.min_entry)
               effective_dist = trail_dist * 1.2;
            else if(signal_supports && entry_str >= 2)
               effective_dist = trail_dist;
            else if(signal_neutral)
               effective_dist = atr_val * 0.15;
         }

         if(s.stepped_trail)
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

      // 5. SL-Anchored Dynamic TP Extension
      if(s.dynamic_tp && cur_tp > 0 && s.tp_ext_step > 0)
      {
         bool pos_is_buy = (type == POSITION_TYPE_BUY);
         double max_tp_dist = atr_val * s.tp_atr * MathMax(s.tp_max_mult, 1.0);

         bool sl_in_profit = pos_is_buy ? (target_sl > open_price + point) : (target_sl > 0 && target_sl < open_price - point);
         if(sl_in_profit)
         {
            double proj_dist = atr_val * (s.tp_atr + s.tp_ext_step);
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

         bool signal_supports = (pos_is_buy && mtf_dir > 0) || (!pos_is_buy && mtf_dir < 0);
         if(signal_supports && entry_str >= 2 && s.tp_ext_trig > 0)
         {
            if(pos_is_buy)
            {
               double rem_tp = target_tp - bid;
               if(rem_tp > 0 && rem_tp <= atr_val * s.tp_ext_trig)
               {
                  double ext_tp = NormalizeDouble(target_tp + atr_val * s.tp_ext_step, _Digits);
                  double cap_tp = NormalizeDouble(open_price + max_tp_dist, _Digits);
                  if(ext_tp > cap_tp) ext_tp = cap_tp;
                  if(ext_tp >= ask + min_stop && ext_tp > target_tp + point)
                     target_tp = ext_tp;
               }
            }
            else
            {
               double rem_tp = ask - target_tp;
               if(rem_tp > 0 && rem_tp <= atr_val * s.tp_ext_trig)
               {
                  double ext_tp = NormalizeDouble(target_tp - atr_val * s.tp_ext_step, _Digits);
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
void UpdateRecoveryLevel(TfEngine &s)
{
   if(!InpRecovery) return;

   HistorySelect(TimeCurrent() - 86400 * 2, TimeCurrent());
   int total = HistoryDealsTotal();

   for(int i = total - 1; i >= 0; i--)
   {
      ulong ticket = HistoryDealGetTicket(i);
      if(ticket == 0) continue;
      if(HistoryDealGetInteger(ticket, DEAL_MAGIC) != s.magic) continue;
      if(HistoryDealGetInteger(ticket, DEAL_ENTRY) != DEAL_ENTRY_OUT) continue;
      if((long)ticket == s.last_deal) break;

      s.last_deal = (long)ticket;
      double profit = HistoryDealGetDouble(ticket, DEAL_PROFIT) +
                      HistoryDealGetDouble(ticket, DEAL_SWAP) +
                      HistoryDealGetDouble(ticket, DEAL_COMMISSION);

      if(profit >= 0)
         s.recovery_level = 0;
      else
         s.recovery_level = MathMin(s.recovery_level + 1, InpMaxLevel);
      break;
   }
}

//+------------------------------------------------------------------+
int CountSlotPositions(int magic)
{
   int count = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) == _Symbol &&
         PositionGetInteger(POSITION_MAGIC) == magic)
         count++;
   }
   return count;
}

int CountSlotPendingOrders(int magic)
{
   int count = 0;
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong ticket = OrderGetTicket(i);
      if(ticket == 0) continue;
      if(OrderGetString(ORDER_SYMBOL) == _Symbol &&
         OrderGetInteger(ORDER_MAGIC) == magic)
         count++;
   }
   return count;
}

void CancelPendingDirection(int magic, ENUM_ORDER_TYPE otype)
{
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong ticket = OrderGetTicket(i);
      if(ticket == 0) continue;
      if(OrderGetString(ORDER_SYMBOL) != _Symbol) continue;
      if(OrderGetInteger(ORDER_MAGIC) != magic) continue;
      if((ENUM_ORDER_TYPE)OrderGetInteger(ORDER_TYPE) == otype)
         trade.OrderDelete(ticket);
   }
}

void CountDirections(int magic, int &buys, int &sells)
{
   buys = 0; sells = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != magic) continue;
      if(PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY) buys++;
      else sells++;
   }
}

void CloseDirection(int magic, long dir)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != magic) continue;
      if(PositionGetInteger(POSITION_TYPE) != dir) continue;
      trade.PositionClose(PositionGetInteger(POSITION_TICKET));
   }
}

void CloseAllPositions()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(IsSiblingMagic(PositionGetInteger(POSITION_MAGIC)))
         trade.PositionClose(PositionGetInteger(POSITION_TICKET));
   }
}

//+------------------------------------------------------------------+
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

bool DailyLossExceeded(double max_daily_loss)
{
   if(max_daily_loss <= 0) return false;
   UpdateDayBalance();
   if(g_day_start_balance <= 0) return false;
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   double loss_pct = (g_day_start_balance - equity) / g_day_start_balance * 100.0;
   return (loss_pct >= max_daily_loss);
}

bool IsSiblingMagic(long magic)
{
   return (magic >= InpMagicBase && magic < InpMagicBase + 100);
}

int CountGlobalPositions()
{
   int count = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(IsSiblingMagic(PositionGetInteger(POSITION_MAGIC))) count++;
   }
   return count;
}

bool GlobalLossExceeded()
{
   if(InpGlobalMaxLoss <= 0) return false;
   UpdateDayBalance();
   if(g_day_start_balance <= 0) return false;
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   double loss_pct = (g_day_start_balance - equity) / g_day_start_balance * 100.0;
   return (loss_pct >= InpGlobalMaxLoss);
}

bool GlobalPositionsFull()
{
   if(InpGlobalMaxPos <= 0) return false;
   return (CountGlobalPositions() >= InpGlobalMaxPos);
}

//+------------------------------------------------------------------+
// Dashboard
//+------------------------------------------------------------------+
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
   ObjectSetInteger(0, name, OBJPROP_XSIZE, 420);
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
      if(!IsSiblingMagic(PositionGetInteger(POSITION_MAGIC))) continue;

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
   if(MQLInfoInteger(MQL_TESTER)) return;
   CleanupOldDash();

   UpdateDayBalance();
   int total_rows = 11;
   DashBG(total_rows);

   int r = 0;
   color cW = InpDashText;
   color cD = C'120,130,145';
   color cSep = C'50,65,85';

   DashRow("R0", "XauM v10.99  Multi-TF Unified", r++, 11, clrDeepSkyBlue);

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

   DashRow("R3", "----------------------------------------", r++, 8, cSep);

   // Display order: M1, M15, M30, H1 (indices 3, 2, 1, 0)
   int disp_order[NUM_TFS] = {3, 2, 1, 0};
   for(int k = 0; k < NUM_TFS; k++)
   {
      int idx = disp_order[k];
      string key = "T" + IntegerToString(k);
      if(!g_tf[idx].enabled)
      {
         DashRow(key, StringFormat("%-3s [OFF]", g_tf[idx].label), r++, 10, cD);
         continue;
      }

      int dir = GetMTFDirection(g_tf[idx].min_htf);
      int pos = CountSlotPositions(g_tf[idx].magic);
      int sig = dir != 0 ? CountEntrySignals(g_tf[idx], dir) : 0;
      int min_req = MathMin(g_tf[idx].min_entry, CountEnabledIndicators(g_tf[idx]));
      string dir_s = dir > 0 ? "BUY " : (dir < 0 ? "SELL" : "FLAT");

      string ind_s = "";
      if(g_tf[idx].use_rsi) ind_s += "R";
      if(g_tf[idx].use_stoch) ind_s += "S";
      if(g_tf[idx].use_cci) ind_s += "C";
      if(g_tf[idx].use_bb) ind_s += "B";

      color tclr = pos > 0 ? clrLimeGreen : (sig >= min_req && dir != 0 ? clrGoldenrod : cD);
      DashRow(key,
         StringFormat("%-3s [%s] %s Sig %d/%d Pos %d/%d",
            g_tf[idx].label, ind_s, dir_s, sig, min_req, pos, g_tf[idx].max_orders),
         r++, 10, tclr);
   }

   DashRow("R6", "----------------------------------------", r++, 8, cSep);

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
void ProcessSlot(TfEngine &s, double atr_val)
{
   if(!s.enabled) return;

   trade.SetExpertMagicNumber(s.magic);

   ManageTrailing(s, atr_val);
   UpdateRecoveryLevel(s);

   if(GlobalPositionsFull()) return;

   bool do_debug = (TimeCurrent() - s.last_debug >= 3600);

   if(DailyLossExceeded(s.max_daily_loss))
   {
      if(do_debug) { Print(s.label, " BLOCKED: DailyLoss"); s.last_debug = TimeCurrent(); }
      return;
   }

   if(CountSlotPositions(s.magic) + CountSlotPendingOrders(s.magic) >= s.max_orders)
   {
      if(do_debug)
      {
         Print(s.label, " BLOCKED: MaxOrders ", CountSlotPositions(s.magic), "/", s.max_orders);
         s.last_debug = TimeCurrent();
      }
      return;
   }

   if(s.min_bars_between > 0)
   {
      int period_sec = PeriodSeconds(s.tf);
      if(period_sec > 0 && TimeCurrent() - s.last_entry_time < s.min_bars_between * period_sec)
      {
         if(do_debug) { Print(s.label, " BLOCKED: MinBars"); s.last_debug = TimeCurrent(); }
         return;
      }
   }

   if(IsNewsTime(s.news_filter))
   {
      if(do_debug) { Print(s.label, " BLOCKED: News"); s.last_debug = TimeCurrent(); }
      return;
   }
   if(!IsGoodSession(s.session_filter))
   {
      if(do_debug) { Print(s.label, " BLOCKED: Session"); s.last_debug = TimeCurrent(); }
      return;
   }
   if(s.choppy_filter && EfficiencyRatio(s.tf, s.choppy_filter) < InpMinEfficiency)
   {
      if(do_debug) { Print(s.label, " BLOCKED: Choppy"); s.last_debug = TimeCurrent(); }
      return;
   }

   int direction = GetMTFDirection(s.min_htf);
   if(direction == 0)
   {
      if(do_debug)
      {
         int d1 = ReadEMATrend(h_d1_ema_fast, h_d1_ema_slow);
         int h4 = ReadEMATrend(h_h4_ema_fast, h_h4_ema_slow);
         int h1 = ReadEMATrend(h_h1_ema_fast, h_h1_ema_slow);
         int m15 = ReadEMATrend(h_m15_ema_fast, h_m15_ema_slow);
         Print(s.label, " BLOCKED: MTFDir=0 D1=", d1, " H4=", h4, " H1=", h1, " M15=", m15, " need=", s.min_htf);
         s.last_debug = TimeCurrent();
      }
      return;
   }

   int entry_signals = CountEntrySignals(s, direction);
   int min_req = MathMin(s.min_entry, CountEnabledIndicators(s));
   if(min_req < 1) return;
   if(entry_signals < min_req)
   {
      if(do_debug)
      {
         Print(s.label, " BLOCKED: Signals=", entry_signals, "/", min_req, " dir=", direction);
         s.last_debug = TimeCurrent();
      }
      return;
   }

   if(!DetectRecentSweep(s.tf, direction, s.sweep_filter))
   {
      if(do_debug) { Print(s.label, " BLOCKED: Sweep"); s.last_debug = TimeCurrent(); }
      return;
   }

   ENUM_SYMBOL_TRADE_MODE trade_mode = (ENUM_SYMBOL_TRADE_MODE)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_MODE);
   if(trade_mode != SYMBOL_TRADE_MODE_FULL) return;

   double sl_dist = atr_val * s.sl_atr;
   double tp_dist = atr_val * s.tp_atr;
   if(PriceNearAsianLevel(direction, s.asian_range)) sl_dist *= 0.8;

   int buy_count = 0, sell_count = 0;
   CountDirections(s.magic, buy_count, sell_count);

   if(InpCloseOnFlip)
   {
      if(direction > 0 && sell_count > 0) CloseDirection(s.magic, POSITION_TYPE_SELL);
      if(direction < 0 && buy_count > 0) CloseDirection(s.magic, POSITION_TYPE_BUY);
      CountDirections(s.magic, buy_count, sell_count);
   }

   if(direction > 0 && sell_count > 0) return;
   if(direction < 0 && buy_count > 0) return;

   double lot = CalcLot(s);
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double min_stop = MathMax((double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL), 1.0) * point;
   string comment = "XM10 " + s.label;

   if(InpCloseOnFlip)
   {
      if(direction > 0) CancelPendingDirection(s.magic, ORDER_TYPE_SELL_LIMIT);
      if(direction < 0) CancelPendingDirection(s.magic, ORDER_TYPE_BUY_LIMIT);
   }

   ENUM_ORDER_TYPE_TIME exp_type = (s.limit_exp_bars > 0) ? ORDER_TIME_SPECIFIED : ORDER_TIME_GTC;
   datetime exp_time = (s.limit_exp_bars > 0) ? (TimeCurrent() + s.limit_exp_bars * PeriodSeconds(s.tf)) : 0;
   double limit_off = MathMax(atr_val * s.limit_offset, min_stop);

   if(direction > 0 && !InpOnlySell)
   {
      if(s.use_limit)
      {
         double entry_px = NormalizeDouble(ask - limit_off, _Digits);
         double sl = NormalizeDouble(entry_px - sl_dist, _Digits);
         double tp = NormalizeDouble(entry_px + tp_dist, _Digits);
         if(trade.BuyLimit(lot, entry_px, _Symbol, sl, tp, exp_type, exp_time, comment))
         {
            Print(s.label, " BUY LIMIT: px=", entry_px, " SL=", sl, " TP=", tp, " lot=", lot);
            s.last_entry_time = TimeCurrent();
         }
         else
            Print(s.label, " BUY LIMIT FAILED: ", trade.ResultRetcodeDescription());
      }
      else
      {
         double sl = NormalizeDouble(ask - sl_dist, _Digits);
         double tp = NormalizeDouble(ask + tp_dist, _Digits);
         if(trade.Buy(lot, _Symbol, ask, sl, tp, comment))
         {
            Print(s.label, " OPEN BUY: ask=", ask, " SL=", sl, " TP=", tp, " lot=", lot);
            s.last_entry_time = TimeCurrent();
         }
         else
            Print(s.label, " BUY FAILED: ", trade.ResultRetcodeDescription());
      }
   }
   else if(direction < 0 && !InpOnlyBuy)
   {
      if(s.use_limit)
      {
         double entry_px = NormalizeDouble(bid + limit_off, _Digits);
         double sl = NormalizeDouble(entry_px + sl_dist, _Digits);
         double tp = NormalizeDouble(entry_px - tp_dist, _Digits);
         if(trade.SellLimit(lot, entry_px, _Symbol, sl, tp, exp_type, exp_time, comment))
         {
            Print(s.label, " SELL LIMIT: px=", entry_px, " SL=", sl, " TP=", tp, " lot=", lot);
            s.last_entry_time = TimeCurrent();
         }
         else
            Print(s.label, " SELL LIMIT FAILED: ", trade.ResultRetcodeDescription());
      }
      else
      {
         double sl = NormalizeDouble(bid + sl_dist, _Digits);
         double tp = NormalizeDouble(bid - tp_dist, _Digits);
         if(trade.Sell(lot, _Symbol, bid, sl, tp, comment))
         {
            Print(s.label, " OPEN SELL: bid=", bid, " SL=", sl, " TP=", tp, " lot=", lot);
            s.last_entry_time = TimeCurrent();
         }
         else
            Print(s.label, " SELL FAILED: ", trade.ResultRetcodeDescription());
      }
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
      CloseAllPositions();
      return;
   }

   double spread = SymbolInfoInteger(_Symbol, SYMBOL_SPREAD);
   if(spread > InpMaxSpread) return;

   double atr_val = GetATRValue();
   if(atr_val <= 0) return;

   for(int i = 0; i < NUM_TFS; i++)
      ProcessSlot(g_tf[i], atr_val);
}

//+------------------------------------------------------------------+
double OnTester()
{
   double profit = TesterStatistics(STAT_PROFIT);
   double pf     = TesterStatistics(STAT_PROFIT_FACTOR);
   double rf     = TesterStatistics(STAT_RECOVERY_FACTOR);
   double trades = TesterStatistics(STAT_TRADES);
   double dd     = TesterStatistics(STAT_EQUITY_DDREL_PERCENT);
   if(profit <= 0 || trades < 50 || dd <= 0 || dd > 40.0) return 0;
   return pf * MathMax(rf, 0.1) * MathSqrt(MathMin(trades, 4000.0)) / (dd / 10.0);
}
//+------------------------------------------------------------------+
