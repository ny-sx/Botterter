/* botterter-gold
NAME: gold_bb_reentry_h15
TIMEFRAME: M15
FAMILY: gold_reversion
RATIONALE: >
  The entries, stop and target of gold_bb_reentry at its gated parameters, held 1.5 x as long (270 instead of 180
  minutes; human decision 2026-12-24, wiki/fx_gold/technique_map.md): a trade that has reached neither its stop nor its
  target is given more time. The entry idea and its evidence are in gold_bb_reentry.mqh. Python (M1 bars, 2024-01 ..
  2026-09-23) on all 10 forward modules together: +644 R -> +702 R, 9 of 10 modules and every half year better, whole
  drawdown 48.7 R -> 53.0 R, newest year 34.1 R -> 28.7 R; x2 and x3 alike. One of about 30 variants measured, so the
  tester decides; hold 180 = the exit of gold_bb_reentry. Not to run beside gold_bb_reentry (the same
  trades): a human decides on replacing it.
PARAMS:
  hold: {default: 270, grid: [180, 270]}
  k: {default: 2.0, grid: [2.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldBbReentryH15 : public CGoldSignal
  {
private:
   int               m_hold;          // minutes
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
                     CGoldBbReentryH15(void)
     {
      m_hold = 270;
      m_k = 2.0;
      m_h_e50 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "hold")
        {
         m_hold = (int)MathRound(value);
         return m_hold > 0;
        }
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
      intent.max_hold_min = m_hold;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
     }
  };
