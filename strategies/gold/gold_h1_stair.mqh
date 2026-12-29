/* botterter-gold
NAME: gold_h1_stair
TIMEFRAME: M15
FAMILY: gold_trend
OVERNIGHT: yes
RATIONALE: >
  Higher highs and higher lows, the oldest definition of a trend (Dow), counted on H1: when four H1 bars in a row each
  make a higher high and a higher low than the bar before, buyers have paid up hour after hour without giving anything
  back. GOLD's large orders are worked over many hours, so such a staircase is followed when it points to the side of the
  daily trend (the last closed D1 bar against its EMA(20)). First staircase of the server day only, H1 bars that open
  from 02:00 to 21:00. Shorts mirrored. Stop 1.5 and target 4 x ATR(14) of H1, at most one day, over weekday nights: the
  exit of the slow modules, fixed before the first look.
  Python (XM GOLD# M1 2024-01 .. 2026-09-29, bar spread + 0.05, release windows out): 230 trades +49 R, PF 1.52, all six
  half years above 0 (+5.7 +5.7 +8.4 +13.2 +10.3 +5.8), newest 180 days +15 R / 41, drawdown 10 R. Five neighbours named
  before looking have a mean t of +1.77. Beats 98.5 % of 200 random entries on the D1 side.
  Weak points: 2015-08 .. 2020 made nothing (-0.002 R a trade / 385); three bars instead of four made nothing either
  (t +0.15); longs made +44 of the 49 R; 51 % of the trades are entered while gold_slow_pool holds the same side, and
  since 2024 the others made nothing (-7 R / 113). One of 18 ideas looked at that day.
  Break-even exit (human decision 2026-12-24): +49 -> +44 R with a deeper drawdown in Python, left out. An exit when an H1
  close breaks the bar before it (the one event named before looking): less R in both periods, left out.
PARAMS:
  steps: {default: 4, grid: [4]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldH1Stair : public CGoldSignal
  {
private:
   int               m_steps;         // H1 bars in a row with a higher high and a higher low (mirrored for shorts)
   int               m_ema;           // EMA(20) of D1

   // true when the H1 bars s .. s + m_steps - 1 each step in direction dir against the bar before them
   bool              Stair(CGoldContext &ctx, const int s, const int dir)
     {
      for(int k = s; k < s + m_steps; k++)
        {
         double h0 = ctx.High(k, PERIOD_H1);
         double l0 = ctx.Low(k, PERIOD_H1);
         double h1 = ctx.High(k + 1, PERIOD_H1);
         double l1 = ctx.Low(k + 1, PERIOD_H1);
         if(h0 <= 0.0 || l0 <= 0.0 || h1 <= 0.0 || l1 <= 0.0)
            return false;
         if(dir > 0 ? (h0 <= h1 || l0 <= l1) : (h0 >= h1 || l0 >= l1))
            return false;
        }
      return true;
     }

public:
                     CGoldH1Stair(void)
     {
      m_steps = 4;
      m_ema = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "steps")
        {
         m_steps = (int)value;
         return m_steps >= 2 && m_steps <= 10;
        }
      return false;
     }

   virtual bool      Init(CGoldContext &ctx)
     {
      m_ema = iMA(ctx.Symbol(), PERIOD_D1, 20, 0, MODE_EMA, PRICE_CLOSE);
      return m_ema != INVALID_HANDLE;
     }

   virtual void      OnBar(CGoldContext &ctx, GoldIntent &intent)
     {
      if(ctx.position != 0)
         return;
      MqlDateTime b;
      TimeToStruct(ctx.bar_time, b);
      if(b.day_of_week == 0 || b.day_of_week == 6 || b.hour < 2 || b.hour > 21 || b.min != 45)
         return;
      datetime hour = ctx.bar_time - 2700;              // the H1 bar that this M15 bar completes
      if(ctx.Time(1, PERIOD_H1) != hour)
         return;
      double dc = ctx.Close(1, PERIOD_D1);
      double ema = ctx.Buffer(m_ema, 0, 1);
      double atr = ctx.Atr(14, 1, PERIOD_H1);
      if(dc <= 0.0 || ema == EMPTY_VALUE || ema <= 0.0 || atr <= 0.0)
         return;
      int dir = (dc > ema) ? 1 : -1;
      if(!Stair(ctx, 1, dir))
         return;
      datetime first = hour - (b.hour - 2) * 3600;      // 02:00 of the same day
      for(int s = 2; s < 24; s++)
        {
         datetime t = ctx.Time(s, PERIOD_H1);
         if(t <= 0 || t < first)
            break;
         if(Stair(ctx, s, dir))
            return;                                     // not the first staircase of the day
        }
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = 4.0 * atr;
      intent.max_hold_min = 1440;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_ema != INVALID_HANDLE)
         IndicatorRelease(m_ema);
     }
  };
