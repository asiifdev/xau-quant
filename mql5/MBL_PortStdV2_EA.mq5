//+------------------------------------------------------------------+
//| MBL_PortStdV2_EA.mq5                                             |
//| 100% Standalone Native MQL5 Expert Advisor for Port_Std_v2       |
//| Sleeves:                                                         |
//|   1. Crypto_Weekend (BTCUSD / #BTCUSD, H4)                       |
//|   2. GER40_M5_Std   (GER40, M5)                                  |
//|   3. GER40_H1_Limit (GER40, H1)                                  |
//| Hard-locked to ACCOUNT_TRADE_MODE_DEMO (or Strategy Tester).     |
//| Isolated via InpMagic (99003) and per-sleeve comments.           |
//+------------------------------------------------------------------+
#property copyright "Copyright 2026, PT Asiifdev Digital Agency (ASIIFDEV)"
#property link      "https://asiifdev.com"
#property version   "1.02"
#property description "Standalone Port_Std_v2 + GER40_M5_London_Pullback Scalper (Demo-Only)"

#include <Trade\Trade.mqh>

//--- Inputs
input int      InpMagic               = 99003;   // EA Magic Number
input double   InpRiskPct             = 0.50;    // Risk % per trade
input int      InpAtrPeriod           = 14;      // ATR Period
input int      InpTimerSeconds        = 5;       // OnTimer interval (seconds)
input int      InpDeviationPoints     = 30;      // Max slippage (points)

input group    "=== Sleeve Toggles ==="
input bool     InpEnableCryptoWeekend    = true;    // Enable Sleeve 1: Crypto_Weekend (H4)
input bool     InpEnableGer40M5          = true;    // Enable Sleeve 2: GER40_M5_Std (M5 14..18)
input bool     InpEnableGer40H1          = true;    // Enable Sleeve 3: GER40_H1_Limit (H1 09..21)
input bool     InpEnableGer40M5London    = true;    // Enable Sleeve 4: GER40_M5_London_Pullback (M5 09..13)
input bool     InpGer40M5LondonUseLimit  = false;   // Sleeve 4: Use Limit Pullback (0.25 ATR) instead of Market
input bool     InpTesterSingleSymbolOnly = false;   // In Tester, trade chart symbol only

input group    "=== Symbol Overrides (Blank = Auto-Detect) ==="
input string   InpCryptoSymbol        = "";      // Crypto symbol override (e.g. BTCUSD / #BTCUSD)
input string   InpGer40Symbol         = "";      // GER40 symbol override (e.g. GER40)

input group    "=== SpreadGate Settings ==="
input double   InpSpreadGateMult      = 1.25;    // Max spread <= Mult * 20d median
input int      InpSpreadLookbackDays  = 20;      // Rolling lookback days for median spread

//--- Sleeve identifiers
enum ENUM_SLEEVE_ID
{
   SLEEVE_CRYPTO_WEEKEND   = 0,
   SLEEVE_GER40_M5         = 1,
   SLEEVE_GER40_H1_LIMIT   = 2,
   SLEEVE_GER40_M5_LONDON  = 3,
   SLEEVE_COUNT            = 4
};

struct SleeveConfig
{
   ENUM_SLEEVE_ID  id;
   bool            enabled;
   string          name;
   string          comment_tag;
   string          symbol;
   ENUM_TIMEFRAMES tf;
   double          sl_atr_mult;
   double          tp_atr_mult;
   double          be_trig_atr;
   double          be_lock_atr;
   double          trail_atr_mult;
   int             max_hold_bars;
   int             atr_handle;
   int             ema_handle;
   datetime        last_bar0;
   double          cached_med_spread;
   datetime        cached_spread_bar0;
   long            diag_bars;
   long            diag_win;
   long            diag_spr;
   long            diag_sig;
   long            diag_ord;
};

CTrade       g_trade;
SleeveConfig g_sleeves[SLEEVE_COUNT];

//+------------------------------------------------------------------+
//| Resolve broker symbol from candidate list or MarketWatch scan    |
//+------------------------------------------------------------------+
string ResolveSymbol(const string override_sym, const string &candidates[], const string keyword)
{
   if(override_sym != "")
   {
      if(SymbolSelect(override_sym, true))
         return override_sym;
      PrintFormat("MBL_PortStdV2 WARN: Override symbol '%s' not found", override_sym);
      return "";
   }

   for(int i = 0; i < ArraySize(candidates); i++)
   {
      if(SymbolSelect(candidates[i], true))
         return candidates[i];
   }

   int total = SymbolsTotal(false);
   for(int i = 0; i < total; i++)
   {
      string s = SymbolName(i, false);
      if(StringFind(s, keyword) >= 0)
      {
         if(SymbolSelect(s, true))
            return s;
      }
   }
   return "";
}

//+------------------------------------------------------------------+
//| Tick-aligned price normalization                                 |
//+------------------------------------------------------------------+
double NormalizeTickPrice(const string sym, const double price)
{
   double tick_size = SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_SIZE);
   int digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
   if(tick_size > 0.0)
      return NormalizeDouble(MathRound(price / tick_size) * tick_size, digits);
   return NormalizeDouble(price, digits);
}

//+------------------------------------------------------------------+
//| Compute position volume from InpRiskPct and SL distance          |
//+------------------------------------------------------------------+
double CalcRiskLots(const string sym, const double sl_dist)
{
   double vmin = SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN);
   double vmax = SymbolInfoDouble(sym, SYMBOL_VOLUME_MAX);
   double step = SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP);
   if(vmin <= 0.0) vmin = 0.01;
   if(vmax <= 0.0) vmax = 100.0;
   if(step <= 0.0) step = 0.01;

   double equity     = AccountInfoDouble(ACCOUNT_EQUITY);
   double tick_val   = SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_VALUE);
   double tick_size  = SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_SIZE);
   if(equity <= 0.0 || sl_dist <= 0.0 || tick_val <= 0.0 || tick_size <= 0.0)
      return vmin;

   double risk_money = equity * (InpRiskPct / 100.0);
   double ticks      = sl_dist / tick_size;
   if(ticks <= 0.0)
      return vmin;

   double raw_lots = risk_money / (ticks * tick_val);
   double lots     = MathFloor(raw_lots / step) * step;
   if(lots < vmin) lots = vmin;
   if(lots > vmax) lots = vmax;
   return NormalizeDouble(lots, 2);
}

//+------------------------------------------------------------------+
//| Read ATR14 at bar shift                                          |
//+------------------------------------------------------------------+
double GetAtr(const int atr_handle, const int shift)
{
   if(atr_handle == INVALID_HANDLE)
      return 0.0;
   double buf[];
   ArraySetAsSeries(buf, true);
   if(CopyBuffer(atr_handle, 0, shift, 1, buf) != 1)
      return 0.0;
   return buf[0];
}

//+------------------------------------------------------------------+
//| Read EMA24 at bar shift                                          |
//+------------------------------------------------------------------+
double GetEma(const int ema_handle, const int shift)
{
   if(ema_handle == INVALID_HANDLE)
      return 0.0;
   double buf[];
   ArraySetAsSeries(buf, true);
   if(CopyBuffer(ema_handle, 0, shift, 1, buf) != 1)
      return 0.0;
   return buf[0];
}

//+------------------------------------------------------------------+
//| Check if sleeve already has an open position                     |
//+------------------------------------------------------------------+
bool HasSleevePosition(const string sym, const string comment_tag)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      if(PositionGetString(POSITION_SYMBOL) != sym) continue;
      if(StringFind(PositionGetString(POSITION_COMMENT), comment_tag) >= 0)
         return true;
   }
   return false;
}

//+------------------------------------------------------------------+
//| Check if sleeve already has a pending order                      |
//+------------------------------------------------------------------+
bool HasSleevePending(const string sym, const string comment_tag)
{
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong ticket = OrderGetTicket(i);
      if(ticket == 0) continue;
      if(OrderGetInteger(ORDER_MAGIC) != InpMagic) continue;
      if(OrderGetString(ORDER_SYMBOL) != sym) continue;
      if(StringFind(OrderGetString(ORDER_COMMENT), comment_tag) >= 0)
         return true;
   }
   return false;
}

//+------------------------------------------------------------------+
//| Match open position to its sleeve config                         |
//+------------------------------------------------------------------+
int FindSleeveForPosition(const string sym, const string pcomment)
{
   for(int s = 0; s < SLEEVE_COUNT; s++)
   {
      if(g_sleeves[s].symbol == sym && StringFind(pcomment, g_sleeves[s].comment_tag) >= 0)
         return s;
   }
   return -1;
}

//+------------------------------------------------------------------+
//| Causal SpreadGate: cur_spread <= Mult * rolling 20d median       |
//+------------------------------------------------------------------+
bool CheckSpreadGate(SleeveConfig &sc, const datetime bar0)
{
   if(sc.cached_spread_bar0 != bar0 || sc.cached_med_spread <= 0.0)
   {
      int m5_bars = InpSpreadLookbackDays * 144;
      int raw_spreads[];
      int copied = CopySpread(sc.symbol, PERIOD_M5, 1, m5_bars, raw_spreads);

      if(copied < 100)
      {
         int h1_bars = InpSpreadLookbackDays * 24;
         copied = CopySpread(sc.symbol, PERIOD_H1, 1, h1_bars, raw_spreads);
      }

      if(copied > 0)
      {
         double valid[];
         ArrayResize(valid, copied);
         int vc = 0;
         for(int i = 0; i < copied; i++)
         {
            if(raw_spreads[i] > 0)
               valid[vc++] = (double)raw_spreads[i];
         }
         if(vc > 0)
         {
            ArrayResize(valid, vc);
            ArraySort(valid);
            if((vc % 2) == 1)
               sc.cached_med_spread = valid[vc / 2];
            else
               sc.cached_med_spread = 0.5 * (valid[vc / 2 - 1] + valid[vc / 2]);
         }
      }
      sc.cached_spread_bar0 = bar0;
   }

   double cur_spread = (double)SymbolInfoInteger(sc.symbol, SYMBOL_SPREAD);
   if(sc.cached_med_spread <= 0.0)
      return true;

   return (cur_spread <= InpSpreadGateMult * sc.cached_med_spread);
}

//+------------------------------------------------------------------+
//| Trading window checks                                            |
//+------------------------------------------------------------------+
bool IsCryptoWeekendWindow()
{
   MqlDateTime gmt;
   TimeToStruct(TimeGMT(), gmt);
   if(gmt.day_of_week == 5 && gmt.hour >= 20) return true;
   if(gmt.day_of_week == 6)                   return true;
   if(gmt.day_of_week == 0)                   return true;
   return false;
}

bool IsServerHourWindow(const datetime ref_time, const int start_hour, const int end_hour)
{
   MqlDateTime srv;
   TimeToStruct(ref_time > 0 ? ref_time : TimeTradeServer(), srv);
   return (srv.hour >= start_hour && srv.hour < end_hour);
}

//+------------------------------------------------------------------+
//| Open Market Order for a sleeve                                   |
//+------------------------------------------------------------------+
void OpenMarketOrder(const SleeveConfig &sc, const bool is_buy, const double atr)
{
   double bid = SymbolInfoDouble(sc.symbol, SYMBOL_BID);
   double ask = SymbolInfoDouble(sc.symbol, SYMBOL_ASK);
   if(bid <= 0.0 || ask <= 0.0 || atr <= 0.0)
      return;

   double entry   = is_buy ? ask : bid;
   double sl_dist = sc.sl_atr_mult * atr;
   double tp_dist = sc.tp_atr_mult * atr;
   double lots    = CalcRiskLots(sc.symbol, sl_dist);

   double sl = is_buy ? NormalizeTickPrice(sc.symbol, entry - sl_dist)
                      : NormalizeTickPrice(sc.symbol, entry + sl_dist);
   double tp = is_buy ? NormalizeTickPrice(sc.symbol, entry + tp_dist)
                      : NormalizeTickPrice(sc.symbol, entry - tp_dist);

   bool ok = is_buy ? g_trade.Buy(lots, sc.symbol, 0.0, sl, tp, sc.comment_tag)
                    : g_trade.Sell(lots, sc.symbol, 0.0, sl, tp, sc.comment_tag);

   if(ok)
      PrintFormat("MBL_PortStdV2 %s %s %.2f lots @ %.5f (SL=%.5f TP=%.5f ATR=%.5f)",
                  sc.name, is_buy ? "BUY" : "SELL", lots, g_trade.ResultPrice(), sl, tp, atr);
   else
      PrintFormat("MBL_PortStdV2 %s %s ERR ret=%u (%s)",
                  sc.name, is_buy ? "BUY" : "SELL", g_trade.ResultRetcode(), g_trade.ResultRetcodeDescription());
}

//+------------------------------------------------------------------+
//| Place Pending Limit Order for GER40_H1_Limit                     |
//+------------------------------------------------------------------+
void PlaceLimitOrder(const SleeveConfig &sc, const bool is_buy, const double atr)
{
   double bid = SymbolInfoDouble(sc.symbol, SYMBOL_BID);
   double ask = SymbolInfoDouble(sc.symbol, SYMBOL_ASK);
   if(bid <= 0.0 || ask <= 0.0 || atr <= 0.0)
      return;

   double pt         = SymbolInfoDouble(sc.symbol, SYMBOL_POINT);
   long   stops_lvl  = SymbolInfoInteger(sc.symbol, SYMBOL_TRADE_STOPS_LEVEL);
   double min_dist   = (stops_lvl > 0 && pt > 0.0) ? (double)stops_lvl * pt : 0.0;
   double offset     = 0.25 * atr;
   if(offset < min_dist)
      offset = min_dist + pt;

   double limit_px = is_buy ? NormalizeTickPrice(sc.symbol, ask - offset)
                            : NormalizeTickPrice(sc.symbol, bid + offset);

   if(is_buy && limit_px >= ask)  return;
   if(!is_buy && limit_px <= bid) return;

   double sl_dist = sc.sl_atr_mult * atr;
   double tp_dist = sc.tp_atr_mult * atr;
   double lots    = CalcRiskLots(sc.symbol, sl_dist);

   double sl = is_buy ? NormalizeTickPrice(sc.symbol, limit_px - sl_dist)
                      : NormalizeTickPrice(sc.symbol, limit_px + sl_dist);
   double tp = is_buy ? NormalizeTickPrice(sc.symbol, limit_px + tp_dist)
                      : NormalizeTickPrice(sc.symbol, limit_px - tp_dist);

   datetime exp_time = TimeCurrent() + (datetime)(2 * PeriodSeconds(sc.tf));

   bool ok = is_buy
      ? g_trade.BuyLimit(lots, limit_px, sc.symbol, sl, tp, ORDER_TIME_SPECIFIED, exp_time, sc.comment_tag)
      : g_trade.SellLimit(lots, limit_px, sc.symbol, sl, tp, ORDER_TIME_SPECIFIED, exp_time, sc.comment_tag);

   if(ok)
      PrintFormat("MBL_PortStdV2 %s %s %.2f lots @ %.5f (SL=%.5f TP=%.5f exp=%s)",
                  sc.name, is_buy ? "BUY_LIMIT" : "SELL_LIMIT", lots, limit_px, sl, tp, TimeToString(exp_time));
   else
      PrintFormat("MBL_PortStdV2 %s %s ERR ret=%u (%s)",
                  sc.name, is_buy ? "BUY_LIMIT" : "SELL_LIMIT", g_trade.ResultRetcode(), g_trade.ResultRetcodeDescription());
}

//+------------------------------------------------------------------+
//| Sleeve 1: Crypto_Weekend (H4 Donchian 20 Breakout)               |
//+------------------------------------------------------------------+
void EvaluateCryptoWeekend(SleeveConfig &sc)
{
   sc.diag_bars++;
   if(!IsCryptoWeekendWindow())
      return;
   sc.diag_win++;
   sc.diag_spr++;
   if(HasSleevePosition(sc.symbol, sc.comment_tag))
      return;

   double atr = GetAtr(sc.atr_handle, 1);
   if(atr <= 0.0)
      return;

   double close1 = iClose(sc.symbol, sc.tf, 1);
   if(close1 <= 0.0)
      return;

   int hi_idx = iHighest(sc.symbol, sc.tf, MODE_HIGH, 20, 2);
   int lo_idx = iLowest(sc.symbol, sc.tf, MODE_LOW, 20, 2);
   if(hi_idx < 0 || lo_idx < 0)
      return;

   double don_high = iHigh(sc.symbol, sc.tf, hi_idx);
   double don_low  = iLow(sc.symbol, sc.tf, lo_idx);

   if(close1 > don_high)
   {
      sc.diag_sig++;
      OpenMarketOrder(sc, true, atr);
      sc.diag_ord++;
   }
   else if(close1 < don_low)
   {
      sc.diag_sig++;
      OpenMarketOrder(sc, false, atr);
      sc.diag_ord++;
   }
}

//+------------------------------------------------------------------+
//| Sleeve 2: GER40_M5_Std (M5 Momentum Bar > 2.0 * ATR14)           |
//+------------------------------------------------------------------+
void EvaluateGer40M5(SleeveConfig &sc, const datetime bar0)
{
   sc.diag_bars++;
   if(!IsServerHourWindow(bar0, 14, 18))
      return;
   sc.diag_win++;
   if(HasSleevePosition(sc.symbol, sc.comment_tag))
      return;
   if(!CheckSpreadGate(sc, bar0))
      return;
   sc.diag_spr++;

   double atr = GetAtr(sc.atr_handle, 1);
   if(atr <= 0.0)
      return;

   double open1  = iOpen(sc.symbol, sc.tf, 1);
   double close1 = iClose(sc.symbol, sc.tf, 1);
   if(open1 <= 0.0 || close1 <= 0.0)
      return;

   double body = MathAbs(close1 - open1);
   if(body > 2.0 * atr)
   {
      sc.diag_sig++;
      OpenMarketOrder(sc, (close1 > open1), atr);
      sc.diag_ord++;
   }
}

//+------------------------------------------------------------------+
//| Sleeve 3: GER40_H1_Limit (Donchian 20 on bar 2 + 1-bar pullback) |
//+------------------------------------------------------------------+
void EvaluateGer40H1Limit(SleeveConfig &sc, const datetime bar0)
{
   sc.diag_bars++;
   if(!IsServerHourWindow(bar0, 9, 21))
      return;
   sc.diag_win++;
   if(HasSleevePosition(sc.symbol, sc.comment_tag) || HasSleevePending(sc.symbol, sc.comment_tag))
      return;
   if(!CheckSpreadGate(sc, bar0))
      return;
   sc.diag_spr++;

   double atr = GetAtr(sc.atr_handle, 1);
   if(atr <= 0.0)
      return;

   double close2 = iClose(sc.symbol, sc.tf, 2);
   double open1  = iOpen(sc.symbol, sc.tf, 1);
   double close1 = iClose(sc.symbol, sc.tf, 1);
   if(close2 <= 0.0 || open1 <= 0.0 || close1 <= 0.0)
      return;

   int hi_idx = iHighest(sc.symbol, sc.tf, MODE_HIGH, 20, 3);
   int lo_idx = iLowest(sc.symbol, sc.tf, MODE_LOW, 20, 3);
   if(hi_idx < 0 || lo_idx < 0)
      return;

   double don_high = iHigh(sc.symbol, sc.tf, hi_idx);
   double don_low  = iLow(sc.symbol, sc.tf, lo_idx);

   bool bull_break = (close2 > don_high);
   bool bear_break = (close2 < don_low);

   if(bull_break && close1 < open1)
   {
      sc.diag_sig++;
      PlaceLimitOrder(sc, true, atr);
      sc.diag_ord++;
   }
   else if(bear_break && close1 > open1)
   {
      sc.diag_sig++;
      PlaceLimitOrder(sc, false, atr);
      sc.diag_ord++;
   }
}

//+------------------------------------------------------------------+
//| Sleeve 4: GER40_M5_London_Pullback (EMA24 + 1-bar pullback)      |
//+------------------------------------------------------------------+
void EvaluateGer40M5London(SleeveConfig &sc, const datetime bar0)
{
   sc.diag_bars++;
   if(!IsServerHourWindow(bar0, 9, 13))
      return;
   sc.diag_win++;
   if(HasSleevePosition(sc.symbol, sc.comment_tag) || HasSleevePending(sc.symbol, sc.comment_tag))
      return;
   if(!CheckSpreadGate(sc, bar0))
      return;
   sc.diag_spr++;

   double atr = GetAtr(sc.atr_handle, 1);
   double ema = GetEma(sc.ema_handle, 1);
   if(atr <= 0.0 || ema <= 0.0)
      return;

   double close1 = iClose(sc.symbol, sc.tf, 1);
   double close2 = iClose(sc.symbol, sc.tf, 2);
   if(close1 <= 0.0 || close2 <= 0.0)
      return;

   double diff_m5 = close1 - close2;
   bool long_sig  = (close1 > ema && diff_m5 < 0.0);
   bool short_sig = (close1 < ema && diff_m5 > 0.0);

   if(long_sig || short_sig)
   {
      sc.diag_sig++;
      if(InpGer40M5LondonUseLimit)
         PlaceLimitOrder(sc, long_sig, atr);
      else
         OpenMarketOrder(sc, long_sig, atr);
      sc.diag_ord++;
   }
}

//+------------------------------------------------------------------+
//| Manage Pending Orders (backup expiration check)                  |
//+------------------------------------------------------------------+
void ManagePendingOrders()
{
   datetime now = TimeCurrent();
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong ticket = OrderGetTicket(i);
      if(ticket == 0) continue;
      if(OrderGetInteger(ORDER_MAGIC) != InpMagic) continue;

      long ttype     = OrderGetInteger(ORDER_TYPE_TIME);
      datetime exp_t = (datetime)OrderGetInteger(ORDER_TIME_EXPIRATION);
      if(ttype == ORDER_TIME_SPECIFIED && exp_t > 0 && now >= exp_t)
      {
         string osym = OrderGetString(ORDER_SYMBOL);
         if(g_trade.OrderDelete(ticket))
            PrintFormat("MBL_PortStdV2 expired pending %s ticket=%I64u", osym, ticket);
      }
   }
}

//+------------------------------------------------------------------+
//| Manage Open Positions: MaxHoldBars, Breakeven, Trailing Stop     |
//+------------------------------------------------------------------+
void ManageOpenPositions()
{
   datetime now = TimeCurrent();
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;

      string sym      = PositionGetString(POSITION_SYMBOL);
      string pcomment = PositionGetString(POSITION_COMMENT);
      int sidx        = FindSleeveForPosition(sym, pcomment);
      if(sidx < 0) continue;

      SleeveConfig sc = g_sleeves[sidx];
      datetime open_time = (datetime)PositionGetInteger(POSITION_TIME);

      // 1. MaxHold time-stop
      if(sc.max_hold_bars > 0)
      {
         int tf_sec = PeriodSeconds(sc.tf);
         if(tf_sec > 0)
         {
            long elapsed_bars = (long)(now - open_time) / (long)tf_sec;
            if(elapsed_bars >= sc.max_hold_bars)
            {
               if(g_trade.PositionClose(ticket))
                  PrintFormat("MBL_PortStdV2 %s MaxHold (%d bars) closed %s ticket=%I64u",
                              sc.name, sc.max_hold_bars, sym, ticket);
               continue;
            }
         }
      }

      double atr = GetAtr(sc.atr_handle, 1);
      if(atr <= 0.0) continue;

      double bid = SymbolInfoDouble(sym, SYMBOL_BID);
      double ask = SymbolInfoDouble(sym, SYMBOL_ASK);
      if(bid <= 0.0 || ask <= 0.0) continue;

      long   ptype  = PositionGetInteger(POSITION_TYPE);
      double entry  = PositionGetDouble(POSITION_PRICE_OPEN);
      double cur_sl = PositionGetDouble(POSITION_SL);
      double cur_tp = PositionGetDouble(POSITION_TP);
      double pt       = SymbolInfoDouble(sym, SYMBOL_POINT);
      double min_step = MathMax(pt * 10.0, 0.05 * atr);

      if(ptype == POSITION_TYPE_BUY)
      {
         double profit_dist = bid - entry;
         double new_sl      = cur_sl;

         if(sc.be_trig_atr > 0.0 && profit_dist >= sc.be_trig_atr * atr)
         {
            double be_sl = NormalizeTickPrice(sym, entry + sc.be_lock_atr * atr);
            if(new_sl <= 0.0 || be_sl > new_sl + min_step)
               new_sl = be_sl;
         }
         if(sc.trail_atr_mult > 0.0)
         {
            double trail_sl = NormalizeTickPrice(sym, bid - sc.trail_atr_mult * atr);
            if(new_sl <= 0.0 || trail_sl > new_sl + min_step)
               new_sl = trail_sl;
         }

         if(new_sl > 0.0 && (cur_sl <= 0.0 || new_sl > cur_sl + min_step) && new_sl < bid)
            g_trade.PositionModify(ticket, new_sl, cur_tp);
      }
      else if(ptype == POSITION_TYPE_SELL)
      {
         double profit_dist = entry - ask;
         double new_sl      = cur_sl;

         if(sc.be_trig_atr > 0.0 && profit_dist >= sc.be_trig_atr * atr)
         {
            double be_sl = NormalizeTickPrice(sym, entry - sc.be_lock_atr * atr);
            if(new_sl <= 0.0 || be_sl < new_sl - min_step)
               new_sl = be_sl;
         }
         if(sc.trail_atr_mult > 0.0)
         {
            double trail_sl = NormalizeTickPrice(sym, ask + sc.trail_atr_mult * atr);
            if(new_sl <= 0.0 || trail_sl < new_sl - min_step)
               new_sl = trail_sl;
         }

         if(new_sl > 0.0 && (cur_sl <= 0.0 || new_sl < cur_sl - min_step) && new_sl > ask)
            g_trade.PositionModify(ticket, new_sl, cur_tp);
      }
   }
}

//+------------------------------------------------------------------+
//| Main autonomous loop called from OnTick and OnTimer              |
//+------------------------------------------------------------------+
void ProcessAllSleeves()
{
   ManagePendingOrders();
   ManageOpenPositions();

   bool is_tester = (bool)MQLInfoInteger(MQL_TESTER);

   for(int s = 0; s < SLEEVE_COUNT; s++)
   {
      if(!g_sleeves[s].enabled || g_sleeves[s].symbol == "")
         continue;
      if(is_tester && InpTesterSingleSymbolOnly && g_sleeves[s].symbol != _Symbol)
         continue;

      datetime bar0 = iTime(g_sleeves[s].symbol, g_sleeves[s].tf, 0);
      if(bar0 <= 0 || bar0 == g_sleeves[s].last_bar0)
         continue;

      g_sleeves[s].last_bar0 = bar0;

      if(s == SLEEVE_CRYPTO_WEEKEND)
         EvaluateCryptoWeekend(g_sleeves[s]);
      else if(s == SLEEVE_GER40_M5)
         EvaluateGer40M5(g_sleeves[s], bar0);
      else if(s == SLEEVE_GER40_H1_LIMIT)
         EvaluateGer40H1Limit(g_sleeves[s], bar0);
      else if(s == SLEEVE_GER40_M5_LONDON)
         EvaluateGer40M5London(g_sleeves[s], bar0);
   }
}

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   if(!MQLInfoInteger(MQL_TESTER) && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
   {
      string msg = "SAFETY ABORT: MBL_PortStdV2_EA is hard-locked to DEMO accounts only!";
      Alert(msg);
      Print(msg);
      return INIT_FAILED;
   }

   if(InpRiskPct <= 0.0 || InpRiskPct > 10.0 || InpAtrPeriod < 1 || InpTimerSeconds < 1)
   {
      Print("ERROR: Invalid input parameters.");
      return INIT_PARAMETERS_INCORRECT;
   }

   g_trade.SetExpertMagicNumber(InpMagic);
   g_trade.SetDeviationInPoints(InpDeviationPoints);

   string crypto_candidates[] = {"BTCUSD", "#BTCUSD", "BTCUSDm", "BTCUSD.a", "BTCUSD.i"};
   string ger40_candidates[]  = {"GER40", "#GER40", "GER40.a", "GER40m", "DE40", "DAX40"};

   string crypto_sym = InpEnableCryptoWeekend ? ResolveSymbol(InpCryptoSymbol, crypto_candidates, "BTCUSD") : "";
   string ger40_sym  = (InpEnableGer40M5 || InpEnableGer40H1 || InpEnableGer40M5London) ? ResolveSymbol(InpGer40Symbol, ger40_candidates, "GER40") : "";

   // Sleeve 1: Crypto_Weekend
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].id                 = SLEEVE_CRYPTO_WEEKEND;
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].enabled            = InpEnableCryptoWeekend && (crypto_sym != "");
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].name               = "Crypto_Weekend";
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].comment_tag        = "MBL_CW";
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].symbol             = crypto_sym;
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].tf                 = PERIOD_H4;
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].sl_atr_mult        = 2.0;
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].tp_atr_mult        = 4.0;
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].be_trig_atr        = 1.0;
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].be_lock_atr        = 0.0;
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].trail_atr_mult     = 2.0;
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].max_hold_bars      = 18;
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].atr_handle         = g_sleeves[SLEEVE_CRYPTO_WEEKEND].enabled ? iATR(crypto_sym, PERIOD_H4, InpAtrPeriod) : INVALID_HANDLE;
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].ema_handle         = INVALID_HANDLE;
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].last_bar0          = 0;
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].cached_med_spread  = 0.0;
   g_sleeves[SLEEVE_CRYPTO_WEEKEND].cached_spread_bar0 = 0;

   // Sleeve 2: GER40_M5_Std
   g_sleeves[SLEEVE_GER40_M5].id                 = SLEEVE_GER40_M5;
   g_sleeves[SLEEVE_GER40_M5].enabled            = InpEnableGer40M5 && (ger40_sym != "");
   g_sleeves[SLEEVE_GER40_M5].name               = "GER40_M5_Std";
   g_sleeves[SLEEVE_GER40_M5].comment_tag        = "MBL_G5";
   g_sleeves[SLEEVE_GER40_M5].symbol             = ger40_sym;
   g_sleeves[SLEEVE_GER40_M5].tf                 = PERIOD_M5;
   g_sleeves[SLEEVE_GER40_M5].sl_atr_mult        = 1.5;
   g_sleeves[SLEEVE_GER40_M5].tp_atr_mult        = 3.0;
   g_sleeves[SLEEVE_GER40_M5].be_trig_atr        = 1.0;
   g_sleeves[SLEEVE_GER40_M5].be_lock_atr        = 0.1;
   g_sleeves[SLEEVE_GER40_M5].trail_atr_mult     = 0.0;
   g_sleeves[SLEEVE_GER40_M5].max_hold_bars      = 12;
   g_sleeves[SLEEVE_GER40_M5].atr_handle         = g_sleeves[SLEEVE_GER40_M5].enabled ? iATR(ger40_sym, PERIOD_M5, InpAtrPeriod) : INVALID_HANDLE;
   g_sleeves[SLEEVE_GER40_M5].ema_handle         = INVALID_HANDLE;
   g_sleeves[SLEEVE_GER40_M5].last_bar0          = 0;
   g_sleeves[SLEEVE_GER40_M5].cached_med_spread  = 0.0;
   g_sleeves[SLEEVE_GER40_M5].cached_spread_bar0 = 0;

   // Sleeve 3: GER40_H1_Limit
   g_sleeves[SLEEVE_GER40_H1_LIMIT].id                 = SLEEVE_GER40_H1_LIMIT;
   g_sleeves[SLEEVE_GER40_H1_LIMIT].enabled            = InpEnableGer40H1 && (ger40_sym != "");
   g_sleeves[SLEEVE_GER40_H1_LIMIT].name               = "GER40_H1_Limit";
   g_sleeves[SLEEVE_GER40_H1_LIMIT].comment_tag        = "MBL_G1L";
   g_sleeves[SLEEVE_GER40_H1_LIMIT].symbol             = ger40_sym;
   g_sleeves[SLEEVE_GER40_H1_LIMIT].tf                 = PERIOD_H1;
   g_sleeves[SLEEVE_GER40_H1_LIMIT].sl_atr_mult        = 1.5;
   g_sleeves[SLEEVE_GER40_H1_LIMIT].tp_atr_mult        = 3.0;
   g_sleeves[SLEEVE_GER40_H1_LIMIT].be_trig_atr        = 1.0;
   g_sleeves[SLEEVE_GER40_H1_LIMIT].be_lock_atr        = 0.1;
   g_sleeves[SLEEVE_GER40_H1_LIMIT].trail_atr_mult     = 0.0;
   g_sleeves[SLEEVE_GER40_H1_LIMIT].max_hold_bars      = 8;
   g_sleeves[SLEEVE_GER40_H1_LIMIT].atr_handle         = g_sleeves[SLEEVE_GER40_H1_LIMIT].enabled ? iATR(ger40_sym, PERIOD_H1, InpAtrPeriod) : INVALID_HANDLE;
   g_sleeves[SLEEVE_GER40_H1_LIMIT].ema_handle         = INVALID_HANDLE;
   g_sleeves[SLEEVE_GER40_H1_LIMIT].last_bar0          = 0;
   g_sleeves[SLEEVE_GER40_H1_LIMIT].cached_med_spread  = 0.0;
   g_sleeves[SLEEVE_GER40_H1_LIMIT].cached_spread_bar0 = 0;

   // Sleeve 4: GER40_M5_London_Pullback
   g_sleeves[SLEEVE_GER40_M5_LONDON].id                 = SLEEVE_GER40_M5_LONDON;
   g_sleeves[SLEEVE_GER40_M5_LONDON].enabled            = InpEnableGer40M5London && (ger40_sym != "");
   g_sleeves[SLEEVE_GER40_M5_LONDON].name               = "GER40_M5_London";
   g_sleeves[SLEEVE_GER40_M5_LONDON].comment_tag        = "MBL_G5L";
   g_sleeves[SLEEVE_GER40_M5_LONDON].symbol             = ger40_sym;
   g_sleeves[SLEEVE_GER40_M5_LONDON].tf                 = PERIOD_M5;
   g_sleeves[SLEEVE_GER40_M5_LONDON].sl_atr_mult        = 1.5;
   g_sleeves[SLEEVE_GER40_M5_LONDON].tp_atr_mult        = 3.0;
   g_sleeves[SLEEVE_GER40_M5_LONDON].be_trig_atr        = 1.0;
   g_sleeves[SLEEVE_GER40_M5_LONDON].be_lock_atr        = 0.1;
   g_sleeves[SLEEVE_GER40_M5_LONDON].trail_atr_mult     = 0.0;
   g_sleeves[SLEEVE_GER40_M5_LONDON].max_hold_bars      = 12;
   g_sleeves[SLEEVE_GER40_M5_LONDON].atr_handle         = g_sleeves[SLEEVE_GER40_M5_LONDON].enabled ? iATR(ger40_sym, PERIOD_M5, InpAtrPeriod) : INVALID_HANDLE;
   g_sleeves[SLEEVE_GER40_M5_LONDON].ema_handle         = g_sleeves[SLEEVE_GER40_M5_LONDON].enabled ? iMA(ger40_sym, PERIOD_M5, 24, 0, MODE_EMA, PRICE_CLOSE) : INVALID_HANDLE;
   g_sleeves[SLEEVE_GER40_M5_LONDON].last_bar0          = 0;
   g_sleeves[SLEEVE_GER40_M5_LONDON].cached_med_spread  = 0.0;
   g_sleeves[SLEEVE_GER40_M5_LONDON].cached_spread_bar0 = 0;

   if(!EventSetTimer(InpTimerSeconds))
   {
      Print("ERROR: EventSetTimer failed");
      return INIT_FAILED;
   }

   PrintFormat("MBL_PortStdV2_EA initialized (Magic=%d, RiskPct=%.2f%%, Crypto=%s, GER40=%s, Mode=%s)",
               InpMagic, InpRiskPct,
               crypto_sym != "" ? crypto_sym : "N/A",
               ger40_sym != "" ? ger40_sym : "N/A",
               MQLInfoInteger(MQL_TESTER) ? "TESTER" : "DEMO");

   return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
//| Expert deinitialization function                                 |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   EventKillTimer();
   for(int s = 0; s < SLEEVE_COUNT; s++)
   {
      PrintFormat("MBL_PortStdV2_EA Summary [%s %s]: bars=%I64d win=%I64d spr=%I64d sig=%I64d ord=%I64d",
                  g_sleeves[s].name, g_sleeves[s].symbol,
                  g_sleeves[s].diag_bars, g_sleeves[s].diag_win,
                  g_sleeves[s].diag_spr, g_sleeves[s].diag_sig, g_sleeves[s].diag_ord);
      if(g_sleeves[s].atr_handle != INVALID_HANDLE)
      {
         IndicatorRelease(g_sleeves[s].atr_handle);
         g_sleeves[s].atr_handle = INVALID_HANDLE;
      }
      if(g_sleeves[s].ema_handle != INVALID_HANDLE)
      {
         IndicatorRelease(g_sleeves[s].ema_handle);
         g_sleeves[s].ema_handle = INVALID_HANDLE;
      }
   }
}

//+------------------------------------------------------------------+
//| Expert tick function                                             |
//+------------------------------------------------------------------+
void OnTick()
{
   ProcessAllSleeves();
}

//+------------------------------------------------------------------+
//| Expert timer function                                            |
//+------------------------------------------------------------------+
void OnTimer()
{
   ProcessAllSleeves();
}
//+------------------------------------------------------------------+
