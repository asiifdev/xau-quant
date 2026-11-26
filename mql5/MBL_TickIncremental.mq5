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

string ComputeFileSha256(const string rel_path)
{
   int rh = FileOpen(rel_path, FILE_READ | FILE_BIN | FILE_COMMON);
   if(rh == INVALID_HANDLE) return "ERROR_READ";
   uint sz = (uint)FileSize(rh);
   uchar data[];
   if(sz > 0)
   {
      ArrayResize(data, sz);
      FileReadArray(rh, data, 0, sz);
   }
   FileClose(rh);

   uchar key[];
   uchar hash[];
   int res = CryptEncode(CRYPT_HASH_SHA256, data, key, hash);
   if(res <= 0) return "ERROR_HASH";

   string hex = "";
   for(int i = 0; i < ArraySize(hash); i++)
      hex += StringFormat("%02x", hash[i]);
   return hex;
}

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
   if(InpPollSeconds < 1)
   {
      PrintFormat("ERROR: InpPollSeconds must be >= 1 (got %d)", InpPollSeconds);
      return(INIT_PARAMETERS_INCORRECT);
   }
   if(InpOverlapMs < 0)
   {
      PrintFormat("ERROR: InpOverlapMs must be >= 0 (got %d)", InpOverlapMs);
      return(INIT_PARAMETERS_INCORRECT);
   }

   FolderCreate(InpOutSubdir, FILE_COMMON);
   LoadCursor();
   if(!EventSetTimer(InpPollSeconds))
   {
      PrintFormat("ERROR: EventSetTimer(%d) failed err=%d", InpPollSeconds, GetLastError());
      return(INIT_FAILED);
   }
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
   string csv_name = batch_id + ".csv";
   string csv_path = InpOutSubdir + "\\" + csv_name;

   int fh = FileOpen(csv_tmp, FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ",");
   if(fh == INVALID_HANDLE)
   {
      PrintFormat("ERROR FileOpen %s err=%d", csv_tmp, GetLastError());
      return;
   }

   bool write_ok = true;
   if(FileWriteString(fh, "schema_version,batch_id,broker_server,symbol,time,time_msc,bid,ask,last,volume,volume_real,flags,collector_version\n") == 0)
      write_ok = false;

   long first_msc = 0, last_msc = g_cursor_msc;
   for(int i = 0; i < copied && write_ok; i++)
   {
      if(i == 0) first_msc = (long)ticks[i].time_msc;
      last_msc = (long)ticks[i].time_msc;
      string row = StringFormat("mt5_tick_v1,%s,%s,%s,%I64d,%I64d,%.8f,%.8f,%.8f,%I64u,%.8f,%u,%s\n",
                                batch_id, server, sym,
                                (long)ticks[i].time, (long)ticks[i].time_msc,
                                ticks[i].bid, ticks[i].ask, ticks[i].last,
                                ticks[i].volume, ticks[i].volume_real,
                                ticks[i].flags, InpCollectorVer);
      if(FileWriteString(fh, row) == 0)
         write_ok = false;
   }
   FileFlush(fh);
   FileClose(fh);

   if(!write_ok)
   {
      PrintFormat("ERROR FileWriteString failed for %s err=%d; cursor not advanced", csv_tmp, GetLastError());
      return;
   }

   if(!FileMove(csv_tmp, FILE_COMMON, csv_path, FILE_COMMON | FILE_REWRITE))
   {
      PrintFormat("ERROR FileMove %s -> %s failed err=%d; cursor not advanced", csv_tmp, csv_path, GetLastError());
      return;
   }

   MqlDateTime gmt;
   TimeToStruct(TimeGMT(), gmt);
   string created_iso = StringFormat("%04d-%02d-%02dT%02d:%02d:%02dZ",
                                     gmt.year, gmt.mon, gmt.day, gmt.hour, gmt.min, gmt.sec);

   string sha_hex  = ComputeFileSha256(csv_path);
   string man_tmp  = InpOutSubdir + "\\" + batch_id + ".manifest.json.tmp";
   string man_path = InpOutSubdir + "\\" + batch_id + ".manifest.json";
   int mh = FileOpen(man_tmp, FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(mh == INVALID_HANDLE)
   {
      PrintFormat("ERROR FileOpen %s failed err=%d; cursor not advanced", man_tmp, GetLastError());
      return;
   }

   string mjson = StringFormat(
      "{\n"
      "  \"manifest_schema\": \"mbl_batch_manifest_v1\",\n"
      "  \"batch_id\": \"%s\",\n"
      "  \"collector_version\": \"%s\",\n"
      "  \"terminal_build\": \"%d\",\n"
      "  \"broker_server\": \"%s\",\n"
      "  \"symbol\": \"%s\",\n"
      "  \"requested_from_msc\": %I64d,\n"
      "  \"requested_to_msc\": %I64d,\n"
      "  \"first_tick_time_msc\": %I64d,\n"
      "  \"last_tick_time_msc\": %I64d,\n"
      "  \"row_count\": %d,\n"
      "  \"file_name\": \"%s\",\n"
      "  \"sha256\": \"%s\",\n"
      "  \"capture_mode\": \"incremental_poll\",\n"
      "  \"source_time_basis\": \"unknown\",\n"
      "  \"server_utc_offset_minutes\": null,\n"
      "  \"created_at_utc\": \"%s\",\n"
      "  \"status\": \"complete\"\n"
      "}\n",
      batch_id, InpCollectorVer, TerminalInfoInteger(TERMINAL_BUILD),
      server, sym, from_msc, to_msc,
      first_msc, last_msc,
      copied, csv_name, sha_hex, created_iso
   );
   uint man_written = FileWriteString(mh, mjson);
   FileFlush(mh);
   FileClose(mh);
   if(man_written == 0)
   {
      PrintFormat("ERROR FileWriteString failed for %s err=%d; cursor not advanced", man_tmp, GetLastError());
      return;
   }
   if(!FileMove(man_tmp, FILE_COMMON, man_path, FILE_COMMON | FILE_REWRITE))
   {
      PrintFormat("ERROR FileMove %s -> %s failed err=%d; cursor not advanced", man_tmp, man_path, GetLastError());
      return;
   }

   g_cursor_msc = last_msc;
   SaveCursor(g_cursor_msc);
}
//+------------------------------------------------------------------+
