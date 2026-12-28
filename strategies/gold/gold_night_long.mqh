/* botterter-gold
NAME: gold_night_long
TIMEFRAME: M15
FAMILY: gold_session
OVERNIGHT: yes
RATIONALE: >
  Night drift, a classic session effect: gold has gained mostly outside the US day, in the hours of the daily break and
  the start of Asia, when Asian buyers follow a day that closed up. When the M15 bar 20:00 .. 20:15 (server, Monday to
  Thursday) closes above the open of the server day, buy and hold until 04:00. Long only. Stop 3 and target 6 x ATR(14)
  of H1: wide on purpose, the exit is the clock.
  Screened 2026-12-24 and dropped then ("too rare", part of the bull market); taken up once more at the human's request
  of 2026-12-29 (wiki/fx_gold/prereg_20261229_reeval.md) against the stable bar of 2026-12-28, rule unchanged.
  Python (XM GOLD# M1 2024-01 .. 2026-09-29, bar spread + 0.05, release windows out): 310 trades +26.3 R, PF 1.74, all six
  half years above 0 (+3.1 +1.6 +9.3 +3.4 +5.4 +3.6), newest 180 days +8.2 R / 50, drawdown 2.2 R. 2015-08 .. 2020:
  +0.035 R a trade / 562. Beats 100 % of random longs, six neighbours have a mean t of +2.85, 32 % of the trades are
  entered while gold_slow_pool holds the same side.
  Weak points: 69 near misses were looked at together and as many pass by luck as passed; long only, so part of it is the
  bull market since 2024; the stop is about 3 % of a 300,000 JPY account at 0.01 lot.
  Break-even exit (human decision 2026-12-24): changes no trade in Python (the target is hardly ever near), left out.
PARAMS:
  hour: {default: 20, grid: [20]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldNightLong : public CGoldSignal
  {
private:
   int               m_hour;          // server hour of the signal bar

public:
                     CGoldNightLong(void)
     {
      m_hour = 20;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "hour")
        {
         m_hour = (int)value;
         return m_hour >= 2 && m_hour <= 21;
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
      if(b.day_of_week < 1 || b.day_of_week > 4 || b.hour != m_hour || b.min != 0)
         return;
      // the last bar before a holiday is reported closed only when the market opens again: no entry then
      if(ctx.server_time - ctx.bar_time > 1500)
         return;
      double c = ctx.Close(1);
      double atr = ctx.Atr(14, 1, PERIOD_H1);
      if(c <= 0.0 || atr <= 0.0)
         return;
      // open of the first M15 bar of this server day
      datetime day = ctx.bar_time - (b.hour * 3600 + b.min * 60);
      double open = 0.0;
      for(int j = 1; j <= 100; j++)
        {
         datetime t = ctx.Time(j);
         if(t <= 0 || t < day)
            break;
         open = ctx.Open(j);
        }
      if(open <= 0.0 || c <= open)
         return;
      intent.action = BG_BUY;
      intent.sl_dist = 3.0 * atr;
      intent.tp_dist = 6.0 * atr;
      intent.max_hold_min = 465;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
     }
  };
