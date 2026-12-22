/* botterter-gold
NAME: gold_bb_vol_break
TIMEFRAME: M5
FAMILY: gold_breakout
RATIONALE: >
  Bollinger band breakout confirmed by volume, in the H4 trend. Classic method: a close outside a 2-sigma band after
  a quiet stretch starts a volatility expansion (Bollinger's own "walking the band"); breakout traders add a volume
  check so that only moves with real participation are taken. Why GOLD: the level-break screens of 2026-12-21/22
  found that tick volume is what separates real gold breaks from failed ones (gold_level_break_vol, gate pass,
  forward since 2026-12-22), and gold trends for hours on the H4 scale. This module takes the same volume and trend
  conditions on a different trigger, the first close outside the band, so that most of its trades are not at round
  numbers or H1 swings (only 369 of 1,647 signal bars are shared with gold_level_break_vol).
  Python (research/gold_screen_20261222a.py / c.py; XM GOLD# M1 2024-01 .. 2026-09-22, entry at the next M1 open,
  bar spread + 0.05, US release windows out): first close outside BB(20, 2) alone loses (7,719 trades -374 R); with
  M5 tick volume > 1.5x the median of the last 288 bars and the H4 trend: 1,334 trades +76 R PF 1.11, halves
  +18 / -7 / +17 / +17 / +31 / -0, since 2026-03-26 (the gate's newest two windows) +13.6 R / 214; the part not
  shared with gold_level_break_vol +23 R / 1,057, since 2026-03-26 +12.4 R / 155. Volume > 2.0: 566 trades +54 R
  PF 1.20. Built in research run gold-20261222-041712.
  Signal on a closed M5 bar, server hours 02 .. 21, weekdays, one position: the close is above the upper band
  (mean + 2 sample standard deviations of the last 20 closes) and the previous close was not above the previous
  upper band (sell: mirror), the last closed H4 bar is on the same side of H4 EMA(50), and the bar's tick volume is
  above vol x the median of the last 288 closed M5 bars. Stop 1.5 ATR(14), target 2 ATR, at most 120 minutes.
PARAMS:
  vol: {default: 1.5, grid: [1.5, 2.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldBbVolBreak : public CGoldSignal
  {
private:
   double            m_vol;
   int               m_h_e50;

   // mean + k * sample standard deviation of the 20 closes from `shift` back
   double            Band(CGoldContext &ctx, const int shift, const double k)
     {
      double s = 0.0, s2 = 0.0;
      for(int j = 0; j < 20; j++)
        {
         double v = ctx.Close(shift + j);
         if(v <= 0.0)
            return 0.0;
         s += v;
         s2 += v * v;
        }
      double m = s / 20.0;
      double var = (s2 - 20.0 * m * m) / 19.0;
      if(var < 0.0)
         var = 0.0;
      return m + k * MathSqrt(var);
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
                     CGoldBbVolBreak(void)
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
      double c = ctx.Close(1);
      double pc = ctx.Close(2);
      if(c <= 0.0 || pc <= 0.0)
         return;
      double ub1 = Band(ctx, 1, 2.0);
      double lb1 = Band(ctx, 1, -2.0);
      double ub2 = Band(ctx, 2, 2.0);
      double lb2 = Band(ctx, 2, -2.0);
      if(ub1 <= 0.0 || lb1 <= 0.0 || ub2 <= 0.0 || lb2 <= 0.0)
         return;
      int dir = 0;
      if(c > ub1 && pc <= ub2)
         dir = 1;
      else
         if(c < lb1 && pc >= lb2)
            dir = -1;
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
