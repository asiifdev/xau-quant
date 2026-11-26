//+------------------------------------------------------------------+
//| DumpSignals.mq5 - tulis sinyal historis EA ke CSV untuk uji paritas|
//+------------------------------------------------------------------+
#property script_show_inputs
#property strict
#include "XauTrendSignal.mqh"
input string InpSymbol = "XAUUSD";
input int    InpBars   = 700;
void OnStart()
{
   int h = FileOpen("XauTrend_signals_" + InpSymbol + ".csv", FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(h == INVALID_HANDLE) { Print("open fail ", GetLastError()); return; }
   FileWrite(h, "date_next_bar", "close_used", "sig", "vol");
   int n = 0;
   for(int s = InpBars; s >= 1; s--)      // s = bar terakhir selesai yang dipakai; sinyal berlaku untuk bar s-1
   {
      double sig, vol;
      if(!TrendSignalAt(InpSymbol, s, sig, vol)) continue;
      datetime tb = iTime(InpSymbol, PERIOD_D1, s);
      FileWrite(h, TimeToString(tb, TIME_DATE), DoubleToString(iClose(InpSymbol, PERIOD_D1, s), 3),
                DoubleToString(sig, 6), DoubleToString(vol, 8));
      n++;
   }
   FileClose(h);
   PrintFormat("DONE signals: %d rows -> MQL5/Files/XauTrend_signals_%s.csv", n, InpSymbol);
}
