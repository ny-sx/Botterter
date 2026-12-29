/* botterter-gold
NAME: gold_short_haven_fade
TIMEFRAME: M15
FAMILY: gold_reversion
SHORT: yes
SEEN: yes
WHY_NOW: いまは有事の逃げ場がGOLDではなくドル。12/28に米国がキューバを攻撃した日も、GOLDは1%超下げてドルが買われた。だからニュースで急に上がっても続かない。GOLDが逃げ場として買われる普段の相場では効かない。
ENDS_WHEN: 戦争や攻撃などの大きなニュースが出た日に、GOLDの日足が前日より1%以上高く引けたら終わり（逃げ場の役が戻った合図）。
RATIONALE: >
  A fast rise outside the US morning is mostly a headline. While frightened money goes to the dollar, such a rise
  finds no second buyer. When gold rose by at least spike x ATR(14) of H1 (measured before the rise) within 8 M15
  bars, sell the first M15 close that has given back half of it; stop above the high of the rise, 6 hours at most.
  Signals between 02:00 and 15:15 or 19:15 and 22:00 (server), so that no US release is in the window. Short only.
  Known before writing: a similar rule for much larger jumps, both ways, was about 0 since 2024
  (wiki/fx_gold/backlog_done.md). Weak point: few trades; it may fail the check for that alone.
PARAMS:
  spike: {default: 2.0, grid: [2.0]}
  buffer: {default: 0.25, grid: [0.25]}
  rr: {default: 1.5, grid: [1.5]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldShortHavenFade : public CGoldSignal
  {
private:
   double            m_spike;
   double            m_buffer;
   double            m_rr;

   int               Hm(const datetime t)
     {
      MqlDateTime d;
      TimeToStruct(t, d);
      return d.hour * 100 + d.min;
     }

public:
                     CGoldShortHavenFade(void)
     {
      m_spike = 2.0;
      m_buffer = 0.25;
      m_rr = 1.5;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "spike")
        {
         m_spike = value;
         return true;
        }
      if(key == "buffer")
        {
         m_buffer = value;
         return true;
        }
      if(key == "rr")
        {
         m_rr = value;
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
      // the last bar before a break is reported closed only when the market opens again: no entry then
      if(ctx.server_time - ctx.bar_time > 1500)
         return;
      int hm = Hm(ctx.bar_time);
      if(!((hm >= 145 && hm <= 1500) || (hm >= 1900 && hm <= 2145)))
         return;
      double atr = ctx.Atr(14, 3, PERIOD_H1);
      if(atr <= 0.0)
         return;
      // the largest rise from a low to a later high within the last 8 bars
      double lo = ctx.Low(8);
      double rise = 0.0;
      double top = 0.0;
      for(int j = 7; j >= 1; j--)
        {
         if(ctx.High(j) - lo > rise)
           {
            rise = ctx.High(j) - lo;
            top = ctx.High(j);
           }
         lo = MathMin(lo, ctx.Low(j));
        }
      if(rise < m_spike * atr)
         return;
      double half = top - 0.5 * rise;
      if(ctx.Close(1) > half || ctx.Close(2) <= half)
         return;
      intent.action = BG_SELL;
      intent.sl_dist = top - ctx.Close(1) + m_buffer * atr;
      intent.tp_dist = m_rr * intent.sl_dist;
      intent.max_hold_min = 360;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
     }
  };
