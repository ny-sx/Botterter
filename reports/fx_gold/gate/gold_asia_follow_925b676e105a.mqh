/* botterter-gold
NAME: gold_asia_follow
TIMEFRAME: M15
FAMILY: gold_session
RATIONALE: >
  Session handover momentum: at 10:00 server time (the London morning) follow the net move of the Asian session, once
  a day, and hold it for the London and early New York hours. Classic method: intraday time-series momentum, the
  first part of the day predicts the rest because larger orders are worked over many hours. Why GOLD: physical and
  exchange demand sets the direction in Shanghai hours and London / COMEX continue it; stops of 1.5 H1 ATR make the
  spread negligible.
  Python (research/gold_screen_20261224f.py, g.py; XM GOLD# M1 2024-01 .. 2026-09-23, entry at the next M1 open, bar
  spread + 0.05, US release windows out), move from the 02:00 open to the 10:00 close above k x ATR(14) of H1, stop
  1.5 and target 3 H1 ATR, at most 480 minutes: k 1.0 (the first form) 419 trades +62.5 R PF 1.38, k 0.5 560 +80.6 R
  PF 1.36 (halves +1 / +28 / +16 / +15 / +14 / +7, newest 180 days +14 R / 109), k 0 699 +93.8 R; decision times
  08:30 .. 12:00 all positive, fading the move -76 R, holding only 240 minutes +22 R. Following an 8-hour move at
  random times makes +10 R (sd 20). At most 14 % of its trades overlap one forward module in the same direction,
  daily correlation at most 0.15. No H4 filter, no volume. k 0.5 and 0 were taken instead of 1.0 because 1.0 gives
  fewer than 50 trades in 90 days; one of about 28 ideas of its run, so part of the figure is selection.
  Built in research run gold-20261223-160107.
PARAMS:
  k: {default: 0.5, grid: [0.5, 0.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldAsiaFollow : public CGoldSignal
  {
private:
   double            m_k;

public:
                     CGoldAsiaFollow(void)
     {
      m_k = 0.5;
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
      // the bar 09:45 .. 10:00 has just closed
      if(b.hour != 9 || b.min != 45)
         return;
      double atr = ctx.Atr(14, 1, PERIOD_H1);
      double c = ctx.Close(1);
      if(atr <= 0.0 || c <= 0.0)
         return;
      // open of today's 02:00 bar
      datetime t0 = ctx.bar_time - 7 * 3600 - 45 * 60;
      double ref = 0.0;
      for(int j = 1; j <= 40; j++)
        {
         datetime t = ctx.Time(j);
         if(t == t0)
           {
            ref = ctx.Open(j);
            break;
           }
         if(t < t0)
            break;
        }
      if(ref <= 0.0)
         return;
      double mv = c - ref;
      if(mv > m_k * atr)
         intent.action = BG_BUY;
      else
         if(mv < -m_k * atr)
            intent.action = BG_SELL;
         else
            return;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = 3.0 * atr;
      intent.max_hold_min = 480;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
     }
  };
