//+------------------------------------------------------------------+
//| MBL_TickBackfill.mq5                                             |
//| Bounded CopyTicksRange historical collector -> FILE_COMMON CSV   |
//| Read-only market data export. NO order_send / trading functions. |
//| UNVERIFIED until compiled and executed in user's MT5 terminal.   |
//+------------------------------------------------------------------+
#property copyright "Copyright 2026, PT Asiifdev Digital Agency (ASIIFDEV)"
#property link      "https://asiifdev.com"
#property version   "1.00"
#property description "ASIIFDEV Market Behavior Lab - Historical Tick Collector (Read-Only)"
#property script_show_inputs

input string   InpSymbol       = "XAUUSD";
input datetime InpStartTime    = D'2026.11.25 00:00:00';
input datetime InpEndTime      = D'2026.11.26 00:00:00';
input int      InpChunkMinutes = 60;
input string   InpOutSubdir    = "market_behavior_lab";
input string   InpCollectorVer = "0.1.0";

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

void OnStart()
{
   if(InpEndTime <= InpStartTime)
   {
      Print("ERROR: InpEndTime must be > InpStartTime");
      return;
   }
   if(InpChunkMinutes < 1)
   {
      Print("ERROR: InpChunkMinutes must be >= 1");
      return;
   }
   string sym = (InpSymbol == "" ? _Symbol : InpSymbol);
   string server = AccountInfoString(ACCOUNT_SERVER);
   if(server == "") server = "unknown_server";

   FolderCreate(InpOutSubdir, FILE_COMMON);

   long cur_msc = (long)InpStartTime * 1000;
   long end_msc = (long)InpEndTime * 1000;
   long step_msc = (long)InpChunkMinutes * 60 * 1000;

   while(cur_msc < end_msc && !IsStopped())
   {
      long to_msc = MathMin(cur_msc + step_msc - 1, end_msc);
      MqlTick ticks[];
      ResetLastError();
      int copied = CopyTicksRange(sym, ticks, COPY_TICKS_ALL, (ulong)cur_msc, (ulong)to_msc);
      int err = GetLastError();
      if(copied < 0)
      {
         PrintFormat("ERROR CopyTicksRange %s [%I64d..%I64d] err=%d", sym, cur_msc, to_msc, err);
         break;
      }

      string batch_id = StringFormat("%s_%I64d_%I64d", sym, cur_msc, to_msc);
      string csv_tmp  = InpOutSubdir + "\\" + batch_id + ".csv.tmp";
      string csv_name = batch_id + ".csv";
      string csv_path = InpOutSubdir + "\\" + csv_name;

      int fh = FileOpen(csv_tmp, FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ",");
      if(fh == INVALID_HANDLE)
      {
         PrintFormat("ERROR FileOpen %s err=%d", csv_tmp, GetLastError());
         break;
      }

      bool write_ok = true;
      if(FileWriteString(fh, "schema_version,batch_id,broker_server,symbol,time,time_msc,bid,ask,last,volume,volume_real,flags,collector_version\n") <= 0)
         write_ok = false;
      long first_msc = 0, last_msc = 0;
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
         if(FileWriteString(fh, row) <= 0)
            write_ok = false;
      }
      FileFlush(fh);
      FileClose(fh);

      if(!write_ok || !FileMove(csv_tmp, FILE_COMMON, csv_path, FILE_COMMON | FILE_REWRITE))
      {
         PrintFormat("ERROR writing/moving CSV %s err=%d", csv_path, GetLastError());
         break;
      }

      MqlDateTime gmt;
      TimeToStruct(TimeGMT(), gmt);
      string created_iso = StringFormat("%04d-%02d-%02dT%02d:%02d:%02dZ",
                                        gmt.year, gmt.mon, gmt.day, gmt.hour, gmt.min, gmt.sec);

      string sha_hex  = ComputeFileSha256(csv_path);
      string man_tmp  = InpOutSubdir + "\\" + batch_id + ".manifest.json.tmp";
      string man_path = InpOutSubdir + "\\" + batch_id + ".manifest.json";
      int mh = FileOpen(man_tmp, FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
      if(mh != INVALID_HANDLE)
      {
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
            "  \"first_tick_time_msc\": %s,\n"
            "  \"last_tick_time_msc\": %s,\n"
            "  \"row_count\": %d,\n"
            "  \"file_name\": \"%s\",\n"
            "  \"sha256\": \"%s\",\n"
            "  \"capture_mode\": \"historical_backfill\",\n"
            "  \"source_time_basis\": \"unknown\",\n"
            "  \"server_utc_offset_minutes\": null,\n"
            "  \"created_at_utc\": \"%s\",\n"
            "  \"status\": \"complete\"\n"
            "}\n",
            batch_id, InpCollectorVer, TerminalInfoInteger(TERMINAL_BUILD),
            server, sym, cur_msc, to_msc,
            (copied > 0 ? IntegerToString(first_msc) : "null"),
            (copied > 0 ? IntegerToString(last_msc) : "null"),
            copied, csv_name, sha_hex, created_iso
         );
         FileWriteString(mh, mjson);
         FileFlush(mh);
         FileClose(mh);
         FileMove(man_tmp, FILE_COMMON, man_path, FILE_COMMON | FILE_REWRITE);
      }

      PrintFormat("MBL Backfill chunk %s: %d ticks", batch_id, copied);
      cur_msc = to_msc + 1;
   }
}
//+------------------------------------------------------------------+
