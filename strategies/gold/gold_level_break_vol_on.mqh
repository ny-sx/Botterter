/* botterter-gold
NAME: gold_level_break_vol_on
TIMEFRAME: M5
FAMILY: gold_breakout
OVERNIGHT: yes
RATIONALE: >
  gold_level_break_vol's entries (round $50 or H1 fractal breaks in the H4 trend on an M5 bar with tick volume above
  1.5 x its 288-bar median), held over weekday nights with a trailing stop, the first module with OVERNIGHT: yes
  (human decision 2026-12-23: KIWAMI GOLD# has no swap and XM sets no holding limit). Classic method: a
  volume-confirmed breakout in the higher-timeframe trend is the start of a move more often than a quick scalp, and
  trend followers let winners run with a trailing stop instead of a fixed target (Turtle / Donchian style exits).
  Interactive probe 2026-12-23 (research/gold_overnight_probe_20261223.py, XM GOLD# M1 2024-01 .. 2026-09-23, next M1
  open, bar spread + 0.05, US release windows out, flat Friday 22:00 and on the early-close days): the same entries
  with stop 1.5 ATR and a 2.5 ATR trailing stop held up to 3 days made 968 trades +206 R, 0.213 R a trade, PF 1.43,
  every half year positive, against +156 R (PF 1.30) when closed before the daily break. Weekday daily-break gaps are
  small (99th percentile 1.3 H1 ATR); the spread right after the break is about 1.4x the day's median. Lesson from
  gold_level_break_vol_x: M1 Python flatters some exits, so the tester decides.
  Exits (exit, chosen before the test): 0 = stop 1.5 ATR(14), trailing 2.5 ATR, target 8 ATR, at most 3 days;
  1 = stop 1.5 ATR, target 6 ATR, at most 3 days (no trailing). The framework still closes on Friday evening, on the
  early-close days and when a US release window starts.
PARAMS:
  exit: {default: 0, grid: [0, 1]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldLevelBreakVolOn : public CGoldSignal
  {
private:
   double            m_vol;
   int               m_exit;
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
                     CGoldLevelBreakVolOn(void)
     {
      m_vol = 1.5;
      m_exit = 0;
      m_h_e50 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "exit")
        {
         m_exit = (int)MathRound(value);
         return m_exit >= 0 && m_exit <= 1;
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
      intent.max_hold_min = 3 * 1440;
      if(m_exit == 0)
        {
         intent.tp_dist = 8.0 * atr;
         intent.trail_dist = 2.5 * atr;
        }
      else
         intent.tp_dist = 6.0 * atr;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
     }
  };
