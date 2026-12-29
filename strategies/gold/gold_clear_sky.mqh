/* botterter-gold
NAME: gold_clear_sky
TIMEFRAME: M15
FAMILY: gold_trend
OVERNIGHT: yes
RATIONALE: >
  Holders who are under water sell when the price comes back to what they paid (the disposition effect), so old volume
  above the price is supply. When less than 3 % of the tick volume of the last 10 days (920 M15 bars, each bar's volume at
  its typical price) was traded above the close, almost nobody is waiting to get out even, and GOLD's slow buyers meet
  little resistance: buy. When less than 3 % was traded below, the sellers have the same clear way: sell. First crossing
  of the server day only (either side), 02:00 .. 21:59. Stop 1.5 and target 4 x ATR(14) of H1, at most one day, over
  weekday nights: the exit of the slow modules, fixed before the first look.
  Python (XM GOLD# M1 2024-01 .. 2026-09-29, bar spread + 0.05, release windows out): 299 trades +73 R, PF 1.56, half years
  +5.7 +14.6 +15.5 +30.4 +10.4 -3.4, drawdown 10 R; five neighbours named before looking have a mean t of +2.07; beats
  100 % of 200 random entries with the same share of longs. 2015-08 .. 2020: +0.045 R a trade / 585, five of six years.
  Weak points: the newest 180 days made only +1 R / 58 and beat 51 % of the draws; 69 % of the trades are entered while
  gold_week_stretch holds the same side and 54 % while gold_slow_pool does (26 % and 19 % within 15 minutes of their
  entry); at 6 % instead of 3 % little is left (t +0.24); longs made +59 of the 73 R. One of 12 ideas looked at that day.
  Break-even exit (human decision 2026-12-24): +73 -> +70 R with a slightly deeper drawdown in Python, left out. The one
  event named beforehand that breaks the idea (half of the volume on the wrong side) never came within a trade.
PARAMS:
  share: {default: 3, grid: [3]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldClearSky : public CGoldSignal
  {
private:
   double            m_share;         // % of the 10-day tick volume that may lie beyond the close
   int               m_bars;          // M15 bars of the volume window

   // % of the window's volume traded above and below the close of the bar at `shift` (the window ends with that bar)
   bool              Shares(CGoldContext &ctx, const int shift, double &above, double &below)
     {
      double c = ctx.Close(shift);
      if(c <= 0.0)
         return false;
      double all = 0.0;
      double up = 0.0;
      double dn = 0.0;
      for(int i = shift; i < shift + m_bars; i++)
        {
         double p = ctx.Close(i);
         if(p <= 0.0)
            return false;
         p = (p + ctx.High(i) + ctx.Low(i)) / 3.0;
         double v = (double)ctx.Volume(i);
         all += v;
         if(p > c)
            up += v;
         if(p < c)
            dn += v;
        }
      if(all <= 0.0)
         return false;
      above = 100.0 * up / all;
      below = 100.0 * dn / all;
      return true;
     }

   // 1 / -1 when the bar at `shift` is the one where the volume above / below the close falls under the limit, else 0
   int               Crossing(CGoldContext &ctx, const int shift)
     {
      double a = 0.0;
      double b = 0.0;
      double a2 = 0.0;
      double b2 = 0.0;
      if(!Shares(ctx, shift, a, b) || (a >= m_share && b >= m_share))
         return 0;
      if(!Shares(ctx, shift + 1, a2, b2))
         return 0;
      if(a < m_share && a2 >= m_share)
         return 1;
      if(b < m_share && b2 >= m_share)
         return -1;
      return 0;
     }

public:
                     CGoldClearSky(void)
     {
      m_share = 3.0;
      m_bars = 920;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "share")
        {
         m_share = value;
         return m_share > 0.0 && m_share < 50.0;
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
      if(b.day_of_week == 0 || b.day_of_week == 6 || b.hour < 2 || b.hour > 21)
         return;
      double atr = ctx.Atr(14, 1, PERIOD_H1);
      if(atr <= 0.0)
         return;
      int dir = Crossing(ctx, 1);
      if(dir == 0)
         return;
      datetime first = ctx.bar_time - (b.hour - 2) * 3600 - b.min * 60;     // 02:00 of the same day
      for(int s = 2; s < 90; s++)
        {
         datetime t = ctx.Time(s);
         if(t <= 0 || t < first)
            break;
         if(Crossing(ctx, s) != 0)
            return;                                     // not the first of the day
        }
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = 4.0 * atr;
      intent.max_hold_min = 1440;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
     }
  };
