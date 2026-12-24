/* botterter-gold
NAME: gold_week_stretch
TIMEFRAME: M15
FAMILY: gold_trend
OVERNIGHT: yes
RATIONALE: >
  Slow time-series momentum: when the M15 close moves more than 1.5, 2.0 or 2.5 standard deviations away from its mean
  of the last 480 bars (about one trading week), enter in the direction of the move at the bar that crosses the level.
  Classic basis: a moving-average band breakout (Bollinger / trend followers' channel rules) on a weekly look-back;
  GOLD trends for days when large buyers (central banks, funds) spread their orders, and fades of the same stretch
  lose. No H4, volume or session filter on purpose: the forward modules nearly all share those.
  Python (XM GOLD# M1 2024-01 .. 2026-09-23, bar spread + 0.05, release windows out, flat Friday 22:00 and on
  early-close days): 678 trades +107.3 R, PF 1.35, all six half years positive (+8 +12 +21 +36 +22 +9), newest 180 days
  +22 R / 109, drawdown 10.1 R. Look-backs of 288, 384 and 672 bars are positive too (+56 .. +81 R with a 3 ATR target).
  Stop 1.5 x, target 4 x ATR(14) of H1, at most one day, held over weekday nights: with the same entries closed before
  the daily break every exit tried earned less. Weak points: most of the profit comes from longs, and against random
  busy bars on the H4 side the newest 180 days beat 87 % of the draws (90 % for random bars on the week's side).
  be = break-even exit (human decision 2026-12-24): in Python it changes nothing (+107.3 R, drawdown 10.1 R), so the
  gate chooses.
PARAMS:
  be: {default: 0, grid: [0, 75]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldWeekStretch : public CGoldSignal
  {
private:
   double            m_be;            // % of the way to the target that arms the break-even exit (0 = off)
   datetime          m_pos_time;      // the trade the state below belongs to
   bool              m_armed;

   // z score of the close at `shift` against the 480 closes up to and including it
   bool              ZScore(CGoldContext &ctx, const int shift, double &z)
     {
      const int n = 480;
      double sum = 0.0;
      double sq = 0.0;
      double ref = ctx.Close(shift);
      if(ref <= 0.0)
         return false;
      for(int i = 0; i < n; i++)
        {
         double v = ctx.Close(shift + i);
         if(v <= 0.0)
            return false;
         sum += v - ref;
         sq += (v - ref) * (v - ref);
        }
      double var = (sq - sum * sum / n) / (n - 1);
      if(var <= 0.0)
         return false;
      z = -(sum / n) / MathSqrt(var);
      return true;
     }

public:
                     CGoldWeekStretch(void)
     {
      m_be = 0.0;
      m_pos_time = 0;
      m_armed = false;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "be")
        {
         m_be = value;
         return m_be >= 0.0 && m_be < 100.0;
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
      double z = 0.0;
      double p = 0.0;
      if(!ZScore(ctx, 1, z) || MathAbs(z) <= 1.5)
         return;
      if(!ZScore(ctx, 2, p))
         return;
      int dir = 0;
      for(double k = 1.5; k < 2.6; k += 0.5)
        {
         if(z > k && p <= k)
            dir = 1;
         if(z < -k && p >= -k)
            dir = -1;
        }
      if(dir == 0)
         return;
      double atr = ctx.Atr(14, 1, PERIOD_H1);
      if(atr <= 0.0)
         return;
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = 4.0 * atr;
      intent.max_hold_min = 1440;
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
