/* botterter-gold
NAME: gold_slow_break
TIMEFRAME: M15
FAMILY: gold_breakout
OVERNIGHT: yes
RATIONALE: >
  Slow channel breakout (Donchian; the entry of the classic trend followers): when an M15 bar closes beyond the high or
  low of the last 5 or 10 trading days (96 bars each) for the first time, follow it. Close stop (0.75 x ATR(14) of H1),
  far target (8 x), held at most three days over weekday nights: most trades lose a little, a few moves of several days
  pay for them. Why GOLD: large buyers spread their orders over days, and stops sit beyond the extremes of the last
  weeks. No H4, volume or session filter on purpose: the forward modules nearly all share those.
  Built after a review of this lane's research (human decision 2026-12-24): unlike most forward modules it also made
  money before 2024. Python on XM's M1 bars at today's share of costs, release windows out, flat Friday 22:00:
  2015-08 .. 2020: 5 days +0.21 R a trade over 726 trades (5 of 6 years above 0), 10 days +0.34 R over 483 (6 of 6);
  2024-01 .. 2026-09-24: 5 days +0.33 R over 377, 10 days +0.33 R over 272 (3 of 3 years each).
  Weak points: stop and target were chosen on those same years; in 2021-2023, looked at once with the rule fixed, it was
  above 0 but far weaker. The profit hangs on a few big winners, so losing streaks are long. About 25 .. 45 trades in 90
  days: a slow module for the gate. An earlier 5-day break with other exits was weaker (backlog 2026-12-24).
PARAMS:
  days: {default: 10, grid: [5, 10]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldSlowBreak : public CGoldSignal
  {
private:
   int               m_days;          // trading days of 96 M15 bars whose high and low are watched

public:
                     CGoldSlowBreak(void)
     {
      m_days = 10;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "days")
        {
         m_days = (int)value;
         return m_days >= 1 && m_days <= 20;
        }
      return false;
     }

   virtual bool      Init(CGoldContext &ctx)
     {
      return true;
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
      const int n = 96 * m_days;
      if(ctx.Bars() < n + 10)
         return;
      // the n bars before the signal bar are 2 .. n + 1, those before the previous bar 3 .. n + 2
      double hi = ctx.Highest(n - 1, 3);
      double lo = ctx.Lowest(n - 1, 3);
      double c = ctx.Close(1);
      double p = ctx.Close(2);
      if(lo <= 0.0 || c <= 0.0 || p <= 0.0)
         return;
      int dir = 0;
      if(c > MathMax(hi, ctx.High(2)) && p <= MathMax(hi, ctx.High(n + 2)))
         dir = 1;
      if(c < MathMin(lo, ctx.Low(2)) && p >= MathMin(lo, ctx.Low(n + 2)))
         dir = -1;
      if(dir == 0)
         return;
      double atr = ctx.Atr(14, 1, PERIOD_H1);
      if(atr <= 0.0)
         return;
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = 0.75 * atr;
      intent.tp_dist = 8.0 * atr;
      intent.max_hold_min = 4320;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
     }
  };
