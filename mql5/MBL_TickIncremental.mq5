//+------------------------------------------------------------------+
//| MBL_TickIncremental.mq5                                          |
//| Timer-polled CopyTicksRange incremental collector with overlap.  |
//| Does NOT rely exclusively on OnTick. NO order_send / trading.    |
//| UNVERIFIED until compiled and executed in user's MT5 terminal.   |
//+------------------------------------------------------------------+
#property copyright "Copyright 2026, PT Asiifdev Digital Agency (ASIIFDEV)"
#property link      "https://asiifdev.com"
#property version   "1.00"
#property description "ASIIFDEV Market Behavior Lab - Incremental Tick Collector (Read-Only)"

input string InpSymbol         = "XAUUSD";
input int    InpPollSeconds    = 5;
input int    InpOverlapMs      = 5000;
input string InpOutSubdir      = "market_behavior_lab";
input string InpCollectorVer   = "0.1.0";

long g_cursor_msc = 0;

string CursorFile()
{
   string sym = (InpSymbol == "" ? _Symbol : InpSymbol);
   return InpOutSubdir + "\\cursor_" + sym + ".txt";
}

void LoadCursor()
{
   int fh = FileOpen(CursorFile(), FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(fh != INVALID_HANDLE)
   {
      string s = FileReadString(fh);
      FileClose(fh);
      g_cursor_msc = StringToInteger(s);
   }
   if(g_cursor_msc <= 0)
      g_cursor_msc = (long)TimeCurrent() * 1000 - 60000;
}

void SaveCursor(long val)
{
   int fh = FileOpen(CursorFile(), FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(fh != INVALID_HANDLE)
   {
      FileWriteString(fh, IntegerToString(val));
      FileFlush(fh);
      FileClose(fh);
   }
}

int OnInit()
{
   FolderCreate(InpOutSubdir, FILE_COMMON);
   LoadCursor();
   EventSetTimer(InpPollSeconds);
   PrintFormat("MBL_TickIncremental started for %s, cursor=%I64d", InpSymbol, g_cursor_msc);
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   SaveCursor(g_cursor_msc);
}

void OnTimer()
{
   string sym = (InpSymbol == "" ? _Symbol : InpSymbol);
   string server = AccountInfoString(ACCOUNT_SERVER);
   if(server == "") server = "unknown_server";

   long from_msc = MathMax(0, g_cursor_msc - InpOverlapMs);
   long to_msc   = (long)TimeCurrent() * 1000;
   if(to_msc <= from_msc) return;

   MqlTick ticks[];
   ResetLastError();
   int copied = CopyTicksRange(sym, ticks, COPY_TICKS_ALL, (ulong)from_msc, (ulong)to_msc);
   if(copied <= 0) return;

   string batch_id = StringFormat("inc_%s_%I64d_%I64d", sym, from_msc, to_msc);
   string csv_tmp  = InpOutSubdir + "\\" + batch_id + ".csv.tmp";
   string csv_path = InpOutSubdir + "\\" + batch_id + ".csv";

   int fh = FileOpen(csv_tmp, FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ",");
   if(fh == INVALID_HANDLE) return;

   FileWriteString(fh, "schema_version,batch_id,broker_server,symbol,time,time_msc,bid,ask,last,volume,volume_real,flags,collector_version\n");
   long last_msc = g_cursor_msc;
   for(int i = 0; i < copied; i++)
   {
      last_msc = (long)ticks[i].time_msc;
      string row = StringFormat("mt5_tick_v1,%s,%s,%s,%I64d,%I64d,%.8f,%.8f,%.8f,%I64u,%.8f,%u,%s\n",
                                batch_id, server, sym,
                                (long)ticks[i].time, (long)ticks[i].time_msc,
                                ticks[i].bid, ticks[i].ask, ticks[i].last,
                                ticks[i].volume, ticks[i].volume_real,
                                ticks[i].flags, InpCollectorVer);
      FileWriteString(fh, row);
   }
   FileFlush(fh);
   FileClose(fh);
   FileMove(csv_tmp, FILE_COMMON, csv_path, FILE_COMMON | FILE_REWRITE);

   g_cursor_msc = last_msc;
   SaveCursor(g_cursor_msc);
}
//+------------------------------------------------------------------+
