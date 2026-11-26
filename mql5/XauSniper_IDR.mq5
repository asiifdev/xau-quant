//+------------------------------------------------------------------+
//| XauSniper_IDR.mq5 — Multi-Strategy IDR Scalper v1.0              |
//| Target: High-frequency (>=10 trades/day), 0.01 lot, Lev 1:1000   |
//| 5 Strategies: EMA+RSI, MACD, Stoch+BB, Ichimoku, Swing+Fibonacci |
//| Dynamic Chart-Aware SL/TP & Breakeven Lock in IDR (>= 50K IDR)   |
//+------------------------------------------------------------------+
#property copyright "xau-quant"
#property version   "1.00"
#property strict

#include <Trade\Trade.mqh>

//--- Input: IDR Account & Risk
input group "=== IDR Account & Target ==="
input double   InpLot             = 0.01;     // Lot size (small fixed lot)
input double   InpBE_Trigger_IDR  = 60000.0;  // Move SL to BE+Lock at X IDR profit
input double   InpBE_Lock_IDR     = 15000.0;  // Profit locked at BE (IDR)
input double   InpDyn_Start_IDR   = 50000.0;  // Start dynamic SL/TP management (IDR)
input double   InpInitSL_IDR      = 95000.0;  // Initial SL in IDR (safety cap)
input double   InpInitTP_IDR      = 120000.0; // Initial TP in IDR (will extend dynamically)
input double   InpTP_ExtStep_IDR  = 50000.0;  // Dynamic TP extension step (IDR)
input double   InpTP_Max_IDR      = 350000.0; // Max dynamic TP cap (IDR)
input double   InpTightTrail_IDR  = 35000.0;  // Tight trail when momentum weakens (IDR)
input double   InpDailyTarget_IDR = 1000000.0;// Daily profit target (IDR, 0=off)
input bool     InpStopAtTarget    = false;    // Stop new trades after daily target hit
input double   InpDailyMaxLoss_IDR= 300000.0; // Daily max loss (IDR, 0=off)
input int      InpMaxTotalPos     = 3;        // Max simultaneous positions
input bool     InpReentryWhenSafe = true;     // Allow new entry if open pos is already BE-locked
input int      InpMaxSpread       = 450;      // Max spread (points)
input int      InpSlippage        = 40;       // Slippage (points)

//--- Input: Multi-Strategy Signal Engine
input group "=== Multi-Strategy Signals (M1 & M5) ==="
input bool     InpEnableM1        = true;     // Enable M1 engine (high frequency)
input bool     InpEnableM5        = true;     // Enable M5 engine
input int      InpM1_Magic        = 91001;    // M1 Magic
input int      InpM5_Magic        = 91005;    // M5 Magic
input int      InpMinStratScore   = 3;        // Min strategies agreeing (1-5)
input bool     InpUseHTF_Filter   = true;     // Align with M15 EMA trend (false=trade both ways)
input bool     InpUse_EMA_RSI     = true;     // Strategy 1: EMA Pullback + RSI
input bool     InpUse_MACD        = true;     // Strategy 2: MACD Cross / Momentum
input bool     InpUse_Stoch_BB    = true;     // Strategy 3: Stochastic + Bollinger Bands
input bool     InpUse_Ichimoku    = true;     // Strategy 4: Ichimoku TK + Cloud
input bool     InpUse_FibSwing    = true;     // Strategy 5: Swing High/Low + Fibonacci (38.2-61.8)
input int      InpSwingLookback   = 30;       // Swing/Fib lookback bars
input int      InpCooldownBars    = 1;        // Min bars between entries per TF

//--- Input: Visual
input group "=== Dashboard ==="
input bool     InpShowDashboard   = true;
input color    InpDashBg          = C'16,22,34';
input color    InpDashText        = clrWhiteSmoke;
input int      InpDashX           = 16;
input int      InpDashY           = 26;

//--- Engine structure
struct StratSlot
{
   string            label;
   ENUM_TIMEFRAMES   tf;
   bool              enabled;
   int               magic;
   int               h_ema8;
   int               h_ema21;
   int               h_rsi;
   int               h_macd;
   int               h_stoch;
   int               h_bb;
   int               h_ichi;
   datetime          last_bar;
   datetime          last_entry;
};

#define STRAT_SLOTS 2
StratSlot g_slots[STRAT_SLOTS];

CTrade   trade;
int      h_m15_fast, h_m15_slow;
double   g_day_start_bal = 0;
datetime g_day_date = 0;
string   g_prefix = "XSIDR_";

//+------------------------------------------------------------------+
void InitSlot(int idx, string lbl, ENUM_TIMEFRAMES tf, bool en, int magic)
{
   g_slots[idx].label      = lbl;
   g_slots[idx].tf         = tf;
   g_slots[idx].enabled    = en;
   g_slots[idx].magic      = magic;
   g_slots[idx].h_ema8     = INVALID_HANDLE;
   g_slots[idx].h_ema21    = INVALID_HANDLE;
   g_slots[idx].h_rsi      = INVALID_HANDLE;
   g_slots[idx].h_macd     = INVALID_HANDLE;
   g_slots[idx].h_stoch    = INVALID_HANDLE;
   g_slots[idx].h_bb       = INVALID_HANDLE;
   g_slots[idx].h_ichi     = INVALID_HANDLE;
   g_slots[idx].last_bar   = 0;
   g_slots[idx].last_entry = 0;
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

   h_m15_fast = iMA(_Symbol, PERIOD_M15, 8,  0, MODE_EMA, PRICE_CLOSE);
   h_m15_slow = iMA(_Symbol, PERIOD_M15, 21, 0, MODE_EMA, PRICE_CLOSE);
   if(h_m15_fast == INVALID_HANDLE || h_m15_slow == INVALID_HANDLE) return INIT_FAILED;

   InitSlot(0, "M5", PERIOD_M5, InpEnableM5, InpM5_Magic);
   InitSlot(1, "M1", PERIOD_M1, InpEnableM1, InpM1_Magic);

   for(int i = 0; i < STRAT_SLOTS; i++)
   {
      if(!g_slots[i].enabled) continue;
      ENUM_TIMEFRAMES tf = g_slots[i].tf;
      g_slots[i].h_ema8  = iMA(_Symbol, tf, 8, 0, MODE_EMA, PRICE_CLOSE);
      g_slots[i].h_ema21 = iMA(_Symbol, tf, 21, 0, MODE_EMA, PRICE_CLOSE);
      g_slots[i].h_rsi   = iRSI(_Symbol, tf, 14, PRICE_CLOSE);
      g_slots[i].h_macd  = iMACD(_Symbol, tf, 12, 26, 9, PRICE_CLOSE);
      g_slots[i].h_stoch = iStochastic(_Symbol, tf, 14, 3, 3, MODE_SMA, STO_LOWHIGH);
      g_slots[i].h_bb    = iBands(_Symbol, tf, 20, 0, 2.0, PRICE_CLOSE);
      g_slots[i].h_ichi  = iIchimoku(_Symbol, tf, 9, 26, 52);

      if(g_slots[i].h_ema8 == INVALID_HANDLE || g_slots[i].h_ema21 == INVALID_HANDLE ||
         g_slots[i].h_rsi == INVALID_HANDLE || g_slots[i].h_macd == INVALID_HANDLE ||
         g_slots[i].h_stoch == INVALID_HANDLE || g_slots[i].h_bb == INVALID_HANDLE ||
         g_slots[i].h_ichi == INVALID_HANDLE)
         return INIT_FAILED;
   }

   return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   CleanupDash();
   IndicatorRelease(h_m15_fast);
   IndicatorRelease(h_m15_slow);
   for(int i = 0; i < STRAT_SLOTS; i++)
   {
      if(g_slots[i].h_ema8  != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_ema8);
      if(g_slots[i].h_ema21 != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_ema21);
      if(g_slots[i].h_rsi   != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_rsi);
      if(g_slots[i].h_macd  != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_macd);
      if(g_slots[i].h_stoch != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_stoch);
      if(g_slots[i].h_bb    != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_bb);
      if(g_slots[i].h_ichi  != INVALID_HANDLE) IndicatorRelease(g_slots[i].h_ichi);
   }
}

//+------------------------------------------------------------------+
// Native account currency (IDR) price distance helper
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
int GetM15Trend()
{
   if(!InpUseHTF_Filter) return 0;
   double f[], s[];
   ArraySetAsSeries(f, true); ArraySetAsSeries(s, true);
   if(CopyBuffer(h_m15_fast, 0, 0, 2, f) < 2) return 0;
   if(CopyBuffer(h_m15_slow, 0, 0, 2, s) < 2) return 0;
   if(f[0] > s[0]) return 1;
   if(f[0] < s[0]) return -1;
   return 0;
}

//+------------------------------------------------------------------+
// 5-Strategy Signal Scoring
int EvaluateSignals(const StratSlot &s, int htf_dir, int &out_buy_score, int &out_sell_score)
{
   out_buy_score = 0;
   out_sell_score = 0;

   double e8[], e21[], rsi[], macd_m[], macd_s[], sk[], bb_u[], bb_m[], bb_l[];
   double ich_t[], ich_k[], ich_a[], ich_b[];
   double hi[], lo[], cl[], op[];

   ArraySetAsSeries(e8, true);    ArraySetAsSeries(e21, true);
   ArraySetAsSeries(rsi, true);   ArraySetAsSeries(macd_m, true); ArraySetAsSeries(macd_s, true);
   ArraySetAsSeries(sk, true);    ArraySetAsSeries(bb_u, true);   ArraySetAsSeries(bb_m, true); ArraySetAsSeries(bb_l, true);
   ArraySetAsSeries(ich_t, true); ArraySetAsSeries(ich_k, true);  ArraySetAsSeries(ich_a, true); ArraySetAsSeries(ich_b, true);
   ArraySetAsSeries(hi, true);    ArraySetAsSeries(lo, true);     ArraySetAsSeries(cl, true);    ArraySetAsSeries(op, true);

   if(CopyBuffer(s.h_ema8,  0, 0, 4, e8) < 4) return 0;
   if(CopyBuffer(s.h_ema21, 0, 0, 4, e21)< 4) return 0;
   if(CopyBuffer(s.h_rsi,   0, 0, 4, rsi)< 4) return 0;
   if(CopyBuffer(s.h_macd,  0, 0, 4, macd_m) < 4) return 0;
   if(CopyBuffer(s.h_macd,  1, 0, 4, macd_s) < 4) return 0;
   if(CopyBuffer(s.h_stoch, 0, 0, 4, sk) < 4) return 0;
   if(CopyBuffer(s.h_bb,    1, 0, 4, bb_u) < 4) return 0;
   if(CopyBuffer(s.h_bb,    0, 0, 4, bb_m) < 4) return 0;
   if(CopyBuffer(s.h_bb,    2, 0, 4, bb_l) < 4) return 0;
   if(CopyBuffer(s.h_ichi,  0, 0, 4, ich_t) < 4) return 0;
   if(CopyBuffer(s.h_ichi,  1, 0, 4, ich_k) < 4) return 0;
   if(CopyBuffer(s.h_ichi,  2, 0, 4, ich_a) < 4) return 0;
   if(CopyBuffer(s.h_ichi,  3, 0, 4, ich_b) < 4) return 0;

   int bars_need = MathMax(InpSwingLookback + 2, 10);
   if(CopyHigh(_Symbol, s.tf, 0, bars_need, hi) < bars_need) return 0;
   if(CopyLow(_Symbol,  s.tf, 0, bars_need, lo) < bars_need) return 0;
   if(CopyClose(_Symbol,s.tf, 0, bars_need, cl) < bars_need) return 0;
   if(CopyOpen(_Symbol, s.tf, 0, bars_need, op) < bars_need) return 0;

   // 1. EMA Pullback + RSI
   if(InpUse_EMA_RSI)
   {
      if(e8[1] > e21[1] && lo[1] <= e8[1] && cl[1] > e8[1] && rsi[1] > 45 && rsi[1] < 68)
         out_buy_score++;
      if(e8[1] < e21[1] && hi[1] >= e8[1] && cl[1] < e8[1] && rsi[1] < 55 && rsi[1] > 32)
         out_sell_score++;
   }

   // 2. MACD Cross / Histogram Momentum
   if(InpUse_MACD)
   {
      double hist1 = macd_m[1] - macd_s[1];
      double hist2 = macd_m[2] - macd_s[2];
      if(macd_m[1] > macd_s[1] && hist1 > hist2 && rsi[1] < 70)
         out_buy_score++;
      if(macd_m[1] < macd_s[1] && hist1 < hist2 && rsi[1] > 30)
         out_sell_score++;
   }

   // 3. Stochastic Turn + Bollinger Bands
   if(InpUse_Stoch_BB)
   {
      if((sk[1] < 45 || sk[2] < 35) && sk[1] > sk[2] && cl[1] < bb_u[1])
         out_buy_score++;
      if((sk[1] > 55 || sk[2] > 65) && sk[1] < sk[2] && cl[1] > bb_l[1])
         out_sell_score++;
   }

   // 4. Ichimoku TK + Cloud
   if(InpUse_Ichimoku)
   {
      double kumo_top = MathMax(ich_a[1], ich_b[1]);
      double kumo_bot = MathMin(ich_a[1], ich_b[1]);
      if(cl[1] > kumo_top && ich_t[1] >= ich_k[1])
         out_buy_score++;
      if(cl[1] < kumo_bot && ich_t[1] <= ich_k[1])
         out_sell_score++;
   }

   // 5. Swing High/Low + Fibonacci Retracement (38.2% - 61.8%)
   if(InpUse_FibSwing)
   {
      int hi_idx = 1, lo_idx = 1;
      for(int i = 2; i < InpSwingLookback; i++)
      {
         if(hi[i] > hi[hi_idx]) hi_idx = i;
         if(lo[i] < lo[lo_idx]) lo_idx = i;
      }
      double sw_hi = hi[hi_idx], sw_lo = lo[lo_idx];
      double rng = sw_hi - sw_lo;
      if(rng > _Point * 20)
      {
         // Upswing (low older than high) -> retraced to 38.2%-61.8% and bouncing up
         if(lo_idx > hi_idx)
         {
            double fib382 = sw_hi - rng * 0.382;
            double fib618 = sw_hi - rng * 0.618;
            if(lo[1] <= fib382 && cl[1] >= fib618 && cl[1] > op[1])
               out_buy_score++;
         }
         // Downswing (high older than low) -> retraced to 38.2%-61.8% and rejecting down
         if(hi_idx > lo_idx)
         {
            double fib382 = sw_lo + rng * 0.382;
            double fib618 = sw_lo + rng * 0.618;
            if(hi[1] >= fib382 && cl[1] <= fib618 && cl[1] < op[1])
               out_sell_score++;
         }
      }
   }

   bool bull_ok = (cl[1] > op[1] && rsi[1] < 68.0);
   bool bear_ok = (cl[1] < op[1] && rsi[1] > 32.0);

   if(htf_dir > 0) return (bull_ok && out_buy_score >= InpMinStratScore) ? 1 : 0;
   if(htf_dir < 0) return (bear_ok && out_sell_score >= InpMinStratScore) ? -1 : 0;

   if(bull_ok && out_buy_score >= InpMinStratScore && out_buy_score > out_sell_score) return 1;
   if(bear_ok && out_sell_score >= InpMinStratScore && out_sell_score > out_buy_score) return -1;
   return 0;
}

//+------------------------------------------------------------------+
// Chart-Aware Dynamic SL/TP & Breakeven Management (in IDR)
void ManageDynamicPositions(const StratSlot &s)
{
   double point     = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double stops_pts = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL);
   double min_stop  = MathMax(stops_pts, 1.0) * point;

   // Read current chart analysis for dynamic decisions
   double e8[], rsi[], macd_m[], macd_s[], hi[], lo[];
   ArraySetAsSeries(e8, true); ArraySetAsSeries(rsi, true);
   ArraySetAsSeries(macd_m, true); ArraySetAsSeries(macd_s, true);
   ArraySetAsSeries(hi, true); ArraySetAsSeries(lo, true);

   bool has_ind = (CopyBuffer(s.h_ema8, 0, 0, 3, e8) >= 3 &&
                   CopyBuffer(s.h_rsi,  0, 0, 3, rsi) >= 3 &&
                   CopyBuffer(s.h_macd, 0, 0, 3, macd_m) >= 3 &&
                   CopyBuffer(s.h_macd, 1, 0, 3, macd_s) >= 3 &&
                   CopyHigh(_Symbol, s.tf, 0, 6, hi) >= 6 &&
                   CopyLow(_Symbol,  s.tf, 0, 6, lo) >= 6);

   double swing_lo5 = has_ind ? MathMin(MathMin(lo[1], lo[2]), MathMin(lo[3], lo[4])) : 0;
   double swing_hi5 = has_ind ? MathMax(MathMax(hi[1], hi[2]), MathMax(hi[3], hi[4])) : 0;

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
      double target_tp = cur_tp;

      // 1. Fast Breakeven Lock (protects capital!)
      if(profit_idr >= InpBE_Trigger_IDR)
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

      // 2. Chart-Aware Dynamic SL & TP (>= 50K IDR)
      if(profit_idr >= InpDyn_Start_IDR && has_ind)
      {
         bool is_buy = (type == POSITION_TYPE_BUY);
         double hist1 = macd_m[1] - macd_s[1];
         double hist2 = macd_m[2] - macd_s[2];
         bool mom_strong = is_buy ? (hist1 > 0 && hist1 >= hist2 && rsi[1] < 72.0)
                                  : (hist1 < 0 && hist1 <= hist2 && rsi[1] > 28.0);

         // Dynamic SL: use swing structure if momentum strong, or tight trail if weakening
         double tight_dist = MathMax(PriceDistForIDR(InpTightTrail_IDR, vol), min_stop);
         if(is_buy)
         {
            double cand_sl = mom_strong ? MathMin(swing_lo5, e8[1]) : (bid - tight_dist);
            cand_sl = NormalizeDouble(cand_sl, _Digits);
            if(cand_sl > open_px && cand_sl <= bid - min_stop && cand_sl > target_sl + point)
               target_sl = cand_sl;
         }
         else
         {
            double cand_sl = mom_strong ? MathMax(swing_hi5, e8[1]) : (ask + tight_dist);
            cand_sl = NormalizeDouble(cand_sl, _Digits);
            if(cand_sl < open_px && cand_sl >= ask + min_stop && (target_sl == 0 || cand_sl < target_sl - point))
               target_sl = cand_sl;
         }

         // Dynamic TP Extension when momentum is strong & price approaches TP
         if(mom_strong && cur_tp > 0)
         {
            double step_dist = PriceDistForIDR(InpTP_ExtStep_IDR, vol);
            double max_dist  = PriceDistForIDR(InpTP_Max_IDR, vol);
            double rem = is_buy ? (target_tp - bid) : (ask - target_tp);
            if(rem > 0 && rem <= step_dist * 0.6)
            {
               if(is_buy)
               {
                  double ext_tp = NormalizeDouble(MathMin(target_tp + step_dist, open_px + max_dist), _Digits);
                  if(ext_tp >= ask + min_stop && ext_tp > target_tp + point) target_tp = ext_tp;
               }
               else
               {
                  double ext_tp = NormalizeDouble(MathMax(target_tp - step_dist, open_px - max_dist), _Digits);
                  if(ext_tp <= bid - min_stop && ext_tp < target_tp - point) target_tp = ext_tp;
               }
            }
         }
      }

      if(MathAbs(target_sl - cur_sl) >= point || MathAbs(target_tp - cur_tp) >= point)
         trade.PositionModify(ticket, target_sl, target_tp);
   }
}

//+------------------------------------------------------------------+
int CountUnsecuredPositions(int magic)
{
   int c = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      if(magic > 0 && PositionGetInteger(POSITION_MAGIC) != magic) continue;
      if(magic == 0)
      {
         long m = PositionGetInteger(POSITION_MAGIC);
         if(m != InpM1_Magic && m != InpM5_Magic) continue;
      }
      if(InpReentryWhenSafe)
      {
         double op = PositionGetDouble(POSITION_PRICE_OPEN);
         double sl = PositionGetDouble(POSITION_SL);
         long tp_type = PositionGetInteger(POSITION_TYPE);
         bool secured = (tp_type == POSITION_TYPE_BUY) ? (sl >= op && sl > 0) : (sl <= op && sl > 0);
         if(secured) continue;
      }
      c++;
   }
   return c;
}

int CountAllPositions()
{
   int c = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetSymbol(i) != _Symbol) continue;
      long m = PositionGetInteger(POSITION_MAGIC);
      if(m == InpM1_Magic || m == InpM5_Magic) c++;
   }
   return c;
}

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

//+------------------------------------------------------------------+
void ProcessSlot(StratSlot &s, int htf_dir)
{
   if(!s.enabled) return;

   trade.SetExpertMagicNumber(s.magic);
   ManageDynamicPositions(s);

   datetime bar_time = iTime(_Symbol, s.tf, 0);
   if(bar_time == s.last_bar) return;
   s.last_bar = bar_time;

   if(CountAllPositions() >= InpMaxTotalPos) return;
   if(CountUnsecuredPositions(s.magic) >= 1) return;

   int psec = PeriodSeconds(s.tf);
   if(InpCooldownBars > 0 && psec > 0 && TimeCurrent() - s.last_entry < InpCooldownBars * psec)
      return;

   int b_sc = 0, s_sc = 0;
   int sig = EvaluateSignals(s, htf_dir, b_sc, s_sc);
   if(sig == 0) return;

   double point    = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double min_stop = MathMax((double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL), 1.0) * point;
   double sl_dist  = MathMax(PriceDistForIDR(InpInitSL_IDR, InpLot), min_stop * 2.0);
   double tp_dist  = MathMax(PriceDistForIDR(InpInitTP_IDR, InpLot), min_stop * 2.0);

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   string comment = "XSIDR " + s.label;

   if(sig > 0)
   {
      double sl = NormalizeDouble(ask - sl_dist, _Digits);
      double tp = NormalizeDouble(ask + tp_dist, _Digits);
      if(trade.Buy(InpLot, _Symbol, ask, sl, tp, comment))
         s.last_entry = TimeCurrent();
   }
   else
   {
      double sl = NormalizeDouble(bid + sl_dist, _Digits);
      double tp = NormalizeDouble(bid - tp_dist, _Digits);
      if(trade.Sell(InpLot, _Symbol, bid, sl, tp, comment))
         s.last_entry = TimeCurrent();
   }
}

//+------------------------------------------------------------------+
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

void UpdateDashboard(int htf_dir)
{
   if(!InpShowDashboard || MQLInfoInteger(MQL_TESTER)) return;
   double pnl_idr = DailyPnL_IDR();

   string bg = g_prefix + "BG";
   ObjectDelete(0, bg);
   if(ObjectCreate(0, bg, OBJ_RECTANGLE_LABEL, 0, 0, 0))
   {
      ObjectSetInteger(0, bg, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, bg, OBJPROP_XDISTANCE, InpDashX);
      ObjectSetInteger(0, bg, OBJPROP_YDISTANCE, InpDashY);
      ObjectSetInteger(0, bg, OBJPROP_XSIZE, 380);
      ObjectSetInteger(0, bg, OBJPROP_YSIZE, 130);
      ObjectSetInteger(0, bg, OBJPROP_BGCOLOR, InpDashBg);
      ObjectSetInteger(0, bg, OBJPROP_COLOR, C'45,65,90');
      ObjectSetInteger(0, bg, OBJPROP_BORDER_TYPE, BORDER_FLAT);
   }

   int r = 0;
   DashRow("R0", "XauSniper IDR v1.0 (5-Strat)", r++, 10, clrDeepSkyBlue);
   DashRow("R1", StringFormat("Day P/L: %+.0f IDR / Target %.0f", pnl_idr, InpDailyTarget_IDR), r++, 9, pnl_idr >= 0 ? clrLimeGreen : clrTomato);
   string htf_s = htf_dir > 0 ? "BULL" : (htf_dir < 0 ? "BEAR" : "ANY");
   DashRow("R2", StringFormat("M15 Trend: %s  Pos: %d/%d  Lot: %.2f", htf_s, CountAllPositions(), InpMaxTotalPos, InpLot), r++, 9, InpDashText);
   DashRow("R3", StringFormat("BE: %.0fK  DynSL/TP: %.0fK  Spd: %d", InpBE_Trigger_IDR/1000.0, InpDyn_Start_IDR/1000.0, (int)SymbolInfoInteger(_Symbol, SYMBOL_SPREAD)), r++, 9, clrSilver);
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
   int htf_dir = GetM15Trend();
   UpdateDashboard(htf_dir);

   double pnl_idr = DailyPnL_IDR();
   if(InpDailyMaxLoss_IDR > 0 && pnl_idr <= -InpDailyMaxLoss_IDR) return;
   if(InpStopAtTarget && InpDailyTarget_IDR > 0 && pnl_idr >= InpDailyTarget_IDR) return;
   if(SymbolInfoInteger(_Symbol, SYMBOL_SPREAD) > InpMaxSpread) return;

   for(int i = 0; i < STRAT_SLOTS; i++)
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
   if(profit <= 0 || trades < 200 || dd <= 0 || dd > 50.0) return 0;
   return pf * MathMax(rf, 0.1) * MathSqrt(MathMin(trades, 8000.0)) / (dd / 10.0);
}
//+------------------------------------------------------------------+
