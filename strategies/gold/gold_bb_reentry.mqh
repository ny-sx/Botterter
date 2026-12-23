/* botterter-gold
NAME: gold_bb_reentry
TIMEFRAME: M15
FAMILY: gold_reversion
RATIONALE: >
  Bollinger re-entry in the direction of the larger trend: in an H4 up-trend (H4 close above its EMA50) an M15 close
  below the lower band (20, k) followed by a close back inside it ends the stretch, so buy. Mirror for down. It is the
  mechanical form of the human's "overshoot, then fade", restricted to the H4 side. Why GOLD: in 2026 its counter-trend
  stretches are many spreads wide and are often retraced within hours.
  Python (research/gold_screen_20261223c.py, d.py; XM GOLD# M1 2024-01 .. 2026-09-23, entry at the next M1 open, bar
  spread + 0.05, US release windows out), stop 1.5 ATR(14), target 2 ATR, 180 minutes, k 2.0: 1,511 trades -10.0 R PF
  0.99, halves -35 / +3 / +5 / -15 / +14 / +17: a rule of the 2026 regime only, newest 180 days +30 R / 262 PF 1.27
  (random bars on the H4 side: +5 R, sd 13). k 1.5: newest 180 days +14 R / 394; k 2.5: +9 R / 120.
  Built in research run gold-20261223-040107; one of about 32 ideas screened in it, picked for its newest months, so a
  part of that figure is selection.
  Signal on a closed M15 bar, server hours 02 .. 21, weekdays, one position.
PARAMS:
  k: {default: 2.0, grid: [2.0, 1.5]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldBbReentry : public CGoldSignal
  {
private:
   double            m_k;
   int               m_h_e50;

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
                     CGoldBbReentry(void)
     {
      m_k = 2.0;
      m_h_e50 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "k")
        {
         m_k = value;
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
      double hc = ctx.Close(1, PERIOD_H4);
      double h50 = ctx.Buffer(m_h_e50, 0, 1);
      if(atr <= 0.0 || hc <= 0.0 || h50 == EMPTY_VALUE)
         return;
      bool up = hc > h50;
      double m1, s1, m2, s2;
      if(!Bands(ctx, 1, PERIOD_M15, m1, s1) || !Bands(ctx, 2, PERIOD_M15, m2, s2))
         return;
      double c1 = ctx.Close(1);
      double c2 = ctx.Close(2);
      int dir = 0;
      if(up && c2 < m2 - m_k * s2 && c1 > m1 - m_k * s1)
         dir = 1;
      else
         if(!up && c2 > m2 + m_k * s2 && c1 < m1 + m_k * s1)
            dir = -1;
      if(dir == 0)
         return;
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = 2.0 * atr;
      intent.max_hold_min = 180;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
     }
  };
