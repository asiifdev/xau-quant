//+------------------------------------------------------------------+
//| MBL_DemoExecutor.mq5                                             |
//| DEMO-ONLY Hybrid EA reading adaptive_hybrid_v2 targets from      |
//| FILE_COMMON\market_behavior_lab\mbl_v2_targets.csv               |
//| Hard-locked to ACCOUNT_TRADE_MODE_DEMO. Isolated via Magic 99002.|
//+------------------------------------------------------------------+
#property copyright "Copyright 2026, PT Asiifdev Digital Agency (ASIIFDEV)"
#property link      "https://asiifdev.com"
#property version   "1.00"
#property description "ASIIFDEV Market Behavior Lab - Demo-Only Adaptive Hybrid V2 Executor"

#include <Trade\Trade.mqh>

input int      InpMagic            = 99002;
input int      InpPollSeconds      = 10;
input double   InpSlAtrMult        = 2.0;
input double   InpTrailAtrMult     = 2.0;
input double   InpTrailActivateAtr = 1.5;
input int      InpAtrPeriod        = 14;
input string   InpSubdir           = "market_behavior_lab";
input string   InpTargetsFile      = "mbl_v2_targets.csv";
input string   InpFillsFile        = "mbl_v2_fills.jsonl";

CTrade g_trade;
string g_last_applied_sig = "";

struct TargetRow
{
   string bar_date;
   string symbol;
   string broker_symbol;
   double target_lots;
   string tf;
   string comment;
};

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
   if(tf_str == "H1") return PERIOD_H1;
   if(tf_str == "H4") return PERIOD_H4;
   return PERIOD_D1;
}

double CurrentOwnedLots(const string broker_sym)
{
   double total = 0.0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      if(PositionGetString(POSITION_SYMBOL) != broker_sym) continue;
      long ptype = PositionGetInteger(POSITION_TYPE);
      double vol = PositionGetDouble(POSITION_VOLUME);
      total += (ptype == POSITION_TYPE_BUY ? vol : -vol);
   }
   return total;
}

void CloseOwnedPositions(const string broker_sym, const string reason)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      if(PositionGetString(POSITION_SYMBOL) != broker_sym) continue;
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
      int digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
      double pt = SymbolInfoDouble(sym, SYMBOL_POINT);

      // Use H1 ATR for responsive trailing management
      double atr = GetCurrentAtr(sym, PERIOD_H1);
      if(atr <= 0.0) continue;

      double bid = SymbolInfoDouble(sym, SYMBOL_BID);
      double ask = SymbolInfoDouble(sym, SYMBOL_ASK);
      if(bid <= 0.0 || ask <= 0.0) continue;

      if(ptype == POSITION_TYPE_BUY)
      {
         double init_sl = NormalizeDouble(entry - InpSlAtrMult * atr, digits);
         double new_sl = cur_sl;
         if(cur_sl <= 0.0)
            new_sl = init_sl;
         else if((bid - entry) >= InpTrailActivateAtr * atr)
         {
            double trail_sl = NormalizeDouble(bid - InpTrailAtrMult * atr, digits);
            if(trail_sl > cur_sl + pt)
               new_sl = trail_sl;
         }
         if(new_sl > cur_sl + pt && new_sl < bid)
            g_trade.PositionModify(ticket, new_sl, cur_tp);
      }
      else if(ptype == POSITION_TYPE_SELL)
      {
         double init_sl = NormalizeDouble(entry + InpSlAtrMult * atr, digits);
         double new_sl = cur_sl;
         if(cur_sl <= 0.0)
            new_sl = init_sl;
         else if((entry - ask) >= InpTrailActivateAtr * atr)
         {
            double trail_sl = NormalizeDouble(ask + InpTrailAtrMult * atr, digits);
            if(cur_sl <= 0.0 || trail_sl < cur_sl - pt)
               new_sl = trail_sl;
         }
         if((cur_sl <= 0.0 || new_sl < cur_sl - pt) && new_sl > ask)
            g_trade.PositionModify(ticket, new_sl, cur_tp);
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
      rows[count].bar_date      = parts[0];
      rows[count].symbol        = parts[1];
      rows[count].broker_symbol = parts[2];
      rows[count].target_lots   = StringToDouble(parts[3]);
      rows[count].tf            = parts[4];
      rows[count].comment       = parts[5];
      sig_concat += line + "|";
      count++;
   }
   FileClose(fh);

   if(count == 0 || sig_concat == g_last_applied_sig)
      return;

   // Close any owned positions NOT present in target rows (or with target_lots == 0)
   for(int p = PositionsTotal() - 1; p >= 0; p--)
   {
      ulong ticket = PositionGetTicket(p);
      if(ticket == 0) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      string psym = PositionGetString(POSITION_SYMBOL);
      bool keep = false;
      for(int r = 0; r < count; r++)
      {
         if(rows[r].broker_symbol == psym && rows[r].target_lots > 0.0)
         {
            keep = true;
            break;
         }
      }
      if(!keep)
         CloseOwnedPositions(psym, "rebalance_exit");
   }

   for(int r = 0; r < count; r++)
   {
      string bsym = rows[r].broker_symbol;
      if(!SymbolSelect(bsym, true))
      {
         PrintFormat("MBL_DemoExecutor WARN: SymbolSelect failed for %s", bsym);
         continue;
      }
      double cur_lots = CurrentOwnedLots(bsym);
      double tgt_lots = rows[r].target_lots;
      double step     = SymbolInfoDouble(bsym, SYMBOL_VOLUME_STEP);
      double vmin     = SymbolInfoDouble(bsym, SYMBOL_VOLUME_MIN);
      if(step <= 0.0) step = 0.01;
      if(vmin <= 0.0) vmin = 0.01;

      if(tgt_lots <= 0.0 && cur_lots != 0.0)
      {
         CloseOwnedPositions(bsym, "target_zero");
         continue;
      }
      double delta = tgt_lots - cur_lots;
      if(delta >= vmin)
      {
         double order_lots = MathFloor(delta / step) * step;
         if(order_lots >= vmin)
         {
            double ask = SymbolInfoDouble(bsym, SYMBOL_ASK);
            double atr = GetCurrentAtr(bsym, ParseTf(rows[r].tf));
            int digits = (int)SymbolInfoInteger(bsym, SYMBOL_DIGITS);
            double sl  = (atr > 0.0 && ask > 0.0) ? NormalizeDouble(ask - InpSlAtrMult * atr, digits) : 0.0;
            if(g_trade.Buy(order_lots, bsym, 0.0, sl, 0.0, rows[r].comment))
            {
               LogFill("buy", bsym, order_lots, g_trade.ResultPrice(), rows[r].comment);
               PrintFormat("MBL_DemoExecutor BUY %s %.2f lots (SL=%.5f)", bsym, order_lots, sl);
            }
            else
            {
               PrintFormat("MBL_DemoExecutor BUY ERR %s ret=%u", bsym, g_trade.ResultRetcode());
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
   ManageTrailingStops();
}

void OnTick()
{
   ManageTrailingStops();
}
//+------------------------------------------------------------------+
