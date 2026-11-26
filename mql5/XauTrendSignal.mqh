//+------------------------------------------------------------------+
//| XauTrendSignal.mqh - sinyal trend D1 (identik dgn notebooks/03)   |
//| sig = rata-rata sign(return lookback 20/60/120 hari)  in [-1,1]   |
//| vol = EWMA(span=20) std return harian, annualized (rumus pandas) |
//+------------------------------------------------------------------+
#property strict

double Sgn(const double x) { return (x > 0) ? 1.0 : ((x < 0) ? -1.0 : 0.0); }

// shift = indeks bar D1 terakhir yang SUDAH selesai yang dipakai (1 = kemarin)
bool TrendSignalAt(const string symbol, const int shift, double &sig, double &vol)
{
   const int N = 250;                       // jumlah return untuk EWMA (bobot lama sudah ~0)
   const int need = N + 2;
   double c[];
   ArraySetAsSeries(c, true);
   if(CopyClose(symbol, PERIOD_D1, shift, need, c) < need) return false;   // c[0] = bar 'shift'
   int Ls[3] = {20, 60, 120};
   sig = 0;
   for(int k = 0; k < 3; k++) sig += Sgn(c[0] / c[Ls[k]] - 1.0);
   sig /= 3.0;

   const double a = 2.0 / 21.0;             // span=20
   double w = 1.0, sw = 0, sw2 = 0, sx = 0, sxx = 0;
   for(int i = 0; i < N; i++)
   {
      double r = c[i] / c[i + 1] - 1.0;
      sw += w; sw2 += w * w; sx += w * r; sxx += w * r * r;
      w *= (1.0 - a);
   }
   double m = sx / sw;
   double varb = sxx / sw - m * m;
   double var = varb * (sw * sw) / (sw * sw - sw2);   // koreksi bias ala pandas (bias=False)
   if(var <= 0) return false;
   vol = MathSqrt(var) * MathSqrt(252.0);
   return true;
}
