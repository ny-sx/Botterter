/* botterter-gold
NAME: gold_week_vwap
TIMEFRAME: M15
FAMILY: gold_other
RATIONALE: >
  The volume-weighted average price since the start of the week (anchored VWAP) is the average cost of the week's
  participants. A busy M15 bar (tick volume > vol x its 96-bar median) that trades through or off that price and closes
  on its own side of it shows who won there: follow the bar. Tuesday to Friday only (on Monday the average is not yet
  formed). No H4 trend filter on purpose: the forward modules all share that filter. Why GOLD: tick volume has
  confirmed breaks of round and swing levels in this lane; this is a level those modules do not use.
  Python (research/gold_screen_20261223e.py, g.py; XM GOLD# M1 2024-01 .. 2026-09-23), stop 1.5 ATR(14), target 2 ATR,
  180 minutes, vol 1.2: 737 trades +37.5 R PF 1.12, halves +8 / +2 / -6 / +23 / -0 / +10, newest 180 days +8 R / 126;
  vol 1.0: 911 trades +29 R. Random busy bars followed the same way: -20 R on average. Weak points: with Monday -6 R,
  with a 1.0 ATR stop -19 R, and the same rule at seven other levels (month VWAP, prior-day / prior-week VWAP, prior-day
  middle, D1 EMA20, H1 EMA200, H4 EMA50) makes nothing (-40 .. +7 R), so this may be luck. One of about 31 ideas screened in run gold-20261223-100107.
  Signal on a closed M15 bar, server hours 02 .. 21.
PARAMS:
  vol: {default: 1.2, grid: [1.2, 1.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldWeekVwap : public CGoldSignal
  {
private:
   double            m_vol;

   // tick volume of the last closed bar divided by the median of the last 96 closed bars (0 when unknown)
   double            VolumeRatio(CGoldContext &ctx)
     {
      double v[];
      if(ArrayResize(v, 96) != 96)
         return 0.0;
      for(int j = 0; j < 96; j++)
        {
         v[j] = (double)ctx.Volume(j + 1);
         if(v[j] <= 0.0)
            return 0.0;
        }
      double last = v[0];
      ArraySort(v);
      double med = 0.5 * (v[47] + v[48]);
      if(med <= 0.0)
         return 0.0;
      return last / med;
     }

public:
                     CGoldWeekVwap(void)
     {
      m_vol = 1.2;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "vol")
        {
         m_vol = value;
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
      if(b.day_of_week < 2 || b.day_of_week > 5)
         return;
      if(b.hour < 2 || b.hour > 21)
         return;
      double atr = ctx.Atr(14, 1);
      if(atr <= 0.0)
         return;
      // Monday 00:00 of the bar's own week
      datetime week = (datetime)((long)ctx.bar_time - (long)(b.day_of_week - 1) * 86400
                                 - b.hour * 3600 - b.min * 60 - b.sec);
      double pv = 0.0, vv = 0.0;
      for(int j = 1; j <= 500; j++)
        {
         datetime t = ctx.Time(j);
         if(t <= 0 || t < week)
            break;
         double v = (double)ctx.Volume(j);
         pv += v * (ctx.High(j) + ctx.Low(j) + ctx.Close(j)) / 3.0;
         vv += v;
        }
      if(vv <= 0.0)
         return;
      double w = pv / vv;
      double c1 = ctx.Close(1), o1 = ctx.Open(1);
      int dir = 0;
      if(ctx.Low(1) < w && c1 > w && c1 > o1)
         dir = 1;
      else
         if(ctx.High(1) > w && c1 < w && c1 < o1)
            dir = -1;
      if(dir == 0)
         return;
      if(VolumeRatio(ctx) <= m_vol)
         return;
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = 2.0 * atr;
      intent.max_hold_min = 180;
      intent.conviction = 1.0;
     }
  };
