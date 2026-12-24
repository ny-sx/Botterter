/* botterter-gold
NAME: gold_h1_bb_follow_be
TIMEFRAME: M15
FAMILY: gold_breakout
RATIONALE: >
  The entries, stop, target and holding time of gold_h1_bb_follow at its gated parameters, with a break-even exit (human
  decision 2026-12-24, wiki/fx_gold/gold_level_break_vol_be.md): once the trade has gone be % of the way to its target
  it is closed when the price comes back to the entry + 0.05 x the stop distance; a move that ran and came all the way
  back has failed. The entry idea and its evidence are in gold_h1_bb_follow.mqh. Python (M1 bars, newest visible year, R /
  drawdown): +4.6 R / 15.6 R without, +14.6 R / 12.3 R with (whole data: drawdown 15.6 R -> 17.4 R). M1 Python flatters
  exits, so the tester and the gate decide; be 0 = the exit of gold_h1_bb_follow. Not to run beside gold_h1_bb_follow (the
  same trades): a human decides on replacing it. The close comes from the EA, not from a moved server-side stop.
PARAMS:
  be: {default: 75, grid: [0, 75]}
  k: {default: 2.0, grid: [2.0]}
  tp: {default: 1.0, grid: [1.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldH1BbFollowBe : public CGoldSignal
  {
private:
   double            m_be;            // % of the way to the target that arms the break-even exit (0 = off)
   datetime          m_pos_time;      // the trade the state below belongs to
   bool              m_armed;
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
                     CGoldH1BbFollowBe(void)
     {
      m_be = 75.0;
      m_pos_time = 0;
      m_armed = false;
      m_k = 2.0;
      m_tp = 1.0;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "be")
        {
         m_be = value;
         return m_be >= 0.0 && m_be < 100.0;
        }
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

   virtual void      OnTickManage(CGoldContext &ctx, GoldIntent &intent)
     {
      if(m_be <= 0.0 || ctx.position == 0)
         return;
      if(ctx.position_time != m_pos_time)
        {
         m_pos_time = ctx.position_time;
         m_armed = false;
        }
      double tp = ctx.position * (ctx.position_tp - ctx.position_price);
      double sl = ctx.position * (ctx.position_price - ctx.position_sl);
      if(tp <= 0.0 || sl <= 0.0)
         return;
      double gain = (ctx.position > 0) ? ctx.bid - ctx.position_price : ctx.position_price - ctx.ask;
      if(gain >= m_be / 100.0 * tp)
         m_armed = true;
      else
         if(m_armed && gain <= 0.05 * sl)
            intent.action = BG_CLOSE;
     }

   virtual void      Deinit(void)
     {
     }
  };
