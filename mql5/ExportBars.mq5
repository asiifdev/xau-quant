//+------------------------------------------------------------------+
//| ExportBars.mq5 - export history bars + symbol specs to CSV        |
//| Run ONCE on any chart: exports every symbol in InpSymbols.        |
//| Output: MQL5/Files/<SYM>_<TF>.csv (epoch secs, BROKER SERVER TIME)|
//|         MQL5/Files/<SYM>_spec.csv                                 |
//+------------------------------------------------------------------+
#property script_show_inputs
#property strict

input string          InpSymbols = "XAUUSD,EURUSD,USDJPY";   // comma separated
input ENUM_TIMEFRAMES InpTF      = PERIOD_M1;
input int             InpYears   = 5;

string TFName(ENUM_TIMEFRAMES tf) { return StringSubstr(EnumToString(tf), 7); }

void ExportSpec(const string sym)
{
   int hs = FileOpen(sym + "_spec.csv", FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(hs == INVALID_HANDLE) return;
   FileWrite(hs, "key", "value");
   FileWrite(hs, "server", AccountInfoString(ACCOUNT_SERVER));
   FileWrite(hs, "digits", (string)SymbolInfoInteger(sym, SYMBOL_DIGITS));
   FileWrite(hs, "point", DoubleToString(SymbolInfoDouble(sym, SYMBOL_POINT), 8));
   FileWrite(hs, "contract_size", DoubleToString(SymbolInfoDouble(sym, SYMBOL_TRADE_CONTRACT_SIZE), 2));
   FileWrite(hs, "tick_value", DoubleToString(SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_VALUE), 5));
   FileWrite(hs, "tick_size", DoubleToString(SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_SIZE), 8));
   FileWrite(hs, "volume_min", DoubleToString(SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN), 4));
   FileWrite(hs, "volume_step", DoubleToString(SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP), 4));
   FileWrite(hs, "stops_level", (string)SymbolInfoInteger(sym, SYMBOL_TRADE_STOPS_LEVEL));
   FileWrite(hs, "swap_long", DoubleToString(SymbolInfoDouble(sym, SYMBOL_SWAP_LONG), 4));
   FileWrite(hs, "swap_short", DoubleToString(SymbolInfoDouble(sym, SYMBOL_SWAP_SHORT), 4));
   FileWrite(hs, "account_currency", AccountInfoString(ACCOUNT_CURRENCY));
   FileWrite(hs, "gmt_offset_now_sec", (string)((long)TimeTradeServer() - (long)TimeGMT()));
   FileClose(hs);
}

void ExportSymbol(const string sym)
{
   if(!SymbolSelect(sym, true)) { Print("Symbol not found: ", sym); return; }
   ExportSpec(sym);

   ResetLastError();
   MqlRates warm[];
   CopyRates(sym, InpTF, 0, 10, warm);                       // forces series creation
   for(int w = 0; w < 60 && !SeriesInfoInteger(sym, InpTF, SERIES_SYNCHRONIZED) && !IsStopped(); w++) Sleep(500);
   PrintFormat("DIAG %s %s: synced=%d bars_count=%d first_local=%s first_server=%s",
               sym, TFName(InpTF), (int)SeriesInfoInteger(sym, InpTF, SERIES_SYNCHRONIZED),
               (int)SeriesInfoInteger(sym, InpTF, SERIES_BARS_COUNT),
               TimeToString((datetime)SeriesInfoInteger(sym, InpTF, SERIES_FIRSTDATE)),
               TimeToString((datetime)SeriesInfoInteger(sym, InpTF, SERIES_SERVER_FIRSTDATE)));

   datetime now  = TimeCurrent();
   datetime from = now - (datetime)((long)InpYears * 365 * 86400);
   datetime srv_first = (datetime)SeriesInfoInteger(sym, InpTF, SERIES_SERVER_FIRSTDATE);
   if(srv_first > 0 && from < srv_first) from = srv_first;
   string fname = sym + "_" + TFName(InpTF) + ".csv";
   int h = FileOpen(fname, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(h == INVALID_HANDLE) { Print("Cannot open ", fname, " err=", GetLastError()); return; }
   FileWrite(h, "time", "open", "high", "low", "close", "tick_volume", "spread");

   long total = 0;
   datetime a = from;
   const int CHUNK = 7 * 86400;
   while(a < now && !IsStopped())
   {
      datetime b = a + CHUNK; if(b > now) b = now;
      MqlRates r[];
      int n = -1, err = 0;
      for(int attempt = 0; attempt < 20 && n < 0 && !IsStopped(); attempt++)
      {
         ResetLastError();
         n = CopyRates(sym, InpTF, a, b, r);
         err = GetLastError();
         if(n < 0) Sleep(1000);
      }
      if(n < 0) PrintFormat("WARN %s chunk %s..%s failed err=%d", sym, TimeToString(a), TimeToString(b), err);
      for(int i = 0; i < n; i++)
         FileWrite(h, (long)r[i].time, r[i].open, r[i].high, r[i].low, r[i].close,
                   r[i].tick_volume, r[i].spread);
      total += MathMax(n, 0);
      a = b + 1;                                              // CopyRates inklusif: hindari bar ganda di batas potongan
      Comment("Exporting ", sym, " ", TFName(InpTF), ": ", total, " bars up to ", TimeToString(a));
   }
   FileClose(h);
   Comment("");
   PrintFormat("DONE %s: %d bars -> MQL5/Files/%s", sym, total, fname);
}

void OnStart()
{
   string syms[];
   int n = StringSplit(InpSymbols, ',', syms);
   for(int i = 0; i < n && !IsStopped(); i++)
   {
      string s = syms[i]; StringTrimLeft(s); StringTrimRight(s);
      if(StringLen(s) > 0) ExportSymbol(s);
   }
   Print("ALL DONE");
}
