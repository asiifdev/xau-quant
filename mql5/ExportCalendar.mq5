//+------------------------------------------------------------------+
//| ExportCalendar.mq5 - export MT5 economic calendar to CSV          |
//| Output: MQL5/Files/calendar.csv  (time = epoch secs, as returned  |
//| by the terminal calendar API; verify the timezone in analysis)    |
//+------------------------------------------------------------------+
#property script_show_inputs
#property strict

input string InpCurrencies = "USD,EUR,JPY,GBP,CNY";   // comma separated
input int    InpYears      = 6;
input ENUM_CALENDAR_EVENT_IMPORTANCE InpMinImportance = CALENDAR_IMPORTANCE_MODERATE;

string Clean(string s)
{
   StringReplace(s, ",", " "); StringReplace(s, "\"", ""); StringReplace(s, "\n", " "); StringReplace(s, "\r", " ");
   return s;
}
// calendar stores numbers as long * 1e6; LONG_MIN = "no value"
string Val(const long v) { return (v == LONG_MIN) ? "" : DoubleToString((double)v / 1000000.0, 6); }

void OnStart()
{
   string cur[];
   int nc = StringSplit(InpCurrencies, ',', cur);
   int h = FileOpen("calendar.csv", FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(h == INVALID_HANDLE) { Print("Cannot open calendar.csv err=", GetLastError()); return; }
   FileWrite(h, "time", "event_id", "currency", "importance", "sector", "frequency", "unit",
             "name", "period", "revision", "actual", "forecast", "prev", "revised_prev", "impact");

   datetime now = TimeCurrent();
   long total = 0;
   for(int c = 0; c < nc && !IsStopped(); c++)
   {
      string ccy = cur[c]; StringTrimLeft(ccy); StringTrimRight(ccy);
      for(int y = InpYears; y >= 0 && !IsStopped(); y--)
      {
         datetime from = now - (datetime)((long)(y + 1) * 365 * 86400);
         datetime to   = now - (datetime)((long)y * 365 * 86400);
         if(y == 0) to = now;
         MqlCalendarValue v[];
         ResetLastError();
         int n = CalendarValueHistory(v, from, to, NULL, ccy);
         if(n < 0) { PrintFormat("WARN %s %d..: err=%d", ccy, y, GetLastError()); continue; }
         for(int i = 0; i < n; i++)
         {
            MqlCalendarEvent ev;
            if(!CalendarEventById(v[i].event_id, ev)) continue;
            if(ev.importance < InpMinImportance) continue;
            FileWrite(h, (long)v[i].time, (long)v[i].event_id, ccy, (int)ev.importance, (int)ev.sector,
                      (int)ev.frequency, (int)ev.unit, Clean(ev.name), (long)v[i].period, (int)v[i].revision,
                      Val(v[i].actual_value), Val(v[i].forecast_value), Val(v[i].prev_value),
                      Val(v[i].revised_prev_value), (int)v[i].impact_type);
            total++;
         }
         Comment("Calendar ", ccy, " year-", y, " total rows ", total);
      }
      PrintFormat("DIAG %s done, rows so far=%d", ccy, total);
   }
   FileClose(h);
   Comment("");
   PrintFormat("DONE calendar: %d rows -> MQL5/Files/calendar.csv", total);
}
