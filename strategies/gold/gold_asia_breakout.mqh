/* botterter-gold
NAME: gold_asia_breakout
TIMEFRAME: M15
FAMILY: gold_session
RATIONALE: >
  Classic Asian-range breakout. Gold trades thinly in Asia, so the Asian session usually builds a narrow range; when
  London opens, the large spot and futures order flow (the London fix desks, then COMEX) often breaks that range and
  the move tends to run for a few hours. XM's server clock follows the New York close (UTC+2 / UTC+3), so London's
  open sits at about 10:00 server time all year and the Asian range is 01:00 .. 10:00. The first closed M15 bar
  beyond the range between 10:00 and 14:00 enters in its direction, at most one trade a day. The stop sits inside
  the range (sl_frac of its width, at least one M15 ATR), the target at rr times the stop; the framework closes
  before the daily break. Days whose Asian range is already wider than the daily ATR are skipped (the move is gone).
PARAMS:
  sl_frac: {default: 0.5, grid: [0.5, 1.0]}
  rr: {default: 1.5, grid: [1.5, 2.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldAsiaBreakout : public CGoldSignal
  {
private:
   double            m_sl_frac;
   double            m_rr;
   long              m_last_day;

public:
                     CGoldAsiaBreakout(void)
     {
      m_sl_frac = 0.5;
      m_rr = 1.5;
      m_last_day = -1;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "sl_frac")
        {
         m_sl_frac = value;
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
      long day = (long)ctx.bar_time / 86400;
      if(day == m_last_day)
         return;
      MqlDateTime b;
      TimeToStruct(ctx.bar_time, b);
      int hm = b.hour * 100 + b.min;
      if(hm < 1000 || hm >= 1400)
         return;
      double hi, lo;
      if(!ctx.DayRange(100, 1000, hi, lo))
         return;
      double width = hi - lo;
      double atr_d = ctx.Atr(14, 1, PERIOD_D1);
      double atr = ctx.Atr(14);
      if(width <= 0.0 || atr <= 0.0 || atr_d <= 0.0 || width > atr_d)
         return;
      double c = ctx.Close(1);
      if(c > hi)
         intent.action = BG_BUY;
      else
         if(c < lo)
            intent.action = BG_SELL;
         else
            return;
      m_last_day = day;
      intent.sl_dist = MathMax(m_sl_frac * width, atr);
      intent.tp_dist = m_rr * intent.sl_dist;
      intent.max_hold_min = 600;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
     }
  };
