/* botterter-gold
NAME: gold_session_orb
TIMEFRAME: M5
FAMILY: gold_breakout
RATIONALE: >
  Classic opening-range breakout (Toby Crabel), applied to the two session opens that move gold. The first 30 minutes
  of a session set its opening range; a close beyond it says the session's order flow has picked a side, and in gold
  that side often runs for one to three hours. London: range 10:00 .. 10:30 server time (London's open on XM's
  NY-close clock), entries 10:30 .. 13:00, flat by 15:10 so the trade is never cut by the 8:30 ET US-data window.
  New York: range 16:30 .. 17:00 server time (9:30 .. 10:00 ET, after the 8:30 data and with the US cash open and
  the COMEX pit), entries 17:00 .. 19:00, flat by 21:00. At most one trade per session per day. The stop sits at the
  far side of the range (its width, at least one M5 ATR), the target at rr times the stop. Ranges narrower than four
  median spreads (no information, cost too large) or wider than half the daily ATR (the move is already done) are
  skipped. With trend = 1 a break is taken only in the direction of the last 24 hours (H1 close now vs 24 H1 bars
  ago): the higher-timeframe filter. Built to trade most days (two chances a day) so the gate sees enough trades;
  the exploration test of gold_asia_breakout (one chance a day) showed ~115 trades a year and 42 of 115 exits forced
  by the US release window, which this design avoids by its session exits.
PARAMS:
  rr: {default: 1.5, grid: [1.5, 2.0]}
  trend: {default: 1, grid: [0, 1]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldSessionOrb : public CGoldSignal
  {
private:
   double            m_rr;
   int               m_trend;
   long              m_done_london;
   long              m_done_ny;

public:
                     CGoldSessionOrb(void)
     {
      m_rr = 1.5;
      m_trend = 1;
      m_done_london = -1;
      m_done_ny = -1;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "rr")
        {
         m_rr = value;
         return true;
        }
      if(key == "trend")
        {
         m_trend = (int)value;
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
      long day = (long)ctx.bar_time / 86400;
      MqlDateTime b;
      TimeToStruct(ctx.bar_time, b);
      if(b.day_of_week == 0 || b.day_of_week == 6)
         return;
      int hm = b.hour * 100 + b.min;
      int session = 0;
      int rng_from = 0;
      int rng_to = 0;
      int flat_hm = 0;
      if(hm >= 1030 && hm < 1300 && m_done_london != day)
        {
         session = 1;
         rng_from = 1000;
         rng_to = 1030;
         flat_hm = 1510;
        }
      else
         if(hm >= 1700 && hm < 1900 && m_done_ny != day)
           {
            session = 2;
            rng_from = 1630;
            rng_to = 1700;
            flat_hm = 2100;
           }
      if(session == 0)
         return;
      double hi, lo;
      if(!ctx.DayRange(rng_from, rng_to, hi, lo))
         return;
      double width = hi - lo;
      double atr = ctx.Atr(14);
      double atr_d = ctx.Atr(14, 1, PERIOD_D1);
      if(width <= 0.0 || atr <= 0.0 || atr_d <= 0.0)
         return;
      double spr = MathMax(ctx.spread_median, ctx.spread);
      if(width < 4.0 * spr || width > 0.5 * atr_d)
        {
         if(session == 1)
            m_done_london = day;
         else
            m_done_ny = day;
         return;
        }
      double c = ctx.Close(1);
      int dir = 0;
      if(c > hi)
         dir = 1;
      else
         if(c < lo)
            dir = -1;
      if(dir == 0)
         return;
      // the session has picked a side: one decision per session, taken or filtered
      if(session == 1)
         m_done_london = day;
      else
         m_done_ny = day;
      if(m_trend == 1)
        {
         double h_now = ctx.Close(1, PERIOD_H1);
         double h_ago = ctx.Close(25, PERIOD_H1);
         if(h_now <= 0.0 || h_ago <= 0.0)
            return;
         if(dir > 0 && h_now <= h_ago)
            return;
         if(dir < 0 && h_now >= h_ago)
            return;
        }
      int now_min = b.hour * 60 + b.min + 5;
      int flat_min = (flat_hm / 100) * 60 + (flat_hm % 100);
      int hold = flat_min - now_min;
      if(hold < 30)
         return;
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = MathMax(width, atr);
      intent.tp_dist = m_rr * intent.sl_dist;
      intent.max_hold_min = hold;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
     }
  };
