//+------------------------------------------------------------------+
//| MBL_DemoExecutor.mq5                                             |
//| DEMO-ONLY Hybrid EA reading targets from                         |
//| FILE_COMMON\market_behavior_lab\<InpTargetsFile>                 |
//| Supports 6-col (adaptive_hybrid_v2), 13-col (port_std_only), and   |
//| 16-col (port_std_v2 with LIMIT entry_type, offset & expiry_bars) |
//| CSVs with per-signal SL/TP/BE/Trail/MaxHoldBars & multi-sleeve.    |
//| Hard-locked to ACCOUNT_TRADE_MODE_DEMO. Isolated via Magic 99002.|
//+------------------------------------------------------------------+
#property copyright "Copyright 2026, PT Asiifdev Digital Agency (ASIIFDEV)"
#property link      "https://asiifdev.com"
#property version   "1.20"
#property description "ASIIFDEV Market Behavior Lab - Demo-Only Hybrid, Port_Std_Only & Port_Std_v2 Executor"

#include <Trade\Trade.mqh>

input int      InpMagic            = 99002;
input int      InpPollSeconds      = 10;
input double   InpSlAtrMult        = 2.0;
input double   InpTpAtrMult        = 4.0;
input bool     InpUseBreakeven     = true;
input double   InpBeTrigAtr        = 1.0;
input double   InpBeLockAtr        = 0.10;
input bool     InpUsePartialTP     = true;
input double   InpPartialTrigAtr   = 2.0;
input double   InpPartialFrac      = 0.50;
input bool     InpUseTrail         = true;
input double   InpTrailAtrMult     = 2.0;
input double   InpTrailActivateAtr = 1.5;
input int      InpAtrPeriod        = 14;
input string   InpSubdir           = "market_behavior_lab";
input string   InpTargetsFile      = "mbl_v2_targets.csv";
input string   InpFillsFile        = "mbl_v2_fills.jsonl";

CTrade g_trade;
string g_last_applied_sig = "";
ulong  g_partial_done[];

struct TargetRow
{
   string bar_date;
   string symbol;
   string broker_symbol;
   double target_lots;
   string tf;
   string comment;
   double sl_atr_mult;
   double tp_atr_mult;
   double be_trig_atr;
   double be_lock_atr;
   double trail_atr_mult;
   int    max_hold_bars;
   string sleeve;
   string entry_type;
   double limit_offset_atr;
   int    limit_expiry_bars;
};

struct PosMeta
{
   ulong           ticket;
   ENUM_TIMEFRAMES tf;
   double          sl_atr_mult;
   double          tp_atr_mult;
   double          be_trig_atr;
   double          be_lock_atr;
   double          trail_atr_mult;
   int             max_hold_bars;
   string          sleeve;
};

PosMeta   g_pos_meta[];
TargetRow g_last_rows[];

bool IsPartialDone(const ulong ticket)
{
   for(int i = 0; i < ArraySize(g_partial_done); i++)
      if(g_partial_done[i] == ticket) return true;
   return false;
}

void MarkPartialDone(const ulong ticket)
{
   if(IsPartialDone(ticket)) return;
   int sz = ArraySize(g_partial_done);
   ArrayResize(g_partial_done, sz + 1);
   g_partial_done[sz] = ticket;
}

void UpsertPosMeta(const ulong ticket, const TargetRow &row)
{
   int sz = ArraySize(g_pos_meta);
   for(int i = 0; i < sz; i++)
   {
      if(g_pos_meta[i].ticket == ticket)
      {
         g_pos_meta[i].tf             = ParseTf(row.tf);
         g_pos_meta[i].sl_atr_mult    = row.sl_atr_mult;
         g_pos_meta[i].tp_atr_mult    = row.tp_atr_mult;
         g_pos_meta[i].be_trig_atr    = row.be_trig_atr;
         g_pos_meta[i].be_lock_atr    = row.be_lock_atr;
         g_pos_meta[i].trail_atr_mult = row.trail_atr_mult;
         g_pos_meta[i].max_hold_bars  = row.max_hold_bars;
         g_pos_meta[i].sleeve         = row.sleeve;
         return;
      }
   }
   ArrayResize(g_pos_meta, sz + 1);
   g_pos_meta[sz].ticket         = ticket;
   g_pos_meta[sz].tf             = ParseTf(row.tf);
   g_pos_meta[sz].sl_atr_mult    = row.sl_atr_mult;
   g_pos_meta[sz].tp_atr_mult    = row.tp_atr_mult;
   g_pos_meta[sz].be_trig_atr    = row.be_trig_atr;
   g_pos_meta[sz].be_lock_atr    = row.be_lock_atr;
   g_pos_meta[sz].trail_atr_mult = row.trail_atr_mult;
   g_pos_meta[sz].max_hold_bars  = row.max_hold_bars;
   g_pos_meta[sz].sleeve         = row.sleeve;
}

bool GetPosMeta(const ulong ticket, PosMeta &out_meta)
{
   for(int i = 0; i < ArraySize(g_pos_meta); i++)
   {
      if(g_pos_meta[i].ticket == ticket)
      {
         out_meta = g_pos_meta[i];
         return true;
      }
   }
   string psym = PositionGetString(POSITION_SYMBOL);
   string pcomment = PositionGetString(POSITION_COMMENT);
   for(int r = 0; r < ArraySize(g_last_rows); r++)
   {
      if(g_last_rows[r].broker_symbol == psym && PositionMatchesSleeve(pcomment, g_last_rows[r].sleeve))
      {
         UpsertPosMeta(ticket, g_last_rows[r]);
         out_meta = g_pos_meta[ArraySize(g_pos_meta) - 1];
         return true;
      }
   }
   out_meta.ticket         = ticket;
   out_meta.tf             = PERIOD_H1;
   out_meta.sl_atr_mult    = InpSlAtrMult;
   out_meta.tp_atr_mult    = InpTpAtrMult;
   out_meta.be_trig_atr    = InpUseBreakeven ? InpBeTrigAtr : 0.0;
   out_meta.be_lock_atr    = InpBeLockAtr;
   out_meta.trail_atr_mult = InpUseTrail ? InpTrailAtrMult : 0.0;
   out_meta.max_hold_bars  = 0;
   out_meta.sleeve         = "";
   return false;
}

void LogFill(const string event_type, const string sym, const double lots, const double price, const string info)
{
   string path = InpSubdir + "\\" + InpFillsFile;
   int fh = FileOpen(path, FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(fh == INVALID_HANDLE)
      fh = FileOpen(path, FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(fh == INVALID_HANDLE)
      return;
   FileSeek(fh, 0, SEEK_END);

   MqlDateTime gmt;
   TimeToStruct(TimeGMT(), gmt);
   string ts = StringFormat("%04d-%02d-%02dT%02d:%02d:%02dZ",
                            gmt.year, gmt.mon, gmt.day, gmt.hour, gmt.min, gmt.sec);
   string line = StringFormat(
      "{\"ts_utc\":\"%s\",\"magic\":%d,\"event\":\"%s\",\"symbol\":\"%s\",\"lots\":%.2f,\"price\":%.5f,\"info\":\"%s\"}\n",
      ts, InpMagic, event_type, sym, lots, price, info
   );
   FileWriteString(fh, line);
   FileFlush(fh);
   FileClose(fh);
}

double GetCurrentAtr(const string broker_sym, const ENUM_TIMEFRAMES tf)
{
   int handle = iATR(broker_sym, tf, InpAtrPeriod);
   if(handle == INVALID_HANDLE)
      return 0.0;
   double buf[];
   ArraySetAsSeries(buf, true);
   double val = 0.0;
   if(CopyBuffer(handle, 0, 1, 1, buf) == 1)
      val = buf[0];
   IndicatorRelease(handle);
   return val;
}

ENUM_TIMEFRAMES ParseTf(const string tf_str)
{
   if(tf_str == "M5")  return PERIOD_M5;
   if(tf_str == "M15") return PERIOD_M15;
   if(tf_str == "M30") return PERIOD_M30;
   if(tf_str == "H1")  return PERIOD_H1;
   if(tf_str == "H4")  return PERIOD_H4;
   return PERIOD_D1;
}

bool PositionMatchesSleeve(const string pos_comment, const string sleeve)
{
   if(sleeve == "")
      return true;
   return (StringFind(pos_comment, sleeve) >= 0);
}

double CurrentOwnedLots(const string broker_sym, const string sleeve)
{
   double total = 0.0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      if(PositionGetString(POSITION_SYMBOL) != broker_sym) continue;
      string pcomment = PositionGetString(POSITION_COMMENT);
      if(!PositionMatchesSleeve(pcomment, sleeve)) continue;
      long ptype = PositionGetInteger(POSITION_TYPE);
      double vol = PositionGetDouble(POSITION_VOLUME);
      total += (ptype == POSITION_TYPE_BUY ? vol : -vol);
   }
   return total;
}

double NormalizeTickPrice(const string broker_sym, const double price)
{
   double tick_size = SymbolInfoDouble(broker_sym, SYMBOL_TRADE_TICK_SIZE);
   int digits = (int)SymbolInfoInteger(broker_sym, SYMBOL_DIGITS);
   if(tick_size > 0.0)
      return NormalizeDouble(MathRound(price / tick_size) * tick_size, digits);
   return NormalizeDouble(price, digits);
}

double CurrentPendingLots(const string broker_sym, const string sleeve)
{
   double total = 0.0;
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong oticket = OrderGetTicket(i);
      if(oticket == 0) continue;
      if(OrderGetInteger(ORDER_MAGIC) != InpMagic) continue;
      if(OrderGetString(ORDER_SYMBOL) != broker_sym) continue;
      string ocomment = OrderGetString(ORDER_COMMENT);
      if(!PositionMatchesSleeve(ocomment, sleeve)) continue;
      long otype = OrderGetInteger(ORDER_TYPE);
      double vol = OrderGetDouble(ORDER_VOLUME_CURRENT);
      if(otype == ORDER_TYPE_BUY_LIMIT || otype == ORDER_TYPE_BUY_STOP)
         total += vol;
      else if(otype == ORDER_TYPE_SELL_LIMIT || otype == ORDER_TYPE_SELL_STOP)
         total -= vol;
   }
   return total;
}

void CancelOwnedPendingOrders(const string broker_sym, const string sleeve, const string reason)
{
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong oticket = OrderGetTicket(i);
      if(oticket == 0) continue;
      if(OrderGetInteger(ORDER_MAGIC) != InpMagic) continue;
      if(OrderGetString(ORDER_SYMBOL) != broker_sym) continue;
      string ocomment = OrderGetString(ORDER_COMMENT);
      if(!PositionMatchesSleeve(ocomment, sleeve)) continue;
      double vol = OrderGetDouble(ORDER_VOLUME_CURRENT);
      double px  = OrderGetDouble(ORDER_PRICE_OPEN);
      if(g_trade.OrderDelete(oticket))
      {
         LogFill("cancel_pending", broker_sym, vol, px, reason);
         PrintFormat("MBL_DemoExecutor canceled pending %s ticket=%I64u (%s)", broker_sym, oticket, reason);
      }
      else
      {
         PrintFormat("MBL_DemoExecutor ERROR canceling pending %s ret=%u", broker_sym, g_trade.ResultRetcode());
      }
   }
}

void ManagePendingOrders()
{
   datetime now = TimeCurrent();
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong oticket = OrderGetTicket(i);
      if(oticket == 0) continue;
      if(OrderGetInteger(ORDER_MAGIC) != InpMagic) continue;
      long ttype = OrderGetInteger(ORDER_TYPE_TIME);
      datetime exp_t = (datetime)OrderGetInteger(ORDER_TIME_EXPIRATION);
      if(ttype == ORDER_TIME_SPECIFIED && exp_t > 0 && now >= exp_t)
      {
         string osym = OrderGetString(ORDER_SYMBOL);
         double vol  = OrderGetDouble(ORDER_VOLUME_CURRENT);
         double px   = OrderGetDouble(ORDER_PRICE_OPEN);
         if(g_trade.OrderDelete(oticket))
         {
            LogFill("expire_pending", osym, vol, px, OrderGetString(ORDER_COMMENT));
            PrintFormat("MBL_DemoExecutor expired pending %s ticket=%I64u", osym, oticket);
         }
      }
   }
}

void CloseOwnedPositions(const string broker_sym, const string sleeve, const string reason)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      if(PositionGetString(POSITION_SYMBOL) != broker_sym) continue;
      string pcomment = PositionGetString(POSITION_COMMENT);
      if(!PositionMatchesSleeve(pcomment, sleeve)) continue;
      double vol = PositionGetDouble(POSITION_VOLUME);
      if(g_trade.PositionClose(ticket))
      {
         LogFill("close", broker_sym, vol, g_trade.ResultPrice(), reason);
         PrintFormat("MBL_DemoExecutor closed %s ticket=%I64u (%s)", broker_sym, ticket, reason);
      }
      else
      {
         PrintFormat("MBL_DemoExecutor ERROR closing %s ret=%u", broker_sym, g_trade.ResultRetcode());
      }
   }
}

void ManageTrailingStops()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;

      string sym = PositionGetString(POSITION_SYMBOL);
      long ptype = PositionGetInteger(POSITION_TYPE);
      double entry = PositionGetDouble(POSITION_PRICE_OPEN);
      double cur_sl = PositionGetDouble(POSITION_SL);
      double cur_tp = PositionGetDouble(POSITION_TP);
      datetime open_time = (datetime)PositionGetInteger(POSITION_TIME);
      int digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
      double pt = SymbolInfoDouble(sym, SYMBOL_POINT);

      PosMeta meta;
      GetPosMeta(ticket, meta);

      // Enforce per-signal MaxHoldBars time-stop when configured
      if(meta.max_hold_bars > 0)
      {
         int tf_sec = PeriodSeconds(meta.tf);
         if(tf_sec > 0)
         {
            long elapsed_bars = (long)(TimeCurrent() - open_time) / (long)tf_sec;
            if(elapsed_bars >= meta.max_hold_bars)
            {
               double vol = PositionGetDouble(POSITION_VOLUME);
               if(g_trade.PositionClose(ticket))
               {
                  LogFill("max_hold_close", sym, vol, g_trade.ResultPrice(), meta.sleeve);
                  PrintFormat("MBL_DemoExecutor MaxHold (%d bars) closed %s ticket=%I64u",
                              meta.max_hold_bars, sym, ticket);
               }
               continue;
            }
         }
      }

      double atr = GetCurrentAtr(sym, meta.tf);
      if(atr <= 0.0) continue;

      double bid = SymbolInfoDouble(sym, SYMBOL_BID);
      double ask = SymbolInfoDouble(sym, SYMBOL_ASK);
      if(bid <= 0.0 || ask <= 0.0) continue;

      bool use_be    = (meta.be_trig_atr > 0.0);
      bool use_trail = (meta.trail_atr_mult > 0.0);
      bool use_part  = (meta.sleeve == "" && InpUsePartialTP);

      if(ptype == POSITION_TYPE_BUY)
      {
         double profit_dist = bid - entry;
         if(use_part && !IsPartialDone(ticket) && profit_dist >= InpPartialTrigAtr * atr)
         {
            double vol  = PositionGetDouble(POSITION_VOLUME);
            double vmin = SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN);
            double step = SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP);
            if(step <= 0.0) step = 0.01;
            double close_vol = MathFloor((vol * InpPartialFrac) / step) * step;
            if(close_vol >= vmin && (vol - close_vol) >= vmin)
            {
               if(g_trade.PositionClosePartial(ticket, close_vol))
               {
                  MarkPartialDone(ticket);
                  LogFill("partial_tp", sym, close_vol, g_trade.ResultPrice(), "partial_lock");
               }
            }
            else
            {
               MarkPartialDone(ticket);
            }
         }

         double init_sl = NormalizeDouble(entry - meta.sl_atr_mult * atr, digits);
         double new_sl  = cur_sl;
         double new_tp  = cur_tp;
         if(cur_sl <= 0.0)
            new_sl = init_sl;
         if(cur_tp <= 0.0 && meta.tp_atr_mult > 0.0)
            new_tp = NormalizeDouble(entry + meta.tp_atr_mult * atr, digits);

         if(use_be && profit_dist >= meta.be_trig_atr * atr)
         {
            double be_sl = NormalizeDouble(entry + meta.be_lock_atr * atr, digits);
            if(be_sl > new_sl + pt)
               new_sl = be_sl;
         }
         double trail_act = (meta.sleeve == "" ? InpTrailActivateAtr : 0.0);
         if(use_trail && profit_dist >= trail_act * atr)
         {
            double trail_sl = NormalizeDouble(bid - meta.trail_atr_mult * atr, digits);
            if(trail_sl > new_sl + pt)
               new_sl = trail_sl;
         }
         bool sl_changed = (new_sl > cur_sl + pt && new_sl < bid);
         bool tp_changed = (new_tp > 0.0 && MathAbs(new_tp - cur_tp) > pt && new_tp > ask);
         if(sl_changed || tp_changed)
            g_trade.PositionModify(ticket, sl_changed ? new_sl : cur_sl, tp_changed ? new_tp : cur_tp);
      }
      else if(ptype == POSITION_TYPE_SELL)
      {
         double profit_dist = entry - ask;
         if(use_part && !IsPartialDone(ticket) && profit_dist >= InpPartialTrigAtr * atr)
         {
            double vol  = PositionGetDouble(POSITION_VOLUME);
            double vmin = SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN);
            double step = SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP);
            if(step <= 0.0) step = 0.01;
            double close_vol = MathFloor((vol * InpPartialFrac) / step) * step;
            if(close_vol >= vmin && (vol - close_vol) >= vmin)
            {
               if(g_trade.PositionClosePartial(ticket, close_vol))
               {
                  MarkPartialDone(ticket);
                  LogFill("partial_tp", sym, close_vol, g_trade.ResultPrice(), "partial_lock");
               }
            }
            else
            {
               MarkPartialDone(ticket);
            }
         }

         double init_sl = NormalizeDouble(entry + meta.sl_atr_mult * atr, digits);
         double new_sl  = cur_sl;
         double new_tp  = cur_tp;
         if(cur_sl <= 0.0)
            new_sl = init_sl;
         if(cur_tp <= 0.0 && meta.tp_atr_mult > 0.0)
            new_tp = NormalizeDouble(entry - meta.tp_atr_mult * atr, digits);

         if(use_be && profit_dist >= meta.be_trig_atr * atr)
         {
            double be_sl = NormalizeDouble(entry - meta.be_lock_atr * atr, digits);
            if(new_sl <= 0.0 || be_sl < new_sl - pt)
               new_sl = be_sl;
         }
         double trail_act = (meta.sleeve == "" ? InpTrailActivateAtr : 0.0);
         if(use_trail && profit_dist >= trail_act * atr)
         {
            double trail_sl = NormalizeDouble(ask + meta.trail_atr_mult * atr, digits);
            if(new_sl <= 0.0 || trail_sl < new_sl - pt)
               new_sl = trail_sl;
         }
         bool sl_changed = ((cur_sl <= 0.0 || new_sl < cur_sl - pt) && new_sl > ask);
         bool tp_changed = (new_tp > 0.0 && MathAbs(new_tp - cur_tp) > pt && new_tp < bid);
         if(sl_changed || tp_changed)
            g_trade.PositionModify(ticket, sl_changed ? new_sl : cur_sl, tp_changed ? new_tp : cur_tp);
      }
   }
}

void SyncFromTargetsFile()
{
   string path = InpSubdir + "\\" + InpTargetsFile;
   int fh = FileOpen(path, FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(fh == INVALID_HANDLE)
      return;

   TargetRow rows[];
   int count = 0;
   string sig_concat = "";
   bool header_skipped = false;
   while(!FileIsEnding(fh))
   {
      string line = FileReadString(fh);
      StringTrimLeft(line);
      StringTrimRight(line);
      if(line == "") continue;
      if(!header_skipped)
      {
         header_skipped = true;
         if(StringFind(line, "bar_date,") == 0) continue;
      }
      string parts[];
      int n = StringSplit(line, ',', parts);
      if(n < 6) continue;
      ArrayResize(rows, count + 1);
      rows[count].bar_date       = parts[0];
      rows[count].symbol         = parts[1];
      rows[count].broker_symbol  = parts[2];
      rows[count].target_lots    = StringToDouble(parts[3]);
      rows[count].tf             = parts[4];
      rows[count].comment        = parts[5];
      rows[count].sl_atr_mult    = (n >= 7  && parts[6]  != "") ? StringToDouble(parts[6])       : InpSlAtrMult;
      rows[count].tp_atr_mult    = (n >= 8  && parts[7]  != "") ? StringToDouble(parts[7])       : InpTpAtrMult;
      rows[count].be_trig_atr    = (n >= 9  && parts[8]  != "") ? StringToDouble(parts[8])       : (InpUseBreakeven ? InpBeTrigAtr : 0.0);
      rows[count].be_lock_atr    = (n >= 10 && parts[9]  != "") ? StringToDouble(parts[9])       : InpBeLockAtr;
      rows[count].trail_atr_mult = (n >= 11 && parts[10] != "") ? StringToDouble(parts[10])      : (InpUseTrail ? InpTrailAtrMult : 0.0);
      rows[count].max_hold_bars  = (n >= 12 && parts[11] != "") ? (int)StringToInteger(parts[11]) : 0;
      rows[count].sleeve            = (n >= 13) ? parts[12] : "";
      string etype = (n >= 14) ? parts[13] : "MARKET";
      StringTrimLeft(etype);
      StringTrimRight(etype);
      if(etype == "") etype = "MARKET";
      rows[count].entry_type        = etype;
      rows[count].limit_offset_atr  = (n >= 15 && parts[14] != "") ? StringToDouble(parts[14])       : 0.0;
      rows[count].limit_expiry_bars = (n >= 16 && parts[15] != "") ? (int)StringToInteger(parts[15]) : 0;
      sig_concat += line + "|";
      count++;
   }
   FileClose(fh);

   if(count == 0 || sig_concat == g_last_applied_sig)
      return;

   ArrayResize(g_last_rows, count);
   for(int r = 0; r < count; r++)
      g_last_rows[r] = rows[r];

   // Close any owned positions NOT present in target rows (or with target_lots == 0)
   for(int p = PositionsTotal() - 1; p >= 0; p--)
   {
      ulong ticket = PositionGetTicket(p);
      if(ticket == 0) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      string psym     = PositionGetString(POSITION_SYMBOL);
      string pcomment = PositionGetString(POSITION_COMMENT);
      bool keep = false;
      for(int r = 0; r < count; r++)
      {
         if(rows[r].broker_symbol == psym && rows[r].target_lots != 0.0 && PositionMatchesSleeve(pcomment, rows[r].sleeve))
         {
            keep = true;
            UpsertPosMeta(ticket, rows[r]);
            break;
         }
      }
      if(!keep)
      {
         double cvol = PositionGetDouble(POSITION_VOLUME);
         if(g_trade.PositionClose(ticket))
         {
            LogFill("close", psym, cvol, g_trade.ResultPrice(), "rebalance_exit");
            PrintFormat("MBL_DemoExecutor closed %s ticket=%I64u (rebalance_exit)", psym, ticket);
         }
      }
   }

   // Cancel any owned pending orders NOT present in active LIMIT target rows
   for(int o = OrdersTotal() - 1; o >= 0; o--)
   {
      ulong oticket = OrderGetTicket(o);
      if(oticket == 0) continue;
      if(OrderGetInteger(ORDER_MAGIC) != InpMagic) continue;
      string osym     = OrderGetString(ORDER_SYMBOL);
      string ocomment = OrderGetString(ORDER_COMMENT);
      long   otype    = OrderGetInteger(ORDER_TYPE);
      bool   is_buy_o = (otype == ORDER_TYPE_BUY_LIMIT || otype == ORDER_TYPE_BUY_STOP);
      bool   keep_o   = false;
      for(int r = 0; r < count; r++)
      {
         if(rows[r].broker_symbol == osym &&
            rows[r].target_lots != 0.0 &&
            rows[r].entry_type == "LIMIT" &&
            PositionMatchesSleeve(ocomment, rows[r].sleeve))
         {
            bool same_dir = ((rows[r].target_lots > 0.0 && is_buy_o) || (rows[r].target_lots < 0.0 && !is_buy_o));
            if(same_dir)
            {
               keep_o = true;
               break;
            }
         }
      }
      if(!keep_o)
      {
         double ovol = OrderGetDouble(ORDER_VOLUME_CURRENT);
         double opx  = OrderGetDouble(ORDER_PRICE_OPEN);
         if(g_trade.OrderDelete(oticket))
         {
            LogFill("cancel_pending", osym, ovol, opx, "rebalance_exit");
            PrintFormat("MBL_DemoExecutor canceled pending %s ticket=%I64u (rebalance_exit)", osym, oticket);
         }
      }
   }

   for(int r = 0; r < count; r++)
   {
      string bsym = rows[r].broker_symbol;
      if(!SymbolSelect(bsym, true))
      {
         PrintFormat("MBL_DemoExecutor WARN: SymbolSelect failed for %s", bsym);
         continue;
      }
      double cur_lots    = CurrentOwnedLots(bsym, rows[r].sleeve);
      double cur_pending = CurrentPendingLots(bsym, rows[r].sleeve);
      double tgt_lots    = rows[r].target_lots;
      double step        = SymbolInfoDouble(bsym, SYMBOL_VOLUME_STEP);
      double vmin        = SymbolInfoDouble(bsym, SYMBOL_VOLUME_MIN);
      if(step <= 0.0) step = 0.01;
      if(vmin <= 0.0) vmin = 0.01;

      if(tgt_lots == 0.0)
      {
         if(cur_lots != 0.0)
            CloseOwnedPositions(bsym, rows[r].sleeve, "target_zero");
         if(cur_pending != 0.0)
            CancelOwnedPendingOrders(bsym, rows[r].sleeve, "target_zero");
         continue;
      }

      // Close opposite direction before opening new side
      if((tgt_lots > 0.0 && cur_lots < 0.0) || (tgt_lots < 0.0 && cur_lots > 0.0))
      {
         CloseOwnedPositions(bsym, rows[r].sleeve, "flip_direction");
         cur_lots = 0.0;
      }
      if((tgt_lots > 0.0 && cur_pending < 0.0) || (tgt_lots < 0.0 && cur_pending > 0.0))
      {
         CancelOwnedPendingOrders(bsym, rows[r].sleeve, "flip_direction");
         cur_pending = 0.0;
      }

      if(rows[r].entry_type == "LIMIT" && rows[r].limit_offset_atr > 0.0)
      {
         // Avoid duplicate pending or open orders for the same sleeve
         if(MathAbs(cur_lots) >= vmin || MathAbs(cur_pending) >= vmin)
            continue;

         double order_lots = MathFloor(MathAbs(tgt_lots) / step) * step;
         if(order_lots < vmin)
            continue;

         ENUM_TIMEFRAMES tf_enum = ParseTf(rows[r].tf);
         double atr = GetCurrentAtr(bsym, tf_enum);
         double ask = SymbolInfoDouble(bsym, SYMBOL_ASK);
         double bid = SymbolInfoDouble(bsym, SYMBOL_BID);
         if(atr <= 0.0 || ask <= 0.0 || bid <= 0.0)
            continue;

         double offset = rows[r].limit_offset_atr * atr;
         ENUM_ORDER_TYPE_TIME time_type = ORDER_TIME_GTC;
         datetime exp_time = 0;
         if(rows[r].limit_expiry_bars > 0)
         {
            int tf_sec = PeriodSeconds(tf_enum);
            if(tf_sec > 0)
            {
               exp_time = TimeCurrent() + (datetime)((long)rows[r].limit_expiry_bars * (long)tf_sec);
               time_type = ORDER_TIME_SPECIFIED;
            }
         }

         if(tgt_lots > 0.0)
         {
            double limit_px = NormalizeTickPrice(bsym, ask - offset);
            double sl = (rows[r].sl_atr_mult > 0.0) ? NormalizeTickPrice(bsym, limit_px - rows[r].sl_atr_mult * atr) : 0.0;
            double tp = (rows[r].tp_atr_mult > 0.0) ? NormalizeTickPrice(bsym, limit_px + rows[r].tp_atr_mult * atr) : 0.0;
            if(limit_px > 0.0 && limit_px < ask)
            {
               if(g_trade.BuyLimit(order_lots, limit_px, bsym, sl, tp, time_type, exp_time, rows[r].comment))
               {
                  LogFill("buy_limit", bsym, order_lots, limit_px, rows[r].comment);
                  PrintFormat("MBL_DemoExecutor BUY_LIMIT %s %.2f lots @ %.5f (SL=%.5f, TP=%.5f, exp=%I64d, sleeve=%s)",
                              bsym, order_lots, limit_px, sl, tp, (long)exp_time, rows[r].sleeve);
               }
               else
               {
                  PrintFormat("MBL_DemoExecutor BUY_LIMIT ERR %s ret=%u", bsym, g_trade.ResultRetcode());
               }
            }
         }
         else
         {
            double limit_px = NormalizeTickPrice(bsym, bid + offset);
            double sl = (rows[r].sl_atr_mult > 0.0) ? NormalizeTickPrice(bsym, limit_px + rows[r].sl_atr_mult * atr) : 0.0;
            double tp = (rows[r].tp_atr_mult > 0.0) ? NormalizeTickPrice(bsym, limit_px - rows[r].tp_atr_mult * atr) : 0.0;
            if(limit_px > bid)
            {
               if(g_trade.SellLimit(order_lots, limit_px, bsym, sl, tp, time_type, exp_time, rows[r].comment))
               {
                  LogFill("sell_limit", bsym, order_lots, limit_px, rows[r].comment);
                  PrintFormat("MBL_DemoExecutor SELL_LIMIT %s %.2f lots @ %.5f (SL=%.5f, TP=%.5f, exp=%I64d, sleeve=%s)",
                              bsym, order_lots, limit_px, sl, tp, (long)exp_time, rows[r].sleeve);
               }
               else
               {
                  PrintFormat("MBL_DemoExecutor SELL_LIMIT ERR %s ret=%u", bsym, g_trade.ResultRetcode());
               }
            }
         }
         continue;
      }

      double delta = tgt_lots - cur_lots;
      if(tgt_lots > 0.0 && delta >= vmin)
      {
         double order_lots = MathFloor(delta / step) * step;
         if(order_lots >= vmin)
         {
            double ask = SymbolInfoDouble(bsym, SYMBOL_ASK);
            double atr = GetCurrentAtr(bsym, ParseTf(rows[r].tf));
            int digits = (int)SymbolInfoInteger(bsym, SYMBOL_DIGITS);
            double sl  = (atr > 0.0 && ask > 0.0 && rows[r].sl_atr_mult > 0.0) ? NormalizeDouble(ask - rows[r].sl_atr_mult * atr, digits) : 0.0;
            double tp  = (atr > 0.0 && ask > 0.0 && rows[r].tp_atr_mult > 0.0) ? NormalizeDouble(ask + rows[r].tp_atr_mult * atr, digits) : 0.0;
            if(g_trade.Buy(order_lots, bsym, 0.0, sl, tp, rows[r].comment))
            {
               for(int np = PositionsTotal() - 1; np >= 0; np--)
               {
                  ulong pticket = PositionGetTicket(np);
                  if(pticket != 0 && PositionGetInteger(POSITION_MAGIC) == InpMagic &&
                     PositionGetString(POSITION_SYMBOL) == bsym &&
                     PositionMatchesSleeve(PositionGetString(POSITION_COMMENT), rows[r].sleeve))
                     UpsertPosMeta(pticket, rows[r]);
               }
               LogFill("buy", bsym, order_lots, g_trade.ResultPrice(), rows[r].comment);
               PrintFormat("MBL_DemoExecutor BUY %s %.2f lots (SL=%.5f, TP=%.5f, sleeve=%s)",
                           bsym, order_lots, sl, tp, rows[r].sleeve);
            }
            else
            {
               PrintFormat("MBL_DemoExecutor BUY ERR %s ret=%u", bsym, g_trade.ResultRetcode());
            }
         }
      }
      else if(tgt_lots < 0.0 && (-delta) >= vmin)
      {
         double order_lots = MathFloor((-delta) / step) * step;
         if(order_lots >= vmin)
         {
            double bid = SymbolInfoDouble(bsym, SYMBOL_BID);
            double atr = GetCurrentAtr(bsym, ParseTf(rows[r].tf));
            int digits = (int)SymbolInfoInteger(bsym, SYMBOL_DIGITS);
            double sl  = (atr > 0.0 && bid > 0.0 && rows[r].sl_atr_mult > 0.0) ? NormalizeDouble(bid + rows[r].sl_atr_mult * atr, digits) : 0.0;
            double tp  = (atr > 0.0 && bid > 0.0 && rows[r].tp_atr_mult > 0.0) ? NormalizeDouble(bid - rows[r].tp_atr_mult * atr, digits) : 0.0;
            if(g_trade.Sell(order_lots, bsym, 0.0, sl, tp, rows[r].comment))
            {
               for(int np = PositionsTotal() - 1; np >= 0; np--)
               {
                  ulong pticket = PositionGetTicket(np);
                  if(pticket != 0 && PositionGetInteger(POSITION_MAGIC) == InpMagic &&
                     PositionGetString(POSITION_SYMBOL) == bsym &&
                     PositionMatchesSleeve(PositionGetString(POSITION_COMMENT), rows[r].sleeve))
                     UpsertPosMeta(pticket, rows[r]);
               }
               LogFill("sell", bsym, order_lots, g_trade.ResultPrice(), rows[r].comment);
               PrintFormat("MBL_DemoExecutor SELL %s %.2f lots (SL=%.5f, TP=%.5f, sleeve=%s)",
                           bsym, order_lots, sl, tp, rows[r].sleeve);
            }
            else
            {
               PrintFormat("MBL_DemoExecutor SELL ERR %s ret=%u", bsym, g_trade.ResultRetcode());
            }
         }
      }
   }
   g_last_applied_sig = sig_concat;
}

int OnInit()
{
   if(AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
   {
      Print("SAFETY ABORT: MBL_DemoExecutor only runs on DEMO accounts!");
      return INIT_FAILED;
   }
   if(InpPollSeconds < 1)
   {
      Print("ERROR: InpPollSeconds must be >= 1");
      return INIT_PARAMETERS_INCORRECT;
   }
   g_trade.SetExpertMagicNumber(InpMagic);
   g_trade.SetDeviationInPoints(30);
   FolderCreate(InpSubdir, FILE_COMMON);
   if(!EventSetTimer(InpPollSeconds))
      return INIT_FAILED;

   PrintFormat("MBL_DemoExecutor initialized (Magic=%d, Account=%I64d DEMO)",
               InpMagic, AccountInfoInteger(ACCOUNT_LOGIN));
   SyncFromTargetsFile();
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   EventKillTimer();
}

void OnTimer()
{
   SyncFromTargetsFile();
   ManagePendingOrders();
   ManageTrailingStops();
}

void OnTick()
{
   ManageTrailingStops();
}
//+------------------------------------------------------------------+
