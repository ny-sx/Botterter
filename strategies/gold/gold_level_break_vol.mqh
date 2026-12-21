/* botterter-gold
NAME: gold_level_break_vol
TIMEFRAME: M5
FAMILY: gold_breakout
RATIONALE: >
  Volume-confirmed breakouts of obvious levels, with the H4 trend. Classic method: a break that comes with unusual
  participation (volume) is more likely to be real than a quiet poke through a level (O'Neil / Wyckoff style volume
  confirmation; on spot FX-style CFDs the tick count stands in for volume). Gold's obvious levels are the $50 round
  numbers and the latest H1 swing high / low, where stops cluster. On XM GOLD# M1 2024-01 .. 2026-07-10 (Python,
  research/gold_screen_20261221d.py / _e.py: next M1 open, bar spread + 0.05, US release windows out), round $50 or
  H1 fractal breaks in the H4 trend on an M5 bar whose tick count is above 1.5 x the median of the last 288 bars:
  965 trades (1.5 a day) +155 R PF 1.35, every half year positive (+42 / +16 / +51 / +13 / +37); above 2.0 x: 446
  trades +94 R PF 1.49. The same breaks on normal tick counts are weak (round $50 + H4: 673 trades +35 R PF 1.10).
  About 70 % of the signal bars are also high-volatility bars (gold_level_break_hv), so the two are related; this
  one keys on participation in the bar itself, not on the recent ATR, and leaves out prior-day levels (weak with
  volume: 461 trades +19 R).
  Signal on a closed M5 bar, server hours 02 .. 21, weekdays, one position: the bar's tick volume / median tick
  volume of the last 288 M5 bars (including it) is above vol; the bar breaks (a) a $50 multiple (opened below it,
  high reached it, closed more than 0.3 ATR beyond) or (b) the latest confirmed H1 5-bar fractal high / low
  (previous M5 close on the other side); a buy wins over a sell on the same bar; the last closed H4 bar is on the
  same side of H4 EMA(50). Stop 1.5 ATR(14), target 2 ATR, at most 120 minutes.
  Note (gold-20261221-160108): rules unchanged. Resubmitted because gate job 5 (vd11ecc68eab3) stopped without any
  evaluation ("the framework wrote no summary", a tester flake). Python on the newly visible months (to 2026-09-21):
  1,048 trades +156 R PF 1.32; newest 180 days +15 R / 206 trades PF 1.14; 2026-07..09 -4 R / 93 trades.
PARAMS:
  vol: {default: 1.5, grid: [1.5, 2.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldLevelBreakVol : public CGoldSignal
  {
private:
   double            m_vol;
   int               m_h_e50;

   // the latest H1 5-bar fractal high (want_high) or low whose two right-hand bars have closed (shift >= 3)
   double            Fractal(CGoldContext &ctx, const bool want_high)
     {
      for(int j = 3; j < 500; j++)
        {
         if(want_high)
           {
            double v = ctx.High(j, PERIOD_H1);
            if(v <= 0.0)
               return 0.0;
            if(v > ctx.High(j - 1, PERIOD_H1) && v > ctx.High(j - 2, PERIOD_H1) &&
               v > ctx.High(j + 1, PERIOD_H1) && v > ctx.High(j + 2, PERIOD_H1))
               return v;
           }
         else
           {
            double v = ctx.Low(j, PERIOD_H1);
            if(v <= 0.0)
               return 0.0;
            if(v < ctx.Low(j - 1, PERIOD_H1) && v < ctx.Low(j - 2, PERIOD_H1) &&
               v < ctx.Low(j + 1, PERIOD_H1) && v < ctx.Low(j + 2, PERIOD_H1))
               return v;
           }
        }
      return 0.0;
     }

   // tick volume of the last closed bar divided by the median of the last 288 closed bars (0 when unknown)
   double            VolumeRatio(CGoldContext &ctx)
     {
      double v[];
      if(ArrayResize(v, 288) != 288)
         return 0.0;
      for(int j = 0; j < 288; j++)
        {
         v[j] = (double)ctx.Volume(j + 1);
         if(v[j] <= 0.0)
            return 0.0;
        }
      double last = v[0];
      ArraySort(v);
      double med = 0.5 * (v[143] + v[144]);
      if(med <= 0.0)
         return 0.0;
      return last / med;
     }

public:
                     CGoldLevelBreakVol(void)
     {
      m_vol = 1.5;
      m_h_e50 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "vol")
        {
         m_vol = value;
         return true;
        }
      return false;
     }

   virtual bool      Init(CGoldContext &ctx)
     {
      m_h_e50 = iMA(ctx.Symbol(), PERIOD_H4, 50, 0, MODE_EMA, PRICE_CLOSE);
      return m_h_e50 != INVALID_HANDLE;
     }

   virtual void      OnBar(CGoldContext &ctx, GoldIntent &intent)
     {
      if(ctx.position != 0)
         return;
      MqlDateTime b;
      TimeToStruct(ctx.bar_time, b);
      if(b.day_of_week == 0 || b.day_of_week == 6)
         return;
      if(b.hour < 2 || b.hour > 21)
         return;
      double atr = ctx.Atr(14, 1);
      if(atr <= 0.0)
         return;
      double o = ctx.Open(1);
      double h = ctx.High(1);
      double l = ctx.Low(1);
      double c = ctx.Close(1);
      double pc = ctx.Close(2);
      if(o <= 0.0 || pc <= 0.0)
         return;
      // (a) round $50
      double up = MathCeil(o / 50.0) * 50.0;
      double dn = MathFloor(o / 50.0) * 50.0;
      bool buy = (o < up && h >= up && c > up + 0.3 * atr);
      bool sell = (o > dn && l <= dn && c < dn - 0.3 * atr);
      // (b) the latest confirmed H1 fractal high / low
      double sh = Fractal(ctx, true);
      double sl = Fractal(ctx, false);
      if(sh > 0.0 && c > sh && pc <= sh)
         buy = true;
      if(sl > 0.0 && c < sl && pc >= sl)
         sell = true;
      int dir = buy ? 1 : (sell ? -1 : 0);
      if(dir == 0)
         return;
      double hc = ctx.Close(1, PERIOD_H4);
      double h50 = ctx.Buffer(m_h_e50, 0, 1);
      if(hc <= 0.0 || h50 == EMPTY_VALUE)
         return;
      if(dir > 0 && !(hc > h50))
         return;
      if(dir < 0 && !(hc < h50))
         return;
      if(VolumeRatio(ctx) <= m_vol)
         return;
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = 2.0 * atr;
      intent.max_hold_min = 120;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
     }
  };
