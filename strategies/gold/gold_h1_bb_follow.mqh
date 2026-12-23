/* botterter-gold
NAME: gold_h1_bb_follow
TIMEFRAME: M15
FAMILY: gold_breakout
RATIONALE: >
  Bollinger's volatility breakout on H1: the first H1 close outside the 20-bar, 2-deviation band is followed, not
  faded. No volume and no H4 filter, so it is a different rule from the lane's M5 / M15 breakout modules. Why GOLD:
  its session flows (Asia, London, New York) last for hours, and with an H1-sized stop the spread is negligible.
  Python (research/gold_screen_20261223a.py, d.py; XM GOLD# M1 2024-01 .. 2026-09-23, entry at the next M1 open, bar
  spread + 0.05, US release windows out), stop 1 ATR(14) of H1, target 1 ATR, 240 minutes: 800 trades +24.0 R PF
  1.07, halves +1 / +11 / +0 / +3 / +5 / +5, newest 180 days +9 R / 132 PF 1.17. Fading the same signal -65.8 R.
  Neighbours: k 1.5 +12 R, k 2.5 +42 R (399 trades, too rare for the 90-day holdout), target 1.5 ATR +25 R. Random H1
  closes on the same side of the mean: -7 R, sd 21, so the edge is small (about 1.5 sd) and not proven.
  Built in research run gold-20261223-040107; one of about 32 ideas screened in it.
  Signal when an H1 bar closes (server hours 02 .. 20, weekdays), one position.
PARAMS:
  k: {default: 2.0, grid: [2.0]}
  tp: {default: 1.0, grid: [1.0, 1.5]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldH1BbFollow : public CGoldSignal
  {
private:
   double            m_k;
   double            m_tp;

   // mean and population deviation of n closes from `shift` on; false when a bar is missing
   bool              Bands(CGoldContext &ctx, const int shift, const ENUM_TIMEFRAMES tf, double &m, double &sd)
     {
      double s = 0.0, s2 = 0.0;
      for(int j = shift; j < shift + 20; j++)
        {
         double v = ctx.Close(j, tf);
         if(v <= 0.0)
            return false;
         s += v;
         s2 += v * v;
        }
      m = s / 20.0;
      double var = s2 / 20.0 - m * m;
      if(var <= 0.0)
         return false;
      sd = MathSqrt(var);
      return true;
     }

public:
                     CGoldH1BbFollow(void)
     {
      m_k = 2.0;
      m_tp = 1.0;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "k")
        {
         m_k = value;
         return true;
        }
      if(key == "tp")
        {
         m_tp = value;
         return true;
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
      if(b.min != 45 || b.hour < 2 || b.hour > 20)
         return;
      // the H1 bar that has just closed must be the newest closed one
      if(ctx.Time(1, PERIOD_H1) + 3600 != ctx.bar_time + 900)
         return;
      double atr = ctx.Atr(14, 1, PERIOD_H1);
      double m1, s1, m2, s2;
      if(atr <= 0.0 || !Bands(ctx, 1, PERIOD_H1, m1, s1) || !Bands(ctx, 2, PERIOD_H1, m2, s2))
         return;
      double c1 = ctx.Close(1, PERIOD_H1);
      double c2 = ctx.Close(2, PERIOD_H1);
      int dir = 0;
      if(c1 > m1 + m_k * s1 && c2 <= m2 + m_k * s2)
         dir = 1;
      else
         if(c1 < m1 - m_k * s1 && c2 >= m2 - m_k * s2)
            dir = -1;
      if(dir == 0)
         return;
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = atr;
      intent.tp_dist = m_tp * atr;
      intent.max_hold_min = 240;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
     }
  };
